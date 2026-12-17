"""Compare a 4B-filtered JSON packet against archived full-note compact D2."""
from __future__ import annotations

import argparse
from datetime import datetime
import fcntl
import json
import re
import shutil
import signal
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

from tools import benchmark_q36_d2_latency as pilot

worker, d2 = pilot.worker, pilot.d2
legacy = worker.legacy
OUT = pilot.EXPERIMENTS / "aftd100_q36_d2_json_extract_pilot_20261216"
CONTROL = pilot.EXPERIMENTS / "aftd100_q36_d2_compact_20261215"
SMALL_MODEL = "qwen3.5:4b-q4_K_M"
SMALL_DIGEST_PREFIX = "d8b0f5e9760c"
EXCERPT_INSTRUCTION = (
    "\nRead the ordered patient_sentences excerpt and cite its original IDs. "
    "Only redundant form text may have been removed. Case ID, assessment date and "
    "licence category remain in structured fields. An omitted sentence cannot prove "
    "absence. guideline_clauses contains all original passages, grouped by source_slot."
)
SELECTOR_INSTRUCTION = (
    "Identify removable form boilerplate. Return omit_sentence_ids as a JSON array "
    "of sentence IDs. Consider only candidates. A generic form title, generic "
    "section caption, list number, or metadata repeated in the case JSON should "
    "be omitted. Leave distinct information in place. Make no clinical inference."
)


def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def check_space():
    if shutil.disk_usage(OUT).free < 23 * 2**30:
        raise RuntimeError("Free space has fallen below 23 GiB")
    if sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) >= 32 * 2**20:
        raise RuntimeError("Pilot records have reached the 32 MiB storage budget")


def eligible_to_omit(wire):
    """Allow deletion only of known template text or equivalent metadata."""
    boilerplate = {
        "CLINICAL ASSESSMENT RECORD",
        "Symptoms and functional observations:",
        "Measurements and clinical records:",
        f"Record ID: {wire['case_id']}",
    }
    if wire["licence_context"] == "commercial":
        boilerplate.add("Assessment standard: Commercial vehicle driver")
    ids = set()
    for row in wire["patient_sentences"]:
        line = row["text"].strip()
        redundant = line in boilerplate or bool(re.fullmatch(r"[1-5]\.", line))
        if line.startswith("Assessment date: "):
            try:
                iso = datetime.strptime(line.removeprefix("Assessment date: "), "%d %B %Y").date().isoformat()
                redundant = iso == wire["assessment_as_of"]
            except ValueError:
                pass
        if redundant:
            ids.add(row["sentence"])
    return ids


def omitted_ids(raw, eligible):
    value = json.loads(raw["message"]["content"])
    if set(value) != {"omit_sentence_ids"}:
        raise ValueError("Selector output fields differ from schema")
    omit = value["omit_sentence_ids"]
    if not isinstance(omit, list) or any(type(i) is not int or i not in eligible for i in omit):
        raise ValueError("Selector returned an invalid sentence ID")
    if len(set(omit)) != len(omit):
        raise ValueError("Selector returned duplicate IDs")
    return set(omit)


def choose_sentences(folder, wire):
    path = folder / "selection.json"
    if path.exists():
        return worker.read(path)
    legacy.require_single_model(SMALL_MODEL)
    check_space()
    eligible = eligible_to_omit(wire)
    all_ids = {row["sentence"] for row in wire["patient_sentences"]}
    if not eligible:
        selection = {"keep": sorted(all_ids), "omit": [], "eligible_to_omit": [],
                     "selector_seconds": 0, "selector_error": None}
        worker.immutable(path, selection)
        return selection
    case = {k: wire[k] for k in ("case_id", "assessment_scope", "assessment_as_of", "licence_context")}
    select_wire = {**case, "candidates": [
        {"sentence": row["sentence"], "text": row["text"]}
        for row in wire["patient_sentences"] if row["sentence"] in eligible
    ]}
    request = {
        "model": SMALL_MODEL, "stream": False, "think": False, "keep_alive": "5m",
        "messages": [{"role": "system", "content": SELECTOR_INSTRUCTION},
                     {"role": "user", "content": pack(select_wire)}],
        "format": {"type": "object", "properties": {"omit_sentence_ids": {
            "type": "array", "items": {"type": "integer", "enum": sorted(eligible)},
            "maxItems": len(eligible),
        }}, "required": ["omit_sentence_ids"], "additionalProperties": False},
        "options": {"temperature": 0, "seed": 0, "num_ctx": 4096, "num_predict": 192},
    }
    worker.immutable(folder / "selector_request.json", request)
    worker.update_budget(reserve=True)
    start = perf_counter()
    raw = legacy.judge.call_review(legacy.ENDPOINT, request)
    seconds = perf_counter() - start
    worker.update_budget(seconds=seconds)
    error = None
    try:
        legacy.judge.validate_completion(raw, request)
        omit = omitted_ids(raw, eligible)
    except (ValueError, TypeError, KeyError) as exc:
        error = str(exc)
        omit = set()
    selection = {"keep": sorted(all_ids - omit), "omit": sorted(omit),
                 "eligible_to_omit": sorted(eligible), "selector_seconds": seconds,
                 "selector_error": error, "raw_response": raw}
    worker.immutable(path, selection)
    return selection


