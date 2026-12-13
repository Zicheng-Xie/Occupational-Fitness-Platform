"""Evidence boundaries, quotation integrity and report/API wiring."""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from occupational_fitness_rag.evaluation.retrieval_judgment import (
    PAIRED_MODE,
    ReviewOutputError,
    build_payload,
    build_request,
    case_observation,
    numbered_guideline,
    parse_review,
    patient_paragraphs,
    reference_audit,
)
from occupational_fitness_rag.provenance import digest, sha256_bytes
from tools.complex_ten_contract import pin, read, write_json
from tools.serve_retrieval_judgments import Condition, ReviewService, create_app, inject


def inputs():
    def unit(sid, section, text, module="blackout", refs=()):
        return {
            "source_id": sid,
            "section": section,
            "evidence_text": text,
            "text_sha256": sha256_bytes(text.encode()),
            "module": module,
            "licence_context": "commercial",
            "pdf_page": 10,
            "printed_page": 9,
            "explicit_section_references": list(refs),
        }

    a = unit(
        "A",
        "1.2",
        "Investigate the cause before deciding fitness. See section 2.3.",
        refs=["2.3", "6.9"],
    )
    b = unit(
        "B",
        "2.3",
        "An applicable heart condition requires specialist review.",
        module="hypertension",
        refs=["1.2"],
    )
    q = {
        "case_id": "CASE",
        "module": "blackout",
        "query_id": "Q",
        "query": "No established cause. Cardiology review is pending.",
    }
    r = {
        "status": "completed",
        "query_id": "Q",
        "case_id": "CASE",
        "method": "hybrid",
        "source_ids": ["A"],
        "reference_source_ids": ["SECRET_ANSWER"],
        "rule_outcome": "SECRET_RULE",
    }
    return q, r, {"A": a, "B": b}


def proposal():
    return {
        "checks": [
            {
                "source_slot": 1,
                "patient_paragraph": 1,
                "applicability": "unresolved",
                "finding": "information_missing",
                "comment": "The cause-specific evidence and review are needed.",
            }
        ],
        "fitness": "undetermined",
        "outcome": "insufficient_information",
        "explanation": "A specialist review and the referenced applicable standard are missing.",
        "missing_information": ["Cause-specific review"],
    }


def completed(value):
    return {
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 100,
        "message": {"content": json.dumps(value)},
    }


def test_strict_topk_and_labels_never_leak():
    q, r, u = inputs()
    p = build_payload(q, r, u)
    assert p["nurse_note"] == q["query"]
    assert p["retrieved_source_ids"] == ["A"]
    assert len(p["guideline_evidence"]) == 1
    assert "SECRET" not in json.dumps(p)
    assert p["assessment_scope"] == ["blackout"]


def test_cross_chapter_target_is_added_independently_of_ranking_and_cycles_stop():
    q, r, u = inputs()
    p = build_payload(q, r, u, evidence_mode="explicit_references")
    assert [s["source_id"] for s in p["guideline_evidence"]] == ["A", "B"]
    assert p["retrieved_source_ids"] == ["A"]
    assert r["source_ids"] == ["A"]
    assert any(link["status"] == "outside_frozen_corpus" for link in p["cross_reference_audit"])


def test_private_reference_and_source_mutation_rejected():
    q, r, u = inputs()
    u["B"]["licence_context"] = "private"
    assert reference_audit(["A"], u)[0]["status"] == "outside_frozen_corpus"
    u["A"]["evidence_text"] += " changed"
    with pytest.raises(ValueError, match="fingerprint"):
        build_payload(q, r, u)


def test_budget_failure_never_truncates():
    q, r, u = inputs()
    p = build_payload(q, r, u)
    before = json.dumps(p)
    with pytest.raises(ValueError, match="No original was truncated"):
        build_request(p, "llama3:8b", 100)
    assert json.dumps(p) == before


def test_all_patient_characters_preserved_in_numbered_paragraphs():
    original = "First long sentence.\n\nSecond sentence.\n \n\nFinal text.\n"
    spans = patient_paragraphs(original)
    assert "".join(p["text"] for p in spans) == original
    for p in spans:
        assert original[p["start"] : p["end"]] == p["text"]


