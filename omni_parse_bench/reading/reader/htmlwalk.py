"""DOM traversal for the reader: prepares an HTML tree and walks it into a `Builder`.

Imports HTML parsing and visibility predicates from `htmltree` (one direction).
"""

import dataclasses

from .. import classes
from ..classes import CHECKED_KEY, UNCHECKED_KEY
from . import markmap
from .builder import Builder
from .htmltree import (
    CELL_BLOCK_TAGS,
    UA_BLOCK_TAGS,
    FIGURE_TAGS,
    SCRIPT_OR_BLOCK_TAGS,
    GridPlacer,
    BLOCK_TAGS,
    CLOSE_TITLE,
    KIND,
    OPEN_TITLE,
    aria_box,
    walk,
    is_hidden,
    list_style,
    parse_readonly,
    span,
)
from ..classes import (
    READER_ALPHA_COUNTER_KINDS,
    READER_CELL_TAGS,
    READER_CHECKBOX_TYPES,
    READER_CHECK_TAG_NAMES,
    READER_DRAWN_FIGURE_TAGS,
    READER_HEADING_LEVELS,
    READER_HTML_SELF_CLOSE_VOID,
    READER_INLINE_BOUNDARY_TAGS,
    READER_LIST_OR_ROW_TAGS,
    READER_LIST_TAGS,
    READER_ROMAN_COUNTER_KINDS,
    BULLETS,
    LATEX_TABLE_ENVS,
    LIST_STYLE_ENUMERATORS,
    LIST_STYLE_NONE,
    LIST_STYLE_SYMBOLS,
    LIST_TYPE_ATTRS,
    NONCHARACTER_DROP,
)
from .records import (
    BREAK,
    BULLET_TAG,
    CODE_TEXT,
    FIGURE_BODY,
    FIGURE_REGION,
    TABLE_CAPTION,
    Heading,
    HtmlList,
    ListItem,
    TableCell,
    TableInfo,
)
from .htmltext import math_source
from omni_parse_bench.reading import ucd

_HEADING_LEVEL = READER_HEADING_LEVELS

_DRAWN_FIGURES = READER_DRAWN_FIGURE_TAGS  # `picture` holds an `<img>`
_CELL_DRAWS = FIGURE_TAGS | READER_HTML_SELF_CLOSE_VOID | CELL_BLOCK_TAGS


def _is_empty_svg(el) -> bool:
    """An `<svg>` with no child and no text draws nothing."""
    return el.tag == "svg" and not len(el) and not (el.text or "").strip()


def prepare_tree_with_math_text(h: str):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree, each math element's source and the predicate of hidden elements."""
    if "<" in h:
        # G: an unclosed `<title>` hides nothing
        h = OPEN_TITLE.sub(lambda m: "<div>" if not CLOSE_TITLE.search(h, m.end()) else m[0], h)
    root = parse_readonly(h)
    maths: dict[object, str] = {}
    for el in root.iter("math"):  # a math element is its source: its children are not walked as text
        maths[el] = math_source(el).translate(NONCHARACTER_DROP)
    return h, root, maths, is_hidden


def _emit_text_node(
    x: str,
    b: Builder,
    tbl: "_TableTracker",
    *,
    pre: int,
    code_depth: int,
    inert: int,
    cur_fmt: frozenset[str],
    cur_m: frozenset[str],
    script_depth: tuple[int, int] = (0, 0),
) -> None:
    """Emit one text node to `b`, updating cell br tracking, LaTeX table counts, and strike overlays."""
    if not classes.draws_nothing(x) and tbl.open_cells:
        tbl.open_cells[-1].saw_br = False
    if not code_depth and "\\begin{" in x:
        for _ in range(sum(x.count(f"\\begin{{{env}}}") for env in LATEX_TABLE_ENVS)):
            tbl.tables += 1
            b.doc.tables.append(TableInfo(tbl.tables, tbl.figure_depth > 0, tbl.cell_now[-1], ()))
    is_inert = bool(inert)
    if x[0] in markmap.OVERLAYS:
        n_ov = 1
        while n_ov < len(x) and x[n_ov] in markmap.OVERLAYS:
            n_ov += 1
        if not is_inert:
            b.overlay_last(x[:n_ov])
        x = x[n_ov:]
        if not x:
            return
    pieces = markmap.STRUCK_OVERLAY_RE.split(x) if markmap.STRIKE_OVERLAY_RE.search(x) else [x]
    is_code = bool(code_depth)
    for n, piece in enumerate(pieces):
        s, fc = markmap.char_marks(piece, cur_fmt, is_inert, strip_overlays=True)
        struck = bool(n % 2)
        mark = cur_m | {"strike"} if struck else cur_m
        b.text(
            s,
            mark | {CODE_TEXT} if pre else mark,
            pre=bool(pre),
            fmt=cur_fmt,
            fmt_chars=fc,
            in_code=is_code,
            inert=is_inert,
            script_depth=script_depth,
        )


