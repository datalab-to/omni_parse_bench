"""Words and symbols in the chain's cells: the cell of a word or a symbol, script and Unicode classes,
dash and code flags, and the bundles of a gold's words.
"""

import collections


from ...reading import caps, fold
from ...reading import classes
from ..core import CASED, PAIR_SPAN, RANK, TRIPLE_SPAN, WORDS, comb_tag
from .cell import (
    EMPTY_SYM,
    EXACT,
    KIND_EXACT_OR_SPACE,
    KIND_GAP_OR_EXACT,
    KIND_TEXT_OR_DIGIT,
    SPACE_SYM,
    Cell,
    CellContext,
    CellKind,
)
from ...reading.reader import (
    BOUNDARY,
    BREAK,
    MARK,
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
    Token,
)
from .units import is_spaced_unit_run
from .. import equiv
from .exponents import closing_bracket_base, exp_context
from .lists import in_math_bracket
from .raised import no_alnum_or_raised, raised_run, sup_digits
from .units import (
    adjacent_quantities,
    between_digits,
    glued_leading_end,
    glued_unit_start,
    is_unit_token,
    signed_after_unit,
)
from .roles import inside_word, sign_of_word
from omni_parse_bench.reading.classes import CODE_LOOKALIKES
from omni_parse_bench.reading.classes import SCRIPT_PUNCT
from omni_parse_bench.reading.classes import (
    WRAPPED_TAGS,
    FOOTNOTE_MARKS,
    APOSTROPHE_GROUP_MARKS,
    CHECKBOX_STATES,
    DASHES,
    EDGE_SIGNS,
    GREEK_BETA_SYMBOL,
    GREEK_SIGMA,
    GROUP_MARKS,
    MATH_FONTS,
    MATH_SIGNS,
    MINUS_SIGNS,
    OBJECT_REPLACEMENT_CHAR,
    QUOTES,
    SIGN_SCRIPT_FORMS,
    STRIKE_MARKUP,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    TEX_SCRIPT_OPS,
    has_math_style,
    script_digit_plain,
    script_digit_sym,
    MATH_PRIMES,
    script_form_sym,
    script_glyph_form,
)
from omni_parse_bench.reading import ucd


def set_off_from_word(tokens: list[Token], i: int) -> bool:
    """Whether the token `i` stands after a blank that follows a word or number: a raised run so set off is a
    token of its own, never an optional mark (law: a raised run is a mark only glued to the end of a word)."""
    k = i - 1
    while k >= 0 and tokens[k].cls == SPACE:
        k -= 1
    return 0 <= k < i - 1 and tokens[k].cls in (WORD, QTY)


def _inner_hyphen_edge(parts: list[str], s: int) -> bool:
    """Whether the inner hyphen or colon at `parts[s]` stands between two letters: a word edge in every
    script, at both Cased and Words, with no case condition (a claim may begin or end at it, and the whole
    compound also matches as one word)."""
    if parts[s] not in EDGE_SIGNS or s == 0 or s == len(parts) - 1:
        return False
    return ucd.isalpha(parts[s - 1][:1]) and ucd.isalpha(parts[s + 1][:1])


_POINT_OF = {r: p for p, r in RANK.items()}


def in_hyphen_code(tokens: list[Token], i: int, parts: list[str]) -> bool:
    """Whether the token is part of a hyphenated code, rather than two glued quantities."""
    t = tokens[i]
    return (
        i >= PAIR_SPAN
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in MINUS_SIGNS
        and tokens[i - 1].end == t.start
        and tokens[i - PAIR_SPAN].cls in (WORD, QTY)
        and tokens[i - PAIR_SPAN].end == tokens[i - 1].start
        and not (
            tokens[i - PAIR_SPAN].cls == WORD
            and glued_unit_start(list(tokens[i - PAIR_SPAN].text)) is not None
            and glued_unit_start(parts) is not None
        )
    ) or (
        i + PAIR_SPAN < len(tokens)
        and tokens[i + 1].cls == SYM
        and tokens[i + 1].text in MINUS_SIGNS
        and t.end == tokens[i + 1].start
        and tokens[i + PAIR_SPAN].cls in (WORD, QTY)
        and tokens[i + 1].end == tokens[i + PAIR_SPAN].start
        and not (
            tokens[i + PAIR_SPAN].cls == WORD
            and glued_unit_start(list(tokens[i + PAIR_SPAN].text)) is not None
            and glued_unit_start(parts) is not None
        )
    )


def precompute_comb_case(tokens: list[Token]) -> dict[int, bool]:
    """Precompute `_comb_code_case` for every WORD token in a `comb:N` run in one linear pass."""
    result: dict[int, bool] = {}
    n = len(tokens)
    i = 0
    while i < n:
        tag = tokens[i].comb_site if tokens[i].comb_site is not None else comb_tag(tokens[i])
        if tag is None:
            i += 1
            continue
        lo = i
        hi = i
        while (
            hi + 1 < n
            and (
                tokens[hi + 1].comb_site if tokens[hi + 1].comb_site is not None else comb_tag(tokens[hi + 1])
            )
            == tag
        ):
            hi += 1
        boxes = [(k, tokens[k]) for k in range(lo, hi + 1) if tokens[k].cls in (WORD, QTY)]
        chars = [c for _, t in boxes for c in t.text]
        lead, unit = glued_leading_end(chars), glued_unit_start(chars)
        before = 0
        for k, t in boxes:
            if t.cls == WORD:
                result[k] = (lead is not None and before < lead) or (unit is not None and before >= unit)
            before += len(t.text)
        i = hi + 1
    return result


