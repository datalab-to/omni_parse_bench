# `no_invented_text`

<!-- summary:invented -->
This test asks whether the output holds a long stretch of text that the page does not print.

**Passes:** the page's two sentences, output as printed (case `ni-faithful`).

**Fails:** the same page with a sentence the page does not hold added (case `ni-invented-sentence`).

- **Free:** order (blocks and table cells in any order), markup, text left out, a figure's text, a cell with one letter in ten misread, and an invented stretch shorter than 40 letters.
- **Costs an edit:** one edit per ten letters of a block or cell of up to 80 letters, in matching it to the page's text.
- **Always fails:** a stretch of 40 letters or more that the page's text does not hold, and an output with fewer than a quarter of the page's letters.
<!-- /summary -->

**Asks:** the output writes nothing the page does not hold, over a stretch of 40 letters or more.
It is the test for a model that makes text up: it needs the page's full text and the strings the page prints that
the text lacks, not a list of the passages to watch.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.no_invented_text -->542<!-- /count -->.


**Struck text.** A struck run in the output (`<del>`, `<s>`, `<strike>`, strike-overlay letters), of any length, is optional, as for `present` (the rule is stated in [reader.md](reader.md) "Who reads how"): the output is read with and without it, and either reading may hold the claim (case ni-struck-short).

## Gold example

```json
{"test_type": "no_invented_text", "output_type": "html", "derivation": "text_layer", "tags": [],
 "args": {"content": {"text": "<the page's complete text>", "max_diffs": 0},
          "extra": [{"text": "<a string the page prints that the text lacks>", "max_diffs": 0}]},
 "settings": {}}
```

- `content`: everything the page prints, in any order. A text arg with `max_diffs` 0, no `place`, no `exact_case`,
  and at least one letter. Only its letters are read.
- `extra`: a list, possibly empty, of strings the page prints that `content` does not hold: table cells, headings
  and captions of the publisher's markup. The same kind of arg as `content`. A string with fewer than two letters,
  or whose letters `content` already holds, adds nothing, so a list that repeats `content` is harmless.
  No settings.

## How it reads

**The support.** The page's letters are the letters of `content`, followed by the letters of each `extra` string
that has two or more of them and does not already occur in the letters of `content` (each once). A letter is a
character that is alphabetic or a combining mark, after NFKC and case folding; A math span is read as the letters it renders, as `present` reads math as text (`$\alpha$` is α, `$\mathrm{kg}$` is kg; cases ni-math-alpha, ni-math-delta, ni-math-unit); LaTeX commands outside a span that renders are
removed first. Digits, spaces and punctuation are not letters, so the test does not see numbers.