def _handle_img(
    b: Builder,
    cur_fmt: frozenset[str],
    cur_m: frozenset[str],
    is_code: bool,
    is_inert: bool,
) -> None:
    b.image(cur_m, fmt=cur_fmt, in_code=is_code, inert=is_inert)


def _handle_input(
    el,
    b: Builder,
    cur_fmt: frozenset[str],
    cur_m: frozenset[str],
    is_code: bool,
    is_inert: bool,
) -> None:
    typ = el.attrib.get("type", "").strip().lower()
    if typ in READER_CHECKBOX_TYPES:
        b.text(
            f" {CHECKED_KEY if 'checked' in el.attrib else UNCHECKED_KEY} ",
            cur_m,
            fmt=cur_fmt,
            in_code=is_code,
            inert=is_inert,
        )
    elif (v := el.attrib.get("value")) is not None and typ not in ("hidden",):
        v = v.translate(NONCHARACTER_DROP)
        b.text(f" {v} ", cur_m, fmt=cur_fmt, in_code=is_code, inert=is_inert)


def _handle_math(
    el,
    b: Builder,
    maths: dict,
    enclosing_fmt: frozenset[str],
    enclosing_m: frozenset[str],
    is_code: bool,
    enclosing_inert: bool,
) -> None:
    src = maths[el]
    if not src:
        return
    # (a maths element is read as it draws, in its line, as the same TeX written `\(..\)` or `$$..$$` is; a
    # source that writes its own delimiters is read as written)
    if "$" in src:
        written = src
    else:
        written = f"$${src}$$" if el.attrib.get("display") == "block" else f"\\({src}\\)"
    b.text(
        written,
        enclosing_m,
        fmt=enclosing_fmt,
        in_code=is_code,
        inert=enclosing_inert,
    )


def _push_extras(el, tag: str, parent_extra: frozenset[str]) -> frozenset[str]:
    extra = parent_extra
    if tag == "table" or tag in READER_CELL_TAGS:
        extra = frozenset(t for t in extra if not t.startswith("colspan"))
    if tag == "tt":
        extra = extra | {"code"}
    if tag == "figure":
        extra = extra | {FIGURE_BODY}
    elif tag == "figcaption":
        extra = extra - {FIGURE_BODY}
    elif tag == "caption":
        extra = extra | {TABLE_CAPTION}
    if "img-text" in (el.attrib.get("class") or "").split() or (
        tag in FIGURE_TAGS and bool(len(el) or (el.text or "").strip())
    ):
        extra = extra | {FIGURE_REGION}
    return extra


def _open_list(tag: str, el, b: Builder, tbl: "_TableTracker", lists: list, open_lists: list) -> None:
    raw_start = el.attrib.get("start", "").strip()
    start_val = (int(raw_start) if ucd.isdecimal(raw_start.lstrip("-")) else 1) if tag == "ol" else None
    lists.append(
        [
            tag == "ol",
            start_val if start_val is not None else 1,
            el.attrib.get("type", "1"),
            start_val,
            _declared_style(el),
        ]
    )
    b.begin("text", tbl.cell_now[-1])
    slot = len(b.doc.lists)
    first = len(b.doc.tokens)
    b.doc.lists.append(HtmlList(tag, start_val, first, first))
    open_lists.append((tag, start_val, first, slot))


