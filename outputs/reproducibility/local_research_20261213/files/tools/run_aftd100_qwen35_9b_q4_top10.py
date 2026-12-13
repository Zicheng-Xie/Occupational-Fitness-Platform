"""Paired Qwen3.5 9B Q4 Top10 screening/direct on the same new100 frozen retrievals."""
import argparse
import fcntl
import sys
from datetime import datetime, timezone
from pathlib import Path
from tools import run_aftd100_paired as parent

ROOT=parent.ROOT
DATA=parent.DATA
BASE=parent.OUT
OUT=ROOT/'outputs/experiments/aftd100_qwen35_9b_q4_top10_paired_20261205'
MODEL='qwen3.5:9b-q4_K_M'
read=parent.read
save=parent.save
pin=parent.paired.pin

def status(stage,**values):
    obj={'stage':stage,'model':MODEL,'updated_at':datetime.now(timezone.utc).isoformat(),**values}
    save(OUT/'progress.json',obj);print(obj,flush=True)

def protect():
    def audit(event,args):
        if event!='open' or not isinstance(args[0],(str,bytes,Path)):return
        p=Path(args[0]).resolve();s=str(p)
        gold='/data/cases/' in s and ('/reference/' in s or '/gold/' in s)
        scored=p.is_relative_to(ROOT/'outputs') and p.name in {'results.json','index.html','live.html','data.json','answer_key.json'}
        if gold or scored:raise PermissionError('Source references and all scored reports are forbidden in inference')
    sys.addaudithook(audit)

def configure():
    parent.core.MODEL=MODEL;parent.core.OUT=OUT
    parent.paired.MODEL=MODEL;parent.paired.OUT=OUT

def prepare():
    configure()
    old=read(BASE/'manifest.json');inventory=read(DATA/'input_inventory.json')
    assert len(inventory)==100 and len({r['case_id'] for r in inventory})==100
    assert pin(DATA/'input_inventory.json')==old['inputs_sha256']
    assert {i['case_id'] for i in inventory}=={j['case_id'] for j in old['jobs']}
    assert pin(parent.CORPUS)==old['corpus_sha256']
    tags={m['name']:m for m in parent.core.local_get(parent.paired.ENDPOINT,'/api/tags')['models']}
    model=tags[MODEL]
    assert model['digest']=='56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90','Installed model checkpoint changed'
    assert model['details']['quantization_level']=='Q4_K_M'
    show=parent.core.judge.local_post(parent.paired.ENDPOINT,'/api/show',{'model':MODEL})
    limits=[v for k,v in show['model_info'].items() if k.endswith('.context_length')]
    assert limits and min(limits)>=old['context']
    units={u['source_id']:u for u in read(parent.CORPUS)['units']}
    queries=read(BASE/'queries.json');qmap={q['query_id']:q for q in queries}
    rankings={(q['query_id'],parent.METHOD):read(BASE/'rankings'/f"{q['query_id']}.json") for q in queries}
    jobs=[]
    for item in inventory:
        assert pin(ROOT/item['input'])==item['sha256']
        note=(ROOT/item['input']).read_text(encoding='utf-8')
        q,rank=parent.core.judge.case_observation(item['case_id'],qmap,rankings,parent.METHOD)
        payload=parent.core.judge.build_payload(q,rank,units,10,'strict_topk')
        original=BASE/'records'/q['query_id']/'input.json'
        assert payload==read(original) and payload['nurse_note']==note
        request=parent.core.judge.build_request(payload,MODEL,old['context'])
        selector=parent.core.selector_request(payload,old['context'])
        assert request['model']==selector['model']==MODEL
        assert request['think'] is selector['think'] is False
        dest=OUT/'records'/q['query_id']/'input.json'
        if dest.exists():assert dest.read_bytes()==original.read_bytes()
        else:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(original.read_bytes())
        jobs.append({'query_id':q['query_id'],'case_id':item['case_id'],'module':'all_requested','note_sha256':item['sha256'],
                     'input_sha256':pin(dest),'payload_sha256':parent.digest(payload),
                     'judge_request_sha256':parent.digest(request),'selector_request_sha256':parent.digest(selector)})
    manifest={'protocol':'aftd100_qwen35_9b_q4_top10_screened_vs_direct_legacy_v1','model':MODEL,'model_digest':model['digest'],
      'model_size':model['size'],'context':old['context'],'method':parent.METHOD,'top_k':10,'evidence_mode':'strict_topk',
      'temperature':0,'seed':0,'think':False,'selector_output_tokens':3072,'judge_output_tokens':1536,
      'cases':100,'planned_judgments':200,'execution_order':['full_top10 all100','screened all100'],'execution_policy':'strict sequential; one inference process',
      'timing_policy':'Measured API wall time includes retries and possible Ollama internal queue time; excludes retrieval and application scheduling gaps','selector_system':parent.core.SELECTOR,'judge_protocol':parent.core.judge.PROTOCOL,
      'parent_manifest_sha256':pin(BASE/'manifest.json'),'input_inventory_sha256':pin(DATA/'input_inventory.json'),
      'corpus_sha256':pin(parent.CORPUS),'sources':{str(Path(p).resolve().relative_to(ROOT)):pin(p) for p in [__file__,parent.core.__file__,parent.paired.__file__,parent.core.judge.__file__,parent.paired.recovery.__file__,parent.paired.indices.__file__]},
      'retrieval_policy':'Reuse unchanged case-level frozen PageIndex/RRF/Literal-facets Top10 originals for paired/model comparability. No reference expansion or padding.',
      'screening_policy':'Every retrieved source gets keep/drop/reason; no fixed retention count; complete kept originals only, no selection reasons passed to judgment.',
      'reference_policy':'Inference blocks source reference/gold files and ALL previous scored reports. Only separate post-inference scoring reads answers.',
      'selection_recovery':'Same quote-validation and sentence-index binding repairs as the previous Top10 paired experiment; all attempts retained.',
      'schedule':'Serial-stage runner executes all100 direct judgments first; only after direct completion and offline scoring does it execute selection and screened judgment for100 cases.','jobs':jobs}
    if (OUT/'manifest.json').exists():assert read(OUT/'manifest.json')==manifest,'Frozen configuration changed'
    else:save(OUT/'manifest.json',manifest);save(OUT/'model_metadata.json',{'installed':model,'show':show})
    return manifest,units

