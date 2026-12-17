#!/usr/bin/env python3
"""Keep the files that are derived from index.html in step with it.

index.html is the one page: the script, the styles, the lists, and for every essay only its title and byline
(<article id="a-K" data-lazy="af/K.htm" hidden>..</article>). An essay's text is the file af/K.htm (the markup that
follows the byline); a paper's text is pf/<id>.htm. Both are fetched when the article is opened. (.htm, not .html: Cloudflare
Pages answers a request for x.html with a redirect to x, which would cost every fetch a second round trip.)

Derived from them, and written by this script:
  plain.html   the page with every essay's text put back and without <script> and <base>: what a reader without
               scripts is sent to (the "Read the full text" link under an essay's title)
  COPIES       the SPA fallbacks: copies of index.html that differ from it in two lines, the canonical link and og:url, which
               name the address the copy is served at (research/3/index.html: https://dezhen.lu/research/3/)

  X.html       beside every X/index.html: the same page, so that /X answers 200 itself. Cloudflare Pages answers /X with a 308 to /X/
               when only X/index.html exists, and X's link-card crawler shows no card for a link that redirects with 308; with both
               files, /X and /X/ each answer 200 (checked with wrangler pages dev). The pages name absolute addresses and have
               <base href="/">, so being served one level up changes nothing.

  crawl        what a reader without scripts gets at an address of its own (a crawler, an agent's fetch tool, a text browser): the
               page's script cannot run for it, and an essay's or a paper's text is a file the script fetches. So every essay and
               paper address carries its own full text in the page's HTML, inside <section id="crawl"> (the region between
               <!--crawl--> and <!--/crawl-->): the copies hold it before their script, which removes it as the first thing it does; the loader
               stubs (article/4, research/6, article/N/<language> ..) hold it in their body, which the loader hides and then replaces with the
               page. The home page and the lists hold a list of links to every address instead. llms.txt lists them for agents.

Not derived, only checked (check_404): 404.html is written by hand, an independent page, since no route of the page relies on
it (every address the page can show has its own index.html, so the page never needs the host's 404 to open one). The share-card
stubs article/4, article/5 and research/6.. are edited by hand as well; img/og-icon.png is made by tools/og.py.

usage:  python3 -I tools/build.py            write them
        python3 -I tools/build.py --check    change nothing; exit 1 if one of them is out of date
"""
import json
import os
import re
import struct
import sys
from html import escape, unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPIES = ['research/index.html', 'research/1/index.html', 'research/2/index.html', 'research/3/index.html',
          'research/4/index.html', 'research/5/index.html', 'friend/index.html', 'contrib/index.html', 'article/index.html',
          'article/1/index.html', 'article/2/index.html', 'article/3/index.html']

SITE = 'https://dezhen.lu/'

# every essay also answers at article/n/<language>/ (jp is Japanese): a small page that puts index.html in its own place
ESSAYS = {1: 'revelation', 2: 'grace', 3: 'girona', 4: 'phenomena', 5: 'kami', 6: 'safety'}
LANGS = 'en zh jp de he fr es ko la ru pt nl vi th hi'.split()
CANON = '<link rel="canonical" href="%s">\n' % SITE
OGURL = '<meta property="og:url" content="%s">\n' % SITE
CARD = 'img/og-icon.png'  # the home page's share card, the icon drawn large (tools/og.py)

LAZY = re.compile(r'<article id="(a-[^"]+)"([^>]*?) data-lazy="af/([^"]+)\.htm"([^>]*)>(.*?)</article>'
                  r'<p class="pl"[^>]*><a href="plain\.html#[^"]+">[^<]*</a></p>', re.S)


