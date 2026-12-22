"""The chain's one substitution cost: what aligning a gold cell with an output cell costs, under the rule
state.

`sub(g, o, space_charged)` is 0 for equal cells, 1 for an ordinary edit and INF where no edit may touch (a
quantity,
a digit of a word, a glued or protected cell). Some substitutions cost what their cells say: the output
blank a raised or lowered run leaves out costs its `role` (1, or 3 for a role change), and a blank for the
character a number gets glued to costs 2, two edits. The search (`chain.search`) prices alignments with it.
"""

from omni_parse_bench.reading import fold
from omni_parse_bench.reading.classes import (
    BULLETS,
    SYMBOL_BULLETS,
    CJK_MAGNITUDES,
    ARITHMETIC_SIGNS,
    COMPOUND_SEPARATORS,
    TIMES_LETTERS,
    DOTLESS_I,
    LIST_SEPS,
    MATH_SIGNS,
    MINUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUBSCRIPT_OTHERS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_OTHERS,
    VOWEL_MARKS,
    SCRIPT_SIGN_MAP,
    script_digit_plain,
    script_digit_sym,
)

from . import equiv
from .cell_build.cell import EXACT, Cell, Cells
from .core import CASED, INF, RANK, WORDS, EDGE_END, EDGE_LEAD, EDGE_LEAD_CELL, EDGE_START
from omni_parse_bench.reading import ucd

GOLD, PAGE = "gold", "page"
_DIGIT_KINDS = frozenset("dnz")


def free_for(side: str, c: Cell) -> bool:
    """Whether the cell `c` costs nothing to leave out of its side's reading: deleted from the claim (`GOLD`)
    or inserted from the page (`PAGE`). The one place that decides a cell's freedom by its side. A blank
    (kind `s`) costs one on both sides unless a law types it optional (`Cell.optional`: a blank beside
    punctuation, a unit or a mark, a site's own blank); every other cell is free as its builder marked it."""
    if c.kind == "s":
        return c.free and c.optional
    return c.free


def _blank(c: Cell) -> bool:
    """Whether the cell is a blank: a space, or a line break within a block (it reads as one)."""
    return c.kind == "s" or (c.kind == "b" and not c.block)


def capital_i_for(side: str, c: Cell) -> bool:
    """Whether the cell `c` is a capital `I` the Words point folded to `i`, as its side reads it: only the
    claim's capital `I` meets the dotless `ı` (the page's is a lower-case `i` that it never meets)."""
    return side == GOLD and c.capital_i


_SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]
_PLAIN_MINUS = frozenset(MINUS_SIGNS[:2])  # `-` and U+2212 `−`
_SCRIPT_GLYPHS = frozenset(
    SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS + SUPERSCRIPT_OTHERS + SUBSCRIPT_OTHERS + "".join(SCRIPT_SIGN_MAP)
)


def script_glyph(ch: str) -> bool:
    """A superscript or subscript glyph (`²`, `⁻`, `₁`): a math span's exponent or index glued to its
    operand."""
    return len(ch) == 1 and ch in _SCRIPT_GLYPHS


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
    if pair == {"c", "d"} and g.sym == o.sym and g.sym in MATH_SIGNS:
        return True  # the sign of a formula's number is the sign the text writes (`x+1`)
    return pair == {"n", "d"} and not (free_for(GOLD, g) or free_for(PAGE, o) or g.up or o.up)


def _raised_is_digit(g: Cell, o: Cell) -> bool:
    """The output's raised digit (a `<sup>` digit, a math script, a glyph; a Mark cell, or the free digit cell
    a raised run is read as) is the gold's digit `g`, in any Unicode `Nd` numeral system."""
    mark = o.sym.removesuffix(_APART)
    return mark == g.sym or script_digit_plain(mark, lowered=False) == g.sym


