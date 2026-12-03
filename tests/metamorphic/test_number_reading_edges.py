"""Number-reading edges found by the adversarial hunt: a raised digit glyph never raises (M315), a trailing
currency after a grouped number (M316) and a signed exponent after a one-letter unit word (M317)."""
# ruff: noqa: E501
from __future__ import annotations

from hypothesis import example, given, settings
from hypothesis import strategies as st

from metamorphic.test_fold_steps_and_table_rules import claim_verdicts
from metamorphic.common import HOLDS, more_evidence, passes, relation

from omni_parse_bench.scorers.unit_tests import repeat, text_claims

SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=5)
LETTERS = st.text(alphabet="ABKXcm", min_size=1, max_size=4)
RAISED = st.one_of(
    st.just("$^{{{d}}}$"), st.just("<sup>{d}</sup>"), st.just("{g}"), st.just("$^{{{d}}}$ "), st.just(" $^{{{d}}}$"),
)


def _raise(form: str, d: str) -> str:
    return form.format(d=d, g=SUP[int(d)])


@relation(HOLDS, domain="a letter run, a digit run with one digit raised (TeX, `<sup>`, glyph) or the gold written with "
                        "raised digits, after a hyphen or not; as gold and as page, for present, repeat, order and absent")
@example("KK", "", "000", 0, "$^{{{d}}}$", "x - ", "Centre - ", False)  # the page that raised ValueError
@settings(max_examples=25, deadline=None)
@given(LETTERS, DIGITS, DIGITS, st.integers(0, 9), RAISED, st.sampled_from(["", "x - ", ": ", "ab - "]),
       st.sampled_from(["", "x - ", "Centre - ", ": "]), st.booleans())
def test_a_raised_digit_never_raises_an_error(letters, head, tail, d, form, page_lead, gold_lead, glyph_gold):
    """A gold and a page made of letters and digit runs, either with a digit written raised (`$^{0}$`, `<sup>0</sup>`,
    a superscript glyph), are read by `present`, `repeat`, `order` and `absent` without an error, whichever is
    the gold and whichever the page (a page with another lead-in than the gold included); the raised `0` inside a
    digit run after a hyphen is read as the page reads any raised digit. [M315]
    Why it matters for a score: a page that raised an error would score no test at all."""
    plain = f"{gold_lead}{letters}{head}{d}{tail}"
    raised = f"{page_lead}{letters}{head}" + _raise(form, str(d)) + tail
    gold = plain if not glyph_gold else raised.replace("$^{" + str(d) + "}$", SUP[d]).replace(f"<sup>{d}</sup>", SUP[d])
    for page in (f"<p>{plain}</p>", f"<p>{raised}</p>", f"<p>{gold}</p>"):
        for g in (gold, plain, "a"):
            passes(text_claims.Present(text_claims.Text(g, 0)), page)
            passes(repeat.Repeat(text_claims.Text(g, 0), 1), page)
            passes(text_claims.Order(g, "Zed", 0), f"{page}<p>Zed</p>")
            passes(text_claims.Present(text_claims.Text(g, 0), absent=True), page)


@more_evidence()
def test_the_raised_zero_in_a_digit_run_is_the_plain_zero():
    """`Centre - KK0000` is found in `Centre - KK$^{0}$000` and `: Matulya Centre - KKBK0000638` in
    `: Matulya Centre - KKBK$^{0}$000638`, as in every claim; a different digit is not found. [M315]
    Why it matters for a score: the first read raised a ValueError."""
    for gold, page in (("Centre - KK0000", "Centre - KK$^{0}$000"),
                       (": Matulya Centre - KKBK0000638", ": Matulya Centre - KKBK$^{0}$000638")):
        assert passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page}</p>")
        assert not passes(text_claims.Present(text_claims.Text(gold, 0)), f"<p>{page.replace('^{0}', '^{1}')}</p>")


_CURRENCY = ["€", "$", "£", "USD", "EUR"]
GROUPED = ["12 345", "10 000", "1 132 650", "106 000", "1.234,5", "1.234.567,8", "12.480.000,0"]


@relation(HOLDS, domain="7 grouped numbers, 5 trailing currencies, with a blank or glued; the same page with a "
                        "longer last group or another number; present, repeat, order, number, table cell")
@given(st.sampled_from(GROUPED), st.sampled_from(_CURRENCY), st.sampled_from([" ", ""]))
def test_a_grouped_number_is_found_before_a_trailing_currency(gold, cur, blank):
    """A gold number grouped by blanks (`12 345`) or by dots and a comma (`1.234,5`) is found in the same
    number written before a currency sign or code (`12 345 €`, `10 000€`, `1.234,5 USD`), by `present`,
    `repeat`, `order`, a number claim and `table_cell` alike; the number is matched whole: a longer last group
    (`12 3456 €`, `1.234,56 €`) is another number. [M316]
    Why it matters for a score: `12 345` before `€` is the number the gold names, as before `kg` or `%`."""
    page = f"<p>{gold}{blank}{cur}</p>"
    assert set(claim_verdicts(gold, page).values()) == {True}, page
    longer = f"<p>{gold}6{blank}{cur}</p>"
    assert set(claim_verdicts(gold, longer).values()) == {False}, longer


UNITS = [("g L", 1), ("W m", 2), ("m s", 2), ("L h", 1), ("5 g L", 1), ("mol L", 1), ("g L", 3)]
SUP = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
RAISED_FORMS = ["{u}<sup>\u2212{e}</sup>", "{u}<sup>-{e}</sup>", "{u}\u207b{g}", "{u}$^{{-{e}}}$"]


@relation(HOLDS, domain="7 unit words (one-letter units after a blank included), exponents 1 to 3, 4 raised spellings "
                        "(`<sup>` with a minus or a hyphen, raised glyphs, TeX), the glyph form as gold too; another "
                        "exponent digit; present, repeat, order, table cell")
@given(st.sampled_from(UNITS), st.sampled_from(RAISED_FORMS))
def test_a_signed_exponent_after_a_unit_word_reads_alike_plain_and_raised(unit, form):
    """A unit word with a signed exponent written plain (`g L\u22121`) and the same written raised (`g L<sup>\u22121</sup>`,
    `g L<sup>-1</sup>`, `g L\u207b\u00b9`, `g L$^{-1}$`) are found in each other, in every claim, whether the
    first unit is a word of several letters (`mol L`) or one letter (`g L`, `W m`); another exponent digit is
    another exponent (`g L\u22122` is not found in `g L<sup>\u22121</sup>`). [M317]
    Why it matters for a score: the exponent of a concentration or a rate is the same unit however it is
    typeset; the gold read the sign of two one-letter units as a code's and dropped it."""
    base, e = unit[0], unit[1]
    raised = form.format(u=base, e=e, g=SUP[e])
    plain = f"{base}\u2212{e}"
    assert set(claim_verdicts(plain, f"<p>{raised}</p>").values()) == {True}, (plain, raised)
    if "\u207b" in form:  # the glyph form written as the gold, the plain form the page
        assert set(claim_verdicts(raised, f"<p>{plain}</p>").values()) == {True}, (raised, plain)
    other = f"{base}\u2212{e % 9 + 1}"
    assert set(claim_verdicts(other, f"<p>{raised}</p>").values()) == {False}, (other, raised)
