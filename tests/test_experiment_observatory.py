import json
from pathlib import Path

from tools import experiment_observatory as obs


def test_percentile_and_missing_timing():
    assert obs.stats([])["mean"] is None
    assert obs.stats([10, 20, 30]) == {
        "n": 3,
        "sum": 60,
        "mean": 20,
        "median": 20,
        "p90": 28,
        "max": 30,
    }


def test_all_attempts_and_cache_are_counted(tmp_path):
    record = tmp_path / "audit.json"
    record.write_text(
        json.dumps(
            {
                "attempts": [
                    {
                        "seconds": 10,
                        "raw_response": {
                            "prompt_eval_cached_count": 200,
                            "prompt_eval_duration": 2e9,
                            "total_duration": 10e9,
                        },
                    },
                    {"seconds": 5, "raw_response": {"eval_duration": 3e9, "total_duration": 5e9}},
                ]
            }
        )
    )
    s = obs.stage_stats([record])
    assert (s["sum"], s["calls"], s["retries"], s["retry_seconds"]) == (15, 2, 1, 5)
    assert (s["cached_tokens"], s["cached_calls"], s["prefill"], s["decode"]) == (200, 1, 2, 3)


def test_unfinished_experiment_never_opens_score(tmp_path, monkeypatch):
    monkeypatch.setattr(obs, "BASE", tmp_path)
    folder = tmp_path / "trial"
    folder.mkdir()
    (folder / "results.json").write_text('{"forbidden":"stale score"}')
    assert obs.scored("trial") == {}
    (folder / "inference_complete.json").write_text("{}")
    assert obs.scored("trial")["forbidden"] == "stale score"


def test_failed_case_keeps_full_denominator():
    r = obs.result_row(
        "test",
        "model",
        "cohort",
        "method",
        {"correct": 79, "failed": 2},
        [10] * 98,
        "scope",
        "source",
    )
    assert r["accuracy"] == 0.79
    assert r["n"] == 100
    assert r["timing"]["n"] == 98
    assert r["failed"] == 2


def test_live_only_uses_public_inventory_and_outputs(monkeypatch):
    original = obs.read

    def guarded(path):
        assert not any(p.startswith(("reference", "answer_key", "gold")) for p in Path(path).parts)
        return original(path)

    monkeypatch.setattr(obs, "read", guarded)
    d = obs.live()
    assert len(d["rows"]) == 100
    assert d["completed"] == sum(r["terminal"] for r in d["rows"])
    if not d["scored"]:
        assert d["result"]["accuracy"] is None
        assert all(r["reference"] is None for r in d["rows"])


def test_incomplete_attempts_ignore_source_files(tmp_path, monkeypatch):
    monkeypatch.setattr(obs, "BASE", tmp_path)
    folder = tmp_path / "aftd100_q36_d2_json_small_pilot_20261216"
    (folder / "records").mkdir(parents=True)
    (folder / "records/pilot_source.py").write_text("source backup")
    case = folder / "records/CASE-ABC"
    case.mkdir()
    (case / "audit.json").write_text('{"attempts":[{"seconds":12}]}')
    r = obs.incomplete_attempts()[-1]
    assert r["timing"]["sum"] == 12
    assert r["timing"]["n"] == 1
    assert r["correct"] is None


def test_matrix_fixes_routes_and_keeps_batches_in_stage_cells():
    def row(id, model=obs.Q36):
        return {"id": id, "model": model, "stages": {}}

    rows = [
        row("q36_q8-10-direct"),
        row("q36_q8-10-screened"),
        row("q36_q8-5-direct"),
        row("q36_q8-10-d2_direct"),
        row("live-prefix100"),
        row("fresh35-d2", obs.Q35),
        row("fresh35-screened", obs.Q35),
    ]
    m = obs.build_matrix(rows)
    assert len(m["rows"]) == 12
    direct = next(r for r in m["rows"] if r["model"] == obs.Q36 and r["route"] == obs.ROUTES[0])
    assert direct["cells"]["baseline"] == ["q36_q8-10-direct"]
    assert direct["cells"]["d2"] == ["q36_q8-10-d2_direct"]
    assert direct["cells"]["fresh_prefix"] == ["live-prefix100"]
    screened = next(r for r in m["rows"] if r["model"] == obs.Q35 and r["route"] == obs.ROUTES[1])
    assert screened["cells"]["fresh_d2"] == ["fresh35-d2"]
    assert sum(len(ids) for r in m["rows"] for ids in r["cells"].values()) == len(rows)


