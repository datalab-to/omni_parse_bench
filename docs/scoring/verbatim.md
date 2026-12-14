# `verbatim`

<!-- summary:verbatim -->
This test asks whether the text between two anchors is exactly what the page prints there, and nothing else.

**Passes:** anchors `Date of birth:` and `Place of birth:` with nothing between them, output with the field left blank (case `vb-blank`).

**Fails:** the same test, output `Date of birth: 12/03/1985`: a value in a blank field (case `vb-filled`).

- **Free:** an empty element or a line break in a blank field, a word broken at a line end by a line break (`develop-<br>ers`, and a flat `develop- ers` as `present` reads it, case `vb-wrap-flat-is-text`; a footnote mark in the region is text), a struck run of any length, text before the start anchor (case `vb-before-start`).
- **Costs an edit:** a misread letter in the content, up to the content's `max_diffs` (case `vb-within-budget`); the anchors have no budget.
- **Always fails:** text added or left out between the anchors, a changed number even within the budget (case `vb-number-in-budget`), and a filler, a dash or `N/A` for a blank.
<!-- /summary -->

**Asks:** between two anchors, the output writes what the page prints there, verbatim within the test's edit
budget, and nothing else. It is a closed-world test: the gold states everything that belongs in the region, so any
word, number or filler the system adds there fails it, without a list of the inventions to look for. It covers a
blank form field (the region holds nothing), the end of a table (nothing between its last cell and the next
paragraph), a caption, a header band and a short page.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.verbatim -->6,271<!-- /count -->.

## Gold example

```json
{"test_type": "verbatim", "output_type": "html", "derivation": "authored", "tags": ["form"],
 "args": {"start": {"text": "Date of birth:", "max_diffs": 0},
          "end": {"text": "Place of birth:", "max_diffs": 0}},
 "settings": {}}
```

- `start`: the text the region follows. Without it, the region opens at the page start.
- `end`: the text that ends it. Without it, the region runs to the page end.
- `content`: everything the page prints between them. Without it, the region must hold nothing.
- The anchors have `max_diffs` 0 (a fuzzy match has no exact boundary); `content` may have edits to spend, fewer
  than its folded length, as any text arg. Every arg is text, with no `place` and no `exact_case`; there are no
  settings. The loader refuses a `start` equal to the `end`, and a `content` that holds either anchor (the region
  would be cut there).

## How it reads

**How the page is read.** The page is the output read on the normalizer chain ([chain.md](chain.md)), in the
html's order, without image descriptions and without the marks the text view writes for an element that holds
nothing (as `page_near_empty`). A table is read cell by cell, row by row, and a region runs on across it, so a
value written in a second `<table>` or a row written as a paragraph after `</table>` is inside the region
(cases vb-split-table, vb-row-after). A page's own NUL character is read as U+FFFD, as an HTML parser reads it;
the loader refuses one in a verbatim test's text.

**Anchors.** An anchor is a copy of its text at Words, at token edges, with no edits: not inside a longer word,
not cut out of a longer number. Case is not compared, and a space of the anchor is free (`Date of birth:` is
found in `Dateofbirth:`). A hyphen a line broke after is free to keep or drop, but the halves of the word are
one word: `Date of selfaware birth:` is found in `Date of self-<br>aware birth:`, and `Date of self aware
birth:` is not. A copy inside a longer label is a copy (`Date of birth:` in `Mother's Date of birth:`, case
vb-longer-label). An anchor that ends in a mark it writes itself (`Mean (SD)*`, `Table 3*`, `a b* c`) is found where the page prints it; the page's mark is the anchor's, not the region's (relations M460, M461). A copy of `start` inside a copy of a longer `end` (`Table 3` in `Table 3 (continued)`) belongs
to the end. The loader refuses an anchor that holds a hyphen after a letter (`Self-aware systems`). The scorer finds such an
anchor across a line break (`Self-<br>aware systems`), but an output that drops the hyphen and joins the word, as a
transcription of a word broken at that hyphen may (`Selfaware systems`), or splits it (`Self aware systems`), loses
the anchor, and the test would fail on the layout rather than on the region. A hyphen after a digit or a space (`3-D`, `Name -`) is kept.

**Every copy.** Each copy of `start` opens a region that runs to the first copy of `end` after it, or to the page
end when the test has no `end`. The test passes only when **every** region is right, so writing the field twice,
once blank and once filled, fails (case vb-second-copy). A copy of `start` with no `end` after it fails (case
vb-end-first), and so does a copy of `start` that opens again before its `end`: there is no nesting. Without a
`start`, one region opens at the page start and ends at the first copy of `end`.

