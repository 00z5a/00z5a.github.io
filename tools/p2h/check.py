#!/usr/bin/env python3
"""check.py OUTDIR ID SLUG [--json]   -- objective checks of a converted paper fragment (stdlib only, runs in seconds)

  python3 -I check.py out/fm 2612-fastmuon fastmuon

Reads  OUTDIR/pf/ID.htm (+ assets next to it), ../axv/SLUG.ft.json (alphaXiv full text), ../axv/SLUG.json (metadata).
Prints a report; exit code 1 when any FAIL.  WARN items need a human look at the screenshots, they are not automatically wrong.
Checks: tag whitelist + balance, attribute whitelist, assets exist + size budget, U+FFFD / private-use leaks / control chars,
word-4-gram fidelity against the alphaXiv text in both directions (per-page recall shows dropped content), float/equation/reference
counts vs captions in the source text, stray tiny paragraphs, paragraph joins that look broken, repeated text, table wrappers,
heading numbering sequence, mobile-safety of markup (no unwrapped table, no nowrap, images with aspect-ratio).
"""
import sys, os, re, json, html, unicodedata
from html.parser import HTMLParser
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
AXV = os.path.join(HERE, '..', 'axv')

ALLOWED = {'h2', 'h3', 'h4', 'p', 'i', 'b', 'strong', 'em', 'code', 'sup', 'sub', 'u', 'span', 'br', 'ul', 'ol', 'li', 'figure',
           'figcaption', 'img', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'caption', 'colgroup', 'col', 'div', 'pre', 'a',
           'math', 'mi', 'mo', 'mn', 'mrow', 'msub', 'msup', 'msubsup', 'mfrac', 'msqrt', 'mtext', 'mspace', 'mover', 'munder', 'munderover', 'mtable', 'mtr', 'mtd', 'mstyle'}
VOID = {'br', 'img', 'col'}
ALLOWED_ATTR = {'class', 'style', 'src', 'width', 'height', 'loading', 'alt', 'href', 'target', 'rel', 'colspan', 'rowspan', 'value', 'display',
                'title', 'lang', 'scope', 'align', 'decoding', 'mathvariant', 'stretchy', 'fence', 'separator', 'columnalign'}
ALLOWED_CLASS = {'pn', 'sc', 'eq', 'eqn', 'pf', 'tbl', 'tw', 'alg', 'refs', 'lbl', 'fn', 'num', 'l', 'r', 'c', 'ph'}
STYLE_OK = re.compile(r'^(?:\s*(?:aspect-ratio:[\d./]+|flex:none|flex:0 1 auto|min-width:[\d.]+(?:em|px)|width:[\d.]+(?:em|%)|height:(?:auto|[\d.]+(?:em|%))|max-width:(?:none|[\d.]+(?:em|%))|margin:[0-9. a-z%-]+|display:(?:inline-block|block)|'
                      r'vertical-align:-?[\d.]+em|list-style:none|padding-left:0|-webkit-mask-image:url\([\w./-]+\)|mask-image:url\([\w./-]+\)|'
                      r'text-align:(?:left|right|center)|font-style:italic|font-weight:\d+)\s*;?)+\s*$')

