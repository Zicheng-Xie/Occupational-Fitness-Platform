"""D: source-bound comparative adjudication with a bounded semantic repair retry."""

import json
from copy import deepcopy
from typing import Literal

from pydantic import Field

from . import premise_correction as base

VERSION = "q36_comparative_source_review_d1"
ModuleAudit, Premise = base.ModuleAudit, base.Premise
safe_prediction = base.safe_prediction


class Claim(base.Strict):
    patient_sentence: int = Field(ge=0)
    other_patient_sentence: int = Field(ge=0)
    guideline_clause: int = Field(ge=1)
    state: Literal["supported", "unknown", "conflict"]
    statement: str = Field(min_length=1, max_length=400)


class Decision(base.Strict):
    module: str
    finding: Literal[
        "clear_unconditional", "clear_conditional", "current_restriction", "insufficient"
    ]
    claims: list[Claim] = Field(min_length=1, max_length=5)
    missing_fact: str = Field(max_length=450)
    reason: str = Field(min_length=1, max_length=650)


class Comparison(base.Strict):
    proposal: Literal["P", "Q"]
    disposition: Literal["retain_category", "reject_category"]
    module: str
    claim_indices: list[int] = Field(min_length=1, max_length=5)
    category_reason: str = Field(min_length=1, max_length=650)


class Resolution(base.Strict):
    modules: list[Decision] = Field(min_length=1, max_length=2)
    comparisons: list[Comparison] = Field(min_length=2, max_length=2)
    explanation: str = Field(min_length=1, max_length=1300)


SYSTEM = (
    base.judge.SYSTEM
    + """
This is a source-grounded comparative review, not an instruction to agree with
any previous output. Two historical proposals P and Q have equal status. Their
order is deterministically counterbalanced, and no scores or reference labels
are supplied. Either may be wrong, even if they agree. Independently inspect the
complete note and ALL original Top10 sources before resolving each scope module.
The independent observations are fallible source navigation, not authoritative
clinical facts. You may correct them when the original text warrants it.

For EACH module return a single finding with precise supporting source-bound
claims. clear_unconditional/clear_conditional require established applicable
requirements, not merely permission to consider a licence. current_restriction
requires a presently established restriction, not an unconditional exclusion
alone when the conditional path remains unresolved. insufficient means neither
clearance nor a current restriction is supported. Represent decisive uncertainty
in claims as unknown/conflict, and name the missing fact in missing_fact.
For clear or restriction findings use supported claims and missing_fact=''.
For missing information cite the clause that makes it necessary. Sentence0 is
only for a genuinely absent fact; an explicit unresolved examination can instead
cite its recorded patient sentence. For conflicts cite both accounts, or cite
the same sentence twice if it explicitly contains both. Do not take the latest,
worst or best number without source justification. Different visits are not
necessarily contradictory; do not invent a conflict.

Review the final CATEGORY of both P and Q. A faulty explanation alone does not
establish a wrong final category. For each, retain_category if it equals the
settled aggregated conclusion, otherwise reject_category and explain with bound
claim_indices in the named module. In particular, when rejecting an old
insufficient category, address its stated missing facts and show why they are
satisfied or not required by the actual applicable pathway. Old claims are not
proof; only the note and guidelines are proof material.

Check these general failure modes for every record, never by record identifier:
- Distinguish routine future monitoring from a prerequisite for current permission.
- Do not demand conditional-pathway paperwork if the unconditional path is met.
- A statement 'consistently > threshold' needs evidence of consistency, not just
  isolated measurements. Below or equal is not strictly greater. Use the actual
  supplied wording, not an invented repeat-count protocol.
- If an event date has conflicting accounts crossing the required interval,
  retain uncertainty; a maximum interval cannot establish a minimum duration.
- A completed practical assessment is not a passed assessment. Read missed
  warnings, examiner interventions and observed failures AFTER aids/adaptations.
- A normal module cannot cancel a supported restriction in another module.
- Unknown does not mean absent, and missing tests alone do not prove restriction.
Use precise arithmetic_support without treating it as proof of applicability.
No final fitness field is requested: the program aggregates your module findings
and constructs consistent check/outcome fields. Provide concise decision records,
not private chain-of-thought. If a previous response is returned with validator
feedback, fix the actual source/semantic inconsistency; no target answer is given.
"""
)


