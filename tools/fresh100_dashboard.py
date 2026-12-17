"""Read-only fresh-cohort dashboard. Never reads the answer directory."""
import json
import os
from pathlib import Path
from statistics import mean
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/experiments/fresh100_q35_q4_screened_d2_20261214'
_CACHE={}

def read(path):
    try:
        stamp=path.stat().st_mtime_ns
        if _CACHE.get(path,(None,))[0]!=stamp:_CACHE[path]=(stamp,json.loads(path.read_text(encoding='utf-8')))
        return _CACHE[path][1]
    except (FileNotFoundError,json.JSONDecodeError):return {}

def seconds(r):return sum(a.get('seconds',0) for a in r.get('attempts',[]))

def results():
    return read(OUT/'results.json') if read(OUT/'inference_complete.json').get('cases')==100 else {}

def snapshot():
    m,p=read(OUT/'manifest.json'),read(OUT/'progress.json');scored=results();refs={r['case_id']:r for r in scored.get('rows',[])}
    rows=[]
    for item in m.get('inputs',[]):
        cid=item['case_id'];folder=OUT/'records'/cid
        stages={n:read(folder/(n+'.json')) for n in ['selection','selection_index_retry','screened','full_top10','audit','patch','final']}
        final=stages['final'];selections=stages['selection'].get('selections')
        row={'case_id':cid,'modules':item['modules'],'terminal':bool(final),'status':final.get('status','pending'),
             'selection_complete':selections is not None,'kept':sum(s['keep'] for s in selections) if selections is not None else None,
             'direct':(stages['full_top10'].get('result') or {}).get('fitness'),
             'screened':(stages['screened'].get('result') or {}).get('fitness'),
             'd2':(final.get('result') or {}).get('fitness'),'seconds':sum(seconds(r) for n,r in stages.items() if n!='final'),
             'calls':sum(len(r.get('attempts',[])) for n,r in stages.items() if n!='final'),
             'audit_failed':final.get('audit_failed',False),'patch_failed':final.get('patch_failed',False)}
        if cid in refs:row['reference']=refs[cid]['reference'];row['matches_reference']=refs[cid]['d2']['matches_reference']
        rows.append(row)
    done=[r for r in rows if r['terminal']]
    return {'progress':p,'completed':len(done),'total':100,'rows':rows,
            'mean_case_seconds':mean(r['seconds'] for r in done) if done else None,
            'retrieval':read(OUT/'retrieval_complete.json'),'budget':read(OUT/'total_budget.json'),
            'isolation':read(OUT/'leakage_preflight.json'),'inference_complete':read(OUT/'inference_complete.json'),
            'results':{k:v for k,v in scored.items() if k!='rows'}}

def case_detail(cid):
    if cid not in {i['case_id'] for i in read(OUT/'manifest.json').get('inputs',[])}:return {}
    folder=OUT/'records'/cid;p=read(folder/'input.json')
    if not p:p=read(OUT/'retrieval/records'/('CASE:'+cid)/'input.json')
    obj={'case_id':cid,'case_text':p.get('nurse_note'),'evidence':p.get('guideline_evidence',[]),
         'selection':read(folder/'selection.json').get('selections'),
         'direct':read(folder/'full_top10.json').get('result'),'screened':read(folder/'screened.json').get('result'),
         'audit':read(folder/'audit.json').get('result'),'comparison':read(folder/'patch.json').get('result'),
         'final':read(folder/'final.json')}
    scored=next((r for r in results().get('rows',[]) if r['case_id']==cid),None)
    if scored:obj['post_run_score']=scored
    return obj

