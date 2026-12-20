"""Visibility predicate for ZWNJ and ZWJ (docs/scoring/reader.md, law `joiners`)."""

from omni_parse_bench.reading.classes import (
    JOINER_CONSONANT_RE,
    JOINER_JOINS_NEXT_RE,
    JOINER_JOINS_PREV_RE,
    JOINER_TRANSPARENT_RE,
    JOINER_VIRAMA_RE,
    PICTOGRAPH_RE,
    ZERO_WIDTH_JOINERS,
)

ZWNJ, ZWJ = ZERO_WIDTH_JOINERS


def drop_inert(s: str) -> str:
    """Remove ZWNJ and ZWJ characters that do not affect glyph rendering."""
    if ZWNJ not in s and ZWJ not in s:
        return s
    return "".join(c for i, c in enumerate(s) if c not in _JOINERS or visible(s, i))


def visible(s: str, i: int) -> bool:
    """Return whether `s[i]` affects glyph rendering (Arabic joining, Indic virama, or emoji ZWJ)."""
    prev, nxt = _before(s, i), _after(s, i)
    if prev and nxt and JOINER_JOINS_NEXT_RE.match(prev) and JOINER_JOINS_PREV_RE.match(nxt):
        return True
    direct = s[i - 1] if i else ""
    if (
        direct
        and JOINER_VIRAMA_RE.match(direct)
        and (s[i] == ZWJ or (nxt and JOINER_CONSONANT_RE.match(nxt)))
    ):
        return True
    return bool(s[i] == ZWJ and prev and nxt and PICTOGRAPH_RE.match(prev) and PICTOGRAPH_RE.match(nxt))


# ------------------------------------------------------------------------------------------- helpers
_JOINERS = frozenset(ZERO_WIDTH_JOINERS)


def _before(s: str, i: int) -> str:
    k = i - 1
    while k >= 0 and (
        s[k] in _JOINERS or (JOINER_TRANSPARENT_RE.match(s[k]) and not JOINER_VIRAMA_RE.match(s[k]))
    ):
        k -= 1
    return s[k] if k >= 0 else ""


def _after(s: str, i: int) -> str:
    k = i + 1
    while k < len(s) and (
        s[k] in _JOINERS or (JOINER_TRANSPARENT_RE.match(s[k]) and not JOINER_VIRAMA_RE.match(s[k]))
    ):
        k += 1
    return s[k] if k < len(s) else ""
