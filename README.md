<h1 align="center">Occupational Fitness Platform</h1>

<p align="center"><strong>From clinical notes to source-linked judgments.</strong></p>
<p align="center">Grounded facts · Deterministic rules · Guideline RAG · Local model review</p>

<p align="center">
  <img alt="Python 3.11 and newer" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white" />
  <img alt="FastAPI local workspace" src="https://img.shields.io/badge/FastAPI-Local_API-009688?style=flat-square&amp;logo=fastapi&amp;logoColor=white" />
  <img alt="Ollama local inference" src="https://img.shields.io/badge/Ollama-Local_inference-253748?style=flat-square" />
  <img alt="Austroads AP-G56-22 guideline baseline" src="https://img.shields.io/badge/Austroads-AP--G56--22-D2A84A?style=flat-square" />
  <img alt="Version 0.7.1" src="https://img.shields.io/badge/Version-0.7.1-586B83?style=flat-square" />
</p>

<p align="center">
  <a href="#what-you-can-inspect">Capabilities</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#model-experiments">Results</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Documentation</a>
</p>

![Local-first workflow: grounded case facts, Red Flag rules, guideline lookup, local-model review and source-linked draft reports.](docs/assets/readme-overview.svg)

A local-first assessment workspace for occupational-health teams and commercial-driver reviews. It connects each case to **typed patient facts, executable rules, original guideline passages and inspectable model reasoning**—including the exact PDF sentences behind a saved check.

The integrated application includes clinical PDF forms and a browser workspace. A separate research layer compares retrieval strategies, local models and evidence-selection policies on frozen synthetic cases.

| Assessment scope | Retrieval research | Local-model comparison | Saved demonstrations |
|:---:|:---:|:---:|:---:|
| **5 domains** | **10 routes** | **7 experiment conditions** | **30 report bundles** |
| Hearing · vision · hypertension · blackout · diabetes | Vector · lexical · hybrid · graph · tree navigation | Four model variants · Top5 / Top10 · screening | HTML · Markdown · JSON · evidence links |

> **Research preview · clinical review pending.** Rule outcomes and model proposals remain distinct, reviewable artifacts. Experimental scores measure agreement with authored engineering references; independent clinical validation remains pending.

## What you can inspect

- **A conclusion with its evidence chain.** Follow a patient quotation to the applied rule, retrieved original, PDF section and page. [Workflow & contracts →](docs/contracts.md)
- **Focused yellow PDF highlights.** Open the cited page with selected original sentences highlighted within verified source bounds. Original PDF bytes are preserved. [Highlighting implementation →](docs/pdf_evidence_highlights.md)
- **Evidence selection before judgment.** Inspect each Top10 candidate's keep/remove decision, reason and source identity, then the same model's judgment over the retained complete originals. [Experiment protocol →](docs/local_model_experiments.md)
- **Model and evidence-budget trade-offs.** Compare model footprint, Yes/No/insufficient distributions, reference agreement, paired outcomes and confusion metrics. [Seven-condition report →](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview)
- **Clinical forms and saved reviews.** Read the supplied AFTD clinical-record PDF, prepare an editable fitness report, and reopen saved model decisions through the local workspace. [Team integration →](docs/team_integration.md)

## Architecture

The application separates **grounded intake and rule evaluation** from **guideline retrieval and model review**. Exact-source binding and scoped semantic retrieval share the same original-source catalogue; reports retain the rule result, evidence and model proposal for inspection.

| Layer | Engineering mechanism | Implementation |
|---|---|---|
| **Grounded intake** | Text / Markdown / text-layer PDF intake; quotations, offsets, typed facts, conflicts and missing values | [`case_intake/`](src/occupational_fitness_rag/case_intake/) · Pydantic · PyMuPDF |
| **Rule evaluation** | Versioned YAML predicates, five-domain applicability and deterministic Red Flag outcomes | [`rules/`](src/occupational_fitness_rag/rules/) · [`red_flag.py`](src/occupational_fitness_rag/red_flag.py) |
| **Evidence retrieval** | Exact source binding; Chroma embeddings; BM25 / RRF; separate graph and tree experiments | [`retrieval/`](src/occupational_fitness_rag/retrieval/) · [`indexing/`](src/occupational_fitness_rag/indexing/) |
| **Local model review** | Original case + supplied evidence; source-bound checks; serialized calls; saved requests, responses and failures | [`retrieval_judgment.py`](src/occupational_fitness_rag/evaluation/retrieval_judgment.py) · Ollama |
| **Evidence reader** | Verified PDF rectangles, excerpt offsets, per-line annotations, zoomable page rendering | [`pdf_evidence.py`](src/occupational_fitness_rag/reporting/pdf_evidence.py) · PyMuPDF |
| **Workspace & provenance** | FastAPI job orchestration, clinical forms, SHA-256 fingerprints and immutable run bundles | [`web/`](src/occupational_fitness_rag/web/) · [`pipeline/`](src/occupational_fitness_rag/pipeline/) · [`provenance.py`](src/occupational_fitness_rag/provenance.py) |

<details>
<summary><strong>Expand the full implementation map</strong></summary>

