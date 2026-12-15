"""Differential test proving `_search_k0` matches the general `_search` loop at `k == 0` in both
returned `(start, end, cost)` windows AND `work.snapshot()['search_states']` accounting across all
cell kinds, flags, Unicode/ASCII fold classes, `whole` modes, and rule sets."""

import random

from omni_parse_bench import chain, work
from omni_parse_bench.chain import search as cs
from omni_parse_bench.chain.core import Cell

_KINDS = ("c", "s", "b", "d", "n", "q", "u", "g", "m", "z", "k", "x", "p", "y", "e", "l", "w")
_SYMS = (
    "a",
    "b",
    "c",
    "i",
    "x",
    "I",
    "X",
    " ",
    "-",
    "\u2212",
    "\u207b",
    ",",
    ".",
    "0",
    "1",
    "2",
    "-1",
    "^2",
    "ı",
    "\u0445",
    "①",
    "²",
    "₂",
    "☒",
    "☐",
    "✓",
    "✗",
)
_BASE_RULES = chain.rules_now()
_RULE_SETS = (
    _BASE_RULES,
    _BASE_RULES - {"quantity_spec"},
    _BASE_RULES - {"all_caps_exact"},
    _BASE_RULES - {"osa"},
    frozenset({"space_charged", "quantity_spec"}),
    frozenset({"space_charged"}),
    frozenset(),
)


def _reference_search_k0(a, b, *, whole, rules):
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    spec_ins = spec and "space_charged" in rules
    dp = cs._Rows(b, 0, spec_ins)
    relax, close = dp.relax, dp.close
    row = {}
    if whole:
        row[0] = {0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    close(row, cs.FREE_RUN if whole else cs.LEADING_FREE)
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = cs._gone(spec, g)
        new = {}
        for j, d in row.items():
            sub = None
            for st, c in d.items():
                if c + dg <= 0:
                    relax(new, j, c + dg, st)
                if j < n:
                    if sub is None:
                        sub = cs.sub(g, b[j], rules)
                    if (c0 := c + sub) <= 0:
                        relax(new, j + 1, c0, st)
        close(new, 0, cs._whole_run(g, a[i] if i < m else None))
        row = new
        if not row:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


def _cell_pool(rng: random.Random, size: int = 1000) -> list[Cell]:
    pool: list[Cell] = []
    for idx in range(size):
        if idx < size // 2:
            kind = rng.choice(("c", "c", "c", "s", "d", "n"))
            sym = (
                rng.choice(("0", "1", "2", "-", " "))
                if kind in ("d", "n")
                else rng.choice(("a", "b", "i", "x", " ", "1", "2", "ı", "①"))
            )
            free = kind == "s" and rng.random() < 0.4
            pool.append(
                Cell(
                    sym,
                    kind,
                    0,
                    start=rng.random() < 0.6,
                    end=rng.random() < 0.6,
                    free=free,
                    group=0,
                    caps=rng.choice(("", "", "A", "I")),
                    capital_i=sym == "i" and rng.random() < 0.3,
                    glue=rng.random() < 0.1,
                    apart=rng.random() < 0.1,
                    tail=free and rng.random() < 0.3,
                )
            )
        else:
            kind = rng.choice(_KINDS)
            if kind in ("d", "n"):
                sym = rng.choice(("0", "1", "2", "-", "\u2212", "\u207b", ",", ".", " "))
            elif kind == "z":
                sym = rng.choice(("0", "1", "2", "₂"))
            else:
                sym = rng.choice(_SYMS)
            free = rng.random() < 0.25
            pool.append(
                Cell(
                    sym,
                    kind,
                    0,
                    start=rng.random() < 0.7,
                    end=rng.random() < 0.7,
                    free=free,
                    group=0,
                    glue=rng.random() < 0.25,
                    touch=rng.random() < 0.25,
                    between=rng.random() < 0.25,
                    words=rng.random() < 0.25,
                    exp=rng.random() < 0.25,
                    lone=rng.random() < 0.25,
                    caps=rng.choice(("", "A", "I", "a")),
                    capital_i=rng.random() < 0.2,
                    up=rng.random() < 0.25,
                    cont=rng.random() < 0.25,
                    apart=rng.random() < 0.2,
                    tail=free and rng.random() < 0.4,
                    seam=rng.random() < 0.2,
                    role=rng.choice((0, 0, 1)),
                )
            )
    return pool


def test_search_k0_matches_reference_results_and_work_accounting() -> None:
    rng = random.Random(42)
    pool = _cell_pool(rng, 1000)
    plen = len(pool)
    nonempty = 0
    for idx in range(20_000):
        mlen = rng.randint(1, 5)
        nlen = rng.randint(mlen, 12)
        b = [pool[rng.randrange(plen)] for _ in range(nlen)]
        if (idx % 3) == 0:
            s0 = rng.randint(0, nlen - mlen)
            a = list(b[s0 : s0 + mlen])
            if rng.random() < 0.3:
                a[rng.randrange(mlen)] = pool[rng.randrange(plen)]
        else:
            a = [pool[rng.randrange(plen)] for _ in range(mlen)]
        whole = (idx & 3) == 0
        rules = _RULE_SETS[idx % len(_RULE_SETS)]

        w0 = work.snapshot().get("search_states", 0)
        got = cs._search_k0(a, b, whole=whole, rules=rules)
        w_got = work.snapshot().get("search_states", 0) - w0

        w1 = work.snapshot().get("search_states", 0)
        ref = _reference_search_k0(a, b, whole=whole, rules=rules)
        w_ref = work.snapshot().get("search_states", 0) - w1

        assert got == ref, f"result mismatch at pair {idx}: {got} != {ref}"
        assert w_got == w_ref, f"work mismatch at pair {idx}: {w_got} != {w_ref}"
        if got:
            nonempty += 1
    assert nonempty > 1_000
