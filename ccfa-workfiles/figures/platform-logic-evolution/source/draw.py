from pathlib import Path
from html import escape
import json
ROOT=Path(__file__).resolve().parents[1]
W,H=1800,2050
out=[]
def add(s):out.append(s)
def rect(x,y,w,h,fill='#fff',stroke='#D7DFE8',rx=14,dash=''):
 add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.6" stroke-dasharray="{dash}"/>')
def txt(x,y,s,size=24,color='#233447',weight=400):
 add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(s)}</text>')
def lines(x,y,items,size=22,color='#617285',gap=32):
 for i,s in enumerate(items):txt(x,y+i*gap,s,size,color)
def node(x,y,w,h,title,body=(),kind='base'):
 colors={'base':('#FFFFFF','#CBD5E1'),'new':('#EEF8F5','#66A99A'),'exp':('#F5F2FB','#A58AC3'),'warn':('#FFFAEE','#D8BA78')};f,c=colors[kind];rect(x,y,w,h,f,c)
 txt(x+20,y+38,title,25,weight=600);lines(x+20,y+73,body,21,gap=29)
def edge(d,color='#6B7E91',dash=False):
 add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.5" stroke-dasharray="{8 if dash else 0}" marker-end="url(#arrow)"/>')
def panel(y,h,title,sub):
 rect(40,y,1720,h,'#FAFCFE','#DCE4EB',20);txt(70,y+45,title,29,weight=600);txt(70,y+78,sub,20)
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">')
add('<title id="title">Occupational Fitness Platform：合并后的工程逻辑与演进</title><desc id="desc">按本地代码核验的生产规则与证据分流、独立的100例冻结对照实验，以及本次GitHub代码合并的演进关系。</desc>')
add('<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 Z" fill="context-stroke"/></marker></defs>')
add('<style>text{font-family:"Times New Roman","PingFang SC","Microsoft YaHei",serif}</style>')
rect(0,0,W,H,'#fff','#fff',0)
txt(60,62,'Occupational Fitness Platform',38,weight=600);txt(60,108,'合并后的工程逻辑与演进',31);txt(1295,65,'本地代码快照 · 2026-12-07',22)
txt(1295,105,'青绿：新合入   紫色：独立实验',19)
panel(140,850,'A  当前生产工作流','临床路线与证据模式是两个维度；模型建议不会覆盖确定性规则结论。')
# Connectors behind blocks.
for d in ['M310 310 H350','M610 310 H650','M960 310 H1020','M1310 305 H1350 V285 H1390','M1310 320 H1350 V450 H1390','M1720 292 H1740 V610 H1720','M1550 515 V550','M805 370 V410','M1550 665 V705 H655 V750','M1550 665 V705 H1130 V750','M1260 812 H1390']:edge(d)
node(70,250,240,140,'病例输入',['病例 TXT /','Clinical Record PDF'])
node(350,260,260,110,'事实抽取与语义复核',['可按配置先调用 Ollama'])
node(650,250,310,120,'确定性规则判别',['RuleBook + RedFlagEvaluator','五病种事实与规则校验'])
node(1020,250,290,120,'证据模式选择',['快速路线优先精确绑定','其余依事实来源与歧义分流'],'new')
node(1390,235,330,115,'原始条文精确绑定',['快速病例 / 清晰结构化事实','不调用语义检索'],'new')
node(1390,395,330,120,'语义 RAG 检索',['叙述复杂 / 歧义 / 冲突','使用当前 workflow 检索配置'],'new')
node(1390,550,330,115,'证据包',['原文、来源、引用与完整性','exact / semantic 两路汇合'],'new')
node(650,410,660,240,'临床路线（保持既有规则）',['全部模块符合无条件标准 → fast_path','信息不足 → missing_information','不符合 / 暂时不适任 / 条件适任 → rag_review','模块警告、冲突等 → human_review','这是审阅路线；不等于最终执照授权。'])
node(70,410,500,240,'模型调用的实际边界',['抽取、语义复核可发生在规则判别之前。','证据模式模型分类为可选，默认关闭。','快速路径只绕过语义检索。','run_file 启用模型时，仍可能生成研判建议。','生产模型上下文沿用上游 4000 字符病例截取。'],'warn')
node(500,750,365,125,'from_text / API',['返回规则结果与证据','保留现有接口契约'])
node(990,750,270,125,'run_file + llm.enabled',['Ollama 研判建议','验证引用与事实字段'],'new')
node(1390,750,330,125,'草稿报告与人工复核',['模型建议单独保存','规则结果、引用和审计可追溯'])
rect(70,910,1650,50,'#FFF8E9','#E7D3AA',8);txt(90,942,'尚未实现：明确通过／不通过均完全免模型、直接终审输出。红旗病例仍保留复核。',22,'#876224')
panel(1020,510,'B  100例冻结对照实验（与生产分流独立）','此处保持历史 PageIndex 协议；新生产分流没有混入已有实验结果或一致率。')
for d in ['M300 1175 H350','M830 1175 H880','M1150 1175 H1190 V1135 H1230','M1150 1175 H1190 V1250 H1230','M1150 1175 H1190 V1365 H1230','M1505 1135 H1550 V1370','M1505 1250 H1550 V1370','M1505 1365 H1550 V1370','M1550 1420 V1460 H970']:edge(d,'#8D76AD')
node(70,1120,230,110,'新100例病例原文',['固定输入与病例编号'],'exp')
node(350,1100,480,145,'冻结的检索结果',['PageIndex + RRF predicate navigation','Literal facets','Exact Top K only（legacy）'],'exp')
node(880,1120,270,110,'取 Top5 / Top10',['原排序、完整原文','不足 K 条不补齐'],'exp')
node(1230,1090,275,90,'Top5 直接研判',['完整证据 + 病例原文'],'exp')
node(1230,1205,275,90,'Top10 直接研判',['完整证据 + 病例原文'],'exp')
node(1230,1320,275,100,'Top10 逐条筛选',['保留完整原文 → 同模型研判'],'exp')
node(70,1300,760,125,'执行与证据约束',['一次只运行一个实验；失败、待复核与信息不足分别保存。','筛选标注保留／剔除和理由，数量不固定；理由不进入研判提示。'],'exp')
node(1550,1370,170,70,'保存输出',[],'exp')
node(600,1440,370,65,'独立进程离线评分',[],'exp')
rect(70,1440,400,65,'#FFF8E9','#D6B879',10);txt(88,1481,'参考答案（仅评分可读）',23,'#876224');edge('M470 1472 H600','#AD8849',True)
txt(1015,1480,'评分后 → 统一网页：一致率 / 计时 / 逐例对照',21)
panel(1560,355,'C  思路与实现的演进','按功能关系概括，非 Git 分支合并图。')
edge('M570 1715 H635');edge('M1165 1715 H1230')
node(70,1660,500,155,'既有本地工程',['已有规则引擎与 Red Flag 边界','生产证据链 + 100例独立实验','模型 Top K 对照、串行与离线评分'])
node(635,1660,530,155,'GitHub main 的衔接实现',['证据模式选择与精确来源绑定','证据驱动的本地模型研判接口','保持临床路由与模型建议分离'],'new')
node(1230,1660,490,155,'本次本地集成',['补齐衔接与依赖；适配 API 元数据','未修改临床规则与历史实验结果','128 项相关测试通过'],'new')
txt(80,1865,'当前边界：已有“规则 + 证据分流”，尚无“两端免模型终审”；离线参考答案从不作为实验模型输入。',22,'#53697D')
txt(60,1975,'核验入口：pipeline/workflow.py · rules/engine.py · red_flag.py · retrieval/workflow.py · tools/run_aftd100_*',20)
txt(60,2012,'来源：本地实际代码与 2026-12-07 集成记录；上游固定提交 2031f5244e81。默认模型配置与实验模型配置分别管理。',19,'#758599')
add('</svg>')
svg=''.join(out);(ROOT/'source/platform-logic-evolution.svg').write_text(svg,encoding='utf-8')
(ROOT/'index.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>工程逻辑与演进图</title><style>body{margin:0;background:#e8edf1}img{width:100%;height:auto;display:block;max-width:1800px;margin:auto}</style><img src="source/platform-logic-evolution.svg" alt="本地工程逻辑与演进图"></html>',encoding='utf-8')
