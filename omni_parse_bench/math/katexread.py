"""The one LaTeX reader: each span is parsed once by KaTeX (`katex.py`), walked once (`mmlwalk.py`), and the
walk's facets (glyph text, plain text, pieces, marked runs, script shape) are cached per span.

Every LaTeX consumer — a claim's equation (`ops.match_math`), text projection (`mathread.py`),
format marks (`reading/reader/texmarks.py`), and script/plain classifiers — reads from this one walk.
"""

import functools
import itertools
import xml.etree.ElementTree as ET
from typing import NamedTuple

from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import caps, ucd
from omni_parse_bench.reading.classes import (
    CLAIM_STOPS,
    CLOSE_PAREN,
    MATH_INVISIBLES,
    MATH_LEADER_GLYPHS,
    MATH_MARK_RE,
    MATH_SPACE_QUAD,
    MATHML_CONTAINER_WRAPPERS,
    MATHML_IDENT_NUM_TAGS,
    MATHML_LEAF_TEXT_TAGS,
    MATHML_SINGLE_SCRIPT_TAGS,
    SCRIPT_MARKUP,
    STAR_SIGNS,
    TEX_DISPLAY_PREFIXES,
    Piece,
    Script,
)
from omni_parse_bench.math.mml import (
    BINARY,
    NS,
    SKIP_TAGS,
    visible_kids,
)
from omni_parse_bench.math.katex import (
    parse_mathml,
)
from omni_parse_bench.math.mmlwalk import (
    Run,
    mml_is_plain,
    plain_text_of,
    settle_spacing,
    walk_mml,
)


__all__ = [
    "is_plain_text",
    "ScriptShape",
    "has_strike",
    "to_text",
]


class _Joined(NamedTuple):
    """A run of text of one script form and one set of marks."""

    text: str
    form: frozenset[str]
    marks: frozenset[str]


class _Marked(NamedTuple):
    """A run of text of one set of marks."""

    text: str
    marks: frozenset[str]


class _JoinedPiece(NamedTuple):
    """A run of plain text of one piece script, marks, text-group state and stacking."""

    text: str
    script: Script
    marks: frozenset[str]
    in_text: bool
    stacked: bool


class ScriptShape(NamedTuple):
    """A span that is one base with one script, as the walk reads it: the script's kind, the base's plain
    text and the script's plain text."""

    kind: str
    base: str
    script: str


class _SpanFacet(NamedTuple):
    plain_text: str | None
    glyph_text: str | None
    runs: list[tuple[str, frozenset[str], frozenset[str]]] | None
    raised_form: str | None
    has_unglyphable: bool
    has_strike: bool
    pieces: tuple[Piece, ...] = ()
    marked: tuple[_Marked, ...] = ()
    shape: ScriptShape | None = None


class SpanRead(NamedTuple):
    """A span's glyph text, its raised and lowered runs when the rendered reading asks for them, the form
    of a span that is one raised or lowered run, and the glyph text as runs of one set of marks each
    (format marks, script and stacking), which join to the glyph text."""

    text: str | None
    runs: list[tuple[str, frozenset[str], frozenset[str]]] | None
    raised_form: str | None
    marked: tuple[_Marked, ...]
    shape: ScriptShape | None


def _marked_glyph_runs(walked) -> tuple[_Marked, ...]:
    """The glyph view of the walk's runs as runs of one form and one set of marks, each settled with the
    character and script before it, so they join to the span's glyph text."""
    # (a script is a mark however the walk writes it: as a run of its form or as its glyphs)
    groups = [
        _Marked("".join(r.glyph if r.glyph is not None else r.text for r in rs), marks)
        for marks, rs in itertools.groupby(
            walked, key=lambda r: r.marks | r.form | (frozenset({r.script}) if r.script else frozenset())
        )
    ]
    out: list[_Marked] = []
    prev_ch = ""
    prev_script = False
    for g in groups:
        settled = settle_spacing(g.text, prev_ch, prev_script)
        if settled:
            out.append(_Marked(settled, g.marks))
            prev_ch = settled[-1]
            prev_script = bool(g.marks & SCRIPT_MARKUP)
    return tuple(out)


