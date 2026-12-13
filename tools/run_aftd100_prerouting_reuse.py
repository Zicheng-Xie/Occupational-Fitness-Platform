"""Treatments only; immutable historical predictions form the paired controls."""
from __future__ import annotations

import argparse
import fcntl
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from tools import run_aftd100_prerouting_paired as exp

OUT = exp.ROOT / "outputs/experiments/aftd100_prerouting_reuse_baseline_20261207"
PREVIOUS = exp.ROOT / "outputs/experiments/aftd100_prerouting_paired_20261207"
HISTORY = {
    "q35_q8": {10: "aftd100_qwen35_9b_q8_top10_paired_20261202", 5: "aftd100_qwen35_9b_q8_top5_direct_20261202"},
    "q35_q4": {10: "aftd100_qwen35_9b_q4_top10_paired_20261205", 5: "aftd100_qwen35_9b_q4_top5_direct_20261202"},
    "q36_q8": {10: "aftd100_qwen36_27b_q8_top10_paired_20261202", 5: "aftd100_qwen36_27b_q8_top5_direct_20261204"},
    "q38_q4": {10: "aftd100_qwen38_top10_paired_20261202", 5: "aftd100_qwen38_top5_direct_20261202"},
}
CURRENT_CHILD = None


def configure():
    exp.OUT = OUT


def wrapper_sources():
    paths = [Path(__file__), exp.ROOT / "tools/score_aftd100_prerouting_reuse.py",
             exp.ROOT / "tools/score_aftd100_prerouting_paired.py"]
    return {str(p.relative_to(exp.ROOT)): exp.pin(p) for p in paths}


def historical_record(mid, k, cid):
    directory = OUT.parent / HISTORY[mid][k] / "records"
    return directory / ("CASE:" + cid if k == 10 else cid) / ("full_top10.json" if k == 10 else "assessment.json")


def verify_control(record, payload, model, manifest):
    assert record.get("result"), "Historical control has no valid prediction"
    assert record["payload"] == payload, "Historical patient or evidence differs"
    assert record["model_digest"] == model["digest"], "Historical model checkpoint differs"
    request = exp.judge.build_request(payload, model["model"], manifest["context"])
    assert record["request"] == request, "Historical initial model request differs"
    return exp.digest(request)


def prepare():
    configure()
    exp.protect_references()
    parent = exp.read(PREVIOUS / "manifest.json")
    exp.verify(parent)
    assert exp.read(PREVIOUS / "progress.json")["status"] in {"paused", "superseded"}
    tags = {m["name"]: m for m in exp.api("/api/tags")["models"]}
    for model in parent["models"]:
        assert tags[model["model"]]["digest"] == model["digest"]
    assert exp.api("/api/version") == parent["runtime"]
    units = {u["source_id"]: u for u in exp.read(exp.CORPUS)["units"]}
    controls = []
    for model in parent["models"]:
        mid = model["id"]
        for k in exp.KS:
            for item in parent["inputs"]:
                source = historical_record(mid, k, item["case_id"])
                record = exp.read(source)  # Model output only; never scored reports/labels.
                payload = exp.original_payload(item, k, units)
                request_hash = verify_control(record, payload, model, parent)
                target = OUT / mid / f"top{k}" / "records" / item["case_id"] / "baseline.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    assert exp.pin(target) == exp.pin(source)
                else:
                    shutil.copyfile(source, target)
                controls.append({"model_id": mid, "top_k": k, "case_id": item["case_id"],
                                 "source": str(source.relative_to(exp.ROOT)),
                                 "source_sha256": exp.pin(source), "initial_request_sha256": request_hash})
    manifest = {**parent,
        "protocol": "aftd100_prerouting_historical_control_v2",
        "planned_final_judgments": 800, "historical_baseline_judgments": 800,
        "control": "Reuse immutable copies of historical final successful raw model records; all800 full payloads, checkpoints and initial requests verified identical. No scored reports or references read",
        "unchanged": "Original case text, evidence corpus, scopes, model checkpoints, initial judgment request and initial parameters",
        "recovery": "Historical successful recovery attempts retained verbatim; treatment keeps v1 bounded3-attempt policy; retries and caps retained separately",
        "schedule": "One model/worker; Top10 thenTop5; invoke ONLY prerouted judgments; previous valid treatment records reused unchanged",
        "timing": "Baseline API wall times are historical and may reflect earlier concurrency/environment. Treatment is this run. They are displayed separately and do not establish causal speedup; routing reused acrossK",
        "references": "No reference/scored-report/baseline-prediction reads in inference workers. Separate scoring after all800 treatment judgments attempted",
        "historical_controls": controls, "wrapper_sources": wrapper_sources(),
        "transition_from": str(PREVIOUS.relative_to(exp.ROOT)),
        "transition_manifest_sha256": exp.pin(PREVIOUS / "manifest.json"),
    }
    path = OUT / "manifest.json"
    if path.exists():
        assert exp.read(path) == manifest
    else:
        exp.save(path, manifest)
    preserved = 0
    for model in manifest["models"]:
        mid = model["id"]
        routing = PREVIOUS / mid / "routing"
        if routing.exists():
            for source in routing.rglob("*.json"):
                target = OUT / mid / "routing" / source.relative_to(routing)
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
        for k in exp.KS:
            for source in (PREVIOUS / mid / f"top{k}" / "records").glob("*/prerouted.json"):
                target = OUT / source.relative_to(PREVIOUS)
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    for name in ("pair.json", "prerouted_input.json"):
                        prior = source.with_name(name)
                        if prior.exists():
                            shutil.copyfile(prior, target.with_name(name))
                preserved += bool(exp.read(target).get("result"))
    exp.save(OUT / "transition.json", {
        "user_choice": "Historical controls; invoke only treatment", "at": exp.now(),
        "baseline_records_verified": len(controls), "preserved_valid_treatments": preserved,
        "prior_duplicate_control_outputs": "Preserved in original v1 folder; never used as selected controls",
        "reference_labels_read": False,
    })
    return manifest


