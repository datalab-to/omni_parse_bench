# Changelog

All notable changes to omni-parse-bench (`opb`) are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/), with one exception: 1.2.0 broke the summary's shape in a minor release.

Each heading carries the date of its git tag, in UTC. From 1.0.0 on, every release starts with **Score impact**:
whether scores from the previous release are comparable, which test types changed verdicts and in which direction,
and whether the published leaderboard was regraded. Verdict counts quoted below come from each pull request's own
regrade of saved predictions. Each PR used its own set of systems, so the counts do not add up across PRs.

## [Unreleased]

### Score impact
- None — strictly additive convenience helpers; every existing test keeps its verdict.
- Eliminates `PYTHONHASHSEED`-dependent nondeterminism and outer-cell `colspan` inheritance on tokens inside nested tables (`htmlwalk._push_extras`, `pending.strip_annotations`, `chain/cell_build/breaks.colspan`): entering a nested `<table>`, `<td>`, or `<th>` now clears any enclosing cell's `colspan*` annotation so inner cells carry only their own `colspan` width, and `strip_annotations`/`breaks.colspan` resolve any multiple `colspan*` entries deterministically with `max` instead of hash-order `next`. Across all 67 published v1.1 systems (`4,532` pages, `302,106` saved system-pages), `482` system-pages across `25` systems had altered `token.colspan` values (`124` with `PYTHONHASHSEED`-dependent nondeterminism across `21` systems) and **0 verdicts** changed (`0` fail to pass, `0` pass to fail).
- Eliminates `PYTHONHASHSEED`-dependent nondeterminism in `stacks.script_form` when a token carries both superscript and subscript markup (such as nested `Z<sup><em>k</em><sub>2</sub></sup>` or `$Z^{k_2}$`), fixing the check order to `("sup", "sub")` so nested subscripts inside a superscript keep their drawn order instead of swapping on roughly half of hash seeds. Across all 67 published v1.1 systems (`4,532` pages, `302,106` saved system-pages), comparing `("sup", "sub")` against `("sub", "sup")` changes exactly 2 verdicts on 1 `repeat` text test (`olmo_arxiv_math-2503.08630_pg15-p1-rx-r0`, both `fail -> pass`: `DeepSeek-OCR` and `Nemotron 3.5 Parse`); 0 verdicts change relative to the published `1.14.0` baseline graded with `"sup"`-first hash order.
- `blank_field` verdicts can move only from pass to fail (fewer false passes) when a blank field holds an all-zero digit token (`0`, `00`, `000`, `0.`, `0a`, or a non-ASCII decimal zero such as `٠`) directly before a stop label at line or cell start; `itemmarks.is_item_number` now requires at least one non-zero decimal digit so `0` is graded as a filled value rather than absorbed into the stop anchor. Isolated across all 67 canonical published v1.1 systems (7,667 `blank_field` verdicts across 82 pages; 7,911 verdicts across all 69 saved runs): 0 verdict flips (0 fail to pass, 0 pass to fail) (#216).
- On `opb-public` v1.1 (4,532 pages, graded on `1.14.0`), bumping `pymupdf4llm` `2.1 -> 2.3` in place moves `PyMuPDF4LLM` from `40.5%` to `40.5%` (`-0.02 pp`, 95% CI `[-0.07, +0.02]`, 4,524/4,532 scored) and `PyMuPDF4LLM (OCR)` from `48.3%` to `47.8%` (`-0.48 pp`, 95% CI `[-0.70, -0.28]`, 4,521/4,532 scored; `2.3` fixes `SELECT_DROP_OLD` in `tesseract_api.py` to redact pre-existing invisible OCR spans before running 150-DPI Tesseract); no verdict of a saved run changes.

### Added
- Re-exported `data.MANIFEST` (and `data.__all__`) so callers read the default manifest filename without reaching into `data.core.MANIFEST`.
- Added `reading.fold.fold_text(s)` matching the scorer's character-fold pipeline (`fold_case(fold_gap(s, line_start=False, bullet_start=False)).strip()`).
- Added `reading.views.html_text(s, *, alt=False)` returning the scorer's visible HTML text (`views.html(s).text`, stripping hidden elements and optionally including image `alt` text).
- Restored `tables.parse(html)` (wrapping `tables.of(page.reading_of(html))`) and `tables.grid.place(specs)` (placing row spec tuples onto a `PlacedGrid` via `place_cells`).
- Re-exported `scorers.unit_tests.lint` from `omni_parse_bench.scorers.unit_tests` (`unit_tests.__all__`).

### Fixed
- `htmlwalk._push_extras` (`omni_parse_bench/reading/reader/htmlwalk.py`) clears enclosing `colspan*` annotations when entering `<table>`, `<td>`, or `<th>`, and `pending.strip_annotations` (`omni_parse_bench/reading/reader/pending.py`) and `breaks.colspan` (`omni_parse_bench/chain/cell_build/breaks.py`) use deterministic `max(..., default=...)` instead of hash-order `next(...)` over `frozenset` markup.
- `stacks.script_form` (`omni_parse_bench/reading/reader/stacks.py`) now iterates `("sup", "sub")` in deterministic order instead of the `READER_SCRIPT_TAGS` `frozenset`, preventing `PYTHONHASHSEED`-dependent token swaps on nested `<sup>`/`<sub>` and LaTeX `^{..._...}` runs.
- `itemmarks.is_item_number` (`omni_parse_bench/reading/reader/itemmarks.py`) now rejects all-zero digit tokens (`0`, `00`, `000`, `0.`, `0a`, `٠`) so a zero written in a blank form field directly before a stop label is not swallowed as a printed item number by `page.with_item_number` (#216).

### Changed
- Pinned the `pymupdf4llm` optional extra and adapter to `pymupdf4llm==2.3` and `pymupdf==2.3` (from `2.1`), refusing mismatched installed versions at runtime.
- Bumped `opendataloader-pdf` from `2.5.24` to `2.7.0` in the `opendataloader` optional dependency, adapter runtime version guard (`opendataloader.py`), and `serve/opendataloader-hybrid` Dockerfile (pulls in `#949` hybrid table-cell box alignment, `#962` overprinted fake-bold glyph deduplication, and `#668` heading classification improvements); sanitized lone UTF-16 surrogates (e.g. `\uDF30` emitted by Java's JSON writer on supplementary-plane glyphs) to `U+FFFD` so saved records and predictions stay valid UTF-8.

## [1.14.0] - 2026-12-29

### Score impact
- All 67 published v1.1 systems (54 with a headline, 13 without layout output) were regraded on `1.14.0` (#213): 2,917 verdicts changed across the published v1.1 corpus (2,590 fail to pass, 327 pass to fail), with a maximum headline rank shift of 1 (`#36 GLM-OCR` at 71.24 swapping with `#37 Unlimited-OCR 2` at 71.22).
- `repeat` (and in principle `order`, `blank_field`, `format`, and LaTeX `present`) verdicts for claims holding a quantity (`QTY`) inside a cuttable Code run (`<= 48` characters after a `letter|non-letter` boundary, such as URLs, DOIs, or `p<0.05`) can move in both directions, predominantly from fail to pass: `_with_cuts` no longer emits a phantom duplicate window clamped onto later tokens or misaligns cut bounds. Isolated across all 67 canonical v1.1 systems: 2,906 verdicts changed across 192 tests on 190 pages — 2,905 `repeat` (2,589 fail to pass, 316 pass to fail) and 1 LaTeX `present` (1 fail to pass); 0 flips on `order`, `blank_field`, or `format` (#209).
- Bare `<ins>` no longer carries `underline` (`<ins>` carries `inserted` only, and `underline` only when explicitly styled with `text-decoration: underline` or inside an underlined ancestor), so redline insertions do not trip negative `format(marks={"underline": false})` claims. Isolated across all 67 canonical v1.1 systems: 0 flips in Headline, Text, Tables, or Layout; 11 `pass -> fail` flips in auxiliary `format` across 7 systems on 2 legal redline tests (`pb2_strikeout`, authored under the prior `<ins> == underline` rule) (#208).
- Canonical NFC/NFD equivalence across line tokenization (`linescan.py`), sign operand flags (`recscan.py`, `recemit.py`), held-glyph folding (`foldmap.py`), marked-token folding (`fold.py`), comb matching (`combs.py`), line-end soft hyphens (`lineends.py`), raised ionic-charge detection (`segwrite.py`), and cell-stream script/spacing rules (`spacing.py`, `roles.py`, `words.py`). Isolated across all 67 canonical v1.1 systems: 0 verdict flips (0 fail to pass, 0 pass to fail). On the full 4,532-page / 57,697-test published v1.1 corpus, NFC↔NFD tokenization divergences drop from **45 → 0** across 9 suites: Korean Hangul currency (`원`, U+C6D0; 18 hits), negated math operators / spacing marks before digits (`≠2`; 1 hit in corpus, 54 Unicode code points), `left_operand` before dashes after accented letters (17 hits across 6 suites + 8 `– N` → `-N` merges in `synth_exact`), and `foldmap._held` on NFD words containing held fraction/superscript glyphs (`ÜÊÜá¾`; 1 hit) (#198).

### Fixed
- `_with_cuts` (`omni_parse_bench/chain/windows.py`) no longer adds `c1` a second time to the already-global token offsets returned by `cut_parts`, locates cut tokens directly in `out` (handling unordered/zero-width token edge cases), and maps new cut windows' `(lo, hi)` cell offsets into the page's cell stream (#209).
- Decoupled `<ins>` (`inserted`) from `underline` in the format-mark reader (`reading/classes.py`, `reading/reader/markmap.py`): bare `<ins>` carries `inserted` only, and carries `underline` only when explicitly styled with `text-decoration: underline` or inside an underlined ancestor (#208).
- `linescan.py`: compose grapheme clusters to NFC before scanning (trimming unchanged common prefix/suffix so non-letter bases followed by reordered combining marks keep disjoint lossless spans without crossing `Scan` edges or `MATH_SPACE_QUAD` U+2001) (#198).
- `recscan.py` & `recemit.py`: hoist per-line NFC composition (`nfc_line`) for linear-work `sign_flags` on `Scan` NFD lines, check `base.canon` length in `_nary_and_group_only_marks`, and normalize singletons (`U+2329`/`U+232A`) for `fullwidth_sep` (#198).
- `foldmap.py`, `fold.py`, `combs.py`, `lineends.py`, `segwrite.py`: preserve NFC/NFD equivalence in `_held`, `tokens_to_marked`, `comb_spans`/`join_combs`, `_settle_line_end_shy`, and `_charge_base` (#198).
- `spacing.py`, `roles.py`, `words.py`: inspect NFC `canon` on non-ASCII words in `_number_letters_seam`, `_cjk_cjk`, `_cjk_latin`, `_free_raised_run`, `role_change`, `merge_role`, and `phrase_script_edges` (#198).

### Changed
- Regraded the published v1.1 leaderboard tables, uncertainty statistics, hard slices, and cost frontier chart across all 67 systems on `1.14.0`, and added the `text + tables` column (#213).
- Ignored pinned optional parser extras in Dependabot configuration (#210).

## [1.13.3] - 2026-12-28

### Score impact
- None by default: no verdict changes. With the new option, a text-only system's layout tests read
  `unsupported` and its run has no headline, as the published v1.1 results already report them.
- No verdict of a saved run changes. A new run of the `liteparse-ocria-nano-1.5` row scores higher than the published one: 68.1 against 66.3 on dataset v1.1 (measured by the LiteParse maintainers with scorer 1.13.2). The published leaderboard was not regraded.

### Added
- `unit_tests` option `outputs` (and `opb grade --outputs`): the outputs the system can produce (e.g. `[html]`),
  canonicalized in sorted order. Tests on any other output are `unsupported`, left out of every count in
  `UnitTests.summarize`, `unit_tests.summarize`, and `uncertainty.intervals`/`paired`; a run whose headline
  family is unsupported has no headline (`score` None). `opb intervals`, `opb compare`, and `opb reliability`
  auto-discover `unit_tests-<hash>/scores.jsonl` and accept `--outputs` or a direct scorer folder. Requires
  `omni-bench-core>=0.14.4`.

### Changed
- The `liteparse-ocria-nano-1.5` row is pinned to LiteParse 2.26.0, which installs the OCRia-nano 1.5.2 models (from 2.23.3 and 1.5.0). The other LiteParse rows stay on 2.21.1.

## [1.13.2] - 2026-12-22

### Score impact
- None: no verdict changes.

### Changed
- Per-page scoring cache (`page_run`) now retains transformed page cell streams (`numbered_markers`, `open_edges`, `lead_cells` + `apply_site_forks`), per-group lower-bound summaries, inverted character-position tables for anchor runs, and symbol-indexed `anchor_equal` match tables keyed on owning object identity.
- Anchor-equality scans in `_anchor_slices` and `_no_window_possible` partition plain character signatures by symbol for O(1) lookup, eliminating O(|gold| × |page|) signature scans on large multilingual pages.
- Bracketed number-list alternative readings (`split_brackets=False`) are built on local break-delimited context slices around bracket units instead of rebuilding the full page cell stream; currency and sign break-joins are skipped on non-whole claims that contain no quantity or digit.
- Eliminated O(n²) scans and redundant list copies in `droppable_mark`, `_droppable_mark_toks`, and `apply_site_forks`, and reduced per-cell allocation overhead in `cost_key`, `cost.sub`, `Flags.__init__`, `bullets.transparent`, `quantities._sign_blanks`, `symbol_cells`, and `claim_cost_exceeds`.
- Added ASCII fast paths in `reading/ucd.py` predicates, `reading/classes.py` (`is_base_letter`, `is_letter_cluster`, `script_digit_plain`), `reading/reader/tags.py` (`Scan.__getitem__`), and `reading/reader/linescan.py` (`_word_run`).

## [1.13.1] - 2026-12-22

### Score impact
- A page 1.13.0 could not score now gets verdicts.
- Regrading every saved run on this release changed 6,914 verdicts across 68 systems: 6,911 fail to pass and 3 pass to fail; every headline moved by between +0.01 and +0.14 points.
- A non-bracket footnote mark (`*`, `†`, `‡`, `§`, `¶`) is no longer deleted free on a short group: a claim that writes one can fail where 1.13.0 passed (no saved run changed).
- Text claims (`present`, `absent`, `order`, `repeat`, `blank_field`) and `table_cell` can change in both directions on these page shapes, `present` LaTeX claims on a formula joined to a word by a hyphen, and claims with a colon-equals written `:=` on one side and `\coloneqq` or `≔` on the other: a hyphen that ends a block; a numbered or bulleted line or cell after other content or after an image; a numbered marker of any length earlier on the page; a saltillo against an apostrophe. A claim that failed there can now pass, and an `absent` claim for the text that is now found can now fail.

### Fixed
- `no_excess_repeats` no longer raises on a cell of several code points in a script that is written with spaces (a Thai repetition mark with a vowel sign, `ๆู`): the cluster's base decides whether it is part of a word.
- The currency-sign check reads a text of several code points as no currency sign instead of raising.
- A hyphen that ends a block is no wrap: the first word of the next block is a word of its own (`SIR-` then `JUST A LINE` finds `JUST A LINE`), as the blank-cost law says a wrap joins only across a line break inside one block.
- A saltillo (`ꞌ` U+A78C, `Ꞌ` U+A78B) is an apostrophe: it folds to `'` like `’` and `ʼ`, so a claim that writes it finds a page that writes `'` and the other way round (Latin-script languages that write a glottal stop with it). The okina `ʻ` and the stress mark `ˈ` still stay their own marks.
- A claim that starts with a symbol marker (`-`, `*`, `•`) and holds a number is found on a page that has a numbered marker earlier (`7. The`, then `* The Electrician, Dec. 28`): the check that the claim's marker is not a page numeral left out read the page's cells before the numbered marker was split into characters, so it looked one cell off.
- A bullet or numeral marker at the start of a table cell, or of a paragraph after an image, stays in the group of the words after it, so a claim that starts with the marker (`3. Wind direction`) is found in a cell that follows other content or after an image.
- A colon-equals is one sign however it is written: `\coloneqq`, `\colonequals`, `≔` and `:=` match each other, in maths and in text (`=:` likewise), so a definition written `x := 1` holds a claim written `x \coloneqq 1`.
- A LaTeX claim is found when the page joins the formula to a word with a hyphen (`$x^2$-dimensional`, `$(\lambda_1, \lambda_2)$-MT code`): the hyphen is the text's compound, not a sign that continues the formula.
- A claim that must cover a whole cell or line and holds a number is found when the cell starts with a numbered marker (`7. x 5`): the cell's bounds are read in the same offsets as the windows.
- Existence searches (`present`, `absent`) use one flagged search at every group size, with exact early exits and a binding deterministic work bound: a page whose search would exceed it fails with the reason prefix `bounded:` instead of running without limit.
- Ties between windows of equal cost are broken by position, so the sliced search returns the windows of the whole search without re-searching the group (an `order` claim on a long repetitive page no longer exceeds the work bound).
- A `±` between two values is read as a sign on the second value when a currency sign, `‰`, `‱`, a raised unit (`m⁻¹`) or a leading decimal point (`±.5`) sits next to it.
- A spaced leader (`0 . . . .5`, `0 - - - - 5`) no longer lends its last mark to the number after it as a decimal point or a sign.
- HTML caps are checked in one linear pass before the page is parsed: a page over a cap is answered without parsing it, quoted attribute values and comment, CDATA, script, style, textarea and title bodies are skipped, `/>` closes only void elements, and unbalanced formatting elements count toward the unclosed-element cap instead of the depth cap. Stray closing tags of formatting elements are dropped before parsing; the parsed page is the same.
- Scoring reuses one page cache per page; no verdict change.
- Three worst cases that grew with the square of the input are now linear: a leader run is checked for a leader on its left before it is scanned, a numeric code flag checks the token's length before reading its digits, and a typed bullet is read from the start of the line only. No verdict change.

### Documentation
- `list_markers`: the prose on numbered items separated by a newline inside one block now matches the case table (they read as one line).

## [1.13.0] - 2026-12-20

### Score impact
- The published leaderboard was not regraded for this release: it states the 1.10.6 scorer it was graded with.
- `no_invented_text` covers a cell by an exact run of `min_span` (10) content cells the page holds, compared with the chain's equality, instead of windows aligned within one edit per ten cells: the work is linear, so a long page no longer takes minutes (a real output that timed out after 120 s takes 2 to 7 s). A few verdicts move: a unit of 10 to 19 content cells with one changed cell, and vowelled output of unvowelled gold, are no longer covered.
- A spaced run of numbers inside square brackets (`[1 2 3]`, `[12 14]`) is a footnote mark, not a comb of boxes: its numbers are read as written.
- An item's marker (`•`, `- `, `* `, `1.`, `1)`, `(1)`) is one cell (`j`, D12), free on the page and exact on its numeral: a claim that writes a marker (`• one`, `1. one`, `- one`) against a bare line (`<p>one</p>`, a table cell, a heading) costs one edit, a drawn `<ul>` bullet holds any typed bullet free, a numbered marker never matches a different numeral at any budget, and a changed closer (`1)` for `1.`) costs one edit per closer.
- What a browser draws before a list item follows its list style, not only the tag: `list-style-type: none` (on the list or the item) draws nothing, `decimal`, `lower-alpha`, `upper-alpha`, `lower-roman` and `upper-roman` draw a number (in a `<ul>` too), `disc`, `circle` and `square` draw a symbol (in an `<ol>` too), and the `type` attribute sets it when no style does. A page that styled its lists without bullets no longer has a drawn bullet to find; the numbering still counts every item.
- A LaTeX `tabular`, `tabularx`, `tabular*` or `longtable` written in the page's text counts as a table for `max_tables`, as an HTML table does; one in code, in a `<figure>` or hidden does not.
- A table the page holds in a Markdown page is held whole by the converter but keeps its tags, so the line that follows `</table>` is the table's own text and Markdown starts after a blank line, as in CommonMark; the contract of `markdown.to_html` is listed in its docstring. No score changes on the leaderboard systems that write HTML.
- `max_tables` and `no_block_in_cell` are read from the reader's table structure and no longer walk the output's HTML a second time: no verdict changes (a generated test compares them with an independent walk on 294 pages).
- The head row of a blank-field label is the grid's one head definition (`tables.grid.head_line`: two or more slots, every non-blank cell a header or bold), counted in slots, with a cell a row span carries into the row: a lone bold `<td colspan=2>` is a head row for `blank_after` as it is for the headings, so the label's field is the cell below it. Measured on three saved runs, every `blank_after` test on pages with bold or `<th>` cells (38 verdicts): 0 flips.
- The numeral an `<ol>` item is printed with is a marker met as it is written: a claim `a bb` no longer takes the numeral for its `a` or the marker's blank for its own against `<ol><li>bb</li></ol>` (one edit before, two now, as against `<p>bb</p>`), and no claim begins inside the marker; a claim that writes the numeral (`1. bb`) or begins before the list still meets it. Measured on three saved runs, every gold test on the pages with an `<ol>` (3,127 verdicts): 0 flips.
- A hyphen (or en dash) and a blank that start a table cell are a list marker, as at the start of a paragraph, and no sign of the number after them (a whole-cell claim reads as the same text in a paragraph): the claim `7` is found in `<td>- 7</td>`, as in `<p>- 7</p>`; the minus sign U+2212 still is a sign. Measured on three saved runs, all tests on the pages with such a cell (2,244 verdicts): 0 flips.
- A cell that spans several columns or rows is read for `top_heading`, `left_heading` and `right_heading` as the cell written once in each slot it covers (laws.md, "A span is notation for repeating the cell"): its headings are the union over the lanes, each lane by its own rule (a real heading there, else the edge cell there). A spanned cell under a plain first row cell and a real heading no longer loses the plain cell: claims that name it now pass. The ordered `headings` of a whole-text match on a spanning cell must hold over one column it covers: `G1` > `G2` over a cell spanning two columns headed `G1` and `G2` now fails (one copy is under each, none under both). A group row is now one rule on the slots: the first slot holds the label and every other slot holds it or nothing, a cell a `rowspan` carries down being the content of every slot it covers; so `Sec` over two columns beside a carried `Z` is no group row (as `Sec | Sec | Z` is none), while `Sec` over two columns then a blank slot, and `Sec | Sec | (blank)`, are. `section` is the nearest section row above (table_cell.md): two group rows in a row are no longer read together (`Group Sub` no longer names the second; `Sub` does, and a new group row ends the one above); measured on four saved runs, no verdict of the 1,924 gold section tests moved (7,696 verdicts). The outer group `row_groups` takes from a group row above is the nearest one only (`Group`, `Sub`, data: the row group is `Sub`); row-spanning cells to the left still stack. Measured on the same four runs, no verdict of the 3,383 gold row-group tests moved (13,532 verdicts). `section` also reads a group to the left that is written again in each row (`RG` in the slot above or below), not only one that spans rows. `empty_cell_ratio` excuses the blank slots of exactly these group rows (it used the narrower `label | blank | blank` form): a label that spans columns, or a carried cell, no longer decides it differently from `section`.
- Text between two dollar signs is prose, and its dollars stay literal, when it holds two prose words (two or more letters of any case that name no maths operator) with a blank between them, replacing the rule of three lowercase words; a prose word in a display line is likewise any two letters that are not a KaTeX operator name. A dollar the page escaped stays escaped inside a span, so `$\text{\$}5$` reads as the price `$5`.
- A raised sign a maths span draws on a base of the span (`q^\dag`) is a symbol of the span, and a raised sign after a prose word (`Smith$^\dagger$`) stays a footnote mark; a bold `\mathbf` letter and a bold maths glyph carry the maths font, so `<b>` around `$E$` is no `\mathbf{E}`. A claim that writes an equation now finds the display that writes it for five shapes that failed (an escaped `\%` before a line end, a fraction before a row break or a `\substack`, a bracketed script on a script, a dagger at the end). Loosens, only for claims of these shapes.
- `no_invented_text` reads the page through the one reading (the blocks and cells of its tokens, a figure's caption but not its body, struck tokens left out of the second pass) and no longer parses the page again. Verdicts: 0 changes on 1,068 gold verdicts of three public systems; where tables share a parent their text is now read in document order (the old walk read sibling tables last to first), which can only move a verdict that sits at the 40-letter run threshold.
- `max_tables` and `table_shape` read the one reading and no longer read the output as Markdown a second time: a pipe-written table in a stored output is text, not a table (an adapter whose system answers in Markdown already writes `<table>` through `markdown.to_html`). No gold verdict changes on the public outputs of three systems (1,071 verdicts); a pipe table in an HTML output no longer counts as a table.
- A looping output no longer fails every text test of its page at the loop gate: the degenerate-output guard keeps only its structural caps (laws.md, D6: "An output that exceeds the structural degeneracy cap fails every text-family test, including negative tests."), and a passage written many times is judged by `no_excess_repeats` ("It is the test for a model that loops or writes a passage twice"), so a `present` claim of words a looping page holds now passes where it failed with `degenerate output: a 16-word passage written N times`. Verdicts move only from fail to pass, on outputs of 20,000 or more characters that write one 16-word passage 500 or more times. Impact on saved predictions has not been measured.
- `no_invented_text` takes the numbers of its law as optional settings, `run` (40) and `min_span` (10), which are what it reads with when a test names none (an `edit_rate` setting is accepted and not read): no score changes.
- A line of millions of characters (a maths span past the span limit is read as the text it is) is read in time that grows with its length: the reader made the text of a Code once per position, so it took minutes. No verdict changes.
- `heading_levels` searches the choice of copies exactly: a text written as a heading more than once is matched by a strictly increasing map from the gold's depths to the levels 1 to 6 and a matching of gold headings to distinct heading blocks, with no cap of 20,000 choices. A page whose copies made more than 20,000 choices (15 or more gold headings each written twice) could fail only because the fitting choice came late; it can now pass (loosens, only past the cap; no published page reaches it).
- A heading or a list item begins after its marker, whatever the marker's length: the 12-character room before the text is gone. What may stand before a heading's text or an item's text is symbols and a run of written markers (several may stack, `(iii) (a) (1) `; a heading also takes a section number of any length, `1.1.1.1.1.1.1.1 `), and any word before it is text. A longer marker prefix now passes (loosens, tiny); a prefix with a word still fails.
- A heading is its first line: `heading_levels` reads the run of text and inline elements before the first block element nested in a heading, whatever its length (the 2,000-character cap that read the first 300 characters of a long heading goes), and what follows that block is another block, so a gold `Intro Body` no longer meets `<h2>Intro<p>Body</p></h2>`. A heading with a nested block is rare in real outputs; the rescore checks the count.
- `max_tables` counts a Markdown table as a table: the output is run through `markdown.to_html` (the reader path's Markdown converter) before its tables are counted, so a pipe table counts as one (and `table_shape` finds it). Stricter: a page whose output writes tables in Markdown can now exceed `max_tables`, where the pipe tables were not counted before. The published dataset holds no `max_tables` test (0), so no published score moves.
- New test type `table_shape` (tables family): `anchors` (two or more cell texts of one table, cell claims) and the ranges `cols` and `rows`. The output tables holding the most anchors are the holders (none holding an anchor fails), and every holder's column count and row count, in slots, must lie in the ranges (a span counts the slots it covers, a vacant slot none). New tests, so new denominators in the tables family; no existing verdict moves. The gold step writes the tests (one per gold table, ranges set per table), so the published dataset holds none yet (0).
- `min_alt_images` is replaced by `alt_text`, a guard with no setting: a page passes when every image it draws (an `<img>` element or a Markdown image outside code) has alt text that draws something, and a page with no image passes (an output with nothing in it passes too). An image with no alt, an empty, white-space or zero-width alt now fails the page even when other images are described. Stricter for pages with several images, looser for pages with none; the `min` setting and the `min >= 1` loader rule go. The published dataset holds no `min_alt_images` test (0), so no published score moves; a gold that still names `min_alt_images` no longer loads.
- `no_invented_text` has a `scope` setting: `text` (the default) reads the text outside tables and figures, `table` reads the cells of tables, each with the same rule against the page's whole text and `extra` (text is invented when found nowhere in the page's text). A prose test no longer sees invented cells (a loosening: an output that invents text only inside a table now passes the text scope), and the cells are judged by a table-scope test, so the gold needs one such test per page with a table (new tests, new denominators; the gold step is not part of this change). The empty-output rule counts the letters of the whole page whatever the scope. The published `no_invented_text` tests keep their verdicts on prose; verdicts on cell invention move with the new tests (not measured here).
- Spacing in a maths span draws nothing outside a digit seam, wherever it stands (beside a script, a root, a fraction, a letter, at the edge of a script group): `x\quad2^2` is `x2^2`, `2^x\;2` is `2^x2`, `\sqrt{2}\,2` is `\sqrt{2}2`. A digit after a raised or lowered digit is a number of its own (`x^2\,2` is `x^2\quad2`, not `x22`; `x^2` is found in a bare line `x^23`). A big operator's limits belong to its atom (digits too: `⋃<sub>0</sub><sup>1</sup>` is `\bigcup_{0}^{1}`) and end a run. A drawn brace (`\{x\}`, `cases`, `\left\{`) and an escaped underscore keep their glyph in a reading; a blank between two words inside a group draws nothing. LaTeX verdicts of these shapes may change. Impact on saved predictions has not been measured.
- A spacing command between a surd and its group draws nothing (`\surd\, {x+1}` is `\surd {x+1}`); a postfix `%` or `‰` continues a term (`x=1` is not in `$x=1\%$`); an operator with nothing after it continues nothing; and the blank TeX sets beside an operator is free beside a script glyph (`a_4 \cdot b` finds `a₄⋅b`). An `equiv` class maps the letters of a maths font within the font. LaTeX verdicts of these shapes may change. Impact on saved predictions has not been measured.
- A LaTeX claim is read as the span it is: one reader renders claim and page alike (the maths span's rendering is its tokens), and the claim is found as a whole expression. A claim now compares what a character draws: bold or italic letters are the base letter plus an attribute that a LaTeX claim compares (`\mathbf{v}` is not `v`; a text claim ignores it), the other math alphabets, letterlike letters, `𝟙`-style digits and n-ary operators are their own cells; `ϖ` (`\varpi`) is drawn differently from `π` and stays distinct (ϱ/ρ and ϰ/κ still match). LaTeX verdicts may change. Impact on saved predictions has not been measured.
- Spacing in a maths span draws nothing: `\,`, `\;`, `\:`, `\!`, `\quad`, `\qquad`, `~` and any stack of them leave no symbol between neighbours, inside a script and a radicand too. The digit exception is the width: a narrow space between digits joins them (`2\,2` is `22`), a wide one or a quad splits them (`2\;2`, `2\quad 3` are two numbers), and a quad or a display row bounds a piece of a display. LaTeX verdicts may change. Impact on saved predictions has not been measured.
- A LaTeX claim compares each character's script form: a raised, a lowered and a plain letter or digit differ (`2^x`, `2_x` and `2x` are three readings), a script on a script keeps its own form (`2^{2^x}` is not `2^{2x}`, `{p^a}^b` is not `p^{ab}`), also inside a root or a fraction, and a digit run followed by a group ends at the group. LaTeX verdicts may change. Impact on saved predictions has not been measured.
- A sum or a product with a limit that holds a relation reads as the letter it draws (`Σ_{i=1}^n`), another n-ary operator as its binary form with any limit (`\bigcup_i` is `\cup_i`), also written as a glyph with `<sub>` and `<sup>` limits; `\underset{x}{\max}` reads as `max_x`; a prime belongs to its base (`{L_i}'` is `L_i'`), and a run of primes is one glyph, kept distinct from the glyph for three primes. LaTeX verdicts may change. Impact on saved predictions has not been measured.
- A display claim's rows are the page's rows: `\\`, the rows of `aligned`, `cases` and `align`, and the break between two display blocks part rows, an alignment point `&` draws nothing, and a matrix `&` is a cell seam (a cell of a matrix row is no equation of its own, and a claim of cells written without their environment is read as a matrix row or an aligned row). A line of LaTeX with no prose word and no control word is a display span. LaTeX verdicts may change. Impact on saved predictions has not been measured.
- A struck run inside a maths span (`<del>`, `\sout`) is an optional site: the equation is found with it and without it. A maths span the maths reader cannot read (nested more than 64 groups deep) holds no equation, an en dash is not a minus, a point between two letters is a product's dot, a point set off by thin spaces between digits is a product's dot, a raw `%` in a claim is also read as the printed sign, and a vulgar fraction glyph, a `\frac` and a case fraction are one fraction. LaTeX verdicts may change. Impact on saved predictions has not been measured.
- A prime reads with its base before other scripts regardless of TeX grouping; LaTeX verdicts may change. Impact on saved predictions has not been measured.
- LaTeX transpose marks and equivalent double delimiters share a reading; verdicts may change. Impact on saved predictions has not been measured.
- A `table_cell` relation text (`headings`, `section`, `row_groups`, `top_heading`, `left_heading`, `right_heading`, `up`, `down`, `left`, `right`) is matched as a cell claim, by one matcher: a blank is free only where it is an optional site or where removing it leaves the tokens unchanged, so the blank-free reading goes (`Stage 1Pre-Op` no longer meets a relation `Stage 1 Pre-Op`, `Sample sizeb` no longer meets `Sample size b`; `10 y` and `10y` differ). A trailing run of three or fewer dots or dashes, free in a relation text before, is text now (`Hettinger..` is not `Hettinger`); four or more stay a leader, and a trailing footnote mark stays free. The padded-LaTeX reading of a cell (`$ Total $` for `Total`) goes with it, so the maths reader alone decides such a span, for the cell as for `present`. Verdicts can only move from pass to fail for a system that glues or splits words in a heading, a row group or a neighbor; 7,824 tests hold a relation text that the old blank-free reading could have met, so the leaderboard needs the end regrade (not run here).
- A row of lone dashes or leaders (`— | — | —`) is no group row: a lone dash is a blank cell, and a group row needs a label, so such a row no longer ends the section above it and starts no row group.
- A group row is one thing: a row whose entries are one non-blank text, written across the table, in its first cell with the rest blank, or repeated in every cell (the same text once folded), is a group row for `section` and for `row_groups` alike. `row_groups` now reads a repeated-label row (`Male | Male`) as the group of the rows under it, as it read the other two writings: a loosening, a test that failed on such a page can now pass. `section` is unchanged for the three older writings. A repeated row is now a group row whichever test reads it, so `Yes | Yes` under a section row ends that section and is the section of the rows below (before, only a test that named `Yes` read it so): a `section` test whose cell sits under such a data row, below a named section row, now fails (stricter); a test that names the repeated value still passes.
- `empty_cell_ratio` counts slots, not cells: a spanning cell counts the slots it covers (a blank cell spanning a row of four is four blank slots, as written four times), a vacant slot counts nowhere, and the group-row excusal is counted in slots. The minimum is the test's `min_cells` setting (20 when a gold does not state it), and the limit is compared in exact arithmetic on the decimal as written (no `1e-9` slack). Direction: a table whose blank cells are wide spans can now fail where it passed; a table whose filled cells are wide spans counts more filled slots and can pass; a table of 20 slots or more but fewer than 20 cells is now judged. The published dataset holds no `empty_cell_ratio` test, so no published score moves.
- `no_block_in_cell` fails on every element a browser's default style sheet draws as a block, a list item or a table, not on 18 tags only: `section`, `article`, `aside`, `header`, `footer`, `main`, `nav`, `form`, `fieldset`, `address`, `details`, `summary`, `center`, `menu`, `dir` and `figcaption` in a cell now fail it (stricter). The published dataset holds no `no_block_in_cell` test, so no published score moves.
- No verdict changes: the search that finds a claim's anchor letters among a page's cells reads them with a bounded scan instead of a regular expression built from the cells, so an `order` test on a 4 KB page that took about a minute takes a tenth of a second and the time of one test no longer grows with a power of the page.
- A head row or head column written in bold is a head, as `<th>` is: a row of two or more cells whose every non-blank cell is all bold (a first column likewise) joins the headings, so `top_heading` and `left_heading` read a bold `<td>` header as a `<th>` one, a spanning bold group head included, and `blank_field` reads the field of a label in such a row below it. A single bold cell among plain ones stays a value. Only tables with a bold head row change: a `top_heading` or `left_heading` test on them can now pass where it failed, and one that was met by a nearer bold row can now fail.
- A table cell claim and a table cell page are read by the paragraph's rules, and an image is content in both: an `<img>` is the same mark on either side, so a claim `X` no longer equals a cell `<img>X` (the image is text the claim leaves out, as in a paragraph), and a claim reads across an image in a cell exactly as it reads across it in a paragraph. A drawn figure element (`svg`, `canvas`, `object`, `embed`, `video`) is an image mark as `<img>` is, so `a<canvas></canvas>b` no longer reads `ab`. Only a cell or claim that holds an image changes.
- `end` (and `empty`) on a table_cell test no longer read into a table written right after the anchor's table: a following table is another table, so a test that passed only because the next table continued the first one's rows now fails (and the reverse never holds); direction: stricter for `end`, no change elsewhere.
- A `format` test that says a mark is `absent` no longer needs a mark anywhere on the page: it passes when the span is found and carries none of the listed marks, also on a page with no marks at all (it failed there before, with `the output has no marks at all, so it cannot show that a mark is absent`). It loosens only: no verdict goes from pass to fail, and negative tests on pages without marks flip from fail to pass.
- `layout_kind` is decided by every block of the least area that covers the place, not by the first of them: two blocks of one box and different labels (`heading` and `text` over one line) used to pass or fail by the order they were listed in, and now a test of either label fails, since the other block holds the place too. It only flips outputs that draw two blocks of one area over a place with different labels (measured count to follow in the end rescore).
- A maths span's spacing commands draw by their width: `\;`, `\quad`, `\qquad`, `\ ` and `~` (5/18 em or wider) part two digits into two numbers (`$2\;2$` is `2 2`), `\,` and `\:` (narrower) group them as one number, `\!` joins them; beside no digit a narrow or wide command draws nothing, as before.
- A maths span is read as the text it renders, in a claim as on a page: `$40^\circ$C` is `40°C`, `$p_{H_2}$` is `p` with a lowered `H₂`, a typed blank inside a span is free (TeX draws none), and a span's edge renders nothing, so `y$ H₂O $n` is the word `yH₂On`, as the plain text is. A fraction renders to its linear notation (`\frac{ab}{c}` is `(ab)/c`, `\frac{1}{2}` is `1/2`): a claim `(ab)/c` is found in `\frac{ab}{c}` and `ab/c` is not.
- A visible underscore in page text is no subscript: a LaTeX claim `\mu_1(0)= \mu_2(0)` no longer matches a page that prints `μ_1(0) = μ_2(0)` with the underscores (the claim renders `μ₁(0)`); only `<sub>`, `_{..}` from markup and a rendered `$..$` span are subscripts. A visible `^` still reads as a raised run.
- The three text guards read through the one reader and count content cells (a letter or a digit with its marks): `page_near_empty` counts content cells where it counted characters (its `max_chars` setting keeps its name and now counts cells), `no_excess_repeats` takes an optional `min_run` setting (16 content cells, as before it was 16 words) and `no_invented_text` optional `run`, `min_span`, `edit_rate` (40, 10 and 10) and `scope` (`text` outside tables, or `table`) settings; a number a test names must be a whole number of 1 or more, and `min_span` at most `run`. The three guards judge the page outside figure regions; `no_invented_text` now reads numbers (an invented run of numbers is invented text), judges each unit as a whole when it is shorter than `min_span`, drops the short-output clause (an output holding few of the page's words passes), and a passage written twice is covered (`no_excess_repeats` judges it). `no_excess_repeats` joins a hyphen across a line wrap only inside one block and reads a `<math>` element as the reader does. Score impact: verdicts of these three types can change in both directions on pages with numbers, short units or math; the loop rule no longer fails a page by itself (a page over a work bound fails every test as degenerate output).
- A leader is a run of four or more of one repeated symbol wherever it stands, and underscores are one of the symbols: a mid-line `.....` or `_____`, an underscore run glued to a word (`token____`) or a spaced run (`_ _ _ _`) is optional on the claim's side and on the page's alike, and its length is free, so `see token____ here` is found in `see token here`. Three or fewer underscores are ordinary symbols. A sign split from its number by a break joins it the same way in a claim as on a page.
- A heading or list line that opens with an optional site (a struck run, a footnote mark: `<h1><del>Old</del> Title</h1>`) opens with the text after it, as the site is optional everywhere else: `heading_levels` and `list_markers` no longer fail such a line. A table cell that holds struck words is no longer ruled out by the edit-cost early exit (it counted the struck letters as text the gold must pay for), so a cell match that passed without the early exit passes with it.
- A table cell that holds only a run of four or more dots or dashes is empty, and a trailing run of four or more at the end of a cell is layout, so `Hettinger....` is the cell `Hettinger`. `\(..\)` has no literal reading in a table cell either: `\(1 000\)` reads `1000`. A `%` or `‰` glued after a `$..$` span is the span's quantity. The words of a `\text{..}` group over an arrow (`\xleftarrow{\text{..}}`) are read as text. A heading or list item whose opening is struck text still opens with the claim.
- A page's `\(..\)` and `\[..\]` maths is read only as the maths reader reads it: the literal reading of its delimiters, which only a `$` span has, no longer offers a second reading, so `\(1 000\)` is `1000` and no longer `1 000`; a note letter after a number inside maths (`\(r = -0.23^b\)`) is the `<sup>` mark it reads as in markup.
- An equation beside a `<figcaption>` (or any line-breaking tag of the reader) or an image is bounded by it: `x = 1` is found in `<figure>$x = 1$<figcaption>c</figcaption></figure>`, where the caption's letter used to continue the equation's last term. Score impact: `latex` tests on pages that set an equation next to a caption can flip from fail to pass.
- A bare number hugged by dollars and followed by a digit (`$7$7`) is a maths span, as a bare letter is (`$a$7`): its edge renders nothing, so it reads `77` as `$7$a` reads `7a`. Two prices glued with no blank (`$100$200`) read as a span and a number now; a price before a space or a letter is unchanged.
- A raised or lowered run written in TeX (`$x^{-1}$`, `$\cdot^2$`, `$(x)^2$`, `$^{14}\mathrm{C}$`, `$\mathrm{CH_3COO^-}$`, `\ce{CH3COO-}`) in a claim reads as the glyphs and `<sup>`/`<sub>` write it, so the three forms of a claim give one verdict on every page; a lone raised sign after a letter (`Cl<sup>-</sup>`, `$Cl^-$`) is the glyph's (`Cl⁻`) and keeps its case at Words as the glyph does (`COO<sup>-</sup>` no longer loses at Words to `COO⁻`). Below Words a raised or lowered digit is no edit away from its plain digit (it was one edit at Id after a letter or a bracket): `m²` finds `m2` at Words only.
- A page that writes a raised digit run as inline maths (`p$^{1}$`) now reads as `p<sup>1</sup>` does: an optional footnote mark, so `p 1` no longer matches it at Words.
- `empty_cell_ratio` no longer counts a cell that holds only an empty `<svg></svg>` as filled (nor `<math></math>`): a table of such cells is as empty as it looks, so it now fails at the ratio it was passing at (a drawn svg, an image or a formula still fills its cell).
- `repeat` counts the interval of mandatory and total copies: a copy written only inside struck text is optional, so `repeat` with `[0, 0]` now passes on a page whose only copy is struck (it failed before); `absent` still fails on any copy, struck included. Score impact: repeat-zero tests on pages with struck copies flip from fail to pass.
- An image is a floating element no text span crosses: the reader emits one object character for an image with no text, and a claim that spans an inline image (`alpha<img>beta` for `alpha beta`) now fails at every budget where an image used to read as a blank; a claim beside an image is unchanged. A struck cell on a window's edge now stays in it (`order` cannot reuse struck text), and a unit's case stays exact beside a struck run (`7a` no longer finds `<s>b</s>7A`). Score impact: tests whose claim spans an image or whose struck text sits beside a claim can flip.
- A blank field is table-aware: in a table a label's field is the rest of its own cell, then the cell to its right, or the cell below when the label is in a header row (a row of `<th>` cells); a cell to the left, two to the right, or a row below a body-row label is not its field, and text after the table is another field's. Outside a table the field stays line-based. An image fills a field (the reader gives an image with no text one object character, `IMAGE_MARK`). Score impact: blank-field tests on forms whose value sits beyond the neighbouring cell now pass where they failed, and tests whose value is an image now fail where they passed.
- A slash chain of three or more integers (`12/03/2024`, `1/2/3`) is one token whose parts do not match alone; a pair of boxes (`A A`, `1 2`) is no comb (three or more); a raised digit after bare letters (`p¹`) is an optional mark again; a letter inserted before a glued code (`a7` vs `aa7`) fails at every budget; `\hat{x}`/`\vec{x}` read as the letter and its combining mark; `a<s>b</s>a` is the word with and without the struck run. Score impact: pages with spaced digit pairs or a struck run inside a word lose or gain a match; nothing else moves.
- A one to three letter run glued to a number or code on either side (`kg5`, `K2`, `FY2023`) or before a raised or lowered digit (`MA²`, `R<sup>2</sup>`) keeps its case at Words, as `5 kg` and `No 5` do: `FY2023` is no longer found as `fy2023`. Lowers the score of a page that changes the case of such a code or of a short word that carries a footnote mark; raises none.
- The Devanagari double danda `॥` equals `|` and the Armenian full stop `։` equals `:` at Words (exact at Cased); the acute accent `´` is a high single quote in every position (it was an accent after a letter); Thai and Lao sara am (`ำ`) stay one cluster whatever its encoding. Changes the verdict only of pages that write those marks.
- A one to three letter run before a number (`No 5`, `kg5`, `p 0.05`) keeps its case at Words, as the trailing unit does: `No 5` no longer finds `NO 5`. A vowel mark (Arabic harakat, Hebrew points) is an optional site: a page that leaves a gold's mark out still matches, a wrong or extra mark costs an edit. Raises scores of Arabic and Hebrew pages that drop the gold's vowel marks; lowers none.
- The `bullets` and `middot` operations leave the text fold (a no-op and a bullet removal that the `bullet_free` reading already made free), and the scoring pages say what the scorer does: a raised dot is not a point, `E` is not `e`, a bullet is a role. Changes no scoring behavior.
- A gold that writes a currency sign glued to its number (`$5`) now finds the sign and the number in two cells of one table row (the cell seam is the blank of the claim, free both ways); it can only newly pass. A block break between them keeps its not-free blank.
- The blank-field documentation and cases state what the scorer does since blank fields run through the sequence matcher: only what follows the label, to its stop or the end of the page, counts (text before it, on its line or above, never does; the next rows and what follows the table do). Changes no scoring behavior.
- A law and tests pin script punctuation (`。`, `、`, the danda, the Arabic comma and the rest) as equal to its Latin counterpart at Words and different at Cased, and never folded between two digits; changes no scoring behavior.
- Generated vulgar-fraction tests change no scoring behavior.
- Clarifying sequence window roles changes no scoring behavior.
- Clarifying scorer foundations changes no scoring behavior.
- Documenting scorer definitions and law dependencies changes no scoring behavior.
- Documenting first principles and law dependencies changes no scoring behavior.
- A generated maths-quantity law changes no scoring behavior.
- Generated case and script-form law tests change no scoring behavior.
- A cell-seam metamorphic test changes no scoring behavior.
- A bounded verdict-purity check changes no scoring behavior.
- Internal dead-code cleanup has no intended score impact.
- Text tests read adjacent table cells like words separated by spaces; verdicts can change in either direction. Impact on saved predictions has not been measured.
- Text tests read numbers in mathematical fractions as separate quantities; verdicts may change. Impact on saved predictions has not been measured.
- Raised and lowered digits in text and math are compared consistently across decimal numeral systems; text-match verdicts may change in either direction. Impact on saved predictions has not been measured.
- A vulgar-fraction glyph (`½`, `⅟2`), a rendered `\frac` and a typed `1/2` read as the same tokens: a blank, the numerator, the bar, the denominator, a blank. `1½` is `1 1/2`, not `11/2`; every slash between two numbers bounds them; a claim whose LaTeX renders to nothing fails. Verdicts may change. Impact on saved predictions has not been measured.
- Text matching at the Text point reads wrapped hyphens in gold and output consistently; verdicts may change in either direction. Impact on saved predictions has not been measured.
- An absent test's edit budget is the test's own `max_diffs` (at most a quarter of the folded text), read at Words; it was always the quarter. A test with a smaller budget now passes near copies it used to fail. Impact on saved predictions has not been measured.
- In a blank-field or order check, a window inside a wider window of another anchor belongs to the wider one whatever the two anchor texts' lengths; it was decided by text length. No change on the doc cases; impact on saved predictions has not been measured.
- Text tests read a box by its state: every checked box equals every checked box, every unchecked box every unchecked box, and a bare tick (`✓ ✔ ✅`) and a bare cross (`✗ ✘ ✕ ✖ ☓ ❌`) are exact symbols that equal no box and not each other. A gold's checked box no longer reads an output's lone `X` or `×`. Verdicts can change in either direction (tick or cross against a box, lone `X` against a box). On one saved Chandra run, 34 of 2,847 tests that name a box or mark flip: 32 pass to fail (a gold `☒` met by a `✓`, `√` or lone `X`), 2 fail to pass.
- Up: `present`, `order`, `repeat` and `verbatim` tests pass when the page writes a superscript tag in uppercase or with attributes (`<SUP class="x">2</SUP>`), and when a raised digit run in math reads the same as the gold's markup.
- Up: text tests pass when the page and the gold differ only in the case of a short word after a trailing currency sign, or in Turkish capital I and dotless ı in a word after a number, when the comparison ignores case.
- Changed: text tests of a `±` number glued to a letter (`x±5`, `x ±5`) read both forms alike and keep the sign with the number, so their verdicts can move either way.
- Changed: Arabic and Persian letter matching follows Unicode joining types, so text tests near uncommon letters of those scripts can change verdict. Repeat detection and gold validation read extended Han and kana characters as letters of their script, so `repeat` tests on such text can change verdict.

### Removed
- The `verbatim` test type. Its claims are written as `present` and `order` tests.
- The `OPB_RAISE_SCORER_ERRORS` and `OPB_ENFORCE_WORK` environment variables: pass `raise_errors=True` or `enforce_work=True` to `compare.score`.
- The commands and flags from before 1.0: `opb providers` (use `opb systems`), `opb reparse` (use `opb reread`), `--provider` and `--wants` on `opb predict` (use `--system` and `--outputs`), and `--outputs` and `--unsupported` on `opb grade` and `opb score`. Each is now a usage error.

### Fixed
- Raised digit runs cost the same text edit in math as in superscript markup, and superscript elements read the same under every tag spelling.
- A `±` sign is read with its number, so `x±5` and `x ±5` read alike.
- A `±` sign stays with a figure that carries a currency sign or code, a percent or per mille sign, or a unit (`x ±5%`, `x ±5 €`), so the bare figure is not found there.
- A `±` between two values is an operator whatever the blanks around it, so the number after it is found in `69.12±6.11%`, `69.12 ±6.11` and `mean 69.12±6.11`, as in `69.12 ± 6.11`.
- A `verbatim` test on a page with many `±` figures costs time in proportion to the page.

### Added
- Gold lint `format-enumerator`: a `format` span with no `before` context may not open with a list enumerator (`19. `, `3) `), and a `before` context may not open with a number and a dot (`19. `, `1780.`, `[45]. `); at the start of a block the reader takes it as an optional list marker, so the claim has nothing to hold it.
- `compare.score` takes `explain`, `enforce_work` and `raise_errors`, for one call, in place of environment variables.
- Dataset mode: `pytest tests/env_suites/dataset --dataset PATH` checks a dataset folder (its manifest, schema, gold lint, empty-output gate, reflexivity, and the metamorphic relations on a seeded sample of its tests).
- Relations M967 to M972 test that how a page is cut into layout blocks does not change a `layout_kind` verdict: only the smallest block covering half of the line decides, and its text is never read.

### Data and format

- The test schema 1.0: `absent` and `blank_field` are test types of their own (no longer `present` with `absent` or `blank_after`), and a count, threshold, kind, kinds, depths or marks is an arg written `{"value": v}`, not a setting. Settings hold only the optional parameters a type reads with a default (`min_run`, `run`, `min_span`, `edit_rate`, `scope`, `min_cells`). The loader still reads the older form, which the published v1.0 dataset writes, as the same test. `docs/contributors/building-tests.md` has the schema.
- Removed the November 10 Gemini 4 run notes, `docs/llm-run-summaries.json` and `scripts/reproduce_gemini4.py`: later runs of both models supersede them.

## [1.12.2] - 2026-12-17

### Score impact

- No verdict changes: this touches the LLM adapter only, and it sends the same requests and reads the replies by the same rules. No scorer code changed. The published leaderboard was not regraded.

### Added

- `omni_parse_bench.harness.providers.llm` exposes the pieces `llm.call` is built from, so a runner that sends the same requests another way (a batch API) reads the replies by the same rules: `request_body` (the JSON body of one output's request, also accepted by `llm.chat`), `classify` (a reply is `usable`, `blank`, `length`, `content_filter` or `unusable`), `TERMINAL`, `terminal_error` (the page's final failure for `length` and `content_filter`), `refusal` (a 403 safety block as the page's refusal), `cost` (what a reply cost; `_cost` stays as an alias) and `ask` (the shared attempt loop, optionally continuing from a batch reply `first` with `first_cost` and `extra_body`) (#188).

### Fixed

- `errors.account_403` extracts error text values (never dict keys, so a key like `safety_settings` on a dead-key 403 still stops the run) and recognizes `llm.refusal`'s message; `llm.refusal` falls back to `str(exc)` on empty bodies (`""`, `{}`); `llm.cost` validates token counts and ignores `bool` and non-finite (`NaN`/`inf`) values, handles non-dict `usage`/`cost_details`, and labels BYOK `upstream_inference_cost` as `(fee unknown)` when `usage.cost` is absent (#188).

## [1.12.1] - 2026-12-15

### Fixed

- The README and docs quote the counts of the published dataset.

## [1.12.0] - 2026-12-14

### Score impact

Scores are not comparable with 1.11.x. The scorer reads text, numbers, equations and tables by new rules, and the test schema changed. Regrade every system with 1.12.0.

Direction of the rule changes, by test type:

- Up: `present`, `order`, `repeat`, `verbatim` and `table_cell` tests of text that carries a leader run after a full stop, an invisible character inside a code, a bracket left open around a number list, a unit after a run of spaces, a vulgar fraction, a struck run, a number written by an `<ol>` item, a footnote mark after a heading or neighbor text, or a Persian yeh or kaf written in its Arabic form; an `order` test whose text before ends in `;` or `:`; a `table_cell` test of a long cell in an Indic script; `present.latex` tests of equations with `\surd` spacing, a prime after a subscript, CJK text beside the equation, a sentence's full stop before a text group, or a vulgar fraction; `heading_levels` tests of numbered headings; `blank_field` tests whose entry is struck; `empty_cell_ratio` tests of tables with group-heading rows; `no_invented_text`, `absent`, `no_excess_repeats`, `layout_absent`, `max_tables`, `empty_cell_ratio` and `no_block_in_cell` tests of an output with nothing in it; `layout_absent` tests of a blank page that has no `blocks` output; `no_excess_repeats` tests of outputs that write a figure's text both as `<p class="img-text">` and in the body.
- Down: `present` tests of a raised run or fraction that the output continues (`x²` is not found in `x²y`, `x^23` or `x²³`; `1/2` is not found in `21/2`; `x=1` is not found in `$x=1\%$`); `present.latex` tests of an equation the output writes as a fraction (`1/23`, `11/2`) that is not the gold's; every test of a degenerate output, which now fails all the tests of its page; a gold that writes a number an `<ol>` item is not drawn with.
- Unchanged: `layout_kind` (except on a blank page without `blocks`), `min_alt_images` and `figure_text`.

### Changed

Text (`present`, `order`, `repeat`, `verbatim`, `no_excess_repeats`, `no_invented_text`)

- A raised run (`<sup>`, Unicode superscripts, or a typed caret exponent outside math) is one atom and acts as a letter at a word edge. `10^2`, `10²` and `10<sup>2</sup>` read alike, and so do `x^4`, `x⁴`, `m^-1` and `m⁻¹`; `x²` is found in none of `x²y`, `x^23`, `x²³` or `x<sup>23</sup>`. A caret with no base, with a space after it, or in code stays literal.
- A struck run of any length is optional: a claim passes if the page, read as written or without the struck run, satisfies it. A `blank_field` test reads a struck entry beside its label as no value (`Date of birth: <s>N/A</s>` passes).
- A leader run after the text's own full stop does not swallow it (`Alpha.` is found in `Alpha. ......`; `Alpha.......7` is still one leader). A soft hyphen, a left-to-right or right-to-left mark, a word joiner or a byte-order mark inside a code of letters and digits is no text. A bracket left open or unmatched around a number list is matched by the page that closes it.
- Arabic yeh (ي) and Persian yeh (ی), and Arabic kaf (ك) and Persian keheh (ک), are one letter at the start and in the middle of a word; alef maksura (ى) and ی are one letter at the end of a word and alone. Elsewhere they stay two letters, and a zero-width non-joiner is no text.
- An `<ol>` item's number is an optional token in every reading: a text that opens on it finds the item, a text that runs across the list passes with the number left out, and a wrong number fails. The number opens no copy that `repeat` counts and is no digit of a number written before the list. A letter followed by digits (`a2`, `B7`) is one token. A comb of digits followed by a possessive (`8 1 0’s`) reads with its number.
- A unicode vulgar fraction (`½`) and the fraction slash (U+2044) read as the fraction they stand for, in text and in math.
- A sign before a number does not change how the unit glued to it reads in another case: `±100PPM` meets `±100ppm` as `100PPM` meets `100ppm`.
- A claim that does not hold the number reads the letters a page binds to a number as ordinary words: `pcr and culture results` is found in `Table 2 PCR and culture results` as in `The PCR and culture results`. A claim that holds the number keeps its unit exact (`2 pcr` does not find `2 PCR`; `775 nm` does not find `775 NM`).
- `repeat` counts the words of a text group (`\text`, `\textbf`) in a math span as prose, once per place: `Armijo` in `$a \xleftarrow{\text{Armijo conditions}} b$` is a copy, and a place the page's own reading already counts is not counted again.
- `verbatim`: a start or end anchor written inside the `\text` group of a math span closes its region; a raised or lowered run of digits reads the same in `<sup>`, `$^{2}$` and `²` (and in the lowered forms); a gold of only dots is a blank region.
- `blank_field`: a field number before the label (`8)`, `(8)`, `[8]`, `a)`, `iv.`, `A.`, `a2`, `1.1`, `8:`) leaves the label blank; a value before the label still fills it.
- `order`: when the text before ends in `;`, `:` or `、` and a number starts the next block, the list separator is one character for the page's number reading and the gold's trailing mark, so a page that writes the answer exactly passes.
- `no_invented_text` passes an output with no letters; an output with some letters but under a quarter of the page's still fails. `no_excess_repeats` does not read text taken out of a figure region (`<p class="img-text">`). An `absent` test of a single symbol glyph (a checkbox, a tick) needs no 20 characters.

Equations (`present.latex`)

- An equation is a whole expression, read at edit budget 0. Spacing between `\surd` and its radicand, and an empty script on the radicand, are free; a Unicode prime after a subscript (`L_i′`) reads as `L_i'`.
- A full stop before a text group, or ending a text word, is a sentence's point and no multiplication dot.
- A fraction is a whole expression: `1/2`, `\frac12`, `\tfrac12`, `\dfrac{1}{2}` and `½` read alike, and `11/2`, `1/23`, `1/2/2020` and `21/2` do not hold `\frac12`. A postfix `%`, `\%`, `‰` or `\permil` continues the expression.
- KaTeX runs in QuickJS (`quickjs-ng>=0.18.0,<0.19`) in place of an embedded V8 (`mini-racer`, no longer a dependency), with limits per call of 1024 KB of stack, 256 MB of memory and 5 seconds; a call that reaches a limit reads as no math. A missing or unstartable math runtime raises `equations.MathRuntimeError` at first use.

Tables (`table_cell`, `empty_cell_ratio`, `no_block_in_cell`, `max_tables`)

- A row of its own that labels the rows under it (one cell across the table, bold or not, or the only text of its row) is their outermost row group, up to the next such row.
- `empty_cell_ratio` excuses the empty cells of group-heading rows (the first cell has text and spans nothing, the other cells are empty) one for one against the filled cells outside such rows: the share is `(empty - excused) / (cells - excused)`. The 20-cell minimum counts all cells, and adding empty cells never makes a failing table pass.
- A cell of more than 64 characters counts letters as grapheme clusters, not code points, in the early exit that bounds its cost: a cell in Hindi, Bengali, Malayalam or Telugu (conjuncts) that holds the gold's text exactly passes.
- A heading, section or neighbor text followed in the page by a footnote mark (`GBMSM)ᵃ`) is read without the mark.

Format and layout

- `heading_levels` finds a heading behind a section number (`3.2 `, `1 `, `§ 4 `); a prefix with a letter run (`Chapter 3 `) or of 13 characters or more is text.
- A gold file may declare `"blank": true` beside `tests`. On a blank page a missing `blocks` output reads as no blocks, so `layout_absent` passes and `layout_kind` fails for want of a block. A page with no output at all fails every test.

Empty output

- A test that only says what the output must not hold (`absent`, `no_excess_repeats`, `no_invented_text`, `layout_absent`, `max_tables`, `empty_cell_ratio`, `no_block_in_cell`) passes an output with nothing in it, on a blank page or not. Every other test type needs its text, cell, anchor or label and fails an empty output.

Test schema

- Test types `absent` (was `present` with `absent`) and `blank_field` (was `present` with `blank_after`; its `content` is named `label`) replace the earlier forms. A threshold, kinds, marks and depths are one arg `{value}`; `max_diffs` is gone from `format`, `verbatim`, `layout_kind`, `no_excess_repeats` and `no_invented_text`; `format`'s `marks` maps each mark to true (on the span) or false (off it). A test's family follows from its type alone. The loader reads the earlier forms to the same parameters; `unit_tests.check` refuses them in new gold.

### Added

- Provider row `liteparse-ocria-nano-1.5` (`ocr: true`, `ocr_backend: ocria-nano-1.5`): LiteParse's ocria-nano backend with the OCRia-nano 1.5 models, pinned to LiteParse 2.23.3 (the other LiteParse rows stay on 2.21.1). It refuses another LiteParse version and models that are not 1.5.x.

### Removed

- `omni_parse_bench.normalize` (the module and its re-export from the package). Use `omni_parse_bench.reading.fold`: `normalize.fold(s)` is now `fold.fold(s)`.

### Performance

- An output is degenerate, and fails every test of its page with `degenerate output: <cap>`, when any of these holds: more than 1,000,000 raw characters; more than 200,000 characters of text; elements nested deeper than 200; more than 50,000 elements; more than 2,000 start tags of one formatting element without an end tag; braces nested deeper than 200; or, in 20,000 characters of text or more, a run of 16 consecutive words written 500 times or more. The check is one linear scan before any reading of the page. Faithful output stays far below every cap.
- Grading cost is linear in the size of the output on every adversarial family measured: no test costs more than about 20 CPU seconds on one pod core at 32,000 tokens or 48,000 elements, and no verdict changes. Two readings of a page are paired where they differ over at most 250,000 pairs of tokens, and over that only the stretches that no token both readings hold once cuts go unpaired. A window takes in at most 64 free cells (blanks, breaks, raised marks) in a row, so a claim is not found across a run of a hundred or more raised marks. A claim that asks only whether a text is on the page stops at the first window that costs nothing.

### Documentation

- `no_excess_repeats`: the docs state the rule for building the test from born-digital text layers and its measured pass rate. No code or verdict change.

### Fixed

- A raised digit glyph inside a word on the page (`3250m²`) reads as the printed form, as on the gold, so text that matches the gold exactly is found at every point. Before, the page's `²` cost one edit at Text.
- An output whose list numbers are circled or other non-ASCII digits (`<li value="②">`) no longer raises a scorer error. The same holds for a circled digit in a `<sup>` mark after a letter (`恰<sup>②</sup>`).
- An output that puts two or more `<math>` elements in one parent (for example one table cell) no longer raises a scorer error: each equation is read in place.

## [1.11.2] - 2026-12-09

### Score impact

- No score changes. Neither change below alters a verdict or a reason.

### Changed

- Collecting the tests of a dataset is faster: the cache of a gold text's claim cost (`_claim_cost`) is no longer capped at 512 entries, so a dataset with many distinct gold texts no longer recomputes it. Results are the same.

### Fixed

- The `opendataloader-hybrid` serve folder listens on port 8001 like every other serve folder (it used 5002): its Dockerfile, `start.sh`, the adapter's default `base_url` and docs/providers.md now say 8001. Pass `--set system.opendataloader.base_url=...` to keep another port.

## [1.11.1] - 2026-12-09

### Score impact

- Up on equations with a primed symbol before an exponent or subscript, on equations with stacked indices or a spacing insert in an array's column spec, on repeat tests over a number written in a code block, on verbatim tests whose content breaks two or more words at a line-end hyphen, and on number tests whose value carries a raised letter. A latex `present` test whose gold braces the primed base (`{p'}^2`) failed an output that writes it unbraced (`p'^2`), and the reverse, because TeX reads the unbraced form as one superscript (`'2`) and the braced form as two levels; both mean (p')². They now read alike. In the release-cut dataset 57 of 3,782 latex tests write a prime next to `^` or `_` (9 with a braced primed base, 44 with an unbraced one). In a regrade of saved predictions from 8 systems on the pages of 6 of those tests, 38 verdicts changed from fail to pass and none from pass to fail. Stacked indices: 6 latex tests write `\substack`, `\atop` or `\genfrac`; in the same kind of regrade, 1 of 16 cached verdicts (2 tests) changed from fail to pass and none the other way. Array column specs: in the same kind of regrade 4 verdicts of 4 tests on one output changed from fail to pass (the output was unreadable as math before), and none the other way. Repeat tests: a number that sits in a bracketed list inside code (`torch.Size([1, 832, 3, 3])`) was dropped as a citation; over 3,965 verdicts of 90 repeat tests on pages with such lists, 7 verdicts of 1 test changed from fail to pass and none the other way. Raised letter after a decimal: over 108 verdicts of 6 number tests on pages that write `<sup>e</sup>` after a decimal, 27 verdicts of 3 tests changed from fail to pass and none the other way. Hyphens a line broke after: over 14,062 verdicts of 291 verbatim tests whose content has two or more of them, 1,213 verdicts of 61 tests (53 systems) changed from fail to pass and none the other way. Every other test type, and every latex test with none of these, is unchanged.
- Up on equations whose big operator (an integral, sum, product, union) carries scripts or whose fence is an angle, floor, ceiling or bar bracket, when a page writes them as Unicode with `<sub>` and `<sup>` instead of LaTeX; nothing else changes. Not regraded.
- Up on `present` tests with a LaTeX equation that an output prints inside a larger display (as a row, or a statement apart at a quad, a comma, a semicolon or a connecting word) with a digit, sign or exponent beside it, or that it prints as `\underset{b}{a}` for `{a \atop b}`. Not regraded.
- Up on a markdown page whose inline math is padded with spaces inside its dollars (`$ X_i $`) and holds `_` or `*` pairs, which became emphasis before the page was graded; up on `\surd` before one symbol or group for `\sqrt`, and on `\overset{\circ}{A}` for `\mathring{A}`.
- Down on a test whose gold is a flat index (`k_1`) when the output writes `\underset{1}{k}`: that is now a stack, as `\substack` is. An operator under `\underset` (`\underset{x}{\max}`) keeps reading as its limit. Down on a test whose gold is `A^\circ` when the output writes `\overset{\circ}{A}`: that is now a ring.
- No score changes on the tests published before this release: neither change below alters a verdict a test could give before. Two additions for new tests: `heading_levels` (format family, reported beside the headline, never inside it) and `repeat` at a count of 0.

### Added

- A test type, `heading_levels` (format family, reads `html`): two or more headings keep their relative levels. Of any two, the one of the smaller gold depth must have the smaller `<h1>` to `<h6>` number and equal depths equal numbers; absolute levels are never read, and a text the output does not mark as a heading fails. A markdown output is read as the HTML the harness makes of it. See docs/scoring/heading_levels.md. Relations M418 to M422 state it.
- `repeat` takes `expected_count` 0: the test passes when the content has no copy, by the same count as at any other number, and the content may be of any length (one glyph, `☐` or `☒`, is enough; an `<input type="checkbox">` reads as its glyph). Until now a count had to be 1 or more, and `present` with `absent` needs 20 folded characters. Relations M423 to M425 state it; see docs/scoring/repeat.md.

### Changed

- Grading is faster with the same verdicts and reasons: a page's reading and its anchor searches are built once per page and reused by its tests, and pages are graded in worker processes that read their own files, largest first. On 3,695 pages and 66,415 tests every verdict and reason is unchanged.

### Fixed

- A prime or several primes followed by a superscript or subscript read the same whether the primed base is braced or not: `{x'}^n`, `x'^n` and `x^{\prime n}` match, as do `{x''}^n` and `x''^n`, `{x'}_n` and `x'_n`, and `{x'}_i^2` and `x'^2_i`. The primes read as a superscript of their own, before the subscript and the exponent. `x^\prime` and `x^{\prime}` equal `x'`. The rule is narrow: `{x^a}^b` and `x^{ab}` stay different, and so do another exponent or another number of primes. See docs/scoring/present-latex.md. Relations M362 and M363 state it, in fixture and dataset mode.
- Two indices stacked in a script read as one stack, however written: `{k \atop 1}`, `\substack{k\\1}` and `\genfrac{}{}{0pt}{}{k}{1}` match (`\substack` of two rows used to read as two rows of a table). Their content and order stay: `k_1` and `\substack{1\\k}` differ from `\substack{k\\1}`. See docs/scoring/present-latex.md. Relations M364 and M365 state it.
- In an array's column spec, an `@{...}` or `!{...}` insert that only spaces (`\quad`, `\qquad`, `\,`, `\;`, `\:`, `\!`, `\hspace{...}`, `\kern...`, or nothing) reads as absent. KaTeX refuses such a spec, so one array such as `\begin{array}{l@{\qquad\qquad}rcl}` made the whole output's math unreadable (`no math in the output`). An insert with any other content behaves as before. Relations M368 and M369 state it.
- Text in a code block (`<pre>`, `<code>`, `<tt>`) is never a footnote marker: a bracketed number list such as `[1, 832, 3, 3]` in a tensor shape holds its numbers for `repeat`, while the same list in prose is still a citation and is dropped. Relations M366 and M367 state it; see docs/scoring/repeat.md.
- Each hyphen a line broke after in a verbatim content is read kept or joined on its own: a content with two of them (`mod-` `ule` and `hypo-` `reactivity`) matches `module ... hypo-reactivity` and `mod-ule ... hyporeactivity`, which it failed while `module ... hyporeactivity` and `mod-ule ... hypo-reactivity` passed. Past eight such hyphens in one content the reading is all kept or all joined. See docs/scoring/verbatim.md. Relations M370 and M371 state it.
- A raised `e` after a number written with a decimal point or comma (`0.003<sup>e</sup>`) is a footnote letter like any other raised letter, not the French ordinal `1<sup>e</sup>`, so the number is found. Relations M372 and M373 state it.
- Inline math inside the region of a `verbatim` test reads as the text it renders, as it does in every claim that finds text: a page that writes `($p = 0.068$)` or `$\text{SBP} = 0.402 \times \text{body weight} + 90.8$` is the gold `(p = 0.068)` or `SBP = 0.402 × body weight + 90.8`, whichever part of the passage sits inside the dollars. The reading is added to the page's own; a changed number or word inside the math still fails. See docs/scoring/verbatim.md. Relations M374 and M375 state it.
- A test's `args.equiv` may declare a class of punctuation marks: `"equiv": [["·", "."]]` makes a medieval punctus and a full stop read alike on that test, in either direction (one grapheme per member, a single punctuation token of the text). A class is all letters or all punctuation, and a mixed class is a load error that names the test and the class. Dashes, brackets, quotes, percent and footnote marks stay protected. The mark never matches a letter or a space, a number's own point and an equation's symbols do not move, and without the declaration `·` stays distinct (`l·l`, products, list dots). See docs/scoring/equiv.md. Relations M376 to M379 state it.
- A Han, kana or Hangul character beside a number bounds it as a space would, glued or not: `市场1.115亿美元` holds `1.115` as `市场 1.115 亿美元` does (a glued magnitude or counter such as `亿`, `万` or `人` was read as a unit letter that makes the number part of a word). A Latin letter glued to a number still does not bound it (`RT5795A` holds no `5795`). Relations M381 and M382 state it; see docs/scoring/present-number.md.
- A number written with a decimal comma (`47,5%`, `12,5 μ`) is found inside a closed bracket of the page as it is written. A bracket reads `a,b` as the list `a`, `,`, `b` and that reading replaced the one number, so `47,5%` failed `population (47,5% en 2020).` and passed `population 47,5% en 2020.`, and a passage claim failed once an earlier `(` closed after it. The number is still matched whole (`47,5` is not found in `(47,55)` or `(47, 5)`). A bare `[0,36]` stays a citation list. Relations M383 and M384 state it; see docs/scoring/chain.md.
- A line break beside a math operator sign is a blank as a space is: a `verbatim` gold copied from a wrapped column (`38.4 ±` then a line break, then `38.8`) found only a page that wrote the blank, and failed `38.4±38.8`. The signs `± × ÷ · ≤ ≥ ≠ ≈` anywhere and `= < >` between two numbers take a space, a no-break space, a line break or nothing beside them alike (spaces already were free); a `±` with nothing before it stays a Sign, and `·` glued between digits stays a decimal point. Relations M385 and M386 state it; see docs/scoring/chain.md.
- A label or stop a form prints with a `*` after its last word (`Code postal* :`) matches the gold's `code postal* :` in a blank-field test, and a label that is its own paragraph or `<br>` line in a cell is no longer judged by the paragraphs before it in the cell. See docs/scoring/present-text.md, Blank fields. Relations M390 to M393 state them.
- A blank-line fill in a gold (three or more underscores between words, `Code Postal _____ Commune :`) is read as absent, as the page's fill is, so a page that leaves the fill out holds the gold and a repeat test counts it. See docs/scoring/chain.md, Underscores and leaders. Relations M394 and M395 state it. Over 48 verdicts of 6 tests with underscores on cached outputs, 7 verdicts of 1 test changed from fail to pass and none the other way.
- Blank-field tests: a table cell that begins with another field's label (past a field number, `9G. MOBILE TELEPHONE NO. (708) 330`) is that field's, not the label's value; a field number alone before the label is no value; a cell to the left of a label is never its value; a label that ends its row of a table of several columns is blank when no value stands directly below it, and the text after the table is not read. See docs/scoring/present-text.md, Blank fields. Relations M396 to M399 state them.
- A slash between two numbers, at least one written with a decimal point or comma, bounds both as a space would: `0.23/0.14` holds `0.23` and `0.14`, for a number test and a `repeat` count alike (a number followed by `/` was dropped as a fraction's numerator, and one after it counted, so `0.23/0.14 and 0.14/0.23` counted each once). A fraction of two integers, a date and a fraction glyph stay one value. Relations M400 and M401 state it; see docs/scoring/present-number.md.
- An opening or closing bracket or quote glued to Khmer, Lao or another unspaced-script word bounds it as in Latin: a gold that starts after the `(` of `(ការ)` or `(ອັງກິດ: Miss Universe 2022)` is found. Relation M402 states it; see docs/scoring/chain.md.
- A page that writes `∫<sub>Ω</sub> f dx` or `∑<sub>i=1</sub><sup>n</sup> a<sub>i</sub>` failed the test `\int_\Omega f\,dx` or `\sum_{i=1}^{n} a_i`, and `⟨u, v⟩` or `⌊x⌋` failed `\langle u, v \rangle` or `\lfloor x \rfloor`: a LaTeX equation with a big operator or a fence command was not one that plain text can write, so only a page's math was searched. Both are now read as the text they are (as `x^2` and `\nabla u(x)` already were), also with a relation, Greek letter or infinity in a script (`∑<sub>i∈I</sub>` is `\sum_{i \in I}`); ⋃ ⋂ ⨁ ... with a script and ∑ ∏ with a relation in the lower limit read as the glyphs of rendered math. Relations M403 to M406 state it; see docs/scoring/present-latex.md.
- An equation in an output's display with other equations beside it did not count as the equation when the statement before it ended in a digit or the one after it began with one (`2y=3` in `x=1 \quad 2y=3`, `x=1` in `x=1 \quad 2y=3`): the neighbour continued the equation. A display is now also read as its top-level pieces, the rows of an `aligned`, `gathered`, `split`, `cases` or array-of-equations environment or of top-level `\\`, and the statements within a row that a `\quad`, `\qquad`, a comma before a space, a semicolon or `\text{ and }` separates; a gold that is one whole piece, or a run of consecutive whole pieces (`f(x)=0, x>0` of `f(x)=0, \quad x>0`), matches. A matrix is no layout of equations, and a gap in a run, a changed piece and a part of a piece still fail. Relations M407 and M408 state it; see docs/scoring/present-latex.md.
- `\underset{b}{a}` read as `a_b`, a subscript, while `{a \atop b}`, `\substack{a\\b}` and `\genfrac{}{}{0pt}{}{a}{b}` read as a stack of `a` over `b`, so the three spellings of one stack failed one another outside an index. `\underset{b}{a}` now reads as that stack, wherever it stands, and its rows still must match (`\underset{2}{k}` is not `{k \atop 1}`, and a stack is not an index or an `\overset`). An operator or a big operator under `\underset` keeps its limit reading. Relations M409 to M411 state it; see docs/scoring/present-latex.md.
- A markdown page that wrote its inline math padded with spaces (`sequence $ {X_i}_{i>n_0} $`) lost the math to the converter: the pairs of `_` inside it became `<em>`, so the equation was not on the page. The converter now also holds every math span the equation reader finds (`$..$` padded or not, `$$..$$`, `\(..\)`, `\[..\]`) as written while it reads the markdown around it; two prices (`$5 and $6`) are not math and convert as before. Relations M416 and M417 state it; see docs/scoring/present-latex.md.
- `\surd` before one symbol or one braced group (`\surd 2`, `\surd{x+1}`) now reads as `\sqrt` of it, and `\overset{\circ}{A}` as the ring `\mathring{A}`; `\surd 2x` is not `\sqrt{2x}`, and `\overset{\circ}{AB}` is not `\mathring{A}B`. Relations M412 to M415 state it; see docs/scoring/present-latex.md.

## [1.11.0] - 2026-12-08

### Score impact

- Up on pages with math. A math span the page reads as plain text (a digit-only `<math>31 + 0</math>`, `\geq 35 + 0`), or two formulas separated by a blank, no longer places a phantom second copy of an anchor on the page: verbatim and region tests no longer fail correct outputs with `copy 1 of 2 ... opened again before an end`, and repeat tests no longer count copies that are not there. In a regrade of saved predictions on article pages with math, several thousand verbatim and repeat verdicts changed from fail to pass; six changed from pass to fail, each a count or region that was wrong before and was hidden by a phantom copy.
- `no_invented_text` changes no existing verdict; no published dataset holds such a test yet.

### Added

- `no_invented_text` (text family): a page's output fails when 40 or more letters in a row are text the page does not hold. The page's text is given as `content` (its full text, in any order) and an optional list `extra` of strings the page prints that `content` lacks (table cells, headings, captions). Blocks and cells may come in any order; a cell of up to 80 letters is held when it occurs in the page's text up to one edit per ten letters; an output with fewer than a quarter of the page's letters fails. It does not see inserted text shorter than about 40 letters, numbers, or copies of the page's own text. See docs/scoring/no_invented_text.md. Relations M350 to M359 state its properties.

### Fixed

- The literal and folded readings of an output are placed on its paired reading by aligning their tokens, not by raw character offsets, which went wrong when a math span was read as plain text or two spans were separated by a blank. New relations M360 (math spans around an answer never turn a pass into a fail) and M361 (a changed or dropped word still fails with math spans present).

## [1.10.11] - 2026-12-08

### Score impact

- Small. A present, order, repeat or table_cell test no longer fails with a scorer error on a page that crosses out a checkbox, an input, an image or a formula (`<s>`, `<strike>` or `<del>` around it); the test is now graded. In a regrade of saved predictions from 37 systems, it affected one system's output only: 10 tests of one forms_filled page, which now pass. No other verdict changes.

### Fixed

- The html reader no longer raises `IndexError: pop from empty list` when struck-through text holds a checkbox, an input, an image or a formula: such an element inside a dropped struck run now opens a markup level, as its end tag closes one. New relation M349 states that a struck run holding one of them is read like any struck run.

## [1.10.10] - 2026-12-07

### Score impact

- None. Only the commercial parser adapters change (what Extend asks for, and the cost each adapter records); no scorer code changed.

### Added

- The commercial parser adapters (Azure, Extend, LlamaParse, Mistral, Reducto) record a dollar cost per page at the vendor's list price (`usd_per_page`, or `usd_per_credit` for the credit-billed ones, which keep recording credits); a contract rate can be set with `--set system.<name>.usd_per_page=...`. Reducto's r-1 states no credits, so it records its parsed pages (`usage.usage_breakdown.parse_pages`) at `usd_per_page` ($0.01, r-1's list price); a legacy job records dollars once `usd_per_credit` is set.

### Fixed

- LlamaParse reads `job.usage.credits` again, up to 5 times within the row's time limit, when the finished job states none: billing can record a job after it completes. If no credits appear, or a read fails, the cost stays unknown and the row still succeeds; credits are never estimated from the tier.
- Extend now asks for figure descriptions (`figures`, on by default), so figure captions reach the html output as image alt text. It can pin its engine version (`engine_version`), and it reads `watermark` blocks as page furniture instead of dropping the page's blocks output.
- LlamaParse no longer raises a TypeError when it costs a job that failed.

## [1.10.9] - 2026-12-07

### Score impact

- None. Only the Granite Docling server changes; no scorer code changed.

### Fixed

- The Granite Docling server (`serve/granite-docling`) no longer crashes when several requests arrive at once: it renders PDF pages one at a time, because pdfium is not thread-safe. Its `start.sh` now watches vLLM as the Chandra OCR server's does: it prints the end of vLLM's log when vLLM exits or stops answering, restarts vLLM up to `MAX_RESTARTS` times, and exits with an error if `server.py` stops. `server.py` runs with Python's fault handler on, so a crash prints a traceback.

## [1.10.8] - 2026-12-07

### Score impact

- None. The window search returns the same windows, with the same costs and cell bounds, in the same order; only the work to find them changes. Graded both ways on 130 pages of 0.3k to 105k characters with dense `present`, `order` and `table_cell` tests (each page as written and with random edits): all 61,560 verdicts and all 1,084,442 window lists are the same.

### Changed

- The window search reads a long cell group (2,000 cells or more) only where a match can be (`chain.search._anchor_slices`): it takes k + 1 runs of plain letters from the gold (anchors), finds where each could match at no cost, and searches only the ranges around those places. An edit budget of k leaves at least one anchor untouched, so no window is lost. A group whose ranges cover more than half of it, or a gold with too few anchors, is searched whole as before; so is a group where two equal windows leave the choice to the order they are found (`_ties`). On 85 of those pages graded at the default settings, grading took 2.7 times less time overall, and 4.4 times less on pages over 20k characters.

## [1.10.7] - 2026-12-07

### Score impact

- No scorer code changed, so every 1.10.6 score stands.

### Changed

- The scoring reference is restructured for readers. Each test type's page opens with a plain-English summary
  (one passing and one failing example, and what is free, what costs an edit and what always fails) and ends with a
  table of the reasons its tests give, each linked to its rule. Contributor pages (`style.md`, `internals.md`,
  `design-deltas.md`, `building-tests.md`) moved to `docs/contributors/`.
- The counts the docs quote are generated from the dataset by `scripts/doc_counts.py` into `docs/counts.json` and the
  pages' `count` markers, and a test fails when they drift. This corrected the HTML test count in `docs/design.md`
  (13,885, not 13,901).

### Added

- Granite Docling V2 2B (`granite-docling`, `ibm-granite/granite-docling-v2-2b`, Apache-2.0), run as its model card runs it: vLLM with the card's server command, the `<doclang>` prompt at temperature 0.0, and docling-core's own DocLang deserializer and HTML export for the reply. Its blocks are the document items' boxes. `providers/serve/granite-docling` builds the image (a vLLM nightly pinned by commit, CUDA 13 with `cuda-compat-13-0` for hosts whose driver supports CUDA 12 only). An empty reply is a blank page.

### Fixed

- Chandra-OCR 2's server runs on vLLM 0.33.0 (image pinned by digest), and supervises it as Surya-OCR 2's does. On B200 GPUs the older vLLM degenerated after a few hundred pages: every reply became `!!!!...` up to `max_tokens`, and each page was retried seven times. `server.py` now counts pages whose kept reply is one repeated character (over 90% of at least 200 characters); after three in a row (`OPB_DEGENERATE_PAGES`) `/health` answers 503 and `start.sh` restarts vLLM. Such a page is still returned and read as before, and its saved answer carries `"degenerate": true`; scoring is unchanged. `--max_num_batched_tokens` is now spelled `--max-num-batched-tokens`; the other flags are unchanged and were not run against 0.33.0 here.
- Surya-OCR 2's server supervises vLLM. When vLLM exits, or `/v1/models` fails three times in a row, the end of its log is echoed to the container log (prefixed `[vllm]`) and vLLM starts again; after five restarts the script stops `server.py` and exits 1. A crashed vLLM no longer leaves a server answering HTTP 500 for the rest of a run.

## [1.10.6] - 2026-12-06

### Score impact

- No scorer code changed. Systems whose adapters failed empty replies gain the tests of blank pages they answered with nothing (read again from saved answers); every other 1.10.5 score stands.

### Added

- PaddleOCR-VL-1.8 (`served.weights: PaddlePaddle/PaddleOCR-VL-1.8`): PaddleOCR's pipeline v1.8 (paddleocr 3.8.0, layout PP-DocLayoutV4, layout deformation correction on, as the vendor's page-level benchmarks run it), served from the same image as 1.6 (`WEIGHTS` picks the checkpoint). PaddleOCR-VL-1.6 stays the default and its requests are unchanged.

### Fixed

- PP-StructureV3 serves on a B200: the GPU build of paddlepaddle 3.2.2 comes from PaddlePaddle's CUDA 12.9 index (Blackwell kernels); the image installs it when the build host has a GPU (`PADDLE=auto`, or `gpu`/`cpu`). On a GPU, `start.sh` runs several servers (`WORKERS`, default 6) behind a small balancer on one port, opens the port once every server is ready, and restarts a server after about `MAX_REQUESTS` pages or a CUDA or out-of-memory error, so one server's failure no longer fails the rest of a run.
- Unlimited-OCR 2's server loads the tokenizer as the plain fast tokenizer its `tokenizer.json` describes. The weights name `LlamaTokenizerFast`, whose decoder transformers 5 rebuilds, so replies came back as raw byte-level tokens (`Ġ` for a space, `Ċ` for a newline) and scored near 0.
- A reply from an OpenAI-compatible endpoint whose body isn't JSON (cut off in transit) fails that page as unreachable, so a later run with `retry_failed` asks it again; before, it stopped the whole run.
- An empty reply is a blank page, a valid answer (`""` for html, no blocks), for LightOnOCR, Infinity-Parser2, dots.mocr, Nanonets-OCR, Unlimited-OCR, Unlimited-OCR 2, OCRia-1 and Xiaomi-OCR, as it already was for the models asked through an API. Before, these adapters (and Xiaomi-OCR's server) failed the page, so a model that correctly returned nothing for a blank page lost that page's tests. Saved answers are read again with no new call; Xiaomi-OCR's blank pages need asking again, as its server kept no answer.
- Nemotron 3.5 Parse: an empty full-page reply that finished is a blank page. NVIDIA's client raises the same error for an empty reply as for one cut at its token limit or a failed request; those stay failures.
- Infinity-Parser2-Pro is split over as many GPUs as the server sees, so it runs on one GPU large enough for its weights (a B200) as well as on two 80 GB GPUs.
- OCRia-1's server starts the model card's layout box server beside vLLM, so the `layout` option (the grounded row) works from the same container; `BOXES=0` serves vLLM alone.
- HunyuanOCR's image pins `nvidia-cutlass-dsl` 4.4.2, the release its vLLM 0.18.1 was built against (later releases dropped `cute.core.ThrMma`), and puts its venv on `PATH` so vLLM's kernel builds find `ninja`.
- GLM-OCR's SDK environment pins torch 2.10.0 and torchvision 0.25.0, the last builds for CUDA 12; newer torch wheels need a CUDA 13 driver.

### Changed

- docs/scoring/README.md says how the scorer and the leaderboard treat a system with no layout output: the scorer gives it 0 on layout, and the leaderboard shows it without a headline.

## [1.10.5] - 2026-12-06

### Score impact

- No verdict changes; this is a harness option. No scorer code changed, so every 1.10.4 score stands.

### Added

- OpenDataLoader's hybrid mode: `hybrid: off | auto | full` (default `off`, which leaves the `opendataloader` row as it was) sends pages to the vendor's CPU Docling backend. `full`, its most accurate and slowest setting, is the `opendataloader-hybrid` row. `base_url` names the backend; `providers/serve/opendataloader-hybrid` runs it; the `opendataloader-hybrid` extra installs it without Docker.

## [1.10.4] - 2026-12-04

### Score impact

- No verdict changes: no published test uses `figure_text`.

### Fixed

- The loader accepts `exact_case: true` on a `figure_text` test's content, as on a `present` test's. 1.10.3 compared it but refused it when a test loaded.

## [1.10.3] - 2026-12-04

### Score impact

- No verdict changes: no published test is a `figure_text` test, and no published `format` test has a span of footnote symbols. Every 1.10.2 score stands and is comparable with 1.10.3.

### Changed

- `figure_text` takes every content that `present` takes: a text with `exact_case` (compared with its case, as `present` does), a number, and latex (`{"latex": ...}`, read as `present` reads it). It is built and checked by `present`'s own code, and runs `present`'s search on the page with image alt text read as text, so a LaTeX equation or a cased text written in an image's alt counts as it does on the page. It still has no `absent` or `blank_after`.
- A `format` test may have a span made only of footnote symbols (`*`, `†`, `‡`, `§`, `¶`) when its context has a letter or digit, so a footnote mark can be tested. The mark is read on the symbols themselves: a raised symbol (`<sup>`, a script style, or TeX `^{\dagger}`) carries `sup` and one written inline does not, for a positive and an absent test alike. TeX `\dagger`, `\ddagger`, `\S` and `\P` are read as the symbols in a script, as `\ast` already was. Any other span with no letter or digit is still refused.

## [1.10.2] - 2026-12-04

### Score impact

- No verdict changes on published tests: no published test is a `format` test for the new `code` mark, a `list_markers` test or a code test, and the other `format` tests read the same marks as before. Every 1.10.1 score stands and is comparable with 1.10.2. Markdown conversion is unchanged.

### Added

- A new family, `figure` (figure transcription), reported beside the headline like `format` and never inside it (`vocab.AUXILIARY_FAMILIES`), with two test types, both reading `html`: `figure_text`, text printed inside a figure, found as `present` finds it but with image alt text read as text (an `<img alt>` or a markdown image), so it passes whether the system wrote the text as alt text or as page text; and `min_alt_images`, at least N images carry alt text that is not blank. No other test reads alt text, and no published test uses the new types, so no verdict changes.

### Changed

- `format` reads code as a mark, `code`: every letter or digit inside `<pre>` or `<code>` (a markdown fence is one) carries it. A span is the whole block, so a test on one line from the middle of a block fails when its neighboring lines are code too; white space and indentation are folded. A page's code is evidence only for a negative test of `code`, so no negative test of another mark changes.
- `list_markers` reads a newline inside a block as the end of a line when a written marker or a bullet follows it. A numbered list written in markdown (one paragraph with a newline between the items) now passes, as the same list in an `<ol>` or one paragraph per item does; bullets still fail.

### Removed

- The `code_block` test type, which no published test used. Its job is the `format` mark `code`.

## [1.10.1] - 2026-12-04

### Score impact

- No verdict changes: new tags only.

### Added

- Three tags: `century` (computed; `c15` to `c21`, the century of the document's date) and `geo` (computed; an upper-case ISO 3166-1 alpha-2 country code), both with their format checked when a test loads, and the yes/no tag `typo` (a misspelling printed in the source).

## [1.10.0] - 2026-12-04

### Score impact

- The release scorer is one scorer, with no settings to choose. Not comparable with 1.9.0: verdicts move both ways, mostly from pass to fail. Regraded on the saved public predictions of the 27 published systems with dataset snapshot 1045c42, tag v1.9.0 against this release: 5,383 of 439,776 verdicts change (1.22%), 3,978 pass to fail and 1,405 fail to pass, in 1,759 of the 16,288 tests.
- By test type (pass to fail / fail to pass): `present` 2,377 / 582, `order` 976 / 257, `table_cell` 624 / 563, `repeat` 1 / 3; `layout_kind` unchanged.
- Per system: headline -1.43 to +0.53 points (median -0.35), text -2.87 to -0.24 points (median -0.92), tables -2.40 to +2.15 points (median -0.06), layout unchanged. Largest moves: glm-ocr (headline -1.43, text -1.88, tables -2.40); mineru2.5-pro (headline -1.04, text -2.87, tables -0.24); unlimited-ocr (headline -0.81, text -1.94, tables -0.50); reducto (headline -0.79, text -1.14, tables -1.23). Among the 27 systems, 10 change rank, none by more than 2 places.
- Leaderboard: the README results are not regraded in this release; they stay on 1.8.0.
- Check of the method: the same regrade of tag v1.8.0 against v1.9.0 reproduces the 1.9.0 entry (2,000 verdicts; 1,163 pass to fail and 837 fail to pass, in 499 tests).
- Known deviations left for a later release: a binary minus after a number (`5 - 0`) and a glued Number before a math span with a minus (`5\[-0\]`, `5$-0$`) keep their 1.9.0 reading; the tests that state the intended reading are expected failures.
- Audit fixes made after the first regrade (included in the numbers above): a raised digit after an en dash, em dash or other non-ASCII dash is a sign, not an operator; a swap of two letters inside a glued word costs one edit; a comma between two numbers in a math bracket splits the list; a space beside punctuation at a cell seam is free; `$x^2$` read as the letter and its raised digit (gold `x2` finds it).
- The lines below are each change's own description, kept as written; they do not add up to the totals above.

- A raised digit of TeX (`$^{0}$`) inside a run of digits after a letter run and a hyphen no longer raises a `ValueError`: a superscript digit glyph is its own cell, so `Centre - KK0000` is found in `Centre - KK$^{0}$000` and the page is scored.
- `number_in_qty`: a gold number grouped by blanks or by dots and a comma (`12 345`, `1.234,5`) is found before a currency sign or code written after it (`12 345 €`, `12 345 USD`, `10 000€`, `1.234,5 USD`), as it was before a unit, `%` or a leading currency; the last group is matched whole (`12 3456 €` is another number). Verdicts move from fail to pass.
- Unit exponents: a signed exponent after two one-letter units joined by a blank (`g L−1`, `W m−2`, `m s−2`, `L h−1`, `5 g L−1`) is the exponent the page writes raised (`<sup>−1</sup>`, `<sup>-1</sup>`, `⁻¹`), as `mol L−1` already was: the gold read the sign of such a pair as a code's (`W K-1`) and the page as an exponent's, so the two disagreed; where one side reads the digits that way the other reads its sign and digits the same way. Another digit is another exponent. A chain with a further exponent (`M−1 s−1`, `J mol−1 K−1` against raised exponents) is not covered.
- Unit exponent chains: a chain of units each with a signed exponent (`M−1 s−1`, `J mol−1 K−1`, `μmol m−2 s−1`, `mol L−1 s−1`, `M−1 cm−1`, `kg m−1 s−1`, `5 mg L−1 h−1`, glued `M−1s−1`) is read alike plain, raised (`<sup>−1</sup>`, `<sup>-1</sup>`, `⁻¹`, `$^{-1}$`) and in any mix, and a blank a math span puts beside a raised exponent (`M $^{-1}$ s`) is free; a changed digit, a lost sign or a dropped unit still fails, and a plain or `<sup>` chain keeps its blanks.
- A blank after a colon between two numbers: `48: 105-9.` and `48:105-9.`, `1: 2` and `1:2` pass each other in every claim and a table cell, as a blank after a semicolon does; a changed digit still fails and a comma's blank stays exact. A time (an hour and exactly two digits of minutes, `12:30`, `12:30:45`) is one quantity and keeps its verdict: `12: 30` is not `12:30`. Verdicts move from fail to pass.
- Chillu and Indic joiners: in Indic scripts (Malayalam above all) the atomic chillu letters (U+0D7A to U+0D7F, U+0D54 to U+0D56) and their legacy sequences (consonant + virama + ZWJ) are the same text, and a ZWJ or ZWNJ beside an Indic letter is dropped, on both sides, so an output that differs from the gold only by them passes; a different chillu or a missing virama still fails. A ZWNJ in other scripts (Persian, Arabic) is still dropped, as before. Verdicts move from fail to pass for Malayalam only.
- A unit chain under `exact_case`: the unit-chain reading lowercased the units of a raised chain that has no plain letters, at every point, so under `exact_case` a page with `5 s·m²·mol⁻¹` was found for the gold `5 S·m²·mol⁻¹` (siemens read as seconds). Under `exact_case` every unit keeps its case, plain or raised; without `exact_case`, a raised chain of units after a number with no plain letter keeps its units' case too (`5 S·m²·mol⁻¹` is not `5 s·m²·mol⁻¹`, as `5 mg` is not `5 Mg`). Verdicts move from pass to fail.
- A product of units in TeX text groups: the blanks inside `\text{ kJ}` and around `\cdot` in math (`$3 \text{ kJ} \cdot \text{mol}$`, `$-252.79 \text{ kJ} \cdot \text{mol}^{-1}$`) are no text, so the span reads `kJ·mol` as `\mathrm{kJ} \cdot \mathrm{mol}` does and matches a gold `3 kJ·mol`; another unit, exponent or number still fails. Verdicts move from fail to pass.
- One tilde: `~`, `∼` (U+223C, what `\sim` reads as), `～` (U+FF5E) and `\sim` are the same symbol on both sides (`at ~ 1 bar` against `at ∼ 1 bar` or `at $\sim 1$ bar`); a hyphen or `≈` still fails. Verdicts move from fail to pass.
- A lowered digit after a closing bracket: a gold `Mg(OH)₂ x` is found in `Mg(OH)2 x` as `pH₂` is in `pH2`, in every claim and a table cell; another digit still fails. Verdicts move from fail to pass.
- Dots before a number: a run of three dots or an ellipsis glued before a number (`...2 000`, a filled-in form line) is layout and a word edge, not the leading point of a decimal (`.2`), so the number is found; a run of one or two dots and letters glued to the text are unchanged; verdicts move from fail to pass.
- A footnote mark written as raised TeX (`cancer$^{\S}$`, `$^{\P}$`; `\dagger`, `\ddagger`, `\ast` already) is the raised mark and equals the gold's plain mark, as `<sup>§</sup>` does: `\S` and `\P` now read as `§` and `¶`; verdicts move from fail to pass.
- `table_cell` reads a math span of a cell as it renders, and a block element of a cell makes a line (owner-approved): `$Y = 0.26x + 84.30$` is `Y = 0.26x + 84.30`, and `$$9 0 . 8 \pm 2 . 0$$` is `90.8 ± 2.0` (the blanks of a math span do not render); a different digit, or a plain cell with another digit, still fails. A `<li>`, `<p>` or `<div>` in a cell splits it into lines as `<br>` does, for the cell and for a neighbor, so a gold that is one line of `<ul><li>..</li><li>..</li></ul>` passes; verdicts move from fail to pass only.
- Readings that contradicted the scoring pages, now as they say (verdicts move from fail to pass): a gold that writes a comma between numbers with a blank on each side (`878519 , 878520`) meets the separator written with any blank beside it; a colon, a degree sign written `^\circ` before a number, and a range inside `\text{}` read in a math span as they do in plain text (`1:22`, `09° 15`, `x 12-34`); a source line break matches the gold's blank between a number and its unit (`50\nW/kg`; a `<br>` stays a break); a listed unit's negative exponent in math is the exponent the text writes (`24 $h^{-1}$`, `$kg^{-1}$` for `24 h−1`, `kg−1`); the delimiters `\( \)` of a math span are no TeX command, so a number inside them is found as it is inside `$ $`. Left as they were, the pages say fail: a date or code with its hyphen written as a space (`03-10-017`, `pain-0/10`: a date is one protected quantity, a digit string after a code's hyphen is no fraction) and a slash written as a space (`fittings/devices`, a blank for a character that is no intra-word hyphen costs two).
- Number notation, spacing only: the blanks around `±` between numbers (`2.14 ±0.14`, `2.14± 0.14`, `2.14 ± 0.14`), a blank on both sides of a range dash between numbers (`36 – 50` is `36-50`), a blank after a `;` between numbers and a blank before a `(` after a number (`(3828; 10778)`, `37 (30; 44)`) are free both ways, for `present` and `table_cell`; digits, signs, values, one-sided dash blanks, a comma's blank and a digit group's blank (`1 000`) are unchanged; verdicts move from fail to pass.
- `present`, `order`, `repeat`, `table_cell` cell text and the other text claims: a cell boundary or a block break between a currency sign and its number is the gold's blank, as a break between two numbers is (`$ 422,091` over `<td>$</td><td>422,091</td>` and `<p>$</p><p>422,091</p>`; a repeat of `$ 422,091 $ 413,590 $ 429,180 $ 406,998` now counts its copies in a row of split cells); a gold with no blank there (`$422,091`), another number, another currency sign and a `<br>` between them still fail; verdicts move from fail to pass.
- `table_cell`: a line of a multi-line cell that spans k > 1 columns is under one column only when the cell has exactly k lines (line i under column i); with any other number of lines it is under the headings that cover the whole span and under no single spanned column, so `13.9<br>1<br>< 0.001` in a `colspan=4` cell no longer passes under `Analysis > chi2` or `Analysis > P-value`; single-column multi-line cells, a whole colspan cell's text and a heading that covers the whole span are unchanged; verdicts move from pass to fail.
- Every claim, `table_cell` cell text and its locators: a run of three or more dots, or `…`, with or without blanks between, between two words is layout where the gold has a blank, as a trailing leader already was (`Excellent Line Regulation Typ. 0.02%/V` over `Excellent Line Regulation ..... Typ. 0.02%/V`); one or two dots, a gold with no blank (`ab` for `a.....b`), another character and a run before a number (`Revenue ...5`) are unchanged. Two earlier pins changed with it (`Hettinger Smith` over `Hettinger... Smith` cost 3, `a b c` over `a .... b c` failed); verdicts move from fail to pass.
- `present`, `order` and the other text claims: a paragraph, list item or other block break between two numbers is the blank the gold writes there, as a `<br>` and a source newline already were (`AB 12 14 CD` over `<p>AB 12</p><p>14 CD</p>`, `EC-87/NAT.12 14 March 2018` over three paragraphs); a gold with no blank between its digits (`1214`), a changed digit and a break before a unit (`10 kg` over `10</p><p>kg`) still fail; verdicts move from fail to pass.
- `present`, `order` and every claim that finds text: an inner hyphen of the output is a word edge only when the part on each side of it begins with an upper-case letter, or the part before it is one upper-case letter or an all-caps run: `Surgeon was killed` is found in `Art-Surgeon was killed`, `Direktur Politeknik` in `U-Direktur Politeknik`, `Report` in `ABC-Report`. A lower-case compound (`non-toxic`, `un-likely`, `foo-Bar`) and a line-end wrap (`peace- makers`, `non-` and `toxic` on two lines) stay joined, so `toxic here` is not found in `it is non-toxic here`; the match is still a whole word on its other side (`Art-Surgeons`, `xArt-Surgeon`), a hyphen inside the gold text is unchanged, and a colon was always an edge; verdicts move from fail to pass for the capitalized forms only.
- `present`, `order`, `repeat` and `table_cell`: a raised run (`<sup>`) is free to leave out only when it is at most three characters (a footnote or affiliation mark), or one word of at most twelve characters directly after a struck run (`this <del>little</del><sup>tiny</sup> entry` for `this little entry`, an interlined correction); any other raised run is page text, so `Smith and Jones` is no longer found in `Smith <sup>wrong text</sup> and Jones`, nor `apples on the ninth of` in `apples on the <sup>Dr Ju</sup> ninth of`; verdicts move from pass to fail. `tests/marks/test_sup_letters_free.py` changed with it: `D.J.u` and `Dr Ju` are no longer free.
- `present`, `order`, `repeat`, `absent` and `table_cell`: the page read without its struck-through text (`<s>`, `<strike>`, `<del>`, a strike overlay) drops a struck run only when it is at most two words and 20 characters, in the reader, `chain.unstruck` and the `table_cell` page alike; a longer struck run stays text, so `Smith and Jones` is no longer found in `Smith <del>wrong text that is long here</del> and Jones`; a run is the struck elements, or struck letters, that touch; a struck word or two is dropped as before; verdicts move from pass to fail.
- `repeat` and `absent`: every claim reads the page alike. `repeat` counts the places `present` finds on the page as it is, a window written only in struck text not counting (unless the whole page is struck), so `this little entry` is counted on `this <del>little</del><sup>tiny</sup> entry`; `absent` is the exact negation of `present`, so a struck copy the page prints is found (it was not); the test suite checks that present, repeat, order, absent, number and table_cell agree over every optional reading.
- Plain text written as inline LaTeX: the text a math span renders is the page's text for every claim that finds text, as `table_cell` already read a cell. `($ n=15 $)` meets a gold `(n = 15)`, `$ <0.40 to \\ge0.30 g/L $` meets `<0.40 to ≥0.30 g/L` and `15$ ^{th} $` meets `15th`, in `present`, `order`, `repeat` and `table_cell`; the blanks the author wrote in the span count as written, and a span padded inside its dollars whose body is a formula (a relation or a sum of numbers: `$ n=15 $`) is read as math, where two prices (`$ 5 - 3 $`) stay text. A wrong digit or letter inside the math still fails, a math exponent the gold does not write is exact, and a gold that is itself math keeps its reading (docs/scoring/present-latex.md); verdicts move from fail to pass.
- `table_cell` and every claim: plain text written as inline LaTeX, padded inside its dollars (`$ Total $`, `$ kg $`) or in `\(..\)`, is read as its text in a cell as `present` reads it; a padded span (`$ x $`, `$ x$`, `$x $`) around one number or one value (`.77`, `5 kg`, `1 000`, `5%`, `-0.5`) is math, as it renders, while two prices (`$ 5 - 3 $`) and a number a price follows stay text.
- Every claim and `table_cell`: a gold that writes a run of three or more dots itself (`x... a b`, `etc....`) meets the page's run of dots as written, and the page's interior leader is still the gold's blank (`x... a ... b`); a wrong word still fails.
- `table_cell`: a hyphen that ends a source line of a cell (`<td>Me-\net</td>`) joins its word as it does in the text, whatever its parts (`Meet` for `Me-` and `et`), where the cell read the raw newline as a blank; another letter still fails.
- Every claim and `table_cell`: the closing `$` of a math span is never a currency sign before digits: `$FL$160`, `$AB$160` and `$ TNFSF $10` are `FL160`, `AB160` and `TNFSF10`, as `$TNFSF$10` was; a padded name in capitals is a variable as `$ FeS $` is; prices (`US$5`, `$5 $6`) stay prices.
- Every claim and `table_cell`: a raised run of letters glued to a word before a closing curly or angle quote (`“Appearance<sup>a</sup>”`) is a free footnote mark, as it is before `)` or a straight quote; the fold of the quote no longer reads the raised letters into the word.
- Every claim and `table_cell`: an interlined correction (`<del>x</del><sup>ab</sup> −1.61`) is free before a signed number: a raised or lowered word is a mark, never the unit that binds the blank before a sign (`ab` is a unit); `repeat` counts the Mark `[25]` once beside such a run, and a raised letter run glued after a quote (`”<sup>a</sup>a`) is a free mark in a cell as in `present`; a different number still fails.
- Enclosed numerals: `⑪` is `11` and `③` is `3`, in the gold and in the output, for every claim and for `table_cell`: the circled, negative-circled, double-circled and dingbat forms (U+2460 to U+2473, U+24EA to U+24FF, U+2776 to U+2793, U+3251 to U+325F, U+32B1 to U+32BF) read as their plain number with a blank on each side (`Page⑪` is `Page 11`); the parenthesized and full-stop forms fold as NFKC folds them, to what they print (`⑴` is `(1)`, `⒈` is `1.`, so the bare `1` costs the brackets); a different number and a glued digit (`A①` against `A1`) still fail, and other enclosed alphanumerics (`Ⓐ`) keep their glyph. Verdicts move from fail to pass.
- `present`, `order`, `repeat` and the other text claims: a block break after a list comma, semicolon or colon between two numbers is the gold's blank, as a `<br>` already was (`1, 2`, `1; 2`, `1: 2`, `1.5, 2.5` over `<p>1,</p><p>2</p>`); a gold with no blank after its comma or colon (`1,2`) and a changed digit still fail; verdicts move from fail to pass.
- `present`, `order`, `repeat`, `table_cell` and the other text claims: a `<br>`, a paragraph, a div or a list item between a sign and its number is the blank the gold writes there (`− 0.687` over `−<br>0.687` and `<p>−</p><p>0.687</p>`, `+ 5`, and in a table cell `- 5` and `– 0.40`); the blank of a sign still costs one, so the gold `−0.687` fails against the split at budget 0; verdicts move from fail to pass.
- `table_cell` relation texts: a raised digit glued to a word of the output's heading, row group or neighbor is the gold's plain digit there (`Alleles (bp) 1` over `Alleles (bp)<sup>1</sup>`, `Bi et al. 16` over `Bi et al.<sup>16</sup>`; after a blank it already was), another digit still fails and a gold without the mark is free of it; a run of three or more dots or `…` ending the output's relation text is layout and free (`Hettinger` over `Hettinger...`), one or two dots still cost an edit; a raised run of digits now equals the gold's digits cell by cell in `present` too (`Name 12` over `Name <sup>12</sup>`); verdicts move from fail to pass.
- `present` and `table_cell`: the law of a raised digit for the gold's plain digit holds after a standalone word too: gold `Name 1` meets `Name <sup>1</sup>`, `Name $^{1}$` and `Name ¹`; another digit, a digit of a longer number (`Name 12`), and a changed digit still fail, and a mark the gold does not write stays free; verdicts move from fail to pass (extended).
- `present`: a run of two glued units, each with its negative exponent, written in math (`$M^{-1}s^{-1}$`, `M$^{-1}$s$^{-1}$`, `$k_{on} (M^{-1}s^{-1})$`) is the text run `M−1s−1`, as a single exponent already was; the run with another digit, or with only the first unit, still fails; verdicts move from fail to pass.
- `present`: when the gold writes a plain digit by itself (`a. 2 Au`, `1 Surat reꞌ ia`, `iMyc-2`), the output's raised digit in that place (`<sup>2</sup>`, `$^{2}$`, `\( ^{2} \)`, `²`) is that digit, no longer a footnote mark deleted as free; a raised digit that differs from the gold's still fails, and a footnote mark the gold does not write stays free; verdicts move from fail to pass.
- `present`: a number claim, or a text that is just a bare number, is found in the number part of a quantity that carries a currency sign or code, a percent sign or a unit (`677` in `$677`, `150` in `USD 150 billion`, `12` in `12 kg`, `0.178` in `1.72 ± 0.178 mg/mL`); it is still never found inside a longer number (`6770`, `677.5`, `1,150`, `12.5 kg`), another number, a signed number or a word, a gold that carries a sign, currency sign, percent sign or unit is read whole, and the law is the chain's, so `order`, `repeat` and the other tests that find text read it the same way; verdicts move from fail to pass (rule `number_in_qty`).
- `table_cell` relations are locators: the text of `headings`, `section`, `row_groups`, `top_heading`, `left_heading`, `right_heading` and the neighbors `up`, `down`, `left`, `right` is read with blanks free both ways (a header written `Sample sizeb` for `Sample size b`), except between two digits (`10 20` is not `1020`); the cell itself, letters, digits, signs, units and marks, and `{"empty"}` / `{"end"}` sides are unchanged; verdicts move from fail to pass.
- `present` with a latex arg: plain-text Unicode math (√ ∛ ∑ ∏ ∫ and Unicode super and subscripts) is read as the math it writes, and a stacked fraction equals its slash form (`\frac{a}{b}` is `a/b`, `\frac{a+b}{c}` is `(a+b)/c`, never `a+b/c`); the case `tex-fraction-text` now passes; verdicts move both ways.
- Quantity and number reading: one spec-driven reading of quantities, numbers, signs, exponents and math spans (the rules `quantity_spec`, `digit_exact`, `space_charged`, `math_spans`, `sup_exponent` and the rules they carry).
- Space charge at letter seams (rule `space_charged_words`, defined with `space_charged` in docs/scoring/chain.md): a space costs one edit only at a seam of two letters or digits (`Total Due` is not `TotalDue`); a space beside punctuation, a bracket or a symbol (`M (SD)` and `M(SD)`, `8.8 ± 9.7`) is free both ways at every point; verdicts move both ways.
- Glued words, spaced suffixes and unit exponents (below): a match may begin or end at the seam of two glued non-Latin words in the output (never inside Latin camel case or a letter-and-digit identifier); `2100 万` and `2100万` are one quantity; the dash of `kg{-1}` is a symbol as in `kg-1` and the exponent keeps its sign (`kg{-1}` is never `kg{1}`), and a unit after an exponent is its own word (`M<sup>-1</sup>s`); a space between a CJK character and a Latin letter or digit is free from Cased on.
- Comb fields (one box per character on a form): a blank comb after a `blank_after` label (runs of `|`, the empty box glyphs, `[ ]` pairs, dashes, spaces, empty cells, in any mix) counts as nothing, and a filled comb of three or more single capital letters or digits separated by single spaces or `|` is read as its characters joined (reader rule `comb_runs`), in the gold and in the page, for every text test (`1 8 5 0 5` equals `18505`; groups of two or more characters such as `1 132 650` and `10 000` are unchanged); a printed separator between digit pieces (`/ - . ,`) takes the spaces round it (`12 / 03 / 1980` is `12/03/1980`, `35 , 000` is `35,000`); a blank field is one with no letter, no digit and no checked box after its printed mask, so printed punctuation and currency (`, € $ % / : - . ( )`, a lone dash) no longer fill it; verdicts move both ways.
- Declared gaps (below): a leading-dot decimal is one quantity (a budget cannot drop its point); a `$..$` span is one math token; a blank field's label outside a table is judged by its region on the chain.
- The claim contract (below): an `order` test is matched on the chain (verdicts move both ways; a swap of two letters costs one edit, a changed number fails at any budget, `[copy]` marks a pass by a later copy); `verbatim` reads its closed region on the chain (case kept, numbers atomic, a missing end fails); `layout_absent` reads the label order (no published test forbids `text`).
- Normalizer chain and distance (below): a `present` text test is matched on the chain by one OSA distance in place of the old fold, squeeze retries and number guard; verdicts can move both ways, per rule (`word_edges`, `space_one_sided`, `osa`, `qty_atomic`, `marks_free`, `wrap_free`, `break_free`, `cell_windows`, `text_fold`).
- Reader rules (below): a page's hidden text and its images' alt text stop counting as text (`visibility`, `alt_text_out`): verdicts can move from pass to fail (a string written only in hidden markup or alt text) and from fail to pass (a negative test of text the page never shows).
- Checkbox rules: a box's state is indivisible in every text test (`present`, `absent`, `order`, `repeat`, `table_cell`, `verbatim`): a flipped, missing or added box fails whatever `max_diffs`, never one edit (gold `Yes ☒ No ☐` at `max_diffs` 1 no longer passes `Yes ☐ No ☐`); verdicts move mostly from pass to fail, and from fail to pass where the lists below were short.
- Checkbox forms: the checked glyphs ✓ ✔ ✗ ✘ ✕ ✖ ☓ ❌ ✅ 🗹 ☑ ☒ ■ ◼ ⬛ ▣ ● ◉, `[x] [X] [v] [V] [*] [ x ]` and a bracketed glyph, `\boxtimes`, `\blacksquare`, `\boxed{\times}`, checked inputs and `role=checkbox|radio` with `aria-checked=true`, and the Wingdings private-use characters; the unchecked ☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯, `[ ] [] [_]`, `\square`, `\Box`, unchecked inputs and `aria-checked=false`; the variation selectors U+FE0E and U+FE0F are dropped (`✔️` is `✔`).
- Not a box: a ■ ◼ ● that opens a line with text and no other box on the line is a bullet (a gold `■ Optional filters` meets `• `, `- `, `* `, `▪ ` or none); `a[x]`, `f[X]` and `a = []` are code; a `×` between operands and an `x` in a word stay as written.
- A lone `X` or `×` reads as a checked box only where the gold has a box at that place (a reading the gold guides). A tick (✓ ✔ ✅) and a cross (✗ ✘ ✕ ✖ ☓ ❌) each equal the neutral checked box (☒ ☑ ■ `[x]`), and not each other (non-transitive, as the raised/lowered rule is).
- A bracketed raised footnote or call mark after a space (`pas <sup>(2)</sup>`) reads as the inline form (`pas<sup>(2)</sup>`): a gold `(2)` finds it.
- `format` test: a raised or lowered character is one form however it is written (glyph = `<sup>`/`<sub>` = math script). A Unicode superscript or subscript glyph (`x²`, `H₂O`) carries the `sup` or `sub` mark as the element does, its digit compared as its base character, and a `<math>` element holding a script does too; an `absent` test fails on any of them. Mixed forms in one span are all marked. `fm-unicode-sup` is now a pass; docs/scoring/format.md.
- `format` test, styled letters (one form): Mathematical Alphanumeric bold and italic letters (`𝐭𝐨𝐭𝐚𝐥`, `𝑡𝑜𝑡𝑎𝑙`) are bold and italic, read as the base letters; in maths `\mathbf`, `\textbf`, `\boldsymbol` are bold, `\mathit`, `\textit`, `\emph` italic, `\underline` underline, `\sout`, `\st` strikethrough; a combining stroke (U+0335, U+0336) or low line (U+0332) after a letter is strikethrough or underline on it. `fm-math-bold-letters` and `fm-latex-not-bold` (now `fm-latex-bold`) are passes; docs/scoring/format.md.
- Combining overlays in every text test: a combining stroke (U+0335, U+0336) or low line (U+0332) is dropped by the reader and the fold, so `the t̶o̶t̶a̶l̶ due` is `the total due` (it was not found before); `text-overlay-*` in docs/scoring/present-text.md.
- Greek look-alikes in Latin words: inside a word whose letters are at least half ASCII Latin, a Greek κ ο ν ρ ι or capital Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ reads as that Latin letter (`NFκB` is `NFkB`); an all-Greek word, a Greek word with a stray Latin letter (`Qιοικητικού`), Cyrillic and accented Greek letters are unchanged.
- A lowered or raised digit after a hyphen, slash, point, comma, colon, semicolon or underscore is the plain digit at Cased and Words, as after a letter: gold `iMyc-2` now passes `iMyc-₂`, `iMyc-<sub>2</sub>`, `iMyc-$_2$` and `iMyc-²` in `present` and `table_cell`, and the glyph form of the gold reads the same; a raised exponent's sign (`x⁻²`), a changed digit and the Text point are unchanged; verdicts move from fail to pass.
- The Arabic tatweel (U+0640) is removed by the fold, so a stretched word is the plain word.
- Inline footnote symbols: one to three of `† ‡ * § ¶` glued to the end of a word or number on a page are a footnote mark, free from Cased on like a raised one (`Total†` finds `Total`); `5*3`, a symbol standing alone or opening a list item stay text, and at Text it is kept. A markdown `**Total** Due` printed in html now finds `Total Due` (its closing stars are a mark). Where marks are compared (a `verbatim` region) such a symbol reads glued, as the gold writes it, so a region holding `248.0*` equals `248.0*`; a raised `<sup>*</sup>` keeps its own blank. A bullet that opens a `verbatim` region or a line in it is the list's mark whether spaced or glued (`•Measurement`, `■Measurement`), on either side, as a spaced one already was. A raised number split by a space (`1 0²` for `10²`, `1 0⁻²`) fails as `1 0` does for `10`: the blank between its digits is exact at Cased and Words too, where the raised digits are read as plain ones. A lowercase ISO code whose letters run on past a line-end hyphen (`1 cop-` then `aa`) is part of a word, not a currency: the gold `1 cop-aa` is found.
- Inside a number `’` (U+2019) and `'` are the same grouping separator (`CHF 1'250.00` is `CHF 1’250.00`); a space grouping still differs.

### Changed

- `table_shape` is split into three test types of one concern each, in the tables family, reading `html`: `max_tables` (settings `{max_tables}`), `empty_cell_ratio` (settings `{max_empty_cell_ratio}`) and `no_block_in_cell` (no settings). Each keeps the check of its setting unchanged and reports its own failure reason; all three stay negative tests (an empty output fails unless the page holds a `page_near_empty` test). `table_shape` is removed; no published gold used it. Docs: `docs/scoring/max_tables.md`, `empty_cell_ratio.md`, `no_block_in_cell.md`.
- `layout_absent` no longer needs a `page_near_empty` test on its page: the loader accepts a page with `layout_absent` alone (for example kinds `[table]` on a text page). The empty-output rule is unchanged: an output with no blocks passes `layout_absent` only where the page's gold holds a `page_near_empty` test.

### Added

- `args.equiv`, a test's own equivalent characters (`omni_parse_bench/chain/equiv.py`, `docs/scoring/equiv.md`): `[["I", "J"], ["v", "\\nu"]]` makes the ordinary letters of a class equal for that test only, after roles are classified and the point's fold applied; a class member is also matched inside a grapheme cluster (Khmer `ឡ` and `ទ្ប`: `ឡាន` is `ទ្បាន`). Taken by `present` (text, absent, latex), `order`, `repeat` (text) and `table_cell`; refused at load by every other type. No gold declares it, so no verdict moves.
- New test types `table_shape` (tables family), `list_markers` and `code_block` (format family), all reading `html` (`omni_parse_bench/scorers/unit_tests/table_shape.py`, `format_structure.py`; docs/scoring/table_shape.md, list_markers.md, code_block.md). `table_shape` takes `max_empty_cell_ratio` (the most cells with no visible text, judged in each table of 20 or more cells), `no_block_in_cell` (no block markup, or `<br><br>`, in a cell) and `max_tables`, and is a negative test that fails an empty output unless the page is blank. `list_markers` asks that the items of a numbered list stay in an `<ol>` or keep written markers, not bullets. `code_block` asks that code is a `<pre>` or `<code>` with its first and last line and a line count in bounds. No published test uses them, so no verdict moves: the saved-prediction snapshot of the existing tests is unchanged.
- Leading-dot decimals and math spans in the reader (`leading_dot`, `math_spans`), blank-field regions on the chain (`region_blank`); docs/scoring/reader.md, schema.md.
- Claim contract (`omni_parse_bench/scorers/unit_tests/schema.py`, `quantifiers.py`, `docs/scoring/schema.md`): every test type is a row of one table (projection, point, relation, quantifier, budget, gate on an empty output) that the loader and the runner read; the quantifiers (exists, unique, all, not_exists, count, locator and no claim) with the leftmost-longest selection; an `order` test and a `verbatim` region on the chain; the label order of the layout tests; a loader warning for `order` tests that may pass on unrelated copies. Rules `label_order` and `region` (`chain` now also reads `order`).
- Normalizer chain (`omni_parse_bench/chain.py`, `omni_parse_bench/fold.py`, `docs/scoring/chain.md`): Id, Text, Cased and Words points, the Id to Text fold as a table (`FOLD`), and one search by the OSA distance over grapheme clusters (quantities atomic, a space of the gold free from Cased on, a footnote mark and a wrapped hyphen free, case of words folded at Words). Rules: `text_fold`, `chain`, `word_edges`, `space_one_sided`, `osa`, `qty_atomic`, `marks_free`, `wrap_free`, `break_free`. A failed text claim names the rules that decided it (`[space_one_sided] ...`).
- Reader (`omni_parse_bench/reader.py`, `docs/scoring/reader.md`): one HTML5 parser reads an output into blocks, lines and tokens (words by grapheme cluster and script class, quantities, symbols, footnote marks, wrapped hyphens), with hidden text and alt text left out, table cells as blocks a window never crosses, and a quantity reader (signs, separators, exponents, glued units, currency, fractions). Named rules: `visibility`, `alt_text_out`, `cell_windows`, `sup_exponent`, `tokens`. The text views consult `visibility` and `alt_text_out`; the others are used by the steps that follow. New dependencies: `html5lib`, `regex`.
- Work counters (`omni_parse_bench/work.py`): the reader and the chain search count their work in deterministic units (difflib cells, markup runs visited, search states). A read or search over its fixed bound logs a warning; no verdict depends on a count or on time. Long repetitive outputs now read in linear time (the reader recursed on a long `a/b/c` run and scanned quadratically on very long lines).

### Changed

- The README links to the Datalab Slack community, and the PyPI page lists it under project links (#152).

## [1.9.0] - 2026-11-27

### Score impact

- Not comparable with 1.8.0: verdicts move both ways. Regraded on the saved public predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 has 3 pages with no answer, nanonets-ocr2-3b and olmocr-2 have 5 unusable pages each, the same in both versions) with dataset snapshot 1045c42, tag v1.8.0 against this release: 2,000 of 439,761 verdicts change (0.45%), 1,163 pass to fail and 837 fail to pass, in 499 of the 16,288 tests.
- By test type (pass to fail / fail to pass): `present` 428 / 767, `order` 384 / 0, `table_cell` 351 / 70; `layout_kind` and `repeat` unchanged.
- Per system: headline -0.50 to +0.10 points (median -0.05), text -0.33 to +0.39 (median -0.06), tables -1.84 to 0.00 (median -0.06; never up), layout unchanged. Largest moves: azure (headline -0.50, tables -1.84), glm-ocr (-0.35), mineru2.5-pro (-0.27), unlimited-ocr (-0.23). Ranks change only between neighbors: mineru2.5-pro and infinity-parser2-pro swap 9 and 10; azure moves from 12 to 14, surya-ocr-2 from 13 to 12 and lightonocr-3-4b from 14 to 13.
- Leaderboard: the README results are not regraded in this release; they stay on 1.8.0.
- New test types and settings (`verbatim`, `no_excess_repeats`, `layout_absent`, `present` `{"absent": true}` and `{"blank_after": true}`, `table_cell` `{"empty": true}` and `{"end": true}`) move no published verdict, because no published test uses them yet.
- The lines below are each pull request's own regrade against its own base, kept as written; they do not add up to the totals above.

- `table_cell` neighbors by line (below): verdicts move only from fail to pass. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`) with dataset snapshot 1045c42, the code before and after this change (the 11,448 verdicts of tests that name a neighbor): 68 fail to pass and none pass to fail, in 13 distinct `table_cell` tests and 21 of the 27 systems (1 to 5 tests each); 45 are a multi-line cell read beside the line of its neighbor that touches it, 23 a one-line cell beside a stacked neighbor. No other verdict can change.
- New test type `no_excess_repeats` (below): no verdict moves, because no published test uses it. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed, and every summary is identical.
- New `present` setting `{"absent": true}` (below): no verdict moves, because no published test uses it. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed, and every summary is identical.
- New test type `layout_absent` (below): no verdict moves, because no published test uses it. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed, and every summary is identical.
- Negative tests need an output (below): a `present` test with `{"absent": true}`, a `no_excess_repeats` test and a `layout_absent` test fail an empty output, unless the page's gold holds a `page_near_empty` test. Verdicts can only move from pass to fail, and only where a system wrote nothing. No published test uses these three, so no published verdict moves. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed. Not comparable for tests that use them (yours): an output with nothing to read used to pass them.
- LaTeX symbols in the text view, `repeat` beside unspaced scripts and a `√` tick (below): verdicts move only from fail to pass. Regraded on the saved public predictions of the 27 published systems (all 27 scored, at least 99.8% of pages each; unlimited-ocr-2 with `--partial`) with dataset snapshot 1045c42, the code before and after this change: 439,776 verdicts, 56 fail to pass and none pass to fail, in 10 distinct tests (54 `present` text, 2 `table_cell`) and 24 of the 27 systems (1 to 5 tests each); no headline moves more than 0.0003 points. 35 of the 56 are the two Chinese logic questions that write `¬p` for `\neg p`, and 12 are the `√` tick. The `repeat` change moves no public verdict (the 35 public `repeat` tests, 945 verdicts, are unchanged).
- Not comparable with 1.8.0: verdicts only move from fail to pass. Regraded on saved predictions of the 40 official public runs, 992 tests go from fail to pass and none from pass to fail. All 992 are `present` tests with a LaTeX argument (text family).
- Headline change per system: +0.04 to +0.25 points (median +0.05); no system loses. The top 12 ranks are unchanged; the only rank swaps are near-ties below that.
- Which changes drove it (fail to pass, all systems): `\bar`/`\overline` 341, big operators 94, transpose 86, double bars 75, triangles 75, arrows 71, double brackets 37, `\vec` 4, subsets 2.
- No `format`, number or table verdict changed on those runs; the format and decimal changes below only affect outputs that use those spellings.
- Text with a digit: a `present` text test whose gold holds a digit now fails, at any `max_diffs`, when the only match changes, adds, drops, splits or joins a number (at `max_diffs` 0 the squeezed retry no longer joins `2 1` into `21`). This rule moves verdicts only from pass to fail, so the first line above (fail to pass only) predates this change. Regraded on the saved public predictions of 27 published systems: 405 tests move from pass to fail and none from fail to pass, all `present` text; text drops 0.08 to 0.27 points and the headline 0.03 to 0.09 points per system; tables and layout do not move; no text rank changes, and the only headline change is a 0.01-point tie at ranks 15 and 16.
- Number guard (see Changed, "Numbers"): verdicts move only from pass to fail. Regraded on the saved public predictions of the 27 published systems (unlimited-ocr-2 with `--partial`) with dataset snapshot 24e3ef4d (the one the leaderboard runs used), the code before and after this change: 439,776 verdicts, 758 pass to fail and none fail to pass (351 `table_cell`, 384 `order`, 23 `present`), in 261 distinct tests (145 `table_cell`, 101 `order`, 15 `present`). Per system: text drops 0.08 to 0.36 points (median 0.18), tables 0.00 to 1.93 points (median 0.11; azure 1.93, glm-ocr 0.74, mineru2.5-pro 0.59, unlimited-ocr 0.52), layout does not move, and the headline drops 0.03 to 0.73 points (median 0.09). Most flips are a changed digit or separator that the cell ratio's floor or the edit budget let through (`18.12` for `18.55`, `9,3` for `9.3`, a number split or joined, a thousands separator dropped); `table_cell` pays for digits even at `max_diffs` 0 through its ratio floor.

- Fold: `◼` (U+25FC, black medium square) is a checked box, as `■` is; it was read as unchecked. `⊠` (U+22A0) is left as written: it is also the squared-times operator, and fold cannot tell a box from maths typed as text (deferred). Regraded on saved predictions of 26 published systems (all of the 27 except unlimited-ocr-2, whose saved predictions lack 3 rows), the code before and after this change: no verdict moves and no score changes. An audit of the 10,294 public text, order, repeat and table_cell tests found neither glyph in any of their strings.
- Fold: a vulgar fraction after a digit is set apart before NFKC (`1½` reads `1 1/2`, not `11/2`). This moves verdicts both ways, in every test that folds text, number args and repeat counts included: `present` `1½` passes on `1 1/2`, `½` on `1½` and `1` on `a 1½` (fail to pass), while `11/2` on `1½` fails (pass to fail); a number arg `11` no longer matches `1½` and `1` now does; a repeat of the number `1` counts 2 on `1½`, not 0.
- LLM harness (#108): no effect on grading; it changes how a run handles two provider replies, not how answers are scored. A page that used to fail as "no usable html" or stop the run now gets a prediction or a refusal instead, so a rerun can score pages that earlier runs lost.
- `table_cell` args `{"empty": true}` and `{"end": true}` (below): no verdict moves, because no published test uses them. Regraded on saved predictions of the 27 published systems (unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed, no headline changed.
- `present` setting `{"blank_after": true}` (below): no verdict moves, because no published test uses it. Regraded on saved predictions of the 27 published systems (unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed.
- Absence guards read every occurrence (below): no verdict moves on the saved public predictions, because no published test uses `blank_after`, `{"empty": true}` or `{"end": true}`. Regraded on the saved predictions of the 27 published systems (unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed. On candidates built for these guards, every faithful control still passes and every invented-value flip still fails, old and new alike. Not comparable for tests that use the guards (the pending private ones, or yours): a faithful output that prints a guarded label or anchor twice, or text after a form's last table, can now fail (see Changed).
- New test type `verbatim` (below): no verdict moves, because no published test uses it. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed, and every summary is identical.
- Scientific notation (see Changed, "Numbers"): no verdict moves. Regraded on saved predictions of the 27 published systems (all 27 scored; unlimited-ocr-2 with `--partial`), the code before and after this change: 439,776 verdicts, none changed; 29 public test strings hold such a number.
- `table_cell` `section`: a section label written in every cell of its row (`<td>Cohort 1</td><td>Cohort 1</td>`) now reads as the section row a merged cell (`colspan`) already did, for a test that names it: a row whose cells all fold to one string that matches the test's section (within its `max_diffs`, as a merged label does), start in the row and span no other, is read as that section in a second reading (the first still passes what it passed, so no verdict goes from pass to fail). Any other repeated row (`Yes | Yes`, `0 | 0`) stays data. Remaining tradeoff: a test that names `Yes` as its section passes on a `Yes | Yes` row, and, as a merged label does, a repeated value within the test's `max_diffs` of the section; copies that differ from each other stay data; published tests name real section labels (case cell-section-repeated-value). Regraded on the saved predictions of the 27 published systems (unlimited-ocr-2 holds 2,934 of 2,937 pages; the 3 missing hold no `table_cell` test, so each system has all 5,386), the code before and after this change, `table_cell` tests only (`section` is read nowhere else): 145,422 verdicts, none changed, no score changed.

### Changed

- Empty output: `present` with `{"absent": true}`, `no_excess_repeats` and `layout_absent` no longer pass an output that writes nothing. Html with no character a reader sees outside image descriptions (nothing, white space, an image alone, counted as `page_near_empty` counts), or no blocks, fails them with `no output: ...`. A page whose gold holds a `page_near_empty` test is blank, and an empty output still passes them there. No other test type passes an empty output except `page_near_empty` (and a `verbatim` test with no anchor and no content, which asks for a blank page). A page that carries a `layout_absent` test must now also carry a `page_near_empty` test: the loader refuses one that does not (no published page has either). docs/scoring/README.md, "Empty output".
- Numbers: in every test that reads numbers (`present`, `order`, `table_cell`, `verbatim`), a number in scientific notation is one number, its exponent included: a mantissa, then `e` or `E`, an optional sign and digits (`1e-3`, `2.5E+4`, `6.02e23`), a letter glued to it aside (`2.45E-002x` holds `2.45E-002`). So `1e3` written `1 3`, or `1e-3` written `1 -3`, is another number at any budget; before, the exponent was a number of its own and a budget could pay for the `e`. docs/scoring/present-text.md, "Numbers are exact" (case text-sci-split).
- Numbers: in `order` and `table_cell`, as in `present`, a string with a digit keeps each of its numbers whole at any `max_diffs` (the digit-exact reader of `present` is reused). In all three, a number includes the `.` between its digits, a `,` before exactly three digits and a leading `.` (`1.2` is not `1,2` or `12`; `1,240` is not `1240`; a space after a list comma is free), and a sign (`-`, `−`, an en dash, `+` or `±` directly before it or before a currency symbol, not after a Latin letter or digit, but an exponent's `1e-3` is one; in a `table_cell` cell also `- ` at the start, after a bracket or after `, `) must be written and cannot be added. A `+` or `±` between two values (`6% ± 2%`) is an operator, a hyphen after a letter (`COVID-19`) is not a sign here (as in `verbatim`), and a unit exponent may be spaced either way (`kg-1`, `kg -1`). Cost: a minus right after a Latin letter (`x-5`) reads as a hyphen. docs/scoring/present-text.md, "Numbers are exact" and "Blind spots" (a budget still pays for a unit such as `%` for `‰`, a letter change that makes another real word, a negation at `max_diffs` 2 or more on a long passage, brackets round a number, a decimal comma).
- README: states that Datalab builds the benchmark and marks all Datalab rows; splits the pending-regrade and no-layout rows into their own tables; moves per-row detail to docs/leaderboard.md and the long run guide to docs/running.md; adds the 1.8.0 release notes. No score changes.
- Text: a LaTeX command that pylatexenc left out of the text view reads as the character KaTeX renders it as, so `$\neg p$` reads `¬p` (as `$\lnot p$` already did) instead of `p`. About 150 commands (`\neg`, `\ne`, `\land`, `\lor`, `\iff`, `\implies`, `\Re`, `\Im`, `\Box`, arrows, suits, ... listed in `omni_parse_bench/texsymbols.py`), and the words of `\mbox`, `\texttt`, `\textsf`, `\textmd` and `\textup`, which read as nothing. The fold also unifies ⩽ ⩾ ≦ ≧ with ≤ ≥, n-ary operators (⨁ ...) with binary ones, and a few glyph pairs that `equations` already unifies. Left as they were, on purpose: `\dots`, `\ldots` (leaders), `\circ` (a degree sign), `\preceq`, `\diamond`, `\xrightarrow`.
- Fold: a `√` with no operand after it is a checked box (`☒`), like `✓`: `√ Done` and `（ √ ）` read as ticks; `√2`, `√x`, `√(a+b)` and `√ 2` stay roots.
- `repeat`: a letter or digit of a script written without spaces (Han, kana, Hangul, Thai, Lao, Khmer, Myanmar, Tibetan) beside a copy no longer glues it: `4284A` counts in `LCRメータ4284A`. Letters and digits of every other script glue as before.
- `blank_after`, `table_cell` `{"empty": true}` and `{"end": true}` check every occurrence, not any one. `blank_after` passes only when every copy of the label is blank (a region also ends at the next copy), nothing precedes the label in its paragraph, line or cell (unless another stop comes first), every cell right of a label in a table is blank up to another field's label, the cells below it are blank down to another label, the cells to its left are blank back to another label, and, when no label comes below it, the text after the table up to the next stop is blank. A printed mask of underscores written in markdown (`__/__/____` read as bold) no longer fails a blank field. `empty` and `end` need every cell that matches the anchor (with its relations) to hold the shape and nothing else in its cell, and `end` reads a headerless table of the same width written right after the anchor's table with nothing visible between (not one that holds the anchor again). Costs: a label or anchor that is not unique on the page, a value printed before the label in the same line, and text after a form's last table that is no listed stop now fail a faithful output; a paragraph after a table, a caption, a column table with its own header and a split table that repeats its header are still not read. See docs/scoring/present-text.md ("Blank fields") and table_cell.md.
- Indra OCR: update the CPU adapter to `indra-ocr==1.2.0` and model revision `v1.2.0`. Math is enabled by default; the full public run scores 78.8 (text 68.0, tables 75.8, layout 92.6) on 2,937 pages (#129).
- Tables: a section row may repeat its label in every cell, not only be merged or sit in the first column beside empty cells; the test must name that label (docs/scoring/table_cell.md, cases cell-section-repeated, cell-section-then-data, cell-section-data-row, cell-section-repeated-value).
- Equations: marks a reader cannot tell apart in print now compare equal: a transpose superscript (`^\top`, `^T`, `^\intercal`, `^{-T}`), `||` and `\|`, `\llbracket`/`\rrbracket` and doubled brackets, `\bar` and `\overline` (or `\vec` and `\overrightarrow`) over one symbol, short and long arrows, binary and big operators when the big one carries limits, `Σ`/`∑` and `Π`/`∏` with an explicit relation in the lower limit, triangle and subset variants, stretchy angle fences, Unicode mathematical letters, Unicode primes, `ϱ ϰ`, `\iint`/`\iiint`, top-level row breaks, empty scripts and a raw `%`. Each is limited as described in docs/scoring/present-latex.md; script, blackboard and fraktur letters, Greek and Latin lookalikes, check and breve, `ϖ` and `π`, `=` and `≡` stay distinct.
- Text: a `present` text gold that holds a digit keeps its numbers exact, at any `max_diffs`. Each maximal run of digits (after fold) is one token that must match the same number on the page; letters and punctuation still cost one edit each (docs/scoring/present-text.md, "Numbers are exact").
- Fold: a vulgar fraction after a digit (`1½`, `10¾`) is set apart from it, so NFKC no longer glues the whole number to the numerator (`1½` -> `1 1/2`).
- Text: a raised decimal point before a digit (`·79`, `p<·05`) reads as `.` unless a letter, digit or closing bracket comes right before it (`A·1`, `(a)·1`, `太原·2020` are unchanged).
- Format: a subscript or superscript written in maths (`$V_1$`, `$\mathrm{LC}_{50}$`, `$x^{2}$`, `${}^{a}$`) counts as the `sub` or `sup` mark on that text, and is evidence only for `sub`/`sup` and their absent forms. Maths inside code is not read. Unicode sub/superscript digits are still not marks.
- Tables: a `table_cell` neighbor (`up`, `down`, `left`, `right`) matches by one of its lines (`<br>`), as the cell does, so `5<br>50` is `5` and `50` (a datasheet that stacks two rows' values in one cell no longer fails against a system that splits the rows). Beside the cell, when it matched by line i of several, the neighbor's line i must match if it has as many lines (`A<br>B` beside `5<br>50`: `A` with `5`, not with `50`); above or below it, the lines that touch (the last line of `A<br>B` is read with the first line of `5<br>50` below it); `5 50` joined by a space still fails, headings are read whole, and `{"empty": true}` and `{"end": true}` are unchanged. docs/scoring/table_cell.md (cases cell-neighbour-line, cell-neighbour-line-lost, cell-neighbour-line-aligned, cell-neighbour-line-misaligned, cell-neighbour-line-touching, cell-neighbour-line-two-away, cell-neighbour-line-number).

### Added

- Test type `verbatim` (family text, reads `html`): the text between two exact anchors, `start` and `end` (either may be left out for the page start or end), is `content` as a whole string (left out: nothing), verbatim within the test's edit budget (the content's `max_diffs`), for **every** copy of `start` on the page. A closed world: any word, number or filler written in the region fails, wherever it sits (a second cell, a second `<table>`, a paragraph after `</table>`, a duplicate of the page). The region is read in the html's order without image descriptions. Its anchors are found exactly under one fold (no retry without spaces), and the loader refuses an anchor with a hyphen after a letter, which a line break joins (`Self-<br>aware`). It is compared after fold with every space, hyphen and underscore inside a word kept as text (`in to` is not `into`, `re-sign` is not `resign`), except an underscore run that touches no letter or digit (a printed line; `token____` keeps its run), a list bullet, and a hyphen a line broke after, which may be kept or joined; its numbers must be the same at any budget, read as every test reads them (the number guard above: `-12.5` is not `+12.5`, `1.25` is not `1,25`, `1e-3` is not `1e+3`, `1e3` or `1 -3`), while what that reader holds as text costs an edit (a percent sign, a list comma's space, a range's `-` written `+`, an operator, a hyphen after a letter: `COVID-19` written `COVID 19`). Regions are authored only where each anchor has one copy on the page (`verbatim.verbatim_anchor_copies`) and no figure sits between them. It covers blank form fields, the end of a table, captions, header bands and short pages. See docs/scoring/verbatim.md. Every other test keeps its old verdict, on frozen fixture cases and on the real tests.
- Test type `layout_absent` (family layout, reads `blocks`): no block on the page carries a label in the settings' `kinds`, for a blank page. No args and no `place`; `kinds` is a non-empty list of distinct labels other than `text` (text is `page_near_empty`'s to judge). Labels are compared as written: a `list` block is a list here, not text as in `layout_kind`. The set for blank pages forbids `heading`, `table`, `caption`, `equation`, `footnote`, `list` and `code`, and allows `text`, `figure`, `page_furniture` and `form`; a folio printed on a blank page is furniture, read right. A system without a `blocks` output fails it with `no blocks output`, as every layout test. See docs/scoring/layout_absent.md.
- Test type `no_excess_repeats` (family text, reads `html`): the gold holds the page's complete text, its tables' text included, and the test fails when some run of 16 consecutive words appears two or more times in the output and every word of that run appears more often in the output than in the page. Words are counted, never ordered, and a hyphen between two letters joins them on both sides (`self-<br>aware` reads `selfaware`); a table's cells are read as text however the output writes them (a `<table>`, a markdown table, paragraphs); figures (but their caption), math and image descriptions are not read, found in the parsed html and by `mathspans`. It catches loops and duplicated passages without a list of them. Tests are authored only on pages whose complete text we produced (rendered, retypeset, synthetic); text layers of born-digital pages are not used, and the loader refuses a gold in a script written without spaces between words. See docs/scoring/no_excess_repeats.md.
- `present` takes the setting `{"absent": true}` (default false): a known wrong reading (text under a synthetic redaction, the next page's first line) is not in the output. The test fails exactly where the same `present` test without the setting passes on the output without its images, with every rule of that search: fold, numbers exact, glued words, line hyphens; an image description is not read. The text has at least 20 characters after fold, and `max_diffs` at most a quarter of them; no `place`, no `exact_case`, and no other setting. A test is authored only where no reading order the page admits holds the text (`text_claims.absent_collisions`). See docs/scoring/present-absent.md.
- `present`: the setting `{"blank_after": true}` makes the content a form field's label and passes when nothing is written after it (white space and `_ . · …` only, one copy of an optional `printed` placeholder allowed), up to the next of the optional `stops` (the page's other labels). A label in a table cell reads the rest of its cell, then the cell to its right, or below when that is another field's label or missing. It catches invented values in fields the page leaves blank, and passes only where plain `present` does. See docs/scoring/present-text.md, "Blank fields". A test without the setting keeps its old verdict, with a real-test check.
- `table_cell`: the neighbor args `up`, `down`, `left` and `right` also take `{"empty": true}` (that side of the cell is blank, read without the stand-in a text arg uses, so a copied value fails; a short row's missing trailing cell is blank) and `{"end": true}` (no text in any row below, column to the right, row above or column to the left). They catch invented table content. Refused on any other role or test type. See docs/scoring/table_cell.md, "Empty cells and the end of a table". A test without the new args keeps its old verdict, with a real-test check.
- Providers: `pdftotext` (poppler-utils), a local CPU text-layer parser at its documented default: html only, no OCR, so image pages are empty (#109).
- Provider: pdftext (`pdftext`), the PDF text layer with no OCR, html only. No verdict changes (#110).
- Providers: `markitdown` (microsoft/markitdown 0.1.9, MIT), a local CPU text-layer parser at its defaults: html only, no OCR; scanned PDFs without a text layer are empty, and images may return EXIF metadata when `exiftool` is installed (#111).
- Providers: `pdf-inspector` (pdf-inspector 1.27.1, local; html only), as a text-mode row and, with `ocr=auto`, an OCR-mode row (PP-OCRv6 Small); image inputs use lossless PDF wrapping (#112).
- Providers: `pymupdf4llm` and `pymupdf4llm-ocr` (PyMuPDF4LLM 2.1, AGPL-3.0), local CPU rows with html and layout blocks; the OCR row uses RapidOCR or tesseract only when available (#113).
- Provider: `opendataloader` (OpenDataLoader PDF 2.5.24, Apache-2.0), local Java engine; html and blocks, no OCR (#114).
- Providers: `liteparse` (LiteParse 2.21.1, local; html and blocks), as a text-layer row and, with `ocr=true`, a Tesseract row (`liteparse-tesseract`) and, with `ocr_backend=ocria-nano`, a row for LiteParse's own OCR and table models (`liteparse-ocria-nano`; its weights are under their own license, which allows benchmarking). Replaces #80 (#115).
- Provider: Docling (`docling`, docling 2.153.0), its standard PDF pipeline at its defaults (OCR: RapidOCR), with a server image that runs on Docling's default device (the GPU when there is one, else the CPU): html from its own HTML export and layout blocks from its items; full public run 64.5 (text 39.1, tables 63.8, layout 90.6), 0 failures. A `docling-formula` row is the same pipeline with `do_formula_enrichment=True` (formulas read as LaTeX by CodeFormulaV2, pinned), served by the same image: 66.9 (text 46.4, tables 63.8, layout 90.6), 0 failures (#117).
- Providers: OCRia-1, with the model card's experimental vendor grounding (`ocria_grounding`) and Docling Heron boxes when `layout` is enabled; the OCRia-1 Model and Code License allows benchmarking (docs/providers.md) (#132).
- Providers: `monkeyocr` (MonkeyOCR-pro-3B, html and blocks; weights non-commercial, code Apache-2.0), served from `providers/serve/monkeyocr/`; the full public run scores 79.9 (text 70.3, tables 79.6, layout 89.8) on 2,923 of 2,937 pages, 14 WebP files stored as `.png` failing (#119).
- Provider: PP-StructureV3 (`pp-structurev3`, paddleocr 3.7.0, paddlepaddle 3.2.2), PaddleOCR's pipeline at its defaults with every block kept in the markdown, served from a CPU image or a GPU image (`Dockerfile.gpu`): html from its markdown and layout blocks from its parsing result; the full public run (one H100) scores 59.2 (text 55.8, tables 48.5, layout 73.2) on 2,935 of 2,937 pages (#118).
- Nemotron 3.5 Parse defaults to NVIDIA's triple-pass ParseBench configuration with region union; single and double modes remain available (#134).

### Fixed

- Equations: a math span nested very deeply (thousands of groups, or a loop of `\dots`) killed the scoring process with SIGBUS (exit 138): KaTeX's recursion overran the embedded V8's stack. A span nested more than 64 groups deep now reads as no math, and V8's own stack limit is set to 256 KB as the backstop. `mini-racer` is now `>=0.14`.
- LLM harness: an empty reply (after the provider's own stripping) is a valid prediction of an empty page, not a failure after retries. This matters for blank pages, where empty is the right answer.
- LLM harness: a provider safety block (for example an HTTP 403 "blocked the request: SAFETY") is a per-page refusal, like `content_filter`, instead of an account error that stops the whole run. Real key and credit errors still stop the run.

## [1.8.0] - 2026-11-23

### Score impact

- Comparable with 1.7.x. Headline, family, suite, tag, argument-kind and derivation scores are unchanged. #103 checked this on two full public runs (MiniCPM-OCR 1.0, Surya OCR 2.5), and every number matched exactly.
- `format` verdicts are unchanged. Only where the format score is reported has moved (see Changed).
- Leaderboard: the README results were regraded with 1.7.0 in this release window, from saved predictions with no new model calls (#98). 1.8.0 gives the same numbers, since the headline is unchanged.
  - Most rows moved up 0.1 to 0.4 points against their 1.5.0 scores. HunyuanOCR-1.5 (+4.2) and PaddleOCR-VL-1.6 (+2.6) gained the most.
  - GPT-6.1 Sol and Claude Opus 5.5 were not regraded, and keep their 1.5.0 scores (marked § in the README).
  - Some rows come from new runs, not regrades: Gemini 4 Argon and Carbon (a full pass, plus a rerun of the pages it failed), Indra OCR (indra-ocr 1.1.2), and the layout of Gemini 3.8 Flash and GPT-5.6 Sol.
  - The hard slices were recomputed as plain pass rates.
- Refusal counts for Gemini 3.8 Flash (4) and Claude Sonnet 5.5 (6) were updated from their regraded runs (#101).

### Changed

- `format` tests may now share suites and pages with headline tests, so each page is predicted once for both (#103).
- The format score is reported as an auxiliary score, `auxiliary.format` (overall and `per_suite`), beside the headline (#103).
- `format` stays out of the headline and out of every headline slice. A format-only run keeps its fallback headline: the mean of the families it has (#103).
- The top-level `per_suite` pools headline-family tests only. A suite that holds only format tests appears only under `auxiliary.format.per_suite` (#103).
- `opb intervals`, `opb compare` and `opb reliability` report the auxiliary format score and its per-suite entries (#103).

### Data and format

- `vocab.AUXILIARY_FAMILIES = ("format",)`. Existing `format_*` suites keep working (#103).

## [1.7.1] - 2026-11-19

### Score impact

- No scorer change. Scores from 1.7.0 are comparable.
- Indra OCR runs made with this release use a newer model, so they are not comparable with earlier Indra OCR runs. On a 400-page sample, the new model scored 70.3 and the old one 64.4 (#99).

### Changed

- The Indra OCR server image installs `indra-ocr==1.1.2`, which loads models `v1.1.0`. It was `0.3.2`, which loaded `v3.1.1`. The adapter's default `served.revision` is now `v1.1.0` (#99).

## [1.7.0] - 2026-11-18

### Score impact

- Comparable with 1.6.0. Every existing test keeps its verdict, and the headline families (text, tables, layout) are unchanged.
- The new features are opt-in, so no published test changes verdict:
  - `exact_case` defaults to false;
  - a number argument on `repeat` is new;
  - `format` is a family of its own, outside the headline.
- Leaderboard: not regraded at release. The README was regraded with 1.7.0 later (#98), in the 1.8.0 release window.

### Added

- `exact_case` on a `present` text argument: when true, the text must be found with its case kept. It requires `max_diffs: 0` (#92).
- `exact_case` is refused on other test types, on numbers and LaTeX, and on text with no cased letter (#92).
- `repeat` takes a number argument, counted line by line with the strict number reading of `present` (separators and trailing zeros as written) (#90).
- A space-grouped number keeps its footnote markers when `repeat` counts it, so a marker can't join two digit groups (#95).
- A `format` test type: whether a span carries bold, italic, underline, strikethrough, superscript or subscript, with positive and negative tests (#96).
- `format` reads markdown and HTML alike, including CSS weight, style, decoration and vertical alignment (#96).
- A negative `format` test fails when the output carries no marks at all (#96).
- `format` is its own family and stays out of the headline. In this release it is refused in suites that hold headline tests (#96).
- Scoring reference pages `docs/scoring/repeat.md` (number counting) and `docs/scoring/format.md` (#90, #96).
- Scorer self-checks: the invariants now generate a `page_near_empty` answer, and a relation states the leader rule as fold applies it (#91, #94).
- The metamorphic certificate now holds 109 relations: 100 hold and 9 deviate, each deviation documented (#90, #92, #96).

### Data and format

- New derivation `computed`: values computed from a definition, kept only where they agree with the print (#93).
- New derivation `rendered_source`: pages rendered from markup we hold, so each formatting mark is known (#96).
- New test type `format`, with output type `html`, in family `format`. `vocab.HEADLINE_FAMILIES` names the headline families (#96).
- A `repeat` gold may hold text or a number, but not LaTeX. A number that reads as two numbers (`12,5`) is refused when the gold is loaded (#90).

## [1.6.0] - 2026-11-17

### Score impact

- Not comparable with 1.5.0. The scorer changed in both directions, so regrade saved predictions with 1.6.0 or later before you compare runs.
- Fewer passes:
  - `present` number tests: thousands and decimal separators must match the gold as written, so gold `1,240` no longer passes on `1240` (#84).
  - `present` text tests with `max_diffs` > 0: the edit budget is now counted exactly. A small share of budgeted tests went from pass to fail, which lowers a text score by well under 0.1 point (#84).
  - `present` and `order`: an exact match cut out of a longer number no longer passes. On saved predictions, 15 tests (#73) and 16 results (#75: 7 `order`, 9 `present`) went from pass to fail.
  - `table_cell` with `top_heading`: a spanning cell no longer lends the heading of another column (#84).
  - Equation and math-read text tests: 23 went from pass to fail under the single dollar-math reader (22 `present`, 1 `repeat`), all on outputs that pad their math with spaces (#72).
- More passes:
  - Glyph folds (#59, #60, #65): mostly `table_cell` and `present`. #59 gave 83 fail-to-pass, all `table_cell`. #65 gave 87 fail-to-pass, mostly Romanian `ş`/`ţ`.
  - Misgrade fixes for two prices, form blanks, leaders and alt text: 19 fail-to-pass across 8 systems (#61).
  - The dollar-math reader: 94 fail-to-pass (39 `table_cell`, 48 `present`, 6 `order`, 1 `repeat`) (#72).
  - `present` accepts an ambiguous wrapping hyphen: a few fail-to-pass on multilingual runs (#52).
  - `table_cell` allows exactly `max_diffs` edits: 3 fail-to-pass (#82). A middle dot in `\text{}` now renders: 1 fail-to-pass (#79).
  - The hyphen fallback in `order`, `repeat` and `table_cell`, the capitals line-end hyphen and the quote pair added only passes on the cached re-runs (#84).
- Not measured: the equation matcher fixes (#68) give no verdict counts.
- No effect on the published gold today: `right_heading` and `page_near_empty` (no gold tests use them yet), and the `\dfrac` fold (no gold `table_cell` holds a fraction) (#83, #85, #58).
- Leaderboard: not regraded at this release. The README was regraded with 1.7.0 later (#98, in the 1.8.0 release window).

### Added

- `opb intervals RUN`: a 95% interval on every score from a bootstrap over documents, one shared draw per run (#86).
- `opb compare RUN_A RUN_B`: the paired gap between two systems on their shared documents, with an interval and `excludes_zero` (#86).
- `opb reliability RUN ...` (5 or more runs): a flag for each slice, `noisy` or `redundant`, from split-half rank agreement (#87).
- New module `omni_parse_bench.uncertainty` with `intervals`, `paired` and `reliability`. It uses the standard library only (#86, #87).
- New summary slices `per_tag`, `per_suite`, `per_test_type` and `per_derivation`, each `{score, tests, documents}` (#70).
- A `per_arg_kind` slice (`text`, `number`, `latex`) in the summary, and `arg_kinds` on `opb tests` rows (#76).
- `effective_documents` on every summary entry, and `same_tests_as` on slice keys that select the same tests (#88).
- `table_cell` gains a `right_heading` role (#83).
- The `page_near_empty` test type: a page passes when its visible text stays within `max_chars`. It is in the text family (#85).
- A scoring reference in `docs/scoring/`: one page per test kind, with case tables checked against the scorer by `tests/test_scoring_reference.py` (#84).
- Hypothesis property tests for the scorer, with a `ci` and a `deep` profile. `hypothesis` joins the `dev` extra (#64).
- A metamorphic test suite with a generated `CERTIFICATE.md`: 68 relations, 60 hold and 8 deviate, each documented (#84).
- Providers: Xiaomi-OCR-0 (`xiaomi_ocr`) (#53), and OvisOCR, OvisOCR2 and OvisOCR3 (`ovisocr`, `ovisocr2`, `ovisocr3`) (#51).
- `docs/gemini4-2026-11-10.md` and `scripts/reproduce_gemini4.py` record the Gemini 4 Argon and Carbon runs (#66).

### Changed

- The text path and the equation path read dollar-delimited math with one reader, the new `omni_parse_bench/mathspans.py` (#72).
- Both paths read the same spans from the same text (#77). A `$$` display that holds inline math in `\text{}` stays one display (#74).
- `present` and `order` apply a digit-edge rule: an exact match may not sit glued to a longer number (#73, #75).
- When the digit edge rejects a match, the `why` says "found only inside a longer number" (#79).
- A failed `present` test's `why` ends with the closest text found, `; closest '...'`, up to 120 characters (#70).
- `present` counts its `max_diffs` budget exactly. A substitution, insertion, deletion or adjacent swap each costs one edit (#84).
- `present` accepts either reading of an ambiguous line-wrapping hyphen, in both gold and prediction (#52).
- `order`, `repeat` and `table_cell` accept a hyphenated word that is broken after its hyphen (#84).
- A line-end hyphen between two words in capitals now joins them (#84).
- Number tests match separators as the gold writes them. A gold with one `.` and exactly three decimals (`8.455`) now reads as a decimal (#84).
- A table heading walk stays inside the cell's own columns (for `top_heading`) or rows (for the row roles) (#84).
- A `<th>` with no other heading on its walk reads the cell at the edge (#84).
- `left`, `right`, `left_heading` and `right_heading` follow the html's cell order, so right-to-left tables read in reading order (#83).
- Fold: middle dots between digits become decimals only in context, `♢` → `◊` and `≦` → `≤` (#59).
- Fold: CJK middle dots, Romanian cedilla to comma-below, `〜` → `~`, `∗` → `*` and `״` → `"` (#65).
- Fold: the saltillo and IPA stress mark become an apostrophe (#60), and `\dfrac`, `\tfrac` and `\cfrac` fold as `\frac` (#58).
- Fold: CJK middle dots beside NFKC digits or zero-width characters are not folded into decimals (#67).
- Equation matching:
  - a match is a whole expression, and `\tag` and `\label` are ignored (#68);
  - the matcher recognizes more delimiters, and reads old-book conventions (rows of dots as an ellipsis, `°`, `≦`) (#68);
  - `\coloneq` renders as `\coloneqq`, and the matcher has a plain-text fallback (#68).
- Leader runs no longer cross a paragraph or cell break. A run of ideographic full stops counts as a leader (#84).
- A footnote mark set as a superscript, or `[n]` inside a phrase, is ignored for a text test (#84).
- Two single quotes in a row read as a double quote (#84).
- The LLM layout reader accepts `bbox` as a box key (#66).
- `fuzzysearch` is pinned to `>=0.8.1,<0.9` (#84).

### Fixed

- Two prices read as one math span, and form blanks (`__`) read as subscripts (#61).
- Prose between dollars took the `$` that opens real math, and a price before display math hid the equation (#61).
- A negative number after leaders lost its sign (#61).
- A full stop before a blank was dropped (#61).
- Image alt text beside a cell's text counted against the cell (#61).
- `Number('12.5')` passed inside `12.55`, `12.5.7` or `12.5,3` (#79).
- `\text{kJ/(kg·K)}` failed to render, and the span was read as empty (#79).
- An NFD letter before a line-end hyphen blocked the join (#78).
- A layout block covering exactly half a place decided its verdict by float rounding (#78).
- Prices in a markdown table row merged across `|` into one math span (#78).
- `table_cell` failed at exactly `max_diffs` edits by float rounding (#82).
- An `order` verdict depended on the Python hash seed (#84).
- Equal-area layout blocks tied by rounding (#84).
- Text view: a stray `<` erased text, comments left a space, namespaced tags were kept, and `>` in a quoted attribute ended a tag (#84).
- `page_near_empty` no longer counts invisible format characters, an empty `<math>`, a blank `<li>` or a hidden input (#84).
- The process hung at exit on Python 3.13. The KaTeX context now closes at exit (#64).

### Data and format

- Score lines gain per-slice counts, test-id digests and `row.suite`. Runs graded earlier have empty slices until they are graded again (#70, #76, #88).
- Tag definitions:
  - a table drawn inside a figure is `table`, and a figure's sub-caption is `caption` (#84);
  - a figure's title is `figure` inside the image and `caption` outside it (#84);
  - `tiny` is anchored at about 6.5 pt (#84).
- New test type `page_near_empty`: output `html`, family `text`, settings exactly `{max_chars}`, no args (#85).
- `table_cell` relations include `right_heading`, and `docs/building-tests.md` documents it (#83).

## [1.5.0] - 2026-11-02

### Score impact

- No score or summary changes. Scores from 1.4.0 are comparable (#56).

### Changed

- Each test line in a run's details (`details/<page_id>.jsonl`, `unit_tests.lines`) records the test's `args` and `settings` as its gold file states them (#56).
- `Test` holds `args` and `settings` once. `params`, what its runner reads, is now a property built from them (#56).

## [1.4.0] - 2026-11-02

### Score impact

- No scorer change. Headlines and every other number are unchanged (#55).

### Removed

- The summary's `answered` entry, added in 1.3.0. Every row's numbers and `status` remain in `scores.jsonl` (#55).

### Changed

- Requires omni-bench-core 0.14 (#55).

## [1.3.0] - 2026-11-02

### Score impact

- No scorer change. Headlines and every other number are unchanged (#54).

### Added

- Each summary gains `answered`: the summary of the answered rows alone, for diagnosis, not ranking (#54).

### Changed

- Requires omni-bench-core 0.13 (#54).
- A grading is refused when its failed rows' result keys differ from its scored rows' (#54).

## [1.2.0] - 2026-10-29

### Score impact

- Headlines and family scores are unchanged from 1.1.0 (#49).
- `coverage` now means the share of pages scored. It drops below 1 when pages fail (#49).
- Leaderboard:
  - OXR-1.0 (85.3) and Surya OCR 2.5 (85.9) rows added (#43, #48);
  - Claude Opus 5.5 marked `*`, as used in creating some tests (#38);
  - the hard-slices table moved into the README (#38).

### Added

- Providers: OXR-1.0 (`oxr`) (#43) and Surya OCR 2.5 (`surya-ocr-2.5`) (#48).

### Changed

- Requires omni-bench-core 0.12. This breaks code that reads a summary or subclasses a scorer, although it ships as a minor version (#49).
- `UnitTests.score_failure(tests)` takes the tests, and `UnitTests.headline` is `"score"` (#49).
- `unit_tests.summarize(lines)` returns `score` where it returned `headline` (#49).
- The summary is flat: families at the top, no `scored` or `zeroed`, and `failed` counted by cause (#49).
- An option an adapter applies itself is marked `metadata={"local": True}` and is not sent to its server (#47).
- `docs/results.md` is folded into the README (#38).

### Fixed

- `chandra-ocr` sent `headers_footers` to its server, so every page failed with HTTP 500 in 1.1.0 (#47).

## [1.1.0] - 2026-10-29

### Score impact

- Not comparable with 1.0.0 for runs with failed pages. A failed page's tests now count as failed, in their families. The headline is no longer multiplied by page coverage (#39).
- Runs with no failed pages are unchanged.
- Leaderboard: rescored under the new rule (#39). Only the five LLM runs' headlines moved:
  - Opus 5.5: 90.75 → 90.00;
  - GPT-6.1 Sol: 91.41 → 91.50;
  - Gemini 3.8 Flash: 92.74 → 92.89;
  - GPT-5.6 Sol: 87.73 → 87.83;
  - Sonnet 5.5: unchanged at 88.67.
- Held text released recursively (#44): 0 verdicts changed on three full regrades.
- New leaderboard rows:
  - Opus 5.5 and GPT-6.1 Sol, with refusal counts (#32);
  - Unlimited-OCR 2 (81.2) (#41);
  - prices beside scores, and new cost and latency charts (#33–#36).

### Added

- `markdown` as an output type a page can ask for (#37). No published test asks for it yet.
- `datalab` and `chandra-ocr` return markdown, with a `headers_footers` option that defaults to true, as before (#45).
- Providers: Unlimited-OCR 2 (#40) and MiniCPM-OCR 1.0 (#42).

### Changed

- `UnitTests.zero` scores a failed page as a prediction with no outputs, and writes its details like a scored page's (#39).
- `detail_fields` adds `page_id`, `suite` and `document` to each detail line (#39).
- Requires omni-bench-core 0.11 (#45).

### Fixed

- Nested holds leaked a placeholder, which crashed grading (`IndexError`) or swapped in the wrong text (#44).
- Private-use characters in the page's own text are no longer read as placeholders (#44).

## [1.0.0] - 2026-10-26

These are the changes since 1.0.0rc1. Read 1.0.0rc1 too when upgrading from 0.2.0.

### Score impact

- Not comparable with 1.0.0rc1 for runs with failed pages. The headline becomes the scored pages' family mean × page `coverage`, where rc1 failed every test of a failed page. 1.1.0 reverted this (#39).
- The `unsupported` verdict is gone. A test whose output the system can't produce fails ("no <output> output"), so an html-only system has a layout family of 0. The README shows such systems with headline "none".
- Table neighbors are read off the grid (#27). Of 76,858 `table_cell` tests, 0 verdicts flipped, and an `IndexError` that stopped scoring is gone.
- `opb grade` and `opb reread` read the dataset at the commit the run used (`dataset_commit`). Before, an old run was graded against the latest revision.
- Leaderboard:
  - the README gains a Results section with every system's scores (#26);
  - Nemotron 3.5 Parse added at 80.0 (#26);
  - Datalab rows from a rerun of the production API: accurate 94.1, balanced 92.6 (#29).

### Added

- Built on omni-bench-core (0.10). `opb init <system>` writes one config per system, and `opb run --config` runs it (#30).
- `opb resume <run>` continues a run with its own `config.yaml`, with `--set`. `opb run` always starts a new run (#30).
- `opb reread` reads saved answers again (#30).
- `opb systems` lists systems and their options (#30, #31).
- Served models report what they serve (`GET /served`: weights and revision), and a run checks it before any call (#30).
- Provider: Nemotron 3.5 Parse (`nemotron-parse`) (#26).

### Changed

- One run is one system answering one question. Each page asks for the outputs its tests read (#30).
- The summary is the headline plus a per-family breakdown, with `headline_is` and `scored` (#30).
- Grading reports a finished run only, unless `--partial` (#30).
- A run folder is `<label>-<time>-<4 hex>` and keeps its `config.yaml`. Details live at `<run>/unit_tests/details/` (#30).
- Serve folders are renamed `providers/oss/` → `providers/serve/` and named after their systems, and they take `WEIGHTS` and `REVISION` (#25, #30).

### Removed

- `opb benchmark` is replaced by `opb init`, `opb run` and `opb resume` (#30).
- Its flags (`--system`, `--options`, `--sample` and the rest) are gone. Some pre-1.0 flags still work, with a deprecation warning (#30).
- `opb providers` and `opb reparse` remain as deprecated aliases of `opb systems` and `opb reread`. `--outputs` and `--unsupported` are ignored (#30).

### Data and format

- `settings.json` names the dataset's commit as `dataset_commit`. A page's suite is optional and defaults to `other` (#30).

## [1.0.0rc1] - 2026-10-16

### Score impact

- On the Nemotron 3.5 Parse run, 1.0.0rc1 and 0.1.2 give the same 16,288 verdicts (#26).
- The `error` verdict is gone. A test that raises on a well-formed output is a scorer bug, and it stops grading with nothing written (#23).
- The scoring-code digest changed, so every run is graded again once, with no provider calls (#23).

### Added

- `opb check`: whether a dataset is one opb can run (#23).
- `harness.add_adapter` and the `omni_parse_bench.adapters` entry-point group for adapters of your own (#23).
- `benchmark.read_scores` (#23).
- Provider: Indra OCR, with a CPU server image (#21).

### Changed

- New module layout, aligned with omni-extract-bench:
  - `data` for datasets, `scorers/unit_tests` for the scorer (it was `metric.py`, with `gold.py` and `runners.py`), and `errors` (#23);
  - `score(pred, gold, unsupported=())`, `lines(verdicts, tests, page)`, and `summarize(lines)`, which needs nothing but the lines (#23);
  - `grade(run, pages)` (#23).
- Grading is fresh every time. Every predicted page is graded again, and `--rescore` and the refusal of another gold or scorer are gone (#23).
- A page with no prediction fails every test, unless the run never attempted it (#23).
- CLI results print to stdout as JSON. A `UsageError` or `Stop` exits 1, and Ctrl-C exits 130 (#23).

### Removed

- The pre-1.0 public names (`gold.Page`, `gold.manifest`, `gold.load`, `benchmark.manifest`, the `metric` module and others) are removed without shims (#23).

### Data and format

- A dataset may hold several manifests (`--manifest`, `read_manifest(dataset, manifest)`). A manifest may also be given whole as `hf://datasets/<org>/<name>/<path>` (#23).
- A manifest's extra columns are kept on `page.extra` and never refused (#23).
- `doc_path` may be any relative path inside the dataset, and pages may share one (#23).
- `gt_path` is named `<page_id>.json`. A page id is a filename, unique ignoring case (#23).
- `Page` is a frozen dataclass with `id` (#23).
- `summary.json` gains `failed` and per-suite `pages`, `failed` and `pending`. The headline is null while any page is pending (#23).

## [0.2.0] - 2026-10-14

### Added

- `opb grade DIR [--unsupported ...]` grades any folder of predictions, such as your own model's (#18).
- 13 open-weight providers, each with a pinned server image (#17): chandra-ocr, deepseek-ocr, dots-mocr, glm-ocr, hunyuan-ocr, infinity-parser2, lightonocr, mineru, nanonets-ocr, olmocr, paddleocr-vl, surya-ocr and unlimited-ocr.

### Changed

- Grading reads only `predictions/<page_id>.json`. `records/` adds only cost (#18).
- A page with a record but no readable prediction is predicted again (#18).
- `unsupported` is set once per run in `settings.json`. A prediction that leaves out an output its page asks for fails those tests (#18).
- An OpenAI-compatible `base_url` other than OpenRouter takes its key from `OPB_ENDPOINT_KEY`. `OPENROUTER_API_KEY` and `OPENAI_API_KEY` go only to OpenRouter (#17).

### Removed

- `benchmark.read_record`. Use `recorded(run, page_id)` and `predicted(run, page_id)` instead (#18).

### Data and format

- `settings.json` must state `unsupported`. Grading refuses a folder without it (#18).
- In `scores.jsonl`, the `record` stamp is renamed `prediction`. Old lines are graded again once, with the same verdicts (#18).

## [0.1.2] - 2026-10-14

### Added

- Public run bookkeeping for loops of your own: `prepare`, `needs`, `record`, `recorded` and `grade` (#7).
- `--workers` takes a JSON object of calls at once per adapter, such as `{"datalab": 8, "llm": 4}` (#12).

### Changed

- Grading refuses a run graded with another gold or other scoring code, unless `--rescore`. The gold revision is a digest of what grading reads (#9, #15).
- CLI errors are raised as Python exceptions. A command whose extra is missing raises `ImportError` with the install to run (#13).
- A run no longer notices a changed page file, because the page digest was removed (#7).
- `settings.json` records only what the run asks for (#7, #9).

### Data and format

- The manifest's `outputs` column is required. Older dataset revisions are refused, with how to get the current one (#8, #14).
- `gold.Page` has a required `outputs` field (#8).

## [0.1.1] - 2026-10-09

### Changed

- `opb` names the extra a command needs when an install lacks it. The README installs from PyPI (#5).

## [0.1.0] - 2026-10-09

### Added

- Initial release: a scorer for document parsing, built on unit tests.
- Five test types: `present`, `order` and `repeat` (text family), `table_cell` (tables) and `layout_kind` (layout).
- The headline is the mean of the families' pass rates.
- Verdicts are `pass`, `fail`, `unsupported` or `error`. `unsupported` and `error` are left out of every score.
- The `opb` command: `score`, `predict`, `benchmark`, `tests`, `reparse` and `providers`.
- Providers: Azure, Datalab, Extend, LlamaParse, LLMs over an OpenAI-compatible endpoint (OpenRouter), Mistral, Reducto and Tesseract.
- A release workflow that publishes to PyPI on a `v*` tag (#4).
- README: the design, test types, families and tags (#1, #2, #3).

### Data and format

- Output types `html` and `blocks`, a closed set of derivations, and tag definitions (roles, yes/no tags, script, language) in `vocab.py`.

[Unreleased]: https://github.com/datalab-to/omni_parse_bench/compare/v1.12.0...HEAD
[1.12.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.11.2...v1.12.0
[1.10.4]: https://github.com/datalab-to/omni_parse_bench/compare/v1.10.3...v1.10.4
[1.10.3]: https://github.com/datalab-to/omni_parse_bench/compare/v1.10.2...v1.10.3
[1.10.2]: https://github.com/datalab-to/omni_parse_bench/compare/v1.10.1...v1.10.2
[1.10.1]: https://github.com/datalab-to/omni_parse_bench/compare/v1.10.0...v1.10.1
[1.10.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.7.1...v1.8.0
[1.7.1]: https://github.com/datalab-to/omni_parse_bench/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/datalab-to/omni_parse_bench/compare/v1.0.0rc1...v1.0.0
[1.0.0rc1]: https://github.com/datalab-to/omni_parse_bench/compare/v0.2.0...v1.0.0rc1
[0.2.0]: https://github.com/datalab-to/omni_parse_bench/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/datalab-to/omni_parse_bench/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/datalab-to/omni_parse_bench/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/datalab-to/omni_parse_bench/releases/tag/v0.1.0
