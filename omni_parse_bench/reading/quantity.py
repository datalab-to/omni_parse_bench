"""Script-agnostic quantity helpers: number/symbol splitting and Code (identifier) recognition.

Contains no unit or currency dictionaries.
"""

import functools

from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    ARITHMETIC_SIGNS,
    CARET_CHAR,
    CODE_PUNCT,
    DECIMAL_POINTS,
    EXPONENT_MARKERS,
    GROUP_MARKS,
    GROUP_SPACES,
    MINUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    SLASHES,
    ZERO_WIDTH_JOINERS,
    fraction_parts,
    is_decimal,
)
from omni_parse_bench.reading import ucd

_EXP_STEP = 2
_CODE_DECIMALS = frozenset(DECIMAL_POINTS + GROUP_MARKS)


def split_unit(canon: str) -> tuple[str, str, str]:
    """Split a quantity's spelling into `(number, blank, trailing_symbol)`: `4.8 %` -> `('4.8', ' ', '%')`."""
    n, k = len(canon), 0
    while k < n and not ucd.isdigit(canon[k]):
        k += 1
    if k == n:
        return canon, "", ""
    while k < n:
        c = canon[k]
        if ucd.isdigit(c):
            k += 1
        elif (
            c in DECIMAL_POINTS + GROUP_MARKS + APOSTROPHE_GROUP_MARKS + GROUP_SPACES
            and k + 1 < n
            and ucd.isdigit(canon[k + 1])
        ):
            k += 1
        elif (
            c in EXPONENT_MARKERS
            and k + 1 < n
            and (
                ucd.isdigit(canon[k + 1])
                or (
                    canon[k + 1] in ARITHMETIC_SIGNS
                    and k + _EXP_STEP < n
                    and ucd.isdigit(canon[k + _EXP_STEP])
                )
            )
        ):
            k += _EXP_STEP
        elif c in SLASHES and k > 0 and ucd.isdigit(canon[k - 1]) and k + 1 < n and ucd.isdigit(canon[k + 1]):
            k += 1  # fraction slash (`1/2`) stays inside the number
        elif c == SIGN_SCRIPT_FORMS["-"][0]:
            k += 1
        elif c == CARET_CHAR and k + 1 < n and (ucd.isdigit(canon[k + 1]) or canon[k + 1] in MINUS_SIGNS):
            k += _EXP_STEP
        else:
            break
    head, tail = canon[:k], canon[k:]
    if not tail:
        return head, "", ""
    if ucd.isspace(tail[0]):
        return head, " ", tail[1:]
    return head, "", tail


def code_at(
    u: str,
    i: int,
    cluster,
    *,
    no_digit_until: list[int] | None = None,
) -> tuple[int, list[tuple[int, int]]] | None:
    """The Code starting at `i` in `u` as `(end, [(comp_start, comp_end), ...])`, or None.

    `cluster(ch)` returns True for letters of spaceless scripts, which end a Code.
    """
    if no_digit_until is not None and i < no_digit_until[0]:
        return None
    n = len(u)
    j, cs, comps = i, i, []
    has_digit = has_letter = False
    while True:
        while True:
            while j < n:
                c = u[j]
                allowed, category, alpha = _code_char_info(c)
                if not allowed or (alpha and cluster(c)):
                    break
                # (a fraction glyph is a number: `a¼` is one token as `a1` is, laws.md 776)
                has_digit |= category == "Nd" or fraction_parts(c) is not None
                has_letter |= alpha
                j += 1
            if (
                j + 1 < n
                and u[j] in _CODE_DECIMALS
                and j > i
                and is_decimal(u[j - 1])
                and is_decimal(u[j + 1])
            ):
                j += 1  # identifier protects its decimal (`Total40.5`, `v1.2`)
                continue
            break
        if j + 1 < n and u[j] in CODE_PUNCT and _code_char(u, j + 1, cluster):
            comps.append((cs, j))
            j += 1
            cs = j
            continue
        break
    comps.append((cs, j))
    if not (has_digit and has_letter) or j == i:
        if no_digit_until is not None:
            no_digit_until[0] = max(no_digit_until[0], j)
        return None
    return j, comps


def code_exposed(u: str, comps: list[tuple[int, int]]) -> list[tuple[int, int, int]]:
    """Code pieces as `(start, end, kind)`: kind 0 protected, 1 an exposed all-digit component."""
    out = []
    for a, b in comps:
        text = u[a:b]
        digits = [is_decimal(c) for c in text]
        if text and all(digits):
            out.append((a, b, 1))
        elif a < b:
            out.append((a, b, 0))
    return out


# ------------------------------------------------------------------------------------------ helpers


@functools.lru_cache(maxsize=4096)
def _code_char_info(c: str) -> tuple[bool, str, bool]:
    category = ucd.category(c)
    alpha = ucd.isalpha(c)
    allowed = ucd.isalnum(c) or category.startswith("M") or c in ZERO_WIDTH_JOINERS
    return allowed, category, alpha


def _code_char(u: str, j: int, cluster) -> bool:
    allowed, _, alpha = _code_char_info(u[j])
    return allowed and not (alpha and cluster(u[j]))
