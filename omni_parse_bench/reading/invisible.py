"""Default_Ignorable_Code_Point predicate for non-printing characters (docs/scoring/reader.md:56, M705)."""

import regex

from omni_parse_bench.reading.classes import MONGOLIAN_FVS

KEPT = frozenset(MONGOLIAN_FVS)


def is_default_ignorable(c: str) -> bool:
    """Return whether `c` is a Unicode Default_Ignorable_Code_Point."""
    return bool(_DEFAULT_IGNORABLE.fullmatch(c))


def draws_nothing(s: str) -> bool:
    """Return whether `s` contains only whitespace and default-ignorable characters."""
    return all(c.isspace() or is_default_ignorable(c) for c in s)


# ------------------------------------------------------------------------------------------- helpers
_DEFAULT_IGNORABLE = regex.compile(r"\p{Default_Ignorable_Code_Point}")
