"""Add completed 9B Q4 screening and explicit binary metrics to the preserved report."""
from copy import deepcopy
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape
import json,re,shutil
from tools import report_local_judgment_statistics as b
from tools import run_small_models_top10 as small
from tools.retry_top10_selection_indices import bind
from occupational_fitness_rag.provenance import digest,sha256_bytes


def ratio(a,n):return a/n if n else None


def binary_metrics(pairs,key):
    eligible=[p for p in pairs if p['reference'] in ('yes','no')]
    decided=[p for p in eligible if p[key] in ('yes','no')]
    tp=sum(p['reference']=='no' and p[key]=='no' for p in decided)
    tn=sum(p['reference']=='yes' and p[key]=='yes' for p in decided)
    fp=sum(p['reference']=='yes' and p[key]=='no' for p in decided)
    fn=sum(p['reference']=='no' and p[key]=='yes' for p in decided)
    return {'eligible':len(eligible),'decided':len(decided),'coverage':ratio(len(decided),len(eligible)),
        'undetermined':sum(p[key]=='undetermined' for p in eligible),'failed':sum(p[key]=='failed' for p in eligible),
        'tp':tp,'tn':tn,'fp':fp,'fn':fn,'accuracy':ratio(tp+tn,len(decided)),
        'precision':ratio(tp,tp+fp),'recall':ratio(tp,tp+fn),'f1':ratio(2*tp,2*tp+fp+fn),
        'fpr':ratio(fp,fp+tn),'fnr':ratio(fn,fn+tp)}


def percent(n):return '—（分母为0）' if n is None else f'{100*n:.2f}%'


def metric_tables(data,labels):
    def table(metrics):
        s='<div class="overflow"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in ['实验组','纳入数','TP','TN','FP','FN','Accuracy','Precision','Recall','F1','FPR','FNR'])+'</tr></thead><tbody>'
        for k in data['order']:
            m=metrics[k];s+='<tr><td>'+labels[k]+'</td><td>'+str(m['decided'])+'</td>'+''.join('<td class="num">'+str(m[x])+'</td>' for x in ['tp','tn','fp','fn'])+''.join('<td class="num">'+percent(m[x])+'</td>' for x in ['accuracy','precision','recall','f1','fpr','fnr'])+'</tr>'
        return s+'</tbody></table></div>'
    html='<section id="seven-binary"><h2>TP / TN / FP / FN 与常见二分类指标</h2><p class="six-note">阳性=参考“不适任 No”，阴性=参考“适任 Yes”。TP是参考No、模型No；TN是参考Yes、模型Yes；FP是参考Yes、模型No；FN是参考No、模型Yes。图中TF按TN（真阴性）理解。</p><p>参考标签中的信息不足不属于明确适任或不适任，不纳入此二分类统计；模型的信息不足和失败也不强行归为Yes或No。它们不计入这张表的FN，因此这里的Recall/FNR只针对明确作答的项目，必须同时看下面的作答覆盖率及上方三分类一致率。不能用排除信息不足后的Accuracy代替整批280项准确率。</p><h3>各组明确作答范围（分母可能不同）</h3>'
    html+=table(data['binary_metrics'])
    html+='<h3>每组纳入与排除情况</h3><div class="overflow"><table><thead><tr><th>实验组</th><th>参考Yes/No</th><th>明确作答数</th><th>覆盖率</th><th>模型信息不足</th><th>模型失败</th><th>参考信息不足（排除）</th></tr></thead><tbody>'
    for k in data['order']:
        m=data['binary_metrics'][k];html+='<tr><td>'+labels[k]+'</td>'+''.join('<td class="num">'+str(x)+'</td>' for x in [m['eligible'],m['decided'],percent(m['coverage']),m['undetermined'],m['failed'],280-m['eligible']])+'</tr>'
    html+='</tbody></table></div><h3>七组共同明确作答的同一批 '+str(data['binary_common_n'])+' 项（相同分母）</h3><p class="hint">仅保留参考为Yes/No且七组均输出Yes/No的相同选项。这个范围受各模型是否明确作答影响，不代表全量表现；上表与本表不可混用分母。</p>'+table(data['binary_common_metrics'])
    html+='<details><summary>公式及含义</summary><table><tr><th>指标</th><th>公式</th><th>本项目含义</th></tr>'
    for name,formula,meaning in [('Accuracy','(TP+TN)/(TP+TN+FP+FN)','纳入的二分类项目中判断正确比例'),('Precision','TP/(TP+FP)','判为不适任的项目中，参考确为不适任的比例'),('Recall','TP/(TP+FN)','纳入范围内参考不适任项目中，正确识别比例'),('F1','2TP/(2TP+FP+FN)','不适任Precision与Recall的调和平均'),('FPR','FP/(FP+TN)','参考适任却被误判不适任的比例'),('FNR','FN/(FN+TP)','参考不适任却被误判适任的比例')]:html+=f'<tr><td>{name}</td><td>{formula}</td><td>{meaning}</td></tr>'
    return html+'</table><p>分母为0时显示“—”，不补作0或100%。所有指标均对照工程参考标签，尚待临床复核。</p></details></section>'


