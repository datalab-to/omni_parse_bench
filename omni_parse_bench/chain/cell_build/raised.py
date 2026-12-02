"""Raised and lowered runs in the chain's cells: reading a run of superscript or subscript tokens, the blanks
it leaves out, and when a whole line is raised.
"""

from __future__ import annotations

import dataclasses
import unicodedata

import regex

from ...reading import reader
from ..core import _SUBSCRIPTS, _SUPERSCRIPTS, Cell, reader_rules
from ...reading.reader import BREAK, MARK, MATH, QTY, SPACE, SYM, WORD, Token


_SUB_DIGITS = {ch: str(d) for d, ch in enumerate(_SUBSCRIPTS)} | {"\u208b": "-"}


def _raised_token(t: Token) -> bool:
    """A token written raised or lowered by markup: inside `<sup>`/`<sub>`. A superscript glyph is baseline
    text here (grid1 L4: a gold `⁵` is not `⁵<sup>1</sup>`)."""
    return "sup" in t.markup or "sub" in t.markup


_RUN = (WORD, QTY, SYM, SPACE)


def _reread_runs(line: list[Token]) -> list[Token]:
    """The digits of a wholly raised line were read one by one (`₁₂%`); read each run of plain tokens of it
    again as the text it now is (`12%`), keeping the block, line, cell, soft blanks and the other markup."""
    result: list[Token] = []
    k = 0
    while k < len(line):
        j = k
        while j < len(line) and line[j].cls in _RUN:
            j += 1
        run = line[k:j]
        if len(run) < 2 or not any(t.cls in (QTY, SYM) for t in run):
            result.extend(line[k:max(j, k + 1)])
            k = max(j, k + 1)
            continue
        base = run[0].start
        at = {t.start - base + off: t for t in run for off in range(len(t.text))}
        fresh = reader.tokenize("".join(t.text for t in run), output=True, rules=reader_rules())
        if not all(f.end - f.start == len(f.text) and f.start in at for f in fresh):
            result.extend(run)
        else:
            for f in fresh:
                o = at[f.start]
                result.append(dataclasses.replace(
                    f, block=o.block, line=o.line, start=base + f.start, end=base + f.end,
                    markup=o.markup, cell=o.cell, soft=o.soft and f.cls == SPACE,
                ))
        k = j
    return result


def math_degree_with_unit(tokens: list[Token]) -> list[Token]:
    """A math span that ends in a degree sign (`\\( 40^{\\circ} \\)`) with a unit letter glued after it (`C`,
    `F`) reads as the one span `40°C` that the plain form reads as (: one form). Returns `tokens` itself
    when there is none."""
    out: list[Token] | None = None
    x = 0
    n = len(tokens)
    while x < n:
        t = tokens[x]
        nxt = tokens[x + 1] if x + 1 < n else None
        if (
            t.cls == MATH and t.canon.endswith("\u00b0") and nxt is not None and nxt.cls == WORD
            and nxt.start == t.end and nxt.text in ("C", "F", "K") and not t.math
        ):
            if out is None:
                out = list(tokens[:x])
            out.append(dataclasses.replace(t, text=t.text + nxt.text, canon=t.canon + nxt.text, end=nxt.end))
            x += 2
            continue
        if out is not None:
            out.append(t)
        x += 1
    return tokens if out is None else out


_MATH_LETTER_EXPONENT = regex.compile(
    r"(?:\$\s*(?P<a>\\[A-Za-z]+|\p{L})\s*\^\s*\{?\s*(?P<d>\d{1,3})\s*\}?\s*\$"
    r"|\\\(\s*(?P<b>\\[A-Za-z]+|\p{L})\s*\^\s*\{?\s*(?P<e>\d{1,3})\s*\}?\s*\\\))"
)


def math_letter_exponent(tokens: list[Token]) -> list[Token]:
    """A math span that is only a letter with a raised digit (`$x^2$`, `$\\chi^{2}$`) reads as the letter and
    the span of its digit (`x$^2$`), which a gold's glued digit (`x2`) meets as it meets `x<sup>2</sup>`. An
    operator beside the operand still makes it an exponent, as it does for `x$^2$`. Returns `tokens` itself
    when there is none."""
    from ...math import mathread

    out: list[Token] | None = None
    for x, t in enumerate(tokens):
        m = _MATH_LETTER_EXPONENT.fullmatch(t.text) if t.cls == MATH else None
        if m is None:
            if out is not None:
                out.append(t)
            continue
        base = m["a"] or m["b"]
        digits = m["d"] or m["e"]
        letter = mathread.reading(f"${base}$") if base.startswith("\\") else base
        if out is None:
            out = list(tokens[:x])
        at = t.start + (1 if t.text.startswith("$") else 2)
        out.append(dataclasses.replace(t, cls=WORD, text=letter, canon=letter, end=at))
        out.append(dataclasses.replace(t, text=f"$^{digits}$", canon=digits, start=at))
    return tokens if out is None else out


