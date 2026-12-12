#!/usr/bin/env python3
"""Make the favicon from the page's own pixel face (fonts/fp.woff2): no outside artwork.

The icon is "/0", the first two glyphs of the title /0z5a, in the light theme's aqua (--line) on white, one pixel of
the face to one pixel of the icon on a 16 x 16 grid, so it stays sharp at 16, 32 and 48 pixels.

Written:  favicon.svg           the same pixels as vector rects (browsers that take SVG icons)
          favicon.ico           16, 32 and 48 pixel frames (every other browser; also what /favicon.ico asks for by itself,
                                which is how the pages that carry no <link rel="icon"> get an icon, e.g. cv/)
          apple-touch-icon.png  180 pixels, square and opaque (iOS rounds the corners itself)

needs fontTools (with brotli, to open a woff2) and Pillow
usage:  python3 -I tools/favicon.py [outdir]     write them (default: the root of the site)
"""
import io
import os
import struct
import sys

from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, 'fonts', 'fp.woff2')
TEXT = '/0'
UNIT = 100  # one pixel of the face, in font units
GRID = 16  # the icon is GRID x GRID pixels
RADIUS = 3  # corner radius on that grid (not for the touch icon: iOS masks that one)
AQUA = (0x4f, 0xb9, 0xc9)  # --line, the aqua the light theme puts on white
VOID = (255, 255, 255)
SS = 8  # supersampling, so that only the rounded corners are anti-aliased: pixel edges stay on the grid


def glyph_pixels(text):
    """The set of (column, row) of ink, row 0 on the baseline, rows counting up, columns left to right."""
    font = TTFont(FONT)
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    cells = set()
    x0 = 0
    for ch in text:
        g = gs[cmap[ord(ch)]]
        cols = g.width // UNIT
        for gy in range(-3, 13):
            for gx in range(cols):
                pen = PointInsidePen(gs, (gx * UNIT + UNIT // 2, gy * UNIT + UNIT // 2))
                g.draw(pen)
                if pen.getResult():
                    cells.add((x0 + gx, gy))
        x0 += cols
    return cells


def top_left(cells):
    """Pixels as (x, y) from the top left of their own bounding box, and that box's width and height."""
    x_min = min(x for x, _ in cells)
    y_max = max(y for _, y in cells)
    px = sorted((x - x_min, y_max - y) for x, y in cells)
    return px, max(x for x, _ in px) + 1, max(y for _, y in px) + 1


def svg(px, w, h):
    ox, oy = (GRID - w) // 2, (GRID - h) // 2
    runs = []  # one horizontal run per row and gap
    for y in sorted({y for _, y in px}):
        xs = [x for x, yy in px if yy == y]
        start = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is None or x != prev + 1:
                runs.append('M%d %dh%dv1h-%dz' % (ox + start, oy + y, prev - start + 1, prev - start + 1))
                if x is not None:
                    start = x
            prev = x
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d">'
            '<rect width="%d" height="%d" rx="%d" fill="#%02x%02x%02x"/>'
            '<path shape-rendering="crispEdges" fill="#%02x%02x%02x" d="%s"/></svg>\n'
            % (GRID, GRID, GRID, GRID, RADIUS, *VOID, *AQUA, ''.join(runs)))


def raster(px, w, h, size, cell, ox, oy, rounded):
    """size x size pixels; every pixel of the face is cell x cell of them, the block starting at (ox, oy)."""
    im = Image.new('RGB', (size * SS, size * SS), AQUA)  # the rounded corners are cut out below by the mask
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, size * SS - 1, size * SS - 1), fill=VOID)
    for x, y in px:
        x0, y0 = (ox + x * cell) * SS, (oy + y * cell) * SS
        d.rectangle((x0, y0, x0 + cell * SS - 1, y0 + cell * SS - 1), fill=AQUA)
    mask = Image.new('L', (size * SS, size * SS), 0)
    r = RADIUS * size * SS // GRID if rounded else 0
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * SS - 1, size * SS - 1), radius=r, fill=255)
    im.putalpha(mask)
    out = im.resize((size, size), Image.BOX)
    if not rounded:
        out = out.convert('RGB')
    return out


def png(im):
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    return b.getvalue()


def ico(frames):
    """frames: [(size, png bytes)]; PNG-compressed frames are what every browser since 2008 reads."""
    head = struct.pack('<HHH', 0, 1, len(frames))
    off = 6 + 16 * len(frames)
    table = body = b''
    for size, data in frames:
        table += struct.pack('<BBBBHHII', size, size, 0, 0, 1, 32, len(data), off + len(body))
        body += data
    return head + table + body


def main(out):
    px, w, h = top_left(glyph_pixels(TEXT))
    assert w <= GRID - 4 and h <= GRID - 4, 'the glyphs do not fit the grid with a margin: %d x %d' % (w, h)
    files = {'favicon.svg': svg(px, w, h).encode()}
    ox, oy = (GRID - w) // 2, (GRID - h) // 2
    files['favicon.ico'] = ico([(s, png(raster(px, w, h, s, s // GRID, ox * s // GRID, oy * s // GRID, True)))
                                for s in (16, 32, 48)])
    cell = 12  # 11 x 11 pixels of the face is 132 of the 180; the margin is even all round
    files['apple-touch-icon.png'] = png(raster(px, w, h, 180, cell, (180 - w * cell) // 2, (180 - h * cell) // 2, False))
    for name, data in files.items():
        with open(os.path.join(out, name), 'wb') as f:
            f.write(data)
        print('%-22s %5d bytes' % (name, len(data)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT)
