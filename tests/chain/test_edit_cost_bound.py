"""The edit cost bound (docs/scoring/chain.md, "Edit cost bound"): the early exits that spare the
search for a cell
that holds more than the gold's cells and `k` edits can make up never change a verdict."""

import contextlib
import random
import sys
from pathlib import Path


from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import table_cells

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scoring_probes"))

WORDS = [
    "Total",
    "due",
    "5",
    "kg",
    "Smith",
    "and",
    "Jones",
    "x1",
    "10",
    "mg",
    "Line",
    "Regulation",
    "a",
    "b",
    "é",
    "ΔT",
]
BITS = [
    "<br>",
    "<sup>1</sup>",
    "<b>",
    "</b>",
    "<s>x</s>",
    "$x^2$",
    "[1]",
    "*",
    "...",
    "....",
    " ",
    "<i>",
    "</i>",
    "<p>",
    "</p>",
    "-\n",
]


def _cells(rng, n):
    out = []
    for _ in range(n):
        s = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 25)))
        for _ in range(rng.randint(0, 3)):
            i = rng.randint(0, len(s))
            s = s[:i] + rng.choice(BITS) + s[i:]
        out.append(s)
    return out


@contextlib.contextmanager
def _without_early_exits():
    """Reference path with the edit-cost early exits bypassed."""
    saved = chain.align.letters, chain.align.too_long, table_cells._too_many_letters
    chain.align.letters = lambda _tokens: 0
    chain.align.too_long = lambda _a, _b, _k, _covered: False
    table_cells._too_many_letters = lambda *_a, **_kw: False
    try:
        yield
    finally:
        chain.align.letters, chain.align.too_long, table_cells._too_many_letters = saved


def _verdict(want, cell, k, locator):
    table_cells._chain_cell_cached.cache_clear()
    return table_cells._chain_cell(want, cell, k, cell if "<" in cell else "", locator)


def test_the_early_exits_never_change_a_verdict_on_10000_random_cells():
    rng = random.Random(563)
    cells = _cells(rng, 2500)
    n = 0
    for cell in cells:
        plain = "".join(ch for ch in cell if ch not in "<>")
        words = plain.split()
        for want in (" ".join(words[: rng.randint(1, 4)]), " ".join(words), rng.choice(WORDS)):
            for k, locator in ((0, False), (2, False), (1, True)):
                if not want.strip():
                    continue
                target = cell * 3 if len(cell) < 40 else cell
                fast = _verdict(want, target, k, locator)
                with _without_early_exits():
                    slow = _verdict(want, target, k, locator)
                assert fast == slow, (want, cell, k, locator)
                n += 1
                if n >= 10000:
                    return
    assert n >= 10000


def test_the_early_exits_never_change_a_verdict_on_the_table_cell_fixtures():
    import table_cell as probes

    for table in probes.TABLES:
        for case in table.cases:
            table_cells._chain_cell_cached.cache_clear()
            fast = case.run()
            with _without_early_exits():
                table_cells._chain_cell_cached.cache_clear()
                slow = case.run()
            assert fast == slow, case.label


def test_a_cell_with_more_letters_than_the_gold_can_make_up_is_not_read():
    big = "<table><tr><td>" + " ".join(f"word{i}" for i in range(400)) + "</td><td>5</td></tr></table>"
    from omni_parse_bench.reading import views

    t = table_cells.TableCell("Smith", {}, 0, (), None, (), {})
    assert not table_cells.table_cell(t, views.html(big))[0]
    with _without_early_exits():
        table_cells._chain_cell_cached.cache_clear()
        assert not table_cells.table_cell(t, views.html(big))[0]
