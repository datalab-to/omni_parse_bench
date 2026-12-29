"""The record helpers of the reader's builder: script and sign flags of a record, free blanks, the n-ary and
group-only marks, wrap checks and the scan of a segment's text into tokens."""

import bisect


from omni_parse_bench.reading.classes import (
    WRAPPED_TAGS,
    ARITHMETIC_SIGNS,
    READER_SCRIPT_TAGS,
    is_script_form,
    script_glyph_form,
    script_glyph_plain,
)

from .records import (
    BREAK,
    BULLET,
    IMAGE,
    MARK,
    FmtSeg,
    QTY,
    SPACE,
    SYM,
    WORD,
    Token,
)
from ..classes import SPACED, is_decimal_digit as is_digit, script_class
from .qtyscan import is_short_letter_run
from .wraps import word_base, wrap_case_ok
from .tags import (
    MATH_FOLD_TAG,
    SCRIPT_TAGS,
    EDGE,
    SOFT_TAG,
    Scan,
)
from .. import classes
from . import markmap, qtyscan, stacks
from omni_parse_bench.reading.classes import (
    BIG_TO_BINARY,
    CLOSE_PAREN,
    FORMAT_MARK_KINDS,
    HYPHEN_MINUS,
    HYPHENS,
    LEAD_DOTS,
    LIMIT_RELATION_SIGNS,
    GROUP_MARKS,
    MINUS_SIGNS,
    OPEN_PAREN,
    PLUS_MINUS_SIGN,
    SLASHES,
    SUM_PRODUCT,
)
from omni_parse_bench.reading import ucd
from .pending import (
    PendingToken,
    TAGS_NOT_MARKUP,
)


def normalize_script_glyph_token(
    text: str, canon: str, both: frozenset[str], *, baseline: bool = False
) -> tuple[str, frozenset[str]]:
    """Normalize script-glyph `canon` to plain and carry `'sup'`/`'sub'` in `markup`."""
    if canon and (
        classes.glyph_kind(canon[0]) is not None
        or (text != canon and len(text) == len(canon) and classes.glyph_kind(text[0]) is not None)
    ):
        src_glyphs = canon
        kinds = {classes.glyph_kind(ch) for ch in src_glyphs}
        if (
            (len(kinds) != 1 or next(iter(kinds)) not in READER_SCRIPT_TAGS)
            and text
            and len(text) == len(canon)
        ):
            src_glyphs = text
            kinds = {classes.glyph_kind(ch) for ch in src_glyphs}
        if len(kinds) == 1 and (g_kind := next(iter(kinds))) in READER_SCRIPT_TAGS:
            plain_chars: list[str] = []
            for ch in src_glyphs:
                if (sp := script_glyph_plain(ch)) is not None:
                    plain_chars.append(sp[0])
                else:
                    nf = ucd.nfkc(ch)
                    plain_chars.append(HYPHEN_MINUS if nf in MINUS_SIGNS else nf)
            canon = "".join(plain_chars)
            if not baseline:
                both = both | (SUP_MARK if g_kind == "sup" else SUB_MARK)
    if baseline:
        both = both - SCRIPT_MARKS
    if text:
        if len(text) == 1:
            if common := markmap.char_class(text)[1] & _FORMAT_KINDS_SET:
                both = both | common
        else:
            common = frozenset.intersection(
                *(markmap.char_class(ch)[1] & _FORMAT_KINDS_SET for ch in text)
            )
            if common:
                both = both | common
    return canon, both


def _is_free_blank(tokens: list[Token], i: int) -> bool:
    """True iff removing `tokens[i]` (`SPACE`) leaves the token sequence unchanged under
    `qtyscan.adjacent_glue` (including script level; O(1) per blank, no re-tokenization)."""
    if i == 0 or i == len(tokens) - 1:
        return True
    left, right = tokens[i - 1], tokens[i + 1]
    if (
        left.cls in _NON_GLUE_CLASSES
        or right.cls in _NON_GLUE_CLASSES
        or left.block != right.block
        or left.line != right.line
        or left.cell != right.cell
    ):
        return True
    if (left.markup & SCRIPT_MARKS) or (right.markup & SCRIPT_MARKS):
        return False
    left_after_qty = (
        i >= _TWO_BACK
        and tokens[i - _TWO_BACK].cls == QTY
        and tokens[i - _TWO_BACK].end == left.start
    )
    return not qtyscan.adjacent_glue(
        left.cls,
        left.canon,
        right.cls,
        right.canon,
        left_after_qty=left_after_qty,
        word_cls=WORD,
        qty_cls=QTY,
        sym_cls=SYM,
    )


