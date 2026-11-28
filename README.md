# Occupational Fitness Platform

A traceable local assessment workspace for occupational-health teams and commercial-driver reviews. It combines **grounded case intake and deterministic Red Flag rules** with **guideline evidence retrieval and auditable draft reports** across five assessment domains.

## Latest local-model experiments (published 2026-11-29)

The latest saved result snapshot is dated **2026-11-26**: **seven experiment
conditions**, each planned for **280 evaluation options from 200 synthetic cases**.
The comparison includes four Top5 model runs, two Qwen3.6 27B Q8 Top10 controls,
and the completed Qwen3.5 9B Q4 Top10 screening run.

- [Seven-group interactive report](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview) · [machine-readable comparison](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/seven_experiment_comparison.json).
- [Experiment results, metric definitions and audit records](docs/local_model_experiments.md).
- [Focused PDF evidence highlighting](docs/pdf_evidence_highlights.md): verified source pages and case-linked original sentences, with yellow line highlights.
- [macOS / Apple Silicon setup (Chinese)](docs/macos_setup.md).

**Qwen3.5 9B Q4 Top10 screened: 280/280 valid, 177/280 reference matches
(63.21%). Qwen3.5 9B Q8 Top10 remains held by the project owner; Qwen3.5 9B
Q4 Top10 direct has not been run.** The engineering reference labels are not
independently adjudicated clinical gold. [Synchronization validation and known baseline failures](docs/sync_validation_20261129.md). Failures and information-insufficient
outputs remain visible rather than being counted as definitive fitness decisions.

## Engineering architecture

![Two-module architecture: grounded case intake and Red Flag rules feed exact guideline binding or hybrid RAG, then traceable draft reports and clinician review. ](docs/assets/platform-architecture.svg)

[Open the full-size architecture](docs/assets/platform-architecture.svg). Blue shows grounded case intake, semantic review and deterministic Red Flag rules. Green shows versioned guideline knowledge, exact-source / hybrid-RAG evidence paths, and auditable draft reports. Each stage names its technologies and implementation directories; arrows show the request contract and review handoff.

**Software 0.7.1** · **Austroads AP-G56-22** · **Local Ollama / Qwen3 14B** · **DRAFT / clinical review pending**

