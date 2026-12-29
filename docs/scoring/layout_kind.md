# `layout_kind`

<!-- summary:layout-rules -->
This test asks whether the layout block that covers a line's place has the stated label.

**Passes:** label `text`, output a `text` block on the line (case `lay-match`).

**Fails:** the same test, output a `caption` block there (case `lay-wrong-label`).

- **Free:** the block's own text, which is not read (case `lay-text-unread`).
- **Costs an edit:** nothing: a label is compared whole.
- **Always fails:** another label, a block covering less than half the place, and no blocks.
<!-- /summary -->

**Asks:** the layout block that holds this line's place has this label. The dataset's labels are `text`, `table` and `heading`; the code accepts 11: `text`, `heading`, `page_furniture`, `list`, `caption`, `footnote`, `equation`, `code`, `table`, `form` and `figure`.

Family: layout. Reads: `blocks`. Tests in the dataset: <!-- count:type.layout_kind -->6,189<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [The holder of a place does not depend on block order](laws.md#the-holder-of-a-place-does-not-depend-on-block-order); [A looser kind never loses a layout pass, and blocks elsewhere never move the holder](laws.md#a-looser-kind-never-loses-a-layout-pass-and-blocks-elsewhere-never-move-the-holder); [Layout absence is the dual of presence and reads no text](laws.md#layout-absence-is-the-dual-of-presence-and-reads-no-text).

## How it reads

A system's `blocks` are boxes with a label (`[x0, y0, x1, y1]`, fractions of the page, origin top left). The test
has a *place*: one box per printed line. A block **covers** the place when it overlaps at least half of the
place's area. The **holders** are the smallest covering blocks (areas that differ
within a relative 1e-9 of each other, which covers float rounding, are equal, and every one of the tied blocks is a holder). The test passes when every holder has the gold label; for `text`,
a `list` or `form` block passes too. The line's text is never compared.

## Rules

In every case the place is `[0.2, 0.2, 0.6, 0.25]`, and the gold column holds the expected label.

<!-- cases:layout-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a block on the line, right label | `text` | `text [0.2, 0.2, 0.6, 0.25]` | pass | `lay-match` |
| I | a list or form block passes a text test | `text` | `list [0.2, 0.2, 0.6, 0.25]` | pass | `lay-list-is-text` |
| I | the smallest block that covers half wins | `heading` | `text [0, 0, 1, 1]; heading [0.2, 0.2, 0.6, 0.25]` | pass | `lay-smallest` |
| I | a block covering half the place | `text` | `text [0.4, 0.2, 0.6, 0.25]; heading [0.2, 0.2, 0.3, 0.25]` | pass | `lay-half` |
| B | one block over the whole page | `table` | `table [0, 0, 1, 1]` | pass | `lay-page-block` |
| B | the block's text is not read | `text` | `text [0.2, 0.2, 0.6, 0.25]` | pass | `lay-text-unread` |
| P | equal areas: every tied block must carry the label | `heading` | `heading [0.2, 0.2, 0.6, 0.25]; text [0.2, 0.2, 0.6, 0.25]` | fail | `lay-tie` |
| P | equal areas: the order the blocks are listed in changes nothing | `heading` | `text [0.2, 0.2, 0.6, 0.25]; heading [0.2, 0.2, 0.6, 0.25]` | fail | `lay-tie-order` |
| B | equal areas, one label: the place is held | `heading` | `heading [0.2, 0.2, 0.6, 0.25]; heading [0.2, 0.2, 0.6, 0.25]` | pass | `lay-tie-same` |
| P | equal areas, other shapes: every tied block must carry the label | `heading` | `heading [0.2, 0.15, 0.4, 0.25]; text [0.2, 0.2, 0.6, 0.25]` | fail | `lay-tie-shapes` |
| P | another label | `text` | `caption [0.2, 0.2, 0.6, 0.25]` | fail: `its block is labeled 'caption', not 'text': ''` | `lay-wrong-label` |
| P | a list block for a heading | `heading` | `list [0.2, 0.2, 0.6, 0.25]` | fail | `lay-heading-list` |
| P | a smaller block with another label inside | `text` | `text [0, 0, 1, 1]; heading [0.2, 0.2, 0.6, 0.25]` | fail | `lay-small-wrong` |
| P | a block covering 40% of the place | `text` | `text [0.2, 0.2, 0.36, 0.25]` | fail: `no block covers 50% of its place` | `lay-too-little` |
| P | no blocks | `text` | no blocks | fail: `no block covers 50% of its place` | `lay-none` |
<!-- /cases -->

## Blind spots

- **One big block passes by default.** A page-sized block labeled `table` passes every `table` test on the page
  (case lay-page-block); smaller blocks inside it take over.
- **The text is not read.** A block with the right box and label passes whatever its text (case lay-text-unread).
- **How the page is cut does not matter, only who holds the line.** A block split into one block a line, or
  adjacent blocks of one label merged into one, keeps every verdict, unless a block of another label has an
  area between the smallest block's and the union's (that block then holds the line); a block that covers less
  than half of a line, a larger holder, or any text in a block changes nothing, while a smaller covering block
  of another label inside the holder fails the test. No case: the relations state it
  over generated pages, not as a fixture.
- **Ties go to list order.** Two blocks of equal area: the first listed is the holder, whatever their shapes
  (cases lay-tie, lay-tie-shapes).
- **Labels are the provider's mapping.** [providers.md](../providers.md) maps each provider's block types to
  these labels; the test cannot tell a wrong mapping from a wrong detection. No case: the mapping lies outside the scored output, so no output shows it.

## Why it fails

A system that returns no `blocks` fails every layout test with `no blocks output`; an empty list fails each with
`no block covers 50% of its place`. A system that can't produce `blocks` at all is graded with
`outputs: [html]`, and its layout tests are unsupported instead ([the headline](README.md)).

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:layout-rules -->
| reason | rule | cases |
|---|---|---|
| `its block is labeled {x}, not {x}: {x}` | [How it reads](#how-it-reads) | `lay-tie`, `lay-tie-order`, `lay-tie-shapes`, `lay-wrong-label`, `lay-heading-list` (+1 more) |
| `no block covers {n}% of its place` | [How it reads](#how-it-reads) | `lay-too-little`, `lay-none` |
<!-- /why -->

## See also

[layout_absent.md](layout_absent.md), [providers.md](../providers.md).
