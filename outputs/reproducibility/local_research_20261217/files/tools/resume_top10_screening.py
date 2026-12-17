"""Resume the frozen experiment, repairing rejected selector quotations once."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter
from tools import run_top10_screening as experiment
from occupational_fitness_rag.provenance import digest

original_select=experiment.select
original_report=experiment.report


def select(payload,context,path,endpoint,manifest):
    record=original_select(payload,context,path,endpoint,manifest)
    if record.get('selections') is not None or len(record['attempts'])>=3:return record
    if not any('patient quote not verbatim' in a.get('error','') for a in record['attempts']):return record
    request=deepcopy(record['request'])
    request['messages'][0]['content']+='\nValidation repair: previous patient_quotes were not exact substrings of the original nurse_note. Return [] for patient_quotes whenever exact copying is uncertain. Do not paraphrase inside patient_quotes. Return all source_slot decisions with reasons as before; do not change selection criteria.'
    record['status']='running';experiment.save(path,record)
    start=perf_counter();attempt={'request':request,'repair':'exact_quote_validation_feedback'}
    try:
        raw=experiment.judge.call_review(endpoint,request);attempt['raw_response']=raw
        record['selections']=experiment.validate_selection(raw,request,payload);record['status']='completed'
    except Exception as e:attempt['error']=f'{type(e).__name__}: {e}';record['status']='failed'
    attempt['seconds']=perf_counter()-start;record['attempts'].append(attempt);experiment.save(path,record)
    return record


def report():
    data=original_report()
    selections=[experiment.read(p) for p in (experiment.OUT/'records').glob('*/selection.json')]
    counts={s:sum(r.get('status')==s for r in selections) for s in ('completed','running','failed')}
    banner=f'<p><strong>筛选阶段：</strong>成功{counts["completed"]}项，处理中{counts["running"]}项，校验失败{counts["failed"]}项。筛选失败不会作为筛选后研判的有效结果。引用校验失败项最多额外修复一次，完整请求及原始输出均保留。</p>'
    page=experiment.OUT/'index.html';text=page.read_text();page.write_text(text.replace('<h2>逐项筛选与研判</h2>',banner+'<h2>逐项筛选与研判</h2>'))
    return data


if __name__=='__main__':
    experiment.save(experiment.OUT/'recovery_protocol.json',{'at':datetime.now(timezone.utc).isoformat(),'wrapper_sha256':digest(Path(__file__).read_text()),'original_protocol':experiment.PROTOCOL,'change':'One extra exact-quote feedback repair after selection validation rejection; original prompts, source texts, decisions and prior attempts preserved.'})
    experiment.select=select
    experiment.report=report
    experiment.main()
