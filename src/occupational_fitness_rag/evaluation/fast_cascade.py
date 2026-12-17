"""Source-only early exit and program-derived P/Q indexing for the fast cascade."""

import json
from copy import deepcopy

from pydantic import Field

from . import comparative_correction_repaired as d2

VERSION = "audit_first_small_grounded_intake_compact_resolution_v1"


class SourceResolution(d2.prior.base.Strict):
    modules: list[d2.prior.Decision] = Field(min_length=1, max_length=2)
    explanation: str = Field(min_length=1, max_length=1300)


def needs_large_intake(extracted, facts, case):
    """Unsupported partial proposals stay omitted; actual conflicts trigger escalation."""
    return (
        extracted.get("status") == "unavailable_fallback_to_template"
        or bool(facts.get("unresolved"))
        or any(f.status == "conflicting" for f in case.facts.values())
    )


def early_exit(audit):
    if not audit:
        return None
    return d2.audit_category(audit)


def patch_request(request, payload):
    request = deepcopy(request)
    schema = request["format"]
    schema["properties"].pop("comparisons", None)
    schema["required"] = [k for k in schema["required"] if k != "comparisons"]
    request["messages"][0]["content"] += """
FINAL OUTPUT CONTRACT: Return only modules and explanation. Do not output
comparisons or claim_indices. Independently resolve every module using the full
original note and guidelines, including decisive missing facts and conflicts.
The program derives P/Q category dispositions and one-based comparison indices
from your settled module evidence. They are not additional model predictions.
All source citation and definite/insufficient evidence requirements still apply.
"""
    return request


def derive_comparisons(value, payload, incumbent, alternate):
    value = SourceResolution.model_validate(value).model_dump()
    kinds = {m["finding"] for m in value["modules"]}
    decisive = (
        "current_restriction"
        if "current_restriction" in kinds
        else "insufficient"
        if "insufficient" in kinds
        else None
    )
    module = next((m for m in value["modules"] if m["finding"] == decisive), value["modules"][0])
    fitness = "no" if decisive == "current_restriction" else "undetermined" if decisive else "yes"
    predictions = d2.prior.assignment(payload, incumbent, alternate)
    value["comparisons"] = [
        {
            "proposal": key,
            "disposition": "retain_category"
            if prediction["fitness"] == fitness
            else "reject_category",
            "module": module["module"],
            "claim_indices": list(range(1, len(module["claims"]) + 1)),
            "category_reason": module["reason"],
        }
        for key, prediction in predictions.items()
    ]
    # Preserve all original source binding, uncertainty and semantic invariants.
    result = d2.prior.validate_resolution(value, payload, incumbent, alternate)
    result["comparison_encoding"] = "program-derived from settled source-bound module claims"
    return result


def parse_patch(raw, payload, request, incumbent, alternate):
    d2.prior.base.judge.validate_completion(raw, request)
    return derive_comparisons(json.loads(raw["message"]["content"]), payload, incumbent, alternate)
