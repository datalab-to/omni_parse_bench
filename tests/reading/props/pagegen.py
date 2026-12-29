"""Generated pages for the reader properties: a tree of what a model's HTML draws, and the ways to write it.

A page is a `Node` tree (`E` element, `T` text). `render` writes a tree as HTML source under a `Style`
(entities or literals, tag case, quotes, white space, optional end tags); the same tree under two styles is
one drawing written two ways. `rewrites` gives trees that draw the same thing as a tree (an inert wrapper
around a run, a text node split in two, `<b>` as `<strong>`, a nested duplicate of an inline tag).

The constructs come from the census of the reader (HTML elements and attributes, markdown in text, LaTeX,
Unicode classes). Every symbol set is read from `omni_parse_bench/reading/classes.py` or the Unicode
database; none is written here.
"""

from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass, replace

from hypothesis import strategies as st

from omni_parse_bench.reading import classes
from omni_parse_bench.reading.reader import htmltree, markmap


# ----------------------------------------------------------------------------------------------- the tree
@dataclass(frozen=True)
class T:
    text: str


@dataclass(frozen=True)
class E:
    tag: str
    attrs: tuple[tuple[str, str], ...] = ()
    kids: tuple[Node, ...] = ()


Node = T | E

VOID = frozenset({"br", "hr", "img", "input", "wbr"})

# elements by what they hold; the tag names are the reader's own (htmltree), so the census is not copied here
_SHORT_MARKS = {
    "bold": "b",
    "italic": "i",
    "underline": "u",
    "inserted": "ins",
    "strike": "s",
    "sup": "sup",
    "sub": "sub",
    "code": "code",
}
_INLINE_MARKUP = {
    t: _SHORT_MARKS[m] for t, m in (markmap.TAGS | markmap.ALSO).items() if t != "pre"
} | {
    "mark": "mark",
    "tt": "code",
}
INLINE_MARKS = tuple(sorted(_INLINE_MARKUP))
HEADINGS = tuple(sorted(t for t, k in htmltree.KIND.items() if k == "heading"))
INERT = ("span", "a", "font", "small", "big", "abbr", "cite", "q", "time", "label")
# tag pairs that draw the same: each writes the same character marks
SYNONYMS: dict[str, tuple[str, ...]] = {}
for _tag, _mark in _INLINE_MARKUP.items():
    SYNONYMS.setdefault(_mark, ())
    SYNONYMS[_mark] = SYNONYMS[_mark] + (_tag,)
SYNONYMS = {m: tags for m, tags in SYNONYMS.items() if len(tags) > 1}


# ------------------------------------------------------------------------------------------ text alphabets
def _chars(*cats: str, lo: int = 0, hi: int = 0x10FFFF):
    return st.characters(categories=list(cats), min_codepoint=lo, max_codepoint=hi)


def _from(s: str):
    return st.sampled_from(sorted(set(s))) if s else st.nothing()


def _plane(lo: int, hi: int, cat: str):
    return st.characters(categories=[cat], min_codepoint=lo, max_codepoint=hi)


ASCII_LETTERS = st.characters(categories=["Ll", "Lu"], max_codepoint=0x7F)
ASCII_DIGITS = st.characters(categories=["Nd"], max_codepoint=0x7F)
ASCII_PUNCT = st.characters(categories=["Po", "Ps", "Pe", "Pd", "Sm", "Sc"], max_codepoint=0x7F)

