#!/usr/bin/env python3
"""assemble.py [--dry] -- put the 12 alphaXiv-only papers into site-src (idempotent; run again whenever a fragment or head changes).

  * index.html: drops the alphaXiv link after arXiv papers (rows + article meta), adds the 12 papers (rows at the top of the list, the
    first 4 rows are visible, the rest sit under 'more'; article shells with the stub head, ROUTES research/12..), the no-JS note variant for alphaXiv-only papers
  * pf/: copies out/<slug>/pf/2612-<slug>.htm and its webp assets (stale 2612-<slug>* files removed first); the copied fragment is
    post-processed by finish_fragment(): URLs become links (except UNLINKED), '..' after run-in headings, ?v=<hash> on bitmap URLs
  * research/N/index.html: share-card stubs (template = research/11), card = img/card-2612-<slug>.jpg when it exists
  --no-pf       leave site-src/pf as it is (do not re-copy fragments from out/)
  ABSTRACT_ONLY=slug,slug  (environment) those papers get data-full="" and no fragment: an abstract-only article until refined
  KEEP_PF=slug,slug        (environment) those papers keep the fragment and assets already in site-src/pf (e.g. a converter run is in flight)
  WAIT=300                 (environment) wait up to that many seconds per paper for an unstable source
  Always ends by proving every pf/ reference of every shipped fragment exists (exit 1 otherwise): out/ is written by running converters,
  so copying it mid-run yields a fragment without its images.
No fitz needed:  python3 -I assemble.py
"""
import os, re, sys, json, html, glob, shutil, time, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), 'site-src')
DRY = '--dry' in sys.argv
NOPF = '--no-pf' in sys.argv
WAIT = int(os.environ.get('WAIT', '0'))          # seconds to wait for a converter that is mid-run
ABS = set(x for x in os.environ.get('ABSTRACT_ONLY', '').split(',') if x)
KEEP = set(x for x in os.environ.get('KEEP_PF', '').split(',') if x)
ORDER = json.load(open(os.path.join(HERE, 'out', 'order.json')))          # ascending alphaXiv publication order
FIRST_N = 12                                                              # research/12 ...
esc = lambda t: html.escape(t, quote=False)


def tidy_alt(a):
    """card.json alt texts were cut at ~300 characters ('...'): end at the last full sentence, else at a word boundary"""
    a = a.strip()
    if not a.endswith('\u2026'): return a
    a = a[:-1].rstrip()
    k = a.rfind('. ')
    if k >= 120: return a[:k + 1]
    return a[:a.rfind(' ')].rstrip(',;:') + '\u2026'

escq = lambda t: html.escape(t, quote=True)

# URLs printed in the new papers' reference lists that do not resolve (checked 2026-12-07: 404): shown as plain text, not as links
UNLINKED = {
    'https://docs.flashinfer.ai/api/kda_backward.html',
    'https://github.com/0z5a/FlashNS/tree/37ced2805131fcfaba6f7f89f8b0b1d17e5cef28/research/c36-potential-proof',
    'https://github.com/0z5a/FlashNS/tree/main/research/ethier-3d',
}
URL_RE = re.compile(r'https?://[^\s<>"\']+')


def _split_url(u):
    """a reference list puts sentence punctuation right after a URL: that is not part of the link"""
    tail = ''
    while u and (u[-1] in '.,;:!?' or (u[-1] == ')' and u.count(')') > u.count('(')) or (u[-1] == ']' and u.count(']') > u.count('['))):
        tail = u[-1] + tail
        u = u[:-1]
    return u, tail


def linkify(t):
    """plain-text URLs outside tags and outside <a> become links, in the old papers' markup; returns (html, number of links)"""
    out, depth, n = [], 0, [0]
    for tok in re.split(r'(<[^>]*>)', t):
        if tok.startswith('<'):
            if re.match(r'<a[\s>]', tok, re.I): depth += 1
            elif re.match(r'</a\s*>', tok, re.I): depth = max(0, depth - 1)
            out.append(tok)
            continue
        if depth:
            out.append(tok)
            continue

        def rep(m):
            u, tail = _split_url(m.group(0))
            assert '&' not in u, u
            if u in UNLINKED: return m.group(0)
            n[0] += 1
            return '<a href="%s" target="_blank" rel="noopener">%s</a>%s' % (u, u, tail)
        out.append(URL_RE.sub(rep, tok))
    return ''.join(out), n[0]


