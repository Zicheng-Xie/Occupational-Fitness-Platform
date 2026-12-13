"""Build a dated human-facing weekly readout from saved experiment evidence."""
import html
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/experiments"
DEST = BASE / "aftd100_qwen38_top10_paired_20261202/weekly_progress.html"


def read(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def build():
    front = read("aftd100_prerouting_reuse_baseline_20261207/results.json")
    facts = read("aftd100_qwen36_top10_verified_facts_20261209/results.json")
    other = read("aftd100_qwen38_top10_verified_facts_20261209/results.json")
    a = read("aftd100_q36_accuracy_20261210/results_a.json")
    p = read("aftd100_q36_correction_c/progress.json")
    assert p["status"] == "paused", "Weekly cutoff must reflect the requested pause"
    records = [json.loads(x.read_text()) for x in
               (BASE / "aftd100_q36_correction_c/records").glob("*/final.json")]
    done = len(records)
    accepted = sum(r["gate"]["accepted"] for r in records)
    audit_failures = sum(r["audit_failed"] for r in records)
    patch_failures = sum(r["patch_failed"] for r in records)
    budget = read("aftd100_q36_correction_c/budget.json")
    cutoff = datetime.fromisoformat(p["updated_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
    generated = datetime.now(ZoneInfo("Asia/Shanghai"))
    assert [facts["summary"][k]["correct"] for k in ("baseline", "prerouted")] == [78, 83]
    assert a["summary"]["a"]["correct"] == 84 and len(front["groups"]) == 8
    table = []
    for g in front["groups"]:
        old, new = [g["summary"][k] for k in ("baseline", "prerouted")]
        delta = new["correct"] - old["correct"]
        table.append(f'<tr><td>{html.escape(g["model"]["name"])} · Top{g["top_k"]}</td>'
                     f'<td>{old["correct"]}%</td><td>{new["correct"]}%</td>'
                     f'<td>{delta:+d} 个百分点</td><td>{new["valid"]}/100 · 失败{new["failed"]}</td>'
                     f'<td>{old["mean_total_seconds_all_attempted"]:.1f}秒</td>'
                     f'<td>{new["mean_total_seconds_all_attempted"]:.1f}秒</td></tr>')
    all_failed = sum(g["summary"]["prerouted"]["failed"] for g in front["groups"])
    same = sum(g["paired_changes"]["same_evidence"] for g in front["groups"])
    semantic = sum(g["routing_counts"].get("semantic_rag", 0) for g in front["groups"])
    assert semantic == same == 800
    text = f'''本周开发进度汇报（12月7日至12月10日）

这周主要围绕同一批100例病例，验证前置机制能不能帮助模型判得更准。目前，Qwen3.6 27B Q8＋Top10的参考标签一致率，从原来的78%提高到83%，进一步提高到84%，累计增加6个百分点。参考答案为“不适任”、模型却判断为“适任”的病例，也从8例降到了3例，再降到2例。

周一，我们先调整了实验安排：直接复用上周已有的800份对照结果，只运行4个模型、Top5和Top10组合下的800次新方法研判，避免重复计算。实验一直使用同一批100例病例，800份指的是8组设置各判断100次，并不是新增800例病例。

第一轮结果没有出现稳定提升。进一步检查发现，800次前置处理都回到了语义RAG分支，检索证据也没有更换。因此，单纯在流程前面加一步，还没有在这批病例里形成足够明显的证据差异。这一轮另有{all_failed}次技术失败，已在结果中单列，没有把失败当成某一种病例结论。

接下来，我们把重点放到模型实际能读到的信息上。程序重新校验病例事实的数值、单位和上下文，并把每项事实与原文出处绑定；最终向97例病例加入382条可追溯事实，同时保留病例全文和原Top10证据。Qwen3.6这一版达到83%：纠正12例，也把原来正确的7例改错，净改善5例。

同样的思路在Qwen3.8上从74%降到了73%。这说明一套优化在一个模型上有效，不能直接认为换个模型也会有效。随后按要求停止继续测试Qwen3.8，集中优化Qwen3.6。

围绕Qwen3.6，我们继续把精确计算交给程序，梳理条款的触发条件，区分“没有信息”和“明确正常”、区分“做过评估”和“评估通过”，并让模型先完成检查记录，最后再给结论。这套A方法完成100例，达到84%，没有运行失败。但它相对83%版本纠正12例、又改错11例，净增加1例。因此，目前的问题已经从“能不能纠错”，转向“怎样纠错，同时尽量少改错”。

期间也做过共享事实、结构化预检和定向纠错的探索，但部分预检被输出格式、条款角色等问题打断，没有形成完整100例的效果结果。这条路线的记录已保留，不能把预检通过或功能实现当成准确率提升。

最新的C方法参考了论文和开源实现：默认保留A原判，先独立核验关键前提；只有能解释原结论为什么不成立、新结论为什么成立时，才尝试改判。到暂停时已完成{done}/100例，采用改判{accepted}例，其余保留原判。核验失败{audit_failures}例，改判失败{patch_failures}例。尚未完成全部100例，也没有读取参考答案评分，因此目前不能报告这一轮准确率有所提高。

目前实验已暂停，所有已完成记录均保留，本地模型已卸载。下一步等待继续指令，再完成剩余病例，重点比较新增纠正数、变错数、误放行和每例耗时。本周可以确认的成果是：已测最好结果为84%；“进一步提高准确率、同时保留原来正确的判断”仍是下一阶段要验证的问题。

说明：这里的准确率指与工程参考标签的一致率，每组分母固定为100。三类分别是适任、不适任、信息不足；运行失败单列。参考答案不进入推理输入，只在各轮推理完成后独立评分。同一批100例已被用于开发和错误分析，这些提升反映当前开发集表现，尚不代表新病例或临床应用的准确率。'''
    paragraphs = ''.join(f'<p>{html.escape(x)}</p>' for x in text.split('\n\n')[1:])
    sources = ["aftd100_prerouting_reuse_baseline_20261207/results.json",
               "aftd100_qwen36_top10_verified_facts_20261209/results.json",
               "aftd100_qwen38_top10_verified_facts_20261209/results.json",
               "aftd100_q36_accuracy_20261210/results_a.json",
               "aftd100_shared_guard_20261209/superseded.json",
               "aftd100_q36_correction_c/progress.json"]
    source_list = ''.join(f'<li><code>{html.escape(s)}</code></li>' for s in sources)
    timing = ''.join(f'<tr><td>{name}</td><td>{v:.1f}秒</td></tr>' for name, v in [
        ('原方法（78%）',facts['summary']['baseline']['mean_judge_seconds']),
        ('加入校验事实（83%）',facts['summary']['prerouted']['mean_judge_seconds']),
        ('精确计算与研判流程优化A（84%）',a['summary']['a']['mean_seconds']),
        (f'C当前{done}例的平均新增处理耗时',budget['model_seconds']/done)])
    doc = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>本周开发进度 · 12月7日至今</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f6f7f9;color:#263041;font:15px/1.85 system-ui,-apple-system,"PingFang SC",sans-serif}.wrap{padding:28px 0}h1{font-size:32px;letter-spacing:-1px;line-height:1.4;margin:10px 0}h2{font-size:21px;margin:0 0 12px}h3{font-size:17px;margin:0 0 5px}p{margin:10px 0 16px}.muted{color:#788194;font-size:13px}.eyebrow{font-size:12px;letter-spacing:2px;font-weight:650;color:#5c6bb3}.top{display:flex;justify-content:space-between;align-items:center;gap:20px}.badge{color:#96703c;background:#fbf2e4;border:1px solid #eddcc0;border-radius:22px;padding:7px 15px;white-space:nowrap}.lead{max-width:1000px;font-size:17px;color:#4d586b}.panel{background:#fff;border:1px solid #e3e7ef;border-radius:15px;padding:26px;margin:20px 0}.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}.card{padding:22px;background:#fff;border:1px solid #e3e7ef;border-radius:14px}.num{font-size:34px;line-height:1.5;font-weight:730;letter-spacing:-1px}.green{color:#16877c}.blue{color:#5369bf}.path{display:flex;align-items:stretch;gap:14px;margin-top:18px}.stage{flex:1;border:1px solid #e5e9f1;border-radius:12px;padding:18px}.stage small{color:#778195}.arrow{align-self:center;color:#9ba5b7}.notice{border-left:3px solid #7285ca;padding-left:16px;color:#57647b}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:13px;border-bottom:1px solid #edf0f5;white-space:nowrap}th{background:#f8f9fc;color:#728099;font-size:12px}.timeline{display:grid;grid-template-columns:120px 1fr;column-gap:24px}.date{color:#7a8495;font-size:12px;border-right:1px solid #e6eaf2;padding:4px 18px 24px 0}.item{padding:0 0 24px}.item p{margin:5px 0;color:#586579}.controls{display:flex;gap:10px}button{border:1px solid #dce2ed;border-radius:9px;padding:9px 13px;background:#fff;color:#5263a3;cursor:pointer;font:inherit;font-size:13px}details{margin-top:18px}summary{cursor:pointer;font-weight:600}.script{max-width:1040px}.script p{margin-bottom:20px}code{font-size:11px;overflow-wrap:anywhere}a{color:#5269b4}footer{color:#8a93a3;font-size:12px;margin:16px 0}@media(max-width:800px){.cards{grid-template-columns:1fr}.path{display:block}.stage{margin-bottom:10px}.arrow{display:none}.top{display:block}.timeline{grid-template-columns:80px 1fr;gap:12px}h1{font-size:25px}.panel{padding:18px}}@media print{body{background:white;font-size:11pt}.controls,.badge{display:none}.panel,.card,.stage{break-inside:avoid;box-shadow:none}.wrap{padding:0}details:not([open]){display:none}h1{font-size:24pt}}
</style></head><body><div class="wrap"><div class="top"><div><div class="eyebrow">WEEKLY DEVELOPMENT REVIEW</div><h1>本周，我们把模型判断推进到了哪一步</h1><div class="muted">2026年12月7日（周一）— CUTOFF（北京时间）</div></div><span class="badge">实验已暂停 · 等待继续指令</span></div>
<p class="lead">围绕同一批100例病例，本周先验证前置分流，再把校验过的事实接入模型，随后优化计算和判断顺序。目前Qwen3.6的已测最好结果为<strong>84%</strong>；下一步要解决的是：多纠正一些错误，同时尽量少把原来对的改错。</p>
<div class="cards"><div class="card"><div class="muted">本周主线 · Qwen3.6＋Top10</div><div class="num blue">78% → 83% → 84%</div><div class="muted">同一批100例，累计净增加6例一致</div></div><div class="card"><div class="muted">参考不适任，却被模型判断适任</div><div class="num green">8 → 3 → 2 例</div><div class="muted">这一类错误减少；仍有2例需要解决</div></div><div class="card"><div class="muted">最新C方法 · 暂停时完成量</div><div class="num">DONE / 100</div><div class="muted">采用改判 ACCEPTED 例 · 尚未独立评分</div></div></div>
<section class="panel"><h2>本周最重要的三步</h2><div class="path"><div class="stage"><small>已完成 · 原方法</small><div class="num">78%</div><b>病例原文＋原Top10</b><p class="muted">作为固定对照，后续复用结果，不重复运行。</p></div><span class="arrow">→</span><div class="stage"><small>已完成 · 事实接入M1</small><div class="num blue">83%</div><b>把关键信息整理清楚</b><p class="muted">97例加入382条有出处的事实；纠正12例、变错7例。</p></div><span class="arrow">→</span><div class="stage"><small>已完成 · 优化方法A</small><div class="num green">84%</div><b>计算更准，判断顺序更清楚</b><p class="muted">相对83%：纠正12例、变错11例；100份有效结果，0运行失败。</p></div></div><p class="notice">84%是已完成实验的结果。最新C方法还没跑完，不能把“新增了核验机制”直接当成“准确率又提高了”。</p></section>
<section class="panel"><h2>从周一到现在，实际做了什么</h2><div class="timeline">
<div class="date">12月7日—9日</div><div class="item"><h3>先把比较做完整，避免重复跑上周的对照</h3><p>复用上周800份历史对照，只运行4个模型×Top5、Top10的800次新方法研判。整批完成后独立评分，新增结果与历史耗时分开显示。</p><p>结果没有稳定提升。记录显示，800次都进入了语义RAG分支，原检索证据也没有更换。这让我们开始检查：前置处理得到的信息，是否真正改变了最终研判所依据的材料。</p></div>
<div class="date">12月9日</div><div class="item"><h3>把校验过的事实真正交给模型，Qwen3.6达到83%</h3><p>补强事实校验，检查数值、单位、上下文，以及主体、否定和时间关系。保留原病例与原Top10，同时加入可追溯的结构化事实。Qwen3.6从78%升到83%，净改善5例。</p></div>
<div class="date">12月9日</div><div class="item"><h3>换模型验证，发现收益不能直接通用</h3><p>相同思路在Qwen3.8上从74%降到73%：纠正7例、变错8例。随后按要求停止继续测试Qwen3.8，集中推进Qwen3.6。</p></div>
<div class="date">中间探索</div><div class="item"><h3>共享事实和结构化纠错做过预检，但没有形成完整效果结论</h3><p>这条路线曾被输出格式、条款角色对应等问题打断，后续已停用并保留记录。它帮助定位了工程问题，但没有完成100例效果测试，不能列为一次准确率提升。</p></div>
<div class="date">12月10日</div><div class="item"><h3>优化精确计算与研判流程，达到84%</h3><p>把视力分数、听力均值、数值边界和时间换算交给程序辅助；先检查条款是否触发，再检查条件是否满足；先写检查依据，最后给类别。A完成100/100，无运行失败。提升是整套流程的测量结果，暂不能归功于其中某一个改动。</p><p>这一轮纠正12例，也改错11例，净增加1例。改判有收益也有代价，这是后续优化必须面对的问题。</p></div>
<div class="date">12月10日 · 当前</div><div class="item"><h3>转向更谨慎的局部改判，C已暂停</h3><p>结合RARR、CRITIC、LINC等论文及开源实现，新增独立前提核验、出处绑定和保留原判机制。C已完成DONE例，目前全部保留A原判；没有新增改判，尚无提升结论。已完成记录、请求和耗时均保留。30项相关测试通过，但测试通过不代表实验效果达标。</p></div></div></section>
<section class="panel"><h2>可以直接使用的汇报稿</h2><div class="controls"><button id="copy">复制汇报稿</button><button onclick="window.print()">打印本周汇报</button></div><article class="script">PARAGRAPHS</article></section>
<section class="panel"><h2>已完成实验的耗时，以及当前暂停状态</h2><div class="scroll"><table><thead><tr><th>Qwen3.6＋Top10阶段</th><th>每例平均已记录耗时</th></tr></thead><tbody>TIMING</tbody></table></div><p class="muted">前三行是各轮研判调用的历史记录，未把事实抽取、复核等全部准备成本计入；A包含已记录重试，曾有一次中断调用耗时不完整。C单列的是新增核验／改判开销，不能直接把这些列当作完整流程的速度排名。</p><p><b>C当前：DONE例完成，ACCEPTED例采用改判，AUDITFAIL例核验失败，PATCHFAIL例改判失败。</b>未完成的62例及后续调用保持暂停，等待明确继续指令。参考答案尚未用于C评分。</p><p class="muted">状态和数字均为本次汇报截止时的快照。下方原有实验面板仍保留实时记录。</p></section>
<details class="panel"><summary>展开周一启动的8组前置分流比较：结果和耗时</summary><p>每组均为同一100例；全样本一致率分母固定100，运行失败不算一致，也不强行归入任何类别。新方法总计795份有效结果、5次运行失败。</p><div class="scroll"><table><thead><tr><th>模型 / 实验</th><th>历史对照</th><th>前置分流后</th><th>变化</th><th>新方法有效 / 失败</th><th>历史每例耗时</th><th>新方法每例总耗时</th></tr></thead><tbody>TABLE</tbody></table></div><p class="muted">历史耗时来自上周的运行记录；新方法总耗时包含其前置处理与研判成本，不能只比较最终模型调用时间。相同病例在不同设置下重复出现，因此没有将8组汇总成800例独立病例的准确率。</p></details>
<details class="panel"><summary>论文思路、证据来源与结果口径</summary><p>本周核查的相关工作包括 <a href="https://aclanthology.org/2023.acl-long.910/" target="_blank">RARR（ACL 2023）</a>、<a href="https://github.com/microsoft/ProphetNet/tree/master/CRITIC" target="_blank">CRITIC（ICLR 2024，作者代码）</a>、<a href="https://aclanthology.org/2023.emnlp-main.313/" target="_blank">LINC（EMNLP 2023）</a>、<a href="https://aclanthology.org/2024.emnlp-main.499/" target="_blank">MiniCheck（EMNLP 2024）</a> 和 <a href="https://doi.org/10.1214/24-AOAS1998" target="_blank">Learn then Test（AOAS 2025）</a>。借鉴局部修改、工具反馈、事实核验和风险校准的思路；没有直接安装整套框架或额外启用其他本地模型。相关效果必须在本项目中另行测量。</p><p>本页“准确率”均指与工程参考答案的一致率，不是经过临床验证的准确率。参考标签依据指南编写，未经过临床专家独立审定。同一100例已用于多轮开发分析，尚无新的独立盲测结果。模型输入始终与参考答案隔离；这与“整批数据从未用于开发”是两回事。</p><p>78%、83%、84%均对应Qwen3.6 27B Q8＋原Top10完整证据；检索使用PageIndex＋RRF predicate navigation / Literal facets、Exact Top K only（legacy）。各轮存在提示流程、事实支持、输出预算等差异，这些是整套方法比较。</p><ul>SOURCES</ul></details>
<footer>数据取自本地保存的请求、结果及独立评分文件。生成时间：GENERATED；当前实验已暂停，本页刷新不会恢复实验。</footer></div><script>
const speech=SPEECH;document.querySelector('#copy').onclick=async()=>{try{await navigator.clipboard.writeText(speech);document.querySelector('#copy').textContent='已复制，可直接粘贴'}catch(e){document.querySelector('#copy').textContent='请选中下方文字复制'}};function height(){parent.postMessage({type:'weekly-progress-height',height:document.documentElement.scrollHeight},location.origin)}new ResizeObserver(height).observe(document.body);document.querySelectorAll('details').forEach(x=>x.addEventListener('toggle',height));height();
</script></body></html>'''
    replacements = {"CUTOFF":cutoff.strftime('%Y年%m月%d日 %H:%M'), "GENERATED":generated.strftime('%Y-%m-%d %H:%M'),
                    "DONE":str(done), "ACCEPTED":str(accepted), "AUDITFAIL":str(audit_failures),
                    "PATCHFAIL":str(patch_failures), "PARAGRAPHS":paragraphs, "TABLE":''.join(table),
                    "TIMING":timing, "SOURCES":source_list,
                    "SPEECH":json.dumps(text,ensure_ascii=False).replace('</','<\\/')}
    for key,value in replacements.items():
        doc = doc.replace(key,value)
    assert '\ufffd' not in doc
    DEST.write_text(doc,encoding='utf-8')
    print(f'Weekly report saved: {DEST.relative_to(ROOT)}; paused {done}/100, changes {accepted}')


if __name__ == '__main__':
    build()