def _unit_case(tokens: list[Token], i: int, comb_case: dict[int, bool] | None = None) -> bool:
    """Whether the word `tokens[i]` keeps its case as a unit or a code letter. The box of a comb reads as the
    joined word does (`0 A 0` as `0A0`), so the boxes keep their case only when that word's letters do."""
    if comb_case is not None and i in comb_case:
        return comb_case[i]
    if comb_tag(tokens[i]) is not None:
        return _comb_code_case(tokens, i)
    return is_unit_token(tokens, i)


def _comb_code_case(tokens: list[Token], i: int) -> bool:
    """Whether the box `tokens[i]` of a space-separated comb is a letter of a glued code or unit once the
    comb is read joined (`A A A 0` is `AAA0`, `5 m V` is `5mV`): the joined reading has the case law of the
    glued word, so its boxes keep their case like the letters of that word."""
    tag = comb_tag(tokens[i])
    if tag is None or tokens[i].cls != WORD:
        return False
    lo = i
    while lo > 0 and tag in tokens[lo - 1].markup:
        lo -= 1
    hi = i
    while hi + 1 < len(tokens) and tag in tokens[hi + 1].markup:
        hi += 1
    boxes = [t for t in tokens[lo : hi + 1] if t.cls in (WORD, QTY)]
    chars = [c for t in boxes for c in t.text]
    before = sum(len(t.text) for t in boxes if t.start < tokens[i].start)
    lead, unit = glued_leading_end(chars), glued_unit_start(chars)
    return (lead is not None and before < lead) or (unit is not None and before >= unit)


def _math_font(c: str) -> str:
    """The font of a letter of a maths alphabet kept distinct from the plain letter (`fraktur`, `script`,
    `double-struck`, as KaTeX draws `\\mathfrak{I}` as `ℑ`), else ''."""
    base = ucd.nfkc(c)
    if len(c) != 1 or base == c or len(base) != 1 or not ucd.isalpha(base):
        return ""
    return next((f for f, names in _MATH_FONTS for name in names if has_math_style(c, name)), "")


_MATH_FONTS = tuple(
    (f, tuple(dict.fromkeys(p.removeprefix("MATHEMATICAL ") for p in MATH_FONTS[f]))) for f in MATH_FONTS
)


def _symbol_form(t: Token) -> frozenset[str]:
    """The forms a symbol token is written in: by markup, or by the script of a maths span."""
    if t.markup & frozenset(WRAPPED_TAGS.values()):
        return t.markup & {"sup", "sub"}  # (a line wholly in the element reads as baseline text)
    return (t.markup | frozenset().union(*t.marks)) & {"sup", "sub"}


def _cluster_unit_bounds(
    t: Token,
    parts: list[str],
    word: bool,
    unit_tok: bool,
) -> tuple[int | None, int | None]:
    """Return `(glued_u, glued_lead)` index bounds for a word's glued unit or leading code letters."""
    glued_u = glued_unit_start(parts) if (word and not unit_tok) else None
    glued_lead = glued_leading_end(parts) if (word and not unit_tok) else None
    if word and not unit_tok and len(t.marks) == len(parts):
        seen = [k for k, m in enumerate(t.marks) if not (m & STRIKE_MARKUP)]
        if len(seen) < len(parts) and seen:
            visible = [parts[k] for k in seen]
            u, lead = glued_unit_start(visible), glued_leading_end(visible)
            glued_u = seen[u] if u is not None else glued_u
            glued_lead = seen[lead - 1] + 1 if lead is not None else glued_lead
    return glued_u, glued_lead


def _emit_word_form_digit(
    out: list[Cell],
    ch: str,
    i: int,
    j: int,
    first: bool,
    last: bool,
    group: int,
    form: frozenset[str],
) -> None:
    """Emit a raised or lowered digit glued inside a word token."""
    low = "sub" in form
    if low:
        cell = script_digit_cell(ch, i, last, False, group, lowered=low, words_kind=CellKind.LOW, start=first)
    else:
        cell = Cell(script_digit_sym(ch), CellKind.MARK, i, first, last, False, group, glue=True)
    cell = cell._replace(owned=j > 0, glue=True, free=False, start=first and j == 0, end=last)
    if j > 0 and out and out[-1].tok == i and out[-1].kind in KIND_TEXT_OR_DIGIT:
        out[-1] = out[-1]._replace(end=False, glue=True, touch=True)
    out.append(cell)


def _nfc(s: str) -> str:
    return ucd.normalize("NFC", s)


def _emit_symbol_cluster(
    out: list[Cell],
    c: str,
    kind: str,
    digit: bool,
    word: bool,
    parts: list[str],
    t: Token,
    i: int,
    j: int,
    first: bool,
    last: bool,
    group: int,
    r: int,
    eq,
    folded_to: str,
    written: str,
    bullet: bool,
    free_marks: bool,
    edge_mark: bool,
    unit_exp: bool,
    math_sub_touch: bool,
    after_raised: bool,
    cell_cache: dict[tuple, Cell],
) -> bool:
    """Apply `args.equiv` mapping and emit the cell for one grapheme cluster; return new `after_raised`."""
    if (
        eq is not None
        and kind == "c"
        and not digit
        and (word and not equiv.punctuation(c) or t.cls == SYM and len(parts) == 1 and equiv.punctuation(c))
        and (rep := eq.atom(_POINT_OF[r], c)) != c
    ):
        c = equiv.Mapped(rep, c)
    elif eq is not None and kind == "c" and not digit and word and (font := _math_font(c)):
        base = ucd.nfkc(c)
        if base in eq.members(_POINT_OF[r]):
            c = equiv.Mapped(f"{font}:{eq.atom(_POINT_OF[r], base)}", c)
    if folded_to and kind == "c" and not digit:
        nfc = _nfc(folded_to)
        nfc_caps = written
        out.append(Cell(nfc, CellKind.CHAR, i, first, last, False, group, caps=nfc_caps))
        return after_raised
    out_sym = c
    out_kind = CellKind.DIGIT if digit else (kind if type(kind) is CellKind else CellKind(kind))
    caps_val = written if written != c else EMPTY_SYM
    cell = Cell(
        out_sym,
        out_kind,
        i,
        first,
        last,
        bullet
        or (free_marks and kind == "m")
        or edge_mark
        or (r >= RANK[CASED] and kind == "m" and ucd.isspace(c)),
        group,
        touch=unit_exp or math_sub_touch,
        caps=caps_val,
        capital_i=written == "I",
    )
    if after_raised:
        cell = cell._replace(start=False, glue=cell.kind in KIND_TEXT_OR_DIGIT, touch=True)
        after_raised = False
    else:
        key = (cell.sym, cell.kind, cell.start, cell.end, cell.free, cell.touch, cell.caps, cell.capital_i)
        cell = cell_cache.setdefault(key, cell)
    out.append(cell)
    return after_raised


