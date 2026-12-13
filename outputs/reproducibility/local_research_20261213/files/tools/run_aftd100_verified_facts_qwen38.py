"""M1: source-grounded patient facts, unchanged Qwen3.8/Top10 originals.

Opt-in development ablation. Does not alter production defaults or old runs.
Only the separate scorer can open reference answers or historical predictions.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import shutil
import signal
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from occupational_fitness_rag.case_intake.verified_facts import build_verified_facts
from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow
from tools import run_aftd100_prerouting_paired as legacy
from tools import run_aftd100_prerouting_reuse as prior

ROOT = legacy.ROOT
OUT = ROOT / "outputs/experiments/aftd100_qwen38_top10_verified_facts_20261209"
MODEL = "qwen3.8:27b-q4_K_M"
MODEL_DIGEST = "25b843619e944cd0ae6069f94ff4e5e26a16e109ccbc0a66a0f05979ed70098e"
CONTEXT = 36864
BASE = prior.OUT / "q38_q4/top10"
INTAKE = prior.OUT / "q38_q4/routing"
read, save, pin = legacy.read, legacy.save, legacy.pin


def configure():
    legacy.OUT = OUT


def hashes():
    files = [Path(__file__), ROOT / "tools/score_aftd100_verified_facts_qwen38.py",
             Path(sys.modules[build_verified_facts.__module__].__file__)]
    return {**legacy.source_hashes(), **{str(p.relative_to(ROOT)): pin(p) for p in files}}


def progress(status, **extra):
    save(OUT / "progress.json", {"status": status, "updated_at": legacy.now(),
                               "model": MODEL, "pid": os.getpid(), **extra})


def augment_payload(base, facts):
    """Forward partial observations, never rule traces, outcomes or reference labels."""
    payload = deepcopy(base)
    compact = []
    paragraphs = legacy.judge.patient_paragraphs(base["nurse_note"])
    for fact in facts["facts"]:
        # Adapter deliberately selects a small safe field set from audit data.
        quotes = fact.get("quotes", [])
        if not quotes:
            quotes = [span["quote"] for span in fact.get("spans", [])]
        assert quotes and all(q and q in base["nurse_note"] for q in quotes)
        item = {"field": fact["field"], "value": fact["value"],
                "unit": fact.get("unit"), "patient_quotes": list(dict.fromkeys(quotes))}
        compact.append(item)
    if compact:
        payload["patient_fact_observations"] = compact
        payload["fact_observation_policy"] = (
            "Partial source-grounded observations, not a rule-engine result or a fitness decision. "
            "Verify them against the complete original note paragraphs. Unlisted fields are not "
            "negative findings and do not automatically require tests. No conclusion is supplied."
        )
    assert payload["nurse_note"] == base["nurse_note"]
    assert payload["guideline_evidence"] == base["guideline_evidence"]
    assert paragraphs == legacy.judge.patient_paragraphs(payload["nurse_note"])
    return payload


def prepare():
    configure()
    legacy.protect_references()
    old = read(prior.OUT / "manifest.json")
    model = next(m for m in old["models"] if m["id"] == "q38_q4")
    assert model["model"] == MODEL and model["digest"] == MODEL_DIGEST
    tags = {m["name"]: m for m in legacy.api("/api/tags")["models"]}
    assert tags[MODEL]["digest"] == MODEL_DIGEST
    assert legacy.api("/api/version") == old["runtime"]
    workflow = OccupationalFitnessWorkflow(ROOT / "configs/workflow.offline.yaml")
    units = {u["source_id"]: u for u in read(legacy.CORPUS)["units"]}
    jobs = []
    for item in old["inputs"]:
        cid = item["case_id"]
        source = BASE / "records" / cid / "baseline.json"
        control = read(source)  # Unscored raw output; prepare process never calls a model.
        base = legacy.original_payload(item, 10, units)
        assert control.get("result") and control["payload"] == base
        assert control["model_digest"] == MODEL_DIGEST
        assert control["request"] == legacy.judge.build_request(base, MODEL, CONTEXT)
        directory = OUT / "records" / cid
        directory.mkdir(parents=True, exist_ok=True)
        dest = directory / "baseline.json"
        if dest.exists():
            assert pin(dest) == pin(source)
        else:
            shutil.copyfile(source, dest)
        audit_path = INTAKE / cid / "routing.json"
        audit = read(audit_path)
        assert audit["model"] == MODEL and audit["note_sha256"] == item["sha256"]
        text = (ROOT / item["input"]).read_text(encoding="utf-8")
        assert pin(ROOT / item["input"]) == item["sha256"] and text == base["nurse_note"]
        started = perf_counter()
        facts = build_verified_facts(text, workflow.book.field_specs, item["modules"], audit["case"]["extraction_metadata"])
        cpu_seconds = perf_counter() - started
        payload = augment_payload(base, facts)
        request = legacy.judge.build_request(payload, MODEL, CONTEXT)
        for output_cap in (1536, 3072, 6144):
            legacy.judge.build_request(payload, MODEL, CONTEXT, output_tokens=output_cap)
        assert request["messages"][0] == control["request"]["messages"][0]
        assert request["options"] == control["request"]["options"]
        existing = directory / "prerouted_input.json"
        if existing.exists():
            assert read(existing) == payload, "Prepared candidate changed"
        else:
            save(existing, payload)
        save(directory / "facts.json", facts)
        pair_path = directory / "pair.json"
        if not pair_path.exists():
            save(pair_path, {"case_id": cid, "same_evidence": True,
                             "baseline_sources": base["retrieved_source_ids"],
                             "prerouted_sources": payload["retrieved_source_ids"],
                             "evidence_mode": "frozen_top10_with_observations",
                             "facts_count": len(facts["facts"]), "payload_changed": payload != base,
                             "routing_seconds": cpu_seconds,
                             "historical_intake_seconds": audit["seconds"],
                             "historical_intake_reused": True})
        jobs.append({**item, "baseline_record_sha256": pin(dest),
                     "audit_sha256": pin(audit_path), "input_sha256": pin(existing),
                     "facts_sha256": pin(directory / "facts.json"),
                     "request_sha256": legacy.digest(request), "facts_count": len(facts["facts"]),
                     "payload_changed": payload != base})
    changed = sum(j["payload_changed"] for j in jobs)
    assert len(jobs) == 100 and changed > 0, "No effective intervention: do not run identical inputs"
    manifest = {
        "protocol": "aftd100_qwen38_top10_source_grounded_facts_m1",
        "cases": 100, "model": model, "context": CONTEXT, "top_k": 10,
        "method": old["method"], "evidence_mode": "strict_topk",
        "temperature": 0, "seed": 0, "think": False, "initial_output_tokens": 1536,
        "sources": hashes(), "runtime": old["runtime"], "inputs": jobs,
        "parent_manifest_sha256": pin(prior.OUT / "manifest.json"),
        "historical_control_origin": str(BASE.relative_to(ROOT)),
        "intake_origin": str(INTAKE.relative_to(ROOT)),
        "changed_payload_cases": changed, "total_forwarded_facts": sum(j["facts_count"] for j in jobs),
        "intervention": "Repair fact validation using existing same-model extraction and independent source observations; append only accepted typed patient observations and exact note quotes. Same legacy system prompt, fullnote, Top10 full originals, model and decoding",
        "omitted_changes": "No rule decision forwarding, rule override, evidence reranking/expansion, per-source screening, new model or final decision remapping",
        "timing": "Current judgment and validator CPU measured; historical baseline/intake times displayed separately, not claimed as current end-to-end measurement",
        "reference_policy": "Inference denies reference/gold, scored reports, baseline predictions and unfiltered routing audits. Only prepared facts and note/evidence payloads read. Offline scoring process after100 terminal records",
        "evaluation_scope": "Existing100 are a development/regression cohort; this is not a new blind/generalization evaluation",
        "recovery": "Preserve all attempts; at most3; same legacy1536 initial cap, double only on truncated output to6144; schema-only repair feedback, no gold feedback",
    }
    path = OUT / "manifest.json"
    if path.exists():
        assert read(path) == manifest, "Frozen candidate changed"
    else:
        save(path, manifest)
    progress("prepared", completed_cases=0, changed_payload_cases=changed)
    return manifest


def protect():
    legacy.protect_references()
    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(ROOT / "outputs") and (
            path.name in {"baseline.json", "full_top10.json", "assessment.json", "screened.json", "routing.json"}
            or path == OUT / "results.json"
        ):
            raise PermissionError("Historical predictions and unfiltered audits denied in inference")
    sys.addaudithook(audit)


def infer():
    configure()
    lock = (OUT / "inference.owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    protect()
    for p in (legacy.DATA / "reference/answer_key.json", OUT / "results.json",
              OUT / "records/CASE-A3D9F568/baseline.json", INTAKE / "CASE-A3D9F568/routing.json"):
        try:
            p.read_bytes()
        except PermissionError:
            continue
        raise AssertionError("Inference isolation failed")
    manifest = read(OUT / "manifest.json")
    assert manifest["sources"] == hashes()
    tags = {m["name"]: m for m in legacy.api("/api/tags")["models"]}
    assert tags[MODEL]["digest"] == MODEL_DIGEST
    legacy.require_single_model(MODEL)
    save(OUT / "leakage_preflight.json", {"source_answers": "blocked", "scored_reports": "blocked",
                                        "historical_predictions": "blocked", "unfiltered_audits": "blocked",
                                        "model": MODEL, "only_prepared_observations_forwarded": True})
    for i, item in enumerate(manifest["inputs"]):
        legacy.check_pause()
        cid = item["case_id"]
        folder = OUT / "records" / cid
        assert pin(folder / "prerouted_input.json") == item["input_sha256"]
        assert pin(folder / "facts.json") == item["facts_sha256"]
        payload = read(folder / "prerouted_input.json")
        request = legacy.judge.build_request(payload, MODEL, CONTEXT)
        assert legacy.digest(request) == item["request_sha256"]
        progress("running", stage="judgment", case_id=cid, completed_cases=i)
        legacy.assess(payload, MODEL, MODEL_DIGEST, CONTEXT, folder / "prerouted.json")
        progress("running", stage="case_finished", case_id=cid, completed_cases=i + 1)
    save(OUT / "inference_complete.json", {"cases_attempted": 100, "labels_opened": False,
                                           "completed_at": legacy.now()})
    progress("inference_complete", completed_cases=100)


def stop(sig, frame):
    legacy.STOP = True
    (OUT / "pause.request").write_text("User/supervisor requested pause\n", encoding="utf-8")


def run():
    configure()
    lock = (OUT / "owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    global_lock = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(global_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    legacy.check_pause()
    manifest = read(OUT / "manifest.json")
    assert manifest["sources"] == hashes()
    assert not legacy.api("/api/ps")["models"], "Other loaded model detected; do not overlap"
    if not (OUT / "inference_complete.json").exists():
        code = subprocess.call([sys.executable, "-m", "tools.run_aftd100_verified_facts_qwen38", "infer"], cwd=ROOT)
        if code or not (OUT / "inference_complete.json").exists():
            progress("paused" if (OUT / "pause.request").exists() else "failed", returncode=code)
            return
    legacy.check_pause()
    progress("scoring", completed_cases=100)
    code = subprocess.call([sys.executable, "-m", "tools.score_aftd100_verified_facts_qwen38"], cwd=ROOT)
    progress("completed" if code == 0 else "scoring_failed", completed_cases=100, returncode=code)
    legacy.unload()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run", "infer"])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    configure()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        {"prepare": prepare, "run": run, "infer": infer}[args.command]()
    except legacy.PauseRequested:
        state = read(OUT / "progress.json")
        state.update(status="paused", updated_at=legacy.now())
        save(OUT / "progress.json", state)
    except Exception as exc:
        progress("failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
