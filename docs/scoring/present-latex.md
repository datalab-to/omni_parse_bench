# `present` with a latex arg

<!-- summary:latex -->
This test asks whether an equation that renders like the gold appears in the page's math, as a whole expression.

**Passes:** gold `x^2`, output `$$x^{2}$$`: inline or display, with or without braces (case `tex-display`).

**Fails:** gold `x^2`, output `$x^3$`: another exponent (case `tex-symbol`).

- **Free:** inline or display math, braces, spacing commands, synonyms of a symbol (`\le` for `\leq`, case `tex-synonym`), and a plain-text or `<sup>` spelling of a plain equation.
- **Costs an edit:** nothing: an equation is compared as a whole expression and has no edit budget.
- **Always fails:** another letter case (case `tex-case`), another exponent or symbol, and a single bracket for a double bracket.
<!-- /summary -->

**Asks:** an equation that renders like this one appears in the page's math, as a whole expression.

Family: text. Reads: `html`. Tests in the dataset: <!-- count:type.present_latex -->6,365<!-- /count -->.

## How it reads

This is the one text test that does not read the normalizer chain. Both the gold and each math span of the output are rendered with
KaTeX and compared as sequences of symbols, so spacing, fonts that KaTeX treats alike, and synonyms vanish, while
case and symbols that render differently count.
Within a superscript, `\top`, `\intercal` and plain `T` compare alike, including in `A^{-T}`. A T in
blackboard, script or fraktur remains distinct, as do indexed symbols such as `T_1` and uses outside a
superscript. Two adjacent single
bars compare as a double bar, so `||x||` and `\lVert x\rVert` match. This also folds the touching bars in
`|a||b|`, allowing a match with `|a\|b|` even though those expressions can have different meanings.

- `\bar` and `\overline` match over one symbol; `\vec` and `\overrightarrow` match over one letter.
  Accents over multiple symbols remain distinct.
- Short and long arrows match in each direction: →/⟶, ↦/⟼, ←/⟵, ⇒/⟹, ⇐/⟸, ⇔/⟺ and ↔/⟷.
- Binary and big operator glyphs match when they carry scripts: ∪/⋃, ∩/⋂, ⊕/⨁, ⊗/⨂, ⊙/⨀,
  ∨/⋁, ∧/⋀ and ⊔/⨆. Σ/∑ and Π/∏ match only with an explicit lower limit containing =, ≠, ∈, ∉, ≤ or ≥.
  Their scripts and surrounding structure still have to match. Ordinary binary operators and indexed
  covariance symbols such as `\Sigma_{xy}` stay distinct from big operators.
- The triangle forms ⊲/◃ and ⊳/▹, and the subset forms ⊊/⫋, ⊋/⫌, ⊆/⫅ and ⊇/⫆ match.
  ⊴ and ⊵ stay distinct; no smaller counterparts are supplied by KaTeX for these forms.
- The bullet operator ∙ and middle dot · stay distinct. `\mid`, `\vert` and `|` already match, as do
  a degree sign and `^\circ`.
- Double-bracket glyphs ⟦ and ⟧ match pairs of square brackets, as in `W⟦z⟧` and `W[[z]]`.
  A pair remains distinct from a single bracket, though the matcher can find a single-bracket expression
  nested inside a pair.
- Explicitly sized angle fences (`\left<...\right>`, `\bigl<...\bigr>`) and the Unicode angle
  brackets 〈 〉 and 〈 〉 match ⟨ ⟩. Bare `<` and `>` remain relations.
- Unicode mathematical letters are normalized to their base letter while retaining double-struck, script
  and fraktur fonts; bold and italic are dropped as with the corresponding LaTeX fonts. For example ℝ
  matches `\mathbb{R}`, not plain R. `\mathds` is read as `\mathbb` and `\mbox` as `\text`.
