"""Blank form fields: a `present` test with `{"blank_after": true}`, whose label must be followed by nothing
but white space and placeholder characters. Text outside tables is read on the chain; a label in a table is
judged by the cells the table reader (`tables.parse`) gives."""

import bisect
import itertools
import dataclasses
import html as html_lib
import re

from omni_parse_bench.reading import fold, markdown, views
from omni_parse_bench.reading.reader import htmlquery
from omni_parse_bench.chain import policy
from omni_parse_bench import tables
from omni_parse_bench.scorers.unit_tests import format_structure, quantifiers
from omni_parse_bench.scorers.unit_tests.text_claims import Present, found
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    CHECKED_BOXES,
    ELLIPSIS,
    GROUP_MARKS,
    PLAIN_DOTS,
    UNCHECKED_GLYPHS,
)

Mark = tuple[bool, str]


_CHECKED = frozenset(CHECKED_BOXES)


def _is_blank(region: str) -> bool:
    """Whether a field's region (the printed mask already taken out) holds no value: no letter, no digit, no
    checked box. White space, a comb's drawing (`|`, empty boxes, `[ ]`) and the punctuation and symbols a
    faithful output copies from the form (`, € $ % / : - — . ( )`, a lone dash too) are not a value; a word is
    (a printed hint such as `(en euros)` needs `printed` or a stop in the gold)."""
    return not any(c.isalnum() or c in _CHECKED for c in region)


_TABLE_OPEN, _TABLE_CLOSE = "\u00a7opb-table\u00a7", "\u00a7opb-table-end\u00a7"  # marks round a table


_TABLE_MARK = re.compile(f"{_TABLE_OPEN}|{_TABLE_CLOSE}")


def _locate(s: str) -> str:
    """`fold.fold(s)` with the dotless `ı` read as `i`: the text a label is LOCATED in. `found` has
    judged case on the chain first (the dotless `ı` is the lower case of `I`), and a string cannot tell it
    from `i`."""
    return fold.fold_cached(s).replace("ı", "i")


def blank_after(t: Present, v: views.Html) -> Mark:
    """`_blank_after` on the page as it is, and, where that fails and the page has a short struck run, on the
    page without it (add-only, as `present` reads a struck run: a crossed-out entry is no value)."""
    result = _blank_after(t, v)
    from omni_parse_bench.reading.reader.htmltree import strike_free_html

    if not result[0] and (bare := strike_free_html(v.html)) is not None:
        again = _blank_after(t, views.html(bare))
        if again[0]:
            return again
    return result


def _blank_after(t: Present, v: views.Html) -> Mark:
    """Every occurrence of the label `t.content` is followed by nothing but white space and placeholder
    characters, up to the next stop or the end of the page, and has nothing before it (in its paragraph,
    line or cell, when no other stop comes first). A label in a table cell reads the rest of its cell, then
    every cell to its right up to another field's label, then, down its column, the cells below up to
    another field's label (or the table's end, and then the text after the table up to the next stop); and
    the cells to its left, back to another field's label. Passes only when plain `present` passes too. See
    docs/scoring/present-text.md, "Blank fields".

    The page is the text view without image descriptions, nothing for an element that holds nothing (as
    `page_near_empty`); a table is read by `tables.parse`, so a label in one is judged by its cells, not by
    the text that comes after it in reading order."""
    ok, why = found(t.content, v)
    if not ok:
        return False, why
    label = t.content.text
    html = _unmangled(t, v.html)
    flow, spans, loose, chunks = _flow(html)
    reasons: list[str] = []
    copies = 0
    chained = all(parsed for _, _, parsed in spans)
    if chained:  # a page with a table the cell reader cannot parse keeps the plain reading
        # the text outside a table, on the chain's region relation
        copies, reasons = _chain_blank_flat(t, html)
    else:
        for start, region, cut in _regions(t, flow):
            if any(a <= start < b and parsed for a, b, parsed in spans):
                continue  # in a table the cell reader parses: its cells judge it
            copies += 1
            if why := _in_text(label, t, region, cut):
                reasons.append(why)
        for line in re.split(r"[\u2029\n]", loose):
            hay = _locate(line)
            reasons += [why for start, _, _ in _regions(t, hay) if (why := _before(label, t, hay, start))]
    for (_, end, parsed), chunk in zip(spans, chunks, strict=True):
        for n, table in enumerate(tables.parse(chunk) if parsed else ()):
            for rc, text in table.text.items():
                # a cell is read as a paragraph is: the label is located and its region judged on the chain
                markup = _markup(text)
                found_here, why_here = _chain_blank_flat(t, f"<div>{markup}</div>")
                why_here = [w.replace("to the end of the page", "in its cell") for w in why_here]
                copies += found_here
                reasons += why_here
                if found_here and not why_here:
                    why, at_end = _value_cell(t, table, rc)
                    if why:
                        reasons.append(f"{label[:60]!r} cell's {why}")
                    elif at_end and n == 0 and (why := _after_table(t, flow, end)):
                        reasons.append(f"{label[:60]!r} {why}")
    if not copies:
        return False, f"{label[:60]!r} not found whole, at a word edge, in one paragraph or one table cell"
    if not reasons:
        return True, ""
    return False, "; ".join(reasons[:2]) + (f" (and {len(reasons) - 2} more)" if len(reasons) > 2 else "")


