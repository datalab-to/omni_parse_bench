"""The reader's records: the token kinds, Token, Block and Document, and the rules a read applies."""

from dataclasses import dataclass, field
from collections.abc import Iterable


WORD, QTY, SYM, SPACE, BREAK, MARK, WRAP, MATH = (
    "Word",
    "Qty",
    "Sym",
    "Space",
    "Break",
    "Mark",
    "Wrap",
    "Math",
)


CLASSES = (WORD, QTY, SYM, SPACE, BREAK, MARK, WRAP, MATH)


CONTENT = frozenset(
    {WORD, QTY, SYM, MATH}
)  # the tokens a candidate is identified by: not Mark, Space, Break, Wrap


RULES = (
    "row_windows",
    "visibility",
    "alt_text_out",
    "cell_windows",
    "sup_exponent",
    "tokens",
    "text_fold",
    "leading_dot",
    "math_spans",
    "qty_spaced_suffix",
    "unit_exponent_dash",
    "qty_suffix_across_sup",
    "dash_signs",
    "unit_after_number",
    "wrap_flat",
    "stray_lt",
    "fullwidth_marks",
    "mark_space",
    "bullet_free",
    "math_across_markup",
    "quantity_spec",
    "separator_dash",
    "space_charged",
    "window_edges",
    "comb_runs",
    "caret_exponent",
)


_UNSET = object()


@dataclass(frozen=True, slots=True)
class Token:
    cls: str  # one of CLASSES
    text: str  # as written (a `Wrap` is "-" and its line break "\n")
    canon: str  # a Qty's spelling with its exponent as `^`, width and minus variants folded; else `text`
    block: int  # index of the block in the document (-1 for a gold string)
    line: int  # index of the line within the document (-1 for a gold string)
    start: int  # offsets of `text` in `Document.text`
    end: int
    markup: frozenset[str]  # inline formatting every character of it carries (`b`, `i`, `sup`, ...)
    cell: tuple[int, int, int] | None = None  # (table, row, column) of the cell it sits in
    script: str = ""  # a Word of one cluster in an unsegmented script: its class
    # a `Space` that is a source line break inside a text node: it reads as a Space and binds like one
    # (a `<br>` is not one)
    soft: bool = False
    # in a literal reading: the token lies inside a span the paired reading reads as math
    math: bool = False
    # per-character format marks (`bold`, `italic`, `underline`, `strike`, `sup`, `sub`, `inserted`,
    # `code`, `~maths`); may hold a `LazyMathMarks` resolved and cached on first access to `.marks`
    _marks: object = field(default=(), repr=False, compare=False)

    @property
    def marks(self) -> tuple[frozenset[str], ...]:
        m = self._marks
        if type(m) is tuple:
            return m
        resolved = m.resolve()  # type: ignore[union-attr]
        object.__setattr__(self, "_marks", resolved)
        return resolved

    def replace(
        self,
        *,
        cls: str = _UNSET,  # type: ignore[assignment]
        text: str = _UNSET,  # type: ignore[assignment]
        canon: str = _UNSET,  # type: ignore[assignment]
        block: int = _UNSET,  # type: ignore[assignment]
        line: int = _UNSET,  # type: ignore[assignment]
        start: int = _UNSET,  # type: ignore[assignment]
        end: int = _UNSET,  # type: ignore[assignment]
        markup: frozenset[str] | None = _UNSET,  # type: ignore[assignment]
        cell: tuple[int, int, int] | None = _UNSET,  # type: ignore[assignment]
        script: str = _UNSET,  # type: ignore[assignment]
        soft: bool = _UNSET,  # type: ignore[assignment]
        math: bool = _UNSET,  # type: ignore[assignment]
        marks: object = _UNSET,  # type: ignore[assignment]
    ) -> "Token":
        return Token(
            self.cls if cls is _UNSET else cls,
            self.text if text is _UNSET else text,
            self.canon if canon is _UNSET else canon,
            self.block if block is _UNSET else block,
            self.line if line is _UNSET else line,
            self.start if start is _UNSET else start,
            self.end if end is _UNSET else end,
            self.markup if markup is _UNSET else markup,  # type: ignore[arg-type]
            self.cell if cell is _UNSET else cell,
            self.script if script is _UNSET else script,
            self.soft if soft is _UNSET else soft,
            self.math if math is _UNSET else math,
            self._marks if marks is _UNSET else marks,
        )


@dataclass(frozen=True, slots=True)
class Block:
    kind: str  # p, heading, li, cell, caption, pre, math, text
    cell: tuple[int, int, int] | None
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last


