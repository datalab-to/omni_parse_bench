"""HTML parsing, visibility/CDATA/strike filtering, and serialization for the reader.

One WHATWG html5lib parse (`parse`, `parse_readonly`) shared by traversal (`htmlwalk`),
text views (`htmltext`), and tables.
"""

import functools
import html as _html
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import html5lib

from omni_parse_bench.reading.classes import (
    ASCII_QUOTES,
    CHECKED_KEY,
    LIST_STYLE_ENUMERATORS,
    LIST_STYLE_NONE,
    LIST_STYLE_SYMBOLS,
    NULL_CHAR,
    READER_BODY_WRAP_RE,
    READER_CDATA_BODY_RE,
    READER_CDATA_RE,
    READER_CDATA_SECTION_RE,
    READER_CLOSE_TITLE_RE,
    READER_FOREIGN_RE,
    READER_HIDDEN_HINT_RE,
    READER_HIDDEN_STYLE_RE,
    READER_LIST_STYLE_RE,
    READER_OPEN_TITLE_RE,
    READER_CHECKBOX_TYPES,
    READER_STRAY_LT_RE,
    READER_UNSEEN_HTML_TAGS,
    UNCHECKED_KEY,
)

from .. import caps

DROP_TAGS = frozenset("script style template noscript head title".split())

FORMATTING_TAGS = frozenset("a b big code em font i s small strong tt u".split())
VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())

FIGURE_TAGS = frozenset("img svg picture canvas object embed video".split())

CELL_BLOCK_TAGS = frozenset("p div h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table pre blockquote hr".split())

# What a browser's default style sheet draws as a block, a list item or a table (the WHATWG rendering
# section), in a cell: `no_block_in_cell` reads these. `figure` is left out (figures are outside the guards).
UA_BLOCK_TAGS = CELL_BLOCK_TAGS | frozenset(
    "section article aside header footer main nav form fieldset "
    "address details summary center menu dir figcaption".split()
)

BLOCK_TAGS = CELL_BLOCK_TAGS | frozenset(
    "section article header footer nav aside main figure form address details summary fieldset legend "
    "thead tbody tfoot tr caption body html center menu dir option select textarea".split()
)

# the elements a browser renders as a line break (WHATWG block-level), a table cell and a caption too
LINE_BREAKING_TAGS = BLOCK_TAGS | frozenset("td th figcaption".split())

