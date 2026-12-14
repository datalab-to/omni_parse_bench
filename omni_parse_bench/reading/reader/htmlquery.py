"""DOM transforms and cell-HTML helpers built on `htmltree`'s cached ElementTree and serializer."""

import copy
import html as _html
import re
import xml.etree.ElementTree as ET

from . import htmltree

_CELL_LINE_BLOCKS = (htmltree.CELL_BLOCK_TAGS - {"table", "hr"}) | frozenset(
    {"section", "article", "figure", "figcaption"}
)
_CELL_LINE_HINT = re.compile(rf"<(?:br|{'|'.join(sorted(_CELL_LINE_BLOCKS))})(?:[\s/>]|$)", re.I)


# ----------------------------------------------------------------------------------- HTML transforms


def strip_empty_marks(h: str) -> str:
    """`h` with empty `<math>`, empty `<li>`, and `<input type=hidden>` elements removed in the DOM."""
    lo = h.lower()
    if "<math" not in lo and "<li" not in lo and "<input" not in lo:
        return h
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    top = _body_or_root(root)
    changed = False
    stack: list[ET.Element] = [top]
    while stack:
        parent = stack.pop()
        i = 0
        while i < len(parent):
            ch = parent[i]
            tag = ch.tag if isinstance(ch.tag, str) else None
            if tag in ("math", "li") and not len(ch) and not (ch.text and ch.text.strip()):
                htmltree.remove_element(parent, ch)
                changed = True
                continue
            if tag == "input" and str(ch.attrib.get("type", "")).strip().lower() == "hidden":
                htmltree.remove_element(parent, ch)
                changed = True
                continue
            if tag is not None and len(ch):
                stack.append(ch)
            i += 1
    return htmltree.serialize(top) if changed else h


def figures_as_captions(h: str) -> str:
    """`h` with each `<figure>` replaced in the DOM by its descendant `<figcaption>` elements (or removed
    when it holds none)."""
    if "<figure" not in h.lower():
        return h
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    top = _body_or_root(root)
    changed = False
    stack: list[ET.Element] = [top]
    while stack:
        parent = stack.pop()
        i = 0
        while i < len(parent):
            ch = parent[i]
            tag = ch.tag if isinstance(ch.tag, str) else None
            if tag == "figure":
                caps = [htmltree.clone_tree(c) for c in _find_descendants(ch, "figcaption")]
                changed = True
                if not caps:
                    htmltree.remove_element(parent, ch)
                    continue
                tail = ch.tail
                for j, cap in enumerate(caps):
                    cap.tail = tail if j == len(caps) - 1 else " "
                parent[i : i + 1] = caps
                i += len(caps)
                continue
            if tag is not None and len(ch):
                stack.append(ch)
            i += 1
    return htmltree.serialize(top) if changed else h


def unwrap_single_p(h: str) -> str:
    """If `h` parses to a single `<p>` element in `<body>` with no surrounding text, return its inner HTML;
    otherwise return `h` stripped."""
    s = h.strip()
    body = htmltree.parse_readonly(s).find("body")
    if (
        body is not None
        and len(body) == 1
        and body[0].tag == "p"
        and not (body.text and body.text.strip())
        and not (body[0].tail and body[0].tail.strip())
    ):
        p = body[0]
        parts = [_html.escape(p.text, quote=False)] if p.text else []
        for ch in p:
            parts.append(htmltree.serialize(ch))
        return "".join(parts)
    return s


def mark_outer_tables(
    h: str, open_mark: str, close_mark: str, is_parsed
) -> tuple[str, str, list[str], list[bool]]:
    """Wrap each outermost `<table>` in `h` with `<p>{open_mark}</p>` and `<p>{close_mark}</p>`, returning
    `(marked_html, loose_html, table_chunks, parsed_flags)` where `loose_html` omits parsed tables."""
    if "<table" not in h.lower():
        return h, h, [], []
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    top = _body_or_root(root)
    loose_root = htmltree.clone_tree(root)
    loose_top = _body_or_root(loose_root)
    chunks: list[str] = []
    wholes: list[bool] = []
    stack: list[tuple[ET.Element, ET.Element]] = [(top, loose_top)]
    while stack:
        parent, loose_parent = stack.pop()
        next_pairs: list[tuple[ET.Element, ET.Element]] = []
        i = 0
        li = 0
        while i < len(parent):
            ch = parent[i]
            lch = loose_parent[li]
            if ch.tag == "table":
                saved_tail = ch.tail
                chunk = _serialize_without_tail(ch)
                ok = bool(is_parsed(chunk))
                chunks.append(chunk)
                wholes.append(ok)
                op = ET.Element("p")
                op.text = open_mark
                cl = ET.Element("p")
                cl.text = close_mark
                cl.tail = saved_tail
                ch.tail = None
                parent[i : i + 1] = [op, ch, cl]
                i += 3
                if ok:
                    htmltree.remove_element(loose_parent, lch)
                else:
                    li += 1
                continue
            if isinstance(ch.tag, str) and len(ch):
                next_pairs.append((ch, lch))
            i += 1
            li += 1
        stack.extend(reversed(next_pairs))
    return htmltree.serialize(top), htmltree.serialize(loose_top), chunks, wholes


