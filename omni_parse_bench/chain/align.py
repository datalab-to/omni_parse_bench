"""Cell-level alignment preparation, unit/exponent normalization, and edit-cost bounds.

Builds cached `Cell` lists for gold and output readings, aligns unit chains and signed exponents,
and enforces the edit-cost and spanning bounds before window search.
"""

import bisect
import functools
import re
import unicodedata

import regex

from ..reading import reader
from ..reading.classes import (
    GROUP_MARKS,
    MINUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    THIN_SPACES,
)
from ..reading.reader import BREAK, CONTENT, MARK, MATH, QTY, SPACE, SYM, WORD, Token, qtyscan
from . import equiv
from .cell_build import cells as _cells
from .cell_build import lists
from .cell_build.quantities import join_sites as quantity_join_sites
from .cell_build.roles import merge_role, role_change
from .core import EXACT, RANK, WORDS, Cell, Window, rules_now
from .cuts import _RAISED_TAIL
from .readings import _BARE_NUMBER, _PAGE_RUN, _RAISED, tokens_of_gold


def cells(tokens, point, *, gold, rules=None, keep_marks=False, free_marks=False, lists_anywhere=False):
    page = _PAGE_RUN.get()
    if page is None:
        return _Cells(
            _cells(
                tokens,
                point,
                gold=gold,
                rules=rules,
                keep_marks=keep_marks,
                free_marks=free_marks,
                lists_anywhere=lists_anywhere,
            )
        )
    effective_rules = rules_now() if rules is None else frozenset(rules)
    key = (
        "cells",
        id(tokens),
        point,
        gold,
        effective_rules,
        keep_marks,
        free_marks,
        equiv.key(),
        lists_anywhere,
    )
    cached = page.get(key)
    if cached is not None and cached[0] is tokens:
        return cached[1]
    # the same tokens in another list (a reading derived again from the page): the cells are the same
    by_content = (
        "cells_by_content",
        hash(tuple(tokens)),
        point,
        gold,
        effective_rules,
        keep_marks,
        free_marks,
        equiv.key(),
        lists_anywhere,
    )
    for held, built in page.get(by_content, ()):
        if held == tokens:
            page[key] = (tokens, built)
            return built
    result = _Cells(
        _cells(
            tokens,
            point,
            gold=gold,
            rules=effective_rules,
            keep_marks=keep_marks,
            free_marks=free_marks,
            lists_anywhere=lists_anywhere,
        )
    )
    page[key] = (tokens, result)
    page.setdefault(by_content, []).append((tokens, result))
    return result


def word_letters(text: str) -> int:
    """The cells of a word's letters: one for each grapheme cluster that holds a letter, as the cells of a
    word are cut. An Indic conjunct (consonant, virama, consonant) is one cell: counting its letters made a
    word of conjuncts longer than its own gold, and no window over it fit."""

    def letter(ch: str) -> bool:
        return ch.isalpha() and unicodedata.category(ch) != "Lm"

    return sum(1 for cluster in _CLUSTERS.findall(text) if any(letter(ch) for ch in cluster))


def claim_cost(text: str) -> int | None:
    """What deleting the whole of a gold claim costs in the chain's edit units (a free blank costs nothing);
    None when a cell no edit touches (a quantity, a digit of a word, a glued or protected cell) keeps it from
    ever being deleted."""
    # the loader asks it of every gold, more than once
    return _claim_cost(text)


class _Cells(list):
    """A cached cell sequence with lazily computed per-page metadata (never mutated)."""

    signed_exp: list[tuple[int, str]] | None = None
    dropped_exp: set[str] | None = None
    has_unit_exp: bool | None = None
    group_bounds: list[int] | None = None
    anchor_indices: dict[tuple[int, int], tuple] | None = None


def join_sites(out: list[Token]) -> frozenset[str]:
    """The joins of `_windows_read` that have a place to act in the output (`join_sites`), read once per page.
    A join with none builds the cells of the plain reading, so its search finds the windows already found
    and is not run."""
    page = _PAGE_RUN.get()
    key = ("join_sites", id(out))
    if page is not None and (cached := page.get(key)) is not None and cached[0] is out:
        return cached[1]
    found = quantity_join_sites(out)
    if page is not None:
        page[key] = (out, found)
    return found


