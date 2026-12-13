"""Opt-in source-verified patient observations; no rule or fitness decisions.

This candidate rechecks cached extraction proposals and independent observations.
Agreement is recorded, never treated as proof. Each accepted fact needs a bounded
field-specific reading of the original source, including quantity role and unit.
Unsupported language remains unresolved. Production intake is unchanged.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from fractions import Fraction

from occupational_fitness_rag.case_intake.traceable import valid_value

VERSION = "source_verified_observations_v1"
_NUMBER = r"\d+(?:\.\d+)?"
_FAMILY = re.compile(
    r"\b(?:family|mother|father|sister|brother|partner|spouse|wife|husband|son|daughter)\b", re.I
)
_UNCERTAIN = re.compile(
    r"\b(?:possible|possibly|suspected|uncertain|unconfirmed|unverified|unsigned|hypothetical)\b"
    r"|\b(?:cannot|could not|unable to) (?:confirm|verify|recall|establish)\b"
    r"|\b(?:if|would|might|may have|not yet|awaiting|pending|planned|scheduled|"
    r"recommended|advised|should|will|could)\b|\?",
    re.I,
)
_HISTORY = re.compile(
    r"\b(?:old|historical|previous|prior|last year|before treatment)\b"
    r"|\b\d+(?:\.\d+)?\s+(?:years?|months?|weeks?|days?)\s+ago\b",
    re.I,
)
_MISSING_CLINICAL_ASSESSMENT = re.compile(
    r"\b(?:no|without)\s+(?:completed |current |documented |formal )?"
    r"(?:examination|assessment|test|report|record|measurement)\b"
    r"|\bnot\s+(?:examined|assessed|tested|measured|documented|recorded|obtained)\b"
    r"|\b(?:examination|assessment|test|report|record|measurement)\b[^.;]{0,35}"
    r"(?:unavailable|not available|not supplied)",
    re.I,
)
_NEG = r"\b(?:no|not|nil|without|denies|denied|absent|0)\b"
_OBSERVED = {
    "cardiovascular.blood_pressure.observed_systolic",
    "cardiovascular.blood_pressure.observed_diastolic",
}


def _module(field):
    return "hypertension" if field.startswith("cardiovascular.") else field.split(".")[0]


def _same(left, right):
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(left, right, rel_tol=0, abs_tol=1e-7)
    return left == right


def _span(text, candidate):
    quote = candidate.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        return None, "missing_quote"
    start = candidate.get("source_start")
    if start is not None:
        if type(start) is not int or start < 0 or text[start : start + len(quote)] != quote:
            return None, "quote_offset_mismatch"
    else:
        starts = [m.start() for m in re.finditer(re.escape(quote), text)]
        if len(starts) != 1:
            return None, "quote_absent_or_position_ambiguous"
        start = starts[0]
    end = start + len(quote)
    # Include the complete line so a quote cannot omit preceding negation,
    # patient/family attribution, a unit, eye/ear role or an uncertainty suffix.
    a, b = text.rfind("\n", 0, start) + 1, text.find("\n", end)
    if b < 0:
        b = len(text)
    context = text[a:b]
    return {"start": a, "end": b, "quote": context}, None


def _near_negative(context, start, end):
    """Bounded negation for one target; positive/negative claims aren't swapped."""
    prefix = context[max(0, start - 80) : start]
    suffix = context[end : end + 60]
    return bool(
        re.search(_NEG + r"[^.;:]{0,75}$", prefix, re.I)
        or re.match(
            r"\s+(?:(?:is|are|was|were|remains?)\s+)?(?:not\b|absent\b|unavailable\b)", suffix, re.I
        )
    )


def _explicit_boolean(context, target, value, *, positive=None, negative=None):
    if negative and re.search(negative, context, re.I):
        return value is False
    if positive:
        hits = list(re.finditer(positive, context, re.I))
        if hits:
            return value is True and all(
                not _near_negative(context, m.start(), m.end()) for m in hits
            )
    hits = list(re.finditer(target, context, re.I))
    if not hits:
        return False
    readings = {not _near_negative(context, m.start(), m.end()) for m in hits}
    return readings == {value}