def _cluster_edges(
    tokens: list[Token],
    parts: list[str],
    t: Token,
    i: int,
    j: int,
    word: bool,
    *,
    space_charged: bool = True,
) -> tuple[bool, bool]:
    """Compute `(first, last)` window-edge flags for cluster `j` of `parts`."""
    first = j == 0
    last = j == len(parts) - 1
    if word:
        first = first and not (j == 0 and i > 0 and tokens[i - 1].cls == WRAP)
        nxt = tokens[i + 1].cls if i + 1 < len(tokens) else ""
        last = last and not (j == len(parts) - 1 and nxt == WRAP)
    if word and space_charged:
        if j + 1 < len(parts) - 1 and _inner_hyphen_edge(parts, j + 1):
            last = True
        if j > 1 and _inner_hyphen_edge(parts, j - 1):
            first = True
    return first, last


def _fold_cluster_case(
    c: str,
    word: bool,
    keep_unit_case: bool,
    r: int,
) -> tuple[str, str, str]:
    """Fold cluster `c` at Words when not unit-case-protected; return `(c, written, folded_to)`."""
    if r >= RANK[WORDS] and word and not keep_unit_case:
        if len(c) == 1 and c.isascii():
            return c.lower(), c, ""
        written = c
        c = "".join(ucd.lower(ch) for ch in c) if len(c) > 1 else ucd.lower(c)
        if c == ucd.GREEK_FINAL_SIGMA:
            c = GREEK_SIGMA
        full = fold.fold_case(c) if word and len(c) == 1 and c != GREEK_BETA_SYMBOL else c
        if full != c and not ucd.isspace(c) and ucd.lower(c) == c:
            return c, c, full
        return c, written, ""
    return c, "", ""


def _cluster_fold_and_digit(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    j: int,
    t: Token,
    c: str,
    parts: list[str],
    word: bool,
    is_code: bool,
    unit_tok: bool,
    glued_u: int | None,
    glued_lead: int | None,
    signed: list[int],
    kind: str,
) -> tuple[str, str, str, str, bool]:
    """Fold/normalize cluster `c` and determine `(c, written, folded_to, kind, digit)`."""
    tokens, r, cased = ctx.tokens, ctx.r, ctx.cased
    written, folded_to = "", ""
    between_qty = (
        t.cls == WORD
        and len(parts) == 1
        and c in CODE_LOOKALIKES
        and _between_quantities(tokens, i)
    )
    if cased and (t.cls == SYM or between_qty or is_code):
        c = CODE_LOOKALIKES.get(c, c)
    keep_unit_case = (
        word
        and (
            unit_tok or (glued_u is not None and j >= glued_u) or (glued_lead is not None and j < glued_lead)
        )
    )
    c, written, folded_to = _fold_cluster_case(c, word, keep_unit_case, r)
    if r >= RANK[WORDS] and t.cls == SYM and c in SCRIPT_PUNCT and not _glued_between_digits(tokens, i):
        c = SCRIPT_PUNCT[c]
    if cased and t.cls == SYM and c in DASHES + MINUS_SIGNS:
        c = "-"
    if t.cls == SYM and t.markup & {"sup", "sub"} and (c in MINUS_SIGNS or c in SIGN_SCRIPT_FORMS["-"]):
        sup_minus, sub_minus = SIGN_SCRIPT_FORMS["-"]
        if c in MINUS_SIGNS:
            c = sup_minus if "sup" in t.markup else sub_minus
        kind = CellKind.GLYPH
    elif (
        r == RANK[CASED]
        and t.cls == SYM
        and len(c) == 1
        and not ucd.isdecimal(c)
        and script_glyph_form(c) is None
        and c not in MATH_PRIMES
        and (written_form := _symbol_form(t))
    ):
        c = script_form_sym(c, sup="sup" in written_form, sub="sub" in written_form)
    digit = word and ((c[0].isdigit() if c and c.isascii() else ucd.isdigit(c[:1])) or sign_of_word(parts, j))
    if (
        word
        and c in GROUP_MARKS + APOSTROPHE_GROUP_MARKS
        and 0 < j < len(parts) - 1
        and ucd.isdigit(parts[j - 1][:1])
        and ucd.isdigit(parts[j + 1][:1])
    ):
        digit = True
    if (
        t.cls == SYM
        and (
            tokens[i].math
            or (
                i > 0
                and tokens[i - 1].text[-1:] in TEX_SCRIPT_OPS
                and tokens[i - 1].cls in (SYM, WORD)
                and tokens[i - 1].end == t.start
            )
        )
        and c in MATH_SIGNS
        and x + 1 < len(ctx.pieces)
        and (ucd.isdigit(ctx.pieces[x + 1][1].canon[:1]) or ucd.isdigit(ctx.pieces[x + 1][1].text[:1]))
        and (ctx.pieces[x + 1][0] == i or ctx.pieces[x + 1][1].start == t.end)
    ):
        digit = True
        signed.append(len(out) + 1)
    if (
        t.cls == SYM
        and (c in MINUS_SIGNS or c == SIGN_SCRIPT_FORMS["-"][0])
        and i + 1 < len(tokens)
        and tokens[i + 1].cls == QTY
        and tokens[i + 1].canon[:1] == "-"
        and tokens[i + 1].text[:1] != "-"
        and tokens[i + 1].start == t.end
    ):
        if i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start or exp_context(tokens, i):
            kind = "n"
    return c, written, folded_to, kind, digit


