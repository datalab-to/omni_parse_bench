"""The reader's fold map: folds each source token's `canon` in place without re-reading."""

import functools

from .. import leaders
from ..fold import enclosed as _norm_enclosed, fold_gap
from .records import BREAK, SPACE, SYM, WORD
from ..classes import (
    fraction_parts,
    BREAK as BREAK_CHAR,
    IDEOGRAPHIC_COMMA,
    LEADER_EQUALS_CHAR,
    MINUS_SIGN,
    MINUS_SIGNS,
    SINGLE_QUOTE_FAMILY,
    SPACE_CHAR,
    SUBSCRIPT_DIGITS,
)
from .qtyscan import SUP_DIGITS
from .tags import is_edge
from omni_parse_bench.reading import ucd


def _enclosed(c: str) -> bool:
    """Enclosed alphanumerics (U+2460-24FF, U+3200-32FF) are excluded from the NFKC fold."""
    return _norm_enclosed(c) or c in SUBSCRIPT_DIGITS or c == IDEOGRAPHIC_COMMA


def _exponent_base(prev: str, c: str) -> bool:
    if ucd.isalpha(prev):
        return c in SUP_DIGITS
    return not ucd.isspace(prev) and prev not in SUP_DIGITS


def _held(raw: str, k: int, before: str, window_edges: bool, space_charged: bool) -> bool:
    c = raw[k]
    if _enclosed(c) or c == MINUS_SIGN:
        return True
    if k > 0 and fraction_parts(c) is not None:
        return True  # (a fraction glyph inside a word is held whole: `x1¼`, never `x11/4`)
    prev = raw[k - 1] if k > 0 else before
    if space_charged and c in SUP_DIGITS and prev and _exponent_base(prev, c):
        return True
    return False


@functools.lru_cache(maxsize=4096)
def _fold_token(canon: str, line_start: bool, bullet_start: bool) -> str:
    return fold_gap(
        canon,
        line_start=line_start,
        leader_start=None,
        bullet_start=bullet_start,
        distinct=frozenset(),
    )


def _is_leader_sym(canon: str) -> bool:
    return bool(canon) and (canon in leaders.WEIGHTS or canon == LEADER_EQUALS_CHAR)


def _fold_leader_run(
    u: str,
    recs: list[tuple],
    i: int,
) -> tuple[int, list[tuple]] | None:
    cls, _, canon, lo, hi, sc = recs[i]
    if cls != SYM or not _is_leader_sym(canon) or (lo > 0 and u[lo - 1] in leaders.WEIGHTS):
        return None
    m, sym_count = i + 1, 1
    while m < len(recs):
        rc, rraw, rcanon, rlo, rhi, _ = recs[m]
        if rc == SPACE and rcanon and not rraw.endswith("\n") and BREAK_CHAR not in rraw:
            m += 1
        elif rc == SYM and _is_leader_sym(rcanon):
            sym_count += 1
            m += 1
        else:
            break
    while m > i + 1 and recs[m - 1][0] == SPACE:
        m -= 1
    if sym_count <= 1:
        return None
    _, _, _, _, hi_end, _ = recs[m - 1]
    lo0 = lo
    if hi_end < len(u) and u[hi_end] in leaders.WEIGHTS:
        return None
    chunk = "".join(rc for _, _, rc, _, _, _ in recs[i:m])
    _, _, _, _, prev_hi, _ = recs[i - 1] if i > 0 else (None, None, None, None, -1, None)
    glued_left = i > 0 and recs[i - 1][0] not in (SPACE, BREAK) and prev_hi == lo
    folded = _fold_token(chunk, not glued_left, not glued_left)
    if folded == chunk:
        return None
    if not folded.strip():
        raw_all = "".join(rr for _, rr, _, _, _, _ in recs[i:m])
        return m, [(SPACE, raw_all, SPACE_CHAR, lo0, hi_end, sc)]
    if len(set(folded)) == 1 and folded[0] in leaders.WEIGHTS:
        if len(folded) < leaders.MIN_WEIGHT:
            return m, [(SYM, u[lo0:hi_end], folded, lo0, hi_end, sc)]
        if any(is_edge(u, x) for x in range(lo0, hi_end)):
            return None
        sym = folded[0]
        sym_recs = [r for r in recs[i:m] if r[0] == SYM]
        if len(sym_recs) >= leaders.MIN_WEIGHT:
            tail = sym_recs[-(leaders.MIN_WEIGHT - 1) :]
            cut = tail[0][3]
            out = [(SYM, u[lo0:cut], sym, lo0, cut, sc)]
            out.extend((SYM, rr, sym, rlo, rhi, rsc) for _, rr, _, rlo, rhi, rsc in tail)
            return m, out
        if hi_end - lo0 < leaders.MIN_WEIGHT:
            return m, [(SYM, u[lo0:hi_end], folded, lo0, hi_end, sc)]
        cut = hi_end - (leaders.MIN_WEIGHT - 1)
        out = [(SYM, u[lo0:cut], sym, lo0, cut, sc)]
        out.extend((SYM, u[p : p + 1], sym, p, p + 1, sc) for p in range(cut, hi_end))
        return m, out
    return None


