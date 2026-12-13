import json
import subprocess
import sys
from copy import deepcopy

import pytest

from occupational_fitness_rag.evaluation import screened_d2 as method
from tests.test_q36_correction import payload, prediction
from tools import run_aftd100_q35_q4_screened_d2 as exp
from tools import score_aftd100_q35_q4_screened_d2 as scorer


def test_100_inputs_preserve_own_frozen_screening_and_whitelist_predictions():
    manifest = exp.read(exp.history.OUT / "manifest.json")
    units = {u["source_id"]: u for u in exp.read(exp.history.parent.CORPUS)["units"]}
    catalogue = exp.read(exp.ROOT / "data/knowledge/processed/source_catalogue.json")
    for job in manifest["jobs"]:
        folder = exp.history.OUT / "records" / job["query_id"]
        original, selection, screened, direct = [
            exp.read(folder / (n + ".json"))
            for n in ("input", "selection", "screened", "full_top10")
        ]
        original_copy = deepcopy(original)
        screened["reference_label"] = "NEVER_PASS_THIS"
        prepared = exp.filtered_input(original, selection, screened, direct, units, catalogue)
        assert original == original_copy
        assert (
            prepared["payload"]["guideline_evidence"] == screened["payload"]["guideline_evidence"]
        )
        assert prepared["payload"]["nurse_note"] == original["nurse_note"]
        assert "patient_fact_observations" not in prepared["payload"]
        wire = json.dumps(prepared)
        assert "NEVER_PASS_THIS" not in wire and '"reference_label"' not in wire
        assert '"matches_reference"' not in wire and '"cached_unscored"' not in wire


def test_d2_request_uses_selected_model_schema_and_screened_evidence():
    p = payload()
    request = method.build_request(
        p, exp.MODEL, len, audit={}, incumbent=prediction(), alternative=prediction(), cap=100
    )
    assert request["model"] == "qwen3.5:9b-q4_K_M"
    assert request["options"] == {"num_ctx": 36864, "temperature": 0, "seed": 0, "num_predict": 100}
    assert request["think"] is False
    assert request["format"]["$defs"]["BothComparisons"]["required"] == ["P", "Q"]
    assert (
        request["format"]["$defs"]["ComparisonBody"]["properties"]["claim_indices"]["items"][
            "minimum"
        ]
        == 1
    )
    assert "ALL original Top10" not in request["messages"][0]["content"]
    assert "Do not restore dropped passages" in request["messages"][0]["content"]
    wire = json.loads(request["messages"][1]["content"])
    assert wire["guideline_evidence"] == p["guideline_evidence"]
    assert set(wire["historical_proposals"]) == {"P", "Q"}


def test_prepare_and_worker_deny_answers_scored_reports_and_aliases(tmp_path):
    code = """
from pathlib import Path
import sys
from tools import run_aftd100_q35_q4_screened_d2 as e
r=Path(sys.argv[1]);e.configure();e.worker.ROOT=r;e.worker.OUT=r/'outputs/new'
p=r/'outputs/old/results.json';p.parent.mkdir(parents=True);p.write_text('{}')
a=r/'reference/answer_key.json';a.parent.mkdir();a.write_text('{}')
q=r/'outputs/old/raw.json';q.write_text('{}')
alias=r/'outputs/new/inputs/alias.json';alias.parent.mkdir(parents=True);alias.symlink_to(a)
e.worker.protect([q])
assert q.read_text()=='{}'
for f in [p,a,alias]:
 try:f.read_text()
 except PermissionError:continue
 raise AssertionError('Forbidden source read allowed: '+str(f))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_scoring_stops_before_reference_access_when_inference_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    with pytest.raises(FileNotFoundError):
        scorer.require_finished({"inputs": []})
    exp.save(tmp_path / "inference_complete.json", {"cases": 99, "labels_opened": False})
    with pytest.raises(AssertionError):
        scorer.require_finished({"inputs": []})


def test_transition_counts_distinguish_wrong_to_different_wrong():
    def row(old, new, ref):
        return {
            "screened": {"fitness": old, "matches_reference": old == ref},
            "d2": {"fitness": new, "matches_reference": new == ref},
        }

    rows = [row("yes", "yes", "yes")] * 96 + [
        row("no", "yes", "yes"),
        row("yes", "no", "yes"),
        row("no", "undetermined", "yes"),
        row("no", "no", "yes"),
    ]
    p = scorer.transitions(rows, "screened")
    assert (p["corrected"], p["regressed"], p["same"], p["wrong_to_other_wrong"]) == (1, 1, 97, 1)


def test_dashboard_exposes_current_scores_only_after_completion_marker(tmp_path, monkeypatch):
    from tools import aftd100_q35_screened_d2_dashboard as ui

    monkeypatch.setattr(ui, "OUT", tmp_path)
    exp.save(tmp_path / "results.json", {"summary": {"d2": {"correct": 99}}})
    assert ui.results() == {}
    exp.save(tmp_path / "inference_complete.json", {"cases": 100, "labels_opened": False})
    assert ui.results()["summary"]["d2"]["correct"] == 99


def test_dashboard_counts_same_category_separately_from_adopted_changes(tmp_path, monkeypatch):
    from tools import aftd100_q35_screened_d2_dashboard as ui

    monkeypatch.setattr(ui, "OUT", tmp_path)
    monkeypatch.setattr(ui, "HISTORY", tmp_path / "history")
    exp.save(
        tmp_path / "manifest.json",
        {
            "inputs": [
                {"case_id": "CASE-00000000", "modules": ["blackout"], "kept": 3, "retrieved": 10}
            ]
        },
    )
    exp.save(
        tmp_path / "inputs/CASE-00000000/input.json",
        {"incumbent": {"fitness": "yes"}, "alternate": {"fitness": "no"}},
    )
    exp.save(
        tmp_path / "records/CASE-00000000/final.json",
        {"result": {"fitness": "no"}, "status": "corrected", "gate": {"accepted": True}},
    )
    s = ui.snapshot()
    assert (s["completed"], s["accepted"], s["retained"]) == (1, 1, 0)
    assert "reference" not in s["rows"][0]
