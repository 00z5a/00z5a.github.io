#!/usr/bin/env python3
"""Make the home page's share card, img/og-icon.png: the site's icon, large.

The card is apple-touch-icon.png drawn again at 600 x 600: "/0", the first two glyphs of the title /0z5a, from the page's own pixel
face (fonts/fp.woff2), in the signature aqua (#2ba6de) on white, with the touch icon's proportions (one pixel of the face is 40
pixels of the card, as 12 are of the 180; the margin is even all round). It is shown as a small square (twitter:card "summary"),
beside the page's title and description, which the tags carry as text. The pixels come from tools/favicon.py, so the icon and the
card cannot drift apart.

needs fontTools (with brotli, to open a woff2) and Pillow
usage:  python3 -I tools/og.py            write img/og-icon.png
        python3 -I tools/og.py --check    change nothing; exit 1 if the picture, or the tags in index.html that name it, are not
                                          what they should be
"""
import html
import io
import os
import re
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import favicon  # noqa: E402  (the icon's glyph pixels and its raster)

ROOT = favicon.ROOT
OUT = os.path.join(ROOT, 'img', 'og-icon.png')
URL = 'https://dezhen.lu/img/og-icon.png'
CELL = 40  # card pixels to one pixel of the face
SIZE = 15 * CELL  # the touch icon is 15 of its cells wide (180 = 15 x 12)


def words():
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    title = html.unescape(re.search(r'<title>([^<]*)</title>', s).group(1))
    desc = html.unescape(re.search(r'<meta name="description" content="([^"]*)">', s).group(1))
    return s, title, desc


def card():
    px, w, h = favicon.top_left(favicon.glyph_pixels(favicon.TEXT))
    return favicon.raster(px, w, h, SIZE, CELL, (SIZE - w * CELL) // 2, (SIZE - h * CELL) // 2, False)


def tag_problems(s, title, desc):
    """The tags in index.html that name the card must say what the card is."""
    meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[a-z:_]+)" content="([^"]*)">', s))
    want = {'og:title': title, 'og:description': desc, 'twitter:title': title, 'twitter:description': desc,
            'og:image:width': str(SIZE), 'og:image:height': str(SIZE), 'og:image': URL,
            'twitter:image': URL, 'twitter:card': 'summary'}
    return ['%s: %r, want %r' % (k, html.unescape(meta.get(k, '')), v) for k, v in want.items()
            if html.unescape(meta.get(k, '')) != v]


def main(check):
    s, title, desc = words()
    im = card()
    if check:
        bad = tag_problems(s, title, desc)
        have = Image.open(OUT).convert('RGB') if os.path.exists(OUT) else None
        if have is None or have.size != im.size or have.tobytes() != im.tobytes():
            bad.append('img/og-icon.png is not the icon drawn at %d x %d' % (SIZE, SIZE))
        print('out of date:\n  ' + '\n  '.join(bad) if bad else 'in step (the card and the tags that name it)')
        return 1 if bad else 0
    buf = io.BytesIO()
    im.save(buf, 'PNG', optimize=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'wb') as f:
        f.write(buf.getvalue())
    print('img/og-icon.png %d bytes, %d x %d' % (len(buf.getvalue()), SIZE, SIZE))
    return 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv[1:]))
