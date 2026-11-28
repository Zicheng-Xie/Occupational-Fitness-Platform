# Main synchronization validation — 2026-11-29

This synchronization starts from main commit
`f0359cd8ab2d947badb91516e130d6314ecc7c79`. It preserves the integrated clinical
workflow, clinical PDF form adapters, default Qwen3 14B settings, architecture
diagram and upstream-only documentation. It adds the Mac adapters, experimental
review/highlight implementation and the saved seven-condition experiment results.
Historical root presentation exports removed by main are not reintroduced.

## Checks performed

- Merged-tree Python regression: **1,031 passed, 6 failed**. The same six failures
  were reproduced using the original main source/configuration and original main
  versions of the affected tests. The failures are not counted as passing.
- Frontend JavaScript tests: **12 passed**.
- Seven-group statistics checks cover counts, binary exclusions/formulas,
  common cohorts, disease filters and per-case screening explanations.
- Top5 audit export verifies SHA-256 for each referenced review record and batch
  manifest before publishing 1,126 curated files in a compressed archive.
- Top10 source fingerprints and seven-group summary totals are checked against
  the saved comparison JSON. No inference or new experimental condition is run.
- English-language checking explicitly permits the owner-requested Chinese Mac
  guide and local research displays. Thirteen older frozen experimental audit
  files still contain non-English model text. Their original content is retained.

## Reproduced baseline failures

| Test | Observed reason on original main |
|---|---|
| `test_existing_synthetic_case_can_run_through_experiment_endpoint` | An exact-evidence response lacks `embedding_model` metadata expected by the experiment response adapter. |
| `test_review_precedes_rules_and_rag_without_extra_model_route[file]` | File verification emits an additional semantic-review event compared with the existing assertion. |
| `test_standard_workflow_preserves_model_review_and_deterministic_routing` | Test expects extraction enabled; the integrated main profile disables it by default. |
| `test_current_insulin_transition_keeps_history_separate_from_current_treatment` | Deterministic intake leaves the narrative diabetes-present field unknown. |
| `test_medium_length_note_uses_passage_ids_for_source_review` | Deterministic intake leaves the narrative treatment category unknown. |
| `test_guideline_highlight_view_preserves_original_and_adds_yellow_annotation` | The test retains an annotation without a live page owner under the installed PyMuPDF version. |

These findings need separate compatibility/clinical-extraction work. Publication
does not certify a fully green CI pipeline or independent clinical accuracy.
Byte-pinned historical experiment source and evidence files are not reformatted
or silently rebound merely to satisfy current formatting conventions.
