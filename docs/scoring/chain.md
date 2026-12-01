# The chain and the distance

A text claim is read at one point of a chain, and matched by one distance. The code is `omni_parse_bench/chain.py`
(the search) and `omni_parse_bench/fold.py` (the Id to Text fold, as a table of operations). Every rule below is a
named switch (`omni_parse_bench/switches.py`, `OPB_SWITCHES`), off until the rules ship together. With the switch
`chain` on, `present` text tests are matched this way; the rules are the chain's own and are read only then.

## The points

The gold and the output are read at the same point, and the point fixes which edits are free.

| point | what it adds to the one before | free in the distance |
|---|---|---|
| Id | every character the reader holds | nothing |
| Text | typography folded (the reader's fold); footnote marks kept | a wrapped hyphen of the output |
| Cased | footnote marks deleted | a space of the gold; a space between two Hangul syllables or two phrase-spaced clusters (both sides); a line or block break |
| Words | case of words folded, `İ` as `i` first; a quantity keeps its case | the same as Cased |

A claim that needs its case (`exact_case`) is read at Cased with no budget: case-protected edits with a budget
would be defeated by deleting a letter and inserting its other case.

## The distance

OSA (Damerau-Levenshtein without repeated edits of one stretch) over grapheme clusters, with token classes known.

| rule (switch) | what it does |
|---|---|
| `word_edges` | a match starts and ends at token edges: `Total` is not found in `Totally`, nor `cat` in `concatenate` |
| `cjk_latin_space` | from Cased on a space of the output between a Han, kana or Hangul character and a Latin letter or a digit (by the Unicode script of the character on each side of the space, so Arabic, Hebrew, Cyrillic, Greek, Indic or Thai text next to CJK keeps its space as a difference) is free, as the gold's spaces are (`5个 Inception 块` is `5个Inception块`); Text keeps it, so a verbatim claim can still hold the printed spacing; two Latin words keep the one-sided space |
| `glue_edges` | with `word_edges`: a match may also start or end inside an output word at the seam of two glued words, a lower-case letter then an upper-case one of a cased script that is not Latin (`ПостачальникТовариство`, `ΕλλάδαΓρεκία`); Latin camel case and a letter next to a digit are identifiers and are never cut (`Total` is not found in `TotalDue` or `Total2`, `cat` not in `catDog` or `concatenate`); the two halves of one word are ordered by where they sit in it |
| `space_one_sided` | from Cased on a space of the gold is free, a space of the output is not: `Total Due` matches `TotalDue`, `therapist` does not match `the rapist`. Off: spaces are free on both sides |
| `space_charged_words` | with `space_charged`: the space charge reads only at a seam whose two sides are letters or digits of any script (`Total Due`, `30 price` cost one at k0, either direction); a space beside punctuation, a bracket or a symbol (`M (SD)` and `M(SD)`, `8.8 ± 9.7`, `( n = 2878)`) is free both ways at every point. Part of `all` in 1.10.0; alone it turns this narrower law on; with `space_charged` it wins |
| `osa` | a swap of two neighbouring characters is one edit; off, two |
| `qty_atomic` | a quantity matches its own spelling for nothing and any other edit touching one costs more than any budget: `10kg` never matches `10mg`, `45` does not match `45%` |
| `marks_free` | from Cased on a footnote mark is deleted from the gold and the output (a gold that is only marks keeps them) |
| `wrap_free` | a hyphen wrapped over a line end is free in the output, or equal to a gold `-` |
| `break_free` | from Cased on a line or block break may be deleted; a break always matches a gold space |
| `cell_windows` | a window stays inside one table cell |

A failed claim names the rules whose switching off alone would have passed it: `[space_one_sided] 'therapist'
not found ...`. Without such a rule the code is `[chain]`.

## Laws

Tokens are fixed per output, so a window at one point is a window at every coarser point (the raw candidates only
grow along the chain). Each law is a test: inclusion of windows across Text, Cased and Words; the fold applied
twice is the fold applied once; a swap of gold and output gives the same whole-string verdict at Text.

## Circled digits, whole units and fold spans

- A circled or parenthesized digit (`①`, `⑩`, `⑴`) is the digit (condition A1: a careful reader takes `①` and `1` as the same enumerator). `fold.enumerator_digits` maps it before the reader scans for quantities and `FOLD` lists it as `enumerators`, so `①` is a quantity like any digit: it matches `1`, and `①` against `②` fails at any budget (relations M215, M216).
- Whole mode (`equal`) compares the entire supplied unit. An empty gold equals an empty unit (free spaces and breaks aside); a unit whose content spans more than one table cell is refused, not narrowed to one cell.
- A token the fold rewrites keeps the markup and source span of the characters it came from, not of the run it sat in: `<p>ﬁ <b>X</b></p>` still reads `X` as bold.
- A parenthesized digit keeps its parentheses: `⑴` reads `(1)`, so it matches `1` as a claim found inside it and equals `(1)` as a whole, but a whole unit `⑴` is not equal to a whole `1` (the punctuation is a symbol of its own). The circled digit has no punctuation and equals the digit either way.

## Scope of this step, and one choice

- The chain change itself moved only a `present` text test onto the chain (the `chain` switch): its content, `absent` included. The claim contract change (`schema.md`) adds `order` (also `chain`) and the `verbatim` region (`region`). `repeat`, number, blank fields, `table_cell` and `format` keep their own readings until later changes move them onto it.
- A gold that is nothing but footnote marks (`[25]`) keeps them at Cased, and so does the output it is read against: with the marks free the gold would be empty and unmatchable. A gold with any other content treats marks as free from Cased on.

## Underscores

A run of three or more underscores (and the other leaders: dots, dashes, equals signs, asterisks) folds to a space at Text, except underscores alone that touch a letter or a digit on either side (`token____`, `foo___bar`, `____init`): part of an identifier, which Text keeps.

## Digit runs (switch `digit_runs`, Gate 1 row B5)

The digits of a whole number (plain digits, with or without a unit after it) are cells of their own, exact like the digits of a word, so `12` and the digits of `A12` compare cell by cell: a gold `A-12` is found in `A12` at a budget of one (the dropped hyphen), a gold `12` is found in `A-12`, never inside `A123` or `312` (a window starts and ends at the edges of the number or word). What stands between two digits splits the number and is exact: a space or a break (`1 2`), or two or more spaces, breaks and separators (`4- 2`, `1, 240`); one separator alone (`1-2`, `1,240`) is an ordinary cell, and a hyphen and a space replace each other at one edit (`1-2` for `1 2`).

## A letter glued to a digit (switch `quantity_spec`, spec section 4, Q37-Q38)

A letter cell directly next to a digit cell of a number or a word is glued to it, and inserting, deleting or
substituting it costs infinity: `40` is not found in `40a`, `2023` not in `FY2023` or `2023b`. A letter of an
unspaced script is exempt, and so is one a space or mark separates from the digit.

## A list comma inside brackets (switch `quantity_spec`, spec section 2.2)

At Cased and Words, a quantity written `a,b` with no space inside an open bracket of its line is also read as
the list `a`, `,`, `b` (a comma before exactly three digits after a group of one to three stays a grouping
comma). A comma between numbers inside a bracket does not split the digits around it, so a gold `(1.13, 3.99)`
finds `(1.13,3.99)` (its space is free), while a space the output adds costs one edit. At Text the spelling is one
protected span.

## The marker of a scientific exponent (switch `quantity_spec`, spec section 2.2)

At Words the `e` or `E` between a number and its exponent is one marker (`1.2E-5` is `1.2e-5`); at Text and Cased
the case is kept. The sign and the digits of the exponent are exact at every point.

## A mixed number with a fraction glyph (switch `quantity_spec`, spec section 2.3)

A fraction glyph directly after an integer (`1½`, `2¾ cups`) is a mixed number with an implied zero-width boundary:
the chain reads a free blank between the integer and the fraction, so it is `1 1/2`, and no window starts or ends at
the seam (the mixed number is one protected value). `11/2` stays a different number.

## Units are exact, letter by letter (switch `quantity_spec`, spec section 2.5)

A unit is a run of exact cells, one per letter, and a word written after a number across one plain space that names
a unit (an exact member of U; at Words a unique case-fold of one, for a spelling that is no member) is also read as
that unit (`quantity.identity`). A reserved form (`quantity.RESERVED`, set P: `V`, `in`, `at`, `m`...) stays a word
too: its cells equal the letters of the same word and the unit's. So `12 V` is not `12 W` at any budget, `mV` is
not `MV`, `775 nm` is found in `775 NM` at Words (the fold is add-only: the bare number `775` also passes), and
`4.8 at home` still equals `4.8 At home` at Words. The vocabulary is `quantity_tables.json`: the signed U (774
spellings) and P v2 (92 forms).

## A decade adds an edge (switch `quantity_spec`, spec section 2.2, v1.2)

A number of four digits from 1000 to 2099 ending in 0 with a glued `s` (`1990s`), or a two-digit tens number with
a glued `s` after an apostrophe (`'80s`), is also a decade candidate: the number is a witness of its own, and the
reading with the unit stays (`1200 s` is `1200s`). A bare `30s` is seconds: `30` is not found in it. The space before
a word that is also a unit is free both ways inside the quantity (R19).
