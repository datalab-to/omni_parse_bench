"""A stronger record of what `chain.cells` builds and what the chain's operation costs are, for refactors of
`chain/__init__.py` and `chain/cell_build/`.

It sits beside `chain_characterisation.py` (which stays as it is: it leaves out `cont`, `role`, `block`,
`lone`, hashes windows, and never prices an operation). This one

* hashes EVERY field of EVERY cell: the fields are read from `Cell._fields`, so a field added later is
  included without a change here. Same inputs as the original (gold and output sides, each variant, each
  scoring point, `keep_marks` and `free_marks`);
* records operation costs on a deterministic sample of cell pairs, calling the chain's own functions as the
  search does: substitution `cost.sub(g, o, rules)` (which routes to `_box_sub`), gold deletion
  `search._gone(spec, g)`, and output insertion through `search._Rows.close` (insertion is inline there, so
  the real code is run on a one-cell row). Every distinct cell shape (all fields but `tok` and `group`,
  which no cost reads; `start` and `end` are kept, `cost.sub` reads them in its q/n and q/d cases) is priced
  for deletion and insertion; substitutions cover each (gold kind, output kind) bucket plus same-symbol pairs,
  chosen by a fixed stride over the sorted shapes.

Everything is sorted: nothing depends on the hash seed or on dict order. Per-kind coverage counts are pinned
too, so a refactor cannot silently lose a kind.

Regenerate the pins only for a commit that is allowed to change behavior: `python
tests/chain/chain_characterisation_full.py --write`.
"""

import hashlib
import json
from pathlib import Path

from chain_characterisation import golds, rows, variants

from omni_parse_bench import chain
from omni_parse_bench.chain.cell_build.cell import Cell
from omni_parse_bench.chain.core import INF
from omni_parse_bench.chain.cost import sub
from omni_parse_bench.chain.search import _gone, _Rows

PINS = Path(__file__).resolve().parent / "chain_characterisation_full_pins.json"
KINDS = "cqdnesbwmluyxpzgk"
_COSTLESS = ("tok", "group", "num_edge")  # no cost function reads these (`num_edge` only moves window edges)
_SIDE_CAP = 12  # substitutions kept per (gold kind, output kind) bucket
_SAME_SYM_CAP = 6  # same-symbol output shapes priced against each gold shape


def _h(parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, default=repr).encode()).hexdigest()[:12]


def _full(c: Cell) -> list:
    return [getattr(c, f) for f in Cell._fields]


def _shape(c: Cell) -> tuple:
    return tuple(getattr(c, f) for f in Cell._fields if f not in _COSTLESS)


# the data rows hold no checkbox, wrap or gold line break: these synthetic (golds, html) inputs cover
# the kinds `k`, `w` and `b` on both sides
EXTRA = (
    (["the exam-\nple of ☒ and ☐ ✓ ✗ ☑ done"], "<p>the exam-ple of ☒ ☐ ✓ ✗ X × done</p>"),
    (["line one\nline two\n\nnext para of text"], "<p>line one<br>line two</p><p>next para</p>"),
    (["a hy-\nphen"], "<p>a hy- phen x</p><table><tr><td>a</td><td>b</td></tr></table>"),
    (["pre-\n fix and 12-\n34"], "<p>pre- fix</p><p>pre-<br>fix</p>"),
    (["X marks"], "<p>X × 3 X</p>"),
)


def _row_cells(texts: list[str], html_in: str, shapes: dict[str, set]) -> str:
    parts = []
    for text in texts:
        g = chain.tokens_of_gold(text)
        for vname, html in variants(html_in):
            o = chain.tokens_of_output(html)
            for point in chain.POINTS:
                for keep in (False, True):
                    gc = chain.cells(g, point, gold=True, keep_marks=keep)
                    oc = chain.cells(o, point, gold=False, keep_marks=keep)
                    fc = chain.cells(o, point, gold=False, keep_marks=keep, free_marks=True)
                    parts.append(
                        [
                            text[:20],
                            vname,
                            point,
                            keep,
                            [_full(c) for c in gc],
                            [_full(c) for c in oc],
                            [_full(c) for c in fc],
                        ]
                    )
                    shapes["gold"].update(_shape(c) for c in gc)
                    shapes["out"].update(_shape(c) for c in oc)
                    shapes["out"].update(_shape(c) for c in fc)
    return _h(parts)


_KEPT = [f for f in Cell._fields if f not in _COSTLESS]
_FILL = {"tok": 0, "group": 0, "num_edge": 0}


def _cell(shape: tuple) -> Cell:
    kept = dict(zip(_KEPT, shape, strict=True))
    return Cell(**{f: kept[f] if f in kept else _FILL[f] for f in Cell._fields})


def _insert(c: Cell, spec_ins: bool) -> int:
    """What inserting the output's cell `c` costs, from the search's own row closing."""
    rows_ = _Rows([c], INF - 1, spec_ins)
    row = {0: {0: 0}}
    rows_.close(row)
    return row.get(1, {}).get(0, INF)


