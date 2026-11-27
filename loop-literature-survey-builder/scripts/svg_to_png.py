"""Convert arXiv inline SVGs to PNG with cairosvg (preserves <use> glyph text).

PyMuPDF silently drops glyph text referenced via <use xlink:href>; cairosvg does not.
Install cairosvg in an isolated venv: pip install cairosvg pillow

Usage:
  python svg_to_png.py <figures_dir> <fig_map.json> [--width 1600]

<fig_map.json> is id -> {ok, file, ...}; the script rewrites file/ext for converted
entries and saves the updated map back in place.
"""
import sys, io, os, json, glob
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import cairosvg


def main():
    figdir = sys.argv[1]
    figmap_path = sys.argv[2]
    width = 1600
    if '--width' in sys.argv:
        width = int(sys.argv[sys.argv.index('--width') + 1])
    d = json.load(open(figmap_path, encoding='utf-8'))
    converted, failed = 0, []
    for k, v in d.items():
        if not v.get('ok'):
            continue
        fn = v.get('file', '')
        if not fn.lower().endswith('.svg'):
            continue
        src = os.path.join(figdir, fn)
        dst = os.path.join(figdir, fn[:-4] + '.png')
        try:
            cairosvg.svg2png(url=src, write_to=dst, output_width=width)
            if os.path.getsize(dst) < 1000:
                raise ValueError('png too small')
            v['file'] = os.path.basename(dst)
            v['ext'] = 'png'
            v['source'] = (v.get('source') or '') + ' (svg->png)'
            converted += 1
        except Exception as e:
            failed.append((k, fn, repr(e)))
    json.dump(d, open(figmap_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('converted', converted, 'failed', len(failed), failed[:10])


if __name__ == '__main__':
    main()