# what a model prints in text, by census class; each class is a source of characters
CLASS_SOURCES: dict[str, st.SearchStrategy[str]] = {
    "letter_ascii": ASCII_LETTERS,
    "digit_ascii": ASCII_DIGITS,
    "punct_ascii": ASCII_PUNCT,
    "letter_any": _chars("Ll", "Lu", "Lo", "Lm", "Lt"),
    "digit_any": _chars("Nd"),
    "number_other": _chars("No", "Nl"),
    "mark": _chars("Mn", "Mc", "Me"),
    "symbol": _chars("Sm", "Sc", "Sk", "So"),
    "punct": _chars("Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po"),
    "space_unicode": _from(classes.UNICODE_SPACES),
    "format": _chars("Cf"),
    "private_use": _chars("Co"),
    "control": _chars("Cc"),
    "unassigned": _chars("Cn").filter(lambda c: c not in classes.NONCHARACTERS),
    "joiner": _from(classes.ZERO_WIDTH_JOINERS),
    "invisible": _from(classes.SPLITTING_INVISIBLES),
    "mongolian_fvs": _from(classes.MONGOLIAN_FVS),
    "variation": st.sampled_from(["\ufe0e", "\ufe0f"]),
    "bullet": _from(classes.BULLETS),
    "dash": _from(classes.DASH_FAMILY),
    "quote": _from(classes.QUOTES),
    "sign": _from(classes.SIGNS),
    "footnote": _from(classes.FOOTNOTE_MARKS),
    "raised": _from(classes.RAISED_GLYPHS),
    "lowered": _from(classes.LOWERED_GLYPHS),
    "box": _from(classes.CHECKED_BOXES_AND_MARKS + classes.UNCHECKED_GLYPHS),
    "leader": _from(classes.LEADER_DOTS + classes.ELLIPSIS),
    "currency": _from(classes.CURRENCY_SIGNS[:64]),
    "percent": _from(classes.PERCENT_SIGNS),
    "slash": _from(classes.SLASHES),
    "noncharacter": _from("".join(sorted(classes.NONCHARACTERS))),
    "overlay": _from(classes.FORMAT_OVERLAYS),
}

# OPB_PROPS_AVOID="noncharacter,escape": leave a class out of the pages, to look past a finding already
# reported (the tests run with none left out)
AVOID = frozenset(filter(None, os.environ.get("OPB_PROPS_AVOID", "").split(",")))
CLASS_SOURCES = {k: v for k, v in CLASS_SOURCES.items() if k not in AVOID}

# the page's own markup characters, as text: markdown, LaTeX and entity look-alikes (census sections 1.2, 1.3)
MARKDOWN = (
    "**",
    "*",
    "_",
    "__",
    "~~",
    "`",
    "# ",
    "## ",
    "- ",
    "* ",
    "+ ",
    "1. ",
    "1) ",
    "> ",
    "| ",
    " | ",
    "![",
    "](",
    "[",
    "]",
    "[^1]",
    "---",
)
LATEX = (
    "$",
    "$$",
    r"\(",
    r"\)",
    r"\[",
    r"\]",
    r"\alpha",
    r"\frac{a}{b}",
    r"\sqrt{x}",
    r"\text{t}",
    r"\begin{array}{cc}a&b\end{array}",
    r"\begin{aligned}x&=1\end{aligned}",
    r"\begin{pmatrix}1&2\end{pmatrix}",
    r"\%",
    r"\$",
    "^2",
    "^{n+1}",
    "_1",
    "x^2",
    "m^-1",
    r"\ceI",
    r"\n",
)
if "escape" in AVOID:
    LATEX = tuple(x for x in LATEX if x not in ("\\%", "\\$"))
ENTITY_TEXT = (
    "&amp;",
    "&lt;",
    "&gt;",
    "&quot;",
    "&#x27;",
    "&nbsp;",
    "&#65;",
    "&bogus;",
    "&amp",
    "&#",
    "&#x;",
)


def _atom(kind: str):
    return CLASS_SOURCES[kind]


@st.composite
def word(draw) -> str:
    n = draw(st.integers(1, 6))
    kind = draw(
        st.sampled_from(
            ["letter_ascii", "letter_ascii", "letter_ascii", "letter_any", "digit_ascii", "digit_any"]
        )
    )
    return "".join(draw(_atom(kind)) for _ in range(n))


@st.composite
def quantity(draw) -> str:
    """A number with a sign, a decimal, a unit or a script run: the quantities of census section 2."""
    parts = []
    if draw(st.booleans()):
        parts.append(draw(_atom("sign")))
    parts.append("".join(draw(_atom("digit_ascii")) for _ in range(draw(st.integers(1, 4)))))
    if draw(st.booleans()):
        parts.append(draw(st.sampled_from(sorted(classes.DECIMAL_POINTS + classes.GROUP_MARKS))))
        parts.append("".join(draw(_atom("digit_ascii")) for _ in range(draw(st.integers(1, 3)))))
    tail = draw(st.sampled_from(["", "", "", "unit", "raised", "lowered", "percent", "footnote", "caret"]))
    if tail == "unit":
        parts.append(
            draw(st.sampled_from(["", " "]))
            + draw(st.text(ASCII_LETTERS.filter(str.isalpha), min_size=1, max_size=3))
        )
    elif tail == "caret":
        parts.append("^" + draw(st.sampled_from(["2", "-1", "{n+1}", "n"])))
    elif tail:
        parts.append(draw(_atom(tail)))
    return "".join(parts)


