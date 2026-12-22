"""Cell-level alignment preparation, unit/exponent normalization, and edit-cost bounds.

Builds cached `Cell` lists for gold and output readings, aligns unit chains and signed exponents,
and enforces the edit-cost and spanning bounds before window search.
"""

import bisect
import dataclasses
import functools
import re
from omni_parse_bench.reading.classes import is_currency_symbol, is_category


from ..reading import classes, fold
from ..reading.classes import (
    CJK_MAGNITUDES,
    DECIMAL_POINTS,
    GROUP_MARKS,
    MINUS_SIGNS,
    PER_MILLE_SIGN,
    PLUS_SIGNS,
    SIGN_SCRIPT_FORMS,
    THIN_SPACES,
)
from ..reading.reader import BREAK, BULLET, CONTENT, MARK, QTY, SPACE, SYM, WORD, Token
from . import equiv
from .core import read_gold
from .policy import Policy
from .cell_build import build
from .cell_build import lists
from .cell_build import bullets
from .cell_build.quantities import join_sites as quantity_join_sites
from .cell_build.roles import merge_role, role_change
from .cell_build.cell import EXACT, Cell, Cells
from .core import EDGE_END, EDGE_LEAD, EDGE_LEAD_CELL, EDGE_START
from .core import CASED, RANK, WORDS, Window
from .cost import GOLD, PAGE, free_for
from .readings import PAGE_RUN, RAISED, token_cache_key, tokens_of_gold
from omni_parse_bench.reading import ucd


_MARK_TEXTS: dict[str, str] = {}


def mark_text(t) -> str:
    """A Mark's text: the letters of its run of cells in the one reading (a blank is a cell there, a run of
    blanks one), so `[1, 2]` and `[1,  2]` are one text and `[1,2]` another."""
    got = _MARK_TEXTS.get(t.text)
    if got is None:
        got = "".join(c.sym for c in cells([t], CASED, gold=False, keep_marks=True))
        if len(_MARK_TEXTS) > 4096:
            _MARK_TEXTS.clear()
        _MARK_TEXTS[t.text] = got
    return got


def cells(
    tokens,
    point,
    *,
    gold,
    marks_free: bool = True,
    currency_join: bool = False,
    sign_join: bool = False,
    rules=None,
    keep_marks: bool = False,
    free_marks: bool = False,
    split_brackets: bool = True,
):
    struck_gone = False
    spaced_separators = False
    cell_windows = True
    space_charged = True
    space_charged_words = True
    if rules is not None:
        marks_free = "marks_free" in rules
        currency_join = "currency_join" in rules
        sign_join = "sign_join" in rules
        struck_gone = "struck_gone" in rules
        spaced_separators = "spaced_separators" in rules
        cell_windows = "cell_windows" in rules
        space_charged = "space_charged" in rules
        space_charged_words = "space_charged_words" in rules
    page = PAGE_RUN.get()
    if page is None:
        return Cells(
            build.cells(
                tokens,
                point,
                gold=gold,
                marks_free=marks_free,
                currency_join=currency_join,
                sign_join=sign_join,
                struck_gone=struck_gone,
                spaced_separators=spaced_separators,
                cell_windows=cell_windows,
                space_charged=space_charged,
                space_charged_words=space_charged_words,
                free_marks=free_marks,
                split_brackets=split_brackets,
            )
        )
    key = (
        "cells",
        token_cache_key(page, tokens),
        point,
        gold,
        marks_free,
        currency_join,
        sign_join,
        struck_gone,
        spaced_separators,
        cell_windows,
        space_charged,
        space_charged_words,
        free_marks,
        equiv.key(),
        split_brackets,
    )
    cached = page.get(key)
    if cached is not None:
        return cached
    result = Cells(
        build.cells(
            tokens,
            point,
            gold=gold,
            marks_free=marks_free,
            currency_join=currency_join,
            sign_join=sign_join,
            struck_gone=struck_gone,
            spaced_separators=spaced_separators,
            cell_windows=cell_windows,
            space_charged=space_charged,
            space_charged_words=space_charged_words,
            free_marks=free_marks,
            split_brackets=split_brackets,
        )
    )
    page[key] = result
    return result