def _bp(field, value, context):
    if not re.search(r"\b(?:blood pressures?|bp)\b", context, re.I) or not re.search(
        r"\bmmhg\b", context, re.I
    ):
        return False
    if re.search(
        r"\b(?:no|not|unavailable|unmeasured)\b[^.;]{0,35}\b(?:reading|measurement|blood pressure)",
        context,
        re.I,
    ):
        return False
    pairs = re.findall(r"\b(\d{2,3})\s*/\s*(\d{2,3})\b", context)
    if "persistent_" in field:
        # Repeated visit values do not supply a single persistent representative.
        if not re.search(
            r"\b(?:persistent|consistent)\b[^.;]{0,25}\b(?:blood pressure|bp)\b", context, re.I
        ):
            return False
    values = {int(pair[0 if field.endswith("systolic") else 1]) for pair in pairs}
    return len(values) == 1 and value in values


def _snellen(field, value, context):
    if ".remaining_eye." in field:
        return False  # Side/monocular attribution needs a separate verified link.
    corrected = ".corrected." in field
    if corrected:
        # Strip 'uncorrected' before checking the corrected lexical marker.
        if not re.search(
            r"\bcorrected\b|with (?:glasses|corrective lenses)",
            re.sub(r"\buncorrected\b", "", context, flags=re.I),
            re.I,
        ):
            return False
        if re.search(r"\b(?:uncorrected|unaided)\b", context, re.I):
            return False
    elif not re.search(r"\b(?:uncorrected|unaided)\b", context, re.I):
        return False
    if ".better_eye" in field:
        # Better-eye comparisons are derived below only from two verified eyes.
        match = re.search(
            r"\bbetter[- ]eye\b[^.;\d]{0,40}(\d+(?:\.\d+)?/\d+(?:\.\d+)?)", context, re.I
        )
    else:
        side = "right" if ".right." in field else "left"
        match = re.search(
            r"\b" + side + r"(?:[- ]eye)?\b[^.;\d]{0,45}(\d+(?:\.\d+)?/\d+(?:\.\d+)?)",
            context,
            re.I,
        )
    return bool(match and match[1] == value)


def _duration(field, value, context):
    # A duration near an explicitly absent event does not date a real event.
    if re.search(
        r"\b(?:no|never|without)\b[^.;]{0,65}\b(?:blackouts?|episodes?|events?|faints?|hypoglycaem\w*|monitoring)\b"
        r"|\b(?:blackout|episode|event|faint)\b[^.;]{0,35}\b(?:did not occur|has not occurred|never occurred)\b",
        context,
        re.I,
    ):
        return False
    if field == "blackout.years_since_last_event":
        if not re.search(r"\b(?:last|latest|most recent)\b", context, re.I) or not re.search(
            r"blackout|episode|faint|event", context, re.I
        ):
            return False
        scale = {"year": 1, "month": 1 / 12}
    elif field == "diabetes.severe_hypoglycaemic_event.weeks_since_last":
        if not re.search(r"hypoglycaem|assisted (?:episode|event)", context, re.I):
            return False
        scale = {"week": 1, "day": 1 / 7}
    elif field == "diabetes.glucose_monitoring_records_months":
        if not re.search(
            r"monitoring|glucose[- ](?:monitoring|record)|monitoring pages", context, re.I
        ):
            return False
        scale = {"month": 1}
    else:
        return False
    matches = re.findall(r"\b(" + _NUMBER + r")\s*(years?|months?|weeks?|days?)\b", context, re.I)
    computed = [
        float(n) * scale[u.lower().rstrip("s")]
        for n, u in matches
        if u.lower().rstrip("s") in scale
    ]
    # A value rounded to two decimals is accepted only for an explicit conversion.
    return len(computed) == 1 and math.isclose(value, computed[0], rel_tol=0, abs_tol=0.005)


