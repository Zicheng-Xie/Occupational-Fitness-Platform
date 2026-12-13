#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
export JAVA_HOME="$project_root/.runtime/java/current"
if [[ ! -x "$JAVA_HOME/bin/java" || ! -x .runtime/neo4j/server/bin/neo4j ]]; then
    echo "The local Java/Neo4j installation is missing; see docs/macos_setup.md." >&2
    exit 1
fi
exec .runtime/neo4j/server/bin/neo4j "${1:-console}"
