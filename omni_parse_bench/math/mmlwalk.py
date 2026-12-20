"""The one MathML walk: `walk_mml` projects a tree to `Run(text, form, marks)` runs, drawing each element as
KaTeX draws it (scripts, fractions, roots, accents, fences, spacing)."""

import xml.etree.ElementTree as ET
from typing import NamedTuple

from omni_parse_bench.math._pykatex.core import Options
from omni_parse_bench.reading import fold, ucd
from omni_parse_bench.reading.classes import (
    SPACE_CHAR,
    FRACTION_SLASH_CHAR,
    BIG_TO_BINARY,
    CHECKED_KEY,
    COMBINING_MACRON,
    DEGREE_SIGN,
    FUNCTION_APPLICATION,
    LINE_BARS,
    MATH_ANGLE_FENCES,
    MATH_CELL_SEAM,
    MATH_COMMON_ALIASES,
    MATH_DIGIT_RE,
    MATH_FONTS,
    MATH_GLYPH_SCRIPT_RE,
    MATH_INVISIBLES,
    MATH_LARGE_OPERATORS,
    MATH_OVER_ACCENTS_MAP,
    MATH_PRIMES,
    MATH_RING_OVER_MAP,
    MATH_SPACE_EM,
    MATH_SPACE_NARROW,
    MATH_SPACE_QUAD,
    MATH_SPACE_WIDE,
    MATH_SPACING_BLANKS_RE,
    MATH_TRANSPOSE_FOLD,
    MATH_VARIANT_MARKUP,
    MATHML_IDENT_NUM_TAGS,
    MATHML_LEAF_TEXT_TAGS,
    MATHML_NON_PLAIN_TAGS,
    MATHML_OP_IDENT_TAGS,
    MATHML_PLAIN_VARIANTS,
    MATHML_GRID_TAGS,
    MATHML_ROOT_TAGS,
    MATHML_SUB_SCRIPT_TAGS,
    MATHML_ZERO_LINE_THICKNESS,
    MULTIPLICATION_SIGN,
    NO_BREAK_SPACE,
    RAISED_RING_FOLD,
    ROOT_DEGREE,
    SCRIPT_SIGN_FOLD,
    SQUARE_ROOT,
    STACKED_MARK_SET,
    STRIKE_MARKUP,
    SUB_GLYPH_MAP,
    SUP_GLYPH_MAP,
    TRANSPOSE_SIGNS,
    UNDERLINE_MARKUP,
    has_unicode_script_digit,
    in_math_font,
    script_digit_plain,
)
from omni_parse_bench.math.mml import (
    BIG_OPERATOR_SET,
    BINARY,
    LIMITS_AS_SCRIPTS,
    NS,
    SCRIPTED,
    SKIP_TAGS,
    TAGGED_ROW_CELLS,
    closed_root,
    em_of,
    glyph_of,
    is_bare_surd,
    is_math_space,
    is_one_radicand,
    is_one_symbol,
    is_primes,
    is_root,
    is_row,
    is_set_over,
    is_spacing,
    is_text_group,
    script_tag,
    scripted_number,
    space_of,
    visible_kids,
)


_LINE_BARS = frozenset(LINE_BARS)


_OVER_ACCENTS = MATH_OVER_ACCENTS_MAP


_ANGLE_FENCES = MATH_ANGLE_FENCES


# (the bars that draw the macron: `\\bar` and `\\overline` are a bar over one symbol)
_OVER_BARS = frozenset(k for k, v in _OVER_ACCENTS.items() if v == COMBINING_MACRON and len(k) == 1)


_COMMON_ALIASES = MATH_COMMON_ALIASES


_INVISIBLE_DROP = {ord(c): None for c in MATH_INVISIBLES}


# (`\\backslash` draws `\\`, `\\setminus` draws `∖`: no alias for the backslash)
_TEXT_ALIASES = str.maketrans({**_COMMON_ALIASES, NO_BREAK_SPACE: " ", **_INVISIBLE_DROP})