def _same_raised(g: Cell, o: Cell) -> bool:
    """A superscript glyph of the gold and the output's raised digit (`<sup>2</sup>`, a Mark) are one
    superscript, at every point, in any Unicode `Nd` numeral system."""
    gl, mk = (g, o) if g.kind == "g" else (o, g)
    mark = mk.sym.removesuffix(_APART)
    plain = script_digit_plain(gl.sym, lowered=False)
    return plain is not None and (mark == gl.sym or mark == plain)


def _box_sub(g: Cell, o: Cell) -> int:
    """A box or bare mark against a cell: equal keys cost nothing (every checked box is every checked box; a
    tick and a cross are their own symbols), and anything else is no edit: the state is indivisible."""
    return 0 if g.kind == o.kind == "k" and g.sym == o.sym else INF


_APART = "\x00"  # the comparison key of an `apart` cell: equal only to another apart cell of the same digit


def _vowel_sites_agree(g: str, o: str) -> bool:
    """A gold cluster whose vowel marks (Arabic harakat, Hebrew points) the page leaves out: a vowel mark is
    an
    optional site on the page (docs/scoring/reader.md). Marks present on both must match, and a mark only the
    page has is an extra one: it costs."""
    if any(c in VOWEL_MARKS for c in o) or not any(c in VOWEL_MARKS for c in g):
        return False
    return [c for c in g if c not in VOWEL_MARKS] == list(o)


def _form_digit(c: Cell, gold: bool) -> str | None:
    """The plain digit of a raised or lowered digit cell (a glyph, a lowered digit, a raised digit cell, a
    gold's raised mark), or None: the one place Words reads form (A6)."""
    if c.kind in ("d", "n") and c.up and len(c.sym) == 1 and ucd.isdecimal(c.sym):
        return c.sym
    if c.kind == "z" and ucd.isdecimal(c.sym):
        return c.sym
    if c.kind == "n" and len(c.sym) == 1 and script_digit_plain(c.sym) is not None:
        return script_digit_plain(c.sym)  # a raised or lowered digit of a number, glued to its decimal point
    # a glued run is a digit of its token, a detached one is a token of its own: both fold at Words
    if c.kind in ("z", "g", "c", "m"):
        plain = script_digit_plain(c.sym)
        if plain is None and c.kind == "m" and isinstance(c.sym, str) and ucd.isdecimal(c.sym):
            return c.sym  # a Mark of markup holds its plain digit: the form is the same as the glyph's
        return plain
    return None


def _plain_form(c: Cell, digit: str | None, other: Cell, other_digit: str | None) -> Cell:
    """The cell as its plain digit, of the role of the plain digit it meets (a form that meets a form is a
    number's digit)."""
    if digit is None:
        return c
    if c.kind in ("d", "n") and not c.owned:
        if other.kind == "d" and other.owned:
            return c._replace(up=False)  # the word's digit it meets: only its form folds
        return c._replace(kind="n", up=False)  # a raised digit no word owns is the number's digit
    if c.kind == "d":
        # a letter's or unit's digit keeps its role: only its form folds, against the word's own digit
        return c._replace(up=False) if other.kind in ("d", "z", "g", "m") else c
    if c.owned or (other_digit is not None and other.owned):
        kind = "d"  # the word's digit, in whichever form; a bare number's digit meets it as a word's
    else:
        kind = other.kind if other_digit is None and other.kind in ("d", "n") and other.sym == digit else "n"
    return c._replace(sym=digit, kind=kind, up=False, apart=False)  # at Words the form is gone (A6)


def _as_written(g: Cell, o: Cell) -> bool:
    """Whether the gold's letter as written is the page's letter: the same, or the same under the test's own
    equivalent characters (`args.equiv`)."""
    if g.caps == o.sym:
        return True
    eq = equiv.current()
    return eq is not None and eq.atom(equiv.WORDS, ucd.lower(g.caps)) == eq.atom(
        equiv.WORDS, ucd.lower(str(o.sym))
    )