_PLACEHOLDER_SYMS = frozenset("_|" + ELLIPSIS + PLAIN_DOTS + UNCHECKED_GLYPHS)


def _chain_blank_flat(t: Present, html: str) -> tuple[int, list[str]]:
    """The blank-field relation on the chain for the text outside table cells (the cells keep the
    grid reading):
    each copy of the label (a copy at Words, k = 0, token edges; not one inside a longer stop) opens a region
    that runs to the next stop or the next copy of the label, or the end of the text; the region is blank when
    it holds nothing but white space and placeholder symbols, once the printed mask (if the test has one) is
    taken out once; and what comes before the label in its block is blank, or another label or stop. Returns
    the number of copies judged and why each failed."""
    from omni_parse_bench import chain

    out = chain.tokens_of_output(htmlquery.strip_empty_marks(html))
    printed_out = chain.page_reading("blank_printed_symbols", out, _printed_symbols)

    free = policy.locator_rules(policy.SCOPED)  # a locator ends at a token edge: no seam rule

    def copies(text: str) -> list:
        return _copies(out, printed_out, text)

    stops = [w for x in t.stops for w in copies(x.text)]
    every = copies(t.content.text)
    labels = [w for w in every if out[w.first].cell is None]
    # a label inside a longer stop is that stop's: some stop holds its span and is longer than it, that is,
    # holds it with an edge to spare (the furthest end among the stops that start at or before, or before,
    # its start)
    by_lo = sorted((s.lo, s.hi) for s in stops)
    starts = [lo for lo, _ in by_lo]
    reach = list(itertools.accumulate((hi for _, hi in by_lo), max))

    def inside_longer(lw) -> bool:
        k, k_before = bisect.bisect_right(starts, lw.lo), bisect.bisect_left(starts, lw.lo)
        return (k > 0 and reach[k - 1] > lw.hi) or (k_before > 0 and reach[k_before - 1] >= lw.hi)

    labels = [lw for lw in labels if not inside_longer(lw)]
    ends = sorted([s.first for s in stops] + [lw.first for lw in every])
    flat = [i for i, x in enumerate(out) if x.cell is None]
    reasons: list[str] = []
    masks: dict = {}
    printed = chain.tokens_of_gold(t.printed.text) if t.printed is not None else None
    label = t.content.text
    # what each block holds before a position, read once: its flat tokens in order, where the first
    # one with text and the first with a letter, a digit or a checked box stand, and the text's running length
    in_block: dict = {}
    for i in flat:
        in_block.setdefault(out[i].block, []).append(i)
    facts: dict = {}

    def block_facts(b):
        if b not in facts:
            idx = in_block.get(b, [])
            texts = [" " if out[i].cls in ("Space", "Break") else out[i].text for i in idx]
            first_text = next(
                (n for n, i in enumerate(idx) if not _blank_token(out[i]) and out[i].text.strip()), len(idx)
            )
            first_alnum = next((n for n, x in enumerate(texts) if not _is_blank(x)), len(idx))
            ends = list(itertools.accumulate(len(x) for x in texts))
            facts[b] = (idx, texts, first_text, first_alnum, ends)
        return facts[b]

    first_last: dict = {}  # per block, the least `last` of a stop or a label already judged (or a stop)
    for sw in stops:
        b = out[sw.first].block
        first_last[b] = min(first_last.get(b, sw.last), sw.last)
    for lw in labels:
        cut = next((e for e in ends if e > lw.last), None)
        region = out[lw.last + 1 :] if cut is None else out[lw.last + 1 : max(cut, lw.last + 1)]
        if printed:
            for w in _masks(printed, region, free, masks):
                keep = {id(x) for x in region[w.first : w.last + 1]}
                region = [x for x in region if id(x) not in keep]
        rest = "".join(x.text for x in region if not _blank_token(x)).strip()
        if rest and not _is_blank(_text_of(region)):
            where = "before the next field" if cut is not None else "to the end of the page"
            reasons.append(f"{label[:60]!r} is followed by {rest[:60]!r} {where}")
        else:
            b = out[lw.first].block
            idx, texts, first_text, first_alnum, run = block_facts(b)
            j = bisect.bisect_left(idx, lw.first)  # the block's flat tokens before the label
            # the label's own line: a `<br>` ends the line above, which never counts (the field is line-based)
            top = next((n + 1 for n in range(j - 1, -1, -1) if out[idx[n]].cls == "Break"), 0)
            on_line = (
                (j > first_text and j > first_alnum)
                if top == 0
                else (
                    any(not _blank_token(out[i]) and out[i].text.strip() for i in idx[top:j])
                    and any(not _is_blank(x) for x in texts[top:j])
                )
            )
            if (
                j > top
                and on_line
                and not (
                    run[j - 1] - (run[top - 1] if top else 0) <= 200
                    and _FIELD_NUMBER_ONLY.fullmatch("".join(texts[top:j]).strip())
                )
                and not first_last.get(b, lw.first) < lw.first
            ):
                prior = "".join(x.text for x in (out[i] for i in idx[top:j]) if not _blank_token(x)).strip()
                reasons.append(f"{label[:60]!r} has {prior[:60]!r} before it")
        b = out[lw.first].block
        first_last[b] = min(first_last.get(b, lw.last), lw.last)
    return len(labels), reasons


