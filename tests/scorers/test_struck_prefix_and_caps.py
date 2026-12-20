"""Verdict pins for struck prefixes in `ops.opens_with` and bounded-cost caps in `headings` and `table_cells`.

Laws pinned:
- `docs/scoring/laws.md#skippable-cells-never-break-a-match`
- `docs/scoring/laws.md#a-heading-or-an-item-begins-after-its-marker`
- `docs/scoring/heading_levels.md`
- `docs/scoring/list_markers.md`
- `docs/scoring/table_cell.md`
"""

from omni_parse_bench import page
from omni_parse_bench.scorers.unit_tests import headings, list_markers, table_cells


def test_heading_levels_skips_struck_prefix():
    """A struck run before a heading's text is skippable
    (`docs/scoring/laws.md#skippable-cells-never-break-a-match`,
    `docs/scoring/laws.md#a-heading-or-an-item-begins-after-its-marker`)."""
    claim = headings.HeadingLevels(("Intro", "Details"), (0, 1))
    ok, why = headings.heading_levels(claim, page.read("<h1><s>Draft</s> Intro</h1><h2>Details</h2>"))
    assert ok, why
    ok_del, why_del = headings.heading_levels(
        claim, page.read("<h1><del>Draft</del> Intro</h1><h2>Details</h2>")
    )
    assert ok_del, why_del
    # Non-struck words before the heading still fail.
    bad, _ = headings.heading_levels(claim, page.read("<h1>Draft Intro</h1><h2>Details</h2>"))
    assert not bad


def test_list_markers_skips_struck_prefix():
    """A struck run before a list item's text is skippable
    (`docs/scoring/laws.md#skippable-cells-never-break-a-match`,
    `docs/scoring/laws.md#a-heading-or-an-item-begins-after-its-marker`)."""
    claim = list_markers.ListMarkers(("First item", "Second item"))
    ok, why = list_markers.list_markers(
        claim, page.read("<ol><li><s>Old</s> First item</li><li>Second item</li></ol>")
    )
    assert ok, why
    # Non-struck words before the item still fail.
    bad, _ = list_markers.list_markers(
        claim, page.read("<ol><li>Old First item</li><li>Second item</li></ol>")
    )
    assert not bad


def test_heading_levels_many_identical_headings_bounded():
    """Capping per-gold candidate lists to `len(wants)` preserves pass/fail verdicts and reasons on pages with
    many identical headings (`docs/scoring/heading_levels.md`)."""
    html = "<h1>Intro</h1>" * 200 + "<h1>Details</h1>" * 200
    claim_same = headings.HeadingLevels(("Intro", "Details"), (0, 0))
    ok, why = headings.heading_levels(claim_same, page.read(html))
    assert ok, why

    claim_order = headings.HeadingLevels(("Intro", "Details"), (0, 1))
    bad, reason = headings.heading_levels(claim_order, page.read(html))
    assert not bad
    assert "h1" in reason


def test_table_cell_diagnostic_cap_preserves_verdict():
    """Gating `_edits_needed` on `WHY_LIMIT` for non-heading relations preserves verdicts on large tables
    (`docs/scoring/table_cell.md`)."""
    rows = "".join(f"<tr><td>Item</td><td>Wrong {i}</td></tr>" for i in range(table_cells.WHY_LIMIT + 15))
    html = f"<table>{rows}</table>"
    claim_fail = table_cells.TableCell("Item", {"right": "Expected"}, 0)
    ok, why = table_cells.table_cell(claim_fail, page.read(html))
    assert not ok
    assert "cells don't match" in why

    # A matching row past WHY_LIMIT still passes.
    html_pass = f"<table>{rows}<tr><td>Item</td><td>Expected</td></tr></table>"
    ok_pass, why_pass = table_cells.table_cell(claim_fail, page.read(html_pass))
    assert ok_pass, why_pass