def mark_free_blanks(tokens: list[PendingToken]) -> None:
    """Mark each `Space` pending token with `free_blank=True` iff removing it leaves the token
    sequence unchanged under the reader's own glue rules (including script level)."""
    for i, tok in enumerate(tokens):
        if tok.cls == SPACE and _is_free_blank(tokens, i):
            tok.free_blank = True


_WRAP_TAIL = 2


_PAIR_STEP = 2


_WRAP_PAREN_MIN = 3


def _is_script_record(r) -> bool:
    return bool(r.markup & READER_SCRIPT_TAGS) or stacks.script_form(r) is not None


def _nary_and_group_only_marks(seq) -> tuple[dict[int, str], set[int]]:
    """Compute binary `canon` updates for n-ary operators followed by a limit run, and indices of
    `'(' + one scripted symbol + ')'` parens glued and adjacent to a slash."""
    canon_updates: dict[int, str] = {}
    group_parens: set[int] = set()
    n = len(seq)
    for i, r in enumerate(seq):
        if r.cls != SYM:
            continue
        if r.text in BIG_TO_BINARY and not (r.markup & READER_SCRIPT_TAGS):
            j = i + 1
            while j < n and _is_script_record(seq[j]) and seq[j].cls in (WORD, QTY, SYM, MARK):
                j += 1
            if j > i + 1 and (
                r.text not in SUM_PRODUCT
                or any(ch in LIMIT_RELATION_SIGNS for k in range(i + 1, j) for ch in seq[k].canon)
            ):
                canon_updates[i] = BIG_TO_BINARY[r.text]
        elif r.text == OPEN_PAREN and i + _WRAP_PAREN_MIN < n:
            j = i + 1
            while j < n and seq[j].cls != SPACE and not (seq[j].cls == SYM and seq[j].text == CLOSE_PAREN):
                j += 1
            if j < n and j >= i + _WRAP_PAREN_MIN and seq[j].cls == SYM and seq[j].text == CLOSE_PAREN:
                base, rest = seq[i + 1], seq[i + _PAIR_STEP : j]
                base_s = base.canon if base.canon and not base.text.isascii() else base.text
                if (
                    base.cls in (WORD, QTY)
                    and not _is_script_record(base)
                    and (len(base_s) == 1 or base.cls == QTY)
                    and all(_is_script_record(u) for u in rest)
                    and (
                        (i > 0 and seq[i - 1].cls == SYM and seq[i - 1].text in SLASHES_SET)
                        or (j + 1 < n and seq[j + 1].cls == SYM and seq[j + 1].text in SLASHES_SET)
                    )
                ):
                    group_parens.add(i)
                    group_parens.add(j)
    return canon_updates, group_parens


def mark_nary_and_group_only(records: tuple[stacks.Record, ...]) -> tuple[stacks.Record, ...]:
    """Set binary `canon` on n-ary operators followed by a limit run, and `group_only=True` on
    `'(' + one scripted symbol + ')'` glued and adjacent to a slash."""
    canon_updates, group_parens = _nary_and_group_only_marks(records)
    if not canon_updates and not group_parens:
        return records
    out = list(records)
    for i, canon in canon_updates.items():
        out[i] = out[i]._replace(canon=canon)
    for i in group_parens:
        out[i] = out[i]._replace(group_only=True)
    return tuple(out)


def mark_wrap_ok(tokens: list[PendingToken]) -> None:
    """Mark the hyphen `Sym` and `Break` of `WORD + hyphen + BREAK + WORD` of one block with `wrap_ok=True`
    using the reader's own `wrap_case_ok` / `word_base`."""
    for i in range(1, len(tokens) - _WRAP_TAIL):
        a, b, c, d = tokens[i - 1], tokens[i], tokens[i + 1], tokens[i + 2]
        if (
            a.cls == WORD
            and b.cls == SYM
            and b.text in HYPHENS
            and not b.typo_dash
            and not (b.markup & READER_SCRIPT_TAGS)
            and a.end == b.start
            and c.cls == BREAK
            and d.cls == WORD
            and d.block == b.block  # a line of one block; a block break is no wrap
            and a.text
            and d.text
            and wrap_case_ok(d.text[:1], word_base(a.text))
        ):
            b.wrap_ok = True
            c.wrap_ok = True


