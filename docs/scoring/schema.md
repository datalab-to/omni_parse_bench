# The claim contract

Every test type is a row of one table, `omni_parse_bench/scorers/unit_tests/schema.py`. The loader reads a test's
roles from it, the runner reads the page check on an empty output from it, and this page's table is rendered from it
(a test fails when they differ). A missing output (`html` or `blocks` absent or null) fails every row.

- **Quantifiers.** `exists`: some witness. `not_exists`: no witness. `unique`: the selection has one element.
  `all`: at least one anchor, and each has a witness. `count`: the selection's size is in the declared range.
  `locator_and_not_exists`: the locator has a witness and the claim has none. A selection is read left to right,
  keeping the leftmost candidate and, among those starting there, the longest, and dropping overlaps
  (`ops.non_overlapping`).
- **Page check on an empty output** (an output supplied but holding nothing a reader sees): `fail` fails it; `blank`
  (a bare negative test) passes it, as it passes any output without the reading it forbids; `count` lets the
  statistic decide (`repeat` fails it, `page_near_empty` passes it).
- **Match level.** The level of the chain a claim is read at ([chain.md](chain.md)); locators read folded with
  budget 0.

<!-- schema -->
| row | reads | projection | match level | relation | quantifier | budget | page check on an empty output |
|---|---|---|---|---|---|---|---|
| present | html | flat | Folded (cased with exact_case) | match_k(content) | exists | content | fail |
| present.number | html | flat | Folded | match_0(one Qty) | exists | 0 | fail |
| present.latex | html | math, then flat with math as symbols | off chain (KaTeX) | contiguous symbol sequence at symbol edges | exists | 0 | fail |
| absent | html | flat | Folded | match_k(content) | not_exists | at most a quarter of the content | blank |
| blank_field | html | flat | Folded | anchors = copies of the label; region(label to next stop) eq_0 empty or printed | all | 0 | fail |
| order | html | flat | Folded | (w_b, w_a), w_b before w_a, each match at its own budget | exists | before, after | fail |
| repeat | html | flat | Folded | match_0(content); selection | count | 0 | count |
| page_near_empty | html | flat outside figure regions | Id | content cells (letters and digits) | count | - | count |
| no_excess_repeats | html | flat outside figure regions | Folded | min_run-cell runs written twice, each cell over its gold count; spaced scripts only | not_exists | 0 | blank |
| no_invented_text | html | flat outside figure regions, outside tables or only tables by scope | Folded (the roles of present swapped: output spans located in the gold) | runs of content cells of the output that no covered window holds | not_exists | one edit per edit_rate content cells of a window | blank |
| table_cell | html | grid | Folded | anchor line eq_k cell; every role has a witness line | exists | one, shared by the cell and its roles | fail |
| table_cell.shape | html | grid | Folded | as table_cell, plus a blank side (`empty`) or no text beyond (`end`) for each anchor | all | one, shared by the cell and its roles | fail |
| layout_kind | blocks | blocks | off chain (label order) | the holder of place has label <= expected | unique | - | fail |
| layout_absent | blocks | blocks | off chain (label order) | a block whose label <= a forbidden kind | not_exists | - | blank |
| max_tables | html | markup | off chain | table elements | not_exists | - | blank |
| empty_cell_ratio | html | grid | off chain | blank slots over all slots of a table (min_cells or more, 20 when unset) | not_exists | - | blank |
| no_block_in_cell | html | markup | off chain | block markup in a cell | not_exists | - | blank |
| table_shape | html | grid | Folded | the tables holding the most anchors (cell claims) have a column count and a row count in range | all | one, shared by the anchors | fail |
| list_markers | html | markup lines | Folded (text located by the chain; levels and bullets are markup) | each item is a line, in order, of an ol item or after a written bullet | all | 0 | fail |
| heading_levels | html | markup headings | Folded (text located by the chain; levels and bullets are markup) | each text is a heading element; the levels order as the gold's depths | all | 0 | fail |
| figure_text | html | flat with image alt text | Folded (cased with exact_case) | match_k(content), as present; a number or latex as present reads it | exists | content | fail |
| alt_text | html | markup | off chain | an image with no alt text that draws | not_exists | - | blank |
| format | html | marks | Folded (the context located by the chain; marks are markup) | context match; the span carries the marks; no spill | exists | 0 | fail |
| format.absent | html | marks | Folded (the context located by the chain; marks are markup) | context match (locator); the span carries a mark the test says is off (claim) | locator_and_not_exists | 0 | fail |

## What the contract adds

What the contract (`schema.py`) adds to the chain's and the reader's rules ([chain.md](chain.md), [reader.md](reader.md)):

- `order`: an `order` test is two claims on the chain at folded, each at the test's budget, and passes when some copy of `before` ends before some copy of `after` begins. A pass that needs a copy other than the first of either is reported as `[copy] ordered by a copy other than the first`. A failure names the claim that is missing (`[chain]`, or with `OPB_EXPLAIN=1` the chain rules whose removal alone would pass it), or `[order]` when both are found but not in order.
- The label order: `layout_absent` reads it: a block whose label is at most a forbidden kind counts. Only `list` and `form` are at most `text`; `caption`, `footnote` and every other label are kinds of their own. `layout_kind` already reads it as `AS_TEXT`.
- A footnote mark is a kept `Mark` that equals only a `Mark`, in every type and level: gold `Smith 1` fails on `Smith<sup>1</sup>`, gold `Smith` passes it at cased and folded where marks are free.
- The loader lints `order` tests (`lint.order_lint`): `before` and `after` the same text or one inside the other, which it warns of (it does not refuse). The check that either text is found more than once in the page's reference text (the transcription the test was written from) is implemented (`check(pages, references=...)`) but not run unless asked: a dataset ships no transcription today.
- Per-claim budgets: an `order` test keeps the budget of `before` and of `after` separately (`text_claims.Order.budgets`); when the two args have the same `max_diffs`, they share it.

## Blank fields and the negative `format` test

- A blank field's label outside a table cell is read on the region relation: each copy of the label (at folded, in one cell or paragraph, not inside a longer stop) opens a region to the next stop or the next copy of the label, blank when it holds only white space and placeholder symbols (`_ . · …`), once the printed mask (if the test has one) is taken out once; what comes before the label in its block must be blank or another label or stop. A label in a table cell is read on the grid (`present-text.md`, "Blank fields"); on a page with a table the cell reader cannot parse, the plain reading of the text applies throughout.
- A negative `format` test is a locator and a claim (`locator_and_not_exists`): it passes when the span is found and carries none of the listed marks, including on a page with no marks at all.