def assignment(payload, incumbent, alternative):
    from hashlib import sha256

    reverse = int(sha256(payload["nurse_note"].encode()).hexdigest(), 16) % 2
    values = [incumbent, alternative]
    return {"P": values[reverse], "Q": values[1 - reverse]}


def build_request(
    payload,
    model,
    count_tokens,
    *,
    audit=None,
    incumbent=None,
    alternative=None,
    feedback=None,
    cap=4096,
):
    if incumbent is None:
        return base.build_request(payload, model, count_tokens, feedback=feedback, cap=cap)
    wire = base.source_wire(payload)
    wire["independent_observations"] = audit
    wire["historical_proposals"] = assignment(payload, incumbent, alternative)
    schema = Resolution.model_json_schema()
    schema["$defs"]["Decision"]["properties"]["module"] = {
        "type": "string",
        "enum": payload["assessment_scope"],
    }
    schema["$defs"]["Comparison"]["properties"]["module"] = {
        "type": "string",
        "enum": payload["assessment_scope"],
    }
    schema["properties"]["modules"].update(
        minItems=len(payload["assessment_scope"]), maxItems=len(payload["assessment_scope"])
    )
    clauses = base.judge.numbered_guideline(payload)[1]
    props = schema["$defs"]["Claim"]["properties"]
    props["guideline_clause"]["maximum"] = len(clauses)
    for field in ["patient_sentence", "other_patient_sentence"]:
        props[field]["maximum"] = len(base.judge.patient_sentences(payload["nurse_note"]))
    system = SYSTEM
    if feedback:
        system += "\nValidator feedback (no target answer): " + feedback[:16000]
    text = json.dumps(wire, ensure_ascii=False, separators=(",", ":"))
    n = count_tokens(system + text + json.dumps(schema, separators=(",", ":"))) + 1024
    if n + cap > 36864:
        raise ValueError(f"Full originals exceed context:{n}+{cap}")
    return {
        "model": model,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "format": schema,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
        "options": {"num_ctx": 36864, "temperature": 0, "seed": 0, "num_predict": cap},
    }


parse_audit = base.parse_audit


def audit_category(audit):
    return base.audit_category(audit)


