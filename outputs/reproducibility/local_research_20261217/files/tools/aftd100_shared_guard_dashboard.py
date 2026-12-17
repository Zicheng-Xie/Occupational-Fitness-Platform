"""Read-only shared-guard monitor; never opens original reference labels."""

import json
import os
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/experiments/aftd100_shared_guard_20261209"


def optional(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def seconds(record):
    return sum(a.get("seconds", 0) for a in record.get("attempts", []))


def scores():
    return optional(OUT / "results.json") if (OUT / "inference_complete.json").exists() else {}


def snapshot():
    manifest, result = optional(OUT / "manifest.json"), scores()
    progress = optional(OUT / "progress.json")
    pid_alive = None
    if isinstance(progress.get("pid"), int):
        try:
            os.kill(progress["pid"], 0)
            pid_alive = True
        except ProcessLookupError:
            pid_alive = False
        except PermissionError:
            pass
    if progress.get("status") == "running" and pid_alive is False:
        progress = {**progress, "recorded_status": "running", "status": "worker_stopped"}
    failure = optional(OUT / "pilot_failure.json")
    if failure.get("model") in {m["id"] for m in manifest.get("models", [])} and failure.get(
        "case_id"
    ) in {i["case_id"] for i in manifest.get("inputs", [])}:
        final = optional(OUT / "records" / failure["model"] / failure["case_id"] / "final.json")
        failure = {
            **failure,
            "violations": (final.get("constraint_checks") or {}).get("violations", []),
        }
    labels = {(r["model"], r["case_id"]): r for r in result.get("rows", [])}
    groups = []
    for m in manifest.get("models", []):
        rows = []
        for item in manifest.get("inputs", []):
            cid = item["case_id"]
            folder = OUT / "records" / m["id"] / cid
            initial, final = optional(folder / "initial.json"), optional(folder / "final.json")
            correction = optional(folder / "correction.json")
            checks = optional(folder / "initial_checks.json") or {}
            row = {
                "case_id": cid,
                "modules": item["modules"],
                "fact_count": item["fact_count"],
                "contract_count": item["contract_count"],
                "evidence_gap_count": item["evidence_gap_count"],
                "status": final.get("status", initial.get("status", "pending")),
                "c1": (initial.get("result") or {}).get("fitness"),
                "c2": (final.get("result") or {}).get("fitness"),
                "correction": final.get("correction_requested", bool(correction)),
                "initial_violations": len(checks.get("violations", [])),
                "final_violations": len(
                    (final.get("constraint_checks") or {}).get("violations", [])
                ),
                "unchecked": len((final.get("constraint_checks") or checks).get("warnings", [])),
                "calls": len(initial.get("attempts", [])) + len(correction.get("attempts", [])),
                "seconds": seconds(initial) + seconds(correction),
                "initial_seconds": seconds(initial),
                "terminal": bool(final),
            }
            if (m["id"], cid) in labels:
                row["scoring"] = labels[(m["id"], cid)]
            rows.append(row)
        done = [r for r in rows if r["terminal"]]
        groups.append(
            {
                **m,
                "rows": rows,
                "completed": len(done),
                "failed": sum(r["status"] == "failed" for r in done),
                "requires_review": sum(r["status"] == "requires_review" for r in done),
                "correction_cases": sum(r["correction"] for r in rows),
                "calls": sum(r["calls"] for r in rows),
                "mean_seconds": mean(r["seconds"] for r in done) if done else None,
                "mean_initial_seconds": mean(r["initial_seconds"] for r in done) if done else None,
                "summary": result.get("summary", {}).get(m["id"]),
            }
        )
    return {
        "progress": progress,
        "worker_pid_alive": pid_alive,
        "pilot_failure": failure,
        "protocol": manifest.get("protocol"),
        "diagnostic_archive": optional(OUT / "diagnostic_archive.json"),
        "pilot_gate": optional(OUT / "pilot_gate.json"),
        "groups": groups,
        "scored": bool(result),
        "completed": sum(g["completed"] for g in groups),
        "facts": sum(i["fact_count"] for i in manifest.get("inputs", [])),
        "common_improvement_gate": result.get("common_improvement_gate"),
    }


def case_detail(mid, cid):
    folder = OUT / "records" / mid / cid
    detail = {
        name: optional(folder / f"{name}.json")
        for name in ("initial", "initial_checks", "correction", "final")
    }
    detail["input"] = optional(OUT / "inputs" / cid / "payload.json")
    detail["facts"] = optional(OUT / "inputs" / cid / "facts.json")
    detail["scoring"] = next(
        (r for r in scores().get("rows", []) if r["model"] == mid and r["case_id"] == cid), None
    )
    return detail


HTML = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>共享事实与定向纠错 · 双模型实验</title><style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#20283b;background:#f6f7fb;font-size:14px}*{box-sizing:border-box}body{margin:0;padding:12px 0 28px}h1{font-size:29px;letter-spacing:-.7px;margin:0 0 12px}h2{font-size:19px;margin:0 0 14px}p{color:#69758b;line-height:1.7}header{display:flex;align-items:start;justify-content:space-between;gap:24px;margin-bottom:22px}.eyebrow{color:#6260cc;font-weight:650;font-size:12px;letter-spacing:1px;margin-bottom:9px}.status{border:1px solid #deddf8;background:#eeedff;color:#5655b8;padding:9px 14px;border-radius:20px;white-space:nowrap}.note{background:#eaf4f2;border:1px solid #cfe5df;border-radius:13px;padding:16px 20px;line-height:1.8;color:#3f6a60;margin-bottom:22px}.cards{display:grid;grid-template-columns:1fr 1fr;gap:18px}.card,.panel{background:white;border:1px solid #e0e4ef;border-radius:16px;padding:22px;margin-bottom:22px;box-shadow:0 3px 14px #25315c04}.sub{color:#788399;font-size:12px}.metrics{display:flex;gap:28px;margin:20px 0}.num{font-size:28px;font-weight:700;font-variant-numeric:tabular-nums}.track{height:6px;background:#edeff6;border-radius:8px;overflow:hidden;margin:16px 0}.fill{height:100%;background:#6264d3}.stats{display:flex;gap:16px;flex-wrap:wrap;color:#667389;font-size:12px}.toolbar{display:flex;gap:12px;margin:18px 0;align-items:center}input,select,button{font:inherit;border:1px solid #dce1ec;background:#fff;border-radius:8px;padding:8px 11px;color:#485677}input{min-width:200px}button{cursor:pointer}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th{background:#f8f9fc;color:#8390a5;font-size:12px;font-weight:550;text-align:left}th,td{padding:13px 12px;border-bottom:1px solid #ecedf4}td{font-size:13px}.yes{color:#17856e}.no{color:#be5356}.undetermined{color:#a77e2a}.pending{color:#929bab}.tag{background:#f0f1fa;border-radius:5px;padding:3px 7px;font-size:11px}dialog{width:min(1100px,95vw);max-height:88vh;border:1px solid #dce2ef;border-radius:18px;padding:25px;box-shadow:0 24px 100px #172c5c30}dialog::backdrop{background:#18233380}pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;background:#f7f8fc;padding:16px;border-radius:10px;font-size:12px}details{margin:15px 0}summary{cursor:pointer;color:#5657b4}.split{display:grid;grid-template-columns:1fr 1fr;gap:18px}.foot{font-size:12px;color:#7e889b;margin-top:15px}@media(max-width:800px){.cards,.split{grid-template-columns:1fr}header{display:block}.status{display:inline-block}.toolbar{flex-wrap:wrap}.metrics{gap:18px}h1{font-size:25px}.metrics{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.metrics>div:last-child{grid-column:1 / -1}.num{font-size:23px}}
</style><body><header><div><div class="eyebrow">CONTROLLED ABLATION · TOP10</div><h1>共享事实 · 条件校验 · 一次定向纠错</h1><div class="sub">同一批 100 例 × 2 个模型 · 完整原文与检索顺序冻结 · 每次仅运行一个模型</div></div><div id="status" class="status">正在连接…</div></header>
<div class="note"><b>C1 初判：</b>两模型接收同一份来源绑定事实与结构化条件检查。<b>C2 纠错后：</b>复用 C1，仅在程序发现具体矛盾时追加一次纠错。未覆盖的语义单列为待复核，不等同于验证通过。参考答案仅在两模型全部推理结束后的独立评分中读取。<div id="stage"></div></div>
<div id="cards" class="cards"></div><section class="panel"><h2>逐例配对与处理耗时</h2><div class="sub">每例最多 1 次初判＋1 次逻辑纠错；格式/传输重试计入实际 API 调用数。平均耗时含失败与重试，历史抽取耗时另计。</div><div class="toolbar"><select id="model"><option value="all">全部模型</option><option value="q36_q8">Qwen3.6 27B Q8</option><option value="q38_q4">Qwen3.8 27B Q4</option></select><input id="search" placeholder="检索病例编号"><label><input id="flagged" type="checkbox" style="min-width:0"> 仅看纠错／待复核</label></div><div class="scroll"><table><thead><tr><th>病例 / 模型</th><th>进度</th><th>C1 初判</th><th>C2 最终提议</th><th>参考标签</th><th>矛盾 初 / 末</th><th>语义待复核</th><th>调用 / 耗时</th><th></th></tr></thead><tbody id="rows"></tbody></table></div><div class="foot">16 例预检只检查流程、绑定及矛盾修复，不读取参考答案、不按答题分数调参。预检未通过时，全量任务保留在队列中。</div></section>
<dialog id="detail"><button id="close" style="float:right">关闭</button><h2 id="case-title"></h2><div id="detail-body"></div></dialog>
<script>
let data={groups:[]};const $=s=>document.querySelector(s), esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const names={q36_q8:'Qwen3.6 27B Q8',q38_q4:'Qwen3.8 27B Q4'},labels={yes:'适任',no:'不适任',undetermined:'信息不足'};const sec=x=>x==null?'—':x<60?x.toFixed(1)+' 秒':(x/60).toFixed(1)+' 分';const pred=x=>`<span class="${x||'pending'}">${labels[x]||'—'}</span>`;
function render(){let p=data.progress||{};$('#status').textContent=({superseded:'旧预检已停止',prepared:'已准备',running:'串行运行中',completed:'全部完成',paused:'已暂停',pilot_requires_review:'预检待复核',failed:'运行中断',worker_stopped:'工作进程已停止',scoring:'独立评分中'}[p.status]||p.status||'等待准备')+' · '+(data.completed||0)+'/200 项病例任务';$('#stage').textContent=p.model?`当前：${names[p.model]} · ${p.stage==='pilot'?'16 例机制预检':'100 例全量'} · ${p.case_id||''}`:'';
if(p.status==='superseded'){$('#stage').textContent='此处保留旧预检诊断记录。Qwen3.8已取消；当前实验请查看页面顶部「Qwen3.6：从83%继续提升」。'}else if(p.status==='pilot_requires_review'&&data.pilot_failure?.case_id){const f=data.pilot_failure;$('#stage').textContent=`预检主动停止：${names[f.model]||f.model} · ${f.case_id} · 一次纠错后仍有 ${f.violations?.length||0} 项未通过的检查。详情见下方逐例记录；后续模型保持排队。`}else if(p.status==='worker_stopped'){$('#stage').textContent='已确认工作进程不在运行；页面仍连接正常，队列需要检查。'}
$('#cards').innerHTML=data.groups.map(g=>{let s=g.summary;return `<div class="card"><h2>${names[g.id]}</h2><div class="sub">相同共享事实 · ${data.facts||0} 条观察 · Top10 完整原文</div><div class="metrics"><div><div class="num">${s?Math.round(s.c1.accuracy_all*100)+'%':'待评分'}</div><div class="sub">C1 初判 · 分母 100</div></div><div><div class="num">${s?Math.round(s.c2.accuracy_all*100)+'%':'待评分'}</div><div class="sub">C2 纠错后 · 分母 100</div></div><div><div class="num">${sec(g.mean_seconds)}</div><div class="sub">已结束病例平均 API 耗时</div></div></div><div class="track"><div class="fill" style="width:${g.completed}%"></div></div><div class="stats"><span>已完成 ${g.completed}/100</span><span>C1 平均 ${sec(g.mean_initial_seconds)}</span><span>C2 平均 ${sec(g.mean_seconds)}</span><span>实际调用 ${g.calls}</span><span>纠错 ${g.correction_cases} 例</span><span>失败 ${g.failed}</span><span>硬矛盾待复核 ${g.requires_review}</span></div>${s?`<p>历史 M1：${s.historical_m1.correct}/100（历史结果与历史耗时）；C2 相对 C1 纠正 ${s.paired_c1_c2.corrected} 例，变错 ${s.paired_c1_c2.regressed} 例。参考不适任却判适任：${s.c1.false_fit_reference_unfit} → ${s.c2.false_fit_reference_unfit} 例。</p>`:''}</div>`}).join('');renderRows();height()}
function renderRows(){let model=$('#model').value,q=$('#search').value.trim().toUpperCase(),flag=$('#flagged').checked;$('#rows').innerHTML=data.groups.filter(g=>model==='all'||model===g.id).flatMap(g=>g.rows.filter(r=>(!q||r.case_id.includes(q))&&(!flag||r.correction||r.final_violations||r.unchecked)).map(r=>`<tr><td>${esc(r.case_id)}<br><span class="sub">${names[g.id]}</span></td><td><span class="tag">${esc({completed:'已结束',requires_review:'硬矛盾待复核',pending:data.progress?.status==='superseded'?'历史未运行':'排队',running:'运行中',failed:'失败',retrying:'重试中'}[r.status]||r.status)}</span></td><td>${pred(r.c1)}</td><td>${pred(r.c2)}</td><td>${pred(r.scoring?.reference)}</td><td>${r.initial_violations} / ${r.terminal?r.final_violations:'—'}</td><td>${r.unchecked}</td><td>${r.calls} 次 / ${sec(r.seconds)}</td><td><button data-mid="${g.id}" data-cid="${r.case_id}">查看证据与记录</button></td></tr>`)).join('');height()}
async function detail(mid,cid){let r=await fetch(`/api/shared-guard/case/${mid}/${cid}`),d=await r.json();$('#case-title').textContent=cid+' · '+names[mid];const block=(title,obj)=>`<details><summary>${title}</summary><pre>${esc(typeof obj==='string'?obj:JSON.stringify(obj,null,2))}</pre></details>`;$('#detail-body').innerHTML=`<div class="split"><div><h2>C1 初判</h2><pre>${esc(JSON.stringify(d.initial.result||{status:d.initial.status},null,2))}</pre></div><div><h2>C2 最终提议</h2><pre>${esc(JSON.stringify(d.final.result||{status:d.final.status},null,2))}</pre></div></div>`+block('程序发现的矛盾与未覆盖语义',d.initial_checks)+block('最终校验记录',d.final.constraint_checks)+block('病例完整原文',d.input.nurse_note)+block('共享事实与逐条来源',d.facts)+block('Top10 完整证据及条件绑定',d.input.guideline_evidence)+block('完整初判调用与原始输出',d.initial)+block('完整纠错调用与原始输出',d.correction)+(d.scoring?block('独立事后评分',d.scoring):'');const dialog=$('#detail'),frame=window.frameElement;dialog.style.position='fixed';dialog.style.margin='0 auto';dialog.style.bottom='auto';dialog.style.top=Math.max(16,16-(frame?.getBoundingClientRect().top||0))+'px';dialog.style.maxHeight=((frame?parent.innerHeight:innerHeight)-48)+'px';dialog.showModal()}
function height(){parent.postMessage({type:'shared-guard-height',height:document.documentElement.scrollHeight,status:data.progress?.status,completed:data.completed},location.origin)}
$('#rows').onclick=e=>{let b=e.target.closest('button[data-cid]');if(b)detail(b.dataset.mid,b.dataset.cid)};$('#close').onclick=()=>$('#detail').close();['model','search','flagged'].forEach(id=>$('#'+id).addEventListener('input',renderRows));async function poll(){try{let r=await fetch('/api/shared-guard',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();render()}catch(e){$('#status').textContent='连接暂时中断 · 将自动重连'}}poll();setInterval(poll,5000);new ResizeObserver(height).observe(document.body);
</script></body></html>"""