_NON_PLAIN_MML = MATHML_NON_PLAIN_TAGS


def _carries_script(base: ET.Element) -> bool:
    """Whether a script stands on a base that has a script of its own (a prime is part of its base)."""
    kids = list(base)
    if base.tag.removeprefix(NS) == "mrow" and kids and is_math_space(kids[-1]) is False:
        return _carries_script(kids[-1])  # (a group that ends in a script: the script stands beside it)
    return script_tag(base) in SCRIPTED and not (len(kids) == BINARY and is_primes(kids[1]))


def settle_spacing(text: str, prev_ch: str = "", prev_script: bool = False) -> str:
    """`text` with each spacing command settled: a narrow one between two digits joins them, a wide one
    beside a digit ends the number (`1\\quad a`), the others draw nothing."""

    def settle(m: object) -> str:
        wide = MATH_SPACE_WIDE in m[0] or MATH_SPACE_QUAD in m[0]
        quad = MATH_SPACE_QUAD in m[0]
        before = prev_ch if m.start() == 0 else text[m.start() - 1 : m.start()]
        after = text[m.end() : m.end() + 1]
        digit_before = bool(MATH_DIGIT_RE.fullmatch(before))
        digit_after = bool(MATH_DIGIT_RE.fullmatch(after))
        if (digit_before or script_digit_plain(before) is not None) and digit_after:
            return " " if wide else ""  # (the number the narrow space joins is the unspaced digits)
        is_scr_alpha = prev_script and m.start() == 0 and ucd.isalpha(before)
        if quad and is_scr_alpha and ucd.isalpha(after):
            return MATH_SPACE_QUAD
        return ""

    return MATH_SPACING_BLANKS_RE.sub(settle, text)


class Run(NamedTuple):
    text: str
    form: frozenset[str] = frozenset()
    marks: frozenset[str] = frozenset()
    plain: str | None = None
    glyph: str | None = None
    script: str | None = None
    in_text: bool = False
    boundary: bool = False
    stacked: bool = False
    unglyphable: bool = False


def _drawn_space(s: str) -> str | None:
    """What a rendered spacing command draws, by its width (None when `s` is not spacing): a negative space
    nothing, a space of `\\;` or more a blank, a narrower one the thin space that groups digits."""
    if not s:
        return None
    total, has_inv = 0.0, False
    for c in s:
        if c in MATH_INVISIBLES:
            has_inv = True
        elif (w := MATH_SPACE_EM.get(c)) is not None:
            total += w
        else:
            return None
    return "" if has_inv else space_of(total)


def _clean_text(s: str, table: dict[int, str | int | None]) -> str:
    if not s:
        return ""
    if table is _TEXT_ALIASES and (space := _drawn_space(s)) is not None:
        return space
    return s.translate(table)


def _leading_primes(text: str) -> tuple[str, str]:
    """The primes a raised text starts with, and the rest."""
    i = 0
    while i < len(text) and text[i] in MATH_PRIMES:
        i += 1
    return text[:i], text[i:]


def _cell_seam(table: ET.Element) -> str:
    """What stands between the cells of a row of a table: a quad in an aligned display (`aligned`, `cases`: no
    column is centred), which bounds a piece without drawing a symbol; a blank in a matrix or an array."""
    return MATH_CELL_SEAM if "center" in table.get("columnalign", "center") else MATH_SPACE_QUAD


def plain_text_of(el: ET.Element, glyph: bool = False) -> str:
    """The text of `el` from the one walk: each run's glyph form when `glyph`, else its plain form."""
    runs = walk_mml(el) or ()
    if glyph:
        return "".join(r.glyph if r.glyph is not None else r.text for r in runs)
    return "".join(r.plain if r.plain is not None else r.text for r in runs)