def test_sentence_paired_request_sends_every_original_and_accepts_only_grounded_binary_result():
    q, r, u = inputs()
    q["query"] = (
        "Synthetic validation nurse note. No real patient data.\n\n"
        "Dr. Lee recorded 1.5 seconds. \u7b2c\u4e8c\u53e5。Third. Fourth. Fifth. Sixth.\n "
    )
    r["source_ids"] = [str(i) for i in range(1, 11)]
    u = {i: {**u["A"], "source_id": i, "explicit_section_references": []} for i in r["source_ids"]}
    payload = build_payload(q, r, u, 10, PAIRED_MODE)
    body = build_request(payload, "qwen3.6:27b-q8_0", 32768)
    wire = json.loads(body["messages"][1]["content"])
    spans = wire["patient_sentences"]
    assert wire["note_preamble"] + "".join(s["text"] for s in spans) == q["query"]
    assert spans[0]["text"] == "Dr. Lee recorded 1.5 seconds. "
    assert [s["candidate_source_slots"] for s in spans] == [
        [1, 2],
        [3, 4],
        [5, 6],
        [7, 8],
        [9, 10],
        [],
    ]
    supplied = wire["guideline_evidence"]
    assert {s["source_id"] for s in supplied} == set(r["source_ids"])
    assert len(supplied) == 10
    for s in supplied:
        original = payload["guideline_evidence"][s["source_slot"] - 1]
        assert "".join(c["text"] for c in s["clauses"]) == original["source_text"]
    assert "SECRET" not in body["messages"][1]["content"]
    answer = proposal()
    check = answer["checks"][0]
    del check["patient_paragraph"], check["source_slot"], check["applicability"]
    check.update(
        patient_sentence=1,
        finding="required_evidence_missing",
        guideline_clause=supplied[0]["clauses"][0]["clause"],
    )
    answer["fitness"] = "no"
    result = parse_review(completed(answer), payload, body)
    assert result["fitness"] == "no"
    assert result["checks"][0]["source_slot"] == 1
    assert (
        result["checks"][0]["guideline_quote"].strip()
        == "Investigate the cause before deciding fitness."
    )
    assert result["checks"][0]["patient_quote"] == "Dr. Lee recorded 1.5 seconds. "
    check["patient_sentence"] = 2
    assert (
        parse_review(completed(answer), payload, body)["checks"][0]["patient_quote"]
        == spans[1]["text"]
    )
    check["patient_sentence"] = 1
    answer["fitness"] = "undetermined"
    with pytest.raises(ReviewOutputError, match="schema"):
        parse_review(completed(answer), payload, body)
    clause_id = check["guideline_clause"]
    answer["fitness"] = "no"
    check["guideline_clause"] = 1000
    with pytest.raises(ReviewOutputError, match="unavailable"):
        parse_review(completed(answer), payload, body)
    answer.update(fitness="yes", outcome="meets_unconditional_standard", missing_information=[])
    check.update(guideline_clause=clause_id, finding="meets_unconditional_criterion")
    assert parse_review(completed(answer), payload, body)["fitness"] == "yes"
    r["source_ids"].pop()
    with pytest.raises(ValueError, match="ten actual"):
        build_payload(q, r, u, 10, PAIRED_MODE)


def test_missing_conditional_requirement_cannot_be_the_only_reason_for_non_clearance():
    q, r, u = inputs()
    q["query"] = "First observation. Second. Third. Fourth. Fifth."
    clause = "A conditional licence may be considered if a specialist signs the record."
    r["source_ids"] = [str(i) for i in range(10)]
    u = {
        i: {
            **u["A"],
            "source_id": i,
            "evidence_text": clause,
            "table_row": "Commercial",
            "text_sha256": sha256_bytes(clause.encode()),
            "explicit_section_references": [],
        }
        for i in r["source_ids"]
    }
    payload = build_payload(q, r, u, 10, PAIRED_MODE)
    body = build_request(payload, "qwen3.6:27b-q8_0", 32768)
    answer = proposal()
    answer["fitness"] = "no"
    answer["checks"] = [
        {
            "patient_sentence": 1,
            "guideline_clause": numbered_guideline(payload)[0][0]["clauses"][0]["clause"],
            "finding": "required_evidence_missing",
            "comment": "No specialist signature.",
        }
    ]
    with pytest.raises(ReviewOutputError, match="unconditional barrier"):
        parse_review(completed(answer), payload, body)


