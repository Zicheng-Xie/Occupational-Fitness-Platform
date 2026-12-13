"""Serial, answer-isolated ablation of upstream evidence routing on the frozen new100.

Inference and scoring MUST run in different processes. The baseline is freshly
judged; no previous decisions, reports, reference labels or rule outcomes enter
either judgment request. Production intake/routing only selects treatment evidence.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener

from occupational_fitness_rag.evaluation import retrieval_judgment as judge
from occupational_fitness_rag.llm import OllamaClient
from occupational_fitness_rag.pipeline.config import load_workflow_config
from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow
from occupational_fitness_rag.provenance import digest, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_prerouting_paired_20261207"
DATA = ROOT / "data/cases/aftd_guideline_100_20261202"
BASE = ROOT / "outputs/experiments/aftd100_qwen38_top10_paired_20261202"
CORPUS = ROOT / "outputs/experiments/scope88_shared_retrieval_v2/corpus.json"
ENDPOINT = "http://127.0.0.1:11434"
MODELS = [
    ("q35_q8", "Qwen3.5 9B Q8", "qwen3.5:9b-q8_0"),
    ("q35_q4", "Qwen3.5 9B Q4", "qwen3.5:9b-q4_K_M"),
    ("q36_q8", "Qwen3.6 27B Q8", "qwen3.6:27b-q8_0"),
    ("q38_q4", "Qwen3.8 27B Q4", "qwen3.8:27b-q4_K_M"),
]
KS = (10, 5)
ARMS = ("baseline", "prerouted")
PAYLOAD_KEYS = {
    "case_id", "assessment_scope", "licence_context", "nurse_note", "requested_top_k",
    "retrieved_source_ids", "evidence_mode", "reference_expansion",
    "cross_reference_audit", "guideline_evidence",
}
STOP = False
CURRENT_CHILD = None


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def pin(path):
    return sha256_bytes(Path(path).read_bytes())


def now():
    return datetime.now(timezone.utc).isoformat()


def api(path, body=None):
    request = Request(
        ENDPOINT + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({})).open(request, timeout=60) as response:
        return json.load(response)


def protect_references():
    """Deny source answers AND scored reports, including aliases/symlinks."""
    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        parts = set(path.parts)
        answers = bool(parts & {"reference", "gold"}) or path.name == "answer_key.json"
        reports = path.is_relative_to(ROOT / "outputs") and (
            path.name.endswith("results.json")
            or path.suffix == ".html"
            or path.name in {"data.json", "summary.json", "scoring.json"}
        )
        if answers or reports:
            raise PermissionError("Reference labels and scored reports forbidden in inference")
    sys.addaudithook(audit)


class PauseRequested(BaseException):
    pass


def check_pause():
    if STOP or (OUT / "pause.request").exists():
        raise PauseRequested()


def require_single_model(model):
    check_pause()
    others = [m["name"] for m in api("/api/ps")["models"] if m["name"] != model]
    if others:
        raise RuntimeError(f"Other models loaded; stop instead of overlapping: {others}")


def source_hashes():
    sources = [Path(__file__), Path(judge.__file__), ROOT / "configs/workflow.yaml"]
    for directory in ("case_intake", "pipeline", "rules", "retrieval", "schemas"):
        sources.extend(sorted((ROOT / "src/occupational_fitness_rag" / directory).glob("*.py")))
    sources.extend([
        ROOT / "src/occupational_fitness_rag/llm.py",
        ROOT / "src/occupational_fitness_rag/red_flag.py",
        ROOT / "configs/rules/austroads_commercial_v1.yaml",
        ROOT / "data/knowledge/processed/source_catalogue.json",
    ])
    return {str(path.relative_to(ROOT)): pin(path) for path in sources}


def plan():
    inventory = read(DATA / "input_inventory.json")
    parent = read(BASE / "manifest.json")
    assert len(inventory) == len({i["case_id"] for i in inventory}) == 100
    assert pin(DATA / "input_inventory.json") == parent["inputs_sha256"]
    assert pin(CORPUS) == parent["corpus_sha256"]
    tags = {m["name"]: m for m in api("/api/tags")["models"]}
    for _, _, model in MODELS:
        show = api("/api/show", {"model": model})
        limits = [v for key, v in show["model_info"].items() if key.endswith(".context_length")]
        assert limits and min(limits) >= parent["context"], "Insufficient checkpoint context"
    production, _ = load_workflow_config(ROOT / "configs/workflow.yaml")
    inputs = []
    for item in inventory:
        assert pin(ROOT / item["input"]) == item["sha256"]
        original = BASE / "records" / ("CASE:" + item["case_id"]) / "input.json"
        old = read(original)
        assert old["nurse_note"] == (ROOT / item["input"]).read_text(encoding="utf-8")
        assert old["assessment_scope"] == item["modules"]
        assert set(old) == PAYLOAD_KEYS
        inputs.append({**item, "baseline_input_sha256": pin(original)})
    result = {
        "protocol": "aftd100_prerouting_only_paired_v1", "created_date": "2026-12-07",
        "cases": 100, "models": [
            {"id": mid, "name": name, "model": model, "digest": tags[model]["digest"]}
            for mid, name, model in MODELS
        ],
        "top_ks": list(KS), "arms": list(ARMS), "planned_final_judgments": 1600,
        "method": parent["method"], "context": parent["context"],
        "temperature": 0, "seed": 0, "think": False,
        "judge_protocol": judge.PROTOCOL, "initial_output_tokens": 1536,
        "recovery": "Same both arms: at most 3 calls; double output on truncation up to6144; format-only feedback on invalid output; every call retained",
        "input_inventory_sha256": pin(DATA / "input_inventory.json"),
        "corpus_sha256": pin(CORPUS), "parent_manifest_sha256": pin(BASE / "manifest.json"),
        "runtime": api("/api/version"), "sources": source_hashes(), "inputs": inputs,
        "production_intake": production.llm.model_dump(mode="json"),
        "intake_overrides": {"model": "same as current judgment model", "model_digest": "pinned per model", "think": False, "timeout_seconds": 300},
        "control": "Fresh legacy judgment of identical frozen PageIndex+RRF/Literal facets originals; no previous prediction reused",
        "treatment": "Actual production grounded intake + semantic review + deterministic routing. exact_source binds actual catalogue sources, up toK, no padding. semantic_rag reuses original frozen PageIndex evidence. Same legacy judgment prompt; no facts/rule outcomes/routes added",
        "unchanged": "Full original note, source text, scope, judgment template, model, context, seed, temperature, output/recovery policy and three classes",
        "scope": "Evidence-routing ablation, not production final-rule authority or two-ended model-free finalization",
        "schedule": "One process/model at a time; one model's Top10 thenTop5; case-paired AB/BA alternating; intake reused acrossK within same model",
        "timing": "Judge API wall time includes retries/load; routing wall/API time separately; new end-to-end adds routing. Both reuse frozen retrieval: retrieval recomputation cost excluded, so no claim of total retrieval speedup",
        "references": "Blocked by audit hook in all inference workers. Separate offline scorer only after ALL1600 judgments attempted; never part of model messages",
    }
    target = OUT / "manifest.json"
    if target.exists():
        assert read(target) == result, "Frozen experiment identity changed"
    else:
        save(target, result)
    units = {u["source_id"]: u for u in read(CORPUS)["units"]}
    for item in inputs:
        for k in KS:
            payload = original_payload(item, k, units)
            for _, _, model in MODELS:
                judge.build_request(payload, model, parent["context"])
    save(OUT / "preflight.json", {
        "status": "passed", "original_cases": 100, "baseline_requests_verified": 800,
        "corpus_and_notes_hash_verified": True, "models_installed_and_context_verified": True,
        "reference_labels_read": False,
    })
    return result


def verify(manifest):
    assert source_hashes() == manifest["sources"], "Frozen source changed"
    assert pin(DATA / "input_inventory.json") == manifest["input_inventory_sha256"]
    assert pin(CORPUS) == manifest["corpus_sha256"]


def validate_catalogue(workflow, units):
    """Frozen corpus retains one original table heading omitted by the catalogue."""
    headed = []
    for unit in workflow.catalogue.units.values():
        frozen = units[unit["source_id"]]
        for key in ("document_sha256", "pdf_page", "bbox"):
            assert unit[key] == frozen[key], "Exact source resolves to a different PDF region"
        if unit["evidence_text"] != frozen["evidence_text"]:
            assert frozen["evidence_text"].endswith(unit["evidence_text"]), "Source criteria differ"
            # This is the one existing frozen original with its table heading.
            assert unit["source_id"] == "AFTD2022-DM-COM-008"
            assert frozen["evidence_text"][:-len(unit["evidence_text"])].strip() == (
                "Insulin-\ntreated \ndiabetes \n(except \ngestational \ndiabetes)\n\nCommercial standards"
            ), "Unexpected additional text in source binding"
            headed.append(unit["source_id"])
    return headed


def original_payload(item, k, units):
    assert pin(ROOT / item["input"]) == item["sha256"]
    path = BASE / "records" / ("CASE:" + item["case_id"]) / "input.json"
    assert pin(path) == item["baseline_input_sha256"]
    old = read(path)
    query = {"query_id": "CASE:" + item["case_id"], "case_id": item["case_id"],
             "module": "all_requested", "assessment_scope": item["modules"], "query": old["nurse_note"]}
    ranking = {"status": "completed", "query_id": query["query_id"], "source_ids": old["retrieved_source_ids"]}
    payload = judge.build_payload(query, ranking, units, k, "strict_topk")
    if k == 10:
        assert payload == old
    assert payload["guideline_evidence"] == old["guideline_evidence"][:k]
    return payload


def routed_payload(baseline, route_audit, workflow, units, k):
    if route_audit["evidence_mode"] == "semantic_rag":
        return deepcopy(baseline)
    from occupational_fitness_rag.schemas.red_flag_result import WorkflowRuleResult
    from occupational_fitness_rag.schemas.workflow import ClinicalCase

    result = WorkflowRuleResult.model_validate(route_audit["rule_result"])
    case = ClinicalCase.model_validate(route_audit["case"])
    evidence = workflow.retriever.bind_exact(result)
    workflow.config = workflow.config.model_copy(update={
        "retrieval": workflow.config.retrieval.model_copy(update={"top_k": k})
    })
    # Use the actual upstream ordering; never pass this production payload (which
    # contains rules/facts and a truncated note) to the legacy experiment model.
    selected = workflow._model_judgment_payload(case, result, evidence)["guideline_evidence"]
    ids = [entry["source_id"] for entry in selected]
    if not ids:
        raise ValueError("Exact binding returned no original evidence; no silent fallback")
    query = {"query_id": "CASE:" + baseline["case_id"], "case_id": baseline["case_id"],
             "module": "all_requested", "assessment_scope": baseline["assessment_scope"],
             "query": baseline["nurse_note"]}
    ranking = {"query_id": query["query_id"], "status": "completed", "source_ids": ids}
    payload = judge.build_payload(query, ranking, units, k, "strict_topk")
    assert set(payload) == set(baseline) == PAYLOAD_KEYS
    assert payload["nurse_note"] == baseline["nurse_note"]
    # Retain legacy evidence_mode/role in messages so arm/route is not a hint.
    return payload


def make_workflow(model, model_digest):
    workflow = OccupationalFitnessWorkflow(ROOT / "configs/workflow.offline.yaml")
    production, _ = load_workflow_config(ROOT / "configs/workflow.yaml")
    llm = production.llm.model_copy(update={
        "model": model, "model_digest": model_digest, "think": False, "timeout_seconds": 300,
    })
    workflow.config = workflow.config.model_copy(update={"llm": llm})
    return workflow


def route_case(workflow, item, directory, model):
    path = directory / "routing.json"
    if path.exists():
        record = read(path)
        assert record["note_sha256"] == item["sha256"]
        return record
    calls_path = directory / "routing_calls.json"
    calls = read(calls_path) if calls_path.exists() else []
    original = OllamaClient.generate

    def audited(client, system, payload, contract):
        require_single_model(model)
        assert client.config.model == model
        call = {"started_at": now(), "system": system, "payload": payload,
                "schema": contract.model_json_schema(), "model": model,
                "options": {"num_ctx": client.config.context_length,
                            "num_predict": client.config.max_output_tokens, "temperature": 0,
                            "seed": 0, "think": client.config.think}, "status": "running"}
        calls.append(call)
        save(calls_path, calls)
        start = perf_counter()
        try:
            value = original(client, system, payload, contract)
            call.update(status="completed", response=value.model_dump(mode="json"))
            return value
        except BaseException as exc:
            call.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            raise
        finally:
            call["seconds"] = perf_counter() - start
            save(calls_path, calls)

    OllamaClient.generate = audited
    started = perf_counter()
    try:
        note = (ROOT / item["input"]).read_text(encoding="utf-8")
        case, result = workflow.red_flag_from_text(note, item["case_id"], item["modules"])
        record = {"note_sha256": item["sha256"], "model": model,
                  "evidence_mode": result.internal_metadata["evidence_mode"],
                  "clinical_route": result.route, "case": case.model_dump(mode="json"),
                  "rule_result": result.model_dump(mode="json"),
                  "seconds": perf_counter() - started,
                  "api_seconds_all_attempts": sum(c.get("seconds", 0) for c in calls),
                  "calls": len(calls), "completed_at": now(),
                  "judgment_hints_forwarded": False}
        # Include time spent on a prior interrupted intake when resuming.
        record["seconds"] = max(record["seconds"], record["api_seconds_all_attempts"])
        save(path, record)
        return record
    finally:
        OllamaClient.generate = original


def assess(payload, model, model_digest, context, path):
    request = judge.build_request(payload, model, context)
    record = read(path) if path.exists() else {
        "payload": payload, "payload_sha256": digest(payload), "model_digest": model_digest,
        "request": request, "status": "pending", "attempts": [],
    }
    assert record["payload_sha256"] == digest(payload)
    assert record["model_digest"] == model_digest and record["request"] == request
    if record.get("result") or record["status"] == "failed":
        return record
    feedback = None
    cap = 1536
    for attempt in record["attempts"]:
        cap = attempt.get("next_output_tokens", cap)
        feedback = attempt.get("repair_feedback", feedback)
    while len(record["attempts"]) < 3:
        require_single_model(model)
        actual = judge.build_request(payload, model, context, output_tokens=cap, repair_feedback=feedback)
        attempt = {"request": actual, "started_at": now(), "status": "running"}
        record["attempts"].append(attempt)
        record["status"] = "running"
        save(path, record)
        start = perf_counter()
        try:
            raw = judge.call_review(ENDPOINT, actual)
            attempt["raw_response"] = raw
            result = judge.parse_review(raw, payload, actual)
            record.update(result=result, status="requires_review" if result["validation_warnings"] else "completed")
            attempt["status"] = "completed"
        except Exception as exc:
            attempt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            raw = attempt.get("raw_response", {})
            if raw.get("done_reason") == "length":
                cap = min(6144, cap * 2)
            elif isinstance(exc, judge.ReviewOutputError):
                feedback = exc.feedback()
            # No decision/label feedback. Transport failures get no fabricated result.
            attempt.update(next_output_tokens=cap, repair_feedback=feedback)
            record["status"] = "failed" if len(record["attempts"]) == 3 else "retrying"
        finally:
            attempt["seconds"] = perf_counter() - start
            save(path, record)
        if record.get("result"):
            return record
    record["status"] = "failed"
    save(path, record)
    return record


def group_progress(mid, k, **extra):
    group = OUT / mid / f"top{k}"
    records = list((group / "records").glob("*/*.json"))
    counts = {arm: {"attempted": 0, "valid": 0, "failed": 0} for arm in ARMS}
    for path in records:
        if path.stem not in ARMS:
            continue
        r = read(path)
        counts[path.stem]["attempted"] += int(r.get("result") is not None or r["status"] == "failed")
        counts[path.stem]["valid"] += int(r.get("result") is not None)
        counts[path.stem]["failed"] += int(r["status"] == "failed")
    save(group / "progress.json", {"updated_at": now(), "counts": counts, **extra})


def infer(mid):
    worker_lock = (OUT / "inference.owner.lock").open("a")
    fcntl.flock(worker_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    protect_references()
    for path in (DATA / "reference/answer_key.json", BASE / "results.json", OUT / "results.json"):
        try:
            path.read_bytes()
        except PermissionError:
            continue
        raise AssertionError("Reference/report isolation failed")
    manifest = read(OUT / "manifest.json")
    verify(manifest)
    current = next(m for m in manifest["models"] if m["id"] == mid)
    model = current["model"]
    assert next(m for m in api("/api/tags")["models"] if m["name"] == model)["digest"] == current["digest"]
    require_single_model(model)
    workflow = make_workflow(model, current["digest"])
    units = {u["source_id"]: u for u in read(CORPUS)["units"]}
    headed = validate_catalogue(workflow, units)
    save(OUT / mid / "leakage_preflight.json", {
        "status": "passed", "source_answers": "blocked", "all_scored_reports": "blocked",
        "models": [model], "full_note": True, "rule_decisions_in_judgment": False,
        "frozen_originals_retaining_pdf_table_heading": headed,
    })
    for k in KS:
        for index, item in enumerate(manifest["inputs"]):
            check_pause()
            cid = item["case_id"]
            base = original_payload(item, k, units)
            group_progress(mid, k, stage="routing", case_id=cid, completed_cases=index)
            route = route_case(workflow, item, OUT / mid / "routing" / cid, model)
            treatment = routed_payload(base, route, workflow, units, k)
            folder = OUT / mid / f"top{k}" / "records" / cid
            for arm, payload in (("baseline", base), ("prerouted", treatment)):
                save(folder / (arm + "_input.json"), payload)
            save(folder / "pair.json", {
                "case_id": cid, "note_sha256": item["sha256"],
                "evidence_mode": route["evidence_mode"], "clinical_route": route["clinical_route"],
                "routing_seconds": route["seconds"], "routing_calls": route["calls"],
                "same_evidence": base["retrieved_source_ids"] == treatment["retrieved_source_ids"],
                "baseline_sources": base["retrieved_source_ids"], "prerouted_sources": treatment["retrieved_source_ids"],
                "order": list(ARMS if index % 2 == 0 else reversed(ARMS)),
            })
            payloads = {"baseline": base, "prerouted": treatment}
            for arm in (ARMS if index % 2 == 0 else tuple(reversed(ARMS))):
                check_pause()
                group_progress(mid, k, stage="judgment", arm=arm, case_id=cid, completed_cases=index)
                assess(payloads[arm], model, current["digest"], manifest["context"], folder / (arm + ".json"))
            group_progress(mid, k, stage="case_finished", case_id=cid, completed_cases=index + 1)
        save(OUT / mid / f"top{k}" / "inference_complete.json", {"cases_attempted": 100, "labels_opened": False, "completed_at": now()})
        group_progress(mid, k, stage="inference_complete", completed_cases=100)
    save(OUT / mid / "inference_complete.json", {"judgments_attempted": 400, "labels_opened": False, "completed_at": now()})


def stop(sig, frame):
    global STOP
    STOP = True
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pause.request").write_text("User/supervisor requested pause\n", encoding="utf-8")
    if CURRENT_CHILD is not None and CURRENT_CHILD.poll() is None:
        CURRENT_CHILD.send_signal(signal.SIGTERM)


def unload():
    for model in api("/api/ps")["models"]:
        api("/api/generate", {"model": model["name"], "keep_alive": 0})
    assert not api("/api/ps")["models"]


def queue_state(status, steps, **extra):
    save(OUT / "progress.json", {"status": status, "steps": steps, "pid": os.getpid(), "updated_at": now(), **extra})


def queue():
    global CURRENT_CHILD
    OUT.mkdir(parents=True, exist_ok=True)
    lock = (OUT / "owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    global_lock = (ROOT / "outputs/experiments/local_model_experiment.lock").open("a")
    fcntl.flock(global_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = plan()
    steps = [{**m, "status": "queued"} for m in manifest["models"]]
    queue_state("running", steps)
    for step in steps:
        check_pause()
        marker = OUT / step["id"] / "inference_complete.json"
        if marker.exists():
            step["status"] = "completed"
            continue
        step["status"] = "running"
        queue_state("running", steps, current=step["id"])
        unload()
        with (OUT / (step["id"] + ".log")).open("a") as log:
            CURRENT_CHILD = subprocess.Popen(
                [sys.executable, "-m", "tools.run_aftd100_prerouting_paired", "infer", "--model-id", step["id"]],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            )
            code = CURRENT_CHILD.wait()
            CURRENT_CHILD = None
        if code or not marker.exists():
            step["status"] = "paused" if (OUT / "pause.request").exists() else "failed"
            queue_state(step["status"], steps, current=step["id"], returncode=code)
            return
        step["status"] = "completed"
        queue_state("running", steps)
        unload()
    save(OUT / "inference_complete.json", {"judgments_attempted": 1600, "labels_opened": False, "completed_at": now()})
    queue_state("scoring", steps)
    # New process: inference workers have exited; only this scorer reads references.
    code = subprocess.call([sys.executable, "-m", "tools.score_aftd100_prerouting_paired"], cwd=ROOT)
    queue_state("completed" if code == 0 else "scoring_failed", steps, returncode=code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "queue", "infer"])
    parser.add_argument("--model-id", choices=[m[0] for m in MODELS])
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        if args.command == "prepare":
            protect_references()
            manifest = plan()
            queue_state("prepared", [{**m, "status": "queued"} for m in manifest["models"]])
        elif args.command == "queue":
            queue()
        else:
            assert args.model_id
            infer(args.model_id)
    except PauseRequested:
        current = read(OUT / "progress.json") if (OUT / "progress.json").exists() else {}
        queue_state("paused", current.get("steps", []), current=current.get("current"))
    except Exception as exc:
        save(OUT / "error.json", {"error": f"{type(exc).__name__}: {exc}", "at": now()})
        raise


if __name__ == "__main__":
    main()
