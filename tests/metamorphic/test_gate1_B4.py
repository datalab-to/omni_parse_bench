"""Gate 1, row B4 and the one-sided space rule (F8/B4/B7), as the 1.10.0 laws read it: deleting a
gold space at a
letter/digit seam costs 1 (SP), so gold `Total 40` is found in `Total40` from budget 1, not at budget 0.
The output's inserted space is not free (`Total40` is not found in `Total 40` at budget 0), Text keeps the
spacing, and `1,000` is still not `1000`. Rule: docs/scoring/chain.md, the space charge.
Types: present, order, repeat."""

import pytest

from metamorphic.gate1 import at, order, para, present, repeat

pytestmark = pytest.mark.row("B4")

GLUED = [
    ("Total 40", "Total40"),
    ("Page 12 of 14", "Page12 of 14"),
    ("Table 3", "Table3"),
    ("Figure 2b", "Figure2b"),
    ("Total 40 here", "Total40 here"),
    ("Room 7", "Room7"),
    ("Summe 1.240", "Summe1.240"),
    ("Total 40 kg", "Total40kg"),
    ("Total 40", "Total40."),
    ("Total 40", "<b>Total</b>40"),
    ("Gesamt 40", "Gesamt40"),
    ("合計 40", "合計40"),
    ("Итого 40", "Итого40"),
]


# A seam between a letter and a digit carries a space charge: deleting the gold space there costs 1,
# so the claim fails
# at budget 0 and passes from budget 1 (the space charge, `space_charged`, docs/scoring/chain.md:
# `Total 40`~`Total40` at Words k1;
# kept at the letter/digit seams when the blank next to punctuation is free). A CJK character is not
# a letter of that
# seam, so the CJK row keeps the free deletion this test was written for.
FREE = {("合計 40", "合計40")}


def _page(out):
    return f"<p>{out}</p>" if out.startswith("<b>") else para(out)


@pytest.mark.parametrize("gold, out", GLUED)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B4_a_gold_space_before_a_number_may_be_deleted(gold, out, point):
    page = _page(out)
    if (gold, out) in FREE:
        assert at(gold, page, point)
    else:
        assert not at(gold, page, point)  # budget 0 (cased claims always run at 0): the deleted space costs 1
        if point == "words":
            assert at(gold, page, point, 1)


@pytest.mark.parametrize("gold, out", GLUED)
def test_gate1_B4_present_order_and_repeat_accept_the_glued_form(gold, out):
    page = _page(out)
    k = 0 if (gold, out) in FREE else 1  # the space charge: the deleted gold space costs 1
    assert present(gold, page, k)
    assert order("alpha", gold, f"<p>alpha</p>{page}", k)
    assert order(gold, "omega", f"{page}<p>omega</p>", k)
    # repeat has no budget: it counts the places `present` finds at k = 0 (chain windows), so the
    # glued form is
    # one copy only where the deleted gold space is free (the CJK row), and none where it costs 1 (SP)
    assert repeat(gold, 1, page) == (k == 0)
    if k:
        assert not present(gold, page)  # and it is the one edit that fails budget 0


def test_gate1_B4_a_case_change_beside_the_deleted_space_passes_at_words_only():
    assert (
        at("Total 40", para("TOTAL40"), "words", 1)
        and not at("Total 40", para("TOTAL40"), "words")
        and not at("Total 40", para("TOTAL40"), "cased")
    )
    # the space charge (space_charged, docs/scoring/chain.md): deleting the gold space costs 1 at
    # every point; Words (case free) passes at k1 not k0, Cased claims have budget 0


@pytest.mark.parametrize("gold, out", [("Total 40", "Total40"), ("Total 40 here", "Total40 here")])
def test_gate1_B4_text_keeps_the_spacing(gold, out):
    assert not at(gold, para(out), "text")


@pytest.mark.parametrize(
    "gold, out",
    [
        ("Total 40", "Total41"),
        ("Total 40", "Total4"),
        ("Total 40", "Total400"),
        ("Total 40", "Total04"),
        ("Total 40", "Total4 0"),
        ("Total 40", "Total 4.0"),
        ("Page 12 of 14", "Page13 of 14"),
        ("Page 12 of 14", "Page12 of 41"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_B4_guard_a_changed_digit_sign_or_unit_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)
    assert not order("alpha", gold, f"<p>alpha</p>{para(out)}", k)


@pytest.mark.parametrize(
    "gold, out",
    [("Total40", "Total 40"), ("Total40", "Total  40"), ("therapist", "the rapist"), ("Table3", "Table 3")],
)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_B4_guard_an_output_inserted_space_is_not_free(gold, out, point):
    assert not at(gold, para(out), point)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("1,000", "1000"),
        ("1,000", "1 000"),
        ("1000", "1,000"),
        ("12 4", "124"),
        ("1.5", "15"),
        ("1 5", "1.5"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 3])
def test_gate1_B4_guard_a_space_between_two_numbers_or_in_a_separator_is_not_free(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize(
    "gold, out, ok",
    [
        ("10 kg", "10kg", True),
        ("45 %", "45%", True),
        ("$ 45", "$45", True),
        ("12 kg", "12kg", True),
        ("10 kg", "10mg", False),
        ("10 kg", "11kg", False),
        ("45 %", "45‰", False),
        ("$ 45", "€45", False),
        ("$ 45", "$46", False),
    ],
)
def test_gate1_B4_guard_a_gold_space_inside_a_unit_or_currency_keeps_working(gold, out, ok):
    # already true at 7fa41e4: the general rule must not lose it
    assert present(gold, para(out)) is ok