def test_service_restores_single_assessment_with_all_ten_originals(tmp_path, monkeypatch):
    q, r, u = inputs()
    q["query"] = "First. Second. Third. Fourth. Fifth."
    r["source_ids"] = [str(i) for i in range(10)]
    u = {i: {**u["A"], "source_id": i, "explicit_section_references": []} for i in r["source_ids"]}
    directory = tmp_path / "report"
    directory.mkdir()
    (directory / "index.html").write_text(
        '<script id="dataset" type="application/json">'
        + json.dumps({"queries": [q], "rankings": [r], "units": u})
        + "</script>"
    )
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 36864}}
    answer = proposal()
    answer["fitness"] = "no"
    answer["checks"] = [
        {
            "patient_sentence": 1,
            "guideline_clause": 1,
            "finding": "required_evidence_missing",
            "comment": "The cause-specific review is pending.",
        }
    ]
    calls = []

    def fake(endpoint, request):
        calls.append(request)
        return completed(answer)

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    try:
        job = service.submit(
            Condition(
                dataset="test",
                query_id="Q",
                method="hybrid",
                model="qwen3.5:4b-q4_K_M",
                top_k=10,
                evidence_mode=PAIRED_MODE,
            )
        )
        service.pool.submit(lambda: None).result(timeout=5)
        record = read(service.output / "records" / (job["id"] + ".json"))
        assert record["status"] == "completed"
        assert record["protocol"] == "sentence_paired_top10_screen_v5"
        assert record["model_calls"] == len(calls) == 1
        wire = json.loads(calls[0]["messages"][1]["content"])
        assert len(wire["guideline_evidence"]) == 10
        assert wire["patient_sentences"][4]["candidate_source_slots"] == [9, 10]
        assert record["result"]["fitness"] == "no"
        highlighted = []

        def pdf(path, source, unit, note, checks, reference):
            highlighted.extend(checks)
            return b"%PDF-test", {"highlighted": True}

        monkeypatch.setattr("tools.serve_retrieval_judgments.highlighted_pdf", pdf)
        with TestClient(create_app(service)) as client:
            route = "/api/reviews/" + job["id"] + "/evidence/1/file.pdf?check=1"
            assert client.get(route).status_code == 200
        assert (
            highlighted[0]["guideline_quote"].strip()
            == "Investigate the cause before deciding fitness."
        )
    finally:
        service.close()


def test_case_level_allocation_uses_actual_rankings_and_keeps_assessment_scope():
    q, r, u = inputs()
    q2 = {**q, "query_id": "Q2", "module": "hypertension"}
    r2 = {**r, "query_id": "Q2", "source_ids": ["B"]}
    case, ranked = case_observation(
        "CASE", {"Q": q, "Q2": q2}, {("Q", "hybrid"): r, ("Q2", "hybrid"): r2}, "hybrid"
    )
    payload = build_payload(case, ranked, u)
    assert payload["assessment_scope"] == ["blackout", "hypertension"]
    assert payload["retrieved_source_ids"] == ["A", "B"]
    assert "SECRET" not in json.dumps(payload)
    r2["status"] = "failed"
    with pytest.raises(ValueError, match="every requested module"):
        case_observation(
            "CASE", {"Q": q, "Q2": q2}, {("Q", "hybrid"): r, ("Q2", "hybrid"): r2}, "hybrid"
        )


def test_selected_review_moves_ahead_of_pending_batch_work_without_losing_jobs(tmp_path):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    methods = ["first", "batch-a", "batch-b", "selected"]
    (directory / "index.html").write_text(
        '<script id="dataset" type="application/json">'
        + json.dumps(
            {"queries": [q], "rankings": [{**r, "method": m} for m in methods], "units": u}
        )
        + "</script>"
    )
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 32768}}
    started, release = threading.Event(), threading.Event()
    order = []

    def execute(identity):
        with service.lock:
            record = service.jobs[identity]
            record["status"] = "running"
            method = record["condition"]["method"]
            order.append(method)
        if method == "first":
            started.set()
            assert release.wait(5)
        with service.lock:
            record["status"] = "completed"

    service.execute = execute
    try:

        def submit(method, priority=False):
            return service.submit(
                Condition(dataset="test", query_id="Q", method=method, model="qwen3.5:4b-q4_K_M"),
                priority=priority,
            )

        submit("first")
        assert started.wait(5)
        submit("batch-a")
        submit("batch-b")
        job = submit("selected", True)
        assert job["queue_position"] == 2
        assert job["active_review"]["condition"]["method"] == "first"
        release.set()
        service.pool.submit(lambda: None).result(timeout=5)
        assert order == ["first", "selected", "batch-a", "batch-b"]
    finally:
        release.set()
        service.close()