def _copies(out: list, printed_out: list, text: str) -> list:
    """The copies of a label or stop `text` in the page's tokens `out`: the one matcher of every locator of a
    blank field, whatever the container (a paragraph, a cell, a neighbour cell). A copy is a window at Words,
    k = 0, token edges, in the locator's reading (`policy.ANCHORED`: a gold space deleted stays free)."""
    from omni_parse_bench import chain
    from omni_parse_bench.chain import equiv

    anchored = policy.locator_rules(policy.ANCHORED)  # anchors and locators are LOCATED, not scored

    def read(_out, text, rules, _equiv):
        gold = chain.tokens_of_gold(text)
        ws = chain.windows(gold, _out, chain.WORDS, 0, rules=rules)  # one cell
        if any(x.cls == "Sym" for x in gold):
            seen = {(w.first, w.last) for w in ws}
            ws += [
                w
                for w in chain.windows(gold, printed_out, chain.WORDS, 0, rules=rules)
                if (w.first, w.last) not in seen
            ]
        return quantifiers.select(ws)

    return chain.page_reading("blank_copies", out, read, text, anchored, equiv.key())


def _begins_with_stop(t: Present, markup: str, memo: dict) -> bool:
    """Whether a cell's text begins with a stop or the label (past an optional field number): the cell is
    another field, with its own value. The stop is located as everywhere else (`_copies`), so a mark, a
    space or a final sigma the chain reads through is read through here too, as in a paragraph."""
    from omni_parse_bench import chain

    if (hit := memo.get(markup)) is not None:
        return hit
    out = chain.tokens_of_output(htmlquery.strip_empty_marks(f"<div>{markup}</div>"))
    printed_out = chain.page_reading("blank_printed_symbols", out, _printed_symbols)
    memo[markup] = False
    for x in [*t.stops, t.content]:
        for w in _copies(out, printed_out, x.text):
            before = _text_of(out[: w.first])
            if _is_blank(before) or _FIELD_NUMBER_ONLY.fullmatch(before):
                memo[markup] = True
                return True
    return False


