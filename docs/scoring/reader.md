# The reader

The reader turns an output's html into one document, and a gold string into tokens by the same rules. It lives
in `omni_parse_bench/reading/reader/`. The rules below change what a test can see; each is a named rule, and all of them are always applied.

| rule | what it does |
|---|---|
| `visibility` | Text the page hides is not read: `hidden`, an inline style `display:none` or `visibility:hidden`, `<template>`, `<noscript>`, `<input type=hidden>`, and everything inside them. `aria-hidden` text is printed, so it is read. Stylesheets are not evaluated: a class that hides text is read as visible. |
| `alt_text_out` | Image alt text (an `alt` attribute, a markdown `![..](..)`) is not page text. A figure contributes its caption. |
| `cell_windows` | A window of text never joins two table rows, nor a cell and text outside every table; adjacent cells of one row may form one window, their seam read as one blank (`row_windows`). Paragraphs and lines do not stop one. |
| `sup_exponent` | A `<sup>` (or a Unicode superscript) right after a digit is an exponent and part of the number: `10<sup>2</sup>` and `10²` are both `10^2`, never `10` and a footnote mark. |
| `tokens` | Text is read as tokens at grapheme-cluster edges (below), not as characters. |
| `text_fold` | The Id to Text fold (compatibility forms, typography, invisible characters, leaders, look-alike symbols) runs between the quantity scan and word tokenization, so Text tokens are fixed once per output. A quantity keeps its spelling through it. |

The text view (`views.html`) applies `visibility` and `alt_text_out`; every text claim on the chain reads all of the
reader's rules (`reader.RULES`), the ones above and the named rules in the sections below.

## One parser

One HTML5 parser (the WHATWG algorithm, scripting on) reads every output, so malformed html has one reading.
The text is kept in blocks (a paragraph, a heading, a list item, a table cell, a caption, a math element), each
block in lines (split at `<br>`), each line in tokens. A table cell is its own block, addressed by (table, row,
column). Every token keeps the inline markup it sits in (`b`, `i`, `sup`, ...).

## Tokens

Tokens are fixed for an output: no later step splits or joins one.

| class | what | example |
|---|---|---|
| `Word` | a run of letters (and digits glued to them) in a script that writes spaces; one grapheme cluster in Han, kana, Hangul, Thai, Lao, Khmer, Myanmar and Tibetan | `Total`, `self-aware`, `don't`, `x123y`, `税`, `กี` |
| `Qty` | a quantity | `-1,240.5`, `45%`, `$45`, `10kg`, `3万`, `1/2`, `1.2.3`, `10²` |
| `Sym` | any other visible character; a hyphen or apostrophe between two letters is not one: it stays in the word | `:`, `(`, `☒` |
| `Space` | the gap between two tokens on a line | |
| `Break` | the boundary between two lines or blocks | |
| `Mark` | a footnote marker: a `<sup>` of 1 to 3 digits or `* † ‡ § ¶ #`, or `[n]` and `[^n]`, not right after a digit | `¹` in `Smith¹` |
| `Wrap` | in an output only: a hyphen at the end of a line, directly after a letter, before a lowercase letter; the line break is part of it | `self-⏎aware` |
| `Math` | a `<math>` element, with its TeX source | |

A space between two Han or kana characters is not content, and the reader drops it. ZWJ and ZWNJ stay inside
the word they sit in. A combining mark belongs to its base. A boundary between two script classes is an edge,
so `iPhone手机` is `iPhone`, `手`, `机`.

## Quantities

A quantity is read once, on the raw characters, before any fold:

- a sign belongs to it when it stands right before the digits and what comes before it is a start of line, a
  space, an opening bracket, `=`, an operator or a CJK character. After a letter or a digit with no space it is
  a `Sym`: `10-12` is `10`, `-`, `12`, and `x-5` is `x`, `-`, `5`. A spaced sign (`- 0.756`) is a sign when no
  quantity or letter comes before it on the line;
- digits of one script, with `.`, `,`, `'` or a thin space between two digits; `1,000`, `1000`, `1,5` and `1.5`
  are four different quantities, because equality is by spelling and the reader does not guess a locale;
- an exponent: `e` and digits, a `<sup>` of digits, or Unicode superscripts, written `^` in its canonical
  spelling (`10²` and `10<sup>2</sup>` agree; `1e3` does not equal `10^3`);
- a suffix glued to the digits: `%`, `‰`, a currency sign, or an entry of `QTY_SUFFIX` (SI units with their
  prefixes, common units, and magnitudes such as `k`, `M`, `万`). Letters glued to digits that are not in the
  table make the whole run a `Word` (`10kgs`, `A4`, `COVID19`). Case is kept: `1M` is not `1m`;
