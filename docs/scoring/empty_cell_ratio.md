# `empty_cell_ratio`

<!-- summary:empty-cell-ratio -->
This test asks whether each table of 20 or more cells is not mostly empty cells.

**Passes:** a table of fewer than 20 cells, however empty (case `ec-few-cells`).

**Fails:** a table of 5 rows of 8 cells with 36 empty, at a limit of 0.5 (case `ec-bloat`).

- **Free:** a table of fewer than 20 cells, and a cell that holds only an image.
- **Costs an edit:** nothing: the test has no edit budget.
- **Always fails:** one table over the limit, even among good ones, cells of white space only.
<!-- /summary -->

**Asks:** the output's tables are not grids of mostly empty cells. It is a test of the whole output, not of one
cell (`table_cell` reads a cell and its neighbors). It catches a parser failure that no test of text can see: a
table padded with hundreds of empty cells. The published dataset holds no tests of this type yet. A table inside a `<figure>` is skipped, as in [`max_tables`](max_tables.md) (the one law for the three table guards).

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.empty_cell_ratio -->608<!-- /count -->.

## Gold example

```json
{"test_type": "empty_cell_ratio", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {},
 "settings": {"max_empty_cell_ratio": 0.5}}
```

- No args: the test reads the whole output.
- `settings` are exactly `max_empty_cell_ratio`, a number from 0 up to (not including) 1: the most that the cells
  with no visible text may be of a table's cells. Each visible table is judged on its own, so a bloated table cannot
  be diluted by good ones (case ec-per-table); a merged cell (`colspan`, `rowspan`) counts once. A cell is empty
  when it holds only white space and invisible characters (a no-break space, a zero-width space) and no image
  (case ec-image-cell). A table of fewer than `20` cells is not judged (case ec-few-cells): a share of a handful of
  cells means little. The limit is inclusive (case ec-at-ratio).

## How it reads

**Group-heading rows (law `group_rows`).** A table prints a label over a block of rows as a row of one cell with
text and blank cells after it (`2019 | | |`). Such a row has a first cell with visible text that spans nothing, at
least one more cell, and every other cell empty (case ec-group-rows). Its empty cells are excused against the
filled cells outside group rows, one for one: with `excused` the lesser of the empty cells in group rows and the
filled cells in the other rows, the share is `(empty - excused) / (cells - excused)`, empty cells counted over
the whole table. A heading may excuse its blanks only against real data: a table of 500 rows of `year | | |`
has none, so nothing is excused and it fails (cases ec-group-values-blank, ec-year-rows). The budget never grows
with padding: an empty cell added outside a group row adds to the empty cells and the cells alike and to nothing
else, so adding empty cells never makes a failing table pass (relations M247, M494). The 20-cell minimum counts
all of the table's cells, before any are excused. The basis is a count over every table of the published runs
(700 verdicts move to pass; the grids of empty cells that a floor of group-row cells would have let through
under padding are failed by the budget).

**Hidden markup** (`<template>`, `hidden`, `display:none`, a script) is not read, as for every html test.

