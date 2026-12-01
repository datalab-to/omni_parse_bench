"""The quantity vocabulary and the unit predicates of the formal reading (spec sections 2.5 and 2.6).

`UNITS` is the signed exact unit table U (the `units` list of `quantity_tables.json`, Unicode 16.0.0) and
`RESERVED` the signed reserved set P v2 (92 exact forms): words that are also units, which bind to a number
only glued to it (spec section 2.5). Both are data (`quantity_tables.json`), not extracted from a claim or a
page. Distinct exact spellings are distinct unit identities (`B` is not `b`, `mV` is not `MV`); dimensions
never equate spellings.
"""
from __future__ import annotations

import functools
import unicodedata
import json
from pathlib import Path

_DATA = json.loads((Path(__file__).with_name("quantity_tables.json")).read_text(encoding="utf-8"))

UNITS: frozenset[str] = frozenset(_DATA["units"])
RESERVED: frozenset[str] = frozenset(_DATA["reserved"])
# signed wrap_closed_class.json v2.0.0 (spec v1 R2-8)
WRAP_CLOSED: frozenset[str] = frozenset(_DATA["wrap_closed"])


@functools.cache
def _folds() -> dict[str, tuple[str, ...]]:
    folds: dict[str, list[str]] = {}
    for u in sorted(UNITS):
        folds.setdefault(u.casefold(), []).append(u)
    return {k: tuple(v) for k, v in folds.items()}


def identity(word: str, *, fold: bool) -> str | None:
    """The unit identity a word written after a number stands for (spec section 2.5): the word itself when it
    is an exact member of U; at Words (`fold`) a spelling that is no member resolves by case-fold when exactly
    one member has that fold, its fold names no reserved form, and the word is not itself a member. None
    otherwise. A fold never applies to a reserved form (round 1 Q22)."""
    if word in UNITS:
        return word
    if not fold:
        return None
    members = _folds().get(word.casefold(), ())
    if len(members) != 1 or any(m.casefold() == r.casefold() for m in members for r in RESERVED):
        return None
    return members[0]


def reserved(word: str) -> bool:
    """Whether the word is in P: after a number across one space it is a Word with a unit candidate, not a
    unit."""
    return word in RESERVED


# Spec section 2.5 (v1.1, c; signed table v1.5e): a reserved unit binds through a unit operator when the whole
# chain is in this pinned list of compound units (quantity_tables.json, from compound_units_v11.json, 23
# entries).
COMPOUNDS: frozenset[str] = frozenset(_DATA["compounds"])
# Spec v1.5 D13 (signed ISO 4217 table, 155 codes): a code glued or one space before a number is a currency.
ISO4217: frozenset[str] = frozenset(_DATA["iso4217"])


# --------------------------------------------------------------------------------------------- unit chains
# Spec section 2.5-2.6 (v1.1, v1.2): the unit written after a number, its exponent, and the chain of units
# joined by a unit operator. These functions read the reader's line `u`, where a `<sup>` run is wrapped in
# SUP_OPEN/SUP_CLOSE.

SUP_OPEN, SUP_CLOSE = "﷐", "﷑"  # the reader's own sentinels (checked equal there)
UNIT_JOIN = "·⋅×/"  # O6: `·`, `⋅`, `×` and `/`
LENGTH_UNITS = frozenset({"m", "cm", "mm", "km", "dm", "μm", "nm", "ft", "in", "yd", "mi"})
SUP_DIGITS = "⁰¹²³⁴⁵⁶⁷⁸⁹"  # the one superscript digit table
_SUP_GLYPHS = {c: str(i) for i, c in enumerate(SUP_DIGITS)}
_MINUS = "-−－﹣"


def _unit_char(c: str) -> bool:
    return c.isalpha() or c == "°" or unicodedata.category(c).startswith("M")


