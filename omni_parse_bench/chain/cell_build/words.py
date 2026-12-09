"""Words and symbols in the chain's cells: the cell of a word or a symbol, script and Unicode classes,
dash and code flags, and the bundles of a gold's words.
"""

from __future__ import annotations

import collections
import unicodedata

import regex

from ...math import quantity
from ...reading import normalize, reader
from ..core import _MATH_SIGNS, _SUBSCRIPTS, _SUPERSCRIPTS, EXACT, RANK, TEXT, WORDS, Cell, CellContext
from ...reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from .. import equiv
from .exponents import closing_bracket_base, exp_context
from .lists import in_math_bracket
from .raised import no_alnum_or_raised, raised_run, sup_digits
from .units import between_digits, signed_after_unit
from .roles import glued, inside_word, sign_of_word
from .spacing import BULLETS, block_wrap


_EDGE_SIGNS = frozenset("-:‐‑")
def _cap_edge(parts: list[str], s: int) -> bool:
    """Whether the `-` or `:` at cluster `s` of a word is an edge: the part on each side begins with an
    upper-case letter, or the part before it is one upper-case letter or an all-caps run."""
    if parts[s] not in _EDGE_SIGNS or s == 0 or s == len(parts) - 1:
        return False
    lo = s
    while lo > 0 and parts[lo - 1] not in _EDGE_SIGNS:
        lo -= 1
    hi = s + 1
    while hi < len(parts) and parts[hi] not in _EDGE_SIGNS:
        hi += 1
    left, right = "".join(parts[lo:s]), "".join(parts[s + 1:hi])
    if not left or not right:
        return False
    if left[0].isupper() and right[0].isupper():
        return True
    letters = [c for c in left if c.isalpha()]
    return bool(letters) and left[0].isupper() and all(c.isupper() for c in letters)


_POINT_OF = {r: p for p, r in RANK.items()}


