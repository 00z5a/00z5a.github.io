#!/usr/bin/env python3
"""Make the home page's share card, img/og-home.png, from the page's own pixel face (fonts/fp.woff2): no outside artwork.

What the card says is what the page says, read from index.html itself: its <title> large, its description under it. Nothing is
added (no address, no contact), so changing the page's title or description and running this again is the whole job. The card
is 1200 x 630 (what Open Graph and Twitter's large card ask for), the face's pixels laid on a 4 pixel grid (16 card pixels to
one of the face for the title, 4 for the description), in the page's aqua (--aqua) and its dark ivory (--ivory) on its void.

needs fontTools (with brotli, to open a woff2) and Pillow
usage:  python3 -I tools/og.py            write img/og-home.png
        python3 -I tools/og.py --check    change nothing; exit 1 if the picture, or the tags in index.html that name it, are not
                                          what the page's title and description ask for
"""
import html
import io
import os
import re
import sys

from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, 'fonts', 'fp.woff2')
OUT = os.path.join(ROOT, 'img', 'og-home.png')
UNIT = 100  # one pixel of the face, in font units
W, H = 1200, 630
MARGIN = 72  # left, and the least above and below
TITLE_PX, TEXT_PX = 16, 4  # card pixels to one pixel of the face
GAP = 56  # between the title and the description
LINE = 18  # the description's line pitch, in pixels of the face
AQUA, IVORY, VOID = (0x7f, 0xd9, 0xe4), (0xf2, 0xfb, 0xff), (0, 0, 0)


class Face:
    def __init__(self):
        self.font = TTFont(FONT)
        self.cmap = self.font.getBestCmap()
        self.gs = self.font.getGlyphSet()
        self.cache = {}

    def glyph(self, ch):
        """(columns it advances, the set of (column, row) of ink; row 0 is the baseline, rows count up)."""
        if ch not in self.cache:
            name = self.cmap.get(ord(ch))
            assert name, 'the face has no %r' % ch
            g = self.gs[name]
            cols = g.width // UNIT
            cells = set()
            for gy in range(-3, 13):
                for gx in range(cols):
                    pen = PointInsidePen(self.gs, (gx * UNIT + UNIT // 2, gy * UNIT + UNIT // 2))
                    g.draw(pen)
                    if pen.getResult():
                        cells.add((gx, gy))
            self.cache[ch] = (cols, cells)
        return self.cache[ch]

    def width(self, text):
        return sum(self.glyph(c)[0] for c in text)

    def rows(self, text):
        """(highest, lowest) row with ink."""
        ys = [gy for c in text for _, gy in self.glyph(c)[1]]
        return max(ys), min(ys)


def wrap(face, text, cols):
    lines, cur = [], ''
    for word in text.split(' '):
        t = word if not cur else cur + ' ' + word
        if cur and face.width(t) > cols:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur]


def put(draw, face, text, x, base, px, color):
    """text with its baseline at y = base and its left edge at x, one pixel of the face = px pixels of the card."""
    col = 0
    for ch in text:
        cols, cells = face.glyph(ch)
        for gx, gy in cells:
            x0, y0 = x + (col + gx) * px, base - (gy + 1) * px
            draw.rectangle((x0, y0, x0 + px - 1, y0 + px - 1), fill=color)
        col += cols


def words():
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    title = html.unescape(re.search(r'<title>([^<]*)</title>', s).group(1))
    desc = html.unescape(re.search(r'<meta name="description" content="([^"]*)">', s).group(1))
    return s, title, desc


def card(title, desc):
    face = Face()
    cap = face.rows('T')[0] + 1  # rows from the baseline to the top of a capital
    top_t, _ = face.rows(title)
    lines = wrap(face, desc, (W - 2 * MARGIN) // TEXT_PX)
    title_h = (top_t + 1) * TITLE_PX
    text_h = (cap + (len(lines) - 1) * LINE) * TEXT_PX + 3 * TEXT_PX  # to the bottom of the last line's descenders
    block = title_h + GAP + text_h
    assert block <= H - 2 * MARGIN, 'the words do not fit the card: %d of %d pixels high' % (block, H - 2 * MARGIN)
    top = (H - block) // 2 // 4 * 4  # the block centred, on the 4 pixel grid
    im = Image.new('RGB', (W, H), VOID)
    d = ImageDraw.Draw(im)
    put(d, face, title, MARGIN, top + title_h, TITLE_PX, AQUA)
    y = top + title_h + GAP + cap * TEXT_PX
    for line in lines:
        put(d, face, line, MARGIN, y, TEXT_PX, IVORY)
        y += LINE * TEXT_PX
    return im


def tag_problems(s, title, desc):
    """The tags in index.html that name the card must say what the card says."""
    meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[a-z:_]+)" content="([^"]*)">', s))
    want = {'og:title': title, 'og:description': desc, 'twitter:title': title, 'twitter:description': desc,
            'og:image:width': str(W), 'og:image:height': str(H), 'og:image': 'https://dezhen.lu/img/og-home.png',
            'twitter:image': 'https://dezhen.lu/img/og-home.png', 'twitter:card': 'summary_large_image'}
    return ['%s: %r, want %r' % (k, html.unescape(meta.get(k, '')), v) for k, v in want.items()
            if html.unescape(meta.get(k, '')) != v]


def main(check):
    s, title, desc = words()
    im = card(title, desc)
    if check:
        bad = tag_problems(s, title, desc)
        have = Image.open(OUT).convert('RGB') if os.path.exists(OUT) else None
        if have is None or have.size != im.size or have.tobytes() != im.tobytes():
            bad.append('img/og-home.png is not the card for the page\'s title and description')
        print('out of date:\n  ' + '\n  '.join(bad) if bad else 'in step (the card and the tags that name it)')
        return 1 if bad else 0
    buf = io.BytesIO()
    im.save(buf, 'PNG', optimize=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'wb') as f:
        f.write(buf.getvalue())
    print('img/og-home.png %d bytes, %d x %d' % (len(buf.getvalue()), W, H))
    return 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv[1:]))
