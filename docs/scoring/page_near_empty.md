# `page_near_empty`

<!-- summary:near-empty-rules -->
This test asks whether a blank page yields at most N non-space characters.

**Passes:** at most 2 characters, output `<p>12</p>`: a page number (case `ne-folio`).

**Fails:** the same test, output `<p>123</p>`: one character over the limit (case `ne-one-over`).

- **Free:** an output with no text, and a list item whose source holds only white space.
- **Costs an edit:** nothing: the test has no gold text and no edit budget.
- **Always fails:** more characters than the limit, the text of a list item (without its number), a transcribed line, and text in a table cell.
<!-- /summary -->

**Asks:** a page that holds nothing a reader would transcribe yields at most N non-space characters. It is the test for a model that invents text on a blank page.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.page_near_empty -->775<!-- /count -->.

## How it reads

The test counts every character of the text view that is not white space, without image descriptions, and passes
when the count is at most `max_chars` (0 or more, set per test). Invisible format characters (a zero-width
space, a byte-order mark, a soft hyphen) are not counted, and nor are the marks the text view writes for an element
that holds nothing: an empty `<math>`, an `<li>` whose source holds only white-space characters and a hidden input (cases ne-invisible, ne-empty-math,
ne-empty-item, ne-hidden-input). An ordered list item gets no number in the text view, so only its text counts
(case ne-item-number); the reader of `present` reads the number as a free token (law `ol_enumerators`, [present-text.md](present-text.md)), which this test does not: a list of empty numbered items is a page with no text. It has no gold text, no args and no edit budget.
It does not fold: case, punctuation and symbols all count.

## Rules

<!-- cases:near-empty-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a page with no text | at most 0 | `""` | pass | `ne-blank` |
| I | spaces and line breaks are not counted | at most 0 | `<p> </p><p>\n</p><br>` | pass | `ne-spaces` |
| I | an image description is not counted | at most 0 | `<p></p><img alt='stamp'>` | pass | `ne-alt` |
| I | a page number within the limit | at most 2 | `<p>12</p>` | pass | `ne-folio` |
| I | spaces inside the text do not count | at most 2 | `<p>1 2</p>` | pass | `ne-spacing` |
| B | an image is not read, however much it shows | at most 0 | `<img src='scan.png'>` | pass | `ne-image-only` |
| P | one character over the limit | at most 2 | `<p>123</p>` | fail: `3 non-space characters (limit 2)` | `ne-one-over` |
| I | an invisible format character (a zero-width space, a byte-order mark, a soft hyphen) | at most 0 | `<p>​﻿­</p>` | pass | `ne-invisible` |
| I | an empty math element | at most 0 | `<math></math>` | pass | `ne-empty-math` |
| I | an `<li>` whose source holds only white-space characters (an entity, a `<br>` or a comment inside it is white space too: the text view writes no number) | at most 0 | `<ol><li></li></ol>` | pass | `ne-empty-item` |
| I | an ordered item that holds only a `<br>` is white space: no number is written | at most 0 | `<ol><li><br></li></ol>` | pass | `ne-empty-item-br` |
| I | and one that holds only a comment | at most 0 | `<ol><li><!-- c --></li></ol>` | pass | `ne-empty-item-comment` |
| I | and one that holds only a no-break space entity | at most 0 | `<ol><li>&nbsp;</li></ol>` | pass | `ne-empty-item-entity` |
| I | a hidden input | at most 0 | `<input type=hidden value=v>` | pass | `ne-hidden-input` |
| P | an ordered list item is text, without its number | at most 0 | `<ol><li>x</li></ol>` | fail: `1 non-space characters (limit 0)` | `ne-item-number` |
| P | a transcribed line | at most 0 | `Total due` | fail: `8 non-space characters (limit 0)` | `ne-text` |
| P | text in a table cell | at most 0 | `<table><tr><td>5</td></tr></table>` | fail: `1 non-space characters (limit 0)` | `ne-cell` |
<!-- /cases -->

## Blind spots

- **It counts characters, not meaning.** A page number within the limit passes, and so does any other mark of the
  same size (case ne-folio). The limit is the only judgment in the test.
- **Images are not read.** A page holding only an image has no text, however much the image shows (case
  ne-image-only).
- **Image descriptions never count**, so a model cannot fail by describing a stamp (case ne-alt).

## Why it fails

The why reads `N non-space characters (limit M)`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:near-empty-rules -->
| reason | rule | cases |
|---|---|---|
| `{n} non-space characters (limit {n})` | [How it reads](#how-it-reads) | `ne-one-over`, `ne-item-number`, `ne-text`, `ne-cell` |
<!-- /why -->

## See also

[layout_absent.md](layout_absent.md), [README.md](README.md#empty-output).
