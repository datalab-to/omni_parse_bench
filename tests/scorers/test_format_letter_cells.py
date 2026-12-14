"""The format runner's alphanumeric cells line up with the page's alphanumeric code points: a conjunct
(`ल्क`, letters joined by a virama) is not one cell against two code points, and a lowered or raised digit
written in maths (`$_{2}$`) is the digit the `<sub>` form is."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import layout_format


def found(page: str, before: str, span: str, after: str) -> bool:
    t = layout_format.Format(before=before, span=span, after=after, max_diffs=0, marks=("bold",), absent=())
    return layout_format.format_mark(t, views.html(page))[0]


@pytest.mark.parametrize("conjunct", ["ल्क", "क्ष", "ക്ക", "ស្ក"])
def test_a_conjunct_is_found_where_the_letters_are_matched_by_cells(conjunct):
    # (`I` and `ı` meet by the chain's casing equivalence, not letter by letter)
    assert found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", conjunct, " y")
    assert found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", conjunct, " y") == found(
        f"<p>i <b>{conjunct}</b> y</p>", "i ", conjunct, " y"
    )


@pytest.mark.parametrize("conjunct, changed", [("ल्क", "ल्ख"), ("ക്ക", "ക്ഷ"), ("ស្ក", "ស្ខ")])
def test_a_changed_conjunct_still_fails(conjunct, changed):
    assert not found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", changed, " y")


def _cells(text: str, *, gold: bool) -> list[tuple[str, str]]:
    toks = chain.tokens_of_gold(text) if gold else chain.tokens_of_output(text)
    return [(c.sym, c.kind) for c in layout_format._alnum_cells(toks, gold=gold)]


@pytest.mark.parametrize("end", [")", "?"])
def test_a_maths_script_digit_is_the_digit_of_the_sub_and_sup_forms(end):
    assert _cells(f"x{end}$_{{2}}$", gold=False) == _cells(f"x{end}<sub>2</sub>", gold=False)
    assert _cells(f"x{end}$^{{2}}$", gold=False) == _cells(f"x{end}<sup>2</sup>", gold=False)
    assert _cells(f"x{end}$_{{2}}$", gold=False) == _cells(f"x{end}$_{{2}}$", gold=True)


@pytest.mark.parametrize("end", [")", "?"])
def test_a_wrong_script_digit_still_differs(end):
    assert _cells(f"x{end}$_{{3}}$", gold=False) != _cells(f"x{end}<sub>2</sub>", gold=False)
    assert not found(f"<p>ab<i>x</i>{end}$_{{3}}$ y</p>", "ab", "x", f"{end}₂ y")


def test_a_dotted_capital_i_is_not_the_plain_capital_i():
    assert not found("<p>a <b>ISTANBUL</b> y</p>", "a ", "İSTANBUL", " y")
    assert found("<p>a <b>ıstanbul</b> y</p>", "a ", "ISTANBUL", " y")


@pytest.mark.parametrize("accented", ["é", "é"])
def test_a_letter_with_its_accent_stays_one_cell(accented):
    cells = _cells(f"a {accented}", gold=True)
    assert len(cells) == 2
    assert not found("<p>a <b>e</b> y</p>", "a ", accented, " y")
    assert found(f"<p>a <b>{accented}</b> y</p>", "a ", accented, " y")
