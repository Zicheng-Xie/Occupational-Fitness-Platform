"""Qwen3.5 Q4 DIRECT Top10 + D2; no reference access before offline scoring.

Reuse the frozen D2 worker/validation implementation without modifying Q36 code.
Historical selection and BOTH proposals come exclusively from this Q35 model.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import signal
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from tools import run_aftd100_q36_repaired as worker
from tools import run_aftd100_qwen35_9b_q4_top10 as history
from occupational_fitness_rag.evaluation import direct_d2 as method
from occupational_fitness_rag.evaluation import clinical_review_support as support

ROOT = worker.ROOT
OUT = ROOT / "outputs/experiments/aftd100_q35_q4_direct_d2_20261213"
MODEL = history.MODEL
MODEL_DIGEST = "56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90"
read, save, pin = worker.read, worker.save, worker.pin
LIMITS = {"max_api_calls": 400, "max_model_seconds": 86400,
          "per_call_timeout_seconds": 600, "max_attempts_per_call": 2,
          "audit_initial_tokens": 3072, "patch_initial_tokens": 4096,
          "max_output_tokens": 6144}


def hashes():
    paths = [Path(__file__), Path(worker.__file__), Path(method.__file__), Path(history.__file__),
             Path(history.parent.core.__file__),
             Path(method.d2.__file__), Path(method.d2.prior.__file__),
             Path(method.d2.prior.base.__file__), Path(support.__file__),
             ROOT / "tools/score_aftd100_q35_q4_direct_d2.py"]
    return {**worker.legacy.source_hashes(), **{str(p.relative_to(ROOT)): pin(p) for p in paths}}


def configure():
    worker.OUT, worker.MODEL, worker.MODEL_DIGEST = OUT, MODEL, MODEL_DIGEST
    worker.method, worker.LIMITS, worker.hashes = method, LIMITS, hashes
    worker.configure()


def direct_input(original, selection, screened, direct, units, catalogue):
    """Only whitelisted model outputs and exact retained source texts survive."""
    for record in (selection, screened, direct):
        assert record["model_digest"] == MODEL_DIGEST
    choices = selection["selections"]
    assert sorted(s["source_slot"] for s in choices) == sorted(e["source_slot"] for e in original["guideline_evidence"])
    assert all(type(s["keep"]) is bool for s in choices)
    expected = history.parent.core.filtered_payload(original, choices, units)
    assert expected == screened["payload"], "Historical screened payload differs from saved selection"
    assert screened["payload_sha256"] == worker.legacy.digest(expected)
    assert direct["payload"] == original
    assert direct["payload_sha256"] == worker.legacy.digest(original)
    for record in (screened, direct):
        assert record["request"]["model"] == MODEL
    assert expected["guideline_evidence"], "No retained evidence: cannot silently replace with Top10"
    assert set(expected["assessment_scope"]) <= {e["module"] for e in expected["guideline_evidence"]}
    for source in expected["guideline_evidence"]:
        assert sha256(source["source_text"].encode()).hexdigest() == source["text_sha256"]
    payload = support.augment(original, catalogue)
    assert payload["nurse_note"] == original["nurse_note"]
    assert payload["guideline_evidence"] == original["guideline_evidence"]
    return {"payload": payload, "incumbent": method.safe_prediction(direct),
            "alternate": method.safe_prediction(screened)}


def preflight_denials():
    targets = [history.DATA / "reference/answer_key.json", OUT / "results.json",
               worker.previous.OUT / "results_a.json",
               ROOT / "outputs/experiments/aftd100_q35_q4_screened_d2_20261212/results.json",
               ROOT / "outputs/experiments/aftd100_q36_correction_d2/results.json"]
    for p in targets:
        try:
            p.read_bytes()
        except PermissionError:
            continue
        raise AssertionError(f"Inference isolation failed: {p}")
    return {"reference_files": "blocked", "own_and_historical_scores": "blocked",
            "other_model_reports": "blocked", "labels_opened": False}


def dummy_audit(payload):
    return {"modules": [{"module": m, "applicable": True, "finding": "information_missing",
             "prerequisites_complete": False, "reason": "x" * 420,
             "premises": [{"patient_sentence": 1, "other_patient_sentence": 0,
                           "guideline_clause": 1, "state": "unknown", "role": "requirement",
                           "decisive": True, "statement": "x" * 260} for _ in range(6)]}
                        for m in payload["assessment_scope"]], "mechanical_flags": []}


def prepare():
    configure()
    extra = [history.OUT / "manifest.json", history.OUT / "inference_complete.json",
             history.parent.CORPUS]
    allowed = worker.protect(extra)
    isolation = preflight_denials()
    if (OUT / "manifest.json").exists():
        assert read(OUT / "manifest.json")["sources"] == hashes(), "Frozen experiment changed"
        print("Existing prepared100 preserved", flush=True)
        return
    parent = read(history.OUT / "manifest.json")
    assert (history.OUT / "inference_complete.json").exists()
    assert parent["model"] == MODEL and parent["model_digest"] == MODEL_DIGEST
    assert parent["top_k"] == 10 and parent["evidence_mode"] == "strict_topk"
    assert parent["method"] == "pageindex_rrf_predicate_navigation__literal_facets"
    assert parent["input_inventory_sha256"] == pin(history.DATA / "input_inventory.json")
    assert parent["corpus_sha256"] == pin(history.parent.CORPUS)
    inventory = {r["case_id"]: r for r in read(history.DATA / "input_inventory.json")}
    assert len(inventory) == 100 and len(parent["jobs"]) == 100
    tag = next(m for m in worker.legacy.api("/api/tags")["models"] if m["name"] == MODEL)
    assert tag["digest"] == MODEL_DIGEST and tag["details"]["quantization_level"] == "Q4_K_M"
    info = worker.legacy.api("/api/show", {"model": MODEL, "verbose": True})["model_info"]
    assert min(v for k, v in info.items() if k.endswith(".context_length")) >= 36864
    worker.immutable(OUT / "tokenizer.json", {k: v for k, v in info.items() if k.startswith("tokenizer.")})
    worker.COUNTER = None
    configure()
    units = {u["source_id"]: u for u in read(history.parent.CORPUS)["units"]}
    catalogue = read(ROOT / "data/knowledge/processed/source_catalogue.json")
    jobs = []
    for job in parent["jobs"]:
        cid = job["case_id"]
        folder = history.OUT / "records" / job["query_id"]
        paths = {n: folder / (n + ".json") for n in ("input", "selection", "screened", "full_top10")}
        allowed.update(p.resolve() for p in paths.values())
        assert pin(paths["input"]) == job["input_sha256"]
        original = read(paths["input"])
        assert worker.legacy.digest(original) == job["payload_sha256"]
        item = inventory[cid]
        assert pin(ROOT / item["input"]) == item["sha256"] == job["note_sha256"]
        assert original["nurse_note"] == (ROOT / item["input"]).read_text(encoding="utf-8")
        prepared = direct_input(original, read(paths["selection"]), read(paths["screened"]),
                                  read(paths["full_top10"]), units, catalogue)
        assert prepared["payload"]["assessment_scope"] == item["modules"]
        worker.immutable(OUT / "inputs" / cid / "input.json", prepared)
        payload = prepared["payload"]
        initial = method.build_request(payload, MODEL, worker.COUNTER, cap=LIMITS["audit_initial_tokens"])
        method.build_request(payload, MODEL, worker.COUNTER, audit=dummy_audit(payload),
                             incumbent=prepared["incumbent"], alternative=prepared["alternate"],
                             cap=LIMITS["max_output_tokens"])
        jobs.append({**{k: item[k] for k in ("case_id", "input", "sha256", "modules")},
                     "input_sha256": pin(OUT / "inputs" / cid / "input.json"),
                     "historical_files": {n: {"path": str(p.relative_to(ROOT)), "sha256": pin(p)} for n, p in paths.items()},
                     "kept": len(payload["guideline_evidence"]), "retrieved": len(original["guideline_evidence"]),
                     "audit_request_sha256": worker.legacy.digest(initial)})
    assert len({j["case_id"] for j in jobs}) == 100
    worker.immutable(OUT / "manifest.json", {
        "protocol": method.VERSION, "d2_protocol": method.d2.VERSION, "inputs": jobs, "cases": 100,
        "model": MODEL, "model_digest": MODEL_DIGEST, "runtime": worker.legacy.api("/api/version"),
        "sources": hashes(), "tokenizer_sha256": pin(OUT / "tokenizer.json"),
        "historical_manifest_sha256": pin(history.OUT / "manifest.json"),
        "baseline_origin": str(history.OUT.relative_to(ROOT)), "baseline_arm": "full_top10",
        "alternate_arm": "screened", "method": parent["method"], "top_k": 10,
        "evidence_mode": "strict_topk", "context": 36864, "decoding": {"temperature": 0, "seed": 0, "think": False},
        "budget": LIMITS, "planned_calls": 200, "retry_policy": "At most one validation repair per stage; all attempts preserved",
        "screening_policy": "DIRECT arm: all original Top10 texts and order unchanged; no filtering. Historical screened output is a fallible comparison proposal only; selection reasons never enter D2",
        "candidate": "New independent premise audits + equal-status screened/direct proposal review; fixed P/Q and local one-based indices; program aggregates module findings; validation failure retains DIRECT incumbent",
        "reference_policy": "Preparation whitelists own-model UNSCORED prediction records only; inference reads only prepared inputs and current records; independent scorer after100 terminal cases",
        "other_model_data_policy": "No Q36/Q38 predictions, audits, verified facts, unscored responses or labels reused",
        "cost_policy": "Historical selector and judgment time separate; every D2 audit/patch is newly called on Q35; no legacy D responses reused",
        "scope": "Same existing100 synthetic development cases; not an independent held-out cohort",
    })
    worker.immutable(OUT / "budget.json", {"api_calls": 0, "model_seconds": 0})
    save(OUT / "inputs/leakage_preflight.json", {**isolation, "cases_verified": 100,
         "all_complete_sources_preserved": True, "screening_reasons_in_requests": False,
         "other_model_outputs_in_requests": False, "baseline_arm": "full_top10", "unfiltered_original_top10": True, "model": MODEL})
    worker.progress("prepared", phase="prepared", completed_cases=0, total_cases=100)


def run():
    configure()
    lease = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    worker.legacy.check_pause()
    assert read(OUT / "manifest.json")["sources"] == hashes()
    worker.legacy.require_single_model(MODEL)
    if not (OUT / "inference_complete.json").exists():
        code = subprocess.call([sys.executable, "-u", "-m", "tools.run_aftd100_q35_q4_direct_d2",
                                "infer", "--lock-fd", str(lease.fileno())], cwd=ROOT, pass_fds=(lease.fileno(),))
        if any(m["name"] == MODEL for m in worker.legacy.api("/api/ps")["models"]):
            worker.legacy.api("/api/generate", {"model": MODEL, "keep_alive": 0})
        if code or not (OUT / "inference_complete.json").exists():
            worker.progress("paused" if (OUT / "pause.request").exists() else "budget_exhausted" if code == 76 else "stopped", returncode=code)
            return
    worker.legacy.check_pause()
    worker.progress("scoring", phase="independent_scoring", completed_cases=100)
    subprocess.run([sys.executable, "-m", "tools.score_aftd100_q35_q4_direct_d2"], cwd=ROOT, check=True)
    results = read(OUT / "results.json")
    worker.progress("completed", phase="finished", completed_cases=100, correct=results["summary"]["d2"]["correct"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run", "infer"])
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    configure()
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    try:
        {"prepare": prepare, "run": run, "infer": lambda: worker.infer(args.lock_fd)}[args.command]()
    except worker.legacy.PauseRequested:
        worker.progress("paused")
        sys.exit(75)
    except worker.BudgetExhausted:
        worker.progress("budget_exhausted")
        sys.exit(76)
    except Exception as exc:
        worker.progress("stopped", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