def _fold_quote_run(recs: list[tuple], i: int) -> tuple[int, list[tuple]] | None:
    cls, _, canon, lo, hi, sc = recs[i]
    if cls != SYM or canon not in SINGLE_QUOTE_FAMILY:
        return None
    m, prev_hi = i + 1, hi
    while m < len(recs):
        rc, _, rcanon, rlo, rhi, _ = recs[m]
        if rc == SYM and rcanon in SINGLE_QUOTE_FAMILY and rlo == prev_hi:
            prev_hi = rhi
            m += 1
        else:
            break
    if m - i <= 1:
        return None
    chunk = "".join(rc for _, _, rc, _, _, _ in recs[i:m])
    folded = _fold_token(chunk, False, False)
    raw_all = "".join(rr for _, rr, _, _, _, _ in recs[i:m])
    return m, [(SYM, raw_all, folded, lo, prev_hi, sc)]


def fold_records(
    u: str,
    recs: list[tuple],
    u_fmt: list[frozenset[str]] | None = None,
) -> list[tuple]:
    """Fold each `WORD` and `SYM` token's `canon` in place without re-tokenizing."""
    out: list[tuple] = []
    i = 0
    while i < len(recs):
        rec = recs[i]
        cls, raw, canon, lo, hi, sc = rec
        if cls not in (WORD, SYM):
            out.append(rec)
            i += 1
            continue
        if cls == SYM and (run := _fold_leader_run(u, recs, i)) is not None:
            i, emitted = run
            out.extend(emitted)
            continue
        if cls == SYM and (prun := _fold_quote_run(recs, i)) is not None:
            i, emitted = prun
            out.extend(emitted)
            continue
        if cls == SYM and canon in MINUS_SIGNS:
            out.append(rec)
            i += 1
            continue
        at = [x for x in range(lo, hi) if not is_edge(u, x)]
        if not at:
            out.append(rec)
            i += 1
            continue
        before = u[lo - 1] if lo > 0 and not is_edge(u, lo - 1) else ""
        if len(at) == len(canon) or not canon.isascii():
            is_held = [_held(canon, k, before, True, True) for k in range(len(canon))]
            if any(is_held):
                parts: list[str] = []
                k = 0
                while k < len(canon):
                    h = is_held[k]
                    j = k + 1
                    while j < len(canon) and is_held[j] == h:
                        j += 1
                    if h:
                        parts.append(canon[k:j])
                    else:
                        at_start = i == 0 and k == 0
                        parts.append(
                            _fold_token(
                                canon[k:j],
                                False,
                                at_start,
                            )
                        )
                    k = j
                folded = "".join(parts)
            else:
                folded = _fold_token(canon, False, i == 0)
        else:
            folded = _fold_token(canon, False, i == 0)
        if folded == canon:
            out.append(rec)
        elif not folded and cls == SYM:
            i += 1
            continue
        elif not folded.strip() and cls == SYM:
            out.append((SPACE, raw, SPACE_CHAR, lo, hi, sc))
        elif cls == SYM and all(ucd.isalpha(ch) for ch in folded):
            out.append((WORD, raw, folded, lo, hi, sc))
        else:
            out.append((cls, raw, folded, lo, hi, sc))
        i += 1
    return out
