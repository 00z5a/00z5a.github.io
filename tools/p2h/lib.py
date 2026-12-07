# p2h/lib.py -- PDF page -> lines of styled runs (extraction layer)
import sys, os, re, json, math, unicodedata
sys.path.append(__import__('site').getusersitepackages())
import fitz

FLAGS = (fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_PRESERVE_WHITESPACE |
         fitz.TEXT_MEDIABOX_CLIP | fitz.TEXT_CID_FOR_UNKNOWN_UNICODE)

LIG = {'ﬀ':'ff','ﬁ':'fi','ﬂ':'fl','ﬃ':'ffi','ﬄ':'ffl','ﬅ':'st','ﬆ':'st',
       '­':'',' ':' ',' ':' ',' ':' ',' ':' ',' ':' ',' ':' ','​':''}
ACC = {'¨':{'a':'ä','o':'ö','u':'ü','e':'ë','i':'ï','A':'Ä','O':'Ö','U':'Ü','E':'Ë','I':'Ï'},
       '´':{'a':'á','e':'é','i':'í','o':'ó','u':'ú','A':'Á','E':'É','I':'Í','O':'Ó','U':'Ú'},
       '`':{'a':'à','e':'è','i':'ì','o':'ò','u':'ù'},
       'ˆ':{'a':'â','e':'ê','i':'î','o':'ô','u':'û'},
       '˜':{'n':'ñ','a':'ã','o':'õ','N':'Ñ'},
       'ˇ':{'c':'č','s':'š','z':'ž','C':'Č','S':'Š','Z':'Ž','r':'ř','e':'ě','n':'ň'},
       '¸':{'c':'ç','C':'Ç'},
       '¯':{'a':'ā','e':'ē','i':'ī','o':'ō','u':'ū'}}

_GREEK_EXTRA = {'NABLA':'∇','PARTIAL DIFFERENTIAL':'∂','EPSILON SYMBOL':'ϵ','THETA SYMBOL':'ϑ','KAPPA SYMBOL':'ϰ',
                'PHI SYMBOL':'ϕ','RHO SYMBOL':'ϱ','PI SYMBOL':'ϖ'}

def math_alnum(ch):
    """Mathematical Alphanumeric char -> (plain char, style) ; style in '', 'i', 'b', 'bi', 'x' (keep)"""
    cp = ord(ch)
    if ch == 'ℎ': return 'h', 'i'
    if not (0x1d400 <= cp <= 0x1d7ff): return None
    try: nm = unicodedata.name(ch)
    except ValueError: return None
    m = re.match(r'MATHEMATICAL (.*?)(?: (CAPITAL|SMALL))? ([A-Z]+(?: [A-Z]+)*)$', nm)
    if not m: return None
    sty, cs, base = m.group(1), m.group(2), m.group(3)
    if sty in ('ITALIC',): s = 'i'
    elif sty == 'BOLD': s = 'b'
    elif sty == 'BOLD ITALIC': s = 'bi'
    elif sty in ('SANS-SERIF', 'MONOSPACE', 'SANS-SERIF ITALIC', 'SANS-SERIF BOLD', 'SANS-SERIF BOLD ITALIC'):
        s = 'i' if 'ITALIC' in sty and 'BOLD' not in sty else ('b' if 'BOLD' in sty and 'ITALIC' not in sty else ('bi' if 'BOLD' in sty else ''))
        if sty == 'MONOSPACE': s = ''
    else: return None   # script/fraktur/double-struck: keep as is
    if base in _GREEK_EXTRA: return _GREEK_EXTRA[base], ('' if base in ('NABLA','PARTIAL DIFFERENTIAL') else s)
    if len(base) == 1:
        return (base if cs == 'CAPITAL' else base.lower()), s
    if base == 'DIGIT' or base.startswith('DIGIT '):
        pass
    nm2 = 'GREEK %s LETTER %s' % (cs or 'SMALL', base)
    try: return unicodedata.lookup(nm2), s
    except KeyError: pass
    # digits: "MATHEMATICAL BOLD DIGIT ONE"
    m2 = re.match(r'MATHEMATICAL (.*?) DIGIT ([A-Z]+)$', nm)
    if m2:
        try: return unicodedata.lookup('DIGIT ' + m2.group(2)), ('b' if 'BOLD' in m2.group(1) else '')
        except KeyError: pass
    return None

