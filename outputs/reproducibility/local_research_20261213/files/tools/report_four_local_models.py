"""Update the existing comparison, retaining paused items as missing outcomes."""
import json,shutil
from datetime import datetime
from zoneinfo import ZoneInfo
from tools import report_local_judgment_statistics as b
from occupational_fitness_rag.provenance import digest,sha256_bytes


def build(paused=True):
    backup=b.ROOT/'.runtime'/('statistics-four-model-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.mkdir()
    for name in ['index.html','data.json','model_comparison.json']:
        shutil.copy2(b.OUTPUT/name,backup/name)
    d=b.read(b.OUTPUT/'data.json');c=d['comparison']
    batch=b.ROOT/'.runtime/batch-long001-200-qwen27b-q4-20261119/submitted.json'
    rows=[];pairs={(p['case_id'],p['module']):p for p in c['pairs']}
    old={(r['case_id'],r['module']):r for r in d['rows']}
    for j in b.read(batch)['jobs']:
        path=b.ROOT/'.runtime/review-macos/records'/(j['id']+'.json');r=b.read(path);a=r.get('result');key=(r['case_id'],r['module']);original=b.read(b.ROOT/old[key]['record_path'])
        assert r['condition']=={**original['condition'],'model':'qwen3.5:27b-q4_K_M'}
        assert r['payload_sha256']==digest(r['payload'])==original['payload_sha256']
        for field in ['messages','format','options']:assert r['request'][field]==original['request'][field]
        if a:assert b.judge.parse_review(r['raw_response'],r['payload'],r.get('response_request',r['request']))==a
        fitness=a['fitness'] if a else ('failed' if r['status']=='failed' else 'pending')
        row={'id':r['id'],'case_id':r['case_id'],'module':r['module'],'condition':r['condition'],'fitness':fitness,'outcome':a['outcome'] if a else fitness,'status':r['status'],'explanation':a['explanation'] if a else '任务已暂停，尚无有效结论。','checks':a['checks'] if a else [],'missing_information':a['missing_information'] if a else [],'warnings':a['validation_warnings'] if a else [],'category':b.category(a) if a else fitness,'has_missing_information':bool(a and a['missing_information']),'seconds':r.get('seconds',0),'error':r.get('error'),'record_path':str(path.relative_to(b.ROOT)),'record_sha256':sha256_bytes(path.read_bytes()),'payload_sha256':r['payload_sha256'],'nurse_note':r['payload']['nurse_note']}
        rows.append(row);pairs[key].update(q4=fitness,q4_id=r['id'],q4_match=fitness==pairs[key]['reference'])
    assert len(rows)==280
    c['q4_rows']=rows;c['models']['q4']='qwen3.5:27b-q4_K_M';c['q4_manifest']={'path':str(batch.relative_to(b.ROOT)),'sha256':sha256_bytes(batch.read_bytes())}
    allrows={'q27':d['rows'],'q9':c['nine_rows'],'q8':c['q8_rows'],'q4':rows}
    sizes={m['name']:m['size'] for m in b.read(b.ROOT/'.runtime/model-disk-sizes-20261119.json')['models']}
    c['disk_bytes']={k:sizes[v] for k,v in c['models'].items()};c['order']=sorted(c['models'],key=lambda k:c['disk_bytes'][k])
    common=[p for p in c['pairs'] if all(p[k] in ('yes','no','undetermined') for k in c['order'])]
    c['common_valid_four']={'total':len(common),**{k:sum(p[k+'_match'] for p in common) for k in c['order']}}
    for k,rs in allrows.items():
        summary=b.summarize(rs);valid=sum(r['fitness'] in ('yes','no','undetermined') for r in rs);correct=sum(p[k+'_match'] for p in c['pairs'])
        summary.update(valid=valid,failed=sum(r['fitness']=='failed' for r in rs),pending=sum(r['fitness']=='pending' for r in rs),correct=correct,accuracy_valid=correct/valid if valid else None,accuracy_all=correct/280 if not any(r["fitness"]=="pending" for r in rs) else None)
        c['summaries'][k]=summary
    c['generated_at']=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat();c['paused']=paused
    for name,data in [('data.json',d),('model_comparison.json',c)]: (b.OUTPUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    template=(b.ROOT/'tools/templates/local_judgment_statistics.html').read_text();ext=(b.ROOT/'tools/templates/four_model_comparison_extension.html').read_text();i=ext.index('<script id="comparison-code">')
    if not paused:
        ext=ext.replace('任务已暂停，未完成项不计作No、信息不足或错误。','本次运行已结束；无有效输出的失败项单独列出。').replace('本次没有最终280项准确率；','本次已结束，280项全量一致率见上表；').replace('暂停期间可以查看已保存结果及PDF依据，但提交或续跑推理已禁用。继续任务需重新启动正常服务。','当前以只读模式查看已保存结果和PDF依据，不会触发模型推理。').replace('暂停 · 未完成','未完成').replace('未完成（已暂停）','未完成').replace('项已暂停','项未完成').replace('任务已暂停。','本次运行已结束。')
        i=ext.index('<script id="comparison-code">')
    template=template.replace('<main class="wrap">','<main class="wrap">'+ext[:i],1).replace('<div class="lead">','<h2 id="original27">原 27B Q8 详细统计（以下仅针对该模型）</h2><div class="lead">',1).replace('280 项模型研判，结果如何分布？','四个本地模型：按硬盘占用从小到大对比').replace('<span>qwen3.6:27b-q8_0</span>','<span>四模型对比 · 本次任务已暂停</span>').replace('</body>',ext[i:]+'</body>').replace('__REPORT_DATA__',json.dumps(d,ensure_ascii=False).replace('<','\\u003c'))
    if not paused: template=template.replace('本次任务已暂停','本次运行已结束')
    (b.OUTPUT/'index.html').write_text(template)
    print(json.dumps({'order':c['order'],'sizes':c['disk_bytes'],'summaries':c['summaries'],'common':c['common_valid_four']},ensure_ascii=False))

if __name__=='__main__':build()
