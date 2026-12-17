const pptxgen = require('/Users/macbook/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/pptxgenjs');
const p=new pptxgen(); p.defineLayout({name:'FIGURE',width:20,height:11.25}); p.layout='FIGURE';
p.author='Occupational Fitness Research'; p.subject='Current fast cascade and proposed unified agent architecture'; p.title='Occupational Fitness Agent: Current Method and Proposed Architecture'; p.company='Research'; p.lang='en-AU';
const C={navy:'0B2442',teal:'11A4A5',cyan:'DDF7F5',blue:'509AD7',gray:'536579',line:'D5E1EC',pale:'E8EFF7',white:'FFFFFF',orange:'F29158',warm:'FFF1D8'}; const F='Arial';
p.theme={headFontFace:F,bodyFontFace:F,lang:'en-AU'};
function txt(s,t,x,y,w,h,z=21,b=false,c=C.navy){s.addText(t,{x,y,w,h,fontFace:F,fontSize:z,bold:b,color:c,margin:0,breakLine:false,valign:'mid',paraSpaceAfterPt:0});}
function rect(s,x,y,w,h,fill=C.white,line=C.line,dash){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:fill},line:{color:line,width:1.1,...(dash?{dashType:'dash'}:{})},radius:0});}
function box(s,title,body,x,y,w,h,{fill=C.pale,color=C.navy,fs=20,ink=C.navy,bs=17.5}={}){rect(s,x,y,w,h,fill,fill);txt(s,title,x+.18,y+.16,w-.36,.42,fs,true,color);if(body)txt(s,body,x+.18,y+.70,w-.36,h-.80,bs,false,ink);}
function line(s,x1,y1,x2,y2,{arrow=true,color=C.line,dash=false,width=3}={}){s.addShape(p.ShapeType.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color,width,...(arrow?{endArrowType:'triangle'}:{}),...(dash?{dashType:'dash'}:{})}});}
function path(s,points,opt={}){points.slice(1).forEach((b,i)=>line(s,...points[i],...b,{...opt,arrow:i===points.length-2&&(opt.arrow!==false)}));}
function header(s,n,title,sub){s.background={color:C.white};txt(s,'OCCUPATIONAL FITNESS AGENT',.6,.35,10,.28,13,true,C.teal);txt(s,title,.6,.85,18.8,.65,31,true,'111111');txt(s,sub,.6,1.55,18.8,.38,18,false,C.gray);}
let s=p.addSlide();header(s,'01','Current Assessment Method for the 100 Cases','Each case receives fresh evidence retrieval and an independent audit. Complex cases receive a further review of two proposals.');
const xs=[.6,5.4,10.2,15.0],w=4.4;
box(s,'Clinical Case','Full notes for commercial drivers.\nCovers five assessment areas.',xs[0],2.35,w,1.50,{fill:C.navy,color:C.white,ink:C.white});
box(s,'Fresh Evidence Retrieval','Uses PageIndex and rank fusion.\nLiteral facets refine retrieval.\nKeeps up to ten original sources.',xs[1],2.35,w,1.50,{fill:C.cyan,color:C.navy,bs:16});
box(s,'Fact Extraction and Validation','A 4B model extracts facts. Conflicts\nor failures trigger a 27B review.',xs[2],2.35,w,1.50,{fill:C.blue,color:C.white,ink:C.white});
box(s,'Independent Evidence Audit','A 27B model checks original sources\nbefore proposals are generated.',xs[3],2.35,w,1.50,{fill:C.teal,color:C.white,ink:C.white});
for(let i=0;i<3;i++)line(s,xs[i]+w,3.10,xs[i+1],3.10);
rect(s,.6,4.02,9.2,.58,C.warm,C.warm);txt(s,'Reuses the corpus and indexes. Each case receives fresh retrieval.',.78,4.10,8.84,.38,17,false,C.gray);line(s,7.6,4.02,7.6,3.85,{color:C.gray});
s.addShape(p.ShapeType.diamond,{x:15.55,y:4.15,w:3.3,h:1.20,fill:{color:C.white},line:{color:C.navy,width:1.4}});txt(s,'Audit criteria\nsatisfied?',16.48,4.39,1.80,.65,17,true);
line(s,17.2,3.85,17.2,4.15);
path(s,[[15.55,4.78],[2.8,4.78],[2.8,5.55]]);line(s,7.6,4.78,7.6,5.55);txt(s,'No. Run two sequential assessments.',10.05,4.30,5.20,.38,18,true,C.teal);
box(s,'M1: Verified Fact Assessment','Uses the complete case, retrieved\nsources and verified patient facts\nto produce the first assessment.',.6,5.55,4.4,2.20,{fs:20,fill:C.orange,color:C.white,ink:C.white});
box(s,'A: Calculation Support','Adds exact calculations to the same\nsources. Checks applicable clauses\nbefore stating a second assessment.',5.4,5.55,4.4,2.20,{fs:20,fill:C.orange,color:C.white,ink:C.white});
rect(s,10.2,5.55,4.4,2.20,C.pale,C.navy);txt(s,'Review of Proposals P and Q',10.38,5.71,4.04,.42,20,true,C.navy);txt(s,'M1 and A receive labels P and Q.\nThe model reviews source text and\nindependent audit findings.\nThe program derives comparisons\nand checks source consistency.',10.38,6.25,4.04,1.34,17);
line(s,9.8,6.50,10.2,6.50);path(s,[[2.8,7.75],[2.8,7.91],[10.0,7.91],[10.0,6.84],[10.2,6.84]]);line(s,14.6,6.50,15.0,6.50);
box(s,'Traceable Assessment Result','Reports fit, unfit or insufficient\ninformation, with evidence for each\ncondition and a record of the route.',15.0,5.55,4.4,2.20,{fill:C.cyan,color:C.navy});
line(s,17.2,5.35,17.2,5.55);txt(s,'Yes',17.40,5.29,.4,.27,15,true,C.teal);
txt(s,'M1 and A are separate assessments. A does not read the M1 result. Anonymous labels P and Q alternate across cases. Reference labels stay isolated.',.6,8.05,18.8,.35,17,false,C.gray);
rect(s,.6,8.55,18.8,.60,C.warm,C.warm);txt(s,'Each stage permits one repair attempt. Failed audits or reviews retain A and flag the failure. An invalid M1 or A is recorded as a technical failure.',.8,8.66,18.4,.38,16.5,false,C.navy);
line(s,.6,9.35,19.4,9.35,{arrow:false,color:C.line,dash:true});
txt(s,'After Batch Completion',.6,9.57,3.4,.44,20,true);txt(s,'Reference labels enter only here.',.6,10.11,3.5,.36,17,false,C.gray);
box(s,'100 Case Outcomes','Includes failed cases.',4.7,9.57,4.0,1.12,{fs:20,fill:C.pale});box(s,'Independent Scoring','Opens the reference labels.',9.2,9.57,4.0,1.12,{fs:20,fill:C.warm});box(s,'Results and Case Reports','Reports agreement, elapsed time and evidence.',13.7,9.57,5.7,1.12,{fs:20,fill:C.cyan});line(s,8.7,10.13,9.2,10.13);line(s,13.2,10.13,13.7,10.13);
path(s,[[19.4,6.50],[19.62,6.50],[19.62,9.25],[6.7,9.25],[6.7,9.57]],{color:C.gray,dash:true});
txt(s,'The full case notes and guideline text remain available throughout. Program checks do not establish clinical correctness.',.6,10.91,18.8,.22,12,false,C.gray);
s.addNotes(`This diagram documents the current assessment pipeline for the existing 100 case development cohort. The visual design follows the supplied 13 July presentation. All shapes, labels and connectors remain editable.
Each case receives fresh PageIndex navigation and retrieval with reciprocal rank fusion and literal facets. The original ranking contains at most ten sources and is not padded. The fixed guideline corpus and indexes are reused, while old case rankings and model predictions are not reused.
A Qwen3.5 model with 4B parameters extracts patient facts. Program validators check type, range, literal source locations, subject, time and field meaning. Conflicts, unresolved candidates or extraction failure trigger extraction and semantic review by the Qwen3.6 model with 27B parameters. The complete source text remains available.
The independent audit runs before either proposal exists. It reads the original case, guideline sources and verified facts. The program can accept a fit, unfit or insufficient information result only when its audit criteria hold. Other cases enter the complex review branch.
M1 means an assessment based on verified patient facts. It reads the complete case, original retrieved sources and verified facts to generate a first proposal. A means an assessment supported by exact calculations. It uses the same source material and facts, adds arithmetic and assessment date context, checks applicable clauses first, and states the conclusion last. A does not read the M1 result. Both proposals are generated in separate calls to the same 27B model, executed sequentially.
P and Q are anonymous labels for M1 and A. Their order is counterbalanced using a hash of the original case text, so neither label has a fixed identity. The comparative review reads both labelled proposals, the complete sources and the independent audit findings. It may reach a result different from either proposal. The compact implementation asks the model to settle each condition using source bound claims. The program then derives the comparison dispositions and claim indices and validates source binding and category consistency. This is not a majority vote or a forced choice between the proposals.
One repair attempt is allowed per stage. If an audit or comparative review fails but A is valid, A is retained and the failure remains visible. An invalid required M1 or A produces a technical failure. Network and resource errors can stop execution while preserving records.
Only after all 100 cases have terminal records does a separate scoring process read reference labels. All 100 cases remain in the denominator, including technical failures. Elapsed time includes retrieval, model switching and retries. Source and structural checks do not certify clinical correctness. The diagram makes no claim about final batch performance.
Implementation sources include fast_cascade.py, run_aftd100_fast_cascade.py, clinical_review_support.py, comparative_correction.py and premise_correction.py.`);