def finish_fragment(slug, t, pfdir):
    """post-processing of a converter fragment on its way into site-src/pf (the sources in out/ stay untouched):
    run-in headings that end in '..' lose the extra period; URLs become links; every bitmap URL gets ?v=<content hash> so that a
    browser that cached an earlier bitmap of the same name never pairs it with the new markup. Returns (html, stats)."""
    t, dots = re.subn(r'(<p><i>[^<]*?[^.<])\.\.(</i>)', r'\1.\2', t)
    t, links = linkify(t)

    def rep(m):
        f = os.path.join(pfdir, m.group(1))
        return '%s?v=%s' % (m.group(0), hashlib.sha1(open(f, 'rb').read()).hexdigest()[:8]) if os.path.exists(f) else m.group(0)
    t, imgs = re.subn(r'pf/(2612-%s-[A-Za-z0-9]+\.webp)(?![?\w.-])' % re.escape(slug), rep, t)
    return t, {'dots': dots, 'links': links, 'imgs': imgs}


def rd(p): return open(os.path.join(SITE, p), encoding='utf-8', newline='').read()
def wr(p, t):
    if DRY: return
    os.makedirs(os.path.dirname(os.path.join(SITE, p)), exist_ok=True)
    open(os.path.join(SITE, p), 'w', encoding='utf-8', newline='').write(t)


heads = {}
for s in ORDER:
    h = json.load(open(os.path.join(HERE, 'out', s, 'head.json')))
    h['stub'] = open(os.path.join(HERE, 'out', s, 'stub.htm'), encoding='utf-8').read()
    heads[s] = h

idx = rd('index.html')

# ---- 1. no alphaXiv link after arXiv papers
n0 = idx.count('>alphaXiv</a>')
idx = re.sub(r' · <a href="https://www\.alphaxiv\.org/abs/\d{4}\.\d{5}" target="_blank" rel="noopener">alphaXiv</a>', '', idx)     # article meta
idx = re.sub(r'<a href="https://www\.alphaxiv\.org/abs/\d{4}\.\d{5}" target="_blank" rel="noopener">alphaXiv</a>', '', idx)         # rows
print('alphaXiv links removed from arXiv papers: %d (left: %d)' % (n0 - idx.count('>alphaXiv</a>'), idx.count('>alphaXiv</a>')))

# ---- 2. drop earlier insertions (idempotence)
ids = ['p2612-' + s for s in ORDER]
lines = idx.split('\n'); keep = []
for ln in lines:
    if any(('href="#%s"' % i in ln and ln.lstrip().startswith('<li')) or ln.lstrip().startswith('<a class="at" id="%s"' % i) for i in ids):
        continue
    keep.append(ln)
idx = '\n'.join(keep)
idx = re.sub(r"(?:,\s*)?'research/(?:1[2-9]|[2-9]\d)':'p2612-[a-z0-9-]+'", '', idx)      # slugs contain digits (bf16floor): a narrower class leaves duplicates behind

# ---- 3. rows: the new papers lead (they are the newest work), FlashM2L follows the two newest; the first VISIBLE rows show on the
#         home page, every other row is hidden and only listed under 'more'
VISIBLE = 4
TOP = ['p2612-fastmuon', 'p2612-flashns',            # the two the user asked for by name
       'p2612-tailplace', 'p2612-reentry',           # then newest first (alphaXiv date; same day: later listing first)
       'p2612-05388',                                # FlashM2L (arXiv, 3 Dec): the existing first row
       'p2612-host', 'p2612-steptax', 'p2612-shuffletc', 'p2612-flashindex', 'p2612-flashdelta', 'p2612-bf16floor',
       'p2612-packed-attn', 'p2612-gpu-remeasurement']
assert sorted(i for i in TOP if i != 'p2612-05388') == sorted(ids), 'TOP must name every new paper exactly once'
new_rows = {}
for s in ORDER:
    h = heads[s]
    new_rows['p2612-' + s] = ('        <li><p lang="en"><a class="pt" href="#p2612-%s">%s</a></p><p class="m au"><span data-t="au1">First author</span></p>'
                              '<p class="m"><a href="https://www.alphaxiv.org/abs/%s" target="_blank" rel="noopener">alphaXiv %s</a></p></li>'
                              % (s, esc(re.sub(r'\s+', ' ', h['title']).strip()), h['id'], h['id']))
