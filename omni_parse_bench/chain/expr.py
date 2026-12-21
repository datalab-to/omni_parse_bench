"""Whole-expression boundary checks and per-cell script forms for math claims
(`docs/scoring/present-latex.md`, `docs/scoring/laws.md`)."""

from collections.abc import Sequence

from ..reading import classes
from ..reading.reader import QTY, SPACE, SYM, WORD, Token
from .align import cells
from .core import CASED, Window
from .readings import CLOSE_SITE, OPEN_SITE, struck_sites, struck_term_signs


def _chunks(seen: str):
    """`seen` as `(optional?, forms)` pieces: the forms between the site marks, and those outside them."""
    inside, here = False, []
    for ch in seen:
        if ch == OPEN_SITE or ch == CLOSE_SITE:
            if here:
                yield inside, "".join(here)
            inside, here = ch == OPEN_SITE, []
        else:
            here.append(ch)
    if here:
        yield inside, "".join(here)


def forms_meet(seen: str, wanted: str) -> bool:
    """Whether the forms `wanted` are the forms `seen` holds, where an optional character (between `OPEN_SITE`
    and `CLOSE_SITE`) is read with its own forms or left out: a struck `x` is never another form."""
    reach = {0}
    for site, forms in _chunks(seen):
        nxt = set(reach) if site else set()
        nxt |= {i + len(forms) for i in reach if wanted.startswith(forms, i)}
        reach = nxt
    return len(wanted) in reach


def _drawn_marks(t: Token) -> list[frozenset[str]]:
    """The marks of each non-blank character of `t`, as the page draws it."""
    if len(t.marks) != len(t.text):
        return []
    return [m for ch, m in zip(t.text, t.marks, strict=True) if not classes.is_blank(ch)]


def script_forms(
    tokens: Sequence[Token],
    *,
    gold: bool = False,
    optional: frozenset[int] = frozenset(),
    sites: bool = False,
) -> str:
    """Per-cell script forms (`u` raised, `d` lowered, `-` on the line, `/` row break) via `chain.cells`."""
    out: list[str] = []
    drawn: dict[int, list[frozenset[str]]] = {}
    at: dict[int, int] = {}
    for c in cells(tokens, CASED, gold=gold):
        if c.kind == "b" or (tokens[c.tok].cls == SPACE and tokens[c.tok].canon == classes.BREAK):
            tok = tokens[c.tok]
            if tok.math or (c.tok > 0 and tokens[c.tok - 1].block != tok.block):
                out.append("/")  # (a row break the maths draws, or the edge of a block)
            continue
        if c.kind == "s" or c.kind == "w":
            continue
        tok = tokens[c.tok]
        if c.tok not in drawn:
            drawn[c.tok], at[c.tok] = _drawn_marks(tok), 0
        marks = drawn[c.tok][at[c.tok]] if at[c.tok] < len(drawn[c.tok]) else frozenset()
        at[c.tok] += 1
        # A cell's form is how the page draws it: maths-font bold, script level, and stacked scripts.
        bold = classes.BOLD_MATH_MARKUP <= marks
        up, low = c.up or "sup" in tok.markup, c.low or "sub" in tok.markup
        form = (
            ("B" if bold else "")
            + ("x" if up and low else "u" if up else "d" if low else "-")
            + ("s" if classes.STACKED_MARKUP in marks else "")
        )
        if sites and (c.struck or c.tok in optional):
            out.append(f"{OPEN_SITE}{form}{CLOSE_SITE}")
        else:
            out.append(form)
    return "".join(out)


def _glued_operand(t: Token) -> bool:
    """Whether a token written right against an expression belongs to it: a word, a number, a prime, or an
    arithmetic operator; a relation ends the expression. A character of Han or kana is a word edge."""
    if t.cls == WORD and t.script:
        return False
    prime = t.cls == SYM and t.canon in classes.MATH_PRIMES
    return t.cls in (WORD, QTY) or _arithmetic(t) or prime


def _product_dot(out: Sequence[Token], j: int, step: int) -> bool:
    """Whether token `j`, left of an edge, is a point between two letters (`a.x`): a product, not a stop."""
    if step > 0 or out[j].cls != SYM or out[j].canon not in classes.PRODUCT_DOTS:
        return False
    return j > 0 and out[j - 1].cls == WORD and out[j - 1].end == out[j].start


