"""Deterministic stratified real-gold sampler for dataset-mode metamorphic relations."""

from __future__ import annotations

import collections
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from omni_parse_bench import data
from omni_parse_bench.scorers.unit_tests import (
    blank_fields,
    headings,
    layout,
    list_markers,
    no_invented,
    repeat,
    schema,
    table_cells,
    table_shape,
    text_claims,
)
from omni_parse_bench.scorers.unit_tests import tests as gold


def _is_exact(p: Any) -> bool:
    content = p.content if isinstance(p, schema.Present) else None
    return isinstance(content, schema.Text) and content.exact_case


def _is_number_preset(t: gold.Test) -> bool:
    c = t.args.get("content") if isinstance(t.args, dict) else None
    return isinstance(c, dict) and "number" in c


def stratum_of_raw(raw: dict[str, Any]) -> str:
    """Stratum name of a raw JSON test dict, matching `stratum_of_test`."""
    test_type = str(raw.get("test_type", ""))
    settings = raw.get("settings") or {}
    args = raw.get("args") or {}
    if test_type == "blank_field" or settings.get("blank_after"):
        return "blank_field"
    if test_type == "absent" or settings.get("absent"):
        return "present_absent"
    if test_type == "present":
        content = args.get("content") or args.get("label") or {}
        for kind in ("number", "latex", "text"):
            if kind in content:
                return f"present_{kind}"
    if test_type == "repeat":
        content = args.get("content") or {}
        return "repeat_number" if "number" in content else "repeat"
    return test_type


def stratum_of_test(t: gold.Test) -> str:
    """Stratum name of a parsed `gold.Test`."""
    if t.test_type == "blank_field" or isinstance(t.params, blank_fields.BlankField):
        return "blank_field"
    if t.test_type == "absent" or t.settings.get("absent"):
        return "present_absent"
    if t.test_type == "present":
        content = t.args.get("content") or t.args.get("label") or {}
        for kind in ("number", "latex", "text"):
            if kind in content:
                return f"present_{kind}"
    if t.test_type == "repeat":
        return "repeat_number" if _is_number_preset(t) else "repeat"
    return t.test_type


def sample_tests(
    tests: Sequence[gold.Test],
    *,
    per_type: int = 100,
    seed: int = 0,
) -> tuple[gold.Test, ...]:
    """Deterministically draw up to `per_type` tests per stratum, sorted by `(page_id, id)`."""
    by_stratum: dict[str, list[gold.Test]] = collections.defaultdict(list)
    for t in tests:
        by_stratum[stratum_of_test(t)].append(t)
    rng = random.Random(seed)
    chosen: list[gold.Test] = []
    for key in sorted(by_stratum):
        group = sorted(by_stratum[key], key=lambda t: (t.page_id, t.id))
        if len(group) <= per_type:
            chosen.extend(group)
        else:
            chosen.extend(rng.sample(group, per_type))
    chosen.sort(key=lambda t: (t.page_id, t.id))
    return tuple(chosen)


def sample_from_pages(
    pages: Sequence[data.Page],
    *,
    per_type: int = 100,
    seed: int = 0,
) -> tuple[gold.Test, ...]:
    """Stratify over raw JSON metadata across `pages`, then parse only the pages with sampled tests."""
    by_stratum: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    page_by_id = {p.page_id: p for p in pages}
    for p in sorted(pages, key=lambda p: p.page_id):
        try:
            doc = json.loads(p.gt_path.read_bytes())
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        raw_tests = doc.get("tests") if isinstance(doc, dict) else None
        if not isinstance(raw_tests, list):
            continue
        for raw in raw_tests:
            if not isinstance(raw, dict) or "id" not in raw:
                continue
            by_stratum[stratum_of_raw(raw)].append((p.page_id, str(raw["id"])))

    rng = random.Random(seed)
    picked: set[tuple[str, str]] = set()
    touched_pages: set[str] = set()
    for key in sorted(by_stratum):
        group = sorted(by_stratum[key])
        selected = group if len(group) <= per_type else rng.sample(group, per_type)
        for pid, tid in selected:
            picked.add((pid, tid))
            touched_pages.add(pid)

    chosen: list[gold.Test] = []
    for pid in sorted(touched_pages):
        try:
            ts = gold.read(page_by_id[pid].gt_path)
        except ValueError:
            continue
        for t in ts:
            if (t.page_id, t.id) in picked:
                chosen.append(t)
    chosen.sort(key=lambda t: (t.page_id, t.id))
    return tuple(chosen)


