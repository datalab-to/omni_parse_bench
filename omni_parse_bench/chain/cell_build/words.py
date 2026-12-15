"""Words and symbols in the chain's cells: the cell of a word or a symbol, script and Unicode classes,
dash and code flags, and the bundles of a gold's words.
"""

import collections
import unicodedata

import regex

from ...reading import caps, fold, reader
from ...reading.reader import charscripts
from ..core import MATH_SIGNS, CASED, EXACT, RANK, TEXT, WORDS, Cell, CellContext
from ...reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from .. import equiv
from .exponents import closing_bracket_base, exp_context
from .lists import in_math_bracket
from .raised import no_alnum_or_raised, raised_run, sup_digits
from .units import between_digits, glued_unit_start, is_short_letter_run, is_unit_token, signed_after_unit
from .roles import glued, inside_word, sign_of_word
from .breaks import block_wrap
from omni_parse_bench.reading.classes import (
    APOSTROPHE_GROUP_MARKS,
    BULLETS,
    CHECKBOX_STATES,
    DASHES,
    EDGE_SIGNS,
    GROUP_MARKS,
    MINUS_SIGNS,
    QUOTES,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    letter_script,
)


_EDGE_SIGNS = frozenset(EDGE_SIGNS)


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
    left, right = "".join(parts[lo:s]), "".join(parts[s + 1 : hi])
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
        ctx.tokens,
        ctx.pieces,
        ctx.gold,
        ctx.rules,
        ctx.r,
        ctx.cased,
        ctx.free_marks,
    )
    word = t.cls == WORD
    # Note: whether the text is all digits, read once: a run of 99,000 raised digits is one token, and each
    # of its cells asked (a scan of the whole text each: quadratic)
    text_digits = t.text.isdigit()
    # the test's own equivalent letters (args.equiv), read after the point's fold and the role
    eq = equiv.current() if r >= RANK[TEXT] else None
    body = t.canon if t.cls in (QTY, MATH) else t.text
    edges = "word_edges" in rules
    wrap_edge = "wrap_edge" in rules and edges
    if word and eq is None and body != "X" and body.isascii() and body.isalpha():
        n = len(body)
        first_0 = True
        last_end = True
        if wrap_edge:
            if i > 0 and tokens[i - 1].cls == WRAP:
                first_0 = False
            if i + 1 < len(tokens) and tokens[i + 1].cls == WRAP:
                last_end = False
            if "space_charged" in rules:
                if first_0 and block_wrap(tokens, i - 3):
                    first_0 = False
                if last_end and block_wrap(tokens, i):
                    last_end = False
        mid = not edges
        append = out.append
        if r >= RANK[WORDS] and not ("quantity_spec" in rules and is_unit_token(tokens, i)):
            low_body = body.lower()
            last_idx = n - 1
            for j in range(n):
                ch = body[j]
                lc = low_body[j]
                append(
                    Cell(
                        lc,
                        "c",
                        i,
                        first_0 if j == 0 else mid,
                        last_end if j == last_idx else mid,
                        False,
                        group,
                        caps=ch if ch != lc else "",
                        capital_i=gold and ch == "I",
                    )
                )
        else:
            last_idx = n - 1
            for j in range(n):
                append(
                    Cell(
                        body[j],
                        "c",
                        i,
                        first_0 if j == 0 else mid,
                        last_end if j == last_idx else mid,
                        False,
                        group,
                    )
                )
        return
    is_ascii = body.isascii() and "\r" not in body
    parts = list(body) if is_ascii else CLUSTER_RE.findall(body)
    glue = "glue_edges" in rules and word
    kind = "m" if t.cls == MARK else "c"  # a mark equals only a mark, never a letter or a quantity
    if inside is not None and t.cls == SYM and body == "," and (inside[i] or in_math_bracket(inside, i, t)):
        kind = "l"  # a list comma: it does not split the digits around it (`(1, 2)`)
    unit_tok = word and "quantity_spec" in rules and is_unit_token(tokens, i)
    in_hyphen_code = (
        i >= 2
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in MINUS_SIGNS
        and tokens[i - 1].end == t.start
        and tokens[i - 2].cls in (WORD, QTY)
        and tokens[i - 2].end == tokens[i - 1].start
        and not (
            tokens[i - 2].cls == WORD
            and glued_unit_start(list(tokens[i - 2].text)) is not None
            and glued_unit_start(parts) is not None
        )
    ) or (
        i + 2 < len(tokens)
        and tokens[i + 1].cls == SYM
        and tokens[i + 1].text in MINUS_SIGNS
        and t.end == tokens[i + 1].start
        and tokens[i + 2].cls in (WORD, QTY)
        and tokens[i + 1].end == tokens[i + 2].start
        and not (
            tokens[i + 2].cls == WORD
            and glued_unit_start(list(tokens[i + 2].text)) is not None
            and glued_unit_start(parts) is not None
        )
    )
    glued_u = glued_unit_start(parts) if (word and "quantity_spec" in rules and not unit_tok) else None
    if in_hyphen_code and not (glued_u is not None and "." in parts[:glued_u]):
        glued_u = (
            None  # an integer-led code (`#4-MV90-24KV`) keeps its case; a decimal quantity (`2.4KV`) never
        )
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
        if wrap_edge and t.cls == SYM and not gold and "space_charged" in rules and block_wrap(tokens, i - 1):
            # no window starts at the hyphen of that wrap; one may end after it (M22b: a gold that ends in the
            # hyphen)
            first = False
        written = ""
        if r >= RANK[CASED] and word and "final_sigma" in rules and c == "ς":
            c = (
                "Σ" if _capital_word(t.text) else "σ"
                # a positional letterform, not case: `ς` and `σ` are one letter from Cased on, even where
                # the case is kept
            )
        keep_unit_case = (
            word and "quantity_spec" in rules and (unit_tok or (glued_u is not None and j >= glued_u))
        )
        if r >= RANK[WORDS] and word and not keep_unit_case:
            if is_ascii:
                written = c
                c = c.lower()
            else:
                written = "σ" if c == "ς" else c  # (the case is the letter's, not its form)
                c = "".join(lower(x) for x in c) if len(c) > 1 else lower(c)
                if "final_sigma" in rules and c == "ς":
                    c = "σ"  # the capital has one lower case: ΚΟΣΜΟΣ is κοσμος
        if cased and t.cls == SYM and c in DASHES + MINUS_SIGNS and "quantity_spec" in rules:
            c = "-"  # the dash variants are one dash at Cased/Words outside a Sign role
        if r >= RANK[WORDS] and t.cls == SYM and c in ("X", "\u0425") and "quantity_spec" in rules:
            c = "x"  # S1: the dimension operator `X` (Latin or Cyrillic) is the `x` at Words
        if cased and t.cls == SYM and c == "х" and "quantity_spec" in rules:
            # the Cyrillic х between numbers is the dimension operator, an x at Cased
            c = "x"
        digit = word and "digit_exact" in rules and (c[:1].isdigit() or sign_of_word(parts, j))
        if (  # the decimal/group mark inside a word between digits is one of the word's digits (`Summe1.240`)
            word
            and "quantity_spec" in rules
            and c in GROUP_MARKS + APOSTROPHE_GROUP_MARKS
            and 0 < j < len(parts) - 1
            and parts[j - 1][:1].isdigit()
            and parts[j + 1][:1].isdigit()
        ):
            digit = True
        if (  # the sign before a digit inside a formula is part of the number: `x^-2` is not `x^2`
            t.cls == SYM
            and "quantity_spec" in rules
            and (
                tokens[i].cls == MATH
                or tokens[i].math
                or (
                    i > 0
                    and tokens[i - 1].text[-1:] in ("^", "_")
                    and tokens[i - 1].cls in (SYM, WORD)
                    and tokens[i - 1].end == t.start
                )
            )
            and c in MATH_SIGNS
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
            and (c in MINUS_SIGNS or c == SIGN_SCRIPT_FORMS["-"][0])
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == QTY
            and tokens[i + 1].canon[:1] == "-"
            and tokens[i + 1].text[:1] != "-"
            and tokens[i + 1].start == t.end
        ):
            if i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start or exp_context(tokens, i):
                kind = "n"
        # a subscript digit after a letter is a digit of the word, `CO₂` is `CO2` from Cased
        # on
        if (
            t.cls == SYM
            and "quantity_spec" in rules
            and c in SUBSCRIPT_DIGITS
            and x > 0
            and (
                _index_base(pieces[x - 1][1], SUBSCRIPT_DIGITS, t)
                or closing_bracket_base(tokens, pieces[x - 1][0], t)
            )
        ):
            kind = "z"  # a subscript digit: equal to the plain digit of a word, never a bare number's witness
            first = False
            if cased:
                c = str(ord(c) - 0x2080)
        if (
            word
            and "quantity_spec" in rules
            and cased
            and c in SUPERSCRIPT_DIGITS
            and j > 0
            and _word_script_base(parts, j)
        ):
            # a superscript digit after a letter inside a word (`10m²`) matches the plain digit (`10m2`)
            # from Cased on, as `m²` matches `m2`
            c = str(SUPERSCRIPT_DIGITS.index(c))
        if (  # a superscript digit glyph after a letter is the superscript, `m²` is not `m2`
            t.cls == SYM
            and "quantity_spec" in rules
            and c in SUPERSCRIPT_DIGITS
            and x > 0
            and _index_base(pieces[x - 1][1], SUPERSCRIPT_DIGITS, t)
        ):
            kind, first = "g", False
            if "space_charged" in rules and not gold and pieces[x - 1][1].cls == WORD:
                kind, first = "m", True
        # exponent rule: a raised or lowered glyph inside a word, on a digit or other non-letter base, is
        # printed, never flattened
        if (
            word
            and "quantity_spec" in rules
            and c in SUBSCRIPT_DIGITS + SUPERSCRIPT_DIGITS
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
        # an output-only Mark at a token edge is free at every point, except a unit exponent (`3250 m²`)
        unit_exp = not gold and t.cls == MARK and "quantity_spec" in rules and _unit_exponent_mark(tokens, i)
        if unit_exp:
            kind = "d"
            if j == 0 and out and out[-1].tok == i - 1:
                out[-1] = out[-1]._replace(end=False)
        edge_mark = (
            not gold
            and kind == "m"
            and {"marks_free", "space_charged", "quantity_spec"} <= rules
            and ("sup" in t.markup or text_digits)
            and not inside_word(tokens, i)
            and not unit_exp
        )
        if t.cls == MARK and "quantity_spec" in rules and _isotope_mass(tokens, i):
            # the mass number of an isotope (`¹⁴C`, `<sup>14</sup>C`) is part of the formula, one form in
            # glyphs and in a `<sup>`: exact digits, never a free footnote mark
            c, kind, bullet, edge_mark, first = fold.to_raised_digits(c), "g", False, False, j == 0
        lone = False
        if (
            t.cls in (SYM, MATH)
            and (box := c.translate(fold.MARKED_BOXES)) in CHECKBOX_STATES
            and len(c) == 1
        ):
            c, kind, digit, bullet = box, "k", False, False  # a box: its state is indivisible
        elif not gold and t.cls in (SYM, WORD) and t.text in ("X", "×") and _lone_mark(tokens, i):
            lone = True
        if (
            eq is not None
            and kind == "c"
            and not digit
            # a letter of a Word, or a punctuation mark that is a Sym token of its own (`l·l` keeps its dot)
            and (
                word and not equiv.punctuation(c) or t.cls == SYM and len(parts) == 1 and equiv.punctuation(c)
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
                touch=unit_exp,
                caps=written if written != c else "",
                capital_i=gold and written == "I",
            )
        )


_SUP_GLYPH_DIGITS = frozenset(SUPERSCRIPT_DIGITS)


def _isotope_mass(tokens: list[Token], i: int) -> bool:
    """A raised run of one to three digits glued to the front of a capitalized element symbol, at the start of
    the text or after a blank or a bracket (`¹⁴C`, `<sup>235</sup>U`): an isotope's mass number."""
    t = tokens[i]
    digits = all(charscripts.is_digit(ch) or ch in _SUP_GLYPH_DIGITS for ch in t.text)
    if not (1 <= len(t.text) <= caps.MARK_CHARS and digits):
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


def _blank_is_free(out: list[Cell], x: int, tok: int) -> bool:
    """Whether the blank token `tok`, which ends before the number holding cell `x`, is a free
    (unit-joined) blank."""
    k = x - 1
    while k >= 0 and out[k].tok > tok:  # the earlier digits of the same number
        k -= 1
    while k >= 0 and out[k].tok == tok:
        if out[k].kind == "s" and out[k].free:
            return True
        k -= 1
    return False


def dash_and_code_flags(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """and grid1 L3: dash and standalone-code cell flags."""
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
                c.kind == "q"
                and c.sym[:1] in MINUS_SIGNS
                and t.cls == QTY
                and t.text[:1] not in MINUS_SIGNS
                and x > 0
                and out[x - 1].kind == "c"
                and out[x - 1].sym in MINUS_SIGNS
                and out[x - 1].tok == c.tok - 1
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
        # the one digit after a standalone word and a blank (`kg 1`): the digit the code `kg-1`
        # can be read as
        for x, c in enumerate(out):
            if (
                c.kind == "n"
                and c.start
                and c.end
                and len(c.sym) == 1
                and c.sym.isdigit()
                and x > 0
                and out[x - 1].sym == " "
                and out[x - 1].kind in ("e", "s")
                and not out[x - 1].free
                and c.tok >= 2
                and tokens[c.tok - 1].cls == SPACE
                and tokens[c.tok].cls == QTY
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
            elif (
                gold
                and c.kind == "n"
                and len(c.sym) == 1
                and c.sym.isdigit()
                and c.tok >= 2
                and tokens[c.tok].cls == QTY
                and tokens[c.tok].text.isdigit()
                and len(tokens[c.tok].text) <= caps.MARK_CHARS
                and tokens[c.tok - 1].cls == SPACE
                and _standalone_word(tokens, c.tok - 2)
                and not _blank_is_free(out, x, c.tok - 1)
            ):
                # the digits of a short run after a word and a charged blank (`Name 12`) meet a raised run as
                # the one digit does; a unit-joined blank (`m 2`) does not meet a raised exponent (`m²`)
                out[x] = c._replace(touch=True)
        if not gold:
            # grid1 L3: a digit glued after a dash continues the token (`B−5`, `m-5`): no window ends at the
            # dash
            for x, c in enumerate(out):
                if c.kind == "c" and c.sym in ("-", "\u2212") and c.end and c.tok + 1 < len(tokens):
                    t, nxt = tokens[c.tok], tokens[c.tok + 1]
                    if (
                        t.cls == SYM
                        and nxt.start == t.end
                        and nxt.cls == QTY
                        and nxt.text[:1].isdigit()
                        and (x + 1 == len(out) or out[x + 1].tok != c.tok)
                    ):
                        out[x] = c._replace(end=False)


def _bounds_words(ch: str) -> bool:
    """An opening or closing bracket or quote (`( [ { « » ) ] }`, the quotation marks, the curly and
    full-width ones): it bounds a word in every script, as it does in Latin (law `bracket_bounds`)."""
    return unicodedata.category(ch) in ("Ps", "Pe", "Pi", "Pf") or ch in QUOTES


def phrase_script_starts(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L2: a window never opens at a phrase-script cluster glued to a spaced script's character or a
    sign (: the seam between two unspaced scripts is no boundary)."""
    if not gold and "space_charged" in rules:
        # grid1 L2: a window never opens at a phrase-script cluster glued to another script's character (`Bព្`,
        # `-ါင`): the page's extra character is an insertion
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if (
                c.start
                and t.cls in (WORD, SYM)
                and c.tok > 0
                and (x == 0 or out[x - 1].tok != c.tok)
                and not c.sym.isspace()
            ):
                prev = tokens[c.tok - 1]
                if (
                    prev.end == t.start
                    and prev.cls not in (SPACE, BREAK, MARK)
                    and prev.text
                    and not (prev.markup & {"sup", "sub"})  # a raised run keeps its Mark role
                    and reader.script_class(c.sym[0]) == reader.PHRASE
                    and reader.script_class(prev.text[-1]) == reader.SPACED
                    and not _bounds_words(prev.text[-1])
                ):
                    out[x] = c._replace(start=False)


def gold_word_bundles(
    out: list[Cell],
    tokens: list[Token],
    gold: bool,
    rules: frozenset[str],
    cased: bool,
) -> None:
    """deleting a gold word costs its letters, its gold blank is free (an exact one too); the cells
    of a gold blank record the words that go with it."""
    if gold and "quantity_spec" in rules and "space_charged" in rules:
        # a gold word, one blank and a Code (a word with a digit, or a letter with a subscript
        # digit glued) against the page's merged `pH₂`: three edits at Text and Words
        for x, c in enumerate(out):
            i = c.tok
            if (
                c.kind == "s"
                and c.sym == " "
                and tokens[i].cls == SPACE
                and 0 < i < len(tokens) - 2
                and tokens[i - 1].cls == WORD
                and tokens[i + 1].cls == WORD
                and tokens[i - 1].end == tokens[i].start
                and not tokens[i - 1].math
                and not tokens[i + 1].math
                and tokens[i + 1].start == tokens[i].end
                and (a_ch := tokens[i - 1].text[-1:])
                and (b_ch := tokens[i + 1].text[:1])
                and charscripts.is_letter(a_ch)
                and charscripts.is_letter(b_ch)
                and charscripts.script_class(a_ch) == charscripts.SPACED
                and letter_script(a_ch) == letter_script(b_ch)
                and (
                    any(ch.isdigit() for ch in tokens[i + 1].text)
                    or (
                        tokens[i + 2].cls == SYM
                        and tokens[i + 2].start == tokens[i + 1].end
                        and tokens[i + 2].text in SUBSCRIPT_DIGITS
                    )
                )
            ):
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
                        left is not None
                        and left.kind in EXACT
                        and x + 1 < len(out)
                        and out[x + 1].kind in EXACT
                    ):
                        # deleting the word and its blanks would join two exact cells (`1 to 2` -> `12`): a
                        # merge
                        before = 0
                if after and x > 0:
                    right = next(
                        (
                            out[y]
                            for y in range(x + 1 + after, len(out))
                            if out[y].kind not in ("s", "e", "b")
                        ),
                        None,
                    )
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


CLUSTER_RE = regex.compile(r"\X")


def _capital_word(text: str) -> bool:
    """A word whose letters, a final `ς` apart, are all capitals (and one at least): it has no final form of
    its capital, so its `ς` is the capital `Σ` written in the form of the lower case (`ΛΟΓΟς`)."""
    rest = [x for x in text if x.isalpha() and x != "ς"]
    return bool(rest) and all(x.isupper() for x in rest)


def lower(c: str) -> str:
    if c == "İ":
        # the Unicode lower case of the Turkish capital: `i` and a dot above, never a plain `i`
        return "i\u0307"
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
        return p2 is None or p2.cls != QTY
    return False


def _word_script_base(parts: list[str], j: int) -> bool:
    """Whether the glyph run that part `j` of a word belongs to stands on a letter (`CO₂`): False when its
    base is a digit or another character that is no letter (`kg10₅`, `)₂`)."""
    k = j - 1
    while k >= 0 and parts[k] in SUBSCRIPT_DIGITS + SUPERSCRIPT_DIGITS:
        k -= 1
    return k >= 0 and parts[k][-1:].isalpha()


def _index_base(prev: Token, glyphs: str, t: Token) -> bool:
    """Whether `t`, a glyph digit, follows a Word or a glyph digit of the same kind directly (`CO₂₃`)."""
    # Note: a lowered digit directly after a closing bracket counts the group (`Mg(OH)₂` is `Mg(OH)2`), as
    # after a letter; a raised glyph after one is still the printed superscript.
    return prev.end == t.start and (
        prev.cls == WORD
        or (prev.cls == SYM and (prev.text in glyphs or prev.text in SUBSCRIPT_DIGITS))
        or (prev.cls == QTY and prev.canon[-1:].isdigit())
    )


def _unit_exponent_mark(tokens: list[Token], i: int) -> bool:
    """Whether Mark `tokens[i]` is a unit exponent (1-2 raised digits glued to a 1-3 letter word after a
    number or unit product operator: `3250 m²`, `3250 m<sup>2</sup>`, `kg/m²`), not a free footnote mark."""
    t = tokens[i]
    if i < 2 or not (1 <= len(t.text) <= caps.EXPONENT_DIGITS):
        return False
    if not all(charscripts.is_digit(ch) or ch in SUPERSCRIPT_DIGITS for ch in t.text):
        return False
    host = tokens[i - 1]
    if (
        host.cls != WORD
        or host.end != t.start
        or not is_short_letter_run(host.text)
        or reader.script_class(host.text[0]) != reader.SPACED
    ):
        return False
    prev = tokens[i - 2]
    return i >= 3 and prev.cls == SPACE and tokens[i - 3].cls == QTY and tokens[i - 3].canon[-1:].isdigit()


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
        and (
            (tokens[i - 1].end == tokens[i].start and tokens[i - 1].cls not in (SPACE, BREAK))
            or (i > 1 and tokens[i - 1].cls == SPACE and tokens[i - 2].cls not in (SPACE, BREAK))
        )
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
                    ch,
                    "m" if cased else "c",
                    i,
                    start=j == 0,
                    end=j == len(t.text) - 1,
                    free=cased,
                    group=group,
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
        and not (gold and "quantity_spec" in rules and raised_run(t.text))
        and not ("quantity_spec" in rules and _isotope_mass(tokens, i))  # `<sup>14</sup>C`: exact digits
    ):
        if (
            not gold
            and "quantity_spec" in rules
            and _unit_exponent_mark(tokens, i)
            and "sup_digits" not in rules
        ):
            # a unit exponent after a number (`100 m²`) stays exact at Text too (`100 m` != `100 m²`)
            if out and out[-1].tok == i - 1:
                out[-1] = out[-1]._replace(end=False)
            for x, d in enumerate(t.text):
                out.append(
                    Cell(
                        d, "d", i, start=False, end=x == len(t.text) - 1, free=False, group=group, touch=True
                    )
                )
        elif not gold and "sup_digits" in rules and sup_digits(tokens, i):
            # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
            # of a glued `m²` or `Leng¹`, which the gold reads as a digit; after a 1-3 letter unit word
            # following a number or unit operator (`3250 m²`, `kg/m²`), it is an exact exponent (not free,
            # and no window ends before the exponent)
            in_word = "space_charged" in rules and inside_word(tokens, i)
            unit_exp = _unit_exponent_mark(tokens, i)
            if unit_exp and out and out[-1].tok == i - 1:
                out[-1] = out[-1]._replace(end=False)
            for x, d in enumerate(t.text):
                out.append(
                    Cell(
                        (d if d in SUPERSCRIPT_DIGITS or not d.isdecimal() else SUPERSCRIPT_DIGITS[int(d)]),
                        "m",
                        i,
                        start=False,
                        end=x == len(t.text) - 1,
                        free=False,
                        group=group,
                    )
                    if in_word
                    else Cell(
                        d,
                        "d",
                        i,
                        start=False,
                        end=x == len(t.text) - 1,
                        free=not unit_exp,
                        group=group,
                    )
                )
        elif not gold and "quantity_spec" in rules and raised_run(t.text):
            # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own
            # reading): the page's, free to leave out
            for x, d in enumerate(t.text):
                out.append(Cell(d, "m", i, start=x == 0, end=x == len(t.text) - 1, free=True, group=group))
        elif (
            not gold
            and "quantity_spec" in rules
            and t.text.isdecimal()
            and len(t.text) <= caps.EXPONENT_DIGITS
            and (
                i == 0
                or tokens[i - 1].cls in (SPACE, BREAK)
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
                        SUPERSCRIPT_DIGITS[int(d)],
                        "m",
                        i,
                        start=x == 0,
                        end=x == len(t.text) - 1,
                        free=True,
                        group=group,
                    )
                )
        return True
    return False
