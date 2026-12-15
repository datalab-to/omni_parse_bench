"""Raised and lowered runs in the chain's cells: reading a run of superscript or subscript tokens, the blanks
it leaves out, and when a whole line is raised.
"""

import unicodedata


from ...math import katexread
from ...reading import caps, reader
from ..core import Cell, reader_rules
from ...reading.reader import BREAK, MARK, MATH, QTY, SPACE, SYM, WORD, Token
from omni_parse_bench.reading.classes import (
    RAISED_EXPONENT_SIGNS,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
)


_SUP_MINUS, _SUB_MINUS = SIGN_SCRIPT_FORMS["-"]
_SUB_DIGITS = {ch: str(d) for d, ch in enumerate(SUBSCRIPT_DIGITS)} | {_SUB_MINUS: "-"}


def _raised_token(t: Token) -> bool:
    """A token written raised or lowered by markup, inside `<sup>` or `<sub>`. A superscript glyph is
    baseline text here: a gold `⁵` is not `⁵<sup>1</sup>`."""
    return "sup" in t.markup or "sub" in t.markup


_RUN = (WORD, QTY, SYM, SPACE)


def _reread_runs(line: list[Token]) -> list[Token]:
    """Read again each run of plain tokens in a wholly raised line as the text it now is, so the digits
    `₁₂%` become `12%`. The block, line, cell, soft blanks and other markup are kept."""
    result: list[Token] = []
    k = 0
    while k < len(line):
        j = k
        while j < len(line) and line[j].cls in _RUN:
            j += 1
        run = line[k:j]
        if len(run) < 2 or not any(t.cls in (QTY, SYM) for t in run):
            result.extend(line[k : max(j, k + 1)])
            k = max(j, k + 1)
            continue
        base = run[0].start
        at = {t.start - base + off: t for t in run for off in range(len(t.text))}
        fresh = reader.tokenize(
            "".join(t.text for t in run), output=True, rules=reader_rules() - {"comb_runs"}
        )
        # (a glyph exponent reads as its dash Sym and a number that prints the sign again, `⁻`, `⁻¹`: the
        # number's text is one character longer than its place in the line, and what follows is shifted by it)
        placed, shift, prev = [], 0, None
        for f in fresh:
            twice = int(
                f.cls == QTY
                and prev is not None
                and prev.cls == SYM
                and f.text[:1] == prev.text == _SUP_MINUS
            )
            placed.append((f, f.start - shift, f.end - shift - twice, twice))
            shift += twice
            prev = f
        if not all(e - s == len(f.text) - twice and s in at for f, s, e, twice in placed):
            result.extend(run)
        else:
            for f, s, e, _ in placed:
                o = at[s]
                result.append(
                    f.replace(
                        block=o.block,
                        line=o.line,
                        start=base + s,
                        end=base + e,
                        markup=o.markup,
                        cell=o.cell,
                        soft=o.soft and f.cls == SPACE,
                    )
                )
        k = j
    return result


def math_degree_with_unit(tokens: list[Token]) -> list[Token]:
    """Merge a math span ending in a degree sign with a unit letter glued after it (`C`, `F`, `K`), so
    `40°` then `C` reads as `40°C`. Returns `tokens` itself when there is no such pair."""
    out: list[Token] | None = None
    x = 0
    n = len(tokens)
    while x < n:
        t = tokens[x]
        nxt = tokens[x + 1] if x + 1 < n else None
        if (
            t.cls == MATH
            and t.canon.endswith("\u00b0")
            and nxt is not None
            and nxt.cls == WORD
            and nxt.start == t.end
            and nxt.text in ("C", "F", "K")
            and not t.math
        ):
            if out is None:
                out = list(tokens[:x])
            out.append(t.replace(text=t.text + nxt.text, canon=t.canon + nxt.text, end=nxt.end))
            x += 2
            continue
        if out is not None:
            out.append(t)
        x += 1
    return tokens if out is None else out


