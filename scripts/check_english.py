"""Check active product files for non-English content and HTML language metadata."""

import argparse
import json
import re
from pathlib import Path

import pymupdf

from occupational_fitness_rag.provenance import write_json

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {
    ".venv",
    ".runtime",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "indexes",
    "tmp",
}
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f]")

# Owner-requested Chinese setup documentation and research displays.
LOCALIZED_FILES = {
    # Chinese research dashboards, their localization fixtures and C100 reference material.
    "docs/c100-workspace.md",
    "data/cases/aftd_guideline_100_20261214/README.md",
    "docs/c100_and_cascade_20261226.md",
    "docs/experiment_observatory_20261216.md",
    "docs/fresh100_pause_and_timing_audit_20261217.md",
    "docs/fresh100_q35_screened_d2_20261214.md",
    "data/cases/aftd_guideline_100_20261226/README.md",
    "data/cases/aftd_guideline_100_20261226/reference/answer_key.json",
    "data/cases/aftd_guideline_100_20261226/reference/answer_key.md",
    "data/cases/aftd_guideline_100_20261226/source/generate_dataset.py",
    "tests/test_experiment_observatory.py",
    "tests/test_fresh100_screened_d2.py",
    "tools/experiment_observatory.py",
    "tools/fast_cascade_dashboard.py",
    "tools/fresh100_dashboard.py",
    "tools/fresh_cascade_dashboard.py",
    "tools/templates/experiment_observatory.html",
    "outputs/integrations/github_pre_routing_20261207/integration_notes.txt",
    "tests/test_q35_direct_d2.py",
    "tools/build_aftd100_weekly_progress.py",
    "tools/finish_aftd100_qwen35_9b_q4_top10.py",
    "tools/retry_aftd100_failed_cases.py",
    "tools/retry_aftd100_q4_top10_failed7.py",
    "tools/run_aftd100_paired.py",
    "tools/run_aftd100_serial_queue.py",
    "tools/run_qwen38_top10_screening.py",
    "tools/serve_aftd100_progress.py",
    "README.md",
    "docs/d2-workflow-guide.html",
    "docs/assets/d2-method-overview.json",
    "docs/macos_setup.md",
    "tools/templates/six_experiment_extension.html",
    "tools/run_top10_screening.py",
    "tools/report_six_local_experiments.py",
    "tools/run_small_models_top10.py",
    "tools/templates/local_judgment_statistics.html",
    "tools/retry_top10_selection_indices.py",
    "tools/report_local_model_comparison.py",
    "tools/templates/three_model_comparison_extension.html",
    "tools/report_three_local_models.py",
    "tools/templates/four_model_comparison_extension.html",
    "tools/report_local_judgment_statistics.py",
    "tools/resume_top10_screening.py",
    "tools/templates/model_comparison_extension.html",
    "tools/report_four_local_models.py",
    "tools/report_seven_local_experiments.py",
}
LOCALIZED_PREFIXES = (
    "outputs/presentations/agent_architecture_20261217/",
    "outputs/presentations/agent_architecture_20261217_v2/",
    "outputs/presentations/agent_framework_july_style_merged/",
    "outputs/presentations/unified_agent_framework_v3/",
    "outputs/experiments/",
    "outputs/reproducibility/",
    "ccfa-workfiles/",
    "docs/aftd100_",
    "tools/aftd100_",
    "data/cases/aftd_guideline_100_20261202/",
    "outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/",
    "outputs/experiments/complex_234_refinement_20261029/top10_screening/",
    "outputs/experiments/complex_234_refinement_20261029/top10_small_models/",
)


def inspect(root):
    issues, checked, pdfs, html_documents = [], 0, 0, 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or set(relative.parts) & EXCLUDED:
            continue
        if (
            relative.as_posix() == "outputs/evaluation/english_language_check.json"
            or relative.as_posix() in LOCALIZED_FILES
            or relative.as_posix().startswith(LOCALIZED_PREFIXES)
        ):
            continue
        if CJK.search(relative.as_posix()):
            issues.append({"path": relative.as_posix(), "reason": "non_english_filename"})
        if path.suffix.lower() == ".pdf":
            with pymupdf.open(path) as document:
                text = "\n".join(page.get_text() for page in document)
            pdfs += 1
        else:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (UnicodeError, OSError):
                continue
        checked += 1
        # Decode JSON escapes as well as visible text.
        if path.suffix.lower() == ".json":
            try:
                text = json.dumps(json.loads(text), ensure_ascii=False)
            except ValueError:
                issues.append({"path": relative.as_posix(), "reason": "invalid_json"})
        if CJK.search(text):
            issues.append({"path": relative.as_posix(), "reason": "non_english_text"})
        if path.suffix.lower() == ".html":
            html_documents += 1
            if not re.search(r'<html\b[^>]*\blang=["\x27]en(?:-[A-Za-z]+)?["\x27]', text):
                issues.append(
                    {"path": relative.as_posix(), "reason": "missing_english_html_language"}
                )
    return {
        "status": "passed" if not issues else "failed",
        "text_files_checked": checked,
        "pdf_documents_checked": pdfs,
        "html_documents_checked": html_documents,
        "violations": issues,
        "scope": "Active UTF-8 product files, decoded JSON, filenames and PDF text. Runtime caches, byte-frozen experiment evidence and explicitly localized Mac/research documentation are excluded.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    report = inspect(args.root.resolve())
    write_json(args.root / "outputs/evaluation/english_language_check.json", report)
    print(json.dumps(report, indent=2))
    if report["violations"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
