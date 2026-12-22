"""Typed and drawn list markers (D1, D12; laws.md "Typed marker at the start of a content line",
"A list bullet is one bullet cell and never text")."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from support.matching import collect_windows_reference

from omni_parse_bench import chain
from omni_parse_bench.chain import align, search
from omni_parse_bench.chain.cell_build.cell import Cells
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def _found(claim: str, html: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(claim, k)), views.html(html))[0]


@settings(deadline=None)
@given(
    marker=st.sampled_from(["\u2022 ", "1. ", "- ", "* "]),
    html=st.sampled_from(
        [
            "<p>one</p>",
            "<p>zero<br>one</p>",
            "<table><tr><td>one</td></tr></table>",
            "<h1>one</h1>",
        ]
    ),
)
def test_a_claim_marker_against_a_bare_line_costs_one_edit(marker, html):
    """A typed marker on a claim against a bare content line fails at k=0 and passes at k=1 (D12)."""
    claim = f"{marker}one"
    assert not _found(claim, html, 0)
    assert _found(claim, html, 1)


@pytest.mark.parametrize("claim", ["\u2022 one", "- one", "* one"])
def test_a_drawn_bullet_holds_a_typed_bullet_free(claim):
    assert _found(claim, "<ul><li>one</li></ul>", 0)


def test_a_numbered_marker_holds_its_numeral_exact_and_charges_one_per_closer():
    assert _found("1. one", "<ol><li>one</li></ol>", 0)
    assert not _found("1. one", "<ol><li>two</li></ol>", 0)
    assert not _found("1. one", '<ol start="2"><li>one</li></ol>', 0)
    assert not _found("1. one", '<ol start="2"><li>one</li></ol>', 1)
    assert not _found("1) one", "<ol><li>one</li></ol>", 0)
    assert _found("1) one", "<ol><li>one</li></ol>", 1)
    assert not _found("(1) one", "<ol><li>one</li></ol>", 1)
    assert _found("(1) one", "<ol><li>one</li></ol>", 2)


def test_fx_text_present_after_numbered_bullets_at_k1():
    """Reproduces `fx_text_present` after `fx_text_order` (`1.`, `2.`) at k=1: expanding `'j'` cells must
    not keep stale `group_bounds` and truncate the end of the page."""
    html = "<p>1. Introduction</p><p>2. Methods</p><p>Quarterly revenue rose 12% on the year.</p>"
    gold = chain.tokens_of_gold("Quarterly revenue rose 12% on the year.")
    out = views.html(html).tokens()
    assert chain.match(gold, out, chain.WORDS, 0)
    assert chain.match(gold, out, chain.WORDS, 1)


def test_numbered_markers_resets_all_cached_fields_to_fresh_build():
    """Every cached slot on the `Cells` returned by `numbered_markers` matches a fresh `Cells` build."""
    html = "<p>1. Introduction</p><p>2. Methods</p><p>Alpha beta.</p>"
    out = views.html(html).tokens()
    b = align.cells(out, chain.WORDS, gold=False)
    assert isinstance(b, Cells)
    b.signed_exp = (1,)
    b.dropped_exp = {0}
    b.has_unit_exp = True
    b.group_bounds = [0, len(b)]
    b.anchor_indices = {"dummy": []}

    for claim in ("Alpha beta.", "1. Introduction"):
        a = align.cells(chain.tokens_of_gold(claim), chain.WORDS, gold=True)
        derived = search.numbered_markers(a, b)
        assert derived is not b
        fresh = Cells(list(derived), derived.forks)
        for slot in Cells.__slots__:
            assert getattr(derived, slot) == getattr(fresh, slot), slot


# --- A numbered marker earlier on the page leaves a claim's marker matching where it stood

_NUMBERED_BEFORE = ["7. The mutual energy", "1. The", "7) The", "(7) The", "A. The", "77. The", "7. 8"]


@pytest.mark.parametrize("before", _NUMBERED_BEFORE)
@pytest.mark.parametrize("marker", ["-", "*", "\u2022"])
@pytest.mark.parametrize("tail", ["x 5", "Dec. 28, 1888", "5"])
def test_a_page_numbered_marker_before_leaves_a_claims_symbol_marker_found(before, marker, tail):
    # the repro: a claim that writes a number and a symbol marker is found after any numbered line
    claim = f"{marker} {tail}"
    page = f"<p>{before}</p><p>{claim}</p>"
    assert _found(claim, f"<p>{claim}</p>")
    assert _found(claim, page)
    assert _found(claim, f"<p>{before}</p><p>y</p><p>{claim}</p>")  # (a line between changes nothing)
    assert _found(claim, f"<p>{claim}</p><p>{before}</p>")  # (nor does one after it)


@pytest.mark.parametrize("before", _NUMBERED_BEFORE)
def test_a_numbered_marker_before_still_fails_what_differs(before):
    page = f"<p>{before}</p><p>- x 5</p>"
    assert not _found("- x 6", page)  # (a number is never edited)
    assert not _found("- x 5 y", page)
    assert not _found("- x 5", f"<p>{before}</p><p>x 5</p>")  # (the page lacks the marker: one edit)
    assert _found("- x 5", f"<p>{before}</p><p>x 5</p>", 1)


# A numbered marker that a claim with a number reads as characters shifts the window offsets; the bounds a
# spanning claim must cover are read in the same offsets, so a cell or line led by `7.` still holds its words.
@pytest.mark.parametrize("marker", ["7.", "12.", "(3)", "4)"])
@pytest.mark.parametrize("claim,other", [("x 5", "x 6"), ("Total 40", "Total 41")])
def test_a_spanning_claim_with_a_number_is_found_after_a_numbered_marker(marker, claim, other):
    from omni_parse_bench.scorers.unit_tests import table_cells

    def cell(gold, page):
        html = f"<table><tr><th></th><th>V</th></tr><tr><td>R</td><td>{page}</td></tr></table>"
        return table_cells.table_cell(
            table_cells.TableCell(gold, {"left": "R", "top_heading": "V"}, 0), views.html(html)
        )[0]

    assert cell(claim, f"{marker} {claim}")
    assert not cell(other, f"{marker} {claim}")  # a changed number still fails
    assert _found(claim, f"<p>{marker} {claim}</p>")
    assert not _found(other, f"<p>{marker} {claim}</p>")


# A marker after an image opens its paragraph's group, as its words do: a claim led by the marker is found.
@pytest.mark.parametrize("marker", ["3.", "(8)", "-", "•", "b)"])
@pytest.mark.parametrize(
    "page",
    [
        '<p><img alt="logo"></p><p>{m} Wind direction across</p>',
        '<table><tr><td><img alt="l"></td><td>{m} Wind direction across</td></tr></table>',
        '<p><img alt="logo"> {m} Wind direction across</p>',
    ],
)
def test_a_marker_after_an_image_stays_with_its_words(marker, page):
    html = page.format(m=marker)
    assert _found(f"{marker} Wind direction", html)
    assert not _found(f"{marker} Wind directions", html)  # a changed word still fails


@pytest.mark.parametrize(
    "gold_text,html,k",
    [
        # Page has marker `2.` followed by free optional/struck cells before the body word
        ("1. Alpha beta", "<ol><li>2. <s>noise</s> Alpha beta</li></ol>", 1),
        ("1. Alpha beta", "<p>2. <sup>1</sup> Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>2.  Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>Alpha beta</p>", 1),
        ("1. Alpha beta", "<p>1. <s>noise</s> Alpha beta</p>", 0),
        ("1. Alpha beta", "<p>1. <s>noise</s> Alpha beta</p>", 1),
    ],
)
def test_a_marker_claim_before_leading_free_cells_agrees_with_collecting_all_windows(
    gold_text: str, html: str, k: int
):
    """A marker claim facing leading free cells gives the same existence result as `collect_windows` (D12)."""
    gold_toks = chain.tokens_of_gold(gold_text)
    out_toks = chain.tokens_of_output(html)
    fast_hit = bool(chain.windows(gold_toks, out_toks, chain.WORDS, k, first=True))
    ref_hit = bool(collect_windows_reference(gold_toks, out_toks, chain.WORDS, k, first=True))
    assert fast_hit is ref_hit