u0 = idx.index('<ul class="pap">', idx.index('id="papers"'))
u0 = idx.index('\n', u0) + 1
u1 = idx.index('      </ul>', u0)
old_rows = [re.sub(r'^(\s*)<li class="x" hidden>', r'\1<li>', r) for r in idx[u0:u1].rstrip('\n').split('\n')]
assert old_rows and all(r.lstrip().startswith('<li') and r.rstrip().endswith('</li>') for r in old_rows), 'unexpected paper list markup'
by_id = {}
for r in old_rows:
    by_id[re.search(r'href="#(p26\d\d-\d{5})"', r).group(1)] = r
assert 'p2612-05388' in by_id and len(by_id) == len(old_rows)
by_id.update(new_rows)
final = [by_id[i] for i in TOP] + [r for r in old_rows if re.search(r'href="#(p26\d\d-\d{5})"', r).group(1) not in TOP]
final = [r if k < VISIBLE else r.replace('<li>', '<li class="x" hidden>', 1) for k, r in enumerate(final)]
idx = idx[:u0] + '\n'.join(final) + '\n' + idx[u1:]
print('paper rows: %d (%d visible on the home page)' % (len(final), VISIBLE))

# ---- 4. article shells (after the last paper article)
arts = []
for s in ORDER:
    h = heads[s]
    stub = h['stub']
    if s in ABS:      # no full text yet (data-full="" keeps the paper look and fetches nothing): the figure and table counts would describe a page that is not there
        stub = re.sub(r'(<p class="meta">.*?\d+ pages?)(?:, \d+ figures?)?(?:, \d+ tables?)?(</p>)', r'\1\2', stub, flags=re.S)
    arts.append('    <a class="at" id="p2612-%s" href="#papers">/0z5a</a><article id="a-p2612-%s" lang="en"%s data-ax hidden>%s</article>' % (s, s, ' data-full=""' if s in ABS else ' data-full="pf/2612-%s.htm"' % s, stub))
m = list(re.finditer(r'\n    <a class="at" id="p26\d\d-\d{5}" href="#papers">/0z5a</a><article id="a-p26\d\d-\d{5}"[^\n]*</article>(?=\n)', idx))
assert m, 'cannot find the paper articles'
idx = idx[:m[-1].end()] + '\n' + '\n'.join(arts) + idx[m[-1].end():]

# ---- 5. routes
route_txt = ','.join("'research/%d':'p2612-%s'" % (FIRST_N + i, s) for i, s in enumerate(ORDER))
old = "'research/11':'p2612-05388',"
assert idx.count(old) == 1
idx = idx.replace(old, old + '\n  ' + route_txt + ',')

# ---- 6. no-JS note for alphaXiv-only papers
note = 'html:not(.js) #ptext article[data-full]::after{content:"The full text is on arXiv, at the link above."'
assert idx.count(note) == 1
rule_end = idx.index('}', idx.index(note)) + 1
ax_rule = '\nhtml:not(.js) #ptext article[data-full][data-ax]::after{content:"The full text is on alphaXiv, at the link above."}'
idx = re.sub(r'\nhtml:not\(\.js\) #ptext article\[data-full\]\[data-ax\]::after\{[^}]*\}', '', idx)
rule_end = idx.index('}', idx.index(note)) + 1
idx = idx[:rule_end] + ax_rule + idx[rule_end:]
wr('index.html', idx)

