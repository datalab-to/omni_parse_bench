# `table_cell`

<!-- summary:cell -->
This test asks whether some table has a cell that reads like the gold cell, with the stated neighbors, headings, section and row groups.

**Passes:** `1,240` with right heading `Total`, output `<table><tr><td>1,240</td><th>Total</th></tr></table>` (case `cell-right-heading`).

**Fails:** the same test, output with `Sum` as the heading: a wrong right heading (case `cell-right-heading-wrong`).

- **Free:** bold tags, one line of a cell made with `<br>`, a math span read as it renders, a footnote mark, and a later table that holds the cell.
- **Costs an edit:** a letter edit within `max_diffs` (case `cell-letter-with-number`); the arg shares one budget with the relations.
- **Always fails:** a changed character in a number (case `cell-changed`), a wrong neighbor or heading, and extra text in the cell.
<!-- /summary -->

**Asks:** some table in the output has a cell that reads like the gold cell, and that cell has the stated
neighbors (`up`, `down`, `left`, `right`), heading cells (`top_heading`, `left_heading`, `right_heading`), column headings
(`headings`), section and row groups.

A row group is a cell to the left of the cell that spans its rows, or a group label written as a row of its own over the rows it groups: that label is the outermost row group of the rows under it, up to the next such row. A row is a group row with label s when it carries one non-blank label s across a multi-column grid: its first slot holds s and every further slot holds s or nothing, a cell carried down by a row span being the content of every slot it covers. `section` reads the same rows (cases `cell-row-group-row`, `cell-row-group-row-above`).

