"""Offline pilot selection from already scored development results.

Selection strata stay in a separate audit file. Inference sees only neutral case
IDs and complete notes; no reference, previous prediction, or pilot stratum.
"""

from tools import run_aftd100_shared_guard as exp


def select():
    groups = []
    for model in ("qwen36", "qwen38"):
        p = (
            exp.ROOT
            / f"outputs/experiments/aftd100_{model}_top10_verified_facts_20261209/results.json"
        )
        groups.append({r["case_id"]: r for r in exp.read(p)["rows"]})
    bad = sorted(
        cid
        for cid in groups[0]
        if all(g[cid]["prerouted"]["matches_reference"] is False for g in groups)
    )
    good = sorted(
        cid
        for cid in groups[0]
        if all(g[cid]["prerouted"]["matches_reference"] is True for g in groups)
    )
    assert len(bad) == 8
    matched = []
    for cid in bad:
        modules = groups[0][cid]["modules"]
        available = [c for c in good if c not in matched]
        # Deterministic module-set match, then module count, then shared modules.
        best = min(
            available,
            key=lambda c: (
                set(groups[0][c]["modules"]) != set(modules),
                abs(len(groups[0][c]["modules"]) - len(modules)),
                -len(set(groups[0][c]["modules"]) & set(modules)),
                c,
            ),
        )
        matched.append(best)
    exp.OUT.mkdir(parents=True, exist_ok=True)
    exp.immutable(exp.OUT / "pilot_ids.json", sorted(bad + matched))
    exp.immutable(
        exp.OUT / "pilot_selection_audit.json",
        {
            "common_wrong": bad,
            "matched_correct": matched,
            "purpose": "Mechanism regression check only; strata never supplied to inference",
            "source": "Previously scored M1 development outputs",
        },
    )


if __name__ == "__main__":
    select()