@functools.lru_cache(maxsize=16)
def _unit_run_ends(u: str) -> list[int]:
    """For each position of `u`, the end of the unit-character run that starts there (the position itself when
    none does): one right-to-left pass, so scans from every start of a long run stay linear."""
    ends = [0] * len(u)
    e = len(u)
    for x in range(len(u) - 1, -1, -1):
        if not _unit_char(u[x]):
            e = x
        ends[x] = e
    return ends


def unit_at(u: str, p: int) -> tuple[int, str] | None:
    """The unit spelled by the whole letter run at `p` (an exact member of U, after the NFKC compatibility map
    of
    section 2: `℃` is `°C`, the micro sign is Greek mu), as (end, spelling); None when the run is no unit (a
    suffix may not consume the prefix of a longer word)."""
    if 0 <= p < len(u):
        e = _unit_run_ends(u)[p]
    else:
        n, e = len(u), p
        while e < n and _unit_char(u[e]):
            e += 1
    if e == p:
        return None
    word = u[p:e]
    if word in UNITS:
        return e, word
    mapped = unicodedata.normalize("NFKC", word).replace("µ", "μ")
    return (e, mapped) if mapped in UNITS else None


def exponent_at(u: str, p: int) -> int | None:
    """End of the exponent of a unit that starts at `p`: a dash and exactly one digit (`-1`), a superscript
    run of one or two digits with an optional minus (a `<sup>` or the glyphs `²`, `⁻¹`), or `^` with one or
    two digits (section 2.6). None when there is none."""
    n = len(u)
    if p >= n:
        return None
    c = u[p]
    if c == SUP_OPEN:
        e = u.find(SUP_CLOSE, p)
        body = u[p + 1 : e].strip() if e > 0 else ""
        if body[:1] in tuple(_MINUS):
            body = body[1:]
        return e + 1 if e > 0 and 1 <= len(body) <= 2 and all(ch.isdigit() for ch in body) else None
    if c in _SUP_GLYPHS or c == "⁻":
        q = p + 1 if c == "⁻" else p
        e = q
        while e < n and u[e] in _SUP_GLYPHS:
            e += 1
        return e if 1 <= e - q <= 2 else None
    if (
        c in _MINUS and p + 1 < n and u[p + 1].isdigit() and not (p + 2 < n and u[p + 2].isdigit())
        and not (p + 3 < n and u[p + 2] in _MINUS and u[p + 3].isdigit())
    ):
        # (rule D token end, 02:10: a hyphen and a digit after the exponent digit continue a code: `C-7-30`
        # has no exponent)
        return p + 2
    if c == "^":
        q = p + 1
        if q < n and u[q] in _MINUS:
            q += 1
        e = q
        while e < n and u[e].isdigit() and e - q < 3:
            e += 1
        if 1 <= e - q <= 2 and not (e < n and (u[e].isdigit() or u[e].isalpha())):
            return e
    return None


def chain_end(u: str, e: int, first: str, *, bound_spaced: bool = False) -> int:
    """The end of the unit chain whose first unit is `first`, ending at `e` (section 2.5, 2.6; O6): the
    exponent of a unit (a glued `2` or `3` too for a length unit), then a unit operator and a further unit,
    repeated. A chain stops at the first operator that no unit follows."""
    n = len(u)
    cur = first
    while True:
        x = exponent_at(u, e)
        if (
            x is None and cur in LENGTH_UNITS and e < n and u[e] in "23"
            and not (e + 1 < n and (u[e + 1].isalnum() or u[e + 1] == "_"))
        ):
            x = e + 1  # `100 m2`: a glued 2 or 3 after a length unit
        if x is not None:
            e = x
        if e < n and u[e] in UNIT_JOIN:
            nxt = unit_at(u, e + 1)
            if nxt is not None:
                e, cur = nxt
                continue
        elif e + 1 < n and u[e] == " " and e > 0:
            nxt = unit_at(u, e + 1)
            if nxt is not None and (exponent_at(u, nxt[0]) is not None or nxt[1] not in RESERVED):
                e, cur = nxt
                continue
        return e


