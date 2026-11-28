"""Download the model assets used by native experiments into the project cache."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from urllib.request import urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".runtime/cache"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def bge():
    from huggingface_hub import snapshot_download

    revision = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
    directory = CACHE / "models/bge-reranker-v2-m3"
    snapshot_download(
        "BAAI/bge-reranker-v2-m3",
        revision=revision,
        local_dir=directory,
        allow_patterns=["*.json", "*.model", "model.safetensors", "README.md"],
        max_workers=4,
    )
    if not (directory / "model.safetensors").is_file():
        raise ValueError("BGE checkpoint weights are missing")
    receipt = {
        "repo_id": "BAAI/bge-reranker-v2-m3",
        "revision": revision,
        "completed": True,
        "local_dir": str(directory),
        "files": {
            p.relative_to(directory).as_posix(): sha(p)
            for p in directory.rglob("*")
            if p.is_file() and ".cache" not in p.parts
        },
    }
    (CACHE / "models/bge_download_receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
    )


def docling():
    executable = ROOT / ".runtime/retrieval_extensions/bin/docling-tools"
    subprocess.run(
        [
            str(executable),
            "models",
            "download",
            "layout",
            "tableformer",
            "--output-dir",
            str(CACHE / "docling_models"),
        ],
        check=True,
    )


def tokenizers():
    config = yaml.safe_load(
        (ROOT / "configs/experiments/external_graph_retrieval_v3.yaml").read_text()
    )
    directory = ROOT / ".runtime/tokenizers"
    directory.mkdir(parents=True, exist_ok=True)
    for encoding in ("cl100k_base", "o200k_base"):
        url = f"https://openaipublic.blob.core.windows.net/encodings/{encoding}.tiktoken"
        name = hashlib.sha1(url.encode()).hexdigest()
        expected = config["tokenizer_sha256"][name]
        target = directory / name
        if target.exists() and sha(target) == expected:
            continue
        temporary = target.with_suffix(".download")
        with urlopen(url, timeout=600) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if sha(temporary) != expected:
            raise ValueError("Tokenizer checksum mismatch: " + encoding)
        temporary.replace(target)
        print("Verified tokenizer:", encoding, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("bge", "docling", "tokenizers"))
    args = parser.parse_args()
    os.environ.setdefault("HF_HOME", str(CACHE / "huggingface"))
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    for name, action in (("bge", bge), ("docling", docling), ("tokenizers", tokenizers)):
        if args.only is None or args.only == name:
            action()
