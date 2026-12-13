"""Score treatments against immutable historical controls, after800 new judgments."""
from tools import run_aftd100_prerouting_paired as exp
from tools import score_aftd100_prerouting_paired as scorer
from tools.run_aftd100_prerouting_reuse import OUT, wrapper_sources


def main():
    exp.OUT = scorer.OUT = OUT
    manifest = exp.read(OUT / "manifest.json")
    assert wrapper_sources() == manifest["wrapper_sources"]
    scorer.ensure_finished(manifest)
    for control in manifest["historical_controls"]:
        path = OUT / control["model_id"] / f"top{control['top_k']}" / "records" / control["case_id"] / "baseline.json"
        assert exp.pin(path) == control["source_sha256"], "Historical prediction changed"
    scorer.score(reference_usage="Offline only after ALL800 treatment judgments attempted; baseline is immutable historical output; no reference or historical prediction enters treatment prompts")


if __name__ == "__main__":
    main()
