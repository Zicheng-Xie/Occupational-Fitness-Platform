"""Fresh per-case retrieval -> small grounded intake -> audit-first cascade, old100.

No old retrieval/facts/predictions or new-cohort reference labels are read during inference. Independent scoring starts only
once100 terminal records are on disk. Source corpus/native indexes are reused.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
from statistics import mean,median,quantiles
import subprocess
import sys
from time import perf_counter
from urllib.request import Request,ProxyHandler,build_opener
from urllib.error import URLError
from occupational_fitness_rag.case_intake.traceable import extract_traceable_text
from occupational_fitness_rag.case_intake.model_intake import model_intake
from occupational_fitness_rag.case_intake.semantic_review import semantic_review
from occupational_fitness_rag.case_intake.verified_facts import build_verified_facts
from occupational_fitness_rag.llm import OllamaClient
from occupational_fitness_rag.evaluation import fast_cascade as method
from occupational_fitness_rag.provenance import digest
from tools import run_aftd100_paired as retrieval
from tools import benchmark_q36_d2_prefix as prefix
from tools import run_aftd100_q36_accuracy as proposal
from tools import score_aftd100_q36_repaired as scoring

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'outputs/experiments'
OUT=BASE/'fresh100_q36_fast_cascade_20261224'
DATA=ROOT/'data/cases/aftd_guideline_100_20261214'
INVENTORY=DATA/'input_inventory.json'
REFERENCE=ROOT/'data/cases/aftd_guideline_100_20261202/reference_20261214'
MODEL=proposal.MODEL
BIG_DIGEST=proposal.MODEL_DIGEST
SMALL='qwen3.5:4b-q4_K_M'
SMALL_DIGEST='d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04'
EMBED='nomic-embed-text:latest'
EMBED_DIGEST='0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f'
NAV_SOURCE=BASE/'aftd100_qwen38_top10_paired_20261202/manifest.json'
CATALOGUE=ROOT/'data/knowledge/processed/source_catalogue.json'
LIMITS={'max_api_calls':2000,'max_model_seconds':172800,'max_attempts_per_call':2,'per_call_timeout_seconds':600}
PHASES=('retrieval','intake','audit','m1','a','patch')
class BudgetExhausted(BaseException):pass

STOP=False
ACTIVE_FOLDER=None
ACTIVE_STAGE=None
COUNTER=None
ORIGINAL_EMBED=retrieval.embed
ORIGINAL_NAV=retrieval.call


def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    temporary=p.with_suffix(p.suffix+'.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');temporary.replace(p)
def immutable(p,value):
    if Path(p).exists():
        if read(p)!=value:raise RuntimeError('Frozen record changed: '+str(p))
    else:save(p,value)
def pin(p):return sha256(Path(p).read_bytes()).hexdigest()
def progress(status='running',**extra):
    old=read(OUT/'progress.json') if (OUT/'progress.json').exists() else {}
    save(OUT/'progress.json',{**old,'status':status,'pid':os.getpid(),'model':MODEL,'updated_at':now(),'labels_opened':False,**extra})
def check_pause():
    if STOP or (OUT/'pause.request').exists():raise proposal.legacy.PauseRequested()
def stop(sig,frame):
    global STOP
    STOP=True;save(OUT/'pause.request',{'reason':'user pause; no automatic resume','at':now()})
def disk_guard():
    if shutil.disk_usage(OUT).free<23*2**30:raise RuntimeError('Free space below23GiB')
    if sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())>768*2**20:raise RuntimeError('Records exceed768MiB budget')
def api(route,body=None,timeout=600):
    req=Request('http://127.0.0.1:11434'+route,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(req,timeout=timeout) as r:return json.load(r)
def switch_model(target):
    check_pause();disk_guard()
    owned={MODEL,SMALL,EMBED}
    models=api('/api/ps')['models']
    if any(m['name'] not in owned for m in models):raise RuntimeError('Unexpected local model session')
    for m in models:
        if m['name']!=target:
            api('/api/embed' if m['name']==EMBED else '/api/generate',{'model':m['name'],'keep_alive':0,**({'input':[]} if m['name']==EMBED else {})})
def budget(reserve=False,seconds=0):
    p=OUT/'budget.json';b=read(p) if p.exists() else {'api_calls':0,'model_seconds':0}
    if reserve:
        if b['api_calls']>=LIMITS['max_api_calls'] or b['model_seconds']>=LIMITS['max_model_seconds']:raise BudgetExhausted()
        b['api_calls']+=1
    b['model_seconds']+=seconds;save(p,b)
def assert_label_free(value):
    if isinstance(value,dict):
        if value.keys() & {'reference_label','expected_label','module_labels','matches_reference','rationale_zh'}:raise ValueError('Label metadata forbidden')
        for child in value.values():assert_label_free(child)
    elif isinstance(value,list):
        for child in value:assert_label_free(child)
def chat(request):
    for message in request.get('messages',[]):
        if message['role']=='user':assert_label_free(json.loads(message['content']))
    switch_model(request['model']);budget(reserve=True)
    started=perf_counter()
    try:return api('/api/chat',request)
    finally:budget(seconds=perf_counter()-started)

def protect():
    allowed={INVENTORY.resolve(),NAV_SOURCE.resolve(),CATALOGUE.resolve(),retrieval.CORPUS.resolve(),retrieval.VECTORS.resolve(),(retrieval.PARENT/'manifest.json').resolve()}
    native=(retrieval.PARENT/'native_index').resolve()
    notes=(ROOT/'data/cases/aftd_guideline_100_20261202/inputs/notes_20261214').resolve()
    def guard(event,args):
        if event!='open' or not isinstance(args[0],(str,bytes,Path)):return
        p=Path(os.fsdecode(args[0])).resolve()
        if any(x.lower().startswith(('reference','gold','answer_key')) for x in p.parts):raise PermissionError('Reference/authoring material denied')
        if p.is_relative_to(ROOT/'data/cases') and p not in allowed and not p.is_relative_to(notes):raise PermissionError('Only old100 public inputs allowed')
        if p.is_relative_to(ROOT/'outputs'):
            if p.name in {'results.json','results_a.json','scoring.json','data.json','summary.json'} or p.suffix=='.html':raise PermissionError('Scored reports denied during inference')
            if p not in allowed and not p.is_relative_to(native) and not p.is_relative_to(OUT):raise PermissionError('Other experiment outputs denied')
    sys.addaudithook(guard)
    for p in [REFERENCE/'answer_key.json',OUT/'results.json',BASE/'aftd100_q36_d2_compact_20261215/results.json']:
        try:p.read_bytes()
        except PermissionError:continue
        raise RuntimeError('Reference isolation failed')

def small_or_large_generate(client,system,payload,contract):
    global ACTIVE_STAGE
    check_pause();assert_label_free(payload)
    model=client.config.model
    if model not in {SMALL,MODEL}:raise RuntimeError('Unexpected intake model')
    req={'model':model,'stream':False,'think':False,'keep_alive':'10m','format':contract.model_json_schema(),
         'options':{'num_ctx':client.config.context_length,'num_predict':client.config.max_output_tokens,'temperature':0,'seed':0},
         'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]}
    started=perf_counter();event={'model':model,'stage':ACTIVE_STAGE,'started_at':now(),'request':req,'status':'running'}
    try:
        raw=chat(req);event['raw_response']=raw
        if raw.get('done_reason')=='length' or raw.get('done') is False:raise ValueError('Incomplete intake response')
        value=contract.model_validate_json(raw['message']['content']);event['status']='completed'
        client.resolved_digest=SMALL_DIGEST if model==SMALL else BIG_DIGEST
        client.calls.append({k:raw.get(k) for k in ['model','prompt_eval_count','eval_count','total_duration']})
        return value
    except Exception as exc:
        event.update(status='failed',error=f'{type(exc).__name__}: {exc}');raise
    finally:
        event['seconds']=perf_counter()-started
        with (ACTIVE_FOLDER/'intake_calls.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(event,ensure_ascii=False)+'\n')


def intake(item,note,workflow,folder):
    global ACTIVE_STAGE
    path=folder/'intake.json'
    if path.exists():return read(path)
    started=perf_counter();fields=workflow.book.field_specs
    deterministic=extract_traceable_text(note,item['case_id'],'api_input.txt',fields,modules=item['modules'])
    cfg=workflow.config.llm.model_copy(update={'model':SMALL,'model_digest':SMALL_DIGEST,'context_length':12288,'max_output_tokens':2048,'think':False})
    ACTIVE_STAGE='intake_4b';case,extracted=model_intake(deterministic,fields,cfg)
    facts=build_verified_facts(note,fields,item['modules'],extracted)
    escalation=method.needs_large_intake(extracted,facts,case)
    small={'extracted':extracted,'verified':facts}
    if escalation:
        ACTIVE_STAGE='intake_27b_recheck';progress(phase='intake_27b_recheck')
        case,extracted=model_intake(deterministic,fields,workflow.config.llm)
        case=case.model_copy(update={'extraction_metadata':extracted})
        case,_=semantic_review(case,fields,workflow.config.llm)
        facts=build_verified_facts(note,fields,item['modules'],case.extraction_metadata)
    result={'facts':facts,'small':small,'large_escalation':escalation,'seconds':perf_counter()-started,'source_preserved':True}
    immutable(path,result);return result


def stage(path,builder,parser,initial_cap=3072):
    record=read(path) if path.exists() else {'status':'pending','attempts':[]}
    if record.get('result') is not None or record.get('status')=='failed':return record
    if any(a.get('status')=='running' for a in record['attempts']):raise RuntimeError('Interrupted request requires reconciliation before resume')
    cap=initial_cap;feedback=None
    for a in record['attempts']:cap=a.get('next_cap',cap);feedback=a.get('next_feedback',feedback)
    while len(record['attempts'])<2:
        check_pause();request=builder(cap,feedback);a={'status':'running','started_at':now(),'request':request}
        record['attempts'].append(a);record['status']='running';save(path,record);started=perf_counter()
        try:
            raw=chat(request);a['raw_response']=raw;result=parser(raw,request)
            record.update(status='completed',result=result);a['status']='completed'
        except (URLError,TimeoutError,ConnectionError) as exc:
            a.update(status='resource_error',error=f'{type(exc).__name__}: {exc}');record['status']='resource_error';raise
        except Exception as exc:
            a.update(status='failed',error=f'{type(exc).__name__}: {exc}')
            cap=6144 if a.get('raw_response',{}).get('done_reason')=='length' else cap
            feedback='Repair only the stated source or schema error; no target fitness category is supplied. '+str(exc)[:1200]
            if a.get('raw_response'):feedback+='\nFallible previous output: '+a['raw_response']['message']['content'][:14000]
            a.update(next_cap=cap,next_feedback=feedback);record['status']='failed' if len(record['attempts'])==2 else 'retrying'
        finally:a['seconds']=perf_counter()-started;save(path,record)
        if record.get('result') is not None:break
    return record


def retrieve(item,manifest,folder):
    path=folder/'retrieval.json'
    if path.exists():return read(path)
    started=perf_counter();out=folder/'retrieval';out.mkdir(parents=True,exist_ok=True);retrieval.OUT=out;retrieval.paired.OUT=out;retrieval.core.OUT=out
    note=(ROOT/item['input']).read_text(encoding='utf-8');queries=[]
    for module in item['modules']:
        q={'case_id':item['case_id'],'module':module,'query':note,'licence_context':'commercial','cohort':item['cohort']};q['query_id']=digest(q);queries.append(q)
    retrieval.status=lambda phase,**v:progress(phase='retrieval_'+phase,module_progress=v)
    def embed(output,texts,model):
        check_pause();switch_model(model);budget(reserve=True);t=perf_counter()
        try:return ORIGINAL_EMBED(output,texts,model)
        finally:budget(seconds=perf_counter()-t)
    def navigate(output,query,body,field,allowed,config,phase):
        check_pause();switch_model(SMALL);budget(reserve=True);t=perf_counter()
        try:return ORIGINAL_NAV(output,query,body,field,allowed,config,phase)
        finally:budget(seconds=perf_counter()-t)
    retrieval.embed=embed;retrieval.call=navigate
    job={'query_id':'CASE:'+item['case_id'],'case_id':item['case_id'],'module':'all_requested'}
    retrieval.retrieval({'navigation_config':manifest['navigation_config'],'jobs':[job]},queries)
    payload=read(out/'records'/job['query_id']/'input.json');assert_label_free(payload)
    if payload['nurse_note']!=note or payload['requested_top_k']!=10 or payload['evidence_mode']!='strict_topk':raise RuntimeError('Retrieval changed source or scope')
    result={'payload':payload,'seconds':perf_counter()-started,'fresh_retrieval':True,'query_count':len(queries)}
    immutable(path,result);return result


def make_d2_request(payload,cap,feedback,patch=False,audit=None,incumbent=None,alternate=None):
    kwargs={'cap':cap,'feedback':feedback}
    if patch:kwargs.update(audit=prefix.worker.compact_audit(audit),incumbent=incumbent,alternative=alternate)
    req=prefix.pilot.build_variant(payload,MODEL,COUNTER,variant='single_copy',**kwargs)
    if patch:req=method.patch_request(req,payload)
    default=prefix.pilot.build_variant(payload,MODEL,COUNTER,variant='single_copy',cap=3072)['messages'][0]['content']
    return prefix.share_prefix(req,COUNTER,audit_default=default)


def infer():
    global ACTIVE_FOLDER,COUNTER,ACTIVE_STAGE
    protect();items=read(INVENTORY)
    if len(items)!=100 or len({i['case_id'] for i in items})!=100:raise RuntimeError('Expected original100 cases')
    models={m['name']:m['digest'] for m in api('/api/tags')['models']}
    if any(models.get(m)!=d for m,d in [(MODEL,BIG_DIGEST),(SMALL,SMALL_DIGEST),(EMBED,EMBED_DIGEST)]):raise RuntimeError('Model fingerprint changed')
    nav=deepcopy(read(NAV_SOURCE)['navigation_config']);nav.update(model=SMALL,expected_model_digest=SMALL_DIGEST,expected_runtime_version=api('/api/version')['version'])
    for item in items:
        if pin(ROOT/item['input'])!=item['sha256']:raise RuntimeError('Case hash changed')
    manifest={'protocol':'fresh100_q36_top10_audit_first_cascade_v1','cohort':DATA.name,'cases':100,'inputs':items,'budget':LIMITS,'model':MODEL,'model_digest':BIG_DIGEST,
              'small_model':SMALL,'small_digest':SMALL_DIGEST,'embedding_model':EMBED,'embedding_digest':EMBED_DIGEST,
              'navigation_config':nav,'runtime':api('/api/version'),'script_sha256':pin(__file__),'method_sha256':pin(method.__file__),
              'reuse':'Existing guideline corpus/native index only; no old cohort retrieval, facts, audit, or proposals.',
              'timing':'Per-case wall clock from immediately before fresh retrieval through terminal final result; includes model switching, all retries and source checks.',
              'score_policy':'Inference process cannot open reference labels. Standalone scorer opens fresh100 reference only after100 terminal records.',
              'corpus_sha256':pin(retrieval.CORPUS),'vectors_sha256':pin(retrieval.VECTORS),'input_inventory_sha256':pin(INVENTORY),
              'dependency_hashes':{str(p.relative_to(ROOT)):pin(p) for p in [Path(retrieval.__file__),Path(prefix.__file__),Path(prefix.pilot.__file__),Path(prefix.d2.__file__),Path(prefix.d2.prior.__file__),Path(prefix.d2.prior.base.__file__),Path(proposal.support.__file__),Path(proposal.m1.__file__),ROOT/'src/occupational_fitness_rag/case_intake/verified_facts.py',ROOT/'src/occupational_fitness_rag/llm.py']}}
    immutable(OUT/'manifest.json',manifest)
    tokenizer=api('/api/show',{'model':MODEL,'verbose':True})['model_info']
    COUNTER=prefix.pilot.installed_qwen_counter({k:v for k,v in tokenizer.items() if k.startswith('tokenizer.')})
    workflow=proposal.legacy.make_workflow(MODEL,BIG_DIGEST);catalogue=read(CATALOGUE)
    OllamaClient.generate=small_or_large_generate
    for i,item in enumerate(items):
        check_pause();folder=OUT/'records'/item['case_id'];folder.mkdir(parents=True,exist_ok=True);ACTIVE_FOLDER=folder
        if (folder/'final.json').exists():continue
        progress(phase='fresh_retrieval',case_id=item['case_id'],completed_cases=i,total_cases=100)
        started=perf_counter();start_wall=now()
        # Resumes keep previously measured stage time; normal first-pass runs use full wall time.
        resumed=sum(read(folder/(n+'.json')).get('seconds',0) for n in ['retrieval','intake'] if (folder/(n+'.json')).exists())
        resumed+=sum(sum(a.get('seconds',0) for a in read(folder/(n+'.json')).get('attempts',[])) for n in ['audit','m1','a','patch'] if (folder/(n+'.json')).exists())
        base=retrieve(item,manifest,folder)['payload'];progress(phase='small_grounded_intake')
        facts=intake(item,base['nurse_note'],workflow,folder)
        verified=proposal.m1.augment_payload(base,facts['facts']);payload=proposal.support.augment(verified,catalogue)
        immutable(folder/'input.json',payload);progress(phase='independent_audit_first')
        audit=stage(folder/'audit.json',lambda cap,fb:make_d2_request(payload,cap,fb),lambda raw,req:prefix.d2.parse_audit(raw,payload,req))
        category=method.early_exit(audit.get('result'))
        if category is not None:
            final={'status':'early_exit','route':'audit_only','result':{'fitness':category,'explanation':'Source-only audit satisfied the programmatic category conditions.','modules':audit['result']['modules']}}
        else:
            progress(phase='complex_m1_proposal')
            m1=stage(folder/'m1.json',lambda cap,fb:proposal.legacy.judge.build_request(verified,MODEL,36864,output_tokens=cap,repair_feedback=fb),lambda raw,req:proposal.legacy.judge.parse_review(raw,verified,req),1536)
            progress(phase='complex_a_proposal')
            a=stage(folder/'a.json',lambda cap,fb:proposal.support.build_request(payload,MODEL,COUNTER,cap=cap,feedback=fb),lambda raw,req:proposal.legacy.judge.parse_review(raw,payload,req))
            if not a.get('result') or not m1.get('result'):
                final={'status':'failed','route':'proposal_failure','result':None,'error':'A required source proposal did not validate'}
            else:
                incumbent=prefix.d2.safe_prediction(a);alternate=prefix.d2.safe_prediction(m1);patch=None
                if audit.get('result'):
                    progress(phase='compact_pq_resolution')
                    patch=stage(folder/'patch.json',lambda cap,fb:make_d2_request(payload,cap,fb,True,audit['result'],incumbent,alternate),lambda raw,req:method.parse_patch(raw,payload,req,incumbent,alternate),4096)
                prepared={'payload':payload,'incumbent':incumbent,'alternate':alternate}
                final={**prefix.worker.final_record(prepared,audit,patch),'route':'complex_pq'}
        final.update(case_id=item['case_id'],labels_opened=False,started_at=start_wall,finished_at=now(),seconds=perf_counter()-started+resumed,
                     timing_basis='fresh_complete_wall' if resumed==0 else 'resumed_recorded_segments',resumed_stage_seconds=resumed)
        immutable(folder/'final.json',final);progress(phase='case_finished',completed_cases=i+1,last_case_seconds=final['seconds'])
    immutable(OUT/'inference_complete.json',{'cases':100,'labels_opened':False});progress('awaiting_score',phase='inference_complete',completed_cases=100)


def score():
    manifest=read(OUT/'manifest.json')
    if read(OUT/'inference_complete.json')!={'cases':100,'labels_opened':False}:raise RuntimeError('Inference incomplete')
    finals=[read(OUT/'records'/i['case_id']/'final.json') for i in manifest['inputs']]
    if any(f['labels_opened'] is not False for f in finals):raise RuntimeError('Missing blinded terminal record')
    # This standalone process alone sees reference labels.
    labels={r['case_id']:r for r in read(REFERENCE/'answer_key.json')['cases']}
    rows=[];mapping={'fit':'yes','unfit':'no','insufficient_information':'undetermined'}
    for item,final in zip(manifest['inputs'],finals,strict=True):
        if labels[item['case_id']]['input_sha256']!=item['sha256'] or pin(ROOT/item['input'])!=item['sha256']:raise RuntimeError('Reference/input hash mismatch')
        fitness=(final.get('result') or {}).get('fitness');reference=mapping[labels[item['case_id']]['reference_label']]
        rows.append({'case_id':item['case_id'],'modules':item['modules'],'reference':reference,'cascade':{'fitness':fitness,'matches_reference':fitness==reference},
                     'seconds':final['seconds'],'route':final['route'],'timing_basis':final['timing_basis']})
    def timing(items):
        values=[r['seconds'] for r in items]
        return {'n':len(values),'sum':sum(values),'mean':mean(values),'median':median(values),'p90':quantiles(values,n=10,method='inclusive')[8],
                'max':max(values),'over_600':sum(t>=600 for t in values)}
    summary=scoring.metrics(rows,'cascade')
    save(OUT/'results.json',{'summary':{'cascade':summary},'timing':timing(rows),
                           'single':timing([r for r in rows if len(r['modules'])==1]),'double':timing([r for r in rows if len(r['modules'])==2]),
                           'early_exits':sum(r['route']=='audit_only' for r in rows),'rows':rows,
                           'meets_accuracy_90':summary['correct']>=90,'meets_mean_under_600':mean(r['seconds'] for r in rows)<600,
                           'meets_every_case_under_600':max(r['seconds'] for r in rows)<600,'scored_at':now()})
    progress('completed',phase='independently_scored',completed_cases=100,correct=summary['correct'],accuracy=summary['accuracy_all'])


def main():
    OUT.mkdir(parents=True,exist_ok=True);parser=argparse.ArgumentParser();parser.add_argument('command',choices=['run','infer','score']);parser.add_argument('--lock-fd',type=int);args=parser.parse_args()
    for sig in [signal.SIGINT,signal.SIGTERM]:signal.signal(sig,stop)
    try:
        if args.command=='run':
            with (BASE/'local_model_experiment.lock').open('a') as lease:
                fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB);check_pause()
                if not (OUT/'inference_complete.json').exists():
                    if api('/api/ps')['models']:raise RuntimeError('Another local model is loaded')
                    result=subprocess.run([sys.executable,'-u','-m',__spec__.name,'infer','--lock-fd',str(lease.fileno())],pass_fds=(lease.fileno(),))
                    for m in api('/api/ps')['models']:
                        if m['name'] in {MODEL,SMALL,EMBED}:api('/api/embed' if m['name']==EMBED else '/api/generate',{'model':m['name'],'keep_alive':0,**({'input':[]} if m['name']==EMBED else {})})
                    if result.returncode:return result.returncode
                check_pause();subprocess.run([sys.executable,'-u','-m',__spec__.name,'score'],check=True)
        elif args.command=='infer':
            if args.lock_fd is None:parser.error('infer requires supervisor lock')
            fcntl.flock(args.lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB);infer()
        else:score()
    except BudgetExhausted:progress('budget_exhausted');return 76
    except proposal.legacy.PauseRequested:progress('paused');return 75
    except Exception as exc:progress('stopped',error=f'{type(exc).__name__}: {exc}');raise
    return 0

if __name__=='__main__':sys.exit(main())
