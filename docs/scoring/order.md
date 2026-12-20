# `order`

<!-- summary:order-rules -->
This test asks whether one string starts earlier in the page's text than another.

**Passes:** `Alpha` before `Beta`, output `<p>Alpha</p><p>Beta</p>` (case `ord-pass`).

**Fails:** the same test, output `<p>Beta</p><p>Alpha</p>`: reversed (case `ord-reversed`).

- **Free:** letter case, leaders, a footnote mark inside a string, a word broken at a line end.
- **Costs an edit:** each string has its own `max_diffs`: two swapped letters are one edit (case `ord-transposition`), and a space inside a word costs one (case `ord-fold`).
- **Always fails:** the wrong order, two strings that overlap (case `ord-overlap`), a string only in an image description (case `ord-alt`), and a changed digit at any budget (case `ord-digit-exact`).
<!-- /summary -->

**Asks:** somewhere in the page's text, `before` starts earlier than `after`.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.order -->1,189<!-- /count -->.

## How it reads

Both strings are two claims on the chain at folded, read as `present` reads its text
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
| P | case is free; a word split by a space costs an edit (proposition: space_charged_words) | `Alpha` before `Beta` | `<p>ALPHA</p><p>Be ta</p>` | fail | `ord-fold` |
| I | a before-text that ends in a semicolon, the next block starting with a number: the page's own text (the semicolon is the same character in the number list and at the end of the text) | `Journal of Medicine 1980;` before `85: 1851-6.` | `<p>Journal of Medicine 1980;</p><p>85: 1851-6.</p>` | pass | `ord-semicolon-before-number` (M681) |
| I | and the same with a colon | `Table 1:` before `2 kg` | `<p>Table 1:</p><p>2 kg</p>` | pass | `ord-colon-before-number` (M681) |
| I | leaders | `Alpha` before `Beta` | `<p>Alpha ......</p><p>Beta</p>` | pass | `ord-leaders` |
| I | a word broken at a line end | `developers` before `Beta` | `<p>develop- ers</p><p>Beta</p>` | pass | `ord-line-hyphen` |
| B | any pair in order decides | `Alpha` before `Beta` | `<p>Beta</p><p>Alpha</p><p>Beta</p>` | pass | `ord-any-pair` |
| P | no word edge: a glued word is not cut (proposition: glue_edges) | `Alpha` before `Beta` | `AlphaBeta` | fail | `ord-glued` |
| P | the two overlap: `before` must end before `after` starts (proposition: order windows) | `Alpha Beta` before `Beta` | `Alpha Beta` | fail | `ord-overlap` |
| P | an image description has no place in the order: alt text is not page text (proposition: alt_text_out) | `Alpha` before `Beta` | `<img alt='Alpha'><p>Beta</p>` | fail | `ord-alt` |
| P | reversed | `Alpha` before `Beta` | `<p>Beta</p><p>Alpha</p>` | fail: `[order] 'Alpha' does not appear before 'Beta'` | `ord-reversed` |
| P | one string missing | `Alpha` before `Beta` | `<p>Beta</p>` | fail: `[chain] 'before' text 'Alpha' not found within 0 edits` | `ord-missing` |
| P | both start at the same place | `Alpha` before `Alpha Beta` | `Alpha Beta` | fail | `ord-same-start` |
| P | table cells in the other order | `Alpha` before `Beta` | `<table><tr><td>Beta</td><td>Alpha</td></tr></table>` | fail | `ord-table` |
| I | two letters swapped is one edit (proposition: osa) | `Alpha` before `Beta` (md 1) | `<p>Alhpa</p><p>Beta</p>` | pass | `ord-transposition` |
| I | the same with 2 edits | `Alpha` before `Beta` (md 2) | `<p>Alhpa</p><p>Beta</p>` | pass | `ord-transposition-2` |
| P | neither budget finds a word the page does not hold whole (proposition: word_edges, space_charged_words) | `aa` before `a ba` (md 1) | `<p>b b a ab ab</p>` | fail | `ord-more-edits` |
| P | with an edit to spend, a changed digit | `Total: 41` before `ZZZ` (md 1) | `<p>Total: 40</p><p>ZZZ</p>` | fail | `ord-digit-exact` |
| P | with an edit to spend, a decimal point inserted | `Total 12` before `ZZZ` (md 2) | `<p>Total 1.2</p><p>ZZZ</p>` | fail | `ord-digit-point` |
| P | a lost minus sign | `Net -5 total` before `ZZZ` (md 2) | `<p>Net 5 total</p><p>ZZZ</p>` | fail | `ord-sign-lost` |
| P | a minus sign added | `Net 5 total` before `ZZZ` (md 2) | `<p>Net -5 total</p><p>ZZZ</p>` | fail | `ord-sign-added` |
| P | a comma for the decimal point | `Rate 1.2 per` before `ZZZ` (md 1) | `<p>Rate 1,2 per</p><p>ZZZ</p>` | fail | `ord-decimal-comma` |
| P | a lost plus sign | `Dose +1.55 mg` before `ZZZ` (md 2) | `<p>Dose 1.55 mg</p><p>ZZZ</p>` | fail | `ord-plus-lost` |
| I | a letter edit beside a number | `Total: 41` before `ZZZ` (md 1) | `<p>Totel: 41</p><p>ZZZ</p>` | pass | `ord-digit-letter` |
| P | a digit continues a number | `Total: 40` before `ZZZ` | `<p>Total: 400</p><p>ZZZ</p>` | fail: `[chain] 'before' text 'Total: 40' not found within 0 edits` | `ord-digit-edge` |
| I | a footnote mark inside the phrase is free (proposition: marks_free) | `Smith and Jones` before `ZZZ` | `<p>Smith[1] and Jones</p><p>ZZZ</p>` | pass | `ord-footnote` |
| I | hyphenated compound broken at a line end | `self-aware` before `ZZZ` | `<p>self- aware</p><p>ZZZ</p>` | pass | `ord-compound` |
| I | a line-end hyphen in capitals reads as in lower case | `RE- M` before `ZZZ` | `<p>RE- M</p><p>ZZZ</p>` | pass | `ord-case-hyphen` |
<!-- /cases -->

## How it compares with `present`

It reads each string exactly as `present` does: two swapped letters are one edit (cases ord-transposition,
text-transposition), and a footnote mark the page carries is free (case ord-footnote).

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

## Why it fails

The why reads `[chain] 'before' text '..' not found within k edits` (or `'after'`; with `OPB_EXPLAIN=1`, the rules
whose removal alone would have found it in place of `[chain]`), or `[order] '..' does not appear before '..'`. A pass
that needs a copy other than the first of either string says `[copy] ordered by a copy other than the first`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:order-rules -->
| reason | rule | cases |
|---|---|---|
| `[chain] {x} text {x} not found within {n} edits` | [How it reads](#how-it-reads) | `ord-fold`, `ord-glued`, `ord-alt`, `ord-missing`, `ord-digit-exact` (+6 more) |
| `[order] {x} does not appear before {x}` | [How it reads](#how-it-reads) | `ord-overlap`, `ord-reversed`, `ord-same-start`, `ord-table`, `ord-more-edits` |
<!-- /why -->

## See also

[present-text.md](present-text.md) (the search both tests share), [chain.md](chain.md), [schema.md](schema.md).