def _stroke(out: Sequence[Token], i: int, step: int) -> bool:
    """Whether the first content token from `i` going `step` is a vertical bar."""
    while 0 <= i < len(out) and out[i].cls == SPACE:
        i += step
    return 0 <= i < len(out) and out[i].cls == SYM and out[i].canon == classes.VERTICAL_BAR


def _inside_a_double_stroke(out: Sequence[Token], w: Window) -> bool:
    """Whether a window that starts and ends on a vertical bar has a vertical bar on each side."""
    return (
        out[w.first].canon == classes.VERTICAL_BAR
        and out[w.last].canon == classes.VERTICAL_BAR
        and _stroke(out, w.first - 1, -1)
        and _stroke(out, w.last + 1, 1)
    )


def _sign(t: Token) -> bool:
    """Whether a token is an operator sign (a math symbol, or the slash)."""
    return t.cls == SYM and (classes.is_category(t.canon[:1], "Sm") or t.canon in classes.SLASHES)


def _arithmetic(t: Token) -> bool:
    """Whether a token is an arithmetic operator (a relation ends an expression, a `+` continues it)."""
    return t.cls == SYM and (t.canon[:1] in classes.MATH_CONTINUES or t.canon in classes.SLASHES)


def _dangling(out: Sequence[Token], j: int, step: int) -> bool:
    """Whether nothing but blanks stands past token `j` in its block going `step`: an operator there has no
    operand to continue the expression with (`+` of `n+\\alpha+` once the struck `q` is gone)."""
    if out[j].canon in classes.MATH_POSTFIX:
        return False  # (a postfix sign needs no operand after it)
    k = j + step
    while 0 <= k < len(out) and out[k].block == out[j].block:
        if out[k].cls != SPACE:
            return False
        k += step
    return True


def _row_edge(out: Sequence[Token], i: int) -> bool:
    return 0 <= i < len(out) and out[i].cls == SPACE and out[i].canon == classes.BREAK


def _unwidthed(t: Token) -> bool:
    return t.cls == SPACE and t.start == t.end


def _blank_of_the_maths(t: Token, *, gap: bool = True) -> bool:
    """Whether `t` is a blank TeX sets after a window: it has no width in the page's text, or it is the tail
    of a math span (its trailing edge), and draws nothing."""
    tail = t.math and t.canon == classes.SPACE_CHAR and (gap or classes.PAGEGAP_MARKUP not in t.markup)
    return t.cls == SPACE and (t.start == t.end or tail)


def _crosses_a_row_edge_mid_row(out: Sequence[Token], w: Window, last: int) -> bool:
    """Whether a window that holds a row edge starts or ends inside a row of its span: a claim of several
    rows is of whole rows, and the cells it leaves out of its first or last row are no row of it."""
    if not any(_row_edge(out, i) for i in range(w.first, last + 1)):
        return False
    before, after = w.first - 1, last + 1
    while before >= 0 and _blank_of_the_maths(out[before], gap=False):
        before -= 1  # (a blank TeX sets, before a fraction or after a script, draws nothing: look past it)
    while after < len(out) and _blank_of_the_maths(out[after]):
        after += 1
    # (a fence that opens the page, `(` of a matrix or `{` of cases, is no cell of a row)
    starts = before < 0 or _row_edge(out, before) or (out[before].cls == SYM and out[before].start == 0)
    ends = after >= len(out) or _row_edge(out, after)
    return not (starts and ends)


def _inside_the_script_before(out: Sequence[Token], i: int) -> bool:
    """Whether `out[i]` is written in the raised or lowered run that `out[i - 1]` is in, or one level deeper
    (the `(k)` of `a_{b^{(k)}}`): it has every script mark of the token before it."""
    marks = classes.SCRIPT_MARKUP
    before = out[i - 1].markup & (marks | {classes.STACKED_MARKUP})
    here = out[i].markup & (marks | {classes.STACKED_MARKUP})
    return bool(before & marks) and before <= here


