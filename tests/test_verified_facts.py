"""Critical semantic source boundaries for the opt-in observation candidate."""

from copy import deepcopy

import pytest

from occupational_fitness_rag.case_intake.verified_facts import build_verified_facts
from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow


@pytest.fixture(scope="module")
def specs():
    return OccupationalFitnessWorkflow("configs/workflow.offline.yaml").book.field_specs


def proposal(field, value, quote, **extra):
    return {
        "field": field,
        "value": value,
        "quote": quote,
        "subject": "patient",
        "certainty": "explicit",
        "temporality": "current",
        **extra,
    }


def run(specs, text, proposals, observations=()):
    return build_verified_facts(
        text,
        specs,
        ["hypertension", "vision", "hearing", "diabetes", "blackout"],
        {"proposals": proposals, "semantic_review": {"source_observations": list(observations)}},
    )


def test_repeated_bp_exact_numeric_role_unit_and_offsets(specs):
    text = "The patient's repeated blood pressure is 134/80 mmHg."
    fields = [
        "cardiovascular.blood_pressure.observed_systolic",
        "cardiovascular.blood_pressure.observed_diastolic",
    ]
    result = run(
        specs,
        text,
        [
            proposal(field, value, "repeated blood pressure is 134/80 mmHg")
            for field, value in zip(fields, (134, 80), strict=True)
        ],
    )
    assert {f["field"]: f["value"] for f in result["facts"]} == dict(
        zip(fields, (134, 80), strict=True)
    )
    for fact in result["facts"]:
        for span in fact["spans"]:
            assert text[span["start"] : span["end"]] == span["quote"]
    assert run(specs, text, [proposal(fields[0], 80, text)])["facts"] == []
    assert (
        run(
            specs,
            text.replace("mmHg", "kPa"),
            [proposal(fields[0], 134, "blood pressure is 134/80 kPa")],
        )["facts"]
        == []
    )


@pytest.mark.parametrize(
    "text",
    [
        "The father's repeated blood pressure is 134/80 mmHg.",
        "The hypothetical blood pressure is 134/80 mmHg.",
        "The historical blood pressure is 134/80 mmHg.",
        "Blood pressure was 134/80 mmHg 3 years ago.",
        "Blood pressure is 134/80 mmHg but remains unverified.",
    ],
)
def test_quote_cannot_hide_subject_history_or_uncertainty(specs, text):
    key = "cardiovascular.blood_pressure.observed_systolic"
    assert run(specs, text, [proposal(key, 134, "134/80 mmHg")])["facts"] == []


def test_independent_agreement_does_not_certify_derived_persistent_value(specs):
    text = (
        "Records over separate visits show resting blood pressures of 134/82, 138/84, 136/82 mmHg."
    )
    key = "cardiovascular.blood_pressure.persistent_diastolic"
    p = proposal(key, 80, text)
    independent = {"field": key, "value": 80, "status": "documented", "quote": text}
    assert run(specs, text, [p], [independent])["facts"] == []
    assert run(specs, text, [proposal(key, 82, text)])["facts"] == []
    explicit = "Persistent blood pressure is 138/84 mmHg."
    assert run(specs, explicit, [proposal(key, 84, explicit)])["facts"][0]["value"] == 84


def test_snellen_two_eyes_derive_by_rational_comparison_not_denominator(specs):
    text = "Current unaided distance acuity is right 6/9, left 6/18."
    props = [
        proposal("vision.uncorrected.right.snellen", "6/9", "right 6/9"),
        proposal("vision.uncorrected.left.snellen", "6/18", "left 6/18"),
    ]
    facts = {f["field"]: f for f in run(specs, text, props)["facts"]}
    assert facts["vision.uncorrected.better_eye"]["value"] == "6/9"
    assert facts["vision.uncorrected.better_eye"]["derived_from"] == [
        "vision.uncorrected.right.snellen",
        "vision.uncorrected.left.snellen",
    ]
    swapped = deepcopy(props)
    swapped[0]["field"] = "vision.corrected.right.snellen"
    assert not any(
        f["field"].startswith("vision.corrected") for f in run(specs, text, swapped)["facts"]
    )


def test_hearing_frequencies_exact_list_and_units(specs):
    text = "Current unaided thresholds at 500, 1000, 2000 and 3000 Hz were 15/20/20/25 dB."
    key = "hearing.average_frequencies_khz"
    assert run(specs, text, [proposal(key, [0.5, 1, 2, 3], text)])["facts"][0]["value"] == [
        0.5,
        1,
        2,
        3,
    ]
    assert run(specs, text, [proposal(key, [15, 20, 25], text)])["facts"] == []
    text2 = "The unaided right-ear average across 0.5, 1, 2 and 3 kHz was 20 dB HL."
    assert (
        run(specs, text2, [proposal("hearing.unaided_better_ear_average_db", 20, text2)])["facts"]
        == []
    )


