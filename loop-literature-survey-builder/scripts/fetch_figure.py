"""Fetch the main method figure (Figure 1) for a paper.

Strategy:
  1. arXiv HTML: locate the first <figure> whose caption starts with "Figure 1"/"Fig. 1",
     download its <img src> or <object data> (SVG) resource.
  2. Fallback: download PDF, locate "Figure 1" caption in first pages via PyMuPDF,
     crop the region above the caption, render to PNG.
  3. Report failure so an agent can find the figure on a project page / GitHub.

Usage:
  python fetch_figure.py single <entry_id> <arxiv_id> <outdir>
  python fetch_figure.py batch <batch_json> <outdir>
"""
import sys, io, os, re, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def _download(url, dst, timeout=45):
    r = requests.get(url, timeout=timeout, headers=HEADERS)
    r.raise_for_status()
    if len(r.content) < 1200:
        raise ValueError('too small: %d bytes' % len(r.content))
    with open(dst, 'wb') as f:
        f.write(r.content)
    return len(r.content)


def fetch_html(aid, outbase, verbose=True):
    """Return (path, ext, source_url, caption) or None."""
    url = 'https://arxiv.org/html/' + aid
    try:
        r = requests.get(url, timeout=45, headers=HEADERS)
        if r.status_code != 200:
            if verbose: print('  HTML status', r.status_code)
            return None
        soup = BeautifulSoup(r.text, 'html.parser')
    except Exception as e:
        if verbose: print('  HTML ERR', repr(e))
        return None

    figs = soup.find_all('figure')
    for fig in figs:
        cap = fig.find('figcaption')
        if not cap:
            continue
        caption = cap.get_text(' ', strip=True)
        if not re.match(r'^(Figure|Fig\.?)\s*1\b', caption, re.I):
            continue
        # try <img>
        im = fig.find('img')
        if im and im.get('src'):
            src = im['src']
            if src.startswith('data:'):
                try:
                    head, b64 = src.split(',', 1)
                    mime = head.split(';')[0].split(':')[-1]
                    ext = 'png' if 'png' in mime else ('jpg' if 'jpeg' in mime else 'png')
                    import base64
                    data = base64.b64decode(b64)
                    if len(data) > 1200:
                        p = outbase + '.' + ext
                        open(p, 'wb').write(data)
                        return (p, ext, 'inline-data', caption[:220])
                except Exception:
                    pass
            elif not src.startswith('http'):
                src = urljoin(r.url, src)
            ext = os.path.splitext(src.split('?')[0])[1].lstrip('.').lower() or 'png'
            if ext not in ('png', 'jpg', 'jpeg', 'svg', 'webp'):
                ext = 'png'
            try:
                p = outbase + '.' + ext
                n = _download(src, p)
                return (p, ext, src, caption[:220])
            except Exception as e:
                if verbose: print('  HTML img dl ERR', repr(e))
        # try <object data="...svg">
        obj = fig.find('object')
        if obj and obj.get('data'):
            src = obj['data']
            if not src.startswith('http'):
                src = urljoin(r.url, src)
            ext = os.path.splitext(src.split('?')[0])[1].lstrip('.').lower() or 'svg'
            if ext not in ('png', 'jpg', 'jpeg', 'svg'):
                ext = 'svg'
            try:
                p = outbase + '.' + ext
                n = _download(src, p)
                return (p, ext, src, caption[:220])
            except Exception as e:
                if verbose: print('  HTML obj dl ERR', repr(e))
        # inline <svg>
        svg = fig.find('svg')
        if svg:
            p = outbase + '.svg'
            open(p, 'w', encoding='utf-8').write(str(svg))
            return (p, 'svg', 'inline-svg', caption[:220])
    if verbose: print('  no Figure 1 in HTML')
    return None


def fetch_pdf(aid, outbase, verbose=True):
    import fitz, tempfile
    pdfpath = os.path.join(tempfile.gettempdir(), 'figsrc_' + re.sub(r'\W', '_', str(aid)) + '.pdf')
    url = 'https://arxiv.org/pdf/' + aid
    try:
        n = _download(url, pdfpath, timeout=90)
        if verbose: print('  PDF downloaded', n)
    except Exception as e:
        if verbose: print('  PDF dl ERR', repr(e))
        return None
    try:
        doc = fitz.open(pdfpath)
        caprect = None
        pageidx = None
        for pi in range(min(4, len(doc))):
            page = doc[pi]
            for q in ['Figure 1:', 'Figure 1', 'Fig. 1:', 'Fig. 1']:
                hits = page.search_for(q)
                if hits:
                    caprect = hits[0]
                    pageidx = pi
                    break
            if caprect: break
        if not caprect:
            if verbose: print('  no Figure 1 caption in PDF')
            return None
        page = doc[pageidx]
        W, H = page.rect.width, page.rect.height
        x0, x1 = 36, W - 36
        y1 = max(caprect.y0 - 3, 40)
        y0 = max(20, y1 - 330)
        clip = fitz.Rect(x0, y0, x1, y1)
        pix = page.get_pixmap(matrix=fitz.Matrix(2.2, 2.2), clip=clip, alpha=False)
        p = outbase + '.png'
        pix.save(p)
        if verbose: print('  PDF clipped page', pageidx, 'rect', (round(y0), round(y1)), '->', pix.width, 'x', pix.height)
        return (p, 'png', url, 'Figure 1 (PDF page %d crop)' % (pageidx + 1))
    except Exception as e:
        if verbose: print('  PDF clip ERR', repr(e))
        return None
    finally:
        try: os.remove(pdfpath)
        except Exception: pass


def process(entry_id, aid, outdir, verbose=True):
    if not aid or not str(aid).strip():
        return dict(id=entry_id, ok=False, reason='no arxiv id', arxiv_id=aid)
    aid = str(aid).strip()
    outbase = os.path.join(outdir, 'ref_' + str(entry_id))
    res = fetch_html(aid, outbase, verbose)
    src = 'html'
    if not res:
        res = fetch_pdf(aid, outbase, verbose)
        src = 'pdf-crop'
    if not res:
        return dict(id=entry_id, ok=False, reason='html and pdf both failed', arxiv_id=aid)
    path, ext, surl, caption = res
    return dict(id=entry_id, ok=True, arxiv_id=aid, source=src,
                file=os.path.basename(path), ext=ext, url=surl, caption=caption,
                bytes=os.path.getsize(path))


def main():
    mode = sys.argv[1]
    if mode == 'single':
        eid, aid, outdir = sys.argv[2], sys.argv[3], sys.argv[4]
        os.makedirs(outdir, exist_ok=True)
        print(json.dumps(process(eid, aid, outdir), ensure_ascii=False))
    elif mode == 'batch':
        bfn, outdir = sys.argv[2], sys.argv[3]
        os.makedirs(outdir, exist_ok=True)
        items = json.load(open(bfn, encoding='utf-8'))
        out = []
        for it in items:
            eid = str(it['id'])
            aid = it.get('arxiv_id')
            print('---', eid, aid, it.get('title', '')[:55], flush=True)
            r = process(eid, aid, outdir)
            print('   ', 'OK' if r['ok'] else 'FAIL', r.get('file') or r.get('reason'), flush=True)
            out.append(r)
        json.dump(out, open(bfn.replace('.json', '_result.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('DONE', sum(1 for x in out if x['ok']), '/', len(out))
    else:
        print('unknown mode', mode)


if __name__ == '__main__':
    main()
