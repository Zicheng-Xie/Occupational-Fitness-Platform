"""Run fixed Qwen3.6 M1/A and shared-prefix D2 on the December 14 cohort."""
from __future__ import annotations

import argparse
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import shutil
import signal
from statistics import mean, median
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

from occupational_fitness_rag.case_intake.model_intake import model_intake
from occupational_fitness_rag.case_intake.semantic_review import semantic_review
from occupational_fitness_rag.case_intake.traceable import extract_traceable_text
from occupational_fitness_rag.llm import OllamaClient
from tools import benchmark_q36_d2_prefix as prefix
from tools import run_fresh100_q35_screened_d2 as fresh
from tools import score_aftd100_q36_repaired as scoring

pilot, worker, d2, legacy = prefix.pilot, prefix.worker, prefix.d2, prefix.legacy
ROOT, MODEL, DIGEST = worker.ROOT, worker.MODEL, worker.MODEL_DIGEST
OUT = fresh.OUT.parent / "fresh100_q36_q8_d2_prefix_20261216"
INVENTORY = fresh.DATA / "input_inventory.json"
CATALOGUE = ROOT / "data/knowledge/processed/source_catalogue.json"
LIMITS = {**worker.LIMITS, "max_api_calls": 650, "max_model_seconds": 172800}
PHASES = ("intake", "m1", "a", "audit", "patch")
LABEL_FIELDS = frozenset({"reference_label", "expected_label", "module_labels", "matches_reference", "rationale_zh"})


def disk_guard():
    if shutil.disk_usage(OUT).free < 23 * 2**30:
        raise RuntimeError("Free space has fallen below 23 GiB")
    if sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) >= 512 * 2**20:
        raise RuntimeError("Experiment records have reached the 512 MiB storage budget")


