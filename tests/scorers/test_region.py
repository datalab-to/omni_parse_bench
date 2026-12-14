"""The closed region on the chain (runners._chain_verbatim): anchors at token edges, pairing,
the region compared as a whole at Text. What it keeps of the old reading and what it changes."""

import pytest

from omni_parse_bench.reading import views

from omni_parse_bench.scorers.unit_tests import verbatim
from omni_parse_bench.scorers.unit_tests import blank_fields
from omni_parse_bench.scorers.unit_tests import text_claims

S, E = "Date of birth:", "Place of birth:"


@pytest.fixture(autouse=True)
def on():
    yield


def v(html: str, start=S, end=E, content=None, k: int = 0):
    return verbatim.verbatim(verbatim.Verbatim(start, end, content, k), views.html(html))


def form(value: str) -> str:
    return f"<p>{S} {value}</p><p>{E} Paris</p>"


def test_a_blank_region_passes_and_anything_in_it_fails():
    assert v(form("")) == (True, "")
    ok, why = v(form("N/A"))
    assert not ok and why.startswith(f"between {S!r} and {E!r} holds "), why


def test_the_content_is_compared_as_a_whole_with_case_kept():
    assert v(form("1 May"), content="1 May")[0]
    assert not v(form("1 may"), content="1 May")[0]
    assert not v(form("1 May 1985"), content="1 May")[0]
    # Expected-flip: Hunter decision 2026-12-14, R12 (1-3 letter run after a number is exact at every
    # level/budget)
    assert not v(form("1 Mya"), content="1 May", k=1)[0]


def test_a_region_runs_across_table_cells():
    page = f"<table><tr><td>{S}</td><td>1 May</td></tr><tr><td>{E}</td><td>x</td></tr></table>"
    assert v(page, content="1 May")[0]
    assert not v(page, content="1")[0]


def test_every_copy_of_the_start_is_judged():
    page = f"<p>{S} 1 May</p><p>{E} x</p><p>{S}</p><p>{E} y</p>"
    ok, why = v(page, content="1 May")
    assert not ok and why.startswith("copy 2 of 2: ")


def test_an_anchor_opened_again_before_its_end_is_unclosed():
    ok, why = v(f"<p>{S} {S} 1 May</p><p>{E} x</p>", content="1 May")
    assert not ok and "opened again" in why


def test_a_missing_end_fails_and_no_end_runs_to_the_page_end():
    assert not v(f"<p>{S} 1 May</p>", content="1 May")[0]
    assert v(f"<p>{S} 1 May</p>", end=None, content="1 May")[0]
    assert v("<p>Draft</p><p>Results</p>", start=None, end="Results", content="Draft")[0]


def test_a_start_inside_a_longer_end_belongs_to_the_end():
    page = "<p>Table 3</p><p>Rows</p><p>Table 3 (continued)</p>"
    assert v(page, start="Table 3", end="Table 3 (continued)", content="Rows")[0]


def test_a_number_is_atomic_in_the_region():
    assert not v(form("10mg"), content="10kg", k=1)[0]
    assert not v(form("1,5"), content="1.5", k=1)[0]


def test_what_a_region_does_not_compare():
    assert v(form("__/__/____"), content="__/__/____")[0]
    assert v(form("//"), content="__/__/____")[0]
    assert v("<p>Items: • Rent ‣ Fuel</p>", start=None, end=None, content="Items: Rent Fuel")[0]
    assert v(form("<img alt='12/03/1985'>"))[0]
    assert v(form("<math></math><ol><li></li></ol><input type=hidden value=1985>"))[0]


def test_a_bullet_glyph_is_no_content_of_the_region():
    assert v("<p>Items: • Rent</p>", start=None, end=None, content="Items: Rent")[0]


def test_a_wrapped_hyphen_is_free_in_the_region():
    assert v("<p>re-<br>sign</p>", None, None, "resign")[0]
    assert v("<p>re-<br>sign</p>", None, None, "re-sign")[0]
    assert not v("<p>re sign</p>", None, None, "resign")[0]


def test_a_region_does_not_read_a_capitalised_copy_of_its_content():
    assert not v(form("1 may"), content="1 May")[0]


def test_a_long_underscore_line_is_the_folds_and_an_identifier_is_kept():
    # three or more underscores that touch no word are a leader: the Text fold removes them; an identifier's
    # underscores stay text
    assert v(form("____ hi"), content="hi")[0]
    assert v(form("token____"), content="token")[0]  # read as `present` reads it (Cased)
    assert not v(form("foo___bar"), content="foo bar")[0]
    assert v(form("foo___bar"), content="foo___bar")[0]


def test_a_short_underscore_run_that_touches_no_word_is_not_compared():
    page = form("__ hi")
    assert v(page, content="hi")[0]


# ------------------------------------------------------------------------------ blank fields (step 4)


def blank(html: str, label="Name:", printed=None, stops=()) -> tuple[bool, str]:
    p = text_claims.Present(
        text_claims.Text(label, 0),
        blank_after=True,
        printed=None if printed is None else text_claims.Text(printed, 0),
        stops=tuple(text_claims.Text(s, 0) for s in stops),
    )
    return blank_fields.blank_after(p, views.html(html))


def test_a_blank_field_on_the_chain_passes_and_a_value_fails():
    assert blank("<p>Name: ____</p>")[0] and blank("<p>Name:</p>")[0]
    ok, why = blank("<p>Name: Ann</p>")
    assert not ok and "is followed by 'Ann'" in why, why
    ok, why = blank("<p>Ann Name:</p>")
    assert not ok and "before it" in why, why


def test_the_printed_mask_is_allowed_once_and_a_stop_ends_the_region():
    assert blank("<p>Date: __/__/____</p>", "Date:", "__/__/____")[0]
    assert not blank("<p>Date: __/__/____ 12</p>", "Date:", "__/__/____")[0]
    page = "<p>Name: ____</p><p>Place: Paris</p>"
    assert not blank(page)[0]
    assert blank(page, stops=("Place:",))[0]


def test_every_copy_of_the_label_is_judged_and_a_longer_stop_keeps_its_own_copy():
    assert not blank("<p>Name: ____</p><p>Name: Ann</p>")[0]
    assert blank("<p>Last Name: ____</p><p>Name: ____</p>", stops=("Last Name:",))[0]


def test_a_label_in_a_table_cell_keeps_the_grid_reading():
    assert blank("<table><tr><td>Name:</td><td></td></tr></table>")[0]
    assert not blank("<table><tr><td>Name:</td><td>Ann</td></tr></table>")[0]
