"""Read-only view of the fixed Qwen3.8 Top10 verified-facts-qwen38 candidate.

This module reads saved experiment outputs only. Source reference labels are
never opened; scored labels are exposed only after inference is complete.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_qwen38_top10_verified_facts_20261209"
ARMS = ("baseline", "prerouted")


def optional(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {} if default is None else default


def scored_results():
    if not (OUT / "inference_complete.json").is_file():
        return {}
    return optional(OUT / "results.json")


def fact_list(audit):
    """Accept list- and field-keyed fact audits without guessing clinical values."""
    if not isinstance(audit, dict):
        return []
    facts = audit.get("facts", audit.get("verified_facts", []))
    if isinstance(facts, list):
        return facts
    if isinstance(facts, dict):
        return [{"field": field, **value} if isinstance(value, dict)
                else {"field": field, "value": value} for field, value in facts.items()]
    return []


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def record_seconds(record):
    values = [a["seconds"] for a in record.get("attempts", []) if numeric(a.get("seconds"))]
    return sum(values) if values else None


def avg(values):
    values = [v for v in values if numeric(v)]
    return mean(values) if values else None


def snapshot():
    manifest = optional(OUT / "manifest.json")
    scored = scored_results()
    labels = {r["case_id"]: r for r in scored.get("rows", [])}
    rows = []
    for item in manifest.get("inputs", []):
        cid = item["case_id"]
        folder = OUT / "records" / cid
        pair = optional(folder / "pair.json")
        facts_audit = optional(folder / "facts.json")
        facts = fact_list(facts_audit)
        fact_count = pair.get("facts_count", len(facts))
        if not isinstance(fact_count, int) or isinstance(fact_count, bool) or fact_count < 0:
            fact_count = len(facts)
        row = {
            "case_id": cid, "modules": item.get("modules", []),
            "facts_count": fact_count,
            "facts_prepared": (folder / "facts.json").exists(),
            "same_evidence": pair.get("same_evidence"),
            "routing_seconds": pair.get("routing_seconds"),
            "historical_intake_seconds": pair.get("historical_intake_seconds"),
        }
        if cid in labels:
            row["reference"] = labels[cid].get("reference")
        for arm in ARMS:
            record = optional(folder / (arm + ".json"))
            prediction = (record.get("result") or {}).get("fitness")
            wall = record_seconds(record)
            total = wall
            if arm == "prerouted" and wall is not None and numeric(pair.get("routing_seconds")):
                total += pair["routing_seconds"]
            row[arm] = {
                "status": record.get("status", "pending"), "fitness": prediction,
                "judge_seconds": wall, "total_seconds": total,
                "calls": len(record.get("attempts", [])),
                "matches_reference": labels.get(cid, {}).get(arm, {}).get("matches_reference"),
            }
        rows.append(row)
    counts = {}
    for arm in ARMS:
        attempted = [r for r in rows if r[arm]["fitness"] or r[arm]["status"] == "failed"]
        counts[arm] = {
            "attempted": len(attempted),
            "valid": sum(bool(r[arm]["fitness"]) for r in rows),
            "failed": sum(r[arm]["status"] == "failed" for r in rows),
            "mean_judge_seconds": avg(r[arm]["judge_seconds"] for r in attempted),
            "mean_total_seconds": avg(r[arm]["total_seconds"] for r in attempted),
        }
    return {
        "server_time": datetime.now(timezone.utc).isoformat(),
        "started": bool(manifest), "progress": optional(OUT / "progress.json"),
        "model": manifest.get("model", "qwen3.8:27b-q4_K_M"), "top_k": 10,
        "planned_cases": manifest.get("cases", len(rows) or 100), "counts": counts,
        "summary": scored.get("summary"), "paired_changes": scored.get("paired_changes"),
        "scoring_complete": bool(scored), "rows": rows,
        "facts": {
            "prepared_cases": sum(r["facts_prepared"] for r in rows),
            "covered_cases": sum(r["facts_count"] > 0 for r in rows),
            "total": sum(r["facts_count"] for r in rows),
            "mean_preprocessing_seconds": avg(r["routing_seconds"] for r in rows),
            "mean_historical_intake_seconds": avg(r["historical_intake_seconds"] for r in rows),
            "historical_intake_samples": sum(numeric(r["historical_intake_seconds"]) for r in rows),
            "same_evidence_cases": sum(r["same_evidence"] is True for r in rows),
        },
    }


def case_detail(cid):
    if not re.fullmatch(r"CASE-[A-F0-9]{8}", cid):
        raise ValueError("Invalid case identifier")
    inventory = {i["case_id"] for i in optional(OUT / "manifest.json").get("inputs", [])}
    if cid not in inventory:
        raise KeyError("Case is not in this experiment")
    folder = OUT / "records" / cid
    data = {arm: optional(folder / (arm + ".json")) for arm in ARMS}
    data.update(case_id=cid, pair=optional(folder / "pair.json"),
                facts=optional(folder / "facts.json"))
    scored = next((r for r in scored_results().get("rows", []) if r["case_id"] == cid), None)
    if scored:
        data["scoring"] = {"reference": scored.get("reference"), **{
            arm: scored.get(arm, {}).get("matches_reference") for arm in ARMS
        }}
    return data


HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qwen3.8 Top10 · 事实接入改进</title>
<style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;font-synthesis:none;color:#202b40;background:#f6f7f9;font-size:13px;line-height:1.6;--line:#e5e8ee;--muted:#748096;--blue:#5266ca;--teal:#16877c}*{box-sizing:border-box}body{margin:0}main{padding:4px 0 16px}.head{display:flex;justify-content:space-between;align-items:center;gap:15px}h1{font-size:22px;letter-spacing:-.6px;margin:0}h2{font-size:16px;margin:0}p{margin:7px 0}.muted{color:var(--muted);font-size:12px}.pill{padding:5px 11px;border:1px solid #dce5f7;border-radius:20px;background:#edf2fd;color:#5366a5;font-size:12px}.panel{background:white;border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:14px 0}.info{padding:14px 18px;background:#eef6f5;border-color:#d7e8e4;color:#34655f}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;white-space:nowrap;padding:12px 14px;border-bottom:1px solid #edf0f5}th{font-size:11px;background:#fafbfc;color:var(--muted);font-weight:500}tbody tr:last-child td{border:0}tbody tr:hover{background:#fafbfe}.big{font-size:24px;font-weight:650;color:#334563}.small{font-size:11px;color:var(--muted)}.red{color:#b84b56}.green{color:#168477}.tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:14px}select,input,button{font:inherit;border:1px solid #dde3ed;background:white;border-radius:6px;padding:6px 9px;color:inherit}button{cursor:pointer}button:hover{background:#f1f4fa}button:disabled{opacity:.4;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #a5b4fc;outline-offset:2px}.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.cards .panel{padding:16px;margin-top:0}.track{height:6px;background:#f0f2f8;border-radius:5px;overflow:hidden;margin:9px 0}.track i{display:block;height:100%;background:var(--teal)}.speedrow{display:flex;justify-content:space-between;font-size:12px;gap:10px}dialog{border:1px solid var(--line);border-radius:12px;max-width:1080px;width:92vw;max-height:88vh;padding:22px;color:inherit}dialog::backdrop{background:#18203366}pre{white-space:pre-wrap;word-break:break-word;background:#f8fafc;padding:13px;font-size:12px;border-radius:6px}summary{cursor:pointer;padding:9px}.error{color:#b84b56}.fact-table td{white-space:normal;vertical-align:top}.mono{font-family:ui-monospace,monospace;font-size:12px}@media(max-width:800px){.cards{grid-template-columns:1fr}.head{align-items:flex-start}h1{font-size:18px}}
</style></head><body><main>
<div class="head"><div><h1>事实接入改进 · 固定模型配对比较</h1><p class="muted">Qwen3.8 27B Q4 · Top10 · 历史对照复用 · 仅本次候选重新研判</p></div><span id="state" class="pill">连接中</span></div>
<div class="panel info"><b>本轮只验证经过校验的病例事实是否帮助研判。</b> 完整病例原文和冻结的 PageIndex＋RRF Top10 证据保留；对照沿用历史结果，候选加入可追溯事实。参考答案不会进入模型输入，全部候选推理结束后由独立进程评分。<div id="current" class="small"></div></div>
<p id="error" class="error" role="status"></p>
<div class="panel scroll"><table><thead><tr><th>方法</th><th>参考标签一致率</th><th>有效返回 / 失败</th><th>运行进度</th><th>与历史对照的配对变化</th></tr></thead><tbody id="overview"></tbody></table></div>
<div class="cards"><div class="panel"><h2>事实接入覆盖</h2><p><span id="covered" class="big">—</span><span class="muted"> 例具备校验事实</span></p><div id="coverage-track" class="track"><i></i></div><p id="facts-meta" class="small"></p></div><div class="panel"><h2>平均每例研判耗时</h2><p id="base-time" class="speedrow"></p><p id="new-time" class="speedrow"></p><p class="small">历史与本次执行环境可能不同；时间仅供观察，不据此宣称提速。</p></div><div class="panel"><h2>事实处理耗时</h2><p id="preprocess-time" class="speedrow"></p><p id="intake-time" class="speedrow"></p><p class="small">复用的历史抽取耗时单列，不算成本次新增调用。</p></div></div>
<div class="panel"><div class="tools"><h2>逐例对照</h2><select id="filter" aria-label="筛选病例"><option value="all">全部病例</option><option value="facts">有校验事实</option><option value="no-facts">无校验事实</option><option value="different">两组结论不同</option><option value="failed">运行失败</option></select><input id="search" aria-label="搜索病例编号" placeholder="搜索病例编号"><span id="count" class="muted"></span></div><div class="scroll"><table><thead><tr><th>病例 / 参考</th><th>历史对照</th><th>本次候选</th><th>校验事实 / Top10</th><th>历史 / 本次研判耗时</th><th>原文与记录</th></tr></thead><tbody id="rows"></tbody></table></div><div class="tools"><button id="prev">上一页</button><span id="page" class="muted"></span><button id="next">下一页</button><span class="muted">适任、不适任、信息不足分别保留；运行失败单列。</span></div></div>
<p id="updated" class="muted"></p>
<dialog id="detail"><div class="head"><h2 id="detail-title"></h2><button id="close">关闭</button></div><div id="detail-body"></div></dialog>
</main><script>
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));let data=null,page=0,busy=false;
const labels={yes:'适任',no:'不适任',undetermined:'信息不足'},states={running:'严格串行 · 运行中',prepared:'已准备',preparing:'正在准备',processing:'正在处理',paused:'已暂停',completed:'已完成并独立评分',finished:'已完成',failed:'运行中断',scoring:'独立评分中',scoring_failed:'评分异常',inference_complete:'推理结束 · 等待独立评分'};
const sec=n=>typeof n==='number'&&Number.isFinite(n)?n.toFixed(1)+' 秒':'—';
function resize(){parent.postMessage({type:'verified-facts-qwen38-height',height:document.documentElement.scrollHeight},location.origin)}
function rate(summary){return summary&&typeof summary.accuracy_all==='number'?`<span class="big">${(summary.accuracy_all*100).toFixed(0)}%</span><div class="small">${summary.correct}/${data.planned_cases} · 有效 ${summary.valid}</div>`:'<span class="muted">全部候选推理结束后评分</span>'}
function render(){const p=data.progress,c=data.counts,f=data.facts,n=data.planned_cases;$('state').textContent=(states[p.status]||states[p.stage]||'等待准备')+' · '+c.prerouted.attempted+'/'+n;$('current').textContent=p.case_id?`当前病例：${p.case_id} · ${p.stage||p.status||'处理中'}`:'固定同一模型与 Top10；其他模型不参与本轮候选。';let change=data.paired_changes,changeText=change?`${change.corrected} 例纠正 / ${change.regressed} 例由对变错<div class="small">共同有效 ${change.common_valid} 例 · 净变化 ${change.net_cases>0?'+':''}${change.net_cases} 例</div>`:'<span class="muted">待独立评分</span>';$('overview').innerHTML=[['baseline','历史对照 · 原方法','历史记录复用'],['prerouted','本次候选 · 校验事实','本次 '+c.prerouted.attempted+'/'+n]].map(([arm,title,progress])=>`<tr><td><b>${title}</b><div class="small">Qwen3.8 27B Q4 · Top10</div></td><td>${rate(data.summary?.[arm])}</td><td>${c[arm].valid} / <span class="${c[arm].failed?'red':''}">${c[arm].failed}</span></td><td>${progress}</td><td>${arm==='prerouted'?changeText:'<span class="muted">原始结果保持不变</span>'}</td></tr>`).join('');$('covered').textContent=f.covered_cases+'/'+n;$('coverage-track').firstElementChild.style.width=(n?f.covered_cases/n*100:0)+'%';$('facts-meta').textContent=`已准备 ${f.prepared_cases} 例 · 校验事实共 ${f.total} 条 · 已核对 Top10 原文相同 ${f.same_evidence_cases} 例`;$('base-time').innerHTML=`<span>历史研判 · n=${c.baseline.attempted}</span><b>${sec(c.baseline.mean_judge_seconds)}</b>`;$('new-time').innerHTML=`<span>本次研判 · n=${c.prerouted.attempted}</span><b>${sec(c.prerouted.mean_judge_seconds)}</b>`;$('preprocess-time').innerHTML=`<span>本次事实校验</span><b>${sec(f.mean_preprocessing_seconds)}</b>`;$('intake-time').innerHTML=`<span>复用历史抽取 · n=${f.historical_intake_samples}</span><b>${sec(f.mean_historical_intake_seconds)}</b>`;renderRows();$('updated').textContent='北京时间 '+new Date(data.server_time).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})+' · 5秒刷新';resize()}
function result(r){let text=labels[r.fitness]||({failed:'运行失败',running:'处理中',retrying:'恢复中',paused:'已暂停',pending:'未开始'})[r.status]||'未开始';return `<span class="${r.status==='failed'?'red':''}">${esc(text)}</span><div class="small ${r.matches_reference==null?'':r.matches_reference?'green':'red'}">${r.matches_reference==null?(r.fitness?'待评分':'—'):r.matches_reference?'与参考一致':'与参考不一致'}${r.status==='requires_review'?' · 条文待复核':''}</div>`}
function renderRows(){if(!data)return;let filter=$('filter').value,needle=$('search').value.trim().toUpperCase();const rows=data.rows.filter(r=>r.case_id.includes(needle)&&(filter==='all'||filter==='facts'&&r.facts_count>0||filter==='no-facts'&&r.facts_prepared&&r.facts_count===0||filter==='different'&&r.baseline.fitness&&r.prerouted.fitness&&r.baseline.fitness!==r.prerouted.fitness||filter==='failed'&&[r.baseline.status,r.prerouted.status].includes('failed')));page=Math.min(page,Math.max(0,Math.ceil(rows.length/10)-1));$('rows').innerHTML=rows.slice(page*10,page*10+10).map(r=>`<tr><td><b class="mono">${esc(r.case_id)}</b><div class="small">参考：${labels[r.reference]||'尚未读取'}</div></td><td>${result(r.baseline)}</td><td>${result(r.prerouted)}</td><td>${r.facts_prepared?r.facts_count+' 条':'待准备'}<div class="small">${r.same_evidence===true?'Top10 原文相同':r.same_evidence===false?'证据差异待核查':'Top10 待核对'}</div></td><td>${sec(r.baseline.judge_seconds)} / ${sec(r.prerouted.judge_seconds)}</td><td><button data-cid="${esc(r.case_id)}">查看详情 ↗</button></td></tr>`).join('')||'<tr><td colspan="6" class="muted">暂无符合条件的病例</td></tr>';$('count').textContent=rows.length+'/'+data.planned_cases+' 例';$('page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(rows.length/10));$('prev').disabled=page===0;$('next').disabled=(page+1)*10>=rows.length;resize()}
function normalizeFacts(a){let facts=a?.facts??a?.verified_facts??[];return Array.isArray(facts)?facts:typeof facts==='object'&&facts?Object.entries(facts).map(([field,value])=>typeof value==='object'&&value?{field,...value}:{field,value}):[]}
async function detail(cid){$('detail-title').textContent=cid+' · Qwen3.8 Top10';$('detail-body').textContent='读取中…';$('detail').showModal();try{let response=await fetch('/api/verified-facts-qwen38/case/'+encodeURIComponent(cid),{cache:'no-store'});if(!response.ok)throw Error('病例记录不可用');let d=await response.json(),note=d.prerouted.payload?.nurse_note||d.baseline.payload?.nurse_note||'';let html=d.scoring?`<div class="panel info">事后参考：<b>${esc(labels[d.scoring.reference]||d.scoring.reference)}</b><p>历史：${d.scoring.baseline==null?'未判定':d.scoring.baseline?'一致':'不一致'} · 候选：${d.scoring.prerouted==null?'未判定':d.scoring.prerouted?'一致':'不一致'}</p><span class="small">参考标签由独立评分提供，不属于模型输入。</span></div>`:'';html+='<h3>完整病例原文</h3><pre>'+esc(note)+'</pre><h3>可追溯校验事实</h3>';const facts=normalizeFacts(d.facts);html+=facts.length?`<div class="scroll"><table class="fact-table"><thead><tr><th>字段</th><th>值 / 单位</th><th>原文及定位</th></tr></thead><tbody>${facts.map(f=>`<tr><td class="mono">${esc(f.field||f.name||'')}</td><td>${esc(JSON.stringify(f.value))} ${esc(f.unit||'')}</td><td><pre>${esc(JSON.stringify(f.quotes??f.spans??f.evidence??f.quote??f,null,2))}</pre></td></tr>`).join('')}</tbody></table></div>`:'<p class="muted">尚无可展示的校验事实。</p>';html+='<details><summary>完整事实校验审计</summary><pre>'+esc(JSON.stringify(d.facts,null,2))+'</pre></details>';for(let [arm,title]of [['baseline','历史对照 · 上次原方法'],['prerouted','本次候选 · 校验事实']]){let record=d[arm]||{};html+='<h3>'+title+'</h3><pre>'+esc(JSON.stringify({status:record.status,result:record.result,calls:record.attempts?.length},null,2))+'</pre>';for(let e of record.payload?.guideline_evidence||[])html+='<details><summary>#'+esc(e.source_slot)+' · '+esc(e.source_id)+' · PDF '+esc(e.pdf_page)+'</summary><pre>'+esc(e.source_text)+'</pre></details>';html+='<details><summary>完整保存记录（含请求及原始输出）</summary><pre>'+esc(JSON.stringify(record,null,2))+'</pre></details>'}html+='<details><summary>配对与时间记录</summary><pre>'+esc(JSON.stringify(d.pair,null,2))+'</pre></details>';$('detail-body').innerHTML=html}catch(error){$('detail-body').textContent=error.message}}
async function update(){if(busy)return;busy=true;try{const response=await fetch('/api/verified-facts-qwen38',{cache:'no-store'});if(!response.ok)throw Error('实时状态暂不可用');data=await response.json();render();$('error').textContent=''}catch(error){$('error').textContent=error.message+'，5秒后重试。'}finally{busy=false}}
$('filter').onchange=$('search').oninput=()=>{page=0;renderRows()};$('prev').onclick=()=>{page--;renderRows()};$('next').onclick=()=>{page++;renderRows()};$('rows').onclick=event=>{const cid=event.target.closest('button')?.dataset.cid;if(cid)detail(cid)};$('close').onclick=()=>$('detail').close();new ResizeObserver(resize).observe(document.body);update();setInterval(update,5000);
</script></body></html>'''