def _marker_sub(g: Cell, o: Cell) -> int:
    """An item's marker against an item's marker: a symbol bullet is any symbol bullet (the glyph a list is
    drawn with is its style's); a numeral is never edited (A4) and what stands around it, the closer, is a
    symbol, one edit each (`1)` for `1.`); a marker against a letter or a figure is never an edit."""
    if g.kind != o.kind:
        # (a claim's typed symbol meets the bullet a list draws: a list is drawn with one class of symbol;
        # a claim's symbol bullet meets the same symbol the page writes there: one character, one reading)
        if o.kind == "j" and g.kind == "c":
            return 0 if g.sym in SYMBOL_BULLETS and o.sym in BULLETS else INF
        return 0 if g.kind == "j" and o.kind == "c" and g.sym in SYMBOL_BULLETS and o.sym == g.sym else INF
    if g.sym == o.sym:
        return 0
    if g.sym[:1] in SYMBOL_BULLETS and o.sym[:1] in SYMBOL_BULLETS:
        return 0
    gn, on = _numeral(g.sym), _numeral(o.sym)
    if gn is None or on is None or gn[1] != on[1]:
        return INF
    return (gn[0] != on[0]) + (gn[2] != on[2])


def _numeral(sym: str) -> tuple[str, str, str] | None:
    """The opener, the numeral and the closer of a marker (`(1)` is `(`, `1`, `)`), None for a symbol."""
    lo = next((n for n, ch in enumerate(sym) if ucd.isalnum(ch)), None)
    if lo is None:
        return None
    hi = lo
    while hi < len(sym) and ucd.isalnum(sym[hi]):
        hi += 1
    return sym[:lo], sym[lo:hi], sym[hi:]


def _sub_words_prep(g: Cell, o: Cell, space_charged: bool) -> tuple[Cell, Cell, int | None]:
    gk, ok = g.kind, o.kind
    if gk == "j" or ok == "j":
        return g, o, _marker_sub(g, o)
    if (
        ((gk == "c" and ok == "q") or (gk == "q" and ok == "c"))
        and g.sym == o.sym
        and len(g.sym) == 1
        and g.sym in CJK_MAGNITUDES
    ):
        return g, o, 0
    if (
        ((gk == "d" and ok == "m") or (gk == "m" and ok == "d"))
        and space_charged
        and (g if gk == "d" else o).up
        and (o if gk == "d" else g).sym.removesuffix(_APART)
        in (script_digit_sym((g if gk == "d" else o).sym), (g if gk == "d" else o).sym)
    ):
        return g, o, 0
    if (gk == "g" and ok in ("d", "n")) or (ok == "g" and gk in ("d", "n")):
        gl, dg_ = (g, o) if gk == "g" else (o, g)
        if dg_.up != dg_.low and len(gl.sym) in (1, 2):
            form_digit = script_digit_plain(gl.sym, lowered=dg_.low)
            if form_digit is not None and form_digit == dg_.sym:
                return g, o, 0
    if (
        ((gk == "c" and ok in ("g", "z")) or (ok == "c" and gk in ("g", "z")))
        and g.sym == o.sym
        and len(g.sym) == 1
        and script_glyph(g.sym)
        and space_charged
    ):
        return g, o, 0
    words_rank = RANK[WORDS]
    if g.point == words_rank or o.point == words_rank:
        if gk == "g" and g.sym in SCRIPT_SIGN_MAP and not g.sgn:
            g = g._replace(sym=SCRIPT_SIGN_MAP[g.sym], kind="n")
            gk = "n"
        if ok == "g" and o.sym in SCRIPT_SIGN_MAP and not o.sgn:
            o = o._replace(sym=SCRIPT_SIGN_MAP[o.sym], kind="n")
            ok = "n"
        dg = (
            None
            if (gk == "c" and type(g.sym) is str and g.sym.isascii())
            or gk not in ("d", "n", "z", "g", "c", "m")
            else _form_digit(g, True)
        )
        do = (
            None
            if (ok == "c" and type(o.sym) is str and o.sym.isascii())
            or ok not in ("d", "n", "z", "g", "c", "m")
            else _form_digit(o, False)
        )
        if dg is not None or do is not None:
            g, o = _plain_form(g, dg, o, do), _plain_form(o, do, g, dg)
            gk, ok = g.kind, o.kind
    if (
        g.point != words_rank
        and o.point != words_rank
        and gk in _DIGIT_KINDS
        and ok in _DIGIT_KINDS
        and (g.up != o.up or (gk == "z" or g.low) != (ok == "z" or o.low))
    ):
        # Digit script-level edit costs INF outside Words
        # (laws.md#cased-keeps-character-case-while-folded-folds-it,
        # #a-format-attribute-is-not-part-of-a-cells-identity,
        # #atomic-quantities-never-change-under-an-edit; A4/A6).
        return g, o, INF
    if gk == "n" and ok == "n" and g.sym == " " and g.glue and o.seam:
        return g, o, INF
    return g, o, None