def fix_accents(t):
    for a, mp in ACC.items():
        if a in t:
            t = re.sub(re.escape(a) + r'\s?([A-Za-z])', lambda m: mp.get(m.group(1), m.group(0)), t)
    return t

CLOSE_P = set(',.;:!?)]}\u2019\u201d%\u2026')
OPEN_P = set('([{\u2018\u201c')
HYPH = set('-\u2010\u2011')
REL_OPS = set('=\u2248\u2264\u2265\u2260<>\u2190\u2192\u21a6\u2208\u2282\u2286\u223c\u226a\u226b\u2261\u2245\u221d\u2243')
RE_ITAL = re.compile(r'(Ital|Obli|Slant|CMMI|CMTI|CMSL|MathItalic|TI$|-It$|It$)')
RE_BOLD = re.compile(r'(Bold|Medi$|Demi|Black|Heavy|CMBX|CMB10|-BI$|-Bd$|TB$|TBI$|SemiBd)')
RE_MONO = re.compile(r'(Mono|Cour|CMTT|Typewriter|Consol|Menlo|Inconsolata|SourceCode|LucidaConsole|FiraMono|CMITT)')
RE_CAPS = re.compile(r'(Caps|cmcsc|SmallCap|SC$)')
RE_MATHFONT = re.compile(r'(CMMI|CMSY|CMEX|CMBSY|CMMIB|LMMath|MSBM|MSAM|rsfs|euex|eufm|eusm|txmi|txsy|txex|txsys|Math|STIX|Cambria|MTSY|MTMI|MTEX|Symbol|CMR\d|LMRoman\d+-Regular\Z)')

def style_of(s):
    f = s['font']; fl = s['flags']
    st = set()
    if (fl & 2) or RE_ITAL.search(f): st.add('i')
    if (fl & 16) or RE_BOLD.search(f): st.add('b')
    if (fl & 8) or RE_MONO.search(f): st.add('c')
    if RE_CAPS.search(f): st.add('sc')
    return st

def norm_text(t):
    if not t: return t
    o = []
    for ch in t:
        if ch in LIG: o.append(LIG[ch])
        elif '\ufe00' <= ch <= '\ufe0f': continue      # variation selector of a big operator / delimiter variant
        else: o.append(ch)
    return ''.join(o)

def span_tokens(s):
    """span dict -> list of (text, frozenset(style))"""
    st = style_of(s)
    out = []
    buf = ''
    def flush(b, stx):
        if b: out.append((b, frozenset(stx)))
    cur = ''
    for ch in norm_text(s['text']):
        ma = math_alnum(ch) if ord(ch) >= 0x1d400 or ch == 'ℎ' else None
        if ma:
            plain, ms = ma
            stx = set(st)
            if ms in ('i', 'bi'): stx.add('i')
            if ms in ('b', 'bi'): stx.add('b')
            if cur: flush(cur, st); cur = ''
            out.append((plain, frozenset(stx)))
        else:
            cur += ch
    flush(cur, st)
    return out

def extract_page(page, pno):
    W, H = page.rect.width, page.rect.height
    d = page.get_text('dict', flags=FLAGS)
    lines = []; rot = []
    for bi, b in enumerate(d['blocks']):
        if b['type'] != 0: continue
        spans = []
        for li, l in enumerate(b['lines']):
            dx, dy = l['dir']
            if abs(dy) > 0.2 or dx < 0.8:
                rot.append(dict(bbox=l['bbox'], text=''.join(s['text'] for s in l['spans'])))
                continue
            for s in l['spans']:
                if not s['text']: continue
                spans.append(dict(x0=s['bbox'][0], y0=s['bbox'][1], x1=s['bbox'][2], y1=s['bbox'][3],
                                  ox=s['origin'][0], oy=s['origin'][1], size=s['size'], font=s['font'],
                                  flags=s['flags'], color=s['color'], text=s['text'], lid=(bi, li)))
        lines += build_lines(spans, bi, pno)
    # graphics
    drawings = []
    try:
        for dr in page.get_drawings():
            r = dr['rect']
            drawings.append(dict(x0=r.x0, y0=r.y0, x1=r.x1, y1=r.y1, fill=dr.get('fill'), color=dr.get('color'),
                                 w=dr.get('width'), n=len(dr['items']), type=dr.get('type')))
    except Exception as e:
        pass
    images = []
    try:
        for im in page.get_image_info():
            r = im['bbox']; images.append(dict(x0=r[0], y0=r[1], x1=r[2], y1=r[3]))
    except Exception:
        pass
    links = []
    for lk in page.get_links():
        if lk.get('kind') == fitz.LINK_URI and lk.get('uri'):
            r = lk['from']; links.append(dict(x0=r.x0, y0=r.y0, x1=r.x1, y1=r.y1, uri=lk['uri']))
    return dict(pno=pno, W=W, H=H, lines=lines, drawings=drawings, images=images, links=links, rot=rot)

