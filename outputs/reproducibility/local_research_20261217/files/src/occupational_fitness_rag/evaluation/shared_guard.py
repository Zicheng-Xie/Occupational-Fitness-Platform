"""Opt-in shared observations and source-bound consistency checks.

No reference labels, rule outcomes, or automatic fitness decisions. Conditions
are a review-pending formalisation of supplied clauses, not clinical authority.
An unindexed fact is unknown; it is never inferred absent or false.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from occupational_fitness_rag.case_intake.verified_facts import build_verified_facts
from occupational_fitness_rag.evaluation import retrieval_judgment as judge

VERSION = "shared_source_guard_v3"
TOKEN_COUNTER = None


def installed_qwen_counter(info):
    """Pinned installed BPE and qwen35 segmentation, no new weights.

    Pattern: ggml-org/llama.cpp src/llama-vocab.cpp QWEN35.
    Chat wrapper allowance and feedback upper bound are reserved separately.
    """
    from tokenizers import Regex, Tokenizer, models, pre_tokenizers

    assert info["tokenizer.ggml.pre"] == "qwen35"
    vocab = {t: i for i, t in enumerate(info["tokenizer.ggml.tokens"])}
    merges = [tuple(p.split(" ", 1)) for p in info["tokenizer.ggml.merges"]]
    tokenizer = Tokenizer(models.BPE(vocab, merges))
    pattern = (
        r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?[\p{L}\p{M}]+|\p{N}|"
        r" ?[^\s\p{L}\p{M}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"
    )
    tokenizer.pre_tokenizer = pre_tokenizers.Sequence(
        [
            pre_tokenizers.Split(Regex(pattern), behavior="isolated"),
            pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False),
        ]
    )
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


def normalise_duration(proposal, text):
    p = deepcopy(proposal)
    field, quote = p.get("field", ""), p.get("quote", "")
    scales = {
        "diabetes.severe_hypoglycaemic_event.weeks_since_last": {
            "day": Fraction(1, 7),
            "week": Fraction(1),
        },
        "blackout.years_since_last_event": {"month": Fraction(1, 12), "year": Fraction(1)},
    }.get(field)
    if not scales or not quote or quote not in text or type(p.get("value")) not in (float, int):
        return p
    matches = [
        (n, u.lower().rstrip("s"))
        for n, u in re.findall(r"\b(\d+(?:\.\d+)?)\s*(days?|weeks?|months?|years?)\b", quote, re.I)
    ]
    values = [Fraction(n) * scales[u] for n, u in matches if u in scales]
    if len(values) == 1 and abs(float(values[0]) - p["value"]) <= 0.005:
        p["value"] = float(values[0])
    return p


def shared_facts(text, specs, modules, audits):
    """Whitelist observations only; never forward audit explanations or outcomes."""
    combined = {"proposals": [], "semantic_review": {"source_observations": []}}
    for audit in audits:
        for key, values in (
            ("proposals", audit.get("proposals", [])),
            (
                "source_observations",
                audit.get("semantic_review", {}).get("source_observations", []),
            ),
        ):
            for item in values:
                clean = {
                    k: item[k]
                    for k in (
                        "field",
                        "value",
                        "quote",
                        "source_start",
                        "subject",
                        "certainty",
                        "temporality",
                        "status",
                    )
                    if k in item
                }
                clean = normalise_duration(clean, text)
                target = (
                    combined["proposals"]
                    if key == "proposals"
                    else combined["semantic_review"][key]
                )
                target.append(clean)
    result = build_verified_facts(text, specs, modules, combined)
    result["version"] = VERSION
    for i, fact in enumerate(result["facts"], 1):
        fact["fact_id"] = f"F{i}"
    return result


# Explicit semantic roles. In particular, may_meet_conditional_standard from
# the old rule book is NEVER read: it conflates exclusion and permission.
ROLES = {
    "HTN-COM-UNCONDITIONAL-001": "unconditional_exclusion",
    "HTN-COM-CONDITIONAL-001": "conditional_prerequisites",
    "BLK-COM-UNDIAGNOSED-001": "current_restriction",
    "BLK-COM-VASOVAGAL-EXCEPTION-001": "permission_condition",
    "BLK-COM-UNCERTAIN-UNCONDITIONAL-001": "unconditional_exclusion",
    "BLK-COM-SINGLE-WAIT-001": "current_restriction",
    "BLK-COM-RECURRENT-WAIT-001": "current_restriction",
    "BLK-COM-CONDITIONAL-ELIGIBILITY-001": "conditional_prerequisites",
    "VIS-COM-ACUITY-UNCONDITIONAL-001": "unconditional_exclusion",
    "VIS-COM-ACUITY-CONDITIONAL-001": "conditional_prerequisites",
    "VIS-COM-FIELD-UNCONDITIONAL-001": "unconditional_exclusion",
    "VIS-COM-FIELD-CONDITIONAL-001": "conditional_prerequisites",
    "VIS-COM-MONOCULAR-001": "unconditional_exclusion",
    "VIS-COM-MONOCULAR-CONDITIONAL-001": "conditional_prerequisites",
    "VIS-COM-DIPLOPIA-001": "current_restriction",
    "HEAR-COM-AUDIOMETRY-MISSING-001": "evidence_requirement",
    "HEAR-COM-UNCONDITIONAL-001": "unconditional_exclusion",
    "HEAR-COM-CONDITIONAL-AID-001": "conditional_prerequisites",
    "HEAR-COM-INDIVIDUAL-ASSESSMENT-001": "further_assessment",
    "DM-COM-DIET-001": "permission_condition",
    "DM-COM-NONINSULIN-001": "unconditional_exclusion",
    "DM-COM-NONINSULIN-CONDITIONAL-001": "conditional_prerequisites",
    "DM-COM-INSULIN-001": "unconditional_exclusion",
    "DM-COM-SEVERE-HYPO-WAIT-001": "current_restriction",
    "DM-COM-INSULIN-CONDITIONAL-001": "conditional_prerequisites",
    "DM-COM-ACUTE-UNSTABLE-001": "current_restriction",
}

# These constrain what kind of claim a clause can support, never which fitness
# answer the patient receives. Every role retains unknown/not-applicable states.
NEUTRAL_FINDINGS = ["information_missing", "not_applicable", "context_only"]
ROLE_FINDINGS = {
    "unconditional_exclusion": ["unconditional_satisfied", "unconditional_excluded"],
    "conditional_prerequisites": ["conditional_qualified", "conditional_not_established"],
    "current_restriction": ["current_restriction"],
    "permission_condition": ["permission_established"],
    "evidence_requirement": ["further_assessment_required"],
    "further_assessment": ["further_assessment_required"],
}


def source_condition(rule):
    """Keep legacy rules unchanged; repair a source-verified OR in this adapter.

    AFTD2022-BLK-COM-002 says a well-defined provoking factor OR a situation
    unlikely to recur while driving, not a requirement for both. This is a
    clause-level correction, independent of patient IDs or reference labels.
    """
    if rule["rule_id"] == "BLK-COM-VASOVAGAL-EXCEPTION-001":
        return {
            "all": [
                {"field": "blackout.diagnosis", "operator": "==", "value": "vasovagal_syncope"},
                {
                    "any": [
                        {
                            "field": "blackout.provoking_factor_well_defined",
                            "operator": "==",
                            "value": True,
                        },
                        {
                            "field": "blackout.recurrence_while_driving_unlikely",
                            "operator": "==",
                            "value": True,
                        },
                    ]
                },
            ]
        }
    return deepcopy(rule["condition"])


def bind_contracts(payload, rules, catalogue):
    """Bind only complete canonical clause text inside an unchanged Top10 slot.

    Source ID/covered-ID alone is insufficient. Whitespace normalisation is the
    only allowed text change. Partial clauses remain evidence gaps.
    """
    anchors = {u["source_id"]: u for u in catalogue["units"]}
    contracts, gaps = [], []
    for rule in rules:
        rid = rule["rule_id"]
        if rid not in ROLES or rule["module"] not in payload["assessment_scope"]:
            continue
        bindings = []
        for sid in rule["source_ids"]:
            for source in payload["guideline_evidence"]:
                loc = judge.locate(anchors[sid]["evidence_text"], source["source_text"])
                if loc:
                    bindings.append(
                        {
                            "source_id": sid,
                            "source_slot": source["source_slot"],
                            "start": loc["start"],
                            "end": loc["end"],
                            "text_sha256": source["text_sha256"],
                        }
                    )
                    break
        if len(bindings) != len(rule["source_ids"]):
            gaps.append(
                {
                    "contract_id": rid,
                    "status": "evidence_gap",
                    "missing_source_ids": [
                        sid
                        for sid in rule["source_ids"]
                        if sid not in {b["source_id"] for b in bindings}
                    ],
                }
            )
            continue
        contracts.append(
            {
                "contract_id": rid,
                "module": rule["module"],
                "role": ROLES[rid],
                "condition": source_condition(rule),
                "gate": rule.get("gate"),
                "bindings": bindings,
            }
        )
    return contracts, gaps


def truth(node, facts, contracts=None, stack=()):
    """Exact numerical and Kleene logic; no licensing outcome is returned."""
    if not node:
        return True
    if "all" in node or "any" in node:
        op = "all" if "all" in node else "any"
        values = [truth(x, facts, contracts, stack) for x in node[op]]
        if op == "all":
            return False if False in values else None if None in values else True
        return True if True in values else None if None in values else False
    if "triggered_rule" in node:
        rid = node["triggered_rule"]
        if rid in stack or rid not in (contracts or {}):
            return None
        c = contracts[rid]
        return truth(
            {"all": [c.get("gate") or {"all": []}, c["condition"]]}, facts, contracts, (*stack, rid)
        )
    f = facts.get(node["field"])
    if not f or f.get("value") is None or f.get("status", "present") != "present":
        return None
    value, expected, op = f["value"], node["value"], node["operator"]
    if op == "==":
        if isinstance(value, bool) != isinstance(expected, bool):
            return None
        return value == expected
    if op == "in":
        return value in expected
    if op == "set_equals":
        return set(value) == set(expected)
    if op in {"worse_than_snellen", "at_least_snellen"}:
        a, b = Fraction(str(value)), Fraction(str(expected))
        return a < b if op == "worse_than_snellen" else a >= b
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    if node.get("unit") and node["unit"] != f.get("unit"):
        return None
    a, b = Decimal(str(value)), Decimal(str(expected))
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Check(Strict):
    contract_id: str
    source_slot: int = Field(ge=1, le=10)
    patient_paragraph: int = Field(ge=0, le=100)
    applicability: Literal["established", "unresolved", "not_applicable"]
    condition_truth: Literal["true", "false", "unknown"]
    finding: Literal[
        "unconditional_satisfied",
        "unconditional_excluded",
        "conditional_qualified",
        "permission_established",
        "conditional_not_established",
        "further_assessment_required",
        "current_restriction",
        "information_missing",
        "not_applicable",
        "context_only",
    ]
    fact_ids: list[str] = Field(max_length=12)
    comment: str = Field(min_length=1, max_length=400)


class ModuleDecision(Strict):
    module: str
    pathway: Literal["unconditional", "conditional", "restricted", "unresolved"]


class Review(Strict):
    checks: list[Check] = Field(min_length=1, max_length=8)
    modules: list[ModuleDecision] = Field(min_length=1, max_length=5)
    fitness: Literal["yes", "no", "undetermined"]
    outcome: Literal[
        "meets_unconditional_standard",
        "may_meet_conditional_standard",
        "temporarily_unfit",
        "does_not_meet_standard",
        "insufficient_information",
    ]
    explanation: str = Field(min_length=20, max_length=1600)
    missing_information: list[str] = Field(max_length=12)


SYSTEM = (
    judge.SYSTEM
    + """
