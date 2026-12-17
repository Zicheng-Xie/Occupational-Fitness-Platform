"""Read-only progress for the Qwen3.6 accuracy campaign, separate from workers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_q36_accuracy_20261210"
M1 = ROOT / "outputs/experiments/aftd100_qwen36_top10_verified_facts_20261209"


def optional(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def scored(stage):
    return (
        optional(OUT / f"results_{stage}.json")
        if (OUT / f"{stage}_inference_complete.json").exists()
        else {}
    )


def snapshot():
    manifest = optional(OUT / "manifest.json")
    progress = optional(OUT / "progress.json")
    alive = None
    if isinstance(progress.get("pid"), int):
        try:
            os.kill(progress["pid"], 0)
            alive = True
        except ProcessLookupError:
            alive = False
        except PermissionError:
            pass
    if progress.get("status") == "running" and alive is False:
        progress = {**progress, "status": "worker_stopped"}
    old = optional(M1 / "results.json")
    old_rows = {r["case_id"]: r for r in old.get("rows", [])}
    results = {stage: scored(stage) for stage in ("a", "b")}
    scored_rows = {
        stage: {r["case_id"]: r for r in result.get("rows", [])}
        for stage, result in results.items()
    }
    rows, stages, active = [], {}, None
    for item in manifest.get("inputs", []):
        cid = item["case_id"]
        old_case = old_rows.get(cid, {})
        row = {
            "case_id": cid,
            "modules": item["modules"],
            "comparisons": item["arithmetic_comparisons"],
            "m1": old_case.get("prerouted", {}).get("fitness"),
        }
        # Old score labels stay hidden in the current per-case view until a new
        # complete candidate has been independently scored.
        reference = scored_rows["a"].get(cid, {}).get("reference")
        if reference:
            row["reference"] = reference
        for stage in ("a", "b"):
            folder = OUT / "records" / stage / cid
            final, judge, audit = [
                optional(folder / f"{name}.json") for name in ("final", "judgment", "audit")
            ]
            calls = len(judge.get("attempts", [])) + len(audit.get("attempts", []))
            row[stage] = {
                "status": final.get("status", judge.get("status", audit.get("status", "pending"))),
                "fitness": (final.get("result") or {}).get("fitness"),
                "terminal": bool(final),
                "calls": calls,
                "seconds": seconds(judge) + seconds(audit),
                "matches_reference": scored_rows[stage]
                .get(cid, {})
                .get(stage, {})
                .get("matches_reference"),
            }
            for phase, record in (("独立复核", audit), ("最终研判", judge)):
                if alive and record.get("status") == "running" and record.get("attempts"):
                    active = {
                        "case_id": cid,
                        "stage": stage,
                        "phase": phase,
                        "started_at": record["attempts"][-1].get("started_at"),
                    }
        rows.append(row)
    for stage in ("a", "b"):
        done = [r[stage] for r in rows if r[stage]["terminal"]]
        stages[stage] = {
            "completed": len(done),
            "valid": sum(r["fitness"] is not None for r in done),
            "failed": sum(r["status"] == "failed" for r in done),
            "requires_review": sum(r["status"] == "requires_review" for r in done),
            "calls": sum(r[stage]["calls"] for r in rows),
            "mean_seconds": mean(r["seconds"] for r in done) if done else None,
            "summary": results[stage].get("summary", {}).get(stage),
            "paired": results[stage].get("paired"),
            "goal_met": results[stage].get("goal_met"),
        }
    return {
        "progress": progress,
        "pid_alive": alive,
        "active_call": active,
        "stages": stages,
        "rows": rows,
        "baseline": old.get("summary", {}).get("prerouted"),
        "completion": optional(OUT / "campaign_complete.json"),
        "budget": optional(OUT / "budget.json"),
        "recovery": {
            key: value
            for key, value in optional(OUT / "recovery.json").items()
            if key
            in {"state", "at", "case_id", "preserved_cases", "unmeasured_calls", "timing_note"}
        },
        "comparisons": sum(i["arithmetic_comparisons"] for i in manifest.get("inputs", [])),
        "protocol": manifest.get("protocol"),
        "model": manifest.get("model"),
    }


def case_detail(cid):
    manifest = optional(OUT / "manifest.json")
    if cid not in {i["case_id"] for i in manifest.get("inputs", [])}:
        return {}
    item = {
        "input": optional(OUT / "inputs" / cid / "input.json"),
        "m1": optional(M1 / "records" / cid / "prerouted.json"),
    }
    for stage in ("a", "b"):
        folder = OUT / "records" / stage / cid
        item[stage] = {
            name: optional(folder / f"{name}.json") for name in ("judgment", "audit", "final")
        }
        item[stage]["scoring"] = next(
            (r for r in scored(stage).get("rows", []) if r["case_id"] == cid), None
        )
    return item


HTML = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qwen3.6 · 从83%继续提升</title><style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#20283b;background:#f6f7fb;font-size:14px}*{box-sizing:border-box}body{margin:0;padding:12px 0 30px}header{display:flex;justify-content:space-between;gap:20px;margin-bottom:22px}h1{font-size:29px;letter-spacing:-.6px;margin:6px 0 12px}h2{font-size:18px;margin:0 0 16px}p{line-height:1.7;color:#6f7b90}.eyebrow{font-size:11px;letter-spacing:1.3px;font-weight:650;color:#6560c8}.sub{font-size:12px;color:#7a859b;line-height:1.7}.status{align-self:start;white-space:nowrap;border-radius:18px;background:#ececfc;color:#5a57b8;padding:9px 14px;border:1px solid #dbdcf7}.notice{line-height:1.9;padding:17px 21px;background:#eaf4f1;border:1px solid #d2e7df;border-radius:13px;margin-bottom:20px;color:#386959}.ticker{color:#536aa2;margin-top:8px;font-size:13px}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:17px}.card,.panel{padding:22px;border:1px solid #e1e5ef;background:#fff;border-radius:15px;margin-bottom:22px;box-shadow:0 3px 14px #25315c03}.card.baseline{border-color:#cddfd7;background:#fcfffd}.score{font-size:38px;letter-spacing:-1.5px;font-weight:700;margin:19px 0 10px;font-variant-numeric:tabular-nums}.meta{font-size:12px;color:#758097;display:flex;gap:13px;flex-wrap:wrap;margin-top:12px}.track{height:5px;background:#eef0f6;border-radius:8px;overflow:hidden;margin:15px 0}.fill{height:100%;background:#6264d1}.toolbar{display:flex;gap:12px;align-items:center;margin:18px 0;flex-wrap:wrap}input,select,button{font:inherit;color:#52617d;border:1px solid #dbe1ed;border-radius:8px;background:white;padding:8px 11px}button{cursor:pointer}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap}th,td{padding:13px 12px;border-bottom:1px solid #ebedf3;text-align:left}th{font-size:12px;font-weight:550;color:#7c899f;background:#f8f9fc}td{font-size:13px}.yes{color:#20846e}.no{color:#bd555a}.undetermined{color:#a47e2c}.pending{color:#9aa3b2}.tag{background:#f0f1f8;border-radius:5px;padding:3px 6px;font-size:11px}.foot{font-size:12px;line-height:1.8;color:#7d879a;margin-top:15px}dialog{width:min(1150px,95vw);border:1px solid #dfe3ef;border-radius:16px;padding:24px;box-shadow:0 25px 100px #1c305a33}dialog::backdrop{background:#152a4a77}pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;font-size:12px;padding:16px;background:#f8f9fc;border-radius:10px}details{margin:16px 0}summary{cursor:pointer;color:#5a5cb6}.split{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media(max-width:800px){header{display:block}h1{font-size:25px}.status{display:inline-block;margin-top:16px}.cards,.split{grid-template-columns:1fr}.score{font-size:34px}}
</style><body><header><div><div class="eyebrow">QWEN3.6 ONLY · FULL100 ACCURACY STUDY</div><h1>从 83% 继续提升</h1><div class="sub">Qwen3.6 27B Q8 · 同一批100例 · 原 PageIndex＋RRF / Literal facets · Top10 完整原文</div></div><div id="status" class="status">正在连接…</div></header>
<div class="notice"><b>A：</b>精确算术辅助＋先判断条款触发与路径，再输出最终结论。<b>B：</b>在 A 的基础上，增加不看旧判断的独立证据复核；仅当 A 未达到预定提升标准时运行。<b>Qwen3.8 已取消。</b><br>参考答案不进入模型输入；每个候选全部100例结束后由独立进程评分。单例格式失败会重试并单列，不阻断其余病例。<div class="ticker" id="active"></div><div class="sub" id="recovery-note"></div></div>
<div id="cards" class="cards"></div><section class="panel"><h2>同病例：83% 基线与新方法逐例比较</h2><div class="sub">先完成整批再评分。旧方法保持原样，不按参考答案逐例混选新旧结果。</div><div class="toolbar"><input id="search" placeholder="检索病例编号"><label><input type="checkbox" id="changes"> 仅看与基线不同的结果</label><span class="sub" id="budget"></span></div><div class="scroll"><table><thead><tr><th>病例</th><th>83% 基线</th><th>A 新方法</th><th>B 独立复核</th><th>参考标签</th><th>状态</th><th>调用 / 耗时</th><th></th></tr></thead><tbody id="rows"></tbody></table></div><div class="foot">平均耗时按已结束病例统计，包含该候选的模型调用与重试；B 包含复核和最终研判两步。基线耗时为历史测量。算术结果只说明数值关系，不代替临床适用性或最终判别。输出预算变化与原文记录均保留供核对。</div></section>
<dialog id="detail"><button id="close" style="float:right">关闭</button><h2 id="case-title"></h2><div id="detail-body"></div></dialog><script>
let data={rows:[],stages:{a:{},b:{}}};const $=s=>document.querySelector(s),esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const labels={yes:'适任',no:'不适任',undetermined:'信息不足'},sec=x=>x==null?'—':x<60?x.toFixed(1)+' 秒':(x/60).toFixed(1)+' 分',pred=x=>`<span class="${x||'pending'}">${labels[x]||'—'}</span>`;
function ticker(){const a=data.active_call,p=data.progress||{};$('#active').textContent=a&&data.pid_alive?`工作进程存活 · ${a.stage.toUpperCase()} · ${a.case_id} · ${a.phase} · 当前调用已等待 ${sec(Math.max(0,(Date.now()-Date.parse(a.started_at))/1000))}，尚未返回`:(p.status==='worker_stopped'?'工作进程已停止；网页连接正常，需要检查队列。':p.status==='completed'?'已完成独立评分。':p.status==='scoring'?'全部100例推理已结束，正在独立评分。':'')}
function render(){let p=data.progress||{},stage=p.stage||'a',g=data.stages[stage]||{};const states={prepared:'已准备',running:'正在串行运行',scoring:'独立评分中',completed:'已达到预定改进标准',completed_no_improvement:'两方案已完成 · 未达预定改进标准',failed:'运行中断',paused:'已暂停',worker_stopped:'工作进程已停止',budget_exhausted:'达到运行预算',scoring_failed:'评分异常'};$('#status').textContent=(states[p.status]||p.status||'准备中')+' · '+stage.toUpperCase()+' · '+(g.completed||0)+'/100';let m=data.baseline||{};$('#cards').innerHTML=`<article class="card baseline"><h2>已完成的 M1 基线</h2><div class="sub">完整病例＋原Top10＋已校验事实</div><div class="score">${m.correct??83}%</div><div class="sub">${m.correct??83}/100 与参考一致 · 历史结果</div><div class="meta"><span>误放行 ${m.false_fit_reference_unfit??3} 例</span><span>平均 ${sec(m.mean_judge_seconds)}</span></div></article>`+['a','b'].map(s=>{let v=data.stages[s]||{},r=v.summary,done=v.completed||0;let idle=s==='b'&&data.completion?.goal_met&&data.completion?.selected==='a'?'A 已达目标，B 无需执行':s==='b'&&done===0?'A 未达目标才运行':'先完成100例后评分';return `<article class="card"><h2>${s.toUpperCase()} · ${s==='a'?'算术辅助与结论后置':'独立复核后研判'}</h2><div class="sub">${s==='a'?'先评估无条件路径，再判断条件路径':'不看旧判断，独立检查完整病例与证据'}</div><div class="score">${r?Math.round(r.accuracy_all*100)+'%':'待评分'}</div><div class="sub">${r?r.correct+'/100 · '+(r.correct-83>=0?'+':'')+(r.correct-83)+' 个百分点':idle}</div><div class="track"><div class="fill" style="width:${done}%"></div></div><div class="meta"><span>已结束 ${done}/100</span><span>失败 ${v.failed||0}</span><span>调用 ${v.calls||0}</span><span>平均 ${sec(v.mean_seconds)}</span></div>${r?`<p>纠正 ${v.paired.corrected} 例，变错 ${v.paired.regressed} 例；误放行 ${r.false_fit_reference_unfit} 例。</p>`:''}</article>`}).join('');$('#recovery-note').textContent=data.recovery?.preserved_cases?`恢复记录：已保留 ${data.recovery.preserved_cases} 例原始结果，仅补最后一例。${data.recovery.unmeasured_calls||0} 次中断调用的耗时未完整保存；均值统计已记录耗时。`:'';$('#budget').textContent=`累计实际调用 ${data.budget?.api_calls||0} 次 · ${data.comparisons||0} 项数值比较`;renderRows();ticker();height()}
function renderRows(){let q=$('#search').value.trim().toUpperCase(),changed=$('#changes').checked;$('#rows').innerHTML=data.rows.filter(r=>(!q||r.case_id.includes(q))&&(!changed||['a','b'].some(s=>r[s].fitness&&r[s].fitness!==r.m1))).map(r=>{let s=data.progress?.stage||'a',v=r[s];let state={pending:'排队',running:'调用中',completed:'已完成',requires_review:'已返回 · 校验提示',failed:'失败',retrying:'重试中'}[v.status]||v.status;return `<tr><td>${esc(r.case_id)}<br><span class="sub">${esc(r.modules.join(' / '))}</span></td><td>${pred(r.m1)}</td><td>${pred(r.a.fitness)}</td><td>${pred(r.b.fitness)}</td><td>${pred(r.reference)}</td><td><span class="tag">${esc(s.toUpperCase()+' · '+state)}</span></td><td>${v.calls} 次 / ${sec(v.seconds)}</td><td><button data-cid="${r.case_id}">查看原文与研判</button></td></tr>`}).join('');height()}
async function detail(cid){let d=await fetch('/api/q36-accuracy/case/'+cid).then(r=>r.json());$('#case-title').textContent=cid;const block=(t,x)=>`<details><summary>${t}</summary><pre>${esc(typeof x==='string'?x:JSON.stringify(x,null,2))}</pre></details>`;$('#detail-body').innerHTML=`<div class="split"><div><h2>83% 基线</h2><pre>${esc(JSON.stringify(d.m1.result,null,2))}</pre></div><div><h2>A 新方法</h2><pre>${esc(JSON.stringify(d.a.final.result||{status:d.a.judgment.status},null,2))}</pre></div></div>`+block('病例完整原文',d.input.nurse_note)+block('程序计算与逐条来源',d.input.arithmetic_support)+block('Top10 完整原文',d.input.guideline_evidence)+block('A 完整请求、尝试与原始响应',d.a.judgment)+block('B 独立复核记录',d.b.audit)+block('B 最终研判',d.b.judgment)+(d.a.scoring?block('A 独立事后评分',d.a.scoring):'')+(d.b.scoring?block('B 独立事后评分',d.b.scoring):'');let f=window.frameElement,el=$('#detail');el.style.position='fixed';el.style.margin='0 auto';el.style.top=Math.max(16,16-(f?.getBoundingClientRect().top||0))+'px';el.style.bottom='auto';el.style.maxHeight=((f?parent.innerHeight:innerHeight)-48)+'px';el.showModal()}
$('#rows').onclick=e=>{let b=e.target.closest('button[data-cid]');if(b)detail(b.dataset.cid)};$('#close').onclick=()=>$('#detail').close();['search','changes'].forEach(id=>$('#'+id).addEventListener('input',renderRows));function height(){parent.postMessage({type:'q36-accuracy-height',height:document.documentElement.scrollHeight,status:data.progress?.status},location.origin)}async function poll(){try{let r=await fetch('/api/q36-accuracy',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();render()}catch(e){$('#status').textContent='连接暂时中断 · 正在重试'}}poll();setInterval(poll,5000);setInterval(ticker,1000);new ResizeObserver(height).observe(document.body);
</script></body></html>"""
