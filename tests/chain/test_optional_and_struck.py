"""Struck-through optional text and single-reading invariants (A1, A2, D2, D3; laws.md
"Skippable cells never break a match", "Struck maths is optional")."""

import pytest
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.chain.cell_build import build
from omni_parse_bench.chain.core import WORDS
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import repeat, schema, table_cells, text_claims

STRUCK = ["<s>Ann Le</s>", "<strike>Ann Le</strike>", "<del>Ann Le</del>", "A̶n̶n̶ L̶e̶"]


def _present(gold: str, page: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, k)), views.html(page))[0]


def _latex(claim: str, page: str) -> bool:
    return text_claims.present(schema.Present(schema.Latex(claim)), views.html(f"<p>{page}</p>"))[0]


def _cells(html: str, *, drop_struck: bool = False):
    doc = reader.read(html)
    return build.cells(doc.tokens, WORDS, gold=False, struck_gone=drop_struck)


# --- Cell.struck population


def test_partial_word_struck_marks():
    got = [(c.sym, c.struck) for c in _cells("<s>a</s>b")]
    assert got == [("a", True), ("b", False)]
    assert [(c.sym, c.struck) for c in _cells("<s>a</s>b", drop_struck=True)] == [("b", False)]


def test_math_struck_marks():
    got = [(c.sym, c.struck) for c in _cells(r"$\sout{x}y$")]
    assert got == [("x", True), ("y", False)]
    assert [(c.sym, c.struck) for c in _cells(r"$\sout{x}y$", drop_struck=True)] == [("y", False)]


def test_partial_qty_struck_marks():
    got = [(c.sym, c.struck) for c in _cells("<s>12</s>3")]
    assert got == [("1", True), ("2", True), ("3", False)]
    assert [(c.sym, c.struck) for c in _cells("<s>12</s>3", drop_struck=True)] == [("3", False)]
    got_sep = [(c.sym, c.struck) for c in _cells("<s>1</s>,000")]
    assert got_sep == [("1", True), (",", False), ("0", False), ("0", False), ("0", False)]


def test_whole_qty_struck_marks():
    got = [(c.sym, c.struck) for c in _cells("<s>$5</s>")]
    assert got == [("$", True), ("5", True)]
    assert _cells("<s>$5</s>", drop_struck=True) == []


# --- Single-reading invariants (one reading; struck sites are optional)


def test_a_plain_page_is_its_own_text():
    page = chain.tokens_of_output("a plain line")
    assert "".join(t.text for t in page) == "a plain line"


def test_a_struck_run_is_a_site_of_the_one_reading():
    page = chain.tokens_of_output("keep <s>gone</s> this")
    assert "gone" in "".join(t.text for t in page)
    assert chain.match(chain.tokens_of_gold("keep this"), page, chain.CASED)


def test_a_math_span_is_read_as_the_text_it_draws():
    page = chain.tokens_of_output("see $x_1$ here")
    assert all(t.math for t in page if t.text in ("x", "1"))
    assert chain.match(chain.tokens_of_gold("x₁"), page, chain.CASED)


def test_a_page_of_maths_with_no_struck_run_has_no_second_reading():
    for page in ("<p>$a-b$</p>", "<p>$a–b$</p>", "<p>$x^2 + y$</p>"):
        assert getattr(chain.tokens_of_output(page), "bare", None) is None, page




def test_a_struck_term_of_a_maths_span_is_an_optional_site_of_the_one_reading():
    page = "$a+\\sout{b}+c$"
    assert _latex("a+c", page) and _latex("a+b+c", page)
    assert _latex("xy", "$x\\sout{a{b}c}y$")


def test_a_struck_character_is_read_as_its_own_form_or_left_out_never_as_another_form():
    """Laws :76 (an optional site is read or skipped): a struck lowered `2` is not a raised one."""
    struck_low = "x<sub><s>2</s></sub>"
    assert not _latex("x²", struck_low) and not _latex("x^2", struck_low)
    assert _latex("x_2", struck_low) and _latex("x", struck_low)


# --- Struck-through optional text across text-family tests


@pytest.mark.parametrize("struck", STRUCK)
def test_a_gold_passes_the_page_with_the_struck_text_and_without_it(struck):
    assert _present("Name: Ann Lee", f"<p>Name: {struck} Ann Lee</p>")
    assert _present("Name: Ann Lee", "<p>Name: Ann Lee</p>")
    assert _present("Name: Ann Lee", f"<p>Name: Ann Lee {struck}</p>")
    assert _present("Name: Ann Lee", f"<p>{struck} Name: Ann Lee</p>")


