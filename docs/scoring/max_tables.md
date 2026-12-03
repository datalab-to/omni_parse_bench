# `max_tables`

**Asks:** the output draws no more tables than the page has. It is a test of the whole output, not of one cell
(`table_cell` reads a cell and its neighbours). It catches a parser that writes a table where the page has none, or
splits one table into many. The published dataset holds no tests of this type yet.

Family: tables. Reads: `html`. Tests in the dataset: 0.

## Gold example

```json
{"test_type": "max_tables", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {},
 "settings": {"max_tables": 1}}
```

- No args: the test reads the whole output.
- `settings` are exactly `max_tables`, a whole number from 0: the most `<table>` elements the page draws, nested
  ones included (case mt-nested-table).

**`layout_absent` does not replace it.** `layout_absent` with `kinds: ["table"]` reads the `blocks` output and says
nothing of the html a system wrote. A page with no table where a system writes a table in html needs a test of the
html, and `max_tables` is that test, at 0 for a page with none or at the count the page has. Text and number tests
read through a table's cells, so a spurious table costs them nothing.

## How it reads

**Hidden markup** (`<template>`, `hidden`, `display:none`, a script) is not read, as for every html test.

**Empty output.** `max_tables` only says what the output must not hold, so it is a negative test: it fails an
output with nothing in it (case mt-no-output), unless the page's gold holds a `page_near_empty` test (case
mt-blank-page); see [the empty output](README.md#empty-output). A page with a `max_tables` test needs no
`page_near_empty` test.

## Rules

What the test ignores:

<!-- cases:max-tables-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | two tables, when two are allowed | `max_tables` 2 | `<table><tr><td>a</td></tr></table><table><tr><td>b</td></tr></table>` | pass | `mt-two-tables` |
| I | no table at all, when none is allowed | `max_tables` 0 | `<p>Plain text only.</p>` | pass | `mt-no-table` |
| I | no output at all, on a page with a `page_near_empty` test | `max_tables` 0, on a page with a `page_near_empty` test | `""` | pass | `mt-blank-page` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:max-tables-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a grid drawn with `<div>` elements: it has no `<table>` element | `max_tables` 0 | `<div><div>a</div><div>b</div></div>` | pass | `mt-div-grid` |
<!-- /cases -->

What it penalizes:

<!-- cases:max-tables-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | no output at all, on a page that is not blank | `max_tables` 0 | `""` | fail: `no output: a test of what the page does not hold passes only an output that writes something, unless the page is blank (a page_near_empty test)` | `mt-no-output` |
| P | three tables, when two are allowed | `max_tables` 2 | `<table><tr><td>a</td></tr></table><table><tr><td>a</td></tr></table><table><tr><td>a</td></tr></table>` | fail: `3 tables, more than 2` | `mt-too-many-tables` |
| P | a table inside a table counts as a table | `max_tables` 1 | `<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>` | fail | `mt-nested-table` |
<!-- /cases -->

## Building a test

- **Set it where the number of tables is clear**: 0 for a page with none, or the count the page has.
- **Pair it with `table_cell` tests** for the content: this test never reads what a cell says.

## Blind spots

- **A grid drawn without `<table>` elements** is not counted (case mt-div-grid): the test counts elements.

## Failure message

The why reads `<n> tables, more than <max>`.

## See also

[table_cell.md](table_cell.md), [empty_cell_ratio.md](empty_cell_ratio.md),
[no_block_in_cell.md](no_block_in_cell.md), [layout_absent.md](layout_absent.md),
[README.md](README.md#empty-output).
