"""Serve preserved retrieval reports with an auditable local-model judgment panel.

Run: python -m tools.serve_retrieval_judgments --port 8781
Batch: python -m tools.serve_retrieval_judgments --batch --case VAL-MIX-02
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from time import monotonic, perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel, ConfigDict

from occupational_fitness_rag.evaluation import retrieval_judgment as judge
from occupational_fitness_rag.evaluation.passage_comparison import local_get
from occupational_fitness_rag.reporting.pdf_evidence import highlighted_pdf, render_evidence_page
from tools.complex_ten_contract import ROOT, digest, pin, read, write_json

DEFAULT = ROOT / "outputs/experiments/retrieval_judgments_20261103"
REPORTS = {
    "ten-methods": ROOT / "outputs/experiments/complex_234_ten_methods_20261027/comparison",
    "refinement": ROOT / "outputs/experiments/complex_234_refinement_20261029",
}
ASSETS = ROOT / "src/occupational_fitness_rag/web/static"
MODELS = (judge.PREFERRED_MODEL, "qwen3.5:9b-q4_K_M", "qwen3.5:9b-q8_0", "qwen3.5:27b-q4_K_M", "llama3:8b", "qwen3.5:4b-q4_K_M")
SERVICE_NAME = "occupational-fitness-evidence-review"


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str
    query_id: str
    method: str
    top_k: int = 5
    model: str = "llama3:8b"
    evidence_mode: str = "strict_topk"


def dataset(directory):
    """Read the exact embedded, frozen observations displayed by index.html."""
    html = (directory / "index.html").read_text(encoding="utf-8")
    match = re.search(r'<script id="(?:data|dataset)" type="application/json">(.*?)</script>',
                      html, re.S)
    if not match:
        raise ValueError("Unsupported report data contract")
    data = json.loads(match[1])
    source_units = data.get("units", data.get("corpus"))
    units = source_units if isinstance(source_units, dict) else {
        unit["source_id"]: unit for unit in source_units
    }
    queries = {q["query_id"]: q for q in data["queries"]}
    rankings = {(r["query_id"], r["method"]): r for r in data["rankings"]}
    if len(rankings) != len(data["rankings"]) or len(queries) != len(data["queries"]):
        raise ValueError("Duplicate observations in report")
    return {"queries": queries, "rankings": rankings, "units": units,
            "report_sha256": pin(directory / "index.html")}


class ReviewService:
    def __init__(self, output=DEFAULT, reports=None, endpoint="http://127.0.0.1:11434", read_only=False):
        self.read_only = read_only
        self.output = Path(output)
        self.reports = reports or REPORTS
        self.datasets = {name: dataset(path) for name, path in self.reports.items()}
        self.endpoint = endpoint
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="local-fitness-review")
        self.lock = threading.Lock()
        self.jobs = {}
        self.futures = {}
        self.models = None
        self.inventory_refresh_after = 0
        self.counters = {}
        self.output.mkdir(parents=True, exist_ok=True)
        self.owner = (self.output / "owner.lock").open("a+b")
        self.owner.seek(0)
        if os.name == "nt":
            import msvcrt
            if self.owner.read(1) == b"":
                self.owner.write(b"0")
                self.owner.flush()
            self.owner.seek(0)
            msvcrt.locking(self.owner.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = {
            "protocol": judge.PAIRED_PROTOCOL, "production_change": False,
            "reports": {k: v["report_sha256"] for k, v in self.datasets.items()},
            "implementation": {name: pin(ROOT / name) for name in (
                "src/occupational_fitness_rag/evaluation/retrieval_judgment.py",
                "tools/serve_retrieval_judgments.py",
                "src/occupational_fitness_rag/web/static/retrieval_judgment.js")},
            "label_policy": "No reference label, rule result or retrieval score enters model input",
            "scope": "One case and requested module per exact Top-K condition",
        }
        self.implementation_identity = digest(manifest["implementation"])
        self.engine_sha256 = manifest["implementation"][
            "src/occupational_fitness_rag/evaluation/retrieval_judgment.py"
        ]
        self.cache_index_path = self.output / "cache_index.json"
        self.cache_index = read(self.cache_index_path) if self.cache_index_path.exists() else {}
        write_json(self.output / "manifests" / (digest(manifest) + ".json"), manifest)
        write_json(self.output / "manifest.json", manifest)
        pending = [r for r in self.records()
                   if r["status"] in {"queued", "running", "repairing"}
                   and r.get("protocol") == judge.review_protocol(r["payload"])]
        with self.lock:
            for record in sorted([] if self.read_only else pending, key=lambda r: (
                r.get("queue_priority") != "selected", r.get("submitted_at", "")
            )):
                if record["status"] != "queued":
                    snapshot = self.output / "interrupted" / (record["id"] + "-" + uuid4().hex + ".json")
                    write_json(snapshot, record)
                    record["interrupted_record"] = str(snapshot.relative_to(self.output))
                    record["status"] = "queued"
                    write_json(self.output / "records" / (record["id"] + ".json"), record)
                self.jobs[record["id"]] = record
                self.enqueue(record["id"])

    def enqueue(self, identity, priority=False):
        """Called under the service lock; promote selected work before pending batch calls."""
        current = self.futures.get(identity)
        if current and current.running():
            return
        if not priority:
            if current is None or current.done():
                self.futures[identity] = self.pool.submit(self.execute, identity)
            return
        cancelled = [key for key, future in self.futures.items() if future.cancel()]
        for key in cancelled:
            self.futures.pop(key)
        for key in [identity] + [key for key in cancelled if key != identity]:
            self.futures[key] = self.pool.submit(self.execute, key)

    def describe(self, record):
        """Return live queue metadata without rewriting the saved observation."""
        pending = [key for key, f in self.futures.items() if not f.done() and not f.cancelled()]
        active = next((self.jobs[key] for key in pending if self.futures[key].running()), None)
        return {**record,
                "queue_position": pending.index(record["id"]) + 1 if record["id"] in pending else None,
                "queue_size": len(pending),
                "active_review": {k: active[k] for k in ("id", "case_id", "condition", "status")} if active else None}

    def inventory(self):
        if self.models is None or (
            judge.PREFERRED_MODEL not in self.models
            and self.inventory_refresh_after and monotonic() >= self.inventory_refresh_after
        ):
            tags = local_get(self.endpoint, "/api/tags")
            installed = {}
            for model in tags["models"]:
                name = model["name"]
                if name not in MODELS:
                    continue
                cached = (self.models or {}).get(name)
                if cached and cached["digest"] == model["digest"]:
                    installed[name] = cached
                    continue
                info = judge.local_post(self.endpoint, "/api/show", {"model": name,
                                        "verbose": name.startswith("llama3:")})["model_info"]
                limits = [v for k, v in info.items() if k.endswith(".context_length")]
                if not limits:
                    raise ValueError("Installed model lacks native context metadata")
                model["review_context"] = min(min(limits), 8192 if name.startswith("llama3:")
                                               else 36864)
                if name.startswith("llama3:"):
                    self.counters[name] = judge.llama_token_counter(info)
                installed[name] = model
            self.models = installed
            self.inventory_refresh_after = monotonic() + 30
        return self.models

    def submit(self, condition, retry_of=None, priority=False):
        if self.read_only:
            raise ValueError("Tasks paused: review service is read-only")
        c = condition.model_dump()
        if c["dataset"] not in self.datasets or c["model"] not in MODELS:
            raise ValueError("Unknown report or model")
        d = self.datasets[c["dataset"]]
        q = d["queries"].get(c["query_id"])
        r = d["rankings"].get((c["query_id"], c["method"]))
        if c["query_id"].startswith("CASE:"):
            q, r = judge.case_observation(c["query_id"][5:], d["queries"], d["rankings"],
                                           c["method"])
        if q is None or r is None:
            raise ValueError("Unknown case/module/method observation")
        payload = judge.build_payload(q, r, d["units"], c["top_k"], c["evidence_mode"])
        model = self.inventory().get(c["model"])
        if model is None:
            raise ValueError("Requested local model is not installed")
        context = model["review_context"]
        request, error = None, None
        try:
            request = judge.build_request(payload, c["model"], context,
                                          count_tokens=self.counters.get(c["model"]))
        except ValueError as exc:
            error = str(exc)
        base_identity = digest({"condition_identity": judge.condition_identity(
            c, payload, request, model["digest"]), "judge_engine_sha256": self.engine_sha256})
        with self.lock:
            identity = self.cache_index.get(base_identity, base_identity)
            target = self.output / "records" / (identity + ".json")
            saved = self.jobs.get(identity) or (read(target) if target.exists() else None)
            if saved and (saved["status"] in {"queued", "running", "repairing", "completed", "requires_review", "blocked_context"}
                          or (saved["status"] == "failed" and retry_of is None)):
                resume = identity not in self.jobs and saved["status"] in {"queued", "running", "repairing"}
                self.jobs[identity] = saved
                if resume or (priority and saved["status"] == "queued"):
                    saved["queue_priority"] = "selected" if priority else saved.get("queue_priority", "batch")
                    write_json(target, saved)
                    self.enqueue(identity, priority=priority)
                return self.describe(saved)
            if retry_of:
                identity = digest({"base_identity": base_identity, "retry_of": retry_of,
                                   "nonce": uuid4().hex})
                target = self.output / "records" / (identity + ".json")
            # A stylesheet, UI or HTTP-server edit must not hide an identical
            # completed model call. Revalidate its actual response with the current
            # parser, then create a derived record; never rewrite the observation.
            for saved in compatible_records(self.records()) if retry_of is None else []:
                if (saved["condition"] == c and saved["payload"] == payload
                    and saved.get("request") == request
                    and saved.get("model_digest") == model["digest"]
                    and saved["status"] in {"completed", "requires_review", "blocked_context"}):
                    restored = {**saved, "id": identity, "origin_record_id": saved["id"],
                                "implementation_identity": self.implementation_identity,
                                "judge_engine_sha256": self.engine_sha256,
                                "cache_note": "Exact request/evidence/weights reused; current parser revalidated"}
                    self.jobs[identity] = restored
                    write_json(target, restored)
                    return restored
            record = {
                "id": identity, "condition": c, "case_id": q["case_id"],
                "module": q["module"], "protocol": judge.review_protocol(payload),
                "model_digest": model["digest"], "report_sha256": d["report_sha256"],
                "base_identity": base_identity, "retry_of": retry_of,
                "submitted_at": datetime.now(timezone.utc).isoformat(),
                "payload": payload, "payload_sha256": digest(payload),
                "request": request,
                "implementation_identity": self.implementation_identity,
                "judge_engine_sha256": self.engine_sha256,
                "allocation": r.get("allocation", "Exact per-module ranking prefix"),
                "module_query_ids": r.get("module_query_ids", [q["query_id"]]),
                "status": "blocked_context" if error else "queued", "error": error,
                "queue_priority": "selected" if priority else "batch",
                "validation_note": "Quotation validity is distinct from clinical correctness",
            }
            self.jobs[identity] = record
            self.cache_index[base_identity] = identity
            write_json(self.cache_index_path, self.cache_index)
            write_json(target, record)
            if not error:
                self.enqueue(identity, priority=priority)
            return self.describe(record)

    def retry(self, identity):
        if not re.fullmatch(r"[a-f0-9]{64}", identity):
            raise ValueError("Invalid review identifier")
        path = self.output / "records" / (identity + ".json")
        if not path.exists():
            raise ValueError("Review record not found")
        previous = read(path)
        if previous["status"] != "failed":
            raise ValueError("Only a failed review can be retried")
        return self.submit(Condition(**previous["condition"]), retry_of=identity)

    def execute(self, identity):
        with self.lock:
            record = self.jobs[identity]
            record["status"] = "running"
            record["started_at"] = datetime.now(timezone.utc).isoformat()
            write_json(self.output / "records" / (identity + ".json"), record)
        started = perf_counter()
        try:
            request = record["request"]
            record["attempts"] = []
            for number in (1, 2):
                attempt_started = perf_counter()
                attempt = {"number": number, "request": request,
                           "request_sha256": digest(request), "status": "running"}
                try:
                    raw = judge.call_review(self.endpoint, request)
                    attempt["raw_response"] = raw
                    record["raw_response"] = raw
                    record["response_request"] = request
                    result = judge.parse_review(raw, record["payload"], request)
                    attempt["status"] = "accepted"
                except judge.ReviewOutputError as exc:
                    attempt.update(status="rejected", validation_error=exc.details())
                    if number == 2:
                        raise
                    request = judge.build_request(record["payload"], record["condition"]["model"],
                        record["request"]["options"]["num_ctx"],
                        record["request"]["options"]["num_predict"],
                        self.counters.get(record["condition"]["model"]),
                        repair_feedback=(
                            f"{exc}. Correct the response using the same supplied originals."
                            if record["protocol"] == judge.PAIRED_PROTOCOL else exc.feedback()
                        ))
                    with self.lock:
                        record["status"] = "repairing"
                        write_json(self.output / "records" / (identity + ".json"), record)
                    continue
                except Exception as exc:
                    attempt.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                    raise
                finally:
                    attempt["seconds"] = perf_counter() - attempt_started
                    with self.lock:
                        record["attempts"].append(attempt)
                        write_json(self.output / "records" / (identity + ".json"), record)
                record["result"] = result
                record["status"] = "requires_review" if result["validation_warnings"] else "completed"
                if number == 2:
                    record["recovery_note"] = "A rejected model response was retained; a second response using the same model and exact originals passed reference validation."
                break
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"
            record["failure_type"] = getattr(exc, "code", "model_call_or_completion_failure")
            record["user_message"] = (
                "The model output could not be accepted. It did not provide valid patient/source references "
                "or a complete response. No fitness decision was accepted. You can retry this exact "
                "condition; previous attempts remain in the audit."
            )
        finally:
            record["seconds"] = perf_counter() - started
            record["model_calls"] = len(record.get("attempts", []))
            with self.lock:
                write_json(self.output / "records" / (identity + ".json"), record)

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.owner.close()

    def records(self):
        return [read(p) for p in sorted((self.output / "records").glob("*.json"))]


def compatible_records(records):
    """Keep valid saved reviews visible after presentation-only changes."""
    def priority(item):
        return (bool(item.get("result")),
                item.get("submitted_at", item.get("raw_response", {}).get("created_at", "")), item["id"])

    selected = {}
    for r in records:
        if not r.get("payload") or r.get("protocol") != judge.review_protocol(r["payload"]):
            continue
        if r.get("payload_sha256") != digest(r["payload"]):
            continue
        request = r.get("request")
        if request and (request.get("messages", [{}])[0].get("content") != judge.review_system(r["payload"])):
            continue
        current = dict(r)
        if r.get("result"):
            try:
                result = judge.parse_review(r["raw_response"], r["payload"],
                                            r.get("response_request", request))
            except (ValueError, KeyError, TypeError):
                continue
            current["result"] = result
            current["status"] = "requires_review" if result["validation_warnings"] else "completed"
        key = digest(r["condition"])
        old = selected.get(key)
        if old is None or priority(current) > priority(old):
            selected[key] = current
    return list(selected.values())


def inject(html, name, records=(), implementation_identity=None,
           live_origin="http://127.0.0.1:8781"):
    current = [r for r in compatible_records(records) if r["condition"]["dataset"] == name]
    embedded = json.dumps(current, ensure_ascii=False).replace("<", "\\u003c")
    addition = (
        '<script id="fitness-review-cache" type="application/json">' + embedded + '</script>'
        '<script>window.fitnessReviewDataset=' + json.dumps(name) + ';</script>'
        '<script>window.fitnessReviewLiveOrigin=' + json.dumps(live_origin) + ';</script>'
        '<script src="/review-assets/retrieval_judgment.js?v=' +
        pin(ASSETS / "retrieval_judgment.js")[:16] + '"></script>'
    )
    return html.replace("</body>", addition + "</body>")


def create_app(service):
    @asynccontextmanager
    async def lifespan(app):
        yield
        service.close()

    app = FastAPI(title="Occupational Fitness Evidence Review", lifespan=lifespan)

    def evidence(identity, slot, check=None, reference=None):
        if not re.fullmatch(r"[a-f0-9]{64}", identity):
            raise HTTPException(400, "Invalid review identifier")
        path = service.output / "records" / (identity + ".json")
        if not path.is_file():
            raise HTTPException(404, "The exact saved review is unavailable")
        record = read(path)
        payload = record["payload"]
        if record.get("payload_sha256") != digest(payload):
            raise HTTPException(409, "Saved evidence fingerprint differs")
        sources = payload["guideline_evidence"]
        if not 1 <= slot <= len(sources):
            raise HTTPException(404, "This original was not supplied to the model")
        source = sources[slot - 1]
        dataset_name = record["condition"]["dataset"]
        dataset_sources = service.datasets.get(dataset_name, {}).get("units", {})
        unit = dataset_sources.get(source["source_id"])
        if unit is None:
            raise HTTPException(409, "The supplied original is unavailable")
        checks = (record.get("result") or {}).get("checks", [])
        if check is not None:
            if not 1 <= check <= len(checks) or checks[check - 1]["source_slot"] != slot:
                raise HTTPException(400, "This check does not cite the requested original")
            checks = [checks[check - 1]]
        else:
            checks = [c for c in checks if c["source_slot"] == slot]
        if reference is not None and not any(
            link["from_source_id"] == source["source_id"] and link["section"] == reference
            for link in payload["cross_reference_audit"]
        ):
            raise HTTPException(400, "This section reference is not in the supplied evidence")
        try:
            content, metadata = highlighted_pdf(
                getattr(service, "pdf_path", ROOT / "data/knowledge/raw/ap_g56_22.pdf"),
                source, unit, payload["nurse_note"], checks, reference,
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return content, metadata, dataset_name

    @app.get("/api/reviews/{identity}/evidence/{slot}/file.pdf")
    def evidence_file(identity: str, slot: int, check: int | None = None,
                      reference: str | None = None):
        content, metadata, _ = evidence(identity, slot, check, reference)
        return Response(content, media_type="application/pdf", headers={
            "Content-Disposition": 'inline; filename="case-evidence.pdf"',
            "Cache-Control": "private, no-store",
            "X-Evidence-Highlighted": str(metadata["highlighted"]).lower(),
        })

    @app.get("/api/reviews/{identity}/evidence/{slot}/page.png")
    def evidence_image(identity: str, slot: int, check: int | None = None,
                       reference: str | None = None):
        content, metadata, _ = evidence(identity, slot, check, reference)
        return Response(render_evidence_page(content, metadata["pdf_page"]),
                        media_type="image/png", headers={"Cache-Control": "private, no-store"})

    @app.get("/api/reviews/{identity}/evidence/{slot}", response_class=HTMLResponse)
    def evidence_reader(identity: str, slot: int, request: Request,
                        check: int | None = None, reference: str | None = None):
        _, metadata, dataset_name = evidence(identity, slot, check, reference)
        pdf_url = str(request.url).split("?", 1)[0] + "/file.pdf"
        if request.url.query:
            pdf_url += "?" + request.url.query
        image_url = pdf_url.replace("/file.pdf", "/page.png")
        pdf_url += f'#page={metadata["pdf_page"]}&zoom=page-width'
        original = f'/{dataset_name}/evidence_guide.pdf#page={metadata["pdf_page"]}'
        snippets = "".join("<li>" + escape(item["text"]) + "</li>"
                           for item in metadata["excerpts"])
        state = (f'{len(metadata["excerpts"])} focused excerpt(s) highlighted'
                 if snippets else "Original page · no sufficiently specific text match")
        return HTMLResponse(f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Guideline evidence</title>
<style>body{{margin:0;background:#edf1f5;color:#20364a;font:14px/1.5 system-ui,sans-serif}}
header{{background:white;border-bottom:1px solid #d9e1e8;padding:16px 24px}}
.toolbar{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
h1{{font-size:19px;margin:0 0 5px}}.meta{{color:#65798a;font-size:12px}}
.badge{{display:inline-block;background:#fff1ad;border:1px solid #ebce60;border-radius:20px;
padding:4px 12px;margin-top:10px;color:#665112;font-weight:600}}
a{{color:#215c79;text-decoration:none}}nav{{display:flex;gap:18px;align-items:center}}a:hover{{text-decoration:underline}}
details{{max-width:1100px;margin:10px 0 0}}summary{{cursor:pointer;color:#506b80}}
li{{margin:8px 0;white-space:pre-wrap}}.page-scroll{{height:calc(100vh - 190px);overflow:auto;
padding:24px;box-sizing:border-box}}#page-image{{display:block;margin:auto;box-shadow:0 3px 20px #20364a1c;
background:white}}.note{{font-size:12px;color:#65798a;margin:8px 0 0}}
button{{border:1px solid #ccd7e0;border-radius:5px;background:white;color:#274e68;padding:5px 10px;
cursor:pointer;font:inherit}}button:hover{{background:#f3f6f9}}button:focus-visible{{outline:2px solid #356e91}}
.zoom{{display:flex;gap:8px;align-items:center}}#zoom-value{{font-size:12px;min-width:38px;text-align:center}}
</style></head><body><header><div class="toolbar"><div>
<h1>Section {escape(str(metadata["section"]))} · PDF page {metadata["pdf_page"]}</h1>
<div class="meta">{escape(metadata["source_id"])} · Printed page {metadata["printed_page"]}</div>
</div><nav><span class="zoom"><button id="zoom-out" aria-label="Zoom out">−</button>
<span id="zoom-value">100%</span><button id="zoom-in" aria-label="Zoom in">+</button></span>
<a href="{escape(pdf_url, quote=True)}" target="_blank" rel="noopener">Open PDF</a>
<a href="{escape(original, quote=True)}" target="_blank" rel="noopener">Unmarked original</a></nav></div>
<span class="badge">{state}</span>
{('<details><summary>Read highlighted wording</summary><ul>' + snippets + '</ul></details>') if snippets else ''}
<p class="note">Yellow marks locate wording matched to this case and check. Read its conditions in the full page context.</p>
</header><main class="page-scroll"><img id="page-image"
alt="Original guideline PDF page {metadata["pdf_page"]} with focused yellow highlights"
src="{escape(image_url, quote=True)}"></main><script>
const image=document.getElementById('page-image'), pane=document.querySelector('.page-scroll');
let zoom=1;
function resize(){{image.style.width=Math.round(Math.min(pane.clientWidth-48,1100)*zoom)+'px';
document.getElementById('zoom-value').textContent=Math.round(zoom*100)+'%';}}
document.getElementById('zoom-in').onclick=()=>{{zoom=Math.min(2,zoom+0.25);resize();}};
document.getElementById('zoom-out').onclick=()=>{{zoom=Math.max(0.75,zoom-0.25);resize();}};
window.addEventListener('resize',resize);resize();
</script></body></html>''', headers={"Cache-Control": "no-store"})

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return page("refinement", request)

    @app.get("/{name}/index.html", response_class=HTMLResponse)
    def page(name: str, request: Request):
        if name not in service.reports:
            raise HTTPException(404)
        html = (service.reports[name] / "index.html").read_text(encoding="utf-8")
        # Root-relative links keep the original downloadable artifacts accessible.
        html = html.replace('<head>', '<head><base href="/' + name + '/">', 1)
        return inject(html, name, service.records(), service.implementation_identity,
                      str(request.base_url).rstrip("/"))

    @app.get("/review-assets/retrieval_judgment.js")
    def asset():
        return FileResponse(ASSETS / "retrieval_judgment.js", media_type="text/javascript",
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/review-models")
    def models():
        try:
            return {"service": SERVICE_NAME, "models": list(service.inventory()),
                    "protocol": judge.PAIRED_PROTOCOL}
        except Exception as exc:
            raise HTTPException(503, detail=str(exc)) from exc

    @app.post("/api/reviews")
    def submit(condition: Condition, request: Request, priority: str = "selected"):
        # No remote origins, arbitrary Ollama URLs or client-provided evidence.
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, detail="Same-origin requests required")
        try:
            if priority not in {"selected", "batch"}:
                raise ValueError("Unknown queue priority")
            return service.submit(condition, priority=priority == "selected")
        except ValueError as exc:
            raise HTTPException(400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, detail=str(exc)) from exc

    @app.get("/api/reviews/{identity}")
    def status(identity: str):
        if not re.fullmatch(r"[a-f0-9]{64}", identity):
            raise HTTPException(400)
        path = service.output / "records" / (identity + ".json")
        if not path.exists():
            raise HTTPException(404)
        with service.lock:
            return service.describe(service.jobs[identity] if identity in service.jobs else read(path))

    @app.post("/api/reviews/{identity}/retry")
    def retry(identity: str, request: Request):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, detail="Same-origin requests required")
        try:
            return service.retry(identity)
        except ValueError as exc:
            raise HTTPException(400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, detail=str(exc)) from exc

    @app.get("/{name}/{filename:path}")
    def artifact(name: str, filename: str):
        if name not in service.reports:
            raise HTTPException(404)
        root = service.reports[name].resolve()
        path = (root / filename).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    return app


def export(service, destination):
    """Add an offline snapshot without overwriting either preserved report."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    records = service.records()
    for name, directory in service.reports.items():
        target = destination / name
        target.mkdir(exist_ok=True)
        html = inject((directory / "index.html").read_text(encoding="utf-8"), name, records,
                      service.implementation_identity)
        # Inline the script so the model commentary remains readable offline.
        html = html.replace('<script src="/review-assets/retrieval_judgment.js"></script>',
                            '<script>' + (ASSETS / "retrieval_judgment.js").read_text(
                                encoding="utf-8") + '</script>')
        (target / "index.html").write_text(html, encoding="utf-8")
        import shutil
        for path in directory.iterdir():
            if path.is_file() and path.name != "index.html":
                shutil.copy2(path, target / path.name)
    write_json(destination / "judgments.json", records)
    write_json(destination / "manifest.json", {
        "source_reports": {k: v["report_sha256"] for k, v in service.datasets.items()},
        "records": len(records), "clinical_review_status": "pending",
        "files": {p.relative_to(destination).as_posix(): pin(p)
                  for p in destination.rglob("*") if p.is_file() and p.name != "manifest.json"},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8781)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--read-only", action="store_true", help="View saved results without resuming or submitting inference")
    parser.add_argument("--batch", action="store_true")
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--method", action="append", default=[])
    parser.add_argument("--dataset", choices=list(REPORTS), default="refinement")
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--top-k", type=int, choices=[5, 10], default=10)
    parser.add_argument("--evidence-mode",
                        choices=[judge.PAIRED_MODE, "strict_topk", "explicit_references"])
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    service = ReviewService(args.output, read_only=args.read_only)
    if args.batch:
        mode = args.evidence_mode or (judge.PAIRED_MODE if args.top_k == 10 else "strict_topk")
        try:
            for (qid, method), row in service.datasets[args.dataset]["rankings"].items():
                if args.case and row["case_id"] not in args.case:
                    continue
                if args.method and method not in args.method:
                    continue
                job = service.submit(Condition(dataset=args.dataset, query_id=qid,
                    method=method, top_k=args.top_k, model=args.model,
                    evidence_mode=mode))
                print(json.dumps({"id": job["id"], "case": row["case_id"],
                                  "method": method, "status": job["status"]}), flush=True)
            service.pool.shutdown(wait=True)
            if args.export:
                export(service, args.export)
        finally:
            service.close()
    elif args.export:
        try:
            export(service, args.export)
        finally:
            service.close()
    else:
        import uvicorn
        print(f"Evidence review: http://127.0.0.1:{args.port}/refinement/index.html", flush=True)
        uvicorn.run(create_app(service), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
