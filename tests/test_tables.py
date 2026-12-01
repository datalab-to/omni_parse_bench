# ruff: noqa: E501
from omni_parse_bench.tables import _grid

# A rowspan that a later colspan overlaps: e and h each declare 4 rows. Under the old reading the later colspan
# cut their rowspan to one row; since 09:35 (spec_decisions_v15.md:470) a cell goes to the first free slot of its
# row, the earlier cell keeps the slot it covers and "its rowspan is never cut short", so e and h keep 4 rows.
SPECS = [
    [("a", 4, 2, False), ("b", 4, 3, False), ("c", 4, 2, False)],
    [("d", 1, 1, False), ("e", 4, 3, False)],
    [("f", 2, 4, False), ("g", 1, 1, False), ("h", 4, 1, False)],
    [("i", 2, 3, False), ("j", 2, 1, False)],
]


def _neighbours(name: str) -> dict[str, list[str]]:
    t = _grid(SPECS)
    cell = next(c for c, x in t.text.items() if x == name)
    return {d: sorted(t.text[x] for x in getattr(t, d)[cell]) for d in ("up", "down", "left", "right")}


def test_a_malformed_span_grid_builds_instead_of_raising():
    # Spans that run past the last row used to index past the grid in `first`.
    assert _grid(SPECS) is not None


def test_a_span_a_later_colspan_overlaps_keeps_its_rows_and_has_the_grids_neighbours():
    # 09:35, spec_decisions_v15.md:470: "its rowspan is never cut short; 'colspan cuts rowspan short' is a defect"
    assert _neighbours("e") == {"up": [], "down": [], "left": ["d", "f"], "right": ["g", "i"]}
    assert _neighbours("h") == {"up": [], "down": [], "left": ["g", "i"], "right": ["i"]}
