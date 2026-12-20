"""Math-span delimiter pairing and explicit text/segment/script/exponent projections.

Provides one pairing primitive (`spans`, `read_math`) and the line-level projections used by the reader
and the chain (`math_to_text`, `reading`, `exponents`, `escaped_plain`, `project`, `segments`, `scripts`).
"""

import bisect
from typing import NamedTuple
from itertools import accumulate
import functools

from omni_parse_bench.reading import reader, ucd, views
from omni_parse_bench.reading.reader import tags
from omni_parse_bench.reading.reader.records import CODE_TEXT
from omni_parse_bench.reading.classes import (
    READER_CODE_TAGS,
    TEX_DISPLAY_PREFIXES,
    MATH_ROW_BREAK,
    TEX_SCRIPT_MARKERS,
    COMPARISON_SIGNS,
    DOTLESS_I,
    SCRIPT_MARKUP,
    LINE_END,
    MATH_ASCII_WS_RE,
    MATH_BRACKET_DISPLAY_RE as _BRACKET_MATH,
    MATH_BRACKET_RE as BRACKET,
    MATH_ESCAPE_RE as ESCAPE,
    MATH_LATEX_MARK_RE as _LATEX_MARK,
    MATH_LONE_SCRIPT_RE as _LONE_SCRIPT,
    MATH_OWN_DOLLAR_RE as _OWN_DOLLAR,
    MATH_PAREN_INLINE_RE as _PAREN_MATH,
    MATH_PLAIN_EXPR_RE as _PLAIN_MATH,
    MATH_SPACE_QUAD,
    MATH_UNIT_CHAIN_RE as _UNIT_CHAIN,
    MATH_UNIT_PRODUCT_WS_RE,
    MATH_UNIT_SRC_RE as _UNIT_SRC,
    MathRead,
    Piece,
    SIGN_SCRIPT_FORMS,
    SUPERSCRIPT_DIGITS,
    TEX_SYNTAX_CHARS,
    TEXT_FORMAT_MARKUP,
    UNIT_PRODUCT_SIGNS,
    WORD_RUN_RE,
)

from omni_parse_bench.reading.caps import MATH_SPAN_LETTERS_MAX
from . import katexread, mathspans

_DELIM_LEN = 2
_SUPS = SIGN_SCRIPT_FORMS["-"][0] + SUPERSCRIPT_DIGITS


def spans(plain: str) -> list[tuple[int, int]]:
    """Every math span of `plain` as sorted, distinct `(start, end)` pairs."""
    brackets = _brackets(plain)
    apart = tuple((m.start(), m.end()) for m in brackets)
    found = {(m.start(), m.end()) for m in brackets} | {
        (x.start, x.end) for x in mathspans.find(plain, apart=apart)
    }
    return sorted(found | _bare_lines(plain, found))


