"""Run compact D2 on the original cohort and score in a separate process."""
from __future__ import annotations

import argparse
import fcntl
import shutil
import signal
from statistics import mean, median, quantiles
import subprocess
import sys
from types import SimpleNamespace

from tools import benchmark_q36_d2_latency as pilot
from tools import score_aftd100_q36_repaired as scoring

worker = pilot.worker
baseline = pilot.BASELINE
out = pilot.EXPERIMENTS / "aftd100_q36_d2_compact_20261215"
limits = {**worker.LIMITS, "max_api_calls": 400, "max_model_seconds": 86400}
min_free_gib = 23
max_output_bytes = 128 * 2**20


def check_space():
    if shutil.disk_usage(out).free < min_free_gib * 2**30:
        raise RuntimeError(f"Free space has fallen below {min_free_gib} GiB")
    if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) >= max_output_bytes:
        raise RuntimeError("Records have reached the 128 MiB storage budget")


def build(payload, model, count, **kwargs):
    check_space()
    return pilot.build_variant(payload, model, count, variant="single_copy", **kwargs)


def configure():
    worker.OUT = worker.legacy.OUT = out
    worker.LIMITS = limits
    worker.method = SimpleNamespace(
        build_request=build,
        **{name: getattr(pilot.d2, name) for name in (
            "parse_audit", "parse_patch", "select", "audit_category", "ModuleAudit", "Premise",
        )},
    )
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)


def protocol(source):
    return {
        "variant": "d2_single_copy",
        "source_baseline": str(baseline.relative_to(pilot.ROOT)),
        "baseline_manifest_sha256": worker.pin(baseline / "manifest.json"),
        "model": source["model"],
        "model_digest": source["model_digest"],
        "runtime": source["runtime"],
        "top_k": source["top_k"],
        "evidence_mode": source["evidence_mode"],
        "source_sha256": worker.pin(__file__),
        "compactor_sha256": worker.pin(pilot.__file__),
        "case_count": len(source["inputs"]),
        "budget": limits,
        "min_free_disk_gib": min_free_gib,
        "reuse": "Only frozen inputs and unscored M1/A. Fresh audit and P/Q per case.",
        "red_flag": "No front routing call. Preserve the already verified patient facts.",
    }


def infer():
    source = worker.read(baseline / "manifest.json")
    assert len(source["inputs"]) == len({item["case_id"] for item in source["inputs"]}) == 100
    assert source["model_digest"] == worker.MODEL_DIGEST
    paths = [baseline / "inputs" / item["case_id"] / "input.json" for item in source["inputs"]]
    tokenizer = baseline / "tokenizer.json"
    worker.protect([baseline / "manifest.json", tokenizer, *paths])
    for forbidden in (
        baseline / "results.json",
        out / "results.json",
        worker.legacy.DATA / "reference/answer_key.json",
    ):
        try:
            forbidden.read_bytes()
        except PermissionError:
            continue
        raise RuntimeError("A protected reference path was readable")
    worker.legacy.check_pause()
    check_space()
    worker.immutable(out / "manifest.json", protocol(source))
    assert worker.legacy.api("/api/version") == source["runtime"]
    assert worker.pin(tokenizer) == source["tokenizer_sha256"]
    tags = worker.legacy.api("/api/tags")["models"]
    assert next(m for m in tags if m["name"] == worker.MODEL)["digest"] == worker.MODEL_DIGEST
    worker.legacy.require_single_model(worker.MODEL)
    worker.COUNTER = pilot.installed_qwen_counter(worker.read(tokenizer))

    for index, (item, path) in enumerate(zip(source["inputs"], paths, strict=True)):
        worker.legacy.check_pause()
        folder = out / "records" / item["case_id"]
        if (folder / "final.json").exists():
            continue
        assert worker.pin(path) == item["input_sha256"]
        old = worker.read(path)
        prepared = {k: old[k] for k in ("payload", "incumbent", "alternate")}
        worker.progress("running", phase="audit", case_id=item["case_id"], completed_cases=index, total_cases=100)
        audit = worker.call(prepared, folder / "audit.json")
        patch = None
        if audit.get("result"):
            worker.legacy.check_pause()
            worker.progress("running", phase="comparison")
            patch = worker.call(prepared, folder / "patch.json", audit=audit["result"])
        final = worker.final_record(prepared, audit, patch)
        worker.immutable(folder / "final.json", {"case_id": item["case_id"], **final})
        worker.progress("running", phase="case_finished", completed_cases=index + 1)
    worker.immutable(out / "inference_complete.json", {"cases": 100, "labels_opened": False})


