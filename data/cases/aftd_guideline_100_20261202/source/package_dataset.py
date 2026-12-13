"""Package label-first fictional cases without exposing the private answer key.

Source inputs live in reference/authored. Only inputs/notes/*.txt should accompany
retrieved guideline passages in model prompts. This program never calls a model.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

DEST = Path(__file__).resolve().parents[1]
ROOT = DEST.parents[2]
MODULES = ["hypertension", "vision", "hearing", "blackout", "diabetes"]
CLASSES = ["fit", "unfit", "insufficient_information"]
ZH = {"fit": "适任", "unfit": "不适任", "insufficient_information": "信息不足"}
FORM_SECTIONS = {
    "vision": (1, "1. Vision"), "hearing": (2, "2. Hearing"),
    "hypertension": (2, "3. Cardiovascular system - blood pressure"),
    "diabetes": (2, "4. Diabetes"),
    "blackout": (3, "5. Musculoskeletal / neurological system - blackout history"),
}
RULES = {
    "HTN_BP_COMM": [99], "VIS_ACUITY": [220], "VIS_FIELDS": [215, 216, 221],
    "VIS_DIPLOPIA": [222], "HEAR_UNAIDED": [117, 120],
    "HEAR_INDIVIDUAL": [117, 119, 120], "BLK_INVESTIGATION": [68],
    "BLK_VASOVAGAL": [68, 69], "BLK_UNDETERMINED": [70, 71],
    "DM_DIET": [112], "DM_SEVERE": [103, 104, 105, 106],
    "DM_TREATMENT": [110, 112, 113],
}
FORBIDDEN = re.compile(
    r"\b(?:fit|unfit|fitness|eligible|ineligible|suitable|unsuitable|pass|fail|passed|failed)\b"
    r"|\binsufficient[ _-]+information\b|\b(?:meets?|satisf(?:y|ies))\s+(?:the\s+)?(?:medical\s+)?(?:standard|criteria)"
    r"|\b(?:should|must|may)\s+not\s+drive\b|\b(?:safe|unsafe)\s+to\s+drive\b"
    r"|\b(?:licen[cs]e|legal|licensing)\s+(?:threshold|criteria|approval|decision|restriction)\b"
    r"|\b(?:expected_label|expected_outcome|gold_label|reference_answer|rule_id|source_id)\b"
    r"|AFTD2022-|\b(?:HTN|VIS|HEAR|BLK|DM)_(?:COMM|BP|ACUITY|FIELDS|SEVERE|DIET|TREATMENT)"
    r"|适任|不适任|信息不足",
    re.I,
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def aggregate(labels):
    if "unfit" in labels:
        return "unfit"
    if "insufficient_information" in labels:
        return "insufficient_information"
    return "fit"


def has_number(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (float, int)):
        return True
    if isinstance(value, str):
        return bool(re.search(r"\d", value))
    if isinstance(value, list):
        return any(has_number(v) for v in value)
    if isinstance(value, dict):
        return any(has_number(v) for v in value.values())
    return False


def numerical_leaves(value):
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, (float, int)):
        return [float(value)]
    if isinstance(value, str):
        return [float(v) for v in re.findall(r"\d+(?:\.\d+)?", value)]
    if isinstance(value, list):
        return [n for v in value for n in numerical_leaves(v)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in numerical_leaves(v)]
    return []


def render_note(case):
    lines = ["CLINICAL ASSESSMENT RECORD", "Record ID: " + case["case_id"],
             "Assessment date: 02 December 2026", "Assessment standard: Commercial vehicle driver", ""]
    for module in sorted(case["modules"], key=lambda m: (FORM_SECTIONS[m][0], FORM_SECTIONS[m][1])):
        lines += [FORM_SECTIONS[module][1], "Symptoms and functional observations:"]
        lines += ["- " + x["text"].strip() for x in case["qualitative_findings"] if x["module"] == module]
        lines += ["Measurements and clinical records:"]
        lines += ["- " + x["text"].strip() for x in case["quantitative_findings"] if x["module"] == module]
        lines.append("")
    return "\n".join(lines)


def validate(plan, cases):
    assert len(plan) == len(cases) == 100
    targets = {x["case_id"]: x for x in plan}
    assert len({x["case_id"] for x in cases}) == 100
    assert {x["case_id"] for x in cases} == set(targets)
    counts = defaultdict(Counter)
    modules_count, pairs, per_module = Counter(), Counter(), defaultdict(Counter)
    payloads = set()
    for case in cases:
        cid, modules, ref = case["case_id"], case["modules"], case["reference"]
        target = targets[cid]
        assert re.fullmatch(r"CASE-[A-F0-9]{8}", cid), cid
        assert modules == target["modules"], cid
        assert ref["expected_label"] == target["expected_label"], cid
        assert ref["module_labels"] == target["module_labels"], cid
        assert ref["expected_label"] == aggregate(ref["module_labels"].values()), cid
        assert ref["rationale_zh"].strip(), cid
        assert ref["rule_keys"] and set(ref["rule_keys"]) <= set(RULES), (cid, ref["rule_keys"])
        assert ref["pdf_pages"] and all(1 <= x <= 264 for x in ref["pdf_pages"]), cid
        assert all(set(RULES[key]) & set(ref["pdf_pages"]) for key in ref["rule_keys"]), (cid, "reference page mismatch")
        cohort = "single" if len(modules) == 1 else "double"
        counts[cohort][ref["expected_label"]] += 1
        modules_count.update(modules)
        if len(modules) == 2:
            pairs[tuple(modules)] += 1
        for module in modules:
            per_module[module][ref["module_labels"][module]] += 1
        for kind in ("qualitative_findings", "quantitative_findings"):
            items = case[kind]
            assert len(items) == 4, (cid, kind)
            assert Counter(x["module"] for x in items) == Counter({m: 4 // len(modules) for m in modules}), (cid, kind)
            for item in items:
                assert item["text"].strip() and "\ufffd" not in item["text"]
                assert not FORBIDDEN.search(item["text"]), (cid, "answer leakage", item["text"])
                if kind == "qualitative_findings":
                    assert not re.search(r"\d", item["text"]), (cid, "qualitative digits", item["text"])
                else:
                    assert re.search(r"\d", item["text"]), (cid, "no numerical observation")
                    assert has_number(item["value"]) and item["unit"] and item["metric_code"], cid
                    prose_numbers = numerical_leaves(item["text"])
                    assert all(any(abs(v - n) < 1e-7 for n in prose_numbers) for v in numerical_leaves(item["value"])), (cid, "numeric value/prose mismatch", item)
        payload = json.dumps([case["qualitative_findings"], case["quantitative_findings"]], sort_keys=True)
        assert payload not in payloads, (cid, "duplicate clinical payload")
        payloads.add(payload)
    assert counts["single"] == Counter(fit=30, unfit=10, insufficient_information=10)
    assert counts["double"] == Counter(fit=10, unfit=30, insufficient_information=10)
    assert modules_count == Counter({m: 30 for m in MODULES})
    assert pairs == Counter({p: 5 for p in itertools.combinations(MODULES, 2)})
    assert all(per_module[m] == Counter(fit=16, unfit=10, insufficient_information=4) for m in MODULES)
    return {"case_count": 100, "single": dict(counts["single"]), "double": dict(counts["double"]),
            "total": dict(counts["single"] + counts["double"]), "module_appearances": dict(modules_count),
            "module_reference_labels": dict(per_module), "pairs": {"+".join(p): n for p, n in pairs.items()},
            "qualitative_items_per_case": 4, "quantitative_items_per_case": 4, "case_module_count": 150}


def main():
    plan = read(DEST / "reference/authoring_plan.json")
    authored = []
    names = ["single.json", "double_a.json", "double_b.json"]
    for name in names:
        authored.extend(read(DEST / "reference/authored" / name))
    by_id = {x["case_id"]: x for x in authored}
    cases = [by_id[x["case_id"]] for x in plan]  # label-independent frozen shuffled order
    statistics = validate(plan, cases)
    public, inventory, answers, digests = [], [], [], []
    for case in cases:
        cid, ref = case["case_id"], case["reference"]
        note = render_note(case)
        assert not FORBIDDEN.search(note), (cid, "body leakage")
        path = DEST / "inputs/notes" / (cid + ".txt")
        path.write_text(note, encoding="utf-8")
        text_hash = sha(path)
        assert text_hash not in digests
        digests.append(text_hash)
        inventory.append({"case_id": cid, "input": path.relative_to(ROOT).as_posix(), "sha256": text_hash,
                          "modules": case["modules"], "cohort": "aftd_guideline_100_20261202"})
        public.append({"case_id": cid, "modules": case["modules"],
                       "qualitative_findings": case["qualitative_findings"],
                       "quantitative_findings": case["quantitative_findings"], "text": note,
                       "clinical_record_sections": {m: {"pdf_page": FORM_SECTIONS[m][0], "section": FORM_SECTIONS[m][1]} for m in case["modules"]}})
        answers.append({"case_id": cid, "reference_label": ref["expected_label"],
                        "reference_label_zh": ZH[ref["expected_label"]],
                        "disease_count": len(case["modules"]), "modules": case["modules"],
                        "module_labels": ref["module_labels"], "rationale_zh": ref["rationale_zh"],
                        "rule_keys": ref["rule_keys"], "pdf_pages": ref["pdf_pages"],
                        "printed_pages": [p - 11 for p in ref["pdf_pages"]],
                        "input_sha256": text_hash})
    public_path = DEST / "inputs/cases.jsonl"
    public_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in public), encoding="utf-8")
    assert not FORBIDDEN.search(public_path.read_text(encoding="utf-8"))
    write_json(DEST / "input_inventory.json", inventory)
    write_json(DEST / "reference/answer_key.json", {"schema_version": "1.0", "label_origin": "Predetermined before authoring, verified against the supplied 2022 guideline; not generated by the tested model or rule engine.",
               "clinical_validation": "AI-authored engineering reference, not independently clinician adjudicated",
               "statistics": statistics, "cases": answers})
    table = ["# 100 条病例参考答案", "", "仅供评测评分；不要放入 RAG 索引或模型提示。", "",
             "| 病例编号 | 参考答案 | 病种数 |", "|---|---|---:|"]
    table += [f"| {a['case_id']} | {a['reference_label_zh']} | {a['disease_count']} |" for a in answers]
    (DEST / "reference/answer_key.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    guideline = ROOT / "data/knowledge/raw/ap_g56_22.pdf"
    evidence = read(DEST / "reference/guideline_pages.json")
    assert evidence["sha256"] == sha(guideline)
    assert {p for a in answers for p in a["pdf_pages"]} <= {p["pdf_page"] for p in evidence["pages"]}
    write_json(DEST / "manifest.json", {"dataset_id": "aftd_guideline_100_20261202", "created_date": "2026-12-02",
               "synthetic": True, "language": "en", "case_count": 100, "model_runs": 0,
               "input_directory": "inputs/notes", "reference_directory": "reference",
               "source_guideline": {"path": guideline.relative_to(ROOT).as_posix(), "sha256": sha(guideline)},
               "source_form": {"path": "AFTD2022_Clinical_Record.pdf", "sha256": sha(ROOT / "AFTD2022_Clinical_Record.pdf")},
               "balance": "4 symptom/function information items and 4 quantitative observation items per case; compound measurements count as one observation; no character-count constraint",
               "authoring_plan_sha256": sha(DEST / "reference/authoring_plan.json"),
               "authoring_sources": {n: sha(DEST / "reference/authored" / n) for n in names},
               "public_jsonl_sha256": sha(public_path), "input_inventory_sha256": sha(DEST / "input_inventory.json"),
               "answer_key_sha256": sha(DEST / "reference/answer_key.json")})
    write_json(DEST / "reference/validation_report.json", {"status": "passed", "statistics": statistics,
               "checks": {"frozen_label_plan_matches_authored_references": True, "labels_excluded_from_public_records_and_txt": True,
                          "result_free_opaque_filenames": True, "eight_clinical_information_items_per_case": True,
                          "disease_and_combination_balance": True, "all_clinical_payloads_unique": True,
                          "numeric_values_present_in_corresponding_prose": True, "reference_pages_cover_rule_keys": True,
                          "guideline_source_hash_verified": True, "old_dataset_folder_absent": not (ROOT / "data/cases/clinical_record_100_20261202").exists()},
               "semantic_review_status": "pending", "model_evaluation_status": "not_run"})
    print(json.dumps(statistics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
