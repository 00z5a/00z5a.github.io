#!/usr/bin/env python3
"""heads.py [slug ...] -- write out/<slug>/stub.htm (the article head in the site's markup: title, authors, meta, abstract) and
out/<slug>/head.json for the alphaXiv-only papers, from the alphaXiv API metadata in ../axv/<slug>.json.
Run through the daemon:  python3 fp.py heads.py          (fitz is needed for the page count)
The meta line has the alphaXiv link only (no arXiv link) and 'N pages, F figures, T tables' from the PDF and the converted fragment."""
import sys, os, re, json, html
sys.path.append(__import__('site').getusersitepackages())
import fitz
HERE = os.path.dirname(os.path.abspath(__file__))
AXV = os.path.join(os.path.dirname(HERE), 'axv')
ALL = ['tailplace', 'reentry', 'flashns', 'host', 'steptax', 'shuffletc', 'flashindex', 'flashdelta', 'fastmuon', 'bf16floor', 'packed-attn', 'gpu-remeasurement']
esc = lambda t: html.escape(t, quote=False)

def authors(bib):
    m = re.search(r'author=\{(.*?)\}', bib, re.S)
    return [a.strip() for a in re.split(r'\s+and\s+', re.sub(r'\s+', ' ', m.group(1)))] if m else []

for slug in (sys.argv[1:] or ALL):
    d = json.load(open(os.path.join(AXV, slug + '.json')))
    n = len(fitz.open(os.path.join(AXV, slug + '.pdf')))
    out = os.path.join(HERE, 'out', slug); os.makedirs(out, exist_ok=True)
    nf = nt = None
    rp = os.path.join(out, '2612-%s.report.json' % slug)
    if os.path.exists(rp):
        r = json.load(open(rp)); nf, nt = r.get('figures'), r.get('tables')
    # tables as the reader of the page counts them: the converter's report misses tables that came in as pictures or without a caption
    # label it knows (bf16floor reported 0 for ten tables), so count the table floats of the final fragment when there is one
    fr = os.path.join(out, 'pf', '2612-%s.htm' % slug)
    if os.path.exists(fr):
        nt = len(re.findall(r'<figure[^>]*class="[^"]*\btbl\b', open(fr, encoding='utf-8').read())) or nt
    parts = ['%d pages' % n]
    if nf: parts.append('%d figure%s' % (nf, '' if nf == 1 else 's'))
    if nt: parts.append('%d table%s' % (nt, '' if nt == 1 else 's'))
    uid = d['universalId']
    meta = '<a href="https://www.alphaxiv.org/abs/%s" target="_blank" rel="noopener">alphaXiv %s</a> · %s' % (uid, uid, ', '.join(parts))
    abs_ = ''.join('<p>%s</p>' % esc(re.sub(r'\s+', ' ', p).strip()) for p in re.split(r'\n\s*\n', d['abstract'].strip()) if p.strip())
    stub = '<h1 tabindex="-1">%s</h1><p class="by">%s</p><p class="meta">%s</p><h2>Abstract</h2>%s' % (esc(re.sub(r'\s+', ' ', d['title']).strip()), esc(', '.join(authors(d['citationBibtex']))), meta, abs_)
    open(os.path.join(out, 'stub.htm'), 'w', encoding='utf-8').write(stub)
    json.dump(dict(slug=slug, id=uid, title=d['title'], authors=authors(d['citationBibtex']), pages=n, figures=nf, tables=nt,
                   firstPublicationDate=d['firstPublicationDate'], versionId=d['versionId']), open(os.path.join(out, 'head.json'), 'w'), indent=1, ensure_ascii=False)
    print('%-18s %s  %d pages  figs %s tabs %s' % (slug, uid, n, nf, nt))
