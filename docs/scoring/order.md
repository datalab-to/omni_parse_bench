# `order`

**Asks:** somewhere in the page's text, `before` starts earlier than `after`.

Family: text. Reads: `html`. Tests in the dataset: 1,189.

## How it reads

Both strings are two claims on the chain at Words, read as `present` reads its text
([present-text.md](present-text.md), [chain.md](chain.md)), each within its own `max_diffs` (a gold that gives both
the same value shares it). The test passes when some window of `before` ends before some window of `after` begins.
A larger budget keeps every window a smaller one found, so it never fails a page that passes with fewer edits. A
hyphen a line broke after is read kept or dropped, as in `present`: a hyphenated compound broken at a line end
passes (case ord-compound). The page
text follows the html's source order: a table reads row by row, and a two-column page is only as ordered as the
system wrote it.

## Rules

<!-- cases:order-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | in order, in two blocks | `Alpha` before `Beta` | `<p>Alpha</p><p>Beta</p>` | pass | `ord-pass` |
| P | case is free; a word split by a space costs an edit (law: space_charged_words) | `Alpha` before `Beta` | `<p>ALPHA</p><p>Be ta</p>` | fail | `ord-fold` |
| I | leaders | `Alpha` before `Beta` | `<p>Alpha ......</p><p>Beta</p>` | pass | `ord-leaders` |
| I | a word broken at a line end | `developers` before `Beta` | `<p>develop- ers</p><p>Beta</p>` | pass | `ord-line-hyphen` |
| B | any pair in order decides | `Alpha` before `Beta` | `<p>Beta</p><p>Alpha</p><p>Beta</p>` | pass | `ord-any-pair` |
| P | no word edge: a glued word is not cut (law: glue_edges) | `Alpha` before `Beta` | `AlphaBeta` | fail | `ord-glued` |
| P | the two overlap: `before` must end before `after` starts (law: order windows) | `Alpha Beta` before `Beta` | `Alpha Beta` | fail | `ord-overlap` |
| P | an image description has no place in the order: alt text is not page text (law: alt_text_out) | `Alpha` before `Beta` | `<img alt='Alpha'><p>Beta</p>` | fail | `ord-alt` |
| P | reversed | `Alpha` before `Beta` | `<p>Beta</p><p>Alpha</p>` | fail: `[order] 'Alpha' does not appear before 'Beta'` | `ord-reversed` |
| P | one string missing | `Alpha` before `Beta` | `<p>Beta</p>` | fail: `[chain] 'before' text 'Alpha' not found within 0 edits` | `ord-missing` |
| P | both start at the same place | `Alpha` before `Alpha Beta` | `Alpha Beta` | fail | `ord-same-start` |
| P | table cells in the other order | `Alpha` before `Beta` | `<table><tr><td>Beta</td><td>Alpha</td></tr></table>` | fail | `ord-table` |
| I | two letters swapped is one edit (law: osa) | `Alpha` before `Beta` (md 1) | `<p>Alhpa</p><p>Beta</p>` | pass | `ord-transposition` |
| I | the same with 2 edits | `Alpha` before `Beta` (md 2) | `<p>Alhpa</p><p>Beta</p>` | pass | `ord-transposition-2` |
| P | neither budget finds a word the page does not hold whole (law: word_edges, space_charged_words) | `aa` before `a ba` (md 1) | `<p>b b a ab ab</p>` | fail | `ord-more-edits` |
| P | with an edit to spend, a changed digit | `Total: 41` before `ZZZ` (md 1) | `<p>Total: 40</p><p>ZZZ</p>` | fail | `ord-digit-exact` |
| P | with an edit to spend, a decimal point inserted | `Total 12` before `ZZZ` (md 2) | `<p>Total 1.2</p><p>ZZZ</p>` | fail | `ord-digit-point` |
| P | a lost minus sign | `Net -5 total` before `ZZZ` (md 2) | `<p>Net 5 total</p><p>ZZZ</p>` | fail | `ord-sign-lost` |
| P | a minus sign added | `Net 5 total` before `ZZZ` (md 2) | `<p>Net -5 total</p><p>ZZZ</p>` | fail | `ord-sign-added` |
| P | a comma for the decimal point | `Rate 1.2 per` before `ZZZ` (md 1) | `<p>Rate 1,2 per</p><p>ZZZ</p>` | fail | `ord-decimal-comma` |
| P | a lost plus sign | `Dose +1.55 mg` before `ZZZ` (md 2) | `<p>Dose 1.55 mg</p><p>ZZZ</p>` | fail | `ord-plus-lost` |
| I | a letter edit beside a number | `Total: 41` before `ZZZ` (md 1) | `<p>Totel: 41</p><p>ZZZ</p>` | pass | `ord-digit-letter` |
| P | a digit continues a number | `Total: 40` before `ZZZ` | `<p>Total: 400</p><p>ZZZ</p>` | fail: `[chain] 'before' text 'Total: 40' not found within 0 edits` | `ord-digit-edge` |
| I | a footnote marker inside the phrase is free (law: marks_free) | `Smith and Jones` before `ZZZ` | `<p>Smith[1] and Jones</p><p>ZZZ</p>` | pass | `ord-footnote` |
| I | hyphenated compound broken at a line end | `self-aware` before `ZZZ` | `<p>self- aware</p><p>ZZZ</p>` | pass | `ord-compound` |
| I | a line-end hyphen in capitals reads as in lower case | `RE- M` before `ZZZ` | `<p>re- m</p><p>ZZZ</p>` | pass | `ord-case-hyphen` |
<!-- /cases -->

## How it compares with `present`

It reads each string exactly as `present` does: two swapped letters are one edit (cases ord-transposition,
text-transposition), and a footnote marker the page carries is free (case ord-footnote).

- **Numbers are exact.** As in `present`, a string with a digit keeps each of its numbers whole at any
  `max_diffs`, and a minus sign directly before a number must be written and cannot be added (the sign rule is in
  [present-text.md](present-text.md#numbers-are-exact)); the edit budget is spent on the other characters (cases
  ord-digit-exact, ord-digit-point, ord-sign-lost, ord-sign-added, ord-digit-letter). A string without a digit is
  not guarded.
- Like `present`, each string starts and ends at word edges, and a number is never cut (cases ord-digit-edge, ord-glued).

## Blind spots

- **Any pair decides.** A repeated header or a copy in a footer can supply the order (case ord-any-pair).
`before` must end before `after` begins, so a `before` that contains `after` does not pass on itself (case
ord-overlap), and an image description has no place in the text (case ord-alt).

## Failure message

The why reads `[chain] 'before' text '..' not found within k edits` (or `'after'`; with `OPB_EXPLAIN=1`, the rules
whose removal alone would have found it in place of `[chain]`), or `[order] '..' does not appear before '..'`. A pass
that needs a copy other than the first of either string says `[copy] ordered by a copy other than the first`.

## See also

[present-text.md](present-text.md) (the search both tests share), [chain.md](chain.md), [schema.md](schema.md).
