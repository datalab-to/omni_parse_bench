# `empty_cell_ratio`

<!-- summary:empty-cell-ratio -->
This test asks whether each table of 20 or more slots is not mostly blank slots.

**Passes:** a table of fewer than 20 cells, however empty (case `ec-few-cells`).

**Fails:** a table of 5 rows of 8 cells with 36 empty, at a limit of 0.5 (case `ec-bloat`).

- **Free:** a table of fewer than 20 cells, and a cell that holds only an image.
- **Costs an edit:** nothing: the test has no edit budget.
- **Always fails:** one table over the limit, even among good ones, cells of white space only.
<!-- /summary -->

**Asks:** the output's tables are not grids of mostly empty cells. It is a test of the whole output, not of one
cell (`table_cell` reads a cell and its neighbors). It catches a parser failure that no test of text can see: a
table padded with hundreds of empty cells. The published dataset holds no tests of this type yet. A table inside a `<figure>` is skipped, as in [`max_tables`](max_tables.md) (the one proposition for the three table guards).

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.empty_cell_ratio -->351<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [The table guards judge slots of tables outside figures](laws.md#the-table-guards-judge-slots-of-tables-outside-figures); [A blank cell is one thing in every test](laws.md#a-blank-cell-is-one-thing-in-every-test).

## Gold example

```json
{"test_type": "empty_cell_ratio", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {"max": {"value": 0.5}},
 "settings": {}}
```

- No args: the test reads the whole output.
- `settings` are `max`, a number from 0 up to (not including) 1: the most that the slots with no
  visible text may be of a table's slots; and `min_cells`, a whole number, 1 or more (20 when the gold does not
  state it): a table of fewer slots is not judged (case ec-few-cells), since a share of a handful of slots means
  little. Each visible table is judged on its own, so a bloated table cannot be diluted by good ones (case
  ec-per-table). The test counts slots, as the HTML standard places them: a merged cell (`colspan`, `rowspan`)
  counts the slots it covers, so a span and the same cell written once in each slot give one verdict (case
  ec-span-slots), and a slot no cell covers is vacant and counts nowhere. A slot is empty when its cell holds
  only white space and invisible characters (a no-break space, a zero-width space) and no image (an empty
  `<svg></svg>` or `<math></math>` draws nothing and is no image) (case ec-image-cell). The limit is inclusive
  (case ec-at-ratio), compared in exact arithmetic on the decimal as written.

## How it reads

**Group rows (proposition `group_rows`).** A table prints a label over a block of rows as a row of that label
(`2019 | | |`): a group row, as [`table_cell`](table_cell.md) defines it (case ec-group-rows). Its empty slots are excused against the
filled slots outside group rows, one for one: with `excused` the lesser of the empty slots in group rows and the
filled slots in the other rows, the share is `(empty - excused) / (slots - excused)`, empty slots counted over
the whole table. A heading may excuse its blanks only against real data: a table of 500 rows of `year | | |`
has none, so nothing is excused and it fails (cases ec-group-values-blank, ec-year-rows). The budget never grows
with padding: an empty cell added outside a group row adds to the empty cells and the cells alike and to nothing
else, so adding empty cells never makes a failing table pass. The minimum counts
all of the table's slots, before any are excused. The basis is a count over every table of the published runs
(700 verdicts move to pass; the grids of empty cells that a floor of group-row cells would have let through
under padding are failed by the budget).

**Hidden markup** (`<template>`, `hidden`, `display:none`, a script) is not read, as for every html test.

