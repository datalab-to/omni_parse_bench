"""The chain's shared vocabulary: the points of the chain, the rule list and the rule state, the cell and
window records.

Everything the chain's modules (`chain`, `chain.cell_build`, `chain.cost`, `chain.search`,
`math.mark_lattice`) agree on and nothing more: no search, no cell construction, no cost; and the reader's
rule state and the cached reading of a gold text. It imports only `quantity` and the reader's tokens. The
modules do import one another (`cell_build` and `search` use `cost`, `mark_lattice` uses `cell_build` and
`cost`, `chain` uses all of them); what they share is here so that none has to import a sibling just for a
record, and the imports form no cycle.
"""

from __future__ import annotations

import functools
from typing import NamedTuple

from ..math import quantity
from ..reading import reader
from .casefrac import case_fractions
from ..reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token  # noqa: F401

ID, TEXT, CASED, WORDS = "Id", "Text", "Cased", "Words"
POINTS = (ID, TEXT, CASED, WORDS)
RANK = {p: i for i, p in enumerate(POINTS)}


# The chain's own rules, by name.
CHAIN_RULES = (
    "word_edges",
    "glue_edges",
    "space_one_sided",
    "cjk_latin_space",
    "osa",
    "qty_atomic",
    "digit_exact",
    "wrap_edge",
    "unit_after_number",
    "qty_space_free",
    "wrap_flat",
    "digit_runs",
    "final_sigma",
    "gold_glued_units",
    "marks_free",
    "mark_space",
    "bullet_free",
    "marks_compared",
    "sup_digits",
    "wrap_free",
    "break_free",
    "cell_windows",
    "row_windows",
    "quantity_spec",
    "space_charged",
    "space_charged_words",
    "window_edges",
    "group_seam",
)


INF = 1 << 30
_CHAIN_RULES = frozenset(CHAIN_RULES)
_READER_RULES = frozenset(reader.RULES)


def rules_now() -> frozenset[str]:
    """The chain rules in force: all of them (a locator reads a subset, see `policy.locator_rules`)."""
    return _CHAIN_RULES


# cells no edit touches: a quantity, a digit of a word (`FY2023`) or of a number
# (`k`: a checkbox, Hunter 2026-12-02: its state is indivisible, never one edit)
EXACT = ("q", "d", "n", "e", "u", "p", "x", "z", "g", "k")


class Cell(NamedTuple):
    """One symbol of the distance: a grapheme cluster, an atomic quantity, a space, a break or a wrap."""

    sym: str
    kind: str  # c: cluster, q: quantity, d: digit of a word, s: space, b: break, w: wrap, m: mark
    tok: int  # index of its token in the token list
    start: bool  # a window may start before it
    end: bool  # a window may end after it
    free: bool  # deleting it (as the gold's cell or as the output's) costs nothing
    group: int  # the cell group of its token: a window stays in one group
    # a letter or digit glued to a digit cell: an edit of it is never ordinary (spec §4 Q37-Q38)
    glue: bool = False
    words: bool = False  # read at Words: the letters of a word are folded
    touch: bool = False  # a glued letter directly beside a digit (a case edit of one is never ordinary)
    between: bool = False  # a letter between two digit cells (`0x1`): the operator spelling
    seam: bool = False  # the blank between two adjacent cells of one table row (B): never a digit-group blank
    # the cost of deleting this gold blank when it separates a word from a Code (`p H₂`): the merge `pH₂` is a
    # role change (Q4,), not a free blank
    role: int = 0
    # the second or later digit of an output's raised run: the run's form change is one edit, charged on its
    # first digit
    cont: bool = False
    # an exact gold blank (a role change): the letters of the gold word before it and after it, deleted with
    # it 
    bundle: tuple[int, int] = (0, 0)
    # a break cell that is the seam of two blocks, not a <br> or a line of one block (a number's gap of digits
    # ends at it, B2)
    block: bool = False
    # an output's lone X or × (a token of its own, no operand beside a ×): a gold's checked box may read it
    # as one (Hunter 2026-12-02, a reading the gold guides)
    lone: bool = False
    # a unit letter bound to a raised exponent (`m²`): equal to the plain letter before a plain digit
    exp: bool = False
    # a plain digit cell read from a raised form (`m²`, `10<sup>5</sup>`): against a lowered digit it is a
    # direction
    # edit (Option 1')
    up: bool = False



class Window(NamedTuple):
    first: int  # the first content token it covers (index in the token list)
    last: int  # the last content token it covers
    cost: int
    lo: int  # cell offsets in the output's cells
    hi: int


def _mark_text(t: Token) -> str:
    return "".join(t.text.split())


_SUBSCRIPTS = "₀₁₂₃₄₅₆₇₈₉"


_SUPERSCRIPTS = quantity.SUP_DIGITS


_COMPOUND_SEPARATORS = (" ", "-")  # what separates the parts of a compound: a blank, an intra-word hyphen


_MATH_SIGNS = frozenset("-−－﹣+＋±⁻⁺")


@functools.lru_cache(maxsize=1024)
def _read_gold(text: str, rules: frozenset[str]) -> tuple[Token, ...]:
    if "quantity_spec" in rules:
        text = text.replace("\u200b", "")  # grid1 L7: a zero-width space is invisible: no token, no break
    toks = reader.tokenize(text, rules=rules)
    return tuple(case_fractions(toks) if "quantity_spec" in rules else toks)


def reader_rules() -> frozenset[str]:
    return _READER_RULES
