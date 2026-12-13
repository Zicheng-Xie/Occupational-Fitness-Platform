import json
from copy import deepcopy

import pytest

from occupational_fitness_rag.evaluation import comparative_correction_repaired as m
from tests.test_q36_comparative import resolution
from tests.test_q36_correction import payload, prediction


def raw(v):
    return {
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 10,
        "message": {"content": json.dumps(v)},
    }


def request():
    return m.prior.build_request(
        payload(), "test", len, audit={}, incumbent=prediction(), alternative=prediction(), cap=100
    )


def test_fixed_keys_require_both_p_and_q_no_duplicates():
    v = resolution()
    lst = v.pop("comparisons")
    v["comparisons"] = {
        x["proposal"]: {k: z for k, z in x.items() if k not in ["proposal", "disposition"]}
        for x in lst
    }
    assert m.FixedResolution.model_validate(v)
    del v["comparisons"]["Q"]
    with pytest.raises(ValueError):
        m.FixedResolution.model_validate(v)


def test_schema_constrains_each_index_not_just_list_size():
    schema = m.FixedResolution.model_json_schema()
    assert schema["$defs"]["ComparisonBody"]["properties"]["claim_indices"]["items"]["minimum"] == 1
    with pytest.raises(ValueError):
        m.ComparisonBody(module="blackout", claim_indices=[0], category_reason="test")


def test_zero_based_legacy_index_preserves_response_and_binds_claim_one():
    v = resolution()
    for c in v["comparisons"]:
        c["claim_indices"] = [0]
    original = deepcopy(v)
    result = m.replay_legacy(raw(v), payload(), request())
    assert result["review"]["fitness"] == "undetermined"
    assert all(x["claim_indices"] == [1] for x in result["comparisons"])
    assert v == original and result["legacy_response_unchanged"] == original
    assert result["normalization"]


def test_ambiguous_positive_indices_are_never_shifted():
    result = m.replay_legacy(raw(resolution()), payload(), request())
    assert not result["normalization"]


def test_mixed_index_bases_are_rejected_not_guessed():
    v = resolution()
    v["comparisons"][0]["claim_indices"] = [0, 1]
    with pytest.raises(ValueError, match="Mixed or invalid"):
        m.replay_legacy(raw(v), payload(), request())


def test_legacy_duplicate_p_is_not_fabricated_into_q():
    v = resolution()
    for c in v["comparisons"]:
        c.update(proposal="P", claim_indices=[0])
    with pytest.raises(ValueError, match="Compare each historical"):
        m.replay_legacy(raw(v), payload(), request())


def test_zero_based_fix_does_not_relax_unknown_for_definite_category():
    v = resolution("clear_unconditional", "unknown")
    for c in v["comparisons"]:
        c["claim_indices"] = [0]
    with pytest.raises(ValueError, match="Definite module"):
        m.replay_legacy(raw(v), payload(), request())


def test_new_comparison_agreement_is_derived_not_trusted_from_model():
    v = resolution()
    lst = v.pop("comparisons")
    v["comparisons"] = {
        x["proposal"]: {k: z for k, z in x.items() if k not in ["proposal", "disposition"]}
        for x in lst
    }
    result = m.validate_fixed(v, payload(), prediction(), prediction())
    assert {c["disposition"] for c in result["comparisons"]} == {"reject_category"}


def test_worker_reference_isolation_and_replay_has_no_score_input(tmp_path):
    import subprocess
    import sys

    code = """
from pathlib import Path
import sys
from tools import run_aftd100_q36_repaired as e
r=Path(sys.argv[1]);e.ROOT=r;e.OUT=r/'outputs/d2'
p=r/'outputs/d/results.json';p.parent.mkdir(parents=True);p.write_text('{}')
a=r/'reference/answer_key.json';a.parent.mkdir();a.write_text('{}')
e.protect()
for f in [p,a]:
 try:f.read_text()
 except PermissionError:continue
 raise AssertionError('Reference/score read was allowed')
"""
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
