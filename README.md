<h1 align="center">Occupational Fitness Platform</h1>
<p align="center"><strong>Local clinical-guideline RAG, with source-bound verification.</strong></p>
<p align="center">Original evidence → competing proposals → checked claims → traceable review</p>
<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-355C91?style=flat-square" />
  <img alt="Ollama local inference" src="https://img.shields.io/badge/Inference-Local_Ollama-197C73?style=flat-square" />
  <img alt="Evidence provenance" src="https://img.shields.io/badge/Evidence-Source_bound-6255A0?style=flat-square" />
  <img alt="Research preview" src="https://img.shields.io/badge/Status-Research_preview-A4773D?style=flat-square" />
</p>
<p align="center"><a href="#quick-start">Quick start</a> · <a href="#method">Method</a> · <a href="#100-case-development-study">Results</a> · <a href="#reproduce-and-inspect">Reproduce</a> · <a href="docs/d2-workflow-guide.html">中文流程说明</a></p>

![Source-grounded D2 method: frozen evidence, model-specific proposal paths, independent premise audit, comparative review, bounded repair and post-inference scoring.](docs/assets/d2-method-overview.png)

A local-first workbench for commercial-driver fitness review against **Austroads AP-G56-22**. It connects case text to original guideline passages, preserves source locations, and separates model proposals from deterministic rules and practitioner sign-off.

The repository contains **two connected but distinct tracks**:

| Clinical workspace | Research & evaluation |
|---|---|
| Intake, versioned rules, exact/scoped evidence, draft reports and editable clinical PDF forms | Frozen retrieval, local-model comparisons, evidence screening and D2 source-bound comparative verification |
| Production profile: Qwen3 14B, configured separately | Qwen3.6 27B Q8 and Qwen3.5 9B Q4 D2 experiments |
| Evidence reader and practitioner review | Raw requests, responses, source hashes, runtime and paired outcome changes |

**Five domains:** hearing · vision · hypertension · blackout · diabetes.

> Research preview. Outputs require clinical review. Reported scores measure agreement with engineering reference labels on synthetic development cases; they do not establish independent clinical validity.

## Quick start

```bash
git clone https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
bash scripts/bootstrap_macos.sh
bash scripts/start_workspace.sh --offline
```