- A prime or several primes followed by a superscript or subscript read the same whether the primed base is braced
  or not: `{x'}^n`, `x'^n` and `x^{\prime n}` match (TeX merges the prime of `x'^n` with the exponent into one
  superscript, while the braces make two levels; both mean (x')ⁿ), as do `{x''}^n` and `x''^n`, `{x'}_n` and `x'_n`,
  and `{x'}_i^2` and `x'^2_i` (cases tex-prime-script, tex-prime-script-sub, tex-prime-command). The primes read as a superscript of their own, before the subscript and the
  exponent. `x^\prime` and `x^{\prime}` match `x'`. Only leading primes are split off: `{x^a}^b` and `x^{ab}`
  stay distinct (case tex-nested-exponent), as do another exponent and another number of primes (case tex-prime-count).
- Two indices stacked in a script read as one stack, however written: `{k \atop 1}`, `\substack{k\\1}` and
  `\genfrac{}{}{0pt}{}{k}{1}` match (case tex-stack). Their order and content stay: `\substack{k\\1}` is not
  `\substack{1\\k}`, nor `k_1` (case tex-stack-flat). Stacks of three or more rows are read as written.
  `\underset{b}{a}` is the same stack of `a` over `b`, in an index or anywhere else: `\underset{1}{k}` matches
  `{k \atop 1}` (case tex-stack-underset), `\underset{2}{k}` does not (case tex-stack-underset-rows), and a flat
  `k_1` is no longer `\underset{1}{k}` (case tex-stack-underset-flat). An operator under `\underset` keeps its limit
  reading: `\underset{x}{\max}` is `\max_x`, as are `\underset{n \to \infty}{\lim}` and `\underset{i=1}{\sum}`.
  `\overset` is not a stack.
- `\surd` before one symbol or one braced group is `\sqrt` of it: `\surd 2` and `\surd{x+1}` match `\sqrt{2}` and
  `\sqrt{x+1}` (case tex-surd). One symbol followed by another operand, or by a script, is not: `\surd 2x` is not
  `\sqrt{2x}` (case tex-surd-run). A blank between the sign, its radicand and what follows (`\,`, `\;`, `\quad`, `\ `), or a full stop, comma, semicolon or colon right after the radicand, is no operand: `a \surd 2 \, = 0` matches `a \surd 2 = 0` and `x \surd q .` matches `x \surd q`, as for every other symbol (relations M434 and M435). `\overset{\circ}{A}` and `\overset{\circ}A` are the ring `\mathring{A}`
  (case tex-ring), over the whole base: `\overset{\circ}{AB}` is not `\mathring{A}B` (case tex-ring-product), and a
  degree sign `A^\circ` is not a ring.
- A display is also read as its top-level pieces, and a gold that is one whole piece, or a run of consecutive whole
  pieces, matches. The pieces are the rows of a row structure (`aligned`, `align`, `alignat`, `gathered`, `gather`,
  `split`, `cases`, `eqnarray`, an `array` with an equation layout of columns such as `l`, `rl` or `rcl`, and top-level
  `\\`), with each row's alignment `&` removed, and within a row the statements that stand apart at the top level (outside
  braces, `\left..\right` and environments) at a `\quad` or `\qquad`, a comma before a space, a semicolon, or one of the
  connecting words `and`, `or`, `for`, `if`, `when`, `where` and `with` in `\text{}`. So `2y=3` is found in
  `$$x=1 \quad 2y=3$$`, which no digit before it may stop, and so is `2y=3 \quad 3z=5` among three statements
  (cases tex-display-piece, tex-display-run, tex-display-row). A condition after a comma is a piece of its own:
  `f(x)=0, \quad x>0` holds `f(x)=0`, and `f(x)=0, x>0` as a run. A run has no gaps (case tex-display-gap), a
  matrix is not a layout of equations, so none of its rows or cells is a piece (case tex-display-matrix-cell), and a
  piece must be all of the gold: this reading adds matches where a neighbouring digit, sign or exponent kept a
  statement from standing as a whole, and relaxes nothing else (letters and other symbols beside a match are free,
  as in the rule below).
- In an array's column spec, an `@{…}` or `!{…}` insert that only spaces (`\quad`, `\qquad`, `\,`, `\;`, `\:`, `\!`,
  `\hspace{…}`, `\kern…`, or nothing) reads as absent, so `\begin{array}{l@{\qquad}rcl}` reads as `{lrcl}`
  (case tex-array-insert). An insert with any other content (`@{:}`) is not read, and the span with it is no math,
  as before.
- A big operator written as a glyph with `<sub>` and `<sup>` scripts in the page's text reads as the LaTeX it writes:
  `∫<sub>Ω</sub> f dx` is `\int_\Omega f\,dx` and `∑<sub>i=1</sub><sup>n</sup> a<sub>i</sub>` is `\sum_{i=1}^{n} a_i`
  (case tex-big-operator-html), with the same glyph rules as in math (∑ with a lower limit holding = is Σ). The operator,
  its limits and their order still have to match (cases tex-big-operator-limit, tex-big-operator-other).
- The Unicode characters of LaTeX's fences match them in plain text, as in math: ⟨ ⟩ for `\langle \rangle`,
  ⌊ ⌋ for `\lfloor \rfloor`, ⌈ ⌉ for `\lceil \rceil`, ‖ for `\|` and `\lVert \rVert`, | for `\vert` and `\lvert \rvert`
  (case tex-unicode-fence). Parentheses are not angle fences (case tex-unicode-fence-parens).
- Unicode prime marks ′, ″ and ‴ match one, two and three LaTeX primes, before or after a subscript (`L_i′` is `L_i'`; relations M458, M459). A raw `%` in math reads as `\%`
  when that renders; otherwise the original TeX is tried.
- ϱ/ρ and ϰ/κ match; ϖ (`\varpi`) is drawn differently from π and stays distinct. ∬ and ∭ match two and three consecutive ∫ symbols.
- Top-level `\\` in display math marks a row, as in an aligned or gathered environment. Empty superscripts
  and subscripts are dropped. If the row-aware match fails, the matcher also tries the earlier reading that
  ignored top-level row breaks; similarly, it can retry the earlier reading of a TeX percent comment.
