import json
import subprocess
import sys

import pytest

from occupational_fitness_rag.evaluation import premise_correction as s
from tools import run_aftd100_q36_correction as exp
from tools import score_aftd100_q36_correction as scorer


def payload():
    return {
        "assessment_scope": ["blackout"],
        "nurse_note": "Record\n\nThe accounts give 56 months and 64 months; they remain unreconciled.",
        "guideline_evidence": [
            {
                "source_slot": 1,
                "source_id": "test",
                "module": "blackout",
                "source_text": "A conditional licence may be considered after at least 5 years.",
                "pdf_page": 1,
                "section": "test",
            }
        ],
        "cross_reference_audit": [],
        "arithmetic_support": {},
        "assessment_as_of": "2026-12-02",
    }


def prediction(fitness="yes"):
    return {
        "fitness": fitness,
        "outcome": "meets_unconditional_standard"
        if fitness == "yes"
        else "insufficient_information",
        "checks": [
            {
                "source_slot": 1,
                "patient_paragraph": 2,
                "applicability": "established",
                "finding": "unconditional_satisfied",
                "comment": "Synthetic test premise",
            }
        ],
        "explanation": "Synthetic test decision",
        "missing_information": [],
    }


def module(name="blackout", finding="unconditional_satisfied", state="supported"):
    return {
        "module": name,
        "applicable": True,
        "finding": finding,
        "prerequisites_complete": state == "supported",
        "reason": "Test",
        "premises": [
            {
                "patient_sentence": 2,
                "other_patient_sentence": 0,
                "guideline_clause": 1,
                "state": state,
                "role": "requirement",
                "decisive": True,
                "statement": "Test",
                "patient_span": {"start": 8, "end": 90},
                "source_slot": 1,
            }
        ],
    }


def test_raw_prediction_adapter_cannot_copy_scoring_fields():
    p = prediction()
    p.update(reference="no", matches_reference=False, correct=False)
    p["checks"][0]["gold"] = "secret"
    clean = s.safe_prediction({"result": p, "reference": "no"})
    assert clean == prediction()
    assert "secret" not in json.dumps(clean)


def test_blind_request_keeps_full_sources_and_no_history():
    p = payload()
    r = s.build_request(p, "test", len, cap=100)
    wire = json.loads(r["messages"][1]["content"])
    assert wire["nurse_note"] == p["nurse_note"]
    assert wire["guideline_evidence"] == p["guideline_evidence"]
    assert (
        not {"incumbent", "alternate_historical_proposal", "reference", "matches_reference"}
        & wire.keys()
    )
    assert "all100" not in r["messages"][1]["content"]


def test_arithmetic_feedback_rejects_false_universal_claim_without_deciding_fitness():
    assert s.literal_flags(
        "Both accounts exceed the required interval.",
        "56 months and 64 months",
        "after at least 5 years",
    )
    assert not s.literal_flags(
        "The accounts straddle the interval.", "56 months and 64 months", "after at least 5 years"
    )


def test_performed_assessment_cannot_be_called_passed_despite_task_failure():
    assert s.literal_flags(
        "The assessment passed.", "Missed warnings; examiner intervention occurred.", "test"
    )
    assert not s.literal_flags("The assessment documented a failure.", "Missed warnings.", "test")


def test_clearance_needs_each_module_and_uncertainty_does_not_erase_restriction():
    unknown = module("diabetes", "information_missing", "unknown")
    assert s.audit_category({"modules": [module(), unknown]}) == "undetermined"
    restriction = module("blackout", "temporary_restriction")
    assert s.audit_category({"modules": [restriction, unknown]}) == "no"
    conflict = module("blackout", "information_missing", "conflict")
    assert s.audit_category({"modules": [conflict]}) == "undetermined"
    assert s.audit_category({"modules": [module()], "mechanical_flags": ["flag"]}) is None


def test_unknown_to_yes_requires_every_old_gap_and_supported_premises():
    p = payload()
    old = prediction("undetermined")
    old["missing_information"] = ["event date", "event mechanism"]
    new = prediction()
    new["checks"][0].update(module="blackout", patient_span={"start": 8, "end": 90})
    patch = {
        "review": new,
        "affected_modules": ["blackout"],
        "old_category_exclusions": [
            {"module": "blackout", "premise_indices": [1], "reason": "Test"}
        ],
        "resolved_old_gap_indices": [1],
    }
    audit = {"modules": [module()]}
    result = s.select(p, old, audit, patch)
    assert not result["accepted"] and result["fitness"] == "undetermined"
    patch["resolved_old_gap_indices"] = [1, 2]
    assert s.select(p, old, audit, patch)["accepted"]
    audit["modules"][0]["premises"][0]["state"] = "unknown"
    assert not s.select(p, old, audit, patch)["accepted"]


