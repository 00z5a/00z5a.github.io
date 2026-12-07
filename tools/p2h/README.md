# p2h — PDF → site-fragment converter

The tooling that turned the 12 alphaXiv-only papers (`research/12` … `research/23`, alphaXiv ids `2612.<slug>`) into the full-text
pages in `pf/` (`pf/2612-<slug>.htm` plus its `.webp` figure, table and equation assets). The site does not need it to be served;
it is kept so that a paper can be converted again or a new one added. PDF in, fragment out: no network is needed after the inputs are fetched.

## Layout

The scripts find each other relative to their own folder, so they run from a work root with this shape:

```
<root>/p2h/        this directory
<root>/axv/        inputs: <slug>.pdf, <slug>.json (alphaXiv metadata), <slug>.ft.json (alphaXiv's extracted text, ground truth for check.py)
<root>/site-src/   a checkout of the site (assemble.py and preview.py read and write it)
<root>/work/       work/cards/mkcard_ax.py and the work/snap helper (share cards only)
```

| file | what |
|---|---|
| `p2h.py`, `lib.py` | the converter (PyMuPDF): PDF → fragment, assets, `<id>.report.json` |
| `specs/<slug>.json` | per-paper knobs (first/last body line, headings, figure and equation boxes, text replacements …); schema in `MANUAL.md` |
| `heads.py` | article head `out/<slug>/stub.htm` + `head.json` from the alphaXiv metadata (title, authors, abstract, counts) |
| `check.py`, `checkall.sh` | fidelity check of a fragment against alphaXiv's text and the markup whitelist (`FAIL` must be empty) |
| `assemble.py` | puts rows, article shells, `ROUTES`, fragments, assets and the `research/N` share-card stubs into `site-src` (idempotent) |
| `preview.py`, `shoot.*`, `mprobe.*`, `fcheck.mjs` | preview page with the site's own CSS, headless-Chrome screenshots, mobile sideways-overflow probe (`over=0`), desktop article check |
| `p2hd.py`, `fp.py` | optional daemon that keeps PyMuPDF imported (`import fitz` is slow on a loaded machine); `python3 fp.py SCRIPT ARGS…` runs a script in it |
| `runall.py` | first-pass conversion of all papers |
| `render.py ptext.py fragtext.py findtext.py joins.py lines.py showtab.py spans.py survey.py explore.py` | inspection helpers (render a PDF region, plain text of PDF pages vs. fragment, table as parsed, fonts of a string …) |
| `out/order.json` | the papers in alphaXiv publication order |
| `cards/` | `mkcard_ax.py` (1200×630 share cards and their alt text) and `snap.swift` (macOS WebKit snapshot helper) |
| `pdf.sha256` | hashes of the PDFs the published pages were built from |
| `MANUAL.md` | the briefing the per-paper agents worked from: spec schema, target markup, done-criteria |

Not included: the PDFs (re-fetch them, see below), the deploy and sync-check scripts, and the converter for the 11 arXiv papers
(they come from arXiv's LaTeXML HTML and were made with a different tool).

## Restore

```sh
mkdir pdf2site && cd pdf2site
git clone <this repository> site-src
cp -R site-src/tools/p2h p2h
mkdir -p axv work/cards && cp p2h/cards/mkcard_ax.py work/cards/
pip3 install --user pymupdf pillow          # PyMuPDF is imported as fitz
```

Inputs for one paper (public alphaXiv endpoints; `slug` is one of the names in `out/order.json`):

```sh
s=tailplace
curl -fsSL -o axv/$s.pdf     https://www.alphaxiv.org/abs/2612.$s.pdf
curl -fsS  -o axv/$s.json    https://api.alphaxiv.org/papers/v3/2612.$s
v=$(python3 -c "import json;print(json.load(open('axv/$s.json'))['versionId'])")
curl -fsS  -o axv/$s.ft.json https://api.alphaxiv.org/papers/v3/$v/full-text
grep "axv/$s.pdf" p2h/pdf.sha256 | shasum -a 256 -c -     # same PDF as the published page was built from
```

If alphaXiv has since replaced a PDF, the hash differs and the output will differ from the published page.

## Convert and check one paper

```sh
cd p2h
python3 p2h.py ../axv/$s.pdf 2612-$s --out out/$s --spec specs/$s.json --debug   # out/$s/pf/2612-$s.htm + assets, out/$s/debug/pNN.png overlays
python3 heads.py $s                                                              # out/$s/stub.htm, head.json (run after the conversion: it counts figures and tables)
python3 check.py out/$s 2612-$s $s                                               # fidelity per page, WARN/FAIL
python3 preview.py out/$s 2612-$s                                                # out/$s/preview.html; serve <root> statically and open /p2h/out/$s/preview.html
```

Run these as plain `python3` (not `-I`: the scripts import their siblings). With the daemon: `nohup python3 p2hd.py > p2hd.log 2>&1 &`, then
`python3 fp.py p2h.py …` instead of `python3 p2h.py …`.

## Put the result on the site

```sh
python3 -I assemble.py --dry     # what it would change (no fitz needed)
python3 -I assemble.py           # rewrites site-src/index.html, pf/, research/12..23/ from out/<slug>/
cd ../site-src && python3 -I tools/build.py && python3 -I tools/build.py --check
```

Before assembling, delete every asset `check.py` reports as `unused asset` from `out/<slug>/pf/` (`assemble.py` ships all `.webp` it finds; for the published set that is
only `2612-flashns-T4.webp`, which the converter writes but the fragment does not reference). With that one file removed, the restored conversion of `gpu-remeasurement`,
`fastmuon` and `flashns` is byte-identical to the published fragments' sources.

`assemble.py` also post-processes each fragment on the way in: bare URLs become links (except the ones in `UNLINKED`), `..` after run-in headings is fixed,
and bitmap URLs get a `?v=<hash>` so a replaced image is not served from a stale cache. Share cards: `swiftc -O p2h/cards/snap.swift -o work/snap`, then, from `<root>`,
`python3 work/cards/mkcard_ax.py [slug]` (writes `site-src/img/card-2612-<slug>.jpg` and `out/<slug>/card.json`).

A new paper needs its slug in `ALL` (`heads.py`, `runall.py`, `checkall.sh`), in `out/order.json` and in the `TAKE` table of `mkcard_ax.py`, plus a `specs/<slug>.json` if the defaults are not enough.