@st.composite
def run(draw) -> str:
    """One run of page text: words, quantities, symbols of every census class, markdown and LaTeX."""
    kind = draw(
        st.sampled_from(
            ["word"] * 8
            + ["quantity"] * 3
            + ["class"] * 4
            + ["markdown", "latex", "entity_text", "stop", "price"]
        )
    )
    if kind == "word":
        return draw(word())
    if kind == "quantity":
        return draw(quantity())
    if kind == "class":
        return draw(_atom(draw(st.sampled_from(sorted(CLASS_SOURCES)))))
    if kind == "markdown":
        return draw(st.sampled_from(MARKDOWN))
    if kind == "latex":
        return draw(st.sampled_from(LATEX))
    if kind == "entity_text":
        return draw(st.sampled_from(ENTITY_TEXT))
    if kind == "price":
        return "$" + draw(st.text(ASCII_DIGITS, min_size=1, max_size=3))
    return draw(st.sampled_from([". ", ", ", ": ", "; ", "! ", "? ", ".", ","]))


SPACES = (" ", " ", " ", "  ", "\n", "\t", "\n  ", " \n ", "\u00a0", "\u2009", "\u3000")


@st.composite
def text(draw, min_runs: int = 1, max_runs: int = 5) -> T:
    n = draw(st.integers(min_runs, max_runs))
    out = [draw(st.sampled_from(["", "", "", " "]))]
    for i in range(n):
        out.append(draw(run()))
        out.append(draw(st.sampled_from(SPACES)) if i < n - 1 else draw(st.sampled_from(["", "", " "])))
    return T("".join(out))


# ------------------------------------------------------------------------------------------- the elements
def _cell(draw, depth: int, header: bool) -> E:
    attrs = []
    if draw(st.booleans()):
        attrs.append(("colspan", str(draw(st.sampled_from([1, 2, 3, 0, 1000, 5000])))))
    if draw(st.booleans()):
        attrs.append(("rowspan", str(draw(st.sampled_from([1, 2, 0, 1000])))))
    kids = draw(inline_kids(depth - 1))
    if depth > 1 and draw(st.integers(0, 7)) == 0:
        kids = kids + (draw(table(depth - 1)),)
    elif depth > 1 and draw(st.integers(0, 5)) == 0:
        kids = kids + (draw(block(depth - 1)),)
    return E("th" if header else "td", tuple(attrs), kids)


@st.composite
def table(draw, depth: int) -> E:
    rows = []
    for r in range(draw(st.integers(1, 3))):
        cells = tuple(
            _cell(draw, depth, r == 0 and draw(st.booleans())) for _ in range(draw(st.integers(1, 3)))
        )
        rows.append(E("tr", (), cells))
    caption = (E("caption", (), (draw(text()),)),) if draw(st.booleans()) else ()
    return E("table", (), caption + tuple(rows))


@st.composite
def inline_kids(draw, depth: int) -> tuple[Node, ...]:
    return tuple(draw(st.lists(inline(depth), min_size=0, max_size=3)))


HIDING = (
    ("hidden", ""),
    ("style", "display:none"),
    ("style", "visibility:hidden"),
    ("style", "color:red; display: none"),
    ("aria-hidden", "true"),
    ("style", "text-align:center"),
    ("style", "font-weight:bold"),
    ("style", "text-decoration: line-through"),
)


@st.composite
def inline(draw, depth: int) -> Node:
    if depth <= 0:
        return draw(text())
    kind = draw(
        st.sampled_from(
            ["text"] * 6
            + ["mark"] * 3
            + ["inert"] * 2
            + [
                "br",
                "sup",
                "sub",
                "attr",
                "drop",
                "wbr",
                "comment",
                "bold_span",
                "img",
                "figure_tag",
                "hidden_input",
            ]
        )
    )
    if kind == "text":
        return draw(text())
    if kind == "mark":
        return E(draw(st.sampled_from(INLINE_MARKS)), (), draw(inline_kids(depth - 1)))
    if kind == "inert":
        return E(draw(st.sampled_from(INERT)), (), draw(inline_kids(depth - 1)))
    if kind == "br":
        return E("br")
    if kind == "img":
        return E("img", (("alt", draw(st.sampled_from(["", "alt text", "x y"]))), ("src", "a.png")))
    if kind == "figure_tag":
        return E(draw(st.sampled_from(["svg", "canvas", "picture", "video"])), (), ())
    if kind == "hidden_input":
        return E("input", (("type", "hidden"), ("value", "secret")))
    if kind == "wbr":
        return E("wbr")
    if kind in ("sup", "sub"):
        return E(kind, (), (draw(text(max_runs=2)),))
    if kind == "attr":
        return E("span", (draw(st.sampled_from(HIDING)),), draw(inline_kids(depth - 1)))
    if kind == "drop":
        return E(draw(st.sampled_from(sorted(htmltree.DROP_TAGS - {"head", "title"}))), (), (draw(text()),))
    if kind == "comment":
        return E("!--", (), (T(draw(st.sampled_from(["x", "", " a b "]))),))
    return E("span", (("style", "font-weight:bold"),), draw(inline_kids(depth - 1)))


