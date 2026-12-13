"""Exercise the new paired controller's control independence and recovery binding."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from tools import run_qwen38_top10_screening as run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def payload():
    old = run.core.read(run.SOURCE / "manifest.json")
    return run.core.read(run.SOURCE / "records" / old["jobs"][0]["query_id"] / "input.json")


@pytest.mark.parametrize("selection_fails", [False, True])
def test_direct_control_is_independent_of_selection_and_resume_skips_completed(
    tmp_path, monkeypatch, payload, selection_fails
):
    monkeypatch.setattr(run, "OUT", tmp_path)
    monkeypatch.setattr(run.core, "MODEL", run.MODEL)
    monkeypatch.setattr(run, "STOP", False)
    path = tmp_path / "records" / "scope" / "input.json"
    run.core.save(path, payload)
    job = {
        "query_id": "scope",
        "case_id": payload["case_id"],
        "module": "hearing",
        "input_sha256": run.pin(path),
        "payload_sha256": run.digest(payload),
    }
    manifest = {"context": 36864, "model_digest": "weights", "gold": "REFERENCE_SECRET_SENTINEL"}
    choices = [
        {
            "source_slot": s["source_slot"],
            "keep": s["source_slot"] == 2,
            "reason": "SELECTOR_REASON_SENTINEL",
            "patient_quotes": [],
        }
        for s in payload["guideline_evidence"]
    ]

    def selection(original, dest, frozen):
        value = (
            {"status": "failed"}
            if selection_fails
            else {"status": "completed", "selections": choices}
        )
        run.core.save(dest, value)
        return value

    calls = []

    def assess(original, context, dest, endpoint, frozen):
        request = run.core.judge.build_request(original, run.core.MODEL, context)
        assert request["model"] == run.MODEL and request["think"] is False
        assert "REFERENCE_SECRET_SENTINEL" not in json.dumps(request)
        assert "SELECTOR_REASON_SENTINEL" not in json.dumps(request)
        calls.append((dest.stem, deepcopy(original)))
        run.core.save(dest, {"status": "completed", "result": {"fitness": "yes"}})

    monkeypatch.setattr(run, "select", selection)
    monkeypatch.setattr(run.core, "assess", assess)
    units = {
        s["source_id"]: {"evidence_text": s["source_text"]} for s in payload["guideline_evidence"]
    }
    assert run.run_job(job, manifest, units)
    assert calls[-1] == ("full_top10", payload)
    assert len(calls) == (1 if selection_fails else 2)
    if not selection_fails:
        assert calls[0][1]["guideline_evidence"] == [
            {**payload["guideline_evidence"][1], "source_slot": 1}
        ]
    run.run_job(job, manifest, units)
    assert len(calls) == (1 if selection_fails else 2)


def test_index_recovery_binds_original_sentences_and_retains_failed_attempts(
    tmp_path, monkeypatch, payload
):
    monkeypatch.setattr(run.core, "MODEL", run.MODEL)
    path = tmp_path / "selection.json"
    original = {
        "status": "failed",
        "attempts": [{"error": "AssertionError: patient quote not verbatim"}],
        "model_digest": "weights",
    }
    run.core.save(path, original)
    monkeypatch.setattr(run.recovery, "select", lambda *args: deepcopy(original))

    def complete(endpoint, request):
        assert request["model"] == run.MODEL
        content = {
            str(s["source_slot"]): {
                "keep": True,
                "reason": "Relevant criterion",
                "patient_sentence_ids": [1],
            }
            for s in payload["guideline_evidence"]
        }
        return {
            "done": True,
            "done_reason": "stop",
            "prompt_eval_count": 100,
            "message": {"content": json.dumps(content)},
        }

    monkeypatch.setattr(run.core.judge, "call_review", complete)
    result = run.select(payload, path, {"context": 36864, "model_digest": "weights"})
    assert result["status"] == "completed"
    assert result["attempts"] == original["attempts"]
    for s in result["selections"]:
        span = s["patient_spans"][0]
        assert s["patient_quotes"] == [payload["nurse_note"][span["start"] : span["end"]]]
    assert path.with_name("selection_index_retry.json").exists()
