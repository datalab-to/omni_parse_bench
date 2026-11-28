"""The quantity vocabulary and the unit predicates of the formal reading (spec sections 2.5 and 2.6).

`UNITS` is the signed exact unit table U (774 spellings, Unicode 16.0.0) and `RESERVED` the signed reserved set P v2
(92 exact forms): words that are also units, which bind to a number only glued to it (spec section 2.5). Both are
data (`quantity_tables.json`), not extracted from a claim or a page. Distinct exact spellings are distinct unit
identities (`B` is not `b`, `mV` is not `MV`); dimensions never equate spellings.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

_DATA = json.loads((Path(__file__).with_name("quantity_tables.json")).read_text(encoding="utf-8"))

UNITS: frozenset[str] = frozenset(_DATA["units"])
RESERVED: frozenset[str] = frozenset(_DATA["reserved"])


@functools.cache
def _folds() -> dict[str, tuple[str, ...]]:
    folds: dict[str, list[str]] = {}
    for u in sorted(UNITS):
        folds.setdefault(u.casefold(), []).append(u)
    return {k: tuple(v) for k, v in folds.items()}


def identity(word: str, *, fold: bool) -> str | None:
    """The unit identity a word written after a number stands for (spec section 2.5): the word itself when it is an
    exact member of U; at Words (`fold`) a spelling that is no member resolves by case-fold when exactly one member
    has that fold, its fold names no reserved form, and the word is not itself a member. None otherwise. A fold never
    applies to a reserved form (round 1 Q22)."""
    if word in UNITS:
        return word
    if not fold:
        return None
    members = _folds().get(word.casefold(), ())
    if len(members) != 1 or any(m.casefold() == r.casefold() for m in members for r in RESERVED):
        return None
    return members[0]


def reserved(word: str) -> bool:
    """Whether the word is in P: after a number across one space it is a Word with a unit candidate, not a unit."""
    return word in RESERVED
