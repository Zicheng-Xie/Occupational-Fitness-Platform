"""Offline scorer: never imported/called by an inference worker."""
from __future__ import annotations

from collections import Counter
from math import comb
from statistics import mean, median

from tools.run_aftd100_prerouting_paired import ARMS, DATA, OUT, ROOT, now, pin, read, save


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def paired_summary(rows):
    valid = [r for r in rows if all(r[arm]["fitness"] for arm in ARMS)]
    gain = sum(r["prerouted"]["matches_reference"] and not r["baseline"]["matches_reference"] for r in valid)
    loss = sum(r["baseline"]["matches_reference"] and not r["prerouted"]["matches_reference"] for r in valid)
    discordant = gain + loss
    p = min(1.0, 2 * sum(comb(discordant, j) for j in range(min(gain, loss) + 1)) / 2**discordant) if discordant else 1.0
    return {
        "common_valid": len(valid), "corrected": gain, "regressed": loss,
        "net_cases": gain - loss,
        "delta_percentage_points_common": (gain - loss) / len(valid) * 100 if valid else None,
        "mcnemar_exact_two_sided_p": p,
        "same_evidence": sum(r["same_evidence"] for r in rows),
        "changed_evidence": sum(not r["same_evidence"] for r in rows),
    }


def ensure_finished(manifest):
    assert (OUT / "inference_complete.json").exists(), "All inference must finish before ANY label read"
    for model in manifest["models"]:
        for k in manifest["top_ks"]:
            group = OUT / model["id"] / f"top{k}"
            assert (group / "inference_complete.json").exists()
            for item in manifest["inputs"]:
                for arm in ARMS:
                    record = read(group / "records" / item["case_id"] / (arm + ".json"))
                    assert record.get("result") or record["status"] == "failed", "Incomplete inference record"


def score(*, reference_usage="Independent offline process after ALL1600 judgments attempted"):
    manifest = read(OUT / "manifest.json")
    ensure_finished(manifest)
    # First and only reference read, after every worker has exited.
    gold = {r["case_id"]: r for r in read(DATA / "reference/answer_key.json")["cases"]}
    label = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    groups = []
    for model in manifest["models"]:
        for k in manifest["top_ks"]:
            directory = OUT / model["id"] / f"top{k}"
            rows = []
            for item in manifest["inputs"]:
                cid = item["case_id"]
                assert item["sha256"] == gold[cid]["input_sha256"] == pin(ROOT / item["input"])
                reference = label[gold[cid]["reference_label"]]
                folder = directory / "records" / cid
                pair = read(folder / "pair.json")
                row = {**pair, "reference": reference, "modules": item["modules"]}
                for arm in ARMS:
                    record = read(folder / (arm + ".json"))
                    prediction = (record.get("result") or {}).get("fitness")
                    wall = seconds(record)
                    row[arm] = {
                        "fitness": prediction, "status": record["status"],
                        "matches_reference": prediction == reference if prediction else None,
                        "judge_seconds": wall,
                        "total_seconds": wall + (pair["routing_seconds"] if arm == "prerouted" else 0),
                        "calls": len(record["attempts"]),
                    }
                rows.append(row)
            summaries = {}
            for arm in ARMS:
                valid = [r for r in rows if r[arm]["fitness"]]
                correct = sum(r[arm]["matches_reference"] is True for r in rows)
                summaries[arm] = {
                    "valid": len(valid), "failed": len(rows) - len(valid), "correct": correct,
                    "accuracy_all": correct / len(rows),
                    "accuracy_valid": correct / len(valid) if valid else None,
                    "mean_judge_seconds_all_attempted": mean(r[arm]["judge_seconds"] for r in rows),
                    "mean_total_seconds_all_attempted": mean(r[arm]["total_seconds"] for r in rows),
                    "median_total_seconds_all_attempted": median(r[arm]["total_seconds"] for r in rows),
                    "clinical_review_pending": sum(r[arm]["status"] == "requires_review" for r in rows),
                    "predictions": dict(Counter(r[arm]["fitness"] or "failed" for r in rows)),
                }
            results = {
                "model": model, "top_k": k, "summary": summaries,
                "paired_changes": paired_summary(rows),
                "routing_counts": dict(Counter(r["evidence_mode"] for r in rows)),
                "rows": rows, "scored_at": now(),
                "reference_usage": reference_usage,
            }
            save(directory / "results.json", results)
            groups.append({key: value for key, value in results.items() if key != "rows"})
    save(OUT / "results.json", {"groups": groups, "scored_at": now()})


if __name__ == "__main__":
    score()
