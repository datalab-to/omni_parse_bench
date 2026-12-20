"""HTML text views and source-tracked text extraction built on the one HTML parse."""

import functools
import html as _html

from omni_parse_bench.reading.classes import (
    READER_MATHML_SCRIPT_WRAP_TAGS,
    CARET,
    COMBINING_CIRCUMFLEX,
    COMBINING_MACRON,
    COMBINING_OVERLINE,
    MACRON,
    MODIFIER_CIRCUMFLEX,
    OVERLINE_BARS,
    READER_CHECKBOX_TYPES,
    READER_CHECK_TAG_NAMES,
    READER_HR_BR_TAGS,
    READER_TEXT_BLOCK_BREAK_TAGS,
    BREAK,
    CHECKED_KEY,
    NONCHARACTER_DROP,
    READER_CHARREF_RE,
    READER_HAS_TABLE_RE,
    READER_ORPHAN_CELL_RE,
    READER_ORPHAN_ROW_RE,
    READER_SUP_NEXT_NUM_RE,
    TEX_ANNOTATION_ENCODINGS,
    UNCHECKED_KEY,
)

from .. import caps
from .htmltree import (
    LINE_BREAKING_TAGS,
    DROP_TAGS,
    HINT,
    aria_box,
    clone_tree,
    has_cdata,
    hide_cdata,
    is_hidden_element,
    parse_readonly,
    serialize,
    serialize_body,
    strip_alt_attributes,
    strip_hidden_elements,
)

_SPACE_TAGS = READER_TEXT_BLOCK_BREAK_TAGS

_SUP_NEXT_NUM = READER_SUP_NEXT_NUM_RE

_CHARREF = READER_CHARREF_RE

_ORPHAN_CELL = READER_ORPHAN_CELL_RE

_ORPHAN_ROW = READER_ORPHAN_ROW_RE

_HAS_TABLE = READER_HAS_TABLE_RE


@functools.lru_cache(maxsize=256)
def visible_views(h: str) -> tuple[str, str, str, tuple[str, ...], str]:
    """Parse `h` ONCE and return `(html_no_alt, visible_text, html_with_alt, image_alts, html_alt_as_text)`
    for `views.html`: the page without alt text, its text, the page with it, the alt text of every image
    (`""` for one with none), and the page with
    each alt text written as a block where its image stands (`""` when no image has one)."""
    if has_cdata(h):
        h = hide_cdata(h)
    wants_hidden = bool(HINT.search(h))
    ro = parse_readonly(h)
    has_alt = any("alt" in el.attrib for el in ro.iter("img"))
    if not (wants_hidden or has_alt):
        return h, _tree_text(ro, alt=False), h, _image_alts(ro), ""
    root = clone_tree(ro)
    changed_hidden = strip_hidden_elements(root) if wants_hidden else False
    kept = serialize_body(root) if changed_hidden else h
    images = _image_alts(root)
    alt_page = _alt_as_text(root) if has_alt else ""
    changed_alt = strip_alt_attributes(root) if has_alt else False
    visible = _tree_text(root, alt=False)
    out = serialize_body(root) if (changed_hidden or changed_alt) else kept
    return out, visible, kept, images, alt_page


def text_of_html(s: str, *, alt: bool = True) -> str:
    """The text view of an HTML string via the one parse (`parse_readonly`)."""
    if "<" not in s and "&" not in s:
        return s
    return _tree_text(_parse_for_text(s), alt=alt)


def _align_fallback_chunk(
    s: str, n: int, scan: int, chunk: str, q, out_chars: list[str], lo: list[int], hi: list[int]
) -> int:
    p = scan
    for ch in chunk:
        while p < n and s[p] == "<" and ch != "<":
            gt = s.find(">", p + 1)
            nxt = gt + 1 if gt != -1 else p
            if nxt == p:
                break
            p = nxt
        if p < n and s[p] == ch:
            out_chars.append(ch)
            lo.append(q.lo[p])
            hi.append(q.hi[p])
            p += 1
        elif p < n and s[p] == "&" and (m := _CHARREF.match(s, p)) and _html.unescape(m[0]).startswith(ch):
            out_chars.append(ch)
            lo.append(q.lo[p])
            hi.append(q.hi[m.end() - 1])
            p = m.end()
        else:
            a = min(p, len(q.lo) - 1) if q.lo else 0
            out_chars.append(ch)
            lo.append(q.lo[a] if q.lo else 0)
            hi.append(q.hi[a] if q.hi else 0)
    return p


