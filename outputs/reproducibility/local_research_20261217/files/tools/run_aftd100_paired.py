"""New 100-case paired experiment; inference is forbidden to open reference files."""
import argparse
import fcntl
import json
import sys
from pathlib import Path
from collections import Counter
from html import escape
from datetime import datetime, timezone

from tools import run_qwen38_top10_screening as paired
from tools import run_top10_screening as core
from tools import pageindex_extension_worker as native
from tools.run_scope88_tree import call, ranking_body
from tools.run_complex_ten_methods import embed
from tools.run_shared_retrieval import rank_method
from occupational_fitness_rag.indexing.base import StoredDocument
from occupational_fitness_rag.evaluation.planned_hybrid import search_channels
from occupational_fitness_rag.evaluation.retrieval_refinement import literal_facets, original_footprints, literal_parent_closure, fuse_views, refine_ranking
from occupational_fitness_rag.provenance import digest

ROOT=core.base.ROOT
DATA=ROOT/'data/cases/aftd_guideline_100_20261202'
OUT=ROOT/'outputs/experiments/aftd100_qwen38_top10_paired_20261202'
PARENT=ROOT/'outputs/experiments/scope88_tree_coverage_v1'
CORPUS=ROOT/'outputs/experiments/scope88_shared_retrieval_v2/corpus.json'
VECTORS=CORPUS.with_name('corpus_vectors.json')
METHOD='pageindex_rrf_predicate_navigation__literal_facets'
read=core.read
save=core.save

def status(stage,**values):
    save(OUT/'progress.json',{'stage':stage,'updated_at':datetime.now(timezone.utc).isoformat(),**values})
    print(json.dumps({'stage':stage,**values}),flush=True)

def protect_references():
    def audit(event,args):
        if event=='open' and isinstance(args[0],(str,bytes,Path)):
            path=str(Path(args[0]).resolve())
            if '/data/cases/' in path and ('/reference/' in path or '/gold/' in path):
                raise PermissionError('Reference/gold access forbidden in inference process')
    sys.addaudithook(audit)

def prepare():
    inventory=read(DATA/'input_inventory.json')
    assert len(inventory)==100 and len({i['case_id'] for i in inventory})==100
    queries=[]
    for item in inventory:
        path=ROOT/item['input'];assert paired.pin(path)==item['sha256']
        note=path.read_text(encoding='utf-8')
        for module in item['modules']:
            q={'case_id':item['case_id'],'module':module,'query':note,'licence_context':'commercial','cohort':'aftd100'}
            q['query_id']=digest(q);queries.append(q)
    assert len(queries)==150
    tags={m['name']:m for m in core.local_get(paired.ENDPOINT,'/api/tags')['models']}
    old=read(PARENT/'manifest.json')['config']
    cfg={**old,'expected_model_digest':tags[old['model']]['digest'],'expected_runtime_version':core.local_get(paired.ENDPOINT,'/api/version')['version']}
    jobs=[{'query_id':'CASE:'+i['case_id'],'case_id':i['case_id'],'module':'all_requested'} for i in inventory]
    manifest={'protocol':'aftd100_paired_legacy_v1','method':METHOD,'model':paired.MODEL,'model_digest':tags[paired.MODEL]['digest'],
      'context':36864,'top_k':10,'evidence_mode':'strict_topk','temperature':0,'seed':0,'think':False,
      'navigation_config':cfg,'historical_navigation_config':old,'navigation_digest_changed':cfg['expected_model_digest']!=old['expected_model_digest'],
      'cases':100,'module_queries':150,'final_judgments':200,'case_allocation':'existing case_observation round-robin',
      'inputs_sha256':paired.pin(DATA/'input_inventory.json'),'corpus_sha256':paired.pin(CORPUS),'vectors_sha256':paired.pin(VECTORS),
      'native_mapping_sha256':paired.pin(PARENT/'native_index/source_mapping.json'),
      'source_hashes':{str(Path(p).relative_to(ROOT)):paired.pin(p) for p in [__file__,core.__file__,paired.__file__,native.__file__]},
      'reference_policy':'Inference process cannot open reference/gold files. Separate offline score command only after all cases attempted.',
      'jobs':jobs}
    if (OUT/'manifest.json').exists():assert read(OUT/'manifest.json')==manifest,'Frozen configuration changed'
    else:save(OUT/'manifest.json',manifest)
    save(OUT/'queries.json',queries)
    return manifest,queries

