"""Regression test for the `[+-−]` character-range bug in `chain._explicit_exponent`.

In e07d9c79, `chain._explicit_exponent` used `r"\\d[eE][+-\\u2212]?\\d"`, where `+`..`−` was a regex
range spanning U+002B..U+2212 rather than the sign characters `+`, `-`, `−`.
"""

import pytest

from metamorphic.gate1 import number, para, present


@pytest.mark.parametrize("form", ["1e+5", "1e-5", "1e\u22125", "1e\uff0d5", "1e\ufe635", "1e\uff0b5"])
def test_signed_exponents_read_as_explicit_exponents(form):
    assert present(form, para(form)), f"{form!r} must match itself"
    assert not present(f"{form} 10", f"<p>{form} 10<sup>2</sup></p>"), (
        f"{form!r} writes an explicit exponent, so 10<sup>2</sup> must stay an exponent"
    )


@pytest.mark.parametrize("page_form", ["1e-5", "1e\u22125", "1e\uff0d5", "1e\ufe635"])
def test_minus_exponent_forms_match_each_other(page_form):
    assert present("1e-5", para(page_form)), f"1e-5 must match {page_form!r}"
    assert present(page_form, para("1e-5")), f"{page_form!r} must match 1e-5"


@pytest.mark.parametrize("page_form", ["1e+5", "1e\uff0b5"])
def test_plus_exponent_forms_match_each_other(page_form):
    assert present("1e+5", para(page_form)), f"1e+5 must match {page_form!r}"
    assert present(page_form, para("1e+5")), f"{page_form!r} must match 1e+5"
    assert not present("1e-5", para(page_form)), f"1e-5 must not match {page_form!r}"


@pytest.mark.parametrize("ch", [",", ".", "/", "x", "A", "=", "\u00b7"])
def test_non_sign_in_old_range_does_not_read_as_exponent(ch):
    token = f"1e{ch}5"
    assert present(token, para(token)), f"{token!r} must match itself"
    assert not present("1e-5", para(token)), f"1e-5 must not match {token!r}"
    assert not present("1e+5", para(token)), f"1e+5 must not match {token!r}"
    assert present(f"{token} 10", f"<p>{token} 10<sup>2</sup></p>"), (
        f"non-sign character {ch!r} (U+{ord(ch):04X}) must not read as an explicit exponent sign"
    )
    assert number("10", f"<p>{token} 10<sup>2</sup></p>")