@functools.cache
def _claim_cost(text: str) -> int | None:
    tokens = tokens_of_gold(text)
    cells_ = cells(tokens, WORDS, gold=True)
    if any(t.cls == MARK and any(ch.isdigit() for ch in t.text) for t in tokens):
        # a numeric citation Mark (`[25]`) is protected like digits: no edit deletes it
        return None
    if any(c.kind in EXACT or c.glue or (c.kind == "m" and not c.sym.isspace()) for c in cells_):
        return None
    return sum(1 for c in cells_ if not c.free)


def _glued_units(gold: list[Token]) -> list[Token] | None:
    """The gold with the one space dropped between a quantity and a unit word, `%` or a currency sign (and
    between a currency sign and its number), or None when it has none."""
    parts, changed = [], False
    for i, t in enumerate(gold):
        if t.cls == SPACE and 0 < i < len(gold) - 1 and len(t.text) == 1 and t.text.isspace():
            a, b = gold[i - 1], gold[i + 1]
            if (a.cls == QTY and _unit_like(b) and not (merge_role(gold, i) or role_change(gold, i))) or (
                _currency(a) and b.cls == QTY
            ):
                changed = True
                continue
        parts.append(t.text if t.cls != BREAK else "\n")
    return tokens_of_gold("".join(parts)) if changed else None


def _currency(t: Token) -> bool:
    return t.cls == SYM and len(t.text) == 1 and unicodedata.category(t.text) == "Sc"


def _unit_like(t: Token) -> bool:
    if t.cls == SYM and t.text in ("%", "‰"):
        return True
    if t.cls == WORD and t.text:
        return reader.script_class(t.text[0]) != reader.SPACED or qtyscan.is_short_letter_run(t.text)
    return False


_SIGN_CELLS = frozenset(MINUS_SIGNS + "".join(SIGN_SCRIPT_FORMS["-"]))


def _signed_exponents(cs: list[Cell]) -> list[tuple[int, str]]:
    """(index of the sign cell, digits) of each signed unit exponent a side reads as a sign cell followed by
    a number cell `-d` (`L<sup>-1</sup>`, `L\u207b\u00b9`, `mol L-1`)."""
    if isinstance(cs, _Cells) and cs.signed_exp is not None:
        return cs.signed_exp
    found = []
    for x in range(len(cs) - 1):
        sign, num = cs[x], cs[x + 1]
        if (
            sign.kind == "n"
            and sign.sym in _SIGN_CELLS
            and num.kind == "q"
            and num.tok == sign.tok + 1
            and num.sym[:1] == "-"
            and num.sym[1:].isdigit()
        ):
            found.append((x, num.sym[1:]))
    if isinstance(cs, _Cells):
        cs.signed_exp = found
    return found


def _dropped_exponent_digits(cs: list[Cell]) -> set[str]:
    """The digit runs a side reads after a sign that is no exponent's (`g L-1`: two listed units joined by a
    blank, `W K-1`, a code): the sign cell, then the digits as plain number cells."""
    if isinstance(cs, _Cells) and cs.dropped_exp is not None:
        return cs.dropped_exp
    found = set()
    for x in range(len(cs) - 1):
        if not (cs[x].kind == "c" and cs[x].sym in _SIGN_CELLS and cs[x + 1].kind == "n"):
            continue
        run = ""
        for y in range(x + 1, len(cs)):  # (by index: a slice of the rest would copy it at each sign)
            c = cs[y]
            if c.kind != "n" or c.tok != cs[x + 1].tok or not c.sym.isdigit():
                break
            run += c.sym
        if run:
            found.add(run)
    if isinstance(cs, _Cells):
        cs.dropped_exp = found
    return found


_ACT_KINDS = frozenset("upxq")

_SIGNED_Q = re.compile(r"-\d+")


def _has_unit_exponent(cs: list[Cell]) -> bool:
    """A side that holds a chain of signed unit exponents: a unit followed by its exponent cell (`s-1` after
    another exponent: the gold reads `1 s-1` as one quantity with a unit chain), or two signed exponent cells
    (`M-1s-1`, `M<sup>-1</sup> s<sup>-1</sup>`)."""
    if isinstance(cs, _Cells) and cs.has_unit_exp is not None:
        return cs.has_unit_exp
    signed = 0
    res = False
    for x in range(1, len(cs)):
        c, p = cs[x], cs[x - 1]
        if c.kind == "q" and _SIGNED_Q.fullmatch(c.sym):
            if p.kind == "u" and p.tok == c.tok:
                res = True
                break
            signed += p.sym in _SIGN_CELLS and p.kind in ("n", "c")
    else:
        res = signed > 1
    if isinstance(cs, _Cells):
        cs.has_unit_exp = res
    return res


