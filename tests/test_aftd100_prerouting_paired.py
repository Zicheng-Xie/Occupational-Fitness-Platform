"""Critical isolation, routing and scoring boundaries; no real model calls."""

import subprocess
import sys
from copy import deepcopy

import pytest

from tools import run_aftd100_prerouting_paired as exp
from tools import score_aftd100_prerouting_paired as scorer


def test_inference_blocks_gold_reports_and_symlink(tmp_path):
    alias = tmp_path / "innocent.txt"
    alias.symlink_to(exp.DATA / "reference/answer_key.json")
    script = """
from pathlib import Path
from tools.run_aftd100_prerouting_paired import protect_references
protect_references()
for p in __import__('sys').argv[1:]:
    try: Path(p).read_bytes()
    except PermissionError: continue
    raise AssertionError('Reference boundary failed')
print('blocked')
"""
    run = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(exp.DATA / "reference/answer_key.json"),
            str(exp.BASE / "results.json"),
            str(alias),
        ],
        cwd=exp.ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr
    assert "blocked" in run.stdout


def test_exact_and_semantic_use_originals_without_rule_hint():
    workflow = exp.OccupationalFitnessWorkflow(exp.ROOT / "configs/workflow.offline.yaml")
    units = {u["source_id"]: u for u in exp.read(exp.CORPUS)["units"]}
    assert exp.validate_catalogue(workflow, units) == ["AFTD2022-DM-COM-008"]
    note = (exp.ROOT / "data/cases/synthetic_expansion/SYN-EXT-001.txt").read_text()
    case, result = workflow.red_flag_from_text(note, "SMOKE", ["hypertension"])
    route = {
        "case": case.model_dump(mode="json"),
        "rule_result": result.model_dump(mode="json"),
        "evidence_mode": "exact_source",
    }
    source = next(u["source_id"] for u in units.values() if u["module"] == "hypertension")
    query = {"query_id": "SMOKE", "case_id": "SMOKE", "module": "hypertension", "query": note}
    base = exp.judge.build_payload(
        query, {"query_id": "SMOKE", "status": "completed", "source_ids": [source]}, units, 5
    )
    for k in (5, 10):
        exact = exp.routed_payload(base, route, workflow, units, k)
        assert set(exact) == exp.PAYLOAD_KEYS
        assert exact["nurse_note"] == note
        assert 0 < len(exact["guideline_evidence"]) <= k
        for entry in exact["guideline_evidence"]:
            assert entry["source_text"] == units[entry["source_id"]]["evidence_text"]
        assert not {"rule_result", "fitness", "reference", "clinical_route"} & set(exact)
    unchanged = exp.routed_payload(base, {"evidence_mode": "semantic_rag"}, None, units, 5)
    assert unchanged == base and unchanged is not base


def test_retry_cap_and_format_feedback_are_symmetric(tmp_path, monkeypatch):
    item = exp.read(exp.DATA / "input_inventory.json")[0]
    item["baseline_input_sha256"] = exp.pin(
        exp.BASE / "records" / ("CASE:" + item["case_id"]) / "input.json"
    )
    units = {u["source_id"]: u for u in exp.read(exp.CORPUS)["units"]}
    payload = exp.original_payload(item, 5, units)
    monkeypatch.setattr(exp, "require_single_model", lambda _: None)
    requests = []

    def fake_call(endpoint, request):
        requests.append(deepcopy(request))
        return {"done_reason": "length"} if len(requests) % 2 else {"done_reason": "stop"}

    def parse(raw, payload, request):
        if raw["done_reason"] == "length":
            raise ValueError("truncated")
        return {"fitness": "undetermined", "validation_warnings": []}

    monkeypatch.setattr(exp.judge, "call_review", fake_call)
    monkeypatch.setattr(exp.judge, "parse_review", parse)
    for arm in exp.ARMS:
        record = exp.assess(
            payload, exp.MODELS[0][2], "model-pin", 36864, tmp_path / (arm + ".json")
        )
        assert record["status"] == "completed" and len(record["attempts"]) == 2
        assert [a["request"]["options"]["num_predict"] for a in record["attempts"]] == [1536, 3072]
    assert requests[:2] == requests[2:]


def test_single_model_and_label_scoring_gates(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    monkeypatch.setattr(exp, "api", lambda _: {"models": [{"name": "other"}]})
    with pytest.raises(RuntimeError, match="Other models"):
        exp.require_single_model("expected")
    monkeypatch.setattr(scorer, "OUT", tmp_path)
    with pytest.raises(AssertionError, match="All inference"):
        scorer.ensure_finished({"models": []})


def test_paired_denominator_excludes_failures_but_keeps_them_separate():
    def row(a, b, same=False):
        return {
            "same_evidence": same,
            "baseline": {"fitness": "yes" if a is not None else None, "matches_reference": a},
            "prerouted": {"fitness": "no" if b is not None else None, "matches_reference": b},
        }

    summary = scorer.paired_summary(
        [row(False, True), row(True, False), row(False, True), row(True, None)]
    )
    assert summary["common_valid"] == 3
    assert summary["corrected"] == 2 and summary["regressed"] == 1
    assert summary["delta_percentage_points_common"] == pytest.approx(100 / 3)