def read(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', newline='') as f:
        return f.read()


CRAWL = re.compile(r'<!--crawl-->.*?<!--/crawl-->', re.S)
ARTICLE = re.compile(r'<article id="(a-[^"]+)"([^>]*)>(.*?)</article>', re.S)
REMOVE = "<script>var c=document.getElementById('crawl');c&&c.remove()</script>"
SFX = {'jp': 'ja'}  # the route's code for Japanese, and the code its files use
LCODE = {'zh': 'zh-Hans', 'jp': 'ja'}
STYLE0 = 'html{background:#fff}@media (prefers-color-scheme:dark){html{background:#000}}html[data-theme=light]{background:#fff}html[data-theme=dark]{background:#000}'
LOADER_STYLE = ('html.ld body{display:none}#crawl{max-width:46em;margin:0 auto;padding:16px 16px 72px;font:18px/1.55 Georgia,serif}'
                '#crawl img{max-width:100%;height:auto}@media (prefers-color-scheme:dark){#crawl{color:#eee}#crawl a{color:#8cf}}')


def put(text, content):
    """text with what lies between <!--crawl--> and <!--/crawl--> replaced by content."""
    assert len(CRAWL.findall(text)) == 1, 'a page does not have exactly one <!--crawl--> region'
    return CRAWL.sub(lambda m: '<!--crawl-->' + content + '<!--/crawl-->', text)


def routes(index):
    m = re.search(r"const ROUTES=\{(.*?)\},\n\s*RK=", index, re.S)
    return dict(re.findall(r"'([^']+)':'([^']+)'", m.group(1)))


def text_of(h):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', '', h))).strip()


def part(arts, aid):
    """(language, direction, markup) of an essay or a paper: its title and byline, then its text (a paper's is a file of its own)."""
    attrs, inner = arts[aid]
    f = re.search(r'data-full="([^"]+)"', attrs)
    if f:
        inner += read(f.group(1))
    g = re.search(r' lang="([^"]+)"', attrs)
    d = re.search(r' dir="([^"]+)"', attrs)
    return (g.group(1) if g else 'en'), (d.group(1) if d else ''), inner


def title_of(inner):
    m = re.search(r'<h1[^>]*>(.*?)</h1>', inner, re.S)
    return text_of(m.group(1)) if m else ''


def block(lang, dr, inner, remove):
    # an image without loading=lazy would be fetched before the script removes it
    inner = re.sub(r'<img (?![^>]*\bloading=)', '<img loading="lazy" ', inner)
    return '\n<section id="crawl" lang="%s"%s>\n<article>%s</article>\n</section>\n%s\n' % (
        lang, ' dir="%s"' % dr if dr else '', inner, REMOVE if remove else '')


def essay_part(key, code, arts):
    """The text of essay `key` in the language `code` of its route, or None where it has none in that language."""
    sfx = SFX.get(code, code)
    aid = 'a-' + key if code == 'en' else 'a-%s-%s' % (key, sfx)
    if aid in arts:
        return part(arts, aid)
    if key == 'revelation' and code != 'en' and os.path.exists(os.path.join(ROOT, 'revelation-%s.json' % sfx)):
        j = json.loads(read('revelation-%s.json' % sfx))
        c0 = j.get('c0', 1)
        h = '<h1>%s</h1>\n' % j['t'] + ''.join('<h2>%d</h2>\n%s' % (i + c0, ''.join('<p>%s</p>\n' % v for v in vs))
                                              for i, vs in enumerate(j['c']))
        if j.get('foot'):
            h += '<footer class="src">%s</footer>\n' % j['foot']
        return LCODE.get(code, sfx), 'rtl' if sfx == 'he' else '', h
    return None


def paper_meta(inner):
    by = re.search(r'<p class="by">(.*?)</p>', inner, re.S)
    ax = re.search(r'<a href="(https://(?:arxiv\.org|www\.alphaxiv\.org)/abs/[^"]+)"[^>]*>([^<]+)</a>', inner)
    return (text_of(by.group(1)) if by else ''), (ax.group(1) if ax else ''), (text_of(ax.group(2)) if ax else '')


def listing(arts, rt):
    """(essays, papers): [(route, title, ...)] in the order of their numbers."""
    nums = lambda pre: sorted(int(r.split('/')[1]) for r in rt if re.fullmatch(pre + r'/\d+', r))
    es, ps = [], []
    for n in nums('article'):
        key = rt['article/%d' % n]
        es.append(('article/%d' % n, title_of(part(arts, 'a-' + key)[2]), [c for c in LANGS if c != 'en' and essay_part(key, c, arts)]))
    for n in nums('research'):
        inner = part(arts, 'a-' + rt['research/%d' % n])[2]
        es_ = paper_meta(inner)
        ps.append(('research/%d' % n, title_of(inner)) + es_)
    return es, ps


def home_block(arts, rt):
    es, ps = listing(arts, rt)
    h = ['\n<section id="crawl" lang="en">\n<h2>Essays</h2>\n<ul>']
    for r, t, langs in es:
        h.append('<li><a href="/%s">%s</a>%s</li>' % (r, escape(t), ' (' + ', '.join('<a href="/%s/%s" hreflang="%s">%s</a>' % (
            r, c, LCODE.get(c, c), c) for c in langs) + ')' if langs else ''))
    h.append('</ul>\n<h2>Papers</h2>\n<ul>')
    for r, t, by, url, label in ps:
        h.append('<li><a href="/%s">%s</a>. %s%s</li>' % (r, escape(t), escape(by), '. <a href="%s">%s</a>' % (url, escape(label)) if url else ''))
    h.append('</ul>\n<p><a href="/llms.txt">llms.txt</a> · <a href="/sitemap.xml">sitemap.xml</a> · <a href="/Lu_Dezhen_CV_EN.pdf">CV (PDF)</a></p>\n</section>\n')
    return '\n'.join(h) + REMOVE + '\n'


def llms(arts, rt):
    es, ps = listing(arts, rt)
    o = ['# /0z5a (Dezhen Lu)', '',
         "> Essays and research papers by Dezhen Lu. Each address below answers with plain HTML that holds the full text: no script is needed to read it. "
         "The home page and the lists (/article/, /research/) are an index of the same addresses.", '', '## Essays', '']
    for r, t, langs in es:
        o.append('- [%s](%s%s/)%s' % (t, SITE, r, ': also at ' + ', '.join('%s%s/%s/' % (SITE, r, c) for c in langs) if langs else ''))
    o += ['', '## Papers', '']
    for r, t, by, url, label in ps:
        o.append('- [%s](%s%s/): %s%s' % (t, SITE, r, by, '. ' + label + ', ' + url if url else ''))
    o += ['', '## Other', '', '- [Sitemap](%ssitemap.xml)' % SITE, '- [CV, English (PDF)](%sLu_Dezhen_CV_EN.pdf)' % SITE,
          '- [CV, Chinese (PDF)](%sLu_Dezhen_CV_ZH.pdf)' % SITE, '']
    return '\n'.join(o)


def stub(text, title, content):
    """A loader stub with its own title and the text for crawlers in its body."""
    t = re.sub(r'<title>.*?</title>', lambda m: '<title>%s</title>' % escape(title + ' \u00b7 /0z5a' if title else '/0z5a'), text, count=1)
    return put(t, content)


def join(slim):
    """The page as it would be with every essay inline (placeholder + its fragment)."""
    used = []

    def sub(m):
        k = m.group(3)
        used.append(k)
        return '<article id="%s"%s%s>%s%s</article>' % (m.group(1), m.group(2), m.group(4), m.group(5), read('af/%s.htm' % k))

    full = LAZY.sub(sub, slim)
    n = len(re.findall(r'data-lazy="af/', slim))
    assert len(used) == n, 'a placeholder does not have the expected shape: %d of %d matched' % (len(used), n)
    assert len(set(used)) == len(used), 'two placeholders name the same fragment'
    return full


def plain(full):
    s = re.sub(r'<script\b[^>]*>.*?</script>\n?', '', full, flags=re.S)
    assert s.count('<base href="/" data-paths>\n') == 1, 'the <base> line is not as expected'
    s = s.replace('<base href="/" data-paths>\n', '')
    assert '<script' not in s and '<base' not in s
    return s


def as_copy(index, path):
    """index.html as the fallback at `path`: the same page, with its canonical link and its og:url naming the copy's own
    address (a page that is not the home page must not call the home page its original or its share address).
    The page's script does not touch them, so the ones drawn after loading are the ones in the file."""
    assert index.count(CANON) == 1, 'the canonical link is not as expected'
    assert index.count(OGURL) == 1, 'the og:url line is not as expected'
    assert path.endswith('/index.html'), path
    url = SITE + path[:-len('index.html')]
    return index.replace(CANON, CANON.replace(SITE, url)).replace(OGURL, OGURL.replace(SITE, url))


def lang_stub(n, key, code):  # (the title and the text are put in by stub())
    """The page at article/n/code/: article/n's share card where it has one of its own, and the loader of article/4."""
    url = '%sarticle/%d/%s/' % (SITE, n, code)
    own = 'article/%d/index.html' % n
    s = read(own) if os.path.exists(os.path.join(ROOT, own)) else ''
    if '<script data-loader>' in s:
        return s.replace('%sarticle/%d/"' % (SITE, n), url + '"')
    loader = re.search(r'<script data-loader>.*?</script>\n', read('article/4/index.html'), re.S).group(0)
    assert loader.count("f='/#phenomena'") == 1, 'the loader is not as expected'
    head = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<base href="/" data-paths>\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n<title>/0z5a</title>\n'
            '<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n'
            '<meta property="og:image" content="%s%s">\n' % (url, url, SITE, CARD))
    return (head + '<style>' + STYLE0 + LOADER_STYLE + '</style>\n'
            + loader.replace("f='/#phenomena'", "f='/#%s'" % key)
            + '</head>\n<body><noscript><p><a href="/#%s">/0z5a</a></p></noscript><!--crawl--><!--/crawl--></body>\n</html>\n' % key)


