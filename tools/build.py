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

Not derived, only checked (check_404): 404.html is written by hand, an independent page, since no route of the page relies on
it (every address the page can show has its own index.html, so the page never needs the host's 404 to open one). The share-card
stubs article/4, article/5 and research/6.. are edited by hand as well; img/og-icon.png is made by tools/og.py.

usage:  python3 -I tools/build.py            write them
        python3 -I tools/build.py --check    change nothing; exit 1 if one of them is out of date
"""
import os
import re
import struct
import sys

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


def lang_stub(n, key, code):
    """The page at article/n/code/: article/n's share card where it has one of its own, and the loader of article/4."""
    url = '%sarticle/%d/%s/' % (SITE, n, code)
    own = 'article/%d/index.html' % n
    s = read(own) if os.path.exists(os.path.join(ROOT, own)) else ''
    if '<script data-loader>' in s:
        return s.replace('%sarticle/%d/"' % (SITE, n), url + '"')
    loader = re.search(r'<script data-loader>.*?</script>\n', read('article/4/index.html'), re.S).group(0)
    assert loader.count("f='/#phenomena'") == 1, 'the loader is not as expected'
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<base href="/" data-paths>\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n<title>/0z5a</title>\n'
            '<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n'
            '<meta property="og:image" content="%s%s">\n'
            '<style>html{background:#fff}@media (prefers-color-scheme:dark){html{background:#000}}html[data-theme=light]{background:#fff}html[data-theme=dark]{background:#000}</style>\n'
            % (url, url, SITE, CARD)
            + loader.replace("f='/#phenomena'", "f='/#%s'" % key)
            + '</head>\n<body><noscript><p><a href="/#%s">/0z5a</a></p></noscript></body>\n</html>\n' % key)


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


def main(check):
    index = read('index.html')
    want = {'plain.html': plain(join(index))}
    for c in COPIES:
        want[c] = as_copy(index, c)
    for n, key in ESSAYS.items():
        for code in LANGS:
            want['article/%d/%s/index.html' % (n, code)] = lang_stub(n, key, code)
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
    named = sorted(re.findall(r'data-lazy="af/([^"]+\.htm)"', index))
    if frag != named:
        print('af/ and the placeholders disagree:', sorted(set(frag) ^ set(named)))
        return 1
    wrong = check_static(index)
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
