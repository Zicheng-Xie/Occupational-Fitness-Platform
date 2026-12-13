"""Human-only cross-stage comparison; never used to construct model inputs."""
import json
from pathlib import Path
from statistics import mean

BASE = Path(__file__).resolve().parents[1] / 'outputs/experiments'


def read(path):
    try:
        return json.loads((BASE/path).read_text())
    except FileNotFoundError:
        return {}


def cell(summary, seconds=None, note='', **extra):
    if not summary:
        return None
    return {'score': summary.get('correct'), 'valid': summary.get('valid'),
            'failed': summary.get('failed'), 'seconds': seconds, 'note': note, **extra}


def snapshot(old):
    front = read('aftd100_prerouting_reuse_baseline_20261207/results.json')
    front = {(g['model']['id'], g['top_k']): g for g in front.get('groups', [])}
    facts = {mid: read(f'{folder}/results.json') for mid, folder in [
        ('q36_q8', 'aftd100_qwen36_top10_verified_facts_20261209'),
        ('q38_q4', 'aftd100_qwen38_top10_verified_facts_20261209')]}
    a = read('aftd100_q36_accuracy_20261210/results_a.json')
    from tools import aftd100_q36_correction_dashboard as correction
    from tools import aftd100_shared_guard_dashboard as shared
    from tools import aftd100_q36_comparative_dashboard as comparative
    from tools import aftd100_q36_repaired_dashboard as repaired
    from tools import aftd100_q35_screened_d2_dashboard as q35_repaired
    from tools import aftd100_q35_direct_d2_dashboard as q35_direct
    c, pilot = correction.snapshot(), shared.snapshot()
    d = comparative.snapshot()
    d2 = repaired.snapshot()
    q35_d2 = q35_repaired.snapshot()
    q35_direct_d2 = q35_direct.snapshot()
    rows = []
    for mid, name, key, top5key in [
        ('q36_q8','Qwen3.6 27B Q8','q36','q36top5'),
        ('q38_q4','Qwen3.8 27B Q4',None,None),
        ('q35_q8','Qwen3.5 9B Q8','q9','q9top5'),
        ('q35_q4','Qwen3.5 9B Q4','q4','q4top5')]:
        src = old[key] if key else old
        for k in (10,5):
            arm = 'full_top10' if k == 10 else 'full_top5'
            summary = old[top5key].get('summary') if k == 5 and top5key else src.get('summary',{}).get(arm)
            def avg(arm):
                times = []
                for r in src.get('rows',[]):
                    v = r.get(arm,{})
                    if not v.get('valid') or v.get('seconds') is None:
                        continue
                    t = v['seconds']
                    if arm == 'screened':
                        sel = r.get('selection',{})
                        if not sel.get('valid') or sel.get('seconds') is None:continue
                        t += sel['seconds']
                    times.append(t)
                return mean(times) if times else None
            direct_time = summary.get('average_seconds') if summary and k == 5 else avg(arm)
            row = {'model':name,'mid':mid,'k':k,'cells':{
                'direct': cell(summary,direct_time,'历史对照，完整病例＋原Top K'),
                'screened': cell(src.get('summary',{}).get('screened'),avg('screened'),
                                 '原Top10逐条筛选后研判；耗时含筛选＋研判') if k == 10 else None}}
            base = summary['correct'] if summary else None
            g = front.get((mid,k),{})
            n = g.get('summary',{}).get('prerouted')
            row['cells']['front'] = cell(n,n.get('mean_total_seconds_all_attempted') if n else None,
                '前置处理＋研判总耗时；历史对照复用',delta=n['correct']-base if n and base is not None else None,
                paired=g.get('paired_changes'))
            f = facts.get(mid,{}) if k == 10 else {}
            n = f.get('summary',{}).get('prerouted')
            row['cells']['facts'] = cell(n,n.get('mean_judge_seconds') if n else None,
                '仅研判调用，不含复用的事实抽取成本；保留原Top10全文',
                delta=n['correct']-base if n and base is not None else None,paired=f.get('paired_changes'))
            row['cells']['a'] = row['cells']['c'] = row['cells']['d'] = row['cells']['d2'] = None
            if mid == 'q36_q8' and k == 10:
                n = a.get('summary',{}).get('a')
                row['cells']['a'] = cell(n,n.get('mean_seconds') if n else None,
                    '精确计算＋条款触发优先＋结论后置；含已记录重试，中断耗时可能不完整',
                    delta=n['correct']-base if n and base is not None else None,
                    paired=a.get('paired'),previous='相对83%：纠正12例、变错11例，净+1例')
                n = c.get('results',{}).get('summary',{}).get('c')
                row['cells']['c'] = cell(n,c.get('mean_extra_seconds'),'新增核验／改判开销') if n else {
                    'score':None,'valid':None,'failed':None,'seconds':c.get('mean_extra_seconds'),
                    'status':c['progress'].get('status'), 'completed':c['completed'],
                    'note':f"核验{c['completed']}/100；采用改判{c['accepted']}例；核验失败{c['audit_failed']}、改判失败{c['patch_failed']}。尚未评分；时间仅为当前已完成病例的新增开销。"}
                n = d.get('results',{}).get('summary',{}).get('d')
                row['cells']['d'] = cell(n,d.get('mean_extra_seconds'),'D轮新增独立核验＋双版本复核＋修复耗时') if n else {
                    'score':None,'valid':None,'failed':None,'seconds':d.get('mean_extra_seconds'),
                    'status':d['progress'].get('status'), 'completed':d['completed'],
                    'note':f"D轮{d['completed']}/100；采用改判{d['accepted']}例。M1和A共同复核；未完成前不评分。"}
                n = d2.get('results',{}).get('summary',{}).get('d')
                row['cells']['d2'] = cell(n,d2.get('mean_extra_seconds'),'D2新增调用耗时；复用旧D响应的耗时单独保留，不是完整流程耗时') if n else {
                    'score':None,'valid':None,'failed':None,'seconds':d2.get('mean_extra_seconds'),
                    'status':d2['progress'].get('status'),'completed':d2['completed'],
                    'note':f"D2修复版{d2['completed']}/100；采用改判{d2['accepted']}例。统一重验旧响应；仍失败才新调用。参考答案仅在全轮结束后评分。"}
            if mid == 'q35_q4' and k == 10 and q35_d2['rows']:
                n = q35_d2.get('results',{}).get('summary',{}).get('d2')
                screened_base = src.get('summary',{}).get('screened',{}).get('correct')
                note = 'Qwen3.5本模型历史筛选选择固定；保留证据全文＋D2独立核验与P/Q复核。对照为历史筛选后研判；耗时为新核验与复核，历史筛选另计。未复用其他模型预测或旧D响应。'
                row['cells']['d2'] = cell(n,q35_d2.get('mean_extra_seconds'),note,
                    delta=n['correct']-screened_base if n and screened_base is not None else None,
                    delta_basis='历史筛选',paired=q35_d2.get('results',{}).get('paired',{}).get('screened')) if n else {
                    'score':None,'valid':None,'failed':None,'seconds':q35_d2.get('mean_extra_seconds'),
                    'status':q35_d2['progress'].get('status'),'completed':q35_d2['completed'],
                    'note':note,'delta_basis':'历史筛选'}
            row['cells']['d2_direct'] = row['cells']['d2'] if mid=='q36_q8' and k==10 else None
            row['cells']['d2_screened'] = row['cells']['d2'] if mid=='q35_q4' and k==10 else None
            if mid=='q36_q8' and k==10 and row['cells']['d2_direct']:
                row['cells']['d2_direct'].update(origin='直接研判链路 · 完整Top10（M1/A优化后）')
                row['cells']['d2_direct']['note'] += ' 源自历史直接研判，经事实接入M1与流程优化A后做D2；不属于筛选后研判。主要配对对照为A（84%），不是跳过优化直接将78%原判套D2。'
            if mid=='q35_q4' and k==10:
                if row['cells']['d2_screened']:
                    row['cells']['d2_screened']['origin']='历史 · 筛选后研判 → D2'
                if q35_direct_d2['rows']:
                    n=q35_direct_d2.get('results',{}).get('summary',{}).get('d2')
                    note='历史 · 直接研判做的D2；原始Top10全文及顺序不变，无证据筛选。历史直接原判与同模型历史筛选提案做P/Q复核；失败保留直接原判。新增调用耗时与历史判断分列，参考标签只事后评分。'
                    row['cells']['d2_direct']=cell(n,q35_direct_d2.get('mean_extra_seconds'),note,
                        origin='历史 · 直接研判 → D2',delta=n['correct']-base if n and base is not None else None,
                        delta_basis='历史直接',paired=q35_direct_d2.get('results',{}).get('paired',{}).get('direct')) if n else {
                            'score':None,'valid':None,'failed':None,'seconds':q35_direct_d2.get('mean_extra_seconds'),
                            'status':q35_direct_d2['progress'].get('status'),'completed':q35_direct_d2['completed'],
                            'origin':'历史 · 直接研判 → D2','note':note,'delta_basis':'历史直接'}
            rows.append(row)
    return {'rows':rows,'pilot':[{'name':{'q36_q8':'Qwen3.6 27B Q8','q38_q4':'Qwen3.8 27B Q4'}.get(g['id'],g.get('name',g['model'])),
             'completed':g['completed'],'failed':g['failed'],'seconds':g['mean_seconds']}
             for g in pilot['groups']], 'c_status':c['progress'].get('status'), 'd_status':d['progress'].get('status'),
             'd2_status':d2['progress'].get('status'),
             'experiment_status':(q35_direct_d2 if q35_direct_d2['rows'] else q35_d2)['progress'].get('status'),
             'active_experiment':'Qwen3.5 9B Q4 · 直接研判D2' if q35_direct_d2['rows'] else 'Qwen3.5 9B Q4 · 筛选后D2' if q35_d2['rows'] else None}


