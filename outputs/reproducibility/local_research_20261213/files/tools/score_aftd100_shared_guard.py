"""Offline scorer: labels opened only after both model pipelines finish."""

from collections import Counter
from statistics import mean

from tools import run_aftd100_shared_guard as exp


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def ensure_finished(manifest):
    assert (exp.OUT / "inference_complete.json").exists(), (
        "Both models must finish before labels open"
    )
    for m in manifest["models"]:
        for item in manifest["inputs"]:
            f = exp.read(exp.OUT / "records" / m["id"] / item["case_id"] / "final.json")
            assert f["status"] in {"completed", "requires_review", "failed"}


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
        "denominator": len(rows),
        "accuracy_all": correct / len(rows),
        "valid": valid,
        "failed": len(rows) - valid,
        "classes": classes,
        "macro_f1": mean(c["f1"] for c in classes.values()),
        "false_fit_reference_unfit": sum(
            r["reference"] == "no" and r[arm]["fitness"] == "yes" for r in rows
        ),
        "mean_seconds": mean(r[arm]["seconds"] for r in rows),
        "requires_review": sum(r[arm]["status"] == "requires_review" for r in rows),
        "predictions": dict(Counter(r[arm]["fitness"] or "failed" for r in rows)),
    }


def score():
    manifest = exp.read(exp.OUT / "manifest.json")
    ensure_finished(manifest)
    gold = {
        r["case_id"]: r for r in exp.read(exp.legacy.DATA / "reference/answer_key.json")["cases"]
    }
    labels = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows, summaries = [], {}
    for m in manifest["models"]:
        group = []
        previous = (
            exp.ROOT
            / f"outputs/experiments/aftd100_{'qwen36' if m['id'] == 'q36_q8' else 'qwen38'}_top10_verified_facts_20261209"
        )
        for item in manifest["inputs"]:
            cid = item["case_id"]
            assert gold[cid]["input_sha256"] == item["sha256"]
            folder = exp.OUT / "records" / m["id"] / cid
            initial = exp.read(folder / "initial.json")
            final = exp.read(folder / "final.json")
            correction = (
                exp.read(folder / "correction.json")
                if (folder / "correction.json").exists()
                else {}
            )
            checks = exp.read(folder / "initial_checks.json") or {}
            historical = exp.read(previous / "records" / cid / "prerouted.json")
            prep = exp.read(exp.OUT / "inputs" / cid / "timing.json")["preprocessing_seconds"]
            row = {
                "case_id": cid,
                "model": m["id"],
                "modules": item["modules"],
                "reference": labels[gold[cid]["reference_label"]],
                "correction_requested": final["correction_requested"],
                "initial_violation_count": len(checks.get("violations", [])),
                "final_violation_count": len(
                    (final.get("constraint_checks") or {}).get("violations", [])
                ),
            }
            for arm, r, sec, status in (
                ("c1", initial, seconds(initial) + prep, initial["status"]),
                (
                    "c2",
                    final,
                    seconds(initial) + seconds(correction) + prep + final["validation_seconds"],
                    final["status"],
                ),
                ("historical_m1", historical, seconds(historical), historical["status"]),
            ):
                prediction = (r.get("result") or {}).get("fitness")
                row[arm] = {
                    "fitness": prediction,
                    "matches_reference": prediction == row["reference"] if prediction else None,
                    "seconds": sec,
                    "status": status,
                }
            group.append(row)
        summary = {arm: metrics(group, arm) for arm in ("c1", "c2", "historical_m1")}
        gain = sum(
            r["c1"]["matches_reference"] is False and r["c2"]["matches_reference"] is True
            for r in group
        )
        loss = sum(
            r["c1"]["matches_reference"] is True and r["c2"]["matches_reference"] is False
            for r in group
        )
        summary["paired_c1_c2"] = {"corrected": gain, "regressed": loss, "net": gain - loss}
        summary["correction_cases"] = sum(r["correction_requested"] for r in group)
        summaries[m["id"]] = summary
        rows.extend(group)
    common = all(
        s["c2"]["correct"] > s["historical_m1"]["correct"]
        and s["c2"]["false_fit_reference_unfit"] <= s["historical_m1"]["false_fit_reference_unfit"]
        for s in summaries.values()
    )
    exp.save(
        exp.OUT / "results.json",
        {
            "summary": summaries,
            "rows": rows,
            "common_improvement_gate": common,
            "scored_at": exp.legacy.now(),
            "scope": manifest["evaluation_scope"],
            "interpretation": "C1 vs historical M1 changes shared facts and output format. C2 vs C1 isolates targeted repair. No clinical validation or blind generalization claim.",
        },
    )


if __name__ == "__main__":
    score()