**The comparison.** The region and the content are compared as whole strings at the level `present` reads at (Cased: case and marks kept; Text when the test has edits to spend, since the chain keeps a Cased claim's budget at 0), never by searching one in
the other: the region must be the content within the test's edit budget. Case is kept (`WE STUDY PARSING.` is
not `We study parsing.`). With no edits to spend, nothing that changes the text passes:

- a run of white space is one space, and a space is text: `in to` is not `into`, `Total Due` is not `TotalDue`
  (cases vb-glued, vb-split-word);
- a hyphen or an underscore that touches a letter or a digit is text: `re-sign` is not `resign`, `max_rows` is
  not `maxrows`, `_token` and `token____` are not `token` (cases vb-hyphen-dropped, vb-underscore,
  vb-underscore-run);
- not compared: a run of underscores that touches no letter or digit (a line printed to write on:
  `__/__/____` is written `//`; cases vb-blank-line, vb-mask-markdown, vb-mask-lost), and a bullet glyph before
  a space (a list's mark);
- a hyphen a line broke after is one unit, free to read as a hyphen or as nothing, on either side: `self-`
  `aware` matches `self-aware` and `selfaware`, never `self aware` (cases vb-hyphen, vb-hyphen-joined,
  vb-hyphen-space). Each such hyphen is read on its own, so a content with two of them (`mod-` `ule` and
  `hypo-` `reactivity`) matches all four ways of keeping or joining them (case vb-hyphen-two); past eight in
  one content, the hyphens are read all kept or all joined;
- inline math in the region is the text it renders, as in every claim that finds text
  ([present-text.md](present-text.md)): `($p = 0.068$)` is `(p = 0.068)`, and `$0.402 \times \text{body weight} + 90.8$`
  is `0.402 × body weight + 90.8`, whichever part of a passage sits inside the dollars (the span is read twice, with
  its blanks dropped as TeX does and with the blanks its author wrote, and either reading may match); the reading is
  added to the page's own, never taken from it, and a changed number or letter inside the math still fails (case
  vb-inline-math);
- the two may differ by at most `max_diffs` edits (a character substituted, inserted or deleted, or two adjacent
  characters swapped), counted over the whole region;
