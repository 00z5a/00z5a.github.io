#!/usr/bin/env python3
"""preview.py OUTDIR ID [--stub FILE] [--w 1000]

Writes OUTDIR/preview.html: the site's own stylesheet + the real DOM nesting (#post > #ptext > article[data-full])
holding the stub head (OUTDIR/stub.htm, or a bare <h1> if there is none) and the fragment OUTDIR/pf/ID.htm.
No fitz needed:  python3 -I preview.py out/fm 2612-fastmuon
View it at   http://localhost:8792/p2h/<OUTDIR>/preview.html   (any static server rooted at the work root, here on port 8792)
or screenshot it with   node shoot.mjs URL OUTPREFIX WIDTH   (see README.md)."""
import os, re, sys, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SCRATCH = os.path.dirname(HERE)
SITE = os.path.join(SCRATCH, 'site-src', 'index.html')

ap = argparse.ArgumentParser()
ap.add_argument('outdir'); ap.add_argument('id')
ap.add_argument('--stub'); ap.add_argument('--lang', default='en')
a = ap.parse_args()
out = os.path.abspath(a.outdir)
rel = os.path.relpath(out, SCRATCH)

site = open(SITE, encoding='utf-8').read()
css = site[site.index('<style>') + 7: site.index('</style>')]
# fonts and images in the stylesheet are relative to the site root
def fix_url(m):
    u = m.group(2)
    if u.startswith(('data:', 'http:', 'https:', '/', '#')): return m.group(0)
    return 'url(%s/site-src/%s%s)' % (m.group(1), u, m.group(3))
css = re.sub(r'url\((["\']?)([^)"\']+)(["\']?)\)', lambda m: fix_url(m) if not m.group(2).startswith('data:') else m.group(0), css)
# the real page scrolls inside the fixed #post; for screenshots let the document scroll instead
css += '''
html.post #post{position:static;inset:auto;overflow:visible;opacity:1;transition:none}
html,body{height:auto;overflow:visible}
'''
try:
    frag = open(os.path.join(out, 'pf', a.id + '.htm'), encoding='utf-8').read()
except FileNotFoundError:
    sys.exit('no fragment: ' + os.path.join(out, 'pf', a.id + '.htm'))
stubp = a.stub or os.path.join(out, 'stub.htm')
stub = open(stubp, encoding='utf-8').read() if os.path.exists(stubp) else '<h1 tabindex="-1">%s</h1>' % a.id

# the same extra script the site runs after inserting a fragment (mobile fit), when it exists
fitjs = os.path.join(HERE, 'fit.js')
fit = open(fitjs, encoding='utf-8').read() if os.path.exists(fitjs) else ''

doc = '''<!DOCTYPE html>
<html lang="%(lang)s" class="post"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>preview %(id)s</title>
<base href="/%(rel)s/">
<style>%(css)s</style></head>
<body><div id="post"><main id="ptext"><article id="a-%(id)s" lang="%(lang)s" data-full="pf/%(id)s.htm">%(stub)s%(frag)s</article></main></div>
<script>%(fit)s</script></body></html>
''' % dict(lang=a.lang, id=a.id, rel=rel, css=css, stub=stub, frag=frag, fit=fit)
open(os.path.join(out, 'preview.html'), 'w', encoding='utf-8').write(doc)
print('wrote', os.path.join(out, 'preview.html'), len(doc), 'bytes ->', 'http://localhost:8792/%s/preview.html' % rel)
