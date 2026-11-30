"""The normalizer chain Id < Text < Cased < Words and the one distance.

A claim is read at one point of the chain. The point fixes how the gold and the output are read (the same for
both) and which edits are free:

    Id      every character the reader holds
    Text    typography folded (the reader's Id -> Text fold); footnote marks kept; a wrapped hyphen of the
            output free
    Cased   footnote marks deleted; a space of the gold free; a space between two Hangul syllables or two
            phrase-spaced clusters free on both sides; a line or block break free
    Words   case of words folded (`lower()`, with `İ` as `i` first); a quantity keeps its case

`windows` is the one search: the output's windows, at token edges, within `k` edits of the gold under the OSA
distance over grapheme clusters. A quantity is one atomic symbol: it matches its own spelling for nothing and
any other edit touching one costs more than any budget. Every rule here is a named switch (`switches.py`) so a
regrade can say which rule moved a verdict; with `chain` on and the rules off, the search is a plain
Levenshtein substring search over characters.

Tokens are fixed per output (the reader), so a window at one point is a window at every coarser one: the
raw candidates only grow along the chain (law L1). A candidate is identified by the content tokens it covers.
"""

from __future__ import annotations

import bisect
import collections
import dataclasses
import functools
import unicodedata
from collections.abc import Iterable
from typing import NamedTuple

import regex

from . import mathread, quantity, reader, switches, work
from .reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, WRAP, Token  # noqa: F401

ID, TEXT, CASED, WORDS = "Id", "Text", "Cased", "Words"
POINTS = (ID, TEXT, CASED, WORDS)
RANK = {p: i for i, p in enumerate(POINTS)}

# The chain's own rules: each a switch of the same name.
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
    "gold_marks_kept",
    "bullet_free",
    "marks_compared",
    "sup_digits",
    "wrap_free",
    "break_free",
    "cell_windows",
    "row_windows",
    "quantity_spec",
    "space_charged",
    "window_edges",
)
INF = 1 << 30
_BULLETS = frozenset("•‣◦▪▶∙●")
_CLUSTER = regex.compile(r"\X")


def rules_now() -> frozenset[str]:
    """The chain rules in force, as the switches stand."""
    return switches.enabled(CHAIN_RULES)


_CURRENCY_SPACED_SIGN = regex.compile(r"(?:\p{Sc}|[A-Z]{3})[ \u00a0\u202f\u2009]?[-\u2212\uff0d\ufe63+\uff0b\u00b1][ \u00a0\u202f\u2009]\S")
EXACT = ("q", "d", "n", "e", "u", "p", "x", "z", "g")  # cells no edit touches: a quantity, a digit of a word (`FY2023`) or of a number


class Cell(NamedTuple):
    """One symbol of the distance: a grapheme cluster, an atomic quantity, a space, a break or a wrap."""

    sym: str
    kind: str  # c: cluster, q: quantity, d: digit of a word, s: space, b: break, w: wrap, m: mark
    tok: int  # index of its token in the token list
    start: bool  # a window may start before it
    end: bool  # a window may end after it
    free: bool  # deleting it (as the gold's cell or as the output's) costs nothing
    group: int  # the cell group of its token: a window stays in one group
    glue: bool = False  # a letter or digit glued to a digit cell: an edit of it is never ordinary (spec §4 Q37-Q38)
    words: bool = False  # read at Words: the letters of a word are folded
    touch: bool = False  # a glued letter directly beside a digit (a case edit of one is never ordinary)
    between: bool = False  # a letter between two digit cells (`0x1`): the operator spelling
    seam: bool = False  # the blank between two adjacent cells of one table row (B): never a digit-group blank
    bundle: tuple[int, int] = (0, 0)  # an exact gold blank (a role change): the letters of the gold word before it and after it, deleted with it (W4)


def _colspan(markup) -> int:
    """The width of the cell a token sits in, when it is wider than one column (the reader flags it: `colspan2`)."""
    return next((int(m[7:]) for m in markup if m.startswith("colspan")), 1)


def _seams(before: tuple[int, int, int] | None, after: tuple[int, int, int] | None, span: int = 1) -> int:
    """B: the blanks between two table cells when a window may run across them: the empty cells between plus one, in one row of one table; else 0. A cell
    that spans `span` columns is ONE cell: the seam after it is one blank, not one per column."""
    if before is None or after is None or before[:2] != after[:2] or after[2] <= before[2]:
        return 0
    return max(after[2] - before[2] - span + 1, 1)


def _seam_break(tokens: list[Token], i: int) -> int:
    """B: the seams a Break stands for, when the content on both sides of it is in adjacent cells of one row (an empty cell adds one)."""
    if 0 < i < len(tokens) - 1 and tokens[i - 1].cls in CONTENT and tokens[i + 1].cls in CONTENT:
        return _seams(tokens[i - 1].cell, tokens[i + 1].cell, _colspan(tokens[i - 1].markup))
    return 0


_GROUP_HEAD = regex.compile(r"(?:^|\D)\d{1,3}$")


def _group_seam(tokens: list[Token], i: int) -> bool:
    """Whether the Break at `i` between two cells sits where a digit group's blank would: 1-3 digits before, exactly three after."""
    before, after = tokens[i - 1], tokens[i + 1]
    return bool(_GROUP_HEAD.search(before.canon) and regex.fullmatch(r"\d{3}", after.canon))


_OPERATORS = frozenset("+\u2212=\u00d7\u00f7<>\u2264\u2265")


def _operator_at(pieces, j: int, before: bool) -> bool:
    """Whether `pieces[j]` is an operator on the side `before` (it stands before / after the operand): a symbol of `_OPERATORS`, glued or a blank away
    from the operand (the caller passes the index past the blank), or an ASCII `-` with a blank on both sides."""
    if not (0 <= j < len(pieces)) or pieces[j][1].cls != SYM:
        return False
    text = pieces[j][1].text
    if text in _OPERATORS:
        return True
    if text == "-":
        left, right = (j - 1, j + 1)
        return all(0 <= q < len(pieces) and pieces[q][1].cls == SPACE for q in (left, right))
    return False


def _exponents(pieces, tokens: list[Token], strict: bool = False) -> set[tuple[int, str]]:
    """08:30: the raised digits (token index, glyph) that are an exponent: on a Word that is an operand of an operator (the Word before or after it,
    glued or one blank away), or anywhere in math. Elsewhere a raised digit run on a word is a Mark."""
    found: set[tuple[int, str]] = set()
    for x, (i, t) in enumerate(pieces):
        raised = (t.cls == SYM and t.text and all(ch in _SUPERSCRIPTS for ch in t.text)) or (t.cls == MARK and ("sup" in t.markup or t.text.isdigit()))
        if not raised or x == 0 or pieces[x - 1][1].cls != WORD:
            continue
        in_math = tokens[i].cls == MATH and (not strict or pieces[x - 1][0] == i)  # strict: the base is in the same math span (`$x^2$`), not a word before a bare `$^1$`
        after = x + 1 + (x + 1 < len(pieces) and pieces[x + 1][1].cls == SPACE)
        w = x - 1
        bef = w - 1 - (w - 1 >= 0 and pieces[w - 1][1].cls == SPACE)
        if in_math or _operator_at(pieces, after, False) or _operator_at(pieces, bef, True):
            found.update((i, ch) for ch in t.text)
    return found


def _lower(c: str) -> str:
    if c == "İ":
        return "i"
    low = c.lower()
    return low if len(low) == len(c) else c


