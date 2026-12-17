"""Fresh cohort: original retrieval -> fresh same-model proposals -> unchanged screened D2.

The run supervisor never reads labels. Inference and scoring are separate processes.
"""
from __future__ import annotations
import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener

from tools import run_aftd100_paired as retrieval
from tools import run_aftd100_q35_q4_screened_d2 as screened
from tools import run_aftd100_q36_repaired as d2_worker
from occupational_fitness_rag.evaluation import screened_d2 as method
from occupational_fitness_rag.evaluation import clinical_review_support as support

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/cases/aftd_guideline_100_20261214'
NOTES = ROOT / 'data/cases/aftd_guideline_100_20261202/inputs/notes_20261214'
REFERENCE = ROOT / 'data/cases/aftd_guideline_100_20261202/reference_20261214'
OUT = ROOT / 'outputs/experiments/fresh100_q35_q4_screened_d2_20261214'
MODEL = 'qwen3.5:9b-q4_K_M'
MODEL_DIGEST = screened.MODEL_DIGEST
NAV_MODEL = 'qwen3.5:4b-q4_K_M'  # Same auxiliary navigator as the original retrieval protocol.
EMBED_MODEL = 'nomic-embed-text:latest'
NAV_CONFIG_SOURCE = ROOT/'outputs/experiments/aftd100_qwen38_top10_paired_20261202/manifest.json'
ENDPOINT = 'http://127.0.0.1:11434'
read, save, pin = retrieval.read, retrieval.save, retrieval.paired.pin
STOP = False
LIMITS = {**screened.LIMITS, 'max_api_calls':400, 'max_model_seconds':86400}
ORIGINAL_CHAT = retrieval.core.judge.call_review
ORIGINAL_EMBED = retrieval.embed
ORIGINAL_NAV_CALL = retrieval.call


def now():return datetime.now(timezone.utc).isoformat()