def _apply_script_digit_laws(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    j: int,
    t: Token,
    c: str,
    parts: list[str],
    kind: str,
    digit: bool,
    word: bool,
    first: bool,
    group: int,
) -> tuple[str, str, bool, bool, bool]:
    """Apply subscript/superscript glyph-digit laws for one cluster."""
    tokens, pieces, r = ctx.tokens, ctx.pieces, ctx.r
    math_sub_touch = False
    if (
        t.cls == SYM
        and (c in SUBSCRIPT_DIGITS or ("sub" in t.markup and ucd.isdecimal(c)))
        and x > 0
        and (
            _index_base(pieces[x - 1][1], SUBSCRIPT_DIGITS, t)
            or closing_bracket_base(tokens, pieces[x - 1][0], t, ctx.match_open)
        )
    ):
        kind, first = "z", False
        if r >= RANK[WORDS]:
            c = script_digit_plain(c, lowered=True) or c
        elif ucd.isdecimal(c):
            c = SUBSCRIPT_DIGITS[int(c)]
        if (
            out
            and out[-1].kind == "c"
            and (
                "sub" in tokens[out[-1].tok].markup
                or (tokens[i].math and tokens[out[-1].tok].math)
            )
        ):
            out.append(
                Cell(
                    SPACE_SYM,
                    CellKind.SPACE,
                    i,
                    start=False,
                    end=False,
                    free=True,
                    group=group,
                    optional=True,
                )
            )
            math_sub_touch = True
    if (
        word
        and r >= RANK[WORDS]
        and c in SUPERSCRIPT_DIGITS
        and j > 0
        and _word_script_base(parts, j)
    ):
        c = str(SUPERSCRIPT_DIGITS.index(c))
    if (
        t.cls == SYM
        and c in SUPERSCRIPT_DIGITS
        and x > 0
        and _index_base(pieces[x - 1][1], SUPERSCRIPT_DIGITS, t)
    ):
        kind, first = "g", False
        if ctx.space_charged and pieces[x - 1][1].cls == WORD:
            kind, first = "m", True
    if (
        word
        and c in SUBSCRIPT_DIGITS + SUPERSCRIPT_DIGITS
        and j > 0
        and _word_script_base(parts, j) is False
    ):
        kind, digit, first = "g", False, False
    return c, kind, digit, first, math_sub_touch


def _cluster_mark_and_emit(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    j: int,
    t: Token,
    c: str,
    parts: list[str],
    kind: str,
    digit: bool,
    word: bool,
    text_digits: bool,
    first: bool,
    last: bool,
    group: int,
    eq,
    folded_to: str,
    written: str,
    after_raised: bool,
    cell_cache: dict[tuple, Cell],
) -> bool:
    """Apply script/mark/equiv laws for one cluster and emit its cell; return new `after_raised`."""
    tokens, pieces, gold, r, free_marks = (
        ctx.tokens,
        ctx.pieces,
        ctx.gold,
        ctx.r,
        ctx.free_marks,
    )
    c, kind, digit, first, math_sub_touch = _apply_script_digit_laws(
        out, ctx, x, i, j, t, c, parts, kind, digit, word, first, group
    )
    bullet = False
    if kind == "m" and ucd.isspace(c):
        c = " "
    # reader.md (marks_compared): page-only glued marks are free; unit exponents become digits.
    unit_exp = not gold and t.cls == MARK and unit_exponent_mark(tokens, i)
    if unit_exp:
        kind = "d"
        if j == 0 and out and out[-1].tok == i - 1:
            out[-1] = out[-1]._replace(end=False)
    edge_mark = (
        not gold
        and kind == "m"
        and ctx.marks_free
        and ctx.space_charged
        and ("sup" in t.markup or text_digits)
        and not inside_word(tokens, i)
        and not unit_exp
        and not set_off_from_word(tokens, i)
    )
    if t.cls == MARK and _isotope_mass(pieces, x):
        c, kind, bullet, edge_mark, first = fold.to_raised_digits(c), "g", False, False, j == 0
    if t.cls == SYM and fold.is_enclosed_numeral(c):
        kind = "q"
    if t.cls == SYM and (box := c.translate(fold.BOX_KEYS)) in CHECKBOX_STATES and len(c) == 1:
        c, kind, digit, bullet = box, "k", False, False
    return _emit_symbol_cluster(
        out,
        c,
        kind,
        digit,
        word,
        parts,
        t,
        i,
        j,
        first,
        last,
        group,
        r,
        eq,
        folded_to,
        written,
        bullet,
        free_marks,
        edge_mark,
        unit_exp,
        math_sub_touch,
        after_raised,
        cell_cache,
    )


def _is_code_word(t: Token, code: bool) -> bool:
    """Whether `t` is a word of letters (or look-alikes) and digits."""
    return (
        t.cls == WORD
        and (code or any(ucd.isdigit(ch) for ch in t.canon))
        and all(ucd.isalpha(ch) or ch in CODE_LOOKALIKES for ch in t.canon if ucd.isalpha(ch))
    )


