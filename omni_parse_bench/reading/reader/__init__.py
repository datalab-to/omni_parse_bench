"""The reader: an output's HTML as a document D of blocks, lines and tokens, and a gold string as tokens.

    read(h)           HTML -> `Document`: the visible text only, in blocks and lines, each line tokens
    tokenize(s)       a plain string (a test's gold) -> tokens, by the same rules
    visible_html(h)   the HTML with the text a page hides (and image alt text) taken out, still HTML

One HTML5 parser (html5lib, the WHATWG algorithm, scripting on) reads every output, so malformed HTML has one
reading. Text the page hides is not read; what a reader draws on screen is: `aria-hidden` text is kept.

    dropped    <script> <style> <template> <noscript> <head> <title>, comments, <input type=hidden>, elements
               with the `hidden` attribute or an inline style `display:none` / `visibility:hidden`, and
               everything inside them
    alt text   is not text; a figure contributes its caption
    cells      a table cell is its own block, tagged (table, row, column); a window never crosses one

This is the Id reading: the Text fold (compatibility forms, typography) is a later stage between the
quantity scan and word tokenization, so a Word here is not yet a Text token.

Tokens (classes below) are fixed for an output: no later step splits or joins one. Text is cut into grapheme
clusters (UAX #29, at the Unicode version of the pinned `regex`), and each cluster takes its script's class:
spaced scripts make a `Word` of a run; Han, kana, Hangul and the phrase-spaced scripts make one `Word` per
cluster. A quantity (`Qty`) is read once, on the raw characters, before any fold.

The reader's rules are named (`RULES`); it reads all of them, unless it is given `rules`.
"""

from __future__ import annotations

import bisect
import functools
import html as _html
import re
import unicodedata
from collections.abc import Iterable, Iterator

import html5lib

from ... import work
from ...math import mathread
from ..views import MalformedOutput
from .records import (  # noqa: F401
    BREAK,
    Block,
    CLASSES,
    CONTENT,
    Document,
    MARK,
    MATH,
    QTY,
    RULES,
    SPACE,
    SYM,
    Token,
    WORD,
    WRAP,
    _rules,
)
from .charscripts import (  # noqa: F401
    CHARACTER,
    HANGUL,
    PHRASE,
    SPACED,
    _CLUSTER,
    _WRAP_HYPHEN,
    _character,
    _code_cluster,
    _digit_zero,
    _glues,
    _glues_or_underscore,
    _is_digit,
    _is_letter,
    _is_mark,
    _last_base,
    _letter_script,
    _spaced_letter,
    script_class,
)
from .qtyscan import (  # noqa: F401
    QTY_SUFFIX,
    SOFT_BREAK,
    SUP_CLOSE,
    SUP_OPEN,
    _CJK_MAGNITUDES_SPACED,
    _DATE,
    _DECIMAL_POINTS,
    _FOOTNOTE_ANY,
    _FOOTNOTE_BRACKET,
    _LEAD_DOTS,
    _MINUS,
    _RAISED_DOTS,
    _SIGNS,
    _SIGN_BEFORE,
    _SPACE_BEFORE_UNIT,
    _SUP_DIGITS,
    _SUP_GLYPH_CHARS,
    _SUP_MARK,
    _SUP_MINUS,
    _UNIT_CHARACTERS,
    _blank,
    _date_fields,
    _digit_after_code,
    _ends_leader_run,
    _number_before_operator,
    _operand_start,
    _qty_end,
    _spaced_sign,
    _spec_sign_ok,
    _spec_spaced_end,
    _unit_exponent_dash,
    qty_canon,
)
from .wraps import _join_wraps, _math_source, _wrap_case_ok  # noqa: F401
from .linescan import _tokenize_line  # noqa: F401

# ------------------------------------------------------------------------------------------ token classes


# ------------------------------------------------------------------------------------------------- scripts


# ---------------------------------------------------------------------------------------------- quantities


# an em or en dash, and the fullwidth CJK punctuation: a space beside them is typographic
_TYPOGRAPHIC_SPACING = frozenset(
    "\u2013\u2014\uff0c\u3002\uff1b\uff1a\uff01\uff1f\u3001\uff08\uff09\uff3b\uff3d\uff5b\uff5d\u3010\u3011\u300c\u300d\u300e\u300f\u3008\u3009\u300a\u300b"
)


