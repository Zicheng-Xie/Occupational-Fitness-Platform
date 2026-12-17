"""Retry only the frozen 25 quotation failures with sentence-index selections."""
from copy import deepcopy
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
from time import perf_counter
from tools import run_top10_screening as exp
from occupational_fitness_rag.provenance import digest
from occupational_fitness_rag.evaluation.passage_comparison import local_get

PROTOCOL='top10_selection_sentence_indices_retry_v2'
SYSTEM=exp.SELECTOR.replace('Mark patient_quotes with exact short verbatim substrings when an explicit patient fact supports relevance; an empty list is allowed for a decisive missing fact.', 'For patient_sentence_ids select the numbered original patient sentences that support relevance; an empty list is allowed for decisive missing facts. Never transcribe or paraphrase patient quotations.').replace('Do not paraphrase inside patient_quotes.','')


def sentences(payload):
    return [{k:s[k] for k in ('sentence','start','end','text')} for s in exp.judge.patient_sentences(payload['nurse_note'])]


def request_for(payload):
    ss=sentences(payload);properties={}
    for e in payload['guideline_evidence']:
        properties[str(e['source_slot'])]={'type':'object','additionalProperties':False,'required':['keep','reason','patient_sentence_ids'],'properties':{'keep':{'type':'boolean'},'reason':{'type':'string','minLength':1},'patient_sentence_ids':{'type':'array','maxItems':3,'items':{'type':'integer','enum':list(range(1,len(ss)+1))}}}}
    schema={'type':'object','additionalProperties':False,'required':list(properties),'properties':properties}
    data={k:payload[k] for k in ('case_id','assessment_scope','licence_context','guideline_evidence')};data['patient_sentences']=ss
    request={'model':exp.MODEL,'stream':False,'think':False,'keep_alive':'5m','format':schema,'options':{'temperature':0,'seed':0,'num_ctx':36864,'num_predict':3072},'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(data,ensure_ascii=False)}]}
    if len((SYSTEM+request['messages'][1]['content']+json.dumps(schema)).encode())+256+3072>36864:raise ValueError('Context bound exceeded; no original truncated')
    return request


def bind(raw,request,payload):
    exp.judge.validate_completion(raw,request);obj=json.loads(raw['message']['content']);ss=sentences(payload);indexed={s['sentence']:s for s in ss}
    assert set(obj)=={str(e['source_slot']) for e in payload['guideline_evidence']},'missing or unexpected source slots'
    result=[]
    for e in payload['guideline_evidence']:
        d=obj[str(e['source_slot'])];assert set(d)=={'keep','reason','patient_sentence_ids'}
        assert type(d['keep']) is bool and isinstance(d['reason'],str) and d['reason'].strip()
        ids=d['patient_sentence_ids'];assert isinstance(ids,list) and len(ids)<=3 and len(set(ids))==len(ids)
        assert all(type(i) is int and i in indexed for i in ids),'unknown patient sentence'
        result.append({'source_slot':e['source_slot'],'keep':d['keep'],'reason':d['reason'],'patient_sentence_ids':ids,'patient_quotes':[indexed[i]['text'] for i in ids],'patient_spans':[{'start':indexed[i]['start'],'end':indexed[i]['end']} for i in ids]})
    return result


def report():
    data=exp.report();p=exp.OUT/'index.html';s=p.read_text();banner='<p><strong>补跑说明：</strong>仅对原25项病例引用校验失败项目使用句子编号版筛选输出；程序绑定原文，不要求模型抄写引用。原始失败尝试保留，未改参考标签或筛选标准。其余255项的筛选流程不变，当前汇总含两种输出格式；不能视为同一格式的全量新实验。</p>'
    p.write_text(s.replace('<h2>逐项筛选与研判</h2>',banner+'<h2>逐项筛选与研判</h2>'));return data


def main():
    lock=(exp.OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    folder=exp.OUT/'index_retry';folder.mkdir(exist_ok=True)
    if (folder/'manifest.json').exists():manifest=exp.read(folder/'manifest.json')
    else:
        old=exp.read(exp.OUT/'manifest.json');targets=[]
        for job in old['jobs']:
            path=exp.OUT/'records'/job['query_id']/'selection.json';r=exp.read(path)
            if r['status']=='failed' and r['attempts'][-1].get('error')=='AssertionError: patient quote not verbatim':targets.append(job)
        assert len(targets)==25
        manifest={'protocol':PROTOCOL,'model':exp.MODEL,'model_digest':old['model_digest'],'targets':targets,'system':SYSTEM,'context':36864,'temperature':0,'seed':0,'source_sha256':digest(Path(__file__).read_text()),'original_manifest_sha256':digest(old),'started_at':datetime.now(timezone.utc).isoformat()};exp.save(folder/'manifest.json',manifest)
    assert manifest['source_sha256']==digest(Path(__file__).read_text())
    tags=local_get('http://127.0.0.1:11434','/api/tags');model=next(m for m in tags['models'] if m['name']==exp.MODEL);assert model['digest']==manifest['model_digest']
    ds=exp.dataset(exp.REPORTS['refinement']);successful=0;failed=0
    for job in manifest['targets']:
        root=exp.OUT/'records'/job['query_id'];payload=exp.read(root/'input.json');old=exp.read(root/'selection.json');path=root/'selection_index_retry.json';request=request_for(payload)
        record=exp.read(path) if path.exists() else {'protocol':PROTOCOL,'input_sha256':digest(payload),'model_digest':manifest['model_digest'],'request':request,'attempts':[],'status':'running'}
        assert record['input_sha256']==digest(payload) and record['request']==request
        for _ in range(max(0,2-len(record['attempts']))):
            if record.get('selections') is not None:break
            record['status']='running';exp.save(path,record);t=perf_counter();attempt={'request':request}
            try:
                raw=exp.judge.call_review('http://127.0.0.1:11434',request);attempt['raw_response']=raw;record['selections']=bind(raw,request,payload);record['status']='completed'
            except Exception as e:attempt['error']=f'{type(e).__name__}: {e}';record['status']='failed'
            attempt['seconds']=perf_counter()-t;record['attempts'].append(attempt);exp.save(path,record)
        if record.get('selections') is not None:
            if not (root/'selection_before_index_retry.json').exists():exp.save(root/'selection_before_index_retry.json',old)
            current=deepcopy(old);current.update(status='completed',selections=record['selections'],selection_protocol=PROTOCOL,index_retry_record='selection_index_retry.json')
            current['original_attempts_preserved']=True;exp.save(root/'selection.json',current)
            screened=exp.filtered_payload(payload,record['selections'],ds['units'])
            decision=exp.assess(screened,36864,root/'screened.json','http://127.0.0.1:11434',manifest)
            successful+=bool(decision.get('result'))
        else:failed+=1
        report();exp.save(folder/'progress.json',{'updated_at':datetime.now(timezone.utc).isoformat(),'screened_valid_after_retry':successful,'selection_retry_failed':failed,'last_case':job['case_id'],'last_module':job['module'],'processed':successful+failed})
        print(job['case_id'],job['module'],record['status'],flush=True)
    report()

if __name__=='__main__':main()
