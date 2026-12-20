# The reader

The reader turns an output's html and a gold string into tokens by the same reader with the same rules. It lives
in `omni_parse_bench/reading/reader/`. Each rule below is named, and all of them are always applied. The rules
change what a test can see. The table lists the basic rules; the sections below give the rest.

Every character property the reader and the chain read (category, decomposition, name, NFKC, case folding, script, grapheme cluster) comes from one Unicode Character Database, version 18.0.0: `unicodedata2` 18.0.0, the `regex` module's tables (the version it ships) and a case-folding table generated from CaseFolding-18.0.0.txt (`omni_parse_bench/reading/ucd.py`). The interpreter's own `unicodedata` and `str.casefold` are not read, so a score does not move with the Python build. `tests/laws/test_unicode_version.py` holds the three equal.

| rule | what it does |
|---|---|
| `visibility` | Text the page hides is not read: `hidden`, an inline style `display:none` or `visibility:hidden`, `<template>`, `<noscript>`, `<input type=hidden>`, and everything inside them. `aria-hidden` text is printed, so it is read. Stylesheets are not evaluated: a class that hides text is read as visible. |
| `alt_text_out` | Image alt text (an `alt` attribute; markdown is converted to html by the adapter, so `![..](..)` left in html text is literal text) is not page text. A figure contributes its caption. |
| `cell_windows` | A window of text never joins two table rows, nor a cell and text outside every table; adjacent cells of one row may form one window, their seam read as one blank (`row_windows`). Paragraphs and lines do not stop one. |
| `sup_exponent` | A `<sup>` (or a Unicode superscript) right after a digit is an exponent and part of the number: `10<sup>2</sup>` and `10²` are both `10^2`, never `10` and a footnote mark. |
| `caret_exponent` | A typed caret exponent outside math is a superscript run, as `<sup>` and a Unicode superscript are (proposition `caret-is-superscript`): `10^2` is `10²` is `10<sup>2</sup>`, `x^4` is `x⁴`, `m^-1` is `m⁻¹`. See [A caret exponent](#a-caret-exponent-rule-caret_exponent). |
| `tokens` | Text is read as tokens at grapheme-cluster edges (below), not as characters. |
| `text_fold` | The Id to exact fold (compatibility forms, typography, invisible characters, leaders, look-alike symbols) runs between the quantity scan and word tokenization, so Text tokens are fixed once per output. A quantity keeps its spelling through it. |
| `dash_signs` | An en dash, em dash or minus sign is read as one `-`, character for character, so offsets stay; line-break wrap hyphens (em dash included, minus `−` excluded) follow [list_markers.md](list_markers.md) (case `text-dash-sign-fold`). |
| `separator_dash` | A hyphen (`-`, U+2010, U+2011) with one blank on each side, after a word, number or `%` and before a number or currency sign, is a separator, not the sign (`net - 5`, `10 - 20`). A sign binds only when glued to its number, so a spaced U+2212 is a symbol before the number too (cases `text-separator-dash`, `text-separator-minus`). |
| `window_edges` | A match may start or end at a letter / non-letter boundary inside a glued run (`¾` is found in `a¾`; `5` is found in `x-5`, the hyphen read as a `Sym`, not a sign), never inside a digit run or at a letter / digit seam: `5` is not found in `a105` or `x5`, `kg` not in `5kg` (cases `text-window-digit-run`, `text-window-unit-seam`). |

Fold operations of the Id to exact step (`reading/fold.py`, `FOLD`, run once in this order): `nfc`, `primes`,
`nfkc`, `wingdings` (check boxes), `sara_am` (the Thai and Lao sara am is one letter however encoded), `chillu`, `arabic_joining`
(Arabic and Persian yeh and kaf), `invisible` (invisible, private-use and bidi characters, variation
selectors), `boxes`, `leaders` (runs of dots, dashes, underscores),
`typography` (dash, quote, space and arrow families; the Hebrew gershayim `״` is its own mark and stays, case `text-gershayim-kept`, proposition *Each fold family folds exactly the set it names*), `ellipsis_cjk` (`…` as `...`; the full-width compatibility marks as ASCII; the ideographic marks `。` `｡` `、` `､` `﹑` stay their own marks in this fold: they equal `.` and `,` at folded only, between letters, in the match; proposition [Script punctuation equals its Latin counterpart at folded and differs at cased](laws.md#script-punctuation-equals-its-latin-counterpart-at-folded-and-differs-at-cased), cases `fold-cjk`, `fold-cjk-ideographic`), `aliases` (look-alike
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

### One reading

An output is read once, and every test type judges that one reading; a test never reads the page again or
rebuilds a page from a text.

### Tokens

Tokens are fixed for an output: no later step splits or joins one.

| class | what | example |
|---|---|---|
| `Word` | a run of letters (and digits glued to them) in a script that writes spaces; one grapheme cluster in Han (`〇` and the Hangzhou numerals included), kana, Thai, Lao, Khmer, Myanmar and Tibetan; Hangul is a spaced script, a run of syllables | `Total`, `self-aware`, `don't`, `x123y`, `税`, `กี` |
| `Qty` | a quantity | `-1,240.5`, `45%`, `$45`, `3万`, `½`, `1.2.3`, `10²` |
| `Sym` | any other visible character; a hyphen or apostrophe between two letters is not one: it stays in the word | `:`, `(`, `☒` |
| `Space` | the gap between two tokens on a line | |
| `Break` | the boundary between two lines or blocks | |
| `Mark` | a footnote mark: a `<sup>` of 1 to 3 digits (signs between them included, `a²⁻³`) or `* † ‡ § ¶` glued to the end of a word or figure (set off by blanks between two words or figures it is page text the claim must spell), a bare `* † ‡ § ¶` glued after a word (`word*`, `Smith†`) (`#` is not a footnote mark anywhere: `C#` is text), or `[n]` and `[^n]`, not right after a digit (the reading `marks_any` makes every superscript run of any length and content, a glued superscript-glyph run, and a `[n]` of any digits a footnote mark) | `¹` in `Smith¹` |
| `Wrap` | a hyphen at the end of a line, directly after a letter, before a lowercase letter; the line break is part of it | `self-⏎aware` |

A space between two Han or kana characters is not content, and the reader drops it. A ZWJ or ZWNJ that draws something (between Arabic-script letters that join, after a virama, between emoji)
is part of the word it sits in; one that draws nothing is dropped (proposition `joiners`). Every other Default_Ignorable_Code_Point draws nothing and is dropped inside a word (the combining grapheme joiner U+034F, the Khmer inherent vowels, the variation selectors, reserved ignorables, a Hangul filler outside Hangul), except the tag characters of an emoji tag sequence, which change the flag drawn and are part of its grapheme, and the Mongolian free variation selectors U+180B to U+180D and U+180F, which choose a letter's form and are kept, and a Hangul filler inside Hangul. A combining mark belongs to its base. A vowel mark is a skippable cell: the Arabic harakat and the Hebrew points. A page that leaves a gold's mark out still matches; marks present on both must be the same, and a wrong mark or one only the page has costs an edit (proposition *Each fold family folds exactly the set it names*). A boundary between two script classes is an edge,
so `iPhone手机` is `iPhone`, `手`, `机`.

### Token boundaries and cell kinds are decided once

The chain compares cells (a grapheme cluster, an atomic quantity, a blank, a break, a wrap), and each cell has a kind. Token boundaries and cell kinds are decided once, by the one reading; a match level changes only the compared forms cells are compared by (A1, A6). A cell's kind is decided by its character and by its role among its neighbours: the `¹` of `p¹` is a mark cell at both levels (it is attached to its base), and the `²` of `m²` is a superscript-digit cell at both levels; their compared forms are `¹` and `²` at `cased` and the plain digit only at `folded`, so a plain digit and a superscript one are the same digit only at `folded`, because only their compared forms meet. A neighbour gives a cell one of these roles:

- **glued to a word or a number:** a letter or digit glued to a digit, so that an edit of it is never ordinary (`7ab`, `FY2023`); a cell glued to the cell before it inside one number or code is one atom with it.
- **between two numbers:** a letter between two digits (`0x1`, the operator spelling), the sign of a quantity, the sign of an exponent.
- **superscript or subscript (its compared form is plain only at `folded`):** a superscript or subscript digit glued after a word (the word's digit), a unit letter bound to a superscript exponent (`m²`), a plain digit read from a superscript form (`10<sup>5</sup>`), a superscript digit set apart by a blank or a mark (`Name <sup>1</sup>`, never a plain digit), and the later cells of a superscript run (`x²³`).
- **in a row or a block:** the blank between two adjacent cells of one table row; the break between two blocks, which a `<br>` is not.
- **at a quantity's edge:** the number part of a quantity that carries a currency sign, a unit or a percent sign (`$677`, `12 kg`, `12%`).
- **optional:** a struck run, a footnote mark or an adjacent blank, which a match may skip as one step.

### A stray `<` (rule `stray_lt`)

A `<` directly before a letter that no `>` closes before the next `<` (or the end of the page) is text, not the start of a tag, so the text after it stays visible: `if x <y then`, `p <q and Total due`, `<title>x <q</title>`. A tag that is closed (`<b>`, `<a href="x>y">`) is read as before.

## Who reads how

**The proposition.** Every test type that reads text reads it on the chain, or its row in [schema.md](schema.md) has a
written reason from a fixed list (`schema.OFF_CHAIN`): `math-semantics` (an equation is compared by what KaTeX
renders: `present.latex`), `reverse-direction` (it asks what the page holds that the gold does not:
`no_invented_text`), `structure-only` (markup, counts or labels: `layout_kind`, `layout_absent`, `max_tables`,
`empty_cell_ratio`, `no_block_in_cell`, `alt_text`). Text a row locates still goes through chain matching
(`heading_levels`, `list_markers` and `format` locate their text on the chain). `format` places a span that starts or ends inside a word (`l'<i>Histoire`) by its letters and reads the marks on exactly the span's letters (cases `fm-subword-elision`, `fm-subword-spill`). Nothing is pending. A test (`tests/package/test_schema.py`) fails when a row is off the chain without a reason.

Every test that reads page text reads it through the one chain (the same folds: Arabic yeh and kaf, chillu,
variation selectors, footnote marks, wrapped words, struck runs):

| Type | Reads like `present` on | Differs |
|---|---|---|
| `no_invented_text` | letters fold (yeh, kaf, chillu, variation selector) | none |
| `heading_levels`, `list_markers` | heading and item text: footnote marks, flat wraps, folds | none |
| `format` | its span text still reads by the marks fold (position-aligned with the marks) | not the chain |
| `blank_field` | label in a table cell (footnote mark free), struck entries (element or overlay letters) | none |
| `table_cell` | section row (footnote mark free) | a trailing `...` is text in the cell itself, free only in a relation's text |

`format` reads differently: it finds its span by the marks fold (`Token.marks` from `reader.read`), which is aligned by position
with the per-character marks of the page, so it is not the chain's reading; the difference is recorded, not
removed. Struck text is read by one rule, everywhere: a struck run (`<s>`, `<strike>`, `<del>`, letters with a
strike overlay `U+0335`/`U+0336`, a `line-through` style) of any length is optional (proposition `struck_is_optional`): the
page is read as written and without it, and a positive claim (present, order, repeat, table_cell, list,
heading) passes if either reading satisfies it. An `absent` claim is the negation of `present`, so
it fails where any reading, struck text as printed included, finds the text; `no_excess_repeats` and `page_near_empty` read
the page as it is printed. There is no length limit and no cliff: adding or
removing one struck character never turns a pass into a fail if the other reading still holds.

(cases `hl-wrap-flat`, `lm-footnote-mark`, `ni-arabic-kaf`, `blank-cell-footnote-label`, `blank-struck-overlay`,
`cell-section-footnote-mark`, `vb-struck-glued`, `vb-wrap-flat-is-text`, `cell-content-leader`)

## Quantities

### What a quantity is

A quantity is read once, on the raw characters, before any fold:

- a sign belongs to it when it stands right before the digits and what comes before it is a start of line, a
  space, an opening bracket, `=`, an operator or a CJK character. After a letter or a digit with no space it is
  a `Sym`: `10-12` is `10`, `-`, `12`, and `x-5` is `x`, `-`, `5`. A spaced sign (`- 0.756`) is a sign only when no value
  stands before it: a letter, word or quantity before it makes it binary, as `x + 1` and `net − 5` (own cell);
- digits of one script, with `.`, `,` or `'` between two digits; `1,000`, `1000`, `1,5` and `1.5`
  are four different quantities, because equality is by spelling and the reader does not guess a locale. A
  space drawn narrower than 5mu between two digits (a thin or narrow no-break space) is typography, not a
  separator: the digits are one number with the value of the unspaced digits (proposition `A narrow space between digits joins them and a wide one ends the run`);
- an exponent: `e` and digits, a `<sup>` of digits, or Unicode superscripts, written `^` in its canonical
  spelling (`10²` and `10<sup>2</sup>` agree; `1e3` does not equal `10^3`);
- a suffix glued to the digits: `%`, `‰`, or a currency sign (Unicode `Sc`). Spaced-script letters glued to
  digits make one `Word` (`10kg`, `5a`, `A4`, `COVID19`), never exposing a bare number; unspaced-script letters
  bound the quantity (`5円` is `5` and `円`);
- a date: three or more integers joined by slashes (`12/05/2024`). A slash between two numbers bounds them
  (`1/2` is `1`, `/`, `2`); a fraction written as one, its glyph (`½`), about the fraction slash (`1⁄2`) or in
  case digits (`¹/₂`), is one quantity `1/2`.

A unit with a space (`10 kg`) is a quantity and a word; a unit is protected only when glued to its number.
CJK numerals (`三万`) are words.

### One reading of a number claim

A `number` argument is read like a `text` argument with a zero edit budget: on the chain, with the same reader, so a quantity, its sign, its unit or percent sign and its edges are read one way in both. The number path and the text path give one verdict on one claim.

A `number` argument is one canonical number written in the gold (the loader refuses any other, `runners.VALID_PRESENT`): optional parentheses, a sign (`-`, `−`, `－`, `﹣`, or en dash `–`), a currency sign (`$ € £ ¥ ￥ ￡ ￠ ＄ ￦`), digits of one script, matched as spelled (a Khmer, Kannada, Bengali or Devanagari number is its own spelling, fails on the ASCII digits and on another script, and is never compared by value: `int("٣")` is 3, a digit-script equivalence the scorer does not make; mixed scripts are refused) with thousands marks (`,`, `.`, a space, a no-break space, a thin space or a narrow no-break space, in groups of three) and a decimal part, an optional `%` or `％`, and one trailing `. , ; :`. Accepted: `5`, `-5`, `−5`, `5%`, `$5`, `$50.00`, `€5`, `(5)`, `5.`, `0.5`, `1,000`, `1 000`, `1.000`, `1,000.50`, `1.000,50`. Rejected, as ambiguous or not one written number: `.5`, `-.5`, `$.50` (no leading digit), `+5`, `1,5`, `1,2`, `16,17` (one comma before one or two digits may be two numbers), `12,34,56`, `1 234,56`, `5 %` and `5kg` (a space or a unit: write a `text` claim), `1.2E-5` and `1e5` (an exponent), `10²` (a superscript run), `1/2` (a fraction), `12。34` (an ideographic mark), `1٣` (two scripts). A claim of those forms is a `text` claim, read at the same chain with its own budget; the read of the page is the same for both.

### A sign glued before a number

A sign glued before a number stays a sign after the start of a line, a space, an opening bracket, a CJK character or a CJK punctuation mark (`。-2023`); a letter or digit before it makes the dash a hyphen. When letters are glued to the digits (`-3.2x1.5x0.8`), the whole run is one `Word` that starts with its sign, and the sign is exact like the digits (`digit_exact`): adding or dropping it fails at any budget.

### A leading-dot decimal (rule `leading_dot`)

A decimal written without its integer part (`.5`, `-.5`, `$.50`, `.5kg`) is one `Qty`, scanned at the same places as any quantity (after a space, a bracket, the start of a line; not after a letter or digit, so `x.5` is `x`, `.`, `5`). Equality is by spelling: `.5` is not `0.5`, and a budget can no longer drop its point. It also takes a spaced sign (`− .5`) and a fraction (`1/.5`) as one quantity.

A currency sign binds a number written with a leading decimal point across one space too (`$ .5`, `$.5`): the
quantity is `$ .5`, so a bare `.5` is not found in it.

### A decimal point written raised

A raised dot (`·`, `∙`, `・`, `･`) is not `.`: the fold has no decimal middle-dot rule, so `2·3` and `2.3` differ in the gold and in the output (a test that wants the equivalence declares it as `args.equiv`). A leading raised dot before digits (`·05`, `p<・05`) is read as a decimal by the quantity scan, which reads it as `.` in the quantity's spelling; after a letter, a closing bracket or a CJK character it is a separator (`太原·2020`, `(a)·1`). `⋅` and `•` are not decimal points. The middle dots of CJK text (`ㆍ ・ ･ ‧`) are one dot `·` outside a number. A decimal point in decimal position is `.` or `．`.

### Full-width marks between digits (rule `fullwidth_marks`)

A full-width comma (`1，234`) is the ASCII comma, in the gold and in the output. An ideographic, half-width or small ideographic full stop or comma (`12。34`, `1、234`, `1､234`, `1﹑234`) is its own mark between two digits, never the ASCII one, at cased and at folded (`num-comma-glyphs`; between letters it equals `.` or `,` at folded only; proposition [Script punctuation equals its Latin counterpart at folded and differs at cased](laws.md#script-punctuation-equals-its-latin-counterpart-at-folded-and-differs-at-cased); the number classes are in [present-number.md](present-number.md)). A full-width comma that does not stand between two digits is a list comma that the fold spaces (`1。13，3。99`) and is no part of the number. Left open: a list comma against `, ` (a space the output adds costs one edit).

A full-width comma between digits inside an open bracket of the line is the ASCII list comma (any number of digits
after it), so `(1。13，3。99)` is `(1。13,3。99)`.

### A run of magnitude characters is one span (rule `quantity_spec`)

A glued run of CJK magnitude characters, or of (digits magnitude) pairs (`3千万`, `3千5百万`), is one quantity: the
maximal run is protected and no witness stands inside it, so `3千` is not found in `3千万`.

## Units

### A unit after a number (rule `unit_after_number`)

Two space-free joins only (from cased on, both directions): number|symbol (`4.8 %` == `4.8%`, `$ 5` == `$5`) and number|currency sign of an unspaced script (`5 円` == `5円`), the free blank of proposition [In a claim that writes a quantity and its percent or currency sign the blank between them is free](laws.md#in-a-claim-that-writes-a-quantity-and-its-percent-or-currency-sign-the-blank-between-them-is-free). A run of one to three letters is joined to its number only when glued (`4.8kg`, `10кг`, [chain.md](chain.md)); spaced from it, it is a word and its blank an ordinary blank (`4.8 kg` is not `4.8kg`). No unit or currency-code dictionaries. A bare-number gold (`5`) matches `$5` (`Sc`), `5%`/`5‰`, `5円`, or spaced `5 kg`, never glued `5kg`, `5кг`, `5a`, `5th`, `5G` (`number_in_qty`, [present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)).

A sign after an `x` or `×` that stands right after a digit (`3.2x-1.5`, `3.2×−1.5`) is a sign: the letter is a dimension operator between two numbers. A sign after any other letter is a hyphen.

A `√` with an operand (`√2`, `√x`, `√(a+b)`, `√ 2`) is a root, not a tick, even when the operand is a quantity or a bracket that the text fold of the stretch before it cannot see: the fold is told what follows the stretch. A root against a checked box is one symbol substitution.

### Spaced suffixes and unit exponents (rules `qty_spaced_suffix`, `unit_exponent_dash`, `qty_suffix_across_sup`)

- `qty_suffix_across_sup`: after the exponent of a unit (the number whose dash `unit_exponent_dash` read) a unit word is the next unit, not a suffix of the exponent: `M−1s−1` and `M<sup>−1</sup>s<sup>−1</sup>` both read `M`, `−1`, `s`, `−1`, so a `1s` (one second) in the gold is never found in `M<sup>-1</sup>s`.

- A raised `e` after a number written with a decimal point or comma (`0.003<sup>e</sup>`) is a footnote letter,
  read as any other superscript letter after a number (`0.003<sup>a</sup>`): a separate word, so the number is found
  (case num-sup-letter). The French ordinal `1<sup>e</sup>` (after a whole number) still reads as the word `1e`.

- A CJK magnitude (`十百千万億兆萬亿`) glued to a number is part of the quantity; one space before it makes it a word with an ordinary blank (`2100 万` is not `2100万`; a gold `2100 万` is found in `2100<br>万`, the break being a blank). A bare `3` is found in `3 万` (`number_in_qty`), and `億` and `亿` are two spellings of two magnitudes. A 1 to 3 letter run glued to a number (`20kg`, `6.5ft`, `200µL`) is part of the quantity at every scoring level (`Text`, `cased`, `folded`), so any letter change fails at every edit budget; spaced from the number it is a word (`20 kg`).
- `unit_exponent_dash`: a dash directly after a 1 to 3 letter run (`is_short_letter_run`) followed by one digit at the end of the token is a signed unit exponent only for a glued unit run: one glued to its number (`5kg-1`, `5m-3`) or joined to such a run by `·`, `⋅`, `×` or `/` (`5kg·m-2`); an explicit superscript such as `K<sup>-1</sup>` is always an exponent, and a space before the dash keeps it a sign as in `dm -3`. A run spaced from its number is a word, so its dash is a code hyphen and the digits are unsigned (`5 kg-1`, `kg-1`, `sr−5`, `x-5`, `F-16`, `model m-3`, `W·K-12`).

### Unit chains (rule `quantity_spec`)

There is no unit dictionary (`qtyscan.is_short_letter_run`, `MAX_TRAILING_UNIT_LETTERS = 3` in `reading/reader/qtyscan.py`; `chain/cell_build/exponents.py:exp_context`): any 1 to 3 letter spaced-script run glued to a number is treated as its unit by shape, with exponents (`-1`, `<sup>2</sup>`, `²`, `^-2`) and further short letter runs joined by `·`, `⋅`,
`×` or `/` (`125ng/mL`, `250kb/s`, `0.25m²`, `0.010mol·kg⁻¹`). Spaced from the number the run is a word, and so is each run after it.

A run glued to more letters or digits (more than 3 letters, or a trailing digit such as `min1`) does not bind as a trailing unit: in `5 kg·m/s2` or `428 ml min1`, the spoiled run stays a word/code (`reading/reader/qtyscan.py:_qty_suffix`).

## Words, marks and bullets

### A word broken at a line end (rule `wrap_flat`)

A hyphen directly after a letter (or a mark) and followed by one or more spaces and a letter (`develop- ers`, `self- aware`, `HAR- BOR`) is read as a word wrapped at a line end, in the gold and in the output. From cased on, the hyphen and the space are free to keep or drop (`developers`, `develop-ers`, `develop- ers` all agree; `self- aware` equals `self-aware` and `selfaware`), and the halves of the word are no word edges (`wrap_edge`); at exact the hyphen and the space are ordinary cells. A hyphen after a digit, or before a digit or a symbol, is no wrap, nor is one whose two letters differ in case (`abC- def`, `abc- DEF`; a titlecase letter such as `ǅ` is neither case). The absent test reads the same way, so a forbidden reading printed `har- bor` is caught.

### The space a footnote mark leaves (rule `mark_space`)

A bracketed list of numbers (`[12, 13]`, `[3-5]`) is a footnote mark like `[12]`. The space that follows a mark left out of the reading (cased and folded) is free in the output, so `Smith [12] and Jones` is `Smith and Jones` in present, order and repeat; the digits around a mark stay exact, and a gold that holds a mark compares it. Left open: `repeat` reads a list mark and a gold that holds its own mark on its own text view.

### A footnote mark in the gold (rule `marks_compared`)

A footnote mark in the gold (`x[2] and y`, `Smith [12] and Jones`, `word*`, `Smith†`) is read as a `Mark` and compared at every level: a page without it, or with another mark in its place, does not hold the gold. A mark that only the page carries is still free.

A footnote mark is attached to the token immediately before it, its base. A gold mark is held only by an output mark of the same text whose base is the token aligned with the gold mark's base; a mark's text never changes under an edit, and edits to its base or a move to another word cost as usual.

### A bullet that starts a line (rule `bullet_free`)

A bullet glyph (`•`, `‣`, `◦`, `▪`, `▶`, `∙`, `●`) that starts a line of the page is no fold: it stays a symbol of the text, and the reader gives it the role of a list bullet. A gold that writes the bullet finds it, and a gold that leaves it out still finds the line: the page's line-start bullet is free to leave out, as a list bullet is. A bullet inside a line is text, and a gold that holds one does not find a page without it.

A bullet that starts the gold's first line or any line of it costs one edit when the page draws no bullet there: a skippable cell is free on the page and costs in a claim. A gold `• CORTLAND` finds a page that writes the item as a list at no edit, and a page that writes the line as plain text at one. An inline bullet in the gold stays text.

### A caret exponent (rule `caret_exponent`)

A typed caret exponent is the same syntax as a superscript, so it is graded as one, on the gold and the output alike
(proposition [A typed caret exponent is the superscript run it writes](laws.md#a-typed-caret-exponent-is-the-superscript-run-it-writes); `omni_parse_bench/reading/reader/carets.py`, the one place). Outside math, `base^exp` is
the base followed by a superscript run: `10^2` is `10²`, `x^4` is `x⁴`, `m^-1` is `m⁻¹`, `x^{n+1}` is `x` and the superscript
`n+1`. The exponent is a braced group (read without its braces), a parenthesized group (read with its parentheses)
or a bare run: a signed number (digits with at most one decimal point) or a letter run with trailing digits (`e^x7`, `e^xa`); a run that starts with a digit ends at its last digit, so `x^2y` is `x²` and the baseline `y`. The base is the character right before the caret: a
letter, a digit or a closing bracket. A caret with no base (`^2`), with a space after it (`a ^ b`) or with no
exponent stays a literal caret. An exponent that has Unicode superscript glyphs (digits, superscript signs `⁺` `⁻`, and `⁼`, `⁽`, `⁾`, `ⁱ`, `ⁿ`) is written as them, and the rest
as a `<sup>` run, so the run then follows every rule of a superscript run (the quantity exponent, the either reading of
a superscript run glued to a word: `kg/m^2` is found in `kg/m2`). Text in `<sup>`, `<sub>` and `<code>`, and the
inside of a math span (`$x^2$`, `\(..\)`), is left alone; a math span holds the same superscript run in its own reading.
A script run that holds a script is one run: a claim's window covers it whole or not at all. A superscript run is one atom in all three forms (proposition `raised-run-whole`, `Cell.tail`): a gold's run must equal the output's whole run (a plain gold of digits or letters meets a superscript run whole or not at all: `Quartile2` is found in `Quartile<sup>2</sup>`, not in `Quartile<sup>e2</sup>`; only a gold's plain marks, 1 to 3 of `† ‡ * § ¶` glued to a number in a table cell, meet part of a superscript run of marks that is as long or longer: `178.3**` is found in `178.3 <sup>***</sup>`, present-text.md), so `x²` is not found in `x^23`, `x²³`, `x<sup>23</sup>` or `x^2x` (a bare caret takes the maximal run of digits and letters; braces delimit it), and a run is free to leave out only whole, as a footnote mark is: no insertion stops inside a run, so `e^x` is not found in `e^qx`, and a superscript run glued between a word and a letter or digit, or a sign (`+`, `−`, and `-` only after a one-letter base and an exponent run in `<sup>`, not a glyph digit run (`x²-y`, `e^7-x`, `X^2-ray` are written with the glyph and keep their free mark, case `text-raised-glyph-before-hyphen`): `e^q-x`), is text, not a footnote mark (a dash `—` `–` or a hyphen after a superscript run glued to a prose word is punctuation: `d'Avaray⁵—who` keeps its free mark), and costs as a mark inside a word does (a superscript digit in `sup_digits`; cases `text-raised-inserted-*`). A superscript run is also a letter at a word edge: a word that continues it with no blank ends no window, so `x²` is not found in `x²y` as `cat` is not found in `cats` (cases `text-raised-word-edge*`). Cases: `text-raised-*`.
Cases: `text-caret`, `text-caret-glyph`, `text-caret-sup`, `text-caret-sup-gold`, `text-caret-unit`,
`text-caret-sign`, `text-caret-braced`, `text-raised-mark-before-dash`, `text-raised-mark-before-hyphen` (I) and `text-caret-spaced`, `text-caret-alone`, `text-caret-other` (P).

## Math and combs

### A math span (rule `math_spans`)

A math span written in the text of an output (`$..$` and `$$..$$` as `mathspans` pairs them, so a price stays text, and `\(..\)` and `\[..\]`) is read as the text KaTeX draws for it, as a `<math>` element is: its tokens are ordinary tokens marked as drawn by maths, the same tokens as the same drawing written in HTML or Unicode (A2; `$\alpha$` reads `α`, `$x^2$` reads `x` and a raised `2`, `$\frac{1}{4}$` reads `1⁄4` as `¼` does). Its delimiters and TeX commands are not text, and maths too long or too spaced to read is compared as written. A span that crosses a change of markup or a line is left as text.

### A glyph exponent in a superscript or subscript run

A unit with an exponent written as superscript glyphs (`kg⁻¹`, `m²`) reads the same bare, inside a `<sub>` or `<sup>` run, or in both: the number that keeps the sign of the exponent's dash is printed as its digits, so the sign is never read twice (`kg⁻¹` is not `kg--1`). A changed exponent (the sign dropped, another digit) stays a different text.

### Held spans and markdown emphasis

A markdown output is turned to html with its math spans and tables held out of the markdown parse, and holding is invisible to it: a placeholder is flanked as the first (left side) or last (right side) character of the span it replaces, so `**a** $x$**. Later** $y$ **b**` bolds as the same text with plain words for the spans does. An adapter that puts an `<img>` of its own into markdown ends its html block with a newline (`markdown.inserted`); html a system wrote stays as CommonMark reads it.

### A math span across inline markup (rule `math_across_markup`)

A `$...$` span is read across inline markup: `$<b>U</b>$`, `<b>$</b>U$` and `$U<i>$</i>` are the span `$U$`, and
its markup is what its parts have in common. Rule `quantity_spec` (chain) keeps the formula's reading exact where
this reads more of it: the sign before a digit inside a formula is exact like the digit, and a window does not
start at the digit after it, so `$x^2$` is not found in `$x^<b>-2</b>$` at any budget.

### A filled comb (rule `comb_runs`)

A form field printed one box per character, once filled, reads as the characters joined. The rule holds in the gold
and in the output, in both directions, and in every text test (`present`, `absent`, `order`, `repeat`,
`table_cell`). A page may write one field joined (`18505`), one space apart (`1 8 5 0 5`) or between
bars (`|1|8|5|0|5|`, `1 | 8 | 5 | 0 | 5`); all agree. Both readings are always read: the page and the gold joined, and
both as written. A positive claim (present, order, repeat, table_cell, list, heading) passes if either
reading satisfies it. A comb is three or more single boxes with one spacing: `1 2 3` and `123`, `A B C` and `ABC` agree, while a
pair (`1 2`, `A B`) is two tokens and no comb. A claim that holds on the characters as written (`1 8 5` in `1 8 5 0`) holds. `absent` reads the page
joined, as the reader gives it. 
- **A comb** is a run of three or more single capital letters or digits, each separated from the next by one ASCII
  space or by `|` with one optional space either side. A `|` against the run (`|1|8|5|`, `|1 8 5|`), or beside one
  with a `|` inside, goes with it. A single capital letter before a comb joins it (`N 1 8 5` is `N185`). A spaced
  run of single digits is a comb wherever it stands (`1 2 3 4 5` is `12345`), except inside square brackets that hold
  only numbers: there it is a bracketed list of numbers, a footnote mark (`[1 1 3]` and `[72–1 1 7]` are marks, not
  `[113]` and `[72–117]`). A `|` draws a box: in a barred run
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

The blank comb after a `blank_field` label is a different rule ([present-text.md](present-text.md#blank-fields-blank_field)).

### Footnote marks have two readings (rule `marks_any`)

A superscript run (`<sup>` or Unicode superscript glyphs) after a host (a word, a single letter, a closing bracket) and a bracketed number are read two ways: as printed (a mark of at most `caps.MARK_CHARS` = 3 characters, or one superscript word of at most `caps.INTERLINE_CHARS` = 12 characters directly after a struck run as an interlined correction, is free; a unit exponent or boundary superscript digit run is capped at `caps.EXPONENT_DIGITS` = 2 digits; anything longer is page text) and with `marks_any`, in which every such run, of any length and content, is a footnote mark, removed from the reading. A positive claim passes if either reading satisfies it, so `Smith` and `Smith1234` both pass on `Smith<sup>1234</sup>`, `R` and `R2` on `R<sup>2</sup>`, `xn` on `x<sup>n</sup>`, and `Smith and` on `Smith<sup>abcd</sup> and`. The gold is never read with its superscript runs removed (`m²` does not meet `m³`). An exponent (a superscript run after a digit, or after a sign glyph) is no mark.

## Symbol classes

- CJK clause punctuation kept outside the width fold is `， ． ： ； ！ ？`.
- CJK separators that bound a run are `– — ， 。 ； ： ！ ？ 、 （ ） ［ ］ ｛ ｝ 【 】 「 」 『 』 〈 〉 《 》`.
- CJK middle dots folded to middle dot are `ㆍ ・ ･ ‧`.
- Full-width closing brackets are `） ］ ｝`.
- Spacing accents combined onto a preceding letter are `¨ ˜ ˆ ˚ ¸ ˘ ˇ ˙ ˝`.