def spaced_end(u: str, j: int) -> int | None:
    """The end of the unit written after one plain space at `u[j]` (section 2.5): a unit outside P binds to
    the number; a member of P binds only when a unit operator or an exponent continues it, `5 m/s` and `100
    m2` but not `5 m away`; a continuation by a unit operator needs the unit after it outside P, or an
    exponent on it, or the whole chain in the pinned list (v1.1). None when the word stays a word."""
    n = len(u)
    if j + 1 >= n or u[j] not in "    ":
        return None
    at = j + 1
    if at < n and u[at] in "    " and "\u00a0" in (u[j], u[at]):
        # v1.5n G6: a no-break space and a plain space are the one blank (U6: the internal space is free at
        # Words)
        at += 1
    found = unit_at(u, at)
    if found is None:
        return None
    e, word = found
    end = chain_end(u, e, word)
    # a pinned compound (v1.1) may end in a glued digit: `m/s2`
    for c in sorted(COMPOUNDS, key=len, reverse=True):
        if (
            u.startswith(c, at) and len(c) > end - at
            and not (at + len(c) < n and (u[at + len(c)].isalnum() or u[at + len(c)] == "_"))
        ):
            return at + len(c)
    if (
        end < n and (u[end].isalnum() or u[end] == "_")
        and not (u[end - 1].isdigit() or u[end - 1] in _SUP_GLYPHS or u[end - 1] == SUP_CLOSE)
    ):
        # an identifier guard (section 2): a unit chain glued to more letters or digits is a word (`5 m/s2`);
        # it rejects the run it spoils, not the first unit, which binds by itself (QS:73 longest valid match,
        # QS:81 rule 5: `428 ml min1` is `428 ml` and a word)
        # (only a run joined to the first unit by a blank: `kg·m/s2` stays one spoiled chain)
        if end == e or e >= n or u[e] != " ":
            return None
        end = e
    if word not in RESERVED:
        return end
    if end == e:
        return None
    text = u[at:end]
    if text in COMPOUNDS:
        return end
    # an exponent on the first unit, or a continuation whose later unit is outside P or carries an exponent
    if exponent_at(u, e) is not None or (e < n and u[e] in "23" and word in LENGTH_UNITS):
        return end
    if e < n and u[e] in UNIT_JOIN:
        nxt = unit_at(u, e + 1)
        if nxt is not None and (nxt[1] not in RESERVED or exponent_at(u, nxt[0]) is not None):
            return end
    return None


def split_unit(canon: str) -> tuple[str, str, str]:
    """A quantity's spelling cut into its number (with any sign and currency sign), the blank before the unit
    ("" when glued) and the unit chain or percent sign: `5 K-1` -> `5`, ` `, `K-1`; `4.8 kg` -> `4.8`, ` `,
    `kg`. The number is read from the front, so a unit that ends in a digit (an exponent) is no number."""
    n, k = len(canon), 0
    while k < n and not canon[k].isdigit():
        k += 1
    if k == n:
        return canon, "", ""
    while k < n:
        c = canon[k]
        if c.isdigit():
            k += 1
        elif c in ".,'’·∙．    " and k + 1 < n and canon[k + 1].isdigit():
            k += 1
        elif (
            c in "eE" and k + 1 < n
            and (canon[k + 1].isdigit() or (canon[k + 1] in "+-−" and k + 2 < n and canon[k + 2].isdigit()))
        ):
            k += 2
        elif c == "/" and k > 0 and canon[k - 1].isdigit() and k + 1 < n and canon[k + 1].isdigit():
            k += 1  # the stroke of a fraction (`1/2`, a fraction glyph's spelling): part of the number
        elif c in _SUP_GLYPHS or c == "⁻":
            k += 1
        elif c == "^" and k + 1 < n and (canon[k + 1].isdigit() or canon[k + 1] in "-−"):
            k += 2
        else:
            break
    head, tail = canon[:k], canon[k:]
    if not tail:
        return head, "", ""
    if tail[0].isspace():
        return head, " ", tail[1:]
    return head, "", tail


