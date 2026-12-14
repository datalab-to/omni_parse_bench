"""HTML text views and source-tracked text extraction built on the one HTML5 parse.

Imports parsing, visibility, and serialization from `htmltree` (one direction).
"""

import copy
import functools
import html as _html
import re

from omni_parse_bench.reading.classes import DASH_FAMILY, SIGNS

from . import wraps
from .htmltree import (
    DROP_TAGS,
    HINT,
    MD_IMAGE,
    aria_box,
    has_cdata,
    hide_cdata,
    is_hidden_element,
    parse_readonly,
    remove_element,
    serialize,
)

_LINE_BREAKING_TAGS = frozenset(
    {
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "td",
        "th",
        "p",
        "div",
        "li",
        "ul",
        "ol",
        "dl",
        "dt",
        "dd",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "figure",
        "figcaption",
        "blockquote",
        "pre",
        "caption",
    }
)

_SPACE_TAGS = frozenset(
    {
        "br",
        "hr",
        "header",
        "footer",
        "nav",
        "aside",
        "form",
        "label",
        "select",
        "option",
        "textarea",
        "img",
    }
)

_MATHML_SCRIPT_TAGS = frozenset({"msup", "msub", "msubsup", "msqrt", "mroot", "mfrac", "mover"})

_SUP_NEXT_NUM = re.compile(rf"^[{re.escape(SIGNS + DASH_FAMILY)}.]?\d")

_CHARREF = re.compile(r"&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\t\n\f <&#;]{1,32};?)")

_TEX_ANNOTATION_RE = re.compile(
    r"<annotation\b[^<>]*encoding=[\"']application/x-tex[\"'][^<>]*>(.*?)</annotation>",
    re.I | re.S,
)

_ORPHAN_CELL = re.compile(r"<(?:td|th)\b", re.I)

_ORPHAN_ROW = re.compile(r"<tr\b", re.I)

_HAS_TABLE = re.compile(r"<table\b", re.I)


@functools.lru_cache(maxsize=256)
def visible_views(h: str) -> tuple[str, str, str]:
    """Parse `h` ONCE and return `(html_no_alt, visible_text, html_with_alt)` for `views.html`."""
    if has_cdata(h):
        h = hide_cdata(h)
    wants_hidden = bool(HINT.search(h))
    ro = parse_readonly(h)
    has_alt = any("alt" in el.attrib for el in ro.iter("img"))
    has_md_img = "![" in h
    if not (wants_hidden or has_alt or has_md_img):
        return h, tree_text(ro, alt=False), h
    root = copy.deepcopy(ro)
    changed_hidden = False
    if wants_hidden:
        for parent in list(root.iter()):
            for child in list(parent):
                if (
                    isinstance(child.tag, str)
                    and child.tag in ("template", "noscript")
                    or (isinstance(child.tag, str) and is_hidden_element(child))
                ):
                    remove_element(parent, child)
                    changed_hidden = True
    body = root.find("body")
    kept = serialize(body if body is not None else root) if changed_hidden else h
    changed_alt = False
    if has_alt:
        for el in root.iter("img"):
            if "alt" in el.attrib:
                del el.attrib["alt"]
                changed_alt = True
    visible = tree_text(root, alt=False)
    if changed_hidden or changed_alt or has_md_img:
        body = root.find("body")
        out = serialize(body if body is not None else root)
        if has_md_img:
            out = MD_IMAGE.sub(" ", out)
    else:
        out = kept
    return out, visible, kept


def text_of_html(s: str, *, alt: bool = True) -> str:
    """The text view of an HTML string via the one parse (`parse_readonly`)."""
    if "<" not in s and "&" not in s and "![" not in s:
        return s
    return tree_text(_parse_for_text(s), alt=alt)


def reading_of_html(q, *, alt: bool = True):
    """The text view of a `views.Seq` via the one parse, preserving source `(lo, hi)` offsets
    when tracking."""
    from ..views import Seq

    s = q.s
    if "<" not in s and "&" not in s and "![" not in s:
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
            if tag_start != -1 and tag_start <= pos + 32:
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
        if idx != -1 and (idx - scan <= 64 or "<" not in s[scan:idx]):
            out_chars.append(chunk)
            lo.extend(q.lo[idx : idx + len(chunk)])
            hi.extend(q.hi[idx : idx + len(chunk)])
            pos = idx + len(chunk)
            continue
        # entity / fallback alignment
        p = scan
        for ch in chunk:
            while p < n and s[p] == "<" and ch != "<":
                nxt = _skip_tag(p)
                if nxt == p:
                    break
                p = nxt
            if p < n and s[p] == ch:
                out_chars.append(ch)
                lo.append(q.lo[p])
                hi.append(q.hi[p])
                p += 1
            elif (
                p < n and s[p] == "&" and (m := _CHARREF.match(s, p)) and _html.unescape(m[0]).startswith(ch)
            ):
                out_chars.append(ch)
                lo.append(q.lo[p])
                hi.append(q.hi[m.end() - 1])
                p = m.end()
            else:
                a = min(p, len(q.lo) - 1) if q.lo else 0
                out_chars.append(ch)
                lo.append(q.lo[a] if q.lo else 0)
                hi.append(q.hi[a] if q.hi else 0)
        pos = p
    return Seq("".join(out_chars), lo, hi)