_ERROR_COLOR = Options().error_color  # (the colour KaTeX draws a command it does not know in)


def walk_mml(
    el: ET.Element,
    *,
    cur_marks: frozenset[str] = frozenset(),
    closed: bool = False,
    glued: bool = False,
) -> list[Run] | None:
    """Unified MathML walker projecting `Run(text, form, marks)` for `to_text` and the span reads. A root
    is drawn `closed`, its operand in brackets, when what is written against it is not more of its operand
    (`\\sqrt{2}2` is `√(2)2`); a fraction is drawn `glued` to a letter run after it, its unit (`\\frac12M`
    is `½M`)."""
    if el.tag.removeprefix(NS) == "mi" and len(el) == 1 and el[0].tag.removeprefix(NS) in LIMITS_AS_SCRIPTS:
        return walk_mml(el[0])
    tag = script_tag(el)
    if tag == "mspace":
        if el.attrib.get("linebreak") == "newline":
            return [Run("\n")]
        width = el.attrib.get("width", "")
        if not width.endswith("em"):
            return []
        s = space_of(em_of(width)) if em_of(width) > 0 else ""
        return [Run(s)] if s else []
    if tag in SKIP_TAGS:
        return []
    if el.attrib.get("mathcolor") == _ERROR_COLOR:
        return []  # (a command KaTeX does not know draws nothing: present-latex.md, unknown commands)
    if tag == "menclose" and "horizontalstrike" in el.attrib.get("notation", ""):
        inner_runs = [
            r
            for c in el
            for r in (
                walk_mml(
                    c,
                    cur_marks=cur_marks | STRIKE_MARKUP,
                )
                or ()
            )
        ]
        return [r._replace(marks=r.marks | STRIKE_MARKUP) for r in inner_runs] or [
            Run("", marks=cur_marks | STRIKE_MARKUP)
        ]
    if tag == "mo" and el.attrib.get("fence") == "true" and (el.text or "") in _ANGLE_FENCES:
        return [Run(_ANGLE_FENCES[el.text], marks=cur_marks)]
    mv = el.attrib.get("mathvariant", "")
    if (mv_marks := MATH_VARIANT_MARKUP.get(mv)) is not None:
        cur_marks = cur_marks | mv_marks
    if tag in MATHML_IDENT_NUM_TAGS and mv in MATH_FONTS:
        cleaned = _clean_text(el.text or "", _TEXT_ALIASES)
        return [
            Run(
                in_math_font(cleaned, mv),
                marks=cur_marks,
                plain=cleaned if mv in MATH_VARIANT_MARKUP else None,
            )
        ]
    if tag in SCRIPTED:
        kids = visible_kids(el)
        if (
            tag == "msup"
            and len(kids) == BINARY
            and kids[0].tag.removeprefix(NS) == "msub"
            and is_primes(kids[1])
            and len(kids[0]) == BINARY
        ):
            tag, kids = "msubsup", [*kids[0], kids[1]]
        if len(kids) == len(SCRIPTED[tag]) + 1:
            return _walk_scripts(tag, kids, cur_marks)
    kids = list(el)
    zero_rule = el.attrib.get("linethickness") in MATHML_ZERO_LINE_THICKNESS
    set_under = tag == "munder" and len(kids) == BINARY and is_set_over(kids[0])
    stacked = set_under or (tag == "mfrac" and zero_rule and len(kids) == BINARY)
    if tag == "msqrt":
        inner = [r for kid in kids for r in (walk_mml(kid) or ())]
        body = settle_spacing("".join(r.text for r in inner))
        wrap = not is_one_radicand(body) or (closed and bool(body))
        return [Run(f"{SQUARE_ROOT}{'(' if wrap else ''}"), *inner, Run(")" if wrap else "")]
    if tag == "mfrac" and len(kids) == BINARY and not zero_rule:
        sides = [_trimmed(walk_mml(kid) or []) for kid in kids]
        bodies = [settle_spacing("".join(r.text for r in side)) for side in sides]
        # (a stacked fraction of two whole numbers is the fraction its glyph decomposes to, `¼` as `1⁄4`)
        bar = FRACTION_SLASH_CHAR if all(body and all(map(ucd.isdecimal, body)) for body in bodies) else "/"
        parts_r: list[Run] = [Run(" ")]
        for n, (side, body) in enumerate(zip(sides, bodies, strict=True)):
            wrap = not _one_atom(kids[n]) and _linear_side(body) != body
            parts_r += [
                Run("(" if wrap else ""),
                *side,
                Run(")" if wrap else ""),
                Run(bar if n == 0 else "" if glued else " "),
            ]
        return parts_r
    if stacked:
        top = [r for c in kids[0] for r in (walk_mml(c) or ())] if set_under else (walk_mml(kids[0]) or [])
        return [*top, Run("\n"), *(walk_mml(kids[1]) or ())]
    plain_run = _drawn_form(el, tag, kids, zero_rule, glyph=False, closed=closed)
    if plain_run is not None:
        glyph_run = _drawn_form(el, tag, kids, zero_rule, glyph=True, closed=closed) or plain_run
        return [
            glyph_run._replace(marks=cur_marks | glyph_run.marks, plain=plain_run.text, glyph=glyph_run.text)
        ]
    if tag in MATHML_GRID_TAGS:
        return _walk_grid(el, tag, kids)
    # (a text group of blanks only is how KaTeX draws a spacing command: spacing, not prose)
    out_c: list[Run] = (
        [
            Run(
                _clean_text(el.text, _TEXT_ALIASES),
                marks=cur_marks,
                in_text=tag == "mtext",
            )
        ]
        if el.text
        else []
    )
    return _walk_children(kids, cur_marks, out_c)


