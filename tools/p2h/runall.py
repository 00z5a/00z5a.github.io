#!/usr/bin/env python3
"""runall.py [slug ...] -- first-pass conversion of papers through the daemon, 5 at a time; logs to out/<slug>.log
   python3 runall.py            # all 12
   python3 runall.py fastmuon   # one"""
import sys, os, subprocess, time
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__))
ALL = ['tailplace', 'reentry', 'flashns', 'host', 'steptax', 'shuffletc', 'flashindex', 'flashdelta', 'fastmuon', 'bf16floor', 'packed-attn', 'gpu-remeasurement']
slugs = sys.argv[1:] or ALL
def run(s):
    t0 = time.time()
    spec = os.path.join(here, 'specs', s + '.json')
    cmd = ['python3', os.path.join(here, 'fp.py'), 'p2h.py', '../axv/%s.pdf' % s, '2612-' + s, '--out', 'out/' + s, '--debug']
    if os.path.exists(spec): cmd += ['--spec', 'specs/%s.json' % s]
    r = subprocess.run(cmd, cwd=here, capture_output=True, text=True)
    open(os.path.join(here, 'out', s + '.log'), 'w').write(r.stdout + r.stderr)
    last = (r.stdout.strip().splitlines() or ['(no output)'])[-1]
    return '%-18s %4.0fs  %s' % (s, time.time() - t0, last[:200])
os.makedirs(os.path.join(here, 'out'), exist_ok=True)
with ThreadPoolExecutor(5) as ex:
    for line in ex.map(run, slugs): print(line, flush=True)
