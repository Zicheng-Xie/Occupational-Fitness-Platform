import json
import subprocess
import sys
from copy import deepcopy

import pytest

from occupational_fitness_rag.evaluation import direct_d2 as method
from tests.test_q36_correction import payload, prediction
from tools import run_aftd100_q35_q4_direct_d2 as exp
from tools import score_aftd100_q35_q4_direct_d2 as scorer


def test_all100_direct_inputs_preserve_full_top10_and_primary_proposal():
    manifest = exp.read(exp.history.OUT / "manifest.json")
    units = {u["source_id"]: u for u in exp.read(exp.history.parent.CORPUS)["units"]}
    catalogue = exp.read(exp.ROOT / "data/knowledge/processed/source_catalogue.json")
    for job in manifest["jobs"]:
        folder = exp.history.OUT / "records" / job["query_id"]
        original, selection, screened, direct = [
            exp.read(folder / (n + ".json"))
            for n in ["input", "selection", "screened", "full_top10"]
        ]
        direct["reference_label"] = "DO_NOT_SEND"
        original_copy = deepcopy(original)
        result = exp.direct_input(original, selection, screened, direct, units, catalogue)
        assert result["payload"]["guideline_evidence"] == original["guideline_evidence"]
        assert result["payload"]["retrieved_source_ids"] == original["retrieved_source_ids"]
        assert (
            result["payload"]["nurse_note"] == original["nurse_note"] and original == original_copy
        )
        assert result["incumbent"] == method.safe_prediction(direct)
        assert result["alternate"] == method.safe_prediction(screened)
        assert "DO_NOT_SEND" not in json.dumps(result)
        assert "patient_fact_observations" not in result["payload"]


def test_direct_request_uses_d2_schema_without_screening_contract():
    r = method.build_request(
        payload(),
        exp.MODEL,
        len,
        audit={},
        incumbent=prediction(),
        alternative=prediction(),
        cap=100,
    )
    assert r["model"] == "qwen3.5:9b-q4_K_M" and r["think"] is False
    assert "DIRECT EXPERIMENT CONTRACT" in r["messages"][0]["content"]
    assert "SCREENED EXPERIMENT CONTRACT" not in r["messages"][0]["content"]
    assert r["format"]["$defs"]["BothComparisons"]["required"] == ["P", "Q"]
    assert (
        r["format"]["$defs"]["ComparisonBody"]["properties"]["claim_indices"]["items"]["minimum"]
        == 1
    )
    assert (
        json.loads(r["messages"][1]["content"])["guideline_evidence"]
        == payload()["guideline_evidence"]
    )


def test_direct_worker_blocks_references_scores_and_symlink(tmp_path):
    code = """
from pathlib import Path
import sys
from tools import run_aftd100_q35_q4_direct_d2 as e
r=Path(sys.argv[1]);e.configure();e.worker.ROOT=r;e.worker.OUT=r/'outputs/direct'
p=r/'outputs/screened/results.json';p.parent.mkdir(parents=True);p.write_text('{}')
a=r/'reference/answer_key.json';a.parent.mkdir();a.write_text('{}')
alias=r/'outputs/direct/inputs/alias.json';alias.parent.mkdir(parents=True);alias.symlink_to(a)
e.worker.protect()
for f in [p,a,alias]:
 try:f.read_text()
 except PermissionError:continue
 raise AssertionError('Forbidden source was readable')
"""
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_direct_scoring_waits_for_all100(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    exp.save(tmp_path / "inference_complete.json", {"cases": 99, "labels_opened": False})
    with pytest.raises(AssertionError):
        scorer.require_finished({"inputs": []})


def test_web_columns_distinguish_existing_and_new_d2():
    from tools import aftd100_unified_comparison as u
    from tools import serve_aftd100_progress as server

    rows = u.snapshot(server.snapshot())["rows"]
    q36 = next(r for r in rows if r["mid"] == "q36_q8" and r["k"] == 10)
    q35 = next(r for r in rows if r["mid"] == "q35_q4" and r["k"] == 10)
    assert q36["cells"]["d2_direct"]["score"] == 95 and q36["cells"]["d2_screened"] is None
    assert "M1/A" in q36["cells"]["d2_direct"]["origin"]
    assert q35["cells"]["d2_screened"]["score"] == 85
    assert "筛选后" in q35["cells"]["d2_screened"]["origin"]
    assert "当前D2 · 直接研判链路" in u.HTML and "当前D2 · 筛选后研判链路" in u.HTML
