"""Human-only Q35 screened D2 progress and post-run comparison, never model input."""
import json
import os
from pathlib import Path
from statistics import mean
from tools.aftd100_q36_repaired_dashboard import optional, seconds, HTML as EXISTING_HTML

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_q35_q4_direct_d2_20261213"
HISTORY = ROOT / "outputs/experiments/aftd100_qwen35_9b_q4_top10_paired_20261205"


def results():
    return optional(OUT / "results.json") if (OUT / "inference_complete.json").exists() else {}


def snapshot():
    manifest, progress = optional(OUT / "manifest.json"), optional(OUT / "progress.json")
    alive = None
    if progress.get("pid"):
        try:
            os.kill(progress["pid"], 0)
            alive = True
        except ProcessLookupError:
            alive = False
        except PermissionError:
            pass
    if progress.get("status") == "running" and alive is False:
        progress = {**progress, "status": "worker_stopped"}
    score = results()
    scored = {r["case_id"]: r for r in score.get("rows", [])}
    rows, active = [], None
    for item in manifest.get("inputs", []):
        cid = item["case_id"]
        prepared = optional(OUT / "inputs" / cid / "input.json")
        folder = OUT / "records" / cid
        final, audit, patch = [optional(folder / (n + ".json")) for n in ("final", "audit", "patch")]
        row = {"case_id": cid, "modules": item["modules"], "kept": item["kept"], "retrieved": item["retrieved"],
               "terminal": bool(final), "screened": prepared.get("alternate", {}).get("fitness"),
               "direct": prepared.get("incumbent", {}).get("fitness"), "d2": final.get("result", {}).get("fitness"),
               "proposed": patch.get("result", {}).get("review", {}).get("fitness"),
               "status": final.get("status", patch.get("status", audit.get("status", "pending"))),
               "seconds": seconds(audit) + seconds(patch),
               "calls": len(audit.get("attempts", [])) + len(patch.get("attempts", [])),
               "gate": final.get("gate", {}), "audit_failed": final.get("audit_failed", False),
               "patch_failed": final.get("patch_failed", False)}
        if cid in scored:
            row["reference"] = scored[cid]["reference"]
        rows.append(row)
        for phase, record in (("独立前提核验", audit), ("P/Q证据复核", patch)):
            if alive and record.get("status") == "running" and record.get("attempts"):
                active = {"case_id": cid, "phase": phase, "started_at": record["attempts"][-1]["started_at"]}
    done = [r for r in rows if r["terminal"]]
    return {"progress": progress, "active_call": active, "completed": len(done), "total": 100,
            "rows": rows, "accepted": sum(r["gate"].get("accepted", False) for r in done),
            "retained": sum(r["direct"] == r["d2"] for r in done),
            "audit_failed": sum(r["audit_failed"] for r in done), "patch_failed": sum(r["patch_failed"] for r in done),
            "mean_extra_seconds": mean(r["seconds"] for r in done) if done else None,
            "baseline": optional(HISTORY / "results.json").get("summary", {}).get("full_top10", {}),
            "results": {k: v for k, v in score.items() if k != "rows"}, "budget": optional(OUT / "budget.json")}


def case_detail(cid):
    if cid not in {i["case_id"] for i in optional(OUT / "manifest.json").get("inputs", [])}:
        return {}
    return {"input": optional(OUT / "inputs" / cid / "input.json"),
            **{n: optional(OUT / "records" / cid / (n + ".json")) for n in ("audit", "patch", "final")},
            "scoring": next((r for r in results().get("rows", []) if r["case_id"] == cid), None)}


