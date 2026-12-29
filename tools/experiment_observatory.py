"""Read-only consolidated experiment view. No source reference answers or inference imports."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import mean, median
import json
import os
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'outputs/experiments'
_CACHE = {}
LATEST = 'fresh100_q36_q8_d2_prefix_20261216'
FRESH_Q36_DIRECT = 'fresh100_q36_q8_verified_direct_20261219'
FRESH = 'fresh100_q35_q4_screened_d2_20261214'
Q36 = 'Qwen3.6 27B Q8'
Q35 = 'Qwen3.5 9B Q4'


def read(path):
    path = Path(path)
    try:
        stamp = path.stat().st_mtime_ns
        if _CACHE.get(path, (None,))[0] != stamp:
            _CACHE[path] = (stamp, json.loads(path.read_text(encoding='utf-8')))
        return _CACHE[path][1]
    except (FileNotFoundError, NotADirectoryError, json.JSONDecodeError):
        return {}


def scored(folder):
    return read(BASE/folder/'results.json') if (BASE/folder/'inference_complete.json').exists() else {}


def secs(record):
    return sum(a.get('seconds', 0) for a in record.get('attempts', []))


def stats(values):
    values = sorted(values)
    if not values:
        return {'n': 0, 'sum': None, 'mean': None, 'median': None, 'p90': None, 'max': None}
    pos = (len(values)-1)*.9
    lo = int(pos)
    p90 = values[lo] + (values[min(lo+1,len(values)-1)]-values[lo])*(pos-lo)
    return {'n':len(values), 'sum':sum(values), 'mean':mean(values), 'median':median(values), 'p90':p90,'max':max(values)}


def stage_stats(paths):
    records = [read(p) for p in paths]
    records = [r for r in records if r.get('attempts')]
    attempts = [a for r in records for a in r['attempts']]
    raw = [a.get('raw_response') or {} for a in attempts]
    durations = [secs(r) for r in records]
    return {**stats(durations), 'calls':len(attempts),
            'retries':sum(max(0,len(r['attempts'])-1) for r in records),
            'retry_seconds':sum(a.get('seconds',0) for r in records for a in r['attempts'][1:]),
            'prefill':sum(r.get('prompt_eval_duration',0) for r in raw)/1e9,
            'decode':sum(r.get('eval_duration',0) for r in raw)/1e9,
            'load':sum(r.get('load_duration',0) for r in raw)/1e9,
            'cached_tokens':sum(r.get('prompt_eval_cached_count',0) for r in raw),
            'cached_calls':sum(r.get('prompt_eval_cached_count',0)>0 for r in raw),
            'timed_responses':sum('total_duration' in r for r in raw),
            'first_started_at':min((a['started_at'] for a in attempts if a.get('started_at')),default=None)}


def group_stages(folder, names, variant=''):
    p = BASE/folder/'records'
    return {name:stage_stats(sorted(p.glob(f'*/{variant+"/" if variant else ""}{name}.json'))) for name in names}


def result_row(id, model, cohort, method, summary, times, scope, source, n=100, **extra):
    return {'id':id,'model':model,'cohort':cohort,'method':method,'n':n,
            'correct':summary.get('correct') if summary else None,
            'accuracy':summary.get('accuracy_all', summary.get('correct',0)/n) if summary else None,
            'failed':summary.get('failed') if summary else None,
            'false_clearance':summary.get('false_fit_reference_unfit') if summary else None,
            'timing':stats(times),'scope':scope,'source':source,'status':'completed' if summary else 'unscored',**extra}


def historical(legacy):
    rows=[]
    names={'direct':'直接研判','screened':'筛选后研判','front':'前置分流','facts':'校验事实 M1',
           'a':'流程优化 A','c':'局部纠错 C','d':'双版本复核 D','d2_direct':'当前 D2 · 直接链路',
           'd2_screened':'当前 D2 · 筛选链路'}
    for r in legacy['rows']:
        for key,label in names.items():
            c=r['cells'].get(key)
            if not c:continue
            correct=c.get('score')
            # Legacy values explicitly describe their own sample and scope; do not extrapolate failed cases.
            count=c.get('valid') if key in ('direct','screened') else (100 if correct is not None else c.get('completed',0))
            count=count or 0
            rows.append(result_row(f"{r['mid']}-{r['k']}-{key}",r['model'],'旧100例 · 12/02',
                f"Top{r['k']} · {label}",{'correct':correct,'accuracy_all':correct/100,'failed':c.get('failed')} if correct is not None else {},
                [c['seconds']]*count if c.get('seconds') is not None else [],
                c['note']+' 均值来自原网页统计；总耗时按该均值×计时覆盖例数折算。',
                '/legacy-unified-comparison',n=100,estimated_total=True,distribution_unavailable=True,
                status='completed' if correct is not None else c.get('status','unscored'),
                completed=100 if correct is not None else c.get('completed',0)))
    for p in legacy.get('pilot',[]):
        rows.append(result_row('guard-'+p['name'],p['name'],'旧100例 · 12/02','共享事实＋结构化条件预检（已停用）',{},
            [p['seconds']]*p['completed'] if p.get('seconds') else [],'未完成整批评分；按原页已完成任务均值折算。',
            '/shared-guard',estimated_total=True,distribution_unavailable=True,n=p['completed'],completed=p['completed'],status='stopped'))
    return rows


def enrich_history(rows):
    folders={
        'q36_q8':('aftd100_qwen36_27b_q8_top10_paired_20261202','aftd100_qwen36_27b_q8_top5_direct_20261204'),
        'q38_q4':('aftd100_qwen38_top10_paired_20261202','aftd100_qwen38_top5_direct_20261202'),
        'q35_q8':('aftd100_qwen35_9b_q8_top10_paired_20261202','aftd100_qwen35_9b_q8_top5_direct_20261202'),
        'q35_q4':('aftd100_qwen35_9b_q4_top10_paired_20261205','aftd100_qwen35_9b_q4_top5_direct_20261202')}
    for r in rows:
        if r['id'].startswith('guard-'):
            mid='q36_q8' if r['model']==Q36 else 'q38_q4'
            base=BASE/'aftd100_shared_guard_20261209/records'/mid
            r['stages']={n:stage_stats(list(base.glob('*/'+n+'.json'))) for n in ['initial','correction']}
            continue
        mid,k,arm=r['id'].split('-',2)
        base=BASE/folders[mid][0]/'records'
        stages={}; values=[];source=None
        if arm in ('direct','screened'):
            if k=='5':base=BASE/folders[mid][1]/'records'
            ns=['assessment'] if k=='5' else ['full_top10'] if arm=='direct' else ['selection','selection_index_retry','screened']
        elif arm=='front':
            base=BASE/'aftd100_prerouting_reuse_baseline_20261207'/mid/('top'+k)/'records';ns=['prerouted']
        elif arm=='facts':
            base=BASE/('aftd100_qwen36_top10_verified_facts_20261209' if mid=='q36_q8' else 'aftd100_qwen38_top10_verified_facts_20261209')/'records';ns=['prerouted']
        elif arm=='a':base=BASE/'aftd100_q36_accuracy_20261210/records/a';ns=['judgment']
        else:
            folder=('aftd100_q36_correction_'+{'c':'c','d':'d','d2_direct':'d2'}[arm]) if mid=='q36_q8' else ('aftd100_q35_q4_direct_d2_20261213' if arm=='d2_direct' else 'aftd100_q35_q4_screened_d2_20261212')
            base=BASE/folder/'records';ns=['audit','patch']
        for name in ns:stages[name]=stage_stats(sorted(base.glob('*/'+name+'.json')))
        for case in sorted(base.glob('*')):
            if not case.is_dir():continue
            records=[read(case/(n+'.json')) for n in ns]
            if not any(x.get('attempts') for x in records):continue
            value=sum(secs(x) for x in records)
            if arm=='front':value+=read(case/'pair.json').get('routing_seconds',0)
            values.append(value)
        if values:
            r['timing']=stats(values);r['stages']=stages;r['estimated_total']=False;r['distribution_unavailable']=False
            r['scope']=r['scope'].split(' 均值来自原网页')[0]+' 本轮合计来自逐例全部已记录尝试。'
            if arm=='front':r['scope']+=' 包含pair记录中的前置处理时间。'
            r['raw_record_directory']=str(base.relative_to(ROOT))
    return rows


def fresh_rows():
    folder=BASE/FRESH
    data=scored(FRESH)
    rows=[]
    stages=group_stages(FRESH,['selection','selection_index_retry','full_top10','screened','audit','patch'])
    folders=sorted((folder/'records').glob('*'))
    stage_values={n:{p.name:secs(read(p/(n+'.json'))) for p in folders} for n in stages}
    for arm,label,ns in [('direct','Top10 直接研判',['full_top10']),('screened','Top10 筛选后初判',['selection','selection_index_retry','screened']),('d2','筛选后＋当前 D2 · 79%',['selection','selection_index_retry','screened','full_top10','audit','patch'])]:
        values=[sum(stage_values[n][p.name] for n in ns) for p in folders if read(p/'final.json')]
        rows.append(result_row('fresh35-'+arm,Q35,'新100例 · 12/14',label,data.get('summary',{}).get(arm),values,
            '含'+ '、'.join({'selection':'证据筛选','selection_index_retry':'筛选索引修复','screened':'筛选后初判','full_top10':'直接提案','audit':'D2独立核验','patch':'P/Q复核'}[n] for n in ns)+'及全部已记录重试。'+('D2需要直接与筛选两份提案。' if arm=='d2' else '')+'检索另列。','/fresh100',
            completed=len(values),stages={n:stages[n] for n in ns}))
    return rows


def optimization_rows():
    rows=[]
    compact='aftd100_q36_d2_compact_20261215'
    d=scored(compact)
    rows.append(result_row('compact100',Q36,'旧100例 · 12/02','D2 原文去重 · 100例',d.get('summary',{}).get('compact_d2'),
        [r['seconds'] for r in d.get('rows',[])],'本轮仅新跑 D2 独立核验＋P/Q复核，含重试；事实提取、M1/A和检索复用。',
        '/experiment-records/'+compact,completed=len(d.get('rows',[])),stages=group_stages(compact,['audit','patch'])))
    pilot='aftd100_q36_d2_latency_20261215'
    d=read(BASE/pilot/'pilot_comparison.json')
    for key,label in [('original','原版 D2'),('single_copy','D2 原文去重'),('concise_output','D2 精简输出')]:
        records=d.get(key,[])
        # This pilot compared categories only; no standalone reference scoring was performed.
        rows.append(result_row('latency-'+key,Q36,'旧批次 · 2例试跑',label+' · 两例试跑',{},[r['wall_seconds'] for r in records],
            '只测 D2；最终类别两例一致，未独立评分，不填准确率。',
            '/experiment-records/'+pilot,n=2,completed=len(records),status='completed_unscored',stages=group_stages(pilot,['audit','patch'],key)))
    for folder,label in [('aftd100_q36_d2_prefix_pilot_20261216','前缀布局一（未命中缓存）'),('aftd100_q36_d2_prefix_checkpoint_pilot_20261216','前缀布局二（缓存命中）')]:
        d=scored(folder)
        for arm,title in [('control','原文去重对照'),('shared_prefix',label)]:
            s=d.get('summary',{}).get(arm,{})
            rows.append(result_row(folder+'-'+arm,Q36,'旧批次 · 2例试跑',title+' · 两例试跑',s,
                [r[arm]['seconds'] for r in d.get('rows',[])],'只测 D2；对照来自同病例历史记录。两例结果不能外推为100例准确率。',
                '/experiment-records/'+folder,n=2,completed=len(d.get('rows',[])),
                stages=group_stages(folder,['audit','patch']) if arm=='shared_prefix' else {}))
    folder='aftd100_q36_d2_json_extract_pilot_20261216'
    d=scored(folder)
    for arm,label in [('control','完整病例 JSON 对照'),('candidate','4B 筛选病例 → JSON → D2')]:
        values=[r['control']['seconds'] if arm=='control' else r['candidate_seconds_including_selector'] for r in d.get('rows',[])]
        rows.append(result_row('json-'+arm,Q36,'旧批次 · 2例试跑',label,{'correct':d['correct'][arm]} if d else {},values,
            '只测 D2；候选含4B选择、27B载入及所有重试；上游M1/A复用。',
            '/experiment-records/'+folder,n=2,completed=len(values),stages=group_stages(folder,['audit','patch']) if arm=='candidate' else {}))
    
    if rows and rows[-1]['id']=='json-candidate':
        rows[-1]['stages']['selector']={**stats([r['selector_seconds'] for r in d.get('rows',[])]),'calls':len(d.get('rows',[]))}
    return rows


def incomplete_attempts():
    rows=[]
    for folder,label in [
        ('aftd100_shared_guard_diagnostic_v1_20261209','共享事实预检 · 诊断v1'),
        ('aftd100_shared_guard_diagnostic_v2_20261210','共享事实预检 · 诊断v2')]:
        base=BASE/folder
        for model in sorted((base/'records').glob('*')):
            if not model.is_dir():continue
            cases=list(model.glob('*'))
            values=[sum(secs(read(case/(n+'.json'))) for n in ['initial','correction']) for case in cases]
            ss={n:stage_stats(list(model.glob('*/'+n+'.json'))) for n in ['initial','correction']}
            rows.append(result_row(folder+'-'+model.name,Q36 if model.name=='q36_q8' else 'Qwen3.8 27B Q4',
                '旧100例 · 12/02',label,{},values,'未完成整批；诊断分支可能复用源记录，各行不可相加。仅计初判和纠错调用。',
                '/experiment-records/'+folder,completed=sum((c/'final.json').exists() for c in cases),
                status=read(base/'progress.json').get('status','stopped'),stages=ss))
    folder='aftd100_q36_d2_json_small_pilot_20261216'
    base=BASE/folder
    ss=group_stages(folder,['audit','patch'])
    values=[secs(read(p/'audit.json'))+secs(read(p/'patch.json')) for p in (base/'records').glob('*') if p.is_dir()]
    rows.append(result_row(folder,Q36,'旧批次 · 2例试跑','4B摘要压缩尝试（暂停，未完成）',{},values,
        '只记录已返回的D2调用；未返回调用与4B上游计时不完整，不能当作完整候选耗时。',
        '/experiment-records/'+folder,n=2,completed=read(base/'progress.json').get('completed_cases',0),
        status=read(base/'progress.json').get('status','paused'),stages=ss))
    return rows


def live():
    folder=BASE/LATEST
    m,p=read(folder/'manifest.json'),dict(read(folder/'progress.json'))
    alive=False
    if p.get('pid'):
        try:os.kill(p['pid'],0);alive=True
        except (ProcessLookupError,PermissionError):pass
    if p.get('status')=='running' and not alive:p['status']='worker_stopped'
    d=scored(LATEST)
    refs={r['case_id']:r for r in d.get('rows',[])}
    rows=[]
    names=['intake','m1','a','audit','patch']
    for item in m.get('inputs',[]):
        cid=item['case_id'];case=folder/'records'/cid
        records={n:read(case/(n+'.json')) for n in names}
        final=read(case/'final.json')
        values={n:(records[n].get('seconds',0) if n=='intake' else secs(records[n])) for n in names}
        rows.append({'case_id':cid,'modules':item['modules'],'terminal':bool(final),'seconds':sum(values.values()),'stages':values,
                     'fitness':(final.get('result') or {}).get('fitness'),'status':final.get('status','pending'),
                     'cached_tokens':sum((a.get('raw_response') or {}).get('prompt_eval_cached_count',0) for a in records['patch'].get('attempts',[])),
                     'reference':refs.get(cid,{}).get('reference')})
    done=[r for r in rows if r['terminal']]
    stages=group_stages(LATEST,['m1','a','audit','patch'])
    stages['intake']={**stats([r['stages']['intake'] for r in rows if (folder/'records'/r['case_id']/'intake.json').exists()])}
    result=result_row('live-prefix100',Q36,'新100例 · 12/14','事实提取 → M1/A → D2 前缀缓存版',d.get('summary',{}).get('d2'),
        [r['seconds'] for r in done],'新跑事实提取、M1、A、D2及已记录重试；复用检索，检索耗时另列。总计含进行中病例已落盘阶段，均值只含已结束病例。',
        '/experiment-records/'+LATEST,completed=len(done),status=p.get('status','pending'),stages=stages)
    result['recorded_so_far']=sum(r['seconds'] for r in rows)
    return {'progress':p,'alive':alive,'completed':len(done),'total':100,'rows':rows,'result':result,
            'budget':read(folder/'budget.json'),'scored':bool(d),'stages':stages}


def augment(rows):
    """Reconstruct recorded model paths, keeping inherited stage cost explicit."""
    profile=read(BASE/'aftd100_q36_d2_latency_20261215/profile.json').get('stages',{})
    facts_paths=list((BASE/'aftd100_qwen36_top10_verified_facts_20261209').glob('**/pair.json'))
    fact_values=[read(p).get('historical_intake_seconds') for p in facts_paths]
    fact_values=[v for v in fact_values if isinstance(v,(float,int))]
    facts=sum(fact_values) if len(fact_values)==100 else None
    m1=profile.get('m1',{}).get('wall_seconds');a=profile.get('a',{}).get('wall_seconds')
    by_id={r['id']:r for r in rows}
    for r in rows:
        r['pipeline_seconds']=None
        r['pipeline_note']='缺少完整前置计时；只展示本轮明确记录的范围。'
        if r['id']=='compact100' and None not in (facts,m1,a,r['timing']['sum']):
            r['pipeline_seconds']=facts+m1+a+r['timing']['sum']
            r['pipeline_note']='事实提取＋M1＋A＋本轮D2；前三阶段为历史记录累计，非本轮端到端墙钟实测；不含检索。'
        elif r['id']=='q36_q8-10-d2_direct' and None not in (facts,m1,a):
            overhead=sum(profile.get(k,{}).get('wall_seconds',0) for k in ['d_audit','d_patch','d2_audit','d2_patch'])
            r['pipeline_seconds']=facts+m1+a+overhead
            r['pipeline_note']='事实提取＋M1＋A＋旧D和D2的实际累计消耗；含早期试错及回放来源，非一次完整新运行；不含检索。'
            r['timing']=stats([overhead/100]*100)
            r['scope']='旧D＋D2实际历史累计消耗，含试错及重试；不是100例从头重跑的耗时。独立计时表为D2新增调用，旧D在原详情中保留。'
            r['estimated_total']=False
            r['distribution_unavailable']=True
        elif r['id']=='live-prefix100':
            r['pipeline_seconds']=r['recorded_so_far']
            r['pipeline_note']='本轮病例输入至最终判断的已落盘耗时累计，含进行中病例已完成阶段；不含复用检索和当前尚未返回的调用。'
        elif r['id'].endswith(('-direct','-screened','-front')) and not r['id'].startswith('guard-'):
            r['pipeline_seconds']=r['timing']['sum']
            r['pipeline_note']='对应方法从病例到研判的阶段累计；不含检索、调用间隔与未完成中断调用。'
        elif r['id'].endswith('-facts'):
            folder='aftd100_qwen36_top10_verified_facts_20261209' if r['id'].startswith('q36') else 'aftd100_qwen38_top10_verified_facts_20261209'
            v=[read(p).get('historical_intake_seconds') for p in (BASE/folder).glob('**/pair.json')]
            if len(v)==100 and all(isinstance(x,(float,int)) for x in v):
                r['pipeline_seconds']=sum(v)+(r['timing']['sum'] or 0)
                r['pipeline_note']='历史事实提取＋本轮M1判断，不含检索；跨次运行阶段累计。'
        elif r['id'] in ('q36_q8-10-a','q36_q8-10-c','q36_q8-10-d') and None not in (facts,m1,a):
            r['pipeline_seconds']=facts+(a if r['id'].endswith('-a') else m1+a+(r['timing']['sum'] or 0))
            r['pipeline_note']='事实提取＋A' if r['id'].endswith('-a') else '事实提取＋M1＋A＋本轮核验'
            r['pipeline_note']+='的历史阶段累计；不含检索，非单次连续墙钟实测。'
        elif r['id'].startswith('q35_q4-10-d2_'):
            direct=by_id.get('q35_q4-10-direct',{}).get('timing',{}).get('sum')
            screened=by_id.get('q35_q4-10-screened',{}).get('timing',{}).get('sum')
            if None not in (direct,screened,r['timing']['sum']):
                r['pipeline_seconds']=direct+screened+r['timing']['sum']
                r['pipeline_note']='历史直接提案＋证据筛选和初判＋本轮D2；跨次阶段累计，不含检索。'
        elif r['id'].startswith('fresh35-'):

            r['pipeline_seconds']=r['timing']['sum']
            r['pipeline_note']='本轮对应方法所需阶段的实际记录总计；检索单独统计。'
    return rows


# Stage dates are fallbacks only; recorded API start times take precedence.
MATRIX_STAGES = {
 'baseline':('原始研判','2026-12-02'),
 'front':('前置分流','2026-12-07'),
 'facts':('事实接入 M1','2026-12-09'),
 'guard':('共享事实预检','2026-12-09'),
 'guard_v1':('预检诊断 v1','2026-12-09'),
 'guard_v2':('预检诊断 v2','2026-12-10'),
 'a':('流程优化 A','2026-12-10'),
 'c':('局部纠错 C','2026-12-10'),
 'd':('双版本复核 D','2026-12-10'),
 'd2':('D2 验证修复','2026-12-11'),
 'q35_screen_d2':('Qwen3.5 筛选后 D2','2026-12-12'),
 'q35_direct_d2':('Qwen3.5 直接 D2','2026-12-13'),
 'fresh_baseline':('新100例 · 初判','2026-12-14'),
 'fresh_d2':('新100例 · 筛选后 D2','2026-12-14'),
 'latency_original':('原版 D2 · 两例计时','2026-12-15'),
 'latency_single_copy':('原文去重 · 两例计时','2026-12-15'),
 'latency_concise_output':('精简输出 · 两例计时','2026-12-15'),
 'compact':('原文去重 · 100例','2026-12-15'),
 'json_small':('4B 摘要压缩尝试','2026-12-16'),
 'json_extract':('4B 筛选 → JSON','2026-12-16'),
 'prefix_one':('前缀布局一','2026-12-16'),
 'prefix_two':('前缀布局二 · 命中缓存','2026-12-16'),
 'fresh_prefix':('新100例 · 前缀缓存','2026-12-16'),
 'fast_cascade':('旧100例 · 核验优先＋4B事实级联重跑','2026-12-17'),
 'fresh_q36_direct':('新100例 · Qwen3.6 Top10直接研判（非级联）','2026-12-19'),
 'fresh_cascade':('新100例 · 审计优先＋4B事实级联','2026-12-24'),
}
ROUTES = ('Top10 · 直接研判','Top10 · 筛选后研判','Top5 · 直接研判')


def matrix_placement(row):
    rid=row['id'];route=ROUTES[0]
    if rid.startswith(('q36_q8-','q38_q4-','q35_q8-','q35_q4-')):
        mid,k,arm=rid.split('-',2)
        route=ROUTES[2] if k=='5' else ROUTES[1] if arm in ('screened','d2_screened') else ROUTES[0]
        stage='baseline' if arm in ('direct','screened') else arm
        if mid=='q35_q4' and arm.startswith('d2_'):
            stage='q35_screen_d2' if arm=='d2_screened' else 'q35_direct_d2'
        elif arm=='d2_direct':stage='d2'
    elif rid.startswith('guard-'):stage='guard'
    elif rid=='compact100':stage='compact'
    elif rid.startswith('latency-'):stage='latency_'+rid.removeprefix('latency-')
    elif rid.startswith('fresh35-'):
        arm=rid.removeprefix('fresh35-')
        route=ROUTES[0] if arm=='direct' else ROUTES[1]
        stage='fresh_d2' if arm=='d2' else 'fresh_baseline'
    elif rid=='live-prefix100':stage='fresh_prefix'
    elif rid=='fast-cascade100':stage='fast_cascade'
    elif rid=='fresh-cascade100':stage='fresh_cascade'
    elif rid=='fresh-q36-verified-direct100':stage='fresh_q36_direct'
    elif rid.startswith('json-'):stage='json_extract'
    elif 'prefix_checkpoint_pilot' in rid:stage='prefix_two'
    elif 'prefix_pilot' in rid:stage='prefix_one'
    elif 'json_small_pilot' in rid:stage='json_small'
    elif 'diagnostic_v1' in rid:stage='guard_v1'
    elif 'diagnostic_v2' in rid:stage='guard_v2'
    else:raise ValueError('Unmapped matrix experiment: '+rid)
    return route,stage


def build_matrix(rows):
    models=[Q36,'Qwen3.8 27B Q4','Qwen3.5 9B Q8',Q35]
    columns={};groups={(m,route):{'model':m,'route':route,'cells':{}} for m in models for route in ROUTES}
    for row in rows:
        route,stage=matrix_placement(row)
        label,fallback=MATRIX_STAGES[stage]
        timestamps=[s['first_started_at'] for s in row.get('stages',{}).values() if s.get('first_started_at')]
        # A saved pilot control shares the candidate's experiment column; it is not a new run.
        if row['id'].endswith('-control') or row['id']=='json-control':timestamps=[]
        # Fresh initial proposals omit start timestamps on the original attempts;
        # later repair timestamps cannot be treated as the start of this stage.
        if stage=='fresh_baseline':timestamps=[]
        column=columns.setdefault(stage,{'id':stage,'label':label,'fallback_date':fallback,'timestamps':[]})
        column['timestamps'].extend(timestamps)
        groups[(row['model'],route)]['cells'].setdefault(stage,[]).append(row['id'])
    tz=timezone(timedelta(hours=8))
    for c in columns.values():
        c['first_started_at']=min(c.pop('timestamps'),default=None)
        if c['first_started_at']:
            dt=datetime.fromisoformat(c['first_started_at']).astimezone(tz)
            c['order_time']=dt.isoformat();c['date_label']=dt.strftime('%m/%d %H:%M')
            c['time_basis']='首次已记录调用 · 北京时间'
        else:
            c['order_time']=c['fallback_date']+'T00:00:00+08:00';c['date_label']=c['fallback_date'][5:].replace('-','/')
            c['time_basis']='实验记录日期 · 未记录首次调用时刻'
    ordered=sorted(columns.values(),key=lambda c:(c['order_time'],list(MATRIX_STAGES).index(c['id'])))
    return {'columns':ordered,'rows':list(groups.values())}


def completed_hundred(row):
    return row.get('n')==100 and row.get('completed')==100 and row.get('status')=='completed'


def retrieval_timing(cohort):
    """Keep cohort-specific retrieval provenance; never substitute another cohort's time."""
    if cohort.startswith('新'):
        path=BASE/FRESH/'retrieval_complete.json'
        r=read(path)
        if r.get('cases')==100 and isinstance(r.get('seconds'),(float,int)):
            return {'seconds':r['seconds'],'cases':100,'basis':'batch_wall',
                    'note':'该批100例整段检索计时，覆盖向量、导航、融合与证据写入；已建知识库索引不重复构建。',
                    'source':str(path.relative_to(ROOT))}
        return {'seconds':None,'cases':100,'basis':'missing','note':'该批次检索记录缺失。'}
    path=BASE/'aftd100_qwen38_top10_paired_20261202'
    calls=path/'navigation/model_calls.jsonl'
    nav=[json.loads(line) for line in calls.read_text().splitlines() if line.strip()] if calls.exists() else []
    embeds=[read(p) for p in (path/'embeddings').glob('*.json')]
    if (len({r.get('case_id') for r in nav})!=100 or len(nav)<300 or not embeds
            or any(not isinstance(r.get('seconds'),(float,int)) for r in nav+embeds)):
        return {'seconds':None,'cases':100,'basis':'missing','note':'旧批次检索计时覆盖不足。'}
    return {'seconds':sum(r['seconds'] for r in nav+embeds),'cases':100,'basis':'recorded_lower_bound',
            'note':'旧批次导航和向量实际调用累计；Top5/Top10复用同一冻结排序。未记录本地融合CPU及调用间隔，因此为已记录下限，非连续墙钟实测。',
            'source':str(calls.relative_to(ROOT)), 'embedding_source':str((path/'embeddings').relative_to(ROOT))}