def wholly_raised_as_baseline(tokens: list[Token]) -> list[Token]:
    """Read each line wholly inside `<sup>` or `<sub>` as baseline text: its tokens lose the markup, and
    its subscript glyphs and raised digits become the plain digits they are. A raised digit (an exponent,
    a subscript, a footnote Mark) counts as raised only beside baseline text on its line, meaning the
    tokens between two Breaks. Returns `tokens` itself when no line is such."""
    out, a, spans = None, 0, []
    n = len(tokens)
    while a < n:
        b = a
        while b < n and tokens[b].cls != BREAK:
            b += 1
        line = tokens[a:b]
        if any("sup" in t.markup or "sub" in t.markup for t in line) and not any(
            t.cls in (WORD, QTY, SYM, MATH, MARK) and t.text and not _raised_token(t) for t in line
        ):
            if out is None:
                out = list(tokens)
            for k in range(a, b):
                t = tokens[k]
                if "sup" not in t.markup and "sub" not in t.markup:
                    continue
                text = "".join(_SUB_DIGITS.get(ch, ch) for ch in t.text)
                cls = QTY if t.cls in (MARK, SYM) and text.isdigit() else t.cls
                out[k] = t.replace(
                    cls=cls,
                    text=text,
                    markup=frozenset(),
                    # (a number the line's text left as it was keeps its canon: `kg⁻¹`'s `¹` is `-1`)
                    canon=text if cls == QTY and (t.cls != QTY or text != t.text) else t.canon,
                )
            spans.append((a, b))
        a = b + 1
    for a, b in reversed(spans):
        out[a:b] = _reread_runs(out[a:b])
    return tokens if out is None else out


def raised_run(text: str) -> bool:
    """A non-empty run of superscript digit glyphs."""
    return bool(text) and all(ch in SUPERSCRIPT_DIGITS for ch in text)


def no_alnum_or_raised(text: str) -> bool:
    """Whether `text` holds no letter, digit or superscript digit glyph."""
    return not any(ch.isalnum() or ch in SUPERSCRIPT_DIGITS for ch in text)


def raised_run_token(t: Token) -> bool:
    """A token that is a raised or lowered run of non-digit characters (`<sup>b</sup>`, `<sub>merge</sub>`,
    `$_{x}$`, `$^{x}$`)."""
    if t.cls == MATH:
        return katexread.is_raised_math_run(t.text)
    if t.cls == MARK:
        # a raised glyph Mark (`‡`) the reader leaves without markup when text follows it
        return (
            bool(t.text)
            and not any(ch.isdigit() or ch in SUPERSCRIPT_DIGITS for ch in t.text)
            and not t.text.startswith("[")
        )
    return (
        t.cls in (WORD, SYM, MARK)
        and bool(t.text)
        and ("sup" in t.markup or "sub" in t.markup)
        and not any(ch.isdigit() or ch in SUPERSCRIPT_DIGITS or ch in SUBSCRIPT_DIGITS for ch in t.text)
    )


def free_raised_blanks(out: list[Cell], tokens: list[Token], cased: bool = True) -> list[Cell]:
    """A blank beside a raised or lowered non-digit run (`Name <sup>b</sup>`, `p<sub>x</sub>`,
    `p$_{x}$`) is free from Cased on and one edit at Text, on either side, in gold or output, so
    the gold's `Name b` and the page's glued run meet. A blank the page leaves out is free to insert;
    the page's own blank is free through `_space_free_context`. A raised digit run is an exponent whose
    blank stays ordinary."""
    res: list[Cell] = []
    seen: dict[int, int] = {}
    # each token is classified once, not once per cell: a long math token has as many cells as characters
    raised_of: dict[int, bool] = {}
    tails: dict[int, object] = {}

    def is_raised_run(t: Token, k: int | None = None) -> bool:
        k = id(t) if k is None else k
        if k not in raised_of:
            raised_of[k] = raised_run_token(t)
        return raised_of[k]

    for x, c in enumerate(out):
        t = tokens[c.tok]
        if c.kind != "s":
            seen[c.tok] = seen.get(c.tok, 0) + 1
            if t.cls == MATH and c.tok not in tails:
                tails[c.tok] = katexread.raised_math_base_len(t.text)
            if (
                t.cls == MATH
                and not (res and res[-1].kind == "s")
                and (base_len := tails[c.tok])
                and seen[c.tok] == base_len + 1
            ):
                # A blank before a run nested in a math span, as before `<sub>H</sub>`.
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        prev = out[x - 1] if x else None
        if is_raised_run(t) and c.kind != "s" and (prev is None or prev.tok != c.tok):
            j = c.tok - 1
            # A run of the same form just before reads as one word. A change of form (raised to lowered)
            # is a token boundary, as plain to raised is.
            form = t.markup & {"sup", "sub"}
            run_before = (
                j >= 0
                and is_raised_run(tokens[j])
                and tokens[j].end == t.start
                and tokens[j].markup & {"sup", "sub"} == form
            )
            glued = (
                j >= 0 and tokens[j].end == t.start and tokens[j].cls not in (SPACE, BREAK) and not run_before
            )
            if glued and not (res and res[-1].kind == "s"):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        res.append(c)
        nxt = out[x + 1] if x + 1 < len(out) else None
        if is_raised_run(t) and c.kind != "s" and nxt is not None and nxt.tok != c.tok and nxt.kind != "s":
            nt = tokens[nxt.tok]
            # A lowered digit after the run joins it.
            if (
                nt.start == t.end
                and nt.cls not in (SPACE, BREAK)
                and not is_raised_run(nt)
                and not ("sub" in nt.markup or "sup" in nt.markup)
            ):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
    return res


