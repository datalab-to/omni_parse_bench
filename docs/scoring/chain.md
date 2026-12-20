# The chain and the distance

A text claim is read at one match level of the chain (see [Terms](README.md#terms)), and matched by one distance. The code is `omni_parse_bench/chain/__init__.py`
(the levels and the entry points), with `chain/core.py` (the shared vocabulary), `chain/cell_build/` (the cells),
`chain/cost.py` (the substitution cost), `chain/search.py` (the window search) and `chain/windows.py` (footnote
marks in a window); the tokens come from `reading/reader/`, and `reading/fold.py` is the Id to exact fold, as a table of
operations. Every rule below is named, and every rule is always applied. `present`, `order`, `repeat`, `table_cell` and
text claims are matched this way (a `blank_field` and a `no_invented_text` read the same tokens with
their own rule; `format`, `list_markers` and `heading_levels` are off the chain, see [reader.md](reader.md), "Who reads how").

## The match levels

The gold and the output are read at the same match level, and the level fixes which edits are free.

| match level | what it adds to the one before | free in the distance |
|---|---|---|
| Id | every character the reader holds | nothing |
| Cased | typography folded (the reader's fold); output footnote marks free | a wrapped hyphen of the output; a space between two Hangul syllables or two phrase-spaced clusters (both sides); a line break; a block break, except between two letters or digits |
| Folded | case of words folded (`İ` is the lower case `i̇`, `i` and a dot above, and is no `I`; `ı` is the lower case of `I` only: `İSTANBUL` is not `ISTANBUL`, `Istanbul` is `istanbul`). A word in capitals is folded like any other (`US` meets `us`); its case is exact only where the gold sets `exact_case` (the cased level). A quantity keeps its case | the same as cased |

The `Text` level is retired; only `cased` and `folded` are used for matching (`page_near_empty` is listed at Id in `schema.py` and counts visible characters directly on `views.text`). A budget works at both `cased` and `folded` (at `cased`, a case change costs one edit).

## The distance

OSA (Damerau-Levenshtein without repeated edits of one stretch) over grapheme clusters, with token classes known.

| rule | what it does |
|---|---|
| `window_edges` | a match may start or end at a letter / non-letter boundary inside a glued run (`¾` is found in `a¾`), never inside a digit run or at a letter / digit seam (`5` is not found in `a105`, `kg` not in `5kg`). |
| `qty_space_free` | the blank between a quantity and its unit is free in the output from cased on, in the gold always (`5 kg` and `5kg` find each other; case `text-qty-space`). |
| `final_sigma` | `ς` at the end of a word is `σ`, either way round, at folded only: at cased (a claim that keeps its case, `exact_case`) they differ (proposition [Ordinary word case is ignored at folded and exact at cased](laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased); cases `text-final-sigma`, `text-final-sigma-exact`). |
| `sup_digits` | a mark of 1 to 3 digits glued after a letter (`m<sup>2</sup>`) is read as either a footnote mark or the gold's glued digit (`m²`, `Leng¹`); a different digit does not match (cases `text-sup-digit-glued`, `text-sup-digit-other`). Tag-name case and attributes do not change this reading. |
| `currency_join`, `sign_join` | a currency sign or a sign and its number split by a block break read as the gold's blank, which is not free (`$ 5` finds `<p>$</p><p>5</p>`, `$5` does not; a block boundary is such a break, and a `<br>` reads as a blank, [laws.md](laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged)); the cell seam of a row between a currency sign and its plain number is the blank of the claim, free both ways (`$5` and `$ 5` find `<td>$</td><td>5</td>`; proposition "In a claim that writes a quantity and its percent or currency sign the blank between them is free"). Add-only: a join only turns a fail into a pass. |
| `word_edges` | a match starts and ends at token edges: `Total` is not found in `Totally`, nor `cat` in `concatenate`; an inner hyphen between two letters is a word edge too, whatever their case (`Surgeon` is found in `Art-Surgeon`, `Direktur` in `U-Direktur`, `toxic` in `non-toxic`), but not a hyphen at a line end (`peace` is not found in `peace- makers`, the wrap of one word); a letter glued on the match's other side still holds the word; in Han, kana, Thai, Lao, Khmer, Myanmar and Tibetan each cluster is a token, and the seam of two of these unspaced scripts is no word boundary, so `ไทย` is found in `漢ไทย`; a Thai, Lao, Khmer, Myanmar or Tibetan cluster glued to a letter of a spaced script (Hangul is one: [Hangul is a spaced script](laws.md#matching-obeys-the-same-propositions-across-every-unicode-script)) or to a sign does not start a match (`ไทย` is not found in `Bไทย`, `한ไทย` or `-ไทย`) |
| `cjk_latin_space` | from cased on a space of the output between a Han, kana or Hangul character and a Latin letter or a digit (by the Unicode script of the character on each side of the space, so Arabic, Hebrew, Cyrillic, Greek, Indic or Thai text next to CJK keeps its space as a difference) is free, as the gold's spaces are (`5个 Inception 块` is `5个Inception块`); exact keeps it, so a verbatim claim can still hold the printed spacing; two Latin words keep the one-sided space |
| `glue_edges` | with `word_edges`: a match may also start or end inside an output word at the seam of two glued words, a lower-case letter then an upper-case one of a cased script that is not Latin (`ПостачальникТовариство`, `ΕλλάδαΓρεκία`); Latin camel case and a letter next to a digit are identifiers and are never cut (`Total` is not found in `TotalDue` or `Total2`, `cat` not in `catDog` or `concatenate`); the two halves of one word are ordered by where they sit in it |
| `space_one_sided` | a space of the output between two letters or digits is not free: `therapist` does not match `the rapist` |
| `space_charged`, `space_charged_words` | a space of the gold is charged as one of the output is, but only at a seam whose two sides are letters or digits of any script: `Total Due` against `TotalDue`, and `30 price` against `30price`, cost one at k0, either direction; a space beside punctuation, a bracket or a symbol (`M (SD)` and `M(SD)`, `8.8 ± 9.7`, `( n = 2878)`) is free both ways at every level (the proposition the scoring pages call space_charged_words) |
| `osa` | a swap of two neighboring characters is one edit |
| `qty_atomic` | a quantity matches its own spelling for nothing and any other edit touching one costs more than any budget: `10kg` never matches `10mg`, `45%` does not match `45`; a bare number claim is the exception `number_in_qty` |
| `number_in_qty` | read by every claim that finds text (`present`, `repeat`, `order`, `table_cell` and the locators): a claim that is a bare number (a number claim, or a text of digits and separators, at most a `,` `.` `;` or `:` after it) may start and end at the edges of the number part of an output quantity that carries a currency sign or code, a percent sign or a unit: `677` is found in `$677`, `12` in `12 kg` and `12%`, never in `6770`, `677.5`, `$678`, `-12` or `x12kg`; a gold that carries any of these itself is read whole ([present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)) |
| `marks_free` | from cased on an output-only footnote mark is free to drop (`chain/cell_build/words.py:312`, `chain/cell_build/spacing.py:604`); a mark the gold writes is kept and compared positionally ([reader.md](reader.md#a-footnote-mark-in-the-gold-rule-marks_compared)) |
| `wrap_free` | a hyphen wrapped over a line end is free in the output, or equal to a gold `-` |
| `break_free` | from cased on a line break (`<br>`, a newline inside a block) may be deleted; a block break (the end of a paragraph, cell or other block) may be deleted too, except between two letters or digits, where deleting it costs one, as a space there does (`<p>Total</p><p>Due</p>` against `TotalDue`); a break always matches a gold space |
| `cell_windows`, `row_windows` | a window never joins two table rows, nor a cell and text outside every table; a `present` or `order` window may run across adjacent cells of one row, the seam reading as one blank (`Total 40` is found in `<td>Total</td><td>40</td>`); a `table_cell` claim reads one cell |

A failed claim reads `[chain] '<text>' not found within <k> edits at <point>`. With `OPB_EXPLAIN=1` (the review
tools and the test suite) it names instead the rules whose removal alone would have passed it:
`[space_one_sided] 'therapist' not found ...`, or `[chain]` when there is none.

## Propositions

Tokens are fixed per output, so a window at one level is a window at every coarser level (the raw candidates only
grow along the chain). Each proposition is a test: inclusion of windows across exact, cased and folded; the fold applied
twice is the fold applied once, except on four documented shapes; a swap of gold and output gives the same
whole-string verdict at exact.

The four shapes where a second fold changes the text (relations M1a to M1c and M1e, each pinned by a fixed case):
a line-end hyphen (a letter, a hyphen, a blank, a letter: kept before a capital, joined before a lowercase letter);
a dash at a line end (kept, written as `-`, joined by the second fold); an elision `[...]` or `[x...]` (the leader
step makes a box that a second fold reads as a checkbox); and two bullets separated by blanks (fold removes a bullet
that starts a line, so the second then starts the text). Each is a rule that reads a neighbour the first fold
changed, so making the fold idempotent would change those readings and is not a small fix; the proposition is stated with its
exceptions. A scored comparison folds each side once.

## Enclosed digits, whole mode and fold spans

- An enclosed numeral is not its number: the circled, negative, double-circled and dingbat forms (U+2460 to U+2473, U+24EA to U+24FF, U+2776 to U+2793, U+3251 to U+325F, U+32B1 to U+32BF) are symbols of their own, so `①` is not `1` and `⑪` is not `11`, in the gold and in the output (cases `text-enclosed-numeral`, `text-enclosed-not-digit`, `text-enclosed-not-number`); NFKC is skipped for them (`normalize.enclosed`). The parenthesized and full-stop forms still fold as NFKC folds them, to what they print (`⑴` is `(1)`, `⒈` is `1.`), so the bare `1` for `⑴` costs the two brackets; the other compatibility forms (`™` is `TM`, `℃` is `°C`, `¼` is `1/4`, `ﬀ` is `ff`) fold too. Another enclosed alphanumeric (`Ⓐ`, `⒜`) is likewise a symbol of its own.
- Whole mode (`equal`) compares the entire supplied unit. An empty gold equals an empty unit (free spaces and breaks aside); a unit whose content spans more than one table cell is refused, not narrowed to one cell.
- A token the fold rewrites keeps the markup and source span of the characters it came from, not of the run it sat in: `<p>ﬁ <b>X</b></p>` still reads `X` as bold.

## What the chain reads

- The chain is the reading of the rows of `schema.md` whose level is Id, exact, cased or folded: `present` (text and number content, `absent` included), `order` and the other text rows. `present.latex`, `layout_kind` and `layout_absent` are off the chain.
- A gold that is nothing but footnote marks (`[25]`) is matched against the footnote-mark cells of the page, which is read once, by [a footnote mark in the gold](reader.md#a-footnote-mark-in-the-gold-rule-marks_compared); there is no second reading of the page. A gold with any other content treats marks as free from cased on.

## Cost of a page (a bound, not a rule)

Grading time is linear in the size of the page, with no per-start rescan: the reader's unit chains of a line
are one shared walk (`a b a b ...` of N units cost N squared before), a long math span
or superscript run is classified once per token and once per run, not once per cell or character. The constant on
the development laptop (one core, a `Text` claim): about 40 µs per character for a page of symbols
(`+2+2...`, `,=,=...`), about 100 µs per caret for `$x^2^2...$` read as written, under 50 µs per character
for words; at the 200,000-character guard that is 10 to 20 CPU seconds. A page that
doubles in size at most about doubles the time (`tests/chain/test_matching_work_bounds.py`).

## Free cells in a window

A window of the page that a claim is found in takes in any number of free cells (blanks, breaks and optional runs: `laws.md`, *Skippable cells never break a match*). The work bound is a resource limit on effort rather than a verdict rule (`Edit cost (D3)`), so it never turns a match into a miss. Whether a superscript run is free is decided by [Role of a superscript or subscript run (D11)](laws.md#0b-definitions): glued to the end of a word (`alpha<sup>1</sup> beta`), it is a footnote mark skipped up to `max_mark_run` characters (a longer glued run is content); set off by a blank (`alpha <sup>1</sup> beta`), it is its own token, not a free mark, so `alpha beta` is not found across it.

## Readings of one page

A page is read more than once (the math spans read as text, as math, as written), and the readings are paired so that a token of one carries the offsets of its twin in the other: the tokens they share, in order, are aligned. Where the readings differ over at most 250,000 pairs of tokens (a stretch of about 500 tokens on each side) the alignment is difflib's. Over that, the stretch is cut at the tokens both readings hold exactly once (the longest chain of them in order), and each part between two such tokens is aligned the same way. Such a token is a place the readings share only if an item beside it is the same in both (`4.90` before `(` in one reading and between two backslashes of a math span in the other is a chance twin, which would carry the offsets of the wrong place); where no single token cuts a part, the runs of 2, 4, 8 and 16 tokens that each reading holds once cut it the same way. A part over the bound that no such token cuts is not aligned: its tokens have no twin and keep the layout of the twin before them, as any token the other reading does not have does (proposition `bounded_pages`; the alignment is quadratic in such a stretch). A page that repeats one string over a stretch (a loop) has no such token in it; a page of prose or tables has many.


## Runs of spaces in a gold

A run of ASCII spaces in a gold is one blank, as a run of white space on a page is: `x 20  °C y` is `x 20 °C y`, and a unit after a number is read as it is with one space. A word after a date (`13.02.1999 all`) is a word as after a number, and after a degree sign and a blank (`45° min`) too: the blank is granted between a number and its unit alone.

## Underscores and leaders

A run of four or more underscores is a leader like a run of dots or dashes, wherever it stands: a blank-line fill (`Code Postal _____ Commune :`), one glued to a word (`token____`, `____init`) or a spaced run (`_ _ _ _`) is optional on the gold's side and on the page's alike, and its length is free (cases `text-gold-fill-run`, `text-gold-underscores-glued`).

Three or fewer underscores are ordinary symbols.

Dots, dashes and equals signs are leaders only where a leader stands. A leader is a run of four or more of one kind of leader glyph: dots, the middle dot `·`, or the dash family `- ‐ ‑ ‒ – — ― −` (`…` counts three; the glyphs and their weights are one constant, `reading/leaders.py`), underscores, or a run of three or more equals signs (`Total----40`, `Total===40` are `Total 40`; `Total---40` and `Total--40` are not: three dashes are text, as three dots are an ellipsis), wherever it stands (`Total........40` is `Total 40`, `Total....` is `Total`). Between two words a run of four or more of those glyphs (`…` counts three), with or without blanks between, is layout, on the gold's side and on the page's alike: it is the blank the gold writes there, and a gold that writes it itself is met by a page without it (`Regulation Typ.` is found in `Regulation ..... Typ.`, `Regulation....Typ.` and `Regulation …. Typ.`, and `Regulation ..... Typ.` is found in `Regulation Typ.`, cases `text-leader-four-dots-interior`, `text-leader-gold-four-dots-interior`, `text-leader-gold-eight-dots-interior`); the proposition is the same in a `verbatim` content (read at the case-keeping level, where the chain's interior-leader reading is off, so `verbatim` reads both sides' runs as blanks itself: `chain.leader_blanked`) and in every locator of a table cell (headings, the three heading relations, the four neighbors, section, row groups: a gold that writes three or fewer glyphs there is read as written; cases `cell-locator-*-3`, `cell-locator-*-4`, `vb-leader-*`); the readings compose: a leader run the gold writes and one the page writes are each layout at its own place (gold `a .... b c d` meets page `a b c .... d`), and the page read without its short struck text keeps the leader reading (cases `text-leader-both-sides-apart`, `text-leader-gold-struck-page`); one to three glyphs there are content (three dots are an ellipsis: cases `text-leader-three-dots-interior`, `text-leader-gold-three-dots-interior`; the same for `·`, hyphens, en and em dashes: cases `text-leader-page-middot-3`, `text-leader-gold-hyphen-3` and their four-glyph partners), a gold with no blank there (`ab` for `a.....b`) or another character (`a-b`) is not met by the run, and a run before a number keeps the proposition above (`Revenue ...5`). A gold that writes a run of dots itself (`x... a b`) meets the page's run of dots as it writes it, and the page's other interior run is the gold's blank (`x... a ... b`), whichever of the page's runs the gold's dots meet; not read under exact case. A full stop glued to the word before, then a blank, then a leader run, is the text's own full stop and the run follows it (proposition `leader_after_period`): a gold `Alpha.`, `Alpha 12.` or `(52) U.S. Cl.` is found in `Alpha. ......`, `Alpha 12. ......` and `(52) U.S. Cl. ..... 705/41`, as a gold `Alpha` is (a number before the full stop makes no difference); the gold `Alpha.` is not found in `Alpha ......`, which writes no full stop. A run glued to the word (`Alpha.......7`) is one leader, whose first dot is not read as a full stop. Elsewhere the run is content (`Total --- x` is not `Total x`), and a run of asterisks is always content.

A run of three dots or an ellipsis (`…`) glued directly before a number is layout too: it is a word edge, and it is never the leading point of a decimal (`...2 000` holds the number `2 000`, as `....2 000` and `... 2 000` do; a run of one or two dots stays a decimal point, `.2`). A leader after the text (`2 000 ......`, `2 000.`) is a word edge as before; a letter glued to the text still is not (`n2 000`, `2 000x`).

## Combs read joined (reader rule `comb_runs`)

The reader joins a filled comb before the chain sees it ([reader.md](reader.md#a-filled-comb-rule-comb_runs)), in
the gold and in the output, and reads both as written too (a positive claim passes on either reading, whatever the
run's length). The chain then compares `1 8 5 0 5` and `18505` as one token, so every claim that reads
the chain (`present`, `absent`, `order`, `repeat`, `table_cell`) treats them alike. Spaces between groups
of two or more characters, or beside two single characters, are unchanged and stay governed by `digit_runs` and
`space_charged`.

## Digit runs (rule `digit_runs`)

The digits of a whole number (plain digits, with or without a unit after it) are cells of their own, exact like the digits of a word, so `12` and the digits of `A12` compare cell by cell: a gold `A-12` is found in `A12` at a budget of one (the dropped hyphen), a gold `12` is found in `A-12`, never inside `A123` or `312` (a window starts and ends at the edges of the number or word). What stands between two digits splits the number and is exact: a space or a break (`1 2`; a gold's blank between two numbers is met by a `<br>`, a source newline and a block break alike, `12 14` over `<p>12</p><p>14</p>`, and after a list `,`, `;` or `:` between numbers (`1, 2` over `<p>1,</p><p>2</p>`; a gold with no blank, `1,2`, still fails), except inside one grouped number, which a block break never joins (`12 500` is not `<p>12</p><p>500</p>`); a gold with no blank, `1214`, and a changed digit still fail), or two or more spaces, breaks and separators (`-`, `,`, `.`, `:`, `;`, `、`: `4- 2`, `1, 240`, so `0: 0` is not `00: 0` at a budget of one); one separator alone (`1-2`, `1,240`) is an ordinary cell, and a hyphen and a space replace each other at one edit (`1-2` for `1 2`). The blanks a math span's reading puts between its parts are no part of a gap (`$1:22$` is `1:22`). A gold that writes a comma between numbers with a blank on each side (`878519 , 878520`, which the reader reads joined) also meets the separator written with any blank beside it (`878519, 878520`); a gold with no blank there stays exact (`32,24,22` is not `32, 24, 22`).

A currency sign and its number split by a cell boundary or a block break (`<td>$</td><td>422,091</td>`, `<p>$</p><p>422,091</p>`) are the quantity the gold writes with a blank (`$ 422,091`), for every claim: the break is that blank, and it is not free, so a gold with no blank there (`$422,091`) still fails, as do another number and another currency sign. A `<br>` between them is no such break.

A sign and its plain number split by a `<br>`, a paragraph, a div or a list item (`−<br>0.687`, `<p>+</p><p>5</p>`) are the signed number the gold writes with one blank (`− 0.687`, `+ 5`), for every claim and in a table cell, where a hyphen or an en dash is a sign as the reader reads it. The break is that blank, and the blank of a sign costs one: a gold with no blank (`−0.687`) fails against the split at budget 0, as it does against `− 0.687`.

## Number notation: three spacing propositions (rules `quantity_spec`, `digit_runs`)

Spacing in the notation of a number is typography, free both ways, when it cannot change what a digit or a sign
says. Digits, signs and values stay exact, and each proposition is narrow:

- **N1, a plus-minus sign.** The blanks around `±` between two numbers are free: `2.14 ±0.14`, `2.14± 0.14`, `2.14±0.14` and `2.14 ± 0.14` are one reading. A `±` glued to its figure after a blank is the binary operator, not the sign of a number (a `±` with no number before it is still a Sign).
  After a word, a `±` glued to its number also has an operator reading; the sign itself remains exact in either reading. Thus `x±5`, `x ±5`, `x ± 5` and `x ±` followed by a line break and `5` agree.
  The same holds for the other operator signs `× ÷ · ≤ ≥ ≠ ≈` anywhere, and for `=` `<` `>` between two numbers (`·` glued between two digits is a decimal point, not an operator), and the blank may be a space, a no-break space or a line break: a gold that wraps its line after `38.4 ±` finds `38.4±38.8` as it finds `38.4 ± 38.8` (proposition `operator_blanks`). A line break or tab before a `±` is the start of a line, where it is a Sign. The operators across the scorer are `= < > ≤ ≥ ≠ ≈ ∼ ≃ ≅ ≡ ∝ ≪ ≫ ∈ ∉ ∋ ⊂ ⊆ ⊃ ⊇ + ＋ - − － ﹣ ± ∓ · × ÷ * / ^ ∘ ∪ ∩ ∧ ∨ ⊕ ⊗`.
- **N2, a range dash.** A dash with one blank on each side between two numbers (`36 – 50`, `0.81 - 0.90`) is the dash with no blanks (`36-50`); the dash stays exact. A one-sided blank (`36 -50`, `36- 50`) is not this gap and keeps its reading: a negative number, or a dangling dash. A dash that is a sign keeps its cost (the one blank between a sign and its number costs one: `− 0.018` is not `−0.018`).
- **N3, a list.** A blank after a `;` or a `:` between two numbers is free (`(3828;10778)` and `(3828; 10778)`, `48:105-9.` and `48: 105-9.`), except the colon of a time (an hour and exactly two digits of minutes, `12:30`), which is one quantity and keeps its blank. So is a blank before a `(` after a number (`37(30;44)` and `37 (30; 44)`). A `,` is not covered: `32,24,22` and `32, 24, 22` differ (the blank of a comma can be a digit group or a decimal mark), and the blank of a digit group (`1 000` and `1000`) is exact.

## A letter glued to a digit (rule `quantity_spec`)

A letter cell directly next to a digit cell of a number or a word is glued to it, and inserting, deleting or
substituting it costs infinity: `40` is not found in `40a`, `2023` not in `FY2023` or `2023b`. A letter of an
unspaced script is exempt, and so is one a space or mark separates from the digit.

## A list comma inside brackets (rule `quantity_spec`)

At cased and folded, a quantity written `a,b` with no space inside an open bracket of its line is also read as
the list `a`, `,`, `b` (a comma before exactly three digits after a group of one to three stays a grouping
comma). A comma between numbers inside a bracket does not split the digits around it, so a gold `(1.13, 3.99)`
finds `(1.13,3.99)` (its space is free), while a space the output adds costs one edit. At exact the spelling is one
protected span.

A gold that writes such a number as one (a decimal comma: `47,5%`, `12,5 μ`) finds it inside a closed bracket of the
output too, whether it stands alone or in a longer passage: `47,5%` is found in `population (47,5% en 2020).` as it is
in `population 47,5% en 2020.` (proposition `bracket_decimal`). The number is still matched whole: `47,5`
is not found in `(47,55)`, `(147,5)` or `(47, 5)`. The same holds for a number list written with blanks (`7, 8`) that the gold leaves outside a closed bracket, because the gold opens it or closes it unmatched: `(7, 8` is found in `(7, 8)`, `7, 8) and` in `(7, 8) and`, and `(1000, 2500 and` in `(1000, 2500 and 5000 cd)`; a changed number still fails. Before, the bracket's reading as a list replaced the one-number
reading, so the claim failed as soon as the number stood between a `(` and a `)` of its line.

## A bracket or quote beside an unspaced script (rule `word_edges`)

An opening or closing bracket or quote (`( [ { « » ) ] }`, the quotation marks) glued to Khmer, Lao or another
unspaced-script word bounds it as it does a Latin one: a window may start right after the `(` of `(ការ)`, so a gold that
starts there is found (proposition `bracket_bounds`). A letter, a digit or another sign glued before such a
word still makes the page's extra character an insertion. The quotation marks are single quotes ``‘ ’ ‚ ‛ ʼ ` ´ ′ ꞌ Ꞌ ˈ``, double quotes `“ ” „ ‟ « »`, ASCII `'` `"` and angle quote `›`.

## The marker of a scientific exponent (rule `quantity_spec`)

The `e` or `E` between a number and its exponent is a marker whose case is kept at every level (`1.2E-5` is not `1.2e-5`; proposition [Each fold family folds exactly the set it names](laws.md#each-fold-family-folds-exactly-the-set-it-names)). The sign and the digits of the exponent are exact at every level.

## A mixed number with a fraction glyph (rule `quantity_spec`)

A fraction glyph directly after an integer (`1½`, `2¾ cups`) is a mixed number with an implied zero-width boundary:
the chain reads a free blank between the integer and the fraction, so it is `1 1/2`: the whole part, the numerator and
the denominator are each found alone (D2), and `11/2` stays a different number. A fraction written with the fraction
slash U+2044 (`1⁄2`) is the same fraction as `½`.

Every spelling of a mixed number is the same value (A4): `1½`, `1 1/2`, `1$\frac{1}{2}$`,
`$1\frac{1}{2}$`, `$1\frac12$`, `\tfrac`, `\dfrac`, `$1\,\frac{1}{2}$` and `\(1\frac{1}{2}\)` read as `1 1/2`, and none is
`11/2`.

## Units are exact, letter by letter (rule `quantity_spec`)

There is no unit dictionary (`reading/reader/qtyscan.py:is_short_letter_run`, `chain/cell_build/units.py`, `chain/cell_build/quantities.py`): a 1 to 3 letter spaced-script run adjacent to a number, on either side (`kg 5`, `No 5`, `K2`, `FY2023`, `MA²`; glued or across one plain space within a line), is read as one cell per letter. Whether a glued unit keeps its letter case at folded is decided by the token alone, the same for a claim and a page; its neighbours never change a compared form (proposition [Atomic quantities never change under an edit](laws.md#atomic-quantities-never-change-under-an-edit)). A glued run keeps its case at every level, so `mV` is not `MV` and `9A1B` is not `9q1B`; a spaced run is an ordinary word whose case folds at folded, so `775 nm` is `775 NM` and `775 nM` (cases `text-unit-caps-lower`, `text-unit-mixed-case`), while `12 V` is not `12 W`. A sign before the number (`-`, `−`, `+`, `±`) changes none of this. A source line break between a number and its unit matches the gold's blank, and the unit stays exact letter by letter (`50 W/kg` is found in `50\nW/kg`, not in `50\nW/g`); an in-block `<br>` reads as a blank, so a unit binds across it (`10 kg` is found in `10<br>kg`; proposition [A blank is free exactly when removing it leaves the token sequence unchanged](laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged)), and a block break does not. A short letter run with a negative exponent written in a math span (`24 $h^{-1}$`, `$kg^{-1}$`) reads as `24 h-1` and `kg-1` do. A gold claim without the number (`pcr and culture results`) meets the letters the page spaces after a number (`Table 2 PCR`) as it meets the same word elsewhere, because that run is an ordinary word; letters glued to the number are part of its token and are no word of their own (`pcr` is not found in `Table 2PCR`). A quantity with a superscript glyph (`3250m²`, `10 m²/s`) is the same text on the claim and on the page, at every level. A hyphen or a following code segment changes no compared form: a glued unit inside a hyphenated code (`2D-137`, `X-12-5KV`) or after a decimal (`2.4KV`) keeps its case, so `2D-137` is not `2d-137` and `2.4KV` is not `2.4kv`.

The binding is one-sided. A gold `22nd September` binds `nd` to its number, so a page that writes `22ndqSeptember` (a letter for the blank after the unit) does not match it at any budget, while a gold `22ndqSeptember` finds the page `22nd September` within two edits.

## A decade adds an edge (rule `quantity_spec`)

A number of four digits from 1000 to 2099 ending in 0 with a glued `s` (`1990s`), or a two-digit tens number with
a glued `s` after an apostrophe (`'80s`), is also a decade candidate: the number is a witness of its own, and the
reading with the unit stays (`1200 s` is `1200s`). A bare `30s` is seconds: `30` is not found in it. The space before
a word that is also a unit is free both ways inside the quantity.

## Edit cost bound

A window that takes in a whole unit (a table cell, or a locator's text) pays for every cell it takes in that the
gold does not match. The search prices a substitution at one gold cell for one output cell, a swap two for two,
a deletion at one gold cell (0 if free), and an insertion of one output cell at 1 (0 if free, never if exact).
So (with no `equiv` declaration in force: a declared equivalence lets one gold cell stand for several output cells, and the exits are off) each gold cell accounts for at most one output cell, every other cell of the unit that is not free costs at
least 1, and the cost of any window that covers the unit is at least `covered - m`, where `covered` is the unit's
cells that are not free and `m` the gold's cells. A unit with `covered - m > k` is not within `k` edits of the
gold in any reading, and the search is not run for it (`chain.align.too_long`, and, before the unit's cells are built,
`chain.align.letters`: the letters of its plain words, each a cell that no reading leaves out for free). For a table
cell of plain markup (tags that draw nothing but their text: no superscript, struck, listed, hidden, math or image
text) the letters of the cell's text are counted before the cell is read at all. The exits only spare work the search would have spent to say no: a page of
nested tables, whose outer cells hold everything below them, is graded in the time of its small cells.

## Symbol classes

- Edge signs at a word boundary are `- : ‐ ‑`.
- Code separators inside an identifier or code run are `- / . , : ; _ ‐ ‑`.
- Openers before a signed number are `( [ { , ; : = （ ： ； ，`.
- Multiplication-letter marks between operands are `x`, `X`, `×`, `х`, `Х`.
- Code punctuation inside a quantity code token is `- · / _`.
- Exponent operators before a superscript digit are `+ − = < > × ÷ ≤ ≥` (ASCII `-` is guarded separately for surrounding spaces so hyphenated words stay marks).
- Inline math marks in a text claim are `\ ^ _ = < > + ± × · −` (LaTeX syntax and math symbols; excludes ASCII `-` and `/`); plain-math span operators are `± ∓ × ÷ ≤ ≥ ≠ ≈ < > = + − -` (excludes `/` so fractions stay math spans; padded formula spans add `/`).
- Formula core operators are `= < > ≤ ≥ ≠ ≈ ± ∓` (non-price formula operators needing no digit operands); multiply/divide signs are `× ÷` (require digit operands in padded formula detection).
- Gold lint math operators are `= < > ≤ ≥ ± ∓ × ÷ − + / ^ ≈ ≠` (excludes ASCII `-` so hyphenated words in parens do not warn).
- Closing quotes before a superscript footnote mark are `" ' ” ’ » › “`.
- Footnote-list range dashes are `- –`; plain leader/placeholder dots are `. ·`; plain spaces are a space and a no-break space; unit slash/dot separators are `/ ·`.
- Signs after a superscript run that make it an exponent (outside the single-letter ASCII `-` rule) are `+ ＋ − － ﹣`; inline dagger symbols whose leading space is free are `† ‡ § ¶`.
- Digit marks between two digits in a quantity are `. ． · ∙ , '`.
