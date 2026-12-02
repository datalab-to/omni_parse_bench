# Internals: how an output becomes the text the tests compare

This page gives the mechanics behind the test pages, in the order an output is processed: markdown to html, the text
view, the fold, the dollar reader, the edit budget, the hyphen rule, and the loader's checks. Each table is generated
from cases that CI runs ([how to read the tables](README.md#how-to-read-the-tables)).

## From markdown to html

A system answers with `html` (and `blocks` for layout). A provider that returns markdown has it converted to html
by the harness (`markdown.to_html`) before scoring, so the scorer only sees html. Html a system writes itself is
not converted: a literal `**x**` in html stays visible text.

<!-- cases:internals-markdown -->
| rule | input | reads as | case |
|---|---|---|---|
| emphasis and code lose their markup | `` **Bold** *it* ~~del~~ `code` `` | `bold it del code` | `md-emphasis` |
| a list marker stays as text | `29. Item\n\n- bullet` | `29. item - bullet` | `md-list` |
| an image is not text: its description is dropped (law: alt_text_out) | `![chart of sales](x.png)` | `""` | `md-image` |
| a pipe table with a separator row is a table | `\| A \| B \|\n\|---\|---\|\n\| 1 \| 2 \|` | `A \| B \| 1 \| 2` | `md-table` |
| without the separator row it is not | `\| A \| B \|\n\| 1 \| 2 \|` | `no table` | `md-no-separator` |
| amounts beside math stay in their cells | `\| a \| b \| c \|\n\|---\|---\|---\|\n\| $5 \| x_1 \| US$6 \|` | `a \| b \| c \| $5 \| x_1 \| US$6` | `md-amounts` |
| a math span may cross a pipe | `\| a \| b \|\n\|---\|---\|\n\| $x_1 \| y$ \|` | `a \| b \| $x_1 \| y$ \| (empty)` | `md-math-cell` |
<!-- /cases -->

## The text view

`present`, `order`, `table_cell` and `verbatim` read the html's tokens on the chain ([reader.md](reader.md),
[chain.md](chain.md)); `repeat` and `page_near_empty` read its *text view* (`views.html(output).text`), which the
cases below show. The equation test takes its dollar and bracket spans from the text view and MathML and
environments from the html. The text view is the html with these rewrites, in order.

1. `<math>` becomes `$..$` (from its TeX annotation; MathML without one reads as its text).
2. An item of an ordered list gets no number: the number a browser draws is not text the page printed, so
   a gold `3. X` fails on a page that prints no `3.`.
3. Checkboxes become `☒` or `☐`; an `<input>` shows its value.
4. An image is not text: its `alt` text is dropped (the reader's `alt_text_out`), and so is a markdown image's
   description.
5. Comments, `<script>`, `<style>`, `<head>` and `<title>` are removed.
6. `<sup>` becomes a space, so a footnote marker never joins the number before it; `</sup>` becomes a space
   before a number (a digit, or a sign or point and a digit), so a marker never joins the number after it.
7. Block tags (paragraphs, cells, rows, lists, headings) end a line with a block break, which reads as a space
   but which stops a leader run; `<br>` and other tags become a space or nothing, so `<sub>` text joins
   its word.
8. Entities are unescaped.

<!-- cases:internals-views -->
| rule | input | reads as | case |
|---|---|---|---|
| tags are dropped | `<p><b>Total</b> <i>Due</i></p>` | `total due` | `view-tags` |
| `<sub>` text joins its word | `<p>H<sub>2</sub>O</p>` | `h2o` | `view-sub` |
| `<sup>` is set apart by a space | `<p>1,240<sup>1</sup></p>` | `1,240 1` | `view-sup` |
| so is `</sup>` before a number | `<p><sup>1</sup>-4.8 and x<sup>2</sup>y</p>` | `1 -4.8 and x 2y` | `view-sup-before` |
| an ordered list item gets no number | `<ol start='3'><li>Item</li></ol>` | `item` | `view-ol` |
| an input shows its value | `<p>Name: <input value='Bob'></p>` | `name: bob` | `view-input` |
| a checkbox is a box glyph | `<p><input type=checkbox checked> Yes</p>` | `☒ yes` | `view-checkbox` |
| scripts, styles, comments and `<head>` are not text | `<head><title>T</title></head><script>x</script><!-- c --><p>Body</p>` | `body` | `view-hidden` |
| a table reads cell by cell, row by row | `<table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table>` | `a b c` | `view-cells` |
| an image is not text: its description is dropped (law: alt_text_out) | `<p>See</p><img alt='Chart'>` | `see` | `view-alt` |
| `repeat` reads the text without descriptions | `<p>See</p><img alt='Chart'>` | `see` | `view-seen` |
<!-- /cases -->

A table cell is read the same way, on the cell alone; an image in it adds no text.

## The fold

The Id to Text fold (`fold.FOLD`) runs on the gold and on the page's tokens before the chain compares them;
`normalize.fold` is the same fold on a plain string (the loader's length check, `repeat`, and the cases below),
with the case of words folded too. The steps run in this order: math spans read as text; a line-end hyphen joined before a lowercase letter or between two words in
capitals; a superscript digit after
a digit set apart; compatibility forms unified (NFKC) and invisible characters removed; checkboxes unified;
footnote brackets and line-start bullets removed; leaders removed (runs of 3 or more dots, ideographic full stops
`。` among them, even though full-width punctuation is made ASCII only later); dash, quote, space and arrow
families unified, then two single quotes in a row read as a double quote (TeX's ``` `` ``` and `''`, or a mixed
pair `'’`, so an apostrophe next to a quote mark reads as a double quote too: `Smiths'’` is `smiths"`); full-width punctuation made ASCII; a decimal middle dot made a point; spacing collapsed;
lowercase. A run of three single quotes reads its first two as the double quote (`'''` is `"'`).

Math is read by pylatexenc, plus a table of symbols it leaves out (`omni_parse_bench/math/texsymbols.py`): each command
there reads as the character the equation test renders it as, so `$\neg p$`, `$a \ne b$` and `$a \leqslant b$` read
as `¬p`, `a≠b` and `a≤b`, and the text and equation tests agree on what a command means. `\mbox`, `\texttt`,
`\textsf`, `\textmd` and `\textup` read their words, as `\text` does. The fold also unifies the slanted and
double-line forms of ≤ and ≥ (⩽ ≦, ⩾ ≧), n-ary operators with their binary ones (⨁ and ⊕, and the other four), the
set relations ⫅ ⫆ ⫋ ⫌ with ⊆ ⊇ ⊊ ⊋, and ⊲ ⊳ with ◃ ▹. Left as they were, on purpose: `\dots` and `\ldots` (dots are
leaders: `...` and `…` fold to a space on both sides), `\circ` (a degree sign), `\preceq` and `\succeq` (≼ ≽, KaTeX's ⪯ ⪰)
and `\diamond` (◊, KaTeX's ⋄), so a gold in the other glyph does not match them (a blind spot), and `\xrightarrow{f}`
(its arrow and its label are left out).

White space may sit inside a leader run, and a `<br>` or a newline is white space. A block break (the end of a
paragraph, cell or other block tag) is not: a leader run stops at it. For a line-end hyphen a block break is a
line break like any other, so the hyphen joins across it: outputs that write one paragraph per printed line
(`<p>Head-</p><p>quarters</p>`) rely on it. A text that ends in a hyphen before a paragraph that starts with
a lowercase letter is then read joined (`well-` before `known` reads `wellknown`).

This join is the plain-string fold's only. The chain, which every text test reads, has no wrap across blocks: the
seam after a block-end hyphen is a blank, charged like a cell seam. So `wellknown` against
`<p>well-</p><p>known</p>` costs 2 (it fails at one edit), `well-known` and `well known` cost 1, and `well- known`
costs nothing; a `<br>` after the hyphen is a line wrap, so `wellknown` against `<p>well-<br>known</p>` costs nothing.

The chain applies a narrower leader law than this plain-string fold: on the chain a leader is a run of 4 or more dots
(`…` counts 3) or of 3 or more dashes, at a line or cell end or before a number; a shorter run, or one between two
words, is content ([present-text.md](present-text.md)).

<!-- cases:internals-fold -->
| rule | input | reads as | case |
|---|---|---|---|
| math is read as text | `$c_{\text{MC}}$ and $$2 . 5 5$$` | `cmc and 2.55` | `fold-math` |
| a LaTeX symbol reads as its character | `$\neg p$ and $a \ne b$` | `¬p and a≠b` | `fold-math-symbol` |
| a line-end hyphen before a lowercase letter joins; a capital after a word in mixed case keeps it | `develop- ers, Anglo- Saxon` | `developers, anglo- saxon` | `fold-hyphen` |
| so does one between two words in capitals | `DEVELOP- ERS, RE- M` | `developers, rem` | `fold-hyphen-caps` |
| a block break is a line break for a hyphen: it joins, as a `<br>` does | `<p>Head-</p><p>quarters</p><p>develop-<br>ers</p>` | `headquarters developers` | `fold-hyphen-block` |
| a superscript digit after a digit is set apart | `1,240¹` | `1,240 1` | `fold-superscript` |
| a vulgar fraction after a digit is set apart | `1½` | `1 1/2` | `fold-fraction` |
| a vulgar fraction alone | `¾` | `3/4` | `fold-fraction-alone` |
| compatibility forms (ligatures, full width, sub- and superscripts) | `ﬁnal １２ m² H₂O ½ №` | `final 12 m2 h2o 1/2 no` | `fold-nfkc` |
| zero-width and soft hyphen characters vanish | `a` U+200B `b a` U+00AD `b` | `ab ab` | `fold-invisible` |
| a `√` with no operand is a tick (a checked box); with an operand it is a root | `√ Done （ √ ） √2 √x √(a+b) √ 2` | `☒ done ( ☒ ) √2 √x √(a+b) √ 2` | `fold-root-tick` |
| checkboxes become ☒ or ☐ (`⊠`, a maths operator, stays as written) | `[x] Yes [ ] No ☑ ok ⊠ ◼ ◻` | `☒ yes ☐ no ☒ ok ⊠ ☒ ☐` | `fold-checkbox` |
| every listed glyph, bracket and Wingdings form is a box; a variation selector is dropped | `Q ✕ ❌ ⬛ ● [v] [☑] ✔️ ○ ▫ [_]` and U+F0FE | `q ☒ ☒ ☒ ☒ ☒ ☒ ☒ ☐ ☐ ☐ ☒` | `fold-checkbox-forms` |
| a ■ ◼ ● that opens a line with text is a bullet, unless the line has another box | `■ Optional\n■ Yes ☐ No` | `optional ☒ yes ☐ no` | `fold-checkbox-bullet` |
| a bracket glued to a word or after an operator is code; `×` and `x` stay | `a[x] f[X] a = [] 2 × 3` | `a[x] f[x] a = [] 2 × 3` | `fold-checkbox-code` |
| a bracketed footnote marker becomes a spaced number | `Smith[1] and [12] Jones` | `smith 1 and 12 jones` | `fold-footnote` |
| a bullet starting a line goes; one inside a line stays | `• one • two` | `one • two` | `fold-bullet` |
| runs of 3 or more dots, dashes, `_`, `=`, `*` become a space | `Name ........ 5 a --- b ___ c *** d` | `name 5 a b c d` | `fold-leaders` |
| a leader run stops at a block break; a `<br>` does not stop it | `<p>a _</p><p>__</p><p>b _<br>__ c</p>` | `a _ __ b c` | `fold-leaders-block` |
| a run of 3 or more ideographic full stops is a leader too | `目次。。。。5 第一章｡｡｡8` | `目次 5 第一章 8` | `fold-leader-cjk` |
| a dash run before a spaced digit keeps its sign | `Revenue ....... -4.8` | `revenue -4.8` | `fold-leader-sign` |
| two underscores are not a leader | `Name: __` | `name: __` | `fold-blank` |
| dash, quote, space and arrow families | `a–b a−b it’s «hi» a`(nbsp)`b ⇒` | `a-b a-b it's "hi" a b →` | `fold-typography` |
| then two single quotes of any mix are a double quote, as TeX writes one | `` ``Yes'' '’No’' `` | `"yes" "no"` | `fold-tex-quote` |
| full-width punctuation becomes ASCII | `日本語。３％` | `日本語.3%` | `fold-cjk` |
| a middle dot between digits is a decimal point; `⋅` is not | `2·3 2⋅3` | `2.3 2⋅3` | `fold-middot` |
| a leading raised decimal folds unless a letter, digit or closing bracket comes before it | `(·5) £·5 p<·05 (a)·1 A·1` | `(.5) £.5 p<.05 (a)·1 a·1` | `fold-middot-leading` |
| case is folded, but no letter is changed into others | `STRASSE straße Α` | `strasse straße α` | `fold-case` |
| a Greek look-alike inside a word with an ASCII Latin letter is that letter; an all-Greek word is kept | `NFκB ΝΟΡ Στρας` | `nfkb νορ στρας` | `fold-greek` |
| the Arabic tatweel is removed | `كـتـاب` | `كتاب` | `fold-tatweel` |
| kept apart: diacritics, punctuation, currency, `**` | `naïve Mr. $5.00 **x**` | `naïve mr. $5.00 **x**` | `fold-kept` |
<!-- /cases -->

A `√` (U+221A) is a checked box (`☒`) when no operand follows it: nothing, a word after a space, or punctuation (`√ Done`, `（ √ ）`, a legend that prints a radical-shaped tick). It stays a root when an operand starts right after it (a letter, digit, `(`, `{`, `[`, `\`, `-`, `+`, `.` or another `√`: `√2`, `√x`, `√(a+b)`), or after spaces when a digit or a bracket does (`√ 2`, `√ 12 mg`, `√ (Yes)`, so a tick there stays a root). A `√` before a variable after a space (`√ x`) reads as a tick; write the root without the space. `√∞` and `√%` read as ticks.

A space is not removed by any retry: the chain charges a space between two letters or digits one edit, whichever
side lacks it, and frees a space beside punctuation or a symbol ([chain.md](chain.md)).

## The dollar reader

A `$` is either a math delimiter or a currency sign. One reader (`omni_parse_bench/math/mathspans.py`) decides which
for both the text tests and the equation test. Its rules:

- a single-dollar span stays on one line (a block tag ends it, a `<br>` does not); `$$..$$` may span lines;
- neighbouring dollars pair, so the words between two spans never become a span;
- no dollar span holds a `\(..\)` span, or part of one: the dollars on either side of it are left over or pair
  elsewhere, so both kinds of test read the `\(..\)` as its own span. A `\(` whose `\)` comes only after a dollar
  is a stray, and the dollars pair as if it were not there;
- a dollar left over is currency; a dollar before a digit is the cheapest to leave over, and on a tie the earliest
  is left;
- a pair is math when its body has LaTeX markup, is one to three letters, is spaced digits, or is plain symbols
  touching both dollars; it is not math when it is two prices, a form blank (`__`) or prose (three bare words);
- a span longer than 120 characters or with more than 4 rendered spaces is math, but left as written;
- padding (`$ x $`) counts as math only on a page that pads its math elsewhere.

<!-- cases:internals-dollars -->
| rule | input | reads as | case |
|---|---|---|---|
| neighbouring dollars pair | `$a$ and $b$` | `a and b` | `dollar-pairs` |
| a price is a stray dollar | `costs $5 and $x^2$` | `costs $5 and x2` | `dollar-price` |
| two prices are not a span | `$92,000; Net +$60,000` | `$92,000; net +$60,000` | `dollar-two-prices` |
| on a tie the earlier dollar is the stray | `Cost $ and $ x $ now` | `cost $ and x now` | `dollar-tie` |
| a single-dollar span stops at a block | `<p>$a</p><p>b$</p>` | `$a b$` | `dollar-block` |
| a `<br>` does not stop it | `<p>$x<br>_1$</p>` | `x1` | `dollar-br` |
| plain symbols hugging their dollars are math | `$p < 0.05$` | `p < 0.05` | `dollar-hug` |
| padded symbols are not | `$p < 0.05 $` | `$p < 0.05 $` | `dollar-padded` |
| a padded word is math on a page that pads its math | `$ ab $ and $ x_1 $` | `ab and x1` | `dollar-pad-page` |
| but not on its own | `$ ab $` | `$ ab $` | `dollar-pad-alone` |
| three bare words are prose, not math | `$the quick brown fox$` | `$the quick brown fox$` | `dollar-prose` |
| a dollar written as an entity is a dollar | `&#36;x^2&#36;` | `x2` | `dollar-entity` |
| an escaped dollar is not a delimiter | `x \$5 and \$6` | `x \$5 and \$6` | `dollar-escaped` |
| a `\(..\)` is not inside a dollar span | `$5.00 \(a_2\) $` | `$5.00 a2 $` | `dollar-paren` |
<!-- /cases -->

## The edit budget

`max_diffs` counts edits on the gold, and must be below its folded length. Every text matcher counts them the same
way, on the chain: a grapheme cluster substituted, inserted or deleted is one edit, and so are two adjacent ones
swapped (optimal string alignment: no stretch is edited twice). A match starts and ends at word edges, and an edit
that touches a quantity costs more than any budget. `present` and `order` look for a window of the page within
`max_diffs` edits; `table_cell` compares the whole cell. Three letters inserted into `lorem ipsum dolor sit amet`
need `max_diffs` 3, and a letter moved three places needs 2.

Measured on random strings (present's verdicts are judged against a plain dynamic program of the edit distance to
the whole word the edits made, an adjacent swap one edit):

<!-- cases:internals-edits -->
| rule | input | reads as | case |
|---|---|---|---|
| 1 random edit, no adjacent swap, `max_diffs` 1 | 4,000 random needles, seed 1 | `3050 cases, 0 passed above budget, 0 failed within budget` | `edits-1` |
| 1 random edit, with adjacent swap, `max_diffs` 1 | 4,000 random needles, seed 1 | `1021 cases, 0 passed above budget, 0 failed within budget` | `edits-1-swap` |
| 2 random edits, no adjacent swap, `max_diffs` 2 | 4,000 random needles, seed 1 | `2229 cases, 0 passed above budget, 0 failed within budget` | `edits-2` |
| 2 random edits, with adjacent swap, `max_diffs` 2 | 4,000 random needles, seed 1 | `1782 cases, 0 passed above budget, 0 failed within budget` | `edits-2-swap` |
<!-- /cases -->

## The hyphen rule

The reader rule is `wrap_flat` ([reader.md](reader.md#a-word-broken-at-a-line-end-rule-wrap_flat)). This section gives how each test uses it.

A word broken at a line end (`develop- ers`) is read joined (the chain's wrap law) when a lowercase letter follows, in every test.
It is joined too when the letters before the hyphen and the letters after the break are all capitals (a heading
in capitals, `DEVELOP- ERS`), so the same words fold the same in upper case and in lower case. A capital after a
word in lower or mixed case keeps the hyphen (`Anglo- Saxon`), and so does a digit after it. The compound fallback below is exact: a compound broken this way that also needs an
edit elsewhere fails, in capitals as in lower case. As in lower case, a text that ends at the hyphen of a word
the page goes on to break (`ANGLO-` before `ANGLO- SAXON`) no longer matches once the page continues it.

A hyphenated compound broken the same way (`self- aware` for `self-aware`) is accepted too: a hyphen a line broke
after, on the page or in the gold, may be read kept or dropped, exactly, without spending edits. `present`,
`order` and `table_cell` read it on the chain (`table_cell` on the whole cell). `repeat` tries it only where its own
count fails (`hyphenation.py`): each copy is counted once, whether read with or without its hyphen, so a page that
writes the word once whole and once broken holds two copies. The reading only adds a way to pass: a test that
passes without it passes with it.

<!-- cases:internals-hyphen -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | `present`: kept or dropped hyphen, either reading | `self-aware` | `self- aware` | pass | `hyph-present` |
| I | `order`: the same fallback, for the pair | `self-aware` before `ZZZ` | `<p>self- aware</p><p>ZZZ</p>` | pass | `hyph-order` |
| I | `repeat`: the same fallback, for the count | `self-aware` ×1 | `self- aware` | pass | `hyph-repeat` |
| I | `table_cell`: the same fallback, for each cell | `self-aware` | `<table><tr><td>self- aware</td></tr></table>` | pass | `hyph-cell` |
| I | a gold that holds the break passes on the word whole | `self- aware` before `ZZZ` | `<p>self-aware</p><p>ZZZ</p>` | pass | `hyph-gold` |
| I | `repeat`: a copy whole and a copy broken are two copies | `self-aware` ×2 | `<p>self-aware</p><p>self- aware</p>` | pass | `hyph-repeat-both` |
| P | `repeat`: each copy counts once, read with or without its hyphen | `self-aware` ×2 | `self- aware` | fail | `hyph-repeat-once` |
| P | `table_cell`: the fallback matches the whole cell, exactly | `self-aware` | `<table><tr><td>self- awre</td></tr></table>` | fail | `hyph-cell-whole` |
| P | an unspaced hyphen is never optional | `develop-ers` | `developers` | fail | `hyph-unspaced` |
<!-- /cases -->

## What a gold must be to load

The dataset is checked when it is read; a test that breaks these rules is refused, so none is in the dataset.

<!-- cases:internals-loader -->
| rule | input | reads as | case |
|---|---|---|---|
| `max_diffs` must be below the folded length | present: content `ab` (md 2) | `refused` | `load-md-max` |
| one edit on two characters | present: content `ab` (md 1) | `loads` | `load-md-ok` |
| `repeat` takes no edits | repeat: content `ab` (md 1) | `refused` | `load-repeat-md` |
| an `order` test's args keep their own `max_diffs` (law: schema per-claim budgets) | order: before `abc` (md 1), after `abc` (md 0) | `loads` | `load-shared-md` |
| a gold that folds to nothing | present: content U+200B (md 0) | `refused` | `load-empty` |
| a latex gold that renders nothing | present: content `\quad` | `refused` | `load-latex-empty` |
<!-- /cases -->

A number gold must read as one number ([present-number.md](present-number.md#how-the-gold-is-read)).
