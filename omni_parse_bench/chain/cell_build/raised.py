"""Raised and lowered runs in the chain's cells: reading a run of superscript or subscript tokens, the blanks
it leaves out, and when a whole line is raised.
"""

from ...reading import caps
from ..core import PAIR_SPAN
from .cell import CellKind, cell_as, Cell
from .roles import inside_word
from ...reading.reader import MARK, QTY, SPACE, SYM, WORD, Token
from omni_parse_bench.reading.classes import (
    SCRIPT_MARKUP,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    is_combining_mark,
)
from omni_parse_bench.reading import ucd


_SUP_MINUS, _SUB_MINUS = SIGN_SCRIPT_FORMS["-"]


def wholly_raised_as_baseline(tokens: list[Token]) -> list[Token]:
    """Reader already normalizes wholly-raised lines; kept as a no-op entry for readings.py."""
    return tokens


def drawn_script_digit(t: Token, k: int) -> bool:
    """Whether character `k` of `t` is a digit the page draws raised or lowered, however written: a script
    glyph (`²`, `₂`) or a digit marked raised or lowered (`<sup>2</sup>`, `$^2$`)."""
    return (
        -len(t.text) <= k < len(t.text)
        and len(t.marks) == len(t.text) == len(t.canon)
        and bool(t.marks[k] & SCRIPT_MARKUP)
        and ucd.isdecimal(t.canon[k])
    )


def raised_run(text: str) -> bool:
    """A non-empty run of superscript digit glyphs."""
    return bool(text) and all(ch in SUPERSCRIPT_DIGITS for ch in text)


def no_alnum_or_raised(text: str) -> bool:
    """Whether `text` holds no letter, digit or superscript digit glyph."""
    return not any(ucd.isalnum(ch) or ch in SUPERSCRIPT_DIGITS for ch in text)


def raised_mark_touch(
    out: list[Cell], tokens: list[Token], gold: bool, *, space_charged: bool = True
) -> None:
    """reader.md (marks_compared): output-only Mark may not touch a superscript digit (`⁵<sup>1</sup>`),
    no free insertion beside it."""
    if not gold and space_charged:
        for x, c in enumerate(out):
            if c.kind == "m" and c.free and c.tok > 0:
                t = tokens[c.tok]
                prev = tokens[c.tok - 1]
                nxt = tokens[c.tok + 1] if c.tok + 1 < len(tokens) else None
                if (prev.cls == MARK and prev.end == t.start and prev.text in tuple(SUPERSCRIPT_DIGITS)) or (
                    nxt is not None
                    and nxt.cls == MARK
                    and nxt.start == t.end
                    and nxt.text in tuple(SUPERSCRIPT_DIGITS)
                ):
                    out[x] = c._replace(free=False, glue=True)
            elif (
                c.kind == "m"
                and not c.apart
                and tokens[c.tok].cls == MARK
                and c.sym in SUPERSCRIPT_DIGITS
                and (
                    (
                        c.tok + 1 < len(tokens)
                        and tokens[c.tok + 1].cls == MARK
                        and tokens[c.tok + 1].start == tokens[c.tok].end
                    )
                    or (
                        c.tok > 0
                        and tokens[c.tok - 1].cls == MARK
                        and tokens[c.tok - 1].end == tokens[c.tok].start
                    )
                )
            ):
                # A superscript digit with a Mark touching it is not a gold's superscript digit, so it never
                # matches one.
                out[x] = c._replace(apart=True)


def sup_digits(tokens: list[Token], i: int) -> bool:
    """A mark of one to three digits written right after a letter (`m<sup>2</sup>`, `Leng<sup>1</sup>`)."""
    t = tokens[i]
    prev = tokens[i - 1] if i else None
    text = t.canon
    return (
        ucd.isdigit(text)
        and len(text) <= caps.MARK_CHARS
        and prev is not None
        and prev.cls == WORD
        and prev.end == t.start
        # Kept char test: distinguishes a letter-ending word (`m<sup>2</sup>`, `Leng<sup>1</sup>`)
        # from a digit-ending code word (`A1<sup>2</sup>`, where `<sup>2</sup>` follows a digit).
        and ucd.isalpha(prev.text[-1:])
    )


def raised_pair(a: Token, b: Token) -> bool:
    """Whether two touching symbol tokens are glyphs of one raised digit run (`m¹⁰`), which
    `exponents.glyph_marks` reads as one token."""
    return (
        a.cls == SYM
        and b.cls == SYM
        and a.end == b.start
        and bool(a.canon)
        and bool(b.canon)
        and all(ch in SUPERSCRIPT_DIGITS for ch in a.canon + b.canon)
    )


