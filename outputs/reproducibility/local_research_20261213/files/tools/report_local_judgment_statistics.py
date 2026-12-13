"""Summarize the two authorized batches without rerunning or relabelling decisions.

Run from the repository root: .venv/bin/python -m tools.report_local_judgment_statistics
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from occupational_fitness_rag.evaluation import retrieval_judgment as judge
from occupational_fitness_rag.provenance import digest, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280"
CONDITION = {
    "dataset": "refinement",
    "method": "pageindex_rrf_predicate_navigation__literal_facets",
    "top_k": 5,
    "model": "qwen3.6:27b-q8_0",
    "evidence_mode": "strict_topk",
}
RESTRICTIONS = {"does_not_meet_standard", "temporarily_unfit"}
EXPECTED = {
    "meets_unconditional_standard": "yes", "may_meet_conditional_standard": "yes",
    "does_not_meet_standard": "no", "temporarily_unfit": "no",
    "insufficient_information": "undetermined",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def category(result):
    """Exclusive bins based on recorded structured fields, never clinical inference."""
    fitness, outcome = result["fitness"], result["outcome"]
    if EXPECTED[outcome] != fitness:
        return "no_conflict" if fitness == "no" else "other_conflict"
    if fitness == "yes":
        return "yes_unconditional" if outcome == "meets_unconditional_standard" else "yes_conditional"
    if fitness == "undetermined":
        return "undetermined_information"
    if outcome in RESTRICTIONS:
        return "no_restriction_gap" if result["missing_information"] else "no_restriction_only"
    return "other"


def summarize(rows):
    fitness = Counter(r["fitness"] for r in rows)
    categories = Counter(r["category"] for r in rows)
    no = [r for r in rows if r["fitness"] == "no"]
    return {
        "total": len(rows), "case_count": len({r["case_id"] for r in rows}),
        "yes": fitness["yes"], "no": fitness["no"], "undetermined": fitness["undetermined"],
        "no_restriction": sum(r["outcome"] in RESTRICTIONS for r in no),
        "no_with_missing_information": sum(r["has_missing_information"] for r in no),
        "no_information_outcome": sum(r["outcome"] == "insufficient_information" for r in no),
        "with_warnings": sum(bool(r["warnings"]) for r in rows),
        "categories": dict(categories),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "warnings": dict(Counter(w for r in rows for w in r["warnings"])),
    }


def build():
    rows, sources, seen = [], [], set()
    for batch in ("001-020", "021-200"):
        manifest_path = ROOT / f".runtime/batch-long{batch}-20261112/submitted.json"
        manifest = read(manifest_path)
        sources.append({"path": str(manifest_path.relative_to(ROOT)),
                        "sha256": sha256_bytes(manifest_path.read_bytes())})
        for job in manifest["jobs"]:
            identity = job["id"]
            assert identity not in seen, f"Duplicate record {identity}"
            seen.add(identity)
            path = ROOT / ".runtime/review-macos/records" / f"{identity}.json"
            r = read(path)
            assert r["id"] == identity and r["case_id"] == job["case_id"]
            assert r["condition"] == job["condition"]
            assert all(r["condition"][k] == v for k, v in CONDITION.items())
            assert r["protocol"] == judge.PROTOCOL
            assert r["status"] in {"completed", "requires_review"}
            assert r["payload_sha256"] == digest(r["payload"])
            parsed = judge.parse_review(r["raw_response"], r["payload"],
                                        r.get("response_request", r["request"]))
            assert parsed == r["result"], f"Saved result no longer revalidates: {identity}"
            a = r["result"]
            assert all(isinstance(x, str) and x.strip() for x in a["missing_information"])
            assert a["checks"] and a["explanation"].strip()
            start = datetime.fromisoformat(r.get("started_at", r["submitted_at"]))
            finished = start + timedelta(seconds=r.get("seconds", 0))
            rows.append({
                "id": identity, "case_id": r["case_id"], "module": r["module"],
                "condition": r["condition"], "fitness": a["fitness"], "outcome": a["outcome"],
                "category": category(a), "has_missing_information": bool(a["missing_information"]),
                "missing_information": a["missing_information"], "explanation": a["explanation"],
                "checks": a["checks"], "warnings": a["validation_warnings"], "status": r["status"],
                "nurse_note": r["payload"]["nurse_note"],
                "sources": [{k: s.get(k) for k in ("source_id", "source_slot", "section", "pdf_page")}
                            for s in r["payload"]["guideline_evidence"]],
                "seconds": r["seconds"], "model_calls": r.get("model_calls"),
                "finished_at": finished.astimezone(ZoneInfo("Asia/Shanghai")).isoformat(),
                "record_path": str(path.relative_to(ROOT)),
                "record_sha256": sha256_bytes(path.read_bytes()),
                "payload_sha256": r["payload_sha256"], "request_sha256": digest(r["request"]),
            })
    assert len(rows) == 280 and len({r["case_id"] for r in rows}) == 200
    assert Counter(r["module"] for r in rows) == {
        "hearing": 48, "vision": 48, "hypertension": 48, "blackout": 48,
        "diabetes": 48, "all_requested": 40,
    }
    summary = summarize(rows)
    assert summary["yes"] + summary["no"] + summary["undetermined"] == 280
    assert sum(summary["categories"].values()) == 280
    assert summary["no"] == summary["no_restriction"] + summary["categories"].get("no_conflict", 0)
    payload = {"title": "280 项本地模型研判统计", "condition": CONDITION,
               "generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
               "as_of": max(r["finished_at"] for r in rows), "source_manifests": sources,
               "summary": summary, "rows": rows}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    template = (ROOT / "tools/templates/local_judgment_statistics.html").read_text(encoding="utf-8")
    html = template.replace("__REPORT_DATA__", json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c"))
    (OUTPUT / "index.html").write_text(html, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(OUTPUT / "index.html")


if __name__ == "__main__":
    build()