def _open_list_item(
    el,
    b: Builder,
    tbl: "_TableTracker",
    lists: list,
    open_items: list,
    cur_fmt: frozenset[str],
    cur_m: frozenset[str],
    is_code: bool,
    is_inert: bool,
) -> None:
    b.begin("li", tbl.cell_now[-1])
    kind = ("ol" if lists[-1][0] else "ul") if lists else "ul"
    start_val = lists[-1][3] if lists else None
    slot = len(b.doc.list_items)
    first = len(b.doc.tokens)
    b.doc.list_items.append(ListItem(kind, start_val, first, first))
    open_items.append((kind, start_val, first, slot))
    counter = lists[-1] if lists else [False, 1, "1", None, None]
    if counter[0] and ucd.isdecimal((value := el.attrib.get("value", "").strip()).lstrip("-")):
        counter[1] = int(value)
    drawn = _drawn_marker(counter[0], _declared_style(el) or counter[4], el, counter[2])
    if drawn is not None:
        b.text(
            f"{_enumerator(counter[1], drawn)}. " if drawn else f"{BULLETS[0]} ",
            cur_m | {BULLET_TAG},
            fmt=cur_fmt,
            in_code=is_code,
            inert=is_inert,
        )
    counter[1] += 1


def _handle_end_tag(
    tag: str,
    b: Builder,
    tbl: "_TableTracker",
    lists: list,
    open_lists: list,
    open_items: list,
    open_headings: list,
    pre: int,
) -> int:
    if tag in READER_CELL_TAGS:
        tbl.leave_cell()
        b.begin("text", tbl.cell_now[-1])
        tbl.end_cell(len(b.doc.tokens), trim=True)
    elif tag == "table":
        b.begin("text", tbl.cell_now[-1])
        tbl.end_table()
    elif tag in READER_LIST_TAGS:
        if lists:
            lists.pop()
        b.begin("text", tbl.cell_now[-1])
        if open_lists:
            kind, start_val, first, slot = open_lists.pop()
            first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
            b.doc.lists[slot] = HtmlList(kind, start_val, first, last)
    elif tag in BLOCK_TAGS or tag in READER_LIST_OR_ROW_TAGS:
        if tag == "pre" and pre:
            pre -= 1
        elif tag == "figure" and tbl.figure_depth:
            tbl.figure_depth -= 1
        elif tag == "thead" and tbl.cell_stack and tbl.cell_stack[-1].thead_depth:
            tbl.cell_stack[-1].thead_depth -= 1
        b.begin("text", tbl.cell_now[-1])
        if tag == "li" and open_items:
            kind, start_val, first, slot = open_items.pop()
            first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
            b.doc.list_items[slot] = ListItem(kind, start_val, first, last)
        elif tag in _HEADING_LEVEL and open_headings:
            lvl, first, slot = open_headings.pop()
            first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
            b.doc.headings[slot] = Heading(lvl, first, last)
    return pre


