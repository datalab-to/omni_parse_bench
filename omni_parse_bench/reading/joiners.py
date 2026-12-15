"""Visibility predicate for ZWNJ and ZWJ (docs/scoring/reader.md:55, law `joiners`)."""

import regex

from omni_parse_bench.reading.classes import ZERO_WIDTH_JOINERS

ZWNJ, ZWJ = ZERO_WIDTH_JOINERS


def drop_inert(s: str) -> str:
    """Remove ZWNJ and ZWJ characters that do not affect glyph rendering."""
    if ZWNJ not in s and ZWJ not in s:
        return s
    return "".join(c for i, c in enumerate(s) if c not in _JOINERS or visible(s, i))


def visible(s: str, i: int) -> bool:
    """Return whether `s[i]` affects glyph rendering (Arabic joining, Indic virama, or emoji ZWJ)."""
    prev, nxt = _before(s, i), _after(s, i)
    if prev and nxt and _JOINS_NEXT.match(prev) and _JOINS_PREV.match(nxt):
        return True
    direct = s[i - 1] if i else ""
    if direct and _VIRAMA.match(direct) and (s[i] == ZWJ or (nxt and _CONSONANT.match(nxt))):
        return True
    return bool(s[i] == ZWJ and prev and nxt and _PICTOGRAPH.match(prev) and _PICTOGRAPH.match(nxt))


# ------------------------------------------------------------------------------------------- helpers
_JOINERS = frozenset(ZERO_WIDTH_JOINERS)
_JOINS_NEXT = regex.compile(
    r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Left_Joining}\p{Joining_Type=Join_Causing}]"
)
_JOINS_PREV = regex.compile(
    r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Right_Joining}\p{Joining_Type=Join_Causing}]"
)
_TRANSPARENT = regex.compile(r"\p{Joining_Type=Transparent}")
_VIRAMA = regex.compile(r"\p{Indic_Syllabic_Category=Virama}")
_CONSONANT = regex.compile(
    r"[\p{Indic_Syllabic_Category=Consonant}\p{Indic_Syllabic_Category=Consonant_Dead}"
    r"\p{Indic_Syllabic_Category=Consonant_With_Stacker}]"
)
_PICTOGRAPH = regex.compile(r"[\p{Extended_Pictographic}\p{Emoji_Modifier}\ufe0f]")


def _before(s: str, i: int) -> str:
    k = i - 1
    while k >= 0 and (s[k] in _JOINERS or (_TRANSPARENT.match(s[k]) and not _VIRAMA.match(s[k]))):
        k -= 1
    return s[k] if k >= 0 else ""


def _after(s: str, i: int) -> str:
    k = i + 1
    while k < len(s) and (s[k] in _JOINERS or (_TRANSPARENT.match(s[k]) and not _VIRAMA.match(s[k]))):
        k += 1
    return s[k] if k < len(s) else ""