def test_matrix_sorts_by_recorded_start_in_beijing_time():
    rows = [
        {
            "id": "latency-original",
            "model": obs.Q36,
            "stages": {"audit": {"first_started_at": "2026-12-15T01:00:00+00:00"}},
        },
        {
            "id": "latency-single_copy",
            "model": obs.Q36,
            "stages": {"audit": {"first_started_at": "2026-12-15T00:00:00+00:00"}},
        },
    ]
    columns = obs.build_matrix(rows)["columns"]
    assert [c["id"] for c in columns] == ["latency_single_copy", "latency_original"]
    assert columns[0]["date_label"] == "12/15 08:00"


def test_completed_hundred_filter_requires_terminal_full_cohort():
    good = {"n": 100, "completed": 100, "status": "completed"}
    assert obs.completed_hundred(good)
    assert not obs.completed_hundred({**good, "n": 2, "completed": 2})
    assert not obs.completed_hundred({**good, "completed": 9, "status": "paused"})
    assert not obs.completed_hundred({**good, "status": "running"})


def test_full_flow_adds_retrieval_and_reused_upstream_once():
    r = {
        "id": "compact100",
        "timing": obs.stats([410] * 100),
        "pipeline_seconds": 80600,
        "pipeline_note": "historical facts + M1/A + D2",
    }
    retrieval = {
        "seconds": 1800,
        "basis": "recorded_lower_bound",
        "note": "recorded navigation and embedding calls",
    }
    full = obs.include_full_flow(r, retrieval)
    assert full["timing"]["sum"] == 82400
    assert full["timing"]["mean"] == 824
    assert full["stage_only_timing"]["sum"] == 41000
    assert full["timing_basis"] == "recorded_lower_bound"
    assert full["timing"]["p90"] is None
    assert full["full_flow_components"]["processing_total"]["sum"] == 80600
    assert r["timing"]["sum"] == 41000


def test_missing_retrieval_does_not_show_stage_only_as_full_flow():
    r = {"id": "trial", "timing": obs.stats([5] * 100), "pipeline_seconds": 500}
    full = obs.include_full_flow(r, {"seconds": None, "basis": "missing"})
    assert full["timing"]["sum"] is None
    assert full["timing"]["mean"] is None
    assert full["timing_complete"] is False


def test_retrieval_uses_cohort_specific_records(tmp_path, monkeypatch):
    monkeypatch.setattr(obs, "BASE", tmp_path)
    monkeypatch.setattr(obs, "ROOT", tmp_path)
    p = tmp_path / obs.FRESH
    p.mkdir()
    (p / "retrieval_complete.json").write_text('{"cases":100,"seconds":1500}')
    assert obs.retrieval_timing("新100例")["seconds"] == 1500
    assert obs.retrieval_timing("旧100例")["seconds"] is None


def test_fast_completed_uses_real_full_wall_without_adding_old_retrieval(tmp_path, monkeypatch):
    monkeypatch.setattr(obs, "BASE", tmp_path)
    p = tmp_path / "aftd100_fast_cascade_20261217"
    p.mkdir()
    (p / "inference_complete.json").write_text('{"cases":100}')
    (p / "results.json").write_text(
        json.dumps(
            {
                "summary": {
                    "cascade": {"correct": 90, "accuracy_all": 0.9, "valid": 100, "failed": 0}
                },
                "rows": [{"seconds": 500}] * 100,
            }
        )
    )
    r = obs.fast_completed()
    assert r["timing"]["sum"] == 50000
    assert r["timing"]["mean"] == 500
    assert r["timing_basis"] == "fresh_complete_wall"
    assert obs.matrix_placement(r) == (obs.ROUTES[0], "fast_cascade")
