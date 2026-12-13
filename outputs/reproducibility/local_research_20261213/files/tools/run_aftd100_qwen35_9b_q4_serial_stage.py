"""Run one frozen Qwen3.5 9B Q4 arm, with labels isolated from inference."""
import argparse
import fcntl
import sys
from pathlib import Path
from datetime import datetime, timezone
from tools import run_aftd100_qwen35_9b_q4_top10 as exp


def marker(arm):
    return exp.OUT/(arm+'_inference_complete.json')


def protect():
    exp.protect()
    def audit(event,args):
        if event=='open' and isinstance(args[0],(str,bytes,Path)):
            p=Path(args[0]).resolve()
            if p.is_relative_to(exp.ROOT/'outputs') and p.name.endswith('results.json'):
                raise PermissionError('All scored results are forbidden in inference')
    sys.addaudithook(audit)


def infer(arm):
    protect();exp.configure()
    for p in [exp.DATA/'reference/answer_key.json',exp.OUT/'results.json',exp.OUT/'full_top10/results.json']:
        try:p.read_bytes()
        except PermissionError:continue
        raise AssertionError('Reference isolation failed')
    m=exp.read(exp.OUT/'manifest.json')
    for source,h in m['sources'].items():assert exp.pin(exp.ROOT/source)==h,'Frozen inference source changed'
    assert exp.pin(exp.parent.CORPUS)==m['corpus_sha256']
    tags=exp.parent.core.local_get(exp.parent.paired.ENDPOINT,'/api/tags')['models']
    assert next(t for t in tags if t['name']==exp.MODEL)['digest']==m['model_digest']
    units={u['source_id']:u for u in exp.read(exp.parent.CORPUS)['units']}
    if arm=='screened':assert marker('full_top10').exists(),'Direct arm must finish first'
    exp.save(exp.OUT/('serial_'+arm+'_preflight.json'),{'source_gold_open':'blocked','all_scored_reports_open':'blocked','model':exp.MODEL,'frozen_sources_verified':True,'arm':arm})
    for i,j in enumerate(m['jobs'],1):
        if (exp.OUT/'pause.request').exists():exp.status('paused',arm=arm);return
        folder=exp.OUT/'records'/j['query_id'];p=folder/'input.json'
        assert exp.pin(p)==j['input_sha256']
        payload=exp.read(p);assert exp.parent.digest(payload)==j['payload_sha256']
        exp.status('processing',arm=arm,completed_cases=i-1,total_cases=100,case_id=j['case_id'])
        if arm=='full_top10':
            request=exp.parent.core.judge.build_request(payload,exp.MODEL,m['context'])
            assert exp.parent.digest(request)==j['judge_request_sha256']
            exp.parent.paired.set_active(j,'full_top10')
            exp.parent.core.assess(payload,m['context'],folder/'full_top10.json',exp.parent.paired.ENDPOINT,m)
        else:
            if not exp.parent.paired.terminal(folder/'selection.json','selections'):
                exp.parent.paired.set_active(j,'selection')
                exp.parent.paired.select(payload,folder/'selection.json',m)
            if (exp.OUT/'pause.request').exists():exp.status('paused',arm=arm);return
            if not exp.parent.paired.terminal(folder/'screened.json','result'):
                exp.parent.paired.set_active(j,'screened')
                selection=exp.read(folder/'selection.json')
                if selection.get('selections') is None:
                    exp.save(folder/'screened.json',{'status':'failed','error':'Selection validation failed; no screened judgment accepted','attempts':[]})
                else:
                    filtered=exp.parent.core.filtered_payload(payload,selection['selections'],units)
                    exp.parent.core.assess(filtered,m['context'],folder/'screened.json',exp.parent.paired.ENDPOINT,m)
        exp.status('case_finished',arm=arm,completed_cases=i,total_cases=100,case_id=j['case_id'])
    exp.save(marker(arm),{'arm':arm,'cases_attempted':100,'labels_opened':False,'completed_at':datetime.now(timezone.utc).isoformat()})
    if arm=='screened':
        exp.save(exp.OUT/'inference_complete.json',{'cases_attempted':100,'labels_opened':False,'completed_at':datetime.now(timezone.utc).isoformat(),'schedule':'direct100 before screened100; prior completed records retained'})
    exp.status('inference_complete',arm=arm,completed_cases=100)


def score(arm):
    assert marker(arm).exists(),'No reference scoring before the entire arm finishes'
    if arm=='screened':exp.score();return
    m=exp.read(exp.OUT/'manifest.json');gold={r['case_id']:r for r in exp.read(exp.DATA/'reference/answer_key.json')['cases']}
    label={'fit':'yes','unfit':'no','insufficient_information':'undetermined'};rows=[]
    for j in m['jobs']:
        assert j['note_sha256']==gold[j['case_id']]['input_sha256']
        r=exp.read(exp.OUT/'records'/j['query_id']/'full_top10.json');prediction=(r.get('result') or {}).get('fitness');ref=label[gold[j['case_id']]['reference_label']]
        rows.append({'case_id':j['case_id'],'reference':ref,'fitness':prediction,'matches_reference':prediction==ref if prediction else None,'status':r['status']})
    valid=sum(r['fitness'] is not None for r in rows);correct=sum(r['matches_reference'] is True for r in rows)
    exp.save(exp.OUT/'full_top10/results.json',{'summary':{'valid':valid,'failed':100-valid,'correct':correct,'accuracy_all':correct/100,'accuracy_valid':correct/valid if valid else None},'rows':rows,'reference_usage':'Offline after direct-arm completion; later screened inference blocks this file'})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--arm',choices=['full_top10','screened'],required=True);p.add_argument('--score-only',action='store_true');a=p.parse_args()
    lock=(exp.OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    score(a.arm) if a.score_only else infer(a.arm)
