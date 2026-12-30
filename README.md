<h1 align="center">Occupational Fitness Platform</h1>
<p align="center"><strong>Evidence-preserving RAG · Local inference · Source-bound comparative verification</strong></p>
<p align="center">A clinical review workspace and a reproducible research pipeline for commercial-driver fitness assessment.</p>
<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-355C91?style=flat-square" />
  <img alt="Local Ollama inference" src="https://img.shields.io/badge/Inference-Local_Ollama-197C73?style=flat-square" />
  <img alt="Source-bound verification" src="https://img.shields.io/badge/Verification-Source_bound-6255A0?style=flat-square" />
  <img alt="Research preview" src="https://img.shields.io/badge/Status-Research_preview-A4773D?style=flat-square" />
</p>
<p align="center"><a href="#method">Method</a> · <a href="#evaluation">Evaluation</a> · <a href="#quick-start">Quick start</a> · <a href="#reproducibility">Reproducibility</a> · <a href="#engineering-map">Engineering map</a> · <a href="docs/d2-workflow-guide.html">Workflow guide (Chinese)</a></p>

![D2 method overview: frozen evidence, model-specific proposals, independent premise audit, P/Q comparative review, program validation and isolated scoring.](docs/assets/d2-method-overview.png)

**Occupational Fitness Platform** connects case narratives to original **Austroads AP-G56-22** passages and records how a fitness judgment was reached. The research pipeline studies a specific failure mode: a revised judgment can correct an earlier error while overturning a correct answer. **D2** addresses this through independent premise auditing, symmetric proposal comparison and program-checked source references.

The system covers **hearing, vision, hypertension, blackout and diabetes**. Its clinical workspace supports intake, evidence inspection, draft reports and editable fitness-to-drive forms; its research track preserves frozen inputs, model requests, validation decisions and paired outcomes.

> **Evaluation scope.** The reported scores measure three-class agreement with engineering reference labels on synthetic development cases. The same cohort has informed iterative development; independent clinical review and held-out evaluation remain necessary for clinical or generalization claims.

## Method

### Evidence policy and model-specific paths

Let `x` denote the complete case text, `Eₖ` the ordered retrieval output and `P/Q` two fallible predictions from the same model. Historical predictions supply candidate interpretations; **`x` and the permitted original passages remain the evidence authority**.

The retrieval configuration is frozen: **PageIndex + RRF predicate navigation / Literal facets**, **Exact Top K only (legacy)**. Top10 specifies the retrieval budget. Original passages and their order are retained; missing retrieval results are never padded with additional passages.

| Run | Model / path | Evidence supplied to D2 | Incumbent / alternative |
|:---|:---|:---|:---|
| **R1** | Qwen3.6 27B Q8 · direct lineage | Full Top10 + source-bound facts and arithmetic support | A / M1 |
| **R2** | Qwen3.5 9B Q4 · direct | Full Top10, original order | Historical direct / screened |
| **R3** | Qwen3.5 9B Q4 · screened | Full original passages retained by the frozen selector | Historical screened / direct |

**M1** adds verified facts to the original direct judgment; **A** is its workflow-optimized successor. R1 therefore starts from A's 84% result, following the earlier 78% → 83% → 84% development sequence. It is a direct-lineage experiment with prior optimizations. In R2, the screened alternative leaves the full evidence input intact. In R3, a quotation inside an old proposal cannot reintroduce a discarded passage as authoritative evidence.

### D2: audit → compare → validate

**First audit the premises; then compare the categories.** An independent pass reads the case and permitted originals without previous predictions. A second pass receives its admitted observations and two deterministically counterbalanced proposals, named `P` and `Q`, without method scores or correctness labels. The comparison must address support for each final category: finding a flaw in an explanation alone is insufficient to justify changing the category.