def wholly_scripted(segments: list) -> bool:
    """Whether a line draws all its text raised or lowered: by markup, by maths or as script glyphs."""
    return any(t.strip() for t, _ in segments) and all(
        "sub" in m
        or "sup" in m
        or all(script_glyph_plain(ch) is not None for ch in t if not ucd.isspace(ch))
        for t, m in segments
        if t.strip()
    )


def split_wrapped(marks: object) -> tuple[object, tuple]:
    """A token's reading marks and, where they differ, its format marks: a wholly raised line's wrapper
    script (`WRAPPED_TAGS`) is no reading mark and is the format's `sup` or `sub`."""
    if type(marks) is not tuple or not any(m & _WRAPPED for m in marks):
        return marks, ()
    return (
        tuple(m - _WRAPPED for m in marks),
        tuple((m - _WRAPPED) | {s for s, w in WRAPPED_TAGS.items() if w in m} for m in marks),
    )


_WRAPPED = frozenset(WRAPPED_TAGS.values())


def strip_baseline_scripts(segments: list, fmt_segs: list) -> tuple[list, list]:
    """Strip one wrapper script level from `segments` and `fmt_segs` on a wholly-raised/lowered
    baseline line, preserving nested script depth (`depth - 1 > 0`) and script glyphs when a
    non-glyph base exists. The format marks keep the wrapper as `WRAPPED_TAGS`: the reading drops it, a
    format claim still sees it (`Token.format_marks`)."""
    new_segs = [
        (
            t,
            (m - SCRIPT_MARKS)
            | ({"sup"} if f.script_depth[0] - 1 > 0 else set())
            | ({"sub"} if f.script_depth[1] - 1 > 0 else set()),
        )
        for (t, m), f in zip(segments, fmt_segs, strict=True)
    ]
    has_base = any(
        script_glyph_plain(ch) is None for t, _ in new_segs for ch in t if not ucd.isspace(ch)
    )
    new_fmt = [
        FmtSeg(
            tuple(
                (c - SCRIPT_MARKS)
                | ({"sup"} if f.script_depth[0] - 1 > 0 else set())
                | ({"sub"} if f.script_depth[1] - 1 > 0 else set())
                | ({script_glyph_form(ch)} if has_base and script_glyph_form(ch) else set())
                | {WRAPPED_TAGS[s] for s in c & SCRIPT_MARKS}
                for ch, c in zip(t, f.chars, strict=True)
            )
            if len(t) == len(f.chars)
            else tuple((c - SCRIPT_MARKS) | {WRAPPED_TAGS[s] for s in c & SCRIPT_MARKS} for c in f.chars),
            f.in_code,
            f.inert,
            f.script_depth,
        )
        for (t, _), f in zip(segments, fmt_segs, strict=True)
    ]
    return new_segs, new_fmt


def nfc_line(u: str) -> tuple[str, list[int] | None]:
    """NFC-compose `u` once per line while preserving `Scan` edge flags (`opens`/`closes`/`soft`).
    Returns `(u_nfc, nfc_src)` where `nfc_src` maps each `u_nfc` offset back to `u`, or `(u, None)`
    when `u` is already NFC."""
    if u.isascii():
        return u, None
    from .linescan import nfc_mapped

    if isinstance(u, Scan):
        mapped = nfc_mapped(u, u.soft, u.opens, u.closes)
        if mapped is None:
            return u, None
        u_nfc, nfc_src, _ = mapped
        return (
            Scan(
                u_nfc,
                frozenset(e for e, r in enumerate(nfc_src) if r in u.soft),
                frozenset(e for e, r in enumerate(nfc_src) if r in u.opens),
                frozenset(e for e, r in enumerate(nfc_src) if r in u.closes),
            ),
            nfc_src,
        )
    mapped = nfc_mapped(u, frozenset(), frozenset(), frozenset())
    if mapped is None:
        return u, None
    u_nfc, nfc_src, _ = mapped
    return u_nfc, nfc_src


