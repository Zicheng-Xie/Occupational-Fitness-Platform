import json
from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from occupational_fitness_rag.api import create_app
from occupational_fitness_rag.evaluation.model_judgment import (
    ExperimentalJudgment,
    run_judgment_study,
)
from occupational_fitness_rag.evaluation.retrieval_study import score_sources
from occupational_fitness_rag.llm import OllamaClient
from occupational_fitness_rag.provenance import digest
from occupational_fitness_rag.retrieval.indicators import IndicatorRetriever, knowledge_chunks
from occupational_fitness_rag.schemas.indicator import IndicatorRequest
from occupational_fitness_rag.web.fitness_form import create_completed_form
from occupational_fitness_rag.web.routes import CLINICIAN_REVIEW_FIELDS, FinalizeSubmission

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace(tmp_path):
    app = create_app(str(ROOT / "configs/workflow.offline.yaml"), output_root=tmp_path / "runs")
    with TestClient(app) as client:
        yield app, client


def complete(app, client, response):
    assert response.status_code == 202, response.text
    job = response.json()["job_id"]
    app.state.jobs.futures[job].result(timeout=20)
    return client.get(f"/assessments/jobs/{job}").json()


def test_browser_text_submission_creates_verified_report(workspace):
    app, client = workspace
    home = client.get("/")
    assert home.status_code == 200
    assert "Upload the clinical record and nurse note" in home.text
    assert "Technical resources" in home.text
    assert "Run deterministic Red Flag rules" not in home.text
    assert "Run the Austroads RAG pipeline" not in home.text
    assert 'value="hearing" checked' not in home.text
    assert client.get("/docs").status_code == 200
    workspace_js = client.get("/assets/workspace.js")
    assert workspace_js.status_code == 200
    assert "Clinical review" in workspace_js.text
    assert "An assessment could not be confirmed." in workspace_js.text
    assert "Clinical recommendations" in workspace_js.text
    assert "Evidence used" in workspace_js.text
    assert "evidenceExcerpt" in workspace_js.text
    assert "For clinician review only" in workspace_js.text
    assert "Evidence-based suggestion for this field" in workspace_js.text
    assert "yellow highlight" in workspace_js.text
    assert "Review and approve all items" in workspace_js.text
    assert "Not mentioned — left blank" in workspace_js.text
    assert "Confirm and preview complete PDF" in workspace_js.text
    assert "Generate final PDF" in workspace_js.text
    assert "Clinician approves this item" in workspace_js.text
    assert "was not accepted solely from automated output" in workspace_js.text
    workspace_css = client.get("/assets/workspace.css")
    assert workspace_css.status_code == 200
    assert ".model-review-context .guideline-source blockquote" in workspace_css.text
    assert "overflow-wrap:anywhere" in workspace_css.text
    assert "max-width:1180px" in workspace_css.text
    assert ".decision-review-dialog" in workspace_css.text
    assert ".item-approval.approved" in workspace_css.text


def test_final_form_requires_approval_for_every_clinician_review_item():
    payload = {
        "assessment_opinion": "blank",
        "corrective_lenses": False,
        "hearing_aid": False,
        "other_aid": False,
        "local_doctor_referral": False,
        "specialist_referral": False,
        "drug_test": False,
        "practical_driver_test": False,
        "other_management": False,
        "management_details": "",
        "review_plan": "not_selected",
        "review_interval": "",
        "other_comments": "",
        "clinician_approved_fields": sorted(CLINICIAN_REVIEW_FIELDS),
        "clinician_confirmation": True,
    }
    assert FinalizeSubmission(**payload).clinician_confirmation is True
    payload["clinician_approved_fields"] = ["assessment_opinion"]
    with pytest.raises(ValueError, match="Every form item requires clinician approval"):
        FinalizeSubmission(**payload)


