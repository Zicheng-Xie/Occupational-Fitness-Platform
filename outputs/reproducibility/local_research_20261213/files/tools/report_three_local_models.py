"""Compare all three completed local-model batches against frozen references."""
import json
from tools import report_local_model_comparison as paired
from tools import report_local_judgment_statistics as base


def build():
    base.build()
    original = base.read(base.OUTPUT / 'data.json')
    d = paired.build(source_data=original, publish=False)
    extra = paired.build(model='qwen3.5:9b-q8_0',
                         batch='batch-long001-200-qwen9b-q8-20261118',
                         source_data=original, publish=False)['comparison']
    c = d['comparison']
    c['models'] = {'q27': 'qwen3.6:27b-q8_0', 'q9': 'qwen3.5:9b-q4_K_M',
                   'q8': 'qwen3.5:9b-q8_0'}
    c['generated_at'] = extra['generated_at']
    c['summaries']['q8'] = extra['summaries']['q9']
    c['q8_rows'] = extra['nine_rows']
    c['q8_manifest'] = extra['nine_manifest']
    by_scope = {(p['case_id'], p['module']): p for p in extra['pairs']}
    for p in c['pairs']:
        q = by_scope[(p['case_id'], p['module'])]
        assert all(p[k] == q[k] for k in ('reference', 'reference_outcome', 'q27_id'))
        p.update(q8=q['q9'], q8_id=q['q9_id'], q8_match=q['q9_match'])
    valid = [p for p in c['pairs'] if all(p[k] != 'failed' for k in c['models'])]
    c['common_valid_three'] = {'total': len(valid), **{
        k + '_correct': sum(p[k + '_match'] for p in valid) for k in c['models']}}
    for key, rows in [('q27', d['rows']), ('q9', c['nine_rows']), ('q8', c['q8_rows'])]:
        c['summaries'][key]['mean_seconds'] = sum(r['seconds'] for r in rows) / len(rows)
    template = (base.ROOT / 'tools/templates/local_judgment_statistics.html').read_text()
    extension = (base.ROOT / 'tools/templates/three_model_comparison_extension.html').read_text()
    split = extension.index('<script id="comparison-code">')
    template = template.replace('<main class="wrap">', '<main class="wrap">' + extension[:split], 1)
    template = template.replace('<div class="lead">', '<h2 id="original27">原 27B 详细统计</h2><p class="hint">以下原有筛选、统计与明细继续只针对 27B；三个模型的统计与逐项对照见上方。</p><div class="lead">', 1)
    template = template.replace('280 项模型研判，结果如何分布？', '同一批 280 项，三个本地模型结果对比')
    template = template.replace('280 项模型研判统计 ·', '280 项三模型研判对比 ·')
    template = template.replace('<span>qwen3.6:27b-q8_0</span>', '<span>27B Q8 / 9B Q4 / 9B Q8</span>')
    template = template.replace('</body>', extension[split:] + '</body>')
    template = template.replace('__REPORT_DATA__', json.dumps(d, ensure_ascii=False).replace('<', '\\u003c'))
    (base.OUTPUT / 'data.json').write_text(json.dumps(d, ensure_ascii=False, indent=2))
    (base.OUTPUT / 'model_comparison.json').write_text(json.dumps(c, ensure_ascii=False, indent=2))
    (base.OUTPUT / 'index.html').write_text(template)
    print(json.dumps({'summaries': c['summaries'], 'common_valid_three': c['common_valid_three']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    build()
