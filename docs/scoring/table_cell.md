# `table_cell`

<!-- summary:cell -->
This test asks whether some table has a cell that reads like the gold cell, with the stated neighbors, headings, section and row groups.

**Passes:** `1,240` with right heading `Total`, output `<table><tr><td>1,240</td><th>Total</th></tr></table>` (case `cell-right-heading`).

**Fails:** the same test, output with `Sum` as the heading: a wrong right heading (case `cell-right-heading-wrong`).

- **Free:** bold tags, one line of a cell made with `<br>`, a math span read as it renders, a footnote marker, and a later table that holds the cell.
- **Costs an edit:** a letter edit within `max_diffs` (case `cell-letter-with-number`); the arg shares one budget with the relations.
- **Always fails:** a changed character in a number (case `cell-changed`), a wrong neighbor or heading, and extra text in the cell.
<!-- /summary -->

**Asks:** some table in the output has a cell that reads like the gold cell, and that cell has the stated
neighbors (`up`, `down`, `left`, `right`), heading cells (`top_heading`, `left_heading`, `right_heading`), column headings
(`headings`), section and row groups.

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.table_cell -->5,386<!-- /count -->.

## How it reads

The test reads tables from the markup (`<table>`, `rowspan`, `colspan`, `<th>`), not from how the page looks:
aligned text or pipes in a paragraph are not a table. It compares whole cells on the normalizer chain at Words,
within `max_diffs` edits ([chain.md](chain.md)), with the chain's shared laws: quantities, units, exponents and signs,
the space charge, and a hyphen a line broke after read by the wrap law, as in `present` (case cell-compound). A cell
may match by one of its lines (lines are made by `<br>` and by the block elements `<li>`, `<p>` and `<div>`), and so may a
neighbor; a heading is read whole. A math span in a cell (`$..$`, `$$..$$`) is read as it renders, as the text view writes
it (`$Y = 0.26x + 84.30$` is `Y = 0.26x + 84.30`; in math the blanks between digits do not render, so `$9 0 . 8$` is `90.8`);
a different digit still fails, and outside math a blank between digits is read as the chain reads it (cases cell-math-quantity,
cell-math-spaced-digits, cell-math-digit, cell-list-line, cell-paragraphs, cell-div-line). A
footnote letter or symbol written as the cell's last superscript (`1,240<sup>a</sup>`), or a bracketed marker
(`1,240 [1]`), is not content, as in `present` (cases cell-sup, cell-bracket). The test passes when one matching cell satisfies every stated role.

The cell (`cell`) is content: it keeps every rule above. Every relation text is a locator, which finds the cell and
is not scored as content: `headings`, `section`, `row_groups`, `top_heading`, `left_heading`, `right_heading` and the
neighbors `up`, `down`, `left`, `right`. A blank the gold has and the page lacks, or the reverse, costs nothing in a
locator (`Sample size b` over a header written `Sample sizeb`, `10 y` over `10y`, `Stage 1 Pre-Op` over `Stage 1Pre-Op`),
except between two digits (`10 20` is not `1020`).
A raised digit the page sets after a relation text is the gold's plain digit there, glued to its word or after a blank
(`Alleles (bp) 1` over `Alleles (bp)<sup>1</sup>`, `Bi et al. 16` over `Bi et al.<sup>16</sup>`; case
cell-locator-raised-digit); another digit fails (case cell-locator-raised-other-digit), and a gold without the mark is
free of it. A run of three or more dots, or `…`, with or without blanks between, ending the page's text is layout, as
a leader run is a word edge in `present`: `Hettinger` over `Hettinger...` (case cell-locator-leader); one or two dots
cost an edit (case cell-locator-two-dots).
A run of three or more dots, or `…`, between two words of a cell or of a relation text is the blank the gold writes there, as in `present` (case cell-interior-leader).
Letters, digits, signs, units and marks keep their costs within `max_diffs`, and `{"empty": true}` and
`{"end": true}` are unchanged (cases cell-locator-blanks, cell-locator-letter, cell-locator-digit-gap,
cell-locator-digit-letter, cell-pivot-blank).