def tree_text(root, *, alt: bool = True, skip_hidden: bool = False) -> str:
    """The text view of a parsed html5lib ElementTree."""
    return "".join(chunk for chunk, _ in _walk_text_pieces(root, alt=alt, skip_hidden=skip_hidden))


def mathml_only(body: str) -> bool:
    """Whether a <math> element's body is MathML with no TeX in it: the text view reads it as its text, not as
    `$..$`."""
    return "<" in body and not _TEX_ANNOTATION_RE.search(body)


def math_element_text(el) -> str:
    """A parsed `<math>` element as `$..$` / `$$..$$` LaTeX, or plain MathML text when it holds no TeX."""
    display = "block" in (el.attrib.get("display") or "")
    for sub in el.iter():
        if (
            isinstance(sub.tag, str)
            and sub.tag == "annotation"
            and (sub.attrib.get("encoding", "").strip().lower() == "application/x-tex")
        ):
            body = "".join(sub.itertext()).strip()
            return f" $${body}$$ " if display else f"${body}$"
    if len(el):
        if any(isinstance(sub.tag, str) and sub.tag in _MATHML_SCRIPT_TAGS for sub in el.iter()):
            return f"${wraps.mathml_tex(el).strip()}$"
        return f" {''.join(el.itertext())} "
    body = (el.text or "").strip()
    return f" $${body}$$ " if display else f"${body}$"


def math_tags_to_tex(markup: str) -> str:
    """Replace `<math>` elements in an HTML fragment with their `$..$`/`$$..$$` text reading
    via the one parse."""
    if "<math" not in markup.lower():
        return markup
    root = copy.deepcopy(parse_readonly(markup))
    changed = False
    for parent in list(root.iter()):
        for idx, child in enumerate(list(parent)):
            if isinstance(child.tag, str) and child.tag == "math":
                rep = math_element_text(child)
                tail = child.tail or ""
                if idx:
                    prev = list(parent)[idx - 1]
                    prev.tail = (prev.tail or "") + rep + tail
                else:
                    parent.text = (parent.text or "") + rep + tail
                parent.remove(child)
                changed = True
    if not changed:
        return markup
    body = root.find("body")
    return serialize(body if body is not None else root)


def _parse_for_text(s: str):
    """Parse `s` via `parse_readonly`, wrapping bare `<td>`/`<th>`/`<tr>` fragments so HTML5 keeps them."""
    if not _HAS_TABLE.search(s):
        if _ORPHAN_CELL.search(s):
            return parse_readonly(f"<table><tr>{s}</tr></table>")
        if _ORPHAN_ROW.search(s):
            return parse_readonly(f"<table>{s}</table>")
    return parse_readonly(s)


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
        if "![" in txt:
            txt = MD_IMAGE.sub((lambda m: f" {m[1]} ") if alt else " ", txt)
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
            elif tag in _LINE_BREAKING_TAGS:
                sup_closed = False
                emit("\u2029", False)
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
        if tag == "math":
            sup_closed = False
            emit(math_element_text(el), False)
            continue
        if tag == "input":
            sup_closed = False
            typ = el.attrib.get("type", "").strip().lower()
            if typ in ("checkbox", "radio"):
                emit(f" {'☒' if 'checked' in el.attrib else '☐'} ", False)
            elif (val := el.attrib.get("value")) is not None:
                emit(f" {val} ", False)
            continue
        if tag in ("checked", "unchecked"):
            sup_closed = False
            emit(f" {'☒' if tag == 'checked' else '☐'} ", False)
            continue
        if tag in ("br", "hr"):
            sup_closed = False
            emit(" ", False)
            continue
        if tag == "img":
            sup_closed = False
            alt_val = el.attrib.get("alt")
            emit(f" {alt_val} " if (alt and alt_val is not None) else " ", False)
            continue
        if tag == "sup":
            sup_closed = False
            emit(" ", False)
        elif tag in _LINE_BREAKING_TAGS:
            sup_closed = False
            emit("\u2029", False)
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