def _handle_start_tag(
    tag: str,
    el,
    b: Builder,
    tbl: "_TableTracker",
    extras_stack: list,
    fmt_stack: list,
    cur_m: frozenset[str],
    is_code: bool,
    is_inert: bool,
    lists: list,
    open_lists: list,
    open_items: list,
    open_headings: list,
    maths: dict,
    inert: int,
    pre: int,
) -> int:
    cur_fmt = fmt_stack[-1]
    if tag == "table":
        tbl.start_table()
        b.begin("text", None)
    elif tag == "tr":
        tbl.start_row()
        b.begin("text", None)
    elif tag in READER_CELL_TAGS:
        cs = tbl.start_cell(tag, el, len(b.doc.tokens))
        if cs is not None:
            b.begin("cell", tbl.cell_now[-1])
            if cs > 1:
                extras_stack[-1] = extras_stack[-1] | {f"colspan{cs}"}
        else:
            b.begin("text", tbl.cell_now[-1])
    elif tag == "br":
        b.line_break()
    elif tag == "wbr":
        pass
    elif tag in READER_LIST_TAGS:
        _open_list(tag, el, b, tbl, lists, open_lists)
    elif tag == "li":
        _open_list_item(el, b, tbl, lists, open_items, cur_fmt, cur_m, is_code, is_inert)
    elif tag in BLOCK_TAGS or tag in ("figcaption",):
        b.begin(KIND.get(tag, "text"), tbl.cell_now[-1])
        if tag == "pre":
            pre += 1
        elif tag == "figure":
            tbl.figure_depth += 1
        elif tag == "thead" and tbl.cell_stack:
            tbl.cell_stack[-1].thead_depth += 1
        elif (lvl := _HEADING_LEVEL.get(tag)) is not None:
            slot = len(b.doc.headings)
            first = len(b.doc.tokens)
            b.doc.headings.append(Heading(lvl, first, first))
            open_headings.append((lvl, first, slot))
    elif tag == "img":
        _handle_img(b, cur_fmt, cur_m, is_code, is_inert)
    elif tag in _DRAWN_FIGURES and not _is_empty_svg(el):
        b.image(cur_m, fmt=cur_fmt, in_code=is_code, inert=is_inert)
    elif tag == "input":
        _handle_input(el, b, cur_fmt, cur_m, is_code, is_inert)
    elif tag in READER_CHECK_TAG_NAMES:
        b.text(
            f" {CHECKED_KEY if tag == 'checked' else UNCHECKED_KEY} ",
            cur_m,
            fmt=cur_fmt,
            in_code=is_code,
            inert=is_inert,
        )
    elif tag == "math":
        enclosing_fmt = fmt_stack[-2]
        _handle_math(el, b, maths, enclosing_fmt, cur_m, is_code, inert > 1)
    if tag != "input" and (box := aria_box(el)):
        b.text(f" {box} ", cur_m, fmt=cur_fmt, in_code=is_code, inert=is_inert)
    return pre


def _cur_markup(tag_marks: frozenset[str], extra: frozenset[str], inline_code_depth: int) -> frozenset[str]:
    base = set(tag_marks)
    if not inline_code_depth:
        base.discard("code")
    return frozenset(base) | extra


_COALESCE_FLUSH_TAGS = (
    BLOCK_TAGS
    | CELL_BLOCK_TAGS
    | UA_BLOCK_TAGS
    | READER_INLINE_BOUNDARY_TAGS
    | _DRAWN_FIGURES
    | {"img"}
)


