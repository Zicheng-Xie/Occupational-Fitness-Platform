"""Shared-fact C1/C2 development ablation; one local model at a time.

prepare/infer cannot read gold. Pilot selection and final scoring are independent
offline processes. C2 reuses C1 and makes at most ONE logical correction call.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from occupational_fitness_rag.evaluation import shared_guard as guard
from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow
from tools import run_aftd100_prerouting_paired as legacy
from tools import run_aftd100_prerouting_reuse as prior

ROOT = legacy.ROOT
OUT = ROOT / "outputs/experiments/aftd100_shared_guard_20261209"
MODELS = [
    {
        "id": "q36_q8",
        "model": "qwen3.6:27b-q8_0",
        "digest": "80152c7d70ac9ce1a025b7882cde8bc8ce4d1a0d76fb543cc4baa9a81f6702e9",
    },
    {
        "id": "q38_q4",
        "model": "qwen3.8:27b-q4_K_M",
        "digest": "25b843619e944cd0ae6069f94ff4e5e26a16e109ccbc0a66a0f05979ed70098e",
    },
]
read, save, pin = legacy.read, legacy.save, legacy.pin


def configure():
    legacy.OUT = OUT
    path = OUT / "tokenizer.json"
    if guard.TOKEN_COUNTER is None and path.exists():
        manifest = OUT / "manifest.json"
        if manifest.exists():
            assert pin(path) == read(manifest)["tokenizer_sha256"], (
                "Installed tokenizer snapshot changed"
            )
        guard.TOKEN_COUNTER = guard.installed_qwen_counter(read(path))


def hashes():
    paths = [Path(__file__), Path(guard.__file__), ROOT / "tools/score_aftd100_shared_guard.py"]
    return {**legacy.source_hashes(), **{str(p.relative_to(ROOT)): pin(p) for p in paths}}


def progress(status, **extra):
    save(
        OUT / "progress.json",
        {"status": status, "updated_at": legacy.now(), "pid": os.getpid(), **extra},
    )


def immutable(path, obj):
    if path.exists():
        assert read(path) == obj, f"Frozen artifact changed: {path}"
    else:
        save(path, obj)


def prepare():
    configure()
    legacy.protect_references()
    selection = read(OUT / "pilot_ids.json")
    assert len(selection) == len(set(selection)) == 16
    parent = read(prior.OUT / "manifest.json")
    tags = {m["name"]: m for m in legacy.api("/api/tags")["models"]}
    for model in MODELS:
        assert tags[model["model"]]["digest"] == model["digest"]
    tokenizers = []
    for model in MODELS:
        info = legacy.api("/api/show", {"model": model["model"], "verbose": True})["model_info"]
        tokenizers.append({k: v for k, v in info.items() if k.startswith("tokenizer.")})
    assert tokenizers[0] == tokenizers[1], "Verify shared tokenizer rather than assume it"
    immutable(OUT / "tokenizer.json", tokenizers[0])
    configure()
    workflow = OccupationalFitnessWorkflow(ROOT / "configs/workflow.offline.yaml")
    rules = read(ROOT / "configs/rules/austroads_commercial_v1.yaml")["rules"]
    catalogue = read(ROOT / "data/knowledge/processed/source_catalogue.json")
    units = {u["source_id"]: u for u in read(legacy.CORPUS)["units"]}
    jobs = []
    for item in parent["inputs"]:
        cid = item["case_id"]
        base = legacy.original_payload(item, 10, units)
        assert pin(ROOT / item["input"]) == item["sha256"]
        assert (ROOT / item["input"]).read_text() == base["nurse_note"]
        audits, audit_pins = [], {}
        for model in MODELS:
            p = prior.OUT / model["id"] / "routing" / cid / "routing.json"
            audit = read(p)
            assert audit["note_sha256"] == item["sha256"]
            assert audit["model"] == model["model"]
            audits.append(audit["case"]["extraction_metadata"])
            audit_pins[model["id"]] = pin(p)
        started = perf_counter()
        facts = guard.shared_facts(
            base["nurse_note"], workflow.book.field_specs, item["modules"], audits
        )
        contracts, gaps = guard.bind_contracts(base, rules, catalogue)
        seconds = perf_counter() - started
        payload = {
            **base,
            "patient_fact_observations": [
                {k: f[k] for k in ("fact_id", "field", "value", "unit", "spans")}
                for f in facts["facts"]
            ],
            "unresolved_observations": facts["unresolved"],
            "condition_contracts": contracts,
            "contract_evidence_gaps": gaps,
            "observation_policy": "Partial source-verified shared observations. Unlisted facts are not false or missing. Formalised conditions are pending clinical review; apply originals and preserve uncertainty. No licensing conclusion supplied.",
        }
        folder = OUT / "inputs" / cid
        immutable(folder / "facts.json", facts)
        immutable(folder / "payload.json", payload)
        requests = {}
        for model in MODELS:
            request = guard.build_request(payload, model["model"])
            # Preflight worst permitted cap and feedback space before any calls.
            guard.build_request(payload, model["model"], cap=6144, feedback="x" * 8000)
            requests[model["id"]] = legacy.digest(request)
        jobs.append(
            {
                **item,
                "input_sha256": pin(folder / "payload.json"),
                "facts_sha256": pin(folder / "facts.json"),
                "request_sha256": requests,
                "audits_sha256": audit_pins,
                "fact_count": len(facts["facts"]),
                "contract_count": len(contracts),
                "evidence_gap_count": len(gaps),
            }
        )
        # CPU timings are observational, excluded from immutable configuration.
        if not (folder / "timing.json").exists():
            save(folder / "timing.json", {"preprocessing_seconds": seconds})
    assert len(jobs) == 100
    immutable(
        OUT / "manifest.json",
        {
            "protocol": guard.VERSION,
            "models": MODELS,
            "inputs": jobs,
            "pilot_ids": selection,
            "cases_per_model": 100,
            "top_k": 10,
            "context": 36864,
            "sources": hashes(),
            "corpus_sha256": pin(legacy.CORPUS),
            "tokenizer_sha256": pin(OUT / "tokenizer.json"),
            "runtime": legacy.api("/api/version"),
            "method": parent["method"],
            "evidence_mode": "strict_topk",
            "arms": {
                "c1": "Shared observations and structured checks; initial model proposal",
                "c2": "Reuse C1, at most one targeted correction if concrete program violations",
            },
            "recovery": {
                "initial_output_tokens": 3072,
                "truncated_output_tokens": 6144,
                "attempts_per_logical_call": 2,
                "logic_corrections": 1,
                "max_feedback_chars": 8000,
            },
            "evaluation_scope": "Existing100 development/regression cohort; pilot is mechanism verification, not blind evaluation",
            "reference_policy": "No labels in prepare/infer. All200 case pipelines finish before separate offline scoring",
            "timing_policy": "C1 initial API time; C2 includes initial plus any correction, retries and validator/preparation CPU. Cached extraction and historical M1 separately labelled, not current end-to-end timing",
            "promotion_gate": "Both models net-positive with no increase in false-fit reference-unfit; no automatic production promotion",
        },
    )
    progress("prepared", completed_cases=0, planned_cases=200)


def protect():
    legacy.protect_references()

    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(ROOT / "outputs"):
            allowed = path in {
                OUT / "manifest.json",
                OUT / "progress.json",
                OUT / "pause.request",
                OUT / "inference.owner.lock",
            }
            allowed |= path.is_relative_to(OUT / "inputs") or path.is_relative_to(OUT / "records")
            allowed |= path.parent == OUT and path.name.endswith((".tmp", "_complete.json"))
            if not allowed:
                raise PermissionError(
                    "Only prepared shared inputs and current run records allowed in inference"
                )

    sys.addaudithook(audit)


def infer_call(payload, model, path, feedback=None):
    request = guard.build_request(payload, model["model"], feedback=feedback)
    record = (
        read(path)
        if path.exists()
        else {
            "status": "pending",
            "attempts": [],
            "request": request,
            "payload_sha256": legacy.digest(payload),
            "model_digest": model["digest"],
        }
    )
    assert record["request"] == request and record["payload_sha256"] == legacy.digest(payload)
    if record.get("result") or record["status"] == "failed":
        return record
    cap, format_feedback = 3072, None
    for previous in record["attempts"]:
        if previous.get("raw_response", {}).get("done_reason") == "length":
            cap = 6144
        if previous.get("format_error"):
            format_feedback = (
                "Output schema/citation error: "
                + previous["format_error"]
                + ". Return the complete required JSON with valid supplied references. No target decision is provided."
            )
    while len(record["attempts"]) < 2:
        legacy.require_single_model(model["model"])
        extra = feedback or ""
        if format_feedback:
            extra += "\n" + format_feedback
        assert len(extra) <= 8000
        actual = guard.build_request(payload, model["model"], cap=cap, feedback=extra or None)
        attempt = {"status": "running", "request": actual, "started_at": legacy.now()}
        record["attempts"].append(attempt)
        record["status"] = "running"
        save(path, record)
        started = perf_counter()
        try:
            raw = legacy.judge.call_review(legacy.ENDPOINT, actual)
            attempt["raw_response"] = raw
            try:
                result = guard.parse(raw, payload, actual)
            except Exception as exc:
                # Only schema/binding/completion feedback. Never target labels.
                attempt["format_error"] = str(exc)[:600]
                raise
            record.update(status="completed", result=result)
            attempt["status"] = "completed"
        except Exception as exc:
            attempt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            if attempt.get("raw_response", {}).get("done_reason") == "length":
                cap = 6144
            if attempt.get("format_error"):
                format_feedback = (
                    "Output schema/citation error: "
                    + attempt["format_error"]
                    + ". Return a complete valid JSON. No target decision is provided."
                )
            record["status"] = "failed" if len(record["attempts"]) == 2 else "retrying"
        finally:
            attempt["seconds"] = perf_counter() - started
            save(path, record)
        if record.get("result"):
            break
    if not record.get("result"):
        record["status"] = "failed"
        save(path, record)
    return record


def assess_case(item, model):
    cid = item["case_id"]
    folder = OUT / "records" / model["id"] / cid
    final_path = folder / "final.json"
    if final_path.exists():
        return read(final_path)
    input_path = OUT / "inputs" / cid / "payload.json"
    assert pin(input_path) == item["input_sha256"]
    payload = read(input_path)
    assert (
        legacy.digest(guard.build_request(payload, model["model"]))
        == item["request_sha256"][model["id"]]
    )
    initial = infer_call(payload, model, folder / "initial.json")
    started = perf_counter()
    check = guard.validate(initial["result"], payload) if initial.get("result") else None
    cpu = perf_counter() - started
    save(folder / "initial_checks.json", check)
    final, corrected, final_check = initial, False, check
    if check and check["violations"]:
        legacy.check_pause()
        # Feedback contains concrete violations and the raw initial proposal;
        # no suggested fitness or historical/reference label.
        compact = {
            "violations": [
                {k: v for k, v in x.items() if k not in {"condition", "gate", "bindings"}}
                for x in check["violations"]
            ]
        }
        feedback = (
            guard.correction_feedback(compact)
            + "\nInitial proposal:\n"
            + legacy.digest(initial["result"])
        )
        # Actual draft is appended, not just a hash, for one targeted revision.
        import json

        feedback += "\n" + json.dumps(initial["result"], separators=(",", ":"))
        final = infer_call(payload, model, folder / "correction.json", feedback)
        corrected = True
        started = perf_counter()
        final_check = guard.validate(final["result"], payload) if final.get("result") else None
        cpu += perf_counter() - started
    result = {
        "case_id": cid,
        "result": final.get("result"),
        "correction_requested": corrected,
        "constraint_checks": final_check,
        "validation_seconds": cpu,
        "status": "failed"
        if not final.get("result")
        else "requires_review"
        if final_check["violations"]
        else "completed",
    }
    immutable(final_path, result)
    return result


def infer(mid, stage):
    configure()
    lock = (OUT / "inference.owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    protect()
    for p in (
        legacy.DATA / "reference/answer_key.json",
        prior.OUT / "q36_q8/top10/records/CASE-A3D9F568/baseline.json",
        OUT / "results.json",
    ):
        try:
            p.read_bytes()
        except PermissionError:
            continue
        raise AssertionError("Isolation failed")
    manifest = read(OUT / "manifest.json")
    assert hashes() == manifest["sources"]
    model = next(m for m in MODELS if m["id"] == mid)
    assert legacy.api("/api/version") == manifest["runtime"]
    assert (
        next(m for m in legacy.api("/api/tags")["models"] if m["name"] == model["model"])["digest"]
        == model["digest"]
    )
    jobs = [
        i for i in manifest["inputs"] if stage == "full" or i["case_id"] in manifest["pilot_ids"]
    ]
    for index, item in enumerate(jobs):
        legacy.check_pause()
        progress(
            "running",
            stage=stage,
            model=mid,
            case_id=item["case_id"],
            stage_completed=index,
            stage_total=len(jobs),
        )
        result = assess_case(item, model)
        if stage == "pilot" and result["status"] != "completed":
            save(
                OUT / "pilot_failure.json",
                {
                    "model": mid,
                    "case_id": item["case_id"],
                    "status": result["status"],
                    "labels_opened": False,
                },
            )
            raise RuntimeError("Pilot mechanical check failed; full batch held")
    save(
        OUT / f"{mid}_{stage}_complete.json",
        {"cases": len(jobs), "completed_at": legacy.now(), "labels_opened": False},
    )


def stop(sig, frame):
    legacy.STOP = True
    (OUT / "pause.request").write_text("User/supervisor pause\n")


def pilot_gate(manifest):
    issues = []
    for m in MODELS:
        for cid in manifest["pilot_ids"]:
            f = read(OUT / "records" / m["id"] / cid / "final.json")
            if f["status"] != "completed":
                issues.append({"model": m["id"], "case_id": cid, "status": f["status"]})
    gate = {
        "passed": not issues,
        "issues": issues,
        "kind": "mechanical_completion_and_no_remaining_hard_constraints_only",
        "reference_labels_read": False,
        "clinical_correctness_or_accuracy_established": False,
    }
    save(OUT / "pilot_gate.json", gate)
    return gate["passed"]


def run():
    configure()
    lock = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    legacy.check_pause()
    manifest = read(OUT / "manifest.json")
    assert manifest["sources"] == hashes()
    assert not legacy.api("/api/ps")["models"], "Another model is loaded; refusing overlap"
    for stage in ("pilot", "full"):
        for model in MODELS:
            legacy.check_pause()
            marker = OUT / f"{model['id']}_{stage}_complete.json"
            if marker.exists():
                continue
            code = subprocess.call(
                [
                    sys.executable,
                    "-m",
                    "tools.run_aftd100_shared_guard",
                    "infer",
                    "--model",
                    model["id"],
                    "--stage",
                    stage,
                ],
                cwd=ROOT,
            )
            legacy.unload()
            if code or not marker.exists():
                progress(
                    "paused"
                    if (OUT / "pause.request").exists()
                    else "pilot_requires_review"
                    if stage == "pilot" and (OUT / "pilot_failure.json").exists()
                    else "failed",
                    stage=stage,
                    model=model["id"],
                    returncode=code,
                )
                return
        if stage == "pilot" and not pilot_gate(manifest):
            progress(
                "pilot_requires_review",
                stage="pilot",
                message="Full batch held: failed calls or remaining concrete contradictions. No labels read.",
            )
            return
    save(
        OUT / "inference_complete.json",
        {"case_pipelines": 200, "completed_at": legacy.now(), "labels_opened": False},
    )
    legacy.check_pause()
    progress("scoring")
    code = subprocess.call([sys.executable, "-m", "tools.score_aftd100_shared_guard"], cwd=ROOT)
    progress("completed" if code == 0 else "scoring_failed", completed_cases=200, returncode=code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "infer", "run"])
    parser.add_argument("--model", choices=[m["id"] for m in MODELS])
    parser.add_argument("--stage", choices=["pilot", "full"], default="pilot")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    configure()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        {"prepare": prepare, "run": run, "infer": lambda: infer(args.model, args.stage)}[
            args.command
        ]()
    except legacy.PauseRequested:
        progress("paused")
        sys.exit(75)