def build():
    d=b.read(b.OUTPUT/'data.json');s=deepcopy(d['six_comparison']);key='q9_top10_screened';model=small.MODELS[0];manifest=b.read(small.OUT/'manifest.json');rows=[];by_scope={(p['case_id'],p['module']):p for p in s['pairs']};sc=[]
    for j in manifest['jobs']:
        root=small.folder_for(model)/'records'/j['query_id'];payload=b.read(root/'input.json');selection=b.read(root/'selection.json');record=b.read(root/'assessment.json');a=record['result']
        assert record['request']['model']==selection['request']['model']==model
        assert record['model_digest']==selection['model_digest']==manifest['models'][model]['digest']
        assert record['payload_sha256']==digest(record['payload'])
        attempt=next(t for t in reversed(selection['attempts']) if 'error' not in t);assert bind(attempt['raw_response'],attempt['request'],payload)==selection['selections']
        kept=[e for e in payload['guideline_evidence'] if next(x for x in selection['selections'] if x['source_slot']==e['source_slot'])['keep']]
        assert record['payload']['nurse_note']==payload['nurse_note']
        assert record['payload']['guideline_evidence']==[{**e,'source_slot':i} for i,e in enumerate(kept,1)]
        attempt=next(t for t in reversed(record['attempts']) if 'error' not in t)
        if kept:assert b.judge.parse_review(attempt['raw_response'],record['payload'],attempt['request'])==a
        else:b.judge.validate_completion(attempt['raw_response'],attempt['request']);assert a['fitness']=='undetermined' and not a['checks']
        pair=by_scope[(j['case_id'],j['module'])];pair[key]=a['fitness'];sc.append({'case_id':j['case_id'],'module':j['module'],'retrieved':len(payload['guideline_evidence']),'kept':len(kept),'removed':len(payload['guideline_evidence'])-len(kept)})
        rows.append({'id':key+':'+j['query_id'],**j,'fitness':a['fitness'],'reference':pair['reference'],'status':record['status'],'explanation':a['explanation'],'checks':a['checks'],'warnings':a['validation_warnings'],'missing_information':a['missing_information'],'nurse_note':payload['nurse_note'],'selection':selection['selections'],'original_evidence':payload['guideline_evidence'],'record_path':str((root/'assessment.json').relative_to(b.ROOT)),'record_sha256':sha256_bytes((root/'assessment.json').read_bytes())})
    assert len(rows)==280
    s['order'].insert(1,key);s['definitions'][key]={'model':model,'top_k':10,'screening':True,'disk_bytes':s['definitions']['q9']['disk_bytes']};s['top10_rows'][key]=rows;s['q4_selection_cases']=sc
    s['q4_selection_counts']={'cases':280,'kept':sum(x['kept'] for x in sc),'removed':sum(x['removed'] for x in sc),'retrieved':sum(x['retrieved'] for x in sc)}
    common=[p for p in s['pairs'] if all(p[k] in ('yes','no','undetermined') for k in s['order'])];s['common_n']=len(common)
    for k in s['order']:
        counts=Counter(p[k] for p in s['pairs']);valid=sum(counts[x] for x in ('yes','no','undetermined'));correct=sum(p[k]==p['reference'] for p in s['pairs']);s['summaries'][k]={'total':280,'valid':valid,'failed':counts['failed'],'correct':correct,'yes':counts['yes'],'no':counts['no'],'undetermined':counts['undetermined'],'common_correct':sum(p[k]==p['reference'] for p in common),'accuracy_valid':ratio(correct,valid),'accuracy_all':correct/280}
    binary_common=[p for p in s['pairs'] if p['reference'] in ('yes','no') and all(p[k] in ('yes','no') for k in s['order'])]
    s['binary_metrics']={k:binary_metrics(s['pairs'],k) for k in s['order']};s['binary_common_n']=len(binary_common);s['binary_common_metrics']={k:binary_metrics(binary_common,k) for k in s['order']}
    s['sources'].extend({'path':r['record_path'],'sha256':r['record_sha256']} for r in rows);s['q4_run_manifest']={'path':str((small.OUT/'manifest.json').relative_to(b.ROOT)),'sha256':sha256_bytes((small.OUT/'manifest.json').read_bytes())};s['generated_at']=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat();d['seven_comparison']=s
    assert digest(b.read(b.ROOT/s['gold_path']))==s['gold_sha256']
    labels={'q9':'Qwen3.5 9B Q4 · Top5',key:'Qwen3.5 9B Q4 · Top10筛选后','q8':'Qwen3.5 9B Q8 · Top5','q4':'Qwen3.5 27B Q4 · Top5','q27':'Qwen3.6 27B Q8 · Top5','top10_full':'Qwen3.6 27B Q8 · Top10直接','top10_screened':'Qwen3.6 27B Q8 · Top10筛选后'}
    ext=(b.ROOT/'tools/templates/six_experiment_extension.html').read_text().replace('six-','seven-').replace('six_comparison','seven_comparison').replace('六组','七组').replace('六个','七个')
    ext=ext.replace("labels={q9:","labels={q9_top10_screened:'Qwen3.5 9B Q4 · Top10筛选后',q9:")
    ext=ext.replace('原四个Top5模型与新增两组Top10流程已合并。','四个Top5模型、27B两组Top10与本次9B Q4 Top10筛选后研判已合并。')
    ext=ext.replace('六组总览','七组总览').replace('七组总览</a>','七组总览</a><a href="#seven-binary">TP/TN/FP/FN指标</a>')
    ext=ext.replace('同一Qwen3.6 27B Q8依次展示Top5、Top10直接研判、Top10筛选后研判。','同一模型按Top5、Top10流程排列。Q8的新Top10任务已按用户要求暂停，本页没有加入未完成的Q8新实验。')
    ext=ext.replace('<section id="seven-method">',metric_tables(s,labels)+'<section id="seven-method">')
    ext=ext.replace('six_experiment_comparison.json','seven_experiment_comparison.json')
    ext=ext.replace("el('seven-selection-hist').innerHTML=", "el('seven-selection-total').textContent+=' 本次9B Q4：候选'+s.q4_selection_counts.retrieved+'条，保留'+s.q4_selection_counts.kept+'条，剔除'+s.q4_selection_counts.removed+'条。下方分布表仍为原27B筛选结果。';el('seven-selection-hist').innerHTML=")
    ext=ext.replace('<th>筛选条数</th>','<th>两组筛选条数</th>')
    ext=ext.replace('return \'<tr><td>\'+p.case_id','let qs=s.q4_selection_cases.find(r=>r.case_id===p.case_id&&r.module===p.module);return \'<tr><td>\'+p.case_id')
    ext=ext.replace('<td>候选${sc.retrieved}<br>保留${sc.kept}<br>剔除${sc.removed}</td>','<td>27B：保留${sc.kept} / 剔除${sc.removed}<br>9B Q4：保留${qs.kept} / 剔除${qs.removed}</td>')
    ext=ext.replace('colspan="9"','colspan="10"').replace('dataset.six','dataset.seven')
    html=(b.OUTPUT/'index.html').read_text();backup=b.ROOT/'.runtime'/('statistics-seven-groups-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S'));backup.mkdir()
    for name in ('index.html','data.json'):shutil.copy2(b.OUTPUT/name,backup/name)
    html=re.sub(r'<!-- SEVEN START -->.*?<!-- SEVEN END -->','',html,flags=re.S);html=re.sub(r'<script id="seven-code">.*?</script>','',html,flags=re.S)
    pos=ext.index('<script id="seven-code">');html=html.replace('<main class="wrap">','<main class="wrap"><!-- SEVEN START -->'+ext[:pos]+'<!-- SEVEN END -->',1).replace('</body>',ext[pos:]+'</body>')
    html=html.replace('六组实验：模型大小、Top K 与条目筛选对比','七组实验：模型、Top K、筛选与分类指标对比');html=re.sub(r'<title>.*?</title>','<title>七组实验与TP/TN/FP/FN指标对比</title>',html)
    html=re.sub(r'<script id="report-data" type="application/json">.*?</script>',lambda _: '<script id="report-data" type="application/json">'+json.dumps(d,ensure_ascii=False).replace('<','\\u003c')+'</script>',html,flags=re.S)
    for name,data in [('data.json',d),('seven_experiment_comparison.json',s)]: (b.OUTPUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    (b.OUTPUT/'index.html').write_text(html)
    print(json.dumps({'summary':s['summaries'][key],'common_n':s['common_n'],'binary_common_n':s['binary_common_n'],'metrics':s['binary_metrics'],'selection':s['q4_selection_counts']},ensure_ascii=False))

if __name__=='__main__':build()
