"""Typed and drawn list markers (D1, D12; laws.md "Typed marker at the start of a content line",
"A list bullet is one bullet cell and never text")."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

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
