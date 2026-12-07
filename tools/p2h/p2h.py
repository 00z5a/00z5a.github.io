#!/usr/bin/env python3
"""p2h.py -- convert a LaTeX-made PDF into a site fragment (pf/<id>.htm + figure/equation masks).
usage: python3 -I p2h.py PDF ID [--spec spec.json] [--out DIR] [--debug]
See README.md next to this file."""
import sys, os, re, json, math, html as H, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(__import__('site').getusersitepackages())
from collections import Counter, defaultdict
import fitz
from PIL import Image, ImageDraw
import lib
from lib import RE_MATHFONT

# ------------------------------------------------------------------ helpers
def esc(t): return H.escape(t, quote=False)
NUMRE = re.compile(r'^[−+\-–]?\$?\d[\d,]*(\.\d+)?(e[+\-−]?\d+)?\s*(%|x|×|ms|us|µs|s|GB|GiB|MB|KB|TB|W)?$', re.I)
def isnum(t):
    t = t.strip().replace(' ', '')
    return bool(NUMRE.match(t)) or t in ('—', '–', '-', '−')

def toks_html(toks, lowercase_small=False):
    """tokens [(text, styleset, kind)] -> html string"""
    # merge adjacent tokens of identical (style, kind)
    mer = []
    for t, st, k in toks:
        if mer and mer[-1][1] == st and mer[-1][2] == k: mer[-1][0] += t
        else: mer.append([t, st, k])
    # hoist whitespace out of styled runs
    out = []
    for t, st, k in mer:
        if (st or k) and t.strip() != t:
            lead = t[:len(t) - len(t.lstrip())]; trail = t[len(t.rstrip()):]
            core = t.strip()
            if lead: out.append([lead, frozenset(), ''])
            if core: out.append([core, st, k])
            if trail: out.append([trail, frozenset(), ''])
        elif t.strip() == '' and (st or k): out.append([t, frozenset(), ''])
        else: out.append([t, st, k])
    # merge again (plain whitespace next to plain)
    mer = []
    for t, st, k in out:
        if mer and mer[-1][1] == st and mer[-1][2] == k: mer[-1][0] += t
        else: mer.append([t, st, k])
    # group sup/sub with neighbours of same kind that are separated only by plain nothing
    res = []
    i = 0
    while i < len(mer):
        t, st, k = mer[i]
        if k:
            j = i; inner = []
            while j < len(mer) and mer[j][2] == k:
                inner.append((mer[j][0], mer[j][1])); j += 1
            body = ''.join(wrap(tx, s) for tx, s in inner)
            res.append('<%s>%s</%s>' % (k, body, k)); i = j
        else:
            res.append(wrap(t, st)); i += 1
    return ''.join(res)

def wrap(t, st):
    s = esc(t)
    if not s.strip(): return s
    if 'c' in st: s = '<code>%s</code>' % s
    if 'sc' in st: s = '<span class="sc">%s</span>' % s
    if 'i' in st: s = '<i>%s</i>' % s
    if 'b' in st: s = '<strong>%s</strong>' % s
    return s

def line_plain(l): return l['text']

# ------------------------------------------------------------------ spec / load
def load_spec(path):
    sp = {}
    if path and os.path.exists(path): sp = json.load(open(path))
    sp.setdefault('start', None); sp.setdefault('end', None)
    sp.setdefault('drop_regex', []); sp.setdefault('figures', []); sp.setdefault('equations', [])
    sp.setdefault('tables', {}); sp.setdefault('headings', []); sp.setdefault('inline_crops', [])
    sp.setdefault('replace', []); sp.setdefault('parbreak_before', []); sp.setdefault('join_before', [])
    sp.setdefault('no_auto_equations', False); sp.setdefault('place_floats', True); sp.setdefault('float_at', {})
    sp.setdefault('drop_boxes', []); sp.setdefault('refs_start', None); sp.setdefault('text_boxes', []); sp.setdefault('math_crops', None)
    return sp

def load_pages(pdf, only=None):
    doc = fitz.open(pdf)
    cache = pdf + '.p2h.json'
    if os.path.exists(cache) and not only and os.path.getmtime(cache) > os.path.getmtime(lib.__file__):
        return doc, json.load(open(cache))
    pages = []
    for pno in range(len(doc)):
        if only and (pno + 1) not in only: continue
        pages.append(lib.extract_page(doc[pno], pno))
    if not only:
        def tr(o):
            if isinstance(o, (set, frozenset)): return sorted(o)
            return str(o)
        json.dump(pages, open(cache, 'w'), default=tr)
    return doc, pages

def revive(pages):
    for p in pages:
        for l in p['lines']:
            l['toks'] = [(t, frozenset(st), k) for t, st, k in l['toks']]
    return pages

# ------------------------------------------------------------------ page analysis
def body_stats(pages):
    sizes = Counter(); fonts = Counter()
    for p in pages:
        for l in p['lines']:
            if len(l['text']) >= 45 and l['mathfrac'] < 0.3:
                sizes[round(l['size'] * 2) / 2] += len(l['text']); fonts[l['font']] += len(l['text'])
    bs = sizes.most_common(1)[0][0] if sizes else 10.0
    bf = fonts.most_common(1)[0][0] if fonts else ''
    return bs, bf

def page_columns(p, bs):
    """return list of (left, right) text columns on this page from body-size lines"""
    W = p['W']
    xs = Counter(); lines = [l for l in p['lines'] if abs(l['size'] - bs) < 0.8 and len(l['text']) > 30]
    if not lines: return [(0.1 * W, 0.9 * W)]
    for l in lines: xs[round(l['x0'])] += 1
    # candidate left edges: x positions with many lines
    cands = sorted([x for x, n in xs.items() if n >= 4])
    mid = W / 2
    left = [l for l in lines if l['x1'] < mid + 10]
    right = [l for l in lines if l['x0'] > mid - 10]
    wide = [l for l in lines if l['x0'] < mid - 40 and l['x1'] > mid + 40]
    if len(left) >= 8 and len(right) >= 8 and len(wide) <= max(3, 0.15 * len(lines)):
        lx0 = Counter(round(l['x0']) for l in left).most_common(1)[0][0]
        rx0 = Counter(round(l['x0']) for l in right).most_common(1)[0][0]
        lx1 = max(l['x1'] for l in left); rx1 = max(l['x1'] for l in right)
        return [(lx0, lx1), (rx0, rx1)]
    l0 = Counter(round(l['x0']) for l in lines).most_common(1)[0][0]
    r1 = sorted(l['x1'] for l in lines)[int(0.9 * (len(lines) - 1))]
    return [(l0, max(r1, max(l['x1'] for l in lines if l['x0'] < l0 + 30) if any(l['x0'] < l0 + 30 for l in lines) else r1))]

def which_col(cols, l):
    c = (l['x0'] + l['x1']) / 2
    best = 0; bd = 1e9
    for i, (a, b) in enumerate(cols):
        if a - 6 <= c <= b + 6: return i
        d = min(abs(c - a), abs(c - b))
        if d < bd: bd = d; best = i
    return best

CAPRE = re.compile(r'^(Figure|Fig\.?|FIG\.?|Table|TABLE|Tab\.|Algorithm|ALGORITHM|Listing|Scheme)\s*([0-9]+|[IVXL]+)\s*([.:|—–]|$)')

def cap_kind(l, bs, bf):
    t = l['text'].strip()
    m = CAPRE.match(t)
    if not m: return None
    word = m.group(1).lower().rstrip('.')
    punct = m.group(3)
    st_b = any(('b' in st) for tx, st, k in l['toks'][:3] if tx.strip())
    smaller = l['size'] < bs - 0.4
    fam = l['font'][:8] != bf[:8]
    allcaps = m.group(1).isupper()
    if not (punct or allcaps): return None
    if not (st_b or smaller or fam or allcaps): return None
    if re.match(r'^(Table|Figure|Fig\.?|Tab\.)\s*\d+\s*\(', t): return None   # "Table 11 (Appx. B) compares"
    kind = 'table' if word in ('table', 'tab') else ('fig' if word in ('figure', 'fig') else 'alg')
    return kind, m.group(2)

def ordered_lines(pg):
    return pg['lines']

