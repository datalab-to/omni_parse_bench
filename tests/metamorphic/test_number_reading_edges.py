"""Number-reading edges found by the adversarial hunt: a raised digit glyph never raises (M315), a trailing
currency after a grouped number (M316) and a signed exponent after a one-letter unit word (M317)."""
# ruff: noqa: E501
from __future__ import annotations

from hypothesis import example, given, settings
from hypothesis import strategies as st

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