@dataclass(frozen=True, slots=True)
class Heading:
    """One `<h1>`..`<h6>` element in document order."""

    level: int  # 1..6
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last (`first == last` when empty)


@dataclass(frozen=True, slots=True)
class HtmlList:
    """One `<ol>` or `<ul>` element in document order."""

    kind: str  # "ol" or "ul"
    start: int | None  # starting number for "ol" (default 1), None for "ul"
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last (`first == last` when empty)


@dataclass(frozen=True, slots=True)
class ListItem:
    """One `<li>` element in document order."""

    kind: str  # nearest enclosing list's kind ("ol" or "ul"; "ul" when stray)
    start: int | None  # nearest enclosing `<ol>`'s start, or None for "ul"
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last (`first == last` when empty)


@dataclass(frozen=True, slots=True)
class TableCell:
    """One `<td>` or `<th>` cell of a table, including empty cells."""

    table: int  # 1-based table id (matches `Token.cell[0]`)
    row: int  # 0-based row index (matches `Token.cell[1]`)
    col: int  # 0-based column index (matches `Token.cell[2]`)
    header: bool  # `<th>` or inside `<thead>`
    rowspan: int  # positive span (capped at 1000)
    colspan: int  # positive span (capped at 1000)
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last (`first == last` when empty)
    block_tags: tuple[str, ...] = ()  # block element tag names directly inside this cell, in document order
    double_br: bool = False  # whether this cell holds two `<br>` in a row
    in_figure: bool = False  # whether this cell sits inside a `<figure>`
    has_figure: bool = field(default=False, compare=False)  # holds a `htmltree.FIGURE_TAGS` element
    has_markup: bool = field(default=False, compare=False)  # holds a `htmltree.SCRIPT_OR_BLOCK_TAGS` element
    scope: str = field(default="", compare=False)  # stripped `scope` attribute
    element: object = field(default=None, repr=False, compare=False)  # read-only ElementTree `<td>`/`<th>`


@dataclass(frozen=True, slots=True)
class TableInfo:
    """One `<table>` element in document order, including empty tables."""

    id: int  # 1-based table id (matches `TableCell.table` and `Token.cell[0]`)
    in_figure: bool = False  # whether this table sits inside a `<figure>`
    parent: tuple[int, int, int] | None = None  # enclosing cell `(table, row, col)` when nested, else None
    cells: tuple[TableCell, ...] = ()  # this table's own cells in document order (including empty cells)
    hidden: bool = False  # whether this table sits inside a hidden element
    next_table_id: int | None = field(default=None, compare=False)  # immediately following sibling table id


@dataclass(slots=True)
class Document:
    tokens: list[Token] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    text: str = ""  # every token's text, in order; `Break` is "\n"
    combed: bool = False  # whether a comb was joined: the page also has a reading with it as written
    headings: list[Heading] = field(default_factory=list)
    lists: list[HtmlList] = field(default_factory=list)
    list_items: list[ListItem] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)

    def content(self) -> list[Token]:
        return [t for t in self.tokens if t.cls in CONTENT]

    def visible_characters(self) -> int:
        """The number of characters the page shows: every token's text but the breaks."""
        return sum(len(t.text) for t in self.tokens if t.cls != BREAK)

    def crosses_cell(self, i: int, j: int) -> bool:
        """Whether the window of tokens `i..j` (inclusive) holds content of two different cells, or of a
        cell and of text outside every cell. With `cell_windows` off nothing crosses."""
        return crosses_cell(self.tokens, i, j)


def crosses_cell(tokens: list[Token], i: int, j: int, *, rules: Iterable[str] | None = None) -> bool:
    if "cell_windows" not in resolve_rules(rules):
        return False
    seen = {t.cell for t in tokens[i : j + 1] if t.cls in CONTENT}
    return len(seen) > 1


def resolve_rules(rules: Iterable[str] | None) -> frozenset[str]:
    if rules is None:
        return frozenset(RULES)
    rules = frozenset(rules)
    # `math_fold`, `in_cell`, `math_reading`, `strike_free`, `spaced_separators` and `slash_bounds` are
    # reading markers, not rules
    markers = {
        "math_fold",
        "math_blanks",
        "in_cell",
        "math_reading",
        "strike_free",
        "overlay_free",
        "spaced_separators",
        "slash_bounds",
        "marks_any",
    }
    if unknown := rules - set(RULES) - markers:
        raise KeyError(f"unknown rule {sorted(unknown)}; known: {RULES}")
    return rules


# markup of text in a `<pre>` block; with "code" (`<code>`, `<tt>`) it says no footnote marker is read
CODE_TEXT = "preformatted"
