"""Sequential Qwen 9B Q4 then Q8: Top10 -> per-model screening -> legacy assessment."""
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter
from copy import deepcopy
from html import escape
from collections import Counter
import fcntl,json
from tools import run_top10_screening as core
from tools import retry_top10_selection_indices as indices
from occupational_fitness_rag.provenance import digest

MODELS=('qwen3.5:9b-q4_K_M','qwen3.5:9b-q8_0')
OUT=core.REPORTS['refinement']/'top10_small_models'
PROTOCOL='sequential_9b_top10_sentence_index_screen_legacy_v1'


def folder_for(model):return OUT/('q4' if model==MODELS[0] else 'q8')


def selector_request(payload,model):
    request=indices.request_for(payload)
    request['model']=model
    return request


def select(payload,model,path,manifest):
    request=selector_request(payload,model)
    record=core.read(path) if path.exists() else {'protocol':PROTOCOL,'request':request,'model_digest':manifest['models'][model]['digest'],'input_sha256':digest(payload),'attempts':[],'status':'running'}
    assert record['request']==request and record['input_sha256']==digest(payload)
    assert record['model_digest']==manifest['models'][model]['digest']
    if record.get('selections') is not None:return record
    for number in range(len(record['attempts']),3):
        actual=deepcopy(request)
        if record['attempts']:
            actual['messages'][0]['content']+='\nValidation repair for the same originals: '+record['attempts'][-1].get('error','Interrupted call')+'. Use each required source key, choose valid patient sentence IDs without duplicates, and return a complete concise JSON object. Do not change the screening criteria.'
        t=perf_counter();attempt={'request':actual};record['status']='running';core.save(path,record)
        try:
            raw=core.judge.call_review('http://127.0.0.1:11434',actual);attempt['raw_response']=raw
            record['selections']=indices.bind(raw,actual,payload);record['status']='completed'
        except Exception as e:attempt['error']=f'{type(e).__name__}: {e}';record['status']='failed'
        attempt['seconds']=perf_counter()-t;record['attempts'].append(attempt);core.save(path,record)
        if record.get('selections') is not None:break
    return record


def refresh(manifest,active=None):
    # References are read only here for offline scoring, never in selection/assessment requests.
    gold={r['case_id']:r for r in core.read(core.base.ROOT/'data/cases/gold/complex_long_200.json')['cases']}
    data={'protocol':PROTOCOL,'updated_at':datetime.now(timezone.utc).isoformat(),'active':active,'models':{}}
    for model in MODELS:
        rows=[]
        for j in manifest['jobs']:
            root=folder_for(model)/'records'/j['query_id'];s=core.read(root/'selection.json') if (root/'selection.json').exists() else {};a=core.read(root/'assessment.json') if (root/'assessment.json').exists() else {};result=a.get('result');label=gold[j['case_id']];ref=core.base.EXPECTED[label['expected_outcome'] if j['module']=='all_requested' else label['module_outcomes'][j['module']]]
            row={**j,'selection_status':s.get('status','pending'),'assessment_status':a.get('status','not_started'),'result':result,'reference':ref,'selections':s.get('selections')}
            if s.get('selections') is not None:row.update(kept=sum(x['keep'] for x in s['selections']),removed=sum(not x['keep'] for x in s['selections']),retrieved=len(s['selections']))
            rows.append(row)
        valid=[r for r in rows if r['result']];correct=sum(r['result']['fitness']==r['reference'] for r in valid);counts=Counter(r['result']['fitness'] for r in valid);selected=[r for r in rows if r['selections'] is not None]
        summary={'planned':280,'valid':len(valid),'correct':correct,'accuracy_valid':correct/len(valid) if valid else None,'fitness':dict(counts),'selection_completed':len(selected),'selection_failed':sum(r['selection_status']=='failed' for r in rows),'assessment_failed':sum(r['assessment_status']=='failed' for r in rows),'kept':sum(r['kept'] for r in selected),'removed':sum(r['removed'] for r in selected)}
        data['models'][model]={'summary':summary,'rows':rows}
    core.save(OUT/'progress.json',data)
    text='<h1>9B Q4 → 9B Q8：Top10模型筛选后研判</h1><p>PageIndex + RRF predicate navigation / Literal facets · Exact Top K only（legacy）· 同一批280个评估选项</p><p>严格顺序执行：Q4全部选项处理结束后才运行Q8。每个模型独立筛选并用自己的保留证据研判，不运行额外的Top10不筛选对照。句子编号由程序绑定病例原文，筛选理由不进入最终研判。</p><p>当前阶段：'+escape(str(active or '尚未开始 / 本次运行已结束'))+'</p><p>参考一致率来自冻结工程参考标签，尚待临床复核。失败和未处理不是No或信息不足。280项来自200个合成病例，包含单模块及整案。</p><p><a href="../judgment_statistics_280/index.html">原六组对比网页</a> · <a href="progress.json">完整统计与进度JSON</a> · <a href="manifest.json">冻结运行配置</a></p><table><tr><th>模型</th><th>筛选通过</th><th>研判有效</th><th>筛选失败</th><th>研判失败</th><th>Yes / No / 信息不足</th><th>参考一致率（有效结果）</th><th>累计保留 / 剔除</th></tr>'
    for model in MODELS:
        s=data['models'][model]['summary'];counts=s['fitness'];rate=f'{s["correct"]}/{s["valid"]} · {s["accuracy_valid"]:.2%}' if s['accuracy_valid'] is not None else '尚无有效结果'
        text+=f'<tr><td>{model}</td><td>{s["selection_completed"]}/280</td><td>{s["valid"]}/280</td><td>{s["selection_failed"]}</td><td>{s["assessment_failed"]}</td><td>{counts.get("yes",0)} / {counts.get("no",0)} / {counts.get("undetermined",0)}</td><td>{rate}</td><td>{s["kept"]} / {s["removed"]}</td></tr>'
    text+='</table>'
    for model in MODELS:
        text+='<h2>'+model+'</h2>'
        for r in data['models'][model]['rows']:
            text+=f'<details><summary>{r["case_id"]} / {r["module"]} · 筛选 {r["selection_status"]} · 研判 {r["assessment_status"]} · 保留{r.get("kept","—")} / 剔除{r.get("removed","—")}</summary>'
            if r['selections'] is not None:
                payload=core.read(folder_for(model)/'records'/r['query_id']/'input.json');choices={x['source_slot']:x for x in r['selections']};text+='<h3>完整病例</h3><pre>'+escape(payload['nurse_note'])+'</pre>'
                for source in payload['guideline_evidence']:
                    choice=choices[source['source_slot']];text+=f'<details><summary>#{source["source_slot"]} · {"保留" if choice["keep"] else "剔除"} · 第{escape(str(source["section"]))}节 · PDF {source["pdf_page"]}</summary><p>{escape(choice["reason"])}</p><blockquote>{escape(chr(10).join(choice["patient_quotes"]))}</blockquote><pre>{escape(source["source_text"])}</pre></details>'
            text+='<h3>模型研判与检查条文</h3><pre>'+escape(json.dumps(r['result'],ensure_ascii=False,indent=2) if r['result'] else '尚无有效模型结论')+'</pre><p>参考标签：'+r['reference']+'</p></details>'
    (OUT/'index.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>9B双模型Top10筛选实验</title><style>body{max-width:1300px;margin:30px auto;padding:20px;font:15px/1.7 system-ui;background:#f4f8fa;color:#243f4c}table{width:100%;border-collapse:collapse;background:white}td,th{padding:12px;border-bottom:1px solid #d9e3e9;text-align:left}details{margin:12px 0;padding:12px;background:white;border:1px solid #d9e3e9;border-radius:8px}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 system-ui}table{display:block;overflow:auto}</style>'+text+'</html>')
    return data