def test_service_recovers_pending_records_and_preserves_interrupted_snapshot(tmp_path, monkeypatch):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    (directory / "index.html").write_text(
        '<script id="dataset" type="application/json">'
        + json.dumps({"queries": [q], "rankings": [r], "units": u})
        + "</script>"
    )
    output = tmp_path / "runs"
    payload = build_payload(q, r, u)
    for identity, state, priority in [
        ("a" * 64, "running", "batch"),
        ("b" * 64, "queued", "selected"),
    ]:
        write_json(
            output / "records" / (identity + ".json"),
            {
                "id": identity,
                "status": state,
                "queue_priority": priority,
                "payload": payload,
                "protocol": "original_note_topk_review_v2",
                "submitted_at": "2026-11-11T00:00:00Z",
            },
        )
    order = []

    def execute(service, identity):
        with service.lock:
            order.append(identity)

    monkeypatch.setattr(ReviewService, "execute", execute)
    service = ReviewService(output, {"test": directory})
    try:
        service.pool.submit(lambda: None).result(timeout=5)
        assert order == ["b" * 64, "a" * 64]
        interrupted = list((output / "interrupted").glob("*.json"))
        assert len(interrupted) == 1
        assert read(interrupted[0])["status"] == "running"
    finally:
        service.close()


@pytest.mark.parametrize("error", ["patient", "slot", "partial", "context"])
def test_invalid_completion_not_accepted(error):
    q, r, u = inputs()
    p = build_payload(q, r, u)
    body = build_request(p, "qwen3.5:4b-q4_K_M", 32768)
    answer = proposal()
    if error == "patient":
        answer["checks"][0]["patient_paragraph"] = 2
    if error == "slot":
        answer["checks"][0]["source_slot"] = 2
    raw = completed(answer)
    if error == "partial":
        raw["done_reason"] = "length"
    if error == "context":
        raw["prompt_eval_count"] = 32768
    with pytest.raises(ValueError):
        parse_review(raw, p, body)


def test_accepted_review_has_exact_character_spans():
    q, r, u = inputs()
    p = build_payload(q, r, u)
    body = build_request(p, "qwen3.5:4b-q4_K_M", 32768)
    answer = parse_review(completed(proposal()), p, body)
    c = answer["checks"][0]
    assert c["source_id"] == "A"
    assert (
        p["nurse_note"][c["patient_span"]["start"] : c["patient_span"]["end"]] == c["patient_quote"]
    )
    assert answer["fitness"] == "undetermined"
    assert not answer["validation_warnings"]


def test_inconsistent_yes_is_flagged_not_silently_rewritten():
    q, r, u = inputs()
    p = build_payload(q, r, u)
    body = build_request(p, "qwen3.5:4b-q4_K_M", 32768)
    value = proposal()
    value.update(fitness="yes", outcome="meets_unconditional_standard")
    answer = parse_review(completed(value), p, body)
    assert answer["fitness"] == "yes"
    assert len(answer["validation_warnings"]) == 2


def test_api_queue_cache_offline_panel_and_origin_guard(tmp_path, monkeypatch):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    data = {"queries": [q], "rankings": [r], "units": u}
    html = (
        '<html><body><script id="dataset" type="application/json">'
        + json.dumps(data)
        + "</script></body></html>"
    )
    (directory / "index.html").write_text(html)
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 32768}}
    calls = []

    def fake(endpoint, body):
        calls.append(body)
        return completed(proposal())

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    c = Condition(dataset="test", query_id="Q", method="hybrid", model="qwen3.5:4b-q4_K_M")
    with TestClient(create_app(service)) as client:
        response = client.post(
            "/api/reviews", json=c.model_dump(), headers={"origin": "http://bad.example"}
        )
        assert response.status_code == 403
        job = client.post("/api/reviews", json=c.model_dump()).json()
        service.pool.shutdown(wait=True)
        record = client.get("/api/reviews/" + job["id"]).json()
        assert record["status"] == "completed"
        assert client.post("/api/reviews", json=c.model_dump()).json()["id"] == job["id"]
        assert len(calls) == 1
        assert "fitness-review-cache" in inject(html, "test", [record])
        assert client.get("/api/reviews/invalid").status_code == 400
        assert (
            client.get("/api/review-models").json()["service"]
            == "occupational-fitness-evidence-review"
        )