def unit_parts(unit: str) -> list[tuple[str, object]]:
    """A unit chain cut into its parts, in order: ('u', spelling), ('j', operator or space), ('e', signed
    exponent). A glued `2` or `3` after a length unit is an exponent (v1.1); anything else the scan does not
    know is ('x', char)."""
    parts: list[tuple[str, object]] = []
    p, n = 0, len(unit)
    while p < n:
        if (found := unit_at(unit, p)) is not None:
            e, word = found
            parts.append(("u", word))
            x = exponent_at(unit, e)
            if x is not None:
                body = unit[e:x].strip(SUP_OPEN + SUP_CLOSE)
                body = "".join(_SUP_GLYPHS.get(c, c) for c in body).replace("⁻", "-").replace("^", "")
                neg = body[:1] in tuple(_MINUS)
                digits = body[1:] if neg else body
                # a subscript digit (`ab-₅` from `$ab_{-5}$`) is no exponent
                if not (digits.isascii() and digits.isdecimal()):
                    parts.append(("x", unit[e:x]))
                else:
                    parts.append(("e", -int(digits) if neg else int(digits)))
                p = x
            elif word in LENGTH_UNITS and e < n and unit[e] in "23":
                parts.append(("e", int(unit[e])))
                p = e + 1
            else:
                p = e
        elif unit[p] in UNIT_JOIN or unit[p] == " ":
            parts.append(("j", unit[p]))
            p += 1
        else:
            parts.append(("x", unit[p]))
            p += 1
    return parts


# Spec section 2.4 (U8): a Code is a maximal run of letters, digits and `_` with an explicit separator (`-`,
# `·`, `/`) between alphanumerics, holding a digit and a letter. Its digits are protected: only a component
# that is all digits, or the leading digits of a component after a separator, is exposed to a bare number
# claim; the rest is the Code's.
CODE_SEPARATORS = "-·/_"  # W6: an underscore inside a code is an edge like the others (U8)
_CODE_DECIMALS = frozenset(".·．∙・･")


@functools.lru_cache(maxsize=4096)
def _code_char_info(c: str) -> tuple[bool, str, bool]:
    """Unicode-only facts reused while code_at revisits a line from many start positions."""
    category = unicodedata.category(c)
    alpha = c.isalpha()
    allowed = c.isalnum() or category.startswith("M") or c in "‌‍"
    return allowed, category, alpha


def _code_char(u: str, j: int, cluster) -> bool:
    c = u[j]
    allowed, _, alpha = _code_char_info(c)
    return allowed and not (alpha and cluster(c))


