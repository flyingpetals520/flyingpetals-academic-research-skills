"""Merge agent JSON outputs back into the report, replacing only one field.

Usage (expand principle field):
  python merge_entries.py <report.md> <out_dir> principle out_*.json
Usage (append new full entries):
  python merge_entries.py <report.md> <out_dir> append new_out_*.json <anchor_before>

For 'principle': replaces 原理方法：...；对比的性能指标项目： for each id.
For 'append': inserts 完整六字段正文 (with 【id】 prefix + anchor + figure placeholder)
             immediately before <anchor_before> (e.g. '<a id="sec-8"></a>').

Uses a lambda replacement so LaTeX backslashes in the replacement are NOT
interpreted as regex escapes (a hard-won bug fix).
"""
import sys, io, os, re, json, glob
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


def load_outputs(outdir, pattern):
    merged, errs = {}, []
    for fn in sorted(glob.glob(os.path.join(outdir, pattern))):
        try:
            d = json.load(open(fn, encoding='utf-8'))
        except Exception as e:
            errs.append(('BAD JSON', fn, str(e))); continue
        for k, v in d.items():
            if k in merged: errs.append(('DUP', k))
            merged[k] = v
    return merged, errs


def main():
    report, outdir, mode = sys.argv[1], sys.argv[2], sys.argv[3]
    pattern = sys.argv[4]
    t = open(report, encoding='utf-8').read()
    d, errs = load_outputs(outdir, pattern)
    print('loaded', len(d), 'ids; errors', errs[:5])

    if mode == 'principle':
        parts = re.split(r'(【(?:\d{3}|E\d+)】)', t)
        out = [parts[0]]; count = 0
        for i in range(1, len(parts), 2):
            marker, body = parts[i], parts[i + 1]
            eid = marker.strip('【】')
            repl = '原理方法：' + d.get(eid, '') + '；对比的性能指标项目：'
            newbody, n = re.subn(r'原理方法：.*?；对比的性能指标项目：',
                                 lambda m: repl, body, count=1, flags=re.S)
            if n != 1: print('WARN replace failed', eid)
            out += [marker, newbody]; count += 1
        t = ''.join(out)
        print('replaced', count, 'principle fields')
    elif mode == 'append':
        anchor = sys.argv[5]
        block = '\n'.join('【%s】%s' % (k, d[k]) for k in sorted(d))
        idx = t.find(anchor)
        if idx < 0: print('ANCHOR NOT FOUND', anchor); return
        t = t[:idx] + block + '\n\n' + t[idx:]
        print('appended', len(d), 'entries before', anchor)
    else:
        print('unknown mode', mode); return
    open(report, 'w', encoding='utf-8').write(t)
    print('saved', len(t))


if __name__ == '__main__':
    main()
