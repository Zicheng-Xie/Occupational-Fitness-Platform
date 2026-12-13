"""Separate offline scorer; only this process may open the reference labels."""
from statistics import mean
from tools import run_aftd100_q35_q4_direct_d2 as exp
from tools.score_aftd100_q36_repaired import metrics, seconds


def require_finished(manifest):
    marker = exp.read(exp.OUT / "inference_complete.json")
    assert marker["cases"] == 100 and marker["labels_opened"] is False
    assert len(manifest["inputs"]) == 100
    assert manifest["sources"] == exp.hashes()
    for item in manifest["inputs"]:
        final = exp.read(exp.OUT / "records" / item["case_id"] / "final.json")
        assert final["labels_opened"] is False
        assert final["result"]["fitness"] in {"yes", "no", "undetermined"}


def transitions(rows, baseline):
    corrected = sum(not r[baseline]["matches_reference"] and r["d2"]["matches_reference"] for r in rows)
    regressed = sum(r[baseline]["matches_reference"] and not r["d2"]["matches_reference"] for r in rows)
    same = sum(r[baseline]["fitness"] == r["d2"]["fitness"] for r in rows)
    old_correct = sum(r[baseline]["matches_reference"] for r in rows)
    return {"corrected": corrected, "regressed": regressed, "net": corrected - regressed,
            "same": same, "changed": 100 - same,
            "wrong_to_other_wrong": 100 - same - corrected - regressed,
            "same_correct": sum(r[baseline]["fitness"] == r["d2"]["fitness"] and r["d2"]["matches_reference"] for r in rows),
            "baseline_correct": old_correct,
            "retention_of_original_correct": (old_correct - regressed) / old_correct if old_correct else None}


def score():
    manifest = exp.read(exp.OUT / "manifest.json")
    require_finished(manifest)  # MUST precede any answer read.
    key = {r["case_id"]: r for r in exp.read(exp.history.DATA / "reference/answer_key.json")["cases"]}
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows = []
    for item in manifest["inputs"]:
        cid = item["case_id"]
        assert item["sha256"] == key[cid]["input_sha256"]
        source = exp.OUT / "inputs" / cid / "input.json"
        assert exp.pin(source) == item["input_sha256"]
        prepared = exp.read(source)
        folder = exp.OUT / "records" / cid
        final, audit = exp.read(folder / "final.json"), exp.read(folder / "audit.json")
        patch = exp.read(folder / "patch.json") if (folder / "patch.json").exists() else {}
        historical = {}
        for name, provenance in item["historical_files"].items():
            p = exp.ROOT / provenance["path"]
            assert exp.pin(p) == provenance["sha256"]
            historical[name] = exp.read(p)
        ref = mapping[key[cid]["reference_label"]]
        row = {"case_id": cid, "modules": item["modules"], "reference": ref, "kept": item["kept"],
               "audit_failed": final["audit_failed"], "patch_failed": final["patch_failed"],
               "accepted": final["gate"]["accepted"], "gate_reasons": final["gate"]["reasons"],
               "extra_seconds": seconds(audit) + seconds(patch),
               "extra_calls": len(audit["attempts"]) + len(patch.get("attempts", [])),
               "historical_screened_seconds": seconds(historical["selection"]) + seconds(historical["screened"]),
               "historical_direct_seconds": seconds(historical["full_top10"])}
        for arm, proposal in [("direct", prepared["incumbent"]), ("screened", prepared["alternate"]),
                              ("d2", final["result"])]:
            row[arm] = {"fitness": proposal["fitness"], "matches_reference": proposal["fitness"] == ref}
        rows.append(row)
    summary = {arm: metrics(rows, arm) for arm in ("screened", "direct", "d2")}
    result = {"model": exp.MODEL, "baseline_arm": "direct", "evidence_path": "unfiltered_top10", "summary": summary,
              "paired": {a: transitions(rows, a) for a in ("screened", "direct")},
              "accepted_changes": sum(r["accepted"] for r in rows),
              "audit_failed": sum(r["audit_failed"] for r in rows),
              "patch_failed": sum(r["patch_failed"] for r in rows),
              "mean_extra_seconds": mean(r["extra_seconds"] for r in rows),
              "mean_historical_screened_seconds": mean(r["historical_screened_seconds"] for r in rows),
              "mean_historical_direct_seconds": mean(r["historical_direct_seconds"] for r in rows),
              "timing_policy": "D2 calls are all new; historical screening/judgment costs are separate, not claimed as fresh end-to-end time",
              "rows": rows, "scored_at": exp.worker.legacy.now(),
              "reference_usage": "Separate process after100 terminal D2 cases; reference never enters inference"}
    exp.save(exp.OUT / "results.json", result)
    print({"summary": summary, "paired": result["paired"]}, flush=True)
    return result


if __name__ == "__main__":
    score()
