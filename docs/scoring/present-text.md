# `present` with a text arg

<!-- summary:text -->
This test asks whether a string appears somewhere in the page's text.

**Passes:** gold `Total Due`, output `TOTAL due` (case `text-case`).

**Fails:** gold `Total`, output `Totel`: one changed letter, and no edit to spend (case `text-changed`).

- **Free:** letter case, bold, italic and strike tags, dash and quote variants, ligatures, full-width digits, leader dots, a footnote mark, a word broken at a line end.
- **Costs an edit:** each substituted, inserted or dropped character within the test's `max_diffs`; two swapped letters are one edit (case `text-transposition`), and so is a space dropped between two letters (case `text-spacing`).
- **Always fails:** a changed number, sign or unit, at any budget (cases `num-fuzzy-digit`, `txt-sign-lost`, `text-budget-unit`), and a string found only in an image description (case `text-alt`).
<!-- /summary -->

**Asks:** this string appears somewhere in the page's text (or, with `blank_after`, that a form label is followed by nothing: [Blank fields](#blank-fields-blank_after)). 

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.present_text -->36,622<!-- /count -->.

## How it reads

The test reads the gold and the page on the chain at Words ([README](README.md#terms),
[chain.md](chain.md)) and looks for a window of the page within `max_diffs` edits of the gold (a grapheme
cluster substituted, inserted or deleted, or two adjacent ones swapped, is one edit). A window starts and ends at
word edges; a space between two letters or digits costs one edit, whichever side lacks it; a quantity (`$5.00`,
`4.8%`, `10kg`) matches only its own spelling; a hyphen at a line end may be read kept or dropped. A leader (a run of dots, dashes or equals signs at a line or cell end or before a number) is layout; a
shorter run is content; between two words a run of four or more dots is the gold's blank ([chain.md](chain.md#underscores-and-leaders)). The test does not ask where the string is or what element
holds it. Image descriptions (`alt`) are not page text, and a window may run across adjacent cells of one table
row ([internals.md](../contributors/internals.md#the-text-view)).

Case is folded, unless the arg sets `exact_case`: then the same search runs at Cased, which keeps the case of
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
| I | Greek case | `α` | `Α` | pass | `text-case-greek` |
| I | bold, italic, strike tags | `Total Due` | `<p><b>Total</b> <s>Due</s></p>` | pass | `text-markup` |
| I | dash family (hyphen, en dash, minus) | `a-b` | `a–b` | pass | `text-dash` |
| I | quote family | `it's` | `it’s` | pass | `text-quote` |
| I | ligature | `final` | `ﬁnal` | pass | `text-ligature` |
| P | a wave dash is no tilde (R4: 〜 kept) | `a〜b` | `<p>a~b</p>` | fail | `text-wave-dash-kept` (M615) |
| P | and a tilde is no wave dash | `a~b` | `<p>a〜b</p>` | fail | `text-wave-dash-kept-reverse` (M615) |
| I | an asterisk operator is the asterisk (one glyph: PDF text layers write ∗ where pages print *) | `a∗b` | `<p>a*b</p>` | pass | `text-asterisk-operator-is-asterisk` (M616) |
| I | and an asterisk is the asterisk operator | `a*b` | `<p>a∗b</p>` | pass | `text-asterisk-operator-is-asterisk-reverse` (M616) |
| I | a wave dash on both sides is itself | `a〜b` | `<p>a〜b</p>` | pass | `text-wave-dash-same` (M615) |
| I | full-width digits | `12` | `１２` | pass | `text-fullwidth` |
| I | Arabic yeh in the middle of a word, drawn as the Persian one | `بسيار` | `بسیار` | pass | `text-arabic-yeh-initial` (M442, M443) |
| P | Arabic yeh at the end of a word, which has dots the Persian one lacks | `زيادي` | `زیادی` | fail | `text-arabic-yeh-final` |
| P | the Hebrew gershayim is a mark of its own, not the ASCII double quote (principle: the fold never changes which character is written) | `צה"ל` | `צה"ל` against `צה״ל` (U+05F4) | fail | `text-gershayim-kept` (M550) |
| I | zero-width space | `ab` | `a` U+200B `b` | pass | `text-zero-width` |
| I | a soft hyphen inside a letter-digit code | `10AUG23` | `10A` U+00AD `UG23` | pass | `text-invisible-in-code` |
| I | combining strike overlay on each letter (U+0336) | `the total due` | `the total due` with U+0336 after each letter of `total` | pass | `text-overlay-strike` |
| I | combining short stroke overlay (U+0335) | `the total due` | `the total due` with U+0335 after each letter of `total` | pass | `text-overlay-short-strike` |
| I | combining low line (U+0332) | `the total due` | `the total due` with U+0332 after each letter of `total` | pass | `text-overlay-underline` |
| I | footnote marker in brackets | `Smith` | `Smith[1]` | pass | `text-footnote` |
| I | a raised digit after a unit reads as a flat digit (`kg/m2`) | `kg/m2` | `<p>kg/m<sup>2</sup></p>` | pass | `text-sup-unit-digit` |
| I | a raised digit reads as a flat digit | `R2` | `<p>R<sup>2</sup></p>` | pass | `text-sup-letter-r2` |
| I | a one-letter host alone: the raised run is a mark | `R` | `<p>R<sup>2</sup></p>` | pass | `text-sup-host-alone` |
| I | a raised letter reads as a letter | `xn` | `<p>x<sup>n</sup></p>` | pass | `text-sup-letter-n` |
| I | a two-digit mark after a name | `Smith` | `<p>Smith<sup>12</sup></p>` | pass | `text-sup-name-two-digits` |
| I | a three-digit mark | `Smith` | `<p>Smith<sup>123</sup></p>` | pass | `text-sup-three-digits` |
| I | a four-digit mark | `Smith` | `<p>Smith<sup>1234</sup></p>` | pass | `text-sup-four-digits` |
| I | a four-digit run read as text | `Smith1234` | `<p>Smith<sup>1234</sup></p>` | pass | `text-sup-four-digits-text` |
| I | a bracketed number of five digits is a mark | `Smith` | `<p>Smith [12345]</p>` | pass | `text-sup-bracket-long` |
| I | a glued run of four raised glyphs after a name is a mark | `Smith` | `<p>Smith⁴⁵⁶⁷</p>` | pass | `text-sup-glyph-long` |
| I | a raised word after a name is a mark, removed | `Smith and` | `<p>Smith<sup>abcd</sup> and</p>` | pass | `text-sup-word-run` |
| P | a raised digit changed is another digit (no mark reading helps the gold's) | `kg/m3` | `<p>kg/m<sup>2</sup></p>` | fail | `text-sup-changed-digit` |
| I | a raised mark after a fraction glyph is a mark (`½<sup>1</sup>`), as at any other host | `add 1/2 cup` | `<p>add ½<sup>1</sup> cup</p>` | pass | `text-mark-after-fraction-sup` |
| I | a bracketed mark after a fraction glyph | `add 1/2 cup` | `<p>add ½[1] cup</p>` | pass | `text-mark-after-fraction-bracket` |
| I | a dagger after a fraction glyph | `add 1/2 cup` | `<p>add ½† cup</p>` | pass | `text-mark-after-fraction-dagger` |
| I | a raised mark after `¼` | `add 1/4 cup` | `<p>add ¼<sup>1</sup> cup</p>` | pass | `text-mark-after-fraction-quarter` |
| I | a raised letter run after a raised-digit fraction | `add ¹/₄ cup` | `<p>add ¹/₄<sup>a</sup> cup</p>` | pass | `text-mark-after-fraction-letters` |
| I | a long raised run after `¾` | `add 3/4 cup` | `<p>add ¾<sup>abcd</sup> cup</p>` | pass | `text-mark-after-fraction-long` |
| I | a raised mark between two CJK characters, each a word of its own | `中文测试结果` | `<p>中文<sup>1</sup>测试结果</p>` | pass | `text-mark-inside-cjk` |
| I | a raised mark after a word folded with a middot | `A·B` | `<p>A·B<sup>1</sup></p>` | pass | `text-mark-after-middot-word` |
| I | a raised mark between a number and its unit, set apart from the unit | `50 μm` | `<p>50<sup>1</sup> μm</p>` | pass | `text-mark-between-number-and-unit` |
| I | a bracketed mark between a number and its unit | `50 μm` | `<p>50 [1] μm</p>` | pass | `text-mark-bracket-between-number-and-unit` |
| I | a raised mark and a dagger side by side are one optional run | `Smith and` | `<p>Smith<sup>1</sup>† and</p>` | pass | `text-mark-two-adjacent` |
| I | a raised mark glued before the first word of a heading | `Introduction` | `<h1><sup>1</sup>Introduction</h1>` | pass | `text-mark-leading-heading` |
| I | a raised mark glued before the first word of a list item | `Hello world` | `<ul><li><sup>1</sup>Hello world</li></ul>` | pass | `text-mark-leading-item` |
| I | a full-width yen sign is the yen sign (NFKC) | `paid ¥500` | `<p>paid ￥500</p>` | pass | `text-currency-fullwidth-yen` |
| I | the same, the gold written full-width | `paid ￥500` | `<p>paid ¥500</p>` | pass | `text-currency-fullwidth-yen-gold` |
| I | a full-width pound sign is the pound sign | `£5` | `<p>￡5</p>` | pass | `text-currency-fullwidth-pound` |
| I | a full-width dollar sign is the dollar sign | `$5` | `<p>＄5</p>` | pass | `text-currency-fullwidth-dollar` |
| P | a small em dash (NFKC: an em dash) is no minus sign | `-5` | `<p>﹘5</p>` | fail | `text-small-em-dash-not-a-sign` |
| I | a struck run that holds overlay-struck letters is read with only those letters out | `Ann Lee` | `<p><s>Ann o̶l̶d̶ Lee</s></p>` | pass | `text-strike-run-with-overlay` |
| I | and the run read whole, overlay letters as plain ones | `Ann old Lee` | `<p><s>Ann o̶l̶d̶ Lee</s></p>` | pass | `text-strike-run-with-overlay-whole` |
| I | words drawn with a strike overlay are optional, as `<s>` words: the page read without them holds the claim | `Name: Ann Lee` | `<p>Name: A̶n̶n̶ L̶e̶ Ann Lee</p>` | pass | `text-overlay-struck-words` (M265) |
| I | a dagger glued after a word that ends in a joiner (a Malayalam chillu written with U+200D) is a mark | `aന്‍ b` | `<p>aന്‍† b</p>` | pass | `text-mark-after-zwj-chillu` |
| I | a dagger glued after a word that ends in a combining mark | `café b` | `<p>café† b</p>` | pass | `text-mark-after-combining-end` |
| I | a full-width solidus in a fraction is the solidus | `add 1/2 cup` | `<p>add 1／2 cup</p>` | pass | `text-width-solidus-fraction` |
| I | the same, the gold written full-width | `add 1／2 cup` | `<p>add 1/2 cup</p>` | pass | `text-width-solidus-gold` |
| I | a full-width dollar sign is the dollar sign | `$5` | `<p>＄5</p>` | pass | `text-width-dollar` |
| I | a full-width cent sign is the cent sign | `¢5` | `<p>￠5</p>` | pass | `text-width-cent` |
| I | a full-width won sign is the won sign | `₩5` | `<p>￦5</p>` | pass | `text-width-won` |
| I | a full-width percent sign is the percent sign | `5%` | `<p>5％</p>` | pass | `text-width-percent` |
| P | a 1-3 letter run after a number keeps its case (`nm` is not `NM`) | `775 nm` | `<p>775 NM</p>` | fail | `text-unit-caps-lower` |
| P | a 1-3 letter run after a number keeps its case (`nM` is not `NM`) | `775 nM` | `<p>775 NM</p>` | fail | `text-unit-caps-molar` |
| P | an all-caps unit reads as no other unit (`mm` is not `NM`) | `775 mm` | `<p>775 NM</p>` | fail | `text-unit-caps-other` |
| P | a 1-3 letter run after a number keeps its case (`775 nm` is not `775 nM`) | `775 nm` | `<p>775 nM</p>` | fail | `text-unit-mixed-case` |
| P | a minus after a blank is a sign: the page without it is another number (`I -5`, `I5`) | `I -5` | `<p>I5</p>` | fail | `text-sign-after-blank-dropped` |
| P | a minus after a blank is a sign: the page with the blank only is another number | `I -5` | `<p>I 5</p>` | fail | `text-sign-after-blank-spaced` |
| P | the same after a word that is no unit | `go -5` | `<p>go5</p>` | fail | `text-sign-after-blank-word` |
| I | a minus after a blank, kept | `I -5` | `<p>I -5</p>` | pass | `text-sign-after-blank-kept` |
| P | a hyphen glued between a letter and a digit is no free sign either: `I-5` is not `I5` | `I-5` | `<p>I5</p>` | fail | `text-sign-glued-hyphen` |
| I | footnote marker in `<sup>` | `Probiotic` | `<p>Probiotic<sup>1</sup></p>` | pass | `text-sup-marker` |
| I | a fill run of underscores between two words of the gold is no text, as the page's is none | `Code Postal _____ Commune :` | `<p>Code Postal Commune :</p>` | pass | `text-gold-fill-run` |
| I | footnote marker in `<sup>` inside the string | `Smith and Jones` | `<p>Smith<sup>1</sup> and Jones</p>` | pass | `text-sup-inside` |
| I | a raised `0` of TeX inside a run of digits after a letter run is that digit (it never raised an error) | `Centre - KK0000` | `<p>Centre - KK$^{0}$000</p>` | pass | `text-tex-zero-in-digits` |
| I | a signed exponent after two one-letter units joined by a blank, written raised (law: unit exponent) | `g L−1` | `<p>g L<sup>−1</sup></p>` | pass | `text-unit-exponent-raised` (M317) |
| I | the same exponent written with raised glyphs | `g L−1` | `g L⁻¹` | pass | `text-unit-exponent-glyph` |
| P | a raised run is one atom: a longer caret exponent is another exponent | `x²` | `<p>x^23</p>` | fail | `text-raised-longer-caret` |
| P | a longer run of superscript glyphs is another exponent | `x²` | `<p>x²³</p>` | fail | `text-raised-longer-glyph` (M688) |
| P | a longer `<sup>` run is another exponent | `x²` | `<p>x<sup>23</sup></p>` | fail | `text-raised-longer-sup` (M688) |
| P | ...and an edit to spend does not make the run's later glyph a free cell (a digit inserted after the matched exponent is an edit to a number) | `x²` (md 1) | `<p>x²³</p>` | fail | `text-raised-longer-glyph-edit` (M593) |
| P | ...the same for a longer caret exponent | `x^2` (md 1) | `<p>x^23</p>` | fail | `text-raised-longer-caret-edit` (M593) |
| P | ...and for a longer `<sup>` run | `x2` (md 1) | `<p>x<sup>23</sup></p>` | fail | `text-raised-longer-sup-edit` (M593) |
| P | a bare caret takes the maximal run of digits and letters: `x^2x` is `x` raised to `2x` | `x²` | `<p>x^2x</p>` | fail | `text-raised-letter-caret` |
| P | a raised run is inserted whole or not at all: a letter put at the head of a caret exponent is no free edit | `e^x` | `<p>e^qx</p>` | fail | `text-raised-inserted-head` (M685) |
| P | a raised run set between a single-letter base and an exponent sign (`-` after a one-letter base, `+`, `−`) with no blank is text, not a footnote mark: `e^q-x` is no `e^-x` | `e^-x` | `<p>e^q-x</p>` | fail | `text-raised-inserted-sign` (M685, M687) |
| I | a footnote mark glued to a word and a dash is a mark (free): the dash is punctuation, not an exponent sign | `d'Avaray-who` | `<p>d'Avaray⁵—who</p>` | pass | `text-raised-mark-before-dash` (M687) |
| I | ...and a hyphen after a raised run glued to a prose word is punctuation too | `d'Avaray-who` | `<p>d'Avaray⁵-who</p>` | pass | `text-raised-mark-before-hyphen` (M687) |
| P | a plain gold run of digits or letters meets a raised run whole: a raised run that holds more is another run (`Quartile2` is not in `Quartile<sup>e2</sup>`) | `Quartile2` | `<p>Quartile<sup>e2</sup></p>` | fail | `text-raised-extra-letter` (M690) |
| I | ...and the same run raised is the run | `Quartile2` | `<p>Quartile<sup>2</sup></p>` | pass | `text-raised-equal-plain-gold` (M690) |
| P | a 1-3 letter run after a number keeps its case in a range (`10th–100th` is not `10TH–100TH`) | `10th–100th` | `<p>10TH–100TH</p>` | fail | `text-ordinal-range-caps` (M691) |
| P | a 1-3 letter run after a number keeps its case in a range (`10nm–20nm` is not `10NM–20NM`) | `10nm–20nm` | `<p>10NM–20NM</p>` | fail | `text-unit-range-caps` (M691) |
| P | a 1-3 letter run after a date keeps its case as after a number (`13.02.1999 ALL` is not `13.02.1999 all`) | `13.02.1999 ALL` | `<p>13.02.1999 all</p>` | fail | `text-code-after-date-caps` (M692) |
| I | a word after a degree sign and a blank is a word: `45° Min` is `45° min` | `45° Min` | `<p>45° min</p>` | pass | `text-degree-blank-word` (M693) |
| P | a swap that makes a word after a number a unit costs two edits, not one: `1 SE` is not found in `1 ES` at a budget of one (the unit reads exact, with its space; found at two) | `1 SE` (md 1) | `<p>1 ES</p>` | fail | `text-word-swapped-into-unit` (M208) |
| I | a glyph exponent inside a lowered run reads as bare: `kg⁻¹` is `<sub>kg⁻¹</sub>` (the sign is never read twice) | `kg⁻¹` | `<p><sub>kg⁻¹</sub></p>` | pass | `text-glyph-exponent-in-sub` (M696) |
| I | ...in a whole line of lowered words | `3、在 101.325 kPa 压力下，加热 0.010 mol·kg⁻¹ 的蔬糖水溶液至开始沸腾的一瞬` | `<sub><p>3、在 101.325 kPa 压力下，加热 0.010 mol·kg⁻¹ 的蔬糖水溶液至开始沸腾的一瞬</p></sub>` | pass | `text-glyph-exponent-in-sub-line` (M696) |
| P | the letters of a digit-letter code are read one by one: a middle run changed is another code (`9A1B` is not `9q1B`) | `9A1B` | `<p>9q1B</p>` | fail | `text-code-middle-letter` (M689) |
| P | ...and the last run changed too | `9A1B` | `<p>9A1q</p>` | fail | `text-code-end-letter` (M689) |
| I | a raised digit glyph glued to a word and a hyphen is a footnote mark (free), as `x²-y` is; the `<sup>` letter run `e^q-x` is text | `e^-x` | `<p>e^7-x</p>` | pass | `text-raised-glyph-before-hyphen` (M685, M687) |
| P | the gold's whole run must be the output's: a shorter exponent is another exponent | `x^23` | `<p>x²</p>` | fail | `text-raised-shorter-caret` |
| P | the same for a gold of glyphs and a shorter `<sup>` run | `x²³` | `<p>x<sup>2</sup></p>` | fail | `text-raised-shorter-sup` |
| P | a raised run is a letter at a word edge: `x²` is not in `x²y`, as `cat` is not in `cats` | `x²` | `<p>x²y</p>` | fail | `text-raised-word-edge` |
| P | the same for a `<sup>` run | `x²` | `<p>x<sup>2</sup>y</p>` | fail | `text-raised-word-edge-sup` |
| P | and a caret exponent | `x^2` | `<p>x^2y</p>` | fail | `text-raised-word-edge-caret` |
| P | a caret with a space after it is a literal caret, not an exponent | `a ^ b` | `<p>a b</p>` | fail | `text-caret-spaced` (M591) |
| P | a caret with no base is a literal caret | `^2` | `<p>2</p>` | fail | `text-caret-alone` (M591) |
| P | another typed exponent is another exponent | `x^4` | `<p>x<sup>5</sup></p>` | fail | `text-caret-other` (M591) |
| P | another exponent digit is another exponent | `g L−2` | `<p>g L<sup>−1</sup></p>` | fail | `text-unit-exponent-other` (M317) |
| I | a chain of unit exponents, each written raised, is the gold chain written plain (law: unit exponent chain) | `kon (M−1s−1)` | `<p>kon (M<sup>−1</sup>s<sup>−1</sup>)</p>` | pass | `text-unit-chain-raised` (M328, M334) |
| I | the same chain as TeX with blanks inside the math | `kon (M−1s−1)` | `$k_{on}$ (M $^{-1}$ s $^{-1}$ )` | pass | `text-unit-chain-tex-spaced` |
| P | a changed exponent of a chain is another exponent | `kon (M−1s−2)` | `<p>kon (M<sup>−1</sup>s<sup>−1</sup>)</p>` | fail | `text-unit-chain-other` |
| I | a Malayalam chillu written as consonant + virama + ZWJ, with a ZWNJ after a letter, is the atomic chillu (law: indic joiners) | `ക്ലിക്ക് എഴുതാൻ` | `<p>ക്ലിക്ക്‌ എഴുതാന്‍</p>` | pass | `text-chillu-legacy` (M330) |
| P | another chillu is another letter | `എഴുതാൻ` | `<p>എഴുതാൽ</p>` | fail | `text-chillu-other` |
| I | a product of units in TeX text groups, with blanks inside the group and around the middle dot, is the gold's product (law: text group blanks) | `−252.79 kJ·mol⁻¹` | `<p>$-252.79 \text{ kJ} \cdot \text{mol}^{-1}$</p>` | pass | `text-cdot-text-group` (M331) |
| P | another exponent of the product is another exponent | `−252.79 kJ·mol⁻¹` | `<p>$-252.79 \text{ kJ} \cdot \text{mol}^{-2}$</p>` | fail | `text-cdot-text-group-other` |
| I | the tilde operator and `\sim` are the ASCII tilde (law: one tilde) | `pressures ~ 1 bar.` | `<p>pressures $\sim 1$ bar.</p>` | pass | `text-tilde-sim` (M332) |
| P | a tilde is not a hyphen or an almost-equal sign | `pressures ~ 1 bar.` | `<p>pressures ≈ 1 bar.</p>` | fail | `text-tilde-other` |
| I | a lowered digit after a closing bracket reads as one after a letter (law: group count) | `Mg(OH)₂ x` | `<p>Mg(OH)2 x</p>` | pass | `text-subscript-bracket` (M333) |
| P | another digit is another count | `Mg(OH)₂ x` | `<p>Mg(OH)3 x</p>` | fail | `text-subscript-bracket-other` |
| I | one to three of `† ‡ * § ¶` glued to a word is a footnote mark, free like a raised one | `Total revenue` | `Total† revenue` | pass | `text-glued-footnote` |
| P | a raised `#` is not a footnote mark anywhere (reader.md:51) | `Smith and Jones` | `<p>Smith<sup>#</sup> and Jones</p>` | fail | `text-raised-hash-mark` |
| P | a `#` glued to a word is text (`C#`), not a footnote mark | `Smith and Jones` | `<p>Smith# and Jones</p>` | fail | `text-glued-hash-is-text` |
| I | a gold word of capitals meets the same capitals | `the US market today` | `<p>the US market today</p>` | pass | `text-caps-word-exact` |
| I | a gold word of capitals folds like any word at Words: `US` meets `us`; its case is exact only where the gold sets `exact_case` | `the US market today` | `<p>the us market today</p>` | pass | `text-caps-word-lowered` |
| P | with `exact_case` the capitals are exact: `US` is not `us` | `the US market today` (exact case) | `<p>the us market today</p>` | fail | `text-caps-word-lowered-exact` |
| I | and the same capitals meet, with `exact_case` | `the US market today` (exact case) | `<p>the US market today</p>` | pass | `text-caps-word-exact-same` |
| I | a gold word with a lower-case letter: `Us` meets `us` | `the Us market today` | `<p>the us market today</p>` | pass | `text-caps-word-mixed-gold` |
| I | a caseless letter beside capitals changes nothing: `ABCא` meets `abcא` (and with `exact_case` it does not) | `see ABCא data today` | `<p>see abcא data today</p>` | pass | `text-caps-word-caseless` |
| P | with `exact_case`, `ABCא` is not `abcא` | `see ABCא data today` (exact case) | `<p>see abcא data today</p>` | fail | `text-caps-word-caseless-exact` |
| I | a lower-case letter of another script: `COVIDα` meets `covidα` at Words | `see COVIDα data today` | `<p>see covidα data today</p>` | pass | `text-caps-word-cased-greek` |
| I | one capital letter: `A` meets `a` | `A plan for today` | `<p>a plan for today</p>` | pass | `text-caps-word-single` |
| I | a lower-case gold word meets the page's capitals | `the us market today` | `<p>the US market today</p>` | pass | `text-caps-word-page-caps` |
| I | a ligature set in a word of capitals is its letters in capitals, where the case is kept | `OﬃCE work` (exact case) | `<p>OFFICE work</p>` | pass | `text-ligature-capital-word` |
| I | and the other way round | `OFFICE work` (exact case) | `<p>OﬃCE work</p>` | pass | `text-ligature-capital-word-reverse` |
| I | a ligature in a lower-case or capitalised word is its letters in lower case | `Oﬃce` (exact case) | `<p>Office</p>` | pass | `text-ligature-lower-word` |
| P | a capital word is not the capitalised word where the case is kept, ligature or not | `OFFICE` (exact case) | `<p>Oﬃce</p>` | fail | `text-ligature-case-kept` |
| I | the `ς` of a word of capitals is its capital sigma, where the case is kept | `ΛΟΓΟς test` (exact case) | `<p>ΛΟΓΟΣ test</p>` | pass | `text-final-sigma-capital-word` |
| I | and the other way round | `ΛΟΓΟΣ test` (exact case) | `<p>ΛΟΓΟς test</p>` | pass | `text-final-sigma-capital-word-reverse` |
| I | a final sigma is the sigma in a claim that keeps its case too: ς is the form of σ, not a case | `λόγοσ` (exact case) | `<p>λόγος</p>` | pass | `text-final-sigma-exact` |
| I | and the other way round | `λόγος` (exact case) | `<p>λόγοσ</p>` | pass | `text-final-sigma-exact-reverse` |
| P | but the capital is another case of the letter where the case is kept | `λόγος` (exact case) | `<p>ΛΌΓΟΣ</p>` | fail | `text-final-sigma-exact-capital` |
| I | a raised numerator, a slash and a lowered denominator is the fraction after a word as at the start of a text | `1/4` | `<p>a¹/₄</p>` | pass | `text-case-fraction-after-word` |
| I | and as the glued form of the vulgar glyph | `¹/₄` | `<p>a¹/₄</p>` | pass | `text-case-fraction-after-word-glyph` |
| P | a raised numerator over a plain denominator is an exponent: `x²/y` holds no `1/4` (nor a `2/y`) | `2/y` | `<p>x²/y</p>` | fail | `text-case-fraction-plain-denominator` |
| P | an underscore between characters is no box separator: only a blank or a `|` is | `123` | `<p>1_2_3</p>` | fail | `text-comb-underscore` |
| P | and the same on the gold's side | `1_2_3` | `<p>123</p>` | fail | `text-comb-underscore-gold` |
| I | a `|` draws a box: in a barred run every cell is one, a trailing letter too (`1|2|A` is `12A`) | `12A` | `<p>1\|2\|A</p>` | pass | `text-comb-bar-letter` |
| I | outer bars go with a barred run, the letter cell too (`|1|8|5|A|` is `185A`) | `185A` | `<p>\|1\|8\|5\|A\|</p>` | pass | `text-comb-bar-outer-letter` |
| I | and the same on the gold's side | `1\|2\|A` | `<p>12A</p>` | pass | `text-comb-bar-letter-gold` |
| I | two letters after the digits of a barred run | `12AS` | `<p>1\|2\|A\|S</p>` | pass | `text-comb-bar-letters` |
| I | a comb of capitals is read joined (the page is read as written too, so a word spelled with blanks still passes: the accepted either-reading trade-off) | `JMA` | `<p>J M A</p>` | pass | `text-comb-capitals` |
| I | inline markup on one box of capitals changes nothing | `JMA` | `<p>J <b>M</b> A</p>` | pass | `text-comb-capitals-markup` |
| I | inline markup on a box of a barred run changes nothing | `12A` | `<p>1\|<b>2</b>\|A</p>` | pass | `text-comb-bar-markup-letter` |
| I | a comb with inline markup on one box is the same comb (reader rule 4) | `123` | `<p>1 <b>2</b> 3</p>` | pass | `text-comb-inline-markup` (M581) |
| P | a raised box is not inline markup: it has a meaning of its own, and joins no comb | `123` | `<p>1 <sup>2</sup> 3</p>` | fail | `text-comb-raised-box` |
| P | a Greek kappa stays Greek in a Latin word: `κ` is not `k` | `the NFkB pathway is on` | `<p>the NFκB pathway is on</p>` | fail | `text-greek-kappa` (M583) |
| P | another Greek letter stays Greek in a Latin word: `ρ` is not `p` | `the pi value is on` | `<p>the ρi value is on</p>` | fail | `text-greek-rho` (M583) |
| P | a Greek capital Nu is not `N` | `the TIN value is on` | `<p>the TIΝ value is on</p>` | fail | `text-greek-nu-capital` (M583) |
| I | the Turkish capital `İ` is the letter whose lower case is `i` and a dot above | `the İstanbul trip` | `<p>the i̇stanbul trip</p>` | pass | `text-turkish-dotted-capital` |
| P | `İ` is not `I`, and not a plain `i` | `the İstanbul trip` | `<p>the Istanbul trip</p>` | fail | `text-turkish-dotted-plain-i` |
| P | a plain `I` is not `İ` | `the Istanbul trip is long` | `<p>the İstanbul trip is long</p>` | fail | `text-turkish-dotted-plain-i-reverse` |
| I | the dotless `ı` is the lower case of `I` | `the ıstanbul trip` | `<p>the Istanbul trip</p>` | pass | `text-turkish-dotless-capital` |
| P | and of no other letter: `ı` is not `i` | `the ıstanbul trip` | `<p>the istanbul trip</p>` | fail | `text-turkish-dotless-plain-i` |
| I | `I` and `i` keep their case-free reading | `the Istanbul trip` | `<p>the istanbul trip</p>` | pass | `text-turkish-latin-case` |
| P | a ZWNJ between two Persian letters that join is drawn (a half space): `می‌خواهم` is not `میخواهم` | `می‌خواهم` | `<p>میخواهم</p>` | fail | `text-joiner-persian` |
| I | and meets the same ZWNJ | `می‌خواهم` | `<p>می‌خواهم</p>` | pass | `text-joiner-persian-same` |
| I | a ZWNJ after a letter that joins nothing after it (alef) is inert | `ا‌ب` | `<p>اب</p>` | pass | `text-joiner-after-alef` |
| P | a ZWNJ after a virama before a consonant is drawn: `ಕ್‌ಷ` is not `ಕ್ಷ` | `ಕ್‌ಷ` | `<p>ಕ್ಷ</p>` | fail | `text-joiner-kannada` |
| I | a joiner between Latin letters is inert | `a‌b` | `<p>ab</p>` | pass | `text-joiner-latin` |
| I | a joiner at the edge of a word is inert | `text` | `<p>text‍</p>` | pass | `text-joiner-edge` |
| I | the atomic Malayalam chillu is the consonant, virama and ZWJ | `ൻ` | `<p>ന്‍</p>` | pass | `text-joiner-chillu` |
| P | a ZWJ between two emoji is drawn (a sequence) | `👨‍👩` | `<p>👨👩</p>` | fail | `text-joiner-emoji` |
| P | an asterisk between operands is text | `5 3` | `5*3` | fail | `text-glued-footnote-between` |
| I | inside a number `’` and `'` are one grouping separator | `CHF 1'250.00` | `CHF 1’250.00` | pass | `text-number-apostrophe` |
| P | a space grouping is another spelling | `CHF 1'250.00` | `CHF 1 250.00` | fail | `text-number-space-grouping` |
| I | leader dots | `Name 5` | `Name ........ 5` | pass | `text-leaders` |
| I | a run of three dots (or `…`) glued before a number is layout, not a leading decimal point; letters glued to the text still fail | `2 000` | `<p>Recettes ...2 000 ........</p>` | pass | `text-ellipsis-before-number` |
| I | a footnote mark written as raised TeX (`$^{\S}$`, `\(^{\dagger}\)`) is the raised mark, as `<sup>§</sup>` is | `History of cancer§` | `<p>History of cancer$^{\S}$ next</p>` | pass | `text-tex-section-mark` |
| I | bullet at the start of a line | `Item one` | `• Item one` | pass | `text-bullet` |
| I | word broken at a line end | `developers` | `develop- ers` | pass | `text-line-hyphen` |
| I | hyphenated compound broken at a line end | `self-aware` | `self- aware` | pass | `text-compound` |
| I | checkbox written another way | `☒ Yes` | `<p><input type=checkbox checked> Yes</p>` | pass | `text-checkbox` |
| I | a checked box in any listed form: `✕ ❌ ⬛ ●`, `[v]`, `[☑]`, `\boxtimes`, an element with `aria-checked=true`, a Wingdings character | `Q ☒ Yes` | `<p>Q <span role=checkbox aria-checked=true></span> Yes</p>` | pass | `text-checkbox-forms` |
| I | a variation selector after a box glyph (`✔️`) | `Q ☒ Yes` | `<p>Q ✔️ Yes</p>` | pass | `text-checkbox-variation` |
| I | a gold square that opens a list item is a bullet: any bullet, or none, meets it | `■ Optional filters` | `<ul><li>• Optional filters</li></ul>` | pass | `text-checkbox-bullet` |
| I | a lone `X` or `×` read as the checked box the gold has | `Name ☒ Done` | `<p>Name X Done</p>` | pass | `text-checkbox-lone-x` |
| I | a tick and a cross each equal the neutral checked box | `Name ✓ Done` | `<p>Name ☒ Done</p>` | pass | `text-checkbox-tick-cross` |
| I | a bracketed footnote mark in `<sup>` after a space | `☒ je n'autorise pas (2)` | `<p>☑ je n'autorise pas <sup>(2)</sup></p>` | pass | `text-footnote-sup-space` |
| I | a variable in math | `U test` | `$U$ test` | pass | `text-math-letter` |
| I | a symbol in math | `3σ` | `$3\sigma$` | pass | `text-math-symbol` |
| I | a symbol written in LaTeX, the gold a character | `¬p` | `$\neg p$` | pass | `text-math-negation` |
| I | a relation written in LaTeX, the gold a character | `a≠b` | `$a \ne b$` | pass | `text-math-relation` |
| I | words in `\mbox` in math | `x if y` | `$x\mbox{ if } y$` | pass | `text-math-words` |
| I | a colon between two numbers in math (a time or a ratio) | `1:22` | `$1:22$` | pass | `text-math-colon` |
| I | a degree sign written `^\circ`, a number after it | `09° 15` | `$09^\circ 15$` | pass | `text-math-degree` |
| I | a range of digits inside `\text` in math | `x 12-34` | `$\text{x 12-34}$` | pass | `text-math-text-range` |
| I | a unit's exponent in math is the one the text writes | `24 h−1` | `24 $h^{-1}$` | pass | `text-math-unit-exponent` |
| I | a run of two units with their exponents in math is the run the text writes | `kon (M−1s−1)` | `<p>$k_{on} (M^{-1}s^{-1})$</p>` | pass | `text-math-unit-exponent-run` |
| I | a number inside `\( \)` is found as inside `$` | `r = −0.23` | `\( r = -0.23^b \)` | pass | `text-math-delimiters` |
| I | a source line break between a number and its unit matches the gold's blank | `50 W/kg` | `<p>50\nW/kg</p>` | pass | `text-unit-line-break` |
| I | a paragraph break between two numbers is the gold's blank | `AB 12 14 CD` | `<p>AB 12</p><p>14 CD</p>` | pass | `text-block-break-between-numbers` |
| I | a paragraph break after a list comma between numbers is the gold's blank | `1, 2` | `<p>1,</p><p>2</p>` | pass | `text-block-break-after-list-comma` |
| I | a break between a sign and its number is the gold's blank (T7) | `− 0.687` | `<p>−<br>0.687</p>` | pass | `text-break-after-sign` |
| I | a cell boundary between a currency sign and its number is the gold's blank | `$ 422,091` | `<table><tr><td>$</td><td>422,091</td></tr></table>` | pass | `text-currency-cell-break` |
| I | an en dash, em dash or minus sign is the hyphen (rule dash_signs) | `a-b` | `<p>a–b</p>` | pass | `text-dash-sign-fold` |
| I | a hyphen (also U+2010, U+2011) with a blank on each side, after a word and before a number, is a separator (rule separator_dash) | `net - 5` | `<p>net ‑ 5</p>` | pass | `text-separator-dash` |
| I | a match may start at a letter / non-letter boundary inside a glued run (rule window_edges) | `¾` | `<p>a¾</p>` | pass | `text-window-letter-edge` |
| I | a number after a letter and a hyphen is found without the sign (rule window_edges) | `5` | `<p>x-5</p>` | pass | `text-window-sign-split` |
| I | a typed caret exponent the gold writes as text is the raised run, so math holds it | `x^2` | `$x^2$` | pass | `text-caret` |
| I | a longer raised run is one atom in each form: the caret form of x²³ | `x^23` | `<p>x²³</p>` | pass | `text-raised-whole-caret` |
| I | a footnote letter the gold copies glued to its word (`bOne`) is found in `<sup>b</sup>One`: the blank the page reads beside a raised run is layout, never a character of the run | `bOne man` | `<p><sup>b</sup>One man</p>` | pass | `text-raised-label-glued` |
| I | the same after a sentence, as a verbatim gold writes it | `women. bOne man` | `<p>women. <sup>b</sup>One man</p>` | pass | `text-raised-label-glued-mid` |
| I | and the gold that writes the blank | `b One man` | `<p><sup>b</sup>One man</p>` | pass | `text-raised-label-glued-spaced` |
| I | a claim cut inside a `$` span reads its caret as the page's span does (`$ax^2 + bx`) | `the condition $ax^2 + bx` | `<p>the condition $ax^2 + bx + c = 0$ holds</p>` | pass | `text-caret-open-dollar` |
| P | a `$` before a digit is a price, not math: the caret after it is raised | `costs $5 and x^2` | `<p>costs $5 and x^3</p>` | fail | `text-caret-open-dollar-price` |
| I | a caret exponent is read across inline markup, as the words of a line are: `x^<b>2</b>` is `x^2` | `x^2` | `<p>x^<b>2</b></p>` | pass | `text-caret-across-markup` |
| I | a base in markup | `x^2` | `<p><b>x</b>^2</p>` | pass | `text-caret-across-markup-base` |
| I | a caret in markup | `x^2` | `<p>x<b>^</b>2</p>` | pass | `text-caret-across-markup-caret` |
| I | and the `<sup>` form | `x^23` | `<p>x<sup>23</sup></p>` | pass | `text-raised-whole-sup` |
| I | a typed caret exponent is the raised run, as a Unicode superscript is (law caret-is-superscript) | `10^2` | `<p>10²</p>` | pass | `text-caret-glyph` (M591) |
| I | a typed caret exponent is the raised run, as `<sup>` is | `x^4` | `<p>x<sup>4</sup></p>` | pass | `text-caret-sup` (M591) |
| I | the same, with the caret on the output's side | `x⁴` | `<p>x^4</p>` | pass | `text-caret-sup-gold` (M591) |
| I | a caret exponent glued to a unit reads as the raised digit does (either reading: a footnote mark or the glued digit) | `kg/m^2` | `<p>kg/m2</p>` | pass | `text-caret-unit` (M591) |
| I | a signed caret exponent | `m^-1` | `<p>m⁻¹</p>` | pass | `text-caret-sign` (M591) |
| I | a braced caret exponent is read without its braces | `x^{n}` | `<p>x<sup>n</sup></p>` | pass | `text-caret-braced` (M591) |
| I | a raised digit glued after a letter is a footnote mark or the gold's glued digit (rule sup_digits) | `m²` | `<p>m<sup>2</sup></p>` | pass | `text-sup-digit-glued` |
| I | the gold may spell the raised digit as a plain digit | `Leng1` | `<p>Leng<sup>1</sup></p>` | pass | `text-sup-digit-plain` |
| I | a final sigma is the sigma (rule final_sigma) | `λόγοσ` | `<p>λόγος</p>` | pass | `text-final-sigma` |
| I | the blank between a quantity and its unit is free (rule qty_space_free) | `5 kg` | `<p>5kg</p>` | pass | `text-qty-space` |
| I | a cell seam is the blank of a gold digit group (rule group_seam) | `1 000` | `<table><tr><td>1</td><td>000</td></tr></table>` | pass | `text-group-seam-spaced` |
| I | a cell boundary between a sign and its number is the gold's blank (rule sign_join) | `- 5` | `<table><tr><td>-</td><td>5</td></tr></table>` | pass | `text-sign-cell-break` |
| I | a paragraph break between a currency sign and its number is the gold's blank | `$ 422,091` | `<p>$</p><p>422,091</p>` | pass | `text-currency-block-break` |
| I | a leader run between two words is the gold's blank (M306) | `Excellent Line Regulation Typ. 0.02%/V` | `<p>Excellent Line Regulation ..... Typ. 0.02%/V</p>` | pass | `text-leader-between-words` |
| I | a gold that writes a leader run (four dots) meets the page's, and the page's other interior run is its blank | `x.... a b` | `<p>x.... a .... b</p>` | pass | `text-leader-gold-dots` |
| P | a gold that writes three dots meets the page's, but a page's other three dots are text, not the gold's blank (three dots are an ellipsis) | `x... a b` | `<p>x... a ... b</p>` | fail | `text-leader-gold-ellipsis` |
| P | three dots between two words are text: the page does not hold the gold without them | `Line Regulation` | `<p>Line ... Regulation</p>` | fail | `text-leader-three-dots-interior` |
| I | four dots between two words are layout: the gold without them is found | `Line Regulation` | `<p>Line .... Regulation</p>` | pass | `text-leader-four-dots-interior` |
| I | four dots the gold writes between two words are layout on the gold's side too: the page without them holds it | `Line .... Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-four-dots-interior` |
| P | three dots the gold writes between two words are text: the page without them does not hold it | `Line ... Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-three-dots-interior` |
| P | 3 middot glyphs between two words of the page are text (one leader predicate for every leader glyph): the gold without them is not found | `Line Regulation` | `<p>Line ··· Regulation</p>` | fail | `text-leader-page-middot-3` |
| P | 3 middot glyphs between two words of the gold are text: the page without them does not hold the gold | `Line ··· Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-middot-3` |
| I | 4 middot glyphs between two words of the page are layout (one leader predicate for every leader glyph): the gold without them is found | `Line Regulation` | `<p>Line ···· Regulation</p>` | pass | `text-leader-page-middot-4` |
| I | 4 middot glyphs between two words of the gold are layout: the page without them holds the gold | `Line ···· Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-middot-4` |
| P | 3 hyphen glyphs between two words of the page are text (one leader predicate for every leader glyph): the gold without them is not found | `Line Regulation` | `<p>Line --- Regulation</p>` | fail | `text-leader-page-hyphen-3` |
| P | 3 hyphen glyphs between two words of the gold are text: the page without them does not hold the gold | `Line --- Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-hyphen-3` |
| I | 4 hyphen glyphs between two words of the page are layout (one leader predicate for every leader glyph): the gold without them is found | `Line Regulation` | `<p>Line ---- Regulation</p>` | pass | `text-leader-page-hyphen-4` |
| I | 4 hyphen glyphs between two words of the gold are layout: the page without them holds the gold | `Line ---- Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-hyphen-4` |
| P | 3 endash glyphs between two words of the page are text (one leader predicate for every leader glyph): the gold without them is not found | `Line Regulation` | `<p>Line ––– Regulation</p>` | fail | `text-leader-page-endash-3` |
| P | 3 endash glyphs between two words of the gold are text: the page without them does not hold the gold | `Line ––– Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-endash-3` |
| I | 4 endash glyphs between two words of the page are layout (one leader predicate for every leader glyph): the gold without them is found | `Line Regulation` | `<p>Line –––– Regulation</p>` | pass | `text-leader-page-endash-4` |
| I | 4 endash glyphs between two words of the gold are layout: the page without them holds the gold | `Line –––– Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-endash-4` |
| P | 3 emdash glyphs between two words of the page are text (one leader predicate for every leader glyph): the gold without them is not found | `Line Regulation` | `<p>Line ——— Regulation</p>` | fail | `text-leader-page-emdash-3` |
| P | 3 emdash glyphs between two words of the gold are text: the page without them does not hold the gold | `Line ——— Regulation` | `<p>Line Regulation</p>` | fail | `text-leader-gold-emdash-3` |
| I | 4 emdash glyphs between two words of the page are layout (one leader predicate for every leader glyph): the gold without them is found | `Line Regulation` | `<p>Line ———— Regulation</p>` | pass | `text-leader-page-emdash-4` |
| I | 4 emdash glyphs between two words of the gold are layout: the page without them holds the gold | `Line ———— Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-emdash-4` |
| I | eight dots the gold writes between two words are layout on the gold's side too | `Line ........ Regulation` | `<p>Line Regulation</p>` | pass | `text-leader-gold-eight-dots-interior` |
| I | eight dots between two words are layout on the page's side | `Line Regulation` | `<p>Line ........ Regulation</p>` | pass | `text-leader-eight-dots-interior` |
| I | the closing dollar of a math span is no currency sign before digits | `FL160` | `<p>$FL$160</p>` | pass | `text-math-closing-dollar` |
| I | a hyphen at a line end of a table cell joins its word, a short second part too | `Meet` | `<table><tr><td>Me-\net</td></tr></table>` | pass | `text-wrap-cell-short-part` |
| I | middle dot as a decimal point | `2.3` | `2·3` | pass | `text-middot` |
| I | a raised decimal point without a leading zero | `·2480550383` | `.2480550383` | pass | `text-leading-middot` |
| I | dashes glued to a number are a leader | `Revenue 5` | `Revenue -----5` | pass | `text-glued-dash` |
| I | a leader the gold writes between two words and a short struck run later on the page compose: the page without both is the gold | `start a .... b mid and end` | `<p>start a b <s>old</s> mid and end</p>` | pass | `text-leader-gold-struck-page` |
| I | a leader in the gold at one place and a leader on the page at another are layout independently: one word text each side | `one .... two three four` | `<p>one two three .... four</p>` | pass | `text-leader-both-sides-apart` |
| I | with `exact_case`, four dots between two words of the page are layout too (a leader is layout at every point) | `Line Regulation` (exact case) | `<p>Line .... Regulation</p>` | pass | `text-leader-exact-case-page` |
| I | with `exact_case`, four dots the gold writes between two words are layout: the page without them holds it | `Line .... Regulation` (exact case) | `<p>Line Regulation</p>` | pass | `text-leader-exact-case-gold` |
| P | with `exact_case`, three dots between two words are text, as at every point | `Line Regulation` (exact case) | `<p>Line ... Regulation</p>` | fail | `text-leader-exact-case-three` |
| I | with `exact_case`, the case as printed | `iPhone` (exact case) | `I bought an iPhone` | pass | `text-exact-case-kept` (M15a) |
| I | with `exact_case`, every other difference still folds | `Total Due` (exact case) | `<p><b>Total</b>  Due</p>` | pass | `text-exact-case-folds` (M15a) |
| I | with `exact_case`, a word broken at a line end in its case | `Developers` (exact case) | `Develop- ers` | pass | `text-exact-case-line-hyphen` (M15a) |
| I | with `exact_case`, a checkbox word in another case is still the one mark | `[Checked] Yes` (exact case) | `[checked] Yes` | pass | `text-exact-case-checkbox` |
| I | with `exact_case`, an unchecked word in capitals is still the one mark | `[unchecked] No` (exact case) | `[UNCHECKED] No` | pass | `text-exact-case-unchecked` |
| I | a raised digit is the plain digit (at Cased and Words) | `12` | `<p>1<sup>2</sup></p>` | pass | `text-exponent` |
| I | a raised digit after a letter is the plain digit | `m2` | `m²` | pass | `text-superscript` |
| I | a raised digit is the gold's plain digit in that place, not a free footnote mark | `a. 2 Au` | `<p>a. <sup>2</sup> Au</p>` | pass | `text-sup-plain-digit` |
| I | a raised digit after a standalone word is the gold's digit there | `Name 1` | `<p>Name <sup>1</sup></p>` | pass | `text-sup-after-word` |
| I | plain text written as inline LaTeX, padded, is the text it renders | `(n = 15)` | `<p>($ n=15 $)</p>` | pass | `text-math-plain-padded` |
| I | plain text with a TeX symbol written as inline LaTeX is the text it renders | `<0.40 to ≥0.30 g/L` | `<p>$ <0.40 to \ge0.30 g/L $</p>` | pass | `text-math-plain-markup` |
| I | a padded word in dollars is the word, in a table cell as in the text | `Total` | `<table><tr><td>$ Total $</td></tr></table>` | pass | `text-math-plain-padded-word` |
| I | a padded span around one number or one value is math, as it renders | `5 kg` | `<p>$ 5 kg $</p>` | pass | `text-math-padded-value` |
| I | a raised `th` written in math is the text it renders | `on 15th June` | `<p>on 15$ ^{th} $ June</p>` | pass | `text-math-plain-raised` |
| I | a hyphen between two capitalized parts is a word edge: the word after it is found alone | `Surgeon was killed` | `The Art-Surgeon was killed` | pass | `text-hyphen-edge` |
| I | a hyphen between two capitalized parts is a word edge: the word before it is found alone | `Art` | `Art-Surgeon was killed` | pass | `text-hyphen-edge-start` |
| I | a colon between two capitalized parts is a word edge too | `Surgeon was` | `Art:Surgeon was` | pass | `text-colon-edge` |
| I | a hyphen after a single capital is a word edge | `Direktur Politeknik` | `U-Direktur Politeknik` | pass | `text-hyphen-initial-edge` |
| I | a hyphen after an all-caps run is a word edge | `Report was` | `ABC-Report was` | pass | `text-hyphen-allcaps-edge` |
| I | an enclosed numeral meets itself | `① Further Growth` | `<p>① Further Growth</p>` | pass | `text-enclosed-numeral` |
| I | the other compatibility forms still fold (`™` is `TM`) | `TM` | `<p>™</p>` | pass | `text-compat-trademark` |
| I | a parenthesized numeral folds as NFKC folds it, to what it prints | `see (1)` | `<p>see ⑴</p>` | pass | `text-enclosed-parenthesized` |
| I | a raised digit after a hyphen is the gold's digit | `iMyc-2` | `<p>iMyc-<sup>2</sup></p>` | pass | `text-sup-after-hyphen` |
| P | a raised digit that is another digit than the gold's fails | `a. 2 Au` | `<p>a. <sup>3</sup> Au</p>` | fail | `text-sup-other-digit` |
| I | a raised run of any length directly after a struck run is an interlined correction, free to leave out (either reading, no length cliff) | `this little entry` | `<p>this <del>little</del><sup>tiny</sup> entry</p>` | pass | `text-sup-interlined` (M323) |
| I | a footnote mark the gold does not write stays free | `a. Au` | `<p>a. <sup>2</sup> Au</p>` | pass | `text-sup-unwritten-mark` |
| I | two letters swapped, within 1 edit | `Total` (md 1) | `Toatl` | pass | `text-transposition` |
<!-- /cases -->

Arabic yeh (ي, U+064A) and Persian yeh (ی, U+06CC), and Arabic kaf (ك, U+0643) and Persian keheh (ک, U+06A9), draw the same glyph at the start and in the middle of a word and differ at its end and alone (two dots below, an inner mark), and the alef maksura (ى, U+0649) draws the dotless glyph of ی at the end of a word and alone. Each pair is one letter exactly where its glyphs agree, and two letters elsewhere (law `arabic_joining`; relations M442 and M443; cases text-arabic-yeh-initial, text-arabic-yeh-final): `بسيار` is found in `بسیار`, `زيادي` is not found in `زیادی`, and ي is never ى. The position follows the Arabic joining rules from the neighbouring letters of the word (a mark is transparent and a ZWNJ breaks the join; the ZWNJ itself is kept where it is drawn between two letters that join, so `می‌خواهم` is not `میخواهم`, case `text-joiner-persian`; a letter that joins only the one before it, such as alef or dal, leaves the next letter initial). It reads the same in every text claim.

A soft hyphen, a left-to-right or right-to-left mark, a word joiner or a byte order mark is no text wherever it stands, inside a code that mixes letters and digits (`10AUG23`, `A12B`) as inside a word (law `invisible_inside_token`; relations M430 and M431): the gold `10AUG23` is found in `10A<SHY>UG23`, and the gold that holds one is found in the page without it; another character still fails.

What it does not look at, so a wrong output passes:

<!-- cases:text-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a gold range written tight is found spaced on both sides (law N2) | `12.20-13.20` | `12.20 - 13.20` | pass | `text-range-spaced` |
| B | with `exact_case`, text styled to look uppercase counts as the case it is written in | `nasa` (exact case) | `<p><span style='text-transform:uppercase'>nasa</span></p>` | pass | `text-exact-case-css-lower` |
| I | a short struck run written as an inline `line-through` style is struck as `<del>` is (one predicate: tags, overlay, style) | `Smith and Jones` | `<p>Smith <span style="text-decoration:line-through">wrong</span> and Jones</p>` | pass | `text-strike-css` (M535) |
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
| P | a gold range spaced on both sides, tightened on one: the page's `-13.20` is a signed number (law N2) | `12.20 - 13.20` | `12.20 -13.20` | fail | `text-range-tightened` |
| P | an edit budget never pays for a number's separator: a list comma for a space | `Total 1,2 items` (md 1) | `Total 1 2 items` | fail | `text-list-comma-no-edit` |
| P | a changed letter | `Total` | `Totel` | fail: `[chain] 'Total' not found within 0 edits at Words` | `text-changed` |
| P | a negation left out of a page | `¬p` | `<p>p</p>` | fail | `text-math-negation-dropped` |
| P | a changed digit in a math span's time | `1:22` | `$1:23$` | fail | `text-math-colon-changed` |
| P | a changed exponent on a unit in math | `24 h−2` | `24 $h^{-1}$` | fail | `text-math-unit-exponent-changed` |
| P | a `<br>` is a break, not the blank a unit binds across (W2a) | `10 kg` | `<p>10<br>kg</p>` | fail | `text-unit-br` |
| P | a break is a blank: a gold with none between its currency sign and number fails | `$422,091` | `<p>$</p><p>422,091</p>` | fail | `text-currency-break-glued` |
| P | a minus sign U+2212 is not a separator dash: it is the sign (rule separator_dash) | `net - 5` | `<p>net − 5</p>` | fail | `text-separator-minus` |
| P | a match never starts inside a digit run (rule window_edges) | `5` | `<p>a105</p>` | fail | `text-window-digit-run` |
| P | nor at a letter / digit seam: a unit is not found in a quantity | `kg` | `<p>5kg</p>` | fail | `text-window-unit-seam` |
| P | a digit glued after a letter is no number of its own | `5` | `<p>x5</p>` | fail | `text-window-letter-digit` |
| P | a different digit does not match a raised mark (rule sup_digits) | `m³` | `<p>m<sup>2</sup></p>` | fail | `text-sup-digit-other` |
| P | a cell seam is no digit group of a glued gold (rule group_seam) | `1000` | `<table><tr><td>1</td><td>000</td></tr></table>` | fail | `text-group-seam-glued` |
| P | a break is a blank: a gold with none between its sign and number fails | `-5` | `<table><tr><td>-</td><td>5</td></tr></table>` | fail | `text-sign-cell-break-glued` |
| P | another currency sign across a break still fails | `€ 422,091` | `<p>$</p><p>422,091</p>` | fail | `text-currency-break-other-sign` |
| P | another number across a break still fails | `$ 422,091` | `<p>$</p><p>422,092</p>` | fail | `text-currency-break-other-number` |
| P | a break is a blank: a gold with none between its digits fails | `AB 1214 CD` | `<p>AB 12</p><p>14 CD</p>` | fail | `text-block-break-numbers-glued` |
| P | underscores glued to a word of the gold are text, not a fill | `see token____ here` | `<p>see token here</p>` | fail | `text-gold-underscores-glued` |
| P | a changed digit across a paragraph break still fails | `AB 12 14 CD` | `<p>AB 12</p><p>15 CD</p>` | fail | `text-block-break-numbers-changed` |
| P | a gold with no blank after its comma fails against the split | `1,2` | `<p>1,</p><p>2</p>` | fail | `text-block-break-list-comma-glued` |
| P | a gold with no blank after its sign fails against the split (SS1) | `−0.687` | `<p>−</p><p>0.687</p>` | fail | `text-break-after-sign-glued` |
| P | two dots between two words are no leader | `Excellent Line Regulation Typ. 0.02%/V` | `<p>Excellent Line Regulation .. Typ. 0.02%/V</p>` | fail | `text-leader-two-dots-between-words` |
| P | a leader is a blank: a gold with none between its letters fails | `ab` | `<p>a.....b</p>` | fail | `text-leader-glued-no-blank` |
| P | a leader where the gold has another character fails | `a-b` | `<p>a ..... b</p>` | fail | `text-leader-other-character` |
| P | a unit in the next block is no unit of the number | `10 kg` | `<p>10</p><p>kg</p>` | fail | `text-unit-block-break` |
| P | more edits than `max_diffs` | `Total` (md 1) | `Tutel` | fail | `text-over-budget` |
| P | each inserted letter is an edit | `lorem ipsum dolor sit amet` (md 2) | `lorem izpsum dolqor sit amjet` | fail | `text-inserted` |
| P | a text at the edge of the page gets no extra edits | `lorem ipsum` (md 2) | `abc xxxem ipsum` | fail | `text-page-edge` |
| P | a dropped diacritic | `naïve` | `naive` | fail | `text-diacritic` |
| P | dropped punctuation | `Mr. Smith` | `Mr Smith` | fail | `text-punctuation` |
| P | a middle-dot separator after a letter | `A·1` | `A.1` | fail | `text-middot-letter` |
| P | a middle-dot separator after a CJK character | `太原·2020` | `太原.2020` | fail | `text-middot-cjk` |
| P | a dropped thousands separator | `1,240` | `1240` | fail | `text-thousands` |
| P | decimal comma for a point | `1.5` | `1,5` | fail | `text-decimal-comma` |
| P | a number in scientific notation split, within the budget | `Rate 1e3 per s` (md 2) | `Rate 1 3 per s` | fail | `text-sci-split` |
| P | a dropped currency sign | `$5.00` | `5.00` | fail | `text-currency-lost` |
| P | an extra word inside | `Hello World` | `Hello big World` | fail | `text-extra-word` |
| P | words swapped | `Hello World` | `World Hello` | fail | `text-word-order` |
| P | checked against unchecked | `☒ Yes` | `<p><input type=checkbox> Yes</p>` | fail | `text-checkbox-state` |
| P | a flipped box, within the budget: a box is never one edit | `Yes ☒ No ☐` (md 1) | `<p>Yes ☐ No ☐</p>` | fail | `text-checkbox-indivisible` |
| P | a dropped box, within the budget | `Yes ☒ No ☐` (md 1) | `<p>Yes ☒ No</p>` | fail | `text-checkbox-dropped` |
| P | a tick against a cross: a yes-mark is not a no-mark | `Name ✓ Done` | `<p>Name ✗ Done</p>` | fail | `text-checkbox-tick-vs-cross` |
| P | a bracket glued to a word is code, not a box | `a[x]` | `<p>a☒</p>` | fail | `text-checkbox-code` |
| P | a `×` between two operands is no box | `2 × 3` | `<p>2 ☒ 3</p>` | fail | `text-checkbox-product` |
| P | a look-alike character | `l` | `1` | fail | `text-homoglyph` |
| P | markdown stars printed in html inside a word (glued to its end they are a footnote mark) | `Total Due` | `To**tal** Due` | fail | `text-literal-stars` |
| I | a struck run of any length is optional: a long one (here 5 words, 25 characters) is left out as a short one is (law: struck text is read both ways) | `Smith and Jones` | `<p>Smith <del>wrong text that is long here</del> and Jones</p>` | pass | `text-strike-long` |
| I | a struck run of two words is optional | `Smith and Jones` | `<p>Smith <del>wrong text</del> and Jones</p>` | pass | `text-strike-2-words` |
| I | a struck run of three words is optional | `Smith and Jones` | `<p>Smith <del>wrong text here</del> and Jones</p>` | pass | `text-strike-3-words` |
| I | a struck word of 20 characters is optional | `Smith and Jones` | `<p>Smith <del>abcdefghijklmnopqrst</del> and Jones</p>` | pass | `text-strike-20-chars` |
| I | a struck word of 21 characters is optional | `Smith and Jones` | `<p>Smith <del>abcdefghijklmnopqrstu</del> and Jones</p>` | pass | `text-strike-21-chars` |
| P | a word that is not struck is still compared: a long struck run does not excuse another word | `Smith and Jones` | `<p>Smith <del>wrong text that is long here</del> and Jonas</p>` | fail | `text-strike-long-other` |
| I | a raised run of any length is read as a mark (removed) and as text: a positive claim passes on either | `Smith and Jones` | `<p>Smith <sup>wrong text</sup> and Jones</p>` | pass | `text-sup-long-run` (M323) |
| I | a raised word of 4 to 12 characters is read as a mark (removed) and as text | `this little entry` | `<p>this little <sup>tiny</sup> entry</p>` | pass | `text-sup-not-after-strike` |
| P | a superscript after a digit is an exponent, not a marker | `10 cells` | `<p>10<sup>5</sup> cells</p>` | fail | `text-sup-exponent` |
| P | a sign after leaders | `Revenue 4.8` | `Revenue ....... -4.8` | fail | `text-sign-after-leaders` |
| P | with `exact_case`, a changed letter case | `iPhone` (exact case) | `I bought an iphone` | fail | `text-exact-case` (M15a) |
| P | with `exact_case`, an acronym in lower case | `NASA` (exact case) | `Nasa launched` | fail | `text-exact-case-acronym` |
| P | with `exact_case`, a word broken at a line end in another case | `Developers` (exact case) | `develop- ers` | fail | `text-exact-case-line-hyphen-wrong` (M15a) |
| P | with `exact_case`, an uppercase gold on text that only looks uppercase (`text-transform`) | `NASA` (exact case) | `<p><span style='text-transform:uppercase'>nasa</span></p>` | fail | `text-exact-case-css-upper` |
| P | with `exact_case`, a capital on text in small caps written in lower case | `Nasa` (exact case) | `<p><span style='font-variant:small-caps'>nasa</span></p>` | fail | `text-exact-case-small-caps` |
| P | a case change that changes letters | `straße` | `STRASSE` | fail | `text-case-mapping` |
| I | a blank beside `=` between a word and a number is free (law: space_charged_words, operator_blanks): `n=22464` is `n = 22464` | `Cannabis (n=22464)` | `<p>Cannabis (n = 22464)</p>` | pass | `text-op-blank-eq` |
| I | and the other way round | `Cannabis (n = 22464)` | `<p>Cannabis (n=22464)</p>` | pass | `text-op-blank-eq-reverse` |
| I | a blank beside `+` between a number and a number is free | `60+ 5432` | `<p>60 + 5432</p>` | pass | `text-op-blank-plus` |
| I | and the other way round | `60 + 5432` | `<p>60+5432</p>` | pass | `text-op-blank-plus-reverse` |
| P | a space dropped between two letters costs an edit (law: space_charged_words) | `Total Due` | `TotalDue` | fail | `text-spacing` |
| P | with `exact_case`, the string only in an image description: alt text is not page text (law: alt_text_out) | `Total` (exact case) | `<img alt='Total'>` | fail | `text-exact-case-alt` |
| P | a wrong digit inside the math fails | `(n = 15)` | `<p>($ n=16 $)</p>` | fail | `text-math-plain-wrong-digit` |
| P | a hyphen is an edge on its own side only: a letter glued on the other side holds the word (law: word_edges) | `Surgeon` | `Art-Surgeons` | fail | `text-hyphen-edge-other-side` |
| P | a hyphen inside a lower-case compound joins it: the second half is not found alone (law: word_edges) | `toxic here` | `it is non-toxic here` | fail | `text-hyphen-lower-compound` |
| P | a line-end hyphen wrap joins its word: the first half is not found alone (law: word_edges) | `compose peace` | `to compose peace- makers` | fail | `text-hyphen-wrap-joined` |
| P | the word before a dropped hyphen is not an edge (law: word_edges) | `Surgeon was` | `ArtSurgeon was` | fail | `text-hyphen-dropped` |
| P | an enclosed numeral is not another one | `② Further Growth` | `3 Further Growth` | fail | `text-enclosed-other-number` |
| P | an enclosed numeral is not its digit | `① Further Growth` | `1 Further Growth` | fail | `text-enclosed-not-digit` (M584) |
| P | nor a two-digit enclosed numeral its number | `11 items` | `⑪ items` | fail | `text-enclosed-not-number` (M584) |
| P | the bare digit for a parenthesized numeral costs its brackets | `see 1` | `<p>see ⑴</p>` | fail | `text-enclosed-parenthesized-bare` |
| P | a longer word holds the string: a word is matched whole (law: word_edges) | `Total` | `Totally` | fail | `text-longer-word` |
| P | a letter glued to a number makes one word (law: glue_edges) | `4.8` | `a4.8` | fail | `text-letter-beside` |
| I | a gold that is a bare number is found in the number part of a quantity (law: number_in_qty) | `5.00` | `$5.00` | pass | `text-currency-extra` |
| P | the string only in an image description: alt text is not page text (law: alt_text_out) | `Total` | `<img alt='Total'>` | fail | `text-alt` |
| I | without a unit dictionary, a superscript digit after a letter is a free mark (law: marks_free) | `area in m is` | `<p>area in m<sup>2</sup> is</p>` | pass | `text-sup-unit` (M323) |
| P | a unit changed within the budget: units are exact (law: qty_atomic) | `Rate 5%` (md 1) | `Rate 5‰` | fail | `text-budget-unit` |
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
| P | a digit before the number | `4.8` | `14.8` | fail | `edge-digit-before` |
| P | a minus sign glued before | `4.8` | `-4.8` | fail | `edge-sign` |
| P | a plus sign glued before | `4.8` | `+4.8` | fail | `edge-plus` |
| P | a separator and a digit after | `4.8` | `4.8.5` | fail | `edge-separator` |
| I | one clean copy is enough | `4.8` | `-4.8 and 4.8` | pass | `edge-one-clean` |
| I | a hyphen after a letter or digit is not a sign | `4.8` | `12-4.8` | pass | `edge-hyphen` |
| I | parentheses, a percent sign and a full stop around a bare number gold (law: number_in_qty) | `4.8` | `(4.8%).` | pass | `edge-paren` |
| I | a number written with a decimal comma inside a closed bracket is found as written, not only as a list (law: bracket_decimal) | `47,5%` | `<p>population (47,5% en 2020).</p>` | pass | `edge-paren-decimal-comma` |
| P | a gold ending in a digit is guarded at that end | `x1` | `x12` | fail | `edge-end-digit` |
| P | a gold ending in a letter is not either: `x1y` is one word (law: word_edges) | `x1` | `x1y` | fail | `edge-end-letter` |
| P | spacing removed, then judged on the spaced text | `1 2` | `123` | fail | `edge-squeeze-glued` |
| I | a gold of two boxes is the number joined, which the page holds (two boxes are a comb) | `1 2` | `12 3` | pass | `edge-squeeze-spaced` |
| I | a spaced copy of two boxes is the number joined (two boxes are a comb) | `40` | `400 4 0` | pass | `edge-glued-and-spaced` |
| I | digits spaced out, one per box, are the number joined (rule: comb_runs) | `305357` | `3 0 5 3 5 7` | pass | `edge-squeeze-digits` |
| P | a space dropped between a word and a number costs an edit (law: space_charged_words) | `Total 40` | `Total40` | fail | `edge-squeeze-word` |
| I | a blank before, after or around a plus-minus sign between numbers (law: N1) | `2.14 ±0.14` | `2.14±0.14` | pass | `edge-pm-blanks` |
| P | a changed digit beside a plus-minus sign | `2.14 ± 0.14` | `2.14±0.15` | fail | `edge-pm-digit` |
| I | a blank on both sides of a range dash between numbers (law: N2) | `36 – 50` | `36-50` | pass | `edge-range-dash-blanks` |
| P | a blank on one side only is a sign or a dangling dash (law: N2) | `36 -50` | `36-50` | fail | `edge-range-dash-one-sided` |
| P | the blank between a sign and its number costs (SS1) | `−0.018` | `− 0.018` | fail | `edge-sign-blank` |
| I | a blank after a `;` between numbers (law: N3) | `(3828;10778)` | `(3828; 10778)` | pass | `edge-semicolon-blank` |
| I | a blank after a `:` between numbers (law: N3) | `48:105-9.` | `48: 105-9.` | pass | `edge-colon-blank` |
| P | an hour and two-digit minutes are one time, not respaced | `12:30` | `12: 30` | fail | `edge-colon-time` |
| I | a blank before a `(` after a number (law: N3) | `37(30;44)` | `37 (30; 44)` | pass | `edge-bracket-after-number` |
| P | a blank after a `,` between numbers may be a grouping or a decimal (law: N3) | `32,24,22` | `32, 24, 22` | fail | `edge-comma-blank` |
| P | a digit group's blank is exact | `1 000` | `1000` | fail | `edge-group-blank` |
| P | with `max_diffs` 1, an exact match is still guarded | `Total: 40` (md 1) | `Total: 400` | fail: `[qty_atomic] 'Total: 40' not found within 1 edits at Words` | `edge-fuzzy` |
<!-- /cases -->

A fuzzy match (one that spends an edit) is not checked here; a gold with a digit keeps its numbers
exact instead ([Numbers are exact](#numbers-are-exact)).

## Numbers are exact

A gold that holds a digit must match with each of its numbers whole and unchanged, at any `max_diffs`: an edit
may not change, add, drop, split or join a number (`qty_atomic`), and the matched text may not end inside one. A number is digit runs joined by a single `.` between digits, or by a
single `,` before one to three digits: `1.2`, `1,2`, `1,240`, `12.05.2021`. A comma before four or more digits
(`7,2016`) is punctuation for text claims (and `7,2016` is not `7, 2016`, case `vb-list-comma`; note that the
number-arg loader in [present-number.md](present-number.md#how-the-gold-is-read) accepts `,` before four or more
digits such as `1,2345` as a decimal comma). A leading `.`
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
edit to drop, as do a list dash (`- 5` in the middle of a text) and a space-dash-space (`3 - 2`), and
`verbatim` reads it the same way (`COVID-19` against `COVID 19` costs one edit there too): a page often
writes such an id as `COVID 19` or `A12`, and a budget exists for that kind of noise. A unit exponent written with a space reads as a signed number (`qty_atomic`, case `vb-unit-exponent`): a gold's
`kg-1` is not matched by `kg -1`, and `dm -3` is not matched by `dm-3`. A `+` or `±` between two values (`6% ± 2%`, `1 +2`) is an operator, not a sign. The cost of this narrow rule: a minus written right after a Latin letter (`x-5`) reads as a hyphen, so
a budget can still drop it, and a spaced minus in the middle of a text (`was − 5`) is not guarded. `order` and
`table_cell` apply the same rule ([order.md](order.md#how-it-compares-with-present),
[table_cell.md](table_cell.md#blind-spots)).

<!-- cases:text-numbers -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | with an edit to spend, a different number | `Total: 41` (md 1) | `Total: 400` | fail: `[chain] 'Total: 41' not found within 1 edits at Words` | `text-fuzzy-wrong-gold` |
| P | a changed digit | `Total: 41` (md 3) | `Total: 40` | fail | `num-fuzzy-digit` |
| I | a number one digit per box (two boxes are a comb) | `Total: 41` (md 1) | `Total: 4 1` | pass | `num-fuzzy-split` |
| P | a number split by a point | `Total: 41` (md 3) | `Total 4.1` | fail | `num-fuzzy-point` |
| P | a letter read as a digit adds a number | `Total 41` (md 1) | `Tota1 41` | fail | `num-fuzzy-added` |
| P | two numbers joined | `Pages 1 to 2` (md 3) | `Pages 12` | fail | `num-fuzzy-joined` |
| P | a dropped thousands separator joins two numbers | `1,000` (md 1) | `1000` | fail | `num-fuzzy-thousands` |
| P | a comma for the decimal point | `Rate 1.2 per` (md 1) | `Rate 1,2 per` | fail | `txt-decimal-comma` |
| P | a decimal point dropped | `Rate 1.2 per` (md 2) | `Rate 12 per` | fail | `txt-decimal-dropped` |
| P | a lost plus sign | `Dose +1.55 mg` (md 2) | `Dose 1.55 mg` | fail | `txt-plus-lost` |
| P | a lost plus-minus sign | `Dose ±0.3 mg` (md 2) | `Dose 0.3 mg` | fail | `txt-plus-minus-lost` |
| P | a leading point is part of the number | `Area .5 ha` (md 2) | `Area 5 ha` | fail | `txt-leading-point` |
| P | a zero the page adds before a leading point is a digit the guard refuses | `Area .150 (4.07)` (md 1) | `Area 0.150 (4.07)` | fail | `txt-leading-zero` |
| I | a space after a comma between numbers is free | `CI (1.13, 3.99) here` (md 1) | `CI (1.13,3.99) here` | pass | `txt-comma-space` |
| P | a space dropped from a date list joins two numbers into one quantity (law: qty_atomic) | `on 12, 19 November 2012` (md 1) | `on 12,19 November 2012` | fail | `txt-comma-space-date` |
| P | a digit of another script is another number | `3.` (md 1) | `๓.` | fail | `num-fuzzy-script` |
| P | a lost minus sign | `Net -5 total` (md 2) | `Net 5 total` | fail | `txt-sign-lost` |
| P | a minus sign added | `Net 5 total` (md 2) | `Net -5 total` | fail | `txt-sign-added` |
| P | a lost minus sign inside brackets | `Margin (-5)` (md 2) | `Margin (5)` | fail | `txt-sign-bracket` |
| I | a minus written as `−` or an en dash | `Net -5 total` (md 1) | `Net −5 total` | pass | `txt-sign-spelling` |
| I | a hyphen after a letter or between figures is no sign: dropping one is an edit | `Case A-12 ok` (md 1) | `Case A12 ok` | pass | `txt-hyphen` |
| I | a letter edit beside a number | `Total: 41` (md 1) | `Totel: 41` | pass | `num-fuzzy-letter` |
| I | full-width digits fold first | `Room 3` (md 1) | `Room ３` | pass | `num-fuzzy-fullwidth` |
| I | a number after the matched text is outside it | `Figure 3` (md 1) | `Figure 3 2019 data` | pass | `num-fuzzy-after` |
<!-- /cases -->

A raised decimal point directly before a digit folds to `.`, unless the character before it is a letter, a closing
bracket or a CJK character: `·79` matches `.79`, as do `3·31`, `p<·05`, `≈·5`, `(·5)`, `-·25` and `£·5`. After a
letter, a closing bracket or a CJK character the dot separates or multiplies and stays: `A·1`, `太原·2020`, `(a)·1`
and `x)·2` stay distinct from `A.1`, `太原.2020`, `(a).1` and `x).2`. The same rule is in
[reader.md](reader.md#a-decimal-point-written-raised).

## Math spans and their limits

A `$...$` span of math is read as the text it renders. A span that is more than we read stays as written, with its dollars, and a test that runs from the words before it into it fails: one with more than 4 rendered blanks (blanks a math mode renders as nothing, as in `2 . 5 5`, do not count), or more than 120 characters. The limits keep two prices (`$5 ... $6`) from being read as math.

Law `text_groups_are_prose`: the limits count math mode only. The content of a text-mode group (`\text`, `\textbf`, `\textit`, `\textrm`, `\textsf`, `\texttt`, `\mbox`, also under `\underline`) is words: its blanks and characters do not count, and it is read as the words it renders. `please note $\textbf{retain a copy of this request}$` holds `please note retain a copy`; `please note $retain a copy of this request$` does not (relations M468 to M471).

## Numbers of ordered lists

Law `ol_enumerators`: the number a browser draws before each `<li>` of an `<ol>` is text the page shows, and the reader writes it (`1. `; `type` `a`, `A`, `i`, `I`; `start`; `<li value>`; CSS `list-style` is ignored, so decimal; an item of a `<ul>` has none). It is read as a footnote mark is: free where the gold does not write it, and found where the gold does. `2. X` holds on the second item of a list, `a. X` on an `<ol type="a">`, `X` on any of them, and `1. X 2. Y` and `X Y` both hold on a list of the two. A wrong number fails (`2. X` on the first item). The number is an optional token everywhere in a text: it is never an edit, it is skipped by a text that does not write it (`address 1 79 Albert` over an item `address 1` and the next `79 Albert`, which the browser numbers `3.`), and it matches a number the text itself writes (`1. Office, Agency, or Court` on the first item; `address 1 3. 79 Albert`); `repeat` counts no copy that opens on a number the text does not itself open with (relations M486, M499, M500). A text found never ends on a number the page did not write, so `repeat` and `absent` count what they counted. The text view (`views.text`) still writes no number: `page_near_empty` counts the item's own text only (an `<ol>` of empty items is a page with no text, case ne-item-number), and `list_markers` reads the items itself (relations M474 to M477).

## Footnote markers

A footnote marker is a `Mark` token. At Text it is kept; from Cased on (so at Words, where `present` reads) a
marker the page carries is free, so a marker inside the gold's span costs nothing (case text-sup-inside). A marker
the gold writes is compared ([reader.md](reader.md)). A marker is:

- a bracketed `[n]` or `[^n]` (one to three digits, or one to three letters or digits after `^`), unless it
  stands between two digits (`12[3]4` keeps it, so the two numbers never join);
- a `<sup>` holding only one to three ASCII digits, or one to three of `*`, `†`, `‡`, `§`, `¶`, `#` (white
  space and inline tags such as a link aside), unless it is an exponent: after a digit (`10<sup>5</sup>`, case
  text-sup-exponent), after a 1 to 3 letter unit (`m<sup>2</sup>`, `PL<sup>1</sup>`, `reading/reader/qtyscan.py:is_short_letter_run`, case text-sup-unit), or on a word that is
  an operand of `+`, `−`, `=`, `×`, `÷`, `<`, `>`, `≤`, `≥` (glued or one blank away) or of an ASCII `-` with a blank on
  both sides (`x<sup>2</sup> + y` is not `x + y`); an en or em dash is no operator (`x<sup>2</sup> – y` passes `x – y`);
- one to three of `†`, `‡`, `*`, `§`, `¶` glued to the end of a word or number on the page (`Total†`, `5*`, case text-glued-footnote),
  free like a raised one (a symbol the gold writes stays text); between operands (`5*3`, case text-glued-footnote-between), alone, or opening a list item the
  symbol is text, and at Text it is kept;
- plain text written as inline LaTeX is the text it renders, for `present` and every claim that finds text (`order`, `repeat`, `table_cell` alike): `($ n=15 $)` is `(n = 15)`, `$ <0.40 to \ge0.30 g/L $` is `<0.40 to ≥0.30 g/L`, `15$ ^{th} $` is `15th`. The span is read twice, with its blanks dropped as TeX does and with the blanks its author wrote, and either reading may match; a span padded inside its dollars (also on one side) whose body is a formula (a relation, or a sum of numbers) or one number or one value (`$ .77 $`, `$ 5 kg $`, `$ 1 000 $`, `$ 5% $`, `$ −0.5 $`) is math, where a padded body that two prices could write (`$ 5 - 3 $`), or a number that a price follows (`$ 5 $ 6`), stays text; a `table_cell` reads a padded word or text in dollars (`$ Total $`) as its text too. A wrong digit or letter inside the math fails, a math exponent the gold does not write is exact, and a gold that is itself math keeps the reading of [present-latex.md](present-latex.md) (cases text-math-plain-padded, text-math-plain-markup, text-math-plain-raised, text-math-plain-wrong-digit);
- a mark written as raised TeX in a math span after a word (`cancer$^{\dagger}$`, `\(^{\S}\)`, `$cancer^{\P}$`; the commands `\dagger`, `\ddagger`, `\S`, `\P`, `\ast` or the glyph itself) is the raised mark, as `<sup>†</sup>` is (case text-tex-section-mark); a different mark is another mark, and a symbol that is not raised in running math (`$a \S b$`) stays a symbol;
- a raised run with no digit, letters included (`Smith<sup>a</sup>`, `1<sup>st</sup>`), before or after a word: it
  is never a word, so it does not block a match that starts at the Thai, Lao or Khmer text after it.
- struck-through text (`<s>`, `<strike>`, `<del>`, a strike overlay), of any length: the page may be read without it
  (the rule is stated once, in [reader.md](reader.md) "Who reads how"; cases `text-strike-short`, `text-strike-long`);

A signed exponent after two one-letter units joined by a blank (`g L−1`, `W m−2`) is read as the output's raised one is (`g L<sup>−1</sup>`, `g L⁻¹`, cases text-unit-exponent-raised and text-unit-exponent-glyph); another digit is another exponent (case text-unit-exponent-other) (relation M317).

A chain of units each with a signed exponent (`M−1 s−1`, `J mol−1 K−1`, `5 mg L−1 h−1`, `kon (M−1s−1)`) is read the same plain, raised and in any mix of the two, in every claim and a table cell; a blank that a math span (`M $^{-1}$ s`) puts beside a raised exponent is free, a plain or `<sup>` chain keeps its blanks; another digit, a lost sign or a dropped unit is not found (cases text-unit-chain-raised, text-unit-chain-tex-spaced, text-unit-chain-other) (relation M328). Under `exact_case` the units of such a chain keep their case, written plain or raised: `5 S·m²·mol⁻¹` (siemens) is not found in `5 s·m²·mol⁻¹` (seconds) (relation M334).

In Indic scripts a chillu is one letter however it is encoded: the atomic letter (U+0D7A to U+0D7F, U+0D54 to U+0D56) and its legacy sequence consonant + virama + ZWJ are the same text, and a ZWNJ after a letter is free; a different chillu (`ൻ` against `ൽ`) or a missing virama is another text. A ZWNJ or ZWJ elsewhere is dropped only where it draws nothing (the edge of a word, beside a blank or punctuation, between letters of a script that does not join, after an Arabic letter that joins nothing after it) and kept where it is drawn: between two Arabic-script letters that join (`می‌خواهم` is not `میخواهم`), after a virama before a consonant (`ಕ್‌ಷ` is not `ಕ್ಷ`), between emoji (cases text-joiner-*, relation M586) (cases text-chillu-legacy, text-chillu-other) (relation M330).

A product of units written in TeX text groups (`$3 \text{ kJ} \cdot \text{mol}$`, blanks inside the group or around `\cdot`) reads as `\mathrm{kJ} \cdot \mathrm{mol}` and `\text{kJ}\cdot\text{mol}` do, as the gold `3 kJ·mol` (with a number and a signed exponent too, `−252.79 kJ·mol⁻¹`), in every claim; another unit, exponent or number is not found (cases text-cdot-text-group, text-cdot-text-group-other) (relation M331).

The tilde is one symbol however it is typed: `~`, the tilde operator `∼` (U+223C), the full-width `～` and `\sim` read alike, as gold or as page (`at ~ 1 bar` and `at ∼ 1 bar`, `at $\sim 1$ bar`); a hyphen or `≈` is another symbol (cases text-tilde-sim, text-tilde-other) (relation M332).

A lowered digit glued after a closing bracket counts the group as after a letter: the gold `Mg(OH)₂ x` is found in `Mg(OH)2 x` and `Mg(OH)<sub>2</sub> x`, as `pH₂` is in `pH2`; another digit is not found, and a raised digit after a bracket stays printed (cases text-subscript-bracket, text-subscript-bracket-other) (relation M333).

An exponent in math (`$x^2$`, `<math>`) or a superscript character (`x²`) is not a marker. A raised digit after
a letter reads as the plain digit at Cased and Words: `m2` is found in `m²` and in `m<sup>2</sup>` (case
text-superscript). After a 1 to 3 letter unit (`reading/reader/qtyscan.py:is_short_letter_run`) it is the unit's exponent, so a gold that leaves the exponent out is not found
(`m` in `m<sup>2</sup>`; case text-sup-unit). From Cased on, a raised run after a word (`Smith<sup>a</sup>`) or after a struck run
(`this <del>little</del><sup>tiny</sup> entry`, case `text-sup-interlined`) is read two ways (`marks_any`,
[reader.md](reader.md)): as printed (up to three digits/mark characters, or one raised word of up to twelve
characters right after a struck run, are free; longer runs are page text) and with every raised run removed as a
mark, so a positive claim passes on either (`Smith <sup>wrong text</sup> and Jones` holds `Smith and Jones`; case
`text-sup-long-run`). A raised word that is also a unit (`<sup>ab</sup>`) is a mark, never the unit of the signed number after it (`<del>x</del><sup>ab</sup> −1.61` holds `−1.61`, a different number does not); a raised letter run glued after a quote (`”<sup>a</sup>a`) is a free mark, as before a closing quote (M323). A raised ending reads as plain text (`1st` is found in `1<sup>st</sup>`).

When the gold writes a plain digit by itself (one digit, not part of a longer number, `a. 2 Au`, `1 Surat`, `iMyc-2`), the page's raised digit in that place
(`<sup>2</sup>`, `$^{2}$`, `\( ^{2} \)`, `²`) reads as that digit, not as a footnote mark to delete: it passes, and
a raised digit that is another digit fails (case text-sup-plain-digit, text-sup-other-digit). A footnote mark the gold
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
| I | a gold with one box per character against the characters joined | `1 8 5 0 5 2 5 0 5 6 1 1 9 1 3` | `185052505611913` | pass | `comb-gold-spaced` |
| I | the characters joined against a page with one box per character | `185052505611913` | `1 8 5 0 5 2 5 0 5 6 1 1 9 1 3` | pass | `comb-output-spaced` |
| I | boxes drawn as bars | `185052505611913` | `\|1\|8\|5\|0\|5\|2\|5\|0\|5\|6\|1\|1\|9\|1\|3\|` | pass | `comb-bars` |
| I | bars with a space beside each | `18505` | `1 \| 8 \| 5 \| 0 \| 5` | pass | `comb-bars-spaced` |
| I | a gold written with bars against the spaced page | `1\|8\|5\|0\|5` | `1 8 5 0 5` | pass | `comb-gold-bars` |
| I | a comb of letters | `NAF` | `N A F` | pass | `comb-letters` |
| I | a comb inside a longer line | `Numéro 1 8 5 0 5 fin` | `Numéro 18505 fin` | pass | `comb-in-line` |
| P | a changed character in the comb | `1 8 5 0 5` | `1 8 6 0 5` | fail | `comb-changed-digit` |
| I | a character more after the comb: the characters as written hold the gold (the page as written is read too) | `1 8 5` | `1 8 5 0` | pass | `comb-longer` |
| I | two single digits are a comb | `12` | `1 2` | pass | `comb-two-digits` |
| I | three single digits are a comb | `123` | `1 2 3` | pass | `comb-three-digits` |
| I | two single capitals are a comb | `AB` | `A B` | pass | `comb-two-letters` |
| I | a gold of two boxes against the characters joined | `1 2` | `12` | pass | `comb-two-gold` |
| I | a gold of two single capitals against the letters joined | `A B` | `AB` | pass | `comb-two-letters-gold` |
| I | two boxes of the gold inside a longer run of the page, as written | `A B` | `N A B` | pass | `comb-two-in-longer-run` |
| P | a changed character of a two-box comb | `1 2` | `1 3` | fail | `comb-two-changed` |
| P | groups of several characters keep their spaces: a thousands group is not a comb | `1 132 650` | `1132650` | fail | `comb-thousands` |
| P | the thousands group the other way round | `1132650` | `1 132 650` | fail | `comb-thousands-reverse` |
| P | a group of two or more characters beside a space is no comb | `10 000` | `10000` | fail | `comb-ten-thousand` |
| P | an amount with a currency sign | `35 000 €` | `35000 €` | fail | `comb-amount` |
| P | one single character beside groups is no comb | `1 85 05` | `18505` | fail | `comb-mixed-groups` |
| I | a date written with spaces round its printed slashes | `12/03/1980` | `12 / 03 / 1980` | pass | `seg-date` |
| I | a leader run after the text's own full stop | `(52) U.S. Cl.` | `(52) U.S. Cl. ..... 705/41` | pass | `leader-after-period` |
| I | a number list the gold leaves in an open bracket | `(7, 8` | `(7, 8)` | pass | `bracket-list-open` |
| I | a date one digit per box with printed slashes | `12/03/1980` | `1 2 / 0 3 / 1 9 8 0` | pass | `seg-date-boxes` |
| I | a gold with the boxes against the joined date | `1 2 / 0 3 / 1 9 8 0` | `12/03/1980` | pass | `seg-date-gold` |
| I | a phone number in boxes with a printed dash and brackets | `(555) 123-4567` | `(5 5 5) 1 2 3 - 4 5 6 7` | pass | `seg-phone` |
| I | an amount with a printed comma between its boxes | `35,000` | `35 , 000` | pass | `seg-amount` |
| I | a gold with a spaced comma meets any blank beside the comma | `878519 , 878520` | `878519, 878520` | pass | `seg-amount-spaced-gold` |
| I | the same, no blank at all | `878519 , 878520` | `878519,878520` | pass | `seg-amount-spaced-none` |
| I | a French amount: the thousands group keeps its space, the printed comma takes its own | `1 250,00` | `1 250 , 00` | pass | `seg-amount-group` |
| P | a changed digit in a segmented field | `12/03/1980` | `12 / 03 / 1981` | fail | `seg-changed` |
| P | a spaced comma gold still needs its digits | `878519 , 878520` | `878519, 878521` | fail | `seg-amount-spaced-changed` |
| P | a list keeps its reading: a comma with no space before it is no box separator | `1,2,3` | `1, 2, 3` | fail | `seg-list` |
| I | a range spaced on both sides is the tight range (law: N2); a one-sided blank is not (`edge-range-dash-one-sided`) | `10-20` | `10 - 20` | pass | `seg-range` |
| P | words keep their spaces | `Total Due` | `TotalDue` | fail | `comb-words` |
<!-- /cases -->

## Blank fields (`blank_after`)

`present` with `"settings": {"blank_after": true}` asks the opposite of a plain `present`: the content is a form
field's label, and **nothing is written after it**. It catches a system that fills a field the page leaves blank
(`Date of birth: 01/02/1990`, `N/A`, a copy of the printed mask). Two optional roles say where the field ends and
what it prints:

```json
{"test_type": "present", "derivation": "authored", "tags": ["form"],
 "args": {"content": {"text": "Date of birth:", "max_diffs": 0},
          "printed": {"text": "__/__/____", "max_diffs": 0},
          "stops": [{"text": "Name:", "max_diffs": 0}, {"text": "Place of birth:", "max_diffs": 0}]},
 "settings": {"blank_after": true}}
```

- `content`: the label. Every text arg of the test has `max_diffs` 0 (a fuzzy match has no exact boundary), no
  `exact_case`, no `place`; the loader refuses anything else, and `printed` or `stops` without the setting.
- `stops`: every other field label on the page, where this field's region ends. A stop equal to the label is refused.
  Without stops the region runs to the end of the page, so the next field's value counts against the field.
- `printed`: the placeholder the page prints in the field (`__/__/____`, `DD / MM / YYYY`). One copy of it may follow
  the label.
- Struck text is read as everywhere else (law `struck_is_optional`): a struck run (`<s>`, `<del>`, `<strike>`) of any length beside the label is a crossed-out entry and no value, so the field stays blank (`Date of birth: <s>N/A</s>` holds); a struck run beside an unstruck value, and the value alone, fill it.

**The test passes when every occurrence of the label is blank.** An occurrence is a copy of the folded label at a
word edge (not inside a longer word, not cut out of a longer number; a page that glues its words is searched with
the spaces removed, as `present` does), in the text view without image descriptions and without the marks the text
view writes for an empty element (as `page_near_empty`). A copy inside a longer stop (`Name:` in `Last Name:`) is that
stop, not the label. It also needs a plain `present` pass, so a `blank_after` pass is always a `present` pass.

- **A label printed twice** is two fields, and both must be blank: a clean copy next to a filled one (a duplicated form
  block, a table written twice) fails. A copy's region also ends at the next copy of the label, and an earlier copy in the same line or row is that copy's, not a value before this one. The price: a page that
  prints one label twice with a real value beside one of them fails a faithful output, so a gold uses a label that is
  unique on the page, or one long enough to be (`Signature of the applicant:` for the second `Signature:`).
- **A symbol printed on the line** (`Code postal*`) is part of the text on both sides: a stop or label the gold
  writes with its `*` matches the page's, and a `*` is no value (case `blank-star-stop`).
- **A field number** alone before the label, at the start of its line or cell, is no value, in a paragraph and in a cell alike
  (law `field_number`; relations M440 and M441; cases `blank-field-number-before`, `blank-field-number-marker`). It is one to three digits
  with an optional letter and an optional point or colon (`9B.`, `12`, `8:`), a written list marker (`8)`, `(8)`, `8a)`, `[8]`, `a)`,
  `iv.`, `A.`), a letter and digits (`a2`, `B7`), or a dotted number (`1.1`). A value before the label (`12/03/1985`, `Smith`, `No. 8`) is none.
  A letter and digits is one token: its digits are never the number of a quantity with the label after it (`a2 J-1` is the field number `a2` and the label `J-1`; `2 J-1` is one quantity) (relation M507).
- **Before the label,** the text before it in its paragraph, line (`<br>`) or cell must be blank, unless another stop comes
  first in it (what follows that stop is its value). `12/03/1985 Date of birth: ____` fails. The price: a word, or a number
  that is not a field number, printed before the label in the same line, with no stop before it (`12/03/1985 Date of birth:`),
  counts as a value, so a gold lists what precedes it as a stop.
- **In running text,** the region runs from the label to the first later stop or copy of the label, or to the end of the
  page. Remove one copy of `printed`; the field is blank when what remains holds **no letter, no digit and no checked
  box**: white space, a leader (above), `__` and `..`, the drawing of a comb (one box per character: runs of `|`, the
  empty box glyphs `☐ □ ▢ ◻ ⬜` (an unchecked `<input type=checkbox>` is `☐`), `[ ]` pairs, dashes), empty table cells, and the
  punctuation and symbols a faithful output copies from the form (`, € $ % / : - — . ( )`, a lone dash too, a copy of
  the printed mask or two) are not a value. `N/A`, `[blank]`, a word (a printed hint such as `(en euros)` needs
  `printed` or a stop in the gold), a letter, a digit and a checked box (`☑ ☒ ✓ ✗ x`) are values (cases
  `blank-comb-bars`, `blank-comb-mix`, `blank-punctuation`, `invent-comb-digit`, `invent-amount`). A mask of
  underscores that markdown read as bold (`__/__/____` written in markdown, left as `//`) is blank too.
- **In a table cell,** the rest of the label's own cell (up to a stop) is the first region. If it is blank, the value
  cells are read in three directions, and each must show nothing but the same characters (an image is not blank):
  every cell to its right, up to another field's label (its whole text is a stop) or another copy of this one; in a table
  of several columns, the cells below it, in its columns and in those of the blank cells to its right, down to a label in
  its own columns (a header-row layout, a label in the last column or a blank cell to
  its right: the value is below). A cell to the left is never its value (the form reads left to right: it is another
  field's, or free text; case `blank-table-left`). A cell whose text is a stop, or **begins** with one (`Name: Ann`,
  `9G. MOBILE TELEPHONE NO. (708) 330`, past an optional field number) is another field with its own value, not
  this one's (cases `blank-neighbour-starts-with-stop`, `blank-neighbour-below-numbered`); a value in a cell that
  does not begin with a label (`Barnaby Thorne`) still counts. A label that spans rows or columns needs every cell beside it blank. Cells are read as
  written, with no stand-in for an empty one (unlike a `table_cell` text arg), so a copy of the value beside or above
  it fails.
- **A paragraph or a `<br>` line of a cell is a line of its own:** the text before the label counts only back to the start of
  its paragraph or line, so `Vu les pièces ☐` in the paragraph above `Motif :` is not a value before it (cases
  `blank-cell-paragraphs`, `invent-cell-paragraph-line`, `invent-cell-paragraph-after`).
- **A label that ends its row,** in a table of several columns, has its blank in that row: nothing to its right, and no
  value in the cell directly below it, makes it blank, and the text after the table is not read (case
  `blank-row-end-label`; a value directly below still fails, `invent-row-end-below`).
- **After the table:** when no other label comes below the label in its table (it is the table's last field, with a cell or more to its right), its region
  goes on after `</table>`, up to the next stop or copy of the label: a value in a table or a paragraph written after
  it fails. The price: text printed after a form's last table that is no field's label (a footer, a note) counts as a
  value, so a gold lists every field label, and a note too, as a stop.
- A label in one cell of a one-column table has no value column: the cells below are not read, but when no label comes
  below it the region goes on past the table, as above.

Failure reasons: `'Date of birth:' not found ...` (plain `present`'s), `'Date of birth:' not found whole, at a word
edge, in one paragraph or one table cell`, `'Date of birth:' is followed by '01/02/1990' before the next field` (or
`to the end of the page`, or `in its cell`) and `'Date of birth:' cell's value cell (right) holds '01/02/1990'` (or
`(below)`, or `(left)`), `'Date of birth:' has '12/03/1985' before it` and `is followed by '12/03/1985' after its table, before the next field`. Several failing occurrences are joined, the first two shown.

<!-- cases:blank-after -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a right-to-left page in visual order: the value sits in the cell left of the label, which is never read | `الاسم:`, stops `العنوان:` | `<table><tr><td>محمد</td><td>الاسم:</td></tr></table>` | pass | `blank-rtl-visual` |
| I | a label with a raised run in its cell is found as `present` finds it: `x<sup>2</sup>` is `x2` (a raised run reads both ways) | `x2 here :` | `<table><tr><td>x<sup>2</sup> here :</td><td></td></tr></table>` | pass | `blank-raised-run-label` |
| B | a value in the cell left of the label is not read, on a left-to-right page too | `Name:`, stops `Address:` | `<table><tr><td>Jean</td><td>Name:</td></tr></table>` | pass | `blank-left-cell` |
| I | a CJK label wrapped at a line end inside a table cell is read as in running text | `数学方法 :` | `<table><tr><td>数-<br>学方法 :</td><td></td></tr></table>` | pass | `blank-cjk-wrap-cell` |
| I | the same label wrapped in a paragraph | `数学方法 :` | `<p>数-<br>学方法 :</p>` | pass | `blank-cjk-wrap-flat` |
| I | a space inside a CJK label is free in a paragraph, as in the chain | `数学方法 :` | `<p>数 学方法 :</p>` | pass | `blank-cjk-space-flat` |
| I | and in a table cell | `数学方法 :` | `<table><tr><td>数 学方法 :</td><td></td></tr></table>` | pass | `blank-cjk-space-cell` |
| I | digits separated by leader bars in a table cell read as the number, as in a paragraph | `18505 :` | `<table><tr><td>\|1\|8\|5\|0\|5\| :</td><td></td></tr></table>` | pass | `blank-leader-cell` |
| I | digits separated by leader bars in a paragraph | `18505 :` | `<p>\|1\|8\|5\|0\|5\| :</p>` | pass | `blank-leader-flat` |
| P | a space inside a Latin label is still a different label | `Ab cd :` | `<p>A b cd :</p>` | fail | `blank-latin-space-flat` |
| B | a value moved after the next stop is not this field's | `Date of birth:`, stops `Place of birth:` | `<p>Date of birth: Place of birth: Paris 01/02/1990</p>` | pass | `blank-after-next-stop` |
| P | a value far from the label but before the next stop | `Date of birth:`, stops `Place of birth:` | `<p>Date of birth:</p><p>Occupation: Teacher</p><p>Place of birth: Paris</p>` | fail | `blank-value-far` |
| I | a value on the line above the label is no value of the field: a `<br>` ends the line | `Date of birth:`, stops `Place of birth:` | `<p>01/02/1990<br>Date of birth:</p>` | pass | `blank-value-line-above` (M707) |
| I | checkbox lines above the label, each ended by a `<br>` | `Motif :`, stops `Usage :` | `<p>☐ Oui<br>☐ Non<br>Motif :</p>` | pass | `blank-checkbox-lines` (M707) |
| P | a value after the label on its own line is the field's value | `Motif :`, stops `Usage :` | `<p>☐ Oui<br>Motif : Paris</p>` | fail | `blank-value-after-label-line` (M707) |
| P | a value before the label on the same line is before it | `Date of birth:`, stops `Place of birth:` | `<p>01/02/1990 Date of birth:</p>` | fail | `blank-value-same-line-before` (M707) |
| P | a field the output drops is not found | `Date of birth:`, stops `Name:` | `<p>Name: Ann</p>` | fail | `blank-label-dropped` |
| I | nothing after the label, then the next field | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Name: Ann</p><p>Date of birth:</p><p>Place of birth: Paris</p>` | pass | `blank-nothing` |
| I | the last field on the page, nothing after it | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Name: Ann</p><p>Date of birth:</p>` | pass | `blank-last` |
| I | a run of underscores (a leader) | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: ____</p><p>Place of birth: Paris</p>` | pass | `blank-underscores` |
| I | a run of dots | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: ........</p><p>Place of birth: Paris</p>` | pass | `blank-dots` |
| I | two underscores (not a leader, still a placeholder) | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: __</p><p>Place of birth: Paris</p>` | pass | `blank-two-underscores` |
| I | leaders glued to the next label | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: _____Place of birth: ____</p>` | pass | `blank-leader-glued` |
| I | the printed mask copied once | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: __/__/____</p><p>Place of birth: Paris</p>` | pass | `blank-printed` |
| I | white space, `<br>` and an empty element | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <br>  <span></span></p><p>Place of birth: Paris</p>` | pass | `blank-white-space` |
| I | the label in another case | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>DATE OF BIRTH:</p><p>Place of birth: Paris</p>` | pass | `blank-case` |
| I | another field written before it | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Place of birth: Paris</p><p>Date of birth:</p><p>Name: Ann</p>` | pass | `blank-moved-field` |
| I | an image description in the region is not text | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <img alt='box'></p><p>Place of birth: Paris</p>` | pass | `blank-image-alt` |
| I | a footnote mark inside a label in a table cell is no text, as in a paragraph | `Nom du père :` | `<table><tr><td>Nom du père<sup>1</sup> :</td><td></td></tr></table>` | pass | `blank-cell-footnote-label` |
| I | a label that ends in its own `*` is found with it, behind a placeholder in the cell | `Meghatalmazott aláírása*` | `<table><tr><td>.....<br/>Meghatalmazott aláírása*</td></tr></table>` | pass | `blank-cell-label-with-star` |
| I | a short struck run drawn with overlay letters is a crossed-out entry, as `<del>` is | `Name :` | `<p>Name : d̶o̶n̶e̶</p>` | pass | `blank-struck-overlay` |
| I | a short entry struck by an inline `line-through` style is a crossed-out entry, as `<del>` is | `Name :` | `<p>Name : <span style="text-decoration-line: line-through">done</span></p>` | pass | `blank-struck-css` (M535) |
| I | a crossed-out entry of any length is no value: the field read without it is blank | `Name :` | `<p>Name : <s>one two three four</s></p>` | pass | `blank-struck-long` |
| P | a text layer that glues words: each space lost between letters costs an edit (law: space_charged_words) | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Dateofbirth:____Placeofbirth:Paris</p>` | fail | `blank-glued-words` |
| I | markdown, as the harness converts it | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `Name: Ann\n\nDate of birth: \n\nPlace of birth: Paris` | pass | `blank-markdown` |
| I | a two-column label and value table, the value cell empty | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td></tr><tr><td>Place of birth:</td><td>Paris</td></tr></table>` | pass | `blank-table-2col` |
| I | the value cell holds the printed mask | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>__/__/____</td></tr></table>` | pass | `blank-table-2col-mask` |
| I | the rest of the label's own cell is blank | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth: ____</td><td></td></tr></table>` | pass | `blank-table-rest-of-cell` |
| I | a header-row table: the cell below the label is empty | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td></td><td>Paris</td></tr></table>` | pass | `blank-table-header-row` |
| I | a header-row table: no row below | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Name:</td><td>Date of birth:</td></tr></table>` | pass | `blank-table-header-row-end` |
| I | the label in the last column: the cell below is empty | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Name: Ann</td><td>Date of birth:</td></tr><tr><td>x</td><td></td></tr></table>` | pass | `blank-table-last-column` |
| I | the cell below is another field's label, not a value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td>Name:</td><td></td></tr></table>` | pass | `blank-table-label-below` |
| I | the label printed twice, blank both times | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth:</p><p>Name: Ann</p><p>Date of birth: ____</p>` | pass | `blank-repeated-both` |
| I | a label ending its table, the next field after it in a paragraph | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Name:</td><td>Ann</td></tr><tr><td>Date of birth:</td><td></td></tr></table><p>Place of birth: Paris</p>` | pass | `blank-split-table` |
| I | the value left of the label is another field's | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Name:</td><td>Ann</td><td>Date of birth:</td><td></td></tr></table>` | pass | `blank-table-field-before` |
| I | a copy inside a longer stop is that stop, not the label | `Name:`, stops `Last Name:` | `<p>Last Name: ____</p><p>Name: ____</p>` | pass | `blank-inside-label` |
| I | an empty checkbox is a box glyph, so it is blank, as a comb of boxes is | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <input type=checkbox></p>` | pass | `blank-checkbox` |
| P | a checked checkbox is a value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: <input type=checkbox checked></p>` | fail: `'Date of birth:' is followed by '☒' to the end of the page` | `blank-checkbox-checked` |
| I | a comb drawn as bars, one box per character | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \| \| \| \| \|</p>` | pass | `blank-comb-bars` |
| I | a comb drawn as box glyphs | `Date de réception :`, stops `Nom :` | `<p>Date de réception : ☐☐☐☐</p>` | pass | `blank-comb-boxes` |
| I | a comb drawn as `[ ]` pairs | `Date de réception :`, stops `Nom :` | `<p>Date de réception : [ ] [ ] [ ]</p>` | pass | `blank-comb-brackets` |
| I | a comb in a mix of bars, boxes, underscores, dots and dashes | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \|☐\|__\|..\|--\|</p>` | pass | `blank-comb-mix` |
| I | a comb drawn as empty table cells | `Date de réception :` | `<table><tr><td>Date de réception :</td><td></td><td></td><td>\|</td></tr></table>` | pass | `blank-comb-cells` |
| I | printed punctuation and currency that a faithful output copies are no value | `Montant :`, stops `Nom :` | `<p>Montant : , €</p>` | pass | `blank-punctuation` |
| I | a printed currency sign alone | `Montant :`, stops `Nom :` | `<p>Montant : €</p>` | pass | `blank-currency` |
| I | a lone dash is no value | `Montant :`, stops `Nom :` | `<p>Montant : -</p>` | pass | `blank-lone-dash` |
| P | a digit beside the printed currency is a value | `Montant :`, stops `Nom :` | `<p>Montant : 5 €</p>` | fail: `'Montant :' is followed by '5 €' to the end of the page` | `invent-amount` |
| P | a printed hint in words is a value unless the gold names it | `Montant :`, stops `Nom :` | `<p>Montant : (en euros)</p>` | fail | `invent-hint-word` |
| P | a digit in a comb of bars | `Date de réception :`, stops `Nom :` | `<p>Date de réception : \| \|1\| \| \|</p>` | fail: `'Date de réception :' is followed by '1' to the end of the page` | `invent-comb-digit` |
| P | a letter among empty boxes | `Date de réception :`, stops `Nom :` | `<p>Date de réception : ☐ A ☐</p>` | fail | `invent-comb-letter` |
| P | a checked box among empty ones | `Date de réception :`, stops `Nom :` | `<p>Date de réception : ☐ ☒ ☐</p>` | fail | `invent-comb-checked` |
| I | a mask of underscores in markdown: the converter reads `__` as bold, and the mask without its underscores is still the mask | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `Date of birth: __/__/____\n\nPlace of birth: Paris` | pass | `blank-markdown-mask` |
| P | the label printed twice, one copy filled | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: 01/02/1990</p><p>Date of birth:</p>` | fail: `'Date of birth:' is followed by '01/02/1990' before the next field` | `invent-repeated-one-filled` |
| P | the label in a table cell and in a paragraph: the paragraph's copy is filled | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: 01/02/1990</p><table><tr><td>Date of birth:</td><td></td></tr></table>` | fail | `invent-repeated-cell-paragraph` |
| I | the label printed twice in one line, blank both times | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: __/__/____ Date of birth: __/__/____ Place of birth: Paris</p>` | pass | `blank-repeated-line` |
| I | the label in two cells of one row, blank both times | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td><td>Date of birth:</td><td></td></tr></table>` | pass | `blank-repeated-row` |
| P | the label in two cells of one row, the second copy filled | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td><td>Date of birth:</td><td>01/02/1990</td></tr></table>` | fail: `'Date of birth:' cell's value cell (right) holds '01/02/1990'` | `invent-repeated-row` |
| P | a value below the blank right cell, in its column | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td></tr><tr><td></td><td>01/02/1990</td></tr></table>` | fail: `'Date of birth:' cell's value cell (below) holds '01/02/1990'` | `invent-table-right-column-below` |
| I | two slashes in html are punctuation, no value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: //</p>` | pass | `blank-slashes-html` |
| P | a value in a paragraph after a one-column table | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td></tr></table><p>01/02/1990</p>` | fail: `'Date of birth:' is followed by '01/02/1990' after its table, to the end of the page` | `invent-after-one-column` |
| P | a value written before the label | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Name: Ann</p><p>01/02/1990 Date of birth: __/__/____</p>` | fail: `'Date of birth:' has '01/02/1990' before it` | `invent-before-label` |
| P | a value written before the label in its cell | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>01/02/1990 Date of birth:</td><td></td></tr></table>` | fail: `'Date of birth:' has '01/02/1990' before it` | `invent-table-before-label` |
| I | a cell to the left of the label is never its value (it is read left to right) | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>01/02/1990</td><td>Date of birth:</td><td></td></tr></table>` | pass | `blank-table-left` |
| P | a value two cells right of the label, the cell beside it blank | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td><td>01/02/1990</td></tr></table>` | fail: `'Date of birth:' cell's value cell (right) holds '01/02/1990'` | `invent-table-two-right` |
| P | a value below the label, the cell beside it blank | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td></tr><tr><td>01/02/1990</td><td></td></tr></table>` | fail: `'Date of birth:' cell's value cell (below) holds '01/02/1990'` | `invent-table-below-blank-right` |
| P | a value two rows below the label of a header-row table | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td></td><td>Paris</td></tr><tr><td>01/02/1990</td><td></td></tr></table>` | fail: `'Date of birth:' cell's value cell (below) holds '01/02/1990'` | `invent-table-two-down` |
| P | a value in a table written after the label's table | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td></td></tr></table><table><tr><td>01/02/1990</td></tr></table>` | fail: `'Date of birth:' is followed by '01/02/1990' after its table, to the end of the page` | `invent-after-table` |
| P | an invented value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: 01/02/1990</p><p>Place of birth: Paris</p>` | fail: `'Date of birth:' is followed by '01/02/1990' before the next field` | `invent-value` |
| P | `N/A` is a value the page does not print | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: N/A</p><p>Place of birth: Paris</p>` | fail: `'Date of birth:' is followed by 'N/A' before the next field` | `invent-na` |
| I | a lone dash is punctuation, no value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: -</p><p>Place of birth: Paris</p>` | pass | `blank-dash` |
| P | `[blank]` is a value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: [blank]</p>` | fail | `invent-blank-word` |
| I | the printed mask copied twice: its punctuation is no value | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: __/__/____ __/__/____</p>` | pass | `blank-mask-twice` |
| I | the mask written but the gold names none: its punctuation is no value | `Date of birth:`, stops `Name:`, `Place of birth:` | `<p>Date of birth: __/__/____</p>` | pass | `blank-mask-without` |
| P | an invented value after the last field | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Name: Ann</p><p>Date of birth: 5 May</p>` | fail: `'Date of birth:' is followed by '5May' to the end of the page` | `invent-last` |
| P | a value glued to the label | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth:1990</p>` | fail | `invent-glued` |
| P | without stops the region runs to the page's end: the next field's value is in it | `Date of birth:`, printed `__/__/____` | `<p>Date of birth:</p><p>Place of birth: Paris</p>` | fail | `invent-no-stop` |
| P | a value in the value cell to the right | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>01/02/1990</td></tr></table>` | fail: `'Date of birth:' cell's value cell (right) holds '01/02/1990'` | `invent-table-right` |
| P | a value under the label in a header-row table | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>Place of birth:</td></tr><tr><td>01/02/1990</td><td></td></tr></table>` | fail: `'Date of birth:' cell's value cell (below) holds '01/02/1990'` | `invent-table-below` |
| P | the next field's value shifted into the cell | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td>Paris</td></tr><tr><td>Place of birth:</td><td></td></tr></table>` | fail | `invent-table-shifted` |
| P | a value in the label's own cell | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth: 5</td><td></td></tr></table>` | fail: `'Date of birth:' is followed by '5' in its cell` | `invent-table-rest` |
| I | the cell right of the label begins with another field's label: that field's value, not this one's | `NAME (print)`, stops `SIGNATURE`, `INSPECTOR ID NO.` | `<table><tr><td>NAME (print)</td><td>SIGNATURE Barnaby Thorne</td></tr><tr><td></td><td></td></tr></table>` | pass | `blank-neighbour-starts-with-stop` |
| I | the cell below begins with a field number and another field's label | `CITY`, stops `9F. HOME TELEPHONE NO.`, `9G. MOBILE TELEPHONE NO.` | `<table><tr><td>9B. CITY</td><td></td></tr><tr><td>9G. MOBILE TELEPHONE NO. (708) 330</td><td></td></tr></table>` | pass | `blank-neighbour-below-numbered` |
| I | a field number before the label, at the start of its cell, is no value | `CITY`, stops `9G. MOBILE TELEPHONE NO.` | `<table><tr><td>9B. CITY</td><td></td></tr></table>` | pass | `blank-field-number-before` |
| I | a written marker before the label is a field number too | `CITY`, stops `MOBILE` | `<p>(8) CITY</p><p>MOBILE</p>` | pass | `blank-field-number-marker` |
| I | a label that ends its table row is blank in that row: the text after the table is not its value | `Federal Tax ID:`, stops `Name of Legal Entity:` | `<table><tr><td>Name of Legal Entity:</td><td></td><td>Federal Tax ID:</td></tr></table><p>license fees - submit payment</p>` | pass | `blank-row-end-label` |
| P | a value in the cell directly below a row-end label is still its value | `Federal Tax ID:`, stops `Name of Legal Entity:` | `<table><tr><td>Name of Legal Entity:</td><td></td><td>Federal Tax ID:</td></tr><tr><td></td><td></td><td>12-345</td></tr></table>` | fail | `invent-row-end-below` |
| P | a value in the label's own value cell, beside a cell that begins with another label | `NAME (print)`, stops `SIGNATURE` | `<table><tr><td>NAME (print)</td><td>Barnaby Thorne</td><td>SIGNATURE</td></tr></table>` | fail | `invent-neighbour-real-value` |
| P | a value under a label in the last column | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Name: Ann</td><td>Date of birth:</td></tr><tr><td>x</td><td>1990</td></tr></table>` | fail | `invent-table-last-column` |
| P | an image in the value cell | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of birth:</td><td><img src='a.png'></td></tr></table>` | fail | `invent-table-image` |
| P | a merged label cell: every cell beside it must be blank | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td rowspan=2>Date of birth:</td><td></td></tr><tr><td>1990</td></tr></table>` | fail | `invent-table-merged` |
| P | an invented value in markdown | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `Date of birth: 01/02/1990\n\nPlace of birth: Paris` | fail | `invent-markdown` |
| P | the label missing: a plain `present` failure | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Name: Ann</p>` | fail: `[chain] 'Date of birth:' not found within 0 edits at Words` | `invent-missing` |
| P | the label inside a longer word | `name` | `<p>Surnames: Ann</p>` | fail: `[word_edges] 'name' not found within 0 edits at Words` | `invent-word-edge` |
| P | the label split over two cells | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<table><tr><td>Date of</td><td>birth:</td></tr></table>` | fail: `'Date of birth:' not found whole, at a word edge, in one paragraph or one table cell` | `invent-split-label` |
| P | a two-column form read across, the next field's label not a stop | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:` | `<p>Date of birth: Sex: F</p>` | fail | `invent-read-across` |
| I | a two-column form read across with the other field's label a stop | `Date of birth:`, printed `__/__/____`, stops `Name:`, `Place of birth:`, `Sex:` | `<p>Date of birth: ____ Sex: F</p>` | pass | `blank-read-across` |
| I | a stop and a label the page prints with a `*` after the word: the `*` is part of the text on both sides | `Complément d'adresse :`, stops `Code postal* :`, `Commune* :` | `<p>Complément d'adresse : ____________</p><p>Code postal* : 38610 Commune* : Gières</p>` | pass | `blank-star-stop` |
| I | the same in table cells, behind a placeholder line: the stop `Meghatalmazott aláírása*` ends the label's region | `Meghatalmazó aláírása`, stops `Meghatalmazott aláírása*` | `<table><tr><td>.....<br/>Meghatalmazó aláírása</td><td>.....<br/>Meghatalmazott aláírása*</td></tr></table>` | pass | `blank-star-stop-cell` |
| I | a label that is its own paragraph in a cell: the paragraphs before it are other lines | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Vu les pièces ☐</p><p>Motif :</p><p>Usage (veuillez cocher) : Oui ☐ Non ☐</p></td></tr></table>` | pass | `blank-cell-paragraphs` |
| P | a value on the label's own line in a cell is still a value | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Vu les pièces ☐</p><p>Motif : travaux</p></td></tr></table>` | fail | `invent-cell-paragraph-line` |
| P | a value in the paragraph after the label in its cell is still a value | `Motif :`, stops `Usage (veuillez cocher) :` | `<table><tr><td><p>Motif :</p><p>travaux</p></td></tr></table>` | fail | `invent-cell-paragraph-after` |
<!-- /cases -->

Blind spots of `blank_after`, besides those of `present`:

- **Right-to-left pages** are read in the html's order, as `table_cell` does: an output in visual order is not
  checked. A value printed to the left of its label is not read (case blank-rtl-visual), and that holds on a
  left-to-right page too: a value in the cell left of the label's cell passes (case blank-left-cell, and
  `blank-table-left` above).
- **Reading order.** A value moved far from its label but in front of the next stop is caught only if it lies between
  them (case blank-value-far); a value moved after the next stop is not this field's (case blank-after-next-stop). A
  value written before the label is caught in its own paragraph, line or block, `<br>` included (case
  blank-value-line-above), and not when another stop comes first (that stop's value); a cell to the left is never
  read.
- **Image descriptions** never count here either, as in `page_near_empty`: a value written as the alt text of an image
  beside the label passes (case blank-image-alt).
- **Fields the output drops** fail by `not found`, which is right for transcription and counts twice with a `present`
  test of the same label; a label that is itself mistranscribed fails the same way (case blank-label-dropped).
- **A one-column table** has no value column, so the row after a label is not read; a value there passes. A table the cell
  reader cannot parse (`<td>` outside a `<tr>`) is read as text. Image descriptions in the region are ignored (case blank-image-alt) but an image in a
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
  `12.20 - 13.20`) passes (law N2, chain.md; case text-range-spaced).
- **Brackets round a number are not a sign.** An accounting negative `(1,234)` passes for `1,234` and the other
  way round when the budget has 2 edits to spend (case cell-accounting-brackets); keep the budget at 0 for it.
- **Most budgets are real.** <!-- count:present_text.edits_1_to_4 -->1,860<!-- /count --> of the <!-- count:type.present_text -->36,622<!-- /count --> real present text tests allow 1 to 4 edits; the others allow none (a count of the dataset, not a behaviour: no case).
- **Short golds and edit budgets are loose.** With one edit, `ab` is found in a page holding `a` (case
  text-short-fuzzy). How edits are counted is in [internals.md](../contributors/internals.md#the-edit-budget).
- **A table is flat text here.** A gold that spans two adjacent cells passes (case text-table-flat).

## Why it fails

A failure's why reads `[chain] 'gold' not found within k edits at Words` (at Cased with `exact_case`). With
`OPB_EXPLAIN=1` (the review tools and the test suite), `[chain]` is replaced by the rules whose removal alone would
have passed the test, such as `[word_edges]` or `[qty_atomic]` ([chain.md](chain.md)).

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:text -->
| reason | rule | cases |
|---|---|---|
| `[chain] {x} not found within {n} edits at {point}` | [How it reads](#how-it-reads); [Numbers are exact](#numbers-are-exact); [The digit edge](#the-digit-edge) | `text-wave-dash-kept`, `text-wave-dash-kept-reverse`, `text-arabic-yeh-final`, `text-gershayim-kept`, `text-sup-changed-digit` (+194 more) |
| `{x} is followed by {x} to the end of the page` | [Blank fields](#blank-fields-blank_after) | `blank-value-after-label-line`, `blank-checkbox-checked`, `invent-amount`, `invent-hint-word`, `invent-comb-digit` (+7 more) |
| `{x} is followed by {x} before the next field` | [Blank fields](#blank-fields-blank_after) | `blank-value-far`, `invent-repeated-one-filled`, `invent-repeated-cell-paragraph`, `invent-value`, `invent-na` (+1 more) |
| `{x} cell's value cell ({side}) holds {x}` | [Blank fields](#blank-fields-blank_after) | `invent-repeated-row`, `invent-table-right-column-below`, `invent-table-two-right`, `invent-table-below-blank-right`, `invent-table-two-down` (+8 more) |
| `{x} is followed by {x} after its table, to the end of the page` | [Blank fields](#blank-fields-blank_after) | `invent-after-one-column`, `invent-after-table` |
| `{x} has {x} before it` | [Blank fields](#blank-fields-blank_after) | `blank-value-same-line-before`, `invent-before-label`, `invent-table-before-label` |
| `{x} is followed by {x} in its cell` | [Blank fields](#blank-fields-blank_after) | `invent-table-rest`, `invent-cell-paragraph-line`, `invent-cell-paragraph-after` |
| `{x} not found whole, at a word edge, in one paragraph or one table cell` | [Blank fields](#blank-fields-blank_after) | `invent-split-label` |
<!-- /why -->

## Checkbox symbol classes

Checkbox glyphs across the scorer are: checked boxes `☑ ☒ 🗹 ■ ◼ ⬛ ▣ ● ◉`, ticks `✓ ✔ ✅`, crosses `✗ ✘ ✕ ✖ ☓ ❌`, unchecked boxes `☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯`, box fills `■ ◼ ●`, folded checkboxes `☒ ✓ ✗`, checkbox-x letters `X`, `x`, `×`, blank-field placeholder boxes `☐ □ ▢ ◻ ⬜`.

## See also

[present-number.md](present-number.md), [order.md](order.md), [chain.md](chain.md), [reader.md](reader.md), [internals.md](../contributors/internals.md).
