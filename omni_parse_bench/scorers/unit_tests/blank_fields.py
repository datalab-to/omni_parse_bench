"""Blank form fields: `seq(label at Words, empty | printed, next stop or END of page)` with universal
quantification over every copy of the label on the shared token stream."""

import bisect

from omni_parse_bench import page, tables
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import BlankField, Mark
from omni_parse_bench.reading.reader import Token
from omni_parse_bench.tables import reads as tablereads


def _fields(out: list[Token], v: page.Reading, optional: frozenset[int]):
    """`field(label_window)`: the `(first, last)` token range of a label's field, or None for a label outside
    every table (its field runs to its stop or the end of the page). In a table it is the rest of the label's
    own cell, then, when that holds nothing, the whole cell to its right, or the cell below when the label
    sits in a header row."""

    first: dict[tuple[int, int, int], int] = {}
    last: dict[tuple[int, int, int], int] = {}
    for i, tok in enumerate(out):
        if tok.cell is not None:
            first.setdefault(tok.cell, i)
            last[tok.cell] = i
    if not last:
        return lambda w: None
    doc_tables = v.tables()
    cells = {(c.table, c.row, c.col): c for table in doc_tables for c in table.cells}
    table_by_id = {
        ti.id: tb for ti, tb in zip((ti for ti in doc_tables if ti.cells), tables.of(v), strict=True)
    }

    def field(w) -> tuple[int, int] | None:
        cell = out[w.last].cell
        if cell is None:
            return None
        rest = (w.last + 1, last[cell])
        if not ops.tokens_empty(out[rest[0] : rest[1] + 1], optional, rest[0]):
            return rest
        info = cells.get(cell)
        t, r, c = cell
        tb = table_by_id.get(t)
        is_head = tb is not None and r < len(tb.grid) and tablereads.is_head_row(tb, r)
        target = (t, r + 1, c) if is_head else (t, r, c + (info.colspan if info else 1))
        return (first[target], last[target]) if target in first else rest

    return field


def blank_after(t: BlankField, v: page.Reading) -> Mark:
    """Every copy of `t.content` at Words is followed by an empty (or once-printed) gap up to the next stop
    or the end of the page."""
    label = t.content.text
    # labels and stops are found with the struck text left out (`struck_gone`): a struck copy is neither a
    # label nor a stop, and no window of either may use a struck letter
    out = v.tokens()
    label_gold = ops.tokens_of_gold_base(label)
    label_wins = ops.match(label_gold, out, "folded", 0)
    if not label_wins:
        code = ops.explain_words(label_gold, out, 0)
        return False, f"[{code}] {label[:60]!r} not found within 0 edits at Words"

    stop_wins: list = [page.with_item_number(out, w) for w in label_wins]
    stop_texts: list[str] = [label] * len(stop_wins)
    for stop in t.stops:
        stop_gold = ops.tokens_of_gold_base(stop.text)
        found = ops.match(stop_gold, out, "folded", 0)
        matched = [page.with_item_number(out, w) for w in found]
        stop_wins.extend(matched)
        stop_texts.extend([stop.text] * len(matched))
    stop_wins.append(ops.page_end(out))
    stop_texts.append("")

    optional = ops.optional_tokens(out)
    field = _fields(out, v, optional)
    stops = sorted(w.first for w in stop_wins)

    def region(left, right):
        """`right` clipped to the label's field: the nearest stop inside it, else its end."""
        span = field(left)
        if span is None:
            return left, right
        start, end = span
        pos = bisect.bisect_left(stops, start)
        edge = stops[pos] if pos < len(stops) and stops[pos] <= end else end + 1
        # the gap runs from just before the field's first token to the stop or the field's end
        return left._replace(last=start - 1), right._replace(first=edge, last=edge)

    if t.printed is not None:
        printed_gold = ops.tokens_of_gold(t.printed.text)
        printed_point = "cased" if t.printed.exact_case else "folded"  # its case folds at Words only

        def gap(left, right):
            return ops.printed_gap(out, *region(left, right), printed_gold, printed_point)
    else:

        def gap(left, right):
            return ops.empty_gap(out, *region(left, right))

    if ops.seq(
        [label_wins, stop_wins],
        [gap],
        every=True,
        anchor_texts=[[label] * len(label_wins), stop_texts],
    ):
        return True, ""
    return False, f"[blank_after] field after {label[:50]!r} is not blank"