def _numeric(field, value, context):
    if ".blood_pressure." in field:
        return _bp(field, value, context)
    if field.endswith(("years_since_last_event", "weeks_since_last", "records_months")):
        return _duration(field, value, context)
    if field == "blackout.episodes_separated_by_24h_count":
        if value == 1:
            # One explicitly lifetime event needs no separation assumption.
            return bool(
                re.search(
                    r"\b(?:lifetime (?:total|event count)|(?:documented )?lifetime (?:episode|event)|lifetime total is)\b",
                    context,
                    re.I,
                )
                and re.search(r"\b1\b", context)
                and re.search(r"blackout|faint|loss.of.consciousness|episode", context, re.I)
            )
        return bool(
            re.search(r"\b" + re.escape(str(int(value))) + r"\b", context)
            and re.search(
                r"(?:separated|apart)[^.;]{0,25}(?:24 hours|days|months|years)", context, re.I
            )
            and re.search(r"blackout|loss.of.consciousness", context, re.I)
        )
    if field == "vision.visual_field.binocular_horizontal_extent_degrees":
        if not re.search(r"binocular", context, re.I) or not re.search(
            r"horizontal", context, re.I
        ):
            return False
        vals = re.findall(r"\b(" + _NUMBER + r")[ -]*(?:degrees?|°)", context, re.I)
        return len(vals) == 1 and _same(float(vals[0]), value)
    if field == "hearing.unaided_better_ear_average_db":
        # An arbitrary right/left average does not prove a better-ear average.
        m = re.search(
            r"\bunaided better[- ]ear average\b[^.;\d]{0,25}(" + _NUMBER + r")\s*dB\b",
            context,
            re.I,
        )
        return bool(m and _same(float(m[1]), value))
    return False


def _list(field, value, context):
    if field != "hearing.average_frequencies_khz":
        return False
    if not re.search(r"unaided|audiometr|threshold|frequenc|average", context, re.I):
        return False
    # Parse only the frequency segment, never the following dB thresholds.
    match = re.search(
        r"(?:at|across|over|frequencies(?:\s+of)?)\s+([\d.,/\s]+(?:and\s+"
        + _NUMBER
        + r")?)\s*(kHz|Hz)\b",
        context,
        re.I,
    )
    if not match:
        return False
    scale = 0.001 if match[2].lower() == "hz" else 1
    expected = [float(v) * scale for v in re.findall(_NUMBER, match[1])]
    return len(expected) == len(value) and all(
        _same(a, b) for a, b in zip(expected, value, strict=True)
    )


