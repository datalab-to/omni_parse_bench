"""The markers the reader's one parse leaves in a line: the tags of a segment no page can write, and the scan
alphabet, characters of the scanned line that no text can be."""

from bisect import bisect_left, bisect_right
from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import (
    READER_SCAN_FLAGS,
    READER_SCRIPT_TAGS,
    EDGE_SEARCH_HI,
    EDGE_SEARCH_LO,
    is_blank as classes_is_blank,
    is_unassigned,
)


class _Tag:
    """A marker in the markup of a segment that no page can write: markup names are strings, a tag is not."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<{self.name}>"


SOFT_TAG = _Tag("soft break")
MATH_SEG_TAG = _Tag("math span")
MATH_FOLD_TAG = _Tag("folded math span")
MATH_BREAK_TAG = _Tag("math row break")
RUN_PIECE_TAG = _Tag("further run of a math span")
SCRIPT_TAGS = READER_SCRIPT_TAGS

# `EDGE` marks script boundaries in `u` so scans do not cross them; `positions` distinguishes
# true script edges from literal `EDGE` characters in the page.


_FLAGS = READER_SCAN_FLAGS


class Scan(str):
    """The line a scan reads: its text, and beside it its typed positions. `opens` and `closes` are the
    positions of the edges of the raised and lowered runs (an edge holds `EDGE`; a run's content lies between
    its open and its close, runs never nest). `soft` holds the positions of the blanks that are a source line
    break inside a text node (not a `<br>`): each reads as a blank. A slice of a `Scan` is a `Scan`."""

    soft: frozenset[int] = frozenset()
    opens: frozenset[int] = frozenset()
    closes: frozenset[int] = frozenset()

    def __new__(
        cls,
        text: str,
        soft: frozenset[int] = frozenset(),
        opens: frozenset[int] = frozenset(),
        closes: frozenset[int] = frozenset(),
    ) -> "Scan":
        line = super().__new__(cls, text)
        line.soft, line.opens, line.closes = soft, opens, closes
        line._order = {}
        return line

    def sorted_flags(self, name: str) -> list[int]:
        """The positions of `soft`, `opens` or `closes`, in order (kept: a scan asks again and again)."""
        if name not in self._order:
            flags = self.soft if name == "soft" else (self.opens if name == "opens" else self.closes)
            self._order[name] = sorted(flags)
        return self._order[name]

    def __getitem__(self, key):
        if type(key) is not slice or key.step not in (None, 1):
            return str.__getitem__(self, key)
        if not (self.soft or self.opens or self.closes):
            return str.__getitem__(self, key)
        item = str.__getitem__(self, key)
        lo = key.indices(len(self))[0]
        hi = lo + len(item)
        return Scan(item, *(frozenset(k - lo for k in self._within(n, lo, hi)) for n in _FLAGS))

    def _within(self, name: str, lo: int, hi: int) -> list[int]:
        order = self.sorted_flags(name)
        return order[bisect_left(order, lo) : bisect_left(order, hi)]


def concat(*parts: str) -> "Scan":
    """The scanned lines `parts` one after another, each keeping its flagged positions."""
    at = 0
    soft: set[int] = set()
    opens: set[int] = set()
    closes: set[int] = set()
    for part in parts:
        if isinstance(part, Scan):
            soft |= {at + k for k in part.soft}
            opens |= {at + k for k in part.opens}
            closes |= {at + k for k in part.closes}
        at += len(part)
    return Scan("".join(parts), frozenset(soft), frozenset(opens), frozenset(closes))


def rstrip(u: str) -> str:
    """`u` without its trailing white space, its flagged positions kept."""
    return u[: len(u.rstrip())]


def soft_at(u: str, k: int) -> bool:
    """Whether the blank at `k` of the scanned line `u` is a source line break (a plain string has none)."""
    return isinstance(u, Scan) and k in u.soft


def is_open(u: str, k: int) -> bool:
    """Whether position `k` of the scanned line `u` is the edge that opens a raised or lowered run."""
    return isinstance(u, Scan) and k in u.opens


def is_close(u: str, k: int) -> bool:
    """Whether position `k` of the scanned line `u` is the edge that closes a raised or lowered run."""
    return isinstance(u, Scan) and k in u.closes


def is_edge(u: str, k: int) -> bool:
    """Whether position `k` of the scanned line `u` is an edge of a run."""
    return is_open(u, k) or is_close(u, k)


def close_of(u: str, k: int) -> int:
    """The position of the edge that closes the run opened at `k`, or -1 when there is none."""
    order = u.sorted_flags("closes") if isinstance(u, Scan) else ()
    at = bisect_right(order, k)
    return order[at] if at < len(order) else -1


def plain(u: str) -> str:
    """The text of the scanned line `u` without its run edges."""
    if not isinstance(u, Scan):
        return str(u)
    edges = u.opens | u.closes
    return "".join(c for k, c in enumerate(u) if k not in edges) if edges else str(u)


def is_blank(c: str) -> bool:
    """Whether `c` is a blank of the scan: white space (`classes.is_blank`; a source line break is one).
    The one definition of a blank for the reader; a run of blanks is read as one."""
    return classes_is_blank(c)


def unassigned(taken, count: int) -> list[str]:
    """`count` unassigned code points (Unicode category Cn) that `taken` does not use."""
    seen = set(taken)
    out: list[str] = []
    for cp in range(EDGE_SEARCH_LO, EDGE_SEARCH_HI):
        ch = ucd.char(cp)
        if ch not in seen and is_unassigned(ch):
            out.append(ch)
            if len(out) == count:
                break
    return out


# an unassigned code point: no letter, digit, blank or mark, so a scan stops at it
EDGE = unassigned((), 1)[0]
MATH_FILL = EDGE  # placeholder for one math span; its markup tag (MATH_SEG_TAG) says what it is
