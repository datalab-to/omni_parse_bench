# `present` with a number arg

**Asks:** this number appears somewhere on the page, digit for digit and separator for separator, as the gold
writes it, with its sign and its percent sign or unit.

Family: text. Reads: `html`. Tests in the dataset: 323.

## How it reads

The number is read as a `text` arg of no budget is: on the chain at Words ([chain.md](chain.md),
[reader.md](reader.md)), so a quantity, its
sign, its unit or percent sign and its edges are read one way in both. A space of any width counts as a space.
A number found anywhere counts: its row, label and place are not checked.

## How the gold is read

A gold that is ambiguous is refused when the dataset is loaded, so no test in the dataset has one. The reading
decides only whether a gold loads; the page must still write the gold's separators.
The number-arg parser requires a leading digit, so `.79` and `·79` are not accepted as number golds. A
text arg can compare these forms; the page's text fold recognizes a leading raised decimal point.

<!-- cases:number-gold -->
| rule | input | reads as | case |
|---|---|---|---|
| one `.`: a decimal point | `12.5` | `12.5` | `gold-point` |
| a decimal without a leading digit | `.79` | `refused` | `gold-leading-point` |
| a raised decimal without a leading digit | `·79` | `refused` | `gold-leading-middot` |
| one `.`: any number of decimals | `1.2345678` | `1.2345678` | `gold-point-long` |
| one `.` and three digits: a decimal point too | `1.240` | `1.240` | `gold-point-three` |
| one `,` and three digits: a thousands mark | `1,240` | `1240` | `gold-comma-three` |
| the same after `0`: a decimal comma | `0,250` | `0.250` | `gold-comma-zero` |
| one `,` and one or two digits: ambiguous, it may be two numbers | `16,17` | `refused` | `gold-comma-short` |
| one `,` and four or more digits: a decimal comma | `1,2345` | `1.2345` | `gold-comma-long` |
| two kinds of separator: the last is the decimal point | `1.240,5` | `1240.5` | `gold-two-seps` |
| a sign and a percent | `-4.8%` | `-4.8%` | `gold-sign-percent` |
<!-- /cases -->

## Rules

What the test ignores:

<!-- cases:number-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a no-break or narrow space for the gold's space | `1 240` | `1&nbsp;240` | pass | `num-space-width` |
| I | a space before `%` | `-4.8%` | `-4.8 %` | pass | `num-percent-space` |
| I | digits split by a superscript: a raised digit is the plain digit (Hunter 2026-12-02, Option 1) | `42` | `<p>4<sup>2</sup></p>` | pass | `num-exponent` |
| I | a minus sign or an en dash for `-` | `-4.8%` | `–4.8%` | pass | `num-minus` |
| I | parentheses around it | `4.8` | `(4.8)` | pass | `num-parens` |
| I | a full stop after it | `5` | `5.` | pass | `num-stop` |
| I | spaced digits in math | `42` | `$$4 2$$` | pass | `num-latex` |
| I | a footnote marker after it | `42` | `<p>42<sup>1</sup></p>` | pass | `num-sup` |
| I | a footnote marker before it | `-4.8` | `<p><sup>1</sup>-4.8</p>` | pass | `num-sup-before` |
| I | a full stop or comma, then a word | `12.5` | `12.5. Next, 12.5, then` | pass | `num-stop-decimals` |
| I | leaders before a negative | `-4.8` | `Total ....... -4.8` | pass | `num-leaders` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:number-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a hyphen after a word is not a sign | `3` | `COVID-3` | pass | `num-word-hyphen` |
| B | any place on the page | `42` | `Page 42 of 100` | pass | `num-context` |
<!-- /cases -->

A space groups digits, and the test does not tie a number to its line: `500` is found in `12 500`. A number
written with a space is not found across two table cells: `12 500` is not found where `12` ends one cell and
`500` starts the next. A `repeat` test with a number counts line by line and refuses `500` in `12 500`
([repeat.md](repeat.md)).

What it penalizes:

