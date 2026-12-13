"""Read-only human dashboard, deliberately outside the model input pipeline."""
import json
import os
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_q36_correction_d2"


def optional(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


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
            alive = None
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
        wall, calls = seconds(audit) + seconds(patch), len(audit.get("attempts", [])) + len(patch.get("attempts", []))
        row = {"case_id": cid, "modules": item["modules"], "terminal": bool(final),
               "m1": prepared.get("alternate", {}).get("fitness"),
               "a": prepared.get("incumbent", {}).get("fitness"),
               "c": final.get("result", {}).get("fitness"),
               "proposed": patch.get("result", {}).get("review", {}).get("fitness"),
               "status": final.get("status", patch.get("status", audit.get("status", "pending"))),
               "seconds": wall, "calls": calls, "gate": final.get("gate", {}),
               "audit_failed": final.get("audit_failed", False), "patch_failed": final.get("patch_failed", False)}
        if cid in scored:
            row["reference"] = scored[cid]["reference"]
            row["matches_reference"] = scored[cid]["d"]["matches_reference"]
        rows.append(row)
        for phase, record in (("独立前提核验", audit), ("局部改判", patch)):
            if alive and record.get("status") == "running" and record.get("attempts"):
                active = {"case_id": cid, "phase": phase, "started_at": record["attempts"][-1]["started_at"]}
    done = [r for r in rows if r["terminal"]]
    return {"progress": progress, "pid_alive": alive, "active_call": active,
            "completed": len(done), "total": 100, "rows": rows,
            "accepted": sum(r["gate"].get("accepted", False) for r in done),
            "retained": sum(r["status"] == "retained" for r in done),
            "audit_failed": sum(r["audit_failed"] for r in done),
            "patch_failed": sum(r["patch_failed"] for r in done),
            "mean_extra_seconds": mean(r["seconds"] for r in done) if done else None,
            "results": {k: v for k, v in score.items() if k != "rows"},
            "budget": optional(OUT / "budget.json")}


def case_detail(cid):
    if cid not in {i["case_id"] for i in optional(OUT / "manifest.json").get("inputs", [])}:
        return {}
    return {"input": optional(OUT / "inputs" / cid / "input.json"),
            **{n: optional(OUT / "records" / cid / (n + ".json")) for n in ("audit", "patch", "final")},
            "scoring": next((r for r in results().get("rows", []) if r["case_id"] == cid), None)}


HTML = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qwen3.6 · 核验与局部改判</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#202736;font:15px/1.65 system-ui,-apple-system,"PingFang SC",sans-serif}main{padding:30px 12px}h1{font-size:29px;letter-spacing:-.6px;margin:0}h2{font-size:19px;margin:0 0 12px}.sub{color:#738097;font-size:13px}.eyebrow{color:#5965ce;font-size:12px;letter-spacing:2px;font-weight:700}.head{display:flex;justify-content:space-between;gap:20px;align-items:center;margin-bottom:22px}.pill{padding:7px 14px;border-radius:30px;background:#edf0ff;color:#4d5bbb;font-size:13px}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:20px 0}.card,.panel{background:white;border:1px solid #e4e7f0;border-radius:16px;padding:21px}.value{font-size:32px;font-weight:750;letter-spacing:-1px}.accent{color:#5865d6}.green{color:#168576}.orange{color:#ab6d35}.panel{margin-bottom:18px}.track{height:7px;background:#eceff8;border-radius:10px;overflow:hidden;margin:13px 0}.fill{height:100%;background:#6270dc;transition:width .4s}input{border:1px solid #dce1ed;padding:9px 12px;border-radius:8px;background:white;color:inherit}button{border:1px solid #dbe0ec;border-radius:8px;padding:7px 10px;color:#5362c6;background:white;cursor:pointer}.toolbar{display:flex;gap:20px;justify-content:space-between;align-items:center}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th{text-align:left;font-size:12px;color:#7d8799;background:#fafbfe;font-weight:600}th,td{padding:13px 12px;border-bottom:1px solid #edf0f6}.yes{color:#168576}.no{color:#b45c54}.undetermined{color:#a77737}.call{color:#5362c6;font-weight:600}.note{border-left:3px solid #6875db;padding-left:14px}pre{white-space:pre-wrap;word-break:break-word;background:#f6f8fc;border-radius:9px;padding:16px;font-size:12px;max-height:620px;overflow:auto}details{margin:13px 0}summary{cursor:pointer;font-weight:600}.pairs{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}#detail{scroll-margin-top:20px}@media(max-width:750px){.cards{grid-template-columns:repeat(2,1fr)}.head,.toolbar{display:block}.pairs{grid-template-columns:1fr}h1{font-size:24px}}</style>
<main><div class="head"><div><div class="eyebrow">EXPERIMENT D2 · QWEN3.6 27B Q8</div><h1>D2验证修复 · 直接研判链路（完整Top10）</h1><div class="sub">源自历史直接研判，经M1/A优化；未筛除证据条目 · 同一批100例 · 原PageIndex＋RRF / Literal facets · Exact Top10 · 单模型串行 · 复用已保存原始响应，验证仍失败才调用模型</div></div><span class="pill" id="state">连接中</span></div>
<div class="cards"><div class="card"><div class="sub">A · 当前主要对照</div><div class="value">84<span class="sub">%</span></div><div class="sub">复用历史100例结果</div></div><div class="card"><div class="sub">D2 · 直接研判链路验证修复后</div><div class="value accent" id="accuracy">—</div><div class="sub" id="score-note">全部处理结束后独立评分</div></div><div class="card"><div class="sub">本次处理完成</div><div class="value" id="done">0 / 100</div><div class="sub" id="decision-count">保留原判0 · 采用改判0</div></div><div class="card"><div class="sub">每例平均新增处理耗时</div><div class="value" id="speed">—</div><div class="sub">D2新增调用＋重试；旧D已用12小时另计，不清零</div></div></div>
<section class="panel"><div class="toolbar"><h2>实时进度</h2><span class="sub" id="budget"></span></div><div class="track"><div class="fill" id="bar" style="width:0"></div></div><div class="call" id="active">等待状态</div><div class="sub" id="errors"></div><p class="note sub">每例先独立核验，再平等比较M1与A。程序从模块结论统一生成类别和检查字段；验证不通过时允许一次针对性修复，仍失败则保留A。参考答案由独立评分进程在100例全部处理结束后读取，不进入模型请求。核验失败和保留历史有效结论分别统计。</p><div class="pairs" id="pairing"></div></section>
<section class="panel"><div class="toolbar"><h2>逐例对照与改判依据</h2><div><input id="search" placeholder="搜索病例编号"> <label class="sub"><input id="changes" type="checkbox"> 只看采用改判</label></div></div><div class="scroll"><table><thead><tr><th>病例 / 病种</th><th>M1历史</th><th>A原判</th><th>候选提案</th><th>D2最终</th><th>参考标签</th><th>处理状态</th><th>新增耗时</th><th></th></tr></thead><tbody id="rows"></tbody></table></div></section><section id="detail" class="panel" hidden></section></main>
<script>let data={rows:[]};const $=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),labels={yes:'适任',no:'不适任',undetermined:'信息不足'},pred=x=>`<span class="${esc(x)}">${labels[x]||'—'}</span>`,sec=x=>x==null?'—':x>=60?`${Math.floor(x/60)}分${(x%60).toFixed(1)}秒`:`${x.toFixed(1)}秒`;
function tick(){const a=data.active_call;$('#active').textContent=a?`${a.case_id} · ${a.phase} · 本次调用已等待 ${sec(Math.max(0,(Date.now()-Date.parse(a.started_at))/1000))}`:data.progress?.case_id?`${data.progress.case_id} · ${data.progress.phase||''}`:'尚未开始调用';}
function render(){let r=data.results||{},states={prepared:'已准备',running:'严格串行 · 运行中',paused:'已暂停',scoring:'独立评分中',completed:'本轮已完成',stopped:'进程已停止',worker_stopped:'进程已停止',budget_exhausted:'达到运行预算'};$('#state').textContent=states[data.progress?.status]||'等待准备';$('#done').textContent=`${data.completed} / 100`;$('#bar').style.width=data.completed+'%';$('#decision-count').textContent=`保留原判 ${data.retained} · 采用改判 ${data.accepted}`;$('#speed').textContent=sec(data.mean_extra_seconds);$('#accuracy').textContent=r.summary?`${Math.round(r.summary.d.accuracy_all*100)}%`:'—';$('#score-note').textContent=r.summary?`${r.summary.d.correct}/100 与参考标签一致`:'全部处理结束后独立评分';$('#budget').textContent=`累计API调用 ${data.budget?.api_calls||0} / 605`;$('#errors').textContent=`核验失败 ${data.audit_failed} · 改判失败 ${data.patch_failed}（均保留A并单列）`;$('#pairing').innerHTML=r.paired?['a','m1'].map(a=>{let p=r.paired[a];return `<div><b>相对 ${a==='a'?'84% A':'83% M1'}</b><br>纠正 ${p.corrected} · 变错 ${p.regressed} · 原正确保留率 ${(p.retention_of_original_correct*100).toFixed(1)}%</div>`}).join('')+`<div class="sub">历史A平均 ${sec(r.mean_a_historical_seconds)}；加本次新增后的已记录总耗时平均 ${sec(r.mean_combined_recorded_seconds)}。历史中断调用耗时可能不完整。</div>`:'';renderRows();tick();height();}
function renderRows(){let q=$('#search').value.trim().toUpperCase(),only=$('#changes').checked;$('#rows').innerHTML=data.rows.filter(r=>(!q||r.case_id.includes(q))&&(!only||r.gate.accepted)).map(r=>`<tr><td>${esc(r.case_id)}<br><span class="sub">${esc(r.modules.join(' / '))}</span></td><td>${pred(r.m1)}</td><td>${pred(r.a)}</td><td>${pred(r.proposed)}</td><td>${pred(r.c)}</td><td>${pred(r.reference)}</td><td>${esc({retained:'保留原判',corrected:'采用改判',running:'调用中',retrying:'格式重试',pending:'排队',completed:'处理中',failed:'本阶段失败'}[r.status]||r.status)}</td><td>${sec(r.seconds)}<br><span class="sub">${r.calls}次调用</span></td><td><button data-cid="${r.case_id}">查看依据</button></td></tr>`).join('');height();}
async function detail(cid){let d=await fetch('/api/q36-repaired/case/'+cid).then(r=>r.json()),box=$('#detail');const block=(t,x)=>`<details><summary>${t}</summary><pre>${esc(typeof x==='string'?x:JSON.stringify(x,null,2))}</pre></details>`;box.hidden=false;box.innerHTML=`<h2>${esc(cid)} · 判定与出处</h2><div class="pairs"><div><b>A原判</b><pre>${esc(JSON.stringify(d.input.incumbent,null,2))}</pre></div><div><b>D2最终 / 保留或改判理由</b><pre>${esc(JSON.stringify(d.final,null,2))}</pre></div></div>`+block('病例完整原文',d.input.payload.nurse_note)+block('Top10完整原文',d.input.payload.guideline_evidence)+block('独立核验与全部请求响应',d.audit)+block('局部改判与全部请求响应',d.patch)+(d.scoring?block('独立事后评分',d.scoring):'');height();box.scrollIntoView({behavior:'smooth',block:'start'});}
$('#rows').onclick=e=>{let b=e.target.closest('button[data-cid]');if(b)detail(b.dataset.cid)};['search','changes'].forEach(id=>$('#'+id).addEventListener('input',renderRows));function height(){parent.postMessage({type:'q36-repaired-height',height:document.documentElement.scrollHeight,status:data.progress?.status},location.origin)}async function poll(){try{let r=await fetch('/api/q36-repaired',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();render()}catch(e){$('#state').textContent='连接暂时中断 · 正在重试'}}poll();setInterval(poll,5000);setInterval(tick,1000);new ResizeObserver(height).observe(document.body);
</script></html>'''
