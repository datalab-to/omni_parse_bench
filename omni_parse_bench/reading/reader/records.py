"""The reader's records: the token kinds, Token, Block and Document, and the rules a read applies.
"""

from __future__ import annotations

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
)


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


@dataclass(frozen=True, slots=True)
class Block:
    kind: str  # p, heading, li, cell, caption, pre, math, text
    cell: tuple[int, int, int] | None
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last


@dataclass(slots=True)
class Document:
    tokens: list[Token] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    text: str = ""  # every token's text, in order; `Break` is "\n"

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
    if "cell_windows" not in _rules(rules):
        return False
    seen = {t.cell for t in tokens[i : j + 1] if t.cls in CONTENT}
    return len(seen) > 1


def _rules(rules: Iterable[str] | None) -> frozenset[str]:
    if rules is None:
        return frozenset(RULES)
    rules = frozenset(rules)
    # `math_fold`, `in_cell`, `math_reading`, `strike_free`, `spaced_separators` and `slash_bounds` are
    # reading markers, not rules
    markers = {
        "math_fold", "math_blanks", "in_cell", "math_reading", "strike_free", "spaced_separators",
        "slash_bounds",
    }
    if unknown := rules - set(RULES) - markers:
        raise KeyError(f"unknown rule {sorted(unknown)}; known: {RULES}")
    return rules


# markup of text in a `<pre>` block; with "code" (`<code>`, `<tt>`) it says no footnote marker is read
CODE_TEXT = "preformatted"
