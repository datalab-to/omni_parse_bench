"""The reader's builder: takes the pieces of a page in reading order and emits its blocks, lines and
tokens with their offsets in the text and in the markup.
"""



from .records import (
    Document,
)
from .lineends import LineEnds
from .recemit import RecordEmitter
from .segwrite import SegmentWriter


class Builder(SegmentWriter, LineEnds, RecordEmitter):
    """Collects the text of the page as lines of (text, markup) segments, a block at a time."""

    def __init__(self) -> None:
        self.doc = Document()
        self._parts: list[str] = []  # pieces of Document.text
        self._offset = 0
        self._block_kind, self._block_cell = "text", None
        self._open: list | None = None  # current block: [kind, cell, lines]; a line is a list of segments
        self._line = 0
        self._last_block: int | None = None
        self._saw_space = False
        self._saw_break = False

    # -- building lines
    def begin(self, kind: str, cell) -> None:
        self.flush()
        self._block_kind, self._block_cell = kind, cell