def symbol_cells(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    t: Token,
    inside: list[bool] | None,
    group: int,
    signed: list[int],
) -> None:
    """The cells of an ordinary token (a word, symbol, mark or math span): one per grapheme cluster, with the
    case, dash, digit, script and bullet rules."""
    tokens, pieces, gold, rules, r, cased, free_marks = (
        ctx.tokens, ctx.pieces, ctx.gold, ctx.rules, ctx.r, ctx.cased, ctx.free_marks
    )
    word = t.cls == WORD
    # the test's own equivalent letters (args.equiv), read after the point's fold and the role
    eq = equiv.current() if r >= RANK[TEXT] else None
    body = t.canon if t.cls in (QTY, MATH) else t.text
    parts = _CLUSTER.findall(body)
    edges = "word_edges" in rules
    glue = "glue_edges" in rules and word
    wrap_edge = "wrap_edge" in rules and edges
    kind = "m" if t.cls == MARK else "c"  # a mark equals only a mark, never a letter or a quantity
    if inside is not None and t.cls == SYM and body == "," and (inside[i] or in_math_bracket(inside, i, t)):
        kind = "l"  # a list comma: it does not split the digits around it (`(1, 2)`)
    for j, c in enumerate(parts):
        first = j == 0 or not edges or (glue and glued(parts[j - 1], parts[j]))
        last = j == len(parts) - 1 or not edges or (glue and glued(parts[j], parts[j + 1]))
        if wrap_edge and word:  # a word wrapped at a hyphen is inside its word: no edge at the wrap
            first = first and not (j == 0 and i > 0 and tokens[i - 1].cls == WRAP)
            nxt = tokens[i + 1].cls if i + 1 < len(tokens) else ""
            last = last and not (j == len(parts) - 1 and nxt == WRAP)
            # a word wrapped at a block end (`hydro-</p><p>gen`) is as inside its word
            if "space_charged" in rules:
                first = first and not (j == 0 and block_wrap(tokens, i - 3))
                last = last and not (j == len(parts) - 1 and block_wrap(tokens, i))
        if edges and word and not gold and "space_charged" in rules:
            # an inner hyphen or colon is a word edge only between capitalized parts or after a capital or an
            # all-caps run (`Art-Surgeon`, `U-Direktur`, `ABC-Report`); a lower-case
            # compound (`non-toxic`) and a line-end wrap stay joined
            if j + 1 < len(parts) - 1 and _cap_edge(parts, j + 1):
                last = True
            if j > 1 and _cap_edge(parts, j - 1):
                first = True
        if (
            wrap_edge and t.cls == SYM and not gold and "space_charged" in rules
            and block_wrap(tokens, i - 1)
        ):
            # no window starts at the hyphen of that wrap; one may end after it (M22b: a gold that ends in the
            # hyphen)
            first = False
        if r >= RANK[WORDS] and word:
            c = "".join(lower(x) for x in c) if len(c) > 1 else lower(c)
            if "final_sigma" in rules and c == "ς":
                c = "σ"  # the capital has one lower case: ΚΟΣΜΟΣ is κοσμος
        if (
            cased and t.cls == SYM and c in "\u2212\u2010\u2011\u2012\u2013\u2014\u2015\ufe63\uff0d"
            and "quantity_spec" in rules
        ):
            c = "-"  # the dash variants are one dash at Cased/Words outside a Sign role
        if r >= RANK[WORDS] and t.cls == SYM and c in ("X", "\u0425") and "quantity_spec" in rules:
            c = "x"  # S1: the dimension operator `X` (Latin or Cyrillic) is the `x` at Words
        if cased and t.cls == SYM and c == "х" and "quantity_spec" in rules:
            # the Cyrillic х between numbers is the dimension operator, an x at Cased
            c = "x"
        digit = word and "digit_exact" in rules and (c[:1].isdigit() or sign_of_word(parts, j))
        if (  # the decimal point inside a word between digits is one of the word's digits (`Summe1.240`)
            word
            and "quantity_spec" in rules
            and c in ".,"
            and 0 < j < len(parts) - 1
            and parts[j - 1][:1].isdigit()
            and parts[j + 1][:1].isdigit()
        ):
            digit = True
        if (  # the sign before a digit inside a formula is part of the number: `x^-2` is not `x^2`
            t.cls == SYM
            and "quantity_spec" in rules
            and (
                tokens[i].cls == MATH or tokens[i].math
                or (
                    i > 0 and tokens[i - 1].text[-1:] in ("^", "_") and tokens[i - 1].cls in (SYM, WORD)
                    and tokens[i - 1].end == t.start
                )
            )
            and c in _MATH_SIGNS
            and x + 1 < len(pieces)
            and (pieces[x + 1][1].canon[:1].isdigit() or pieces[x + 1][1].text[:1].isdigit())
            and (pieces[x + 1][0] == i or (tokens[i].cls != MATH and pieces[x + 1][1].start == t.end))
        ):
            digit = True
            signed.append(len(out) + 1)
        # the dash of a unit exponent (`kg-1`) is part of the exponent it signs: an exact cell
        if (
            t.cls == SYM
            and "quantity_spec" in rules
            and c in ("-", "\u2212", "\u207b")
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == QTY
            and tokens[i + 1].canon[:1] == "-"
            and tokens[i + 1].text[:1] != "-"
            and tokens[i + 1].start == t.end
        ):
            if (
                i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start
                or tokens[i - 1].text not in quantity.UNITS or exp_context(tokens, i)
            ):
                kind = "n"
        # a subscript digit after a letter is a digit of the word, `CO₂` is `CO2` from Cased
        # on
        if (
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUBSCRIPTS
            and x > 0
            and (
                _index_base(pieces[x - 1][1], _SUBSCRIPTS, t)
                or closing_bracket_base(tokens, pieces[x - 1][0], t)
            )
        ):
            kind = "z"  # a subscript digit: equal to the plain digit of a word, never a bare number's witness
            first = False
            if cased:
                c = str(ord(c) - 0x2080)
        if (  # a superscript digit glyph after a letter is the superscript, `m²` is not `m2`
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUPERSCRIPTS
            and x > 0
            and _index_base(pieces[x - 1][1], _SUPERSCRIPTS, t)
        ):
            kind, first = "g", False
            if (
                "space_charged" in rules and not gold and pieces[x - 1][1].cls == WORD
                and pieces[x - 1][1].text not in quantity.UNITS
            ):
                # only a listed unit's raised digit is its exponent; after any other word it is a
                # Mark (`P⁹`)
                kind, first = "m", True
        # exponent rule: a raised or lowered glyph inside a word, on a digit or other non-letter base, is
        # printed, never flattened
        if (
            word
            and "quantity_spec" in rules
            and c in _SUBSCRIPTS + _SUPERSCRIPTS
            and j > 0
            and _word_script_base(parts, j) is False
        ):
            kind, digit, first = "g", False, False
        bullet = (
            cased
            and t.cls == SYM
            and c in BULLETS
            and "bullet_free" in rules
            and (
                i == 0
                or tokens[i - 1].cls == BREAK
                or (tokens[i - 1].cls == SPACE and tokens[i - 1].soft)
                or (not gold and tokens[i - 1].line != t.line)
            )
        )  # a bullet that starts a line (of the page or the gold; after a source newline too) is free
        if kind == "m" and c.isspace() and "quantity_spec" in rules:
            c = " "  # a no-break space inside a citation Mark is a space
            bullet = bullet or cased  # the spaces of a citation Mark are free at Cased/Words
        # an output-only Mark at a token edge is free at every point
        edge_mark = (
            not gold and kind == "m" and {"marks_free", "space_charged", "quantity_spec"} <= rules
            and ("sup" in t.markup or t.text.isdigit()) and not inside_word(tokens, i)
        )
        if t.cls == MARK and "quantity_spec" in rules and _isotope_mass(tokens, i):
            # the mass number of an isotope (`¹⁴C`, `<sup>14</sup>C`) is part of the formula, one form in
            # glyphs and in a `<sup>`: exact digits, never a free footnote mark
            c, kind, bullet, edge_mark, first = c.translate(_SUP_OF_DIGIT), "g", False, False, j == 0
        lone = False
        if t.cls in (SYM, MATH) and (box := c.translate(_BOX_CELLS)) in ("☒", "☐", "✓", "✗") and len(c) == 1:
            c, kind, digit, bullet = box, "k", False, False  # a box: its state is indivisible
        elif not gold and t.cls in (SYM, WORD) and t.text in ("X", "×") and _lone_mark(tokens, i):
            lone = True
        if (
            eq is not None and kind == "c" and not digit
            # a letter of a Word, or a punctuation mark that is a Sym token of its own (`l·l` keeps its dot)
            and (
                word and not equiv.punctuation(c)
                or t.cls == SYM and len(parts) == 1 and equiv.punctuation(c)
            )
            and (rep := eq.atom(_POINT_OF[r], c)) != c
        ):
            # an ordinary letter or punctuation mark, after its fold and its role (args.equiv)
            c = equiv.Mapped(rep, c)
        out.append(
            Cell(
                c,
                "d" if digit else kind,
                i,
                first,
                last,
                bullet or (free_marks and kind == "m") or edge_mark,
                group,
                lone=lone,
            )
        )


