"""Merge fixed Top-5 model runs and both Top-10 evidence policies in the existing page."""
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import json,re,shutil
from tools import report_local_judgment_statistics as b
from tools import run_top10_screening as ten
from tools.retry_top10_selection_indices import bind
from occupational_fitness_rag.provenance import digest,sha256_bytes


def build():
    d=b.read(b.OUTPUT/'data.json');c=d['comparison'];pairs={(p['case_id'],p['module']):p for p in c['pairs']}
    rows_by={'q9':c['nine_rows'],'q8':c['q8_rows'],'q4':c['q4_rows'],'q27':d['rows']}
    definitions={k:{'model':c['models'][k],'top_k':5,'screening':False,'disk_bytes':c['disk_bytes'][k]} for k in c['order']}
    manifest=b.read(ten.OUT/'manifest.json');gold=b.read(b.ROOT/c['gold_path']);assert digest(gold)==c['gold_sha256']
    golds={r['case_id']:r for r in gold['cases']};ten_pairs={};selected_counts=[];source_files=[]
    for key,arm in [('top10_full','full_top10'),('top10_screened','screened')]:
        definitions[key]={'model':manifest['model'],'top_k':10,'screening':key=='top10_screened','disk_bytes':c['disk_bytes']['q27']};rows=[]
        for job in manifest['jobs']:
            scope=(job['case_id'],job['module']);p=pairs[scope];label=golds[job['case_id']];ref=b.EXPECTED[label['expected_outcome'] if job['module']=='all_requested' else label['module_outcomes'][job['module']]];assert ref==p['reference']
            root=ten.OUT/'records'/job['query_id'];payload=b.read(root/'input.json');record=b.read(root/(arm+'.json'));selection=b.read(root/'selection.json');a=record.get('result')
            assert payload['nurse_note']==record['payload']['nurse_note']
            assert record['model_digest']==manifest['model_digest'] and record['request']['model']==manifest['model']
            assert record['payload_sha256']==digest(record['payload'])
            old=next(r for r in d['rows'] if (r['case_id'],r['module'])==scope);original=b.read(b.ROOT/old['record_path']);assert original['payload']['nurse_note']==payload['nurse_note']
            assert original['request']['options']==record['request']['options']
            if a:
                attempt=next(t for t in reversed(record['attempts']) if t.get('raw_response') and 'error' not in t)
                if record['payload']['guideline_evidence']:assert b.judge.parse_review(attempt['raw_response'],record['payload'],attempt['request'])==a
                else:
                    b.judge.validate_completion(attempt['raw_response'],attempt['request']);assert a['fitness']=='undetermined' and not a['checks']
            if key=='top10_full':assert record['payload']==payload
            else:
                # Validate selection output against the actual saved response and bind exact originals.
                if selection.get('selection_protocol'):
                    retry=b.read(root/'selection_index_retry.json');attempt=next(t for t in reversed(retry['attempts']) if 'error' not in t);ss=bind(attempt['raw_response'],attempt['request'],payload)
                else:
                    attempt=next(t for t in reversed(selection['attempts']) if 'error' not in t);ss=ten.validate_selection(attempt['raw_response'],attempt['request'],payload)
                assert ss==selection['selections']
                kept=[e for e in payload['guideline_evidence'] if next(s for s in ss if s['source_slot']==e['source_slot'])['keep']]
                assert len(kept)==len(record['payload']['guideline_evidence'])
                for n,(before,after) in enumerate(zip(kept,record['payload']['guideline_evidence']),1):assert after=={**before,'source_slot':n}
                selected_counts.append({'case_id':job['case_id'],'module':job['module'],'retrieved':len(payload['guideline_evidence']),'kept':len(kept),'removed':len(payload['guideline_evidence'])-len(kept),'protocol':'sentence_indices_retry' if selection.get('selection_protocol') else 'verbatim_quote_selection'})
            fitness=a['fitness'] if a else 'failed';note=record['payload']['nurse_note'];row={'id':key+':'+job['query_id'],'case_id':job['case_id'],'module':job['module'],'fitness':fitness,'reference':ref,'status':record['status'],'explanation':a['explanation'] if a else '未接受有效输出。','checks':a['checks'] if a else [],'warnings':a['validation_warnings'] if a else [],'missing_information':a['missing_information'] if a else [],'nurse_note':note,'record_path':str((root/(arm+'.json')).relative_to(b.ROOT)),'record_sha256':sha256_bytes((root/(arm+'.json')).read_bytes()),'selection':selection['selections'] if key=='top10_screened' else None,'original_evidence':payload['guideline_evidence'],'input_evidence_count':len(record['payload']['guideline_evidence'])}
            rows.append(row);ten_pairs.setdefault(scope,{})[key]=fitness;source_files.append({'path':row['record_path'],'sha256':row['record_sha256']})
        rows_by[key]=rows
    order=list(c['order'])+['top10_full','top10_screened'];sixpairs=[]
    for scope,p in pairs.items():sixpairs.append({'case_id':scope[0],'module':scope[1],'reference':p['reference'],**{k:p[k] for k in c['order']},**ten_pairs[scope]})
    assert len(sixpairs)==280 and all(len(rs)==280 for rs in rows_by.values())
    common=[p for p in sixpairs if all(p[k] in ('yes','no','undetermined') for k in order)]
    tencommon=[p for p in sixpairs if all(p[k] in ('yes','no','undetermined') for k in ['top10_full','top10_screened'])]
    summaries={}
    for k,rs in rows_by.items():
        counts=Counter(r['fitness'] for r in rs);valid=sum(counts[f] for f in ('yes','no','undetermined'));correct=sum(p[k]==p['reference'] for p in sixpairs)
        summaries[k]={'total':280,'valid':valid,'failed':counts['failed'],'yes':counts['yes'],'no':counts['no'],'undetermined':counts['undetermined'],'correct':correct,'accuracy_valid':correct/valid,'accuracy_all':correct/280,'common_correct':sum(p[k]==p['reference'] for p in common)}
    counts={'cases':len(selected_counts),'retrieved':sum(r['retrieved'] for r in selected_counts),'kept':sum(r['kept'] for r in selected_counts),'removed':sum(r['removed'] for r in selected_counts),'histogram':dict(sorted(Counter(r['kept'] for r in selected_counts).items())),'retry_count':sum(r['protocol']=='sentence_indices_retry' for r in selected_counts)}
    merged={'generated_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'definitions':definitions,'order':order,'summaries':summaries,'common_n':len(common),'pairs':sixpairs,'top10_common':{'total':len(tencommon),**{k:sum(p[k]==p['reference'] for p in tencommon) for k in ['top10_full','top10_screened']}},'top10_rows':{k:rows_by[k] for k in ['top10_full','top10_screened']},'selection_counts':counts,'selection_cases':selected_counts,'sources':source_files,'gold_path':c['gold_path'],'gold_sha256':c['gold_sha256']}
    backup=b.ROOT/'.runtime'/('statistics-six-groups-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S'));backup.mkdir()
    for name in ['index.html','data.json']:shutil.copy2(b.OUTPUT/name,backup/name)
    d['six_comparison']=merged
    html=(b.OUTPUT/'index.html').read_text();html=re.sub(r'<!-- SIX START -->.*?<!-- SIX END -->','',html,flags=re.S)
    ext=(b.ROOT/'tools/templates/six_experiment_extension.html').read_text();pos=ext.index('<script id="six-code">');html=html.replace('<main class="wrap">','<main class="wrap"><!-- SIX START -->'+ext[:pos]+'<!-- SIX END -->',1)
    html=re.sub(r'<title>.*?</title>', '<title>六组本地RAG研判实验对比 · Occupational Fitness</title>',html)
    html=html.replace('四模型对比 · 本次运行已结束','六组对比 · Top5 / Top10 / Top10筛选')
    script=re.search(r'<script id="six-code">.*?</script>',html,re.S)
    if script:html=html[:script.start()]+html[script.end():]
    html=html.replace('</body>',ext[pos:]+'</body>').replace('四个本地模型：按硬盘占用从小到大对比','六组实验：模型大小、Top K 与条目筛选对比')
    html=re.sub(r'<script id="report-data" type="application/json">.*?</script>',lambda _: '<script id="report-data" type="application/json">'+json.dumps(d,ensure_ascii=False).replace('<','\\u003c')+'</script>',html,flags=re.S)
    (b.OUTPUT/'six_experiment_comparison.json').write_text(json.dumps(merged,ensure_ascii=False,indent=2));(b.OUTPUT/'data.json').write_text(json.dumps(d,ensure_ascii=False,indent=2));(b.OUTPUT/'index.html').write_text(html)
    print(json.dumps({'summary':summaries,'common_n':len(common),'selection_counts':counts},ensure_ascii=False))

if __name__=='__main__':build()