def _masks(printed: list, region: list, rules: frozenset[str], memo: dict) -> list:
    """The first window of the printed mask in a label's region (`chain.windows` at Text, no edits). The
    windows depend on the tokens of the region and how they sit against each other, not on where the region
    is on the page: a region met again (a form that repeats its field) takes the windows of the first. `memo`
    is one test's: the mask and the rules are the test's."""
    if not region:
        return chain_windows(printed, region, rules)
    b = region[0]
    cells: dict = {}
    sig = tuple(
        (
            t.cls,
            t.text,
            t.canon,
            t.block - b.block,
            t.line - b.line,
            t.start - b.start,
            t.end - b.start,
            t.markup,
            None if t.cell is None else cells.setdefault(t.cell, len(cells)),
            t.script,
            t.soft,
            t.math,
        )
        for t in region
    )
    found = memo.get(sig)
    if found is None:
        found = memo[sig] = chain_windows(printed, region, rules)
    return found


def chain_windows(printed: list, region: list, rules: frozenset[str]) -> list:
    from omni_parse_bench import chain

    return chain.windows(printed, region, chain.TEXT, 0, rules=rules)[:1]


def _printed_symbols(tokens: list) -> list:
    """The tokens with each symbol printed on the line (`Code postal*`, a Mark flagged `inline_mark`) read as
    the symbol the gold's label and stops read: a label and its `*` are one text, whichever side writes it."""
    return [
        dataclasses.replace(x, cls="Sym", canon=x.text)
        if x.cls == "Mark" and "inline_mark" in x.markup
        else x
        for x in tokens
    ]


def _markup(text) -> str:
    """A table cell's text as html: its own markup, or the text escaped."""
    return getattr(text, "html", "") or html_lib.escape(str(text), quote=False)


def _text_of(tokens) -> str:
    """The text of a run of tokens, a space or a break as one blank."""
    return "".join(" " if x.cls in ("Space", "Break") else x.text for x in tokens)


def _blank_token(x) -> bool:
    return x.cls in ("Space", "Break") or (x.cls == "Sym" and x.text in _PLACEHOLDER_SYMS)


def _before(label: str, t: Present, hay: str, start: int, line: int = 0) -> str:
    """Why the text before the label that starts at `start` in the folded `hay` (a paragraph, a line or a
    cell) holds a value, or "" when it is blank, or when another field's label comes first (what follows
    that label is its value)."""
    prior = hay[line:start]  # a paragraph or a line of a cell is a line of its own
    if _is_blank(prior) or _FIELD_NUMBER_ONLY.fullmatch(prior):
        return ""
    for x in [*t.stops, t.content]:  # an earlier copy of the label is judged by its own region
        if (f := _locate(x.text)) and any(line < b <= start for _, b in copy_spans(f, hay, False)):
            return ""
    return f"{label[:60]!r} has {prior.strip()[:60]!r} before it"


def _after_table(t: Present, flow: str, end: int) -> str:
    """Why the text after a label's table, up to the next stop, holds a value (a value written past the
    table), or "" when it is blank."""
    stops = sorted(
        a for x in [*t.stops, t.content] if (f := _locate(x.text)) for a, _ in copy_spans(f, flow, False)
    )
    cut = next((a for a in stops if a >= end), None)
    if not (rest := _rest(t, _TABLE_MARK.sub("", flow[end:cut]))):
        return ""
    return (
        f"is followed by {rest[:60]!r} after its table, "
        f"{'before the next field' if cut is not None else 'to the end of the page'}"
    )


def _in_text(label: str, t: Present, region: str, cut: bool) -> str:
    """Why the text region after a label holds a value, or "" when it is blank."""
    if not (rest := _rest(t, _TABLE_MARK.sub("", region))):
        return ""
    return (
        f"{label[:60]!r} is followed by {rest[:60]!r} "
        f"{'before the next field' if cut else 'to the end of the page'}"
    )


