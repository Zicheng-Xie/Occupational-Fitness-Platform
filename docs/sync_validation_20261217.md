# Main synchronization validation — 2026-12-17

Base main: `0e031a15b1b396562206e787667d292947063fe0`.

This update publishes the local research progress since the previous synchronization: the new 14 December synthetic cohort and references; completed 79% screened-D2 and 94% deduplicated-D2 records; latency, JSON and prefix explorations; the audit-first/4B implementation and paused partial results; full-flow dashboards; research protocols and diagrams. Earlier sources and production-only repository paths remain present.

## Preserved pause state

- Original 100 audit-first run: 62 complete terminal records; partial case 63 retained. No reference scoring has started. Over the completed 62, mean 439.369s, median 371.535s, p90 802.855s, max 952.582s; 20/62 cases exceed 600s. This is partial timing, not complete 100 performance or accuracy.
- New 100 prefix run: 9 terminal records and partial case 10 preserved. No reference scoring has started.
- Both persistent pause markers are retained. No inference, scoring or automatic resume was started by synchronization.

## Integration and reproducibility

A separate Git worktree starts from current remote main. Unchanged older local production sources were not overlaid onto integrated main. The two changed shared tools were merged against their prior byte-pinned local source base without conflicts; new research modules and helpers were added. No remote-only files were deleted.

`outputs/reproducibility/local_research_20261217/` preserves 568 local research sources byte-for-byte alongside the prior 20261213 snapshot. This retains implementations matching the saved experimental source hashes while main keeps the integrated clinical UI/profile. Only integrated new modules/tests were formatted for repository conventions. The materializer accepts `--snapshot` and retains its original default.

Historical totals add cohort-specific retrieval once and account for upstream dependencies. Old retrieval is a recorded lower bound; 95% D2 includes development trials. Small pilots and partial runs remain archived but do not enter the complete 100 table. Offline 93/100 remains a replay estimate, not newly executed inference.

## Observed checks

| Check | Result |
|---|---|
| Full integrated Python regression | **1,192 passed**, five existing dependency deprecation warnings |
| Frontend regression | **12 passed** |
| Ruff check: src/tests/scripts/examples | Passed |
| Ruff format check: same scope | Passed, 286 files already formatted |
| Git whitespace check | Passed |
| Reconstructed main baseline | 27,276 tracked blob hashes matched main |
| New research snapshot | 568/568 fingerprints verified |
| Credential-pattern scan | No matching access-token/private-key patterns |

Model weights, virtual environments, compiled caches, process-handle files, logs, dashboard backups and disposable build outputs are excluded. Synthetic case inputs, source-bound requests/responses, source hashes, completed outcomes and explicitly paused records remain available. Retired authoring-QA material stays under its retired directory name and is not promoted as an independent benchmark.
