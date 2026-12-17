"""Critical-path checks: new data identity, answer isolation and deferred scoring."""

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from tools import run_fresh100_q35_screened_d2 as exp
from tools import score_fresh100_q35_screened_d2 as scorer


def test_new_cohort_is_balanced_distinct_and_numerically_consistent():
    rows = [json.loads(s) for s in (exp.DATA / "cases.jsonl").read_text().splitlines()]
    inv = exp.read(exp.DATA / "input_inventory.json")
    old = exp.ROOT / "data/cases/aftd_guideline_100_20261202"
    assert len(rows) == len(inv) == 100
    assert Counter(len(r["modules"]) for r in rows) == Counter({1: 50, 2: 50})
    assert Counter(m for r in rows for m in r["modules"]) == Counter(
        {m: 30 for m in ["vision", "hearing", "hypertension", "blackout", "diabetes"]}
    )
    pairs = Counter(tuple(r["modules"]) for r in rows if len(r["modules"]) == 2)
    assert len(pairs) == 10 and set(pairs.values()) == {5}
    assert {i["case_id"] for i in inv}.isdisjoint(
        p.stem for p in (old / "inputs/notes").glob("*.txt")
    )
    oldhashes = {exp.pin(p) for p in (old / "inputs/notes").glob("*.txt")}
    assert {i["sha256"] for i in inv}.isdisjoint(oldhashes)
    assert (
        exp.NOTES.parent == (old / "inputs/notes").parent
        and exp.REFERENCE.parent == (old / "reference").parent
    )

    def values(v):
        if isinstance(v, (float, int)):
            return [v]
        return [n for x in v for n in values(x)]

    for r, i in zip(rows, inv, strict=True):
        assert r["case_id"] == i["case_id"] and exp.pin(exp.ROOT / i["input"]) == i["sha256"]
        assert len(r["qualitative_findings"]) == len(r["quantitative_findings"]) == 4
        assert all(not re.search(r"\d", v["text"]) for v in r["qualitative_findings"])
        assert not re.search(
            r"\b(fit|unfit|fitness|passed|failed|eligible|insufficient information)\b|适任|信息不足",
            r["text"],
            re.I,
        )
        for v in r["quantitative_findings"]:
            ns = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v["text"])]
            assert all(any(abs(n - x) < 1e-7 for x in ns) for n in values(v["value"]))


def test_guard_blocks_new_reference_prefix_old_records_and_symlink(tmp_path):
    code = """
import sys
from pathlib import Path
from tools import run_fresh100_q35_screened_d2 as e
r=Path(sys.argv[1]);e.ROOT=r;e.DATA=r/'data/cases/new';e.OUT=r/'outputs/new'
e.NOTES=r/'data/cases/old/inputs/notes_new';e.REFERENCE=r/'data/cases/old/reference_new'
files=[e.NOTES/'CASE-A.txt',e.REFERENCE/'answer_key.json',r/'outputs/old/records/CASE-A/raw.json']
for f in files:f.parent.mkdir(parents=True,exist_ok=True);f.write_text('{}')
a=e.OUT/'inputs/alias.json';a.parent.mkdir(parents=True);a.symlink_to(files[1])
e.protect();assert files[0].read_text()=='{}'
for f in files[1:]+[a]:
 try:f.read_text()
 except PermissionError:continue
 raise AssertionError(str(f))
"""
    p = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


def test_scorer_requires_all_terminal_records_before_any_reference_open(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "OUT", tmp_path / "outputs")
    monkeypatch.setattr(exp, "DATA", tmp_path / "data")
    monkeypatch.setattr(exp, "sources", lambda: {})
    exp.save(exp.DATA / "input_inventory.json", [])
    exp.save(exp.OUT / "inference_complete.json", {"cases": 100, "labels_opened": False})
    notes = tmp_path / "notes"
    notes.mkdir()
    inputs = []
    for i in range(100):
        p = notes / f"{i}.txt"
        p.write_text("synthetic")
        inputs.append({"case_id": str(i), "input": str(p), "sha256": exp.pin(p)})
        if i < 99:
            exp.save(
                exp.OUT / "records" / str(i) / "final.json",
                {"labels_opened": False, "status": "retained"},
            )
    m = {
        "sources": {},
        "input_inventory_sha256": exp.pin(exp.DATA / "input_inventory.json"),
        "inputs": inputs,
    }
    exp.save(exp.OUT / "manifest.json", m)
    original = exp.read

    def checked(path):
        assert not Path(path).is_relative_to(exp.REFERENCE), "Premature reference access"
        return original(path)

    monkeypatch.setattr(exp, "read", checked)
    with pytest.raises(FileNotFoundError):
        scorer.score()
