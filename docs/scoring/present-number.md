# `present` with a number arg

<!-- summary:number -->
This test asks whether a number appears on the page, digit for digit and separator for separator.

**Passes:** gold `677`, output `$677` (case `num-qty-currency`).

**Fails:** gold `677`, output `6770`: a digit continues the number (case `num-qty-longer-after`).

- **Free:** a currency sign, a percent sign or a unit beside the number, parentheses around it, a no-break space for a space, a footnote marker before it, and any place on the page (case `num-context`).
- **Costs an edit:** nothing: a number arg has no edit budget.
- **Always fails:** another digit before or after the number (case `num-qty-longer-after`), a fraction or a thousands group added, and a minus sign before it (case `num-qty-minus`).
<!-- /summary -->

**Asks:** this number appears somewhere on the page, digit for digit and separator for separator, as the gold
writes it, with its sign and its percent sign or unit.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.present_number -->323<!-- /count -->.

## How it reads

A `number` argument is read like a `text` argument with a zero edit budget: on the chain at Words ([chain.md](chain.md),
[reader.md](reader.md)), so a quantity, its
sign, its unit or percent sign and its edges are read one way in both, except for the law below. A space of any width counts as a space.
A number found anywhere counts: its row, label and place are not checked.

## A number inside a quantity (rule `number_in_qty`)

A number claim, or a text claim that is just a bare number (digits and separators, with at most a `,` `.` `;` or `:`
after it), is found in the number part of a quantity that carries a currency sign or code, a percent sign or a
unit, on either side of it: `677` in `$677`, `150` in `USD 150 billion`, `12` in `12 kg`, `12%`, `€12` and `12 €`,
`0.178` in `1.72 ± 0.178 mg/mL`. The number is matched whole: it is never found inside a longer number, so the
digits of `6770`, `1677`, `677.5`, `67.7`, `1,150`, `150,000`, `0.1785` or `12.5 kg` are another number. A sign
stays part of the number: `12` is not found in `-12`, `−12`, `+12`, `+$12` or `±12`. A single letter glued to the
digits is not a unit here (`5m`, `2023b`, `12s` do not hold `5`, `2023`, `12`), but with a blank it is (`5 m`), and a
unit of more letters (`12kg`), a percent sign and a currency sign count glued. A letter glued before the quantity
makes one word (`x12kg`). A Han, kana or Hangul character beside a number bounds it as a space would, glued or not
(`市场1.115亿美元` and `市场 1.115 亿美元` hold `1.115`; `5795人` and `の5795円` hold `5795`), because those scripts are written without spaces; a Latin
letter glued to the digits still makes one word (`RT5795A` holds no `5795`) (relations M381 and M382). A slash between two numbers, at least one written with a decimal point or comma, bounds both as a space would: `0.23/0.14` holds `0.23` and `0.14`, as `0.23 / 0.14` does, and `repeat` counts both (relations M400 and M401); `0.23` is not found in `0.231/0.14`. A fraction of two integers (`1/2`, `6351⁄409`), a date (`12/12/2020`) and a fraction glyph stay one value with no part exposed. A gold that itself carries a sign, a currency sign, a percent sign or a unit is read whole, as before
(`12%` is not found in `12`, `-4.8` is not found in `4.8 kg`). The gold's own comma, full stop, semicolon or colon
after the number is read on the page too (`5.477.500,` is found in `$ 5.477.500,` and not in `$ 5.477.500`). Every
claim that finds text reads this law the same way (`present`, `repeat` with a text or a number, `order`,
`table_cell`, `verbatim` and the locators), so none counts a quantity differently from `present`.
A gold number grouped by blanks or by dots and a comma (`12 345`, `1.234,5`) is found before a currency sign or code written after it too (`12 345 €`, `10 000€`, `1.234,5 USD`), as before a unit or `%`; the last group must be the whole of the page's (`12 3456 €` and `1.234,56 €` hold other numbers) (relation M316).

