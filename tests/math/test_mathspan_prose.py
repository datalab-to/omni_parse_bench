"""Prose detection between dollar signs (`omni_parse_bench.math.mathspans.prose`)."""

from __future__ import annotations

from omni_parse_bench.math import mathspans


def test_the_text_between_dollars_is_prose_when_it_holds_two_prose_words_with_a_blank_between_them():
    """Two prose words separated by a blank between dollars read as prose; math expressions do not."""
    for body in ("Percent Cost", "pq and rs", "Percent Cost Total"):
        assert mathspans.prose(body), body
    for body in (
        "ab",
        "Percent",
        "ab = cd",
        "dx + dy",
        r"\angle AOB = \angle BOC",
        "D^2 = pq - 1",
        r"\sin x",
        "USERNAME",
        "x and y",
        "Cost x",
    ):
        assert not mathspans.prose(body), body
