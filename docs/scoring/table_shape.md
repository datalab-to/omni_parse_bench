# `table_shape`

<!-- summary:table-shape -->
This test asks whether the output draws a table of the page's shape: its width and its height.

**Passes:** a table with the anchors `a` and `f`, three columns and two rows, when 3 columns and 2 rows are asked (case `ts-in-range`).

**Fails:** the same table, when 4 to 5 columns are asked (case `ts-too-few-columns`).

- **Free:** any shape inside the ranges, tables beside the one that holds the anchors, and a spanning cell (it counts the slots it covers).
- **Costs an edit:** the anchors are cell claims: each costs the edits its `max_diffs` allows, as a `table_cell` cell does.
- **Always fails:** a page where no table holds an anchor, and a table that holds the anchors with too few or too many columns or rows.
<!-- /summary -->

**Asks:** the table of the output that holds the page's table has the page's shape. The test says which table it
means by `anchors`, two or more of its cells, and bounds its columns and its rows by two ranges. It catches a
parser that splits one table in two, merges two, or loses its columns, which `table_cell` tests of single cells
cannot see.

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.table_shape -->0<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [A table's shape is judged on the table that holds its anchors](laws.md#a-tables-shape-is-judged-on-the-table-that-holds-its-anchors).

## Gold example

```json
{"test_type": "table_shape", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {"anchors": [{"text": "Year", "max_diffs": 0}, {"text": "Total", "max_diffs": 0}],
          "cols": {"value": [2, 3]},
          "rows": {"value": [4, 6]}},
 "settings": {}}
```

- `anchors`: a list of two or more distinct cell texts of one table of the page, text args that share one
  `max_diffs`. Choose them across the table, one in its first row and one in its last.
- `cols` and `rows`: `{"value": [lowest, highest]}`, whole numbers with `1 <= lowest <= highest`, both inclusive.
  Set the range per table: the true shape, with the room a correct reading fairly needs (a merged heading may add
  or drop a row). The scorer has no constant of its own.

## How it reads

**The tables.** The output's tables as `table_cell` reads them, from the one reading (a pipe-written table is
text): a table inside a `<figure>` or hidden is not read.

**The holder.** An anchor is *held* by a table when a cell of the table matches it as a cell claim (case
ts-in-range), at the test's `max_diffs`. The holders are the tables that hold the most anchors. When no table holds
an anchor, the test fails (case ts-no-holder, ts-no-table, ts-figure-table).

**The shape.** A holder's columns are the width of its grid and its rows the height, counted in slots: a spanning
cell counts the slots it covers (case ts-span-slots), the same cell written again in each slot counts the same
(case ts-repeated-slots), and a vacant slot counts for nothing. Every holder must have a number of columns in
`cols` and of rows in `rows`, so two tables that hold the anchors equally are both judged (cases ts-two-holders,
ts-one-holder-out). A table that holds fewer anchors is not judged (case ts-other-table).

## Rules

What the test ignores:

<!-- cases:table-shape-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a table of 3 columns and 2 rows, in both ranges | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-in-range` |
| I | a wide range: any shape inside it | anchors `a`, `f`, columns 2 to 5, rows 1 to 9 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-wide-range` |
| I | a spanning cell counts the slots it covers | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td colspan=2>a</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-span-slots` |
| I | another table beside the holder is not judged | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td>x</td></tr></table><table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-other-table` |
| I | a cell written again in each slot counts the same slots | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td>a</td><td>a</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-repeated-slots` |
| I | two holders, both in range | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table><table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | pass | `ts-two-holders` |
<!-- /cases -->

What it penalizes:

<!-- cases:table-shape-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | fewer columns than the range | anchors `a`, `f`, columns 4 to 5, rows 2 to 2 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | fail: `the table holding 2 of 2 anchors has 3 columns, not 4 to 5` | `ts-too-few-columns` |
| P | more rows than the range | anchors `a`, `f`, columns 3 to 3, rows 3 to 4 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | fail: `the table holding 2 of 2 anchors has 2 rows, not 3 to 4` | `ts-too-many-rows` |
| P | no table holds an anchor | anchors `zzz`, `yyy`, columns 1 to 9, rows 1 to 9 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>` | fail: `no table holds the anchors` | `ts-no-holder` |
| P | two holders, one out of range: every holder is judged | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table><table><tr><td>a</td><td>f</td></tr></table>` | fail: `the table holding 2 of 2 anchors has 2 columns, not 3 to 3` | `ts-one-holder-out` |
| P | a table in a figure is not read: no table holds the anchors | anchors `a`, `f`, columns 3 to 3, rows 2 to 2 | `<figure><table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table></figure>` | fail | `ts-figure-table` |
| P | no table in the output | anchors `a`, `f`, columns 1 to 9, rows 1 to 9 | `<p>a f</p>` | fail: `no table holds the anchors` | `ts-no-table` |
<!-- /cases -->

## Building a test

- **One test per table of the page**: a page with n tables gets n tests, each with its own anchors.
- **Pick anchors that only that table holds**, two or more, spread over its first and last rows, so the holder is
  the table meant and a table of another shape beside it is not judged.
- **Set the ranges wide enough for a correct reading**, and no wider.

## Why it fails

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:table-shape -->
| reason | rule | cases |
|---|---|---|
| `no table holds the anchors` | [How it reads](#how-it-reads) | `ts-no-holder`, `ts-figure-table`, `ts-no-table` |
| `the table holding {n} of {n} anchors has {n} columns, not {n} to {n}` | [How it reads](#how-it-reads) | `ts-too-few-columns`, `ts-one-holder-out` |
| `the table holding {n} of {n} anchors has {n} rows, not {n} to {n}` | [How it reads](#how-it-reads) | `ts-too-many-rows` |
<!-- /why -->

## See also

[table_cell.md](table_cell.md), [max_tables.md](max_tables.md), [empty_cell_ratio.md](empty_cell_ratio.md).
