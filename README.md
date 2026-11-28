<h1 align="center">Occupational Fitness Platform</h1>
<p align="center"><strong>Clinical-guideline RAG with an evidence trail you can inspect.</strong></p>
<p align="center">Patient facts → original guideline passages → local model reasoning → traceable drafts</p>

<p align="center">
  <a href="docs/macos_setup.md"><img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white" /></a>
  <a href="src/occupational_fitness_rag/web/"><img alt="FastAPI workspace" src="https://img.shields.io/badge/FastAPI-Workspace-009688?style=flat-square&amp;logo=fastapi&amp;logoColor=white" /></a>
  <a href="docs/retrieval_model_judgment.md"><img alt="Ollama local models" src="https://img.shields.io/badge/Ollama-Local_models-283A4E?style=flat-square" /></a>
  <a href="data/knowledge/raw/ap_g56_22.pdf"><img alt="Austroads AP-G56-22" src="https://img.shields.io/badge/Austroads-AP--G56--22-B48B36?style=flat-square" /></a>
</p>
<p align="center">
  <a href="#start-here"><strong>Quick start</strong></a> ·
  <a href="#see-it-in-action"><strong>See it in action</strong></a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#experiments">Experiments</a> ·
  <a href="#documentation">Documentation</a>
</p>

![Evidence you can trace. Reasoning you can inspect. Local clinical-guideline RAG with focused PDF citations.](docs/assets/readme-overview.svg)

A local-first workbench for commercial-driver fitness reviews. Connect a clinical note to **source-grounded facts, deterministic Red Flag rules, retrieved guideline originals and a reviewable model proposal**. Open a citation to inspect the relevant PDF sentences in their original page context.

The repository combines an integrated clinical workspace with a separate evaluation layer for retrieval, model selection and evidence screening.

<p align="center"><strong>5 assessment domains</strong> &nbsp; / &nbsp; <strong>10 experimental retrieval routes</strong> &nbsp; / &nbsp; <strong>4 local model variants</strong> &nbsp; / &nbsp; <strong>7 saved experiment conditions</strong></p>

> **Research preview.** Reports are drafts for clinician review. Experimental results use frozen engineering reference labels; independent clinical validation remains pending.

## Start here

