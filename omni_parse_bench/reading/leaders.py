"""Leader-glyph weights, threshold, and end condition
(docs/scoring/chain.md)."""

from omni_parse_bench.reading.classes import DASH_FAMILY, ELLIPSIS, LEADER_DOTS, LEADER_UNDERSCORE
from omni_parse_bench.reading import ucd

WEIGHTS: dict[str, int] = {ELLIPSIS: 3, **dict.fromkeys(LEADER_DOTS + DASH_FAMILY + LEADER_UNDERSCORE, 1)}
MIN_WEIGHT = 4
GLYPHS = "".join(WEIGHTS)


def weight(run: str) -> int:
    """Return the leader weight of `run` (`…` = 3, other leader glyphs = 1, blanks and non-leaders = 0)."""
    return sum(WEIGHTS.get(ch, 0) for ch in run if not ucd.isspace(ch))


def symbol(run: str) -> str | None:
    """The single repeated leader symbol of `run` (`…` counts as `.`), or None for mixed/non-leader runs."""
    syms = set()
    for ch in run:
        if ucd.isspace(ch):
            continue
        if ch not in WEIGHTS:
            return None
        syms.add("." if ch == ELLIPSIS else ch)
    return next(iter(syms)) if len(syms) == 1 else None


def is_leader(run: str) -> bool:
    """Return whether `run` is one repeated symbol reaching the leader threshold: 4 or more, for every symbol
    (so `...` stays an ellipsis and `---` stays text)."""
    sym = symbol(run)
    if sym is None:
        return False
    return weight(run) >= MIN_WEIGHT