def _walk_grid(el: ET.Element, tag: str, kids: list[ET.Element]) -> list[Run]:
    """The runs of a table (`mtable`) row by row, or of one row (`mtr`) cell by cell: a tagged display row
    is its body alone."""
    if tag == "mtable":
        if el.get("width") == "100%" and len(el) == 1 and len(el[0]) == TAGGED_ROW_CELLS:
            left, body, right, _tag = el[0]
            if left.get("width") == "50%" and right.get("width") == "50%":
                return walk_mml(body)
        seam = _cell_seam(el)
        out_t: list[Run] = []
        for row in kids:
            out_row: list[Run] = []
            for cell in row:
                cell_runs = walk_mml(cell) or []
                if "".join(r.text for r in cell_runs):
                    out_row += [Run(seam), *cell_runs] if out_row else cell_runs
            if out_row:
                out_t += [Run("\n"), *out_row] if out_t else out_row
        return out_t
    # (`mtr`)
    out_row: list[Run] = []
    for cell in el:
        cell_runs = walk_mml(cell) or []
        if "".join(r.text for r in cell_runs):
            out_row += [Run(SPACE_CHAR), *cell_runs] if out_row else cell_runs
    return out_row


def _walk_scripts(tag: str, kids: list[ET.Element], cur_marks: frozenset[str]) -> list[Run]:
    """The runs of a scripted element (`msup`, `msub`, `msubsup`, `munder`, `mover`, `munderover`) with its
    base and each script: a script is drawn as its glyphs where it has them, else as its plain form."""
    if kids[0].tag.removeprefix(NS) == "mo":
        g_base = _limited_base(kids, True)
        out_r: list[Run] = [Run(g_base, plain=_limited_base(kids, False), glyph=g_base)]
    else:
        out_r = walk_mml(kids[0], closed=True) or []
    forms = SCRIPTED[tag]
    texts = [
        _superscript_text(kid, True) if form == "sup" else plain_text_of(kid, True)
        for kid, form in zip(kids[1:], forms, strict=True)
    ]
    ptexts = [
        _superscript_text(kid, False) if form == "sup" else plain_text_of(kid, False)
        for kid, form in zip(kids[1:], forms, strict=True)
    ]
    if forms[-1] == "sup":
        if not any(n.tag.removeprefix(NS) in MATHML_SUB_SCRIPT_TAGS for n in kids[-1].iter()):
            texts[-1] = texts[-1].translate(MATH_TRANSPOSE_FOLD)
        primes, texts[-1] = _leading_primes(texts[-1])
        p_primes, ptexts[-1] = _leading_primes(ptexts[-1])
        if primes:
            out_r.append(Run(primes, plain=p_primes, glyph=primes))
    for body, text, form, ptext in zip(kids[1:], texts, forms, ptexts, strict=True):
        if any(script_tag(n) in SCRIPTED for n in body.iter()):
            for r in walk_mml(body) or ():
                out_r.append(
                    r._replace(
                        form=frozenset({form}) | r.form | STACKED_MARK_SET,
                        plain=r.plain if r.plain is not None else r.text,
                        glyph=r.glyph if r.glyph is not None else r.text,
                        script=form,
                        stacked=True,
                    )
                )
            continue
        r_text, r_form = _script_run(text, form, "".join(r.text for r in out_r))
        g_text, bad = _script_glyph_checked(
            settle_spacing(text), SUP_GLYPH_MAP if form == "sup" else SUB_GLYPH_MAP
        )
        stacked = _carries_script(kids[0])
        run_form = frozenset({r_form}) if r_form else frozenset()
        if run_form and stacked:
            run_form |= STACKED_MARK_SET
        if r_text:
            out_r.append(
                Run(
                    r_text,
                    run_form,
                    unglyphable=not run_form and bad,
                    marks=cur_marks,
                    plain=settle_spacing(ptext),
                    glyph=None if bad else g_text,
                    script=None if form == "sup" and r_text == DEGREE_SIGN else form,
                    stacked=stacked,
                )
            )
    return out_r