def _extend_window_scripts(out: Sequence[Token], w: Window) -> tuple[int, int]:
    """Extend window `w` to include any raised/lowered runs glued to either edge (`C_i^T`, `^{[8]}Zr`)."""
    last = w.last
    while True:
        nxt = last + 1
        while (
            nxt < len(out)
            and out[nxt].cls == SPACE
            and out[nxt].math
            and classes.PAGEGAP_MARKUP not in out[nxt].markup
        ):
            nxt += 1  # (the blank TeX sets after a fraction stands between it and its script)
        if not (
            nxt < len(out)
            and (
                classes.OPT_MARK_MARKUP in out[nxt].markup
                or out[nxt].markup & classes.SCRIPT_MARKUP
                or _inside_the_script_before(out, nxt)
            )
            and out[nxt - 1].end == out[nxt].start
        ):
            break
        last = nxt
    first = w.first
    while (
        first > 0
        and (
            classes.OPT_MARK_MARKUP in out[first - 1].markup
            or out[first - 1].markup & classes.SCRIPT_MARKUP
        )
        and out[first - 1].end == out[first].start
    ):
        first -= 1
    return first, last


def _word_hyphen(out: Sequence[Token], edge: int, j: int, step: int) -> bool:
    """Whether token `j`, glued to the maths at `edge`, is a hyphen of the text that joins the expression to a word
    glued on its far side (`$k$-means`, `$n$-dimensional`, `non-$x$`): a compound, not a sign or an operator."""
    k = j + step
    return (
        out[edge].math
        and not out[j].math
        and out[j].cls == SYM
        and out[j].canon in classes.HYPHENS
        and 0 <= k < len(out)
        and not out[k].math
        and out[k].cls == WORD
        and min(out[j].end, out[k].end) == max(out[j].start, out[k].start)
        and min(out[edge].end, out[j].end) == max(out[edge].start, out[j].start)
    )


def _edges_bounded(out: Sequence[Token], first: int, last: int) -> bool:
    """Whether no operand, operator, or matrix-cell seam continues the expression past `first..last`."""
    barred = any(out[i].canon == classes.VERTICAL_BAR for i in range(first, last + 1))
    for edge, step in ((first, -1), (last, 1)):
        j = edge + step
        blanks = False
        skip = (lambda t: _blank_of_the_maths(t, gap=False)) if step > 0 else _unwidthed
        while 0 <= j < len(out) and skip(out[j]):
            j, blanks = j + step, True  # (a blank TeX sets has no width in the page's text)
        if not 0 <= j < len(out) or out[j].block != out[edge].block:
            continue
        if out[j].cls == SPACE and out[j].canon == classes.MATH_CELL_SEAM:
            return False  # (a cell of a matrix row is no equation of its own: the row is the unit)
        left, right = sorted((edge, j))
        if blanks:
            delimiter = (barred and out[j].canon == classes.VERTICAL_BAR) or _dangling(out, j, step)
            if (_arithmetic(out[j]) and not delimiter) or (
                step < 0 and _sign(out[edge]) and out[j].cls in (WORD, QTY)
            ):
                return False  # (a leading sign after an operand is the binary one)
        elif _word_hyphen(out, edge, j, step):
            continue  # (`$k$-means`, `non-$x$`: a hyphen outside the maths joins it to a word, no sign of it)
        elif out[left].end == out[right].start and (
            (_glued_operand(out[j]) and not (barred and out[j].canon == classes.VERTICAL_BAR))
            or _product_dot(out, j, step)
        ):
            return False
    return True


def whole_expression(out: Sequence[Token], w: Window, gold: Sequence[Token]) -> bool:
    """Whether a window is a whole expression: matching script forms, whole matrix rows, distinct norm bars,
    and no operand or sign written against either edge (`x+1=0` is not in `-x+1=0`, `a=b` is not in
    `$a=b + c$`)."""
    first, last = _extend_window_scripts(out, w)
    struck = struck_sites(out)
    while first - 1 in struck:
        first -= 1  # (a struck term the match skipped, and its sign, are inside the expression's edge)
    while last + 1 in struck:
        last += 1
    window = out[first : last + 1]
    wanted = script_forms(gold, gold=True)
    if script_forms(window, gold=False) != wanted:
        seen = script_forms(
            window, gold=False, optional=frozenset(struck_term_signs(window)), sites=True
        )
        if not forms_meet(seen, wanted):
            return False  # (a raised letter is no lowered one, nor one on the line: `2^x` is not `2_x`)
    if _crosses_a_row_edge_mid_row(out, w, last):
        return False  # (the rows of a matrix are whole: `b \\ c` is no part of `a & b \\ c & d`)
    if _inside_a_double_stroke(out, w):
        return False  # (`|x|` is no part of `||x||`: a single bar is distinct from the double one)
    return _edges_bounded(out, first, last)
