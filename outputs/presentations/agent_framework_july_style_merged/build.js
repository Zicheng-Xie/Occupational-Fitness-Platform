const pptxgen = require('/Users/macbook/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/pptxgenjs');
const p=new pptxgen(); p.defineLayout({name:'FIGURE',width:20,height:11.25}); p.layout='FIGURE';
p.author='Occupational Fitness Research'; p.subject='Current fast cascade and proposed unified agent architecture'; p.title='职业适任评估 Agent：当前方法与扩展架构'; p.company='Research'; p.lang='zh-CN';
const C={navy:'0B2442',teal:'11A4A5',cyan:'DDF7F5',blue:'509AD7',gray:'536579',line:'D5E1EC',pale:'E8EFF7',white:'FFFFFF',orange:'F29158',warm:'FFF1D8'}; const F='Arial Unicode MS';
p.theme={headFontFace:F,bodyFontFace:F,lang:'zh-CN'};
function txt(s,t,x,y,w,h,z=21,b=false,c=C.navy){s.addText(t,{x,y,w,h,fontFace:F,fontSize:z,bold:b,color:c,margin:0,breakLine:false,valign:'mid',paraSpaceAfterPt:0});}
function rect(s,x,y,w,h,fill=C.white,line=C.line,dash){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:fill},line:{color:line,width:1.1,...(dash?{dashType:'dash'}:{})},radius:0});}
function box(s,title,body,x,y,w,h,{fill=C.pale,color=C.navy,fs=22,ink=C.navy}={}){rect(s,x,y,w,h,fill,fill);txt(s,title,x+.18,y+.16,w-.36,.42,fs,true,color);if(body)txt(s,body,x+.18,y+.70,w-.36,h-.80,19,false,ink);}
function line(s,x1,y1,x2,y2,{arrow=true,color=C.line,dash=false,width=3}={}){s.addShape(p.ShapeType.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color,width,...(arrow?{endArrowType:'triangle'}:{}),...(dash?{dashType:'dash'}:{})}});}
function path(s,points,opt={}){points.slice(1).forEach((b,i)=>line(s,...points[i],...b,{...opt,arrow:i===points.length-2&&(opt.arrow!==false)}));}
function header(s,n,title,sub){s.background={color:C.white};txt(s,'OCCUPATIONAL FITNESS AGENT',.6,.35,10,.28,13,true,C.teal);txt(s,title,.6,.85,18.8,.65,31,true,'111111');txt(s,sub,.6,1.55,18.8,.38,18,false,C.gray);}
let s=p.addSlide();header(s,'01','当前 100 例：检索、独立核验与按需双提案复核','当前方法  |  每例重新检索 → 来源校验事实 → 独立核验；证据不足以直接定类时，进入 M1 / A / P-Q 复核。');
const xs=[.6,5.4,10.2,15.0],w=4.4;
box(s,'病例与职业上下文','病例全文＋目标病种\n商业驾驶员 · 5 个评估域',xs[0],2.35,w,1.50,{fill:C.navy,color:C.white,ink:C.white});
box(s,'每例重新检索','PageIndex 导航＋RRF\nLiteral facets → 严格 Top10',xs[1],2.35,w,1.50,{fill:C.cyan,color:C.navy});
box(s,'事实提取与程序校验','4B：字段／数值／原句\n冲突或失败 → 27B 重提取',xs[2],2.35,w,1.50,{fill:C.blue,color:C.white,ink:C.white});
box(s,'27B 独立前提核验','只读原文、证据与已验事实\n此时尚未生成 M1 / A 提案',xs[3],2.35,w,1.50,{fill:C.teal,color:C.white,ink:C.white});
for(let i=0;i<3;i++)line(s,xs[i]+w,3.10,xs[i+1],3.10);
rect(s,.6,4.02,9.2,.58,C.warm,C.warm);txt(s,'指南库＋固定向量／树索引：只复用建库，不复用旧病例排名',.78,4.10,8.84,.38,17,false,C.gray);line(s,7.6,4.02,7.6,3.85,{color:C.gray});
s.addShape(p.ShapeType.diamond,{x:15.55,y:4.15,w:3.3,h:1.20,fill:{color:C.white},line:{color:C.navy,width:1.4}});txt(s,'程序条件\n成立？',16.48,4.39,1.80,.65,18,true);
line(s,17.2,3.85,17.2,4.15);
path(s,[[15.55,4.78],[2.8,4.78],[2.8,5.55]]);line(s,7.6,4.78,7.6,5.55);txt(s,'否：同一 27B 串行生成两份提案',10.05,4.30,5.20,.38,18,true,C.teal);
box(s,'M1：来源校验事实判断','病例＋Top10＋已校验事实\n基于来源绑定事实直接研判\n输出第一份适任判断与依据',.6,5.55,4.4,2.20,{fs:21,fill:C.orange,color:C.white,ink:C.white});
box(s,'A：计算增强判断','同一原文与事实＋精确计算\n条款触发优先，结论后置\n输出第二份适任判断与依据',5.4,5.55,4.4,2.20,{fs:21,fill:C.orange,color:C.white,ink:C.white});
rect(s,10.2,5.55,4.4,2.20,C.pale,C.navy);txt(s,'P/Q：双提案匿名复核',10.38,5.71,4.04,.42,21,true,C.navy);txt(s,'M1、A → P、Q（顺序交替）\n输入：原文＋独立核验记录\n27B 逐病种重判，可修正两案\n程序派生保留／否决与索引\n校验来源、索引及类别一致性',10.38,6.25,4.04,1.34,17);
line(s,9.8,6.50,10.2,6.50);path(s,[[2.8,7.75],[2.8,7.91],[10.0,7.91],[10.0,6.84],[10.2,6.84]]);line(s,14.6,6.50,15.0,6.50);
box(s,'生成可追溯最终结果','适任 ／ 不适任 ／ 信息不足\n逐病种依据＋来源＋运行路径',15.0,5.55,4.4,2.20,{fill:C.cyan,color:C.navy});
line(s,17.2,5.35,17.2,5.55);txt(s,'是',17.40,5.29,.4,.27,15,true,C.teal);
txt(s,'M1 与 A 是两次独立判断调用；A 不读取 M1 结论。P/Q 仅为匿名标签，无固定身份；参考答案不进入复核。',.6,8.05,18.8,.35,18,false,C.gray);
rect(s,.6,8.55,18.8,.60,C.warm,C.warm);txt(s,'异常处理：单阶段至多修复 1 次；核验／P/Q 失败保留 A 并标记；M1 或 A 无有效结果则记技术失败。',.8,8.66,18.4,.38,18,false,C.navy);
line(s,.6,9.35,19.4,9.35,{arrow:false,color:C.line,dash:true});
txt(s,'整批推理结束后',.6,9.57,3.4,.44,22,true);txt(s,'参考答案仅用于此处',.6,10.11,3.5,.36,18,false,C.gray);
box(s,'100 例终态记录','含失败；固定分母 100',4.7,9.57,4.0,1.12,{fs:20,fill:C.pale});box(s,'独立离线评分','参考答案 → 评分进程',9.2,9.57,4.0,1.12,{fs:20,fill:C.warm});box(s,'统计与逐例报告','一致率 · 耗时 · 路径与依据',13.7,9.57,5.7,1.12,{fs:20,fill:C.cyan});line(s,8.7,10.13,9.2,10.13);line(s,13.2,10.13,13.7,10.13);
path(s,[[19.4,6.50],[19.62,6.50],[19.62,9.25],[6.7,9.25],[6.7,9.57]],{color:C.gray,dash:true});
txt(s,'依据：fast_cascade.py / run_aftd100_fast_cascade.py / clinical_review_support.py；病例与指南原文始终保留。程序校验不等于临床语义正确。',.6,10.91,18.8,.22,12,false,C.gray);
s.addNotes(`视觉统一为13 July参考PDF第4-6页风格：白底、青色标识、深蓝输入、青色后端核验、蓝色事实处理、橙色模型判断、浅色模块和粗浅灰连接线。所有文字节点和箭头为原生可编辑元素。本图依据当前工作区实际实现，而非历史D2总图。版本 audit_first_small_grounded_intake_compact_resolution_v1。当前五个评估域为 hypertension、diabetes、vision、hearing、blackout；后者以及视听域不都是严格病种。检索是每例重新嵌入、PageIndex导航、RRF与Literal facets融合，保留严格Top10，不足不补。4B为qwen3.5:4b-q4_K_M；27B为qwen3.6:27b-q8_0；向量模型nomic-embed-text。事实验证包括类型、范围、原句位置、主体、时序和字段语义。真实冲突、未解决候选和抽取失败触发27B重提取与语义复核。独立核验不看M1/A；audit_category可产生yes/no/undetermined，只在程序条件成立时提前结束，不依据模型置信度。否则先M1再A，然后精简P/Q。M1含义：来源校验事实判断；输入完整病例、原始Top10与已校验事实，直接生成第一份判断。A含义：计算增强判断；在同一原文与事实基础上增加来源绑定的精确计算、评估日期上下文、条款触发优先与结论后置；A不读取M1预测。P/Q含义：M1、A两份提案在复核阶段的匿名标签，按病例原文SHA256奇偶交替顺序，P不固定等于M1、Q不固定等于A；它们不是两种额外模型。两份提案都由同一27B分别调用生成。P/Q复核读取完整原文、独立核验记录与两份匿名提案，可以重新形成不同于两份原判的结论，不是简单投票或二选一。当前精简实现让模型输出逐病种结论与来源绑定主张，再由程序派生对P/Q类别的保留/否决及比较索引。模型仍生成逐模块来源绑定主张和解释，程序派生比较索引及类别对应关系，原验证不放宽。核验或P/Q失败且A有效时保留A并标记；提案失败产生技术失败。网络或资源错误可停止运行并保留记录。单阶段最多两次尝试。结果全100有终态后由单独进程读取标签评分。新100例前缀缓存实验不是本图对象。本图没有改动或启动实验。来源：tools/run_aftd100_fast_cascade.py；src/occupational_fitness_rag/evaluation/fast_cascade.py；tools/run_aftd100_q36_repaired.py；evaluation/premise_correction.py。`);