def _boolean(field, value, context):
    direct = {
        "cardiovascular.chest_pain": r"chest (?:pain|discomfort|tightness)",
        "cardiovascular.shortness_of_breath": r"shortness of breath|breathlessness",
        "cardiovascular.hypertension.target_organ_damage_relevant_to_driving": r"(?:driving[- ]relevant|relevant to driving)[^.;]{0,35}organ (?:injury|damage)|organ (?:injury|damage)[^.;]{0,35}(?:driving[- ]relevant|relevant to driving)",
        "vision.diplopia.present": r"diplopia|double(?:d)? (?:vision|images|outlines)",
        "vision.visual_field.reported_defect": r"(?:dark (?:patch|area)|missing side[- ]view area|narrowing of the side view)",
        "hearing.hearing_aid_used": r"hearing aids?",
        "diabetes.driving_relevant_end_organ_effects": r"(?:end[- ]organ (?:effect|finding|complication)|organ (?:injury|damage))[^.;]{0,65}driving",
        "diabetes.metabolically_unstable": r"metabolic(?:ally)?\s+(?:instability|unstable)",
        "diabetes.acutely_unwell": r"acutely unwell",
    }
    if field in direct:
        return _explicit_boolean(context, direct[field], value)
    if field == "diabetes.present":
        return _explicit_boolean(
            context,
            r"\bdiabetes\b",
            value,
            positive=r"\b(?:has|established|diagnosed with|managing|management of|type [12])\s+(?:type [12] )?diabetes\b",
            negative=r"\b(?:no|denies|without)\s+(?:a history of |known |history of )?diabetes\b",
        ) and (
            value is False
            or bool(
                re.search(
                    r"\b(?:has|established|diagnosed with|managing|management of|type [12])\s+(?:type [12] )?diabetes\b",
                    context,
                    re.I,
                )
            )
        )
    if field == "blackout.occurred":
        negative = r"\b(?:no|denies)\s+(?:history of )?(?:blackouts?|loss of consciousness)\b"
        positive = r"\b(?:witnessed|documented|experienced|had|confirmed|established)[^.;]{0,60}(?:blackout|loss[- ]of[- ]consciousness|unresponsiveness|vasovagal faint)\b"
        return _explicit_boolean(
            context,
            r"blackouts?|loss of consciousness",
            value,
            positive=positive,
            negative=negative,
        ) and bool(re.search(positive if value else negative, context, re.I))
    if field == "cardiovascular.blood_pressure.repeat_available":
        if value is False:
            return bool(
                re.search(
                    r"\bno (?:repeat|separate[- ]visit)|repeat[^.;]{0,20}(?:unavailable|not (?:available|obtained|performed))",
                    context,
                    re.I,
                )
            )
        return bool(
            re.search(
                r"\brepeat(?:ed)?\b[^.;]{0,35}(?:blood pressure|bp)|blood pressure[^.;]{0,20}repeat",
                context,
                re.I,
            )
            and re.search(r"\d{2,3}/\d{2,3}\s*mmHg", context, re.I)
            and not re.search(r"\bno repeat\b", context, re.I)
        )
    if field == "cardiovascular.hypertension.antihypertensive_therapy":
        positive = r"(?:regular|taking|current|prescribed)[^.;]{0,30}(?:antihypertensive|blood[- ]pressure (?:tablets|medication))|hypertension is managed[^.;]{0,25}prescribed regimen"
        negative = r"(?:not taking|has postponed starting|has not started)[^.;]{0,45}(?:antihypertensive|blood[- ]pressure tablets)"
        return bool(re.search(positive if value else negative, context, re.I)) and (
            value is False or not re.search(negative, context, re.I)
        )
    if field == "cardiovascular.hypertension.driving_impairing_medication_side_effects":
        # Ordinary symptoms do not prove a medication-caused functional effect.
        if value:
            return bool(
                re.search(
                    r"(?:medication|tablets|treatment)[^.;]{0,35}(?:cause|followed by|associated with)[^.;]{0,75}(?:interrupt|impair|concentration|driving)",
                    context,
                    re.I,
                )
            )
        return bool(
            re.search(
                r"(?:treatment[- ]related|(?:medication|tablets|treatment)[^.;]{0,25})[^.;]{0,20}(?:no|without)\s+(?:dizziness|side effects)|no treatment[- ]related dizziness",
                context,
                re.I,
            )
        )
    if field == "vision.diplopia.physiological":
        if not re.search(r"diplopia|double (?:images|vision)", context, re.I):
            return False
        negative = bool(
            re.search(r"\b(?:non[- ]?physiological|not physiological)\b", context, re.I)
        )
        return (
            negative
            if not value
            else bool(re.search(r"\bphysiological\b", context, re.I)) and not negative
        )
    if field == "vision.visual_field.confirmed_defect":
        if value is False:
            return bool(
                re.search(
                    r"(?:perimetry|field (?:test|examination)|eye examination)[^.;]{0,60}no (?:field )?defect|no (?:peripheral|visual|other field) (?:or other field )?defects?|visual fields? (?:are )?normal",
                    context,
                    re.I,
                )
            )
        return bool(
            re.search(
                r"(?:confirmed|perimetry[^.;]{0,30}(?:shows|records|demonstrates))[^.;]{0,30}(?:field )?defect",
                context,
                re.I,
            )
        ) and not re.search(_NEG, context, re.I)
    if field == "vision.visual_field.measured_within_10_degrees_vertical":
        return value is True and bool(
            re.search(r"within 10 degrees (?:above and below|vertical)", context, re.I)
        )
    if field == "vision.diplopia.within_20_degrees":
        if not re.search(
            r"diplopia|double(?:d)? (?:images|vision)", context, re.I
        ) or not re.search(r"central fixation|centre|center", context, re.I):
            return False
        vals = [
            float(v) for v in re.findall(r"\b(" + _NUMBER + r")\s*(?:degrees?|°)", context, re.I)
        ]
        return bool(vals) and value is (min(vals) <= 20) and not re.search(_NEG, context, re.I)
    if field == "hearing.audiometry.available":
        negative = bool(
            re.search(
                r"\bno (?:formal )?(?:audiometr\w*|audiogram)|(?:audiometr\w*|audiogram)[^.;]{0,25}(?:unavailable|not (?:available|performed|obtained|completed))",
                context,
                re.I,
            )
        )
        positive = bool(
            re.search(
                r"(?:audiometr|audiogram)[^.;]{0,35}(?:completed|available)|(?:completed|current|formal)[^.;]{0,30}(?:audiometr|audiogram)",
                context,
                re.I,
            )
        )
        return positive and not negative if value else negative
    if field.endswith(
        (
            "specialist_information_available",
            "specialist_assessment_available",
            "specialist_report_available",
            "ent_or_audiologist_information_available",
        )
    ):
        target = r"specialist|cardiolog|ophthalmolog|optometr|audiolog|endocrinolog|\bENT\b"
        if not re.search(target, context, re.I):
            return False
        if value is False:
            return bool(
                re.search(
                    r"\bno\b[^.;]{0,30}(?:"
                    + target
                    + r")|(?:"
                    + target
                    + r")[^.;]{0,45}(?:unavailable|not available|not supplied)",
                    context,
                    re.I,
                )
            )
        return bool(
            re.search(
                r"(?:completed|current|available|supplied|documented|documents|records|reports|confirmed)",
                context,
                re.I,
            )
        ) and not re.search(r"not available|unavailable|not supplied|\bno\b", context, re.I)
    # Qualitative recurrence, severity, normality and permission are not inferred.
    return False


