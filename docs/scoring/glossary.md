# Glossary

One home for the terms of the scoring pages: each term, what it means in one line, and the names it replaced. A page
that needs a term uses the name in the first column and does not define it again. The retired names are not used on
the pages, in the law tests' docstrings or in the test names; `tests/docs/test_terminology.py` fails on one.

| Term | Meaning | Retired names |
|---|---|---|
| match level | How far the gold and the output are read before they are compared: `Id`, exact, cased or folded ([chain.md](chain.md)). Exact folds typography and reads maths as text; cased also frees a line break and the gold's spaces and keeps case; folded also folds case and superscript or subscript form | reading point, scoring point, point; `Text`, `Cased`, `Words` as the names of the levels |
| compared form | What a cell is compared by at a match level: its case and its superscript or subscript form are kept at exact and cased and folded at folded. Token boundaries and cell kinds do not depend on it | key |
| superscript run | A run written raised above its line (`²`, `<sup>2</sup>`, `^2`) | raised run, raised digit, raised letter, raised form, raised or lowered |
| subscript run | A run written lowered below its line (`₂`, `<sub>2</sub>`, `_2`) | lowered run, lowered digit, lowered form |
| footnote mark | A superscript number or sign, or a bracketed number, that points to a note, attached to the token before it | `Mark` (as a name in prose), footnote marker, marker |
| list bullet | What opens a list item: a bullet glyph, a number or a letter with its stop, one cell and never text | list marker, written marker, numeral marker |
| skippable cell | A part of the page the reader marks as free to leave out, so no claim requires it and the page may omit it: a struck run, a leader run, a footnote mark, a vowel mark, a list bullet | optional site |
| boundary | An edge no claim crosses: the edge of a table cell, a matrix row, an aligned display | hard edge |
| verdict rule | The rule that turns the matches of a claim into a verdict for a test type (`present`, `absent`, `order`, `repeat`, `blank_field`, ...) | preset |
| page check | A condition on the page that is checked before the claim is read: the output is supplied, the HTML is not degenerate | gate |
| family | A group of laws with one test file (`match`, `count`, `seq`, the verdict rules, the containers) | home |
| axiom | A property a fair scorer must have, in the sense of an axiomatic characterization (as for voting rules or evaluation metrics). A1 One reading for everything, A2 Same drawing, same score, A3 Find text, never compute it, A4 Numbers are never edited, A5 Every script alike, A6 Looser never loses | principle; P1 One reader, P2 Representation invariance, P3 Locate, do not evaluate, P4 Atomic quantities, P5 Script invariance, P6 Match levels and monotonicity |
| definition | What a name in the propositions means, numbered from D1: D1 Same input, same verdict, D2 What the page shows, D3 Edit cost, D4 Match, D5 Count and order, D6 Verdict rules, D7 Page checks, D8 Where a match sits, D9 Match levels, D10 Plain text, empty gaps, placeholders, D11 Role of a superscript or subscript run, D12 Typed marker at the start of a content line, D13 Role of a sign character, D14 Currency and unit position | D0 to D9 (D0 Purity, D1 Visibility, D2 Edit metric and work, D3 Match, D4 Count and sequence, D5 Presets, D6 Gates, D7 Windows, D8 Equivalence at a point, D9 Plain, empty and printed) |
| proposition | A statement the scorer must satisfy, with a plain-English name, a formal statement, its domain and its status (proved, by definition or open); each cites at least one axiom or definition | law |

The identifiers in the code (`Point`, `Text`, `Cased`, `Words`, `Mark`, `HardEdge`, `preset`, `gates`, the `key` of a
cell) keep their names until the code is renamed; the pages and the tests name the terms above.
