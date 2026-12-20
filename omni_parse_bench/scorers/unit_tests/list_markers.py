"""Structure tests of the format family: a numbered list keeps its numbers."""

from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.reading import classes
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


class ListMarkers(NamedTuple):
    items: tuple[str, ...]  # the texts of the list's items, without their markers, in reading order


def _numbered_line(line, prefix: str) -> bool:
    """Whether a line's marker is numbered: an `<ol>` item or a run of written markers."""
    return line.kind == "ol" or (bool(prefix) and page.is_marker_run(prefix))


def list_markers(t: ListMarkers, v) -> Mark:
    """Each item is found as a line, in order, and is numbered: the line is an `<li>` of an `<ol>`, or the
    text before the item's own text is a run of written markers (`page.is_marker_run`), of any length. An
    item in a `<ul>` or after a bullet or no marker fails. A marker's value is not read. See
    docs/scoring/list_markers.md."""
    if not t.items:
        return True, ""
    lines = page.item_lines(v)
    readings = [page.line_reading(v, line) for line in lines]
    layers: list[list] = []
    unnumbered: list[tuple[int, str, str | None] | None] = []
    for item in t.items:
        wins: list = []
        bad: tuple[int, str, str | None] | None = None
        for k, line in enumerate(lines):
            hit = ops.opens_with(readings[k], item, page.opens_item_text, drawn=line.kind is not None)
            if hit is None:
                continue
            prefix = classes.trim_blanks(hit)
            if _numbered_line(line, prefix):
                wins.append(ops.Window(line.first, line.last, 0, 0, 0))
            elif bad is None:
                bad = (k, prefix, line.kind)
        layers.append(wins)
        unnumbered.append(bad)
    if ops.seq(layers, [None] * (len(layers) - 1)):
        return True, ""
    after = -1
    for n, (item, wins, bad) in enumerate(zip(t.items, layers, unnumbered, strict=True), 1):
        nxt = next((w.last for w in wins if w.first > after), None)
        if nxt is None:
            if bad is not None and (after < 0 or lines[bad[0]].first > after):
                _, prefix, kind = bad
                how = "a bullet list item" if kind == "ul" else f"marked {prefix!r}" if prefix else "unmarked"
                return False, f"item {n} {item[:40]!r} is {how}, not numbered"
            return False, f"item {n} {item[:40]!r} is not on a line after the previous item's"
        after = nxt
