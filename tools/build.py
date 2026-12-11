#!/usr/bin/env python3
"""Keep the files that are derived from index.html in step with it.

index.html is the one page: the script, the styles, the lists, and for every essay only its title and byline
(<article id="a-K" data-lazy="af/K.htm" hidden>..</article>). An essay's text is the file af/K.htm (the markup that
follows the byline); a paper's text is pf/<id>.htm. Both are fetched when the article is opened. (.htm, not .html: Cloudflare
Pages answers a request for x.html with a redirect to x, which would cost every fetch a second round trip.)

Derived from them, and written by this script:
  plain.html   the page with every essay's text put back and without <script> and <base>: what a reader without
               scripts is sent to (the "Read the full text" link under an essay's title)
  COPIES       404.html and the other SPA fallbacks: copies of index.html that differ from it in one line, the canonical link,
               which names the address the copy is served at (research/3/index.html: https://dezhen.lu/research/3/); 404.html has none
               (the share-card stubs article/4, article/5 and research/6.. are not copies: they are edited by hand)

usage:  python3 -I tools/build.py            write them
        python3 -I tools/build.py --check    change nothing; exit 1 if one of them is out of date
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPIES = ['404.html', 'research/index.html', 'research/1/index.html', 'research/2/index.html', 'research/3/index.html',
          'research/4/index.html', 'research/5/index.html', 'friend/index.html', 'contrib/index.html', 'article/index.html',
          'article/1/index.html', 'article/2/index.html', 'article/3/index.html']

SITE = 'https://dezhen.lu/'
CANON = '<link rel="canonical" href="%s">\n' % SITE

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
    """index.html as the fallback at `path`: the same page, with its canonical link naming the copy's own address (a page
    that is not the home page must not call the home page its original), or none for 404.html (it answers 404).
    The page's script does not touch the link, so the one drawn after loading is the one in the file."""
    assert index.count(CANON) == 1, 'the canonical link is not as expected'
    if path == '404.html':
        return index.replace(CANON, '')
    assert path.endswith('/index.html'), path
    return index.replace(CANON, '<link rel="canonical" href="%s%s">\n' % (SITE, path[:-len('index.html')]))


def main(check):
    index = read('index.html')
    want = {'plain.html': plain(join(index))}
    for c in COPIES:
        want[c] = as_copy(index, c)
    bad = []
    for p, text in want.items():
        path = os.path.join(ROOT, p)
        have = read(p) if os.path.exists(path) else None
        if have == text:
            continue
        bad.append(p)
        if not check:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
    frag = sorted(f for f in os.listdir(os.path.join(ROOT, 'af')) if f.endswith('.htm'))
    named = sorted(re.findall(r'data-lazy="af/([^"]+\.htm)"', index))
    if frag != named:
        print('af/ and the placeholders disagree:', sorted(set(frag) ^ set(named)))
        return 1
    if check:
        print('out of date: ' + ', '.join(bad) if bad else 'in step (%d derived files, %d essay texts)' % (len(want), len(frag)))
        return 1 if bad else 0
    print('wrote %d, unchanged %d' % (len(bad), len(want) - len(bad)))
    return 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv[1:]))