class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []; self.errs = []; self.tags = Counter(); self.text = []; self.imgs = []; self.attrs = []
        self.paras = []; self._p = None; self.heads = []; self._h = None; self.caps = []; self._cap = None
        self.tw_depth = 0; self.in_tw = []; self.tables_outside = 0; self.figs = Counter(); self.fig_stack = []
        self.refs = 0; self.eq = 0; self.ref_ol = 0; self.cells = 0
    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        if tag not in ALLOWED: self.errs.append('tag <%s> not allowed' % tag)
        d = dict(attrs)
        for k, v in attrs:
            if k not in ALLOWED_ATTR: self.errs.append('attribute %s on <%s>' % (k, tag))
            if k.startswith('on'): self.errs.append('event handler %s' % k)
            if k == 'style' and v and not STYLE_OK.match(v): self.errs.append('style not in whitelist: %s' % v[:90])
            if k == 'class' and v:
                for c in v.split():
                    if c not in ALLOWED_CLASS: self.errs.append('class %s not known to the site css' % c)
            if k in ('src', 'href') and v and not re.match(r'^(pf/[\w.-]+|https?://[^\s"<>]+|#[\w-]+)$', v): self.errs.append('url %s' % v[:80])
        if tag == 'img': self.imgs.append(d)
        if tag not in VOID: self.stack.append((tag, d))
        cls = (d.get('class') or '').split()
        if tag == 'div' and 'tw' in cls: self.tw_depth += 1
        if tag == 'table' and not self.tw_depth: self.tables_outside += 1
        if tag == 'table': self.fig_stack and None
        if tag in ('p',) and 'eq' in cls: self.eq += 1
        if tag == 'div' and 'eq' in cls: self.eq += 1
        if tag == 'ol' and 'refs' in cls: self.ref_ol += 1
        if tag == 'li' and any(t == 'ol' and 'refs' in (dd.get('class') or '') for t, dd in self.stack[:-1]): self.refs += 1
        if tag == 'figure': self.figs['tbl' if 'tbl' in cls else ('alg' if 'alg' in cls else 'fig')] += 1
        if tag in ('td', 'th'): self.cells += 1
        if tag in ('p', 'li', 'h2', 'h3', 'h4', 'figcaption'):
            self._p = [tag, []]
        if tag in ('h2', 'h3', 'h4'): self._h = [tag, []]
        if tag == 'figcaption': self._cap = []
        if tag == 'span' and 'eqn' in cls: pass
        if tag == 'img' and not d.get('alt') and False: pass
        if tag == 'i' and 'pf' in cls: self.text.append(' ￼ ')
    def handle_endtag(self, tag):
        if tag in VOID: return
        if not self.stack: self.errs.append('stray </%s>' % tag); return
        t, d = self.stack.pop()
        if t != tag:
            self.errs.append('mismatch <%s> closed by </%s>' % (t, tag))
            # recover: pop until match
            while self.stack and t != tag:
                t, d = self.stack.pop()
        cls = (d.get('class') or '').split()
        if tag == 'div' and 'tw' in cls: self.tw_depth -= 1
        if tag in ('p', 'li', 'h2', 'h3', 'h4', 'figcaption') and self._p is not None:
            txt = ''.join(self._p[1]).strip()
            self.paras.append((tag, txt, 'eq' in cls))
            self._p = None
        if tag in ('h2', 'h3', 'h4') and self._h is not None:
            self.heads.append((tag, ''.join(self._h[1]).strip())); self._h = None
        if tag == 'figcaption' and self._cap is not None:
            self.caps.append(''.join(self._cap).strip()); self._cap = None
    def handle_data(self, data):
        self.text.append(data)
        if self._p is not None: self._p[1].append(data)
        if self._h is not None: self._h[1].append(data)
        if self._cap is not None: self._cap.append(data)

def toks(s):
    s = unicodedata.normalize('NFKC', s).lower().replace('−', '-').replace('’', "'")
    return re.findall(r"[a-z0-9À-ɏͰ-Ͽ]+(?:'[a-z]+)?", s)

def shingles(t, n=4):
    return Counter(tuple(t[i:i + n]) for i in range(len(t) - n + 1))