def api(route, value=None, timeout=600):
    body=None if value is None else json.dumps(value).encode()
    req=Request(ENDPOINT+route,data=body,headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(req,timeout=timeout) as r:return json.load(r)


def status(phase, **values):
    prior=read(OUT/'progress.json') if (OUT/'progress.json').exists() else {}
    prior.pop('error',None);prior.pop('returncode',None)
    obj={**prior,'status':'running','phase':phase,'model':MODEL,'cohort':'aftd_guideline_100_20261214',
         'pid':os.getpid(),'updated_at':now(),'labels_opened':False,**values}
    save(OUT/'progress.json',obj)
    print(json.dumps(obj,ensure_ascii=False),flush=True)


def pause_check():
    if STOP or (OUT/'pause.request').exists():raise d2_worker.legacy.PauseRequested()


def stop(sig,frame):
    global STOP
    STOP=True
    (OUT/'pause.request').write_text('User pause; keep all records and wait for explicit resume.\n')


def protect():
    """Resolved-path allowlist: new notes only; no reference_* alias or old case data."""
    public={DATA/'input_inventory.json',DATA/'manifest.json'}
    public={p.resolve() for p in public}
    required={retrieval.CORPUS.resolve(),retrieval.VECTORS.resolve(),(retrieval.PARENT/'manifest.json').resolve(),NAV_CONFIG_SOURCE.resolve()}
    native_dir=(retrieval.PARENT/'native_index').resolve()
    def guard(event,args):
        if event!='open' or not isinstance(args[0],(str,bytes,Path)):return
        p=Path(os.fsdecode(args[0])).resolve()
        if any(x.lower().startswith(('reference','gold')) for x in p.parts) or p.name.startswith('answer_key'):
            raise PermissionError('Reference labels are inaccessible to inference')
        if p.is_relative_to(ROOT/'data/cases'):
            if p not in public and not p.is_relative_to(NOTES.resolve()):
                raise PermissionError('Inference may read only the fresh cohort notes and public inventory')
        if p.is_relative_to(ROOT/'outputs'):
            if p.name in {'results.json','results_a.json','data.json','summary.json','scoring.json'} or p.suffix=='.html':
                raise PermissionError('Scored reports are inaccessible to inference')
            if not (p.is_relative_to(OUT.resolve()) or p in required or p.is_relative_to(native_dir)):
                raise PermissionError('Other cohort records and non-whitelisted outputs are inaccessible')
    sys.addaudithook(guard)


def isolation_preflight():
    targets=[REFERENCE/'answer_key.json',REFERENCE/'source/generate_dataset.py',
             ROOT/'data/cases/aftd_guideline_100_20261202/reference/answer_key.json',
             ROOT/'outputs/experiments/aftd100_q35_q4_screened_d2_20261212/results.json',OUT/'results.json']
    for p in targets:
        try:p.read_bytes()
        except PermissionError:continue
        raise AssertionError('Isolation did not deny '+str(p))
    return {'reference_and_reference_prefix':'blocked','authoring_sources':'blocked',
            'old_cohort_predictions_and_reports':'blocked','own_scored_reports':'blocked','labels_opened':False}


def sources():
    files=[Path(__file__),ROOT/'tools/score_fresh100_q35_screened_d2.py',Path(retrieval.__file__),
           Path(retrieval.native.__file__),ROOT/'tools/run_scope88_tree.py',ROOT/'tools/run_complex_ten_methods.py',
           ROOT/'tools/run_shared_retrieval.py',ROOT/'src/occupational_fitness_rag/evaluation/retrieval_refinement.py']
    return {**screened.hashes(),**{str(p.relative_to(ROOT)):pin(p) for p in files}}


def immutable(path,obj):
    if path.exists():assert read(path)==obj,'Frozen file changed: '+str(path)
    else:save(path,obj)


def switch_model(target):
    pause_check()
    owned={MODEL,NAV_MODEL,EMBED_MODEL}
    active=api('/api/ps')['models']
    unexpected=[m['name'] for m in active if m['name'] not in owned]
    if unexpected:raise RuntimeError('Another local model is loaded; refusing overlap: '+str(unexpected))
    for m in active:
        name=m['name']
        if name==target:continue
        api('/api/embed' if name==EMBED_MODEL else '/api/generate',
            {'model':name,'keep_alive':0,**({'input':[]} if name==EMBED_MODEL else {})})
    others=[m['name'] for m in api('/api/ps')['models'] if m['name']!=target]
    if others:raise RuntimeError('Local model unload incomplete: '+str(others))


def event_call(stage, fn):
    pause_check()
    ledger=read(OUT/'total_budget.json') if (OUT/'total_budget.json').exists() else {'calls':0,'model_seconds':0}
    if ledger['calls']>=2000 or ledger['model_seconds']>=172800:raise d2_worker.BudgetExhausted()
    ledger['calls']+=1;save(OUT/'total_budget.json',ledger)
    started=perf_counter();event={'stage':stage,'started_at':now(),'status':'running'}
    try:
        value=fn();event['status']='completed';return value
    except BaseException as e:
        event.update(status='interrupted' if isinstance(e,d2_worker.legacy.PauseRequested) else 'error',error=type(e).__name__+': '+str(e));raise
    finally:
        event['seconds']=perf_counter()-started
        ledger['model_seconds']+=event['seconds'];save(OUT/'total_budget.json',ledger)
        with (OUT/'call_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(event,ensure_ascii=False)+'\n')


def configure():
    retrieval.OUT=OUT/'retrieval';retrieval.DATA=DATA
    retrieval.status=lambda phase,**v:status(phase,**v)
    retrieval.paired.MODEL=MODEL;retrieval.paired.OUT=OUT
    retrieval.core.MODEL=MODEL;retrieval.core.OUT=OUT
    d2_worker.OUT=OUT;d2_worker.MODEL=MODEL;d2_worker.MODEL_DIGEST=MODEL_DIGEST
    d2_worker.method=method;d2_worker.LIMITS=LIMITS
    d2_worker.legacy.OUT=OUT;d2_worker.legacy.check_pause=pause_check
    d2_worker.COUNTER=None;d2_worker.configure()
    def chat(endpoint,request):
        assert endpoint==ENDPOINT and request['model']==MODEL
        switch_model(MODEL)
        # Labels cannot appear as fields in any user-supplied JSON object.
        for m in request['messages']:
            if m['role']=='user':
                for key in ('"reference_label"','"expected_label"','"module_labels"','"matches_reference"','"rationale_zh"'):
                    assert key not in m['content'],'Answer metadata in model request'
        return event_call('q35_model_call',lambda:ORIGINAL_CHAT(endpoint,request))
    retrieval.core.judge.call_review=chat
    def embed(output,texts,model):
        assert model==EMBED_MODEL;switch_model(model)
        cache=output/'embeddings'/(retrieval.digest({'model':model,'input':texts,'truncate':False})+'.json')
        if cache.exists():return ORIGINAL_EMBED(output,texts,model)
        return event_call('retrieval_embedding_batch',lambda:ORIGINAL_EMBED(output,texts,model))
    retrieval.embed=embed
    def navigate(output,query,body,field,allowed,config,phase):
        assert body['model']==NAV_MODEL;switch_model(NAV_MODEL)
        cached=[r for r in retrieval.native.read_records(output/'model_calls.jsonl') if r['query_id']==query['query_id'] and r['phase']==phase]
        if cached:return ORIGINAL_NAV_CALL(output,query,body,field,allowed,config,phase)
        return event_call('navigation_'+phase,lambda:ORIGINAL_NAV_CALL(output,query,body,field,allowed,config,phase))
    retrieval.call=navigate


def prepare():
    protect();preflight=isolation_preflight()
    if (OUT/'manifest.json').exists():
        m=read(OUT/'manifest.json');assert m['sources']==sources()
        assert pin(DATA/'input_inventory.json')==m['input_inventory_sha256'];return m
    inventory=read(DATA/'input_inventory.json');assert len(inventory)==100
    assert len({i['case_id'] for i in inventory})==100
    for i in inventory:
        p=ROOT/i['input'];assert p.parent==NOTES and pin(p)==i['sha256']
    tags={m['name']:m for m in api('/api/tags')['models']};assert tags[MODEL]['digest']==MODEL_DIGEST
    old=read(NAV_CONFIG_SOURCE)['navigation_config'];assert old['model']==NAV_MODEL
    assert tags[NAV_MODEL]['digest']==old['expected_model_digest'], 'Navigator checkpoint changed'
    navigation={**old,'expected_runtime_version':api('/api/version')['version'],
                'expected_model_digest':tags[NAV_MODEL]['digest']}
    info=api('/api/show',{'model':MODEL,'verbose':True})['model_info']
    assert min(v for k,v in info.items() if k.endswith('.context_length'))>=36864
    immutable(OUT/'tokenizer.json',{k:v for k,v in info.items() if k.startswith('tokenizer.')})
    m={'protocol':'fresh100_q35_top10_screened_d2_v1','d2_protocol':method.d2.VERSION,'screened_protocol':method.VERSION,
       'model':MODEL,'model_digest':MODEL_DIGEST,'runtime':api('/api/version'),'context':36864,
       'auxiliary_models':{k:{'digest':tags[k]['digest'],'size':tags[k]['size']} for k in [NAV_MODEL,EMBED_MODEL]},
       'method':retrieval.METHOD,'top_k':10,'evidence_mode':'strict_topk','cases':100,
       'cohort':'aftd_guideline_100_20261214','input_inventory_sha256':pin(DATA/'input_inventory.json'),
       'corpus_sha256':pin(retrieval.CORPUS),'vectors_sha256':pin(retrieval.VECTORS),
       'navigation_config':navigation,'historical_navigation_config':old,'sources':sources(),
       'decoding':{'temperature':0,'seed':0,'think':False},'d2_budget':LIMITS,
       'proposal_repair':'Original 1536-token judgment and bounded existing repair; if invalid, up to2 format-only recoveries at3072/6144 tokens, preserving all attempts',
       'selector_recovery':'Existing original selector, quote repair and indexed-sentence binding; no target retention count',
       'run_order':'Embed -> original4B navigator -> Q35 direct/selector/screened/audit/comparative sequentially; unload between models',
       'scoring':'Only a separate process after100 terminal D2 records; no interim accuracy or per-case target labels',
       'freshness':'All retrievals and all own-model predictions/verification records freshly generated for new notes; no old cohort judgments reused',
       'scope':'New AI-authored synthetic cohort; engineering references, not independent clinical adjudication',
       'inputs':inventory,'created_at':now()}
    immutable(OUT/'manifest.json',m);immutable(OUT/'budget.json',{'api_calls':0,'model_seconds':0})
    immutable(OUT/'total_budget.json',{'calls':0,'model_seconds':0})
    save(OUT/'leakage_preflight.json',preflight)
    status('prepared',completed_cases=0,total_cases=100)
    return m


def get_retrieval(manifest):
    configure();m=read(OUT/'manifest.json')
    assert m['corpus_sha256']==pin(retrieval.CORPUS) and m['vectors_sha256']==pin(retrieval.VECTORS)
    queries=[]
    from occupational_fitness_rag.provenance import digest
    for item in m['inputs']:
        assert pin(ROOT/item['input'])==item['sha256']
        note=(ROOT/item['input']).read_text(encoding='utf-8')
        for module in item['modules']:
            q={'case_id':item['case_id'],'module':module,'query':note,'licence_context':'commercial','cohort':'aftd100_fresh_20261214'}
            q['query_id']=digest(q);queries.append(q)
    assert len(queries)==150
    retrieval.OUT.mkdir(parents=True,exist_ok=True)
    immutable(retrieval.OUT/'queries.json',queries)
    jobs=[{'query_id':'CASE:'+i['case_id'],'case_id':i['case_id'],'module':'all_requested'} for i in m['inputs']]
    status('retrieval_preparation',completed_cases=0,total_cases=100)
    started=perf_counter();units=retrieval.retrieval({**m,'jobs':jobs},queries)
    save(OUT/'retrieval_complete.json',{'module_queries':150,'cases':100,'seconds':perf_counter()-started,'labels_opened':False})
    return units


def recover_judgment(payload,path,manifest):
    """Original judgment plus predeclared, label-free format recovery for terminal errors."""
    r=retrieval.core.assess(payload,36864,path,ENDPOINT,manifest)
    if r.get('result') is not None:return r
    if not payload['guideline_evidence']:return r
    feedback='Return concise valid JSON conforming to the unchanged schema. Repair the stated output or reference error using only the case and supplied guidelines; no target answer is supplied.'
    while len(r['attempts'])<4:
        pause_check();n=len(r['attempts']);cap=3072 if n==2 else 6144
        request=retrieval.core.judge.build_request(payload,MODEL,36864,output_tokens=cap,repair_feedback=feedback)
        attempt={'request':request,'status':'running','started_at':now(),'repair':'bounded_format_recovery'}
        r['attempts'].append(attempt);r['status']='running';save(path,r);started=perf_counter()
        try:
            raw=retrieval.core.judge.call_review(ENDPOINT,request);attempt['raw_response']=raw
            result=retrieval.core.judge.parse_review(raw,payload,request)
            r.update(result=result,status='requires_review' if result['validation_warnings'] else 'completed');attempt['status']='completed'
        except (TimeoutError,ConnectionError,OSError):
            attempt['status']='resource_error';r['status']='resource_error';raise
        except Exception as e:
            attempt.update(status='failed',error=type(e).__name__+': '+str(e));r['status']='failed'
            feedback='Repair the source/output error using only supplied originals; no target answer: '+str(e)[:1400]
        finally:
            attempt['seconds']=perf_counter()-started;save(path,r)
        if r.get('result') is not None:return r
    return r


def do_inference(lock_fd=None):
    lock=os.fdopen(lock_fd,'a') if lock_fd is not None else (OUT.parent/'local_model_experiment.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    protect();save(OUT/'leakage_preflight.json',isolation_preflight())
    manifest=read(OUT/'manifest.json');assert manifest['sources']==sources()
    assert pin(DATA/'input_inventory.json')==manifest['input_inventory_sha256']
    configure()
    if not (OUT/'retrieval_complete.json').exists():units=get_retrieval(manifest)
    else:
        units={u['source_id']:u for u in read(retrieval.CORPUS)['units']}
    switch_model(MODEL)
    catalogue=read(ROOT/'data/knowledge/processed/source_catalogue.json')
    for n,item in enumerate(manifest['inputs']):
        pause_check();cid=item['case_id'];folder=OUT/'records'/cid
        if (folder/'final.json').exists():continue
        started=perf_counter();status('direct_proposal',case_id=cid,completed_cases=n,total_cases=100)
        p=read(OUT/'retrieval/records'/('CASE:'+cid)/'input.json')
        assert p['nurse_note']==(ROOT/item['input']).read_text(encoding='utf-8')
        assert p['requested_top_k']==10 and p['evidence_mode']=='strict_topk'
        immutable(folder/'input.json',p)
        direct=recover_judgment(p,folder/'full_top10.json',manifest)
        status('top10_screening',case_id=cid,completed_cases=n)
        selection=retrieval.paired.select(p,folder/'selection.json',manifest)
        pause_check()
        filtered=None;initial=None
        if selection.get('selections') is not None:
            filtered=retrieval.core.filtered_payload(p,selection['selections'],units)
            status('screened_judgment',case_id=cid,completed_cases=n)
            initial=recover_judgment(filtered,folder/'screened.json',manifest)
        else:save(folder/'screened.json',{'status':'failed','attempts':[],'error':'Selection did not validate'})
        if not direct.get('result') or not (initial or {}).get('result'):
            final={'case_id':cid,'status':'failed','result':None,'audit_failed':False,'patch_failed':False,
                   'error':'A required same-model proposal did not validate','labels_opened':False}
        elif not filtered['guideline_evidence'] or not set(filtered['assessment_scope'])<={e['module'] for e in filtered['guideline_evidence']}:
            final={'case_id':cid,'status':'retained','result':method.safe_prediction(initial),'audit_failed':True,'patch_failed':False,
                   'gate':{'accepted':False,'reasons':['Retained evidence lacks a required module; no dropped evidence restored']},'labels_opened':False}
        else:
            # Same input filtering, support layer and validators as the current screened D2.
            prepared=screened.filtered_input(p,selection,initial,direct,units,catalogue)
            immutable(OUT/'inputs'/cid/'input.json',prepared)
            status('independent_premise_audit',case_id=cid,completed_cases=n)
            audit=d2_worker.call(prepared,folder/'audit.json');patch=None
            if audit.get('result'):
                status('pq_comparative_review',case_id=cid,completed_cases=n)
                patch=d2_worker.call(prepared,folder/'patch.json',audit=audit['result'])
            final={'case_id':cid,**d2_worker.final_record(prepared,audit,patch)}
        final['case_processing_seconds_this_session']=perf_counter()-started
        final['completed_at']=now();immutable(folder/'final.json',final)
        status('case_finished',case_id=cid,completed_cases=n+1,total_cases=100)
    for item in manifest['inputs']:assert read(OUT/'records'/item['case_id']/'final.json')['labels_opened'] is False
    immutable(OUT/'inference_complete.json',{'cases':100,'labels_opened':False,'completed_at':now()})
    status('inference_complete',completed_cases=100,total_cases=100)


def unload_owned():
    for m in api('/api/ps')['models']:
        name=m['name']
        if name in {MODEL,NAV_MODEL,EMBED_MODEL}:
            api('/api/embed' if name==EMBED_MODEL else '/api/generate',{'model':name,'keep_alive':0,**({'input':[]} if name==EMBED_MODEL else {})})


def run():
    lease=(OUT.parent/'local_model_experiment.lock').open('a');fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
    own=(OUT/'owner.lock').open('a');fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
    pause_check();assert read(OUT/'manifest.json')['sources']==sources()
    if not (OUT/'inference_complete.json').exists():
        proc=subprocess.Popen([sys.executable,'-u','-m','tools.run_fresh100_q35_screened_d2','infer','--lock-fd',str(lease.fileno())],cwd=ROOT,pass_fds=(lease.fileno(),))
        code=proc.wait();unload_owned()
        if code:
            status('paused' if code==75 else 'stopped',status='paused' if code==75 else 'stopped',returncode=code);return code
    pause_check();status('independent_scoring',completed_cases=100)
    subprocess.run([sys.executable,'-m','tools.score_fresh100_q35_screened_d2'],cwd=ROOT,check=True)
    result=read(OUT/'results.json')
    status('completed',status='completed',completed_cases=100,correct=result['summary']['d2']['correct'],accuracy=result['summary']['d2']['accuracy_all'])
    return 0


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['prepare','run','infer','isolation-check']);p.add_argument('--lock-fd',type=int);args=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    try:
        if args.command=='prepare':prepare()
        elif args.command=='run':sys.exit(run())
        elif args.command=='infer':do_inference(args.lock_fd)
        else:protect();print(json.dumps(isolation_preflight()))
    except d2_worker.legacy.PauseRequested:
        status('paused',status='paused');sys.exit(75)
    except d2_worker.BudgetExhausted:
        status('budget_exhausted',status='budget_exhausted');sys.exit(76)
    except Exception as e:
        status('stopped',status='stopped',error=type(e).__name__+': '+str(e));raise

if __name__=='__main__':main()
