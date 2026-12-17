"""Profile archived D2 calls and benchmark reversible prompt compaction locally."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import fcntl
import json
from pathlib import Path
import shutil
import signal
from statistics import median
from types import SimpleNamespace

from occupational_fitness_rag.evaluation import comparative_correction_repaired as d2
from occupational_fitness_rag.evaluation.shared_guard import installed_qwen_counter
from tools import run_aftd100_q36_repaired as worker

ROOT = worker.ROOT
EXPERIMENTS = ROOT / "outputs/experiments"
BASELINE = EXPERIMENTS / "aftd100_q36_correction_d2"
OUT = EXPERIMENTS / "aftd100_q36_d2_latency_20261215"
STAGES = {
    "direct": "aftd100_qwen36_27b_q8_top10_paired_20261202/records/*/full_top10.json",
    "m1": "aftd100_qwen36_top10_verified_facts_20261209/records/*/prerouted.json",
    "a": "aftd100_q36_accuracy_20261210/records/a/*/judgment.json",
    "d_audit": "aftd100_q36_correction_d/records/*/audit.json",
    "d_patch": "aftd100_q36_correction_d/records/*/patch.json",
    "d2_audit": "aftd100_q36_correction_d2/records/*/audit.json",
    "d2_patch": "aftd100_q36_correction_d2/records/*/patch.json",
}
MIN_FREE_BYTES = 30 * 2**30
MAX_PILOT_BYTES = 32 * 2**20
METRICS = (
    "total_duration", "load_duration", "prompt_eval_duration", "eval_duration",
    "prompt_eval_count", "prompt_eval_cached_count", "eval_count", "done_reason",
)
COMPACT_INSTRUCTION = (
    "\nThe original note is supplied once as the complete ordered patient_sentences. "
    "The full original passages are supplied once as guideline_clauses, grouped "
    "by source_slot. guideline_evidence contains the metadata for those same "
    "original passages. No source text was removed. Cite the same numbered "
    "patient sentences and global guideline clauses."
)
CONCISE_INSTRUCTION = (
    "\nUse brief evidence statements and reasons. Avoid restating the same fact "
    "in multiple reason fields. Keep every decisive premise, necessary exception, "
    "conflict, prerequisite, required index and applicable module."
)


def compact_request(request):
    """Keep all original characters and citation IDs. Fail on any missing span."""
    request = deepcopy(request)
    message = request["messages"][1]
    wire = json.loads(message["content"])
    sentences = wire["patient_sentences"]
    if "".join(row["text"] for row in sentences) != wire["nurse_note"]:
        raise ValueError("Sentence spans do not reconstruct the original patient note")
    by_source = {}
    for clause in wire["guideline_clauses"]:
        by_source.setdefault(clause["source_slot"], []).append(clause["text"])
    for evidence in wire["guideline_evidence"]:
        original = evidence.pop("source_text")
        if "".join(by_source[evidence["source_slot"]]) != original:
            raise ValueError("Clause spans do not reconstruct a full Top10 passage")
    del wire["nurse_note"], wire["patient_paragraphs"]
    message["content"] = json.dumps(wire, ensure_ascii=False, separators=(",", ":"))
    request["messages"][0]["content"] += COMPACT_INSTRUCTION
    return request


def build_variant(payload, model, count, *, variant, **kwargs):
    request = d2.build_request(payload, model, count, **kwargs)
    if variant == "single_copy":
        request = compact_request(request)
    if variant == "concise_output":
        request["messages"][0]["content"] += CONCISE_INSTRUCTION
    return request


def stage_stats(paths):
    records = [worker.read(path) for path in paths]
    attempts = [attempt for record in records for attempt in record.get("attempts", [])]
    raw = [a["raw_response"] for a in attempts if "total_duration" in a.get("raw_response", {})]
    return {
        "records": len(records),
        "new_attempts": len(attempts),
        "responses_with_timing": len(raw),
        "replayed_records": sum(bool(record.get("reused_from")) for record in records),
        "extra_attempts": sum(max(0, len(r.get("attempts", [])) - 1) for r in records),
        "wall_seconds": sum(a.get("seconds", 0) for a in attempts),
        "retry_seconds": sum(a.get("seconds", 0) for r in records for a in r.get("attempts", [])[1:]),
        "seconds": {k: sum(r.get(k, 0) for r in raw) / 1e9 for k in METRICS if k.endswith("duration")},
        "median_tokens": {k: median(r[k] for r in raw if k in r) for k in METRICS
                          if k.endswith("count") and any(k in r for r in raw)},
        "cached_responses": sum(r.get("prompt_eval_cached_count", 0) > 0 for r in raw),
        "done_reasons": dict(Counter(r.get("done_reason") for r in raw)),
    }


def profile():
    stages = {name: stage_stats(sorted(EXPERIMENTS.glob(pattern))) for name, pattern in STAGES.items()}
    count = installed_qwen_counter(worker.read(BASELINE / "tokenizer.json"))
    sizes = {"audit": [], "patch": []}
    for stage in sizes:
        for path in sorted(BASELINE.glob(f"records/*/{stage}.json")):
            request = worker.read(path)["request"]
            compact = compact_request(request)
            wire = json.loads(request["messages"][1]["content"])
            sizes[stage].append({
                "original": sum(count(m["content"]) for m in request["messages"]),
                "single_copy": sum(count(m["content"]) for m in compact["messages"]),
                "case_text": count(wire["nurse_note"]),
                "top10_text": sum(count(e["source_text"]) for e in wire["guideline_evidence"]),
            })
    result = {
        "stages": stages,
        "prompt_token_estimates": {
            stage: {"n": len(rows), **{k: median(r[k] for r in rows) for k in rows[0]},
                    "median_pct_reduction": 100 * median(1 - r["single_copy"] / r["original"] for r in rows)}
            for stage, rows in sizes.items()
        },
    }
    worker.save(OUT / "profile.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def space_check():
    if shutil.disk_usage(OUT).free < MIN_FREE_BYTES:
        raise RuntimeError("Pilot paused to preserve 30 GiB free on the workspace volume")
    if sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) >= MAX_PILOT_BYTES:
        raise RuntimeError("Pilot output reached its 32 MiB budget")


def choose_inputs(manifest):
    """Choose one median-sized note per scope size, before any label access."""
    selection = []
    for scope in (1, 2):
        candidates = [item for item in manifest["inputs"] if len(item["modules"]) == scope]
        candidates.sort(key=lambda item: ((ROOT / item["input"]).stat().st_size, item["case_id"]))
        selection.append(candidates[len(candidates) // 2])
    return selection


def benchmark():
    with (EXPERIMENTS / "local_model_experiment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker.OUT = OUT
        worker.legacy.OUT = OUT
        signal.signal(signal.SIGTERM, worker.stop)
        signal.signal(signal.SIGINT, worker.stop)
        permitted = [BASELINE / "manifest.json", BASELINE / "tokenizer.json"]
        manifest = worker.read(permitted[0])
        chosen = choose_inputs(manifest)
        permitted.extend(BASELINE / "inputs" / i["case_id"] / "input.json" for i in chosen)
        worker.protect(permitted)
        for forbidden in (
            BASELINE / "results.json",
            ROOT / "data/cases/aftd_guideline_100_20261202/reference/answer_key.json",
        ):
            try:
                forbidden.read_bytes()
            except PermissionError:
                continue
            raise AssertionError("Reference access should have been blocked")
        worker.legacy.check_pause()
        space_check()
        assert worker.legacy.api("/api/version") == manifest["runtime"]
        assert next(x for x in worker.legacy.api("/api/tags")["models"] if x["name"] == worker.MODEL)["digest"] == worker.MODEL_DIGEST
        worker.legacy.require_single_model(worker.MODEL)
        assert worker.pin(permitted[1]) == manifest["tokenizer_sha256"]
        worker.COUNTER = installed_qwen_counter(worker.read(permitted[1]))
        worker.LIMITS = {**worker.LIMITS, "max_api_calls": 24, "max_model_seconds": 7200}
        cases = [item["case_id"] for item in chosen]
        worker.immutable(OUT / "manifest.json", {
            "model": worker.MODEL, "model_digest": worker.MODEL_DIGEST, "runtime": manifest["runtime"],
            "cases": cases, "prompt_variants": ["original", "single_copy", "concise_output"],
            "source_sha256": worker.pin(Path(__file__)), "budget": worker.LIMITS,
            "reference_policy": "No reference labels or historical scores are read by this pilot",
        })
        try:
            for index, item in enumerate(chosen):
                cid = item["case_id"]
                inp = BASELINE / "inputs" / cid / "input.json"
                assert worker.pin(inp) == item["input_sha256"]
                record = worker.read(inp)
                prepared = {k: record[k] for k in ("payload", "incumbent", "alternate")}
                variants = ("original", "single_copy", "concise_output")
                if index == 1:
                    variants = tuple(reversed(variants))
                for variant in variants:
                    worker.legacy.check_pause()
                    space_check()
                    folder = OUT / "records" / cid / variant
                    if (folder / "final.json").exists():
                        continue
                    worker.method = SimpleNamespace(**{
                        name: getattr(d2, name) for name in (
                            "parse_audit", "parse_patch", "select", "audit_category", "ModuleAudit", "Premise",
                        )
                    })

                    def build(payload, model, count, selected=variant, **kwargs):
                        space_check()
                        return build_variant(payload, model, count, variant=selected, **kwargs)

                    worker.method.build_request = build
                    worker.progress("running", case_id=cid, variant=variant, phase="audit")
                    audit = worker.call(prepared, folder / "audit.json")
                    patch = None
                    if audit.get("result"):
                        worker.progress("running", case_id=cid, variant=variant, phase="comparison")
                        patch = worker.call(prepared, folder / "patch.json", audit=audit["result"])
                    worker.immutable(folder / "final.json", {"case_id": cid, **worker.final_record(prepared, audit, patch)})
            worker.progress("completed", phase="done")
        finally:
            if any(m["name"] == worker.MODEL for m in worker.legacy.api("/api/ps")["models"]):
                worker.legacy.api("/api/generate", {"model": worker.MODEL, "keep_alive": 0})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("profile", "run"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.command == "profile":
        profile()
        return
    try:
        benchmark()
    except worker.legacy.PauseRequested:
        worker.progress("paused")
    except worker.BudgetExhausted:
        worker.progress("budget_exhausted")
    except Exception as exc:
        worker.progress("stopped", error=str(exc))
        raise


if __name__ == "__main__":
    main()
