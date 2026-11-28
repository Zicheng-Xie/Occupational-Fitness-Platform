#!/usr/bin/env bash
# Keep Python, tools and package caches within this project.
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
experiments=false
models=false
for argument in "$@"; do
    case "$argument" in
        --experiments) experiments=true ;;
        --models) models=true ;;
        *) echo "Usage: bash scripts/bootstrap_macos.sh [--experiments] [--models]" >&2; exit 2 ;;
    esac
done
mkdir -p .runtime/downloads .runtime/tools
export UV_CACHE_DIR="$project_root/.runtime/uv-cache"
export UV_PYTHON_INSTALL_DIR="$project_root/.runtime/python"
export UV_SYSTEM_CERTS=true
export UV_HTTP_RETRIES=6
uv="$project_root/.runtime/tools/uv"
if [[ ! -x "$uv" ]]; then
    curl --fail --location --retry 3 https://astral.sh/uv/install.sh -o .runtime/downloads/uv-install.sh
    UV_UNMANAGED_INSTALL="$project_root/.runtime/tools" sh .runtime/downloads/uv-install.sh
fi
"$uv" python install 3.12 --no-bin
if [[ ! -x .venv/bin/python ]]; then
    "$uv" venv .venv --python 3.12 --seed
fi
"$uv" pip install --python .venv/bin/python -e '.[dev,api,chroma,review,rerank]'
if "$experiments"; then
    for environment in lightrag graphrag retrieval_extensions flag_gpu; do
        interpreter=".runtime/$environment/bin/python"
        if [[ ! -x "$interpreter" ]]; then
            "$uv" venv ".runtime/$environment" --python 3.12 --seed
        fi
        "$uv" pip install --python "$interpreter" -e . -r "requirements/macos/$environment.in"
        "$uv" pip freeze --exclude-editable --python "$interpreter" > "requirements/macos/$environment.lock.txt"
    done
    .venv/bin/python scripts/download_native_models.py
fi
if "$models"; then
    open -a Ollama
    curl --noproxy '*' --fail --retry 20 --retry-connrefused --retry-delay 1 \
        http://127.0.0.1:11434/api/tags
    ollama pull nomic-embed-text:latest
    ollama pull llama3:8b
fi
echo "Ready: bash scripts/start_workspace.sh (or add --offline)."
