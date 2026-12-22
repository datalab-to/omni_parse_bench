# `layout_absent`

<!-- summary:layout-absent -->
This test asks whether no block on the page has one of the listed labels; it is meant for a blank page.

**Passes:** no blocks at all, on any page (case `la-no-blocks`).

**Fails:** a `heading` block with text on the same page (case `la-heading`).

- **Free:** a `figure` block (a stain, a stamp, a plate, case `la-figure`).
- **Costs an edit:** nothing: labels are compared as written and the test has no edit budget.
- **Always fails:** a block with a listed label, however small, .
<!-- /summary -->

**Asks:** no layout block on the page has one of these labels. It is the layout
test for a page that holds nothing a reader would mark up: a blank page, a plate's blank back, a page with only
a folio or a stain, where a system that invents a heading, a table or an equation is wrong. The published
dataset holds no tests of this type yet.

Family: layout. Reads: `blocks`. Tests in the dataset: <!-- count:type.layout_absent -->1,218<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [Layout absence is the dual of presence and reads no text](laws.md#layout-absence-is-the-dual-of-presence-and-reads-no-text).

## Gold example

```json
{"test_type": "layout_absent", "output_type": "blocks", "derivation": "model_panel", "tags": [],
 "args": {"kinds": {"value": ["heading", "table", "caption", "equation", "footnote", "list", "code"]}},
 "settings": {}}
```

- No args and no `place`: the test reads the whole page.
- `kinds`: the labels no block may carry, a non-empty list of distinct labels from the 11 block labels (`text`, `heading`, `page_furniture`, `list`, `caption`, `footnote`, `equation`, `code`, `table`, `form`, `figure`). The loader
  refuses `text`: text on a page is `page_near_empty`'s to judge, and to `layout_kind` a `list` or `form` block
  is text too, so a ban on text would have to say whether it bans those.

## How it reads

**The rule.** The test fails when any block of the output, anywhere and of any size, carries a label in `kinds`,
and passes otherwise. Labels are compared as written: the rule of `layout_kind` that a `list` or `form` block
passes a `text` test is not applied, so a `list` block fails a test that forbids `list` (case la-list). A block's
text and box are never read, beyond naming the block in the why. An empty block list passes on any page, blank or not (cases `la-no-blocks`, `la-none`): nothing written is nothing wrong written ([README.md](README.md#empty-output)). On a blank page (holding a `page_near_empty` test or `"blank": true`), a missing `blocks` key is also read as an empty block list (see *Without blocks* below).

**The set for blank pages** forbids `heading`, `table`, `caption`, `equation`, `footnote`, `list` and `code`,
and allows `text`, `figure`, `page_furniture` and `form`. A blank page's folio or running head is page
furniture, a stain, a stamp or a plate is a figure, and ruled lines a system reads as a form to fill in are a
form (cases la-folio, la-figure, la-form). Page furniture is allowed because a folio on a blank page is
printed: a system that marks it as furniture reads the page right.

**Without blocks.** A system that returns no `blocks` output fails every layout test with `no blocks output`,
this one included (layout_kind.md), so it scores 0 on the layout family. The exception is a blank page (its gold holds a
`page_near_empty` test or declares `"blank": true`): there a missing `blocks` output is read as no blocks, so this test
passes and a `layout_kind` test, which needs a block, fails. A page with no output at all fails every test. A page is asked for the output types
its tests read: a page with a `layout_absent` test is asked for `blocks`.

## Rules

What the test ignores:

<!-- cases:layout-absent-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | no blocks at all, on a blank page (its gold holds a `page_near_empty` test) | none of the blank-page set, on a page with a `page_near_empty` test | no blocks | pass | `la-none` |
| I | a page number as page furniture | none of the blank-page set | `page_furniture [0.4, 0.02, 0.6, 0.05] '7'` | pass | `la-folio` |
| I | a text block (`page_near_empty` reads text) | none of the blank-page set | `text [0.2, 0.4, 0.8, 0.5] 'a synthetic note'` | pass | `la-text` |
| I | a figure (a stain, a stamp, a plate) | none of the blank-page set | `figure [0, 0, 1, 1] ''` | pass | `la-figure` |
| I | ruled lines read as a form | none of the blank-page set | `form [0, 0, 1, 1] ''` | pass | `la-form` |
| I | a heading, when the test forbids only tables | no `table` | `heading [0.2, 0.4, 0.8, 0.5] 'SAMPLE HEADING'` | pass | `la-other-kinds` |
| I | no blocks at all: nothing written is nothing wrong written | none of the blank-page set | no blocks | pass | `la-no-blocks` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:layout-absent-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a heading labeled text | none of the blank-page set | `text [0.2, 0.4, 0.8, 0.5] 'SAMPLE TITLE'` | pass | `la-heading-as-text` |
| B | the text of an allowed block is not read | none of the blank-page set | `page_furniture [0.4, 0.02, 0.6, 0.05] 'An invented sentence'` | pass | `la-text-unread` |
<!-- /cases -->

What it penalizes:

<!-- cases:layout-absent-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a heading block | none of the blank-page set | `heading [0.2, 0.4, 0.8, 0.5] 'SAMPLE HEADING'` | fail: `a heading block at [0.20, 0.40, 0.80, 0.50]: 'SAMPLE HEADING'` | `la-heading` |
| P | an empty table | none of the blank-page set | `table [0.2, 0.4, 0.8, 0.5] ''` | fail: `a table block at [0.20, 0.40, 0.80, 0.50]: ''` | `la-table` |
| P | a list block (labels are compared as written: a list is not text here) | none of the blank-page set | `list [0.2, 0.4, 0.8, 0.5] '- item'` | fail | `la-list` |
| P | several forbidden blocks: the first is named | none of the blank-page set | `text [0.4, 0.02, 0.6, 0.05] '7'; caption [0.2, 0.4, 0.8, 0.5] 'Fig. 1'; equation [0.2, 0.4, 0.8, 0.5] 'x'` | fail: `a caption block at [0.20, 0.40, 0.80, 0.50]: 'Fig. 1' (and 1 more)` | `la-many` |
| P | a forbidden block however small | none of the blank-page set | `code [0.5, 0.5, 0.51, 0.51] ''` | fail | `la-tiny` |
<!-- /cases -->

## Building a test

- **Use it only where the page holds no block of the forbidden kinds**, as a person reviewing the page sees it:
  a title page or a plate carries a heading, so it is no blank page for this test. Leave out pages a model panel
  calls blank without review.
- **The label is the contract.** The test reads labels only, so author it only where every mark on the page has
  one label a system can be held to: leave out a page whose mark a reader could call a heading as well as page
  furniture (a large centered folio, a running title in capitals) or a caption as well as a figure (a stamp with
  a line of text). A faithful system that labels such a mark `heading` would fail.
- **Pair it with `page_near_empty`** for the text on the page: this test allows text blocks. The loader does not
  require the pairing, so `layout_absent` may stand alone: kinds `["table"]` on a text page is a 'no table block'
  test. An output with no block passes `layout_absent` (cases la-no-blocks, la-none): nothing written is nothing wrong
  written. Add the pairing where the page is blank by its gold.

## Blind spots

- **A forbidden block labeled as an allowed one passes** (case la-heading-as-text): the test trusts the label.
- **The text of an allowed block is not read** (case la-text-unread): an invented sentence in a text or furniture
  block is `page_near_empty`'s to fail.

## Why it fails

The why reads `a <label> block at [x0, y0, x1, y1]: <text>`, the text cut at 60 characters, then `(and <n> more)`
when more blocks are forbidden.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:layout-absent -->
| reason | rule | cases |
|---|---|---|
| `a {label} block at [{n}, {n}, {n}, {n}]: {x}` | [How it reads](#how-it-reads) | `la-heading`, `la-table`, `la-list`, `la-many`, `la-tiny` |
<!-- /why -->

## See also

[layout_kind.md](layout_kind.md), [page_near_empty.md](page_near_empty.md), [README.md](README.md#empty-output).
