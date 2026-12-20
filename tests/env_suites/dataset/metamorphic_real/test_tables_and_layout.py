"""Dataset-mode @every_real_test checks from test_tables_and_layout.py."""

from __future__ import annotations

from metamorphic.common import escaped, every_real_test, passes
from metamorphic.test_table_cells import CELLS_OF, SIDES, around, distinct, render, sided, stack

from omni_parse_bench import tables
from omni_parse_bench.reading import views

from ._helpers import run_meta


@every_real_test("table sides", note="each on its own 3 x 3 table, passing first")
def test_turning_a_real_neighbour_into_empty_or_end_fails_it(dataset_ctx, sample_pools):
    """A real table_cell test with a neighbor unlike its cell passes on a 3 x 3 table holding its cell
    in the middle and each neighbor's text beside it, and fails there once any one side's text is replaced
    by `{"empty": true}` or `{"end": true}`. [M94]
    Why it matters for a score: a real neighbor is content the page prints there."""
    pool = [t for t in sample_pools.cell if sided(t) and distinct(t)]

    def _check(t, _state) -> list[str]:
        p = t.params._replace(
            relations={k: t.params.relations[k] for k in sided(t)}, headings=(), section=None, row_groups=()
        )
        grid = [
            ["", p.relations.get("up", ""), ""],
            [p.relations.get("left", ""), p.cell, p.relations.get("right", "")],
            ["", p.relations.get("down", ""), ""],
        ]
        page = render(grid)
        if not passes(p, page):
            return [f"{t.id}:base"]
        errs: list[str] = []
        tb = tables.of(views.html(page))[0]
        blank = {s for s in sided(t) if tb.grid[CELLS_OF[s][0]][CELLS_OF[s][1]] in tb.blank}
        for side in sided(t):
            if side in blank:
                continue
            for flag in ("empty", "end"):
                shape = p._replace(
                    relations={k: v for k, v in p.relations.items() if k != side},
                    shapes={**p.shapes, side: flag},
                )
                if passes(shape, page):
                    errs.append(f"{t.id}:{side}:{flag}")
        pages = [
            page,
            render([*grid, ["", "zz", ""]]),
            render([r + ["zz"] for r in grid]),
            render([[("" if (a, b) == (0, 1) else x) for b, x in enumerate(r)] for a, r in enumerate(grid)]),
        ]
        for side in set(SIDES) - set(sided(t)) - set(p.shapes):
            for flag in ("empty", "end"):
                more = p._replace(shapes={**p.shapes, side: flag})
                for pg in pages:
                    if passes(more, pg) and not passes(p, pg):
                        errs.append(f"{t.id}:{side}:{flag}:adds_pass")
        return errs

    bad = run_meta(dataset_ctx, "table_neighbor_empty_or_end", pool, _check)
    assert not bad, f"{len(bad)} cases, e.g. {bad[:5]}"


@every_real_test("table sides", note="each on its own 3 x 3 table, passing first")
def test_a_real_neighbour_stacked_with_another_line_passes_but_not_joined_by_a_space(
    dataset_ctx, sample_pools
):
    """A real table_cell test with a neighbor unlike its cell still passes when every neighbor is stacked
    (`<br>`) with another line, and fails when joined by a space. [M184]
    Why it matters for a score: a neighbor that shares a cell with another row's value is read as its own."""
    pool = [t for t in sample_pools.cell if sided(t) and distinct(t)]

    def _check(t, _state) -> list[str]:
        if any("\n" in t.params.relations[k] for k in sided(t)):
            return []
        p = t.params._replace(
            relations={k: t.params.relations[k] for k in sided(t)}, headings=(), section=None, row_groups=()
        )
        guarded = p.max_diffs == 0 or all(any(ch.isdigit() for ch in x) for x in p.relations.values())
        if not passes(p, around(escaped(p.cell), {k: escaped(x) for k, x in p.relations.items()})):
            return [f"{t.id}:base"]
        errs: list[str] = []
        touch = {"up": True, "down": False}
        for first in (True, False):
            for sep in ("<br>", " "):
                page = around(
                    escaped(p.cell), {k: stack(x, touch.get(k, first), sep) for k, x in p.relations.items()}
                )
                if sep == "<br>" and not passes(p, page):
                    errs.append(f"{t.id}:stacked:{first}")
                if sep == " " and guarded and passes(p, page):
                    errs.append(f"{t.id}:joined:{first}")
        for k in touch:
            if guarded and k in p.relations:
                page = around(
                    escaped(p.cell),
                    {
                        j: stack(x, touch[j] != (j == k) if j in touch else True)
                        for j, x in p.relations.items()
                    },
                )
                if passes(p, page):
                    errs.append(f"{t.id}:far_line:{k}")
        return errs

    bad = run_meta(dataset_ctx, "table_neighbor_stacked", pool, _check)
    assert not bad, f"{len(bad)} cases, e.g. {bad[:5]}"