class _Tag:
    """A marker in the markup of a segment that no page can write: markup names are strings, a tag is not."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<{self.name}>"


_SOFT = _Tag("soft break")  # a segment that is the source line break inside a text node
_MATH_SEG = _Tag("math span")  # a segment that stands for one math span
# the one character a math span takes in the scan: no role of its own, the tag says what it is
_MATH_FILL = "\ufdd3"
# a segment that is a math span read as the text view reads it (v1.5n-R, amendment 2)
_MATH_FOLD = _Tag("folded math span")
_TAGS_NOT_MARKUP = frozenset({_SOFT, _MATH_SEG, _MATH_FOLD})
_SCAN_CHARACTERS = (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)


def _unassigned(taken, count: int) -> list[str]:
    """`count` unassigned code points (Unicode category Cn, as a stray noncharacter is) that `taken` does not
    hold and the scan alphabet does not use: stand-ins for the literal characters of the scan alphabet a line
    holds, so that none of them is ever taken for a sentinel."""
    seen = set(taken) | set(_SCAN_CHARACTERS)
    out: list[str] = []
    for cp in range(0x378, 0x110000):
        ch = chr(cp)
        if ch not in seen and unicodedata.category(ch) == "Cn":
            out.append(ch)
            if len(out) == count:
                break
    return out


# ----------------------------------------------------------------------------------------------- tokenizer


def _enclosed(c: str) -> bool:
    """Spec v1.5e: enclosed alphanumerics (U+2460-24FF, U+3200-32FF) are excluded from the NFKC fold."""
    # (+ v1.5 Q7: the ideographic comma stays a list separator; v1.5b Q6 / v1.5c Q43: superscript and
    # subscript digits)
    from ..normalize import enclosed

    return enclosed(c) or 0x2080 <= ord(c) <= 0x2089 or c == "\u3001"


def _exponent_base(prev: str, c: str) -> bool:
    """Whether a superscript glyph `c` after `prev` is held (spec exponent law): after a letter a digit is
    held (`m²` is not `m2`, Q6); after any other non-blank base (a number, a symbol, a closing bracket) its
    digits and sign are held too, since flattening them would create or change a Number. The rest of a run is
    not held."""
    if prev.isalpha():
        return c in _SUP_DIGITS
    return not prev.isspace() and prev not in _SUP_DIGITS and prev != _SUP_MINUS


def _held(raw: str, k: int, before: str = "", frac: bool = False, run: bool = False) -> bool:
    c = raw[k]
    prev = raw[k - 1] if k > 0 else before
    if run and c in _SUP_DIGITS and prev in _SUP_DIGITS:
        b = k - 1
        while b > 0 and raw[b - 1] in _SUP_DIGITS:
            b -= 1
        if (raw[b - 1] if b > 0 else before).isalpha():
            # 13:50 D (space_charged): a raised digit run glued after a letter is held whole (`Browser²⁴`), as
            # `<sup>24</sup>` is one Mark
            return True
    if frac and prev.isalpha() and unicodedata.name(c, "").startswith("VULGAR FRACTION"):
        # grid2/03:10: a fraction glyph glued to a letter keeps its glyph (the fold's `3/4` would leak its `3`
        # into the word)
        return True
    # Q6: `m²` is not `m2`; v1.5g: a minus sign is a dash variant that folds only at Cased/Words
    return (
        _enclosed(c) or c == "\u2212"
        or ((c in _SUP_DIGITS or c == _SUP_MINUS) and bool(prev) and _exponent_base(prev, c))
    )


def _fold_around(raw: str, held: list[bool], line_start: bool, leader_start: bool | None = None) -> tuple[
    str, list[tuple[int, int]],
]:
    """`fold_gap(raw)` with the characters flagged in `held` left as they are, and for each character of the
    result the (first, last) raw positions it comes from. The fold runs on each stretch between held
    characters (a held character is an annotation by offset, not a character the fold could mistake) and a
    held character maps to itself."""
    from ..fold import fold_gap

    out: list[str] = []
    span: list[tuple[int, int]] = []
    k, n = 0, len(raw)
    while k < n:
        j = k
        if held[k]:
            while j < n and held[j]:
                j += 1
            out.append(raw[k:j])
            span.extend((x, x) for x in range(k, j))
        else:
            while j < n and not held[j]:
                j += 1
            first = line_start and k == 0
            piece = fold_gap(
                raw[k:j],
                line_start=first,
                leader_start=None if leader_start is None else leader_start and k == 0,
            )
            out.append(piece)
            span.extend((k + x, k + y) for x, y in _fold_map(raw[k:j], piece, first))
        k = j
    return "".join(out), span


def _fold_records(
    u: str, recs: list[tuple], rules: frozenset[str], math_slots: frozenset[int] = frozenset(),
) -> list[tuple]:
    """The Id -> Text fold between the quantity scan and word tokenization: each run of Word, Sym and Space
    records is folded as text and, when the fold changed it, read into tokens again. A quantity, a mark and a
    wrap keep what the scan made of them. A re-read token stands for the whole run in the source (`lo:hi`)."""
    from ..fold import fold_gap

    out: list[tuple] = []
    spec = "quantity_spec" in rules
    i, n = 0, len(recs)
    while i < n:
        if recs[i][0] not in (WORD, SYM, SPACE):
            out.append(recs[i])
            i += 1
            continue
        j = i
        while j < n and recs[j][0] in (WORD, SYM, SPACE):
            j += 1
        lo, hi = recs[i][3], recs[j - 1][4]
        at = [x for x in range(lo, hi) if u[x] not in (SUP_OPEN, SUP_CLOSE)]  # raw position -> offset in u
        # 09:25: a source line end keeps its newline for the fold, which a leader run never crosses (`funny
        # ...` then `...` on the next line)
        raw = "".join(" " if u[x] == SOFT_BREAK else u[x] for x in at)
        # the newline is carried to the fold only (a leader run never crosses it); everywhere else it is the
        # blank it reads as (W2a)
        fold_raw = (
            "".join("\n" if u[x] == SOFT_BREAK else u[x] for x in at) if "space_charged" in rules
            and SOFT_BREAK in u[lo:hi] else raw
        )
        roots = _root_held(raw, u[hi : hi + 2])
        at_start = i == 0 and "bullet_free" not in rules  # a bullet that starts a line is text (B17)
        before = u[lo - 1] if lo > 0 and u[lo - 1] not in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK) else ""
        flags = [
            (spec and _held(raw, k, before, "window_edges" in rules, "space_charged" in rules)) or k in roots
            or at[k] in math_slots for k in range(len(raw))
        ]
        span = None
        if any(flags):
            # spec v1.5 D5/Q6/Q43: enclosed alphanumerics, subscripts and the superscript digit of a letter
            # keep their glyph
            folded, span = _fold_around(
                raw,
                flags,
                at_start,
                (i == 0 and "math_reading" not in rules) if "space_charged" in rules else None,
            )
        else:
            folded = fold_gap(
                fold_raw,
                line_start=at_start,
                leader_start=(i == 0 and "math_reading" not in rules) if "space_charged" in rules else None,
            )
        if folded == raw:
            out.extend(recs[i:j])
        else:
            again: list[tuple] = []
            span = span or _fold_map(raw, folded, line_start=at_start)
            # the digits that stood as superscript glyphs (`x⁻¹`) are an exponent's: no Number that binds a
            # unit (W6, Terra's law)
            # (a prefix count of those glyphs answers each span in constant time: wide spans stay linear)
            sup_before = [0]
            for ch in raw:
                sup_before.append(sup_before[-1] + (ch in _SUP_GLYPH_CHARS))
            printed = frozenset(
                x for x, (a0, b0) in enumerate(span)
                if (r := range(*slice(a0, b0 + 1).indices(len(raw))))
                and sup_before[r.stop] > sup_before[r.start]
            )
            # a dash the fold turned into `-` (an em dash) is no line-break hyphen: it never was one (S2)
            no_wrap = frozenset(
                x for x,
                ch in enumerate(folded) if ch in _WRAP_HYPHEN and x < len(span)
                and raw[span[x][0]] not in _WRAP_HYPHEN
            )
            # S3: a sign that ends the stretch is the sign of the exponent the scan took as the next record
            # (`½ W·K-1`): the re-read sees it, and what it reads there stays the record's (a token inside it
            # is dropped, one across it takes it)
            tail_at: list[int] = []
            if (
                spec and j < n and recs[j][0] == QTY and recs[j][3] == hi
                and folded[-1:] in ("-", "\u2212", "+") and folded[-2:-1].isalpha()
            ):
                tail_at = [x for x in range(recs[j][3], recs[j][4]) if u[x] not in (SUP_OPEN, SUP_CLOSE)]
            tail = "".join(u[x] for x in tail_at)
            scan, whole = folded + tail, len(folded)
            span = span + [(len(raw) + m, len(raw) + m) for m in range(len(tail))]
            at = at + tail_at
            raw = raw + tail
            _tokenize_line(
                scan,
                [frozenset()] * len(scan),
                lambda *r, _a=again: _a.append(r),
                output=False,
                rules=rules,
                cut=i > 0,
                printed=printed,
                no_wrap=no_wrap,
            )
            if tail:
                # a token wholly inside the exponent is the record's own
                again = [r for r in again if r[3] < whole]
                if again and again[-1][4] > whole:
                    j += 1  # a token reads across into the exponent: it takes the record
            while again and again[0][0] == SPACE and not out:
                again.pop(0)
            while again and again[-1][0] == SPACE and j == n:
                again.pop()
            for c, t, k, a, b, sc in again:
                src = [span[x] for x in range(a, b)] or [span[min(a, len(scan) - 1)]]
                lo_, hi_ = at[min(x[0] for x in src)], at[max(x[1] for x in src)] + 1
                if "quantity_spec" in rules and c == SPACE and t == " ":
                    raw_sp = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if len(raw_sp) == 1 and raw_sp != " " and raw_sp.isspace():
                        t = raw_sp  # the printed space (a no-break space between digit groups costs at Text)
                if "quantity_spec" in rules and c in (SYM, QTY):
                    glyphs = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if (
                        glyphs and glyphs != t
                        and all(
                            ch in "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
                            for ch in glyphs
                        )
                    ):
                        # the printed form of a superscript glyph exponent (`x⁻¹`): the text of its sign and
                        # of its digits; the canon stays folded
                        t = (
                            glyphs[:1] if c == SYM and glyphs[0] == "\u207b" else glyphs[1:] if c == QTY
                            and glyphs[0] == "\u207b" and k.isdecimal() else glyphs
                        )
                if "quantity_spec" in rules and c == QTY:
                    glyphs = raw[min(x[0] for x in src) : max(x[1] for x in src) + 1]
                    if (
                        glyphs != t and any(
                            unicodedata.name(ch, "").startswith("VULGAR FRACTION") for ch in glyphs
                        )
                    ):
                        # spec v1.5n-F: the text keeps the fraction glyph (the canon stays `1/2`): one cell at
                        # Text and Cased
                        t = glyphs
                out.append((c, t, k, lo_, hi_, sc))
        i = j
    return out


_ROOT_NEXT = re.compile(r"[\w(\[{\\\u221a.+\-\u2212]")
_ROOT_NEXT_SPACED = re.compile(r"[+\-\u2212]?[\d(\[{\\]")


def _root_held(raw: str, after: str) -> set[int]:
    """The offsets in `raw` of its last `√` run, kept from the checkbox fold when the character right after
    the stretch (a quantity, a bracket, a backslash: what the fold cannot see) makes it a root (`√2`, `√ 2`),
    not a tick."""
    body = raw.rstrip()
    if not body.endswith("\u221a") or not after:
        return set()
    spaced = len(body) < len(raw)
    if (_ROOT_NEXT_SPACED if spaced else _ROOT_NEXT).match(after):
        return set(range(len(body.rstrip("\u221a")), len(body)))
    return set()


_CHUNKS = (64, 512, 4096)  # a stretch longer than the first is aligned piece by piece (difflib is quadratic)


def _pieces(raw: str, size: int) -> list[str]:
    """`raw` cut into pieces of about `size` characters, each cut before a starter (not a mark, a format
    character or a space, so a run of white space stays whole): the cuts the fold is likely to leave alone."""
    out, last, n = [], 0, len(raw)
    while n - last > size:
        x = last + size
        while x < n and (
            unicodedata.category(raw[x]) in ("Mn", "Mc", "Me", "Cf", "Zs", "Cc") or raw[x].isspace()
        ):
            x += 1
        if x >= n:
            break
        out.append(raw[last:x])
        last = x
    out.append(raw[last:])
    return out


def _fold_map(raw: str, folded: str, line_start: bool = False) -> list[tuple[int, int]]:
    """For each character of `folded`, the (first, last) raw positions it comes from: an unchanged stretch
    maps one to one, a rewritten stretch (`ﬁ` to `fi`) maps each of its characters to the raw stretch."""
    p = 0
    while p < min(len(raw), len(folded)) and raw[p] == folded[p]:
        p += 1
    q = 0
    while q < min(len(raw), len(folded)) - p and raw[-1 - q] == folded[-1 - q]:
        q += 1
    out = [(x, x) for x in range(p)]
    rm, fm = raw[p : len(raw) - q], folded[p : len(folded) - q]
    out.extend((p + a, p + b) for a, b in _align(rm, fm, line_start and p == 0))
    out.extend((len(raw) - q + x, len(raw) - q + x) for x in range(q))
    return out


def _align(rm: str, fm: str, line_start: bool) -> list[tuple[int, int]]:
    """The (first, last) positions of `rm` each character of `fm` comes from."""
    import difflib

    from ..fold import fold_gap

    if len(rm) > _CHUNKS[0] and len(fm) > _CHUNKS[0]:
        for size in _CHUNKS:
            parts = _pieces(rm, size)
            folds = [fold_gap(x, line_start=line_start and k == 0) for k, x in enumerate(parts)]
            if len(parts) > 1 and "".join(folds) == fm:
                out, base = [], 0
                for x, f in zip(parts, folds, strict=True):
                    out.extend((base + a, base + b) for a, b in _align(x, f, False))
                    base += len(x)
                return out
        if len(rm) * len(fm) > 4_000_000:  # no cheap alignment: the whole stretch maps to its whole source
            return [(0, max(len(rm) - 1, 0))] * len(fm)
    work.add("diff_cells", len(rm) * len(fm))
    out = []
    for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, rm, fm, autojunk=False).get_opcodes():
        if tag == "equal":
            out.extend((a0 + d, a0 + d) for d in range(a1 - a0))
        elif b1 > b0:
            out.extend([(a0, max(a1, a0 + 1) - 1)] * (b1 - b0))
    return out


# ------------------------------------------------------------------------------------- building a document


_SUB_DIGITS = str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089")


def _scan_text(segments: list, rules: frozenset[str]) -> tuple[str, list[frozenset[str]], dict[int, str]]:
    """The scan phase of `_tokenize`: the line's segments as one string `u` for the scanner (the script and
    soft-break sentinels in place), `mk` the markup of each of its characters, and `back` the map that gives a
    literal sentinel character back its own in each token."""
    u_parts: list[str] = []
    mk: list[frozenset[str]] = []
    in_sup = False
    run_form = ""
    # the scan alphabet (the sentinels of `u`) is never the text's own: a literal one stands in as an
    # unassigned code point the line does not hold, and takes its own character back in each token
    held = "".join(t for t, m in segments if _SOFT not in m and _MATH_SEG not in m)
    literal = [c for c in _SCAN_CHARACTERS if c in held]
    into = dict(zip(map(ord, literal), _unassigned(held, len(literal)), strict=True)) if literal else {}
    back = {ord(v): chr(k) for k, v in into.items()}
    for text, markup in segments:
        # 1117 11:50/12:40: a lowered non-digit run is its own token, as a raised one is, so the blank beside
        # it can be free
        sup = (
            "sup" in markup
            or (
                "sub" in markup and "space_charged" in rules and "quantity_spec" in rules
                and not any(_is_digit(ch) for ch in text)
            )
        )
        form = "sup" if "sup" in markup else "sub"
        if sup and in_sup and form != run_form and "space_charged" in rules and "quantity_spec" in rules:
            # 1117 17:55(a): a form boundary is a token boundary: raised to lowered (or back) is a form
            # change, the runs stay two tokens
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
            in_sup = False
        if sup and not in_sup:
            u_parts.append(SUP_OPEN)
            mk.append(markup - _TAGS_NOT_MARKUP)
        if not sup and in_sup:
            u_parts.append(SUP_CLOSE)
            mk.append(markup - _TAGS_NOT_MARKUP)
        in_sup = sup
        run_form = form
        if _SOFT in markup:
            u_parts.append(SOFT_BREAK)
            mk.append((markup - _TAGS_NOT_MARKUP) | {_SOFT})
            continue
        if _MATH_SEG not in markup:
            text = text.translate(into)
        u_parts.append(text)
        mk.extend([markup - {_SOFT}] * len(text))
    if in_sup:
        u_parts.append(SUP_CLOSE)
        mk.append(segments[-1][1])
    u = "".join(u_parts)
    return u, mk, back


class _Builder:
    """Collects the text of the page as lines of (text, markup) segments, a block at a time."""

    def __init__(self, rules: frozenset[str], output: bool) -> None:
        self.rules, self.output = rules, output
        self.doc = Document()
        self._parts: list[str] = []  # pieces of Document.text
        self._offset = 0
        self._block_kind, self._block_cell = "text", None
        self._open: list | None = None  # current block: [kind, cell, lines]; a line is a list of segments
        self._line = 0
        self._last_block: int | None = None

    # -- building lines
    def begin(self, kind: str, cell) -> None:
        self.flush()
        self._block_kind, self._block_cell = kind, cell

    def text(self, s: str, markup: frozenset[str], pre: bool = False) -> None:
        if "quantity_spec" in self.rules:
            # spec O1: controls are deleted
            s = "".join(c for c in s if c in "\t\n\r" or unicodedata.category(c) != "Cc")
            if "\\" in s and ("\\$" in s or "\\%" in s):
                s = mathread.escaped_plain(s)
            s = s.translate(_UNIT_CHARACTERS).replace("\\%", "%")  # spec D4/C8: `\%` and `\$` read plain
            if "sub" in markup:
                # spec v1.5c Q43: the digits of a `<sub>` are subscript digits, protected indices
                s = s.translate(_SUB_DIGITS)
        if not s:
            return
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]]]
        lines = self._open[2]
        if pre:
            parts = s.replace("\r\n", "\n").split("\n")
            for k, piece in enumerate(parts):
                if k:
                    lines.append([])
                if piece:
                    lines[-1].append((piece, markup))
            return
        for k, piece in enumerate(re.split(r"([ \t\n\f\r]*\n[ \t\n\f\r]*)", s)):
            if k % 2:  # a run of white space holding a line break
                self._space(lines, markup, soft=True)
                continue
            for j, sub in enumerate(re.split(r"([ \t\f\r]+)", piece)):
                if j % 2:
                    self._space(lines, markup)
                elif sub:
                    lines[-1].append((sub, markup))

    @staticmethod
    def _space(lines, markup, soft: bool = False) -> None:
        seg = lines[-1]
        if seg and seg[-1][0] == " ":
            if soft and _SOFT not in seg[-1][1]:
                seg[-1] = (" ", seg[-1][1] | {_SOFT})
            return
        if not seg:
            return  # no leading space on a line
        seg.append((" ", markup | {_SOFT} if soft else markup))

    def line_break(self) -> None:
        if self._open is None:
            self._open = [self._block_kind, self._block_cell, [[]]]
        self._open[2].append([])

    def flush(self) -> None:
        if self._open is None:
            return
        kind, cell, lines = self._open
        self._open = None
        first = len(self.doc.tokens)
        index = len(self.doc.blocks)
        emitted = False
        for line in lines:
            while line and line[-1][0] == " ":
                line.pop()
            if line and line[-1][0][-1:] in (" ", "\t", "\f"):
                line[-1] = (line[-1][0].rstrip(" \t\f"), line[-1][1])
            while line and not line[0][0].strip(" \t\f"):
                line.pop(0)
            if line and line[0][0][:1] in (" ", "\t", "\f"):
                line[0] = (line[0][0].lstrip(" \t\f"), line[0][1])
            if not line:
                continue
            if emitted:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), cell)
            elif self._last_block is not None:
                self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None)
            self._tokenize(line, index, cell)
            self._line += 1
            emitted = True
        if emitted:
            self.doc.blocks.append(Block(kind, cell, first, len(self.doc.tokens)))
            self._last_block = index

    def _add(self, cls, text, canon, block, line, markup, cell, script="", math=False, soft=False) -> None:
        start = self._offset
        self._offset += len(text)
        self._parts.append(text)
        self.doc.tokens.append(
            Token(
                cls,
                text,
                canon,
                block,
                line,
                start,
                self._offset,
                markup,
                cell,
                script,
                math=math,
                soft=soft,
            )
        )

    def math(self, tex: str, display: bool, markup: frozenset[str]) -> None:
        """A math span is a block of its own, holding one `Math` token that carries its source."""
        self.flush()
        cell, index, first = self._block_cell, len(self.doc.blocks), len(self.doc.tokens)
        if self._last_block is not None:
            self._add(BREAK, "\n", "\n", index, self._line, frozenset(), None)
        self._add(MATH, tex, tex, index, self._line, markup | ({"display"} if display else frozenset()), cell)
        self._line += 1
        self.doc.blocks.append(Block("math", cell, first, len(self.doc.tokens)))
        self._last_block = index

    def _tokenize(self, segments, block, cell) -> None:
        segments, escaped = mathread.unescape(segments, self.rules)
        baseline = "quantity_spec" in self.rules and all(
            "sub" in m or "sup" in m for t, m in segments if t.strip()
        )
        segments, maths = mathread.project_math(segments, escaped, self.rules, self.output, baseline)
        u, mk, back = _scan_text(segments, self.rules)
        self._emit_line(u, mk, back, maths, block, cell)

    def _emit_line(
        self, u: str, mk: list[frozenset[str]], back: dict[int, str], maths: list[str], block: int, cell
    ) -> None:
        """The emit phase of `_tokenize`: scans `u`, folds the records, and adds one token per record with
        the markup common to its span, the math sources `maths` going to the math fill in order."""
        line = self._line

        # the markup of `u` as runs, so the markup common to a span costs one step per run, not per character
        run_at: list[int] = []
        run_mk: list[frozenset[str]] = []
        for x, m in enumerate(mk):
            if not run_mk or m != run_mk[-1]:
                run_at.append(x)
                run_mk.append(m)

        def emit(cls, text, canon, lo, hi, script) -> None:
            if hi > lo:
                seen = run_mk[bisect.bisect_right(run_at, lo) - 1 : bisect.bisect_left(run_at, hi)]
                work.add("emit_runs", len(seen))
                ms = set(seen)
            else:
                ms = {frozenset()}
            both = frozenset.intersection(*ms) - _TAGS_NOT_MARKUP
            if maths and text == _MATH_FILL and any(_MATH_SEG in m for m in ms):
                tex = maths.pop(0)
                self._add(
                    MATH,
                    tex,
                    mathread.reading(tex, "space_charged" in self.rules),
                    block,
                    line,
                    both,
                    cell,
                    script,
                )
                return
            if back:
                text, canon = text.translate(back), canon.translate(back)
            if (
                "quantity_spec" in self.rules and 0 <= lo < hi <= len(u)
                and (
                    (cls == SYM and hi == lo + 1 and u[lo] in _TYPOGRAPHIC_SPACING)
                    or (cls == QTY and "\uff0c" in u[lo:hi])
                )
            ):
                # S2 (03:45) and the fullwidth marks: the fold makes an em dash a `-`; the spacing stays
                # typographic (chain: free from Cased on)
                both = both | {"typo_dash"}
            self._add(
                cls,
                text,
                canon,
                block,
                line,
                both,
                cell,
                script,
                math=any(_MATH_FOLD in m for m in ms),
                soft=cls == SPACE and any(_SOFT in m for m in ms),
            )

        recs: list[tuple] = []
        # in a table cell no `- ` is a list marker
        rules = self.rules | {"in_cell"} if cell is not None else self.rules
        _tokenize_line(u, mk, lambda *r: recs.append(r), output=self.output, rules=rules)
        if "text_fold" in self.rules:
            recs = _fold_records(u, recs, rules, frozenset(x for x, m in enumerate(mk) if _MATH_SEG in m))
        for r in recs:
            emit(*r)

    def finish(self) -> Document:
        self.flush()
        # a wrapped word across a <br>: "-" ending a line, a lowercase Word beginning the next
        if self.output:
            _join_wraps(self.doc, "quantity_spec" in self.rules)
        self.doc.text = "".join(self._parts)
        return self.doc


# ------------------------------------------------------------------------------------------- the HTML walk

_DROP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "li",
        "ul",
        "ol",
        "dl",
        "dt",
        "dd",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "blockquote",
        "pre",
        "figure",
        "form",
        "address",
        "details",
        "summary",
        "fieldset",
        "legend",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "caption",
        "hr",
        "body",
        "html",
        "center",
        "menu",
        "dir",
        "option",
        "select",
        "textarea",
    }
)
_KIND = {
    "h1": "heading",
    "h2": "heading",
    "h3": "heading",
    "h4": "heading",
    "h5": "heading",
    "h6": "heading",
    "li": "li",
    "figcaption": "caption",
    "caption": "caption",
    "pre": "pre",
    "dt": "text",
    "dd": "text",
}
_MARKUP = {
    "b": "b",
    "strong": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "ins": "u",
    "s": "s",
    "strike": "s",
    "del": "s",
    "mark": "mark",
    "sup": "sup",
    "sub": "sub",
    "code": "code",
    "tt": "code",
}
_HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?=;|$)", re.I
)
_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_HINT = re.compile(r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<template|<noscript", re.I)
_ALT_HINT = re.compile(r"<img\b[^<>]*\balt\s*=|!\[", re.I)


_STRAY_LT = re.compile(r"<(?=[A-Za-z][^<>]*(?:<|\Z))")


_OPEN_TITLE = re.compile(r"<title\b[^>]*>", re.I)
_CLOSE_TITLE = re.compile(r"</title", re.I)


def _parse(h: str, stray_lt: bool = False):
    if stray_lt:
        h = _STRAY_LT.sub("&lt;", h)  # `x <y then`: a `<` and a letter that no `>` closes is text, not a tag
    root = html5lib.parse(h, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():  # MathML and SVG elements keep a namespace: read by local name
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    return root


def _is_hidden(el) -> bool:
    attrs = el.attrib
    if "hidden" in attrs:
        return True
    if el.tag == "input" and attrs.get("type", "").strip().lower() == "hidden":
        return True
    style = attrs.get("style")
    return bool(style and _HIDDEN_STYLE.search(style))


def _walk(root, drop) -> Iterator[tuple[str, object]]:
    """Events ("start", el), ("text", str), ("end", el) of the tree under `root` in document order; an element
    `drop(el)` is true of is skipped with everything in it."""
    if drop(root):
        return
    yield "start", root
    if root.text:
        yield "text", root.text
    stack = [(root, iter(list(root)))]
    while stack:
        el, it = stack[-1]
        for child in it:
            if not isinstance(child.tag, str) or drop(child):
                if child.tail:
                    yield "text", child.tail
                continue
            yield "start", child
            if child.text:
                yield "text", child.text
            stack.append((child, iter(list(child))))
            break
        else:
            stack.pop()
            yield "end", el
            if stack and el.tail:
                yield "text", el.tail


def _prepare_tree(h: str, rules: frozenset[str]):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree with each math element collapsed to its source, and the predicate of hidden elements.
    Returns `(h, root, maths, hidden)`."""
    if "visibility" in rules and "<" in h:
        # G (B12): an unclosed `<title>` hides nothing
        h = _OPEN_TITLE.sub(lambda m: "<div>" if not _CLOSE_TITLE.search(h, m.end()) else m[0], h)
    root = _parse(h, "stray_lt" in rules)
    maths: dict[int, str] = {}
    bare: set[int] = set()  # the <math> elements that hold only TeX text
    for el in list(root.iter("math")):  # a math element is its source: its children are not text
        maths[id(el)] = _math_source(el)
        if (
            "space_charged" in rules and len(el) == 0 and el.attrib.get("display") != "block"
            and maths[id(el)] and "$" not in maths[id(el)]
        ):
            # 1350 (B): bare TeX in a <math> element reads like the `$..$` form, inside its line
            bare.add(id(el))
        el.text = None
        for kid in list(el):
            el.remove(kid)
    hidden = (
        (lambda el: el.tag in _DROP_TAGS or _is_hidden(el))
        if "visibility" in rules
        else (lambda el: el.tag in ("script", "style", "head", "title"))
    )
    return h, root, maths, hidden, bare