_SUP_SUB = frozenset(("sup", "sub"))
_EMPTY_SET = frozenset()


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
    case, dash, digit, script and bullet laws."""
    tokens, r = ctx.tokens, ctx.r
    word = t.cls == WORD
    # Note: whether the text is all digits, read once: a run of 99,000 raised digits is one token, and each
    # of its cells asked (a scan of the whole text each: quadratic)
    text_digits = ucd.isdigit(t.text)
    # the test's own equivalent letters (args.equiv), read after the point's fold and the role
    eq = equiv.current() if r >= RANK[CASED] else None
    distinct = fold.DISTINCT_CURRENT.get()
    body = fold.fold_gap(t.text) if (distinct and t.text and not distinct.isdisjoint(t.text)) else t.canon
    # A raised or lowered letter keeps its form at Cased (cost 1) and may drop as an optional mark.
    tok_sup_sub = t.markup & _SUP_SUB
    tok_struck = bool(t.markup & STRIKE_MARKUP)
    if (
        word
        and eq is None
        and not tok_sup_sub
        and not tok_struck
        and not t.marks
        and body.isascii()
        and body.isalpha()
        and (len(body) > 1 or body not in CODE_LOOKALIKES)
        and not _unit_case(tokens, i, ctx.comb_case)
    ):
        n_body = len(body)
        no_prev_wrap = not (i > 0 and tokens[i - 1].cls == WRAP)
        no_next_wrap = not (i + 1 < len(tokens) and tokens[i + 1].cls == WRAP)
        last_j = n_body - 1
        append = out.append
        if r >= RANK[WORDS]:
            for j, ch in enumerate(body):
                lo = ch.lower()
                append(
                    Cell(
                        lo,
                        CellKind.CHAR,
                        i,
                        j == 0 and no_prev_wrap,
                        j == last_j and no_next_wrap,
                        False,
                        group,
                        caps=ch if ch != lo else EMPTY_SYM,
                        capital_i=ch == "I",
                    )
                )
        else:
            for j, ch in enumerate(body):
                append(
                    Cell(
                        ch,
                        CellKind.CHAR,
                        i,
                        j == 0 and no_prev_wrap,
                        j == last_j and no_next_wrap,
                        False,
                        group,
                    )
                )
        return
    raised_letters = r == RANK[CASED] and bool(tok_sup_sub)
    parts = list(body) if (body.isascii() and "\r" not in body) else ucd.clusters(body)
    kind = CellKind.MARK if t.cls == MARK else CellKind.CHAR
    if inside is not None and t.cls == SYM and body == "," and (inside[i] or in_math_bracket(inside, i, t)):
        kind = CellKind.LIST
    unit_tok = word and _unit_case(tokens, i, ctx.comb_case)
    code = in_hyphen_code(tokens, i, parts)
    glued_u, glued_lead = _cluster_unit_bounds(t, parts, word, unit_tok)
    after_raised = False
    is_code = _is_code_word(t, code)
    cell_cache: dict[tuple, Cell] = {}
    has_strike = tok_struck or (bool(t.marks) and any(m & STRIKE_MARKUP for m in t.marks))
    mixed = word and len(t.marks) == len(parts) and not tok_sup_sub
    char_pos = 0
    for j, c in enumerate(parts):
        struck_here = False
        if has_strike:
            if tok_struck or (len(t.marks) == len(parts) and (t.marks[j] & STRIKE_MARKUP)):
                struck_here = True
            elif len(t.marks) == len(t.text):
                struck_here = any(m & STRIKE_MARKUP for m in t.marks[char_pos : char_pos + len(c)])
            elif t.marks and all(m & STRIKE_MARKUP for m in t.marks):
                struck_here = True
        char_pos += len(c)
        first, last = _cluster_edges(tokens, parts, t, i, j, word, space_charged=ctx.space_charged)
        form = t.marks[j] & _SUP_SUB if mixed else _EMPTY_SET
        if word and not text_digits and tok_sup_sub and (c.isdigit() if c.isascii() else ucd.isdecimal(c)):
            form = tok_sup_sub
        if t.cls == SYM and c == OBJECT_REPLACEMENT_CHAR:
            out.append(
                Cell(c, CellKind.CHAR, i, start=False, end=False, free=True, group=group, optional=True)
            )
            continue
        if form and (c.isdigit() if c.isascii() else ucd.isdecimal(c)):
            _emit_word_form_digit(out, c, i, j, first, last, group, form)
            if struck_here:
                out[-1] = out[-1]._replace(struck=True)
            after_raised = True
            continue
        if raised_letters and (word and ucd.isalpha(c) or t.cls == SYM and c in FOOTNOTE_MARKS):
            c = script_form_sym(c, sup="sup" in t.markup, sub="sub" in t.markup)
        elif mixed and form and r == RANK[CASED] and ucd.isalpha(c) and not all(form <= m for m in t.marks):
            c = script_digit_sym(c, lowered="sub" in form)
        c, written, folded_to, c_kind, digit = _cluster_fold_and_digit(
            out, ctx, x, i, j, t, c, parts, word, is_code, unit_tok, glued_u, glued_lead, signed, kind
        )
        after_raised = _cluster_mark_and_emit(
            out,
            ctx,
            x,
            i,
            j,
            t,
            c,
            parts,
            c_kind,
            digit,
            word,
            text_digits,
            first,
            last,
            group,
            eq,
            folded_to,
            written,
            after_raised,
            cell_cache,
        )
        if struck_here:
            out[-1] = out[-1]._replace(struck=True)


def _isotope_mass(pieces: list, x: int) -> bool:
    """A raised run of one to three digits glued to the front of a capitalized element symbol, at the start of
    the text or after a blank or a bracket (`¹⁴C`, `<sup>235</sup>U`, `$^{235}\\mathrm{U}$`): an isotope's
    mass number. The pieces are the text reading, so a span written in TeX reads as the glyphs do."""
    t = pieces[x][1]
    digits = all(classes.is_decimal_digit(ch) for ch in t.canon)
    if not (1 <= len(t.text) <= caps.MARK_CHARS and digits):
        return False
    if x + 1 >= len(pieces) or pieces[x + 1][1].cls != WORD or pieces[x + 1][1].start != t.end:
        return False
    if not ucd.isupper(pieces[x + 1][1].text[:1]):
        return False
    if x > 0 and pieces[x - 1][1].end == t.start and pieces[x - 1][1].cls in (WORD, QTY):
        return False  # a footnote mark after a word or a number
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


def dash_and_code_flags(
    out: list[Cell], tokens: list[Token], gold: bool, *, space_charged: bool = True
) -> None:
    """Dash and standalone-code cell flags."""
    if space_charged:
        # an en or em dash is no separator: its cell, read as `-`, is flagged so the separator
        # law leaves it out
        for x, c in enumerate(out):
            if c.kind == "c" and c.sym == "-" and tokens[c.tok].typo_dash:
                out[x] = c._replace(touch=True)
        # `kg-1` standing alone is a code: the exponent-like Number's digit is the code's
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
                and ucd.isdigit(c.sym)
                and x > 0
                and out[x - 1].sym == " "
                and out[x - 1].kind in KIND_EXACT_OR_SPACE
                and not out[x - 1].free
                and c.tok >= PAIR_SPAN
                and tokens[c.tok - 1].cls == SPACE
                and tokens[c.tok].cls == QTY
                and _standalone_word(tokens, c.tok - 2)
            ):
                out[x] = c._replace(touch=True)
            elif (
                c.kind == "n"
                and len(c.sym) == 1
                and ucd.isdigit(c.sym)
                and c.tok >= PAIR_SPAN
                and tokens[c.tok].cls == QTY
                and len(tokens[c.tok].text) <= caps.MARK_CHARS
                and ucd.isdigit(tokens[c.tok].text)
                and tokens[c.tok - 1].cls == SPACE
                and _standalone_word(tokens, c.tok - 2)
                and not _blank_is_free(out, x, c.tok - 1)
            ):
                # the digits of a short run after a word and a charged blank (`Name 12`) meet a raised run as
                # the one digit does; a unit-joined blank (`m 2`) does not meet a raised exponent (`m²`)
                out[x] = c._replace(touch=True)


def _bounds_words(ch: str) -> bool:
    """An opening or closing bracket or quote (`( [ { « » ) ] }`, the quotation marks, the curly and
    full-width ones): it bounds a word in every script, as it does in Latin (law `bracket_bounds`)."""
    return ucd.is_bracket_punct(ch) or ch in QUOTES


def phrase_script_starts(
    out: list[Cell], tokens: list[Token], gold: bool, *, space_charged: bool = True
) -> None:
    """A window never opens at a phrase-script cluster glued to a spaced script's character or a sign."""
    if space_charged:
        # A window never opens at a phrase-script cluster glued to another script's character (`Bព្`,
        # `-ါင`): the page's extra character is an insertion
        for x, c in enumerate(out):
            t = tokens[c.tok]
            if (
                c.start
                and t.cls in (WORD, SYM)
                and c.tok > 0
                and (x == 0 or out[x - 1].tok != c.tok)
                and not ucd.isspace(c.sym)
            ):
                prev = tokens[c.tok - 1]
                if (
                    prev.end == t.start
                    and prev.cls not in (SPACE, BREAK, MARK)
                    and prev.text
                    and not (prev.markup & {"sup", "sub"})  # a raised run keeps its Mark role
                    and classes.script_class(c.sym[0]) == classes.PHRASE
                    and classes.script_class(prev.text[-1]) == classes.SPACED
                    and not _bounds_words(prev.text[-1])
                ):
                    out[x] = c._replace(start=False)