def wholly_raised_as_baseline(tokens: list[Token]) -> list[Token]:
    """a raised or lowered digit counts as raised (an exponent, a subscript, a footnote Mark)
    only next to baseline text on its line (the tokens between two Breaks). A line wholly inside `<sup>` or
    `<sub>` reads as baseline text: its tokens lose the markup, its subscript glyphs and lone raised digits
    read as the digits they are. Returns `tokens` itself when no line is such."""
    out, a, spans = None, 0, []
    n = len(tokens)
    while a < n:
        b = a
        while b < n and tokens[b].cls != BREAK:
            b += 1
        line = tokens[a:b]
        if (
            any("sup" in t.markup or "sub" in t.markup for t in line)
            and not any(
                t.cls in (WORD, QTY, SYM, MATH, MARK) and t.text and not _raised_token(t) for t in line
            )
        ):
            if out is None:
                out = list(tokens)
            for k in range(a, b):
                t = tokens[k]
                if "sup" not in t.markup and "sub" not in t.markup:
                    continue
                text = "".join(_SUB_DIGITS.get(ch, ch) for ch in t.text)
                cls = QTY if t.cls in (MARK, SYM) and text.isdigit() else t.cls
                out[k] = dataclasses.replace(
                    t, cls=cls, text=text, canon=text if cls == QTY else t.canon, markup=frozenset(),
                )
            spans.append((a, b))
        a = b + 1
    for a, b in reversed(spans):
        out[a:b] = _reread_runs(out[a:b])
    return tokens if out is None else out


def _raised_run(text: str) -> bool:
    """A non-empty run of superscript digit glyphs."""
    return bool(text) and all(ch in _SUPERSCRIPTS for ch in text)


def _no_alnum_or_raised(text: str) -> bool:
    """Whether `text` holds no letter, digit or superscript digit glyph."""
    return not any(ch.isalnum() or ch in _SUPERSCRIPTS for ch in text)


_RAISED_MATH = regex.compile(r"\$[_^](?:\{(?![\d\s-])[^$]*\}|[^\d{}$\\])\$")


# a base then a lowered or raised NON-digit run (`$p_{H_2}$`): the run starts after the base's letters
_RAISED_MATH_TAIL = regex.compile(r"\$([^\s_^{}$\\]+)[_^](?:\{(?![\d\s-])[^$]*\}|[^\d{}$\\])\$")


def _raised_run_token(t: Token) -> bool:
    """A token that is a raised or lowered run of NON-digit characters (`<sup>b</sup>`, `<sub>merge</sub>`,
    `$_{x}$`, `$^{x}$`)."""
    if t.cls == MATH:
        return bool(_RAISED_MATH.fullmatch(t.text))
    if t.cls == MARK:
        # a raised glyph Mark (`‡`) the reader leaves without markup when text follows it
        return (
            bool(t.text) and not any(ch.isdigit() or ch in _SUPERSCRIPTS for ch in t.text)
            and not t.text.startswith("[")
        )
    return (
        t.cls in (WORD, SYM, MARK) and bool(t.text) and ("sup" in t.markup or "sub" in t.markup)
        and not any(ch.isdigit() or ch in _SUPERSCRIPTS or ch in _SUBSCRIPTS for ch in t.text)
    )


def _free_raised_blanks(out: list[Cell], tokens: list[Token], cased: bool = True) -> list[Cell]:
    """a blank beside a raised or lowered NON-digit run (`Name <sup>b</sup>`,
    `p<sub>x</sub>`, `p$_{x}$`) is free from Cased on, one edit at Text, either side, gold or
    output: the gold's `Name b` and the page's glued run meet. The cell for the blank the page leaves out is
    free to insert; the page's own blank is free by `_space_free_context`. A raised DIGIT run is an exponent
    whose blank stays ordinary."""
    res: list[Cell] = []
    seen: dict[int, int] = {}
    for x, c in enumerate(out):
        t = tokens[c.tok]
        if c.kind != "s":
            seen[c.tok] = seen.get(c.tok, 0) + 1
            if (
                t.cls == MATH and not (res and res[-1].kind == "s")
                and (m := _RAISED_MATH_TAIL.fullmatch(t.text)) and seen[c.tok] == len(m[1]) + 1
            ):
                # (nested runs): the blank before the run inside a math span, as before `<sub>H</sub>`
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        prev = out[x - 1] if x else None
        if _raised_run_token(t) and c.kind != "s" and (prev is None or prev.tok != c.tok):
            j = c.tok - 1
            # a run of the same form just before reads as one word; one of the other form (raised to lowered)
            # is a form boundary, a token boundary like plain to raised
            form = t.markup & {"sup", "sub"}
            run_before = (
                j >= 0 and _raised_run_token(tokens[j]) and tokens[j].end == t.start
                and tokens[j].markup & {"sup", "sub"} == form
            )
            glued = (
                j >= 0 and tokens[j].end == t.start and tokens[j].cls not in (SPACE, BREAK) and not run_before
            )
            if glued and not (res and res[-1].kind == "s"):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
        res.append(c)
        nxt = out[x + 1] if x + 1 < len(out) else None
        if (
            _raised_run_token(t) and c.kind != "s" and nxt is not None and nxt.tok != c.tok
            and nxt.kind != "s"
        ):
            nt = tokens[nxt.tok]
            # a lowered digit after the run joins it
            if (
                nt.start == t.end and nt.cls not in (SPACE, BREAK) and not _raised_run_token(nt)
                and not ("sub" in nt.markup or "sup" in nt.markup)
            ):
                res.append(Cell(" ", "s", c.tok, False, False, True, c.group, role=0 if cased else 1))
    return res


