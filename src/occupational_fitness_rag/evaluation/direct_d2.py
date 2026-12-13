"""Direct Top10 D2 adaptation; no historical screening alters evidence."""

import json

from . import comparative_correction_repaired as d2

VERSION = "q35_q4_top10_direct_d2_v1"
ModuleAudit, Premise = d2.ModuleAudit, d2.Premise
safe_prediction, parse_audit = d2.safe_prediction, d2.parse_audit
audit_category, parse_patch = d2.audit_category, d2.parse_patch


def build_request(payload, model, count_tokens, **kwargs):
    request = d2.build_request(payload, model, lambda _: 0, **kwargs)
    request["messages"][0]["content"] += """
DIRECT EXPERIMENT CONTRACT: inspect the complete case and ALL original Top10
passages supplied here, in their frozen original order. This experiment performs
NO evidence filtering. The historical proposals are this SAME model's DIRECT
and SCREENED judgments in counterbalanced P/Q order; both are fallible opinions,
not reference answers or proof. Bind all new claims to CURRENT original patient
sentences and guideline clauses. Do not copy old source slots. No selection
reasons, other model's observations/predictions, scores or correct-case lists are
provided. Your independent premise audit is newly generated for this experiment.
"""
    size = (
        count_tokens(
            "".join(m["content"] for m in request["messages"]) + json.dumps(request["format"])
        )
        + 1024
    )
    if size + request["options"]["num_predict"] > 36864:
        raise ValueError("Complete direct D2 sources exceed context; truncation forbidden")
    return request


def select(payload, incumbent, audit, patch):
    gate = d2.select(payload, incumbent, audit, patch)
    gate["reasons"] = [
        s.replace("A category", "historical DIRECT category") for s in gate["reasons"]
    ]
    return gate