def sign_flags(
    u: str,
    lo: int,
    hi: int,
    cls: str,
    records: list[stacks.Record],
    nfc_cache: list[tuple[str, list[int] | None]] | None = None,
) -> tuple[bool, bool]:
    """Return `(left_operand, pm_value_before)` for a sign `Sym` record."""
    # (a dash folds to `-`, so its role is the hyphen-minus's: D13, present-text text-dash)
    if not (
        cls == SYM
        and 0 <= lo < hi <= len(u)
        and hi == lo + 1
        and classes.DASH_RE.sub("-", u[lo]) in qtyscan.SIGNS_SET
    ):
        return False, False
    if nfc_cache is not None:
        if not nfc_cache:
            nfc_cache.append(nfc_line(u))
        scan_u, nfc_src = nfc_cache[0]
    else:
        scan_u, nfc_src = nfc_line(u)
    pos = bisect.bisect_left(nfc_src, lo) if nfc_src is not None else lo
    # (a tab is a blank, not a line start: chain.md N1)
    # a raised or lowered run is no operand: `operand_before` looks past it (D11)
    left_operand = qtyscan.operand_before(scan_u, pos)
    pm_value_before = (
        qtyscan.value_before_pm(scan_u, pos) if u[lo] == PLUS_MINUS_SIGN else False
    )
    return left_operand, pm_value_before


SUP_MARK = frozenset({"sup"})


SUB_MARK = frozenset({"sub"})


SCRIPT_MARKS = SUP_MARK | SUB_MARK


_FORMAT_KINDS_SET = frozenset(FORMAT_MARK_KINDS)


_NON_GLUE_CLASSES = frozenset({SPACE, BREAK, BULLET, IMAGE})


SLASHES_SET = frozenset(SLASHES)


_TWO_BACK = 2


def _ends_with_decimal(parts: list[str]) -> bool:
    """Whether `parts` concatenated end with a decimal (`\\d[GROUP_MARKS]\\d+`) without joining."""
    seen_tail_digits = False
    seen_sep = False
    for part in reversed(parts):
        for ch in reversed(part):
            if not seen_sep:
                if is_digit(ch):
                    seen_tail_digits = True
                elif seen_tail_digits and ch in GROUP_MARKS:
                    seen_sep = True
                else:
                    return False
            else:
                return is_digit(ch)
    return False


def _baseline_alnum(ch: str) -> bool:
    """Whether `ch` is a spaced-script letter or baseline digit (no unspaced-script letter or raised)."""
    return (
        bool(ch)
        and ucd.isalnum(ch)
        and not is_script_form(ch)
        and (not ucd.isalpha(ch) or script_class(ch) == SPACED)
    )


def _plain_runs(text: str, markup: frozenset[str], following: tuple | None) -> tuple[str, list]:
    """The text of a segment with each run of raised or lowered glyphs that a baseline letter or digit is
    glued after read as the plain characters it is written with, each keeping its form in its markup: the run
    is a cell of the token the glue forms, so the tokens are those the plain text gives. One character
    for one: the stretches of the line stay where they are."""
    n = len(text)
    marks = [markup] * n
    chars = list(text)
    i = 0
    while i < n:
        if script_glyph_plain(chars[i]) is None:
            i += 1
            continue
        j = i
        while j < n and script_glyph_plain(chars[j]) is not None:
            j += 1
        if i and script_glyph_form(chars[i - 1]):
            glued = False  # (a signed run is one atom: `M⁻¹s`)
        elif j < n:
            glued = _baseline_alnum(chars[j])
        else:
            glued = (
                following is not None
                and _baseline_alnum(following[0][:1])
                and not following[1] & {"sup", "sub"}
            )
        if glued:
            for k in range(i, j):
                plain, form = script_glyph_plain(chars[k])
                chars[k], marks[k] = plain, markup | {form}
        i = j
    return "".join(chars), marks


def align_raw_project_math(
    pre_segs: list,
    post_segs: list,
    raw_segs: list,
    spans_list: list,
    math_seg_tag: str,
    run_tag: str,
) -> list:
    """Keep `raw_segs` aligned for non-math segments across `mathread.project_math`."""
    if not any(r is not None for r in raw_segs):
        return [None] * len(post_segs)
    line_raw = [
        rc for (t, _), r in zip(pre_segs, raw_segs, strict=True) for rc in (r if r is not None else t)
    ]
    out: list = []
    pos, si = 0, 0
    in_run = False
    for pt, pm in post_segs:
        if run_tag in pm and in_run:
            out.append(None)
            continue
        in_run = False
        if si < len(spans_list) and pos == spans_list[si][0]:
            pos = spans_list[si][1]
            si += 1
            if math_seg_tag not in pm:
                in_run = True
            out.append(None)
        else:
            end = min(pos + len(pt), len(line_raw))
            out.append(tuple(line_raw[pos:end]))
            pos = end
    return out


def _push_scan_edge(
    edges: set[int],
    u_parts: list[str],
    mk: list[frozenset[str]],
    u_fmt: list[frozenset[str]],
    u_raw: list[str] | None,
    markup: frozenset[str],
) -> None:
    edges.add(len(mk))
    u_parts.append(EDGE)
    mk.append(markup)
    u_fmt.append(frozenset())
    if u_raw is not None:
        u_raw.append("")


