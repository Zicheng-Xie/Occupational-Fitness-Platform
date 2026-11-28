# Local-model evidence-budget and screening experiments

Published on 2026-11-29 from the saved 2026-11-26 result snapshot. This update does
not run new inference. The integrated clinical workflow and its clinical PDF form
adapters are retained alongside these separate research tools.

## Dataset and fixed settings

- 200 synthetic cases (`CX-LONG-001` through `CX-LONG-200`) yield 280 evaluation
  options: 240 single-module options (48 each for hearing, vision, hypertension,
  blackout and diabetes) and 40 whole-case options. They share 40 scenario families;
  these are not 280 independent patients.
- Retrieval: `PageIndex + RRF predicate navigation / Literal facets`, method ID
  `pageindex_rrf_predicate_navigation__literal_facets`.
- Evidence policy: `strict_topk` / Exact Top K only (legacy). This is separate
  from the review panel's restored sentence-paired binary navigation mode.
- Four model/quantization variants use Top5 directly. Qwen3.6 27B Q8 also has
  Top10 direct and Top10 screened arms; Qwen3.5 9B Q4 adds a screened arm.
- Screening records a keep/remove decision, case-linked explanation and source
  identity for every returned candidate. It does not fix how many to keep. Only
  retained complete originals plus the original note enter the final model call;
  selector explanations and reference labels are not added to that call.
- Top10 means up to ten actual originals, not ten fabricated or padded results.
  The latest 9B Q4 run received 2,512 candidates, retained 2,010 and removed 502.

## Saved results

The [seven-group HTML](../outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview)
and [comparison JSON](../outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/seven_experiment_comparison.json)
contain distributions, per-option reasons, screening choices, paired comparisons,
and binary confusion counts. See the README for the seven-group result table.

The best observed valid-result agreement is Qwen3.6 27B Q8 Top5: 205/280
(73.21%). The new Qwen3.5 9B Q4 screened arm is 177/280 (63.21%), compared
with 167/278 (60.07%) for its Top5 arm; these are different evidence budgets,
not a matched Top10 screening ablation. Its Top10 direct baseline has not run.
On the Qwen3.6 Top10 pair's common 278 valid options, direct judgment matches
198/278 references (71.22%) and screening matches 196/278 (70.50%); the saved
results do not establish a screening improvement.

Qwen3.5 9B Q8 Top10 is held pending a further owner instruction. A preliminary
selection exists, but there are no valid Q8 Top10 assessment results. It is not an
eighth completed experiment. Failed results in other arms remain failures.

## Metrics and reference status

The frozen labels in `data/cases/gold/complex_long_200.json` are authored
engineering expectations (`independent_clinical_gold: false`), pending clinical
review. Conditional eligibility maps to Yes while retaining its prerequisites;
restriction outcomes map to No, and missing decisive information maps to
undetermined. Reference agreement is not independently measured clinical accuracy.

Three-label agreement uses Yes, No and undetermined. The report provides both
valid-result and all-280 denominators, plus a common 276-valid-option comparison.
For binary tables, No is positive: TP=reference No/model No, TN=reference
Yes/model Yes, FP=reference Yes/model No, FN=reference No/model Yes. Only the
158 reference Yes/No options are eligible. Model-undetermined and failed outputs
are separately excluded and counted, with decided coverage shown. The common
binary comparison has 63 options. Zero-denominator metrics are undefined, not
zero or 100%. A conditional zero FNR does not establish zero overall missed risk.

The original Qwen3.6 selector had 25 failed quote validations; indexed-sentence
retries recovered them with exact source binding. Original failed observations
and the changed recovery protocol remain in the audit. The final seven-group
snapshot still includes one failed direct and one failed screened 27B assessment.

## Audit records and reproduction

The saved report embeds its display data and opens without Ollama. New inference
and dynamically highlighted PDF citations require the Python review service.
The [Top5 audit archive](../outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records.zip)
and its [SHA-256 manifest](../outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records_manifest.json)
contain only referenced review JSON, batch manifests and model-size metadata,
not model weights, credentials, dependency environments or other runtime caches.
From the project root, restore without overwriting existing local records:

```bash
unzip -n outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records.zip
.venv/bin/python -m tools.serve_retrieval_judgments --output .runtime/review-macos --read-only
```

Then open
`http://127.0.0.1:8781/refinement/judgment_statistics_280/index.html#seven-overview`.
Top10 raw input/selection/assessment records are published directly under
`outputs/experiments/complex_234_refinement_20261029/top10_screening/` and
`top10_small_models/`. Their saved provenance identifies their original execution;
restoring the Top5 service records does not import Top10 runs into that service.
The full local review cache and unsaved historical attempts are not part of this
curated archive. Embedded reports retain the published Top10 explanations.

`tools/export_local_review_snapshot.py` rebuilds the archive only after checking
every referenced record fingerprint. `tools/report_seven_local_experiments.py`
validates the latest screened records and aggregates the preserved six-arm data.
Earlier report builders are incremental: use their existing saved inputs and
curated audit records rather than starting with an empty output directory.
Historical manifests pin source, prompt and model fingerprints. Reproduction on
a different environment may require a separately versioned experiment instead
of changing those historical pins or resuming an old run with new code.

The [PDF highlighter](pdf_evidence_highlights.md) marks verified original excerpts
within source bounds and retains unhighlighted context. A located quotation is
not proof that its clinical interpretation is correct. The original guideline
PDF is not rewritten.
