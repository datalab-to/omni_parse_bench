# `table_shape`

**Asks:** the output builds its tables sanely: not a grid of mostly empty cells, no block markup inside a cell, and
no more tables than the page has. It is a test of the whole output, not of one cell
(`table_cell` reads a cell and its neighbours). It catches parser failures that no test of text can see: a table
padded with hundreds of empty cells, or cells that hold paragraphs, lists or whole tables. The published dataset
holds no tests of this type yet.

Family: tables. Reads: `html`. Tests in the dataset: 0.

## Gold example

```json
{"test_type": "table_shape", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {},
 "settings": {"max_empty_cell_ratio": 0.5, "no_block_in_cell": true, "max_tables": 1}}
```

- No args: the test reads the whole output.
- `settings` are one or more of the three below; a test sets the ones it needs, and the others are not checked.
  The test passes when every setting it gives holds, and the why names each one that does not.
- `max_empty_cell_ratio`, a number from 0 up to (not including) 1: the most that the cells with no visible text
  may be of a table's cells. Each visible table is judged on its own, so a bloated table cannot be diluted by good
  ones (case ts-per-table); a merged cell (`colspan`, `rowspan`) counts once. A cell is empty when it holds only white space and invisible characters (a no-break space, a zero-width
  space) and no image (case ts-image-cell). A table of fewer than `20` cells is not judged
  (case ts-few-cells): a share of a handful of cells means little. The limit is inclusive (case ts-at-ratio).
- `no_block_in_cell`, true: no `<td>` or `<th>` holds block markup. Block markup is `<p>`, `<div>`, `<h1>` to
  `<h6>`, `<ul>`, `<ol>`, `<li>`, `<dl>`, `<dt>`, `<dd>`, `<table>`, `<pre>`, `<blockquote>` and `<hr>`, and a run of
  two `<br>` (white space and comments between them allowed), which is a paragraph break. A single `<br>` is a
  line break within a cell and is fine, as inline markup is (case ts-inline). The element is looked for in its
  nearest cell, so a table inside a cell is itself block markup there (case ts-table-in-cell), and block markup
  outside any cell is not looked at (case ts-block-outside).
- `max_tables`, a whole number from 0: the most `<table>` elements the page draws, nested ones included (case
  ts-nested-table).

**`max_tables` is here, and `layout_absent` does not replace it.** `layout_absent` with `kinds: ["table"]` reads the
`blocks` output, needs a `page_near_empty` test on its page (the loader refuses it otherwise) and says nothing of
the html a system wrote. A page with no table where a system writes a table in html needs a test of the html, and
`max_tables` is that test, at 0 for a page with none or at the count the page has. Text and number tests
read through a table's cells, so a spurious table costs them nothing.

## How it reads

**Hidden markup** (`<template>`, `hidden`, `display:none`, a script) is not read, as for every html test.

