#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
port=8000
workflow="configs/workflow.yaml"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --offline) workflow="configs/workflow.offline.yaml"; shift ;;
        --config) workflow="${2:?Provide a workflow configuration}"; shift 2 ;;
        --port) port="${2:?Provide a port}"; shift 2 ;;
        *) echo "Usage: bash scripts/start_workspace.sh [--offline] [--config FILE] [--port PORT]" >&2; exit 2 ;;
    esac
done
if [[ ! -x .venv/bin/python ]]; then
    echo "Run bash scripts/bootstrap_macos.sh first." >&2
    exit 1
fi
export FITNESS_WORKFLOW_CONFIG="$workflow"
echo "Occupational Fitness Platform: http://127.0.0.1:$port"
exec .venv/bin/python -m uvicorn occupational_fitness_rag.api:app --host 127.0.0.1 --port "$port"
