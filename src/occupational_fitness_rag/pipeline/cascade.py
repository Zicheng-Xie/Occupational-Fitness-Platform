"""Online adapter for d7d8a7c C100. Only note, verified facts and retrieved sources enter inference."""

from hashlib import sha256

from ..evaluation import clinical_review_support as support
from ..evaluation import fast_cascade as cascade
from ..evaluation import retrieval_judgment as judge
from ..schemas.workflow import LocalModelJudgment, Outcome


def review(client, data, trace):
    model = client.config.model
    sources = [
        dict(s, source_slot=i, text_sha256=sha256(s["source_text"].encode()).hexdigest())
        for i, s in enumerate(data["guideline_evidence"], 1)
    ]
    base = dict(
        data,
        assessment_scope=data["modules"],
        guideline_evidence=sources,
        cross_reference_audit=data.get("cross_reference_audit", []),
    )
    catalogue = {
        "units": [dict(s, condition=s["module"], evidence_text=s["source_text"]) for s in sources]
    }
    payload = support.augment(base, catalogue)
    trace.update(method=cascade.VERSION, model=model, route="audit")

    def count(text):
        # Local Ollama has no research tokenizer. Verify actual usage in each upstream parser.
        return len(text.encode())

    def stage(build, parse):
        feedback = ""
        for attempt in range(2):
            request = build()
            request["options"]["num_ctx"] = client.config.context_length
            if attempt:
                request["messages"][0]["content"] += "\nCorrect this validation error: " + feedback
            raw = client.chat(request)
            try:
                return parse(raw, request)
            except ValueError as exc:
                if attempt:
                    raise
                feedback = str(exc)[:500]

    d2 = cascade.d2
    audit = trace["audit"] = stage(
        lambda: d2.build_request(payload, model, count, cap=3072),
        lambda raw, req: d2.parse_audit(raw, payload, req),
    )
    category = cascade.early_exit(audit)
    if category:
        trace.update(route="audit_exit", fitness=category)
        modules = audit["modules"]
        findings = {
            m["finding"] for m in modules if m["applicable"] and d2.prior.base.module_supported(m)
        }
        if category == "no":
            outcome = (
                Outcome.DOES_NOT_MEET if "both_pathways_excluded" in findings else Outcome.TEMPORARY
            )
        elif category == "yes":
            outcome = Outcome.CONDITIONAL if "conditional_qualified" in findings else Outcome.MEETS
        else:
            outcome = Outcome.INSUFFICIENT
        explanation = " ".join(m["reason"] for m in modules)
        ids = [p["source_id"] for m in modules for p in m["premises"]]
    else:
        trace["route"] = "complex_pq"
        if len(data["modules"]) > 2:
            raise ValueError("C100 comparative review supports at most two modules")
        alternate = trace["m1"] = stage(
            lambda: judge.build_request(base, model, 36864),
            lambda raw, req: judge.parse_review(raw, base, req),
        )
        incumbent = trace["a"] = stage(
            lambda: support.build_request(payload, model, count),
            lambda raw, req: judge.parse_review(raw, payload, req),
        )
        a, b = [d2.safe_prediction({"result": r}) for r in (incumbent, alternate)]
        patch = trace["patch"] = stage(
            lambda: cascade.patch_request(
                d2.build_request(payload, model, count, audit=audit, incumbent=a, alternative=b),
                payload,
            ),
            lambda raw, req: cascade.parse_patch(raw, payload, req, a, b),
        )
        result = d2.select(payload, a, audit, patch)["review"]
        trace["fitness"] = result["fitness"]
        outcome, explanation = result["outcome"], result["explanation"]
        ids = [check["source_id"] for check in result["checks"]]
    trace["proposed_outcome"] = outcome
    if data.get("required_missing_fields") and outcome != Outcome.INSUFFICIENT:
        trace["review_required"] = data["required_missing_fields"]
        outcome = Outcome.INSUFFICIENT
        explanation = (
            "Required clinical fields remain unverified. Confirm the missing "
            "information against the original record before deciding fitness."
        )
    return LocalModelJudgment(
        assessment_outcome=outcome,
        explanation=explanation[:700],
        source_ids=list(dict.fromkeys(ids)),
    )
