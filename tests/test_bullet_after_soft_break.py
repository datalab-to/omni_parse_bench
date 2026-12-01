"""c3.4 item 3 (1117 ruling): a list bullet is free, as `verbatim.md` says of the region ("a bullet before a
space is not compared") and `reader.md` of switch `bullet_free` (a bullet glyph that starts a line of the
page, or of the gold, is free to leave out; one inside a line is text). A bullet that starts a line after a
SOURCE newline inside one paragraph (`• one\\n• two`, no blank line between the items) starts a line like
any other: the gold `one two` passes. Semantics kept exactly: the bullet is free to leave out, never
required (a gold that writes it passes a page that writes it; whether a gold's own bullet is free against a
bullet-less page is not touched here); a bullet glued to a word (`a•b`) or in mid-line (`one • two`) stays
text; `-`, `*`, `+`, `1)` markers stay page text."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def passes(gold: str, out: str) -> bool:
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(out)
    return all(chain.match(g, o, point, 0) for point in ("Cased", "Words"))


@pytest.mark.parametrize("glyph", ["•", "‣", "◦", "▪", "●"])
def test_a_bullet_after_a_source_newline_is_free(glyph):
    assert passes("one two", f"<p>{glyph} one\n{glyph} two</p>")
    assert passes("one two three", f"<p>{glyph} one\n{glyph} two\n{glyph} three</p>")


def test_the_bullet_less_gold_and_the_bulleted_gold_both_pass_the_bulleted_page():
    page = "<p>• one\n• two</p>"
    assert passes("one two", page)
    assert passes("• one\n• two", page)


def test_a_bullet_in_the_middle_of_a_line_or_glued_stays_text():
    assert not passes("one two", "<p>one • two</p>")
    assert not passes("ab", "<p>a•b</p>")
    assert not passes("a b", "<p>a•b</p>")
    assert not passes("one two", "<p>• one a\n• two</p>")  # other words still count
    assert passes("one • two", "<p>one • two</p>")
    assert not passes("one • two", "<p>one two</p>")


@pytest.mark.parametrize("marker", ["-", "*", "+"])
def test_other_markers_stay_page_text(marker):
    assert not passes("one two", f"<p>{marker} one\n{marker} two</p>")
    assert passes(f"one {marker} two", f"<p>{marker} one\n{marker} two</p>")


def test_a_wrong_word_still_fails():
    assert not passes("one three", "<p>• one\n• two</p>")
