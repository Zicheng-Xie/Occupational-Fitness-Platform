#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
if [[ ! -x .venv/bin/python ]]; then
    echo "Run bash scripts/bootstrap_macos.sh first." >&2
    exit 1
fi
echo "Default review URL: http://127.0.0.1:8781/refinement/index.html"
exec .venv/bin/python -m tools.serve_retrieval_judgments --output .runtime/review-macos "$@"