def _digit_cells(num: Cell, digits: str) -> list[Cell]:
    return [
        num._replace(sym=d, kind="n", start=num.start and j == 0, end=num.end and j == len(digits) - 1)
        for j, d in enumerate(digits)
    ]


def _in_math(c: Cell, toks: list[Token]) -> bool:
    return 0 <= c.tok < len(toks) and (toks[c.tok].cls == MATH or "$" in toks[c.tok].text)


def _plain_unit_exponents(cs: list[Cell], toks: list[Token], folded: bool) -> tuple[list[Cell], set[int]]:
    """Read every signed exponent a chain of units carries as the sign cell and plain digits: `M-1 s-1` as
    the gold reads it holds `-1` after `M` and `s`'s exponent as one cell after the unit, a raised
    `M<sup>-1</sup>` an exponent cell after a sign, a plain `s-1` a sign and a number. All three are the
    sign cell and the digit cells. A unit letter read as a letter is lowercased when `folded` (see
    `_align_unit_chains`), and keeps its case otherwise."""
    out: list[Cell] = []
    raised: set[int] = set()  # ids of the sign cells a math span's raised exponent made
    # the cells a branch below acts on; every other cell is copied as it stands, a run at a time
    acts = [
        x for x, c in enumerate(cs) if c.kind in _ACT_KINDS or (c.kind in ("n", "c") and c.sym in _SIGN_CELLS)
    ]
    acts.append(len(cs))
    x = at = 0
    while x < len(cs):
        if x == at:
            at = acts[bisect.bisect_left(acts, x)]
            out.extend(cs[x:at])
            x = at
            if x >= len(cs):
                break
            at = x + 1  # the branch below handles the cell at x; the next run starts after it
        c = cs[x]
        nxt = cs[x + 1] if x + 1 < len(cs) else None
        if c.kind in ("u", "p", "x") and c.sym.isalpha():
            # a unit letter is a letter
            out.append(c._replace(kind="c", sym=c.sym.lower() if folded else c.sym))
        elif c.kind == "u" and c.sym == " ":
            out.append(c._replace(kind="s"))  # the blank between two units of a unit string
        elif c.kind == "q" and _SIGNED_Q.fullmatch(c.sym):
            prev = out[-1] if out else None
            if prev is not None and prev.kind in ("u", "c") and prev.tok == c.tok:
                out.append(c._replace(sym="-", kind="n"))  # the unit's own exponent
                out.extend(_digit_cells(c, c.sym[1:]))
            elif (
                prev is not None
                and prev.kind == "s"
                and len(out) > 1
                and out[-2].kind == "c"
                and out[-2].sym.isalpha()
            ):
                out.pop()  # a signed exponent set apart from its unit by a blank (`M $^{-1}$`)
                out.append(c._replace(sym="-", kind="n"))
                if _in_math(c, toks):
                    raised.add(id(out[-1]))
                out.extend(_digit_cells(c, c.sym[1:]))
            elif prev is not None and prev.sym in _SIGN_CELLS and prev.kind in ("n", "c"):
                out[-1] = prev._replace(kind="n")
                if _in_math(c, toks) or _in_math(prev, toks):
                    raised.add(id(out[-1]))
                out.extend(_digit_cells(c, c.sym[1:]))
            else:
                out.append(c)
        elif (
            c.kind in ("n", "c")
            and c.sym in _SIGN_CELLS
            and nxt is not None
            and nxt.kind == "n"
            and nxt.sym.isdigit()
            and out
            and (
                (out[-1].kind in ("u", "c") and out[-1].sym.isalpha())
                or (
                    out[-1].kind == "s"
                    and len(out) > 1
                    and out[-2].kind in ("u", "c")
                    and out[-2].sym.isalpha()
                )
            )
        ):
            out.append(c._replace(kind="n"))
            if x > 0 and cs[x - 1].kind == "s" and _in_math(c, toks):
                raised.add(id(out[-1]))
        else:
            out.append(c)
        x += 1
    return out, {k for k, (x, _) in enumerate(_exponent_spans(out)) if id(out[x]) in raised}


