"""Separate fixed100 evaluation; never calls any local model."""

import sys
from statistics import mean

from tools import run_aftd100_q36_accuracy as exp


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def ensure_finished(stage, manifest):
    assert (exp.OUT / f"{stage}_inference_complete.json").exists(), (
        "All100 must finish before labels"
    )
    for item in manifest["inputs"]:
        r = exp.read(exp.OUT / "records" / stage / item["case_id"] / "final.json")
        assert r.get("result") is not None or r["status"] == "failed"


def metrics(rows, arm):
    correct = sum(r[arm]["matches_reference"] is True for r in rows)
    valid = sum(r[arm]["fitness"] is not None for r in rows)
    classes = {}
    for label in ("yes", "no", "undetermined"):
        actual = sum(r["reference"] == label for r in rows)
        predicted = sum(r[arm]["fitness"] == label for r in rows)
        tp = sum(r["reference"] == r[arm]["fitness"] == label for r in rows)
        classes[label] = {
            "actual": actual,
            "predicted": predicted,
            "correct": tp,
            "f1": 2 * tp / (actual + predicted) if actual + predicted else 0,
        }
    return {
        "correct": correct,
        "denominator": 100,
        "accuracy_all": correct / 100,
        "valid": valid,
        "failed": 100 - valid,
        "classes": classes,
        "macro_f1": mean(c["f1"] for c in classes.values()),
        "false_fit_reference_unfit": sum(
            r["reference"] == "no" and r[arm]["fitness"] == "yes" for r in rows
        ),
        "mean_seconds": mean(r[arm]["seconds"] for r in rows),
        "api_calls": sum(r[arm]["calls"] for r in rows),
        "requires_review": sum(r[arm]["status"] == "requires_review" for r in rows),
    }


def score(stage):
    manifest = exp.read(exp.OUT / "manifest.json")
    ensure_finished(stage, manifest)
    gold = {
        r["case_id"]: r for r in exp.read(exp.legacy.DATA / "reference/answer_key.json")["cases"]
    }
    label_map = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows = []
    for item in manifest["inputs"]:
        cid = item["case_id"]
        assert item["sha256"] == gold[cid]["input_sha256"]
        baseline = exp.read(exp.m1.OUT / "records" / cid / "prerouted.json")
        assert baseline["model_digest"] == manifest["model_digest"]
        folder = exp.OUT / "records" / stage / cid
        candidate = exp.read(folder / "final.json")
        judgment = exp.read(folder / "judgment.json")
        audit = exp.read(folder / "audit.json") if (folder / "audit.json").exists() else {}
        row = {
            "case_id": cid,
            "modules": item["modules"],
            "reference": label_map[gold[cid]["reference_label"]],
        }
        for arm, record, wall, calls in (
            ("m1", baseline, seconds(baseline), len(baseline["attempts"])),
            (
                stage,
                candidate,
                seconds(judgment) + seconds(audit),
                len(judgment["attempts"]) + len(audit.get("attempts", [])),
            ),
        ):
            prediction = (record.get("result") or {}).get("fitness")
            row[arm] = {
                "fitness": prediction,
                "matches_reference": prediction == row["reference"] if prediction else None,
                "status": record["status"],
                "seconds": wall,
                "calls": calls,
            }
        rows.append(row)
    summary = {arm: metrics(rows, arm) for arm in ("m1", stage)}
    assert summary["m1"]["correct"] == 83 and summary["m1"]["valid"] == 100
    gain = sum(
        r["m1"]["matches_reference"] is False and r[stage]["matches_reference"] is True
        for r in rows
    )
    loss = sum(
        r["m1"]["matches_reference"] is True and r[stage]["matches_reference"] is False
        for r in rows
    )
    goal = (
        summary[stage]["valid"] == 100
        and summary[stage]["correct"] > 83
        and summary[stage]["false_fit_reference_unfit"]
        <= summary["m1"]["false_fit_reference_unfit"]
    )
    exp.save(
        exp.OUT / f"results_{stage}.json",
        {
            "summary": summary,
            "rows": rows,
            "goal_met": goal,
            "paired": {"corrected": gain, "regressed": loss, "net": gain - loss},
            "scored_at": exp.legacy.now(),
            "scope": manifest["scope"],
            "interpretation": "Reference consistency on the same development100. No per-case mixing or reference in inference. Historical M1 timing is separately identified.",
        },
    )


if __name__ == "__main__":
    score(sys.argv[1])