def cells(
    tokens: list[Token],
    point: str,
    *,
    gold: bool,
    rules: frozenset[str] | None = None,
    keep_marks: bool = False,
    free_marks: bool = False,
) -> list[Cell]:
    """The cells of `tokens` read at `point`, as the gold (`gold`) or as the output."""
    if point not in RANK:
        raise ValueError(f"unknown point {point!r}; known: {POINTS}")
    rules = rules_now() if rules is None else rules
    r = RANK[point]
    cased, text = r >= RANK[CASED], r >= RANK[TEXT]
    out: list[Cell] = []
    group, seen = 0, None  # the cell group changes where content moves from one table cell to another
    pieces = list(_expanded(tokens))
    if gold and "space_charged" in rules and "quantity_spec" in rules:
        pieces = _gold_math_blanks(pieces)
    if "space_charged" in rules:
        pieces = _underscore_runs(pieces)
        if cased:
            pieces = _combining_blanks(pieces)  # (at Text the blank is a counted edit and the pieces stay apart)
    if not gold and "space_charged" in rules and "quantity_spec" in rules and not keep_marks:
        pieces = _glyph_marks(pieces, tokens)
    inside = _bracket_context(tokens) if "quantity_spec" in rules else None
    if inside is not None:
        pieces = list(_split_lists(tokens, pieces, inside))
    signed: list[int] = []  # cells that follow a formula's sign: a window does not start at them
    mixed: list[int] = []  # the implied boundary cells of a mixed number written with a fraction glyph
    for x, (i, t) in enumerate(pieces):
        if t.cls in CONTENT:
            if "cell_windows" in rules:
                if seen is not None and t.cell != seen[0]:
                    if not ("row_windows" in rules and _seams(seen[0], t.cell, seen[1])):
                        group += 1
                seen = (t.cell, _colspan(t.markup))
        if (
            not gold
            and t.cls == MARK
            and "space_charged" in rules
            and "quantity_spec" in rules
            and not keep_marks
            and t.text
            and not any(ch.isalnum() or ch in _SUPERSCRIPTS for ch in t.text)
            and i > 0
            and tokens[i - 1].end == tokens[i].start
            and tokens[i - 1].cls not in (SPACE, BREAK)
        ):
            # 1117 12:10 C / 11:50 (1): a raised non-digit glyph (`<sup>‡</sup>`) glued to the token before it is a Mark with a free blank before it: a gold `Name ‡` meets it at
            # Cased/Words k0 and for one edit at Text (the glyph's Mark and the gold's plain symbol)
            out.append(Cell(" ", "s", i, False, False, True, group))
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "m", i, j == 0, j == len(t.text) - 1, cased, group, touch=True))
            continue
        if (
            t.cls == MARK
            and cased
            and "marks_free" in rules
            and not keep_marks
            and not (not gold and "quantity_spec" in rules and _between_digits(tokens, i))  # B20: a mark between digits is no space
            and not (gold and "quantity_spec" in rules and t.text and all(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹" for ch in t.text))
        ):
            if not gold and "sup_digits" in rules and _sup_digits(tokens, i):
                # a superscript digit after a letter may be a footnote mark (free to leave out) or the digit
                # of a glued `m²` or `Leng¹`, which the gold reads as a digit: a free digit cell serves both
                in_word = "space_charged" in rules and _inside_word(tokens, i)  # 02:55 (a): a Mark inside a word costs one at every point
                for x, d in enumerate(t.text):
                    out.append(Cell(_SUPERSCRIPTS[int(d)], "m", i, False, x == len(t.text) - 1, False, group) if in_word else Cell(d, "d", i, False, x == len(t.text) - 1, True, group))
            elif not gold and "quantity_spec" in rules and t.text and all(ch in "⁰¹²³⁴⁵⁶⁷⁸⁹" for ch in t.text):
                # the gold keeps a superscript-digit run that is a Mark as its own cells (a text is its own reading): the page's, free to leave out
                for x, d in enumerate(t.text):
                    out.append(Cell(d, "m", i, x == 0, x == len(t.text) - 1, True, group))
            continue
        if t.cls == SPACE and "mathblank" in t.markup:
            out.append(Cell(" ", "s", i, False, False, True, group))  # 09:15 (3): free to insert, to delete and to match
            continue
        if t.cls == SPACE and "quantity_spec" in rules and _signed_after_unit(tokens, i):
            # spec Q1: the space between a unit and a signed number is exact: `kg -1` is not `kg-1`
            out.append(Cell(" ", "e", i, True, True, False, group))
            continue
        if t.cls == SPACE:
            _space_cells(out, x, i, pieces, tokens, gold, rules, cased, keep_marks, group, seen)
        elif t.cls == BREAK and "row_windows" in rules and (seams := _seam_break(tokens, i)):
            out.extend(Cell(" ", "s", i, False, False, False, group, seam=True) for _ in range(seams))  # B: one blank per seam, never free
        elif t.cls == BREAK:
            free = cased and "break_free" in rules
            edge = not (not gold and "space_charged" in rules)  # SP: nor on a break: the gold blank matched by it would leave the deleted word's blank uncharged
            out.append(Cell(" ", "b", i, edge, edge, free, group))
        elif t.cls == WRAP and t.canon.endswith(" "):
            # a word broken at a hyphen and a space on one line: free from Cased on, an edit at Text
            if cased and "wrap_free" in rules:
                edge = "wrap_edge" not in rules
                out.append(Cell("-", "w", i, edge, edge, True, group))
                out.append(Cell(" ", "b", i, False, edge, True, group))
            else:
                out.append(Cell("-", "c", i, True, "quantity_spec" in rules, False, group))
                out.append(Cell(" ", "b", i, False, True, False, group))
        elif t.cls == WRAP:
            if text and not gold and "wrap_free" in rules:
                edge = "wrap_edge" not in rules  # a window neither starts nor ends at the wrap's hyphen
                out.append(Cell("-", "w", i, edge, edge, True, group))
            else:
                out.append(Cell("-", "c", i, True, False, False, group))
                out.append(Cell(" ", "b", i, False, True, False, group))
        elif (
            t.cls == QTY
            and "quantity_spec" in rules
            and r >= RANK[CASED]
            and i > 0
            and tokens[i - 1].cls == WORD
            and tokens[i - 1].end == t.start
            and regex.fullmatch(r"[-\u2212]\d+", t.canon)
            and "sup" in t.markup
        ):
            # a signed `<sup>` exponent after a word (`5 x<sup>-1</sup>`) is the sign and its digits, as `x⁻¹` reads (v1.5j: the forms are equal)
            out.append(Cell("-", "c", i, True, False, False, group))
            out.extend(Cell(ch, "n", i, False, False, False, group) for ch in t.canon[1:])
            out[-1] = out[-1]._replace(end=True)
        elif t.cls == QTY and "qty_atomic" in rules:
            _quantity_cells(out, i, t, tokens, rules, r, cased, gold, group, mixed)
        elif t.cls == WORD and text and "quantity_spec" in rules and (cand := _unit_word(pieces, x, r >= RANK[WORDS])):
            ident, kind = cand
            last = len(ident) - 1
            for j, ch in enumerate(ident):
                out.append(Cell(ch, kind, i, j == 0, j == last, False, group, False, r >= RANK[WORDS]))
        elif t.cls == SYM and "urun" in t.markup:
            out.append(Cell("___", "c", i, True, True, cased and not gold, group))  # 11:50 (5): a page's run with no gold counterpart is layout, free from Cased on (1 at Text); 11:03: a run of underscores is ONE cell, equal only to another run
        elif "quantity_spec" in rules and _exp_unit(tokens, i):
            last = len(t.text) - 1  # v1.5m M3: the unit's letters are exact cells, equal only to the same spelling
            for j, ch in enumerate(t.text):
                out.append(Cell(ch, "u", i, j == 0, j == last, False, group))
        else:
            _symbol_cells(out, x, i, t, pieces, tokens, inside, gold, rules, r, cased, keep_marks, free_marks, group, signed)
    _raised_exponent_pass(out, tokens, gold, rules, pieces)
    _signed_starts(out, signed)
    _mixed_seams(out, mixed)
    _quantity_protection(out, tokens, gold, rules, r)
    _raised_mark_touch(out, tokens, gold, rules)
    _dash_and_code_flags(out, tokens, gold, rules)
    _phrase_script_starts(out, tokens, gold, rules)
    _digit_run_cells(out, tokens, rules)
    out = _rejoin_combining_marks(out, tokens, rules, cased)
    out = _fullwidth_blanks(out, tokens, rules, cased)
    _gold_word_bundles(out, tokens, gold, rules, cased)
    out = _affiliation_marks_free(out, tokens, gold, rules, cased)
    return out


def _affiliation_marks_free(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool) -> list[Cell]:
    """1117 (d): a run of raised letters the page glues after a word (an affiliation or footnote mark) is free to leave out from Cased on."""
    if not gold and cased and "quantity_spec" in rules and "space_charged" in rules:
        # 1117 (d): a run of raised letters the page glues after a word (`Smith<sup>D.J.u</sup>`, `<sup>abc</sup>`) is an affiliation or footnote mark: free to leave out from Cased on
        lead: dict[int, bool] = {}
        free_tok: set[int] = set()
        for c in out:
            t = tokens[c.tok]
            if "sup" in t.markup and t.cls in (WORD, SYM) and c.kind not in EXACT:
                x = c.tok
                while x > 0 and (("sup" in tokens[x - 1].markup and tokens[x - 1].end == tokens[x].start) or (
                        tokens[x - 1].cls == SPACE and x > 1 and "sup" in tokens[x - 2].markup)):
                    x -= 1
                glued = x > 0 and tokens[x - 1].cls == WORD and tokens[x - 1].end == tokens[x].start and "sup" not in tokens[x - 1].markup
                apart = x > 1 and tokens[x - 1].cls == SPACE and tokens[x - 2].cls in (WORD, SYM, QTY) and "sup" not in tokens[x - 2].markup  # 1117 (2): blank-separated
                lead[c.tok] = glued or apart
                if apart:
                    free_tok.add(x - 1)  # the blank before the run goes with it
                if lead[c.tok]:
                    free_tok.update(y for y in range(x, c.tok + 1) if tokens[y].cls == SPACE)  # the run's own blanks
        out = [c._replace(free=True) if (lead.get(c.tok) or c.tok in free_tok) else c for c in out]
    return out


def _gold_word_bundles(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool) -> None:
    """Spec W4: deleting a gold word costs its letters, its gold blank is free (an exact one too); the cells of a gold blank record the words that go with it."""
    if gold and cased and "quantity_spec" in rules:
        per_tok = collections.Counter(c.tok for c in out)  # a word's cells are one run: its length is the count of its token
        for x, c in enumerate(out):  # spec W4: deleting a gold word costs its letters, its gold blank is free, an exact one too
            if c.kind == "e" and tokens[c.tok].cls == SPACE and not _signed_after_unit(tokens, c.tok):  # Q1: the blank of `kg -1` goes with no word (deleting the unit leaves the exponent `-1` of `kg-1` standing as a number)
                before = after = 0
                if x and tokens[out[x - 1].tok].cls == WORD:
                    before = per_tok[out[x - 1].tok]
                    if x - before > 0 and out[x - before - 1].kind not in ("s", "e", "b"):
                        before = 0  # the cell left of the word is glued to it: deleting the word and the blank would merge two roles
                if x + 1 < len(out) and tokens[out[x + 1].tok].cls == WORD:
                    after = per_tok[out[x + 1].tok]
                    if x + 1 + after < len(out) and out[x + 1 + after].kind not in ("s", "e", "b"):
                        after = 0  # likewise on the right
                if before and x - before > 0:
                    left = next((out[y] for y in range(x - before - 1, -1, -1) if out[y].kind not in ("s", "e", "b")), None)
                    if left is not None and left.kind in EXACT and x + 1 < len(out) and out[x + 1].kind in EXACT:
                        before = 0  # deleting the word and its blanks would join two exact cells (`1 to 2` -> `12`): a merge
                if after and x > 0:
                    right = next((out[y] for y in range(x + 1 + after, len(out)) if out[y].kind not in ("s", "e", "b")), None)
                    if right is not None and right.kind in EXACT and out[x - 1].kind in EXACT:
                        after = 0  # likewise
                if before or after:
                    out[x] = c._replace(bundle=(before, after))


def _fullwidth_blanks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """D9 under SP: a fullwidth mark carries its typographic blank, a free optional one."""
    if cased and "quantity_spec" in rules and "space_charged" in rules:
        grown: list[Cell] = []
        for c in out:  # D9 under SP: a fullwidth mark carries its typographic blank, a free optional one (`(1, 2)` is `(1，2)`)
            grown.append(c)
            t = tokens[c.tok]
            if "typo_dash" in t.markup and c.end and ((c.kind == "c" and t.cls == SYM and t.canon not in ("-", "\u2212")) or (t.cls == QTY and c.sym == "," and c.kind in ("l", "n", "c"))):
                grown.append(Cell(" ", "s", c.tok, False, False, True, c.group))
        out = grown
    return out


def _rejoin_combining_marks(out: list[Cell], tokens: list[Token], rules: frozenset[str], cased: bool) -> list[Cell]:
    """02:10 rule 5 / L2: a blank before a combining mark is an extraction artefact: the mark rejoins its base."""
    if "quantity_spec" in rules and "space_charged" in rules:
        merged: list[Cell] = []
        x = 0
        while x < len(out):  # 02:10 rule 5 / L2: a blank BEFORE a combining mark (Mn/Mc) is an extraction artefact: the mark rejoins its base, the blank is an ordinary space after them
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
                merged.append(sp._replace(start=False, end=False, free=cased or sp.free))  # the blank goes before the rejoined cluster, so every window that holds the cluster holds it
                merged.append(c._replace(sym=sym, end=mk.end))
                x += 3
                continue
            merged.append(c)
            x += 1
        out = merged
    return out


def _digit_run_cells(out: list[Cell], tokens: list[Token], rules: frozenset[str]) -> None:
    """digit_runs: the blank of a digit group is one cell on both sides and its separators are one Space class; no Number forms across a seam."""
    if "digit_runs" in rules:
        _fix_digit_gaps(out)
        for x, c in enumerate(out):  # B (08:10): no Number forms across a seam: the seam that would be a group's blank (`1`|`000`) is no blank of a gold group
            if c.seam and c.kind == "n" and _group_seam(tokens, c.tok):
                out[x] = c._replace(sym="\u2423")
        if "quantity_spec" in rules:
            for x in range(1, len(out) - 1):  # D: the blank of a digit group is one cell on both sides (the gold's was exact before a decimal: `12\xa0345,5` was not its own match)
                if (
                    out[x].kind == "e"
                    and out[x].sym == " "
                    and tokens[out[x].tok].cls == SPACE
                    and out[x - 1].kind == out[x + 1].kind == "n"
                    and out[x - 1].tok != out[x + 1].tok
                ):
                    out[x] = out[x]._replace(kind="n")
        if "quantity_spec" in rules:
            for x, c in enumerate(out):  # D/S4 (02:20): the separators of a digit group (space, NBSP, NNBSP, thin) are one Space class at every point: a change is free
                if c.kind == "n" and c.sym in ("\u2009", "\u202f", "\u00a0"):
                    out[x] = c._replace(sym=" ")


def _phrase_script_starts(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L2: a window never opens at a phrase-script cluster glued to another script's character."""
    if not gold and "space_charged" in rules:
        for x, c in enumerate(out):  # grid1 L2: a window never opens at a phrase-script cluster glued to another script's character (`Bព្`, `-ါင`): the page's extra character is an insertion
            t = tokens[c.tok]
            if c.start and c.tok > 0 and (x == 0 or out[x - 1].tok != c.tok) and not c.sym.isspace():
                prev = tokens[c.tok - 1]
                if prev.end == t.start and prev.cls not in (SPACE, BREAK) and prev.text and reader.script_class(c.sym[0]) == reader.PHRASE and reader.script_class(prev.text[-1]) != reader.PHRASE:
                    out[x] = c._replace(start=False)


def _dash_and_code_flags(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """03:05 and grid1 L3: dash and standalone-code cell flags."""
    if "space_charged" in rules and "quantity_spec" in rules:
        for x, c in enumerate(out):  # 03:05 (i): an en or em dash is no separator (S2): its cell, read as `-`, is flagged so the separator law leaves it out
            if c.kind == "c" and c.sym == "-" and "typo_dash" in tokens[c.tok].markup:
                out[x] = c._replace(touch=True)
        for x, c in enumerate(out):  # 03:05 (ii): `kg-1` standing alone is a code (rule D): the exponent-like Number's digit is the code's digit, the hyphen a separator; flagged here so the digit and `kg 1`'s agree
            t = tokens[c.tok]
            if c.kind == "q" and c.sym[:1] in ("-", "\u2212") and t.cls == QTY and t.text[:1] not in ("-", "\u2212") and x > 0 and out[x - 1].kind == "c" and out[x - 1].sym in ("-", "\u2212") and out[x - 1].tok == c.tok - 1 and _standalone_word(tokens, c.tok - 2):
                out[x] = c._replace(touch=True)
        for x, c in enumerate(out):  # 03:05 (ii): the one digit after a standalone word and a blank (`kg 1`): the digit the code `kg-1` can be read as
            if c.kind == "n" and c.start and c.end and len(c.sym) == 1 and c.sym.isdigit() and x > 0 and out[x - 1].sym == " " and out[x - 1].kind in ("e", "s") and c.tok >= 2 and tokens[c.tok - 1].cls == SPACE and tokens[c.tok].cls == QTY and _standalone_word(tokens, c.tok - 2):
                out[x] = c._replace(touch=True)
        if not gold:
            for x, c in enumerate(out):  # grid1 L3: a digit glued after a dash continues the token (`B−5`, `m-5`): no window ends at the dash
                if c.kind == "c" and c.sym in ("-", "\u2212") and c.end and c.tok + 1 < len(tokens):
                    t, nxt = tokens[c.tok], tokens[c.tok + 1]
                    if t.cls == SYM and nxt.start == t.end and nxt.cls == QTY and nxt.text[:1].isdigit() and (x + 1 == len(out) or out[x + 1].tok != c.tok):
                        out[x] = c._replace(end=False)


def _raised_mark_touch(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L4: an output-only Mark may not touch a superscript digit."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        for x, c in enumerate(out):  # grid1 L4: an output-only Mark may not touch a superscript digit (`⁵<sup>1</sup>`): no free insertion beside it
            if c.kind == "m" and c.free and c.tok > 0:
                t = tokens[c.tok]
                prev = tokens[c.tok - 1]
                nxt = tokens[c.tok + 1] if c.tok + 1 < len(tokens) else None
                if (prev.cls == MARK and prev.end == t.start and prev.text in tuple(_SUPERSCRIPTS)) or (nxt is not None and nxt.cls == MARK and nxt.start == t.end and nxt.text in tuple(_SUPERSCRIPTS)):
                    out[x] = c._replace(free=False, glue=True)
            elif c.kind == "m" and c.sym in _SUPERSCRIPTS and (
                (c.tok + 1 < len(tokens) and tokens[c.tok + 1].cls == MARK and tokens[c.tok + 1].start == tokens[c.tok].end)
                or (c.tok > 0 and tokens[c.tok - 1].cls == MARK and tokens[c.tok - 1].end == tokens[c.tok].start)
            ):
                out[x] = c._replace(sym=c.sym + "+")  # a superscript digit with a Mark touching it is no gold's superscript digit: it never matches one


def _quantity_protection(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], r: int) -> None:
    """The quantity_spec passes: sign blanks, role-change flags, exponent protection, glue, unit words and the literal-reading window edges."""
    if "quantity_spec" in rules:
        x = 0
        while x < len(out):  # SS1: the one blank between a sign and its number costs 1 (a cell of its own), in both directions
            t = tokens[out[x].tok]
            if t.cls == QTY and len(t.text) > 2 and t.text[0] in "-\u2212\uff0d\ufe63+\uff0b\u00b1" and t.text[1] in " \u00a0\u202f\u2009" and t.text[2].strip() and (x == 0 or out[x - 1].tok != out[x].tok):
                last = x + 1 == len(out) or out[x + 1].tok != out[x].tok
                out[x] = out[x]._replace(end=False)
                out.insert(x + 1, Cell("\u2423", "s", out[x].tok, False, last, False, out[x].group))  # its own symbol: no page blank is this one
                x += 1
            elif t.cls == QTY and _CURRENCY_SPACED_SIGN.match(t.text) and (x == 0 or out[x - 1].tok != out[x].tok):
                y = x  # SS1b: `$ − 5`, `USD − 5`: the blank after the sign, before the number, is the same cell
                while y < len(out) and out[y].tok == out[x].tok and out[y].kind not in ("n", "d"):
                    y += 1
                if y < len(out) and out[y].tok == out[x].tok:
                    out[y - 1] = out[y - 1]._replace(end=False) if y - 1 >= x else out[y - 1]
                    out.insert(y, Cell("\u2423", "s", out[x].tok, False, False, False, out[x].group))
                    x = y
            x += 1
        if "quantity_spec" in rules:
            for x, c in enumerate(out):  # U2/SS1 (02:20): the sign after a blank behind a unit (`kg -1`) is a Sign, never the exponent of a unit (`kg-1`): a role change fails at every budget
                if c.kind == "q" and tokens[c.tok].text[:1] in ("-", "\u2212") and c.tok >= 2 and _signed_after_unit(tokens, c.tok - 1):
                    out[x] = c._replace(between=True)
        _protect_exponent_sign(tokens, out)
        _glyph_exponents(tokens, out, r == RANK[TEXT])
        _mark_glue(out, tokens, r >= RANK[WORDS] and "quantity_spec" in rules)
        _unit_character_words(tokens, out)
        for x, c in enumerate(out):  # spec v1.5n-R: in the literal reading no window opens inside a math span (its cells cost what they cost elsewhere)
            if tokens[c.tok].math and not gold:
                # a window neither starts nor ends inside the span: only at its opening and closing `$`
                edge_l = c.tok == 0 or not tokens[c.tok - 1].math
                edge_r = c.tok + 1 == len(tokens) or not tokens[c.tok + 1].math
                out[x] = c._replace(
                    start=c.start and edge_l and (x == 0 or out[x - 1].tok != c.tok),
                    end=c.end and edge_r and (x + 1 == len(out) or out[x + 1].tok != c.tok),
                )


def _mixed_seams(out: list[Cell], mixed: list[int]) -> None:
    """A mixed number written with a fraction glyph is one protected value: no window starts or ends at its seam."""
    for p in mixed:  # one protected value: no window starts or ends at the seam
        out[p - 1] = out[p - 1]._replace(end=False)
        out[p + 1] = out[p + 1]._replace(start=False)


def _signed_starts(out: list[Cell], signed: list[int]) -> None:
    """A window does not start at a cell that follows a formula's sign."""
    for p in signed:
        if p < len(out):
            out[p] = out[p]._replace(start=False)


def _raised_exponent_pass(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str], pieces: list) -> None:
    """08:30/08:35: an output operand's raised digits are an exponent: one unit with the operand, never a free Mark."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        raised = _exponents(pieces, tokens)  # 08:30/08:35: an operand's raised digits are an exponent: one unit with the operand, never a free Mark
        for p, c in enumerate(out):
            if (c.tok, c.sym) in raised and p > 0 and c.kind in ("m", "d"):
                out[p] = Cell(c.sym, c.kind, c.tok, False, True, False, c.group)
                out[p - 1] = out[p - 1]._replace(end=False)


def _symbol_cells(out: list[Cell], x: int, i: int, t: Token, pieces: list, tokens: list[Token], inside: list[bool] | None, gold: bool, rules: frozenset[str], r: int, cased: bool, keep_marks: bool, free_marks: bool, group: int, signed: list[int]) -> None:
    """The cells of an ordinary token (a word, symbol, mark or math span): one per grapheme cluster, with the case, dash, digit, script and bullet rules."""
    word = t.cls == WORD
    body = t.canon if t.cls in (QTY, MATH) else t.text
    parts = _CLUSTER.findall(body)
    edges = "word_edges" in rules
    glue = "glue_edges" in rules and word
    wrap_edge = "wrap_edge" in rules and edges
    kind = "m" if t.cls == MARK else "c"  # a mark equals only a mark, never a letter or a quantity
    if inside is not None and t.cls == SYM and body == "," and inside[i]:
        kind = "l"  # a list comma: it does not split the digits around it (`(1, 2)`)
    for j, c in enumerate(parts):
        first = j == 0 or not edges or (glue and _glued(parts[j - 1], parts[j]))
        last = j == len(parts) - 1 or not edges or (glue and _glued(parts[j], parts[j + 1]))
        if wrap_edge and word:  # a word wrapped at a hyphen is inside its word: no edge at the wrap
            first = first and not (j == 0 and i > 0 and tokens[i - 1].cls == WRAP)
            nxt = tokens[i + 1].cls if i + 1 < len(tokens) else ""
            last = last and not (j == len(parts) - 1 and nxt == WRAP)
        if r >= RANK[WORDS] and word:
            c = "".join(_lower(x) for x in c) if len(c) > 1 else _lower(c)
            if "final_sigma" in rules and c == "ς":
                c = "σ"  # the capital has one lower case: ΚΟΣΜΟΣ is κοσμος
        if cased and t.cls == SYM and c in "\u2212\u2010\u2011\u2012\u2013\u2014\u2015\ufe63\uff0d" and "quantity_spec" in rules:
            c = "-"  # spec v1.5g: the dash variants are one dash at Cased/Words outside a Sign role
        if r >= RANK[WORDS] and t.cls == SYM and c == "X" and "quantity_spec" in rules:
            c = "x"  # S1: the dimension operator `X` is the `x` at Words
        if cased and t.cls == SYM and c == "х" and "quantity_spec" in rules:
            c = "x"  # spec v1.5 D10/Q8: the Cyrillic х between numbers is the dimension operator, an x at Cased
        digit = word and "digit_exact" in rules and (c[:1].isdigit() or _sign_of_word(parts, j))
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
            and (tokens[i].cls == MATH or tokens[i].math or (i > 0 and tokens[i - 1].text[-1:] in ("^", "_") and tokens[i - 1].cls in (SYM, WORD) and tokens[i - 1].end == t.start))
            and c in _MATH_SIGNS
            and x + 1 < len(pieces)
            and (pieces[x + 1][1].canon[:1].isdigit() or pieces[x + 1][1].text[:1].isdigit())
            and (pieces[x + 1][0] == i or (tokens[i].cls != MATH and pieces[x + 1][1].start == t.end))
        ):
            digit = True
            signed.append(len(out) + 1)
        if (  # spec v1.5b Q1: the dash of a unit exponent (`kg-1`) is part of the exponent it signs: an exact cell
            t.cls == SYM
            and "quantity_spec" in rules
            and c in ("-", "\u2212", "\u207b")
            and i + 1 < len(tokens)
            and tokens[i + 1].cls == QTY
            and tokens[i + 1].canon[:1] == "-"
            and tokens[i + 1].text[:1] != "-"
            and tokens[i + 1].start == t.end
        ):
            if i == 0 or tokens[i - 1].cls != WORD or tokens[i - 1].end != t.start or tokens[i - 1].text not in quantity.UNITS or _exp_context(tokens, i):
                kind = "n"
        if (  # spec v1.5c Q43: a subscript digit after a letter is a digit of the word, `CO₂` is `CO2` from Cased on
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUBSCRIPTS
            and x > 0
            and _index_base(pieces[x - 1][1], _SUBSCRIPTS, t)
        ):
            kind = "z"  # a subscript digit: equal to the plain digit of a word, never a bare number's witness
            first = False
            if cased:
                c = str(ord(c) - 0x2080)
        if (  # spec v1.5b Q6: a superscript digit glyph after a letter is the superscript, `m²` is not `m2`
            t.cls == SYM
            and "quantity_spec" in rules
            and c in _SUPERSCRIPTS
            and x > 0
            and _index_base(pieces[x - 1][1], _SUPERSCRIPTS, t)
        ):
            kind, first = "g", False
            if "space_charged" in rules and not gold and pieces[x - 1][1].cls == WORD and pieces[x - 1][1].text not in quantity.UNITS:
                kind, first = "m", True  # 03:10 L6: only a listed unit's raised digit is its exponent; after any other word it is a Mark (`P⁹`)
        if (  # spec exponent law: a raised or lowered glyph inside a word, on a digit or other non-letter base, is printed, never flattened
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
            and c in _BULLETS
            and "bullet_free" in rules
            and (i == 0 or tokens[i - 1].cls == BREAK or (not gold and tokens[i - 1].line != t.line))
        )  # a bullet that starts a line (of the page or the gold) is free to leave out: a list marker
        if kind == "m" and c.isspace() and "quantity_spec" in rules:
            c = " "  # spec v1.5g: a no-break space inside a citation Mark is a space
            bullet = bullet or cased  # spec v1.5f: the spaces of a citation Mark are free at Cased/Words
        edge_mark = not gold and kind == "m" and "space_charged" in rules and "quantity_spec" in rules and ("sup" in t.markup or t.text.isdigit()) and not _inside_word(tokens, i)  # 02:55 (a): an output-only Mark at a token edge is free at every point
        out.append(Cell(c, "d" if digit else kind, i, first, last, bullet or (free_marks and kind == "m") or edge_mark, group))


def _quantity_cells(out: list[Cell], i: int, t: Token, tokens: list[Token], rules: frozenset[str], r: int, cased: bool, gold: bool, group: int, mixed: list[int]) -> None:
    """The cells of an atomic quantity: sign or currency, number, blank and unit."""
    if _glyph_after_integer(tokens, i, t, rules):
        mixed.append(len(out))
        out.append(Cell(" ", "s", i, False, False, True, group))  # the implied boundary: a free blank
    head, blank, unit = (
        (quantity.split_unit if "quantity_spec" in rules else _split_unit)(t.canon)
        if "unit_after_number" in rules
        else (t.canon, "", "")
    )
    if r >= RANK[WORDS] and "quantity_spec" in rules:
        head = _EXPONENT.sub(lambda m: "e", head)
    if "quantity_spec" in rules and r < RANK[CASED] and "/" in head and _glyph_after_integer(tokens, i, t, rules):
        glyph = next((ch for ch in t.text if unicodedata.name(ch, "").startswith("VULGAR FRACTION")), None)
        if glyph is not None:
            # spec v1.5n-F: a fraction glyph is one cell, never equal to the spelled `1/2` at Text (gate1 B8: the same at Cased)
            head = regex.sub(r"\d+/\d+", glyph, head, count=1)
    lead = _split_currency(head) if "unit_after_number" in rules else None
    if lead is not None:
        # a currency sign (and a sign) before the number: an exact cell, the blank after it (one at
        # most), then the number
        sign, gap, num = lead
        suffix = not cased and "quantity_spec" in rules and _written_after(t)
        if suffix:
            raw = t.text.rstrip()
            spaced = len(raw) > 1 and raw[-2].isspace()  # `5 €` against `5€`: the blank costs one at Text (U6)
            out.append(Cell("after:spaced" if spaced else "after:glued", "c", i, True, False, False, group))  # `5€` against `€5`: the order is spelling at Text
        if cased and "quantity_spec" in rules and len(sign) > 1 and not sign.isalpha():
            sign = "".join(sorted(sign))  # `$-5` and `-$5` carry the same sign and currency
        if "quantity_spec" in rules and sign in quantity.ISO4217:
            # spec v1.5k Q1: the letters of an ISO code are ordinary letters that no edit inserts or deletes; a
            # lowercase `usd` binds as USD at Words (the fold), a case change is an edit at Text
            for j, ch in enumerate(sign):
                low = r >= RANK[WORDS]
                out.append(Cell(_lower(ch) if low else ch, "c", i, (not suffix) and j == 0, False, False, group, True))
        else:
            out.append(Cell(sign, "q", i, not suffix, False, False, group))
        if gap:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_number_cells(num, i, False, not unit, group, rules))
        if unit:
            if blank:
                free = cased and (gold or "qty_space_free" in rules)
                out.append(Cell(" ", "s", i, False, False, free, group))
            out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))
    elif not unit:
        out.extend(_number_cells(head, i, True, True, group, rules))
    else:
        # the number and its unit are two exact cells; the space between them (one at most) is free in
        # the gold from Cased on and costs an edit in the output
        decade = unit == "s" and "quantity_spec" in rules and _decade(tokens, i, head)
        out.extend(_number_cells(head, i, True, decade, group, rules))
        if blank:
            free = cased and (gold or "qty_space_free" in rules)
            out.append(Cell(" ", "s", i, False, False, free, group))
        out.extend(_unit_cells(unit, i, group, rules, head[:1] not in ("-", "\u2212")))


def _space_cells(out: list[Cell], x: int, i: int, pieces: list, tokens: list[Token], gold: bool, rules: frozenset[str], cased: bool, keep_marks: bool, group: int, seen: tuple | None) -> None:
    """The cell of a space token under the rule state: free or charged, exact in a role change, with its window edges."""
    if "space_charged" in rules:
        # SP1: every space edit costs one at every level, gold side or output side; SP2: the unambiguous contexts stay free
        unit_gap = (
            "quantity_spec" in rules
            and x + 1 < len(pieces)
            and pieces[x + 1][1].cls == WORD
            and _unit_word(pieces, x + 1, True) is not None
        )
        run_gap = not gold and any(0 <= y < len(pieces) and "urun" in pieces[y][1].markup for y in (x - 1, x + 1))  # 11:50 (5): the blank beside a page's blank-field run goes with it
        free = cased and (unit_gap or run_gap or _space_free_context(tokens, i, rules, keep_marks))
    elif gold:
        free = cased or (  # a space of the gold is free from Cased on (one-sided, or squeezed); S1: beside a Mark from Text on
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
        if (  # spec 2 R2-2 / v1.5m: an output space beside a Mark costs nothing to insert, before it as after it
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
            and _unit_word(pieces, x + 1, True) is not None
        )
        free = (cased and (joined or after_mark or unit_gap or "space_one_sided" not in rules)) or (
            "quantity_spec" in rules  # S1: an output space beside a Mark (read or left out) is free from Text on
            and "marks_free" in rules
            and ((i > 0 and tokens[i - 1].cls == MARK) or (i + 1 < len(tokens) and tokens[i + 1].cls == MARK))
        )
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if (
        gold
        and "digit_runs" in rules
        and "quantity_spec" not in rules  # spec: deleting the gold space before a letter is free from Cased on (C12)
        and prev is not None
        and prev.cls == QTY
        and prev.canon[-1:].isdecimal()
        and nxt is not None
        and nxt.cls == WORD
    ):
        # a space of the gold after a number is exact, as when the number was one atom: `220 qq` is
        # not `220qq`, a word glued to digits
        out.append(Cell(" ", "e", i, True, True, False, group))
    elif gold and "quantity_spec" in rules and prev is not None and nxt is not None and (_merge_role(tokens, i) or _role_change(tokens, i)):
        # spec v1.5k Q4: the space between a word and a Currency or a Code is exact (deleting it merges two roles)
        out.append(Cell(" ", "e", i, True, True, False, group))
    else:
        edge = not (not gold and "space_charged" in rules)  # SP (03:45): no window of the page opens or closes on a space, which would leave its gold neighbour's blank uncharged
        if not edge and not keep_marks:  # the law's windows are runs of tokens (1128): a window that opens on a Mark holds the space after it, one that closes on a Mark the space before it
            after = i > 0 and tokens[i - 1].cls == MARK
            # the blank after a Mark that opens a table cell is that cell's: the group of the content that follows
            moved = (
                after
                and "cell_windows" in rules
                and seen is not None
                and i + 1 < len(tokens)
                and tokens[i + 1].cls in CONTENT
                and tokens[i + 1].cell != seen[0]
                and not ("row_windows" in rules and _seams(seen[0], tokens[i + 1].cell, seen[1]))
            )
            out.append(Cell(" ", "s", i, after, i + 1 < len(tokens) and tokens[i + 1].cls == MARK, free, group + 1 if moved else group))
        else:
            out.append(Cell(" ", "s", i, edge, edge, free, group))


_SUBSCRIPTS = "₀₁₂₃₄₅₆₇₈₉"
_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_COMPOUND_SEPARATORS = (" ", "-")  # what separates the parts of a compound: a blank, an intra-word hyphen
_EXPONENT = regex.compile(r"(?<=\d)()[eE](?=[-+]?\d)")  # the marker of a scientific exponent (spec section 2.2)
_OPENERS, _CLOSERS = "([{", ")]}"
_GROUPED = regex.compile(r"\d{3}(?!\d)")


def _bracket_context(tokens: list[Token]) -> list[bool]:
    """For each token, whether it stands inside a CLOSED bracket of its own line and cell (spec section 2.2: an
    explicit bracket or tuple context; v1.5k Q8: an unclosed `(` is no list context). One pass; a line or cell
    boundary leaves every open bracket unclosed."""
    inside = [False] * len(tokens)
    stack: list[int] = []
    at = None
    for x, t in enumerate(tokens):
        key = (t.line, t.cell)
        if t.cls == BREAK or key != at:
            stack, at = [], key
        if t.cls == SYM and t.text in _OPENERS:
            stack.append(x)
        elif t.cls == SYM and t.text in _CLOSERS and stack:
            # a MATCHED pair (Q8): the closer is the kind of the innermost open bracket; `(1, 2]` is no list context
            if tokens[stack[-1]].text == _OPENERS[_CLOSERS.index(t.text)]:
                for y in range(stack.pop() + 1, x):
                    inside[y] = True
    return inside


def _list_parts(canon: str) -> list[str]:
    """The numbers of a comma list a quantity's spelling may also be read as: `1.13,3.99` -> `1.13`, `3.99`; a
    comma before exactly three digits that follow a group of one to three is a grouping comma, not a separator."""
    parts = canon.split(",")
    if any(regex.match(r"0\d", p) for p in parts[1:]) and "space_charged" in rules_now():
        return [canon]  # a part that starts with a zero and has more digits (`0,0295`) is no list element: a decimal comma, one number
    out = [parts[0]]
    for p in parts[1:]:
        if _GROUPED.match(p) and regex.search(r"(?<!\d)\d{1,3}$", out[-1]):
            out[-1] += "," + p
        else:
            out.append(p)
    return out


def _split_lists(tokens: list[Token], pieces, inside: list[bool]):
    """Spec section 2.2 (R2-2): inside a bracket or tuple a number written `a,b` with no space may also be read as
    the list `a`, `,`, `b`, so a gold that writes the list with a space aligns with it at Cased and Words. The
    spelling as one protected span stays the reading at Text."""
    for i, t in pieces:
        if t.cls == QTY and "," in t.canon and inside[i]:
            parts = _list_parts(t.canon)
            if len(parts) > 1:
                for n, part in enumerate(parts):
                    if n:
                        yield i, dataclasses.replace(t, cls=SYM, text=",", canon=",")
                    yield i, dataclasses.replace(t, text=part, canon=part)
                continue
        yield i, t


def _decade(tokens: list[Token], i: int, head: str) -> bool:
    """Spec section 2.2 (v1.2): a number of a glued `s` is also a decade candidate that adds an edge at the number:
    four digits from 1000 to 2099 ending in 0 (`1990s`), or a tens number of two digits after an apostrophe (`'80s`;
    a bare `80s` stays seconds). The reading with the unit stays."""
    if not head.isdecimal():
        return False
    if len(head) == 4:
        return 1000 <= int(head) <= 2099 and head.endswith("0")
    prev = tokens[i - 1] if i else None
    return (
        len(head) == 2
        and head.endswith("0")
        and prev is not None
        and prev.cls == SYM
        and prev.text in ("'", "\u2019", "\u2018")
        and prev.end == tokens[i].start
    )


def _glyph_after_integer(tokens: list[Token], i: int, t: Token, rules: frozenset[str]) -> bool:
    """Spec section 2.3 (U9/B8, v1.4): a vulgar fraction glyph directly after an integer is a mixed number with an
    implied zero-width boundary: `1½` is `1 1/2`, one protected value."""
    if "quantity_spec" not in rules or i == 0:
        return False
    prev = tokens[i - 1]
    return (
        prev.cls == QTY
        and prev.end == t.start
        and prev.canon[-1:].isdigit()
        and regex.match(r"\d+/\d+", t.canon) is not None  # glued to an integer, only a glyph reads so
    )


def _unit_cells(unit: str, i: int, group: int, rules: frozenset[str], bound: bool = False) -> list[Cell]:
    """The cells of a unit (spec section 2.5): one exact cell for a percent or currency sign, else one exact cell per
    letter, so a unit and a word written after a number with the same letters are the same cells (`kon` unit
    candidate, below) and a different letter is infinity (`12 V` is not `12 W`)."""
    if "quantity_spec" not in rules or not any(c.isalpha() for c in unit):
        return [Cell(unit, "q", i, False, True, False, group)]
    # a chain of units: a letter per cell; a signed exponent is one exposed cell (`W·K-1` exposes `-1`, spec section
    # 2.6), a positive one a hidden cell equal in every spelling (`m2`, `m²`, `m<sup>2</sup>`)
    cells = []
    for kind, value in quantity.unit_parts(unit):
        if kind == "e":
            cells.append(
                Cell(str(value), "q", i, not (bound and "quantity_spec" in rules), True, False, group)  # v1.5d: not exposed to a bare number
                if value < 0
                else Cell(f"^{value}", "u", i, False, False, False, group)
            )
        else:
            cells.extend(Cell(c, "u", i, False, False, False, group) for c in str(value))
    return cells[:-1] + [cells[-1]._replace(end=True)]


_UNIT_DOTS = "\u00b7\u2219\u22c5"


def _glued_text(tokens: list[Token], i: int, step: int) -> str:
    """The text of the tokens glued (no gap) to `tokens[i]`, running from it away in direction `step`, as written."""
    run = [tokens[i]]
    j = i + step
    while 0 <= j < len(tokens) and tokens[j].cls in (WORD, SYM, QTY):
        a, b = (tokens[j], run[-1]) if step < 0 else (run[-1], tokens[j])
        if a.end != b.start:
            break
        run.append(tokens[j])
        j += step
    return "".join(t.text for t in (reversed(run) if step < 0 else run))


def _is_code_at(tokens: list[Token], i: int, step: int) -> bool:
    """Whether the run of glued tokens at the edge `tokens[i]` (looking in `step`) is one Code (spec 2.4: `A-12b`, `4K`)."""
    if tokens[i].cls not in (WORD, QTY):
        return False
    text = _glued_text(tokens, i, step)
    if step < 0 and text[:1] and unicodedata.category(text[0]) == "Sc":
        text = text[1:]  # v1.5k Q5: a currency sign before a Code (`€0x1F`) is a structured quantity, its Code still a Code
    return _is_code_text(text, reader_rules())


@functools.lru_cache(maxsize=65536)
def _is_code_text(text: str, rules: frozenset[str]) -> bool:  # the glued text under the rule state, asked again by every cell pass (`rules` keys the cache)
    found = quantity.code_at(text, 0, lambda ch: reader.script_class(ch) != reader.SPACED)
    return (
        found is not None
        and found[0] == len(text)
        and (reader._IDENTIFIER.fullmatch(text) is not None or any(ch in text for ch in "-_\u00b7/"))
    )  # `Figure 2b` is no Code: a Code has a separator (U8) or is a pinned identifier


def _is_currency(t: Token) -> bool:
    if t.cls != QTY:
        return False
    lead = _split_currency(t.canon)
    return lead is not None and lead[0] in quantity.ISO4217


def _unlisted_chain(tokens: list[Token], i: int) -> bool:
    """Whether the word at `i` starts a glued slash or dot chain that is no listed compound unit (`A/B`)."""
    text = _glued_text(tokens, i, 1)
    return any(ch in text for ch in "/\u00b7") and text not in quantity.COMPOUNDS


def _unit_word_text(text: str) -> bool:
    return (
        quantity.identity(text, fold=True) is not None
        or quantity.reserved(text)
        or text in reader.QTY_SUFFIX
        or text in reader._CJK_MAGNITUDES_SPACED
    )


def _norm_read(text: str, rules: frozenset[str] | None = None) -> list[tuple[str, str]]:
    """The tokens of `text` as (class, canon without blanks), a number and the unit word after it as one quantity
    (`12 V` and `12V` are the one value read two ways, spec D2/Q9 candidates)."""
    out: list[tuple[str, str]] = []
    for t in _read_gold(text, reader_rules() if rules is None else rules):
        if t.cls in (SPACE, BREAK):
            continue
        canon = regex.sub(r"[ \u00a0\u202f\u2009]", "", t.canon)
        if out and out[-1][0] == QTY and t.cls == WORD and _unit_word_text(t.text):
            out[-1] = (QTY, out[-1][1] + canon)
        else:
            out.append((t.cls, canon))
    return out


def _role_change(tokens: list[Token], i: int) -> bool:
    """Spec v1.5n-J: deleting the gold space at `i` is free only if re-reading the glued text gives the same tokens with the
    same roles (`5m 2` glued is a unit with an exponent, `0x1F 2` a longer Code, `5 xy` a Word). Checked for a space
    after a token that holds a digit; a number glued to a listed unit, the blank of a digit group is no deletion."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    unit_before = (
        prev.cls == WORD and nxt.cls == QTY and nxt.canon[:1].isdigit() and _unit_word_text(prev.text)
    )  # `5 s 2`: the unit and the digits after it
    if not (any(ch.isdigit() for ch in prev.text) or unit_before) or nxt.cls not in (WORD, QTY):
        return False
    if nxt.cls == QTY and regex.match(r"\d{3}(?![\d.,])", nxt.canon) and regex.search(r"(?<!\d)\d{1,3}$", prev.text):
        return False  # the blank of a digit group (`.5m 1 000`)
    right = _glued_text(tokens, i + 1, 1)
    left = _glued_text(tokens, i - 1, -1)
    return _roles_differ(left, right, reader_rules())


@functools.lru_cache(maxsize=65536)
def _roles_differ(left: str, right: str, rules: frozenset[str]) -> bool:
    """The glued re-reading of one gap, once per pair of neighbours: `cells` runs once per cell pass (each claim, each
    point, the page and the gold), always over the same gaps, and each reading is a full tokenize."""
    return _norm_read(left + " " + right, rules) != _norm_read(left + right, rules)


def _merge_role(tokens: list[Token], i: int) -> bool:
    """Spec v1.5k Q4: whether deleting the space between `prev` and `nxt` merges a word into a Currency or a Code (or a
    Code into a word): `the USD .5` / `theUSD .5`, `4K USD` / `4KUSD`, `A-12b price` / `A-12bprice`."""
    prev, nxt = tokens[i - 1], tokens[i + 1]
    code_before = _is_code_at(tokens, i - 1, -1)
    # v1.5n N3: an unspaced-script letter (Han, Kana, Thai, ...) is its own cell and never glues into a Code
    word_before = prev.cls == WORD and reader.script_class(prev.text[-1:]) == reader.SPACED
    word_after = nxt.cls == WORD and reader.script_class(nxt.text[:1]) == reader.SPACED
    if prev.cls == QTY and prev.canon[-1:].isdigit() and nxt.cls == WORD and word_after:
        # v1.5n G8: a space between a number and a letter-initial slash/dot chain that is no listed unit: deleting it glues a
        # suffix onto the number (`7,2016 A/B` is not `7,2016A/B`); a listed unit (`10 kg`, `5 m/s`) stays free (F8)
        if _unlisted_chain(tokens, i + 1):
            return True
    if prev.cls == QTY and "^" in prev.canon and _is_code_at(tokens, i + 1, 1):
        return True  # v1.5k Q5: a quantity with an exponent and the Code after it are two roles (`10⁵ A-12b`)
    return (word_before and (_is_currency(nxt) or _is_code_at(tokens, i + 1, 1))) or (
        code_before and (word_after or _is_currency(nxt))
    )


def _exp_unit(tokens: list[Token], i: int) -> bool:
    """Spec v1.5m M3: a word that is an exact unit spelling and carries its exponent (`m²`, or after a unit operator
    `K-1`, `K⁻¹`) is that unit: its letters are exact at every level, a case change is no edit."""
    t = tokens[i]
    if t.cls != WORD or quantity.identity(t.text, fold=False) is None:
        return False
    nxt = tokens[i + 1] if i + 1 < len(tokens) and tokens[i + 1].start == t.end else None
    if nxt is not None and nxt.cls == MARK and nxt.text.isdigit() and len(nxt.text) <= 2:
        return True  # `m<sup>2</sup>`: the exponent as markup is the exponent of `m²`
    if nxt is None or nxt.cls != SYM:
        return False
    if nxt.text in quantity._SUP_GLYPHS:
        return True  # `m²`
    after = tokens[i + 2] if i + 2 < len(tokens) and tokens[i + 2].start == nxt.end else None
    negative = after is not None and after.cls == QTY and (
        (nxt.text in "-\u2212" and after.canon[:1] in "-\u2212" and len(after.canon) == 2) or (nxt.text == "\u207b" and after.canon.isdigit())
    )
    prev = tokens[i - 1] if i > 0 and tokens[i - 1].end == t.start else None
    return bool(negative and prev is not None and prev.cls == SYM and prev.text in _UNIT_DOTS)  # `·K-1`, `·K⁻¹`


def _unit_word(pieces, x: int, fold: bool) -> tuple[str, str] | None:
    """Spec section 2.5: a word written after a number, across one plain space, that names a unit is also read as that
    unit: the unit it names (an exact member of U; at Words a unique case-fold of one) and the kind of its cells,
    `p` for a reserved form, `x` for any other unit; both stay a word too, equal to their own letters."""
    t = pieces[x][1]
    k = x - 1
    if k >= 0 and pieces[k][1].cls == SPACE and len(pieces[k][1].text) == 1 and pieces[k][1].text.isspace():
        k -= 1
    if k < 0 or pieces[k][1].cls != QTY or not pieces[k][1].canon[-1:].isdigit():
        return None
    num = pieces[k][1]
    if "sup" in num.markup:
        return None  # the exponent of a unit: the word after it is the next unit, never a suffix (spec section 2.6)
    if k >= 1:
        before = pieces[k - 1][1]
        if before.end == num.start and (
            before.cls == WORD and before.text in quantity.UNITS or before.cls == SYM and before.text in "-\u2212"
        ):
            return None  # `M-1s`: the number is the exponent of the unit before it
    ident = quantity.identity(t.text, fold=fold)
    if ident is None:
        return None
    return ident, ("p" if quantity.reserved(ident) else "x")


def _exp_context(tokens: list[Token], i: int) -> bool:
    """02:20 (Q9): the unit-exponent reading of a hyphen (token `i`) after a unit needs unit context: the unit is in a Quantity (after a Number) or in a
    run of 2+ units joined by a space, `\u00b7` or `/`. Elsewhere `X-d` is a code (`Room B-7`, standalone `m-2`) and its hyphen an ordinary edit."""
    joiners = ("\u00b7", "\u22c5", "/")
    in_context = False
    if i >= 3:
        before, pw = tokens[i - 2], tokens[i - 3]
        if before.cls == SPACE or (before.cls == SYM and before.text in joiners):
            in_context = pw.cls == QTY or (pw.cls == WORD and pw.text in quantity.UNITS)
        elif before.cls == WORD or before.cls == SYM:
            return False  # a letter or symbol glued before the unit (`xm-2`) is part of a word or code
    elif i == 2 and tokens[0].cls == WORD:
        return False
    j = i + 2
    if not in_context and j + 1 < len(tokens) and (tokens[j].cls == SPACE or (tokens[j].cls == SYM and tokens[j].text in joiners)):
        in_context = tokens[j + 1].cls == WORD and tokens[j + 1].text in quantity.UNITS and tokens[j + 1].text != "in"
    return in_context


def _standalone_word(tokens: list[Token], w: int) -> bool:
    """The word at `w` stands alone (`kg-1` is a code, rule D): no unit or number before it, nor a unit operator glued to it."""
    if w < 0 or tokens[w].cls != WORD:
        return False
    if w == 0:
        return True
    prev = tokens[w - 1]
    if prev.cls in (SPACE, BREAK):
        p2 = tokens[w - 2] if w >= 2 else None
        return p2 is None or not (p2.cls == QTY or (p2.cls == WORD and p2.text in quantity.UNITS))
    return False


def _protect_exponent_sign(tokens: list[Token], out: list[Cell]) -> None:
    """Rule D (1117): the hyphen between a listed unit, in its exact spelling, and ONE digit that ends the token is the sign of an exponent
    (`m-2`, `A-2`, `pL-8`), read as a Code or as an exponent: losing or adding it changes the value, so no edit touches it. Two digits
    (`A-12`), a letter after the digit (`PL-8W`), a word that is no unit (`x-2`) and two reserved units joined by a space (`W K-1`, Q2) leave it an
    ordinary hyphen."""
    for x, c in enumerate(out):
        if c.kind != "c" or c.sym not in ("-", "\u2212"):
            continue
        i = c.tok
        t = tokens[i]
        if t.cls != SYM or i == 0 or i + 1 >= len(tokens):
            continue
        prev, nxt = tokens[i - 1], tokens[i + 1]
        if not (prev.cls == WORD and prev.end == t.start and prev.text in quantity.UNITS and prev.text != "in"):
            continue
        if not (nxt.cls == QTY and nxt.start == t.end and len(nxt.canon.lstrip("-\u2212")) == 1 and nxt.canon.lstrip("-\u2212").isdigit()):
            continue
        if i + 2 < len(tokens) and tokens[i + 2].start == nxt.end and tokens[i + 2].cls in (WORD, QTY):
            continue
        if i + 3 < len(tokens) and tokens[i + 2].cls == SYM and tokens[i + 2].text == "/" and tokens[i + 2].start == nxt.end and not (
            tokens[i + 3].cls == WORD and tokens[i + 3].text in quantity.UNITS
        ):
            continue  # a `/` after the digit is a unit separator only when a listed unit follows it (`m-2/s`); `T-1/E` is a code
        if not _exp_context(tokens, i):
            continue
        if prev.text in quantity.RESERVED and i >= 3 and tokens[i - 2].cls == SPACE and tokens[i - 3].cls == WORD and tokens[i - 3].text in quantity.RESERVED:
            continue
        out[x] = c._replace(kind="n")


def _mark_glue(out: list[Cell], tokens: list[Token] | None = None, fold: bool = False) -> None:
    """Spec §4 (Q37-Q38): a letter cell directly next to a digit cell of a number or word is glued to it, and an
    edit of it (insertion, deletion, substitution) costs infinity, so `40` is not `40a` nor `Total40`'s digits and
    `2023` is not `FY2023`. A cell of an unspaced script is exempt, and so is any cell not directly adjacent: a
    space or a mark between them keeps the ordinary cost."""
    digits = ("d", "n")
    for x, c in enumerate(out):
        if c.kind != "c" or not c.sym.isalpha() or reader.script_class(c.sym[0]) != reader.SPACED:
            continue
        before = x > 0 and out[x - 1].kind in digits
        after = x + 1 < len(out) and out[x + 1].kind in digits
        if before or after:
            op = before and after
            if op and c.sym in "xX" and out[x - 1].sym == "0" and (x < 2 or out[x - 2].kind not in digits):
                tail = ""  # `0x1F` is a hex number, one value: its x is no operator
                for d in out[x + 1 :]:
                    if d.kind not in ("d", "y", "n", "c") or len(d.sym) != 1 or not d.sym.isalnum():
                        break
                    tail += d.sym
                op = not (tail and all(ch in "0123456789abcdefABCDEF" for ch in tail))
            out[x] = c._replace(glue=True, touch=True, between=op)
    for x in range(1, len(out)):  # the letters of a word after its digits are a unit candidate's letters: kind `y`
        c, p = out[x], out[x - 1]
        if tokens is not None and tokens[c.tok].cls == WORD and reader._IDENTIFIER.fullmatch(tokens[c.tok].canon):
            continue  # spec C4: `4K` and `0x1F` are Codes, their letters no unit candidate (roles are classified before the fold)
        if c.kind == "c" and c.sym.isalpha() and c.tok == p.tok and p.kind in ("d", "y"):
            run = ""
            y = x - 1
            while y >= 0 and out[y].kind == "y" and out[y].tok == c.tok:
                run = out[y].sym + run
                y -= 1
            out[x] = c._replace(kind="y", glue=True, touch=p.kind == "d" or p.kind == "n", between=(p.kind == "y" and run not in quantity.UNITS) or (p.kind in ("d", "n") and len(_letter_tail(tokens, c)) == 1 and _letter_tail(tokens, c) not in quantity.UNITS))  # Q38: a letter glued to a number's digits is never edited (F8); 02:55 (b): a later letter glued to letters that are no listed unit is the word's, `between` marks it insertable
    if fold and tokens is not None:
        _fold_unit_case(out, tokens)


def _letter_tail(tokens: list[Token] | None, c: Cell) -> str:
    """The letters of c's token after its digits (`P` of `0P`): what the Number would be read as a unit of."""
    if tokens is None:
        return ""
    m = regex.search(r"\p{L}+$", tokens[c.tok].text)
    return "m" if m is None or m.group().lower() == "x" else m.group()  # (no letters, or the operator `x`: read as a role, never as a plain letter)


def _fold_unit_case(out: list[Cell], tokens: list[Token]) -> None:
    """Spec section 2.5 at Words, a number glued to letters that are no exact unit (`30BQ`): the letters fold to the unit identity
    when exactly one member of U has their case fold and no reserved form does (`quantity.identity`), so they are that unit's
    letters (`30Bq`); otherwise they are a plain word's, which is never a unit's letters (`30AB` is not `30ab`, whose fold is
    ambiguous). The cells of such a word keep `words` set: the flag of letters read as a word."""
    x = 0
    while x < len(out):
        if out[x].kind != "y":
            x += 1
            continue
        y = x
        while y < len(out) and out[y].kind == "y" and out[y].tok == out[x].tok:
            y += 1
        t = tokens[out[x].tok]
        tail = regex.search(r"[^\W\d_]+$", t.text) if t.cls == WORD else None
        k = out[x].tok
        if tail is not None and k + 2 < len(tokens) and tokens[k + 1].cls == SYM and tokens[k + 1].text in ("-", "\u2212") and tokens[k + 1].start == t.end and tokens[k + 2].cls == QTY and tokens[k + 2].start == tokens[k + 1].end:
            tail = None  # H2: the letters of a word whose code goes on after a hyphen and digits (`5DAC-5618`) are no unit's letters, as in `5DAC5618`
        if tail is not None and len(tail.group()) == y - x and t.text[:1].isalpha():
            pass  # a code (`SI2C`, `AB4F8`, `H2a`) has no unit's letters to fold: its letters keep the case fold of a word's
        elif tail is not None and len(tail.group()) == y - x:
            ident = quantity.identity(tail.group(), fold=True)
            if ident is not None and len(ident) == y - x:
                for j in range(x, y):
                    out[j] = out[j]._replace(sym=ident[j - x])
            else:
                for j in range(x, y):
                    out[j] = out[j]._replace(words=True)
        x = y


_THIN_GROUPED = regex.compile(r"\d{1,3}(?:[\u2009\u202f]\d{3})+(?:[.,]\d+)?")  # D: digit groups in a thin or narrow no-break space: cells like the NBSP reading, so a space of another width is one edit at Text
_PLAIN_DECIMAL = regex.compile(r"\d+[.,]\d+")  # one separator between digit runs: cells too, as a word's digits are


def _number_cells(num: str, i: int, start: bool, end: bool, group: int, rules: frozenset[str]) -> list[Cell]:
    """The cells of a whole number: one exact atom, or, for plain digits, a run of digit cells as a word's
    digits are, so a number and the digits of a word (`12` and `A12`) are compared cell by cell, and a window
    takes the complete run only (it starts and ends at the number's edges)."""
    if "digit_runs" in rules and (num.isdecimal() or ("quantity_spec" in rules and (_PLAIN_DECIMAL.fullmatch(num) or _THIN_GROUPED.fullmatch(num)))):
        last = len(num) - 1
        return [Cell(c, "n", i, start and j == 0, end and j == last, False, group) for j, c in enumerate(num)]
    return [Cell(num, "q", i, start, end, False, group)]


_MATH_SIGNS = frozenset("-−－﹣+＋±⁻⁺")
_SEPARATORS = frozenset("-,.\u2010\u2011\u3001")


def _fix_digit_gaps(out: list[Cell]) -> None:
    """What stands between two digit cells splits the digits of a number (`1 2`, `4- 2`, `1, 240`): a space, a
    break, or two or more of those and separators are exact, neither inserted nor deleted for free. One
    separator alone (`1-2`, `1,240`) stays an ordinary cell, so a hyphen and a space still replace each
    other."""
    n, x = len(out), 0
    while x < n:
        if out[x].kind not in ("d", "n") or (out[x].kind == "d" and out[x].free):  # a `<sup>` digit is no digit of a number (`m³ 7`)
            x += 1
            continue
        y = x + 1
        while y < n and (out[y].kind in ("s", "b") or (out[y].kind == "c" and out[y].sym in _SEPARATORS)):
            y += 1
        if y < n and out[y].kind in ("d", "n") and y > x + 1:
            gap = range(x + 1, y)
            if len(gap) == 2 and out[x + 1].kind == "c" and out[x + 1].sym == "." and out[x + 2].kind in ("s", "b") and "quantity_spec" in rules_now():
                x = max(y, x + 1)  # RC: a period and its blank end a sentence (`863. 18`), they do not split one number's digits
                continue
            if len(gap) >= 2 or out[x + 1].kind in ("s", "b") or (out[x].kind == out[y].kind == "n" and out[x].tok != out[y].tok and out[x + 1].sym in (",", "\u3001")):
                for z in gap:
                    sym = " " if out[z].kind in ("s", "b") else out[z].sym
                    out[z] = out[z]._replace(sym=sym, kind="n", free=False)
        x = max(y, x + 1)


def _word_script_base(parts: list[str], j: int) -> bool:
    """Whether the glyph run that part `j` of a word belongs to stands on a letter (`CO₂`): False when its base is a digit
    or another character that is no letter (`kg10₅`, `)₂`)."""
    k = j - 1
    while k >= 0 and parts[k] in _SUBSCRIPTS + _SUPERSCRIPTS:
        k -= 1
    return k >= 0 and parts[k][-1:].isalpha()


def _index_base(prev: Token, glyphs: str, t: Token) -> bool:
    """Whether `t`, a glyph digit, follows a Word or a glyph digit of the same kind directly (`CO₂₃`)."""
    return prev.end == t.start and (
        prev.cls == WORD or (prev.cls == SYM and prev.text in glyphs) or (prev.cls == QTY and prev.canon[-1:].isdigit())
    )


def _between_digits(tokens: list[Token], i: int) -> bool:
    """A Mark whose neighbours are numbers (with at most one space after it): `12[3] 4`, `12[3]4`."""
    a = tokens[i - 1] if i > 0 else None
    j = i + 1
    if j < len(tokens) and tokens[j].cls == SPACE:
        j += 1
    b = tokens[j] if j < len(tokens) else None
    return bool(a and b and a.cls == QTY and b.cls == QTY and a.canon[-1:].isdigit() and b.canon[:1].isdigit())


def _exact_exponents(tokens: list[Token], sup: str) -> dict[int, tuple[str, dict[str, str]]]:
    """Spec exponent flattening law: a raised exponent (superscript glyphs, or a `<sup>` element) whose base is a
    number, a symbol or a closing bracket is printed, never flattened: its sign and digits are exact cells (token
    index -> (the printed text, digit -> printed digit)), at every level and k. After a letter the exponent may
    flatten (`x⁻¹` is `x-1` at Cased and Words), and `_glyph_exponents` reads that case."""
    subs = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
    tables = {"sup": {str(d): g for d, g in enumerate(sup)}, "sub": {str(d): g for d, g in enumerate(subs)}}
    signs = {"sup": "\u207b", "sub": "\u208b"}
    found: dict[int, tuple[str, dict[str, str]]] = {}
    base: dict[int, Token] = {}  # the token a run of raised or lowered glyphs stands on
    for i in range(1, len(tokens)):
        t, a = tokens[i], tokens[i - 1]
        if t.cls not in (SYM, QTY) or a.end != t.start:
            continue
        glyph = bool(t.text) and (all(ch in sup or ch == "\u207b" for ch in t.text) or all(ch in subs or ch == "\u208b" for ch in t.text))
        form = "sub" if "sub" in t.markup else "sup"
        raised = ("sup" in t.markup or "sub" in t.markup) and (t.canon.isdecimal() or t.canon == "-")
        if not (glyph or raised):
            continue
        root = base.get(i - 1, a)
        base[i] = root
        if root.cls == WORD:
            continue
        if glyph:
            printed, table = t.text, tables["sub" if all(ch in subs or ch == "\u208b" for ch in t.text) else "sup"]
        else:
            printed = signs[form] if t.canon == "-" else "".join(tables[form].get(ch, ch) for ch in t.canon)
            table = tables[form]
        found[i] = (printed, table)
    return found


def _printed_cell(c: Cell, printed: str, table: dict[str, str]) -> str:
    """The printed glyph of one cell of a raised or lowered run: the token's printed text when the cell stands for all of
    it, else the glyph of its own digit or sign."""
    if len(c.sym) != 1:
        return printed
    if c.sym in "-\u2212\u207b\u208b":
        return printed[0] if printed[:1] in ("\u207b", "\u208b") else c.sym
    return table.get(c.sym, c.sym)


def _glyph_exponents(tokens: list[Token], out: list[Cell], at_text: bool) -> None:
    """Spec v1.5j ruling: at Text the printed form of a letter's negative exponent counts (`x⁻¹` is not `x-1`; a
    `<sup>-1</sup>` is the glyph form). The sign and digits of one are glyph cells here; at Cased and Words the
    folded reading is read, where the forms are equal."""
    sup = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
    marked: dict[int, str] = {}
    for i in range(1, len(tokens) - 1):
        a, s, d = tokens[i - 1], tokens[i], tokens[i + 1]
        if not (a.cls == WORD and s.cls == SYM and s.canon == "-" and d.cls == QTY and d.canon.isdecimal()):
            continue
        if not (s.start == a.end and d.start == s.end):
            continue
        glyph = (s.text == "\u207b" and d.text and all(ch in sup for ch in d.text)) or ("sup" in s.markup and "sup" in d.markup)
        if glyph:
            marked[i] = "\u207b"
            marked[i + 1] = d.canon
    exponent = _exact_exponents(tokens, sup)
    if exponent:
        for x, c in enumerate(out):
            if c.tok in exponent and c.kind in ("c", "n", "q", "z"):
                out[x] = c._replace(sym=_printed_cell(c, *exponent[c.tok]), kind="g", free=False, start=False)
    if not at_text:
        for x, c in enumerate(out):
            if c.sym == "\u207b" and c.kind in ("c", "n") and tokens[c.tok].canon == "-":
                out[x] = c._replace(sym="-")  # Cased and Words read the folded sign
    if at_text:
        for x, c in enumerate(out):  # `12m²` is not `12m2` at Text: the printed exponent form (Q2, v1.5k)
            if c.kind == "u" and c.sym[:1] == "^" and c.sym[1:].lstrip("-").isdecimal() and tokens[c.tok].cls == QTY \
                    and any(ch in sup for ch in tokens[c.tok].text):
                digits = "".join(sup[int(ch)] if ch.isdecimal() else ch for ch in c.sym[1:])
                out[x] = c._replace(sym="^" + digits)
    if not marked:
        return
    for x, c in enumerate(out):
        m = marked.get(c.tok)
        if m is None:
            continue
        if m == "\u207b":
            out[x] = c._replace(sym=m if at_text else "-", kind="g", between=True, free=False, start=False)
        elif at_text and c.sym.isdecimal():
            out[x] = c._replace(sym=sup[int(c.sym)], kind="g", between=True, start=False)


def _unit_character_words(tokens: list[Token], out: list[Cell]) -> None:
    """Spec (v1.5h, Q4 guard): a word after a number that starts with a reserved unit character is that word, not the
    unit plus letters (`5 Ωm` is not `5 Ω`): its letters are never inserted or deleted."""
    for x, c in enumerate(out):
        t = tokens[c.tok]
        if c.kind != "c" or t.cls != WORD or len(t.text) < 2 or t.text[0].isascii() or not quantity.reserved(t.text[0]):
            continue
        j = c.tok - 1
        if j >= 0 and tokens[j].cls == SPACE:
            j -= 1
        if j >= 0 and tokens[j].cls == QTY and tokens[j].canon[-1:].isdecimal():
            out[x] = c._replace(glue=True)


def _signed_after_unit(tokens: list[Token], i: int) -> bool:
    t = tokens[i]
    if not (len(t.text) == 1 and t.text.isspace()) or i == 0 or i + 1 >= len(tokens):
        return False
    a, b = tokens[i - 1], tokens[i + 1]
    unit = (a.cls == WORD and a.text in quantity.UNITS) or (a.cls == QTY and a.canon[-1:].isalpha())
    return unit and b.cls == QTY and b.canon[:1] in ("-", "\u2212")


def _written_after(t: Token) -> bool:
    """A quantity whose currency sign is written after the number (the reader keeps its canon with the sign first)."""
    w = t.text.rstrip()
    w = w.lstrip("+-\u2212\u00b1")  # a leading sign does not change the side of the currency sign
    if w[-3:] in quantity.ISO4217 and w[-3:].isupper() and not w[:1].isalpha():
        return True  # spec v1.5 W3: an ISO 4217 code after the number is a suffix currency, as a symbol is
    return bool(w) and unicodedata.category(w[-1]) == "Sc" and unicodedata.category(w[0]) != "Sc"


def _split_currency(num: str) -> tuple[str, str, str] | None:
    """A number written with a currency sign before it cut into the sign (with any sign before it), the blank
    after it ("" when glued) and the number: `$ 45` -> `$`, ` `, `45`; None when there is no currency sign."""
    k = 0
    while k < len(num) and not num[k].isdigit() and num[k] != ".":
        k += 1
    lead = num[:k]
    sign = "".join(c for c in lead if not c.isspace())
    if not any(unicodedata.category(c) == "Sc" for c in lead) and sign.strip("+-\u2212\u00b1") not in quantity.ISO4217:
        return None  # (spec v1.5 D13: an ISO 4217 code is a currency sign too, a sign beside it as for a symbol, W3m)
    return sign, " " if len(sign) < len(lead) else "", num[k:]


def _split_unit(canon: str) -> tuple[str, str, str]:
    """A quantity's spelling cut into its number, the blank before the unit ("" when glued) and its unit
    or percent sign: `4.8 kg` -> `4.8`, ` `, `kg`. A quantity that ends in a digit has no unit."""
    k = len(canon)
    while k > 0 and not canon[k - 1].isdigit():
        k -= 1
    if k == 0 or k == len(canon):
        return canon, "", ""
    head, tail = canon[:k], canon[k:]
    if tail[0].isspace():
        return head, " ", tail[1:] or ""
    return head, "", tail


def _sign_of_word(parts: list[str], j: int) -> bool:
    """Whether cluster `j` is the sign that starts a word of digits and letters (`-3.2x1.5`): exact."""
    signs = ("-", "−", "－", "﹣", "+", "＋", "±")
    return j == 0 and len(parts) > 1 and parts[0] in signs and parts[1][:1].isdigit()


_CJK_NAMES = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL")


def _inside_word(tokens: list[Token], i: int) -> bool:
    """A Mark between two glued letters or digits (`a<sup>1</sup>s`, `a<sup>1</sup>7`): it sits inside its word."""
    t = tokens[i]
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    return bool(prev and nxt and prev.cls == WORD and prev.end == t.start and prev.text[-1:].isalnum() and nxt.start == t.end and nxt.cls in (WORD, QTY) and nxt.text[:1].isalnum())


def _sup_digits(tokens: list[Token], i: int) -> bool:
    """A mark of one to three digits written right after a letter (`m<sup>2</sup>`, `Leng<sup>1</sup>`)."""
    t = tokens[i]
    prev = tokens[i - 1] if i else None
    text = t.text
    if t.cls == MATH and "space_charged" in rules_now() and (m := regex.fullmatch(r"\$\^\{?(\d{1,3})\}?\$", text)):
        text = m.group(1)  # 1117 (e): a math span that is only a raised digit (`Cases$^1$`) is the digit's Mark like `<sup>1</sup>`
    return (
        text.isdigit()
        and len(text) <= 3
        and prev is not None
        and prev.cls == WORD
        and prev.end == t.start
        and prev.text[-1:].isalpha()
    )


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
        if end == 0 and t.cls == QTY and "quantity_spec" in rules_now():
            text = text.lstrip("+-\u2212") or text  # spec D8: the sign after a Han letter is glued to its number
        name = unicodedata.name(text[end], "")
        return name.startswith(("LATIN", "DIGIT"))

    return (cjk(a, -1) and latin(b, 0)) or (latin(a, -1) and cjk(b, 0))


def _glued(a: str, b: str) -> bool:
    """Whether two neighbouring clusters of one Word sit at the seam of two glued words: a lower-case letter
    then an upper-case one of a script that has no identifiers of its own (`ПостачальникТовариство`). Latin
    camel case (`catDog`) and a letter next to a digit (`Total2`) are identifiers: no claim ends in one."""
    x, y = a[:1], b[:1]
    if not (x.islower() and y.isupper()):
        return False
    nx, ny = unicodedata.name(x, ""), unicodedata.name(y, "")
    return bool(nx) and not nx.startswith("LATIN") and nx.split()[0] == ny.split()[0]


def _math_quantity(tokens: list[Token], i: int, reading: str):
    """Spec v1.5 D17, the one Quantity binding law (`reader._spec_spaced_end`, through the shared scanner) for a Number whatever
    its source: when the reading of the math span at `i` ends in a Number and a currency sign follows it after one blank (NBSP
    included) or none, the scanner reads the two as one Quantity. Returns (the tokens of the reading with that Quantity, the
    count of source tokens consumed), or None. A Code that ends in a digit is no Number: the scanner does not bind it."""
    j = i + 1
    blank = tokens[j].text if j < len(tokens) and tokens[j].cls == SPACE and len(tokens[j].text) == 1 else ""  # W2a: a source newline is a Space here too (a <br> is a Break token)
    j += bool(blank)
    code = j < len(tokens) and tokens[j].cls == WORD and tokens[j].text in quantity.ISO4217 and tokens[j].text.isupper()  # W3: a code binds as a sign does
    if not (code or (j < len(tokens) and tokens[j].cls == SYM and len(tokens[j].text) == 1 and unicodedata.category(tokens[j].text) == "Sc")):
        return None
    follow = "".join(u.text for u in tokens[j + 1 : j + 3])[:2]
    line = reading + blank + tokens[j].text + follow
    read = list(reader.tokenize(line, rules=reader_rules()))
    stop = len(reading) + len(blank) + len(tokens[j].text)
    for n, u in enumerate(read):
        if u.cls == QTY and u.start < len(reading) <= stop <= u.end:
            return read[: n + 1], j + 1 - i
    return None


def _expanded(tokens: list[Token]):
    """(index, token) pairs, a `Math` token replaced by the tokens of its text reading, each with the math
    token's index: math reads as words, quantities and symbols as the text around it does."""
    i, spec = 0, "quantity_spec" in rules_now()
    while i < len(tokens):
        t = tokens[i]
        if t.cls == MATH:
            reading = mathread.exponents(t.text, t.canon) if spec else t.canon
            read, used = list(reader.tokenize(reading, rules=reader_rules() | {"math_reading"})), 1
            if spec and (bound := _math_quantity(tokens, i, reading)) is not None:
                read, used = bound
            sp = spec and "space_charged" in rules_now()
            if (sp and used == 1 and len(read) == 1 and read[0].cls == SYM and read[0].canon in ("-", "+") and i + 1 < len(tokens)
                    and tokens[i + 1].cls == QTY and tokens[i + 1].start == t.end and tokens[i + 1].canon[:1].isdigit()):
                q = tokens[i + 1]  # 1117 (8): a math span that is only a sign, glued to a number, is that number's sign (`$-$11` is `-11`)
                yield i, dataclasses.replace(q, text=read[0].canon + q.text, canon=read[0].canon + q.canon, start=t.start, cell=t.cell)
                i += 2
                continue
            prev = None
            for u in read:
                if sp and prev is not None and prev.cls not in (SPACE, BREAK) and u.cls not in (SPACE, BREAK) and not (set(prev.text[-1:] + u.text[:1]) & set(_SUPERSCRIPTS + _SUBSCRIPTS)):
                    yield i, dataclasses.replace(u, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), cell=t.cell)  # 09:15 (3): a blank in a math span's reading is no content: a free blank between its tokens
                yield i, dataclasses.replace(u, cell=t.cell, markup=u.markup | {"mathblank"} if sp and u.cls == SPACE else u.markup)
                prev = u
            i += used
        else:
            yield i, t
            i += 1


def _glyph_marks(pieces, tokens):
    """09:30 / fix list (e): the page's raised digit written as glyphs (`Cases¹`) after a word that is no operand is a Mark, as `Cases<sup>1</sup>` is: the gold's plain
    digit meets it at the same price (one edit at Text, free from Cased on). An operand's exponent (`x² + y²`) stays what it is."""
    raised = _exponents(pieces, tokens, strict=True)  # a math span's `$^1$` after a word is a Mark like the glyph (1117 (e)); an operator beside it still makes an exponent
    out = []
    for x, (i, t) in enumerate(pieces):
        if (t.cls in (SYM, MARK) and t.text and all(ch in _SUPERSCRIPTS for ch in t.text) and x > 0 and pieces[x - 1][1].cls == WORD
                and not any((i, ch) in raised for ch in t.text) and t.cell == pieces[x - 1][1].cell):
            digits = "".join(str(_SUPERSCRIPTS.index(ch)) for ch in t.text)
            t = dataclasses.replace(t, cls=MARK, text=digits, canon=digits, markup=t.markup | {"sup"})
        elif (t.cls == SYM and tokens[i].cls == MATH and tokens[i].text.startswith("$^") and x > 0 and pieces[x - 1][0] != i and pieces[x - 1][1].cls in (WORD, SYM)
                and t.text and not any(ch.isalnum() or ch in _SUPERSCRIPTS for ch in t.text) and (x + 1 == len(pieces) or pieces[x + 1][0] != i)):
            t = dataclasses.replace(t, cls=MARK)  # 12:10 C: a math span that is only a raised glyph (`$^{\\ddagger}$`) is the glyph's Mark like `<sup>‡</sup>`
        out.append((i, t))
    return out


def _combining_blanks(pieces):
    """1117 12:10 B/K, 11:58: the edit unit is the grapheme cluster, so a blank before a combining mark (Mn/Mc) that the page or the gold writes apart (`ꤢꤨ ꤭`) is an artefact: the mark
    joins the cluster it belongs to, and the blank stays as a cell after it (free from Cased on by `_space_free_context`, one edit at Text)."""
    out, x = [], 0
    while x < len(pieces):
        i, t = pieces[x]
        if (t.cls == WORD and x + 2 < len(pieces) and pieces[x + 1][1].cls == SPACE and len(pieces[x + 1][1].text) == 1 and pieces[x + 2][1].cls in (WORD, SYM)
                and pieces[x + 2][1].text and unicodedata.category(pieces[x + 2][1].text[0]) in ("Mn", "Mc") and pieces[x + 2][1].cell == t.cell
                and pieces[x + 1][0] == i + 1 and pieces[x + 2][0] == i + 2):
            k, m = pieces[x + 2]
            mark = m.text if all(unicodedata.category(ch) in ("Mn", "Mc") for ch in m.text) else m.text[:1]
            if mark == m.text:
                out.append((i, dataclasses.replace(t, text=unicodedata.normalize("NFC", t.text + m.text), canon=unicodedata.normalize("NFC", t.canon + m.canon), end=t.end)))
                out.append(pieces[x + 1])
                x += 3
                continue
        out.append(pieces[x])
        x += 1
    return out


def _underscore_runs(pieces):
    """11:03: a run of three or more glued underscore symbols is ONE token `___` (never a leader): gold `__` against the page's run is a substitution and a
    deletion. No character stands in for it, so no real character can meet it."""
    out, k = [], 0
    while k < len(pieces):
        i, t = pieces[k]
        if t.cls == SYM and t.text == "_":
            j = k
            while j < len(pieces) and pieces[j][1].cls == SYM and pieces[j][1].text == "_" and pieces[j][1].cell == t.cell:
                j += 1
            if j - k >= 3:
                out.append((i, dataclasses.replace(t, text="___", canon="___", markup=t.markup | {"urun"})))
                k = j
                continue
            if j - k == 2:
                out.append((i, dataclasses.replace(t, text="__", canon="__", markup=t.markup)))  # 12:50: two glued underscores are content and one unit: no window starts or ends between them ('a b' ~ 'a __ b' is 2 edits)
                k = j
                continue
        out.append(pieces[k])
        k += 1
    return out


def _script_glyph(ch: str) -> bool:
    """A superscript or subscript glyph (`²`, `⁻`, `₁`): a math span's exponent or index glued to its operand."""
    return unicodedata.name(ch, "").startswith(("SUPERSCRIPT", "SUBSCRIPT"))


def _gold_math_blanks(pieces):
    """10:30 (c): the gold's math reads like the page's: a blank between two tokens of one math span (and one the span writes) is free to insert, to
    delete and to match (09:15 (3)), so `$\\alpha + \\beta$` and `α + β` are equal both ways."""
    out, prev = [], None
    for i, t in pieces:
        if t.math and t.cls not in (SPACE, BREAK):
            if prev is not None and prev.math and prev.cls not in (SPACE, BREAK) and not any(_script_glyph(ch) for ch in prev.text[-1:] + t.text[:1]):
                out.append((i, dataclasses.replace(t, cls=SPACE, text=" ", canon=" ", markup=frozenset({"mathblank"}), math=True)))
        elif t.cls == SPACE and t.math:
            t = dataclasses.replace(t, markup=t.markup | {"mathblank"})
        out.append((i, t))
        prev = t
    return out


def _binary_pm(tokens: list[Token], j: int) -> bool:
    """Whether token `j` is a ± or ∓ operator between two Numbers (each side a Quantity, blanks aside)."""
    if not (0 <= j < len(tokens)) or tokens[j].cls != SYM or tokens[j].text not in ("\u00b1", "\u2213"):
        return False
    a = j - 1
    while a >= 0 and tokens[a].cls == SPACE:
        a -= 1
    b = j + 1
    while b < len(tokens) and tokens[b].cls == SPACE:
        b += 1
    return a >= 0 and b < len(tokens) and tokens[a].cls == QTY and tokens[b].cls == QTY and tokens[b].text[:1].isdigit()


_INNER_OPEN, _INNER_CLOSE = frozenset("([{"), frozenset(")]}")


_DAGGERS = frozenset("\u2020\u2021\u00a7\u00b6")


def _space_free_context(tokens: list[Token], i: int, rules: frozenset[str], keep_marks: bool) -> bool:
    """SP2 (space_charged): the contexts where a space edit stays free from Cased on, on either side: a space beside a
    Mark that is left out of the reading (v1.5n-S1); between Han/kana, Hangul or phrase-spaced clusters or beside a Latin
    letter or digit (reader); next to a script written without word spaces (script-free)."""
    prev = tokens[i - 1] if i > 0 else None
    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
    if "marks_free" in rules and ((prev is not None and prev.cls == MARK) or (nxt is not None and nxt.cls == MARK)):
        return True  # 02:35: no special case for a claim of Marks only: its blanks beside a Mark are as free as with a word around it
    if prev is None or nxt is None:
        return False
    if _script_free(tokens, i) or _cjk_latin(tokens, i):
        return True
    if "space_charged" in rules and nxt.text and unicodedata.category(nxt.text[0]) in ("Mn", "Mc"):
        return True  # 1117 12:10 B/K: a blank before ANY combining mark (Mn/Mc), also after a base+vowel+tone stack, is an artefact: free from Cased on, one edit at Text
    if "space_charged" in rules and nxt.cls == SYM and nxt.text in _DAGGERS and prev.cls in (WORD, SYM) and not nxt.text.isspace():
        return True  # 1117 12:10 C, every form: a blank before a dagger-class glyph (the plain form of a raised mark) is free from Cased on, one edit at Text
    if "quantity_spec" in rules and (_binary_pm(tokens, i - 1) or _binary_pm(tokens, i + 1)):
        return True  # 02:25: the blanks of a binary ± or ∓ between two Numbers are typographic
    if "space_charged" in rules and ((prev.cls == SYM and prev.text in _INNER_OPEN) or (nxt.cls == SYM and nxt.text in _INNER_CLOSE)):
        return True  # 10:25 (C11 family): a blank on the INNER side of a bracket is typographic, free from Cased on (one edit at Text)
    if "quantity_spec" in rules and ("typo_dash" in prev.markup or "typo_dash" in nxt.markup):
        return True  # S2 (03:45): the spacing of an em or en dash is typographic, free both ways from Cased on

    def unspaced(t: Token, end: int) -> bool:
        return t.cls == WORD and bool(t.text) and reader.script_class(t.text[end]) in (reader.CHARACTER, reader.PHRASE)

    if "space_charged" in rules and prev.text and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in prev.text):
        return False  # grid1 L2: only a blank BEFORE a combining mark is an artefact; one after a dependent sign, before a letter, costs
    return unspaced(prev, -1) or unspaced(nxt, 0)