def _kind(shape: tuple) -> str:
    return shape[_KEPT.index("kind")]


def _pairs(gold: list[tuple], out: list[tuple]) -> list[tuple[tuple, tuple]]:
    sym = _KEPT.index("sym")
    by_sym: dict[str, list] = {}
    for o in out:
        by_sym.setdefault(o[sym], []).append(o)
    pairs = {}
    for g in gold:
        for o in by_sym.get(g[sym], [])[:_SAME_SYM_CAP]:
            pairs[(g, o)] = None
    # a signed digit `-1` against the bare digit `1` (cost's q/n and q/d cases read the q's edges): every such
    # pair, in both directions, with each edge variant the data has
    for a, b in ((gold, out), (out, gold)):
        bare: dict[str, list] = {}
        for c in b:
            if _kind(c) in "nd":
                bare.setdefault(c[sym], []).append(c)
        for q in a:
            if _kind(q) == "q" and len(q[sym]) == 2 and q[sym][0] in "-\u2212":
                for c in bare.get(q[sym][1:], []):
                    pairs[(q, c) if a is gold else (c, q)] = None
    gk: dict[str, list] = {}
    ok: dict[str, list] = {}
    for g in gold:
        gk.setdefault(_kind(g), []).append(g)
    for o in out:
        ok.setdefault(_kind(o), []).append(o)
    for ga in (v for _, v in sorted(gk.items())):
        for ob in (v for _, v in sorted(ok.items())):
            n = min(_SIDE_CAP, len(ga) * len(ob))
            total = len(ga) * len(ob)
            for i in range(n):
                idx = i * total // n
                pairs[(ga[idx // len(ob)], ob[idx % len(ob)])] = None
    return sorted(pairs, key=repr)


def _synthetic() -> tuple[set, set]:
    """Cells the data rows may not reach but `cost.sub` reads edges and touch on: a signed digit `-1` (q) and
    the bare digit `1` (n or d), glued (`touch`) or not, each with every combination of `start` and `end`."""
    gold: set = set()
    out: set = set()
    base = {f: getattr(Cell("", "c", 0, True, True, False, 0), f) for f in Cell._fields}
    for start in (True, False):
        for end in (True, False):
            for touch in (True, False):
                q = Cell(**{**base, "sym": "-1", "kind": "q", "start": start, "end": end, "touch": touch})
                for kind in "nd":
                    d = Cell(**{**base, "sym": "1", "kind": kind, "start": start, "end": end, "touch": touch})
                    for side in (gold, out):
                        side.update((_shape(q), _shape(d)))
    return gold, out


def costs(shapes: dict[str, set]) -> dict:
    sg, so = _synthetic()
    gold = sorted(shapes["gold"] | sg, key=repr)
    out = sorted(shapes["out"] | so, key=repr)
    rule_sets = {"now": chain.RULES, "none": frozenset()}
    rec: dict = {"shapes": {"gold": len(gold), "out": len(out)}}
    rec["gone"] = _h([[_gone(spec, _cell(g)) for g in gold] for spec in (False, True)])
    rec["insert"] = _h([[_insert(_cell(o), spec) for o in out] for spec in (False, True)])
    pairs = _pairs(gold, out)
    rec["pairs"] = len(pairs)
    for name, rules in rule_sets.items():
        per: dict[str, list] = {}
        for g, o in pairs:
            per.setdefault(_kind(g) + _kind(o), []).append(sub(_cell(g), _cell(o), rules))
        rec["sub_" + name] = _h(sorted(per.items()))
        rec["sub_buckets_" + name] = {k: _h(v) for k, v in sorted(per.items())}
    cov = {"gold": {k: 0 for k in KINDS}, "out": {k: 0 for k in KINDS}}
    for side, ss in (("gold", gold), ("out", out)):
        for s in ss:
            cov[side][_kind(s)] = cov[side].get(_kind(s), 0) + 1
    pk = {"gold": {k: 0 for k in KINDS}, "out": {k: 0 for k in KINDS}}
    for g, o in pairs:
        pk["gold"][_kind(g)] = pk["gold"].get(_kind(g), 0) + 1
        pk["out"][_kind(o)] = pk["out"].get(_kind(o), 0) + 1
    rec["shape_coverage"], rec["pair_coverage"] = cov, pk
    return rec


def record_all() -> dict:
    shapes: dict[str, set] = {"gold": set(), "out": set()}
    cells = {
        r["id"] + "#" + str(i): _row_cells(golds(r["test"]), r["html"], shapes) for i, r in enumerate(rows())
    }
    cells.update({f"extra#{i}": _row_cells(g, h, shapes) for i, (g, h) in enumerate(EXTRA)})
    return {"fields": list(Cell._fields), "cells": cells, "costs": costs(shapes)}


if __name__ == "__main__":  # python tests/chain/chain_characterisation_full.py --write
    import sys

    recorded = record_all()
    if "--write" in sys.argv:
        PINS.write_text(json.dumps(recorded, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(recorded["costs"]["shape_coverage"]), json.dumps(recorded["costs"]["pair_coverage"]))