- `up`, `down`, `left`, `right`: the neighboring cell, or one of its lines (`5<br>50` is `5` and `50`, not
  `5 50`; case cell-neighbour-line). Beside the cell (`left`, `right`): any line of the neighbor when the cell
  matched whole or is one line; when it matched by line i of several, the neighbor's line i if it has as many
  lines (`A<br>B` beside `5<br>50`: `A` with `5`, `B` with `50`, not `A` with `50`; case
  cell-neighbour-line-aligned); a neighbor of another length is matched by its first line for the cell's first
  line, and by nothing but the whole neighbor for a later line. Above or below (`up`, `down`): the lines that
  touch, the first line of a neighbor below and the last line of one above, against the cell's last line
  (below) or first line (above) when the cell matched by one of several (cases cell-neighbour-line-touching,
  cell-neighbour-line-two-away). Blank lines are left out before counting. This catches a name set beside
  another row's value, not a merged row: `A` beside `5` passes there, as the merged cell keeps each name with
  its value; a one-line neighbor is read whole, so `A<br>B` beside `5` passes both `A` and `B` with `5`. An empty neighbor stands for the value written over it
  (above, for `left` and `right`; to the left, for `up` and `down`). Instead of a text, one of these four may
  be `{"empty": true}` or `{"end": true}`, which catch invented table content (see "Empty cells and the end of a
  table").
- `top_heading`, `left_heading`, `right_heading`: a heading cell (`<th>` or in `<thead>`) reached walking up, left or
  right; when the walk meets none, the cell at the end of the walk (the first cell of the row for `left_heading`,
  the last for `right_heading`). The walk stays in the columns of the cell for `top_heading` and in its rows for
  `left_heading` and `right_heading`, past a cell that spans rows (case cell-heading-own-row). A cell is never its
  own heading: the last cell of a row has no `right_heading` (case cell-edge-self), and a `<th>` with no other
  heading on its walk reads the cell at the edge (case cell-heading-self).
- `left`, `right`, `left_heading` and `right_heading` follow the order of the cells in the html, not their place on
  the page, and `dir="rtl"` is not read. A right-to-left row written in reading order has its first cell at the
  right edge, so its `left_heading` is the label at the right edge (cases cell-rtl-reading-order, cell-dir-rtl).
- `headings`: these texts, in order, among the cells above the cell's column (any cell, `<td>` too). A merged
  heading, a repeated one, or one written once beside empty cells all count.
  A cell that spans several columns and matches by one line of several (not by its whole text) has its lines
  placed by position when it has exactly as many lines as columns (line i under column i); with any other number
  of lines each line is under the headings that cover the whole span only, never under one spanned column (cases
  cell-span-lines-per-column, cell-span-lines-whole-span, cell-span-lines-other-column, cell-span-lines-too-many).
- `section`: the nearest section row above (a row of one label; one written in every cell counts when the gold names it, a row repeating another value is data), a row-spanning cell to the left, or the first
  cell of the row.
- `row_groups`: these texts, in order, among the cells to the left in the cell's rows.

Every arg of a test shares one `max_diffs`. A cell matches by the edit budget alone, as `present` does:
`Rent` matches `Rents!` with two edits and not with one. An inserted character costs a whole edit, so `ab` with
one edit does not match `abcd` (cases cell-insertions, cell-short).

## Rules

The fixtures the cases use:

<!-- cases:table-a -->
```html
<table><thead><tr><th>Year</th><th>Total</th></tr></thead>
<tr><td>2024</td><td>1,240</td></tr><tr><td>2025</td><td>1,300</td></tr></table>
```
<!-- /cases -->

<!-- cases:table-b -->
```html
<table><tr><th colspan=2>Group</th></tr><tr><th>A</th><th>B</th></tr>
<tr><td>5</td><td>6</td></tr></table>
```
<!-- /cases -->

<!-- cases:table-c -->
```html
<table><tr><th>A</th><th>B</th></tr><tr><td colspan=2>Cohort 1</td></tr>
<tr><td rowspan=2>Male</td><td>5</td></tr><tr><td>6</td></tr></table>
```
<!-- /cases -->

`A[x → y]` is table A with `x` replaced by `y`.

What the test ignores:

<!-- cases:cell-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | the cell as printed | `1,240` | A | pass | `cell-match` |
| I | letter case | `TOTAL` | A | pass | `cell-case` |
| I | bold tags | `1,240` | A[`1,240` → `<b>1,240</b>`] | pass | `cell-bold` |
| I | an image description beside the text | `1,240` | A[`1,240` → `1,240<img alt='icon'>`] | pass | `cell-alt-beside` |
| I | one line of a cell (`<br>`) | `2024-01` | `<table><tr><td>2024-01<br>2024-02</td></tr></table>` | pass | `cell-line` |
| I | one line of a cell made of `<p>` | `2024-01` | `<table><tr><td><p>2024-01</p><p>2024-02</p></td></tr></table>` | pass | `cell-paragraphs` |
| I | one line of a cell made of `<li>` | `Medical assistant (7)` | `<table><tr><td><ul><li>Medical assistant (7)</li><li>Medical technician (1)</li></ul></td></tr></table>` | pass | `cell-list-line` |
| I | one line of a cell made of `<div>` | `Medical technician (1)` | `<table><tr><td><div>Medical assistant (7)</div><div>Medical technician (1)</div></td></tr></table>` | pass | `cell-div-line` |
| I | a math span is read as it renders | `Y = 0.26x + 84.30` | `<table><tr><td>$Y = 0.26x + 84.30$</td></tr></table>` | pass | `cell-math-quantity` |
| I | in math the blanks between digits do not render | `90.8 ± 2.0 (86.3–93.7)` | `<table><tr><td>$$9 0 . 8 \pm 2 . 0 \left( 8 6 . 3 - 9 3 . 7 \right)$$</td></tr></table>` | pass | `cell-math-spaced-digits` |
| I | a later table holds it | `1,240` | a one-cell table, then A | pass | `cell-second-table` |
| I | a word broken at a line end | `developers` | `<table><tr><td>develop- ers</td></tr></table>` | pass | `cell-line-hyphen` |
| I | the cell above | `1,300`, up `1,240` | A | pass | `cell-up` |
| I | the cell to the left | `1,240`, left `2024` | A | pass | `cell-left` |
| I | the heading cell at the end of the row | `1,240`, right_heading `Total` | `<table><tr><td>1,240</td><th>Total</th></tr></table>` | pass | `cell-right-heading` |
| I | no heading cell: the last cell of the row | `1,240`, right_heading `3` | `<table><tr><td>1,240</td><td>3</td></tr></table>` | pass | `cell-right-heading-last` |
| I | a right-to-left row written in reading order: its first cell is at the right edge | `1,240`, left_heading `المجموع` | `<table><tr><th>المجموع</th><td>1,240</td><td>٣</td></tr></table>` | pass | `cell-rtl-reading-order` |
| I | the heading over the column | `1,240`, top_heading `Total` | A | pass | `cell-top-heading` |
| I | any heading cell above, not only the nearest | `5`, top_heading `Outer` | `<table><tr><th>Outer</th></tr><tr><th>Inner</th></tr><tr><td>5</td></tr></table>` | pass | `cell-top-heading-outer` |
| I | a merged heading over the column | `5`, headings `Group` > `A` | B | pass | `cell-headings-merged` |
| I | a heading written once beside an empty cell | `6`, headings `Group` > `B` | B[`<th colspan=2>Group</th>` → `<th>Group</th><th></th>`] | pass | `cell-headings-beside` |
| I | a cell of k lines spanning k columns has line i under column i | `1`, headings `Analysis` > `df` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | pass | `cell-span-lines-per-column` |
| I | a line of a spanning cell is under the heading that covers the whole span | `13.9`, headings `Analysis` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | pass | `cell-span-lines-whole-span` |
| P | a line of a spanning cell under another column than its own | `13.9`, headings `Analysis` > `df` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | fail | `cell-span-lines-other-column` |
| P | a spanning cell with more lines than columns is under no single column | `13.9`, headings `Analysis` > `P-value` | `<table><tr><th></th><th>Male</th><th colspan="3">Analysis</th></tr><tr><th></th><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="4">13.9<br>1<br>&lt; 0.001</td></tr></table>` | fail | `cell-span-lines-too-many` |
| I | blanks of a relation text dropped: a heading, section, row group or neighbor only locates the cell | `5`, headings `Sample size b` | `<table><tr><td>Sample sizeb</td></tr><tr><td>5</td></tr></table>` | pass | `cell-locator-blanks` |
| I | blanks of a relation text added | `5`, up `Sample sizeb` | `<table><tr><td>Sample size b</td></tr><tr><td>5</td></tr></table>` | pass | `cell-locator-blanks-added` |
| I | a raised digit glued to a heading word is the gold's digit there | `5`, headings `Alleles (bp) 1` | `<table><tr><th>Alleles (bp)<sup>1</sup></th></tr><tr><td>5</td></tr></table>` | pass | `cell-locator-raised-digit` |
| I | a leader run of three dots ending a relation text is layout | `5`, left_heading `Hettinger` | `<table><tr><td>Hettinger...</td><td>5</td></tr></table>` | pass | `cell-locator-leader` |
| I | a leader run between two words of a cell is the gold's blank | `Line Regulation` | `<table><tr><td>Line ..... Regulation</td></tr></table>` | pass | `cell-interior-leader` |
| I | the section row above | `6`, section `Cohort 1` | C | pass | `cell-section` |
| I | a data row that repeats a value does not hide the section above it | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td colspan=2>Cohort 1</td></tr><tr><td>Yes</td><td>Yes</td>`] | pass | `cell-section-then-data` |
| I | a letter edit beside a number | `Total 1,240` (md 1) | `<table><tr><td>Totel 1,240</td></tr></table>` | pass | `cell-letter-with-number` |
| I | a section label written in each cell of its row, not merged | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td>Cohort 1</td><td>Cohort 1</td>`] | pass | `cell-section-repeated` |
| I | a row-spanning cell to the left | `6`, row groups `Male` | C | pass | `cell-row-group` |
| I | a footnote marker in the cell is free (law: marks_free) | `1,240` | A[`1,240` → `1,240<sup>a</sup>`] | pass | `cell-sup` |
| I | a bracketed footnote marker is free (law: marks_free) | `1,240` | A[`1,240` → `1,240 [1]`] | pass | `cell-bracket` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:cell-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | `dir=rtl` changes nothing: roles follow the html's order | `5`, left_heading `A` | `<table dir='rtl'><tr><th>A</th><td>5</td></tr></table>` | pass | `cell-dir-rtl` |
| B | a gold with no relations: any cell of any table | `2024` | A | pass | `cell-any-table` |
| B | a test naming the repeated value reads its row as the section: `Yes` passes | `6`, section `Yes` | C[`<td colspan=2>Cohort 1</td>` → `<td>Yes</td><td>Yes</td>`] | pass | `cell-section-repeated-value` |
| B | `headings` read any cell above, `<td>` too | `1,240`, headings `Total` | `<table><tr><td>Year</td><td>Total</td></tr><tr><td>2024</td><td>1,240</td></tr></table>` | pass | `cell-headings-td` |
<!-- /cases -->