def _script_free(tokens: list[Token], i: int) -> bool:
    """A space between two Hangul syllables or two phrase-spaced clusters."""
    j, k = i - 1, i + 1
    if j < 0 or k >= len(tokens):
        return False
    a, b = tokens[j], tokens[k]
    return a.cls == WORD and b.cls == WORD and a.script == b.script and a.script in ("hangul", "phrase")


def before(x: Window, y: Window) -> bool:
    """Whether the window `x` ends before the window `y` begins: by tokens, and by position when both sit in
    one word (the two halves of glued words)."""
    return x.last < y.first or (x.last == y.first and x.hi <= y.lo)


class Window(NamedTuple):
    first: int  # the first content token it covers (index in the token list)
    last: int  # the last content token it covers
    cost: int
    lo: int  # cell offsets in the output's cells
    hi: int


def _digits_agree(g: Cell, o: Cell) -> bool:
    """A digit of a number and a digit of a word are the same cell when they spell the same digit, but a
    number's digit is never a free superscript digit that may be a footnote mark (`Smith 1`, `Smith¹`)."""
    pair = {g.kind, o.kind}
    if len(pair) == 2 and pair <= {"u", "p", "x"}:
        return True  # a word's unit candidate is the unit of the same letters
    if pair == {"z", "d"} and g.sym == o.sym:
        return True
    if pair == {"g", "c"} and g.sym == o.sym == "-" and (g if g.kind == "g" else o).between:
        return True  # the sign of a letter's raised exponent is the hyphen the page writes at Cased and Words (v1.5j)
    if pair == {"c", "d"} and g.sym == o.sym and g.sym in _MATH_SIGNS:
        return True  # the sign of a formula's number is the sign the text writes (`x+1`)
    return pair == {"n", "d"} and not (g.free or o.free)