def _flow(html: str) -> tuple[str, list[tuple[int, int, bool]], str, list[str]]:
    """The folded text view of a page for `blank_after`, with a mark round each outermost table, and the
    stretches the tables take in it, each with whether the cell reader parses it (`tables.parse`): one it
    cannot parse (`<td>` outside a `<tr>`) is read as text. Also the text view (not folded) of the page
    without the tables the cell reader parses, and the html of each outermost table."""
    marked, loose, chunks, wholes = htmlquery.mark_outer_tables(
        html, _TABLE_OPEN, _TABLE_CLOSE, lambda chunk: bool(tables.parse(chunk))
    )
    flow = _locate(views.text(htmlquery.strip_empty_marks(marked), alt=False))
    opens = [m.start() for m in re.finditer(re.escape(_TABLE_OPEN), flow)]
    closes = [m.end() for m in re.finditer(re.escape(_TABLE_CLOSE), flow)]
    closes += [len(flow)] * (len(opens) - len(closes))
    return (
        flow,
        [(a, b, ok) for (a, b), ok in zip(zip(opens, closes, strict=True), wholes, strict=True)],
        views.text(htmlquery.strip_empty_marks(loose), alt=False),
        chunks,
    )


def _edge(want: str, hay: str, i: int, j: int) -> bool:
    """Whether `hay[i:j]`, a copy of the folded `want`, starts and ends at a word edge and is not cut out of
    a longer number."""
    return not (
        (_WORD_CHAR.match(want[0]) and i and _WORD_CHAR.match(hay[i - 1]))
        or (_WORD_CHAR.match(want[-1]) and _WORD_CHAR.match(hay[j : j + 1]))
        or _glued(hay, i, j)
    )


def copy_spans(want: str, hay: str, squeezed: bool) -> list[tuple[int, int]]:
    """The copies of the folded `want` in the folded `hay` at a word edge, as spans of `hay`, or of its
    squeezed text (no spaces) when `squeezed`."""
    kept = [k for k, c in enumerate(hay) if c != " "] if squeezed else None
    w, h = (want.replace(" ", ""), hay.replace(" ", "")) if squeezed else (want, hay)
    out = []
    for m in re.finditer(f"(?={re.escape(w)})", h):
        i, j = m.start(), m.start() + len(w)
        if _edge(want, hay, *_squeezed_span(i, j, kept)):
            out.append((i, j))
    return out


def _regions(t: Present, hay: str) -> list[tuple[int, str, bool]]:
    """Each occurrence of the label in the folded `hay`: where it starts (in `hay`), the text after it up to
    the next stop or the end (in `hay`, or squeezed when the label is found only with its spaces removed),
    and whether a stop ended it. A copy inside a longer stop (`Name:` in `Last Name:`) is that stop."""
    label = _locate(t.content.text)
    squeezed = not (spans := copy_spans(label, hay, False))
    if squeezed:
        spans = copy_spans(label, hay, True)
    kept = [k for k, c in enumerate(hay) if c != " "] if squeezed else None
    w = hay.replace(" ", "") if squeezed else hay
    stops = sorted(s for x in t.stops if (f := _locate(x.text)) for s in copy_spans(f, hay, squeezed))
    ends = sorted([a for a, _ in stops] + [i for i, _ in spans])  # the next copy of the label ends one too
    out = []
    for i, j in spans:
        if any(a <= i and j <= b and b - a > j - i for a, b in stops):
            continue
        cut = next((a for a in ends if a >= j), None)
        out.append((_squeezed_span(i, j, kept)[0], w[j:cut], cut is not None))
    return out


def _unmangled(t: Present, html: str) -> str:
    """The html with the printed placeholder that markdown lost to bold (`__/__/____` comes out as
    `<strong>/</strong>/____`, text `//`) written as printed, wherever the converter's own html for it stands,
    so that it is the mask there only: `//` written in html, or beside another label, stays a value."""
    if t.printed is None or "_" not in t.printed.text:
        return html
    inner = htmlquery.unwrap_single_p(markdown.to_html(t.printed.text))
    return html if inner == t.printed.text else html.replace(inner, html_lib.escape(t.printed.text))


def _rest(t: Present, region: str) -> str:
    """What a field's region shows besides one copy of its printed placeholder and the characters a blank
    shows; "" when it is blank."""
    if t.printed is not None:
        printed = _locate(t.printed.text)
        for mask in (printed, printed.replace(" ", "")):
            if mask.strip() and mask in region:
                region = region.replace(mask, "", 1)
                break
    return "" if _is_blank(region) else region.strip()


