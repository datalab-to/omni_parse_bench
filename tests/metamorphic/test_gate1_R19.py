"""Gate 1, row R19: (a) a bare gold `4.8` or `1,240` fails on `$4.8` / `$1,240` (also €, £, ¥), on
both paths; (b) a
quantity's unit may be spaced or glued, either way: gold `-4.8%` passes `-4.8 %` and `-4.8<NBSP>%`
at budget 0, gold `4.8 kg`
passes `4.8kg` and the reverse, in present and order (the number arg for the percent forms); (c)
a bare `4.8` is found in `(4.8%)` (number_in_qty, M302)."""

import pytest

from metamorphic.gate1 import at, number, order, para, present

pytestmark = pytest.mark.row("R19")
NB = " "
CURRENCY = ["$", "€", "£", "¥"]


@pytest.mark.parametrize("c", CURRENCY)
@pytest.mark.parametrize("n", ["4.8", "1,240"])
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R19_a_bare_number_is_found_in_the_same_number_with_a_currency_symbol(c, n, k):
    page = para(f"{c}{n}")
    assert present(n, page, k)  # (was: fails, superseded by number_in_qty, M302)
    assert order(n, "zzzz", f"{page}<p>zzzz</p>", k) and order("zzzz", n, f"<p>zzzz</p>{page}", k)


@pytest.mark.parametrize("c", CURRENCY)
@pytest.mark.parametrize("n", ["4.8", "1,240"])
@pytest.mark.parametrize("point", ["text", "cased", "words"])
def test_gate1_R19_the_same_at_every_point_and_on_the_number_arg(c, n, point):
    assert at(n, para(f"{c}{n}"), point)
    assert number(n, para(f"{c}{n}"))


@pytest.mark.parametrize("c", CURRENCY)
def test_gate1_R19_guard_the_currency_quantity_passes_itself_and_a_bare_page_does_not_pass_it(c):
    assert present(f"{c}4.8", para(f"{c}4.8")) and number(f"{c}4.8", para(f"{c}4.8"))
    assert not present(f"{c}4.8", para("4.8")) and not number(f"{c}4.8", para("4.8"))


@pytest.mark.parametrize("out", ["-4.8 %", f"-4.8{NB}%", "-4.8%"])
def test_gate1_R19_a_percent_may_be_spaced_or_glued_at_budget_zero(out):
    assert present("-4.8%", para(out)) and number("-4.8%", para(out))
    assert order("alpha", "-4.8%", f"<p>alpha</p>{para(out)}") and order(
        "-4.8%", "omega", f"{para(out)}<p>omega</p>"
    )
    assert at("-4.8%", para(out), "words") and at("-4.8%", para(out), "cased")


@pytest.mark.parametrize(
    "gold, out", [("-4.8 %", "-4.8%"), (f"-4.8{NB}%", "-4.8%"), ("-4.8 %", f"-4.8{NB}%")]
)
def test_gate1_R19_the_percent_in_the_gold_spaced_either_way(gold, out):
    assert present(gold, para(out)) and number("-4.8%", para(gold))


@pytest.mark.parametrize(
    "gold, out",
    [
        ("4.8 kg", "4.8kg"),
        ("4.8kg", "4.8 kg"),
        ("4.8 kg", f"4.8{NB}kg"),
        (f"4.8{NB}kg", "4.8kg"),
        ("4.8kg", f"4.8{NB}kg"),
        ("12 mm", "12mm"),
        ("12mm", "12 mm"),
    ],
)
def test_gate1_R19_a_unit_may_be_spaced_or_glued_both_ways_at_budget_zero(gold, out):
    assert present(gold, para(out)) and at(gold, para(out), "words") and at(gold, para(out), "cased")
    assert order("alpha", gold, f"<p>alpha</p>{para(out)}") and order(
        gold, "omega", f"{para(out)}<p>omega</p>"
    )


@pytest.mark.parametrize(
    "gold, out",
    [
        ("-4.8%", "4.8 %"),
        ("-4.8 %", "4.8%"),
        ("4.8 kg", "4.9kg"),
        ("4.8 kg", "4.8mg"),
        ("4.8kg", "4.8 mg"),
        ("-4.8%", "-4.8 ‰"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R19_guard_a_sign_digit_or_unit_change_still_fails_at_every_budget(gold, out, k):
    assert not present(gold, para(out), k)


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_R19_a_bare_number_is_found_in_a_bracketed_percent(k):
    assert present("4.8", para("(4.8%)"), k) and number("4.8", para("(4.8%)"))
    assert order("4.8", "zzzz", "<p>(4.8%)</p><p>zzzz</p>", k)