def build_excerpt(payload, model, count, *, folder, omit, **kwargs):
    check_space()
    request = pilot.build_variant(payload, model, count, variant="single_copy", **kwargs)
    message = request["messages"][1]
    wire = json.loads(message["content"])
    selected = [row for row in wire["patient_sentences"] if row["sentence"] not in omit]
    if omit:
        wire["patient_sentences"] = selected
        system = request["messages"][0]
        system["content"] = system["content"].removesuffix(pilot.COMPACT_INSTRUCTION) + EXCERPT_INSTRUCTION
    kind = "pq_input" if kwargs.get("audit") is not None else "audit_input"
    packet = folder / f"{kind}.json"
    worker.immutable(packet, wire)
    message["content"] = pack(worker.read(packet))
    return request


def guarded_parse(parser, section):
    def parse(raw, payload, request):
        result = parser(raw, payload, request)
        available = {0, *(row["sentence"] for row in json.loads(
            request["messages"][1]["content"]
        )["patient_sentences"])}
        value = json.loads(raw["message"]["content"])
        if any(claim[key] not in available for module in value["modules"] for claim in module[section]
               for key in ("patient_sentence", "other_patient_sentence")):
            raise ValueError("Use only patient sentence IDs present in the supplied JSON")
        return result
    return parse


def unload(model):
    if any(m["name"] == model for m in legacy.api("/api/ps")["models"]):
        legacy.api("/api/generate", {"model": model, "keep_alive": 0})


def infer():
    source_manifest = pilot.BASELINE / "manifest.json"
    tokenizer = pilot.BASELINE / "tokenizer.json"
    source = worker.read(source_manifest)
    chosen = pilot.choose_inputs(source)
    paths = [pilot.BASELINE / "inputs" / row["case_id"] / "input.json" for row in chosen]
    worker.protect([source_manifest, tokenizer, *paths])
    for forbidden in (CONTROL / "results.json", legacy.DATA / "reference/answer_key.json"):
        try:
            forbidden.read_bytes()
        except PermissionError:
            continue
        raise RuntimeError("A protected reference path was readable")
    check_space()
    tags = {row["name"]: row["digest"] for row in legacy.api("/api/tags")["models"]}
    if (not tags.get(SMALL_MODEL, "").startswith(SMALL_DIGEST_PREFIX)
            or tags.get(worker.MODEL) != worker.MODEL_DIGEST
            or legacy.api("/api/version") != source["runtime"]
            or worker.pin(tokenizer) != source["tokenizer_sha256"]):
        raise RuntimeError("Model, runtime or tokenizer fingerprint mismatch")
    cases = [row["case_id"] for row in chosen]
    worker.immutable(OUT / "manifest.json", {
        "cases": cases, "source_manifest_sha256": worker.pin(source_manifest),
        "selector_model": SMALL_MODEL, "selector_digest": tags[SMALL_MODEL],
        "model": worker.MODEL, "model_digest": worker.MODEL_DIGEST,
        "runtime": source["runtime"], "budget": worker.LIMITS,
        "script_sha256": worker.pin(__file__),
    })
    worker.COUNTER = pilot.installed_qwen_counter(worker.read(tokenizer))
    prepared = {}
    for item, path in zip(chosen, paths, strict=True):
        if worker.pin(path) != item["input_sha256"]:
            raise RuntimeError("Frozen case input changed")
        record = worker.read(path)
        prepared[item["case_id"]] = {k: record[k] for k in ("payload", "incumbent", "alternate")}
    try:
        for cid in cases:
            legacy.check_pause()
            worker.progress("running", phase="small_model_selection", case_id=cid, total_cases=len(cases))
            folder = OUT / "inputs" / cid
            original = pilot.build_variant(prepared[cid]["payload"], worker.MODEL, worker.COUNTER,
                                           variant="single_copy")
            wire = json.loads(original["messages"][1]["content"])
            choose_sentences(folder, wire)
    finally:
        unload(SMALL_MODEL)
    try:
        for index, cid in enumerate(cases):
            legacy.require_single_model(worker.MODEL)
            record_folder = OUT / "records" / cid
            if (record_folder / "final.json").exists():
                continue
            input_folder = OUT / "inputs" / cid
            omit = set(worker.read(input_folder / "selection.json")["omit"])

            def build(payload, model, count, **kwargs):
                return build_excerpt(payload, model, count, folder=input_folder, omit=omit, **kwargs)

            worker.method = SimpleNamespace(
                build_request=build, parse_audit=guarded_parse(d2.parse_audit, "premises"),
                parse_patch=guarded_parse(d2.parse_patch, "claims"),
                **{key: getattr(d2, key) for key in ("select", "audit_category", "ModuleAudit", "Premise")},
            )
            worker.progress("running", phase="audit", case_id=cid, completed_cases=index)
            audit = worker.call(prepared[cid], record_folder / "audit.json")
            patch = None
            if audit.get("result"):
                worker.progress("running", phase="pq_comparison")
                patch = worker.call(prepared[cid], record_folder / "patch.json", audit=audit["result"])
            final = worker.final_record(prepared[cid], audit, patch)
            worker.immutable(record_folder / "final.json", {"case_id": cid, **final})
            worker.progress("running", phase="case_complete", completed_cases=index + 1)
    finally:
        unload(worker.MODEL)
    worker.immutable(OUT / "inference_complete.json", {"cases": cases, "labels_opened": False})


