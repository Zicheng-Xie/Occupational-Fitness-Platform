"""Materialize byte-pinned research sources in a separate, new project directory."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "outputs/reproducibility/local_research_20261213"


def materialize(destination, snapshot=SNAPSHOT):
    destination = Path(destination).expanduser().resolve()
    if destination.exists() or destination.is_relative_to(ROOT) or ROOT.is_relative_to(destination):
        raise ValueError("Choose a new directory outside the current checkout")
    snapshot = Path(snapshot)
    if not snapshot.is_absolute():
        snapshot = ROOT / snapshot
    snapshot = snapshot.resolve()
    if not snapshot.is_relative_to(ROOT / "outputs/reproducibility"):
        raise ValueError("Snapshot must be inside outputs/reproducibility")
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    for row in manifest["files"]:
        path = Path(row["path"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Invalid relative snapshot path")
        source = snapshot / "files" / path
        if hashlib.sha256(source.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Snapshot fingerprint mismatch: {path}")
    ignore = shutil.ignore_patterns(".git", ".venv", ".runtime", "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", ".DS_Store")
    shutil.copytree(ROOT, destination, ignore=ignore, symlinks=True)
    for row in manifest["files"]:
        target = destination / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(snapshot / "files" / row["path"], target)
    print(f"Research copy created at {destination}")
    print("Install dependencies in that copy before running; no inference was started.")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination")
    parser.add_argument("--snapshot", default=str(SNAPSHOT), help="Research snapshot directory; defaults to the original20261213 snapshot")
    args = parser.parse_args()
    materialize(args.destination, args.snapshot)
