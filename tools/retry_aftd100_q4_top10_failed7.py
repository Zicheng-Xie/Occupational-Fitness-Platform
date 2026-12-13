"""Serial failed-only recovery; references are read only by separate score processes."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
import signal
import subprocess
import sys
from time import perf_counter
from tools import run_aftd100_paired as base
from tools.run_aftd100_serial_queue import unload
from tools.run_aftd100_qwen36_serial_stage import protect

ROOT=base.ROOT
OUT=ROOT/'outputs/experiments/aftd100_q4_top10_failed7_retry_20261206'
SERIAL=OUT.parent/'aftd100_serial_queue_20261203'
GROUPS=[
 {'id':'direct','name':'9B Q4 Top10直接研判','folder':'aftd100_qwen35_9b_q4_top10_paired_20261205','arm':'full_top10','model':'qwen3.5:9b-q4_K_M','score_commands':[]},
 {'id':'screened','name':'9B Q4 Top10筛选后研判','folder':'aftd100_qwen35_9b_q4_top10_paired_20261205','arm':'screened','model':'qwen3.5:9b-q4_K_M','score_commands':[['tools.run_aftd100_qwen35_9b_q4_serial_stage','--arm','full_top10','--score-only'],['tools.run_aftd100_qwen35_9b_q4_top10','--score-only']]}
]
read=base.read;save=base.save;pin=base.paired.pin
child=None
FORMAT_REPAIR="Output-format repair: Return only concise JSON matching the unchanged schema. Do not include self-dialogue, repeated planning, or private reasoning inside any field. Keep explanation within2500 characters and each check comment concise. Respect all schema length and array limits. This feedback does not supply any clinical answer or change the assessment rules."

def now():return datetime.now(timezone.utc).isoformat()
def groupdir(g):return OUT.parent/g['folder']
def paused():return (OUT/'pause.request').exists() or (SERIAL/'pause.request').exists()
def progress(status,**extra):save(OUT/'progress.json',{'status':status,'updated_at':now(),**extra})

def prepare():
    if (OUT/'manifest.json').exists():return read(OUT/'manifest.json')
    assert read(SERIAL/'progress.json')['status']=='completed','Finish the original queue first'
    jobs=[]
    for g in GROUPS:
        folder=groupdir(g);m=read(folder/'manifest.json')
        for j in m['jobs']:
            recorddir=folder/'records'/j.get('query_id',j['case_id']);path=recorddir/(g['arm']+'.json')
            r=read(path)
            if r.get('status')!='failed' or r.get('result') is not None:continue
            source=recorddir/'input.json';payload=read(source)
            assert pin(source)==j['input_sha256']
            if g['arm']=='screened':
                units={u['source_id']:u for u in read(base.CORPUS)['units']}
                payload=base.core.filtered_payload(payload,read(recorddir/'selection.json')['selections'],units)
                source=OUT/'inputs'/(j['case_id']+'_screened.json');save(source,payload)
            assert payload==r['payload']
            request=base.core.judge.build_request(payload,g['model'],m['context'])
            assert request==r['request'] and r['model_digest']==m['model_digest']
            archive=recorddir/'failed_attempts'/(g['arm']+'_before_failed7_retry_20261206.json')
            archive.parent.mkdir(exist_ok=True);archive.write_bytes(path.read_bytes())
            jobs.append({'group':g['id'],'case_id':j['case_id'],'record':str(path.relative_to(ROOT)),
                         'input':str(source.relative_to(ROOT)),'input_sha256':pin(source),
                         'original_failure':str(archive.relative_to(ROOT)),'original_failure_sha256':pin(archive),
                         'model':g['model'],'model_digest':m['model_digest'],'context':m['context'],
                         'original_request_sha256':base.digest(request),'original_output_tokens':request['options']['num_predict']})
        for src in [folder/'results.json',folder/'full_top10/results.json']:
            if src.exists():
                dest=OUT/'before_retry'/g['id']/src.relative_to(folder);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(src.read_bytes())
    assert len(jobs)==7,('Unexpected failed count',len(jobs))
    successes={}
    for folder in OUT.parent.glob('aftd100_qwen*'):
        for p in (folder/'records').glob('*/*.json'):
            if p.name=='input.json':continue
            r=read(p)
            if r.get('result') is not None or r.get('selections') is not None:successes[str(p.relative_to(ROOT))]=pin(p)
    m={'jobs':jobs,'successful_record_hashes':successes,'runner_sha256':pin(__file__),
       'policy':'Only the seven originally failed judgments; unchanged notes, full evidence, checkpoint, base clinical prompt, schema, context, temperature and seed; serial model execution',
       'output_recovery':'3072 tokens initially; up to6144 only if a new completion actually truncates. Schema-only feedback on validation errors. At most4 additional calls per failed judgment; targeted schema-only concision repair added after observed repeated self-dialogue.',
       'reference_policy':'Inference blocks source reference/gold, scored reports and all results.json files; offline scoring in separate processes after all seven retries finish',
       'created_at':now()}
    save(OUT/'manifest.json',m);progress('prepared',total=7,completed=0);return m


def preflight(m):
    protect()
    for p in [base.DATA/'reference/answer_key.json',groupdir(GROUPS[0])/'results.json',groupdir(GROUPS[-1])/'full_top10/results.json',OUT/'before_retry/q4/results.json']:
        try:p.read_bytes()
        except PermissionError:continue
        raise AssertionError('Reference isolation failed')
    for j in m['jobs']:
        assert pin(ROOT/j['input'])==j['input_sha256']
        payload=read(ROOT/j['input']);request=base.core.judge.build_request(payload,j['model'],j['context'],output_tokens=3072)
        restored=deepcopy(request);restored['options']['num_predict']=j['original_output_tokens']
        assert base.digest(restored)==j['original_request_sha256']
    save(OUT/'leakage_preflight.json',{'status':'passed','source_gold':'blocked','all_prior_and_archived_scores':'blocked','original_inputs_and_requests_verified':7,'model_input_changes':'output token limit only, with schema-only feedback if needed'})


def infer(index):
    m=read(OUT/'manifest.json');assert pin(__file__)==m['runner_sha256'];preflight(m)
    j=m['jobs'][index];path=ROOT/j['record'];lock=(path.parent.parent.parent/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    tags=base.core.local_get(base.paired.ENDPOINT,'/api/tags')['models'];assert next(t for t in tags if t['name']==j['model'])['digest']==j['model_digest']
    assert pin(ROOT/j['original_failure'])==j['original_failure_sha256']
    payload=read(ROOT/j['input']);r=read(path)
    if r.get('result') is not None:return
    assert r['model_digest']==j['model_digest'] and r['payload']==payload
    original=read(ROOT/j['original_failure']);oldn=len(original['attempts']);tokens=3072;feedback=FORMAT_REPAIR
    for _ in range(max(0,4-(len(r['attempts'])-oldn))):
        if paused():progress('paused',case_id=j['case_id']);return
        if len(r['attempts'])>oldn:
            last=r['attempts'][-1];tokens=last['request']['options']['num_predict']
            if last.get('raw_response',{}).get('done_reason')=='length':tokens=min(6144,tokens*2)
            elif last.get('raw_response'):
                try:base.core.judge.parse_review(last['raw_response'],payload,last['request'])
                except base.core.judge.ReviewOutputError as exc:feedback=exc.feedback()+' '+FORMAT_REPAIR
                except Exception:pass
        request=base.core.judge.build_request(payload,j['model'],j['context'],output_tokens=tokens,repair_feedback=feedback)
        original_request=base.core.judge.build_request(payload,j['model'],j['context'])
        assert request['messages'][1]==original_request['messages'][1] and request['format']==original_request['format']
        r.update(status='running',retry_protocol={'batch':'failed7_20261206','original_output_tokens':1536,'retry_output_tokens':tokens,'original_failure':j['original_failure'],'labels_opened_by_inference':False})
        save(path,r);progress('running',job_index=index,completed=index,total=7,case_id=j['case_id'],model=j['model'],output_tokens=tokens)
        attempt={'request':request,'started_at':now(),'retry_reason':'failed6_output_recovery'};start=perf_counter()
        try:
            raw=base.core.judge.call_review(base.paired.ENDPOINT,request);attempt['raw_response']=raw
            result=base.core.judge.parse_review(raw,payload,request)
            r.update(result=result,status='requires_review' if result['validation_warnings'] else 'completed')
        except Exception as exc:attempt['error']=f'{type(exc).__name__}: {exc}';r['status']='failed'
        finally:
            attempt['seconds']=perf_counter()-start;r['attempts'].append(attempt);save(path,r)
        if r.get('result') is not None:break


def score():
    assert (OUT/'inference_complete.json').exists(),'Score only after all seven retries finish'
    for g in GROUPS:
        for cmd in g['score_commands']:
            subprocess.run([sys.executable,'-m',*cmd],cwd=ROOT,check=True)
        save(groupdir(g)/'retry_failed6_state.json',{'status':'scored','scored_at':now(),'batch':OUT.name})


def stop(sig,frame):
    (OUT/'pause.request').write_text('Paused by user/supervisor\n')
    if child is not None and child.poll() is None:child.terminate()


def main():
    global child
    OUT.mkdir(exist_ok=True);lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    shared=(SERIAL/'owner.lock').open('a');fcntl.flock(shared,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    m=prepare()
    for g in GROUPS:save(groupdir(g)/'retry_failed6_state.json',{'status':'running','batch':OUT.name,'original_failed':7})
    previous=None
    with (OUT/'run.log').open('a') as log:
        for index,j in enumerate(m['jobs']):
            if paused():progress('paused',completed=index,total=7);return
            if read(ROOT/j['record']).get('result') is not None:continue
            if previous!=j['model']:unload();previous=j['model']
            child=subprocess.Popen([sys.executable,'-m','tools.retry_aftd100_q4_top10_failed7','--infer-job',str(index)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            code=child.wait();child=None
            if code:progress('paused' if paused() else 'stopped',completed=index,total=7,returncode=code);return
        unload()
        if paused():progress('paused',total=7);return
        assert all(pin(ROOT/p)==h for p,h in m['successful_record_hashes'].items()),'A previously successful record changed'
        save(OUT/'inference_complete.json',{'cases_attempted':7,'labels_opened':False,'completed_at':now(),'successful_records_unchanged':len(m['successful_record_hashes'])})
        progress('scoring',completed=7,total=7)
        child=subprocess.Popen([sys.executable,'-m','tools.retry_aftd100_q4_top10_failed7','--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        code=child.wait();child=None
        if code:progress('scoring_failed',completed=7,total=7);return
    recovered=sum(read(ROOT/j['record']).get('result') is not None for j in m['jobs'])
    progress('completed',completed=7,total=7,recovered=recovered,remaining_failed=7-recovered,successful_records_unchanged=len(m['successful_record_hashes']))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare-only',action='store_true');p.add_argument('--preflight',action='store_true');p.add_argument('--infer-job',type=int);p.add_argument('--score-only',action='store_true');a=p.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.prepare_only:prepare()
    elif a.preflight:preflight(read(OUT/'manifest.json'))
    elif a.infer_job is not None:infer(a.infer_job)
    elif a.score_only:score()
    else:main()