def _same_raised(g: Cell, o: Cell) -> bool:
    """A superscript glyph of the gold and the output's raised digit (`<sup>2</sup>`, a Mark) are one superscript, at every point (09:15 a)."""
    gl, mk = (g, o) if g.kind == "g" else (o, g)
    return len(gl.sym) == 1 and gl.sym in _SUPERSCRIPTS and (mk.sym == gl.sym or mk.sym == str(_SUPERSCRIPTS.index(gl.sym)))


def _sub(g: Cell, o: Cell, rules: frozenset[str]) -> int:
    if g.kind == "d" and o.kind == "m" and "space_charged" in rules and g.sym.isdigit() and (g.sym == o.sym or (len(o.sym) == 1 and o.sym in _SUPERSCRIPTS and _SUPERSCRIPTS.index(o.sym) == int(g.sym))):
        return 1  # 09:30: a gold plain digit glued after letters may be an output raised digit (one edit at Text; the Cased/Words reading is the same digit)
    if g.kind == o.kind == "c" and {g.sym, o.sym} == {"\u3001", ","} and "quantity_spec" in rules:
        return 0  # 09:05 (2): U+3001 equals `,` at every point, like U+FF0C (its role stays a separator, it never joins digits)
    if g.kind == o.kind == "q" and g.sym == o.sym and g.between != o.between and g.sym[:1] in ("-", "\u2212"):
        return INF  # a Sign after a blank and an exponent's sign are two roles
    if {g.kind, o.kind} == {"g", "m"} and "space_charged" in rules and _same_raised(g, o):
        return 0  # 03:10 L6: a raised digit after a word that is no listed unit is a Mark on the page, a glyph in the gold: the same cell
    if {g.kind, o.kind} in ({"s", "y"}, {"e", "y"}) and (g if g.kind == "y" else o).between and (g if g.kind == "y" else o).touch and "space_charged" in rules:
        return 2  # 03:10 L6: a blank for the letter a number gets glued that is no listed unit's: an ordinary blank-for-character substitution, two edits
    if g.kind == "c" and o.kind == "m" and o.touch and g.sym == o.sym and "space_charged" in rules:
        return 0 if o.free else 1  # 1117 12:10 C: the gold's plain glyph is the page's raised glyph Mark: free from Cased on, one edit at Text
    if g.kind == "m" or o.kind == "m":
        return 0 if g.kind == o.kind and g.sym == o.sym else INF
    if g.kind == "e" and o.kind in ("s", "b"):
        return 0  # the gold's exact space is matched by the page's space or break
    if g.kind == "e" and g.sym == " " and o.kind == "n" and o.sym == " " and "quantity_spec" in rules:
        return 0  # ... and by the page's blank beside a number: the same blank, read as the digit gap's (v1.5n-J reflexivity)
    if g.kind == "n" and g.sym == " " and o.kind == "s" and o.sym == " " and "quantity_spec" in rules and not o.seam:
        return 0  # the gold's space between two numbers meets a page space that something was inserted after (`12.5 #0.05`)
    if {g.kind, o.kind} == {"g", "c"} and g.sym == o.sym and len(g.sym) == 1 and _script_glyph(g.sym) and "space_charged" in rules:
        return 0  # 1117 11:41 (math identity): the same raised or lowered glyph, read as an exponent cell on one side (gold tokens) and as a plain symbol on the other (a page's math span)
    if g.kind in EXACT or o.kind in EXACT:
        if g.sym == o.sym and (g.kind == o.kind or _digits_agree(g, o) or ({g.kind, o.kind} == {"n", "c"} and g.sym in ("-", "\u2212", ","))):
            return 0  # (a protected exponent hyphen or the comma of a list of numbers, kind `n`, is the same character as the plain one, kind `c`: it only cannot be inserted or deleted, rule D, C)
        if "g" in (g.kind, o.kind) and "n" in (g.kind, o.kind) and (g if g.kind == "g" else o).between:
            gl, nn = (g, o) if g.kind == "g" else (o, g)
            if len(gl.sym) == 1 and gl.sym in _SUPERSCRIPTS and nn.sym == str(_SUPERSCRIPTS.index(gl.sym)):
                return 1  # the glyph digit of an exponent and its plain digit: one edit at Text (`x⁻¹`, `x-1`)
        if {g.kind, o.kind} == {"g", "c"} and {g.sym, o.sym} == {"\u207b", "-"} and (g if g.kind == "g" else o).between:
            return 1  # the printed sign of a letter's exponent and the page's hyphen: one edit at Text (`x⁻¹`, `x-1`)
        if g.kind == "g" and o.kind == "d" and (o.free or o.touch) and len(g.sym) == 1 and g.sym in _SUPERSCRIPTS and o.sym == str(_SUPERSCRIPTS.index(g.sym)):
            return 0  # the glyph and the `<sup>` digit are one superscript
        if {g.kind, o.kind} <= {"d", "z"} and len(g.sym) == len(o.sym) == 1 and (g.sym in _SUBSCRIPTS) != (o.sym in _SUBSCRIPTS):
            sub, plain = (g.sym, o.sym) if g.sym in _SUBSCRIPTS else (o.sym, g.sym)
            if ord(sub) - 0x2080 == int(plain) if plain.isdigit() else False:
                return 1  # at Text a subscript digit and its plain digit are one edit apart (Q43)
        if {g.kind, o.kind} == {"q", "n"} and "space_charged" in rules:
            q, d = (g, o) if g.kind == "q" else (o, g)
            if q.touch and d.touch and len(q.sym) == 2 and q.sym[1:] == d.sym and d.sym.isdigit() and q.start and q.end:
                return 0  # 03:05 (ii): the digit of a standalone code `kg-1` and the number of `kg 1`: the hyphen is the one edit
        if {g.kind, o.kind} == {"q", "d"}:
            q, d = (g, o) if g.kind == "q" else (o, g)
            if len(q.sym) == 2 and q.sym[0] in "-\u2212" and q.sym[1:] == d.sym and d.sym.isdigit() and q.start and q.end and not d.free:
                return 0  # 02:20 (Q9): outside unit context the exponent's digit is a digit of a code (`kg-1`, `kg1`): its hyphen is the one edit
        if g.kind == o.kind == "n" and g.sym != o.sym and g.sym.isspace() and o.sym.isspace():
            return 1  # the separator of a digit group in another space (NBSP for ASCII): one edit at Text
        if g.kind == o.kind == "u" and g.sym != o.sym and g.sym[:1] == o.sym[:1] == "^":
            plain = {ord(ch): str(i) for i, ch in enumerate("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")}
            if g.sym[1:].translate(plain) == o.sym[1:].translate(plain):
                return 1  # a unit's exponent written as a glyph or as digits: one edit at Text (v1.5k Q2)
        if g.kind == o.kind == "n" and "\u207b" in (g.sym, o.sym) and {g.sym, o.sym} - {"\u207b"} <= {"-", "\u2212"}:
            return 1  # the printed form of an exponent sign (`kg⁻¹`, `kg-1`): one edit at Text
        if g.kind == o.kind == "n" and {g.sym, o.sym} == {"-", "\u2212"}:
            return 0  # the dash of a unit exponent: hyphen and minus sign are one exponent sign at every point (v1.5g, reference)
        if {g.kind, o.kind} == {"u", "y"} and g.sym == o.sym and not (g if g.kind == "y" else o).words:  # (symmetric: spec v1.5b Q5)
            return 0  # spec C12: `Total 40 kg` is `Total40kg`: the unit letters of the gold are the letters glued to its digits
        if g.kind == "c" and o.kind == "x" and (g.sym == o.sym or (o.words and g.sym == o.sym.lower())):
            return 0  # a word of the gold is found in the same letters the page also reads as a unit
        if "p" in (g.kind, o.kind) and {g.kind, o.kind} == {"p", "c"}:
            p, c = (g, o) if g.kind == "p" else (o, g)  # the Word reading of a reserved word (spec section 2.5)
            if p.sym == c.sym or (p.words and p.sym.lower() == c.sym):
                return 0
            return 1  # only one side reads a unit candidate here: its letters are an ordinary edit (F9, C1 needs both sides)
        if g.kind == o.kind == "q" and len(g.sym) == 2 and g.sym[::-1] == o.sym and "quantity_spec" in rules:
            return 1  # `$-5` and `-$5` at Text: the order of the two signs is spelling, one edit
        if g.kind == o.kind == "q" and len(g.sym) == 4 and o.sym in (g.sym[1:] + g.sym[0], g.sym[-1] + g.sym[:-1]) and "quantity_spec" in rules:
            return 1  # `USD-5` and `-USD5` at Text: the same, the sign and the code of an ISO currency
        if {g.kind, o.kind} == {"e", "c"} and {g.sym, o.sym} == {" ", "-"} and not (g.touch or o.touch) and "space_charged" in rules:
            return 1  # 03:05 (ii): the separator law reaches the exact blank before a number: standalone `kg 1` and `kg-1` (a code, rule D) are one edit apart; a protected exponent hyphen is not this cell
        if {g.sym, o.sym} == {"-", " "} and "c" in (g.kind, o.kind) and ({g.kind, o.kind} & {"d", "n"}):
            return 1  # a hyphen between digits and a space stand for each other (`1-2`, `1 2`)
        return INF
    if (g.kind == "s") != (o.kind == "s") and "space_charged" in rules and {g.kind, o.kind} <= {"s", "c"} and not (g.sym in _COMPOUND_SEPARATORS and o.sym in _COMPOUND_SEPARATORS and not (g.touch or o.touch)):
        return INF  # grid1 L1 (law): a blank and an intra-word hyphen are both separators: separator for separator costs 1; a blank for any other character, or the reverse, costs 2 (delete + insert)
    if {g.sym, o.sym} == {"x", "\u0445"} and g.kind == o.kind == "c":
        return 1  # spec v1.5 Q8: at Text the Cyrillic spelling of the operator is one edit
    if g.sym != o.sym and (g.glue or o.glue):
        if g.sym.lower() == o.sym.lower() and "quantity_spec" in rules and (
            not (g.touch or o.touch) or (g.between or o.between) and g.sym.lower() == "x"
        ):
            return 1  # a case edit of a glued letter that no digit touches (`1Fs`/`1FS`), or of the operator in `0x1`
        return INF
    if g.sym != o.sym and (_enclosed_numeral(g.sym) or _enclosed_numeral(o.sym)):
        return INF  # N3 (spec-ref 550f8e1): an enclosed numeral glyph is never substituted by another character
    return 0 if g.sym == o.sym else 1


