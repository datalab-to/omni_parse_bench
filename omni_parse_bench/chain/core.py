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
from collections.abc import Sequence
from typing import NamedTuple

from ..math import quantity
from ..reading import reader
from ..reading.reader.case_fractions import case_fractions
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
    "number_in_qty",
    "currency_join",
    "sign_join",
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
    """One symbol of the distance: a grapheme cluster, an atomic quantity, a space, a break or a wrap.

    A cell is what the chain compares: the gold's cells against the output's, each at one point (`Id`, `Text`,
    `Cased`, `Words`). `cell_build.cells` builds them from tokens; `cost._sub`, `search._gone` and
    `search._Rows.close` price the three operations on them (substitute, delete a gold cell, insert an
    output cell). The laws are `docs/scoring/chain.md` and the spec sections its comments cite (`spec §n.m`,
    `Qn`, `Bn`); a Hunter ruling is cited by date. What follows records what the code does, kind by kind and
    field by field: it is a record of observed producers and consumers, not a proof that no other
    combination occurs. `_replace` keeps every other field when a pass changes a kind, so a constraint read
    off one constructor may not hold after a later pass.

    KINDS (`kind`). `EXACT` (below) lists the kinds no edit touches; `cost._sub` has the cross-kind
    exceptions (a unit letter against a plain letter, a lowered against a raised digit, ...), so "exact" is
    about deletion and insertion first.

    * `c`  an ordinary grapheme cluster; also some synthetic cells (the currency-order marker `after:glued` /
      `after:spaced`, a run of underscores `___`). Made by `words.symbol_cells` and the emitters in
      `cell_build/__init__`.
    * `q`  an atomic quantity piece: a number, a sign or currency, a unit, or a signed exponent (`-3`)
      (spec §2.5, §2.6). Made by `quantity_cells`, `_unit_cells`.
    * `d`  a digit of a word or code (`FY2023`), or a plain digit read from a raised form (`m²`, Option 1);
      free to leave out only where a mark's digit is (`marks_free`).
    * `n`  a digit or protected punctuation of a number (the dot of `1.5`, a gap); the number is not edited.
    * `e`  an exact blank: the blank between a unit and a signed number (`kg -1` is not `kg-1`, spec Q1).
    * `s`  a blank, including the synthetic ones (U+2423 `␣` in a spaced digit run, the free blank before a
      raised run, the blank a math span's reading puts between its parts, `mathblank`).
    * `b`  a break, or the break half of a wrap; `block` tells a seam of two blocks from a `<br>`.
    * `w`  a free wrap hyphen (a line-end hyphen the gold or the page may drop).
    * `m`  a mark (a footnote or citation mark, a raised glyph): matched by its own cell, never an ordinary
      letter; a gold mark is protected (`_gone`).
    * `l`  a comma inside a numeric list (`(1, 2)`): it does not split the digits around it, as a digit-group
      comma does.
    * `u`  an exact unit letter, or a unit's positive exponent (`^2`, hidden: equal in every spelling).
    * `p`  a unit candidate that is also a reserved word (`MA`, `PA`): both a unit and a word.
    * `x`  a non-reserved unit candidate that also reads as a word.
    * `y`  a letter after digits that is a unit candidate or the tail of a word; `glue`, `touch` and
      `between` say which (Q37-Q38).
    * `z`  a lowered digit (`H₂`): never a bare-number witness; against a raised digit it is the one-edit
      direction change (Option 1').
    * `g`  a printed raised or lowered glyph, or an exponent's sign: protected as written.
    * `k`  a checkbox state: indivisible, never one edit (Hunter 2026-12-02).

    FIELDS. `sym` is the cell's symbol, not always the literal text: `after:spaced`/`after:glued` the order of
    a currency sign, U+2423 a spaced digit run's blank, `___` a run of underscores, `^n` a unit's
    exponent. `kind` is changed by later passes (`units.mark_glue`, `glyph_exponents`, the digit-gap
    and raised passes). `tok` is the token the cell came from (derived cells point back to it); `group`
    the cell group of its table cell or block: a window stays in one group. `start` and `end` are per
    cell: a window may start before / end after it (not simply token boundaries).

    Deleting a gold cell and inserting an output cell are two policies and must not be merged: `_gone` checks
    `role`, then `EXACT`/`glue`/a protected mark, then `free`; the insertion in `_Rows.close` checks `free`
    first, then `EXACT`/`glue` (with the `y`/`between`/not-`touch` exception at spec insertion).
    """

    sym: str
    kind: str  # c: cluster, q: quantity, d: digit of a word, s: space, b: break, w: wrap, m: mark
    tok: int  # index of its token in the token list
    start: bool  # a window may start before it
    end: bool  # a window may end after it
    free: bool  # deleting it (as the gold's cell or as the output's) costs nothing
    group: int  # the cell group of its token: a window stays in one group
    # a letter or digit glued to a digit cell: an edit of it is never ordinary (spec §4 Q37-Q38). Set on
    # c/y/m among others by `units.mark_glue`, `units.unit_character_words`,
    # `raised.raised_mark_touch`, `chain._reglue_quantity_tails`
    glue: bool = False
    # read at Words: the letters of a word are folded. Set by the unit-word emission and
    # `units._fold_unit_case`; `cost._sub` reads it for p/x/y. Not a record of the scoring point
    words: bool = False
    # a glued letter directly beside a digit (a case edit of one is never ordinary). Also: a dash, the code
    # matching, a raised glyph; `cost` reads it for those four situations
    touch: bool = False
    # a letter between two digit cells (`0x1`: the operator spelling); also the sign role of a q, an operator
    # c, the tail condition of a y, a g's exponent sign and digit. Not one spatial predicate
    between: bool = False
    # the blank between two adjacent cells of one table row (B): never a digit-group blank; later passes can
    # change the cell's kind
    seam: bool = False
    # the cost of deleting this gold blank when it separates a word from a Code (`p H₂`): the merge `pH₂` is a
    # role change (Q4,), not a free blank. An operation cost (`words._gold_word_bundles` sets 3,
    # `raised.free_raised_blanks` 0 or 1), read by `_gone` and `cost._sub` by side: not a role enum
    role: int = 0
    # the second or later digit of an output's raised run: the run's form change is one edit, charged on its
    # first digit. Set by the bare-math-exponent and inline raised-run passes and Option 1'
    cont: bool = False
    # an exact gold blank (a role change): the letters of the gold word before it and after it, deleted with
    # it; `search._search` prices a deleted word as a bundle from these counts, so the offsets depend on the
    # final cell sequence
    bundle: tuple[int, int] = (0, 0)
    # a break cell that is the seam of two blocks, not a <br> or a line of one block (a number's gap of digits
    # ends at it, B2); not `Token.block`
    block: bool = False
    # an output's lone X or × (a token of its own, no operand beside a ×): a gold's checked box may read it
    # as one (Hunter 2026-12-02, a reading the gold guides); `cost._box_sub`, one way
    lone: bool = False
    # a unit letter bound to a raised exponent (`m²`): equal to the plain letter before a plain digit
    exp: bool = False
    # a plain digit cell read from a raised form (`m²`, `10<sup>5</sup>`): against a lowered digit it is a
    # direction edit (Option 1'). Set on n and d cells
    up: bool = False
    # a raised digit the page sets apart from a plain digit: after a blank (`Name <sup>1</sup>`) or touching a
    # Mark. It never equals a plain digit; `cost` lets it meet only the same raised digit or a gold's glyph
    apart: bool = False
    # the number part of a quantity that also carries a currency sign, a unit or a percent sign: bit 1 on its
    # first cell, bit 2 on its last (`$677`, `12 kg`, `12%`). Only a bare number gold reads it
    # (`number_in_qty`, `_open_number_edges`); a signed number carries none
    num_edge: int = 0


class CellContext(NamedTuple):
    """What one `cells` call reads: its tokens, its pieces (the tokens as the emitters walk them), the side
    (`gold`), the rules, the point's rank `r` (`cased` is derived from `r`), and the two mark switches of the
    call. The sequences are read, never changed."""
    tokens: Sequence[Token]
    pieces: Sequence
    gold: bool
    rules: frozenset[str]
    r: int
    keep_marks: bool
    free_marks: bool

    @property
    def cased(self) -> bool:
        """Whether the point is Cased or above, derived from `r`."""
        return self.r >= RANK[CASED]


class Window(NamedTuple):
    first: int  # the first content token it covers (index in the token list)
    last: int  # the last content token it covers
    cost: int
    lo: int  # cell offsets in the output's cells
    hi: int


def _mark_text(t: Token) -> str:
    return "".join(t.text.split())


_SUBSCRIPTS = quantity.SUB_DIGITS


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
