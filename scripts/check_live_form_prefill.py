"""Run synthetic notes through the real model AND web prefill path; no final approval."""

import json
from pathlib import Path

from occupational_fitness_rag.pipeline.workflow import OccupationalFitnessWorkflow
from occupational_fitness_rag.web.jobs import AssessmentJobs


def main():
    root = Path(__file__).resolve().parents[1]
    workflow = OccupationalFitnessWorkflow(root / "configs/workflow.yaml")
    output = root / "outputs/runs-live-prefill"
    jobs = AssessmentJobs(workflow, output_root=output)
    cases = json.loads((root / "data/cases/form_prefill_live.json").read_text(encoding="utf-8"))
    rows = []
    try:
        for case in cases:
            job = jobs.submit(case["text"].encode(), case["id"], ".txt", ["hearing", "vision"])
            jobs.futures[job["job_id"]].result(timeout=600)
            result = jobs.get(job["job_id"])
            model = result.get("model_judgment") or {}
            row = {
                **case,
                "status": result["status"],
                "model_status": result.get("model_judgment_status"),
                "model_error": result.get("model_judgment_error"),
                "model_decisions": model.get("form_decisions", []),
                "prefill_value": result.get("form_suggestions", {}).get(case["field"]),
                "prefill_evidence": result.get("form_review_items", {}).get(case["field"]),
                "run_id": result.get("run_id"),
            }
            rows.append(row)
            output.mkdir(parents=True, exist_ok=True)
            (output / "comparison.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(case["id"], row["model_status"], row["prefill_value"], flush=True)
    finally:
        jobs.close()


if __name__ == "__main__":
    main()
