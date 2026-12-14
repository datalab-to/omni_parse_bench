"""Relations of a raised letter after a decimal number (M372, M373): a footnote letter never changes
a number test's
verdict, and a wrong number with one still fails."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, NUMBER, every_real_test, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard

DECIMALS = st.sampled_from(["0.003", "0.009", "12.5", "4.75", "0.36", "3.14159", "0,5"])
LETTERS = st.sampled_from(["e", "a", "b", "c", "d", "x"])
WRAPS = st.sampled_from(["{}", "<b>{}</b>", "<i>{}</i>"])


def page(number: str, letter: str, wrap: str = "{}") -> str:
    return f"<p>Value {wrap.format(number)}<sup>{letter}</sup> in the table</p>"


@relation(
    HOLDS,
    domain="7 decimal numbers, 6 raised letters including e, 3 wrappers (none, bold, italic)",
    pool=None,
)
@given(DECIMALS, LETTERS, WRAPS)
def test_a_raised_letter_after_a_decimal_number_never_changes_the_verdict(number, letter, wrap):
    """A number test passes a page that writes its decimal number followed by a raised letter
    (`0.003<sup>e</sup>`), in
    bold or italic or plain, whenever it passes the page that writes the number alone. [M372]
    Why it matters for a score: a table's footnote letter after a value is a mark, not part of the value."""
    test = text_claims.Present(text_claims.Number(number))
    assert passes(test, f"<p>Value {number} in the table</p>")
    assert passes(test, page(number, letter, wrap)), page(number, letter, wrap)


@relation(
    HOLDS,
    domain="7 decimal numbers, 6 raised letters including e, the number with a digit changed or dropped",
    pool=None,
)
@given(DECIMALS, LETTERS, st.integers(0, 5))
def test_a_wrong_decimal_number_with_a_raised_letter_still_fails(number, letter, at):
    """The same test fails when the page writes another number (a digit changed or dropped) followed
    by a raised
    letter, as it fails without the letter. [M373]
    Why it matters for a score: dropping the footnote letter must not drop the check of the value."""
    digits = [i for i, c in enumerate(number) if c.isdigit()]
    i = digits[at % len(digits)]
    wrong = number[:i] + str((int(number[i]) + 1) % 10) + number[i + 1 :]
    test = text_claims.Present(text_claims.Number(number))
    assert not passes(test, f"<p>Value {wrong} in the table</p>")
    assert not passes(test, page(wrong, letter))


@every_real_test(
    {"M372": "number", "M373": "number"},
    note="every real number test with a decimal point passes its answer with a raised e after the number, "
    "and fails with a digit changed",
)
def test_every_real_decimal_number_ignores_a_raised_letter():
    """Every real number test whose number has a decimal point passes its answer page with a raised
    `e` after the number,
    and fails it with one digit changed, whenever it passes its answer. [M372, M373]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(NUMBER):
        number = t.params.content.number
        if not re.fullmatch(r"\d+[.,]\d+", number):
            continue
        if not passes(t.params, f"<p>Value {number} here</p>"):
            continue
        if not passes(t.params, page(number, "e")):
            bad.append(t.id)
        wrong = number[:-1] + str((int(number[-1]) + 1) % 10)
        if passes(t.params, page(wrong, "e")):
            bad.append(t.id + " (wrong)")
    assert not bad, f"{len(bad)} number tests read a raised letter wrongly: {bad[:6]}"
