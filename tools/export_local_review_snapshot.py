"""Export only hash-verified Top-5 review records referenced by the saved report."""

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280"


def main():
    data = json.loads((REPORT / "data.json").read_text())
    comparison = data["comparison"]
    pins = list(data["source_manifests"])
    for key in ("nine_manifest", "q8_manifest", "q4_manifest"):
        pins.append(comparison[key])
    for rows in (data["rows"], comparison["nine_rows"], comparison["q8_rows"], comparison["q4_rows"]):
        pins.extend({"path": r["record_path"], "sha256": r["record_sha256"]} for r in rows)

    files = {}
    for pin in pins:
        relative = Path(pin["path"])
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] != ".runtime":
            raise ValueError("Snapshot accepts only project-relative runtime audit records")
        source = ROOT / relative
        if not source.resolve().is_relative_to((ROOT / ".runtime").resolve()):
            raise ValueError("Snapshot path escapes the runtime audit directory")
        content = source.read_bytes()
        if hashlib.sha256(content).hexdigest() != pin["sha256"]:
            raise ValueError(f"Source fingerprint changed: {relative}")
        files[relative.as_posix()] = content

    size_record = ".runtime/model-disk-sizes-20261119.json"
    files[size_record] = (ROOT / size_record).read_bytes()
    target = REPORT / "top5_review_records.zip"
    manifest = {
        "purpose": "Portable audit records for the four saved Top-5 model runs",
        "contains_model_weights": False,
        "contains_runtime_dependencies": False,
        "restore_from_project_root": "unzip -n outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records.zip",
        "files": [{"path": p, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
                  for p, b in sorted(files.items())],
    }
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, content in sorted(files.items()):
            info = zipfile.ZipInfo(path, date_time=(2026, 11, 26, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    manifest["archive_sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    (REPORT / "top5_review_records_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"files": len(files), "archive_bytes": target.stat().st_size,
                      "sha256": manifest["archive_sha256"]}))


if __name__ == "__main__":
    main()
