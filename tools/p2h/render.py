#!/usr/bin/env python3
"""render.py PDF PAGE(1-based) X0 Y0 X1 Y1 OUT.png [SCALE=3]  -- render a clip of a PDF page (pt coordinates) to PNG.
Run through the daemon:  python3 fp.py render.py ../axv/x.pdf 11 40 380 450 470 out/zoom.png 3
Use X0 Y0 X1 Y1 = 0 0 0 0 for the whole page."""
import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz

pdf, pg = sys.argv[1], int(sys.argv[2])
x0, y0, x1, y1 = [float(v) for v in sys.argv[3:7]]
out = sys.argv[7]
sc = float(sys.argv[8]) if len(sys.argv) > 8 else 3.0
doc = fitz.open(pdf)
page = doc[pg - 1]
clip = page.rect if (x1 <= x0 or y1 <= y0) else fitz.Rect(x0, y0, x1, y1) & page.rect
pix = page.get_pixmap(matrix=fitz.Matrix(sc, sc), clip=clip, alpha=False)
pix.save(out)
print('wrote', out, pix.width, pix.height)