def main():
    OUT.mkdir(exist_ok=True);lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    old=core.read(core.OUT/'manifest.json');tags=core.local_get('http://127.0.0.1:11434','/api/tags');installed={m['name']:m for m in tags['models']}
    manifest={'protocol':PROTOCOL,'model_order':list(MODELS),'models':{m:{'digest':installed[m]['digest'],'size':installed[m]['size']} for m in MODELS},'method':old['method'],'evidence_mode':'strict_topk','top_k':10,'context':36864,'temperature':0,'seed':0,'selection_system':indices.SYSTEM,'source_sha256':digest(Path(__file__).read_text()),'selection_source_sha256':digest(Path(indices.__file__).read_text()),'judge_source_sha256':digest(Path(core.judge.__file__).read_text()),'jobs':old['jobs'],'original_top10_manifest_sha256':digest(old)}
    if (OUT/'manifest.json').exists():assert core.read(OUT/'manifest.json')==manifest,'Experiment configuration changed'
    else:core.save(OUT/'manifest.json',manifest)
    ds=core.dataset(core.REPORTS['refinement']);refresh(manifest,{'model':MODELS[0],'stage':'starting'})
    for model in MODELS:
        core.MODEL=model  # Existing legacy assessment builder uses this module-local model.
        for j in manifest['jobs']:
            root=folder_for(model)/'records'/j['query_id'];payload=core.read(core.OUT/'records'/j['query_id']/'input.json');assert payload['evidence_mode']=='strict_topk' and payload['requested_top_k']==10
            core.save(root/'input.json',payload);active={'model':model,'case_id':j['case_id'],'module':j['module'],'stage':'selection'};core.save(OUT/'active.json',active)
            try:
                record=select(payload,model,root/'selection.json',manifest)
                if record.get('selections') is not None:
                    active['stage']='assessment';core.save(OUT/'active.json',active);filtered=core.filtered_payload(payload,record['selections'],ds['units']);core.assess(filtered,36864,root/'assessment.json','http://127.0.0.1:11434',manifest['models'][model] | {'model_digest':manifest['models'][model]['digest']})
            except Exception as e:core.save(root/'error.json',{'error':f'{type(e).__name__}: {e}'} )
            refresh(manifest,active)
        core.save(folder_for(model)/'finished.json',{'at':datetime.now(timezone.utc).isoformat(),'all_280_attempted':True})
    refresh(manifest,{'stage':'finished','all_models_attempted':True});core.save(OUT/'active.json',{'stage':'finished'})

if __name__=='__main__':main()
