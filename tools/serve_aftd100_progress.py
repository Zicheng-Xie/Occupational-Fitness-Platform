"""Read-only progress and post-run scoring results; never reads source gold files."""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from tools import fresh_cascade_dashboard as fresh_cascade
from tools import fast_cascade_dashboard as fast_cascade
from tools import experiment_observatory as observatory
from tools import fresh100_dashboard as fresh100
from tools import aftd100_prerouting_dashboard as prerouting
from tools import aftd100_verified_facts_dashboard as verified_facts
from tools import aftd100_verified_facts_qwen38_dashboard as verified_facts_q38
from tools import aftd100_shared_guard_dashboard as shared_guard
from tools import aftd100_q36_accuracy_dashboard as q36_accuracy
from tools import aftd100_q36_correction_dashboard as q36_correction
from tools import aftd100_unified_comparison as unified
from tools import aftd100_q36_comparative_dashboard as q36_comparative
from tools import aftd100_q36_repaired_dashboard as q36_repaired
from tools import aftd100_q35_screened_d2_dashboard as q35_screened_d2
from tools import aftd100_q35_direct_d2_dashboard as q35_direct_d2

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/experiments/aftd100_qwen38_top10_paired_20261202'
TOP5=OUT.parent/'aftd100_qwen38_top5_direct_20261202'
Q9=OUT.parent/'aftd100_qwen35_9b_q8_top10_paired_20261202'
Q9TOP5=OUT.parent/'aftd100_qwen35_9b_q8_top5_direct_20261202'
Q4TOP5=OUT.parent/'aftd100_qwen35_9b_q4_top5_direct_20261202'
Q4=OUT.parent/'aftd100_qwen35_9b_q4_top10_paired_20261205'
Q36=OUT.parent/'aftd100_qwen36_27b_q8_top10_paired_20261202'
Q36TOP5=OUT.parent/'aftd100_qwen36_27b_q8_top5_direct_20261204'
SERIAL=OUT.parent/'aftd100_serial_queue_20261203'
FAILED6=OUT.parent/'aftd100_failed6_retry_20261203'
FAILED7=OUT.parent/'aftd100_q4_top10_failed7_retry_20261206'

def read(path,default=None):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError,json.JSONDecodeError):return default

def attempt_seconds(record):
    values=[a['seconds'] for a in record.get('attempts',[]) if isinstance(a.get('seconds'),(int,float)) and a['seconds']>=0]
    return sum(values) if values else None

def scoring_results():
    # Post-run labels are shown only after the inference completion marker.
    return read(OUT/'results.json',{}) if (OUT/'inference_complete.json').exists() else {}

def top5_scoring():
    if read(TOP5/'retry_state.json',{}).get('status') in {'running','awaiting_score'}:return {}
    return read(TOP5/'results.json',{}) if (TOP5/'inference_complete.json').exists() else {}

def retry_pending(directory):
    return read(directory/'retry_failed6_state.json',{}).get('status') in {'running','awaiting_score'}

def failed_retry_snapshot(directory=FAILED6):
    state=read(directory/'progress.json',{});manifest=read(directory/'manifest.json',{});jobs=[]
    for j in manifest.get('jobs',[]):
        record=read(ROOT/j['record'],{});old=read(ROOT/j['original_failure'],{});attempts=record.get('attempts',[])
        jobs.append({'group':j['group'],'case_id':j['case_id'],'model':j['model'],'status':record.get('status'),'valid':record.get('result') is not None,
                     'new_attempts':max(0,len(attempts)-len(old.get('attempts',[]))),
                     'max_output_tokens':max([record.get('retry_protocol',{}).get('retry_output_tokens',1536)]+[a.get('request',{}).get('options',{}).get('num_predict',0) for a in attempts])})
    return {**state,'jobs':jobs,'valid':sum(j['valid'] for j in jobs),'total':len(jobs),'pending_groups':[g for g,p in [('q9',Q9),('q4',Q4TOP5),('q36',Q36)] if retry_pending(p)]}

