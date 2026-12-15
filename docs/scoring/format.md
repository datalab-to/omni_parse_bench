# `format`

<!-- summary:format-rules -->
This test asks whether the output keeps the marks a page prints: a span is bold, italic or another listed mark, and the words next to it are not.

**Passes:** bold on `total`, context `the total due`, output `the <b>total</b> due` (case `fm-bold`).

**Fails:** the same test, output `the total due`: the span is plain (case `fm-no-mark`).

- **Free:** any element that means the mark (`<b>`, `<del>`, `<sub>` and the like), and a mark that takes in a comma after the span.
- **Costs an edit:** nothing: there is no edit budget, and the context must match exactly (case `fm-wrong-letter`).
- **Always fails:** a span without the mark, another mark in its place, a mark that runs onto the neighboring words, and an output with no marks at all when the test says a mark is absent.
<!-- /summary -->

**Asks:** the output keeps the marks a page prints: the span of text is bold, italic, underlined, struck through,
superscript, subscript or set as code (or, in a negative test, none of the marks the test lists), and the words next to it
are not. It is the only test type that
reads the output's styling marks: the other text tests read the page's text through the normalizer chain, which drops them (the styling row of the
[blind spots](README.md#what-the-tests-cannot-see)).

Family: format (reported beside the headline, and excluded from it when any headline family is present). Reads: `html`. Tests in the dataset: <!-- count:type.format -->6,989<!-- /count -->.

## How it reads

A test gives the text before the span, the span and the text after it (`before` and `after` are optional, but a
span under 3 letters or digits needs a context with one; a span made only of footnote symbols, `*`, `†`, `‡`, `§` or
`¶`, is allowed when the context has a letter or digit, and any other span with no letter or digit is refused), no `max_diffs` (the context is exact), and one arg `marks`, `{"value": {mark: true | false}}`: a mark that is `true`
every letter or digit of the span must carry (a span is not both superscript and subscript), a mark that is `false`
none of them may carry. The test passes when every `true` mark is on the span and every `false` mark is off it; the
law that the output must show a mark somewhere applies to a test with a `false` entry (below). A test may hold both
kinds (`{"bold": true, "italic": false}`), and one mark is not both (relation M525). The loader also reads the
earlier forms (settings `marks` and `absent`, a `forbidden` arg, a `marks` list), which the release gate refuses. There is no edit budget: the context (before, span and after, together)
is found as `present` finds it (the chain's windows at Words: a wrapped word, a folded letter such as Arabic yeh for Persian yeh, and math are read as everywhere; cases fm-yeh, fm-wrap-flat, fm-math-span), anywhere on the output, and a wrong, missing or added character in it means it is not found
(case fm-wrong-letter). Contexts are kept short, just enough to make the span unique on the page. The window the chain finds is mapped to the marks reader's letters and digits (counted on both sides; a span of footnote symbols, or a page the two readers count differently, is found as `marks.fold` leaves the text: character forms unified, case folded, no white space), and the marks are read on that span. The span is read at its place in the context, and
a span whose letters repeat the end of the context before it is not mistaken for the letters before it (case
fm-repeat-at-edge).

The span's own text is a claim, whatever the context finds. The context before and after only locates the
span (blanks free, as a table locator is); the span itself is read as `present` reads a text with its word edges
relaxed and nothing else (regime `format span edges inside a word`: a span may start or end inside a word of the
page, `con<b>cat</b>enate`). A sign, a digit separator (`1,240` is not `1240`), a currency sign, a blank between
digits (`10 20` is not `1020`) and a footnote dagger of the span
must be on the page as written; a footnote mark inside the span (`Smith<sup>1</sup> and Jones`, `Smith [1] and
Jones`), a struck run and a letter the reader folds (Arabic kaf for Persian keheh) need not (relation M801, cases
fm-span-sign, fm-span-separator, fm-span-blank-digits, fm-span-caps-words, fm-span-dagger, fm-span-kaf,
fm-span-math, fm-span-fn-sup, fm-span-fn-bracket). A footnote-symbol-only span is read on the symbols themselves
(regime `format symbol span`).

Only letters and digits are looked at, in the span and around it (a context that differs from the page's only by a final period, a comma or a blank locates the span: cases fm-context-final-period, fm-context-other-letters; relation M801 reads the context as the span's own letters, a different rule from the blanks-only locators of `table_cell`, M564), except that a span of footnote symbols has none and
is read on its own symbols: a symbol raised (`Total<sup>†</sup>`, or `Total${}^{\dagger}$`) carries `sup`, one written
inline (`Total†`) does not, so a positive test of `sup` on it fails there and an absent one fails on the raised symbol
(cases fm-fn-raised, fm-fn-inline, fm-fn-tex, fm-fn-absent-raised, fm-fn-absent-inline). A Unicode superscript form of
these symbols does not exist, so `<sup>` and TeX are the two spellings. A positive test passes when every letter or digit of
the span carries every mark asked, and the letter or digit on each side of the span (the nearest, within the context)
carries none of them (cases fm-whole-paragraph, fm-neighbour, fm-far-neighbour): bolding the whole line fails the test
of one bold word, while a mark that takes in or stops before a comma is the same mark (cases fm-punct-inside,
fm-punct-outside). A negative test passes when no letter or digit of the span carries a listed mark, and fails when
the words are not on the page at all (case fm-neg-missing), or when no text of the output carries a mark: with none,
nothing shows the system could have written one, so a system that never writes marks gets no credit for not marking
(cases fm-neg-no-marks, fm-neg-empty-element: an empty `<b></b>` or an icon is not a mark on any text). That is how
`layout_kind` treats an output with no typed blocks: a test the output cannot show an answer to fails. When the
context occurs twice, a positive test passes if either place does, and a negative one only if neither carries the
mark (cases fm-a-copy, fm-neg-all-copies).

Format tests may share pages and suites with headline tests, so one prediction serves both. The summary reports their pass rate and document and test counts in `auxiliary.format`, overall and in `auxiliary.format.per_suite`; a suite score pools only its headline tests. A format test counts in its family and test type, and in none of the tag, arg kind and derivation
slices: those pool what the headline families measure, and a format test has no tag of its own.

## What a mark is

| mark | elements and styles |
|---|---|
| bold | `<b>`, `<strong>`, `font-weight` bold, bolder or 600 and over, the `font` shorthand |
| italic | `<i>`, `<em>`, `font-style` italic or oblique, the `font` shorthand |
| underline | `<u>`, `<ins>`, `text-decoration` underline |
| inserted | `<ins>` only; `<ins>` is also underlined |
| strike | `<s>`, `<strike>`, `<del>`, `text-decoration` line-through |
| sup, sub | `<sup>`, `<sub>`, `vertical-align` super or sub (the style replaces the other script) |
| code | `<pre>`, `<code>` (a markdown fence is `<pre><code>`) |

An element that is a mark by default is a mark, and a style sheet is not read: `<ins>` is underlined and `<del>` struck
through (cases fm-ins, fm-class). `inserted` is read from `<ins>` alone, for an insertion (a handwritten caret or interlinear addition, a redline); `<u>`, `<sup>`, an underline style and a caret character are not it (cases fm-inserted, fm-ins-both, fm-inserted-u, fm-inserted-sup, fm-inserted-caret, fm-inserted-style, fm-neg-inserted-u), and a deletion stays a strikethrough (case fm-inserted-del). `text-decoration: none` takes the underline off an `<ins>`, not the insertion (case fm-ins-none). `inserted` is no evidence that a page has marks for the absent tests of the other kinds (cases fm-neg-ins-none-bold, fm-neg-ins-none-underline), so no verdict of those moves; for an absent `inserted` any mark is evidence (case fm-neg-inserted-evidence). A style that draws the text plain (`font-weight: normal`, `font-style: normal`, a `font` shorthand
that names neither) takes bold or italic off (cases fm-style-cancelled, fm-font-resets); on an element's own mark,
`text-decoration: none` takes off its underline or strikethrough and `vertical-align: baseline` its script
(case fm-own-none), but neither takes off a mark an ancestor makes, as in a browser (cases fm-underline-none,
fm-baseline). An
end tag that crosses another formatting mark leaves it on after it (cases fm-crossed, fm-crossed-goes-on), and the
WHATWG HTML5 parser (`reader.md` "One parser") hides comments (closed or unclosed, case fm-unclosed-comment), doctypes,
scripts, styles, closed heads and titles, `<template>`, `<noscript>`, and elements marked `hidden` or styled `display:none` or
`visibility:hidden`, as the reader drops them; an unclosed `<head>` or `<title>` still reads the body (cases fm-closed-head, fm-unclosed-head,
fm-head-bare-text). Markdown is a vendor's output, and the harness turns it into html before any test
reads it, so `**x**` and `<strong>x</strong>` are the same marks (case fm-markdown); markdown markers written into an html
output are text, not marks (case fm-raw-markdown), and an html tag inside the markdown is read as html (case
fm-markdown-html). Markdown has no superscript or subscript and no single-tilde
strikethrough, so a markdown-only output cannot carry them. Not marks: a heading or a table heading (drawn bold), `<mark>`, a link, a class, and LaTeX other than a script
or a style command (cases fm-heading, fm-th, fm-mark-element, fm-link, fm-class, fm-latex-frac). A subscript or superscript
written inside inline or display maths (`$..$`, `$$..$$`, `\(..\)`, `\[..\]`) is the `sub` or `sup` mark on that text, with the
base before it plain: `$V_1$`, `$V_{1}$` and `\(V_1\)` read as `V<sub>1</sub>`, `$\mathrm{LC}_{50}$` as `LC<sub>50</sub>` and
`$x^{2}$` as `x<sup>2</sup>`; a script is one character, one command or a braced group of those, and `\mathrm`, `\text` and similar groups
(which may hold scripts: `\mathrm{H_2O}`), after any base, an empty one too (`{}^{14}`), with spaces allowed around `_` and `^`
(cases fm-latex-sup, fm-latex-sub, fm-latex-sub-paren, fm-latex-sub-mathrm). A command with no argument is a symbol and
the scripts around it are read: Greek letters (`\mu` is μ), `\times`, `\pm`, `\cdot`, `\leq`, `\circ`, `\max` and
the like, `\left` and `\right` (case fm-latex-times). A span with a command that takes an argument (`\frac`, `\sqrt`,
`\bar`, `\begin`), a script inside a script, or no script is left as written and makes no mark (case fm-latex-frac); a script that differs from the span does not match (case fm-latex-sub-other-script), and an
`absent` test fails on one (case fm-latex-sub-absent). Maths in `<code>`, `<pre>`, `<kbd>` or `<samp>` (inline code and
fences in markdown too) is not read. A script read from maths is evidence for an absent `sub` or `sup` test only: the output
must show a mark somewhere before a negative test can pass, and `$x_1$` is no mark for an absent bold, italic, underline or
strike test (case fm-latex-absent-bold). A raised or lowered character is one form however it is
written (one form: glyph = `<sup>` = math script): a Unicode superscript or subscript glyph (`²`, `₂`,
`⁻¹`, `ᵗʰ`, `⁽¹⁾`) carries the `sup` or `sub` mark exactly as `<sup>` and `<sub>` do, and its letter or digit is compared as
its base character (`²` is `2`; cases fm-unicode-sup, fm-unicode-sub); so does the text of a `<math>` element that holds a
script, read as the maths it holds (case fm-math-element-sup). Forms mix inside one span (`¹<sup>2</sup>` is all
superscript on its own span, but a context spelled `12` does not find it, as `present` does not, case fm-glyph-mixed), a plain digit is not raised (case fm-glyph-plain-digit), a glyph of the
other script is not the mark asked (case fm-glyph-sub-for-sup), a glyph or a maths script on the neighbor runs onto it as
a `<sup>` does (case fm-glyph-neighbour), and an `absent` test fails on a glyph or a maths script as on `<sup>` (cases
fm-glyph-absent, fm-latex-sup-absent). A glyph read this way is evidence for an absent `sub` or `sup` test only, as a maths
script is. `™` and `℠` are not raised letters, and a glyph whose base is not ASCII is not read. `\textsubscript` and
`\textsuperscript` are still not marks. A styled letter is the mark its style is, by the same law (one form: styled
letter = element = LaTeX command): a Mathematical Alphanumeric letter or digit in bold (`𝐭𝐨𝐭𝐚𝐥`,
and the sans-serif, script and fraktur bold forms) is bold, in italic (`𝑡𝑜𝑡𝑎𝑙`) italic, in bold italic both, and the span is
read as the base letters (cases fm-math-bold-letters, fm-math-italic-letters, fm-math-bold-italic-letters,
fm-math-sans-bold-letters); the other styles (script, fraktur, double-struck, monospace) are no mark. In maths
(`$..$`, `\(..\)`, as above), `\mathbf`, `\textbf` and `\boldsymbol` make bold, `\mathit`, `\textit` and `\emph` italic,
`\underline` underline, and `\sout` and `\st` strikethrough, on the text of their group, with the text around it plain; a span
of such commands needs no script (cases fm-latex-bold, fm-latex-textbf, fm-latex-italic, fm-latex-underline,
fm-latex-strike); `\mathrm`, `\text` and the other groups make no mark, and a span of them with no script is left as
written. A mark made this way is a mark for an absent test, as `<b>` is, and runs onto the
neighbor as it does (cases fm-math-bold-absent, fm-latex-bold-absent, fm-math-bold-neighbour, fm-latex-bold-neighbour,
fm-math-italic-not-bold). A combining stroke overlay (U+0336, U+0335) after a letter is strikethrough on it, and a combining
low line (U+0332) is underline (cases fm-overlay-strike, fm-overlay-short-strike, fm-overlay-underline,
fm-overlay-wrong-mark, fm-overlay-absent, fm-overlay-neighbour); every other test reads the plain letters
(cases text-overlay-strike, text-overlay-short-strike, text-overlay-underline in [present-text](present-text.md)). `\textbf`
and the like outside maths are text, as they are for the text tests. Under the WHATWG HTML5 parser (`reader.md` "One
parser", §13.2.6.5), an HTML formatting tag such as `<b>` inside `<math>` breaks out of foreign content and closes
`<math>`, so `the <math><b>total</b></math> due` marks `total` bold (case fm-in-math). Other text inside `<math>` carries no
mark, and nothing in a script, a comment or the head is read (case fm-hidden); a mark inside code is read like any
other text (case fm-in-code).

Code is the mark `code`, on every letter or digit inside a `<pre>` or a `<code>`, so a test for it asks that the code is
set as code and not run into the page's text (cases fm-code-pre, fm-code-fence, fm-code-prose). Three things follow
from reading it as a mark. A code span is the whole block: the nearest letter on each side must not carry the mark, so a
test on one line from the middle of a block, with its neighbor lines as context, fails by design, because those lines are code too (case
fm-code-middle); to test code, make the span the whole block, and put the prose beside it in `before` and `after`
(case fm-code-leak: a mark that runs onto the prose fails). Inline `<code>` carries the mark exactly as a block does
(case fm-code-inline). White space and indentation are folded away like any other, so a block written with other
indentation or blank lines is the same text (case fm-code-indent); a missing line, a cut-off last line or one wrong
symbol is not (cases fm-code-truncated, fm-code-wrong-symbol: there is no edit budget). Text after the block, outside it,
does not change the verdict. A mark of the `code` kind is evidence for a negative test of `code` only, as `inserted` is
for `inserted`: it changes no verdict of a test for another mark (case fm-neg-code-no-marks, fm-neg-code-prose). The
former code test type is this mark; no published test used it.

## Rules

<!-- cases:format-rules -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a Persian kaf or yeh in the page where the test has the Arabic one (law: arabic_joining): the context is found, as present finds it | underline on `گھر`, context `نكاح گھر دليل` | `<p>16.3 پاکستان پہلے غیر ساتھ جدوجید نکاح <u>گھر</u> دلیل سال تعالی ایک کاسا۔ اسکے ایک وطن پ</p>` | pass | `fm-persian-kaf-context` (M442) |
| I | the span in `<b>` | bold on `total`, context `the total due` | `the <b>total</b> due` | pass | `fm-bold` |
| I | `<strong>` is bold | bold on `total`, context `the total due` | `the <strong>total</strong> due` | pass | `fm-strong` |
| I | an inline style is bold | bold on `total`, context `the total due` | `the <span style="font-weight: 700">total</span> due` | pass | `fm-bold-style` |
| I | `<em>` is italic | italic on `total`, context `the total due` | `the <em>total</em> due` | pass | `fm-italic` |
| I | `<u>` is underlined | underline on `total`, context `the total due` | `the <u>total</u> due` | pass | `fm-underline` |
| I | `<del>` is struck through | strike on `total`, context `the total due` | `the <del>total</del> due` | pass | `fm-strike` |
| I | a struck letter inside the span is optional: the context is found on the page read without it (a struck run of any length) | bold on `total`, context `the total due` | `the <b>to<del>wrong text that is long here</del>tal</b> due` | pass | `fm-struck-inside` |
| I | one struck letter inside the span, as `present` reads it | bold on `total`, context `the total due` | `the <b>to<del>x</del>tal</b> due` | pass | `fm-struck-inside-one` |
| I | a `line-through` style is a strike too | bold on `total`, context `the total due` | `the <b>to<span style="text-decoration: line-through">x</span>tal</b> due` | pass | `fm-struck-inside-css` |
| I | a struck run just before the span is optional text, as `present` reads it | bold on `total`, context `the total due` | `the <del>x</del><b>total</b> due` | pass | `fm-struck-before` |
| I | a struck run just after the span is optional text, as `present` reads it | bold on `total`, context `the total due` | `the <b>total</b><del>x</del> due` | pass | `fm-struck-after` |
| I | a footnote symbol as a superscript | sup on `†`, context `Total† due` | `Total<sup>†</sup> due` | pass | `fm-fn-raised` |
| I | a footnote symbol as a TeX superscript | sup on `†`, context `Total† due` | `Total${}^{\dagger}$ due` | pass | `fm-fn-tex` |
| I | an inline footnote symbol is not raised | not sup on `†`, context `Total† due` | `Total† due <b>x</b>` | pass | `fm-fn-absent-inline` |
| I | a typed caret exponent is a superscript, as `<sup>` is (law `caret-is-superscript`) | sup on `2`, context `x2 + 1` | `x^2 + 1` | pass | `fm-caret-sup` (M800) |
| I | a context with edge symbols is placed where the page writes them, not at every copy of the span | not  on `distinguishing`, context `distinguishing)` | `<i>future distinguishing</i> and a d-distinguishing) one` | pass | `fm-edge-symbols` (M800) |
| I | the span is placed after a display formula and a maths span, where the two readers hold the formulas differently | italic on `a second multisegment`, context `a second multisegment` | `<p><math display="block">\mathcal{W}(\mathcal{S}_{gen}(\mathbf{m})) \times \dots \times \mathcal{S}_{gen}(\mathbf{m}_k)</math></p><p><i>and hence for <math>\mathbf{m}' \in \mathcal{Mult}_{R, \square}</math> a second multisegment</i></p>` | pass | `fm-across-math` (M800) |
| I | a superscript inside a word | sup on `2`, context `H2O` | `H<sup>2</sup>O` | pass | `fm-sup` |
| I | a subscript inside a word | sub on `2`, context `H2O` | `H<sub>2</sub>O` | pass | `fm-sub` |
| I | markdown bold, turned to html as the harness does | bold on `total`, context `the total due` | `the **total** due` | pass | `fm-markdown` |
| I | letter case | bold on `total`, context `the total due` | `THE <b>TOTAL</b> DUE` | pass | `fm-case` |
| I | white space, entities and no-break spaces | bold on `brown fox`, context `the quick brown fox due` | `the&nbsp;quick\n<b>brown&#32;fox</b> due` | pass | `fm-spacing` |
| I | curly quotes and dashes | italic on `isn't well-known`, context `it isn't well-known due` | `it <i>isn’t well–known</i> due` | pass | `fm-typography` |
| I | two marks, nested in either order | bold + italic on `total`, context `the total due` | `the <i><b>total</b></i> due` | pass | `fm-two-marks` |
| I | one mark written in adjacent runs | bold on `total amount`, context `the total amount due` | `the <b>total</b><b> amount</b> due` | pass | `fm-adjacent` |
| I | one mark written in a run per word | bold on `total amount`, context `the total amount due` | `the <b>total</b> <b>amount</b> due` | pass | `fm-spaced-runs` |
| I | a run that continues across a paragraph break | bold on `total amount`, context `the total amount due` | `<p>the <b>total</b></p><p><b>amount</b> due</p>` | pass | `fm-across-paragraphs` |
| I | a span whose letters repeat the end of the context before it | bold on `ggg`, context `xyzg ggg abc` | `xyzg <b>ggg</b> abc` | pass | `fm-repeat-at-edge` |
| I | a test with a mark on and a mark off: bold, not italic | bold, not italic on `total`, context `the total due` | `the <b>total</b> due` | pass | `fm-mixed-pass` |
| P | the mark that must be off is on the span | bold, not italic on `total`, context `the total due` | `the <i><b>total</b></i> due` | fail: `the span carries ['italic']` | `fm-mixed-carried` |
| P | the mark that must be on is missing, the other is off | bold, not italic on `total`, context `the total due` | `the total due <i>x</i>` | fail: `the span lacks ['bold']` | `fm-mixed-lacks` |
| P | one wrong character in the context: there is no edit budget | bold on `total`, context `the total due` | `thx <b>total</b> due` | fail: `the context is not in the output` | `fm-wrong-letter` (M525) |
| I | another mark on the span as well | bold on `total`, context `the total due` | `the <i><b>total</b></i> due` | pass | `fm-other-mark` |
| I | marked words elsewhere on the page | bold on `total`, context `the total due` | `<p><b>Invoice</b> 12</p><p>the <b>total</b> due</p><p><i>paid</i></p>` | pass | `fm-elsewhere` |
| I | a negative test on plain words, on a page that has a mark elsewhere | not bold on `total`, context `the total due` | `<p>the total due</p><p><b>note</b></p>` | pass | `fm-neg-plain` |
| I | a negative test for bold, the span italic | not bold on `total`, context `the total due` | `the <i>total</i> due` | pass | `fm-neg-other-mark` |
| P | the span is plain | bold on `total`, context `the total due` | `the total due` | fail: `the span lacks ['bold']` | `fm-no-mark` |
| P | italic where bold is asked | bold on `total`, context `the total due` | `the <i>total</i> due` | fail: `the span lacks ['bold']` | `fm-wrong-mark` |
| P | half the span marked | bold on `total amount`, context `the total amount due` | `the <b>total</b> amount due` | fail: `the span lacks ['bold']` | `fm-half` |
| P | the whole paragraph marked | bold on `total`, context `the total due` | `<p><b>the total due</b></p>` | fail: `['bold'] runs onto the text around the span` | `fm-whole-paragraph` |
| P | a neighboring word marked too | bold on `total`, context `the total due` | `the <b>total due</b>` | fail: `['bold'] runs onto the text around the span` | `fm-neighbour` |
| P | a negative test on an output that has no mark anywhere: nothing shows it could have written one | not bold on `total`, context `the total due` | `the total due` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-neg-no-marks` |
| I | `<ins>` is underlined | underline on `total`, context `the total due` | `the <ins>total</ins> due` | pass | `fm-ins` |
| I | `<ins>` is an insertion | inserted on `total`, context `the total due` | `the <ins>total</ins> due` | pass | `fm-inserted` |
| I | `<ins>` is an insertion and underlined | inserted + underline on `total`, context `the total due` | `the <ins>total</ins> due` | pass | `fm-ins-both` |
| I | `text-decoration: none` takes off the underline of `<ins>`, not the insertion | inserted on `total`, context `the total due` | `the <ins style="text-decoration:none">total</ins> due` | pass | `fm-ins-none` |
| P | `<u>` is underlined, not inserted | inserted on `total`, context `the total due` | `the <u>total</u> due` | fail: `the span lacks ['inserted']` | `fm-inserted-u` |
| P | a raised word is not inserted | inserted on `total`, context `the total due` | `the <sup>total</sup> due` | fail: `the span lacks ['inserted']` | `fm-inserted-sup` |
| P | a caret written before the word is no mark | inserted on `total`, context `the total due` | `<p>^ the total due</p><p><ins>x</ins></p>` | fail: `the span lacks ['inserted']` | `fm-inserted-caret` |
| P | `<del>` is a deletion, not an insertion | inserted on `total`, context `the total due` | `the <del>total</del> due` | fail: `the span lacks ['inserted']` | `fm-inserted-del` |
| P | an underline style is not inserted | inserted on `total`, context `the total due` | `the <span style="text-decoration:underline">total</span> due` | fail: `the span lacks ['inserted']` | `fm-inserted-style` |
| I | a negative test for inserted, the span underlined by `<u>` | not inserted on `total`, context `the total due` | `the <u>total</u> due` | pass | `fm-neg-inserted-u` |
| P | a negative test for inserted, the span in `<ins>` | not inserted on `total`, context `the total due` | `the <ins>total</ins> due` | fail: `the span carries ['inserted']` | `fm-neg-inserted` |
| P | an `<ins>` drawn with no underline is no evidence of marks for an absent-bold test, as before `inserted` existed | not bold on `total`, context `the total due` | `<p>the <ins style="text-decoration:none">total</ins> due</p>` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-neg-ins-none-bold` |
| P | the same for an absent-underline test, with the `<ins>` elsewhere | not underline on `total`, context `the total due` | `<p>the total due</p><p><ins style="text-decoration:none">x</ins></p>` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-neg-ins-none-underline` |
| I | any mark is evidence for an absent-inserted test | not inserted on `total`, context `the total due` | `<p>the total due</p><p><b>x</b></p>` | pass | `fm-neg-inserted-evidence` |
| I | the mark takes in the comma after the span | bold on `total`, context `the total, due` | `the <b>total,</b> due` | pass | `fm-punct-inside` |
| I | the mark stops before the comma after the span | bold on `total`, context `the total, due` | `the <b>total</b>, due` | pass | `fm-punct-outside` |
| I | the context locates by its letters and digits: a final period of it that the page lacks is no difference | bold on `total due`, context `the total due and a late fee applies.` | `<p>the <b>total due</b> and a late fee applies</p>` | pass | `fm-context-final-period` (M800) |
| P | ...but a letter of the context that differs does not locate it | bold on `total due`, context `the total due and a late fee applied.` | `<p>the <b>total due</b> and a late fee applies</p>` | fail | `fm-context-other-letters` (M800) |
| I | a marked word two words away is not the span's neighbor | bold on `total`, context `the old total due` | `<b>the</b> old <b>total</b> due` | pass | `fm-far-neighbour` |
| I | an end tag that crosses another mark: the first word keeps what it closes | bold on `big`, context `the big total due` | `the <b><i>big</b> total</i> due` | pass | `fm-crossed` |
| I | an end tag that crosses another mark: the second goes on after it | italic on `total`, context `total` | `the <b><i>big</b> total</i> due` | pass | `fm-crossed-goes-on` |
| I | an unclosed head does not hide the body | bold on `total`, context `the total due` | `<html><head><title>t<body><p>the <b>total</b> due` | pass | `fm-unclosed-head` |
| I | the font shorthand | italic + bold on `total`, context `the total due` | `the <span style="font: italic bold 12px serif">total</span> due` | pass | `fm-font-shorthand` |
| I | a numeric font weight of 600 or more | bold on `total`, context `the total due` | `the <span style="font-weight:650">total</span> due` | pass | `fm-weight-650` |
| I | `text-decoration: none` on a span inside `<u>` does not take the inherited underline off, as in a browser | underline on `total`, context `the total due` | `the <u><span style="text-decoration:none">total</span></u> due` | pass | `fm-underline-none` |
| I | `vertical-align: baseline` does not take an inherited superscript off, as in a browser | sup on `2`, context `x2 + 1` | `x<sup><span style="vertical-align: baseline">2</span></sup> + 1` | pass | `fm-baseline` |
| I | an all-caps span is found in lower case (as `present` reads case at Words): `US` meets `us` | bold on `US`, context `US` | `in <b>us</b>` | pass | `fm-caps-fold` |
| P | the span's sign is a claim: `-5` is not on a page that writes `5` | bold on `-5`, context `x -5` | `<p>x <b>5</b></p>` | fail: `the context is not in the output` | `fm-span-sign` (M801) |
| P | the span's digit separator is a claim: `1,240` is not `1240` | bold on `1,240`, context `1,240 total` | `<p><b>1240</b> total</p>` | fail: `the context is not in the output` | `fm-span-separator` (M801) |
| P | a blank between the span's digits is a claim: `10 20` is not `1020` | bold on `10 20`, context `code 10 20 ok` | `<p>code <b>1020</b> ok</p>` | fail: `the context is not in the output` | `fm-span-blank-digits` (M801) |
| I | the case of a word of capitals inside a longer span folds, as present reads it | bold on `start US end`, context `start US end` | `<p><b>start us end</b></p>` | pass | `fm-span-caps-words` (M801) |
| P | a footnote dagger of the span is a claim: `Total†` is not `Total` | bold on `Total†`, context `Total† revenue` | `<p><b>Total</b> revenue</p>` | fail: `the context is not in the output` | `fm-span-dagger` (M801) |
| I | Arabic kaf for Persian keheh in the span is the same letter | bold on `كتب`, context `كتب` | `<p><b>کتب</b></p>` | pass | `fm-span-kaf` (M801) |
| I | a maths span is its rendered text | bold on `$x \le 5$`, context `$x \le 5$` | `<p><b>x ≤ 5</b></p>` | pass | `fm-span-math` (M801) |
| I | a footnote mark inside the span is optional | bold on `Smith and Jones`, context `Smith and Jones said` | `<p><b>Smith<sup>1</sup> and Jones</b> said</p>` | pass | `fm-span-fn-sup` (M801) |
| I | a bracketed footnote mark inside the span is optional | bold on `Smith and Jones`, context `Smith and Jones said` | `<p><b>Smith [1] and Jones</b> said</p>` | pass | `fm-span-fn-bracket` (M801) |
| P | a plain digit after a letter is not a superscript | sup on `2`, context `x2 + 1` | `x2 + 1` | fail: `the span lacks ['sup']` | `fm-caret-plain` (M800) |
| P | an inline footnote symbol is not a superscript | sup on `†`, context `Total† due` | `Total† due` | fail: `the span lacks ['sup']` | `fm-fn-inline` |
| P | an inline asterisk is not a superscript | sup on `*`, context `Total* due` | `Total* due` | fail: `the span lacks ['sup']` | `fm-fn-star-inline` |
| P | a raised footnote symbol where none may be raised | not sup on `†`, context `Total† due` | `Total<sup>†</sup> due` | fail: `the span carries ['sup']` | `fm-fn-absent-raised` |
| P | a superscript element with a subscript style is a subscript | sup on `2`, context `H2O` | `H<sup style="vertical-align: sub">2</sup>O` | fail: `the span lacks ['sup']` | `fm-sup-style-sub` |
| P | a negative test where the only marks are on no text: empty elements do not count | not bold on `total`, context `the total due` | `<p>the total due</p><b></b><i class=fa></i>` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-neg-empty-element` |
| I | `text-decoration: none` takes off the element's own underline | not underline on `total`, context `the total due` | `<p>the <u style="text-decoration: none">total</u> due</p><p><b>x</b></p>` | pass | `fm-own-none` |
| I | a `font` shorthand that names no weight draws the text plain | not bold on `total`, context `the total due` | `<p>the <b style="font: 12px serif">total</b> due</p><p><i>x</i></p>` | pass | `fm-font-resets` |
| P | a mark inside a head and title that an end tag closes is hidden, as the text view hides them | bold on `total`, context `the total due` | `<head><title>the <b>total</b> due</title></head><p>the total due</p>` | fail: `the span lacks ['bold']` | `fm-closed-head` |
| I | an unclosed head hides nothing: its text and marks are read, as the text view reads them | bold on `total`, context `the total due` | `<head>intro the <b>total</b> due` | pass | `fm-head-bare-text` |
| P | an unclosed comment hides what follows it under the WHATWG HTML5 parser (reader.md One parser) | bold on `total`, context `the total due` | `<p>Intro</p><!-- figure placeholder <p>the <b>total</b> due</p>` | fail: `the context is not in the output` | `fm-unclosed-comment` |
| I | markup that is no tag is text: CDATA, a processing instruction and a stray < hide nothing | bold on `total`, context `the total due` | `<![CDATA[x]]><?xml v?><p>a<b the <b>total</b> due</p>` | pass | `fm-cdata` |
| I | an html tag inside markdown is read as html | sub on `2`, context `H2O` | `H<sub>2</sub>O` | pass | `fm-markdown-html` |
| P | a negative test, the span marked | not bold on `total`, context `the total due` | `the <b>total</b> due` | fail: `the span carries ['bold']` | `fm-neg-marked` |
| P | a negative test, the words not on a page that has marks | not bold on `total`, context `the total due` | `<p>nothing <b>here</b></p>` | fail: `the context is not in the output` | `fm-neg-missing` |
| P | the context is not on the page | bold on `total`, context `the total due` | `<b>total</b>` | fail: `the context is not in the output` | `fm-missing-context` |
| P | a heading is drawn bold but is not a mark | bold on `total`, context `total` | `<h2>total</h2>` | fail: `the span lacks ['bold']` | `fm-heading` |
| P | a table heading is not a mark | bold on `total`, context `total` | `<table><tr><th>total</th></tr></table>` | fail: `the span lacks ['bold']` | `fm-th` |
| P | `<mark>` is not a mark here | bold on `total`, context `the total due` | `the <mark>total</mark> due` | fail: `the span lacks ['bold']` | `fm-mark-element` |
| P | a link is drawn underlined but is not a mark | underline on `total`, context `the total due` | `the <a href='#'>total</a> due` | fail: `the span lacks ['underline']` | `fm-link` |
| P | markdown markers written into an html output | bold on `total`, context `the total due` | `the **total** due` | fail: `the span lacks ['bold']` | `fm-raw-markdown` |
| I | mathematical bold letters are bold, read as the letters | bold on `total`, context `the total due` | `the 𝐭𝐨𝐭𝐚𝐥 due` | pass | `fm-math-bold-letters` |
| I | mathematical italic letters are italic | italic on `total`, context `the total due` | `the 𝑡𝑜𝑡𝑎𝑙 due` | pass | `fm-math-italic-letters` |
| I | mathematical bold italic letters are both | bold + italic on `total`, context `the total due` | `the 𝒕𝒐𝒕𝒂𝒍 due` | pass | `fm-math-bold-italic-letters` |
| I | mathematical sans-serif bold letters are bold | bold on `total`, context `the total due` | `the 𝘁𝗼𝘁𝗮𝗹 due` | pass | `fm-math-sans-bold-letters` |
| P | mathematical italic letters are not bold | bold on `total`, context `the total due` | `the 𝑡𝑜𝑡𝑎𝑙 due` | fail: `the span lacks ['bold']` | `fm-math-italic-not-bold` |
| P | an absent-bold test fails on mathematical bold letters | not bold on `total`, context `the total due` | `the 𝐭𝐨𝐭𝐚𝐥 due` | fail: `the span carries ['bold']` | `fm-math-bold-absent` |
| P | mathematical bold letters on the neighbor run onto the span | bold on `total`, context `the total due` | `the <b>total</b> 𝐝𝐮𝐞` | fail: `['bold'] runs onto the text around the span` | `fm-math-bold-neighbour` |
| I | a Unicode superscript is `<sup>` | sup on `2`, context `x2 + 1` | `x² + 1` | pass | `fm-unicode-sup` |
| I | a Unicode subscript is `<sub>` | sub on `2`, context `H2O` | `H₂O` | pass | `fm-unicode-sub` |
| I | a raised glyph and a `<sup>` figure: `present` does not find the context, so it is found as written | sup on `12`, context `x12 + 1` | `x¹<sup>2</sup> + 1` | pass | `fm-glyph-mixed` |
| P | a plain digit is no superscript | sup on `2`, context `x2 + 1` | `x2 + 1` | fail: `the span lacks ['sup']` | `fm-glyph-plain-digit` |
| P | a subscript glyph where a superscript is asked | sup on `2`, context `x2 + 1` | `x₂ + 1` | fail: `the span lacks ['sup']` | `fm-glyph-sub-for-sup` |
| P | a glyph on the neighbor runs onto the text around the span | sup on `2`, context `x23 + 1` | `x<sup>2</sup>³ + 1` | fail: `['sup'] runs onto the text around the span` | `fm-glyph-neighbour` |
| P | an absent-superscript test fails on a glyph | not sup on `2`, context `x2 + 1` | `x² + 1` | fail: `the span carries ['sup']` | `fm-glyph-absent` |
| I | a superscript written in maths is a superscript | sup on `2`, context `x2 + 1` | `$x^{2}$ + 1` | pass | `fm-latex-sup` |
| P | an absent-superscript test fails on a maths superscript | not sup on `2`, context `x2 + 1` | `$x^{2}$ + 1` | fail: `the span carries ['sup']` | `fm-latex-sup-absent` |
| I | a script in a `<math>` element is a superscript | sup on `2`, context `x2 + 1` | `<math>x^{2}</math> + 1` | pass | `fm-math-element-sup` |
| I | a subscript written in inline maths is a subscript | sub on `1`, context `the volume V1 was` | `the volume $V_1$ was` | pass | `fm-latex-sub` |
| I | the same in `\(..\)`, with braces | sub on `1`, context `the volume V1 was` | `the volume \(V_{1}\) was` | pass | `fm-latex-sub-paren` |
| I | a `\mathrm` base is plain context | sub on `50`, context `LC50` | `$\mathrm{LC}_{50}$` | pass | `fm-latex-sub-mathrm` |
| P | a script that differs from the span | sub on `1`, context `the volume V1 was` | `the volume $V_2$ was` | fail: `the context is not in the output` | `fm-latex-sub-other-script` |
| P | an absent-subscript test fails on a maths subscript | not sub on `1`, context `the volume V1 was` | `<p><b>x</b> the volume $V_1$ was</p>` | fail: `the span carries ['sub']` | `fm-latex-sub-absent` |
| I | a command with no argument is a symbol and the script after it is read | sup on `-3`, context `1.5×10-3 m` | `$1.5 \times 10^{-3}$ m` | pass | `fm-latex-times` |
| P | maths is no mark for an absent-bold test | not bold on `total`, context `the total due` | `<p>the total due</p><p>$x_1$</p>` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-latex-absent-bold` |
| P | `\frac` makes no script | sub on `1`, context `x1` | `$\frac{x}{y}_1$` | fail: `the context is not in the output` | `fm-latex-frac` |
| I | a combining long stroke overlay is strikethrough | strike on `total`, context `the total due` | `the t̶o̶t̶a̶l̶ due` | pass | `fm-overlay-strike` |
| I | a combining short stroke overlay is strikethrough | strike on `total`, context `the total due` | `the t̵o̵t̵a̵l̵ due` | pass | `fm-overlay-short-strike` |
| I | a combining low line is underline | underline on `total`, context `the total due` | `the t̲o̲t̲a̲l̲ due` | pass | `fm-overlay-underline` |
| P | a stroke overlay is not underline | underline on `total`, context `the total due` | `the t̶o̶t̶a̶l̶ due` | fail: `the span lacks ['underline']` | `fm-overlay-wrong-mark` |
| P | an absent-strike test fails on a stroke overlay | not strike on `total`, context `the total due` | `the t̶o̶t̶a̶l̶ due` | fail: `the span carries ['strike']` | `fm-overlay-absent` |
| P | an overlay on the next word runs onto the span | strike on `total`, context `the total due` | `the <s>total</s> d̶u̶e̶` | fail: `['strike'] runs onto the text around the span` | `fm-overlay-neighbour` |
| I | `\mathbf` in maths is bold | bold on `total`, context `the total due` | `the $\mathbf{total}$ due` | pass | `fm-latex-bold` |
| I | `\textbf` and `\boldsymbol` in maths are bold | bold on `total`, context `the total due` | `the $\boldsymbol{total}$ due` | pass | `fm-latex-textbf` |
| I | `\mathit`, `\textit` and `\emph` in maths are italic | italic on `total`, context `the total due` | `the $\emph{total}$ due` | pass | `fm-latex-italic` |
| I | `\underline` in maths is underlined | underline on `total`, context `the total due` | `the $\underline{total}$ due` | pass | `fm-latex-underline` |
| I | `\sout` in maths is struck through | strike on `total`, context `the total due` | `the $\sout{total}$ due` | pass | `fm-latex-strike` |
| P | an absent-bold test fails on `\mathbf` | not bold on `total`, context `the total due` | `the $\mathbf{total}$ due` | fail: `the span carries ['bold']` | `fm-latex-bold-absent` |
| P | a bold run in maths that takes in the neighbor runs onto the span | bold on `total`, context `the total due` | `$\mathbf{the total} due$` | fail: `['bold'] runs onto the text around the span` | `fm-latex-bold-neighbour` |
| I | WHATWG foreign-content breakout: `<b>` inside `<math>` closes `<math>` and marks the span (reader.md One parser) | bold on `total`, context `the total due` | `the <math><b>total</b></math> due` | pass | `fm-in-math` |
| I | a mark inside `<code>` is read like any other | bold on `total`, context `the total due` | `the <code><b>total</b></code> due` | pass | `fm-in-code` |
| P | a mark inside a script is not on the page | bold on `total`, context `the total due` | `the <script><b>total</b></script> due` | fail: `the context is not in the output` | `fm-hidden` |
| P | a style that draws the text plain inside `<b>` | bold on `total`, context `the total due` | `the <b><span style="font-weight:normal">total</span></b> due` | fail: `the span lacks ['bold']` | `fm-style-cancelled` |
| P | a class is not read: there is no style sheet | bold on `total`, context `the total due` | `the <span class="bold">total</span> due` | fail: `the span lacks ['bold']` | `fm-class` (M57b) |
| I | a word broken at a line end is the word, as `present` reads it | bold on `total`, context `the total due` | `the <b>to-\ntal</b> due` | pass | `fm-hyphen-break` (M57b) |
| I | a word broken at a line end by a `<br>` after a hyphen is the word, as `present` reads it | bold on `total`, context `the total due` | `the <b>to-<br>tal</b> due` | pass | `fm-hyphen-break-br` |
| I | an Arabic yeh in the gold and a Persian yeh on the page are one letter, as `present` reads them | bold on `كتاب`, context `كيف كتاب جدا` | `كيف <b>کتاب</b> جدا` | pass | `fm-yeh` |
| I | a word broken with a hyphen and a space on one line is the word | bold on `profound`, context `the profound due` | `the <b>pro- found</b> due` | pass | `fm-wrap-flat` |
| I | math in the span is read as the text it renders | bold on `x`, context `the x due` | `the <b>$x$</b> due` | pass | `fm-math-span` |
| P | the words in another order | bold on `total amount`, context `the total amount due` | `the <b>amount total</b> due` | fail: `the context is not in the output` | `fm-wrong-order` |
| P | a subscript where a superscript is asked | sup on `2`, context `H2O` | `H<sub>2</sub>O` | fail: `the span lacks ['sup']` | `fm-sub-for-sup` |
| B | a span that is a whole longer word, placed by its letters, carries the mark | bold on `total`, context `total` | `<b>subtotal</b>` | pass | `fm-word-edge` |
| I | a span after an elision is placed by its letters: `l'<i>Histoire` holds `Histoire` italic | italic on `Histoire`, context `Histoire` | `<p>l'<i>Histoire</i> des</p>` | pass | `fm-subword-elision` |
| P | the elision italic instead: `<i>l'</i>Histoire` does not hold `Histoire` italic | italic on `Histoire`, context `Histoire` | `<p><i>l'</i>Histoire des</p>` | fail | `fm-subword-elision-wrong` |
| P | a span that ends a bold word: the letters before it are bold too, a spill | bold on `total`, context `subtotal` | `<p><b>subtotal</b> due</p>` | fail | `fm-subword-spill` |
| B | one marked copy among unmarked ones passes | bold on `total`, context `the total due` | `<p>the total due</p><p>the <b>total</b> due</p>` | pass | `fm-a-copy` |
| B | words run together are placed by their letters, so the mark is read on the span | bold on `total`, context `the total due` | `the<b>total</b>due` | pass | `fm-spacing-edge` |
| B | a case error on the span is not seen | bold on `Total`, context `the Total due` | `the <b>TOTAL</b> due` | pass | `fm-case-blind` |
| P | a negative test fails when any copy is marked | not bold on `total`, context `the total due` | `<p>the total due</p><p>the <b>total</b> due</p>` | fail: `the span carries ['bold']` | `fm-neg-all-copies` |
| I | a `<pre>` block is code, a line of prose around it is not | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | `<p>intro</p><pre>def total(xs):\n    s = 0\n    return s</pre><p>after</p>` | pass | `fm-code-pre` |
| I | a markdown fence is code, as the harness turns it to html | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | ``intro\n\n```python\ndef total(xs):\n    s = 0\n    return s\n```\n\nafter`` | pass | `fm-code-fence` |
| I | white space and indentation inside the block are folded | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | `<p>intro</p><pre>def total(xs):\n  s   =  0\n\n\n        return s</pre><p>after</p>` | pass | `fm-code-indent` |
| I | inline `<code>` carries the mark | code on `total(xs)`, context `call total(xs) twice` | `call <code>total(xs)</code> twice` | pass | `fm-code-inline` |
| P | the same lines as a paragraph | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | `<p>intro</p><p>def total(xs):\n    s = 0\n    return s</p><p>after</p>` | fail: `the span lacks ['code']` | `fm-code-prose` |
| P | code cut short: the last line is missing | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | `<p>intro</p><pre>def total(xs):\n    s = 0</pre><p>after</p>` | fail: `the context is not in the output` | `fm-code-truncated` |
| P | one wrong symbol in a line: there is no edit budget | code on `def total(xs):\n    s = 0\n    return s`, context `def total(xs):\n    s = 0\n    return safter` | `<p>intro</p><pre>def total(xs):\n    s = 0\n    return t</pre><p>after</p>` | fail: `the context is not in the output` | `fm-code-wrong-symbol` |
| P | a line from the middle of a block, with the lines beside it as context: they carry the mark too | code on `s = 0`, context `def total(xs):\ns = 0\n    return s` | `<pre>def total(xs):\n    s = 0\n    return s</pre>` | fail: `['code'] runs onto the text around the span` | `fm-code-middle` |
| P | a block whose mark runs onto the prose before it | code on `def total(xs):\n    s = 0\n    return s`, context `introdef total(xs):\n    s = 0\n    return s` | `<p>intro <code>x</code></p><pre>def total(xs):\n    s = 0\n    return s</pre>` | fail: `the context is not in the output` | `fm-code-leak` |
| I | a negative test for code on prose, on a page that has a block elsewhere | not code on `intro text`, context `intro text` | `<p>intro text</p><pre>x = 1</pre>` | pass | `fm-neg-code-prose` |
| P | a negative test for code on a page with no mark anywhere | not code on `intro text`, context `intro text` | `<p>intro text</p>` | fail: `the output has no marks at all, so it cannot show that a mark is absent` | `fm-neg-code-no-marks` |
<!-- /cases -->

## Blind spots

- **A context is placed as `present` places it, else by its letters**: a context the chain finds is placed by its
  words; one it cannot (a span that starts or ends inside a word, `l'<i>Histoire`; words run together, `the<b>total</b>due`)
  is placed by its letters, and the marks are read on exactly the span's letters: `Histoire` is italic in
  `l'<i>Histoire</i>` and not in `<i>l'</i>Histoire` (cases fm-subword-elision, fm-subword-elision-wrong), and the letters of
  the word outside the span count as neighbours (case fm-subword-spill). A test should carry a context for the anchor.
- **Case is not compared**: a case error on the span is the exact-text tests' business (case fm-case-blind).
- **A second copy** of the phrase elsewhere on the page can carry the mark for a positive test (case fm-a-copy).

- A word broken at a line end is the word, as `present` reads it (case fm-hyphen-break). A character form that spans two runs (a combining accent, two apostrophes that fold to a
  quotation mark, an arrow written in two characters) is read as written when a mark boundary falls inside it
  (relation M57b in the certificate).
- It reads no style sheet or class (case fm-class); a system that writes `<span class="bold">` fails.
- A mark is read from the output, not from the page: the gold says what the page prints, and a test whose page does not
  print it is wrong (the datasets check this against the pages' fonts, not this scorer).

## Why it fails

The why reads `the span lacks ['bold']`, `['bold'] runs onto the text around the span`, `the span carries ['bold']`,
`the context is not in the output` or `the output has no marks at all, so it cannot show that a mark is absent`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:format-rules -->
| reason | rule | cases |
|---|---|---|
| `the span lacks [{x}]` | [How it reads](#how-it-reads) | `fm-mixed-lacks`, `fm-no-mark`, `fm-wrong-mark`, `fm-half`, `fm-inserted-u` (+23 more) |
| `the span carries [{x}]` | [How it reads](#how-it-reads) | `fm-mixed-carried`, `fm-neg-inserted`, `fm-fn-absent-raised`, `fm-neg-marked`, `fm-math-bold-absent` (+6 more) |
| `[{x}] runs onto the text around the span` | [What a mark is](#what-a-mark-is) | `fm-whole-paragraph`, `fm-neighbour`, `fm-math-bold-neighbour`, `fm-glyph-neighbour`, `fm-overlay-neighbour` (+3 more) |
| `the context is not in the output` | [How it reads](#how-it-reads) | `fm-wrong-letter`, `fm-context-other-letters`, `fm-span-sign`, `fm-span-separator`, `fm-span-blank-digits` (+11 more) |
| `the output has no marks at all, so it cannot show that a mark is absent` | [How it reads](#how-it-reads) | `fm-neg-no-marks`, `fm-neg-ins-none-bold`, `fm-neg-ins-none-underline`, `fm-neg-empty-element`, `fm-latex-absent-bold` (+1 more) |
<!-- /why -->

## See also

[list_markers.md](list_markers.md), [README.md](README.md#what-the-tests-cannot-see).
