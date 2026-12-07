#!/usr/bin/env python3
"""ptext.py PDF A [B] -- plain text of PDF pages A..B (1-based), reading order, one '=== page N' header per page.  Run via fp.py (needs fitz)."""
import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz
doc = fitz.open(sys.argv[1]); a = int(sys.argv[2]); b = int(sys.argv[3]) if len(sys.argv) > 3 else a
for n in range(a, min(b, len(doc)) + 1):
    print('=== page %d (%.0fx%.0f pt)' % (n, doc[n - 1].rect.width, doc[n - 1].rect.height))
    print(doc[n - 1].get_text('text', sort=True))