def word_letters(text: str) -> int:
    """The cells of a word's letters: one for each grapheme cluster that holds a letter, as the cells of a
    word are cut. An Indic conjunct (consonant, virama, consonant) is one cell: counting its letters made a
    word of conjuncts longer than its own gold, and no window over it fit."""

    def letter(ch: str) -> bool:
        return ucd.isalpha(ch) and not is_category(ch, "Lm")

    return sum(1 for cluster in ucd.clusters(text) if any(letter(ch) for ch in cluster))


_PLAIN_CLAIM_SPECIAL = frozenset("<$\\[]^_~&")


def claim_cost_exceeds(text: str, d: int) -> bool:
    """Fast sound check whether `claim_cost(text)` is guaranteed to be `None` or strictly greater than `d`
    (and non-zero) without building the full cell stream. Returns False whenever unsure."""
    if d < 0 or not text or not text.isascii() or not _PLAIN_CLAIM_SPECIAL.isdisjoint(text):
        return False
    letters = 0
    for ch in text:
        if ch < " " or ch > "~":
            return False
        if "0" <= ch <= "9":
            return True
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
            letters += 1
    return letters > d


def claim_cost(text: str) -> int | None:
    """What deleting the whole of a gold claim costs in the chain's edit units (a free blank costs nothing);
    None when a cell no edit touches (a quantity, a digit of a word, a glued or protected cell) keeps it from
    ever being deleted."""
    # the loader asks it of every gold, more than once
    return _claim_cost(text)


def join_sites(out: list[Token]) -> frozenset[str]:
    """The joins of `_windows_read` that have a place to act in the output (`join_sites`), read once per page.
    A join with none builds the cells of the plain reading, so its search finds the windows already found
    and is not run."""
    page = PAGE_RUN.get()
    key = ("join_sites", token_cache_key(page, out)) if page is not None else None
    if page is not None and (cached := page.get(key)) is not None:
        return cached
    has_currency, has_sign = quantity_join_sites(bullets.without(out))
    join_fields = [f.name for f in dataclasses.fields(Policy) if f.name.endswith("_join")]
    found = frozenset(name for name, flag in zip(join_fields, (has_currency, has_sign), strict=True) if flag)
    if page is not None:
        page[key] = found
    return found


@functools.cache
def _claim_cost(text: str) -> int | None:
    tokens = tokens_of_gold(text)
    cells_ = cells(tokens, WORDS, gold=True)
    if any(t.cls == MARK and any(ucd.isdigit(ch) for ch in t.text) for t in tokens):
        # a numeric citation Mark (`[25]`) is protected like digits: no edit deletes it
        return None
    if any(c.kind in EXACT or c.glue or (c.kind == "m" and not ucd.isspace(c.sym)) for c in cells_):
        return None
    return sum(1 for c in cells_ if not free_for(GOLD, c))


def glued_units(gold: list[Token]) -> list[Token] | None:
    """The gold with the one space dropped between a quantity and a unit word, `%` or a currency sign (and
    between a currency sign and its number), or None when it has none."""
    parts, changed = [], False
    for i, t in enumerate(gold):
        if t.cls == SPACE and 0 < i < len(gold) - 1 and len(t.text) == 1 and ucd.isspace(t.text):
            a, b = gold[i - 1], gold[i + 1]
            if (a.cls == QTY and _unit_like(b) and not (merge_role(gold, i) or role_change(gold, i))) or (
                _currency(a) and b.cls == QTY
            ):
                changed = True
                continue
        parts.append(t.text if t.cls != BREAK else "\n")
    return tokens_of_gold("".join(parts)) if changed else None


def _currency(t: Token) -> bool:
    return t.cls == SYM and len(t.text) == 1 and is_currency_symbol(t.text)


def _unit_like(t: Token) -> bool:
    if t.cls == SYM and t.text in ("%", PER_MILLE_SIGN):
        return True
    if t.cls == WORD and t.text and t.text[0] not in CJK_MAGNITUDES:  # a magnitude is part of the number
        # a spaced run of letters in a spaced script is an ordinary word (rule B, law 492)
        return classes.script_class(t.text[0]) != classes.SPACED
    return False


_SIGN_CELLS = frozenset(MINUS_SIGNS + "".join(SIGN_SCRIPT_FORMS["-"]))