def _quad_keeps_boundary(prev: Piece, next_part: str) -> bool:
    if prev.script == Script.PLAIN:
        return False
    last_ch, next_ch = prev.text[-1:], next_part[:1]
    return (ucd.isdecimal(last_ch) and ucd.isdecimal(next_ch)) or (
        ucd.isalpha(last_ch) and ucd.isalpha(next_ch)
    )


def _form_script(form: frozenset[str]) -> str | None:
    """The script a run's form draws it in (the outer one of a script on a script), or None."""
    if Script.RAISED in form:
        return Script.RAISED
    return Script.LOWERED if Script.LOWERED in form else None


def _piece_script(tag: str | None) -> Script:
    if not tag:
        return Script.PLAIN
    return Script.RAISED if tag.startswith("sup") else Script.LOWERED


@functools.lru_cache(maxsize=16384)
def _span_walk(body: str, display: bool) -> _SpanFacet:
    """One cached MathML walk returning every facet for `(body, display)`."""
    if len(body) > caps.MAX_SPAN_CHARS:
        return _SpanFacet(None, None, None, None, False, False)
    math_el = parse_mathml(body, display)
    if math_el is None:
        return _SpanFacet(None, None, None, None, False, False)
    shape = _script_shape_from_el(math_el)
    raised_form = shape.kind if is_raised_shape(shape) else None
    body_el = _equation_body(math_el)
    walked = walk_mml(body_el) or ()
    has_unglyphable = any(r.unglyphable or (r.form and r.glyph is None) for r in walked)
    has_strike = any("strike" in r.marks for r in walked)
    plain_text = settle_spacing("".join(r.plain if r.plain is not None else r.text for r in walked))
    marked = _marked_glyph_runs(walked)
    glyph_text = "".join(m.text for m in marked)
    # (each joined run is built once from its parts: its head's form and marks, and the texts it gathers)
    j_heads: list[_Joined] = []
    j_texts: list[list[str]] = []
    has_extra = False
    p_heads: list[_JoinedPiece] = []
    p_texts: list[list[str]] = []
    split_next = False
    for run in walked:
        form = run.form
        if form or "strike" in run.marks:
            has_extra = True
        if j_heads and not form and not j_heads[-1].form and j_heads[-1].marks == run.marks:
            j_texts[-1].append(run.text)
        else:
            j_heads.append(_Joined(run.text, form, run.marks))
            j_texts.append([run.text])
        if run.boundary:
            split_next = True
            continue
        p_txt = run.plain if run.plain is not None else run.text
        p_scr = _piece_script(raised_form or run.script or _form_script(form))
        p_mk = run.marks
        if (
            not split_next
            and p_heads
            and p_heads[-1].script == p_scr
            and p_heads[-1].marks == p_mk
            and p_heads[-1].in_text == run.in_text
            and p_heads[-1].stacked == run.stacked
        ):
            p_texts[-1].append(p_txt)
        else:
            p_heads.append(_JoinedPiece(p_txt, p_scr, p_mk, run.in_text, run.stacked))
            p_texts.append([p_txt])
        split_next = False
    joined = [
        _Joined("".join(parts), head.form, head.marks) for head, parts in zip(j_heads, j_texts, strict=True)
    ]
    p_joined = [
        _JoinedPiece("".join(parts), head.script, head.marks, head.in_text, head.stacked)
        for head, parts in zip(p_heads, p_texts, strict=True)
    ]
    settled: list[tuple[str, str | None, frozenset[str]]] = []
    prev_ch = ""
    prev_script = False
    for t, f, mk in joined:
        st = settle_spacing(t, prev_ch, prev_script)
        settled.append((st, f, mk))
        if st:
            prev_ch = st[-1]
            prev_script = f in (frozenset({Script.RAISED}), frozenset({Script.LOWERED}))
    raw_runs = [(t, f, mk) for t, f, mk in settled if t]
    pieces_out: list[Piece] = []
    pending_boundary = False
    for t, sc, mk, in_txt, stk in p_joined:
        had_quad_lead = bool(t) and t[0] == MATH_SPACE_QUAD
        had_quad_tail = bool(t) and t[-1] == MATH_SPACE_QUAD
        st = settle_spacing(t)
        if not st:
            if had_quad_lead or had_quad_tail:
                pending_boundary = True
            continue
        for seg_idx, qpart in enumerate(st.split(MATH_SPACE_QUAD)):
            if seg_idx > 0 or (had_quad_lead and seg_idx == 0):
                pending_boundary = True
            if not qpart:
                continue
            for sub_idx, part in enumerate([qpart] if in_txt else qpart.split(" ")):
                if not part:
                    continue
                is_boundary = sub_idx > 0 or (
                    pending_boundary and bool(pieces_out) and _quad_keeps_boundary(pieces_out[-1], part)
                )
                pieces_out.append(Piece(part, sc, mk, boundary=is_boundary, prose=in_txt, stacked=stk))
                pending_boundary = False
        if had_quad_tail:
            pending_boundary = True
    pieces = tuple(pieces_out)
    return _SpanFacet(
        plain_text,
        glyph_text,
        raw_runs if has_extra else None,
        raised_form,
        has_unglyphable,
        has_strike,
        pieces,
        marked,
        shape,
    )