Additional experimental output contract:
Use the shared source-grounded partial observations, the complete note and all
Top10 originals. For each requested module report the pathway independently.
Normal findings in another module cannot cancel a current restriction.
condition_contracts are review-pending formalised predicates of the bound source
text, NOT rule-engine decisions. Verify applicability and the original clause.
They cover only part of the guideline. 'uncovered' is a valid contract_id for a
check that needs original evidence outside this registry; still cite a source_slot.
Use fact_ids to cite indexed observations; use patient_paragraph for raw-note
facts not indexed. No index entry does NOT mean absent, false or a required test.
condition_truth reports the whole predicate including gate (true/false/unknown).
An unconditional exclusion does not establish a current all-pathway restriction.
A conditional possibility or a performed assessment does not prove permission.
Record missing or unresolved prerequisites explicitly. Do not force yes/no when
neither is supported. Do not infer clinical persistence from one high reading.
Return concise structured checks, per-module pathways and your final proposal.
The finding is the PATIENT'S result, not the type or title of the clause:
- conditional_qualified means ALL applicable prerequisites are established true.
- permission_established means a permission_condition or exemption clause is
  established for this module. It does NOT claim a conditional licence and does
  NOT clear another unresolved module. Use it for the vasovagal exception or
  diet/exercise-only permission when the supplied original supports it.