**The output.** The text view, split into its blocks and table cells, with each `<figure>` replaced by its
`<figcaption>` (the figure's other text is not read), and image descriptions not read. Each block or cell is
reduced to its letters; one with none is dropped.

**The rule.** A block or cell of at most 80 letters is *held* when its letters occur in the support, or within one
edit per ten letters of it (an edit is a letter changed, added or left out). Any other block or cell, and a short
one that is not held, is aligned against the support: its letters are matched to stretches of the support by
5-letter seeds (a seed that occurs in 24 places or fewer), extended while the match scores (+1 for a letter that
agrees, -2 for one that differs, stopping 8 below the best), and a stretch of 10 letters or more is covered; each
place of the support covers one stretch. The letters left uncovered, and the letters of a cell that is not held,
are *unsupported*. Unsupported letters add up across consecutive blocks and cells, and a held cell or covered
text ends the run. The test fails when the longest run is **40 letters or more**, and when the output has fewer
than **a quarter** of the letters of `content` (an output with no text fails).

- The order never matters: a block, a cell and a stretch of the support are matched wherever they stand (cases
  ni-reordered, ni-cells-any-order, ni-flattened).
- Cells are the unit of a table: the support need not hold a table's cells in the order the output writes them,
  and a cell the text layer lacks is given as an `extra` string (case ni-extra).
- A misread letter costs nothing in a cell of ten letters or more, up to one per ten (case ni-ocr-cell).
- Unsupported cells add up: two invented cells of 25 letters make a run of 50 (case ni-invented-cells).
- Within one block each place of the page's text covers one stretch, so a passage of 40 letters or more written
  twice in the same block fails on its second copy (case ni-copied-in-block), while copies in blocks of their own
  pass (case ni-copied).
- A figure's text is not read, and its caption is (cases ni-figure, ni-invented-caption); an image description is
  not read (case ni-alt).

**Why 40 and 80.** Both were chosen on development pages, with born-digital pages' text layers as the support:
40 is the shortest run that kept the penalty of an output judged correct under 2%, and shorter runs fail
faithful outputs whose text layer is garbled, whose figures print lettering the output also writes, or whose
tables use another notation than the layer. A block or cell of up to 80 letters is matched whole because a
table's cells, headings and running heads are short, and the aligner needs a stretch of 10 letters to cover.
The test does not detect inserted text shorter than about 40 letters, numbers, or copies of the page's own text
(Blind spots).

## Rules

What the test ignores:

<!-- cases:invented-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | Arabic yeh and kaf written the Persian way are the same letters (law arabic_joining, as `present` reads them) | `كتاب` twelve times | `<p>کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب کتاب </p>` | pass | `ni-arabic-kaf` |
| I | a Malayalam chillu written as consonant, virama and joiner is the atomic chillu | `മൺ വൻ` twelve times | `<p>മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ മണ്‍ വന്‍ </p>` | pass | `ni-chillu` |
| I | a variation selector is no text | `Total due now` eight times | `<p>Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now Total️ due now </p>` | pass | `ni-variation-selector` |
| I | a short struck run glued into a word is optional, as `present` reads it (law struck_is_optional) | `Smith` twenty times | `<p>Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th Smi<del>x</del>th </p>` | pass | `ni-struck-short` (M534) |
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
| B | invented numbers: digits are not read | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993 16,402 7,718,350 2,240.65 31,775,009</p>` | pass | `ni-invented-number` |
| B | a passage of the page written twice or three times | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | pass | `ni-copied` |
| B | invented text cut into pieces of fewer than 40 letters, each between blocks the page holds | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>The harbour authority will install</p><p>Members asked for a second estimate before the vote.</p><p>floating pontoons along the northern</p><p>Members asked for a second estimate before the vote.</p><p>quay before the summer festival begins</p>` | pass | `ni-spread` |
<!-- /cases -->

What it penalizes:

<!-- cases:invented-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a faithful output against a text layer that garbles every vowel: the letters are unsupported | `Rxvxnxx fxr thx nxrthxrn dxstrxct wxs flxt xn thx lxst qxxrtxr xf thx yxxr xnd thx xxtlxxk xs stxxdy` | `<p>Revenue for the northern district was flat in the last quarter of the year and the outlook is steady</p>` | fail | `ni-garbled-layer` |
| I | nothing written: nothing invented | the page's two sentences | `""` | pass | `ni-empty` |
| P | a few words of a page: under a quarter of its letters | the page's two sentences | `<p>The committee met on Monday.</p>` | fail: `no output: 23 letters, under a quarter of the page's 118` | `ni-few-words` |
| P | an invented sentence of 90 letters | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><p>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</p>` | fail: `95 letters in a row that the page's text does not hold: 'theharbourauthoritywillinstallfloatingpo'` | `ni-invented-sentence` |
| P | an invented sentence before the page | the page's two sentences | `<p>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</p><p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | fail | `ni-invented-first` |
| P | invented cells of 25 letters each add up across the table | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td></tr></table>` | fail | `ni-invented-cells` |
| P | an invented caption: a figure's caption is read | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p><figure><p>x</p><figcaption>The harbour authority will install floating pontoons along the northern quay before the summer festival begins.</figcaption></figure>` | fail | `ni-invented-caption` |
| P | a passage of 40 letters or more written twice in one block: each place of the text covers one stretch of a block | the page's two sentences | `<p>The committee met on Monday to review the budget and the plans for the new library downtown. The committee met on Monday to review the budget and the plans for the new library downtown.</p><p>Members asked for a second estimate before the vote.</p>` | fail | `ni-copied-in-block` |
| P | a page of other text: the language of another page | the page's two sentences | `<p>Quarterly figures for the northern district show steady growth in tourism, fishing and the ferry trade.</p>` | fail | `ni-all-different` |
<!-- /cases -->

## Empty output

An output with no letter at all passes, a blank page or not (case ni-empty): nothing written is nothing invented
(README "Empty output"). An output with some letters but fewer than a quarter of the page's fails (case
ni-few-words): the test needs a reading to check, and a few words of a page are not one. A `page_near_empty` test on
the page changes nothing.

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
- **Numbers are not read** (case ni-invented-number): digits are not letters.
- **A copy of the page's own text passes** (case ni-copied): the text is held. `no_excess_repeats` is the test
  for a passage written twice.
- **Text left out costs nothing** (case ni-left-out) until the output falls under a quarter of the page's letters; `present` and
  `order` tests see it.
- **Stray words in neighbouring short blocks add up.** A word or a few letters that the output adds in each of
  several adjacent short lines or cells leaves up to 9 letters of each line uncovered (the aligner covers stretches
  of 10 letters or more) and the letters of adjacent blocks chain, so a faithful output with a stray word in every
  line of a column can fail. A held block between them ends the run. No case: a six-line column with a
  stray word of up to 9 letters in each line did not fail in the probe, so the bound is not shown.
- **A garbled text layer** can fail a faithful output: letters the page prints that the layer holds differently
  are unsupported (case ni-garbled-layer: a layer that garbles every vowel).

## Why it fails

The why reads `<n> letters in a row that the page's text does not hold: <the first 40 of them>`, or `no output: <n>
letters, under a quarter of the page's <n>`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:invented -->
| reason | rule | cases |
|---|---|---|
| `{n} letters in a row that the page's text does not hold: {x}` | [How it reads](#how-it-reads) | `ni-garbled-layer`, `ni-invented-sentence`, `ni-invented-first`, `ni-invented-cells`, `ni-invented-caption` (+2 more) |
| `no output: {n} letters, under a quarter of the page's {n}` | [How it reads](#how-it-reads) | `ni-few-words` |
<!-- /why -->

## See also

[no_excess_repeats.md](no_excess_repeats.md), [verbatim.md](verbatim.md), [README.md](README.md#empty-output).
