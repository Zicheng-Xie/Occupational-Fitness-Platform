"""Extend the existing 27B statistics page with a paired 9B comparison."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from zoneinfo import ZoneInfo

from tools import report_local_judgment_statistics as base
from occupational_fitness_rag.provenance import digest, sha256_bytes


def build(model="qwen3.5:9b-q4_K_M", batch="batch-long001-200-qwen9b-20261117", source_data=None, publish=True):
    if source_data is None:
        base.build()
    d = deepcopy(source_data) if source_data is not None else base.read(base.OUTPUT / "data.json")
    gold_path = base.ROOT / "data/cases/gold/complex_long_200.json"
    gold = base.read(gold_path)
    manifest = base.read(base.ROOT / "data/cases/complex_nurse_notes/long_200_manifest.json")
    assert digest(gold) == manifest["gold_sha256"]
    labels = {r["case_id"]: r for r in gold["cases"]}
    inputs = {r["case_id"]: r for r in manifest["cases"]}
    path = base.ROOT / ".runtime" / batch / "submitted.json"
    jobs = base.read(path)["jobs"]
    old = {(r["case_id"], r["module"]): r for r in d["rows"]}
    nine, pairs = [], []
    for j in jobs:
        source = base.ROOT / ".runtime/review-macos/records" / (j["id"] + ".json")
        r = base.read(source)
        previous = old[(r["case_id"], r["module"])]
        assert r["condition"] == {**previous["condition"], "model": model}
        assert r["payload_sha256"] == digest(r["payload"]) == previous["payload_sha256"]
        original = base.read(base.ROOT / previous["record_path"])
        assert r["request"]["messages"] == original["request"]["messages"]
        assert r["request"]["format"] == original["request"]["format"]
        assert r["request"]["options"] == original["request"]["options"]
        assert r["model_digest"] and r["protocol"] == base.judge.PROTOCOL
        note = base.ROOT / inputs[r["case_id"]]["input"]
        assert sha256_bytes(note.read_bytes()) == inputs[r["case_id"]]["sha256"]
        assert note.read_text() == r["payload"]["nurse_note"]
        a = r.get("result")
        if a:
            assert base.judge.parse_review(r["raw_response"], r["payload"],
                    r.get("response_request", r["request"])) == a
        else:
            assert r["status"] == "failed"
        row = {
            "id": r["id"], "case_id": r["case_id"], "module": r["module"],
            "condition": r["condition"], "fitness": a["fitness"] if a else "failed",
            "outcome": a["outcome"] if a else "failed", "status": r["status"],
            "explanation": a["explanation"] if a else "未接受有效结论：模型输出不完整。",
            "checks": a["checks"] if a else [],
            "missing_information": a["missing_information"] if a else [],
            "warnings": a["validation_warnings"] if a else [],
            "category": base.category(a) if a else "failed",
            "has_missing_information": bool(a and a["missing_information"]),
            "seconds": r["seconds"], "error": r.get("error"),
            "record_path": str(source.relative_to(base.ROOT)),
            "record_sha256": sha256_bytes(source.read_bytes()),
            "payload_sha256": r["payload_sha256"], "nurse_note": r["payload"]["nurse_note"],
            "previous_attempt_ids": j.get("previous_attempt_ids", []),
        }
        nine.append(row)
        label = labels[r["case_id"]]
        outcome = label["expected_outcome"] if r["module"] == "all_requested" else label["module_outcomes"][r["module"]]
        reference = base.EXPECTED[outcome]
        pairs.append({"case_id": r["case_id"], "module": r["module"],
                      "reference": reference, "reference_outcome": outcome,
                      "q27": previous["fitness"], "q9": row["fitness"],
                      "q27_id": previous["id"], "q9_id": row["id"],
                      "q27_match": previous["fitness"] == reference,
                      "q9_match": row["fitness"] == reference,
                      "expected_sources": label["expected_sources"], "family": label["family"]})
    assert len(nine) == len(pairs) == len({(r["case_id"], r["module"]) for r in nine}) == 280
    assert set(old) == {(r["case_id"], r["module"]) for r in nine}
    summaries = {}
    for key, rows in [("q27", d["rows"]), ("q9", nine)]:
        summary = base.summarize(rows)
        summary["failed"] = sum(r["fitness"] == "failed" for r in rows)
        summary["valid"] = 280 - summary["failed"]
        summary["correct"] = sum(p[key + "_match"] for p in pairs)
        summary["accuracy_all"] = summary["correct"] / 280
        summary["accuracy_valid"] = summary["correct"] / summary["valid"]
        summary["matrix"] = {ref: dict(Counter(p[key] for p in pairs if p["reference"] == ref))
                             for ref in ("yes", "no", "undetermined")}
        summaries[key] = summary
    common = [p for p in pairs if p["q27"] != "failed" and p["q9"] != "failed"]
    comparison = {"generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
                  "gold_path": str(gold_path.relative_to(base.ROOT)), "gold_sha256": digest(gold),
                  "reference_type": "frozen_engineering_expectation_not_clinical_gold",
                  "clinical_review_status": gold["clinical_review_status"],
                  "nine_manifest": {"path": str(path.relative_to(base.ROOT)), "sha256": sha256_bytes(path.read_bytes())},
                  "identical_evidence_and_prompt_verified": 280,
                  "summaries": summaries, "nine_rows": nine, "pairs": pairs,
                  "reference_counts": dict(Counter(p["reference"] for p in pairs)),
                  "common_valid": {"total": len(common), "q27_correct": sum(p["q27_match"] for p in common),
                                   "q9_correct": sum(p["q9_match"] for p in common)},
                  "reference_mapping": base.EXPECTED}
    d["comparison"] = comparison
    if not publish:
        return d
    (base.OUTPUT / "data.json").write_text(json.dumps(d, ensure_ascii=False, indent=2))
    (base.OUTPUT / "model_comparison.json").write_text(json.dumps(comparison, ensure_ascii=False, indent=2))
    template = (base.ROOT / "tools/templates/local_judgment_statistics.html").read_text()
    extension = (base.ROOT / "tools/templates/model_comparison_extension.html").read_text()
    script = extension[extension.index('<script id="comparison-code">'):]
    markup = extension[:extension.index('<script id="comparison-code">')]
    template = template.replace('<main class="wrap">', '<main class="wrap">' + markup, 1)
    template = template.replace('<div class="lead">', '<h2 id="original27">原 27B 详细统计</h2><p class="hint">以下原有筛选、统计与明细继续只针对 27B；9B 与逐项双模型对照见上方新增区域。</p><div class="lead">', 1)
    template = template.replace('280 项模型研判，结果如何分布？', '同一批 280 项，27B 与 9B 研判结果对比')
    template = template.replace('<span>qwen3.6:27b-q8_0</span>', '<span>qwen3.6:27b-q8_0 / qwen3.5:9b-q4_K_M</span>')
    template = template.replace('</body>', script + '</body>')
    template = template.replace('__REPORT_DATA__', json.dumps(d, ensure_ascii=False).replace('<', '\\u003c'))
    (base.OUTPUT / "index.html").write_text(template)
    print(json.dumps({"summaries": summaries, "common_valid": comparison["common_valid"]}, ensure_ascii=False, indent=2))
    return d


if __name__ == "__main__":
    build()
