import json
from copy import deepcopy

import pytest

from tools.run_top10_screening import filtered_payload, selector_request, validate_selection


def test_screening_preserves_only_selected_originals_and_reindexes():
    p = {
        "nurse_note": "Hearing loss. BP 120/80.",
        "guideline_evidence": [
            {"source_slot": 1, "source_id": "a", "source_text": "irrelevant"},
            {"source_slot": 2, "source_id": "b", "source_text": "exact original"},
        ],
        "retrieved_source_ids": ["a", "b"],
        "cross_reference_audit": [],
    }
    original = deepcopy(p)
    result = filtered_payload(
        p,
        [{"source_slot": 1, "keep": False}, {"source_slot": 2, "keep": True}],
        {"b": {"evidence_text": "exact original"}},
    )
    assert result["retrieved_source_ids"] == ["b"]
    assert result["guideline_evidence"] == [
        {"source_slot": 1, "source_id": "b", "source_text": "exact original"}
    ]
    assert p == original
    assert (
        filtered_payload(
            p, [{"source_slot": 1, "keep": False}, {"source_slot": 2, "keep": False}], {}
        )["guideline_evidence"]
        == []
    )


def test_selector_requires_complete_unique_slots_and_verbatim_patient_quotes():
    p = {
        "case_id": "test",
        "assessment_scope": ["hearing"],
        "licence_context": "commercial",
        "nurse_note": "Hearing loss.",
        "guideline_evidence": [{"source_slot": 1}, {"source_slot": 2}],
    }
    request = selector_request(p, 36864)

    def raw(selections):
        return {
            "prompt_eval_count": 100,
            "done": True,
            "done_reason": "stop",
            "message": {"content": json.dumps({"selections": selections})},
        }

    selections = [
        {
            "source_slot": i,
            "keep": True,
            "reason": "Direct criterion",
            "patient_quotes": ["Hearing loss."],
        }
        for i in [1, 2]
    ]
    assert len(validate_selection(raw(selections), request, p)) == 2
    selections[1]["source_slot"] = 1
    with pytest.raises(AssertionError):
        validate_selection(raw(selections), request, p)
    selections[1]["source_slot"] = 2
    selections[1]["patient_quotes"] = ["Invented symptom"]
    with pytest.raises(AssertionError):
        validate_selection(raw(selections), request, p)

from tools.run_top10_screening import filtered_payload,validate_selection,selector_request


