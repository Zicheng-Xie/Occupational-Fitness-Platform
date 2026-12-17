#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
node_executable=".runtime/node/bin/node"
if [[ ! -x "$node_executable" ]]; then
    node_executable="$(command -v node)"
fi
exec "$node_executable" --test tests/retrieval_judgment_client.test.cjs