def retrieval(manifest,queries):
    corpus=read(CORPUS);units={u['source_id']:u for u in corpus['units']};vectors=read(VECTORS)
    mapping=read(PARENT/'native_index/source_mapping.json');cfg=manifest['navigation_config']
    native.runtime(cfg)
    for module in mapping:
        assert native.map_native_tree(module,read(PARENT/'native_index'/f'{module}.json'),units)==mapping[module]
    docs=[StoredDocument(u['source_id'],u['evidence_text'],{'module':u['module']}) for u in corpus['units']]
    texts=list(dict.fromkeys([q['query'] for q in queries]+[s for q in queries for s in literal_facets(q['query'],q['module'],6)]))
    embeddings={}
    for i in range(0,len(texts),8):
        for text,vector in zip(texts[i:i+8],embed(OUT,texts[i:i+8],'nomic-embed-text:latest'),strict=True):embeddings[text]=vector
        status('embeddings',completed=min(i+8,len(texts)),total=len(texts))
    navdir=OUT/'navigation';navdir.mkdir(exist_ok=True)
    for i,q in enumerate(queries,1):
        path=OUT/'rankings'/f"{q['query_id']}.json"
        if path.exists():continue
        m=mapping[q['module']];status('retrieval',completed=i-1,total=150,case=q['case_id'],module=q['module'])
        seeds=[x['source_id'] for x in rank_method(q['query'],q['module'],'hybrid',docs,vectors,embeddings[q['query']],units,None,20)]
        body,field,allowed,_=native.request_body(q,m,units,cfg,'branches')
        branches,_=call(navdir,q,body,field,allowed,cfg,'branches')
        body,field,allowed,excluded,candidates,expanded=ranking_body(q,m,units,cfg,branches,seeds,predicate=True)
        selected,_=call(navdir,q,body,field,allowed,cfg,'pageindex_rrf_predicate_navigation')
        base={**{k:q[k] for k in ['query_id','case_id','module','cohort']},'status':'completed','source_ids':[m['leaves'][nid]['source_id'] for nid in selected]}
        wide=list(dict.fromkeys(base['source_ids']+candidates));channels=[{'view':'anchor','engine':'pageindex_rrf_predicate_navigation','source_ids':wide}]
        available=set(wide)
        for j,quote in enumerate(literal_facets(q['query'],q['module'],6)):
            for channel in search_channels(quote,q['module'],corpus['units'],vectors,embeddings[quote],'sentence:'+str(j)):
                channels.append({'view':quote,'engine':channel['kind'],'source_ids':[h['source_id'] for h in channel['hits'] if h['source_id'] in available]})
        footprints=original_footprints(units,q['module']);candidates=literal_parent_closure(wide,footprints)
        scores,proof=fuse_views(channels,0.65,60)
        for sid in candidates:
            if sid not in scores:scores[sid]=0.95*max((scores.get(c,0) for c in footprints[sid]-{sid}),default=0)
        ranked=refine_ranking(base,candidates,units,scores,max_steps=32)
        save(path,{**base,**ranked,'method':METHOD,'native_baseline':base,'literal_fusion':proof,'native_candidate_ids':wide})
    qmap={q['query_id']:q for q in queries};rankings={(q['query_id'],METHOD):read(OUT/'rankings'/f"{q['query_id']}.json") for q in queries}
    for job in manifest['jobs']:
        q,r=core.judge.case_observation(job['case_id'],qmap,rankings,METHOD)
        payload=core.judge.build_payload(q,r,units,10,'strict_topk')
        save(OUT/'records'/job['query_id']/'input.json',payload)
    return units

def infer():
    protect_references()
    manifest,queries=prepare()
    units=retrieval(manifest,queries)
    core.MODEL=paired.MODEL;core.OUT=OUT;paired.OUT=OUT
    for i,job in enumerate(manifest['jobs'],1):
        path=OUT/'records'/job['query_id']/'input.json';job={**job,'input_sha256':paired.pin(path),'payload_sha256':digest(read(path))}
        status('judgments',completed_cases=i-1,total_cases=100,case=job['case_id'])
        paired.run_job(job,manifest,units)
    save(OUT/'inference_complete.json',{'cases_attempted':100,'labels_opened':False})
    status('inference_complete',cases_attempted=100)