def _sub_char_and_space(g: Cell, o: Cell) -> int | None:
    gk, ok = g.kind, o.kind
    if gk == "c" and ok == "c":
        if g.sym != o.sym and (g.caps or g.sym) == (o.caps or o.sym):
            return 0
        if (isinstance(g.sym, equiv.Mapped) or isinstance(o.sym, equiv.Mapped)) and g.sym == o.sym:
            return 0
        if g.caps and not (o.caps or o.apart or g.apart) and _as_written(g, o) and g.sym == ucd.lower(g.caps):
            return 0
        if o.caps and not (g.caps or o.apart or g.apart) and g.sym == o.caps and o.sym == ucd.lower(o.caps):
            return 0
        if not (g.caps or g.apart or o.apart or g.glue or o.glue):
            gs, os_ = g.sym, o.sym
            if gs == os_:
                return 0
            if type(gs) is str and type(os_) is str:
                if (gs == DOTLESS_I and os_ == "i" and o.caps == "I") or (
                    gs == "i" and capital_i_for(GOLD, g) and os_ == DOTLESS_I
                ):
                    return 0
                if fold.is_enclosed_numeral(gs) or fold.is_enclosed_numeral(os_):
                    return INF
                if _vowel_sites_agree(gs, os_):
                    return 0
            return 1
        if not (g.glue or o.glue) and (
            (g.sym == DOTLESS_I and o.sym == "i" and o.caps == "I")
            or (g.sym == "i" and capital_i_for(GOLD, g) and o.sym == DOTLESS_I)
        ):
            return 0
    elif gk == "s" and ok == "s" and not (g.apart or o.apart or g.glue or o.glue):
        return o.role if o.role else (0 if g.sym == o.sym else 1)
    return None


def _sub_script_digits(g: Cell, o: Cell, space_charged: bool, keeps_form: bool) -> int | None:
    if (
        not keeps_form
        and g.kind in ("d", "z")
        and o.kind == "m"
        and space_charged
        and ucd.isdecimal(g.sym)
        and (g.sym == o.sym or script_digit_plain(o.sym, lowered=False) == g.sym)
    ):
        return 0 if o.cont else 1
    if (
        not keeps_form
        and g.kind == "n"
        and o.owned
        and g.start
        and not g.touch
        and ucd.isdecimal(g.sym)
        and len(g.sym) == 1
        and space_charged
        and _raised_is_digit(g, o)
    ):
        return 1
    if (
        not keeps_form
        and g.kind == "m"
        and o.kind == "d"
        and space_charged
        and g.cont
        and ucd.isdecimal(o.sym)
        and (g.sym == o.sym or script_digit_plain(g.sym, lowered=False) == o.sym)
    ):
        return 0
    if (
        not keeps_form
        and g.kind == "n"
        and o.kind in ("d", "m")
        and (free_for(PAGE, o) or o.kind == "m")
        and g.touch
        and g.sym == o.sym
        and ucd.isdigit(g.sym)
        and space_charged
    ):
        return 0 if o.kind == "d" else (0 if o.cont else 1)
    if (
        g.kind == "n"
        and o.kind == "z"
        and ucd.isdecimal(g.sym)
        and space_charged
        and (
            (o.sym == g.sym and (g.touch or o.touch))
            or (g.touch and script_digit_plain(o.sym, lowered=True) == g.sym)
        )
    ):
        return 0 if o.sym == g.sym else 1
    if (
        g.kind == "z"
        and o.kind == "n"
        and o.start
        and ucd.isdecimal(o.sym)
        and len(o.sym) == 1
        and space_charged
        and (g.sym == o.sym or script_digit_plain(g.sym, lowered=True) == o.sym)
    ):
        return 0 if g.sym == o.sym else INF
    return None