def validate_resolution(value, payload, incumbent, alternate):
    """Bind literal locations and validate finite category/claim invariants.

    This does not certify clinical semantics. No reference labels are available.
    """
    modules = value["modules"]
    scope = payload["assessment_scope"]
    issues = []
    if sorted(m["module"] for m in modules) != sorted(scope):
        raise ValueError("Cover every scope module exactly once")
    sentences = base.judge.patient_sentences(payload["nurse_note"])
    clauses = base.judge.numbered_guideline(payload)[1]
    resolved = []
    for m in modules:
        bound = []
        states = []
        for claim in m["claims"]:
            c = claim["guideline_clause"]
            p = claim["patient_sentence"]
            q = claim["other_patient_sentence"]
            if (
                not 1 <= c <= len(clauses)
                or not 0 <= p <= len(sentences)
                or not 0 <= q <= len(sentences)
            ):
                raise ValueError("Claim index outside original sources")
            source, span, _ = clauses[c - 1]
            if source["module"] != m["module"]:
                raise ValueError("Claim cites a different module")
            if not p and claim["state"] != "unknown":
                issues.append("Sentence0 only for a genuinely absent unknown")
            if claim["state"] == "conflict" and (not p or not q):
                issues.append("Conflict needs both patient accounts")
            pt = sentences[p - 1] if p else None
            qt = sentences[q - 1] if q else None
            gt = source["source_text"][span["start"] : span["end"]]
            flags = base.literal_flags(
                claim["statement"], (pt["text"] if pt else "") + (qt["text"] if qt else ""), gt
            )
            issues.extend(flags)
            states.append(claim["state"])
            bound.append(
                {
                    **claim,
                    "source_slot": source["source_slot"],
                    "source_id": source["source_id"],
                    "guideline_span": span,
                    "guideline_quote": gt,
                    "patient_quote": pt["text"] if pt else "",
                    "patient_span": {"start": pt["start"], "end": pt["end"]} if pt else None,
                    "other_patient_quote": qt["text"] if qt else "",
                }
            )
        unknown = m["finding"] == "insufficient"
        if unknown and (not m["missing_fact"].strip() or not set(states) & {"unknown", "conflict"}):
            issues.append(
                "Insufficient module needs a decisive bound unknown/conflict AND missing_fact"
            )
        if not unknown and (m["missing_fact"].strip() or any(st != "supported" for st in states)):
            issues.append(
                "Definite module cannot depend on unknown/conflict claims or a decisive missing fact"
            )
        resolved.append({**m, "claims": bound})
    findings = {m["finding"] for m in modules}
    fitness = (
        "no"
        if "current_restriction" in findings
        else "undetermined"
        if "insufficient" in findings
        else "yes"
    )
    predictions = assignment(payload, incumbent, alternate)
    if sorted(c["proposal"] for c in value["comparisons"]) != ["P", "Q"]:
        issues.append("Compare each historical proposal exactly once")
    for cmp in value["comparisons"]:
        m = next((m for m in modules if m["module"] == cmp["module"]), None)
        if not m or any(not 1 <= i <= len(m["claims"]) for i in cmp["claim_indices"]):
            issues.append("Comparison must cite available claims in its module")
        expect = (
            "retain_category"
            if predictions[cmp["proposal"]]["fitness"] == fitness
            else "reject_category"
        )
        if cmp["disposition"] != expect:
            issues.append("Comparison disposition disagrees with aggregated module conclusion")
    if issues:
        raise ValueError("; ".join(dict.fromkeys(issues)))
    # Construct review fields from one source of truth, instead of asking the
    # model to independently produce conflicting fitness/check/outcome fields.
    checks = []
    mapping = {
        "clear_unconditional": "unconditional_satisfied",
        "clear_conditional": "conditional_qualified",
        "current_restriction": "temporary_restriction",
        "insufficient": "information_missing",
    }
    paragraphs = base.judge.patient_paragraphs(payload["nurse_note"])
    for m in resolved:
        for claim in m["claims"]:
            ps = claim["patient_span"]
            paragraph = next(
                (p["paragraph"] for p in paragraphs if ps and p["start"] <= ps["start"] < p["end"]),
                0,
            )
            checks.append(
                {
                    "module": m["module"],
                    "finding": mapping[m["finding"]],
                    "applicability": "unresolved"
                    if m["finding"] == "insufficient"
                    else "established",
                    "source_slot": claim["source_slot"],
                    "patient_paragraph": paragraph,
                    "comment": claim["statement"],
                    "patient_quote": claim["patient_quote"],
                    "guideline_quote": claim["guideline_quote"],
                    "source_id": claim["source_id"],
                }
            )
    outcome = (
        "temporarily_unfit"
        if fitness == "no"
        else "insufficient_information"
        if fitness == "undetermined"
        else "may_meet_conditional_standard"
        if "clear_conditional" in findings
        else "meets_unconditional_standard"
    )
    review = {
        "fitness": fitness,
        "outcome": outcome,
        "checks": checks,
        "explanation": value["explanation"],
        "missing_information": [
            m["missing_fact"] for m in modules if m["finding"] == "insufficient"
        ],
        "clinical_review_status": "pending",
    }
    return {
        **value,
        "modules": resolved,
        "review": review,
        "validation": "source indices and module/category consistency checked; clinical semantics remain unverified",
    }


def parse_patch(raw, payload, request):
    base.judge.validate_completion(raw, request)
    value = Resolution.model_validate_json(raw["message"]["content"]).model_dump()
    wire = json.loads(request["messages"][1]["content"])
    pred = wire["historical_proposals"]
    # Validation only needs the anonymised predictions; both are already whitelisted.
    # Restore their named order for the deterministic assignment helper.
    from hashlib import sha256

    reverse = int(sha256(payload["nurse_note"].encode()).hexdigest(), 16) % 2
    incumbent = pred["Q"] if reverse else pred["P"]
    alternate = pred["P"] if reverse else pred["Q"]
    return validate_resolution(value, payload, incumbent, alternate)


def select(payload, incumbent, audit, patch):
    review = patch["review"]
    changed = review["fitness"] != incumbent["fitness"]
    return {
        "accepted": changed,
        "reasons": [
            "Source-bound module resolution and comparison checks passed"
            if changed
            else "Validated comparison retains A category"
        ],
        "audit_category": audit_category(audit),
        "proposal_fitness": review["fitness"],
        "fitness": review["fitness"],
        "review": deepcopy(review),
        "clinical_validity": "pending; model interpretations can still be wrong",
    }