def q9_scoring(directory=Q9):
    if (directory/'inference_complete.json').exists():
        results=read(directory/'results.json',{})
        if retry_pending(directory) and results:
            results['partial']=True;results.get('summary',{}).pop('full_top10',None);results['paired_changes']=None
            for row in results.get('rows',[]):row.get('arms',{}).setdefault('full_top10',{})['fitness']=None
        if directory==Q4 and read(FAILED7/'progress.json',{}).get('status') in {'running','prepared','scoring','paused','stopped','scoring_failed'}:
            results['partial']=True;results['summary']={};results['paired_changes']=None
        return results
    if directory in (Q36,Q4) and (directory/'full_top10_inference_complete.json').exists():
        direct=read(directory/'full_top10/results.json',{})
        if direct:return {'partial':True,'summary':{'full_top10':direct['summary']},'rows':[{'case_id':r['case_id'],'reference':r['reference'],'arms':{'full_top10':{'fitness':r['fitness']},'screened':{'fitness':None}}} for r in direct['rows']]}
    return {}

def q9_top5_scoring(path=Q9TOP5):
    if read(path/'retry_state.json',{}).get('status') in {'running','awaiting_score'}:return {}
    if retry_pending(path):return {}
    return read(path/'results.json',{}) if (path/'inference_complete.json').exists() else {}

def q9_top5_snapshot(path=Q9TOP5):
    manifest=read(path/'manifest.json',{});results=q9_top5_scoring(path);scored={r['case_id']:r for r in results.get('rows',[])}
    rows=[];counts=dict(returned=0,review=0,failed=0,running=0);latest=0
    for job in manifest.get('jobs',[]):
        record_path=path/'records'/job['case_id']/'assessment.json';record=read(record_path,{})
        if record_path.exists():latest=max(latest,record_path.stat().st_mtime)
        valid=record.get('result') is not None;state=record.get('status','pending')
        row={'case_id':job['case_id'],'status':state,'valid':valid,'seconds':attempt_seconds(record),
             'fitness':(record.get('result') or {}).get('fitness'),'matches_reference':scored.get(job['case_id'],{}).get('matches_reference')}
        rows.append(row);counts['returned']+=valid;counts['review']+=state=='requires_review';counts['failed']+=state=='failed' and not valid;counts['running']+=state=='running'
    times=[r['seconds'] for r in rows if r['valid'] and r['seconds'] is not None]
    return {'started':bool(manifest),'model':manifest.get('model'),'rows':rows,'counts':counts,'progress':read(path/'progress.json',{}),
            'inference_complete':(path/'inference_complete.json').exists(),'scoring_complete':bool(results),'summary':results.get('summary'),
            'latest_record_timestamp':latest,'completion':read(path/'completion_status.json',{}),
            'retry':read(path/'retry_state.json',{}),'timing':{'sample_count':len(times),'average_seconds':sum(times)/len(times) if times else None}}

def q9_snapshot(directory=Q9):
    manifest=read(directory/'manifest.json',{});results=q9_scoring(directory);scored={r['case_id']:r for r in results.get('rows',[])}
    active=read(directory/'active.json',{});alive=False
    if not (directory/'inference_complete.json').exists() and isinstance(active.get('pid'),int):
        try:os.kill(active['pid'],0);alive=True
        except (ProcessLookupError,PermissionError):pass
    counts={k:dict(returned=0,review=0,failed=0,running=0) for k in ['selection','screened','full_top10']}
    rows=[];latest=0;kept=removed=0
    for job in manifest.get('jobs',[]):
        folder=directory/'records'/job['query_id'];row={'case_id':job['case_id'],'reference':scored.get(job['case_id'],{}).get('reference')}
        for stage in counts:
            path=folder/(stage+'.json');record=read(path,{})
            if path.exists():latest=max(latest,path.stat().st_mtime)
            valid=record.get('selections') is not None if stage=='selection' else record.get('result') is not None
            seconds=attempt_seconds(record)
            if stage=='selection' and record.get('index_retry_record')=='selection_index_retry.json':
                extra=attempt_seconds(read(folder/'selection_index_retry.json',{}))
                if extra is not None:seconds=(seconds or 0)+extra
            state=record.get('status','pending')
            if alive and active.get('case_id')==job['case_id'] and active.get('stage')==stage and not valid:state='running'
            fitness=(record.get('result') or {}).get('fitness')
            row[stage]={'status':state,'valid':valid,'seconds':seconds,'fitness':fitness,
                'matches_reference':fitness==row['reference'] if stage!='selection' and row['reference'] is not None and valid and stage in results.get('summary',{}) else None}
            counts[stage]['returned']+=bool(valid);counts[stage]['failed']+=state=='failed' and not valid
            counts[stage]['review']+=state=='requires_review';counts[stage]['running']+=state=='running'
            if stage=='selection' and valid:
                choices=record['selections'];row.update(kept=sum(s['keep'] for s in choices),removed=sum(not s['keep'] for s in choices),retrieved=len(choices));kept+=row['kept'];removed+=row['removed']
        row['processing_seconds']=sum(row[s]['seconds'] for s in counts) if all(row[s]['valid'] and row[s]['seconds'] is not None for s in counts) else None
        rows.append(row)
    stage_times={}
    for stage in counts:
        times=[r[stage]['seconds'] for r in rows if r[stage]['valid'] and r[stage]['seconds'] is not None]
        stage_times[stage]={'sample_count':len(times),'average_seconds':sum(times)/len(times) if times else None}
    times=[r['processing_seconds'] for r in rows if r['processing_seconds'] is not None]
    return {'started':bool(manifest),'model':manifest.get('model'),'counts':counts,'rows':rows,'kept':kept,'removed':removed,
        'paired_returned':sum(r['screened']['valid'] and r['full_top10']['valid'] for r in rows),
        'timing':{'sample_count':len(times),'average_case_seconds':sum(times)/len(times) if times else None,'stages':stage_times},
        'active':active,'progress':read(directory/'progress.json',{}),'latest_record_timestamp':latest,
        'inference_complete':(directory/'inference_complete.json').exists(),'scoring_complete':bool(results) and not results.get('partial',False),
        'completion':read(directory/'completion_status.json',{}),'summary':results.get('summary'),'paired_changes':results.get('paired_changes')}

