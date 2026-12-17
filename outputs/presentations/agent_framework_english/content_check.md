<!-- Slide number: 1 -->
OCCUPATIONAL FITNESS AGENT
Current Assessment Method for the 100 Cases
Each case receives fresh evidence retrieval and an independent audit. Complex cases receive a further review of two proposals.

Clinical Case
Fresh Evidence Retrieval
Fact Extraction and Validation
Independent Evidence Audit
Full notes for commercial drivers.
Covers five assessment areas.
Uses PageIndex and rank fusion.
Literal facets refine retrieval.
Keeps up to ten original sources.
A 4B model extracts facts. Conflicts
or failures trigger a 27B review.
A 27B model checks original sources
before proposals are generated.

Reuses the corpus and indexes. Each case receives fresh retrieval.

No. Run two sequential assessments.
Audit criteria
satisfied?

Yes

M1: Verified Fact Assessment
A: Calculation Support
Review of Proposals P and Q
Traceable Assessment Result
Uses the complete case, retrieved
sources and verified patient facts
to produce the first assessment.
Adds exact calculations to the same
sources. Checks applicable clauses
before stating a second assessment.
M1 and A receive labels P and Q.
The model reviews source text and
independent audit findings.
The program derives comparisons
and checks source consistency.
Reports fit, unfit or insufficient
information, with evidence for each
condition and a record of the route.

M1 and A are separate assessments. A does not read the M1 result. Anonymous labels P and Q alternate across cases. Reference labels stay isolated.

Each stage permits one repair attempt. Failed audits or reviews retain A and flag the failure. An invalid M1 or A is recorded as a technical failure.

After Batch Completion

100 Case Outcomes
Independent Scoring
Results and Case Reports
Reference labels enter only here.

Includes failed cases.
Opens the reference labels.
Reports agreement, elapsed time and evidence.
The full case notes and guideline text remain available throughout. Program checks do not establish clinical correctness.

### Notes:
This diagram documents the current assessment pipeline for the existing 100 case development cohort. The visual design follows the supplied 13 July presentation. All shapes, labels and connectors remain editable.
Each case receives fresh PageIndex navigation and retrieval with reciprocal rank fusion and literal facets. The original ranking contains at most ten sources and is not padded. The fixed guideline corpus and indexes are reused, while old case rankings and model predictions are not reused.
A Qwen3.5 model with 4B parameters extracts patient facts. Program validators check type, range, literal source locations, subject, time and field meaning. Conflicts, unresolved candidates or extraction failure trigger extraction and semantic review by the Qwen3.6 model with 27B parameters. The complete source text remains available.
The independent audit runs before either proposal exists. It reads the original case, guideline sources and verified facts. The program can accept a fit, unfit or insufficient information result only when its audit criteria hold. Other cases enter the complex review branch.
M1 means an assessment based on verified patient facts. It reads the complete case, original retrieved sources and verified facts to generate a first proposal. A means an assessment supported by exact calculations. It uses the same source material and facts, adds arithmetic and assessment date context, checks applicable clauses first, and states the conclusion last. A does not read the M1 result. Both proposals are generated in separate calls to the same 27B model, executed sequentially.
P and Q are anonymous labels for M1 and A. Their order is counterbalanced using a hash of the original case text, so neither label has a fixed identity. The comparative review reads both labelled proposals, the complete sources and the independent audit findings. It may reach a result different from either proposal. The compact implementation asks the model to settle each condition using source bound claims. The program then derives the comparison dispositions and claim indices and validates source binding and category consistency. This is not a majority vote or a forced choice between the proposals.
One repair attempt is allowed per stage. If an audit or comparative review fails but A is valid, A is retained and the failure remains visible. An invalid required M1 or A produces a technical failure. Network and resource errors can stop execution while preserving records.
Only after all 100 cases have terminal records does a separate scoring process read reference labels. All 100 cases remain in the denominator, including technical failures. Elapsed time includes retrieval, model switching and retries. Source and structural checks do not certify clinical correctness. The diagram makes no claim about final batch performance.
Implementation sources include fast_cascade.py, run_aftd100_fast_cascade.py, clinical_review_support.py, comparative_correction.py and premise_correction.py.

<!-- Slide number: 2 -->
OCCUPATIONAL FITNESS AGENT
A Unified Agent for Three Occupations and Ten Medical Conditions
Proposed architecture. One agent manages case state, activates relevant condition modules and applies the rules for the selected occupation.
Agent Skills
Questionnaire Tools