HTML = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>全部实验 · 同表对比</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f6f7f9;color:#263041;font:14px/1.6 system-ui,-apple-system,"PingFang SC",sans-serif}main{padding:22px 0}h1{font-size:27px;letter-spacing:-.7px;margin:0 0 5px}.muted{color:#7b8597;font-size:12px}.head,.tools{display:flex;justify-content:space-between;align-items:center;gap:14px}.pill{border-radius:20px;background:#fcf2e3;color:#94703f;padding:6px 13px;font-size:12px}.tools{margin:20px 0 12px;justify-content:flex-start;flex-wrap:wrap}select,button{font:inherit;background:white;border:1px solid #dce1eb;border-radius:8px;padding:8px 12px;color:#4c5970;cursor:pointer}.panel{background:white;border:1px solid #e2e7ef;border-radius:13px;overflow:hidden}.scroll{overflow:auto;max-height:770px}table{width:100%;border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums;table-layout:fixed;min-width:1430px}th{position:sticky;top:0;z-index:2;background:#f5f7fc;color:#64738c;text-align:left;font-size:12px;padding:14px 10px;border-bottom:1px solid #dfe5f0;vertical-align:top}th:first-child{width:190px;left:0;z-index:4}td{padding:13px 10px;vertical-align:top;border-bottom:1px solid #edf0f5}td:first-child{position:sticky;left:0;z-index:1;background:white;font-weight:600}tr:nth-child(even) td{background:#fafbfe}td:first-child small{display:block;color:#8792a4;font-weight:400;margin-top:6px}td.focus{background:#f1f7f5!important}.metric{font-size:24px;letter-spacing:-.5px;font-weight:730;line-height:1.4}.cell{border:0;background:none;padding:0;display:block;text-align:left;width:100%;color:inherit}.cell:hover .metric{text-decoration:underline;text-underline-offset:4px}.small{font-size:11px;color:#8791a2;margin-top:3px}.delta{font-size:11px;margin-top:4px}.positive{color:#16877c}.negative{color:#ad6059}.neutral{color:#8992a1}.time{font-size:12px;color:#6a768b;margin-top:4px}.keytime .time{font-size:22px;font-weight:700;color:#37465b;line-height:1.4}.keytime .metric{font-size:13px;font-weight:500;color:#8791a2}.bottom{padding:14px 17px;color:#7b879a;font-size:12px;border-top:1px solid #e7ebf2}.note{padding:13px 16px;background:#edf3f8;border-radius:9px;margin-top:14px;color:#65758c;font-size:12px}.pilot{margin-top:15px;padding:14px 17px;background:#fff;border:1px dashed #d8dfeb;border-radius:10px}.pilot b{font-size:13px}.pilot span{display:inline-block;margin:5px 20px 0 0;color:#7a8596;font-size:12px}#detail{background:white;border:1px solid #dce3ef;border-radius:12px;margin-top:15px;padding:20px}#detail p{margin:8px 0}a{color:#5b6db4}@media(max-width:700px){h1{font-size:23px}.head{display:block}th:first-child{width:150px}.scroll{max-height:700px}}
</style><main><div class="head"><div><h1>多模型实验结果 · 历史与本周放在一起看</h1><div class="muted">每行固定一个模型和Top K，每列是一种方法；直接横向比较，无需在不同报告之间来回找。</div></div><span id="status" class="pill">实验暂停中</span></div>
<div class="tools"><select id="model"><option value="all">全部4个模型</option value="q36_q8">只看Qwen3.6 27B Q8</option><option value="q38_q4">只看Qwen3.8 27B Q4</option><option value="q35_q8">只看Qwen3.5 9B Q8</option><option value="q35_q4">只看Qwen3.5 9B Q4</option></select><select id="top"><option value="all">Top5＋Top10</option value="10">只看Top10</option><option value="5">只看Top5</option></select><button id="view">突出显示：平均耗时</button><span class="muted">点击数字，在表下查看该项口径与变化</span></div>
<div class="panel"><div class="scroll"><table><thead><tr><th>模型 / 检索条数</th><th>历史 · 直接研判</th><th>历史 · 筛选后研判</th><th>本周 · 前置分流</th><th>本周 · 校验事实</th><th>本周 · 流程优化A</th><th>本周 · 局部纠错C</th><th>双版本复核D · 原版</th><th>当前D2 · 直接研判链路</th><th>当前D2 · 筛选后研判链路</th></tr></thead><tbody id="rows"></tbody></table></div><div class="bottom">一致率均以100例为分母，技术失败另列。“—”表示未做该组合；“未评分”表示实验尚未完成，不能当作0%或沿用旧准确率。增减数字默认相对同一行的“历史直接研判”；Qwen3.5 Q4的D2筛选链路明确标注为相对“历史筛选后研判”。</div></div>
<div class="note"><b>耗时读法：</b>历史筛选组＝筛选＋研判；前置分流＝前置处理＋研判；校验事实与A列＝已记录研判调用；C列＝当前已完成病例的新增处理开销。不同口径有明确标注，不能将这些数值直接当成整套流程的速度排名。</div>
<div class="pilot"><b>另有一条已停用的探索：共享事实＋结构化条件预检（不是上表的最新C）</b><div id="pilot"></div><div class="muted">旧预检没有完成整组评分，因此不填写准确率，也不与完整100例实验排名。详细诊断记录保留在下方折叠区。</div></div>
<div id="detail" hidden></div></main><script>
let data={rows:[]},timing=false;const $=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),names={direct:'历史直接研判',screened:'历史筛选后研判',front:'本周前置分流',facts:'本周校验事实',a:'本周流程优化A',c:'本周局部纠错C',d:'双版本复核D',d2_direct:'D2 · 历史直接研判链路',d2_screened:'D2 · 历史筛选后研判链路'},sec=x=>x==null?'—':x.toFixed(1)+'秒';
function cell(c,i,key){if(!c)return '<td><span class="neutral">—</span></td>';let text=c.score==null?'未评分':c.score+'%',time=sec(c.seconds),delta=c.delta;return `<td class="${key==='a'?'focus':''}"><button class="cell" data-i="${i}" data-key="${key}">${c.origin?`<div class="small">${esc(c.origin)}</div>`:''}<div class="metric">${text}</div><div class="time">${time}${['c','d','d2_direct','d2_screened'].includes(key)?' 新增':''}</div><div class="small">${c.score==null?(c.status==='paused'?'已暂停 · ':'')+c.completed+'/100':c.score+'/100 · 失败'+c.failed}</div>${delta==null?'':`<div class="delta ${delta>0?'positive':delta<0?'negative':'neutral'}">${delta>0?'+':''}${delta} 个百分点${c.delta_basis?' · 较'+esc(c.delta_basis):''}</div>`}</button></td>`}
function render(){let mid=$('#model').value,k=$('#top').value;$('#rows').innerHTML=data.rows.map((r,i)=>({r,i})).filter(({r})=>(mid==='all'||r.mid===mid)&&(k==='all'||r.k===Number(k))).map(({r,i})=>`<tr><td>${esc(r.model)}<small>Top${r.k} · 同一100例</small></td>${Object.keys(names).map(key=>cell(r.cells[key],i,key)).join('')}</tr>`).join('');document.body.classList.toggle('keytime',timing);$('#pilot').innerHTML=data.pilot.map(g=>`<span>${esc(g.name)}：${g.completed}/100项任务 · 失败${g.failed} · 平均${sec(g.seconds)}</span>`).join('');$('#status').textContent=data.d2_status?'D2：'+({running:'串行运行中',prepared:'已准备',paused:'已暂停',completed:'已完成',scoring:'独立评分中',stopped:'已停止',budget_exhausted:'达到预算'}[data.d2_status]||data.d2_status):data.d_status?'D轮：'+({running:'串行运行中',prepared:'已准备',paused:'已暂停',completed:'已完成',scoring:'独立评分中',stopped:'已停止'}[data.d_status]||data.d_status):'C状态：'+(data.c_status||'未启动');if(data.active_experiment)$('#status').textContent=data.active_experiment+'：'+({running:'串行运行中',prepared:'已准备',paused:'已暂停',completed:'已完成',scoring:'独立评分中',stopped:'已停止',worker_stopped:'进程已停止',budget_exhausted:'达到预算'}[data.experiment_status]||data.experiment_status);height()}
function detail(i,key){const r=data.rows[i],c=r.cells[key],box=$('#detail');box.hidden=false;let paired=c.paired;box.innerHTML=`<b>${esc(r.model)} · Top${r.k} · ${names[key]}</b><p>${c.score==null?'未完成评分；当前处理 '+c.completed+'/100 例。':'与参考标签一致 '+c.score+'/100；有效结果 '+c.valid+'，技术失败 '+c.failed+'。'}</p><p>平均已记录耗时：${sec(c.seconds)}。${esc(c.note)}</p>${c.previous?'<p>'+esc(c.previous)+'</p>':paired?'<p>配对纠正 '+(paired.corrected??0)+' 例，变错 '+(paired.regressed??0)+' 例；共同有效范围 '+(paired.common_valid??100)+' 例。总表的百分点变化按全样本100例计算。</p>':''}<p class="muted">原始病例、证据与各轮记录均保留在下方详情。参考标签只用于独立事后评分，运行状态以表头为准；布局操作不启动实验。</p><button onclick="this.parentElement.hidden=true;height()">收起说明</button>`;height()}
$('#rows').onclick=e=>{let b=e.target.closest('button[data-key]');if(b)detail(Number(b.dataset.i),b.dataset.key)};['model','top'].forEach(id=>$('#'+id).onchange=render);$('#view').onclick=()=>{timing=!timing;$('#view').textContent=timing?'突出显示：一致率':'突出显示：平均耗时';render()};function height(){parent.postMessage({type:'unified-comparison-height',height:document.documentElement.scrollHeight,status:data.experiment_status||data.d2_status||data.d_status||data.c_status,experiment:data.active_experiment},location.origin)}async function poll(){try{let r=await fetch('/api/unified-comparison',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();render()}catch(e){$('#status').textContent='连接暂时中断 · 正在重试'}}poll();setInterval(poll,10000);new ResizeObserver(height).observe(document.body);
</script></html>'''
