"""Segment-level format-mark alignment helpers for the reader's builder (`builder.py`).

Keeps per-character format marks aligned across unescape, math projection (always lazy for math
spans), caret raising, comb deletions, and token slicing.
"""

from . import markmap, texmarks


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


def align_unescape(old_segs: list, new_segs: list, fmt_segs: list) -> list:
    out: list = []
    for (ot, _), (nt, _), (fc, in_code, inert) in zip(old_segs, new_segs, fmt_segs, strict=True):
        if ot == nt:
            out.append((fc, in_code, inert))
        else:
            out.append((subseq_marks(ot, fc, nt, frozenset()), in_code, inert))
    return out


def align_project_math(
    pre_segs: list,
    post_segs: list,
    fmt_segs: list,
    maths_found: list[str],
    spans_list: list[tuple[int, int]],
    math_seg_tag,
) -> tuple[list, list[tuple[frozenset[str], bool, bool]], bool]:
    """Keeps `fmt_segs` aligned across `mathread.project_math` using the exact `spans_list` computed by
    `project_math`, without eagerly parsing any LaTeX math span. Returns `(new_fmt_segs, math_meta,
    has_lazy)` where `math_meta` holds `(base_fmt, in_code, inert)` for each `MATH` placeholder in
    `maths_found`, and `has_lazy` is True when any segment carries lazy `(LazyMathMarks, char_idx)`
    references."""
    if not spans_list and post_segs == pre_segs:
        return fmt_segs, [], False
    # Fast path: uniform `(fmt, in_code, inert)` and every math span became a `_MATH_SEG` placeholder.
    if maths_found and len(maths_found) == len(spans_list) and fmt_segs:
        first_fc, first_code, first_inert = fmt_segs[0]
        if first_fc:
            f0 = first_fc[0]
            if all(
                ic == first_code and inr == first_inert and all(m == f0 for m in fc)
                for fc, ic, inr in fmt_segs
            ):
                out_fmts = [((f0,) * len(pt), first_code, first_inert) for pt, _ in post_segs]
                math_meta = [(f0, first_code, first_inert)] * len(maths_found)
                return out_fmts, math_meta, False
    line_text = "".join(t for t, _ in pre_segs)
    line_fmts = [m for fc, _, _ in fmt_segs for m in fc]
    line_code = [c for fc, c, _ in fmt_segs for _ in fc]
    line_inert = [n for fc, _, n in fmt_segs for _ in fc]

    out_fmts: list = []
    math_meta: list[tuple[frozenset[str], bool, bool]] = []
    has_lazy = False
    pos, si = 0, 0
    for pt, pm in post_segs:
        if si < len(spans_list) and pos == spans_list[si][0]:
            s0, s1 = spans_list[si]
            si += 1
            pos = s1
            src = line_text[s0:s1]
            span_fmts = line_fmts[s0:s1]
            base_fmt = frozenset.intersection(*span_fmts) if span_fmts else frozenset()
            in_code = any(line_code[s0:s1])
            inert = any(line_inert[s0:s1])
            if math_seg_tag in pm:
                math_meta.append((base_fmt, in_code, inert))
                out_fmts.append(((base_fmt,), in_code, inert))
            elif inert:
                out_fmts.append(((frozenset(),) * len(pt), in_code, inert))
            elif in_code:
                out_fmts.append(((base_fmt,) * len(pt), in_code, inert))
            else:
                lazy = texmarks.LazyMathMarks(src, pt, base_fmt, in_code, inert, True)
                fc = tuple((lazy, i) for i in range(len(pt)))
                out_fmts.append((fc, in_code, inert))
                has_lazy = True
        else:
            end = min(pos + len(pt), len(line_fmts))
            fc = tuple(line_fmts[pos:end])
            if len(fc) < len(pt):
                pad = fc[-1] if fc else frozenset()
                fc = fc + (pad,) * (len(pt) - len(fc))
            in_code = any(line_code[pos:end])
            inert = any(line_inert[pos:end])
            out_fmts.append((fc, in_code, inert))
            pos = end
    return out_fmts, math_meta, has_lazy


def align_raise_carets(pre_segs: list, post_segs: list, fmt_segs: list) -> list:
    """Keeps `fmt_segs` aligned across `carets.raise_carets`."""
    line = "".join(t for t, _ in pre_segs)
    line_fmts = [m for fc, _, _ in fmt_segs for m in fc]
    line_code = [c for fc, c, _ in fmt_segs for _ in fc]
    line_inert = [n for fc, _, n in fmt_segs for _ in fc]
    out: list = []
    pos = 0
    for pt, _ in post_segs:
        if not pt:
            out.append(((), False, False))
            continue
        if line.startswith(pt, pos):
            end = pos + len(pt)
            out.append((tuple(line_fmts[pos:end]), any(line_code[pos:end]), any(line_inert[pos:end])))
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
        out.append((tuple(exp_fc), any(line_code[pos:end]), any(line_inert[pos:end])))
        pos += len(pt) + (1 if braced else 0)
    return out


def slice_marks(
    u: str, u_fmt: list, lo: int, hi: int, text: str, sup_open: str, sup_close: str, soft_break: str
) -> tuple[object, ...]:
    """Per-character format marks for `text` taken from `u[lo:hi]`."""
    n = len(text)
    if n == 0:
        return ()
    if hi - lo == n and sup_open not in u[lo:hi] and sup_close not in u[lo:hi]:
        return tuple(u_fmt[lo:hi])
    idxs = [x for x in range(lo, hi) if u[x] not in (sup_open, sup_close)]
    if len(idxs) == n:
        return tuple(u_fmt[x] for x in idxs)
    if not idxs:
        return (frozenset(),) * n
    out: list[object] = []
    p, m = 0, len(idxs)
    for ch in text:
        while p < m and u[idxs[p]] != ch and not (ch == " " and u[idxs[p]] == soft_break):
            p += 1
        if p < m:
            out.append(u_fmt[idxs[p]])
            p += 1
        else:
            out.append(u_fmt[idxs[min(len(out), m - 1)]])
    return tuple(out)


def finalize_marks(raw: tuple[object, ...]) -> object:
    """Return `raw` as-is when all entries are `frozenset`, else wrap in `LazyMixedMarks`."""
    if all(type(e) is frozenset for e in raw):
        return raw
    return texmarks.LazyMixedMarks(raw)