![Two-module engineering map, including optional model stages, rule evaluation, evidence lookup and draft reporting.](docs/assets/platform-architecture.svg)

[Full-size diagram](docs/assets/platform-architecture.svg) · [Architecture notes](docs/architecture.md) · [Clinical PDF integration](docs/team_integration.md)

The map includes optional extraction and semantic-review stages. The integrated `configs/workflow.yaml` profile uses deterministic intake and evidence-mode selection, followed by a Qwen3 14B evidence-judgment call when evidence is available. The research review panel has its own model selection and protocols.

</details>

## Model experiments

**200 synthetic cases → 280 evaluation options → seven saved conditions.** The options comprise 240 single-domain reviews and 40 whole-case reviews, drawn from 40 scenario families. They are correlated evaluation scopes, rather than 280 independent patients.

All seven conditions use **PageIndex + RRF predicate navigation / Literal facets** with **Exact Top K only (legacy)**. Screened conditions first select from the actual Top10 candidates, then send the retained whole originals and original case to the same model. Reference answers are excluded from model inputs.

### Model footprint × evidence policy

Cells show **three-label reference agreement**, followed by **matching / valid outputs**. Rows follow local model weight size, measured in decimal GB. Snapshot: **2026-11-26**; published: **2026-11-29**.

| Local model | Weights | Top5 direct | Top10 direct | Top10 screened |
|---|---:|:---:|:---:|:---:|
| Qwen3.5 9B · Q4_K_M | **6.55 GB** | 60.07%<br>167 / 278 | Not run | **63.21%**<br>177 / 280 |
| Qwen3.5 9B · Q8_0 | **10.45 GB** | 54.64%<br>153 / 280 | Not run | Held; no judgments |
| Qwen3.5 27B · Q4_K_M | **17.48 GB** | 65.71%<br>184 / 280 | Not run | Not run |
| Qwen3.6 27B · Q8_0 | **29.98 GB** | **73.21%**<br>205 / 280 | 70.97%<br>198 / 279 | 70.61%<br>197 / 279 |

**What the saved comparison shows:** Qwen3.6 27B Q8 Top5 has the highest observed agreement. For its two Top10 conditions, the same 278 valid options yield **71.22% direct** versus **70.50% screened**. This run does not establish a screening improvement. The completed 9B Q4 screening run retained **2,010 / 2,512** actual candidates and removed **502**; its missing Top10-direct control limits screening-specific conclusions.

<p>
  <a href="outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview"><strong>Explore the seven-condition report →</strong></a><br>
  <a href="outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/seven_experiment_comparison.json">Comparison JSON</a> ·
  <a href="docs/local_model_experiments.md">Protocol & audit records</a> ·
  <a href="outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-binary">Confusion metrics</a>
</p>

<details>
<summary><strong>How to read the scores, failures and binary metrics</strong></summary>

- **Three labels:** Yes, No and insufficient information. The reference labels are frozen engineering expectations, pending clinical review.
- **Denominators:** each condition planned 280 options. Top5 9B Q4 has two failures; each 27B Top10 condition has one. The table above uses valid outputs. The report also shows all-280 agreement and the common **276-option** valid cohort.
- **Binary metrics:** No is positive. Only the **158** reference Yes/No options are eligible. Model abstentions and failures are counted separately with answer coverage; the common binary cohort contains **63** options. Conditional binary accuracy is distinct from all-280 agreement.
- **Execution status:** 9B Q4 Top10 screened is complete. 9B Q8 Top10 remains held after preliminary selection work, with no valid judgments. 9B Q4 Top10 direct has not run.
- **Recovery audit:** 25 original 27B selection failures were recovered with indexed-sentence binding; the failed observations and recovery protocol remain recorded.

