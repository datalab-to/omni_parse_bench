# The reader

The reader turns an output's html into one document, and a gold string into tokens by the same rules. It lives
in `omni_parse_bench/reading/reader/`. Each rule below is named, and all of them are always applied. The rules
change what a test can see. The table lists the basic rules; the sections below give the rest.

| rule | what it does |
|---|---|
| `visibility` | Text the page hides is not read: `hidden`, an inline style `display:none` or `visibility:hidden`, `<template>`, `<noscript>`, `<input type=hidden>`, and everything inside them. `aria-hidden` text is printed, so it is read. Stylesheets are not evaluated: a class that hides text is read as visible. |
| `alt_text_out` | Image alt text (an `alt` attribute, a markdown `![..](..)`) is not page text. A figure contributes its caption. |
| `cell_windows` | A window of text never joins two table rows, nor a cell and text outside every table; adjacent cells of one row may form one window, their seam read as one blank (`row_windows`). Paragraphs and lines do not stop one. |
| `sup_exponent` | A `<sup>` (or a Unicode superscript) right after a digit is an exponent and part of the number: `10<sup>2</sup>` and `10²` are both `10^2`, never `10` and a footnote mark. |
| `caret_exponent` | A typed caret exponent outside math is a raised run, as `<sup>` and a Unicode superscript are (law `caret-is-superscript`): `10^2` is `10²` is `10<sup>2</sup>`, `x^4` is `x⁴`, `m^-1` is `m⁻¹`. See [A caret exponent](#a-caret-exponent-rule-caret_exponent). |
| `tokens` | Text is read as tokens at grapheme-cluster edges (below), not as characters. |
| `text_fold` | The Id to Text fold (compatibility forms, typography, invisible characters, leaders, look-alike symbols) runs between the quantity scan and word tokenization, so Text tokens are fixed once per output. A quantity keeps its spelling through it. |
| `dash_signs` | An en dash, em dash or minus sign is read as one `-`, character for character, so offsets stay; line-break wrap hyphens (em dash included, minus `−` excluded) follow [list_markers.md](list_markers.md) (case `text-dash-sign-fold`). |
| `separator_dash` | A hyphen (`-`, U+2010, U+2011) with one blank on each side, after a word, number or `%` and before a number or currency sign, is a separator, not the sign (`net - 5`, `10 - 20`). U+2212 is not covered (cases `text-separator-dash`, `text-separator-minus`). |
| `window_edges` | A match may start or end at a letter / non-letter boundary inside a glued run (`¾` is found in `a¾`; `5` is found in `x-5`, the hyphen read as a `Sym`, not a sign), never inside a digit run or at a letter / digit seam: `5` is not found in `a105` or `x5`, `kg` not in `5kg` (cases `text-window-letter-edge`, `text-window-digit-run`, `text-window-unit-seam`). |

Fold operations of the Id to Text step (`reading/fold.py`, `FOLD`, run once in this order): `nfc`, `primes`,
`nfkc`, `wingdings` (check boxes), `chillu`, `arabic_joining`
(Arabic and Persian yeh and kaf), `invisible` (invisible, private-use and bidi characters, variation
selectors), `boxes`, `bullets` (only at a line start), `leaders` (runs of dots, dashes, underscores),
`typography` (dash, quote, space and arrow families; the Hebrew gershayim `״` is its own mark and stays, case `text-gershayim-kept`, relation M550), `ellipsis_cjk` (`…` as `...`; the full-width compatibility marks as ASCII; the ideographic full stop `。` becomes `.` between two digits, and the comma `、` (or `､`, `﹑`) `,` between two digits when exactly three digits follow, cases `fold-cjk`, `fold-cjk-ideographic`, relation M542), `middot` (a raised dot between two digits is a point; a leading one is read as a decimal by the quantity scan below, not by the fold, case `fold-middot-leading`, relation M541), `aliases` (look-alike
symbols), `whitespace` and `nfkc_again`. Every text claim reads all of them; a test that reads page text
without them is a defect (see "Who reads how").

The text view (`views.html`) applies `visibility` and `alt_text_out`. Every text claim on the chain reads all of
the reader's rules (`reader.RULES`). The rules of the chain itself are in [chain.md](chain.md).

## Structure

### One parser

One HTML5 parser (the WHATWG algorithm, scripting on) reads every output, so malformed html has one reading.
The text is kept in blocks (a paragraph, a heading, a list item, a table cell, a caption, a math element), each
block in lines (split at `<br>`), each line in tokens. A table cell is its own block, addressed by (table, row,
column). Every token keeps the inline markup it sits in (`b`, `i`, `sup`, ...).

### Tokens

Tokens are fixed for an output: no later step splits or joins one.

| class | what | example |
|---|---|---|
| `Word` | a run of letters (and digits glued to them) in a script that writes spaces; one grapheme cluster in Han, kana, Hangul, Thai, Lao, Khmer, Myanmar and Tibetan | `Total`, `self-aware`, `don't`, `x123y`, `税`, `กี` |
| `Qty` | a quantity | `-1,240.5`, `45%`, `$45`, `10kg`, `3万`, `1/2`, `1.2.3`, `10²` |
| `Sym` | any other visible character; a hyphen or apostrophe between two letters is not one: it stays in the word | `:`, `(`, `☒` |
| `Space` | the gap between two tokens on a line | |
| `Break` | the boundary between two lines or blocks | |
| `Mark` | a footnote marker: a `<sup>` of 1 to 3 digits or `* † ‡ § ¶` (`#` is not a footnote mark anywhere: `C#` is text), or `[n]` and `[^n]`, not right after a digit (the reading `marks_any` makes every raised run of any length and content, a glued raised-glyph run, and a `[n]` of any digits a Mark); glued on the line `† ‡ * § ¶` | `¹` in `Smith¹` |
| `Wrap` | in an output only: a hyphen at the end of a line, directly after a letter, before a lowercase letter; the line break is part of it | `self-⏎aware` |
| `Math` | a `<math>` element, with its TeX source | |

A space between two Han or kana characters is not content, and the reader drops it. A ZWJ or ZWNJ that draws something (between Arabic-script letters that join, after a virama, between emoji)
is part of the word it sits in; one that draws nothing is dropped (law `joiners`). Every other Default_Ignorable_Code_Point draws nothing and is dropped inside a word (the combining grapheme joiner U+034F, the Khmer inherent vowels, the variation selectors, tag characters, reserved ignorables, a Hangul filler outside Hangul; relation M705), except the Mongolian free variation selectors U+180B to U+180D and U+180F, which choose a letter's form and are kept, and a Hangul filler inside Hangul. A combining mark belongs to its base. A boundary between two script classes is an edge,
so `iPhone手机` is `iPhone`, `手`, `机`.

### A stray `<` (rule `stray_lt`)

A `<` directly before a letter that no `>` closes before the next `<` (or the end of the page) is text, not the start of a tag, so the text after it stays visible: `if x <y then`, `p <q and Total due`, `<title>x <q</title>`. A tag that is closed (`<b>`, `<a href="x>y">`) is read as before.

## Who reads how

**The law.** Every test type that reads text reads it on the chain, or its row in [schema.md](schema.md) has a
written reason from a fixed list (`schema.OFF_CHAIN`): `math-semantics` (an equation is compared by what KaTeX
renders: `present.latex`), `reverse-direction` (it asks what the page holds that the gold does not:
`no_invented_text`), `structure-only` (markup, counts or labels: `layout_kind`, `layout_absent`, `max_tables`,
`empty_cell_ratio`, `no_block_in_cell`, `min_alt_images`). Text a row locates still goes through chain matching
(`heading_levels`, `list_markers` and `format` locate their text on the chain). `format` places a span that starts or ends inside a word (`l'<i>Histoire`) by its letters and reads the marks on exactly the span's letters (cases `fm-subword-elision`, `fm-subword-spill`). Nothing is pending. A test (`tests/package/test_schema.py`) fails when a row is off the chain without a reason.

Every test that reads page text reads it through the one chain (the same folds: Arabic yeh and kaf, chillu,
variation selectors, footnote marks, wrapped words, struck runs). The reader audit aligned the types that
had their own reading:

| Type | Reads like `present` on | Differs |
|---|---|---|
| `no_invented_text` | letters fold (yeh, kaf, chillu, variation selector) | none |
| `heading_levels`, `list_markers` | heading and item text: footnote marks, flat wraps, folds | none |
| `format` | its span text still reads by the marks fold (position-aligned with the marks) | not the chain |
| `blank_field` | label in a table cell (footnote mark free), struck entries (element or overlay letters) | none |
| `table_cell` | section row (footnote mark free) | a trailing `...` is text in the cell itself, free only in a relation's text |
| `verbatim` | a struck run is optional | a flat wrap `develop- ers` and a footnote mark in the region are text |

`format` reads differently: it finds its span by the marks fold (`Token.marks` from `reader.read`), which is aligned by position
with the per-character marks of the page, so it is not the chain's reading; the difference is recorded, not
removed. Struck text is read by one rule, everywhere: a struck run (`<s>`, `<strike>`, `<del>`, letters with a
strike overlay `U+0335`/`U+0336`, a `line-through` style) of any length is optional (law `struck_is_optional`): the
page is read as written and without it, and a positive claim (present, order, verbatim, repeat, table_cell, list,
heading) passes if either reading satisfies it. An `absent` claim is the negation of `present` (relation M314), so
it fails where any reading, struck text as printed included, finds the text; `no_excess_repeats` and `page_near_empty` read
the page as it is printed. There is no length limit and no cliff: adding or
removing one struck character never turns a pass into a fail if the other reading still holds (relation M570).

(cases `hl-wrap-flat`, `lm-footnote-mark`, `ni-arabic-kaf`, `blank-cell-footnote-label`, `blank-struck-overlay`,
`cell-section-footnote-mark`, `vb-struck-glued`, `vb-wrap-flat-is-text`, `cell-content-leader`; relations M526, M527)

## Quantities

### What a quantity is

A quantity is read once, on the raw characters, before any fold:

- a sign belongs to it when it stands right before the digits and what comes before it is a start of line, a
  space, an opening bracket, `=`, an operator or a CJK character. After a letter or a digit with no space it is
  a `Sym`: `10-12` is `10`, `-`, `12`, and `x-5` is `x`, `-`, `5`. A spaced sign (`- 0.756`) is a sign when no
  quantity or letter comes before it on the line;
- digits of one script, with `.`, `,`, `'` or a thin space between two digits; `1,000`, `1000`, `1,5` and `1.5`
  are four different quantities, because equality is by spelling and the reader does not guess a locale;
- an exponent: `e` and digits, a `<sup>` of digits, or Unicode superscripts, written `^` in its canonical
  spelling (`10²` and `10<sup>2</sup>` agree; `1e3` does not equal `10^3`);
- a suffix glued to the digits: `%`, `‰`, or a currency sign (Unicode `Sc`). Spaced-script letters glued to
  digits make one `Word` (`10kg`, `5a`, `A4`, `COVID19`), never exposing a bare number; unspaced-script letters
  bound the quantity (`5円` is `5` and `円`);
- a fraction or date: two quantities joined by `/` with no spaces.

A unit with a space (`10 kg`) is a quantity and a word; a unit is protected only when glued to its number.
CJK numerals (`三万`) are words.

### One reading of a number claim

A `number` argument is read like a `text` argument with a zero edit budget: on the chain, with the same reader, so a quantity, its sign, its unit or percent sign and its edges are read one way in both. The number path and the text path give one verdict on one claim.

A `number` argument is one canonical number written in the gold (the loader refuses any other, `runners.VALID_PRESENT`): optional parentheses, a sign (`-`, `−`, `－`, `﹣`, or en dash `–`), a currency sign (`$ € £ ¥ ￥ ￡ ￠ ＄ ￦`), digits of one script, matched as spelled (a Khmer, Kannada, Bengali or Devanagari number is its own spelling, fails on the ASCII digits and on another script, and is never compared by value: `int("٣")` is 3, a digit-script equivalence the scorer does not make, P11; mixed scripts are refused) with thousands marks (`,`, `.`, a space, a no-break space, a thin space or a narrow no-break space, in groups of three) and a decimal part, an optional `%` or `％`, and one trailing `. , ; :`. Accepted: `5`, `-5`, `−5`, `5%`, `$5`, `$50.00`, `€5`, `(5)`, `5.`, `0.5`, `1,000`, `1 000`, `1.000`, `1,000.50`, `1.000,50`. Rejected, as ambiguous or not one written number: `.5`, `-.5`, `$.50` (no leading digit), `+5`, `1,5`, `1,2`, `16,17` (one comma before one or two digits may be two numbers), `12,34,56`, `1 234,56`, `5 %` and `5kg` (a space or a unit: write a `text` claim), `1.2E-5` and `1e5` (an exponent), `10²` (a raised run), `1/2` (a fraction), `12。34` (an ideographic mark), `1٣` (two scripts). A claim of those forms is a `text` claim, read at the same chain with its own budget; the read of the page is the same for both (`tests/scorers/test_number_arg_forms.py`).

### A sign glued before a number

A sign glued before a number stays a sign after the start of a line, a space, an opening bracket, a CJK character or a CJK punctuation mark (`。-2023`); a letter or digit before it makes the dash a hyphen. When letters are glued to the digits (`-3.2x1.5x0.8`), the whole run is one `Word` that starts with its sign, and the sign is exact like the digits (`digit_exact`): adding or dropping it fails at any budget.

### A leading-dot decimal (rule `leading_dot`)

A decimal written without its integer part (`.5`, `-.5`, `$.50`, `.5kg`) is one `Qty`, scanned at the same places as any quantity (after a space, a bracket, the start of a line; not after a letter or digit, so `x.5` is `x`, `.`, `5`). Equality is by spelling: `.5` is not `0.5`, and a budget can no longer drop its point. It also takes a spaced sign (`− .5`) and a fraction (`1/.5`) as one quantity.

A currency sign binds a number written with a leading decimal point across one space too (`$ .5`, `$.5`): the
quantity is `$ .5`, so a bare `.5` is not found in it.

### A decimal point written raised

A decimal point in decimal position is any of `.`, `．`, `·`, `∙`, `・`, `･`, a leading one too (`·05`, `p<・05`), and
reads as `.` in the quantity's spelling. A raised dot after a letter, a closing bracket or a CJK character is a separator, not a
decimal point (`太原·2020`, `(a)·1`); after a digit it is a decimal point (`3·31` is `3.31`). `⋅` and `•` are not decimal points.

### A comma before four digits

A comma that stands before four digits or more is punctuation, not a separator of the number (`7,2016` is `7`, `,`,
`2016`); a comma before one to three digits is a grouping or decimal comma and one protected span.

### Full-width marks between digits (rule `fullwidth_marks`)

An ideographic or half-width full stop between two digits (`12。34`) is a decimal point, and a full-width comma (`1，234`) is the ASCII comma, and an ideographic, half-width or small enumeration comma (`1、234`, `1､234`, `1﹑234`) is the ASCII comma when exactly three digits follow (a thousands separator; `1、23` and `1、2345` keep the mark, `num-comma-glyphs`): the number reads as `12.34`, `1,234`, in the gold and in the output (decision R3: an ideographic mark folds only between two digits, so `a、b` is not `a,b`; the number classes are in [present-number.md](present-number.md)). A full-width comma that does not stand between two digits is a list comma that the fold spaces (`1。13，3。99`) and is no part of the number. Left open: a list comma against `, ` (a space the output adds costs one edit).

A full-width comma between digits inside an open bracket of the line is the ASCII list comma (any number of digits
after it), so `(1。13，3。99)` is `(1.13,3.99)`.

### A date is one span (rule `quantity_spec`)

`dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy` (day and month in either order, month 1-12, day 1-31, no calendar check,
year of two to four digits) and the year-first form with exactly four digits, both separators alike, are one
protected quantity written as they stand: the year is no witness of its own (`2024` is not found in `12/03/2024`)
and a different separator is a different date (`12-05-2021` is not `12/05/2021`).

### A run of magnitude characters is one span (rule `quantity_spec`)

A glued run of CJK magnitude characters, or of (digits magnitude) pairs (`3千万`, `3千5百万`), is one quantity: the
maximal run is protected and no witness stands inside it, so `3千` is not found in `3千万`.

## Units

### A unit after a number (rule `unit_after_number`)

Three space-free joins only (from Cased on, both directions): number|symbol (`4.8 %` == `4.8%`, `$ 5` == `$5`), number|unspaced-script character (`5 円` == `5円`), and a standalone number|1 to 3 trailing letters in any script (`4.8 kg` == `4.8kg`, `10 кг` == `10кг`, `qty_space_free`, [chain.md](chain.md)). No unit or currency-code dictionaries. A bare-number gold (`5`) matches `$5` (`Sc`), `5%`/`5‰`, `5円`, or spaced `5 kg`, never glued `5kg`, `5кг`, `5a`, `5th`, `5G` (`number_in_qty`, [present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)).

A sign after an `x` or `×` that stands right after a digit (`3.2x-1.5`, `3.2×−1.5`) is a sign: the letter is a dimension operator between two numbers. A sign after any other letter is a hyphen.

A `√` with an operand (`√2`, `√x`, `√(a+b)`, `√ 2`) is a root, not a tick, even when the operand is a quantity or a bracket that the text fold of the stretch before it cannot see: the fold is told what follows the stretch. A root against a checked box is one symbol substitution.

### Spaced suffixes and unit exponents (rules `qty_spaced_suffix`, `unit_exponent_dash`, `qty_suffix_across_sup`)

- `qty_suffix_across_sup`: after the exponent of a unit (the number whose dash `unit_exponent_dash` read) a unit word is the next unit, not a suffix of the exponent: `M−1s−1` and `M<sup>−1</sup>s<sup>−1</sup>` both read `M`, `−1`, `s`, `−1`, so a `1s` (one second) in the gold is never found in `M<sup>-1</sup>s`.

- A raised `e` after a number written with a decimal point or comma (`0.003<sup>e</sup>`) is a footnote letter,
  read as any other raised letter after a number (`0.003<sup>a</sup>`): a separate word, so the number is found
  (case num-sup-letter). The French ordinal `1<sup>e</sup>` (after a whole number) still reads as the word `1e`.

- `qty_spaced_suffix`: one space between a number and a CJK magnitude (`十百千万億兆萬亿`) is part of the quantity, and its spelling drops it: `2100 万` and `2100万` are one spelling, at Text, Cased and Words. The space may be a no-break space or the line break of the source text (HTML reads it as a space); from Cased on a `<br>` matches a gold space (`break_free`), so a gold `2100 万` is found in `2100<br>万`; a bare `3` is found in `3 万` (`number_in_qty`), and `億` and `亿` are two spellings of two magnitudes. A 1 to 3 letter run adjacent to a number (`20 kg`, `6.5 ft`, `200 µL`, spaced or glued, within a line) is part of the quantity at every scoring level (`Text`, `Cased`, `Words`), so any letter change fails at every edit budget (a claim that spaces it is also read glued, `gold_glued_units`).
- `unit_exponent_dash`: a dash directly after any 1 to 3 letter run (`is_short_letter_run`) followed by one digit at the end of the token is a signed unit exponent only in unit context — when a number or another 1 to 3 letter run stands beside it across a space, `·`, `⋅`, `×` or `/` (`5 kg-1`, `5 m-3`, `W·K-1`, `kg m-2`, and `the x-5 jet`: same shape, same verdict with no unit dictionary; an explicit superscript such as `K<sup>-1</sup>` is always an exponent, and a space before the dash keeps it a sign as in `dm -3`). Outside unit context, or with two or more digits, the dash is a code hyphen and the digits are unsigned (`kg-1`, `sr−5`, `x-5`, `F-16`, `model m-3`, `W·K-12`). A one-letter capital (`H-2`, `K-1`, `T-1`, `Q-3`) requires a number or `·`/`⋅` before it (`5 K-1`, `W·K-1`).

### Unit chains (rule `quantity_spec`)

There is no unit dictionary (`qtyscan.is_short_letter_run`, `MAX_TRAILING_UNIT_LETTERS = 3` in `reading/reader/qtyscan.py`; `chain/cell_build/units.py:trailing_unit_gap`; `chain/cell_build/exponents.py:exp_context`): any 1 to 3 letter spaced-script run adjacent to a number (spaced or glued within a line) is treated as a trailing unit by shape, with exponents (`-1`, `<sup>2</sup>`, `²`, `^-2`) and further short letter runs joined by `·`, `⋅`,
`×` or `/` (`125 ng/mL`, `250 kb/s`, `0.25 m²`, `0.010 mol·kg⁻¹`).

A run glued to more letters or digits (more than 3 letters, or a trailing digit such as `min1`) does not bind as a trailing unit: in `5 kg·m/s2` or `428 ml min1`, the spoiled run stays a word/code (`reading/reader/qtyscan.py:_qty_suffix`).

## Words, marks and bullets

### A word broken at a line end (rule `wrap_flat`)

A hyphen directly after a letter (or a mark) and followed by one or more spaces and a letter (`develop- ers`, `self- aware`, `HAR- BOR`) is read as a word wrapped at a line end, in the gold and in the output. From Cased on, the hyphen and the space are free to keep or drop (`developers`, `develop-ers`, `develop- ers` all agree; `self- aware` equals `self-aware` and `selfaware`), and the halves of the word are no word edges (`wrap_edge`); at Text the hyphen and the space are ordinary cells. A hyphen after a digit, or before a digit or a symbol, is no wrap, nor is one whose two letters differ in case (`abC- def`, `abc- DEF`; a titlecase letter such as `ǅ` is neither case). The absent test reads the same way, so a forbidden reading printed `har- bor` is caught.

### The space a footnote mark leaves (rule `mark_space`)

A bracketed list of numbers (`[12, 13]`, `[3-5]`) is a footnote mark like `[12]`. The space that follows a mark left out of the reading (Cased and Words) is free in the output, so `Smith [12] and Jones` is `Smith and Jones` in present, order and repeat; the digits around a mark stay exact, and a gold that holds a mark compares it. Left open: `repeat` reads a list mark and a gold that holds its own mark on its own text view.

### A footnote mark in the gold (rule `marks_compared`)

A bracket mark in the gold (`x[2] and y`, `Smith [12] and Jones`) is part of the gold's text and is compared at every point: a page without it, or with another mark in its place, does not hold the gold. A mark that only the page carries is still free.

### A bullet that starts a line (rule `bullet_free`)

A bullet glyph (`•`, `‣`, `◦`, `▪`, `▶`, `∙`, `●`) that starts a line of the page is kept as a symbol, not folded away. A gold that writes the bullet finds it, and a gold that leaves it out still finds the line: the page's line-start bullet is free to leave out, as a list marker is. A bullet inside a line is text, and a gold that holds one does not find a page without it.

A bullet that starts the gold's first line or any line of it is free to leave out too (a list marker): a gold
`• CORTLAND` finds a page that writes the item as a list. An inline bullet in the gold stays text.

### A caret exponent (rule `caret_exponent`)

A typed caret exponent is the same syntax as a superscript, so it is graded as one, on the gold and the output alike
(law `caret-is-superscript`; `omni_parse_bench/reading/reader/carets.py`, the one place). Outside math, `base^exp` is
the base followed by a raised run: `10^2` is `10²`, `x^4` is `x⁴`, `m^-1` is `m⁻¹`, `x^{n+1}` is `x` and the raised
`n+1`. The exponent is a braced group (read without its braces), a parenthesized group (read with its parentheses)
or a run of digits and letters with an optional leading sign. The base is the character right before the caret: a
letter, a digit or a closing bracket. A caret with no base (`^2`), with a space after it (`a ^ b`) or with no
exponent stays a literal caret. An exponent that has Unicode superscript glyphs (digits, raised signs `⁺` `⁻`, and `⁼`, `⁽`, `⁾`, `ⁱ`, `ⁿ`) is written as them, and the rest
as a `<sup>` run, so the run then follows every rule of a raised run (the quantity exponent, the either reading of
a raised run glued to a word: `kg/m^2` is found in `kg/m2`). Text in `<sup>`, `<sub>` and `<code>`, and the
inside of a math span (`$x^2$`, `\(..\)`), is left alone; a math span holds the same raised run in its own reading.
A raised run is one atom in all three forms (law `raised-run-whole`, `Cell.tail`): a gold's run must equal the output's whole run (a plain gold of digits or letters meets a raised run whole or not at all: `Quartile2` is found in `Quartile<sup>2</sup>`, not in `Quartile<sup>e2</sup>`, relation M690; only a gold's plain marks, 1 to 3 of `† ‡ * § ¶` glued to a number in a table cell, meet part of a raised run of marks that is as long or longer: `178.3**` is found in `178.3 <sup>***</sup>`, present-text.md, relation M688), so `x²` is not found in `x^23`, `x²³`, `x<sup>23</sup>` or `x^2x` (a bare caret takes the maximal run of digits and letters; braces delimit it), and a run is free to leave out only whole, as a footnote mark is: no insertion stops inside a run, so `e^x` is not found in `e^qx`, and a raised run glued between a word and a letter or digit, or a sign (`+`, `−`, and `-` only after a one-letter base and an exponent run in `<sup>`, not a glyph digit run (`x²-y`, `e^7-x`, `X^2-ray` are written with the glyph and keep their free mark, case `text-raised-glyph-before-hyphen`): `e^q-x`), is text, not a footnote mark (a dash `—` `–` or a hyphen after a raised run glued to a prose word is punctuation: `d'Avaray⁵—who` keeps its free mark), and costs as a mark inside a word does (a raised digit in `sup_digits`; relation M685, cases `text-raised-inserted-*`). A raised run is also a letter at a word edge: a word that continues it with no blank ends no window, so `x²` is not found in `x²y` as `cat` is not found in `cats` (cases `text-raised-word-edge*`). Cases: `text-raised-*`.
Cases: `text-caret`, `text-caret-glyph`, `text-caret-sup`, `text-caret-sup-gold`, `text-caret-unit`,
`text-caret-sign`, `text-caret-braced`, `text-raised-mark-before-dash`, `text-raised-mark-before-hyphen` (I) and `text-caret-spaced`, `text-caret-alone`, `text-caret-other` (P).

## Math and combs

### A math span (rule `math_spans`)

A math span written in the text of an output (`$..$` and `$$..$$` as `mathspans` pairs them, so a price stays text, and `\(..\)` and `\[..\]`) is one `Math` token carrying its source, as a `<math>` element is, and compared as the text it renders (`$\alpha$` reads `α`, `$x^2$` reads `x2`, as the text view writes them; its delimiters and TeX commands are not text, and math too long or too spaced to read is compared as written). A span that crosses a change of markup or a line is left as text.

### A glyph exponent in a raised or lowered run (relation M696)

A unit with an exponent written as superscript glyphs (`kg⁻¹`, `m²`) reads the same bare, inside a `<sub>` or `<sup>` run, or in both: the number that keeps the sign of the exponent's dash is printed as its digits, so the sign is never read twice (`kg⁻¹` is not `kg--1`). A changed exponent (the sign dropped, another digit) stays a different text.

### Held spans and markdown emphasis (relation M695)

A markdown output is turned to html with its math spans and tables held out of the markdown parse, and holding is invisible to it: a placeholder is flanked as the first (left side) or last (right side) character of the span it replaces, so `**a** $x$**. Later** $y$ **b**` bolds as the same text with plain words for the spans does. An adapter that puts an `<img>` of its own into markdown ends its html block with a newline (`markdown.inserted`); html a system wrote stays as CommonMark reads it.

### A math span across inline markup (rule `math_across_markup`)

A `$...$` span is read across inline markup: `$<b>U</b>$`, `<b>$</b>U$` and `$U<i>$</i>` are the span `$U$`, and
its markup is what its parts have in common. Rule `quantity_spec` (chain) keeps the formula's reading exact where
this reads more of it: the sign before a digit inside a formula is exact like the digit, and a window does not
start at the digit after it, so `$x^2$` is not found in `$x^<b>-2</b>$` at any budget.

### A filled comb (rule `comb_runs`)

A form field printed one box per character, once filled, reads as the characters joined. The rule holds in the gold
and in the output, in both directions, and in every text test (`present`, `absent`, `order`, `repeat`,
`table_cell`, `verbatim`). A page may write one field joined (`18505`), one space apart (`1 8 5 0 5`) or between
bars (`|1|8|5|0|5|`, `1 | 8 | 5 | 0 | 5`); all agree. Both readings are always read: the page and the gold joined, and
both as written. A positive claim (present, order, repeat, verbatim, table_cell, list, heading) passes if either
reading satisfies it, so there is no minimum run: `1 2` and `12`, `A B` and `AB` agree, as do three boxes, and a
claim that holds on the characters as written (`1 8 5` in `1 8 5 0`) holds (relation M601, subsuming M571). `absent` reads the page
joined, as the reader gives it. At most `chain.MAX_READINGS` readings of a page are read (struck text, combs, footnote
marks: 2 to the power of the features it has); past it the page is read as printed and with all its features out.

- **A comb** is a run of two or more single capital letters or digits, each separated from the next by one ASCII
  space or by `|` with one optional space either side. A `|` against the run (`|1|8|5|`, `|1 8 5|`), or beside one
  with a `|` inside, goes with it. A single capital letter before a comb joins it (`N 1 8 5` is `N185`). A spaced
  run of single digits is a comb wherever it stands (`1 2 3 4 5` is `12345`). A `|` draws a box: in a barred run
  every cell is one box, a letter after the digits too (`1|2|A` and `|1|8|5|A|` are `12A` and `185A`); in a run of
  blanks a capital after the digits is a unit or a label, not a box (`0.005 8 8 S` keeps its `S`). An underscore is
  no separator (`1_2_3` is not `123`: underscores are usually fill lines).
- **A segmented field** is digit pieces with a printed `/`, `-`, `.` or `,` between them (`12 / 03 / 1980`,
  `1 2 / 0 3`, `(5 5 5) 1 2 3 - 4 5 6 7`, `35 , 000`, `1 250 , 00`). It loses the spaces round its separators and
  joins the single digits of its pieces. So `12 / 03 / 1980`, `1 2 / 0 3 / 1 9 8 0` and `12/03/1980` agree,
  `(5 5 5) 1 2 3 - 4 5 6 7` is `(555) 123-4567`, `35 , 000` is `35,000`, and `1 250 , 00` is `1 250,00` (a
  French amount keeps its thousands space). A comma or a point needs a space either side; a hyphen needs a comb
  beside it; a slash needs spaces either side and a second slash or a comb beside it. `1, 2, 3`, `10 - 20`,
  `6351 / 409`, `1 1/2` and a decimal or leading-point number (`3.31 .31`) keep their reading.
- **Not touched:** lower-case single letters (`a b c d`); scripts without capitals;
  groups of two or more characters (`1 85 05`, `1 132 650`, `10 000`, `35 000 €`) and words (`Total Due`), which
  keep the spaces they have (`digit_runs` still makes a space between two digits exact there); a run glued to a
  letter, a digit, a sign, a point, a comma, an apostrophe, a slash or a hyphen before it (`A-1 2 3`, `1.2 3 4`) or
  after it (`1 2 3.5`, `1 2 3%`); a break, a no-break space or two spaces between boxes.

The blank comb after a `blank_after` label is a different rule ([present-text.md](present-text.md#blank-fields-blank_after)).

### Footnote marks have two readings (rule `marks_any`, M572)

A raised run (`<sup>` or Unicode superscript glyphs) after a host (a word, a single letter, a closing bracket) and a bracketed number are read two ways: as printed (a mark of at most `caps.MARK_CHARS` = 3 characters, or one raised word of at most `caps.INTERLINE_CHARS` = 12 characters directly after a struck run as an interlined correction, is free; a unit exponent or boundary superscript digit run is capped at `caps.EXPONENT_DIGITS` = 2 digits; anything longer is page text) and with `marks_any`, in which every such run, of any length and content, is a Mark, removed from the reading. A positive claim passes if either reading satisfies it, so `Smith` and `Smith1234` both pass on `Smith<sup>1234</sup>`, `R` and `R2` on `R<sup>2</sup>`, `xn` on `x<sup>n</sup>`, and `Smith and` on `Smith<sup>abcd</sup> and`. The gold is never read with its raised runs removed (`m²` does not meet `m³`). An exponent (a raised run after a digit, or after a sign glyph) is no mark. The page's readings (struck, comb, marks) number at most `chain.MAX_READINGS`; a page with more features is read as printed and with all of them out. Relation M572 (no digit-count cliff), mutants killed.

## Symbol classes

- CJK clause punctuation kept outside the width fold is `， ． ： ； ！ ？`.
- CJK separators that bound a run are `– — ， 。 ； ： ！ ？ 、 （ ） ［ ］ ｛ ｝ 【 】 「 」 『 』 〈 〉 《 》`.
- CJK middle dots folded to middle dot are `ㆍ ・ ･ ‧`.
- Full-width closing brackets are `） ］ ｝`.
- Spacing accents combined onto a preceding letter are `´ ¨ ˜ ˆ ˚ ¸ ˘ ˇ ˙ ˝`.
