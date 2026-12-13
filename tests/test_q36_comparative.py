import json
from copy import deepcopy

import pytest

from occupational_fitness_rag.evaluation import comparative_correction as d
from tests.test_q36_correction import payload, prediction


def resolution(finding="insufficient", state="unknown"):
    return {
        "modules": [
            {
                "module": "blackout",
                "finding": finding,
                "claims": [
                    {
                        "patient_sentence": 2,
                        "other_patient_sentence": 0,
                        "guideline_clause": 1,
                        "state": state,
                        "statement": "The source cannot establish the interval.",
                    }
                ],
                "missing_fact": "Verified elapsed interval" if finding == "insufficient" else "",
                "reason": "A required interval is unresolved.",
            }
        ],
        "comparisons": [
            {
                "proposal": k,
                "disposition": "reject_category",
                "module": "blackout",
                "claim_indices": [1],
                "category_reason": "The required interval is not established.",
            }
            for k in ["P", "Q"]
        ],
        "explanation": "The actual elapsed interval is unresolved.",
    }


def test_unknown_record_constructs_consistent_missing_check():
    x = d.validate_resolution(resolution(), payload(), prediction(), prediction())
    assert x["review"]["fitness"] == "undetermined"
    assert x["review"]["checks"][0]["finding"] == "information_missing"
    assert x["review"]["checks"][0]["applicability"] == "unresolved"


def test_definite_record_cannot_rely_on_unknown():
    with pytest.raises(ValueError, match="Definite module"):
        d.validate_resolution(
            resolution("clear_unconditional"), payload(), prediction(), prediction()
        )


def test_conflict_needs_both_accounts():
    with pytest.raises(ValueError, match="Conflict needs"):
        d.validate_resolution(resolution(state="conflict"), payload(), prediction(), prediction())


def test_missing_clause_must_bind_correct_module():
    p = payload()
    p["guideline_evidence"][0]["module"] = "vision"
    with pytest.raises(ValueError, match="different module"):
        d.validate_resolution(resolution(), p, prediction(), prediction())


def test_comparison_checks_category_not_explanation_only():
    x = resolution()
    x["comparisons"][0]["disposition"] = "retain_category"
    with pytest.raises(ValueError, match="disposition disagrees"):
        d.validate_resolution(x, payload(), prediction(), prediction())


def test_metadata_does_not_determine_category():
    old = prediction()
    x = resolution()
    a = d.validate_resolution(x, {**payload(), "case_id": "ID1"}, old, old)
    b = d.validate_resolution(x, {**payload(), "case_id": "ID2"}, old, old)
    assert a == b


def test_no_prior_scores_or_proposals_in_blind_audit():
    req = d.build_request(payload(), "test", len, cap=100)
    wire = json.loads(req["messages"][1]["content"])
    assert "historical_proposals" not in wire
    assert wire["nurse_note"] == payload()["nurse_note"]
    assert wire["guideline_evidence"] == payload()["guideline_evidence"]


def test_comparative_request_contains_both_unscored_proposals_and_repair_feedback():
    req = d.build_request(
        payload(),
        "test",
        len,
        audit={},
        incumbent=prediction(),
        alternative=prediction("undetermined"),
        feedback="Cite both conflicting accounts",
        cap=100,
    )
    wire = json.loads(req["messages"][1]["content"])
    assert {p["fitness"] for p in wire["historical_proposals"].values()} == {"yes", "undetermined"}
    assert "Cite both conflicting accounts" in req["messages"][0]["content"]
    assert not {"reference", "matches_reference", "accuracy"} & wire.keys()


def test_shared_normal_module_cannot_cancel_restriction():
    p = payload()
    p["assessment_scope"] = ["blackout", "vision"]
    p["guideline_evidence"].append(
        {**p["guideline_evidence"][0], "module": "vision", "source_slot": 2}
    )
    x = resolution("current_restriction", "supported")
    x["modules"][0]["reason"] = "Current temporary restriction."
    y = deepcopy(x["modules"][0])
    y.update(module="vision", finding="clear_unconditional")
    y["claims"][0]["guideline_clause"] = 2
    x["modules"].append(y)
    # Both proposals are clear, so must be explicitly rejected.
    r = d.validate_resolution(x, p, prediction(), prediction())
    assert r["review"]["fitness"] == "no"


def test_runner_reviews_even_when_audit_category_incomplete(monkeypatch, tmp_path):
    from tools import run_aftd100_q36_comparative as e

    out = tmp_path / "outputs/d"
    out.mkdir(parents=True)
    monkeypatch.setattr(e, "OUT", out)
    monkeypatch.setattr(e, "configure", lambda: None)
    monkeypatch.setattr(e, "protect", lambda: None)
    monkeypatch.setattr(e, "hashes", lambda: {})
    monkeypatch.setattr(e.legacy, "check_pause", lambda: None)
    monkeypatch.setattr(
        e.legacy,
        "api",
        lambda path: (
            {"version": "test"}
            if path.endswith("version")
            else {"models": [{"name": e.MODEL, "digest": e.MODEL_DIGEST}]}
        ),
    )
    e.save(out / "tokenizer.json", {})
    src = out / "inputs/TEST/input.json"
    e.save(src, {"payload": payload(), "incumbent": prediction(), "alternate": prediction()})
    e.save(
        out / "manifest.json",
        {
            "inputs": [{"case_id": "TEST", "input_sha256": e.pin(src)}],
            "sources": {},
            "runtime": {"version": "test"},
            "tokenizer_sha256": e.pin(out / "tokenizer.json"),
        },
    )
    calls = []

    def call(prepared, path, audit=None):
        calls.append(path.name)
        if audit is None:
            return {"status": "completed", "result": {"modules": [], "mechanical_flags": []}}
        return {"status": "failed", "attempts": []}

    monkeypatch.setattr(e, "call", call)
    monkeypatch.setattr(e.method, "audit_category", lambda audit: None)
    e.infer()
    assert calls == ["audit.json", "patch.json"]
    assert e.read(out / "records/TEST/final.json")["patch_failed"]
