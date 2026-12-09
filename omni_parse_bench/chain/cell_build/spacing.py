"""Blanks and seams in the chain's cells: wraps and hyphen seams, the blanks a gold or a page leaves free, and
the context that makes a space free or charged.
"""

from __future__ import annotations

import dataclasses
import unicodedata

from ...math import quantity
from ...reading import reader
from ...reading.reader import wraps
from ..core import EXACT, RANK, TEXT, Cell, CellContext
from ..cost import _script_glyph
from ...reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token
from .raised import raised_run_token, rejoined_mark
from .units import binary_pm, signed_after_unit, unit_word
from .roles import is_currency, merge_role, role_change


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
    if is_currency(nxt) and nxt.canon[:1] == first:
        # an ISO code before a number is a currency sign, a sign beside it as for a
        # symbol: the blank before it is no letter seam
        return False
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
        hyphen.cls == SYM and hyphen.text == "-" and before.cls == WORD and after.cls == WORD
        and after.text[:1].isalpha()
    )


def _wrap_closed(tokens: list[Token], i: int) -> bool:
    """The word after the blank at `i` is one that closes a phrase (`foo- and`), no wrap candidate (R2-8)."""
    return unicodedata.normalize("NFC", tokens[i + 1].text).lower() in quantity.WRAP_CLOSED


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
        ctx.pieces, ctx.tokens, ctx.gold, ctx.rules, ctx.cased, ctx.keep_marks
    )
    # measurement: the space charge reads only at a seam of letters or digits; narrower than `space_charged`,
    # it wins
    letters_only = "space_charged_words" in rules
    if letters_only:
        rules = rules | {"space_charged"}
    if "space_charged" in rules:
        # SP1: every space edit costs one at every level, gold side or output side; SP2: the unambiguous
        # contexts stay free
        unit_gap = (
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and unit_word(pieces, x + 1, True) is not None
        )
        # the blank beside a page's blank-field run goes with it
        run_gap = (
            not gold and any(0 <= y < len(pieces) and "urun" in pieces[y][1].markup for y in (x - 1, x + 1))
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
            if _wrap_closed(tokens, i):
                # a closed-class word is not joined across the break (R2-8), but the blank it leaves beside
                # the hyphen is a blank next to punctuation: free both ways at every point (the whitespace
                # left after the wrap reading is free)
                free = True
            else:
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
            _script_free(tokens, i) or ("cjk_latin_space" in rules and _cjk_latin(tokens, i))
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
        unit_gap = (  # the space before a word that is also a unit (R19: free both ways inside a quantity)
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and unit_word(pieces, x + 1, True) is not None
        )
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
        gold and "quantity_spec" in rules and prev is not None and nxt is not None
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
                and not ("row_windows" in rules and _seams(seen[0], tokens[i + 1].cell, seen[1]))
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


def _mixed_seams(out: list[Cell], mixed: list[int]) -> None:
    """A mixed number written with a fraction glyph is one protected value: no window starts or ends at its
    seam."""
    for p in mixed:  # one protected value: no window starts or ends at the seam
        out[p - 1] = out[p - 1]._replace(end=False)
        out[p + 1] = out[p + 1]._replace(start=False)


def _rejoin_combining_marks(
    out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool,
) -> list[Cell]:
    """ rule 5 / L2: a blank before a combining mark is an extraction artifact: the mark rejoins its
    base."""
    if "quantity_spec" in rules and "space_charged" in rules:
        merged: list[Cell] = []
        x = 0
        # rule 5 / L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artifact: the mark
        # rejoins its base, the blank is an ordinary space after them
        while x < len(out):
            c = out[x]
            if (
                x > 0 and out[x - 1].kind == "c" and x + 2 < len(out)
                and c.kind == "c"
                and not c.sym.isspace()
                and out[x + 1].kind == "s"
                and out[x + 1].sym == " "
                and out[x + 2].kind == "c"
                and unicodedata.category(out[x + 2].sym[:1]) in ("Mn", "Mc")
                and tokens[out[x + 1].tok].cls == SPACE
            ):
                sp, mk = out[x + 1], out[x + 2]
                sym = unicodedata.normalize("NFC", c.sym + mk.sym)
                # the blank goes before the rejoined cluster, so every window that holds the cluster holds it
                merged.append(sp._replace(start=False, end=False, free=cased or sp.free))
                merged.append(c._replace(sym=sym, end=mk.end))
                x += 3
                continue
            merged.append(c)
            x += 1
        out = merged
    return out


def _fullwidth_blanks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """D9 under SP: a fullwidth mark carries its typographic blank, a free optional one."""
    if cased and "quantity_spec" in rules and "space_charged" in rules:
        grown: list[Cell] = []
        # D9 under SP: a fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is
        # `(1，2)`)
        for c in out:
            grown.append(c)
            t = tokens[c.tok]
            if (
                "typo_dash" in t.markup and c.end
                and (
                    (c.kind == "c" and t.cls == SYM and t.canon not in ("-", "\u2212"))
                    or (t.cls == QTY and c.sym == "," and c.kind in ("l", "n", "c"))
                )
            ):
                grown.append(Cell(" ", "s", c.tok, False, False, True, c.group))
        out = grown
    return out


_CLOSING_QUOTES = frozenset('"\'\u201d\u2019\u00bb\u203a\u201c')  # quotes as folded, curly closers
_MARK_CHARS = 3  # a raised run of at most this many characters is a footnote or affiliation mark
_INTERLINE_CHARS = 12  # one raised word of at most this many after a struck run: an interlined correction


def _free_raised_run(tokens: list[Token], first: int, last: int) -> bool:
    """Whether the raised run of tokens `first`..`last` may be left out: it is at most `_MARK_CHARS`
    characters, or one word of at most `_INTERLINE_CHARS` characters directly after a struck run
    (`<del>x</del><sup>y</sup>`, an interlined correction). A longer one is page text."""
    text = "".join(tokens[k].text for k in range(first, last + 1)).strip()
    if len(text) <= _MARK_CHARS:
        return True
    if len(text) > _INTERLINE_CHARS or any(ch.isspace() for ch in text):
        return False
    k = first - 1
    while k >= 0 and tokens[k].cls == SPACE:
        k -= 1
    return k >= 0 and "s" in tokens[k].markup


def _affiliation_marks_free(
    out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool,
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
                while x > 0 and (("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start) or (
                        tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - 2].markup)):
                    x -= 1
                glued = (
                    x > 0 and tokens[x - 1].cls == WORD and tokens[x - 1].end == tokens[x].start
                    and "sup" not in tokens[x - 1].markup
                ) or (
                    # a closing quote glued before the run (`”<sup>a</sup>a`): the mark of the quoted words
                    x > 0 and tokens[x - 1].cls == SYM and tokens[x - 1].text in _CLOSING_QUOTES
                    and tokens[x - 1].end == tokens[x].start and "sup" not in tokens[x - 1].markup
                )
                # (2): blank-separated
                apart = (
                    x > 1 and tokens[x - 1].cls == SPACE and tokens[x - 2].cls in (WORD, SYM, QTY)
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
            if (lead.get(c.tok) if c.kind == "d" else (lead.get(c.tok) or c.tok in free_tok)) else c
            for c in out
        ]
    return out


BULLETS = frozenset("•‣◦▪▶∙●")


def _colspan(markup) -> int:
    """The width of the cell a token sits in, when it is wider than one column (the reader flags it:
    `colspan2`)."""
    return next((int(m[7:]) for m in markup if m.startswith("colspan")), 1)


def _seams(before: tuple[int, int, int] | None, after: tuple[int, int, int] | None, span: int = 1) -> int:
    """B: the blanks between two table cells when a window may run across them: the empty cells between plus
    one, in one row of one table; else 0. A cell that spans `span` columns is ONE cell: the seam after it is
    one blank, not one per column."""
    if before is None or after is None or before[:2] != after[:2] or after[2] <= before[2]:
        return 0
    return max(after[2] - before[2] - span + 1, 1)


def _seam_break(tokens: list[Token], i: int) -> int:
    """B: the seams a Break stands for, when the content on both sides of it is in adjacent cells of one row
    (an empty cell adds one)."""
    if 0 < i < len(tokens) - 1 and tokens[i - 1].cls in CONTENT and tokens[i + 1].cls in CONTENT:
        return _seams(tokens[i - 1].cell, tokens[i + 1].cell, _colspan(tokens[i - 1].markup))
    return 0


def _gold_wrap_rules(rules: frozenset[str]) -> bool:
    return "wrap_free" in rules and "quantity_spec" in rules


def _gold_line_wrap(tokens: list[Token], k: int) -> bool:
    """A gold's line-end hyphen at token `k`: a word, a hyphen glued to it and a line break, then a word of
    the same case and script."""
    if k < 1 or k + 2 >= len(tokens):
        return False
    a, h, b, c = tokens[k - 1], tokens[k], tokens[k + 1], tokens[k + 2]
    return (
        h.cls == SYM
        and h.text in ("-", "\u2010", "\u2011")
        and a.cls in (WORD, QTY)
        and a.end == h.start
        and b.cls == BREAK
        and c.block == h.block
        and (
            (a.cls == WORD and c.cls == WORD and wraps._wrap_case_ok(c.text[:1], wraps._word_base(a.text)))
            # O7: between digits too (`90-` | `95%`)
            or (a.canon[-1:].isdecimal() and c.canon[:1].isdecimal())
        )
    )


def _hyphen_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` is the seam between two blocks (not a <br> or a source line) right after a
    word's hyphen."""
    return (
        2 <= i < len(tokens) - 1
        and tokens[i].block != tokens[i - 1].block
        and tokens[i - 1].cls == SYM
        and tokens[i - 1].text in ("-", "\u2010", "\u2011")
        and tokens[i - 2].cls == WORD
        and tokens[i + 1].cls == WORD
    )


def block_wrap(tokens: list[Token], k: int) -> bool:
    """A word, a hyphen and a break, then a lower-case word, from token `k` on: a word wrapped at the end of a
    block."""
    if k < 0 or k + 3 >= len(tokens):
        return False
    a, b, c, d = tokens[k : k + 4]
    return (
        a.cls == WORD
        and b.cls == SYM
        and b.text in "-\u2010\u2011"
        and c.cls == BREAK
        and d.cls == WORD
        and d.text[:1].islower()
        and a.text[-1:].isalpha()
    )


_CJK_NAMES = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL")


def _cjk_latin(tokens: list[Token], i: int) -> bool:
    """A space between a Han, kana or Hangul character and a Latin letter or a digit, by the Unicode script of
    the character on each side of the space (not of the token): Arabic, Hebrew, Indic, Greek and Cyrillic next
    to CJK keep the space as a difference."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]

    def cjk(t: Token, end: int) -> bool:
        return t.cls == WORD and bool(t.text) and unicodedata.name(t.text[end], "").startswith(_CJK_NAMES)

    def latin(t: Token, end: int) -> bool:
        if not t.text or t.cls not in (WORD, QTY):
            return False
        text = t.text
        if end == 0 and t.cls == QTY:
            # the sign after a Han letter is glued to its number
            text = text.lstrip("+-\u2212") or text
        name = unicodedata.name(text[end], "")
        return name.startswith(("LATIN", "DIGIT"))

    return (cjk(a, -1) and latin(b, 0)) or (latin(a, -1) and cjk(b, 0))


def _combining_blanks(pieces):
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
        while (y + 2 < len(pieces) and len(pieces[y + 1][1].text) == 1
               and pieces[y + 2][1].cls in (WORD, SYM)
               and (pieces[y + 1][1].cls == SPACE
                    or (pieces[y + 1][1].cls == BREAK
                        and pieces[y + 1][1].block == pieces[y + 2][1].block))
               and pieces[y + 2][1].text and unicodedata.category(pieces[y + 2][1].text[0]) in ("Mn", "Mc")
               and pieces[y + 2][1].cell == t.cell
               and pieces[y + 1][0] == last + 1 and pieces[y + 2][0] == last + 2
               and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in pieces[y + 2][1].text)):
            m = pieces[y + 2][1]
            joined = dataclasses.replace(
                joined,
                text=unicodedata.normalize("NFC", joined.text + m.text),
                canon=unicodedata.normalize("NFC", joined.canon + m.canon),
                end=joined.end,
            )
            blanks.append(pieces[y + 1])
            last += 2
            y += 2
        out.append((i, joined))
        out.extend(blanks)
        x = y + 1
    return out


def _gold_fill_runs(pieces):
    """a blank-line fill in the gold, a run of three or more underscores with a blank or a boundary on both
    sides (`Code Postal _____ Commune :`), is no text: it is read as absent, with one of its blanks, as the
    page's fill is read (a page without the fill meets the gold, and a page with a fill of any length too).
    Underscores that touch a letter or a digit (`token____`) are text; a gold of only a fill keeps it."""
    def free(x: int, step: int) -> bool:
        at = x + step
        return (not 0 <= at < len(pieces) or pieces[at][1].cls in (SPACE, BREAK)
                or pieces[at][1].cell != pieces[x][1].cell)
    drop, k = set(), 0
    while k < len(pieces):
        if pieces[k][1].cls == SYM and pieces[k][1].text == "_":
            j = k
            while (j < len(pieces) and pieces[j][1].cls == SYM and pieces[j][1].text == "_"
                   and pieces[j][1].cell == pieces[k][1].cell):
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


def _underscore_runs(pieces):
    """a run of three or more glued underscore symbols is ONE token `___` (never a leader): gold `__`
    against the page's run is a substitution and a deletion. No character stands in for it, so no real
    character can meet it."""
    out, k = [], 0
    while k < len(pieces):
        i, t = pieces[k]
        if t.cls == SYM and t.text == "_":
            j = k
            while (
                j < len(pieces) and pieces[j][1].cls == SYM and pieces[j][1].text == "_"
                and pieces[j][1].cell == t.cell
            ):
                j += 1
            if j - k >= 3:
                out.append((i, dataclasses.replace(t, text="___", canon="___", markup=t.markup | {"urun"})))
                k = j
                continue
            if j - k == 2:
                # two glued underscores are content and one unit: no window starts or ends between them
                # ('a b' ~ 'a __ b' is 2 edits)
                out.append((i, dataclasses.replace(t, text="__", canon="__", markup=t.markup)))
                k = j
                continue
        out.append(pieces[k])
        k += 1
    return out


def _gold_math_blanks(pieces):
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
            if any(_script_glyph(ch) for y in run for ch in pieces[y][1].text):
                raised.update(run)
            run = []
    out, prev = [], None
    for x, (i, t) in enumerate(pieces):
        if t.math and t.cls not in (SPACE, BREAK):
            if (
                prev is not None and prev.math and prev.cls not in (SPACE, BREAK) and x not in raised
                and not any(_script_glyph(ch) for ch in prev.text[-1:] + t.text[:1])
            ):
                out.append(
                    (
                        i,
                        dataclasses.replace(
                            t, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), math=True,
                        ),
                    )
                )
        elif t.cls == SPACE and t.math:
            t = dataclasses.replace(t, markup=t.markup | {"mathblank"})
        out.append((i, t))
        prev = t
    return out


_DAGGERS = frozenset("\u2020\u2021\u00a7\u00b6")


def _space_free_context(tokens: list[Token], i: int, rules: frozenset[str], keep_marks: bool) -> bool:
    """SP2 (space_charged): the contexts where a space edit stays free from Cased on, on either side: a space
    beside a Mark that is left out of the reading; between Han/kana, Hangul or phrase-spaced
    clusters or beside a Latin letter or digit (reader); next to a script written without word spaces
    (script-free)."""
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        "marks_free" in rules
        and ((prev is not None and prev.cls == MARK) or (nxt is not None and nxt.cls == MARK))
    ):
        # no special case for a claim of Marks only: its blanks beside a Mark are as free as with a
        # word around it
        return True
    if prev is None or nxt is None:
        return False
    if _script_free(tokens, i) or _cjk_latin(tokens, i):
        return True
    if (
        "space_charged" in rules and "quantity_spec" in rules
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
        "space_charged" in rules and nxt.cls == SYM and nxt.text in _DAGGERS and prev.cls in (WORD, SYM)
        and not nxt.text.isspace()
    ):
        # every form: a blank before a dagger-class glyph (the plain form of a raised mark) is
        # free from Cased on, one edit at Text
        return True
    if "quantity_spec" in rules and (binary_pm(tokens, i - 1) or binary_pm(tokens, i + 1)):
        return True  # the blanks of a binary ± or ∓ between two Numbers are typographic
    if (
        "space_charged" in rules
        and ((prev.cls == SYM and prev.text in _INNER_OPEN) or (nxt.cls == SYM and nxt.text in _INNER_CLOSE))
    ):
        # (C11 family): a blank on the INNER side of a bracket is typographic, free from Cased on (one
        # edit at Text)
        return True
    if "quantity_spec" in rules and ("typo_dash" in prev.markup or "typo_dash" in nxt.markup):
        # the spacing of an em or en dash is typographic, free both ways from Cased on
        return True

    def unspaced(t: Token, end: int) -> bool:
        return (
            t.cls == WORD and bool(t.text)
            and reader.script_class(t.text[end]) in (reader.CHARACTER, reader.PHRASE)
        )

    if (
        "space_charged" in rules and prev.text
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


_OPENERS, _CLOSERS = "([{", ")]}"


_INNER_OPEN, _INNER_CLOSE = frozenset("([{"), frozenset(")]}")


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


_OPERATORS = frozenset("\u00b1\u00d7\u00f7\u00b7\u2264\u2265\u2260\u2248")  # ± × ÷ · ≤ ≥ ≠ ≈
_COMPARISONS = frozenset("=<>")


def _content_beside(tokens: list[Token], i: int, step: int) -> int | None:
    """The index of the nearest token from `i` in the direction `step` that is no blank or line break."""
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (SPACE, BREAK):
        j += step
    return j if 0 <= j < len(tokens) else None


def _operator(tokens: list[Token], j: int) -> bool:
    """Whether the symbol at `j` is a math operator sign (law `operator_blanks`): `\u00b1 \u00d7 \u00f7 \u00b7 \u2264 \u2265 \u2260 \u2248`
    anywhere, `=` `<` `>` only between two numbers. A `\u00b1` with nothing before it to operate on is a Sign."""
    t = tokens[j]
    if t.cls != SYM:
        return False
    before, after = _content_beside(tokens, j, -1), _content_beside(tokens, j, 1)
    if t.text in _COMPARISONS:
        return (
            before is not None and after is not None and tokens[before].cls == QTY and tokens[after].cls == QTY
        )
    if t.text == "\u00b1":
        return before is not None and (
            tokens[before].cls in (QTY, WORD) or (tokens[before].cls == SYM and tokens[before].text in ")]}")
        )
    return t.text in _OPERATORS


def _beside_operator(tokens: list[Token], i: int) -> bool:
    """Whether the break at `i` stands beside a math operator sign, only blanks between them (law
    `operator_blanks`)."""
    return any(
        (j := _content_beside(tokens, i, step)) is not None and _operator(tokens, j) for step in (-1, 1)
    )


def break_cells(out: list[Cell], ctx: CellContext, i: int, t: Token, group: int) -> bool:
    """The cells of a break or a wrap token (a seam, a line-end hyphen, a block break, a wrap) at token `i`:
    True when it emitted them, False when it did not."""
    tokens, gold, rules, cased = ctx.tokens, ctx.gold, ctx.rules, ctx.cased
    text = ctx.r >= RANK[TEXT]
    if t.cls == BREAK and "row_windows" in rules and (seams := _seam_break(tokens, i)):
        # B: one blank per seam; a seam beside punctuation, a bracket or a symbol is a blank beside
        # punctuation: free (space_charged_words), as the blank between two blocks is
        beside_punct = (
            "space_charged" in rules and not gold
            and not (
                (tokens[i - 1].text[-1:].isalnum() or tokens[i - 1].text[-1:] in "-\u2010\u2011")
                and tokens[i + 1].text[:1].isalnum()
            )  # (a hyphen before the seam is a broken word, not punctuation: the seam is charged)
        )
        out.extend(
            Cell(" ", "s", i, start=False, end=False, free=beside_punct, group=group, seam=True)
            for _ in range(seams)
        )
        return True
    elif (
        t.cls == BREAK and not gold and "space_charged" in rules and "wrap_edge" in rules
        and _hyphen_seam(tokens, i)
    ):
        # the seam of two blocks after a hyphen is a blank, no Wrap: it costs what a table-cell
        # seam costs
        out.append(Cell(" ", "s", i, start=False, end=False, free=False, group=group, seam=True))
        return True
    elif t.cls == BREAK and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i - 1):
        # the line break after a gold's line-end hyphen, as the page's Wrap
        out.append(Cell(" ", "b", i, start=False, end="wrap_edge" not in rules, free=True, group=group))
        return True
    elif t.cls == SYM and gold and cased and _gold_wrap_rules(rules) and _gold_line_wrap(tokens, i):
        # a Wrap is free in either direction: a gold's line-end hyphen is free to keep or
        # drop
        edge = "wrap_edge" not in rules
        if tokens[i - 1].canon[-1:].isdecimal():
            # O7: between digits the hyphen stays (a range keeps it); only the break is free
            out.append(Cell("-", "c", i, start=False, end=False, free=False, group=group))
        else:
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
        return True
    elif t.cls == BREAK:
        free = cased and "break_free" in rules
        # SP: nor on a break: the gold blank matched by it would leave the deleted word's blank uncharged
        edge = not (not gold and "space_charged" in rules)
        seam = 0 < i and tokens[i].block != tokens[i - 1].block
        if not seam and "space_charged_words" in rules and _beside_operator(tokens, i):
            # the blanks beside a math operator sign are not content, a line break among them either
            free = True
        if (
            free and seam and not gold and "space_charged" in rules and i + 1 < len(tokens)
            and tokens[i - 1].text[-1:].isalnum() and tokens[i + 1].text[:1].isalnum()
        ):
            # (later than W2,): the seam of two blocks between letters or digits is a
            # blank the page inserted, charged like a table-cell seam; a line break (`<br>`) stays free
            free = False
        out.append(Cell(" ", "b", i, start=edge, end=edge, free=free, group=group, block=seam))
        return True
    elif t.cls == WRAP and t.canon.endswith(" "):
        # a word broken at a hyphen and a space on one line: free from Cased on, an edit at Text
        if cased and "wrap_free" in rules:
            edge = "wrap_edge" not in rules
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
            out.append(Cell(" ", "b", i, start=False, end=edge, free=True, group=group))
        else:
            out.append(
                Cell("-", "c", i, start=True, end="quantity_spec" in rules, free=False, group=group)
            )
            out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
        return True
    elif t.cls == WRAP:
        if text and not gold and "wrap_free" in rules:
            edge = "wrap_edge" not in rules  # a window neither starts nor ends at the wrap's hyphen
            out.append(Cell("-", "w", i, start=edge, end=edge, free=True, group=group))
        else:
            out.append(Cell("-", "c", i, start=True, end=False, free=False, group=group))
            out.append(Cell(" ", "b", i, start=False, end=True, free=False, group=group))
        return True
    return False
