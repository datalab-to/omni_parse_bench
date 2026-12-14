"""Struck-through text is optional in every text-family test: text inside `<s>`,
`<strike>`, `<del>` or written with a strike overlay (U+0335, U+0336) may be present or absent in the output.
A gold `Name: Ann Lee` passes `Name: <s>Ann Le</s> Ann Lee` and `Name: Ann Lee`; a gold that holds the
struck text passes an output with it. A repeat count is the count of either reading (as printed, or
without the struck copies),
and absent negates present. The format
family still tests the strike as a mark."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, runners, table_cells, text_claims

STRUCK = ["<s>Ann Le</s>", "<strike>Ann Le</strike>", "<del>Ann Le</del>", "A̶n̶n̶ L̶e̶"]


def present(gold: str, page: str, k: int = 0) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, k)), views.html(page))[0]


@pytest.mark.parametrize("struck", STRUCK)
def test_a_gold_passes_the_page_with_the_struck_text_and_without_it(struck):
    assert present("Name: Ann Lee", f"<p>Name: {struck} Ann Lee</p>")
    assert present("Name: Ann Lee", "<p>Name: Ann Lee</p>")
    assert present("Name: Ann Lee", f"<p>Name: Ann Lee {struck}</p>")
    assert present("Name: Ann Lee", f"<p>{struck} Name: Ann Lee</p>")


@pytest.mark.parametrize("struck", STRUCK)
def test_a_gold_that_holds_the_struck_text_passes_the_page_with_it(struck):
    assert present("Name: Ann Le Ann Lee", f"<p>Name: {struck} Ann Lee</p>")


def test_struck_text_in_the_middle_of_a_line_and_in_a_number():
    assert present("Total 40 units", "<p>Total <s>35</s> 40 units</p>")
    assert present("Total 40 units", "<p>Total <del>3 5</del><b></b> 40 units</p>")
    assert present("Total 40 units", "<p>Total 40 <s>35 units</s> units</p>")


def test_what_is_not_struck_is_still_compared():
    assert not present("Name: Ann Lee", "<p>Name: <s>Ann Le</s> Ann Lea</p>")
    assert not present("Total 42", "<p>Total <s>40</s> 41</p>")
    assert present("Total 41", "<p>Total <s>40</s> 41</p>")


def test_a_page_that_only_strikes_the_claim_still_holds_it_on_the_printed_reading():
    # either reading (D6): a positive claim passes on the printed reading,
    # so a claim made of struck text alone is found there
    assert present("Ann Lee", "<p><s>Ann Lee</s></p>")


def test_absent_is_the_negation_of_present_so_it_sees_a_struck_copy():
    # Absent reads the page as present does, so a struck copy the page prints is found
    t = text_claims.Present(text_claims.Text("Ann Lee at 12 Main Street", 0), absent=True)
    assert runners.present(t, views.html("<p>Ann Lee at 12 Main Street</p>"))[0] is False
    assert runners.present(t, views.html("<p>Ann Lee at 12 <s>Main Street</s> Bob</p>"))[0] is False
    assert runners.present(t, views.html("<p><s>Ann Lee at 12 Main Street</s> Bob</p>"))[0] is False
    assert runners.present(t, views.html("<p>A̶n̶n̶ Lee at 12 Main Street</p>"))[0] is False
    assert runners.present(t, views.html("<p>Ann Lee at 12 Main</p>"))[0] is True


def test_repeat_counts_either_reading_of_the_struck_copies():
    # either reading (c4232ee5, P10): the count of the page as printed (2) and of the page without
    # its struck copy
    # (1) are both the page's count; no other count is
    page = views.html("<p>Ann Lee</p><p><s>Ann Lee</s></p>")
    assert repeat.repeat(repeat.Repeat(text_claims.Text("Ann Lee", 0), 1), page)[0]
    assert repeat.repeat(repeat.Repeat(text_claims.Text("Ann Lee", 0), 2), page)[0]
    assert not repeat.repeat(repeat.Repeat(text_claims.Text("Ann Lee", 0), 3), page)[0]


def test_order_reads_through_a_struck_run():
    o = text_claims.Order("Ann Lee", "Bob Ray", 0)
    assert text_claims.order(o, views.html("<p>Ann <s>x y</s> Lee</p><p>Bob Ray</p>"))[0]
    assert text_claims.order(o, views.html("<p>Ann Lee</p><p>Bob <del>q</del> Ray</p>"))[0]
    assert not text_claims.order(o, views.html("<p>Bob Ray</p><p>Ann <s>x</s> Lee</p>"))[0]


def test_a_table_cell_reads_through_a_struck_run():
    t = table_cells.TableCell("Ann Lee", {}, 0)
    assert table_cells.table_cell(t, views.html("<table><tr><td><s>Anne</s> Ann Lee</td></tr></table>"))[0]
    assert table_cells.table_cell(t, views.html("<table><tr><td>Ann Lee</td></tr></table>"))[0]


def test_the_reader_marks_struck_tokens_and_the_format_family_still_sees_the_strike():
    out = chain.tokens_of_output("<p>a <s>b</s> c A̶B̶</p>")
    assert [t.text for t in out if "s" in t.markup and t.cls == chain.WORD] == ["b", "AB"]


def test_inserting_struck_text_anywhere_keeps_a_passing_text_claim_passing():
    gold = "Total due: 40 USD by Monday"
    base = "Total due: 40 USD by Monday"
    words = base.split(" ")
    for i in range(len(words) + 1):
        for struck in ("<s>extra 9</s>", "<del>40</del>", "<strike>Total due</strike>"):
            page = " ".join(words[:i] + [struck] + words[i:])
            assert present(gold, f"<p>{page}</p>"), page
            assert present(gold, f"<table><tr><td>{page}</td></tr></table>"), page
