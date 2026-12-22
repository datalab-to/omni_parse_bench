# `no_invented_text`

<!-- summary:invented -->
This test asks whether the output holds a long stretch of text that the page does not print.

**Passes:** the page's two sentences, output as printed (case `ni-faithful`).

**Fails:** the same page with a sentence the page does not hold added (case `ni-invented-sentence`).

- **Free:** order (blocks in any order), markup, text left out, a figure's text, a table's cells (under the text scope), a misread letter in running text, and an invented stretch shorter than 40 content cells.
- **Costs an edit:** nothing: a changed cell uncovers only the cells no clean run of ten the page holds passes through.
- **Always fails:** a stretch of 40 content cells or more (letters and digits) that the page's text does not hold.
<!-- /summary -->

**Asks:** the output writes nothing the page does not hold, over a stretch of 40 content cells (letters and digits) or more, in the test's scope: the page outside its tables and figures (`text`, the default) or its tables (`table`).
It is the test for a model that makes text up: it needs the page's full text and the strings the page prints that
the text lacks, not a list of the passages to watch.

**Propositions:** [A page invents text when a run of its content cells lies in no covered window](laws.md#a-page-invents-text-when-a-run-of-its-content-cells-lies-in-no-covered-window); [The text guards judge the page outside figure regions](laws.md#the-text-guards-judge-the-page-outside-figure-regions). This page says how the reader gives the test its cells; the propositions say what it asks.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.no_invented_text -->271<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [A table guard is the text guard run on the cells](laws.md#a-table-guard-is-the-text-guard-run-on-the-cells).


**Struck text.** A struck run in the output (`<del>`, `<s>`, `<strike>`, strike-overlay letters), of any length, is optional, as for `present` (the rule is stated in [reader.md](reader.md) "Who reads how"): a window of the output is held when the page holds it as it is or without its struck characters (case ni-struck-short).

## Gold example

```json
{"test_type": "no_invented_text", "output_type": "html", "derivation": "text_layer", "tags": [],
 "args": {"content": {"text": "The page's complete text."},
          "extra": [{"text": "A string the page prints that the text lacks."}]},
 "settings": {"scope": "text", "run": 40, "min_span": 10, "edit_rate": 10}}
```

- `content`: everything the page prints, in any order. A text arg with `max_diffs` 0, no `place`, no `exact_case`,
  and at least one letter or digit.
- `extra`: a list, possibly empty, of strings the page prints that `content` does not hold: table cells, headings
  and captions of the publisher's markup. The same kind of arg as `content`. A string with fewer than two letters,
  or whose letters `content` already holds, adds nothing, so a list that repeats `content` is harmless.
- `scope` (setting): `text`, the default, judges the text outside tables; `table` judges the cells of tables.
  A page with a table has one test of each scope.
- `run`, `min_span`, `edit_rate` (settings, optional): the three numbers of the proposition, whole numbers of 1 or more.
  `run` is the fewest content cells in a row that no covered run holds, which are invented text (40); `min_span`
  the content cells of a covered run inside a unit (10); `edit_rate` (10) is read for the test record and no longer
  changes a verdict; `min_span` is at most `run`. A test that names none reads with the numbers in
  brackets, which the benchmark was tuned with ("Why these numbers"); a test that names them as they are reads
  as one that does not.

## How it reads

**The page and the output.** The page is the gold read by the one reader: `content`, then each `extra` string
(a block of its own) that has two or more content cells. The output is read the same way, outside figure regions (a
`<figure>` is read for its `<figcaption>` only), without image descriptions. A *content cell* is a letter or a digit
with its combining marks; a number is one atom, so an invented number is invented text.

**The rule.** The roles of `present` are swapped: the claim is the output, and the page is the gold. A cell of the
output is **covered** when it lies in a run of `n = min(min_span, the unit's content cells)` consecutive content
cells of one unit (a block of text or a table cell) that the chain finds equal (cost 0, the equality of `present` at
folded), cell by cell and in order, to `n` consecutive content cells of the page. Blanks, symbols, output-only
optional cells and marks are passed over on both sides; a number is an atom. The test fails when some **`run`**
consecutive content cells of the output are uncovered; an output with no content cell passes.

**Errors.** A changed, missing or extra cell uncovers only the cells that no clean run of `n` holds: one misread
letter in running text leaves the letter alone uncovered, and only changes in every fewer than `min_span` cells (or
invented text) leave `run` cells uncovered in a row. A unit with fewer than `min_span` content cells is covered only
as a whole, by an exact copy. A vowelled cluster differs from the bare letter, as it does for `present`.

**The work.** The page's runs of `n` cells are indexed once by the classes of cells the chain finds equal, and each
unit is read once: the work is linear in the output and the page, counted as `invented_index_cells` and
`invented_gram_cells`.

- The order never matters (a run is found wherever it stands in the gold), a covered cell ends a run, and runs
  chain across consecutive units: two invented cells of 25 cells make a run of 50.
- A short unit is covered only as a whole: a short heading the gold prints verbatim is not invented, and a short
  invented heading is (proposition "A page invents text when a run of its content cells lies in no covered window").
- A passage of the page written twice is covered both times: `no_excess_repeats` is the test for a repeat.
- Struck text, footnote marks and list numbers are skippable cells of the reader: nothing is read twice.

## Rules

What the test ignores:

<!-- cases:invented-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | Arabic yeh and kaf written the Persian way are the same letters (proposition arabic_joining, as `present` reads them) | `كتاب` twelve times | `<p>کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب </p>` | pass | `ni-arabic-kaf` |
| I | a Malayalam chillu written as consonant, virama and joiner is the atomic chillu | `മൺ വൻ` twelve times | `<p>മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ </p>` | pass | `ni-chillu` |
| I | a variation selector is no text | `Total due now` eight times | `<p>Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now </p>` | pass | `ni-variation-selector` |
| I | a short struck run glued into a word is optional, as `present` reads it (proposition struck_is_optional) | `Smith` twenty times | `<p>Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th </p>` | pass | `ni-struck-short` (M534) |
| I | a struck run the gold writes is held either way: the page as it is or without the run | `Smithx` twenty times | `<p>Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> Smith<del>x</del> </p>` | pass | `ni-struck-either` |
| I | a Greek letter written as a TeX command is the letter, as `present` reads math as text | `α level` twenty times | `<p>$\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level $\alpha$ level </p>` | pass | `ni-math-alpha` |
| I | a capital Greek letter written as a TeX command | `Δ level` twenty times | `<p>$\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level $\Delta$ level </p>` | pass | `ni-math-delta` |
| I | a unit set in `\mathrm` | `kg level` twenty times | `<p>$\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level $\mathrm{kg}$ level </p>` | pass | `ni-math-unit` |
| I | a Greek letter in `$$..$$`, as `present` reads it | `α level` twenty times | `<p>$$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level $$\alpha$$ level </p>` | pass | `ni-math-display` |
| I | a Greek letter in `\(..\)`, as `present` reads it | `α level` twenty times | `<p>\(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level \(\alpha\) level </p>` | pass | `ni-math-paren` |
| I | a Greek letter in `\[..\]`, as `present` reads it | `α level` twenty times | `<p>\[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level \[\alpha\] level </p>` | pass | `ni-math-bracket` |
| I | the page as printed | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-faithful` |
| I | its blocks in another order | the page's two sentences | `<p>Members asked for a second estimate before the vote.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p>` | pass | `ni-reordered` |
| I | spacing, case and markup | the page's two sentences | `<p><b>THE COMMITTEE</b> met  on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-markup` |
| I | a table's cells in another order than the page's text | the page's two sentences and its table's two cells | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Replacement of the roof membrane over the east wing</td></tr><tr><td>Annual maintenance of the heating plant, boilers and the pumps</td></tr></table>` | pass | `ni-cells-any-order` |
| I | the same cells flattened to paragraphs | the page's two sentences and its table's two cells | `<p>Annual maintenance of the heating plant, boilers and the pumps</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Replacement of the roof membrane over the east wing</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-flattened` |
| I | a cell the page prints but its text layer lacks, given as an extra string | the page's two sentences, extra `Annual maintenance of the heating plant, boilers and the pumps` | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Annual maintenance of the heating plant, boilers and the pumps</td></tr></table>` | pass | `ni-extra` |
| I | a cell with one letter misread in ten | the page's two sentences and its table's cell | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Annual maintenance of the heating plant, boilers and the pumpe</td></tr></table>` | pass | `ni-ocr-cell` |
| I | text left out (other tests miss it), up to three quarters of it | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p>` | pass | `ni-dropped` |
| I | an invented sentence of 21 letters | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Prices rise in the spring.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-short-invented` |
| I | a figure's text is not read | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><figure><p>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</p><figcaption>Figure 1.</figcaption></figure>` | pass | `ni-figure` |
| I | an image description is not read | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><img alt='The harbour authority will install floating pontoons along the northern quay before the summer festival begins.'>` | pass | `ni-alt` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:invented-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | text left out costs nothing while a quarter of the page's letters is there | a page of two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p>` | pass | `ni-left-out` |
| P | invented numbers: a number is read as the cells it holds | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993 16,402 7,718,350 2,240.65 31,775,009</p>` | fail | `ni-invented-number` |
| B | a passage of the page written twice or three times | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-copied` |
| B | invented text cut into pieces of fewer than 40 letters, each between blocks the page holds | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The harbour authority will install</p><p>Members asked for a second estimate before the vote.</p><p>floating pontoons along the northern</p><p>Members asked for a second estimate before the vote.</p><p>quay before the summer festival begins</p>` | pass | `ni-spread` |
<!-- /cases -->

What it penalizes:

<!-- cases:invented-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a faithful output against a text layer that garbles every vowel: the letters are unsupported | `Rxvxnxx fxr thx nxrthxrn dxstrxct wxs flxt xn thx lxst qxxrtxr xf thx yxxr xnd thx xxtlxxk xs stxxdy` | `<p>Revenue for the northern district was flat in the last quarter of the year and the outlook is steady</p>` | fail | `ni-garbled-layer` |
| I | nothing written: nothing invented | the page's two sentences | `""` | pass | `ni-empty` |
| B | a few words of a page: how little is written decides nothing, as nothing is invented | the page's two sentences | `<p>The committee met on Monday.</p>` | pass | `ni-few-words` |
| P | an invented sentence of 90 letters | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><p>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</p>` | fail: `95 content cells in a row that the page's text does not hold: 'The harbour authority will install float'` | `ni-invented-sentence` |
| P | an invented sentence before the page | the page's two sentences | `<p>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | fail | `ni-invented-first` |
| P | invented cells of 25 letters each add up across the table, read under the table scope | the page's two sentences, scope `table` | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td></tr></table>` | fail | `ni-invented-cells` |
| B | the same invented cells under the text scope: a table is judged by the table scope's copy of the test | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td></tr></table>` | pass | `ni-invented-cells-text-scope` |
| P | an invented caption: a figure's caption is read | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><figure><p>x</p><figcaption>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</figcaption></figure>` | fail | `ni-invented-caption` |
| B | a passage written twice in one block: the page holds it, and `no_excess_repeats` is the test for a repeat | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown. The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-copied-in-block` |
| P | a page of other text: the language of another page | the page's two sentences | `<p>Quarterly figures for the northern district show steady growth in tourism, fishing and the ferry trade.</p>` | fail | `ni-all-different` |
<!-- /cases -->

## Empty output

An output with no content cell passes, a blank page or not (case ni-empty): nothing written is nothing invented
(README "Empty output"). So does an output of a few words of the page (case ni-few-words): how little is written
decides nothing here, and `present` and `order` tests see what is left out. A `page_near_empty` test on the page
changes nothing.

## Building a test

- **Give the page's complete text as `content`**, in any order: a text layer serves, because the test counts
  letters that the page holds, not what is missing. Give the publisher's cells, headings and captions that the
  layer lacks as `extra`.
- **Leave out pages whose text is pixels.** A page with an image holding text the output may read (a scan, a
  figure of lettering the layer lacks) makes a faithful output fail. Pages whose PDF holds an image object were
  left out in the development measurement.

## Blind spots

- **Invented text of fewer than about 40 letters passes** (case ni-short-invented), and so does a longer one cut
  into pieces of fewer than 40 letters by text the page holds (case ni-spread).
- **A table is another scope's** (case ni-invented-cells-text-scope): the text scope does not read tables, so
  invented cells fail only the test of scope `table` (case ni-invented-cells).
- **A copy of the page's own text passes** (cases ni-copied, ni-copied-in-block): the text is held, in another
  block or in the same one. `no_excess_repeats` is the test for a passage written twice.
- **Text left out costs nothing** (cases ni-left-out, ni-few-words); `present` and `order` tests see it.
- **Stray words in neighbouring short blocks add up.** A word or a few letters that the output adds in each of
  several adjacent short lines or cells leaves up to 9 letters of each line uncovered (the aligner covers stretches
  of 10 letters or more) and the letters of adjacent blocks chain, so a faithful output with a stray word in every
  line of a column can fail. A held block between them ends the run. No case: a six-line column with a
  stray word of up to 9 letters in each line did not fail in the probe, so the bound is not shown.
- **A garbled text layer** can fail a faithful output: letters the page prints that the layer holds differently
  are unsupported (case ni-garbled-layer: a layer that garbles every vowel).

## Why it fails

The why reads `<n> content cells in a row that the page's text does not hold: <the first 40 characters of them>`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:invented -->
| reason | rule | cases |
|---|---|---|
| `{n} content cells in a row that the page's text does not hold: {x}` | [How it reads](#how-it-reads) | `ni-invented-number`, `ni-garbled-layer`, `ni-invented-sentence`, `ni-invented-first`, `ni-invented-cells` (+2 more) |
<!-- /why -->

## See also

[no_excess_repeats.md](no_excess_repeats.md), [present-text.md](present-text.md#numbers-are-exact), [README.md](README.md#empty-output).