# ------------------------------------------------------------------ main conversion
class Conv:
    def __init__(self, pdf, pid, spec, outdir, debug=False):
        self.pdf = pdf; self.pid = pid; self.spec = spec; self.out = outdir; self.debug = debug
        self.doc, pages = load_pages(pdf)
        self.pages = revive(pages)
        self.bs, self.bf = body_stats(self.pages)
        self.assets = []; self.nfig = 0; self.neq = 0
        self.report = dict(dropped=[], warnings=[], floats=[], equations=0, figures=0, tables=0)
        os.makedirs(os.path.join(outdir, 'pf'), exist_ok=True)
        # drop assets of earlier runs for this id (stale E4 etc. would otherwise stay and ship)
        for fn in os.listdir(os.path.join(outdir, 'pf')):
            if fn.startswith(pid + '-') and fn.endswith('.webp'):
                os.remove(os.path.join(outdir, 'pf', fn))
        for p in self.pages:
            p['cols'] = page_columns(p, self.bs)
            self.merge_split_lines(p)
            for i, l in enumerate(p['lines']):
                l['id'] = (p['pno'], i); l['role'] = None; l['col'] = which_col(p['cols'], l)

    # ---- MuPDF cuts one text line into several blocks at an inline fraction, a tall glyph, before a leading subscript ...
    def merge_split_lines(self, p):
        """glue the pieces of such a line back together: same-column neighbours of one size on one baseline (a leading subscript
        puts its own origin on the line, so the baselines may differ by the script's shift), and script lines touching a line"""
        lines = p['lines']; cols = p['cols']
        def small_script(b, a):
            return b['size'] <= 0.87 * a['size'] and abs(b['base'] - a['base']) <= 0.75 * a['size']
        merged = True
        while merged:
            merged = False
            for a in lines:
                if a['size'] < 0.7 * self.bs: continue
                ca = which_col(cols, a)
                for b in lines:
                    if a is b or which_col(cols, b) != ca: continue
                    gap = b['x0'] - a['x1']
                    same_blk = a['blk'] == b['blk']
                    dbase = abs(a['base'] - b['base'])
                    ok = False
                    if abs(a['size'] - b['size']) <= 0.6 and -2.0 <= gap <= 0.45 * a['size'] and dbase <= (0.4 * a['size'] if same_blk else 0.9):
                        ok = True                                   # right-hand part of the same text line
                    elif not same_blk and small_script(b, a) and a['size'] >= 0.87 * self.bs and (-3 <= gap <= 0.5 * a['size'] or (b['x0'] >= a['x0'] - 1 and b['x1'] <= a['x1'] + 1 and b['x1'] - b['x0'] <= 0.5 * (a['x1'] - a['x0']))):
                        ok = True                                   # a sub/superscript glyph in a block of its own
                    if not ok: continue
                    seg = sorted(a['spans'] + b['spans'], key=lambda s: (s['x0'], s['oy']))
                    new = lib.make_line(seg, dict(base=a['base'], size=a['size']), a['blk'], p['pno'])
                    new['toks'] = [(t, frozenset(st), k) for t, st, k in new['toks']]
                    a.update(new); lines.remove(b); merged = True
                    break
                if merged: break

    def drop_front_footnotes(self):
        """first-page footnotes (author addresses, permission blocks, 'manuscript received ...') are front matter"""
        if not self.pages: return
        p = self.pages[0]; H_ = p['H']
        body = [l for l in p['lines'] if l['role'] is None and abs(l['size'] - self.bs) < 0.8 and len(l['text']) > 25]
        for l in p['lines']:
            if l['role'] is not None or l['size'] >= self.bs - 0.9 or l['y0'] < 0.62 * H_: continue
            if sum(len(s['text'].strip()) for s in l['spans'] if lib.style_of(s) & {'c'}) > 0.5 * max(1, len(l['text'].strip())): continue
            if any(m['col'] == l['col'] and m['y0'] > l['y1'] - 1 for m in body): continue
            l['role'] = 'drop'; self.report['dropped'].append((1, l['text'][:60], 'footnote'))

    # ---- running heads
    def mark_running(self):
        cnt = Counter(); n = len(self.pages)
        for p in self.pages:
            H_ = p['H']
            for l in p['lines']:
                if l['y1'] < 0.115 * H_ or l['y0'] > 0.925 * H_:
                    cnt[re.sub(r'\d+', '#', l['text'].strip())] += 1
        run = {k for k, v in cnt.items() if v >= max(3, 0.3 * n)}
        rx = [re.compile(r) for r in self.spec['drop_regex']]
        for p in self.pages:
            H_ = p['H']
            for l in p['lines']:
                t = l['text'].strip()
                band = l['y1'] < 0.115 * H_ or l['y0'] > 0.925 * H_
                if band and (re.sub(r'\d+', '#', t) in run or re.fullmatch(r'\d{1,3}', t) or re.fullmatch(r'[ivxlc]+', t)):
                    l['role'] = 'drop'; self.report['dropped'].append((p['pno'] + 1, t[:60], 'running')); continue
                if any(r.search(t) for r in rx):
                    l['role'] = 'drop'; self.report['dropped'].append((p['pno'] + 1, t[:60], 'regex'))
            for b in self.spec['drop_boxes']:
                if b[0] == p['pno'] + 1:
                    for l in p['lines']:
                        if l['role'] is None and l['x0'] >= b[1] - 1 and l['x1'] <= b[3] + 1 and l['y0'] >= b[2] - 1 and l['y1'] <= b[4] + 1:
                            l['role'] = 'drop'; self.report['dropped'].append((p['pno'] + 1, l['text'][:60], 'box'))

    # ---- start/end anchors
    def apply_start_end(self):
        st = self.spec['start']
        flat = [l for p in self.pages for l in p['lines']]
        if st is None:
            rx = re.compile(r'^(1|I)\.?\s*(Introduction|INTRODUCTION|I\s?NTRODUCTION)', re.I)
        else:
            rx = re.compile(st if isinstance(st, str) else st['regex'])
        start_i = None
        def first_match(rx):
            for i, l in enumerate(flat):
                if l['role'] is None and rx.search(l['text'].strip()) and (l['size'] >= self.bs - 0.1 or any('b' in s for _, s, _ in l['toks'][:2]) or l['text'].isupper()):
                    return i
        start_i = first_match(rx)
        if start_i is None and st is None:
            # sentence-style first heading ("1 The published collapse is a stack property ...")
            start_i = first_match(re.compile(r'^(1|I)\.?\s+[A-Z]'))
        if start_i is None:
            self.report['warnings'].append('start anchor not found'); return
        for l in flat[:start_i]:
            if l['role'] is None:
                l['role'] = 'drop'; self.report['dropped'].append((l['pno'] + 1, l['text'][:60], 'front'))
        en = self.spec['end']
        if en:
            rx2 = re.compile(en)
            for i, l in enumerate(flat):
                if i > start_i and l['role'] is None and rx2.search(l['text'].strip()):
                    for l2 in flat[i:]:
                        if l2['role'] is None:
                            l2['role'] = 'drop'; self.report['dropped'].append((l2['pno'] + 1, l2['text'][:60], 'tail'))
                    break

    # ---- regions
    def crop(self, pno, rect, name, mode=None, scale=None, pad=2.0, trim=True):
        """render rect of page -> webp asset; returns dict(file, w, h, wpt, hpt, mode)"""
        page = self.doc[pno]
        r = fitz.Rect(*rect) & page.rect
        wpt = r.width
        sc = scale or min(4.0, max(2.0, 1100.0 / max(wpt, 1)))
        pix = page.get_pixmap(matrix=fitz.Matrix(sc, sc), clip=r, alpha=False, colorspace=fitz.csRGB)
        img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        if trim:
            g = img.convert('L').point(lambda v: 255 if v < 247 else 0)
            bb = g.getbbox()
            if bb:
                p_ = int(pad * sc)
                bb = (max(0, bb[0] - p_), max(0, bb[1] - p_), min(img.width, bb[2] + p_), min(img.height, bb[3] + p_))
                img = img.crop(bb)
                r = fitz.Rect(r.x0 + bb[0] / sc, r.y0 + bb[1] / sc, r.x0 + bb[2] / sc, r.y0 + bb[3] / sc)
        # colour or mask
        if mode is None:
            sm = img.resize((max(1, img.width // 4), max(1, img.height // 4)))
            px = sm.getdata(); cn = 0
            for (R, G, B) in px:
                if max(R, G, B) - min(R, G, B) > 48: cn += 1
            mode = 'img' if cn / max(1, len(px)) > 0.004 else 'mask'
        fn = '%s-%s.webp' % (self.pid, name)
        path = os.path.join(self.out, 'pf', fn)
        if mode == 'mask':
            Lc = img.convert('L')
            a = Lc.point(lambda v: 255 - v)
            m = Image.merge('RGBA', (Image.new('L', img.size, 0),) * 3 + (a,))
            m.save(path, 'WEBP', quality=60, alpha_quality=100, method=6)
        else:
            img.save(path, 'WEBP', quality=80, method=6)
        self.assets.append(fn)
        return dict(file='pf/' + fn, w=img.width, h=img.height, wpt=r.width, hpt=r.height, mode=mode, rect=(r.x0, r.y0, r.x1, r.y1))

    def img_markup(self, a, cls_style=''):
        if a['mode'] == 'mask':
            return '<i class="pf" style="aspect-ratio:%d/%d;%s-webkit-mask-image:url(%s);mask-image:url(%s)"></i>' % (a['w'], a['h'], cls_style, a['file'], a['file'])
        return '<img src="%s" width="%d" height="%d" loading="lazy" alt="" style="aspect-ratio:%d/%d;%s">' % (a['file'], a['w'], a['h'], a['w'], a['h'], cls_style)

# ------------------------------------------------------------------ continued: floats
    def rules_of(self, p, x0, x1, y0, y1):
        out = []
        for d in p['drawings']:
            h = d['y1'] - d['y0']; w = d['x1'] - d['x0']
            if h <= 1.6 and w >= 18 and d['x1'] >= x0 - 2 and d['x0'] <= x1 + 2 and d['y0'] >= y0 - 1 and d['y1'] <= y1 + 1:
                out.append(d)
        out.sort(key=lambda d: d['y0'])
        return out

    def caption_block(self, p, lines, i):
        """lines after index i that continue the caption starting at lines[i]"""
        l0 = lines[i]; cap = [l0]; j = i + 1
        pitch = None
        while j < len(lines):
            l = lines[j]
            if l['role'] is not None: break
            if l['blk'] != l0['blk']: break
            if abs(l['size'] - l0['size']) > 0.6 and l['size'] > l0['size'] + 0.6: break
            if cap_kind(l, self.bs, self.bf): break
            if l['base'] <= cap[-1]['base'] + 1: break
            if l['base'] - cap[-1]['base'] > 2.1 * l0['size']: break
            cap.append(l); j += 1
        return cap, j

    def find_floats(self):
        spec_fig = {(f['page'], f.get('id')): f for f in self.spec['figures']}
        self.floats = []
        for p in self.pages:
            lines = p['lines']; W = p['W']
            for i, l in enumerate(lines):
                if l['role'] is not None: continue
                ck = cap_kind(l, self.bs, self.bf)
                if not ck: continue
                kind, num = ck
                cap, j = self.caption_block(p, lines, i)
                col = self.cols_for(p, l)
                for c in cap: c['role'] = 'cap'
                fl = dict(kind=kind, num=num, pno=p['pno'], cap=cap, col=col, lines=[], bbox=None)
                self.floats.append(fl)
                cx0 = min(c['x0'] for c in cap); cx1 = max(c['x1'] for c in cap)
                fl['wide'] = (cx1 - cx0) > 0.62 * (p['cols'][-1][1] - p['cols'][0][0]) and len(p['cols']) > 1
                if kind == 'table': self.collect_table(p, fl, lines, j)
                else: self.collect_figure(p, fl, lines)
        # spec-defined figures that were not auto-detected are handled by user via 'figures' list (see README)

    def cols_for(self, p, l):
        cs = p['cols']
        if len(cs) == 1: return cs[0]
        c = (l['x0'] + l['x1']) / 2
        for a, b in cs:
            if a - 8 <= c <= b + 8: return (a, b)
        return cs[l['col']]

    def collect_table(self, p, fl, lines, j):
        cap = fl['cap']; csz = cap[0]['size']; y_cap = max(c['y1'] for c in cap)
        colx0, colx1 = (p['cols'][0][0], p['cols'][-1][1]) if fl.get('wide') or len(p['cols']) == 1 else fl['col']
        rules = self.rules_of(p, colx0 - 4, colx1 + 4, y_cap - 2, p['H'])
        last_rule_y = None
        # the next float's caption ends this table's rules; a long gap between rules is still one table (a page-high text table)
        # unless a full-width line of prose lies in it
        ycut = p['H']
        for l2 in lines:
            if l2['y0'] > y_cap + 4 and l2['id'] != cap[0]['id'] and l2 not in cap and (fl.get('wide') or len(p['cols']) == 1 or self.cols_for(p, l2) == fl['col']) and cap_kind(l2, self.bs, self.bf):
                ycut = min(ycut, l2['y0'])
        def prose(l2):
            sp = sorted(l2['spans'], key=lambda s: s['x0'])
            return (l2['x1'] - l2['x0']) >= 0.8 * (colx1 - colx0) and len(l2['text'].strip()) >= 50 and all(b['x0'] - a['x1'] <= 0.7 * l2['size'] for a, b in zip(sp, sp[1:]))
        def prose_between(ya, yb):
            return any(ya < l2['y0'] and l2['y1'] < yb and prose(l2) for l2 in lines)
        chain = []
        for r in rules:
            if r['y0'] >= ycut - 1: break
            if not chain: chain.append(r); continue
            gap = r['y0'] - chain[-1]['y1']
            if gap < 300 or (gap < 0.85 * p['H'] and not prose_between(chain[-1]['y1'], r['y0'])): chain.append(r)
            else: break
        if chain: last_rule_y = chain[-1]['y1']
        tl = []
        for l in lines[j:]:
            if l['role'] is not None: continue
            if l['y0'] < y_cap - 3 and l['blk'] != cap[0]['blk']:
                # above the caption: another column / not ours
                if fl['col'] != self.cols_for(p, l): continue
            if len(p['cols']) > 1 and not fl.get('wide') and self.cols_for(p, l) != fl['col']: continue
            if cap_kind(l, self.bs, self.bf): break
            if l['size'] > csz + 0.7 and l['size'] > self.bs - 0.3: break
            if last_rule_y is not None and l['y0'] > last_rule_y + 2: break
            if l['y0'] < y_cap - 2: continue
            tl.append(l)
        # no rules: stop at first large vertical gap
        if last_rule_y is None and tl:
            out = [tl[0]]
            for l in tl[1:]:
                if l['y0'] - max(x['y1'] for x in out) > 2.6 * csz: break
                out.append(l)
            tl = out
        fl['lines'] = tl; fl['rules'] = chain
        for l in tl: l['role'] = 'tab'
        if tl or chain:
            ys = [l['y0'] for l in tl] + [r['y0'] for r in chain]; ye = [l['y1'] for l in tl] + [r['y1'] for r in chain]
            xs = [l['x0'] for l in tl] + [r['x0'] for r in chain]; xe = [l['x1'] for l in tl] + [r['x1'] for r in chain]
            fl['bbox'] = (min(xs), min(ys), max(xe), max(ye))

    def collect_figure(self, p, fl, lines):
        cap = fl['cap']; y_cap = min(c['y0'] for c in cap)
        W = p['W']
        if len(p['cols']) == 1 or fl.get('wide'): xa, xb = 0, W
        else: xa, xb = fl['col'][0] - 14, fl['col'][1] + 14
        gr = []
        for d in p['drawings']:
            w = d['x1'] - d['x0']; h = d['y1'] - d['y0']
            if w > 0.97 * W and h > 0.9 * p['H']: continue
            if (w < 0.2 and h < 0.2): continue
            if d['x0'] >= xa - 2 and d['x1'] <= xb + 2: gr.append((d['x0'], d['y0'], d['x1'], d['y1']))
        for d in p['images']:
            if d['x0'] >= xa - 2 and d['x1'] <= xb + 2: gr.append((d['x0'], d['y0'], d['x1'], d['y1']))
        # direction: graphics adjacent above the caption?
        above = [g for g in gr if g[3] <= y_cap + 3 and g[3] >= y_cap - 60]
        if above:
            reg = None; changed = True; used = set()
            while changed:
                changed = False
                for k, g in enumerate(gr):
                    if k in used or g[3] > y_cap + 3: continue
                    if reg is None:
                        if g[3] >= y_cap - 60: reg = list(g); used.add(k); changed = True
                    else:
                        if g[3] >= reg[1] - 14 and g[1] <= reg[3] + 14 and g[2] >= reg[0] - 40 and g[0] <= reg[2] + 40:
                            reg = [min(reg[0], g[0]), min(reg[1], g[1]), max(reg[2], g[2]), max(reg[3], g[3])]; used.add(k); changed = True
                # text lines inside / adjacent
                for l in lines:
                    if l['role'] is not None or l['y1'] > y_cap + 1: continue
                    if reg is None: continue
                    inside = l['x0'] >= reg[0] - 4 and l['x1'] <= reg[2] + 4 and l['y0'] >= reg[1] - 12 and l['y1'] <= reg[3] + 6
                    small_adj = (l['size'] <= self.bs - 0.7 and l['y1'] >= reg[1] - 14 and l['y0'] <= reg[3] + 8
                                 and l['x1'] >= reg[0] - 30 and l['x0'] <= reg[2] + 30)
                    if inside or small_adj:
                        if l['y0'] < reg[1] or l['x0'] < reg[0] or l['x1'] > reg[2] or l['y1'] > reg[3]:
                            nr = [min(reg[0], l['x0']), min(reg[1], l['y0']), max(reg[2], l['x1']), max(reg[3], l['y1'])]
                            if nr != reg: reg = nr; changed = True
            if reg:
                reg = [reg[0] - 2, reg[1] - 2, reg[2] + 2, min(reg[3] + 2, y_cap - 1)]
                fl['bbox'] = tuple(reg)
                for l in lines:
                    if l['role'] is None and l['x0'] >= reg[0] - 3 and l['x1'] <= reg[2] + 3 and l['y0'] >= reg[1] - 3 and l['y1'] <= reg[3] + 3:
                        l['role'] = 'figtxt'; fl['lines'].append(l)
        else:
            self.report['warnings'].append('p%d: no graphics found above caption "%s"' % (p['pno'] + 1, cap[0]['text'][:40]))

    def apply_spec_figures(self):
        """spec 'figures': [{'page':N,'bbox':[x0,y0,x1,y1],'num':'1','mode':'mask|img'}] replace/define float bbox"""
        for f in self.spec['figures']:
            hit = None
            for fl in self.floats:
                if fl['kind'] == 'fig' and fl['pno'] + 1 == f['page'] and (str(fl['num']) == str(f.get('num')) or f.get('num') is None):
                    hit = fl; break
            if hit is None:
                self.report['warnings'].append('spec figure p%s num %s: no matching caption' % (f['page'], f.get('num'))); continue
            # release old lines
            p = self.pages[hit['pno']]
            for l in hit['lines']:
                if l['role'] == 'figtxt': l['role'] = None
            hit['lines'] = []
            b = f['bbox']; hit['bbox'] = tuple(b)
            for l in p['lines']:
                if l['role'] is None and l['x0'] >= b[0] - 3 and l['x1'] <= b[2] + 3 and l['y0'] >= b[1] - 3 and l['y1'] <= b[3] + 3:
                    l['role'] = 'figtxt'; hit['lines'].append(l)
            hit['mode'] = f.get('mode')

    # ---- headings
    HEAD_NUM = re.compile(r'^(?:(Appendix)\s+)?((?:[A-Z]|\d+|[IVX]{1,5})(?:\.\d+)*)(\.|\))?\s+(\S.*)$')
    UNNUM = re.compile(r'^(Abstract|References|Bibliography|Acknowledg(?:e)?ments?|Acknowledgements?|Appendix|Appendices|Limitations|Conclusions?|Ethics Statement|Reproducibility Statement|Data Availability)\.?$', re.I)

    def bold_frac(self, l):
        tot = b = 0
        for t, st, k in l['toks']:
            n = len(t.strip())
            if not n: continue
            tot += n
            if 'b' in st: b += n
        return b / tot if tot else 0

    def ital_frac(self, l):
        tot = b = 0
        for t, st, k in l['toks']:
            n = len(t.strip())
            if not n: continue
            tot += n
            if 'i' in st: b += n
        return b / tot if tot else 0

    def heading_of(self, l, prev=None):
        t = l['text'].strip()
        if not t or len(t) > 150: return None
        for hs in self.spec['headings']:
            if re.search(hs['regex'], t): return hs.get('level', 2)
        bf = self.bold_frac(l); it = self.ital_frac(l)
        big = l['size'] >= self.bs + 0.8
        if self.UNNUM.match(t) and (bf > 0.6 or big or t.isupper() or l['size'] < self.bs):
            return 2
        m = self.HEAD_NUM.match(t)
        if not m: return None
        lab = m.group(2)
        if not (bf > 0.8 or (big and bf > 0.3) or (it > 0.9 and re.match(r'^[A-Z]$', lab) and m.group(3)) or
                (t.isupper() and re.match(r'^[IVX]+$', lab)) or (self.smallcaps_heading(l) and re.match(r'^[IVX]+$', lab))):
            return None
        # numeric labels must not be a plain number followed by lowercase prose of a long sentence
        if len(t) > 110 and bf < 0.95: return None
        if re.match(r'^\d+$', lab) and not m.group(3) and not (bf > 0.8 or big): return None
        if re.fullmatch(r'[A-Z]', lab) and not m.group(3) and m.group(4)[:1].islower(): return None
        depth = lab.count('.') + 1
        if it > 0.9 and re.match(r'^[A-Z]$', lab) and m.group(3): return 3
        if m.group(1): return 2
        return min(4, 1 + depth)

    ROMAN = {'II': 2, 'III': 3, 'IV': 4, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'XI': 11, 'XII': 12, 'XIII': 13, 'XIV': 14, 'XV': 15}
    def number_ok(self, l):
        """numbered top-level headings run 1, 2, 3 ...: a '8' after '2' is a formula ('8 x 8 matrix products') and a '1' after
        '12' is a list item, not a section; gaps up to two are allowed so one missed heading cannot hide the rest"""
        t = l['text'].strip()
        if any(re.search(hs['regex'], t) for hs in self.spec['headings']): return True
        m = self.HEAD_NUM.match(t)
        if not m or m.group(1): return True
        lab = m.group(2); top = self.hd_top
        first = lab.split('.')[0]
        if first.isdigit(): n = int(first)
        elif first in self.ROMAN and '.' not in lab: n = self.ROMAN[first]
        else: return True
        if '.' in lab: ok = top <= n <= top + 3
        else: ok = top + 1 <= n <= top + 3 or (top == 0 and n <= 3)
        if ok: self.hd_top = max(top, n)
        return ok

    def smallcaps_heading(self, l):
        # IEEE style: initial capitals at full size followed by small capitals
        sizes = [s['size'] for s in l['spans'] if s['text'].strip()]
        return len(set(round(x, 1) for x in sizes)) >= 2 and l['text'].strip().upper() == l['text'].strip()

    def heading_html(self, lines):
        toks = []
        for k, l in enumerate(lines):
            if k: toks.append((' ', frozenset(), ''))
            if self.smallcaps_heading(l):
                for s in l['spans']:
                    mx = max(x['size'] for x in l['spans'])
                    t = lib.norm_text(s['text'])
                    if s['size'] < mx - 0.9: t = t.lower()
                    toks.append((t, frozenset(), ''))
            else:
                if k == 0:
                    ptoks = self.para_tokens(lines)
                    toks = [(t, frozenset(x for x in st if x != 'b'), kd) for t, st, kd in ptoks]
                    break
                for t, st, kd in l['toks']:
                    toks.append((t, frozenset(x for x in st if x != 'b'), kd))
        t = toks_html(toks)
        t = re.sub(r'\s+', ' ', t).strip()
        t = re.sub(r'^(\d+(?:\.\d+)*\.?)(?=[A-Z][a-z])', r'\1 ', t)
        # strip a trailing/leading label dot "I." -> "I"
        return t

    # ---- equations
    EQNUM = re.compile(r'^\(\s*[A-Za-z]?\.?\s*\d+(\.\d+)*[a-z]?\s*\)$')
    def find_equations(self):
        self.eqs = []
        specs = {}
        for e in self.spec['equations']:
            specs.setdefault(e['page'], []).append(e)
        for p in self.pages:
            lines = p['lines']
            # spec equations
            for e in specs.get(p['pno'] + 1, []):
                b = e['bbox']; inside = [l for l in lines if l['role'] is None and l['x0'] >= b[0] - 3 and l['x1'] <= b[2] + 3 and l['y0'] >= b[1] - 3 and l['y1'] <= b[3] + 3]
                for l in inside: l['role'] = 'eq'
                self.eqs.append(dict(pno=p['pno'], bbox=tuple(b), lines=inside, num=e.get('num'), first=min([l['id'] for l in inside] or [(p['pno'], 0)]), spec=True))
            if self.spec['no_auto_equations']: continue
            for l in lines:
                if l['role'] is not None: continue
                col = p['cols'][l['col']]
                if not self.EQNUM.match(l['text'].strip()): continue
                if l['x1'] < col[1] - 6 or l['x0'] < col[1] - 60: continue
                # equation body: same baseline lines left of the number, plus vertical neighbours
                body = [m for m in lines if m['role'] is None and m is not l and abs(m['base'] - l['base']) < 0.8 * l['size'] and m['x1'] < l['x0'] + 2 and m['x0'] > col[0] + 8]
                if not body: continue
                chain = self.eq_chain(p, body, col, l['size'])
                self.make_eq(p, chain, l)
            # a formula with its number on the same text line: "L = ... + 5 B,            (1)" is one line for MuPDF
            for l in lines:
                if l['role'] is not None or len(l['spans']) < 2: continue
                col = p['cols'][l['col']]
                sp = sorted(l['spans'], key=lambda s: s['x0'])
                last = sp[-1]
                if not self.EQNUM.match(last['text'].strip()) or l['x1'] < col[1] - 6: continue
                if last['x0'] - max(s_['x1'] for s_ in sp[:-1]) < 2.0 * l['size']: continue
                if not (l['mathfrac'] >= 0.3 or re.search(r'[=≤≥≈←→∑∫∏√∈∂∇≠]', l['text'])): continue
                chain = self.eq_chain(p, [l], col, l['size'])
                self.make_eq(p, chain, None, num=last['text'].strip(), xmax=last['x0'] - 1)
            def hosted(l, col):
                """a formula fragment sitting inside a text line (MuPDF cut an inline sum or fraction out of it)"""
                for m in lines:
                    if m is l or m['role'] is not None or m['size'] < 0.87 * self.bs or m['col'] != l['col']: continue
                    if abs(m['base'] - l['base']) > 0.9 * l['size']: continue
                    if 0 <= l['x0'] - m['x1'] <= 2.5 * l['size'] and m['x0'] <= col[0] + 3 * l['size']: return True
                    if 0 <= m['x0'] - l['x1'] <= 2.5 * l['size'] and m['x1'] >= col[1] - 3 * l['size']: return True
                return False
            for l in lines:
                if l['role'] is not None: continue
                col = p['cols'][l['col']]
                cw = col[1] - col[0]
                ind = l['x0'] - col[0]; rind = col[1] - l['x1']
                cen = abs((l['x0'] + l['x1']) / 2 - (col[0] + col[1]) / 2) <= 12
                t = l['text']
                opx = bool(re.search(r'[=≤≥≈←→∑∫∏√∈∂∇≠→]', t))
                if cen and ind >= 22 and rind >= 22:
                    if not (l['mathfrac'] >= 0.45 or opx): continue
                elif ind >= 6 and rind >= 0.12 * cw and l['mathfrac'] >= 0.55 and opx and len(t.strip()) >= 6 and l['size'] >= 0.87 * self.bs:
                    pass        # an indented display formula that is not centred (IEEE-style equation groups)
                else: continue
                if len(re.findall(r'[a-z]{6,}', re.sub(r'\b(softmax|argmax|argmin|sigmoid|where|logit|exp|log|max|min)\b', '', t))) > 1: continue
                if hosted(l, col): continue
                chain = self.eq_chain(p, [l], col, l['size'])
                self.make_eq(p, chain, None)

    def eq_chain(self, p, seed, col, size):
        chain = list(seed)
        changed = True
        while changed:
            changed = False
            y0 = min(c['y0'] for c in chain); y1 = max(c['y1'] for c in chain)
            for m in p['lines']:
                if m['role'] is not None or m in chain: continue
                if m['col'] != chain[0]['col'] and len(p['cols']) > 1: continue
                if m['x0'] - col[0] < 12 or col[1] - m['x1'] < 12: continue
                # a line wholly inside the chain's vertical band is part of it too (big operator
                # glyph / limit that MuPDF put in its own block), whatever its baseline
                inside = m['y0'] >= y0 - 1 and m['y1'] <= y1 + 1
                if m['y0'] >= y0 - 0.9 * size - 2 and m['y1'] <= y1 + 0.9 * size + 2 and (inside or m['y0'] < y0 or m['y1'] > y1 or abs(m['base'] - chain[0]['base']) < 0.8 * size):
                    if (m['y1'] - y1) <= 1.6 * size and (y0 - m['y0']) <= 1.6 * size:
                        chain.append(m); changed = True
        return chain

    def make_eq(self, p, chain, numline, num=None, xmax=None):
        for c in chain: c['role'] = 'eq'
        if numline is not None:
            numline['role'] = 'eqnum'; num = numline['text'].strip()
        bb = (min(c['x0'] for c in chain), min(c['y0'] for c in chain), max(c['x1'] for c in chain), max(c['y1'] for c in chain))
        if xmax is not None: bb = (bb[0], bb[1], min(bb[2], xmax), bb[3])      # the number is set in HTML, not in the picture
        self.eqs.append(dict(pno=p['pno'], bbox=bb, lines=chain, num=num, first=min(c['id'] for c in chain), spec=False))

# ------------------------------------------------------------------ continued: tables
    def cell_line(self, spans):
        spans = sorted(spans, key=lambda s: s['x0'])
        w = Counter()
        for s in spans: w[(round(s['oy'], 1), round(s['size'], 1))] += len(s['text'].strip()) + 0.01
        (base, size), _ = w.most_common(1)[0]
        # main baseline: of the biggest size group
        bigs = [s for s in spans if abs(s['size'] - size) < 0.5]
        base = Counter(round(s['oy'], 1) for s in bigs).most_common(1)[0][0]
        l = lib.make_line(spans, dict(base=base, size=size), spans[0]['lid'][0], 0)
        l['toks'] = [(t, frozenset(st), k) for t, st, k in l['toks']]
        return l

    def build_table(self, fl):
        p = self.pages[fl['pno']]
        spans = [s for l in fl['lines'] for s in l['spans']]
        groups = defaultdict(list)
        for s in spans: groups[tuple(s['lid'])].append(s)
        cells = []
        for lid, ss in groups.items():
            # split a lid group at gaps > 1.4em (two cells in one MuPDF line)
            ss = sorted(ss, key=lambda s: s['x0']); cur = [ss[0]]
            for s in ss[1:]:
                gap = s['x0'] - max(c['x1'] for c in cur)
                big = max(c['size'] for c in cur)
                isscript = s['size'] < 0.87 * big
                if gap > 1.6 * big and not isscript and s['text'].strip(): cells.append(cur); cur = [s]
                else: cur.append(s)
            cells.append(cur)
        C = []
        for ss in cells:
            ln = self.cell_line(ss)
            if not ln['text'].strip(): continue
            C.append(dict(x0=ln['x0'], x1=ln['x1'], base=ln['base'], size=ln['size'], line=ln, text=ln['text'].strip(), span=None))
        if not C: return None
        # rows
        C.sort(key=lambda c: (c['base'], c['x0']))
        rows = []
        for c in C:
            if rows and abs(rows[-1]['base'] - c['base']) <= 1.7:
                rows[-1]['cells'].append(c)
            else: rows.append(dict(base=c['base'], cells=[c]))
        for r in rows: r['cells'].sort(key=lambda c: c['x0'])
        # column intervals from narrow cells first
        ivs = []
        for c in sorted(C, key=lambda c: c['x1'] - c['x0']):
            ov = [i for i in ivs if not (c['x1'] < i[0] - 0.5 or c['x0'] > i[1] + 0.5)]
            if not ov: ivs.append([c['x0'], c['x1']])
            elif len(ov) == 1: ov[0][0] = min(ov[0][0], c['x0']); ov[0][1] = max(ov[0][1], c['x1'])
        ivs.sort()
        merged = []
        for iv in ivs:
            if merged and iv[0] - merged[-1][1] < 2.0: merged[-1][1] = max(merged[-1][1], iv[1])
            else: merged.append(iv)
        ivs = merged
        nc = len(ivs)
        for c in C:
            idx = [k for k, iv in enumerate(ivs) if min(c['x1'], iv[1]) - max(c['x0'], iv[0]) > 0.25 * min(c['x1'] - c['x0'], iv[1] - iv[0]) or (iv[0] <= (c['x0'] + c['x1']) / 2 <= iv[1])]
            if not idx:
                k = min(range(nc), key=lambda k: abs((ivs[k][0] + ivs[k][1]) / 2 - (c['x0'] + c['x1']) / 2)); idx = [k]
            c['c0'] = min(idx); c['c1'] = max(idx)
        # continuation rows: a lone text cell in a non-first column continuing the cell above
        out = []
        for r in rows:
            if out and len(r['cells']) == 1 and r['cells'][0]['c0'] > 0 and r['base'] - out[-1]['base'] <= 1.35 * r['cells'][0]['size'] * 1.25:
                c = r['cells'][0]
                up = [x for x in out[-1]['cells'] if x['c0'] == c['c0'] and x['c1'] == c['c1']]
                if up and not isnum(c['text']) and (c['text'][:1].islower() or c['text'][:1] in '([—-'):
                    up[0]['line']['toks'] = up[0]['line']['toks'] + [(' ', frozenset(), '')] + c['line']['toks']
                    up[0]['text'] += ' ' + c['text']; out[-1]['base'] = r['base']; continue
            out.append(r)
        rows = out
        # header rows from rules
        rules = fl.get('rules') or []
        hdr_end = None
        if rules:
            ys = [r['y0'] for r in rules]
            first_row = rows[0]['base'] - rows[0]['cells'][0]['size']
            if ys[0] <= first_row + 3 and len(ys) >= 2: hdr_end = ys[1]
            elif ys[0] > first_row + 3: hdr_end = ys[0]
        nh = 0
        if hdr_end is not None:
            nh = sum(1 for r in rows if r['base'] < hdr_end + 1)
            if nh >= len(rows): nh = 0
        elif len(rows) >= 3 and all(not isnum(c['text']) for c in rows[0]['cells']) and any(isnum(c['text']) for c in rows[1]['cells']):
            nh = 1
        # numeric columns
        numcols = set()
        for k in range(nc):
            vals = [c for r in rows[nh:] for c in r['cells'] if c['c0'] == k and c['c1'] == k]
            if len(vals) >= 2 and sum(isnum(v['text'].split(' ')[0] if v['text'] else '') for v in vals) / len(vals) >= 0.7: numcols.add(k)
        h = []
        for ri, r in enumerate(rows):
            tag = 'th' if ri < nh else 'td'
            row = []; k = 0; cs = {c['c0']: c for c in r['cells']}
            while k < nc:
                c = cs.get(k)
                if c is None: row.append('<%s></%s>' % (tag, tag)); k += 1; continue
                span = c['c1'] - c['c0'] + 1
                attrs = ''
                if span > 1: attrs += ' colspan="%d"' % span
                if c['c0'] in numcols and span == 1 and tag == 'td': attrs += ' style="text-align:right"'
                elif span > 1 and ri < nh: attrs += ' style="text-align:center"'
                row.append('<%s%s>%s</%s>' % (tag, attrs, re.sub(r'\s+', ' ', toks_html(c['line']['toks'])).strip(), tag)); k = c['c1'] + 1
            h.append('<tr>' + ''.join(row) + '</tr>')
        return '<table>' + ''.join(h) + '</table>'

    def table_texty(self, tb):
        """True if the built table is a prose table whose wrapped cells fell into rows of their own -- nothing a row detector can
        put back together without row rules: many continuation rows (empty first cell, no number in the row), or, with mostly
        long cells, many rows whose first cell is a fragment"""
        rows = [r for r in re.findall(r'<tr>(.*?)</tr>', tb, re.S) if '<td' in r]
        if len(rows) < 6: return False
        cont = cont2 = 0; lens = []
        for r in rows:
            cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)]
            lens += [len(c) for c in cells[1:] if c]
            if cells and any(cells) and not any(isnum(c.split(' ')[0]) for c in cells if c):
                if not cells[0]: cont += 1
                if not cells[0] or re.match(r'^[(\[a-z]', cells[0]): cont2 += 1
        long_ = sum(1 for n in lens if n >= 24) / max(1, len(lens))
        return cont / len(rows) >= 0.2 or (cont2 / len(rows) >= 0.4 and long_ >= 0.5)

    def table_image(self, fl):
        """a table set as a picture inside its scrolling box: never narrower than a legible size (1.45 px per pt), so a phone pans it"""
        bb = fl['bbox']
        a = self.crop(fl['pno'], (bb[0] - 3, bb[1] - 3, bb[2] + 3, bb[3] + 3), 'T%s' % fl['num'], mode=None)
        mw = int(min(980, max(420, 1.45 * a['wpt'])))
        st = 'min-width:%dpx;' % mw if a['mode'] == 'mask' else 'width:100%%;min-width:%dpx;height:auto;' % mw
        return '<div class="tw">%s</div>' % self.img_markup(a, st)

    # ---- caption html
    def caption_html(self, fl):
        toks = []
        for k, l in enumerate(fl['cap']):
            if k:
                toks.append(self.join_sep(fl['cap'][k - 1], l))
            toks += l['toks']
        toks = self.dehyph(toks)
        toks = [(t, frozenset(x for x in st if x != 'b'), kd) for t, st, kd in toks]
        h = toks_html(toks)
        h = re.sub(r'\s+', ' ', h).strip()
        word = {'fig': 'Figure', 'table': 'Table', 'alg': 'Algorithm'}[fl['kind']]
        h = re.sub(r'^(?:<strong>)?(?:<span class="sc">)?(Figure|Fig\.?|FIG\.?|Table|TABLE|Tab\.|Algorithm|ALGORITHM|Listing|Scheme)\s*([0-9]+|[IVXL]+)\s*[.:|—–]?(?:</span>)?(?:</strong>)?\s*', '%s %s: ' % (word, fl['num']), h)
        return h

    # ---- text joining
    VOC = None
    def vocab(self):
        if Conv.VOC is None:
            v = set()
            try:
                v |= set(w.strip().lower() for w in open('/usr/share/dict/words', errors='ignore'))
            except Exception: pass
            Conv.VOC = v
        return Conv.VOC

    def join_sep(self, a, b):
        """separator token between line a and line b of the same paragraph"""
        return (' ', frozenset(), '')

    def dehyph(self, toks):
        """joins ('-' at line end) when the joined word is plausible; toks contain (' ',..) separators inserted by joiners"""
        out = []
        i = 0
        while i < len(toks):
            out.append(toks[i]); i += 1
        return out

    def para_tokens(self, lines):
        toks = []
        doc_words = self.doc_words
        for k, l in enumerate(lines):
            lt = list(l['toks'])
            if k:
                prev = toks
                # find last non-space char of prev
                txt = ''.join(t for t, _, _ in prev).rstrip()
                if txt.endswith(('-', '‐', '‑')) and lt and lt[0][0][:1].isalpha():
                    m1 = re.search(r'([A-Za-zÀ-ɏ]+)[-‐‑]$', txt)
                    m2 = re.match(r'([A-Za-zÀ-ɏ]+)', ''.join(t for t, _, _ in lt))
                    if m1 and m2:
                        w1, w2 = m1.group(1), m2.group(1)
                        joined = (w1 + w2).lower(); hy = (w1 + '-' + w2).lower()
                        keep = hy in doc_words or (joined not in doc_words and joined not in self.vocab() and w2[0].isupper())
                        if hy in doc_words: keep = True
                        elif joined in doc_words or joined in self.vocab(): keep = False
                        else: keep = (len(w1) <= 3 or w2[0].isupper() or w1.lower() in ('non', 'pre', 'post', 'semi', 'multi', 'sub', 'co', 'inter', 'intra') )
                        if not keep:
                            # strip trailing hyphen from prev
                            while toks and toks[-1][0].strip() == '': toks.pop()
                            t, st, kd = toks[-1]
                            toks[-1] = (re.sub(r'[-‐‑]$', '', t), st, kd)
                            toks += lt; continue
                        else:
                            while toks and toks[-1][0].strip() == '': toks.pop()
                            toks += lt; continue
                elif re.search(r'(https?://|www\.)\S*$', txt) and lt and not lt[0][0][:1].isspace() and re.match(r'^[A-Za-z0-9./_\-~%?=&#]', lt[0][0]) and not re.match(r'^[A-Z][a-z]+\s', ''.join(t for t, _, _ in lt)[:12]):
                    toks += lt; continue
                toks.append((' ', frozenset(), ''))
            toks += lt
        return toks

    def build_docwords(self):
        w = set()
        for p in self.pages:
            for l in p['lines']:
                for m in re.finditer(r'[A-Za-zÀ-ɏ]+(?:-[A-Za-zÀ-ɏ]+)*', l['text']):
                    w.add(m.group(0).lower())
        self.doc_words = w

# ------------------------------------------------------------------ continued: assembly
    BULLET = re.compile(r'^([•·∙◦▪●‣–—]|-)\s*(?=\S)')
    ENUM = re.compile(r'^(\(\d+\)|\([a-z]\)|\([ivx]+\)|\d+[.)]|[a-z][.)]|[ivx]+[.)])\s+(?=\S)')

    def pitch_of(self, p):
        ds = []
        ls = [l for l in p['lines'] if l['role'] is None and abs(l['size'] - self.bs) < 0.8]
        for a, b in zip(ls, ls[1:]):
            d = b['base'] - a['base']
            if a['blk'] == b['blk'] and 0.9 * self.bs < d < 1.7 * self.bs: ds.append(d)
        ds.sort()
        return ds[len(ds) // 2] if ds else 1.2 * self.bs

    def assemble(self):
        self.build_docwords()
        elems = []
        floats_by_first = {}
        for fl in self.floats:
            floats_by_first[fl['cap'][0]['id']] = fl
        eq_by_first = {e['first']: e for e in self.eqs}
        cur = None          # current paragraph: dict(type='p', lines=[...], ind0)
        listcur = None
        in_refs = False; ref_has_labels = None
        self.hd_top = 0
        prev = None         # previous body line
        def flush():
            nonlocal cur, listcur
            if cur is not None:
                if cur['type'] == 'p' or cur['type'] == 'li' or cur['type'] == 'ref' or cur['type'] == 'pre':
                    elems.append(cur)
                cur = None
        for p in self.pages:
            pitch = self.pitch_of(p)
            for l in p['lines']:
                fl = floats_by_first.get(l['id'])
                if fl is not None:
                    elems.append(dict(type=fl['kind'], fl=fl)); continue
                eq = eq_by_first.get(l['id'])
                if eq is not None and l['role'] == 'eq':
                    flush(); prev = None
                    elems.append(dict(type='eq', eq=eq)); continue
                if l['role'] is not None: continue
                col = p['cols'][l['col']]
                ind = l['x0'] - col[0]
                h = self.heading_of(l)
                if h is not None and not self.number_ok(l): h = None
                if h is not None:
                    # multi-line heading: merge following line(s) done below
                    flush(); prev = None
                    hl = [l]
                    elems.append(dict(type='h', level=h, lines=hl, pno=p['pno']))
                    t = l['text'].strip()
                    in_refs = bool(re.match(r'^(References|Bibliography|REFERENCES)\b', re.sub(r'^[\dA-Z.IVX]+\s+', '', t)))
                    if in_refs: ref_has_labels = None
                    continue
                # heading continuation (wrapped heading)
                if elems and elems[-1]['type'] == 'h' and prev is None and elems[-1]['lines'][-1]['pno'] == p['pno']:
                    hp = elems[-1]['lines'][-1]
                    if (l['col'] == hp['col'] and abs(l['size'] - hp['size']) < 0.6 and 0 < l['base'] - hp['base'] < 1.6 * hp['size']
                            and (self.bold_frac(l) > 0.8) == (self.bold_frac(hp) > 0.8) and len(l['text']) < 90 and self.bold_frac(l) > 0.8):
                        elems[-1]['lines'].append(l); continue
                # references
                if in_refs:
                    t = l['text'].strip()
                    lab = re.match(r'^\[(\d+)\]\s*', t)
                    if ref_has_labels is None: ref_has_labels = bool(lab)
                    newref = bool(lab) if ref_has_labels else (cur is None or ind <= 1.5 and (prev is None or prev['x0'] - col[0] > 1.5 or (prev['x1'] < col[1] - 2.5 * l['size'])))
                    if newref or cur is None:
                        flush(); cur = dict(type='ref', lines=[l], num=int(lab.group(1)) if lab else None)
                    else:
                        cur['lines'].append(l)
                    prev = l; continue
                # monospace block
                mono = sum(len(s['text'].strip()) for s in l['spans'] if lib.style_of(s) & {'c'}) / max(1, len(l['text'].strip()))
                if mono > 0.8 and len(l['text'].strip()) > 0:
                    if cur is None or cur['type'] != 'pre':
                        flush(); cur = dict(type='pre', lines=[l])
                    else: cur['lines'].append(l)
                    prev = l; continue
                # list item?
                lab = self.BULLET.match(l['text'].strip()) if (ind >= 0 or l['text'].strip()[:1] in '•∙●▪‣◦') else None
                en = self.ENUM.match(l['text'].strip())
                is_item = False
                if lab and (ind >= 4 or l['text'].strip()[0] in '•∙●▪‣◦'): is_item = True
                elif en and abs(ind) >= 6: is_item = True   # hanging labels may sit left of the body margin too
                newp = False
                if is_item:
                    flush(); cur = dict(type='li', lines=[l], hang=None, ordered=bool(en and not lab)); prev = l; continue
                if cur is None: newp = True
                elif cur['type'] == 'pre': flush(); newp = True
                else:
                    pl = prev
                    if pl is None: newp = True
                    else:
                        same_col = (pl['pno'] == l['pno'] and pl['col'] == l['col'])
                        dy = l['base'] - pl['base']
                        pind = pl['x0'] - p['cols'][pl['col']][0] if pl['pno'] == l['pno'] else pl['x0'] - self.pages[pl['pno']]['cols'][pl['col']][0]
                        pcol = self.pages[pl['pno']]['cols'][pl['col']]
                        pfull = pl['x1'] >= pcol[1] - 1.9 * pl['size']
                        if not same_col or dy < -2:
                            newp = not (ind <= 3 and pfull and not re.search(r'[.!?]$', pl['text'].strip()) or (ind <= 3 and pfull and l['text'][:1].islower()))
                        else:
                            if cur['type'] == 'li' and cur.get('ordered') and cur['hang'] is None and len(cur['lines']) == 1 \
                                    and pl is cur['lines'][0] and pind >= 4 and ind <= 2 and dy < 1.38 * pitch:
                                # "a) Multigrid: We solve ..." -- an enumerated run-in head at paragraph indent whose lines return to the
                                # left margin is a paragraph, not a hanging list item
                                cur['type'] = 'p'; newp = False
                            elif cur['type'] == 'li':
                                if cur['hang'] is None and ind > pind + 3: cur['hang'] = l['x0']
                                if cur['hang'] is not None and abs(l['x0'] - cur['hang']) <= 4: newp = False
                                elif cur['hang'] is None and ind <= 2 and pind <= 2 and len(cur['lines']) >= 1:
                                    # no hanging indent: the item's lines return to the margin like a paragraph's
                                    newp = dy > 1.38 * pitch or (not pfull and bool(re.search(r'[.!?:]\s*$', pl['text'].strip())) and bool(re.match(r'^[A-Z0-9(\[“"]', l['text'].strip())))
                                elif ind <= 2: newp = True
                                else: newp = ind > 6 and abs(l['x0'] - (cur['hang'] or 1e9)) > 4
                            else:
                                if dy > 1.38 * pitch: newp = True
                                elif ind >= 7 and pind < ind - 3: newp = True
                                elif ind <= 3 and not pfull and re.search(r'[.!?:]\s*$', pl['text'].strip()) and re.match(r'^[A-Z0-9(\[“"]', l['text'].strip()): newp = True
                                else: newp = False
                    for bp in self.spec['parbreak_before']:
                        if re.search(bp, l['text'].strip()): newp = True
                    for jb in self.spec['join_before']:
                        if re.search(jb, l['text'].strip()): newp = False
                if newp:
                    flush(); cur = dict(type='p', lines=[l])
                else:
                    cur['lines'].append(l)
                prev = l
        flush()
        self.elems = elems

    def place_floats(self):
        elems = self.elems
        if not self.spec['place_floats']: return
        def sec_of(i):
            return sum(1 for e in elems[:i] if e['type'] == 'h' and e['level'] == 2)
        def text_of(e):
            if e['type'] in ('p', 'li', 'ref'):
                return ' '.join(l['text'] for l in e['lines'])
            return ''
        moves = []
        for idx, e in enumerate(elems):
            if e['type'] not in ('fig', 'table'): continue
            fl = e['fl']; key = '%s%s' % ('F' if e['type'] == 'fig' else 'T', fl['num'])
            if key in self.spec['float_at']: moves.append((idx, self.spec['float_at'][key])); continue
            num = re.escape(str(fl['num']))
            pat = re.compile(r'\b(Fig\.?|Figure|Figs\.?|Figures)\s*(?:\d+\s*(?:,|and|–|-)\s*)*%s\b' % num) if e['type'] == 'fig' else re.compile(r'\b(Tab\.?|Table|Tables)\s*(?:\d+\s*(?:,|and|–|-)\s*)*%s\b' % num)
            k = None
            for j, x in enumerate(elems):
                if x['type'] in ('p', 'li') and pat.search(text_of(x)): k = j; break
            if k is None: continue
            if sec_of(k) != sec_of(idx): continue
            if k == idx - 1: continue
            moves.append((idx, k))
        # apply moves: remove & reinsert after target (keep original order among floats to the same target)
        moved = {}
        for idx, k in moves:
            if isinstance(k, str):
                continue
            moved.setdefault(k, []).append(elems[idx])
        mv_ids = {id(x) for xs in moved.values() for x in xs}
        out = []
        for j, x in enumerate(elems):
            if id(x) in mv_ids: continue
            out.append(x)
            if j in moved: out += moved[j]
        self.elems = out

    # ---- inline crops: a stacked fraction / odd inline formula the line model cannot hold becomes one inline image
    def apply_inline_crops(self, crops=None, k0=0):
        """spec 'inline_crops': [{"page": 11, "bbox": [x0, y0, x1, y1]}]  (PDF pt, top-left origin).
        Every span whose centre lies in bbox leaves its line; the ink of bbox is rendered once as an inline mask image
        that takes the place of the spans in the host line (the line on the same baseline next to bbox).  Lines that MuPDF cut
        off the host line on the same baseline (text right after the fraction) are merged back into it."""
        if crops is None:
            self.inline_html = {}
            crops = self.spec['inline_crops']
        for k, ic in enumerate(crops, k0):
            pg = ic['page']; bx0, by0, bx1, by1 = ic['bbox']
            p = self.pages[pg - 1]
            inside = []
            for l in p['lines']:
                if l['role'] is not None: continue
                ss = [s for s in l['spans'] if bx0 <= (s['x0'] + s['x1']) / 2 <= bx1 and by0 <= (s['y0'] + s['y1']) / 2 <= by1]
                if ss: inside.append((l, ss))
            if not inside:
                self.report['warnings'].append('inline crop p%d %s: no text inside' % (pg, ic['bbox'])); continue
            ids = {id(s) for _, ss in inside for s in ss}
            axis = (by0 + by1) / 2
            size = max(l['size'] for l, _ in inside)
            # host line: a line with spans outside bbox, touching it on the left (else right), baseline nearest to the formula axis
            host = None; hk = None
            for l in p['lines']:
                if l['role'] is not None: continue
                rest = [s for s in l['spans'] if id(s) not in ids]
                if not rest or l['size'] < 0.87 * self.bs: continue
                dl = bx0 - max(s['x1'] for s in rest if s['x1'] <= bx0 + 2) if any(s['x1'] <= bx0 + 2 for s in rest) else None
                dr = min(s['x0'] for s in rest if s['x0'] >= bx1 - 2) - bx1 if any(s['x0'] >= bx1 - 2 for s in rest) else None
                d = min([x for x in (dl, dr) if x is not None] or [99])
                if d > 3 * size or not (by0 - 3 <= l['base'] <= by1 + 3): continue
                key = (abs(l['base'] - axis - 0.3 * size), d)
                if host is None or key < hk: host, hk = l, key
            if host is None:
                self.report['warnings'].append('inline crop p%d %s: no host line' % (pg, ic['bbox'])); continue
            # same-baseline neighbours (MuPDF block split) chain onto the host
            chain = [host]; used = {id(host)}
            grown = True
            while grown:
                grown = False
                cx0 = min(s['x0'] for c in chain for s in c['spans'] if id(s) not in ids)
                cx1 = max(s['x1'] for c in chain for s in c['spans'] if id(s) not in ids)
                for l in p['lines']:
                    if l['role'] is not None or id(l) in used or abs(l['base'] - host['base']) > 1.0 or l['size'] < 0.87 * self.bs: continue
                    rest = [s for s in l['spans'] if id(s) not in ids]
                    if not rest: continue
                    lx0 = min(s['x0'] for s in rest); lx1 = max(s['x1'] for s in rest)
                    if -2 <= lx0 - max(cx1, bx1) <= 2.6 * size or -2 <= min(cx0, bx0) - lx1 <= 2.6 * size:
                        chain.append(l); used.add(id(l)); grown = True; break
            # render the ink of bbox
            rect = self.clamp_rect(p, (bx0, by0, bx1, by1), [l for l, _ in inside] + chain)
            a = self.crop(pg - 1, rect, 'I%d' % (k + 1), mode='mask', scale=4.0, pad=0.6)
            r = a['rect']
            em = a['wpt'] / self.bs
            drop = (r[3] - host['base']) / self.bs
            st = 'display:inline-block;width:%.3fem;vertical-align:%.3fem;' % (em, -drop)
            self.inline_html[k] = self.img_markup(a, st)
            self.report.setdefault('inline_crops', []).append(dict(page=pg, bbox=[round(v, 1) for v in rect], file=a['file']))
            img = dict(x0=bx0, x1=bx1, y0=r[1], y1=r[3], ox=bx0, oy=host['base'], size=host['size'], font='__inline__', flags=0, color=0,
                       text='%d' % k, lid=list(host['spans'][0]['lid']))
            seg = [s for c in chain for s in c['spans'] if id(s) not in ids] + [img]
            seg.sort(key=lambda s: (s['x0'], s['oy']))
            new = lib.make_line(seg, dict(base=host['base'], size=host['size']), host['blk'], p['pno'])
            new['toks'] = [(t, frozenset(st_), kd) for t, st_, kd in new['toks']]
            keep = {kk: host[kk] for kk in ('id', 'role', 'col')}
            host.update(new); host.update(keep)
            for c in chain[1:]:
                c['role'] = 'drop'; self.report['dropped'].append((pg, c['text'][:60], 'inline'))
            for l, ss in inside:
                if l is host or id(l) in used: continue
                rest = [s for s in l['spans'] if id(s) not in ids]
                if not rest:
                    l['role'] = 'drop'; self.report['dropped'].append((pg, l['text'][:60], 'inline'))
                else:
                    new = lib.make_line(sorted(rest, key=lambda s: (s['x0'], s['oy'])), dict(base=l['base'], size=l['size']), l['blk'], p['pno'])
                    new['toks'] = [(t, frozenset(st_), kd) for t, st_, kd in new['toks']]
                    keep = {kk: l[kk] for kk in ('id', 'role', 'col')}
                    l.update(new); l.update(keep)

    def auto_math_crops(self):
        """spec 'math_crops': {"garbled": "CMSY"} -- for a PDF whose math font has a wrong Unicode map (CMSY minus read as an up arrow ...).
        Every run of consecutive math-font spans in a text line that contains a span of the garbled font becomes an inline picture."""
        cfg = self.spec.get('math_crops')
        if not cfg: return
        bad = re.compile(cfg.get('garbled', 'CMSY'))
        mathf = re.compile(cfg.get('math', r'^(CM|MSBM|MSAM|LMMath|LMRoman.*Math|Symbol|TeX)'))
        crops = []
        for p in self.pages:
            for l in p['lines']:
                if l['role'] is not None or l['size'] < 0.87 * self.bs: continue
                sp = sorted(l['spans'], key=lambda s: s['x0'])
                runs = []; run = []
                for s in sp:
                    ok = bool(mathf.search(s['font'])) or not s['text'].strip()
                    if ok and (not run or s['x0'] - run[-1]['x1'] <= 0.7 * l['size']): run.append(s)
                    else:
                        runs.append(run)
                        run = [s] if ok else []
                runs.append(run)
                for run in runs:
                    run = [s for s in run if s['text'].strip()]
                    if not run or len(run) >= len(sp) or not any(bad.search(s['font']) for s in run): continue
                    x0 = min(s['x0'] for s in run); x1 = max(s['x1'] for s in run)
                    y0 = min(s['y0'] for s in run); y1 = max(s['y1'] for s in run)
                    for m in p['lines']:      # sub/superscripts that MuPDF put in lines of their own
                        if m is l or m['size'] >= 0.87 * l['size'] or abs(m['base'] - l['base']) > 0.8 * l['size']: continue
                        for s in m['spans']:
                            if x0 - 1 <= (s['x0'] + s['x1']) / 2 <= x1 + 1: y0 = min(y0, s['y0']); y1 = max(y1, s['y1'])
                    crops.append(dict(page=p['pno'] + 1, bbox=[x0 - 0.3, y0, x1 + 0.3, y1]))
        if crops:
            self.apply_inline_crops(crops, k0=len(self.spec['inline_crops']))
            self.report['warnings'].append('math_crops: %d inline formulas set as pictures' % len(crops))

    # ---- emit
    def clamp_rect(self, p, rect, chain):
        """narrow a crop vertically so that the descenders / ascenders of the text lines above and below do not leak in"""
        x0, y0, x1, y1 = rect
        if not chain: return rect
        ids = set(id(c) for c in chain)
        size = max(c['size'] for c in chain)
        tb = min(c['base'] for c in chain); bb_ = max(c['base'] for c in chain)
        for m in p['lines']:
            if id(m) in ids or m['x1'] < x0 or m['x0'] > x1: continue
            if m['base'] < tb - 0.25 * size:
                inkbot = m['base'] + 0.27 * m['size']
                if inkbot < tb - 0.4 * size: y0 = max(y0, inkbot)
            elif m['base'] > bb_ + 0.25 * size:
                inktop = m['base'] - 0.74 * m['size']
                if inktop > bb_ + 0.1 * size: y1 = min(y1, inktop)
        return (x0, y0, x1, y1)

    def eq_html(self, eq):
        bb = eq['bbox']; p = self.pages[eq['pno']]
        pad = 2.5
        self.neq += 1
        rect = self.clamp_rect(p, (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad), eq['lines'])
        a = self.crop(eq['pno'], rect, 'E%d' % self.neq, mode='mask', scale=4.0, pad=1.0)
        em = a['wpt'] / self.bs
        st = 'flex:0 1 auto;width:%.2fem;min-width:%.2fem;max-width:100%%;margin:0 auto;' % (em, 0.62 * em)
        num = ''
        if eq.get('num'): num = '<span class="eqn">%s</span>' % esc(eq['num'])
        self.report['equations'] += 1
        return '<div class="eq">%s%s</div>' % (self.img_markup(a, st), num)

    def float_html(self, e):
        fl = e['fl']
        cap = self.caption_html(fl)
        if e['type'] == 'table':
            self.report['tables'] += 1
            t = None
            if self.spec['tables'].get('%s' % fl['num'], {}).get('mode') == 'image' or not fl['lines']:
                if fl['bbox']: t = self.table_image(fl)
            else:
                tb = self.build_table(fl)
                if tb and fl['bbox'] and self.table_texty(tb):
                    t = self.table_image(fl)
                    self.report['warnings'].append('table %s is prose-like: set as an image' % fl['num'])
                elif tb: t = '<div class="tw">%s</div>' % tb
            return '<figure class="tbl"><figcaption>%s</figcaption>%s</figure>' % (cap, t or '')
        self.nfig += 1
        self.report['figures'] += 1
        if not fl['bbox']:
            return '<figure><figcaption>%s</figcaption></figure>' % cap
        bb = fl['bbox']
        a = self.crop(fl['pno'], bb, 'F%s' % fl['num'], mode=fl.get('mode'))
        return '<figure>%s<figcaption>%s</figcaption></figure>' % (self.img_markup(a), cap)

    def text_of_lines(self, lines):
        return re.sub(r'\s+', ' ', toks_html(self.para_tokens(lines))).strip()

    def emit(self):
        out = []
        listbuf = []
        def flush_list():
            nonlocal listbuf
            if listbuf:
                ordered = listbuf[0]['ordered']
                tag = 'ol' if ordered else 'ul'
                items = []
                for it in listbuf:
                    h = self.text_of_lines(it['lines'])
                    if not ordered: h = re.sub(r'^(?:[•·∙◦▪●‣–—-])\s*', '', h)
                    items.append('<li>%s</li>' % h)
                out.append('<%s%s>%s</%s>' % (tag, ' style="list-style:none;padding-left:0"' if ordered else '', ''.join(items), tag))
                listbuf = []
        reflist = []
        def flush_refs():
            nonlocal reflist
            if reflist:
                items = []; exp = 1
                for r in reflist:
                    h = self.text_of_lines(r['lines'])
                    h = re.sub(r'^\[\d+\]\s*', '', h)
                    if r['num'] is not None and r['num'] != exp: items.append('<li value="%d">%s</li>' % (r['num'], h)); exp = r['num'] + 1
                    else:
                        items.append('<li>%s</li>' % h); exp += 1
                out.append('<ol class="refs">%s</ol>' % ''.join(items))
                reflist = []
        for e in self.elems:
            t = e['type']
            if t != 'li': flush_list()
            if t != 'ref': flush_refs()
            if t == 'h':
                out.append('<h%d>%s</h%d>' % (e['level'], self.heading_html(e['lines']), e['level']))
            elif t == 'p':
                h = self.text_of_lines(e['lines'])
                if h: out.append('<p>%s</p>' % h)
            elif t == 'li':
                if listbuf and listbuf[0]['ordered'] != e['ordered']: flush_list()
                listbuf.append(e)
            elif t == 'ref': reflist.append(e)
            elif t == 'pre':
                ls = e['lines']; x0 = min(l['x0'] for l in ls); cw = max(1.0, ls[0]['size'] * 0.6)
                rows = []
                for l in ls: rows.append(' ' * int(round((l['x0'] - x0) / cw)) + esc(l['text'].strip()))
                out.append('<pre>%s</pre>' % '\n'.join(rows))
            elif t in ('fig', 'table'): out.append(self.float_html(e))
            elif t == 'eq': out.append(self.eq_html(e['eq']))
        flush_list(); flush_refs()
        h = '\n'.join(out)
        h = re.sub('(\\d+)', lambda m: self.inline_html.get(int(m.group(1)), ''), h)
        h = lib.fix_accents(h)
        for a, b in self.spec['replace']:
            h = re.sub(a, b, h)
        return h

    # ---- driver
    def run(self):
        self.mark_running()
        self.apply_start_end()
        self.apply_inline_crops()
        self.find_floats()
        self.apply_spec_figures()
        self.find_equations()
        self.auto_math_crops()
        self.drop_front_footnotes()
        self.assemble()
        self.place_floats()
        h = self.emit()
        fn = os.path.join(self.out, 'pf', self.pid + '.htm')
        open(fn, 'w', encoding='utf-8').write(h)
        self.report['bytes'] = len(h.encode('utf-8'))
        self.report['assets'] = self.assets
        json.dump(self.report, open(os.path.join(self.out, self.pid + '.report.json'), 'w'), indent=1, ensure_ascii=False)
        return h

    # ---- debug overlay
    def overlay(self, pages=None):
        os.makedirs(os.path.join(self.out, 'debug'), exist_ok=True)
        col = {None: (0, 120, 255), 'drop': (160, 160, 160), 'cap': (255, 140, 0), 'tab': (0, 170, 0), 'figtxt': (200, 0, 200), 'eq': (220, 0, 0), 'eqnum': (220, 0, 0)}
        for p in self.pages:
            if pages and (p['pno'] + 1) not in pages: continue
            sc = 1.6
            pix = self.doc[p['pno']].get_pixmap(matrix=fitz.Matrix(sc, sc), alpha=False)
            img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples); d = ImageDraw.Draw(img, 'RGBA')
            for l in p['lines']:
                c = col.get(l['role'], (0, 0, 0))
                d.rectangle([l['x0'] * sc, l['y0'] * sc, l['x1'] * sc, l['y1'] * sc], outline=c + (255,), fill=c + (25,))
            for fl in self.floats:
                if fl['pno'] == p['pno'] and fl['bbox']:
                    b = fl['bbox']; d.rectangle([b[0] * sc, b[1] * sc, b[2] * sc, b[3] * sc], outline=(255, 0, 255, 255), width=3)
                    d.text((b[0] * sc + 3, b[1] * sc + 3), '%s %s' % (fl['kind'], fl['num']), fill=(255, 0, 255, 255))
            for e in self.eqs:
                if e['pno'] == p['pno']:
                    b = e['bbox']; d.rectangle([b[0] * sc, b[1] * sc, b[2] * sc, b[3] * sc], outline=(255, 0, 0, 255), width=3)
            img.save(os.path.join(self.out, 'debug', 'p%02d.png' % (p['pno'] + 1)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pdf'); ap.add_argument('id')
    ap.add_argument('--spec'); ap.add_argument('--out', default='out'); ap.add_argument('--debug', action='store_true')
    a = ap.parse_args()
    spec = load_spec(a.spec)
    c = Conv(a.pdf, a.id, spec, a.out, a.debug)
    h = c.run()
    if a.debug: c.overlay()
    r = c.report
    print('%s: %d bytes, %d figures, %d tables, %d equations, %d assets; warnings: %s' % (a.id, r['bytes'], r['figures'], r['tables'], r['equations'], len(r['assets']), r['warnings'][:5]))

if __name__ == '__main__':
    main()
