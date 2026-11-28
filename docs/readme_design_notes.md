# README design study — 2026-11-29

The main README was revised after inspecting the source READMEs and repository metadata of six public GitHub projects, each above 10,000 stars at the time of this study. Stars establish the requested sample threshold; the design observations below come from the actual README structure and contents.

## Source snapshots and adaptations

| Repository | Stars at inspection | Observed presentation pattern | Adaptation in this repository |
|---|---:|---|---|
| [langgenius/dify](https://github.com/langgenius/dify/blob/0fe00f2c6a48572375cec07160701baff52a1ab4/README.md) | 162,049 | A branded cover and direct product/deployment/documentation links precede a short introduction and an early executable quick start. | Keep the opening compact; expose a model-free starting path before the implementation catalogue. |
| [infiniflow/ragflow](https://github.com/infiniflow/ragflow/blob/70ed4c95d7eb4af7d893da7d340a4a02550a3b50/README.md) | 94,864 | Get Started precedes animated product demonstrations. Citation inspection and architecture each have a distinct destination. | Show the real PDF reader prominently, and give provenance, architecture and benchmark inspection their own links. |
| [Mintplex-Labs/anything-llm](https://github.com/Mintplex-Labs/anything-llm/blob/b01447009150507ae0cfd1304e3492fcaf2a92d8/README.md) | 68,725 | A concrete user-oriented promise is followed immediately by a working-product demo; longer explanations use disclosure sections. | Use an actual saved case screenshot, specific capability descriptions and optional setup details. |
| [HKUDS/LightRAG](https://github.com/HKUDS/LightRAG/blob/640b3b045a1411647fea3a951a9c7850d84cdcf5/README.md) | 40,923 | Installation, the graph-based mechanism, the API/server UI and detailed model configuration are separately explained. | Separate the integrated clinical workflow from the controlled retrieval-to-judgment experiment and its model settings. |
| [open-webui/open-webui](https://github.com/open-webui/open-webui/blob/926f826eaef6179c092a936eede6c7363e425975/README.md) | 159,721 | A short product definition and real demonstration lead into small, executable installation paths; deeper configuration moves to documentation. | Use one clear start, concise default commands and linked guides instead of a long front-page runbook. |
| [vllm-project/vllm](https://github.com/vllm-project/vllm/blob/162277e73f2562d040c35d3677f296bc4379b3b9/README.md) | 97,756 | A concise identity and navigation precede mechanism-oriented capability groups and a short getting-started section. | Tie each advertised capability to a mechanism and source path; keep experimental observations separate from product capability claims. |

## Source identity

The links above pin repository commits. The following blob fingerprints identify the README text inspected through the GitHub connector; star counts are a dated snapshot.

| Repository | README blob SHA |
|---|---|
| langgenius/dify | `1f2414728c9837eb0248680e1d1443c7b94a304d` |
| infiniflow/ragflow | `3f6d834686238b81ae2ef134c623bc7aa59cee43` |
| Mintplex-Labs/anything-llm | `381da2fd7a9894c6e64e6f961ebd38a5636958a3` |
| HKUDS/LightRAG | `f35ab317d83374e9d1be990e986f5f939fee8a7d` |
| open-webui/open-webui | `f2262f90c1de38190e3399919f162d53527a576a` |
| vllm-project/vllm | `d01261427d0535d9e8f2494f1fc6704e6488bbf4` |

## Concrete changes

1. **Reduce time to first useful action.** A compact cover and navigation lead to saved demonstrations and a four-command Mac setup. Online/Windows variants expand on demand.
2. **Show a working product.** The evidence reader screenshot comes from a saved synthetic vision case. The comparison screenshot comes from the existing seven-condition dashboard. Both are browser captures of actual outputs, with source hashes and capture bounds in the [screenshot manifest](assets/screenshots/manifest.json).
3. **Make features inspectable.** Six capability cells connect the user-visible behavior to implementation files or protocols. The diagram shows separate rule and model outputs and the source-evidence relationship.
4. **Make the evaluation legible.** A model-size/evidence-policy matrix retains every published result and valid-output denominator. Failure accounting, unanswered controls and binary metric scope remain available in a disclosure section and the protocol.
5. **Preserve progressive detail.** Default use is short; the full engineering map, stack, dashboard and metric definitions expand without dominating the first reading.
6. **Offer a real developer route.** Source directories, test commands, known validation findings, issue reporting and frozen-run conventions are linked from the homepage.

## Artifact checks

- No upstream logos, screenshots, animations or copied promotional text were added. The cover is project-specific SVG; demonstration images show this repository's saved interface and supplied guideline source.
- The numerical snapshot remains dated 2026-11-26, published 2026-11-29. No new model inference was run for this presentation update.
- Repository-relative files, heading anchors, table structure, screenshot metadata and the seven result cells are checked during preparation. Browser previews cover desktop and narrow layouts.
- The existing clinical-review status, missing controls and known baseline test failures remain visible through concise status text and source links.

## What this study changes

This revision applies presentation and navigation patterns. It does not imply endorsement by the referenced projects, transfer their benchmarks, or establish independent clinical accuracy for the present software.