def _traverse(
    root, hidden, b: _Builder, rules: frozenset[str], maths: dict[int, str], bare: set[int],
) -> None:
    """The visibility traversal of `read`: walks the visible events of `root` in document order and feeds
    the builder `b` text, block/cell/list boundaries, breaks and math, tracking markup, tables and lists."""
    markup: list[frozenset[str]] = [frozenset()]
    cell_stack: list[list[int]] = []  # per open table: [table_id, row, col]
    tables = 0
    lists: list[list] = []  # per open list: [ordered, next number]
    cell_now: list = [None]
    pre = 0
    for event, x in _walk(root, hidden):
        if event == "text":
            s = x
            if "alt_text_out" not in rules:
                s = _MD_IMAGE.sub(lambda m: f" {m[1]} ", s)
            elif "![" in s:
                s = _MD_IMAGE.sub(" ", s)
            b.text(s, markup[-1], pre=bool(pre))
            continue
        el = x
        tag = el.tag
        if event == "start":
            m = _MARKUP.get(tag)
            markup.append(markup[-1] | {m} if m else markup[-1])
            if tag == "table":
                tables += 1
                cell_stack.append([tables, -1, -1, set()])
                b.begin("text", None)
            elif tag == "tr":
                if cell_stack:
                    cell_stack[-1][1] += 1
                    cell_stack[-1][2] = -1
                b.begin("text", None)
            elif tag in ("td", "th"):
                if cell_stack:
                    st = cell_stack[-1]
                    st[2] += 1
                    while (st[1], st[2]) in st[3]:      # a slot an earlier rowspan holds
                        st[2] += 1
                    cell_now.append((st[0], st[1], st[2]))
                    b.begin("cell", cell_now[-1])
                    cs, rs = (_span(el, k) for k in ("colspan", "rowspan"))
                    if cs > 1 and "row_windows" in rules:
                        # B: a spanning cell is ONE cell: the seam after it is one blank (chain._seams)
                        markup[-1] = markup[-1] | {f"colspan{cs}"}
                    st[3].update((st[1] + dr, st[2] + dc) for dr in range(rs) for dc in range(cs))
                    st[2] += cs - 1
                else:
                    b.begin("text", cell_now[-1])
            elif tag == "br":
                b.line_break()
            elif tag == "wbr":
                pass
            elif tag in ("ol", "ul"):
                lists.append(
                    [
                        tag == "ol",
                        int(el.attrib["start"]) if el.attrib.get("start", "").lstrip("-").isdigit() else 1,
                    ]
                )
                b.begin("text", cell_now[-1])
            elif tag == "li":
                b.begin("li", cell_now[-1])
                if lists and lists[-1][0]:
                    # 1117: the number a browser draws is no printed text under space_charged (a gold '3. X'
                    # must be printed)
                    if "space_charged" not in rules:
                        b.text(f"{lists[-1][1]}. ", markup[-1])
                    lists[-1][1] += 1
            elif tag in _BLOCK_TAGS or tag in ("figcaption",):
                b.begin(_KIND.get(tag, "text"), cell_now[-1])
                if tag == "pre":
                    pre += 1
            elif tag == "img":
                if "alt_text_out" not in rules and (alt := el.attrib.get("alt")):
                    b.text(f" {alt} ", markup[-1])
                else:
                    b.text(" ", markup[-1])
            elif tag == "input":
                typ = el.attrib.get("type", "").strip().lower()
                if typ in ("checkbox", "radio"):
                    b.text(f" {'☒' if 'checked' in el.attrib else '☐'} ", markup[-1])
                elif (v := el.attrib.get("value")) is not None and typ not in ("hidden",):
                    b.text(f" {v} ", markup[-1])
            elif tag in ("checked", "unchecked"):
                b.text(f" {'☒' if tag == 'checked' else '☐'} ", markup[-1])
            elif tag == "math" and id(el) in bare:
                b.text(f"${maths[id(el)]}$", markup[-1])
            elif tag == "math":
                b.math(maths[id(el)], el.attrib.get("display") == "block", markup[-1])
            continue
        # end
        markup.pop()
        if tag in ("td", "th"):
            if cell_stack:
                cell_now.pop() if len(cell_now) > 1 else None
            b.begin("text", cell_now[-1])
        elif tag == "table":
            if cell_stack:
                cell_stack.pop()
            b.begin("text", cell_now[-1])
        elif tag in ("ol", "ul"):
            if lists:
                lists.pop()
            b.begin("text", cell_now[-1])
        elif tag in _BLOCK_TAGS or tag in ("figcaption", "li", "tr"):
            if tag == "pre" and pre:
                pre -= 1
            b.begin("text", cell_now[-1])


