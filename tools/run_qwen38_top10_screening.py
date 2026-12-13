"""Paired Qwen3.8 Top10 experiment over the existing frozen 280 evaluation scopes."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from time import perf_counter

from occupational_fitness_rag.provenance import digest, sha256_bytes
from tools import resume_top10_screening as recovery
from tools import retry_top10_selection_indices as indices
from tools import run_top10_screening as core

MODEL = "qwen3.8:27b-q4_K_M"
SOURCE = core.REPORTS["refinement"] / "top10_screening"
OUT = core.REPORTS["refinement"] / "top10_qwen38_27b_q4_20261130"
PROTOCOL = "qwen38_top10_screened_vs_direct_legacy_v1"
ENDPOINT = "http://127.0.0.1:11434"
GOLD = core.base.ROOT / "data/cases/gold/complex_long_200.json"
ARM_NAMES = {"screened": "Top10 → 筛选 → 研判", "full_top10": "Top10 → 直接研判"}
STOP = False


def pin(path):
    return sha256_bytes(Path(path).read_bytes())


def configure():
    # These are process-local bindings; historical source files stay byte-identical.
    core.MODEL = MODEL
    core.OUT = OUT


def source_fingerprints():
    modules = [
        Path(__file__),
        Path(core.__file__),
        Path(recovery.__file__),
        Path(indices.__file__),
        Path(core.judge.__file__),
    ]
    return {str(p.relative_to(core.base.ROOT)): pin(p) for p in modules}


def prepare():
    old = core.read(SOURCE / "manifest.json")
    ds = core.dataset(core.REPORTS["refinement"])
    assert ds["report_sha256"] == old["report_sha256"]
    assert digest(Path(core.judge.__file__).read_text()) == old["judge_source_sha256"]
    assert len(old["jobs"]) == len({j["query_id"] for j in old["jobs"]}) == 280
    tags = core.local_get(ENDPOINT, "/api/tags")
    model = next(m for m in tags["models"] if m["name"] == MODEL)
    show = core.judge.local_post(ENDPOINT, "/api/show", {"model": MODEL})
    limits = [v for k, v in show["model_info"].items() if k.endswith(".context_length")]
    assert limits and min(limits) >= old["context"]
    assert show["details"]["quantization_level"] == "Q4_K_M"
    jobs = []
    for j in old["jobs"]:
        source = SOURCE / "records" / j["query_id"] / "input.json"
        payload = core.read(source)
        assert payload["requested_top_k"] == 10 and payload["evidence_mode"] == "strict_topk"
        assert payload["case_id"] == j["case_id"]
        if j["query_id"].startswith("CASE:"):
            q, ranking = core.judge.case_observation(
                j["case_id"], ds["queries"], ds["rankings"], old["method"]
            )
        else:
            q = ds["queries"][j["query_id"]]
            ranking = ds["rankings"][(j["query_id"], old["method"])]
        assert core.judge.build_payload(q, ranking, ds["units"], 10, "strict_topk") == payload
        request = core.judge.build_request(payload, MODEL, old["context"])
        selector = core.selector_request(payload, old["context"])
        assert request["model"] == selector["model"] == MODEL
        assert all(r["think"] is False for r in (request, selector))
        target = OUT / "records" / j["query_id"] / "input.json"
        if target.exists():
            assert target.read_bytes() == source.read_bytes()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
        jobs.append({**j, "input_sha256": pin(source), "payload_sha256": digest(payload)})
    manifest = {
        "protocol": PROTOCOL,
        "model": MODEL,
        "model_digest": model["digest"],
        "model_disk_bytes": model["size"],
        "context": old["context"],
        "method": old["method"],
        "top_k": 10,
        "evidence_mode": "strict_topk",
        "selector_system": old["selector_system"],
        "judge_protocol": old["judge_protocol"],
        "selector_output_tokens": 3072,
        "judge_output_tokens": 1536,
        "temperature": 0,
        "seed": 0,
        "think": False,
        "selection_recovery": "Original selector: two attempts, one quotation repair; if validation still fails, two sentence-index attempts with exact source binding. No criteria or evidence change.",
        "empty_selection": "Model receives the original case with no guideline originals; must return undetermined/insufficient_information with no checks.",
        "schedule": "Serial per scope: selection, screened assessment, direct assessment. Direct control runs even when selection fails.",
        "original_manifest_sha256": pin(SOURCE / "manifest.json"),
        "report_sha256": ds["report_sha256"],
        "sources": source_fingerprints(),
        "gold": {
            "path": str(GOLD.relative_to(core.base.ROOT)),
            "sha256": pin(GOLD),
            "usage": "offline scoring only; excluded from all model requests",
        },
        "ollama_version": core.local_get(ENDPOINT, "/api/version")["version"],
        "jobs": jobs,
    }
    path = OUT / "manifest.json"
    if path.exists():
        assert core.read(path) == manifest, "Frozen experiment configuration changed"
    else:
        core.save(path, manifest)
        core.save(OUT / "model_metadata.json", {"installed": model, "show": show})
    return manifest, ds


def select(payload, path, manifest):
    selected = recovery.select(payload, manifest["context"], path, ENDPOINT, manifest)
    if selected.get("selections") is not None:
        return selected
    # Transport failures are not repaired by silently changing output format.
    errors = " ".join(a.get("error", "") for a in selected["attempts"])
    if not any(x in errors for x in ("AssertionError", "ReviewOutputError", "JSONDecodeError")):
        return selected
    request = indices.request_for(payload)
    assert request["model"] == MODEL
    retry_path = path.with_name("selection_index_retry.json")
    retry = (
        core.read(retry_path)
        if retry_path.exists()
        else {
            "protocol": indices.PROTOCOL,
            "request": request,
            "input_sha256": digest(payload),
            "model_digest": manifest["model_digest"],
            "attempts": [],
            "status": "running",
        }
    )
    assert retry["request"] == request and retry["input_sha256"] == digest(payload)
    assert retry["model_digest"] == manifest["model_digest"]
    for _ in range(max(0, 2 - len(retry["attempts"]))):
        if retry.get("selections") is not None:
            break
        actual = deepcopy(request)
        if retry["attempts"]:
            actual["messages"][0]["content"] += (
                "\nValidation repair: "
                + retry["attempts"][-1].get("error", "Interrupted call")
                + ". Return every required source key, valid unique patient sentence IDs, and concise reasons. Screening criteria are unchanged."
            )
        attempt = {"request": actual}
        start = perf_counter()
        retry["status"] = "running"
        core.save(retry_path, retry)
        try:
            raw = core.judge.call_review(ENDPOINT, actual)
            attempt["raw_response"] = raw
            retry.update(selections=indices.bind(raw, actual, payload), status="completed")
        except Exception as exc:
            attempt["error"] = f"{type(exc).__name__}: {exc}"
            retry["status"] = "failed"
        attempt["seconds"] = perf_counter() - start
        retry["attempts"].append(attempt)
        core.save(retry_path, retry)
    if retry.get("selections") is not None:
        selected.update(
            selections=retry["selections"],
            status="completed",
            selection_protocol=indices.PROTOCOL,
            index_retry_record="selection_index_retry.json",
        )
        core.save(path, selected)
    return selected


def set_active(job, stage):
    core.save(
        OUT / "active.json",
        {
            "pid": os.getpid(),
            "model": MODEL,
            "stage": stage,
            "case_id": job["case_id"],
            "module": job["module"],
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
    )


def terminal(path, key):
    if not path.exists():
        return False
    record = core.read(path)
    return record.get(key) is not None or record.get("status") == "failed"


def run_job(job, manifest, units):
    folder = OUT / "records" / job["query_id"]
    payload = core.read(folder / "input.json")
    assert pin(folder / "input.json") == job["input_sha256"]
    assert digest(payload) == job["payload_sha256"]
    stages = ["selection", "screened", "full_top10"]
    for stage in stages:
        if STOP or (OUT / "pause.request").exists():
            return False
        path = folder / (stage + ".json")
        if terminal(path, "selections" if stage == "selection" else "result"):
            continue
        set_active(job, stage)
        try:
            if stage == "selection":
                select(payload, path, manifest)
            elif stage == "screened":
                selection = core.read(folder / "selection.json")
                if selection.get("selections") is None:
                    core.save(
                        path,
                        {
                            "status": "failed",
                            "error": "Selection validation failed; no screened judgment accepted",
                            "attempts": [],
                        },
                    )
                else:
                    filtered = core.filtered_payload(payload, selection["selections"], units)
                    core.assess(filtered, manifest["context"], path, ENDPOINT, manifest)
            else:
                # This control never depends on the success or content of screening.
                core.assess(payload, manifest["context"], path, ENDPOINT, manifest)
        except Exception as exc:
            core.save(
                path,
                {
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                    "attempts": [],
                    "model_digest": manifest["model_digest"],
                },
            )
        print(
            json.dumps(
                {
                    "case": job["case_id"],
                    "module": job["module"],
                    "stage": stage,
                    "status": core.read(path)["status"],
                }
            ),
            flush=True,
        )
    return True


def report():
    manifest = core.read(OUT / "manifest.json")
    assert pin(GOLD) == manifest["gold"]["sha256"], "Reference labels changed"
    data = core.report()
    summaries = {}
    for arm in ARM_NAMES:
        rows = [r["arms"][arm] for r in data["rows"]]
        outcomes = Counter(r["fitness"] for r in rows if r["fitness"])
        pending = sum(r["status"] in ("pending", "running") for r in rows)
        base = data["summary"][arm]
        summaries[arm] = {
            **base,
            "planned": 280,
            "pending": pending,
            "fitness": dict(outcomes),
            "accuracy_all": base["correct"] / 280 if pending == 0 else None,
            "common_accuracy": base["common_correct"] / data["common_n"]
            if data["common_n"]
            else None,
        }
    selections = []
    for j in manifest["jobs"]:
        path = OUT / "records" / j["query_id"] / "selection.json"
        if path.exists():
            selections.append(core.read(path))
    selected = [s for s in selections if s.get("selections") is not None]
    kept = sum(sum(x["keep"] for x in s["selections"]) for s in selected)
    retrieved = sum(len(s["selections"]) for s in selected)
    common = [r for r in data["rows"] if all(r["arms"][a]["fitness"] for a in ARM_NAMES)]
    changed = {
        "screened_only_correct": sum(
            r["arms"]["screened"]["fitness"] == r["reference"]
            and r["arms"]["full_top10"]["fitness"] != r["reference"]
            for r in common
        ),
        "direct_only_correct": sum(
            r["arms"]["full_top10"]["fitness"] == r["reference"]
            and r["arms"]["screened"]["fitness"] != r["reference"]
            for r in common
        ),
    }
    active = (
        core.read(OUT / "active.json") if (OUT / "active.json").exists() else {"stage": "prepared"}
    )
    progress = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "active": active,
        "planned_scopes": 280,
        "planned_judgments": 560,
        "paired_valid": data["common_n"],
        "summary": summaries,
        "selection": {
            "valid": len(selected),
            "failed": sum(s.get("status") == "failed" for s in selections),
            "retrieved": retrieved,
            "kept": kept,
            "removed": retrieved - kept,
        },
        "paired_changes": changed,
    }
    core.save(OUT / "progress.json", progress)
    data["summary"] = summaries
    data["progress"] = progress
    core.save(OUT / "data.json", data)
    page = OUT / "index.html"
    html = (
        page.read_text()
        .replace("Qwen3.6 27B Q8", "Qwen3.8 27B Q4_K_M")
        .replace("返回原四模型对比", "查看已有七组实验对比")
    )
    banner = (
        "<section><h2>实时进度</h2><p>独立实验：同一模型的筛选后研判与不筛选直接研判，模型指纹、原始输入和参考标签已冻结。原提示词及输出格式优先；引用校验失败时沿用句子编号绑定修复，所有尝试保留。</p><p>232项实际返回10条原文，48项返回4条。不会补造证据或固定保留条数。</p><pre>"
        + escape(json.dumps(progress, ensure_ascii=False, indent=2))
        + "</pre><p>将参考标签的“信息不足”作为第三类保留；失败单列。共同有效范围的成对比较用于检验筛选差异。参考标签为工程参考，待临床复核。</p></section>"
    )
    html = html.replace("<h2>逐项筛选与研判</h2>", banner + "<h2>逐项筛选与研判</h2>")
    page.write_text(html, encoding="utf-8")
    return progress


def stop_after_current(signum, frame):
    global STOP
    STOP = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--limit", type=int, default=280)
    args = parser.parse_args()
    configure()
    OUT.mkdir(exist_ok=True)
    lock = (OUT / "owner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if args.report_only:
        report()
        return
    manifest, ds = prepare()
    report()
    if args.prepare_only:
        return
    assert 1 <= args.limit <= 280
    signal.signal(signal.SIGINT, stop_after_current)
    signal.signal(signal.SIGTERM, stop_after_current)
    (OUT / "pause.request").unlink(missing_ok=True)
    for j in manifest["jobs"][: args.limit]:
        if not run_job(j, manifest, ds["units"]):
            break
        report()
    stage = (
        "paused"
        if STOP or (OUT / "pause.request").exists()
        else ("finished" if args.limit == 280 else "limit_reached")
    )
    core.save(OUT / "active.json", {"stage": stage, "model": MODEL, "pid": os.getpid()})
    result = report()
    if stage == "finished":
        core.save(
            OUT / "finished.json",
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "summary": result["summary"],
                "paired_valid": result["paired_valid"],
            },
        )


if __name__ == "__main__":
    main()
