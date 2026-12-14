"""Relations M288 (dots before a number are layout) and M289 (a mark written as raised TeX is the
raised mark)."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench import chain

NUMBERS = ["2 000", "12", "3.5", "1 250 000", "7"]
MARKS = [("†", "\\dagger"), ("‡", "\\ddagger"), ("§", "\\S"), ("¶", "\\P"), ("*", "\\ast")]


def found(gold: str, html: str, point: str) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)


@relation(
    HOLDS,
    domain="5 numbers (with and without a digit group) x a run of dots or an ellipsis before it (3 to 30 "
    "dots, `…`) and after it (1 to 30) x 3 points; a letter glued after the number",
)
@given(
    st.sampled_from(NUMBERS),
    st.integers(3, 30),
    st.sampled_from([".", "…"]),
    st.sampled_from(["Text", "Cased", "Words"]),
)
def test_dots_before_or_after_a_number_are_layout(number, n, dot, point):
    """A number found in the page stays found when a run of dots or ellipses is written right before it (as
    `...2 000`) or after it, however long the run (before it, from three dots on: `.2` is a
    decimal); the same number with a letter glued after it is still not found.
    [M288]
    Why it matters for a score: a form that prints `...2 000 ......` (a filled-in leader line) gives
    the amount; a
    run of three dots read as a leading decimal point (`.2`) hid it."""
    run, tail = dot * n, dot * (n - 2)
    for page in (
        f"<p>a {run}{number} {tail}</p>",
        f"<p>a {run}{number}</p>",
        f"<p>a<br>{run}{number}{tail}</p>",
    ):
        assert found(number, page, point), (number, run, page)
    assert not found(number, f"<p>a {run}{number}x</p>", point)


@relation(
    HOLDS,
    domain="4 footnote marks (†, ‡, §, ¶) x the TeX forms `$^{\\cmd}$`, `\\(^{\\cmd}\\)`, `$w^{\\cmd}$` and "
    "the glyph in them x 2 points x a different mark",
)
@given(
    st.sampled_from(MARKS[:4]),
    st.sampled_from(["word", "cancer", "Table"]),
    st.sampled_from(["Cased", "Words"]),
    st.integers(0, 3),
)
def test_a_mark_written_as_raised_tex_is_the_raised_mark(mark, word, point, how):
    """A gold `word<mark>` is found on a page that writes the mark as a raised TeX symbol
    (`$^{\\dagger}$`, `\\(^{\\S}\\)`,
    `$word^{\\P}$`, the glyph itself in the braces), as `word<sup><mark></sup>` is; another mark is
    not found. [M289]
    Why it matters for a score: OCR systems set a footnote mark as math; the page prints it raised,
    so the gold's
    plain mark is the same thing."""
    glyph, cmd = mark
    forms = [
        f"{word}$^{{{cmd}}}$",
        f"{word}\\(^{{{cmd}}}\\)",
        f"${word}^{{{glyph}}}$",
        f"{word}<sup>{glyph}</sup>",
    ]
    page = f"<p>x {forms[how]} y</p>"
    assert found(f"{word}{glyph}", page, point), page
    other = next(g for g, _ in MARKS[:4] if g != glyph)
    assert not found(f"{word}{other}", page, point), page