def score():
    source = worker.read(baseline / "manifest.json")
    assert worker.read(out / "manifest.json") == protocol(source)
    scoring.ensure_finished(source)
    finals = {}
    for item in source["inputs"]:
        case_id = item["case_id"]
        final = worker.read(out / "records" / case_id / "final.json")
        assert final["case_id"] == case_id
        assert worker.pin(pilot.ROOT / item["input"]) == item["sha256"]
        finals[case_id] = final

    # The scorer alone sees reference answers and the historical scored baseline.
    labels = worker.read(worker.legacy.DATA / "reference/answer_key.json")["cases"]
    keys = {row["case_id"]: row for row in labels}
    old_rows = {row["case_id"]: row for row in worker.read(baseline / "results.json")["rows"]}
    assert set(keys) == set(old_rows) == set(finals)
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    rows = []
    for item in source["inputs"]:
        cid = item["case_id"]
        assert keys[cid]["input_sha256"] == item["sha256"]
        label = mapping[keys[cid]["reference_label"]]
        assert label == old_rows[cid]["reference"]
        old = old_rows[cid]["d"]["fitness"]
        final = finals[cid]
        new = final["result"]["fitness"]
        folder = out / "records" / cid
        stage_records = [worker.read(p) for p in (folder / "audit.json", folder / "patch.json") if p.exists()]
        attempts = [a for stage in stage_records for a in stage["attempts"]]
        rows.append({
            "case_id": cid, "reference": label,
            "historical_d2": {"fitness": old, "matches_reference": old == label},
            "compact_d2": {"fitness": new, "matches_reference": new == label},
            "seconds": sum(a.get("seconds", 0) for a in attempts),
            "calls": len(attempts), "retries": len(attempts) - len(stage_records),
            "audit_failed": final["audit_failed"], "patch_failed": final["patch_failed"],
        })
    times = [row["seconds"] for row in rows]
    summary = {
        "summary": {arm: scoring.metrics(rows, arm) for arm in ("historical_d2", "compact_d2")},
        "paired": scoring.paired(rows, "historical_d2", "compact_d2"),
        "same_category": sum(r["historical_d2"]["fitness"] == r["compact_d2"]["fitness"] for r in rows),
        "compact_api_wall_time": {"sum": sum(times), "mean": mean(times),
                                  "median": median(times), "p90": quantiles(times, n=10, method="inclusive")[8]},
        "fallbacks": {k: sum(r[k] for r in rows) for k in ("audit_failed", "patch_failed")},
        "stages": {name: pilot.stage_stats(sorted(out.glob(f"records/*/{name}.json"))) for name in ("audit", "patch")},
        "timing_note": "Fresh compact audit and P/Q calls, including retries. Historical D and D2 used replay and a different execution schedule. Paired same-machine timing is reported in the pilot.",
        "rows": rows,
    }
    worker.save(out / "results.json", summary)
    worker.progress("completed", phase="scored", completed_cases=100, correct=summary["summary"]["compact_d2"]["correct"])


def supervise():
    with (pilot.EXPERIMENTS / "local_model_experiment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker.legacy.check_pause()
        worker.legacy.require_single_model(worker.MODEL)
        if not (out / "inference_complete.json").exists():
            completed = subprocess.run(
                [sys.executable, "-u", "-m", "tools.run_q36_d2_compact", "infer",
                 "--lock-fd", str(lock.fileno())],
                cwd=pilot.ROOT, pass_fds=(lock.fileno(),), check=False,
            )
            if any(m["name"] == worker.MODEL for m in worker.legacy.api("/api/ps")["models"]):
                worker.legacy.api("/api/generate", {"model": worker.MODEL, "keep_alive": 0})
            if completed.returncode:
                return completed.returncode
        worker.legacy.check_pause()
        subprocess.run([sys.executable, "-m", "tools.run_q36_d2_compact", "score"], cwd=pilot.ROOT, check=True)
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "infer", "score"))
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    out.mkdir(parents=True, exist_ok=True)
    configure()
    try:
        if args.command == "run":
            return supervise()
        if args.command == "score":
            score()
        else:
            if args.lock_fd is None:
                parser.error("infer requires the model lock from the run supervisor")
            fcntl.flock(args.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            infer()
    except worker.legacy.PauseRequested:
        worker.progress("paused")
        return 75
    except worker.BudgetExhausted:
        worker.progress("budget_exhausted")
        return 76
    except Exception as exc:
        worker.progress("stopped", error=f"{type(exc).__name__}: {exc}")
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