def traverse(
    root,
    hidden,
    b: Builder,
    maths: dict[int, str],
) -> None:
    """Walk visible events of `root` in document order and feed `b`."""
    extras_stack: list[frozenset[str]] = [frozenset()]
    fmt_stack: list[frozenset[str]] = [frozenset()]
    tag_stack: list[frozenset[str]] = [frozenset()]
    script_depth_stack: list[tuple[int, int]] = [(0, 0)]
    inert = code_depth = inline_code_depth = pre = 0
    tbl = _TableTracker(b)
    open_headings: list[tuple[int, int, int]] = []
    open_lists: list[tuple[str, int | None, int, int]] = []
    open_items: list[tuple[str, int | None, int, int]] = []
    lists: list[list] = []
    pending: list | None = None

    def _flush_pending() -> None:
        nonlocal pending
        if pending is None:
            return
        parts_p, pm, pfmt, ppre, pcode, pinert, pdepth = pending
        pending = None
        _emit_text_node(
            "".join(parts_p), b, tbl, pre=ppre, code_depth=pcode, inert=pinert, cur_fmt=pfmt,
            cur_m=pm, script_depth=pdepth,
        )

    for event, x in walk(root, hidden, opaque=frozenset({"math"})):
        if event == "hidden":
            if isinstance(x.tag, str) and (x.tag == "table" or next(x.iter("table"), None) is not None):
                _flush_pending()
                tbl.tables = _collect_hidden_tables(x, b, tbl.tables, tbl.figure_depth, tbl.cell_now[-1])
            continue
        if event == "text":
            if not (x := x.translate(NONCHARACTER_DROP)):
                continue
            cur_m = _cur_markup(tag_stack[-1], extras_stack[-1], inline_code_depth)
            key_p = (cur_m, fmt_stack[-1], pre, code_depth, inert, script_depth_stack[-1])
            if pending is not None and tuple(pending[1:]) == key_p:
                pending[0].append(x)
            else:
                _flush_pending()
                pending = [[x], *key_p]
            continue
        el = x
        tag = el.tag
        if event == "start":
            if tag in _COALESCE_FLUSH_TAGS or (tag != "input" and aria_box(el)):
                _flush_pending()
            tbl.track_inside_cells(tag, el, track_blocks=True)
            extras_stack.append(_push_extras(el, tag, extras_stack[-1]))
            inert += tag in markmap.INERT
            code_depth += tag in markmap.CODE_TAGS
            inline_code_depth += tag == "code"
            fmt_stack.append(
                markmap.push_element_marks(fmt_stack[-1], tag, el.attrib.get("style") or "", bool(inert))
            )
            own_fmt = markmap.push_element_marks(frozenset(), tag, el.attrib.get("style") or "", bool(inert))
            # (an element's own style takes its default mark off: `<sup style="vertical-align: baseline">`)
            tag_kind = markmap.TAGS.get(tag) if markmap.TAGS.get(tag) in own_fmt else None
            sup_d = script_depth_stack[-1][0] + (
                1 if (not inert and (tag_kind == "sup" or "sup" in own_fmt)) else 0
            )
            sub_d = script_depth_stack[-1][1] + (
                1 if (not inert and (tag_kind == "sub" or "sub" in own_fmt)) else 0
            )
            script_depth_stack.append((sup_d, sub_d))
            script_fmt = fmt_stack[-1] & {"sup", "sub"}
            tag_stack.append(
                (tag_stack[-1] | {tag_kind} if tag_kind else tag_stack[-1]) | script_fmt
            )
            cur_m = _cur_markup(tag_stack[-2 if tag == "math" else -1], extras_stack[-1], inline_code_depth)
            pre = _handle_start_tag(
                tag, el, b, tbl, extras_stack, fmt_stack, cur_m,
                bool(code_depth), bool(inert), lists, open_lists, open_items, open_headings,
                maths, inert, pre,
            )
            continue
        if tag in _COALESCE_FLUSH_TAGS:
            _flush_pending()
        extras_stack.pop()
        fmt_stack.pop()
        tag_stack.pop()
        script_depth_stack.pop()
        inline_code_depth -= tag == "code"
        inert -= tag in markmap.INERT
        code_depth -= tag in markmap.CODE_TAGS
        pre = _handle_end_tag(tag, b, tbl, lists, open_lists, open_items, open_headings, pre)
    _flush_pending()


@dataclasses.dataclass(slots=True)
class _OpenTable:
    id: int
    doc_idx: int
    placer: GridPlacer = dataclasses.field(default_factory=GridPlacer)
    thead_depth: int = 0
    cells: list[TableCell | None] = dataclasses.field(default_factory=list)
    to_end_slots: list[int] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(slots=True)
class _OpenCell:
    table: int
    row: int
    col: int
    header: bool
    rowspan: int
    colspan: int
    first: int
    in_figure: bool
    cells_list: list[TableCell | None]
    slot: int
    scope: str = ""
    element: object = None
    block_tags: list[str] = dataclasses.field(default_factory=list)
    saw_br: bool = False
    double_br: bool = False
    has_figure: bool = False
    has_markup: bool = False


def _finish_table(b: Builder, st: _OpenTable) -> None:
    if st.to_end_slots:
        num_rows = st.placer.row + 1
        for idx in st.to_end_slots:
            tc = st.cells[idx]
            if tc is not None:
                st.cells[idx] = dataclasses.replace(tc, rowspan=max(1, num_rows - tc.row))
    b.doc.tables[st.doc_idx] = dataclasses.replace(b.doc.tables[st.doc_idx], cells=tuple(st.cells))


