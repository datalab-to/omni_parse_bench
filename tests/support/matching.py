"""A small chain probe the tests share."""
from __future__ import annotations

from omni_parse_bench import chain


def found(gold: str, out: str, point: str, k: int = 0) -> bool:
    """Whether the gold text matches the paragraph `out` at `point` within `k` edits."""
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)
