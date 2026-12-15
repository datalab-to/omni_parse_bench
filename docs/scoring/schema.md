# The claim contract

Every test type is a row of one table, `omni_parse_bench/scorers/unit_tests/schema.py`. The loader reads a test's
roles from it, the runner reads the gate on an empty output from it, and this page's table is rendered from it
(a test fails when they differ). A missing output (`html` or `blocks` absent or null) fails every row.

- **Quantifiers.** `exists`: some witness. `not_exists`: no witness. `unique`: the selection has one element.
  `all`: at least one anchor, and each has a witness. `count`: the selection's size is in the declared range.
  `locator_and_not_exists`: the locator has a witness and the claim has none. A selection is read left to right,
  keeping the leftmost candidate and, among those starting there, the longest, and dropping overlaps
  (`quantifiers.select`).
- **Gate on an empty output** (an output supplied but holding nothing a reader sees): `fail` fails it; `blank`
  (a bare negative test) passes it, as it passes any output without the reading it forbids; `count` lets the
  statistic decide (`repeat` fails it, `page_near_empty` passes it).
- **Scoring point.** The point of the chain a claim is read at ([chain.md](chain.md)); locators read Words with
  budget 0.

<!-- schema -->
| row | reads | projection | point | relation | quantifier | budget | gate on an empty output |
|---|---|---|---|---|---|---|---|
| present | html | flat | Words (Cased with exact_case) | match_k(content) | exists | content | fail |
| present.number | html | flat | Words | match_0(one Qty) | exists | 0 | fail |
| present.latex | html | math, then flat with math as symbols | off chain (KaTeX) | contiguous symbol sequence at symbol edges | exists | 0 | fail |
| absent | html | flat | Words | match_k(content) | not_exists | at most a quarter of the content | blank |
| blank_field | html | flat + grid | Text | anchors = copies of the label; region(label to next stop) eq_0 empty or printed | all | 0 | fail |
| order | html | flat | Words | (w_b, w_a), w_b before w_a, each match at its own budget | exists | before, after | fail |
| repeat | html | flat | Words | match_0(content); selection | count | 0 | count |
| page_near_empty | html | flat | Id | visible characters | count | - | count |
| verbatim | html | flat | Text | anchors = copies of start; region(start to its paired end) eq_k content | all | content | fail |
| no_excess_repeats | html | flat minus math | Words (own run count) | 16-word runs repeated over their gold count; spaced scripts only | not_exists | 0 | blank |
| no_invented_text | html | flat, figures but their caption | off chain (letters, after the Text fold) | 40-letter runs of the output that the page's text (content, extra) does not hold | not_exists | one edit per ten letters of a cell | blank |
| table_cell | html | grid | Words | anchor line eq_k cell; every role has a witness line | exists | one, shared by the cell and its roles | fail |
| table_cell.shape | html | grid | Words | as table_cell, plus a blank side (`empty`) or no text beyond (`end`) for each anchor | all | one, shared by the cell and its roles | fail |
| layout_kind | blocks | blocks | off chain (label order) | the holder of place has label <= expected | unique | - | fail |
| layout_absent | blocks | blocks | off chain (label order) | a block whose label <= a forbidden kind | not_exists | - | blank |
| max_tables | html | markup | off chain | table elements | not_exists | - | blank |
| empty_cell_ratio | html | grid | off chain | empty cells over all cells of a table (20 or more) | not_exists | - | blank |
| no_block_in_cell | html | markup | off chain | block markup in a cell | not_exists | - | blank |
| list_markers | html | markup lines | Words (text located by the chain; levels and markers are markup) | each item is a line, in order, of an ol item or after a written marker | all | 0 | fail |
| heading_levels | html | markup headings | Words (text located by the chain; levels and markers are markup) | each text is a heading element; the levels order as the gold's depths | all | 0 | fail |
| figure_text | html | flat with image alt text | Words (Cased with exact_case) | match_k(content), as present; a number or latex as present reads it | exists | content | fail |
| min_alt_images | html | markup | off chain | images with non-blank alt text | count | - | fail |
| format | html | marks | Words (the context located by the chain; marks are markup) | context match; the span carries the marks; no spill | exists | 0 | fail |
| format.absent | html | marks | Words (the context located by the chain; marks are markup) | context match (locator); the span carries a mark the test says is off (claim) | locator_and_not_exists | 0 | fail |

## What the contract adds

What the contract (`schema.py`) adds to the chain's and the reader's rules ([chain.md](chain.md), [reader.md](reader.md)):

- `order`: an `order` test is two claims on the chain at Words, each at the test's budget, and passes when some copy of `before` ends before some copy of `after` begins. A pass that needs a copy other than the first of either is reported as `[copy] ordered by a copy other than the first`. A failure names the claim that is missing (`[chain]`, or with `OPB_EXPLAIN=1` the chain rules whose removal alone would pass it), or `[order]` when both are found but not in order.
- The label order: `layout_absent` reads it: a block whose label is at most a forbidden kind counts. Only `list` and `form` are at most `text`; `caption`, `footnote` and every other label are kinds of their own. `layout_kind` already reads it as `AS_TEXT`.
- The region: `verbatim` reads its region on the chain (`verbatim.md`), and leaves two things out of both sides: a printed underscore line and a bullet glyph before a space.
- A footnote mark is a kept `Mark` that equals only a `Mark`, in every type and point: gold `Smith 1` fails on `Smith<sup>1</sup>`, gold `Smith` passes it at Cased and Words where marks are free.
- The loader lints `order` tests (`tests.order_lint`): `before` and `after` the same text or one inside the other, which it warns of (it does not refuse). The check that either text is found more than once in the page's reference text (the transcription the test was written from) is implemented (`check(pages, references=...)`) but not run unless asked: a dataset ships no transcription today.
- Per-claim budgets: an `order` test keeps the budget of `before` and of `after` separately (`text_claims.Order.budgets`); when the two args have the same `max_diffs`, they share it.

## Blank fields and the negative `format` test

- A blank field's label outside a table cell is read on the region relation: each copy of the label (at Words, in one cell or paragraph, not inside a longer stop) opens a region to the next stop or the next copy of the label, blank when it holds only white space and placeholder symbols (`_ . · …`), once the printed mask (if the test has one) is taken out once; what comes before the label in its block must be blank or another label or stop. A label in a table cell is read on the grid (`present-text.md`, "Blank fields"); on a page with a table the cell reader cannot parse, the plain reading of the text applies throughout.
- A negative `format` test is a locator and a claim (`locator_and_not_exists`): the context must be found, and no occurrence carries a forbidden mark. It is still read only on an output that writes a mark of that kind somewhere (cases `fm-neg-no-marks`, `fm-neg-empty-element`): a system that never writes marks gets no credit for not marking.