**Empty output.** `empty_cell_ratio` only says what the output must not hold, so it is a negative test: it passes an output with nothing in it (case ec-no-output), on a blank page or not (case ec-blank-page); see [the empty output](README.md#empty-output): nothing written is nothing wrong written.

## Rules

What the test ignores:

<!-- cases:empty-cell-ratio-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | an empty table inside a figure is the figure's reading, no table of the page | `max` 0.0 | a figure holding a table of 24 empty cells | pass | `ec-figure-table` (M694) |
| I | fewer than 20 cells in all: too few to judge, however empty | `max` 0.0 | a table of 3 rows of 6 empty cells (18) | pass | `ec-few-cells` |
| I | exactly the ratio: it is a most | `max` 0.5 | a table of 4 rows of 5 cells, 10 empty | pass | `ec-at-ratio` |
| I | two tables of 10 cells, one empty: each is under 20 cells, so none is judged | `max` 0.5 | two tables of 10 cells, one full and one empty | pass | `ec-small-tables` |
| I | a cell that holds only an image is not empty | `max` 0.0 | a table of 20 cells that each hold an image | pass | `ec-image-cell` |
| I | group-heading rows (a label, then empty cells) are left out of the count | `max` 0.1 | 5 group rows of a label and 3 empty cells over 15 rows of 4 filled cells | pass | `ec-group-rows` (M247, M494) |
| I | no output at all, on a page with a `page_near_empty` test | `max` 0.5, on a page with a `page_near_empty` test | `""` | pass | `ec-blank-page` |
| I | no output at all: nothing written is nothing wrong written | `max` 0.5 | `""` | pass | `ec-no-output` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:empty-cell-ratio-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | cells filled with filler text: they have visible text | `max` 0.0 | a table of 20 cells each holding `v0`, `v1`, ... | pass | `ec-filler-cells` |
| B | a table split in many small tables, each under 20 cells | `max` 0.5 | 30 one-cell tables, all empty | pass | `ec-split-cells` |
<!-- /cases -->

What it penalizes:

<!-- cases:empty-cell-ratio-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a grid mostly of empty cells | `max` 0.5 | a table of 5 rows of 8 cells, 36 empty | fail: `table 1: 36 of 40 slots are empty (90%), more than 50%` | `ec-bloat` |
| P | one bloated table among good ones: tables are judged one by one | `max` 0.5 | a table of 40 filled cells, then a table of 40 cells with 36 empty | fail: `table 2: 36 of 40 slots are empty (90%), more than 50%` | `ec-per-table` |
| P | a blank cell spanning a whole row counts the slots it covers, as its repeats do | `max` 0.1 | 4 rows of 4 filled cells, then one blank cell spanning 4 slots | fail | `ec-span-slots` |
| P | cells with white space, a no-break space or a zero-width space are empty | `max` 0.5 | a table of 20 cells of `&nbsp;` | fail | `ec-no-visible-text` |
| P | the same table with its values blanked: no filled cell is outside a group row, so no empty cell is excused | `max` 0.1 | 5 group rows over 15 rows of a label and 3 empty cells | fail | `ec-group-values-blank` (M247, M494) |
| P | 500 rows of a year and empty cells: group rows excuse nothing without filled cells beside them | `max` 0.5 | 500 rows of `year | | |` | fail | `ec-year-rows` |
<!-- /cases -->

## Building a test

- **Set only what the page's gold shows.** Use it where a person reviewing the page sees a table that is mostly
  filled, with a ratio a faithful system stays within: printed tables have empty cells too, so take the page's own
  share and leave room.
- **A merged cell counts its slots**, so a table whose merged cells span many empty slots is as bloated as the same table written cell by cell.
- **Pair it with `table_cell` tests** for the content: this test never reads what a cell says.

## Blind spots

- **Cells filled with filler text** are not empty (case ec-filler-cells): the ratio reads visible text, not its
  meaning.
- **A table split into many small tables** has no bloat, since a table under 20 cells is not judged (case
  ec-split-cells); only [max_tables.md](max_tables.md) counts them.

## Why it fails

The why reads `table <k>: <n> of <m> slots are empty (<p>%), more than <limit>%`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:empty-cell-ratio -->
| reason | rule | cases |
|---|---|---|
| `table {n}: {n} of {n} slots are empty ({n}%), more than {n}%` | [How it reads](#how-it-reads) | `ec-bloat`, `ec-per-table`, `ec-span-slots`, `ec-no-visible-text`, `ec-group-values-blank` (+1 more) |
<!-- /why -->

## See also

[table_cell.md](table_cell.md), [max_tables.md](max_tables.md), [no_block_in_cell.md](no_block_in_cell.md),
[README.md](README.md#empty-output).
