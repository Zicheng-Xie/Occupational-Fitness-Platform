# Main synchronization validation — 2026-12-14

Prepared from main `2031f5244e81601e30a3c62f82203819f3dfea15`. Publication includes the available local research code, synthetic case inputs, frozen evidence, completed and partial experiment records, source snapshots, explanatory HTML and the updated README method figure.

## Integration

- Preserved main's clinical PDF intake/finalization, guideline highlights, report presentation, UI and Qwen3 14B production configuration. The older local UI was not copied over these features.
- Integrated exact-binding metadata, API retrieval invocation reporting and current-insulin transition handling while retaining upstream extraction patterns.
- Preserved existing tests and added previously absent local tests/helpers. Removed duplicate imports introduced during this merge.
- Corrected compatibility assertions for the declared production profile and source-review replay; retained the PyMuPDF annotation's live page owner. Exact binding reports zero semantic ranking calls instead of being conflated with semantic search.
- Source formatting and import cleanup apply to the integrated source tree. The original byte-pinned research sources remain intact in `outputs/reproducibility/local_research_20261213/`, with per-file SHA-256 and an isolated materialization command. Original experiment requests, responses, labels and recorded outcomes were not rewritten.
- No remote-only repository paths were removed. Existing upstream paths absent from the local folder remain in the Git tree.

## Observed checks

| Check | Result |
|---|---|
| Full integrated Python regression, Python 3.12 | **1,170 passed**, five dependency deprecation warnings |
| Frontend JavaScript regression | **12 passed** |
| Ruff check: src, tests, scripts, examples | Passed |
| Ruff format check: same scope | Passed |
| Research snapshot versus Qwen3.6 D2 source pins | **52/52 matched** |
| Snapshot versus Qwen3.5 screened D2 source pins | **56/56 matched** |
| Snapshot versus Qwen3.5 direct D2 source pins | **56/56 matched** |
| Credential-pattern scan of candidate new/changed files | No matching access-token/private-key patterns |
| Main tree identity before overlay | Reconstructed index matched `22b22e9ae35943b2dd6d5d052057b1fc8a31d09c` |

The first integrated test run had four compatibility failures; the final run above follows the API reporting/test-lifetime fixes. Pass counts are not model accuracy. Language checking applies to the English product surface; explicitly localized Chinese documentation, research displays/tests and byte-frozen research evidence are excluded and remain unchanged in language.

## Results published without re-inference

| D2 path | Actual paired baseline | Final reference agreement | Corrected / regressed |
|---|---:|---:|---:|
| Qwen3.6 27B Q8, full-Top10 direct lineage after M1/A | A 84/100 | 95/100 | 12 / 1 |
| Qwen3.5 9B Q4, full-Top10 direct | Direct 65/100 | 83/100 | 20 / 2 |
| Qwen3.5 9B Q4, screened originals | Screened 70/100 | 85/100 | 20 / 5 |

These are the same 100 synthetic development cases, with engineering reference labels. This publication does not start model inference, use labels as model inputs, establish clinical validity or represent an independent held-out evaluation. Partial earlier explorations remain partial.

Machine caches, process state, virtual environments, model weights and personal drafts are excluded. Existing frozen evidence is retained byte-for-byte; original divergent local application files are also preserved in the research snapshot rather than silently discarding either implementation.
