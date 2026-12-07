#!/usr/bin/env python3
"""fragtext.py OUTDIR ID [FROM TO] -- the converted fragment as numbered plain-text blocks (headings, paragraphs, figure/table/equation markers).
Useful to line the fragment up against `ptext.py` output.  Stdlib only:  python3 -I fragtext.py out/<slug> 2612-<slug> 1 80"""
import sys, os, re, html
from html.parser import HTMLParser
BLOCK = {'h2', 'h3', 'h4', 'p', 'li', 'figcaption', 'tr', 'figure', 'table', 'ol', 'ul', 'div', 'pre', 'article'}
class P(HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=True); s.out = []; s.buf = []; s.tag = 'p'; s.intbl = 0; s.cells = 0
    def flush(s, label=None):
        t = re.sub(r'\s+', ' ', ''.join(s.buf)).strip(); s.buf = []
        if t: s.out.append('[%s] %s' % (label or s.tag, t))
    def handle_starttag(s, tag, a):
        a = dict(a)
        if tag in ('h2', 'h3', 'h4', 'figcaption', 'li', 'p'):
            s.flush(); s.tag = tag
        elif tag == 'table': s.flush(); s.intbl += 1; s.out.append('[table]')
        elif tag == 'tr': s.flush('row'); s.cells = 0
        elif tag in ('td', 'th'):
            if s.cells: s.buf.append(' | ')
            s.cells += 1
        elif tag == 'br': s.buf.append(' ')
        elif tag == 'i' and 'pf' in (a.get('class') or '').split():
            m = re.search(r'url\(([^)]+)\)', a.get('style') or ''); ar = re.search(r'aspect-ratio:\s*([\d./ ]+)', a.get('style') or '')
            s.flush(); s.out.append('[IMG %s aspect %s]' % (m.group(1) if m else '?', ar.group(1).strip() if ar else '?'))
        elif tag == 'img': s.flush(); s.out.append('[IMG %s]' % a.get('src'))
        elif tag == 'span' and 'eqn' in (a.get('class') or '').split(): s.buf.append(' (eq-number ')
        elif tag == 'div' and 'eq' in (a.get('class') or '').split(): s.flush(); s.out.append('[equation]')
        elif tag in BLOCK: s.flush()
    def handle_endtag(s, tag):
        if tag == 'table': s.flush('row'); s.intbl -= 1; s.out.append('[/table]')
        elif tag == 'tr': s.flush('row')
        elif tag == 'span': pass
        elif tag in BLOCK or tag in ('h2', 'h3', 'h4'): s.flush(); s.tag = 'p'
    def handle_data(s, d): s.buf.append(d)
p = P(); p.feed(open(os.path.join(sys.argv[1], 'pf', sys.argv[2] + '.htm'), encoding='utf-8').read()); p.flush()
a = int(sys.argv[3]) if len(sys.argv) > 3 else 1; b = int(sys.argv[4]) if len(sys.argv) > 4 else len(p.out)
print('# %d blocks' % len(p.out))
for i, l in enumerate(p.out, 1):
    if a <= i <= b: print('#%d %s' % (i, l))