```mermaid
flowchart LR
    M["Model stage<br/>Audit or P/Q review"] --> V{"Valid output?"}
    V -->|Yes| A["Accept stage output"]
    V -->|No| B{"Retry available?"}
    B -->|Yes| R["Targeted repair<br/>One additional call"]
    R --> M
    B -->|No| F["Retain incumbent<br/>Record stage failure"]
    classDef model fill:#f1effa,stroke:#7d6aaf,color:#30294b;
    classDef check fill:#eaf5f1,stroke:#498578,color:#24453e;
    classDef fallback fill:#fbf4e8,stroke:#b68c49,color:#59441f;
    class M model;
    class V,B,A check;
    class R,F fallback;
```

<sub>Validation state machine, applied separately to each model stage. An accepted audit proceeds to P/Q review; accepted comparative findings proceed to program aggregation. Exhausted retries preserve the incumbent. Every call uses the selected run's model.</sub>

| Layer | Checked operation | Retained record |
|:---|:---|:---|
| **Premise audit** | Bind decisive observations, missing information and conflicts to original sentences and clauses | Audit response, source references, validation outcome |
| **P/Q comparison** | Evaluate both proposals against the same permitted evidence; settle each assessment module | Fixed `P` / `Q` object, module findings, category reasons |
| **Program validation** | Check schema, source binding, module coverage, local claim indices and category consistency | Accepted output or specific validation errors |
| **Bounded repair** | Return targeted feedback once per stage; preserve the incumbent if validation still fails | Original attempt, retry, fallback reason and elapsed time |

**D2 repairs two concrete interface failures:** comparisons use exactly the keys `P` and `Q`; claim references use **one-based positions within the selected module's claims**, separate from patient-sentence and guideline-clause IDs. The program derives proposal agreement from settled module findings instead of accepting duplicate disposition labels.

The final category is aggregated from module findings using this precedence:

```text
any current restriction       → Unfit
else any insufficient finding → Insufficient information
otherwise                     → Fit
```

The model supplies the module findings; the program checks their structure and provenance and computes this aggregation. These checks do not certify clinical interpretation. Validation failures remain engineering events rather than being relabeled as clinical information insufficiency.

### Inference and scoring boundaries

| Stage | Accessible inputs | Boundary |
|:---|:---|:---|
| Independent audit | Complete case + permitted evidence | Previous predictions withheld |
| Comparative review | Case + evidence + admitted audit + P/Q | Historical predictions treated as candidate opinions |
| Offline scoring | Final records + reference labels | Separate process, after all 100 cases reach terminal records |

Preparation and inference reject reference/gold files and scored reports, with aliases resolved before access checks. Runs hold an exclusive experiment lock: **one local model experiment at a time**. Pauses preserve resumable state; requests, responses, retries and recorded timings remain available for inspection.

[Core D2 implementation](src/occupational_fitness_rag/evaluation/comparative_correction_repaired.py) · [Direct adapter](src/occupational_fitness_rag/evaluation/direct_d2.py) · [Screened adapter](src/occupational_fitness_rag/evaluation/screened_d2.py)

## Evaluation

### Latest research progress · 17 December 2026

The latest work separates **complete 100-case results**, **paused partial runs**, and **offline cost estimates**. No experiment was resumed by this repository synchronization.

| Experiment | Cohort / coverage | Reference agreement | Retrieval-to-final timing |
|:---|:---|---:|:---|
| Qwen3.6 27B Q8 · original D2 | Original 100 · complete | **95/100** | **≥18m41s/case**, historical accumulated stages including earlier D trials |
| Qwen3.6 27B Q8 · full-text deduplicated D2 | Original 100 · complete | **94/100** | **≥13m45s/case**, recorded retrieval plus required historical facts/M1/A and fresh D2 |
| Qwen3.5 9B Q4 · screened + D2 | New 14 December 100 · complete | **79/100** | **4m29s/case**, recorded retrieval plus both proposals, screening and D2 |
| Qwen3.6 27B Q8 · audit-first + 4B grounded facts | Original 100 · **paused at 62/100** | **Not scored** | Completed 62 only: mean **7m19s**, p90 **13m23s**, max **15m53s**; **20/62 exceed 10 min** |
| Qwen3.6 27B Q8 · shared-prefix full pipeline | New 14 December 100 · **paused at 9/100** | **Not scored** | Partial stage records retained; no complete 100-case latency claim |