def snapshot():
    manifest=read(OUT/'manifest.json',{})
    results=scoring_results()
    top5_results=top5_scoring()
    top5_cases={r['case_id']:r for r in top5_results.get('rows',[])}
    scored_cases={r['case_id']:r for r in results.get('rows',[])}
    rows=[];counts={k:dict(returned=0,review=0,failed=0,running=0) for k in ['selection','screened','full_top10','full_top5']}
    latest=0;kept=removed=0
    for job in manifest.get('jobs',[]):
        folder=OUT/'records'/job['query_id'];row={'case_id':job['case_id']}
        for stage in counts:
            path=TOP5/'records'/job['case_id']/'assessment.json' if stage=='full_top5' else folder/(stage+'.json');record=read(path,{})
            if path.exists():latest=max(latest,path.stat().st_mtime)
            valid=record.get('selections') is not None if stage=='selection' else record.get('result') is not None
            state=record.get('status','pending')
            seconds=attempt_seconds(record)
            if stage=='selection' and record.get('index_retry_record')=='selection_index_retry.json':
                retry_seconds=attempt_seconds(read(folder/'selection_index_retry.json',{}))
                if retry_seconds is not None:seconds=(seconds or 0)+retry_seconds
            row[stage]={'status':state,'valid':valid,'seconds':seconds,'fitness':(record.get('result') or {}).get('fitness'),'warnings':(record.get('result') or {}).get('validation_warnings',[]),'retry':record.get('retry_protocol')}
            counts[stage]['returned']+=bool(valid)
            counts[stage]['review']+=state=='requires_review'
            counts[stage]['failed']+=state=='failed' and not valid
            counts[stage]['running']+=state=='running'
            if stage=='selection' and valid:
                choices=record['selections'];row.update(kept=sum(x['keep'] for x in choices),removed=sum(not x['keep'] for x in choices),retrieved=len(choices));kept+=row['kept'];removed+=row['removed']
        legacy_stages=('selection','screened','full_top10')
        row['processing_seconds']=sum(row[s]['seconds'] for s in legacy_stages) if all(row[s]['valid'] and row[s]['seconds'] is not None for s in legacy_stages) else None
        scored_case=scored_cases.get(job['case_id'],{})
        row['reference']=scored_case.get('reference')
        for arm in ('screened','full_top10'):
            row[arm]['matches_reference']=row[arm]['fitness']==row['reference'] if row['reference'] is not None and row[arm]['valid'] else None
        row['full_top5']['matches_reference']=top5_cases.get(job['case_id'],{}).get('matches_reference')
        rows.append(row)
    durations=[r['processing_seconds'] for r in rows if r['processing_seconds'] is not None]
    stages={}
    for stage in counts:
        times=[r[stage]['seconds'] for r in rows if r[stage]['valid'] and r[stage]['seconds'] is not None]
        stages[stage]={'sample_count':len(times),'average_seconds':sum(times)/len(times) if times else None}
    average=sum(durations)/len(durations) if durations else None
    timing={'sample_count':len(durations),'average_case_seconds':average,'cases_per_model_hour':3600/average if average else None,
        'stages':stages,'definition':'筛选＋筛选后研判＋Top10直接研判的实际调用耗时累计，含重试；不含检索、排队及调用间隔。仅统计三阶段均返回有效结果且有计时的病例。'}
    completed=bool((OUT/'inference_complete.json').exists());scored=bool(results)
    top5_progress=read(TOP5/'progress.json',{})
    top5_started=(TOP5/'manifest.json').exists()
    summary=dict(results.get('summary',{}))
    if top5_results:summary['full_top5']=top5_results['summary']
    active=read(OUT/'active.json',{})
    if top5_started and not top5_results:active={**top5_progress,'stage':'full_top5','case_id':top5_progress.get('case_id')}
    q9=q9_snapshot();q4=q9_snapshot(Q4);q36=q9_snapshot(Q36);q36top5=q9_top5_snapshot(Q36TOP5)
    q36bycase={r['case_id']:r for r in q36top5['rows']}
    for row in q36['rows']:row['full_top5']=q36bycase.get(row['case_id'],{'status':'pending','valid':False,'seconds':None,'fitness':None,'matches_reference':None})
    q9top5=q9_top5_snapshot();q4top5=q9_top5_snapshot(Q4TOP5);
    q4bycase={r['case_id']:r for r in q4top5['rows']}
    for row in q4['rows']:row['full_top5']=q4bycase.get(row['case_id'],{'status':'pending','valid':False,'seconds':None,'fitness':None,'matches_reference':None})
    q4['sequence']=read(Q4/'sequence.json',{})
    by_case={r['case_id']:r for r in q9top5['rows']}
    for row in q9['rows']:
        row['full_top5']=by_case.get(row['case_id'],{'status':'pending','valid':False,'seconds':None,'fitness':None,'matches_reference':None})
    if q9['started'] and not q9['scoring_complete']:active={**q9['active'],'model':q9['model']}
    elif q9top5['started'] and not q9top5['scoring_complete']:active={**q9top5['progress'],'stage':'q9_top5','model':q9top5['model']}
    latest=max(latest,q9['latest_record_timestamp'],q9top5['latest_record_timestamp'],q4top5['latest_record_timestamp'],q36['latest_record_timestamp'],q36top5['latest_record_timestamp'],q4['latest_record_timestamp'])
    return {'server_time':datetime.now(timezone.utc).isoformat(),'latest_record_at':datetime.fromtimestamp(latest,timezone.utc).isoformat() if latest else None,
        'model':manifest.get('model'),'method':manifest.get('method'),'counts':counts,'rows':rows,'timing':timing,
        'case_count':len(rows),'retrieval_completed':len(list((OUT/'rankings').glob('*.json'))),'retrieval_total':150,
        'paired_returned':sum(r['screened']['valid'] and r['full_top10']['valid'] for r in rows),
        'kept':kept,'removed':removed,'active':active,'progress':read(OUT/'progress.json',{}),
        'inference_complete':completed,'scoring_complete':scored,'completion':read(OUT/'completion_status.json',{}),
        'summary':summary or None,'paired_changes':results.get('paired_changes'),
        'prerouting_queue':read(prerouting.OUT/'progress.json',{}),
        'verified_facts_progress':read(verified_facts.OUT/'progress.json',{}),
        'verified_facts_q38_progress':read(verified_facts_q38.OUT/'progress.json',{}),
        'shared_guard_progress':read(shared_guard.OUT/'progress.json',{}),
        'q36_accuracy_progress':read(q36_accuracy.OUT/'progress.json',{}),
        'top5':{'started':top5_started,'progress':top5_progress,'inference_complete':(TOP5/'inference_complete.json').exists(),
                'scoring_complete':bool(top5_results),'completion':read(TOP5/'completion_status.json',{}),'retry':read(TOP5/'retry_state.json',{})},
        'failed7_retry':failed_retry_snapshot(FAILED7),'failed_retry':failed_retry_snapshot(),'serial_queue':read(SERIAL/'progress.json',{}),'q9':q9,'q9top5':q9top5,'q4top5':q4top5,'q4':q4,'q36':q36,'q36top5':q36top5,'all_scoring_complete':(q4['scoring_complete'] if q4['started'] else True) and (q36top5['scoring_complete'] if q36top5['started'] else True) and (q36['scoring_complete'] if q36['started'] else True) and (q4top5['scoring_complete'] if q4top5['started'] else True) and scored and (bool(top5_results) if top5_started else True) and (q9['scoring_complete'] if q9['started'] else True) and (q9top5['scoring_complete'] if q9top5['started'] else True)}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/fresh-cascade100':
            return self.send(fresh_cascade.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/fresh-cascade100':
            return self.send(json.dumps(fresh_cascade.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/fast-cascade100':
            return self.send(fast_cascade.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/fast-cascade100':
            return self.send(json.dumps(fast_cascade.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/fresh100':
            return self.send(fresh100.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/fresh100':
            return self.send(json.dumps(fresh100.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/fresh100/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(fresh100.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/q35-direct-d2':
            return self.send(q35_direct_d2.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q35-direct-d2':
            return self.send(json.dumps(q35_direct_d2.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q35-direct-d2/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q35_direct_d2.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/workflow-guide':
            return self.send((ROOT/'docs/d2-workflow-guide.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/q35-screened-d2':
            return self.send(q35_screened_d2.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q35-screened-d2':
            return self.send(json.dumps(q35_screened_d2.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q35-screened-d2/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q35_screened_d2.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/q36-repaired':
            return self.send(q36_repaired.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q36-repaired':
            return self.send(json.dumps(q36_repaired.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q36-repaired/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q36_repaired.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/q36-comparative':
            return self.send(q36_comparative.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q36-comparative':
            return self.send(json.dumps(q36_comparative.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q36-comparative/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q36_comparative.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path in ('/unified-comparison', '/experiments'):
            return self.send(observatory.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/legacy-unified-comparison':
            return self.send(unified.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/experiment-observatory':
            return self.send(json.dumps(observatory.snapshot(lambda: unified.snapshot(snapshot())),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/experiment-observatory/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(observatory.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/experiment-records/([a-zA-Z0-9_]+)',path)
        if match:
            directory=OUT.parent/match.group(1)
            result=observatory.scored(match.group(1))
            return self.send(json.dumps({'manifest':observatory.read(directory/'manifest.json'),'progress':observatory.read(directory/'progress.json'),'results':result},ensure_ascii=False,indent=2).encode(),'application/json; charset=utf-8')
        if path=='/api/unified-comparison':
            return self.send(json.dumps(unified.snapshot(snapshot()),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/weekly-progress':
            return self.send((OUT/'weekly_progress.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/q36-correction':
            return self.send(q36_correction.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q36-correction':
            return self.send(json.dumps(q36_correction.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q36-correction/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q36_correction.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/q36-accuracy':
            return self.send(q36_accuracy.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/q36-accuracy':
            return self.send(json.dumps(q36_accuracy.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/q36-accuracy/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(q36_accuracy.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/shared-guard':
            return self.send(shared_guard.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/shared-guard':
            return self.send(json.dumps(shared_guard.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/shared-guard/case/(q36_q8|q38_q4)/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(shared_guard.case_detail(*match.groups()),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/verified-facts-qwen38':
            return self.send(verified_facts_q38.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/verified-facts-qwen38':
            return self.send(json.dumps(verified_facts_q38.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/verified-facts-qwen38/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(verified_facts_q38.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/verified-facts':
            return self.send(verified_facts.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/verified-facts':
            return self.send(json.dumps(verified_facts.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/verified-facts/case/(CASE-[A-F0-9]{8})',path)
        if match:
            return self.send(json.dumps(verified_facts.case_detail(match.group(1)),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/prerouting':
            return self.send(prerouting.HTML.encode('utf-8'),'text/html; charset=utf-8')
        if path=='/api/prerouting':
            return self.send(json.dumps(prerouting.snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        match=re.fullmatch(r'/api/prerouting/case/(q35_q8|q35_q4|q36_q8|q38_q4)/(5|10)/(CASE-[A-F0-9]{8})',path)
        if match:
            mid,k,cid=match.groups()
            return self.send(json.dumps(prerouting.case_detail(mid,int(k),cid),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path in ('/','/live.html'):
            return self.send((OUT/'live.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/status':return self.send(json.dumps(snapshot(),ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if re.fullmatch(r'/api/case/CASE-[A-F0-9]{8}',path):
            cid=path.rsplit('/',1)[-1];folder=OUT/'records'/('CASE:'+cid)
            if not folder.is_dir():return self.send_error(404)
            obj={k:read(folder/(k+'.json'),{}) for k in ['input','selection','screened','full_top10']}
            obj['full_top5']=read(TOP5/'records'/cid/'assessment.json',{})
            obj['top5_input']=read(TOP5/'records'/cid/'input.json',{})
            qfolder=Q9/'records'/('CASE:'+cid)
            obj['q9']={k:read(qfolder/(k+'.json'),{}) for k in ['input','selection','screened','full_top10']}
            obj['q9']['full_top5']=read(Q9TOP5/'records'/cid/'assessment.json',{})
            obj['q9']['top5_input']=read(Q9TOP5/'records'/cid/'input.json',{})
            obj['q4']={'input':read(Q4TOP5/'records'/cid/'input.json',{}),'assessment':read(Q4TOP5/'records'/cid/'assessment.json',{})}
            q4folder=Q4/'records'/('CASE:'+cid)
            obj['q4']['top10']={k:read(q4folder/(k+'.json'),{}) for k in ['input','selection','screened','full_top10']}
            four10=next((r for r in q9_scoring(Q4).get('rows',[]) if r['case_id']==cid),None)
            if four10:obj['q4']['top10']['scoring']={'reference':four10['reference'],'matches_reference':{a:four10['arms'][a]['fitness']==four10['reference'] if four10['arms'][a]['fitness'] else None for a in ('screened','full_top10')}}
            four=next((r for r in q9_top5_scoring(Q4TOP5).get('rows',[]) if r['case_id']==cid),None)
            if four:obj['q4']['scoring']={'reference':four['reference'],'matches_reference':four['matches_reference']}
            folder36=Q36/'records'/('CASE:'+cid)
            obj['q36']={k:read(folder36/(k+'.json'),{}) for k in ['input','selection','screened','full_top10']}
            obj['q36']['full_top5']=read(Q36TOP5/'records'/cid/'assessment.json',{})
            obj['q36']['top5_input']=read(Q36TOP5/'records'/cid/'input.json',{})
            thirtysix5=next((r for r in q9_top5_scoring(Q36TOP5).get('rows',[]) if r['case_id']==cid),None)
            if thirtysix5:obj['q36']['top5_scoring']={'reference':thirtysix5['reference'],'matches_reference':thirtysix5['matches_reference']}
            thirtysix=next((r for r in q9_scoring(Q36).get('rows',[]) if r['case_id']==cid),None)
            if thirtysix:obj['q36']['scoring']={'reference':thirtysix['reference'],'matches_reference':{a:thirtysix['arms'][a]['fitness']==thirtysix['reference'] if thirtysix['arms'][a]['fitness'] else None for a in ('screened','full_top10')}}
            nine=next((r for r in q9_scoring().get('rows',[]) if r['case_id']==cid),None)
            if nine:obj['q9']['scoring']={'reference':nine['reference'],'matches_reference':{a:nine['arms'][a]['fitness']==nine['reference'] if nine['arms'][a]['fitness'] else None for a in ('screened','full_top10')}}
            nine5=next((r for r in q9_top5_scoring().get('rows',[]) if r['case_id']==cid),None)
            if nine5:
                obj['q9'].setdefault('scoring',{'reference':nine5['reference'],'matches_reference':{'screened':None,'full_top10':None}})
                obj['q9']['scoring']['matches_reference']['full_top5']=nine5['matches_reference']
            scored=next((r for r in scoring_results().get('rows',[]) if r['case_id']==cid),None)
            if scored:
                obj['scoring']={'reference':scored['reference'],'matches_reference':{arm:(obj[arm].get('result') or {}).get('fitness')==scored['reference'] if obj[arm].get('result') else None for arm in ('screened','full_top10')}}
                five=next((r for r in top5_scoring().get('rows',[]) if r['case_id']==cid),{})
                obj['scoring']['matches_reference']['full_top5']=five.get('matches_reference')
            return self.send(json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
        if path=='/report':
            self.send_response(303);self.send_header('Location','/#results');self.send_header('Cache-Control','no-store');self.send_header('Content-Length','0');self.end_headers();return
        return self.send_error(404)
    def send(self,body,mime):
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8786);args=parser.parse_args()
    print(f'http://127.0.0.1:{args.port}/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
