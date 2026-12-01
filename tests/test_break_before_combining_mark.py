"""A line break before a combining mark (Mn/Mc) is the same extraction artefact as a blank before one
(test_blank_before_combining_mark.py): the mark rejoins its base from Cased on, on the gold side as
on the page side. A gold must match itself: gold `a<LF><U+0308>` (and the spacing accent `a<LF><U+00A8>`,
which the Text fold reads as the combining mark) is the page `a<LF><U+0308>`. space_charged."""

import pytest

from omni_parse_bench import chain, switches

M = "̈"


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize("text", [f"a\n{M}", "a\n¨", "Z\n´", "e\n¯", f"a \n{M}", f"a\n {M}"])
@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
def test_a_gold_with_a_break_before_a_mark_matches_itself(text, point):
    assert at(text, f"<p>{text}</p>", point)


# the shrunk example, every spacing accent and the combining mark, as explicit rows (no seed to find them)
@pytest.mark.parametrize("accent", ["\u00a8", "\u00af", "\u00b4", "\u00b8", "\u0308"])
@pytest.mark.parametrize("base", ["a", "e", "Z"])
@pytest.mark.parametrize("point", ["Id", "Text", "Cased", "Words"])
def test_a_gold_with_a_break_before_each_accent_matches_itself(accent, base, point):
    gold = f"{base}\n{accent}"
    assert at(gold, f"<p>{gold}</p>", point)


@pytest.mark.parametrize("gold, out", [
    (f"a\n{M}", "<p>ä</p>"),
    (f"a\n{M}", f"<p>a {M}</p>"),
    (f"a\n{M}", f"<p>a<br>{M}</p>"),
    (f"a {M}", f"<p>a<br>{M}</p>"),
    (f"a\n{M} x", f"<p>a {M} x</p>"),
])
def test_a_break_and_a_blank_before_a_mark_read_alike(gold, out):
    assert at(gold, out, "Cased") and at(gold, out, "Words")


def test_text_still_counts_the_edit():
    assert not at(f"a\n{M}", "<p>ä</p>", "Text", 0)


@pytest.mark.parametrize("gold, out", [
    (f"a\n{M}", f"<p>e\n{M}</p>"),     # another base
    (f"a\n{M}", "<p>a</p>"),           # the mark is missing
    ("ab\nc", "<p>ab̈c</p>"),     # a mark the gold does not have
])
def test_the_neighbouring_things_still_fail(gold, out):
    assert not at(gold, out, "Cased") and not at(gold, out, "Words")


def test_default_configuration_is_unchanged():
    # switches off: the scorer of 1.9.0 compares the characters; a gold matches itself, the precomposed
    # letter is another text
    with switches.set_all(False):
        assert at(f"a\n{M}", f"<p>a\n{M}</p>", "Cased")
        assert not at(f"a\n{M}", "<p>ä</p>", "Cased")