def reading_of_html(q, *, alt: bool = True):
    """The text view of a `views.Seq` via the one parse, preserving source `(lo, hi)` offsets
    when tracking."""
    from ..views import Seq

    s = q.s
    if "<" not in s and "&" not in s:
        return q
    ro = _parse_for_text(s)
    pieces = _walk_text_pieces(ro, alt=alt)
    if q.lo is None:
        return Seq("".join(chunk for chunk, _ in pieces))
    out_chars: list[str] = []
    lo: list[int] = []
    hi: list[int] = []
    n = len(s)
    pos = 0

    def _skip_tag(p: int) -> int:
        if p < n and s[p] == "<":
            gt = s.find(">", p + 1)
            if gt != -1:
                return gt + 1
        return p

    for chunk, is_text in pieces:
        if not chunk:
            continue
        if not is_text:
            # synthetic separator/math/control from a tag
            tag_start = s.find("<", pos)
            if tag_start != -1 and tag_start <= pos + caps.HTML_TAG_LOOKAHEAD:
                tag_end = s.find(">", tag_start + 1)
                a = tag_start
                b = (tag_end + 1) if tag_end != -1 else min(tag_start + 1, n)
                pos = max(pos, a)
            else:
                a = min(pos, n)
                b = min(pos + 1, n) if n else 0
            out_chars.append(chunk)
            lo.extend([q.lo[a] if a < len(q.lo) else (q.hi[-1] if q.hi else 0)] * len(chunk))
            hi.extend(
                [q.hi[b - 1] if b > 0 and b - 1 < len(q.hi) else (q.hi[-1] if q.hi else 0)] * len(chunk)
            )
            continue
        # raw text chunk: fast exact find, else character-by-character with entity matching
        idx = s.find(chunk, pos)
        if idx != -1 and "<" not in s[pos:idx]:
            out_chars.append(chunk)
            lo.extend(q.lo[idx : idx + len(chunk)])
            hi.extend(q.hi[idx : idx + len(chunk)])
            pos = idx + len(chunk)
            continue
        # skip any intervening tags before matching text
        scan = pos
        while scan < n and s[scan] == "<":
            nxt = _skip_tag(scan)
            if nxt == scan:
                break
            scan = nxt
        idx = s.find(chunk, scan)
        if idx != -1 and (idx - scan <= caps.HTML_TEXT_LOOKAHEAD or "<" not in s[scan:idx]):
            out_chars.append(chunk)
            lo.extend(q.lo[idx : idx + len(chunk)])
            hi.extend(q.hi[idx : idx + len(chunk)])
            pos = idx + len(chunk)
            continue
        pos = _align_fallback_chunk(s, n, scan, chunk, q, out_chars, lo, hi)
    return Seq("".join(out_chars), lo, hi)


def _tree_text(root, *, alt: bool = True, skip_hidden: bool = False) -> str:
    """The text view of a parsed ElementTree."""
    return "".join(chunk for chunk, _ in _walk_text_pieces(root, alt=alt, skip_hidden=skip_hidden)).translate(
        NONCHARACTER_DROP
    )