# ----------------------------------------------------------------------------------- cell HTML helpers


def strip_blanks_in_text(h: str, pattern: re.Pattern[str]) -> str:
    """Apply `pattern.sub('', ...)` to every text node of `h` while keeping HTML elements untouched."""
    if "<" not in h:
        return pattern.sub("", h)
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    top = _body_or_root(root)
    stack: list[ET.Element] = [top]
    while stack:
        el = stack.pop()
        if el.text:
            el.text = pattern.sub("", el.text)
        if el is not top and el.tail:
            el.tail = pattern.sub("", el.tail)
        stack.extend(reversed(list(el)))
    return htmltree.serialize(top)


def strip_trailing_sup(
    h: str, *, footnote_marks: str, is_short_letter_run, decimal_end: re.Pattern[str]
) -> str | None:
    """If `h` ends with a trailing `<sup>` holding 1–3 letters or footnote marks (not a 1–3 letter run
    glued directly after a whole-number digit), return `h` without that `<sup>`; else `None`."""
    if "<sup" not in h.lower():
        return None
    root = htmltree.clone_tree(htmltree.parse_readonly(h))
    top = _body_or_root(root)
    parent = top
    while len(parent):
        last = parent[-1]
        if last.tail and last.tail.strip():
            return None
        if last.tag == "sup":
            if len(last):
                return None
            note = (last.text or "").strip()
            if not (1 <= len(note) <= 3 and all(c.isalpha() or c in footnote_marks for c in note)):
                return None
            idx = len(parent) - 1
            before = (parent[idx - 1].tail if idx else parent.text) or ""
            if (
                before
                and before[-1].isdigit()
                and is_short_letter_run(note)
                and not decimal_end.search(before)
            ):
                return None
            htmltree.remove_element(parent, last)
            return htmltree.serialize(top)
        if isinstance(last.tag, str) and len(last):
            parent = last
            continue
        return None
    return None


def split_cell_lines(h: str) -> list[str]:
    """Split a cell's HTML into non-blank line fragments on `<br>` and block elements, preserving each
    line's inline HTML via `htmltree.serialize`."""
    if "<" not in h or not _CELL_LINE_HINT.search(h):
        return [h] if h.strip() else []
    top = _body_or_root(htmltree.parse_readonly(h))
    out: list[str] = []
    cur: list[str] = []
    cur_text: list[str] = []

    def flush() -> None:
        if "".join(cur_text).strip():
            out.append("".join(cur))
        cur.clear()
        cur_text.clear()

    # Iterative walk emitting text, block boundaries, inline elements, and tails in document order.
    stack: list[tuple[str, object, bool]] = []

    def push_children(el: ET.Element, track: bool) -> None:
        for ch in reversed(list(el)):
            if ch.tail:
                stack.append(("text", ch.tail, track))
            tag = ch.tag if isinstance(ch.tag, str) else None
            if tag == "br":
                stack.append(("flush", None, False))
            elif tag in _CELL_LINE_BLOCKS:
                stack.append(("flush", None, False))
                stack.append(("block", ch, True))
                stack.append(("flush", None, False))
            elif tag is not None:
                stack.append(("inline", ch, track))
        if el.text:
            stack.append(("text", el.text, track))

    push_children(top, True)
    while stack:
        ev, payload, track = stack.pop()
        if ev == "flush":
            flush()
        elif ev == "text":
            s = payload  # type: ignore[assignment]
            cur_text.append(s)
            if track:
                cur.append(_html.escape(s, quote=False))
        elif ev == "block":
            push_children(payload, True)  # type: ignore[arg-type]
        else:
            el = payload  # type: ignore[assignment]
            if track:
                cur.append(_serialize_without_tail(el))
            push_children(el, False)
    flush()
    return out


# ----------------------------------------------------------------------------------- private helpers


def _body_or_root(root: ET.Element) -> ET.Element:
    body = root.find("body")
    return body if body is not None else root


def _find_descendants(root: ET.Element, tag: str) -> list[ET.Element]:
    found: list[ET.Element] = []
    stack: list[ET.Element] = list(reversed(list(root)))
    while stack:
        el = stack.pop()
        if el.tag == tag:
            found.append(el)
        stack.extend(reversed(list(el)))
    return found


def _serialize_without_tail(el: ET.Element) -> str:
    if not el.tail:
        return htmltree.serialize(el)
    el_copy = copy.copy(el)
    el_copy.tail = None
    return htmltree.serialize(el_copy)