@st.composite
def block(draw, depth: int) -> Node:
    kind = draw(
        st.sampled_from(
            ["p"] * 4
            + ["heading", "div", "ul", "ol", "table", "blockquote", "pre", "hr", "dl", "section", "figure"]
        )
    )
    if kind == "p":
        return E("p", (), draw(inline_kids(depth)))
    if kind == "heading":
        return E(draw(st.sampled_from(HEADINGS)), (), draw(inline_kids(depth)))
    if kind in ("div", "blockquote", "section"):
        inner = draw(st.lists(block(depth - 1) if depth > 1 else inline(0), min_size=0, max_size=2))
        return E(kind, (), tuple(inner))
    if kind in ("ul", "ol"):
        attrs = ()
        if kind == "ol" and draw(st.booleans()):
            attrs = (
                draw(
                    st.sampled_from(
                        [("start", "3"), ("type", "a"), ("type", "I"), ("start", "0"), ("start", "x")]
                    )
                ),
            )
        items = []
        for _ in range(draw(st.integers(0, 3))):
            li_attrs = (
                (("value", str(draw(st.sampled_from([0, 1, 5, -2])))),)
                if draw(st.integers(0, 3)) == 0
                else ()
            )
            li_kids = draw(inline_kids(depth))
            if depth > 1 and draw(st.integers(0, 5)) == 0:
                sub_kind = draw(st.sampled_from(["ul", "ol"]))
                sub_items = tuple(
                    E("li", (), draw(inline_kids(depth - 1))) for _ in range(draw(st.integers(1, 2)))
                )
                li_kids = li_kids + (E(sub_kind, (), sub_items),)
            items.append(E("li", li_attrs, li_kids))
        return E(kind, attrs, tuple(items))
    if kind == "table":
        return draw(table(depth))
    if kind == "pre":
        return E("pre", (), (draw(text(max_runs=3)),))
    if kind == "hr":
        return E("hr")
    if kind == "dl":
        return E("dl", (), (E("dt", (), draw(inline_kids(depth))), E("dd", (), draw(inline_kids(depth)))))
    return E("figure", (), (E("figcaption", (), (draw(text()),)), draw(text())))


@st.composite
def page(draw, depth: int = 2) -> tuple[Node, ...]:
    """A page: blocks and loose inline text, as a body holds."""
    return tuple(draw(st.lists(st.one_of(block(depth), inline(depth)), min_size=0, max_size=4)))


# ---------------------------------------------------------------------------------------------- rendering
@dataclass(frozen=True)
class Style:
    """How a tree is written. `entities` maps a character class of the text to how it is escaped; `seed` picks
    among the equivalent spellings deterministically so a page and its variant differ only in the style."""

    entity: str = "literal"  # literal | dec | hex | named_where_any | mixed
    upper_tags: bool = False
    single_quotes: bool = False
    self_close: bool = False
    drop_end_tags: bool = False
    wide_space: bool = False  # a blank written as a run of blanks and line breaks
    tbody: bool = False
    seed: int = 0


_NAMED = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "\u00a0": "&nbsp;"}
OPTIONAL_END = frozenset({"p", "li", "td", "th", "tr", "dt", "dd"})