class _TableTracker:
    """Shared table/row/cell placement state for `traverse` and `_collect_hidden_tables`."""

    __slots__ = ("b", "tables", "figure_depth", "cell_stack", "open_cells", "cell_now")

    def __init__(
        self,
        b: Builder,
        tables: int = 0,
        figure_depth: int = 0,
        parent_cell: tuple[int, int, int] | None = None,
    ) -> None:
        self.b = b
        self.tables = tables
        self.figure_depth = figure_depth
        self.cell_stack: list[_OpenTable] = []
        self.open_cells: list[_OpenCell] = []
        self.cell_now: list[tuple[int, int, int] | None] = [parent_cell]

    def track_inside_cells(self, tag: str, el, *, track_blocks: bool = False) -> None:
        if not self.open_cells:
            return
        cur_cell = self.open_cells[-1]
        if track_blocks and tag in UA_BLOCK_TAGS and not (tag == "table" and self.figure_depth):
            # (a table in a `<figure>` is the system's reading of the figure: no block in the cell)
            cur_cell.block_tags.append(tag)
        if tag in FIGURE_TAGS and not (tag == "svg" and not len(el) and not (el.text or "").strip()):
            for oc in self.open_cells:
                oc.has_figure = True
        if tag in SCRIPT_OR_BLOCK_TAGS:
            for oc in self.open_cells:
                oc.has_markup = True
        if track_blocks:
            if tag == "br":
                if cur_cell.saw_br:
                    cur_cell.double_br = True
                else:
                    cur_cell.saw_br = True
            elif tag in _CELL_DRAWS:
                cur_cell.saw_br = False

    def start_table(self, *, hidden: bool = False) -> None:
        self.tables += 1
        tbl_idx = len(self.b.doc.tables)
        self.b.doc.tables.append(
            TableInfo(self.tables, self.figure_depth > 0, self.cell_now[-1], (), hidden=hidden)
        )
        self.cell_stack.append(_OpenTable(self.tables, tbl_idx))

    def start_row(self) -> None:
        if self.cell_stack:
            self.cell_stack[-1].placer.start_row()

    def start_cell(self, tag: str, el, first_tok: int) -> int | None:
        if not self.cell_stack:
            return None
        st = self.cell_stack[-1]
        if st.placer.row < 0:
            st.placer.start_row()
        raw_rs = el.attrib.get("rowspan")
        to_end = isinstance(raw_rs, str) and raw_rs.strip() == "0"
        rs = 1 if to_end else span(raw_rs)
        cs = span(el.attrib.get("colspan"))
        row_idx, col_start = st.placer.place_cell(rs, cs, to_end=to_end)
        self.cell_now.append((st.id, row_idx, col_start))
        c_slot = len(st.cells)
        st.cells.append(None)
        if to_end:
            st.to_end_slots.append(c_slot)
        self.open_cells.append(
            _OpenCell(
                table=st.id,
                row=row_idx,
                col=col_start,
                header=tag == "th" or st.thead_depth > 0,
                rowspan=rs,
                colspan=cs,
                first=first_tok,
                in_figure=self.figure_depth > 0,
                cells_list=st.cells,
                slot=c_slot,
                scope=el.attrib.get("scope", "").strip(),
                element=el,
            )
        )
        return cs

    def leave_cell(self) -> None:
        if self.cell_stack and len(self.cell_now) > 1:
            self.cell_now.pop()

    def end_cell(self, end_tok: int, *, trim: bool = False) -> None:
        if self.cell_stack and self.open_cells:
            c = self.open_cells.pop()
            first, last = _trim_span(self.b.doc.tokens, c.first, end_tok) if trim else (c.first, end_tok)
            c.cells_list[c.slot] = TableCell(
                c.table,
                c.row,
                c.col,
                c.header,
                c.rowspan,
                c.colspan,
                first,
                last,
                tuple(c.block_tags),
                c.double_br,
                c.in_figure,
                c.has_figure,
                c.has_markup,
                c.scope,
                c.element,
            )

    def end_table(self) -> None:
        if self.cell_stack:
            _finish_table(self.b, self.cell_stack.pop())


