# `present` with a number arg

**Asks:** this number appears somewhere on the page, digit for digit and separator for separator, with its sign
and, if the gold has one, its percent sign. 323 tests; family text; reads `html`.

The test looks for the gold's digits and separators, as the gold writes them, in the folded page text (math read
as text). A space of any width counts as a space. A match is never preceded by a digit, nor followed by a digit
or by a dot or comma and a digit. A number found anywhere counts: its row, label and place are not checked.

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
| I | a currency sign (rewrite, R19: a currency sign binds like a unit, so this fails) | `1,240.00` | `$1,240.00` | pass | `num-currency` |
| I | a space before `%` (also at budget 0 on the chain, R19: one space inside a quantity is free both ways) | `-4.8%` | `-4.8 %` | pass | `num-percent-space` |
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
| B | letters glued to it | `123` | `x123y` | pass | `num-letters` |
| B | a hyphen after a word is not a sign | `3` | `COVID-3` | pass | `num-word-hyphen` |
| B | any place on the page | `42` | `Page 42 of 100` | pass | `num-context` |
| B | a percent sign the gold lacks (rewrite, R12: a percent sign or unit after a number is part of it, so this fails) | `4.8` | `4.8%` | pass | `num-percent-extra` |
<!-- /cases -->

A space groups digits, and the test does not tie a number to its line: `500` is found in `12 500`, and `12 500`
is found where `12` ends one table cell and `500` starts the next. A `repeat` test with a number counts line by
line and refuses both ([repeat.md](repeat.md)); `present` is unchanged.

What it penalizes:

<!-- cases:number-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a changed digit | `-4.8%` | `-4.9%` | fail: `'-4.8%' not found digit-for-digit` | `num-digit` |
| P | a thousands separator dropped | `1,240` | `1240` | fail: `'1,240' not found digit-for-digit` | `num-thousands-none` |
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
| P | a lost sign | `-4.8%` | `4.8%` | fail: `'-4.8%' present but sign lost` | `num-sign-lost` |
| P | an added sign | `4.8` | `-4.8` | fail: `'4.8' present but sign added` | `num-sign-added` |
| P | a lost percent sign | `4.8%` | `4.8` | fail: `'4.8%' present but percent lost` | `num-percent-lost` |
| P | parentheses are not a minus | `-4.8` | `(4.8)` | fail | `num-parens-negative` |
| P | a minus written as a hyphen after a word | `-19` | `COVID-19` | fail | `num-word-sign` |
| P | digits split by a space inside a group | `1,240` | `1 2 40` | fail | `num-split` |
| P | digits split by a superscript | `42` | `<p>4<sup>2</sup></p>` | fail | `num-exponent` |
| P | digits of another script | `42` | `٤٢` | fail | `num-script` |
<!-- /cases -->

## Blind spots

- **Context-free.** The number may be in the wrong row, a footer or another table (case num-context).
- **Letters are not an edge.** `123` is found in `x123y` (case num-letters). A `-` after a letter or digit is a
  hyphen, not a sign: `3` is found in `COVID-3` and `-19` is not found in `COVID-19` (cases num-word-hyphen,
  num-word-sign).
- **Separators are strict, not read.** The same number written in another style fails: gold `1,240` fails on
  `1240`, `1 240` or `1.240`, and gold `1240` fails on `1,240` (cases num-thousands-none, num-thousands-added).
- **With the rewrite's switches on (R12, R17, R19)** the number argument is read by the same reader and chain as a
  text argument. A bare number fails on a page that writes it with a percent sign, a unit or a currency sign
  (`4.8` on `4.8%`, `4.8 kg`, `$4.8`, `(4.8%)`), and one space or no-break space inside a quantity is no edit
  either way (`-4.8%` on `-4.8 %`, `$45` on `$ 45`, `4.8 kg` on `4.8kg`). The rows above that say otherwise
  describe the scorer with the switches off.
- **Percent and parentheses are one-way.** An added percent sign is free; a lost one fails. Parentheses never make
  a number negative (cases num-percent-extra, num-percent-lost, num-parens-negative).

A text arg that holds a number is a different test: it has a digit edge, and its numbers are exact at any
budget, signs included, but a budget still pays for a unit such as `%` for `‰`
([present-text.md](present-text.md#numbers-are-exact)).
