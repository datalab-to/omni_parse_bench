"""Relations of `\\surd` (M412, M413) and of a ring over a letter (M414, M415): `\\surd` before one
symbol or one braced group is `\\sqrt`, and
`\\overset{\\circ}{A}` is `\\mathring{A}`; a longer run after `\\surd`, and a ring over some of a
product, are as written."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

# (the radicand as written after \surd, as the argument of \sqrt)
RADICANDS = [
    ("2", "2"),
    ("x", "x"),
    (r"\alpha", r"\alpha"),
    ("{x+1}", "x+1"),
    ("{2x}", "2x"),
    ("{a^2+b^2}", "a^2+b^2"),
    ("{n}", "n"),
]
# what stands around it: before, after (an operator, a relation, a closing fence or the end)
AROUND = [("", ""), ("x=", ""), ("", " + 1"), ("y=", r" \cdot z"), ("", " = 3"), (r"\left(", r"\right)")]


def want(tex: str):
    return text_claims.Present(text_claims.Latex(tex))


def page(tex: str) -> str:
    return f"<p>Then ${tex}$ holds.</p>"


@relation(
    HOLDS,
    domain="7 radicands (a digit, a letter, a Greek letter, 4 braced groups), 6 surroundings (alone, "
    "after a relation, before an operator or a relation, in a fence); the gold writes `\\sqrt` "
    "and the page `\\surd`, or the reverse",
    pool=None,
)
@given(st.sampled_from(RADICANDS), st.sampled_from(AROUND))
def test_surd_before_one_symbol_or_group_is_sqrt(radicand, around):
    r"""`\surd 2`, `\surd x` and `\surd{x+1}` read as `\sqrt{2}`, `\sqrt{x}` and `\sqrt{x+1}`, in
    either direction, with a relation, an operator or a fence beside them. [M412]
    Why it matters for a score: a surd sign over one symbol or a braced group draws the root; a
    page that writes it so has written the same equation."""
    surd, root = radicand
    before, after = around
    assert passes(want(f"{before}\\sqrt{{{root}}}{after}"), page(f"{before}\\surd {surd}{after}")), (
        surd,
        around,
    )
    assert passes(want(f"{before}\\surd {surd}{after}"), page(f"{before}\\sqrt{{{root}}}{after}")), (
        surd,
        around,
    )


# (the run after \surd, the same inside \sqrt, its first symbol, and the rest)
RUNS = [
    ("2x", "2x", "2", "x"),
    ("xy", "xy", "x", "y"),
    ("ab+1", "ab+1", "a", "b+1"),
    (r"2\alpha", r"2\alpha", "2", r"\alpha"),
    ("x^2", "x^2", "x", "^2"),
    ("2(x)", "2(x)", "2", "(x)"),
    ("x_i", "x_i", "x", "_i"),
]


@relation(
    HOLDS,
    domain="7 runs after `\\surd` (two symbols, a symbol with a script or a fence, a product); the gold "
    "writes `\\sqrt` over the whole run, or the page reads it with the `\\sqrt` over its first "
    "symbol",
    pool=None,
)
@given(st.sampled_from(RUNS))
def test_surd_before_a_longer_run_is_not_sqrt(run):
    r"""`\surd 2x` is not `\sqrt{2x}`, and `\surd x^2` is not `\sqrt{x^2}`: a surd followed by a
    longer run stays as written. [M413]
    Why it matters for a score: where the root ends is not said, so the page is not read as one
    that covers the whole run."""
    text, root, first, rest = run
    assert not passes(want(f"\\sqrt{{{root}}}"), page(f"\\surd {text}")), run
    assert not passes(want(f"\\surd {text}"), page(f"\\sqrt{{{root}}}")), run
    assert not passes(want(f"\\sqrt{{{first}}}{rest}"), page(f"\\surd {text}")), run
    assert not passes(want(f"\\surd {text}"), page(f"\\sqrt{{{first}}}{rest}")), run


LETTERS = ["A", "a", "U", r"\alpha", "x", "e"]
RINGS = [r"\mathring{%s}", r"\overset{\circ}{%s}", r"\overset{\circ}%s"]


@relation(
    HOLDS,
    domain="6 letters (Latin capital and small, Greek), 3 writings of the ring (`\\mathring`, "
    "`\\overset{\\circ}{}`, "
    "`\\overset{\\circ}` unbraced), for the gold and the page, with a following term or none",
    pool=None,
)
@given(
    st.sampled_from(LETTERS),
    st.sampled_from(range(3)),
    st.sampled_from(range(3)),
    st.sampled_from(["", "+B", "=0"]),
)
def test_overset_ring_is_mathring(letter, gold_kind, page_kind, tail):
    r"""`\mathring{A}`, `\overset{\circ}{A}` and `\overset{\circ}A` read as one ring over a letter,
    with a term after it or none. [M414]
    Why it matters for a score: the three draw the same ring; a page that spells it another way
    has written the same equation."""
    gold = RINGS[gold_kind].replace("%s", letter) + tail
    out = RINGS[page_kind].replace("%s", letter) + tail
    assert passes(want(gold), page(out)), (gold, out)


@relation(
    HOLDS,
    domain="6 letters, 3 writings; the page rings both letters of a pair where the gold rings the first, "
    "writes a degree sign, another letter, or another accent",
    pool=None,
)
@given(st.sampled_from(LETTERS), st.sampled_from(range(3)), st.sampled_from(range(3)))
def test_a_ring_over_more_or_another_accent_still_fails(letter, gold_kind, page_kind):
    r"""`\overset{\circ}{AB}` is not `\mathring{A}B`, and a ring is not a degree sign, another
    letter's ring, another accent or an `\overset` of something else. [M415]
    Why it matters for a score: the reading joins the spellings of one ring over one symbol, and
    nothing else."""
    gold = RINGS[gold_kind].replace("%s", letter)
    pair = RINGS[min(gold_kind, 1)].replace("%s", letter + "B")
    assert not passes(want(pair), page(RINGS[page_kind].replace("%s", letter) + "B")), pair
    for wrong in [
        f"{letter}^\\circ",
        RINGS[page_kind].replace("%s", "Z"),
        f"\\hat{{{letter}}}",
        f"\\overset{{a}}{{{letter}}}",
        f"\\overset{{\\bullet}}{{{letter}}}",
    ]:
        assert not passes(want(gold), page(wrong)), (gold, wrong)