def aggregate_only(total, n=100):
    # Aggregate batch retrieval cannot establish per-case percentiles.
    return {'n':n,'sum':total,'mean':total/n if total is not None else None,
            'median':None,'p90':None,'max':None}


def include_full_flow(row, retrieval):
    r=dict(row)
    processing=r.get('pipeline_seconds')
    retrieval_seconds=retrieval.get('seconds')
    r['stage_only_timing']=r['timing']
    r['retrieval']=retrieval
    r['processing_pipeline_seconds']=processing
    complete=processing is not None and retrieval_seconds is not None
    total=processing+retrieval_seconds if complete else None
    r['timing']=aggregate_only(total)
    r['full_flow_seconds']=total
    r['pipeline_seconds']=total
    r['timing_complete']=complete
    r['timing_basis']='recorded_lower_bound' if retrieval.get('basis')=='recorded_lower_bound' else 'recorded_stage_sum'
    r['estimated_total']=False
    r['scope']='全流程＝检索＋本方法所需全部已记录后续阶段（包括复用上游及重试）。其中后续阶段说明：'+r.get('pipeline_note','')+' 检索说明：'+retrieval.get('note','')
    r['pipeline_note']='含检索的全流程阶段累计；复用阶段按原始记录补入，不重复计费。'
    if r['id']=='q36_q8-10-d2_direct':
        r['scope']+=' 95%原D2包含旧D研发试错与响应回放源，属于历史累计，不能当成一次从头运行的时长。'
    r['full_flow_components']={
        'retrieval_total':aggregate_only(retrieval_seconds),
        'processing_total':aggregate_only(processing),
        'full_flow_total':aggregate_only(total),
    }
    return r