- a fraction or date: two quantities joined by `/` with no spaces.

A unit with a space (`10 kg`) is a quantity and a word; a unit is protected only when glued to its number.
CJK numerals (`三万`) are words.

## Spaced suffixes and unit exponents (rules `qty_spaced_suffix`, `unit_exponent_dash`, `qty_suffix_across_sup`)

- `qty_suffix_across_sup`: after the exponent of a unit (the number whose dash `unit_exponent_dash` read) a unit word is the next unit, not a suffix of the exponent: `M−1s−1` and `M<sup>−1</sup>s<sup>−1</sup>` both read `M`, `−1`, `s`, `−1`, so a `1s` (one second) in the gold is never found in `M<sup>-1</sup>s`.

- `qty_spaced_suffix`: one space between a number and a CJK magnitude (`十百千万億兆萬亿`) is part of the quantity, and its spelling drops it: `2100 万` and `2100万` are one spelling, at Text, Cased and Words. The space may be a no-break space or the line break of the source text (HTML reads it as a space); a `<br>` is not one, so a gold `2100 万` is not found in `2100<br>万`. A bare `3` is not found in `3 万` (it is 30000), and `億` and `亿` are two spellings of two magnitudes. A spaced Latin unit (`20 kg`, `6.5 ft`, `200 µL`) stays a number and a word, so a typo in it stays one edit (a claim that spaces it is also read glued, `gold_glued_units`).
- `unit_exponent_dash`: a minus after a unit word of the suffix list, with no digit before the word, perhaps with a `{` (`^{`) between (`kg{-1}`, `kg^{-1}`), is a `Sym` as in `kg-1`, and the number after it keeps the minus in its spelling: `kg{-1}` is the quantity `-1`, never `kg{1}` or `kg{-2}`, and a gold `1` is not found in it. A space before the dash keeps it a sign (`dm -3` beside `dm$^{-3}$`). `in` is left out (`in -5` is a word and a number). A one-letter capital that is also the letter of a code (`F-16`, `B-7`, `A-12`) is an exponent only when a number or another unit stands before it (`W m-1 K-1`, `5 K-1`) or the next unit follows the exponent (`M-1s-1`); otherwise the hyphen is no sign and the digits are unsigned (Gate 1, row B14).

## Leading-dot decimals and math spans (rules `leading_dot`, `math_spans`)

- `leading_dot`: a decimal written without its integer part (`.5`, `-.5`, `$.50`, `.5kg`) is one `Qty`, scanned at the same places as any quantity (after a space, a bracket, the start of a line; not after a letter or digit, so `x.5` is `x`, `.`, `5`). Equality is by spelling: `.5` is not `0.5`, and a budget can no longer drop its point.
- `math_spans`: a math span written in the text of an output (`$..$` and `$$..$$` as `mathspans` pairs them, so a price stays text, and `\(..\)` and `\[..\]`) is one `Math` token carrying its source, as a `<math>` element is, and compared as the text it renders (`$\alpha$` reads `α`, `$x^2$` reads `x2`, as the text view writes them; its delimiters and TeX commands are not text, and math too long or too spaced to read is compared as written). A span that crosses a change of markup or a line is left as text. The leading-dot rule also takes a spaced sign (`− .5`) and a fraction (`1/.5`) as one quantity.

## A sign glued before a number (Gate 1, row R13)

A sign glued before a number stays a sign after the start of a line, a space, an opening bracket, a CJK character or a CJK punctuation mark (`。-2023`); a letter or digit before it makes the dash a hyphen. When letters are glued to the digits (`-3.2x1.5x0.8`), the whole run is one `Word` that starts with its sign, and the sign is exact like the digits (`digit_exact`): adding or dropping it fails at any budget.

## A unit after a number (rule `unit_after_number`, Gate 1 row R12)