def _raised_mark_touch(out: list[Cell], tokens: list[Token], gold: bool, rules: frozenset[str]) -> None:
    """grid1 L4: an output-only Mark may not touch a superscript digit."""
    if not gold and "space_charged" in rules and "quantity_spec" in rules:
        # grid1 L4: an output-only Mark may not touch a superscript digit (`⁵<sup>1</sup>`): no free insertion
        # beside it
        for x, c in enumerate(out):
            if c.kind == "m" and c.free and c.tok > 0:
                t = tokens[c.tok]
                prev = tokens[c.tok - 1]
                nxt = tokens[c.tok + 1] if c.tok + 1 < len(tokens) else None
                if (
                    (prev.cls == MARK and prev.end == t.start and prev.text in tuple(_SUPERSCRIPTS))
                    or (
                        nxt is not None and nxt.cls == MARK and nxt.start == t.end
                        and nxt.text in tuple(_SUPERSCRIPTS)
                    )
                ):
                    out[x] = c._replace(free=False, glue=True)
            elif c.kind == "m" and c.sym in _SUPERSCRIPTS and (
                (
                    c.tok + 1 < len(tokens) and tokens[c.tok + 1].cls == MARK
                    and tokens[c.tok + 1].start == tokens[c.tok].end
                )
                or (
                    c.tok > 0 and tokens[c.tok - 1].cls == MARK
                    and tokens[c.tok - 1].end == tokens[c.tok].start
                )
            ):
                # a superscript digit with a Mark touching it is no gold's superscript digit: it never matches
                # one
                out[x] = c._replace(sym=c.sym + "+")


def _sup_digits(tokens: list[Token], i: int) -> bool:
    """A mark of one to three digits written right after a letter (`m<sup>2</sup>`, `Leng<sup>1</sup>`)."""
    t = tokens[i]
    prev = tokens[i - 1] if i else None
    text = t.text
    if (
        t.cls == MATH
        and (m := regex.fullmatch(r"\$\^\{?(\d{1,3})\}?\$", text))
    ):
        # (e): a math span that is only a raised digit (`Cases$^1$`) is the digit's Mark like
        # `<sup>1</sup>`
        text = m.group(1)
    return (
        text.isdigit()
        and len(text) <= 3
        and prev is not None
        and prev.cls == WORD
        and prev.end == t.start
        and prev.text[-1:].isalpha()
    )


def _raised_pair(a: Token, b: Token) -> bool:
    """Whether two touching symbol tokens are glyphs of one raised digit run (`m¹⁰`), which `_glyph_marks`
    reads as one token."""
    return (a.cls == SYM and b.cls == SYM and a.end == b.start and bool(a.text) and bool(b.text)
            and all(ch in _SUPERSCRIPTS for ch in a.text + b.text))


def _raised_glyph_run(pieces, x: int, i: int) -> bool:
    """Whether piece `x` is within the reading of math span `i` that is only raised non-alphanumeric glyphs,
    set after a word, a symbol or a number."""
    a = x
    while a > 0 and pieces[a - 1][0] == i:
        a -= 1
    b = x
    while b + 1 < len(pieces) and pieces[b + 1][0] == i:
        b += 1
    return a > 0 and pieces[a - 1][1].cls in (WORD, SYM, QTY) and all(
        p.cls == SPACE
        or (p.cls == SYM and p.text and _no_alnum_or_raised(p.text)) for _,
        p in pieces[a : b + 1])


def _rejoined_mark(tokens: list[Token], m: int) -> bool:
    """a lone mark that the page writes after a blank behind its base (`ข ้ า`) rejoins that base
    (`_combining_blanks`), so the blank after the joined cluster is an ordinary blank beside an unspaced
    script; a mark with no base before it (`ី ម`) keeps its charge."""
    return (m >= 2 and tokens[m - 1].cls == SPACE and len(tokens[m - 1].text) == 1
        and (
            tokens[m - 2].cls == WORD
            or (
                tokens[m - 2].cls == SYM and bool(tokens[m - 2].text)
                and all(unicodedata.category(ch) in ("Mn", "Mc") for ch in tokens[m - 2].text)
            )
        ) and tokens[m - 2].cell == tokens[m].cell
            and tokens[m - 1].start == tokens[m - 2].end and tokens[m].start == tokens[m - 1].end)
