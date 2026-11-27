"""Embed paper method figures right after each entry's anchor, leaving six fields untouched.

Usage:
  python embed_figures.py <report.md> <fig_map.json> <figures_rel> [--note]

<fig_map.json>: id -> {ok, file, caption}. For each <a id="ref-ID"></a>, inserts
  ![方法主图：<clean caption>](<figures_rel>/<file>)
or a failure note for ok=false entries. Adds a provenance note after the header
note block when --note is passed (then also pass --note-text "...").
"""
import sys, io, os, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


def clean_caption(cap):
    cap = (cap or '').replace('\n', ' ').replace('\r', ' ')
    cap = re.sub(r'\s+', ' ', cap).strip()
    cap = re.sub(r'^(Figure|Fig\.?)\s*\d+\s*[:：]?\s*', '', cap, flags=re.I)
    for f in ['文章名称：', '链接：', '创新点动机', '原理方法：', '对比的性能指标项目：', '结论：']:
        cap = cap.replace(f, '')
    if not cap:
        cap = '方法主图'
    if len(cap) > 70:
        cap = cap[:67].rstrip('，。、；： ') + '…'
    return cap


def main():
    report = sys.argv[1]
    figmap_path = sys.argv[2]
    figrel = sys.argv[3]
    d = json.load(open(figmap_path, encoding='utf-8'))
    t = open(report, encoding='utf-8').read()
    inserted = failed = 0
    not_found = []
    for eid, v in d.items():
        anchor = '<a id="ref-%s"></a>' % eid
        idx = t.find(anchor)
        if idx < 0:
            not_found.append(eid); continue
        pos = idx + len(anchor)
        if v.get('ok') and v.get('file'):
            block = '\n\n![方法主图：%s](%s/%s)' % (clean_caption(v.get('caption')), figrel, v['file'])
            inserted += 1
        else:
            block = '\n\n*（该工作未找到可公开获取的方法主图）*'
            failed += 1
        t = t[:pos] + block + t[pos:]
    if '--note' in sys.argv and '--note-text' in sys.argv:
        note = sys.argv[sys.argv.index('--note-text') + 1]
        # insert before the first anchor following the header note block
        m = re.search(r'^> .+$', t, re.M)
        if m:
            t = t[:m.end()] + '\n' + note + t[m.end():]
    open(report, 'w', encoding='utf-8').write(t)
    print('anchors not found', not_found, '| images', inserted, '| failure notes', failed, '| size', len(t))


if __name__ == '__main__':
    main()
