"""Candidate critical paths: preserve originals, isolate answers, gate scoring."""

import subprocess
import sys
from copy import deepcopy

import pytest

from tools import run_aftd100_verified_facts as candidate
from tools import score_aftd100_verified_facts as scorer


def base_payload():
    inventory = candidate.read(candidate.legacy.DATA / "input_inventory.json")
    item = inventory[0]
    return candidate.read(
        candidate.legacy.BASE / "records" / ("CASE:" + item["case_id"]) / "input.json"
    )


def test_observations_preserve_all_originals_and_system_prompt():
    payload = base_payload()
    original = deepcopy(payload)
    quote = payload["nurse_note"].splitlines()[-1]
    facts = {
        "facts": [
            {
                "field": "blackout.years_since_last_event",
                "value": 1,
                "quotes": [quote],
                "unit": "years",
                "fitness": "yes",
                "rule_id": "MUST_NOT_FORWARD",
            }
        ]
    }
    enriched = candidate.augment_payload(payload, facts)
    assert payload == original
    assert {k: enriched[k] for k in original} == original
    assert set(enriched) - set(original) == {"patient_fact_observations", "fact_observation_policy"}
    assert not {"fitness", "rule_id"} & set(enriched["patient_fact_observations"][0])
    before = candidate.legacy.judge.build_request(payload, candidate.MODEL, candidate.CONTEXT)
    after = candidate.legacy.judge.build_request(enriched, candidate.MODEL, candidate.CONTEXT)
    assert before["messages"][0] == after["messages"][0]
    assert before["options"] == after["options"]
    assert before["messages"][1] != after["messages"][1]
    assert candidate.augment_payload(payload, {"facts": []}) == payload
    with pytest.raises(AssertionError):
        candidate.augment_payload(
            payload,
            {
                "facts": [
                    {"field": "test", "value": 1, "quotes": ["not in original patient record"]}
                ]
            },
        )


def test_inference_worker_denies_predictions_labels_and_unfiltered_audits():
    code = """
from tools import run_aftd100_verified_facts as c
c.protect()
for p in (c.legacy.DATA/'reference/answer_key.json',c.OUT/'results.json',c.BASE/'records/CASE-A3D9F568/baseline.json',c.INTAKE/'CASE-A3D9F568/routing.json'):
    try: p.read_bytes()
    except PermissionError: continue
    raise AssertionError('forbidden input readable')
print('blocked')
"""
    process = subprocess.run(
        [sys.executable, "-c", code], cwd=candidate.ROOT, capture_output=True, text=True
    )
    assert process.returncode == 0, process.stderr
    assert "blocked" in process.stdout


def test_offline_scoring_waits_for_complete_inference(tmp_path, monkeypatch):
    monkeypatch.setattr(candidate, "OUT", tmp_path)
    with pytest.raises(AssertionError, match="No labels"):
        scorer.ensure_finished({"inputs": []})