HTML=r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>全新100例 · Qwen3.5 Q4 · 筛选D2</title><style>
:root{--ink:#202a40;--muted:#758099;--line:#e1e6f0;--purple:#6256c9;--green:#168474}*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:var(--ink);font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1320px;margin:auto;padding:44px 32px}a{color:var(--purple);text-decoration:none}.eyebrow{font-size:12px;letter-spacing:.14em;color:var(--purple);font-weight:700}h1{font-size:32px;letter-spacing:-.035em;margin:10px 0}h2{font-size:19px;margin:0 0 20px}.sub{color:var(--muted);margin:8px 0 24px}.tag{display:inline-block;border:1px solid #d9d6f3;background:#efedfb;color:#5146a6;padding:5px 12px;border-radius:20px;font-size:13px}.notice{border:1px solid #d5e7e2;background:#edf6f3;border-radius:14px;padding:18px 22px;margin:25px 0;color:#345b52}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}.card,.panel{background:#fff;border:1px solid var(--line);border-radius:16px;padding:24px;box-shadow:0 5px 22px #26396104}.card label{color:var(--muted);font-size:13px}.big{font-size:31px;font-weight:700;letter-spacing:-.03em;margin-top:8px}.small{font-size:12px;color:var(--muted)}.panel{margin-top:24px}.bar{height:7px;background:#eceef6;border-radius:20px;overflow:hidden;margin:22px 0}.bar i{display:block;height:100%;background:var(--purple);transition:width .5s}table{border-collapse:collapse;width:100%;white-space:nowrap}th{text-align:left;font-size:12px;color:var(--muted);background:#f8f9fc}td,th{padding:14px 16px;border-bottom:1px solid #edf0f6}td{font-size:14px}.scroll{overflow-x:auto}.yes{color:#13806c}.no{color:#b24c51}.undetermined{color:#a77a27}button{border:1px solid var(--line);background:white;padding:6px 12px;border-radius:8px;color:var(--purple);cursor:pointer}dialog{width:min(1100px,95vw);max-height:88vh;border:1px solid var(--line);border-radius:18px;padding:28px;box-shadow:0 20px 80px #17223533}dialog::backdrop{background:#18243b66}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f7f8fc;border:1px solid var(--line);padding:18px;border-radius:10px;font:13px/1.65 ui-monospace,monospace}details{margin:16px 0}summary{cursor:pointer;font-weight:600}.error{color:#b24c51}.head{display:flex;justify-content:space-between;align-items:center;gap:20px}.foot{margin:25px 0;color:var(--muted);font-size:12px}@media(max-width:800px){main{padding:24px 16px}.cards{grid-template-columns:repeat(2,1fr)}h1{font-size:25px}.head{display:block}.card{padding:18px}.big{font-size:25px}}
</style></head><body><main><div class="head"><div><div class="eyebrow">FRESH COHORT · 2026.12.14</div><h1>全新100例，重新检验筛选后的 D2</h1><p class="sub">Qwen3.5 9B Q4 · Top10 筛选后研判链路 · PageIndex＋RRF / Literal facets</p></div><a href="/#unified-comparison">查看旧批次实验 ↗</a></div><span class="tag" id="state">正在连接进度…</span><div class="notice"><strong>这一页属于新病例批次。</strong>病例、检索和模型提案均重新生成，旧100例结果不参与本次推理。只有全部100例结束后，独立评分进程才读取新参考答案；完成前不显示参考标签或中途准确率。</div><div class="cards"><div class="card"><label>整条链路已结束</label><div class="big" id="done">0 / 100</div><div class="small">包含已记录的技术失败</div></div><div class="card"><label>D2 参考标签一致率</label><div class="big" id="accuracy">待独立评分</div><div class="small">分母固定100例，三类完全一致</div></div><div class="card"><label>平均每例模型处理耗时</label><div class="big" id="average">—</div><div class="small">直接、筛选、初判、D2及重试；检索另计</div></div><div class="card"><label>累计模型调用</label><div class="big" id="calls">0</div><div class="small">嵌入、辅助导航、病例处理严格串行</div></div></div><section class="panel"><h2>现在进行到哪一步</h2><div id="phase">等待开始</div><div class="bar"><i id="bar" style="width:0%"></i></div><div class="small" id="details"></div><div id="score"></div></section><section class="panel"><div class="head"><h2>逐例进度与结果</h2><span class="small">自动刷新 · 原文和完整证据可展开查看</span></div><div class="scroll"><table><thead><tr><th>病例编号</th><th>病种</th><th>保留条数</th><th>直接提案</th><th>筛选后提案</th><th>D2最终判断</th><th>模型累计耗时</th><th id="refhead">参考答案</th><th>记录</th></tr></thead><tbody id="rows"></tbody></table></div></section><p class="foot" id="updated"></p></main><dialog id="case"><div class="head"><h2 id="caseTitle"></h2><button onclick="document.querySelector('dialog').close()">关闭</button></div><div id="caseBody"></div></dialog><script>
const $=s=>document.querySelector(s),labels={yes:'适任',no:'不适任',undetermined:'信息不足'},modules={hearing:'听力',vision:'视力',hypertension:'高血压',blackout:'晕厥',diabetes:'糖尿病'};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const fmt=s=>s==null?'—':s<60?s.toFixed(1)+'秒':(s/60).toFixed(1)+'分';const pill=x=>x?'<span class="'+esc(x)+'">'+esc(labels[x]||x)+'</span>':'<span class="small">未返回</span>';
const phases={prepared:'实验配置已冻结',retrieval_preparation:'准备新病例的检索任务',embeddings:'为新病例和 Literal facets 生成向量',retrieval:'PageIndex＋RRF 正在逐病种检索',direct_proposal:'生成同模型的直接研判提案',top10_screening:'逐条筛选Top10，记录保留／剔除及理由',screened_judgment:'用保留的完整原文作初判',independent_premise_audit:'D2：独立核验前提，不看旧提案',pq_comparative_review:'D2：P/Q对照与来源验证',case_finished:'该例链路已结束，继续下一例',inference_complete:'100例推理完成，等待独立评分',independent_scoring:'独立进程读取参考答案并逐例评分',completed:'全部完成并独立评分',stopped:'运行已停止，请查看错误',paused:'已暂停',budget_exhausted:'预算用尽，结果已保存'};
async function refresh(){try{const r=await fetch('/api/fresh100',{cache:'no-store'});if(!r.ok)throw Error(r.status);const d=await r.json(),p=d.progress||{};$('#state').textContent=phases[p.phase]||p.phase||'尚未开始';$('#done').textContent=d.completed+' / 100';$('#calls').textContent=d.budget?.calls??0;$('#average').textContent=fmt(d.mean_case_seconds);$('#accuracy').textContent=d.results?.summary?.d2?Math.round(d.results.summary.d2.accuracy_all*100)+'%':'待独立评分';$('#phase').textContent=(phases[p.phase]||p.phase||'等待开始')+(p.case_id?' · '+p.case_id:'');$('#bar').style.width=d.completed+'%';$('#details').textContent=(['embeddings','retrieval'].includes(p.phase)?'当前阶段 '+(p.completed??0)+' / '+(p.total??150)+'；':'')+'病例独立评分将在100例全部结束后自动开始。';if(p.error)$('#details').textContent+=' 错误：'+p.error;$('#updated').textContent='最近更新：'+(p.updated_at?new Date(p.updated_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}):'—')+'（北京时间） · 新批次与旧批次分别统计';$('#rows').innerHTML=d.rows.map(x=>'<tr><td><strong>'+esc(x.case_id)+'</strong></td><td>'+x.modules.map(m=>esc(modules[m]||m)).join(' / ')+'</td><td>'+(x.kept??'—')+'</td><td>'+pill(x.direct)+'</td><td>'+pill(x.screened)+'</td><td>'+(x.status==='failed'?'<span class="error">技术失败</span>':pill(x.d2))+'</td><td>'+fmt(x.seconds||null)+'</td><td>'+(x.reference?pill(x.reference):'<span class="small">推理完成后显示</span>')+'</td><td><button onclick="showCase(\''+esc(x.case_id)+'\')">详情</button></td></tr>').join('');if(d.results?.summary){const s=d.results.summary;$('#score').innerHTML='<hr><p><strong>独立评分：</strong>筛选初判 '+s.screened.correct+'/100 → D2 '+s.d2.correct+'/100；最终有效 '+s.d2.valid+'/100，技术失败 '+s.d2.failed+'。</p><p>相对筛选初判：改对 '+d.results.paired.screened.corrected+' 例，改错 '+d.results.paired.screened.regressed+' 例，保持同类 '+d.results.paired.screened.same+' 例。</p>';}}catch(e){$('#state').textContent='进度连接失败：'+e.message;}}
async function showCase(id){const d=await(await fetch('/api/fresh100/case/'+id)).json();$('#caseTitle').textContent=id;const keys=[['case_text','病例原文'],['evidence','原始Top10完整证据'],['selection','逐条筛选理由'],['direct','直接研判提案'],['screened','筛选后初判'],['audit','独立核验'],['comparison','P/Q复核'],['final','D2最终记录'],['post_run_score','完成后的独立评分']];$('#caseBody').innerHTML=keys.filter(([k])=>d[k]!=null).map(([k,title],i)=>'<details '+(i===0?'open':'')+'><summary>'+title+'</summary><pre>'+esc(typeof d[k]==='string'?d[k]:JSON.stringify(d[k],null,2))+'</pre></details>').join('');$('#case').showModal();}refresh();setInterval(refresh,4000);
</script></body></html>'''
