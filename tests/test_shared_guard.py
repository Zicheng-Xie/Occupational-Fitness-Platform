import pytest

from occupational_fitness_rag.evaluation import shared_guard as g
from tools import run_aftd100_shared_guard as runner
from tools.score_aftd100_shared_guard import ensure_finished


def atom(field="v", op=">", value=40, unit="dB"):
    return {"field": field, "operator": op, "value": value, "unit": unit}


@pytest.mark.parametrize(
    "value,op,expected", [(40, ">", False), (40, ">=", True), (50, "<", False), (39, "<", True)]
)
def test_exact_boundary(value, op, expected):
    assert g.truth(atom(op=op), {"v": {"value": value, "unit": "dB"}}) is expected


def test_kleene_and_units_and_boolean_types():
    facts = {"v": {"value": 50, "unit": "dB"}}
    assert g.truth({"any": [atom(), atom("missing")]}, facts) is True
    assert g.truth({"all": [atom(op="<"), atom("missing")]}, facts) is False
    assert g.truth({"all": [atom(), atom("missing")]}, facts) is None
    assert g.truth(atom(unit="mmHg"), facts) is None
    assert g.truth(atom(op="==", value=True), {"v": {"value": 1}}) is None
    assert g.truth(atom(), {"v": {"value": None, "status": "conflicting"}}) is None


def test_snellen_and_single_pressure_not_persistent():
    assert (
        g.truth(atom(op="worse_than_snellen", value="6/9", unit=None), {"v": {"value": "6/12"}})
        is True
    )
    assert (
        g.truth(
            atom("persistent_bp", value=170, unit="mmHg"),
            {"observed_bp": {"value": 178, "unit": "mmHg"}},
        )
        is None
    )


def test_source_duration_conversion():
    note = "The last severe hypoglycaemic event was 16 days ago."
    p = {
        "field": "diabetes.severe_hypoglycaemic_event.weeks_since_last",
        "value": 2.29,
        "quote": note,
    }
    assert g.normalise_duration(p, note)["value"] == 16 / 7
    assert p["value"] == 2.29


def test_shared_facts_dedup_whitelist_negation_and_uncertainty():
    field = "cardiovascular.hypertension.antihypertensive_therapy"
    specs = {field: {"type": "boolean"}}
    text = "The patient is not taking antihypertensive medication."
    audit = {"proposals": [{"field": field, "value": False, "quote": text}], "decision": "SECRET"}
    result = g.shared_facts(text, specs, ["hypertension"], [audit, audit])
    assert "SECRET" not in str(result)
    assert len(result["facts"]) == 1 and result["facts"][0]["value"] is False
    future = "Antihypertensive therapy is planned."
    audit["proposals"][0].update(value=True, quote=future)
    assert not g.shared_facts(future, specs, ["hypertension"], [audit])["facts"]
    family = "The father is treated with antihypertensive therapy."
    audit["proposals"][0]["quote"] = family
    assert not g.shared_facts(family, specs, ["hypertension"], [audit])["facts"]


def payload():
    return {
        "assessment_scope": ["hearing"],
        "patient_fact_observations": [{"fact_id": "F1", "field": "v", "value": 50, "unit": "dB"}],
        "condition_contracts": [
            {
                "contract_id": "r",
                "module": "hearing",
                "role": "conditional_prerequisites",
                "condition": atom(op="<"),
                "gate": None,
                "bindings": [],
            }
        ],
    }


def proposal():
    return {
        "checks": [
            {
                "contract_id": "r",
                "condition_truth": "true",
                "finding": "conditional_qualified",
                "applicability": "established",
            }
        ],
        "modules": [{"module": "hearing", "pathway": "conditional"}],
        "fitness": "yes",
        "outcome": "may_meet_conditional_standard",
    }


def test_contradiction_and_no_target_label_in_feedback():
    result = g.validate(proposal(), payload())
    assert result["violations"][0]["code"] == "predicate_contradiction"
    feedback = g.correction_feedback(result)
    assert "fitness" not in feedback and "reference" not in feedback