def _sub_script_and_mark(g: Cell, o: Cell, space_charged: bool) -> int | None:
    keeps_form = RANK[CASED] in (g.point, o.point)
    early = _sub_script_digits(g, o, space_charged, keeps_form)
    if early is not None:
        return early
    if g.kind == o.kind == "q" and g.sym == o.sym and g.between != o.between and g.sym[:1] in MINUS_SIGNS:
        return INF
    if {g.kind, o.kind} == {"g", "m"} and space_charged and _same_raised(g, o):
        return 0
    if (
        {g.kind, o.kind} in ({"s", "y"}, {"e", "y"})
        and (g if g.kind == "y" else o).between
        and (g if g.kind == "y" else o).touch
        and space_charged
    ):
        return 2
    if (
        g.kind == "c"
        and o.kind == "m"
        and o.touch
        and g.sym == o.sym
        and space_charged
        and not (keeps_form and o.up)
    ):
        return 0 if free_for(PAGE, o) else 1
    if {g.kind, o.kind} == {"m", "z"} and space_charged:
        m, z = (g, o) if g.kind == "m" else (o, g)
        if script_digit_plain(m.sym, lowered=False) == z.sym or m.sym == z.sym:
            return 1
    if g.kind == "m" or o.kind == "m":
        if (
            g.kind == o.kind
            and g.sym == o.sym
            and g.up != o.up
            and g.sym not in ARITHMETIC_SIGNS
            and RANK[CASED] in (g.point, o.point)
        ):
            return INF
        return 0 if g.kind == o.kind and g.sym == o.sym else INF
    return None


def _sub_exact_qty_unit(g: Cell, o: Cell, space_charged: bool) -> int | None:
    if {g.kind, o.kind} == {"q", "n"} and space_charged:
        q, d = (g, o) if g.kind == "q" else (o, g)
        if (
            q.touch
            and d.touch
            and len(q.sym) == 2
            and q.sym[1:] == d.sym
            and ucd.isdigit(d.sym)
            and q.start
            and q.end
        ):
            return 0
    if {g.kind, o.kind} == {"q", "d"}:
        q, d = (g, o) if g.kind == "q" else (o, g)
        if (
            len(q.sym) == 2
            and q.sym[0] in MINUS_SIGNS
            and q.sym[1:] == d.sym
            and ucd.isdigit(d.sym)
            and q.start
            and q.end
            and not free_for(GOLD if d is g else PAGE, d)
            and q.touch
        ):
            return 0
    if g.kind == o.kind == "n" and g.sym != o.sym and ucd.isspace(g.sym) and ucd.isspace(o.sym):
        return 1
    if g.kind == o.kind == "u" and g.sym != o.sym and g.sym[:1] == o.sym[:1] == "^":
        if fold.from_raised_digits(g.sym[1:]) == fold.from_raised_digits(o.sym[1:]):
            return 1
    if (
        g.kind == o.kind == "n"
        and _SUP_MINUS in (g.sym, o.sym)
        and {g.sym, o.sym} - {_SUP_MINUS} <= _PLAIN_MINUS
    ):
        return 1
    if g.kind == o.kind == "n" and {g.sym, o.sym} == _PLAIN_MINUS:
        return 0
    if {g.kind, o.kind} == {"u", "y"} and g.sym == o.sym and not (g if g.kind == "y" else o).words:
        return 0
    if g.kind == "c" and o.kind == "x" and (g.sym == o.sym or (o.words and g.sym == ucd.lower(o.sym))):
        return 0
    if "p" in (g.kind, o.kind) and {g.kind, o.kind} == {"p", "c"}:
        p, c = (g, o) if g.kind == "p" else (o, g)
        if p.sym == c.sym or (p.words and ucd.lower(p.sym) == c.sym):
            return 0
        return 1
    return None