def _exponent_spans(cs: list[Cell]) -> list[tuple[int, int]]:
    """(index of the sign cell, index after its last digit) of each signed exponent a chain reads."""
    spans = []
    for x in range(len(cs) - 1):
        if (
            cs[x].kind == "n"
            and cs[x].sym in _SIGN_CELLS
            and cs[x + 1].kind == "n"
            and cs[x + 1].sym.isdigit()
        ):
            y = x + 1
            while y < len(cs) and cs[y].kind == "n" and cs[y].sym.isdigit():
                y += 1
            spans.append((x, y))
    return spans


def _drop_chain_blanks(cs: list[Cell], ks: set[int]) -> list[Cell]:
    """The blank between a unit letter and the sign of its exponent (`M <sup>-1</sup>`), and the blank between
    an exponent and the next unit, of the exponents `ks` (the ones a math span raised, on either side) go: a
    plain chain keeps its own blanks (`M-1s-1` is not `M-1 s-1`), and so does a `<sup>` one (M225)."""
    drop = set()
    for k, (x, y) in enumerate(_exponent_spans(cs)):
        if k not in ks:
            continue
        if x > 0 and cs[x - 1].kind == "s" and x > 1 and cs[x - 2].kind == "c" and cs[x - 2].sym.isalpha():
            drop.add(x - 1)
        if y + 1 < len(cs) and cs[y].kind == "s" and cs[y + 1].kind == "c" and cs[y + 1].sym.isalpha():
            drop.add(y)
    return [c for x, c in enumerate(cs) if x not in drop]


def _align_unit_chains(
    a: list[Cell],
    b: list[Cell],
    a_toks: list[Token],
    b_toks: list[Token],
    point: str,
) -> tuple[list[Cell], list[Cell]]:
    """Where either side holds a unit with its signed exponent after a further one (`M-1 s-1`, `J mol-1 K-1`,
    `5 mg L-1 h-1`), both sides read each signed exponent alike, so plain, raised and glyph spellings of any
    of the exponents meet; a changed digit, a lost sign or a dropped unit still differ (M328)."""
    if not (_has_unit_exponent(a) or _has_unit_exponent(b)):
        return a, b
    if not any(
        t.cls == MATH or "sup" in t.markup or any(ch in _RAISED for ch in t.text) for t in a_toks + b_toks
    ):
        return a, b  # two plain chains keep their own blanks (`M-1s-1` is not `M-1 s-1`)
    # A unit keeps its case as a quantity does (`mg` is not `Mg`, M334). At Words, where the reader took some
    # of the chain's letters as a word's (lowercased), both sides' unit letters are lowercased alike. Under
    # exact_case (Cased and below) every letter keeps its case: `S` is not `s`.
    folded = (
        RANK[point] >= RANK[WORDS]
        and any(c.kind == "c" and c.sym.isalpha() for c in a + b)
        and all(c.sym == c.sym.lower() for c in a + b if c.kind == "c" and c.sym.isalpha())
    )
    (ca, ra), (cb, rb) = _plain_unit_exponents(a, a_toks, folded), _plain_unit_exponents(b, b_toks, folded)
    if any(a[x].kind == "c" and a[x].sym.isalpha() and a[x + 1].kind == "d" for x in range(len(a) - 1)):
        return a, b  # a gold unit with a bare digit (`M1s-1`) has lost its sign: no reading makes it good
    ks = ra | rb
    return _drop_chain_blanks(ca, ks), _drop_chain_blanks(cb, ks)


def _align_signed_exponents(cs: list[Cell], other: list[Cell]) -> list[Cell]:
    """A signed exponent beside a unit the other side reads the sign of as no exponent's. `g L-1` is two
    listed units and a code (`W K-1`, a signed reading), so its sign is an ordinary sign cell and its digit a
    plain digit; the output's `g L<sup>-1</sup>` or a raised-glyph `g L-1` is that same exponent written
    raised. Where the other side reads the same digits that way, this side's sign cell and digits are read
    the same way, so the two spell one signed exponent alike; another digit stays another exponent."""
    dropped = _dropped_exponent_digits(other)
    if not dropped:
        return cs
    signed = _signed_exponents(cs)
    if _signed_exponents(other) or any(d not in dropped for _, d in signed):
        return cs  # a run with a signed exponent of its own, or another digit, keeps its reading
    out = list(cs)
    for x, digits in reversed(signed):
        sign, num = cs[x], cs[x + 1]
        plain = [
            num._replace(sym=d, kind="n", start=num.start and j == 0, end=num.end and j == len(digits) - 1)
            for j, d in enumerate(digits)
        ]
        out[x : x + 2] = [sign._replace(kind="c")] + plain
    return out


