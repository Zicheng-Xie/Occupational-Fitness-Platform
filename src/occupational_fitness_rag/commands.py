"""Main CLI for the complete workflow; legacy retrieval commands remain available."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from occupational_fitness_rag.pipeline.config import load_workflow_config
from occupational_fitness_rag.provenance import write_json


def _workflow(args):
    from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow

    return OccupationalFitnessWorkflow(args.config)


def build_knowledge(args):
    from occupational_fitness_rag.ingestion.source_catalogue import SourceCatalogue, build_catalogue
    from occupational_fitness_rag.rules.contracts import export_knowledge_contracts
    from occupational_fitness_rag.rules.engine import RuleBook

    config, root = load_workflow_config(args.config)
    data = build_catalogue(root, root / config.anchors, root / config.catalogue)
    export_knowledge_contracts(
        root, RuleBook(root / config.rules), SourceCatalogue(root, root / config.catalogue)
    )
    return {"source_units": len(data["units"]), "index_sha256": data["index_sha256"]}


def assess(args):
    workflow = _workflow(args)
    path = workflow.run_file(args.input, args.output_dir, args.modules)
    result = json.loads((path / "rule_result.json").read_text(encoding="utf-8"))
    evidence = json.loads((path / "evidence_pack.json").read_text(encoding="utf-8"))
    return _assessment_summary(result, evidence, path)


def _assessment_summary(result, evidence, path):
    """Return the three-way Red Flag result with its verified PDF evidence."""

    if result["has_red_flag"]:
        classification = "RED_FLAG"
    elif (
        result["assessment_outcome"] == "insufficient_information" or result["missing_information"]
    ):
        classification = "NEEDS_MORE_INFORMATION"
    else:
        classification = "NO_RED_FLAG"

    citations = {}
    for item in evidence["evidence_items"]:
        for citation in item["citations"]:
            citations[citation["source_id"]] = {
                "source_id": citation["source_id"],
                "document": citation["document_id"],
                "section": citation["section"],
                "printed_page": citation["printed_page"],
                "pdf_page": citation["pdf_page"],
                "table_row": citation["table_row"],
                "source_text": citation["source_text"],
                "source_path": citation["source_path"],
                "verified_against_source": citation["verified_against_source"],
            }

    note = json.loads((path / "gp_review_note.json").read_text(encoding="utf-8"))
    return {
        "case_id": result["case_id"],
        "red_flag_classification": classification,
        "evidence_review": note["llm_judgment"],
        "form_prefill": note.get("form_prefill", {}),
        "has_red_flag": result["has_red_flag"],
        "assessment_outcome": note["assessment_outcome"],
        "route": result["route"],
        "triggered_rule_ids": [rule["rule_id"] for rule in result["triggered_rules"]],
        "red_flag_rule_ids": [rule["rule_id"] for rule in result["red_flags"]],
        "missing_fields": sorted({item["field"] for item in result["missing_information"]}),
        "guideline_references": list(citations.values()),
        "output": str(path.resolve()),
        "report": str((path / "draft_report.html").resolve()),
    }


def assess_suite(args):
    workflow = _workflow(args)
    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = manifest_path.parent
    summaries = []
    for number, item in enumerate(manifest["cases"], 1):
        source = base / item["file"]
        path = workflow.run_file(source, args.output_dir, [item["module"]])
        result = json.loads((path / "rule_result.json").read_text(encoding="utf-8"))
        evidence = json.loads((path / "evidence_pack.json").read_text(encoding="utf-8"))
        summary = _assessment_summary(result, evidence, path)
        summary["expected_red_flag_classification"] = item["expected_red_flag_classification"]
        summary["matches_expected_classification"] = (
            summary["red_flag_classification"] == item["expected_red_flag_classification"]
        )
        summary["expected_assessment_outcome"] = item["expected_outcome"]
        summary["matches_expected_outcome"] = (
            summary["assessment_outcome"] == item["expected_outcome"]
        )
        summaries.append(summary)
        print(f"Completed {number}/{len(manifest['cases'])}: {item['case_id']}", file=sys.stderr)
    return {"cases": summaries}


def demo(args):
    workflow = _workflow(args)
    inputs = sorted((workflow.root / "data/cases/nurse_notes").glob("*.txt"))
    inputs += sorted((workflow.root / "data/cases/synthetic_expansion").glob("*.txt"))
    if not inputs:
        raise ValueError("No demo case inputs found")
    outputs = []
    for source in inputs:
        path = workflow.run_file(source, args.output_dir)
        result = json.loads((path / "rule_result.json").read_text(encoding="utf-8"))
        note = json.loads((path / "gp_review_note.json").read_text(encoding="utf-8"))
        outputs.append(
            {
                "case_id": source.stem,
                "output": path.resolve().relative_to(workflow.root).as_posix(),
                "assessment_outcome": note["assessment_outcome"],
                "route": result["route"],
            }
        )
        print(f"Completed {len(outputs)}/{len(inputs)}: {source.stem}", file=sys.stderr)
    target = Path(args.output_dir) if args.output_dir else workflow.root / "outputs"
    write_json(target / "demo_manifest.json", outputs)
    return {"cases": len(outputs), "manifest": str((target / "demo_manifest.json").resolve())}


def export_schemas(args):
    from occupational_fitness_rag.case_intake.semantic_review import SourceReviewResponse
    from occupational_fitness_rag.rules.engine import RuleBook
    from occupational_fitness_rag.rules.team_contract import export_team_contract
    from occupational_fitness_rag.schemas.indicator import IndicatorEvidence, IndicatorRequest
    from occupational_fitness_rag.schemas.red_flag_result import RAGInput, WorkflowRuleResult
    from occupational_fitness_rag.schemas.workflow import (
        Citation,
        ClinicalCase,
        ReviewNote,
        WorkflowEvidencePack,
    )

    config, root = load_workflow_config(args.config)
    for name, model in {
        "knowledge_unit": Citation,
        "structured_case": ClinicalCase,
        "rule_result": WorkflowRuleResult,
        "rag_input": RAGInput,
        "evidence_pack": WorkflowEvidencePack,
        "gp_review_note": ReviewNote,
        "indicator_request": IndicatorRequest,
        "indicator_evidence": IndicatorEvidence,
        "semantic_review_response": SourceReviewResponse,
    }.items():
        write_json(root / "schemas" / (name + ".schema.json"), model.model_json_schema())
    write_json(root / "schemas/field_dictionary.json", RuleBook(root / config.rules).field_specs)
    export_team_contract(root, RuleBook(root / config.rules))
    return {"directory": str(root / "schemas"), "schemas": 9}


def retrieval_study(args):
    from occupational_fitness_rag.evaluation.retrieval_study import run_retrieval_study

    return run_retrieval_study(_workflow(args), Path(args.gold), Path(args.output), args.backend)


def judgment_study(args):
    from occupational_fitness_rag.evaluation.model_judgment import run_judgment_study

    return run_judgment_study(
        _workflow(args), Path(args.gold), Path(args.output), args.limit, args.case_ids
    )


def reasoning_study(args):
    from occupational_fitness_rag.evaluation.reasoning import run_reasoning_study

    return run_reasoning_study(_workflow(args), Path(args.gold), Path(args.output), args.limit)


def rag_comparison(args):
    from occupational_fitness_rag.evaluation.rag_comparison import run_rag_comparison

    return run_rag_comparison(
        _workflow(args),
        Path(args.indicators),
        Path(args.complex_notes),
        Path(args.output),
        args.backend,
    )


def semantic_review_study(args):
    from occupational_fitness_rag.evaluation.semantic_review import run_semantic_review_study

    return run_semantic_review_study(_workflow(args), Path(args.gold), Path(args.output))


def verify_run(args):
    return _workflow(args).verify_run(Path(args.run_dir))


def benchmark(args):
    from occupational_fitness_rag.evaluation.workflow import evaluate_workflow

    report = evaluate_workflow(_workflow(args), Path(args.gold), Path(args.output))
    if report["passed"] != report["cases"]:
        raise ValueError(f"Workflow regression failed; inspect {args.output}")
    return report


def judgment_comparison(args):
    from occupational_fitness_rag.evaluation.judgment_comparison import run_comparison

    return run_comparison(args.config, args.output, args.resume, args.stage, args.limit)


def judgment_diagnostics(args):
    from occupational_fitness_rag.evaluation.judgment_diagnostics import run_diagnostics

    return run_diagnostics(args.config, args.resume, args.max_calls)


def passage_comparison(args):
    from occupational_fitness_rag.evaluation.passage_comparison import run_comparison

    return run_comparison(
        args.config,
        resume=args.resume,
        max_conditions=args.max_conditions,
        retrieval_only=args.retrieval_only,
    )


def review_corpus(args):
    from occupational_fitness_rag.evaluation.corpus_quality import build_reviewed_corpus

    return build_reviewed_corpus(args.review)


def applicability_comparison(args):
    from occupational_fitness_rag.evaluation.applicability_comparison import run_comparison

    return run_comparison(args.config, resume=args.resume, max_conditions=args.max_conditions)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="fitness-rag",
        description="Traceable five-module commercial-driver assessment workflow",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    comparison = sub.add_parser(
        "judgment-comparison", help="Isolated paired retrieval-to-judgment experiment"
    )
    comparison.add_argument("--config", default="configs/experiments/judgment_comparison.yaml")
    comparison.add_argument("--output")
    comparison.add_argument("--resume", action="store_true")
    comparison.add_argument(
        "--stage", choices=["corpus", "freeze", "retrieval", "all"], default="all"
    )
    comparison.add_argument("--limit", type=int)
    comparison.set_defaults(func=judgment_comparison)
    diagnostics = sub.add_parser(
        "judgment-diagnostics", help="Isolated frozen-input evidence-contract diagnostics"
    )
    diagnostics.add_argument("--config", default="configs/experiments/judgment_diagnostics.yaml")
    diagnostics.add_argument("--resume", action="store_true")
    diagnostics.add_argument("--max-calls", type=int)
    diagnostics.set_defaults(func=judgment_diagnostics)
    passages = sub.add_parser(
        "passage-comparison", help="Isolated module-query and immutable-passage comparison"
    )
    passages.add_argument("--config", default="configs/experiments/passage_comparison_clean.yaml")
    passages.add_argument("--resume", action="store_true")
    passages.add_argument("--max-conditions", type=int)
    passages.add_argument("--retrieval-only", action="store_true")
    passages.set_defaults(func=passage_comparison)
    corpus_review = sub.add_parser(
        "review-corpus", help="Build a separate corpus after pinned layout-quality review"
    )
    corpus_review.add_argument("--review", default="configs/experiments/corpus_quality_review.json")
    corpus_review.set_defaults(func=review_corpus)
    applicability = sub.add_parser(
        "applicability-comparison", help="Isolated two-stage clause-applicability comparison"
    )
    applicability.add_argument(
        "--config", default="configs/experiments/applicability_comparison_bound.yaml"
    )
    applicability.add_argument("--resume", action="store_true")
    applicability.add_argument("--max-conditions", type=int)
    applicability.set_defaults(func=applicability_comparison)
    for name, help_text, func in [
        (
            "build-knowledge",
            "Build source-verified evidence units from the supplied PDF",
            build_knowledge,
        ),
        ("assess", "Run report intake, rules, evidence and draft generation", assess),
        (
            "assess-suite",
            "Run the varied five-module Red Flag experiment manifest",
            assess_suite,
        ),
        ("demo", "Run all original and added synthetic case fixtures", demo),
        ("export-schemas", "Export strict JSON schemas and fact dictionary", export_schemas),
        ("verify-run", "Replay rules and verify an existing artifact bundle", verify_run),
        ("benchmark", "Run curated synthetic regression evaluation", benchmark),
        (
            "retrieval-study",
            "Compare indicator retrieval methods, grouping and Top K",
            retrieval_study,
        ),
        ("judgment-study", "Run an isolated local model versus rule experiment", judgment_study),
        (
            "reasoning-study",
            "Audit case facts, rule traces and original PDF evidence",
            reasoning_study,
        ),
        (
            "rag-comparison",
            "Compare vector, BM25, hybrid and two graph-assisted retrieval methods",
            rag_comparison,
        ),
        (
            "semantic-review-study",
            "Test source review against seeded extraction errors",
            semantic_review_study,
        ),
    ]:
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--config", default="configs/workflow.yaml")
        command.set_defaults(func=func)
        if name == "assess":
            command.add_argument("--input", required=True)
            command.add_argument(
                "--modules",
                nargs="+",
                choices=["hypertension", "vision", "hearing", "blackout", "diabetes"],
            )
        if name == "assess-suite":
            command.add_argument(
                "--manifest",
                default="data/cases/red_flag_experiment/manifest.json",
            )
        if name in {"assess", "assess-suite", "demo"}:
            command.add_argument("--output-dir")
        if name == "verify-run":
            command.add_argument("--run-dir", required=True)
        if name == "benchmark":
            command.add_argument("--gold", default="data/cases/gold/workflow_expectations.json")
            command.add_argument("--output", default="outputs/evaluation/workflow_metrics.json")
        if name == "retrieval-study":
            command.add_argument("--gold", default="data/cases/gold/indicator_queries.json")
            command.add_argument("--output", default="outputs/evaluation/indicator_retrieval.json")
            command.add_argument("--backend", choices=["offline", "chroma"], default="offline")
        if name == "judgment-study":
            command.add_argument("--gold", default="data/cases/gold/workflow_expectations.json")
            command.add_argument("--output", default="outputs/evaluation/model_judgment.json")
            command.add_argument("--limit", type=int, choices=range(1, 101), default=5)
            command.add_argument("--case-ids", nargs="+", default=None)
        if name == "reasoning-study":
            command.add_argument("--gold", default="data/cases/gold/workflow_expectations.json")
            command.add_argument("--output", default="outputs/evaluation/reasoning_study")
            command.add_argument("--limit", type=int, default=None)
        if name == "rag-comparison":
            command.add_argument("--indicators", default="data/cases/gold/indicator_queries.json")
            command.add_argument("--complex-notes", default="data/cases/gold/complex_notes.json")
            command.add_argument("--output", default="outputs/evaluation/rag_comparison")
            command.add_argument("--backend", choices=["offline", "chroma"], default="offline")
        if name == "semantic-review-study":
            command.add_argument("--gold", default="data/cases/gold/semantic_review_cases.json")
            command.add_argument("--output", default="outputs/evaluation/semantic_review.json")
    from occupational_fitness_rag.cli import (
        cmd_evaluate_extraction,
        cmd_prepare_cases,
        cmd_retrieve,
    )

    prepare = sub.add_parser(
        "prepare-cases", help="Regenerate the original ten-case extraction baseline"
    )
    prepare.add_argument("--input-dir", default="data/cases/nurse_notes")
    prepare.add_argument("--intake-output", default="data/cases/processed/intake_results.jsonl")
    prepare.add_argument(
        "--structured-output", default="data/cases/processed/structured_cases.jsonl"
    )
    prepare.add_argument("--condition-output", default="data/cases/processed/condition_maps.jsonl")
    prepare.set_defaults(func=cmd_prepare_cases)
    evaluate = sub.add_parser(
        "evaluate-extraction", help="Evaluate the supplied extraction gold set"
    )
    evaluate.add_argument("--predictions", default="data/cases/processed/intake_results.jsonl")
    evaluate.add_argument("--gold", default="data/cases/gold/structured_cases.jsonl")
    evaluate.set_defaults(func=cmd_evaluate_extraction)
    legacy = sub.add_parser(
        "legacy-retrieve", help="v0.2 single-category Chroma retrieval contract"
    )
    legacy.add_argument("--config", default="configs/rag.yaml")
    legacy.add_argument("--rule-result", required=True)
    legacy.add_argument("--output")
    legacy.set_defaults(func=cmd_retrieve)
    args = parser.parse_args()
    try:
        result = args.func(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, FileNotFoundError, FileExistsError, RuntimeError) as exc:
        parser.exit(2, f"fitness-rag: {exc}\n")


if __name__ == "__main__":
    main()