def to_text(tex: str, display: bool = False, glyph_scripts: bool | str = False) -> str | None:
    """Plain-text projection of `tex` from the cached KaTeX MathML tree, or None if KaTeX rejects `tex`."""
    f = _span_walk(tex, display)
    return f.glyph_text if glyph_scripts else f.plain_text


def clear_caches() -> None:
    """Clear the span-walk cache (`D1` verdict purity)."""
    _span_walk.cache_clear()


def to_text_checked(tex: str, display: bool = False) -> tuple[str | None, bool]:
    """Like `to_text(..., glyph_scripts=True)`, returning `(text, has_unglyphable_script)` without
    serializing HTML script tags."""
    f = _span_walk(tex, display)
    return f.glyph_text, f.has_unglyphable


def symbols(tex: str, display: bool = False) -> tuple[str, ...] | None:
    """The symbols `tex` draws, one per character cluster (no blank or invisible mark), or None when KaTeX
    rejects it."""
    if len(tex) > caps.MAX_SPAN_CHARS:
        return None
    text = to_text(tex, display)
    if text is None:
        return None
    return tuple(c for c in ucd.clusters(text) if not ucd.isspace(c) and c not in MATH_INVISIBLES)


def _equation_body(root: ET.Element) -> ET.Element:
    """`root`, or the row of it before a terminal leader and parenthesized number (the number labels the
    equation, it is no symbol of it)."""
    row = root.find(f"{NS}semantics/{NS}mrow")
    if row is None:
        return root
    children = list(row)
    plain = root
    if root.get("display") != "block":
        # an inline equation's own row break is ignored (a display's rows are its rows, as an aligned one's)
        children = [
            k
            for k in children
            if not (k.tag.removeprefix(NS) == "mspace" and k.get("linebreak") == "newline")
        ]
        if len(children) != len(row):
            plain = ET.Element(f"{NS}mrow")
            plain.extend(children)
    visible = [k for k in children if k.tag.removeprefix(NS) not in SKIP_TAGS]
    if visible and visible[-1].tag.removeprefix(NS) == "msup":
        base = list(visible[-1])  # (`(4)^*`: the number's closing bracket carries a star)
        if len(base) == BINARY and base[0].text == CLOSE_PAREN and base[1].text in STAR_SIGNS:
            visible[-1] = base[0]
    if (
        len(visible) > 1
        and visible[-1].tag.removeprefix(NS) in MATHML_LEAF_TEXT_TAGS
        and (visible[-1].text or "") in CLAIM_STOPS
    ):
        children = children[: children.index(visible[-1])]
        visible = visible[:-1]
        plain = ET.Element(f"{NS}mrow")
        plain.extend(children)
    if not visible or visible[-1].tag.removeprefix(NS) != "mo" or visible[-1].text != ")":
        return plain
    for i in range(len(visible) - BINARY, 0, -1):
        node = visible[i]
        if node.tag.removeprefix(NS) != "mo" or node.text != "(":
            continue
        leader = visible[i - 1]
        label = visible[i + 1 : -1]
        if (
            leader.tag.removeprefix(NS) == "mo"
            and leader.text
            and leader.text in MATH_LEADER_GLYPHS
            and label
            and all(k.tag.removeprefix(NS) in MATHML_IDENT_NUM_TAGS and not len(k) for k in label)
            and (number := "".join(k.text or "" for k in label))
            and ucd.isdecimal(number[0])
            and ucd.isalnum(number)
        ):
            kept = children[: children.index(leader)]
            kept_vis = [k for k in kept if k.tag.removeprefix(NS) not in SKIP_TAGS]
            if (
                len(kept_vis) > 1
                and kept_vis[-1].tag.removeprefix(NS) in MATHML_LEAF_TEXT_TAGS
                and (kept_vis[-1].text or "") in CLAIM_STOPS
            ):
                kept = kept[: kept.index(kept_vis[-1])]
            body = ET.Element(f"{NS}mrow")
            body.extend(kept)
            return body
        return plain
    return plain