**Timing scope matters.** The earlier 6m51s figure for the 94% run measured D2 only; 11m47s for the 95% run accumulated D/D2 work. The table above adds recorded retrieval and required upstream dependencies. Old-cohort retrieval contributes at least 18.1s/case; new-cohort retrieval contributes 15.9s/case. Historical totals are recorded-stage sums, not one continuous fresh-run wall-clock measurement; unrecorded local retrieval overhead makes the old totals lower bounds. Only the new audit-first runner measures each case continuously from fresh retrieval to its final result, including model loading/switching and all retries. The 62-case timing sample does **not** establish full 100 accuracy or that every case finishes within 10 min.

The new runner uses **fresh per-case PageIndex/RRF/Literal-facet retrieval**, 4B source-grounded fact proposals and deterministic quote/type/temporal checks, followed by 27B independent auditing. Source-supported cases may finish before M1/A; unresolved cases generate fresh M1/A proposals and a shorter P/Q resolution. Comparison indices are derived programmatically from settled source-bound claims; uncertainty and source-binding checks remain in place. Complete case text and original Top10 evidence are preserved. No prior case retrievals, facts or predictions are reused. Both paused runs retain their own pause markers; continuation requires an explicit instruction.

- [Latest run protocol](ccfa-workfiles/experiments/latency-under-ten-minutes/RUN_PROTOCOL.md) · [Paused 62-case timing snapshot](outputs/experiments/aftd100_fast_cascade_20261217/partial_summary.json) · [Raw run manifest and records](outputs/experiments/aftd100_fast_cascade_20261217/manifest.json).
- [Latency analysis and offline routing replay](ccfa-workfiles/experiments/latency-under-ten-minutes/README.md). The 93/100 and estimated 9m54s candidate is **a replay of saved development outputs, not a newly executed 100-case result**.
- [Full 100 dashboard and timing definitions](docs/experiment_observatory_20261216.md) · [New 100 Qwen3.5 experiment](docs/fresh100_q35_screened_d2_20261214.md) · [Pause/timing audit](docs/fresh100_pause_and_timing_audit_20261217.md).
- [17 December byte-pinned research sources](outputs/reproducibility/local_research_20261217/manifest.json) · [Synchronization validation](docs/sync_validation_20261217.md).

To inspect progress locally without starting model inference:

```bash
python -m tools.serve_aftd100_progress --port 8786
# Complete 100-case comparison: http://127.0.0.1:8786/
# Separate audit-first progress: http://127.0.0.1:8786/fast-cascade100
```

The complete-experiment matrix excludes small pilots and incomplete runs, groups each model with Top10-direct / Top10-screened / Top5-direct, orders stages by recorded Beijing time, and uses retrieval-to-final totals and means in both HTML and CSV. Partial progress has a separate view. After 100 terminal records, an independent process scores the run and reports accuracy, mean/p50/p90/max latency, per-domain-count timings and over 10 min counts. **No 62-case or 9-case accuracy has been computed.**

For the exact local research source versions corresponding to the recorded hashes, materialize a separate copy before attempting reproduction:

```bash
python tools/materialize_research_snapshot.py ../occupational-research-20261217 \
  --snapshot outputs/reproducibility/local_research_20261217
```

This preserves the integrated production workspace on `main` alongside byte-pinned research implementations. Materialization does not start inference or remove pause markers.

### Protocol · same-cohort paired comparison