def read(h: str, *, rules: Iterable[str] | None = None, output: bool = True) -> Document:
    """The document D of an output's HTML. Raises `MalformedOutput` when `h` is not a string. `rules`
    names the reader's rules in force (default: all of `RULES`)."""
    if not isinstance(h, str):
        raise MalformedOutput(f"html must be a string, not {type(h).__name__}: {h!r:.80}")
    rules = _rules(rules)
    before = work.snapshot()
    h, root, maths, hidden, bare = _prepare_tree(h, rules)
    b = _Builder(rules, output)
    _traverse(root, hidden, b, rules, maths, bare)
    doc = b.finish()
    work.check_read(len(h), before)
    return doc


def _span(el, name: str) -> int:
    v = el.attrib.get(name, "1").strip()
    return min(int(v), 1000) if v.isdigit() and int(v) > 0 else 1


# ---------------------------------------------------------------------------------------------- gold text


def tokenize(s: str, *, output: bool = False, rules: Iterable[str] | None = None) -> list[Token]:
    """The tokens of a plain string (a test's gold, or text that carries no markup): lines split at "\\n" and
    U+2029, `Break` between them, the same classes as `read`. A gold string has no `Wrap`."""
    rules = _rules(rules)
    b = _Builder(rules, output)
    for k, piece in enumerate(re.split("[\n ]", s)):
        if k:
            b.line_break()
        b.text(piece, frozenset(), pre=True)
    b.flush()
    toks = b.finish().tokens
    return [
        t if t.block < 0
        else Token(
            t.cls,
            t.text,
            t.canon,
            -1,
            -1,
            t.start,
            t.end,
            t.markup,
            None,
            t.script,
            math=t.math,
            soft=t.soft,
        )
        for t in toks
    ]


