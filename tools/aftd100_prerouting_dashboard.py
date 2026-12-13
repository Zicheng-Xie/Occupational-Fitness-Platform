"""Read-only dashboard for the answer-isolated routing ablation."""
from statistics import mean

from tools.run_aftd100_prerouting_paired import ARMS, KS, MODELS, now, read
from tools.run_aftd100_prerouting_reuse import OUT


def optional(path, default=None):
    try:
        return read(path)
    except (FileNotFoundError, ValueError):
        return default if default is not None else {}


def snapshot():
    manifest = optional(OUT / "manifest.json")
    scored = optional(OUT / "results.json") if (OUT / "inference_complete.json").exists() else {}
    groups = []
    for mid, name, model in MODELS:
        for k in KS:
            directory = OUT / mid / f"top{k}"
            results = optional(directory / "results.json") if scored else {}
            scored_rows = {r["case_id"]: r for r in results.get("rows", [])}
            rows = []
            for item in manifest.get("inputs", []):
                cid = item["case_id"]
                folder = directory / "records" / cid
                pair = optional(folder / "pair.json")
                row = {"case_id": cid, "modules": item["modules"], **pair}
                if cid in scored_rows:
                    row["reference"] = scored_rows[cid]["reference"]
                for arm in ARMS:
                    record = optional(folder / (arm + ".json"))
                    wall = sum(a.get("seconds", 0) for a in record.get("attempts", []))
                    row[arm] = {
                        "status": record.get("status", "pending"),
                        "fitness": (record.get("result") or {}).get("fitness"),
                        "judge_seconds": wall,
                        "total_seconds": wall + (pair.get("routing_seconds", 0) if arm == "prerouted" else 0),
                        "matches_reference": scored_rows.get(cid, {}).get(arm, {}).get("matches_reference"),
                    }
                rows.append(row)
            counts = {}
            for arm in ARMS:
                attempted = [r for r in rows if r[arm]["fitness"] or r[arm]["status"] == "failed"]
                counts[arm] = {
                    "attempted": len(attempted), "valid": sum(bool(r[arm]["fitness"]) for r in rows),
                    "failed": sum(r[arm]["status"] == "failed" for r in rows),
                    "mean_judge_seconds": mean(r[arm]["judge_seconds"] for r in attempted) if attempted else None,
                    "mean_total_seconds": mean(r[arm]["total_seconds"] for r in attempted) if attempted else None,
                }
            groups.append({
                "id": f"{mid}_top{k}", "mid": mid, "model": model, "name": name, "top_k": k,
                "progress": optional(directory / "progress.json"), "counts": counts,
                "summary": results.get("summary"), "paired_changes": results.get("paired_changes"),
                "rows": rows,
                "exact_source": sum(r.get("evidence_mode") == "exact_source" for r in rows),
                "semantic_rag": sum(r.get("evidence_mode") == "semantic_rag" for r in rows),
                "changed_evidence": sum(r.get("same_evidence") is False for r in rows),
            })
    return {"server_time": now(), "queue": optional(OUT / "progress.json"), "groups": groups,
            "scoring_complete": bool(scored), "started": bool(manifest)}


def case_detail(mid, k, cid):
    folder = OUT / mid / f"top{k}" / "records" / cid
    data = {arm: optional(folder / (arm + ".json")) for arm in ARMS}
    data["pair"] = optional(folder / "pair.json")
    routing = optional(OUT / mid / "routing" / cid / "routing.json")
    data["routing"] = {key: routing.get(key) for key in (
        "clinical_route", "evidence_mode", "seconds", "calls", "api_seconds_all_attempts"
    )}
    data["routing"]["intake_status"] = routing.get("case", {}).get("extraction_metadata", {}).get("status")
    return data


