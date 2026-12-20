"""No-invented-text test family (law "A page invents text when a run of its content cells lies in no covered
window")."""

import bisect
from typing import NamedTuple

from omni_parse_bench import page as reading
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops, schema
from omni_parse_bench.scorers.unit_tests.schema import Mark


class NoInventedText(NamedTuple):
    """`no_invented_text` parameters: `content`, `extra`, `run`, `min_span`, `edit_rate`, `scope`."""

    content: str
    extra: tuple[str, ...] = ()
    run: int = schema.DEFAULTS["no_invented_text"]["run"]
    min_span: int = schema.DEFAULTS["no_invented_text"]["min_span"]
    edit_rate: int = schema.DEFAULTS["no_invented_text"]["edit_rate"]
    scope: str = "text"


def no_invented_text(t: NoInventedText, v: reading.Reading) -> Mark:
    """No run of `t.run` consecutive content cells in `t.scope` lies in no covered window."""
    pc = ops.page_cache()
    key = ("no_invented_verdict", t, v, ops.equiv_key())
    if pc is not None and (cached := pc.get(key)) is not None:
        return cached
    res = _verdict(t, v)
    if pc is not None:
        pc[key] = res
    return res


def _verdict(t: NoInventedText, v: reading.Reading) -> Mark:
    """The verdict on the one reading `v`: a function of the test, the output and the declaration in force."""
    page = _page(t.content, t.extra, ops.equiv_key())
    toks = v.tokens()
    units = _units(toks, t.scope)
    reads = _Reads(toks)
    found = [_cover(toks, a, b, page, t, reads) for a, b in units]
    best, best_txt = _longest_run(toks, units, found)
    if best >= t.run:
        return False, _invented(best, best_txt)
    return True, ""


def _invented(best: int, best_txt: str) -> str:
    return f"{best} content cells in a row that the page's text does not hold: {best_txt.strip()[:40]!r}"


def _longest_run(toks, units, found) -> tuple[int, str]:
    """The longest run of content cells in no covered window, and its text."""
    covered = [[] for _ in toks]
    for (a, _), (owner, flags) in zip(units, found, strict=True):
        for k, flag in zip(owner, flags, strict=True):
            covered[a + k].append(flag)
    best = cur = 0
    cur_txt = best_txt = ""
    for tok, flags in zip(toks, covered, strict=True):
        if not flags:
            cur_txt += tok.text if cur else ""
            continue
        if cur:
            cur_txt += tok.text
        for flag in flags:
            if flag:
                cur, cur_txt = 0, ""
                continue
            if not cur:
                cur_txt = tok.text
            cur += 1
            if cur > best:
                best, best_txt = cur, cur_txt
    return best, best_txt


class Page(NamedTuple):
    toks: list
    seqs: list


def _page(content: str, extra: tuple[str, ...], declared: tuple | None) -> Page:
    """The gold page read by the one reader (`extra` strings as blocks of their own), and its cells."""
    pc = ops.page_cache()
    key = ("no_invented_page", content, extra, declared)
    if pc is not None and (cached := pc.get(key)) is not None:
        return cached
    paras = [content, *(e for e in extra if classes.content_cells(e) >= 1)]
    toks = ops.tokens_of_gold("\n\n".join(paras))
    cells_ = ops.word_cells(toks, gold=False)
    res = Page(toks, ops.site_readings(cells_, toks))
    if pc is not None:
        pc[key] = res
    return res


def _units(toks, scope: str) -> list[tuple[int, int]]:
    """The units of the output of `scope`: runs of its tokens in one block or one table cell."""
    out, start, prev = [], None, None
    for i in range(len(toks) + 1):
        if i < len(toks) and ops.in_scope(toks[i], scope):
            key = (toks[i].block, toks[i].cell)
            if start is None:
                start, prev = i, key
            elif key != prev:
                out.append((start, i))
                start, prev = i, key
        elif start is not None:
            out.append((start, i))
            start, prev = None, None
    return out


def max_window(t: NoInventedText) -> int:
    """The most content cells a window with edits may hold: `max(2 * run, 4 * min_span)`."""
    return max(2 * t.run, 4 * t.min_span)


def _cell_weight(c) -> int:
    return classes.content_cells(c.sym)


def _cover(
    toks, a: int, b: int, page: Page, t: NoInventedText, reads: "_Reads"
) -> tuple[list[int], list[bool]]:
    """For the unit `toks[a:b]`: `(owner, flags)` per content cell of the unit."""
    readings = reads.of(a, b)
    if not readings:
        return [], []
    base_cells, (base_opt, base_weights, base_prefix), _ = readings[0]
    owner = [c.tok - a for c, w in zip(base_cells, base_weights, strict=True) for _ in range(w)]
    if not owner:
        return owner, []
    flags = [False] * len(owner)
    window = max_window(t)
    for unit_cells, _, keep in readings:
        for p_cells in page.seqs:
            if all(flags):
                break
            known = [
                all(flags[base_prefix[at] : base_prefix[at + 1]])
                for at in (range(len(unit_cells)) if keep is None else keep)
            ]
            by_cell = ops.covered(unit_cells, p_cells, t.min_span, t.edit_rate, window, known)
            for e, flag in enumerate(by_cell):
                if flag:
                    at = e if keep is None else keep[e]
                    lo, hi = base_prefix[at], base_prefix[at + 1]
                    flags[lo:hi] = [True] * (hi - lo)
    optional = [opt for opt, w in zip(base_opt, base_weights, strict=True) for _ in range(w)]
    if any(optional):
        for rng in (range(len(flags)), range(len(flags) - 1, -1, -1)):
            for i in rng:
                if optional[i] and not flags[i]:
                    flags[i] = (
                        (i > 0 and flags[i - 1]) if rng.step > 0 else (i + 1 < len(flags) and flags[i + 1])
                    )
    return owner, flags


class _Reads:
    """The cells of the output read once, whole, as the one reader reads it, and cut per unit."""

    def __init__(self, toks) -> None:
        cells_ = ops.word_cells(toks, gold=False)
        self._whole = ops.site_readings(cells_, toks)
        self._at = [[c.tok for c in r] for r in self._whole]
        self._kept: dict[tuple[int, int], list[tuple]] = {}
        self._toks = toks

    def of(self, a: int, b: int) -> list[tuple]:
        """The readings of the unit `toks[a:b]`: `(cells, (opt_flags, weights, prefix), keep_map)`."""
        if (a, b) not in self._kept:
            out: list[tuple] = []
            for r, at in zip(self._whole, self._at, strict=True):
                lo, hi = bisect.bisect_left(at, a), bisect.bisect_left(at, b)
                kept = [c for c in r[lo:hi] if ops.counts(self._toks[c.tok])]
                opt = [ops.is_optional_cell(c) for c in kept]
                weights = [_cell_weight(c) for c in kept]
                prefix = [0]
                for w in weights:
                    prefix.append(prefix[-1] + w)
                out.append((kept, (opt, weights, prefix), None))
                if any(c.struck for c in kept):
                    out.append(
                        (
                            [c._replace(optional=False, free=False) if c.struck else c for c in kept],
                            (opt, weights, prefix),
                            None,
                        )
                    )
                if any(opt):
                    bare = [c for c, is_opt in zip(kept, opt, strict=True) if not is_opt]
                    keep = [i for i, is_opt in enumerate(opt) if not is_opt]
                    if bare:
                        out.append((bare, (opt, weights, prefix), keep))
            self._kept[a, b] = out
        return self._kept[a, b]
