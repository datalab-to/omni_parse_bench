"""The reader: an output's HTML as a document D of blocks, lines and tokens, and a gold string as tokens.

    read(h)           HTML -> `Document`: the visible text only, in blocks and lines, each line tokens
    tokenize(s)       a plain string (a test's gold) -> tokens, by the same rules
    visible_html(h)   the HTML with the text a page hides (and image alt text) taken out, still HTML

One HTML5 parser (html5lib, the WHATWG algorithm, scripting on) reads every output, so malformed HTML has one
reading. Text the page hides is not read; what a reader draws on screen is: `aria-hidden` text is kept.

    dropped    <script> <style> <template> <noscript> <head> <title>, comments, <input type=hidden>, elements
               with the `hidden` attribute or an inline style `display:none` / `visibility:hidden`, and
               everything inside them
    alt text   is not text; a figure contributes its caption
    cells      a table cell is its own block, tagged (table, row, column); a window never crosses one

This is the Id reading: the Text fold (compatibility forms, typography) is a later stage between the
quantity scan and word tokenization, so a Word here is not yet a Text token.

Tokens (classes below) are fixed for an output: no later step splits or joins one. Text is cut into grapheme
clusters (UAX #29, at the Unicode version of the pinned `regex`), and each cluster takes its script's class:
spaced scripts make a `Word` of a run; Han, kana, Hangul and the phrase-spaced scripts make one `Word` per
cluster. A quantity (`Qty`) is read once, on the raw characters, before any fold.

The reader's rules are named (`RULES`); it reads all of them, unless it is given `rules`.
"""

from __future__ import annotations

import functools
import html as _html
import re
from collections.abc import Iterable, Iterator

import html5lib

from ... import work
from ..views import MalformedOutput
from .records import (  # noqa: F401
    BREAK,
    Block,
    CLASSES,
    CONTENT,
    Document,
    MARK,
    MATH,
    QTY,
    RULES,
    SPACE,
    SYM,
    Token,
    WORD,
    WRAP,
    _rules,
)
from .charscripts import (  # noqa: F401
    CHARACTER,
    HANGUL,
    PHRASE,
    SPACED,
    _CLUSTER,
    _WRAP_HYPHEN,
    _character,
    _code_cluster,
    _digit_zero,
    _glues,
    _glues_or_underscore,
    _is_digit,
    _is_letter,
    _is_mark,
    _last_base,
    _letter_script,
    _spaced_letter,
    script_class,
)
from .qtyscan import (  # noqa: F401
    QTY_SUFFIX,
    SOFT_BREAK,
    SUP_CLOSE,
    SUP_OPEN,
    _CJK_MAGNITUDES_SPACED,
    _DATE,
    _DECIMAL_POINTS,
    _FOOTNOTE_ANY,
    _FOOTNOTE_BRACKET,
    _LEAD_DOTS,
    _MINUS,
    _RAISED_DOTS,
    _SIGNS,
    _SIGN_BEFORE,
    _SPACE_BEFORE_UNIT,
    _SUP_DIGITS,
    _SUP_GLYPH_CHARS,
    _SUP_MARK,
    _SUP_MINUS,
    _UNIT_CHARACTERS,
    _blank,
    _date_fields,
    _digit_after_code,
    _ends_leader_run,
    _number_before_operator,
    _operand_start,
    _qty_end,
    _spaced_sign,
    _spec_sign_ok,
    _spec_spaced_end,
    _unit_exponent_dash,
    qty_canon,
)
from .wraps import _join_wraps, _math_source, _wrap_case_ok  # noqa: F401
from .linescan import _tokenize_line  # noqa: F401
from .foldmap import _fold_records  # noqa: F401
from .builder import _Builder  # noqa: F401

# ------------------------------------------------------------------------------------------ token classes


# ------------------------------------------------------------------------------------------------- scripts


# ---------------------------------------------------------------------------------------------- quantities


# ----------------------------------------------------------------------------------------------- tokenizer


# ------------------------------------------------------------------------------------- building a document


# ------------------------------------------------------------------------------------------- the HTML walk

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


def _prepare_tree(h: str, rules: frozenset[str]):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree with each math element collapsed to its source, and the predicate of hidden elements.
    Returns `(h, root, maths, hidden)`."""
    if "visibility" in rules and "<" in h:
        # G (B12): an unclosed `<title>` hides nothing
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
    for event, x in _walk(root, hidden):
        if event == "text":
            s = x
            if "alt_text_out" not in rules:
                s = _MD_IMAGE.sub(lambda m: f" {m[1]} ", s)
            elif "![" in s:
                s = _MD_IMAGE.sub(" ", s)
            b.text(s, markup[-1], pre=bool(pre))
            continue
        el = x
        tag = el.tag
        if event == "start":
            m = _MARKUP.get(tag)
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
                    # 1117: the number a browser draws is no printed text under space_charged (a gold '3. X'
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
            continue
        # end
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


def read(h: str, *, rules: Iterable[str] | None = None, output: bool = True) -> Document:
    """The document D of an output's HTML. Raises `MalformedOutput` when `h` is not a string. `rules`
    names the reader's rules in force (default: all of `RULES`)."""
    if not isinstance(h, str):
        raise MalformedOutput(f"html must be a string, not {type(h).__name__}: {h!r:.80}")
    rules = _rules(rules)
    before = work.snapshot()
    h, root, maths, hidden, bare = _prepare_tree(h, rules)
    b = _Builder(rules, output)
    _traverse(root, hidden, b, rules, maths, bare)
    doc = b.finish()
    work.check_read(len(h), before)
    return doc


def _span(el, name: str) -> int:
    v = el.attrib.get(name, "1").strip()
    return min(int(v), 1000) if v.isdigit() and int(v) > 0 else 1


# ---------------------------------------------------------------------------------------------- gold text


def tokenize(s: str, *, output: bool = False, rules: Iterable[str] | None = None) -> list[Token]:
    """The tokens of a plain string (a test's gold, or text that carries no markup): lines split at "\\n" and
    U+2029, `Break` between them, the same classes as `read`. A gold string has no `Wrap`."""
    rules = _rules(rules)
    b = _Builder(rules, output)
    for k, piece in enumerate(re.split("[\n ]", s)):
        if k:
            b.line_break()
        b.text(piece, frozenset(), pre=True)
    b.flush()
    toks = b.finish().tokens
    return [
        t if t.block < 0
        else Token(
            t.cls,
            t.text,
            t.canon,
            -1,
            -1,
            t.start,
            t.end,
            t.markup,
            None,
            t.script,
            math=t.math,
            soft=t.soft,
        )
        for t in toks
    ]


# --------------------------------------------------------------------------------- hiding, for the scorer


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
