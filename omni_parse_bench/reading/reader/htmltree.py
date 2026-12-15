"""HTML5 parsing, visibility/CDATA/strike filtering, and serialization for the reader.

One WHATWG html5lib parse (`parse`, `parse_readonly`) shared by traversal (`htmlwalk`),
text views (`htmltext`), and tables.
"""

import functools
import html as _html
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import html5lib

from omni_parse_bench.reading.classes import COMPARISON_SIGNS, SIGNS, UNICODE_SPACES

from . import markmap
from .wraps import wrapped_cell_html

DROP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})

FIGURE_TAGS = frozenset({"img", "svg", "picture", "canvas", "object", "embed", "video"})

CELL_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "ul",
        "ol",
        "li",
        "dl",
        "dt",
        "dd",
        "table",
        "pre",
        "blockquote",
        "hr",
    }
)

BLOCK_TAGS = CELL_BLOCK_TAGS | frozenset(
    {
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "figure",
        "form",
        "address",
        "details",
        "summary",
        "fieldset",
        "legend",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "caption",
        "body",
        "html",
        "center",
        "menu",
        "dir",
        "option",
        "select",
        "textarea",
    }
)

SCRIPT_OR_BLOCK_TAGS = CELL_BLOCK_TAGS | frozenset(
    {"sup", "sub", "br", "math", "section", "article", "figure", "figcaption"}
)

KIND = {
    "h1": "heading",
    "h2": "heading",
    "h3": "heading",
    "h4": "heading",
    "h5": "heading",
    "h6": "heading",
    "li": "li",
    "figcaption": "caption",
    "caption": "caption",
    "pre": "pre",
    "dt": "text",
    "dd": "text",
}

MARKUP = {
    "b": "b",
    "strong": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "ins": "u",
    "s": "s",
    "strike": "s",
    "del": "s",
    "mark": "mark",
    "sup": "sup",
    "sub": "sub",
    "code": "code",
    "tt": "code",
}

_HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?=;|$)", re.I
)

MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")

HINT = re.compile(r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<template|<noscript", re.I)

_ATTRS = r"""(?:=\s*(?:"[^"<]*"|'[^'<]*')|[^<>])*+"""

_HTML_TAG = rf"/?[A-Za-z][A-Za-z0-9:-]*(?:\s{_ATTRS})?/?>"

_STRAY_LT = re.compile(rf"<(?=/?[A-Za-z])(?!{_HTML_TAG})")

OPEN_TITLE = re.compile(r"<title\b[^>]*>", re.I)

CLOSE_TITLE = re.compile(r"</title", re.I)

_OVERLAY = markmap.OVERLAY_RE

STRIKE_OVERLAY = markmap.STRIKE_OVERLAY_RE

STRUCK = markmap.STRUCK_OVERLAY_RE

_STRUCK_TAGS = frozenset(t for t, m in MARKUP.items() if m == "s")

# the one struck predicate: the tags `del`, `s`, `strike`, and an inline style whose `text-decoration` or
# `text-decoration-line` holds `line-through` (the strike overlay U+0336 is read on the text, not the element)
STRUCK_STYLE = re.compile(r"text-decoration(?:-line)?\s*:[^;\"'>]*line-through", re.I)

MAX_SPAN = 1000  # a colspan or rowspan past this is read as this: no page's table is wider or longer

# Note: a CDATA section, like any other `<![`, is a bogus comment in an HTML body, which ends at the first ">"
# and is hidden; in svg or math a CDATA section is a section, and its text is text.
_CDATA = re.compile(r"<!\[")

_FOREIGN = re.compile(r"<(svg|math)\b.*?</\1\s*>", re.I | re.S)

_CDATA_SECTION = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)

_CDATA_BODY = re.compile(r"<!\[[^>]*>")

_FORMULA_OPERATOR = (
    re.compile(rf"\s*[{re.escape(SIGNS + COMPARISON_SIGNS)}]\s*$"),
    re.compile(rf"^\s*[{re.escape(SIGNS + COMPARISON_SIGNS)}]\s*"),
)


_SOUT = re.compile(r"\\(?:sout|st)\s*\{[^{}]*\}")  # (LaTeX source, not HTML)


