# `no_block_in_cell`

<!-- summary:no-block-in-cell -->
This test asks whether no table cell holds block markup.

**Passes:** a cell with inline markup and one line break (case `nb-inline`).

**Fails:** a cell with a paragraph in it (case `nb-p-in-cell`).

- **Free:** inline tags, a superscript, and one `<br>` in a cell.
- **Costs an edit:** nothing: the test has no edit budget.
- **Always fails:** a paragraph, a list or a table in a cell, two line breaks in a row, and an empty output on a page that is not blank.
<!-- /summary -->

**Asks:** no table cell holds block markup. It is a test of the whole output, not of one cell (`table_cell` reads a
cell and its neighbors). It catches a parser that puts paragraphs, lists or whole tables inside cells. The
published dataset holds no tests of this type yet.

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.no_block_in_cell -->0<!-- /count -->.

## Gold example

```json
{"test_type": "no_block_in_cell", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {},
 "settings": {}}
```

- No args and no settings: the test reads the whole output.
- No `<td>` or `<th>` holds block markup. Block markup is `<p>`, `<div>`, `<h1>` to `<h6>`, `<ul>`, `<ol>`,
  `<li>`, `<dl>`, `<dt>`, `<dd>`, `<table>`, `<pre>`, `<blockquote>` and `<hr>`, and a run of two `<br>` (white
  space and comments between them allowed), which is a paragraph break. A single `<br>` is a line break within a cell
  and is fine, as inline markup is (case nb-inline). The element is looked for in its nearest cell, so a table inside
  a cell is itself block markup there (case nb-table-in-cell), and block markup outside any cell is not looked at
  (case nb-block-outside).

## How it reads

**Hidden markup** (`<template>`, `hidden`, `display:none`, a script) is not read, as for every html test.

**Empty output.** `no_block_in_cell` only says what the output must not hold, so it is a negative test: it fails an
output with nothing in it (case nb-no-output), unless the page's gold holds a `page_near_empty` test (case
nb-blank-page); see [the empty output](README.md#empty-output). A page with a `no_block_in_cell` test needs no
`page_near_empty` test.

## Rules

What the test ignores:

<!-- cases:no-block-in-cell-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | inline markup and one line break in a cell | `no_block_in_cell` | `<table><tr><td>a <b>b</b><sup>1</sup><br>c <code>d</code></td></tr></table>` | pass | `nb-inline` |
| I | block markup outside every cell | `no_block_in_cell` | `<p>x</p><div>y</div><table><tr><th>h</th></tr></table>` | pass | `nb-block-outside` |
| I | no output at all, on a page with a `page_near_empty` test | `no_block_in_cell`, on a page with a `page_near_empty` test | `""` | pass | `nb-blank-page` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:no-block-in-cell-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a table split in many small tables, none with a block | `no_block_in_cell` | 30 one-cell tables | pass | `nb-split-cells` |
<!-- /cases -->

What it penalizes:

<!-- cases:no-block-in-cell-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | no output at all, on a page that is not blank | `no_block_in_cell` | `""` | fail: `no output: a test of what the page does not hold passes only an output that writes something, unless the page is blank (a page_near_empty test)` | `nb-no-output` |
| P | a paragraph in a cell | `no_block_in_cell` | `<table><tr><td>a <p>b</p></td></tr></table>` | fail: `a <p> in a cell: 'a b'` | `nb-p-in-cell` |
| P | a list in a cell | `no_block_in_cell` | `<table><tr><td><ul><li>a</li></ul></td></tr></table>` | fail | `nb-list-in-cell` |
| P | a table in a cell | `no_block_in_cell` | `<table><tr><td><table><tr><td>a</td></tr></table></td></tr></table>` | fail | `nb-table-in-cell` |
| P | two line breaks in a row in a cell | `no_block_in_cell` | `<table><tr><td>a<br> <br>b</td></tr></table>` | fail: `a <br><br> in a cell: 'a b'` | `nb-br-run` |
| P | several block elements: the first is named | `no_block_in_cell` | `<table><tr><td><p>a</p><div>b</div></td></tr></table>` | fail: `a <p> in a cell: 'a b' (and 1 more)` | `nb-many-blocks` |
<!-- /cases -->

## Building a test

- **Set it where the page's cells hold single lines or inline markup**, as a person reviewing the page sees them.
- **Pair it with `table_cell` tests** for the content: this test never reads what a cell says.

## Blind spots

- **A table split into many small tables** has no block, and passes (case nb-split-cells); only
  [max_tables.md](max_tables.md) counts them.

## Why it fails

The why reads `a <tag> in a cell: <text>` (the text cut at 60 characters, then `(and <n> more)`).

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:no-block-in-cell -->
| reason | rule | cases |
|---|---|---|
| `a {block} in a cell: {x}` | [How it reads](#how-it-reads) | `nb-p-in-cell`, `nb-list-in-cell`, `nb-table-in-cell`, `nb-br-run`, `nb-many-blocks` |
<!-- /why -->

## See also

[table_cell.md](table_cell.md), [max_tables.md](max_tables.md), [empty_cell_ratio.md](empty_cell_ratio.md),
[README.md](README.md#empty-output).