_BOX_CELLS = normalize._MARKED_BOXES


_SUP_OF_DIGIT = str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
_SUP_GLYPH_DIGITS = frozenset("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")


def _isotope_mass(tokens: list[Token], i: int) -> bool:
    """A raised run of one to three digits glued to the front of a capitalized element symbol, at the start of
    the text or after a blank or a bracket (`¹⁴C`, `<sup>235</sup>U`): an isotope's mass number."""
    t = tokens[i]
    digits = all(ch.isdecimal() and ch.isascii() or ch in _SUP_GLYPH_DIGITS for ch in t.text)
    if not (1 <= len(t.text) <= 3 and digits):
        return False
    if i + 1 >= len(tokens) or tokens[i + 1].cls != WORD or tokens[i + 1].start != t.end:
        return False
    if not tokens[i + 1].text[:1].isupper():
        return False
    if i > 0 and tokens[i - 1].end == t.start and tokens[i - 1].cls in (WORD, QTY):
        return False  # a footnote mark after a word or a number
    return True


def _lone_mark(tokens: list[Token], i: int) -> bool:
    """An X or × standing by itself: no letter or digit glued to it, and a × not between two operands
    (`2 × 3`)."""
    t = tokens[i]
    prev = next((tokens[k] for k in range(i - 1, -1, -1) if tokens[k].cls not in (SPACE,)), None)
    nxt = next((tokens[k] for k in range(i + 1, len(tokens)) if tokens[k].cls not in (SPACE,)), None)
    if (prev is not None and prev.cls in CONTENT and prev.end == t.start) or (
        nxt is not None and nxt.cls in CONTENT and nxt.start == t.end
    ):
        return False
    if t.text == "×":
        def operand(u: Token | None) -> bool:
            return u is not None and u.cls in (QTY, MATH) or (u is not None and u.text[:1].isdigit())
        if operand(prev) and operand(nxt):
            return False
    return True


