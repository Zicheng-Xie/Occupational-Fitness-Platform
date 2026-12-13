"""Integration checks for the pinned upstream evidence-routing boundary."""

from pathlib import Path

import pytest

from occupational_fitness_rag.case_intake.traceable import extract_traceable_file
from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workflow():
    return OccupationalFitnessWorkflow(ROOT / "configs/workflow.offline.yaml")


def test_fast_path_never_calls_semantic_retrieval(workflow, monkeypatch):
    case = extract_traceable_file(
        ROOT / "data/cases/synthetic_expansion/SYN-EXT-001.txt", workflow.book.field_specs
    )

    def forbidden(*args):
        pytest.fail("Fast case invoked semantic RAG")

    monkeypatch.setattr(workflow.retriever, "run", forbidden)
    result, evidence, _ = workflow.assess(case)
    assert result.route == "fast_path"
    assert evidence.retrieval["invoked"] is False
    assert evidence.retrieval["embedding_model"] == "none"
    assert evidence.evidence_items


def test_ambiguous_narrative_uses_semantic_retrieval(workflow, monkeypatch):
    case, result = workflow.red_flag_from_text(
        "The driver has episodes of dizziness and cannot recall whether consciousness was lost.",
        "ROUTING-NARRATIVE",
        ["blackout"],
    )
    assert result.internal_metadata["evidence_mode"] == "semantic_rag"
    seen = []
    original = workflow.retriever.run

    def observe(payload):
        seen.append(payload)
        return original(payload)

    monkeypatch.setattr(workflow.retriever, "run", observe)
    workflow._evidence_after_routing(result)
    assert len(seen) == 1


def test_red_flag_retains_review_route(workflow):
    case = extract_traceable_file(
        ROOT / "data/cases/synthetic_expansion/SYN-EXT-003.txt", workflow.book.field_specs
    )
    result = workflow.evaluate_red_flag(case)
    assert result.has_red_flag
    assert result.route != "fast_path"


def test_exact_binding_api_reports_no_semantic_search():
    from fastapi.testclient import TestClient

    from occupational_fitness_rag.api import create_app

    with TestClient(create_app(str(ROOT / "configs/workflow.offline.yaml"))) as client:
        response = client.post("/experiment/cases/SYN-EXT-001/evaluate")
    assert response.status_code == 200
    data = response.json()
    assert data["rag_execution"]["invoked"] is False
    assert data["rag_execution"]["ranking_calls"] == 0