def infer(prepare_only=False):
    protect()
    for path in [DATA/'reference/answer_key.json',BASE/'results.json',BASE.parent/'aftd100_qwen38_top5_direct_20261202/results.json',OUT/'results.json',BASE.parent/'aftd100_qwen35_9b_q8_top10_paired_20261202/results.json',BASE.parent/'aftd100_qwen35_9b_q8_top5_direct_20261202/results.json',BASE.parent/'aftd100_qwen35_9b_q4_top5_direct_20261202/results.json']:
        try:path.read_bytes()
        except PermissionError:continue
        raise AssertionError('Reference/report isolation failed')
    manifest,units=prepare()
    save(OUT/'leakage_preflight.json',{'status':'passed','source_gold_open':'blocked','old_top10_results_open':'blocked',
      'old_top5_results_open':'blocked','own_results_open':'blocked','all_previous9B_scored_reports_open':'blocked','cases_verified':100,'exact_original_notes_and_top10_sources':True,
      'all100_selector_and_legacy_requests_built':True,'selection_reasons_excluded_from_judgment':True})
    if prepare_only:status('prepared',cases=100);return
    for i,job in enumerate(manifest['jobs'],1):
        if (OUT/'pause.request').exists():status('paused',completed_cases=i-1);return
        status('processing',completed_cases=i-1,total_cases=100,case_id=job['case_id'])
        if not parent.paired.run_job(job,manifest,units):status('paused',completed_cases=i-1);return
        status('case_finished',completed_cases=i,total_cases=100,case_id=job['case_id'])
    save(OUT/'inference_complete.json',{'cases_attempted':100,'labels_opened':False,'completed_at':datetime.now(timezone.utc).isoformat()})
    status('inference_complete',completed_cases=100)

def score():
    assert (OUT/'inference_complete.json').exists(),'No reference reads before all inference completes'
    manifest=read(OUT/'manifest.json');gold={r['case_id']:r for r in read(DATA/'reference/answer_key.json')['cases']}
    label={'fit':'yes','unfit':'no','insufficient_information':'undetermined'};rows=[]
    for job in manifest['jobs']:
        assert job['note_sha256']==gold[job['case_id']]['input_sha256']
        folder=OUT/'records'/job['query_id'];row={'case_id':job['case_id'],'reference':label[gold[job['case_id']]['reference_label']],'arms':{}}
        for arm in ('screened','full_top10'):
            record=read(folder/(arm+'.json'));result=record.get('result')
            row['arms'][arm]={'status':record['status'],'result':result,'fitness':(result or {}).get('fitness'),
                              'seconds':sum(a.get('seconds',0) for a in record.get('attempts',[]))}
        rows.append(row)
    common=[r for r in rows if all(r['arms'][a]['fitness'] for a in ('screened','full_top10'))];summary={}
    for arm in ('screened','full_top10'):
        valid=[r for r in rows if r['arms'][arm]['fitness']];correct=sum(r['arms'][arm]['fitness']==r['reference'] for r in valid)
        summary[arm]={'valid':len(valid),'failed':100-len(valid),'correct':correct,'accuracy_valid':correct/len(valid) if valid else None,
                      'accuracy_all':correct/100,'common_n':len(common),'common_correct':sum(r['arms'][arm]['fitness']==r['reference'] for r in common)}
    changes={'screened_only_correct':sum(r['arms']['screened']['fitness']==r['reference'] and r['arms']['full_top10']['fitness']!=r['reference'] for r in common),
             'direct_only_correct':sum(r['arms']['full_top10']['fitness']==r['reference'] and r['arms']['screened']['fitness']!=r['reference'] for r in common)}
    save(OUT/'results.json',{'summary':summary,'paired_changes':changes,'rows':rows,'scored_at':datetime.now(timezone.utc).isoformat(),
                           'reference_usage':'Offline only after inference_complete'})
    status('finished',summary=summary,paired_changes=changes)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare-only',action='store_true');p.add_argument('--score-only',action='store_true');args=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    score() if args.score_only else infer(args.prepare_only)