[Branches](#branch-guide) · [Quick start](#getting-started) · [Modules & technology](#modules-and-technology) · [Measured progress](#measured-progress) · [Runbook](docs/runbook.md) · [Assessment records](outputs/index.html)

## Branch guide

Use **[main](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/main)** for the integrated application. The repository has five branch histories; branch names describe past work, not separate runtime modules. [Detailed relationship diagram, code matrix and pinned audit](docs/branches.md).

| Branch | Purpose and relation at the 2026-11-05 pre-sync audit | Recommended use |
|---|---|---|
| [main](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/main) | Combines Red Flag, clinical PDF forms, hybrid evidence and retrieval/judgment research | Start here |
| [red-flag](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/red-flag) | Historical v0.4.0 head already in main's ancestry | Inspect the earlier Red Flag boundary |
| [feature/evidence-validation-graph-comparison](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/feature/evidence-validation-graph-comparison) | Research head already in main's ancestry; Llama3 baseline, ten-route studies; no clinical PDF form writers | Reproduce that research snapshot |
| [codex/sync-local-fccbd60](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/codex/sync-local-fccbd60) | Earlier Qwen/clinical-form integration on an older base; 87 source files versus main's 131 | Compare historical clinical integration |
| [codex/sync-local-integrated](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/codex/sync-local-integrated) | Sibling integration commit; all root entries except README/docs matched main exactly | Inspect the integration replay |

<details>
<summary>Show branch history and code-content relationships</summary>

```mermaid
flowchart TB
  R["red-flag · 4080c420<br/>historical Red Flag boundary"]
  B["shared ancestor · 5e0c3a79"]
  E["feature/evidence-validation-graph-comparison<br/>219cc9d3 · research snapshot"]
  F["codex/sync-local-fccbd60<br/>5c7b9e18 · earlier clinical forms"]
  I["codex/sync-local-integrated<br/>8b52ef91 · integration replay"]
  P["main integration · 33ad6e37<br/>research + clinical workflow"]
  M["main · b8e74d5b<br/>recommended entry + architecture docs"]
  R -->|"ancestor; intermediate commits omitted"| B
  B -->|"research development"| E
  B -->|"one commit"| F
  E -->|"one commit"| I
  E -->|"one commit"| P
  P -->|"two documentation commits"| M
  F -.->|"clinical changes carried forward; not a merge-parent edge"| P
  I -.->|"same src / tests / configs trees"| M
  classDef main fill:#e6f5ee,stroke:#159677,color:#124d3e
  classDef historical fill:#eef2f7,stroke:#889bb0,color:#263c51
  classDef research fill:#ede9fb,stroke:#8466c4,color:#46316d
  classDef integration fill:#e8f0ff,stroke:#487dcc,color:#234b86
  class M,P main
  class R,B historical
  class E research
  class F,I integration
```

Solid arrows are commit ancestry; dotted arrows indicate code-content relationships, not Git merge edges. The graph pins the pre-sync heads; the current change adds documentation commits to each branch. [Exact SHAs, tree identities and reproducible checks](docs/branches.md).

</details>

## Modules and technology

Integrated clinical-workflow baseline checked on **2026-11-04**; the local review, PDF highlighting and experiment additions below were synchronized on **2026-11-29**. Paths below are relative to `src/occupational_fitness_rag/` unless rooted at another repository directory.

| Module / capability | What it does | Technology stack | Current progress / implementation |
|---|---|---|---|
| **01 · Case intake & Red Flag** | Turns clinical notes into source-linked facts, checks meaning, evaluates applicability and missing information, and emits rule outcomes and retrieval requests | Python ≥3.11; PyMuPDF; Ollama / Qwen3 14B; Pydantic 2; YAML rules | Implemented local workflow; `case_intake/`, `red_flag.py`, `rules/`, `schemas/`, `pipeline/workflow.py`. Model route classification is disabled by default; evidence-mode selection is enabled. |
| **02 · Guideline evidence & reporting** | Binds required original sources; selects exact evidence or scoped semantic retrieval; produces citation-linked drafts | Chroma; nomic-embed-text; BM25; reciprocal-rank fusion (RRF); HTML / Markdown / JSON | Implemented exact and hybrid paths; `retrieval/`, `indexing/`, `pipeline/austroads_rag.py`, `reporting/`. Evidence retrieval supplies guidance without replacing deterministic rule outcomes. |
| Browser workspace & API | Accepts notes/files, exposes clinical forms, queues assessments and serves saved reports | FastAPI; Uvicorn; HTML / CSS / JavaScript | Local browser workflow and form code present; `api.py`, `web/`, `web/clinical_record.py`, `web/fitness_form.py`. Institutional deployment remains pending. |
| Evidence provenance & verification | Retains case quotations, guideline PDF coordinates, fingerprints, immutable run bundles and audit events | SHA-256; typed JSON contracts; JSONL audit chain | Implemented in `provenance.py`, `pipeline/workflow.py`, `reporting/`; bundles saved under `outputs/runs/`; 30 fixed synthetic demonstration bundles are included. |
| Retrieval research | Compares ten retrieval routes on frozen cases and corpus versions | Vector / BM25 / RRF; LightRAG; Microsoft GraphRAG; FlagEmbedding; Neo4j; PageIndex | Executed experimental routes and separate reports; `evaluation/`, root `tools/`, `configs/experiments/`. Some graph results remain qualified by index failures; see [scope88 study](docs/scope88_retrieval_optimization.md). |
| Judgment evaluation | Tests model choice, evidence budget and model screening against frozen engineering references | Local Ollama / Qwen; source-bound requests; paired comparisons; explicit failure and abstention counts | Earlier 990-condition allocation experiment preserved. New seven-group, 280-option comparison includes TP/TN/FP/FN and coverage-aware metrics; [latest results](docs/local_model_experiments.md). Independent clinical validation remains pending. |
| Local evidence review | Displays saved model checks and verified PDF excerpts without changing the original PDF | FastAPI review service; PyMuPDF; original-text offsets; focused yellow highlights | Four evidence panels link only actually supplied originals. The service supports queue progress, saved decisions and `--read-only`; [review guide](docs/retrieval_model_judgment.md). |

The two core modules support the following domain-specific facts and evidence requirements. Scope is defined by the [rulebook](configs/rules/austroads_commercial_v1.yaml) and [field contracts](schemas/team_field_contract.json).

| Assessment domain | Core capability | Shared implementation |
|---|---|---|
| Hypertension / cardiovascular | Validate recorded blood-pressure facts and applicable cardiovascular rule requirements | Grounded extraction → typed fields → deterministic predicates → source-bound guideline evidence |
| Vision | Preserve acuity, correction and missing measurements for rule and commercial-guideline review | Same pipeline with vision-specific fields, rules and scoped evidence |
| Hearing | Preserve hearing measurements, aiding status and unresolved assessment requirements | Same pipeline with hearing-specific fields, rules and scoped evidence |
| Blackout | Preserve episode facts, uncertainty and investigation status without assuming a cause | Same pipeline with blackout-specific fields, rules and scoped evidence |
| Diabetes | Evaluate documented diabetes facts and missing rule inputs with linked guideline requirements | Same pipeline with diabetes-specific fields, rules and scoped evidence |

## Measured progress

### Current seven-group model comparison

All groups use **PageIndex + RRF predicate navigation / Literal facets** and
**Exact Top K only (legacy)**. Screened groups first select from the actual Top10
candidates, then send only retained whole originals and the original case note to
the same model. The reference labels never enter the model input. Rows are sorted
by local model disk footprint, then evidence policy.

| Model (local weight size) | Evidence | Valid / planned | Yes / No / insufficient | Failed | Reference matches / valid | Reference agreement |
|---|---|---:|---:|---:|---:|---:|

| Qwen3.5 9B Q4 (6.55 GB) | Top5 direct | 278 / 280 | 38 / 149 / 91 | 2 | 167 / 278 | 60.07% |
| Qwen3.5 9B Q4 (6.55 GB) | Top10 screened | 280 / 280 | 43 / 143 / 94 | 0 | 177 / 280 | 63.21% |
| Qwen3.5 9B Q8 (10.45 GB) | Top5 direct | 280 / 280 | 38 / 181 / 61 | 0 | 153 / 280 | 54.64% |
| Qwen3.5 27B Q4 (17.48 GB) | Top5 direct | 280 / 280 | 49 / 90 / 141 | 0 | 184 / 280 | 65.71% |
| Qwen3.6 27B Q8 (29.98 GB) | Top5 direct | 280 / 280 | 78 / 114 / 88 | 0 | 205 / 280 | 73.21% |
| Qwen3.6 27B Q8 (29.98 GB) | Top10 direct | 279 / 280 | 71 / 109 / 99 | 1 | 198 / 279 | 70.97% |
| Qwen3.6 27B Q8 (29.98 GB) | Top10 screened | 279 / 280 | 78 / 109 / 92 | 1 | 197 / 279 | 70.61% |

Reference agreement above includes three labels (Yes, No and insufficient
information) and uses each group's valid-result denominator. All-280 agreement,
failed items, and the common **276-option** valid cohort are available in the
report. In its binary tables, **No is positive**, reference-insufficient cases
are excluded, and model abstentions/failures are reported separately with answer
coverage; the common binary cohort contains **63 options**. The binary accuracy
must not be substituted for all-280 three-label agreement.

### Earlier retrieval and allocation studies

These are **saved development-experiment results**, not a new benchmark run or clinical accuracy estimates. The reviewed-corpus study uses **88 originals, 33 previously observed cases and 77 module queries**; coverage is scored on **45 source-labeled scopes**. The other 32 queries have no invented recall scores. [Protocol and definitions](docs/scope88_retrieval_optimization.md).

| Measurement / experiment | Quantified result | Meaning and verification source |
|---|---:|---|
| Original Hybrid RRF, reviewed corpus | **91.85% Top5 / 98.89% Top10** | Reference-original containment coverage; common-corpus baseline. [Scope88 study](docs/scope88_retrieval_optimization.md) |
| Method 7 · criterion-prefix allocation | **95.56% Top5 / 100.00% Top10**; **42/45** fully covered Top5 scopes | Top5 coverage improves **3.71 percentage points** over RRF. The gain comes from scopes without verified module facts. [Scope88 study](docs/scope88_retrieval_optimization.md) |
| Method 9 · native-frontier criterion allocation | **95.56% Top5 / 100.00% Top10**; exact-ID Top5 recall **48.89%** | Original-text coverage and exact-ID recall are different metrics. Reuses recorded native Neo4j candidate/Cypher results. [Scope88 study](docs/scope88_retrieval_optimization.md) |
| Method 10 · selected RRF/tree variant | **87.04% Top5 / 97.78% Top10**, versus **60.74% / 60.74%** pure-tree control | Best observed development-selected ablation; native PageIndex indexing with first-party navigation. [Scope88 study](docs/scope88_retrieval_optimization.md) |
| Actual case-packet coverage, original allocator | RRF **80.74%**; Method 7 **82.22%**; Method 9 **84.44%** | At most **5 whole originals / 9,000 evidence bytes** per patient; query-level coverage is separate from what reaches the model. [Allocation findings](docs/case_allocation_judgment_findings.md) |
| Method 7 · revised case allocation | **86.67%** case-packet coverage | Higher evidence coverage did **not** demonstrate improved overall judgment. [Allocation findings](docs/case_allocation_judgment_findings.md) |
| Completed paired judgment experiment | **990/990** conditions; **957** accepted responses; **33** failures | **33 cases × 5 arms × 2 models × 3 repeats**; failures are empty source-citation arrays and remain in agreement denominators. [Findings](docs/case_allocation_judgment_findings.md) |
| RRF judgment baseline | Llama **45/99**; Qwen **46/99** reference-agreeing calls; both **15/33** majority-agreeing cases | Engineering-reference agreement on observed development cases; repeated calls are not independent patients. Neither revised allocation improves overall judgment. [Paired results](docs/case_allocation_judgment_findings.md) |
| Demonstration delivery | **30** fixed synthetic report bundles | Saved HTML / Markdown / JSON and evidence links; [demo manifest](outputs/demo/manifest.json), [collection guide](outputs/demo/README.md). |
| Prospective validation readiness | **12** new synthetic notes prepared; **0** completed independent reviews | Annotation, source verification, runner integration and live native-index checks remain pending. [Review status](docs/case_allocation_judgment_findings.md), [prospective protocol](docs/prospective_case_review.md) |

The retained 88-source corpus still needs independent layout, applicability and clinical review. Microsoft GraphRAG's vision index has an unrecovered extraction failure, so its measurements remain provisional. OCR, institutional access control, electronic sign-off and production integration are tracked in [deployment boundaries](docs/deployment.md).

## Research history and implementation notes

The isolated [case-evidence allocation comparison](docs/case_evidence_allocation.md)
tests whether seventh- and ninth-route retrieval gains survive the five-original
patient budget and improve actual local-model judgments. It preserves the old
allocator and fixes patient facts, prompts and model versions across five arms.

The [completed 990-condition findings](docs/case_allocation_judgment_findings.md)
separate evidence coverage, valid classification changes and citation recovery.
Open the [completion report](outputs/experiments/case_allocation_completion_v1/index.html)
or [paired viewer](outputs/experiments/case_allocation_judgment_comparison_v1/index.html).
The [prospective review packet](docs/prospective_case_review.md) prepares twelve
new independently annotated cases; prospective execution remains pending.

Start the local browser workspace with `scripts/start_workspace.ps1`, then open `http://127.0.0.1:8000` to upload a clinical record or paste notes. Use `-Offline` for an assessment without model services. See [Team integration](docs/team_integration.md) and [Retrieval experiments](docs/retrieval_experiments.md) for indicator exchange and repeatable comparisons.

See the [aggregation encoding diagnostic](docs/ledger_encoding.md) for the completed main replay reports, the isolated context-budget comparison, and shared six-method query preparation. These experimental artifacts do not change production rule outcomes.

The [source-bound reasoning diagnostic](docs/source_bound_reasoning.md) tests precise numeric support and final source binding against the unchanged baseline, and documents the separately versioned original-table context correction.

The [shared-query retrieval execution](docs/shared_retrieval.md) records 308 completed rankings on the revised corpus for vector, BM25, RRF and local graph-assisted retrieval. External graph methods and downstream judgment comparisons remain separate pending stages.

See [Evidence-linked reasoning and RAG comparison](docs/reasoning_and_rag_comparison.md) for the patient-fact-to-guideline audit, local-model reasoning test, five-method retrieval experiment, and prospective clinician-review pack.

See [Complex nurse-note validation](docs/complex_notes.md) for 12 long-form synthetic cases, two negative controls, reproducible live/offline tests and an inspectable retrieval report.

See [Complex-note RAG diagnostics](docs/rag_diagnostics.md) for the mixed-note investigation, source-bound symptom retrieval and ten additional positive/uncertain regression cases. Open [the diagnostic comparison](outputs/evaluation/rag_diagnostics/index.html) for saved live results.

The default workflow uses deterministic source-grounded fact extraction and rules, retrieves guideline evidence through **Chroma and nomic-embed-text**, then uses one local **Qwen 3 14B** call to review the retrieved Top K evidence and propose an auditable conclusion for clinician confirmation.

**[Open assessment records](outputs/index.html)** · [Runbook](docs/runbook.md) · [Data contracts](docs/contracts.md) · [Verification](docs/verification.md)

See [Collaboration integration](docs/collaboration_integration.md) for the merged Red Flag boundary, retained local workflow, and compatibility details.

## Getting started

For macOS / Apple Silicon, run from the project root:

```bash
bash scripts/bootstrap_macos.sh
bash scripts/start_workspace.sh                 # integrated application, port 8000
.venv/bin/python -m tools.serve_retrieval_judgments --output .runtime/review-macos --read-only
```

The read-only review service runs on port 8781. Open
`http://127.0.0.1:8781/refinement/judgment_statistics_280/index.html#seven-overview`
for the comparison. The saved statistics HTML also works offline after downloading
the repository; GitHub renders its source rather than running the application.
Interactive highlighted PDF links require the local review service and saved
records; [restore the published Top5 audit snapshot](docs/local_model_experiments.md#audit-records-and-reproduction)
if using a fresh checkout. Remove `--read-only` only when intentionally submitting
or resuming local inference. Ollama model weights are installed separately.

The integrated application's `configs/workflow.yaml` retains its Qwen3 14B
configuration. The research review panel separately supports Qwen3.5 9B Q4/Q8,
Qwen3.5 27B Q4 and Qwen3.6 27B Q8; selecting a research model does not switch the
clinical workflow's default configuration. See the [Mac guide](docs/macos_setup.md).

Windows setup:


On Windows, a fresh clone can be installed and started with:

```powershell
git clone https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
ollama pull qwen3:14b
ollama pull nomic-embed-text:latest
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1 -Chroma
powershell -ExecutionPolicy Bypass -File scripts/start_workspace.ps1
```

Keep Ollama running, then open `http://127.0.0.1:8000`. The bootstrap script creates
`.venv`, installs the API, test and Chroma dependencies, verifies the knowledge catalogue
and exports the schemas. To run without Ollama, use
`powershell -ExecutionPolicy Bypass -File scripts/start_workspace.ps1 -Offline`.

Alternatively, install `python -m pip install -e ".[dev,api,chroma]"` in an existing
Python 3.11 or newer environment.

```powershell
.\.venv\Scripts\fitness-rag.exe assess --input data/cases/nurse_notes/SYN-M2-009.txt
.\.venv\Scripts\fitness-rag.exe demo
.\.venv\Scripts\python.exe scripts/build_delivery.py
```

For the full browser workspace, start the local API and open `http://127.0.0.1:8000`.
The compact TXT interface remains available at `http://127.0.0.1:8000/simple` and presents
a concise conclusion with exact case and guideline quotations.

The default production configuration uses deterministic grounded intake, rules and evidence-mode selection, then makes one Qwen3 call to judge the retrieved Top K evidence and provide a reason. The separate extraction, semantic-review and narrative model calls remain available as configuration options but are disabled by default for latency. `workflow.offline.yaml` provides deterministic operation without model services; `workflow.chroma.yaml` isolates retrieval validation. Model traffic connects directly to loopback endpoints.

## Assessment workflow

1. Read UTF-8 text, Markdown or a PDF with a text layer.
2. Extract and validate facts; retain source locations, conflicts and unknown values.
3. Preserve source-grounded facts and map them to the five modules; optional model extraction and semantic review are disabled in the default low-latency path.
4. Execute deterministic rules and the Red Flag contract adapter using the established outcome-based routing. No additional model route judgment runs by default.
5. Bind required source IDs and deterministically select exact binding or semantic RAG. Semantic retrieval uses request-scoped facts and metadata filters for category, condition, commercial standard and version.
6. Make one local-model call over verified patient facts and the retrieved Top K passages to propose a judgment and reason, then produce an English review report with traceable sources.

Reports remain **DRAFT / clinical review pending**. Rules retain `pending_clinical_review`; the system does not issue driving licences or employment decisions.

See [Red Flag routing examples](docs/red_flag_cases/README.md) for the missing-evidence,
local fast-path and cross-chapter RAG-review flows.

### Clinical PDF workflow on main

The browser workflow also supports the supplied **five-page AFTD Clinical Assessment Record** and an editable **Fitness to Drive report**. These form adapters are present on main and the two clinical-integration branches; they are absent from the pinned research and red-flag snapshots.

| Capability | Implementation | Output / boundary |
|---|---|---|
| Read completed clinical-record fields | [clinical_record.py](src/occupational_fitness_rag/web/clinical_record.py) · PyMuPDF widgets | Basic information, clinical observations, missing/suspect fields and five requested modules; validates the five-page template |
| Populate an editable fitness report | [fitness_form.py](src/occupational_fitness_rag/web/fitness_form.py) · PyMuPDF widgets | PDF fields and outcome options; saves submitted form JSON and PDF hashes in the run manifest |
| Queue and serve the workflow | [web/jobs.py](src/occupational_fitness_rag/web/jobs.py), [web/routes.py](src/occupational_fitness_rag/web/routes.py) | Local browser orchestration and report access; filled forms still require practitioner review and external sign-off |

## Project structure

| Directory | Responsibility |
|---|---|
| `src/occupational_fitness_rag/` | Intake, models, rules, retrieval, reporting and API |
| `configs/` | Workflow settings, executable rules and source anchors |
| `schemas/` | JSON Schema and field dictionary |
| `data/knowledge/` | Original guideline, verified knowledge units and rebuildable indexes |
| `data/cases/` | Supplied synthetic inputs, extension cases and regression expectations |
| `outputs/` | Current assessment records and verification results |
| `scripts/`, `tests/` | Setup, generation, checks and regression tests |

### Reference files and repository layout

The guideline source is [`data/knowledge/raw/ap_g56_22.pdf`](data/knowledge/raw/ap_g56_22.pdf). The two root-level AFTD PDFs are clinical input/output form templates and are retained for the browser workflow. Build/Git configuration and third-party notices stay at root; schema-consolidation notes are organized under [docs/red_flag_contract.md](docs/red_flag_contract.md). Redundant RAG presentation exports have been removed from current main; method documentation and experiment evidence remain available.

[File-by-file inventory and cleanup rationale](docs/root_file_inventory.md).

## Included demonstration reports

The repository includes 30 fixed synthetic report bundles in `outputs/demo/`. After cloning or downloading the complete repository, open `outputs/index.html` in a browser; saved reports and evidence links work without Ollama. GitHub itself shows HTML source, so download the repository to use the interface. `outputs/demo/manifest.json` pins this collection; ordinary future runs in `outputs/runs/` remain ignored. See [the demonstration collection](outputs/demo/README.md).

## Deliverables and language

The isolated [retrieval-to-judgment comparison](docs/judgment_comparison.md) freezes patient facts and compares six retrieval methods plus two evidence controls. Run `fitness-rag judgment-comparison --resume` and inspect the experiment's English HTML report, JSONL and CSV audits. Experimental model assessments never replace production rule outcomes.

The completed [evidence-contract diagnostic pilot](docs/judgment_diagnostics.md) replayed those frozen inputs with documented-module evidence allocation, clause-linked judgments and bounded, fully recorded validation recovery. Its v2 outputs and original source snapshot are frozen; a fresh run requires a separate output configuration. The [open-source design review](docs/open_source_design_review.md) records inspected upstream files and adaptation limits.

The subsequent [module-query and immutable-passage comparison](docs/passage_comparison.md) tests disease-scoped verified-fact queries against mixed-note queries, and passage selection against copied quotations. Its completed first pilot is frozen. The reviewed 94-unit corpus and fresh retrieval inputs are preserved separately; their historical source identity must not be rebound after adding new code.

The [applicability-first comparison](docs/applicability_comparison.md) imports those exact reviewed-corpus inputs into a new experiment. Run `fitness-rag applicability-comparison --resume` to compare the contemporary passage-selection control with a two-stage applicability ledger and independent aggregation. First-pass validity, final agreement, paired regressions and all stage costs are reported separately. Experimental outcomes and consistency flags remain separate from production decisions.

Each run includes the original input, structured facts, category facts, rule results, the scoped RAG input, evidence pack, model extraction and semantic-review audits, clinician checklist, HTML/Markdown reports and a fingerprinted run manifest.

The integrated product interface, accessibility text and model commentary are English. The Mac setup guide and local experiment statistics are intentionally Chinese; source evidence is retained in its original language. Original evidence is never silently translated or rewritten. The supplied case inputs and guideline are English; historical non-English screenshots and superseded outputs are preserved outside the active project.

All 30 demonstration records are explicitly synthetic. OCR, institutional access controls, formal electronic sign-off and production integration require further implementation; see [deployment boundaries](docs/deployment.md).

The [external graph retrieval execution](docs/external_graph_retrieval.md) adds isolated, pinned LightRAG mix and Microsoft GraphRAG Local Search workers, immutable original-source mappings and a common six-method report. This experimental path preserves the production workflow. Its retrieval results and subsequent judgment comparison have separate completion and clinical-review states.

The additional [Planned Hybrid RRF experiment](docs/planned_hybrid_retrieval.md) adapts selected retrieval and orchestration designs inspected in the owner's WeKnora and DeerFlow forks. It adds bounded, source-literal facet planning, independent channel fusion, keyword follow-up and passage diversity. The original six methods remain independently saved. The common frozen-request judgment runner can append this seventh arm without changing patient facts, judge prompts or production decisions.

The [anchor-aware no-MMR revision](docs/anchored_hybrid_retrieval.md) preserves all earlier experiments and compares predefined query-fusion and original-source coverage policies. Its separate English report records Top5 and Top10 coverage, exact source recall, paired changes and the unchanged judgment evidence budget. Prepared revision requests and serial model execution remain separate from production decisions.

The completed [qualified ten-route retrieval comparison](outputs/experiments/ten_method_retrieval_v3/index.html)
preserves the original six methods and all seventh-method revisions. The preferred
guarded seventh arm reaches 92.59% Top5 and 100.00% Top10 reference-original
coverage on 45 labeled development scopes. Later semantic-score blends reduce
Top5 coverage and remain negative ablations. Three additional, genuinely executed
routes use FlagEmbedding reranking, native Neo4j hybrid graph search, and native
PageIndex indexing with a first-party local navigator. Their boundaries, versions
and independent Docling parsing audit are documented in
[retrieval extension routes](docs/retrieval_extension_routes.md).

A later [source-scope audit](outputs/experiments/commercial_scope_audit_v1/index.html)
identified six private, mixed-scope or incomplete vision passages in that frozen
94-unit experiment corpus. Metadata does not establish commercial-only textual
applicability. A separate [88-unit reviewed subset](outputs/experiments/scope_reviewed_corpus_v2/index.html)
quarantines those sources while retaining all 28 frozen canonical IDs. Historical
94-unit scores remain unchanged. The [reviewed-corpus optimization](docs/scope88_retrieval_optimization.md)
now recomputes all ten routes on the same 88 originals and 77 queries. Retained
sources still need independent layout, applicability and clinical review.

The new criterion-prefix seventh route and native-frontier ninth route each
reach **95.56% Top5 / 100.00% Top10** reference-original coverage across 45 labeled
development scopes. Their actual five-original case packets cover 82.22% and
84.44%, respectively; query ranking and model-input coverage are separate.
The tenth route's best observed, explicitly development-selected RRF/tree
variant reaches **87.04% / 97.78%**, compared with 60.74% / 60.74% for its reviewed
pure-tree control. These are retrieval measurements, not new judgment results.
Open the [qualified current comparison](outputs/experiments/scope88_optimization_comparison_v2/index.html)
for all ten routes and actual input packets. The Microsoft vision graph index
has an unrecovered extraction failure and its scores are explicitly provisional.

The original 1,782 judgment conditions and the retrieval-v2 revision's 198
conditions are complete. The [paired judgment audit](outputs/experiments/anchored_revision_judgment_audit_v1/index.html)
shows that the retrieval-v2 coverage improvement did not improve overall
engineering-reference agreement. The later [990-condition allocation comparison](docs/case_allocation_judgment_findings.md)
adds judgments for the scope88 seventh and ninth routes; the remaining route-specific
judgment comparisons are separate work. Retrieval coverage is not clinical accuracy. Production rules and workflow remain unchanged.