def test_presentation_changes_keep_saved_model_decision_visible(tmp_path, monkeypatch):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    (directory / "index.html").write_text(
        '<html><body><script id="dataset" type="application/json">'
        + json.dumps({"queries": [q], "rankings": [r], "units": u})
        + "</script></body></html>"
    )
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 32768}}
    monkeypatch.setattr(
        "occupational_fitness_rag.evaluation.retrieval_judgment.call_review",
        lambda *args: completed(proposal()),
    )
    c = Condition(dataset="test", query_id="Q", method="hybrid", model="qwen3.5:4b-q4_K_M")
    job = service.submit(c)
    service.pool.shutdown(wait=True)
    record = service.records()[0]
    service.implementation_identity = "A new UI and HTTP implementation"
    assert service.submit(c)["id"] == job["id"]
    page = inject("<body></body>", "test", [record], "another UI version")
    assert proposal()["explanation"] in page
    service.close()


def test_legacy_response_is_revalidated_without_recalling_model(tmp_path, monkeypatch):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    (directory / "index.html").write_text(
        '<html><body><script id="dataset" type="application/json">'
        + json.dumps({"queries": [q], "rankings": [r], "units": u})
        + "</script></body></html>"
    )
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 32768}}
    c = Condition(dataset="test", query_id="Q", method="hybrid", model="qwen3.5:4b-q4_K_M")
    payload = build_payload(q, r, u)
    request = build_request(payload, c.model, 32768)
    raw = completed(proposal())
    old = {
        "id": "a" * 64,
        "case_id": "CASE",
        "module": "blackout",
        "condition": c.model_dump(),
        "protocol": "original_note_topk_review_v2",
        "model_digest": "weights",
        "implementation_identity": "old UI",
        "payload": payload,
        "payload_sha256": digest(payload),
        "request": request,
        "raw_response": raw,
        "result": parse_review(raw, payload, request),
        "status": "completed",
    }
    source = service.output / "records" / (old["id"] + ".json")
    write_json(source, old)
    before = pin(source)
    calls = []
    monkeypatch.setattr(
        "occupational_fitness_rag.evaluation.retrieval_judgment.call_review",
        lambda *args: calls.append(args),
    )
    restored = service.submit(c)
    service.pool.shutdown(wait=True)
    assert restored["origin_record_id"] == old["id"]
    assert restored["result"]["explanation"] == proposal()["explanation"]
    assert not calls
    assert pin(source) == before
    service.close()


def make_service(tmp_path):
    q, r, u = inputs()
    directory = tmp_path / "report"
    directory.mkdir()
    (directory / "index.html").write_text(
        '<html><body><script id="dataset" type="application/json">'
        + json.dumps({"queries": [q], "rankings": [r], "units": u})
        + "</script></body></html>"
    )
    service = ReviewService(tmp_path / "runs", {"test": directory})
    service.models = {"qwen3.5:4b-q4_K_M": {"digest": "weights", "review_context": 32768}}
    condition = Condition(dataset="test", query_id="Q", method="hybrid", model="qwen3.5:4b-q4_K_M")
    return service, condition


def bad_patient_reference():
    value = proposal()
    value["checks"][0].update(patient_paragraph=0, applicability="established")
    return completed(value)


def test_decoder_contract_disallows_established_without_a_patient_paragraph():
    q, r, u = inputs()
    payload = build_payload(q, r, u)
    request = build_request(payload, "llama3:8b", 32768)
    branches = request["format"]["$defs"]["Check"]["anyOf"]
    for branch in branches:
        props = branch["properties"]
        value = props["applicability"]["enum"][0]
        assert props["patient_paragraph"]["minimum"] == (0 if value == "unresolved" else 1)
    with pytest.raises(ReviewOutputError) as exc:
        parse_review(bad_patient_reference(), payload, request)
    assert exc.value.code == "missing_patient_reference"