What it penalizes:

<!-- cases:cell-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a changed character | `1,240` | A[`1,240` → `1,24`] | fail: `no cell matching '1,240' in any table` | `cell-changed` |
| P | a dropped thousands separator | `1,240` | A[`1,240` → `1240`] | fail | `cell-format` |
| P | extra text in the cell | `1,240` | `<table><tr><td>1,240 (3.2)</td></tr></table>` | fail | `cell-extra-text` |
| P | an extra decimal | `5` | `<table><tr><td>5.0</td></tr></table>` | fail | `cell-extra-decimal` |
| P | markdown stars printed in html | `1,240` | A[`1,240` → `**1,240**`] | fail | `cell-stars` |
| P | a different digit in a math span | `90.8` | `<table><tr><td>$9 1 . 8$</td></tr></table>` | fail | `cell-math-digit` |
| P | a text that is none of the list's lines | `Medical (7)` | `<table><tr><td><ul><li>Medical assistant (7)</li><li>Medical technician (1)</li></ul></td></tr></table>` | fail | `cell-list-line-other` |
| P | a wrong right heading | `1,240`, right_heading `Total` | `<table><tr><td>1,240</td><th>Sum</th></tr></table>` | fail: `cells matching '1,240' found, but: right_heading 'sum' doesn't match 'total' (0.00)` | `cell-right-heading-wrong` |
| P | a right-to-left row copied in page order | `1,240`, left_heading `المجموع` | `<table><tr><td>٣</td><td>1,240</td><th>المجموع</th></tr></table>` | fail: `cells matching '1,240' found, but: left_heading '٣' doesn't match 'المجموع' (0.00)` | `cell-rtl-page-order` |
| I | a heading cell with no other heading on its walk reads the cell at the edge | `Male`, right_heading `5` | `<table><tr><th>Male</th><td>5</td></tr></table>` | pass | `cell-heading-self` |
| P | the last cell of a row is not its own right heading | `5`, right_heading `5` | `<table><tr><td>a</td><td>5</td></tr></table>` | fail: `cells matching '5' found, but: no right_heading cell` | `cell-edge-self` |
| I | a walk stays in the rows of its cell, past a cell that spans rows | `5`, right_heading `z` | `<table><tr><td>a</td><td rowspan=2>m</td><th>H</th></tr><tr><td>5</td><td>z</td></tr></table>` | pass | `cell-heading-own-row` |
| P | a heading in another row is not the cell's heading | `5`, right_heading `H` | `<table><tr><td>a</td><td rowspan=2>m</td><th>H</th></tr><tr><td>5</td><td>z</td></tr></table>` | fail: `cells matching '5' found, but: right_heading 'z' doesn't match 'h' (0.00)` | `cell-heading-other-row` |
| I | a neighbor matches by one of its lines (`<br>`) | `1.8`, up `50` | `<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>` | pass | `cell-neighbour-line` |
| P | a neighbor whose line break is lost | `1.8`, up `50` | `<table><tr><td>5 50</td></tr><tr><td>1.8</td></tr></table>` | fail: `cells matching '1.8' found, but: up '5 50' doesn't match '50' (0.67)` | `cell-neighbour-line-lost` |
| I | a multi-line cell reads the neighbor's line beside it | `A`, right `5` | `<table><tr><td>A<br>B</td><td>5<br>50</td></tr></table>` | pass | `cell-neighbour-line-aligned` |
| P | a multi-line cell's line beside another line of its neighbor | `A`, right `50` | `<table><tr><td>A<br>B</td><td>5<br>50</td></tr></table>` | fail | `cell-neighbour-line-misaligned` |
| I | a multi-line cell's last line reads the first line below it | `B`, down `5` | `<table><tr><td>A<br>B</td></tr><tr><td>5<br>50</td></tr></table>` | pass | `cell-neighbour-line-touching` |
| P | a single line two lines away from the cell | `1.8`, up `5` | `<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>` | fail | `cell-neighbour-line-two-away` |
| P | a neighbor's line has other numbers | `1.8`, up `5` | `<table><tr><td>50<br>500</td></tr><tr><td>1.8</td></tr></table>` | fail | `cell-neighbour-line-number` |
| P | a wrong neighbor | `1,300`, up `9` | A | fail: `cells matching '1,300' found, but: up '1,240' doesn't match '9' (0.00)` | `cell-up-wrong` |
| P | a wrong heading | `1,240`, top_heading `Year` | A | fail: `cells matching '1,240' found, but: top_heading 'total' doesn't match 'year' (0.22)` | `cell-top-heading-wrong` |
| P | headings in the wrong order | `5`, headings `A` > `Group` | B | fail: `cells matching '5' found, but: not under the headings 'A > Group'` | `cell-headings-swapped` |
| P | with an edit to spend, a changed digit | `1,240` (md 1) | A[`1,240` → `1,241`] | fail | `cell-digit` |
| P | digits transposed | `1,240` (md 2) | A[`1,240` → `1,420`] | fail | `cell-digit-moved` |
| P | a changed digit in a neighbor | `1,300` (md 1), up `1,240` | A[`1,240` → `1,241`] | fail: `cells matching '1,300' found, but: up '1,241' has other numbers than '1,240'` | `cell-digit-neighbor` |
| P | a lost minus sign | `-4.8` (md 1) | `<table><tr><td>4.8</td></tr></table>` | fail | `cell-sign-lost` |
| P | a minus sign added | `4.8` (md 1) | `<table><tr><td>-4.8</td></tr></table>` | fail | `cell-sign-added` |
| B | brackets round a number are no sign: a budget pays for the pair | `(1,234)` (md 2) | `<table><tr><td>1,234</td></tr></table>` | pass | `cell-accounting-brackets` |
| P | a sign before a currency symbol is kept | `-$5` (md 1) | `<table><tr><td>$5</td></tr></table>` | fail | `cell-currency-sign` |
| P | a comma for the decimal point | `1.2` (md 1) | `<table><tr><td>1,2</td></tr></table>` | fail | `cell-decimal-comma` |
| P | a lost plus sign | `+1.55` (md 1) | `<table><tr><td>1.55</td></tr></table>` | fail | `cell-plus-lost` |
| P | a wrong section | `6`, section `Cohort 2` | C | fail: `cells matching '6' found, but: not in the section 'Cohort 2' (nearest above: 'Cohort 1')` | `cell-section-wrong` |
| P | a row that repeats a value is data for a test naming another section | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td>Yes</td><td>Yes</td>`] | fail: `cells matching '6' found, but: not in the section 'Cohort 1' (nearest above: 'none')` | `cell-section-data-row` |
| P | a wrong row group | `6`, row groups `Female` | C | fail: `cells matching '6' found, but: not in the row groups 'Female'` | `cell-row-group-wrong` |
| P | pipes in a paragraph are not a table | `1,240` | `<p>\| 2024 \| 1,240 \|</p>` | fail: `no tables found` | `cell-no-table` |
| I | hyphenated compound broken at a line end | `self-aware` | `<table><tr><td>self- aware</td></tr></table>` | pass | `cell-compound` |
| P | an image alone is an empty cell: alt text is not page text (law: alt_text_out) | `chart` | A[`1,240` → `<img alt='chart'>`] | fail | `cell-alt-only` |
| P | each extra character costs a whole edit (law: N1) | `abcdefghij` (md 1) | `<table><tr><td>abcdefghijkl</td></tr></table>` | fail | `cell-insertions` |
| P | a short gold: two extra characters are two edits (law: N1) | `ab` (md 1) | `<table><tr><td>abcd</td></tr></table>` | fail | `cell-short` |
| P | a relation text with a changed letter: only blanks are free | `5`, headings `P value` | `<table><tr><td>R value</td></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings 'P value'` | `cell-locator-letter` |
| P | a raised digit that is another digit than the gold's heading digit fails | `5`, headings `Alleles (bp) 1` | `<table><tr><th>Alleles (bp)<sup>2</sup></th></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings 'Alleles (bp) 1'` | `cell-locator-raised-other-digit` |
| P | two dots ending a relation text still cost an edit | `5`, left_heading `Hettinger` | `<table><tr><td>Hettinger..</td><td>5</td></tr></table>` | fail: `cells matching '5' found, but: left_heading 'hettinger..' doesn't match 'hettinger' (0.90)` | `cell-locator-two-dots` |
| P | a blank between two digits of a relation text stays exact (law: digit_runs) | `5`, headings `10 20` | `<table><tr><td>1020</td></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings '10 20'` | `cell-locator-digit-gap` |
| I | a blank between a number and its letters of a relation text is free too: `10 y` is `10y` | `5`, headings `Stage 1 Pre-Op` | `<table><tr><td>Stage 1Pre-Op</td></tr><tr><td>5</td></tr></table>` | pass | `cell-locator-digit-letter` |
| I | a blank between a number and its letters added to a relation text | `5`, up `10y` | `<table><tr><td>10 y</td></tr><tr><td>5</td></tr></table>` | pass | `cell-locator-digit-letter-added` |
| P | the cell itself keeps its blanks: only relation texts are free | `Sample size b` | `<table><tr><td>Sample sizeb</td></tr></table>` | fail | `cell-pivot-blank` |
| P | a space dropped after a comma between two numbers: the comma splits them (law: digit_runs) | `1, 1` | `<table><tr><td>1,1</td></tr></table>` | fail | `cell-spacing` |
| I | a space dropped after a colon between two numbers is free, as after a `;` (law: N3) | `1: 1` | `<table><tr><td>1:1</td></tr></table>` | pass | `cell-colon-spacing` |
<!-- /cases -->