def _enclosed_numeral(sym: str) -> bool:
    if len(sym) != 1 or sym.isascii() or unicodedata.category(sym) != "No":
        return False
    name = unicodedata.name(sym, "")
    return name.startswith(("CIRCLED DIGIT", "CIRCLED NUMBER", "PARENTHESIZED", "DINGBAT", "DOUBLE CIRCLED")) or ("FULL STOP" in name and name.startswith(("DIGIT", "NUMBER")))


Row = dict[int, dict[int, int]]


def _gone(spec: bool, g: Cell) -> int:
    """What deleting the gold's cell `g` costs: INF when no edit touches it."""
    return INF if g.kind in EXACT or g.glue or (spec and g.kind == "m" and not g.sym.isspace()) else (0 if g.free else 1)  # v1.5b: a gold Mark is protected


class _Rows:
    """The search's row transitions over the output's cells `b`: a relaxation (counted, the deterministic measure of the search's work) and the
    insertions of the output's cells along a row."""

    def __init__(self, b: list[Cell], k: int, spec_ins: bool) -> None:
        self.b, self.k, self.spec_ins = b, k, spec_ins
        self.states = 0

    def relax(self, row: Row, j: int, c: int, st: int) -> None:
        self.states += 1
        d = row.setdefault(j, {})
        if c < d.get(st, INF):
            d[st] = c

    def close(self, row: Row) -> None:
        """Insertions of the output's cells along the row."""
        b, n, k, spec_ins = self.b, len(self.b), self.k, self.spec_ins
        for j0 in sorted(row):
            for st, c0 in list(row[j0].items()):
                j, c = j0, c0
                while j < n:
                    c += 0 if b[j].free else (INF if b[j].kind in EXACT or (b[j].glue and not (b[j].kind == "y" and b[j].between and not b[j].touch and spec_ins)) else 1)
                    if c > k:
                        break
                    j += 1
                    self.states += 1
                    d = row.setdefault(j, {})
                    if d.get(st, INF) <= c:
                        break
                    d[st] = c