def _math_element_text(el) -> str:
    """A parsed `<math>` element as `\\(..\\)` / `$$..$$` LaTeX (the author's tag names it maths, so it is
    written with delimiters no prose test judges), or plain MathML text when it holds no TeX."""
    display = "block" in (el.attrib.get("display") or "")
    has_tex_ann = any(
        isinstance(sub.tag, str)
        and sub.tag == "annotation"
        and sub.attrib.get("encoding", "").strip().lower() in TEX_ANNOTATION_ENCODINGS
        for sub in el.iter()
    )
    has_scripts = len(el) and any(
        isinstance(sub.tag, str) and sub.tag in READER_MATHML_SCRIPT_WRAP_TAGS for sub in el.iter()
    )
    if has_tex_ann or has_scripts:
        body = math_source(el)
        if has_tex_ann:
            return f" $${body}$$ " if display else f"\\({body}\\)"
        return f"\\({body}\\)"
    if len(el):
        return f" {''.join(el.itertext())} "
    body = (el.text or "").strip()
    return f" $${body}$$ " if display else f"\\({body}\\)"


def _parse_for_text(s: str):
    """Parse `s` via `parse_readonly`, wrapping bare `<td>`/`<th>`/`<tr>` fragments so HTML keeps them."""
    if not _HAS_TABLE.search(s):
        if _ORPHAN_CELL.search(s):
            return parse_readonly(f"<table><tr>{s}</tr></table>")
        if _ORPHAN_ROW.search(s):
            return parse_readonly(f"<table>{s}</table>")
    return parse_readonly(s)


def _walk_special_tag(el, tag: str, alt: bool, emit) -> bool:
    if tag in DROP_TAGS:
        emit(" ", False)
        return True
    if tag == "math":
        emit(_math_element_text(el), False)
        return True
    if tag == "input":
        typ = el.attrib.get("type", "").strip().lower()
        if typ in READER_CHECKBOX_TYPES:
            emit(f" {CHECKED_KEY if 'checked' in el.attrib else UNCHECKED_KEY} ", False)
        elif (val := el.attrib.get("value")) is not None:
            emit(f" {val} ", False)
        return True
    if tag in READER_CHECK_TAG_NAMES:
        emit(f" {CHECKED_KEY if tag == 'checked' else UNCHECKED_KEY} ", False)
        return True
    if tag in READER_HR_BR_TAGS:
        emit(" ", False)
        return True
    if tag == "img":
        alt_val = el.attrib.get("alt")
        emit(f" {alt_val} " if (alt and alt_val is not None) else " ", False)
        return True
    return False


def _walk_text_pieces(root, *, alt: bool = True, skip_hidden: bool = False) -> list[tuple[str, bool]]:
    """Walk a parsed html5lib ElementTree and emit `(piece, is_raw_text)` chunks for the text view."""
    body = root.find("body")
    start = body if body is not None else root
    pieces: list[tuple[str, bool]] = []
    sup_closed = False

    def emit(chunk: str, is_text: bool) -> None:
        nonlocal sup_closed
        if not chunk:
            return
        if sup_closed and is_text:
            sup_closed = False
            if _SUP_NEXT_NUM.match(chunk):
                pieces.append((" ", False))
        elif is_text:
            sup_closed = False
        pieces.append((chunk, is_text))

    def emit_text(txt: str | None) -> None:
        if not txt:
            return
        emit(txt, True)

    stack: list[tuple[str, object]] = [("enter", start)]
    while stack:
        kind, el = stack.pop()
        tag = el.tag if isinstance(el.tag, str) else ""
        if kind == "tail":
            emit_text(el.tail)
            continue
        if kind == "exit":
            if tag == "sup":
                sup_closed = True
            elif tag in LINE_BREAKING_TAGS:
                sup_closed = False
                emit(BREAK, False)
            elif tag in _SPACE_TAGS and tag != "img":
                sup_closed = False
                emit(" ", False)
            continue
        # enter
        if not isinstance(el.tag, str):
            continue
        if el is start:
            emit_text(el.text)
            for child in reversed(list(el)):
                stack.append(("tail", child))
                stack.append(("enter", child))
            continue
        if tag in DROP_TAGS:
            sup_closed = False
            emit(" ", False)
            continue
        if skip_hidden and is_hidden_element(el):
            continue
        if _walk_special_tag(el, tag, alt, emit):
            sup_closed = False
            continue
        if tag == "sup":
            sup_closed = False
            emit(" ", False)
        elif tag in LINE_BREAKING_TAGS:
            sup_closed = False
            emit(BREAK, False)
        elif tag in _SPACE_TAGS:
            sup_closed = False
            emit(" ", False)
        if tag != "input" and (box := aria_box(el)):
            sup_closed = False
            emit(f" {box} ", False)
        stack.append(("exit", el))
        for child in reversed(list(el)):
            stack.append(("tail", child))
            stack.append(("enter", child))
        emit_text(el.text)
    return pieces


