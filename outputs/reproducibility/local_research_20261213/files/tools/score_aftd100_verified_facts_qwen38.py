"""Independent post-inference scoring of M1; no model calls."""
from __future__ import annotations

from collections import Counter
from statistics import mean

from tools import run_aftd100_verified_facts_qwen38 as exp
from tools.score_aftd100_prerouting_paired import paired_summary, seconds


def ensure_finished(manifest):
    assert (exp.OUT / "inference_complete.json").exists(), "No labels until100 candidate cases finish"
    for item in manifest["inputs"]:
        folder = exp.OUT / "records" / item["case_id"]
        record = exp.read(folder / "prerouted.json")
        assert record.get("result") or record["status"] == "failed"
        assert exp.pin(folder / "baseline.json") == item["baseline_record_sha256"]


def score():
    manifest = exp.read(exp.OUT / "manifest.json")
    ensure_finished(manifest)
    gold = {r["case_id"]: r for r in exp.read(exp.legacy.DATA / "reference/answer_key.json")["cases"]}
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows = []
    for item in manifest["inputs"]:
        cid = item["case_id"]
        assert gold[cid]["input_sha256"] == item["sha256"]
        directory = exp.OUT / "records" / cid
        pair = exp.read(directory / "pair.json")
        row = {**pair, "reference": mapping[gold[cid]["reference_label"]], "modules": item["modules"]}
        for arm in ("baseline", "prerouted"):
            record = exp.read(directory / (arm + ".json"))
            prediction = (record.get("result") or {}).get("fitness")
            wall = seconds(record)
            row[arm] = {"status": record["status"], "fitness": prediction,
                        "matches_reference": prediction == row["reference"] if prediction else None,
                        "judge_seconds": wall, "total_seconds": wall + (pair["routing_seconds"] if arm == "prerouted" else 0)}
        rows.append(row)
    summary = {}
    for arm in ("baseline", "prerouted"):
        valid = sum(bool(r[arm]["fitness"]) for r in rows)
        correct = sum(r[arm]["matches_reference"] is True for r in rows)
        classes = {}
        for label in ("yes", "no", "undetermined"):
            tp = sum(r["reference"] == r[arm]["fitness"] == label for r in rows)
            actual = sum(r["reference"] == label for r in rows)
            predicted = sum(r[arm]["fitness"] == label for r in rows)
            classes[label] = {"reference_count": actual, "predicted_count": predicted,
                              "correct": tp, "recall": tp / actual if actual else None,
                              "f1": 2 * tp / (actual + predicted) if actual + predicted else 0}
        summary[arm] = {"valid": valid, "failed": 100 - valid, "correct": correct,
                        "accuracy_all": correct / 100, "accuracy_valid": correct / valid if valid else None,
                        "classes": classes, "macro_f1": mean(c["f1"] for c in classes.values()),
                        "false_fit_reference_unfit": sum(r["reference"] == "no" and r[arm]["fitness"] == "yes" for r in rows),
                        "predictions": dict(Counter(r[arm]["fitness"] or "failed" for r in rows)),
                        "mean_judge_seconds": mean(r[arm]["judge_seconds"] for r in rows)}
    exp.save(exp.OUT / "results.json", {"summary": summary, "paired_changes": paired_summary(rows),
                                        "rows": rows, "scored_at": exp.legacy.now(),
                                        "evaluation_scope": manifest["evaluation_scope"],
                                        "reference_usage": "Independent scorer only, after100 candidate terminal cases",
                                        "timing_caution": manifest["timing"]})


if __name__ == "__main__":
    score()