HTML = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>前置证据分流 · 配对实验</title>
<style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#202b40;background:#f6f7f9;line-height:1.6;font-size:13px;--line:#e5e8ee;--muted:#748096;--blue:#5266ca;--teal:#16877c}*{box-sizing:border-box}body{margin:0}main{padding:4px 0 16px}.head{display:flex;justify-content:space-between;align-items:center;gap:15px}h1{font-size:22px;letter-spacing:-.6px;margin:0}h2{font-size:16px;margin:0}p{margin:7px 0}.muted{color:var(--muted);font-size:12px}.pill{display:inline-block;padding:5px 11px;border:1px solid #dce5f7;border-radius:20px;background:#edf2fd;color:#5366a5;font-size:12px}.panel{background:white;border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:14px 0}.info{padding:14px 18px;background:#eef6f5;border-color:#d7e8e4;color:#34655f}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;white-space:nowrap;padding:12px 14px;border-bottom:1px solid #edf0f5}th{font-size:11px;background:#fafbfc;color:var(--muted);font-weight:500}tr:last-child td{border:0}tbody tr:hover{background:#fafbfe}.big{font-size:20px;font-weight:650;color:#334563}.small{font-size:11px;color:var(--muted)}.red{color:#b84b56}.green{color:#168477}.tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:14px}select,input,button{font:inherit;border:1px solid #dde3ed;background:white;border-radius:6px;padding:6px 9px;color:inherit}button{cursor:pointer}button:hover{background:#f1f4fa}.bar{height:5px;width:110px;background:#edf0f6;border-radius:4px;margin-top:5px;overflow:hidden}.bar i{display:block;height:100%;background:var(--blue)}.metric{display:grid;grid-template-columns:1fr 1fr;gap:15px}.metric .panel{padding:15px;margin-top:0}.track{height:6px;background:#f0f2f8;border-radius:5px;overflow:hidden;margin:6px 0 14px}.track i{display:block;height:100%;background:var(--teal)}.speedrow{display:flex;justify-content:space-between;font-size:12px;gap:10px}dialog{border:1px solid var(--line);border-radius:12px;max-width:1080px;width:92vw;max-height:88vh;padding:22px;color:inherit}dialog::backdrop{background:#18203366}pre{white-space:pre-wrap;word-break:break-word;background:#f8fafc;padding:13px;font-size:12px;border-radius:6px}summary{cursor:pointer;padding:9px}a{color:var(--blue)}.error{color:#b84b56}@media(max-width:720px){.metric{grid-template-columns:1fr}.head{align-items:flex-start}h1{font-size:18px}}
</style></head><body><main>
<div class="head"><div><h1>前置证据分流 · 配对比较</h1><p class="muted">同一批100例 · 4个模型 × Top5 / Top10 · 历史对照复用 · 仅新方法运行 · 一次只运行一个模型</p></div><span id="state" class="pill">连接中</span></div>
<div class="panel info"><b>唯一比较因素：证据是否经过前置分流。</b> 历史对照直接复用上次已完成的100例研判，不再调用模型；本次新方法在精确绑定与原检索证据间分流。两组使用相同模型、完整病例、研判提示词和参数。规则结论不进入研判输入，参考答案只在全部800次新方法研判尝试结束后的独立进程中读取。<div id="current" class="small"></div></div>
<p id="error" class="error"></p>
<div class="panel scroll"><table><thead><tr><th>模型 / 实验</th><th>历史对照一致率</th><th>本次新方法一致率</th><th>有效返回 / 失败</th><th>精确 / 语义</th><th>更换证据</th><th>纠正 / 变错 / 净变化</th></tr></thead><tbody id="overview"></tbody></table></div>
<div class="metric"><div class="panel"><h2>平均每例耗时 · 历史对照</h2><p class="muted">沿用上次实测耗时，可能受历史并发与环境影响</p><div id="base-speed"></div></div><div class="panel"><h2>平均每例耗时 · 本次新方法</h2><p class="muted">前置处理＋研判；均显示已完成尝试的样本数</p><div id="new-speed"></div></div></div>
<p class="muted">对照为历史耗时，新方法为本次实测耗时，执行时间与环境不同；两者仅供观察，不据此宣称提速。两组均不重新计算检索成本。同一模型的前置结果在两种 K 间复用；每种 K 单独比较时计入一次实测前置耗时，实际队列总耗时不重复累计。</p>
<div class="panel"><div class="tools"><h2>逐例对照</h2><select id="group"></select><select id="filter"><option value="all">全部病例</option><option value="changed">更换证据</option><option value="different">两组结论不同</option><option value="failed">有运行失败</option></select><input id="search" placeholder="搜索病例编号"><span id="count" class="muted"></span></div><div class="scroll"><table><thead><tr><th>病例 / 参考</th><th>历史对照判别</th><th>本次新方法判别</th><th>证据模式</th><th>历史 / 本次耗时</th><th>原文与记录</th></tr></thead><tbody id="rows"></tbody></table></div><div class="tools"><button id="prev">上一页</button><span id="page" class="muted"></span><button id="next">下一页</button><span class="muted">适任 / 不适任 / 信息不足单列；运行失败不归入任何判别类别。</span></div></div>
<p id="updated" class="muted"></p><dialog id="detail"><div class="head"><h2 id="detail-title"></h2><button id="close">关闭</button></div><div id="detail-body"></div></dialog>
</main><script>
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));let data=null,page=0;
const labels={yes:'适任',no:'不适任',undetermined:'信息不足'},states={running:'严格串行 · 运行中',prepared:'已准备 · 等待启动',paused:'已暂停',completed:'全部完成并独立评分',failed:'运行中断',scoring:'推理结束 · 独立评分',scoring_failed:'评分异常'};
const sec=n=>n==null?'—':n.toFixed(1)+' 秒',rate=s=>s?`<span class="big">${(s.accuracy_all*100).toFixed(0)}%</span><div class="small">${s.correct}/100 · 有效${s.valid}</div>`:'<span class="muted">全部推理结束后评分</span>';
function resize(){parent.postMessage({type:'prerouting-height',height:document.documentElement.scrollHeight},location.origin)}
function render(){const q=data.queue;let complete=data.groups.reduce((n,g)=>n+g.counts.prerouted.attempted,0);$('state').textContent=(states[q.status]||'等待准备')+' · '+complete+'/800（仅本次新方法）';let active=data.groups.find(g=>g.mid===q.current&&g.progress.stage!=='inference_complete'&&g.progress.stage);$('current').textContent=active?`当前：${active.name} · Top${active.top_k} · ${active.progress.stage==='routing'?'前置事实抽取与分流':active.progress.arm==='baseline'?'原方法研判':active.progress.arm==='prerouted'?'前置分流后研判':'逐例处理'} · ${active.progress.case_id||''}`:'模型按队列顺序运行，其余排队。';
$('overview').innerHTML=data.groups.map(g=>{let c=g.paired_changes;return `<tr><td><b>${g.name}</b><div class="small">Top${g.top_k} · 本次新方法 ${g.counts.prerouted.attempted}/100</div><div class="bar"><i style="width:${g.counts.prerouted.attempted}%"></i></div></td><td>${rate(g.summary?.baseline)}</td><td>${rate(g.summary?.prerouted)}</td><td>历史对照 ${g.counts.baseline.valid} / <span class="${g.counts.baseline.failed?'red':''}">${g.counts.baseline.failed}</span><div>本次新方法 ${g.counts.prerouted.valid} / <span class="${g.counts.prerouted.failed?'red':''}">${g.counts.prerouted.failed}</span></div></td><td>${g.exact_source} / ${g.semantic_rag}</td><td>${g.changed_evidence} 例</td><td>${c?`${c.corrected} / ${c.regressed} / ${c.net_cases>0?'+':''}${c.net_cases}例<div class="small">共同有效${c.common_valid} · ${c.delta_percentage_points_common?.toFixed(1)}个百分点</div>`:'<span class="muted">待独立评分</span>'}</td></tr>`}).join('');
let max=Math.max(1,...data.groups.flatMap(g=>['baseline','prerouted'].map(a=>g.counts[a].mean_total_seconds||0)));for(let [el,arm] of [['base-speed','baseline'],['new-speed','prerouted']])$(el).innerHTML=data.groups.map(g=>`<div class="speedrow"><span>${g.name} · Top${g.top_k}</span><b>${sec(g.counts[arm].mean_total_seconds)} <span class="small">n=${g.counts[arm].attempted}</span></b></div><div class="track"><i style="width:${(g.counts[arm].mean_total_seconds||0)/max*100}%"></i></div>`).join('');
if(!$('group').options.length)$('group').innerHTML=data.groups.map(g=>`<option value="${g.id}">${g.name} · Top${g.top_k}</option>`).join('');renderRows();$('updated').textContent='北京时间 '+new Date(data.server_time).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})+' · 5秒刷新';resize()}
function result(r){let l=labels[r.fitness]||({failed:'运行失败',running:'处理中',retrying:'格式或截断恢复中',pending:'排队中'})[r.status]||'排队中';return `<span class="${r.status==='failed'?'red':''}">${esc(l)}</span><div class="small ${r.matches_reference==null?'':r.matches_reference?'green':'red'}">${r.matches_reference==null?(r.fitness?'待评分':'—'):r.matches_reference?'与参考一致':'与参考不一致'}${r.status==='requires_review'?' · 条文待复核':''}</div>`}
function renderRows(){let g=data.groups.find(g=>g.id===$('group').value)||data.groups[0];if(!g)return;let f=$('filter').value,s=$('search').value.trim().toUpperCase();let rows=g.rows.filter(r=>r.case_id.includes(s)&&(f==='all'||f==='changed'&&r.same_evidence===false||f==='different'&&r.baseline.fitness&&r.prerouted.fitness&&r.baseline.fitness!==r.prerouted.fitness||f==='failed'&&[r.baseline.status,r.prerouted.status].includes('failed')));page=Math.min(page,Math.max(0,Math.ceil(rows.length/10)-1));$('rows').innerHTML=rows.slice(page*10,page*10+10).map(r=>`<tr><td><b>${r.case_id}</b><div class="small">参考：${labels[r.reference]||'尚未读取'}</div></td><td>${result(r.baseline)}</td><td>${result(r.prerouted)}</td><td>${({exact_source:'精确条文绑定',semantic_rag:'原 PageIndex 证据'})[r.evidence_mode]||'待前置处理'}<div class="small">${r.same_evidence===false?'证据已更换':r.same_evidence===true?'两组证据相同':''}</div></td><td>${r.baseline.fitness||r.baseline.status==='failed'?sec(r.baseline.total_seconds):'—'} / ${r.prerouted.fitness||r.prerouted.status==='failed'?sec(r.prerouted.total_seconds):'—'}</td><td><button data-cid="${r.case_id}">查看详情 ↗</button></td></tr>`).join('')||'<tr><td colspan="6" class="muted">暂无符合条件的病例</td></tr>';$('count').textContent=rows.length+'/100例';$('page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(rows.length/10));$('prev').disabled=page===0;$('next').disabled=(page+1)*10>=rows.length;resize()}
async function detail(cid){let g=data.groups.find(g=>g.id===$('group').value);$('detail-title').textContent=cid+' · '+g.name+' · Top'+g.top_k;$('detail-body').textContent='读取中…';$('detail').showModal();try{let r=await fetch(`/api/prerouting/case/${g.mid}/${g.top_k}/${cid}`,{cache:'no-store'});if(!r.ok)throw Error('记录读取失败');let d=await r.json(),note=d.baseline.payload?.nurse_note||d.prerouted.payload?.nurse_note||'';let h='<h3>完整病例原文</h3><pre>'+esc(note)+'</pre><h3>前置分流记录（不进入研判提示词）</h3><pre>'+esc(JSON.stringify(d.routing,null,2))+'</pre>';for(let [a,n]of [['baseline','历史对照（上次已完成）'],['prerouted','本次新方法（前置分流）']]){h+='<h3>'+n+'</h3><pre>'+esc(JSON.stringify({status:d[a].status,result:d[a].result,calls:d[a].attempts?.length,origin:a==='baseline'?'历史结果复用，本次未调用模型':'本次前置分流研判'},null,2))+'</pre>';for(let e of d[a].payload?.guideline_evidence||[])h+='<details><summary>#'+e.source_slot+' · '+esc(e.source_id)+' · PDF '+e.pdf_page+'</summary><pre>'+esc(e.source_text)+'</pre></details>'}h+='<details><summary>配对与耗时记录</summary><pre>'+esc(JSON.stringify(d.pair,null,2))+'</pre></details>';$('detail-body').innerHTML=h}catch(e){$('detail-body').textContent=e.message}}
async function update(){try{let r=await fetch('/api/prerouting',{cache:'no-store'});if(!r.ok)throw Error('状态暂不可用');data=await r.json();render();$('error').textContent=''}catch(e){$('error').textContent=e.message+'，5秒后重试'}}
$('group').onchange=$('filter').onchange=$('search').oninput=()=>{page=0;renderRows()};$('prev').onclick=()=>{page--;renderRows()};$('next').onclick=()=>{page++;renderRows()};$('rows').onclick=e=>{let cid=e.target.closest('button')?.dataset.cid;if(cid)detail(cid)};$('close').onclick=()=>$('detail').close();update();setInterval(update,5000);new ResizeObserver(resize).observe(document.body);
</script></body></html>'''