def _walk_children(kids: list[ET.Element], cur_marks: frozenset[str], out_c: list[Run]) -> list[Run]:
    """The runs of an element's children after its own text `out_c`, with the seams KaTeX draws between
    them."""
    # (each child is drawn once, last first, knowing what is written after it: the next drawn child)
    drawn: list[list[Run]] = [[] for _ in kids]
    after = nxt = ""
    for i in reversed(range(len(kids))):
        c = kids[i]
        prev = kids[i - 1] if i else None
        drawn[i] = (
            [Run(" ", marks=cur_marks)]
            if _text_space(prev, c)
            else [Run("", boundary=True)]
            if c.tag == f"{NS}mo" and (c.text or "").strip() == FUNCTION_APPLICATION
            else (
                walk_mml(
                    c,
                    cur_marks=cur_marks,
                    closed=ucd.isalpha(after[:1]) or ucd.isdigit(after[:1]),
                    glued=ucd.isalpha(nxt[:1]) and i + 1 < len(kids) and kids[i + 1].tag != f"{NS}menclose",
                )
                or []
            )
        )
        nxt = "".join(r.text for r in drawn[i])
        if not is_spacing(c):
            after = nxt
    surd: ET.Element | None = None
    atom: ET.Element | None = None
    for c, c_runs in zip(kids, drawn, strict=True):
        c_text = "".join(r.text for r in c_runs)
        if surd is not None and is_row(c):
            out_c.append(Run("("))
            out_c.extend(c_runs)
            out_c.append(Run(")"))
            surd = None
        else:
            if not is_spacing(c):
                surd = c if is_bare_surd(c) else None
            if not is_spacing(c):
                written = "".join(r.text for r in out_c).rstrip(_SPACING_MARKERS)
                seam = _seam(atom, c, written[-1:], c_text[:1]) if c_text else None
                if seam is not None:
                    while out_c and out_c[-1].text and all(ch in _SPACING_MARKERS for ch in out_c[-1].text):
                        out_c.pop()
                    if seam:
                        out_c.append(Run(seam))
                atom = c
            out_c.extend(c_runs)
        if _is_scripted_big_operator(c) and c is not kids[-1]:
            out_c.append(Run(" "))
        if c.tail:
            out_c.append(Run(_clean_text(c.tail, _TEXT_ALIASES), marks=cur_marks))
    return out_c