def protect():
    exp.protect_references()
    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(exp.ROOT / "outputs") and path.name in {
            "baseline.json", "full_top10.json", "assessment.json", "screened.json", "selection.json"
        }:
            raise PermissionError("Historical control predictions forbidden in treatment inference")
    sys.addaudithook(audit)


def progress(mid, k, **extra):
    records = (OUT / mid / f"top{k}" / "records").glob("*/prerouted.json")
    counts = {"attempted": 0, "valid": 0, "failed": 0}
    for path in records:
        r = exp.read(path)
        counts["attempted"] += int(bool(r.get("result")) or r["status"] == "failed")
        counts["valid"] += int(bool(r.get("result")))
        counts["failed"] += int(r["status"] == "failed")
    exp.save(OUT / mid / f"top{k}" / "progress.json", {
        "updated_at": exp.now(), "counts": {"baseline": {"attempted": 100, "valid": 100, "failed": 0, "historical": True}, "prerouted": counts}, **extra,
    })


def infer(mid):
    configure()
    lock = (OUT / "inference.owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    protect()
    for path in (exp.DATA / "reference/answer_key.json", OUT / "results.json", OUT / mid / "top10/records/CASE-A3D9F568/baseline.json"):
        try:
            path.read_bytes()
        except PermissionError:
            continue
        raise AssertionError("Inference access guard failed")
    manifest = exp.read(OUT / "manifest.json")
    exp.verify(manifest)
    assert wrapper_sources() == manifest["wrapper_sources"]
    current = next(m for m in manifest["models"] if m["id"] == mid)
    model = current["model"]
    assert next(t for t in exp.api("/api/tags")["models"] if t["name"] == model)["digest"] == current["digest"]
    exp.require_single_model(model)
    workflow = exp.make_workflow(model, current["digest"])
    units = {u["source_id"]: u for u in exp.read(exp.CORPUS)["units"]}
    exp.validate_catalogue(workflow, units)
    exp.save(OUT / mid / "leakage_preflight.json", {
        "status": "passed", "answers_and_scored_reports": "blocked",
        "historical_predictions": "blocked", "only_treatment_calls": True,
    })
    control_metadata = {(j["top_k"], j["case_id"]): j for j in manifest["historical_controls"] if j["model_id"] == mid}
    for k in exp.KS:
        for index, item in enumerate(manifest["inputs"]):
            exp.check_pause()
            cid = item["case_id"]
            base = exp.original_payload(item, k, units)  # Neutral input; never old predictions.
            progress(mid, k, stage="routing", case_id=cid, completed_cases=index)
            route = exp.route_case(workflow, item, OUT / mid / "routing" / cid, model)
            payload = exp.routed_payload(base, route, workflow, units, k)
            folder = OUT / mid / f"top{k}" / "records" / cid
            exp.save(folder / "prerouted_input.json", payload)
            exp.save(folder / "pair.json", {
                "case_id": cid, "note_sha256": item["sha256"], "control_origin": "historical",
                "evidence_mode": route["evidence_mode"], "clinical_route": route["clinical_route"],
                "routing_seconds": route["seconds"], "routing_calls": route["calls"],
                "same_evidence": base["retrieved_source_ids"] == payload["retrieved_source_ids"],
                "baseline_sources": base["retrieved_source_ids"], "prerouted_sources": payload["retrieved_source_ids"],
                "historical_control": control_metadata[k, cid], "order": ["prerouted"],
            })
            progress(mid, k, stage="judgment", arm="prerouted", case_id=cid, completed_cases=index)
            exp.assess(payload, model, current["digest"], manifest["context"], folder / "prerouted.json")
            progress(mid, k, stage="case_finished", case_id=cid, completed_cases=index + 1)
        exp.save(OUT / mid / f"top{k}" / "inference_complete.json", {"treatment_cases_attempted": 100, "baseline": "historical", "labels_opened": False, "completed_at": exp.now()})
        progress(mid, k, stage="inference_complete", completed_cases=100)
    exp.save(OUT / mid / "inference_complete.json", {"treatment_judgments_attempted": 200, "labels_opened": False, "completed_at": exp.now()})


def stop(sig, frame):
    exp.STOP = True
    (OUT / "pause.request").write_text("User/supervisor requested pause\n")
    if CURRENT_CHILD is not None and CURRENT_CHILD.poll() is None:
        CURRENT_CHILD.send_signal(signal.SIGTERM)


def queue():
    global CURRENT_CHILD
    configure()
    OUT.mkdir(parents=True, exist_ok=True)
    lock = (OUT / "owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    global_lock = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(global_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = prepare()
    steps = [{**m, "status": "queued"} for m in manifest["models"]]
    for step in steps:
        exp.check_pause()
        marker = OUT / step["id"] / "inference_complete.json"
        if marker.exists():
            step["status"] = "completed"
            continue
        step["status"] = "running"
        exp.queue_state("running", steps, current=step["id"])
        exp.unload()
        with (OUT / (step["id"] + ".log")).open("a") as log:
            CURRENT_CHILD = subprocess.Popen([sys.executable, "-m", "tools.run_aftd100_prerouting_reuse", "infer", "--model-id", step["id"]], cwd=exp.ROOT, stdout=log, stderr=subprocess.STDOUT)
            code = CURRENT_CHILD.wait()
            CURRENT_CHILD = None
        if code or not marker.exists():
            step["status"] = "paused" if (OUT / "pause.request").exists() else "failed"
            exp.queue_state(step["status"], steps, current=step["id"], returncode=code)
            return
        step["status"] = "completed"
        exp.queue_state("running", steps)
        exp.unload()
    exp.save(OUT / "inference_complete.json", {"treatment_judgments_attempted": 800, "historical_controls": 800, "labels_opened": False, "completed_at": exp.now()})
    exp.queue_state("scoring", steps)
    code = subprocess.call([sys.executable, "-m", "tools.score_aftd100_prerouting_reuse"], cwd=exp.ROOT)
    exp.queue_state("completed" if code == 0 else "scoring_failed", steps, returncode=code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "queue", "infer"])
    parser.add_argument("--model-id", choices=[m[0] for m in exp.MODELS])
    args = parser.parse_args()
    configure()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        if args.command == "prepare":
            manifest = prepare()
            exp.queue_state("prepared", [{**m, "status": "queued"} for m in manifest["models"]])
        elif args.command == "queue":
            queue()
        else:
            assert args.model_id
            infer(args.model_id)
    except exp.PauseRequested:
        current = exp.read(OUT / "progress.json")
        exp.queue_state("paused", current.get("steps", []), current=current.get("current"))
    except Exception as exc:
        exp.save(OUT / "error.json", {"error": f"{type(exc).__name__}: {exc}", "at": exp.now()})
        raise


if __name__ == "__main__":
    main()
