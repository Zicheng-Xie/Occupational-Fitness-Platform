"""D2: explicit P/Q keys, constrained local indices, uniform legacy replay.

Legacy normalisation changes only the local array-index convention when a zero
makes that convention observable. No fitness/reference label is consulted.
"""

import json
from copy import deepcopy
from typing import Annotated

from pydantic import Field

from . import comparative_correction as prior

VERSION = "q36_comparative_d2_fixed_pq_local_indices"
ModuleAudit, Premise = prior.ModuleAudit, prior.Premise
safe_prediction, parse_audit, audit_category, select = (
    prior.safe_prediction,
    prior.parse_audit,
    prior.audit_category,
    prior.select,
)


class ComparisonBody(prior.base.Strict):
    module: str
    claim_indices: list[Annotated[int, Field(ge=1, le=5)]] = Field(min_length=1, max_length=5)
    category_reason: str = Field(min_length=1, max_length=650)


class BothComparisons(prior.base.Strict):
    P: ComparisonBody
    Q: ComparisonBody


class FixedResolution(prior.base.Strict):
    modules: list[prior.Decision] = Field(min_length=1, max_length=2)
    comparisons: BothComparisons
    explanation: str = Field(min_length=1, max_length=1300)


def build_request(payload, model, count_tokens, **kwargs):
    if kwargs.get("incumbent") is None:
        return prior.build_request(payload, model, count_tokens, **kwargs)
    req = prior.build_request(payload, model, lambda text: 0, **kwargs)
    schema = FixedResolution.model_json_schema()
    for cls in ["Decision", "ComparisonBody"]:
        schema["$defs"][cls]["properties"]["module"] = {
            "type": "string",
            "enum": payload["assessment_scope"],
        }
    schema["properties"]["modules"].update(
        minItems=len(payload["assessment_scope"]), maxItems=len(payload["assessment_scope"])
    )
    props = schema["$defs"]["Claim"]["properties"]
    props["guideline_clause"]["maximum"] = len(prior.base.judge.numbered_guideline(payload)[1])
    for name in ["patient_sentence", "other_patient_sentence"]:
        props[name]["maximum"] = len(prior.base.judge.patient_sentences(payload["nurse_note"]))
    req["format"] = schema
    req["messages"][0]["content"] += """
OUTPUT CONTRACT UPDATE: comparisons is an object with exactly P and Q keys;
never a list. Each key evaluates that same named input proposal. Do NOT produce
proposal or disposition fields; the program computes category agreement from
settled module findings, preventing duplicate contradictory labels. category_reason
must discuss final-category support, not only a flaw in an old explanation.
claim_indices are ONE-BASED LOCAL positions in the selected output module.claims:
if a module has 2 claims, only [1], [2] or [1,2] are valid. Never use 0. These are
NOT patient sentence IDs, global guideline clause IDs or source slots. For each
P/Q comparison select the module providing the decisive support or counterexample,
then select the numbered positions within that module's own claims list.
For 2 modules, positions restart at1 in each module. Evaluate P and Q separately
even if they have the same conclusion. Source IDs still use the supplied global
patient sentence and guideline clause index. Do not copy indices from old responses.
"""
    size = count_tokens("".join(m["content"] for m in req["messages"]) + json.dumps(schema)) + 1024
    if size + req["options"]["num_predict"] > 36864:
        raise ValueError("Full-original repaired request exceeds context")
    return req


def incumbent_pair(payload, request):
    wire = json.loads(request["messages"][1]["content"])
    pred = wire["historical_proposals"]
    from hashlib import sha256

    reverse = int(sha256(payload["nurse_note"].encode()).hexdigest(), 16) % 2
    return (pred["Q"], pred["P"]) if reverse else (pred["P"], pred["Q"])


def category(value):
    kinds = {m["finding"] for m in value["modules"]}
    return (
        "no"
        if "current_restriction" in kinds
        else "undetermined"
        if "insufficient" in kinds
        else "yes"
    )


def validate_fixed(value, payload, incumbent, alternate):
    fixed = FixedResolution.model_validate(value).model_dump()
    comparisons = fixed.pop("comparisons")
    pred = prior.assignment(payload, incumbent, alternate)
    new = category(fixed)
    fixed["comparisons"] = [
        {
            "proposal": key,
            **comparisons[key],
            "disposition": "retain_category" if pred[key]["fitness"] == new else "reject_category",
        }
        for key in ["P", "Q"]
    ]
    out = prior.validate_resolution(fixed, payload, incumbent, alternate)
    out["comparison_encoding"] = "fixed P/Q object; category agreement derived by program"
    return out


def parse_patch(raw, payload, request):
    prior.base.judge.validate_completion(raw, request)
    value = json.loads(raw["message"]["content"])
    incumbent, alternate = incumbent_pair(payload, request)
    return validate_fixed(value, payload, incumbent, alternate)


def replay_legacy(raw, payload, request):
    """Revalidate every cached response, without case/score-dependent selection."""
    prior.base.judge.validate_completion(raw, request)
    value = prior.Resolution.model_validate_json(raw["message"]["content"]).model_dump()
    original = deepcopy(value)
    changes = []
    # Module-wide inference is allowed only when an explicit0 proves a zero-based
    # encoding and every cited number is valid in that convention. Ambiguous
    # [1] by itself remains one-based; we never guess an alternative citation.
    for module in value["modules"]:
        group = [c for c in value["comparisons"] if c["module"] == module["module"]]
        indices = [i for c in group for i in c["claim_indices"]]
        if 0 in indices:
            if not all(0 <= i < len(module["claims"]) for i in indices):
                raise ValueError("Mixed or invalid legacy claim-index bases; model repair required")
            for c in group:
                c["claim_indices"] = [i + 1 for i in c["claim_indices"]]
            changes.append(
                {
                    "module": module["module"],
                    "operation": "zero_based_to_one_based",
                    "old_indices": indices,
                }
            )
    incumbent, alternate = incumbent_pair(payload, request)
    out = prior.validate_resolution(value, payload, incumbent, alternate)
    out["normalization"] = changes
    out["legacy_response_unchanged"] = original
    return out