- conditional_not_established means conditional prerequisites fail or remain unknown.
- further_assessment_required means a clause calls for further assessment; it does
  not mean that assessment passed or either licence pathway is finally excluded.
- unconditional_satisfied means this patient's unconditional requirement is met;
  unconditional_excluded means the patient's unconditional exclusion predicate is true.
Module pathway is the patient's SUPPORTED CURRENT STATE: unconditional means
unconditional requirements are satisfied, conditional means conditional requirements
are established, restricted means a current restriction is established, unresolved
means neither permission nor a current restriction can be established. It is NOT
the heading of the clause being discussed. Keep the module states and aggregate
consistent without inventing facts to make them agree.
"""
)


def output_schema(payload):
    """Bind finding vocabulary to supplied clause roles without choosing a label."""
    schema = Review.model_json_schema()
    schema["$defs"]["ModuleDecision"]["properties"]["module"]["enum"] = payload["assessment_scope"]
    base = schema["$defs"]["Check"]
    base["properties"]["source_slot"]["maximum"] = len(payload["guideline_evidence"])
    base["properties"]["patient_paragraph"]["maximum"] = len(
        judge.patient_paragraphs(payload["nurse_note"])
    )
    branches = []
    for role, findings in ROLE_FINDINGS.items():
        ids = sorted(c["contract_id"] for c in payload["condition_contracts"] if c["role"] == role)
        if not ids:
            continue
        branch = deepcopy(base)
        branch["properties"]["contract_id"] = {"type": "string", "enum": ids}
        branch["properties"]["finding"] = {"type": "string", "enum": findings + NEUTRAL_FINDINGS}
        branches.append(branch)
    uncovered = deepcopy(base)
    uncovered["properties"]["contract_id"] = {"type": "string", "enum": ["uncovered"]}
    branches.append(uncovered)
    schema["$defs"]["Check"] = {"anyOf": branches}
    return schema


def build_request(payload, model, cap=3072, feedback=None):
    schema = output_schema(payload)
    wire = {k: v for k, v in payload.items() if k != "nurse_note"}
    wire["nurse_note_paragraphs"] = judge.patient_paragraphs(payload["nurse_note"])
    # Deduplicate audit metadata, never clinical text: exact quotations already
    # occur in the complete note and original guideline passages below.
    wire["patient_fact_observations"] = [
        {
            **{k: f[k] for k in ("fact_id", "field", "value", "unit")},
            "note_offsets": [{"start": s["start"], "end": s["end"]} for s in f["spans"]],
        }
        for f in payload["patient_fact_observations"]
    ]
    wire["condition_contracts"] = [
        {
            **{k: c[k] for k in ("contract_id", "module", "role", "condition", "gate")},
            "source_slots": sorted({b["source_slot"] for b in c["bindings"]}),
        }
        for c in payload["condition_contracts"]
    ]
    system = SYSTEM
    if feedback:
        system += "\nValidation feedback for the same originals (no answer supplied):\n" + feedback
    content = json.dumps(wire, ensure_ascii=False, separators=(",", ":"))
    combined = SYSTEM + content + json.dumps(schema, separators=(",", ":"))
    bound = (TOKEN_COUNTER(combined) if TOKEN_COUNTER else len(combined.encode())) + 2048
    if feedback:
        bound += len(feedback.encode()) + 128
    if bound + cap > 36864:
        raise ValueError(f"Context budget blocked: {bound}+{cap}>36864; no originals truncated")
    return {
        "model": model,
        "stream": False,
        "think": False,
        "format": schema,
        "keep_alive": "5m",
        "options": {"temperature": 0, "seed": 0, "num_ctx": 36864, "num_predict": cap},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
    }


def parse(raw, payload, request):
    judge.validate_completion(raw, request)
    review = Review.model_validate_json(raw["message"]["content"]).model_dump()
    if sorted(x["module"] for x in review["modules"]) != sorted(payload["assessment_scope"]):
        raise ValueError("Each requested module must occur exactly once")
    paragraphs = judge.patient_paragraphs(payload["nurse_note"])
    contracts = {c["contract_id"]: c for c in payload["condition_contracts"]}
    ids = {f["fact_id"] for f in payload["patient_fact_observations"]}
    for c in review["checks"]:
        if c["source_slot"] > len(payload["guideline_evidence"]) or c["patient_paragraph"] > len(
            paragraphs
        ):
            raise ValueError("Citation outside supplied originals")
        if c["patient_paragraph"] == 0 and c["applicability"] != "unresolved":
            raise ValueError(
                "Established or not-applicable checks must cite a real patient paragraph"
            )
        if not set(c["fact_ids"]) <= ids:
            raise ValueError("Unknown fact_id")
        if c["contract_id"] != "uncovered":
            if c["contract_id"] not in contracts or c["source_slot"] not in {
                b["source_slot"] for b in contracts[c["contract_id"]]["bindings"]
            }:
                raise ValueError("Contract not bound to selected original slot")
    return review


def validate(review, payload):
    """Return concrete contradictions and separate unchecked-coverage warnings."""
    violations, warnings = [], []
    facts = {f["field"]: f for f in payload["patient_fact_observations"]}
    contracts = {c["contract_id"]: c for c in payload["condition_contracts"]}

    def flag(code, check=None, **detail):
        violations.append({"code": code, "check": check, **detail})

    for i, check in enumerate(review["checks"], 1):
        rid = check["contract_id"]
        if rid not in contracts:
            warnings.append({"code": "uncovered_semantic_claim", "check": i})
            continue
        c = contracts[rid]
        if check["finding"] not in ROLE_FINDINGS[c["role"]] + NEUTRAL_FINDINGS:
            flag("finding_not_supported_by_clause_role", i, contract_id=rid, role=c["role"])
        actual = truth({"all": [c.get("gate") or {"all": []}, c["condition"]]}, facts, contracts)
        if actual is not None and check["condition_truth"] != ("true" if actual else "false"):
            # A raw-note fact may establish an unknown indexed predicate, but
            # cannot invert a fully source-proven numerical/boolean expression.
            flag(
                "predicate_contradiction",
                i,
                contract_id=rid,
                computed_truth=actual,
                condition=c["condition"],
                gate=c.get("gate"),
                bindings=c["bindings"],
            )
        elif actual is None:
            warnings.append(
                {"code": "partial_index_cannot_verify_predicate", "check": i, "contract_id": rid}
            )
        if check["finding"] in {
            "conditional_qualified",
            "permission_established",
            "current_restriction",
        } and (check["condition_truth"] != "true" or check["applicability"] != "established"):
            flag("finding_requires_established_true_condition", i, contract_id=rid)
        if check["finding"] == "unconditional_excluded" and (
            check["condition_truth"] != "true" or check["applicability"] != "established"
        ):
            flag("exclusion_requires_established_true_predicate", i, contract_id=rid)
        if (
            check["finding"] == "unconditional_satisfied"
            and c["role"] == "unconditional_exclusion"
            and check["condition_truth"] == "true"
        ):
            flag("satisfied_finding_contradicts_triggered_exclusion", i, contract_id=rid)
        if check["finding"] == "current_restriction" and c["role"] in {
            "unconditional_exclusion",
            "conditional_prerequisites",
            "further_assessment",
            "evidence_requirement",
        }:
            flag(
                "clause_role_does_not_establish_all_pathway_restriction",
                i,
                contract_id=rid,
                role=c["role"],
            )
        if check["finding"] == "conditional_qualified" and c["role"] != "conditional_prerequisites":
            flag("conditional_permission_requires_conditional_clause", i, contract_id=rid)
        if check["finding"] == "permission_established" and c["role"] != "permission_condition":
            flag("permission_requires_permission_or_exemption_clause", i, contract_id=rid)
    pathways = [m["pathway"] for m in review["modules"]]
    if review["fitness"] == "yes" and any(x in {"restricted", "unresolved"} for x in pathways):
        flag("positive_aggregate_with_unresolved_or_restricted_module")
    if review["fitness"] == "yes" and any(
        c["finding"] == "current_restriction" and c["applicability"] == "established"
        for c in review["checks"]
    ):
        flag("positive_aggregate_cancels_current_restriction")
    if review["fitness"] == "no" and "restricted" not in pathways:
        flag("negative_aggregate_without_reported_current_restriction")
    if review["fitness"] == "undetermined" and "restricted" in pathways:
        flag("uncertainty_cancels_reported_current_restriction")
    expected = {
        "meets_unconditional_standard": "yes",
        "may_meet_conditional_standard": "yes",
        "temporarily_unfit": "no",
        "does_not_meet_standard": "no",
        "insufficient_information": "undetermined",
    }
    if expected[review["outcome"]] != review["fitness"]:
        flag("fitness_outcome_inconsistent")
    return {
        "violations": violations,
        "warnings": warnings,
        "status": "constraint_failed"
        if violations
        else "checked_with_unverified_semantics"
        if warnings
        else "checked",
        "clinical_validation": "not_established",
    }


def correction_feedback(report):
    # No gold, previous predictions or target fitness. Only observed failures.
    return json.dumps(
        {
            "observed_violations": report["violations"],
            "instruction": "Reassess these concrete contradictions against the SAME complete originals. Do not invent missing facts. Return one complete revised proposal.",
        },
        separators=(",", ":"),
    )
