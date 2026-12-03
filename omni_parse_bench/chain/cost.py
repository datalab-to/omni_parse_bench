"""The chain's one substitution cost: what aligning a gold cell with an output cell costs, under the rule
state.

`_sub(g, o, rules)` is 0 for equal cells, 1 for an ordinary edit and INF where no edit may touch (a quantity,
a digit of a word, a glued or protected cell). Some substitutions cost what their cells say: the output
blank a raised or lowered run leaves out costs its `role` (1, or 3 for a role change), and a blank for the
character a number gets glued to costs 2, two edits. The search (`chain.search`) and the Mark lattice
(`math.mark_lattice`) both price their alignments with it.
"""

from __future__ import annotations

import functools
import unicodedata

from . import equiv
from .core import _COMPOUND_SEPARATORS, _MATH_SIGNS, _SUBSCRIPTS, _SUPERSCRIPTS, EXACT, INF, Cell


def _script_glyph(ch: str) -> bool:
    """A superscript or subscript glyph (`²`, `⁻`, `₁`): a math span's exponent or index glued to its
    operand."""
    return unicodedata.name(ch, "").startswith(("SUPERSCRIPT", "SUBSCRIPT"))


def _digits_agree(g: Cell, o: Cell) -> bool:
    """A digit of a number and a digit of a word are the same cell when they spell the same digit, but a
    number's digit is never a free superscript digit that may be a footnote mark (`Smith 1`, `Smith¹`)."""
    pair = {g.kind, o.kind}
    if len(pair) == 2 and pair <= {"u", "p", "x"}:
        return True  # a word's unit candidate is the unit of the same letters
    if pair == {"z", "d"} and g.sym == o.sym:
        return True
    if pair == {"g", "c"} and g.sym == o.sym == "-" and (g if g.kind == "g" else o).between:
        # the sign of a letter's raised exponent is the hyphen the page writes at Cased and Words 
        return True
    if pair == {"c", "d"} and g.sym == o.sym and g.sym in _MATH_SIGNS:
        return True  # the sign of a formula's number is the sign the text writes (`x+1`)
    return pair == {"n", "d"} and not (g.free or o.free)


def _raised_is_digit(g: Cell, o: Cell) -> bool:
    """The output's raised digit (a `<sup>` digit, a math script, a glyph; a Mark cell, or the free digit cell
    a raised run is read as) is the gold's digit `g`."""
    mark = o.sym.removesuffix(_APART)
    return mark == g.sym or (mark in _SUPERSCRIPTS and _SUPERSCRIPTS.index(mark) == int(g.sym))


def _same_raised(g: Cell, o: Cell) -> bool:
    """A superscript glyph of the gold and the output's raised digit (`<sup>2</sup>`, a Mark) are one
    superscript, at every point (a)."""
    gl, mk = (g, o) if g.kind == "g" else (o, g)
    # `apart` only keeps a spaced raised digit from meeting a PLAIN digit (Name 1 ~ Name <sup>1</sup>): a
    # glyph of the gold is the same superscript
    mark = mk.sym.removesuffix(_APART)
    return (
        len(gl.sym) == 1 and gl.sym in _SUPERSCRIPTS
        and (mark == gl.sym or mark == str(_SUPERSCRIPTS.index(gl.sym)))
    )


_CHECKED_CELLS = frozenset("☒✓✗")
_LONE_MARKS = frozenset("Xx×")  # (`x`: the Words reading of X)


def _box_sub(g: Cell, o: Cell) -> int:
    """A box against a cell (Hunter 2026-12-02): the same box costs nothing, and so do two checked boxes
    unless one is a tick (✓) and the other a cross (✗): a yes-mark is not a no-mark. A box and anything else
    is no edit: its state is indivisible. A gold's checked box also reads the output's lone X or ×."""
    if g.kind == o.kind == "k":
        if g.sym == o.sym:
            return 0
        if g.sym in _CHECKED_CELLS and o.sym in _CHECKED_CELLS and {g.sym, o.sym} != {"✓", "✗"}:
            return 0
        return INF
    box, other = (g, o) if g.kind == "k" else (o, g)
    if g is box and box.sym in _CHECKED_CELLS and other.lone and other.sym in _LONE_MARKS:
        return 0
    return INF


