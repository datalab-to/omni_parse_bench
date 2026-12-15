"""DOM traversal for the reader: prepares an HTML5 tree and walks it into a `Builder`.

Imports HTML5 parsing and visibility predicates from `htmltree` (one direction).
"""

import dataclasses

from .. import invisible
from . import markmap
from .builder import Builder
from .htmltree import (
    CELL_BLOCK_TAGS,
    FIGURE_TAGS,
    SCRIPT_OR_BLOCK_TAGS,
    GridPlacer,
    BLOCK_TAGS,
    CLOSE_TITLE,
    KIND,
    MARKUP,
    MD_IMAGE,
    OPEN_TITLE,
    STRIKE_OVERLAY,
    STRUCK,
    aria_box,
    walk,
    is_hidden,
    is_struck,
    parse_readonly,
    span,
)
from .records import BREAK, CODE_TEXT, Heading, HtmlList, ListItem, TableCell, TableInfo
from .wraps import math_source

_HEADING_LEVEL = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}

_CELL_DRAWS = FIGURE_TAGS | frozenset({"hr", "input", "math", "checked", "unchecked"}) | CELL_BLOCK_TAGS


def prepare_tree_with_math_text(h: str, rules: frozenset[str]):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree, each math element's source, the predicate of hidden elements,
    the set of bare inline `<math>` elements, and the raw text of childless `<math>` elements."""
    if "visibility" in rules and "<" in h:
        # G: an unclosed `<title>` hides nothing
        h = OPEN_TITLE.sub(lambda m: "<div>" if not CLOSE_TITLE.search(h, m.end()) else m[0], h)
    root = parse_readonly(h)
    maths: dict[int, str] = {}
    bare: set[int] = set()  # the <math> elements that hold only TeX text
    text_maths: dict[int, str] = {}
    for el in root.iter("math"):  # a math element is its source: its children are not walked as text
        maths[id(el)] = math_source(el)
        if len(el) == 0 and el.text:
            text_maths[id(el)] = el.text
        if (
            "space_charged" in rules
            and len(el) == 0
            and el.attrib.get("display") != "block"
            and maths[id(el)]
            and "$" not in maths[id(el)]
        ):
            # 1350 (B): bare TeX in a <math> element reads like the `$..$` form, inside its line
            bare.add(id(el))
    hidden = (
        is_hidden if "visibility" in rules else (lambda el: el.tag in ("script", "style", "head", "title"))
    )
    return h, root, maths, hidden, bare, text_maths


def traverse(
    root,
    hidden,
    b: Builder,
    rules: frozenset[str],
    maths: dict[int, str],
    bare: set[int],
    *,
    text_maths: dict[int, str] | None = None,
) -> None:
    """The visibility traversal of `read`: walks the visible events of `root` in document order and feeds
    the builder `b` text, block/cell/list boundaries, breaks and math, tracking markup, format marks,
    tables, headings and lists."""
    markup: list[frozenset[str]] = [frozenset()]
    fmt_stack: list[frozenset[str]] = [frozenset()]
    inert = 0
    code_depth = 0
    cell_stack: list[_OpenTable] = []
    open_cells: list[_OpenCell] = []
    open_headings: list[tuple[int, int, int]] = []  # (level, first, doc_heading_idx)
    open_lists: list[tuple[str, int | None, int, int]] = []  # (kind, start, first, doc_list_idx)
    open_items: list[tuple[str, int | None, int, int]] = []  # (kind, start, first, doc_item_idx)
    tables = 0
    lists: list[list] = []  # per open list: [ordered, next number, type, start_attr]
    cell_now: list = [None]
    pre = 0
    figure_depth = 0
    strike_free = "strike_free" in rules
    overlay_free = "overlay_free" in rules  # only the letters drawn with a strike overlay are dropped
    last_closed: dict[int | None, int] = {}  # per enclosing table id: doc_idx of just-closed table
    for event, x in walk(root, hidden, opaque=frozenset({"math"})):
        if event == "hidden":
            if isinstance(x.tag, str) and (x.tag == "table" or next(x.iter("table"), None) is not None):
                tables = _collect_hidden_tables(x, b, tables, figure_depth, cell_now[-1])
            continue
        if event == "text":
            if not invisible.draws_nothing(x):
                last_closed.pop(cell_stack[-1].id if cell_stack else None, None)
                if open_cells:
                    open_cells[-1].saw_br = False
            # a letter drawn with a strike overlay is struck text (optional in a text claim: `chain.unstruck`)
            pieces = STRUCK.split(x) if not x.isascii() and STRIKE_OVERLAY.search(x) else [x]
            cur_fmt = fmt_stack[-1]
            is_inert = bool(inert)
            is_code = bool(code_depth)
            for n, piece in enumerate(pieces):
                s, fc = markmap.char_marks(piece, cur_fmt, is_inert, strip_overlays=True)
                if "alt_text_out" not in rules:
                    if "![" in s:
                        s2 = MD_IMAGE.sub(lambda m: f" {m[1]} ", s)
                        if s2 != s:
                            s = s2
                            fc = None
                elif "![" in s:
                    s2 = MD_IMAGE.sub(" ", s)
                    if s2 != s:
                        s = s2
                        fc = None
                struck = bool(n % 2)
                if strike_free and (struck or "s" in markup[-1]) or overlay_free and struck:
                    continue  # the page read without its struck-through text (`chain.unstruck`)
                mark = markup[-1] | {"s"} if struck else markup[-1]
                b.text(
                    s,
                    mark | {CODE_TEXT} if pre else mark,
                    pre=bool(pre),
                    fmt=cur_fmt,
                    fmt_chars=fc,
                    in_code=is_code,
                    inert=is_inert,
                )
            continue
        el = x
        tag = el.tag
        if (
            event == "start"
            and strike_free
            and "s" in markup[-1]
            and tag in ("img", "input", "math", "checked", "unchecked")
        ):
            # a box, image or formula inside a dropped struck run draws nothing; its end event still pops
            markup.append(markup[-1])
            if tag in markmap.INERT:
                inert += 1
            if tag in markmap.CODE_TAGS:
                code_depth += 1
            fmt_stack.append(frozenset() if inert else fmt_stack[-1])
            continue
        if event == "start":
            if open_cells:
                cur_cell = open_cells[-1]
                if tag in CELL_BLOCK_TAGS:
                    cur_cell.block_tags.append(tag)
                if tag in FIGURE_TAGS:
                    for oc in open_cells:
                        oc.has_figure = True
                if tag in SCRIPT_OR_BLOCK_TAGS:
                    for oc in open_cells:
                        oc.has_markup = True
                if tag == "br":
                    if cur_cell.saw_br:
                        cur_cell.double_br = True
                    else:
                        cur_cell.saw_br = True
                elif tag in _CELL_DRAWS:
                    cur_cell.saw_br = False
            if tag in FIGURE_TAGS:
                last_closed.pop(cell_stack[-1].id if cell_stack else None, None)
            m = "s" if is_struck(el) else MARKUP.get(tag)
            markup.append(markup[-1] | {m} if m else markup[-1])
            if tag in markmap.INERT:
                inert += 1
            if tag in markmap.CODE_TAGS:
                code_depth += 1
            fmt_stack.append(
                markmap.push_element_marks(fmt_stack[-1], tag, el.attrib.get("style") or "", bool(inert))
            )
            cur_fmt = fmt_stack[-1]
            is_inert = bool(inert)
            is_code = bool(code_depth)
            if tag == "table":
                owner_id = cell_stack[-1].id if cell_stack else None
                tables += 1
                if (prev_idx := last_closed.pop(owner_id, None)) is not None:
                    b.doc.tables[prev_idx] = dataclasses.replace(b.doc.tables[prev_idx], next_table_id=tables)
                tbl_idx = len(b.doc.tables)
                b.doc.tables.append(TableInfo(tables, figure_depth > 0, cell_now[-1], ()))
                cell_stack.append(_OpenTable(tables, tbl_idx))
                b.begin("text", None)
            elif tag == "tr":
                if cell_stack:
                    cell_stack[-1].placer.start_row()
                b.begin("text", None)
            elif tag in ("td", "th"):
                if cell_stack:
                    st = cell_stack[-1]
                    if st.placer.row < 0:
                        st.placer.start_row()
                    raw_rs = el.attrib.get("rowspan")
                    to_end = isinstance(raw_rs, str) and raw_rs.strip() == "0"
                    rs = 1 if to_end else span(raw_rs)
                    cs = span(el.attrib.get("colspan"))
                    row_idx, col_start = st.placer.place_cell(rs, cs, to_end=to_end)
                    cell_now.append((st.id, row_idx, col_start))
                    b.begin("cell", cell_now[-1])
                    if cs > 1 and "row_windows" in rules:
                        # B: a spanning cell is ONE cell: the seam after it is one blank
                        # (`cell_build.breaks.seams`)
                        markup[-1] = markup[-1] | {f"colspan{cs}"}
                    c_slot = len(st.cells)
                    st.cells.append(None)
                    if to_end:
                        st.to_end_slots.append(c_slot)
                    open_cells.append(
                        _OpenCell(
                            table=st.id,
                            row=row_idx,
                            col=col_start,
                            header=tag == "th" or st.thead_depth > 0,
                            rowspan=rs,
                            colspan=cs,
                            first=len(b.doc.tokens),
                            in_figure=figure_depth > 0,
                            cells_list=st.cells,
                            slot=c_slot,
                            scope=el.attrib.get("scope", "").strip(),
                            element=el,
                        )
                    )
                else:
                    b.begin("text", cell_now[-1])
            elif tag == "br":
                b.line_break()
            elif tag == "wbr":
                pass
            elif tag in ("ol", "ul"):
                raw_start = el.attrib.get("start", "").strip()
                start_val = (
                    (int(raw_start) if raw_start.lstrip("-").isdecimal() else 1) if tag == "ol" else None
                )
                lists.append(
                    [
                        tag == "ol",
                        start_val if start_val is not None else 1,
                        el.attrib.get("type", "1"),
                        start_val,
                    ]
                )
                b.begin("text", cell_now[-1])
                slot = len(b.doc.lists)
                first = len(b.doc.tokens)
                b.doc.lists.append(HtmlList(tag, start_val, first, first))
                open_lists.append((tag, start_val, first, slot))
            elif tag == "li":
                b.begin("li", cell_now[-1])
                kind = ("ol" if lists[-1][0] else "ul") if lists else "ul"
                start_val = lists[-1][3] if lists else None
                slot = len(b.doc.list_items)
                first = len(b.doc.tokens)
                b.doc.list_items.append(ListItem(kind, start_val, first, first))
                open_items.append((kind, start_val, first, slot))
                if lists and lists[-1][0]:
                    if (value := el.attrib.get("value", "").strip()).lstrip("-").isdecimal():
                        lists[-1][1] = int(value)
                    # Note: law `ol_enumerators`: the number a browser draws is printed text, read as a
                    # footnote mark is: a gold that writes it must find it, a gold that does not is free of it
                    b.text(
                        f"{_enumerator(lists[-1][1], lists[-1][2])}. ",
                        markup[-1] | {"enumerator"},
                        fmt=cur_fmt,
                        in_code=is_code,
                        inert=is_inert,
                    )
                    lists[-1][1] += 1
            elif tag in BLOCK_TAGS or tag in ("figcaption",):
                b.begin(KIND.get(tag, "text"), cell_now[-1])
                if tag == "pre":
                    pre += 1
                elif tag == "figure":
                    figure_depth += 1
                elif tag == "thead" and cell_stack:
                    cell_stack[-1].thead_depth += 1
                elif (lvl := _HEADING_LEVEL.get(tag)) is not None:
                    slot = len(b.doc.headings)
                    first = len(b.doc.tokens)
                    b.doc.headings.append(Heading(lvl, first, first))
                    open_headings.append((lvl, first, slot))
            elif tag == "img":
                if "alt_text_out" not in rules and (alt := el.attrib.get("alt")):
                    # the alt text is read as page text is: a letter drawn with a strike overlay is struck
                    # optional (`strike_free` drops it, the overlays are no text)
                    text = f" {alt} "
                    drawn = not text.isascii() and STRIKE_OVERLAY.search(text)
                    pieces = STRUCK.split(text) if drawn else [text]
                    for n, piece in enumerate(pieces):
                        struck = bool(n % 2)
                        if strike_free and (struck or "s" in markup[-1]):
                            continue
                        plain, fc = markmap.char_marks(piece, cur_fmt, is_inert, strip_overlays=True)
                        b.text(
                            plain,
                            markup[-1] | {"s"} if struck else markup[-1],
                            fmt=cur_fmt,
                            fmt_chars=fc,
                            in_code=is_code,
                            inert=is_inert,
                        )
                else:
                    b.text(" ", markup[-1], fmt=cur_fmt, in_code=is_code, inert=is_inert)
            elif tag == "input":
                typ = el.attrib.get("type", "").strip().lower()
                if typ in ("checkbox", "radio"):
                    b.text(
                        f" {'☒' if 'checked' in el.attrib else '☐'} ",
                        markup[-1],
                        fmt=cur_fmt,
                        in_code=is_code,
                        inert=is_inert,
                    )
                elif (v := el.attrib.get("value")) is not None and typ not in ("hidden",):
                    b.text(f" {v} ", markup[-1], fmt=cur_fmt, in_code=is_code, inert=is_inert)
            elif tag in ("checked", "unchecked"):
                b.text(
                    f" {'☒' if tag == 'checked' else '☐'} ",
                    markup[-1],
                    fmt=cur_fmt,
                    in_code=is_code,
                    inert=is_inert,
                )
            elif tag == "math" and id(el) in bare:
                enclosing_fmt = fmt_stack[-2]
                enclosing_inert = inert > 1
                b.text(
                    f"${maths[id(el)]}$",
                    markup[-1],
                    fmt=enclosing_fmt,
                    in_code=is_code,
                    inert=enclosing_inert,
                )
            elif tag == "math":
                enclosing_fmt = fmt_stack[-2]
                enclosing_inert = inert > 1
                raw_math = text_maths.get(id(el)) if text_maths is not None else None
                b.math(
                    maths[id(el)],
                    el.attrib.get("display") == "block",
                    markup[-1],
                    fmt=enclosing_fmt,
                    raw_text=raw_math,
                    inert=enclosing_inert,
                )
            if tag != "input" and (box := aria_box(el)):
                b.text(f" {box} ", markup[-1], fmt=cur_fmt, in_code=is_code, inert=is_inert)
            continue
        # end
        markup.pop()
        fmt_stack.pop()
        if tag in markmap.INERT:
            inert -= 1
        if tag in markmap.CODE_TAGS:
            code_depth -= 1
        if tag in ("td", "th"):
            if cell_stack:
                cell_now.pop() if len(cell_now) > 1 else None
            b.begin("text", cell_now[-1])
            if cell_stack and open_cells:
                c = open_cells.pop()
                first, last = _trim_span(b.doc.tokens, c.first, len(b.doc.tokens))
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
        elif tag == "table":
            b.begin("text", cell_now[-1])
            if cell_stack:
                st = cell_stack.pop()
                _finish_table(b, st)
                last_closed[cell_stack[-1].id if cell_stack else None] = st.doc_idx
        elif tag in ("ol", "ul"):
            if lists:
                lists.pop()
            b.begin("text", cell_now[-1])
            if open_lists:
                kind, start_val, first, slot = open_lists.pop()
                first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
                b.doc.lists[slot] = HtmlList(kind, start_val, first, last)
        elif tag in BLOCK_TAGS or tag in ("figcaption", "li", "tr"):
            if tag == "pre" and pre:
                pre -= 1
            elif tag == "figure" and figure_depth:
                figure_depth -= 1
            elif tag == "thead" and cell_stack and cell_stack[-1].thead_depth:
                cell_stack[-1].thead_depth -= 1
            b.begin("text", cell_now[-1])
            if tag == "li" and open_items:
                kind, start_val, first, slot = open_items.pop()
                first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
                b.doc.list_items[slot] = ListItem(kind, start_val, first, last)
            elif tag in _HEADING_LEVEL and open_headings:
                lvl, first, slot = open_headings.pop()
                first, last = _trim_span(b.doc.tokens, first, len(b.doc.tokens))
                b.doc.headings[slot] = Heading(lvl, first, last)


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


def _collect_hidden_tables(
    root, b: Builder, tables: int, figure_depth: int, parent_cell: tuple[int, int, int] | None
) -> int:
    """Record hidden `<table>` elements under `root` in `b.doc.tables` without emitting tokens."""
    tok_pos = len(b.doc.tokens)
    cell_stack: list[_OpenTable] = []
    open_cells: list[_OpenCell] = []
    cell_now: list = [parent_cell]
    stack: list = [("start", root)]
    while stack:
        ev, el = stack.pop()
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if ev == "start":
            if open_cells:
                if tag in FIGURE_TAGS:
                    for oc in open_cells:
                        oc.has_figure = True
                if tag in SCRIPT_OR_BLOCK_TAGS:
                    for oc in open_cells:
                        oc.has_markup = True
            if tag == "figure":
                figure_depth += 1
            elif tag == "thead" and cell_stack:
                cell_stack[-1].thead_depth += 1
            elif tag == "table":
                tables += 1
                tbl_idx = len(b.doc.tables)
                b.doc.tables.append(TableInfo(tables, figure_depth > 0, cell_now[-1], (), hidden=True))
                cell_stack.append(_OpenTable(tables, tbl_idx))
            elif tag == "tr" and cell_stack:
                cell_stack[-1].placer.start_row()
            elif tag in ("td", "th") and cell_stack:
                st = cell_stack[-1]
                if st.placer.row < 0:
                    st.placer.start_row()
                raw_rs = el.attrib.get("rowspan")
                to_end = isinstance(raw_rs, str) and raw_rs.strip() == "0"
                rs = 1 if to_end else span(raw_rs)
                cs = span(el.attrib.get("colspan"))
                row_idx, col_start = st.placer.place_cell(rs, cs, to_end=to_end)
                cell_now.append((st.id, row_idx, col_start))
                c_slot = len(st.cells)
                st.cells.append(None)
                if to_end:
                    st.to_end_slots.append(c_slot)
                open_cells.append(
                    _OpenCell(
                        table=st.id,
                        row=row_idx,
                        col=col_start,
                        header=tag == "th" or st.thead_depth > 0,
                        rowspan=rs,
                        colspan=cs,
                        first=tok_pos,
                        in_figure=figure_depth > 0,
                        cells_list=st.cells,
                        slot=c_slot,
                        scope=el.attrib.get("scope", "").strip(),
                        element=el,
                    )
                )
            stack.append(("end", el))
            for child in reversed(list(el)):
                stack.append(("start", child))
        else:
            if tag in ("td", "th") and cell_stack and open_cells:
                if len(cell_now) > 1:
                    cell_now.pop()
                c = open_cells.pop()
                c.cells_list[c.slot] = TableCell(
                    c.table,
                    c.row,
                    c.col,
                    c.header,
                    c.rowspan,
                    c.colspan,
                    tok_pos,
                    tok_pos,
                    tuple(c.block_tags),
                    c.double_br,
                    c.in_figure,
                    c.has_figure,
                    c.has_markup,
                    c.scope,
                    c.element,
                )
            elif tag == "table" and cell_stack:
                _finish_table(b, cell_stack.pop())
            elif tag == "figure" and figure_depth:
                figure_depth -= 1
            elif tag == "thead" and cell_stack and cell_stack[-1].thead_depth:
                cell_stack[-1].thead_depth -= 1
    return tables


def _enumerator(n: int, kind: str) -> str:
    """The number a browser draws for item `n` of an `<ol type=kind>`: `1`, `a`, `A`, `i`, `I`."""
    if kind in ("a", "A") and n > 0:
        out = ""
        while n:
            n, r = divmod(n - 1, 26)
            out = chr(ord(kind) + r) + out
        return out
    if kind in ("i", "I") and 0 < n < 4000:
        out = ""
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
                out += sym
                n -= v
        return out.upper() if kind == "I" else out
    return str(n)


def _trim_span(tokens, first: int, last: int) -> tuple[int, int]:
    """Drops a leading inter-block `Break` from a recorded `[first, last)` token span."""
    if first < last and tokens[first].cls == BREAK:
        return first + 1, last
    return first, last