- **A vulgar-fraction glyph is the fraction it stands for** (law `vulgar-fraction-glyph`): ½ ⅓ ⅔ ¼ ¾ ⅕ ⅖ ⅗ ⅘ ⅙ ⅚ ⅐ ⅛ ⅜ ⅝ ⅞ ⅑ ⅒ ↉ read as `1/2`, ..., `0/3`, so `\frac{1}{2}`, `\tfrac12` and `\dfrac{1}{2}` are found in `½`, in `$½$`, in `$x=½y$` (cases tex-fraction-glyph, tex-fraction-glyph-in), and on a line of its own outside `$` (case tex-fraction-glyph-bare); another fraction's glyph is not found (case tex-fraction-glyph-other). U+2044 (FRACTION SLASH) is the `/` of a fraction, as the text fold reads it (one definition, `normalize.FRACTION_SLASH`), so `1⁄2` and `$1⁄2$` hold `\frac12` too (cases tex-fraction-slash-char, tex-fraction-slash-char-math). A fraction is a whole expression: `11/2`, `1/23`, `1/2/2020` and `21/2` do not hold `\frac12` (cases tex-fraction-edge-*). A glyph reads as the slash form below, so it also finds `1/2`. A fraction written as plain text outside `$` is its slash form too: `<p>1/2</p>` and `<p>(a+b)/c</p>` hold `\frac{1}{2}` and `\frac{a+b}{c}` (cases tex-fraction-plain, tex-fraction-plain-parenthesized), and `a+b/c` does not (case tex-fraction-plain-unparenthesized); the plain-text reading applies to the output's text as it does to other symbols, so a fraction inside a sentence is found.
- A stacked fraction equals its slash form: `\frac{X}{Y}` is `X/Y` when X and Y are each one
  atom (a symbol, a number, or a group written in its own parentheses) and `(X)/(Y)` otherwise, each non-atom part
  in parentheses: `\frac{a}{b}` is `a/b`, `\frac{a+b}{c}` is `(a+b)/c` and not `a+b/c`. Either may be the gold
  (cases tex-fraction-text, tex-fraction-parenthesized, tex-fraction-stacked, tex-fraction-unparenthesized).
- Unicode math in plain text is math in the output: a line of plain text holding √, ∛, ∜, ∑, ∏, ∫ or a run of Unicode
  superscripts or subscripts is read as the LaTeX it writes, so `√x` is `\sqrt{x}` and `∑ᵢ₌₁ⁿ xᵢ` is
  `\sum_{i=1}^{n} x_{i}` (ᵢ₌₁ is `_{i=1}`, ⁿ is `^n`), in the output and in the gold alike (cases
  tex-unicode-root, tex-unicode-sum). Like any bare line, it must have no prose word.
- The plain-text fallback uses the same arrow, triangle and subset glyph aliases as math.
- **A percent or per mille sign after the match continues it**: it changes the value, so the edge rule that fails `a=b` in `a=b+c` fails `x=1` in `$x=1\%$`, `$x=1‰$`, `$x=1\permil$` and `x=\frac12` in `x=1/2%` (cases tex-percent-after, tex-percent-after-frac, tex-percent-after-plain, tex-permille-after). A raw `%` in math is a printed sign whenever the escaped form renders (case tex-percent-raw); the TeX-comment reading is only the fallback when it does not (case tex-percent-comment), never a second chance to match. A test that itself ends in the sign is not asked for another (case tex-percent-gold), and a sign outside the span is outside the expression. `\permil` and `\textperthousand` are read as ‰. Plain-text `present`'s number rule is separate.
- **Math nested more than 64 groups deep is not read.** KaTeX reads nested groups (`{`, `\left`, `\begin`) by
  recursion, and a span that nests thousands of them (or loops thousands of `\dots`) overran the stack of the
  embedded engine and killed the whole scoring process. A span nested deeper than `equations.MAX_NESTING` (64)
  now renders as no math, so a test whose equation is on the page's other spans still passes, and one that
  needed that span fails with `no math in the output` (case tex-too-deep). A gold equation that deep is refused
  as one that does not render. A run of unbraced commands (`\sqrt\sqrt...`, `\dots\dots...`) is bounded by the
  engine's own stack limit (1024 KB), with the same result.
- **One KaTeX call has a bounded cost.** KaTeX runs in QuickJS (`quickjs-ng`, through the vendored pykatex runtime
  in `omni_parse_bench/math/_pykatex/`), one context per worker thread and no lock between threads. Each call is
  limited to 1024 KB of stack (`equations.STACK_KB`), 256 MB of memory (`MEMORY_MB`) and 5 seconds of CPU time
  (`TIME_MS`); a call that reaches a limit is cut off, its context is dropped, and its span reads as no math, as
  for a span with an error (case tex-too-big, a span of five million characters). So one huge or looping output
  costs at most 5 seconds and 256 MB per span, never a hung or killed run. Real equations are far below the
  limits.

These glyph folds do not infer mathematical meaning: for example a long arrow can match a short arrow, and
an explicitly limited Σ can match a summation sign. Angle brackets stay distinct from inequality signs, and ℓ from `l`.
Script, double-struck and fraktur letters, Greek and Latin lookalikes, check and breve accents, = and ≡,
1 and 𝟙, ϖ and π, and Δ and △ stay distinct.

