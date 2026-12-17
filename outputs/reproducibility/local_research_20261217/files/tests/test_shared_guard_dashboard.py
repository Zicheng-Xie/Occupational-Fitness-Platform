import json

from tools import aftd100_shared_guard_dashboard as dashboard


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def test_dead_worker_is_not_shown_running(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "OUT", tmp_path)
    write(tmp_path / "progress.json", {"status": "running", "pid": 123})

    def missing(*args):
        raise ProcessLookupError()

    monkeypatch.setattr(dashboard.os, "kill", missing)
    snap = dashboard.snapshot()
    assert snap["progress"]["status"] == "worker_stopped"
    assert snap["progress"]["recorded_status"] == "running"
    assert snap["worker_pid_alive"] is False


def test_pilot_halt_exposes_case_and_actual_check_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "OUT", tmp_path)
    cid, mid = "CASE-12345678", "q36_q8"
    write(
        tmp_path / "manifest.json",
        {
            "protocol": "test",
            "models": [{"id": mid}],
            "inputs": [
                {
                    "case_id": cid,
                    "modules": ["blackout"],
                    "fact_count": 0,
                    "contract_count": 1,
                    "evidence_gap_count": 0,
                }
            ],
        },
    )
    write(tmp_path / "progress.json", {"status": "pilot_requires_review"})
    write(tmp_path / "pilot_failure.json", {"model": mid, "case_id": cid})
    write(
        tmp_path / "records" / mid / cid / "final.json",
        {
            "status": "requires_review",
            "result": {"fitness": "undetermined"},
            "constraint_checks": {"violations": [{"code": "role_mismatch"}]},
        },
    )
    snap = dashboard.snapshot()
    assert snap["pilot_failure"]["case_id"] == cid
    assert snap["pilot_failure"]["violations"] == [{"code": "role_mismatch"}]
    assert snap["groups"][0]["requires_review"] == 1


def test_scores_are_hidden_without_global_completion_marker(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "OUT", tmp_path)
    write(tmp_path / "results.json", {"rows": [{"reference": "not_for_display"}]})
    assert not dashboard.scores()
    assert "not_for_display" not in str(dashboard.snapshot())
