"""Re-extract a method figure from the original arXiv PDF, 忠于原文.

Finds the caption for the requested Figure N, then determines the figure's
actual image region from vector drawings / embedded images on the page (rather
than a fixed height), so body text is not included. Renders that region to PNG.

Usage:
  python reextract_figure.py <entry_id> <arxiv_id> <out_png> [figure_num] [mode]
    mode = auto (default) | above | below
"""
import sys, io, os, re, tempfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import requests
import fitz

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def find_caption(doc, fig_num):
    patterns = [f'Figure {fig_num}:', f'Figure {fig_num}', f'Fig. {fig_num}:', f'Fig. {fig_num}', f'FIGURE {fig_num}']
    for pi in range(len(doc)):
        page = doc[pi]
        for q in patterns:
            hits = page.search_for(q)
            if hits:
                return pi, hits[0]
    return None, None


def graphic_bbox_near(page, caprect, mode):
    """Collect vector drawings + embedded images, pick the cluster adjacent to caption."""
    boxes = []
    for d in page.get_drawings():
        r = d['rect']
        if r.width > 25 and r.height > 20:
            boxes.append(r)
    for im in page.get_images(full=True):
        for r in page.get_image_rects(im[0]):
            if r.width > 25 and r.height > 20:
                boxes.append(r)
    if not boxes:
        return None
    capmid = (caprect.y0 + caprect.y1) / 2
    if mode == 'below':
        cand = [b for b in boxes if b.y0 >= caprect.y1 - 6]
        if cand:
            top = min(b.y0 for b in cand)
            bot = max(b.y1 for b in cand)
            xs = [b for b in boxes if b.y0 >= caprect.y1 - 30 and b.y1 <= bot + 10]
            return fitz.Rect(min(b.x0 for b in xs) - 6, top - 6, max(b.x1 for b in xs) + 6, bot + 6)
    # default: figure above caption
    cand = [b for b in boxes if b.y1 <= caprect.y0 + 8]
    if not cand:
        return None
    # keep only boxes reasonably close to caption (within 460pt above)
    cand = [b for b in cand if b.y0 >= caprect.y0 - 470]
    if not cand:
        return None
    top = min(b.y0 for b in cand)
    bot = max(b.y1 for b in cand)
    # widen to full text column: use page width margins so nothing on the right is cut
    page_w = page.rect.width
    return fitz.Rect(min(28, min(b.x0 for b in cand) - 6), top - 6,
                     max(page_w - 28, max(b.x1 for b in cand) + 6), min(bot, caprect.y0) + 4)


def fallback_crop(page, caprect, mode, max_h=380):
    W, H = page.rect.width, page.rect.height
    if mode == 'below':
        y0 = max(12, caprect.y1 + 2); y1 = min(H - 10, caprect.y1 + max_h)
    else:
        y1 = max(caprect.y0 - 2, 40); y0 = max(12, y1 - max_h)
    return fitz.Rect(30, y0, W - 30, y1)


def main():
    eid, aid, out = sys.argv[1], sys.argv[2], sys.argv[3]
    fig_num = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    mode = sys.argv[5] if len(sys.argv) > 5 else 'auto'
    pdfp = os.path.join(tempfile.gettempdir(), 'reext_' + re.sub(r'\W', '_', aid) + '_' + str(fig_num) + '.pdf')
    url = 'https://arxiv.org/pdf/' + aid
    r = requests.get(url, timeout=90, headers=HEADERS)
    r.raise_for_status()
    open(pdfp, 'wb').write(r.content)
    doc = fitz.open(pdfp)
    pi, cap = find_caption(doc, fig_num)
    if cap is None:
        print('NO_CAPTION', eid, aid, fig_num)
        return
    page = doc[pi]
    clip = graphic_bbox_near(page, cap, mode) if mode != 'manual' else None
    if clip is None or clip.width < 60 or clip.height < 50:
        clip = fallback_crop(page, cap, 'below' if mode == 'below' else 'above')
    pix = page.get_pixmap(matrix=fitz.Matrix(2.6, 2.6), clip=clip, alpha=False)
    pix.save(out)
    print('OK', eid, aid, 'page', pi, 'fig', fig_num, 'rect', tuple(round(v) for v in clip),
          'size', pix.width, 'x', pix.height, 'bytes', os.path.getsize(out), '->', out)
    try:
        doc.close(); os.remove(pdfp)
    except Exception:
        pass


if __name__ == '__main__':
    main()