def fast_completed(fresh=False):
    folder=BASE/('fresh100_q36_fast_cascade_20261224' if fresh else 'aftd100_fast_cascade_20261217')
    if read(folder/'inference_complete.json').get('cases')!=100:return None
    result=read(folder/'results.json')
    if len(result.get('rows',[]))!=100:return None
    summary=result.get('summary',{}).get('cascade')
    if not summary:return None
    times=[r['seconds'] for r in result['rows']]
    stages=group_stages(folder.name,['audit','m1','a','patch'])
    packs={n:[read(p) for p in folder.glob('records/*/'+n+'.json')] for n in ['retrieval','intake']}
    for n,records in packs.items():stages[n]=stats([r['seconds'] for r in records])
    row=result_row('fresh-cascade100' if fresh else 'fast-cascade100',Q36,'新100例 · 12/14' if fresh else '旧100例 · 12/02','Top10 · 核验优先＋4B事实级联',summary,times,
        '本轮逐例重新检索至最终判断的实际墙钟耗时，包含全部模型载入、切换、升级、重试及调用间隔。该协议含独立审计优先、审计提前结束，以及复杂病例的M1/A/PQ升级；未复用旧检索、事实、提案或预测。',
        '/fresh-cascade100' if fresh else '/fast-cascade100',completed=100,stages=stages)
    total=sum(times);retrieval=sum(r['seconds'] for r in packs['retrieval'])
    row.update(full_flow_seconds=total,pipeline_seconds=total,processing_pipeline_seconds=total-retrieval,
               timing_complete=True,timing_basis='fresh_complete_wall',estimated_total=False,
               pipeline_note='本轮从检索到判断的逐例墙钟实测，未叠加历史阶段或重复检索。',
               full_flow_components={'retrieval_total':stages['retrieval'],'processing_total':aggregate_only(total-retrieval),
                                     'full_flow_total':row['timing']})
    if fresh:
        row.update(timing_basis='resumed_recorded_segments',
                   pipeline_note='逐例已记录全流程耗时累计，包含检索、事实处理、审计、M1/A、P/Q及已落盘重试；断点续跑累加保存阶段，不含暂停等待。中断未返回的调用无完整计时，不能当成整次实验连续墙钟或全部资源消耗。')
        row['scope']='按旧100例审计优先级联协议运行新100例；仅在100例终端记录齐全后独立评分，技术失败计入100例分母。'+row['pipeline_note']
    return row

