import subprocess
import sys
from pathlib import Path

import pytest

from occupational_fitness_rag.evaluation import clinical_review_support as s
from tools import run_aftd100_q36_accuracy as exp
from tools.score_aftd100_q36_accuracy import ensure_finished


@pytest.mark.parametrize(
    "line,values",
    [
        ("Right-ear unaided thresholds at0.5/1/2/3 kHz were45/50/50/55 dB HL.", ["50"]),
        (
            "Unaided thresholds at0.5,1,2 and3 kHz are right55,60,65,65 dB HL and left60,65,65,70 dB HL.",
            ["245/4", "65"],
        ),
        (
            "Current testing of the right ear at0.5,1,2,and3 kHz records unaided thresholds60,60,65,70 dB HL and aided thresholds45,45,50,55 dB HL.",
            ["255/4", "195/4"],
        ),
        (
            "With the usual aids, thresholds at0.5,1,2 and3 kHz are right40,45,45,50 dB HL and left45,45,50,50 dB HL.",
            ["45", "95/2"],
        ),
    ],
)
def test_explicit_hearing_vectors(line, values):
    # Whitespace in ordinary narrative is significant to the vector parser.
    line = (
        line.replace("at0", "at 0")
        .replace("were45", "were 45")
        .replace("right55", "right 55")
        .replace("left60", "left 60")
        .replace("right40", "right 40")
        .replace("left45", "left 45")
        .replace("thresholds60", "thresholds 60")
        .replace("thresholds45", "thresholds 45")
    )
    from fractions import Fraction

    assert [
        str(sum(Fraction(v) for v in r["values_db"]) / 4) for r in s.ear_vectors(line)
    ] == values


def fixture(note, module="vision"):
    text = "A person is excluded if acuity is worse than6/9 in the better eye or worse than6/18 in either eye."
    if module == "blackout":
        text = "A person should not drive for5 years following a single blackout; a conditional licence may be considered after at least5 years."
    text = text.replace("than6", "than 6").replace("for5", "for 5").replace("least5", "least 5")
    sid = "AFTD2022-VIS-COM-002" if module == "vision" else "AFTD2022-BLK-COM-004"
    return (
        {
            "case_id": "test",
            "assessment_scope": [module],
            "nurse_note": note,
            "guideline_evidence": [{"source_slot": 1, "source_text": text, "text_sha256": "test"}],
        },
        {"units": [{"source_id": sid, "condition": module, "evidence_text": text}]},
    )


def test_snellen_equal_boundary_and_full_literal_binding():
    note = "Assessment date: 02 December 2026\n1. Vision\n- Right eye acuity6/12, left eye acuity6/18.\n".replace(
        "acuity6", "acuity 6"
    )
    p, c = fixture(note)
    result = s.arithmetic_support(p, c)
    n = {q["quantity_id"]: q for q in result["note_quantities"]}
    g = {q["quantity_id"]: q for q in result["guide_quantities"]}
    relation = next(
        r
        for r in result["comparisons"]
        if n[r["note_quantity_id"]]["literal"] == "6/12"
        and g[r["guide_quantity_id"]]["literal"] == "6/18"
    )
    assert relation["observed_gt"] is True and relation["observed_lt"] is False
    equal = next(
        r
        for r in result["comparisons"]
        if n[r["note_quantity_id"]]["literal"] == g[r["guide_quantity_id"]]["literal"] == "6/18"
    )
    assert equal["observed_eq"] is True and equal["observed_lt"] is False
    for q in n.values():
        assert note[q["note_start"] : q["note_end"]] == q["note_quote"]
    for q in g.values():
        assert p["guideline_evidence"][0]["source_text"][q["start"] : q["end"]] == q["quote"]


def test_interval_crossing_keeps_unknown_and_uses_stated_assessment_date():
    note = "Assessment date: 02 December 2026\n5. Blackout\n- The last collapse was between 4.8 and 5.2 years before assessment.\n"
    p, c = fixture(note, "blackout")
    out = s.augment(p, c)
    assert out["assessment_as_of"] == "2026-12-02"
    assert any(
        r.get("crosses_boundary") and r["all_values_ge"] is None
        for r in out["arithmetic_support"]["comparisons"]
    )
    assert out["nurse_note"] == note and out["guideline_evidence"] == p["guideline_evidence"]


def test_unseen_source_does_not_supply_threshold():
    p, c = fixture("1. Vision\nRight eye acuity 6/12.")
    p["guideline_evidence"][0]["source_text"] = "Only a partial unrelated passage."
    assert not s.arithmetic_support(p, c)["comparisons"]