def _sub_exact(g: Cell, o: Cell, space_charged: bool) -> int:
    if {g.kind, o.kind} == {"z", "g"} and g.sym == o.sym and len(g.sym) == 1:
        return 0
    if g.sym == o.sym and (
        (g.kind == o.kind and not (g.kind == "d" and g.up != o.up and g.start != o.start))
        or _digits_agree(g, o)
        or ({g.kind, o.kind} == {"n", "c"} and g.sym in LIST_SEPS)
        or ({g.kind, o.kind} == {"n", "g"} and g.sym in _PLAIN_MINUS)
    ):
        return 0
    if (
        {g.kind, o.kind} == {"g", "c"}
        and {g.sym, o.sym} == {_SUP_MINUS, "-"}
        and (g if g.kind == "g" else o).between
    ):
        return 1
    if (
        g.kind == "g"
        and o.kind == "d"
        and (free_for(PAGE, o) or o.touch)
        and len(g.sym) == 1
        and g.sym in SUPERSCRIPT_DIGITS
        and o.sym == str(SUPERSCRIPT_DIGITS.index(g.sym))
    ):
        return 0
    if {g.kind, o.kind} in ({"g", "d"}, {"g", "n"}):
        gl, pl = (g, o) if g.kind == "g" else (o, g)
        if len(pl.sym) == 1 and script_digit_plain(gl.sym) == pl.sym:
            return INF
    early = _sub_exact_qty_unit(g, o, space_charged)
    if early is not None:
        return early
    if g.kind == o.kind == "q" and len(g.sym) == 2 and g.sym[::-1] == o.sym:
        return 1
    if (
        g.kind == o.kind == "q"
        and len(g.sym) == 4
        and o.sym in (g.sym[1:] + g.sym[0], g.sym[-1] + g.sym[:-1])
    ):
        return 1
    if (
        {g.kind, o.kind} == {"e", "c"}
        and {g.sym, o.sym} == {" ", "-"}
        and not (g.touch or o.touch)
        and space_charged
    ):
        return 1
    if {g.sym, o.sym} == {"-", " "} and "c" in (g.kind, o.kind) and ({g.kind, o.kind} & {"d", "n"}):
        return 1
    return INF