def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    outdir, pid, slug = a[0], a[1], a[2]
    as_json = '--json' in sys.argv
    fail = []; warn = []; info = []
    fn = os.path.join(outdir, 'pf', pid + '.htm')
    if not os.path.exists(fn):
        print('FAIL: %s missing' % fn); sys.exit(1)
    raw = open(fn, encoding='utf-8').read()
    size = len(raw.encode('utf-8'))
    pr = P(); pr.feed(raw); pr.close()
    if pr.stack: fail.append('unclosed tags: %s' % [t for t, _ in pr.stack][:6])
    for e in sorted(set(pr.errs))[:20]: fail.append(e)
    if pr.tables_outside: fail.append('%d <table> outside div.tw (mobile overflow)' % pr.tables_outside)
    # assets
    pfdir = os.path.join(outdir, 'pf')
    used = set(re.findall(r'pf/([\w.-]+\.webp)', raw))
    tot = 0
    for u in sorted(used):
        p = os.path.join(pfdir, u)
        if not os.path.exists(p): fail.append('asset missing: %s' % u)
        else: tot += os.path.getsize(p)
    present = {f for f in os.listdir(pfdir) if f.startswith(pid + '-') and f.endswith('.webp')}
    for u in sorted(present - used): warn.append('unused asset (will be shipped): %s' % u)
    if tot > 3_000_000: fail.append('assets %.2f MB > 3 MB' % (tot / 1e6))
    elif tot > 1_600_000: warn.append('assets %.2f MB (old pages: up to 1.35 MB)' % (tot / 1e6))
    if size > 450_000: fail.append('fragment %d KB > 450 KB' % (size // 1024))
    elif size > 300_000: warn.append('fragment %d KB (old pages: 73-273 KB)' % (size // 1024))
    for im in pr.imgs:
        if not (im.get('width') and im.get('height')) and 'aspect-ratio' not in (im.get('style') or ''): fail.append('img without width/height/aspect-ratio: %s' % im.get('src'))
    for m in re.finditer(r'<i class="pf"[^>]*>', raw):
        if 'aspect-ratio' not in m.group(0): fail.append('i.pf without aspect-ratio')
    # characters
    if '�' in raw: fail.append('U+FFFD present (%d)' % raw.count('�'))
    pua = re.findall('[-]', raw)
    if pua: fail.append('private-use chars leaked: %s' % sorted(set(pua))[:5])
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', raw): fail.append('control characters')
    if re.search(r'[︀-️]', raw): fail.append('variation selectors present')
    if 'nowrap' in raw: fail.append('white-space nowrap used')
    # text for fidelity
    ft = json.load(open(os.path.join(AXV, slug + '.ft.json')))
    pages = [p.get('text', '') for p in ft['pages']]
    ftxt = '\n'.join(pages)
    ftok = toks(ftxt)
    body_txt = ' '.join(pr.text)
    btok = toks(body_txt)
    S_ft = shingles(ftok); S_fr = shingles(btok)
    inter = sum(1 for k in S_ft if k in S_fr)
    recall = inter / max(1, len(S_ft)); prec = sum(1 for k in S_fr if k in S_ft) / max(1, len(S_fr))
    info.append('fidelity: recall %.3f (source 4-grams found in page), precision %.3f (page 4-grams found in source); %d words in page, %d in source' % (recall, prec, len(btok), len(ftok)))
    if prec < 0.90: fail.append('precision %.3f < 0.90: text in the page that the source does not have (mangled words / extraction noise)' % prec)
    elif prec < 0.95: warn.append('precision %.3f < 0.95' % prec)
    if recall < 0.70: fail.append('recall %.3f < 0.70: content missing' % recall)
    elif recall < 0.82: warn.append('recall %.3f < 0.82' % recall)
    # per page recall
    worst = []
    for i, pt in enumerate(pages):
        pt_t = toks(pt); sh = shingles(pt_t)
        if len(sh) < 30: continue
        r = sum(1 for k in sh if k in S_fr) / len(sh)
        worst.append((r, i + 1, len(sh)))
    worst.sort()
    info.append('lowest per-page recall (page, recall): ' + ', '.join('p%d %.2f' % (pg, r) for r, pg, n in worst[:6]))
    miss = [(pg, r) for r, pg, n in worst if r < 0.35]
    if miss: warn.append('pages with recall < 0.35 (dropped content? or equations/figures/tables-as-image): ' + ', '.join('p%d %.2f' % x for x in miss[:8]))
    # counts vs source captions
    figs_src = set(re.findall(r'(?:^|\n)\s*(?:Figure|Fig\.)\s*(\d+)\s*[.:|]', ftxt))
    tabs_src = set(re.findall(r'(?:^|\n)\s*Table\s*(\d+)\s*[.:|]', ftxt))
    algs_src = set(re.findall(r'(?:^|\n)\s*Algorithm\s*(\d+)\s*[.:|]', ftxt))
    figs_out = set(re.findall(r'^(?:Figure|Fig\.)\s*(\d+)', ' \n'.join(c for c in pr.caps), re.M))
    tabs_out = set(re.findall(r'^Table\s*(\d+)', '\n'.join(pr.caps), re.M))
    algs_out = set(re.findall(r'^Algorithm\s*(\d+)', '\n'.join(pr.caps), re.M))
    info.append('figures: page %s / source captions %s;  tables: page %s / source %s;  algorithms: page %s / source %s;  equations(image or MathML): %d;  refs: %d;  headings: %d' % (
        sorted(figs_out, key=int), sorted(figs_src, key=int), sorted(tabs_out, key=int), sorted(tabs_src, key=int), sorted(algs_out, key=int), sorted(algs_src, key=int), pr.eq, pr.refs, len(pr.heads)))
    if figs_src - figs_out: fail.append('figure captions missing in page: %s' % sorted(figs_src - figs_out, key=int))
    if tabs_src - tabs_out: fail.append('table captions missing in page: %s' % sorted(tabs_src - tabs_out, key=int))
    if algs_src - algs_out: warn.append('algorithm captions missing in page: %s' % sorted(algs_src - algs_out, key=int))
    if figs_out - figs_src: warn.append('figure captions in page but not found as captions in source: %s' % sorted(figs_out - figs_src, key=int))
    if tabs_out - tabs_src: warn.append('table captions in page but not found as captions in source: %s' % sorted(tabs_out - tabs_src, key=int))
    n_fig_el = pr.figs['fig'] + pr.figs['alg']
    # references
    if pr.refs == 0: warn.append('no <ol class="refs"> items')
    src_refs = re.findall(r'(?:^|\n)\s*\[(\d{1,3})\]\s+\S', ftxt)
    if src_refs:
        mx = max(int(x) for x in src_refs)
        if pr.refs and abs(pr.refs - mx) > max(2, 0.1 * mx): warn.append('refs in page %d vs highest [n] label in source %d' % (pr.refs, mx))
    # stray / broken paragraphs
    tiny = [t for tg, t, eq in pr.paras if tg == 'p' and 0 < len(t) < 18]
    if tiny: warn.append('tiny paragraphs (stray symbols?): %s' % [t for t in tiny[:8]])
    emptyp = len(re.findall(r'<p>\s*</p>', raw))
    if emptyp: fail.append('%d empty <p>' % emptyp)
    lower = [t[:50] for tg, t, eq in pr.paras if tg == 'p' and len(t) > 40 and t[0].islower() and not re.match(r'^[a-z]\)\s', t)]
    if lower: warn.append('%d paragraphs start with a lower-case letter (broken join?): %s' % (len(lower), lower[:4]))
    # duplicates
    seen = Counter(); dup = []
    for tg, t, eq in pr.paras:
        if tg in ('p', 'li') and len(t) > 120:
            k = re.sub(r'\W+', '', t.lower())[:160]
            seen[k] += 1
    dup = [k for k, v in seen.items() if v > 1]
    if dup: fail.append('%d long paragraphs appear twice' % len(dup))
    # headings
    hs = [t for tg, t in pr.heads if tg == 'h2']
    nums = []
    for t in hs:
        m = re.match(r'^(\d+)\s', t)
        if m: nums.append(int(m.group(1)))
    if nums and nums != sorted(nums): warn.append('top-level heading numbers not ascending: %s' % nums)
    if nums and sorted(nums) != list(range(min(nums), max(nums) + 1)): warn.append('top-level heading numbers have gaps: %s' % nums)
    if not hs: fail.append('no <h2> headings')
    if not any(re.match(r'^(1\s+)?introduction', t, re.I) for t in hs) and not hs[:1] == []: warn.append('first heading is not an Introduction: %r' % (hs[:1],))
    if not any(re.search(r'^references|bibliography', t, re.I) for t in hs): warn.append('no References heading')
    # stray label artifacts
    for pat, name in ((r'\bFigure\s+\d+\s*:\s*Figure\s+\d+', 'doubled figure label'), (r'(?:^|>)\s*\d{1,3}\s*(?:<|$)', None)):
        if name and re.search(pat, raw): warn.append(name)
    out = dict(pid=pid, size=size, assets=tot, recall=round(recall, 3), precision=round(prec, 3), fail=fail, warn=warn, info=info)
    if as_json: print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print('%s  fragment %d KB, assets %.0f KB, %d figures, %d tables, %d equations, %d refs' % (pid, size // 1024, tot / 1024, n_fig_el, pr.figs['tbl'], pr.eq, pr.refs))
        for x in info: print('  info: ' + x)
        for x in warn: print('  WARN: ' + x)
        for x in fail: print('  FAIL: ' + x)
        print('RESULT: %s' % ('FAIL' if fail else ('PASS (with warnings)' if warn else 'PASS')))
    sys.exit(1 if fail else 0)

main()