def score():
    assert (OUT/'inference_complete.json').exists(),'Do not open labels before inference completes'
    manifest=read(OUT/'manifest.json');gold={r['case_id']:r for r in read(DATA/'reference/answer_key.json')['cases']}
    mapping={'fit':'yes','unfit':'no','insufficient_information':'undetermined'};rows=[]
    for job in manifest['jobs']:
        folder=OUT/'records'/job['query_id'];p=read(folder/'input.json');assert paired.pin(ROOT/next(x['input'] for x in read(DATA/'input_inventory.json') if x['case_id']==job['case_id']))==gold[job['case_id']]['input_sha256']
        row={'case_id':job['case_id'],'reference':mapping[gold[job['case_id']]['reference_label']],'modules':p['assessment_scope'],'arms':{},'evidence':p['guideline_evidence'],'note':p['nurse_note']}
        row['selection']=read(folder/'selection.json') if (folder/'selection.json').exists() else {}
        for arm in ('screened','full_top10'):
            record=read(folder/(arm+'.json')) if (folder/(arm+'.json')).exists() else {}
            row['arms'][arm]={'status':record.get('status','pending'),'result':record.get('result'),'fitness':record.get('result',{}).get('fitness')}
        rows.append(row)
    common=[r for r in rows if all(r['arms'][a]['fitness'] for a in ('screened','full_top10'))];summary={}
    for arm in ('screened','full_top10'):
        valid=[r for r in rows if r['arms'][arm]['fitness']];correct=sum(r['reference']==r['arms'][arm]['fitness'] for r in valid)
        summary[arm]={'valid':len(valid),'failed':100-len(valid),'correct':correct,'accuracy_valid':correct/len(valid) if valid else None,'accuracy_all':correct/100,'common_correct':sum(r['reference']==r['arms'][arm]['fitness'] for r in common),'common_n':len(common)}
    changes={'screened_only_correct':sum(r['arms']['screened']['fitness']==r['reference'] and r['arms']['full_top10']['fitness']!=r['reference'] for r in common),'direct_only_correct':sum(r['arms']['full_top10']['fitness']==r['reference'] and r['arms']['screened']['fitness']!=r['reference'] for r in common)}
    save(OUT/'results.json',{'summary':summary,'paired_changes':changes,'rows':rows})
    body='<h1>新100例：Qwen3.8 27B Q4 · Top10筛选对照</h1><p>PageIndex + RRF predicate navigation / Literal facets · Exact Top K only（legacy）。参考答案仅在推理全部结束后单独评分。</p><pre>'+escape(json.dumps({'summary':summary,'paired_changes':changes},ensure_ascii=False,indent=2))+'</pre>'
    for r in rows:
        choices={s['source_slot']:s for s in r['selection'].get('selections',[])};kept=sum(s['keep'] for s in choices.values())
        body+=f"<details><summary>{r['case_id']} · 检索{len(r['evidence'])} · 保留{kept} / 剔除{len(choices)-kept}</summary><pre>{escape(r['note'])}</pre>"
        for e in r['evidence']:
            s=choices.get(e['source_slot']);body+=f"<details><summary>#{e['source_slot']} · {('保留' if s['keep'] else '剔除') if s else '筛选失败'} · PDF{e['pdf_page']}</summary><p>{escape(s['reason'] if s else '')}</p><pre>{escape(e['source_text'])}</pre></details>"
        body+='<pre>'+escape(json.dumps({'reference':r['reference'],'arms':r['arms']},ensure_ascii=False,indent=2))+'</pre></details>'
    (OUT/'index.html').write_text('<!doctype html><meta charset="utf-8"><style>body{max-width:1200px;margin:30px auto;font:15px/1.7 system-ui}details{padding:12px;margin:10px;border:1px solid #ddd}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>'+body,encoding='utf-8')
    status('finished',summary=summary,paired_changes=changes)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--score-only',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    score() if args.score_only else infer()
