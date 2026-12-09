"""Text-claim test families: content found in the output (`present`, `absent`) and `order`."""
from __future__ import annotations

import html as html_lib
import os
import re
from collections.abc import Iterable
from typing import NamedTuple

from omni_parse_bench.reading import normalize, views

Box = views.Box
Mark = tuple[bool, str]                            # passed, and why not


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


class Text(NamedTuple):
    text: str
    max_diffs: int      # edits allowed, read on the chain at Words (at Cased with exact_case)
    place: tuple[Box, ...] = ()     # where it is printed: a box per line, page fractions; () when not pinned
    exact_case: bool = False    # compare with case kept (the chain's Cased point); a `present` content only


class Number(NamedTuple):
    number: str         # as printed, e.g. "1,240.00" or "-4.8%"


class Latex(NamedTuple):
    latex: str          # the equation, as LaTeX


# A piece of content a test compares; its kind says how (`found`).
Arg = Text | Number | Latex


def found(a: Arg, v: views.Html, bare: bool = False) -> Mark:
    """Whether one piece of content is in the output, compared as its kind says, never by its test type: a
    `Text` within its `max_diffs` edits on the chain at Words (`_chain_found`); a `Number` as a text claim
    with no budget; and `Latex` by what it renders, or by its plain text when plain text writes it without
    loss (`_latex_found`).

        present(Present(Text("Total due", max_diffs=1)), views.html("<p>Total due: 40</p>"))
        # -> (True, "")"""
    if isinstance(a, Number):
        # a number claim is a text claim with no budget (row R17)
        return _chain_found(Text(a.number, 0), v, number=True, bare=bare)
    if isinstance(a, Latex): return _latex_found(a.latex, v)
    return _chain_found(a, v, bare=bare)


_BLANK_GROUP = re.compile(r"\d[\u00a0\u202f\u2009]\d")


def claim_rules(text: str, number: bool = False) -> frozenset[str]:
    """The chain rules for a claim: a Number claim, or a text whose gold groups digits with a no-break or thin
    space, keeps `group_seam` (the seam of two cells is no group's blank, `1`|`000`); a text whose digits an
    ASCII space separates does not (O3: an ASCII space never groups; R2 item 6: nothing binds across cells),
    so `123 456` is found in `<td>123</td><td>456</td>` as `12 34` is."""
    from omni_parse_bench import chain
    on = chain.rules_now()
    return on if number or _BLANK_GROUP.search(text) else on - {"group_seam"}


def _blame(gold, out, point: str, k: int, rules=None) -> str:
    """The `[rule]` code of a chain failure. Finding it re-runs the match once per rule in force, so it is
    computed only when asked for (`OPB_EXPLAIN=1`: the review and explain tools, the test suite); a grade run
    says `[chain]`."""
    from omni_parse_bench import chain
    if os.environ.get("OPB_EXPLAIN") != "1":
        return "chain"
    return ",".join(chain.blame(gold, out, point, k, rules=rules)) or "chain"


def _chain_found(a: Text, v: views.Html, number: bool = False, bare: bool = False) -> Mark:
    """A text claim on the normalizer chain (`chain.py`): Words, or Cased with `exact_case`. A failure
    names the rules whose removal alone would have passed it, as `[word_edges]`, else `[chain]`."""
    from omni_parse_bench import chain
    point = chain.CASED if a.exact_case else chain.WORDS
    with chain.slash_bounds(a.text):
        gold, out = chain.tokens_of_gold(a.text), chain.tokens_of_output(v.html)
    if bare:
        out = chain.unstruck(out) or out
    rules = claim_rules(a.text, number)
    if chain.match(gold, out, point, a.max_diffs, rules=rules):
        return True, ""
    code = _blame(gold, out, point, a.max_diffs, rules)
    return False, f"[{code}] {a.text[:60]!r} not found within {a.max_diffs} edits at {point}"


class Present(NamedTuple):
    content: Arg
    # `{"blank_after": true}`: the content is a form field's label, and nothing follows it (`blank_after`)
    blank_after: bool = False
    printed: Text | None = None     # the field's printed placeholder (`__/__/____`), allowed once
    stops: tuple[Text, ...] = ()    # every other field label on the page: where a field's region ends
    # `{"absent": true}`: the content is a reading the page does not print, and is not found (`absent`)
    absent: bool = False


# Note: the loader refuses an absent text (a present test with `{"absent": true}`) shorter than this, so
# that a test names a specific reading (a name with its initial, a whole line). It is a floor, not a
# certificate: an absent test is authored only where the reading is not found in any reading of the page
# (`absent_collisions`).
ABSENT_MIN_CHARS = 20


# Note: an absent text's edit budget is at most this share of its folded length, so that the budget catches a
# near copy without reaching the page's own text; the loader refuses a larger one.
ABSENT_MAX_DIFFS_SHARE = 0.25


# An image in html or markdown: an absent test does not read its description.
_IMAGE = re.compile(rf"<img\b{views._ATTRS}>|{views._MD_IMAGE.pattern}", re.I)


def absent(t: Present, v: views.Html) -> Mark:
    """A present test with `{"absent": true}`: the content, a reading the page does not print, is not in the
    visible output. The test fails exactly where the same test without the setting passes (`found`) on the
    output with its images left out, wherever the output writes it (a duplicate, a table, markdown), within
    its `max_diffs` edits. An image description is not read: a figure's alt may say what it likes. See
    docs/scoring/present-absent.md."""
    # absent is the negation of present: the page is read as `present` reads it, struck text included
    ok, _ = found(t.content, _visible(v))
    return _mark(not ok, f"{t.content.text[:60]!r} found, a reading the page does not print")