Family: tables. Reads: `html`. Tests in the dataset: <!-- count:type.table_cell -->10,530<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [A whole-cell claim reads as the same text in a paragraph](laws.md#a-whole-cell-claim-reads-as-the-same-text-in-a-paragraph); [A relation text is read as a cell claim](laws.md#a-relation-text-is-read-as-a-cell-claim); [A span is notation for repeating the cell](laws.md#a-span-is-notation-for-repeating-the-cell); [A blank under a flattened span continues it](laws.md#a-blank-under-a-flattened-span-continues-it); [Header writing is one head](laws.md#header-writing-is-one-head); [A bold cell in a body row is not a head](laws.md#a-bold-cell-in-a-body-row-is-not-a-head); [Every lane has a head and the heading path only grows downward](laws.md#every-lane-has-a-head-and-the-heading-path-only-grows-downward); [A spanning label and a group row are one row group](laws.md#a-spanning-label-and-a-group-row-are-one-row-group); [A pipe table and an HTML table read the same grid](laws.md#a-pipe-table-and-an-html-table-read-the-same-grid); [Neighbours are symmetric](laws.md#neighbours-are-symmetric); [Added content never loses a cell pass](laws.md#added-content-never-loses-a-cell-pass); [A blank cell is one thing in every test](laws.md#a-blank-cell-is-one-thing-in-every-test); [The end of a table is a blank field](laws.md#the-end-of-a-table-is-a-blank-field).

## How it reads

The test reads tables from the markup (`<table>`, `rowspan`, `colspan`, `<th>`), not from how the page looks:
aligned text or pipes in a paragraph are not a table. It compares whole cells on the normalizer chain at folded,
within `max_diffs` edits ([chain.md](chain.md)), with the chain's shared propositions: quantities, units, exponents and signs,
the space charge, and a hyphen a line broke after read by the wrap proposition, as in `present` (case cell-compound). A cell
may match by one of its lines (lines are made by `<br>` and by the block elements `<li>`, `<p>` and `<div>`), and so may a
neighbor; a heading is read whole. A math span in a cell (`$..$`, `$$..$$`) is read as it renders, as the text view writes
it (`$Y = 0.26x + 84.30$` is `Y = 0.26x + 84.30`; in math the blanks between digits do not render, so `$9 0 . 8$` is `90.8`);
a different digit still fails, and outside math a blank between digits is read as the chain reads it (cases cell-math-quantity,
cell-math-spaced-digits, cell-math-digit, cell-list-line, cell-paragraphs, cell-div-line). A
footnote letter or symbol written as the cell's last superscript (`1,240<sup>a</sup>`), or a bracketed mark
(`1,240 [1]`), is not content, as in `present` (cases cell-sup, cell-bracket). The test passes when one matching cell satisfies every stated role.

The cell (`cell`) and every relation text are read by one matcher: `headings`, `section`, `row_groups`, `top_heading`,
`left_heading`, `right_heading` and the neighbors `up`, `down`, `left`, `right` are matched as a cell claim is, with the
same rules above and no freedom the cell does not have ([A relation text is read as a cell claim](laws.md#a-relation-text-is-read-as-a-cell-claim)).
A blank is free only where it is a skippable cell or where removing it leaves the tokens unchanged, so a blank the page
leaves out of a relation text, or adds to it, is not free (`Sample size b` is not a header written `Sample sizeb`, `10 y`
is not `10y`, `Stage 1 Pre-Op` is not `Stage 1Pre-Op`, `10 20` is not `1020`; cases cell-locator-blanks,
cell-locator-blanks-added, cell-locator-digit-gap, cell-locator-digit-letter, cell-pivot-blank).
A footnote mark that ends a relation text is free there, as in `present` (proposition `footnote_marks_are_free`, [present-text.md](present-text.md), "Footnote marks"): a superscript run (`<sup>a</sup>`, `<sup>a,b</sup>`, Unicode `ᵃ`, `¹`), superscript TeX (`$^{a}$`, `\( ^a \)`) or a symbol (`*`, `†`, `‡`, `§`, `¶`, `#`) after a heading, a row group, a section or a neighbor. A plain baseline letter after it (`)b`) stays text, and a mark inside a word still fails.
A superscript digit the page sets after a relation text is the gold's plain digit there, glued to its word or after a blank
(`Alleles (bp) 1` over `Alleles (bp)<sup>1</sup>`, `Bi et al. 16` over `Bi et al.<sup>16</sup>`; case
cell-locator-superscript-digit); another digit fails (case cell-locator-raised-other-digit), and a gold without the mark is
free of it. A trailing run of four or more leader glyphs (dots, `…`, middle dot, dashes) is layout and free, in a relation
text as in the cell (`Hettinger` over `Hettinger....`; cases `cell-locator-leader`, `cell-content-leader-four`); a run
of three or fewer is text and costs edits in both (`Hettinger...` and `Hettinger..` are not `Hettinger`; cases
`cell-locator-ellipsis`, `cell-locator-ellipsis-th`, `cell-locator-two-dots`, `cell-content-leader`).
A run of four or more dots (`…` counts three) between two words of a cell or of a relation text is the blank the gold writes there, as in `present` (case cell-interior-leader).
Letters, digits, signs, units and marks keep their costs within `max_diffs`, and `{"empty": true}` and
`{"end": true}` are unchanged (case cell-locator-letter).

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
- A cell that covers several rows or columns has the heading cells its walk reaches (the cells at the end of the walk only when it reaches none): a plain cell on the top row is no heading while a `<th>` beside it is (cases cell-heading-span-not-edge, cell-heading-span-reached).
- A table nested in a cell is a table of its own: it holds its own rows, a neighbour (`down`, `right`, `end`) stays
  inside it and ends at its edge. Its cells
  are under the `headings` over the cell that holds it, in the table around it, before any of its own (cases
  cell-nested-heading, cell-nested-heading-other, cell-nested-down-edge).
- `left`, `right`, `left_heading` and `right_heading` follow the order of the cells in the html, not their place on
  the page, and `dir="rtl"` is not read. A right-to-left row written in reading order has its first cell at the
  right edge, so its `left_heading` is the label at the right edge (cases cell-rtl-reading-order, cell-dir-rtl).
- `headings`: these texts, in order, among the cells above the cell's column (any cell, `<td>` too). A merged
  heading, a repeated one, or one written once beside empty cells all count.
  A cell that spans several columns and matches by its whole text is read as its copies, one in each column it
  covers (laws.md, "A span is notation for repeating the cell"): `headings` and the heading relations hold when
  they hold over some one column it covers, so `G1` and `G2` over a cell spanning both columns are each a
  heading of it, and the pair `G1` > `G2` is not (no one copy is under both).
  A cell that spans several columns and matches by one line of several (not by its whole text) has its lines
  placed by position when it has exactly as many lines as columns (line i under column i); with any other number
  of lines each line is under the headings that cover the whole span only, never under one spanned column (cases
  cell-span-lines-per-column, cell-span-lines-whole-span, cell-span-lines-other-column, cell-span-lines-too-many).
- `section`: the nearest group row above, or a row group to the left (a row-spanning cell, or its label repeated down those rows: [a span is notation for repeating the cell](laws.md#a-span-is-notation-for-repeating-the-cell)), or the first
  cell of the row.
  A row is a section row with label `s` when its first slot holds `s` and every other slot holds `s` or
  nothing, a cell a `rowspan` carries down being the content of every slot it covers (laws.md, "A span is
  notation for repeating the cell"): `Sec` across the table, `Sec` over two columns then a blank slot,
  `Sec | Sec | (blank)` and `Sec | (blank) | (blank)` are section rows; `Sec` over two columns beside a carried
  `Z` is `Sec | Sec | Z` and is not.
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

Indic conjuncts (a consonant, a virama and a consonant are one cluster of several letters; the cost bound counts a word's cells, one for each cluster, not its letters):

<!-- cases:cell-indic -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a cell of Hindi conjuncts (consonant, virama, consonant: one cluster of several letters) written out is found (the early exit counted letters, not the cluster cells) | `विद्यालय` | `<table><tr><th>Name</th></tr><tr><td>विद्यालय</td></tr></table>` | pass | `cell-indic-hindi` (M680) |
| I | and the same word as the heading over it is found whole (heading and cell are one chain equality each) | `विद्यालय`, headings `विद्यालय` | `<table><tr><th>विद्यालय</th></tr><tr><td>विद्यालय</td></tr></table>` | pass | `cell-indic-hindi-heading` (M680) |
| I | a cell of Bengali conjuncts (consonant, virama, consonant: one cluster of several letters) written out is found (the early exit counted letters, not the cluster cells) | `ক্ষমা` | `<table><tr><th>Name</th></tr><tr><td>ক্ষমা</td></tr></table>` | pass | `cell-indic-bengali` (M680) |
| I | and the same word as the heading over it is found whole (heading and cell are one chain equality each) | `ক্ষমা`, headings `ক্ষমা` | `<table><tr><th>ক্ষমা</th></tr><tr><td>ক্ষমা</td></tr></table>` | pass | `cell-indic-bengali-heading` (M680) |
| I | a cell of Malayalam conjuncts (consonant, virama, consonant: one cluster of several letters) written out is found (the early exit counted letters, not the cluster cells) | `ക്ലാസ്` | `<table><tr><th>Name</th></tr><tr><td>ക്ലാസ്</td></tr></table>` | pass | `cell-indic-malayalam` (M680) |
| I | and the same word as the heading over it is found whole (heading and cell are one chain equality each) | `ക്ലാസ്`, headings `ക്ലാസ്` | `<table><tr><th>ക്ലാസ്</th></tr><tr><td>ക്ലാസ്</td></tr></table>` | pass | `cell-indic-malayalam-heading` (M680) |
| I | a cell of Telugu conjuncts (consonant, virama, consonant: one cluster of several letters) written out is found (the early exit counted letters, not the cluster cells) | `విద్యార్థి` | `<table><tr><th>Name</th></tr><tr><td>విద్యార్థి</td></tr></table>` | pass | `cell-indic-telugu` (M680) |
| I | and the same word as the heading over it is found whole (heading and cell are one chain equality each) | `విద్యార్థి`, headings `విద్యార్థి` | `<table><tr><th>విద్యార్థి</th></tr><tr><td>విద్యార్థి</td></tr></table>` | pass | `cell-indic-telugu-heading` (M680) |
<!-- /cases -->

Nested tables:

<!-- cases:cell-nested -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a cell of a nested table is under the headings over the cell that holds the table | `Wages`, headings `Income` | `<table><thead><tr><th>Income</th><th>Costs</th></tr></thead><tr><td><table><tr><td>Wages</td><td>$ 5</td></tr><tr><td>Rents</td><td>$ 7</td></tr></table></td><td>x</td></tr><tr><td>After</td><td>y</td></tr></table>` | pass | `cell-nested-heading` (M569) |
| P | ...and not under the headings over another column | `Wages`, headings `Costs` | `<table><thead><tr><th>Income</th><th>Costs</th></tr></thead><tr><td><table><tr><td>Wages</td><td>$ 5</td></tr><tr><td>Rents</td><td>$ 7</td></tr></table></td><td>x</td></tr><tr><td>After</td><td>y</td></tr></table>` | fail: `cells matching 'Wages' found, but: not under the headings 'Costs'` | `cell-nested-heading-other` (M569) |
| I | a nested table ends at its last row: nothing is below its cell (the row of the table around it is not) | `Rents`, down `end` | `<table><thead><tr><th>Income</th><th>Costs</th></tr></thead><tr><td><table><tr><td>Wages</td><td>$ 5</td></tr><tr><td>Rents</td><td>$ 7</td></tr></table></td><td>x</td></tr><tr><td>After</td><td>y</td></tr></table>` | pass | `cell-nested-down-edge` (M569) |
<!-- /cases -->

What the test ignores:

<!-- cases:cell-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | the cell as printed | `1,240` | A | pass | `cell-match` |
| I | one line of a cell (`<br>`) | `2024-01` | `<table><tr><td>2024-01<br>2024-02</td></tr></table>` | pass | `cell-line` |
| I | one line of a cell made of `<p>` | `2024-01` | `<table><tr><td><p>2024-01</p><p>2024-02</p></td></tr></table>` | pass | `cell-paragraphs` |
| I | one line of a cell made of `<li>` | `Medical assistant (7)` | `<table><tr><td><ul><li>Medical assistant (7)</li><li>Medical technician (1)</li></ul></td></tr></table>` | pass | `cell-list-line` |
| I | one line of a cell made of `<div>` | `Medical technician (1)` | `<table><tr><td><div>Medical assistant (7)</div><div>Medical technician (1)</div></td></tr></table>` | pass | `cell-div-line` |
| I | a math span is read as it renders | `Y = 0.26x + 84.30` | `<table><tr><td>$Y = 0.26x + 84.30$</td></tr></table>` | pass | `cell-math-quantity` |
| I | in math the blanks between digits do not render | `90.8 ± 2.0 (86.3–93.7)` | `<table><tr><td>$$9 0 . 8 \pm 2 . 0 \left( 8 6 . 3 - 9 3 . 7 \right)$$</td></tr></table>` | pass | `cell-math-spaced-digits` |
| I | a struck run with a nested element is struck whole: the neighbour is the text before it | `5`, left `ok` | `<table><tr><td>ok <span style="text-decoration:line-through"><span>old</span> junk</span></td><td>5</td></tr></table>` | pass | `cell-struck-nested-left` |
| I | the heading cell at the end of the row | `1,240`, right_heading `Total` | `<table><tr><td>1,240</td><th>Total</th></tr></table>` | pass | `cell-right-heading` |
| I | a right-to-left row written in reading order: its first cell is at the right edge | `1,240`, left_heading `المجموع` | `<table><tr><th>المجموع</th><td>1,240</td><td>٣</td></tr></table>` | pass | `cell-rtl-reading-order` |
| I | a cell of k lines spanning k columns has line i under column i | `1`, headings `Analysis` > `df` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | pass | `cell-span-lines-per-column` |
| I | a line of a spanning cell is under the heading that covers the whole span | `13.9`, headings `Analysis` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | pass | `cell-span-lines-whole-span` |
| P | a line of a spanning cell under another column than its own | `13.9`, headings `Analysis` > `df` | `<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>` | fail | `cell-span-lines-other-column` |
| P | a spanning cell with more lines than columns is under no single column | `13.9`, headings `Analysis` > `P-value` | `<table><tr><th></th><th>Male</th><th colspan="3">Analysis</th></tr><tr><th></th><th></th><th>chi2</th><th>df</th><th>P-value</th></tr><tr><td>Living status</td><td colspan="4">13.9<br>1<br>&lt; 0.001</td></tr></table>` | fail | `cell-span-lines-too-many` |
| P | a blank the page leaves out of a relation text is not free: a heading, section, row group or neighbor is read as a cell claim | `5`, headings `Sample size b` | `<table><tr><td>Sample sizeb</td></tr><tr><td>5</td></tr></table>` | fail | `cell-locator-blanks` (M472, M473) |
| P | a blank the page adds to a relation text is not free either | `5`, up `Sample sizeb` | `<table><tr><td>Sample size b</td></tr><tr><td>5</td></tr></table>` | fail | `cell-locator-blanks-added` |
| I | a leader run of four dots ending a relation text is layout | `5`, left_heading `Hettinger` | `<table><tr><td>Hettinger....</td><td>5</td></tr></table>` | pass | `cell-locator-leader` (M472, M473) |
| P | three dots ending a relation text are text, as in a cell claim (four are layout) | `5`, left_heading `Hettinger` | `<table><tr><td>Hettinger...</td><td>5</td></tr></table>` | fail | `cell-locator-ellipsis` |
| P | the same on a heading cell: three dots ending a relation text are text | `5`, left_heading `Hettinger` | `<table><tr><th>Hettinger...</th><td>5</td></tr></table>` | fail | `cell-locator-ellipsis-th` |
| P | a trailing run of three dots in the cell itself is text, as in a relation's text (chain.md, table_cell.md) | `Hettinger` | `<table><tr><td>Hettinger...</td><td>5</td></tr></table>` | fail | `cell-content-leader` |
| I | a trailing run of four dots in the cell itself is layout, as in a relation's text | `Hettinger` | `<table><tr><td>Hettinger....</td><td>5</td></tr></table>` | pass | `cell-content-leader-four` |
| P | 3 dots inside a row group text the gold writes are text: the page without them does not meet it | `Smith`, row groups `start Line ... Regulation end` | `<table><tr><td rowspan=2>start Line Regulation end</td><td>Smith</td></tr><tr><td>x</td></tr></table>` | fail | `cell-locator-row-group-3` |
| I | a leader run between two words of a cell is the gold's blank | `Line Regulation` | `<table><tr><td>Line ..... Regulation</td></tr></table>` | pass | `cell-interior-leader` (M472, M473) |
| I | the section row above | `6`, section `Cohort 1` | C | pass | `cell-section` |
| P | a row that repeats a value under the section row is a group row: it ends the section above | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td colspan=2>Cohort 1</td></tr><tr><td>Yes</td><td>Yes</td>`] | fail: `cells matching '6' found, but: not in the section 'Cohort 1' (nearest above: 'Cohort 1 Yes')` | `cell-section-then-data` |
| I | a letter edit beside a number | `Total 1,240` (md 1) | `<table><tr><td>Totel 1,240</td></tr></table>` | pass | `cell-letter-with-number` |
| I | a section label written in each cell of its row, not merged | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td>Cohort 1</td><td>Cohort 1</td>`] | pass | `cell-section-repeated` |
| I | a footnote mark glued after a word on a section row is no text, as in a cell claim | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td colspan=2>Cohort<sup>a</sup> 1</td>`] | pass | `cell-section-footnote-mark` |
| I | a group written as a row of its own over its rows is their row group | `$200`, row groups `SERVICE OVER 400 AMPS` | `<table><tr><td>Code</td><td>Fee</td></tr><tr><td colspan=2><b>SERVICE OVER 400 AMPS</b></td></tr><tr><td>NEWC</td><td>$150</td></tr><tr><td>NEWD</td><td><b>$200</b></td></tr></table>` | pass | `cell-row-group-row` (M508, M509) |
| P | a group row below the cell is not its row group | `$150`, row groups `SERVICE OVER 400 AMPS` | `<table><tr><td>NEWC</td><td>$150</td></tr><tr><td colspan=2>SERVICE OVER 400 AMPS</td></tr><tr><td>NEWD</td><td>$200</td></tr></table>` | fail: `cells matching '$150' found, but: not in the row groups 'SERVICE OVER 400 AMPS'` | `cell-row-group-row-above` (M508, M509) |
| I | a row-spanning cell to the left | `6`, row groups `Male` | C | pass | `cell-row-group` |
| I | a footnote mark in the cell is free (proposition: marks_free) | `1,240` | A[`1,240` → `1,240<sup>a</sup>`] | pass | `cell-sup` |
| I | a bracketed footnote mark is free (proposition: marks_free) | `1,240` | A[`1,240` → `1,240 [1]`] | pass | `cell-bracket` |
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
| P | markdown stars printed in html | `1,240` | A[`1,240` → `**1,240**`] | fail | `cell-stars` |
| P | a different digit in a math span | `90.8` | `<table><tr><td>$9 1 . 8$</td></tr></table>` | fail | `cell-math-digit` |
| P | a wrong right heading | `1,240`, right_heading `Total` | `<table><tr><td>1,240</td><th>Sum</th></tr></table>` | fail: `cells matching '1,240' found, but: right_heading 'Sum' doesn't match 'Total' (5 edits, 0 allowed)` | `cell-right-heading-wrong` |
| P | a right-to-left row copied in page order | `1,240`, left_heading `المجموع` | `<table><tr><td>٣</td><td>1,240</td><th>المجموع</th></tr></table>` | fail: `cells matching '1,240' found, but: left_heading '٣' doesn't match 'المجموع' (over 8 edits)` | `cell-rtl-page-order` |
| I | a heading cell with no other heading on its walk reads the cell at the edge | `Male`, right_heading `5` | `<table><tr><th>Male</th><td>5</td></tr></table>` | pass | `cell-heading-self` |
| P | a cell over two columns has the headings its lanes reach, not the cells at the end of its walk: with a written head over each lane, a plain cell at the top is no heading | `5`, top_heading `z` | `<table><tr><th>A</th><th>B</th></tr><tr><td>z</td><td>x</td></tr><tr><td colspan=2>5</td></tr></table>` | fail: `cells matching '5' found, but: top_heading 'A' doesn't match 'z' (1 edits, 0 allowed)` | `cell-heading-span-not-edge` (M135) |
| I | ...and the heading it reaches is the heading | `5`, top_heading `A` | `<table><tr><th>A</th><td>z</td></tr><tr><td>1</td><td>x</td></tr><tr><td colspan=2>5</td></tr></table>` | pass | `cell-heading-span-reached` (M135) |
| P | the last cell of a row is not its own right heading | `5`, right_heading `5` | `<table><tr><td>a</td><td>5</td></tr></table>` | fail: `cells matching '5' found, but: no right_heading cell` | `cell-edge-self` |
| I | a walk stays in the rows of its cell, past a cell that spans rows | `5`, right_heading `z` | `<table><tr><td>a</td><td rowspan=2>m</td><th>H</th></tr><tr><td>5</td><td>z</td></tr></table>` | pass | `cell-heading-own-row` |
| I | a neighbor matches by one of its lines (`<br>`) | `1.8`, up `50` | `<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>` | pass | `cell-neighbour-line` |
| I | a multi-line cell reads the neighbor's line beside it | `A`, right `5` | `<table><tr><td>A<br>B</td><td>5<br>50</td></tr></table>` | pass | `cell-neighbour-line-aligned` |
| I | a multi-line cell's last line reads the first line below it | `B`, down `5` | `<table><tr><td>A<br>B</td></tr><tr><td>5<br>50</td></tr></table>` | pass | `cell-neighbour-line-touching` |
| P | a single line two lines away from the cell | `1.8`, up `5` | `<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>` | fail | `cell-neighbour-line-two-away` |
| P | with an edit to spend, a changed digit | `1,240` (md 1) | A[`1,240` → `1,241`] | fail | `cell-digit` |
| P | digits transposed | `1,240` (md 2) | A[`1,240` → `1,420`] | fail | `cell-digit-moved` |
| P | a changed digit in a neighbor | `1,300` (md 1), up `1,240` | A[`1,240` → `1,241`] | fail: `cells matching '1,300' found, but: up '1,241' doesn't match '1,240' (over 8 edits)` | `cell-digit-neighbor` |
| P | a lost minus sign | `-4.8` (md 1) | `<table><tr><td>4.8</td></tr></table>` | fail | `cell-sign-lost` |
| P | a minus sign added | `4.8` (md 1) | `<table><tr><td>-4.8</td></tr></table>` | fail | `cell-sign-added` |
| B | brackets round a number are no sign: a budget pays for the pair | `(1,234)` (md 2) | `<table><tr><td>1,234</td></tr></table>` | pass | `cell-accounting-brackets` |
| P | a row that repeats a value is a group row, not the named section | `6`, section `Cohort 1` | C[`<td colspan=2>Cohort 1</td>` → `<td>Yes</td><td>Yes</td>`] | fail: `cells matching '6' found, but: not in the section 'Cohort 1' (nearest above: 'Yes')` | `cell-section-data-row` |
| P | pipes in a paragraph are not a table | `1,240` | `<p>\| 2024 \| 1,240 \|</p>` | fail: `no tables found` | `cell-no-table` |
| I | hyphenated compound broken at a line end | `self-aware` | `<table><tr><td>self- aware</td></tr></table>` | pass | `cell-compound` |
| P | each extra character costs a whole edit (proposition: N1) | `abcdefghij` (md 1) | `<table><tr><td>abcdefghijkl</td></tr></table>` | fail | `cell-insertions` |
| P | a short gold: two extra characters are two edits (proposition: N1) | `ab` (md 1) | `<table><tr><td>abcd</td></tr></table>` | fail | `cell-short` |
| P | a relation text with a changed letter | `5`, headings `P value` | `<table><tr><td>R value</td></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings 'P value'` | `cell-locator-letter` |
| P | a superscript digit that is another digit than the gold's heading digit fails | `5`, headings `Alleles (bp) 1` | `<table><tr><th>Alleles (bp)<sup>2</sup></th></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings 'Alleles (bp) 1'` | `cell-locator-raised-other-digit` (M472, M473) |
| P | two dots ending a relation text are text: only a run of four or more is a leader | `5`, left_heading `Hettinger` | `<table><tr><td>Hettinger..</td><td>5</td></tr></table>` | fail: `cells matching '5' found, but: left_heading 'Hettinger..' doesn't match 'Hettinger' (2 edits, 0 allowed)` | `cell-locator-two-dots` (M472, M473) |
| P | a blank between two digits of a relation text stays exact (proposition: digit_runs) | `5`, headings `10 20` | `<table><tr><td>1020</td></tr><tr><td>5</td></tr></table>` | fail: `cells matching '5' found, but: not under the headings '10 20'` | `cell-locator-digit-gap` |
| P | a blank between a number and its letters of a relation text is not free: `Stage 1 Pre-Op` is not `Stage 1Pre-Op` (proposition: a relation text is read as a cell claim) | `5`, headings `Stage 1 Pre-Op` | `<table><tr><td>Stage 1Pre-Op</td></tr><tr><td>5</td></tr></table>` | fail | `cell-locator-digit-letter` |
| P | the cell keeps its blanks, and so does a relation text (the same matcher) | `Sample size b` | `<table><tr><td>Sample sizeb</td></tr></table>` | fail | `cell-pivot-blank` |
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
  first row or column that holds text (`down: row 3 holds '9', '8'`). Only the anchor's own table is read: a table written after it or before it is another table, never a continuation, with or without a header, however close and whatever is between them (cases cell-end-next-table, cell-end-wrapped, cell-end-repeated-header, cell-end-other-header, cell-end-text-between, cell-end-twice). A table that was split in two in the output is two tables, so the rows of the second are not read by the first's `end`.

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
| P | an image with no alt text is not blank | `100`, right `empty` | T[`<td></td>` → `<td><img src='a.png'></td>`] | fail: `cells matching '100' found, but: right 'an image' isn't empty` | `cell-empty-image` |
| P | an image in a row below is not blank | `70`, down `end` | T + a row holding `<img alt=''>` | fail: `cells matching '70' found, but: down: row 4 holds 'an image'` | `cell-end-image` |
| P | a merged heading is not a heading beside empty cells | `Group`, right `empty` | `<table><tr><th colspan=2>Group</th></tr><tr><td>5</td><td>6</td></tr></table>` | fail: `cells matching 'Group' found, but: no right cell` | `cell-empty-header` |
| I | a heading beside an empty cell | `Group`, right `empty` | `<table><tr><th>Group</th><th></th></tr><tr><td>5</td><td>6</td></tr></table>` | pass | `cell-empty-header-flat` |
| P | an invented row | `70`, down `end` | T + a row `Tax 9 8` | fail: `cells matching '70' found, but: down: row 4 holds 'Tax', '9', '8'` | `cell-end-invented-row` |
| P | an invented column | `80`, right `end` | T + a column holding `x` | fail: `cells matching '80' found, but: right: column 4 holds 'x'` | `cell-end-invented-column` |
| P | the table written twice, a value in one copy: every matching cell must be empty beside it | `100`, right `empty` | T + T[`<td></td>` → `<td>200</td>`] | fail: `cells matching '100' found, but: right '200' isn't empty` | `cell-empty-twice` |
| P | a second line in the anchor's cell | `100`, right `empty` | T[`<td>100</td>` → `<td>100<br>200</td>`] | fail: `cells matching '100' found, but: the cell holds more than '100': '100\n200'` | `cell-empty-second-line` |
| I | a headerless table of the same width right after the table is another table | `70`, down `end` | T + a table `Tax 9 8` | pass | `cell-end-next-table` |
| I | a table right after it that prints the header again is another table | `70`, down `end` | T + a table with T's header and a row `Tax 9 8` | pass | `cell-end-repeated-header` |
| I | the table written twice: each copy ends | `70`, down `end` | T + T | pass | `cell-end-twice` |
| I | a headerless table in the next `<div>` is another table | `70`, down `end` | T in a div + a div with a table `Tax 9 8` | pass | `cell-end-wrapped` |
| I | a table with a header of its own is another table | `70`, down `end` | T + a table with another header | pass | `cell-end-other-header` |
| I | text between the tables: another table | `70`, down `end` | T + a paragraph + a table `Tax 9 8` | pass | `cell-end-text-between` |
<!-- /cases -->

## Blind spots

- **A named section may be a repeated value.** A test that names `Yes` as its section passes on a `Yes | Yes` row,
  because a row that writes one label in every cell is a group row, as a merged one is (case
  cell-section-repeated-value). The match is the section's own, so a repeated value within the test's `max_diffs`
  of the section passes too (`Cohort A | Cohort A` for `Cohort B` with one edit, as a merged `Cohort A` does). The
  cells must fold to one string: `Cohort A | Cohort C` is data. A repeated row is a group row whatever it holds, so
  `Yes | Yes` under a section row ends that section and is the one the rows below are under (cases
  cell-section-then-data, cell-section-data-row).
- **Numbers are exact.** The cell, and each neighbor and heading, needs the same numbers, each whole and signed as
  in [present-text.md](present-text.md#numbers-are-exact): a changed digit, a digit added or dropped, a number split
  or joined, or a minus sign lost or added fails at any `max_diffs` (cases cell-digit, cell-digit-moved,
  cell-digit-neighbor, cell-sign-lost, cell-sign-added), and a letter edit beside a number still passes (case
  cell-letter-with-number). The section and row groups are compared by the same rule.
- **A test with no relations is a cell-shaped `present`.** Any cell of any table will do (case cell-any-table).
- **`headings` read any cell above**, not only heading cells (case cell-headings-td).
- **`empty` and `end` read the markup.** A note printed under a table but moved into its last row fails `down: end`
  without any invention (case cell-end-invented-row), so the gold must not use `end` on a table with something printed below. A table the output
  splits in two, a second table right after the first, is another table: its rows are not read. Not read: a row
  written as a paragraph after the table (`<p>Tax 9 8</p>`, or the markdown row `Tax | 9 | 8` after a blank line), a
  caption (`<caption>Table 9. Invented</caption>`), a column written as a table with its own header beside it
  (`<table><tr><th>Q3</th></tr><tr><td>5</td></tr></table>`), and the rows of a second table. In a right-to-left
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
| `no cell matching {x} in any table` | [How it reads](#how-it-reads) | `cell-content-leader`, `cell-changed`, `cell-stars`, `cell-math-digit`, `cell-digit` (+6 more) |
| `cells matching {x} found, but: not under the headings {x}` | [How it reads](#how-it-reads) | `cell-nested-heading-other`, `cell-span-lines-other-column`, `cell-span-lines-too-many`, `cell-locator-blanks`, `cell-locator-letter` (+3 more) |
| `cells matching {x} found, but: {relation} {x} doesn't match {x} (over {n} edits)` | [How it reads](#how-it-reads) | `cell-rtl-page-order`, `cell-neighbour-line-two-away`, `cell-digit-neighbor` |
| `cells matching {x} found, but: {relation} {x} doesn't match {x} ({n} edits, {n} allowed)` | [How it reads](#how-it-reads) | `cell-locator-blanks-added`, `cell-locator-ellipsis`, `cell-locator-ellipsis-th`, `cell-right-heading-wrong`, `cell-heading-span-not-edge` (+1 more) |
| `cells matching {x} found, but: no {relation} cell` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-edge-self`, `cell-empty-header` |
| `cells matching {x} found, but: not in the section {x} (nearest above: {x})` | [How it reads](#how-it-reads) | `cell-section-then-data`, `cell-section-data-row` |
| `cells matching {x} found, but: not in the row groups {x}` | [How it reads](#how-it-reads) | `cell-locator-row-group-3`, `cell-row-group-row-above` |
| `cells matching {x} found, but: {relation} {x} isn't empty` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-empty-image`, `cell-empty-twice` |
| `cells matching {x} found, but: {relation}: row {n} holds {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-end-image`, `cell-end-invented-row` |
| `cells matching {x} found, but: {relation}: column {n} holds {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-end-invented-column` |
| `cells matching {x} found, but: the cell holds more than {x}: {x}` | [Empty cells and the end of a table](#empty-cells-and-the-end-of-a-table) | `cell-empty-second-line` |
<!-- /why -->

## See also

[max_tables.md](max_tables.md), [empty_cell_ratio.md](empty_cell_ratio.md),
[no_block_in_cell.md](no_block_in_cell.md), [chain.md](chain.md), [reader.md](reader.md).
