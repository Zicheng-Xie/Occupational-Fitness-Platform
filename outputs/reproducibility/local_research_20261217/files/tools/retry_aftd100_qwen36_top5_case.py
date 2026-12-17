"""Retry a schema-invalid Qwen3.6 Top5 judgment; isolate inference from post-run scoring."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import subprocess
import sys
from time import perf_counter
from tools import run_aftd100_qwen36_27b_q8_top5 as exp

def now():return datetime.now(timezone.utc).isoformat()

def infer(cid,output_tokens):
    exp.protect()
    manifest=exp.read(exp.OUT/'manifest.json')
    tags={m['name']:m for m in exp.parent.core.local_get(exp.parent.paired.ENDPOINT,'/api/tags')['models']}
    assert tags[exp.MODEL]['digest']==manifest['model_digest']
    job=next(j for j in manifest['jobs'] if j['case_id']==cid)
    folder=exp.OUT/'records'/cid;path=folder/'assessment.json';payload=exp.read(folder/'input.json')
    assert exp.pin(folder/'input.json')==job['input_sha256']
    assert exp.parent.digest(payload)==job['payload_sha256']
    old=exp.read(path)
    if old.get('result'):return
    assert old['status']=='failed' and old['model_digest']==manifest['model_digest']
    assert all(a.get('raw_response',{}).get('done_reason')=='length' or a.get('error','').startswith('ReviewOutputError:') for a in old['attempts'])
    original=exp.parent.core.judge.build_request(payload,exp.MODEL,manifest['context'])
    assert original==old['request']
    request=deepcopy(original);request['options']['num_predict']=output_tokens
    restored=deepcopy(request);restored['options']['num_predict']=original['options']['num_predict'];assert restored==original
    repair_feedback=None
    last=old['attempts'][-1]
    if last.get('error','').startswith('ReviewOutputError:'):
        try:exp.parent.core.judge.parse_review(last['raw_response'],payload,last['request'])
        except exp.parent.core.judge.ReviewOutputError as exc:
            repair_feedback=exc.feedback()+' Keep explanation concise: at most2500 characters. Do not include self-dialogue or private reasoning. Respect all output-schema string length limits.'
        request=exp.parent.core.judge.build_request(payload,exp.MODEL,manifest['context'],output_tokens=output_tokens,repair_feedback=repair_feedback)
        assert request['messages'][1]==original['messages'][1]
    archive=folder/'failed_attempts'/f'assessment_before_retry_{len(old["attempts"])+1}.json'
    if archive.exists():assert exp.read(archive)==old
    else:exp.save(archive,old)
    state={'case_id':cid,'status':'running','started_at':now(),'reason':'Recover schema-invalid completion with schema-only validation feedback',
           'original_output_tokens':original['options']['num_predict'],'retry_output_tokens':output_tokens,
           'unchanged':'case, exact Top5 originals, checkpoint, base clinical instructions, output schema, context, temperature, seed',
           'format_repair_feedback':repair_feedback,'retry_runner_sha256':exp.pin(__file__),
           'original_failure_sha256':exp.pin(archive),'labels_opened_by_inference':False}
    exp.save(exp.OUT/'retry_state.json',state)
    exp.status('retry_judgment',case_id=cid,total_cases=100)
    record=deepcopy(old);record.update(status='running',retry_protocol=state)
    exp.save(path,record)
    attempt={'request':request,'retry_reason':'output_schema_recovery','started_at':now()};start=perf_counter()
    try:
        raw=exp.parent.core.judge.call_review(exp.parent.paired.ENDPOINT,request)
        attempt['raw_response']=raw
        result=exp.parent.core.judge.parse_review(raw,payload,request)
        record.update(result=result,status='requires_review' if result['validation_warnings'] else 'completed')
    except Exception as exc:
        attempt['error']=f'{type(exc).__name__}: {exc}';record['status']='failed'
    finally:
        attempt['seconds']=perf_counter()-start;record['attempts'].append(attempt)
        exp.save(path,record)
        exp.save(exp.OUT/'retry_state.json',{**state,'status':'awaiting_score' if record.get('result') else 'failed','finished_at':now()})
    if not record.get('result'):raise RuntimeError('Retry returned no validated result; retained all attempts')

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',required=True);p.add_argument('--output-tokens',type=int,default=1536);p.add_argument('--infer-only',action='store_true');args=p.parse_args()
    if args.infer_only:
        lock=(exp.OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        infer(args.case,args.output_tokens);return
    shared=(exp.ROOT/'outputs/experiments/aftd100_serial_queue_20261203/owner.lock').open('a');fcntl.flock(shared,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock=(exp.OUT/'retry.owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with (exp.OUT/'retry.log').open('a') as log:
        r=subprocess.run([sys.executable,'-m','tools.retry_aftd100_qwen36_top5_case','--case',args.case,'--output-tokens',str(args.output_tokens),'--infer-only'],cwd=exp.ROOT,stdout=log,stderr=subprocess.STDOUT)
        if r.returncode:raise RuntimeError('Retry inference failed; see retry.log')
        r=subprocess.run([sys.executable,'-m','tools.run_aftd100_qwen36_27b_q8_top5','--score-only'],cwd=exp.ROOT,stdout=log,stderr=subprocess.STDOUT)
        if r.returncode:raise RuntimeError('Retry scoring failed; see retry.log')
    state=exp.read(exp.OUT/'retry_state.json');exp.save(exp.OUT/'retry_state.json',{**state,'status':'scored','scored_at':now()})
    exp.save(exp.OUT/'completion_status.json',{'status':'finished','returncode':0,'recovered_case':args.case,'retry_output_tokens':args.output_tokens})

if __name__=='__main__':main()
