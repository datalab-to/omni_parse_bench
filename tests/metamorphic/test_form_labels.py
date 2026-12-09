# ruff: noqa: E501
"""Relations of the blank-field test (`present` with `blank_after`) on how a form prints its labels: a symbol printed on the
line (M380, M381) and paragraphs in one cell (M382, M383)."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests.text_claims import Present, Text

NAMES = ["Code postal", "Commune", "Ville", "Pays", "Motif", "Usage", "Adresse", "Telephone"]
VALUES = ["38610", "Gieres", "travaux", "Paris", "0612"]
FILLERS = ["Vu les pieces", "Oui", "Note", "Section 2", "Remplir en majuscules"]
SYMBOLS = ["*", "**"]


def blank(label: str, stops: list[str]) -> Present:
    return Present(Text(label, 0), True, None, tuple(Text(s, 0) for s in stops))


@relation(HOLDS, domain="2 field names out of 8, a `*` or `**` after each stop, in the page and the gold, the page only, or neither (not the gold only)", pool=None)
@given(st.permutations(NAMES).map(lambda p: p[:3]), st.sampled_from(SYMBOLS), st.booleans(), st.booleans(), st.sampled_from(VALUES))
def test_a_symbol_printed_after_a_stop_reads_the_same_on_both_sides(names, sym, gold_star, page_star, value):
    """A blank-field test's verdict does not depend on whether the gold's stops and the page's labels both write a symbol
    (`*`) after the field name, the page only, or neither: a page whose next field is `Code postal* : 38610` passes a field
    left blank above it, whichever way the stop is written. [M380]
    Why it matters for a score: a form marks required fields with `*`; the page copies it, the gold may or may not."""
    label, stop, other = names
    if gold_star and not page_star:
        return    # a stop the gold writes with a symbol the page does not print is another text
    mark = sym if page_star else ""
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : ____________</p><p>{stop}{mark} : {value} {other}{mark} : {value}</p>"
    assert passes(blank(label + " :", stops), page), (stops, page)


@relation(HOLDS, domain="2 field names out of 8 with a `*` after each, a value written after the field's own label", pool=None)
@given(st.permutations(NAMES).map(lambda p: p[:3]), st.sampled_from(SYMBOLS), st.booleans(), st.sampled_from(VALUES))
def test_a_value_after_the_label_still_fails_whatever_the_symbols(names, sym, gold_star, value):
    """The same test fails when the field's own label is followed by a value, however the stops are written. [M381]
    Why it matters for a score: reading `*` as part of the text must not make a filled field read as blank."""
    label, stop, other = names
    stops = [stop + (sym if gold_star else "") + " :", other + (sym if gold_star else "") + " :"]
    page = f"<p>{label} : {value}</p><p>{stop}{sym} : x {other}{sym} : y</p>"
    assert not passes(blank(label + " :", stops), page), (stops, page)


def cell(*paragraphs: str) -> str:
    return "<table><tr><td>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</td></tr></table>"


def flat(*paragraphs: str) -> str:
    return "".join(f"<p>{p}</p>" for p in paragraphs)


@relation(HOLDS, domain="0-2 filler paragraphs before and after a label paragraph, with a blank or filled field, in one cell or not", pool=None)
@given(st.lists(st.sampled_from(FILLERS), max_size=2), st.lists(st.sampled_from(FILLERS), max_size=2), st.sampled_from(["", "____", "travaux"]))
def test_paragraphs_in_a_cell_judge_a_label_as_the_same_paragraphs_outside_one(before, after, value):
    """A blank-field test over a label that is its own paragraph gives the same verdict whether its paragraphs stand in
    one table cell or outside a table, whatever the paragraphs before it and the value after it. [M382]
    Why it matters for a score: a form cell with several lines is one cell of the table, not one line of text."""
    test = blank("Motif :", ["Usage :"])
    paras = [*before, "Motif :" + (f" {value}" if value else ""), *after, "Usage : x"]
    assert passes(test, flat(*paras)) == passes(test, cell(*paras)), paras


@relation(HOLDS, domain="a label paragraph with a filler paragraph before it in a cell, and a value in the label's own paragraph or the next one", pool=None)
@given(st.sampled_from(FILLERS), st.sampled_from(VALUES), st.booleans())
def test_a_value_in_the_cell_after_the_label_still_fails(filler, value, own_line):
    """The same test fails when a value follows the label on its own line or in the next paragraph of its cell. [M383]
    Why it matters for a score: separate lines must not hide a value the output invented."""
    test = blank("Motif :", ["Usage :"])
    paras = [filler, f"Motif : {value}", "Usage : x"] if own_line else [filler, "Motif :", value, "Usage : x"]
    assert not passes(test, cell(*paras)), paras
