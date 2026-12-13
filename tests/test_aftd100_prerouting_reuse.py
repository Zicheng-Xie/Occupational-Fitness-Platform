"""Historical control compatibility and denial of controls inside inference."""

import subprocess
import sys
from copy import deepcopy

import pytest

from tools import run_aftd100_prerouting_reuse as reuse


def test_historical_control_matches_full_request_and_rejects_changed_note():
    exp = reuse.exp
    manifest = exp.read(reuse.PREVIOUS / "manifest.json")
    model = manifest["models"][0]
    item = manifest["inputs"][0]
    units = {u["source_id"]: u for u in exp.read(exp.CORPUS)["units"]}
    payload = exp.original_payload(item, 10, units)
    record = exp.read(reuse.historical_record(model["id"], 10, item["case_id"]))
    reuse.verify_control(record, payload, model, manifest)
    changed = deepcopy(payload)
    changed["nurse_note"] += " altered"
    with pytest.raises(AssertionError, match="patient or evidence"):
        reuse.verify_control(record, changed, model, manifest)


def test_treatment_worker_cannot_read_historical_prediction(tmp_path):
    fake = tmp_path / "baseline.json"
    fake.write_text("{}")
    script = """
from pathlib import Path
from tools import run_aftd100_prerouting_reuse as reuse
from tools import run_aftd100_prerouting_paired as exp
exp.ROOT=Path(__import__('sys').argv[1])
reuse.protect()
for name in ('baseline.json','full_top10.json','assessment.json'):
    try: (exp.ROOT/'outputs'/name).read_bytes()
    except PermissionError: continue
    raise AssertionError('Historical prediction not blocked')
print('blocked')
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)],
        cwd=reuse.exp.ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "blocked" in result.stdout
