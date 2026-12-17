"""Label-free routing replay over already-scored DEVELOPMENT records. No model calls."""
import json
from pathlib import Path
from statistics import mean
from occupational_fitness_rag.evaluation.comparative_correction_repaired import audit_category
from tools import experiment_observatory as obs

OUT=Path(__file__).resolve().parent
BASE=obs.BASE
COMPACT=BASE/'aftd100_q36_d2_compact_20261215'
PREPARED=BASE/'aftd100_q36_correction_d2'
M1=BASE/'aftd100_qwen36_top10_verified_facts_20261209'
A=BASE/'aftd100_q36_accuracy_20261210'

# Freeze two source-only rules BEFORE opening any scored labels. Neither sees case IDs,
# correctness, reference labels, ground-truth modules, or execution duration.
RULES={
    'defer_m1_and_pq':'A category equals the independently validated audit category; skip M1 and P/Q only on agreement.',
    'retain_m1_skip_pq':'A, M1 and the independently validated audit category all agree; skip P/Q only on agreement.',
    'audit_first_exit':'Run source-only audit before proposals. If existing programmatic audit_category validates a category, return it; otherwise generate A/M1 and run P/Q.',
}

def read(p):return json.loads(p.read_text())
def seconds(p):return sum(a.get('seconds',0) for a in read(p).get('attempts',[])) if p.exists() else 0

manifest=read(PREPARED/'manifest.json')
rows=[]
for item in manifest['inputs']:
    cid=item['case_id'];folder=COMPACT/'records'/cid
    packet=read(PREPARED/'inputs'/cid/'input.json')
    audit=read(folder/'audit.json').get('result')
    ac=audit_category(audit) if audit else None
    a=packet['incumbent']['fitness'];m1=packet['alternate']['fitness']
    final=read(folder/'final.json')['result']['fitness']
    intake=read(M1/'records'/cid/'pair.json')['historical_intake_seconds']
    m1_seconds=seconds(M1/'records'/cid/'prerouted.json')
    a_seconds=seconds(A/'records/a'/cid/'judgment.json')
    audit_seconds=seconds(folder/'audit.json');patch_seconds=seconds(folder/'patch.json')
    cost=intake+m1_seconds+a_seconds+audit_seconds+patch_seconds
    candidates={}
    for rule in RULES:
        fast=(ac is not None) if rule=='audit_first_exit' else (ac is not None and ac==a and (rule!='retain_m1_skip_pq' or m1==a))
        saved=(patch_seconds+(m1_seconds if rule in ['defer_m1_and_pq','audit_first_exit'] else 0)+(a_seconds if rule=='audit_first_exit' else 0)) if fast else 0
        candidates[rule]={'prediction':(ac if rule=='audit_first_exit' else a) if fast else final,'early_exit':fast,'seconds_estimate_excluding_retrieval':cost-saved,'saved_recorded_seconds':saved}
    rows.append({'case_id':cid,'modules':item['modules'],'baseline':final,'original_seconds_excluding_retrieval':cost,
                 'stage_seconds':{'intake':intake,'m1':m1_seconds,'a':a_seconds,'audit':audit_seconds,'patch':patch_seconds},'candidates':candidates})

# Reference access happens only after all label-free routing decisions have been made.
scored=read(COMPACT/'results.json')
labels={r['case_id']:r['reference'] for r in scored['rows']}
retrieval=obs.retrieval_timing('旧100例')
ret=retrieval['seconds']/100
summary={}
for rule in ['baseline',*RULES]:
    result=[]
    for row in rows:
        label=labels[row['case_id']]
        c=row['candidates'].get(rule)
        pred=c['prediction'] if c else row['baseline']
        seconds=(c['seconds_estimate_excluding_retrieval'] if c else row['original_seconds_excluding_retrieval'])+ret
        result.append({'case_id':row['case_id'],'modules':row['modules'],'prediction':pred,'reference':label,'correct':pred==label,
                       'seconds_estimate':seconds,'early_exit':c['early_exit'] if c else False})
    summary[rule]={'n':len(result),'correct':sum(x['correct'] for x in result),'false_clearance':sum(x['prediction']=='yes' and x['reference']=='no' for x in result),
                   'early_exits':sum(x['early_exit'] for x in result),'mean_seconds_estimate':mean(x['seconds_estimate'] for x in result),
                   'over_600_seconds_estimate':sum(x['seconds_estimate']>=600 for x in result),
                   'single':{'n':sum(len(x['modules'])==1 for x in result),'mean_seconds_estimate':mean(x['seconds_estimate'] for x in result if len(x['modules'])==1)},
                   'double':{'n':sum(len(x['modules'])==2 for x in result),'mean_seconds_estimate':mean(x['seconds_estimate'] for x in result if len(x['modules'])==2)},
                   'regressed_vs_94':sum(labels[x['case_id']]==x['baseline'] and x['candidates'].get(rule,{}).get('prediction',x['baseline'])!=labels[x['case_id']] for x in rows),
                   'corrected_vs_94':sum(labels[x['case_id']]!=x['baseline'] and x['candidates'].get(rule,{}).get('prediction',x['baseline'])==labels[x['case_id']] for x in rows)}
result={'mode':'offline_development_counterfactual_replay','rules':RULES,'summary':summary,
        'timing_note':'Skipped-call subtraction from historical timings, including all recorded remaining attempts; retrieval is historical recorded lower bound. Altered call order, KV checkpoint reuse, prompt changes and source data may change real timings and outputs. Not a new inference run or held-out validation.',
        'stage_mean_seconds':{s:mean(r['stage_seconds'][s] for r in rows) for s in rows[0]['stage_seconds']},
        'retrieval_mean_seconds_recorded':ret,'rows':rows}
(OUT/'replay_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))
