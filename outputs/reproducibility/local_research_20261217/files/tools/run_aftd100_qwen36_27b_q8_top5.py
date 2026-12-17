"""Qwen3.6 27B Q8 exact Top5 direct on the same frozen 100-case inputs."""
import argparse
import fcntl
import sys
from datetime import datetime, timezone
from pathlib import Path
from tools import run_aftd100_paired as parent

ROOT=parent.ROOT
DATA=parent.DATA
BASE=parent.OUT
OUT=ROOT/'outputs/experiments/aftd100_qwen36_27b_q8_top5_direct_20261204'
MODEL='qwen3.6:27b-q8_0'
read=parent.read
save=parent.save
pin=parent.paired.pin

def status(stage,**data):
    obj={'stage':stage,'updated_at':datetime.now(timezone.utc).isoformat(),**data}
    save(OUT/'progress.json',obj)
    print(obj,flush=True)

def protect():
    from tools.run_aftd100_qwen36_serial_stage import protect as block_all_references
    block_all_references()

def prepare():
    old=read(BASE/'manifest.json');inventory=read(DATA/'input_inventory.json')
    assert pin(DATA/'input_inventory.json')==old['inputs_sha256']
    assert len(inventory)==100 and {i['case_id'] for i in inventory}=={j['case_id'] for j in old['jobs']}
    assert pin(parent.CORPUS)==old['corpus_sha256']
    tags={m['name']:m for m in parent.core.local_get(parent.paired.ENDPOINT,'/api/tags')['models']}
    assert tags[MODEL]['digest']=='80152c7d70ac9ce1a025b7882cde8bc8ce4d1a0d76fb543cc4baa9a81f6702e9','Installed 27B Q8 checkpoint changed'
    assert tags[MODEL]['details']['quantization_level']=='Q8_0'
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
        q,r=parent.core.judge.case_observation(item['case_id'],qmap,rankings,parent.METHOD)
        previous=read(BASE/'records'/q['query_id']/'input.json')
        assert r['source_ids']==previous['retrieved_source_ids']
        payload=parent.core.judge.build_payload(q,r,units,5,'strict_topk')
        assert payload['nurse_note']==previous['nurse_note']==note
        assert payload['retrieved_source_ids']==previous['retrieved_source_ids'][:5]
        for new,old_source in zip(payload['guideline_evidence'],previous['guideline_evidence'][:5],strict=True):assert new==old_source
        request=parent.core.judge.build_request(payload,MODEL,old['context'])
        assert request['model']==MODEL and request['think'] is False
        path=OUT/'records'/item['case_id']/'input.json'
        if path.exists():assert read(path)==payload
        else:save(path,payload)
        jobs.append({'case_id':item['case_id'],'input_sha256':pin(path),'note_sha256':item['sha256'],
                     'retrieved':len(payload['guideline_evidence']),'payload_sha256':parent.digest(payload),'request_sha256':parent.digest(request)})
    manifest={'protocol':'aftd100_qwen36_27b_q8_top5_direct_legacy_v1','model':MODEL,'model_digest':tags[MODEL]['digest'],'model_quantization':tags[MODEL]['details']['quantization_level'],
      'schedule':'strict serial; single inference process; separate offline scoring',
      'timing_policy':'Measured API wall time includes retries and possible Ollama internal queue time; excludes retrieval and application scheduling gaps',
      'method':parent.METHOD,'top_k':5,'screening':False,'evidence_mode':'strict_topk','context':old['context'],
      'temperature':0,'seed':0,'think':False,'judge_output_tokens':1536,'judge_protocol':parent.core.judge.PROTOCOL,
      'cases':100,'parent_manifest_sha256':pin(BASE/'manifest.json'),'input_inventory_sha256':pin(DATA/'input_inventory.json'),
      'corpus_sha256':pin(parent.CORPUS),'runner_sha256':pin(__file__),'judge_source_sha256':pin(parent.core.judge.__file__),
      'assessment_source_sha256':pin(parent.core.__file__),'jobs':jobs,
      'retrieval_policy':'Exact prefix of the same frozen case-level PageIndex/RRF/Literal-facet rankings; no reranking, screening, expansion or padding.',
      'reference_policy':'Inference blocks data reference/gold files AND previous scored reports. A separate scoring process runs only after all100 cases attempted.'}
    if (OUT/'manifest.json').exists():assert read(OUT/'manifest.json')==manifest
    else:save(OUT/'manifest.json',manifest)
    return manifest

