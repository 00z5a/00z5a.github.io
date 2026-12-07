#!/usr/bin/env python3
"""joins.py OUTDIR ID [N=12] -- list paragraphs that start with a lower-case letter, with the end of the element before them"""
import sys, re
h = open('%s/pf/%s.htm' % (sys.argv[1], sys.argv[2]), encoding='utf8').read()
n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
els = re.findall(r'<(p|h2|h3|h4|li|figure|div|ol|ul|pre)\b[^>]*>(.*?)</\1>', h, re.S)
tx = lambda s: re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', s)).strip()
k = 0
for i, (t, b) in enumerate(els):
    s = tx(b)
    if t == 'p' and len(s) > 40 and s[0].islower() and not re.match(r'^[a-z]\)\s', s):
        pt, pb = els[i - 1]
        print('PREV <%s> ...%s' % (pt, tx(pb)[-80:])); print('THIS <p>  %s...' % s[:90]); print()
        k += 1
        if k >= n: break