def _visible(v: views.Html) -> views.Html:
    """The output without its images, so that no view of it holds an image description."""
    return views.html(_IMAGE.sub(" ", v.html)) if _IMAGE.search(v.html) else v


def absent_collisions(readings: Iterable[str], content: Text) -> list[int]:
    """Which readings of a page hold `content` as a present test with `{"absent": true}` finds it: the
    indexes of those in which `found` finds it, each reading a plain text of the page's visible text (a line
    per line or block) in one order and flow a system may write it. An absent test is authored only where
    this is empty for every reading the page admits (docs/scoring/present-absent.md, Building an absent
    test)."""
    pages = ("".join(f"<p>{html_lib.escape(line)}</p>" for line in r.split("\n")) for r in readings)
    return [i for i, page in enumerate(pages) if found(content, views.html(page))[0]]


class Order(NamedTuple):
    before: str
    after: str
    max_diffs: int                  # the budget of `before`, and of `after` unless `after_diffs` is given
    after_diffs: int | None = None  # the budget of `after`, when it differs

    @property
    def budgets(self) -> tuple[int, int]:
        return self.max_diffs, self.max_diffs if self.after_diffs is None else self.after_diffs


def order(t: Order, v: views.Html) -> Mark:
    """`before` comes before `after`: each is a claim on the chain at Words within its own budget, and some
    copy of `before` ends before some copy of `after` begins (`_chain_order`)."""
    return _chain_order(t, v)


def _chain_order(t: Order, v: views.Html) -> Mark:
    """`before` and `after` are two claims on the chain at Words, each within the test's budget, and some copy
    of `before` ends before some copy of `after` begins (exists over copies, decision 2). A pass that needs a
    copy other than the first of either is marked `[copy]`; a failure names the claim that is missing, or the
    rules whose removal alone would have found it, as `present` does."""
    from omni_parse_bench import chain
    out = chain.tokens_of_output(v.html)
    gold = [chain.tokens_of_gold(x) for x in (t.before, t.after)]
    rules = [claim_rules(x) for x in (t.before, t.after)]
    wins = [
        chain.windows(g, out, chain.WORDS, d, rules=r) for g, d, r in zip(gold, t.budgets, rules, strict=True)
    ]
    for name, w, g, x, d in zip(("before", "after"), wins, gold, (t.before, t.after), t.budgets, strict=True):
        if not w:
            code = _blame(g, out, chain.WORDS, d, rules[0 if name == "before" else 1])
            return False, f"[{code}] {name!r} text {x[:40]!r} not found within {d} edits"
    pairs = [(b, a) for b in wins[0] for a in wins[1] if chain.before(b, a)]
    if not pairs:
        return False, f"[order] {t.before[:34]!r} does not appear before {t.after[:34]!r}"
    first = (min(wins[0], key=lambda w: w.first), min(wins[1], key=lambda w: w.first))
    if chain.before(first[0], first[1]):
        return True, ""
    return True, "[copy] ordered by a copy other than the first"


def _latex_found(latex: str, v: views.Html) -> Mark:
    """The equation is in the output's math, compared by what KaTeX renders (`equations`); or, for an
    equation plain text writes without loss (`plain`), its text reading is in the output's text, as a
    text test would find it."""
    from omni_parse_bench.math import equations

    ok, why = equations.appears(latex, v.html)
    # Note: "3σ" and "α = 0.05" are faithful transcriptions of $3\sigma$ and $\alpha = 0.05$, as a text
    # test already accepts $3\sigma$ for "3σ"; a fraction or a root written as text loses its structure.
    if ok or not plain(latex): return ok, why
    return (True, "") if equations.in_text(latex, v.html) else (False, why)


# LaTeX commands whose rendering plain text writes exactly: letters, operators, relations, spacing.
_PLAIN_COMMANDS = frozenset("""
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi
    rho varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma
    Upsilon Phi Psi Omega
    pm mp times cdot div ast star circ bullet le leq ge geq neq ne approx sim simeq equiv propto ll gg
    in notin subset subseteq supset supseteq cup cap infty partial nabla prime degree ldots cdots dots
    to rightarrow leftarrow leftrightarrow Rightarrow Leftarrow mid
    left right big Big bigl bigr Bigl Bigr quad qquad mathrm text textrm operatorname
    int iint iiint oint sum prod bigcup bigcap bigoplus bigotimes bigodot bigvee bigwedge bigsqcup
    langle rangle lfloor rfloor lceil rceil vert lvert rvert Vert lVert rVert
""".split())


_COMMAND = re.compile(r"\\([A-Za-z]+)")


# A command-free script or symbol: what makes a span mathematics rather than a plain word or number.
_MATH_MARK = re.compile(r"[\\^_=<>+±×·−]")


def plain(latex: str) -> bool:
    """Whether plain text writes the equation without loss: every command is a symbol (`_PLAIN_COMMANDS`),
    its scripts are single characters or braced plain text (its commands included), and it is more than a bare
    word or number."""
    # A transpose command inside a superscript has a faithful plain-text T spelling.
    def transpose(m: re.Match) -> str:
        return re.sub(r"\\(?:top|intercal)(?![A-Za-z])", "T", m.group())
    latex = re.sub(r"\^(?:\{[^{}]*\}|\\(?:top|intercal)(?![A-Za-z]))", transpose, latex)
    if any(c not in _PLAIN_COMMANDS for c in _COMMAND.findall(latex)): return False
    if re.search(r"[\^_]\{[^{}]*[{^_]", latex): return False
    # `\|` is read by the text reading as an escaped bar, which it drops; the length test is of the symbol.
    text = latex.replace("\\|", "\\Vert ")
    return bool(_MATH_MARK.search(latex)) and len(normalize.squeeze(f"${text}$")) >= 2