def test_one_reference_repair_keeps_the_exact_note_evidence_and_model(tmp_path, monkeypatch):
    service, condition = make_service(tmp_path)
    calls = []

    def fake(endpoint, request):
        calls.append(request)
        return bad_patient_reference() if len(calls) == 1 else completed(proposal())

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    try:
        job = service.submit(condition)
        service.pool.submit(lambda: None).result(timeout=5)
        record = read(service.output / "records" / (job["id"] + ".json"))
        assert record["status"] == "completed"
        assert record["model_calls"] == 2
        assert [a["status"] for a in record["attempts"]] == ["rejected", "accepted"]
        assert calls[0]["messages"][1] == calls[1]["messages"][1]
        assert calls[0]["model"] == calls[1]["model"]
        assert calls[0]["format"] == calls[1]["format"]
        assert "Validation repair" in calls[1]["messages"][0]["content"]
        assert record["attempts"][0]["raw_response"] == bad_patient_reference()
    finally:
        service.close()


def test_repair_is_bounded_and_manual_retry_retains_the_failed_observation(tmp_path, monkeypatch):
    service, condition = make_service(tmp_path)
    calls = []

    def fake(endpoint, request):
        calls.append(request)
        return bad_patient_reference() if len(calls) <= 2 else completed(proposal())

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    try:
        job = service.submit(condition)
        service.pool.submit(lambda: None).result(timeout=5)
        failed = service.output / "records" / (job["id"] + ".json")
        before = pin(failed)
        assert read(failed)["status"] == "failed"
        assert len(calls) == 2
        assert service.submit(condition)["id"] == job["id"]
        retried = service.retry(job["id"])
        service.pool.submit(lambda: None).result(timeout=5)
        fresh = read(service.output / "records" / (retried["id"] + ".json"))
        assert fresh["status"] == "completed"
        assert fresh["retry_of"] == job["id"]
        assert retried["id"] != job["id"]
        assert pin(failed) == before
        assert service.submit(condition)["id"] == retried["id"]
        assert len(calls) == 3
    finally:
        service.close()


def test_partial_completion_is_not_repaired_or_accepted(tmp_path, monkeypatch):
    service, condition = make_service(tmp_path)
    calls = []

    def fake(endpoint, request):
        calls.append(request)
        return {**completed(proposal()), "done_reason": "length"}

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    try:
        job = service.submit(condition)
        service.pool.submit(lambda: None).result(timeout=5)
        record = read(service.output / "records" / (job["id"] + ".json"))
        assert record["status"] == "failed"
        assert not record.get("result")
        assert len(calls) == 1
    finally:
        service.close()


def test_retry_api_preserves_origin_guard_and_returns_new_record(tmp_path, monkeypatch):
    service, condition = make_service(tmp_path)
    calls = []

    def fake(endpoint, request):
        calls.append(request)
        return bad_patient_reference() if len(calls) <= 2 else completed(proposal())

    monkeypatch.setattr("occupational_fitness_rag.evaluation.retrieval_judgment.call_review", fake)
    with TestClient(create_app(service)) as client:
        job = client.post("/api/reviews", json=condition.model_dump()).json()
        service.pool.submit(lambda: None).result(timeout=5)
        path = "/api/reviews/" + job["id"] + "/retry"
        assert client.post(path, headers={"origin": "https://bad.example"}).status_code == 403
        response = client.post(path)
        assert response.status_code == 200
        service.pool.submit(lambda: None).result(timeout=5)
        retried = client.get("/api/reviews/" + response.json()["id"]).json()
        assert retried["status"] == "completed"
        assert retried["retry_of"] == job["id"]
        assert client.get("/api/reviews/" + job["id"]).json()["status"] == "failed"

from occupational_fitness_rag.evaluation.retrieval_judgment import (
    PAIRED_MODE,
    ReviewOutputError,
    build_payload,
    build_request,
    case_observation,
    parse_review,
    numbered_guideline,
    patient_paragraphs,
    reference_audit,
)