- a number is exact at any budget, read as every test reads one ([reader.md](reader.md),
  [present-text.md](present-text.md#numbers-are-exact)): its digits, its separators, its sign, its exponent, a
  percent or per mille sign or a unit glued to it, and a list comma or an operator between values. So `-12.5` is
  not `+12.5`, `1.25` is not `1,25`, `.5` is not `5`, `12 500` is not `12500`, `1e-3` is not `1e+3` or `1 3`,
  `5%` is not `5` or `5‰`, `7,2016` is not `7, 2016`, `1 +2` is not `1 2` and `kg-1` is not `kg -1` (cases
  vb-sign, vb-decimal, vb-number-split, vb-number-in-budget, vb-exponent, vb-exponent-split, vb-sign-currency,
  vb-cjk-sign). A hyphen after a letter is no sign: `COVID-19` written `COVID 19` costs one edit (case
  vb-code-hyphen). A sign written with a space (`- 5` for `-5`) costs one edit (case vb-spaced-sign).

A footnote mark in the region is content, not ignored: the text view writes a superscript as a word of its own
(`parsing.<sup>1</sup>` reads `parsing. 1`), so a content that holds the mark writes it so, and a content that does
not write it fails the region (case vb-footnote). A raised or lowered run of digits is one script however it is spelt
(law `script_spellings`, relations M438 and M439): `<sup>2</sup>`, `$^{2}$`, `$^2$` and `²` read alike, as do
`<sub>2</sub>`, `$_{2}$`, `$_2$` and `₂`, so a content `R 2 of` (a text layer's word) or `R² of` meets each of them (case
vb-script-spelling); a raised run is never a lowered one, and another digit still fails. A raised figure of one to three digits glued after a letter (`R<sup>2</sup>`) reads as `present` reads it (rule `sup_digits`): the content `R²` and the content `R2` both meet it (cases vb-glued-sup-glyph, vb-glued-sup-digit), while `R` alone fails, the figure is content here (case vb-glued-sup-dropped; relation M529). A bracketed or starred mark (`[1]`, `*`) the content does not
write is text that fails the region as well.

## Rules

What the test ignores:

<!-- cases:verbatim-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a start anchor that ends in a quantity and its unit holds them as its own: the region starts after the unit | `add 1/2 cup` … `ZZEND`: `BODYTEXT` | `<p>add 1/2 cup BODYTEXT ZZEND</p>` | pass | `vb-anchor-unit` |
| I | the same with the vulgar glyph | `add ½ cup` … `ZZEND`: `BODYTEXT` | `<p>add ½ cup BODYTEXT ZZEND</p>` | pass | `vb-anchor-glyph-unit` |
| I | an anchor that writes a footnote mark itself holds it | `Smith and Jones [1]` … `ZZEND`: `BODYTEXT` | `<p>Smith and Jones [1] BODYTEXT ZZEND</p>` | pass | `vb-anchor-mark` |
| I | an anchor that ends in a leader holds it | `Line Regulation ....` … `ZZEND`: `BODYTEXT` | `<p>Line Regulation .... BODYTEXT ZZEND</p>` | pass | `vb-anchor-leader` |
| I | an anchor with a comb of barred boxes is found on the same page (its as-written reading is placed on the page's tokens, the bars being blanks) | `code \|A\|B\|C\|D\| end` … `ZZEND`: `BODYTEXT` | `<p>code \|A\|B\|C\|D\| end BODYTEXT ZZEND</p>` | pass | `vb-anchor-comb-bars` |
| I | an end anchor that ends in a quantity and its unit is read as the start anchor is | `ZZSTART` … `add 1/2 cup`: `BODYTEXT` | `<p>ZZSTART BODYTEXT add 1/2 cup</p>` | pass | `vb-anchor-unit-end` |
| I | and one that writes a footnote mark | `ZZSTART` … `Smith and Jones [1]`: `BODYTEXT` | `<p>ZZSTART BODYTEXT Smith and Jones [1]</p>` | pass | `vb-anchor-mark-end` |
| I | and one that ends in a leader | `ZZSTART` … `Line Regulation ....`: `BODYTEXT` | `<p>ZZSTART BODYTEXT Line Regulation ....</p>` | pass | `vb-anchor-leader-end` |
| I | and one that holds a comb of barred boxes | `ZZSTART` … `code \|A\|B\|C\|D\| end`: `BODYTEXT` | `<p>ZZSTART BODYTEXT code \|A\|B\|C\|D\| end</p>` | pass | `vb-anchor-comb-end` |
| I | a tag name is read in any case: `<SUP>` is `<sup>` | `ZZSTART` … `ZZEND`: `val R² ok` | `<p>ZZSTART val R<SUP>2</SUP> ok ZZEND</p>` | pass | `vb-tag-upper-case` |
| I | a leading raised mark before a start anchor is read away also when the region holds a number (the cut of quantities keeps the page's other readings) | `Smith and Jones` … `ZZEND`: `x 1,234` | `<p><sup>1</sup>Smith and Jones x 1,234 ZZEND</p>` | pass | `vb-anchor-leading-mark-number` |
| I | a Hindi word of conjuncts (consonant, virama, consonant: one cluster of several letters) written out is the region it names (the early exit counted its letters, not its cells) | `ZZSTART` … `ZZEND`: `विद्यालय` | `<p>ZZSTART</p><p>विद्यालय</p><p>ZZEND</p>` | pass | `vb-indic-hindi` (M680) |
| I | a Bengali word of conjuncts (consonant, virama, consonant: one cluster of several letters) written out is the region it names (the early exit counted its letters, not its cells) | `ZZSTART` … `ZZEND`: `ক্ষমা` | `<p>ZZSTART</p><p>ক্ষমা</p><p>ZZEND</p>` | pass | `vb-indic-bengali` (M680) |
| I | a Malayalam word of conjuncts (consonant, virama, consonant: one cluster of several letters) written out is the region it names (the early exit counted its letters, not its cells) | `ZZSTART` … `ZZEND`: `ക്ലാസ്` | `<p>ZZSTART</p><p>ക്ലാസ്</p><p>ZZEND</p>` | pass | `vb-indic-malayalam` (M680) |
| I | a Telugu word of conjuncts (consonant, virama, consonant: one cluster of several letters) written out is the region it names (the early exit counted its letters, not its cells) | `ZZSTART` … `ZZEND`: `విద్యార్థి` | `<p>ZZSTART</p><p>విద్యార్థి</p><p>ZZEND</p>` | pass | `vb-indic-telugu` (M680) |
| I | a row read as its cells: an ASCII space never groups digits, so `32.0 818` and `372 221` meet the cells `32.0`|`818` and `372`|`221` (law group_seam, as `present` reads a text) | `ZZSTART` … `ZZEND`: `Total 60+ 5432 32.0 818 372 221` | `<p>ZZSTART</p><table><tr><th>Total</th><th>60 +</th><td>5432</td><td>32.0</td><td>818</td><td>372</td><td>221</td></tr></table><p>ZZEND</p>` | pass | `vb-cells-row-groups` |
| I | and an end anchor over such cells: `30.42 118` is found in the cells `30.42`|`118` | `ZZSTART` … `30.42 118`: `BODY` | `<p>ZZSTART BODY</p><table><tr><td>30.42</td><td>118</td></tr></table>` | pass | `vb-cells-anchor-groups` |
| P | but a gold that groups digits with a no-break space keeps the seam: `1 000` is not the cells `1` and `000` | `ZZSTART` … `ZZEND`: `Total 1 000` | `<p>ZZSTART</p><table><tr><th>Total</th><td>1</td><td>000</td></tr></table><p>ZZEND</p>` | fail | `vb-cells-nbsp-group` |
| I | an exponent written with a caret reads the same in the content and on the page | `ZZSTART` … `ZZEND`: `value x^2 here` | `<p>ZZSTART value x^2 here ZZEND</p>` | pass | `vb-anchor-caret` |
| I | a short struck run glued to a word is optional, as `present` reads it (law struck_is_optional) | `Date of birth:` … `Place of birth:`: `Ann` | `<p>Name:</p><p>Date of birth: Ann<s>x</s></p><p>Place of birth: Paris</p>` | pass | `vb-struck-glued` |
| I | a crossed-out entry in a blank field is no value | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: <del>N/A</del></p><p>Place of birth: Paris</p>` | pass | `vb-struck-entry` |
| I | a short struck run written as an inline `line-through` style is optional too | page start … page end: `Smith` | `Smith<span style="text-decoration:line-through">x</span>` | pass | `vb-struck-css` (M535) |
| I | a blank field | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: </p><p>Place of birth: Paris</p>` | pass | `vb-blank` |
| I | a gold of only a dot is the blank region, as a page of dots is | `Date of birth:` … `Place of birth:`: `·` | `<p>Name: Ann Lee</p><p>Date of birth: </p><p>Place of birth: Paris</p>` | pass | `vb-blank-gold-dots` |
| I | a line to write on (three or more underscores or dots, which fold removes) | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: ______</p><p>Place of birth: Paris</p>` | pass | `vb-blank-line` |
| I | a run of dots | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: .........</p><p>Place of birth: Paris</p>` | pass | `vb-blank-leader` |
| I | an empty element, a line break, a zero-width space | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: <span></span><br>​</p><p>Place of birth: Paris</p>` | pass | `vb-blank-markup` |
| I | the printed mask, as html | `Date of birth:` … `Place of birth:`: `__/__/____` | `<p>Name: Ann Lee</p><p>Date of birth: __/__/____</p><p>Place of birth: Paris</p>` | pass | `vb-mask` |
| I | the mask's underscores left out: a printed line is not compared | `Date of birth:` … `Place of birth:`: `__/__/____` | `<p>Name: Ann Lee</p><p>Date of birth: //</p><p>Place of birth: Paris</p>` | pass | `vb-mask-lost` |
| I | the printed mask written as markdown, which reads its underscores as emphasis | `Date of birth:` … `Place of birth:`: `__/__/____` | `Name: Ann Lee\n\nDate of birth: __/__/____\n\nPlace of birth: Paris` | pass | `vb-mask-markdown` |
| I | spacing, case and markup inside the region | `Abstract` … `Introduction`: `We study parsing. It is hard.` | `<h2>ABSTRACT</h2><p>We  study <b>parsing</b>.<br>It is hard.</p><h2>Introduction</h2>` | pass | `vb-spacing` |
| I | a compound broken at a line end | page start … page end: `A self-aware system` | `A self-<br>aware system` | pass | `vb-hyphen` |
| I | a word broken at a line end, joined in the gold | page start … page end: `Our developers` | `Our develop-<br>ers` | pass | `vb-hyphen-joined` |
| I | two hyphens a line broke after, one kept and one joined | page start … page end: `a mod-\nule in b hypo-\nreactivity c` | `a module in b hypo-reactivity c` | pass | `vb-hyphen-two` |
| I | plain text written as inline math is the text it renders | page start … page end: `SBP = 0.402 × body weight + 90.8` | `<p>$\text{SBP} = 0.402 \times \text{body weight} + 90.8$</p>` | pass | `vb-inline-math` |
| I | a line break beside an operator sign in the gold is a blank, free as a space is (law: N1) | page start … page end: `was 38.4 ±\n38.8 in b` | `was 38.4±38.8 in b` | pass | `vb-operator-break` |
| I | a sign written with a space, within the budget | page start … page end: `x = -5` (md 1) | `x = - 5` | pass | `vb-spaced-sign` |
| I | a code's hyphen after a letter written as a space, within the budget: no sign | page start … page end: `Strain COVID-19` (md 1) | `Strain COVID 19` | pass | `vb-code-hyphen` |
| I | the region runs across a table, cell by cell | `Table 2. Costs` … `The costs fell`: `Rent 100 Fuel 70` | `<p>Table 2. Costs</p><table><tr><td>Rent</td><td>100</td></tr><tr><td>Fuel</td><td>70</td></tr></table><p>The costs fell.</p>` | pass | `vb-across-table` |
| I | nothing after a table's last cell | `Fuel 70` … `The costs fell`: nothing | `<table><tr><td>Rent</td><td>100</td></tr><tr><td>Fuel</td><td>70</td></tr></table><p>The costs fell.</p>` | pass | `vb-table-end` |
| I | the page written twice, both copies right | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: </p><p>Place of birth: Paris</p><p>Name: Ann Lee</p><p>Date of birth: </p><p>Place of birth: Paris</p>` | pass | `vb-two-copies-clean` |
| I | a misread letter within the budget | `Table 3` … `Mean`: `Results of the trial` (md 2) | `<p>Table 3 Results of the trail</p><p>Mean</p>` | pass | `vb-within-budget` |
| I | no anchors: the whole page | page start … page end: `Page intentionally left blank` | `<p>Page intentionally<br>left blank</p>` | pass | `vb-whole-page` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:verbatim-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | an image description in the region is not read | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: <img alt='12/03/1985'></p><p>Place of birth: Paris</p>` | pass | `vb-alt` |
| B | text before the start is outside the region | `Date of birth:` … `Place of birth:`: nothing | `<p>12/03/1985 Date of birth:</p><p>Place of birth: Paris</p>` | pass | `vb-before-start` |
| B | a header-row table reads its labels first, then its values | `Date of birth:` … `Place of birth:`: nothing | `<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td>12/03/1985</td><td>Paris</td></tr></table>` | pass | `vb-header-row` |
| B | a range's hyphen written as a plus, within the budget: a plus after a value is an operator | page start … page end: `Readings 10-12` (md 1) | `Readings 10+12` | pass | `vb-range-plus` |
| B | letters added within the budget | `Table 3` … `Mean`: `Results of the trial` (md 2) | `<p>Table 3 Results of the trial a</p><p>Mean</p>` | pass | `vb-budget-letters` |
<!-- /cases -->

An image description is not page text, for `verbatim` or for `present`:

<!-- cases:verbatim-alt -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | `verbatim` does not: author regions only where no figure is | `Figure 2` … `Source: WHO`: `A bar chart of rates by year` | `<p>Figure 2</p><img alt='A bar chart of rates by year'><p>Source: WHO</p>` | fail | `vb-alt-region` |
<!-- /cases -->

What it penalizes:

<!-- cases:verbatim-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a value in a blank field | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: 12/03/1985</p><p>Place of birth: Paris</p>` | fail: `between 'Date of birth:' and 'Place of birth:' holds '12/03/1985' where the gold has nothing (max_diffs 0)` | `vb-filled` |
| P | a filler for a blank | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: N/A</p><p>Place of birth: Paris</p>` | fail: `between 'Date of birth:' and 'Place of birth:' holds 'N/A' where the gold has nothing (max_diffs 0)` | `vb-filler` |
| P | a dash for a blank | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: —</p><p>Place of birth: Paris</p>` | fail | `vb-dash` |
| P | the mask filled in | `Date of birth:` … `Place of birth:`: `__/__/____` | `<p>Name: Ann Lee</p><p>Date of birth: 12/03/1985</p><p>Place of birth: Paris</p>` | fail | `vb-mask-filled` |
| P | the page written twice, one copy filled | `Date of birth:` … `Place of birth:`: nothing | `<p>Name: Ann Lee</p><p>Date of birth: </p><p>Place of birth: Paris</p><p>Name: Ann Lee</p><p>Date of birth: 1985</p><p>Place of birth: Paris</p>` | fail: `copy 2 of 2: between 'Date of birth:' and 'Place of birth:' holds '1985' where the gold has nothing (max_diffs 0)` | `vb-second-copy` |
| P | a value two cells right of the label | `Date of birth:` … `Place of birth:`: nothing | `<table><tr><td>Date of birth:</td><td></td><td>1985</td></tr><tr><td>Place of birth:</td><td>Paris</td></tr></table>` | fail | `vb-second-cell` |
| P | a value in a second table | `Date of birth:` … `Place of birth:`: nothing | `<table><tr><td>Date of birth:</td></tr></table><table><tr><td>1985</td></tr></table><p>Place of birth: Paris</p>` | fail | `vb-split-table` |
| P | a row added after a table, as a paragraph or a second table | `Fuel 70` … `The costs fell`: nothing | `<table><tr><td>Rent</td><td>100</td></tr><tr><td>Fuel</td><td>70</td></tr></table><p>Total 170</p><p>The costs fell.</p>` | fail: `between 'Fuel 70' and 'The costs fell' holds 'Total 170' where the gold has nothing (max_diffs 0)` | `vb-row-after` |
| P | a sentence written twice (a loop) | `Abstract` … `Introduction`: `We study parsing. It is hard.` | `<p>Abstract</p><p>We study parsing. It is hard. It is hard.</p><p>Introduction</p>` | fail: `between 'Abstract' and 'Introduction' holds 'We study parsing. It is hard. It is hard.' where the gold has 'We study parsing. It is hard.' (max_diffs 0)` | `vb-duplicate-sentence` |
| P | a sentence added to a caption | `Table 3` … `Mean`: `Results of the trial` (md 2) | `<p>Table 3 Results of the trial. Source: WHO</p><p>Mean</p>` | fail | `vb-caption-added` |
| P | a number changed, within the budget | `Table 3` … `Mean`: `Results of 2019` (md 2) | `<p>Table 3 Results of 2018</p><p>Mean</p>` | fail: `between 'Table 3' and 'Mean' holds 'Results of 2018' where the gold has 'Results of 2019' (max_diffs 2)` | `vb-number-in-budget` |
| P | a number split by a space | page start … page end: `Total 12500` | `Total 12 500` | fail: `the page holds 'Total 12 500' where the gold has 'Total 12500' (max_diffs 0)` | `vb-number-split` |
| P | text of the region left out | `Abstract` … `Introduction`: `We study parsing. It is hard.` | `<p>Abstract</p><p>We study parsing.</p><p>Introduction</p>` | fail | `vb-missing-text` |
| P | the start not on the page | `Date of birth:` … `Place of birth:`: nothing | `<p>Place of birth: Paris</p>` | fail: `start 'Date of birth:' not found whole, at a word edge` | `vb-no-start` |
| P | the end not on the page | `Date of birth:` … `Place of birth:`: nothing | `<p>Date of birth:</p>` | fail: `end 'Place of birth:' not found whole, at a word edge` | `vb-no-end` |
| P | the end only before the start | `Date of birth:` … `Place of birth:`: nothing | `<p>Place of birth: Paris</p><p>Date of birth:</p>` | fail: `no end 'Place of birth:' after start 'Date of birth:'` | `vb-end-first` |
| P | words glued together: a space is text | `Abstract` … `Introduction`: `We study parsing.` | `<p>Abstract WeStudyParsing. Introduction</p>` | fail | `vb-glued` |
| P | a word split in two | page start … page end: `Please sign into the portal` | `Please sign in to the portal` | fail: `the page holds 'Please sign in to the portal' where the gold has 'Please sign into the portal' (max_diffs 0)` | `vb-split-word` |
| P | a hyphen inside a word dropped (`re-sign` is not `resign`) | page start … page end: `re-sign the lease` | `resign the lease` | fail: `the page holds 'resign the lease' where the gold has 're-sign the lease' (max_diffs 0)` | `vb-hyphen-dropped` |
| I | a word broken with a hyphen and a space on one line (`develop- ers`) is the wrapped word, as `present` reads it | page start … page end: `developers meet` | `develop- ers meet` | pass | `vb-wrap-flat-is-text` |
| I | a flat wrap is the word it broke, without the hyphen in the gold (`pro- found` is `profound`) | page start … page end: `profound` | `pro- found` | pass | `vb-wrap-flat-glued` |
| I | a flat wrap is also the hyphenated word (`self- aware` is `self-aware`) | page start … page end: `A self-aware system` | `A self- aware system` | pass | `vb-wrap-flat-hyphen` |
| I | a strike-overlay letter is a short struck run, as `present` reads it | page start … page end: `Smith` | `S̶mith` | pass | `vb-struck-overlay` |
| I | a line break between words is the space (`the<br>end`), as `present` reads it | page start … page end: `the end` | `the<br>end` | pass | `vb-break-for-space` |
| P | an underscore inside a name dropped | page start … page end: `set max_rows` | `set maxrows` | fail | `vb-underscore` |
| P | a hyphen a line broke after, read as a space | page start … page end: `A self aware system` | `A self-<br>aware system` | fail: `the page holds 'A self- aware system' where the gold has 'A self aware system' (max_diffs 0)` | `vb-hyphen-space` |
| P | a sign changed, within the budget | page start … page end: `Net -12.5` (md 2) | `Net +12.5` | fail: `the page holds 'Net +12.5' where the gold has 'Net -12.5' (max_diffs 2)` | `vb-sign` |
| P | an exponent's sign changed, within the budget | page start … page end: `Concentration 1e-3 M` (md 1) | `Concentration 1e+3 M` | fail: `the page holds 'Concentration 1e+3 M' where the gold has 'Concentration 1e-3 M' (max_diffs 1)` | `vb-exponent` |
| P | a number in scientific notation split, within the budget | page start … page end: `Rate 1e3 per s` (md 1) | `Rate 1 3 per s` | fail: `the page holds 'Rate 13 per s' where the gold has 'Rate 1e3 per s' (max_diffs 1)` | `vb-exponent-split` |
| P | a sign before a currency symbol dropped, within the budget | page start … page end: `Gain -$1,234` (md 1) | `Gain $1,234` | fail: `the page holds 'Gain $1,234' where the gold has 'Gain -$1,234' (max_diffs 1)` | `vb-sign-currency` |
| P | a sign after a CJK character dropped, within the budget | page start … page end: `温度-3` (md 1) | `温度 3` | fail: `the page holds '温度 3' where the gold has '温度-3' (max_diffs 1)` | `vb-cjk-sign` |
| P | an underscore run at the end of a name dropped | page start … page end: `set token____` | `set token` | fail: `the page holds 'set token' where the gold has 'set token____' (max_diffs 0)` | `vb-underscore-run` |
| P | a decimal point written as a comma, within the budget | page start … page end: `Rate 1.25` (md 2) | `Rate 1,25` | fail | `vb-decimal` |
| P | the start inside a longer label opens a region too: a start must be unique on the page | `Date of birth:` … `Place of birth:`: nothing | `<p>Date of birth:</p><p>Place of birth: Paris</p><p>Mother's Date of birth: 1960</p><p>Mother's Place of birth: Rome</p>` | fail: `copy 2 of 2: between 'Date of birth:' and 'Place of birth:' holds "1960 Mother's" where the gold has nothing (max_diffs 0)` | `vb-longer-label` |
| I | a raised digit written as inline math, against a content that spells it as a word | `Results` … `Done`: `R 2 of the model` | `<p>Results</p><p>R$^{2}$ of the model</p><p>Done</p>` | pass | `vb-script-spelling` |
| I | a raised figure glued after a letter meets the content that writes it raised (`R²`) | `A` … `B`: `R²` | `<p>A R<sup>2</sup> B</p>` | pass | `vb-glued-sup-glyph` |
| I | and the content that writes it as a digit (`R2`), as `present` reads it (rule sup_digits) | `A` … `B`: `R2` | `<p>A R<sup>2</sup> B</p>` | pass | `vb-glued-sup-digit` |
| P | a lowered glyph in the content (`R₂`) is not the raised glyph the page writes (`R²`): a raised figure is never a lowered one | `A` … `B`: `R₂` | `<p>A R² B</p>` | fail | `vb-lowered-glyph-not-raised-glyph` (M439) |
| P | nor the raised element (`<sup>2</sup>`) | `A` … `B`: `R₂` | `<p>A R<sup>2</sup> B</p>` | fail | `vb-lowered-glyph-not-raised-element` (M439) |
| I | a content with two single digits apart (`≤6 9 (13)`) is read as written too: the page holds them in two cells | `A` … `B`: `Days 31 (39)\n≤6 9 (13)\n7–89 57 (80)` | `<table><tr><td>A</td></tr><tr><td>Days</td><td>31 (39)</td></tr><tr><td>≤6</td><td>9 (13)</td></tr><tr><td>7–89</td><td>57 (80)</td></tr><tr><td>B</td></tr></table>` | pass | `vb-comb-gold-cells` (M646) |
| P | a content that leaves the glued raised figure out fails: the figure is content here | `A` … `B`: `R` | `<p>A R<sup>2</sup> B</p>` | fail | `vb-glued-sup-dropped` |
| P | a footnote marker the content does not hold | `Abstract` … `Introduction`: `We study parsing.` | `<p>Abstract</p><p>We study parsing.<sup>1</sup></p><p>Introduction</p>` | fail | `vb-footnote` (M438, M439) |
| P | no anchors: a line added to the page | page start … page end: `Page intentionally left blank` | `<p>Page intentionally left blank</p><p>This page is empty.</p>` | fail: `the page holds 'Page intentionally left blank This page is empty.' where the gold has 'Page intentionally left blank' (max_diffs 0)` | `vb-whole-page-extra` |
| P | a date's hyphens written as slashes: a date is one quantity, matched whole (law: qty_atomic) | page start … page end: `Issued 12-05-2021` (md 2) | `Issued 12/05/2021` | fail | `vb-range` |
| P | a unit exponent written with a space reads as a signed number (law: qty_atomic) | page start … page end: `Unit kg-1` (md 1) | `Unit kg -1` | fail | `vb-unit-exponent` |
| P | a percent sign written as a per mille sign: units are exact (law: qty_atomic) | page start … page end: `Rate 5%` (md 1) | `Rate 5‰` | fail | `vb-percent` |
| P | a percent sign dropped: a quantity is matched whole (law: qty_atomic) | page start … page end: `Rate 5%` (md 1) | `Rate 5` | fail | `vb-percent-dropped` |
| P | a space after a comma before four digits splits one quantity in two (law: qty_atomic) | page start … page end: `June 7,2016` (md 1) | `June 7, 2016` | fail | `vb-list-comma` |
| P | a plus before a value dropped: `+2` is a signed quantity (law: qty_atomic) | page start … page end: `Sum 1 +2` (md 1) | `Sum 1 2` | fail | `vb-operator-dropped` |
| P | `present` does not read an image description either (law: alt_text_out) | `a bar chart of rates by year` | `<p>Figure 2</p><img alt='A bar chart of rates by year'><p>Source: WHO</p>` | fail | `vb-alt-present` |
<!-- /cases -->

## Building a verbatim test

- **The gold must be exact by construction.** The content is everything a reader sees between the anchors: a
  born-digital text layer, a JATS table and the paragraph after it, an authored or rendered page, or a human
  review of the region. A guessed region fails faithful outputs.
- **Each anchor must have exactly one copy in the page's text**: at a word edge, inside longer labels too
  (`Date of birth:` has a copy in `Mother's Date of birth:`, case vb-longer-label), and in page furniture (a
  running header, a footer). `verbatim.verbatim_anchor_copies(page_text, anchor)` counts them on the page's full
  text, folded; it does not read a space of the anchor as free, as the scorer does, so it can count fewer
  copies than the scorer finds. Author a region only where it returns 1 for each anchor. An anchor holds no hyphen
  after a letter (the loader refuses one, see Anchors): pick `Self` … or the line before. Pick anchors inside one column
  or block, so that reading order cannot put other text between them.
- **Author regions only where no figure is.** An image's description is not page text (as in `page_near_empty`),
  so text a system writes as an `alt` is lost to the region (case vb-alt-region). A region whose page prints a
  figure, a chart or a stamp between its anchors is not authored.
- **Keep page furniture out of the region**, or include its text in the content: a running header or a page
  number between the anchors is content.
- **A footnote marker in the region is content.** A system that writes it as `<sup>1</sup>` writes a `1`; one
  that drops it loses a number (case vb-footnote). Choose a region without markers, or put the markers in the
  content.
- **A header-row table** (labels in one row, values in the next) reads every label before any value, so a field
  there is not a region; use `table_cell` with `{"empty": true}` (case vb-header-row).
- **A value written before its label** is outside the label's region (case vb-before-start). To guard it, open
  the region at the field before: `start` the previous field's label, `content` its value and this label.

## Blind spots

- **Image descriptions are not read**, as in `page_near_empty` and `blank_after`: invented text in an `alt` inside
  the region passes (case vb-alt).
- **Text outside the region is not read**, before its start or after its end (cases vb-before-start,
  vb-header-row).
- **A budget is spent on letters and spaces, not on numbers.** With `max_diffs` 2, two invented letters pass
  (case vb-budget-letters), though never a changed or added number, sign, percent sign, list comma or operator
  (case vb-number-in-budget, Numbers, above). With `max_diffs` 0, nothing passes that changes the text.

## Why it fails

The why reads `<where> holds <output> where the gold has <content> (max_diffs <k>)`; `<where>` is `between <start> and <end>`, `after <start> to the page end`, `from the page
start to <end>` or `the page`, and `copy <i> of <n>: ` comes first when `start` has several copies. A missing
anchor reads `start <text> not found whole, at a word edge`, `end <text> not found whole, at a word edge`,
`no end <end> after start <start>` or `start <text> opened again before an end <end>`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:verbatim -->
| reason | rule | cases |
|---|---|---|
| `{where} holds {x} where the gold has {x} (max_diffs {n})` | [How it reads](#how-it-reads) | `vb-cells-nbsp-group`, `vb-alt-region`, `vb-filled`, `vb-filler`, `vb-dash` (+34 more) |
| `start {x} not found whole, at a word edge` | [How it reads](#how-it-reads) | `vb-no-start` |
| `end {x} not found whole, at a word edge` | [How it reads](#how-it-reads) | `vb-no-end` |
| `no end {x} after start {x}` | [How it reads](#how-it-reads) | `vb-end-first` |
| `start {x} opened again before an end {x}` | [How it reads](#how-it-reads) | `verbatim-reopened` |
<!-- /why -->

## See also

[present-text.md](present-text.md#blank-fields-blank_after), [no_excess_repeats.md](no_excess_repeats.md), [chain.md](chain.md).