Open [localhost:8000](http://127.0.0.1:8000) for the integrated workspace without model inference. For the online production profile, install Ollama, pull `qwen3:14b` and `nomic-embed-text:latest`, then run `bash scripts/start_workspace.sh`. Research model weights are separate downloads, not included in this repository.

**Inspect the completed study without starting models:**

```bash
.venv/bin/python -m tools.serve_aftd100_progress --port 8786
```

- [Unified comparison](http://127.0.0.1:8786/#unified-comparison): historical methods and **separate direct-path / screened-path D2 columns**.
- [Plain-language workflow guide / 中文](http://127.0.0.1:8786/workflow-guide): stable section IDs, model-path explanations, glossary and full workflow image.
- [Offline guide](docs/d2-workflow-guide.html): self-contained HTML; download and open locally. GitHub displays HTML source rather than running it.

[Mac setup](docs/macos_setup.md) · [Windows / runbook](docs/runbook.md) · [Model-review service](docs/retrieval_model_judgment.md)

## Method

### 1 · Preserve evidence

The research protocol freezes **PageIndex + RRF predicate navigation / Literal facets**, **Exact Top K only (legacy)** and the original case text. Top10 is an evidence budget, not ten patients or ten votes. Retrieval results are not expanded or padded to manufacture missing passages.

### 2 · Prepare same-model proposals

| D2 variant | Authoritative evidence | Proposals under review | Fallback |
|---|---|---|---|
| Qwen3.6 · direct lineage | Complete original Top10, source-bound facts and arithmetic support | M1 fact-augmented judgment / A workflow-optimized judgment | A |
| Qwen3.5 · direct | Complete original Top10, unchanged order | Historical direct / historical screened judgment | Historical direct |
| Qwen3.5 · screened | Complete originals retained by the frozen same-model selector | Historical screened / historical direct judgment | Historical screened |

The Qwen3.6 path includes M1/A optimization before D2; it is not a screened run or an unchanged 78% baseline with a validator attached. In Qwen3.5 direct D2, the alternative screened proposal does **not** remove evidence. In screened D2, quotations in a historical proposal cannot restore discarded passages as authoritative evidence.

### 3 · Verify the premises, then compare the conclusions

1. **Independent premise audit.** The same model reads the case and permitted evidence without seeing the previous judgments. It binds decisive observations, missing information and conflicts to original sentences and clauses.
2. **P/Q comparative review.** Counterbalanced, unlabeled historical proposals are reviewed alongside the full case, permitted originals and audit observations. A defective explanation alone does not establish a wrong final category.
3. **Program validation.** Fixed P/Q fields, one-based local claim indices, source binding, module coverage and category consistency are checked. The program aggregates module findings into Fit / Unfit / Insufficient information.
4. **Bounded repair.** A stage may receive one targeted validation retry. If it still fails, retain the declared incumbent and report the failure separately. Resource errors and user pauses stop with resumable state.

Source and structure checks do not certify the model's clinical interpretation. Runs are serialized under an exclusive model-experiment lock. All original requests, responses, retries and recorded timings are retained.

### 4 · Keep scoring outside inference

Preparation and inference deny access to reference/gold files and scored reports, resolving aliases before access checks. Only after all 100 cases reach terminal records does a **separate scoring process** read the reference labels. Historical predictions are fallible candidate opinions, never supplied as reference answers.

[Implementation: D2](src/occupational_fitness_rag/evaluation/comparative_correction_repaired.py) · [Qwen3.5 direct adapter](src/occupational_fitness_rag/evaluation/direct_d2.py) · [Screened adapter](src/occupational_fitness_rag/evaluation/screened_d2.py)

## 100-case development study

**100 synthetic case texts · 50 single-domain + 50 dual-domain · five assessment domains.** All rows use this same development cohort. Reference labels are 40 Fit / 40 Unfit / 20 Insufficient information. Each score uses a denominator of 100.

| Model and evidence path | Actual paired baseline | D2 agreement | Corrected | Regressed | Net |
|---|---:|---:|---:|---:|---:|
| **Qwen3.6 27B Q8 · direct lineage, M1/A optimized** | A: 84/100 | **95/100 · 95%** | 12 | 1 | +11 |
| **Qwen3.5 9B Q4 · direct Top10** | Historical direct: 65/100 | **83/100 · 83%** | 20 | 2 | +18 |
| **Qwen3.5 9B Q4 · screened Top10** | Historical screened: 70/100 | **85/100 · 85%** | 20 | 5 | +15 |

Corrected means baseline wrong → D2 right; regressed means baseline right → D2 wrong. A changed label can remain wrong, so corrected + regressed does not necessarily equal all label changes. “Retained” is not synonymous with “validated successfully”: failed verification stages can fall back to an existing valid prediction.

The Qwen3.6 study reused uniformly revalidated, unscored D responses and called the model for unresolved stages; both Qwen3.5 D2 studies made fresh verification calls. New-call overhead, historical dependencies and full from-scratch latency are distinct quantities. The same 100 cases have informed iterative development; these are not held-out generalization results or evidence of zero regression.

[Machine-readable publication summary](outputs/experiments/d2_publication_summary_20261213.json) · [Qwen3.6 protocol](docs/aftd100_q36_accuracy.md) · [Qwen3.5 direct protocol](docs/aftd100_q35_direct_d2.md) · [Qwen3.5 screened protocol](docs/aftd100_q35_screened_d2.md)

## Reproduce and inspect

The integrated application retains upstream main's clinical forms, evidence highlighting and default profile. Frozen experiments also pin exact local source bytes, including configuration. A separate source snapshot preserves those dependencies without reverting the application to an older local UI.

```bash
# Create an isolated copy with the exact local research sources restored.
.venv/bin/python tools/materialize_research_snapshot.py /absolute/path/to/research-copy
```

Use the isolated copy when checking source fingerprints or resuming frozen protocols. The command refuses an existing destination and does not change the integrated checkout. Install dependencies in that copy, keep reference files separate from inference, and use its recorded model fingerprints. A saved-data dashboard can be served directly from main without restoring research sources or running Ollama.

| Inspect | Location |
|---|---|
| Qwen3.6 direct-lineage D2 | [Results](outputs/experiments/aftd100_q36_correction_d2/results.json) · [Records](outputs/experiments/aftd100_q36_correction_d2/) |
| Qwen3.5 direct D2 | [Results](outputs/experiments/aftd100_q35_q4_direct_d2_20261213/results.json) · [Records](outputs/experiments/aftd100_q35_q4_direct_d2_20261213/) |
| Qwen3.5 screened D2 | [Results](outputs/experiments/aftd100_q35_q4_screened_d2_20261212/results.json) · [Records](outputs/experiments/aftd100_q35_q4_screened_d2_20261212/) |
| Plain-language workflow | [Self-contained HTML / 中文](docs/d2-workflow-guide.html) |
| Source snapshot | [Manifest](outputs/reproducibility/local_research_20261213/manifest.json) |
| Synchronization checks | [Validation record](docs/sync_validation_20261213.md) |

The commit includes available synthetic inputs, frozen retrieval evidence, partial/stopped explorations and completed results. An unfinished exploration remains labeled unfinished. Local virtual environments, model weights, process state, caches and personal drafts are excluded.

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

## Clinical workspace & source inspection

The application provides text and clinical-form intake, source-grounded field handling, versioned Red Flag rules, exact/scoped retrieval, original-page PDF highlighting, draft reports and an editable fitness-to-drive form for practitioner review. Experimental D2 is a separate evaluation pipeline; it does not automatically replace this production path or sign a clinical report.

[![Saved PDF evidence reader with original-page highlighting.](docs/assets/screenshots/evidence-reader.png)](docs/pdf_evidence_highlights.md)

[Architecture](docs/architecture.md) · [Clinical integration](docs/team_integration.md) · [PDF evidence](docs/pdf_evidence_highlights.md) · [Contracts](docs/contracts.md)

## Develop

```bash
python -m pytest -q
bash scripts/test_web.sh
```

The publication validation records observed passes and failures rather than describing an incomplete test run as green. Byte-pinned research artifacts are retained without reformatting. Configuration changes, model substitutions and evidence-policy changes belong in new experiment manifests.

| Topic | Documentation |
|---|---|
| Deployment | [Runbook](docs/runbook.md) · [Readiness](docs/deployment.md) · [Prospective review](docs/prospective_case_review.md) |
| Research | [D2 workflow guide](docs/d2-workflow-guide.html) · [Model experiments](docs/local_model_experiments.md) · [RAG diagnostics](docs/rag_diagnostics.md) |
| Provenance | [Source contracts](docs/contracts.md) · [Earlier validation](docs/sync_validation_20261129.md) · [Current validation](docs/sync_validation_20261213.md) |

<p align="center"><sub>Built for inspectable evidence, reproducible experiments and practitioner review.</sub></p>