def _collect_hidden_tables(
    root, b: Builder, tables: int, figure_depth: int, parent_cell: tuple[int, int, int] | None
) -> int:
    """Record hidden `<table>` elements under `root` in `b.doc.tables` without emitting tokens."""
    tok_pos = len(b.doc.tokens)
    tbl = _TableTracker(b, tables, figure_depth, parent_cell)
    stack: list = [("start", root)]
    while stack:
        ev, el = stack.pop()
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if ev == "start":
            tbl.track_inside_cells(tag, el, track_blocks=False)
            if tag == "figure":
                tbl.figure_depth += 1
            elif tag == "thead" and tbl.cell_stack:
                tbl.cell_stack[-1].thead_depth += 1
            elif tag == "table":
                tbl.start_table(hidden=True)
            elif tag == "tr":
                tbl.start_row()
            elif tag in READER_CELL_TAGS:
                tbl.start_cell(tag, el, tok_pos)
            stack.append(("end", el))
            for child in reversed(list(el)):
                stack.append(("start", child))
        else:
            if tag in READER_CELL_TAGS:
                tbl.leave_cell()
                tbl.end_cell(tok_pos)
            elif tag == "table":
                tbl.end_table()
            elif tag == "figure" and tbl.figure_depth:
                tbl.figure_depth -= 1
            elif tag == "thead" and tbl.cell_stack and tbl.cell_stack[-1].thead_depth:
                tbl.cell_stack[-1].thead_depth -= 1
    return tbl.tables


def _declared_style(el) -> str | None:
    """The list style an element declares in its `style` attribute (see `htmltree.list_style`)."""
    return list_style(el)


def _drawn_marker(ordered: bool, style: str | None, el, list_type: str) -> str | None:
    """What a browser draws before the item `el` of a list: None (nothing, `list-style-type: none`), `""` (a
    symbol), or the kind of counter (`1`, `a`, `A`, `i`, `I`). The style the item or its list declares wins,
    then the `type` attribute of the item or the list, then the list's own default (a number in `<ol>`, a
    symbol in `<ul>`)."""
    if style is None:
        attr = el.attrib.get("type") or (list_type if list_type != "1" or ordered else "")
        style = LIST_TYPE_ATTRS.get(attr) or (attr.lower() if attr.lower() in LIST_STYLE_SYMBOLS else None)
    if style is None:
        return "1" if ordered else ""
    if style == LIST_STYLE_NONE:
        return None
    return LIST_STYLE_ENUMERATORS.get(style, "")


def _enumerator(n: int, kind: str) -> str:
    """The number a browser draws for item `n` of an `<ol type=kind>`: `1`, `a`, `A`, `i`, `I`."""
    if kind in READER_ALPHA_COUNTER_KINDS and n > 0:
        out = ""
        while n:
            n, r = divmod(n - 1, 26)
            out = ucd.char(ord(kind) + r) + out
        return out
    if kind in READER_ROMAN_COUNTER_KINDS and 0 < n < _ROMAN_MAX:
        out_parts: list[str] = []
        for v, sym in (
            (1000, "m"),
            (900, "cm"),
            (500, "d"),
            (400, "cd"),
            (100, "c"),
            (90, "xc"),
            (50, "l"),
            (40, "xl"),
            (10, "x"),
            (9, "ix"),
            (5, "v"),
            (4, "iv"),
            (1, "i"),
        ):
            while n >= v:
                out_parts.append(sym)
                n -= v
        out = "".join(out_parts)
        return out.upper() if kind == "I" else out
    return str(n)


_ROMAN_MAX = 4000


def _trim_span(tokens, first: int, last: int) -> tuple[int, int]:
    """Drops a leading inter-block `Break` from a recorded `[first, last)` token span."""
    if first < last and tokens[first].cls == BREAK:
        return first + 1, last
    return first, last
