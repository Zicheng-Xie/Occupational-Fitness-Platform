"""Bounded local assessment queue; completed run bundles survive server restarts."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4


class AssessmentJobs:
    def __init__(self, workflow, output_root=None):
        self.workflow = workflow
        self.output_root = Path(output_root or workflow.root / workflow.config.output_directory)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="assessment")
        self.lock = Lock()
        self.workflow_lock = Lock()
        self.records = {}
        self.futures = {}

    def submit(self, content, case_id, suffix, modules, form_data=None):
        with self.lock:
            if sum(r["status"] in {"queued", "running"} for r in self.records.values()) >= 8:
                raise ValueError("The assessment queue is full. Please try again shortly.")
            # Keep status memory bounded without deleting any saved report bundles.
            if len(self.records) >= 200:
                for key in list(self.records):
                    if self.records[key]["status"] in {"completed", "failed"}:
                        self.records.pop(key)
                        self.futures.pop(key, None)
                        break
            job_id = uuid4().hex
            self.records[job_id] = {
                "job_id": job_id,
                "case_id": case_id,
                "status": "queued",
                "stage": "queued",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self.futures[job_id] = self.executor.submit(
                self._run, job_id, content, case_id, suffix, modules, form_data
            )
            return dict(self.records[job_id])

    def _update(self, job_id, **values):
        with self.lock:
            self.records[job_id].update(values)

    def get(self, job_id):
        with self.lock:
            return dict(self.records[job_id]) if job_id in self.records else None

    def _run(self, job_id, content, case_id, suffix, modules, form_data=None):
        try:
            self._update(job_id, status="running")
            with self.workflow_lock, TemporaryDirectory(prefix="fitness-intake-") as folder:
                path = Path(folder) / (case_id + suffix)
                path.write_bytes(content)
                run = self.workflow.run_file(
                    path,
                    self.output_root,
                    modules,
                    progress=lambda stage: self._update(job_id, stage=stage),
                )
            result = json.loads((run / "rule_result.json").read_text(encoding="utf-8"))
            evidence = json.loads((run / "evidence_pack.json").read_text(encoding="utf-8"))
            structured_case = json.loads((run / "structured_case.json").read_text(encoding="utf-8"))
            judgment_path = run / "llm_judgment.json"
            model_judgment = (
                json.loads(judgment_path.read_text(encoding="utf-8"))
                if judgment_path.is_file()
                else None
            )
            judgment_audit_path = run / "llm_judgment_audit.json"
            judgment_audit = (
                json.loads(judgment_audit_path.read_text(encoding="utf-8"))
                if judgment_audit_path.is_file()
                else {"status": "not_recorded"}
            )
            model_evidence = []
            if model_judgment:
                for source_id in model_judgment.get("source_ids", []):
                    citation = self.workflow.catalogue.citation(source_id)
                    if citation:
                        model_evidence.append(
                            {
                                "source_id": citation.source_id,
                                "section": citation.section,
                                "printed_page": citation.printed_page,
                                "pdf_page": citation.pdf_page,
                                "quote": citation.evidence_text,
                                "url": f"/guideline/highlight/{citation.source_id}.pdf#page=1",
                            }
                        )
            evidence_by_rule = {
                item["rule_id"]: item for item in evidence.get("evidence_items", [])
            }
            decision_basis = []
            unresolved = {}
            for rule in result.get("triggered_rules", []):
                item = evidence_by_rule.get(rule["rule_id"], {})
                sources = []
                for citation in item.get("citations", []):
                    pdf_page = citation.get("pdf_page")
                    sources.append(
                        {
                            "source_id": citation.get("source_id"),
                            "section": citation.get("section"),
                            "printed_page": citation.get("printed_page"),
                            "pdf_page": pdf_page,
                            "table_row": citation.get("table_row"),
                            "quote": citation.get("source_text") or citation.get("evidence_text"),
                            "url": f"/guideline/highlight/{citation.get('source_id')}.pdf"
                            + "#page=1",
                        }
                    )
                decision_basis.append(
                    {
                        "rule_id": rule["rule_id"],
                        "category": rule.get("category", "clinical").title(),
                        "subcondition": rule.get("subcondition", "Assessment criterion"),
                        "outcome": rule.get("assessment_outcome"),
                        "reason": rule.get("reason", "The documented facts triggered this rule."),
                        "case_quotes": rule.get("source_evidence", []),
                        "guideline_sources": sources,
                    }
                )
            seen = set()
            for item in result.get("missing_information", []):
                quote = next(iter(item.get("source_evidence", [])), "")
                key = (item.get("field"), quote)
                if key in seen:
                    continue
                seen.add(key)
                category = item.get("category", "clinical").title()
                rule_evidence = evidence_by_rule.get(item.get("required_by_rule_id"), {})
                group = unresolved.setdefault(category, {"fields": [], "guideline_sources": {}})
                group["fields"].append(item.get("field", "unknown field"))
                for citation in rule_evidence.get("citations", []):
                    pdf_page = citation.get("pdf_page")
                    group["guideline_sources"][citation["source_id"]] = {
                        "source_id": citation["source_id"],
                        "section": citation.get("section"),
                        "printed_page": citation.get("printed_page"),
                        "pdf_page": pdf_page,
                        "quote": citation.get("source_text") or citation.get("evidence_text"),
                        "url": f"/guideline/highlight/{citation['source_id']}.pdf" + "#page=1",
                    }
            missing_summary = [
                {
                    "category": category,
                    "fields": sorted(set(group["fields"])),
                    "guideline_sources": list(group["guideline_sources"].values()),
                }
                for category, group in sorted(unresolved.items())
            ]
            note = json.loads((run / "gp_review_note.json").read_text(encoding="utf-8"))
            outcome = note["assessment_outcome"]
            prefill = note["form_prefill"]
            completed_form = None
            if form_data:
                from occupational_fitness_rag.web.fitness_form import add_completed_form_to_run

                completed_form = add_completed_form_to_run(
                    self.workflow.root, run, {**prefill["suggestions"], **form_data}, outcome
                )
            manifest = json.loads((run / "run_manifest.json").read_text(encoding="utf-8"))
            deterministic_outcome = result["assessment_outcome"]
            facts = structured_case.get("facts", {})
            form_suggestions = dict(prefill["suggestions"])
            recommended_actions = (model_judgment or {}).get("recommended_actions", [])
            if recommended_actions:
                form_suggestions["management_details"] = " ".join(recommended_actions)[:1000]
            form_review_items = {}
            if prefill["source"] == "direct_red_flag":
                supporting = [
                    rule
                    for rule in result["triggered_rules"]
                    if rule["assessment_outcome"] == outcome
                ]
                source_ids = {sid for rule in supporting for sid in rule["source_ids"]}
                for item in prefill["guideline_evidence"]:
                    model_evidence.append(
                        {
                            **item,
                            "quote": item["source_text"],
                            "url": f"/guideline/highlight/{item['source_id']}.pdf#page=1",
                        }
                    )
                form_review_items["assessment_opinion"] = {
                    "status": "rule_suggestion",
                    "reasons": [rule["reason"] for rule in supporting],
                    "patient_quotes": list(
                        dict.fromkeys(
                            quote for rule in supporting for quote in rule["source_evidence"]
                        )
                    ),
                    "source_ids": [
                        item["source_id"]
                        for item in model_evidence
                        if item["source_id"] in source_ids
                    ],
                }
            for advice in (model_judgment or {}).get("form_advice", []):
                patient_quotes = []
                for fact_field in advice.get("fact_fields", []):
                    for item in facts.get(fact_field, {}).get("evidence", []):
                        quote = item.get("quote")
                        if quote and quote not in patient_quotes:
                            patient_quotes.append(quote)
                for form_field in advice.get("form_fields", []):
                    item = form_review_items.setdefault(
                        form_field, {"reasons": [], "patient_quotes": [], "source_ids": []}
                    )
                    if advice.get("advice") not in item["reasons"]:
                        item["reasons"].append(advice["advice"])
                    item["patient_quotes"] = list(
                        dict.fromkeys([*item["patient_quotes"], *patient_quotes])
                    )
                    item["source_ids"] = list(
                        dict.fromkeys([*item["source_ids"], *advice.get("source_ids", [])])
                    )
            action_reviews = prefill["actions"]
            for field, review in action_reviews.items():
                if review["value"] is not None:
                    form_suggestions[field] = review["value"]
                else:
                    form_suggestions.pop(field, None)
                previous = form_review_items.get(field, {})
                review["source_ids"] = previous.get("source_ids", [])
                review["patient_quotes"] = list(
                    dict.fromkeys(review["patient_quotes"] + previous.get("patient_quotes", []))
                )
                form_review_items[field] = review
            selected_actions = [
                quote
                for review in action_reviews.values()
                if review["status"] == "recommended"
                for quote in review["patient_quotes"]
            ]
            if selected_actions:
                form_suggestions["management_details"] = " ".join(dict.fromkeys(selected_actions))[
                    :1000
                ]
            model_actions = []
            for decision in (model_judgment or {}).get("form_decisions", []):
                field = decision["form_field"]
                explicit = action_reviews.get(field, {})
                state = decision["decision"]
                # Explicit note statements (including uncertainty/conflicts) remain visible.
                if explicit.get("status") != "not_mentioned":
                    continue
                if state not in {"recommended", "not_recommended"}:
                    continue
                form_suggestions[field] = state == "recommended"
                quotes = [
                    e["quote"]
                    for f in decision["fact_fields"]
                    for e in facts.get(f, {}).get("evidence", [])
                    if e.get("quote")
                ]
                form_review_items[field] = {
                    "status": "model_suggestion",
                    "reasons": [decision["reason"]],
                    "patient_quotes": list(dict.fromkeys(quotes)),
                    "source_ids": decision["source_ids"],
                }
                if state == "recommended":
                    model_actions.append(decision["reason"])
                for source_id in decision["source_ids"]:
                    if any(e["source_id"] == source_id for e in model_evidence):
                        continue
                    citation = self.workflow.catalogue.citation(source_id)
                    if citation:
                        model_evidence.append(
                            {
                                "source_id": source_id,
                                "section": citation.section,
                                "printed_page": citation.printed_page,
                                "pdf_page": citation.pdf_page,
                                "quote": citation.evidence_text,
                                "url": f"/guideline/highlight/{source_id}.pdf#page=1",
                            }
                        )
            if model_actions:
                form_suggestions["management_details"] = " ".join(
                    dict.fromkeys([*selected_actions, *model_actions])
                )[:1000]
            self._update(
                job_id,
                status="completed",
                stage="completed",
                run_id=run.name,
                outcome=outcome,
                deterministic_outcome=deterministic_outcome,
                model_judgment=model_judgment,
                model_evidence=model_evidence,
                form_prefill=prefill,
                model_judgment_status=judgment_audit.get("status", "not_recorded"),
                cascade_route=judgment_audit.get("cascade", {}).get("route"),
                model_judgment_error=judgment_audit.get("reason"),
                route=result["route"],
                form_suggestions=form_suggestions,
                form_review_items=form_review_items,
                llm_status=manifest["llm_status"],
                semantic_review_status=manifest.get("semantic_review_status", "not_recorded"),
                decision_basis=decision_basis,
                missing_summary=missing_summary,
                source_url=f"/reports/{case_id}/{run.name}/{manifest['input_file']}",
                source_is_pdf=manifest["input_file"].lower().endswith(".pdf"),
                report_url=f"/reports/{case_id}/{run.name}/draft_report.html",
                completed_form_url=(
                    f"/reports/{case_id}/{run.name}/{completed_form}" if completed_form else None
                ),
                artifact_urls={
                    Path(name).stem: f"/reports/{case_id}/{run.name}/{name}"
                    for name in manifest["files"]
                },
            )
        except Exception as exc:
            # Raw exceptions may contain private paths or input text; expose actionable categories.
            message = "Assessment failed. Check the input and local service configuration."
            if "OCR" in str(exc):
                message = "This PDF contains a page without extractable text. OCR and verification are required."
            elif isinstance(exc, UnicodeError):
                message = "Save the text file using UTF-8 encoding and try again."
            self._update(
                job_id,
                status="failed",
                stage="failed",
                error=message,
                error_type=type(exc).__name__,
            )

    def close(self):
        self.executor.shutdown(wait=True)