**Explore first, run when ready.** Download the repository to open the [30 saved demonstration bundles](outputs/index.html) or [seven-condition comparison](outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/index.html#seven-overview). Saved HTML works without Ollama. GitHub displays its source; download the files to view the interface.

### Run on macOS / Apple Silicon

```bash
git clone --depth 1 https://github.com/Zicheng-Xie/Occupational-Fitness-Platform.git
cd Occupational-Fitness-Platform
bash scripts/bootstrap_macos.sh
bash scripts/start_workspace.sh --offline
```

Open **[localhost:8000](http://127.0.0.1:8000)** to try deterministic assessment without model inference. The setup script creates the project environment. For online inference, keep Ollama running and install the configured models.

<details>
<summary><strong>Enable local models / use Windows</strong></summary>

**Integrated online workflow — macOS**

```bash
ollama pull qwen3:14b
ollama pull nomic-embed-text:latest
bash scripts/start_workspace.sh
```

The integrated [`workflow.yaml`](configs/workflow.yaml) uses Qwen3 14B. Research models are selected independently in the review panel; their weights are separate downloads.

**Windows — deterministic workspace**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1 -Chroma
powershell -ExecutionPolicy Bypass -File scripts/start_workspace.ps1 -Offline
```

Run from the cloned project root. For online operation, install Ollama, pull the two models above and start without `-Offline`. The separate research service also needs the optional `review` dependencies.

[Mac setup / 中文](docs/macos_setup.md) · [Runbook](docs/runbook.md) · [Model-review service](docs/retrieval_model_judgment.md)

</details>

## See it in action

### Follow the citation all the way to the PDF

The evidence reader resolves a saved check to its **source ID, section, PDF page and selected wording**. Yellow annotations mark focused original excerpts within verified source bounds; zoom controls and the unmarked original remain available.

<a href="docs/assets/screenshots/evidence-reader.png"><img src="docs/assets/screenshots/evidence-reader.png" alt="Actual evidence reader for synthetic case CX-LONG-015: Section 10.3, PDF page 220, with two focused excerpts highlighted in the commercial visual-acuity column." width="100%" /></a>

<sub>Actual saved synthetic-case review: CX-LONG-015 / vision, Section 10.3, PDF page 220. The screenshot shows source inspection, not clinical validation. Click for full resolution.</sub>

**[How highlighting works →](docs/pdf_evidence_highlights.md)** · [Restore saved reviews](#inspect-saved-reviews) · [Screenshot provenance](docs/assets/screenshots/manifest.json)

## Built for inspectable assessment

<table>
<tr>
<td width="33%" valign="top"><p><strong>01 · Ground the facts</strong></p><p>Preserve patient wording, offsets, types, conflicts and missing values across five assessment domains.</p><a href="src/occupational_fitness_rag/case_intake/">Case intake →</a></td>
<td width="33%" valign="top"><p><strong>02 · Execute the rules</strong></p><p>Evaluate versioned YAML predicates and retain deterministic Red Flag outcomes as separate artifacts.</p><a href="configs/rules/austroads_commercial_v1.yaml">Rulebook →</a></td>
<td width="33%" valign="top"><p><strong>03 · Retrieve the originals</strong></p><p>Use exact binding or scoped hybrid retrieval; investigate graph and tree navigation in separate experiments.</p><a href="src/occupational_fitness_rag/retrieval/">Retrieval →</a></td>
</tr>
<tr>
<td valign="top"><p><strong>04 · Inspect the reasoning</strong></p><p>Review local-model conclusions beside case quotations and supplied guideline passages.</p><a href="src/occupational_fitness_rag/evaluation/retrieval_judgment.py">Review contract →</a></td>
<td valign="top"><p><strong>05 · Reopen the source</strong></p><p>Navigate to verified PDF excerpts with focused yellow highlights and preserved page context.</p><a href="src/occupational_fitness_rag/reporting/pdf_evidence.py">Evidence reader →</a></td>
<td valign="top"><p><strong>06 · Audit the experiment</strong></p><p>Inspect model fingerprints, exact requests, screening decisions, failures and reference agreement.</p><a href="docs/local_model_experiments.md">Evaluation protocol →</a></td>
</tr>
</table>

**Domains:** hearing · vision · hypertension · blackout · diabetes. **Inputs:** text, Markdown, text-layer PDFs and the supplied AFTD clinical-record form. The integrated workspace also prepares an editable fitness-to-drive report for practitioner review.

## Architecture

```mermaid
flowchart LR
    A["Clinical note / form"] --> B["Grounded facts"]
    B --> C["Deterministic rules"]
    C --> D["Exact binding / scoped RAG"]
    G["Original guideline PDF"] --> D
    D --> M["Local model proposal"]
    C --> R["Traceable draft report"]
    M --> R
    R --> H["Clinician review"]
    D -. "section / page / excerpt" .-> P["PDF evidence reader"]
    classDef input fill:#eef4ff,stroke:#7698c7,color:#193958
    classDef evidence fill:#e9f6f0,stroke:#64a48a,color:#174d3b
    classDef review fill:#fff6dc,stroke:#c3a54d,color:#5d4918
    class A,B input
    class D,G,P evidence
    class M,R,H review
```

**Clinical workflow:** source-grounded intake → rules → guideline evidence → model proposal and draft report. Rule outcomes and model proposals remain distinct. Exact and scoped semantic evidence paths share a versioned source catalogue.

**Research workflow:** frozen cases + retrieval → Top5 / Top10 → optional model screening → same-model judgment → reference comparison. The selector's keep/remove reasons are recorded separately; only the retained whole originals and original case enter the final judgment call.

<details>
<summary><strong>Engineering map, stack and implementation</strong></summary>

![Full implementation map including optional model stages, deterministic rules, evidence lookup and traceable reporting.](docs/assets/platform-architecture.svg)

| Component | Implementation |
|---|---|
| Typed intake and rules | Python ≥3.11 · Pydantic 2 · YAML · [`case_intake/`](src/occupational_fitness_rag/case_intake/) · [`rules/`](src/occupational_fitness_rag/rules/) |
| Evidence and indexes | Chroma · nomic-embed-text · BM25 / RRF · [`retrieval/`](src/occupational_fitness_rag/retrieval/) |
| Experimental routes | LightRAG · Microsoft GraphRAG · FlagEmbedding · Neo4j · PageIndex · [`tools/`](tools/) |
| Workspace and PDF forms | FastAPI · Uvicorn · PyMuPDF · [`web/`](src/occupational_fitness_rag/web/) |
| Provenance | SHA-256 fingerprints · source spans · saved JSON / JSONL · [`provenance.py`](src/occupational_fitness_rag/provenance.py) |

The full map includes optional extraction and semantic-review stages. The integrated main profile uses deterministic intake and evidence selection with a Qwen3 14B evidence-judgment call when evidence is available. The research panel has separate model selection and protocols.

[Architecture notes](docs/architecture.md) · [Field contracts](docs/contracts.md) · [Clinical integration](docs/team_integration.md)

</details>

## Experiments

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

## Inspect saved reviews

To serve the published Top5 records and open dynamic PDF citations, restore the curated archive from the project root after setup:

```bash
unzip -n outputs/experiments/complex_234_refinement_20261029/judgment_statistics_280/top5_review_records.zip
bash scripts/start_retrieval_review.sh --read-only
```

| View | Local address |
|---|---|
| Clinical workspace | [localhost:8000](http://127.0.0.1:8000) |
| Saved evidence reviews | [localhost:8781/refinement/](http://127.0.0.1:8781/refinement/index.html) |
| Seven-condition comparison | [Open local report](http://127.0.0.1:8781/refinement/judgment_statistics_280/index.html#seven-overview) |

Read-only mode displays saved results without resuming inference. The archive contains referenced audit JSON and manifests. Top10 records remain in their own experiment directories. [Restoration and provenance →](docs/local_model_experiments.md#audit-records-and-reproduction)

## Develop & contribute

The implementation is organized by workflow responsibility: [`case_intake/`](src/occupational_fitness_rag/case_intake/), [`rules/`](src/occupational_fitness_rag/rules/), [`retrieval/`](src/occupational_fitness_rag/retrieval/), [`evaluation/`](src/occupational_fitness_rag/evaluation/), [`reporting/`](src/occupational_fitness_rag/reporting/) and [`web/`](src/occupational_fitness_rag/web/).

After installing development dependencies, run `python -m pytest -q` and `bash scripts/test_web.sh`. The recorded [sync validation](docs/sync_validation_20261129.md) lists known baseline failures. Keep new experiment outputs separate from frozen runs; include the exact model, evidence policy, source fingerprints and validation evidence in a change.

[Report an issue](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/issues) · [Review data contracts](docs/contracts.md) · [Understand branch history](docs/branches.md)

## Documentation

| Goal | Guides |
|---|---|
| **Run the workspace** | [Mac setup / 中文](docs/macos_setup.md) · [Runbook](docs/runbook.md) · [Local-model review](docs/retrieval_model_judgment.md) |
| **Understand the system** | [Architecture](docs/architecture.md) · [Clinical integration](docs/team_integration.md) · [Contracts](docs/contracts.md) · [PDF highlights](docs/pdf_evidence_highlights.md) |
| **Inspect the research** | [Current model study](docs/local_model_experiments.md) · [200-case evaluation](docs/complex_long_200_evaluation.md) · [Retrieval refinement](docs/complex_234_retrieval_refinement.md) · [Graph routes](docs/external_graph_retrieval.md) |
| **Check readiness** | [Verification](docs/verification.md) · [Sync validation](docs/sync_validation_20261129.md) · [Deployment boundaries](docs/deployment.md) · [Prospective review](docs/prospective_case_review.md) |

## Project status

**v0.7.1 · Austroads AP-G56-22 · DRAFT / clinical review pending.** The browser workspace, clinical PDF adapters, evidence reader and saved experiment reports are implemented. Independent clinical validation, OCR, institutional access controls and formal electronic sign-off remain future work. The last sync validation recorded **1,031 passing Python checks, six failures also reproduced on prior main, and 12 passing frontend checks**.

<sub>README design study: [six public repositories with 10,000+ stars](docs/readme_design_notes.md). The structure adapts their presentation patterns; the artwork, screenshots and project results here are our own repository artifacts.</sub>
