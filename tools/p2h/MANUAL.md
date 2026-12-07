# p2h — PDF → site fragment converter (operating manual for per-paper agents)

> **Historical.** This is the briefing the per-paper agents worked from during the one-off conversion of the 12 papers (2026-12-06/07). It describes that session's setup (converter daemon on a socket, preview server on port 8792, debug helpers `dbg_*.py` that are not included). To restore the toolkit, start with README.md; the spec schema, the target markup and the done-criteria below still apply.

Goal: for each of 12 alphaXiv-only papers produce a full-text fragment `pf/2612-<slug>.htm` (+ figure/table/equation `.webp` assets)
that renders like the 11 existing papers on the site (English only, same markup vocabulary), on desktop AND on a 390 px phone
without sideways panning of the page.

All paths are under the work root `$S` (layout: see README.md). Work in `$S/p2h`.

## Slugs and files

slugs: tailplace reentry flashns host steptax shuffletc flashindex flashdelta fastmuon bf16floor packed-attn gpu-remeasurement
id = `2612-<slug>` (fragment `pf/2612-<slug>.htm`, assets `pf/2612-<slug>-F1.webp` figures, `-E<n>` equations, `-T<n>` tables, `-I<n>` inline crops)

| file | what |
|---|---|
| `$S/axv/<slug>.pdf` | the paper |
| `$S/axv/<slug>.ft.json` | alphaXiv's own extracted full text (ground truth for words; used by check.py) |
| `$S/axv/<slug>.json` | alphaXiv metadata (title, abstract, bibtex) |
| `specs/<slug>.json` | YOUR knob file (may not exist yet; create it) |
| `out/<slug>/pf/2612-<slug>.htm` | current converted fragment (the deliverable) |
| `out/<slug>/stub.htm` | article head (title/authors/meta/abstract) built by heads.py — do not edit |
| `out/<slug>/2612-<slug>.report.json` | converter report (counts, warnings, dropped lines) |
| `out/<slug>/debug/pNN.png` | overlay per page: blue=text, orange=caption, green=table, red=equation, magenta=float bbox |
| `out/<slug>.log` | last conversion stdout |

## Rules (hard)

1. You may edit ONLY `specs/<slug>.json` and write under `out/<slug>/` (plus scratch files named `out/<slug>/tmp_*`).
   NEVER edit `p2h.py`, `lib.py`, `check.py`, `heads.py`, `fp.py`, `p2hd.py`, other papers' specs/outputs, or anything under `site-src/`.
   If the converter cannot express a fix, finish as well as the spec allows and REPORT the limitation (one line each) in your final result.
2. Do not touch processes, ports or files you did not start. Terminal tabs c1 (daemon) and c2 (http.server 8792) must stay up.
   Do not start servers; preview pages are served by the existing one: `http://localhost:8792/p2h/out/<slug>/preview.html`.
3. The machine is heavily loaded (load 30–45, other users). Commands may be slow: use generous timeouts (`timeout` up to 600000 ms,
   run long things with `run_in_background`), never poll in a tight loop. `import fitz` takes ~40 s per fresh process, so ALWAYS run
   python through the daemon: `python3 fp.py SCRIPT.py ARGS…` (runs SCRIPT inside the preloaded interpreter; edits to p2h.py/lib.py
   take effect on the next request). Plain `python3 -I something.py` is fine only for scripts that do not import fitz (e.g. check.py's
   stdlib path, `joins.py`, `showtab.py`).
4. Read-only access to the PDF/alphaXiv text for fidelity. No network needed. Do not publish, commit or deploy anything.
5. Fidelity beats polish: every sentence of the paper body, every figure/table/equation, the references must be present once, in order.
   Never invent text. Never silently drop content: if something cannot be rendered, render it as an image crop instead.

## Re-run the converter for one paper

```
cd $S/p2h
python3 fp.py p2h.py ../axv/<slug>.pdf 2612-<slug> --out out/<slug> --spec specs/<slug>.json --debug 2>&1 | tail -5
python3 fp.py heads.py <slug>                    # only if report counts changed (refreshes stub.htm meta line)
python3 fp.py check.py out/<slug> 2612-<slug> <slug> 2>&1 | grep -E "WARN|FAIL|RESULT|fidelity"
python3 fp.py preview.py out/<slug> 2612-<slug>      # writes out/<slug>/preview.html (uses out/<slug>/stub.htm as the article head)
```
(omit `--spec` if specs/<slug>.json does not exist yet). Each p2h run ≈ 5–60 s through the daemon.

Helpers (ALL run as `python3 fp.py <script> …` so they get normal priority; only `checkall.sh <slug>` is called directly):
`checkall.sh <slug>` (check.py filtered to WARN/FAIL/RESULT), `joins.py out/<slug> 2612-<slug> [N]` (suspicious paragraph joins),
`showtab.py out/<slug> 2612-<slug> N [maxrows]` (table N as parsed), `findtext.py PDF NEEDLE` (page+bbox of a string),
`spans.py PDF PAGE NEEDLE` (fonts/spans of a string), `render.py PDF PAGE X0 Y0 X1 Y1 OUT.png [SCALE]` (render a PDF region to PNG, zeros = whole page),
`ptext.py PDF A [B]` (plain text of PDF pages A..B), `fragtext.py out/<slug> 2612-<slug> [FROM TO]` (the fragment as numbered plain-text blocks, to line up
against ptext.py), `dbg_lines.py`, `dbg_tab.py`, `dbg_fonts.py PDF CHARS`. View PNGs with the Read tool.

