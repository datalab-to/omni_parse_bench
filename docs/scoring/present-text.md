# `present` with a text arg

<!-- summary:text -->
This test asks whether a string appears somewhere in the page's text.

**Passes:** gold `Total Due`, output `TOTAL due` (case `text-case`).

**Fails:** gold `Total`, output `Totel`: one changed letter, and no edit to spend (case `text-changed`).

- **Free:** letter case, bold, italic and strike tags, dash and quote variants, ligatures, full-width digits, leader dots, a footnote mark glued to the end of a word (set off by a blank, a superscript run is text), a word broken at a line end.
- **Costs an edit:** each substituted, inserted or dropped character within the test's `max_diffs`; two swapped letters are one edit (case `text-transposition`), and so is a space dropped between two letters (case `text-spacing`).
- **Always fails:** a changed number, sign or unit, at any budget (cases `num-fuzzy-digit`, `txt-sign-lost`, `text-budget-unit`), and a string found only in an image description (case `text-alt`).
<!-- /summary -->

**Asks:** this string appears somewhere in the page's text (a form label followed by nothing is the `blank_field` type: [Blank fields](#blank-fields-blank_field)). 

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.present_text -->3,684<!-- /count -->.

## How it reads

The test reads the gold and the page on the chain at folded ([README](README.md#terms),
[chain.md](chain.md)) and looks for a window of the page within `max_diffs` edits of the gold (a grapheme
cluster substituted, inserted or deleted, or two adjacent ones swapped, is one edit). A window starts and ends at
word edges; a space between two letters or digits costs one edit, whichever side lacks it; a quantity (`$5.00`,
`4.8%`, `10kg`) matches only its own spelling; a hyphen at a line end may be read kept or dropped. A leader (a run of dots, dashes or equals signs at a line or cell end or before a number) is layout; a
shorter run is content; between two words a run of four or more dots is the gold's blank ([chain.md](chain.md#underscores-and-leaders)). The test does not ask where the string is or what element
holds it. Image descriptions (`alt`) are not page text, and a window may run across adjacent cells of one table
row ([internals.md](../contributors/internals.md#the-text-view)).

Case is folded, unless the arg sets `exact_case`: then the same search runs at cased, which keeps the case of
words (every other fold still applies), so `iPhone` does not pass for `iphone`
(cases `text-exact-case`, `text-exact-case-line-hyphen-wrong`) and does pass in its case through every other
difference (cases `text-exact-case-kept`, `text-exact-case-folds`, `text-exact-case-line-hyphen`). With edits
to spend, a changed letter's case costs one, so `exact_case` and a `max_diffs` above 0 exclude each other and the loader refuses the pair.
The names of TeX commands in an inline math span are case-sensitive (`\partial` is not `\PARTIAL`, which no command is): a page in another case keeps the case of its math (relation M15a, over text outside `$..$`).

## Rules

What the test ignores:

<!-- cases:text-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | letter case | `Total Due` | `TOTAL due` | pass | `text-case` |
| I | dash family (hyphen, en dash, minus) | `a-b` | `a–b` | pass | `text-dash` |
| I | Arabic yeh in the middle of a word, drawn as the Persian one | `بسيار` | `بسیار` | pass | `text-arabic-yeh-initial` (proposition: Matching obeys the same propositions across every Unicode script) |
| P | Arabic yeh at the end of a word, which has dots the Persian one lacks | `زيادي` | `زیادی` | fail | `text-arabic-yeh-final` |
| P | the Hebrew gershayim is a mark of its own, not the ASCII double quote (principle: the fold never changes which character is written) | `צה"ל` | `צה"ל` against `צה״ל` (U+05F4) | fail | `text-gershayim-kept` (proposition: Each fold family folds exactly the set it names) |
| I | combining strike overlay on each letter (U+0336) | `the total due` | `the total due` with U+0336 after each letter of `total` | pass | `text-overlay-strike` |
| I | combining short stroke overlay (U+0335) | `the total due` | `the total due` with U+0335 after each letter of `total` | pass | `text-overlay-short-strike` |
| I | combining low line (U+0332) | `the total due` | `the total due` with U+0332 after each letter of `total` | pass | `text-overlay-underline` |
| I | a glued run of four superscript glyphs after a name is a mark | `Smith` | `<p>Smith⁴⁵⁶⁷</p>` | pass | `text-sup-glyph-long` |
| I | a spaced run after a number is a word: its case folds at folded (`775 nm` is `775 NM`) | `775 nm` | `<p>775 NM</p>` | pass | `text-unit-caps-lower` |
| I | a spaced run after a number is a word: its case folds at folded (`775 nm` is `775 nM`) | `775 nm` | `<p>775 nM</p>` | pass | `text-unit-mixed-case` |
| P | a minus after a blank is a sign: the page without it is another number (`I -5`, `I5`) | `I -5` | `<p>I5</p>` | fail | `text-sign-after-blank-dropped` |
| P | the same after a word that is no unit | `go -5` | `<p>go5</p>` | fail | `text-sign-after-blank-word` |
| I | a fill run of underscores between two words of the gold is no text, as the page's is none | `Code Postal _____ Commune :` | `<p>Code Postal Commune :</p>` | pass | `text-gold-fill-run` |
| I | footnote mark in `<sup>` inside the string | `Smith and Jones` | `<p>Smith<sup>1</sup> and Jones</p>` | pass | `text-sup-inside` |
| I | a signed exponent after two one-letter units joined by a blank, written superscript (proposition: unit exponent) | `g L−1` | `<p>g L<sup>−1</sup></p>` | pass | `text-unit-exponent-raised` (M317) |
| I | the same exponent written with superscript glyphs | `g L−1` | `g L⁻¹` | pass | `text-unit-exponent-glyph` |
| P | a superscript run is one atom: a longer caret exponent is another exponent | `x²` | `<p>x^23</p>` | fail | `text-raised-longer-caret` |
| P | a longer run of superscript glyphs is another exponent | `x²` | `<p>x²³</p>` | fail | `text-raised-longer-glyph` (M688) |
| P | ...and an edit to spend does not make the run's later glyph a free cell (a digit inserted after the matched exponent is an edit to a number) | `x²` (md 1) | `<p>x²³</p>` | fail | `text-raised-longer-glyph-edit` (M593) |
| P | ...the same for a longer caret exponent | `x^2` (md 1) | `<p>x^23</p>` | fail | `text-raised-longer-caret-edit` (M593) |
| P | a bare caret takes the maximal run of digits and letters: `x^2x` is `x` raised to `2x` | `x²` | `<p>x^2x</p>` | fail | `text-raised-letter-caret` |
| I | a footnote mark glued to a word and a dash is a mark (free): the dash is punctuation, not an exponent sign | `d'Avaray-who` | `<p>d'Avaray⁵—who</p>` | pass | `text-raised-mark-before-dash` (M687) |
| I | ...and a hyphen after a superscript run glued to a prose word is punctuation too | `d'Avaray-who` | `<p>d'Avaray⁵-who</p>` | pass | `text-raised-mark-before-hyphen` (M687) |
| I | a superscript digit glyph glued to a word and a hyphen is a footnote mark (free), as `x²-y` is; the `<sup>` letter run `e^q-x` is text | `e^-x` | `<p>e^7-x</p>` | pass | `text-raised-glyph-before-hyphen` (M685, M687) |
| P | the gold's whole run must be the output's: a shorter exponent is another exponent | `x^23` | `<p>x²</p>` | fail | `text-raised-shorter-caret` |
| P | a superscript run is a letter at a word edge: `x²` is not in `x²y`, as `cat` is not in `cats` | `x²` | `<p>x²y</p>` | fail | `text-raised-word-edge` |
| P | and a caret exponent | `x^2` | `<p>x^2y</p>` | fail | `text-raised-word-edge-caret` |
| P | a caret with a space after it is a literal caret, not an exponent | `a ^ b` | `<p>a b</p>` | fail | `text-caret-spaced` (M591) |
| P | a caret with no base is a literal caret | `^2` | `<p>2</p>` | fail | `text-caret-alone` (M591) |
| P | another typed exponent is another exponent | `x^4` | `<p>x<sup>5</sup></p>` | fail | `text-caret-other` (M591) |
| P | another exponent digit is another exponent | `g L−2` | `<p>g L<sup>−1</sup></p>` | fail | `text-unit-exponent-other` (M317) |
| I | a chain of unit exponents, each written superscript, is the gold chain written plain (proposition: unit exponent chain) | `kon (M−1s−1)` | `<p>kon (M<sup>−1</sup>s<sup>−1</sup>)</p>` | pass | `text-unit-chain-raised` (M328, M334) |
| I | the same chain as TeX with no blanks outside the scripts (a blank written in the math draws nothing) | `kon (M−1s−1)` | `$k_{on}$ (M$^{ -1 }$s$^{ -1 }$)` | pass | `text-unit-chain-tex-spaced` |
| P | a changed exponent of a chain is another exponent | `kon (M−1s−2)` | `<p>kon (M<sup>−1</sup>s<sup>−1</sup>)</p>` | fail | `text-unit-chain-other` |
| I | a Malayalam chillu written as consonant + virama + ZWJ, with a ZWNJ after a letter, is the atomic chillu (proposition: indic joiners) | `ക്ലിക്ക് എഴുതാൻ` | `<p>ക്ലിക്ക്‌ എഴുതാന്‍</p>` | pass | `text-chillu-legacy` (M330) |
| P | another chillu is another letter | `എഴുതാൻ` | `<p>എഴുതാൽ</p>` | fail | `text-chillu-other` |
| I | a product of units in TeX text groups, with blanks inside the group and around the middle dot (`\cdot` draws the operator dot `⋅`), is the gold's product (proposition: text group blanks) | `−252.79 kJ ⋅ mol⁻¹` | `<p>$-252.79 \text{ kJ} \cdot \text{mol}^{-1}$</p>` | pass | `text-cdot-text-group` (M331) |
| P | another exponent of the product is another exponent | `−252.79 kJ·mol⁻¹` | `<p>$-252.79 \text{ kJ} \cdot \text{mol}^{-2}$</p>` | fail | `text-cdot-text-group-other` |
| I | the tilde operator and `\sim` are the ASCII tilde (proposition: one tilde) | `pressures ~ 1 bar.` | `<p>pressures $\sim 1$ bar.</p>` | pass | `text-tilde-sim` (M332) |
| P | a tilde is not a hyphen or an almost-equal sign | `pressures ~ 1 bar.` | `<p>pressures ≈ 1 bar.</p>` | fail | `text-tilde-other` |
| I | a subscript digit after a closing bracket reads as one after a letter (proposition: group count) | `Mg(OH)₂ x` | `<p>Mg(OH)2 x</p>` | pass | `text-subscript-bracket` (M333) |
| P | another digit is another count | `Mg(OH)₂ x` | `<p>Mg(OH)3 x</p>` | fail | `text-subscript-bracket-other` |
| I | one to three of `† ‡ * § ¶` glued to a word is a footnote mark, free like a superscript one | `Total revenue` | `Total† revenue` | pass | `text-glued-footnote` |
| P | with `exact_case` the capitals are exact: `US` is not `us` | `the US market today` (exact case) | `<p>the us market today</p>` | fail | `text-caps-word-lowered-exact` |
| P | a final sigma is not the sigma in a claim that keeps its case: ς and σ differ at cased and are equal only at folded | `λόγοσ` (exact case) | `<p>λόγος</p>` | fail | `text-final-sigma-exact` |
| I | a superscript numerator, a slash and a subscript denominator is the fraction after a word as at the start of a text | `1/4` | `<p>a¹/₄</p>` | pass | `text-case-fraction-after-word` |
| I | and as the glued form of the vulgar glyph | `¹/₄` | `<p>a¹/₄</p>` | pass | `text-case-fraction-after-word-glyph` |
| P | a superscript numerator over a plain denominator is an exponent: `x²/y` holds no `1/4` (nor a `2/y`) | `2/y` | `<p>x²/y</p>` | fail | `text-case-fraction-plain-denominator` |
| P | a ZWNJ between two Persian letters that join is drawn (a half space): `می‌خواهم` is not `میخواهم` | `می‌خواهم` | `<p>میخواهم</p>` | fail | `text-joiner-persian` |
| P | an asterisk between operands is text | `5 3` | `5*3` | fail | `text-glued-footnote-between` |
| I | a footnote mark written as superscript TeX (`$^{\S}$`, `\(^{\dagger}\)`) is the superscript mark, as `<sup>§</sup>` is | `History of cancer§` | `<p>History of cancer$^{\S}$ next</p>` | pass | `text-tex-section-mark` |
| I | an en dash, em dash or minus sign is the hyphen (rule dash_signs) | `a-b` | `<p>a–b</p>` | pass | `text-dash-sign-fold` |
| I | a hyphen (also U+2010, U+2011) with a blank on each side, after a word and before a number, is a separator (rule separator_dash) | `net - 5` | `<p>net ‑ 5</p>` | pass | `text-separator-dash` |
| I | a typed caret exponent the gold writes as text is the superscript run, so math holds it | `x^2` | `$x^2$` | pass | `text-caret` |
| P | a claim cut inside a `$` span is not the page's span: its `$` is a character (`$ax^2 + bx`) | `the condition $ax^2 + bx` | `<p>the condition $ax^2 + bx + c = 0$ holds</p>` | fail | `text-caret-open-dollar` |
| P | a `$` before a digit is a price, not math: the caret after it is raised | `costs $5 and x^2` | `<p>costs $5 and x^3</p>` | fail | `text-caret-open-dollar-price` |
| I | a typed caret exponent is the superscript run, as a Unicode superscript is (proposition caret-is-superscript) | `10^2` | `<p>10²</p>` | pass | `text-caret-glyph` (M591) |
| I | a typed caret exponent is the superscript run, as `<sup>` is | `x^4` | `<p>x<sup>4</sup></p>` | pass | `text-caret-sup` (M591) |
| I | the same, with the caret on the output's side | `x⁴` | `<p>x^4</p>` | pass | `text-caret-sup-gold` (M591) |
| I | a caret exponent glued to a unit reads as the superscript digit does (either reading: a footnote mark or the glued digit) | `kg/m^2` | `<p>kg/m2</p>` | pass | `text-caret-unit` (M591) |
| I | a signed caret exponent | `m^-1` | `<p>m⁻¹</p>` | pass | `text-caret-sign` (M591) |
| I | a braced caret exponent is read without its braces | `x^{n}` | `<p>x<sup>n</sup></p>` | pass | `text-caret-braced` (M591) |
| I | a superscript digit glued after a letter is a footnote mark or the gold's glued digit (rule sup_digits) | `m²` | `<p>m<sup>2</sup></p>` | pass | `text-sup-digit-glued` |
| I | a final sigma is the sigma (rule final_sigma) | `λόγοσ` | `<p>λόγος</p>` | pass | `text-final-sigma` |
| P | the blank between a quantity and a spaced letter run is an ordinary blank, not free (`5 kg` is not `5kg`; rule B) | `5 kg` | `<p>5kg</p>` | fail | `text-qty-space` |
| P | three dots between two words are text: the page does not hold the gold without them | `Line Regulation` | `<p>Line ... Regulation</p>` | fail | `text-leader-three-dots-interior` |
| I | four dots between two words are layout: the gold without them is found | `Line Regulation` | `<p>Line .... Regulation</p>` | pass | `text-leader-four-dots-interior` |
| I | four dots the gold writes between two words are layout on the gold's side too: the page without them holds it | `Line .... Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-four-dots-interior` |
| P | three dots the gold writes between two words are text: the page without them does not hold it | `Line ... Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-three-dots-interior` |
| P | 3 middot glyphs between two words of the page are text (one leader predicate for every leader glyph): the gold without them is not found | `Line Regulation` | `<p>Line ··· Regulation</p>` | fail | `text-leader-page-middot-3` |
| P | 3 hyphen glyphs between two words of the gold are text: the page without them does not hold the gold | `Line --- Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-hyphen-3` |
| I | eight dots the gold writes between two words are layout on the gold's side too | `Line ........ Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-eight-dots-interior` |
| I | dashes glued to a number are a leader | `Revenue 5` | `Revenue -----5` | pass | `text-glued-dash` |
| I | a leader the gold writes between two words and a short struck run later on the page compose: the page without both is the gold | `start a .... b mid and end` | `<p>start a b <s>old</s> mid and end</p>` | pass | `text-leader-gold-struck-page` |
| I | a leader in the gold at one place and a leader on the page at another are layout independently: one word text each side | `one .... two three four` | `<p>one two three .... four</p>` | pass | `text-leader-both-sides-apart` |
| I | with `exact_case`, the case as printed | `iPhone` (exact case) | `I bought an iPhone` | pass | `text-exact-case-kept` (M15a) |
| I | with `exact_case`, every other difference still folds | `Total Due` (exact case) | `<p><b>Total</b>  Due</p>` | pass | `text-exact-case-folds` (M15a) |
| I | with `exact_case`, a word broken at a line end in its case | `Developers` (exact case) | `Develop- ers` | pass | `text-exact-case-line-hyphen` (M15a) |
| I | a superscript digit after a letter is the plain digit | `m2` | `m²` | pass | `text-superscript` |
| I | a superscript digit is the gold's plain digit in that place, not a free footnote mark | `a. 2 Au` | `<p>a. <sup>2</sup> Au</p>` | pass | `text-sup-plain-digit` |
| I | a superscript digit after a standalone word is the gold's digit there | `Name 1` | `<p>Name <sup>1</sup></p>` | pass | `text-sup-after-word` |
| I | plain text written as inline LaTeX, padded, is the text it renders | `(n = 15)` | `<p>($ n=15 $)</p>` | pass | `text-math-plain-padded` |
| P | a blank written in the math draws nothing, so the text it renders has none (`to \ge` is `to≥`) | `<0.40 to ≥0.30 g/L` | `<p>$ <0.40 to \ge0.30 g/L $</p>` | fail | `text-math-plain-markup` |
| I | a superscript `th` written in math is the text it renders | `on 15th June` | `<p>on 15$ ^{th} $ June</p>` | pass | `text-math-plain-raised` |
| I | an enclosed numeral meets itself | `① Further Growth` | `<p>① Further Growth</p>` | pass | `text-enclosed-numeral` |
| P | a superscript digit that is another digit than the gold's fails | `a. 2 Au` | `<p>a. <sup>3</sup> Au</p>` | fail | `text-sup-other-digit` |
| I | a superscript run of any length directly after a struck run is an interlined correction, free to leave out (either reading, no length cliff) | `this little entry` | `<p>this <del>little</del><sup>tiny</sup> entry</p>` | pass | `text-sup-interlined` (M323) |
| P | a superscript run set off by a blank between two words is a token of its own, text the gold writes (a mark only when glued to the end of a word, laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word) | `a. Au` | `<p>a. <sup>2</sup> Au</p>` | fail | `text-sup-unwritten-mark` |
| I | two letters swapped, within 1 edit | `Total` (md 1) | `Toatl` | pass | `text-transposition` |
<!-- /cases -->

Arabic yeh (ي, U+064A) and Persian yeh (ی, U+06CC), and Arabic kaf (ك, U+0643) and Persian keheh (ک, U+06A9), draw the same glyph at the start and in the middle of a word and differ at its end and alone (two dots below, an inner mark), and the alef maksura (ى, U+0649) draws the dotless glyph of ی at the end of a word and alone. Each pair is one letter exactly where its glyphs agree, and two letters elsewhere (proposition `arabic_joining`; proposition *Matching obeys the same propositions across every Unicode script*; cases text-arabic-yeh-initial, text-arabic-yeh-final): `بسيار` is found in `بسیار`, `زيادي` is not found in `زیادی`, and ي is never ى. The position follows the Arabic joining rules from the neighbouring letters of the word (a mark is transparent and a ZWNJ breaks the join; the ZWNJ itself is kept where it is drawn between two letters that join, so `می‌خواهم` is not `میخواهم`, case `text-joiner-persian`; a letter that joins only the one before it, such as alef or dal, leaves the next letter initial). It reads the same in every text claim.

A soft hyphen, a left-to-right or right-to-left mark, a word joiner or a byte order mark is no text wherever it stands, inside a code that mixes letters and digits (`10AUG23`, `A12B`) as inside a word (proposition `invisible_inside_token`): the gold `10AUG23` is found in `10A<SHY>UG23`, and the gold that holds one is found in the page without it; another character still fails.

What it does not look at, so a wrong output passes:

<!-- cases:text-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a gold range written tight is found spaced on both sides | `12.20-13.20` | `12.20 - 13.20` | pass | `text-range-spaced` |
| I | a struck run is optional, whatever its length: the page read without it holds the gold | `Smith and Jones` | `<p>Smith <del>wrong</del> and Jones</p>` | pass | `text-strike-short` |
| B | struck-through text still counts | `Total Due` | `<p><s>Total Due</s></p>` | pass | `text-strike` |
| B | the string repeated in a loop | `Total Due` | `Total Due Total Due Total Due` | pass | `text-loop` |
| B | two adjacent cells read as one string | `1 2` | `<table><tr><td>1</td><td>2</td></tr></table>` | pass | `text-table-flat` |
| B | a short gold with an edit to spend | `ab` (md 1) | `a` | pass | `text-short-fuzzy` |
| B | a letter changed into another real word | `Take it from the list` (md 1) | `Take it form the list` | pass | `text-budget-real-word` |
| B | a negation dropped, at a budget that pays for it | `It does not work well` (md 4) | `It does work well` | pass | `text-budget-negation` |
<!-- /cases -->

What it penalizes:

<!-- cases:text-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a gold range spaced on both sides, tightened on one: the page's `-13.20` is a signed number | `12.20 - 13.20` | `12.20 -13.20` | fail | `text-range-tightened` |
| P | an edit budget never pays for a number's separator: a list comma for a space | `Total 1,2 items` (md 1) | `Total 1 2 items` | fail | `text-list-comma-no-edit` |
| P | a changed letter | `Total` | `Totel` | fail: `[chain] 'Total' not found within 0 edits at Words` | `text-changed` |
| I | a minus sign U+2212 with a blank on each side after a word is a binary symbol like the hyphen (SS1: a word is an operand) | `net - 5` | `<p>net − 5</p>` | pass | `text-separator-minus` |
| P | a match never starts inside a digit run (rule window_edges) | `5` | `<p>a105</p>` | fail | `text-window-digit-run` |
| P | nor at a letter / digit seam: a unit is not found in a quantity | `kg` | `<p>5kg</p>` | fail | `text-window-unit-seam` |
| P | a different digit does not match a superscript mark (rule sup_digits) | `m³` | `<p>m<sup>2</sup></p>` | fail | `text-sup-digit-other` |
| I | a run of four underscores glued to a word of the gold is a leader, optional like any other | `see token____ here` | `<p>see token here</p>` | pass | `text-gold-underscores-glued` |
| P | decimal comma for a point | `1.5` | `1,5` | fail | `text-decimal-comma` |
| P | a number in scientific notation split, within the budget | `Rate 1e3 per s` (md 2) | `Rate 1 3 per s` | fail | `text-sci-split` |
| I | a struck run of any length is optional: a long one (here 5 words, 25 characters) is left out as a short one is (proposition: struck text is read both ways) | `Smith and Jones` | `<p>Smith <del>wrong text that is long here</del> and Jones</p>` | pass | `text-strike-long` |
| P | a superscript run set off by a blank from its word is a token of its own, no optional mark | `Smith and Jones` | `<p>Smith <sup>wrong text</sup> and Jones</p>` | fail | `text-sup-long-run` (M323) |
| P | a superscript after a digit is an exponent, not a mark | `10 cells` | `<p>10<sup>5</sup> cells</p>` | fail | `text-sup-exponent` |
| P | with `exact_case`, a changed letter case | `iPhone` (exact case) | `I bought an iphone` | fail | `text-exact-case` (M15a) |
| P | with `exact_case`, a word broken at a line end in another case | `Developers` (exact case) | `develop- ers` | fail | `text-exact-case-line-hyphen-wrong` (M15a) |
| P | a space dropped between two letters costs an edit (proposition: space_charged_words) | `Total Due` | `TotalDue` | fail | `text-spacing` |
| P | a wrong digit inside the math fails | `(n = 15)` | `<p>($ n=16 $)</p>` | fail | `text-math-plain-wrong-digit` |
| P | an enclosed numeral is not its digit | `① Further Growth` | `1 Further Growth` | fail | `text-enclosed-not-digit` (M584) |
| P | nor a two-digit enclosed numeral its number | `11 items` | `⑪ items` | fail | `text-enclosed-not-number` (M584) |
| P | the string only in an image description: alt text is not page text (proposition: alt_text_out) | `Total` | `<img alt='Total'>` | fail | `text-alt` |
| I | without a unit dictionary, a superscript digit after a letter is a free mark (proposition: marks_free) | `area in m is` | `<p>area in m<sup>2</sup> is</p>` | pass | `text-sup-unit` (M323) |
| P | a unit changed within the budget: units are exact (proposition: qty_atomic) | `Rate 5%` (md 1) | `Rate 5‰` | fail | `text-budget-unit` |
<!-- /cases -->

## The digit edge

A gold that starts (or ends) with a digit is not found inside a longer number: a window starts and ends at token
edges, and a number with its sign, separators, currency, percent sign or glued unit is one token, so `40` is not
found in `400`. A gold that is just a bare number is found in the number part of a quantity with a currency sign,
a percent sign or a unit (`4.8` in `(4.8%).`, `5.00` in `$5.00`; rule `number_in_qty`,
[present-number.md](present-number.md#a-number-inside-a-quantity-rule-number_in_qty)). One clean copy anywhere is enough.

<!-- cases:text-digit-edge -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a digit continues the number | `Total: 40` | `Total: 400` | fail: `[chain] 'Total: 40' not found within 0 edits at Words` | `edge-digit-after` |
<!-- /cases -->

A fuzzy match (one that spends an edit) is not checked here; a gold with a digit keeps its numbers
exact instead ([Numbers are exact](#numbers-are-exact)).

## Numbers are exact

A gold that holds a digit must match with each of its numbers whole and unchanged, at any `max_diffs`: an edit
may not change, add, drop, split or join a number (`qty_atomic`), and the matched text may not end inside one. A number is digit runs joined by a single `.` between digits, or by a
single `,` between digits: `1.2`, `1,2`, `1,240`, `1,2345`. A leading `.`
(`.5`) after white space, a bracket or an operator is part of a number. Its separators are part of it: `1,2` or
`12` for `1.2`, `1, 2` or `1 2` for `1,2`, `1240` or `1, 240` for `1,240` and `5` for `.5` are other numbers;
an unbracketed list comma keeps its spacing (`0.39, 1.56` does not match `0.39,1.56`), while inside a bracketed list
of decimal numbers a space after a list comma is free (`(1.13, 3.99)` is `(1.13,3.99)`). A number in scientific notation is one number, its exponent
included: a mantissa, then `e` or `E`, an optional sign and digits (`1e-3`, `2.5E+4`, `6.02e23`), a letter glued
to it aside (`2.45E-002x` holds `2.45E-002`), so `1e3` written `1 3` is another number (case text-sci-split). A leading zero the page adds (`0.150` for `.150`) is a digit the guard
refuses. Every other character still costs one edit, and a gold without a digit is matched as above.

A sign belongs to its number: a `-` (or `−`, or an en dash, which fold to one), `+` or `±` directly before a
number is a sign unless the character before it is a letter or a digit. So `-5`, `+1.55`, `x = -5`, `(-5)` and
`3 -5` are signed, and so are an exponent's sign (`1e-3`) and a sign after a Chinese, Japanese or Korean
character (such a text puts no space before it). A gold's sign must be written and cannot be added: `+1.55` is
not `1.55`. A sign before a currency symbol counts too (`-$1,234`, `(−€5)`), the symbol being part of the
number. In a `table_cell` cell, a `-`, `+` or `±` followed by a space (`− 0.756`, `+ 0.30 (+ 23%)`, `to − 23.4`) is a sign too
unless a value (a digit, `%` or `)`) comes right before it (`3 - 5` is not signed). On a page text or a cell, a
spaced sign on the page (`− 0.756` for the gold's `−0.756`) in front of a number the gold writes signed is that sign: `12.20 -13.20` matches `12.20 - 13.20`, while
the sign dropped (`12.20 13.20`) fails.

A `-` after a Latin letter or a digit is a hyphen: `A-12`, `2026-11-26`, `1-2` and `COVID-19` keep costing one
edit to drop, as do a list dash (`- 5` in the middle of a text) and a space-dash-space (`3 - 2`): a page often
writes such an id as `COVID 19` or `A12`, and a budget exists for that kind of noise. A unit exponent written with a space reads as a signed number (`qty_atomic`, case `vb-unit-exponent`): a gold's
`kg-1` is not matched by `kg -1`, and `dm -3` is not matched by `dm-3`. A `+` or `±` between two values (`6% ± 2%`, `1 +2`) is an operator, not a sign. The cost of this narrow rule: a minus written right after a Latin letter (`x-5`) reads as a hyphen, so
a budget can still drop it, and a spaced minus in the middle of a text (`was − 5`) is not guarded. `order` and
`table_cell` apply the same rule ([order.md](order.md#how-it-compares-with-present),
[table_cell.md](table_cell.md#blind-spots)).

<!-- cases:text-numbers -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a changed digit | `Total: 41` (md 3) | `Total: 40` | fail | `num-fuzzy-digit` |
| I | a space after a comma between numbers is free | `CI (1.13, 3.99) here` (md 1) | `CI (1.13,3.99) here` | pass | `txt-comma-space` |
| P | a space dropped from a date list joins two numbers into one quantity (proposition: qty_atomic) | `on 12, 19 November 2012` (md 1) | `on 12,19 November 2012` | fail | `txt-comma-space-date` |
| P | a lost minus sign | `Net -5 total` (md 2) | `Net 5 total` | fail | `txt-sign-lost` |
<!-- /cases -->

A raised decimal point directly before a digit folds to `.`, unless the character before it is a letter, a closing
bracket or a CJK character: `·79` matches `.79`, as do `3·31`, `p<·05`, `≈·5`, `(·5)`, `-·25` and `£·5`. After a
letter, a closing bracket or a CJK character the dot separates or multiplies and stays: `A·1`, `太原·2020`, `(a)·1`
and `x)·2` stay distinct from `A.1`, `太原.2020`, `(a).1` and `x).2`. The same rule is in
[reader.md](reader.md#a-decimal-point-written-raised).

## Math spans and their limits

A `$...$` span of math is read as the text it renders. A span that is more than we read stays as written, with its dollars, and a test that runs from the words before it into it fails: one with more than 4 rendered blanks (blanks a math mode renders as nothing, as in `2 . 5 5`, do not count), or more than 120 characters. The limits keep two prices (`$5 ... $6`) from being read as math.

Proposition `text_groups_are_prose`: the limits count math mode only. The content of a text-mode group (`\text`, `\textbf`, `\textit`, `\textrm`, `\textsf`, `\texttt`, `\mbox`, also under `\underline`) is words: its blanks and characters do not count, and it is read as the words it renders. `please note $\textbf{retain a copy of this request}$` holds `please note retain a copy`; `please note $retain a copy of this request$` does not.

## Numbers of ordered lists

Proposition `ol_enumerators`: the number a browser draws before each `<li>` of an `<ol>` is text the page shows, and the reader writes it (`1. `; `type` `a`, `A`, `i`, `I`; `start`; `<li value>`; CSS `list-style` is ignored, so decimal; an item of a `<ul>` has none). It is read as a footnote mark is: free where the gold does not write it, and found where the gold does. `2. X` holds on the second item of a list, `a. X` on an `<ol type="a">`, `X` on any of them, and `1. X 2. Y` and `X Y` both hold on a list of the two. A wrong number fails (`2. X` on the first item). The number is an optional token everywhere in a text: it is never an edit, it is skipped by a text that does not write it (`address 1 79 Albert` over an item `address 1` and the next `79 Albert`, which the browser numbers `3.`), and it matches a number the text itself writes (`1. Office, Agency, or Court` on the first item; `address 1 3. 79 Albert`); `repeat` counts no copy that opens on a number the text does not itself open with. A text found never ends on a number the page did not write, so `repeat` and `absent` count what they counted. The text view (`views.text`) still writes no number: `page_near_empty` counts the item's own text only (an `<ol>` of empty items is a page with no text, case ne-item-number), and `list_markers` reads the items itself.

## Footnote marks

A footnote mark is a `Mark` token. At exact it is kept; from cased on (so at folded, where `present` reads) a
mark the page carries is free, so a mark inside the gold's span costs nothing (case text-sup-inside). A mark
the gold writes is compared ([reader.md](reader.md)). A mark is:

- a bracketed `[n]` or `[^n]` (one to three digits, or one to three letters or digits after `^`), unless it
  stands between two digits (`12[3]4` keeps it, so the two numbers never join);
- a `<sup>` holding only one to three ASCII digits, or one to three of `*`, `†`, `‡`, `§`, `¶`, `#` (white
  space and inline tags such as a link aside), unless it is an exponent: after a digit (`10<sup>5</sup>`, case
  text-sup-exponent), after a 1 to 3 letter unit (`m<sup>2</sup>`, `PL<sup>1</sup>`, `reading/reader/qtyscan.py:is_short_letter_run`, case text-sup-unit), or on a word that is
  an operand of `+`, `−`, `=`, `×`, `÷`, `<`, `>`, `≤`, `≥` (glued or one blank away) or of an ASCII `-` with a blank on
  both sides (`x<sup>2</sup> + y` is not `x + y`); an en or em dash is no operator (`x<sup>2</sup> – y` passes `x – y`);
- one to three of `†`, `‡`, `*`, `§`, `¶` glued to the end of a word or number on the page (`Total†`, `5*`, case text-glued-footnote),
  free like a superscript one (a symbol the gold writes stays text); between operands (`5*3`, case text-glued-footnote-between), alone, or opening a list item the
  symbol is text, and at exact it is kept;
- plain text written as inline LaTeX is the text it renders, for `present` and every claim that finds text (`order`, `repeat`, `table_cell` alike): `($ n=15 $)` is `(n = 15)`, `$ <0.40 to \ge0.30 g/L $` is `<0.40 to ≥0.30 g/L`, `15$ ^{th} $` is `15th`. The span is read twice, with its blanks dropped as TeX does and with the blanks its author wrote, and either reading may match; a span padded inside its dollars (also on one side) whose body is a formula (a relation, or a sum of numbers) or one number or one value (`$ .77 $`, `$ 5 kg $`, `$ 1 000 $`, `$ 5% $`, `$ −0.5 $`) is math, where a padded body that two prices could write (`$ 5 - 3 $`), or a number that a price follows (`$ 5 $ 6`), stays text; a `table_cell` reads a padded word or text in dollars (`$ Total $`) as its text too. A wrong digit or letter inside the math fails, a math exponent the gold does not write is exact, and a gold that is itself math keeps the reading of [present-latex.md](present-latex.md) (cases text-math-plain-padded, text-math-plain-markup, text-math-plain-raised, text-math-plain-wrong-digit);
- a mark written as superscript TeX in a math span after a word (`cancer$^{\dagger}$`, `\(^{\S}\)`, `$cancer^{\P}$`; the commands `\dagger`, `\ddagger`, `\S`, `\P`, `\ast` or the glyph itself) is the superscript mark, as `<sup>†</sup>` is (case text-tex-section-mark); a different mark is another mark, and a symbol that is not raised in running math (`$a \S b$`) stays a symbol;
- a superscript run with no digit, letters included (`Smith<sup>a</sup>`, `1<sup>st</sup>`), before or after a word: it
  is never a word, so it does not block a match that starts at the Thai, Lao or Khmer text after it.
- struck-through text (`<s>`, `<strike>`, `<del>`, a strike overlay), of any length: the page may be read without it
  (the rule is stated once, in [reader.md](reader.md) "Who reads how"; cases `text-strike-short`, `text-strike-long`);

A signed exponent after two one-letter units joined by a blank (`g L−1`, `W m−2`) is read as the output's superscript one is (`g L<sup>−1</sup>`, `g L⁻¹`, cases text-unit-exponent-raised and text-unit-exponent-glyph); another digit is another exponent (case text-unit-exponent-other).

A chain of units each with a signed exponent (`M−1 s−1`, `J mol−1 K−1`, `5 mg L−1 h−1`, `kon (M−1s−1)`) is read the same plain, raised and in any mix of the two, in every claim and a table cell; a blank that a math span (`M $^{-1}$ s`) puts beside a superscript exponent is free, a plain or `<sup>` chain keeps its blanks; another digit, a lost sign or a dropped unit is not found (cases text-unit-chain-raised, text-unit-chain-tex-spaced, text-unit-chain-other). Under `exact_case` the units of such a chain keep their case, written plain or raised: `5 S·m²·mol⁻¹` (siemens) is not found in `5 s·m²·mol⁻¹` (seconds).

In Indic scripts a chillu is one letter however it is encoded: the atomic letter (U+0D7A to U+0D7F, U+0D54 to U+0D56) and its legacy sequence consonant + virama + ZWJ are the same text, and a ZWNJ after a letter is free; a different chillu (`ൻ` against `ൽ`) or a missing virama is another text. A ZWNJ or ZWJ elsewhere is dropped only where it draws nothing (the edge of a word, beside a blank or punctuation, between letters of a script that does not join, after an Arabic letter that joins nothing after it) and kept where it is drawn: between two Arabic-script letters that join (`می‌خواهم` is not `میخواهم`), after a virama before a consonant (`ಕ್‌ಷ` is not `ಕ್ಷ`), between emoji (cases text-joiner-*) (cases text-chillu-legacy, text-chillu-other).

A product of units written in TeX text groups (`$3 \text{ kJ} \cdot \text{mol}$`, blanks inside the group or around `\cdot`) reads as `\mathrm{kJ} \cdot \mathrm{mol}` and `\text{kJ}\cdot\text{mol}` do, as the gold `3 kJ·mol` (with a number and a signed exponent too, `−252.79 kJ·mol⁻¹`), in every claim; another unit, exponent or number is not found (cases text-cdot-text-group, text-cdot-text-group-other).

The tilde is one symbol however it is typed: `~`, the tilde operator `∼` (U+223C), the full-width `～` and `\sim` read alike, as gold or as page (`at ~ 1 bar` and `at ∼ 1 bar`, `at $\sim 1$ bar`); a hyphen or `≈` is another symbol (cases text-tilde-sim, text-tilde-other).

A subscript digit glued after a closing bracket counts the group as after a letter: the gold `Mg(OH)₂ x` is found in `Mg(OH)2 x` and `Mg(OH)<sub>2</sub> x`, as `pH₂` is in `pH2`; another digit is not found, and a superscript digit after a bracket stays printed (cases text-subscript-bracket, text-subscript-bracket-other).

An exponent in math (`$x^2$`, `<math>`) or a superscript character (`x²`) is not a mark. A superscript digit after
a letter reads as the plain digit at cased and folded: `m2` is found in `m²` and in `m<sup>2</sup>` (case
text-superscript). After a 1 to 3 letter unit (`reading/reader/qtyscan.py:is_short_letter_run`) it is the unit's exponent, so a gold that leaves the exponent out is not found
(`m` in `m<sup>2</sup>`; case text-sup-unit). From cased on, a superscript run after a word (`Smith<sup>a</sup>`) or after a struck run
(`this <del>little</del><sup>tiny</sup> entry`, case `text-sup-interlined`) is read two ways (`marks_any`,
[reader.md](reader.md)): as printed (up to three digits/mark characters, or one superscript word of up to twelve
characters right after a struck run, are free; longer runs are page text) and with every superscript run removed as a
mark, so a positive claim passes on either (`Smith <sup>wrong text</sup> and Jones` holds `Smith and Jones`; case
`text-sup-long-run`). A superscript word that is also a unit (`<sup>ab</sup>`) is a mark, never the unit of the signed number after it (`<del>x</del><sup>ab</sup> −1.61` holds `−1.61`, a different number does not); a superscript letter run glued after a quote (`”<sup>a</sup>a`) is a free mark, as before a closing quote. A superscript ending reads as plain text (`1st` is found in `1<sup>st</sup>`).

When the gold writes a plain digit by itself (one digit, not part of a longer number, `a. 2 Au`, `1 Surat`, `iMyc-2`), the page's superscript digit in that place
(`<sup>2</sup>`, `$^{2}$`, `\( ^{2} \)`, `²`) reads as that digit, not as a footnote mark to delete: it passes, and
a superscript digit that is another digit fails (case text-sup-plain-digit, text-sup-other-digit). A footnote mark the gold
does not write is still free (case text-sup-unwritten-mark). A digit set after a standalone word (`Name 1`) is the same: `Name <sup>1</sup>`,
`Name $^{1}$` and `Name ¹` pass (case text-sup-after-word), in `table_cell` too; another digit, or one digit of a longer number
(`Name 12` against `Name <sup>1</sup>`), still fails.

## Comb fields

A comb is a form field with one box per character. A page that fills one may write it joined (`18505`), one space
apart (`1 8 5 0 5`) or between bars (`|1|8|5|0|5|`), and a gold may use any of them. The reader joins the
characters of a filled comb in the gold and in the page, so the verdict follows the characters, in every text test.
The full rule is in [reader.md](reader.md#a-filled-comb-rule-comb_runs). The cases:

<!-- cases:text-combs -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | boxes drawn as bars | `185052505611913` | `\|1\|8\|5\|0\|5\|2\|5\|0\|5\|6\|1\|1\|9\|1\|3\|` | pass | `comb-bars` |
<!-- /cases -->

## Blank fields (`blank_field`)

`blank_field` asks the opposite of a plain `present`: its `label` is a form
field's label, and **nothing is written after it**. It catches a system that fills a field the page leaves blank
(`Date of birth: 01/02/1990`, `N/A`, a copy of the printed mask). Two optional roles say where the field ends and
what it prints:

```json
{"test_type": "blank_field", "derivation": "authored", "tags": ["eng"],
 "args": {"label": {"text": "Date of birth:", "max_diffs": 0},
          "printed": {"text": "__/__/____", "max_diffs": 0},
          "stops": [{"text": "Name:", "max_diffs": 0}, {"text": "Place of birth:", "max_diffs": 0}]},
 "settings": {}}
```

- `label`: the label. Every text arg of the test has `max_diffs` 0 (a fuzzy match has no exact boundary), no
  `exact_case`, no `place`; the loader refuses anything else.
- `stops`: every other field label on the page, where this field's region ends. A stop equal to the label is refused.
  Without stops the region runs to the end of the page, so the next field's value counts against the field.
- `printed`: the placeholder the page prints in the field (`__/__/____`, `DD / MM / YYYY`). One copy of it may follow
  the label.
- Struck text is read as everywhere else (proposition `struck_is_optional`): a struck run (`<s>`, `<del>`, `<strike>`) of any length beside the label is a crossed-out entry and no value, so the field stays blank (`Date of birth: <s>N/A</s>` holds); a struck run beside an unstruck value, and the value alone, fill it.

**The test passes when every occurrence of the label is blank.** An occurrence is a copy of the folded label at a
word edge (not inside a longer word, not cut out of a longer number; a page that glues its words is searched with
the spaces removed, as `present` does), in the text view without image descriptions and without the marks the text
view writes for an empty element (as `page_near_empty`). A copy inside a longer stop (`Name:` in `Last Name:`) is that
stop, not the label. It also needs a plain `present` pass, so a `blank_field` pass is always a `present` pass of its label.

- **A label printed twice** is two fields, and both must be blank: a clean copy next to a filled one (a duplicated form
  block, a table written twice) fails. A copy's field also ends at the next copy of the label (a later copy of the label stops the field), and an earlier copy in the same line or row is that copy's, not a value before this one. The price: a page that
  prints one label twice with a real value beside one of them fails a faithful output, so a gold uses a label that is
  unique on the page, or one long enough to be (`Signature of the applicant:` for the second `Signature:`).
- **A symbol printed on the line** (`Code postal*`) is part of the text on both sides: a stop or label the gold
  writes with its `*` matches the page's, and a `*` is no value (case `blank-star-stop`).
- **A field number** alone before the label, at the start of its line or cell, is no value, in a paragraph and in a cell alike
  (proposition `field_number`; cases `blank-field-number-before`, `blank-field-number-marker`). It is one to three digits
  with an optional letter and an optional point or colon (`9B.`, `12`, `8:`), a written list bullet (`8)`, `(8)`, `8a)`, `[8]`, `a)`,
  `iv.`, `A.`), a letter and digits (`a2`, `B7`), or a dotted number (`1.1`). A value before the label (`12/03/1985`, `Smith`, `No. 8`) is none.
  A letter and digits is one token: its digits are never the number of a quantity with the label after it (`a2 J-1` is the field number `a2` and the label `J-1`; `2 J-1` is one quantity).
- **Before the label** nothing counts: not the text before it on its line, not the lines above, not a cell to its left (`12/03/1985 Date of birth: ____` passes; proposition [A blank field is blank when only blanks stand after its label up to its stop](laws.md#a-blank-field-is-blank-when-only-blanks-stand-after-its-label-up-to-its-stop)). A value the gold wants caught there is another field's: list that field's label as a stop.
- **In running text,** the region runs from the label to the first later stop or copy of the label, or to the end of the
  page. Remove one copy of `printed`; the field is blank when what remains holds **no letter, no digit and no checked
  box**: white space, a leader (above), `__` and `..`, the drawing of a comb (one box per character: runs of `|`, the
  empty box glyphs `☐ □ ▢ ◻ ⬜` (an unchecked `<input type=checkbox>` is `☐`), `[ ]` pairs, dashes), empty table cells, and the
  punctuation and symbols a faithful output copies from the form (`, € $ % / : - — .`, a lone dash too, a copy of
  the printed mask or two) are not a value. `N/A`, `[blank]`, a word (a printed hint such as `(en euros)` needs
  `printed` or a stop in the gold), a letter, a digit and a checked box (`☑ ☒ ✓ ✗ x`) are values (cases
  `blank-comb-bars`, `blank-comb-mix`, `blank-punctuation`, `invent-comb-digit`, `invent-amount`). A mask of
  underscores that markdown read as bold (`__/__/____` written in markdown, left as `//`) is blank too.
- **In a table,** the field of a label is the rest of its own cell; when that holds nothing, the whole cell to its right (the next column); or, when the label sits in a header row (every cell of its row is a `<th>`, or inside `<thead>`), the whole cell below it (proposition [A blank field is blank when only blanks stand after its label up to its stop](laws.md#a-blank-field-is-blank-when-only-blanks-stand-after-its-label-up-to-its-stop)). A cell to the left, a cell two to the right, and the row below a label in a body row are not its field; a label that ends its row has the rest of its own cell as its field. A stop inside the field ends it. A cell whose text is a stop, or **begins** with one (`Name: Ann`, `9G. MOBILE TELEPHONE NO. (708) 330`, past an optional field number) is another field with its own value (cases `blank-neighbour-starts-with-stop`, `blank-neighbour-below-numbered`); a value in a cell that does not begin with a label (`Barnaby Thorne`) still counts. A label split over two cells or two lines is one label (case `invent-split-label`). Cells are read as written, with no stand-in for an empty one (unlike a `table_cell` text arg), so a copy of the value beside or above it fails.
- **A paragraph or a `<br>` line of a cell is a line of its own:** the text before the label counts only back to the start of
  its paragraph or line, so `Vu les pièces ☐` in the paragraph above `Motif :` is not a value before it (cases
  `blank-cell-paragraphs`, `invent-cell-paragraph-line`, `invent-cell-paragraph-after`).
- **An image** in the field is a value: an `<img>` (with or without a description) fills it as text does, in a table cell and in running text alike (proposition above).
- **Outside a table** the field is line-based: the region runs on through the next lines and paragraphs to the next stop or the end of the page, and a value in a table or a paragraph written after a label that is in no table fails.

Failure reasons: `[chain] 'Date of birth:' not found within 0 edits at Words` (plain `present`'s: the label is not on the page) and `[blank_after] field after 'Date of birth:' is not blank` (a copy of the label has text after it before its stop or the end of the page).

<!-- cases:blank-after -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a right-to-left page in visual order: the value sits in the cell left of the label, which is never read | `الاسم:`, stops `العنوان:` | `<table><tr><td>محمد</td><td>الاسم:</td></tr></table>` | pass | `blank-rtl-visual` |
| B | a value in the cell left of the label is not read, on a left-to-right page too | `Name:`, stops `Address:` | `<table><tr><td>Jean</td><td>Name:</td></tr></table>` | pass | `blank-left-cell` |
| B | a value moved after the next stop is not this field's | `Date of birth:`, stops `Place of birth:` | `<p>Date of birth: Place of birth: Paris 01/02/1990</p>` | pass | `blank-after-next-stop` |
| P | a value far from the label but before the next stop | `Date of birth:`, stops `Place of birth:` | `<p>Date of birth:</p><p>Occupation: Teacher</p><p>Place of birth: Paris</p>` | fail | `blank-value-far` |
| I | a value on the line above the label is no value of the field: a `<br>` ends the line | `Date of birth:`, stops `Place of birth:` | `<p>01/02/1990<br>Date of birth:</p>` | pass | `blank-value-line-above` (M707) |
| P | a field the output drops is not found | `Date of birth:`, stops `Name:` | `<p>Name: Ann</p>` | fail | `blank-label-dropped` |
| P | an image with a description in the field fills it | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <img alt='box'></p><p>Place of birth: Paris</p>` | fail | `blank-image-alt` |
| I | a footnote mark inside a label in a table cell is no text, as in a paragraph | `Nom du père :` | `<table><tr><td>Nom du père<sup>1</sup> :</td><td></td></tr></table>` | pass | `blank-cell-footnote-label` |
| I | a short struck run drawn with overlay letters is a crossed-out entry, as `<del>` is | `Name :` | `<p>Name : d̶o̶n̶e̶</p>` | pass | `blank-struck-overlay` |
| I | an empty checkbox is a box glyph, so it is blank, as a comb of boxes is | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <input type=checkbox></p>` | pass | `blank-checkbox` |
| I | a comb drawn as bars, one box per character | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \| \| \| \| \|</p>` | pass | `blank-comb-bars` |
| I | a comb in a mix of bars, boxes, underscores, dots and dashes | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \|☐\|__\|..\|--\|</p>` | pass | `blank-comb-mix` |
| I | printed punctuation and currency that a faithful output copies are no value | `Montant :`, stops `Nom :` | `<p>Montant : , €</p>` | pass | `blank-punctuation` |
| P | a digit beside the printed currency is a value | `Montant :`, stops `Nom :` | `<p>Montant : 5 €</p>` | fail: `[blank_after] field after 'Montant :' is not blank` | `invent-amount` |
| P | a digit in a comb of bars | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \| \|1\| \| \|</p>` | fail: `[blank_after] field after 'Date de réception :' is not blank` | `invent-comb-digit` |
| I | a cell to the left of the label is never its value (it is read left to right) | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>01/02/1990</td><td>Date of birth:</td><td></td></tr></table>` | pass | `blank-table-left` |
| I | the cell right of the label begins with another field's label: that field's value, not this one's | `NAME (print)`, stops `SIGNATURE`, `INSPECTOR ID NO.` | `<table><tr><td>NAME (print)</td><td>SIGNATURE Barnaby Thorne</td></tr><tr><td></td><td></td></tr></table>` | pass | `blank-neighbour-starts-with-stop` |
| I | the cell below begins with a field number and another field's label | `CITY`, stops `9F. HOME TELEPHONE NO.`, `9G. MOBILE TELEPHONE NO.` | `<table><tr><td>9B. CITY</td><td></td></tr><tr><td>9G. MOBILE TELEPHONE NO. (708) 330</td><td></td></tr></table>` | pass | `blank-neighbour-below-numbered` |
| I | a field number before the label, at the start of its cell, is no value | `CITY`, stops `9G. MOBILE TELEPHONE NO.` | `<table><tr><td>9B. CITY</td><td></td></tr></table>` | pass | `blank-field-number-before` |
| I | a written bullet before the label is a field number too | `CITY`, stops `MOBILE` | `<p>(8) CITY</p><p>MOBILE</p>` | pass | `blank-field-number-marker` |
| P | an image in the value cell fills the field | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td><img src='a.png'></td></tr></table>` | fail | `invent-table-image` |
| I | a label split over two cells is one label, and blank | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of</td><td>birth:</td></tr></table>` | pass | `invent-split-label` |
| I | a stop and a label the page prints with a `*` after the word: the `*` is part of the text on both sides | `Complément d'adresse :`, stops `Code postal* :`, `Commune* :` | `<p>Complément d'adresse : ____________</p><p>Code postal* : 38610 Commune* : Gières</p>` | pass | `blank-star-stop` |
| I | a label that is its own paragraph in a cell: the paragraphs before it are other lines | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Vu les pièces ☐</p><p>Motif :</p><p>Usage (veuillez cocher) : Oui ☐ Non ☐</p></td></tr></table>` | pass | `blank-cell-paragraphs` |
| P | a value on the label's own line in a cell is still a value | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Vu les pièces ☐</p><p>Motif : travaux</p></td></tr></table>` | fail | `invent-cell-paragraph-line` |
| P | a value in the paragraph after the label in its cell is still a value | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Motif :</p><p>travaux</p></td></tr></table>` | fail | `invent-cell-paragraph-after` |
<!-- /cases -->

Blind spots of `blank_field`, besides those of `present`:

- **Right-to-left pages** are read in the html's order, as `table_cell` does: an output in visual order is not
  checked. A value printed to the left of its label is not read (case blank-rtl-visual), and that holds on a
  left-to-right page too: a value in the cell left of the label's cell passes (case blank-left-cell, and
  `blank-table-left` above).
- **Reading order.** A value moved far from its label but in front of the next stop is caught only if it lies between
  them (case blank-value-far); a value moved after the next stop is not this field's (case blank-after-next-stop). A
  value written before the label never counts (case blank-value-line-above), on its line or above; a cell to the left
  is never read.
- **Image descriptions** never count here either, as in `page_near_empty`: a value written as the alt text of an image
  beside the label passes (case blank-image-alt).
- **Fields the output drops** fail by `not found`, which is right for transcription and counts twice with a `present`
  test of the same label; a label that is itself mistranscribed fails the same way (case blank-label-dropped).
- **An image in a value cell** is not text in the reader's stream, so it is no value (case invent-table-image: the page of that case holds an image and nothing else; whether an image fills a field is open). Image descriptions in the region are ignored (case blank-image-alt) but an image in a
  value cell is a value; a checkbox, a footnote mark or math in the region reads as text (case blank-checkbox).

## Blind spots

- **A budget still pays for a letter change.** A letter change that makes another real word (`from` for `form`,
  case text-budget-real-word), and, on a long passage with a budget of 2 or more, a dropped `not` (case
  text-budget-negation) all pass. This is not a negation guard: keep the budget at 0 where one word flips the
  meaning.
- **An edit never pays for a number's separator.** A decimal comma (`1,2`) is two numbers to the reader, and the
  number guard keeps the budget from paying for a digit, a sign or a separator: `1,2` for `1 2` fails with an edit
  to spend (case text-list-comma-no-edit), as `1.2` for `1,2` does (case text-decimal-comma), and a thousands comma
  against a list comma (`80,100` for `80, 100`) is a number change.
- **A page that tightens a spaced range gains a sign.** A gold `12.20 - 13.20` fails on `12.20 -13.20` (the
  page's `-13.20` is a signed number, case text-range-tightened); a page that spaces both sides (`12.20-13.20` for
  `12.20 - 13.20`) passes (proposition N2, chain.md; case text-range-spaced).
- **Brackets round a number are not a sign.** An accounting negative `(1,234)` passes for `1,234` and the other
  way round when the budget has 2 edits to spend (case cell-accounting-brackets); keep the budget at 0 for it.
- **Most budgets are real.** <!-- count:present_text.edits_1_to_4 -->1,370<!-- /count --> of the <!-- count:type.present_text -->3,684<!-- /count --> real present text tests allow 1 to 4 edits; the others allow none (a count of the dataset, not a behaviour: no case).
- **Short golds and edit budgets are loose.** With one edit, `ab` is found in a page holding `a` (case
  text-short-fuzzy). How edits are counted is in [internals.md](../contributors/internals.md#the-edit-budget).
- **A table is flat text here.** A gold that spans two adjacent cells passes (case text-table-flat).

## Why it fails

A failure's why reads `[chain] 'gold' not found within k edits at Words` (at cased with `exact_case`). With
`OPB_EXPLAIN=1` (the review tools and the test suite), `[chain]` is replaced by the rules whose removal alone would
have passed the test, such as `[word_edges]` or `[qty_atomic]` ([chain.md](chain.md)).

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:text -->
| reason | rule | cases |
|---|---|---|
| `[chain] {x} not found within {n} edits at Words` | [How it reads](#how-it-reads); [Numbers are exact](#numbers-are-exact); [The digit edge](#the-digit-edge) | `text-arabic-yeh-final`, `text-gershayim-kept`, `text-sign-after-blank-dropped`, `text-sign-after-blank-word`, `text-raised-longer-caret` (+50 more) |
| `[chain] {x} not found within {n} edits at Cased` | [How it reads](#how-it-reads); [Numbers are exact](#numbers-are-exact); [The digit edge](#the-digit-edge) | `text-caps-word-lowered-exact`, `text-final-sigma-exact`, `text-exact-case`, `text-exact-case-line-hyphen-wrong` |
| `[chain] field after {x} is not blank` | [Blank fields](#blank-fields-blank_field) | `blank-value-far`, `blank-image-alt`, `invent-amount`, `invent-comb-digit`, `invent-table-image` (+2 more) |
<!-- /why -->

## Checkbox symbol classes

Checkbox glyphs across the scorer are: checked boxes `☑ ☒ ⊠ 🗹 ■ ◼ ⬛ ▣ ● ◉`, ticks `✓ ✔ ✅`, crosses `✗ ✘ ✕ ✖ ☓ ❌`, unchecked boxes `☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯`, box fills `■ ◼ ●`, box keys `☒ ☐ ✓ ✗` (a checked box, an unchecked box, a bare tick, a bare cross), blank-field placeholder boxes `☐ □ ▢ ◻ ⬜`.

## See also

[present-number.md](present-number.md), [order.md](order.md), [chain.md](chain.md), [reader.md](reader.md), [internals.md](../contributors/internals.md).
