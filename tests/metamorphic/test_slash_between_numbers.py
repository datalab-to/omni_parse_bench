# ruff: noqa: E501
"""Relations of a slash between two numbers (M400, M401): it bounds both as a space would when one is a decimal, so a number is counted in
`0.23/0.14` as in `0.23 / 0.14`, and another number beside the slash is not it."""
from __future__ import annotations

import re

from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims

NUMBERS = st.sampled_from(["0.23", "0.14", "5", "10", "12,5", "3.75", "2023"])
LEAD = st.sampled_from(["", "x ", "Ratio: "])
TAIL = st.sampled_from(["", " y", ", end"])


def count(number: str, page: str) -> int:
    v = views.html(f"<p>{page}</p>")
    found = [k for k in range(10) if repeat.repeat(repeat.Repeat(text_claims.Number(number), k), v)[0]]
    assert len(found) == 1, (page, found)
    return found[0]


@relation(HOLDS, domain="7 numbers, 7 partners, 3 lead-ins, 3 tails, 1-3 pairs; the slash spaced or glued", pool=None)
@given(NUMBERS, NUMBERS, LEAD, TAIL, st.integers(1, 3))
def test_a_slash_between_two_numbers_never_changes_a_count(a, b, lead, tail, pairs):
    """A repeat test over a number counts as many copies on a page that writes `a/b` as on the page that writes `a / b`, and
    one number beside a slash counts as it does beside a space. [M400]
    Why it matters for a score: `0.23/0.14` holds a 0.23 and a 0.14, as `0.23 / 0.14` does."""
    assume(any(re.search(r"\d[.,]\d", x) and x != "2023" for x in (a, b)))
    spaced = lead + " and ".join(f"{a} / {b}" for _ in range(pairs)) + tail
    glued = lead + " and ".join(f"{a}/{b}" for _ in range(pairs)) + tail
    for n in {a, b}:
        want = pairs * ((a == n) + (b == n))
        assert count(n, spaced) == want, (n, spaced)
        assert count(n, glued) == want, (n, glued)
    assert count(a, f"{lead}{a}/x{tail}") == count(a, f"{lead}{a} / x{tail}") == 1
    assert count(b, f"{lead}x/{b}{tail}") == count(b, f"{lead}x / {b}{tail}") == 1


@relation(HOLDS, domain="7 numbers; the neighbour of the slash has a digit changed or added", pool=None)
@given(NUMBERS, NUMBERS, LEAD)
def test_another_number_beside_a_slash_is_not_counted(a, b, lead):  # noqa: ARG001
    """The same test does not count a number that is only part of another one beside the slash (`0.231/0.14`, `10/0.14` for
    a test over 0.23 or 1), glued or spaced. [M401]
    Why it matters for a score: the slash bounds a number, it does not shorten it."""
    longer = a + "7"
    for page in (f"{lead}{longer}/9999", f"{lead}{longer} / 9999", f"{lead}9999/{longer}", f"{lead}9999 / {longer}"):
        assert count(a, page) == 0, page