def _escape(s: str, style: Style) -> str:
    out = []
    for i, c in enumerate(s):
        need = c in "&<>"
        o = ord(c)
        entity_safe = (
            not ("\x80" <= c <= "\x9f") and c not in "\x00\r" and not unicodedata.category(c) == "Cs"
        )
        mode = style.entity
        if mode == "mixed":
            mode = ("literal", "dec", "hex", "named")[(style.seed + i * 7 + o) % 4]
        if mode == "named":
            out.append(_NAMED.get(c) or (f"&#{o};" if entity_safe and (o + style.seed) % 5 == 0 else c))
        elif mode == "dec" and entity_safe:
            out.append(f"&#{o};")
        elif mode == "hex" and entity_safe:
            out.append(f"&#x{o:X};")
        else:
            out.append(_NAMED[c] if need else c)
    return "".join(out)


def _blank_run(s: str, style: Style) -> str:
    if not style.wide_space:
        return s
    return "".join(" \n\t " if c == " " else c for c in s)


def _tag(t: str, style: Style) -> str:
    return t.upper() if style.upper_tags else t


def _attr(k: str, v: str, style: Style) -> str:
    q = "'" if style.single_quotes else '"'
    if v == "" and k == "hidden":
        return f" {k}"
    return f" {k}={q}{v}{q}"


def render(nodes: tuple[Node, ...], style: Style | None = None) -> str:
    return _render_all(nodes, style or Style(), False)


def _render_all(nodes: tuple[Node, ...], style: Style, in_pre: bool) -> str:
    return "".join(
        _render(n, style, in_pre, nodes[i + 1] if i + 1 < len(nodes) else None) for i, n in enumerate(nodes)
    )


def _render(n: Node, style: Style, in_pre: bool, after: Node | None = None) -> str:
    if isinstance(n, T):
        s = n.text if in_pre else _blank_run(n.text, style)
        return _escape(s, style)
    if n.tag == "!--":
        return "<!--" + "".join(k.text for k in n.kids if isinstance(k, T)) + "-->"
    tag = _tag(n.tag, style)
    attrs = "".join(_attr(k, v, style) for k, v in n.attrs)
    if n.tag in VOID:
        return f"<{tag}{attrs}{'/' if style.self_close else ''}>"
    pre = in_pre or n.tag == "pre"
    inner_nodes = n.kids
    if style.tbody and n.tag == "table":
        rows = tuple(k for k in n.kids if isinstance(k, E) and k.tag == "tr")
        other = tuple(k for k in n.kids if not (isinstance(k, E) and k.tag == "tr"))
        inner_nodes = other + ((E("tbody", (), rows),) if rows else ())
    inner = _render_all(inner_nodes, style, pre)
    if style.drop_end_tags and n.tag in OPTIONAL_END and _end_tag_optional(n, after):
        return f"<{tag}{attrs}>{inner}"
    return f"<{tag}{attrs}>{inner}</{tag}>"


# what the start of the next sibling closes: a `p` by any block, an `li` by an `li`, a cell by a cell or a row
_CLOSED_BY = {
    "p": htmltree.BLOCK_TAGS,
    "li": frozenset({"li"}),
    "dt": frozenset({"dt", "dd"}),
    "dd": frozenset({"dt", "dd"}),
    "td": frozenset({"td", "th"}),
    "th": frozenset({"td", "th"}),
    "tr": frozenset({"tr"}),
}


def _end_tag_optional(n: E, after: Node | None) -> bool:
    """An end tag may go only where what follows closes the element anyway: the next sibling's start tag is
    one of those that closes it, or there is none (the parent's end closes it); and nothing inside is a block
    the open element would swallow."""
    if any(isinstance(k, E) and k.tag in htmltree.BLOCK_TAGS for k in n.kids):
        return False
    return after is None or (isinstance(after, E) and after.tag in _CLOSED_BY[n.tag])


# --------------------------------------------------------------------------------------------- rewrites
def _map(nodes: tuple[Node, ...], f) -> tuple[Node, ...]:
    out: list[Node] = []
    for n in nodes:
        out.extend(f(n))
    return tuple(out)


