import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from occupational_fitness_rag.evaluation import fast_cascade as m
from tools import run_aftd100_fast_cascade as run

ROOT = Path(__file__).resolve().parents[1]


def test_early_exit_requires_supported_complete_source_evidence():
    module = {
        "module": "hearing",
        "finding": "unconditional_satisfied",
        "applicable": True,
        "prerequisites_complete": True,
        "premises": [{"decisive": True, "state": "supported", "patient_sentence": 1}],
    }
    assert m.early_exit({"modules": [module]}) == "yes"
    module["premises"][0]["state"] = "unknown"
    assert m.early_exit({"modules": [module]}) is None
    module["premises"][0]["state"] = "supported"
    assert (
        m.early_exit({"modules": [module], "mechanical_flags": ["bad original citation"]}) is None
    )


def test_small_intake_escalates_real_conflicts_and_model_failure():
    case = SimpleNamespace(facts={})
    assert not m.needs_large_intake({}, {"unresolved": []}, case)
    assert m.needs_large_intake(
        {"status": "unavailable_fallback_to_template"}, {"unresolved": []}, case
    )
    assert m.needs_large_intake({}, {"unresolved": [{"field": "conflict"}]}, case)


def source_fixture():
    case = "CASE-A3D9F568"
    payload = json.loads(
        (
            ROOT / f"outputs/experiments/aftd100_q36_correction_d2/inputs/{case}/input.json"
        ).read_text()
    )
    record = json.loads(
        (
            ROOT / f"outputs/experiments/aftd100_q36_d2_compact_20261215/records/{case}/patch.json"
        ).read_text()
    )
    raw = next(a["raw_response"] for a in record["attempts"] if a["status"] == "completed")
    value = json.loads(raw["message"]["content"])
    return payload, {k: value[k] for k in ["modules", "explanation"]}


def test_program_comparisons_preserve_bound_claims_and_reject_false_definiteness():
    packet, value = source_fixture()
    result = m.derive_comparisons(
        value, packet["payload"], packet["incumbent"], packet["alternate"]
    )
    for comp in result["comparisons"]:
        module = next(x for x in value["modules"] if x["module"] == comp["module"])
        assert comp["claim_indices"] == list(range(1, len(module["claims"]) + 1))
    bad = deepcopy(value)
    bad["modules"][0]["finding"] = "current_restriction"
    bad["modules"][0]["claims"][0]["state"] = "unknown"
    with pytest.raises(ValueError):
        m.derive_comparisons(bad, packet["payload"], packet["incumbent"], packet["alternate"])
    bad = deepcopy(value)
    bad["modules"][0]["claims"][0]["guideline_clause"] = 999999
    with pytest.raises(ValueError):
        m.derive_comparisons(bad, packet["payload"], packet["incumbent"], packet["alternate"])


def test_scoring_cannot_open_reference_before_all100_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "OUT", tmp_path)
    (tmp_path / "manifest.json").write_text('{"inputs":[]}')
    opened = []
    original = run.read

    def guarded(path):
        opened.append(str(path))
        assert "reference" not in str(path)
        return original(path)

    monkeypatch.setattr(run, "read", guarded)
    with pytest.raises(FileNotFoundError):
        run.score()
    assert not any("reference" in path for path in opened)


def test_pause_is_scoped_to_new_run(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "OUT", tmp_path)
    monkeypatch.setattr(run, "STOP", False)
    run.check_pause()
    (tmp_path / "pause.request").write_text("pause")
    with pytest.raises(run.proposal.legacy.PauseRequested):
        run.check_pause()


def test_fresh_retrieval_creates_private_case_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(run, "OUT", tmp_path / "out")
    note = tmp_path / "note.txt"
    note.write_text("Original note, complete.")
    item = {"case_id": "CASE-X", "input": "note.txt", "modules": ["vision"], "cohort": "old100"}
    folder = tmp_path / "out/records/CASE-X"
    folder.mkdir(parents=True)

    def fake_retrieval(manifest, queries):
        assert run.retrieval.OUT.is_dir()
        assert len(queries) == 1
        run.save(
            run.retrieval.OUT / "records/CASE:CASE-X/input.json",
            {"nurse_note": note.read_text(), "requested_top_k": 10, "evidence_mode": "strict_topk"},
        )

    monkeypatch.setattr(run.retrieval, "retrieval", fake_retrieval)
    record = run.retrieve(item, {"navigation_config": {}}, folder)
    assert record["fresh_retrieval"] is True
    assert record["payload"]["nurse_note"] == note.read_text()