def has_strike(tex: str) -> bool:
    """Whether KaTeX draws a run of `tex` struck through (`\\sout{..}`, `\\st{..}`), from the cached walk."""
    return _span_walk(tex, False).has_strike


def _walk_src(src: str) -> _SpanFacet:
    stripped = src.strip()
    body = mathspans.strip_delimiters(stripped)
    display = stripped.startswith(TEX_DISPLAY_PREFIXES) or not stripped.startswith(("$", "\\("))
    return _span_walk(body, display)


def read_pieces(src: str) -> tuple[Piece, ...] | None:
    """One-walk plain-text `(text, Script)` pieces of `src`, or None if KaTeX rejects `src`."""
    f = _walk_src(src)
    return f.pieces if f.plain_text is not None else None


def read_span(src: str, *, render: bool = False) -> SpanRead:
    """Single-pass projection of a math span from the one walk."""
    f = _walk_src(src)
    return SpanRead(f.glyph_text, f.runs if render else None, f.raised_form, f.marked, f.shape)


def _script_shape_from_el(el: ET.Element | None) -> ScriptShape | None:
    if el is None:
        return None
    while True:
        kids = [c for c in el if c.tag.removeprefix(NS) not in SKIP_TAGS]
        tag = el.tag.removeprefix(NS)
        if tag in MATHML_CONTAINER_WRAPPERS and len(kids) == 1:
            el = kids[0]
            continue
        break
    tag = el.tag.removeprefix(NS)
    if tag not in MATHML_SINGLE_SCRIPT_TAGS:
        return None
    kids = [c for c in visible_kids(el) if c.tag.removeprefix(NS) not in SKIP_TAGS]
    if len(kids) != BINARY:
        return None
    kind = "sup" if tag == "msup" else "sub"
    runs = walk_mml(el) or []
    first_script = next((i for i, r in enumerate(runs) if r.script), len(runs))
    script = runs[first_script:]
    if not script or any(r.script != kind for r in script):
        return None  # (what the walk draws as a symbol, such as a degree sign, or a script of another kind)
    return ScriptShape(kind, _plain_of(runs[:first_script]).strip(), _plain_of(script).strip())


def _plain_of(runs: list[Run]) -> str:
    """The plain view of `runs`: each run's plain form, else its text."""
    return "".join(r.plain if r.plain is not None else r.text for r in runs)


def is_raised_shape(shape: ScriptShape | None) -> bool:
    """Whether `shape` is a standalone non-digit raised or lowered run (`$_{x}$`, `$^{x}$`)."""
    return (
        shape is not None
        and not shape.base
        and bool(shape.script)
        and not ucd.isdigit(shape.script[0])
        and shape.script[0] != "-"
    )


@functools.lru_cache(maxsize=16384)
@functools.lru_cache(maxsize=4096)
def is_plain_text(latex: str) -> bool:
    """Whether plain text writes `latex` without loss of structure, decided from the KaTeX MathML tree."""
    if not latex or not MATH_MARK_RE.search(latex):
        return False
    el = parse_mathml(latex, False)
    if el is None or not mml_is_plain(el):
        return False
    return bool("".join(plain_text_of(el).split()))
