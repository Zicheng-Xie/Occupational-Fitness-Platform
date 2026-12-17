"""Qwen3.6-only accuracy campaign against the frozen83/100 M1 baseline.

A: exact arithmetic, clause-trigger-first, answer-last. B (if A does not improve
under the declared criteria): independently audit originals, then judge with A.
Fixed candidates; no case-specific answer selection or labels in inference.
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

from occupational_fitness_rag.evaluation import clinical_review_support as support
from occupational_fitness_rag.evaluation.shared_guard import installed_qwen_counter
from tools import run_aftd100_prerouting_paired as legacy
from tools import run_aftd100_verified_facts as m1

ROOT = legacy.ROOT
OUT = ROOT / "outputs/experiments/aftd100_q36_accuracy_20261210"
MODEL, MODEL_DIGEST = m1.MODEL, m1.MODEL_DIGEST
read, save, pin = legacy.read, legacy.save, legacy.pin
COUNTER = None


class BudgetExhausted(BaseException):
    pass


def configure():
    global COUNTER
    legacy.OUT = OUT
    if COUNTER is None and (OUT / "tokenizer.json").exists():
        COUNTER = installed_qwen_counter(read(OUT / "tokenizer.json"))


def hashes():
    from occupational_fitness_rag.evaluation import shared_guard

    paths = [
        Path(__file__),
        Path(support.__file__),
        Path(shared_guard.__file__),
        ROOT / "tools/score_aftd100_q36_accuracy.py",
    ]
    return {**legacy.source_hashes(), **{str(p.relative_to(ROOT)): pin(p) for p in paths}}


def immutable(path, value):
    if path.exists():
        assert read(path) == value, f"Frozen configuration changed: {path}"
    else:
        save(path, value)


def progress(status, **extra):
    save(
        OUT / "progress.json",
        {"status": status, "model": MODEL, "pid": os.getpid(), "updated_at": legacy.now(), **extra},
    )


def prepare():
    legacy.protect_references()
    parent = read(m1.OUT / "manifest.json")
    assert parent["sources"] == m1.hashes(), "83 baseline code must remain unchanged"
    assert parent["model"]["model"] == MODEL and parent["model"]["digest"] == MODEL_DIGEST
    assert legacy.api("/api/version") == parent["runtime"]
    assert (
        next(x for x in legacy.api("/api/tags")["models"] if x["name"] == MODEL)["digest"]
        == MODEL_DIGEST
    )
    info = legacy.api("/api/show", {"model": MODEL, "verbose": True})["model_info"]
    immutable(OUT / "tokenizer.json", {k: v for k, v in info.items() if k.startswith("tokenizer.")})
    configure()
    catalogue = read(ROOT / "data/knowledge/processed/source_catalogue.json")
    jobs = []
    for item in parent["inputs"]:
        cid = item["case_id"]
        old = m1.OUT / "records" / cid / "prerouted_input.json"
        assert pin(old) == item["input_sha256"]
        base = read(old)
        assert base["nurse_note"] == (ROOT / item["input"]).read_text(encoding="utf-8")
        payload = support.augment(base, catalogue)
        assert (
            payload["nurse_note"] == base["nurse_note"]
            and payload["guideline_evidence"] == base["guideline_evidence"]
        )
        folder = OUT / "inputs" / cid
        immutable(folder / "input.json", payload)
        # Reserve both recovery cap and worst-size independent audit observations.
        support.build_request(payload, MODEL, COUNTER, cap=6144, feedback="x" * 4000)
        support.build_request(payload, MODEL, COUNTER, cap=3072, feedback="x" * 4000, audit=True)
        worst_b = {
            **payload,
            "independent_source_review": {
                "observations": [
                    {
                        "module": item["modules"][0],
                        "patient_paragraph": 1,
                        "source_slot": 1,
                        "observation": "x" * 320,
                    }
                    for _ in range(6)
                ],
                "policy": "Independent model observations; verify full originals.",
            },
        }
        support.build_request(
            worst_b, MODEL, lambda text: COUNTER(text) + 6 * 320 * 4, cap=6144, feedback="x" * 4000
        )
        jobs.append(
            {
                "case_id": cid,
                "input": item["input"],
                "sha256": item["sha256"],
                "modules": item["modules"],
                "input_sha256": pin(folder / "input.json"),
                "m1_input_sha256": item["input_sha256"],
                "a_request_sha256": legacy.digest(support.build_request(payload, MODEL, COUNTER)),
                "arithmetic_quantities": len(payload["arithmetic_support"]["note_quantities"]),
                "arithmetic_comparisons": len(payload["arithmetic_support"]["comparisons"]),
            }
        )
    assert len(jobs) == 100
    immutable(
        OUT / "manifest.json",
        {
            "protocol": support.VERSION,
            "inputs": jobs,
            "cases": 100,
            "model": MODEL,
            "model_digest": MODEL_DIGEST,
            "sources": hashes(),
            "context": 36864,
            "runtime": parent["runtime"],
            "tokenizer_sha256": pin(OUT / "tokenizer.json"),
            "m1_manifest_sha256": pin(m1.OUT / "manifest.json"),
            "baseline_origin": str(m1.OUT.relative_to(ROOT)),
            "method": parent["method"],
            "top_k": 10,
            "evidence_mode": "strict_topk",
            "candidates": {
                "a": "M1 plus bounded exact arithmetic, assessment-date context, clause-trigger-first review, answer-last decoding",
                "b": "A plus independent source observations generated without prior decisions or labels",
            },
            "decoding": {
                "temperature": 0,
                "seed": 0,
                "think": False,
                "initial_judgment_tokens": 3072,
                "max_judgment_tokens": 6144,
                "audit_tokens": 1536,
                "attempts_per_call": 2,
            },
            "budget": {
                "max_candidates": 2,
                "max_api_calls": 600,
                "max_model_seconds": 43200,
                "per_call_timeout_seconds": 600,
            },
            "branch_rule": "Run B if A is not100 valid with >83 correct and false-fit reference-unfit no greater than3. Whole-candidate selection only; no per-case mixing.",
            "reference_policy": "Prepare and workers cannot open source answers, scored reports or historical predictions; separate scorer after100 terminal cases per candidate",
            "failure_policy": "Up to one format/transport retry per call. Per-case failures and review warnings are recorded; continue all100. Reference-label differences never pause inference. Real resource/process/budget errors stop with state.",
            "scope": "Existing100 synthetic development/regression cohort; not a new blind evaluation",
            "comparison_note": "Candidate changes prompt, numeric support, schema order and initial output budget from M1. Compare full pipeline, not a single-component causal effect.",
        },
    )
    progress("prepared", stage="a", completed_cases=0, total_cases=100)


def protect():
    legacy.protect_references()

    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        p = Path(os.fsdecode(args[0])).resolve()
        if p.is_relative_to(ROOT / "outputs"):
            allowed = p.is_relative_to(OUT / "inputs") or p.is_relative_to(OUT / "records")
            allowed |= p.parent == OUT and (
                p.name
                in {
                    "manifest.json",
                    "tokenizer.json",
                    "budget.json",
                    "pause.request",
                    "progress.json",
                    "inference.owner.lock",
                }
                or p.name.endswith(".tmp")
            )
            if not allowed:
                raise PermissionError(
                    "Only prepared inputs and current inference records allowed; scores and historical predictions denied"
                )

    sys.addaudithook(audit)


def budget_before_call():
    limits = read(OUT / "manifest.json")["budget"]
    p = OUT / "budget.json"
    b = read(p) if p.exists() else {"api_calls": 0, "model_seconds": 0}
    if (
        b["api_calls"] >= limits["max_api_calls"]
        or b["model_seconds"] >= limits["max_model_seconds"]
    ):
        raise BudgetExhausted()
    b["api_calls"] += 1
    save(p, b)


def call(payload, path, audit=False):
    cap = 1536 if audit else 3072
    original = support.build_request(payload, MODEL, COUNTER, cap=cap, audit=audit)
    record = (
        read(path)
        if path.exists()
        else {
            "status": "pending",
            "attempts": [],
            "payload_sha256": legacy.digest(payload),
            "model_digest": MODEL_DIGEST,
            "request": original,
        }
    )
    assert record["request"] == original and record["payload_sha256"] == legacy.digest(payload)
    if record.get("result") is not None or record["status"] == "failed":
        return record
    feedback = None
    for attempt in record["attempts"]:
        cap = attempt.get("next_cap", cap)
        feedback = attempt.get("next_feedback", feedback)
    while len(record["attempts"]) < 2:
        legacy.require_single_model(MODEL)
        budget_before_call()
        request = support.build_request(
            payload, MODEL, COUNTER, cap=cap, feedback=feedback, audit=audit
        )
        a = {"status": "running", "started_at": legacy.now(), "request": request}
        record["attempts"].append(a)
        record["status"] = "running"
        save(path, record)
        started = perf_counter()
        try:
            raw = legacy.judge.call_review(legacy.ENDPOINT, request)
            a["raw_response"] = raw
            result = (
                support.parse_audit(raw, payload, request)
                if audit
                else legacy.judge.parse_review(raw, payload, request)
            )
            record.update(
                result=result,
                status="requires_review" if result.get("validation_warnings") else "completed",
            )
            a["status"] = "completed"
        except Exception as exc:
            a.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            if a.get("raw_response", {}).get("done_reason") == "length":
                cap = min(3072 if audit else 6144, cap * 2)
            elif a.get("raw_response"):
                feedback = (
                    "Output format/reference validation failed: "
                    + str(exc)[:600]
                    + ". Return one complete JSON with supplied reference indices. No target fitness answer is supplied."
                )
            a.update(next_cap=cap, next_feedback=feedback)
            record["status"] = "failed" if len(record["attempts"]) >= 2 else "retrying"
        finally:
            a["seconds"] = perf_counter() - started
            budget = read(OUT / "budget.json")
            budget["model_seconds"] += a["seconds"]
            save(OUT / "budget.json", budget)
            save(path, record)
        if record.get("result") is not None:
            break
    return record


def infer(stage):
    configure()
    lock = (OUT / "inference.owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = read(OUT / "manifest.json")
    assert (
        manifest["sources"] == hashes()
        and pin(OUT / "tokenizer.json") == manifest["tokenizer_sha256"]
    )
    protect()
    for p in (
        legacy.DATA / "reference/answer_key.json",
        m1.OUT / "results.json",
        m1.OUT / "records/CASE-A3D9F568/prerouted.json",
    ):
        try:
            p.read_bytes()
        except PermissionError:
            continue
        raise AssertionError("Answer/history isolation failed")
    assert legacy.api("/api/version") == manifest["runtime"]
    assert (
        next(x for x in legacy.api("/api/tags")["models"] if x["name"] == MODEL)["digest"]
        == MODEL_DIGEST
    )
    for index, item in enumerate(manifest["inputs"]):
        legacy.check_pause()
        cid = item["case_id"]
        folder = OUT / "records" / stage / cid
        final = folder / "final.json"
        if final.exists():
            continue
        source = OUT / "inputs" / cid / "input.json"
        assert pin(source) == item["input_sha256"]
        payload = read(source)
        progress(
            "running",
            stage=stage,
            phase="independent_review" if stage == "b" else "judgment",
            case_id=cid,
            completed_cases=index,
            total_cases=100,
        )
        audit_record = None
        if stage == "b":
            audit_record = call(payload, folder / "audit.json", audit=True)
            observations = (audit_record.get("result") or {}).get("observations", [])
            payload = {
                **payload,
                "independent_source_review": {
                    "observations": observations,
                    "policy": "Independent same-model source observations, not gold; verify the complete originals. Empty observations provide no new conclusion.",
                },
            }
            progress(
                "running",
                stage=stage,
                phase="judgment",
                case_id=cid,
                completed_cases=index,
                total_cases=100,
            )
        legacy.check_pause()
        if stage == "a":
            assert (
                legacy.digest(support.build_request(payload, MODEL, COUNTER))
                == item["a_request_sha256"]
            )
        record = call(payload, folder / "judgment.json")
        immutable(
            final,
            {
                "case_id": cid,
                "status": record["status"],
                "result": record.get("result"),
                "audit_failed": audit_record is not None and audit_record["status"] == "failed",
            },
        )
        progress(
            "running",
            stage=stage,
            phase="case_finished",
            case_id=cid,
            completed_cases=index + 1,
            total_cases=100,
        )
    save(
        OUT / f"{stage}_inference_complete.json",
        {"cases": 100, "labels_opened": False, "completed_at": legacy.now()},
    )


def unload_own():
    if any(m["name"] == MODEL for m in legacy.api("/api/ps")["models"]):
        legacy.api("/api/generate", {"model": MODEL, "keep_alive": 0})


def run():
    configure()
    lock = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    legacy.check_pause()
    assert read(OUT / "manifest.json")["sources"] == hashes()
    legacy.require_single_model(MODEL)
    for stage in ("a", "b"):
        legacy.check_pause()
        if not (OUT / f"{stage}_inference_complete.json").exists():
            code = subprocess.call(
                [sys.executable, "-m", "tools.run_aftd100_q36_accuracy", "infer", "--stage", stage],
                cwd=ROOT,
            )
            unload_own()
            if code or not (OUT / f"{stage}_inference_complete.json").exists():
                progress(
                    "paused"
                    if (OUT / "pause.request").exists()
                    else "budget_exhausted"
                    if code == 76
                    else "failed",
                    stage=stage,
                    returncode=code,
                )
                return
        legacy.check_pause()
        progress("scoring", stage=stage, completed_cases=100, total_cases=100)
        code = subprocess.call(
            [sys.executable, "-m", "tools.score_aftd100_q36_accuracy", stage], cwd=ROOT
        )
        if code:
            progress("scoring_failed", stage=stage, returncode=code)
            return
        result = read(OUT / f"results_{stage}.json")
        if result["goal_met"]:
            save(
                OUT / "campaign_complete.json",
                {"selected": stage, "goal_met": True, "completed_at": legacy.now()},
            )
            progress(
                "completed",
                stage=stage,
                selected=stage,
                correct=result["summary"][stage]["correct"],
                total_cases=100,
            )
            return
    # Preserve the best whole-method observation, including negative outcomes.
    values = [(s, read(OUT / f"results_{s}.json")) for s in ("a", "b")]
    best = max(
        values,
        key=lambda x: (
            x[1]["summary"][x[0]]["correct"],
            -x[1]["summary"][x[0]]["false_fit_reference_unfit"],
        ),
    )[0]
    save(
        OUT / "campaign_complete.json",
        {"selected": best, "goal_met": False, "completed_at": legacy.now()},
    )
    progress("completed_no_improvement", stage="b", selected=best, total_cases=100)


def stop(sig, frame):
    legacy.STOP = True
    (OUT / "pause.request").write_text(
        "User/supervisor pause; queue stays paused until explicit resume\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run", "infer"])
    parser.add_argument("--stage", choices=["a", "b"], default="a")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    configure()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        {"prepare": prepare, "run": run, "infer": lambda: infer(args.stage)}[args.command]()
    except legacy.PauseRequested:
        progress("paused", stage=args.stage)
        sys.exit(75)
    except BudgetExhausted:
        progress("budget_exhausted", stage=args.stage)
        sys.exit(76)
