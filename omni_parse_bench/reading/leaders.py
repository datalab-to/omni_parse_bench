"""Leader-glyph weights and threshold (docs/scoring/chain.md:113)."""

from omni_parse_bench.reading.classes import DASH_FAMILY, ELLIPSIS, LEADER_DOTS

WEIGHTS: dict[str, int] = {ELLIPSIS: 3, **dict.fromkeys(LEADER_DOTS + DASH_FAMILY, 1)}
MIN_WEIGHT = 4
GLYPHS = "".join(WEIGHTS)


def weight(run: str) -> int:
    """Return the leader weight of `run` (`…` = 3, other leader glyphs = 1, blanks = 0)."""
    return sum(WEIGHTS.get(ch, 1) for ch in run if not ch.isspace())


def is_leader(run: str) -> bool:
    """Return whether `run` reaches `MIN_WEIGHT` and counts as layout."""
    return weight(run) >= MIN_WEIGHT