def gold_word_bundles(
    out: list[Cell],
    tokens: list[Token],
    gold: bool,
    cased: bool,
) -> None:
    """laws.md (D3): gold blanks record the word bundles they join."""
    if gold and cased:
        # a word's cells are one run: its length is the count of its token
        per_tok = collections.Counter(c.tok for c in out)
        # deleting a gold word costs its letters, its gold blank is free, an exact one too
        for x, c in enumerate(out):
            # The blank of `kg -1` goes with no word (deleting the unit leaves the exponent `-1` of `kg-1`
            # standing as a number)
            if c.kind == "e" and tokens[c.tok].cls == SPACE and not signed_after_unit(tokens, c.tok):
                before = after = 0
                if x and tokens[out[x - 1].tok].cls == WORD:
                    before = per_tok[out[x - 1].tok]
                    if x - before > 0 and out[x - before - 1].kind not in KIND_GAP_OR_EXACT:
                        # the cell left of the word is glued to it: deleting the word and the blank would
                        # merge two roles
                        before = 0
                if x + 1 < len(out) and tokens[out[x + 1].tok].cls == WORD:
                    after = per_tok[out[x + 1].tok]
                    if x + 1 + after < len(out) and out[x + 1 + after].kind not in KIND_GAP_OR_EXACT:
                        after = 0  # likewise on the right
                if before and x - before > 0:
                    left = next(
                        (
                            out[y]
                            for y in range(x - before - 1, -1, -1)
                            if out[y].kind not in KIND_GAP_OR_EXACT
                        ),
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
                            if out[y].kind not in KIND_GAP_OR_EXACT
                        ),
                        None,
                    )
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