def arm(folder, counter):
    final = worker.read(folder / "final.json")
    stages = {}
    for stage in ("audit", "patch"):
        path = folder / f"{stage}.json"
        if not path.exists():
            continue
        record = worker.read(path)
        attempts = record["attempts"]
        stages[stage] = {
            "model_seconds": sum(a["seconds"] for a in attempts),
            "prompt_tokens_estimate": sum(counter(m["content"]) for m in record["request"]["messages"]),
            "calls": len(attempts),
            "status": record["status"],
        }
    return {"fitness": final["result"]["fitness"], "stages": stages,
            "seconds": sum(stage["model_seconds"] for stage in stages.values())}


def score():
    cases = worker.read(OUT / "manifest.json")["cases"]
    if worker.read(OUT / "inference_complete.json")["cases"] != cases:
        raise RuntimeError("Incomplete inference")
    source = worker.read(pilot.BASELINE / "manifest.json")
    by_id = {row["case_id"]: row for row in source["inputs"]}
    counter = pilot.installed_qwen_counter(worker.read(pilot.BASELINE / "tokenizer.json"))
    rows = []
    for cid in cases:
        folder = OUT / "inputs" / cid
        selector = worker.read(folder / "selection.json")
        control = arm(CONTROL / "records" / cid, counter)
        candidate = arm(OUT / "records" / cid, counter)
        full = json.loads(worker.read(CONTROL / "records" / cid / "audit.json")["request"]["messages"][1]["content"])
        excerpt = worker.read(folder / "audit_input.json")
        expected = {**full, "patient_sentences":
                    [row for row in full["patient_sentences"] if row["sentence"] in selector["keep"]]}
        if expected != excerpt:
            raise RuntimeError("Excerpt changed fields outside the selected sentences")
        rows.append({
            "case_id": cid, "modules": by_id[cid]["modules"],
            "original_sentences": len(full["patient_sentences"]), "omitted": selector["omit"],
            "selector_seconds": selector["selector_seconds"], "selector_error": selector["selector_error"],
            "control": control, "candidate": candidate,
            "candidate_seconds_including_selector": selector["selector_seconds"] + candidate["seconds"],
        })
    # All endpoints have finished. Only this offline process reads reference labels.
    labels = {row["case_id"]: row for row in worker.read(legacy.DATA / "reference/answer_key.json")["cases"]}
    mapping = {"fit": "yes", "unfit": "no", "insufficient_information": "undetermined"}
    for row in rows:
        cid = row["case_id"]
        if labels[cid]["input_sha256"] != by_id[cid]["sha256"]:
            raise RuntimeError("Reference and frozen case hashes differ")
        row["reference"] = mapping[labels[cid]["reference_label"]]
    worker.save(OUT / "results.json", {
        "rows": rows, "cases": len(rows),
        "same_category": sum(r["control"]["fitness"] == r["candidate"]["fitness"] for r in rows),
        "correct": {arm_name: sum(r[arm_name]["fitness"] == r["reference"] for r in rows)
                    for arm_name in ("control", "candidate")},
        "control_seconds": sum(r["control"]["seconds"] for r in rows),
        "candidate_seconds_including_selector": sum(r["candidate_seconds_including_selector"] for r in rows),
        "timing_note": "Archived full-note compact D2 control. Candidate includes selector API time, "
                       "all measured D2 API attempts and any recorded model loading. "
                       "Process launch, unload and frozen upstream stages are outside both totals.",
    })
    worker.progress("completed", phase="independently_scored", completed_cases=len(rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "infer", "score"))
    parser.add_argument("--lock-fd", type=int)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    worker.OUT = legacy.OUT = OUT
    worker.LIMITS = {**worker.LIMITS, "max_api_calls": 16, "max_model_seconds": 5400}
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    try:
        if args.command == "run":
            with (pilot.EXPERIMENTS / "local_model_experiment.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                legacy.check_pause()
                if not (OUT / "inference_complete.json").exists():
                    subprocess.run([sys.executable, "-u", "-m", __spec__.name, "infer",
                                    "--lock-fd", str(lock.fileno())],
                                   pass_fds=(lock.fileno(),), check=True)
                legacy.check_pause()
                subprocess.run([sys.executable, "-m", __spec__.name, "score"], check=True)
        elif args.command == "infer":
            if args.lock_fd is None:
                parser.error("infer must run under the supervisor's model lock")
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
        return exc.returncode
    except Exception as exc:
        worker.progress("stopped", error=f"{type(exc).__name__}: {exc}")
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