def test_diabetes_negation_not_diagnosed_from_medication(specs):
    key = "diabetes.present"
    text = "The patient has no established diabetes."
    assert run(specs, text, [proposal(key, True, "established diabetes")])["facts"] == []
    negative = "The patient denies diabetes."
    assert run(specs, negative, [proposal(key, False, negative)])["facts"][0]["value"] is False
    medication = "The driver taking glucose-lowering tablets has an unconfirmed diagnosis."
    assert (
        run(specs, medication, [proposal(key, True, "taking glucose-lowering tablets")])["facts"]
        == []
    )
    future = "The patient should start taking insulin."
    assert (
        run(specs, future, [proposal("diabetes.treatment_category", "insulin", "taking insulin")])[
            "facts"
        ]
        == []
    )
    missing = "No examination for end-organ effect relevant to driving was performed."
    assert (
        run(
            specs,
            missing,
            [proposal("diabetes.driving_relevant_end_organ_effects", False, missing)],
        )["facts"]
        == []
    )


def test_event_duration_converts_only_matching_role_and_occurrence_is_not_recurrence(specs):
    text = "The latest documented blackout occurred 18 months before this assessment."
    key = "blackout.years_since_last_event"
    assert run(specs, text, [proposal(key, 1.5, text)])["facts"][0]["value"] == 1.5
    assert run(specs, text, [proposal(key, 18, text)])["facts"] == []
    no_driving = "The history documents 0 episodes during vehicle operation."
    assert (
        run(
            specs,
            no_driving,
            [proposal("blackout.recurrence_while_driving_unlikely", True, no_driving)],
        )["facts"]
        == []
    )


def test_negative_event_does_not_establish_elapsed_duration(specs):
    text = "No assisted hypoglycaemic episode occurred 14 days ago."
    key = "diabetes.severe_hypoglycaemic_event.weeks_since_last"
    assert run(specs, text, [proposal(key, 2, text)])["facts"] == []
    text = "No blackout occurred in the last 3 years."
    key = "blackout.years_since_last_event"
    assert run(specs, text, [proposal(key, 3, text)])["facts"] == []


def test_conflict_unknown_offsets_and_scope_are_never_silently_resolved(specs):
    text = "Blood pressure is 134/80 mmHg.\nBlood pressure is 142/86 mmHg."
    key = "cardiovascular.blood_pressure.observed_systolic"
    result = run(
        specs,
        text,
        [
            proposal(key, 134, "Blood pressure is 134/80 mmHg."),
            proposal(key, 142, "Blood pressure is 142/86 mmHg."),
        ],
    )
    assert not result["facts"]
    assert result["unresolved"][0]["status"] == "conflicting"
    bad_offset = run(specs, text, [proposal(key, 134, "134/80 mmHg", source_start=0)])
    assert bad_offset["rejected"][0]["reason"] == "quote_offset_mismatch"
    assert (
        build_verified_facts(
            text, specs, ["vision"], {"proposals": [proposal(key, 134, "134/80 mmHg")]}
        )["facts"]
        == []
    )
    uncertain = {
        "field": key,
        "status": "uncertain",
        "value": None,
        "quote": "Blood pressure is 134/80 mmHg.",
    }
    result = run(specs, text, [proposal(key, 134, "Blood pressure is 134/80 mmHg.")], [uncertain])
    assert not result["facts"] and result["unresolved"][0]["status"] == "requires_confirmation"


def test_qualitative_value_requires_supported_field_semantics(specs):
    text = "Completed assessment confirmed a venepuncture-triggered vasovagal faint."
    facts = run(specs, text, [proposal("blackout.diagnosis", "vasovagal_syncope", text)])["facts"]
    assert facts[0]["value"] == "vasovagal_syncope"
    not_specialist = "The treating clinician documents ordinary concentration."
    assert (
        run(
            specs,
            not_specialist,
            [proposal("diabetes.specialist_information_available", True, not_specialist)],
        )["facts"]
        == []
    )


@pytest.mark.parametrize(
    "text", ["No formal audiogram is available.", "The audiogram is not available."]
)
def test_missing_audiogram_never_turns_into_available_true(specs, text):
    key = "hearing.audiometry.available"
    assert run(specs, text, [proposal(key, True, text)])["facts"] == []
    assert run(specs, text, [proposal(key, False, text)])["facts"][0]["value"] is False


def test_negated_physiological_and_informal_hearing_are_not_promoted(specs):
    text = "The documented diplopia is not physiological."
    key = "vision.diplopia.physiological"
    assert run(specs, text, [proposal(key, True, text)])["facts"] == []
    assert run(specs, text, [proposal(key, False, text)])["facts"][0]["value"] is False
    hearing = "Hearing is normal in quiet conversation."
    assert (
        run(specs, hearing, [proposal("hearing.clinical_assessment", "no_hearing_loss", hearing)])[
            "facts"
        ]
        == []
    )