def _latin_letter(ch: str) -> bool:
    """A Latin letter: the merge `pH₂` of a word and a Code is a role change inside one script (a Cyrillic
    word before `H₂O`, or the end of a math span, is no such word)."""
    return bool(ch) and ch.isalpha() and unicodedata.name(ch, "").startswith("LATIN")


def _dash_and_code_flags(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """ and grid1 L3: dash and standalone-code cell flags."""
    if "space_charged" in rules and "quantity_spec" in rules:
        # an en or em dash is no separator: its cell, read as `-`, is flagged so the separator
        # law leaves it out
        for x, c in enumerate(out):
            if c.kind == "c" and c.sym == "-" and "typo_dash" in tokens[c.tok].markup:
                out[x] = c._replace(touch=True)
        # `kg-1` standing alone is a code (rule D): the exponent-like Number's digit is the code's
        # digit, the hyphen a separator; flagged here so the digit and `kg 1`'s agree
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if (
                c.kind == "q" and c.sym[:1] in ("-", "\u2212") and t.cls == QTY
                and t.text[:1] not in ("-", "\u2212") and x > 0 and out[x - 1].kind == "c"
                and out[x - 1].sym in ("-", "\u2212") and out[x - 1].tok == c.tok - 1
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
        # the one digit after a standalone word and a blank (`kg 1`): the digit the code `kg-1`
        # can be read as
        for x, c in enumerate(out):
            if (
                c.kind == "n" and c.start and c.end and len(c.sym) == 1 and c.sym.isdigit() and x > 0
                and out[x - 1].sym == " " and out[x - 1].kind in ("e", "s") and c.tok >= 2
                and tokens[c.tok - 1].cls == SPACE and tokens[c.tok].cls == QTY
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
            elif (gold and c.kind == "n" and len(c.sym) == 1 and c.sym.isdigit() and c.tok >= 2
                    and tokens[c.tok].cls == QTY and tokens[c.tok].text.isdigit()
                    and len(tokens[c.tok].text) <= 3
                  and tokens[c.tok - 1].cls == SPACE and _standalone_word(tokens, c.tok - 2)):
                # the digits of a short run after a word and a blank (`p 12`) meet a raised run as
                # the one digit does
                out[x] = c._replace(touch=True)
        if not gold:
            # grid1 L3: a digit glued after a dash continues the token (`B−5`, `m-5`): no window ends at the
            # dash
            for x, c in enumerate(out):
                if c.kind == "c" and c.sym in ("-", "\u2212") and c.end and c.tok + 1 < len(tokens):
                    t, nxt = tokens[c.tok], tokens[c.tok + 1]
                    if (
                        t.cls == SYM and nxt.start == t.end and nxt.cls == QTY and nxt.text[:1].isdigit()
                        and (x + 1 == len(out) or out[x + 1].tok != c.tok)
                    ):
                        out[x] = c._replace(end=False)


def _bounds_words(ch: str) -> bool:
    """An opening or closing bracket or quote (`( [ { « » ) ] }`, the quotation marks, the curly and
    full-width ones): it bounds a word in every script, as it does in Latin (law `bracket_bounds`)."""
    return unicodedata.category(ch) in ("Ps", "Pe", "Pi", "Pf") or ch in "\"'"


def _phrase_script_starts(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L2: a window never opens at a phrase-script cluster glued to a spaced script's character or a
    sign (: the seam between two unspaced scripts is no boundary)."""
    if not gold and "space_charged" in rules:
        # grid1 L2: a window never opens at a phrase-script cluster glued to another script's character (`Bព្`,
        # `-ါင`): the page's extra character is an insertion
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if c.start and c.tok > 0 and (x == 0 or out[x - 1].tok != c.tok) and not c.sym.isspace():
                prev = tokens[c.tok - 1]
                if (
                    prev.end == t.start and prev.cls not in (SPACE, BREAK, MARK) and prev.text
                    and not (prev.markup & {"sup", "sub"})  # a raised run keeps its Mark role
                    and reader.script_class(c.sym[0]) == reader.PHRASE
                    and reader.script_class(prev.text[-1]) == reader.SPACED
                    and not _bounds_words(prev.text[-1])
                ):
                    out[x] = c._replace(start=False)


def _gold_word_bundles(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool,
) -> None:
    """ deleting a gold word costs its letters, its gold blank is free (an exact one too); the cells
    of a gold blank record the words that go with it."""
    if gold and "quantity_spec" in rules and "space_charged" in rules:
        # a gold word, one blank and a Code (a word with a digit, or a letter with a subscript
        # digit glued) against the page's merged `pH₂`: three edits at Text and Words
        for x, c in enumerate(out):
            i = c.tok
            if (c.kind == "s" and c.sym == " " and tokens[i].cls == SPACE and 0 < i < len(tokens) - 2
                    and tokens[i - 1].cls == WORD and tokens[i + 1].cls == WORD
                    and tokens[i - 1].end == tokens[i].start
                    and not tokens[i - 1].math and not tokens[i + 1].math
                    and _latin_letter(tokens[i - 1].text[-1:]) and tokens[i + 1].start == tokens[i].end
                    and _latin_letter(tokens[i + 1].text[:1])
                    and (
                        any(ch.isdigit() for ch in tokens[i + 1].text)
                        or (
                            tokens[i + 2].cls == SYM and tokens[i + 2].start == tokens[i + 1].end
                            and tokens[i + 2].text in _SUBSCRIPTS
                        )
                    )):
                out[x] = c._replace(role=3, free=False)
    if gold and cased and "quantity_spec" in rules:
        # a word's cells are one run: its length is the count of its token
        per_tok = collections.Counter(c.tok for c in out)
        # deleting a gold word costs its letters, its gold blank is free, an exact one too
        for x, c in enumerate(out):
            # Q1: the blank of `kg -1` goes with no word (deleting the unit leaves the exponent `-1` of `kg-1`
            # standing as a number)
            if c.kind == "e" and tokens[c.tok].cls == SPACE and not signed_after_unit(tokens, c.tok):
                before = after = 0
                if x and tokens[out[x - 1].tok].cls == WORD:
                    before = per_tok[out[x - 1].tok]
                    if x - before > 0 and out[x - before - 1].kind not in ("s", "e", "b"):
                        # the cell left of the word is glued to it: deleting the word and the blank would
                        # merge two roles
                        before = 0
                if x + 1 < len(out) and tokens[out[x + 1].tok].cls == WORD:
                    after = per_tok[out[x + 1].tok]
                    if x + 1 + after < len(out) and out[x + 1 + after].kind not in ("s", "e", "b"):
                        after = 0  # likewise on the right
                if before and x - before > 0:
                    left = next(
                        (out[y] for y in range(x - before - 1, -1, -1) if out[y].kind not in ("s", "e", "b")),
                        None,
                    )
                    if (
                        left is not None and left.kind in EXACT and x + 1 < len(out)
                        and out[x + 1].kind in EXACT
                    ):
                        # deleting the word and its blanks would join two exact cells (`1 to 2` -> `12`): a
                        # merge
                        before = 0
                if after and x > 0:
                    right = next(
                        (
                            out[y] for y in range(x + 1 + after, len(out))
                            if out[y].kind not in ("s", "e", "b")
                        ),
                        None,
                    )
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


_CLUSTER = regex.compile(r"\X")


def lower(c: str) -> str:
    if c == "İ":
        return "i"
    low = c.lower()
    return low if len(low) == len(c) else c


def _standalone_word(tokens: list[Token], w: int) -> bool:
    """The word at `w` stands alone (`kg-1` is a code, rule D): no unit or number before it, nor a unit
    operator glued to it."""
    if w < 0 or tokens[w].cls != WORD:
        return False
    if w == 0:
        return True
    prev = tokens[w - 1]
    if prev.cls in (SPACE, BREAK):
        p2 = tokens[w - 2] if w >= 2 else None
        return p2 is None or not (p2.cls == QTY or (p2.cls == WORD and p2.text in quantity.UNITS))
    return False


def _word_script_base(parts: list[str], j: int) -> bool:
    """Whether the glyph run that part `j` of a word belongs to stands on a letter (`CO₂`): False when its
    base is a digit or another character that is no letter (`kg10₅`, `)₂`)."""
    k = j - 1
    while k >= 0 and parts[k] in _SUBSCRIPTS + _SUPERSCRIPTS:
        k -= 1
    return k >= 0 and parts[k][-1:].isalpha()


def _index_base(prev: Token, glyphs: str, t: Token) -> bool:
    """Whether `t`, a glyph digit, follows a Word or a glyph digit of the same kind directly (`CO₂₃`)."""
    # Note: a lowered digit directly after a closing bracket counts the group (`Mg(OH)₂` is `Mg(OH)2`), as
    # after a letter; a raised glyph after one is still the printed superscript.
    return prev.end == t.start and (
        prev.cls == WORD or (prev.cls == SYM and (prev.text in glyphs or prev.text in _SUBSCRIPTS))

        or (prev.cls == QTY and prev.canon[-1:].isdigit())
    )


def mark_cells(out: list[Cell], ctx: CellContext, i: int, t: Token, group: int) -> bool:
    """The cells of a Mark token (a raised glyph, a superscript digit run or a glued mark) at token `i`:
    True when it emitted them, False when it did not."""
    tokens, gold, rules, cased, keep_marks = ctx.tokens, ctx.gold, ctx.rules, ctx.cased, ctx.keep_marks
    if (
        not gold
        and t.cls == MARK
        and "space_charged" in rules
        and "quantity_spec" in rules
        and not keep_marks
        and t.text
        and no_alnum_or_raised(t.text)
        and i > 0
        and ((tokens[i - 1].end == tokens[i].start and tokens[i - 1].cls not in (SPACE, BREAK))
             or (i > 1 and tokens[i - 1].cls == SPACE and tokens[i - 2].cls not in (SPACE, BREAK)))
    ):
        # a raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it
        # is a Mark with a free blank before it: a gold `Name ‡` meets it at
        # Cased/Words k0 and for one edit at Text (the glyph's Mark and the gold's plain symbol)
        # at Text the run is the plain run of the same glyphs, glued as written
        # (`2.61***` against `2.61$^{***}$`: no blank, equal cells); from Cased on the free blank and the
        # free Mark cells stay (`Name ***`, `1.57<sup>***</sup> (0.83-2.98)`)
        if cased and tokens[i - 1].cls != SPACE:
            out.append(Cell(" ", "s", i, start=False, end=False, free=True, group=group))
        for j, ch in enumerate(t.text):
            out.append(
                Cell(
                    ch, "m" if cased else "c", i,
                    start=j == 0, end=j == len(t.text) - 1, free=cased, group=group,
                    touch=True,
                )
            )
        return True
    if (
        t.cls == MARK
        and cased
        and "marks_free" in rules
        and not keep_marks
        # B20: a mark between digits is no space
        and not (not gold and "quantity_spec" in rules and between_digits(tokens, i))
        and not (
            gold and "quantity_spec" in rules and raised_run(t.text)
        )
        and not ("quantity_spec" in rules and _isotope_mass(tokens, i))  # `<sup>14</sup>C`: exact digits
    ):
        if not gold and "sup_digits" in rules and sup_digits(tokens, i):
            # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
            # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
            # a Mark inside a word costs one at every point
            in_word = "space_charged" in rules and inside_word(tokens, i)
            for x, d in enumerate(t.text):
                out.append(
                    Cell(
                        (d if d in _SUPERSCRIPTS else _SUPERSCRIPTS[int(d)]), "m", i,
                        start=False, end=x == len(t.text) - 1, free=False, group=group,
                    )
                    if in_word else Cell(
                        d, "d", i,
                        start=False, end=x == len(t.text) - 1, free=True, group=group,
                    )
                )
        elif (
            not gold and "quantity_spec" in rules and raised_run(t.text)
        ):
            # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own
            # reading): the page's, free to leave out
            for x, d in enumerate(t.text):
                out.append(
                    Cell(d, "m", i, start=x == 0, end=x == len(t.text) - 1, free=True, group=group)
                )
        elif (
            not gold and "quantity_spec" in rules and t.text.isdecimal() and len(t.text) <= 2
            and (
                i == 0 or tokens[i - 1].cls in (SPACE, BREAK)
                or (tokens[i - 1].cls == SYM and tokens[i - 1].text == "-" and tokens[i - 1].end == t.start)
                or (tokens[i - 1].cls == SYM and tokens[i - 1].text in ").]" and tokens[i - 1].end == t.start)
            )
        ):
            # a raised digit that opens its text (`<sup>2</sup> Contact us`) or follows a hyphen
            # (`iMyc-<sup>2</sup>`) or a closing bracket or a full stop (`(bp)<sup>1</sup>`,
            # `et al.<sup>16</sup>`) is the glyph `²` the gold writes, free to leave out as a page's
            # footnote mark is
            for x, d in enumerate(t.text):
                out.append(
                    Cell(
                        _SUPERSCRIPTS[int(d)], "m", i,
                        start=x == 0, end=x == len(t.text) - 1, free=True, group=group,
                    )
                )
        return True
    return False