def _sub_tail(g: Cell, o: Cell, space_charged: bool) -> int:
    if (
        _blank(g) != _blank(o)
        and space_charged
        and {g.kind, o.kind} <= {"s", "b", "c"}
        and not (g.sym in COMPOUND_SEPARATORS and o.sym in COMPOUND_SEPARATORS and not (g.touch or o.touch))
    ):
        return INF
    if {g.sym, o.sym} == {"x", TIMES_LETTERS[3]} and g.kind == o.kind == "c":
        return 1
    if g.kind == o.kind == "c" and g.glue != o.glue and (
        (not g.glue and g.caps and g.caps == o.sym)
        or (g.glue and o.caps and o.caps == g.sym)
        or (
            RANK[WORDS] in (g.point, o.point)
            and ucd.isalpha(g.sym)
            and ucd.isalpha(o.sym)
            and ucd.lower(g.sym) == ucd.lower(o.sym)
        )
    ):
        return 0
    if (
        g.kind == o.kind == "c"
        and not g.glue
        and o.glue
        and o.touch
        and ucd.isalpha(g.sym)
        and ucd.isalpha(o.sym)
    ):
        if RANK[WORDS] in (g.point, o.point):
            return (
                0
                if (
                    ucd.lower(g.sym) == ucd.lower(o.sym)
                    or (g.sym == DOTLESS_I and o.sym == "i" and o.caps == "I")
                    or (g.sym == "i" and capital_i_for(GOLD, g) and o.sym == DOTLESS_I)
                )
                else 1
            )
        return sub(g, o._replace(glue=False, touch=False), space_charged)
    if (
        g.kind == o.kind == "c"
        and g.glue
        and g.touch
        and (g.bond or g.lead)
        and not o.glue
        and ucd.isalpha(g.sym)
        and ucd.isalpha(o.sym)
        and RANK[WORDS] in (g.point, o.point)
        and ucd.lower(g.sym) == ucd.lower(o.sym)
    ):
        return 0
    if g.sym != o.sym and (g.glue or o.glue):
        if (
            ucd.lower(g.sym) == ucd.lower(o.sym)
            and (not (g.touch or o.touch) or (g.between or o.between) and ucd.lower(g.sym) == "x")
        ):
            return 1
        return INF
    if g.sym != o.sym and (fold.is_enclosed_numeral(g.sym) or fold.is_enclosed_numeral(o.sym)):
        return INF
    return 0 if g.sym == o.sym else 1


def sub(g: Cell, o: Cell, space_charged: bool = True) -> int:
    gk, ok = g.kind, o.kind
    if gk == "c":
        if ok == "c":
            if not (g.caps or o.caps or g.apart or o.apart or g.glue or o.glue):
                gs, os_ = g.sym, o.sym
                if type(gs) is str and type(os_) is str:
                    if gs == os_:
                        return 0
                    if gs.isascii() and os_.isascii():
                        return 1
        elif ok == "n":
            gs, os_ = g.sym, o.sym
            if (
                type(gs) is str
                and type(os_) is str
                and gs != os_
                and gs != "-"
                and os_ != "-"
                and gs.isascii()
                and os_.isascii()
            ):
                return INF
        elif ok == "j":
            return _marker_sub(g, o)
    elif gk == "n":
        if ok == "c":
            gs, os_ = g.sym, o.sym
            if (
                type(gs) is str
                and type(os_) is str
                and gs != os_
                and gs != "-"
                and os_ != "-"
                and gs.isascii()
                and os_.isascii()
            ):
                return INF
        elif ok == "n":
            if not (
                g.up or o.up or g.low or o.low or g.apart or o.apart
                or g.glue or o.glue or g.seam or o.seam
            ):
                gs, os_ = g.sym, o.sym
                if type(gs) is str and type(os_) is str and gs.isascii() and os_.isascii():
                    return 0 if gs == os_ else INF
        elif ok == "j":
            return INF
    elif gk == "s" and ok == "s":
        return o.role if o.role else (0 if g.sym == o.sym else 1)
    elif gk == "j" or ok == "j":
        return _marker_sub(g, o)
    g, o, early = _sub_words_prep(g, o, space_charged)
    if early is not None:
        return early
    early = _sub_char_and_space(g, o)
    if early is not None:
        return early
    if (
        {g.kind, o.kind} == {"n", "c"}
        and (isinstance(g.sym, equiv.Mapped) or isinstance(o.sym, equiv.Mapped))
        and g.sym == o.sym
        and equiv.punctuation(str(g.sym))
    ):
        return 0
    if g.kind != o.kind and (isinstance(g.sym, equiv.Mapped) or isinstance(o.sym, equiv.Mapped)):
        g, o = g._replace(sym=equiv.spelled(g.sym)), o._replace(sym=equiv.spelled(o.sym))
    if g.apart or o.apart:
        g = g._replace(sym=g.sym + _APART, apart=False) if g.apart else g
        o = o._replace(sym=o.sym + _APART, apart=False) if o.apart else o
    if g.kind == "k" or o.kind == "k":
        return _box_sub(g, o)
    if g.kind == "s" and o.kind == "s" and o.role:
        return o.role
    early = _sub_script_and_mark(g, o, space_charged)
    if early is not None:
        return early
    if (g.kind == "e" and o.kind in ("s", "b")) or (g.kind == "s" and o.kind == "e"):
        return 0
    if g.kind == "e" and g.sym == " " and o.kind == "n" and o.sym == " ":
        return 0
    if g.kind == "s" and g.sym == " " and o.kind == "n" and o.sym == " " and space_charged:
        return 0
    if g.kind == "n" and g.sym == " " and o.kind == "s" and o.sym == " " and not o.seam:
        return 0
    if "u" in (g.kind, o.kind) and {g.kind, o.kind} & {"c", "d"}:
        un, pl = (g, o) if g.kind == "u" else (o, g)
        if pl.kind == "d" and un.sym[:1] == "^" and un.sym[1:] == pl.sym:
            return 0
        glued = pl.glue or not pl.end
        if pl.kind == "c" and un.sym[:1] != "^" and un.exp and glued and ucd.lower(un.sym) == pl.sym:
            return 0
    if g.kind == "o" or o.kind == "o":
        return 0 if g.kind == o.kind == "o" else INF
    if g.kind in EXACT or o.kind in EXACT:
        return _sub_exact(g, o, space_charged)
    return _sub_tail(g, o, space_charged)