def test_guideline_highlight_view_preserves_original_and_adds_yellow_annotation(workspace):
    _, client = workspace
    response = client.get("/guideline/highlight/AFTD2022-HEAR-COM-002.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    with pymupdf.open(stream=BytesIO(response.content), filetype="pdf") as document:
        assert document.page_count == 1
        page = document[0]
        annotations = list(page.annots() or [])
        assert annotations
        assert annotations[0].type[1] == "Square"
        assert annotations[0].colors["stroke"] == pytest.approx([1.0, 0.72, 0.0])
        assert annotations[0].colors["fill"] == pytest.approx([1.0, 0.92, 0.3])


def test_browser_text_assessment_creates_verified_report(workspace):
    app, client = workspace
    result = complete(
        app,
        client,
        client.post(
            "/assessments/text",
            json={"case_id": "WEB-001", "text": "No diabetes.", "modules": ["diabetes"]},
        ),
    )
    assert result["status"] == "completed", result
    assert result["artifact_urls"]["rule_result"].endswith("/rule_result.json")
    assert result["artifact_urls"]["rag_input"].endswith("/rag_input.json")
    assert result["artifact_urls"]["evidence_pack"].endswith("/evidence_pack.json")
    assert "form_review_items" in result
    assert result["decision_basis"]
    assert all(item["guideline_sources"] for item in result["decision_basis"])
    assert all(
        source["url"].startswith("/guideline/highlight/")
        for item in result["decision_basis"]
        for source in item["guideline_sources"]
    )
    report = client.get(result["report_url"])
    assert report.status_code == 200
    assert "/guideline/ap_g56_22.pdf#page=" in report.text
    assert "/#records" in report.text
    assert "DRAFT" in report.text
    assert "Deterministic Red Flag classification" in report.text
    assert client.get("/assessments").json()[0]["case_id"] == "WEB-001"
    data = client.get(result["report_url"].replace("draft_report.html", "structured_case.json"))
    assert data.json()["modules_requested"] == ["diabetes"]
    assert "attachment" in data.headers["content-disposition"]


def test_confirmed_form_submission_creates_completed_aftd_pdf(workspace):
    app, client = workspace
    payload = {
        "case_id": "FORM-001",
        "text": "No diabetes.",
        "modules": ["diabetes"],
        "surname": "Driver",
        "given_names": "Alex",
        "date_of_birth": "1980-01-02",
        "licence_number": "123456",
        "licence_state": "NSW",
        "history_known": True,
        "licence_sighted": True,
        "report_type": "final",
        "practitioner_surname": "Clinician",
        "assessment_date": "2026-10-08",
        "local_doctor_referral": True,
        "management_details": "Refer to the local doctor for review and follow-up.",
    }
    result = complete(app, client, client.post("/assessments/form", json=payload))
    assert result["completed_form_url"].endswith("completed_fitness_to_drive_report.pdf")
    response = client.get(result["completed_form_url"])
    assert response.status_code == 200
    path = (
        app.state.jobs.output_root
        / "FORM-001"
        / result["run_id"]
        / "completed_fitness_to_drive_report.pdf"
    )
    with pymupdf.open(path) as document:
        values = {
            widget.field_name: widget.field_value
            for page in document
            for widget in (page.widgets() or [])
        }
    assert values["Surname"] == "Driver"
    assert values["Given names"] == "Alex"
    assert values["A final report of the drivers fitness to drive status"] in {"On", "Yes"}
    assert values["Check Box8"] in {"On", "Yes"}
    assert values["Check Box15"] in {"On", "Yes"}
    assert (
        values[
            "I recommend andor have actioned the following Local doctor referral Specialist "
            "referral Drug test Practical driver test Other please describe"
        ]
        == "Refer to the local doctor for review and follow-up."
    )


def test_local_model_judgment_populates_system_pdf_opinion_and_reason(tmp_path):
    output = tmp_path / "model-judgment.pdf"
    create_completed_form(
        ROOT / "AFTD2022_Fitness_to_Drive_Report-December-2022.pdf",
        output,
        {
            "assessment_opinion": "system",
            "surname": "Driver",
            "given_names": "Alex",
            "history_known": True,
            "licence_sighted": True,
            "report_type": "final",
        },
        "meets_unconditional_standard",
        {
            "assessment_outcome": "temporarily_unfit",
            "explanation": "The retrieved criterion requires temporary driving cessation.",
            "source_ids": ["AFTD2022-BLK-COM-001"],
            "fact_fields": ["blackout.occurred"],
        },
    )
    with pymupdf.open(output) as document:
        values = {
            widget.field_name: widget.field_value
            for page in document
            for widget in (page.widgets() or [])
        }
    assert values["Check Box10"] in {"On", "Yes"}
    assert "retrieved criterion requires temporary driving cessation" in values["Text4"]
    assert "clinician review required" in values["Text4"]


def test_management_action_requires_written_details(workspace):
    _, client = workspace
    response = client.post(
        "/assessments/form",
        json={
            "case_id": "FORM-MISSING-DETAIL",
            "text": "No diabetes.",
            "modules": ["diabetes"],
            "surname": "Driver",
            "given_names": "Alex",
            "history_known": True,
            "licence_sighted": True,
            "report_type": "final",
            "specialist_referral": True,
        },
    )
    assert response.status_code == 422
    assert "Recommended management details are required" in response.text


@pytest.mark.parametrize("suffix", ["txt", "md", "pdf"])
def test_file_intake_all_supported_formats(workspace, suffix):
    app, client = workspace
    content = b"No diabetes."
    if suffix == "pdf":
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50, 50), "No diabetes.")
            content = doc.tobytes()
    response = client.post(
        f"/assessments/file?case_id=FILE-{suffix}&filename=../record.{suffix}&modules=diabetes",
        content=content,
    )
    result = complete(app, client, response)
    assert result["status"] == "completed", result
    run = app.state.jobs.output_root / f"FILE-{suffix}" / result["run_id"]
    assert (run / f"source_input.{suffix}").read_bytes() == content
    assert app.state.workflow.verify_run(run)["source_citations_verified"]