def test_correct_control_and_partial_index_not_missing():
    p = payload()
    p["patient_fact_observations"][0]["value"] = 30
    assert not g.validate(proposal(), p)["violations"]
    p["patient_fact_observations"] = []
    report = g.validate(proposal(), p)
    assert not report["violations"]
    assert report["warnings"][0]["code"] == "partial_index_cannot_verify_predicate"


def test_unknown_permission_and_cross_module():
    review = proposal()
    review["checks"][0]["condition_truth"] = "unknown"
    review["modules"].append({"module": "diabetes", "pathway": "restricted"})
    codes = {v["code"] for v in g.validate(review, payload())["violations"]}
    assert "finding_requires_established_true_condition" in codes
    assert "positive_aggregate_with_unresolved_or_restricted_module" in codes


def test_exclusion_is_not_all_pathway_restriction():
    p = payload()
    p["condition_contracts"][0]["role"] = "unconditional_exclusion"
    r = proposal()
    r["checks"][0]["finding"] = "current_restriction"
    assert any(
        v["code"] == "clause_role_does_not_establish_all_pathway_restriction"
        for v in g.validate(r, p)["violations"]
    )


def test_triggered_exclusion_cannot_be_called_satisfied():
    p = payload()
    p["condition_contracts"][0]["role"] = "unconditional_exclusion"
    p["condition_contracts"][0]["condition"] = atom(op=">")
    r = proposal()
    r["checks"][0]["finding"] = "unconditional_satisfied"
    assert any(
        v["code"] == "satisfied_finding_contradicts_triggered_exclusion"
        for v in g.validate(r, p)["violations"]
    )


def test_false_exclusion_is_not_established():
    p = payload()
    p["condition_contracts"][0]["role"] = "unconditional_exclusion"
    r = proposal()
    r["checks"][0].update(finding="unconditional_excluded", condition_truth="false")
    assert any(
        v["code"] == "exclusion_requires_established_true_predicate"
        for v in g.validate(r, p)["violations"]
    )


def test_permission_exemption_has_distinct_finding_without_clearing_other_module():
    p = payload()
    p["condition_contracts"][0]["role"] = "permission_condition"
    p["patient_fact_observations"] = []  # Unindexed is not missing or false.
    r = proposal()
    r["checks"][0]["finding"] = "permission_established"
    r["modules"] = [
        {"module": "hearing", "pathway": "unconditional"},
        {"module": "vision", "pathway": "unresolved"},
    ]
    r.update(fitness="undetermined", outcome="insufficient_information")
    report = g.validate(r, p)
    assert not report["violations"] and report["warnings"]
    r["checks"][0]["finding"] = "conditional_qualified"
    assert any(
        v["code"] == "conditional_permission_requires_conditional_clause"
        for v in g.validate(r, p)["violations"]
    )


@pytest.mark.parametrize(
    "truth,applicability", [("false", "established"), ("unknown", "unresolved")]
)
def test_permission_not_established_by_unknown_or_false(truth, applicability):
    p = payload()
    p["condition_contracts"][0]["role"] = "permission_condition"
    r = proposal()
    r["checks"][0].update(
        finding="permission_established", condition_truth=truth, applicability=applicability
    )
    assert any(
        v["code"] == "finding_requires_established_true_condition"
        for v in g.validate(r, p)["violations"]
    )


def test_permission_cannot_be_claimed_from_conditional_clause():
    r = proposal()
    r["checks"][0]["finding"] = "permission_established"
    assert any(
        v["code"] == "permission_requires_permission_or_exemption_clause"
        for v in g.validate(r, payload())["violations"]
    )


def test_runtime_role_check_also_rejects_response_that_ignores_decoder_schema():
    r = proposal()
    r["checks"][0]["finding"] = "further_assessment_required"
    assert any(
        v["code"] == "finding_not_supported_by_clause_role"
        for v in g.validate(r, payload())["violations"]
    )


