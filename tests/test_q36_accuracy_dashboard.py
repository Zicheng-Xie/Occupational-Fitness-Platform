import json

from tools import aftd100_q36_accuracy_dashboard as dashboard


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def setup(tmp_path, monkeypatch):
    out, m1 = tmp_path / "candidate", tmp_path / "m1"
    monkeypatch.setattr(dashboard, "OUT", out)
    monkeypatch.setattr(dashboard, "M1", m1)
    write(
        out / "manifest.json",
        {"inputs": [{"case_id": "case", "modules": ["vision"], "arithmetic_comparisons": 2}]},
    )
    write(
        m1 / "results.json",
        {
            "rows": [
                {
                    "case_id": "case",
                    "reference": "hidden_old_answer",
                    "prerouted": {"fitness": "yes"},
                }
            ]
        },
    )
    return out


def test_live_call_visible_without_leaking_old_reference(tmp_path, monkeypatch):
    out = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(dashboard.os, "kill", lambda *a: None)
    write(out / "progress.json", {"status": "running", "pid": 123, "stage": "a"})
    write(
        out / "records/a/case/judgment.json",
        {"status": "running", "attempts": [{"started_at": "2026-12-10T00:00:00+00:00"}]},
    )
    d = dashboard.snapshot()
    assert d["active_call"]["case_id"] == "case" and d["pid_alive"] is True
    assert "hidden_old_answer" not in str(d)
    assert d["stages"]["a"]["completed"] == 0 and d["stages"]["a"]["calls"] == 1


def test_failure_stays_separate_from_undetermined_and_dead_worker_not_running(
    tmp_path, monkeypatch
):
    out = setup(tmp_path, monkeypatch)

    def dead(*a):
        raise ProcessLookupError()

    monkeypatch.setattr(dashboard.os, "kill", dead)
    write(out / "progress.json", {"status": "running", "pid": 123})
    write(out / "records/a/case/final.json", {"status": "failed", "result": None})
    d = dashboard.snapshot()
    assert d["progress"]["status"] == "worker_stopped"
    assert d["stages"]["a"]["completed"] == d["stages"]["a"]["failed"] == 1
    assert d["rows"][0]["a"]["fitness"] is None


def test_candidate_scoring_hidden_until_complete(tmp_path, monkeypatch):
    out = setup(tmp_path, monkeypatch)
    write(out / "results_a.json", {"rows": [{"case_id": "case", "reference": "unreleased"}]})
    assert not dashboard.scored("a")
    assert "unreleased" not in str(dashboard.snapshot())