def test_input_rejections_and_local_browser_boundary(workspace):
    _, client = workspace
    prefix = "/assessments/file?case_id=CHECK&modules=diabetes&filename="
    assert client.post(prefix + "case.docx", content=b"x").status_code == 415
    assert client.post(prefix + "case.pdf", content=b"not a pdf").status_code == 422
    assert client.post(prefix + "case.txt", content=b"\xff").status_code == 422
    assert client.post(prefix + "case.txt", content=b"").status_code == 422
    assert client.post(prefix + "case.txt", content=b"x" * (8 * 1024 * 1024 + 1)).status_code == 413
    assert (
        client.post(
            "/assessments/text", json={"case_id": "../bad", "text": "x", "modules": ["diabetes"]}
        ).status_code
        == 422
    )
    assert client.get("/assets/secrets.env").status_code == 404
    assert client.get("/", headers={"host": "malicious.example"}).status_code == 400
    assert (
        client.post(
            prefix + "case.txt", content=b"x", headers={"origin": "https://external.example"}
        ).status_code
        == 403
    )


def test_scanned_pdf_fails_with_actionable_message(workspace):
    app, client = workspace
    with pymupdf.open() as doc:
        doc.new_page()
        content = doc.tobytes()
    result = complete(
        app,
        client,
        client.post(
            "/assessments/file?case_id=SCAN&filename=scan.pdf&modules=hearing", content=content
        ),
    )
    assert result["status"] == "failed"
    assert "OCR" in result["error"]


def test_tampered_report_is_not_served(workspace):
    app, client = workspace
    result = complete(
        app,
        client,
        client.post(
            "/assessments/text",
            json={"case_id": "TAMPER", "text": "No diabetes.", "modules": ["diabetes"]},
        ),
    )
    run = app.state.jobs.output_root / "TAMPER" / result["run_id"]
    (run / "draft_report.html").write_text("changed", encoding="utf-8")
    assert client.get(result["report_url"]).status_code == 409


