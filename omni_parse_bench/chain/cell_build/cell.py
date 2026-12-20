"""Cell, CellKind, and cell-stream containers owned by chain/cell_build."""

from collections.abc import Sequence
from enum import StrEnum
from typing import NamedTuple


class CellKind(StrEnum):
    """Typed kind of a chain Cell, set once at construction."""

    CHAR = "c"
    QTY = "q"
    DIGIT = "d"
    NUM = "n"
    EXACT_SPACE = "e"
    SPACE = "s"
    BREAK = "b"
    WRAP = "w"
    MARK = "m"
    LIST = "l"
    UNIT = "u"
    RESERVED_UNIT = "p"
    ALT_UNIT = "x"
    TAIL_UNIT = "y"
    LOW = "z"
    GLYPH = "g"
    CHECK = "k"
    BULLET = "j"
    ORDER = "o"
    IMAGE = "i"


SPACE_SYM = " "
EMPTY_SYM = ""
COMMA_SYM = ","
MINUS_SYM = "-"
SLASH_SYM = "/"
NEWLINE_SYM = "\n"
CARET_SYM = "^"
SUP_MARKUP = frozenset(("sup",))


# cells no edit touches: a quantity, a digit of a word (`FY2023`) or of a number
# (`k`: a checkbox, `i`: an image — indivisible, never one edit)
EXACT = (
    CellKind.QTY,
    CellKind.DIGIT,
    CellKind.NUM,
    CellKind.EXACT_SPACE,
    CellKind.UNIT,
    CellKind.RESERVED_UNIT,
    CellKind.ALT_UNIT,
    CellKind.LOW,
    CellKind.GLYPH,
    CellKind.CHECK,
    CellKind.BULLET,
    CellKind.IMAGE,
)


class Cell(NamedTuple):
    """One symbol of the distance: a grapheme cluster, an atomic quantity, a space, a break or a wrap."""

    sym: str
    kind: CellKind
    tok: int
    start: bool
    end: bool
    free: bool
    group: int
    glue: bool = False
    words: bool = False
    touch: bool = False
    between: bool = False
    seam: bool = False
    role: int = 0
    cont: bool = False
    bundle: tuple[int, int] = (0, 0)
    block: bool = False
    exp: bool = False
    up: bool = False
    low: bool = False
    sgn: bool = False
    apart: bool = False
    num_edge: int = 0
    caps: str = ""
    capital_i: bool = False
    tail: bool = False
    optional: bool = False
    point: int = 0
    owned: bool = False
    bond: bool | str = False
    lead: bool = False
    suffix: bool = False
    marker: bool = False
    order_spaced: bool | None = None
    sign_blank: bool = False
    struck: bool = False


def cell_as(c: Cell, kind: CellKind, new_sym: str | None = None, **changes) -> Cell:
    """Construct a new Cell from `c` with `kind` set at construction."""
    if new_sym is not None:
        changes["sym"] = new_sym
    return Cell(**(c._asdict() | {"kind": kind} | changes))


class Cells(list):
    """A `list[Cell]` carrying 2-way optional site forks `(start, mid, end)`."""

    __slots__ = ("forks", "signed_exp", "dropped_exp", "has_unit_exp", "group_bounds", "anchor_indices")

    def __init__(self, items, forks: tuple[tuple[int, int, int], ...] | None = None):
        super().__init__(items)
        self.forks = getattr(items, "forks", ()) if forks is None else forks
        self.signed_exp = None
        self.dropped_exp = None
        self.has_unit_exp = None
        self.group_bounds = None
        self.anchor_indices = None


class PieceFlags(NamedTuple):
    """Per-piece cell-build metadata (`lrun_at`, `mark_at`, `skip_at` by `(token_idx, token_start)`)."""

    lrun_at: set[tuple[int, int]]
    mark_at: dict[tuple[int, int], tuple[str, frozenset[str]]]
    skip_at: set[tuple[int, int]]


