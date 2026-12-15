"""Relations of the mixed number one and a half in every spelling (M961, M962): P22 (`\\frac{1}{2}`, `1/2` and
`½` are one fraction, in math and in text), chain.md ("A mixed number with a fraction glyph": `1½` reads as
`1 1/2`) and P4 (equivalent spellings get one verdict)."""

import pytest

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

SPELLINGS = [
    "1½",
    "1 1/2",
    "1$\\frac{1}{2}$",
    "$1\\frac{1}{2}$",
    "$1\\frac12$",
    "$1\\tfrac{1}{2}$",
    "$1\\dfrac{1}{2}$",
    "$1 \\frac{1}{2}$",
    "$1\\,\\frac{1}{2}$",
    "\\(1\\frac{1}{2}\\)",
]
OTHER_NUMBERS = ["11/2", "1 1/3", "2 1/2"]
CONTEXTS = {
    "bare": ("{}", "<p>{}</p>"),
    "unit in": ("{} in", "<p>{} in</p>"),
    "unit cm": ("{} cm", "<p>{} cm</p>"),
    "cell": ("{}", "<table><tr><td>{}</td></tr></table>"),
}


def found(gold: str, page: str) -> bool:
    return passes(text_claims.Present(text_claims.Text(gold, 0)), page)


@relation(
    HOLDS,
    domain="every ordered pair of 10 spellings of one and a half (glyph, spaced, glued and spaced math "
    "spans, `\\frac`, `\\frac12`, `\\tfrac`, `\\dfrac`, a thin space, `\\(...\\)`) x 4 contexts (bare, "
    "trailing ` in`, trailing ` cm`, a table cell)",
    pool=None,
)
@pytest.mark.parametrize("context", sorted(CONTEXTS))
def test_every_spelling_of_a_mixed_number_finds_every_other(context):
    """A mixed number is one value in every spelling: `1½`, `1 1/2`, `1$\\frac{1}{2}$` and every math span of
    one and a half (`$1\\frac{1}{2}$`, `$1\\frac12$`, `\\tfrac`, `\\dfrac`, a thin space, `\\(...\\)`) pass
    each other as gold and as page at Words with no edits, bare, before a unit, and in a table cell. [M961]
    Why it matters for a score: KaTeX writes `1\\frac{1}{2}` as `1` then a fraction, and a join with no blank
    read `11/2`, a different number (P22, P4)."""
    gold_form, page_form = CONTEXTS[context]
    failed = [
        (a, b) for a in SPELLINGS for b in SPELLINGS if not found(gold_form.format(a), page_form.format(b))
    ]
    assert not failed, failed


@relation(
    HOLDS,
    domain="every ordered pair of one of 10 spellings of one and a half and one of 3 other numbers (`11/2`, "
    "`1 1/3`, `2 1/2`), both directions, bare, before a unit and in a table cell",
    pool=None,
)
@pytest.mark.parametrize("context", sorted(CONTEXTS))
def test_no_spelling_of_a_mixed_number_finds_another_number(context):
    """No spelling of one and a half is found as, or finds, another number (`11/2`, `1 1/3`, `2 1/2`), in
    either direction. [M962]
    Why it matters for a score: the blank a mixed number's spellings share must not make it equal to the
    glued `11/2` or to another fraction."""
    gold_form, page_form = CONTEXTS[context]
    hits = [
        (a, b)
        for a in SPELLINGS
        for b in OTHER_NUMBERS
        if found(gold_form.format(a), page_form.format(b)) or found(gold_form.format(b), page_form.format(a))
    ]
    assert not hits, hits