| Property | Recorded setting |
|:---|:---|
| Cohort | 100 synthetic cases: 50 single-domain + 50 dual-domain |
| Domain coverage | Five domains; balanced domain allocation within each case group |
| Reference distribution | 40 Fit · 40 Unfit · 20 Insufficient information |
| Retrieval | Frozen PageIndex + RRF / Literal facets; legacy exact Top10 |
| Primary metric | Exact three-class agreement; denominator fixed at **100** for every row |
| Paired comparison | Same case and declared incumbent; corrected and regressed cases counted separately |
| Reference access | Independent scoring after inference; reference labels excluded from model inputs |

### Main results

**Table 1.** Completed D2 runs on the same development cohort. Δ is the absolute change in percentage points against each row's actual paired baseline.

| Run / model | Paired baseline | D2 agreement ↑ | Δ (pp) ↑ |
|:---|---:|---:|---:|
| **R1 · Qwen3.6 27B Q8** · direct lineage | A · 84/100 | **95/100 · 95%** | **+11** |
| **R2 · Qwen3.5 9B Q4** · direct Top10 | Direct · 65/100 | **83/100 · 83%** | **+18** |
| **R3 · Qwen3.5 9B Q4** · screened Top10 | Screened · 70/100 | **85/100 · 85%** | **+15** |

**Table 2.** What changed per case? Corrected = wrong → right; regressed = right → wrong. Correct retention is the fraction of previously correct cases that remain correct.

| Run | Corrected ↑ | Regressed ↓ | Same label | Wrong → different wrong | Correct retention ↑ |
|:---|---:|---:|---:|---:|---:|
| **R1** | 12 | 1 | 87 | 0 | 83/84 |
| **R2** | 20 | 2 | 75 | 3 | 63/65 |
| **R3** | 20 | 5 | 72 | 3 | 65/70 |

Each row in Table 2 accounts for all 100 cases. R1 adds 11 net correct judgments while losing one previously correct judgment. R2 and R3 demonstrate why the evidence path and incumbent must remain explicit: both use the same model, but their baseline, permitted passages and regression counts differ.

<details>
<summary><strong>Execution accounting · fallback, reuse and timing</strong></summary>

| Run | Final valid / failed | Audit-stage failures | Comparative-stage failures |
|:---|---:|---:|---:|
| R1 | 100 / 0 | 1 | 8 |
| R2 | 100 / 0 | 4 | 26 |
| R3 | 100 / 0 | 3 | 22 |

Stage-failure counts are reported separately and need not be disjoint. A valid final record may retain the incumbent after a failed verification stage; final coverage therefore differs from successful verification coverage.

R1 uniformly revalidated cached, unscored D responses and made fresh calls for unresolved stages. R2 and R3 made fresh verification calls while reusing their historical proposals. New-call overhead, historical dependencies and full from-scratch latency are distinct measurements; the dashboard and run protocols preserve their separate accounting. Historical and current runtimes may also reflect different execution conditions.

These results describe development-set behavior. They neither estimate held-out performance nor establish zero regression.

</details>

[Publication summary / JSON](outputs/experiments/d2_publication_summary_20261213.json) · [R1 protocol](docs/aftd100_q36_accuracy.md) · [R2 protocol](docs/aftd100_q35_direct_d2.md) · [R3 protocol](docs/aftd100_q35_screened_d2.md)

<details>
<summary><strong>Earlier 280-option study — separate dataset and denominator</strong></summary>

### Archived 280-option study

**200 synthetic cases · 280 evaluation options · 1,956 valid outputs across seven conditions.** The options comprise 240 single-domain reviews and 40 whole-case reviews from 40 scenario families. They are correlated scopes, not independent patients.

All seven conditions use **PageIndex + RRF predicate navigation / Literal facets** and **Exact Top K only (legacy)**. The reference answers never enter the model input. Rows below follow local model weight size; cells show **three-label reference agreement** and **matching / valid outputs**.