def infer(prepare_only=False):
    protect()
    # Deliberate negative checks prove the guard blocks both old and new labels.
    for p in [DATA/'reference/answer_key.json',BASE/'results.json',OUT/'results.json',ROOT/'outputs/experiments/aftd100_qwen35_9b_q8_top10_paired_20261202/results.json',ROOT/'outputs/experiments/aftd100_qwen36_27b_q8_top10_paired_20261202/full_top10/results.json']:
        try:p.read_bytes()
        except PermissionError:continue
        raise AssertionError('Answer isolation failed')
    manifest=prepare()
    save(OUT/'leakage_preflight.json',{'status':'passed','source_gold_open':'blocked','old_scored_report_open':'blocked','previous9B_results_open':'blocked','own_results_open':'blocked',
        'cases_verified':100,'original_note_and_source_texts_preserved':True,'exact_top5_prefix_verified':True,
        'all_requests_built_with_legacy_protocol':True})
    if prepare_only:status('prepared',cases=100);return
    parent.core.MODEL=MODEL
    for i,job in enumerate(manifest['jobs'],1):
        if (OUT/'pause.request').exists():status('paused',completed_cases=i-1);return
        folder=OUT/'records'/job['case_id'];path=folder/'input.json'
        assert pin(path)==job['input_sha256']
        payload=read(path);assert parent.digest(payload)==job['payload_sha256']
        status('judgment',case_id=job['case_id'],completed_cases=i-1,total_cases=100)
        parent.core.assess(payload,manifest['context'],folder/'assessment.json',parent.paired.ENDPOINT,manifest)
        status('case_finished',case_id=job['case_id'],completed_cases=i,total_cases=100)
    save(OUT/'inference_complete.json',{'cases_attempted':100,'labels_opened':False,'completed_at':datetime.now(timezone.utc).isoformat()})
    status('inference_complete',completed_cases=100)

def score():
    assert (OUT/'inference_complete.json').exists(),'Reference scoring prohibited until all inference is complete'
    manifest=read(OUT/'manifest.json');gold={r['case_id']:r for r in read(DATA/'reference/answer_key.json')['cases']}
    labels={'fit':'yes','unfit':'no','insufficient_information':'undetermined'};rows=[]
    for job in manifest['jobs']:
        assert job['note_sha256']==gold[job['case_id']]['input_sha256']
        record=read(OUT/'records'/job['case_id']/'assessment.json');result=record.get('result')
        prediction=(result or {}).get('fitness');reference=labels[gold[job['case_id']]['reference_label']]
        rows.append({'case_id':job['case_id'],'reference':reference,'fitness':prediction,
          'matches_reference':prediction==reference if result else None,'status':record['status'],
          'seconds':sum(a.get('seconds',0) for a in record.get('attempts',[])),'result':result})
    valid=[r for r in rows if r['fitness']];correct=sum(r['matches_reference'] is True for r in rows)
    summary={'valid':len(valid),'failed':100-len(valid),'correct':correct,'accuracy_valid':correct/len(valid) if valid else None,
      'accuracy_all':correct/100,'average_seconds':sum(r['seconds'] for r in valid)/len(valid) if valid else None}
    save(OUT/'results.json',{'summary':summary,'rows':rows,'scored_at':datetime.now(timezone.utc).isoformat(),
      'reference_usage':'offline after completion; never passed to model'})
    status('finished',summary=summary)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--score-only',action='store_true');p.add_argument('--prepare-only',action='store_true');args=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    score() if args.score_only else infer(args.prepare_only)
