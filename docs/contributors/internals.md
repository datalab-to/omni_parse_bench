# Internals: how an output becomes the text the tests compare

This page gives the mechanics behind the test pages, in the order an output is processed: markdown to html, the text
view, the fold, the dollar reader, the edit budget, the hyphen rule, and the loader's checks. Each table is generated
from cases that CI runs ([how to read the tables](../scoring/README.md#how-to-read-the-tables)).

## From markdown to html

A system answers with `html` (and `blocks` for layout). A provider that returns markdown has it converted to html
by the harness (`markdown.to_html`) before scoring, so the scorer only sees html. Html a system writes itself is
not converted: a literal `**x**` in html stays visible text.

<!-- cases:internals-markdown -->
| rule | input | reads as | case |
|---|---|---|---|
| emphasis and code lose their markup | `` **Bold** *it* ~~del~~ `code` `` | `bold it del code` | `md-emphasis` |
| a list bullet is the list's, never text | `29. Item\n\n- bullet` | `item bullet` | `md-list` |
| an image is not text: its description is dropped (proposition: alt_text_out) | `![chart of sales](x.png)` | `""` | `md-image` |
| a pipe table with a separator row is a table | `\| A \| B \|\n\|---\|---\|\n\| 1 \| 2 \|` | `A \| B \| 1 \| 2` | `md-table` |
| without the separator row it is not | `\| A \| B \|\n\| 1 \| 2 \|` | `no table` | `md-no-separator` |
| amounts beside math stay in their cells | `\| a \| b \| c \|\n\|---\|---\|---\|\n\| $5 \| x_1 \| US$6 \|` | `a \| b \| c \| $5 \| x_1 \| US$6` | `md-amounts` |
<!-- /cases -->

## One reading in the code

The law is in [reader.md](../scoring/reader.md#one-reading). `omni_parse_bench.page.read(output)` returns the
output's `Reading` (`views.Html` with the facets as methods), built once; a test type's scorer takes it and
nothing else. A facet is a view of the one token stream (the reader's `Document`), never a parse of the page
inside the facet or the scorer. A fact a scorer needs that the `Reading` lacks is added to the reader as a facet,
with its law.

| facet | what it holds |
| --- | --- |
| `tokens` | the page's tokens, each with its cell, block, line and inline markup; the chain's readings are attributes of the one list |
| `drawn` | the characters a reader sees: none for an element that holds nothing, a blank or an invisible character |
| `prose` | the text a count of words reads: tables as text, no image description, no `<math>`, no math span, no footnote mark, a figure's caption only |
| `tables` | each table's grid: cells with row, column, spans, header and bold flags, text, markup and token range |
| `segments` | the text of the page's blocks and cells, by scope (`text` outside tables, `table` in them, `all`), a figure's caption but not its body; the base reading's with `base=True` |

`tests/laws/test_architecture.py::test_a_scorer_sees_the_page_only_through_its_reading` fails and names, by file
and line, every scorer module that imports a reader parser or string-grammar module (`htmltree`,
`htmltext`, `rawscan`, `itemmarks`, `wraps`, `charscripts`) or an html or markdown library, reads the `.html` of
an output, or calls a second reading (`reader.read`, `reader.visible_html`, `views.text`,
`views.html`, `chain.tokens_of_output`, `chain.unstruck`).

## The text view

`present`, `order` and `table_cell` read the html's tokens on the chain ([reader.md](../scoring/reader.md),
[chain.md](../scoring/chain.md)); `repeat` and `page_near_empty` read its *text view* (`views.html(output).text`), which the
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
| an image is not text: its description is dropped (proposition: alt_text_out) | `<p>See</p><img alt='Chart'>` | `see` | `view-alt` |
| `repeat` reads the text without descriptions | `<p>See</p><img alt='Chart'>` | `see` | `view-seen` |
<!-- /cases -->

A table cell is read the same way, on the cell alone; an image in it adds no text.

## The fold

There is one fold (`omni_parse_bench/reading/fold.py`, `fold.FOLD`): the Id to Text fold runs on the gold and on
the page's tokens before the chain compares them (`fold.fold_gap`), and `fold.fold_gap` / `fold.fold_case` / `fold.fold_chars` run the
same `FOLD` table on a plain string (with math spans projected first by `math/mathread.py`). The steps of `FOLD` run in this order: NFC composition; primes and CJK middle dots before NFKC;
compatibility forms unified (NFKC, keeping enclosed alphanumerics); Wingdings private-use boxes mapped; Malayalam legacy chillus composed; Arabic/Persian yeh and kaf unified by
joining position; invisible characters removed; checkboxes unified (ticks `✓` and crosses `✗` kept apart, neutral
checked boxes `☒`, unchecked `☐`; a `■ ◼ ●` starting a line with text becomes a bullet);
bullets are not folded (a list marker is a role the reader gives a line start, rule `bullet_free`, law "Skippable cells never break a match"); leaders removed (runs of 4 or more dots or dashes at a line end or before a number, `…` weighing 3;
`...` and `---` stay content; runs of 3+ underscores stay as fill lines; `***` folds only as a whole-line
thematic break); dash, quote, space, fraction-slash and arrow families unified, then two single quotes in a row
read as a double quote (TeX's ``` `` ``` and `''`, or a mixed pair `'’`, so an apostrophe next to a quote mark
reads as a double quote too: `Smiths'’` is `smiths"`); full-width compatibility punctuation made ASCII (`。` and `、` stay their own marks here; they equal `.` and `,` at Words only, in the match); look-alike symbols unified;
white space collapsed; NFKC repeated to a fixed point. A run of three single quotes reads its first two as the
double quote (`'''` is `"'`).

What the fold does not do belongs to the reader: a line-end hyphen is a `Wrap` token, a footnote marker (`[1]`,
`<sup>1</sup>`) is a `Mark` token, and a superscript digit or vulgar fraction after a digit (`1,240¹`, `1½`) is
read by the quantity scanner. The chain has no wrap across block breaks: the seam after a block-end hyphen is a
blank, charged like a cell seam (`wellknown` against `<p>well-</p><p>known</p>` costs 2, while `<p>well-<br>known</p>`
is a line wrap and costs nothing).

Math is read by `omni_parse_bench/math/katexread.py`, the one LaTeX reader (KaTeX, run in QuickJS, in `math/katex.py`; its
MathML walked once in `math/mmlwalk.py`): each command
reads as the character the equation test renders it as,
so `$\neg p$`, `$a \ne b$` and `$a \leqslant b$` read as `¬p`, `a≠b` and `a≤b`, and the text and equation tests
agree on what a command means. `\mbox`, `\texttt`, `\textsf`, `\textmd` and `\textup` read their words, as `\text`
does. The fold also unifies the slanted and double-line forms of ≤ and ≥ (⩽ ≦, ⩾ ≧), n-ary operators with their
binary ones (⨁ and ⊕, and the other four), the set relations ⫅ ⫆ ⫋ ⫌ with ⊆ ⊇ ⊊ ⊋, and ⊲ ⊳ with ◃ ▹. Left as they
were, on purpose: `\dots` and `\ldots` (three dots are an ellipsis, content; four or more at a line end or before
a number are a leader), `\circ` (a degree sign), `\preceq` and `\succeq` (≼ ≽, KaTeX's ⪯ ⪰) and `\diamond` (◊,
KaTeX's ⋄), so a gold in the other glyph does not match them (a blind spot), and `\xrightarrow{f}` (its arrow and
its label are left out).

White space may sit inside a leader run, and a `<br>` or a newline is white space (a dot/dash leader run does not
cross a newline or a block break). Runs of 3 or more underscores are fill lines, kept as bare underscores (a spaced
run closes up; underscores touching a letter or digit stay as written). See
[chain.md](../scoring/chain.md#underscores-and-leaders).

<!-- cases:internals-fold -->
| rule | input | reads as | case |
|---|---|---|---|
| math is read as text | `$c_{\text{MC}}$ and $$2 . 5 5$$` | `cmc and 2.55` | `fold-math` |
| a LaTeX symbol reads as its character | `$\neg p$ and $a \ne b$` | `¬p and a≠b` | `fold-math-symbol` |
| line-end hyphens stay in the fold (the reader reads them as `Wrap` tokens) | `develop- ers, Anglo- Saxon` | `develop- ers, anglo- saxon` | `fold-hyphen` |
| so does one between two words in capitals | `DEVELOP- ERS, RE- M` | `develop- ers, re- m` | `fold-hyphen-caps` |
| a block break is a space, not a hyphen join | `<p>Head-</p><p>quarters</p><p>develop-<br>ers</p>` | `head- quarters develop- ers` | `fold-hyphen-block` |
| a superscript digit folds by NFKC (the quantity reader sets it apart) | `1,240¹` | `1,2401` | `fold-superscript` |
| a vulgar fraction folds by NFKC (the quantity reader sets it apart from a leading digit) | `1½` | `11/2` | `fold-fraction` |
| a vulgar fraction alone | `¾` | `3/4` | `fold-fraction-alone` |
| compatibility forms (ligatures, full width, sub- and superscripts) | `ﬁnal １２ m² H₂O ½ №` | `final 12 m2 h2o 1/2 no` | `fold-nfkc` |
| zero-width and soft hyphen characters vanish | `a` U+200B `b a` U+00AD `b` | `ab ab` | `fold-invisible` |
| a `√` is the root sign, with an operand or without: never a tick or a box | `√ Done （ √ ） √2 √x √(a+b) √ 2` | `√ done ( √ ) √2 √x √(a+b) √ 2` | `fold-root-tick` |
| checkboxes become ☒ or ☐ (`⊠` is no part of the fold: the reader keys it by its neighbours) | `[x] Yes [ ] No ☑ ok ◼ ◻` | `☒ yes ☐ no ☒ ok ☒ ☐` | `fold-checkbox` |
| every listed glyph, bracket and Wingdings form is a box (ticks ✓ and crosses ✗ stay apart); a variation selector is dropped | `Q ✕ ❌ ⬛ ● [v] [☑] ✔️ ○ ▫ [_]` and U+F0FE | `q ✗ ✗ ☒ ☒ ☒ ☒ ✓ ☐ ☐ ☐ ☒` | `fold-checkbox-forms` |
| a bracket glued to a word or after an operator is code; `×` and `x` stay | `a[x] f[X] a = [] 2 × 3` | `a[x] f[x] a = [] 2 × 3` | `fold-checkbox-code` |
| bracketed footnote marks stay in the fold (the reader reads them as `Mark` tokens) | `Smith[1] and [12] Jones` | `smith[1] and [12] jones` | `fold-footnote` |
| runs of dots or dashes, fill underscores and mid-line asterisks stay in the fold (the chain reads a leader run as an optional cell) | `Name ........ 5 a --- b ___ c *** d` | `name .... 5 a --- b ___ c *** d` | `fold-leaders` |
| a fill line of underscores stops at a block break; a `<br>` closes up a spaced run | `<p>a _</p><p>__</p><p>b _<br>__ c</p>` | `a _ __ b ___ c` | `fold-leaders-block` |
| ideographic full stops before a number stay in the fold, as leaders do | `目次。。。。5 第一章｡｡｡8` | `目次。。。。5 第一章。。。8` | `fold-leader-cjk` |
| a dot run before a spaced digit stays, and the sign after it is kept | `Revenue ....... -4.8` | `revenue .... -4.8` | `fold-leader-sign` |
| two underscores are not a leader | `Name: __` | `name: __` | `fold-blank` |
| then two single quotes of any mix are a double quote, as TeX writes one | `` ``Yes'' '’No’' `` | `"yes" "no"` | `fold-tex-quote` |
| full-width compatibility punctuation becomes ASCII | `日本語．３％` | `日本語.3%` | `fold-cjk` (proposition: Each fold family folds exactly the set it names) |
| the ideographic full stop and comma stay marks of their own in the global fold: they equal `.` and `,` at folded only, in the match | `日本語。 3。5 3、500 3、5` | `日本語。 3。5 3、500 3、5` | `fold-cjk-ideographic` (proposition: Script punctuation equals its Latin counterpart at folded and differs at cased) |
| a raised dot that is not between two digits stays a raised dot (the quantity scan reads a leading one as a decimal) | `(·5) £·5 p<·05 (a)·1 A·1` | `(·5) £·5 p<·05 (a)·1 a·1` | `fold-middot-leading` (proposition: Each fold family folds exactly the set it names) |
| case is fully folded (`ß` is `ss`, laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased), but no letter is changed into others | `STRASSE straße Α` | `strasse strasse α` | `fold-case` |
| every Greek letter (including kappa) and every Greek word is kept as written, a final `ς` folds to `σ` (laws.md#ordinary-word-case-is-ignored-at-folded-and-exact-at-cased) | `NFκB ΝΟΡ Στρας aρi` | `nfκb νορ στρασ aρi` | `fold-greek` |
| the Arabic tatweel is removed | `كـتـاب` | `كتاب` | `fold-tatweel` |
| kept apart: diacritics, punctuation, currency, `**` | `naïve Mr. $5.00 **x**` | `naïve mr. $5.00 **x**` | `fold-kept` |
<!-- /cases -->

A `√` (U+221A) is a checked box (`☒`) when no operand follows it: nothing, a word after a space, or punctuation (`√ Done`, `（ √ ）`, a legend that prints a radical-shaped tick). It stays a root when an operand starts right after it (a letter, digit, `(`, `{`, `[`, `\`, `-`, `+`, `.` or another `√`: `√2`, `√x`, `√(a+b)`), or after spaces when a digit or a bracket does (`√ 2`, `√ 12 mg`, `√ (Yes)`, so a tick there stays a root). A `√` before a variable after a space (`√ x`) reads as a tick; write the root without the space. `√∞` and `√%` read as ticks.

A space is not removed by any retry: the chain charges a space between two letters or digits one edit, whichever
side lacks it, and frees a space beside punctuation or a symbol ([chain.md](../scoring/chain.md)).

## The dollar reader

A `$` is either a math delimiter or a currency sign. One reader (`omni_parse_bench/math/mathspans.py`) decides which
for both the text tests and the equation test. Its rules:

- a single-dollar span stays on one line (a block tag ends it, a `<br>` does not); `$$..$$` may span lines;
- neighboring dollars pair, so the words between two spans never become a span;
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
| neighboring dollars pair | `$a$ and $b$` | `a and b` | `dollar-pairs` |
| a price is a stray dollar | `costs $5 and $x^2$` | `costs $5 and x2` | `dollar-price` |
| two prices are not a span | `$92,000; Net +$60,000` | `$92,000; net +$60,000` | `dollar-two-prices` |
| on a tie the earlier dollar is the stray | `Cost $ and $ x $ now` | `cost $ and x now` | `dollar-tie` |
| a single-dollar span stops at a block | `<p>$a</p><p>b$</p>` | `$a b$` | `dollar-block` |
| a `<br>` does not stop it | `<p>$x<br>_1$</p>` | `x1` | `dollar-br` |
| plain symbols hugging their dollars are math | `$p < 0.05$` | `p<0.05` | `dollar-hug` |
| but not on its own | `$ ab $` | `$ ab $` | `dollar-pad-alone` |
| three bare words are prose, not math | `$the quick brown fox$` | `$the quick brown fox$` | `dollar-prose` |
| a dollar written as an entity is a dollar | `&#36;x^2&#36;` | `x2` | `dollar-entity` |
| an escaped dollar is not a delimiter | `x \$5 and \$6` | `x $5 and $6` | `dollar-escaped` |
| a `\(..\)` is not inside a dollar span | `$5.00 \(a_2\) $` | `$5.00 a2 $` | `dollar-paren` |
<!-- /cases -->

## The edit budget

A text claim's budget is `k = min(stored, rule)`, where `stored` is the test's `max_diffs` and `rule` comes from the page's conditions and the claim's length `G` in graphemes (CJK counted at half): `min(3, G // 25)` for a handwriting page, `min(2, G // 40)` for a degraded page, and 0 otherwise; a claim under 12 graphemes has budget 0.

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

The reader rule is `wrap_flat` ([reader.md](../scoring/reader.md#a-word-broken-at-a-line-end-rule-wrap_flat)). This section gives how each test uses it.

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
| `repeat` takes no edit budget: counting above a zero budget is undefined (proposition: Family 2 count) | repeat: content `ab` (md 1), count `""` | `refused` | `load-repeat-md` |
| `repeat` counts the copies at no edit (proposition: Repeat verdict rule agrees with present) | repeat: content `ab` (md 0), count `""` | `loads` | `load-repeat-md0` |
| an `order` test's args keep their own `max_diffs` (proposition: schema per-claim budgets) | order: before `abc` (md 1), after `abc` (md 0) | `loads` | `load-shared-md` |
| a gold that folds to nothing | present: content U+200B (md 0) | `refused` | `load-empty` |
| a latex gold that renders nothing | present: content `\quad` | `refused` | `load-latex-empty` |
<!-- /cases -->

A number gold must read as one number ([present-number.md](../scoring/present-number.md#how-the-gold-is-read)).

## One home per rule

Each rule lives in one place in the code, and everything else calls it. A character class is defined once in `reading/classes.py`, a fold mapping once in `reading/fold.py`, and the token grammar once in the reader (which includes the marker grammar that attaches a printed item number to the item it numbers). Test metadata is defined once in `scorers/unit_tests/schema.py`. The scorers compose `match`, `count` and `seq` over the reader's tokens and never read text themselves, so a change to a rule is one edit in one file. `tests/laws/test_architecture.py` checks this.

The concepts that more than one test type uses each have one home:

| concept | home |
|---|---|
| struck run | `reading/reader/htmltree.py` |
| leader (a run of dots, middle dots, ideographic stops or dashes) | `reading/leaders.py` and `reading/fold.py` |
| footnote mark | `reading/views.py` and the reader |
| wrap (a hyphen at a line end or flat) | `reading/reader/wraps.py` |
| comb | `reading/reader/combs.py` |
| look-alike | `reading/fold.py` |
| dash family, math-span delimiters | `reading/`, `chain/` and the math reader `math/` |

Text is normalized (`casefold`, `lower`, `unicodedata.normalize`, `str.translate`) only in `reading/`, `chain/` and `math/`; every other module calls the reader's fold, so no test type folds text its own way. A number that sets a cap of one of these concepts (a leader's run length, a mark's characters, a wrap or comb width) is a named constant in the concept's home module and is used from there, never typed at the place of use.