{
const C={navy:'0B2442',teal:'11A4A5',cyan:'DDF7F5',blue:'509AD7',light:'E8EFF7',orange:'F29158',peach:'F9C7AC',cream:'FFF1D8',line:'D5E1EC',gray:'536579',white:'FFFFFF'};const F='Arial';p.theme={headFontFace:F,bodyFontFace:F,lang:'en-AU'};
function text(s,t,x,y,w,h,z=20,c=C.navy,b=false,align='left'){s.addText(t,{x,y,w,h,fontFace:F,fontSize:z,color:c,bold:b,margin:0,valign:'mid',align,breakLine:false});}
function rect(s,x,y,w,h,fill,line=fill,width=1){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:fill},line:{color:line,width}});}
function ln(s,x1,y1,x2,y2,arrow=true,dash=false){s.addShape(p.ShapeType.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color:C.line,width:3,beginArrowType:arrow==='both'?'triangle':undefined,endArrowType:arrow?'triangle':undefined,...(dash?{dashType:'dash'}:{})}});}
function group(s,title,x,y,w,h){rect(s,x,y,w,h,C.white,C.navy,1.4);const tw=Math.min(w-.4,title.length*.13+1.25);rect(s,x+(w-tw)/2,y-.15,tw,.35,C.white);text(s,title,x+.15,y-.17,w-.3,.35,19,C.navy,true,'center');}
function card(s,title,body,x,y,w,h,fill=C.light,fs=20,bodyfs=17){rect(s,x,y,w,h,fill);text(s,title,x+.16,y+.12,w-.32,.38,fs,C.navy,true);if(body)text(s,body,x+.16,y+.60,w-.32,h-.68,bodyfs);}
const s=p.addSlide();s.background={color:C.white};
text(s,'OCCUPATIONAL FITNESS AGENT',.6,.35,10,.28,13,C.teal,true);
text(s,'A Unified Agent for Three Occupations and Ten Medical Conditions',.6,.85,18.8,.65,31,'111111',true);
text(s,'Proposed architecture. One agent manages case state, activates relevant condition modules and applies the rules for the selected occupation.',.6,1.55,18.8,.38,18,C.gray);
// User and application interface
rect(s,.6,2.35,3.2,.70,C.navy);text(s,'Users and Clinicians',.75,2.49,2.9,.40,21,C.white,true,'center');
rect(s,.6,3.45,3.2,4.35,C.cyan);text(s,'Agent Chat Frontend',.76,3.60,2.88,.40,20,C.navy,true,'center');
rect(s,.78,4.20,2.84,1.10,C.blue);text(s,'Select Occupation',.93,4.30,2.54,.32,18,C.white,true);text(s,'Drivers, pilots and\ncrane operators',.93,4.72,2.54,.48,17,C.white);
for(const [t,y] of [['Upload Records',5.50],['Answer Questions',6.25],['Evidence and History',7.00]]){rect(s,.78,y,2.84,.58,'42AFD8');text(s,t,.92,y+.1,2.56,.36,18,C.white,true);}
ln(s,2.2,3.05,2.2,3.45);ln(s,3.8,5.65,4.8,5.65,'both');
text(s,'Private Case Records',.6,8.04,3.2,.30,16,C.gray);text(s,'Case records are kept separate from RAG.',.6,8.40,3.8,.26,12.5,C.gray);
// unified backend
rect(s,4.8,2.35,4.3,5.45,C.teal);text(s,'Unified Agent Backend',5.00,2.54,3.9,.43,23,C.white,true,'center');
rect(s,5.02,3.22,3.86,2.00,C.blue);text(s,'Harness Architecture',5.18,3.36,3.54,.40,19,C.white,true);text(s,'Tracks facts and their sources.\nLoads condition and job rules.\nControls tools and audit logs.',5.18,3.98,3.54,1.01,16.5,C.white);
rect(s,5.02,5.47,3.86,2.08,C.orange);text(s,'Language Model Inference',5.18,5.60,3.54,.39,20,C.white,true);text(s,'Runs an independent audit first.\nM1 uses verified patient facts.\nA adds exact calculations.\nP and Q label the two proposals.',5.18,6.23,3.54,1.02,16.5,C.white);
text(s,'One agent coordinates the condition modules.',4.8,8.04,4.3,.30,14.5,C.gray);text(s,'Uses model inference, arithmetic and citation checks.',4.8,8.40,4.3,.26,13,C.gray);
// Skills: knowledge access, disease modules, occupational synthesis
const sx=10.1,sw=4.5;group(s,'Agent Skills',sx,2.35,sw,5.45);
card(s,'Evidence Retrieval','Filters sources for the selected job.\nUses hierarchy and hybrid retrieval.',10.30,2.82,4.10,1.22,C.light,20,16);
rect(s,10.30,4.25,4.10,1.93,C.light);text(s,'Ten Condition Modules',10.46,4.37,3.78,.36,20,C.navy,true);text(s,'Hypertension and diabetes\nVision and hearing disorders\nBlackouts and sleep apnoea\nEpilepsy and coronary heart disease\nMental and musculoskeletal disorders',10.46,4.88,3.78,1.15,15.5);
card(s,'Occupational Rule Assessment','Checks job rules and combined risks.\nDrafts a report with source citations.',10.30,6.39,4.10,1.19,C.light,18,15.5);
ln(s,9.1,5.65,10.1,5.65,'both');
// MCP and output
const rx=15.6,rw=3.8;group(s,'Questionnaire Tools',rx,2.35,rw,2.80);
card(s,'Health Questionnaire','Asks about missing facts\nand conflicting information.',15.82,2.82,3.36,1.08,C.cream,18,15.5);
rect(s,15.82,4.10,3.36,.75,C.cream);text(s,'Stores question responses.\nUpdates case facts and state.',15.98,4.22,3.04,.48,16);
ln(s,14.6,3.45,15.6,3.45,'both');text(s,'Questions\nand answers',14.70,3.77,.8,.40,10,C.gray);
group(s,'Clinical Review',rx,5.60,rw,2.20);card(s,'Evidence Based Report','Reports fitness and evidence.\nLists limits and missing facts.\nClinicians revise and confirm.',15.82,6.08,3.36,1.47,C.light,19,15);
ln(s,14.6,7.00,15.6,7.00);text(s,'Assessment Output',15.6,8.04,3.8,.3,15,C.gray);text(s,'Missing rules or key facts remain unresolved.',15.6,8.40,3.8,.26,12.5,C.gray);
// RAG source layer; common bus feeds retrieval rather than model directly
text(s,'Versioned Knowledge Base for Retrieval Augmented Generation',.6,8.87,18.8,.38,21,C.teal,true);
const items=[['Occupational Medical Standards','Separate rule sets define requirements for each occupation.'],['Clinical and Medication Evidence','Covers ten conditions, required tests and functional risks.'],['Job Demands and Workplace Risks','Describes tasks, exposures and safety critical activities.']];
items.forEach(([t,b],i)=>{const x=.6+i*6.43;card(s,t,b,x,9.72,5.94,.95,i===0?C.light:i===1?C.cyan:C.cream,18,14);});
// route bus in the dedicated gap above the knowledge heading
ln(s,3.57,9.72,3.57,9.40,false);ln(s,10.0,9.72,10.0,9.40,false);ln(s,16.43,9.72,16.43,9.40,false);ln(s,3.57,9.40,16.43,9.40,false);ln(s,12.35,9.40,12.35,7.80);
text(s,'Source text and page references are preserved. Metadata records occupation, condition, jurisdiction, version and effective date. Reference labels are isolated.',.6,10.88,18.8,.22,12,C.gray);
s.addNotes(`This diagram proposes the overall component architecture of a unified occupational fitness agent. It is a system design rather than an implementation schedule. The design follows the visual style of the supplied 13 July presentation.
One agent manages case state and calls reusable tools. The three illustrative occupations are commercial drivers, civil aviation pilots and crane operators. The ten assessment areas are hypertension, diabetes, vision disorders, hearing disorders, blackouts, sleep apnoea, epilepsy, coronary heart disease, mental health disorders and musculoskeletal disorders. Some areas describe symptoms or functional domains rather than diagnoses. Cases may activate several areas. Related events such as blackouts and epilepsy share facts to avoid double counting.
The frontend collects occupation, jurisdiction, licence class, job demands, clinical records, test results and medication history. It supports interactive questionnaires, evidence display and conversation history. Private cases and questionnaire responses remain separate from the public guideline corpus.
The harness maintains source bound facts, clinical timelines, missing information, conflicts, the relevant condition set, occupational configuration, evidence packets and module results. It controls tool calls, context budgets, bounded retries, response updates and audit logs.
The model runtime supports extraction, independent evidence audit and complex review. It can reuse the current M1 assessment from verified facts and the A assessment with exact calculation support. The anonymous P and Q comparison reviews both proposals against original sources and independent audit findings. Separate arithmetic and citation validators support the model. No fixed model size or training framework is required by the proposed architecture.
Retrieval augmented generation uses three knowledge collections. Occupational medical standards contain separate requirements, licence classes, restrictions and reassessment rules for each occupation. Clinical evidence covers condition guidelines, required tests, medication effects and functional risks. Job knowledge describes tasks, exposures and safety critical demands. Documents are indexed by occupation, condition, jurisdiction, version and effective date, retaining original clauses, tables, pages and text offsets. Applicable sources are filtered before hierarchical navigation, hybrid retrieval and reranking. Reference labels never enter retrieval or inference.
Condition modules share case facts and activate only when relevant. Occupational assessment then applies the correct occupational rule set, considers combined conditions and medicines, checks evidence and prepares the report. Rules for drivers cannot be copied automatically to another occupation. Missing applicable rules remain unresolved.
Questionnaire tools can be exposed through the Model Context Protocol. They query templates, select relevant questions, save answers and seek missing or conflicting facts. Responses update the unified case state rather than creating a separate agent.
The output records fit, unfit or insufficient information, with evidence for each condition, applicable clauses, limitations, missing information, follow up requirements and failure records. A supported restriction cannot be cancelled by a normal finding elsewhere. Clinicians review, revise and confirm the draft before formal use. The full set of ten areas and three occupational configurations is proposed and is not presented as an implemented or clinically validated capability.`);

}
p.title="Occupational Fitness Agent: Current Method and Proposed Architecture";
p.writeFile({fileName:__dirname+"/Occupational_Fitness_Agent_English.pptx"});