<!-- cases:number-in-quantity -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a currency sign before it (law: number_in_qty) | `677` | `$677` | pass | `num-qty-currency` |
| I | a currency sign before a grouped number (law: number_in_qty) | `8,072` | `$8,072` | pass | `num-qty-currency-grouped` |
| I | a currency sign before a number with decimals (law: number_in_qty) | `1,240.00` | `$1,240.00` | pass | `num-qty-currency-decimals` |
| I | a currency sign and a space before it, the gold's comma after the number (law: number_in_qty) | `5.477.500,` | `$ 5.477.500,` | pass | `num-qty-currency-space` |
| I | an ISO currency code before it, a word after (law: number_in_qty) | `150` | `USD 150 billion` | pass | `num-qty-currency-code` |
| I | a currency sign after it (law: number_in_qty) | `12` | `12 €` | pass | `num-qty-currency-after` |
| I | a currency sign after a number grouped by blanks (law: number_in_qty) | `12 345` | `12 345 €` | pass | `num-qty-grouped-currency-after` |
| I | an ISO code after a number grouped by dots and a comma (law: number_in_qty) | `1.234,5` | `1.234,5 USD` | pass | `num-qty-grouped-code-after` |
| I | a currency sign glued before it (law: number_in_qty) | `12` | `€12` | pass | `num-qty-euro` |
| I | a percent sign after it (law: number_in_qty) | `4.8` | `4.8%` | pass | `num-qty-percent` |
| I | a unit after it (law: number_in_qty) | `12` | `12 kg` | pass | `num-qty-unit` |
| I | a number after a plus-minus sign, with a unit (law: number_in_qty) | `0.178` | `1.72 ± 0.178 mg/mL` | pass | `num-qty-unit-after-pm` |
| I | a quantity alone in a table cell (law: number_in_qty) | `12` | `<table><tr><td>$12</td></tr></table>` | pass | `num-qty-cell` |
| P | the gold's comma after the number is not on the page (law: number_in_qty) | `5.477.500,` | `$ 5.477.500` | fail | `num-qty-comma-lost` |
| P | a digit continues it (a number is matched whole) | `677` | `6770` | fail | `num-qty-longer-after` |
| P | a digit continues the last group before the currency sign (a number is matched whole) | `12 345` | `12 3456 €` | fail | `num-qty-grouped-currency-longer` |
| P | a digit before it | `677` | `1677` | fail | `num-qty-longer-before` |
| P | a fraction after it | `677` | `677.5` | fail | `num-qty-fraction` |
| P | the same digits with the point inside | `677` | `67.7` | fail | `num-qty-fraction-before` |
| P | another number after a currency sign | `677` | `$678` | fail | `num-qty-other-currency` |
| P | a thousands group before it | `150` | `1,150` | fail | `num-qty-group-before` |
| P | a thousands group after it | `150` | `150,000` | fail | `num-qty-group-after` |
| P | another decimal digit | `0.178` | `0.1785` | fail | `num-qty-decimal-longer` |
| P | another decimal digit, a unit after it | `12` | `12.5 kg` | fail | `num-qty-decimal-unit` |
| P | letters glued before the quantity make one word (law: word_edges) | `12` | `x12kg` | fail | `num-qty-letters` |
| P | a minus sign before it: a negative number is another number (law: qty_atomic) | `12` | `-12 kg` | fail | `num-qty-minus` |
| P | a minus sign (U+2212) before it (law: qty_atomic) | `12` | `−12` | fail | `num-qty-minus-sign` |
| P | a plus-minus sign glued before it (law: qty_atomic) | `12` | `±12` | fail | `num-qty-plus-minus` |
| P | a single letter glued after it is not a unit (law: number_in_qty) | `5` | `5m` | fail | `num-qty-letter-glued` |
| P | a single letter glued after a year (law: number_in_qty) | `2023` | `2023b` | fail | `num-qty-letter-glued-year` |
| I | the same letter after a blank is a unit (law: number_in_qty) | `5` | `5 m` | pass | `num-qty-letter-blank` |
| I | a unit of several letters glued after it (law: number_in_qty) | `12` | `12kg` | pass | `num-qty-units-glued` |
| P | a plus sign before it: a signed number is another number (law: qty_atomic) | `12` | `+$12` | fail | `num-qty-plus` |
| P | a gold with a sign is read whole: its number alone is not enough (law: qty_atomic) | `-4.8` | `4.8 kg` | fail | `num-qty-gold-sign` |
<!-- /cases -->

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
| I | digits split by a superscript: a raised digit is the plain digit | `42` | `<p>4<sup>2</sup></p>` | pass | `num-exponent` |
| I | a minus sign or an en dash for `-` | `-4.8%` | `–4.8%` | pass | `num-minus` |
| I | parentheses around it | `4.8` | `(4.8)` | pass | `num-parens` |
| I | a full stop after it | `5` | `5.` | pass | `num-stop` |
| I | spaced digits in math | `42` | `$$4 2$$` | pass | `num-latex` |
| I | a footnote marker after it | `42` | `<p>42<sup>1</sup></p>` | pass | `num-sup` |
| I | a raised letter after a decimal number is a footnote mark, as a raised digit is | `0.003` | `<p><b>0.003</b><sup>e</sup></p>` | pass | `num-sup-letter` |
| I | a Han character glued after it bounds it as a space would | `1.115` | `<p>市场1.115亿美元</p>` | pass | `num-cjk-glued` |
| I | a slash between two numbers bounds both as a space would | `0.23` | `<p>0.23/0.14</p>` | pass | `num-slash` |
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
| P | letters glued to it make one word (law: word_edges) | `123` | `x123y` | fail | `num-letters` |
<!-- /cases -->

## Blind spots

- **Context-free.** The number may be in the wrong row, a footer or another table (case num-context).
- **A hyphen after a word is not a sign.** A `-` after a letter or digit is a hyphen: `3` is found in `COVID-3`
  and `-19` is not found in `COVID-19` (cases num-word-hyphen, num-word-sign).
- **Separators are strict, not read.** The same number written in another style fails: gold `1,240` fails on
  `1240`, `1 240` or `1.240`, and gold `1240` fails on `1,240` (cases num-thousands-none, num-thousands-added).
- **A quantity is read whole, for a gold that carries more than its digits.** A gold with a sign, a percent sign,
  a currency sign or a unit is not found where the page drops them (`4.8%` on `4.8`, `-4.8` on `4.8`). A bare number gold
  is found in the number part of a quantity (see above), but a letter glued to the digits still makes one word
  (`123` on `x123y`). One space or no-break space inside a quantity is no edit either way (`-4.8%` on `-4.8 %`,
  `$45` on `$ 45`, `4.8 kg` on `4.8kg`).
- **Percent and parentheses.** A lost percent sign fails. Parentheses around a bare number are free, and never make
  it negative (cases num-parens, num-percent-lost, num-parens-negative).

A text arg that holds a number is a different test: it has a digit edge, and its numbers are exact at any
budget, signs included, but a budget still pays for a unit such as `%` for `‰`
([present-text.md](present-text.md#numbers-are-exact)).

## Why it fails

<!-- why:number -->
A failed `present` test with a number arg gives the reasons of a text arg, listed under [`present` with a text arg](present-text.md#why-it-fails).
<!-- /why -->

## See also

[present-text.md](present-text.md), [repeat.md](repeat.md), [reader.md](reader.md).