def _reglue_quantity_tails(
    cs: list[Cell],
    toks: list[Token],
    other: list[Cell],
    other_toks: list[Token],
) -> list[Cell]:
    """the letters a Word runs on past a one-letter unit are ordinary (`7CD`), unless the other
    side holds the Quantity itself (`7m` against `7mx`): the extra letter is then glued to that Quantity, an
    edit of it never ordinary."""
    quantities = {t.text for t in other_toks if t.cls == QTY}
    if not quantities:
        return cs
    out = cs
    for x, c in enumerate(cs):
        if (
            c.kind == "y"
            and not c.glue
            and toks[c.tok].cls == WORD
            and any(q != toks[c.tok].text and toks[c.tok].text.startswith(q) for q in quantities)
        ):
            if out is cs:
                out = list(cs)
            out[x] = c._replace(glue=True)
    return out


def _open_number_edges(gold: list[Token], b: list[Cell], out: list[Token]) -> list[Cell]:
    """Rule `number_in_qty`: a gold that is a bare number (digits and separators, at most a `,` `.` `;` or `:`
    after them, however the reader cuts it into Quantities and Syms) may start at the first cell and, when its
    last token is a Quantity, end at the last cell of the number part of an output quantity that carries a
    currency sign, a unit or a percent sign (`num_edge`). The number is still matched whole: its digit run has
    no other edge."""
    content = [t for t in gold if t.cls != SPACE]
    if (
        not content
        or content[0].cls != QTY
        or any(t.cls not in (QTY, SYM) for t in content)
        or not _BARE_NUMBER.fullmatch("".join(t.canon for t in content))
    ):
        return b
    last = content[-1].cls == QTY
    if len(content) > 1:
        b = _drop_trailing_currency_lead(b, out)
    return [
        c._replace(start=c.start or bool(c.num_edge & 1), end=c.end or (last and bool(c.num_edge & 2)))
        if c.num_edge
        else c
        for c in b
    ]


_BARE_GROUPED = re.compile(rf"\d+(?:[{re.escape(GROUP_MARKS + THIN_SPACES)}]\d+)*")


def _drop_trailing_currency_lead(b: list[Cell], out: list[Token]) -> list[Cell]:
    """Rule `number_in_qty`, a grouped gold number (`12 345`, `1.234,5`: more than one token) against a
    grouped number whose last group carries a trailing currency (`12 345 EUR`, `10 000 EUR`,
    `1.234,5 USD`). The reader cuts the page there into `12`, a blank and `EUR345` (the currency read
    before the digits, the cells of the currency written after in front of the digits), so those cells
    would sit inside the number. They are left out of the window and the currency stays the quantity's, as
    a unit after the number does. Only a last group that follows a plain number (a blank or a `,` `.`
    between) reads so: a number is never found inside a longer one."""
    drop: set[int] = set()
    done: set[int] = set()
    for x, c in enumerate(b):
        j = c.tok
        if j in done or out[j].cls != QTY or not c.num_edge & 1 or x == 0 or b[x - 1].tok != j:
            continue
        done.add(j)
        before = [k for k in range(j - 1, -1, -1) if out[k].cls != SPACE][:2]
        if before and out[before[0]].cls == SYM and out[before[0]].text in GROUP_MARKS and len(before) > 1:
            before = before[1:]
        if not before or out[before[0]].cls != QTY or not _BARE_GROUPED.fullmatch(out[before[0]].canon):
            continue
        lead = [y for y in range(x) if b[y].tok == j]
        if lead and all(b[y].kind in ("c", "q", "s") for y in lead):
            drop.update(lead)
    return [c for y, c in enumerate(b) if y not in drop]


def _comma_numbers(toks: list[Token]) -> set[int]:
    """The tokens that are a Quantity written `a,b` that a closed bracket would read as a list."""
    return {
        i
        for i, t in enumerate(toks)
        if t.cls == QTY and "," in t.canon and len(lists.list_parts(t.canon)) > 1
    }