def test_case_id_cannot_affect_gate():
    p = payload()
    audit = {"modules": [module()]}
    old = prediction("undetermined")
    new = prediction()
    new["checks"][0].update(module="blackout", patient_span={"start": 8, "end": 90})
    patch = {
        "review": new,
        "affected_modules": ["blackout"],
        "old_category_exclusions": [
            {"module": "blackout", "premise_indices": [1], "reason": "Test"}
        ],
        "resolved_old_gap_indices": [],
    }
    first = s.select({**p, "case_id": "CASE-00000000"}, old, audit, patch)
    assert first == s.select({**p, "case_id": "CASE-FFFFFFFF"}, old, audit, patch)


def test_output_whitelist_denies_history_scores_and_reference_symlinks(tmp_path):
    code = r"""
from pathlib import Path
import sys
from tools import run_aftd100_q36_correction as e
r=Path(sys.argv[1]); e.ROOT=r; e.OUT=r/'outputs/c'
paths=[r/'outputs/old/results_a.json',r/'outputs/old/raw.json',r/'reference/answer_key.json']
for p in paths:p.parent.mkdir(parents=True,exist_ok=True);p.write_text('{}')
safe=e.OUT/'inputs/test/input.json';safe.parent.mkdir(parents=True);safe.write_text('{}')
alias=e.OUT/'inputs/alias.json';alias.symlink_to(paths[-1])
e.protect()
for p in paths+[alias]:
 try:p.read_text()
 except PermissionError:continue
 raise AssertionError(str(p))
assert safe.read_text()=='{}'
print('isolated')
"""
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "isolated" in r.stdout


def test_scoring_refuses_to_open_answers_before_completion(monkeypatch, tmp_path):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    reads = []

    def read(path):
        reads.append(str(path))
        if path.name == "manifest.json":
            return {"inputs": []}
        raise FileNotFoundError(path)

    monkeypatch.setattr(exp, "read", read)
    with pytest.raises(FileNotFoundError):
        scorer.score()
    assert not any("answer_key" in p for p in reads)


def test_one_audit_failure_retains_incumbent_and_batch_finishes_all100(monkeypatch, tmp_path):
    out = tmp_path / "outputs/c"
    out.mkdir(parents=True)
    monkeypatch.setattr(exp, "OUT", out)
    monkeypatch.setattr(exp, "configure", lambda: None)
    monkeypatch.setattr(exp, "protect", lambda: None)
    monkeypatch.setattr(exp, "hashes", lambda: {})
    monkeypatch.setattr(exp.legacy, "check_pause", lambda: None)
    monkeypatch.setattr(
        exp.legacy,
        "api",
        lambda path: (
            {"version": "test"}
            if path.endswith("version")
            else {"models": [{"name": exp.MODEL, "digest": exp.MODEL_DIGEST}]}
        ),
    )
    exp.save(out / "tokenizer.json", {})
    jobs = []
    for i in range(100):
        cid = f"CASE-{i:08X}"
        path = out / "inputs" / cid / "input.json"
        exp.save(path, {"payload": payload(), "incumbent": prediction(), "alternate": prediction()})
        jobs.append({"case_id": cid, "input_sha256": exp.pin(path)})
    exp.save(
        out / "manifest.json",
        {
            "inputs": jobs,
            "sources": {},
            "runtime": {"version": "test"},
            "tokenizer_sha256": exp.pin(out / "tokenizer.json"),
        },
    )
    called = []

    def call(prepared, path):
        called.append(path)
        if len(called) == 1:
            return {"status": "failed", "attempts": []}
        return {"status": "completed", "result": {"modules": [module()]}, "attempts": []}

    monkeypatch.setattr(exp, "call", call)
    exp.infer()
    assert len(called) == 100
    assert exp.read(out / "inference_complete.json")["cases"] == 100
    first = exp.read(out / "records/CASE-00000000/final.json")
    assert (
        first["audit_failed"]
        and first["status"] == "retained"
        and first["result"]["fitness"] == "yes"
    )


def test_dashboard_does_not_reveal_new_case_scores_before_complete(tmp_path, monkeypatch):
    from tools import aftd100_q36_correction_dashboard as d

    monkeypatch.setattr(d, "OUT", tmp_path)
    (tmp_path / "results.json").write_text('{"secret":"scored"}')
    assert d.results() == {}


def test_paired_metrics_do_not_hide_regressions():
    rows = [
        {"a": {"matches_reference": a}, "c": {"matches_reference": b}}
        for a, b in [(True, True), (True, False), (False, True), (False, True)]
    ]
    assert scorer.paired(rows, "a") == {
        "corrected": 2,
        "regressed": 1,
        "net": 1,
        "baseline_correct": 2,
        "retention_of_original_correct": 0.5,
    }


def test_process_permission_is_unknown_not_stopped(monkeypatch, tmp_path):
    from tools import aftd100_q36_correction_dashboard as d

    monkeypatch.setattr(d, "OUT", tmp_path)
    (tmp_path / "progress.json").write_text('{"pid":123,"status":"running"}')

    def denied(*args):
        raise PermissionError()

    monkeypatch.setattr(d.os, "kill", denied)
    assert d.snapshot()["progress"]["status"] == "running"
    assert d.snapshot()["pid_alive"] is None
