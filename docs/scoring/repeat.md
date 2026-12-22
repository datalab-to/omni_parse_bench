# `repeat`

<!-- summary:repeat-rules -->
This test asks whether a line appears exactly N times on the page, no fewer and no more.

**Passes:** `Total` twice, output `<p>Total</p><p>Total</p>` (case `rep-pass`).

**Fails:** the same test, output with a third `Total`: an extra copy (case `rep-extra`).

- **Free:** an image description (it is no copy), a footnote mark, a word broken at a line end, a no-break space, and a letter of a script written without spaces beside a copy.
- **Costs an edit:** a text claim spends its `max_diffs` as `present` does (a copy within that budget is counted); a number allows none.
- **Always fails:** one copy too many or too few, a copy only inside a longer word (case `rep-longer-word`), and a number with another separator (case `repn-separator`).
<!-- /summary -->

**Asks:** this line, or this number, appears exactly N times on the page, no fewer and no more; N may be 0, so the test also asks that something is absent. It is the test for loops, duplicated headers,
dropped repeats and a figure merged or invented in a table.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.repeat -->4,933<!-- /count --> (3,836 with a text arg and 1,097 with a number arg).

## How it reads

The test is a chain claim (the same reader and folds as `present`, [reader.md](reader.md)). It folds the gold and the page text, drops the gold's spaces and allows any spacing between its characters, so a space the gold has between letters is charged to no one.
It counts matches that are whole words: no letter or digit may be glued to either end, except one of a script
written without spaces between words (Han, kana, Thai, Lao, Khmer, Myanmar, Tibetan), where no space ends a word, so `一年里的第` counts in `一年里的第一季` (case
rep-cjk-neighbor) while `Тест` does not count in `Тестов` (case rep-cyrillic-glued). Latin, Cyrillic, Greek,
Hebrew, Arabic, Devanagari and every other spaced script glue as before. A text claim counts the copies
within its `max_diffs`, as `present` finds them, and the text is read **without** image descriptions. When the count is not N, it counts
again with each hyphen a line broke after (on the page or in the gold) read kept or dropped, each copy once, and N
copies there pass too, so a hyphenated compound broken at a line end counts (case rep-compound; detail in
[internals.md](../contributors/internals.md#the-hyphen-rule)).

The words of a text-mode group (`\\text`, `\\textbf`, `\\mbox` and the like) in a math span that also holds math are prose wherever they stand (proposition `text_groups_are_prose`, [present-text.md](present-text.md)): each copy of the claim inside one is counted once: where the page's own reading already counts a place in that span (`\\underline{\\text{Marcus Thompson}}`), the span adds only the copies its text groups hold beyond those. `an Armijo rule` and `$a \\xleftarrow{\\text{Armijo conditions}} b$` hold two copies of `Armijo`.

A repeat test with a **number** arg (`{"number": "1,240"}`) counts the copies the way `present` finds one
([present-number.md](present-number.md)): digit for digit, separators as the gold writes them, sign and percent
as in that page, and it takes the same gold (a number that reads as two numbers, `12,5`, is refused when the
test loads). It differs from `present` in what it reads: **line by line** (a block, a table cell and a `<br>`
each end a line, so a space-grouped number is never counted across two cells), **without image descriptions**
(`present` does not read them either), and without the digits a footnote mark (`<sup>2</sup>`, `[2]`) or the numbers a browser
draws for an ordered list would add (but a footnote mark between the groups of a number written with spaces is
kept, so `12 500` is no copy in `12<sup>2</sup> 500`, which `present` reads as two numbers too: case
repn-footnote-between-groups). Only prose has such marks: a bracketed number list in a `<pre>` or `<code>` is a value of the code, so `torch.Size([1, 832, 3, 3])` holds one copy of `832` (case repn-code-brackets), while the same list in a paragraph is a citation and holds none. A gold of plain or space-grouped digits is a copy after or before another
number on its line (`500` in `12 500`, `12` in `12 500`: a space between digit runs is two Quantities, and
`present` finds either; cases repn-group-continued, repn-group-before), but not across a block break. Each
match counts once and matches never overlap; the hyphen reading below does not apply to it. `1,240` and `1240`
are two numbers, so a page that writes a figure both ways holds one copy of each. A copy that `repeat` counts
is always one `present` finds, and so is the number part of a quantity with a currency sign, a percent sign or a unit
(rule `number_in_qty`, [present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)).

**A count of 0.** `count` is a whole number from 0. At 0 the test passes when the content has no copy: the
count above is 0 (cases rep-zero, rep-zero-extra). The proposition is the same count, so a copy is a copy by the same reading
and the content may be of any length: one folded glyph (`☐`, `☒`) is a text, and a checkbox the page draws as an
`<input type="checkbox">` reads as its glyph, so a checked box is a copy of `☒` and none of `☐` (cases rep-zero-input,
rep-zero-other-box). Unlike `absent`, which needs 20 folded characters, a count of 0 needs no minimum
length; and, as at any count, an empty output has no copy, so it passes a test of count 0.

## Rules

<!-- cases:repeat-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a copy in a heading counts: the test cannot tell a printed repeat from a loop | `Total` ×2 | `<h1>Total</h1><p>Total</p>` | pass | `rep-heading-copy` |
| I | a struck copy is a copy on the page as written: plain and struck count two | `Ann Lee` ×2 | `<p>Ann Lee</p><p><s>Ann Lee</s></p>` | pass | `rep-struck-copy-printed` |
| I | and none on the page without it: plain and struck count one | `Ann Lee` ×1 | `<p>Ann Lee</p><p><s>Ann Lee</s></p>` | pass | `rep-struck-copy-out` |
| P | neither reading gives three | `Ann Lee` ×3 | `<p>Ann Lee</p><p><s>Ann Lee</s></p>` | fail | `rep-struck-copy-three` |
| I | a superscript `∗` is a footnote mark in the marks reading of a repeat, and adds no copy: two copies, two expected | `Wells score` ×2 | `<p>Adjusted<sup>∗</sup> HR Wells score and the Wells score again.</p>` | pass | `rep-mark-glyph-copies` (M644) |
| P | and not three | `Wells score` ×3 | `<p>Adjusted<sup>∗</sup> HR Wells score and the Wells score again.</p>` | fail | `rep-mark-glyph-not-three` (M644) |
| I | the same for a number repeated after the mark | `0.067` ×2 | `<p>p<sup>∗</sup> 0.067</p><p>and 0.067</p><p>end</p>` | pass | `rep-mark-glyph-number` (M644) |
| I | a page whose marks-out reading differs in glyphs from the page (math `$\beta$` in a subscript, `[83]` marks) places no window where its letters are not the page's: one copy | `0.067` ×1 | `<p>-SP ($p=0.042$) and SOA<sub>$\beta$PIN</sub>-SP ($p=0.048$). This indicated the involvement of DNA damage as well as angiogenesis [83], as demonstrated by the secondary genotoxicity [21]. Taken together, these findings indicate that exposure to SP, SOA<sub>$\beta$PIN</sub></p><table><tr><td>0.067</td></tr></table><p>The pathways are shown, as is the media exposed to SOA</p>` | pass | `rep-mark-alt-places-on-text` (M645) |
| I | two copies, two expected | `Total` ×2 | `<p>Total</p><p>Total</p>` | pass | `rep-pass` |
| I | letter case | `Total` ×1 | `TOTAL` | pass | `rep-case` |
| P | a space inside a word costs an edit (proposition: space_charged_words) | `Total Due` ×1 | `To tal Due` | fail | `rep-spacing` |
| I | a copy in a table cell | `Total` ×1 | `<table><tr><td>Total</td></tr></table>` | pass | `rep-cell` |
| I | an image description is not a copy | `Total` ×1 | `<p>Total</p><img alt='Total'>` | pass | `rep-alt-ignored` |
| I | a word broken at a line end | `developers` ×1 | `develop- ers` | pass | `rep-line-hyphen` |
| I | a currency sign split from its number by a cell boundary is the gold's blank | `$ 422,091 $ 413,590` ×2 | `<table><tr><td>$</td><td>422,091</td><td>$</td><td>413,590</td></tr><tr><td>$</td><td>422,091</td><td>$</td><td>413,590</td></tr></table>` | pass | `rep-currency-cell-break` |
| B | two blocks read as one line | `Total Due` ×1 | `<p>Total</p><p>Due</p>` | pass | `rep-blocks-glue` |
| B | an underscore, hyphen or full stop is an edge | `Total` ×1 | `Total_x` | pass | `rep-underscore` |
| P | an added sign: a signed number is another Quantity (proposition: qty_atomic) | `4.8` ×1 | `-4.8` | fail | `rep-sign` |
| P | a missing copy | `Total` ×2 | `Total` | fail: `'Total' appears 1x, not 2x` | `rep-missing` |
| P | an extra copy | `Total` ×2 | `<p>Total</p><p>Total</p><p>Total</p>` | fail: `'Total' appears 3x, not 2x` | `rep-extra` |
| P | only inside a longer word | `Total` ×1 | `Totals` | fail | `rep-longer-word` |
| P | a digit glued on | `Total` ×1 | `Total1` | fail | `rep-digit` |
| I | a letter of a script written without spaces beside a copy | `一年里的第` ×2 | `<p>一年里的第一季</p><p>一年里的第二季</p>` | pass | `rep-cjk-neighbor` |
| P | a Hangul letter glued to a copy: Hangul is a spaced script, so it holds the word | `한국` ×1 | `<p>한국어</p>` | fail | `rep-hangul-glued` |
| I | a letter of Thai beside a copy: Thai is written without spaces, so no space ends a word | `ไทย` ×1 | `<p>ไทยแลนด์</p>` | pass | `rep-thai-neighbor` |
| I | a model number in an English line and in a Japanese line | `4284A` ×2 | `<p>LCR meter 4284A</p><p>LCRメータ4284A</p>` | pass | `rep-katakana-model` |
| P | the English line written twice beside the Japanese one | `4284A` ×2 | `<p>LCR meter 4284A</p><p>LCR meter 4284A</p><p>LCRメータ4284A</p>` | fail: `'4284A' appears 3x, not 2x` | `rep-katakana-duplicate` |
| P | a letter of a spaced script glued on | `Тест` ×1 | `Тестов` | fail | `rep-cyrillic-glued` |
| P | a changed character | `Total` ×1 | `Tota1` | fail | `rep-typo` |
| P | only in an image description | `Total` ×1 | `<img alt='Total'>` | fail | `rep-alt-only` |
| P | copies that overlap | `aa` ×1 | `aaaa` | fail | `rep-overlap` |
| I | no copy, none expected: a count of 0 asks that the content is absent, whatever its length | `☐` ×0 | `<p>Total</p>` | pass | `rep-zero` |
| P | a copy where none is expected | `☐` ×0 | `<p>Total ☐</p>` | fail: `'☐' appears 1x, not 0x` | `rep-zero-extra` |
| P | a checked box drawn as an input is a copy of the glyph | `☒` ×0 | `<p><input type='checkbox' checked> Total</p>` | fail | `rep-zero-input` |
| I | a checked box is no copy of the unchecked glyph | `☐` ×0 | `<p><input type='checkbox' checked> Total</p>` | pass | `rep-zero-other-box` |
| I | hyphenated compound broken at a line end | `self-aware` ×1 | `self- aware` | pass | `rep-compound` |
<!-- /cases -->

### Rules for a number

<!-- cases:repeat-number-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | the 12 of a time is a 12 | `12` ×1 | `<p>at 12:30</p>` | pass | `repn-time` |
| B | the 10 of a range is a 10 | `10` ×1 | `<p>10-12</p>` | pass | `repn-range` |
| I | two copies, two expected | `1,240` ×2 | `<p>1,240</p><p>1,240</p>` | pass | `repn-pass` |
| I | a copy in a table cell | `1,240` ×1 | `<table><tr><td>1,240</td></tr></table>` | pass | `repn-cell` |
| I | a no-break space for the gold's space | `12 500` ×1 | `12&nbsp;500` | pass | `repn-space` |
| I | a currency sign before the number: a bare number is found in the number part of a quantity (proposition: number_in_qty) | `1,240.00` ×1 | `$1,240.00` | pass | `repn-currency` |
| I | parentheses around a copy | `4.8` ×1 | `(4.8)` | pass | `repn-parens` |
| I | a full stop after a copy | `5` ×1 | `5.` | pass | `repn-stop` |
| I | an en dash for the minus sign | `-4.8%` ×1 | `–4.8%` | pass | `repn-minus` |
| I | an image description is not a copy | `1,240` ×1 | `<p>1,240</p><img alt='1,240'>` | pass | `repn-alt-ignored` |
| I | a percent sign after the number (proposition: number_in_qty) | `4.8` ×1 | `4.8%` | pass | `repn-percent-extra` |
| B | any place on the page, a page number too | `42` ×1 | `Page 42 of 100` | pass | `repn-context` |
| I | two copies in two cells | `1,240` ×2 | `<table><tr><td>1,240</td><td>1,240</td></tr></table>` | pass | `repn-lines` |
| I | two copies on one line | `1,240` ×2 | `<p>1,240 1,240</p>` | pass | `repn-same-line` |
| I | a footnote mark is not a copy | `2` ×1 | `<p>Revenue<sup>2</sup> was 2</p>` | pass | `repn-footnote-mark` |
| P | a footnote mark between the groups of a number written with spaces is not dropped: the two groups are two numbers, as `present` reads them | `12 500` ×1 | `<p>12<sup>2</sup> 500</p>` | fail | `repn-footnote-between-groups` |
| I | a bracketed number list in code is a value, not a citation | `832` ×1 | `<pre>torch.Size([1, 832, 3, 3])</pre>` | pass | `repn-code-brackets` |
| I | a list's numbers are not copies | `2` ×1 | `<ol><li>a</li><li>b 2</li></ol>` | pass | `repn-list-numbers` |
| I | a space-grouped number in two cells: a cell seam in a row is one blank | `12 500` ×1 | `<table><tr><td>12</td><td>500</td></tr></table>` | pass | `repn-cells-glue` |
| B | three digits after another number on the line: `present` finds them, so repeat counts them | `500` ×1 | `Total 12 500` | pass | `repn-group-continued` |
| B | digits followed by another number on the line: `present` finds them, so repeat counts them | `12` ×1 | `12 500` | pass | `repn-group-before` |
| P | a missing copy | `1,240` ×2 | `1,240` | fail: `'1,240' appears 1x, not 2x` | `repn-missing` |
| P | an extra copy | `1,240` ×2 | `<p>1,240</p><p>1,240</p><p>1,240</p>` | fail: `'1,240' appears 3x, not 2x` | `repn-extra` |
| P | another separator | `1,240` ×1 | `1240` | fail | `repn-separator` |
| P | a thousands comma dropped | `1,000` ×1 | `1000` | fail | `repn-comma-dropped` |
| P | a thousands comma added | `1000` ×1 | `1,000` | fail | `repn-comma-added` |
| P | a point for the comma | `1,000` ×1 | `1.000` | fail | `repn-point-for-comma` |
| P | a trailing zero added | `8.455` ×1 | `8.4550` | fail | `repn-zero-added` |
| P | a trailing zero dropped | `0.50` ×1 | `0.5` | fail | `repn-zero-dropped` |
| P | a digit glued on | `1,240` ×1 | `11,240` | fail | `repn-digit-glued` |
| P | a changed digit | `1,240` ×1 | `1,241` | fail | `repn-digit-changed` |
| P | cut out of a longer decimal | `12.5` ×1 | `12.5.7` | fail | `repn-longer-decimal` |
| P | the sign lost | `-4.8%` ×1 | `4.8%` | fail | `repn-sign-lost` |
| P | a sign the gold lacks | `4.8` ×1 | `-4.8` | fail | `repn-sign-added` |
| P | the percent sign lost | `4.8%` ×1 | `4.8` | fail | `repn-percent-lost` |
| P | only in an image description | `1,240` ×1 | `<img alt='1,240'>` | fail | `repn-alt-only` |
<!-- /cases -->

## Blind spots

- **Any copy counts**, in a heading, a cell or a running header (case rep-heading-copy). The test cannot tell a printed repeat from a loop.
- **Blocks join.** A heading followed by a paragraph that starts with the next word is a copy of the two-word line
  (case rep-blocks-glue).
- **An underscore, hyphen or full stop is an edge**, so `Total_x` holds a `Total` (case rep-underscore), and a
  sign before a number makes another Quantity, so `-4.8` holds no `4.8` (case rep-sign).
- **Image descriptions never count**, in either direction (cases rep-alt-ignored, rep-alt-only).
- **Digits that are not a number count**: a time (`12:30` holds a 12, case repn-time), a range (`10-12`, case repn-range), a
  unit, the digits of LaTeX source (`$10^{3}$` holds no 10, `$x_2$` holds a 2) and a version (`1.2.3` holds no
  `1.2`, but a 3). Choose a number the page does not repeat by chance.
- **A number counts anywhere on the page**, as `present` finds it: a page number or a year is a copy
  (case repn-context), and a percent sign the gold lacks does not stop one (case repn-percent-extra). Choose a
  number of three digits or more, or a decimal, that the page does not repeat by chance.

## Why it fails

The why reads `'gold' appears Nx, not Mx`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:repeat-rules -->
| reason | rule | cases |
|---|---|---|
| `{x} appears {n}x, not {n}x` | [How it reads](#how-it-reads) | `rep-struck-copy-three`, `rep-mark-glyph-not-three`, `rep-spacing`, `rep-sign`, `rep-missing` (+27 more) |
<!-- /why -->

## See also

[present-number.md](present-number.md), [internals.md](../contributors/internals.md#the-hyphen-rule), [no_excess_repeats.md](no_excess_repeats.md).