def test_indicator_query_uses_only_selected_source_span(workspace):
    _, client = workspace
    text = "Blood pressure 180/110. Hearing impairment; no audiogram is available. No diabetes."
    start, end = text.index("Hearing"), text.index(" No diabetes")
    response = client.post(
        "/rag/indicators",
        json={
            "case_id": "IND-01",
            "indicator_id": "hearing-1",
            "module": "hearing",
            "source_document": "note.txt",
            "source_text": text,
            "start": start,
            "end": end,
            "top_k": 3,
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["query"] == text[start:end]
    assert data["assessment_outcome"] is None
    assert data["citations"] and all(c["condition"] == "hearing" for c in data["citations"])
    assert "source_id" not in data["filters"] and "rag_query_key" not in data["filters"]
    with pytest.raises(ValueError):
        IndicatorRequest(
            case_id="X",
            indicator_id="X",
            module="hearing",
            source_document="x",
            source_text="a",
            start=0,
            end=2,
        )


def test_rule_queries_do_not_include_other_modules(workspace):
    app, _ = workspace
    wf = app.state.workflow
    _, result, evidence, _ = wf.from_text(
        "Reports reduced hearing. No audiogram is available. No diabetes.", "PER-IND"
    )
    before = digest(result)
    for item in evidence.evidence_items:
        if item.rule_id.startswith("HEAR"):
            assert "No diabetes" not in (item.semantic_query or "")
            assert "hearing" in item.semantic_query
        assert {c.source_id for c in item.citations} == set(item.requested_source_ids)
    assert before == digest(result)


def test_grouping_preserves_whole_anchored_text_and_module(workspace):
    app, _ = workspace
    wf = app.state.workflow
    for strategy in ("unit", "section", "page"):
        chunks = knowledge_chunks(wf.book, wf.catalogue, strategy)
        assert len({c.chunk_id for c in chunks}) == len(chunks)
        for c in chunks:
            for sid in c.metadata["source_ids_csv"].split(","):
                assert wf.catalogue.units[sid]["evidence_text"] in c.text


def test_bm25_ablation_does_not_call_vector_search(workspace, monkeypatch):
    app, _ = workspace
    ret = IndicatorRetriever(app.state.workflow, "offline")

    def forbidden(*args):
        raise AssertionError("Vector branch called in BM25-only experiment")

    monkeypatch.setattr(ret.store, "search", forbidden)
    req = IndicatorRequest(
        case_id="X",
        indicator_id="X",
        module="diabetes",
        source_document="x",
        source_text="Insulin-treated diabetes.",
        start=0,
        end=24,
    )
    assert ret.retrieve(req, "bm25").citations
    assert score_sources([["a"], ["a", "b"]], ["b"])["mrr"] == 0.5


def test_judgment_prompt_withholds_outcomes_and_rejects_fabricated_citations(
    workspace, monkeypatch, tmp_path
):
    app, _ = workspace
    app.state.workflow.config.llm.max_input_chars = 30000

    def fake(self, system, payload, contract):
        assert "expected_outcome" not in payload and "rule_outcome" not in payload
        assert "assessment_outcome" not in payload
        return ExperimentalJudgment(
            assessment_outcome="insufficient_information",
            explanation="Experimental response.",
            source_ids=["FABRICATED"],
        )

    monkeypatch.setattr(OllamaClient, "generate", fake)
    path = tmp_path / "judgment.json"
    run_judgment_study(
        app.state.workflow, ROOT / "data/cases/gold/workflow_expectations.json", path, 1
    )
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["completed"] == 0
    assert result["rows"][0]["status"] == "rejected_unsupported_citation"
    assert result["rows"][0]["invalid_source_ids"] == ["FABRICATED"]
    assert result["authoritative_results_modified"] is False


def test_indicator_example_matches_schema():
    example = IndicatorRequest.model_validate_json(
        (ROOT / "examples/indicator_request.json").read_text()
    )
    assert example.indicator_text == example.source_text
