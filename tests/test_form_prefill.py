import pytest

from occupational_fitness_rag.web.prefill import explicit_form_actions


def test_model_field_decisions_require_supplied_evidence():
    from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow
    from occupational_fitness_rag.schemas.workflow import LocalModelJudgment

    payload = {
        "verified_patient_facts": {"hearing.clinical_assessment": {"value": "no_hearing_loss"}},
        "guideline_evidence": [{"source_id": "AFTD2022-HEAR-COM-001"}],
    }
    decision = dict(
        form_field="hearing_aid",
        decision="not_recommended",
        reason="Hearing finding.",
        fact_fields=["hearing.clinical_assessment"],
        source_ids=["AFTD2022-HEAR-COM-001"],
    )
    judgment = LocalModelJudgment(
        assessment_outcome="meets_unconditional_standard",
        explanation="Hearing finding.",
        source_ids=["AFTD2022-HEAR-COM-001"],
        form_decisions=[decision],
    )
    validate = OccupationalFitnessWorkflow._validate_model_judgment
    assert len(validate(judgment, payload).form_decisions) == 1
    invalid = judgment.form_decisions[0].model_copy(update={"source_ids": ["invented"]})
    assert not validate(
        judgment.model_copy(update={"form_decisions": [invalid]}), payload
    ).form_decisions
    invalid = judgment.form_decisions[0].model_copy(update={"form_field": "drug_test"})
    assert not validate(
        judgment.model_copy(update={"form_decisions": [invalid]}), payload
    ).form_decisions


@pytest.mark.parametrize(
    "note,status,value",
    [
        ("Drug test arranged.", "recommended", True),
        ("No drug test required.", "not_recommended", False),
        ("Consider drug testing.", "uncertain", None),
        ("Drug test performed last year.", "historical", None),
        ("No symptoms.", "not_mentioned", None),
        ("Drug test required. No drug test needed.", "conflicting", None),
        ("Father requires a drug test.", "uncertain", None),
        ("No drug test but specialist referral required.", "uncertain", None),
    ],
)
def test_drug_actions_preserve_uncertainty(note, status, value):
    result = explicit_form_actions(note)["drug_test"]
    assert result["status"] == status
    assert result["value"] is value
    assert all(quote in note for quote in result["patient_quotes"])


def test_aids_and_practical_assessment():
    result = explicit_form_actions(
        "Requires glasses for driving. Hearing aid not required. "
        "Practical driver assessment booked."
    )
    assert result["corrective_lenses"]["value"] is True
    assert result["hearing_aid"]["value"] is False
    assert result["practical_driver_test"]["value"] is True


@pytest.mark.parametrize(
    "note",
    [
        "Requires glasses for driving and a hearing aid for driving.",
        "The driver needs glasses and a hearing aid.",
        "Requires glasses, hearing aid and hand controls for driving.",
    ],
)
def test_shared_explicit_aid_requirement(note):
    result = explicit_form_actions(note)
    for field in ("corrective_lenses", "hearing_aid"):
        assert result[field]["value"] is True
        assert result[field]["status"] == "recommended"
        assert result[field]["patient_quotes"] == [note]


@pytest.mark.parametrize(
    "note",
    [
        "Consider glasses and a hearing aid if audiometry confirms a deficit.",
        "Requires glasses but no hearing aid.",
        "Father requires glasses and a hearing aid.",
        "Previously required glasses and a hearing aid.",
        "Requires glasses and a hearing aid if hearing deteriorates.",
        "Requires glasses and a hearing aid?",
        "Requires glasses and a hearing aid is optional.",
    ],
)
def test_mixed_aids_do_not_lose_scope_guards(note):
    assert explicit_form_actions(note)["hearing_aid"]["value"] is None


def test_shared_requirement_still_detects_conflict():
    result = explicit_form_actions(
        "Requires glasses for driving and a hearing aid for driving. No hearing aid required."
    )
    assert result["hearing_aid"]["status"] == "conflicting"
    assert result["hearing_aid"]["value"] is None