def swap_synonyms(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """`<b>` as `<strong>`, `<i>` as `<em>`, `<s>` as `<del>` or `<strike>`, `<code>` as `<tt>`: the same
    marks."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        tag = n.tag
        for tags in SYNONYMS.values():
            if tag in tags:
                tag = tags[(tags.index(tag) + 1 + seed) % len(tags)]
        return [replace(n, tag=tag, kids=_map(n.kids, go))]

    return _map(nodes, go)


def wrap_runs_in_inert(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """Every text node inside an inert `<span>` (or not): the same characters in the same marks."""

    def go(n: Node):
        if isinstance(n, T):
            return [E("span", (), (n,))] if n.text and (seed + len(n.text)) % 2 == 0 else [n]
        return [replace(n, kids=_map(n.kids, go))]

    return _map(nodes, go)


def split_texts(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """A text node written as two adjacent comments-separated text nodes: html5lib joins them."""

    def go(n: Node):
        if isinstance(n, T):
            if len(n.text) < 2:
                return [n]
            at = 1 + (seed + len(n.text)) % (len(n.text) - 1)
            return [T(n.text[:at]), E("!--", (), (T("c"),)), T(n.text[at:])]
        return [replace(n, kids=_map(n.kids, go))]

    return _map(nodes, go)


def nest_marks(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """An inline mark tag written twice around its content: a mark is a set, so one mark."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        kids = _map(n.kids, go)
        if n.tag in _INLINE_MARKUP and n.tag not in ("sup", "sub"):
            return [E(n.tag, n.attrs, (E(n.tag, (), kids),))]
        return [replace(n, kids=kids)]

    return _map(nodes, go)


def split_marks(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """A mark element over one run of text written as two adjacent elements of the same tag."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        kids = _map(n.kids, go)
        if (
            n.tag in _INLINE_MARKUP
            and n.tag not in ("sup", "sub")
            and len(kids) == 1
            and isinstance(kids[0], T)
        ):
            text = kids[0].text
            if len(text) > 1:
                at = 1 + (seed + len(text)) % (len(text) - 1)
                return [E(n.tag, n.attrs, (T(text[:at]),)), E(n.tag, n.attrs, (T(text[at:]),))]
        return [replace(n, kids=kids)]

    return _map(nodes, go)


_HIDERS = (("hidden", ""), ("style", "display:none"), ("style", "visibility:hidden"))


def other_hider(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """What hides an element, written another way: `hidden`, `display:none` or `visibility:hidden`."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        attrs = n.attrs
        if len(attrs) == 1 and attrs[0] in _HIDERS:
            attrs = (_HIDERS[(_HIDERS.index(attrs[0]) + 1 + seed) % len(_HIDERS)],)
        return [replace(n, attrs=attrs, kids=_map(n.kids, go))]

    return _map(nodes, go)


def header_as_cell(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """A `<th>` as a `<td>` and the span attributes that say one (or `colspan="0"`) as none: the grid is
    the same."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        attrs = tuple(
            (k, v)
            for k, v in n.attrs
            if not (k in ("colspan", "rowspan") and v == "1") and not (k == "colspan" and v == "0")
        )
        return [replace(n, tag="td" if n.tag == "th" else n.tag, attrs=attrs, kids=_map(n.kids, go))]

    return _map(nodes, go)


_STYLE_OF = {
    "b": "font-weight:bold",
    "strong": "font-weight:bold",
    "i": "font-style:italic",
    "em": "font-style:italic",
    "u": "text-decoration:underline",
    "s": "text-decoration:line-through",
    "del": "text-decoration:line-through",
    "strike": "text-decoration:line-through",
}


def style_for_tag(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """`<b>`, `<i>`, `<u>`, `<s>` as a `<span>` with the style that draws the same."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        if n.tag in _STYLE_OF:
            return [E("span", (("style", _STYLE_OF[n.tag]),), _map(n.kids, go))]
        return [replace(n, kids=_map(n.kids, go))]

    return _map(nodes, go)


_NOISE = (
    ("class", "c1 c2"),
    ("id", "x"),
    ("data-bbox", "1 2 3 4"),
    ("title", "t"),
    ("lang", "fr"),
    ("dir", "rtl"),
    ("style", "text-align:center; margin:0; border:1px solid black; width:50%"),
    ("width", "10"),
    ("border", "1"),
)


def noise_attrs(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """Attributes the census finds on every element and that draw no text: class, id, data-*, title, lang,
    a style with no hiding, mark or position that moves text."""

    def go(n: Node):
        if isinstance(n, T) or n.tag == "!--":
            return [n]
        extra = tuple(
            a for i, a in enumerate(_NOISE) if (seed + i + len(n.tag)) % 3 == 0 and a[0] not in dict(n.attrs)
        )
        return [replace(n, attrs=n.attrs + extra, kids=_map(n.kids, go))]

    return _map(nodes, go)


_STRUCTURAL = frozenset(htmltree.BLOCK_TAGS | {"tr", "td", "th", "caption", "figcaption", "dt", "dd"})


def indent(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """Pretty-printed: white space between block elements and at their edges (not in a `<pre>`)."""

    def go(n: Node):
        if isinstance(n, T) or n.tag == "!--" or n.tag == "pre":
            return [n]
        kids = _map(n.kids, go)
        if n.tag in _STRUCTURAL and n.tag != "hr":
            pad = T("\n" + "  " * (1 + seed % 3))
            kids = (
                (pad, *kids, pad)
                if not any(isinstance(k, E) and k.tag in ("td", "th", "tr", "li") for k in kids)
                else tuple(x for k in kids for x in (pad, k)) + (pad,)
            )
        return [replace(n, kids=kids)]

    top = _map(nodes, go)
    return top


def shift_blank(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """A blank at the edge of a mark element moved out of it: `<b> a</b>` as ` <b>a</b>`."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        kids = _map(n.kids, go)
        if n.tag in _INLINE_MARKUP and n.tag not in ("sup", "sub") and kids and isinstance(kids[0], T):
            t0 = kids[0].text
            body = t0.lstrip(" ")
            if body != t0:
                return [T(" "), replace(n, kids=(T(body), *kids[1:]))]
        if n.tag in _INLINE_MARKUP and n.tag not in ("sup", "sub") and kids and isinstance(kids[-1], T):
            t1 = kids[-1].text
            body = t1.rstrip(" ")
            if body != t1:
                return [replace(n, kids=(*kids[:-1], T(body))), T(" ")]
        return [replace(n, kids=kids)]

    return _map(nodes, go)


_SCRIPT_STYLE = {"sup": "vertical-align:super", "sub": "vertical-align:sub"}


def style_for_script(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """`<sup>` and `<sub>` as a `<span>` with `vertical-align: super` or `sub`: a raised or lowered run."""

    def go(n: Node):
        if isinstance(n, T):
            return [n]
        if n.tag in _SCRIPT_STYLE:
            return [E("span", (("style", _SCRIPT_STYLE[n.tag]),), _map(n.kids, go))]
        return [replace(n, kids=_map(n.kids, go))]

    return _map(nodes, go)


def ol_defaults(nodes: tuple[Node, ...], seed: int) -> tuple[Node, ...]:
    """`<ol type="1" start="1">` draws the same list as `<ol>`, and `value=` on `<ul><li>` draws none."""

    def go(n: Node, in_ul: bool = False):
        if isinstance(n, T):
            return [n]
        if n.tag == "ol":
            d = dict(n.attrs)
            if d.get("type") == "1":
                d.pop("type")
            elif "type" not in d and seed % 2 == 0:
                d["type"] = "1"
            if d.get("start") == "1":
                d.pop("start")
            elif "start" not in d and seed % 3 == 0:
                d["start"] = "1"
            return [replace(n, attrs=tuple(d.items()), kids=_map(n.kids, lambda k: go(k, False)))]
        if n.tag == "ul":
            return [replace(n, kids=_map(n.kids, lambda k: go(k, True)))]
        if n.tag == "li" and in_ul:
            attrs = tuple((k, v) for k, v in n.attrs if k != "value")
            return [replace(n, attrs=attrs, kids=_map(n.kids, lambda k: go(k, False)))]
        return [replace(n, kids=_map(n.kids, lambda k: go(k, in_ul)))]

    return _map(nodes, lambda k: go(k, False))


# the rewrites whose two sources differ in the element a mark comes from: compared by each character's marks
MARKS_ONLY = frozenset({"style_for_tag", "style_for_script"})

REWRITES = {
    "split_marks": split_marks,
    "noise_attrs": noise_attrs,
    "indent": indent,
    "shift_blank": shift_blank,
    "other_hider": other_hider,
    "header_as_cell": header_as_cell,
    "style_for_tag": style_for_tag,
    "style_for_script": style_for_script,
    "ol_defaults": ol_defaults,
    "synonyms": swap_synonyms,
    "inert_span": wrap_runs_in_inert,
    "split_text": split_texts,
    "nested_mark": nest_marks,
}

STYLES = st.builds(
    Style,
    entity=st.sampled_from(["literal", "dec", "hex", "named", "mixed"]),
    upper_tags=st.booleans(),
    single_quotes=st.booleans(),
    self_close=st.booleans(),
    drop_end_tags=st.booleans(),
    wide_space=st.just(False) if "wide_space" in AVOID else st.booleans(),
    tbody=st.booleans(),
    seed=st.integers(0, 9),
)