Users and Clinicians
Unified Agent Backend

Evidence Retrieval
Health Questionnaire

Harness Architecture
Filters sources for the selected job.
Uses hierarchy and hybrid retrieval.
Asks about missing facts
and conflicting information.

Agent Chat Frontend
Questions
and answers
Tracks facts and their sources.
Loads condition and job rules.
Controls tools and audit logs.

Stores question responses.
Updates case facts and state.

Select Occupation
Ten Condition Modules
Drivers, pilots and
crane operators
Hypertension and diabetes
Vision and hearing disorders
Blackouts and sleep apnoea
Epilepsy and coronary heart disease
Mental and musculoskeletal disorders
Clinical Review

Upload Records
Language Model Inference

Evidence Based Report
Runs an independent audit first.
M1 uses verified patient facts.
A adds exact calculations.
P and Q label the two proposals.

Answer Questions

Occupational Rule Assessment
Reports fitness and evidence.
Lists limits and missing facts.
Clinicians revise and confirm.
Checks job rules and combined risks.
Drafts a report with source citations.

Evidence and History
Private Case Records
One agent coordinates the condition modules.
Assessment Output
Case records are kept separate from RAG.
Uses model inference, arithmetic and citation checks.
Missing rules or key facts remain unresolved.
Versioned Knowledge Base for Retrieval Augmented Generation

Occupational Medical Standards
Clinical and Medication Evidence
Job Demands and Workplace Risks
Separate rule sets define requirements for each occupation.
Covers ten conditions, required tests and functional risks.
Describes tasks, exposures and safety critical activities.
Source text and page references are preserved. Metadata records occupation, condition, jurisdiction, version and effective date. Reference labels are isolated.

### Notes:
This diagram proposes the overall component architecture of a unified occupational fitness agent. It is a system design rather than an implementation schedule. The design follows the visual style of the supplied 13 July presentation.
One agent manages case state and calls reusable tools. The three illustrative occupations are commercial drivers, civil aviation pilots and crane operators. The ten assessment areas are hypertension, diabetes, vision disorders, hearing disorders, blackouts, sleep apnoea, epilepsy, coronary heart disease, mental health disorders and musculoskeletal disorders. Some areas describe symptoms or functional domains rather than diagnoses. Cases may activate several areas. Related events such as blackouts and epilepsy share facts to avoid double counting.
The frontend collects occupation, jurisdiction, licence class, job demands, clinical records, test results and medication history. It supports interactive questionnaires, evidence display and conversation history. Private cases and questionnaire responses remain separate from the public guideline corpus.
The harness maintains source bound facts, clinical timelines, missing information, conflicts, the relevant condition set, occupational configuration, evidence packets and module results. It controls tool calls, context budgets, bounded retries, response updates and audit logs.
The model runtime supports extraction, independent evidence audit and complex review. It can reuse the current M1 assessment from verified facts and the A assessment with exact calculation support. The anonymous P and Q comparison reviews both proposals against original sources and independent audit findings. Separate arithmetic and citation validators support the model. No fixed model size or training framework is required by the proposed architecture.
Retrieval augmented generation uses three knowledge collections. Occupational medical standards contain separate requirements, licence classes, restrictions and reassessment rules for each occupation. Clinical evidence covers condition guidelines, required tests, medication effects and functional risks. Job knowledge describes tasks, exposures and safety critical demands. Documents are indexed by occupation, condition, jurisdiction, version and effective date, retaining original clauses, tables, pages and text offsets. Applicable sources are filtered before hierarchical navigation, hybrid retrieval and reranking. Reference labels never enter retrieval or inference.
Condition modules share case facts and activate only when relevant. Occupational assessment then applies the correct occupational rule set, considers combined conditions and medicines, checks evidence and prepares the report. Rules for drivers cannot be copied automatically to another occupation. Missing applicable rules remain unresolved.
Questionnaire tools can be exposed through the Model Context Protocol. They query templates, select relevant questions, save answers and seek missing or conflicting facts. Responses update the unified case state rather than creating a separate agent.
The output records fit, unfit or insufficient information, with evidence for each condition, applicable clauses, limitations, missing information, follow up requirements and failure records. A supported restriction cannot be cancelled by a normal finding elsewhere. Clinicians review, revise and confirm the draft before formal use. The full set of ten areas and three occupational configurations is proposed and is not presented as an implemented or clinically validated capability.