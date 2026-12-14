"""Space cells, free-space context, blank-run folds, and combining-mark rejoining."""

import unicodedata

from ...reading import caps, fold, reader
from ...reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, Token, charscripts
from ..core import EXACT, Cell, CellContext
from ..cost import script_glyph
from .breaks import seams
from .raised import raised_run_token, rejoined_mark
from .roles import merge_role, role_change
from .units import binary_pm, signed_after_unit, trailing_unit_gap
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    ASCII_CLOSERS,
    ASCII_OPENERS,
    BULLETS,
    CLOSING_QUOTES,
    DAGGERS,
    MINUS_SIGNS,
    is_raised_non_mark_symbols,
)


def _word_seam(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: the characters on both sides of the space at `i` are letters or digits of any
    script (a combining mark counts as its base letter). No token beside it (a space at an edge), a Mark or a
    Math is no seam."""
    if i == 0 or i + 1 >= len(tokens):
        return False
    prev, nxt = tokens[i - 1], tokens[i + 1]
    if (
        prev.cls in (MARK, MATH, SPACE, BREAK)
        or nxt.cls in (MARK, MATH, SPACE, BREAK)
        or not prev.text
        or not nxt.text
    ):
        return False
    # the base of a trailing mark
    last = next(
        (ch for ch in reversed(prev.text) if unicodedata.category(ch) not in ("Mn", "Mc", "Me")),
        prev.text[-1],
    )
    first = nxt.text[0]
    return (last.isalnum() or unicodedata.category(last) in ("Mn", "Mc", "Me")) and (
        first.isalnum() or unicodedata.category(first) in ("Mn", "Mc", "Me")
    )


def _wrap_blank(tokens: list[Token], i: int) -> bool:
    """`space_charged_words`: the blank at `i` follows a hyphen that closes a word and precedes a letter (a
    line-end wrap candidate, `Anglo- Saxon`). The wrap reading (the same case on both sides is a
    Wrap, mixed case a compound hyphen) comes before the space charge and is not changed by it: this blank is
    no leftover blank beside punctuation, so the word-seam rule does not free it."""
    if i < 2 or i + 1 >= len(tokens):
        return False
    hyphen, before, after = tokens[i - 1], tokens[i - 2], tokens[i + 1]
    return (
        hyphen.cls == SYM
        and hyphen.text == "-"
        and before.cls == WORD
        and after.cls == WORD
        and after.text[:1].isalpha()
    )


def space_cells(
    out: list[Cell],
    ctx: CellContext,
    x: int,
    i: int,
    group: int,
    seen: tuple | None,
) -> None:
    """The cell of a space token under the rule state: free or charged, exact in a role change, with its
    window edges."""
    pieces, tokens, gold, rules, cased, keep_marks = (
        ctx.pieces,
        ctx.tokens,
        ctx.gold,
        ctx.rules,
        ctx.cased,
        ctx.keep_marks,
    )
    # measurement: the space charge reads only at a seam of letters or digits; narrower than `space_charged`,
    # it wins
    letters_only = "space_charged_words" in rules
    if letters_only:
        rules = rules | {"space_charged"}
    unit_gap = False
    if "space_charged" in rules:
        # SP1: every space edit costs one at every level, gold side or output side; SP2: the unambiguous
        # contexts stay free
        unit_gap = "quantity_spec" in rules and trailing_unit_gap(pieces, x)
        # the blank beside a page's blank-field run goes with it
        run_gap = not gold and any(
            0 <= y < len(pieces) and "urun" in pieces[y][1].markup for y in (x - 1, x + 1)
        )
        # a source newline that ends a line and the bullet that starts the next one: the newline is the line
        # start, as a <br> or a block end is (bullet_free)
        newline_bullet = (
            "bullet_free" in rules
            and tokens[i].soft
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == SYM
            and tokens[i + 1].text in BULLETS
        )
        free = cased and (
            unit_gap or run_gap or newline_bullet or _space_free_context(tokens, i, rules, keep_marks)
        )
        if letters_only and not _word_seam(tokens, i) and not _wrap_blank(tokens, i):
            # a blank beside punctuation, a bracket or a symbol is typography: free both ways at every point
            free = True
        elif letters_only and _wrap_blank(tokens, i):
            # a line-end hyphen followed by white space always allows the hyphen-kept reading
            # (`Anglo- Saxon` is `Anglo-Saxon`): the blank is free, the hyphen stays exact; the
            # same-case joined reading is the Wrap's
            free = cased
    elif gold:
        # a space of the gold is free from Cased on (one-sided, or squeezed); S1: beside a Mark from Text on
        free = cased or (
            "quantity_spec" in rules
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    else:
        joined = tokens[i].cls == SPACE and (
            _script_free(tokens, i)
            or ("cjk_latin_space" in rules and _cjk_latin(tokens, i))
            or _cjk_cjk(tokens, i)  # a locator is never stricter than the claim: CJK|CJK blank is free
        )
        # the space after a footnote mark left out of the reading is the mark's, no insertion
        after_mark = (
            "mark_space" in rules
            and not keep_marks
            and i > 0
            and tokens[i - 1].cls == MARK
            and "marks_free" in rules
        )
        # an output space beside a Mark costs nothing to insert, before it as after it
        if (
            "quantity_spec" in rules
            and "mark_space" in rules
            and not keep_marks
            and "marks_free" in rules
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == MARK
        ):
            after_mark = True
        unit_gap = "quantity_spec" in rules and trailing_unit_gap(pieces, x)
        free = (cased and (joined or after_mark or unit_gap or "space_one_sided" not in rules)) or (
            # S1: an output space beside a Mark (read or left out) is free from Text on
            "quantity_spec" in rules
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        gold
        and "digit_runs" in rules
        # deleting the gold space before a letter is free from Cased on
        and "quantity_spec" not in rules
        and prev is not None
        and prev.cls == QTY
        and prev.canon[-1:].isdecimal()
        and nxt is not None
        and nxt.cls == WORD
    ):
        # a space of the gold after a number is exact, as when the number was one atom: `220 qq` is
        # not `220qq`, a word glued to digits
        out.append(Cell(" ", "e", i, True, True, False, group))
    elif (
        gold
        and "quantity_spec" in rules
        and not unit_gap
        and prev is not None
        and nxt is not None
        and (merge_role(tokens, i) or role_change(tokens, i))
    ):
        # the space between a word and a Currency or a Code is exact (deleting it merges two
        # roles)
        out.append(Cell(" ", "e", i, True, True, False, group))
    else:
        # SP: no window of the page opens or closes on a space, which would leave its gold neighbor's
        # blank uncharged
        edge = not (not gold and "space_charged" in rules)
        # the law's windows are runs of tokens (1128): a window that opens on a Mark holds the space after it,
        # one that closes on a Mark the space before it
        if not edge and not keep_marks:
            after = i > 0 and tokens[i - 1].cls == MARK
            # the blank after a Mark that opens a table cell is that cell's: the group of the content that
            # follows
            moved = (
                after
                and "cell_windows" in rules
                and seen is not None
                and i + 1 < len(tokens)
                and tokens[i + 1].cls in CONTENT
                and tokens[i + 1].cell != seen[0]
                and not ("row_windows" in rules and seams(seen[0], tokens[i + 1].cell, seen[1]))
            )
            out.append(
                Cell(
                    " ",
                    "s",
                    i,
                    after,
                    i + 1 < len(tokens) and tokens[i + 1].cls == MARK,
                    free,
                    group + 1 if moved else group,
                )
            )
        else:
            out.append(Cell(" ", "s", i, edge, edge, free, group))


def rejoin_combining_marks(
    out: list[Cell],
    tokens: list[Token],
    rules: frozenset[str],
    cased: bool,
) -> list[Cell]:
    """rule 5 / L2: a blank before a combining mark is an extraction artifact: the mark rejoins its
    base."""
    if "quantity_spec" in rules and "space_charged" in rules:
        merged: list[Cell] = []
        x = 0
        # rule 5 / L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artifact: the mark
        # rejoins its base, the blank is an ordinary space after them
        while x < len(out):
            c = out[x]
            if (
                x > 0
                and out[x - 1].kind == "c"
                and x + 2 < len(out)
                and c.kind == "c"
                and not c.sym.isspace()
                and out[x + 1].kind == "s"
                and out[x + 1].sym == " "
                and out[x + 2].kind == "c"
                and unicodedata.category(out[x + 2].sym[:1]) in ("Mn", "Mc")
                and tokens[out[x + 1].tok].cls == SPACE
            ):
                sp, mk = out[x + 1], out[x + 2]
                sym = fold.nfc(c.sym + mk.sym)
                # the blank goes before the rejoined cluster, so every window that holds the cluster holds it
                merged.append(sp._replace(start=False, end=False, free=cased or sp.free))
                merged.append(c._replace(sym=sym, end=mk.end))
                x += 3
                continue
            merged.append(c)
            x += 1
        out = merged
    return out


def fullwidth_blanks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """D9 under SP: a fullwidth mark carries its typographic blank, a free optional one."""
    if cased and "quantity_spec" in rules and "space_charged" in rules:
        grown: list[Cell] = []
        # D9 under SP: a fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is
        # `(1，2)`)
        for c in out:
            grown.append(c)
            t = tokens[c.tok]
            if (
                "typo_dash" in t.markup
                and c.end
                and (
                    (c.kind == "c" and t.cls == SYM and t.canon not in MINUS_SIGNS)
                    or (t.cls == QTY and c.sym == "," and c.kind in ("l", "n", "c"))
                )
            ):
                grown.append(Cell(" ", "s", c.tok, False, False, True, c.group))
        out = grown
    return out


_CLOSING_QUOTES = frozenset(CLOSING_QUOTES)  # quotes as folded, curly closers


def _free_raised_run(tokens: list[Token], first: int, last: int) -> bool:
    """Whether the raised run of tokens `first`..`last` may be left out: it is at most `caps.MARK_CHARS`
    characters, or one word of at most `caps.INTERLINE_CHARS` characters directly after a struck run
    (`<del>x</del><sup>y</sup>`, an interlined correction). A longer one is page text; a run made only of
    symbols outside `FOOTNOTE_MARKS` (such as `#`) is never a footnote mark."""
    text = "".join(tokens[k].text for k in range(first, last + 1)).strip()
    if is_raised_non_mark_symbols(text):
        return False
    if len(text) <= caps.MARK_CHARS:
        return True
    if len(text) > caps.INTERLINE_CHARS or any(ch.isspace() for ch in text):
        return False
    k = first - 1
    while k >= 0 and tokens[k].cls == SPACE:
        k -= 1
    return k >= 0 and "s" in tokens[k].markup


def affiliation_marks_free(
    out: list[Cell],
    tokens: list[Token],
    gold: bool,
    rules: frozenset[str],
    cased: bool,
) -> list[Cell]:
    """(d): a raised run of at most three characters the page glues after a word (an affiliation or footnote
    mark), or one word of at most twelve right after a struck run, is free to leave out from Cased on."""
    if not gold and cased and "quantity_spec" in rules and "space_charged" in rules:
        # (d): a run of raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`,
        # `<sup>abc</sup>`) is an affiliation or footnote mark: free to leave out from Cased on
        lead: dict[int, bool] = {}
        free_tok: set[int] = set()
        for c in out:
            t = tokens[c.tok]
            if "sup" in t.markup and t.cls in (WORD, SYM) and (c.kind not in EXACT or c.kind == "d"):
                x = c.tok
                while x > 0 and (
                    ("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start)
                    or (tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - 2].markup)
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
                # (2): blank-separated
                apart = (
                    x > 1
                    and tokens[x - 1].cls == SPACE
                    and tokens[x - 2].cls in (WORD, SYM, QTY)
                    and "sup" not in tokens[x - 2].markup
                )
                y = c.tok
                while y + 1 < len(tokens) and (
                    ("sup" in tokens[y + 1].markup and tokens[y + 1].start == tokens[y].end)
                    or (tokens[y + 1].cls == SPACE and y + 2 < len(tokens) and "sup" in tokens[y + 2].markup)
                ):
                    y += 1
                lead[c.tok] = (glued or apart) and _free_raised_run(tokens, x, y)
                if apart:
                    free_tok.add(x - 1)  # the blank before the run goes with it
                if lead[c.tok]:
                    # the run's own blanks
                    free_tok.update(y for y in range(x, c.tok + 1) if tokens[y].cls == SPACE)
        # (a digit of the run is exact, it stays: it only touches its word, as a gold's raised glyph is the
        # same exponent: `Ca<sup>2+</sup>` and `Ca²⁺`)
        out = [
            (c._replace(touch=True) if c.kind == "d" else c._replace(free=True))
            if (lead.get(c.tok) if c.kind == "d" else (lead.get(c.tok) or c.tok in free_tok))
            else c
            for c in out
        ]
    return out


BULLETS = frozenset(BULLETS)


def _cjk_cjk(tokens: list[Token], i: int) -> bool:
    """A space between two Han or kana characters (`charscripts.CHARACTER`), which carry no word spaces
    (the chain's C11 family; a locator under `space_one_sided` too)."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    return (
        a.cls == WORD
        and bool(a.text)
        and charscripts.script_class(a.text[-1]) == charscripts.CHARACTER
        and b.cls == WORD
        and bool(b.text)
        and charscripts.script_class(b.text[0]) == charscripts.CHARACTER
    )


def _cjk_latin(tokens: list[Token], i: int) -> bool:
    """A space between a character- or Hangul-script word (`CHARACTER`, `HANGUL`) and a spaced-script word
    or decimal digit (`SPACED`, `is_digit`), by `charscripts.script_class`."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]

    def unspaced(t: Token, end: int) -> bool:
        return (
            t.cls == WORD
            and bool(t.text)
            and charscripts.script_class(t.text[end]) in (charscripts.CHARACTER, charscripts.HANGUL)
        )

    def spaced_or_digit(t: Token, end: int) -> bool:
        if not t.text or t.cls not in (WORD, QTY):
            return False
        text = t.text
        if end == 0 and t.cls == QTY:
            # the sign after a Han letter is glued to its number
            text = text.lstrip(ARITHMETIC_SIGNS) or text
        ch = text[end]
        return charscripts.is_digit(ch) or (
            charscripts.is_letter(ch) and charscripts.script_class(ch) == charscripts.SPACED
        )

    return (unspaced(a, -1) and spaced_or_digit(b, 0)) or (spaced_or_digit(a, -1) and unspaced(b, 0))


def combining_blanks(pieces):
    """/K,: the edit unit is the grapheme cluster, so a blank before a combining mark
    (Mn/Mc) that the page or the gold writes apart (`ꤢꤨ ꤭`) is an artifact: the mark joins the cluster it
    belongs to, and the blank stays as a cell after it (free from Cased on by `_space_free_context`, one edit
    at Text).: every mark of a stack (`น ี ้`) rejoins in turn."""
    out, x = [], 0
    while x < len(pieces):
        i, t = pieces[x]
        if t.cls != WORD:
            out.append(pieces[x])
            x += 1
            continue
        joined, blanks, y, last = t, [], x, i
        # Note: a line break inside a block is a blank here too (a gold's newline, a page's <br>); a paragraph
        # or cell seam is not
        while (
            y + 2 < len(pieces)
            and len(pieces[y + 1][1].text) == 1
            and pieces[y + 2][1].cls in (WORD, SYM)
            and (
                pieces[y + 1][1].cls == SPACE
                or (pieces[y + 1][1].cls == BREAK and pieces[y + 1][1].block == pieces[y + 2][1].block)
            )
            and pieces[y + 2][1].text
            and unicodedata.category(pieces[y + 2][1].text[0]) in ("Mn", "Mc")
            and pieces[y + 2][1].cell == t.cell
            and pieces[y + 1][0] == last + 1
            and pieces[y + 2][0] == last + 2
            and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in pieces[y + 2][1].text)
        ):
            m = pieces[y + 2][1]
            joined = joined.replace(
                text=fold.nfc(joined.text + m.text),
                canon=fold.nfc(joined.canon + m.canon),
                end=joined.end,
            )
            blanks.append(pieces[y + 1])
            last += 2
            y += 2
        out.append((i, joined))
        out.extend(blanks)
        x = y + 1
    return out


def gold_fill_runs(pieces):
    """a blank-line fill in the gold, a run of three or more underscores with a blank or a boundary on both
    sides (`Code Postal _____ Commune :`), is no text: it is read as absent, with one of its blanks, as the
    page's fill is read (a page without the fill meets the gold, and a page with a fill of any length too).
    Underscores that touch a letter or a digit (`token____`) are text; a gold of only a fill keeps it."""

    def free(x: int, step: int) -> bool:
        at = x + step
        return (
            not 0 <= at < len(pieces)
            or pieces[at][1].cls in (SPACE, BREAK)
            or pieces[at][1].cell != pieces[x][1].cell
        )

    drop, k = set(), 0
    while k < len(pieces):
        if pieces[k][1].cls == SYM and pieces[k][1].text == "_":
            j = k
            while (
                j < len(pieces)
                and pieces[j][1].cls == SYM
                and pieces[j][1].text == "_"
                and pieces[j][1].cell == pieces[k][1].cell
            ):
                j += 1
            if j - k >= 3 and free(k, -1) and free(j - 1, 1):
                drop.update(range(k, j))
                if j < len(pieces) and pieces[j][1].cls == SPACE:
                    drop.add(j)
                elif k and pieces[k - 1][1].cls == SPACE:
                    drop.add(k - 1)
            k = j
        else:
            k += 1
    kept = [p for x, p in enumerate(pieces) if x not in drop]
    return kept if any(t.cls not in (SPACE, BREAK) for _, t in kept) else pieces


def underscore_runs(pieces):
    """a run of three or more glued underscore symbols is ONE token `___` (never a leader): gold `__`
    against the page's run is a substitution and a deletion. No character stands in for it, so no real
    character can meet it."""
    out, k = [], 0
    while k < len(pieces):
        i, t = pieces[k]
        if t.cls == SYM and t.text == "_":
            j = k
            while (
                j < len(pieces)
                and pieces[j][1].cls == SYM
                and pieces[j][1].text == "_"
                and pieces[j][1].cell == t.cell
            ):
                j += 1
            if j - k >= 3:
                out.append((i, t.replace(text="___", canon="___", markup=t.markup | {"urun"})))
                k = j
                continue
            if j - k == 2:
                # two glued underscores are content and one unit: no window starts or ends between them
                # ('a b' ~ 'a __ b' is 2 edits)
                out.append((i, t.replace(text="__", canon="__", markup=t.markup)))
                k = j
                continue
        out.append(pieces[k])
        k += 1
    return out


def gold_math_blanks(pieces):
    """the gold's math reads like the page's: a blank between two tokens of one math span (and one
    the span writes) is free to insert, to delete and to match, so `$\\alpha + \\beta$` and `α +
    β` are equal both ways."""
    # a run of math tokens that holds a raised or lowered glyph keeps the page's reading (printed exponent
    # cells): no gold blank in it
    raised, run = set(), []
    for x, (_i, t) in enumerate(list(pieces) + [(None, None)]):
        if t is not None and t.math:
            run.append(x)
        else:
            if any(script_glyph(ch) for y in run for ch in pieces[y][1].text):
                raised.update(run)
            run = []
    out, prev = [], None
    for x, (i, t) in enumerate(pieces):
        if t.math and t.cls not in (SPACE, BREAK):
            if (
                prev is not None
                and prev.math
                and prev.cls not in (SPACE, BREAK)
                and x not in raised
                and not any(script_glyph(ch) for ch in prev.text[-1:] + t.text[:1])
            ):
                out.append(
                    (
                        i,
                        t.replace(
                            cls=SPACE,
                            text=" ",
                            canon=" ",
                            markup=frozenset({"mathblank"}),
                            math=True,
                        ),
                    )
                )
        elif t.cls == SPACE and t.math:
            t = t.replace(markup=t.markup | {"mathblank"})
        out.append((i, t))
        prev = t
    return out


_DAGGERS = frozenset(DAGGERS)


def _space_free_context(tokens: list[Token], i: int, rules: frozenset[str], keep_marks: bool) -> bool:
    """SP2 (space_charged): the contexts where a space edit stays free from Cased on, on either side: a space
    beside a Mark that is left out of the reading; between Han/kana, Hangul or phrase-spaced
    clusters or beside a Latin letter or digit (reader); next to a script written without word spaces
    (script-free)."""
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if "marks_free" in rules and (
        (prev is not None and prev.cls == MARK) or (nxt is not None and nxt.cls == MARK)
    ):
        # no special case for a claim of Marks only: its blanks beside a Mark are as free as with a
        # word around it
        return True
    if prev is None or nxt is None:
        return False
    if _script_free(tokens, i) or _cjk_latin(tokens, i):
        return True
    if (
        "space_charged" in rules
        and "quantity_spec" in rules
        and (raised_run_token(prev) or raised_run_token(nxt))
    ):
        # the page's own blank beside a raised or lowered non-digit run (`a <sub>x</sub> b`) is
        # free from Cased on, one edit at Text
        return True
    if "space_charged" in rules and nxt.text and unicodedata.category(nxt.text[0]) in ("Mn", "Mc"):
        # /K: a blank before ANY combining mark (Mn/Mc), also after a base+vowel+tone stack, is an
        # artifact: free from Cased on, one edit at Text
        return True
    if (
        "space_charged" in rules
        and nxt.cls == SYM
        and nxt.text in _DAGGERS
        and prev.cls in (WORD, SYM)
        and not nxt.text.isspace()
    ):
        # every form: a blank before a dagger-class glyph (the plain form of a raised mark) is
        # free from Cased on, one edit at Text
        return True
    if "quantity_spec" in rules and (binary_pm(tokens, i - 1) or binary_pm(tokens, i + 1)):
        return True  # the blanks of a binary ± or ∓ between two Numbers are typographic
    if "space_charged" in rules and (
        (prev.cls == SYM and prev.text in _INNER_OPEN) or (nxt.cls == SYM and nxt.text in _INNER_CLOSE)
    ):
        # (C11 family): a blank on the INNER side of a bracket is typographic, free from Cased on (one
        # edit at Text)
        return True
    if "quantity_spec" in rules and ("typo_dash" in prev.markup or "typo_dash" in nxt.markup):
        # the spacing of an em or en dash is typographic, free both ways from Cased on
        return True

    def unspaced(t: Token, end: int) -> bool:
        return (
            t.cls == WORD
            and bool(t.text)
            and t.text[end].isalpha()
            and reader.script_class(t.text[end]) != reader.SPACED
        )

    if (
        "space_charged" in rules
        and prev.text
        and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in prev.text)
        and not rejoined_mark(tokens, i - 1)
    ):
        # grid1 L2: only a blank BEFORE a combining mark is an artifact; one after a dependent sign, before a
        # letter, costs
        return False
    return unspaced(prev, -1) or unspaced(nxt, 0)


def _script_free(tokens: list[Token], i: int) -> bool:
    """A space between two Hangul syllables or two phrase-spaced clusters."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    return a.cls == WORD and b.cls == WORD and a.script == b.script and a.script in ("hangul", "phrase")


_INNER_OPEN, _INNER_CLOSE = frozenset(ASCII_OPENERS), frozenset(ASCII_CLOSERS)


def blank_cells(
    out: list[Cell], ctx: CellContext, x: int, i: int, t: Token, group: int, seen: tuple | None
) -> bool:
    """The cells of a blank or a signed number after a unit (a Mathblank, a Mark blank, a space): True when it
    emitted them, False when it did not."""
    tokens, rules = ctx.tokens, ctx.rules
    if t.cls == SPACE and "mathblank" in t.markup:
        # free to insert, to delete and to match
        out.append(Cell(" ", "s", i, start=False, end=False, free=True, group=group))
        return True
    if t.cls == SPACE and "mark_blank" in t.markup:
        # a Mark read as the text view writes it: the blank is the Mark's own, never free
        out.append(Cell(" ", "s", i, start=False, end=False, free=False, group=group))
        return True
    if t.cls == SPACE and "quantity_spec" in rules and signed_after_unit(tokens, i):
        # the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
        out.append(Cell(" ", "e", i, start=True, end=True, free=False, group=group))
        return True
    if t.cls == SPACE:
        space_cells(out, ctx, x, i, group, seen)
        return True
    return False