def _image_alts(root) -> tuple[str, ...]:
    """The alt text of every image of `root`, blank ones too: `<img>` elements (`""` when there is no `alt`).
    A markdown image written in text is text: the adapter converts markdown."""
    return tuple((el.attrib.get("alt") or "").translate(NONCHARACTER_DROP) for el in root.iter("img"))


def _alt_as_text(root) -> str:
    """The page with each image's alt text written where the image is, as a block of page text: `<img
    alt="√2">` is `<div>√2</div>` (a caption's reader never reads an `alt` attribute)."""
    root = clone_tree(root)
    for parent in root.iter():
        for i, el in enumerate(list(parent)):
            if el.tag == "img" and (alt := el.attrib.get("alt")):
                span = type(el)("div")  # a block: the image stays a hard edge of its alt text
                span.text, span.tail = alt, el.tail
                parent[i] = span
    return serialize(root)


_TWO_KIDS = 2
_THREE_KIDS = 3


def math_source(el) -> str:
    """The TeX of a <math> element: its TeX annotation, else its text content."""
    for a in el.iter("annotation"):
        if a.attrib.get("encoding", "").strip().lower() in TEX_ANNOTATION_ENCODINGS and a.text:
            return a.text.strip()
    if any(kid.tag in READER_MATHML_SCRIPT_WRAP_TAGS for kid in el.iter()):
        # a <math> with MathML children reads as that MathML: `<msup>` is `x^{2}`
        return mathml_tex(el).strip()
    return "".join(el.itertext()).strip()


_MATHML_BARS = (
    f"{MACRON}{OVERLINE_BARS[0]}{COMBINING_OVERLINE}{OVERLINE_BARS[1]}{COMBINING_MACRON}"
)
_MATHML_HATS = CARET + MODIFIER_CIRCUMFLEX + COMBINING_CIRCUMFLEX


def mathml_tex(el) -> str:
    """The TeX of MathML script, root, fraction and accent elements (`msup`, `msub`, `msubsup`, `msqrt`,
    `mroot`,
    `mfrac`, `mover` over a bar or hat) and what they hold; any other element is its text."""
    kids = [mathml_tex(k) for k in el]
    own = (el.text or "") + "".join(k + (c.tail or "") for k, c in zip(kids, el, strict=True))
    tag = el.tag
    if tag == "msup" and len(kids) == _TWO_KIDS:
        return f"{kids[0]}^{{{kids[1]}}}"
    if tag == "msub" and len(kids) == _TWO_KIDS:
        return f"{kids[0]}_{{{kids[1]}}}"
    if tag == "msubsup" and len(kids) == _THREE_KIDS:
        return f"{kids[0]}_{{{kids[1]}}}^{{{kids[2]}}}"
    if tag == "msqrt":
        return f"\\sqrt{{{own}}}"
    if tag == "mroot" and len(kids) == _TWO_KIDS:
        return f"\\sqrt[{kids[1]}]{{{kids[0]}}}"
    if tag == "mfrac" and len(kids) == _TWO_KIDS:
        return f"\\frac{{{kids[0]}}}{{{kids[1]}}}"
    if tag == "mover" and len(kids) == _TWO_KIDS and el[1].tag == "mo":
        accent = kids[1].strip()
        if accent and accent in _MATHML_BARS:
            return f"\\bar{{{kids[0]}}}"
        if accent and accent in _MATHML_HATS:
            return f"\\hat{{{kids[0]}}}"
    return own
