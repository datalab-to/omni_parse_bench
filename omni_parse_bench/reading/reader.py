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
from dataclasses import dataclass, field
from collections.abc import Iterable, Iterator

import html5lib
import regex

from omni_parse_bench import work
from omni_parse_bench.math import mathread, quantity
from omni_parse_bench.reading.views import MalformedOutput

# ------------------------------------------------------------------------------------------ token classes

WORD, QTY, SYM, SPACE, BREAK, MARK, WRAP, MATH = (
    "Word",
    "Qty",
    "Sym",
    "Space",
    "Break",
    "Mark",
    "Wrap",
    "Math",
)
CLASSES = (WORD, QTY, SYM, SPACE, BREAK, MARK, WRAP, MATH)
CONTENT = frozenset(
    {WORD, QTY, SYM, MATH}
)  # the tokens a candidate is identified by: not Mark, Space, Break, Wrap

# The four script classes of section 8 of the design, for a letter's cluster.
SPACED, HANGUL, CHARACTER, PHRASE = "spaced", "hangul", "character", "phrase"

RULES = (
    "row_windows",
    "visibility",
    "alt_text_out",
    "cell_windows",
    "sup_exponent",
    "tokens",
    "text_fold",
    "leading_dot",
    "math_spans",
    "qty_spaced_suffix",
    "unit_exponent_dash",
    "qty_suffix_across_sup",
    "dash_signs",
    "unit_after_number",
    "wrap_flat",
    "stray_lt",
    "fullwidth_marks",
    "mark_space",
    "bullet_free",
    "math_across_markup",
    "quantity_spec",
    "separator_dash",
    "space_charged",
    "window_edges",
)


@dataclass(frozen=True, slots=True)
class Token:
    cls: str  # one of CLASSES
    text: str  # as written (a `Wrap` is "-" and its line break "\n")
    canon: str  # a Qty's spelling with its exponent as `^`, width and minus variants folded; else `text`
    block: int  # index of the block in the document (-1 for a gold string)
    line: int  # index of the line within the document (-1 for a gold string)
    start: int  # offsets of `text` in `Document.text`
    end: int
    markup: frozenset[str]  # inline formatting every character of it carries (`b`, `i`, `sup`, ...)
    cell: tuple[int, int, int] | None = None  # (table, row, column) of the cell it sits in
    script: str = ""  # a Word of one cluster in an unsegmented script: its class
    # a `Space` that is a source line break inside a text node: it reads as a Space and binds like one (W2a;
    # Q14 is the <br> only)
    soft: bool = False
    # in a literal reading: the token lies inside a span the paired reading reads as math (spec v1.5m M1)
    math: bool = False


@dataclass(frozen=True, slots=True)
class Block:
    kind: str  # p, heading, li, cell, caption, pre, math, text
    cell: tuple[int, int, int] | None
    first: int  # index into `Document.tokens` of its first token
    last: int  # one past its last


@dataclass(slots=True)
class Document:
    tokens: list[Token] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    text: str = ""  # every token's text, in order; `Break` is "\n"

    def content(self) -> list[Token]:
        return [t for t in self.tokens if t.cls in CONTENT]

    def visible_characters(self) -> int:
        """The number of characters the page shows: every token's text but the breaks."""
        return sum(len(t.text) for t in self.tokens if t.cls != BREAK)

    def crosses_cell(self, i: int, j: int) -> bool:
        """Whether the window of tokens `i..j` (inclusive) holds content of two different cells, or of a
        cell and of text outside every cell. With `cell_windows` off nothing crosses."""
        return crosses_cell(self.tokens, i, j)


def crosses_cell(tokens: list[Token], i: int, j: int, *, rules: Iterable[str] | None = None) -> bool:
    if "cell_windows" not in _rules(rules):
        return False
    seen = {t.cell for t in tokens[i : j + 1] if t.cls in CONTENT}
    return len(seen) > 1


def _rules(rules: Iterable[str] | None) -> frozenset[str]:
    if rules is None:
        return frozenset(RULES)
    rules = frozenset(rules)
    # `math_fold`, `in_cell` and `math_reading` are reading markers, not rules
    if unknown := rules - set(RULES) - {"math_fold", "in_cell", "math_reading"}:
        raise KeyError(f"unknown rule {sorted(unknown)}; known: {RULES}")
    return rules


# ------------------------------------------------------------------------------------------------- scripts

_HAN = regex.compile(r"\p{Script=Han}")
_KANA = regex.compile(r"[\p{Script=Hiragana}\p{Script=Katakana}ーｰ]")
_HANGUL = regex.compile(r"\p{Script=Hangul}")
_PHRASE = regex.compile(
    r"[\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Myanmar}\p{Script=Tibetan}]"
)
_CLUSTER = regex.compile(r"\X")


@functools.lru_cache(maxsize=4096)
def script_class(ch: str) -> str:
    """The class of the script of a letter (the base of a cluster): `spaced`, `hangul`, `character` (Han and
    kana) or `phrase`. Combining marks, ZWJ and ZWNJ take the class of their base, so callers pass
    the base."""
    if _HAN.match(ch) or _KANA.match(ch):
        return CHARACTER
    if _HANGUL.match(ch):
        return HANGUL
    if _PHRASE.match(ch):
        return PHRASE
    return SPACED


@functools.lru_cache(maxsize=4096)
def _code_cluster(ch: str) -> bool:
    """Stable Code classifier, shared across the repeated starts scanned on one line."""
    return script_class(ch) != SPACED


