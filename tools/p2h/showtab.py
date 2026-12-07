#!/usr/bin/env python3
"""showtab.py OUTDIR ID N [maxrows] -- print table N of a converted paper as pipe-separated rows"""
import sys, re
h = open('%s/pf/%s.htm' % (sys.argv[1], sys.argv[2]), encoding='utf8').read()
n = sys.argv[3]; mx = int(sys.argv[4]) if len(sys.argv) > 4 else 60
for m in re.finditer(r'<figure class="tbl"><figcaption>(.*?)</figcaption>(.*?)</figure>', h, re.S):
    cap = re.sub(r'<[^>]+>', '', m.group(1))
    if not cap.startswith('Table %s:' % n): continue
    print(cap[:150])
    body = m.group(2)
    if '<table' not in body: print('  [no <table>: %s]' % body[:120]); break
    for k, r in enumerate(re.findall(r'<tr>(.*?)</tr>', body, re.S)):
        if k >= mx: print('  ...'); break
        cells = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, re.S)
        print('  | ' + ' | '.join(re.sub(r'<[^>]+>', '', c)[:40] for c in cells))
    break