| Model | Weights | Top5 direct | Top10 direct | Top10 screened |
|---|---:|:---:|:---:|:---:|
| Qwen3.5 9B · Q4_K_M | 6.55 GB | 60.07%<br>167 / 278 | Not run | **63.21%**<br>177 / 280 |
| Qwen3.5 9B · Q8_0 | 10.45 GB | 54.64%<br>153 / 280 | Not run | Held; no judgments |
| Qwen3.5 27B · Q4_K_M | 17.48 GB | 65.71%<br>184 / 280 | Not run | Not run |
| Qwen3.6 27B · Q8_0 | 29.98 GB | **73.21%**<br>205 / 280 | 70.97%<br>198 / 279 | 70.61%<br>197 / 279 |

<sub>Saved snapshot: 2026-11-26; published: 2026-11-29. GB denotes decimal weight size, not required runtime memory. All conditions planned 280 options; invalid outputs remain recorded separately.</sub>

**Observed:** Qwen3.6 27B Q8 Top5 has the highest agreement in this snapshot. On the 27B Top10 pair's same 278 valid options, direct judgment scores **71.22%**, screening **70.50%**. The completed 9B Q4 screening run retained **2,010 / 2,512** candidates and removed **502**; its Top10-direct control has not run. These observations do not establish a general screening benefit.

**[Explore the interactive comparison →](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview)** · [Comparison JSON](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/seven_experiment_comparison.json) · [Protocol & raw records](docs/local_model_experiments.md)

<details>
<summary><strong>View the actual comparison dashboard</strong></summary>

[![Actual seven-condition dashboard with model sizes, outcome distributions, failures and reference-agreement denominators.](docs/assets/screenshots/model-comparison.png)](docs/assets/screenshots/model-comparison.png)

The saved dashboard retains its original Chinese labels and complete per-option explanations. [Screenshot provenance](docs/assets/screenshots/manifest.json)

</details>

<details>
<summary><strong>Metric definitions, failures and experiment status</strong></summary>

- **Reference status:** frozen engineering expectations, pending independent clinical review. Three labels: Yes, No and insufficient information.
- **Denominators:** Top5 9B Q4 has two failed outputs; each 27B Top10 condition has one. The report also shows all-280 agreement and a common **276-option** valid cohort.
- **Binary metrics:** No is positive; **158** reference Yes/No options are eligible. Model abstentions and failures are separately counted with answer coverage. The common binary cohort has **63** options. Conditional binary accuracy is distinct from full-batch agreement.
- **Pending controls:** 9B Q4 Top10 direct has not run. 9B Q8 Top10 remains held after preliminary selection work, with no valid judgments.
- **Recovery audit:** 25 original 27B selection failures were recovered with indexed-sentence binding. Earlier failed observations and the recovery protocol remain in the audit.