def _is_letter(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "L"


def _is_mark(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "M"


def _is_digit(ch: str) -> bool:
    return unicodedata.category(ch) == "Nd"


def _digit_zero(ch: str) -> int:
    """The code point of the zero of the digit's own run of ten (so two digits are of one script when these
    agree); full-width digits count as ASCII."""
    z = ord(ch) - unicodedata.digit(ch)
    return 0x30 if z == 0xFF10 else z


def _glues(ch: str) -> bool:
    """Whether the character glues to a neighbouring number when it is a spaced script's letter, a digit or a
    combining mark: the characters of a run that makes a Word of `x123y`."""
    return _is_digit(ch) or _is_mark(ch) or (_is_letter(ch) and script_class(ch) == SPACED)


# ---------------------------------------------------------------------------------------------- quantities

# Note: the suffixes a number may carry glued to its digits (no space): a published table. SI base units with
# every SI prefix, common units, and magnitudes. Letters glued to digits that are not in it make the whole run
# a `Word` (`5pm`, `A4`, `10kgs`).
_SI_UNITS = (
    "m",
    "g",
    "s",
    "A",
    "K",
    "mol",
    "cd",
    "Hz",
    "N",
    "Pa",
    "J",
    "W",
    "C",
    "V",
    "F",
    "Ω",
    "S",
    "Wb",
    "T",
    "H",
    "lm",
    "lx",
    "Bq",
    "Gy",
    "Sv",
    "L",
    "l",
    "B",
    "b",
    "bit",
    "Wh",
    "eV",
    "bar",
)
_SI_PREFIXES = (
    "",
    "Y",
    "Z",
    "E",
    "P",
    "T",
    "G",
    "M",
    "k",
    "h",
    "da",
    "d",
    "c",
    "m",
    "µ",
    "μ",
    "n",
    "p",
    "f",
    "a",
    "z",
    "y",
)
_COMMON_UNITS = (
    "kg",
    "mm",
    "km",
    "ml",
    "lb",
    "oz",
    "in",
    "ft",
    "mi",
    "yd",
    "cm",
    "min",
    "sec",
    "hr",
    "h",
    "yr",
    "px",
    "pt",
    "dpi",
    "rpm",
    "mph",
    "kph",
    "psi",
    "atm",
    "cal",
    "kcal",
    "ppm",
    "ppb",
    "mmHg",
    "°C",
    "°F",
    "°",
    "KB",
    "MB",
    "GB",
    "TB",
    "KiB",
    "MiB",
    "GiB",
    "TiB",
    "gal",
    "pc",
    "ha",
    "rad",
    "sr",
)
_MAGNITUDES = ("k", "K", "M", "B", "bn", "mn", "十", "百", "千", "万", "億", "兆")
QTY_SUFFIX: frozenset[str] = frozenset(
    {p + u for u in _SI_UNITS for p in _SI_PREFIXES} | set(_COMMON_UNITS) | set(_MAGNITUDES)
)
_CJK_MAGNITUDES = frozenset(s for s in _MAGNITUDES if not s.isascii())
_SPEC_UNITS = ("mM", "\u03bcM", "nM")  # spec v1.5 D16: the signed table adds these to U
_TRADITIONAL_MAGNITUDES = ("萬", "亿")  # with qty_spaced_suffix the other CJK spellings bind too
_CJK_MAGNITUDES_SPACED = _CJK_MAGNITUDES | frozenset(_TRADITIONAL_MAGNITUDES)
_CJK_FIRST = frozenset(s[0] for s in _CJK_MAGNITUDES_SPACED)


def _blank(c: str) -> bool:
    """A space the number and its CJK magnitude may be written with: a plain or no-break space, or the line
    break of the source text (HTML reads it as a space); a `<br>` is not one."""
    return (c.isspace() and c not in "\n\r\u2028\u2029") or c == SOFT_BREAK
_SUFFIX_BY_LENGTH = tuple(sorted(QTY_SUFFIX, key=lambda s: (-len(s), s)))
_SUFFIX_FIRST = frozenset(s[0] for s in QTY_SUFFIX)

_SIGNS = frozenset("-−－﹣+＋±∓")
_MINUS = frozenset("-−－﹣")
# an em or en dash, and the fullwidth CJK punctuation: a space beside them is typographic
_TYPOGRAPHIC_SPACING = frozenset(
    "\u2013\u2014\uff0c\u3002\uff1b\uff1a\uff01\uff1f\u3001\uff08\uff09\uff3b\uff3d\uff5b\uff5d\u3010\u3011\u300c\u300d\u300e\u300f\u3008\u3009\u300a\u300b"
)
_DASH_FOLD = str.maketrans(dict.fromkeys("‐‑‒–—―﹣－", "-"))  # the fold writes these "-": signs too
_PERCENT = frozenset("%‰")
_THIN = frozenset("  ")
_RAISED_DOTS = frozenset("·∙・･")
_LEAD_DOTS = frozenset(".．·∙・･")  # spec section 2.2: DOT in decimal position, a leading one too
_DECIMAL_POINTS = frozenset(".,'．·∙")  # between two digits; the last three are decimal-point variants
_SUP_DIGITS = quantity._SUP_GLYPHS
_SUP_MINUS = "⁻"
_SUP_GLYPH_CHARS = frozenset("⁻" + quantity.SUP_DIGITS)
# spec N2: the squared and cubed unit symbols read as unit + Exponent (`㎡` is `m²`), not as NFKC's `m2`
_SQUARED_UNITS = {
    ord(k): v for k,
    v in {
        "㎡": "m²", "㎥": "m³", "㎠": "cm²", "㎢": "km²", "㎟": "mm²", "㎦": "km³", "㎤": "cm³", "㎣": "mm³",
    }.items()
}
# A character that, directly before a sign, makes it a sign: a start of line, space, opening bracket, "=", an
# operator or a CJK character. After a letter or a digit with no space a sign is a `Sym`.
_SIGN_BEFORE = frozenset("([{<=:;,/*×÷^|&~\"'“‘«¿¡")

# The scan alphabet: characters of `u`, the line the scanner reads, that no text can be (a literal one in a
# line is replaced by an unassigned stand-in the line does not hold, and takes its own character back in each
# token).
SUP_OPEN, SUP_CLOSE = "﷐", "﷑"  # wrap a <sup> run on the raw line, so a scan sees it
# a source line break inside a text node (not a <br>); before the scan it is a segment tagged `_SOFT`
SOFT_BREAK = "﷒"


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

_FOOTNOTE_BRACKET = regex.compile(r"\[\^\s*\w{1,3}\s*\]|\[\s*\d{1,3}\s*\]")
_FOOTNOTE_LIST = regex.compile(r"\[\s*\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})+\s*\]")  # `[12, 13]`, `[3-5]`
_FOOTNOTE_ANY = regex.compile(_FOOTNOTE_BRACKET.pattern + "|" + _FOOTNOTE_LIST.pattern)
_SUP_MARK = regex.compile(rf"{SUP_OPEN}\s*(?:\d{{1,3}}|[*†‡§¶#]{{1,3}})\s*{SUP_CLOSE}")
_SUP_EXPONENT = regex.compile(rf"{SUP_OPEN}\s*([-−]?\d+)\s*{SUP_CLOSE}")


def _canon_digit(ch: str) -> str:
    return "0123456789"[ord(ch) - 0xFF10] if "０" <= ch <= "９" else ch


_DOUBLE_BLANK = regex.compile(r"\u00a0 | \u00a0")


def qty_canon(text: str) -> str:
    """A quantity's spelling for comparison: both superscript forms of an exponent written `^`, full-width
    digits as ASCII, minus variants as "-", decimal-point variants as ".", the space of a spaced sign and the
    markers of a `<sup>` removed. Digit scripts, thousands separators and case are left as written:
    equality is by spelling, never by value."""
    out: list[str] = []
    text = _DOUBLE_BLANK.sub(" ", text)  # v1.5n G6: a no-break space beside a plain space is the one blank
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == SUP_OPEN:
            j = text.find(SUP_CLOSE, i)
            body = text[i + 1 : j].strip()
            out.append(
                "^" + ("-" if body[:1] in _MINUS else "") + "".join(map(_canon_digit, body.lstrip("-−")))
            )
            i = j + 1
            continue
        if c in _SUP_DIGITS or c == _SUP_MINUS:
            j = i
            while j < n and (text[j] in _SUP_DIGITS or (j == i and text[j] == _SUP_MINUS)):
                j += 1
            out.append(
                "^"
                + ("-" if c == _SUP_MINUS else "")
                + "".join(_SUP_DIGITS[x] for x in text[i:j] if x in _SUP_DIGITS)
            )
            i = j
            continue
        if c.isspace():
            # the gap of a spaced sign; a grouping space is content
            if "".join(out) in ("-", "+", "±", "∓"):
                i += 1
                continue
            out.append(c)
            i += 1
            continue
        if c in _MINUS:
            out.append("-")
        elif c in "＋":
            out.append("+")
        elif c in "．·∙・･":
            out.append(".")
        else:
            out.append(_canon_digit(c))
        i += 1
    return "".join(out)


def _digit_run(u: str, i: int) -> int:
    """The end of the digits of one script starting at `i` (== `i` when there are none)."""
    n = len(u)
    if i >= n or not _is_digit(u[i]):
        return i
    zero, j = _digit_zero(u[i]), i + 1
    while j < n and _is_digit(u[j]) and _digit_zero(u[j]) == zero:
        j += 1
    return j


_DATE = re.compile(
    r"(?:(?P<a>\d{1,2})(?P<s>[/.\-])(?P<b>\d{1,2})(?P=s)(?P<y>\d{2,4})|(?P<y1>\d{4})(?P<s1>[/.\-])(?P<c>\d{1,2})(?P=s1)(?P<d>\d{1,2}))"
)


def _date_fields(m) -> bool:
    """Spec section 2.3: a date has a month of 1-12 and a day of 1-31 (either order, no calendar check) and a
    year of two to four digits (exactly four when it comes first); both separators are one of `/`, `-`,
    `.`."""
    if m["y1"]:
        x, y = int(m["c"]), int(m["d"])
    else:
        x, y = int(m["a"]), int(m["b"])
    return (1 <= x <= 12 and 1 <= y <= 31) or (1 <= x <= 31 and 1 <= y <= 12)


def _qty_end(
    u: str,
    i: int,
    sign_ok: bool,
    sup_exponent: bool = True,
    spaced_ok: bool = False,
    dot: bool = False,
    spaced_suffix: bool = False,
    exponent: bool = False,
    spaced_unit: bool = False,
    spec: bool = False,
) -> tuple[int | None, int]:
    """Where the quantity starting at `i` ends (see `_qty_one`), extended over a fraction chain `a/b/c`
    (iteratively: a long run of slashes must not recurse)."""
    code_tail = (
        spec and not exponent and i >= 2 and u[i - 1] in _MINUS and _is_letter(u[i - 2]) and u[i] != u[i - 1]
    )
    j, core = _qty_one(
        u, i, sign_ok, sup_exponent, spaced_ok, dot, spaced_suffix, exponent, spaced_unit, spec,
    )
    if j is None:
        return None, core
    if (
        code_tail and j > core
        and regex.fullmatch(r"[ \u00a0\u202f\u2009]\p{L}[\u00b2\u00b3\u00b9\u2070-\u2079\u207b]+", u[core:j])
    ):
        # H2: a one-letter unit with an exponent glyph after the digits of a code is no unit of them (`Q-3
        # m²`); a multi-letter one binds (W6: `RNA-400 mL`)
        j, core = _qty_one(u, i, sign_ok, sup_exponent, spaced_ok, dot, spaced_suffix, exponent, False, spec)
        if j is None:
            return None, core
    n = len(u)
    if spec and (j != core or _DATE.fullmatch(u, i, j)):
        return j, core  # spec section 2.3: a fraction is one `a/b` of two bare numbers
    if code_tail:
        # H2 (R3): the digits after the hyphen of a code are its tail (`J-800/50` is `J800/50` with a hyphen):
        # no fraction
        return j, core
    while j < n and u[j] in "/\u2044":
        r, _ = _qty_one(
            u, j + 1, False, sup_exponent, False, dot, spaced_suffix, False, spaced_unit, spec, True,
        )
        if r is None:
            break
        j = r
        if spec:
            break
    return j, core


def _qty_prefix(
    u: str, i: int, sign_ok: bool, spaced_ok: bool, dot: bool, spaced_unit: bool, spec: bool
) -> int | None:
    """Phase 1 of `_qty_one`: where the number of the quantity starting at `i` begins, after its sign, ISO
    code or currency sign and a leading dot; None when a sign is there that may not start a quantity."""
    n, j = len(u), i
    if j < n and u[j] in _SIGNS:
        if not sign_ok:
            return None
        j += 1
        if j < n and u[j].isspace() and spaced_ok:
            k = j
            while k < n and u[k].isspace():
                k += 1
            if k < n and (
                _is_digit(u[k])
                or unicodedata.category(u[k]) == "Sc"
                or (dot and u[k] in _LEAD_DOTS and k + 1 < n and _is_digit(u[k + 1]))
            ):
                j = k
    if (
        spec and j > i and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper()
        and _digit_after_code(u, j + 3, dot)
    ):
        # spec v1.5 W3m: a sign before an ISO code before its number (`-USD5`) is the sign of that quantity,
        # as `-$5`
        j += 3
        if j < n and u[j] in _SPACE_BEFORE_UNIT:
            j += 1
    elif j < n and unicodedata.category(u[j]) == "Sc":
        j += 1
        if (
            spaced_unit
            and j + 1 < n
            and u[j] in _SPACE_BEFORE_UNIT
            and (
                _is_digit(u[j + 1])
                or (dot and u[j + 1] in _LEAD_DOTS and j + 2 < n and _is_digit(u[j + 2]))
                or (spec and u[j + 1] in _SIGNS and j + 2 < n and _is_digit(u[j + 2]))
                # SS1b: `$ − 5`
                or (
                    spec and u[j + 1] in _SIGNS and j + 3 < n and u[j + 2] in _SPACE_BEFORE_UNIT
                    and _is_digit(u[j + 3])
                )
            )
        ):
            # `$ 45`, `$ .5`, `$ -5`: one space between a currency sign and its number (signed or not) is
            # inside the quantity (W9)
            j += 1
    if j > i and j < n and u[j] in _SIGNS and u[j - 1] not in _SIGNS and j + 1 < n and _is_digit(u[j + 1]):
        j += 1  # a sign after the currency sign: `$-5` is the quantity `-$5` (spec section 2.5, R2-9/O5)
    elif (
        spec and j > i and j + 2 < n and u[j] in _SIGNS and u[j - 1] not in _SIGNS
        and u[j + 1] in _SPACE_BEFORE_UNIT and _is_digit(u[j + 2])
    ):
        # SS1b: a sign, one blank and the number after a currency sign: `$ − 5` (no left operand: the
        # currency)
        j += 2
    if dot and j + 1 < n and u[j] in _LEAD_DOTS and _is_digit(u[j + 1]):
        j += 1  # a leading-dot decimal: `.5`
    return j


def _qty_date(u: str, i: int, j: int, spec: bool, second: bool) -> int | None:
    """Phase 2 of `_qty_one`: the end of a protected date at `j` when nothing was consumed before it
    (`j == i`), else None. The second part of a fraction is no date."""
    if spec and j == i and not second:
        m = _DATE.match(u, j)
        if m and _date_fields(m) and not (m.end() < len(u) and _glues(u[m.end()])):
            return m.end()
    return None


def _qty_digits(u: str, j: int, spec: bool) -> int | None:
    """Phase 3 of `_qty_one`: the end of the digits of one script starting at `j` with their group and decimal
    separators; None when there are no digits."""
    n = len(u)
    d = _digit_run(u, j)
    if d == j:
        return None
    zero = _digit_zero(u[j])
    first_len = d - j
    j = d
    seen_point = False
    while (
        j + 1 < n
        and (u[j] in _DECIMAL_POINTS or u[j] in _THIN or (spec and u[j] == "\u2019"))
        and _is_digit(u[j + 1])
        and _digit_zero(u[j + 1]) == zero
    ):
        if spec:
            if u[j] == "," and seen_point:
                # spec v1.5 D14: a comma after a decimal point separates two numbers (`12.5,3`, `1.066,50`)
                break
        elif u[j] == "," and _digit_run(u, j + 1) - (j + 1) >= 4:
            break  # a comma before four digits or more is no number separator (`7,2016`): punctuation
        seen_point |= u[j] in _DECIMAL_POINTS and u[j] != ","
        if spec and u[j] in "'\u2019" and (first_len > 3 or _digit_run(u, j + 1) - (j + 1) != 3):
            # spec section 2.2 (Q32): an apostrophe groups only a 1-3 digit first group and exactly three
            # digits
            break
        j = _digit_run(u, j + 1)
    return j


def _qty_exponent(u: str, j: int, sup_exponent: bool) -> int:
    """Phase 4 of `_qty_one`: the end of the exponent of the number ending at `j` (`e5`, a superscript run or
    glyphs), or `j` when it has none."""
    n = len(u)
    if j < n and u[j] in "eE":
        k = j + 1
        if k < n and u[k] in "+-−":
            k += 1
        e = _digit_run(u, k)
        if e > k:
            j = e
    elif sup_exponent and j < n and u[j] == SUP_OPEN and (m := _SUP_EXPONENT.match(u, j)):
        j = m.end()
    elif sup_exponent and j < n and (u[j] in _SUP_DIGITS or u[j] == _SUP_MINUS):
        k = j + 1 if u[j] == _SUP_MINUS else j
        e = k
        while e < n and u[e] in _SUP_DIGITS:
            e += 1
        if e > k:
            j = e
    return j


def _qty_suffix(
    u: str,
    j: int,
    core: int,
    sup_exponent: bool,
    dot: bool,
    spaced_suffix: bool,
    exponent: bool,
    spaced_unit: bool,
    spec: bool,
) -> tuple[int, bool]:
    """Phase 5 of `_qty_one`: the end of the quantity after the suffix (percent, currency, ISO code, unit,
    magnitude) of the number whose core ends at `core`, and whether that end is final (a `return` of the
    recogniser: the next unit or the prefix of the next number, not a suffix)."""
    n = len(u)
    if exponent and j < n and u[j] == SUP_CLOSE:
        return j, True  # the end of a superscript exponent: what follows is the next unit
    if exponent and any(
        u.startswith(x, j) and not (j + len(x) < n and _glues(u[j + len(x)])) for x in _SUFFIX_BY_LENGTH
    ):
        return j, True
    if (
        j < n and (
            u[j] in _PERCENT
            or (unicodedata.category(u[j]) == "Sc" and not (spec and _digit_after_code(u, j + 1, dot)))
        )
    ):
        # (spec v1.5k Q6: not before a number, whose prefix it is) (spec v1.5 D17: a currency sign glued after
        # a number binds too)
        j += 1
    elif (
        spec and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper()
        and _digit_after_code(u, j + 3, dot)
    ):
        # spec v1.5 W3m: `100USD12` is `100$12`: the code is the prefix of the number that follows, not a
        # suffix
        return j, True
    elif spec and u[j : j + 3] in quantity.ISO4217 and u[j : j + 3].isupper() and not _glues_or_underscore(
        u[_visible(u, j + 3) : _visible(u, j + 3) + 1]
    ) and not (
        u[j + 3 : j + 4] in _SPACE_BEFORE_UNIT and (u[j + 4 : j + 5].isdigit() or u[j + 4 : j + 5] in _SIGNS)
    ):
        # spec v1.5 W3: a glued ISO 4217 code after a number binds as a glued symbol does (`10USD` as `10€`)
        j += 3
    elif spec and spaced_unit and (e := _spec_spaced_end(u, j)) is not None:
        # spec section 2.5: one space, then a percent sign, or a unit outside P, or a P member continued
        j = e
    elif spaced_unit and not spec and (e := _spaced_unit_end(u, j)) is not None:
        j = e  # `4.8 %`, `4.8 kg`: one space or no-break space, then a percent sign or an unambiguous unit
    elif j < n and (
        u[j] in _SUFFIX_FIRST
        or (spaced_suffix and u[j] in _TRADITIONAL_MAGNITUDES)
        # (spec v1.5 D2: no spaced magnitude)
        or (spaced_suffix and not spec and _blank(u[j]) and j + 1 < n and u[j + 1] in _CJK_FIRST)
    ):
        # one space may stand between a number and a CJK magnitude
        spaced = _blank(u[j])
        at = j + 1 if spaced else j
        for s in _SUFFIX_BY_LENGTH + (_TRADITIONAL_MAGNITUDES if spaced_suffix else ()) + (
            _SPEC_UNITS if spec else ()
        ):
            if spaced and s not in _CJK_MAGNITUDES_SPACED:
                continue  # after a space only a CJK magnitude binds: a spaced unit stays a word of its own
            if u.startswith(s, at) and (
                not (at + len(s) < n and _glues(u[at + len(s)]))
                or (
                    spec and s in quantity.LENGTH_UNITS and u[at + len(s)] in "23"
                    and not _word_after(u, at + len(s) + 1)
                )
                or (  # spec 2.3 (R2-10, C5): `3千5百万` is one run of (digits magnitude) pairs
                    spec
                    and not spaced
                    and s in _CJK_MAGNITUDES_SPACED
                    and (d := _digit_run(u, at + len(s))) > at + len(s)
                    and d < n
                    and u[d] in _CJK_MAGNITUDES_SPACED
                )
            ):
                j = at + len(s)
                if spec and not spaced and s not in _CJK_MAGNITUDES_SPACED:
                    j = quantity.chain_end(u, j, s)  # spec sections 2.5-2.6: exponents and a chain of units
                break
        while spec and j > core and u[j - 1] in _CJK_MAGNITUDES_SPACED:
            # spec section 2.3: a glued run of magnitude characters, or of (digits magnitude) pairs, is one
            # span
            if j < n and u[j] in _CJK_MAGNITUDES_SPACED:
                j += 1
            elif (d := _digit_run(u, j)) > j and d < n and u[d] in _CJK_MAGNITUDES_SPACED:
                j = d + 1
            else:
                break
    return j, False


def _qty_one(
    u: str,
    i: int,
    sign_ok: bool,
    sup_exponent: bool = True,
    spaced_ok: bool = False,
    dot: bool = False,
    spaced_suffix: bool = False,
    exponent: bool = False,
    spaced_unit: bool = False,
    spec: bool = False,
    second: bool = False,
) -> tuple[int | None, int]:
    """Where the quantity starting at `i` ends, or (None, core_end): no quantity, with the end of the number
    when letters glued to it are what rule it out (the run is then one Word). `sign_ok` says a sign may start
    it. `exponent` says the number is the exponent of a unit (`kg-1`): a unit word after it is the next unit,
    not its suffix."""
    n = len(u)
    j = _qty_prefix(u, i, sign_ok, spaced_ok, dot, spaced_unit, spec)
    if j is None:
        return None, i
    if (e := _qty_date(u, i, j, spec, second)) is not None:
        return e, e  # a protected date (spec section 2.3): one span, literal separators
    j = _qty_digits(u, j, spec)
    if j is None:
        return None, i
    j = _qty_exponent(u, j, sup_exponent)
    core = j
    j, done = _qty_suffix(u, j, core, sup_exponent, dot, spaced_suffix, exponent, spaced_unit, spec)
    if done:
        return j, core
    if spec and j == core and j + 1 < n and u[j] in "xX\u00d7\u0445" and _operand_start(u, j + 1, dot):
        return j, core  # spec section 2.4: `3x4` is two numbers and an operator
    if j == core and j < n and _glues(u[j]) and not (script_class(u[j]) != SPACED and _is_letter(u[j])):
        return None, core  # letters, digits or marks glued on: a Word
    return j, core


# ----------------------------------------------------------------------------------------------- tokenizer

_WRAP_HYPHEN = frozenset("-‐‑")
_JOINERS = frozenset("\u200c\u200d")  # ZWNJ and ZWJ: part of the word they sit inside


_FULLWIDTH_MARKS = {"。": ".", "｡": ".", "，": ",", "､": ",", "、": ","}
# spec v1.5 D9: U+FF0C folds to `,`; D3, D4: U+3001, U+3002 never join digits
_FULLWIDTH_COMMA = re.compile(r"(?<=\d)，(?=\d)")
# a full stop between digits is a decimal point; a comma between digits is a thousands separator only before
# exactly three digits (`1，234`), else it is a list comma that the fold spaces (`1。13，3。99`)
_FULLWIDTH_BETWEEN_DIGITS = re.compile(r"(?<=\d)(?:[。｡](?=\d)|[，､、](?=\d{3}(?!\d)))")


class _LineScan:
    """The scan of one line `u` by `_tokenize_line`: the line as the scan reads it (dash and full-width folds
    applied), the rules in force as flags, and the state the phases of the scan share (`mark_end`, `op_end`,
    `last_end`, `chain_to`, `last`, `neg_at`)."""

    def __init__(self, u, emit, output, rules, cut, printed, no_wrap) -> None:
        # (spec v1.5g, reference 12be689: the dash variants, em dash too, are Code separators again)
        self.em: frozenset[int] = frozenset()
        # as written: the dash fold below makes an em dash a `-`, but it never was a line-break hyphen (S2)
        self.u0 = u
        if "dash_signs" in rules:
            u = u.translate(_DASH_FOLD)  # one character for one: the stretches of `u` stay where they are
        if "fullwidth_marks" in rules:
            if "quantity_spec" in rules:
                u = _FULLWIDTH_COMMA.sub(",", u)  # one character for one
            else:
                u = _FULLWIDTH_BETWEEN_DIGITS.sub(lambda m: _FULLWIDTH_MARKS[m[0]], u)
        self.u, self.emit, self.output, self.rules = u, emit, output, rules
        self.cut, self.printed, self.no_wrap = cut, printed, no_wrap
        # no-Code suffix bound from quantity.code_at; this scan moves left to right
        self.code_no_digit_until = [0]
        n = self.n = len(u)
        self.sup_exp = "sup_exponent" in rules
        self.dot = "leading_dot" in rules
        self.spaced_suffix = "qty_spaced_suffix" in rules
        self.spaced_unit = "unit_after_number" in rules
        self.wrap_flat = "wrap_flat" in rules
        self.across_sup = "qty_suffix_across_sup" in rules
        self.unit_dash = "unit_exponent_dash" in rules
        starts = [m.start() for m in _CLUSTER.finditer(u)]
        self.boundary = set(starts) | {n}
        self.following = [n] * (n + 1)  # the start of the next cluster after each offset
        for a, b in zip(starts, starts[1:] + [n], strict=False):  # no starts when `u` is empty
            for x in range(a, b):
                self.following[x] = b
        self.spec = "quantity_spec" in rules
        # where the last footnote Mark (a superscript digit run that starts a line or follows a space) ended
        self.mark_end = -1
        self.op_end = -1  # where the operand after an `x` operator starts
        self.last_end = -1  # where the last quantity ended
        self.chain_to = 0  # where the bare unit chain that starts before ends: no Code starts inside it
        self.last = ""  # class of the last content-bearing token on the line
        # where the number of a unit exponent starts (its dash was read as a Sym): it is negative
        self.neg_at = -1

    def bind(self, a: int) -> int | None:
        """Where the Quantity of the digit run at `a` ends, unit included (the ordinary law), or None."""
        u = self.u
        if a in self.printed:
            return None  # a digit that was printed as a superscript glyph belongs to its exponent
        e = _qty_end(
            u, a, False, self.sup_exp, False, self.dot, self.spaced_suffix, False, self.spaced_unit, self.spec
        )[0]
        if e is None:
            return None
        number = a
        while number < e and (unicodedata.category(u[number]) == "Nd" or u[number] in ".,'\u2019\u00a0 "):
            number += 1  # a digit of any script
        if e is not None and quantity.reserved(u[number:e].strip()):
            # a reserved word (P) is no unit inside a code (`A-12b`): the digits stay the code's exposed
            # Number
            return None
        return e

    def put_code(self, u: str, i: int, em: frozenset[int]) -> int | None:
        return _put_code(u, i, self.put, em, self.bind, self.code_no_digit_until)

    def prev_glues(self, k: int) -> bool:
        """Whether the character before `k` makes a number there part of a Word: spaced letter, digit, mark"""
        u, spec = self.u, self.spec
        if k == self.mark_end:
            return False  # F: a footnote mark is no digit of the number that follows it
        j = k - 1
        while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
            j -= 1
        if j >= 0 and spec and _is_mark(u[j]):
            b = j
            while b > 0 and _is_mark(u[b]):
                b -= 1
            if _is_letter(u[b]) and script_class(u[b]) != SPACED:
                # spec v1.5 D11: marks of an unspaced script's letter do not glue a digit (Khmer ទី១)
                return False
        return j >= 0 and _glues(u[j])

    def put(
        self, cls: str, lo: int, hi: int, canon: str | None = None, script: str = "", raw: str | None = None
    ):
        text = raw if raw is not None else self.u[lo:hi].replace(SUP_OPEN, "").replace(SUP_CLOSE, "")
        text = text.replace(SOFT_BREAK, " ")  # W2a: a source newline inside a token is the Space it reads as
        canon = text if canon is None else canon.replace(SOFT_BREAK, " ")
        self.emit(cls, text, canon, lo, hi, script)
        if cls not in (SPACE, MARK):
            self.last = cls

    def _scan_space(self, i: int) -> int | None:
        """White space: the end of what it reads at `i`, or None when it is not here."""
        u, n, rules = self.u, self.n, self.rules
        c = u[i]
        # white space
        if c.isspace() or c == SOFT_BREAK:
            j = i
            while j < n and (u[j].isspace() or u[j] == SOFT_BREAK):
                j += 1
            if _character(u, i - 1) and _character(u, j) and "space_charged" not in rules:
                # a space between two Han or kana characters is not content (under space_charged it is a blank
                # the chain frees from Cased on, 09:00)
                return j
            self.put(SPACE, i, j, raw=u[i:j].replace(SOFT_BREAK, " "))
            return j
        return None

    def _scan_sup(self, i: int) -> int | None:
        """A superscript run: the end of what it reads at `i`, or None when it is not here."""
        u, sup_exp, spec = self.u, self.sup_exp, self.spec
        c = u[i]
        # a sup run: a footnote mark, or an exponent the quantity scan did not take, or plain text
        if c == SUP_OPEN:
            after_digit = i > 0 and _is_digit(u[i - 1])
            m = _SUP_MARK.match(u, i)
            # 13:50 E: a raised run with no digit (`1.57<sup>***</sup>`) is no exponent: it is a Mark after a
            # number too
            if (
                m is not None
                and (
                    not after_digit or not sup_exp
                    or ("space_charged" in self.rules and not any(_is_digit(ch) for ch in m[0]))
                )
            ):
                self.put(MARK, i, m.end())
                if spec and (i == 0 or u[i - 1].isspace() or u[i - 1] == SOFT_BREAK):
                    self.mark_end = m.end()
                return m.end()
            return i + 1
        if c == SUP_CLOSE:
            return i + 1
        return None

    def _scan_bracket_mark(self, i: int) -> int | None:
        """A bracketed footnote marker: the end of what it reads at `i`, or None when it is not here."""
        u, n, rules = self.u, self.n, self.rules
        c = u[i]
        # a bracketed footnote marker, not between digits
        pattern = _FOOTNOTE_BRACKET if "mark_space" not in rules else _FOOTNOTE_ANY
        if c == "[" and (m := pattern.match(u, i)):
            e = m.end()
            before = u[i - 1] if i else ""
            after = u[e] if e < n else ""
            if not (before.isdigit() and after.isdigit()):
                self.put(MARK, i, e)
                return e
        return None

    def _scan_wrap(self, i: int) -> int | None:
        """A wrapped word across a break: the end of what it reads at `i`, or None when it is not here."""
        u, u0, n, output, no_wrap, spec = self.u, self.u0, self.n, self.output, self.no_wrap, self.spec
        c = u[i]
        # a wrapped word: "-" at the end of a line before a lowercase letter
        # (a Mark ends a word too: c3.4, Bengali `পঢ়ি-⏎বলৈ`)
        if (
            output
            and c in _WRAP_HYPHEN
            and u0[i] in _WRAP_HYPHEN
            and i not in no_wrap
            and i > 0
            and (_is_letter(u[i - 1]) or (spec and unicodedata.category(u[i - 1]).startswith("M")))
            and i + 1 < n
            and u[i + 1] == SOFT_BREAK
        ):
            j = i + 1
            while j < n and (u[j].isspace() or u[j] == SOFT_BREAK):
                j += 1
            if j < n and _is_letter(u[j]) and (
                u[j].islower() if not spec else _wrap_case_ok(u[j], _last_base(u, i))
            ):  # spec v1.5l: the case and script of the letter after the break match those before the hyphen
                self.put(WRAP, i, j, raw=c + "\n", canon=c + "\n")
                return j
        return None

    def _scan_wrap_flat(self, i: int) -> int | None:
        """A word broken on one line: the end of what it reads at `i`, or None when it is not here."""
        u, u0, n, no_wrap, wrap_flat, spec = self.u, self.u0, self.n, self.no_wrap, self.wrap_flat, self.spec
        c = u[i]
        # a word broken on one line: "-" and a space inside a word (`develop- ers`), as a wrap does
        if (
            wrap_flat
            and c in _WRAP_HYPHEN
            and u0[i] in _WRAP_HYPHEN
            and i not in no_wrap
            and i > 0
            and (_is_letter(u[i - 1]) or unicodedata.category(u[i - 1]).startswith("M"))
            and i + 1 < n
            and u[i + 1] in " \u00a0"
        ):
            j = i + 1
            while j < n and u[j] in " \u00a0":
                j += 1
            e = j
            while e < n and (_is_letter(u[e]) or unicodedata.category(u[e]).startswith("M")):
                e += 1
            closed = spec and unicodedata.normalize("NFC", u[j:e]).lower() in quantity.WRAP_CLOSED
            same = not spec or j >= n or (
                u[j : j + 1].isupper() == _last_base(u, i).isupper()
                and _letter_script(u[j]) == _letter_script(_last_base(u, i))
            )  # spec (Terra): `foo- Bar` and `foo- β` are no flat wrap
            # spec R2-8: a hyphen, a space and `and`/`or`/`to`... is no Wrap
            if j < n and _is_letter(u[j]) and not closed and same:
                self.put(WRAP, i, j, raw=c + " ", canon=c + " ")  # a trailing space: a break on one line
                return j
        return None

    def _scan_iso_currency(self, i: int) -> int | None:
        """An ISO 4217 currency code before a number: the end of what it reads at `i`, or None."""
        u, n, sup_exp, dot = self.u, self.n, self.sup_exp, self.dot
        spaced_suffix, spaced_unit, boundary, spec = (
            self.spaced_suffix, self.spaced_unit, self.boundary, self.spec
        )
        c = u[i]
        if spec and c.isupper() and u[i : i + 3] in quantity.ISO4217 and (
            i == 0 or not _glues_or_underscore(u[i - 1])
            or (self.last == QTY and self.last_end == i and _is_digit(u[i - 1]))
        ):
            k = i + 3  # spec v1.5 D13: an ISO 4217 code glued or one space before a number is a currency
            gap = u[k : k + 1] in _SPACE_BEFORE_UNIT
            k += gap
            # W9: a sign glued to the digit is a sign with or without the blank
            signed = k + 1 < n and u[k] in _SIGNS and _digit_after_code(u, i + 3, dot)
            if (
                k < n and (
                    _is_digit(u[k]) or signed
                    or (dot and u[k] in _LEAD_DOTS and k + 1 < n and _is_digit(u[k + 1]))
                )
            ):
                e, _core = _qty_end(
                    u,
                    k,
                    signed,
                    sup_exp,
                    signed and k + 1 < n and u[k + 1] in _SPACE_BEFORE_UNIT,
                    dot,
                    spaced_suffix,
                    False,
                    spaced_unit,
                    True,
                )
                if e is None and _core > k and not (_core < n and u[_core] == "_"):
                    # `USD30price`: the currency and its number, then the letters (the reference reads a
                    # Quantity and a Word)
                    e = _core
                if e is not None and (e in boundary or e == n or u[e] in (SUP_OPEN, SUP_CLOSE)):
                    self.put(QTY, i, e, canon=u[i : i + 3] + (" " if gap else "") + qty_canon(u[k:e]))
                    self.last_end = e
                    return e
        return None

    def _scan_sup_mark(self, i: int) -> int | None:
        """A superscript-glyph footnote mark: the end of what it reads at `i`, or None when it is not here."""
        u, n, spec = self.u, self.n, self.spec
        c = u[i]
        if spec and c in _SUP_DIGITS and (i == 0 or u[i - 1].isspace() or u[i - 1] == SOFT_BREAK):
            j = i + 1
            while j < n and u[j] in _SUP_DIGITS:
                j += 1
            # spec v1.5 D6: a superscript glyph that starts a line or follows a space is a Mark
            self.put(MARK, i, j)
            self.mark_end = j
            return j
        return None

    def _scan_identifier(self, i: int) -> int | None:
        """An identifier (0x1F, 4K, 8K): the end of what it reads at `i`, or None when it is not here."""
        u, n, spec = self.u, self.n, self.spec
        c = u[i]
        # v1.5n N3: a Han letter glues nothing
        if (
            spec and c in "048" and (m := _IDENTIFIER.match(u, i))
            and (i == 0 or not _glues_or_underscore(u[i - 1]) or _character(u, i - 1))
        ):
            e = m.end()  # spec 2.4 (R4 C3, C4): `0x1F`, `4K` and `8K` are identifiers, tried before a number
            if not (e < n and (u[e] == "_" or _glues(u[e]))):
                self.put(WORD, i, e)
                self.last_end = e
                return e
        return None

    def _scan_quantity(self, i: int) -> int | None:
        """A quantity (or the Word, Code or Sym a number-like run reads as): the end of what it reads at `i`,
        or None when it is not here."""
        u, n, rules, cut, em, sup_exp = self.u, self.n, self.rules, self.cut, self.em, self.sup_exp
        dot, spaced_suffix, spaced_unit, across_sup, unit_dash, boundary, spec = (
            self.dot,
            self.spaced_suffix,
            self.spaced_unit,
            self.across_sup,
            self.unit_dash,
            self.boundary,
            self.spec
        )
        c = u[i]
        if spec and _ends_leader_run(u, i):
            return None  # the last character of a leader run (`-----5`, `.....5`) is no sign or decimal point
        # a quantity
        sign_ok = True
        if c in _SIGNS:
            j = i - 1
            while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
                j -= 1
            if j >= 0 and "quantity_spec" in rules:
                sign_ok = _spec_sign_ok(u, j)
            elif j >= 0:
                p = u[j]
                sign_ok = (
                    p.isspace()
                    or p == SOFT_BREAK
                    or p in _SIGN_BEFORE
                    or (script_class(p) != SPACED and _is_letter(p))
                    or unicodedata.category(p) in ("Ps", "Pi")
                    or _cjk_punct(p)  # `。-2023`: a sign after the full stop of a CJK text
                    or (p in ")]}!?" or (p == "." and not (j >= 1 and _is_digit(u[j - 1]))))  # `end.-5`
                    # `3.2x-1.5`: the x is an operator
                    or (p in "x×X\u0445" and _number_before_operator(u, j, False, spec))
                )
        if spec and i == self.mark_end and c in _SIGNS:
            sign_ok = True  # F: a sign glued after a footnote mark is a sign
        if unit_dash and c in _MINUS and _unit_exponent_dash(u, i, cut):
            sign_ok = False  # `kg{-1}`: the dash of a unit exponent is a Sym, the number keeps the sign
            self.neg_at = i + 1
        # SS1: a sign, exactly one blank and a Number is a Sign when nothing stands to its left that it could
        # operate on
        # U2 otherwise: a dash with a space after it is no sign
        spaced_ok = bool(
            spec and c in _SIGNS and _spaced_sign(u, i, dot, "in_cell" in rules, "separator_dash" in rules)
        )
        starts_number = (
            _is_digit(c)
            or unicodedata.category(c) == "Sc"
            or c in _SIGNS
            # c3.4-V: a raised dot after a letter (`太原·2020`) is a separator, no decimal point
            or (
                dot
                and c in _LEAD_DOTS
                and i + 1 < n
                and _is_digit(u[i + 1])
                and not (c in _RAISED_DOTS and i >= 1 and _is_letter(u[i - 1]))
            )
        )
        # `K-1s`, `B-7s`: the figure after a hyphen that follows a letter is the tail of a code, so the
        # unit-like letters glued to it are the next word (`M-1s-1` is read where the dash is an exponent)
        code_tail = (
            across_sup
            and unit_dash
            and _is_digit(c)
            and i >= 2
            and u[i - 1] in _MINUS
            and _is_letter(u[i - 2])
        )
        if spec and (c in _SIGNS or unicodedata.category(c) == "Sc") and i + 1 < n and not self.prev_glues(i):
            dm = _DATE.match(u, i + 1)
            if dm and _date_fields(dm) and not (dm.end() < n and _glues(u[dm.end()])):
                # spec v1.5c Q42: a date is an unsigned atom; a sign or currency sign beside it is a Sym
                self.put(SYM, i, i + 1)
                return i + 1
        if (
            starts_number
            and (
                c in _SIGNS or not self.prev_glues(i) or i == self.op_end
                or (spec and unicodedata.category(c) == "Sc")
            )
        ):
            end, core = _qty_end(
                u, i, sign_ok, sup_exp, spaced_ok, dot, spaced_suffix,
                (across_sup and i == self.neg_at) or code_tail, spaced_unit, "quantity_spec" in rules,
            )
            if (
                end is not None and spec and _is_digit(c) and end < n and u[end] == "_"
                and (e := self.put_code(u, i, em))
            ):
                self.last_end = e  # a number glued to `_` is the start of a Code (`5501_5506del`)
                return e
            if end is not None and (end in boundary or end == n or u[end] in (SUP_OPEN, SUP_CLOSE)):
                raw = u[i:end]
                if end > core and _blank(u[core]) and u[core + 1 : end] in _CJK_MAGNITUDES_SPACED:
                    # the space is not part of the spelling
                    raw = u[i:core] + u[core + 1 : end]
                if (
                    spec and end > core and unicodedata.category(raw[-1]) == "Sc"
                    and not unicodedata.category(raw[0]) == "Sc"
                ):
                    # spec v1.5 D17: a currency sign after the number reads as the sign before it
                    k = 1 if raw[0] in _SIGNS else 0
                    raw = raw[:k] + raw[-1] + raw[k:-1].rstrip(" \u00a0")
                if (
                    spec and end > core and raw[-3:] in quantity.ISO4217 and raw[-3:].isupper()
                    and not unicodedata.category(raw[0]) == "Sc"
                ):
                    # spec v1.5 W3: an ISO 4217 code after the number reads as the code before it, as a symbol
                    # does
                    k = 1 if raw[0] in _SIGNS else 0
                    raw = raw[:k] + raw[-3:] + raw[k:-3].rstrip(" \u00a0")
                self.put(QTY, i, end, canon=("-" if i == self.neg_at else "") + qty_canon(raw))
                self.last_end = end
                return end
            if end is None and spec and _is_digit(c) and (e := self.put_code(u, i, em)):
                self.last_end = e
                return e
            if end is None and spec and unicodedata.category(c) == "Sc" and core > i + 1 and (
                _is_digit(u[i + 1]) or (u[i + 1] in _SIGNS and _is_digit(u[i + 2 : i + 3] or " "))
            ):
                # `$30price`, `$+2KG`: the currency and its number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and spec and _is_digit(c) and core > i:
                # spec 2.4: no Code (a separator inside): the number, then the letters
                self.put(QTY, i, core, canon=qty_canon(u[i:core]))
                self.last_end = core
                return core
            if end is None and core > i and (_is_digit(c) or (c in _SIGNS and sign_ok and core > i + 1)):
                # letters glued to the digits: the whole run is one Word, with the sign that starts it
                j = _word_end(u, core)
                self.put(WORD, i, j)
                return j
        return None

    def _scan_operator(self, i: int) -> int | None:
        """The x operator between two numbers: the end of what it reads at `i`, or None."""
        u, dot, spec = self.u, self.dot, self.spec
        c = u[i]
        if (
            spec and c in "xX\u00d7\u0445" and self.last == QTY and self.last_end == i
            and _operand_start(u, i + 1, dot)
        ):
            # an operator between two numbers: the number after it may start glued to it
            self.put(SYM, i, i + 1)
            self.op_end = i + 1
            return i + 1
        return None

    def _scan_code(self, i: int) -> int | None:
        """A Code starting at a letter: the end of what it reads at `i`, or None when it is not here."""
        u, em, spec = self.u, self.em, self.spec
        c = u[i]
        # a Word or a Sym, by clusters
        if (
            spec and (_is_letter(c) or c == "_") and i >= self.chain_to
            and not (c in "xX\u00d7\u0445" and _number_before_operator(u, i))
        ):
            # a unit chain with an exponent: no Code inside (2.6)
            self.chain_to = max(self.chain_to, quantity.bare_chain(u, i))
        if (
            spec and (_is_letter(c) or c == "_") and i >= self.chain_to
            and not (c in "xX\u00d7\u0445" and _number_before_operator(u, i))
            and (e := self.put_code(u, i, em))
        ):
            self.last_end = e
            return e
        return None

    def _scan_word(self, i: int) -> int | None:
        """A Word: the end of what it reads at `i`, or None when it is not here."""
        u, boundary = self.u, self.boundary
        if _word_start(u, i):
            # 1350 J: an em or en dash between two words is a boundary, no hyphen of a compound
            j, script = _word_run(
                u, i, boundary, self.no_wrap if "space_charged" in self.rules else frozenset(),
            )
            self.put(WORD, i, j, script=script)
            return j
        return None

    def _scan_sym(self, i: int) -> int:
        """A Sym: one cluster (the last phase, it reads what the others left); the end of the cluster."""
        j = self.following[i]
        self.put(SYM, i, j)
        return j

    def run(self) -> None:
        phases = (
            self._scan_space,
            self._scan_sup,
            self._scan_bracket_mark,
            self._scan_wrap,
            self._scan_wrap_flat,
            self._scan_iso_currency,
            self._scan_sup_mark,
            self._scan_identifier,
            self._scan_quantity,
            self._scan_operator,
            self._scan_code,
            self._scan_word,
        )  # in this order: the first that reads at `i` wins
        i, n = 0, self.n
        while i < n:
            for phase in phases:
                if (e := phase(i)) is not None:
                    i = e
                    break
            else:
                i = self._scan_sym(i)


def _tokenize_line(
    u: str,
    mk: list[frozenset[str]],
    emit,
    *,
    output: bool,
    rules: frozenset[str],
    cut: bool = False,
    printed: frozenset[int] = frozenset(),
    no_wrap: frozenset[int] = frozenset()
) -> None:
    """Tokens of one line `u` (with `<sup>` runs wrapped in SUP_OPEN/SUP_CLOSE, source line breaks as
    SOFT_BREAK); `mk` is the markup of each character of `u`. `emit(cls, raw, canon, lo, hi, script)` is
    called for each token, `lo:hi` the stretch of `u` it stands for (sentinels included). `cut` says `u` is a
    stretch of a line cut out for a second reading: what stood before it is unknown."""
    _LineScan(u, emit, output, rules, cut, printed, no_wrap).run()


_AMBIGUOUS_UNITS = frozenset({"in"})  # words that are also units: they bind only glued
_SEPARATOR_HYPHENS = frozenset("-\u2010\u2011")
# W2a: a source newline reads as a Space in the Quantity scan
_SPACE_BEFORE_UNIT = frozenset(" \u00a0\u202f\u2009" + SOFT_BREAK)


def _operand_start(u: str, k: int, dot: bool) -> bool:
    """Whether a numeric operand starts at `u[k]`: a digit, a sign and a digit, or a leading dot and a
    digit."""
    n = len(u)
    if k < n and u[k] in _SIGNS:
        k += 1
    if k < n and u[k] in _LEAD_DOTS and dot:
        k += 1
    return k < n and _is_digit(u[k])


_LEADER_DASHES = frozenset("-\u2010\u2011\u2012\u2013\u2014\u2015\u2212")
_LEADER_DOTS = frozenset(".\u2026\u00b7\u3002")


def _ends_leader_run(u: str, i: int) -> bool:
    """Whether the dash or dot at `u[i]` is the last character of a glued run that folds as a leader: three
    dashes, or dots that weigh four (an ellipsis weighs three). Such a run is layout; no sign or decimal point
    is taken from it (`normalize._leader_run_sp`)."""
    c = u[i]
    if c in _LEADER_DASHES:
        run, family = 0, _LEADER_DASHES
    elif c in _LEADER_DOTS or c in _LEAD_DOTS:
        run, family = 0, _LEADER_DOTS
    else:
        return False
    k = i
    while k >= 0 and (u[k] in family or (family is _LEADER_DOTS and u[k] in _LEAD_DOTS)):
        run += 3 if u[k] == "\u2026" else 1
        k -= 1
    return run >= (3 if family is _LEADER_DASHES else 4) and i + 1 < len(u) and _is_digit(u[i + 1])


def _spec_sign_ok(u: str, j: int) -> bool:
    """Spec section 2.4: a dash glued to a number is a sign after the start, a space, an opening bracket, an
    operator or punctuation, not directly after a letter or digit, a dot that follows a digit, or a percent
    sign; a closing bracket that ends a numeric group (`(3)`) ends a value, so the dash after it is binary."""
    p = u[j]
    if p.isspace() or p == SOFT_BREAK:
        return True
    if p in ")]}":
        k = j - 1
        while k >= 0 and (u[k].isdigit() or u[k] in " \u00a0.,+-\u2212%"):
            k -= 1
        if p == "]" and k >= 0 and u[k] == "[" and (m := _FOOTNOTE_ANY.match(u, k)) and m.end() == j + 1:
            # spec v1.5k Q7: the `]` that closes a citation Mark is punctuation: a dash after it is a sign
            return True
        return not (
            k >= 0 and u[k] == {")": "(", "]": "[", "}": "{"}[p] and any(x.isdigit() for x in u[k + 1 : j])
        )
    if p == "." and j >= 1 and _is_digit(u[j - 1]):
        return False
    if p in _PERCENT:
        return False
    cat = unicodedata.category(p)
    if cat[0] == "L" and script_class(p) != SPACED:
        # spec v1.5 D8: after a letter of an unspaced script (Han, kana, Hangul, Thai, ...) the dash is a sign
        return True
    return cat.startswith("P") or cat == "Sm" or p in "x\u00d7X" and _number_before_operator(u, j, True, True)


def _spaced_sign(u: str, i: int, dot: bool, in_cell: bool = False, separator: bool = False) -> bool:
    """SS1: the sign at `u[i]` is followed by exactly one blank and a number, and has no left operand: the
    nearest non-blank before it is the start of the line, an opening bracket, `,` `;` `:` `=`, or a Word (not
    a unit that stands after a number)."""
    n = len(u)
    if u[i] == "\u00b1":
        k = i - 1
        while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
            k -= 1
        if k >= 0 and u[k].isalnum():
            # 14:50: a spaced plus-minus after a Word or a Number is a Sym of its own (`x \u00b1 5.88`, `34.8
            # \u00b1 2.6`); with no left operand it is a Sign (SS1)
            return False
    if not (
        i + 2 < n and u[i + 1] in _SPACE_BEFORE_UNIT
        and (
            _is_digit(u[i + 2]) or unicodedata.category(u[i + 2]) == "Sc"
            or (dot and u[i + 2] in _LEAD_DOTS and i + 3 < n and _is_digit(u[i + 3]))
        )
    ):
        return False
    j = i - 1
    while j >= 0 and (u[j].isspace() or u[j] in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)):
        j -= 1
    # 08:00 A (amends SS1): a separator hyphen with a blank on both sides, after a Word or a Number, is a
    # separator
    if (
        separator and u[i] in _SEPARATOR_HYPHENS and 0 <= j < i - 1 and u[i - 1] in _SPACE_BEFORE_UNIT
        and (u[j].isalnum() or u[j] in "%\u2030")
    ):
        return False
    if j < 0:
        # the start of a line: a bare hyphen there is a list marker (`- 12`; in a table cell it is a sign),
        # the other signs are signs
        return in_cell or u[i] != "-"
    p = u[j]
    if p in "([{,;:=\uff08\uff1a\uff1b\uff0c":
        return True
    if not (_is_letter(p) and script_class(p) == SPACED):
        return False
    e = j + 1
    while j >= 0 and _is_letter(u[j]) and script_class(u[j]) == SPACED:
        j -= 1
    k = j
    while k >= 0 and (u[k].isspace() or u[k] in (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)):
        k -= 1
    bound = k >= 0 and (_is_digit(u[k]) or u[k] in "%\u2030") and u[j + 1 : e] in QTY_SUFFIX
    return not bound  # a unit after a number is the left operand; any other word is not


def _word_after(u: str, k: int) -> bool:
    return k < len(u) and (u[k].isalnum() or u[k] == "_")


def _digit_after_code(u: str, k: int, dot: bool) -> bool:
    """Whether a number starts at `u[k]` after an ISO code ends there, one blank allowed (a sign: `USD-5`,
    `USD 5`)."""
    n = len(u)
    if k < n and u[k] in _SPACE_BEFORE_UNIT:
        k += 1
    if k < n and u[k] in _SIGNS and k + 1 < n:
        k += 1
        if k + 1 < n and u[k] in _SPACE_BEFORE_UNIT and _is_digit(u[k + 1]):
            k += 1  # SS1b: `USD − 5`, the blank after the sign
    return k < n and (_is_digit(u[k]) or (dot and u[k] in _LEAD_DOTS and k + 1 < n and _is_digit(u[k + 1])))


def _spec_spaced_end(u: str, j: int) -> int | None:
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and u[j + 1] in _PERCENT:
        return j + 2
    if j + 1 < len(u) and u[j] in _SPACE_BEFORE_UNIT and unicodedata.category(u[j + 1]) == "Sc":
        after = u[j + 2 : j + 3]
        spaced = after in _SPACE_BEFORE_UNIT
        if spaced:
            after = u[j + 3 : j + 4]
        if not (after and (_is_digit(after) or after in _SIGNS or after in _LEAD_DOTS)):
            # spec v1.5 D17: one blank and a currency sign after a number (`45 $`), unless a digit, dot or
            # sign follows (a letter does not stop it: `2020 $n`)
            return j + 2
    code = u[j + 1 : j + 4]
    if j + 3 < len(u) and u[j] in _SPACE_BEFORE_UNIT and code in quantity.ISO4217 and code.isupper():
        e = j + 4
        # past invisible format characters: `EUR<ZWSP>OPE` is a word
        if not _glues_or_underscore(u[_visible(u, e) : _visible(u, e) + 1]):
            after = u[e : e + 1]
            if after in _SPACE_BEFORE_UNIT:
                after = u[e + 1 : e + 2]
            if not (after and (_is_digit(after) or after in _SIGNS or after in _LEAD_DOTS)):
                # spec v1.5 W3: an ISO 4217 code, a whole word, one blank after a number binds as the symbol
                # does (D17)
                return e
    return quantity.spaced_end(u, j)


def _spaced_unit_end(u: str, j: int) -> int | None:
    """Where a unit or percent sign written after one space (or no-break space) at `u[j]` ends, or None:
    `%`, `‰`, and a unit of the glued table of two letters or more that is no ordinary word (`kg`, `°C`)."""
    n = len(u)
    if j + 1 >= n or u[j] not in _SPACE_BEFORE_UNIT:
        return None
    at = j + 1
    if u[at] in _PERCENT:
        return at + 1
    for s in _SUFFIX_BY_LENGTH:
        if len(s) >= 2 and s not in _AMBIGUOUS_UNITS and u.startswith(s, at):
            e = at + len(s)
            if not (e < n and _glues(u[e])):
                return e
    return None


def _number_before_operator(u: str, j: int, spec: bool = False, exponent: bool = False) -> bool:
    """Whether the `x` at `u[j]` stands after a whole number (spaces between allowed, or a `)` that
    closes one): `3.2x`, `3 x`, `(3)x`; not after a digit that ends an identifier (`abc1x`, `a_1x`)."""
    k = j - 1
    while k >= 0 and u[k] in _SPACE_BEFORE_UNIT:
        k -= 1
    if k >= 1 and u[k] == ")":  # `(3)x`, `( 3 )x`: a group of one number that no name or digit stands before
        close = k
        k -= 1
        while k >= 0 and (u[k] in _SPACE_BEFORE_UNIT or _is_digit(u[k]) or u[k] in ".,"):
            k -= 1
        if k < 0 or u[k] != "(" or not any(_is_digit(x) for x in u[k + 1 : close]):
            return False
        k -= 1
        return not (k >= 0 and (_is_letter(u[k]) or _is_digit(u[k]) or u[k] == "_"))
    if k < 0 or not _is_digit(u[k]):
        return False
    while k >= 0 and (_is_digit(u[k]) or u[k] in ".,"):
        k -= 1
    if spec and k >= 0 and u[k] in "xX\u00d7\u0445":
        return _number_before_operator(u, k, spec)  # `3.2x1.5x-1`: the first x is an operator too
    if exponent and k >= 1 and (u[k] in _MINUS or u[k] == _SUP_MINUS) and _is_letter(u[k - 1]):
        # spec: the digits are the exponent of the unit before (`x-1 x-1`), no number stands before this x
        return False
    return not (k >= 0 and (_is_letter(u[k]) or u[k] == "_"))


def _cjk_punct(ch: str) -> bool:
    """Whether `ch` is a punctuation mark of CJK text (the ideographic and full-width blocks)."""
    block = 0x3000 <= ord(ch) <= 0x303F or 0xFF00 <= ord(ch) <= 0xFFEF
    return block and unicodedata.category(ch).startswith("P")


def _unit_exponent_dash(u: str, i: int, cut: bool = False) -> bool:
    """Whether the minus at `u[i]` is the dash of a unit exponent: directly after a unit word (after a number
    too: `24 h-1`, as the superscript form `24 h⁻¹` reads), perhaps with a `{` (or `^{`) between (`kg{-1}`,
    `kg^{-1}`). A space before the dash keeps it a sign (`dm -3` beside `dm$^{-3}$`)."""
    j = i - 1
    while j >= 0 and u[j] in (SUP_OPEN, SUP_CLOSE):
        j -= 1
    if j >= 0 and u[j] == "{":
        j -= 1
        if j >= 0 and u[j] == "^":
            j -= 1
    end = j + 1
    while j >= 0 and u[j].isalpha() and script_class(u[j]) == SPACED:
        j -= 1
    word = u[j + 1 : end]
    if word not in QTY_SUFFIX or word == "in":  # "in -5" is a word and a number
        return False
    d = j
    while d >= 0 and _is_digit(u[d]):
        d -= 1
    if d < j and d >= 0 and u[d].isalpha():
        # the letters follow the digits of a code (`X9kg-3`, `H2a-24`, `B5s-7`): a word's tail, not a unit
        return False
    m = i + 1
    while m < len(u) and _is_digit(u[m]):
        m += 1
    if m > i + 1 and m < len(u) and u[m].isalpha() and script_class(u[m]) == SPACED:
        w = m
        while w < len(u) and u[w].isalpha() and script_class(u[w]) == SPACED:
            w += 1
        if u[m:w] in QTY_SUFFIX and not (w < len(u) and (u[w] in _MINUS or u[w] == SUP_OPEN)):
            # rule D: unit letters right after the exponent digit make the token a code (`PL-8W`), unless a
            # unit with its own exponent follows (`M-1s-1`); other letters (`kg-1st`) leave a Word with no
            # exponent
            return False
    if len(word) == 1:
        # a one-letter unit symbol is also the letter of a code (`F-16`, `B-7`, `model m-3`): an explicit
        # superscript is always its exponent; a dash is one only when a number or another unit stands before
        # the symbol (a space, `·`, `⋅`, `×` or `/` between) and the exponent is one digit (`W·K-1`, `5 m-3`);
        # the unit that follows the exponent glued to it (`M-1s-1`) says the same
        if u[i - 1] == SUP_OPEN:
            return True
        m = i + 1
        while m < len(u) and (_is_digit(u[m]) or u[m] in _SUP_DIGITS):
            m += 1
        if m - (i + 1) != 1:
            return False
        s0 = m
        while s0 < len(u) and u[s0] in _UNIT_SEPARATORS:
            s0 += 1
        w = s0
        while w < len(u) and u[w].isalpha() and script_class(u[w]) == SPACED:
            w += 1
        own = w < len(u) and (u[w] in _MINUS or u[w] == SUP_OPEN)
        if w > s0 and u[s0:w] in QTY_SUFFIX and u[s0:w] != "in" and own:
            return True  # a chain of units, each with its own exponent (`M-1s-1`, `M-1 s-1`, `M-1/s-1`)
        k = j
        while k >= 0 and u[k] in _UNIT_SEPARATORS:
            k -= 1
        if k < 0:
            return cut  # the start of a cut stretch: what stood before is unknown
        # U2: `10⁵·K-1`: a number with a superscript exponent stands before the symbol
        if _is_digit(u[k]) or u[k] in _SUP_DIGITS:
            d = k
            while d >= 0 and (_is_digit(u[d]) or u[d] in _SUP_DIGITS):
                d -= 1
            if (
                d >= 1 and (u[d] in _MINUS or u[d] == _SUP_MINUS)
                and (u[d - 1].isalpha() or u[d - 1] in (SUP_OPEN, SUP_CLOSE)) and k != j
                and word in ("x", "X")
            ):
                # the digit is the exponent of the unit before (`x-1 x-1`): no number stands before this
                # symbol
                return False
            return True
        if k == j:
            return False
        e = k + 1
        while k >= 0 and u[k].isalpha() and script_class(u[k]) == SPACED:
            k -= 1
        before = u[k + 1 : e]
        if before in quantity.RESERVED and word in quantity.RESERVED and not u[e : j + 1].strip(" \u00a0"):
            # spec v1.5b Q2: two reserved units joined by a space and no number: `W K-1` is a Code, not a
            # chain
            return False
        return before in QTY_SUFFIX and before != "in"
    return True


_UNIT_SEPARATORS = frozenset(" \u00a0·⋅×/")


_INNER = frozenset("-‐‑'’ʼ")     # hyphens and apostrophes


def _enclosed(c: str) -> bool:
    """Spec v1.5e: enclosed alphanumerics (U+2460-24FF, U+3200-32FF) are excluded from the NFKC fold."""
    # (+ v1.5 Q7: the ideographic comma stays a list separator; v1.5b Q6 / v1.5c Q43: superscript and
    # subscript digits)
    from omni_parse_bench.reading.normalize import enclosed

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
    from omni_parse_bench.reading.fold import fold_gap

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
    from omni_parse_bench.reading.fold import fold_gap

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

    from omni_parse_bench.reading.fold import fold_gap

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


def _letter_script(c: str) -> str:
    return unicodedata.name(c, "?").split(" ")[0]


def _last_base(u: str, i: int) -> str:
    """The letter before position `i`, skipping combining marks."""
    j = i - 1
    while j > 0 and unicodedata.category(u[j]).startswith("M"):
        j -= 1
    return u[j]


def _spaced_letter(u: str, i: int) -> bool:
    """Whether the cluster `u[i]` is in has a spaced-script letter for its base (a mark looks back)."""
    while 0 < i < len(u) and _is_mark(u[i]):
        i -= 1
    return 0 <= i < len(u) and _is_letter(u[i]) and script_class(u[i]) == SPACED


def _character(u: str, i: int) -> bool:
    """Whether `u[i]` is a Han or kana letter."""
    return 0 <= i < len(u) and _is_letter(u[i]) and script_class(u[i]) == CHARACTER


def _put_code(
    u: str,
    i: int,
    put,
    em: frozenset[int] = frozenset(),
    bind=None,
    no_digit_until: list[int] | None = None,
) -> int | None:
    """Spec section 2.4: read a Code at `i` (see `quantity.code_at`), putting its components as Words, the
    separators as Syms and the exposed digit runs as Qty. None when there is no Code at `i`, else its end."""
    uc = u.replace("\u2212", "-")  # a minus sign separates the components of a Code like a hyphen (`ϵ−1/2`)
    if em:
        uc = "".join("\u2014" if k in em else ch for k, ch in enumerate(u))
    found = quantity.code_at(uc, i, _code_cluster, no_digit_until=no_digit_until)
    if found is None:
        return None
    end, comps = found
    d = comps[0][1]
    if (
        len(comps) > 1 and u[d] in _MINUS and quantity.exponent_at(u, d) is not None
        and _unit_exponent_dash(u, d)
    ):
        # the dash of a unit exponent, by the context before the unit (`mM kg-1`; see disagreements.md D16)
        return None
    at = i
    for a, b, exposed in quantity.code_exposed(u, i, comps):
        if b <= at:
            continue  # inside the Quantity the digit run before it bound (its unit)
        while at < a:
            put(SYM, at, at + 1)
            at += 1
        if exposed:
            # spec W6: the digit run after a separator is an exposed Number and binds the unit that follows it
            # (glued, or after the one blank of R19) by the ordinary Quantity law, so `RNA/400mL` and `RNA/400
            # mL` are one reading
            bound = bind(a) if bind is not None and a > i else None
            if bound is not None and bound > b:
                put(QTY, a, bound, canon=qty_canon(u[a:bound]))
                at = bound
                end = max(end, bound)
                continue
            put(QTY, a, b, canon=qty_canon(u[a:b]))
        else:
            put(WORD, a, b)
        at = b
    return end


_IDENTIFIER = regex.compile(r"0[xX][0-9A-Fa-f]+|[48]K")


def _visible(u: str, k: int) -> int:
    """The index of the first character at or after `k` that is not an invisible format character (zero-width
    space, soft hyphen, BOM): the scorer strips those, so what stands past them is what the letters before
    them glue to."""
    while k < len(u) and unicodedata.category(u[k]) == "Cf":
        k += 1
    return k


def _glues_or_underscore(ch: str) -> bool:
    return ch == "_" or ch.isalnum()


def _word_start(u: str, i: int) -> bool:
    c = u[i]
    return _is_letter(c) or _is_digit(c)


def _word_end(u: str, i: int) -> int:
    """The end of the run of letters, digits and marks from `i` (digits keep their separators when between
    two digits)."""
    n, j = len(u), i
    while j < n:
        c = u[j]
        if _glues(c) or (_is_letter(c) and script_class(c) == SPACED):
            j += 1
        elif c in _JOINERS and j > i and j + 1 < n and _glues(u[j + 1]):
            j += 1
        elif c in _INNER and j > i and _spaced_letter(u, j - 1) and _spaced_letter(u, j + 1):
            j += 1
        elif c in _DECIMAL_POINTS and j > i and _is_digit(u[j - 1]) and j + 1 < n and _is_digit(u[j + 1]):
            j += 1
        else:
            break
    return j


def _word_run(u: str, i: int, boundary: set[int], cut: frozenset[int] = frozenset()) -> tuple[int, str]:
    """The Word starting at `i`: in a spaced script a run of letters, digits and marks; in any other script
    one cluster. Returns its end and, for a one-cluster Word, the script class."""
    n = len(u)
    c = u[i]
    if _is_letter(c) and script_class(c) != SPACED:
        j = i + 1
        while j < n and j not in boundary:
            j += 1
        return j, script_class(c)
    j = i
    while j < n:
        d = u[j]
        if _is_letter(d) and script_class(d) != SPACED:
            break
        if _is_letter(d) or _is_digit(d) or _is_mark(d):
            j += 1
        elif d in _JOINERS and j > i and j + 1 < n and (_is_letter(u[j + 1]) or _is_digit(u[j + 1])):
            j += 1
        elif d in _INNER and j not in cut and j > i and _spaced_letter(u, j - 1) and _spaced_letter(u, j + 1):
            j += 1           # a hyphen or apostrophe between two letters stays in the word
        elif (
            d in _DECIMAL_POINTS
            and j > i
            and _is_digit(u[j - 1])
            and j + 1 < n
            and _is_digit(u[j + 1])
            and any(_is_digit(x) for x in u[i:j])
        ):
            j += 1
        else:
            break
    if j == i:
        j = i + 1
    return j, ""


# ------------------------------------------------------------------------------------- building a document


def _unit_characters() -> dict[int, str]:
    """Spec v1.5 Q4: a compatibility character of a unit (`℃`, `Ω`, `K`, `㎏`, `µ`) is its NFKC spelling at
    every point."""
    table = {}
    for cp in (0xB5, 0x2103, 0x2109, 0x2126, 0x212A, 0x212B, *range(0x3371, 0x33E0)):
        k = unicodedata.normalize("NFKC", chr(cp))
        if k != chr(cp) and all(c.isalnum() or c in "\u00b0%/" for c in k):
            table[cp] = k
    return table


# + spec v1.5 Q7: U+FF64 is U+3001 (NFKC); + N2: `㎡` is `m²`
_UNIT_CHARACTERS = _unit_characters() | {0xFF64: "\u3001"} | _SQUARED_UNITS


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


def _wrap_case_ok(after: str, before: str) -> bool:
    """Spec v1.5l: a Wrap needs the letter after the break to match the case of the letter before the hyphen
    (lower-lower or UPPER-UPPER) in the same script."""
    if not after or not before or not after.isalpha() or not before.isalpha():
        return False
    return after.isupper() == before.isupper() and _letter_script(after) == _letter_script(before)


def _word_base(text: str) -> str:
    """The last letter of a word, skipping combining marks (a vowel sign ends a Bengali word)."""
    j = len(text) - 1
    while j > 0 and unicodedata.category(text[j]).startswith("M"):
        j -= 1
    return text[j : j + 1]


def _join_wraps(doc: Document, spec: bool = False) -> None:
    """A hyphen ending one line of a block and a lowercase letter beginning the next (across a <br> or a
    paragraph-internal line) is a `Wrap`, the line break part of it."""
    t = doc.tokens
    out: list[Token] = []
    # the Break between two lines of one block has the same block index on both sides
    k = 0
    while k < len(t):
        tok = t[k]
        if (
            tok.cls == SYM
            and tok.text in _WRAP_HYPHEN
            and k + 2 < len(t)
            and t[k + 1].cls == BREAK
            and t[k + 2].cls == WORD
            and t[k + 2].block == tok.block
            and (
                t[k + 2].text[:1].islower() if not spec
                else _wrap_case_ok(t[k + 2].text[:1], _word_base(out[-1].text) if out else "")
            )
            and out
            and out[-1].cls == WORD
            and out[-1].end == tok.start
        ):
            out.append(
                Token(
                    WRAP,
                    tok.text + "\n",
                    tok.text + "\n",
                    tok.block,
                    tok.line,
                    tok.start,
                    tok.end + 1,
                    tok.markup,
                    tok.cell,
                )
            )
            k += 2
            continue
        out.append(tok)
        k += 1
    if len(out) != len(t):
        # recompute offsets and text, then block bounds
        doc.tokens = _renumber(out)
        _rebound(doc)


def _renumber(tokens: list[Token]) -> list[Token]:
    out, off = [], 0
    for tok in tokens:
        out.append(
            Token(
                tok.cls,
                tok.text,
                tok.canon,
                tok.block,
                tok.line,
                off,
                off + len(tok.text),
                tok.markup,
                tok.cell,
                tok.script,
            )
        )
        off += len(tok.text)
    return out


def _rebound(doc: Document) -> None:
    blocks, k = [], 0
    for idx, b in enumerate(doc.blocks):
        first = k
        while k < len(doc.tokens) and doc.tokens[k].block == idx:
            k += 1
        blocks.append(Block(b.kind, b.cell, first, k))
    doc.blocks = blocks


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


def _math_source(el) -> str:
    """The TeX of a <math> element: its TeX annotation, else its text content."""
    for a in el.iter("annotation"):
        if "tex" in a.attrib.get("encoding", "").lower() and a.text:
            return a.text.strip()
    if any(kid.tag in _MATHML_SCRIPTS for kid in el.iter()):
        # 08:37: a <math> with MathML children reads as that MathML: `<msup>` is `x^{2}`
        return _mathml_tex(el).strip()
    return "".join(el.itertext()).strip()


_MATHML_SCRIPTS = ("msup", "msub", "msubsup")


def _mathml_tex(el) -> str:
    """The TeX of MathML script elements (`msup`, `msub`, `msubsup`) and what they hold; any other element is
    its text."""
    kids = [_mathml_tex(k) for k in el]
    own = (el.text or "") + "".join(k + (c.tail or "") for k, c in zip(kids, el, strict=True))
    tag = el.tag
    if tag == "msup" and len(kids) == 2:
        return f"{kids[0]}^{{{kids[1]}}}"
    if tag == "msub" and len(kids) == 2:
        return f"{kids[0]}_{{{kids[1]}}}"
    if tag == "msubsup" and len(kids) == 3:
        return f"{kids[0]}_{{{kids[1]}}}^{{{kids[2]}}}"
    return own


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