def _drawn_form(
    el: ET.Element, tag: str, kids: list[ET.Element], zero_rule: bool, glyph: bool, closed: bool = False
) -> Run | None:
    """The one run of a construct drawn as a single unit (a stack, a root with an index, an accent, an under
    mark, a box), with its scripts written as glyphs when `glyph`, else as plain characters."""
    if tag == "mfrac" and len(kids) == BINARY and zero_rule:
        return Run("\n".join(plain_text_of(k, glyph).strip() for k in kids))
    if tag == "mroot" and len(kids) == BINARY:
        base = settle_spacing(plain_text_of(kids[0], glyph))
        idx = settle_spacing(plain_text_of(kids[1], glyph))
        sym = _ROOT_BY_DEGREE.get(idx, SQUARE_ROOT)
        return Run(f"{sym}{base}" if is_one_radicand(base) and not (closed and base) else f"{sym}({base})")
    if tag == "mover" and len(kids) == BINARY:
        base, over = _limited_base(kids, glyph), plain_text_of(kids[1], glyph)
        if is_set_over(kids[0]):
            ring = _OVER_ACCENTS.get(_RING_OVER.get(over, over))
            return Run(base + ring if ring and len(base) == 1 and ucd.isalpha(base) else f"{base}{over}")
        stretched = kids[1].attrib.get("stretchy") == "true" and over.strip()
        one = len(base) == 1 and (ucd.isalpha(base) or (ucd.isdigit(base) and over in _OVER_BARS))
        if stretched and not one:
            return Run(base + over)
        if (comb := _OVER_ACCENTS.get(over)) is not None and base:
            return Run(base + comb)
        if is_text_group(kids[1]) and over.strip():
            return Run(f"{base} {over} ")
        return Run(base)
    if tag == "munder" and len(kids) == BINARY:
        base, under = _limited_base(kids, glyph), plain_text_of(kids[1], glyph)
        if is_set_over(kids[0]):
            return Run(f"{base}\n{under}")
        if under in _LINE_BARS:
            return Run(base, marks=UNDERLINE_MARKUP)
        return Run(base + under)
    if tag == "menclose" and el.attrib.get("notation") == "box":
        inner_b = "".join(plain_text_of(c, glyph) for c in el).strip()
        return Run(CHECKED_KEY if inner_b == MULTIPLICATION_SIGN else inner_b)
    return None


def _normalize_script_text(s: str, is_sup: bool) -> str:
    s = fold.width(s)
    if is_sup:
        s = s.translate(RAISED_RING_FOLD)
    return s.translate(SCRIPT_SIGN_FOLD)


def _script_run(s: str, form: str, base: str) -> tuple[str, str | None]:
    """A script as a run when it stands on a letter (as `<sup>` writes it) or has no glyph and holds a letter
    or a digit; else as its glyphs."""
    table = SUP_GLYPH_MAP if form == "sup" else SUB_GLYPH_MAP
    s = MATH_SPACING_BLANKS_RE.sub("", s)  # (spacing inside a script draws nothing: it bounds no piece)
    norm = _normalize_script_text(s, form == "sup")
    if any(ucd.isalnum(ch) for ch in norm):
        return norm, form
    return _script_glyph_checked(s, table)[0], None