## Empty cells and the end of a table

A text arg cannot say that a cell is blank, nor that a table stops: an empty neighbor reads as the value over or
beside it, so a copy of that value passes. Two args say it, on `up`, `down`, `left` and `right` only
(refused elsewhere):

- `{"empty": true}`: every slot touching that side of the cell is blank, read raw with no stand-in. A cell is
  blank when its folded text is empty (spaces, `&nbsp;`, `<br>`, invisible characters, leaders such as `...`);
  a short row's missing trailing cell is blank too. An image-only cell is not, with an alt text or without (cases cell-empty-image, cell-end-image). A cell that spans rows is checked
  at each row (`left`, `right`) or column (`up`, `down`) it covers. The edge of the table is not a blank cell:
  the why is `no right cell`. A `colspan` that covers the slot fails.
- `{"end": true}`: no cell in any row below (`down`), column to the right (`right`), row above (`up`) or column
  to the left (`left`) of the cell has text. Empty rows and columns pass: they invent nothing. The why names the
  first row or column that holds text (`down: row 3 holds '9', '8'`). A table written right after the anchor's table (nothing visible between them: white space, a comment, `<script>`, `<style>`, `<template>` and what is in them (a table there is no anchor of a shape guard either), an empty
  element, or wrapper `<div>`s do not count) that goes on from it counts too: below, one with as many columns and no
  column heading (a first row of `<th>` headings, perhaps after a blank corner cell; a body row led by a row header, `<th scope=row>` or a `<th>` beside data, is not one); to the right, one with as many rows and no heading. For `up` and `left` it is the table written right
  before. A table with a heading of its own, another width, text before it, or a second full anchor candidate (a cell that matches `cell` and holds the test's relations: a copy, judged as the
  anchor's table is; with no relations any cell of that text is one) is another table (cases cell-end-next-table, cell-end-wrapped, cell-end-other-header,
  cell-end-text-between, cell-end-twice). A second table that prints the header again is not told from an
  independent table of the same shape, so its rows are not read (case cell-end-repeated-header).