BIGOPS = set('\u2211\u220f\u2210\u222b\u222c\u222d\u222e\u22c3\u22c2\u22c1\u22c0\u2a01\u2a02\u2a00\u2a04\u2a06')
BIGBRK = set('[](){}\u23a1\u23a2\u23a3\u23a4\u23a5\u23a6\u23a7\u23a8\u23a9\u23ab\u23ac\u23ad\u239b\u239c\u239d\u239e\u239f\u23a0\u23aa\u27e8\u27e9\u2308\u2309\u230a\u230b')
RE_EXFONT = re.compile(r'(CMEX|txex|Ext|MTEX|LMMathExt)')
def is_bigspan(s):
    t = s['text']
    core = [c for c in t if not c.isspace() and not ('\ufe00' <= c <= '\ufe0f')]
    if not core: return False
    if not all(c in BIGOPS or c in BIGBRK for c in core): return False
    return any('\ufe00' <= c <= '\ufe0f' for c in t) or bool(RE_EXFONT.search(s['font'])) or any(c in BIGOPS for c in core)

def hug(m, g):
    """how tightly the spans of line-group m touch the glyph group g on its left and on its right (smaller = tighter)"""
    L = R = 6.0
    for s in m['spans']:
        if s.get('_big'): continue
        d = g['x0'] - s['x1']
        if -1.5 <= d < L: L = max(d, 0.0)
        d = s['x0'] - g['x1']
        if -1.5 <= d < R: R = max(d, 0.0)
    return L + R

def build_lines(spans, bi, pno):
    if not spans: return []
    groups = []
    for s in sorted(spans, key=lambda s: (round(s['oy'], 1), s['x0'])):
        for g in groups:
            if abs(g['base'] - s['oy']) <= 0.9:
                g['spans'].append(s); break
        else:
            groups.append(dict(base=s['oy'], spans=[s]))
    for g in groups:
        w = {}
        for s in g['spans']:
            n = len(s['text'].strip()) or 0.1
            w[round(s['size'], 1)] = w.get(round(s['size'], 1), 0) + n
        g['size'] = max(w.items(), key=lambda kv: kv[1])[0]
        g['x0'] = min(s['x0'] for s in g['spans']); g['x1'] = max(s['x1'] for s in g['spans'])
        g['nch'] = sum(len(s['text'].strip()) for s in g['spans'])
    # a big operator / delimiter (sum, product, integral, tall brackets) belongs to the nearest line it sits inside
    for g in groups:
        if not all(is_bigspan(s) for s in g['spans']): continue
        host = None
        for m in groups:
            if m is g or m.get('dead') or m['nch'] < 2 or all(is_bigspan(s) for s in m['spans']): continue
            if m['x0'] - 8 <= g['x0'] and g['x1'] <= m['x1'] + 8 and abs(m['base'] - g['base']) <= 1.3 * m['size']:
                # a raised display-size glyph can lie closer to the line above than to its own: take the line that hugs it
                key = (hug(m, g), abs(m['base'] - g['base']))
                if host is None or key < hostkey: host, hostkey = m, key
        if host is not None:
            for s in g['spans']: s['_big'] = True
            host['spans'] += g['spans']; g['dead'] = True
    groups = [g for g in groups if not g.get('dead')]
    for g in groups:
        w = {}
        for s in g['spans']:
            n = len(s['text'].strip()) or 0.1
            w[round(s['size'], 1)] = w.get(round(s['size'], 1), 0) + n
        g['size'] = max(w.items(), key=lambda kv: kv[1])[0]
        g['x0'] = min(s['x0'] for s in g['spans']); g['x1'] = max(s['x1'] for s in g['spans'])
        g['nch'] = sum(len(s['text'].strip()) for s in g['spans'] if not s.get('_big'))
    groups.sort(key=lambda g: g['base'])
    main = []
    for g in groups:
        host = None
        for m in groups:
            if m is g or m.get('script_of') is not None: continue
            if m['size'] >= g['size'] / 0.87 and abs(m['base'] - g['base']) <= 0.75 * m['size'] \
               and m['x0'] - 3 <= g['x0'] <= m['x1'] + 3 and m['nch'] >= 1 and g['nch'] <= max(m['nch'], 3) * 0.9 + 2:
                if host is None or abs(m['base'] - g['base']) < abs(host['base'] - g['base']): host = m
        if host is not None: g['script_of'] = host
    # a script group whose host is itself a script is invalid -> make it main
    for g in groups:
        h = g.get('script_of')
        if h is not None and h.get('script_of') is not None: g['script_of'] = None
    lines = []
    for g in groups:
        if g.get('script_of') is not None: continue
        sp = list(g['spans'])
        for sg in groups:
            if sg.get('script_of') is g: sp += sg['spans']
        sp.sort(key=lambda s: (s['x0'], s['oy']))
        # split into segments at big gaps
        segs = [[sp[0]]]
        for s in sp[1:]:
            prev = segs[-1][-1]
            gap = s['x0'] - max(p['x1'] for p in segs[-1])
            if gap > 2.6 * g['size'] and s['text'].strip(): segs.append([s])
            else: segs[-1].append(s)
        for seg in segs:
            lines.append(make_line(seg, g, bi, pno))
    lines.sort(key=lambda l: (l['base'], l['x0']))
    return lines

