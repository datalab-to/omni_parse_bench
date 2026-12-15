"""Under space_charged: a leader (4+ dots, '…' counts 3) is layout at the end of a line or cell, or between
text and a following number on that line; between two words a run of 4+ dots ('…' counts 3) is the
blank the gold
writes there on both sides (M306, M561), and a shorter run is content; a run of asterisks glued to a
word is content ('***' vs
'**' costs); a spaced fill line stays a leader."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, point: str, top: int = 5):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("Hettinger", "Hettinger......."),
        ("Hettinger.......", "Hettinger"),
        ("Hettinger 5", "Hettinger ....... 5"),
        ("Hettinger ....... 5", "Hettinger 5"),
        ("Hettinger", "Hettinger…."),
        ("1.86–2.61***", "1.86–2.61$^{***}$"),
        ("RefluxStop™", "RefluxStop<sup>™</sup>"),
        ("1st", "1<sup>st</sup>"),
    ],
)
def test_a_leader_at_a_line_end_or_before_a_number_is_layout(gold, out, point):
    assert least(gold, out, point) == 0


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_three_dots_ending_the_gold_stay_content(point):
    # three dots are an ellipsis, text: `Hettinger Smith` over `Hettinger... Smith` costs 3; four
    # dots are the blank
    assert least("Hettinger Smith", "Hettinger... Smith", point) == 3
    assert least("Hettinger Smith", "Hettinger.... Smith", point) == 0
    assert least("Hettinger...", "Hettinger", point) == 3


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_mid_text_run_of_four_dots_is_the_gold_blank_but_three_are_content(point):
    # was: `a b c` over `a .... b c` failed (a mid-text run was content); now it is layout (M306)
    assert least("a b c", "a .... b c", point, top=0) == 0
    assert least("a b c", "a ... b c", point, top=0) is None
    assert least("a b c", "a .. b c", point, top=0) is None
    assert least("a b c", "a . b c", point, top=0) is None
    assert least("a bc", "a .... b c", point, top=0) is None


def test_a_leader_run_reads_at_every_point_the_cased_one_too():
    """Four dots between two words are layout at the case-keeping point as at the others (M561);
    three are text."""
    assert least("a b c", "a .... b c", "Cased", top=0) == 0
    assert least("a b c", "a ... b c", "Cased", top=0) is None


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_an_asterisk_run_glued_to_a_number_is_content(point):
    assert least("1.86–2.61***", "1.86–2.61$^{**}$", point, top=0) is None


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_present_and_cell_agree_on_an_asterisk_run(point):
    """`***` vs `$^{**}$` costs in a cell as in the page."""
    cell = "<table><tr><td>1.86–2.61$^{**}$</td></tr></table>"
    g = chain.tokens_of_gold("1.86–2.61***")
    assert not chain.match(g, chain.tokens_of_output(cell), point, 0)
    assert least("1.86–2.61***", "1.86–2.61$^{**}$", point, top=0) is None


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("c", ["—", "―", "-"])
@pytest.mark.parametrize("gn, on", [(4, 0), (4, 5), (4, 4), (5, 4), (6, 4), (8, 4)])
def test_four_dashes_of_the_d_set_are_a_leader_before_a_number(c, gn, on, point):
    """4+ dots (`…` counts 3) or 4+ dashes, spaced or glued, at a line end or before a number
    (three are text, M561)."""
    run = lambda n: " ".join([c] * n)
    gold = f"Total {run(gn)} 12"
    out = f"Total {run(on)} 12" if on else "Total 12"
    assert least(gold, out, point, top=0) == 0


@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize(
    "a, b",
    [
        ("(1.70–1.72)", "(1.70-1.72)"),
        ("1.71 (1.70–1.72)", "1.71 (1.70-1.72)"),
        ("(1.70-1.72)", "(1.70–1.72)"),
    ],
)
def test_an_en_dash_and_a_hyphen_in_a_range_are_equal_in_the_page_and_in_a_cell(a, b, point):
    """The D-set fold in a range."""
    g = chain.tokens_of_gold(a)
    for out in (f"<p>{b}</p>", f"<table><tr><td>{b}</td></tr></table>"):
        assert chain.match(g, chain.tokens_of_output(out), point, 0)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("out", ["a — — — b c", "a ——— b c", "a - - - b c", "a --- b c", "a — b c"])
def test_a_mid_line_dash_run_is_content_not_a_leader(out, point):
    """Three dashes between two words are text (four are a leader: M561)."""
    assert least("a b c", out, point, top=0) is None


@pytest.mark.parametrize("point, cost", [("Text", 1), ("Cased", 0), ("Words", 0)])
def test_a_gold_plain_digit_against_a_raised_digit_costs_one_at_text_only(point, cost):
    """Spaced and glued leaders at a line or cell end."""
    assert least("Smith1", "Smith<sup>1</sup>", point) == cost


def _left_heading(gold, cell):
    from omni_parse_bench.reading import views

    from omni_parse_bench.scorers.unit_tests import table_cells

    page = views.html(
        f"<table><tr><th>Station</th><th>P</th></tr><tr><td>{cell}</td><td>3.12</td></tr><tr><td>Other</td><td>1</td></tr></table>"
    )
    return table_cells.table_cell(table_cells.TableCell("3.12", {"left_heading": gold}, 0), page)[0]


def test_a_whole_cell_left_heading_frees_the_gold_trailing_dots():
    """A locator frees a run of dots that ends it, of any length, on the gold's side as on the
    page's (M565)."""
    assert _left_heading("Hettinger...", "Hettinger")