SCRIPT_OR_BLOCK_TAGS = CELL_BLOCK_TAGS | frozenset(
    "sup sub br math section article figure figcaption".split()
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

_HIDDEN_STYLE = READER_HIDDEN_STYLE_RE


_LIST_STYLE = READER_LIST_STYLE_RE


def list_style(el) -> str | None:
    """The list style the element's own `style` declares (`list-style-type: X`, or the first type keyword of
    the `list-style` shorthand, the last declaration winning): a type keyword, `"string"` for a quoted
    marker, or None. The `type` attribute is read where the list is (`htmlwalk`)."""
    style = el.attrib.get("style") or ""
    found = None
    for m in _LIST_STYLE.finditer(style):
        for word in m[1].replace("!important", " ").split():
            word = word.lower()
            if word[:1] in ASCII_QUOTES:
                found = "string"
                break
            if word in LIST_STYLE_ENUMERATORS or word in LIST_STYLE_SYMBOLS or word == LIST_STYLE_NONE:
                found = word
                break
    return found


HINT = READER_HIDDEN_HINT_RE

_STRAY_LT = READER_STRAY_LT_RE

OPEN_TITLE = READER_OPEN_TITLE_RE

CLOSE_TITLE = READER_CLOSE_TITLE_RE

# Note: a CDATA section, like any other `<![`, is a bogus comment in an HTML body, which ends at the first ">"
# and is hidden; in svg or math a CDATA section is a section, and its text is text.
_CDATA = READER_CDATA_RE

_FOREIGN = READER_FOREIGN_RE

_CDATA_SECTION = READER_CDATA_SECTION_RE

_CDATA_BODY = READER_CDATA_BODY_RE


_PLAIN_P_MIN_LEN = 7
_NODE_TYPE_IDX = 3


def parse(h: str):
    if len(h) >= _PLAIN_P_MIN_LEN and h.startswith("<p>") and h.endswith("</p>"):
        body_text = h[3:-4]
        if (
            "<" not in body_text
            and "&" not in body_text
            and "\r" not in body_text
            and NULL_CHAR not in body_text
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
    return False




def has_cdata(h: str) -> bool:
    """Whether `h` holds a `<![`: a CDATA section, or a conditional comment such as `<![if !IE]>`."""
    return bool(h) and _CDATA.search(h) is not None


def hide_cdata(h: str) -> str:
    """`h` with each `<![` bogus comment of an HTML body (CDATA among them) taken out, and each CDATA section
    in svg or math written as its text, as the HTML parser reads them; the rest of the page as it was."""
    h = _FOREIGN.sub(lambda m: _CDATA_SECTION.sub(lambda c: _html.escape(c[1], quote=False), m[0]), h)
    return _CDATA_BODY.sub("", h)


def strip_hidden_elements(root) -> bool:
    """Remove `<template>`, `<noscript>`, and hidden elements from `root` in one pass, keeping tails."""
    changed = False
    for parent in root.iter():
        kept_children: list = []
        removed = False
        parent_tails: list[str] = []
        child_tails: list[str] = []
        for child in parent:
            if isinstance(child.tag, str) and (
                child.tag in READER_UNSEEN_HTML_TAGS or is_hidden_element(child)
            ):
                removed = True
                if child.tail:
                    (child_tails if kept_children else parent_tails).append(child.tail)
            else:
                if child_tails:
                    kept_children[-1].tail = (kept_children[-1].tail or "") + "".join(child_tails)
                    child_tails.clear()
                kept_children.append(child)
        if removed:
            if parent_tails:
                parent.text = (parent.text or "") + "".join(parent_tails)
            if child_tails and kept_children:
                kept_children[-1].tail = (kept_children[-1].tail or "") + "".join(child_tails)
            parent[:] = kept_children
            changed = True
    return changed


def strip_alt_attributes(root) -> bool:
    """Remove `alt` attributes from `<img>` elements in `root`; return whether any were removed."""
    changed = False
    for el in root.iter("img"):
        if "alt" in el.attrib:
            del el.attrib["alt"]
            changed = True
    return changed


def serialize_body(root) -> str:
    """Serialize `root`'s `<body>` element if present, else `root`."""
    body = root.find("body")
    return serialize(body if body is not None else root)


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
    return READER_BODY_WRAP_RE.sub("", s)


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
    if el.attrib.get("role", "").strip().lower() not in READER_CHECKBOX_TYPES:
        return ""
    checked = {"true": CHECKED_KEY, "false": UNCHECKED_KEY}
    return checked.get(el.attrib.get("aria-checked", "").strip().lower(), "")


def span(value: str | int | None) -> int:
    """A span attribute as a positive int up to MAX_SPAN: 1 when missing or malformed."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return min(n, caps.MAX_SPAN) if n > 0 else 1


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
            self._keys: dict[object, int] = {}

        def _note(self, node):
            if isinstance(node, tuple) and node[_NODE_TYPE_IDX] is None:
                self._keys[node[0]] = node[1]
            return node

        def getFirstChild(self, node):
            return self._note(super().getFirstChild(node))

        def getNextSibling(self, node):
            return self._note(super().getNextSibling(node))

        def getParentNode(self, node):
            if isinstance(node, tuple) and node[_NODE_TYPE_IDX] != "text":
                parents = node[2]
                parent = parents[-1]
                if len(parents) > 1:
                    parents.pop()
                    return parent, self._keys[parent], parents, None
            return super().getParentNode(node)

    return Walker
