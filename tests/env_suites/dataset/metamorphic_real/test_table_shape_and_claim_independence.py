"""Dataset-mode @every_real_test checks from test_table_shape_and_claim_independence.py."""

from __future__ import annotations

import itertools
import re

from metamorphic.common import every_real_test
from metamorphic.test_headings import heading_ok
from metamorphic.test_table_shape_and_structure import grid, list_ok, ratio_ok
from support.answers import answer

from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import runners, schema, table_shape

from ._helpers import run_meta


@every_real_test(
    {"M448": "heading tests", "M449": "heading tests", "M450": "heading tests"},
    note="every real test passes on a decoy copy of each heading written before its own page, in upper "
    "case, and behind a section number",
)
def test_every_real_heading_test_reads_copies_and_folds(dataset_ctx, sample_pools):
    """Every real heading_levels test passes on its own headings in upper case, behind a section
    number where it has no marker of its own, and on the same page with a copy of each heading at
    level 6 written before it; a gold with one depth fails when one heading moves a level. [M448, M449, M450]
    Why it matters for a score: over the dataset's own tests."""

    def _check(t, _state) -> list[str]:
        w, d = t.params.headings, t.params.depths
        cased = [
            s.upper() if s.upper().lower() == s.lower() and not re.search(r"\d\s?[^\W\d_]", s) else s
            for s in w
        ]
        page = "".join(
            f"<h{1 + x}>{'3.2 ' if s[:1].isalpha() and not re.match(r'[A-Z]{3}\b', s) else ''}{c} "
            f"and more</h{1 + x}>"
            for s, c, x in zip(w, cased, d, strict=True)
        )
        decoys = "".join(f"<h6>{s}</h6>" for s in w[:3])
        errs: list[str] = []
        if not (heading_ok(w, d, page) and (len(set(d)) < 2 or heading_ok(w, d, decoys + page))):
            errs.append(t.id)
        if len(set(d)) == 1 and len(w) > 1:
            moved = "".join(f"<h{2 if i == 0 else 1}>{s}</h{2 if i == 0 else 1}>" for i, s in enumerate(w))
            if heading_ok(w, d, moved):
                errs.append(f"{t.id}:moved")
        return errs

    bad = run_meta(dataset_ctx, "heading_copies_and_folds", sample_pools.headings, _check)
    assert not bad, f"{len(bad)} real heading tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M451": "list tests", "M452": "list tests"},
    note="every real test passes its numbered lines, and fails them reversed and with a bullet on one item",
)
def test_every_real_list_test_reads_order_and_numbers(dataset_ctx, sample_pools):
    """Every real list_markers test passes its items as numbered lines, and fails them in reverse
    order and with a bullet instead of one item's number. [M451, M452]
    Why it matters for a score: over the dataset's own tests."""

    def _check(t, _state) -> list[str]:
        items = t.params.items
        lines = lambda xs, bullet_at=-1: "".join(
            f"<p>{'-' if j == bullet_at else f'{j + 1}.'} {x}</p>" for j, x in enumerate(xs)
        )
        ok = (
            list_ok(items, lines(items))
            and not list_ok(items, lines(items, len(items) - 1))
            and (len(items) < 2 or not list_ok(items, lines(items[::-1])))
        )
        return [] if ok else [t.id]

    bad = run_meta(dataset_ctx, "list_order_and_numbers", sample_pools.lists, _check)
    assert not bad, f"{len(bad)} real list tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M446": "table-shape tests", "M447": "table-shape tests"},
    note="every real test passes an empty output and a blank page, and empty_cell_ratio reads each table",
)
def test_every_real_table_shape_test_gates_an_empty_output(dataset_ctx, sample_pools):
    """Every real max_tables, empty_cell_ratio and no_block_in_cell test passes an empty output; each
    empty_cell_ratio test also fails a bloated second table behind a filled one. [M446, M447]
    Why it matters for a score: over the dataset's own tests."""
    pool = [
        t
        for t in sample_pools.table_shape
        if isinstance(
            t.params,
            (table_shape.MaxTables, table_shape.EmptyCellRatio, table_shape.NoBlockInCell),
        )
    ]

    def _check(t, _state) -> list[str]:
        name = next(k for k, (cls, _) in runners.TYPES.items() if isinstance(t.params, cls))
        empty = views.html("")
        ok = runners.run(name, t.params, empty)[0]
        if isinstance(t.params, table_shape.EmptyCellRatio) and t.params.max_empty_cell_ratio < 1:
            ok &= not ratio_ok(t.params.max_empty_cell_ratio, grid(["x"] * 20) + grid([""] * 20))
        return [] if ok else [t.id]

    bad = run_meta(dataset_ctx, "table_shape_empty_gate", pool, _check)
    assert not bad, f"{len(bad)} real table-shape tests break it, e.g. {bad[:5]}"


@every_real_test(
    {"M444": "present text tests"},
    note="every real present text test passes on its own answer scored after another page's failed test",
)
def test_every_real_text_test_ignores_a_failed_test_before_it(dataset_ctx, sample_pools):
    """Every real present text test that passes on its own answer passes the same on a page scored
    with a failed text test before it. [M444]
    Why it matters for a score: over the dataset's own tests."""
    texts = [
        t for t in sample_pools.text if isinstance(t.params.content, schema.Text) and t.test_type != "absent"
    ]
    pairs = list(itertools.pairwise(texts))

    def _check(pair, _state) -> list[str]:
        a, b = pair
        page = {"html": answer(b)["html"]}
        got = {
            v.id: v.result
            for v in scorer.score(page, [a, b], explain=False, enforce_work=True, raise_errors=True)
        }
        return [] if got.get(b.id) == "pass" else [b.id]

    bad = run_meta(
        dataset_ctx,
        "claim_independence",
        pairs,
        _check,
        item_id=lambda pair: (pair[1].page_id, pair[1].id),
    )
    assert not bad, f"{len(bad)} of {len(texts)} real text tests break it, e.g. {bad[:5]}"