[Metric definitions](docs/local_model_experiments.md#metrics-and-reference-status) · [TP / TN / FP / FN tables](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-binary) · [Earlier 990-condition study](docs/case_allocation_judgment_findings.md) · [Ten-route research](docs/complex_234_ten_method_study.md)

</details>


</details>

## Quick start

### Launch the clinical workspace

```bash
git clone https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
bash scripts/bootstrap_macos.sh
bash scripts/start_workspace.sh --offline
```

Open [localhost:8000](http://127.0.0.1:8000). Offline mode starts the integrated workspace without model inference. For the online production profile, install Ollama, pull `qwen3.6:27b-q8_0` and `nomic-embed-text:latest`, then run `bash scripts/start_workspace.sh`.

### Inspect saved experiments without model calls

```bash
.venv/bin/python -m tools.serve_aftd100_progress --port 8786
```

| Local view | Contents |
|:---|:---|
| [Unified comparison](http://127.0.0.1:8786/#unified-comparison) | Historical results, direct-path D2 and screened-path D2 in separate columns |
| [Workflow guide (Chinese)](http://127.0.0.1:8786/workflow-guide) | Illustrated steps, terminology and model-path explanations |
| [Self-contained HTML](docs/d2-workflow-guide.html) | Download and open locally; GitHub shows HTML source |

Research weights are separate downloads. Starting the dashboard reads saved records; it does not start an experiment.

[Mac setup](docs/macos_setup.md) · [Windows / runbook](docs/runbook.md) · [Model-review service](docs/retrieval_model_judgment.md)

## Reproducibility

**Separate the integrated application from the frozen experiment sources.** Main retains upstream clinical forms, evidence highlighting and its default configuration. The research snapshot preserves the exact local source bytes and configuration pinned by the experimental records.

```bash
# Materialize the pinned research sources into a separate copy.
.venv/bin/python tools/materialize_research_snapshot.py /absolute/path/to/research-copy
```

The command refuses an existing destination and leaves the integrated checkout intact. Install dependencies in the new copy and follow its recorded model fingerprints when checking source identity or resuming a frozen protocol. Model, configuration or evidence-policy changes require a new experiment manifest.

| Artifact | Results | Audit trail |
|:---|:---|:---|
| **R1 · Qwen3.6 direct lineage** | [Scored results](outputs/experiments/aftd100_q36_correction_d2/results.json) | [Requests and records](outputs/experiments/aftd100_q36_correction_d2/) |
| **R2 · Qwen3.5 direct** | [Scored results](outputs/experiments/aftd100_q35_q4_direct_d2_20261213/results.json) | [Requests and records](outputs/experiments/aftd100_q35_q4_direct_d2_20261213/) |
| **R3 · Qwen3.5 screened** | [Scored results](outputs/experiments/aftd100_q35_q4_screened_d2_20261212/results.json) | [Requests and records](outputs/experiments/aftd100_q35_q4_screened_d2_20261212/) |
| **Source identity** | [Snapshot manifest](outputs/reproducibility/local_research_20261213/manifest.json) | [Integration validation](docs/sync_validation_20261213.md) |

The published artifacts include synthetic inputs, frozen evidence, completed runs and explicitly labeled partial explorations. Model weights, virtual environments, process state, caches and personal drafts are excluded.

## Engineering map

| Layer | Integrated clinical workspace | Controlled research pipeline |
|:---|:---|:---|
| Input | Case text and clinical forms | Frozen synthetic case text and source hashes |
| Evidence | Versioned rules, exact/scoped retrieval, original-page PDF highlights | Frozen retrieval order and explicit direct / screened evidence policies |
| Inference | Production profile: **Qwen3.6 27B Q8** | Run-specific **Qwen3.6 27B Q8 / Qwen3.5 9B Q4** |
| Output | Draft reports and editable fitness-to-drive forms for practitioner review | D2 decisions, validation records, fallback reasons and paired metrics |

Experimental D2 is a separate evaluation pipeline. It does not automatically replace the production profile or sign a clinical report.

<details>
<summary><strong>Clinical workspace · original-page evidence inspection</strong></summary>

[![Clinical evidence reader showing a saved synthetic case and original-page PDF highlighting.](docs/assets/screenshots/evidence-reader.png)](docs/pdf_evidence_highlights.md)

[Architecture](docs/architecture.md) · [Clinical integration](docs/team_integration.md) · [PDF evidence](docs/pdf_evidence_highlights.md) · [Source contracts](docs/contracts.md)

</details>

### Development and documentation

```bash
python -m pytest -q
bash scripts/test_web.sh
```

| Topic | Entry points |
|:---|:---|
| Deployment | [Runbook](docs/runbook.md) · [Readiness](docs/deployment.md) · [Prospective review](docs/prospective_case_review.md) |
| Research | [Plain-language D2 guide](docs/d2-workflow-guide.html) · [Model experiments](docs/local_model_experiments.md) · [RAG diagnostics](docs/rag_diagnostics.md) |
| Validation | [Current integration checks](docs/sync_validation_20261213.md) · [Earlier validation](docs/sync_validation_20261129.md) |

<p align="center"><sub>Original passages. Explicit evidence boundaries. Inspectable decisions.</sub></p>

## Run the workspace on Windows

FastAPI serves the frontend and API on the same port. You only need one server. Run the commands below in **Windows Command Prompt (CMD)**.

[Setup](#1-get-the-project) · [Start the workspace](#4-start-the-workspace) · [Offline mode](#5-run-offline) · [Configuration](#configuration-reference) · [Project structure](#project-structure)

### 1. Get the project

Install Git and Python 3.11 or later. The commands below use Python 3.11. For model inference, also install [Ollama for Windows](https://ollama.com/download/windows).

If you already have the project, open its root directory and continue with step 2. For a new checkout, use sparse checkout to avoid archived experiment filenames that contain characters Windows does not support. Git also includes the root files, including the PDFs and `pyproject.toml`.

```cmd
git clone --filter=blob:none --no-checkout https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
git sparse-checkout set --cone configs data schemas scripts src
git checkout main
```

### 2. Install dependencies

Run these commands from the project root. Skip the first line if you already have a working virtual environment.

```cmd
py -3.11 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -e ".[api,chroma]"
python -m pip check
```

[pyproject.toml](pyproject.toml) defines the core dependencies (Pydantic, PyYAML, PyMuPDF and psutil), the API dependencies (FastAPI and Uvicorn), and the vector retrieval dependencies (ChromaDB and the Ollama Python client). The Ollama service is installed separately. For offline use only, install `python -m pip install -e ".[api]"` instead and continue with step 5.

### 3. Set up local models

Open the Ollama app. If the service is not running, run `ollama serve` in a separate CMD window and leave it open. Download the models once, then check their names and digests.

```cmd
ollama pull qwen3.6:27b-q8_0
ollama pull nomic-embed-text:latest
ollama list
curl.exe http://127.0.0.1:11434/api/tags
```

The [online profile](configs/workflow.yaml) uses Qwen3.6 27B Q8_0 for evidence review and proposal comparison, and nomic-embed-text for embeddings. Allow enough disk space and memory for the 27B model and its 36,864-token context. The application checks the model digest before inference. A missing model or mismatched digest blocks the call without falling back to 14B.

### 4. Start the workspace

Keep Ollama running. Replace the example path with your project directory.

```cmd
cd /d "E:\project\Occupational-Fitness-Platform"
call .venv\Scripts\activate.bat
set "FITNESS_WORKFLOW_CONFIG=configs/workflow.yaml"
python -m uvicorn occupational_fitness_rag.api:app --host 127.0.0.1 --port 8017
```

The first launch may take longer while the vector index is prepared. Once the terminal shows `Application startup complete`, open the **[workspace](http://127.0.0.1:8017/)**. Keep the window open and press `Ctrl+C` to stop the server.

### 5. Run offline

To try the interface, rules and draft reports without downloading models, stop any server using port 8017 and run these commands from the project root.

```cmd
call .venv\Scripts\activate.bat
set "FITNESS_WORKFLOW_CONFIG=configs/workflow.offline.yaml"
python -m uvicorn occupational_fitness_rag.api:app --host 127.0.0.1 --port 8017
```

### 6. Verify the installation

In either mode, check the service from a second CMD window.

```cmd
curl.exe http://127.0.0.1:8017/health
```

A response containing `"status":"ok"` confirms API readiness. To check model inference, start the online profile, select **Vision** and submit the [synthetic vision case](data/cases/aftd_guideline_100_20261226/inputs/notes/CASE-AF7395F5.txt). Open the latest run under `outputs/runs/CASE-AF7395F5/` and check that `llm_judgment_audit.json` records `completed` and `qwen3.6:27b-q8_0`. Cases resolved directly by rules may skip inference. Offline runs are saved under `outputs/runs_offline/`. All reports are drafts for human review.

## Configuration reference

[Online profile](configs/workflow.yaml) · [Offline profile](configs/workflow.offline.yaml) · [Frontend source](src/occupational_fitness_rag/web/static/) · [C100 dataset](data/cases/aftd_guideline_100_20261226/)

The table shows the online defaults. Dotted keys describe nested YAML fields. For example, edit `model` under `llm` to change `llm.model`. Restart the server after editing the configuration.

| Setting | Where to edit | Default |
|---|---|---|
| Generation model and fingerprint | [llm.model and llm.model_digest](configs/workflow.yaml#L17-L24) | `qwen3.6:27b-q8_0` with a pinned digest |
| Generation endpoint | [llm.base_url](configs/workflow.yaml#L20) | `http://127.0.0.1:11434` |
| Context and timeout | [llm.context_length and llm.timeout_seconds](configs/workflow.yaml#L24-L38) | 36,864 tokens and 600 seconds |
| Embedding model and endpoint | [retrieval.embedding_model and retrieval.ollama_url](configs/workflow.yaml#L14-L16) | `nomic-embed-text` at `http://127.0.0.1:11434` |
| Retrieval and ranking | [retrieval.mode, candidate_k and top_k](configs/workflow.yaml#L7-L13) | Chroma, 20 candidates, up to 10 results |
| Vector index | [retrieval.persist_directory](configs/workflow.yaml#L12-L13) | `data/knowledge/indexes/chroma` |
| Rules and evidence sources | [rules, anchors and catalogue](configs/workflow.yaml#L3-L5) | [Rules](configs/rules/austroads_commercial_v1.yaml) · [Anchors](configs/source_anchors.json) · [Catalogue](data/knowledge/processed/source_catalogue.json) |
| Reports | [output_directory](configs/workflow.yaml#L6) | `outputs/runs/<case_id>/<run_id>/` |
| Active profile | [FITNESS_WORKFLOW_CONFIG](src/occupational_fitness_rag/api.py#L319) | `configs/workflow.yaml` |
| Frontend and API port | [Uvicorn command](#4-start-the-workspace) | `--port 8017` |

**Changing models.** Install the intended version with `ollama pull <model>:<tag>`. Verify its name and full digest against the intended release using `curl.exe http://127.0.0.1:11434/api/tags`, then update both fields in the profile. Changing the embedding model requires a new index.

**Changing ports.** If both models share one Ollama instance, update both endpoint URLs when its port changes. The [URL validator](src/occupational_fitness_rag/llm.py#L17-L25) accepts only loopback addresses. If you change the Uvicorn port, use the same port in the browser and health check.

## Project structure

The following tree shows the main directories in the full repository. The Windows sparse checkout includes only the directories needed to run the workspace.

```text
Occupational-Fitness-Platform/
├── pyproject.toml                 Dependencies and fitness-rag command
├── configs/                       Workflow profiles, rules and experiment settings
├── data/
│   ├── cases/                     Case notes, input inventories and evaluation references
│   └── knowledge/                 Guidelines, evidence catalogue and vector indexes
├── src/occupational_fitness_rag/
│   ├── api.py                     FastAPI application
│   ├── commands.py                Command-line entry point
│   ├── web/                       Routes, background jobs and PDF forms
│   │   └── static/                Frontend HTML, CSS and JavaScript
│   ├── case_intake/               Case parsing and fact verification
│   ├── rules/                     Clinical rules and routing
│   ├── ingestion/                 Guideline processing
│   ├── indexing/                  Index construction
│   ├── retrieval/                 Evidence search, ranking and citations
│   ├── pipeline/                  Assessment workflow and cascade
│   ├── llm.py                     Ollama client
│   ├── evaluation/                C100 audits, D2 comparisons and evaluation
│   ├── schemas/                   Python data models and validation
│   └── reporting/                 Draft reports and evidence presentation
├── schemas/                       Data exchange contracts
├── scripts/                       Setup and validation scripts
├── tools/                         Research and experiment utilities
├── tests/                         Automated tests
├── .github/workflows/             GitHub Actions
├── docs/                          Documentation
├── examples/                      Usage examples
└── outputs/                       Reports, run records and experiment archives
```