def _script_glyph_checked(s: str, table: dict[int, int]) -> tuple[str, bool]:
    """Return `(script_text, has_unglyphable_alnum)` with numeric/charge scripts as Unicode glyphs."""
    s = _normalize_script_text(s, table is SUP_GLYPH_MAP)  # the script's sign is the sign of the glyph tables
    if not MATH_GLYPH_SCRIPT_RE.fullmatch(s):
        return s, any(ucd.isalnum(ch) for ch in s)
    if table is SUP_GLYPH_MAP and any(ucd.isdecimal(ch) and not has_unicode_script_digit(ch) for ch in s):
        return f"^{s}", False
    if table is SUB_GLYPH_MAP and any(ucd.isdecimal(ch) and not has_unicode_script_digit(ch) for ch in s):
        return f"_{s}", False
    return s.translate(table), False


def _trimmed(runs: list[Run]) -> list[Run]:
    """`runs` without the blank at their two ends, as a side of a fraction is read (`settle_spacing`)."""
    runs = list(runs)
    while runs and not runs[0].text.strip():
        runs.pop(0)
    while runs and not runs[-1].text.strip():
        runs.pop()
    return runs


def _mml_side(kid: ET.Element, text: str) -> str:
    """A fraction's side as written in its linear notation."""
    text = settle_spacing(text)
    return text if _one_atom(kid) else _linear_side(text)


_ROOT_BY_DEGREE = {v.strip("[]"): k for k, v in ROOT_DEGREE.items() if v}


def _one_atom(el: ET.Element) -> bool:
    """Whether `el` is one symbol or number, with at most one symbol or number on each of its scripts: a
    scripted symbol is one side of a fraction written in its linear notation (`\\frac{x}{x^x}` is `x/xˣ`)."""
    tag = el.tag.removeprefix(NS)
    if tag == "mrow" and len(el) == 1:
        return _one_atom(el[0])
    if tag in MATHML_LEAF_TEXT_TAGS:
        return is_one_symbol("".join(el.itertext()).strip()) and not len(el)
    if tag in SCRIPTED and len(el) >= BINARY:
        return all(_one_atom(k) for k in el)
    return False


def _linear_side(side: str) -> str:
    """A fraction's side in the fraction's linear notation (law: a fraction written in its linear notation is
    the fraction): one symbol or one number as it is, any other side in grouping parentheses, as `(ab)/c`."""
    body = side.strip()
    if not body or is_one_symbol(body) or (body[0] == "(" and body[-1] == ")" and _balanced(body)):
        return side
    return f"({body})"


def _balanced(s: str) -> bool:
    """Whether the first `(` of `s` closes at its last character."""
    depth = 0
    for k, ch in enumerate(s):
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and k < len(s) - 1:
            return False
    return depth == 0


def _superscript_text(el: ET.Element, glyph: bool) -> str:
    """A superscript's text: `^\\circ` draws the degree sign, and transpose signs read as the transpose
    letter except in an indexed run."""
    text = settle_spacing(plain_text_of(el, glyph)).translate(RAISED_RING_FOLD)
    if not any(node.tag.removeprefix(NS) in MATHML_SUB_SCRIPT_TAGS for node in el.iter()):
        text = text.translate(MATH_TRANSPOSE_FOLD)
    return text


def _seam(before: ET.Element | None, after: ET.Element, last: str, first: str) -> str | None:
    """What stands between two atoms where spacing may. Spacing draws nothing outside a digit seam,
    whatever its width: nothing stands between a root or a fraction and a digit (`\\sqrt{2}\\,2` is
    `\\sqrt{2}2`), nor between a character that is no digit and a digit beside a script (`x\\quad2^2` is
    `x2^2`). After a script that ends in a digit the spacing stands as written (a script ends the run: a
    space of `\\;` or more is a blank, a narrower one none); None elsewhere."""
    if before is None or not ucd.isdigit(first):
        return None
    if ucd.isdigit(last):
        if before.tag.removeprefix(NS) in SCRIPTED:
            # a script on a number ends its run: a blank is a blank, a space under 5mu is none; a script on a
            # letter has no digit run to end, so spacing draws nothing
            return None if scripted_number(before) else ""
        return "" if is_root(before) or before.tag.removeprefix(NS) == "mfrac" else None
    scripted = before.tag.removeprefix(NS) in SCRIPTED or after.tag.removeprefix(NS) in SCRIPTED
    return "" if scripted else None


