"""Independent offline scorer; labels opened only after every C case terminates."""
from statistics import mean

from tools import run_aftd100_q36_repaired as exp


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def ensure_finished(manifest):
    marker = exp.read(exp.OUT / "inference_complete.json")
    assert marker["cases"] == 100 and marker["labels_opened"] is False
    assert len(manifest["inputs"]) == 100
    for item in manifest["inputs"]:
        final = exp.read(exp.OUT / "records" / item["case_id"] / "final.json")
        assert final["result"]["fitness"] in {"yes", "no", "undetermined"}
        assert final["labels_opened"] is False


def metrics(rows, arm):
    valid = sum(r[arm]["fitness"] is not None for r in rows)
    classes = {}
    for label in ("yes", "no", "undetermined"):
        actual = sum(r["reference"] == label for r in rows)
        pred = sum(r[arm]["fitness"] == label for r in rows)
        tp = sum(r["reference"] == r[arm]["fitness"] == label for r in rows)
        classes[label] = {"actual": actual, "predicted": pred, "correct": tp,
                          "f1": 2 * tp / (actual + pred) if actual + pred else 0}
    correct = sum(r[arm]["matches_reference"] is True for r in rows)
    return {"correct": correct, "denominator": 100, "accuracy_all": correct / 100,
            "valid": valid, "failed": 100 - valid, "classes": classes,
            "macro_f1": mean(c["f1"] for c in classes.values()),
            "false_fit_reference_unfit": sum(r["reference"] == "no" and r[arm]["fitness"] == "yes" for r in rows)}


def paired(rows, baseline, candidate="d"):
    gain = sum(not r[baseline]["matches_reference"] and r[candidate]["matches_reference"] for r in rows)
    loss = sum(r[baseline]["matches_reference"] and not r[candidate]["matches_reference"] for r in rows)
    old_correct = sum(r[baseline]["matches_reference"] for r in rows)
    return {"corrected": gain, "regressed": loss, "net": gain - loss,
            "baseline_correct": old_correct,
            "retention_of_original_correct": (old_correct - loss) / old_correct if old_correct else None}


def score():
    manifest = exp.read(exp.OUT / "manifest.json")
    ensure_finished(manifest)
    key = {r["case_id"]: r for r in exp.read(exp.legacy.DATA / "reference/answer_key.json")["cases"]}
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows = []
    for item in manifest["inputs"]:
        cid = item["case_id"]
        assert item["sha256"] == key[cid]["input_sha256"]
        prepared_path = exp.OUT / "inputs" / cid / "input.json"
        assert exp.pin(prepared_path) == item["input_sha256"]
        prepared = exp.read(prepared_path)
        folder = exp.OUT / "records" / cid
        final, audit = exp.read(folder / "final.json"), exp.read(folder / "audit.json")
        patch = exp.read(folder / "patch.json") if (folder / "patch.json").exists() else {}
        raw_a = exp.read(exp.previous.OUT / "records/a" / cid / "judgment.json")
        raw_m1 = exp.read(exp.m1.OUT / "records" / cid / "prerouted.json")
        ref = mapping[key[cid]["reference_label"]]
        row = {"case_id": cid, "modules": item["modules"], "reference": ref,
               "audit_failed": final["audit_failed"], "patch_failed": final["patch_failed"],
               "accepted": final["gate"]["accepted"], "gate_reasons": final["gate"]["reasons"],
               "extra_seconds": seconds(audit) + seconds(patch),
               "extra_calls": len(audit["attempts"]) + len(patch.get("attempts", [])),
               "a_historical_seconds": seconds(raw_a), "m1_historical_seconds": seconds(raw_m1)}
        for arm, proposal in (("m1", prepared["alternate"]), ("a", prepared["incumbent"]),
                              ("d", final["result"]), ("ungated", final["ungated_result"])):
            row[arm] = {"fitness": proposal["fitness"], "matches_reference": proposal["fitness"] == ref}
        rows.append(row)
    summary = {arm: metrics(rows, arm) for arm in ("m1", "a", "d", "ungated")}
    assert summary["m1"]["correct"] == 83 and summary["a"]["correct"] == 84
    pairs = {arm: paired(rows, arm) for arm in ("a", "m1")}
    goal = (summary["d"]["correct"] > 84 and pairs["a"]["regressed"] == 0 and
            pairs["a"]["corrected"] > 0 and summary["d"]["false_fit_reference_unfit"] <= 2)
    result = {"summary": summary, "paired": pairs, "goal_met": goal,
              "full_preservation_both_baselines": pairs["a"]["regressed"] == pairs["m1"]["regressed"] == 0,
              "accepted_changes": sum(r["accepted"] for r in rows),
              "audit_failed": sum(r["audit_failed"] for r in rows),
              "patch_failed": sum(r["patch_failed"] for r in rows),
              "mean_extra_seconds": mean(r["extra_seconds"] for r in rows),
              "prior_d_consumption": exp.read(exp.OUT/"prior_consumption.json"),
              "method_note":"D2 uniform revalidation and reuse of saved unscored D responses plus new fixed-schema calls; not100 fresh model runs",
              "mean_a_historical_seconds": mean(r["a_historical_seconds"] for r in rows),
              "mean_combined_recorded_seconds": mean(r["a_historical_seconds"] + r["extra_seconds"] for r in rows),
              "extra_api_calls": sum(r["extra_calls"] for r in rows),
              "regressions_from_m1_to_a_recovered": sum(r["m1"]["matches_reference"] and not r["a"]["matches_reference"] and r["d"]["matches_reference"] for r in rows),
              "rows": rows, "scored_at": exp.legacy.now(),
              "interpretation": "Fixed100 development reference agreement. Historical A runtime and new overhead separate; interrupted historical timing may be incomplete. No independent generalization or clinical validity claim."}
    exp.save(exp.OUT / "results.json", result)
    print({"D": summary["d"]["correct"], "vs_A": pairs["a"], "vs_M1": pairs["m1"],
           "goal_met": goal}, flush=True)
    return result


if __name__ == "__main__":
    score()
