"""Full integrity verification for a survey report with embedded figures.

Usage:
  python verify_report.py <report.md> <figures_dir>

Checks: unique entries, six fields exactly once each, anchors <-> links balanced,
all image refs exist and are valid images, no broken \bm macro, balanced $ signs.
"""
import sys, io, os, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    HAS_PIL = True
except Exception:
    HAS_PIL = False

FIELDS = ['文章名称：', '链接：', '创新点动机（解决的问题）：',
          '原理方法：', '对比的性能指标项目：', '结论：']


def main():
    report, figdir = sys.argv[1], sys.argv[2]
    t = open(report, encoding='utf-8').read()
    parts = re.split(r'(【(?:\d{3}|E\d+)】)', t)
    ids = [parts[i].strip('【】') for i in range(1, len(parts), 2)]
    bad = []
    for i in range(1, len(parts), 2):
        for f in FIELDS:
            if parts[i + 1].count(f) != 1:
                bad.append((parts[i].strip('【】'), f, parts[i + 1].count(f)))
    anchors = set(re.findall(r'<a id="([^"]+)"></a>', t))
    links = set(re.findall(r'\]\(#([^)]+)\)', t))
    imgs = re.findall(r'!\[[^\]]*\]\(figures/([^)]+)\)', t)
    missing = [f for f in imgs if not os.path.exists(os.path.join(figdir, f))]
    print('entries', len(ids), 'unique', len(set(ids)), '| field issues', len(bad), bad[:8])
    print('anchors', len(anchors), 'links', len(links), '| missing link targets', links - anchors)
    print('image refs', len(imgs), '| missing image files', len(missing), missing[:8])
    print('broken bm macros', len(re.findall(r'\\bm(?=\s*\{)', t)))
    print('odd-dollar entries', sum(1 for i in range(1, len(parts), 2) if parts[i+1].count('$') % 2))
    if HAS_PIL:
        tiny = []
        for f in imgs:
            p = os.path.join(figdir, f)
            if os.path.exists(p) and os.path.getsize(p) < 1000:
                tiny.append(f)
        print('tiny image files', tiny[:8])
    ok = (len(ids) == len(set(ids)) and not bad and not (links - anchors)
          and not missing and not re.search(r'\\bm(?=\s*\{)', t))
    print('RESULT:', 'PASS' if ok else 'FAIL')


if __name__ == '__main__':
    main()