_SPACING_MARKERS = MATH_SPACE_QUAD + MATH_SPACE_WIDE + MATH_SPACE_NARROW


def _limited_base(kids: list[ET.Element], glyph: bool) -> str:
    """The text of the base of a script or a limit, as drawn: the reader reads an n-ary operator with a limit
    as its binary form, whatever wrote it."""
    text = plain_text_of(kids[0], glyph)
    if kids[0].tag.removeprefix(NS) in MATHML_ROOT_TAGS:
        return closed_root(text)  # (a script on a root is not more of the root's operand)
    if kids[0].tag.removeprefix(NS) == "mo" and (op := glyph_of(kids[0])) in BIG_TO_BINARY:
        return op  # (`\\underset{i=1}{\\sum}` wraps the operator in an operator)
    return text


_RING_OVER = MATH_RING_OVER_MAP


_BIG_OPERATOR_GLYPHS = MATH_LARGE_OPERATORS + "".join(BIG_TO_BINARY) + "".join(BIG_TO_BINARY.values())


def _is_scripted_big_operator(el: ET.Element) -> bool:
    """Whether `el` is an integral or an n-ary operator with scripts (`\\int_0^1`, `\\sum_{i=1}^n`)."""
    if el.tag.removeprefix(NS) == "mi" and len(el) == 1:
        el = el[0]  # (`\\underset` wraps its stack in a letter)
    if script_tag(el) not in SCRIPTED or not len(el):
        return False
    base = el[0]
    glyph = glyph_of(base)
    return base.tag.removeprefix(NS) in MATHML_OP_IDENT_TAGS and bool(glyph) and glyph in _BIG_OPERATOR_GLYPHS


def _text_space(previous: ET.Element | None, el: ET.Element) -> bool:
    """Whether `el` is the blank of a text group that follows a word of it (`\\texttt{if }` writes the word
    and its blank as two text elements): a blank of the text, not a spacing command."""
    return (
        previous is not None
        and previous.tag.removeprefix(NS) == "mtext"
        and bool((previous.text or "").strip())
        and _drawn_space((previous.text or "").strip()) is None  # (the word of a text, not a spacing command)
        and el.tag.removeprefix(NS) == "mtext"
        and bool(el.text)
        and not (el.text or "").strip()
    )


def mml_is_plain(el: ET.Element, in_script: bool = False) -> bool:
    tag = el.tag.removeprefix(NS)
    if tag in SKIP_TAGS:
        return True
    if tag in _NON_PLAIN_MML:
        return False
    mv = el.attrib.get("mathvariant", "")
    if mv and mv not in MATHML_PLAIN_VARIANTS:
        return False
    if tag == "mfrac":
        return not in_script and all(mml_is_plain(c, in_script=False) for c in el)
    if tag in SCRIPTED:
        if in_script:
            return False
        kids = [c for c in el if c.tag.removeprefix(NS) not in SKIP_TAGS]
        if kids and plain_text_of(kids[0]).strip() in BIG_OPERATOR_SET:
            return False
        return (
            bool(kids)
            and mml_is_plain(kids[0], in_script=False)
            and all(mml_is_plain(k, in_script=True) for k in kids[1:])
        )
    if not in_script and tag == "mo" and (el.text or "").strip() in TRANSPOSE_SIGNS:
        return False
    return all(mml_is_plain(c, in_script=in_script) for c in el)


__all__ = [
    "Run",
    "mml_is_plain",
    "plain_text_of",
    "settle_spacing",
    "walk_mml",
]