_APART = "\u0000"  # the comparison key of an `apart` cell: equal only to another apart cell of the same digit


def _sub(g: Cell, o: Cell, rules: frozenset[str]) -> int:
    if g.kind != o.kind and (isinstance(g.sym, equiv.Mapped) or isinstance(o.sym, equiv.Mapped)):
        # a letter args.equiv mapped is an ordinary letter: against a cell of any other role (a unit's
        # letter, a digit, a glued code) it is compared as it was spelled, so a class never reaches into a
        # protected role
        g, o = g._replace(sym=equiv.spelled(g.sym)), o._replace(sym=equiv.spelled(o.sym))
    if g.apart or o.apart:
        # a raised digit set apart (`Cell.apart`) compares as a symbol of its own: it meets the same apart
        # digit and a gold's glyph of it (`_same_raised`), never a plain digit
        g = g._replace(sym=g.sym + _APART, apart=False) if g.apart else g
        o = o._replace(sym=o.sym + _APART, apart=False) if o.apart else o
    if g.kind == "k" or o.kind == "k":
        return _box_sub(g, o)
    if {g.kind, o.kind} == {"z", "d"} and g.sym == o.sym and (g if g.kind == "d" else o).up:
        # Option 1' (Hunter, 2026-12-02): a raised digit and a lowered one disagree in direction: one edit
        return 1
    zu = {g.kind, o.kind} == {"z", "u"}
    if zu and (g if g.kind == "u" else o).sym == "^" + (g if g.kind == "z" else o).sym:
        return 1  # the direction edit of a unit's exponent (Option 1')
    if (
        g.kind == "e" and o.kind == "s" and g.sym == o.sym == " " and o.free and "space_charged" in rules
    ):
        # the exact blank of a gold `ab 2` is met by the blank a raised digit glued to its word leaves out
        # (`ab<sup>2</sup>`, M327): the blank is free beside the digit
        return o.role
    if g.kind == "c" and g.exp and o.kind == "u" and o.exp and g.sym == o.sym and "space_charged" in rules:
        # the letters of a gold word are the unit letters of the page's word with a raised digit glued to it
        # (`ab 2` and `ab<sup>2</sup>`): the digit is the gold's own, not an exponent (M327)
        return 0
    if g.kind == "s" and o.kind == "s" and o.role:
        # at Text the gold's blank met by the blank a raised or lowered run leaves out: the one edit of the
        # blank (Q4: kept apart from the plain merge, which costs three)
        return o.role
    if (
        g.kind == "d" and o.kind == "m" and "space_charged" in rules and g.sym.isdigit()
        and (
            g.sym == o.sym
            or (len(o.sym) == 1 and o.sym in _SUPERSCRIPTS and _SUPERSCRIPTS.index(o.sym) == int(g.sym))
        )
    ):
        # a gold plain digit glued after letters may be an output raised digit (one edit at Text for
        # the run, v1.5 l.448; the Cased/Words reading is the same digit)
        return 0 if o.cont else 1
    if (
        g.kind == "n" and o.kind in ("m", "d") and len(g.sym) == 1 and g.sym.isdigit()
        and "space_charged" in rules and (o.kind == "m" or o.free) and _raised_is_digit(g, o)
        and ((g.start and g.end) if o.kind == "d" else (g.start, g.end) == (o.start, o.end))
    ):
        # a gold that is one plain digit by itself (`a. 2 Au`, `1 Surat`), or a digit of a run that the raised
        # run covers cell by cell (`et al. 16`), is the page's raised digit in that place, not a free
        # footnote mark: the same digit, no edit (a raised run of another length is not the number)
        return 0
    if (
        g.kind == "n" and o.kind in ("d", "m") and (o.free or o.kind == "m") and g.touch and g.sym == o.sym
        and g.sym.isdigit() and "space_charged" in rules
    ):
        # a gold digit after a blank (`Name 1`) is the page's raised digit (`Name<sup>1</sup>`): the
        # digit is the same (one edit at Text, like a glued gold digit,), the blank is the one edit
        return 0 if o.kind == "d" else (0 if o.cont else 1)
    if (g.kind == "n" and o.kind == "z" and g.touch and g.sym.isdigit() and "space_charged" in rules
            and (
                o.sym == g.sym
                or (len(o.sym) == 1 and o.sym in _SUBSCRIPTS and _SUBSCRIPTS.index(o.sym) == int(g.sym))
            )):
        # a gold digit after a blank (`p 1`) against the page's lowered digit (`p<sub>1</sub>`,
        # `p$_{1}$`): the digit is the same (one edit at Text), the blank is the one edit
        return 0 if o.sym == g.sym else 1
    if g.kind == o.kind == "c" and {g.sym, o.sym} == {"\u3001", ","} and "quantity_spec" in rules:
        # U+3001 equals `,` at every point, like U+FF0C (its role stays a separator, it never joins
        # digits)
        return 0
    if g.kind == o.kind == "q" and g.sym == o.sym and g.between != o.between and g.sym[:1] in ("-", "\u2212"):
        return INF  # a Sign after a blank and an exponent's sign are two roles
    if {g.kind, o.kind} == {"g", "m"} and "space_charged" in rules and _same_raised(g, o):
        # a raised digit after a word that is no listed unit is a Mark on the page, a glyph in the
        # gold: the same cell
        return 0
    if (
        {g.kind, o.kind} in ({"s", "y"}, {"e", "y"}) and (g if g.kind == "y" else o).between
        and (g if g.kind == "y" else o).touch and "space_charged" in rules
    ):
        # a blank for the letter a number gets glued that is no listed unit's: an ordinary
        # blank-for-character substitution, two edits
        return 2
    if g.kind == "c" and o.kind == "m" and o.touch and g.sym == o.sym and "space_charged" in rules:
        # the gold's plain glyph is the page's raised glyph Mark: free from Cased on, one edit
        # at Text
        return 0 if o.free else 1
    if g.kind == "m" or o.kind == "m":
        return 0 if g.kind == o.kind and g.sym == o.sym else INF
    if g.kind == "e" and o.kind in ("s", "b"):
        return 0  # the gold's exact space is matched by the page's space or break
    if g.kind == "e" and g.sym == " " and o.kind == "n" and o.sym == " " and "quantity_spec" in rules:
        #... and by the page's blank beside a number: the same blank, read as the digit gap's (
        # reflexivity)
        return 0
    if (
        g.kind == "s" and g.sym == " " and o.kind == "n" and o.sym == " " and "quantity_spec" in rules
        and "space_charged" in rules
    ):
        # a spaced dash is a dash: the window ends at it, and the blank before it is the page's
        # number-gap blank read as an ordinary one
        return 0
    if (
        g.kind == "n" and g.sym == " " and o.kind == "s" and o.sym == " " and "quantity_spec" in rules
        and not o.seam
    ):
        # the gold's space between two numbers meets a page space that something was inserted after (`12.5
        # #0.05`)
        return 0
    if (
        {g.kind, o.kind} == {"g", "c"} and g.sym == o.sym and len(g.sym) == 1 and _script_glyph(g.sym)
        and "space_charged" in rules
    ):
        # (math identity): the same raised or lowered glyph, read as an exponent cell on one side
        # (gold tokens) and as a plain symbol on the other (a page's math span)
        return 0
    if "u" in (g.kind, o.kind) and {g.kind, o.kind} & {"c", "d"} and "quantity_spec" in rules:
        # Option 1 (Hunter, 2026-12-02): a unit's raised exponent is the plain digit (`m²` is `m2`); its
        # letters stay case exact (a bound unit letter equals the same letter only)
        un, pl = (g, o) if g.kind == "u" else (o, g)
        if pl.kind == "d" and un.sym[:1] == "^" and un.sym[1:] == pl.sym:
            return 0
        glued = pl.glue or not pl.end
        if pl.kind == "c" and un.sym[:1] != "^" and un.exp and glued and un.sym.lower() == pl.sym:
            return 0
    if g.kind in EXACT or o.kind in EXACT:
        if (
            g.sym == o.sym
            and (
                g.kind == o.kind or _digits_agree(g, o)
                or ({g.kind, o.kind} == {"n", "c"} and g.sym in ("-", "\u2212", ","))
            )
        ):
            # (a protected exponent hyphen or the comma of a list of numbers, kind `n`, is the same character
            # as the plain one, kind `c`: it only cannot be inserted or deleted, rule D, C)
            return 0
        if "g" in (g.kind, o.kind) and "n" in (g.kind, o.kind) and (g if g.kind == "g" else o).between:
            gl, nn = (g, o) if g.kind == "g" else (o, g)
            if len(gl.sym) == 1 and gl.sym in _SUPERSCRIPTS and nn.sym == str(_SUPERSCRIPTS.index(gl.sym)):
                # the glyph digit of an exponent and its plain digit: one edit at Text (`x⁻¹`, `x-1`)
                return 1
        if (
            {g.kind, o.kind} == {"g", "c"} and {g.sym, o.sym} == {"\u207b", "-"}
            and (g if g.kind == "g" else o).between
        ):
            # the printed sign of a letter's exponent and the page's hyphen: one edit at Text (`x⁻¹`, `x-1`)
            return 1
        if (
            g.kind == "g" and o.kind == "d" and (o.free or o.touch) and len(g.sym) == 1
            and g.sym in _SUPERSCRIPTS and o.sym == str(_SUPERSCRIPTS.index(g.sym))
        ):
            return 0  # the glyph and the `<sup>` digit are one superscript
        if (
            {g.kind, o.kind} <= {"d", "z"} and len(g.sym) == len(o.sym) == 1
            and (g.sym in _SUBSCRIPTS) != (o.sym in _SUBSCRIPTS)
        ):
            sub, plain = (g.sym, o.sym) if g.sym in _SUBSCRIPTS else (o.sym, g.sym)
            if ord(sub) - 0x2080 == int(plain) if plain.isdigit() else False:
                return 1  # at Text a subscript digit and its plain digit are one edit apart 
        if {g.kind, o.kind} == {"q", "n"} and "space_charged" in rules:
            q, d = (g, o) if g.kind == "q" else (o, g)
            if (
                q.touch and d.touch and len(q.sym) == 2 and q.sym[1:] == d.sym and d.sym.isdigit()
                and q.start and q.end
            ):
                # the digit of a standalone code `kg-1` and the number of `kg 1`: the hyphen is
                # the one edit
                return 0
        if {g.kind, o.kind} == {"q", "d"}:
            q, d = (g, o) if g.kind == "q" else (o, g)
            if (
                len(q.sym) == 2 and q.sym[0] in "-\u2212" and q.sym[1:] == d.sym and d.sym.isdigit()
                and q.start and q.end and not d.free
            ):
                # outside unit context the exponent's digit is a digit of a code (`kg-1`, `kg1`):
                # its hyphen is the one edit
                return 0
        if g.kind == o.kind == "n" and g.sym != o.sym and g.sym.isspace() and o.sym.isspace():
            return 1  # the separator of a digit group in another space (NBSP for ASCII): one edit at Text
        if g.kind == o.kind == "u" and g.sym != o.sym and g.sym[:1] == o.sym[:1] == "^":
            plain = {
                ord(ch): str(i) for i,
                ch in enumerate("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
            }
            if g.sym[1:].translate(plain) == o.sym[1:].translate(plain):
                return 1  # a unit's exponent written as a glyph or as digits: one edit at Text 
        if (
            g.kind == o.kind == "n" and "\u207b" in (g.sym, o.sym)
            and {g.sym, o.sym} - {"\u207b"} <= {"-", "\u2212"}
        ):
            return 1  # the printed form of an exponent sign (`kg⁻¹`, `kg-1`): one edit at Text
        if g.kind == o.kind == "n" and {g.sym, o.sym} == {"-", "\u2212"}:
            # the dash of a unit exponent: hyphen and minus sign are one exponent sign at every point (
            # reference)
            return 0
        # (symmetric:)
        if {g.kind, o.kind} == {"u", "y"} and g.sym == o.sym and not (g if g.kind == "y" else o).words:
            # spec C12: `Total 40 kg` is `Total40kg`: the unit letters of the gold are the letters glued to
            # its digits
            return 0
            # spec C12: `Total 40 kg` is `Total40kg`: the unit letters of the gold are the letters glued to
            # its digits
            return 0
        if g.kind == "c" and o.kind == "x" and (g.sym == o.sym or (o.words and g.sym == o.sym.lower())):
            return 0  # a word of the gold is found in the same letters the page also reads as a unit
        if "p" in (g.kind, o.kind) and {g.kind, o.kind} == {"p", "c"}:
            # the Word reading of a reserved word (spec section 2.5)
            p, c = (g, o) if g.kind == "p" else (o, g)
            if p.sym == c.sym or (p.words and p.sym.lower() == c.sym):
                return 0
            # only one side reads a unit candidate here: its letters are an ordinary edit (F9, C1 needs both
            # sides)
            return 1
        if g.kind == o.kind == "q" and len(g.sym) == 2 and g.sym[::-1] == o.sym and "quantity_spec" in rules:
            return 1  # `$-5` and `-$5` at Text: the order of the two signs is spelling, one edit
        if (
            g.kind == o.kind == "q" and len(g.sym) == 4
            and o.sym in (g.sym[1:] + g.sym[0], g.sym[-1] + g.sym[:-1]) and "quantity_spec" in rules
        ):
            return 1  # `USD-5` and `-USD5` at Text: the same, the sign and the code of an ISO currency
        if (
            {g.kind, o.kind} == {"e", "c"} and {g.sym, o.sym} == {" ", "-"} and not (g.touch or o.touch)
            and "space_charged" in rules
        ):
            # the separator law reaches the exact blank before a number: standalone `kg 1` and
            # `kg-1` (a code, rule D) are one edit apart; a protected exponent hyphen is not this cell
            return 1
        if {g.sym, o.sym} == {"-", " "} and "c" in (g.kind, o.kind) and ({g.kind, o.kind} & {"d", "n"}):
            return 1  # a hyphen between digits and a space stand for each other (`1-2`, `1 2`)
        return INF
    if (
        (g.kind == "s") != (o.kind == "s") and "space_charged" in rules and {g.kind, o.kind} <= {"s", "c"}
        and not (g.sym in _COMPOUND_SEPARATORS and o.sym in _COMPOUND_SEPARATORS and not (g.touch or o.touch))
    ):
        # grid1 L1 (law): a blank and an intra-word hyphen are both separators: separator for separator costs
        # 1; a blank for any other character, or the reverse, costs 2 (delete + insert)
        return INF
    if {g.sym, o.sym} == {"x", "\u0445"} and g.kind == o.kind == "c":
        return 1  # spec v1.5 Q8: at Text the Cyrillic spelling of the operator is one edit
    if g.sym != o.sym and (g.glue or o.glue):
        if g.sym.lower() == o.sym.lower() and "quantity_spec" in rules and (
            not (g.touch or o.touch) or (g.between or o.between) and g.sym.lower() == "x"
        ):
            # a case edit of a glued letter that no digit touches (`1Fs`/`1FS`), or of the operator in `0x1`
            return 1
        return INF
    if g.sym != o.sym and (_enclosed_numeral(g.sym) or _enclosed_numeral(o.sym)):
        # N3 (spec-ref 550f8e1): an enclosed numeral glyph is never substituted by another character
        return INF
    return 0 if g.sym == o.sym else 1


@functools.lru_cache(maxsize=4096)
def _enclosed_numeral(sym: str) -> bool:
    if len(sym) != 1 or sym.isascii() or unicodedata.category(sym) != "No":
        return False
    name = unicodedata.name(sym, "")
    return (
        name.startswith(("CIRCLED DIGIT", "CIRCLED NUMBER", "PARENTHESIZED", "DINGBAT", "DOUBLE CIRCLED"))
        or ("FULL STOP" in name and name.startswith(("DIGIT", "NUMBER")))
    )
