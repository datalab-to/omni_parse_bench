"""Segment-level format-mark alignment helpers for the reader's builder (`segwrite.py`, `recemit.py`).

Keeps per-character format marks aligned across unescape, math projection (always lazy for math
spans), caret raising, comb deletions, and token slicing.
"""

from ...math import mathread
from . import markmap
from .records import FmtSeg
from .tags import Scan, is_edge


def subseq_marks(
    old: str, old_fc: tuple[object, ...], new: str, default: frozenset[str]
) -> tuple[object, ...]:
    """Aligns `old_fc` onto `new` when `new` is derived from `old` by character deletions."""
    out: list[object] = []
    x, n = 0, len(old)
    for ch in new:
        while x < n and old[x] != ch:
            x += 1
        if x < n:
            out.append(old_fc[x])
            x += 1
        else:
            out.append(out[-1] if out else default)
    return tuple(out)


def align_unescape(old_segs: list, new_segs: list, fmt_segs: list[FmtSeg]) -> list[FmtSeg]:
    out: list[FmtSeg] = []
    for (ot, _), (nt, _), f in zip(old_segs, new_segs, fmt_segs, strict=True):
        if ot == nt:
            out.append(f)
        else:
            out.append(FmtSeg(subseq_marks(ot, f.chars, nt, frozenset()), f.in_code, f.inert, f.script_depth))
    return out


def _flatten_fmt_segs(pre_segs: list, fmt_segs: list[FmtSeg]):
    line = "".join(t for t, _ in pre_segs)
    line_fmts = [m for f in fmt_segs for m in f.chars]
    line_code = [f.in_code for f in fmt_segs for _ in f.chars]
    line_inert = [f.inert for f in fmt_segs for _ in f.chars]
    return line, line_fmts, line_code, line_inert


def align_project_math(
    pre_segs: list,
    post_segs: list,
    fmt_segs: list,
    spans_list: list[tuple[int, int]],
    sources: list[str],
    run_tag,
) -> list:
    """Keeps `fmt_segs` aligned across `mathread.project_math` using the exact `spans_list` computed by
    `project_math`. A span takes the marks of each character from `mathread.rendered_span` of its source in
    `sources`, the call that rendered it: segment by segment, character by character."""
    if not spans_list and post_segs == pre_segs:
        return fmt_segs
    line_text, line_fmts, line_code, line_inert = _flatten_fmt_segs(pre_segs, fmt_segs)

    out_fmts: list = []
    pos, si = 0, 0
    span_marks: list[tuple[frozenset[str], ...]] = []  # the marks of the further runs of the span being read
    for pt, pm in post_segs:
        if run_tag in pm and span_marks:
            out_fmts.append(FmtSeg(span_marks.pop(0)))
            continue
        span_marks = []
        if si < len(spans_list) and pos == spans_list[si][0]:
            s0, s1 = spans_list[si]
            src = sources[si]
            si += 1
            pos = s1
            span_fmts = line_fmts[s0:s1]
            base_fmt = frozenset.intersection(*span_fmts) if span_fmts else frozenset()
            in_code = any(line_code[s0:s1])
            inert = any(line_inert[s0:s1])
            if inert:
                out_fmts.append(FmtSeg((frozenset(),) * len(pt), in_code, inert))
            elif in_code:
                out_fmts.append(FmtSeg((base_fmt,) * len(pt), in_code, inert))
            else:
                span = mathread.rendered_span(src)
                span_marks = [tuple(base_fmt | m for m in seg) for seg in span.marks]
                out_fmts.append(FmtSeg(span_marks.pop(0), in_code, inert))
        else:
            end = min(pos + len(pt), len(line_fmts))
            fc = tuple(line_fmts[pos:end])
            if len(fc) < len(pt):
                pad = fc[-1] if fc else frozenset()
                fc = fc + (pad,) * (len(pt) - len(fc))
            in_code = any(line_code[pos:end])
            inert = any(line_inert[pos:end])
            out_fmts.append(FmtSeg(fc, in_code, inert))
            pos = end
    return out_fmts


def align_raise_carets(pre_segs: list, post_segs: list, fmt_segs: list[FmtSeg]) -> list[FmtSeg]:
    """Keeps `fmt_segs` aligned across `carets.raise_carets`."""
    line, line_fmts, line_code, line_inert = _flatten_fmt_segs(pre_segs, fmt_segs)
    out: list[FmtSeg] = []
    pos = 0
    for pt, _ in post_segs:
        if not pt:
            out.append(FmtSeg(()))
            continue
        if line.startswith(pt, pos):
            end = pos + len(pt)
            out.append(FmtSeg(tuple(line_fmts[pos:end]), any(line_code[pos:end]), any(line_inert[pos:end])))
            pos = end
            continue
        if pos < len(line) and line[pos] == "^":
            pos += 1
        braced = pos < len(line) and line[pos] == "{"
        if braced:
            pos += 1
        raw_exp = line[pos : pos + len(pt)]
        glyphs = pt != raw_exp
        exp_fc: list[object] = []
        for d in range(len(pt)):
            idx = min(pos + d, len(line_fmts) - 1) if line_fmts else -1
            m = line_fmts[idx] if idx >= 0 else frozenset()
            is_inert = line_inert[idx] if idx >= 0 else False
            is_code = line_code[idx] if idx >= 0 else False
            if type(m) is not frozenset:
                exp_fc.append(m)
            elif is_inert or is_code or (m & {"sup", "sub", "code"}):
                exp_fc.append(m)
            elif glyphs:
                exp_fc.append(markmap.glyph_marks(m, "sup"))
            else:
                exp_fc.append(m | {"sup"})
        end = min(pos + len(pt), len(line_fmts))
        out.append(FmtSeg(tuple(exp_fc), any(line_code[pos:end]), any(line_inert[pos:end])))
        pos += len(pt) + (1 if braced else 0)
    return out


def slice_marks(u: str, u_fmt: list, lo: int, hi: int, text: str) -> tuple[object, ...]:
    """Per-character format marks for `text` taken from `u[lo:hi]`."""
    n = len(text)
    if n == 0:
        return ()
    span = u[lo:hi]
    if hi - lo == n and (not isinstance(span, Scan) or (not span.opens and not span.closes)):
        return tuple(u_fmt[lo:hi])
    idxs = [x for x in range(lo, hi) if not is_edge(u, x)]
    if len(idxs) == n:
        return tuple(u_fmt[x] for x in idxs)
    if not idxs:
        return (frozenset(),) * n
    out: list[object] = []
    p, m = 0, len(idxs)
    for ch in text:
        while p < m and u[idxs[p]] != ch:
            p += 1
        if p < m:
            out.append(u_fmt[idxs[p]])
            p += 1
        else:
            out.append(u_fmt[idxs[min(len(out), m - 1)]])
    return tuple(out)
