"""Share cards (1200x630 JPEG) for the alphaXiv-only papers, in the layout of img/card-2612-05388.jpg.
usage: python3 work/cards/mkcard_ax.py [slug ...]     (from the work root; needs PIL, so no -I; the snapshot helper work/snap is built from cards/snap.swift)
Writes site-src/img/card-2612-<slug>.jpg and p2h/out/<slug>/card.json ({"alt": ...}, read by p2h/assemble.py).
The art is the paper's first figure when it has one (else the take is set large across the card)."""
import os, re, sys, json, html, subprocess
from PIL import Image, ImageChops

ROOT = os.path.abspath('.')
FONTS = ROOT + '/site-src/fonts/'
OUT = ROOT + '/work/cards/'
P2H = ROOT + '/p2h/'
ORDER = json.load(open(P2H + 'out/order.json'))

# one sentence each, every number taken from the abstract
TAKE = {
    'flashns': 'The contracted derivative state is one polynomial order smaller than the full jet.',
    'gpu-remeasurement': 'A published B300 convolution deficit does not reproduce: 6.15× and 3.07× the reported throughput.',
    'packed-attn': 'The BF16 packed forward no longer collapses (0.745 of uniform); the MXFP8 forward still does (0.066).',
    'bf16floor': 'In bf16 the divergence is independent of the share of perturbed elements over a 256-fold range.',
    'fastmuon': 'Cuts Qwen3-8B’s optimizer step on two nodes by a further 69%.',
    'flashdelta': 'Forward and backward together run a median 2.05× faster than FLA’s Triton kernels.',
    'flashindex': 'Fusing top-k into the indexer pays off for one long request against vLLM’s top-k.',
    'shuffletc': 'Reaches 1.43× the FP64 vector peak per clock on chip and 1.27× in absolute FLOP/s.',
    'steptax': 'Standalone quantization takes about 1% of the step; the dense GEMMs run 6.6% above their floor.',
    'host': 'Idle-core spinners remove a slow level of host time, but end to end the gain is 1.09×, below the bar.',
    'reentry': 'Below-capacity instability comes only from reentry; lossless preemption removes it.',
    'tailplace': 'Coarsest levels in one thread block save 12.4% of a V-cycle and 20.1% of an F-cycle on the small grid.',
}


def split_title(t):
    m = re.search(r'[:?] ', t)
    if not m:
        return t, ''
    k = m.start() + (1 if t[m.start()] == '?' else 0)
    return t[:k], t[m.end():] if t[m.start()] == ':' else t[k:].strip()


def trim(src, dst, pad=8):
    im = Image.open(src)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA'); bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im); im = bg
    im = im.convert('RGB')
    bg = Image.new('RGB', im.size, (255, 255, 255))
    bb = ImageChops.difference(im, bg).convert('L').point(lambda v: 255 if v > 12 else 0).getbbox()
    if bb:
        x0, y0, x1, y1 = bb
        im = im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)))
    im.save(dst)
    return im.size


def caption1(slug):
    t = open(P2H + 'out/%s/pf/2612-%s.htm' % (slug, slug), encoding='utf-8').read()
    m = re.search(r'<figcaption>\s*(?:<[^>]+>)*Figure 1[:.]?\s*(.*?)</figcaption>', t, re.S)
    if not m:
        return ''
    c = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))); c = re.sub(r'\s+', ' ', c).strip()
    return c