class CellContext(NamedTuple):
    """What one `cells` call reads: tokens, pieces, side (`gold`), rank `r`, and typed law flags."""

    tokens: Sequence[object]
    pieces: Sequence
    gold: bool
    r: int
    marks_free: bool = True
    """Footnote and superscript marks are skippable
    (`docs/scoring/laws.md#skippable-cells-never-break-a-match`)."""
    currency_join: bool = False
    """A blank between a quantity and its currency sign is free
    (`docs/scoring/laws.md#in-a-claim-that-writes-a-quantity-and-its-percent-or-currency-sign-the-blank-between-them-is-free`)."""
    sign_join: bool = False
    """A sign before a number joins it as its sign
    (`docs/scoring/laws.md#a-sign-before-a-number-is-a-sign-or-a-hyphen-by-what-stands-before-it`)."""
    struck_gone: bool = False
    """Struck content is dropped (`docs/scoring/laws.md#struck-maths-is-optional`)."""
    spaced_separators: bool = False
    """Digit-group blanks are free when reading spaced separators
    (`docs/scoring/laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged`)."""
    cell_windows: bool = True
    """Table cell boundaries separate window groups
    (`docs/scoring/laws.md#windows-cross-cell-seams-but-never-row-edges`)."""
    space_charged: bool = True
    """Non-free blanks cost an edit
    (`docs/scoring/laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged`)."""
    space_charged_words: bool = True
    """Word-separating blanks cost an edit
    (`docs/scoring/laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged`)."""
    free_marks: bool = False
    match_open: dict[int, int] | None = None
    comb_case: dict[int, bool] | None = None
    piece_flags: PieceFlags | None = None

    @property
    def cased(self) -> bool:
        """Whether the point is Cased or above, derived from `r`."""
        from ..core import CASED, RANK

        return self.r >= RANK[CASED]


KIND_SPACE_BREAK = frozenset((CellKind.SPACE, CellKind.BREAK))
KIND_GAP_OR_EXACT = frozenset((CellKind.SPACE, CellKind.EXACT_SPACE, CellKind.BREAK))
KIND_EXACT_OR_SPACE = frozenset((CellKind.EXACT_SPACE, CellKind.SPACE))
KIND_NUM_OR_SPACE = frozenset((CellKind.NUM, CellKind.SPACE))
KIND_NUM_OR_DIGIT = frozenset((CellKind.NUM, CellKind.DIGIT))
KIND_NUM_OR_QTY = frozenset((CellKind.NUM, CellKind.QTY))
KIND_CHAR_OR_NUM = frozenset((CellKind.CHAR, CellKind.NUM))
KIND_CHAR_OR_LIST = frozenset((CellKind.CHAR, CellKind.LIST))
KIND_TEXT_OR_DIGIT = frozenset((CellKind.CHAR, CellKind.NUM, CellKind.DIGIT))
KIND_TEXT_DIGIT_QTY = frozenset((CellKind.CHAR, CellKind.NUM, CellKind.DIGIT, CellKind.QTY))
KIND_CHAR_DIGIT_UNIT = frozenset((CellKind.CHAR, CellKind.DIGIT, CellKind.UNIT))
KIND_UNIT_OR_PREFIX = frozenset((CellKind.CHAR, CellKind.UNIT, CellKind.RESERVED_UNIT, CellKind.ALT_UNIT))
KIND_UNIT_PART = frozenset((CellKind.UNIT, CellKind.RESERVED_UNIT, CellKind.ALT_UNIT))
KIND_SCRIPT_DIGIT = frozenset((CellKind.MARK, CellKind.DIGIT, CellKind.GLYPH))
KIND_DIGIT_OR_GLYPH = frozenset((CellKind.DIGIT, CellKind.GLYPH))
KIND_LIST_NUM_CHAR = frozenset((CellKind.LIST, CellKind.NUM, CellKind.CHAR))
KIND_ALL_DIGIT = frozenset((CellKind.MARK, CellKind.NUM, CellKind.DIGIT, CellKind.LOW, CellKind.GLYPH))
KIND_ALL_DIGIT_CHAR_SPACE = frozenset(
    (CellKind.MARK, CellKind.NUM, CellKind.DIGIT, CellKind.LOW, CellKind.GLYPH, CellKind.CHAR, CellKind.SPACE)
)
KIND_SCRIPT_FLAT = frozenset(
    (CellKind.CHAR, CellKind.NUM, CellKind.QTY, CellKind.LOW, CellKind.DIGIT, CellKind.GLYPH, CellKind.MARK)
)
KIND_SCRIPT_BASE = frozenset((CellKind.CHAR, CellKind.NUM, CellKind.QTY, CellKind.LOW))
