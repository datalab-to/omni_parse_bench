"""R19/R12 (signed spec 2.5): one blank before a unit binds it to the number only when the reader binds it: a
unit that is also an ordinary word (P: `as`, `am`, `pm`, `m` ...) stays a word (`P < 0.05 as compared` holds
the bare Number 0.05; the reader reads Number, Word), while `5 kg` and `5 m/s` stay qualified."""

import pytest

from omni_parse_bench import switches, views
from omni_parse_bench.scorers.unit_tests import runners as R


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def repeats(number: str, page: str, expected: int) -> bool:
    return R.repeat(R.Repeat(R.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("page, expected, ok", [
    ("P &lt; 0.05 as compared to A and *P &lt; 0.05 as compared to B", 2, True),
    ("(P &lt; 0.05) and 0.05 as", 2, True),
    ("0.05 am and 0.05 pm", 2, True),
    ("0.05 as compared and 0.05 kg", 1, True),
    ("0.05 kg and 0.05 kg", 2, False),
    ("0.05 m/s and 0.05 ml", 2, False),
    ("0.05 % and 0.05", 1, True),
    ("0.05 as compared", 0, False),
    # ml is outside P: the unit binds, the chain cut back before the glued digit (oracle e93d00a)
    ("0.05 ml min1 and 0.05 ml min1", 2, False),
    ("0.05 ml min-1 and 0.05 ml min-1", 2, False),
])
def test_a_unit_that_is_a_word_after_a_blank_is_no_unit(page, expected, ok):
    assert repeats("0.05", page, expected) is ok