def _page_bracket_commas(out: list[Token]) -> tuple[list[bool], set[int], set[int]]:
    """Cached `(bracket_context(out), _comma_numbers(out), _list_commas(out, True))` per page run."""
    page = _PAGE_RUN.get()
    if page is not None:
        key = ("bracket_commas", id(out))
        cached = page.get(key)
        if cached is not None and cached[0] is out:
            return cached[1]
    inside = lists.bracket_context(out)
    cn = _comma_numbers(out)
    lc = _list_commas(out, True, inside=inside)
    res = (inside, cn, lc)
    if page is not None:
        page[("bracket_commas", id(out))] = (out, res)
    return res


def _list_commas(toks: list[Token], closed: bool, *, inside: list[bool] | None = None) -> set[int]:
    """The comma tokens of a number list (a `,` beside a number, a blank allowed) that stand inside a closed
    bracket (`closed`) or outside every closed bracket (law `bracket_decimal`, as the quantity `a,b` is)."""
    if not any(t.cls == SYM and t.text == "," for t in toks):
        return set()
    if inside is None:
        inside = lists.bracket_context(toks)
    out = set()
    for i, t in enumerate(toks):
        if t.cls != SYM or t.text != "," or inside[i] is not closed:
            continue
        before = next((u for u in reversed(toks[:i]) if u.cls != SPACE), None)
        after = next((u for u in toks[i + 1 :] if u.cls != SPACE), None)
        if (before is not None and before.cls == QTY) or (after is not None and after.cls == QTY):
            out.add(i)
    return out


_NOT_PLAIN = frozenset({"sup", "sub", "raised_tail", "enumerator", "mark"})

_CLUSTERS = regex.compile(r"\X")


def letters(out: list[Token]) -> int:
    """The letters of the output's words that no reading leaves out for free: a letter of a word is a cell of
    its own that costs 1 to leave out or to insert (a raised, marked or enumerator token is read apart: it may
    be a free mark). See `too_long`: a window that takes in the whole unit pays for each of them."""
    return sum(word_letters(t.text) for t in out if t.cls == WORD and not t.markup & _NOT_PLAIN)


def too_long(a: list[Cell], b: list[Cell], k: int, covered: int) -> bool:
    """Whether the output's `covered` cells that cost to leave out (the non-free cells a window must take in:
    the whole unit, or the cells from the first to the last held cell of a spanning window) cannot be within
    `k` edits of the gold's cells `a`. The bound (docs/scoring/chain.md, "Edit cost bound"): the search prices
    a substitution at one gold cell for one output cell, a swap two for two, a deletion one gold cell, and an
    insertion one output cell at 1 (0 if free, never if exact); so each gold cell accounts for at most one
    output cell and every other cell that is not free costs at least 1: a window's cost is at least
    `covered - len(a)`."""
    return equiv.current() is None and covered - len(a) > k


def _ends_on_enumerator(w: Window, out: list[Token]) -> bool:
    """Whether a window ends on the number an `<ol>` item is printed with (law `ol_enumerators`): that number
    is free and may open a window (`2. X`), but a window never ends on a number the page did not write."""
    return 0 <= w.last < len(out) and "enumerator" in out[w.last].markup


def _held_bounds(b: list[Cell], out: list[Token]) -> tuple[int, int] | None:
    """The first and last cell a spanning window must cover, or None when there are none."""
    held = [
        i
        for i, c in enumerate(b)
        if out[c.tok].cls in CONTENT and not c.free and not out[c.tok].markup & _RAISED_TAIL
    ]
    return (held[0], held[-1]) if held else None


def _spans_output(
    w: Window,
    b: list[Cell],
    out: list[Token],
    held: tuple[int, int] | None | bool = None,
) -> bool:
    """Whether the window covers all the content cells of the output (`spanning`). A window that opens or ends
    on the number of a quantity (rule `number_in_qty`, `num_edge`) covers its currency sign, unit or percent
    sign too: the quantity is the number's, as a window that finds the number inside it reads it. A raised
    digit run set apart from the number before it (`1,240\u00b9`) is a note on it, not text beside it."""
    if held is None:
        held = _held_bounds(b, out)
    if not held:
        return True
    lo, hi = w.lo, w.hi
    if 0 <= lo < len(b) and b[lo].num_edge & 1:
        while lo > 0 and b[lo - 1].tok == b[lo].tok:
            lo -= 1
    if 0 < hi <= len(b) and b[hi - 1].num_edge & 2:
        while hi < len(b) and b[hi].tok == b[hi - 1].tok:
            hi += 1
    return lo <= held[0] and held[1] < hi
