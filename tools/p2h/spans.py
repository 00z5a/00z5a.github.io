"""spans.py PDF PAGE(1-based) NEEDLE -- print raw spans (x0 x1 gap font size oy flags text) of every MuPDF line whose text contains NEEDLE"""
import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz
pdf, pno, needle = sys.argv[1], int(sys.argv[2]) - 1, sys.argv[3]
doc = fitz.open(pdf); page = doc[pno]
d = page.get_text('dict', flags=fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE)
for bi, b in enumerate(d['blocks']):
    if b['type'] != 0: continue
    for li, l in enumerate(b['lines']):
        t = ''.join(s['text'] for s in l['spans'])
        if needle in t:
            print('--- block %d line %d  bbox %s' % (bi, li, [round(v, 1) for v in l['bbox']]))
            prev = None
            for s in l['spans']:
                gap = '' if prev is None else '%.2f' % (s['bbox'][0] - prev['bbox'][2])
                print('  x%.1f-%.1f gap=%-6s %-18s sz%.1f oy%.1f fl%d %r' % (s['bbox'][0], s['bbox'][2], gap, s['font'][:18], s['size'], s['origin'][1], s['flags'], s['text']))
                prev = s
