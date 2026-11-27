"""Parse a survey MD into structured entries and split into agent batches.

Usage:
  python parse_report.py <report.md> <workdir> [batch_size] [--all-arxiv-ids]

Outputs:
  <workdir>/_entries_all.json   full parsed entries (id, marker, body, principle, arxiv_id, title)
  <workdir>/_original_full.md   exact copy of source (for safe reconstruction)
  <workdir>/batch_NN.json       batches for principle-expansion agents
  <workdir>/_all_arxiv_ids.txt  dedupe set of arXiv IDs (with --all-arxiv-ids)
"""
import sys, io, os, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


def parse(report):
    t = open(report, encoding='utf-8').read()
    parts = re.split(r'(【(?:\d{3}|E\d+)】)', t)
    entries = []
    for i in range(1, len(parts), 2):
        marker = parts[i]
        eid = marker.strip('【】')
        body = parts[i + 1]
        m = re.search(r'原理方法：(.*?)；对比的性能指标项目：', body, re.S)
        principle = m.group(1) if m else None
        aid = None
        for pat in [r'arXiv:(\d{4}\.\d{4,5})', r'arxiv\.org/abs/(\d{4}\.\d{4,5})']:
            mm = re.search(pat, body, re.I)
            if mm:
                aid = mm.group(1); break
        if not aid:
            nm = re.search(r'文章名称：(.*?)；链接', body, re.S)
            title = nm.group(1) if nm else ''
            mm = re.search(r'(\d{4}\.\d{4,5})', title)
            if mm: aid = mm.group(1)
        nm = re.search(r'文章名称：(.*?)；链接', body, re.S)
        title = nm.group(1).strip() if nm else ''
        entries.append(dict(id=eid, marker=marker, body=body,
                            principle=principle, arxiv_id=aid, title=title))
    return t, entries


def main():
    report = sys.argv[1]
    workdir = sys.argv[2]
    B = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 14
    os.makedirs(workdir, exist_ok=True)
    t, entries = parse(report)
    open(os.path.join(workdir, '_original_full.md'), 'w', encoding='utf-8').write(t)
    json.dump(entries, open(os.path.join(workdir, '_entries_all.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for s in range(0, len(entries), B):
        n = s // B + 1
        json.dump(entries[s:s + B],
                  open(os.path.join(workdir, 'batch_%02d.json' % n), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    if '--all-arxiv-ids' in sys.argv:
        ids = sorted(set(x['arxiv_id'] for x in entries if x['arxiv_id']))
        open(os.path.join(workdir, '_all_arxiv_ids.txt'), 'w', encoding='utf-8').write('\n'.join(ids))
    print('parsed', len(entries), 'entries; with arxiv id',
          sum(1 for x in entries if x['arxiv_id']), '; batches', (len(entries) + B - 1) // B)


if __name__ == '__main__':
    main()
