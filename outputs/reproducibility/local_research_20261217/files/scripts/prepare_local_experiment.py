"""Prepare a fresh local experiment contract without rewriting historical pins.

Run with the main project interpreter and pass a new experiment output directory.
Model names, prompts, evidence budgets and patient inputs are retained verbatim.
"""

import argparse
import json
import subprocess
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import yaml

from occupational_fitness_rag.platform_support import environment_python

ROOT = Path(__file__).resolve().parents[1]


def installed_version(environment, package):
    command = [
        str(environment_python(ROOT / ".runtime" / environment)),
        "-c",
        "import importlib.metadata,sys; print(importlib.metadata.version(sys.argv[1]))",
        package,
    ]
    return subprocess.check_output(command, text=True).strip()


def prepare(source, destination, output, device):
    source, destination, output = [Path(p).resolve() for p in (source, destination, output)]
    if destination.exists() or output.exists():
        raise ValueError("Choose a new configuration file and a new output directory")
    if not output.is_relative_to(ROOT / "outputs/experiments"):
        raise ValueError("New experiment output must be inside outputs/experiments")
    if not destination.is_relative_to(ROOT):
        raise ValueError("Configuration must remain inside the project")
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
    endpoint = config.get("endpoint", "http://127.0.0.1:11434").rstrip("/")
    # Reuse the project's loopback-only policy before querying runtime metadata.
    from occupational_fitness_rag.llm import require_local_url

    endpoint = require_local_url(endpoint)
    opener = build_opener(ProxyHandler({}))
    with opener.open(endpoint + "/api/version", timeout=10) as response:
        version = json.load(response)["version"]
    with opener.open(endpoint + "/api/tags", timeout=10) as response:
        inventory = {m["name"]: m["digest"] for m in json.load(response)["models"]}

    def model_digest(name):
        canonical = name if ":" in name else name + ":latest"
        if canonical not in inventory:
            raise ValueError("Required model is not installed: " + canonical)
        return inventory[canonical]

    def bind(value):
        if isinstance(value, list):
            return [bind(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: bind(child) for key, child in value.items()}
        if "expected_runtime_version" in result:
            result["expected_runtime_version"] = version
        if "expected_model_digests" in result:
            result["expected_model_digests"] = {
                name: model_digest(name) for name in result["expected_model_digests"]
            }
        for digest_key, name_key in (
            ("graph_model_digest", "graph_model"),
            ("embedding_model_digest", "embedding_model"),
            ("expected_model_digest", "model"),
        ):
            if digest_key in result and name_key in result:
                result[digest_key] = model_digest(result[name_key])
        if "device" in result and str(result["device"]).startswith("cuda"):
            result["device"] = device
            result["use_fp16"] = False
        if "expected_versions" in result and "torch" in result["expected_versions"]:
            result["expected_versions"]["torch"] = installed_version("flag_gpu", "torch")
        if "checkpoint_receipt" in result:
            result["checkpoint_receipt"] = str(
                ROOT / ".runtime/cache/models/bge_download_receipt.json"
            )
        if "tokenizer_cache" in result:
            result["tokenizer_cache"] = ".runtime/tokenizers"
        return result

    config = bind(config)
    if "output" in config or not {"experiment_identity", "config"} <= config.keys():
        config["output"] = output.relative_to(ROOT).as_posix()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.suffix == ".json":
        destination.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    else:
        destination.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    print(f"Prepared {destination.relative_to(ROOT)} for Ollama {version}; output is fresh.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    args = parser.parse_args()
    prepare(args.source, args.destination, args.output, args.device)