def _signed_exponents(cs: list[Cell]) -> list[tuple[int, str]]:
    """(index of the sign cell, digits) of each signed unit exponent a side reads as a sign cell followed by
    a number cell `-d` (`L<sup>-1</sup>`, `L\u207b\u00b9`, `mol L-1`)."""
    if isinstance(cs, Cells) and cs.signed_exp is not None:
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
            and ucd.isdigit(num.sym[1:])
        ):
            found.append((x, num.sym[1:]))
    if isinstance(cs, Cells):
        cs.signed_exp = found
    return found


def _dropped_exponent_digits(cs: list[Cell]) -> set[str]:
    """The digit runs a side reads after a sign that is no exponent's (`g L-1`: two listed units joined by a
    blank, `W K-1`, a code): the sign cell, then the digits as plain number cells."""
    if isinstance(cs, Cells) and cs.dropped_exp is not None:
        return cs.dropped_exp
    found = set()
    for x in range(len(cs) - 1):
        if not (cs[x].kind == "c" and cs[x].sym in _SIGN_CELLS and cs[x + 1].kind == "n"):
            continue
        run = ""
        for y in range(x + 1, len(cs)):  # (by index: a slice of the rest would copy it at each sign)
            c = cs[y]
            if c.kind != "n" or c.tok != cs[x + 1].tok or not ucd.isdigit(c.sym):
                break
            run += c.sym
        if run:
            found.add(run)
    if isinstance(cs, Cells):
        cs.dropped_exp = found
    return found


_ACT_KINDS = frozenset("upxq")

_SIGNED_Q = re.compile(r"-\d+")


def _has_unit_exponent(cs: list[Cell]) -> bool:
    """A side that holds a chain of signed unit exponents: a unit followed by its exponent cell (`s-1` after
    another exponent: the gold reads `1 s-1` as one quantity with a unit chain), or two signed exponent cells
    (`M-1s-1`, `M<sup>-1</sup> s<sup>-1</sup>`)."""
    if isinstance(cs, Cells) and cs.has_unit_exp is not None:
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
    if isinstance(cs, Cells):
        cs.has_unit_exp = res
    return res


def _digit_cells(num: Cell, digits: str) -> list[Cell]:
    return [
        num._replace(sym=d, kind="n", start=num.start and j == 0, end=num.end and j == len(digits) - 1)
        for j, d in enumerate(digits)
    ]


def _in_math(c: Cell, toks: list[Token]) -> bool:
    return 0 <= c.tok < len(toks) and "$" in toks[c.tok].text


def _plain_unit_exponents(cs: list[Cell], toks: list[Token], folded: bool) -> tuple[list[Cell], set[int]]:
    """Read every signed exponent a chain of units carries as the sign cell and plain digits: `M-1 s-1` as
    the gold reads it holds `-1` after `M` and `s`'s exponent as one cell after the unit, a raised
    `M<sup>-1</sup>` an exponent cell after a sign, a plain `s-1` a sign and a number. All three are the
    sign cell and the digit cells. A unit letter read as a letter is lowercased when `folded` (see
    `align_unit_chains`), and keeps its case otherwise."""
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
        if c.kind in ("u", "p", "x") and ucd.isalpha(c.sym):
            # a unit letter is a letter
            out.append(c._replace(kind="c", sym=ucd.lower(c.sym) if folded else c.sym))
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
                and ucd.isalpha(out[-2].sym)
            ):
                out.pop()  # a signed exponent set apart from its unit by a blank (`M $^{-1}$`)
                out.append(c._replace(sym="-", kind="n"))
                if _in_math(c, toks):
                    raised.add(len(out) - 1)
                out.extend(_digit_cells(c, c.sym[1:]))
            elif prev is not None and prev.sym in _SIGN_CELLS and prev.kind in ("n", "c"):
                out[-1] = prev._replace(kind="n")
                if _in_math(c, toks) or _in_math(prev, toks):
                    raised.add(len(out) - 1)
                out.extend(_digit_cells(c, c.sym[1:]))
            else:
                out.append(c)
        elif (
            c.kind in ("n", "c")
            and c.sym in _SIGN_CELLS
            and nxt is not None
            and nxt.kind == "n"
            and ucd.isdigit(nxt.sym)
            and out
            and (
                (out[-1].kind in ("u", "c") and ucd.isalpha(out[-1].sym))
                or (
                    out[-1].kind == "s"
                    and len(out) > 1
                    and out[-2].kind in ("u", "c")
                    and ucd.isalpha(out[-2].sym)
                )
            )
        ):
            out.append(c._replace(kind="n"))
            if x > 0 and cs[x - 1].kind == "s" and _in_math(c, toks):
                raised.add(len(out) - 1)
        else:
            out.append(c)
        x += 1
    return out, {k for k, (x, _) in enumerate(_exponent_spans(out)) if x in raised}


