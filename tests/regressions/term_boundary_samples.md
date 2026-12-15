# The equation term-boundary rule

An equation of a `present` latex test is found at a term boundary, never as a factor of a longer product: `x=1` is not found in
`$2x=1$`, `$\sin x=1$`, `$\frac{1}{2}x=1$` or `$x=1y$`, and `a=b` is not found in `$a=b!$` (a number, a function, a fraction before the
match, a letter or a postfix factorial after it, all continue a term). The rule has follow-ups: a full stop after a bracket, `\text` and
`\quad` boundaries, array cells, equation-number labels, and the word spaces of text lines.

The rule is not part of the scorer yet: the six ledger entries `latex-product-*` and `latex-letter-beside` (tests/regressions/found_defects.yaml)
are strict expected failures that error the moment it lands.

## Cases the rule must get right

Tightenings (the page's equation continues a longer term, so the gold is not found): `\phi(k;v,\theta)` after `\partial_{k_2}`,
`K_{k\Delta t,..}` before `\lambda_{N+1}`, `R_{i,j}(m)` after `\sum_{(i,j)}`, `\lambda_1(k)` continuing a sum, `G_m` before `\times`,
`-\frac12 qu` after `u/r`, `a_{min}=..` continued by `- ..`, `|m_1+m_2|` before `+ \text{..}`, `\Upsilon` after a sum, `g^{ab}` after a delta,
`U^{\otimes k}` before `D_k[..]`, `d^{m-1}y` after a fraction, `\frac{\Delta r}{\Delta t}` after `c -`, `f^{-1}(..)`, `\Lambda(S_{n+p}-S_n)` after a limit.

Families that need their own handling, each with a case:
- prose beside an equation is not letters of it (`\text{ and }`, `\underline{\text{Claim:}}`, a gold ending in `{\rm and}`);
- an equation-number label (`(4)\qquad x_i`, `(3) \ H^i..`, `(\text{F1}) \ F:..`) is not a factor;
- a `.` spaced by `\,` is not a full stop, and a `)` closing a script is not a bracket before a `.`;
- a gold ending in a full stop matches a page `\cdot`;
- array cells: `a_{n-2}` in a row of a matrix is its own term;
- a line of two-letter words (`x^{-1} ~ t^{-2} to as (t^2 ln K)`) is not one TeX product;
- the space of a text line is not math spacing;
- a CJK character beside an equation is not a factor.