def raised_mark_touch(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """An output-only Mark may not touch a superscript digit, as in `⁵<sup>1</sup>`, so it gets no
    free insertion beside it."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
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
    text = t.text
    if t.cls == MATH and (digs := katexread.raised_digits_only(text, caps.MARK_CHARS)) is not None:
        # A math span that is only a raised digit (`Cases$^1$`) counts as the digit's Mark,
        # like `<sup>1</sup>`.
        text = digs
    return (
        text.isdigit()
        and len(text) <= caps.MARK_CHARS
        and prev is not None
        and prev.cls == WORD
        and prev.end == t.start
        and prev.text[-1:].isalpha()
    )


def raised_pair(a: Token, b: Token) -> bool:
    """Whether two touching symbol tokens are glyphs of one raised digit run (`m¹⁰`), which
    `exponents.glyph_marks` reads as one token."""
    return (
        a.cls == SYM
        and b.cls == SYM
        and a.end == b.start
        and bool(a.text)
        and bool(b.text)
        and all(ch in SUPERSCRIPT_DIGITS for ch in a.text + b.text)
    )


def raised_glyph_run(pieces, x: int, i: int, seen: dict | None = None) -> bool:
    """Whether piece `x` belongs to math span `i`, a run of raised non-alphanumeric glyphs set after a
    word, a symbol or a number. The answer is one for all of the span's pieces: with `seen` (a dict the caller
    keeps for the line) it is worked out once for the span, so a span of n pieces costs n, not n squared."""
    if seen is not None and i in seen:
        return seen[i]
    a = x
    while a > 0 and pieces[a - 1][0] == i:
        a -= 1
    b = x
    while b + 1 < len(pieces) and pieces[b + 1][0] == i:
        b += 1
    got = (
        a > 0
        and pieces[a - 1][1].cls in (WORD, SYM, QTY)
        and all(
            p.cls == SPACE or (p.cls == SYM and p.text and no_alnum_or_raised(p.text))
            for _, p in pieces[a : b + 1]
        )
    )
    if seen is not None:
        seen[i] = got
    return got


def rejoined_mark(tokens: list[Token], m: int) -> bool:
    """Whether token `m` is a lone combining mark that the page writes after a blank behind its base
    (`ข ้ า`), so it rejoins that base (see `_combining_blanks`). The blank after the joined cluster is
    then an ordinary blank beside an unspaced script. A mark with no base before it (`ី ម`) keeps its
    charge."""
    return (
        m >= 2
        and tokens[m - 1].cls == SPACE
        and len(tokens[m - 1].text) == 1
        and (
            tokens[m - 2].cls == WORD
            or (
                tokens[m - 2].cls == SYM
                and bool(tokens[m - 2].text)
                and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in tokens[m - 2].text)
            )
        )
        and tokens[m - 2].cell == tokens[m].cell
        and tokens[m - 1].start == tokens[m - 2].end
        and tokens[m].start == tokens[m - 1].end
    )


def mark_runs(out: list[Cell], tokens: list[Token]) -> None:
    """Marks the raised digits on the page. A digit that continues a run of raised digits in the same token
    is `cont`. A raised digit set after a blank is `apart`, so it never matches a gold's plain digit."""
    for x in range(1, len(out)):
        if (
            out[x].kind == "m"
            and out[x].sym.isdigit()
            and not out[x].apart
            and out[x - 1].kind == "m"
            and out[x - 1].sym.isdigit()
            and not out[x - 1].apart
            and out[x - 1].tok == out[x].tok
        ):
            out[x] = out[x]._replace(cont=True)
    for x, c in enumerate(out):
        if (
            c.kind == "m"
            and c.sym.isdigit()
            and not c.apart
            and c.tok > 0
            and tokens[c.tok].cls == MARK
            and tokens[c.tok].text.isdecimal()
            and tokens[c.tok - 1].cls == SPACE
        ):
            out[x] = c._replace(apart=True)