def _glued_between_digits(tokens: list[Token], i: int) -> bool:
    """Whether token `i` is glued directly between two digits (`12。34`, `3、500`)."""
    t = tokens[i]
    return (
        i > 0
        and i + 1 < len(tokens)
        and tokens[i - 1].end == t.start
        and t.end == tokens[i + 1].start
        and bool(tokens[i - 1].text)
        and ucd.isdigit(tokens[i - 1].text[-1])
        and bool(tokens[i + 1].text)
        and ucd.isdigit(tokens[i + 1].text[0])
    )


def _between_quantities(tokens: list[Token], i: int) -> bool:
    """Whether token `i` stands between two quantities, allowing blanks on either side (`2 х 3`, `٢ х ٣`)."""
    return adjacent_quantities(tokens, i) is not None


def _standalone_word(tokens: list[Token], w: int) -> bool:
    """The word at `w` stands alone (`kg-1` is a code): no unit or number before it, nor a unit
    operator glued to it."""
    if w < 0 or tokens[w].cls != WORD:
        return False
    if w == 0:
        return True
    prev = tokens[w - 1]
    if prev.cls in BOUNDARY:
        p2 = tokens[w - PAIR_SPAN] if w >= PAIR_SPAN else None
        return p2 is None or p2.cls != QTY
    return False


def _word_script_base(parts: list[str], j: int) -> bool:
    """Whether the glyph run that part `j` of a word belongs to stands on a letter (`CO₂`): False when its
    base is a digit or another character that is no letter (`kg10₅`, `)₂`)."""
    k = j - 1
    while k >= 0 and parts[k] in SUBSCRIPT_DIGITS + SUPERSCRIPT_DIGITS:
        k -= 1
    return k >= 0 and ucd.isalpha(parts[k][-1:])


def _index_base(prev: Token, glyphs: str, t: Token) -> bool:
    """Whether `t`, a glyph digit, follows a Word or a glyph digit of the same kind directly (`CO₂₃`)."""
    # Note: a lowered digit directly after a closing bracket counts the group (`Mg(OH)₂` is `Mg(OH)2`), as
    # after a letter; a raised glyph after one is still the printed superscript.
    return prev.end == t.start and (
        prev.cls == WORD
        or (prev.cls == SYM and (prev.text in glyphs or prev.text in SUBSCRIPT_DIGITS))
        or (prev.cls == QTY and ucd.isdigit(prev.canon[-1:]))
    )


def unit_exponent_mark(tokens: list[Token], i: int, *, token: Token | None = None) -> bool:
    """Whether Mark `tokens[i]` is a unit exponent (1-2 raised digits glued to a 1-3 letter word after a
    number or unit product operator: `3250 m²`, `3250 m<sup>2</sup>`, `kg/m²`), not a free footnote mark."""
    t = tokens[i] if token is None else token
    if i < PAIR_SPAN or not (1 <= len(t.text) <= caps.EXPONENT_DIGITS):
        return False
    if not all(classes.is_decimal_digit(ch) for ch in t.canon):
        return False
    host = tokens[i - 1]
    if host.cls != WORD or host.end != t.start or not is_spaced_unit_run(host.text):
        return False
    prev = tokens[i - 2]
    return (
        i >= TRIPLE_SPAN
        and prev.cls == SPACE
        and tokens[i - TRIPLE_SPAN].cls == QTY
        and ucd.isdigit(tokens[i - TRIPLE_SPAN].canon[-1:])
    )


def script_digit_cell(
    d: str,
    i: int,
    end: bool,
    free: bool,
    group: int,
    *,
    lowered: bool = False,
    words_kind: CellKind = CellKind.DIGIT,
    start: bool = False,
) -> Cell:
    """Single home for building one raised or lowered digit cell for any Unicode `Nd` numeral system:
    plain `d` (`words_kind`) carrying its raised form (`up`) at both points: the Cased key keeps the form,
    the Words key folds it (`cost._form_digit`). Shared by gold caret exponents, output `<sup>`/`<sub>` marks,
    and math scripts."""
    if (
        words_kind == CellKind.LOW
    ):  # a lowered digit keeps its glyph; the Words key folds it (`cost._form_digit`)
        return Cell(
            script_digit_sym(d, lowered=lowered),
            CellKind(words_kind),
            i,
            start=start,
            end=end,
            free=free,
            group=group,
        )
    return Cell(d, CellKind(words_kind), i, start=start, end=end, free=free, group=group, up=not lowered)