_ZERO_BUNDLE = (0, 0)
_tuple_new = tuple.__new__
assert (
    len(Cell._fields) == 35
    and Cell._fields[2] == "tok"
    and Cell._fields[6] == "group"
    and Cell._fields[14] == "bundle"
    and Cell._fields[15] == "block"
    and Cell._fields[21] == "num_edge"
    and Cell._fields[24] == "tail"
)


def cost_key(c: Cell) -> Cell:
    """`c` with the positional fields `sub` never reads zeroed out: two cells with the same `cost_key`
    have the same `sub` against every cell and rule set."""
    return _tuple_new(
        Cell,
        (
            c[0], c[1], 0, c[3], c[4], c[5], 0,
            c[7], c[8], c[9], c[10], c[11], c[12], c[13],
            _ZERO_BUNDLE, False,
            c[16], c[17], c[18], c[19], c[20], 0,
            c[22], c[23], False,
            c[25], c[26], c[27], c[28], c[29], c[30], c[31], c[32], c[33], c[34],
        ),
    )


def anchor_equal(g: Cell, o: Cell, space_charged: bool = True) -> bool:
    """Whether gold cell `g` and output cell `o` are equal at cost 0 under `rules`: the one equality
    predicate shared between the edit distance (`sub`), anchor slicing (`search`) and
    format context alignment (`format_marks`)."""
    return sub(g, o, space_charged) == 0


def open_edges(b: list[Cell], level: int) -> list[Cell]:
    """The page's cells as a claim of `level` (`claim_number_edges`) reads them: a number's first and last
    cell open a window, and the cells in front of a trailing currency's last group are free to leave out.
    Same cells in the same places; only these flags differ."""
    if not level:
        return b
    from .readings import PAGE_RUN

    page = PAGE_RUN.get()
    if page is not None:
        key = ("open_edges", id(b), level)
        cached = page.get(key)
        if cached is not None:
            return cached
    has_edge = any(c.num_edge for c in b)
    if not has_edge:
        res = b
    else:
        out = [
            c._replace(
                start=c.start or bool(level & EDGE_START and c.num_edge & 1),
                end=c.end or bool(level & EDGE_END and c.num_edge & 2),
                free=c.free or bool(level & EDGE_LEAD and c.num_edge & EDGE_LEAD_CELL),
                optional=c.optional
                or bool(level & EDGE_LEAD and c.num_edge & EDGE_LEAD_CELL and c.kind == "s"),
            )
            if c.num_edge
            else c
            for c in b
        ]
        res = Cells(out, getattr(b, "forks", ()))
    if page is not None:
        page.setdefault("_refs", {})[id(b)] = b
        page[key] = res
    return res