def _search(a: list[Cell], b: list[Cell], k: int, *, whole: bool, osa: bool, rules: frozenset[str]) -> list[tuple[int, int, int]]:
    """(start, end, cost) of each window of `b` (cell offsets) within `k` of `a`: starting at a cell a
    window may start before, ending after one it may end after; `whole` takes `b` entire. One row per cell of
    `a`, kept sparse: for each offset of `b`, the starts whose cost is at most `k`."""
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    spec_ins = spec and "space_charged" in rules  # 02:55 (b): a letter inserted after the first of a unit's letters glues to that letter, not to the Number
    dp = _Rows(b, k, spec_ins)
    relax, close = dp.relax, dp.close
    row: Row = {}
    if whole:
        row[0] = {0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    raw: list[Row] = [{j: dict(d) for j, d in row.items()}]  # each row before the page's insertions along it: a deleted word follows a match
    close(row)
    prev2: Row = {}

    pending: dict[int, Row] = {}
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = _gone(spec, g)
        new: Row = {}
        due = pending.pop(i, {})
        if i < m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        if g.bundle != (0, 0):
            before, after = g.bundle
            blank = 1 if "space_charged" in rules else 0  # W4 under SP (03:45): the gold blank deleted with its word costs its one
            if before and (cost := blank + sum(_gone(spec, a[x]) for x in range(i - 1 - before, i - 1))) < INF:
                for j, d in raw[i - 1 - before].items():  # the word before the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(new, j, c + cost, st)
            if after and (cost := blank + sum(_gone(spec, a[x]) for x in range(i, i + after))) < INF:
                for j, d in raw[i - 1].items():  # the word after the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(pending.setdefault(i + after, {}), j, c + cost, st)
        for j, d in row.items():
            for st, c in d.items():
                if c + dg <= k:
                    relax(new, j, c + dg, st)
                if j < n and (cs := c + _sub(g, b[j], rules)) <= k:
                    relax(new, j + 1, cs, st)
        if osa and i >= 2 and g.kind == "c" and a[i - 2].kind == "c" and g.sym != a[i - 2].sym:
            for j, d in prev2.items():
                if (
                    j + 1 < n
                    and b[j].kind == "c"
                    and b[j + 1].kind == "c"
                    and b[j].sym == g.sym
                    and b[j + 1].sym == a[i - 2].sym
                ):
                    for st, c in d.items():
                        if c + 1 <= k:
                            relax(new, j + 2, c + 1, st)
        raw.append({j: dict(d) for j, d in new.items()})
        close(new)
        if i == m:  # the gold ends with a deleted word: no letter of the page may be inserted after it (that is a merge, not a deletion)
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        prev2, row = row, new
        if not row and not pending:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


def _windows_read(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`: the raw candidates. Identified by
    the content tokens they cover, the cheapest per identity. With `gold_glued_units` the gold is also read
    with the space between a number and its unit, `%` or currency sign taken out (`10 kg` as `10kg`)."""
    rules = rules_now() if rules is None else frozenset(rules)
    found = _windows(gold, out, point, k, whole, rules)
    if "gold_glued_units" in rules and point in (CASED, WORDS):
        glued = _glued_units(gold)
        if glued is not None:
            more = _windows(glued, out, point, k, whole, rules)
            if whole:
                found = found or more
            else:
                have = {(w.first, w.last, w.lo) for w in found}
                found = sorted(
                    found + [w for w in more if (w.first, w.last, w.lo) not in have],
                    key=lambda w: (w.first, -w.last),
                )
    return found


class _Reading(list):
    """The tokens of an output read with its dollar spans paired as math, carrying the literal reading too (spec v1.5m
    M1: math pairing on an output is add-only, every `$` stays a literal character beside the paired reading)."""

    literal: list | None = None
    folded: list | None = None
    text: str = ""  # the document text the tokens' offsets point into (grid2/03:10: the cut readings re-read it)
    cuts: list | None = None  # the cut parts of its Codes, read once (`_cut_parts`)


def windows(
    gold: list[Token],
    out: list[Token],
    point: str,
    k: int = 0,
    *,
    whole: bool = False,
    rules: Iterable[str] | None = None,
) -> list[Window]:
    """Every window of `out` within `k` edits of `gold`, read at `point`; for an output with paired math also the
    windows of its literal reading, placed on the paired tokens by their offsets (add-only, v1.5m M1)."""
    found = _windows_read(gold, out, point, k, whole=whole, rules=rules)
    if not whole:
        found = _with_cuts(found, gold, out, point, k, rules)
    literal = _literal_for(out, gold)
    gold_literal = getattr(gold, "literal", None)
    if literal is None and gold_literal is None:
        return found
    literal = out if literal is None else literal
    more = _windows_read(gold if gold_literal is None else gold_literal, literal, point, k, whole=whole, rules=rules)
    if whole:
        return found or more
    if literal is out:
        return sorted(found + [w for w in more if (w.first, w.last) not in {(f.first, f.last) for f in found}], key=lambda w: (w.first, -w.last))
    starts = [t.start for t in out]

    def place(off: int) -> int:
        return max(bisect.bisect_right(starts, off) - 1, 0)

    have = {(w.first, w.last) for w in found}
    mapped = []
    for w in more:
        a, b = place(literal[w.first].start), place(literal[w.last].end - 1)
        if (a, b) not in have:
            have.add((a, b))
            mapped.append(Window(a, b, w.cost, w.lo, w.hi))
    return sorted(found + mapped, key=lambda w: (w.first, -w.last))


_CUT_RUN = 48  # a Code longer than this (in characters) has no cut reading


def _cut_parts(out: list[Token]) -> list[tuple[int, list[Token]]]:
    """The cut readings of an output's Codes (spec 03:10, window edges): in a run of touching words, symbols and
    quantities, an edge may fall at a letter|non-letter boundary (never inside a digit run), and what stands
    between two edges is read by its own roles: `-5` in `x-5` is a Sign and a Number, `¾` in `a¾` is a fraction.
    A part that starts at a letter or a digit is not a cut reading (a digit glued to a letter stays glued, Q38).
    Each is (offset of the part in the text, its tokens); only those that read otherwise than the page's tokens."""
    cached = getattr(out, "cuts", None)
    if cached is not None:
        return cached
    parts: list[tuple[int, list[Token]]] = []
    text = getattr(out, "text", "")
    if text:
        rules = reader_rules()
        n, i = len(out), 0
        while i < n:
            if out[i].cls not in (WORD, QTY, SYM):
                i += 1
                continue
            j = i
            while j + 1 < n and out[j].end == out[j + 1].start and out[j + 1].cls in (WORD, QTY, SYM):
                j += 1
            a, b = out[i].start, out[j].end
            if j > i and 0 < b - a <= _CUT_RUN and b <= len(text):
                cuts = [p for p in range(a + 1, b) if text[p - 1].isalpha() != text[p].isalpha()]
                for c1 in cuts:
                    if text[c1].isalpha() or text[c1].isdecimal() or text[c1] in ".,":
                        continue  # a dot or comma after a letter opens no number (R3)
                    for c2 in [c for c in cuts if c > c1] + [b]:
                        part = text[c1:c2]
                        alt = reader.tokenize(part, rules=rules)
                        if sum(len(t.text) for t in alt) != len(part):
                            continue
                        here = [t for t in out if c1 <= t.start and t.end <= c2 and t.cls in (WORD, QTY, SYM)]
                        if any(t.cls == QTY and (t.canon[:1] in "-\u2212+" or "^" in t.canon) for t in here):
                            continue  # the page already reads a sign or an exponent here: a cut that drops its context (`W·K-1`) would lose it
                        if here and here[0].start == c1 and here[-1].end == c2 and [t.canon for t in here if t.cls == QTY] == [t.canon for t in alt if t.cls == QTY]:
                            continue  # the page reads its quantities so already (`K-1`: the exponent's sign is the page's)
                        parts.append((c1, alt))
            i = j + 1
    try:
        out.cuts = parts
    except AttributeError:
        pass
    return parts


def _with_cuts(found: list[Window], gold: list[Token], out: list[Token], point: str, k: int, rules: frozenset[str] | None) -> list[Window]:
    """`found` and the windows of the cut readings of `out`, placed on the page's tokens by their offsets."""
    rules_ = rules_now() if rules is None else frozenset(rules)
    if "window_edges" not in rules_ or "quantity_spec" not in rules_ or not any(t.cls == QTY for t in gold) or not getattr(out, "text", ""):
        return found
    starts = [t.start for t in out]
    have = {(w.first, w.last) for w in found}
    more: list[Window] = []
    for c1, alt in _cut_parts(out):
        for w in _windows_read(gold, alt, point, k, rules=rules_):
            first = max(bisect.bisect_right(starts, c1 + alt[w.first].start) - 1, 0)
            last = max(bisect.bisect_right(starts, c1 + alt[w.last].end - 1) - 1, 0)
            if (first, last) not in have:
                have.add((first, last))
                more.append(Window(first, last, w.cost, w.lo, w.hi))
    return sorted(found + more, key=lambda w: (w.first, -w.last)) if more else found


def with_literal(tokens: list[Token], literal: list[Token], folded: list[Token] | None = None) -> list[Token]:
    reading = _Reading(tokens)
    reading.literal = literal
    reading.folded = folded
    return reading


def _literal_for(out: list[Token], gold: list[Token] | None) -> list[Token] | None:
    """The literal reading of an output with paired math that a gold is read against: a gold that holds a math span is
    read as the text view reads it (`fold`, v1.5n-R amendment 2), so the output's literal reading is read so too;
    any other gold meets the literal `$` (a plain `105` is not `$10^5$`)."""
    if gold is not None and any(t.math for t in gold):
        return getattr(out, "folded", None)
    return getattr(out, "literal", None)


def literal_slice(out: list[Token], first: int, stop: int, gold: list[Token] | None = None) -> list[Token] | None:
    """The tokens of `out[first:stop]` in the literal reading of an output with paired math (None when it has none),
    placed by offsets: the literal tokens that start inside the span of the slice."""
    literal = _literal_for(out, gold)
    if literal is None or first >= stop or first >= len(out):
        return None
    lo, hi = out[first].start, out[min(stop, len(out)) - 1].end
    return [t for t in literal if lo <= t.start < hi]


def _glued_units(gold: list[Token]) -> list[Token] | None:
    """The gold with the one space dropped between a quantity and a unit word, `%` or a currency sign (and
    between a currency sign and its number), or None when it has none."""
    parts, changed = [], False
    for i, t in enumerate(gold):
        if t.cls == SPACE and 0 < i < len(gold) - 1 and len(t.text) == 1 and t.text.isspace():
            a, b = gold[i - 1], gold[i + 1]
            if (a.cls == QTY and _unit_like(b) and not ('quantity_spec' in rules_now() and (_merge_role(gold, i) or _role_change(gold, i)))) or (_currency(a) and b.cls == QTY):
                changed = True
                continue
        parts.append(t.text if t.cls != BREAK else "\n")
    return tokens_of_gold("".join(parts)) if changed else None


def _currency(t: Token) -> bool:
    if t.cls == WORD and t.text in quantity.ISO4217 and t.text.isupper():
        return True  # spec W3m: an ISO code between two numbers takes the route of a currency symbol
    return t.cls == SYM and len(t.text) == 1 and unicodedata.category(t.text) == "Sc"


def _unit_like(t: Token) -> bool:
    return (t.cls == WORD and (t.text in reader.QTY_SUFFIX or t.text in reader._CJK_MAGNITUDES_SPACED)) or (t.cls == SYM and t.text in ("%", "‰"))


def _collect_windows(a: list[Cell], b: list[Cell], out: list[Token], k: int, whole: bool, rules: frozenset[str]) -> dict[tuple, Window]:
    """The cheapest window of each identity (the content tokens it covers; inside a word, also where its first and last letters sit), searched
    in each cell group of `b` alone."""
    found: dict[tuple[int, int], Window] = {}
    osa = "osa" in rules
    bounds = [0]
    for x in range(1, len(b)):
        if b[x].group != b[x - 1].group:
            bounds.append(x)
    bounds.append(len(b))
    for lo, hi in zip(bounds, bounds[1:], strict=False):
        for s, e, cost in _search(a, b[lo:hi], k, whole=whole, osa=osa, rules=rules):
            toks = [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls in CONTENT]
            toks = toks or [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK]
            if not toks:
                continue
            w = Window(toks[0], toks[-1], cost, lo + s, lo + e)
            # a window that starts or ends inside a word (glued words) is told apart by where it sits
            inside = (lo + s > 0 and b[lo + s - 1].tok == b[lo + s].tok) or (
                lo + e < len(b) and b[lo + e - 1].tok == b[lo + e].tok
            )
            if inside:  # where its first and last letters sit, whatever spaces the window also holds
                body = [x for x in range(lo + s, lo + e) if b[x].kind not in ("s", "b")]
                if not body:
                    continue  # a window of blanks alone inside one token holds no content
                key = (w.first, w.last, body[0], body[-1])
            else:
                key = (w.first, w.last)
            old = found.get(key)
            if old is None or w.cost < old.cost:
                found[key] = w
    return found


def _windows(
    gold: list[Token], out: list[Token], point: str, k: int, whole: bool, rules: frozenset[str]
) -> list[Window]:
    if point == CASED and k:
        raise ValueError(
            "a Cased claim keeps its budget at 0 (case-protected edits with a budget are defeated by "
            "deleting then inserting)"
        )
    # a gold that is nothing but footnote marks keeps them, and so does the output it is read against
    keep = not any(t.cls in CONTENT for t in gold) and any(t.cls == MARK for t in gold)
    a = cells(gold, point, gold=True, rules=rules, keep_marks=keep)
    b = cells(out, point, gold=False, rules=rules, keep_marks=keep)
    if whole:
        # the whole supplied unit: one cell group (a unit across table cells is refused), and an empty gold
        # equals an empty unit (free spaces and breaks aside)
        if len({c.group for c in b if out[c.tok].cls in CONTENT}) > 1:
            return []
        found = [Window(-1, -1, c, 0, len(b)) for _, _, c in _search(a, b, k, whole=True, osa="osa" in rules, rules=rules)]
        if found and "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]:
            # the Mark law holds for the whole unit as for a window (a gold's `[1]` is not a printed `1`)
            ends = [x for x, t in enumerate(out) if t.cls in CONTENT or t.cls == MARK]
            if ends and not _marks_agree(gold, out, Window(ends[0], ends[-1], 0, 0, len(b)), k, point):
                return []
        return found
    if not any(c.kind != "s" and c.kind != "b" for c in a):
        return []
    found = _collect_windows(a, b, out, k, whole, rules)
    wins = sorted(found.values(), key=lambda w: (w.first, -w.last))
    if "marks_compared" in rules and not keep and RANK[point] >= RANK[CASED]:
        wins = [w for w in wins if _marks_agree(gold, out, w, k, point)]
    return wins


def _line_seam(out: list[Token], y: int) -> bool:
    """A `<br>` between two tokens of one block (a block break is no line seam)."""
    return out[y].cls == BREAK and 0 < y < len(out) - 1 and out[y - 1].block == out[y + 1].block


def _marks_agree(gold: list[Token], out: list[Token], w: Window, k: int = 0, point: str = CASED) -> bool:
    """A bracket mark (`[12]`) that both the gold and the window carry is compared: when the gold has any, the
    window holds none the gold lacks. A mark only the window carries is free when the gold has none, and a
    gold's mark the window lacks is free (marks are deleted from Cased on)."""
    have = {_mark_text(t) for t in gold if t.cls == MARK and t.text.startswith("[")}
    if not have:
        return True
    lo, hi = w.first, w.last
    sp = "space_charged" in rules_now()  # 1117 11:23: a <br> inside one block, before a mark, is a line's seam: the mark is still just after the content (a block break is not)
    while lo > 0 and (out[lo - 1].cls in (MARK, SPACE) or (sp and _line_seam(out, lo - 1))):  # a mark just before or after the window's content
        lo -= 1
    while hi + 1 < len(out) and (out[hi + 1].cls in (MARK, SPACE) or (sp and _line_seam(out, hi + 1))):
        hi += 1
    brackets = [out[x] for x in range(lo, hi + 1) if out[x].cls == MARK and out[x].text.startswith("[")]
    marks = [_mark_text(t) for t in brackets]
    if "gold_marks_kept" in rules_now():
        # a mark of the gold is part of its text: the window carries each one (`x[2] and y` is not `x and y`)
        need = [_mark_text(t) for t in gold if t.cls == MARK and t.text.startswith("[")]
        if "quantity_spec" in rules_now():
            # spec v1.5m-B/C (the Mark law): strip the marks from gold and window; the gold's marks pair, in order, with window marks
            # of the same text (the others are free), and ONE minimum-cost alignment of the stripped gold against the stripped
            # window must put each gold mark's gap among the window gaps its paired mark sits in. Only minimum-cost
            # alignments count, so no budget pays for moving a mark.
            return _marks_fit(gold, out, lo, hi, k, point, need)
        elif collections.Counter(need) - collections.Counter(marks):
            return False
    return all(m in have for m in marks)


def _insertion_costs(out: list[Token], w: list[Cell]) -> list[int]:
    """What each cell of the window costs to insert: a letter costs 1, and the word it ends also costs the space that
    separates it (spec 2 R2-2: an output space insertion costs 1), unless a Mark sits beside that space."""
    costs = []
    for x, c in enumerate(w):
        cost = 0 if c.free else 1
        if cost and (x + 1 == len(w) or w[x + 1].tok != c.tok):  # the last cell of its word
            beside = any(out[y].cls == MARK for y in range(max(c.tok - 2, 0), min(c.tok + 3, len(out))) if y != c.tok)
            cost += 0 if beside else 1
        costs.append(cost)
    return costs


class _Fit:
    """What `_marks_fit` reads of one (gold, page, point): the stripped cells, the Mark rows of the gold, and per cell group of
    the page the stripped cells, their insertion costs and their Marks. Built once and shared by every window of the claim."""

    def __init__(self, gold: list[Token], out: list[Token], point: str) -> None:
        self.rules = rules_now()  # read once: the cost table runs per cell pair
        self.gold, self.out = gold, out  # held so that the ids of their tokens stay unique while this is cached
        self.g = cells(gold, point, gold=True)  # spaces and breaks are cells: the law prices them one by one (v1.5n-S)
        g_tok = [c.tok for c in self.g]
        letters = [x for x, c in enumerate(self.g) if not c.sym.isspace()]
        # a gold Mark sits between its nearest non-space neighbours L and R (v1.5m-C: both aligned, never deleted); the Marks
        # between the same two neighbours form one span whose texts pair, in order, with Marks in the run between their images
        self.spans: list[list[str]] = []
        key_of: dict[tuple[int, int | None], int] = {}
        self.opens: dict[int, int] = {}  # gold cell L -> span that starts after it
        self.closes: dict[int, int] = {}  # gold cell R -> span that ends at it
        self.edge_left = self.edge_right = None
        for x, t in enumerate(gold):
            if t.cls == MARK and t.text.startswith("["):
                p = bisect.bisect_left(g_tok, x)
                left = bisect.bisect_left(letters, p) - 1
                lc = letters[left] if left >= 0 else -1
                rc = letters[left + 1] if left + 1 < len(letters) else None
                sid = key_of.get((lc, rc))
                if sid is None:
                    sid = key_of[(lc, rc)] = len(self.spans)
                    self.spans.append([])
                    if lc >= 0:
                        self.opens[lc] = sid
                    else:
                        self.edge_left = sid
                    if rc is not None:
                        self.closes[rc] = sid
                    else:
                        self.edge_right = sid
                self.spans[sid].append(_mark_text(t))
        self.anchors = set(self.opens) | set(self.closes)  # the gold cells no alignment may delete
        self.dg = [0 if c.free else 1 for c in self.g]
        # the red team law (1128): a wholly deleted gold word pays exactly one blank; a free blank is free only when no gold word is deleted next to it.
        # A per-word state machine over the gold cells (state = (pd, cur, credit, prevdel), see `_word_states`), tabulated as
        # `dtab[i][state] = (cost, next state)` for a deleted gold cell and `atab[i][state]` for an aligned one.
        self.nstates, self.dtab, self.atab = _word_tables(self.g, self.dg) if "space_charged" in rules_now() else (1, [{0: (d, 0)} for d in self.dg], [{0: 0} for _ in self.g])
        self.all_w = cells(out, point, gold=False)
        self.groups: dict[int | None, tuple] = {}
        self.sub: dict[tuple[int, int], int] = {}
        self.results: dict[tuple, bool] = {}

    def group(self, key: int | None) -> tuple:
        got = self.groups.get(key)
        if got is None:
            out = self.out
            wc = self.all_w if key is None else [c for c in self.all_w if c.group == key]
            if wc:
                ins = [0 if c.free else 1 for c in wc]  # an output space is free beside a Mark (a cell flag), every other cell costs 1
                glo, ghi = wc[0].tok, wc[-1].tok
                while glo > 0 and out[glo - 1].cls in (MARK, SPACE):
                    glo -= 1
                while ghi + 1 < len(out) and out[ghi + 1].cls in (MARK, SPACE):
                    ghi += 1
                toks = [c.tok for c in wc]
                o_marks = []
                for x in range(glo, ghi + 1):
                    if out[x].cls == MARK and out[x].text.startswith("["):
                        q = bisect.bisect_left(toks, x)
                        o_marks.append((_mark_text(out[x]), q, x))
            else:
                ins, o_marks, toks = [], [], []
            got = self.groups[key] = (wc, ins, o_marks, toks)
        return got

    def cost(self, i: int, j: int, wc: list[Cell], key: int | None) -> int:
        k = (i, j) if key is None else (i, j, key)
        v = self.sub.get(k)  # type: ignore[call-overload]
        if v is None:
            g, o = self.g[i], wc[j]  # type: ignore[index]
            # a space is never substituted by a letter (v1.5n-S1), whatever the word search allows
            v = self.sub[k] = INF if g.sym.isspace() != o.sym.isspace() else _sub(g, o, self.rules)
        return v


_FITS: dict[tuple, _Fit] = {}


def _fit_for(gold: list[Token], out: list[Token], point: str) -> _Fit:
    key = (tuple(map(id, gold)), tuple(map(id, out)), point, rules_now())
    fit = _FITS.get(key)
    if fit is None:
        if len(_FITS) >= 8:
            _FITS.pop(next(iter(_FITS)))
        fit = _FITS[key] = _Fit(gold, out, point)
    return fit


def _marks_fit(gold: list[Token], out: list[Token], lo: int, hi: int, k: int, point: str, need: list[str]) -> bool:
    """Spec v1.5m-B/C, exactly: some window `W` of the page (the supplied one `lo..hi` or any window that holds it, within
    `k` edits of the gold) and a minimum-cost alignment of the stripped gold against the stripped `W` keep every gold
    Mark. A gold Mark at gap `p` of the gold (rows `0..n`) is kept when the alignment's horizontal run on row `p` (the
    page cells inserted between the cell before the gap and the cell after it, both aligned, never deleted) holds the
    gap of an output Mark of the same text; marks of one row take distinct output marks in order. The runs of two rows
    are disjoint and ordered, so rows pair independently: a lattice search over (row, column, run start), polynomial,
    with no cap on candidates. Only alignments of cost at most `k` (and the supplied window's own) are ever looked at,
    so the tables hold just the cells that cheap: the answer is the full table's, in time that follows the cost."""
    fit = _fit_for(gold, out, point)
    all_w = fit.all_w
    first_tok = bisect.bisect_left([c.tok for c in all_w], lo)
    last_tok = bisect.bisect_right([c.tok for c in all_w], hi)
    inner = list(range(first_tok, last_tok)) if first_tok < last_tok else []
    if inner:
        # the cells of the window's own content: a space before its first letter may sit in the cell before (a Mark and
        # a space after a cell break), and a window across cells is refused later, so it is judged by its first cell
        lead = next((n for n, x in enumerate(inner) if not all_w[x].sym.isspace()), 0)
        inner = inner[lead:]  # only the spaces BEFORE its first letter: the others are inside the window
        gkey: int | None = all_w[inner[0]].group
        inner = [x for x in inner if all_w[x].group == gkey]  # (a window across cells is refused later)
        wc, ins, o_marks, _ = fit.group(gkey)
        first = wc.index(all_w[inner[0]])
        end = first + len(inner)
    else:
        gkey = None
        wc, ins, o_marks, toks = fit.group(None)
        first = end = bisect.bisect_left(toks, lo)
    memo_key = (gkey, first, end, k)
    got = fit.results.get(memo_key)
    if got is None:
        got = fit.results[memo_key] = bool(wc) and _fit_search(fit, gkey, wc, ins, o_marks, first, end, k)
    return got


def _enc(pd: int | None, cur: bool, credit: bool, prevdel: bool) -> int:
    return (2 if pd is None else pd) + 3 * (cur + 2 * (credit + 2 * prevdel))


def _dec(fl: int) -> tuple[int | None, bool, bool, bool]:
    pd, rest = fl % 3, fl // 3
    return (None if pd == 2 else pd), bool(rest & 1), bool(rest >> 1 & 1), bool(rest >> 2 & 1)


_WORD_INIT = _enc(None, True, False, False)


def _word_tables(g: list[Cell], dg: list[int]) -> tuple[int, list[dict[int, tuple[int, int]]], list[dict[int, int]]]:
    """The red team law's deletion price (1128) as a state machine over the gold cells, in the order of the gold.
    State: `pd`, the charge (0/1) of a deleted blank right before the current word (None: none); `cur`, the current word is all deleted so far;
    `credit`, the previous word was wholly deleted with no blank yet (the next deleted blank is its paid blank, now free); `prevdel`, the previous
    word was wholly deleted (a blank deleted next to it costs 1 even when it is free).
    A wholly deleted word pays exactly one blank. -> (number of states, `dtab[i][state] = (cost, next state)` for deleting cell i, `atab[i][state]`
    for aligning it)."""
    n = len(g)
    sp = [c.sym.isspace() for c in g]
    states = range(24)
    dtab: list[dict[int, tuple[int, int]]] = []
    atab: list[dict[int, int]] = []
    for i in range(n):
        wstart = not sp[i] and (i == 0 or sp[i - 1])
        wend = not sp[i] and (i == n - 1 or sp[i + 1])
        d: dict[int, tuple[int, int]] = {}
        a: dict[int, int] = {}
        for fl in states:
            pd, cur, credit, prevdel = _dec(fl)
            if sp[i]:
                c = 0 if credit else (1 if prevdel else dg[i])
                d[fl] = (c, _enc(None if credit else c, True, False, False))
                a[fl] = _WORD_INIT
            else:
                cu = True if wstart else cur
                if wend:
                    if cu:
                        d[fl] = (dg[i] + ((1 - pd) if pd is not None else 1), _enc(None, True, pd is None, True))
                    else:
                        d[fl] = (dg[i], _WORD_INIT)
                    a[fl] = _WORD_INIT
                else:
                    d[fl] = (dg[i], _enc(pd, cu, False, False))
                    a[fl] = _enc(pd, False, False, False)
        dtab.append(d)
        atab.append(a)
    return 24, dtab, atab


def _fit_search(fit: _Fit, gkey, wc, ins, o_marks, first: int, end: int, k: int) -> bool:
    n, m = len(fit.g), len(wc)
    out, toks = fit.out, fit.group(gkey)[3]
    sub = lambda i, j: fit.cost(i, j, wc, gkey)  # noqa: E731

    memo: dict[tuple[int, int, int, int, int], bool] = {}
    sp_edges = "space_charged" in rules_now()  # the only spaces that carry an edge flag are the ones beside a Mark
    # 1128: a Mark belongs to a window of the law only when the window holds the space before it (after it), where a window can hold it
    open_sp = {c.tok for c in wc if sp_edges and c.kind == "s" and c.start}
    close_sp = {c.tok for c in wc if sp_edges and c.kind == "s" and c.end}

    def bare(lo_: int, hi_: int, edge_sp: set[int]) -> bool:
        return all(out[y].cls == MARK or (out[y].cls == SPACE and y not in edge_sp) or (sp_edges and _line_seam(out, y)) for y in range(lo_, hi_))

    def run_ok(p: int, s: int, e: int, c0: int, c1: int) -> bool:
        key = (p, s, e, c0, c1)
        if key not in memo:
            texts = fit.spans[p]
            at = 0
            for text, q, x in o_marks:
                # a Mark beside the window belongs to it when only spaces and Marks stand between it and the window's
                # first (last) cell
                inside = (
                    c0 < q < c1
                    or (q <= c0 < m and bare(x + 1, toks[c0], open_sp))
                    or (1 <= c1 <= q and bare(toks[c1 - 1] + 1, x, close_sp))
                )
                if inside and s <= min(max(q, c0), c1) <= e and at < len(texts) and text == texts[at]:
                    at += 1
            memo[key] = at == len(texts)
        return memo[key]

    while first < end and wc[first].sym.isspace():  # the supplied window is read from its first to its last letter
        first += 1
    while end > first and wc[end - 1].sym.isspace():
        end -= 1

    def starts() -> list[int]:  # windows that start at `first` or earlier, spending at most n + k non-free cells
        out_c, c0, spent = [first], first, 0
        while c0 > 0 and spent <= n + k:
            c0 -= 1
            spent += 1 if ins[c0] else 0
            if wc[c0].start and (not wc[c0].sym.isspace() or (sp_edges and wc[c0].kind == "s")):  # a window starts at a letter that lets it (never inside a word)
                out_c.append(c0)
        return out_c

    def ends() -> list[int]:
        out_c, c1, spent = [end], end, 0
        while c1 < m and spent <= n + k:
            spent += 1 if ins[c1] else 0
            c1 += 1
            if wc[c1 - 1].end and (not wc[c1 - 1].sym.isspace() or (sp_edges and wc[c1 - 1].kind == "s")):  # and ends after a letter that lets it
                out_c.append(c1)
        return out_c

    cand_ends = ends()
    top = max(cand_ends)
    ends_set = set(cand_ends)
    for c0 in starts():
        f = _forward(n, c0, top, k, ins, sub, fit)  # the law's cost is the window's own: at most `k`, for every window
        last: dict[int, int] = {}
        for (j, fl), v in f[n].items():
            if v < last.get(j, INF):
                last[j] = v
        for c1 in sorted(last):
            if c1 in ends_set and _fit_path(fit, n, c0, c1, f, last[c1], ins, sub, run_ok):
                return True
    return False


def _forward(n: int, c0: int, top: int, bound: int, ins, sub, fit) -> list[dict[tuple[int, int], int]]:
    """Row `i` of the alignment table from (0, c0): (column, state of the gold's deletions up to cell i-1, see `_word_tables`) -> cost, for the cells
    that cost at most `bound`. A deleted gold word pays its blank when its last cell is deleted."""
    dtab, atab, ns = fit.dtab, fit.atab, fit.nstates

    def close(row: dict[tuple[int, int], int]) -> None:
        for j in range(c0, top):
            for fl in range(ns):
                v = row.get((j, fl))
                if v is not None and v + ins[j] <= bound and v + ins[j] < row.get((j + 1, fl), bound + 1):
                    row[(j + 1, fl)] = v + ins[j]

    row: dict[tuple[int, int], int] = {(c0, _WORD_INIT if ns > 1 else 0): 0}
    close(row)
    f = [row]
    for i in range(1, n + 1):
        cand: dict[tuple[int, int], int] = {}
        for (j, fl), c in row.items():
            d, nf = dtab[i - 1][fl]
            v = c + d
            if v <= bound and v < cand.get((j, nf), bound + 1):
                cand[(j, nf)] = v
            if j < top:
                v = c + sub(i - 1, j)
                nf = atab[i - 1][fl]
                if v <= bound and v < cand.get((j + 1, nf), bound + 1):
                    cand[(j + 1, nf)] = v
        row = cand
        close(row)
        f.append(row)
    return f


def _fit_path(fit, n, c0, c1, f, best, ins, sub, run_ok) -> bool:
    """Whether a minimum-cost path from (0, c0) to (n, c1) keeps the Mark spans of `fit` (see `_marks_fit`)."""
    inf = best + 1
    dtab, atab, ns = fit.dtab, fit.atab, fit.nstates
    b: list[dict[tuple[int, int], int]] = [{} for _ in range(n + 1)]
    for fl in range(ns):
        b[n][(c1, fl)] = 0
        for j in range(c1 - 1, c0 - 1, -1):
            nxt = b[n].get((j + 1, fl))
            if nxt is not None:
                b[n][(j, fl)] = nxt + ins[j]
    for i in range(n - 1, -1, -1):
        bi, bn = b[i], b[i + 1]
        for fl in range(ns):
            d, nfd = dtab[i][fl]
            nfa = atab[i][fl]
            for j in range(c1, c0 - 1, -1):
                v = inf
                if (j, nfd) in bn:
                    v = bn[(j, nfd)] + d
                if j < c1:
                    if (j + 1, fl) in bi:
                        v = min(v, bi[(j + 1, fl)] + ins[j])
                    if (j + 1, nfa) in bn:
                        v = min(v, bn[(j + 1, nfa)] + sub(i, j))
                if v < inf:
                    bi[(j, fl)] = v
    opens, closes, anchors = fit.opens, fit.closes, fit.anchors
    seen: set[tuple[int, int, int, int]] = set()
    stack = [(0, c0, _WORD_INIT if ns > 1 else 0, c0 if fit.edge_left is not None else -1)]  # s: where the open span's run starts (-1: none open)
    while stack:
        i, j, fl, s = stack.pop()
        if (i, j, fl, s) in seen:
            continue
        seen.add((i, j, fl, s))
        if i == n and j == c1:
            if s >= 0 and not run_ok(fit.edge_right, s, j, c0, c1):
                continue
            return True
        fij = f[i].get((j, fl))
        if fij is None:
            continue
        if j < c1 and (j + 1, fl) in b[i] and fij + ins[j] + b[i][(j + 1, fl)] == best:  # a page cell inserted: the run goes on
            stack.append((i, j + 1, fl, s))
        if i < n and j < c1 and (j + 1, atab[i][fl]) in b[i + 1] and fij + sub(i, j) + b[i + 1][(j + 1, atab[i][fl])] == best:  # aligned
            if i in closes and not run_ok(closes[i], s, j, c0, c1):  # the span ends at this cell: its run is s..j
                pass
            else:
                stack.append((i + 1, j + 1, atab[i][fl], j + 1 if i in opens else (-1 if i in closes else s)))
        if i < n and i not in anchors and (j, dtab[i][fl][1]) in b[i + 1] and fij + dtab[i][fl][0] + b[i + 1][(j, dtab[i][fl][1])] == best:  # a gold cell deleted
            stack.append((i + 1, j, dtab[i][fl][1], s))
    return False


def _mark_text(t: Token) -> str:
    return "".join(t.text.split())


def match(
    gold: list[Token], out: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """Whether some window of `out` is within `k` edits of `gold` at `point`."""
    return bool(windows(gold, out, point, k, rules=rules))


def equal(
    gold: list[Token], other: list[Token], point: str, k: int = 0, *, rules: Iterable[str] | None = None
) -> bool:
    """The whole-mode relation: `other` as a whole is within `k` edits of `gold` at `point`."""
    return bool(windows(gold, other, point, k, whole=True, rules=rules))


def blame(gold: list[Token], out: list[Token], point: str, k: int = 0) -> list[str]:
    """The rules whose switching off alone makes a failed match pass: the rules that decided the verdict."""
    on = rules_now()
    return [r for r in sorted(on) if match(gold, out, point, k, rules=on - {r})]


@functools.lru_cache(maxsize=256)
def _read_output(html: str, rules: frozenset[str]) -> tuple[Token, ...]:
    if "quantity_spec" in rules:
        html = html.replace("\u200b", "")  # grid1 L7: a zero-width space is invisible: no token, no break
    doc = reader.read(html, rules=rules)
    out = _Out(doc.tokens)
    out.text = doc.text
    return out


class _Out(tuple):
    """The tokens of an output read, with the document text they point into."""

    text: str = ""


@functools.lru_cache(maxsize=1024)
def _read_gold(text: str, rules: frozenset[str]) -> tuple[Token, ...]:
    if "quantity_spec" in rules:
        text = text.replace("\u200b", "")  # grid1 L7: a zero-width space is invisible: no token, no break
    return tuple(reader.tokenize(text, rules=rules))


def reader_rules() -> frozenset[str]:
    return switches.enabled(reader.RULES)


def _literal_fold(tokens: list[Token], read) -> list[Token]:
    """The reading with every math span read as the text view reads it (`fold` of its source); its tokens inside a span
    carry `math` (their letters are exact). They are placed on the paired reading's offsets: a span's tokens inside the
    paired `Math` token, what follows it shifted by what the fold took out of the span."""
    spans = [(t.start, t.end) for t in tokens if t.cls == MATH]
    runs: list[list[int]] = []  # the literal tokens of each span (consecutive, math)
    for n, t in enumerate(read):
        if t.math:
            if runs and runs[-1][-1] == n - 1:
                runs[-1].append(n)
            else:
                runs.append([n])
    if len(runs) != len(spans):
        return list(read)
    out = list(read)
    shift = 0
    inside: dict[int, int] = {}
    for i, r in enumerate(runs):
        for n in r:
            inside[n] = i
    for n, t in enumerate(read):
        if n in inside:
            r, (lo, hi) = runs[inside[n]], spans[inside[n]]
            base = lo - read[r[0]].start
            out[n] = dataclasses.replace(t, start=t.start + base, end=hi if n == r[-1] else t.end + base)
            if n == r[-1]:
                shift = hi - t.end
        else:
            out[n] = dataclasses.replace(t, start=t.start + shift, end=t.end + shift)
    return out


def _literal(tokens: list[Token], read) -> list[Token]:
    """The reading with every `$` literal; its tokens inside a paired span carry `math` (their letters are exact)."""
    spans = [(t.start, t.end) for t in tokens if t.cls == MATH]
    return [dataclasses.replace(t, math=True) if any(a <= t.start < b for a, b in spans) else t for t in read]


def tokens_of_output(html: str, in_cell: bool = False) -> list[Token]:
    rules = reader_rules() | ({"in_cell"} if in_cell else frozenset())
    read = _read_output(html, rules)
    tokens = _Reading(read)
    tokens.text = read.text
    if "quantity_spec" in rules and "math_spans" in rules and any(t.cls == MATH for t in tokens):
        tokens.literal = _literal(tokens, _read_output(html, rules - {"math_spans"}))
        tokens.folded = _literal_fold(tokens, _read_output(html, (rules - {"math_spans"}) | {"math_fold"}))
    return tokens


def claim_cost(text: str) -> int | None:
    """What deleting the whole of a gold claim costs in the chain's edit units (a free blank costs nothing); None when
    a cell no edit touches (a quantity, a digit of a word, a glued or protected cell) keeps it from ever being deleted."""
    return _claim_cost(text, switches.enabled(tuple(switches.SWITCHES)))  # the loader asks it of every gold, more than once


@functools.lru_cache(maxsize=512)
def _claim_cost(text: str, state: frozenset[str]) -> int | None:  # `state`, every switch in force, keys the cache
    tokens = tokens_of_gold(text)
    cells_ = cells(tokens, WORDS, gold=True)
    spec = "quantity_spec" in rules_now()
    if spec and any(t.cls == MARK and any(ch.isdigit() for ch in t.text) for t in tokens):
        return None  # a numeric citation Mark (`[25]`) is protected like digits: no edit deletes it (spec v1.5e/g)
    if any(c.kind in EXACT or c.glue or (spec and c.kind == "m" and not c.sym.isspace()) for c in cells_):
        return None
    return sum(1 for c in cells_ if not c.free)


def tokens_of_gold(text: str, in_cell: bool = False) -> list[Token]:
    return list(_read_gold(text, reader_rules() | ({"in_cell"} if in_cell else frozenset())))