STYLE = EXISTING_HTML.split("<style>", 1)[1].split("</style>", 1)[0]
HTML = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qwen3.5 9B Q4 · Top10直接研判＋D2</title><style>''' + STYLE + r'''</style><main>
<div class="toolbar"><div><h1>Qwen3.5 9B Q4 · Top10 直接研判＋D2</h1><div class="sub">同一批100例 · 完整原始Top10，不做条目筛选 · 新做独立核验与P/Q复核 · 一次只运行一个模型</div></div><span class="pill" id="state">连接中</span></div>
<div class="cards"><div class="card"><div class="sub">历史 · 直接研判</div><div class="value" id="baseline">—</div><div class="sub">本轮主要对照，历史结果复用</div></div><div class="card"><div class="sub">D2验证修复 · 直接研判链路</div><div class="value accent" id="accuracy">—</div><div class="sub" id="score-note">100例全部推理结束后独立评分</div></div><div class="card"><div class="sub">本次完成</div><div class="value" id="done">0 / 100</div><div class="sub" id="decision-count"></div></div><div class="card"><div class="sub">每例平均新增核验耗时</div><div class="value" id="speed">—</div><div class="sub">新做核验＋复核＋重试；历史判断耗时另计</div></div></div>
<section class="panel"><div class="toolbar"><h2>实时进度</h2><span class="sub" id="budget"></span></div><div class="track"><div class="fill" id="bar"></div></div><div class="call" id="active"></div><p class="sub" id="errors"></p><p class="note sub">本轮是历史直接研判做的D2：病例与完整原始Top10全文、顺序不变，不做证据筛选。历史直接判断作为原判，历史筛选后判断仅作为同模型的另一份待复核提案；两者按P/Q交错呈现。D2重新独立核验与复核，验证失败保留历史直接结论。与之前筛选后D2分别保存、分别评分。参考答案及既有评分报告禁止被推理进程读取；参考标签仅由全部完成后的独立评分进程使用。</p><div class="pairs" id="pairing"></div></section>
<section class="panel"><div class="toolbar"><h2>逐例对照</h2><div><input id="search" placeholder="搜索病例编号"> <label class="sub"><input id="changes" type="checkbox">只看改判</label></div></div><div class="scroll"><table><thead><tr><th>病例 / 病种</th><th>使用 / 检索</th><th>历史直接</th><th>历史筛选</th><th>D2最终</th><th>参考标签</th><th>状态</th><th>新增耗时</th><th></th></tr></thead><tbody id="rows"></tbody></table></div></section><section id="detail" class="panel" hidden></section></main>
<script>let data={rows:[]};const $=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),labels={yes:'适任',no:'不适任',undetermined:'信息不足'},pred=x=>`<span class="${esc(x)}">${labels[x]||'—'}</span>`,sec=x=>x==null?'—':x>=60?`${Math.floor(x/60)}分${(x%60).toFixed(1)}秒`:`${x.toFixed(1)}秒`;
const states={prepared:'已准备',running:'严格串行 · 运行中',paused:'已暂停',scoring:'独立评分中',completed:'本轮已完成',stopped:'进程已停止',worker_stopped:'进程已停止',budget_exhausted:'达到运行预算'};
function tick(){let a=data.active_call;$('#active').textContent=a?`${a.case_id} · ${a.phase} · 当前调用已等待 ${sec(Math.max(0,(Date.now()-Date.parse(a.started_at))/1000))}`:data.progress?.case_id||'等待启动';}
function render(){let r=data.results||{},s=r.summary?.d2;$('#state').textContent=states[data.progress?.status]||'等待准备';$('#baseline').textContent=data.baseline?.correct==null?'—':data.baseline.correct+'%';$('#accuracy').textContent=s?s.correct+'%':'—';$('#score-note').textContent=s?`${s.correct}/100 与参考标签一致`:'全部处理结束后独立评分';$('#done').textContent=`${data.completed}/100`;$('#decision-count').textContent=`类别不变 ${data.retained} · 类别改变 ${data.accepted}`;$('#speed').textContent=sec(data.mean_extra_seconds);$('#budget').textContent=`新调用 ${data.budget?.api_calls||0} / 400`;$('#bar').style.width=data.completed+'%';$('#errors').textContent=`独立核验失败 ${data.audit_failed} · 复核失败 ${data.patch_failed}；失败阶段保留原判并单列。`;
$('#pairing').innerHTML=r.paired?['direct','screened'].map(k=>{let p=r.paired[k];return `<div><b>相对历史${k==='screened'?'筛选后研判':'直接研判'}</b><br>改对 ${p.corrected} · 改错 ${p.regressed} · 类别不变 ${p.same}<br>净变化 ${p.net>0?'+':''}${p.net}例</div>`}).join(''):'';renderRows();tick();height();}
function renderRows(){let q=$('#search').value.trim().toUpperCase(),only=$('#changes').checked;$('#rows').innerHTML=data.rows.filter(r=>(!q||r.case_id.includes(q))&&(!only||r.gate.accepted)).map(r=>`<tr><td>${esc(r.case_id)}<br><span class="sub">${esc(r.modules.join(' / '))}</span></td><td>${r.kept} / ${r.retrieved}</td><td>${pred(r.direct)}</td><td>${pred(r.screened)}</td><td>${pred(r.d2)}</td><td>${pred(r.reference)}</td><td>${esc({retained:'保留原判',corrected:'采用改判',running:'调用中',retrying:'验证修复',pending:'排队',completed:'处理中',failed:'阶段失败'}[r.status]||r.status)}</td><td>${sec(r.seconds)}<br><span class="sub">${r.calls}次调用</span></td><td><button data-cid="${r.case_id}">查看依据</button></td></tr>`).join('');height();}
async function detail(cid){let d=await fetch('/api/q35-direct-d2/case/'+cid).then(r=>r.json()),box=$('#detail');const block=(t,x)=>`<details><summary>${t}</summary><pre>${esc(typeof x==='string'?x:JSON.stringify(x,null,2))}</pre></details>`;box.hidden=false;box.innerHTML=`<h2>${esc(cid)} · 原文和依据</h2>`+block('病例完整原文',d.input.payload.nurse_note)+block('完整原始Top10证据全文',d.input.payload.guideline_evidence)+block('同模型历史提案', {direct:d.input.incumbent,screened:d.input.alternate})+block('独立核验：全部请求与响应',d.audit)+block('P/Q复核：全部请求与响应',d.patch)+block('D2最终',d.final)+(d.scoring?block('独立事后评分',d.scoring):'');height();box.scrollIntoView({behavior:'smooth',block:'start'});}
$('#rows').onclick=e=>{let b=e.target.closest('button[data-cid]');if(b)detail(b.dataset.cid)};['search','changes'].forEach(id=>$('#'+id).addEventListener('input',renderRows));function height(){parent.postMessage({type:'q35-direct-d2-height',height:document.documentElement.scrollHeight,status:data.progress?.status},location.origin)}async function poll(){try{let r=await fetch('/api/q35-direct-d2',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();render()}catch(e){$('#state').textContent='连接暂时中断 · 正在重试'}}poll();setInterval(poll,5000);setInterval(tick,1000);new ResizeObserver(height).observe(document.body);
</script></html>'''
