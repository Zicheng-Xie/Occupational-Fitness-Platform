"""Post-inference scorer for the fresh cohort. This is the sole label-reading process."""
from __future__ import annotations
from collections import Counter
from statistics import mean
from tools import run_fresh100_q35_screened_d2 as exp


def require_finished(manifest):
    marker=exp.read(exp.OUT/'inference_complete.json')
    assert marker['cases']==100 and marker['labels_opened'] is False
    assert manifest['sources']==exp.sources()
    assert manifest['input_inventory_sha256']==exp.pin(exp.DATA/'input_inventory.json')
    assert len(manifest['inputs'])==100
    for item in manifest['inputs']:
        final=exp.read(exp.OUT/'records'/item['case_id']/'final.json')
        assert final['labels_opened'] is False
        assert final['status'] in {'failed','retained','corrected'}
        assert item['sha256']==exp.pin(exp.ROOT/item['input'])


def metrics(rows,arm):
    valid=[r for r in rows if r[arm]['fitness'] in {'yes','no','undetermined'}]
    correct=sum(r[arm]['fitness']==r['reference'] for r in valid)
    classes={}
    for c in ['yes','no','undetermined']:
        tp=sum(r['reference']==c and r[arm]['fitness']==c for r in rows)
        actual=sum(r['reference']==c for r in rows);pred=sum(r[arm]['fitness']==c for r in rows)
        classes[c]={'actual':actual,'predicted':pred,'correct':tp,'f1':2*tp/(actual+pred) if actual+pred else 0}
    return {'denominator':100,'valid':len(valid),'failed':100-len(valid),'correct':correct,'accuracy_all':correct/100,
            'accuracy_valid':correct/len(valid) if valid else None,'classes':classes,'macro_f1':mean(v['f1'] for v in classes.values()),
            'false_fit_reference_unfit':sum(r['reference']=='no' and r[arm]['fitness']=='yes' for r in rows)}


def score():
    manifest=exp.read(exp.OUT/'manifest.json');require_finished(manifest)
    # All verification and terminal-state checks above MUST precede this open.
    key={r['case_id']:r for r in exp.read(exp.REFERENCE/'answer_key.json')['cases']}
    assert set(key)=={i['case_id'] for i in manifest['inputs']}
    mapping={'fit':'yes','unfit':'no','insufficient_information':'undetermined'};rows=[]
    for item in manifest['inputs']:
        cid=item['case_id'];folder=exp.OUT/'records'/cid
        assert key[cid]['input_sha256']==item['sha256']
        final=exp.read(folder/'final.json');row={'case_id':cid,'modules':item['modules'],'reference':mapping[key[cid]['reference_label']],
            'status':final['status'],'audit_failed':final.get('audit_failed',False),'patch_failed':final.get('patch_failed',False),
            'gate':final.get('gate',{}),'seconds':0}
        for arm,name in [('direct','full_top10'),('screened','screened'),('d2','final')]:
            r=exp.read(folder/(name+'.json')) if (folder/(name+'.json')).exists() else {}
            fitness=(r.get('result') or {}).get('fitness')
            row[arm]={'fitness':fitness,'matches_reference':fitness==row['reference'] if fitness else None}
        for name in ['full_top10','selection','selection_index_retry','screened','audit','patch']:
            p=folder/(name+'.json')
            if p.exists():row['seconds']+=sum(a.get('seconds',0) for a in exp.read(p).get('attempts',[]))
        rows.append(row)
    summary={arm:metrics(rows,arm) for arm in ['direct','screened','d2']}
    paired={}
    for arm in ['direct','screened']:
        common=[r for r in rows if r[arm]['fitness'] and r['d2']['fitness']]
        gain=sum(not r[arm]['matches_reference'] and r['d2']['matches_reference'] for r in common)
        loss=sum(r[arm]['matches_reference'] and not r['d2']['matches_reference'] for r in common)
        paired[arm]={'common_valid':len(common),'corrected':gain,'regressed':loss,'net':gain-loss,
                     'same':sum(r[arm]['fitness']==r['d2']['fitness'] for r in common)}
    assert Counter(r['reference'] for r in rows)==Counter(yes=40,no=40,undetermined=20)
    result={'cohort':manifest['cohort'],'model':exp.MODEL,'method':'Top10 screened -> current screened D2',
            'summary':summary,'paired':paired,'audit_failed':sum(r['audit_failed'] for r in rows),'patch_failed':sum(r['patch_failed'] for r in rows),
            'mean_case_model_seconds':mean(r['seconds'] for r in rows),'total_budget':exp.read(exp.OUT/'total_budget.json'),
            'rows':rows,'scored_at':exp.now(),'reference_usage':'Separate scorer after all100 terminal records; no interim label access in inference'}
    exp.save(exp.OUT/'results.json',result)
    print({k:v for k,v in result.items() if k not in {'rows'}},flush=True)
    return result

if __name__=='__main__':score()