def parse(h: str):
    if len(h) >= 7 and h.startswith("<p>") and h.endswith("</p>"):
        body_text = h[3:-4]
        if (
            "<" not in body_text
            and "&" not in body_text
            and "\r" not in body_text
            and "\x00" not in body_text
        ):
            root = ET.Element("html")
            ET.SubElement(root, "head")
            body = ET.SubElement(root, "body")
            p = ET.SubElement(body, "p")
            if body_text:
                p.text = body_text
            return root
    h = _STRAY_LT.sub("&lt;", h)  # `x <y then`: a `<` and a letter that no `>` closes is text, not a tag
    root = html5lib.parse(h, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():  # MathML and SVG elements keep a namespace: read by local name
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    return root


@functools.lru_cache(maxsize=16)
def parse_readonly(h: str):
    """Cached `parse` for callers that do not mutate the returned tree."""
    return parse(h)


def is_hidden(el) -> bool:
    """Whether `el` (an ElementTree element, or any object with `name` and `attrs`) is hidden by the reader's
    visibility rules: a dropped tag (`DROP_TAGS`), a `hidden` attribute, `<input type=hidden>`,
    or an inline `display:none` / `visibility:hidden` style."""
    if isinstance(el, ET.Element):
        tag = el.tag
        return isinstance(tag, str) and (tag in DROP_TAGS or _is_hidden_attrs(tag, el.attrib))
    name = getattr(el, "name", None)
    if not isinstance(name, str):
        return False
    if name in DROP_TAGS:
        return True
    attrs = getattr(el, "attrs", None)
    return bool(attrs and _is_hidden_attrs(name, attrs))


def is_struck(el) -> bool:
    """Whether the element is struck through: a strike tag, or an inline line-through style."""
    if el.tag in _STRUCK_TAGS:
        return True
    style = el.attrib.get("style") if isinstance(el.tag, str) else None
    return bool(style and STRUCK_STYLE.search(style))


def has_cdata(h: str) -> bool:
    """Whether `h` holds a `<![`: a CDATA section, or a conditional comment such as `<![if !IE]>`."""
    return bool(_CDATA.search(h))


def hide_cdata(h: str) -> str:
    """`h` with each `<![` bogus comment of an HTML body (CDATA among them) taken out, and each CDATA section
    in svg or math written as its text, as the HTML5 parser reads them; the rest of the page as it was."""
    h = _FOREIGN.sub(lambda m: _CDATA_SECTION.sub(lambda c: _html.escape(c[1], quote=False), m[0]), h)
    return _CDATA_BODY.sub("", h)


@functools.lru_cache(maxsize=256)
def visible_html(h: str, *, hidden: bool = True, alt: bool = True) -> str:
    """`h` as HTML with the text a page hides taken out (`hidden`) and image alt text taken out (`alt`);
    unchanged when it holds none. `views.html` calls it with both on: CDATA, a `hidden` attribute,
    `display:none` or `visibility:hidden` styles, `<template>` and `<noscript>`, and every image's alt text
    (an `alt` attribute or a markdown image), are gone before any text view is read."""
    if hidden and has_cdata(h):
        h = hide_cdata(h)
    wants_hidden = hidden and HINT.search(h)
    if not (wants_hidden or alt):
        return h
    ro = parse_readonly(h)
    has_alt = alt and any("alt" in el.attrib for el in ro.iter("img"))
    if not (wants_hidden or has_alt):
        if alt and "![" in h:
            body = ro.find("body")
            return MD_IMAGE.sub(" ", serialize(body if body is not None else ro))
        return h
    root = clone_tree(ro)
    changed = False
    if wants_hidden:
        for parent in list(root.iter()):
            for child in list(parent):
                if (
                    isinstance(child.tag, str)
                    and child.tag in ("template", "noscript")
                    or (isinstance(child.tag, str) and is_hidden_element(child))
                ):
                    remove_element(parent, child)
                    changed = True
    if has_alt:
        for el in root.iter("img"):
            if "alt" in el.attrib:
                del el.attrib["alt"]
                changed = True
    out = h
    if changed or ("![" in h):
        body = root.find("body")
        out = serialize(body if body is not None else root)
    if alt and "![" in out:
        out = MD_IMAGE.sub(" ", out)
    return out


def strike_free_html(h: str, beside: str | None = None) -> str | None:
    """The page's HTML without its struck text, removed on the parsed tree: the content of every struck
    element (`<s>`, `<strike>`, `<del>`, a `line-through` style, however deep it nests) and every letter
    drawn with a strike overlay. The elements stay, so a table keeps every cell (a struck one is empty).
    None when nothing is struck. `beside` is `"before"` or `"after"`: the operator of a formula written right
    before (or after) a struck element goes with it (`a+<del>b</del>+c` is `a+c`)."""
    root = parse(h)
    changed = False

    struck = is_struck

    def bare(text: str | None) -> str | None:
        nonlocal changed
        if text and not text.isascii() and STRIKE_OVERLAY.search(text):
            changed = True
            return "".join(p for n, p in enumerate(STRUCK.split(text)) if not n % 2)
        return text

    stack = [(root, None)]
    while stack:  # (a loop, not a recursion: a page may nest thousands deep)
        el, parent = stack.pop()
        if struck(el):
            if len(el) or el.text:
                changed = True
            if beside and parent is not None:
                _drop_operator(parent, el, beside)
            for child in list(el):
                el.remove(child)
            el.text = None
            continue
        el.text = bare(el.text)
        for child in el:
            child.tail = bare(child.tail)
            stack.append((child, el))

    return serialize(root) if changed else None


def without_struck_math(html: str) -> list[str]:
    """The readings of the page without its struck text, in prose and inside maths (`<del>`, `\\sout{b}`,
    `\\st{b}`, with or without the operator beside the struck term); empty when nothing is struck."""
    op = rf"\s*[{re.escape(SIGNS + COMPARISON_SIGNS)}]\s*"
    sout = _SOUT.pattern
    out: list[str] = []
    for side, tex in ((None, _SOUT), ("before", re.compile(op + sout)), ("after", re.compile(sout + op))):
        bare = tex.sub("", strike_free_html(html, side) or html)
        if bare != html and bare not in out:
            out.append(bare)
    return out


def strip_images(h: str) -> str:
    """`h` with `<img>` elements and markdown images replaced by a space via the one parse."""
    if "<img" not in h.lower() and "![" not in h:
        return h
    ro = parse_readonly(h)
    has_img = any(True for _ in ro.iter("img"))
    out = h
    if has_img:
        root = clone_tree(ro)
        for parent in list(root.iter()):
            for child in list(parent):
                if isinstance(child.tag, str) and child.tag == "img":
                    tail = child.tail or ""
                    kids = list(parent)
                    idx = kids.index(child)
                    if idx:
                        kids[idx - 1].tail = (kids[idx - 1].tail or "") + " " + tail
                    else:
                        parent.text = (parent.text or "") + " " + tail
                    parent.remove(child)
        body = root.find("body")
        out = serialize(body if body is not None else root)
    if "![" in out:
        out = MD_IMAGE.sub(" ", out)
    return out


def serialize(el) -> str:
    from html5lib.serializer import HTMLSerializer

    walker = _walker_class()(el)
    ser = HTMLSerializer(
        omit_optional_tags=False,
        quote_attr_values="always",
        minimize_boolean_attributes=False,
        use_trailing_solidus=False,
        escape_lt_in_attrs=True,
        resolve_entities=False,
        strip_whitespace=False,
    )
    s = "".join(ser.serialize(walker))
    return re.sub(r"^<body[^>]*>|</body>$", "", s)


def _is_hidden_attrs(tag: str, attrs) -> bool:
    if "hidden" in attrs:
        return True
    if tag == "input" and str(attrs.get("type", "")).strip().lower() == "hidden":
        return True
    style = attrs.get("style")
    return bool(isinstance(style, str) and _HIDDEN_STYLE.search(style))


def is_hidden_element(el) -> bool:
    return _is_hidden_attrs(el.tag, el.attrib)


def walk(root, drop, opaque: frozenset[str] = frozenset()) -> Iterator[tuple[str, object]]:
    """Events ("start", el), ("text", str), ("end", el), ("hidden", el) of the tree under `root` in document
    order; an element `drop(el)` is true of yields ("hidden", el) and is not descended into. An element whose
    tag is in `opaque` yields ("start", el) and ("end", el) without descending into its text or children."""
    if drop(root):
        yield "hidden", root
        return
    yield "start", root
    if root.tag in opaque:
        yield "end", root
        return
    if root.text:
        yield "text", root.text
    stack = [(root, iter(list(root)))]
    while stack:
        el, it = stack[-1]
        for child in it:
            if not isinstance(child.tag, str):
                if child.tail:
                    yield "text", child.tail
                continue
            if drop(child):
                yield "hidden", child
                if child.tail:
                    yield "text", child.tail
                continue
            yield "start", child
            if child.tag in opaque:
                yield "end", child
                if child.tail:
                    yield "text", child.tail
                continue
            if child.text:
                yield "text", child.text
            stack.append((child, iter(list(child))))
            break
        else:
            stack.pop()
            yield "end", el
            if stack and el.tail:
                yield "text", el.tail


def aria_box(el) -> str:
    """The box an element with `role=checkbox` or `role=radio` and an `aria-checked` of true or false draws
    : ☒ or ☐; nothing for any other state."""
    if el.attrib.get("role", "").strip().lower() not in ("checkbox", "radio"):
        return ""
    return {"true": "☒", "false": "☐"}.get(el.attrib.get("aria-checked", "").strip().lower(), "")


def span(value: str | int | None) -> int:
    """A span attribute as a positive int up to MAX_SPAN: 1 when missing or malformed."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return min(n, MAX_SPAN) if n > 0 else 1


class GridPlacer:
    """WHATWG table cell slot placer: carries rowspans down and assigns each cell its `(row, col)`."""

    __slots__ = ("row", "col", "carried", "slots", "to_end")

    def __init__(self) -> None:
        self.row: int = -1
        self.col: int = 0
        self.carried: list[tuple[tuple[int, int], int] | None] = []
        self.slots: list[tuple[int, int] | None] = []
        self.to_end: set[int] = set()

    def start_row(self) -> list[tuple[int, int] | None]:
        self.row += 1
        self.col = 0
        self.slots = []
        for c, entry in enumerate(self.carried):
            if entry is not None:
                cell, left = entry
                self.slots.append(cell)
                if c not in self.to_end:
                    self.carried[c] = (cell, left - 1) if left > 1 else None
            else:
                self.slots.append(None)
        return self.slots

    def place_cell(self, rowspan: int, colspan: int, *, to_end: bool = False) -> tuple[int, int]:
        while self.col < len(self.slots) and self.slots[self.col] is not None:
            self.col += 1
        cell = (self.row, self.col)
        end = self.col + colspan
        if end > len(self.slots):
            self.slots.extend([None] * (end - len(self.slots)))
        if end > len(self.carried):
            self.carried.extend([None] * (end - len(self.carried)))
        for c in range(self.col, end):
            if self.slots[c] is None:
                self.slots[c] = cell
                if to_end:
                    self.carried[c] = (cell, 1)
                    self.to_end.add(c)
                else:
                    self.carried[c] = (cell, rowspan - 1) if rowspan > 1 else None
        self.col = end
        return cell

    def drain_carried(self) -> list[list[tuple[int, int] | None]]:
        rows: list[list[tuple[int, int] | None]] = []
        for c in self.to_end:
            self.carried[c] = None
        self.to_end.clear()
        while any(self.carried):
            row: list[tuple[int, int] | None] = []
            for c, entry in enumerate(self.carried):
                if entry is not None:
                    cell, left = entry
                    row.append(cell)
                    self.carried[c] = (cell, left - 1) if left > 1 else None
                else:
                    row.append(None)
            rows.append(row)
        return rows


def remove_element(parent, child) -> None:
    """Takes `child` out of `parent`, keeping the text that follows it."""
    tail = child.tail or ""
    kids = list(parent)
    i = kids.index(child)
    if i:
        kids[i - 1].tail = (kids[i - 1].tail or "") + tail
    else:
        parent.text = (parent.text or "") + tail
    parent.remove(child)


def clone_tree(root):
    """Iterative deep copy of an ElementTree subtree (never hits Python's recursion limit)."""
    new_root = ET.Element(root.tag, dict(root.attrib))
    new_root.text = root.text
    new_root.tail = root.tail
    stack = [(root, new_root)]
    while stack:
        src, dst = stack.pop()
        for child in src:
            c = ET.Element(child.tag, dict(child.attrib))
            c.text = child.text
            c.tail = child.tail
            dst.append(c)
            if len(child):
                stack.append((child, c))
    return new_root


_CELL_NEWLINE = re.compile(rf"[ \t\r\f{re.escape(UNICODE_SPACES)}]*\n[ \t\r\n\f{re.escape(UNICODE_SPACES)}]*")


def _scan_newlines_et(el) -> tuple[bool, bool]:
    """Whether a raw newline appears in any text/tail (`has_str`) or attribute (`has_attr`) under `el`."""
    has_str = bool(el.text and "\n" in el.text)
    has_attr = False
    stack = list(el)
    while stack:
        node = stack.pop()
        if not has_str and ((node.text and "\n" in node.text) or (node.tail and "\n" in node.tail)):
            has_str = True
            if has_attr:
                break
        if (
            not has_attr
            and isinstance(node.tag, str)
            and node.attrib
            and any("\n" in v for v in node.attrib.values() if isinstance(v, str))
        ):
            has_attr = True
            if has_str:
                break
        stack.extend(node)
    return has_str, has_attr


def _strip_newlines_et(el):
    """Iterative copy of `el` with raw newlines in text/tail outside `<pre>`/`<textarea>` folded to a
    space."""
    cloned = clone_tree(el)
    stack = [(cloned, False)]
    while stack:
        node, in_pre = stack.pop()
        tag = node.tag
        if not isinstance(tag, str):
            continue
        pre = in_pre or tag in ("pre", "textarea")
        if not pre and node.text and "\n" in node.text:
            node.text = _CELL_NEWLINE.sub(" ", node.text)
        for child in node:
            if not pre and child.tail and "\n" in child.tail:
                child.tail = _CELL_NEWLINE.sub(" ", child.tail)
            stack.append((child, pre))
    return cloned


def _inner_html(el, memo: dict[int, str] | None = None) -> str:
    """Inner HTML of ElementTree element `el`, serialized via `serialize`."""
    if not len(el):
        return _html.escape(el.text or "", quote=False)
    parts: list[str] = []
    if el.text:
        parts.append(_html.escape(el.text, quote=False))
    for child in el:
        if memo is not None and id(child) in memo:
            parts.append(memo[id(child)])
        else:
            s = serialize(child)
            if memo is not None:
                memo[id(child)] = s
            parts.append(s)
        if child.tail:
            parts.append(_html.escape(child.tail, quote=False))
    return "".join(parts)


def cell_markup(el, memo: dict[int, str] | None = None) -> tuple[str, str]:
    """The normalized inner HTML of cell element `el` (raw newlines outside `<pre>`/`<textarea>` folded to a
    space) and its `line_break_html` (preserving a line-end hyphen's raw newline, else "")."""
    if el is None:
        return "", ""
    if not len(el):
        raw = el.text or ""
        if "\n" not in raw:
            return _html.escape(raw, quote=False), ""
        raw_html = _html.escape(raw, quote=False)
        return _CELL_NEWLINE.sub(" ", raw_html), wrapped_cell_html(raw_html)
    has_str_nl, has_attr_nl = _scan_newlines_et(el)
    if not has_str_nl and not has_attr_nl:
        return _inner_html(el, memo), ""
    raw_html = _inner_html(el, memo)
    lb_html = wrapped_cell_html(raw_html)
    markup = _inner_html(_strip_newlines_et(el)) if has_str_nl else raw_html
    return markup, lb_html


@functools.lru_cache(maxsize=1)
def _walker_class():
    """html5lib's etree tree walker, with the step up to a parent read from the keys the walk already holds:
    its own `getParentNode` looks the parent up in its parent's children twice (`count`, `index`), which costs
    the number of siblings at every step, so an element with n children costs n squared."""
    from html5lib.treewalkers import etree as etree_walker

    tree_walker = etree_walker.getETreeModule(ET).TreeWalker

    class Walker(tree_walker):
        def __init__(self, tree):
            super().__init__(tree)
            self._keys: dict[int, int] = {}

        def _note(self, node):
            if isinstance(node, tuple) and node[3] is None:
                self._keys[id(node[0])] = node[1]
            return node

        def getFirstChild(self, node):
            return self._note(super().getFirstChild(node))

        def getNextSibling(self, node):
            return self._note(super().getNextSibling(node))

        def getParentNode(self, node):
            if isinstance(node, tuple) and node[3] != "text":
                parents = node[2]
                parent = parents[-1]
                if len(parents) > 1:
                    parents.pop()
                    return parent, self._keys[id(parent)], parents, None
            return super().getParentNode(node)

    return Walker


def _drop_operator(parent, el, side: str) -> None:
    """The operator right before (`before`) or after (`after`) the struck `el` of `parent`, removed."""
    kids = list(parent)
    n = kids.index(el)
    if side == "before":
        if n == 0:
            parent.text = _FORMULA_OPERATOR[0].sub("", parent.text or "") or None
        else:
            kids[n - 1].tail = _FORMULA_OPERATOR[0].sub("", kids[n - 1].tail or "") or None
    else:
        el.tail = _FORMULA_OPERATOR[1].sub("", el.tail or "") or None


def extract_mathml(html: str) -> tuple[str, dict[str, tuple[str, bool]]]:
    """Replace MathML-only `<math>` elements in `html` (those without TeX source) with PUA sentinels
    via the HTML tree parser, returning `(cleaned_html, {sentinel: (mathml_xml, is_display)})`."""
    if "<math" not in html.lower():
        return html, {}
    from . import htmltext

    root = parse(html)
    body = root.find("body")
    if body is None:
        return html, {}
    found: dict[str, tuple[str, bool]] = {}

    def walk(parent: ET.Element) -> None:
        i = 0
        while i < len(parent):
            el = parent[i]
            if el.tag == "math":
                inner = (el.text or "") + "".join(ET.tostring(c, encoding="unicode") for c in el)
                inner_s = inner.strip()
                if htmltext.mathml_only(inner_s):
                    mark = chr(0xE800 + len(found))
                    found[mark] = (f"<math>{inner_s}</math>", "block" in (el.get("display") or ""))
                    tail = el.tail or ""
                    if i == 0:
                        parent.text = (parent.text or "") + mark + tail
                    else:
                        prev = parent[i - 1]
                        prev.tail = (prev.tail or "") + mark + tail
                    parent.remove(el)
                    continue
            else:
                walk(el)
            i += 1

    walk(body)
    if not found:
        return html, {}
    return serialize(body), found


def _element_plain_text(el: ET.Element) -> str:
    parts: list[str] = []
    if el.text:
        parts.append(el.text)
    for c in el:
        if c.tag not in DROP_TAGS and not is_hidden(c):
            parts.append(_element_plain_text(c))
        if c.tail:
            parts.append(c.tail)
    return "".join(parts)


def text_with_scripts(html: str) -> str:
    """Plain text of `html` via the HTML tree parser, preserving `<sup>`/`<sub>` as `^{...}`/`_{...}`
    and HTML case fractions (`<sup>1</sup>/<sub>4</sub>`) as `1/4`."""
    if "<" not in html and "&" not in html:
        return html
    root = parse_readonly(html)
    body = root.find("body")
    if body is None:
        return ""
    out: list[str] = []

    def walk(el: ET.Element) -> None:
        if el.tag in DROP_TAGS or is_hidden(el):
            return
        if el.tag == "br":
            out.append("\n")
            return
        if el.tag == "img":
            alt = el.get("alt")
            if alt:
                out.append(f" {alt} ")
            return
        is_block = el.tag in BLOCK_TAGS
        if is_block and out and not out[-1].endswith("\n"):
            out.append("\n")
        if el.text:
            out.append(el.text)
        kids = list(el)
        i = 0
        while i < len(kids):
            c = kids[i]
            if (
                c.tag == "sup"
                and i + 1 < len(kids)
                and kids[i + 1].tag == "sub"
                and (c.tail or "").strip() in ("/", "\u2044")
            ):
                num = _element_plain_text(c).strip()
                den = _element_plain_text(kids[i + 1]).strip()
                prev_ch = out[-1][-1:] if out and out[-1] else ""
                if (
                    num.isdigit()
                    and den.isdigit()
                    and not (prev_ch and (prev_ch.isalnum() or prev_ch in "_^"))
                ):
                    out.append(f"{num}/{den}")
                    if kids[i + 1].tail:
                        out.append(kids[i + 1].tail)
                    i += 2
                    continue
            if c.tag in ("sup", "sub"):
                inner = _element_plain_text(c)
                mark = "^" if c.tag == "sup" else "_"
                out.append(f"{mark}{{{inner}}}")
            else:
                walk(c)
            if c.tail:
                out.append(c.tail)
            i += 1
        if is_block and out and not out[-1].endswith("\n"):
            out.append("\n")

    walk(body)
    return "".join(out)