<!-- cases:number-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a changed digit | `-4.8%` | `-4.9%` | fail: `[chain] '-4.8%' not found within 0 edits at Words` | `num-digit` |
| P | a thousands separator dropped | `1,240` | `1240` | fail: `[chain] '1,240' not found within 0 edits at Words` | `num-thousands-none` |
| P | a thousands separator added | `1240` | `1,240` | fail | `num-thousands-added` |
| P | a space for the gold's `,` | `1,240` | `1 240` | fail | `num-thousands-space` |
| P | a `.` for the gold's `,` | `1,240` | `1.240` | fail | `num-thousands-dot` |
| P | a decimal comma for the gold's point | `12.5` | `12,5` | fail | `num-decimal-comma` |
| P | a digit continues it | `123` | `1234` | fail | `num-longer` |
| P | a number before it | `1,240` | `21,240` | fail | `num-longer-before` |
| P | an extra decimal | `12.5` | `12.50` | fail | `num-decimals-extra` |
| P | lost decimals | `1,240.00` | `1,240` | fail | `num-decimals-lost` |
| P | a fraction after a whole gold | `12` | `12.5` | fail | `num-fraction-after` |
| P | a separator and a digit after the decimals | `12.5` | `12.5.7` | fail | `num-tail` |
| P | a dropped leading zero | `0.5` | `.5` | fail | `num-leading-zero` |
| P | a lost sign | `-4.8%` | `4.8%` | fail: `[chain] '-4.8%' not found within 0 edits at Words` | `num-sign-lost` |
| P | an added sign | `4.8` | `-4.8` | fail: `[chain] '4.8' not found within 0 edits at Words` | `num-sign-added` |
| P | a lost percent sign | `4.8%` | `4.8` | fail: `[chain] '4.8%' not found within 0 edits at Words` | `num-percent-lost` |
| P | parentheses are not a minus | `-4.8` | `(4.8)` | fail | `num-parens-negative` |
| P | a minus written as a hyphen after a word | `-19` | `COVID-19` | fail | `num-word-sign` |
| P | digits split by a space inside a group | `1,240` | `1 2 40` | fail | `num-split` |
| P | digits of another script | `42` | `٤٢` | fail | `num-script` |
| P | a currency sign: a quantity is matched whole (law: qty_atomic) | `1,240.00` | `$1,240.00` | fail | `num-currency` |
| P | letters glued to it make one word (law: word_edges) | `123` | `x123y` | fail | `num-letters` |
| P | a percent sign the gold lacks: a quantity is matched whole (law: qty_atomic) | `4.8` | `4.8%` | fail | `num-percent-extra` |
<!-- /cases -->

## Blind spots

- **Context-free.** The number may be in the wrong row, a footer or another table (case num-context).
- **A hyphen after a word is not a sign.** A `-` after a letter or digit is a hyphen: `3` is found in `COVID-3`
  and `-19` is not found in `COVID-19` (cases num-word-hyphen, num-word-sign).
- **Separators are strict, not read.** The same number written in another style fails: gold `1,240` fails on
  `1240`, `1 240` or `1.240`, and gold `1240` fails on `1,240` (cases num-thousands-none, num-thousands-added).
- **A quantity is read whole.** Letters glued to the digits, a unit, a percent sign or a currency sign make a
  different quantity, so a bare number fails on a page that writes it with one (`4.8` on `4.8%`, `4.8 kg`,
  `$4.8`, `(4.8%)`; `123` on `x123y`; `1,240.00` on `$1,240.00`). One space or no-break space inside a quantity is
  no edit either way (`-4.8%` on `-4.8 %`, `$45` on `$ 45`, `4.8 kg` on `4.8kg`).
- **Percent and parentheses.** A lost or an added percent sign fails. Parentheses around a bare number are free,
  and never make it negative (cases num-parens, num-percent-lost, num-parens-negative).

A text arg that holds a number is a different test: it has a digit edge, and its numbers are exact at any
budget, signs included, but a budget still pays for a unit such as `%` for `‰`
([present-text.md](present-text.md#numbers-are-exact)).

## See also

[present-text.md](present-text.md), [repeat.md](repeat.md), [reader.md](reader.md).
