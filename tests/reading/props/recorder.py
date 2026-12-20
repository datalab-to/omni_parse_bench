"""Read a page and record what the HTML layer hands the token layer.

`traverse` (htmlwalk) walks the tree and calls `Builder.begin`, `Builder.text` and `Builder.line_break`; the
Builder makes the tokens. `record(source)` runs the public `read` with those three wrapped, so the calls come
back as `Event`s in order beside the document: the seam between the unproved step (the walk) and the proved
one (the token rules, tested on their own).
"""

from __future__ import annotations

import contextlib
from typing import NamedTuple

from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import builder


class Event(NamedTuple):
    kind: str  # "begin" | "text" | "br" | "image"
    text: str = ""
    block: str = ""  # begin: the block kind
    cell: tuple | None = None  # begin: the cell the block sits in
    markup: frozenset = frozenset()  # text: the tag marks


@contextlib.contextmanager
def recording(events: list[Event]):
    begin, text, line_break = builder.Builder.begin, builder.Builder.text, builder.Builder.line_break
    image = builder.Builder.image

    def b(self, kind, cell):
        events.append(Event("begin", block=kind, cell=cell))
        return begin(self, kind, cell)

    def t(self, s, markup, *a, **k):
        events.append(Event("text", text=s, markup=frozenset(markup), cell=self._block_cell))
        return text(self, s, markup, *a, **k)

    def br(self):
        events.append(Event("br"))
        return line_break(self)

    def im(self, markup, *a, **k):  # an image draws one blank (laws: an image is a hard edge, D2)
        events.append(Event("image", markup=frozenset(markup), cell=self._block_cell))
        return image(self, markup, *a, **k)

    builder.Builder.begin, builder.Builder.text, builder.Builder.line_break = b, t, br
    builder.Builder.image = im
    try:
        yield
    finally:
        builder.Builder.begin, builder.Builder.text, builder.Builder.line_break = begin, text, line_break
        builder.Builder.image = image


def record(source: str, **kw):
    events: list[Event] = []
    with recording(events):
        doc = reader.read(source, **kw)
    return doc, events