def _enum(field, value, context):
    if field == "diabetes.treatment_category":
        patterns = {
            "diet_and_exercise_only": r"diabetes[^.;]{0,30}(?:managed|management|treated)[^.;]{0,20}diet and (?:exercise|activity) alone",
            "glucose_lowering_agent_non_insulin": r"(?:current|taking|takes)[^.;]{0,35}(?:oral )?glucose[- ]lowering tablets|oral glucose[- ]lowering tablets",
            "insulin": r"(?:current (?:verified )?(?:treatment|regimen)[^.;]{0,30}(?:contains|includes|is)\s+insulin|(?:takes|taking|treated with)\s+insulin)",
        }
        return bool(
            value in patterns and re.search(patterns[value], context, re.I)
        ) and not re.search(r"\b(?:not|no)\b[^.;]{0,30}(?:insulin|tablets|diet)", context, re.I)
    if field == "blackout.diagnosis":
        return value == "vasovagal_syncope" and bool(
            re.search(
                r"(?:confirmed|established|diagnosed|documented)[^.;]{0,45}vasovagal (?:faint|syncope|reaction)",
                context,
                re.I,
            )
        )
    if field == "blackout.mechanism_status":
        if value == "undetermined_after_investigation":
            return bool(
                re.search(
                    r"completed (?:investigations?|assessment)|after (?:completed )?investigation",
                    context,
                    re.I,
                )
                and re.search(r"undetermined|did not establish", context, re.I)
            )
        if value == "under_investigation":
            return bool(
                re.search(r"(?:mechanism|cause)[^.;]{0,20}under investigation", context, re.I)
            )
        if value == "diagnosed":
            return bool(
                re.search(
                    r"(?:confirmed|established|diagnosed)[^.;]{0,50}vasovagal (?:faint|syncope|reaction)",
                    context,
                    re.I,
                )
            )
    if field == "hearing.clinical_assessment":
        if re.search(r"(?:ordinary|quiet) conversation|during (?:the )?interview", context, re.I):
            return False  # Normal conversation alone is not an established clinical assessment.
        if value == "no_hearing_loss":
            return bool(re.search(r"\bno hearing loss\b|hearing (?:is )?normal", context, re.I))
        if value == "possible_hearing_loss":
            return bool(
                re.search(
                    r"(?:reports?|describes?)[^.;]{0,35}(?:reduced hearing|hearing loss|difficulty (?:hearing|following))",
                    context,
                    re.I,
                )
            ) and not re.search(_NEG, context, re.I)
        return False
    return False


def _support(field, value, spec, context):
    kind = spec["type"]
    if kind == "number":
        return _numeric(field, value, context)
    if kind == "snellen":
        return _snellen(field, value, context)
    if kind == "list":
        return _list(field, value, context)
    if kind == "boolean":
        return _boolean(field, value, context)
    return _enum(field, value, context)