def _bare_lines(plain: str, taken: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """The lines of `plain` that are LaTeX and no prose (`\\frac{a}{b}=c` on a line of its own): each is a
    math span, as if it were written in `$$`."""
    if not _LATEX_MARK.search(plain):
        return set()
    out: set[tuple[int, int]] = set()
    taken_sorted = sorted(taken)
    ti = 0
    pos = 0
    for line in LINE_END.split(plain):
        lo, hi = pos + len(line) - len(line.lstrip()), pos + len(line.rstrip())
        pos += len(line) + 1
        while ti < len(taken_sorted) and taken_sorted[ti][1] <= lo:
            ti += 1
        overlaps = ti < len(taken_sorted) and taken_sorted[ti][0] < hi
        body = line.strip()
        if (
            body
            and "$" not in body
            and "\\(" not in body  # a line with a math delimiter of its own is not bare
            and "\\[" not in body
            and _LATEX_MARK.search(body)
            and "__" not in body
            and not mathspans.has_bare_word(body)
            and not overlaps
            and katexread.to_text(body, True) is not None
        ):
            out.add((lo, hi))
    return out


def read_math(
    q: views.Seq, *, keep_blanks: bool = False
) -> tuple[views.Seq, list[mathspans.Span], list[mathspans.Span]]:
    """Read `\\(..\\)`, `\\[..\\]`, and dollar-delimited math spans of a text view once for both the text
    and equation paths."""
    parens: list[mathspans.Span] = []
    held: list[tuple[int, int]] = []
    placed: list[tuple[int, int]] = []
    apart: list[tuple[int, int]] = []
    if "\\[" in q.s or "\\(" in q.s:
        q = q.sub(_BRACKET_MATH, lambda m: f"$${m[1]}$$")
        kept: list[tuple[str, str | None, bool]] = []

        def paren(m: object) -> str:
            t = _display_or_paren(m[0], m[1], keep_blanks=keep_blanks)
            kept.append((m[1], t, t != m[0]))
            return f"${m[1]}$" if t is None else t

        q = q.sub(_PAREN_MATH, paren, placed)
        for (a, b), (body, t, read) in zip(placed, kept, strict=True):
            if not _OWN_DOLLAR.search(body):
                apart.append((a, b))
            if t is None:
                held += [(a, b - 1)]
            if t is not None or body.strip():
                parens.append(mathspans.Span(a, b, body, read, False))
    # Hold unread `\(..\)` dollars so outer `find` does not pair them with surrounding text.
    if held:
        hold = tags.unassigned(q.s, 1)[0]
        chars = list(q.s)
        for a, b in held:
            chars[a] = chars[b] = hold
        fed = "".join(chars)
    else:
        fed = q.s
    found = [
        x._replace(body=q.s[x.start + (d := 2 if x.display else 1) : x.end - d])
        for x in mathspans.find(fed, apart=tuple(apart))
    ]
    if held:
        for a, b in held:
            found += [
                x._replace(start=x.start + a, end=x.end + a)
                for x in mathspans.find(q.s[a : b + 1])
                if (x.start, x.end) == (0, b + 1 - a)
            ]
        found.sort(key=lambda x: x.start)
    return q, parens, found


def math_to_text(s: str, *, keep_blanks: bool = False, keep_forms: bool = False) -> str:
    """Replace readable math spans in `s` with their plain-text KaTeX projection. With `keep_forms` a span's
    raised and lowered scripts are written as their glyphs (`$x_1$` is `x₁`), the form the Cased fold
    keeps."""
    if "$" not in s and "\\(" not in s and "\\[" not in s:
        return s
    q, _, found = read_math(views.Seq(s), keep_blanks=keep_blanks)
    s = q.s
    out, i = [], 0
    for span in found:
        if span.display:
            t = _display_or_paren(s[span.start : span.end], span.body, keep_blanks=keep_blanks)
            if t is None or t == s[span.start : span.end]:
                continue
        elif span.read:
            t = _read(span.body, keep_blanks=keep_blanks)
            if keep_forms:
                t = exponents(s[span.start : span.end], t)
        else:
            continue
        out += [s[i : span.start], t]
        i = span.end
    return "".join(out) + s[i:]


@functools.lru_cache(maxsize=16384)
def reading(src: str, keep_blanks: bool = False) -> str:
    """Gold text fold of one math span."""
    try:
        read = math_to_text(src, keep_blanks=keep_blanks)
    except Exception:
        return src
    return read  # (a span that draws only blanks reads as nothing: a spacing command draws nothing)


def _nfc(text: str) -> str:
    """`text` in NFC, but for the quad of `\\quad` (U+2001): NFC writes it as the em space U+2003, which is
    the wide space of `\\;`, and the quad bounds a piece where the wide space draws nothing."""
    return MATH_SPACE_QUAD.join(ucd.normalize("NFC", part) for part in text.split(MATH_SPACE_QUAD))


def exponents(tex: str, read: str) -> str:
    """The span as the walk draws it, numeric and charge scripts as their Unicode glyphs; `read` when the
    walk draws nothing."""
    drawn = _drawn_span(tex, render=False)
    return "".join(t for t, _ in drawn.segs) if drawn is not None else read


def reading_with_parts(tex: str, *, keep_blanks: bool = False) -> MathRead:
    """One-walk projection `MathRead(text, pieces)` where `pieces` concatenate to `text`."""
    if mathspans.strip_delimiters(tex.strip()).strip():
        raw = katexread.read_pieces(tex)
        if raw:
            pieces = tuple(
                Piece(
                    _nfc(_undotted(p.text, tex)),
                    p.script,
                    p.marks,
                    boundary=p.boundary,
                    prose=p.prose,
                    stacked=p.stacked,
                )
                for p in raw
            )
            return MathRead("".join(p.text for p in pieces), pieces)
    return MathRead(tex, (Piece(tex),))


def escaped_plain(s: str) -> str:
    """Replace math spans holding only an escaped plain symbol (`\\$`, `\\%`, `\\#`, `\\&`, `\\_`)
    with the symbol."""
    brackets = _brackets(s)
    apart = tuple((m.start(), m.end()) for m in brackets)
    found = {(m.start(), m.end(), m[0][2:-2]) for m in brackets}
    found |= {(x.start, x.end, x.body) for x in mathspans.find(s, apart=apart)}
    out, pos = [], 0
    for a, b, body in sorted(found):
        if a < pos or not ESCAPE.search(body):
            continue
        plain = ESCAPE.sub(r"\1", body.strip())
        if mathspans.has_markup(plain) or (
            WORD_RUN_RE.fullmatch(plain) and len(plain) <= MATH_SPAN_LETTERS_MAX
        ):
            continue
        if any(c in COMPARISON_SIGNS for c in plain):
            continue  # (a relation is an equation: `$a=b \\%$` stays math, its printed sign the equation's)
        out += [s[pos:a], plain]
        pos = b
    return "".join(out) + s[pos:]


def unescape_dollars(segs: list) -> tuple[list, frozenset[int]]:
    """Rewrite `\\$` to `$` across `segs` and return the unescaped offsets so they never act as delimiters."""
    escaped: set[int] = set()
    plain, pos = [], 0
    for text, markup in segs:
        head, *rest = text.split("\\$")
        for part in rest:
            escaped.add(pos + len(head))
            head += "$" + part
        plain.append((head, markup))
        pos += len(head)
    return plain, frozenset(escaped)


def unescape(segs: list) -> tuple[list, frozenset[int]]:
    """Run `unescape_dollars` when `\\$` appears in `segs`."""
    if any("\\$" in t for t, _ in segs):
        return unescape_dollars(segs)
    return segs, frozenset()


class Projection(NamedTuple):
    """A line with its maths spans drawn: its segments, the place of every span in the line, and the TeX
    source each span was read from (the page's raised and lowered runs written in, as the span renders
    them)."""

    segs: list
    spans: list[tuple[int, int]]
    sources: list[str]


def project_math(segs: list, escaped: frozenset[int], baseline: bool = False) -> Projection:
    """`segs` with each maths span drawn as the tokens of its rendering (A2: one reading); the page's raised
    and lowered runs are written into the spans first unless the line is a baseline line."""
    pos_map: list[int] | None = None
    if not baseline and any("sub" in m or "sup" in m for _, m in segs):
        segs, pos_map = scripts(segs)
    placed, found, proj_spans = segments(segs, True, escaped)
    sources = list(found)
    if pos_map is not None:
        proj_spans = [(pos_map[a], pos_map[b]) for a, b in proj_spans]
    placed, found = _inline_plain(placed, found)
    return Projection(_rendered(placed, found), proj_spans, sources)


class RenderedSpan(NamedTuple):
    """A maths span as the text view renders it: its segments, each `(text, tags)`, and for each
    segment the marks of each of its characters (format marks, script and stacking; none on a blank)."""

    segs: tuple[tuple[str, frozenset[str]], ...]
    marks: tuple[tuple[frozenset[str], ...], ...]


def _char_marks(text: str, marks: frozenset[str]) -> tuple[frozenset[str], ...]:
    """The marks of each drawn character: the run's, and those its glyph is written with (a typed `𝐱` is the
    bold `x` that `\\mathbf{x}` draws, a typed `²` the raised `2`)."""
    return tuple(frozenset() if ucd.isspace(ch) else marks | reader.written_marks(ch) for ch in text)


def _undotted(text: str, src: str) -> str:
    """KaTeX draws the dotless `ı` under an accent: the letter was a dotted `i`."""
    if DOTLESS_I in text and DOTLESS_I not in src and "\\imath" not in src:
        return text.replace(DOTLESS_I, "i")
    return text


@functools.lru_cache(maxsize=16384)
def rendered_span(src: str) -> RenderedSpan:
    """The segments `src` renders as, with the marks of each character: a script with no glyph (`^b`) is a
    raised segment, as `<sup>b</sup>` is."""
    if not mathspans.strip_delimiters(src.strip()).strip():
        return RenderedSpan((), ())  # an empty maths span draws nothing: yield no tokens
    if (drawn := _drawn_span(src, render=True)) is not None:
        return drawn
    # a span the walk reads as nothing is read as written (`$^{}$` draws nothing: it stays its own text)
    read = katexread.read_span(src, render=True)
    tag = _span_tag(read)
    t = "" if read.marked else reading(src)
    t = t if t.strip() else src
    return RenderedSpan(((t, tag),), ((frozenset(),) * len(t),))


def _span_tag(read: katexread.SpanRead) -> frozenset[str]:
    return frozenset({tags.MATH_FOLD_TAG}) | (
        frozenset({read.raised_form}) if read.raised_form else frozenset()
    )


@functools.lru_cache(maxsize=16384)
def _drawn_span(src: str, *, render: bool) -> RenderedSpan | None:
    """The segments the walk draws for `src`, with the marks of each character, or None when it draws
    nothing: a lone raised or lowered run of letters is its script, as `<sup>b</sup>` is."""
    read = katexread.read_span(src, render=render)
    tag = _span_tag(read)
    if read.runs:
        segs = []
        marks = []
        for n, (raw, form, run_marks) in enumerate(read.runs):
            piece = _nfc(_undotted(raw, src))
            seg_tags = tag | form | (run_marks & TEXT_FORMAT_MARKUP)
            segs.append((piece, seg_tags | {tags.RUN_PIECE_TAG} if n else seg_tags))
            marks.append(_char_marks(piece, run_marks | form))
        return RenderedSpan(tuple(segs), tuple(marks))
    script_marks = frozenset().union(*(m.marks for m in read.marked if m.marks & SCRIPT_MARKUP))
    if read.raised_form and (lone := _LONE_SCRIPT.fullmatch(mathspans.strip_delimiters(src.strip()))):
        return RenderedSpan(((lone[1], tag),), (_char_marks(lone[1], script_marks),))
    if (
        read.raised_form
        and (shape := read.shape) is not None
        and not shape.base
        and not any(ch in shape.script for ch in TEX_SYNTAX_CHARS)
    ):
        return RenderedSpan(((shape.script, tag),), (_char_marks(shape.script, script_marks),))
    texts = [_nfc(_undotted(m.text, src)) for m in read.marked]
    drawn = "".join(texts)
    if not drawn.strip():
        return None
    if render:
        # (one segment per run of marks: a script written as its glyphs is a raised or lowered segment, as
        # one written as a run of its form is, and a run's format marks are its markup, as an HTML run's are)
        kept = SCRIPT_MARKUP | TEXT_FORMAT_MARKUP
        # (a row break the renderer draws is its own segment, a break of the page's rows, as between two
        # display blocks)
        drawn_segs: list = []
        seg_marks: list = []
        for n, (t, m) in enumerate(zip(texts, read.marked, strict=True)):
            parts = t.split(MATH_ROW_BREAK)
            rows = [p for part in parts[1:] for p in ((MATH_ROW_BREAK, True), (part, False))]
            pieces = [(parts[0], False), *rows]
            for k, (piece, brk) in enumerate(pieces):
                if piece or not k:
                    drawn_segs.append(
                        (
                            piece,
                            tag
                            | (m.marks & kept)
                            | ({tags.RUN_PIECE_TAG} if n or k else frozenset())
                            | ({tags.MATH_BREAK_TAG} if brk else frozenset()),
                        )
                    )
                    seg_marks.append(_char_marks(piece, m.marks))
        return RenderedSpan(tuple(drawn_segs), tuple(seg_marks))
    marks = tuple(c for t, m in zip(texts, read.marked, strict=True) for c in _char_marks(t, m.marks))
    return RenderedSpan(((drawn, tag),), (marks,))


def _rendered(segs: list, found: list[str]) -> list:
    """`segs` with each math placeholder replaced by the segments its source renders as."""
    rest = list(found)
    out: list = []
    after_display = False
    for x, (t, m) in enumerate(segs):
        if tags.MATH_SEG_TAG in m:
            src = rest.pop(0)
            span = rendered_span(src)
            out += [(text, (m - {tags.MATH_SEG_TAG}) | seg_tags) for text, seg_tags in span.segs]
            after_display = src.startswith(TEX_DISPLAY_PREFIXES)
            continue
        if (
            after_display
            and not t.strip()
            and x + 1 < len(segs)
            and tags.MATH_SEG_TAG in segs[x + 1][1]
            and rest[0].startswith(TEX_DISPLAY_PREFIXES)
        ):
            # (a display span is a block of its own: the blank between two displays is a break of the
            # page's rows, as the row break of an aligned display is)
            out.append((t, (m - {tags.SOFT_TAG}) | {tags.MATH_BREAK_TAG, tags.MATH_FOLD_TAG}))
            continue
        after_display = False
        out.append((t, m))
    return out


def segments(
    segs: list,
    across_markup: bool = False,
    escaped: frozenset[int] = frozenset(),
    bare_lines: bool = False,
) -> tuple[list, list[str], list[tuple[int, int]]]:
    """Replace each math span in `segs` with a `MATH_SEG_TAG` placeholder,
    returning `(segments, sources, spans)`. A dollar sign the page escaped (`\\$`) is escaped in the source of
    a span that holds it: `$\\text{\\$}5$` is the span it was written."""
    out, srcs, spans_out = _split_spans(segs, across_markup, escaped, bare_lines)
    if escaped and srcs:
        srcs = [_reescaped(src, a, escaped) for src, (a, _) in zip(srcs, spans_out, strict=True)]
    return out, srcs, spans_out


def _reescaped(src: str, start: int, escaped: frozenset[int]) -> str:
    """`src` (the text from `start`) with a backslash before each dollar sign that stood escaped."""
    if not any(start <= x < start + len(src) for x in escaped):
        return src
    return "".join("\\$" if start + k in escaped else ch for k, ch in enumerate(src))


_CODE_MARKUP = READER_CODE_TAGS | {CODE_TEXT}


def _split_spans(
    segs: list,
    across_markup: bool = False,
    escaped: frozenset[int] = frozenset(),
    bare_lines: bool = False,
) -> tuple[list, list[str], list[tuple[int, int]]]:
    plain = "".join(t for t, _ in segs)
    if not any(mark in plain for mark in ("$", "\\", *(TEX_SCRIPT_MARKERS if bare_lines else ""))):
        return segs, [], []
    joined: list = []
    parts: list[str] = []
    cur_m = None
    for text, markup in segs:
        if parts and cur_m == markup and tags.SOFT_TAG not in markup:
            parts.append(text)
        else:
            if parts:
                joined.append(("".join(parts), cur_m))
            parts = [text]
            cur_m = markup
    if parts:
        joined.append(("".join(parts), cur_m))
    segs = joined
    real = "".join(t for t, _ in segs)
    ends = list(accumulate(len(t) for t, _ in segs))
    soft_ranges = [(ends[k - 1] if k else 0, ends[k]) for k, (_, m) in enumerate(segs) if tags.SOFT_TAG in m]
    # (text written in code is no maths: its dollars and backslashes neither open nor close a span)
    code = {
        x for k, (t, m) in enumerate(segs) if m & _CODE_MARKUP for x in range(ends[k] - len(t), ends[k])
    }
    if escaped or code:
        inert = tags.unassigned(real, 1)[0]
        plain = "".join(inert if x in escaped or x in code else c for x, c in enumerate(real))
    else:
        plain = real
    found = spans(plain)

    def over_lines(x) -> bool:
        """A span goes over its source line breaks, which draw nothing in it."""
        return any(a < x[1] and x[0] < b for a, b in soft_ranges)

    if across_markup or any(over_lines(x) and x[1] > ends[bisect.bisect_right(ends, x[0])] for x in found):
        return across(segs, real, found)
    out: list = []
    srcs: list[str] = []
    out_spans: list[tuple[int, int]] = []
    pos = 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        at = lo
        for s0, s1 in found:
            if s0 >= at and s1 <= hi:
                if s0 > at:
                    out.append((real[at:s0], markup))
                out.append((tags.MATH_FILL, markup | {tags.MATH_SEG_TAG}))
                srcs.append(real[s0:s1])
                out_spans.append((s0, s1))
                at = s1
        if at < hi:
            out.append((real[at:hi], markup))
        pos = hi
    return out, srcs, out_spans


def across(segs: list, plain: str, found: list) -> tuple[list, list[str], list[tuple[int, int]]]:
    """Replace math spans that cross inline markup boundaries, returning `(segments, sources, spans)`."""
    bounds, pos = [], 0
    for text, markup in segs:
        bounds.append((pos, pos + len(text), markup))
        pos += len(text)
    out: list = []
    srcs: list[str] = []
    out_spans: list[tuple[int, int]] = []
    ends = [b for _, b, _ in bounds]

    def overlapping(lo: int, hi: int):
        k = bisect.bisect_right(ends, lo)
        while k < len(bounds) and bounds[k][0] < hi:
            yield bounds[k]
            k += 1

    def copy(lo: int, hi: int) -> None:
        for a, b, markup in overlapping(lo, hi):
            x, y = max(a, lo), min(b, hi)
            if x < y:
                out.append((plain[x:y], markup))

    cur = 0
    for s0, s1 in found:
        if s0 < cur:
            continue
        copy(cur, s0)
        common = frozenset.intersection(*[m for _, _, m in overlapping(s0, s1)])
        out.append((tags.MATH_FILL, common | {tags.MATH_SEG_TAG}))
        srcs.append(_with_struck_runs(plain, s0, s1, list(overlapping(s0, s1))))
        out_spans.append((s0, s1))
        cur = s1
    copy(cur, len(plain))
    return out, srcs, out_spans


def _with_struck_runs(plain: str, s0: int, s1: int, pieces: list) -> str:
    """The source of a math span with each run the page struck through (`<del>b</del>` inside the span) as
    `\\sout{..}`, so that its rendering keeps the strike."""
    if pieces and all("s" in markup for _, _, markup in pieces):
        return plain[
            s0:s1
        ]  # a span struck whole is struck by its segment's markup, not by a `\\sout` around its `$`
    out: list[str] = []
    for a, b, markup in pieces:
        text = plain[max(a, s0) : min(b, s1)]
        out.append(f"\\sout{{{text}}}" if "s" in markup and text.strip() else text)
    return "".join(out)


def scripts(segs: list) -> tuple[list, list[int] | None]:
    """Rewrite `<sub>`/`<sup>` segments inside math spans to `_x`/`^x`,
    returning `(segments, post_to_pre_offset_map)`."""
    plain = "".join(t for t, _ in segs)
    if "$" not in plain and "\\" not in plain:
        return segs, None
    found = spans(plain)
    out: list = []
    pos_map: list[int] = []
    pos = 0
    fi = 0
    for text, markup in segs:
        lo, hi = pos, pos + len(text)
        pos = hi
        while fi < len(found) and found[fi][1] <= lo:
            fi += 1
        in_span = fi < len(found) and found[fi][0] <= lo and hi <= found[fi][1]
        mark = "_" if "sub" in markup else "^" if "sup" in markup else ""
        if mark == "^" and ucd.isdigit(text):
            mark = ""
        if mark and text and in_span and plain[lo - 1 : lo] != mark:
            pos_map.append(lo)
            if len(text) > 1:
                pos_map.append(lo)
            pos_map.extend(range(lo, hi))
            if len(text) > 1:
                pos_map.append(hi)
            text = mark + (text if len(text) == 1 else "{" + text + "}")
            markup = markup - {"sub", "sup"}
        else:
            pos_map.extend(range(lo, hi))
        out.append((text, markup))
    pos_map.append(pos)
    return out, pos_map


# ------------------------------------------------------------------------------------------ helpers


def _brackets(plain: str) -> list:
    end = max(plain.rfind("\\)"), plain.rfind("\\]"))
    if end < 0:
        return []
    return [
        m
        for m in BRACKET.finditer(plain, 0, end + _DELIM_LEN)
        if "$" not in m[0][_DELIM_LEN:-_DELIM_LEN] and m[0][_DELIM_LEN:-_DELIM_LEN].strip()
    ]


def _display_or_paren(whole: str, body: str, *, keep_blanks: bool = False) -> str | None:
    if "__" in body:
        return None
    if mathspans.too_long(body):
        return whole
    if not mathspans.has_markup(body) and body != body.strip() and "$" in body:
        return None
    return _read(body, display=True, keep_blanks=keep_blanks)


def _read(body: str, *, display: bool = False, keep_blanks: bool = False) -> str:
    t = katexread.to_text(body, display)
    return body if t is None else t


def _unit_chain(src: str) -> str | None:
    body = mathspans.strip_delimiters(src.strip())
    if not _UNIT_SRC.fullmatch(body) or "^" not in body:
        return None
    glyph = exponents(src, body.replace("{", "").replace("}", ""))
    # (a quad is a piece boundary, no blank between units: only the blanks of the source are collapsed)
    glyph = MATH_UNIT_PRODUCT_WS_RE.sub(r"\1", MATH_ASCII_WS_RE.sub(" ", glyph.strip()))
    # the KaTeX read folds `⋅` to `·`: the chain keeps the product sign as the source wrote it
    written = [c for c in body if c in UNIT_PRODUCT_SIGNS]
    if len(written) == sum(c in UNIT_PRODUCT_SIGNS for c in glyph):
        signs = iter(written)
        glyph = "".join(next(signs) if c in UNIT_PRODUCT_SIGNS else c for c in glyph)
    return glyph if _UNIT_CHAIN.fullmatch(glyph) and any(c in _SUPS for c in glyph) else None


def strikes(src: str) -> bool:
    """Whether the maths `src` strikes a run through (`\\sout{..}`, `\\st{..}`): KaTeX draws it, which is
    what says so, not the TeX source."""
    return katexread.has_strike(mathspans.strip_delimiters(src.strip()))


def _inline_plain(segs: list, found: list[str]) -> tuple[list, list[str]]:
    if not found:
        return segs, found
    rest = list(found)
    out: list = []
    kept: list[str] = []
    for x, (text, markup) in enumerate(segs):
        if tags.MATH_SEG_TAG in markup:
            src = rest.pop(0)
            read = reading(src).strip()
            if (
                _PLAIN_MATH.fullmatch(read)
                and not any(c in src for c in TEX_SYNTAX_CHARS[1:])
                and not strikes(src)
            ):
                before = "".join(t for t, _ in out)
                after = segs[x + 1][0] if x + 1 < len(segs) else ""
                between = (
                    ucd.isspace(before[-1:]) and ucd.isdigit(before.rstrip()[-1:]) and ucd.isdigit(after[:1])
                )
                if len(read) == 1 and between:
                    read += " "  # keep binary operator separate from the second number's sign
                out.append((read, markup - {tags.MATH_SEG_TAG}))
                continue
            if (chain_read := _unit_chain(src)) is not None:
                out.append((chain_read, markup - {tags.MATH_SEG_TAG}))
                continue
            kept.append(src)
        out.append((text, markup))
    return out, kept