**Empty output.** `table_shape` only says what the output must not hold, so it is a negative test: it fails an
output with nothing in it (case ts-no-output), unless the page's gold holds a `page_near_empty` test (case
ts-blank-page); see [the empty output](README.md#empty-output). Unlike `layout_absent`, a page with a `table_shape`
test needs no `page_near_empty` test.

## Rules

What the test ignores:

<!-- cases:table-shape-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | fewer than 20 cells in all: too few to judge, however empty | `max_empty_cell_ratio` 0.0 | a table of 3 rows of 6 empty cells (18) | pass | `ts-few-cells` |
| I | exactly the ratio: it is a most | `max_empty_cell_ratio` 0.5 | a table of 4 rows of 5 cells, 10 empty | pass | `ts-at-ratio` |
| I | two tables of 10 cells, one empty: each is under 20 cells, so none is judged | `max_empty_cell_ratio` 0.5 | two tables of 10 cells, one full and one empty | pass | `ts-small-tables` |
| I | a cell that holds only an image is not empty | `max_empty_cell_ratio` 0.0 | a table of 20 cells that each hold an image | pass | `ts-image-cell` |
| I | inline markup and one line break in a cell | `no_block_in_cell` | `<table><tr><td>a <b>b</b><sup>1</sup><br>c <code>d</code></td></tr></table>` | pass | `ts-inline` |
| I | block markup outside every cell | `no_block_in_cell` | `<p>x</p><div>y</div><table><tr><th>h</th></tr></table>` | pass | `ts-block-outside` |
| I | two tables, when two are allowed | `max_tables` 2 | `<table><tr><td>a</td></tr></table><table><tr><td>b</td></tr></table>` | pass | `ts-two-tables` |
| I | no table at all, when none is allowed | `max_tables` 0 | `<p>Plain text only.</p>` | pass | `ts-no-table` |
| I | no output at all, on a page with a `page_near_empty` test | `max_tables` 0, on a page with a `page_near_empty` test | `""` | pass | `ts-blank-page` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:table-shape-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | cells filled with filler text: they have visible text | `max_empty_cell_ratio` 0.0 | a table of 20 cells each holding `v0`, `v1`, ... | pass | `ts-filler-cells` |
| B | a table split in many small tables, none with a block | `max_empty_cell_ratio` 0.5, `no_block_in_cell` | 30 one-cell tables | pass | `ts-split-cells` |
<!-- /cases -->

What it penalizes:

<!-- cases:table-shape-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a grid mostly of empty cells | `max_empty_cell_ratio` 0.5 | a table of 5 rows of 8 cells, 36 empty | fail: `table 1: 36 of 40 cells are empty (90%), more than 50%` | `ts-bloat` |
| P | one bloated table among good ones: tables are judged one by one | `max_empty_cell_ratio` 0.5 | a table of 40 filled cells, then a table of 40 cells with 36 empty | fail: `table 2: 36 of 40 cells are empty (90%), more than 50%` | `ts-per-table` |
| P | cells with white space, a no-break space or a zero-width space are empty | `max_empty_cell_ratio` 0.5 | a table of 20 cells of `&nbsp;` | fail | `ts-no-visible-text` |
| P | no output at all, on a page that is not blank | `max_tables` 0 | `""` | fail: `no output: a test of what the page does not hold passes only an output that writes something, unless the page is blank (a page_near_empty test)` | `ts-no-output` |
| P | a paragraph in a cell | `no_block_in_cell` | `<table><tr><td>a <p>b</p></td></tr></table>` | fail: `a <p> in a cell: 'a b'` | `ts-p-in-cell` |
| P | a list in a cell | `no_block_in_cell` | `<table><tr><td><ul><li>a</li></ul></td></tr></table>` | fail | `ts-list-in-cell` |
| P | a table in a cell | `no_block_in_cell` | `<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>` | fail | `ts-table-in-cell` |
| P | two line breaks in a row in a cell | `no_block_in_cell` | `<table><tr><td>a<br> <br>b</td></tr></table>` | fail: `a <br><br> in a cell: 'a b'` | `ts-br-run` |
| P | several block elements: the first is named | `no_block_in_cell` | `<table><tr><td><p>a</p><div>b</div></td></tr></table>` | fail: `a <p> in a cell: 'a b' (and 1 more)` | `ts-many-blocks` |
| P | three tables, when two are allowed | `max_tables` 2 | `<table><tr><td>a</td></tr></table><table><tr><td>a</td></tr></table><table><tr><td>a</td></tr></table>` | fail: `3 tables, more than 2` | `ts-too-many-tables` |
| P | a table inside a table counts as a table | `max_tables` 1 | `<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>` | fail | `ts-nested-table` |
| P | every setting that fails is named | `max_empty_cell_ratio` 0.1, `no_block_in_cell`, `max_tables` 1 | a table of 25 cells each holding an empty paragraph, then a second table | fail: `table 1: 25 of 25 cells are empty (100%), more than 10%; a <p> in a cell: '' (and 24 more); 2 tables, more than 1` | `ts-each-setting` |
<!-- /cases -->

## Building a test

- **Set only what the page's gold shows.** Use `max_empty_cell_ratio` where a person reviewing the page sees a
  table that is mostly filled (a ratio a faithful system stays within: printed tables have empty cells too, so
  take the page's own share and leave room), and `no_block_in_cell` where its cells hold single lines or
  inline markup. Use `max_tables` where the number of tables is clear.
- **A merged cell is one cell**, so a table whose merged cells span many empty slots is not bloated by the count.
- **Pair it with `table_cell` tests** for the content: this test never reads what a cell says.

## Blind spots

- **Cells filled with filler text** are not empty (case ts-filler-cells): the ratio reads visible text, not its meaning.
- **A table split into many small tables** has no bloat and no block, and passes `no_block_in_cell` and the ratio
  (case ts-split-cells), since a table under 20 cells is not judged; only `max_tables` counts them.

## Failure message

The why reads `table <k>: <n> of <m> cells are empty (<p>%), more than <limit>%`, `a <tag> in a cell: <text>` (the text cut
at 60 characters, then `(and <n> more)`) and `<n> tables, more than <max>`, joined with `; `.

## See also

[table_cell.md](table_cell.md), [layout_absent.md](layout_absent.md), [README.md](README.md#empty-output).