**Empty output.** `empty_cell_ratio` only says what the output must not hold, so it is a negative test: it passes an output with nothing in it (case ec-no-output), on a blank page or not (case ec-blank-page); see [the empty output](README.md#empty-output): nothing written is nothing wrong written.

## Rules

What the test ignores:

<!-- cases:empty-cell-ratio-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | an empty table inside a figure is the figure's reading, no table of the page (relation M694) | `max_empty_cell_ratio` 0.0 | a figure holding a table of 24 empty cells | pass | `ec-figure-table` (M694) |
| I | fewer than 20 cells in all: too few to judge, however empty | `max_empty_cell_ratio` 0.0 | a table of 3 rows of 6 empty cells (18) | pass | `ec-few-cells` |
| I | exactly the ratio: it is a most | `max_empty_cell_ratio` 0.5 | a table of 4 rows of 5 cells, 10 empty | pass | `ec-at-ratio` |
| I | two tables of 10 cells, one empty: each is under 20 cells, so none is judged | `max_empty_cell_ratio` 0.5 | two tables of 10 cells, one full and one empty | pass | `ec-small-tables` |
| I | a cell that holds only an image is not empty | `max_empty_cell_ratio` 0.0 | a table of 20 cells that each hold an image | pass | `ec-image-cell` |
| I | group-heading rows (a label, then empty cells) are left out of the count | `max_empty_cell_ratio` 0.1 | 5 group rows of a label and 3 empty cells over 15 rows of 4 filled cells | pass | `ec-group-rows` (M247, M494) |
| I | no output at all, on a page with a `page_near_empty` test | `max_empty_cell_ratio` 0.5, on a page with a `page_near_empty` test | `""` | pass | `ec-blank-page` |
| I | no output at all: nothing written is nothing wrong written | `max_empty_cell_ratio` 0.5 | `""` | pass | `ec-no-output` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:empty-cell-ratio-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | cells filled with filler text: they have visible text | `max_empty_cell_ratio` 0.0 | a table of 20 cells each holding `v0`, `v1`, ... | pass | `ec-filler-cells` |
| B | a table split in many small tables, each under 20 cells | `max_empty_cell_ratio` 0.5 | 30 one-cell tables, all empty | pass | `ec-split-cells` |
<!-- /cases -->

What it penalizes:

<!-- cases:empty-cell-ratio-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a grid mostly of empty cells | `max_empty_cell_ratio` 0.5 | a table of 5 rows of 8 cells, 36 empty | fail: `table 1: 36 of 40 cells are empty (90%), more than 50%` | `ec-bloat` |
| P | one bloated table among good ones: tables are judged one by one | `max_empty_cell_ratio` 0.5 | a table of 40 filled cells, then a table of 40 cells with 36 empty | fail: `table 2: 36 of 40 cells are empty (90%), more than 50%` | `ec-per-table` |
| P | cells with white space, a no-break space or a zero-width space are empty | `max_empty_cell_ratio` 0.5 | a table of 20 cells of `&nbsp;` | fail | `ec-no-visible-text` |
| P | the same table with its values blanked: no filled cell is outside a group row, so no empty cell is excused | `max_empty_cell_ratio` 0.1 | 5 group rows over 15 rows of a label and 3 empty cells | fail | `ec-group-values-blank` (M247, M494) |
| P | 500 rows of a year and empty cells: group rows excuse nothing without filled cells beside them | `max_empty_cell_ratio` 0.5 | 500 rows of `year | | |` | fail | `ec-year-rows` |
<!-- /cases -->

## Building a test

- **Set only what the page's gold shows.** Use it where a person reviewing the page sees a table that is mostly
  filled, with a ratio a faithful system stays within: printed tables have empty cells too, so take the page's own
  share and leave room.
- **A merged cell is one cell**, so a table whose merged cells span many empty slots is not bloated by the count.
- **Pair it with `table_cell` tests** for the content: this test never reads what a cell says.

## Blind spots

- **Cells filled with filler text** are not empty (case ec-filler-cells): the ratio reads visible text, not its
  meaning.
- **A table split into many small tables** has no bloat, since a table under 20 cells is not judged (case
  ec-split-cells); only [max_tables.md](max_tables.md) counts them.

## Why it fails

The why reads `table <k>: <n> of <m> cells are empty (<p>%), more than <limit>%`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:empty-cell-ratio -->
| reason | rule | cases |
|---|---|---|
| `table {n}: {n} of {n} cells are empty ({n}%), more than {n}%` | [How it reads](#how-it-reads) | `ec-bloat`, `ec-per-table`, `ec-no-visible-text`, `ec-group-values-blank`, `ec-year-rows` |
<!-- /why -->

## See also

[table_cell.md](table_cell.md), [max_tables.md](max_tables.md), [no_block_in_cell.md](no_block_in_cell.md),
[README.md](README.md#empty-output).
