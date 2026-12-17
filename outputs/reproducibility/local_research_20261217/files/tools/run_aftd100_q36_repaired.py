"""Frozen100 candidate C. Raw historical predictions only; offline scoring later."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from urllib.error import URLError

from occupational_fitness_rag.evaluation import comparative_correction_repaired as method
from occupational_fitness_rag.evaluation.shared_guard import installed_qwen_counter
from tools import run_aftd100_q36_accuracy as previous

legacy, m1 = previous.legacy, previous.m1
ROOT, MODEL, MODEL_DIGEST = previous.ROOT, previous.MODEL, previous.MODEL_DIGEST
OUT = ROOT / "outputs/experiments/aftd100_q36_correction_d2"
read, save, pin = legacy.read, legacy.save, legacy.pin
COUNTER = None
LIMITS = {"max_api_calls": 605, "max_model_seconds": 72133.06640815602, "per_call_timeout_seconds": 600,
          "max_attempts_per_call": 2, "audit_initial_tokens": 3072,
          "patch_initial_tokens": 4096, "max_output_tokens": 6144}


class BudgetExhausted(BaseException):
    pass


def configure():
    global COUNTER
    legacy.OUT = OUT
    if COUNTER is None and (OUT / "tokenizer.json").exists():
        COUNTER = installed_qwen_counter(read(OUT / "tokenizer.json"))


def hashes():
    paths = [Path(__file__), Path(method.__file__), Path(method.prior.__file__), Path(method.prior.base.__file__), Path(previous.support.__file__),
             ROOT / "tools/score_aftd100_q36_repaired.py"]
    return {**legacy.source_hashes(), **{str(p.relative_to(ROOT)): pin(p) for p in paths}}


def immutable(path, value):
    if path.exists():
        if read(path) != value:
            raise ValueError(f"Frozen file changed: {path}")
    else:
        save(path, value)


def progress(status, **extra):
    old = read(OUT / "progress.json") if (OUT / "progress.json").exists() else {}
    save(OUT / "progress.json", {**old, "status": status, "model": MODEL,
                                "pid": os.getpid(), "updated_at": legacy.now(), **extra})


def protect(extra_paths=()):
    """Resolve aliases; whitelist C records/inputs and explicit unscored prep files."""
    legacy.protect_references()
    allowed = {Path(p).resolve() for p in extra_paths}
    metadata = {"manifest.json", "tokenizer.json", "progress.json", "budget.json", "pause.request",
                "owner.lock", "inference_complete.json", "prior_consumption.json"}
    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        p = Path(os.fsdecode(args[0])).resolve()
        if not p.is_relative_to(ROOT / "outputs"):
            return
        ok = (p in allowed or p.is_relative_to(OUT / "inputs") or
              p.is_relative_to(OUT / "records") or
              (p.parent == OUT and (p.name in metadata or p.name.removesuffix(".tmp") in metadata)))
        if not ok:
            raise PermissionError("D inference/preparation denies scores, reports and non-whitelisted history")
    sys.addaudithook(audit)
    return allowed


def prepare():
    if (OUT / "manifest.json").exists():
        manifest = read(OUT / "manifest.json")
        assert manifest["sources"] == hashes(), "D source changed after preparation"
        print("D already prepared; existing state preserved", flush=True)
        return
    extra = [previous.OUT / name for name in ("manifest.json", "tokenizer.json", "a_inference_complete.json")]
    extra.append(m1.OUT / "manifest.json")
    old_d=ROOT/"outputs/experiments/aftd100_q36_correction_d"
    extra.extend([old_d/"manifest.json",old_d/"budget.json"])
    allowed = protect(extra)
    parent = read(previous.OUT / "manifest.json")
    assert parent["sources"] == previous.hashes(), "A implementation must stay frozen"
    assert read(previous.OUT / "a_inference_complete.json")["cases"] == 100
    assert parent["model_digest"] == MODEL_DIGEST and parent["top_k"] == 10
    assert legacy.api("/api/version") == parent["runtime"]
    tag = next(x for x in legacy.api("/api/tags")["models"] if x["name"] == MODEL)
    assert tag["digest"] == MODEL_DIGEST
    immutable(OUT / "tokenizer.json", read(previous.OUT / "tokenizer.json"))
    configure()
    jobs = []
    for item in parent["inputs"]:
        cid = item["case_id"]
        old_input = previous.OUT / "inputs" / cid / "input.json"
        old_final = previous.OUT / "records/a" / cid / "final.json"
        old_m1 = m1.OUT / "records" / cid / "prerouted.json"
        allowed.update(p.resolve() for p in (old_input, old_final, old_m1))
        assert pin(old_input) == item["input_sha256"]
        payload = read(old_input)
        assert payload["nurse_note"] == (ROOT / item["input"]).read_text(encoding="utf-8")
        assert pin(ROOT / item["input"]) == item["sha256"]
        incumbent, alternate = [method.safe_prediction(read(p)) for p in (old_final, old_m1)]
        for source in payload["guideline_evidence"]:
            from hashlib import sha256
            assert sha256(source["source_text"].encode()).hexdigest() == source["text_sha256"]
        prepared = {"payload": payload, "incumbent": incumbent, "alternate": alternate}
        cached={}
        for stage in ("audit","patch"):
            source=old_d/"records"/cid/(stage+".json")
            if source.exists():
                allowed.add(source.resolve())
                record=read(source)
                assert record["model_digest"]==MODEL_DIGEST
                old_prepared={"payload":payload,"incumbent":incumbent,"alternate":alternate}
                assert record["payload_sha256"]==legacy.digest(old_prepared)
                cached[stage]={"origin":str(source.relative_to(ROOT)),"sha256":pin(source),
                    "attempts":[{k:a[k] for k in ("request","raw_response","seconds","status") if k in a}
                                for a in record["attempts"]]}
        prepared["cached_unscored"]=cached
        folder = OUT / "inputs" / cid
        immutable(folder / "input.json", prepared)
        audit_request = method.build_request(payload, MODEL, COUNTER, cap=LIMITS["audit_initial_tokens"])
        # Ensure baseline/alternate plus a maximum-sized independent observation
        # record can be carried without truncating any original source.
        dummy = {"modules": [{"module": module, "applicable": True,
                 "finding": "information_missing", "prerequisites_complete": False,
                 "reason": "x" * 420, "premises": [
                     {"patient_sentence": 1, "other_patient_sentence": 0, "guideline_clause": 1,
                      "state": "unknown", "role": "requirement", "decisive": True,
                      "statement": "x" * 260} for _ in range(6)]}
                 for module in payload["assessment_scope"]], "mechanical_flags": []}
        method.build_request(payload, MODEL, COUNTER, audit=dummy, incumbent=incumbent,
                             alternative=alternate, cap=LIMITS["max_output_tokens"])
        jobs.append({**{k: item[k] for k in ("case_id", "input", "sha256", "modules")},
                     "input_sha256": pin(folder / "input.json"),
                     "a_input_sha256": pin(old_input), "a_final_sha256": pin(old_final),
                     "m1_record_sha256": pin(old_m1), "audit_request_sha256": legacy.digest(audit_request)})
    assert len(jobs) == 100 and len({j["case_id"] for j in jobs}) == 100
    immutable(OUT / "manifest.json", {
        "protocol": method.VERSION, "inputs": jobs, "cases": 100, "model": MODEL,
        "model_digest": MODEL_DIGEST, "runtime": parent["runtime"], "sources": hashes(),
        "tokenizer_sha256": pin(OUT / "tokenizer.json"), "a_manifest_sha256": pin(previous.OUT / "manifest.json"),
        "baseline_origin": str(previous.OUT.relative_to(ROOT)), "method": parent["method"],
        "top_k": 10, "evidence_mode": "strict_topk", "context": 36864,
        "decoding": {"temperature": 0, "seed": 0, "think": False}, "budget": LIMITS,
        "candidate": "D2 fixed P/Q keys and one-based local indices. Uniform source-only replay of all cached D raw attempts; only unresolved/remaining stages call model. Source semantic gates unchanged; bounded repair then fallback A",
        "reference_policy": "Whitelist unscored raw historical predictions in prepare; workers cannot read any historical files or scores; independent scorer only after100 terminal cases",
        "scope": "Existing100 synthetic development/regression cohort; not a fresh blind evaluation",
        "failure_policy": "Per-call format failure retains A and continues; pause/resource/process/budget errors stop with partial records",
        "acceptance": "Correct>84, regressions_vs_A=0, corrected_vs_A>0, false-fit<=2; report regressions_vs_M1 separately",
    })
    immutable(OUT/"budget.json", read(old_d/"budget.json"))
    immutable(OUT/"prior_consumption.json", {"source":str(old_d.relative_to(ROOT)),"budget":read(old_d/"budget.json"),
        "max_additional_model_seconds":28800,"reason":"User requests fix validation and finish100; prior usage not reset"})
    progress("prepared", phase="prepared", completed_cases=0, total_cases=100)
    print("Prepared D2:100 inputs; original cases and Top10 unchanged; no labels read", flush=True)


def update_budget(seconds=0, reserve=False):
    path = OUT / "budget.json"
    b = read(path) if path.exists() else {"api_calls": 0, "model_seconds": 0}
    if reserve:
        if b["api_calls"] >= LIMITS["max_api_calls"] or b["model_seconds"] >= LIMITS["max_model_seconds"]:
            raise BudgetExhausted()
        b["api_calls"] += 1
    b["model_seconds"] += seconds
    save(path, b)


def compact_audit(audit):
    return {"modules": [{**{k: m[k] for k in method.ModuleAudit.model_fields if k != "premises"},
                         "premises": [{k: p[k] for k in method.Premise.model_fields} for p in m["premises"]]}
                        for m in audit["modules"]], "mechanical_flags": audit["mechanical_flags"]}


def call(prepared, path, audit=None):
    payload = prepared["payload"]
    kwargs = ({"audit": compact_audit(audit), "incumbent": prepared["incumbent"],
               "alternative": prepared["alternate"]} if audit is not None else {})
    initial_cap = LIMITS["patch_initial_tokens"] if audit is not None else LIMITS["audit_initial_tokens"]
    original = method.build_request(payload, MODEL, COUNTER, cap=initial_cap, **kwargs)
    record = read(path) if path.exists() else {"status": "pending", "attempts": [],
              "request": original, "payload_sha256": legacy.digest(prepared), "model_digest": MODEL_DIGEST}
    assert record["request"] == original and record["payload_sha256"] == legacy.digest(prepared)
    if record.get("result") is not None or record["status"] == "failed":
        return record
    stage="patch" if audit is not None else "audit"
    if not path.exists():
        cached=prepared.get("cached_unscored",{}).get(stage,{})
        replay_errors=[]
        for number,old in enumerate(cached.get("attempts",[]),1):
            if "raw_response" not in old:continue
            try:
                result=(method.replay_legacy(old["raw_response"],payload,old["request"])
                        if audit is not None else method.parse_audit(old["raw_response"],payload,old["request"]))
                record.update(status="completed",result=result,reused_from=cached.get("origin"),
                    reused_source_sha256=cached.get("sha256"),reused_attempt_number=number,
                    historical_seconds=sum(a.get("seconds",0) for a in cached["attempts"]),replay_errors=replay_errors)
                save(path,record)
                return record
            except (ValueError,KeyError,TypeError) as exc:
                replay_errors.append(str(exc))
        record["replay_errors"]=replay_errors
        if cached:record["historical_seconds"]=sum(a.get("seconds",0) for a in cached["attempts"])

    cap, feedback = initial_cap, None
    for attempt in record["attempts"]:
        if attempt["status"] == "running":
            raise RuntimeError("Unreconciled interrupted request; inspect process before resuming")
        cap, feedback = attempt.get("next_cap", cap), attempt.get("next_feedback", feedback)
    while len(record["attempts"]) < LIMITS["max_attempts_per_call"]:
        legacy.check_pause()
        legacy.require_single_model(MODEL)
        req = method.build_request(payload, MODEL, COUNTER, cap=cap, feedback=feedback, **kwargs)
        update_budget(reserve=True)
        attempt = {"status": "running", "started_at": legacy.now(), "request": req}
        record["attempts"].append(attempt)
        record["status"] = "running"
        save(path, record)
        started = perf_counter()
        try:
            raw = legacy.judge.call_review(legacy.ENDPOINT, req)
            attempt["raw_response"] = raw
            result = (method.parse_audit(raw, payload, req) if audit is None
                      else method.parse_patch(raw, payload, req))
            record.update(status="completed", result=result)
            attempt["status"] = "completed"
        except (URLError, TimeoutError, ConnectionError) as exc:
            attempt.update(status="resource_error", error=f"{type(exc).__name__}: {exc}")
            record["status"] = "resource_error"
            raise
        except Exception as exc:
            attempt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            cap = LIMITS["max_output_tokens"] if attempt.get("raw_response", {}).get("done_reason") == "length" else cap
            feedback = ("Repair the specific source/semantic inconsistency; no target fitness label is supplied. " + str(exc)[:1400])
            if audit is not None and attempt.get("raw_response"):
                feedback += "\nPrevious proposal to check (fallible): " + attempt["raw_response"]["message"]["content"][:14000]
            attempt.update(next_cap=cap, next_feedback=feedback)
            record["status"] = "failed" if len(record["attempts"]) == 2 else "retrying"
        finally:
            attempt["seconds"] = perf_counter() - started
            update_budget(seconds=attempt["seconds"])
            save(path, record)
        if record.get("result") is not None:
            return record
    return record


def final_record(prepared, audit_record, patch_record=None):
    incumbent = prepared["incumbent"]
    audit = (audit_record or {}).get("result")
    patch = (patch_record or {}).get("result")
    if audit and patch:
        gate = method.select(prepared["payload"], incumbent, audit, patch)
    else:
        gate = {"accepted": False, "fitness": incumbent["fitness"], "review": incumbent,
                "audit_category": method.audit_category(audit) if audit else None,
                "reasons": ["Audit failed; incumbent retained" if not audit else
                            "No validated replacement needed or available; incumbent retained"]}
    return {"status": "corrected" if gate["accepted"] else "retained",
            "result": gate.pop("review"), "gate": gate,
            "audit_failed": audit_record["status"] == "failed",
            "patch_failed": patch_record is not None and patch_record["status"] == "failed",
            "audit_category": method.audit_category(audit) if audit else None,
            "ungated_result": patch["review"] if patch else incumbent,
            "labels_opened": False, "completed_at": legacy.now()}


def infer(lock_fd=None):
    configure()
    global_lock = os.fdopen(lock_fd, "a") if lock_fd is not None else (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(global_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    owner = (OUT / "owner.lock").open("a")
    fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = read(OUT / "manifest.json")
    assert manifest["sources"] == hashes() and manifest["tokenizer_sha256"] == pin(OUT / "tokenizer.json")
    protect()
    assert legacy.api("/api/version") == manifest["runtime"]
    assert next(x for x in legacy.api("/api/tags")["models"] if x["name"] == MODEL)["digest"] == MODEL_DIGEST
    for index, item in enumerate(manifest["inputs"]):
        legacy.check_pause()
        cid = item["case_id"]
        folder = OUT / "records" / cid
        if (folder / "final.json").exists():
            continue
        source = OUT / "inputs" / cid / "input.json"
        assert pin(source) == item["input_sha256"]
        prepared = read(source)
        progress("running", phase="independent_premise_audit", case_id=cid,
                 completed_cases=index, total_cases=100)
        audit = call(prepared, folder / "audit.json")
        patch = None
        # This trigger uses no historical correctness: all100 are audited, even
        # when A and M1 agree. Failed or incomplete audits never force a change.
        category = method.audit_category(audit["result"]) if audit.get("result") else None
        if audit.get("result") is not None:
            legacy.check_pause()
            progress("running", phase="comparative_review", case_id=cid, completed_cases=index)
            patch = call(prepared, folder / "patch.json", audit=audit["result"])
        immutable(folder / "final.json", {"case_id": cid, **final_record(prepared, audit, patch)})
        progress("running", phase="case_finished", case_id=cid, completed_cases=index + 1)
        print(f"D2 {index+1}/100 {cid}: {read(folder/'final.json')['status']}", flush=True)
    save(OUT / "inference_complete.json", {"cases": 100, "labels_opened": False,
                                           "completed_at": legacy.now()})


def run():
    configure()
    lease = (OUT.parent / "local_model_experiment.lock").open("a")
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    legacy.check_pause()
    assert read(OUT / "manifest.json")["sources"] == hashes()
    legacy.require_single_model(MODEL)
    if not (OUT / "inference_complete.json").exists():
        code = subprocess.call([sys.executable, "-u", "-m", "tools.run_aftd100_q36_repaired", "infer",
                                "--lock-fd", str(lease.fileno())], cwd=ROOT, pass_fds=(lease.fileno(),))
        if any(m["name"] == MODEL for m in legacy.api("/api/ps")["models"]):
            legacy.api("/api/generate", {"model": MODEL, "keep_alive": 0})
        if code or not (OUT / "inference_complete.json").exists():
            progress("paused" if (OUT / "pause.request").exists() else
                     "budget_exhausted" if code == 76 else "stopped", returncode=code)
            return
    legacy.check_pause()
    progress("scoring", completed_cases=100, phase="independent_scoring")
    subprocess.run([sys.executable, "-m", "tools.score_aftd100_q36_repaired"], cwd=ROOT, check=True)
    result = read(OUT / "results.json")
    progress("completed", phase="finished", correct=result["summary"]["d"]["correct"],
             goal_met=result["goal_met"], completed_cases=100)


def stop(sig, frame):
    legacy.STOP = True
    (OUT / "pause.request").write_text("User pause: preserve all records; wait for explicit resume.\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run", "infer"])
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        {"prepare": prepare, "run": run, "infer": lambda: infer(args.lock_fd)}[args.command]()
    except legacy.PauseRequested:
        progress("paused")
        sys.exit(75)
    except BudgetExhausted:
        progress("budget_exhausted")
        sys.exit(76)
    except Exception as exc:
        progress("stopped", error=f"{type(exc).__name__}: {exc}")
        raise
