"""Post-completion audit; never imported by an inference worker."""
import json
from collections import Counter
from pathlib import Path
from tools import run_aftd100_prerouting_reuse as run

OUT = run.OUT
ROOT = run.exp.ROOT
DEST = ROOT / "ccfa-workfiles/experiments/prerouting-result-analysis"
read = run.exp.read
assert (OUT / "inference_complete.json").exists()
assert read(OUT / "progress.json")["status"] == "completed"
manifest = read(OUT / "manifest.json")
audit = {"completed_at": read(OUT / "progress.json")["updated_at"], "groups": [], "routing": [], "failures": []}
for model in manifest["models"]:
    mid = model["id"]
    for k in manifest["top_ks"]:
        group = read(OUT / mid / f"top{k}" / "results.json")
        checks = Counter()
        for row in group["rows"]:
            folder = OUT / mid / f"top{k}" / "records" / row["case_id"]
            a, b = (read(folder / (arm + ".json")) for arm in ("baseline", "prerouted"))
            checks["identical_payload"] += a["payload"] == b["payload"]
            checks["identical_initial_request"] += a["request"] == b["request"]
            checks["identical_final_attempt_request"] += a["attempts"][-1]["request"] == b["attempts"][-1]["request"]
            checks["different_predictions_including_failures"] += row["baseline"]["fitness"] != row["prerouted"]["fitness"]
            if b["status"] == "failed":
                audit["failures"].append({"model": mid, "top_k": k, "case_id": row["case_id"], "errors": [a.get("error") for a in b["attempts"]]})
        audit["groups"].append({"model": model["name"], "top_k": k, "summary": group["summary"], "paired_changes": group["paired_changes"], "checks": dict(checks), "class_recall": {c: {"n": sum(r["reference"]==c for r in group["rows"]), "correct": sum(r["reference"]==c and r["prerouted"]["fitness"]==c for r in group["rows"])} for c in ("yes", "no", "undetermined")}})
    routes = [read(p) for p in (OUT / mid / "routing").glob("*/routing.json")]
    rejected, issues, branch = Counter(), Counter(), Counter()
    for r in routes:
        intake = r["case"]["extraction_metadata"]
        rejected.update(i["reason"] for i in intake.get("withheld", []))
        issues.update(i["kind"] for i in intake.get("semantic_review", {}).get("issues", []))
        requests = [i for i in r["rule_result"]["rag_requests"] if i["request_type"] == "triggered_rule_evidence"]
        branch["no_triggered_and_narrative" if not requests and r["rule_result"]["internal_metadata"].get("narrative_context") else "other"] += 1
    audit["routing"].append({"model": model["name"], "cases": len(routes), "routes": dict(Counter(r["clinical_route"] for r in routes)), "evidence_modes": dict(Counter(r["evidence_mode"] for r in routes)), "fallback_branch": dict(branch), "intake_status": dict(Counter(r["case"]["extraction_metadata"].get("status") for r in routes)), "semantic_status": dict(Counter(r["case"]["extraction_metadata"].get("semantic_review", {}).get("status") for r in routes)), "rejected_proposals": dict(rejected), "review_issues": dict(issues), "mean_routing_seconds": sum(r["seconds"] for r in routes)/len(routes)})
assert len(audit["groups"]) == 8
assert sum(g["checks"]["identical_payload"] for g in audit["groups"]) == 800
assert sum(g["checks"]["identical_initial_request"] for g in audit["groups"]) == 800
assert sum(r["fallback_branch"].get("no_triggered_and_narrative", 0) for r in audit["routing"]) == 400
(DEST / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"groups": 8, "identical_payload_and_initial_requests": 800, "no_triggered_rules_and_narrative": 400, "failures": len(audit["failures"])}, ensure_ascii=False))