# --------------------------------------------------------------------------------- hiding, for the scorer


# Note: a CDATA section, like any other `<![`, is a bogus comment in an HTML body, which ends at the first ">"
# and is hidden; in svg or math a CDATA section is a section, and its text is text.
_CDATA = re.compile(r"<!\[")
_FOREIGN = re.compile(r"<(svg|math)\b.*?</\1\s*>", re.I | re.S)
_CDATA_SECTION = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)
_CDATA_BODY = re.compile(r"<!\[[^>]*>")


def has_cdata(h: str) -> bool:
    """Whether `h` holds a `<![`: a CDATA section, or a conditional comment such as `<![if !IE]>`."""
    return bool(_CDATA.search(h))


def hide_cdata(h: str) -> str:
    """`h` with each `<![` bogus comment of an HTML body (CDATA among them) taken out, and each CDATA section
    in svg or math written as its text, as the HTML5 parser reads them; the rest of the page as it was."""
    h = _FOREIGN.sub(lambda m: _CDATA_SECTION.sub(lambda c: _html.escape(c[1], quote=False), m[0]), h)
    return _CDATA_BODY.sub("", h)


@functools.lru_cache(maxsize=256)
def visible_html(h: str, *, hidden: bool = True, alt: bool = True) -> str:
    """`h` as HTML with the text a page hides taken out (`hidden`) and image alt text taken out (`alt`);
    unchanged when it holds none. `views.html` calls it with both on: CDATA, a `hidden` attribute,
    `display:none` or `visibility:hidden` styles, `<template>` and `<noscript>`, and every image's alt text
    (an `alt` attribute or a markdown image), are gone before any text view is read."""
    if hidden and has_cdata(h):
        h = hide_cdata(h)
    wants_hidden = hidden and _HINT.search(h)
    wants_alt = alt and _ALT_HINT.search(h)
    if not (wants_hidden or wants_alt):
        return h
    root = _parse(h)
    changed = False
    if wants_hidden:
        for parent in list(root.iter()):
            for child in list(parent):
                if (
                    isinstance(child.tag, str)
                    and child.tag in ("template", "noscript")
                    or (isinstance(child.tag, str) and _is_hidden(child))
                ):
                    _remove(parent, child)
                    changed = True
    if wants_alt:
        for el in root.iter("img"):
            if "alt" in el.attrib:
                del el.attrib["alt"]
                changed = True
    out = h
    if changed or ("![" in h):
        body = root.find("body")
        out = _serialize(body if body is not None else root)
    if alt and "![" in out:
        out = _MD_IMAGE.sub(" ", out)
    return out


def _remove(parent, child) -> None:
    """Takes `child` out of `parent`, keeping the text that follows it."""
    tail = child.tail or ""
    kids = list(parent)
    i = kids.index(child)
    if i:
        kids[i - 1].tail = (kids[i - 1].tail or "") + tail
    else:
        parent.text = (parent.text or "") + tail
    parent.remove(child)


def _serialize(el) -> str:
    from html5lib.serializer import HTMLSerializer
    from html5lib.treewalkers import getTreeWalker

    walker = getTreeWalker("etree")(el)
    ser = HTMLSerializer(
        omit_optional_tags=False,
        quote_attr_values="always",
        minimize_boolean_attributes=False,
        use_trailing_solidus=False,
        escape_lt_in_attrs=True,
        resolve_entities=False,
        strip_whitespace=False,
    )
    s = "".join(ser.serialize(walker))
    return re.sub(r"^<body[^>]*>|</body>$", "", s)
