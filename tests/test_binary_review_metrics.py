from tools.report_seven_local_experiments import binary_metrics


def test_no_positive_and_unknown_exclusions_are_counted_explicitly():
    rows = [
        {"reference": r, "model": p}
        for r, p in [
            ("no", "no"),
            ("yes", "yes"),
            ("yes", "no"),
            ("no", "yes"),
            ("yes", "undetermined"),
            ("no", "failed"),
            ("undetermined", "no"),
        ]
    ]
    m = binary_metrics(rows, "model")
    assert [m[x] for x in ("tp", "tn", "fp", "fn")] == [1, 1, 1, 1]
    assert m["eligible"] == 6 and m["decided"] == 4
    assert m["undetermined"] == 1 and m["failed"] == 1
    assert all(m[x] == 0.5 for x in ("accuracy", "precision", "recall", "f1", "fpr", "fnr"))
    assert m["coverage"] == 4 / 6


def test_undefined_binary_metrics_are_not_silently_zero():
    m = binary_metrics([{"reference": "no", "model": "undetermined"}], "model")
    assert all(m[x] is None for x in ("accuracy", "precision", "recall", "f1", "fpr", "fnr"))



