"""Gate 1, row B5: a hyphen after a letter or between figures is no sign, so dropping it costs one edit
(`A-12` ~ `A12`, `COVID-19` ~ `COVID19`) at budget 1 and fails at budget 0, in
present and order. Probe `txt-hyphen`; tests/chain/test_number_guard.py. The digits stay exact at
every budget:
`A-12` is never `A13` or `A 13`, and never `-12`. Only the gold-to-output direction is tested: adding a
hyphen the gold lacks is listed as unclear in the report."""

import pytest

from metamorphic.gate1 import order, para, present

pytestmark = pytest.mark.row("B5")

DROPPED = [
    ("see A-12 and B-7", "see A12 and B-7"),
    ("pages 1-2 here", "pages 1 2 here"),
    ("COVID-19 cases", "COVID19 cases"),
    ("Case A-12 ok", "Case A12 ok"),
    ("model GPT-4 here", "model GPT4 here"),
    ("the H-2 gas", "the H2 gas"),
    ("Room B-7 here", "Room B7 here"),
    ("Terminal F-16 here", "Terminal F16 here"),
    ("Тип А-12 здесь", "Тип А12 здесь"),
]


@pytest.mark.parametrize("gold, out", DROPPED)
def test_gate1_B5_a_dropped_hyphen_costs_one_edit(gold, out):
    assert present(gold, para(out), 1)
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}", 1)
    assert order(gold, "omega", f"{para(out)}<p>omega</p>", 1)


@pytest.mark.parametrize("gold, out", DROPPED)
def test_gate1_B5_guard_a_dropped_hyphen_fails_at_budget_zero(gold, out):
    assert not present(gold, para(out), 0)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", 0)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Case A-12 ok", "Case A13 ok"),
        ("Case A-12 ok", "Case A-13 ok"),
        ("Case A-12 ok", "Case A 13 ok"),
        ("Case A-12 ok", "Case A-1 2 ok"),
        ("Case A-12 ok", "Case A-120 ok"),
        ("Case A-12 ok", "Case A 1 3 ok"),
        ("COVID-19 cases", "COVID-20 cases"),
        ("table 2026-11-26 ok", "table 2026 11-27 ok"),
        ("table 2026-11-26 ok", "table 2026 11-26 ok"),
        ("table 2026-11-26 ok", "table 2026/11/26 ok"),
        ("pages 1-2 here", "pages 1 3 here"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B5_guard_a_changed_digit_fails_with_or_without_the_hyphen(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Case A-12 ok", "Case A-12 ok"),
        ("COVID-19 cases", "COVID-19 cases"),
        ("COVID-19 cases", "COVID 19 cases"),
    ],
)
@pytest.mark.parametrize("k", [1, 3])
def test_gate1_B5_guard_the_hyphen_written_or_spaced_passes(gold, out, k):
    assert present(gold, para(out), k)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B5_deleting_the_letter_before_a_hyphen_never_makes_the_hyphen_a_sign(k):
    # `A-12` -> `-12`: the output would gain a sign the gold does not have (cf. B14)
    assert not present("Case A-12 ok", para("Case -12 ok"), k)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Case A12 ok", "Case A-12 ok"),
        ("GPT4", "GPT-4"),
        ("COVID19 cases", "COVID-19 cases"),
        ("Room B7 here", "Room B-7 here"),
    ],
)
def test_gate1_B5_R3_a_hyphen_added_after_a_letter_is_one_edit_not_a_sign(gold, out):
    # a hyphen after a letter is no sign, so adding one costs 1 edit: fail at k=0, pass at k>=1
    assert not present(gold, para(out), 0)
    for k in (1, 2, 3):
        assert present(gold, para(out), k)
        assert order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize(
    "page", ["A123", "312", "Case A123 ok", "see 312 here", "A-123", "A1234", "0.12", "12.5.3", "1,12"]
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B5_guard_a_number_is_not_found_inside_a_longer_one(page, k):
    # a dropped hyphen is one edit (B5) but a gold `12` is never cut out of A123, 312, 0.12 or another number
    assert not present("12", para(page), k)
    assert not order("alpha", "12", f"<p>alpha</p>{para(page)}", k)