# A field number (law `field_number`): one to three digits with an optional letter, an optional point or a
# colon (`9B.`, `12`, `8:`), a written list marker (`8)`, `(8)`, `8a)`, `[8]`, `a)`, `iv.`, `A.`), a letter
# and digits (`a2`, `B7`), or a dotted number (`1.1`). A value (`12/03/1985`, `Smith`, `No. 8`) is none.
_NUMBER = (
    rf"(?:{format_structure.MARKER.pattern}|\(?\d{{1,3}}[a-z]\)|\d{{1,3}}[a-z]?[.:]?|[a-z]\d{{1,3}}"
    rf"|\d{{1,3}}(?:\.\d{{1,3}})+\.?)"
)
_FIELD_NUMBER_ONLY = re.compile(rf"\s*{_NUMBER}\s*", re.I)  # a field's number alone before its label


def _value_cell(t: Present, table: tables.Table, rc: tables.Cell) -> tuple[str, bool]:
    """Why a cell beside the label cell `rc` holds a value ("" when none does), and whether nothing in the
    table comes after the label (no other field's label below it), so that its region goes on past the table.

    Read, besides the rest of the label's own cell: every cell to its right, up to another field's label
    (its whole text is a stop); then, in a table of several columns, the cells below it in its columns, up
    to another field's label (a header-row layout, a label in the last column, a blank cell to the right);
    and the cells to its left, back to another field's label (the value of that field, not this one's). An
    image is a value. Neighbors are read raw (no stand-in)."""
    begun: dict = {}

    def is_label(x: tables.Cell) -> bool:
        """Whether the cell's text is a field's label, or begins with one (after a field number): the cell is
        another field, with its own value."""
        return _begins_with_stop(t, _markup(table.text[x]), begun)

    def value(x: tables.Cell | None) -> str:
        """What the cell shows: "" for a blank one or a field's label."""
        if x is None or is_label(x):
            return ""
        return _rest(t, _locate(table.text[x])) or ("an image" if x in table.figures else "")

    rows, cols = table.covers[rc]
    width = len(table.grid[0])
    value_cols: set[int] = set(cols)  # the columns the value may be written in, below
    for r in rows:  # to the right, up to a field's label
        for c in range(max(cols) + 1, width):
            if (x := table.grid[r][c]) is None:
                continue
            if is_label(x):
                break
            if v := value(x):
                return f"value cell (right) holds {v[:60]!r}", False
            value_cols.add(c)
    for r in range(max(rows) + 1, len(table.grid)):  # below, down to a field's label in the label's columns
        if any(x is not None and is_label(x) for x in (table.grid[r][c] for c in cols)):
            return "", False
        if width > 1 and (
            held := [
                v for x in dict.fromkeys(table.grid[r][c] for c in sorted(value_cols)) if (v := value(x))
            ]
        ):
            return f"value cell (below) holds {held[0][:60]!r}", False
    # a label that ends its row, in a table of several columns, has its blank in that row: the text after
    # the table is not its value
    ends_row = width > 1 and all(table.grid[r][c] is None for r in rows for c in range(max(cols) + 1, width))
    return "", not ends_row


_WORD_CHAR = re.compile(r"[^\W_]")


def _glued(hay: str, i: int, j: int) -> bool:
    """Whether the span hay[i:j] is cut out of a longer number: a leading digit glued to a digit, a sign or
    a separator after a digit, a trailing digit glued to a digit or to a separator before one. A hyphen
    after a letter or digit is a hyphen, not a sign."""
    return j > i and (_cut_before(hay, i) or _cut_after(hay, j))


def _cut_before(hay: str, i: int) -> bool:
    """`_glued`'s leading edge, for a match starting at i."""
    before = hay[i - 1 : i]
    return (
        hay[i].isdigit()
        and bool(before)
        and (
            before.isdigit()
            or (before in GROUP_MARKS and hay[i - 2 : i - 1].isdigit())
            or (before in ARITHMETIC_SIGNS and not hay[i - 2 : i - 1].isalnum())
        )
    )


def _cut_after(hay: str, j: int) -> bool:
    """`_glued`'s trailing edge, for a match ending before j."""
    after = hay[j : j + 1]
    return (
        hay[j - 1].isdigit()
        and bool(after)
        and (after.isdigit() or (after in GROUP_MARKS and hay[j + 1 : j + 2].isdigit()))
    )


def _squeezed_span(i: int, j: int, kept: list[int] | None) -> tuple[int, int]:
    """Span [i, j) of the squeezed text as a span of the folded text; `kept`: its non-space indices."""
    return (i, j) if kept is None else (kept[i], kept[j - 1] + 1)