def check_static(index):
    """What is written by hand or by another tool must still be what the pages rely on. Returns what is wrong."""
    bad = []
    if not os.path.exists(os.path.join(ROOT, '404.html')):
        return ['404.html is missing']
    s = read('404.html')
    for need, why in (('<meta name="robots" content="noindex">', 'it is not marked noindex'), ('Page not found', 'it does not say so'),
                      ('<html lang="en">', 'it has no language')):
        if need not in s:
            bad.append('404.html: ' + why)
    if 'rel="canonical"' in s or 'property="og:' in s or '<base' in s:
        bad.append('404.html: it names an address of its own (canonical, og:) or a <base>; it is served at any address')
    if s == index or '<script src' in s:
        bad.append('404.html: it is not independent of the page')
    for u in re.findall(r'(?:href|src)="([^"]*)"', s) + re.findall(r'url\(([^)"\']+)\)', s):
        if u.startswith(('http:', 'https:', 'data:', 'mailto:', '#')):
            continue
        if not u.startswith('/'):
            bad.append('404.html: %r is not from the root, and it is served at any depth' % u)
            continue
        p = os.path.join(ROOT, u.lstrip('/'))
        if not any(os.path.exists(x) for x in (p, p + '.html', os.path.join(p, 'index.html'))):
            bad.append('404.html: %r is not a file' % u)
    p = os.path.join(ROOT, CARD)
    if not os.path.exists(p):
        bad.append(CARD + ' is missing')
    else:
        with open(p, 'rb') as f:
            head = f.read(24)
        if head[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', head[16:24]) != (600, 600):
            bad.append(CARD + ' is not a 600 x 600 PNG')
        if os.path.getsize(p) > 300 * 1024:
            bad.append(CARD + ' is over 300 KB')
    for k in ('og:image', 'twitter:image'):
        if '<meta %s="%s" content="%s%s">' % ('property' if k[0] == 'o' else 'name', k, SITE, CARD) not in index:
            bad.append('index.html: %s does not name %s' % (k, CARD))
    return bad


def check_crawl(rt):
    """What lets a crawler in: robots.txt allows everything and names the sitemap, and the sitemap names every address."""
    bad = []
    r = read('robots.txt')
    if re.search(r'(?mi)^\s*disallow:\s*\S', r):
        bad.append('robots.txt: it disallows something')
    if 'Sitemap: ' + SITE + 'sitemap.xml' not in r:
        bad.append('robots.txt: it does not name the sitemap')
    sm = read('sitemap.xml')
    for route in [SITE] + [SITE + x + '/' for x in rt]:
        if '<loc>%s</loc>' % route not in sm:
            bad.append('sitemap.xml: %s is not in it' % route)
    return bad


def main(check):
    src = read('index.html')
    base = CRAWL.sub('<!--crawl--><!--/crawl-->', src)  # the page without its crawl region: what everything else derives from
    assert len(CRAWL.findall(src)) == 1, 'index.html has not exactly one <!--crawl--> region'
    full = join(base)
    rt = routes(base)
    arts = {m.group(1): (m.group(2), m.group(3)) for m in ARTICLE.finditer(full)}
    home = home_block(arts, rt)

    def own(route, remove):  # the block of an essay's or a paper's address; the lists and the like get the links
        k = rt.get(route, '')
        if 'a-' + k in arts:
            lang, dr, inner = part(arts, 'a-' + k)
            return block(lang, dr, inner, remove), title_of(inner)
        return home, ''

    want = {'index.html': put(base, home), 'plain.html': plain(full), 'llms.txt': llms(arts, rt)}
    for c in COPIES:
        want[c] = as_copy(put(base, own(c[:-len('/index.html')], True)[0]), c)
    for route, k in rt.items():  # the loader stubs that are written by hand: their text and title are put in
        p = route + '/index.html'
        if 'a-' + k in arts and p not in COPIES and os.path.exists(os.path.join(ROOT, p)):
            blk, t = own(route, False)
            want[p] = stub(read(p), t, blk)
    for n, key in ESSAYS.items():
        for code in LANGS:
            e = essay_part(key, code, arts)
            if e:
                blk, t = block(e[0], e[1], e[2], False), title_of(e[2])
            else:
                blk, t = ('\n<section id="crawl" lang="en"><p>This text is not yet in this language. <a href="/article/%d">Read it in English.</a></p></section>\n' % n,
                          title_of(part(arts, 'a-' + key)[2]))
            want['article/%d/%s/index.html' % (n, code)] = stub(lang_stub(n, key, code), t, blk)
    # an address without its closing slash answers by itself, not with a redirect (the hand-edited stubs are read as they are)
    for top, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('tools', 'node_modules')]
        rel = os.path.relpath(top, ROOT)
        if rel != '.' and 'index.html' in files:
            idx = rel.replace(os.sep, '/') + '/index.html'
            text = want[idx] if idx in want else read(idx)
            if '<base href="/"' in text:  # the page's own addresses are all from the root; cv/index.html's are too, but needs no copy
                want[rel.replace(os.sep, '/') + '.html'] = text
    bad = []
    for p, text in want.items():
        path = os.path.join(ROOT, p)
        have = read(p) if os.path.exists(path) else None
        if have == text:
            continue
        bad.append(p)
        if not check:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
    frag = sorted(f for f in os.listdir(os.path.join(ROOT, 'af')) if f.endswith('.htm'))
    named = sorted(re.findall(r'data-lazy="af/([^"]+\.htm)"', base))
    if frag != named:
        print('af/ and the placeholders disagree:', sorted(set(frag) ^ set(named)))
        return 1
    wrong = check_static(src) + check_crawl(rt)
    if wrong:
        print('not as the pages rely on it:\n  ' + '\n  '.join(wrong))
        return 1
    if check:
        print('out of date: ' + ', '.join(bad) if bad else 'in step (%d derived files, %d essay texts; 404.html and the card checked)'
              % (len(want), len(frag)))
        return 1 if bad else 0
    print('wrote %d, unchanged %d' % (len(bad), len(want) - len(bad)))
    return 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv[1:]))
