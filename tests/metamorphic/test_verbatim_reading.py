"""Relations of what a `verbatim` region and its anchors read (M242 to M246), on the chain reading `verbatim`
has now: the region is compared with case kept, a line to write on is no part of it, an anchor is a copy at
budget 0, a failed text claim names itself and its budget, and an anchor's copies are counted under the
folded reading (`verbatim_anchor_copies`)."""
from __future__ import annotations

from metamorphic.common import HOLDS, escaped, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import text_claims, verbatim

PAGE = "<p>Abstract</p><p>{}</p><h2>Introduction</h2>"


def region(content: str | None, written: str, md: int = 0) -> bool:
    """Whether the region between `Abstract` and `Introduction`, written as `written`, passes."""
    return passes(verbatim.Verbatim("Abstract", "Introduction", content, md), PAGE.format(escaped(written)))


@relation(HOLDS, domain="5 contents x 2 writings (as printed, in capitals) x 2 budgets (0, 1)")
def test_a_region_written_in_another_case_fails():
    """A region whose content is written in capitals fails, at any budget of one edit, while the region as
    printed passes: a region is compared with its case kept. [M242]
    Why it matters for a score: a verbatim region is the page's text as printed, so a system that changes the
    case of what the page leaves as printed has not left it."""
    for content in ("Results of the trial", "We study parsing", "Rent paid", "Fuel and tax", "Net units"):
        for md in (0, 1):
            assert region(content, content, md), content
            assert not region(content, content.upper(), md), (content, md)


@relation(HOLDS, domain="4 contents x 3 lines to write on (1, 4 and 6 underscores) x 2 sides (page, gold)")
def test_a_line_to_write_on_is_no_part_of_a_region():
    """A run of underscores that touches no word or number, written after the content in the region or in the
    gold's content, is not compared: the region passes with or without it, on either side. [M243]
    Why it matters for a score: a printed line to write on (a blank field's rule) is not text a system is
    expected to transcribe or to leave out."""
    for content in ("Results of the trial", "We study parsing", "Rent paid", "Fuel and tax"):
        for line in ("_", "____", "______"):
            assert region(content, f"{content} {line}"), (content, line)
            assert region(f"{content} {line}", content), (content, line)


@relation(HOLDS, domain="3 anchors x 4 pages (as printed, a letter changed in the start, in the end, both)")
def test_an_anchor_with_a_letter_changed_is_not_found():
    """A region whose start or end anchor is written with one letter changed fails: an anchor is a copy of
    its text at a word edge, with no edit to spend. [M244]
    Why it matters for a score: the region is where the page prints its anchors; a near copy of one is
    another place."""
    for content in ("Results of the trial", "We study parsing", "Rent paid"):
        test = verbatim.Verbatim("Abstract", "Introduction", content, 1)
        assert passes(test, f"<p>Abstract</p><p>{content}</p><h2>Introduction</h2>"), content
        for page in (f"<p>Abstrect</p><p>{content}</p><h2>Introduction</h2>",
                     f"<p>Abstract</p><p>{content}</p><h2>Introductian</h2>",
                     f"<p>Abstrect</p><p>{content}</p><h2>Introductian</h2>"):
            assert not passes(test, page), page


@relation(HOLDS, domain="4 texts x 2 budgets (0, 1), each on a page that does not hold the text")
def test_a_failed_text_claim_names_its_text_and_budget():
    """The reason a text claim fails names the first 60 characters of the text and the budget it was found
    within ("not found within k edits"). [M245]
    Why it matters for a score: a reviewer reads why a test failed from its reason, so it says what was
    looked for and how closely."""
    for text in ("Total due", "Account number", "Date of birth", "Place of birth"):
        for md in (0, 1):
            page = views.html("<p>Nothing relevant here</p>")
            ok, why = text_claims.found(text_claims.Text(text, md), page)
            assert not ok and repr(text) in why and f"not found within {md} edits" in why, (text, md, why)


@relation(HOLDS, domain="6 pages, an anchor counted in each")
def test_anchor_copies_are_counted_under_the_folded_reading():
    """The copies of an anchor in a page's text are counted at a word edge, in any case, with an underscore
    run that touches a letter kept (an identifier) and one that touches none read as a line to write on:
    `verbatim_anchor_copies` finds "token____" in "Set token____ now", "report" twice in "Report and REPORT",
    and "foo___bar" once. [M246]
    Why it matters for a score: a verbatim test's anchor must have exactly one copy, and this is the count a
    test's author is held to."""
    count = verbatim.verbatim_anchor_copies
    assert count("Set token____ now", "token____") == 1
    assert count("Set token now", "token____") == 0
    assert count("Report and REPORT", "report") == 2
    assert count("a foo___bar b", "foo___bar") == 1
    assert count("a foo bar b", "foo___bar") == 0
    assert count("Call ____init now", "____init") == 1


@relation(HOLDS, domain="4 texts x 3 bullets (•, ■ glued, ■ spaced) x 2 sides (bullet in the content, on the page)")
def test_a_bullet_opening_the_region_is_a_lists_mark_spaced_or_glued():
    """A bullet that opens the region, glued to its word (`•Measurement`) or spaced, is the list's mark: the
    region passes whichever side writes it, and a bullet inside a line stays content. [M272]
    Why it matters for a score: a gold that copies a printed bullet passes the page that prints it, as a gold
    without it does."""
    for text in ("Measurement Using the Model", "Optional filters", "Rent paid", "Net units"):
        for bullet in ("•", "■", "■ "):
            assert region(bullet + text, bullet + text), (bullet, text)
            assert region(text, bullet + text), (bullet, text)
            assert region(bullet + text, text), (bullet, text)
        assert not region(text.replace(" ", " ", 1), text.replace(" ", " •", 1)), text