def test_no_established_patient_claim_with_absent_paragraph(monkeypatch):
    import json

    p = payload()
    p.update(nurse_note="Original patient paragraph.", guideline_evidence=[{"source_slot": 1}])
    p["condition_contracts"][0]["bindings"] = [{"source_slot": 1}]
    r = proposal()
    r["checks"][0].update(
        source_slot=1, patient_paragraph=0, fact_ids=[], comment="Source based check."
    )
    r.update(explanation="Complete provisional explanation.", missing_information=[])
    raw = {"message": {"content": json.dumps(r)}}
    monkeypatch.setattr(g.judge, "validate_completion", lambda *a: None)
    with pytest.raises(ValueError, match="real patient paragraph"):
        g.parse(raw, p, {})
    r["checks"][0].update(
        applicability="unresolved", condition_truth="unknown", finding="information_missing"
    )
    raw["message"]["content"] = json.dumps(r)
    assert g.parse(raw, p, {})["checks"][0]["patient_paragraph"] == 0


def test_bound_schema_restricts_roles_without_choosing_condition_truth_or_fitness():
    p = payload()
    p.update(nurse_note="A complete original note.", guideline_evidence=[{"source_slot": 1}])
    p["condition_contracts"].append({"contract_id": "exemption", "role": "permission_condition"})
    schema = g.output_schema(p)
    branches = schema["$defs"]["Check"]["anyOf"]
    permission = next(
        b for b in branches if b["properties"]["contract_id"]["enum"] == ["exemption"]
    )
    conditional = next(b for b in branches if b["properties"]["contract_id"]["enum"] == ["r"])
    assert "permission_established" in permission["properties"]["finding"]["enum"]
    assert "conditional_qualified" not in permission["properties"]["finding"]["enum"]
    assert "conditional_qualified" in conditional["properties"]["finding"]["enum"]
    assert "permission_established" not in conditional["properties"]["finding"]["enum"]
    assert permission["properties"]["condition_truth"]["enum"] == ["true", "false", "unknown"]
    assert schema["properties"]["fitness"]["enum"] == ["yes", "no", "undetermined"]


@pytest.mark.parametrize(
    "provoking,unlikely,expected",
    [
        (True, False, True),
        (False, True, True),
        (False, False, False),
        (None, True, True),
        (None, False, None),
    ],
)
def test_vasovagal_source_or_is_not_legacy_and(provoking, unlikely, expected):
    rule = {"rule_id": "BLK-COM-VASOVAGAL-EXCEPTION-001", "condition": {"legacy": "unchanged"}}
    facts = {
        "blackout.diagnosis": {"value": "vasovagal_syncope"},
        "blackout.provoking_factor_well_defined": {"value": provoking},
        "blackout.recurrence_while_driving_unlikely": {"value": unlikely},
    }
    assert g.truth(g.source_condition(rule), facts) is expected
    assert rule["condition"] == {"legacy": "unchanged"}


def test_anchor_requires_complete_text():
    rule = {
        "rule_id": "HEAR-COM-UNCONDITIONAL-001",
        "module": "hearing",
        "source_ids": ["s"],
        "condition": atom(),
    }
    p = {
        "assessment_scope": ["hearing"],
        "guideline_evidence": [
            {"source_slot": 1, "source_text": "exact clause", "text_sha256": "a"}
        ],
    }
    cat = {"units": [{"source_id": "s", "evidence_text": "exact\nclause"}]}
    bound, gaps = g.bind_contracts(p, [rule], cat)
    assert len(bound) == 1 and not gaps
    p["guideline_evidence"][0]["source_text"] = "exact"
    assert not g.bind_contracts(p, [rule], cat)[0]


def test_no_correction_if_no_violation_and_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    p = payload()
    p["patient_fact_observations"][0]["value"] = 30
    runner.save(tmp_path / "inputs/x/payload.json", p)
    monkeypatch.setattr(g, "build_request", lambda *a, **k: {})
    calls = []

    def fake(*args, **kwargs):
        calls.append(args)
        return {"result": proposal()}

    monkeypatch.setattr(runner, "infer_call", fake)
    item = {
        "case_id": "x",
        "input_sha256": runner.pin(tmp_path / "inputs/x/payload.json"),
        "request_sha256": {"m": runner.legacy.digest({})},
    }
    assert not runner.assess_case(item, {"id": "m", "model": "m"})["correction_requested"]
    runner.assess_case(item, {"id": "m", "model": "m"})
    assert len(calls) == 1


