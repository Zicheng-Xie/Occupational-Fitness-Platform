"""Verify source-bound highlights, minimal excerpts and served citation boundaries."""

import hashlib
import json
from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient

from occupational_fitness_rag.provenance import digest
from occupational_fitness_rag.reporting.pdf_evidence import excerpts, highlighted_pdf
from tools.serve_retrieval_judgments import create_app


@pytest.fixture
def original(tmp_path):
    left = pymupdf.Rect(45, 45, 285, 600)
    text = (
        "Blood pressure investigation.\n"
        "Persistent blood pressure above 170 systolic requires assessment.\n"
        "Hearing testing follows ear surgery.\n"
        "See section 2.3 for the referenced assessment.\n"
    )
    path = tmp_path / "evidence_guide.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=600, height=700)
        page.insert_textbox(left, text, fontsize=11)
        page.insert_textbox(pymupdf.Rect(330, 45, 575, 600), text, fontsize=11)
        source_text = page.get_text("text", clip=left).strip()
        doc.save(path)
    unit = {
        "source_id": "A",
        "section": "1.2",
        "pdf_page": 1,
        "printed_page": 7,
        "evidence_text": source_text,
        "bbox": list(left),
        "document_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    source = {
        "source_id": "A",
        "source_slot": 1,
        "section": "1.2",
        "pdf_page": 1,
        "printed_page": 7,
        "source_text": source_text,
        "text_sha256": hashlib.sha256(source_text.encode()).hexdigest(),
        "role": "retrieved_topk",
    }
    return path, source, unit


def test_marks_only_related_words_in_verified_column_and_preserves_original(original):
    path, source, unit = original
    before = path.read_bytes()
    pdf, info = highlighted_pdf(
        path, source, unit, "Blood pressure 180 systolic; monitoring pending."
    )
    assert path.read_bytes() == before
    assert info["highlighted"]
    assert len(info["excerpts"]) <= 3
    assert all("Hearing" not in e["text"] for e in info["excerpts"])
    assert sum(len(e["text"]) for e in info["excerpts"]) < len(source["source_text"])
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        page = doc[0]
        annotations = list(page.annots())
        assert annotations
        assert all(a.type[1] == "Highlight" for a in annotations)
        assert all(a.opacity == pytest.approx(0.38) for a in annotations)
        assert all(x < 300 for a in annotations for x, y in a.vertices)
        assert "Hearing testing" in doc[0].get_text()


def test_generic_commentary_does_not_create_a_highlight(original):
    path, source, unit = original
    pdf, info = highlighted_pdf(
        path,
        source,
        unit,
        "The person needs more information.",
        [{"comment": "The guideline is insufficient to determine fitness."}],
    )
    assert not info["highlighted"]
    assert pdf == path.read_bytes()


def test_mutated_evidence_or_page_is_not_used_to_annotate(original):
    path, source, unit = original
    with pytest.raises(ValueError, match="does not match"):
        highlighted_pdf(path, {**source, "source_text": "Invented text"}, unit, "Blood pressure")
    with pytest.raises(ValueError, match="does not match"):
        highlighted_pdf(path, {**source, "pdf_page": 2}, unit, "Blood pressure")


def test_unknown_subtype_and_incidental_examples_are_not_highlighted():
    text = (
        "People should not drive until the mechanism is ascertained. "
        "Some drivers blame a blackout on mobile phone distraction. "
        "Vasovagal syncope is a common cause of fainting."
    )
    spans = excerpts(text, "Blackout with uncertain cause; neurological investigations pending.")
    assert any("mechanism" in s["text"] for s in spans)
    assert all("mobile" not in s["text"] and "Vasovagal" not in s["text"] for s in spans)


def test_reference_wording_is_an_exact_original_span():
    text = "Some unrelated wording. See section 2.3 for cardiovascular assessment."
    spans = excerpts(text, "Other facts.", reference="2.3")
    assert len(spans) == 1
    assert text[spans[0]["start"] : spans[0]["end"]] == spans[0]["text"]


def test_section_reference_accepts_terminal_punctuation_without_matching_a_subsection():
    text = "Refer to section 2. Cardiovascular conditions. See section 2.3.4 for details."
    spans = excerpts(text, "Other facts.", reference="2")
    assert any("section 2." in s["text"] for s in spans)
    assert not excerpts("See section 2.3.4 for details.", "Other facts.", reference="2.3")


def test_repeated_sentences_do_not_mark_every_matching_occurrence(tmp_path):
    phrase = "Persistent blood pressure requires monitoring. "
    path = tmp_path / "repeated.pdf"
    region = pymupdf.Rect(30, 30, 350, 700)
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_textbox(region, phrase * 10, fontsize=11)
        text = page.get_text("text", clip=region).strip()
        doc.save(path)
    unit = {
        "section": "1",
        "pdf_page": 1,
        "bbox": list(region),
        "evidence_text": text,
        "document_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    source = {
        "section": "1",
        "pdf_page": 1,
        "source_id": "A",
        "source_text": text,
        "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
    }
    _, info = highlighted_pdf(path, source, unit, "Persistent blood pressure monitoring.")
    assert 0 < len(info["excerpts"]) <= 3
    assert max(r[3] for e in info["excerpts"] for r in e["rectangles"]) < 100


def test_reader_and_pdf_routes_require_actual_supplied_sources(original, tmp_path):
    path, source, unit = original
    identity = "a" * 64
    payload = {
        "nurse_note": "Blood pressure 180 systolic; monitoring pending.",
        "guideline_evidence": [source],
        "cross_reference_audit": [{"from_source_id": "A", "section": "2.3"}],
    }
    record = {
        "id": identity,
        "payload": payload,
        "payload_sha256": digest(payload),
        "condition": {"dataset": "test"},
        "result": {"checks": [{"source_slot": 1, "comment": "Blood pressure needs assessment."}]},
    }
    output = tmp_path / "records"
    output.mkdir()
    (output / (identity + ".json")).write_text(json.dumps(record))
    service = SimpleNamespace(
        output=tmp_path,
        pdf_path=path,
        datasets={"test": {"units": {"A": unit}}},
        close=lambda: None,
    )
    with TestClient(create_app(service)) as client:
        base = f"/api/reviews/{identity}/evidence/1"
        response = client.get(base + "?check=1")
        assert response.status_code == 200
        assert "Section 1.2" in response.text and "focused excerpt" in response.text
        assert "#page=1&amp;zoom=page-width" in response.text
        marked = client.get(base + "/file.pdf?check=1")
        assert marked.status_code == 200
        assert marked.headers["x-evidence-highlighted"] == "true"
        assert marked.headers["content-type"] == "application/pdf"
        image = client.get(base + "/page.png?check=1")
        assert image.status_code == 200
        assert image.content.startswith(b"\x89PNG\r\n\x1a\n")
        assert 'aria-label="Zoom in"' in response.text
        assert client.get(f"/api/reviews/{identity}/evidence/2").status_code == 404
        assert client.get(base + "?check=2").status_code == 400
        assert client.get(base + "?reference=9.9").status_code == 400
        assert client.get(base + "?reference=2.3").status_code == 200
        assert client.get("/api/reviews/invalid/evidence/1").status_code == 400



