"""The reader's records: the token kinds, Token, Block and Document, and the rules a read applies."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import NamedTuple


class TokenKind(StrEnum):
    """The kind of a token: the one declared set a token's `cls` comes from."""

    WORD = "Word"
    QTY = "Qty"
    SYM = "Sym"
    SPACE = "Space"
    BREAK = "Break"
    MARK = "Mark"
    WRAP = "Wrap"
    BULLET = "Bullet"
    IMAGE = "Image"


WORD, QTY, SYM, SPACE, BREAK, MARK, WRAP, BULLET, IMAGE = TokenKind


# `BULLET`: printed marker of a list item (`text` is empty, `canon` holds the marker);
# stripped from the segment tag once emitted as a `Bullet` token.
BULLET_TAG = "bullet_text"
# what stands between one line's text and the next token's, or before a line's first: a raised run or a
# word after one of these stands apart
BOUNDARY = frozenset({SPACE, BREAK, BULLET})


CONTENT = frozenset(
    {WORD, QTY, SYM, IMAGE}
)  # the tokens a candidate is identified by: not Mark, Space, Break, Wrap


@dataclass(frozen=True, slots=True)
class Token:
    """One token emitted by the reader (`cls`, `text`, `canon`, `block`, `line`, `start`, `end`, `markup`)."""

    cls: TokenKind
    text: str
    canon: str
    block: int
    line: int
    start: int
    end: int
    markup: frozenset[str]
    cell: tuple[int, int, int] | None = None
    script: str = ""
    soft: bool = False
    math: bool = False
    parts: tuple[tuple[str, str, str], ...] = ()
    marks: tuple[frozenset[str], ...] = field(default=(), repr=False)
    # the format view of `marks` where it differs: a wholly raised line's wrapper script (format.md)
    format_marks: tuple[frozenset[str], ...] = field(default=(), repr=False)
    opt_mark: bool = False
    sign_after: bool = False
    typo_dash: bool = False
    fullwidth_sep: bool = False
    inline_mark: bool = False
    folded_dash: bool = False
    comb_site: int | None = None
    colspan: int | None = None
    in_figure: bool = False
    in_figure_region: bool = False
    in_table_caption: bool = False
    hex_literal: bool = False
    tab: bool = False
    mathblank: bool = False
    boxblank: bool = False
    free_blank: bool = False
    wrap_ok: bool = False
    left_operand: bool = False
    pm_value_before: bool = False
    group_only: bool = False



class FmtSeg(NamedTuple):
    """Per-segment format marks and script-nesting depth `(sup, sub)` carried alongside a line."""

    chars: tuple[frozenset[str], ...]
    in_code: bool = False
    inert: bool = False
    script_depth: tuple[int, int] = (0, 0)


@dataclass(frozen=True, slots=True)
class Block:
    """One block of a document (`kind`, `cell`, `first`..`last` token slice)."""

    kind: str
    cell: tuple[int, int, int] | None
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class Heading:
    """One `<h1>`..`<h6>` element in document order."""

    level: int
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class HtmlList:
    """One `<ol>` or `<ul>` element in document order."""

    kind: str
    start: int | None
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class ListItem:
    """One `<li>` element in document order."""

    kind: str
    start: int | None
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class TableCell:
    """One `<td>` or `<th>` cell of a table, including empty cells."""

    table: int
    row: int
    col: int
    header: bool
    rowspan: int
    colspan: int
    first: int
    last: int
    block_tags: tuple[str, ...] = ()
    double_br: bool = False
    in_figure: bool = False
    has_figure: bool = field(default=False, compare=False)
    has_markup: bool = field(default=False, compare=False)
    scope: str = field(default="", compare=False)
    element: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class TableInfo:
    """One `<table>` element in document order, including empty tables."""

    id: int
    in_figure: bool = False
    parent: tuple[int, int, int] | None = None
    cells: tuple[TableCell, ...] = ()
    hidden: bool = False


@dataclass(slots=True, eq=False)
class Document:
    tokens: list[Token] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    text: str = ""  # every token's text, in order; `Break` is "\n"
    combed: bool = False  # whether a comb was joined: the page also has a reading with it as written
    headings: list[Heading] = field(default_factory=list)
    lists: list[HtmlList] = field(default_factory=list)
    list_items: list[ListItem] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)
    raw_len: int = 0
    raw_text_len: int = 0
    raw_depth: int = 0
    raw_peak_unclosed: int = 0
    raw_stray_closes: int = 0
    raw_elements: int = 0
    raw_group_depth: int = 0
    over_cap: str | None = None

    def content(self) -> list[Token]:
        return [t for t in self.tokens if t.cls in CONTENT]

    def visible_characters(self) -> int:
        """The number of characters the page shows: every token's text but the breaks."""
        return sum(len(t.text) for t in self.tokens if t.cls != BREAK)

    def crosses_cell(self, i: int, j: int) -> bool:
        """Whether the window of tokens `i..j` (inclusive) holds content of two different cells, or of a
        cell and of text outside every cell. With `cell_windows` off nothing crosses."""
        return crosses_cell(self.tokens, i, j)


def crosses_cell(tokens: list[Token], i: int, j: int) -> bool:
    seen = {t.cell for t in tokens[i : j + 1] if t.cls in CONTENT}
    return len(seen) > 1


# markup of text in a `<pre>` block; with "code" (`<code>`, `<tt>`) it says no footnote marker is read
CODE_TEXT = "preformatted"

# markup of everything in a `<figure>` but its `<figcaption>`: a figure contributes its caption as text
FIGURE_BODY = "figure"
# markup of everything in an element of class `img-text` or in a drawing element that holds text: no text of
# the page (a figure's text, as a `<figure>`'s body is)
FIGURE_REGION = "figureregion"
# markup of a `<caption>`: the text of a table that sits in no cell
TABLE_CAPTION = "tablecaption"