**Every cell that matches.** With `empty` or `end`, every cell that matches `cell` and holds the test's other relations,
headings, section and row groups, in every table, must have the shape, and must hold nothing but `cell`: a second line in
its cell (`100<br>200`) fails. A table written twice with a value in one copy, or the anchor text in a second cell with
a value beside it, fails (cases cell-empty-twice, cell-empty-second-line). The price: a gold uses an anchor that is
unique on the page, or adds a relation that tells the cell from its twin (`left`, `top_heading`); a faithful output that
repeats the anchor with something beside it in another cell fails.

They check structure the page prints, so a gold should use them only where the page shows it: a body cell
printed empty; the last row or column of a table with nothing printed below it. Not in a header or section row:
a heading beside empty cells is written either as a merged cell or as a label with empty cells, and `empty` tells
the two apart (cases cell-empty-header, cell-empty-header-flat). Roles combine with every other arg. A text arg
keeps the stand-in, so no existing test changes.

Fixture T, used by the cases below:

<!-- cases:table-t -->
```html
<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td>100</td><td></td></tr><tr><td>Fuel</td><td>70</td><td>80</td></tr></table>
```
<!-- /cases -->

<!-- cases:cell-empty-end -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | an empty cell beside the anchor | `100`, right `empty` | T | pass | `cell-empty-blank` |
| I | a blank cell: spaces | `100`, right `empty` | T[`<td></td>` → `<td> </td>`] | pass | `cell-empty-space` |
| I | a blank cell: `&nbsp;` | `100`, right `empty` | T[`<td></td>` → `<td>&nbsp;</td>`] | pass | `cell-empty-nbsp` |
| I | a blank cell: `<br>` | `100`, right `empty` | T[`<td></td>` → `<td><br></td>`] | pass | `cell-empty-br` |
| I | a trailing cell left out of a short row | `100`, right `empty` | T[`<td></td>` → ``] | pass | `cell-empty-dropped` |
| P | a copy of the value beside it (a text arg would read the stand-in) | `100`, right `empty` | T[`<td></td>` → `<td>100</td>`] | fail: `cells matching '100' found, but: right '100' isn't empty; no right cell` | `cell-empty-copy` |
| P | an invented value | `100`, right `empty` | T[`<td></td>` → `<td>200</td>`] | fail: `cells matching '100' found, but: right '200' isn't empty` | `cell-empty-invented` |
| P | cells shifted: the value moved to the last column | `100`, right `empty` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td></td><td>100</td></tr><tr><td>Fuel</td><td>70</td><td>80</td></tr></table>` | fail: `cells matching '100' found, but: no right cell` | `cell-empty-shifted` |
| P | an image with no alt text is not blank | `100`, right `empty` | T[`<td></td>` → `<td><img src='a.png'></td>`] | fail: `cells matching '100' found, but: right 'an image' isn't empty` | `cell-empty-image` |
| P | an image in a row below is not blank | `70`, down `end` | T + a row holding `<img alt=''>` | fail: `cells matching '70' found, but: down: row 4 holds 'an image'` | `cell-end-image` |
| I | the mirror: an empty cell to the left | `100`, left `empty` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td></td><td>100</td></tr></table>` | pass | `cell-empty-left` |
| P | the mirror, filled with a copy | `100`, left `empty` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td>100</td><td>100</td></tr></table>` | fail: `cells matching '100' found, but: left 'rent' isn't empty; left '100' isn't empty` | `cell-empty-left-copy` |
| P | a colspan swallows the empty slot | `100`, right `empty` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td colspan=2>100</td></tr></table>` | fail: `cells matching '100' found, but: no right cell` | `cell-empty-colspan` |
| P | no cell at the table's edge | `80`, right `empty` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td>100</td><td></td></tr><tr><td>Fuel</td><td>70</td><td>80</td></tr></table>` | fail: `cells matching '80' found, but: no right cell` | `cell-empty-edge` |
| P | a merged heading is not a heading beside empty cells | `Group`, right `empty` | `<table><tr><th colspan=2>Group</th></tr><tr><td>5</td><td>6</td></tr></table>` | fail: `cells matching 'Group' found, but: no right cell` | `cell-empty-header` |
| I | a heading beside an empty cell | `Group`, right `empty` | `<table><tr><th>Group</th><th></th></tr><tr><td>5</td><td>6</td></tr></table>` | pass | `cell-empty-header-flat` |
| I | the last row: nothing below | `70`, down `end` | T | pass | `cell-end-down` |
| I | an empty row added below | `70`, down `end` | T + an empty row | pass | `cell-end-empty-row` |
| P | an invented row | `70`, down `end` | T + a row `Tax 9 8` | fail: `cells matching '70' found, but: down: row 4 holds 'tax', '9', '8'` | `cell-end-invented-row` |
| P | an invented row after empty ones | `70`, down `end` | T + an empty row + a row `9` | fail: `cells matching '70' found, but: down: row 5 holds '9'` | `cell-end-invented-row-far` |
| I | the last column: nothing to the right | `80`, right `end` | T | pass | `cell-end-right` |
| P | an invented column | `80`, right `end` | T + a column holding `x` | fail: `cells matching '80' found, but: right: column 4 holds 'x'` | `cell-end-invented-column` |
| I | an empty column added | `80`, right `end` | T + an empty column | pass | `cell-end-empty-column` |
| P | the table written twice, a value in one copy: every matching cell must be empty beside it | `100`, right `empty` | T + T[`<td></td>` → `<td>200</td>`] | fail: `cells matching '100' found, but: right '200' isn't empty` | `cell-empty-twice` |
| I | the table written twice, empty in both | `100`, right `empty` | T + T | pass | `cell-empty-twice-blank` |
| P | a second line in the anchor's cell | `100`, right `empty` | T[`<td>100</td>` → `<td>100<br>200</td>`] | fail: `cells matching '100' found, but: the cell holds more than '100': '100 200'` | `cell-empty-second-line` |
| P | a headerless table of the same width right after the table goes on from it | `70`, down `end` | T + a table `Tax 9 8` | fail: `cells matching '70' found, but: down: a table continuing this one holds 'tax', '9', '8'` | `cell-end-next-table` |
| B | a table right after it that prints the header again is read as a second table: its rows are not read (a limit) | `70`, down `end` | T + a table with T's header and a row `Tax 9 8` | pass | `cell-end-repeated-header` |
| I | the table written twice: each copy ends | `70`, down `end` | T + T | pass | `cell-end-twice` |
| P | a headerless table in the next `<div>`: nothing visible between | `70`, down `end` | T in a div + a div with a table `Tax 9 8` | fail: `cells matching '70' found, but: down: a table continuing this one holds 'tax', '9', '8'` | `cell-end-wrapped` |
| I | a table with a header of its own is another table | `70`, down `end` | T + a table with another header | pass | `cell-end-other-header` |
| I | text between the tables: another table | `70`, down `end` | T + a paragraph + a table `Tax 9 8` | pass | `cell-end-text-between` |
| P | an invented header row above | `Item`, up `end` | `<table><tr><td>Report</td><td></td><td></td></tr><tr><th>Item</th><th>Q1</th><th>Q2</th></tr></table>` | fail: `cells matching 'Item' found, but: up: row 1 holds 'report'` | `cell-end-up` |
| P | the anchor is not at the end: a row below holds text | `Rent`, down `end` | `<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Rent</td><td>100</td><td></td></tr><tr><td>Fuel</td><td>70</td><td>80</td></tr></table>` | fail: `cells matching 'Rent' found, but: down: row 3 holds 'fuel', '70', '80'` | `cell-end-anchor` |
<!-- /cases -->