def test_absent_aided_test_does_not_erase_unaided_values_or_invent_aided_values():
    line = "Unaided thresholds at 0.5, 1, 2 and 3 kHz are right 45, 50, 55, 55 dB HL and left 50, 55, 55, 60 dB HL; no aided thresholds are supplied."
    vectors = s.ear_vectors(line)
    assert len(vectors) == 2 and all(v["state"] == "unaided" for v in vectors)


def test_single_ear_does_not_establish_better_ear():
    note = "2. Hearing\nRight-ear unaided thresholds at 0.5/1/2/3 kHz were 45/50/50/55 dB HL."
    p, _ = fixture(note, "vision")
    result = s.arithmetic_support(p, {"units": []})
    assert len(result["note_quantities"]) == 1
    assert result["note_quantities"][0]["ear"] == "right"


def test_answer_after_evidence_without_forcing_a_fitness_label():
    p, _ = fixture("1. Vision\nComplete patient text.")
    r = s.build_request(p, "qwen3.6:27b-q8_0", lambda text: 100)
    assert list(r["format"]["properties"])[-2:] == ["outcome", "fitness"]
    assert list(r["format"]["properties"])[1] == "explanation"
    assert r["format"]["properties"]["fitness"]["enum"] == ["yes", "no", "undetermined"]
    assert r["options"]["num_ctx"] == 36864 and r["think"] is False
    with pytest.raises(ValueError, match="Context budget blocked"):
        s.build_request(p, "qwen3.6:27b-q8_0", lambda text: 40000)


def test_budget_persists_between_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    exp.save(tmp_path / "manifest.json", {"budget": {"max_api_calls": 1, "max_model_seconds": 100}})
    exp.budget_before_call()
    with pytest.raises(exp.BudgetExhausted):
        exp.budget_before_call()
    assert exp.read(tmp_path / "budget.json")["api_calls"] == 1


def test_one_failed_case_does_not_abort_the_100_case_evaluation(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    monkeypatch.setattr(exp.legacy, "OUT", tmp_path)
    monkeypatch.setattr(exp, "configure", lambda: None)
    monkeypatch.setattr(exp, "protect", lambda: None)
    monkeypatch.setattr(exp, "hashes", lambda: {})
    monkeypatch.setattr(exp.support, "build_request", lambda *args, **kwargs: {})
    original = Path.read_bytes
    forbidden = {
        exp.legacy.DATA / "reference/answer_key.json",
        exp.m1.OUT / "results.json",
        exp.m1.OUT / "records/CASE-A3D9F568/prerouted.json",
    }

    def bounded_read(p):
        if p in forbidden:
            raise PermissionError()
        return original(p)

    monkeypatch.setattr(Path, "read_bytes", bounded_read)
    jobs = []
    for i in range(100):
        cid = f"case{i}"
        p = tmp_path / "inputs" / cid / "input.json"
        exp.save(p, {"case_id": cid})
        jobs.append(
            {"case_id": cid, "input_sha256": exp.pin(p), "a_request_sha256": exp.legacy.digest({})}
        )
    exp.save(tmp_path / "tokenizer.json", {})
    exp.save(
        tmp_path / "manifest.json",
        {
            "sources": {},
            "tokenizer_sha256": exp.pin(tmp_path / "tokenizer.json"),
            "runtime": {},
            "inputs": jobs,
        },
    )
    monkeypatch.setattr(
        exp.legacy,
        "api",
        lambda path: (
            {}
            if path == "/api/version"
            else {"models": [{"name": exp.MODEL, "digest": exp.MODEL_DIGEST}]}
        ),
    )
    calls = []

    def fake(payload, path, audit=False):
        calls.append(payload["case_id"])
        return (
            {"status": "failed", "result": None}
            if len(calls) == 1
            else {"status": "completed", "result": {"fitness": "yes"}}
        )

    monkeypatch.setattr(exp, "call", fake)
    exp.infer("a")
    assert len(calls) == 100
    assert exp.read(tmp_path / "records/a/case0/final.json")["status"] == "failed"
    assert exp.read(tmp_path / "records/a/case99/final.json")["status"] == "completed"
    ensure_finished("a", exp.read(tmp_path / "manifest.json"))


def test_no_gold_or_historical_predictions_in_worker_even_via_symlink(tmp_path):
    ref = tmp_path / "reference"
    ref.mkdir()
    (ref / "secret").write_text("hidden")
    alias = tmp_path / "alias"
    alias.symlink_to(ref / "secret")
    code = (
        "from tools.run_aftd100_q36_accuracy import protect;from pathlib import Path;protect();Path(%r).read_text()"
        % str(alias)
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode and "PermissionError" in r.stderr and "hidden" not in r.stdout


def test_no_scoring_before_completion(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path)
    with pytest.raises(AssertionError):
        ensure_finished("a", {"inputs": []})