[Full metric definitions and reference status →](docs/local_model_experiments.md#metrics-and-reference-status)

</details>

<details>
<summary><strong>Earlier retrieval and judgment milestones</strong></summary>

These use separate frozen corpora, cases and protocols. Their scores are not interchangeable with the seven-condition study above.

| Study | Saved observation | Evidence |
|---|---|---|
| Reviewed 88-original corpus | Hybrid RRF: **91.85% Top5 / 98.89% Top10** reference-original coverage on 45 source-labeled scopes | [Scope88 study](docs/scope88_retrieval_optimization.md) |
| Criterion-prefix / native-frontier routes | Each reaches **95.56% / 100.00%** Top5 / Top10 coverage; actual model-packet coverage is scored separately | [Qualified comparison](outputs/experiments/scope88_optimization_comparison_v2/index.html) |
| Case-allocation judgment comparison | **990 / 990** conditions; **957** accepted responses and **33** failures. Higher evidence coverage did not establish better overall judgment | [Findings](docs/case_allocation_judgment_findings.md) |
| Prospective review preparation | **12** new synthetic notes prepared; independent annotation and prospective execution remain pending | [Review protocol](docs/prospective_case_review.md) |

The retained corpus still needs independent layout, applicability and clinical review. Microsoft GraphRAG's recorded vision-index extraction failure qualifies the affected historical measurements.

</details>

## Quick start

### macOS / Apple Silicon

Start with the deterministic offline workspace:

```bash
git clone https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
bash scripts/bootstrap_macos.sh
bash scripts/start_workspace.sh --offline
```

Open **http://127.0.0.1:8000**. The setup script installs the project environment; offline operation uses deterministic rules without model services.

<details>
<summary><strong>Enable the integrated online workflow</strong></summary>

Install and start Ollama, download the integrated profile's models, then run:

```bash
ollama pull qwen3:14b
ollama pull nomic-embed-text:latest
bash scripts/start_workspace.sh
```

The clinical workflow's `configs/workflow.yaml` retains its Qwen3 14B configuration. The research panel separately supports Qwen3.5 9B Q4/Q8, Qwen3.5 27B Q4 and Qwen3.6 27B Q8. Model weights are installed separately from the repository.

[Chinese Mac setup guide](docs/macos_setup.md) · [Workflow configuration](configs/workflow.yaml)

</details>

<details>
<summary><strong>Windows setup</strong></summary>

```powershell
git clone https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1 -Chroma
powershell -ExecutionPolicy Bypass -File scripts/start_workspace.ps1 -Offline
```

For online operation, install Ollama and pull `qwen3:14b` and `nomic-embed-text:latest`, then start without `-Offline`. For the separate research review service, install the optional `review` dependencies and follow the [review-service guide](docs/retrieval_model_judgment.md).

</details>

### Explore saved results

The [30 demonstration bundles](outputs/index.html) and [seven-condition statistics](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html) can be opened after downloading the repository. **GitHub shows HTML source; download it or use the local service to view the interface.**

To restore the published Top5 audit records and serve saved decisions with dynamic PDF highlights:

```bash
unzip -n outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records.zip
bash scripts/start_retrieval_review.sh --read-only
```

| Local view | Address |
|---|---|
| Clinical workspace | `http://127.0.0.1:8000` |
| Compact TXT intake | `http://127.0.0.1:8000/simple` |
| Retrieval and saved model review | `http://127.0.0.1:8781/refinement/index.html` |
| Seven-condition comparison | `http://127.0.0.1:8781/refinement/judgment_statistics_280/index.html#seven-overview` |

The read-only review service displays saved results without resuming inference. Its audit archive contains referenced JSON records and manifests. Top10 records are published separately with their experimental outputs. [Restoration details →](docs/local_model_experiments.md#audit-records-and-reproduction)

## Repository map

```text
src/occupational_fitness_rag/
├── case_intake/       Source-grounded notes, facts and review
├── rules/             Deterministic assessment predicates
├── retrieval/         Exact binding and scoped retrieval
├── evaluation/        Frozen research protocols and model review
├── reporting/         Draft reports and focused PDF evidence
├── pipeline/          Workflow orchestration
└── web/               API routes, browser workspace and clinical forms
configs/               Workflow profiles, rules and experiment settings
data/                  Original guideline, knowledge units and synthetic cases
tools/                 Experiment runners, validators and report builders
tests/                 Contract, provenance, workflow and frontend checks
outputs/               Saved reports and inspectable experiment artifacts
```

## Documentation

| Explore | Start here |
|---|---|
| **System & integration** | [Architecture](docs/architecture.md) · [Team integration](docs/team_integration.md) · [Field contracts](docs/contracts.md) |
| **Run & inspect** | [Mac setup / 中文](docs/macos_setup.md) · [Runbook](docs/runbook.md) · [Local-model review](docs/retrieval_model_judgment.md) · [PDF highlights](docs/pdf_evidence_highlights.md) |
| **Current experiments** | [Seven-condition study](docs/local_model_experiments.md) · [200-case evaluation](docs/complex_long_200_evaluation.md) · [Retrieval refinement](docs/complex_234_retrieval_refinement.md) |
| **Research methods** | [Ten-route study](docs/complex_234_ten_method_study.md) · [Graph extensions](docs/external_graph_retrieval.md) · [Case allocation](docs/case_evidence_allocation.md) · [Source-bound reasoning](docs/source_bound_reasoning.md) |
| **Verification & boundaries** | [Sync validation](docs/sync_validation_20261129.md) · [Verification](docs/verification.md) · [Deployment](docs/deployment.md) · [Prospective review](docs/prospective_case_review.md) |
| **Branches & history** | [Branch relationships](docs/branches.md) · [Collaboration integration](docs/collaboration_integration.md) · [Root-file inventory](docs/root_file_inventory.md) |

<details>
<summary><strong>Which branch should I use?</strong></summary>

Use **[main](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/main)** for the integrated clinical workspace, PDF forms, evidence review and published experiments. The other branch names identify earlier research or integration histories. Their ancestry, pinned SHAs and code relationships are documented in the [branch guide](docs/branches.md).

</details>

---

**Status:** v0.7.1 · Austroads AP-G56-22 · DRAFT / clinical review pending. The 2026-11-29 sync validation records 1,031 passing Python checks, six failures also reproduced on the prior main code, and 12 passing frontend checks. Independent clinical validation, OCR, institutional access controls and formal electronic sign-off remain future work. [Validation record](docs/sync_validation_20261129.md) · [Deployment boundaries](docs/deployment.md)