A percent sign, a per mille sign or a unit of the glued table written after a number with one space or no-break space (`4.8 %`, `4.8 kg`, `4.8 °C`) is part of the quantity, as when glued; `in` binds only glued. The chain reads the quantity as two exact cells, the number and the unit, with an optional space cell between them: a gold `4.8` is not found in `4.8 kg` or `4.8%`; a gold `4.8 kg` is found in `4.8kg` (a gold space is free from Cased on); a gold `4.8kg` is found in `4.8 kg` only at a budget of one (the output's space is an edit). The `number` argument refuses a hit that has a unit or a percent sign the gold does not.

A sign after an `x` or `×` that stands right after a digit (`3.2x-1.5`, `3.2×−1.5`) is a sign: the letter is a dimension operator between two numbers (Gate 1, row R15). A sign after any other letter is a hyphen.

A `√` with an operand (`√2`, `√x`, `√(a+b)`, `√ 2`) is a root, not a tick, even when the operand is a quantity or a bracket that the text fold of the stretch before it cannot see: the fold is told what follows the stretch (Gate 1, row B10). A root against a checked box is one symbol substitution (row R14).

## A word broken on one line (rule `wrap_flat`, Gate 1 rows B1 and B2)

A hyphen directly after a letter (or a mark) and followed by one or more spaces and a letter (`develop- ers`, `self- aware`, `HAR- BOR`) is read as a word wrapped at a line end, in the gold and in the output. From Cased on, the hyphen and the space are free to keep or drop (`developers`, `develop-ers`, `develop- ers` all agree; `self- aware` equals `self-aware` and `selfaware`), and the halves of the word are no word edges (`wrap_edge`); at Text the hyphen and the space are ordinary cells. A hyphen after a digit, or before a digit or a symbol, is no wrap, nor is one whose two letters differ in case (`abC- def`, `abc- DEF`; a titlecase letter such as `ǅ` is neither case). The absent test reads the same way, so a forbidden reading printed `har- bor` is caught.

## One-letter units and codes (Gate 1 rows B14 and R16)

A dash after a one-letter unit symbol, of either case, is the dash of a unit exponent only when a number or another unit stands before the symbol (a space, `·`, `⋅`, `×` or `/` between) and the exponent is one digit (`W·K-1`, `5 m-3`, `M-1s-1`); an explicit superscript after a unit is always an exponent (`K<sup>-1</sup>`). Otherwise the hyphen follows a letter and is no sign: `F-16`, `model m-3`, `W·K-12`. The second reading of a stretch of a line (after a fold changed it) does not know what stood before the stretch, and takes the dash as an exponent when the symbol starts it.

## One reading of a number claim (Gate 1 row R17)

A `number` argument is found as a `text` argument of no budget is: on the chain, with the same reader, so a quantity, its sign, its unit or percent sign and its edges are read one way in both. The number path and the text path give one verdict on one claim.


## A stray `<` (rule `stray_lt`, Gate 1 row B12)

A `<` directly before a letter that no `>` closes before the next `<` (or the end of the page) is text, not the start of a tag, so the text after it stays visible: `if x <y then`, `p <q and Total due`, `<title>x <q</title>`. A tag that is closed (`<b>`, `<a href="x>y">`) is read as before.

## Full-width marks between digits (rule `fullwidth_marks`, Gate 1 row B13)

An ideographic or half-width full stop between two digits (`12。34`) is a decimal point, and an ideographic, full-width or half-width comma or enumeration comma before exactly three digits (`1，234`, `1､234`) is a thousands separator: the number reads as `12.34`, `1,234`, in the gold and in the output. A full-width comma that does not stand before three digits is a list comma (`1。13，3。99`) and is not part of the number. Left open: a list comma against `, ` (a space the output adds costs one edit).

## The space a footnote mark leaves (rule `mark_space`, Gate 1 row B3)

A bracketed list of numbers (`[12, 13]`, `[3-5]`) is a footnote mark like `[12]`. The space that follows a mark left out of the reading (Cased and Words) is free in the output, so `Smith [12] and Jones` is `Smith and Jones` in present, order and repeat; the digits around a mark stay exact, and a gold that holds a mark compares it. Left open: `repeat` reads a list mark and a gold that holds its own mark on its own text view.

## A footnote mark in the gold (rule `marks_compared`, Gate 1 row B19)

A bracket mark in the gold (`x[2] and y`, `Smith [12] and Jones`) is part of the gold's text and is compared at every point: a page without it, or with another mark in its place, does not hold the gold. A mark that only the page carries is still free.

## A bullet that starts a line (rule `bullet_free`, Gate 1 row B17)

A bullet glyph (`•`, `‣`, `◦`, `▪`, `▶`, `∙`, `●`) that starts a line of the page is kept as a symbol, not folded away. A gold that writes the bullet finds it, and a gold that leaves it out still finds the line: the page's line-start bullet is free to leave out, as a list marker is. A bullet inside a line is text, and a gold that holds one does not find a page without it.

## A math span across inline markup (rule `math_across_markup`, Gate 1 row C9)

A `$...$` span is read across inline markup: `$<b>U</b>$`, `<b>$</b>U$` and `$U<i>$</i>` are the span `$U$`, and
its markup is what its parts have in common. Rule `quantity_spec` (chain) keeps the formula's reading exact where
this reads more of it: the sign before a digit inside a formula is exact like the digit, and a window does not
start at the digit after it, so `$x^2$` is not found in `$x^<b>-2</b>$` at any budget.

## A leading decimal point written raised (spec section 2.2, Gate 1 row B6)

A decimal point in decimal position is any of `.`, `．`, `·`, `∙`, `・`, `･`, a leading one too (`·05`, `p<・05`), and
reads as `.` in the quantity's spelling. A raised dot after a letter or a closing bracket is a separator, not a
decimal point (`太原·2020`, `(a)·1`). `⋅` and `•` are not decimal points (R8).

## A comma before four digits (Gate 1 row B7b)

A comma that stands before four digits or more is punctuation, not a separator of the number (`7,2016` is `7`, `,`,
`2016`); a comma before one to three digits is a grouping or decimal comma and one protected span.

A bullet that starts the gold's first line or any line of it is free to leave out too (a list marker): a gold
`• CORTLAND` finds a page that writes the item as a list. An inline bullet in the gold stays text.

A currency sign binds a number written with a leading decimal point across one space too (`$ .5`, `$.5`): the
quantity is `$ .5`, so a bare `.5` is not found in it (spec section 2.5, U6/R19).

## A date is one span (rule `quantity_spec`, spec section 2.3, Gate 1 row C11/C12 and U5)

`dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy` (day and month in either order, month 1-12, day 1-31, no calendar check,
year of two to four digits) and the year-first form with exactly four digits, both separators alike, are one
protected quantity written as they stand: the year is no witness of its own (`2024` is not found in `12/03/2024`)
and a different separator is a different date (`12-05-2021` is not `12/05/2021`).

## A run of magnitude characters is one span (rule `quantity_spec`, spec section 2.3)

A glued run of CJK magnitude characters, or of (digits magnitude) pairs (`3千万`, `3千5百万`), is one quantity: the
maximal run is protected and no witness stands inside it, so `3千` is not found in `3千万`.

## Unit chains (rule `quantity_spec`, spec sections 2.5-2.6, v1.1)

`quantity.unit_at`, `exponent_at`, `chain_end` and `spaced_end` read the unit after a number: an exact unit of the table U,
an exponent (`-1`, `<sup>2</sup>`, `²`, `^-2`, a glued 2 or 3 after a length unit), and further units joined by `·`, `⋅`,
`×` or `/` (`125 ng/mL`, `250 kb/s`, `0.25 m²`, `0.010 mol·kg⁻¹`). After one space a unit outside P binds; a member of P
binds only when continued by an exponent or by a unit operator whose next unit is outside P, carries an exponent, or makes
a pinned compound (`quantity.COMPOUNDS`: `5 m/s` binds, `5 A/B tests` does not, the bare `5` passes). The pinned list is
provisional until the signed table exists.

A unit chain glued to more letters or digits is not a unit: in `5 kg·m/s2` the `5` stands alone. A run spoiled
after a blank leaves the first unit bound by itself, and the run is a word: `428 ml min1` reads `428 ml` and the word
`min1` (longest valid match,).

A full-width comma between digits inside an open bracket of the line is the ASCII list comma (any number of digits
after it), so `(1。13，3。99)` is `(1.13,3.99)` (row B13, spec section 2.2).

## A filled comb (rule `comb_runs`)

A form field printed one box per character, and filled, reads as the characters joined: a run of three or more single
capital letters or digits, each separated from the next by one ASCII space or by `|` with one optional space either side,
is one run of its characters (`1 8 5 0 5`, `|1|8|5|0|5|`, `1 | 8 | 5 | 0 | 5` and `18505` agree; a `|` against
the run (`|1|8|5|`, `|1 8 5|`), or beside one with a `|` inside, goes with it). It holds in the gold and in the
page, in both directions, in every text test. Not touched: two single characters (`1 2`), lower-case single letters (`a b c d`), scripts without capitals, groups of two or more
characters (`1 85 05`, `1 132 650`, `10 000`, `35 000 €`) and words, which keep the spaces they have (`digit_runs`
still makes a space between two digits exact there); a run glued to a letter, a digit, a sign, a point, a comma, an
apostrophe, a slash or a hyphen before it (`A-1 2 3`, `1.2 3 4`) or after it (`1 2 3.5`, `1 2 3%`); a break, a
no-break space or two spaces between boxes. A segmented field (digit pieces with a printed `/`, `-`, `.` or `,` between them: `12 / 03 / 1980`,
`1 2 / 0 3`, `(5 5 5) 1 2 3 - 4 5 6 7`, `35 , 000`, `1 250 , 00`) loses the spaces round its separators and joins the
single digits of its pieces, in the gold and in the page: a comma or point needs a space either side, a hyphen a comb
beside it, a slash spaces either side and a second slash or a comb beside it; `1, 2, 3`, `10 - 20`, `6351 / 409` and
`1 1/2` keep today's reading. A spaced run of single digits is accepted as a comb wherever it stands
(`1 2 3 4 5` is `12345`). The blank comb after a `blank_after` label is a different rule
([present-text.md](present-text.md#blank-fields-blank_after)).