def _exponent_spans(cs: list[Cell]) -> list[tuple[int, int]]:
    """(index of the sign cell, index after its last digit) of each signed exponent a chain reads."""
    spans = []
    for x in range(len(cs) - 1):
        if (
            cs[x].kind == "n"
            and cs[x].sym in _SIGN_CELLS
            and cs[x + 1].kind == "n"
            and ucd.isdigit(cs[x + 1].sym)
        ):
            y = x + 1
            while y < len(cs) and cs[y].kind == "n" and ucd.isdigit(cs[y].sym):
                y += 1
            spans.append((x, y))
    return spans


def _drop_chain_blanks(cs: list[Cell], ks: set[int]) -> list[Cell]:
    """The blank between a unit letter and the sign of its exponent (`M <sup>-1</sup>`), and the blank between
    an exponent and the next unit, of the exponents `ks` (the ones a math span raised, on either side) go: a
    plain chain keeps its own blanks (`M-1s-1` is not `M-1 s-1`), and so does a `<sup>` one."""
    drop = set()
    for k, (x, y) in enumerate(_exponent_spans(cs)):
        if k not in ks:
            continue
        if x > 0 and cs[x - 1].kind == "s" and x > 1 and cs[x - 2].kind == "c" and ucd.isalpha(cs[x - 2].sym):
            drop.add(x - 1)
        if y + 1 < len(cs) and cs[y].kind == "s" and cs[y + 1].kind == "c" and ucd.isalpha(cs[y + 1].sym):
            drop.add(y)
    return [c for x, c in enumerate(cs) if x not in drop]


def align_unit_chains(
    a: list[Cell],
    b: list[Cell],
    a_toks: list[Token],
    b_toks: list[Token],
    point: str,
) -> tuple[list[Cell], list[Cell]]:
    """Where either side holds a unit with its signed exponent after a further one (`M-1 s-1`, `J mol-1 K-1`,
    `5 mg L-1 h-1`), both sides read each signed exponent alike, so plain, raised and glyph spellings of any
    of the exponents meet; a changed digit, a lost sign or a dropped unit still differ."""
    if not (_has_unit_exponent(a) or _has_unit_exponent(b)):
        return a, b
    if not any(
        "sup" in t.markup or any(ch in RAISED for ch in t.text) for t in a_toks + b_toks
    ):
        return a, b  # two plain chains keep their own blanks (`M-1s-1` is not `M-1 s-1`)
    # At Words unit letters are lowercased alike; at Cased/below case is exact (`mg` != `Mg`).
    folded = (
        RANK[point] >= RANK[WORDS]
        and any(c.kind == "c" and ucd.isalpha(c.sym) for c in a + b)
        and all(c.sym == ucd.lower(c.sym) for c in a + b if c.kind == "c" and ucd.isalpha(c.sym))
    )
    (ca, ra), (cb, rb) = _plain_unit_exponents(a, a_toks, folded), _plain_unit_exponents(b, b_toks, folded)
    if any(a[x].kind == "c" and ucd.isalpha(a[x].sym) and a[x + 1].kind == "d" for x in range(len(a) - 1)):
        return a, b  # a gold unit with a bare digit (`M1s-1`) has lost its sign: no reading makes it good
    ks = ra | rb
    return _drop_chain_blanks(ca, ks), _drop_chain_blanks(cb, ks)


def align_signed_exponents(cs: list[Cell], other: list[Cell]) -> list[Cell]:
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