def _emit_raised_digit_mark(
    out: list[Cell], tokens: list[Token], gold: bool, i: int, t: Token, group: int
) -> bool:
    """Emit cells for a raised-digit Mark (`<sup>2</sup>`, `^٢`); return True if handled."""
    if gold and t.canon and all(ucd.isdigit(ch) for ch in t.canon):
        for x, d in enumerate(t.canon):
            if i == 0:
                out.append(
                    Cell(
                        script_digit_sym(d),
                        CellKind.MARK,
                        i,
                        start=x == 0,
                        end=x == len(t.canon) - 1,
                        free=False,
                        group=group,
                    )
                )
            else:
                out.append(script_digit_cell(d, i, x == len(t.canon) - 1, False, group))
        return True
    if (
        not gold
        and t.text
        and no_alnum_or_raised(t.text)
        and set_off_from_word(tokens, i)
    ):
        is_lowered = "sub" in t.markup
        for x, ch in enumerate(t.text):
            sym_ch = script_digit_sym(ch, lowered=is_lowered)
            out.append(
                Cell(
                    sym_ch,
                    CellKind.CHAR,
                    i,
                    start=x == 0,
                    end=x == len(t.text) - 1,
                    free=False,
                    group=group,
                )
            )
        return True
    if not gold and raised_run(t.text):
        leaves = not inside_word(tokens, i) and not set_off_from_word(tokens, i)
        for x, d in enumerate(t.text):
            out.append(
                Cell(d, CellKind.MARK, i, start=x == 0, end=x == len(t.text) - 1, free=leaves, group=group)
            )
        return True
    if (
        not gold
        and ucd.isdecimal(t.canon)
        and len(t.canon) <= caps.EXPONENT_DIGITS
        and i > 0
        and tokens[i - 1].cls == QTY
        and tokens[i - 1].end == t.start
        and "sub" not in tokens[i - 1].markup
    ):
        for x, d in enumerate(t.canon):
            out.append(script_digit_cell(d, i, x == len(t.canon) - 1, True, group, words_kind=CellKind.NUM))
        return True
    if (
        not gold
        and ucd.isdecimal(t.canon)
        and len(t.canon) <= caps.EXPONENT_DIGITS
    ):
        leaves = not inside_word(tokens, i) and not set_off_from_word(tokens, i)
        for x, d in enumerate(t.canon):
            if t.math and i > 0 and tokens[i - 1].cls == SYM:
                out.append(script_digit_cell(d, i, x == len(t.canon) - 1, False, group))
            else:
                out.append(
                    Cell(
                        script_digit_sym(d),
                        CellKind.MARK,
                        i,
                        start=x == 0,
                        end=x == len(t.canon) - 1,
                        free=leaves,
                        group=group,
                    )
                )
        return True
    return False


def _emit_cased_mark(
    out: list[Cell],
    tokens: list[Token],
    gold: bool,
    i: int,
    t: Token,
    group: int,
    *,
    space_charged: bool = True,
) -> bool:
    """Emit cells for a Mark token from Cased on (when not an isotope mass or digit-between mark)."""
    if not gold and sup_digits(tokens, i):
        in_word = space_charged and inside_word(tokens, i)
        unit_exp = unit_exponent_mark(tokens, i)
        leaves = not (unit_exp or set_off_from_word(tokens, i))
        if unit_exp and out and out[-1].tok == i - 1:
            out[-1] = out[-1]._replace(end=False)
        for x, d in enumerate(t.canon):
            out.append(
                Cell(
                    script_digit_sym(d) if ucd.isdecimal(d) else d,
                    CellKind.MARK,
                    i,
                    start=False,
                    end=x == len(t.canon) - 1,
                    free=False,
                    group=group,
                )
                if in_word
                else script_digit_cell(d, i, x == len(t.canon) - 1, leaves, group)
            )
        return True
    return _emit_raised_digit_mark(out, tokens, gold, i, t, group)


def mark_cells(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    t: Token,
    group: int,
    flags=None,
) -> bool:
    """reader.md (marks_compared): page marks free when glued at word end; gold marks exact."""
    tokens, gold, cased = ctx.tokens, ctx.gold, ctx.cased
    if flags is not None and (i, t.start) in flags.skip_at:
        return True
    mark_info = flags.mark_at.get((i, t.start)) if flags is not None else None
    cls = MARK if mark_info is not None else t.cls
    canon = mark_info[0] if mark_info is not None else t.canon
    markup = mark_info[1] if mark_info is not None else t.markup
    if (
        gold
        and cls == MARK
        and cased
        and ctx.space_charged
        and t.text
        and no_alnum_or_raised(t.text)
        and (bool(markup & {"sup", "sub"}) or t.inline_mark)
    ):
        # a raised or inline mark the claim writes (`Name <sup>‡</sup>`, `word*`) is a cell it must meet
        up = bool(markup & {"sup", "sub"}) and not t.inline_mark
        for j, ch in enumerate(t.text):
            out.append(
                Cell(ch, CellKind.MARK, i, j == 0, j == len(t.text) - 1, False, group, touch=True, up=up)
            )
        return True
    if (
        not gold
        and cls == MARK
        and cased
        and ctx.space_charged
        and t.text
        and no_alnum_or_raised(t.text)
        and i > 0
        # (glued only: a run set off by a blank is a token of its own, no free mark)
        and tokens[i - 1].end == tokens[i].start
        and tokens[i - 1].cls not in (SPACE, BREAK)
    ):
        # A raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it is a Mark with a free
        # blank before it; at Exact it stays a plain glued run (`2.61***` vs `2.61$^{***}$`).
        if cased and tokens[i - 1].cls != SPACE:
            out.append(
                Cell(
                    SPACE_SYM,
                    CellKind.SPACE,
                    i,
                    start=False,
                    end=False,
                    free=True,
                    group=group,
                    optional=True,
                )
            )
        for j, ch in enumerate(t.text):
            out.append(
                Cell(
                    ch,
                    CellKind.MARK if cased else CellKind.CHAR,
                    i,
                    start=j == 0,
                    end=j == len(t.text) - 1,
                    free=cased,
                    group=group,
                    touch=True,
                    up=not (t.inline_mark or "inline_mark" in markup),  # written raised, or as a plain glyph
                )
            )
        return True
    if (
        cls == MARK
        and cased
        and ctx.marks_free
        and not (not gold and between_digits(tokens, i))
        and not (gold and raised_run(t.text) and "sup" not in markup)
        and not _isotope_mass(ctx.pieces, x)
    ):
        if mark_info is not None:
            for j, d in enumerate(canon):
                out.append(script_digit_cell(d, i, j == len(canon) - 1, True, group))
            return True
        return _emit_cased_mark(out, tokens, gold, i, t, group, space_charged=ctx.space_charged)
    return False
