"""The reader's HTML tree: parses a page with html5lib, drops what it hides, walks it into the builder,
and serializes it back (visible_html).
"""

from __future__ import annotations

import functools
import html as _html
import re
from collections.abc import Iterator

import html5lib

from .wraps import _math_source  # noqa: F401
from .builder import _Builder  # noqa: F401
from .records import CODE_TEXT

_DROP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})


_BLOCK_TAGS = frozenset(
    {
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
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "blockquote",
        "pre",
        "figure",
        "form",
        "address",
        "details",
        "summary",
        "fieldset",
        "legend",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "caption",
        "hr",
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


_KIND = {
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


_MARKUP = {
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


_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


_HINT = re.compile(r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<template|<noscript", re.I)


_ALT_HINT = re.compile(r"<img\b[^<>]*\balt\s*=|!\[", re.I)


_STRAY_LT = re.compile(r"<(?=[A-Za-z][^<>]*(?:<|\Z))")


_OPEN_TITLE = re.compile(r"<title\b[^>]*>", re.I)


_CLOSE_TITLE = re.compile(r"</title", re.I)


def _parse(h: str, stray_lt: bool = False):
    if stray_lt:
        h = _STRAY_LT.sub("&lt;", h)  # `x <y then`: a `<` and a letter that no `>` closes is text, not a tag
    root = html5lib.parse(h, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():  # MathML and SVG elements keep a namespace: read by local name
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    return root


def _is_hidden(el) -> bool:
    attrs = el.attrib
    if "hidden" in attrs:
        return True
    if el.tag == "input" and attrs.get("type", "").strip().lower() == "hidden":
        return True
    style = attrs.get("style")
    return bool(style and _HIDDEN_STYLE.search(style))


def _walk(root, drop) -> Iterator[tuple[str, object]]:
    """Events ("start", el), ("text", str), ("end", el) of the tree under `root` in document order; an element
    `drop(el)` is true of is skipped with everything in it."""
    if drop(root):
        return
    yield "start", root
    if root.text:
        yield "text", root.text
    stack = [(root, iter(list(root)))]
    while stack:
        el, it = stack[-1]
        for child in it:
            if not isinstance(child.tag, str) or drop(child):
                if child.tail:
                    yield "text", child.tail
                continue
            yield "start", child
            if child.text:
                yield "text", child.text
            stack.append((child, iter(list(child))))
            break
        else:
            stack.pop()
            yield "end", el
            if stack and el.tail:
                yield "text", el.tail


def _aria_box(el) -> str:
    """The box an element with `role=checkbox` or `role=radio` and an `aria-checked` of true or false draws
   : ☒ or ☐; nothing for any other state."""
    if el.attrib.get("role", "").strip().lower() not in ("checkbox", "radio"):
        return ""
    return {"true": "☒", "false": "☐"}.get(el.attrib.get("aria-checked", "").strip().lower(), "")


def _prepare_tree(h: str, rules: frozenset[str]):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree with each math element collapsed to its source, and the predicate of hidden elements.
    Returns `(h, root, maths, hidden)`."""
    if "visibility" in rules and "<" in h:
        # G: an unclosed `<title>` hides nothing
        h = _OPEN_TITLE.sub(lambda m: "<div>" if not _CLOSE_TITLE.search(h, m.end()) else m[0], h)
    root = _parse(h, "stray_lt" in rules)
    maths: dict[int, str] = {}
    bare: set[int] = set()  # the <math> elements that hold only TeX text
    for el in list(root.iter("math")):  # a math element is its source: its children are not text
        maths[id(el)] = _math_source(el)
        if (
            "space_charged" in rules and len(el) == 0 and el.attrib.get("display") != "block"
            and maths[id(el)] and "$" not in maths[id(el)]
        ):
            # 1350 (B): bare TeX in a <math> element reads like the `$..$` form, inside its line
            bare.add(id(el))
        el.text = None
        for kid in list(el):
            el.remove(kid)
    hidden = (
        (lambda el: el.tag in _DROP_TAGS or _is_hidden(el))
        if "visibility" in rules
        else (lambda el: el.tag in ("script", "style", "head", "title"))
    )
    return h, root, maths, hidden, bare


# Note: a combining stroke overlay (U+0335, U+0336) or low line (U+0332) draws a strikethrough or underline
# on the letter before it, and is no text: the reader reads the plain letters, however the page draws them
# (one form); `format` reads the page's markup and takes the mark from it
_OVERLAY = re.compile("[\u0332\u0335\u0336]")
_STRIKE_OVERLAY = re.compile("[\u0335\u0336]")
_STRUCK = re.compile("([^\u0332\u0335\u0336][\u0332]*[\u0335\u0336][\u0332\u0335\u0336]*)")


# Note: a struck run is dropped from the page read without its struck text (`strike_free`) only when it is at
# most two words and 20 characters; a longer struck run stays text. A run is the struck
# elements that touch (only blanks between them) or the struck letters that touch.
STRUCK_MAX_WORDS = 2
STRUCK_MAX_CHARS = 20


def struck_run_dropped(text: str) -> bool:
    """Whether a struck run of this text is dropped from the page read without its struck text."""
    s = " ".join(text.split())
    return len(s.split()) <= STRUCK_MAX_WORDS and len(s) <= STRUCK_MAX_CHARS


_STRUCK_TAGS = frozenset(t for t, m in _MARKUP.items() if m == "s")


def _struck_run_text(el, parent: dict) -> str:
    """The text of the run of struck elements that `el` belongs to: the elements next to it, with only blanks
    between them, joined with those blanks."""
    sibs = list(parent[el]) if el in parent else [el]
    i = next(k for k, x in enumerate(sibs) if x is el)
    while i > 0 and sibs[i - 1].tag in _STRUCK_TAGS and not (sibs[i - 1].tail or "").strip():
        i -= 1
    parts = [""]
    while True:
        parts.append("".join(sibs[i].itertext()))
        gap = sibs[i].tail or ""
        if i + 1 < len(sibs) and sibs[i + 1].tag in _STRUCK_TAGS and not gap.strip():
            parts.append(gap)
            i += 1
        else:
            return "".join(parts)


def _traverse(
    root, hidden, b: _Builder, rules: frozenset[str], maths: dict[int, str], bare: set[int],
) -> None:
    """The visibility traversal of `read`: walks the visible events of `root` in document order and feeds
    the builder `b` text, block/cell/list boundaries, breaks and math, tracking markup, tables and lists."""
    markup: list[frozenset[str]] = [frozenset()]
    cell_stack: list[list[int]] = []  # per open table: [table_id, row, col]
    tables = 0
    lists: list[list] = []  # per open list: [ordered, next number]
    cell_now: list = [None]
    pre = 0
    strike_free = "strike_free" in rules
    parent = {c: p for p in root.iter() for c in p} if strike_free else {}
    kept: set[int] = set()  # the struck elements that stay text (a run longer than the cap)
    kept_depth = 0
    for event, x in _walk(root, hidden):
        if event == "text":
            # a letter drawn with a strike overlay is struck text (optional in a text claim: `chain.unstruck`)
            pieces = _STRUCK.split(x) if not x.isascii() and _STRIKE_OVERLAY.search(x) else [x]
            kept_piece = [False] * len(pieces)
            if strike_free:
                n = 1
                while n < len(pieces):  # the struck letters that touch are one run
                    j = n
                    while j + 2 < len(pieces) and pieces[j + 1] == "":
                        j += 2
                    run = "".join(_OVERLAY.sub("", pieces[k]) for k in range(n, j + 1, 2))
                    for k in range(n, j + 1, 2):
                        kept_piece[k] = not struck_run_dropped(run)
                    n = j + 2
            for n, piece in enumerate(pieces):
                s = _OVERLAY.sub("", piece) if not piece.isascii() else piece
                if "alt_text_out" not in rules:
                    s = _MD_IMAGE.sub(lambda m: f" {m[1]} ", s)
                elif "![" in s:
                    s = _MD_IMAGE.sub(" ", s)
                struck = bool(n % 2)
                if strike_free and ((struck and not kept_piece[n]) or ("s" in markup[-1] and not kept_depth)):
                    continue  # the page read without its struck-through text (`chain.unstruck`)
                mark = markup[-1] | {"s"} if struck else markup[-1]
                b.text(s, mark | {CODE_TEXT} if pre else mark, pre=bool(pre))
            continue
        el = x
        tag = el.tag
        if (
            event == "start" and strike_free and "s" in markup[-1] and not kept_depth
            and tag in ("img", "input", "math", "checked", "unchecked")
        ):
            # a box, image or formula inside a dropped struck run draws nothing; its end event still pops
            markup.append(markup[-1])
            continue
        if event == "start":
            m = _MARKUP.get(tag)
            if strike_free and m == "s" and "s" not in markup[-1] and not struck_run_dropped(
                _struck_run_text(el, parent)
            ):
                kept.add(id(el))
                kept_depth += 1
            markup.append(markup[-1] | {m} if m else markup[-1])
            if tag == "table":
                tables += 1
                cell_stack.append([tables, -1, -1, set()])
                b.begin("text", None)
            elif tag == "tr":
                if cell_stack:
                    cell_stack[-1][1] += 1
                    cell_stack[-1][2] = -1
                b.begin("text", None)
            elif tag in ("td", "th"):
                if cell_stack:
                    st = cell_stack[-1]
                    st[2] += 1
                    while (st[1], st[2]) in st[3]:      # a slot an earlier rowspan holds
                        st[2] += 1
                    cell_now.append((st[0], st[1], st[2]))
                    b.begin("cell", cell_now[-1])
                    cs, rs = (_span(el, k) for k in ("colspan", "rowspan"))
                    if cs > 1 and "row_windows" in rules:
                        # B: a spanning cell is ONE cell: the seam after it is one blank (chain._seams)
                        markup[-1] = markup[-1] | {f"colspan{cs}"}
                    st[3].update((st[1] + dr, st[2] + dc) for dr in range(rs) for dc in range(cs))
                    st[2] += cs - 1
                else:
                    b.begin("text", cell_now[-1])
            elif tag == "br":
                b.line_break()
            elif tag == "wbr":
                pass
            elif tag in ("ol", "ul"):
                lists.append(
                    [
                        tag == "ol",
                        int(el.attrib["start"]) if el.attrib.get("start", "").lstrip("-").isdigit() else 1,
                    ]
                )
                b.begin("text", cell_now[-1])
            elif tag == "li":
                b.begin("li", cell_now[-1])
                if lists and lists[-1][0]:
                    # the number a browser draws is no printed text under space_charged (a gold '3. X'
                    # must be printed)
                    if "space_charged" not in rules:
                        b.text(f"{lists[-1][1]}. ", markup[-1])
                    lists[-1][1] += 1
            elif tag in _BLOCK_TAGS or tag in ("figcaption",):
                b.begin(_KIND.get(tag, "text"), cell_now[-1])
                if tag == "pre":
                    pre += 1
            elif tag == "img":
                if "alt_text_out" not in rules and (alt := el.attrib.get("alt")):
                    b.text(f" {alt} ", markup[-1])
                else:
                    b.text(" ", markup[-1])
            elif tag == "input":
                typ = el.attrib.get("type", "").strip().lower()
                if typ in ("checkbox", "radio"):
                    b.text(f" {'☒' if 'checked' in el.attrib else '☐'} ", markup[-1])
                elif (v := el.attrib.get("value")) is not None and typ not in ("hidden",):
                    b.text(f" {v} ", markup[-1])
            elif tag in ("checked", "unchecked"):
                b.text(f" {'☒' if tag == 'checked' else '☐'} ", markup[-1])
            elif tag == "math" and id(el) in bare:
                b.text(f"${maths[id(el)]}$", markup[-1])
            elif tag == "math":
                b.math(maths[id(el)], el.attrib.get("display") == "block", markup[-1])
            if tag != "input" and (box := _aria_box(el)):
                b.text(f" {box} ", markup[-1])
            continue
        # end
        if id(el) in kept:
            kept.discard(id(el))
            kept_depth -= 1
        markup.pop()
        if tag in ("td", "th"):
            if cell_stack:
                cell_now.pop() if len(cell_now) > 1 else None
            b.begin("text", cell_now[-1])
        elif tag == "table":
            if cell_stack:
                cell_stack.pop()
            b.begin("text", cell_now[-1])
        elif tag in ("ol", "ul"):
            if lists:
                lists.pop()
            b.begin("text", cell_now[-1])
        elif tag in _BLOCK_TAGS or tag in ("figcaption", "li", "tr"):
            if tag == "pre" and pre:
                pre -= 1
            b.begin("text", cell_now[-1])


def _span(el, name: str) -> int:
    v = el.attrib.get(name, "1").strip()
    return min(int(v), 1000) if v.isdigit() and int(v) > 0 else 1


# Note: a CDATA section, like any other `<![`, is a bogus comment in an HTML body, which ends at the first ">"
# and is hidden; in svg or math a CDATA section is a section, and its text is text.
_CDATA = re.compile(r"<!\[")


_FOREIGN = re.compile(r"<(svg|math)\b.*?</\1\s*>", re.I | re.S)


_CDATA_SECTION = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


_CDATA_BODY = re.compile(r"<!\[[^>]*>")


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
    wants_hidden = hidden and _HINT.search(h)
    wants_alt = alt and _ALT_HINT.search(h)
    if not (wants_hidden or wants_alt):
        return h
    root = _parse(h)
    changed = False
    if wants_hidden:
        for parent in list(root.iter()):
            for child in list(parent):
                if (
                    isinstance(child.tag, str)
                    and child.tag in ("template", "noscript")
                    or (isinstance(child.tag, str) and _is_hidden(child))
                ):
                    _remove(parent, child)
                    changed = True
    if wants_alt:
        for el in root.iter("img"):
            if "alt" in el.attrib:
                del el.attrib["alt"]
                changed = True
    out = h
    if changed or ("![" in h):
        body = root.find("body")
        out = _serialize(body if body is not None else root)
    if alt and "![" in out:
        out = _MD_IMAGE.sub(" ", out)
    return out


def _remove(parent, child) -> None:
    """Takes `child` out of `parent`, keeping the text that follows it."""
    tail = child.tail or ""
    kids = list(parent)
    i = kids.index(child)
    if i:
        kids[i - 1].tail = (kids[i - 1].tail or "") + tail
    else:
        parent.text = (parent.text or "") + tail
    parent.remove(child)


def _serialize(el) -> str:
    from html5lib.serializer import HTMLSerializer
    from html5lib.treewalkers import getTreeWalker

    walker = getTreeWalker("etree")(el)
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
