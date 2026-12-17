const pptxgen = require('/Users/macbook/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/pptxgenjs');
const p=new pptxgen(); p.defineLayout({name:'FIGURE',width:20,height:11.25}); p.layout='FIGURE';
p.author='Occupational Fitness Research'; p.subject='Current fast cascade and proposed unified agent architecture'; p.title='职业适任评估 Agent：当前方法与扩展架构'; p.company='Research'; p.lang='zh-CN';
const C={navy:'173753',blue:'2E75B6',gray:'5C6773',line:'B8C8D8',pale:'EFF5FA',white:'FFFFFF',orange:'AA5E14',warm:'FFF6EC'}; const F='Arial Unicode MS';
p.theme={headFontFace:F,bodyFontFace:F,lang:'zh-CN'};
function txt(s,t,x,y,w,h,z=21,b=false,c=C.navy){s.addText(t,{x,y,w,h,fontFace:F,fontSize:z,bold:b,color:c,margin:0,breakLine:false,valign:'mid',paraSpaceAfterPt:0});}
function rect(s,x,y,w,h,fill=C.white,line=C.line,dash){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:fill},line:{color:line,width:1.1,...(dash?{dashType:'dash'}:{})},radius:0});}
function box(s,title,body,x,y,w,h,{fill=C.pale,color=C.blue,fs=22}={}){rect(s,x,y,w,h,fill,color);txt(s,title,x+.18,y+.16,w-.36,.42,fs,true,color);if(body)txt(s,body,x+.18,y+.70,w-.36,h-.80,19,false,C.navy);}
function line(s,x1,y1,x2,y2,{arrow=true,color=C.blue,dash=false,width=1.6}={}){s.addShape(p.ShapeType.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color,width,...(arrow?{endArrowType:'triangle'}:{}),...(dash?{dashType:'dash'}:{})}});}
function path(s,points,opt={}){points.slice(1).forEach((b,i)=>line(s,...points[i],...b,{...opt,arrow:i===points.length-2&&(opt.arrow!==false)}));}
function header(s,n,title,sub){s.background={color:C.white};txt(s,n,.6,.48,.8,.48,23,true,C.blue);txt(s,title,1.45,.42,17.9,.65,32,true);txt(s,sub,.6,1.15,18.8,.42,19,false,C.gray);}
let s=p.addSlide();header(s,'01','先核验证据，再按需升级到复杂病例复核','当前实现｜旧 100 例全流程重跑 · Audit-first cascade · 图示方法，不报告未完成实验的性能');
const xs=[.6,5.4,10.2,15.0],w=4.4;
box(s,'病例与职业上下文','病例全文＋目标病种\n商业驾驶员 · 5 个评估域',xs[0],1.95,w,1.85);
box(s,'每例重新检索','PageIndex 导航＋RRF\nLiteral facets → 严格 Top10',xs[1],1.95,w,1.85);
box(s,'事实提取与程序校验','4B：字段／数值／原句\n冲突或失败 → 27B 重提取',xs[2],1.95,w,1.85);
box(s,'27B 独立前提核验','只读原文、证据与已验事实\n此时尚未生成 M1 / A 提案',xs[3],1.95,w,1.85);
for(let i=0;i<3;i++)line(s,xs[i]+w,2.88,xs[i+1],2.88);
rect(s,.6,4.02,9.2,.58,C.white,C.line);txt(s,'指南库＋固定向量／树索引：只复用建库，不复用旧病例排名',.78,4.10,8.84,.38,17,false,C.gray);line(s,7.6,4.02,7.6,3.80,{color:C.gray});
s.addShape(p.ShapeType.diamond,{x:15.55,y:4.15,w:3.3,h:1.20,fill:{color:C.white},line:{color:C.blue,width:1.4}});txt(s,'程序条件\n成立？',16.48,4.39,1.80,.65,18,true);
line(s,17.2,3.8,17.2,4.15);
path(s,[[15.55,4.78],[2.8,4.78],[2.8,5.55]]);line(s,7.6,4.78,7.6,5.55);txt(s,'否：同一 27B 串行生成两份提案',10.05,4.30,5.20,.38,18,true,C.blue);
box(s,'M1：来源校验事实判断','病例＋Top10＋已校验事实\n基于来源绑定事实直接研判\n输出第一份适任判断与依据',.6,5.55,4.4,2.20,{fs:21});
box(s,'A：计算增强判断','同一原文与事实＋精确计算\n条款触发优先，结论后置\n输出第二份适任判断与依据',5.4,5.55,4.4,2.20,{fs:21});
rect(s,10.2,5.55,4.4,2.20,C.pale,C.blue);txt(s,'P/Q：双提案匿名复核',10.38,5.71,4.04,.42,21,true,C.blue);txt(s,'M1、A → P、Q（顺序交替）\n输入：原文＋独立核验记录\n27B 逐病种重判，可修正两案\n程序派生保留／否决与索引\n校验来源、索引及类别一致性',10.38,6.25,4.04,1.34,17);
line(s,9.8,6.50,10.2,6.50);path(s,[[2.8,7.75],[2.8,7.91],[10.0,7.91],[10.0,6.84],[10.2,6.84]]);line(s,14.6,6.50,15.0,6.50);
box(s,'生成可追溯最终结果','适任 ／ 不适任 ／ 信息不足\n逐病种依据＋来源＋运行路径',15.0,5.55,4.4,2.20,{fill:C.pale,color:C.navy});
line(s,17.2,5.35,17.2,5.55);txt(s,'是',17.40,5.29,.4,.27,15,true,C.blue);
txt(s,'M1 与 A 是两次独立判断调用；A 不读取 M1 结论。P/Q 仅为匿名标签，无固定身份；参考答案不进入复核。',.6,8.05,18.8,.35,18,false,C.gray);
rect(s,.6,8.55,18.8,.60,C.warm,'E3C5A7');txt(s,'异常处理：单阶段至多修复 1 次；核验／P/Q 失败保留 A 并标记；M1 或 A 无有效结果则记技术失败。',.8,8.66,18.4,.38,18,false,C.orange);
line(s,.6,9.35,19.4,9.35,{arrow:false,color:C.line,dash:true});
txt(s,'整批推理结束后',.6,9.57,3.4,.44,22,true);txt(s,'参考答案仅用于此处',.6,10.11,3.5,.36,18,false,C.gray);
box(s,'100 例终态记录','含失败；固定分母 100',4.7,9.57,4.0,1.12,{fs:20});box(s,'独立离线评分','参考答案 → 评分进程',9.2,9.57,4.0,1.12,{fs:20});box(s,'统计与逐例报告','一致率 · 耗时 · 路径与依据',13.7,9.57,5.7,1.12,{fs:20});line(s,8.7,10.13,9.2,10.13);line(s,13.2,10.13,13.7,10.13);
path(s,[[19.4,6.50],[19.62,6.50],[19.62,9.25],[6.7,9.25],[6.7,9.57]],{color:C.gray,dash:true});
txt(s,'依据：fast_cascade.py / run_aftd100_fast_cascade.py / clinical_review_support.py；病例与指南原文始终保留。程序校验不等于临床语义正确。',.6,10.91,18.8,.22,12,false,C.gray);
s.addNotes(`本图依据当前工作区实际实现，而非历史D2总图。版本 audit_first_small_grounded_intake_compact_resolution_v1。当前五个评估域为 hypertension、diabetes、vision、hearing、blackout；后者以及视听域不都是严格病种。检索是每例重新嵌入、PageIndex导航、RRF与Literal facets融合，保留严格Top10，不足不补。4B为qwen3.5:4b-q4_K_M；27B为qwen3.6:27b-q8_0；向量模型nomic-embed-text。事实验证包括类型、范围、原句位置、主体、时序和字段语义。真实冲突、未解决候选和抽取失败触发27B重提取与语义复核。独立核验不看M1/A；audit_category可产生yes/no/undetermined，只在程序条件成立时提前结束，不依据模型置信度。否则先M1再A，然后精简P/Q。M1含义：来源校验事实判断；输入完整病例、原始Top10与已校验事实，直接生成第一份判断。A含义：计算增强判断；在同一原文与事实基础上增加来源绑定的精确计算、评估日期上下文、条款触发优先与结论后置；A不读取M1预测。P/Q含义：M1、A两份提案在复核阶段的匿名标签，按病例原文SHA256奇偶交替顺序，P不固定等于M1、Q不固定等于A；它们不是两种额外模型。两份提案都由同一27B分别调用生成。P/Q复核读取完整原文、独立核验记录与两份匿名提案，可以重新形成不同于两份原判的结论，不是简单投票或二选一。当前精简实现让模型输出逐病种结论与来源绑定主张，再由程序派生对P/Q类别的保留/否决及比较索引。模型仍生成逐模块来源绑定主张和解释，程序派生比较索引及类别对应关系，原验证不放宽。核验或P/Q失败且A有效时保留A并标记；提案失败产生技术失败。网络或资源错误可停止运行并保留记录。单阶段最多两次尝试。结果全100有终态后由单独进程读取标签评分。新100例前缀缓存实验不是本图对象。本图没有改动或启动实验。来源：tools/run_aftd100_fast_cascade.py；src/occupational_fitness_rag/evaluation/fast_cascade.py；tools/run_aftd100_q36_repaired.py；evaluation/premise_correction.py。`);
s=p.addSlide();header(s,'02','统一 Agent 按“病种 × 职业”路由，复用证据并隔离职业规则','未来规划｜5 → 10 个病种／功能域 · 1 → 3 类职业 · 一个 Agent 入口，内部采用配置化工具与评估模块');
box(s,'病例输入＋职业画像','病史／用药／检查／岗位任务',.6,1.90,4.3,1.26,{fs:21});
rect(s,.6,3.47,4.3,5.13,C.white,C.line);txt(s,'分层 RAG 知识底座',.80,3.66,3.9,.42,23,true);
box(s,'R1  职业规则库','职业标准／等级／限制／复评',.82,4.35,3.86,1.05,{fs:20});
box(s,'R2  病种证据库','指南／检查项／药物风险',.82,5.63,3.86,1.05,{fs:20});
box(s,'R3  岗位需求库','任务／暴露／功能／风险场景',.82,6.91,3.86,1.05,{fs:20});
txt(s,'元数据：职业 · 病种 · 地区\n标准版本 · 生效日 · 页码／条款',.82,8.13,3.86,.40,15,false,C.gray);
rect(s,5.55,1.90,7.75,6.70,C.white,C.blue);txt(s,'统一职业适任 Agent',5.80,2.08,6.9,.45,25,true,C.blue);
box(s,'① 解析与路由','相关病种集合 D；目标职业 O（3 选 1）',5.95,2.88,6.95,1.05,{fs:21});
box(s,'② 按职业与病种检索','先筛地区／职业／版本，再召回与重排',5.95,4.22,6.95,1.05,{fs:21});
box(s,'③ 激活相关病种模块','共享事实 → 逐病种核验 → 共病／用药交互',5.95,5.56,6.95,1.05,{fs:21});
box(s,'④ 职业规则聚合与报告','独立核验 → 三态结论＋限制／复评＋引用',5.95,6.90,6.95,1.05,{fs:21});
for(const y of [3.93,5.27,6.61])line(s,9.42,y,9.42,y+.29);
path(s,[[4.9,2.53],[5.25,2.53],[5.25,3.40],[5.95,3.40]]); // input routing
line(s,4.9,4.74,5.95,4.74);
txt(s,'缺项／冲突 → 补充材料 → 回到对应核验步骤',5.95,8.18,6.95,.27,16,false,C.orange);
// Coverage matrix
const mx=14.05,mw=5.35;txt(s,'10 × 3 覆盖矩阵',mx,1.92,mw,.45,24,true);txt(s,'● 已有范围    ○ 规划覆盖（待建规则与验证）',mx,2.48,mw,.34,16,false,C.gray);
const labels=['高血压','糖尿病','视功能障碍','听功能障碍','意识丧失','睡眠呼吸暂停','癫痫','冠心病','精神健康障碍','肌肉骨骼障碍'];
const cw=[2.57,.92,.93,.93],heads=['病种／功能域','驾驶员','飞行员','起重机'];let xx=mx;
heads.forEach((h,i)=>{rect(s,xx,3.04,cw[i],.56,C.pale,C.line);txt(s,h,xx+.08,3.16,cw[i]-.16,.28,i?15:17,true);xx+=cw[i];});
labels.forEach((l,r)=>{let x=mx,y=3.60+r*.405;heads.forEach((_,c)=>{rect(s,x,y,cw[c],.405,r<5?C.white:'F4F7FA',C.line);txt(s,c===0?l:(r<5&&c===1?'●':'○'),x+.10,y+.065,cw[c]-.20,.27,c===0?17:18,r>=5&&c===0,c===0?C.navy:C.blue);x+=cw[c];});});
txt(s,'新增 5 域为建议候选，范围可调整。\n每格代表独立规则与验证任务，\n不代表同一阈值可跨职业套用。',mx,7.88,mw,.72,17,false,C.gray);
// lower progression strip
const by=9.18;const steps=[['阶段 1｜知识与规则扩展','5 → 10 域；先验证驾驶员'],['阶段 2｜职业配置接入','驾驶员＋民航飞行员＋起重机操作员'],['阶段 3｜分层验证与治理','单病 → 共病；按职业分层外部验证']];
steps.forEach((a,i)=>box(s,a[0],a[1],.6+i*6.43,by,5.94,1.18,{fs:21}));line(s,6.54,9.77,7.03,9.77);line(s,12.97,9.77,13.46,9.77);
txt(s,'RAG 入口参考：现有 Austroads 指南；规划接入 CASA 航空医学规则、起重机岗位风险资料及适用医学标准。职业规则缺失时输出信息不足。',.6,10.75,18.8,.30,13,false,C.gray);
s.addNotes(`本页是未来建议架构，未宣称已实现。单一Agent入口负责状态和工具编排，内部病种模块不是30个独立Agent。现有五域：高血压、糖尿病、视功能障碍、听功能障碍、意识丧失。新增候选五域：睡眠呼吸暂停、癫痫、冠心病、精神健康障碍、肌肉骨骼障碍。癫痫与意识丧失存在关联，应复用事件事实并避免重复计数，而非把症状当作病因。三个职业为商业驾驶员、民航飞行员、起重机操作员；后两者为例子。矩阵仅说明需要为每个职业和病种建立适用规则与验证数据，不保证每格都有现成阈值。
RAG入库：1 职业医学标准、许可等级、强制限制与复评条款；2 疾病诊疗指南、检查要求、症状/检验到功能风险的证据、药物副作用；3 岗位任务、工作环境和功能要求。所有文档保留权威级别、地区、职业、许可等级、病种、版本、生效与失效日期、页码和原文偏移。指南按条款与表格切块，目录树用于导航，向量与关键词用于召回。病例属于单次会话的私有事实上下文，不与公共指南混库；参考答案及评分说明不进入推理检索。不要默认把历史模型输出当临床证据。
流程：校验病例和职业 → 解析时序与来源绑定事实 → 多标签识别相关病种与岗位风险 → 先过滤适用职业、地区、等级、版本，再按相关病种检索 → 生成证据包 → 按需运行各病种模块 → 处理共病与药物交互 → 独立核验 → 按职业配置聚合 → 输出适任/不适任/信息不足、限制条件、补充材料和复评要求及来源。核验缺项时只重跑受影响模块。明确适用的限制条款触发限制路径；缺失关键证据保留信息不足，不以多数投票或平均风险决定。职业规则缺失不能从驾驶标准自动迁移。
资料来源（2026-12-17查阅）：CASA Part 67 https://www.casa.gov.au/rules/regulatory-framework/casr/part-67-casr-medical；CASA Clinical Practice Guidelines https://services.casa.gov.au/avmed/guidelines/guidelines.asp；Safe Work Australia Cranes https://www.safeworkaustralia.gov.au/safety-topic/hazards/cranes；General Guide for Cranes https://www.safeworkaustralia.gov.au/sites/default/files/2024-01/general-guide-for-cranes.pdf 。起重机风险资料仅用于岗位需求库，不等同于疾病适任医学标准；实施前需匹配地区适用标准并经专业审查。
验证建议：按职业、病种、单/共病、证据完整度分层；同一病例多职业版本不可跨训练测试拆分；保留时间或机构外部测试。报告全样本三态一致率、误放行、信息不足和技术失败、引用有效性、全流程耗时。先完成驾驶员十域验证，再接入另外两职业，最后验证跨职业差异与版本更新。`);
p.writeFile({fileName:__dirname+'/职业适任Agent_两张论文结构图.pptx'});
