"""A `table_cell` relation text is a cell claim, and the law of a raised digit for the gold's plain digit
holds in it; a run of four or more dots ending the output's text is layout and free."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_cells as TC


def run(html, cell="5", relations=None, **kw):
    return TC.table_cell(TC.TableCell(cell, relations or {}, 0, **kw), views.html(html))[0]


def head(th):
    return f"<table><tr><th>{th}</th></tr><tr><td>5</td></tr></table>"


def group(td):
    return f"<table><tr><td rowspan=2>{td}</td><td>5</td></tr><tr><td>6</td></tr></table>"


@pytest.mark.parametrize(
    "th",
    [
        "Alleles (bp)<sup>1</sup>",
        "Alleles (bp) <sup>1</sup>",
        "Alleles (bp)$^{1}$",
        "Alleles (bp)\u00b9",
    ],
)
def test_a_raised_digit_glued_or_set_apart_is_the_gold_digit_in_a_heading(th):
    assert run(head(th), headings=("Alleles (bp) 1",))
    if "\u00b9" not in th and "$" not in th and " <sup>" not in th:
        assert run(head(th), headings=("Alleles (bp)",))
    assert not run(head(th.replace("1", "2").replace("\u00b9", "\u00b2")), headings=("Alleles (bp) 1",))


@pytest.mark.parametrize("td", ["Bi et al.<sup>16</sup>", "Bi et al. <sup>16</sup>", "Bi et al.<sup>6</sup>"])
def test_a_raised_number_is_the_gold_number_in_a_row_group(td):
    gold = "Bi et al. " + td.rsplit("<sup>", 1)[1].split("<")[0]
    assert run(group(td), row_groups=(gold,))
    assert not run(group(td), row_groups=("Bi et al. 7",))
    assert not run(group(td), row_groups=("Bi et al. 166",))


@pytest.mark.parametrize("tail", ["....", "\u2026.", " ....", " . . . .", " \u2026 ."])
def test_a_trailing_leader_run_is_free_in_a_relation_text(tail):
    page = f"<table><tr><td>Hettinger{tail}</td><td>5</td></tr></table>"
    assert run(page, relations={"left_heading": "Hettinger"})
    assert run(
        f"<table><tr><td>5</td></tr><tr><td>1 qualifying child{tail}</td></tr></table>",
        relations={"down": "1 qualifying child"},
    )


@pytest.mark.parametrize("tail", [".", "..", "...", ". . .", "\u2026"])
def test_one_to_three_dots_ending_a_relation_text_are_text(tail):
    page = f"<table><tr><td>Hettinger{tail}</td><td>5</td></tr></table>"
    assert not run(page, relations={"left_heading": "Hettinger"})


def test_the_cell_itself_keeps_its_dots():
    assert not run("<table><tr><td>5...</td></tr></table>", cell="5.")



def cell_only(td):
    return f"<table><tr><td>{td}</td></tr></table>"


@pytest.mark.parametrize("n", ["7", "40", "363", "1,240", "12.5"])
@pytest.mark.parametrize("mark", ["a", "f", "z"])
def test_a_footnote_letter_ending_a_number_cell_is_free(n, mark):
    assert run(cell_only(f"{n}<sup>{mark}</sup>"), cell=n)
    assert not run(cell_only(f"{n}<sup>{mark}</sup>"), cell=n + "1")


@pytest.mark.parametrize(
    "td,gold", [("1<sup>st</sup>", "1st"), ("3<sup>e</sup>", "3e"), ("363<sup>2</sup>", "363")]
)
def test_an_ordinal_ending_and_an_exponent_keep_their_reading(td, gold):
    assert run(cell_only(td), cell=gold) is (gold != "363")