def word_glyph_digits(out: list[Cell], tokens: list[Token], gold: bool, cased: bool) -> None:
    """Reads a lowered or raised digit glyph inside a word (`2SO₂`, `2SO²`) as the word's digit, as the
    page's `<sub>` or `<sup>` digit is. A lowered glyph becomes its plain digit at Cased; a raised glyph
    is the printed form, on the gold and on the page alike (a page that writes `3250m²`
    meets the gold that does)."""
    for x, c in enumerate(out):
        tok = tokens[c.tok]
        if c.kind != "d" or tok.cls not in (WORD, MATH) or (tok.cls == WORD and tok.math):
            continue
        if cased and c.sym in SUBSCRIPT_DIGITS:
            out[x] = c._replace(sym=str(SUBSCRIPT_DIGITS.index(c.sym)), kind="z")
        elif c.sym in SUPERSCRIPT_DIGITS:
            out[x] = c._replace(kind="g")


def raised_run_tails(out: list[Cell], tokens: list[Token], gold: bool) -> None:
    """The output's raised runs are one atom (law `raised-run-whole`): each cell after the first of a run, in
    `<sup>`, as superscript glyphs or as a caret exponent, is a `tail`, free to insert only with the whole
    run, so a gold's `x²` is not found in `x²³`, `x<sup>23</sup>` or `x^2x`; and the search stops no insertion
    before a tail, so a gold's `e^x` is not found in `e^qx` (the head `q` alone is no free insertion)."""
    if gold:
        return
    for x in range(1, len(out)):
        c, p = out[x], out[x - 1]
        # a blank is the layout beside the run (`<sup>b</sup>One` reads `b One`), never a character of it
        if c.tail or c.kind == "s" or c.tok >= len(tokens):
            continue
        t = tokens[c.tok]
        same_mark = p.tok == c.tok and p.kind != "s" and t.cls in (MARK, WORD) and "sup" in t.markup
        glyphs = p.kind == "d" and c.kind == "d" and p.up and c.up and not c.start
        if same_mark or glyphs:
            out[x] = c._replace(tail=True)


def raised_run_inside_text(out: list[Cell], tokens: list[Token], gold: bool) -> None:
    """The output's raised run set between a word and a letter, digit or sign with no blank (`e^q-x`, `e^7-x`)
    is no footnote mark: it is inside the text, so it is no free insertion (a mark inside a word costs one, as
    a raised digit does in `sup_digits`) and `e^-x` is not found in `e^q-x`."""
    if gold:
        return

    def raised(t: Token) -> bool:
        return (
            "sup" in t.markup
            or "sub" in t.markup
            or (t.cls in (SYM, MARK) and bool(t.text) and all(ch in SUPERSCRIPT_DIGITS for ch in t.text))
        )

    for x, c in enumerate(out):
        if not c.free or c.kind == "s" or c.tok < 1 or c.tok + 1 >= len(tokens):
            continue
        t, prev, nxt = tokens[c.tok], tokens[c.tok - 1], tokens[c.tok + 1]
        if (
            raised(t)
            and t.cls in (WORD, MARK, QTY, SYM)
            and prev.cls in (WORD, QTY)
            and prev.end == t.start
            and not raised(prev)
            and nxt.start == t.end
            and not raised(nxt)
            and nxt.text[:1]
            and (
                nxt.text[:1].isalnum()
                or nxt.text[:1] in RAISED_EXPONENT_SIGNS
                or (nxt.text[:1] == "-" and len(prev.text) == 1 and prev.text.isalpha() and "sup" in t.markup)
            )
        ):
            out[x] = c._replace(free=False)


def raised_word_edges(out: list[Cell], tokens: list[Token], gold: bool) -> None:
    """A raised run is a letter at a word edge (law `raised-run-whole`): `cat` is not found in `cats`. A
    raised glyph or `<sup>` run that a word continues with no blank (`x²y`) ends no window, and the cell
    that continues it starts none, so a gold `x²` is not found in `x²y`."""
    if gold:
        return
    for x in range(len(out) - 1):
        c, n = out[x], out[x + 1]
        if not c.end or n.tok <= c.tok or n.tok >= len(tokens) or c.tok >= len(tokens):
            continue
        t, u = tokens[c.tok], tokens[n.tok]
        raised = (
            t.cls == MARK
            or "sup" in t.markup
            or (
                t.cls in (SYM, QTY)
                and t.text
                and all(ch in SUPERSCRIPT_DIGITS or ch == _SUP_MINUS for ch in t.text)
            )
        )
        if raised and u.cls == WORD and u.start == t.end and n.sym[:1].isalpha():
            out[x] = c._replace(end=False)
            out[x + 1] = n._replace(start=False)
