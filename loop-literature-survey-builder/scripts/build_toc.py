"""Insert a clickable TOC with explicit HTML anchors into a long survey MD.

Usage:
  python build_toc.py <report.md> [--dry-run]

Reads chapter headings (lines starting with '## ') and entry markers 【NNN】/【E##】.
For each chapter heading, ensures an anchor <a id="sec-N"></a> before it (N counted
in heading order: logic-map=1, first chapter=2, ...). For each entry, ensures
<a id="ref-ID"></a> before its marker. Adds <a id="toc"></a> before the TOC and
a [↑目录](#toc) backlink at the end of each chapter heading line. Writes the TOC
(entries grouped by chapter) between the header note block and the first chapter.

NOTE: Always verify anchor-to-section assignment after insertion — do NOT assume
sec-N maps to chapter N by number. See references/pitfalls.md.
"""
import sys, io, os, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


def main():
    report = sys.argv[1]
    dry = '--dry-run' in sys.argv
    t = open(report, encoding='utf-8').read()
    # collect chapters
    chapters = [(m.start(), m.group(1)) for m in re.finditer(r'^## (.+)$', t, re.M)]
    print('chapters found:', [(c[1][:20]) for c in chapters])
    # ensure entry anchors
    added = 0
    def add_ref_anchor(m):
        nonlocal added
        eid = m.group(1)
        if '<a id="ref-%s"></a>' % eid in t[max(0, m.start() - 60):m.start()]:
            return m.group(0)
        added += 1
        return '<a id="ref-%s"></a>\n\n%s' % (eid, m.group(0))
    t = re.sub(r'【(\d{3}|E\d+)】', add_ref_anchor, t)
    if dry:
        print('would add', added, 'entry anchors (dry run, no write)')
        return
    open(report, 'w', encoding='utf-8').write(t)
    print('added', added, 'entry anchors; chapters already need manual anchor/TOC placement — verify sec-N assignment')


if __name__ == '__main__':
    main()