Screenshots (headless Chrome via CDP): `python3 fp.py shoot.py URL OUTPREFIX WIDTH [SLICE_H] [DSF] [SETTLE_MS] [MOBILE]`
(`SLICE_H=0` = metrics only; 1800 = slices `OUTPREFIX-NN.png`; `MOBILE=1` emulates a phone). Typical:
`python3 fp.py shoot.py http://localhost:8792/p2h/out/<slug>/preview.html out/<slug>/tmp_d 1100 1800` and
`python3 fp.py shoot.py http://localhost:8792/p2h/out/<slug>/preview.html out/<slug>/tmp_m 390 1800 2 1500 1`.
Mobile overflow probe: `python3 fp.py mprobe.py 320,390,430 URL…` must report `over=0`.
Compare against PDF pages with render.py. Look at every page of the fragment against the PDF page, not only the first.
(Slice PNGs can be tall: when a Read of one image is hard to judge, shoot narrower slices or zoom with render.py on the PDF side.)

## Spec file schema (`specs/<slug>.json`, all keys optional)

| key | meaning |
|---|---|
| `start` | regex (or `{"regex":…}`) of the first body line (default: "1 Introduction"-like). Everything before is dropped (title block, abstract — the head is separate). |
| `end` | regex of the first line to drop with everything after it (e.g. an appendix you must cut; normally none — keep appendices and references) |
| `drop_regex` | list of regexes; matching lines dropped (running heads, watermarks) |
| `drop_boxes` | list of `[page, x0, y0, x1, y1]` (PDF points, 1-based page); lines inside are dropped |
| `headings` | list of `{"regex":…, "level":2|3|4}` force a line to be a heading |
| `figures` | list of `{"page":N,"bbox":[x0,y0,x1,y1],"num":"3","mode":"mask|img"}` redefine a figure's picture box (caption matched by number) |
| `equations` | list of `{"page":N,"bbox":[…],"num":"(4)"}` force an equation image box (num optional; the number is typeset beside it) |
| `no_auto_equations` | true: disable automatic equation detection (then list all equations yourself) |
| `tables` | `{"<n>":{"mode":"image"}}` render table n as a picture instead of an HTML table (use when HTML table is wrong/garbled) |
| `inline_crops` | list of `{"page":N,"bbox":[…]}`: a small formula inside a text line is cut out as an inline image (`-I<n>.webp`) |
| `math_crops` | `{"garbled":"CMSY"}`-style: auto-crop inline spans set in the named broken math font(s) |
| `replace` | list of `[old, new]` literal text replacements in the final HTML text (fix a mis-decoded glyph) |
| `parbreak_before` / `join_before` | regexes on a line's text: force a new paragraph before / force a join with the previous paragraph |
| `place_floats` | false: keep figures/tables where they are in the PDF flow instead of moving them after their first reference |
| `float_at` | `{"F2":idx,"T3":idx}` pin a float at an element index |
| `refs_start` | regex of the first reference line when the References heading is not detected |
| `text_boxes` | (declared, NOT implemented — ignore) |

Coordinates are PDF points with origin top-left, as printed by findtext.py / the debug overlays (page width ≈ 595/612, height ≈ 792/842).

## Target markup (what the site expects)

`h2/h3/h4`, `p`, `i.pn` (paragraph-run-in label), `span.sc`, `strong em code sup sub u`, equations `<div class="eq">…<span class="eqn">(3)</span></div>`
with a mask picture `<i class="pf" style="aspect-ratio:W/H;-webkit-mask-image:url(pf/ID-En.webp);mask-image:url(pf/ID-En.webp)"></i>`,
figures `<figure><i class="pf" style="aspect-ratio:W/H;…"></i><figcaption>Figure N: …</figcaption></figure>` (or `<img>` with max-width:100%),
tables `<figure class="tbl"><figcaption>Table N: …</figcaption><div class="tw"><table>…</table></div></figure>`, references `<ol class="refs"><li>…</li></ol>`.
Only the tags/attributes check.py whitelists. Never inline `white-space:nowrap`, fixed pixel widths on text, or an unwrapped `<table>`.
Wide tables/pictures must be inside `.tw` (horizontal scroll inside the box) — the page itself must never scroll sideways.

## What "done" means for a paper

* `check.py` has no FAIL, and every WARN is either fixed or explained in your final report.
* Word-level fidelity vs `.ft.json` high in both directions (check.py prints the per-page recall; any page < ~0.9 needs a reason).
* No broken joins (paragraphs cut mid-sentence or two paragraphs glued), no tiny orphan paragraphs, no duplicated paragraphs,
  heading sequence matches the PDF, every Figure/Table/Equation of the PDF present exactly once with its caption/number,
  tables readable (parsed as HTML table or, when the layout is too irregular, as an image inside `.tw`), reference list complete.
* Fragment size sane (< ~350 KB html; each asset < 400 KB; total assets for a paper under ~3 MB).
* Visual check at 1100 px and 390 px (mprobe over=0): no clipped or overlapping content, equations legible, no giant gaps.

## Final result to return (JSON per the task schema)

state `done` | `partial` | `failed`, the check.py summary line, remaining known defects (page + what), converter limitations hit,
and the exact command lines that regenerate your output.
