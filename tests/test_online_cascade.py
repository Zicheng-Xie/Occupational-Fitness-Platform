import json
from types import SimpleNamespace

import pytest

from occupational_fitness_rag.pipeline.cascade import review


@pytest.mark.parametrize("complex_case", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_c100_online_routes(complex_case, missing):
    note = "A clear visual assessment is documented."
    source = dict(
        source_id="VIS",
        module="vision",
        section="1",
        pdf_page=1,
        source_text="A clear visual assessment is required.",
    )
    data = dict(modules=["vision"], nurse_note=note, guideline_evidence=[source])
    if missing:
        data["required_missing_fields"] = ["vision.monocular"]
    claim = dict(
        patient_sentence=1,
        other_patient_sentence=0,
        guideline_clause=1,
        state="supported",
        statement=note,
    )
    audit = dict(
        modules=[
            dict(
                module="vision",
                applicable=True,
                reason=note,
                finding="unconditional_satisfied",
                prerequisites_complete=not complex_case,
                premises=[dict(claim, role="measurement", decisive=True)],
            )
        ]
    )
    proposal = dict(
        checks=[
            dict(
                source_slot=1,
                patient_paragraph=1,
                comment=note,
                applicability="established",
                finding="unconditional_satisfied",
            )
        ],
        fitness="yes",
        outcome="meets_unconditional_standard",
        explanation=note,
        missing_information=[],
    )
    resolution = dict(
        modules=[
            dict(
                module="vision",
                finding="clear_unconditional",
                claims=[claim],
                missing_fact="",
                reason=note,
            )
        ],
        explanation=note,
    )
    replies = iter([audit, proposal, proposal, resolution] if complex_case else [audit])

    def chat(body):
        assert body["model"] == "qwen3.6:27b-q8_0"
        assert body["options"]["num_ctx"] == 36864
        assert note in body["messages"][1]["content"]
        return dict(
            done=True,
            done_reason="stop",
            prompt_eval_count=500,
            message={"content": json.dumps(next(replies))},
        )

    trace = {}
    client = SimpleNamespace(
        config=SimpleNamespace(model="qwen3.6:27b-q8_0", context_length=36864), chat=chat
    )
    result = review(client, data, trace)
    assert result.source_ids == ["VIS"]
    assert trace["proposed_outcome"] == "meets_unconditional_standard"
    assert result.assessment_outcome == (
        "insufficient_information" if missing else "meets_unconditional_standard"
    )
    assert trace["route"] == ("complex_pq" if complex_case else "audit_exit")