# ---- 7. fragments + assets
pf = os.path.join(SITE, 'pf')
unstable = []
for s in ORDER:
    src = os.path.join(HERE, 'out', s, 'pf')
    if s in ABS or NOPF or s in KEEP:
        if s in ABS:
            for f in glob.glob(os.path.join(pf, '2612-%s.htm' % s)) + glob.glob(os.path.join(pf, '2612-%s-*' % s)):
                if not DRY: os.remove(f)
        print('%-18s %s' % (s, 'abstract only (no fragment)' if s in ABS else 'kept as is (--no-pf / KEEP_PF)'))
        continue
    # the source is written by a converter that may be running right now: take it only when its fragment finds all its images
    # and nothing in it changed for a while; otherwise leave the copy that is already in site-src/pf alone
    def source_ok():
        fr = os.path.join(src, '2612-%s.htm' % s)
        if not os.path.exists(fr): return False
        refs = set(re.findall(r'pf/(2612-%s-[A-Za-z0-9]+\.webp)' % re.escape(s), open(fr, encoding='utf-8').read()))
        if any(not os.path.exists(os.path.join(src, r)) for r in refs): return False
        newest = max(os.path.getmtime(os.path.join(src, f)) for f in os.listdir(src))
        return time.time() - newest > 45
    waited = 0
    while not source_ok() and waited < WAIT:
        time.sleep(10); waited += 10
    if not source_ok():
        print('%-18s SOURCE NOT STABLE (converter mid-run?): site-src/pf copy kept' % s)
        unstable.append(s)
        continue
    for f in glob.glob(os.path.join(pf, '2612-%s.htm' % s)) + glob.glob(os.path.join(pf, '2612-%s-*' % s)):
        if not DRY: os.remove(f)
    files = [f for f in os.listdir(src) if f == '2612-%s.htm' % s or (f.startswith('2612-%s-' % s) and f.endswith('.webp'))]
    for f in files:
        if not DRY: shutil.copy2(os.path.join(src, f), os.path.join(pf, f))
    tot = sum(os.path.getsize(os.path.join(src, f)) for f in files)
    fin = ''
    if not DRY:
        fp = os.path.join(pf, '2612-%s.htm' % s)
        txt, st = finish_fragment(s, open(fp, encoding='utf-8', newline='').read(), pf)
        open(fp, 'w', encoding='utf-8', newline='').write(txt)
        fin = '  links %d, image versions %d, dots fixed %d' % (st['links'], st['imgs'], st['dots'])
    print('%-18s %3d files %7d KB  (fragment %d KB)%s' % (s, len(files), tot // 1024, os.path.getsize(os.path.join(src, '2612-%s.htm' % s)) // 1024, fin))

# ---- 7b. every shipped fragment must find all its images
bad = 0
for s in ORDER:
    if s in ABS: continue
    f = os.path.join(pf, '2612-%s.htm' % s)
    if not os.path.exists(f):
        print('MISSING fragment for', s); bad += 1; continue
    refs = set(re.findall(r'pf/(2612-%s-[A-Za-z0-9]+\.webp)' % re.escape(s), open(f, encoding='utf-8').read()))
    miss = sorted(r for r in refs if not os.path.exists(os.path.join(pf, r)))
    if miss and not DRY:
        print('INCONSISTENT %s: %d of %d images missing, e.g. %s' % (s, len(miss), len(refs), miss[:3])); bad += 1
if bad:
    print('assemble: %d paper(s) with a broken fragment: fix before shipping' % bad)
if unstable:
    print('assemble: %d paper(s) NOT updated because their converter output was still changing: %s -- run again (WAIT=300) before shipping' % (len(unstable), ', '.join(unstable)))

# ---- 8. share-card stubs
tpl = rd('research/11/index.html')
T_TITLE = 'FlashM2L: A Parity-Ordered FP64 Tensor-Core Multipole-to-Local Operator That Runs the Black-Box FMM Above the FP64 Vector Peak'
T_AU = 'Dezhen Lu, Runguo Li, Zixiang Ni, Yuchen Tang, Jiaxing Yang, Jiarui Guo · arXiv 2612.05388'
for i, s in enumerate(ORDER):
    n = FIRST_N + i; h = heads[s]
    t = tpl
    title = re.sub(r'\s+', ' ', h['title']).strip()
    desc = '%s · alphaXiv %s' % (', '.join(h['authors']), h['id'])
    assert t.count(T_TITLE) == 2 and t.count(T_AU) == 3
    t = t.replace(T_TITLE, escq(title)).replace(T_AU, escq(desc))
    t = t.replace('https://dezhen.lu/research/11/', 'https://dezhen.lu/research/%d/' % n).replace('/#p2612-05388', '/#p2612-%s' % s)
    card = 'img/card-2612-%s.jpg' % s
    cj = os.path.join(HERE, 'out', s, 'card.json')
    if os.path.exists(os.path.join(SITE, card)):
        t = t.replace('card-2612-05388.jpg', 'card-2612-%s.jpg' % s)
        alt = tidy_alt(json.load(open(cj))['alt']) if os.path.exists(cj) else "The paper's title and authors with its alphaXiv number."
        t = re.sub(r'(<meta (?:property="og:image:alt"|name="twitter:image:alt") content=")[^"]*(")', lambda m_: m_.group(1) + escq(alt) + m_.group(2), t)
    else:
        t = re.sub(r'<meta (?:property="og:image[^"]*"|name="twitter:image(?::alt)?") content="[^"]*">\n', '', t)
        t = t.replace('content="summary_large_image"', 'content="summary"')
    assert '05388' not in t and '/research/11/' not in t, s
    wr('research/%d/index.html' % n, t)
    print('research/%d  %-18s card %s' % (n, s, 'yes' if os.path.exists(os.path.join(SITE, card)) else 'no'))
print('done' + (' (dry run)' if DRY else ''))
sys.exit(1 if bad or unstable else 0)