@dataclass(frozen=True)
class SamplePools:
    """Metamorphic pools derived exclusively from the stratified real-gold sample."""

    tests: tuple[gold.Test, ...]
    text: tuple[gold.Test, ...]
    number: tuple[gold.Test, ...]
    order: tuple[gold.Test, ...]
    repeat: tuple[gold.Test, ...]
    repeat_number: tuple[gold.Test, ...]
    cell: tuple[gold.Test, ...]
    layout: tuple[gold.Test, ...]
    no_invented: tuple[gold.Test, ...]
    exact: tuple[gold.Test, ...]
    latex: tuple[gold.Test, ...]
    blank_field: tuple[gold.Test, ...]
    headings: tuple[gold.Test, ...]
    lists: tuple[gold.Test, ...]
    table_shape: tuple[gold.Test, ...]

    def of(self, *kinds: type) -> list[gold.Test]:
        return [t for t in self.tests if isinstance(t.params, kinds) and not _is_exact(t.params)]

    def exact_case_tests(self) -> list[gold.Test]:
        return [t for t in self.tests if _is_exact(t.params)]


def build_pools(tests: Sequence[gold.Test]) -> SamplePools:
    all_tests = tuple(tests)
    present_non_exact = [
        t for t in all_tests if isinstance(t.params, schema.Present) and not _is_exact(t.params)
    ]
    text = tuple(
        t for t in present_non_exact if isinstance(t.params.content, schema.Text) and not _is_number_preset(t)
    )
    number = tuple(t for t in present_non_exact if _is_number_preset(t))
    order = tuple(t for t in all_tests if isinstance(t.params, text_claims.Order))
    rep_all = [t for t in all_tests if isinstance(t.params, repeat.Repeat) and not _is_exact(t.params)]
    rep_text = tuple(
        t for t in rep_all if isinstance(t.params.content, schema.Text) and not _is_number_preset(t)
    )
    rep_num = tuple(t for t in rep_all if _is_number_preset(t))
    cell = tuple(t for t in all_tests if isinstance(t.params, table_cells.TableCell))
    lay = tuple(t for t in all_tests if isinstance(t.params, layout.LayoutKind))
    no_inv = tuple(t for t in all_tests if isinstance(t.params, no_invented.NoInventedText))
    exact = tuple(t for t in text if t.params.content.max_diffs == 0)
    latex = tuple(t for t in present_non_exact if isinstance(t.params.content, schema.Latex))
    blank = tuple(t for t in all_tests if isinstance(t.params, blank_fields.BlankField))
    head = tuple(t for t in all_tests if isinstance(t.params, headings.HeadingLevels))
    lst = tuple(t for t in all_tests if isinstance(t.params, list_markers.ListMarkers))
    tshape = tuple(
        t
        for t in all_tests
        if isinstance(
            t.params,
            (
                table_shape.MaxTables,
                table_shape.EmptyCellRatio,
                table_shape.NoBlockInCell,
                table_shape.TableShape,
            ),
        )
    )
    return SamplePools(
        tests=all_tests,
        text=text,
        number=number,
        order=order,
        repeat=rep_text,
        repeat_number=rep_num,
        cell=cell,
        layout=lay,
        no_invented=no_inv,
        exact=exact,
        latex=latex,
        blank_field=blank,
        headings=head,
        lists=lst,
        table_shape=tshape,
    )