def fresh_q36_direct_completed():
    folder=BASE/FRESH_Q36_DIRECT; result=read(folder/'results.json')
    if read(folder/'inference_complete.json').get('cases')!=100 or len(result.get('rows',[]))!=100:return None
    summary=result.get('summary',{}); times=[r['seconds'] for r in result['rows'] if r.get('seconds') is not None]
    retrieval=result.get('retrieval_seconds'); total=sum(times)+(retrieval or 0)
    row=result_row('fresh-q36-verified-direct100',Q36,'新100例 · 12/14','Top10 · 直接研判（非级联） · 4B事实校验',summary,times,
        '新100例从检索、4B事实来源校验到Qwen3.6 Top10直接研判的完整重跑；本协议不包含旧100例级联中的独立审计、M1/A升级、P/Q复核或审计提前结束。',
        '/fresh-q36-verified-direct100',completed=100,stages={},retrieval_seconds=retrieval)
    # This row is appended after the normal include_full_flow pass below. Keep
    # its displayed timing aligned with the main table: the direct pipeline
    # timer is per-case processing, while retrieval is a separate batch wall
    # clock that must still be included in the full-flow total.
    row['timing'] = aggregate_only(total)
    row.update(full_flow_seconds=total,pipeline_seconds=total,
               processing_pipeline_seconds=sum(times),timing_complete=retrieval is not None,
               timing_basis='fresh_complete_wall',estimated_total=False,
               pipeline_note='含检索、4B事实校验、直接研判及重试。',
               full_flow_components={'retrieval_total':aggregate_only(retrieval),'processing_total':aggregate_only(sum(times)),
                                     'full_flow_total':aggregate_only(total)})
    return row


