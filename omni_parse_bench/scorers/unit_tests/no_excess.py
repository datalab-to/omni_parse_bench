"""No-excess-repeats test family (law "A page repeats excessively when a run is written twice and each of its
cells exceeds the gold")."""

import collections
from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.scorers.unit_tests import ops, schema
from omni_parse_bench.scorers.unit_tests.schema import Mark


class NoExcessRepeats(NamedTuple):
    content: str  # the page's full text, in any order: what it prints, and how often
    min_run: int = schema.DEFAULTS["no_excess_repeats"]["min_run"]


# A run is excess when it appears at least twice on the page.
_MIN_REPEATS = 2


def no_excess_repeats(t: NoExcessRepeats, v: page.Reading) -> Mark:
    """No run of `min_run` content cells is written twice where the page does not print its cells that often:
    a run that appears two or more times fails when each of its cells appears more times in the output than in
    the page's full text (`content`). The gold is a bag (its order never matters), both sides are read by the
    one reader, and text in figure regions is not read. See docs/scoring/no_excess_repeats.md."""
    toks = v.tokens()
    if any(ops.in_figure(t) for t in toks):
        toks = [t for t in toks if not ops.in_figure(t)]
    page_cells = ops.cell_keys(toks, word_level=True)
    n = t.min_run
    pos: dict[tuple[str, ...], list[int]] = collections.defaultdict(list)
    for i in range(len(page_cells) - n + 1):
        r = tuple(page_cells[i : i + n])
        if not pos[r] or i >= pos[r][-1] + n:
            pos[r].append(i)
    if not (twice := {r: len(idxs) for r, idxs in pos.items() if len(idxs) >= _MIN_REPEATS}):
        return True, ""
    gold = collections.Counter(ops.cell_keys(ops.tokens_of_gold(t.content), word_level=True))
    got = collections.Counter(page_cells)
    excess = [(r, k) for r, k in twice.items() if all(got[w] > gold[w] for w in set(r))]
    if not excess:
        return True, ""
    run, k = max(excess, key=lambda x: (x[1], x[0]))
    w = max(set(run), key=lambda x: (got[x] - gold[x], x))
    return False, (
        f"{' '.join(run)[:80]!r} appears {k}x, and its words more often than the page prints them "
        f"(e.g. {w!r} {got[w]}x, the page {gold[w]}x)"
    )


def words(text: str) -> list[str]:
    """The cells of a plain text as the gold reads it (the words `no_excess_repeats` counts)."""
    return ops.cell_keys(ops.tokens_of_gold(text), word_level=True)
