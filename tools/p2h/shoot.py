#!/usr/bin/env python3
"""shoot.py URL OUTPREFIX WIDTH [SLICE_H] [DSF] [SETTLE_MS] [MOBILE]  -- run node shoot.mjs (use via fp.py so it gets normal priority)"""
import subprocess, sys, os
here = os.path.dirname(os.path.abspath(__file__))
r = subprocess.run(['node', os.path.join(here, 'shoot.mjs')] + sys.argv[1:], capture_output=True, text=True)
sys.stdout.write(r.stdout); sys.stderr.write(r.stderr)
sys.exit(r.returncode)
