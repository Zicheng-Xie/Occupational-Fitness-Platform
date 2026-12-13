import json

import pytest

from tools.retry_top10_selection_indices import bind, request_for


def test_numbered_selection_binds_exact_original_without_model_quotes():
    p = {
        "case_id": "x",
        "assessment_scope": ["hearing"],
        "licence_context": "commercial",
        "nurse_note": "Hearing loss. No threshold recorded.",
        "guideline_evidence": [{"source_slot": 1}, {"source_slot": 2}],
    }
    request = request_for(p)
    content = {
        "1": {
            "keep": True,
            "reason": "Relevant measurement prerequisite",
            "patient_sentence_ids": [2],
        },
        "2": {"keep": False, "reason": "Unrelated", "patient_sentence_ids": []},
    }
    raw = {
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 100,
        "message": {"content": json.dumps(content)},
    }
    s = bind(raw, request, p)
    assert s[0]["patient_quotes"] == ["No threshold recorded."]
    span = s[0]["patient_spans"][0]
    assert p["nurse_note"][span["start"] : span["end"]] == s[0]["patient_quotes"][0]
    assert s[1]["patient_quotes"] == []
    content["1"]["patient_sentence_ids"] = [999]
    raw["message"]["content"] = json.dumps(content)
    with pytest.raises(AssertionError):
        bind(raw, request, p)
    content.pop("2")
    raw["message"]["content"] = json.dumps(content)
    with pytest.raises(AssertionError):
        bind(raw, request, p)

from tools.retry_top10_selection_indices import request_for,bind


