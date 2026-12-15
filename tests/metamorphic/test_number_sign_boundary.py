"""M803: a sign stays part of the number whatever stands between it and the digits
(docs/scoring/present-number.md, "A number inside a quantity")."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from metamorphic.gate1 import number, para, present

SIGNS = ["-", "−", "+", "±"]
CURRENCIES = ["$", "\u20ac", "\u00a3", "\u00a5", "", "USD"]
NUMBERS = ["5", "5.5", "1,000", "0,25"]
FRAMES = [("", ""), ("x ", ""), ("", " y"), ("Total: ", ", end"), ("(", ")")]
PLACES = ["before", "after", "before spaced", "after spaced"]


def _page(lead: str, sign: str, cur: str, num: str, tail: str, place: str = "before", box: str = "p") -> str:
    """The sign always stands before the digits; the currency sign or code stands before the
    sign's number or after it."""
    gap = " " if cur and (cur == "USD" or "spaced" in place) else ""
    body = f"{sign}{cur}{gap}{num}" if place.startswith("before") else f"{sign}{num}{gap}{cur}"
    text = f"{lead}{body}{tail}"
    return para(text) if box == "p" else f"<table><tr><td>{text}</td></tr></table>"


@relation(
    HOLDS,
    domain="4 signs x 6 currencies (4 signs, none, a code) x 4 numbers x 5 places x currency before or "
    "after, glued or spaced x paragraph or table cell, both directions, a text claim and a number "
    "claim",
    pool=None,
)
@given(
    st.sampled_from(SIGNS),
    st.sampled_from(CURRENCIES),
    st.sampled_from(NUMBERS),
    st.sampled_from(FRAMES),
    st.sampled_from(PLACES),
    st.sampled_from(["p", "td"]),
)
def test_a_sign_before_a_number_or_its_currency_keeps_the_bare_number_out(sign, cur, num, frame, place, box):
    """A number is not found in the same number written with a sign (`-`, `\u2212`, `+`, `\u00b1`)
    before its digits, whether the
    currency sign or code stands before the sign's number or after it, glued or spaced, in a
    paragraph or a table cell
    (`-5`, `\u00b1$5`, `+\u20ac5`, `\u00b15 \u20ac`, `\u2212USD 5`); the bare number is still found
    in the number with a currency sign alone (`$5`, `5 \u20ac`),
    and a gold that carries the sign is not found without it. [M803]
    Why it matters for a score: `\u00b15` or `-$5` is another number than `5`; a model that wrote
    the sign did not copy a 5."""
    lead, tail = frame
    signed = _page(lead, sign, cur, num, tail, place, box)
    bare = _page(lead, "", cur, num, tail, place, box)
    # Expected-flip: A2, reader.md:166 (no ISO-4217 rule: `-USD 5` has `-USD` as a word and `5` unsigned)
    want_signed = cur == "USD" and place.startswith("before")
    for check in (present, number):
        assert check(num, signed) is want_signed, (num, signed)
        assert check(num, bare), (num, bare)
    assert not present(sign + num, bare), (sign + num, bare)
    assert not number(sign + num, bare), (sign + num, bare)