@pytest.mark.parametrize("struck", STRUCK)
def test_a_gold_that_holds_the_struck_text_passes_the_page_with_it(struck):
    assert _present("Name: Ann Le Ann Lee", f"<p>Name: {struck} Ann Lee</p>")


def test_struck_text_in_the_middle_of_a_line_and_in_a_number():
    assert _present("Total 40 units", "<p>Total <s>35</s> 40 units</p>")
    assert _present("Total 40 units", "<p>Total <del>3 5</del><b></b> 40 units</p>")
    assert _present("Total 40 units", "<p>Total 40 <s>35 units</s> units</p>")


def test_what_is_not_struck_is_still_compared():
    assert not _present("Name: Ann Lee", "<p>Name: <s>Ann Le</s> Ann Lea</p>")
    assert not _present("Total 42", "<p>Total <s>40</s> 41</p>")
    assert _present("Total 41", "<p>Total <s>40</s> 41</p>")


def test_a_page_that_only_strikes_the_claim_still_holds_it_on_the_printed_reading():
    assert _present("Ann Lee", "<p><s>Ann Lee</s></p>")


def test_absent_is_the_negation_of_present_so_it_sees_a_struck_copy():
    t = schema.Absent(schema.Text("Ann Lee at 12 Main Street", 0))
    assert text_claims.absent(t, views.html("<p>Ann Lee at 12 Main Street</p>"))[0] is False
    assert text_claims.absent(t, views.html("<p>Ann Lee at 12 <s>Main Street</s> Bob</p>"))[0] is False
    assert text_claims.absent(t, views.html("<p><s>Ann Lee at 12 Main Street</s> Bob</p>"))[0] is False
    assert text_claims.absent(t, views.html("<p>A̶n̶n̶ Lee at 12 Main Street</p>"))[0] is False
    assert text_claims.absent(t, views.html("<p>Ann Lee at 12 Main</p>"))[0] is True


def test_repeat_counts_either_reading_of_the_struck_copies():
    page = views.html("<p>Ann Lee</p><p><s>Ann Lee</s></p>")
    assert repeat.repeat(repeat.Repeat(schema.Text("Ann Lee", 0), 1), page)[0]
    assert repeat.repeat(repeat.Repeat(schema.Text("Ann Lee", 0), 2), page)[0]
    assert not repeat.repeat(repeat.Repeat(schema.Text("Ann Lee", 0), 3), page)[0]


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
    assert [t.text for t in out if "strike" in t.markup and t.cls == chain.WORD] == ["b", "AB"]


def test_inserting_struck_text_anywhere_keeps_a_passing_text_claim_passing():
    gold = "Total due: 40 USD by Monday"
    words = gold.split(" ")
    for i in range(len(words) + 1):
        for struck in ("<s>extra 9</s>", "<del>40</del>", "<strike>Total due</strike>"):
            page = " ".join(words[:i] + [struck] + words[i:])
            with witness_check(locals()):
                assert _present(gold, f"<p>{page}</p>"), page
            with witness_check(locals()):
                assert _present(gold, f"<table><tr><td>{page}</td></tr></table>"), page


@pytest.mark.parametrize("gold, k", [("abc", 0), ("ac", 0), ("abc", 1), ("abd", 1)])
def test_only_the_struck_characters_of_a_word_are_optional(gold, k):
    assert _present(gold, "<p>a<s>b</s>c</p>", k)


def test_a_struck_letter_is_no_other_letter():
    assert not _present("axc", "<p>a<s>b</s>c</p>", 0)


def test_a_blank_before_a_struck_run_is_drawn_and_is_not_skipped_with_it():
    assert not _present("Smith", "<p>Smi <del>x</del>th</p>", 0)
    assert _present("Smith", "<p>Smi <del>x</del>th</p>", 1)


# --- Struck word before a bracketed index


@pytest.mark.parametrize("overlay", ["\u0335", "\u0336"])
@pytest.mark.parametrize("claim", ["bcd[]", "new URL[]", "a[x]"])
def test_a_strike_overlay_after_every_letter_changes_no_verdict_of_a_bracketed_index(claim, overlay):
    """A vendor that draws a strikethrough with combining marks has still written the words."""
    page = "".join(c + (overlay if c.isalnum() else "") for c in claim)
    assert _present(claim, f"<p>{page}</p>")


@pytest.mark.parametrize("claim", ["a[]", "a[x]"])
def test_a_struck_word_and_the_bracket_after_it_read_as_the_plain_page_does(claim):
    assert _present(claim, f"<p><s>{claim[0]}</s>{claim[1:]}</p>") == _present(claim, f"<p>{claim}</p>")


