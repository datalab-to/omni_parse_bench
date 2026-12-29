"""Space cells, free-space context, blank-run folds, and combining-mark rejoining."""

from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    ASCII_CLOSERS,
    ASCII_OPENERS,
    CJK_MAGNITUDES,
    CLOSING_QUOTES,
    DAGGERS,
    DECIMAL_POINT_COMMA,
    MINUS_SIGNS,
    RAISED_EXPONENT_SIGNS,
    SLASHES,
    STRIKE_MARKUP,
    digit_script,
    is_combining_mark,
    is_raised_non_mark_symbols,
)

from ...reading import caps, classes
from ...reading.reader import (
    BREAK,
    BULLET,
    CONTENT,
    MARK,
    QTY,
    SPACE,
    SYM,
    WORD,
    Token,
)
from ..core import PAIR_SPAN
from .breaks import seams
from .cell import EXACT, KIND_LIST_NUM_CHAR, SPACE_SYM, Cell, CellContext, CellKind, cell_as
from .raised import drawn_script_digit, rejoined_mark
from .roles import digit_mark_seam, merge_role, role_change
from .units import binary_pm, range_joiner, signed_after_unit


def _word_seam(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: both tokens beside the space at `i` are word/quantity tokens (one home:
    the reader's token class; a `Qty` opening with a currency/sign symbol like `€.5` opens on a symbol).
    Two `Qty` tokens in distinct decimal numeral systems (`7 ٧` vs `7٧`) never glue without the blank."""
    if not (
        0 < i < len(tokens) - 1
        and tokens[i - 1].cls in (WORD, QTY)
        and tokens[i + 1].cls in (WORD, QTY)
        and (tokens[i + 1].cls != QTY or ucd.isdigit(tokens[i + 1].text[:1]))
    ):
        return False
    left, right = tokens[i - 1], tokens[i + 1]
    if left.cls == QTY and right.cls == QTY:
        lch, rch = left.canon[-1:], right.canon[:1]
        if classes.numeral_system_change(lch, rch):
            return False
    return True


def _comma_between_numbers(tokens: list[Token], i: int) -> bool:
    """The blank at `i` follows a comma glued to a number and stands before a number: without it the reader
    reads one quantity (`1.13,3.99`, digits with a comma between them), so the blank costs one
    (laws.md#a-blank-is-free-exactly-when-removing-it-leaves-the-token-sequence-unchanged)."""
    return (
        i >= PAIR_SPAN
        and i + 1 < len(tokens)
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text == ","
        and tokens[i - PAIR_SPAN].cls == QTY
        and tokens[i - PAIR_SPAN].end == tokens[i - 1].start
        and tokens[i + 1].cls == QTY
        and ucd.isdigit(tokens[i + 1].text[:1])
    )


def _wrap_blank(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: the blank at `i` follows a hyphen that closes a word and precedes a letter (a
    line-end wrap candidate, `Anglo- Saxon`). The wrap reading (the same case on both sides is a
    Wrap, mixed case a compound hyphen) comes before the space charge and is not changed by it: this blank is
    no leftover blank beside punctuation, so the word-seam rule does not free it."""
    if i < PAIR_SPAN or i + 1 >= len(tokens):
        return False
    hyphen, before, after = tokens[i - 1], tokens[i - 2], tokens[i + 1]
    return (
        hyphen.cls == SYM
        and hyphen.text == "-"
        and before.cls == WORD
        and after.cls == WORD
        and ucd.isalpha(after.text[:1])
    )


def number_follows(tokens: list[Token], j: int) -> bool:
    """Whether a number starts at or after `tokens[j]`, past blanks and one sign or point (`.5`, `-5`)."""
    while j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    glued = j + 1 < len(tokens) and tokens[j].end == tokens[j + 1].start
    if j < len(tokens) and tokens[j].cls == SYM and glued:
        j += 1
    # (a raised or lowered run, `kg\u207b\u00b9`, is a unit's exponent, not a number)
    first = tokens[j].text[:1] if j < len(tokens) and tokens[j].cls == QTY else ""
    return bool(first) and (ucd.isdecimal(first) or first in DECIMAL_POINT_COMMA)


def _number_letters_seam(tokens: list[Token], i: int) -> bool:
    """Whether the blank at `i` stands between a number and a run of one to three letters (`5 kg`, `kg 5`,
    `pay 10 now`, `AB4F 8`): an ordinary blank, one edit when absent on one side (a run of
    letters glued to a number), whatever role the glued reading would have."""
    prev, nxt = tokens[i - 1], tokens[i + 1]

    def letters(text: str, end: bool) -> int:
        n = 0
        for ch in reversed(text) if end else text:
            if not (ucd.isalpha(ch) and classes.script_class(ch) == classes.SPACED):
                break
            n += 1
        return n

    def number(t: Token, end: bool) -> bool:
        edge = t.text[-1:] if end else t.text[:1]
        return t.cls in (QTY, WORD) and bool(edge) and (ucd.isdigit(edge) or ucd.isnumeric(edge))

    nxt_s = nxt.canon if nxt.canon and not nxt.text.isascii() else nxt.text
    lead = letters(nxt_s, False)
    after = nxt.cls == WORD and lead >= 1 and lead == len(nxt_s)
    if after:
        # (a run before another number, `100 ABC .5`, may be that number's currency code: a role change)
        after = not number_follows(tokens, i + 2)
    prev_s = prev.canon if prev.canon and not prev.text.isascii() else prev.text
    tail = letters(prev_s, True)
    # (a run that follows a number, `5m 2`, `5 kg 2`, is that number's unit: its blank is the role change's)
    alone = i < PAIR_SPAN or tokens[i - PAIR_SPAN].cls == SPACE or tokens[i - PAIR_SPAN].end != prev.start
    before = prev.cls == WORD and tail >= 1 and tail == len(prev_s) and alone
    return (number(prev, True) and after) or (before and number(nxt, False))


def _raised_run_beside(tokens: list[Token], i: int) -> bool:
    """Whether the blank at `i` stands between a raised or lowered digit run glued to a word and a word or
    number on its other side (`x\u00b2 y`, `x \u00b2y`): without the blank the run would be glued on both
    sides and read otherwise, so the blank costs (blank cost). Beside a sign the reading is the same with
    and without it (`x\u00b2 \u2264 1` is `x\u00b2\u22641`), so it is free."""
    if not 0 < i < len(tokens) - 1:
        return False
    prev, nxt = tokens[i - 1], tokens[i + 1]
    if drawn_script_digit(prev, -1):
        return (
            nxt.cls in (WORD, QTY)
            and i >= PAIR_SPAN
            and tokens[i - PAIR_SPAN].cls in (WORD, QTY)
            and tokens[i - PAIR_SPAN].end == prev.start
        )
    if nxt.cls != MARK and drawn_script_digit(nxt, 0):
        return (
            prev.cls in (WORD, QTY)
            and i + PAIR_SPAN < len(tokens)
            and tokens[i + PAIR_SPAN].cls in (WORD, QTY)
            and tokens[i + PAIR_SPAN].start == nxt.end
        )
    return False


def _tex_blank(tokens: list[Token], i: int) -> bool:
    """Whether the blank at `i` is one TeX sets beside an operator: it has no character of the text."""
    return tokens[i].start == tokens[i].end and SYM in (
        tokens[i - 1].cls if i > 0 else "",
        tokens[i + 1].cls if i + 1 < len(tokens) else "",
    )


def _space_is_free(
    tokens: list[Token],
    i: int,
    *,
    cased: bool,
    marks_free: bool = True,
    space_charged: bool = True,
    space_charged_words: bool = True,
) -> bool:
    """Whether the space token at `i` is free to insert or delete."""
    letters_only = space_charged_words
    if letters_only or space_charged:
        newline_bullet = tokens[i].soft and i + 1 < len(tokens) and tokens[i + 1].cls == BULLET
        free = cased and (
            newline_bullet
            or _space_free_context(tokens, i, marks_free=marks_free, space_charged=True)
        )
        if (
            letters_only
            and not _word_seam(tokens, i)
            and not _wrap_blank(tokens, i)
            and not digit_mark_seam(tokens, i)
            and not _comma_between_numbers(tokens, i)
        ):
            return cased
        if letters_only and _wrap_blank(tokens, i):
            return cased
        return free
    joined = tokens[i].cls == SPACE and (
        _script_free(tokens, i) or _cjk_latin(tokens, i) or _cjk_cjk(tokens, i)
    )
    after_mark = marks_free and (
        (i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK)
    )
    return (cased and (joined or after_mark)) or (
        marks_free
        and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        and not digit_mark_seam(tokens, i)
    )


def space_cells(
    out: list[Cell],
    ctx: CellContext,
    i: int,
    group: int,
    seen: tuple | None,
) -> None:
    """The cell of a space token under the typed law flags: free or charged, exact in a role change, with
    its window edges."""
    tokens, gold, cased = ctx.tokens, ctx.gold, ctx.cased
    if tokens[i].cls == SPACE and bar_blank(tokens, i):
        # a typed blank beside a fraction bar between two numbers is a character (`1 / 2` is not `1/2`): the
        # box's edge blanks belong to a rendered fraction, never to a typed slash
        out.append(Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=False, group=group))
        return
    free = _space_is_free(
        tokens,
        i,
        cased=cased,
        marks_free=ctx.marks_free,
        space_charged=ctx.space_charged,
        space_charged_words=ctx.space_charged_words,
    )
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if _raised_run_beside(tokens, i) and not _tex_blank(tokens, i):
        free = False  # no blank beside a raised or lowered run is free (the blank TeX sets has no width)
    if (
        prev is not None
        and nxt is not None
        and prev.cls == QTY
        and nxt.text[:1] in CJK_MAGNITUDES
        and nxt.cls == WORD
    ):
        # a blank between a number and a CJK magnitude (`2100 万`) is one edit, never exact
        out.append(Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=False, group=group))
    elif not tokens[i].math and _raised_run_beside(tokens, i):
        # no blank beside a raised or lowered run is free: it costs one, as the blank beside any exact cell
        out.append(Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=False, group=group))
    elif (
        prev is not None
        and nxt is not None
        and (merge_role(tokens, i) or role_change(tokens, i))
        and not _number_letters_seam(tokens, i)
        and not tokens[i].math
    ):
        # the space between a word and a Currency or a Code is exact (deleting it merges two
        # roles)
        out.append(Cell(SPACE_SYM, CellKind.EXACT_SPACE, i, True, True, False, group))
    else:
        # laws.md (D8): output SPACE start/end=False (except beside Mark); gold True.
        edge = not (not gold and ctx.space_charged)
        # the law's windows are runs of tokens (1128): a window that opens on a Mark holds the space after it,
        # one that closes on a Mark the space before it
        if not edge:
            after = i > 0 and tokens[i - 1].cls == MARK
            # the blank after a Mark that opens a table cell is that cell's: the group of the content that
            # follows
            moved = (
                after
                and ctx.cell_windows
                and seen is not None
                and i + 1 < len(tokens)
                and tokens[i + 1].cls in CONTENT
                and tokens[i + 1].cell != seen[0]
                and not seams(seen[0], tokens[i + 1].cell, seen[1])
            )
            out.append(
                Cell(
                    SPACE_SYM,
                    CellKind.SPACE,
                    i,
                    after,
                    i + 1 < len(tokens) and tokens[i + 1].cls == MARK,
                    free,
                    group + 1 if moved else group,
                    optional=free,
                )
            )
        else:
            out.append(Cell(SPACE_SYM, CellKind.SPACE, i, edge, edge, free, group, optional=free))


def rejoin_combining_marks(
    out: list[Cell],
    tokens: list[Token],
    cased: bool,
    *,
    space_charged: bool = True,
) -> list[Cell]:
    """A blank before a combining mark is an extraction artifact: the mark rejoins its base."""
    if space_charged:
        merged: list[Cell] = []
        x = 0
        # A blank BEFORE a combining mark (Mn/Mc) rejoins the mark to its base, blank after them.
        while x < len(out):
            c = out[x]
            if (
                x > 0
                and out[x - 1].kind == "c"
                and x + PAIR_SPAN < len(out)
                and c.kind == "c"
                and not ucd.isspace(c.sym)
                and out[x + 1].kind == "s"
                and out[x + 1].sym == " "
                and out[x + PAIR_SPAN].kind == "c"
                and is_combining_mark(out[x + 2].sym[:1])
                and tokens[out[x + 1].tok].cls == SPACE
            ):
                sym = c.sym
                end = c.end
                y = x
                while (
                    y + PAIR_SPAN < len(out)
                    and out[y + 1].kind == "s"
                    and out[y + 1].sym == " "
                    and out[y + PAIR_SPAN].kind == "c"
                    and is_combining_mark(out[y + PAIR_SPAN].sym[:1])
                    and tokens[out[y + 1].tok].cls == SPACE
                ):
                    sp, mk = out[y + 1], out[y + PAIR_SPAN]
                    sym = ucd.normalize("NFC", sym + mk.sym)
                    end = mk.end
                    merged.append(
                        sp._replace(
                            start=False, end=False, free=cased or sp.free, optional=cased or sp.optional
                        )
                    )
                    y += PAIR_SPAN
                merged.append(cell_as(c, c.kind, sym, end=end))
                x = y + 1
                continue
            merged.append(c)
            x += 1
        out = merged
    return out


def fullwidth_blanks(
    out: list[Cell], tokens: list[Token], cased: bool, *, space_charged: bool = True
) -> list[Cell]:
    """A fullwidth mark carries its typographic blank, a free optional one."""
    if cased and space_charged:
        grown: list[Cell] = []
        # A fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is
        # `(1，2)`)
        for c in out:
            grown.append(c)
            t = tokens[c.tok]
            if (
                (t.typo_dash or t.fullwidth_sep)
                and c.end
                and (
                    (c.kind == "c" and t.cls == SYM and t.canon not in MINUS_SIGNS)
                    or (t.cls == QTY and c.sym == "," and c.kind in KIND_LIST_NUM_CHAR)
                )
            ):
                grown.append(
                    Cell(SPACE_SYM, CellKind.SPACE, c.tok, False, False, True, c.group, optional=True)
                )
        out = grown
    return out


_CLOSING_QUOTES = frozenset(CLOSING_QUOTES)  # quotes as folded, curly closers


def _free_raised_run(tokens: list[Token], first: int, last: int) -> bool:
    """Whether the raised run of tokens `first`..`last` may be left out: it is at most `caps.MAX_MARK_RUN`
    characters, or one word of at most `caps.INTERLINE_CHARS` characters directly after a struck run
    (`<del>x</del><sup>y</sup>`, an interlined correction). A longer one is page text; a run made only of
    symbols outside `FOOTNOTE_MARKS` (such as `#`) is never a footnote mark."""
    text = "".join(tokens[k].text for k in range(first, last + 1)).strip()
    if not text.isascii():
        text = ucd.normalize("NFC", text)
    if is_raised_non_mark_symbols(text):
        return False
    if len(text) <= caps.MAX_MARK_RUN:
        return True
    if len(text) > caps.INTERLINE_CHARS or any(ucd.isspace(ch) for ch in text):
        return False
    k = first - 1
    while k >= 0 and tokens[k].cls == SPACE:
        k -= 1
    return k >= 0 and bool(tokens[k].markup & STRIKE_MARKUP)


def affiliation_marks_free(
    out: list[Cell],
    tokens: list[Token],
    gold: bool,
    cased: bool,
    *,
    space_charged: bool = True,
) -> list[Cell]:
    """reader.md (marks_compared): page-only glued raised affiliation/footnote marks (<= 3 chars, or <= 12
    after struck run) are free to leave out from Cased on."""
    if not gold and cased and space_charged:
        # A run of raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`,
        # `<sup>abc</sup>`) is an affiliation or footnote mark: free to leave out from Cased on
        lead: dict[int, bool] = {}
        free_tok: set[int] = set()
        for c in out:
            t = tokens[c.tok]
            if "sup" in t.markup and t.cls in (WORD, SYM) and (c.kind not in EXACT or c.kind == "d"):
                x = c.tok
                while x > 0 and (
                    ("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start)
                    or (tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - PAIR_SPAN].markup)
                ):
                    x -= 1
                glued = (
                    x > 0
                    and tokens[x - 1].cls == WORD
                    and tokens[x - 1].end == tokens[x].start
                    and "sup" not in tokens[x - 1].markup
                ) or (
                    # a closing quote glued before the run (`”<sup>a</sup>a`): the mark of the quoted words
                    x > 0
                    and tokens[x - 1].cls == SYM
                    and tokens[x - 1].text in _CLOSING_QUOTES
                    and tokens[x - 1].end == tokens[x].start
                    and "sup" not in tokens[x - 1].markup
                )
                # a run set off by a blank from its word is a token of its own, no affiliation mark
                apart = False
                y = c.tok
                while y + 1 < len(tokens) and (
                    ("sup" in tokens[y + 1].markup and tokens[y + 1].start == tokens[y].end)
                    or (
                        tokens[y + 1].cls == SPACE
                        and y + PAIR_SPAN < len(tokens)
                        and "sup" in tokens[y + PAIR_SPAN].markup
                    )
                ):
                    y += 1
                # law script-forms: a mark stands at a word's end, before a blank, punctuation or the line
                # end; a sign glued between the run and a letter or digit (`e^q-x`) makes it no end
                before_word = (
                    y + PAIR_SPAN < len(tokens)
                    and tokens[y + 1].cls == SYM
                    and tokens[y + 1].start == tokens[y].end
                    and tokens[y + 1].text in RAISED_EXPONENT_SIGNS + MINUS_SIGNS
                    and tokens[y + PAIR_SPAN].cls in (WORD, QTY)
                    and tokens[y + PAIR_SPAN].start == tokens[y + 1].end
                )
                lead[c.tok] = (glued or apart) and not before_word and _free_raised_run(tokens, x, y)
                if apart:
                    free_tok.add(x - 1)  # the blank before the run goes with it
                if lead[c.tok]:
                    # the run's own blanks
                    free_tok.update(y for y in range(x, c.tok + 1) if tokens[y].cls == SPACE)
        # (a digit of the run is exact, it stays: it only touches its word, as a gold's raised glyph is the
        # same exponent: `Ca<sup>2+</sup>` and `Ca²⁺`)
        out = [
            (c._replace(touch=True) if c.kind == "d" else c._replace(free=True, optional=c.kind == "s"))
            if (lead.get(c.tok) if c.kind == "d" else (lead.get(c.tok) or c.tok in free_tok))
            else c
            for c in out
        ]
    return out


def break_blank_free(
    tokens: list[Token],
    i: int,
    *,
    space_charged: bool = True,
    space_charged_words: bool = True,
    marks_free: bool = True,
) -> bool:
    """Whether the in-block line break at `i` is a free blank: as the blank law frees a space there (a blank
    beside punctuation, a bracket or a symbol; a script written without blanks; the other contexts of
    `_space_free_context`). Between two words or numbers it is a blank that costs one."""
    if not space_charged:
        return True
    if space_charged_words and not (
        _word_seam(tokens, i) or _wrap_blank(tokens, i) or digit_mark_seam(tokens, i)
    ):
        return True
    return _space_free_context(tokens, i, marks_free=marks_free, space_charged=space_charged)


def _cjk_cjk(tokens: list[Token], i: int) -> bool:
    """A space between two Han or kana characters (`classes.CHARACTER`), which carry no word spaces
    (the locator's blank family; under `space_one_sided` too)."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    a_s = a.canon if a.canon and not a.text.isascii() else a.text
    b_s = b.canon if b.canon and not b.text.isascii() else b.text
    return (
        a.cls == WORD
        and bool(a_s)
        and classes.script_class(a_s[-1]) == classes.CHARACTER
        and b.cls == WORD
        and bool(b_s)
        and classes.script_class(b_s[0]) == classes.CHARACTER
    )


def _cjk_latin(tokens: list[Token], i: int) -> bool:
    """A space between a character-script word (`CHARACTER`) and a spaced-script word
    or decimal digit (`SPACED`, `is_digit`), by `classes.script_class`."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]

    def unspaced(t: Token, end: int) -> bool:
        s = t.canon if t.canon and not t.text.isascii() else t.text
        return (
            t.cls == WORD and bool(s) and classes.script_class(s[end]) == classes.CHARACTER
        )

    def spaced_or_digit(t: Token, end: int) -> bool:
        if not t.text or t.cls not in (WORD, QTY):
            return False
        text = t.canon if t.cls == WORD and t.canon and not t.text.isascii() else t.text
        if end == 0 and t.cls == QTY:
            # the sign after a Han letter is glued to its number
            text = text.lstrip(ARITHMETIC_SIGNS) or text
        ch = text[end]
        return classes.is_decimal_digit(ch) or (
            classes.is_base_letter(ch) and classes.script_class(ch) == classes.SPACED
        )

    return (unspaced(a, -1) and spaced_or_digit(b, 0)) or (spaced_or_digit(a, -1) and unspaced(b, 0))


_DAGGERS = frozenset(DAGGERS)


def _space_free_context(
    tokens: list[Token],
    i: int,
    *,
    marks_free: bool = True,
    space_charged: bool = True,
) -> bool:
    """Contexts where a space edit stays free from Cased on, on either side: a space
    beside a Mark that is left out of the reading; between Han/kana, Hangul or phrase-spaced
    clusters or beside a Latin letter or digit (reader); next to a script written without word spaces
    (script-free)."""
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        marks_free
        and ((prev is not None and prev.cls == MARK) or (nxt is not None and nxt.cls == MARK))
        and not digit_mark_seam(tokens, i)
    ):
        # no special case for a claim of Marks only: its blanks beside a Mark are as free as with a
        # word around it
        return True
    if prev is None or nxt is None:
        return False
    if _script_free(tokens, i) or _cjk_latin(tokens, i):
        return True
    if (
        prev.cls == nxt.cls == QTY
        and ucd.isdigit(prev.canon[-1:])
        and ucd.isdigit(nxt.canon[:1])
        and digit_script(prev.canon[-1:]) != digit_script(nxt.canon[:1])
    ):
        return (
            True  # a change of numeral system is a token edge: the blank between two numbers keeps the tokens
        )
    if space_charged and nxt.text and is_combining_mark(nxt.text[0]):
        # /K: a blank before ANY combining mark (Mn/Mc), also after a base+vowel+tone stack, is an
        # artifact: free from Cased on, one edit at Exact
        return True
    if (
        space_charged
        and nxt.cls == SYM
        and nxt.text in _DAGGERS
        and prev.cls in (WORD, SYM)
        and not ucd.isspace(nxt.text)
    ):
        # every form: a blank before a dagger-class glyph (the plain form of a raised mark) is
        # free from Cased on, one edit at Exact
        return True
    if binary_pm(tokens, i - 1) or binary_pm(tokens, i + 1):
        return True  # the blanks of a binary ± or ∓ between two Numbers are typographic
    if range_joiner(tokens, i - 1) or range_joiner(tokens, i + 1):
        return True  # and those of a range joiner between two Numbers (num-range)
    if space_charged and (
        (prev.cls == SYM and prev.text in _INNER_OPEN) or (nxt.cls == SYM and nxt.text in _INNER_CLOSE)
    ):
        # a blank on the INNER side of a bracket is typographic, free from Cased on (one edit at Exact)
        return True
    if prev.typo_dash or nxt.typo_dash:
        # the spacing of an em or en dash is typographic, free both ways from Cased on
        return True

    def unspaced(t: Token, end: int) -> bool:
        s = t.canon if t.canon and not t.text.isascii() else t.text
        return (
            t.cls == WORD
            and bool(s)
            and ucd.isalpha(s[end])
            and classes.script_class(s[end]) != classes.SPACED
        )

    if (
        space_charged
        and prev.text
        and all(is_combining_mark(ch) for ch in prev.text)
        and not rejoined_mark(tokens, i - 1)
    ):
        # Only a blank BEFORE a combining mark is an artifact; one after a dependent sign, before a
        # letter, costs
        return False
    return unspaced(prev, -1) or unspaced(nxt, 0)


def bar_blank(tokens: list[Token], i: int, raised: bool = False) -> bool:
    """Whether the blank at `i` stands next to a typed slash that has a number on each far side (blanks
    between them aside). With `raised`, only when a far side is a raised or lowered digit run (`¹ /₄`)."""

    def number(j: int, step: int) -> int:
        """2 for a raised or lowered digit run, 1 for a quantity, else 0."""
        while 0 <= j < len(tokens) and tokens[j].cls == SPACE:
            j += step
        if not 0 <= j < len(tokens):
            return 0
        t = tokens[j]
        if t.cls == QTY:
            return 1
        return 2 if t.cls in (MARK, SYM) and bool(t.text) and all(ucd.isdigit(ch) for ch in t.text) else 0

    for j in (i - 1, i + 1):
        if 0 <= j < len(tokens) and tokens[j].cls == SYM and tokens[j].text in SLASHES:
            a, b = number(j - 1, -1), number(j + 1, 1)
            if a and b and (not raised or PAIR_SPAN in (a, b)):
                return True
    return False


def _script_free(tokens: list[Token], i: int) -> bool:
    """A space between two phrase-spaced clusters."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    return a.cls == WORD and b.cls == WORD and a.script == b.script == "phrase"


_INNER_OPEN, _INNER_CLOSE = frozenset(ASCII_OPENERS), frozenset(ASCII_CLOSERS)


def _inside_fraction(pieces: list, x: int) -> bool:
    """Whether the blank piece `x` stands in a fraction `n / d` of the maths pieces, beside its bar."""

    def number(k: int) -> bool:
        return 0 <= k < len(pieces) and pieces[k][1].cls == QTY and ucd.isdecimal(pieces[k][1].canon[-1:])

    def bar(k: int) -> bool:
        return 0 <= k < len(pieces) and pieces[k][1].canon == "/" and pieces[k][1].cls != SPACE

    return (number(x - 1) and bar(x + 1)) or (bar(x - 1) and number(x + 1))


def _box_edge_unglued(ctx: CellContext, x: int) -> bool:
    """Whether the blank piece `x` is the leading or trailing edge blank of a maths token's box and no content
    touches the token on that side."""
    pieces, tokens = ctx.pieces, ctx.tokens
    i = pieces[x][0]
    lead = x == 0 or pieces[x - 1][0] != i
    trail = x + 1 == len(pieces) or pieces[x + 1][0] != i
    if lead and not trail:
        before = tokens[i - 1] if i > 0 else None
        return not (before and before.cls not in (SPACE, BREAK) and before.end == tokens[i].start)
    if trail and not lead:
        return not (
            i + 1 < len(tokens)
            and tokens[i + 1].cls not in (SPACE, BREAK)
            and tokens[i + 1].start == tokens[i].end
        )
    return False


def blank_cells(
    out: list[Cell], ctx: CellContext, x: int, i: int, t: Token, group: int, seen: tuple | None
) -> bool:
    """The cells of a blank or a signed number after a unit (a Mathblank, a Mark blank, a space): True when it
    emitted them, False when it did not."""
    tokens = ctx.tokens
    is_mathblank = t.mathblank or "mathblank" in t.markup
    is_boxblank = t.boxblank or "boxblank" in t.markup
    if t.cls == SPACE and is_mathblank:
        # laws.md: edge blank at start/end of text is free on both sides.
        text_edge = x == 0 or x == len(ctx.pieces) - 1
        if not is_boxblank and _inside_fraction(ctx.pieces, x):
            return True  # a blank inside a fraction's writing is no cell: the fraction is one atom
        if is_boxblank and _box_edge_unglued(ctx, x):
            return True  # a box's edge blank keeps it apart from a glued neighbour, nothing else
        free = not is_boxblank or text_edge
        out.append(
            Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=free, group=group, optional=free)
        )
        return True
    if t.cls == SPACE and "mark_blank" in t.markup:
        # a Mark read as the text view writes it: the blank is the Mark's own, never free
        out.append(Cell(SPACE_SYM, CellKind.SPACE, i, start=False, end=False, free=False, group=group))
        return True
    if t.cls == SPACE and signed_after_unit(tokens, i):
        # the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
        out.append(Cell(SPACE_SYM, CellKind.EXACT_SPACE, i, start=True, end=True, free=False, group=group))
        return True
    if t.cls == SPACE:
        space_cells(out, ctx, i, group, seen)
        return True
    return False