## Blind spots

- **A named section may be a repeated value.** A test that names `Yes` as its section passes on a `Yes | Yes` row,
  because a row that writes the named label in every cell is read as that section row (case
  cell-section-repeated-value). The match is the section's own, so a repeated value within the test's `max_diffs`
  of the section passes too (`Cohort A | Cohort A` for `Cohort B` with one edit, as a merged `Cohort A` does). The
  cells must fold to one string: `Cohort A | Cohort C` is data. A repeated row that does not match the named
  section is data (case cell-section-data-row).
- **Numbers are exact.** The cell, and each neighbor and heading, needs the same numbers, each whole and signed as
  in [present-text.md](present-text.md#numbers-are-exact): a changed digit, a digit added or dropped, a number split
  or joined, or a minus sign lost or added fails at any `max_diffs` (cases cell-digit, cell-digit-moved,
  cell-digit-neighbor, cell-sign-lost, cell-sign-added), and a letter edit beside a number still passes (case
  cell-letter-with-number). The section and row groups are compared by the same rule.
- **A test with no relations is a cell-shaped `present`.** Any cell of any table will do (case cell-any-table).
- **`headings` read any cell above**, not only heading cells (case cell-headings-td).
- **`empty` and `end` read the markup.** A note printed under a table but moved into its last row fails `down: end`
  without any invention, so the gold must not use `end` on a table with something printed below. A table the output
  splits in two, a second table right after the first, goes on from it only as described above. Not read: a row
  written as a paragraph after the table (`<p>Tax 9 8</p>`, or the markdown row `Tax | 9 | 8` after a blank line), a
  caption (`<caption>Table 9. Invented</caption>`), a column written as a table with its own header beside it
  (`<table><tr><th>Q3</th></tr><tr><td>5</td></tr></table>`), and a split table that repeats its header. In a right-to-left
  table `right` is the html's last cell, the visual left. `...` and other leaders fold to blank, so a cell holding
  only dots reads as empty.
- **A cell is not its own edge heading**: the last cell of a row fails a `right_heading` test for itself (case
  cell-edge-self).
- **A right-to-left table copied in page order fails**: the roles are written in the html's order, so a row copied
  left to right puts its label at the other end (case cell-rtl-page-order).

## Why it fails

The why reads `no tables found`, `no cell matching '..' in any table`, or `cells matching '..' found, but: ...`
followed by each role that failed.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:cell -->
| reason | rule | cases |
|---|---|---|
| `no tables found` | [How it reads](#how-it-reads) | `cell-no-table` |
| `no cell matching {x} in any table` | [How it reads](#how-it-reads) | `cell-changed`, `cell-format`, `cell-extra-text`, `cell-extra-decimal`, `cell-stars` (+14 more) |
| `cells matching {x} found, but: not under the headings {x}` | [How it reads](#how-it-reads) | `cell-span-lines-other-column`, `cell-span-lines-too-many`, `cell-headings-swapped`, `cell-locator-letter`, `cell-locator-raised-other-digit` (+1 more) |
| `cells matching {x} found, but: {relation} {x} doesn't match {x} ({n})` | [How it reads](#how-it-reads) | `cell-right-heading-wrong`, `cell-rtl-page-order`, `cell-heading-other-row`, `cell-neighbour-line-lost`, `cell-neighbour-line-misaligned` (+5 more) |
| `cells matching {x} found, but: no {relation} cell` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-edge-self`, `cell-empty-copy`, `cell-empty-shifted`, `cell-empty-colspan`, `cell-empty-edge` (+1 more) |
| `cells matching {x} found, but: {relation} {x} has other numbers than {x}` | [How it reads](#how-it-reads) | `cell-digit-neighbor` |
| `cells matching {x} found, but: not in the section {x} (nearest above: {x})` | [How it reads](#how-it-reads) | `cell-section-wrong`, `cell-section-data-row` |
| `cells matching {x} found, but: not in the row groups {x}` | [How it reads](#how-it-reads) | `cell-row-group-wrong` |
| `cells matching {x} found, but: {relation} {x} isn't empty` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-empty-copy`, `cell-empty-invented`, `cell-empty-image`, `cell-empty-left-copy`, `cell-empty-twice` |
| `cells matching {x} found, but: {relation}: row {n} holds {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-end-image`, `cell-end-invented-row`, `cell-end-invented-row-far`, `cell-end-up`, `cell-end-anchor` |
| `cells matching {x} found, but: {relation}: column {n} holds {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-end-invented-column` |
| `cells matching {x} found, but: the cell holds more than {x}: {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-empty-second-line` |
| `cells matching {x} found, but: {relation}: a table continuing this one holds {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-end-next-table`, `cell-end-wrapped` |
<!-- /why -->

## See also

[max_tables.md](max_tables.md), [empty_cell_ratio.md](empty_cell_ratio.md),
[no_block_in_cell.md](no_block_in_cell.md), [chain.md](chain.md), [reader.md](reader.md).