def scan_text(
    segments: list,
    fmt_segs: list | None = None,
    raw_segs: list | None = None,
) -> tuple[Scan, list[frozenset[str]], list[frozenset[str]], list[str] | None]:
    """The scan phase of `_tokenize`: build `Scan` `u`, `mk`, `u_fmt`, and optional `u_raw`."""
    u_parts: list[str] = []
    mk: list[frozenset[str]] = []
    u_fmt: list[frozenset[str]] = []
    has_raw = raw_segs is not None and any(r is not None for r in raw_segs)
    u_raw: list[str] | None = [] if has_raw else None
    soft: set[int] = set()
    opens: set[int] = set()
    closes: set[int] = set()
    in_sup = False
    run_form: object = ""
    for idx, (text, markup) in enumerate(segments):
        fc = fmt_segs[idx].chars if fmt_segs is not None else (frozenset(),) * len(text)
        rc = raw_segs[idx] if (u_raw is not None and raw_segs is not None) else None
        if (
            "sup" in markup
            and not in_sup
            and is_short_letter_run(text)
            and u_parts
            and u_parts[-1]
            and is_digit(u_parts[-1][-1])
            and not _ends_with_decimal(u_parts)
        ):
            markup = markup - {"sup"}
        sup = "sup" in markup or "sub" in markup
        if sup and idx + 1 < len(segments):
            following = segments[idx + 1]
            if (
                (
                    _baseline_alnum(following[0][:1])
                    or (
                        bool(text)
                        and ucd.isdecimal(text)
                        and following[0][:1] in LEAD_DOTS
                        and bool(following[0][1:2])
                        and ucd.isdecimal(following[0][1:2])
                    )
                )
                and not following[1] & {"sup", "sub"}
                and text[:1] not in ARITHMETIC_SIGNS
            ):
                sup = False
        form = markup & SCRIPT_TAGS or frozenset({"sub"})
        stripped_mk = markup - TAGS_NOT_MARKUP
        if sup and in_sup and form != run_form:
            _push_scan_edge(closes, u_parts, mk, u_fmt, u_raw, stripped_mk)
            in_sup = False
        if sup and not in_sup:
            _push_scan_edge(opens, u_parts, mk, u_fmt, u_raw, stripped_mk)
        if not sup and in_sup:
            _push_scan_edge(closes, u_parts, mk, u_fmt, u_raw, stripped_mk)
        in_sup, run_form = sup, form
        if SOFT_TAG in markup:
            soft.add(len(mk))
            u_parts.append(" ")
            mk.append(stripped_mk | {SOFT_TAG})
            u_fmt.append(fc[0] if fc else frozenset())
            if u_raw is not None:
                u_raw.append(" ")
            continue
        following = segments[idx + 1] if idx + 1 < len(segments) else None
        raw_text = text
        text, marks = _plain_runs(text, markup - {SOFT_TAG}, following)
        if text != raw_text and u_raw is None:
            u_raw = [
                "" if (x in opens or x in closes) else ch for x, ch in enumerate("".join(u_parts))
            ]
        u_parts.append(text)
        mk.extend(marks)
        u_fmt.extend(fc)
        if u_raw is not None:
            u_raw.extend(rc if rc is not None else raw_text)
    if in_sup:
        _push_scan_edge(closes, u_parts, mk, u_fmt, u_raw, segments[-1][1])
    u_text = "".join(u_parts)
    u = (
        Scan(u_text, frozenset(soft), frozenset(opens), frozenset(closes))
        if (soft or opens or closes)
        else u_text
    )
    return u, mk, u_fmt, u_raw


def on_a_base_of_the_span(mk: list, lo: int, digit: bool) -> bool:
    """Whether the raised run at `lo` follows a character of the same math span (`q^\\dag`: a base), not
    a prose word (`Smith$^\\dagger$`: a footnote mark written in TeX). A digit keeps its own rule."""
    if digit or not (0 <= lo < len(mk) and "sup" in mk[lo]):
        return False
    before = lo - 1
    while before >= 0 and mk[before] and "sup" in mk[before] and MATH_FOLD_TAG in mk[before]:
        before -= 1
    return before >= 0 and MATH_FOLD_TAG in mk[before]


# the records of the lines read, by (segments, direction, in a cell): see `Builder._tokenize`
LINES: dict = {}