def test_preserve_immutable_and_score_gate(tmp_path, monkeypatch):
    path = tmp_path / "a.json"
    runner.immutable(path, {"a": 1})
    with pytest.raises(AssertionError):
        runner.immutable(path, {"a": 2})
    monkeypatch.setattr(runner, "OUT", tmp_path)
    with pytest.raises(AssertionError):
        ensure_finished({"models": []})


def test_reference_symlink_guard_in_subprocess(tmp_path):
    import subprocess
    import sys

    ref = tmp_path / "reference"
    ref.mkdir()
    (ref / "x").write_text("private")
    alias = tmp_path / "alias"
    alias.symlink_to(ref / "x")
    code = (
        "from tools.run_aftd100_shared_guard import protect; from pathlib import Path; protect(); Path(%r).read_text()"
        % str(alias)
    )
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert p.returncode and "PermissionError" in p.stderr and "private" not in p.stdout


def test_pause_blocks_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    monkeypatch.setattr(runner.legacy, "OUT", tmp_path)
    runner.configure()
    (tmp_path / "pause.request").write_text("pause")
    with pytest.raises(runner.legacy.PauseRequested):
        runner.legacy.check_pause()


def test_one_logic_correction_only_and_remaining_flags_preserved(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    monkeypatch.setattr(runner.legacy, "OUT", tmp_path)
    p = payload()
    runner.save(tmp_path / "inputs/x/payload.json", p)
    monkeypatch.setattr(g, "build_request", lambda *a, **k: {})
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return {"result": proposal()}

    monkeypatch.setattr(runner, "infer_call", fake)
    item = {
        "case_id": "x",
        "input_sha256": runner.pin(tmp_path / "inputs/x/payload.json"),
        "request_sha256": {"m": runner.legacy.digest({})},
    }
    result = runner.assess_case(item, {"id": "m", "model": "m"})
    assert len(calls) == 2 and result["status"] == "requires_review"
    assert result["result"]["fitness"] == "yes"  # Preserve, never remap the proposal.
    assert result["constraint_checks"]["violations"]


def test_transport_retries_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "build_request", lambda *a, **k: {"cap": k.get("cap", 3072)})
    monkeypatch.setattr(runner.legacy, "require_single_model", lambda m: None)
    calls = []

    def failing(*a):
        calls.append(a)
        raise ConnectionError("offline")

    monkeypatch.setattr(runner.legacy.judge, "call_review", failing)
    model = {"model": "m", "digest": "d"}
    record = runner.infer_call({}, model, tmp_path / "call.json")
    assert len(calls) == 2 and record["status"] == "failed"
    assert "result" not in record
    runner.infer_call({}, model, tmp_path / "call.json")
    assert len(calls) == 2


def test_both_models_have_identical_wire_content_and_no_truncation():
    p = payload()
    p.update(
        nurse_note="Original patient paragraph.\n\nSecond complete paragraph.",
        guideline_evidence=[
            {"source_slot": 1, "source_text": "Complete original guideline clause."}
        ],
    )
    p["patient_fact_observations"][0]["spans"] = [{"start": 0, "end": 27}]
    old = g.TOKEN_COUNTER
    try:
        g.TOKEN_COUNTER = lambda text: len(text.encode()) // 2
        a, b = [g.build_request(p, m) for m in ("qwen3.6:27b-q8_0", "qwen3.8:27b-q4_K_M")]
        assert a["messages"] == b["messages"] and a["format"] == b["format"]
        import json

        wire = json.loads(a["messages"][1]["content"])
        assert "".join(x["text"] for x in wire["nurse_note_paragraphs"]) == p["nurse_note"]
        assert wire["guideline_evidence"] == p["guideline_evidence"]
        g.TOKEN_COUNTER = lambda text: 40000
        with pytest.raises(ValueError, match="Context budget blocked"):
            g.build_request(p, "qwen3.6:27b-q8_0")
    finally:
        g.TOKEN_COUNTER = old