def protect(retrieval_paths):
    allowed = {INVENTORY.resolve(), *(p.resolve() for p in retrieval_paths)}

    def guard(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if any(part.lower().startswith(("reference", "gold", "answer_key")) for part in path.parts):
            raise PermissionError("Answer or authoring source is inaccessible to inference")
        if path.is_relative_to(ROOT / "data/cases") and path not in allowed and not path.is_relative_to(fresh.NOTES):
            raise PermissionError("Only this cohort's public inventory and notes are permitted")
        if path.is_relative_to(ROOT / "outputs"):
            if path.name.endswith("results.json") or path.suffix == ".html":
                raise PermissionError("Scored reports are inaccessible to inference")
            if path not in allowed and not path.is_relative_to(OUT):
                raise PermissionError("Other experiment outputs are inaccessible to inference")

    sys.addaudithook(guard)
    for forbidden in (fresh.REFERENCE / "answer_key.json", fresh.OUT / "results.json",
                      OUT / "results.json", legacy.DATA / "reference/answer_key.json"):
        try:
            forbidden.read_bytes()
        except PermissionError:
            continue
        raise RuntimeError("Reference isolation check failed")


def assert_label_free(value):
    if isinstance(value, dict):
        if value.keys() & LABEL_FIELDS:
            raise ValueError("Answer metadata is forbidden in model inputs")
        for child in value.values():
            assert_label_free(child)
    elif isinstance(value, list):
        for child in value:
            assert_label_free(child)


def configure(manifest, counter):
    worker.OUT = legacy.OUT = worker.previous.OUT = OUT
    worker.COUNTER = worker.previous.COUNTER = counter
    worker.LIMITS = LIMITS
    require_model, call_review, generate = legacy.require_single_model, legacy.judge.call_review, OllamaClient.generate

    def guard_model(model):
        disk_guard()
        require_model(model)

    def guarded_chat(endpoint, request):
        for message in request["messages"]:
            if message["role"] == "user":
                import json
                assert_label_free(json.loads(message["content"]))
        return call_review(endpoint, request)

    def guarded_generate(client, system, payload, contract):
        guard_model(MODEL)
        assert_label_free(payload)
        return generate(client, system, payload, contract)

    def build(payload, model, count, **kwargs):
        req = pilot.build_variant(payload, model, count, variant="single_copy", **kwargs)
        default = pilot.build_variant(payload, model, count, variant="single_copy",
                                      cap=LIMITS["audit_initial_tokens"])
        return prefix.share_prefix(req, count, audit_default=default["messages"][0]["content"])

    legacy.require_single_model = guard_model
    legacy.judge.call_review = guarded_chat
    OllamaClient.generate = guarded_generate
    worker.method = SimpleNamespace(build_request=build, **{key: getattr(d2, key) for key in (
        "parse_audit", "parse_patch", "select", "audit_category", "ModuleAudit", "Premise",
    )})
    assert worker.read(OUT / "manifest.json") == manifest


def facts_for(item, note, workflow, folder):
    path = folder / "intake.json"
    if path.exists():
        return worker.read(path)
    fields = workflow.book.field_specs
    started = perf_counter()
    case = extract_traceable_text(note, item["case_id"], "api_input.txt", fields, modules=item["modules"])
    case, extracted = model_intake(case, fields, workflow.config.llm)
    case = case.model_copy(update={"extraction_metadata": extracted})
    case, _ = semantic_review(case, fields, workflow.config.llm)
    facts = worker.m1.build_verified_facts(note, fields, item["modules"], case.extraction_metadata)
    result = {"facts": facts, "seconds": perf_counter() - started}
    worker.immutable(path, result)
    return result


def snapshot_inputs():
    items = worker.read(INVENTORY)
    if len(items) != 100 or len({item["case_id"] for item in items}) != 100:
        raise ValueError("Expected 100 distinct fresh cases")
    retrieval_paths = [fresh.OUT / "retrieval/records" / ("CASE:" + i["case_id"]) / "input.json" for i in items]
    protect(retrieval_paths)
    pinned = []
    for item, retrieval_path in zip(items, retrieval_paths, strict=True):
        note_path = (ROOT / item["input"]).resolve()
        if note_path.parent != fresh.NOTES or worker.pin(note_path) != item["sha256"]:
            raise ValueError("Fresh case source or fingerprint changed")
        base = worker.read(retrieval_path)
        if (base["case_id"] != item["case_id"] or base["assessment_scope"] != item["modules"]
                or base["nurse_note"] != note_path.read_text(encoding="utf-8")
                or base["requested_top_k"] != 10 or base["evidence_mode"] != "strict_topk"):
            raise ValueError("Frozen Top10 belongs to a different case or method")
        ids = [e["source_id"] for e in base["guideline_evidence"]]
        if not ids or ids != base["retrieved_source_ids"] or any(
            sha256(e["source_text"].encode()).hexdigest() != e["text_sha256"] for e in base["guideline_evidence"]
        ):
            raise ValueError("Full Top10 source text or order changed")
        assert_label_free(base)
        path = OUT / "inputs" / item["case_id"] / "top10.json"
        worker.immutable(path, base)
        pinned.append({**item, "top10_sha256": worker.pin(path)})
    return pinned


def infer():
    disk_guard()
    inputs = snapshot_inputs()
    tags = {m["name"]: m["digest"] for m in legacy.api("/api/tags")["models"]}
    if tags.get(MODEL) != DIGEST:
        raise RuntimeError("Qwen3.6 Q8 weight fingerprint changed")
    info = legacy.api("/api/show", {"model": MODEL, "verbose": True})["model_info"]
    tokenizer = {k: v for k, v in info.items() if k.startswith("tokenizer.")}
    worker.immutable(OUT / "tokenizer.json", tokenizer)
    manifest = {
        "cohort": fresh.DATA.name, "inputs": inputs, "model": MODEL, "model_digest": DIGEST,
        "runtime": legacy.api("/api/version"), "budget": LIMITS, "script_sha256": worker.pin(__file__),
        "prefix_code_sha256": worker.pin(prefix.__file__), "input_inventory_sha256": worker.pin(INVENTORY),
        "method": "verified facts -> M1 and arithmetic A -> full Top10 D2 with shared audit prefix",
        "retrieval_reused": str((fresh.OUT / "retrieval").relative_to(ROOT)),
        "score_isolation": "Only the standalone scorer opens reference labels after all 100 terminal results.",
    }
    worker.immutable(OUT / "manifest.json", manifest)
    configure(manifest, pilot.installed_qwen_counter(tokenizer))
    workflow = legacy.make_workflow(MODEL, DIGEST)
    catalogue = worker.read(CATALOGUE)
    for i, item in enumerate(inputs):
        legacy.check_pause()
        cid = item["case_id"]
        folder = OUT / "records" / cid
        if (folder / "final.json").exists():
            continue
        input_path = OUT / "inputs" / cid / "top10.json"
        if worker.pin(input_path) != item["top10_sha256"]:
            raise RuntimeError("Frozen Top10 payload changed")
        base = worker.read(input_path)
        worker.progress("running", phase="source_fact_verification", case_id=cid, completed_cases=i, total_cases=100)
        intake = facts_for(item, base["nurse_note"], workflow, folder)
        verified = worker.m1.augment_payload(base, intake["facts"])
        worker.progress("running", phase="m1_full_top10")
        m1 = legacy.assess(verified, MODEL, DIGEST, 36864, folder / "m1.json")
        payload = worker.previous.support.augment(verified, catalogue)
        worker.progress("running", phase="a_arithmetic_full_top10")
        a = worker.previous.call(payload, folder / "a.json")
        if not m1.get("result") or not a.get("result"):
            final = {"status": "failed", "result": None, "labels_opened": False,
                     "error": "A required same-model proposal did not validate"}
        else:
            prepared = {"payload": payload, "incumbent": d2.safe_prediction(a), "alternate": d2.safe_prediction(m1)}
            worker.immutable(OUT / "inputs" / cid / "d2_input.json", prepared)
            worker.progress("running", phase="d2_independent_audit")
            audit = worker.call(prepared, folder / "audit.json")
            patch = None
            if audit.get("result"):
                worker.progress("running", phase="d2_pq_comparison")
                patch = worker.call(prepared, folder / "patch.json", audit=audit["result"])
            final = worker.final_record(prepared, audit, patch)
        worker.immutable(folder / "final.json", {"case_id": cid, **final})
        worker.progress("running", phase="case_complete", completed_cases=i + 1)
    worker.immutable(OUT / "inference_complete.json", {"cases": len(inputs), "labels_opened": False})


def read_case(item):
    cid = item["case_id"]
    folder = OUT / "records" / cid
    final = worker.read(folder / "final.json")
    if final["case_id"] != cid or final["labels_opened"] is not False or final["status"] not in {"failed", "retained", "corrected"}:
        raise RuntimeError("Case is missing a terminal, label-blind record")
    stage_records = {name: worker.read(folder / f"{name}.json") if (folder / f"{name}.json").exists() else {}
                     for name in PHASES}
    times = {name: sum(a.get("seconds", 0) for a in stage_records[name].get("attempts", [])) for name in PHASES}
    times["intake"] = stage_records["intake"].get("seconds", 0)
    attempt_stats = {k: [{field: (a.get("raw_response") or {}).get(field, 0)
                          for field in ("prompt_eval_cached_count", "prompt_eval_duration", "load_duration")}
                         for a in stage_records[k].get("attempts", [])] for k in ("audit", "patch")}
    return {"case_id": cid, "modules": item["modules"], "outcome": final["status"],
            "time_seconds_by_stage": times, "d2_api_seconds": times["audit"] + times["patch"],
            "total_recorded_seconds": sum(times.values()), "d2_attempts": attempt_stats,
            "audit_failed": final.get("audit_failed", False), "patch_failed": final.get("patch_failed", False),
            **{arm: {"fitness": (record.get("result") or {}).get("fitness")} for arm, record in (
                ("m1", stage_records["m1"]), ("a", stage_records["a"]), ("d2", final),
            )}}


def score():
    manifest = worker.read(OUT / "manifest.json")
    items = manifest["inputs"]
    if (worker.read(OUT / "inference_complete.json") != {"cases": 100, "labels_opened": False}
            or len(items) != 100 or manifest["input_inventory_sha256"] != worker.pin(INVENTORY)):
        raise RuntimeError("Fresh inference is incomplete")
    rows = [read_case(item) for item in items]
    for item in items:
        if worker.pin(ROOT / item["input"]) != item["sha256"]:
            raise RuntimeError("Note fingerprint changed before scoring")
    labels = {row["case_id"]: row for row in worker.read(fresh.REFERENCE / "answer_key.json")["cases"]}
    if set(labels) != {item["case_id"] for item in items}:
        raise RuntimeError("Unexpected reference cohort")
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    for row, item in zip(rows, items, strict=True):
        label = labels[row["case_id"]]
        if label["input_sha256"] != item["sha256"]:
            raise RuntimeError("Reference and frozen note hashes differ")
        row["reference"] = mapping[label["reference_label"]]
        for arm in ("m1", "a", "d2"):
            row[arm]["matches_reference"] = row[arm]["fitness"] == row["reference"]
    summary = {arm: scoring.metrics(rows, arm) for arm in ("m1", "a", "d2")}
    old = worker.read(prefix.CONTROL / "results.json")
    previous = old["summary"]["compact_d2"]
    earlier_seconds = old["compact_api_wall_time"]["sum"]
    d2_seconds = sum(row["d2_api_seconds"] for row in rows)
    patches = [a for row in rows for a in row["d2_attempts"]["patch"]]
    worker.save(OUT / "results.json", {
        "cohort": manifest["cohort"], "model": MODEL, "summary": summary,
        "paired_against_a": scoring.paired(rows, "a", "d2"),
        "matched_old_cohort_comparison": False,
        "old_compact_d2": {"correct": previous["correct"], "d2_seconds": earlier_seconds},
        "fresh_vs_old_accuracy_change_pp": 100 * (summary["d2"]["accuracy_all"] - previous["accuracy_all"]),
        "seconds_by_stage": {stage: sum(row["time_seconds_by_stage"][stage] for row in rows) for stage in PHASES},
        "d2_seconds": d2_seconds, "d2_mean_seconds": d2_seconds / 100,
        "fresh_vs_old_d2_seconds_change": d2_seconds - earlier_seconds,
        "new_run_case_seconds_mean": mean(row["total_recorded_seconds"] for row in rows),
        "new_run_case_seconds_median": median(row["total_recorded_seconds"] for row in rows),
        "pq_requests": len(patches), "pq_cache_hits": sum(a["prompt_eval_cached_count"] > 0 for a in patches),
        "pq_cached_tokens": sum(a["prompt_eval_cached_count"] for a in patches),
        "audit_failed": sum(row["audit_failed"] for row in rows),
        "patch_failed": sum(row["patch_failed"] for row in rows),
        "timing_scope": "Previously frozen retrieval excluded from new-run time. Only D2 API time "
                        "is comparable with old compact D2, and the cohorts and prompt layout both differ.",
        "rows": rows,
    })
    worker.progress("completed", phase="independently_scored", completed_cases=100,
                    total_cases=100, correct=summary["d2"]["correct"], accuracy=summary["d2"]["accuracy_all"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "infer", "score"))
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    worker.OUT = legacy.OUT = OUT
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, worker.stop)
    try:
        if args.command == "run":
            with (OUT.parent / "local_model_experiment.lock").open("a") as lease:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                legacy.check_pause()
                if not (OUT / "inference_complete.json").exists():
                    if legacy.api("/api/ps")["models"]:
                        raise RuntimeError("Another local model session is active")
                    try:
                        subprocess.run([sys.executable, "-u", "-m", __spec__.name, "infer",
                                        "--lock-fd", str(lease.fileno())], pass_fds=(lease.fileno(),), check=True)
                    finally:
                        prefix.unload()
                legacy.check_pause()
                subprocess.run([sys.executable, "-m", __spec__.name, "score"], check=True)
        elif args.command == "infer":
            if args.lock_fd is None:
                parser.error("infer requires the supervisor lock")
            fcntl.flock(args.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            infer()
        else:
            score()
    except legacy.PauseRequested:
        worker.progress("paused")
        return 75
    except worker.BudgetExhausted:
        worker.progress("budget_exhausted")
        return 76
    except subprocess.CalledProcessError as exc:
        if args.command == "run" and (OUT / "inference_complete.json").exists():
            worker.progress("scoring_failed", returncode=exc.returncode)
        return exc.returncode
    except Exception as exc:
        worker.progress("stopped", error=f"{type(exc).__name__}: {exc}")
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
