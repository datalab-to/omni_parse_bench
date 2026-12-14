"""A stacked fraction equals its slash form, and Unicode math in plain text is math."""

import pytest

from omni_parse_bench.math import equations


def found(gold: str, page: str) -> bool:
    return equations.appears(gold, page)[0]


@pytest.mark.parametrize(
    "stacked, slash",
    [
        (r"\frac{a}{b}", "a/b"),
        (r"\frac{12}{b}", "12/b"),
        (r"\frac{\alpha}{2.5}", "α/2.5"),
        (r"\frac{a+b}{c}", "(a+b)/c"),
        (r"\frac{a}{b+c}", "a/(b+c)"),
        (r"\frac{a+b}{c+d}", "(a+b)/(c+d)"),
        (r"\frac{(a+b)}{c}", "(a+b)/c"),
        (r"\frac{x^2}{y}", "(x^2)/y"),
        (r"\frac{1}{\frac{a}{b}}", "1/(a/b)"),
    ],
)
def test_a_stacked_fraction_equals_its_slash_form_in_both_directions(stacked, slash):
    assert found(stacked, f"<p>${slash}$</p>")
    assert found(slash, f"<p>${stacked}$</p>")


@pytest.mark.parametrize(
    "stacked, slash",
    [
        (r"\frac{a+b}{c}", "a+b/c"),
        (r"\frac{a}{b+c}", "a/b+c"),
        (r"\frac{a}{b}", "c/b"),
        (r"\frac{a}{b}", "a/c"),
        (r"\frac{a+b}{c}", "(a+c)/c"),
        (r"\frac{x^2}{y}", "x^2/y"),
    ],
)
def test_a_wrong_part_or_missing_parentheses_fail_in_both_directions(stacked, slash):
    assert not found(stacked, f"<p>${slash}$</p>")
    assert not found(slash, f"<p>${stacked}$</p>")


@pytest.mark.parametrize(
    "gold, page",
    [
        (r"\sqrt{x}", "<p>√x</p>"),
        (r"\sqrt{x+1}", "<p>√(x+1)</p>"),
        (r"\sqrt[3]{x}", "<p>∛x</p>"),
        (r"\sum_{i=1}^n x_i", "<p>∑ᵢ₌₁ⁿ xᵢ</p>"),
        (r"\prod_{i=1}^n a_i", "<p>∏ᵢ₌₁ⁿ aᵢ</p>"),
        (r"\int_0^1 f", "<p>∫₀¹ f</p>"),
        (r"\sqrt{x}", r"$\sqrt{x}$"),
    ],
)
def test_unicode_math_in_plain_text_is_the_math_it_writes(gold, page):
    assert found(gold, page)


@pytest.mark.parametrize(
    "gold, page",
    [
        (r"\sqrt{x}", "<p>√y</p>"),
        (r"\sqrt{x}", "<p>x</p>"),
        (r"\sum_{i=1}^n x_i", "<p>∑ᵢ₌₂ⁿ xᵢ</p>"),
        (r"\sum_{i=1}^n x_i", "<p>∑ᵢ₌₁ᵐ xᵢ</p>"),
        (r"\sqrt[3]{x}", "<p>√x</p>"),
    ],
)
def test_unicode_math_in_plain_text_with_a_wrong_part_fails(gold, page):
    assert not found(gold, page)


def test_a_unicode_gold_meets_the_latex_it_writes():
    assert found("√x", r"<p>$\sqrt{x}$</p>")
    assert found("∑ᵢ₌₁ⁿ xᵢ", r"<p>$\sum_{i=1}^n x_i$</p>")
    assert not found("√x", r"<p>$\sqrt{y}$</p>")
