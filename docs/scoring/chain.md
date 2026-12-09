# The chain and the distance

A text claim is read at one scoring point of the chain (see [Terms](README.md#terms)), and matched by one distance. The code is `omni_parse_bench/chain/__init__.py`
(the points and the entry points), with `chain/core.py` (the shared vocabulary), `chain/cell_build/` (the cells),
`chain/cost.py` (the substitution cost), `chain/search.py` (the window search) and `math/mark_lattice.py` (footnote
marks in a window); the tokens come from `reading/reader/`, and `reading/fold.py` is the Id to Text fold, as a table of
operations. Every rule below is named, and every rule is always applied. `present`, `order`, `table_cell` and
`verbatim` text claims are matched this way.

## The scoring points

The gold and the output are read at the same scoring point, and the point fixes which edits are free.

| scoring point | what it adds to the one before | free in the distance |
|---|---|---|
| Id | every character the reader holds | nothing |
| Text | typography folded (the reader's fold); footnote marks kept | a wrapped hyphen of the output |
| Cased | footnote marks deleted | a space of the gold; a space between two Hangul syllables or two phrase-spaced clusters (both sides); a line break; a block break, except between two letters or digits |
| Words | case of words folded, `İ` as `i` first; a quantity keeps its case | the same as Cased |

A claim that needs its case (`exact_case`) is read at Cased with no budget: case-protected edits with a budget
would be defeated by deleting a letter and inserting its other case.

## The distance

OSA (Damerau-Levenshtein without repeated edits of one stretch) over grapheme clusters, with token classes known.

| rule | what it does |
|---|---|
| `word_edges` | a match starts and ends at token edges: `Total` is not found in `Totally`, nor `cat` in `concatenate`; an inner hyphen is a word edge too when the part on each side begins with an upper-case letter or the part before it is one capital or an all-caps run (`Surgeon` is found in `Art-Surgeon`, `Direktur` in `U-Direktur`, `Report` in `ABC-Report`), never in a lower-case compound or at a line-end wrap (`toxic` is not found in `non-toxic` or `peace- makers`); a letter glued on the match's other side still holds the word; in Han, kana, Hangul, Thai, Lao, Khmer, Myanmar and Tibetan each cluster is a token, and the seam of two of these unspaced scripts is no word boundary, so `ไทย` is found in `漢ไทย` and `한ไทย`; a Thai, Lao, Khmer, Myanmar or Tibetan cluster glued to a letter of a spaced script or to a sign does not start a match (`ไทย` is not found in `Bไทย` or `-ไทย`) |
| `cjk_latin_space` | from Cased on a space of the output between a Han, kana or Hangul character and a Latin letter or a digit (by the Unicode script of the character on each side of the space, so Arabic, Hebrew, Cyrillic, Greek, Indic or Thai text next to CJK keeps its space as a difference) is free, as the gold's spaces are (`5个 Inception 块` is `5个Inception块`); Text keeps it, so a verbatim claim can still hold the printed spacing; two Latin words keep the one-sided space |
| `glue_edges` | with `word_edges`: a match may also start or end inside an output word at the seam of two glued words, a lower-case letter then an upper-case one of a cased script that is not Latin (`ПостачальникТовариство`, `ΕλλάδαΓρεκία`); Latin camel case and a letter next to a digit are identifiers and are never cut (`Total` is not found in `TotalDue` or `Total2`, `cat` not in `catDog` or `concatenate`); the two halves of one word are ordered by where they sit in it |
| `space_one_sided` | a space of the output between two letters or digits is not free: `therapist` does not match `the rapist` |
| `space_charged`, `space_charged_words` | a space of the gold is charged as one of the output is, but only at a seam whose two sides are letters or digits of any script: `Total Due` against `TotalDue`, and `30 price` against `30price`, cost one at k0, either direction; a space beside punctuation, a bracket or a symbol (`M (SD)` and `M(SD)`, `8.8 ± 9.7`, `( n = 2878)`) is free both ways at every point (the law the scoring pages call space_charged_words) |
| `osa` | a swap of two neighboring characters is one edit |
| `qty_atomic` | a quantity matches its own spelling for nothing and any other edit touching one costs more than any budget: `10kg` never matches `10mg`, `45%` does not match `45`; a bare number claim is the exception `number_in_qty` |
| `number_in_qty` | read by every claim that finds text (`present`, `repeat`, `order`, `table_cell` and the locators): a claim that is a bare number (a number claim, or a text of digits and separators, at most a `,` `.` `;` or `:` after it) may start and end at the edges of the number part of an output quantity that carries a currency sign or code, a percent sign or a unit: `677` is found in `$677`, `12` in `12 kg` and `12%`, never in `6770`, `677.5`, `$678`, `-12` or `x12kg`; a gold that carries any of these itself is read whole ([present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)) |
| `marks_free` | from Cased on a footnote mark is deleted from the gold and the output (a gold that is only marks keeps them) |
| `wrap_free` | a hyphen wrapped over a line end is free in the output, or equal to a gold `-` |
| `break_free` | from Cased on a line break (`<br>`, a newline inside a block) may be deleted; a block break (the end of a paragraph, cell or other block) may be deleted too, except between two letters or digits, where deleting it costs one, as a space there does (`<p>Total</p><p>Due</p>` against `TotalDue`); a break always matches a gold space |
| `cell_windows`, `row_windows` | a window never joins two table rows, nor a cell and text outside every table; a `present` or `order` window may run across adjacent cells of one row, the seam reading as one blank (`Total 40` is found in `<td>Total</td><td>40</td>`); a `table_cell` claim reads one cell |

A failed claim reads `[chain] '<text>' not found within <k> edits at <point>`. With `OPB_EXPLAIN=1` (the review
tools and the test suite) it names instead the rules whose removal alone would have passed it:
`[space_one_sided] 'therapist' not found ...`, or `[chain]` when there is none.

## Laws

Tokens are fixed per output, so a window at one point is a window at every coarser point (the raw candidates only
grow along the chain). Each law is a test: inclusion of windows across Text, Cased and Words; the fold applied
twice is the fold applied once; a swap of gold and output gives the same whole-string verdict at Text.

## Enclosed digits, whole mode and fold spans

- An enclosed numeral is its plain number: the circled, negative, double-circled and dingbat forms (U+2460 to U+2473, U+24EA to U+24FF, U+2776 to U+2793, U+3251 to U+325F, U+32B1 to U+32BF) read as the digits they number, in the gold and in the output, with a blank on each side (`⑪` is `11`, `③` is `3`, `Page⑪` is `Page 11`). The parenthesized and full-stop forms fold as NFKC folds them, to what they print (`⑴` is `(1)`, `⒈` is `1.`), so the bare `1` for `⑴` costs the two brackets. A different number still fails (`①` against `②`), and another enclosed alphanumeric (`Ⓐ`, `⒜`) is still a symbol of its own: NFKC is skipped for it (`normalize.enclosed`).
- Whole mode (`equal`) compares the entire supplied unit. An empty gold equals an empty unit (free spaces and breaks aside); a unit whose content spans more than one table cell is refused, not narrowed to one cell.
- A token the fold rewrites keeps the markup and source span of the characters it came from, not of the run it sat in: `<p>ﬁ <b>X</b></p>` still reads `X` as bold.

## What the chain reads

- The chain is the reading of the rows of `schema.md` whose point is Id, Text, Cased or Words: `present` (text and number content, `absent` included), `order`, the `verbatim` region and the other text rows. `present.latex`, `layout_kind` and `layout_absent` are off the chain.
- A gold that is nothing but footnote marks (`[25]`) keeps them at Cased, and so does the output it is read against: with the marks free the gold would be empty and unmatchable. A gold with any other content treats marks as free from Cased on.

## Underscores and leaders

A run of three or more underscores folds to a space at Text, except underscores alone that touch a letter or a digit on either side (`token____`, `foo___bar`, `____init`): part of an identifier, which Text keeps.

A run of three or more underscores with a blank or a boundary on each side (`Code Postal _____ Commune :`) is a blank-line fill, and the gold's is read as absent as the page's is: the gold written with or without it, against a page written with or without it, holds the same copies and passes alike (cases `text-gold-fill-run`, `text-gold-underscores-glued`). A gold that is nothing but a fill keeps it.

Dots, dashes and equals signs are leaders only where a leader stands. A leader is a run of four or more dots (`…` counts three), or of three or more dashes or equals signs (`Total---40`, `Total===40` are `Total 40`; `Total--40` is not), at the end of a line or cell or between text and a number on the same line (`Total........40` is `Total 40`, `Total....` is `Total`). Between two words a run of three or more dots, or `…`, with or without blanks between, is the blank the gold writes there, for every claim and for a table cell and its locators (`Regulation Typ.` is found in `Regulation ..... Typ.`, `Regulation....Typ.` and `Regulation … Typ.`); one or two dots there are content, a gold with no blank there (`ab` for `a.....b`) or another character (`a-b`) is not met by the run, and a run before a number keeps the law above (`Revenue ...5`). A gold that writes a run of dots itself (`x... a b`) meets the page's run of dots as it writes it, and the page's other interior run is the gold's blank (`x... a ... b`), whichever of the page's runs the gold's dots meet; not read under exact case. Elsewhere the run is content (`Total ---- x` is not `Total x`), and a run of asterisks is always content.

A run of three dots or an ellipsis (`…`) glued directly before a number is layout too: it is a word edge, and it is never the leading point of a decimal (`...2 000` holds the number `2 000`, as `....2 000` and `... 2 000` do; a run of one or two dots stays a decimal point, `.2`). A leader after the text (`2 000 ......`, `2 000.`) is a word edge as before; a letter glued to the text still is not (`n2 000`, `2 000x`).

## Combs read joined (reader rule `comb_runs`)

The reader joins a filled comb before the chain sees it ([reader.md](reader.md#a-filled-comb-rule-comb_runs)), in
the gold and in the output. The chain then compares `1 8 5 0 5` and `18505` as one token, so every claim that reads
the chain (`present`, `absent`, `order`, `repeat`, `table_cell`, `verbatim`) treats them alike. Spaces between groups
of two or more characters, or beside two single characters, are unchanged and stay governed by `digit_runs` and
`space_charged`.

## Digit runs (rule `digit_runs`)

The digits of a whole number (plain digits, with or without a unit after it) are cells of their own, exact like the digits of a word, so `12` and the digits of `A12` compare cell by cell: a gold `A-12` is found in `A12` at a budget of one (the dropped hyphen), a gold `12` is found in `A-12`, never inside `A123` or `312` (a window starts and ends at the edges of the number or word). What stands between two digits splits the number and is exact: a space or a break (`1 2`; a gold's blank between two numbers is met by a `<br>`, a source newline and a block break alike, `12 14` over `<p>12</p><p>14</p>`, and after a list `,`, `;` or `:` between numbers (`1, 2` over `<p>1,</p><p>2</p>`; a gold with no blank, `1,2`, still fails), except inside one grouped number, which a block break never joins (`12 500` is not `<p>12</p><p>500</p>`); a gold with no blank, `1214`, and a changed digit still fail), or two or more spaces, breaks and separators (`-`, `,`, `.`, `:`, `;`, `、`: `4- 2`, `1, 240`, so `0: 0` is not `00: 0` at a budget of one); one separator alone (`1-2`, `1,240`) is an ordinary cell, and a hyphen and a space replace each other at one edit (`1-2` for `1 2`). The blanks a math span's reading puts between its parts are no part of a gap (`$1:22$` is `1:22`). A gold that writes a comma between numbers with a blank on each side (`878519 , 878520`, which the reader reads joined) also meets the separator written with any blank beside it (`878519, 878520`); a gold with no blank there stays exact (`32,24,22` is not `32, 24, 22`).

A currency sign and its number split by a cell boundary or a block break (`<td>$</td><td>422,091</td>`, `<p>$</p><p>422,091</p>`) are the quantity the gold writes with a blank (`$ 422,091`), for every claim: the break is that blank, and it is not free, so a gold with no blank there (`$422,091`) still fails, as do another number and another currency sign. A `<br>` between them is no such break.

A sign and its plain number split by a `<br>`, a paragraph, a div or a list item (`−<br>0.687`, `<p>+</p><p>5</p>`) are the signed number the gold writes with one blank (`− 0.687`, `+ 5`), for every claim and in a table cell, where a hyphen or an en dash is a sign as the reader reads it (T7). The break is that blank, and the blank of a sign costs one (SS1): a gold with no blank (`−0.687`) fails against the split at budget 0, as it does against `− 0.687`.

## Number notation: three spacing laws (rules `quantity_spec`, `digit_runs`)

Spacing in the notation of a number is typography, free both ways, when it cannot change what a digit or a sign
says. Digits, signs and values stay exact, and each law is narrow:

- **N1, a plus-minus sign.** The blanks around `±` between two numbers are free: `2.14 ±0.14`, `2.14± 0.14`, `2.14±0.14` and `2.14 ± 0.14` are one reading. A `±` glued to its figure after a blank is the binary operator, not the sign of a number (a `±` with no number before it is still a Sign).
  The same holds for the other operator signs `× ÷ · ≤ ≥ ≠ ≈` anywhere, and for `=` `<` `>` between two numbers (`·` glued between two digits is a decimal point, not an operator), and the blank may be a space, a no-break space or a line break: a gold that wraps its line after `38.4 ±` finds `38.4±38.8` as it finds `38.4 ± 38.8` (law `operator_blanks`; relations M385 and M386). A line break or tab before a `±` is the start of a line, where it is a Sign.
- **N2, a range dash.** A dash with one blank on each side between two numbers (`36 – 50`, `0.81 - 0.90`) is the dash with no blanks (`36-50`); the dash stays exact. A one-sided blank (`36 -50`, `36- 50`) is not this gap and keeps its reading: a negative number, or a dangling dash. A dash that is a sign keeps SS1 (the one blank between a sign and its number costs one: `− 0.018` is not `−0.018`).
- **N3, a list.** A blank after a `;` or a `:` between two numbers is free (`(3828;10778)` and `(3828; 10778)`, `48:105-9.` and `48: 105-9.`; relation M329), except the colon of a time (an hour and exactly two digits of minutes, `12:30`), which is one quantity and keeps its blank. So is a blank before a `(` after a number (`37(30;44)` and `37 (30; 44)`). A `,` is not covered: `32,24,22` and `32, 24, 22` differ (the blank of a comma can be a digit group or a decimal mark), and the blank of a digit group (`1 000` and `1000`) is exact.

## A letter glued to a digit (rule `quantity_spec`)

A letter cell directly next to a digit cell of a number or a word is glued to it, and inserting, deleting or
substituting it costs infinity: `40` is not found in `40a`, `2023` not in `FY2023` or `2023b`. A letter of an
unspaced script is exempt, and so is one a space or mark separates from the digit.

## A list comma inside brackets (rule `quantity_spec`)

At Cased and Words, a quantity written `a,b` with no space inside an open bracket of its line is also read as
the list `a`, `,`, `b` (a comma before exactly three digits after a group of one to three stays a grouping
comma). A comma between numbers inside a bracket does not split the digits around it, so a gold `(1.13, 3.99)`
finds `(1.13,3.99)` (its space is free), while a space the output adds costs one edit. At Text the spelling is one
protected span.

A gold that writes such a number as one (a decimal comma: `47,5%`, `12,5 μ`) finds it inside a closed bracket of the
output too, whether it stands alone or in a longer passage: `47,5%` is found in `population (47,5% en 2020).` as it is
in `population 47,5% en 2020.` (law `bracket_decimal`; relations M383 and M384). The number is still matched whole: `47,5`
is not found in `(47,55)`, `(147,5)` or `(47, 5)`. Before, the bracket's reading as a list replaced the one-number
reading, so the claim failed as soon as the number stood between a `(` and a `)` of its line.

## A bracket or quote beside an unspaced script (rule `word_edges`)

An opening or closing bracket or quote (`( [ { « » ) ] }`, the quotation marks) glued to Khmer, Lao or another
unspaced-script word bounds it as it does a Latin one: a window may start right after the `(` of `(ការ)`, so a gold that
starts there is found (law `bracket_bounds`; relation M402). A letter, a digit or another sign glued before such a
word still makes the page's extra character an insertion.

## The marker of a scientific exponent (rule `quantity_spec`)

At Words the `e` or `E` between a number and its exponent is one marker (`1.2E-5` is `1.2e-5`); at Text and Cased
the case is kept. The sign and the digits of the exponent are exact at every point.

## A mixed number with a fraction glyph (rule `quantity_spec`)

A fraction glyph directly after an integer (`1½`, `2¾ cups`) is a mixed number with an implied zero-width boundary:
the chain reads a free blank between the integer and the fraction, so it is `1 1/2`, and no window starts or ends at
the seam (the mixed number is one protected value). `11/2` stays a different number. A fraction written with the
fraction slash U+2044 (`1⁄2`) is the same fraction as `1/2`.

## Units are exact, letter by letter (rule `quantity_spec`)

A unit is a run of exact cells, one per letter, and a word written after a number across one plain space that names
a unit (an exact member of U; at Words a unique case-fold of one, for a spelling that is no member) is also read as
that unit (`quantity.identity`). A reserved form (`quantity.RESERVED`, set P: `V`, `in`, `at`, `m`...) stays a word
too: its cells equal the letters of the same word and the unit's. So `12 V` is not `12 W` at any budget, `mV` is
not `MV`, `775 nm` is found in `775 NM` at Words (the fold is add-only: the bare number `775` also passes), and
`4.8 at home` still equals `4.8 At home` at Words. The vocabulary is `math/quantity_tables.json`: the signed U (778
spellings) and P v2 (92 forms). A source line break between a number and its unit matches the gold's blank, and the unit stays exact letter by letter (`50 W/kg` is found in `50\nW/kg`, not in `50\nW/g`); a `<br>` is a break, and does not bind. A listed unit with a negative exponent written in a math span (`24 $h^{-1}$`, `$kg^{-1}$`) reads as `24 h-1` and `kg-1` do.

## A decade adds an edge (rule `quantity_spec`)

A number of four digits from 1000 to 2099 ending in 0 with a glued `s` (`1990s`), or a two-digit tens number with
a glued `s` after an apostrophe (`'80s`), is also a decade candidate: the number is a witness of its own, and the
reading with the unit stays (`1200 s` is `1200s`). A bare `30s` is seconds: `30` is not found in it. The space before
a word that is also a unit is free both ways inside the quantity (R19).