def rejoined_mark(tokens: list[Token], m: int) -> bool:
    """Whether token `m` is a lone combining mark that the page writes after a blank behind its base
    (`ข ้ า`), so it rejoins that base (see `_combining_blanks`). The blank after the joined cluster is
    then an ordinary blank beside an unspaced script. A mark with no base before it (`ី ម`) keeps its
    charge."""
    return (
        m >= PAIR_SPAN
        and tokens[m - 1].cls == SPACE
        and len(tokens[m - 1].text) == 1
        and (
            tokens[m - PAIR_SPAN].cls == WORD
            or (
                tokens[m - PAIR_SPAN].cls == SYM
                and bool(tokens[m - 2].text)
                and all(is_combining_mark(ch) for ch in tokens[m - 2].text)
            )
        )
        and tokens[m - PAIR_SPAN].cell == tokens[m].cell
        and tokens[m - 1].start == tokens[m - PAIR_SPAN].end
        and tokens[m].start == tokens[m - 1].end
    )


def mark_runs(out: list[Cell], tokens: list[Token]) -> None:
    """Marks the raised digits on the page. A digit that continues a run of raised digits in the same token
    is `cont`. A raised digit set after a blank is `apart`, so it never matches a gold's plain digit."""
    for x in range(1, len(out)):
        if (
            out[x].kind == "m"
            and ucd.isdigit(out[x].sym)
            and not out[x].apart
            and out[x - 1].kind == "m"
            and ucd.isdigit(out[x - 1].sym)
            and not out[x - 1].apart
            and out[x - 1].tok == out[x].tok
        ):
            out[x] = out[x]._replace(cont=True)
    for x, c in enumerate(out):
        if (
            c.kind == "m"
            and ucd.isdigit(c.sym)
            and not c.apart
            and c.tok > 0
            and tokens[c.tok].cls == MARK
            and ucd.isdecimal(tokens[c.tok].text)
            and tokens[c.tok - 1].cls == SPACE
            and not inside_word(tokens, c.tok)  # glued before a letter or digit it is that token's own digit
        ):
            out[x] = c._replace(apart=True)


def word_glyph_digits(out: list[Cell], tokens: list[Token], cased: bool) -> None:
    """Reads a lowered or raised digit glyph inside a word (`2SO₂`, `2SO²`) as the word's digit, as the
    page's `<sub>` or `<sup>` digit is. A lowered glyph is a lowered digit cell of the word, keeping its glyph
    (the Words key folds it); a raised glyph is the printed form, on the gold and on the page alike (a page
    that writes `3250m²` meets the gold that does)."""
    for x, c in enumerate(out):
        tok = tokens[c.tok]
        if c.kind != "d" or tok.cls != WORD or tok.math:
            continue
        if cased and c.sym in SUBSCRIPT_DIGITS:
            out[x] = cell_as(c, CellKind.LOW)
        elif c.sym in SUPERSCRIPT_DIGITS:
            out[x] = cell_as(c, CellKind.GLYPH)


def raised_run_tails(out: list[Cell], tokens: list[Token]) -> None:
    """The output's raised runs are one atom (law `raised-run-whole`): each cell after the first of a run, in
    `<sup>`, as superscript glyphs or as a caret exponent, is a `tail`, free to insert only with the whole
    run, so a gold's `x²` is not found in `x²³`, `x<sup>23</sup>` or `x^2x`; and the search stops no insertion
    before a tail, so a gold's `e^x` is not found in `e^qx` (the head `q` alone is no free insertion)."""
    for x in range(1, len(out)):
        c, p = out[x], out[x - 1]
        # a blank is the layout beside the run (`<sup>b</sup>One` reads `b One`), never a character of it
        if c.tail or c.kind == "s" or c.tok >= len(tokens):
            continue
        t = tokens[c.tok]
        same_mark = p.tok == c.tok and p.kind != "s" and t.cls in (MARK, WORD, QTY) and "sup" in t.markup
        glyphs = p.kind == "d" and c.kind == "d" and p.up and c.up and not c.start
        if p.tok == c.tok and p.kind == c.kind == "g" and (t.cls == SYM or "sup" in t.markup):
            glyphs = True  # at Cased a glyph run keeps its form (`g` cells): one atom as under Words
        if same_mark or glyphs:
            out[x] = c._replace(tail=True)