@pytest.mark.parametrize("cell", ["Hettinger....", "Hettinger\u2026.", "Hettinger . . . .", "Hettinger ...."])
def test_a_run_of_four_dots_ending_the_output_left_heading_is_free(cell):
    """A leader run at the end of a relation text of the output is layout."""
    assert _left_heading("Hettinger", cell)


@pytest.mark.parametrize(
    "cell", ["Hettinger.", "Hettinger..", "Hettinger...", "Hettinger\u2026", "Hettinger . . ."]
)
def test_one_to_three_dots_ending_the_output_left_heading_are_free_in_a_locator(cell):
    assert _left_heading("Hettinger", cell)


def test_a_four_dot_leader_in_a_left_heading_is_free():
    from omni_parse_bench.reading import views

    from omni_parse_bench.scorers.unit_tests import table_cells

    page = views.html(
        "<table><tr><th>Station</th><th>P</th></tr><tr><td>Hettinger....</td><td>3.12</td></tr></table>"
    )
    assert table_cells.table_cell(table_cells.TableCell("3.12", {"left_heading": "Hettinger"}, 0), page)[0]


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_mid_text_underscore_run_is_one_token(point):
    """Gold '__' (two tokens) against a page run of eight is one substitution and one deletion, so
    2. From Cased on a gold fill run (three or more underscores between blanks) reads as absent
    (1.11.1), so a gold run of eight against a page '__' costs only the page's '__': 1."""
    assert least("a __ b", "a ________ b", point) == 2
    assert least("a ________ b", "a __ b", point) == (2 if point == "Text" else 1)
    assert least("a ________ b", "a ________ b", point) == 0
    assert least("a ________ b", "a _________ b", point) == 0


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("__", "________"),
        ("__ 5", "________ 5"),
        ("5 __", "5 ________"),
        ("a __", "a ________"),
        ("__ a", "________ a"),
        ("a __ b", "a ________ b"),
    ],
)
def test_underscores_are_never_leaders_the_run_is_one_token(gold, out, point):
    """Leaders are dots and D-set dashes only; a run of underscores is ONE token, never dropped,
    at the start, the end, before a number or alone: gold '__' (two '_' tokens) against the run is a
    substitution and a deletion, 2."""
    assert least(gold, out, point) == 2
    assert least(out, out, point) == 0


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_real_double_low_line_is_no_run_token(point):
    """The run token is its own character; a real U+2017 in the gold or on the page is an ordinary
    character, as before."""
    assert least("a ‗ b", "a ________ b", point) != 0
    assert least("a ________ b", "a ‗ b", point) != 0
    assert least("a ‗ b", "a ‗ b", point) == 0
    assert least("a ‗ b", "a b", point) == least("a ‗ b", "a b", point, top=5)


@pytest.mark.parametrize("point", ["Text", "Words"])
@pytest.mark.parametrize("real", ["\u2581", "\u2017", "\ue010"])
def test_no_real_character_is_read_as_an_underscore_run(real, point):
    """A real ▁ (sentencepiece, bar charts), U+2017 or a private-use character in the text is no
    run token."""
    gold, page = f"a {real} b", "a ________ b"
    # The reader drops a private-use character, so its gold is `a b`, and a page run is free layout
    # at Words
    assert least(gold, page, point) != 0 or (real == "\ue010" and point == "Words")
    assert least(gold, f"a {real} b", point) == 0 or real == "\ue010"
    assert least("a b \u2581\u2581\u2581 c", "a b \u2581\u2581\u2581 c", point) == 0
    assert least("a b \u2581\u2581\u2581 c", "a b c", point) != 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("gold", ["0,0295) cor", "0,0295)", "p = 0,0295)"])
def test_a_decimal_comma_number_inside_an_open_bracket_is_one_number(gold, point):
    """A gold ending with ')' whose number sits inside a '(' on the page; `0,0295` is a
    decimal comma, not the list 0, 0295."""
    assert (
        least(gold, "(p = 0,0295) cor", point, top=0) == 0
        if point != "Cased"
        else least(gold, "(p = 0,0295) cor", point) == 0
    )


def test_a_number_content_with_a_trailing_paren_is_found_inside_a_bracket():
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import runners as R

    from omni_parse_bench.scorers.unit_tests import text_claims

    claim = text_claims.Present(text_claims.Number("0,0295)"))
    assert R.present(claim, views.html("<p>(p = 0,0295) cor</p>"))[0]
    assert R.present(
        text_claims.Present(text_claims.Number("0,0295)")),
        views.html("<p><em>(p = 0</em>,<em>0295) cor</em></p>"),
    )[0]


@pytest.mark.parametrize("point", ["Text", "Words"])
def test_a_star_run_sharing_a_line_with_text_is_content(point):
    """Only a line of nothing but 3+ asterisks is a thematic break."""
    for gold, out in (("a *** b", "a b"), ("*** X", "X"), ("a ***", "a")):
        assert least(gold, out, point, top=2) is None  # the three stars cost three edits at least
        assert least(gold, out, point, top=4) is not None
    assert least("a *** b", "a *** b", point) == 0


def test_a_line_of_only_asterisks_is_a_thematic_break():
    g = chain.tokens_of_gold("*****")
    assert [t for t in g if t.text.strip()] == []
    assert [t for t in chain.tokens_of_output("<p>*****</p>") if t.text.strip()] == []
    assert chain.match(
        chain.tokens_of_gold("Name"),
        chain.tokens_of_output("<p>Name</p><p>***</p>"),
        "Words",
        0,
    )