def snapshot(legacy):
    now=time.monotonic()
    if not _CACHE.get('static') or now-_CACHE['static'][0]>60:
        legacy=legacy() if callable(legacy) else legacy
        _CACHE['static']=(now,enrich_history(historical(legacy))+fresh_rows()+optimization_rows()+incomplete_attempts())
    active=live()
    # Make new row dictionaries: never mutate cached nested source data.
    rows=augment([dict(r) for r in _CACHE['static'][1]]+[active['result']])
    retrieval=read(BASE/FRESH/'retrieval_complete.json')
    cohort_retrieval={key:retrieval_timing(key) for key in ['旧100例','新100例']}
    rows=[include_full_flow(r,cohort_retrieval['新100例' if r['cohort'].startswith('新') else '旧100例']) for r in rows if completed_hundred(r)]
    completed_fast=fast_completed()
    if completed_fast:rows.append(completed_fast)
    completed_fresh_cascade=fast_completed(fresh=True)
    if completed_fresh_cascade:rows.append(completed_fresh_cascade)
    completed_fresh_direct=fresh_q36_direct_completed()
    if completed_fresh_direct:rows.append(completed_fresh_direct)
    return {'server_time':datetime.now(timezone.utc).isoformat(),'rows':rows,'live':active,'fast_run':read(BASE/'aftd100_fast_cascade_20261217/progress.json'),
            'fresh_q36_direct_run':read(BASE/FRESH_Q36_DIRECT/'progress.json'),
            'fresh_cascade_run':read(BASE/'fresh100_q36_fast_cascade_20261224/progress.json'),
            'matrix':build_matrix(rows),'retrieval':retrieval,'cohort_retrieval':cohort_retrieval,'baseline':'2026-12-10 12:59（北京时间）所用总览框架继续保留；后续实验合并于同页。',
            'baseline_evidence':'保留当前总览与历史详情；未发现该分钟的独立静态快照，不能证明像素级还原。'}


def case_detail(cid):
    folder=BASE/LATEST
    if cid not in {r['case_id'] for r in read(folder/'manifest.json').get('inputs',[])}:return {}
    base=read(folder/'inputs'/cid/'top10.json')
    obj={'case_id':cid,'case_text':base.get('nurse_note'),'evidence':base.get('guideline_evidence'),
         **{n:read(folder/'records'/cid/(n+'.json')) for n in ['intake','m1','a','audit','patch','final']}}
    score=next((r for r in scored(LATEST).get('rows',[]) if r['case_id']==cid),None)
    if score:obj['post_run_score']=score
    return obj

HTML=(Path(__file__).parent/'templates/experiment_observatory.html').read_text(encoding='utf-8')
