"""Gate 1, row C9 (the implementation must change): math is read across inline markup. A gold `$U$`
is found whether
the page styles the whole span, the inside of it, or a part (`$<b>U</b>$`, `<b>$</b>U$`,
`$U<i>$</i>`), at Cased and
Words, in present, order and repeat; the maths inside still counts: `$V$` or `$x^<b>3</b>$` is not `$U$` or
`$x^2$`. Tests/metamorphic/test_format_and_style::test_inline_styling_does_not_change_a_present_verdict."""

import pytest

from metamorphic.gate1 import at, order, present, repeat

pytestmark = pytest.mark.row("C9")

GOLD = "the Mann-Whitney $U$ test"
STYLED = [
    "the Mann-Whitney <b>$U$</b> test",
    "the Mann-Whitney $<b>U</b>$ test",
    "the Mann-Whitney <b>$</b>U$ test",
    "the Mann-Whitney $U<i>$</i> test",
    "the Mann-Whitney $<i>U</i>$ test",
    "the Mann-Whitney $<span>U</span>$ test",
    "the <b>Mann-Whitney</b> $U$ test",
    "the Mann-Whitney <i>$U$ test</i>",
    "<b>the Mann-Whitney $U$</b> test",
]
OTHER = [
    ("$x^2$", "$x^<b>2</b>$"),
    ("$x^2$", "<i>$x^2$</i>"),
    ("$x_i$", "$x<sub>i</sub>$"),
    ("$\\alpha$", "$<i>\\alpha</i>$"),
    ("$\\alpha + \\beta$", "$<b>\\alpha</b> + \\beta$"),
    ("$\\alpha + \\beta$", "$\\alpha + <b>\\beta</b>$"),
    ("see $E = mc^2$ here", "see $E = <i>mc</i>^2$ here"),
]


@pytest.mark.parametrize("out", STYLED)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C9_inline_styling_inside_a_math_span_changes_no_verdict(out, point):
    assert at(GOLD, f"<p>{out}</p>", point)


@pytest.mark.parametrize("out", STYLED)
def test_gate1_C9_present_order_and_repeat(out):
    page = f"<p>{out}</p>"
    assert present(GOLD, page)
    assert order("alpha", GOLD, f"<p>alpha</p>{page}")
    assert order(GOLD, "omega", f"{page}<p>omega</p>")
    assert repeat(GOLD, 1, page)


@pytest.mark.parametrize("gold, out", OTHER)
@pytest.mark.parametrize("point", ["cased", "words"])
def test_gate1_C9_styled_scripts_and_symbols_inside_math(gold, out, point):
    assert at(gold, f"<p>{out}</p>", point)


@pytest.mark.parametrize(
    "gold, out",
    [
        (GOLD, "the Mann-Whitney $<b>V</b>$ test"),
        (GOLD, "the Mann-Whitney <b>$V$</b> test"),
        (GOLD, "the Mann-Whitney $<b>UU</b>$ test"),
        ("$x^2$", "$x^<b>3</b>$"),
        ("$x_i$", "$x<sub>j</sub>$"),
        ("$\\alpha$", "$<i>\\beta</i>$"),
        ("see $E = mc^2$ here", "see $E = <i>mc</i>^3$ here"),
    ],
)
def test_gate1_C9_guard_a_changed_symbol_fails_with_or_without_markup(gold, out):
    assert not present(gold, f"<p>{out}</p>")


@pytest.mark.parametrize(
    "gold, out",
    [
        ("$x^2$", "$x^<b>3</b>$"),
        ("$x^{12}$", "$x^<b>13</b>$"),
        ("$x^2$", "$x^<b>-2</b>$"),
        ("see $E = mc^2$ here", "see $E = <i>mc</i>^3$ here"),
        ("$y = 40x$", "$y = <b>41</b>x$"),
    ],
)
@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_gate1_C9_one_changed_digit_or_sign_fails_at_every_budget(gold, out, k):
    assert not present(gold, f"<p>{out}</p>", k)