def make_line(seg, g, bi, pno):
    base = g['base']; size = g['size']
    toks = []   # (text, style frozenset, kind)
    prev = None
    for s in seg:
        sc = s['size']
        kind = ''
        if s.get('_big'): pass
        elif sc < size * 0.87 or ((s['flags'] & 1) and s['oy'] < base - 0.1 * size):
            if s['oy'] < base - 0.12 * size: kind = 'sup'
            elif s['oy'] > base + 0.08 * size: kind = 'sub'
        txt_toks = span_tokens(s)
        if prev is not None and txt_toks:
            gap = s['x0'] - prev['x1']
            first = txt_toks[0][0]
            lastc = prev['_t'][-1] if prev.get('_t') else ''
            if first and lastc and not first[0].isspace() and not lastc.isspace() and kind == prev.get('_k', '') == '':
                # at a font change (text -> math italic, roman -> italic, ...) a real word space can measure as little as
                # 1.0 pt (0.1 em), while an italic-correction gap after a math letter measures ~1.8 pt: a gap rule cannot tell them
                # apart, so a font change counts as a space unless the next glyph attaches to the left (, . ) - ...)
                fb = s['font'] != prev['font']
                need = gap >= (0.5 if fb else 0.12 * size)
                if first[0] in CLOSE_P or first[0] in HYPH or lastc in OPEN_P or first[0] == '/' or lastc == '/': need = False
                if first[0] in REL_OPS or lastc in REL_OPS: need = True
                if need: toks.append((' ', frozenset(), ''))
        for t, st in txt_toks:
            toks.append((t, st, kind))
        s['_t'] = ''.join(t for t, _ in txt_toks); s['_k'] = kind
        prev = s
    ys0 = min(s['y0'] for s in seg); ys1 = max(s['y1'] for s in seg)
    fonts = {}
    for s in seg:
        fonts[s['font']] = fonts.get(s['font'], 0) + len(s['text'].strip())
    mainfont = max(fonts.items(), key=lambda kv: kv[1])[0] if fonts else ''
    text = ''.join(t for t, _, _ in toks)
    return dict(pno=pno, blk=bi, x0=min(s['x0'] for s in seg), x1=max(s['x1'] for s in seg), y0=ys0, y1=ys1,
                base=base, size=size, font=mainfont, toks=toks, text=text, spans=seg,
                mathfrac=mathfrac(seg))

def mathfrac(seg):
    tot = 0; m = 0
    for s in seg:
        n = len(s['text'].strip())
        if not n: continue
        tot += n
        if RE_MATHFONT.search(s['font']) or any(ord(c) >= 0x1d400 for c in s['text']): m += n
    return m / tot if tot else 0.0