1. **Math spans** are `$..$`, `$$..$$`, `\(..\)`, `\[..\]`, `<math>` (TeX annotation or MathML), an equation
   environment, and a line that is nothing but LaTeX. Which dollars pair is decided by one reader, shared with the
   text tests ([internals.md](../contributors/internals.md#the-dollar-reader)). A page given as markdown leaves each of those spans as written when it becomes HTML, a span padded
   with spaces (`$ X_i $`) included, so its underscores and asterisks are no emphasis.
2. **The match is a whole expression**: no digit, sign or exponent may continue it. Letters beside it are allowed
   (a longer product), and two spans may join when only spaces or block breaks lie between them.
3. **Plain text fallback.** When the gold uses only symbols plain text can write (Greek letters, operators,
   relations, simple scripts) and reads as at least 2 characters, its text reading may also appear in the page
   text: `α = 0.05` for `\alpha=0.05`. Equation binary operators are `+ ＋ - − － ﹣ ± ∓ · × ÷ * / ∘`; equation relations and operators are the operators of [chain.md](chain.md) plus `, ; :` and arrows.
   Law `cjk_word_edge`: a CJK ideograph, kana or hangul character beside the equation is a word edge on either side (CJK text writes no blank: `因为x²+(2m-4)x<0`), and a full-width form (`（`, `）`, `＜`, `＝`, `＋`, `ｘ`) is the ASCII it widens, as the text fold reads it. Latin letters glued before it, a different exponent and a raised exponent written on the line (`x2`) still fail (relations M482 to M485).
4. **Before rendering**, an unknown command in the output is dropped (up to four distinct ones per span), and so
   are equation tags and labels.

## Rules

What the test ignores:

<!-- cases:latex-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | inline or display, braces | `x^2` | `$$x^{2}$$` | pass | `tex-display` |
| I | a full stop after the equation is no added term | `a=b` | `$a=b.$` | pass | `tex-full-stop-after` |
| I | another statement before it (`x=1, a=b`): the comma ends the first | `a=b` | `$x=1, a=b$` | pass | `tex-prefix-statement` |
| I | the border of a span is the border of an expression: a signed equation after another span | `-a=b` | `$x$ $-a=b$` | pass | `tex-border-before` |
| I | an operator that opens the next span does not continue the equation before it | `a=b` | `$a=b$ $+c$` | pass | `tex-border-after` |
| I | `\not=` is the not-equal sign | `a\neq b` | `$a\not= b$` | pass | `tex-not-equal` |
| I | `\(..\)` for `$..$` | `x=1` | `\(x=1\)` | pass | `tex-delimiters` |
| I | an equation environment and its tag | `x=1` | `\begin{equation}x=1\tag{3}\end{equation}` | pass | `tex-environment` |
| I | MathML with a TeX annotation | `x=1` | `<math>` with annotation `x=1` | pass | `tex-mathml` |
| I | spacing commands | `x\,y` | `$x y$` | pass | `tex-spacing` |
| I | bold letters | `\mathbf{x}+y` | `$x+y$` | pass | `tex-bold` |
| I | upright letters | `\mathrm{d}x` | `$dx$` | pass | `tex-upright` |
| I | a transpose in another form | `x^\top A x` | `$x^T A x$` | pass | `tex-transpose` |
| I | a transpose inside a superscript | `A^{-\top}` | `$A^{-T}$` | pass | `tex-transpose-composite` |
| I | two single bars for a double bar | `\lVert x\rVert` | `$\|\|x\|\|$` | pass | `tex-norm-bars` |
| I | a double bracket in two spellings | `W\llbracket z\rrbracket` | `$W[[z]]$` | pass | `tex-double-bracket` |
| I | an explicitly sized angle fence | `\langle x\rangle` | `$\left<x\right>$` | pass | `tex-angle-fence` |
| I | a big operator with `<sub>` and `<sup>` scripts | `\sum_{i=1}^{n} a_i` | `<p>∑<sub>i=1</sub><sup>n</sup> a<sub>i</sub></p>` | pass | `tex-big-operator-html` |
| I | a Unicode angle fence for `\langle` | `\langle u, v \rangle` | `<p>⟨u, v⟩</p>` | pass | `tex-unicode-fence` |
| I | a Unicode double-struck letter | `\mathbb{R}` | `$ℝ$` | pass | `tex-letterlike` |
| I | a Unicode bold letter | `\mathbf{x}+1` | `$𝐱+1$` | pass | `tex-math-bold` |
| I | Unicode and LaTeX primes | `x''` | `$x″$` | pass | `tex-primes` |
| I | a braced primed symbol for an unbraced one before an exponent | `{p'}^2` | `$p'^2$` | pass | `tex-prime-script` |
| I | primes with a subscript, braced or not | `{p''}_n` | `$p''_n$` | pass | `tex-prime-script-sub` |
| I | `\prime` inside the exponent for a prime | `{p'}^2` | `$p^{\prime 2}$` | pass | `tex-prime-command` |
| I | `\substack` for `\atop` in an index | `a_{{k \atop 1}\cdot{k \atop 2}}` | `$a_{\substack{k\\1}\cdot\substack{k\\2}}$` | pass | `tex-stack` |
| I | `\underset` for `\atop` | `{k \atop 1}` | `$\underset{1}{k}$` | pass | `tex-stack-underset` |
| I | `\surd` before a group for `\sqrt` | `\sqrt{x+1}` | `$\surd{x+1}$` | pass | `tex-surd` |
| I | `\overset{\circ}` for `\mathring` | `\mathring{A}` | `$\overset{\circ}{A}$` | pass | `tex-ring` |
| I | a spacing insert in an array's column spec | `a=b` | `\begin{array}{r@{\qquad}l}a&=b\end{array}` | pass | `tex-array-insert` |
| I | an equation that is a statement of a larger display | `2y=3` | `$$x=1 \quad 2y=3$$` | pass | `tex-display-piece` |
| I | an equation that is two consecutive statements of a larger display | `2y=3 \quad 3z=5` | `$$x=1 \quad 2y=3 \quad 3z=5$$` | pass | `tex-display-run` |
| I | an equation that is a row of an aligned display | `2y=3` | `$$\begin{aligned}x&=1\\2y&=3\end{aligned}$$` | pass | `tex-display-row` |
| I | a raw percent sign in one-line math | `5\%+3` | `$5%+3$` | pass | `tex-percent` |
| I | a rho variant | `x=\rho` | `$x=\varrho$` | pass | `tex-greek-variant` |
| I | two integrals for a double integral | `\iint f` | `$\int\!\int f$` | pass | `tex-multiple-integrals` |
| I | display rows without an environment | `\begin{aligned}a&=b\\c&=d\end{aligned}` | `$$a=b\\c=d$$` | pass | `tex-top-level-rows` |
| I | an empty script | `x` | `$x^{}$` | pass | `tex-empty-script` |
| I | mathds for blackboard font | `\mathbb{R}` | `$\mathds{R}$` | pass | `tex-mathds` |
| I | mbox for text | `\text{hi}` | `$\mbox{hi}$` | pass | `tex-mbox` |
| I | a bar or overline on one symbol | `\bar{x}` | `$\overline{x}$` | pass | `tex-bar` |
| I | a short or long arrow on one letter | `\vec{x}` | `$\overrightarrow{x}$` | pass | `tex-vector` |
| I | a longer arrow | `a\to b` | `$a\longrightarrow b$` | pass | `tex-long-arrow` |
| I | a big union with a limit | `\cup_i A_i` | `$\bigcup_i A_i$` | pass | `tex-big-union` |
| I | a summation sign with an explicit lower limit | `\Sigma_{i=1}^n x_i` | `$\sum_{i=1}^n x_i$` | pass | `tex-sum` |
| I | a triangle variant | `a\lhd b` | `$a\triangleleft b$` | pass | `tex-triangle` |
| I | a subset variant | `A⊆B` | `$A⫅B$` | pass | `tex-subset` |
| I | a function name without its backslash | `\sin x` | `$sin x$` | pass | `tex-function` |
| I | `\dfrac` for `\frac` | `\frac{a}{b}` | `$\dfrac{a}{b}$` | pass | `tex-dfrac` |
| I | limits placement | `\sum_{i=1}^{n} x_i` | `$\sum\limits_{i=1}^n x_{i}$` | pass | `tex-limits` |
| I | a synonym for a relation | `\leq` | `$\le$` | pass | `tex-synonym` |
| I | a synonym for an arrow | `\to` | `$\rightarrow$` | pass | `tex-arrow` |
| I | `\varepsilon` for `\epsilon` | `\epsilon` | `$\varepsilon$` | pass | `tex-variant` |
| I | `\widehat` for `\hat` | `\hat{x}` | `$\widehat{x}$` | pass | `tex-hat` |
| I | a minus sign for a hyphen | `a-b` | `$a−b$` | pass | `tex-minus` |
| I | `\left( \right)` for `( )` | `\left(a\right)` | `$(a)$` | pass | `tex-left-right` |
| I | a full stop after the equation | `x+1=0` | `$x + 1 = 0.$` | pass | `tex-full-stop` |
| I | one equation over two blocks | `x+1=0 y=2` | `<p>$x+1=0$</p><p>$y=2$</p>` | pass | `tex-join-blocks` |
| I | a break between displays for `\\` | `a=1 \\ b=2` | `<p>$$a=1$$</p><p>$$b=2$$</p>` | pass | `tex-display-break` |
| I | a middle dot inside `\text{}` | `c=1\,\text{kJ/(kg·K)}` | `$c=1\,\text{kJ/(kg·K)}$` | pass | `tex-text-middot` |
| I | plain text for a plain equation | `\alpha=0.05` | `α = 0.05` | pass | `tex-plain-text` |
| I | a fraction written with a slash | `\frac{a}{b}` | `$a/b$` | pass | `tex-fraction-text` |
| I | a slash fraction with its parentheses | `\frac{a+b}{c}` | `$(a+b)/c$` | pass | `tex-fraction-parenthesized` |
| I | a vulgar-fraction glyph for a typeset fraction | `\frac{1}{2}` | `$½$` | pass | `tex-fraction-glyph` |
| I | a glyph inside an equation | `x=\frac{1}{2}y` | `$x=½y$` | pass | `tex-fraction-glyph-in` |
| I | a glyph on a line of its own, outside `$` | `\dfrac{1}{2}` | `<p>½</p>` | pass | `tex-fraction-glyph-bare` |
| I | a case fraction in glyphs (a raised numerator, a lowered denominator) is the fraction | `\frac{1}{4}` | `<p>¹/₄</p>` | pass | `tex-fraction-case-glyph` |
| I | a case fraction in `<sup>` and `<sub>` | `\frac{1}{4}` | `<p><sup>1</sup>/<sub>4</sub></p>` | pass | `tex-fraction-case-sup` |
| P | a case fraction of another denominator | `\frac{1}{4}` | `<p>¹/₂₄</p>` | fail | `tex-fraction-case-other` |
| I | a typed caret with a signed exponent is the signed exponent, as `m⁻¹` is | `x^{-1}` | `<p>x^-1</p>` | pass | `tex-exponent-caret-signed` |
| P | and another exponent is another | `x^{-1}` | `<p>x^-2</p>` | fail | `tex-exponent-caret-signed-other` |
| P | inside `$` the delimiters keep TeX's reading: `x^-1` is `x^{-}1` | `x^{-1}` | `<p>$x^-1$</p>` | fail | `tex-exponent-caret-signed-math` |
| I | a fraction written as plain text, in its slash form | `\frac{1}{2}` | `<p>1/2</p>` | pass | `tex-fraction-plain` |
| I | a plain-text fraction with parentheses on its sum | `\frac{a+b}{c}` | `<p>(a+b)/c</p>` | pass | `tex-fraction-plain-parenthesized` |
| I | U+2044 is the `/` of a fraction, as the text fold reads it | `\frac12` | `<p>1⁄2</p>` | pass | `tex-fraction-slash-char` |
| I | U+2044 inside math | `\frac12` | `<p>$1⁄2$</p>` | pass | `tex-fraction-slash-char-math` |
| I | a test that ends in a percent sign is not asked for another edge | `x=1\%` | `$x=1\%$` | pass | `tex-percent-gold` |
| I | a raw percent whose escaped form does not render is a TeX comment: the fallback reading | `x=1` | `$x=1 % \frac{$` | pass | `tex-percent-comment` |
| I | a stacked fraction for a slash form | `(a+b)/c` | `$\frac{a+b}{c}$` | pass | `tex-fraction-stacked` |
| I | a root sign in plain text | `\sqrt{x}` | `<p>√x</p>` | pass | `tex-unicode-root` |
| I | a summation sign with Unicode scripts in plain text | `\sum_{i=1}^n x_i` | `<p>∑ᵢ₌₁ⁿ xᵢ</p>` | pass | `tex-unicode-sum` |
| I | a `<sup>` for an exponent | `x^2` | `<p>x<sup>2</sup></p>` | pass | `tex-plain-sup` |
| I | a `<sub>` for an index | `\mathrm{H_2O}` | `<p>H<sub>2</sub>O</p>` | pass | `tex-plain-sub` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:latex-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | letters beside the match | `xy` | `$wxy$` | pass | `tex-letter-beside` |
| B | text before it in the same span | `x+1=0` | `$y: x+1=0$` | pass | `tex-prefix` |
| B | an unknown command | `x+y` | `$x+\foo y$` | pass | `tex-unknown-macro` |
| B | four unknown commands | `x+y` | `$x+y\fooa\foob\fooc\food$` | pass | `tex-unknown-four` |
| B | a raised dot for a decimal point | `2.5` | `$2\cdot 5$` | pass | `tex-dot` |
| B | adjacent absolute-value bars for a double bar | `\|a\|\|b\|` | `$\|a\\|b\|$` | pass | `tex-adjacent-bars` |
| B | digits just after the span | `x^2` | `$x^2$.5` | pass | `tex-outside-span` |
| B | a bare line read as LaTeX | `x^2` | `<p>x^23</p>` | pass | `tex-bare-line` |
| B | an equation split over two cells | `x=1` | `<table><tr><td>$x</td><td>=1$</td></tr></table>` | pass | `tex-split-cells` |
| B | a term struck out with `\cancel` still counts | `a=b` | `$\cancel{a}=b$` | pass | `tex-cancel` |
| B | a term struck out with `\bcancel` still counts | `a=b` | `$\bcancel{a}=b$` | pass | `tex-bcancel` |
| B | a term struck out with `\xcancel` still counts | `a=b` | `$\xcancel{a}=b$` | pass | `tex-xcancel` |
| I | a struck run inside the span is optional, as in prose (`<del>`) | `\frac{a}{c}=1` | `<p>$\frac{a}{c}<del>b</del>=1$</p>` | pass | `tex-struck-del-inside` |
| I | a `\sout` term with its operator is optional | `a+c` | `<p>$a+\sout{b}+c$</p>` | pass | `tex-struck-sout-term` |
| I | a `<del>` term with its operator is optional | `a+c` | `<p>$a+<del>b</del>+c$</p>` | pass | `tex-struck-del-term` |
| I | the page as printed holds the struck term too | `a+b+c` | `<p>$a+\sout{b}+c$</p>` | pass | `tex-struck-sout-both` |
| P | a struck term does not stand for another symbol | `a+x` | `<p>$a+\sout{b}+c$</p>` | fail | `tex-struck-other-term` |
| B | a term struck through with `\sout` still counts | `a=b` | `$\sout{a}=b$` | pass | `tex-sout` |
<!-- /cases -->

What it penalizes:

<!-- cases:latex-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a term added after the equation: the match ends at the expression's edge | `a=b` | `$a=b+c$` | fail | `tex-added-plus` |
| P | a term subtracted after it | `a=b` | `$a=b-c$` | fail | `tex-added-minus` |
| P | a divisor after it | `a=b` | `$a=b/c$` | fail | `tex-added-quotient` |
| P | a factor after it | `a=b` | `$a=b\cdot c$` | fail | `tex-added-product` |
| P | a term and a sign before the equation: the match starts at the expression's edge | `a=b` | `$x+a=b$` | fail | `tex-prefix-plus` |
| P | a minus after an operand is the subtraction, not the sign of the gold's `-a` | `-a=b` | `$x-a=b$` | fail | `tex-prefix-minus-binary` |
| P | a factor and a product sign before the equation | `a=b` | `$x\cdot a=b$` | fail | `tex-prefix-product` |
| P | case counts in an equation: the same `x^2` as a text arg would pass `X^2` | `x^2` | `$X^2$` | fail | `tex-case-counts` |
| P | letter case | `x^2` | `$X^2$` | fail: `equation not found (4 symbols; the output's math has 4)` | `tex-case` |
| P | math nested more than 64 groups deep is not read | `x` | `$\frac{1}{\frac{1}{…x…}}$`, 65 levels | fail | `tex-too-deep` |
| P | a span of five million characters is cut off by the time or memory limit and not read | `x` | `$x+x+…$`, 5 million characters | fail | `tex-too-big` |
| P | another fraction's glyph | `\frac{1}{2}` | `$⅓$` | fail | `tex-fraction-glyph-other` |
| P | a plain-text slash without the parentheses is another fraction | `\frac{a+b}{c}` | `<p>a+b/c</p>` | fail | `tex-fraction-plain-unparenthesized` |
| P | a fraction is a whole expression: `11/2` does not hold `\frac12` | `\frac12` | `<p>11/2</p>` | fail | `tex-fraction-edge-left` |
| P | a fraction is a whole expression: `1/23` does not hold `\frac12` | `\frac12` | `<p>1/23</p>` | fail | `tex-fraction-edge-right` |
| P | a fraction is a whole expression: `1/2/2020` does not hold `\frac12` | `\frac12` | `<p>1/2/2020</p>` | fail | `tex-fraction-edge-date` |
| P | a fraction is a whole expression: `21/2` does not hold `\frac12` | `\frac12` | `<p>21/2</p>` | fail | `tex-fraction-edge-tens` |
| P | a percent sign after the equation continues it: it changes the value | `x=1` | `$x=1\%$` | fail | `tex-percent-after` |
| P | the same, for a fraction written stacked | `x=\frac12` | `$x=\frac12\%$` | fail | `tex-percent-after-frac` |
| P | the same, written as plain text | `x=\frac12` | `<p>x=1/2%</p>` | fail | `tex-percent-after-plain` |
| P | a per mille sign continues it too | `x=1` | `$x=1‰$` | fail | `tex-permille-after` |
| I | a gold's own raw percent has the comment as its fallback reading: `x=1% \text{.}` passes `$x=1$` | `x=1% \text{.}` | `$x=1$` | pass | `tex-percent-gold-comment` |
| I | and its printed reading: the same gold passes `$x=1\%\text{.}$` | `x=1% \text{.}` | `$x=1\%\text{.}$` | pass | `tex-percent-gold-printed` |
| I | a full stop before a text group ends a sentence: the word after it is no factor | `x=0` | `$$x = 0. \text{ In conclusion}$$` | pass | `tex-stop-before-text` (M631) |
| I | the full stop that ends a text word (`d. i.`) is no multiplication dot before the equation | `N(1+\Omega)\equiv 1` | `$\text{d. i.}\quad N(1+\Omega) \equiv 1$` | pass | `tex-stop-after-text-word` (M631) |
| P | a point between single letters stays a product (a.x is not x) | `x=1` | `$a.x=1$` | fail | `tex-stop-between-letters-kept` (M631) |
| I | a point set off by thin spaces before a number is the gold's multiplication dot, not a sentence's stop | `\frac{m}{1 \cdot 2} z` | `$\frac{m}{1 \, . \, 2} z$` | pass | `tex-stop-spaced-dot-gold-cdot` (M631) |
| I | a prime after a braced subscripted base is the prime of `L_i'` | `L_i'` | `${L_i}'$` | pass | `tex-prime-braced-base` |
| I | and the other way: the gold's braced base, the page's bare one | `{L_i}'` | `$L_i'$` | pass | `tex-prime-braced-gold` |
| P | another subscript or another prime count is another symbol | `L_i'` | `${L_j}''$` | fail | `tex-prime-braced-other` |
| P | a raw percent in math is a printed sign when the escaped form renders, not a comment | `x=1` | `$x=1%$` | fail | `tex-percent-raw` |
| P | a different exponent | `x^2` | `$x^3$` | fail | `tex-symbol` |
| P | another number of primes before an exponent | `{p'}^2` | `$p''^2$` | fail | `tex-prime-count` |
| P | a nested exponent for a joined one | `{p^a}^b` | `$p^{ab}$` | fail | `tex-nested-exponent` |
| P | another row under a stack | `\underset{2}{k}` | `${k \atop 1}$` | fail | `tex-stack-underset-rows` |
| P | a flat index for an underset | `\underset{1}{k}` | `$k_1$` | fail | `tex-stack-underset-flat` |
| P | two statements of a display with one between them left out | `x=1 \quad q=7` | `$$x=1 \quad 2y=3 \quad q=7$$` | fail | `tex-display-gap` |
| P | a cell of a matrix | `x=1` | `$$\begin{pmatrix}x=1&2y\\3&4\end{pmatrix}$$` | fail | `tex-display-matrix-cell` |
| P | `\surd` before a longer run | `\sqrt{2x}` | `$\surd 2x$` | fail | `tex-surd-run` |
| P | a ring over a pair for a ring over one letter | `\overset{\circ}{AB}` | `$\mathring{A}B$` | fail | `tex-ring-product` |
| P | a flat index for a stacked one | `a_{{k \atop 1}\cdot{k \atop 2}}` | `$a_{k_1\cdot k_2}$` | fail | `tex-stack-flat` |
| P | another limit on a big operator written in HTML | `\int_\Omega f dx` | `<p>∫<sub>Γ</sub> f dx</p>` | fail | `tex-big-operator-limit` |
| P | another big operator written in HTML | `\sum_{i=1}^{n} a_i` | `<p>∏<sub>i=1</sub><sup>n</sup> a<sub>i</sub></p>` | fail | `tex-big-operator-other` |
| P | parentheses for an angle fence | `\langle u, v \rangle` | `<p>(u, v)</p>` | fail | `tex-unicode-fence-parens` |
| P | a single bracket for a double bracket | `[[z,w]]` | `$[z,w]$` | fail | `tex-single-bracket` |
| P | blackboard, script or fraktur dropped | `\mathbb{R}` | `$R$` | fail | `tex-blackboard` |
| P | a top symbol outside a superscript for T | `\top \land p` | `$T \land p$` | fail | `tex-top-logic` |
| P | a blackboard T for a transpose | `A^T` | `$A^{\mathbb T}$` | fail | `tex-transpose-font` |
| P | a big union without a limit | `A\cup B` | `$A\bigcup B$` | fail | `tex-binary-union` |
| P | a summation sign for indexed sigma | `\Sigma_{xy}` | `$\sum_{xy}$` | fail | `tex-sigma-variable` |
| P | a bullet operator for a middle dot | `a\cdot b` | `$a\bullet b$` | fail | `tex-bullet-operator` |
| P | a bar on one symbol for an overline on two | `\bar{x}` | `$\overline{xy}$` | fail | `tex-long-bar` |
| P | a vector arrow over two symbols | `\vec{xy}` | `$\overrightarrow{xy}$` | fail | `tex-long-vector` |
| P | angle brackets for inequality signs | `\langle x,y\rangle` | `$<x,y>$` | fail | `tex-angle-relation` |
| P | script ell for Latin l | `ℓ` | `$l$` | fail | `tex-ell` |
| P | `\cdot` for `\times` | `a\times b` | `$a\cdot b$` | fail | `tex-times` |
| P | `\epsilon` for `\in` | `x\in A` | `$x \epsilon A$` | fail | `tex-epsilon-in` |
| P | an extra term | `E=mc` | `$E=mc^2$` | fail | `tex-term` |
| P | a sign before it | `x+1=0` | `$-x+1=0$` | fail | `tex-sign` |
| P | a digit continues a number | `x=1` | `$x=10$` | fail | `tex-number` |
| P | a digit continues the decimals | `1.5` | `$1.55$` | fail | `tex-decimals` |
| P | prose between two spans | `a+b` | `$a$ plus $b$` | fail | `tex-prose` |
| P | a slash fraction missing the parentheses | `\frac{a+b}{c}` | `$a+b/c$` | fail | `tex-fraction-unparenthesized` |
| P | a slash fraction with a wrong numerator | `\frac{a}{b}` | `$c/b$` | fail | `tex-fraction-numerator` |
| P | a decimal comma | `2.5` | `$2{,}5$` | fail | `tex-decimal-comma` |
| P | an en dash for a minus | `a-b` | `$a–b$` | fail | `tex-en-dash` |
| P | five unknown commands | `x+y` | `$x+y\fooa\foob\fooc\food\fooe$` | fail | `tex-unknown-five` |
| P | no math and not plain | `\alpha` | `alpha` | fail: `no math in the output` | `tex-no-math` |
| P | one symbol as text | `\Sigma` | `Σ` | fail | `tex-one-symbol` |
| P | plain text slightly off | `\alpha=0.05` | `α = 0.050` | fail: `no math in the output` | `tex-plain-near` |
| P | the same text inside prose | `x^2` | `so x^23 grows` | fail | `tex-bare-prose` |
| P | two displays joined by prose | `a=1 \\ b=2` | `$$a=1$$ and $$b=2$$` | fail | `tex-displays-prose` |
<!-- /cases -->

The astronomical body signs match as printed, in plain text and in maths: ☉/⊙ (sun) and ♁/🜨/⊕ (earth),
because LaTeX has no such signs and writes `\odot` and `\oplus`. ⊙ and ○ stay distinct.

## Blind spots

- **Letters around the match are free** (case tex-letter-beside), and so is a prefix in the same span (case
  tex-prefix), unless it is an operand and an arithmetic operator that continue the equation's first term (`x+a=b`: cases
  tex-prefix-plus, tex-prefix-minus-binary, tex-prefix-product).
- **A struck-out term still counts, by design**: `\cancel`, `\bcancel`, `\xcancel` and `\sout` are not read as a deletion, so
  `a=b` is found in `$\cancel{a}=b$` (cases tex-cancel, tex-bcancel, tex-xcancel, tex-sout). By design: struck math is optional,
  as struck text is (reader.md).
- **Unknown commands are dropped**, so an invented command costs nothing (case tex-unknown-macro).
- **A raised dot and a decimal point are one symbol**: `2.5` is found in `$2\cdot 5$` (case tex-dot).
- **Adjacent bars are a double bar** even between absolute values: `|a||b|` is found in `$|a\|b|`
  (case tex-adjacent-bars).
- **Text after a closing dollar is outside the span**: `x^2` is found in `$x^2$.5` (case tex-outside-span).
- **A bare line is read as LaTeX, a line with prose is not.** `x^2` is found in a line `x^23` but not in
  `so x^23 grows` (cases tex-bare-line, tex-bare-prose).
- **The plain-text fallback can join cells**: `x=1` is found in `$x` and `=1$` written in two cells (case
  tex-split-cells).
- **Case counts here and not in text tests.** The same `x^2` written as a text arg would pass `X^2` (case tex-case-counts).

## Why it fails

The why reads `equation not found (N symbols; the output's math has M)`, or `no math in the output`. After the
plain-text fallback misses, the why is still the KaTeX one, so `no math in the output` can appear on a page whose
text holds the equation slightly wrong (case tex-plain-near).

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:latex -->
| reason | rule | cases |
|---|---|---|
| `equation not found ({n} symbols; the output's math has {n})` | [How it reads](#how-it-reads) | `tex-exponent-caret-signed-other`, `tex-exponent-caret-signed-math`, `tex-struck-other-term`, `tex-added-plus`, `tex-added-minus` (+49 more) |
| `no math in the output` | [How it reads](#how-it-reads) | `tex-fraction-case-other`, `tex-too-deep`, `tex-too-big`, `tex-fraction-plain-unparenthesized`, `tex-fraction-edge-left` (+10 more) |
<!-- /why -->

## See also

[present-text.md](present-text.md), [internals.md](../contributors/internals.md#the-dollar-reader).