def build_verified_facts(text: str, specs: dict, modules: list[str], intake_audit: dict) -> dict:
    """Return partial, source-proven observations and an audit of non-accepted items.

    No network/model calls, no label/rule reads. ``facts`` is safe to forward as
    a candidate observation layer alongside the unchanged original note; it is
    not a complete intake, licensing judgment or verified clinical diagnosis.
    """
    review = intake_audit.get("semantic_review", {})
    observations = review.get("source_observations", [])
    candidates = [(p, "extraction") for p in intake_audit.get("proposals", [])]
    candidates += [
        (p, "independent_review") for p in observations if p.get("status") == "documented"
    ]
    rejected, accepted, concerns = [], defaultdict(list), defaultdict(list)
    for obs in observations:
        if obs.get("field") in specs and obs.get("status") == "uncertain":
            concerns[obs["field"]].append("independent_review_uncertain")
    for proposal, origin in candidates:
        field, value = proposal.get("field"), proposal.get("value")
        reason = None
        if field not in specs or _module(field) not in modules:
            reason = "unknown_or_out_of_scope_field"
        elif not valid_value(field, value, specs):
            reason = "invalid_type_range_or_enum"
        elif proposal.get("subject", "patient") != "patient":
            reason = "subject_is_not_patient"
        elif proposal.get("certainty", "explicit") != "explicit":
            reason = "statement_not_explicit"
            concerns[field].append(reason)
        span, error = _span(text, proposal)
        reason = reason or error
        if not reason:
            context = span["quote"]
            measurement = (
                specs[field]["type"] in {"snellen", "list"}
                or ".blood_pressure." in field
                or field.startswith(("vision.", "hearing."))
                or field == "diabetes.treatment_category"
            )
            if _FAMILY.search(context):
                reason = "nonpatient_or_mixed_subject_context"
            elif _UNCERTAIN.search(context):
                reason = "uncertain_or_hypothetical_source_context"
                concerns[field].append(reason)
            elif _MISSING_CLINICAL_ASSESSMENT.search(context) and not (
                field.endswith(
                    ("information_available", "assessment_available", "report_available")
                )
                or field
                in {
                    "hearing.audiometry.available",
                    "cardiovascular.blood_pressure.repeat_available",
                }
            ):
                reason = "assessment_absence_does_not_prove_clinical_finding"
            elif measurement and (
                _HISTORY.search(context) or proposal.get("temporality") == "history"
            ):
                reason = "historical_measurement_not_current"
            elif not _support(field, value, specs[field], context):
                reason = "field_value_unit_or_semantic_role_not_proven"
        if reason:
            rejected.append(
                {
                    "field": field,
                    "value": value,
                    "quote": proposal.get("quote"),
                    "origin": origin,
                    "reason": reason,
                }
            )
            continue
        accepted[field].append({"value": value, "span": span, "origin": origin})
    facts, unresolved = [], []
    for field in sorted(set(accepted) | set(concerns)):
        values = accepted[field]
        unique = []
        for item in values:
            if not any(_same(item["value"], x) for x in unique):
                unique.append(item["value"])
        if concerns[field] or len(unique) != 1:
            unresolved.append(
                {
                    "field": field,
                    "status": "requires_confirmation" if concerns[field] else "conflicting",
                    "reasons": sorted(
                        set(concerns[field] or ["different_source_supported_values"])
                    ),
                    "candidate_values": unique,
                }
            )
            continue
        spans = sorted({(x["span"]["start"], x["span"]["end"], x["span"]["quote"]) for x in values})
        facts.append(
            {
                "field": field,
                "value": unique[0],
                "unit": specs[field].get("unit"),
                "spans": [{"start": a, "end": b, "quote": q} for a, b, q in spans],
                "quotes": [q for _, _, q in spans],
                "origins": sorted({x["origin"] for x in values}),
                "verification": "typed_source_context_and_field_semantics",
            }
        )
    # Better-eye acuity is a deterministic ratio comparison only when both eyes
    # in the same correction state are already source-verified and unambiguous.
    by_field = {f["field"]: f for f in facts}
    for correction in ("uncorrected", "corrected"):
        prefix = f"vision.{correction}."
        key = prefix + "better_eye"
        eyes = [by_field.get(prefix + side + ".snellen") for side in ("right", "left")]
        if all(eyes):
            best = max(eyes, key=lambda f: Fraction(f["value"]))
            if key in by_field and by_field[key]["value"] != best["value"]:
                facts.remove(by_field[key])
                unresolved.append(
                    {
                        "field": key,
                        "status": "conflicting",
                        "reasons": ["explicit_better_eye_disagrees_with_verified_eyes"],
                    }
                )
            elif key not in by_field:
                spans = [s for eye in eyes for s in eye["spans"]]
                facts.append(
                    {
                        "field": key,
                        "value": best["value"],
                        "unit": None,
                        "spans": spans,
                        "quotes": list(dict.fromkeys(s["quote"] for s in spans)),
                        "origins": ["deterministic_two_eye_ratio_comparison"],
                        "derived_from": [eye["field"] for eye in eyes],
                        "verification": "verified_parent_facts_and_exact_rational_comparison",
                    }
                )
    return {
        "version": VERSION,
        "facts": sorted(facts, key=lambda f: f["field"]),
        "unresolved": unresolved,
        "rejected": rejected,
        "scope": "partial_patient_observations_only_no_rule_or_fitness_result",
        "independent_agreement_is_not_proof": True,
    }