{
const C={navy:'0B2442',teal:'11A4A5',cyan:'DDF7F5',blue:'509AD7',light:'E8EFF7',orange:'F29158',peach:'F9C7AC',cream:'FFF1D8',line:'D5E1EC',gray:'536579',white:'FFFFFF'};const F='Arial Unicode MS';p.theme={headFontFace:F,bodyFontFace:F,lang:'zh-CN'};
function text(s,t,x,y,w,h,z=20,c=C.navy,b=false,align='left'){s.addText(t,{x,y,w,h,fontFace:F,fontSize:z,color:c,bold:b,margin:0,valign:'mid',align,breakLine:false});}
function rect(s,x,y,w,h,fill,line=fill,width=1){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:fill},line:{color:line,width}});}
function ln(s,x1,y1,x2,y2,arrow=true,dash=false){s.addShape(p.ShapeType.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color:C.line,width:3,beginArrowType:arrow==='both'?'triangle':undefined,endArrowType:arrow?'triangle':undefined,...(dash?{dashType:'dash'}:{})}});}
function group(s,title,x,y,w,h){rect(s,x,y,w,h,C.white,C.navy,1.4);const tw=Math.min(w-.4,title.length*.13+1.25);rect(s,x+(w-tw)/2,y-.15,tw,.35,C.white);text(s,title,x+.15,y-.17,w-.3,.35,19,C.navy,true,'center');}
function card(s,title,body,x,y,w,h,fill=C.light,fs=20,bodyfs=17){rect(s,x,y,w,h,fill);text(s,title,x+.16,y+.12,w-.32,.38,fs,C.navy,true);if(body)text(s,body,x+.16,y+.60,w-.32,h-.68,bodyfs);}
const s=p.addSlide();s.background={color:C.white};
text(s,'OCCUPATIONAL FITNESS AGENT',.6,.35,10,.28,13,C.teal,true);
text(s,'三职业 × 十病种：统一职业适任 Agent 总体架构',.6,.85,18.8,.65,31,'111111',true);
text(s,'假设系统设计  |  一个 Agent 管理病例状态与工具调用；按相关病种激活模块，按目标职业匹配规则。',.6,1.55,18.8,.38,18,C.gray);
// User and application interface
rect(s,.6,2.35,3.2,.70,C.navy);text(s,'用户 / 临床评估人员',.75,2.49,2.9,.40,21,C.white,true,'center');
rect(s,.6,3.45,3.2,4.35,C.cyan);text(s,'Agent Chat Frontend',.76,3.60,2.88,.40,20,C.navy,true,'center');
rect(s,.78,4.20,2.84,1.10,C.blue);text(s,'职业选择与岗位信息',.93,4.30,2.54,.32,18,C.white,true);text(s,'驾驶员 / 民航飞行员\n起重机操作员',.93,4.72,2.54,.48,17,C.white);
for(const [t,y] of [['病例与检查上传',5.50],['交互问卷与补充资料',6.25],['证据展示 / 会话历史',7.00]]){rect(s,.78,y,2.84,.58,'42AFD8');text(s,t,.92,y+.1,2.56,.36,18,C.white,true);}
ln(s,2.2,3.05,2.2,3.45);ln(s,3.8,5.65,4.8,5.65,'both');
text(s,'私有病例与会话存储',.6,8.04,3.2,.30,16,C.gray);text(s,'病例数据独立保存，不并入公共 RAG',.6,8.40,3.8,.26,13,C.gray);
// unified backend
rect(s,4.8,2.35,4.3,5.45,C.teal);text(s,'Unified Agent Backend',5.00,2.54,3.9,.43,23,C.white,true,'center');
rect(s,5.02,3.22,3.86,2.00,C.blue);text(s,'Harness / 编排与状态管理',5.18,3.36,3.54,.40,19,C.white,true);text(s,'病例事实与时序 / 来源绑定\n病种多标签路由 / 职业配置加载\n工具选择 / 有界重试 / 审计追踪',5.18,3.98,3.54,1.01,17,C.white);
rect(s,5.02,5.47,3.86,2.08,C.orange);text(s,'LLM Runtime / 评估引擎',5.18,5.60,3.54,.39,20,C.white,true);text(s,'独立核验 → 按需复杂复核\nM1：事实判断 / A：计算增强\nP/Q：匿名复核＋程序校验',5.18,6.23,3.54,1.02,17,C.white);
text(s,'统一管理状态；病种模块作为内部工具',4.8,8.04,4.3,.30,15,C.gray);text(s,'模型推理 / 算术工具 / 引用验证器',4.8,8.40,4.3,.26,14,C.gray);
// Skills: knowledge access, disease modules, occupational synthesis
const sx=10.1,sw=4.5;group(s,'Agent Skills',sx,2.35,sw,5.45);
card(s,'RAG / 适用证据检索','职业·地区·等级·版本过滤\n目录导航＋混合召回＋重排',10.30,2.82,4.10,1.22,C.light,20,16);
rect(s,10.30,4.25,4.10,1.93,C.light);text(s,'10 个病种 / 功能域模块',10.46,4.37,3.78,.36,20,C.navy,true);text(s,'高血压 / 糖尿病\n视功能 / 听功能\n意识丧失 / 睡眠呼吸暂停\n癫痫 / 冠心病\n精神健康 / 肌肉骨骼',10.46,4.88,3.78,1.15,16.5);
card(s,'职业规则匹配与结果聚合','三套职业配置＋共病 / 用药交互\n独立核验＋证据引用＋报告填充',10.30,6.39,4.10,1.19,C.light,19,16);
ln(s,9.1,5.65,10.1,5.65,'both');
// MCP and output
const rx=15.6,rw=3.8;group(s,'Agent MCP / 问卷工具',rx,2.35,rw,2.80);
card(s,'动态健康问卷','依据职业与相关病种选题\n缺项 / 冲突 → 定向追问',15.82,2.82,3.36,1.08,C.cream,20,16);
rect(s,15.82,4.10,3.36,.75,C.cream);text(s,'问卷模板库＋回答数据库\n答案回写病例事实与状态',15.98,4.22,3.04,.48,16);
ln(s,14.6,3.45,15.6,3.45,'both');text(s,'追问 / 回填',14.70,3.77,.8,.40,10,C.gray);
group(s,'Report / 人工审核',rx,5.60,rw,2.20);card(s,'可追溯评估报告','适任 / 不适任 / 信息不足\n逐病种依据＋限制 / 复评\n临床人员审核、修订与确认',15.82,6.08,3.36,1.47,C.light,20,16);
ln(s,14.6,7.00,15.6,7.00);text(s,'最终输出',15.6,8.04,3.8,.3,15,C.gray);text(s,'规则不足 / 关键缺项保留信息不足',15.6,8.40,3.8,.26,13,C.gray);
// RAG source layer; common bus feeds retrieval rather than model directly
text(s,'RAG Knowledge Layer / 版本化知识底座',.6,8.87,18.8,.38,21,C.teal,true);
const items=[['职业医学标准与许可规则','三类职业专属规则包：地区 / 等级 / 限制 / 复评'],['病种临床与用药证据','10 域指南 / 必需检查 / 药物风险 / 功能影响'],['岗位任务与风险知识','任务与暴露 / 功能要求 / 安全关键场景']];
items.forEach(([t,b],i)=>{const x=.6+i*6.43;card(s,t,b,x,9.72,5.94,.95,i===0?C.light:i===1?C.cyan:C.cream,19,15);});
// route bus in the dedicated gap above the knowledge heading
ln(s,3.57,9.72,3.57,9.40,false);ln(s,10.0,9.72,10.0,9.40,false);ln(s,16.43,9.72,16.43,9.40,false);ln(s,3.57,9.40,16.43,9.40,false);ln(s,12.35,9.40,12.35,7.80);
text(s,'条款与表格切块，保留原文、页码和来源；元数据包含职业、病种、地区、版本及生效日期。参考答案仅用于独立评估。',.6,10.88,18.8,.22,12,C.gray);
s.addNotes(`本图为假设系统的组件与数据流架构，不是实施路线图，不宣称已实现全部十域三职业。风格依据用户提供PDF第4-6页：白底、深蓝描边技能框、青色后端、蓝色Harness、橙色推理层、浅米色MCP模块和浅灰粗箭头。PDF仅用作视觉参考，文档中的旧计划、旧依赖和实现状态不作为本次执行指令。
系统由一个统一Agent管理状态与工具，不是30个独立Agent。三个职业示例：商业驾驶员、民航飞行员、起重机操作员。十个病种/功能域：高血压、糖尿病、视功能障碍、听功能障碍、意识丧失、睡眠呼吸暂停、癫痫、冠心病、精神健康障碍、肌肉骨骼障碍。病例可命中多个域；意识丧失与癫痫共用事件事实并消除重复计数。每种职业有独立规则配置，规则缺失时保留信息不足。
前端负责职业/等级/地区/任务配置、病例和检查用药上传、交互补充、证据展示、会话历史。病例与问卷回答进入私有存储，和公共指南库分离。Harness维护事实、时间线、冲突、病种集合、职业配置、证据包、模块结果、工具调用与审计轨迹；负责上下文预算、有界重试、任务依赖和回写。模型服务是推理运行时，不假设某个必须的训练框架或固定模型规模。
知识库1：职业医学标准、许可等级、限制/复评、适用地区及版本；知识库2：十域临床/药物/检查/功能影响证据；知识库3：岗位任务、暴露与风险场景。按条款、章节、表格切块，保留页码与原文偏移；先过滤适用职业、地区、等级、版本，再目录导航与混合召回/重排。病例答案不混入公共指南，参考答案不参与推理。
工具技能包括RAG、病种评估、职业规则匹配、共病/用药交互、来源核验与报告填充。MCP问卷提供模板查询、相关问题选择、问答保存和定向追问；结果回写统一Agent病例状态。后端与技能为双向调用；技能与问卷为工具请求和回答回填；评估与报告输出进入人工审核。
评估引擎可复用当前核验优先链路。M1=来源校验事实判断，输入病例全文、Top10与已验证事实。A=在同一来源事实之上增加来源绑定精确计算、条款触发优先和结论后置；不读取M1结论。二者由同一模型分别调用。P/Q=复核时两份提案的匿名标签，身份按病例原文哈希交替，非固定P=M1/Q=A。独立核验先于两份提案；证据充分且程序条件成立时直接给三态结果，否则按需生成M1和A，再以原文与独立核验记录复核两案。程序派生比较索引、校验来源与结构，不能当作临床语义保证。未来职业聚合逻辑必须使用该职业的适用规则，而非照搬驾驶员阈值。
人审报告：三态结果、逐域证据与引用、适用规则、限制条件、缺项及复评要求、技术失败与回退记录。明确适用的限制不能被另一正常域抵消；关键资料缺失不自动作不适任或适任。专家确认后才用于正式工作流。
视觉参考路径：用户附件 13 July - 7 Aug, Stage 1, Framework_v2.pdf。实现依据：本工作区当前fast_cascade.py、run_aftd100_fast_cascade.py、clinical_review_support.py、comparative_correction.py；未来架构内容为设计建议。`);

}
p.title="职业适任Agent：当前方法与统一架构（13 July统一风格）";
p.writeFile({fileName:__dirname+"/职业适任Agent_两页合并_13July统一风格.pptx"});