def reglue_quantity_tails(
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


def claim_number_edges(gold: list[Token]) -> int:
    """Rule `number_in_qty`: what the claim reads of the number part of a page's quantity (from the claim).
    A gold that is a bare number (digits and separators, at most a `,` `.` `;` `:` or `-` after them, however
    the reader cuts it into Quantities and Syms) may start at the first cell (`EDGE_START`) and, when its
    last token is a Quantity, end at the last cell (`EDGE_END`) of the number part of a page quantity that
    carries a currency sign, a unit or a percent sign (`num_edge`); a bare number of more than one token
    also leaves out the cells a trailing currency puts in front of the last group (`EDGE_LEAD`,
    `lead_cells`). The number is still matched whole: its digit run has no other edge. The page's cells are
    read once, whatever the claim: the search opens these edges on them, by this level."""
    # a math span that reads to a number is that number (law: one reading, whatever the source)
    content = [t for t in gold if t.cls != SPACE]
    qty_part = content
    spelled = "".join(t.canon for t in qty_part)
    # a minus before the digits is the number's sign: the signed number is found in a currency quantity that
    # carries the same sign (`-5` in `$ -5`)
    if spelled[:1] in MINUS_SIGNS + PLUS_SIGNS:
        spelled = spelled[1:]
    if spelled[:1] in DECIMAL_POINTS and ucd.isdigit(spelled[1:2]):
        spelled = spelled[1:]  # a number written without its integer part (`.7`) is a bare number
    is_bare = (
        bool(spelled)
        and ucd.isdecimal(spelled[0])
        and ucd.isdecimal(spelled[-1])
        and all(ucd.isdecimal(c) or c in GROUP_MARKS + THIN_SPACES + DECIMAL_POINTS for c in spelled)
    )
    if not qty_part or any(t.cls not in (QTY, SYM) for t in qty_part) or not is_bare:
        return 0
    return EDGE_START | (EDGE_END if qty_part[-1].cls == QTY else 0) | (EDGE_LEAD if len(content) > 1 else 0)


_BARE_GROUPED = re.compile(rf"\d+(?:[{re.escape(GROUP_MARKS + THIN_SPACES)}]\d+)*")


def lead_cells(b: list[Cell], out: list[Token]) -> list[Cell]:
    """Rule `number_in_qty`, a page's grouped number whose last group carries a trailing currency
    (`12 345 EUR`, `10 000 EUR`, `1.234,5 USD`). The reader cuts the page there into `12`, a blank and
    `EUR345` (the currency read before the digits, the cells of the currency written after in front of the
    digits), so those cells sit inside the number. They are marked (`num_edge` bit `EDGE_LEAD_CELL`), whatever
    the claim: a bare grouped number leaves them out of its window (`open_edges`) and the currency stays the
    quantity's, as a unit after the number does. Only a last group that follows a plain number (a blank or a
    `,` `.` between) reads so: a number is never found inside a longer one."""
    mark: set[int] = set()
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
            mark.update(lead)
    if not mark:
        return b
    return Cells(
        [c._replace(num_edge=c.num_edge | EDGE_LEAD_CELL) if y in mark else c for y, c in enumerate(b)],
        getattr(b, "forks", ()),
    )


def comma_numbers(toks: list[Token]) -> set[int]:
    """The tokens that are a Quantity written `a,b` that a closed bracket would read as a list."""
    return {
        i
        for i, t in enumerate(toks)
        if t.cls == QTY and "," in t.canon and len(lists.list_parts(t.canon)) > 1
    }


def page_bracket_commas(out: list[Token]) -> tuple[list[bool], set[int], set[int]]:
    """Cached `(bracket_context(out), comma_numbers(out), list_commas(out, True))` per page run."""
    page = PAGE_RUN.get()
    key = ("bracket_commas", token_cache_key(page, out)) if page is not None else None
    if page is not None:
        cached = page.get(key)
        if cached is not None:
            return cached
    inside = lists.bracket_context(out)
    cn = comma_numbers(out)
    lc = list_commas(out, True, inside=inside)
    res = (inside, cn, lc)
    if page is not None:
        page[key] = res
    return res


def bracket_units(out: list[Token]) -> list[set[int]]:
    """The tokens of each number list the page's closed brackets split (`(47,5)` as `47`, `,`, `5`; `(7, 8)`),
    which the page also reads as written outside a bracket: one unit of tokens for each (law
    `bracket_decimal`)."""
    inside, page_cn, page_lc = page_bracket_commas(out)
    units: list[set[int]] = []
    for i in sorted(i for i in page_cn if inside[i]):
        units.append({i})
    for i in sorted(i for i in page_lc if inside[i]):
        lo = i
        while lo > 0 and out[lo - 1].cls == SPACE:
            lo -= 1
        if lo > 0 and out[lo - 1].cls == QTY:
            lo -= 1
        hi = i
        while hi + 1 < len(out) and out[hi + 1].cls == SPACE:
            hi += 1
        if hi + 1 < len(out) and out[hi + 1].cls == QTY:
            hi += 1
        units.append(set(range(lo, hi + 1)))
    merged: list[set[int]] = []
    for u in units:
        if merged and merged[-1] & u:
            merged[-1] |= u
        else:
            merged.append(u)
    return merged


def list_commas(toks: list[Token], closed: bool, *, inside: list[bool] | None = None) -> set[int]:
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


_NOT_PLAIN = frozenset({"sup", "sub", "raised_tail", "mark", "strike"})


def letters(out: list[Token]) -> int:
    """The letters of the output's words that no reading leaves out for free: a letter of a word is a cell of
    its own that costs 1 to leave out or to insert (a raised, marked, struck or enumerator token is read
    apart: it may be a free mark). See `too_long`: a window that takes in the whole unit pays for each
    of them."""
    total = 0
    for t in out:
        if t.cls != WORD or t.markup & _NOT_PLAIN or "strike" in t.markup:
            continue  # struck text is an optional site: no reading pays for leaving it out
        if len(t.marks) == len(t.text) and any("strike" in m for m in t.marks):
            kept = "".join(ch for ch, m in zip(t.text, t.marks, strict=True) if "strike" not in m)
            total += word_letters(kept)
        else:
            total += word_letters(t.text)
    return total


def too_long(a: list[Cell], b: list[Cell], k: int, covered: int) -> bool:
    """Whether the output's `covered` cells that cost to leave out (the non-free cells a window must take in:
    the whole unit, or the cells from the first to the last held cell of a spanning window) cannot be within
    `k` edits of the gold's cells `a`. The bound (docs/scoring/chain.md, "Edit cost bound"): the search prices
    a substitution at one gold cell for one output cell, a swap two for two, a deletion one gold cell, and an
    insertion one output cell at 1 (0 if free, never if exact); so each gold cell accounts for at most one
    output cell and every other cell that is not free costs at least 1: a window's cost is at least
    `covered - len(a)`."""
    # (a cell whose key is several letters, `ß` = `ss`, equals up to 3 cells: it accounts for all)
    reach = sum(min(3, len(c.sym)) if c.kind == "c" and len(c.sym) > 1 else 1 for c in a)
    return equiv.current() is None and covered - reach > k


def ends_on_enumerator(w: Window, out: list[Token]) -> bool:
    """Whether a window ends on the number an `<ol>` item is printed with (law `ol_enumerators`): that number
    is free and may open a window (`2. X`), but a window never ends on a number the page did not write."""
    return 0 <= w.last < len(out) and out[w.last].cls == BULLET


def held_bounds(b: list[Cell], out: list[Token]) -> tuple[int, int] | None:
    """The first and last cell a spanning window must cover, or None when there are none."""
    # (a Mark the page's reading does not make optional, such as a raised run set off by a blank, is text the
    # window covers: laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word)
    held = [i for i, c in enumerate(b) if out[c.tok].cls in (*CONTENT, MARK) and not free_for(PAGE, c)]
    return (held[0], held[-1]) if held else None


def spans_output(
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
        held = held_bounds(b, out)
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


def fold_text(s: str, point: str = WORDS) -> str:
    """The text of `s` as the one reading folds it at `point`: its gold tokens' folded text, a run of space
    tokens as one space, case folded at Words."""
    parts: list[str] = []
    for t in read_gold(s):
        if t.canon.strip():
            parts.append(t.canon)
        elif parts and parts[-1] != " ":
            parts.append(" ")
    text = "".join(parts).strip()
    return fold.fold_case(text) if point == WORDS else text
