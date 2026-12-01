"""1117 ruling 13:50 (fix D+E), one raised-Mark rule for every glyph and math form (13:10 item 5, 09:10(a),
09:15, 09:30). space_charged.
D: a raised digit run glued after a word is a Mark in the glyph form (`Browser²⁴.`) as `<sup>24</sup>` is; as
the repeat Text of a word wrapped in bold math then `^{02}`.
E: a raised non-digit run (`***`) glued after a number is an inserted Mark in the sup, the math and the \\(
\\) form; the blank after it goes with it as for other raised marks."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


def count_ok(text, page, n):
    return repeat.repeat(repeat.Repeat(text_claims.Text(text, 0), n), views.html(page))[0]


@pytest.mark.parametrize(
    "out",
    [
        "<p>x Browser<sup>24</sup>. Many</p>",
        "<p>x Browser²⁴. Many</p>",
        "<p>x Browser²⁴ Many</p>",
        "<p>x Browser$^{24}$. Many</p>",
        "<p>x Browser⁰². Many</p>",
    ],
)
def test_a_raised_digit_run_after_a_word_is_a_mark_in_every_form(out):
    gold = "Browser02" if "⁰²" in out else "Browser24"
    assert at(gold, out, "Cased") and at(gold, out, "Words")
    assert at(gold, out, "Text", 2) and not at(gold, out, "Text", 0)


def test_the_glyph_run_without_the_gold_digits_still_matches_the_bare_word():
    assert at("Browser", "<p>x Browser²⁴. Many</p>", "Cased")


def test_the_digits_glued_stay_digits():
    assert not at("Browser", "<p>x Browser24 Many</p>", "Cased")


@pytest.mark.parametrize("page",
    ["<p>C-Reactive Protein, Cardiac b $ \\textbf{C-Reactive Protein, Cardiac}^{02} $ x</p>",
    "<p>C-Reactive Protein, Cardiac b $\\textbf{C-Reactive Protein, Cardiac}^{2}$. x</p>",
                                  "<td>C-Reactive Protein, Cardiac</td><td>$ \\textbf{C-Reactive Protein, "
                                  "Cardiac}^{02} $</td>"])
def test_a_bold_math_word_then_its_raised_digits_is_not_a_second_copy(page):
    # the raised digits of a math exponent are exact (SD:457, pinned by 8c28aee0: droppable in HTML, exact as
    # a math exponent), so `present` does not find the word there at Words k0, and repeat counts the places
    # `present` finds: the plain copy only
    assert (
        count_ok("C-Reactive Protein, Cardiac", page, 1)
        and not count_ok("C-Reactive Protein, Cardiac", page, 2)
    )


@pytest.mark.parametrize("out", ["<p>1.57<sup>***</sup> (0.83–2.98)</p>",
    "<p>1.57$^{***}$ (0.83–2.98)</p>",
    "<p>1.57\\(^{***}\\) (0.83–2.98)</p>",
    "<p>1.57$^{*}$ (0.83–2.98)</p>",
                                 "<td>1.57<sup>***</sup>(0.83–2.98)</td>",
                                 "<p>1.57 <sup>***</sup> (0.83–2.98)</p>"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_stars_raised_after_a_number_are_an_inserted_mark(out, point):
    assert at("1.57 (0.83–2.98)", out, point)


def test_the_stars_cost_one_edit_each_at_text():
    out = "<p>1.57<sup>***</sup> (0.83–2.98)</p>"
    assert at("1.57 (0.83–2.98)", out, "Text", 3) and not at("1.57 (0.83–2.98)", out, "Text", 0)


def test_plain_stars_after_a_number_are_still_content():
    assert not at("1.57 (0.83–2.98)", "<p>1.57* (0.83–2.98)</p>", "Words")
    assert not at("1.57 (0.83–2.98)", "<p>1.57 *** (0.83–2.98)</p>", "Words")


def test_a_raised_digit_after_a_number_is_still_an_exponent():
    assert not at("1.57 (0.83–2.98)", "<p>1.57<sup>2</sup> (0.83–2.98)</p>", "Words")


def test_the_real_rows():
    from pathlib import Path
    d = Path.home() / "git/.hv/1128-sonnet-mutation/runs/realDN/html"
    if not d.exists():
        pytest.skip("real rows not on this machine")
    assert at("1.57 (0.83–2.98)", (d / "dn_present_reverse_1.html").read_text(), "Words")
    # the real realDR row 24: its math word with raised digits is no second copy (SD:457), as above
    html = (d / "dn_repeat_text_1.html").read_text()
    word = "C-Reactive Protein, Cardiac"
    assert count_ok(word, html, 1) and not count_ok(word, html, 2)