def build(slug):
    h = json.load(open(P2H + 'out/%s/head.json' % slug))
    title = re.sub(r'\s+', ' ', h['title']).strip()
    main, sub = split_title(title)
    au = h['authors']
    art_src = P2H + 'out/%s/pf/2612-%s-F1.webp' % (slug, slug)
    art = None
    if os.path.exists(art_src):
        art = '%sart-%s.png' % (OUT, slug)
        trim(art_src, art)
    big = len(main) <= 24
    au_html, au_cls = (('<br>'.join(html.escape(a) for a in au), 'au') if len(au) <= 3 else (html.escape(', '.join(au)), 'au long'))
    take = re.sub(r'(\d[\d.,%]*[–-]\d[\d.,]*×?)', r'<span style="white-space:nowrap">\1</span>', html.escape(TAKE[slug]))
    page = '''<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:S;src:url(%(f)sss4-latin-700-normal.woff2);font-weight:700}
@font-face{font-family:S;src:url(%(f)sss4-latin-400-normal.woff2);font-weight:400}
@font-face{font-family:S;src:url(%(f)sss4-latin-400-italic.woff2);font-weight:400;font-style:italic}
@font-face{font-family:I;src:url(%(f)sinter-latin-400-normal.woff2);font-weight:400}
*{box-sizing:border-box;margin:0}
html,body{width:1200px;height:630px;background:#fff;overflow:hidden}
body{position:relative;color:#111}
h1{position:absolute;left:60px;top:%(ttop)spx;width:1090px;font:700 %(tsize)spx/%(tlh)spx S,Georgia,serif;letter-spacing:-.005em}
h1 em{display:block;margin-top:%(sgap)spx;font:italic 400 30px/1.3 S,Georgia,serif;letter-spacing:0;color:#111}
.row{position:absolute;left:60px;right:50px;top:232px;bottom:52px}
.take{position:absolute;left:0;top:14px;width:%(tw)spx;font:400 %(tfs)spx/1.27 S,Georgia,serif;color:#6b6b6b}
.foot{position:absolute;left:0;bottom:0;width:480px}
.rule{width:57px;height:3px;background:#3377ca;margin-bottom:22px}
.au{font:400 22px/33px I,Helvetica,Arial,sans-serif;color:#111}
.au.long{font-size:18px;line-height:25px}
.id{margin-top:6px;font:400 22px/33px I,Helvetica,Arial,sans-serif;color:#3377ca}
.fig{position:absolute;left:450px;right:0;top:0;bottom:0;display:flex;align-items:center;justify-content:center}
.fig img{max-width:100%%;max-height:100%%;display:block}
</style>
<h1>%(main)s%(sub)s</h1>
<div class="row"><p class="take">%(take)s</p>
<div class="foot"><div class="rule"></div><p class="%(aucls)s">%(au)s</p><p class="id">alphaXiv %(pid)s</p></div>
%(fig)s</div>
<script>var h=document.querySelector('h1'),r=document.querySelector('.row'),b=h.getBoundingClientRect().bottom+26;if(b>232){r.style.top=b+'px'}</script>''' % dict(
        f='file://' + FONTS, main=html.escape(main), sub=('<em>%s</em>' % html.escape(sub)) if sub else '', take=take, pid=h['id'],
        fig=('<div class="fig"><img src="file://%s"></div>' % art) if art else '', au=au_html, aucls=au_cls,
        ttop=52 if not big else 44, tsize=48 if not big else 66, tlh=55 if not big else 72, sgap=10 if not big else 6,
        tw=400 if art else 1000, tfs=26 if art else 38)
    hp = '%s2612-%s.html' % (OUT, slug)
    open(hp, 'w', encoding='utf-8').write(page)
    png = '%s2612-%s.png' % (OUT, slug)
    r = subprocess.run(['./work/snap', hp, png, '1200', '630', '1'], capture_output=True, text=True)
    im = Image.open(png).convert('RGB')
    if im.size != (1200, 630):
        im = im.resize((1200, 630), Image.LANCZOS)
    jpg = ROOT + '/site-src/img/card-2612-%s.jpg' % slug
    im.save(jpg, quality=86, optimize=True, progressive=True)
    cap = caption1(slug) if art else ''
    if art:
        alt = "The paper's title, authors and alphaXiv number beside its Figure 1: %s" % (cap[:230].rstrip() + ('…' if len(cap) > 230 else '')) if cap else "The paper's title, authors and alphaXiv number beside its first figure."
    else:
        alt = "The paper's title, authors and alphaXiv number, with its result: %s" % TAKE[slug]
    json.dump(dict(alt=alt), open(P2H + 'out/%s/card.json' % slug, 'w'), ensure_ascii=False)
    print(slug, r.stdout.strip()[:60], r.stderr.strip()[:120], 'art' if art else 'text-only', os.path.getsize(jpg) // 1024, 'KB')


if __name__ == '__main__':
    for s in (sys.argv[1:] or ORDER):
        build(s)