def code_at(
    u: str,
    i: int,
    cluster,
    *,
    no_digit_until: list[int] | None = None,
) -> tuple[int, list[tuple[int, int]]] | None:
    """The Code that starts at `i` of the reader's line `u`, as its end and its components (start, end),
    or None. `cluster(ch)` says a letter is of a script written without spaces (such a letter ends a Code).

    A line scanner may pass a mutable one-item `no_digit_until` cache while visiting starts from left to
    right. If this scan finds no decimal digit, or no letter, before its normal stop, later starts before that
    stop cannot form a Code either: they see a suffix of the same run, and start-sensitive decimal handling
    can only stop sooner.
    """
    if no_digit_until is not None and i < no_digit_until[0]:
        return None
    n = len(u)
    cache_char_facts = n - i >= 128
    j, cs, comps = i, i, []
    has_digit = has_letter = False
    while True:
        while True:
            while j < n:
                c = u[j]
                if cache_char_facts:
                    allowed, category, alpha = _code_char_info(c)
                else:
                    category = unicodedata.category(c)
                    alpha = c.isalpha()
                    allowed = c.isalnum() or category.startswith("M") or c in "‌‍"
                if not allowed or (alpha and cluster(c)):
                    break
                has_digit |= category == "Nd"
                has_letter |= alpha
                j += 1
            if (
                j + 1 < n
                and u[j] in _CODE_DECIMALS
                and j > i
                and unicodedata.category(u[j - 1]) == "Nd"
                and unicodedata.category(u[j + 1]) == "Nd"
            ):
                j += 1  # an identifier protects its decimal (`Total40.5`, `v1.2`)
                continue
            break
        if j + 1 < n and u[j] in CODE_SEPARATORS and _code_char(u, j + 1, cluster):
            comps.append((cs, j))
            j += 1
            cs = j
            continue
        break
    comps.append((cs, j))
    if not (has_digit and has_letter) or j == i:
        if no_digit_until is not None:
            # a later start before j scans part of the same run (it stops there or sooner): it has no digit or
            # no letter either
            no_digit_until[0] = max(no_digit_until[0], j)
        return None
    return j, comps


def code_exposed(u: str, i: int, comps: list[tuple[int, int]]) -> list[tuple[int, int, int]]:
    """The pieces of a Code as (start, end, kind): kind 0 a protected piece, 1 an exposed digit run (the whole
    component when it is all digits, else the leading digits of a component after a separator)."""
    out = []
    for a, b in comps:
        text = u[a:b]
        digits = [unicodedata.category(c) == "Nd" for c in text]
        if text and all(digits):
            out.append((a, b, 1))
        elif len(comps) > 1 and a > i and digits and digits[0]:
            m = digits.index(False)
            out.extend([(a, a + m, 1), (a + m, b, 0)])
        elif a < b:
            out.append((a, b, 0))
    return out


def bare_chain(u: str, p: int) -> int:
    """Whether a unit chain with no number before it starts at `p` and is a token of its own (section 2.6,
    O6): a chain of two or more units joined by an operator, a space or glued with exponents, one of which has
    an exponent (`W·K-1`, `M-1s-1`, `mM kg-1`), or a single unit with a superscript exponent (`m²`). Then it
    is no Code (`K-1s`
    is one: a single unit with a dash exponent). Returns the end of the chain, or 0 when there is none."""
    n = len(u)
    units, has_exp, sup_exp, end = 0, False, False, 0
    spaced, plain = False, False  # a space joins two units; one unit is not reserved (spec v1.5b Q2)
    q = p
    while True:
        found = unit_at(u, q)
        if found is None:
            break
        e = found[0]
        units += 1
        plain |= found[1] not in RESERVED
        x = exponent_at(u, e)
        nxt = e
        if x is not None:
            has_exp = True
            sup_exp |= u[e] == SUP_OPEN or u[e] in _SUP_GLYPHS or u[e] == "⁻"
            nxt = x
        end = nxt
        q2 = None
        if nxt < n and u[nxt] in UNIT_JOIN:
            q2 = nxt + 1
        elif nxt + 1 < n and u[nxt] == " ":
            nu = unit_at(u, nxt + 1)
            if nu is not None and (exponent_at(u, nu[0]) is not None or nu[1] not in RESERVED):
                q2 = nxt + 1
                spaced |= x is None
        if q2 is None:
            nu = unit_at(u, nxt)
            if x is not None and nu is not None and exponent_at(u, nu[0]) is not None:
                q = nxt
                continue
            break
        if unit_at(u, q2) is None:
            break
        q = q2
    if units == 0:
        return 0
    if units > 1 and spaced and not plain:
        # spec v1.5b Q2: a space-joined chain without a number needs a unit that is not reserved (`W K-1` is a
        # Code)
        return 0
    return end if (sup_exp if units == 1 else has_exp) else 0
