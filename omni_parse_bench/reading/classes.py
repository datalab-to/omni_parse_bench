"""The symbol classes of the scorer, each defined once: pure data, imported everywhere (docs/design.md: one
reader,
one fold; docs/contributors/internals.md "One home per rule"). A class is a string of its members; a regex
that spells a class is
built from the constant (`f"[{re.escape(SIGNS)}]"`), never typed again. The source lint rule `class-home`
(`tests/laws/source_lint.py`) fails a literal outside this module that spells two members of one class.

Each constant cites the doc line that lists its members: `# docs/scoring/<file>.md:<line>: "<quoted text>"`;
`tests/metamorphic/test_one_class_table.py` reads those citations and fails when a cited line no longer holds
its
quote or a member the doc lists is missing here.
"""

import functools
import re
import sys
from enum import StrEnum
from typing import NamedTuple

import regex

from omni_parse_bench.reading import ucd


def _decomposition_tables(all_cps: str):
    """Build `<super>`, `<sub>`, `SCRIPT_GLYPH_FORMS`, `SPACE_MARK_NFKC`, `VULGAR_FRACTIONS`, and
    NFKC-decomposable candidates from one pass over non-ASCII Unicode."""
    sup, sub, script_forms, space_mark, vulgar, compat_cands = {}, {}, {}, set(), [], []
    for ch in all_cps[0x80:]:
        decomp = ucd.decomposition(ch)
        if not decomp:
            continue
        compat_cands.append(ch)
        parts = decomp.split()
        tag = parts[0]
        if tag in ("<super>", "<sub>"):
            if len(parts) == 2:
                (sup if tag == "<super>" else sub)[ch] = chr(int(parts[1], 16))
            if 0xA0 <= ord(ch) < 0x2100:
                script_forms[ch] = ("^" if tag == "<super>" else "_", ucd.normalize("NFKC", ch))
        elif tag == "<fraction>":
            _, _, denom = "".join(chr(int(p, 16)) for p in parts[1:]).partition("\u2044")
            if denom:
                vulgar.append(ch)
        if tag.startswith("<"):
            k = ucd.normalize("NFKC", ch)
            if (
                k.startswith(" ")
                and len(k) >= 2
                and all(ucd.category(x).startswith("M") for x in k[1:])
            ):
                space_mark.add(ch)
    return sup, sub, script_forms, frozenset(space_mark), "".join(vulgar), compat_cands


def _class_body(chars) -> str:
    """The body of a regex character class matching exactly `chars`, as ranges of consecutive code points."""
    cps = sorted(map(ord, chars))
    out, start = [], 0
    for i, cp in enumerate(cps):
        if i + 1 == len(cps) or cps[i + 1] != cp + 1:
            lo = cps[start]
            out.append(chr(lo) if lo == cp else f"{chr(lo)}-{chr(cp)}")
            start = i + 1
    return "".join(out)


def is_currency_symbol(ch: str) -> bool:
    """Whether `ch` is a currency sign: a Unicode currency symbol (General Category `Sc`, e.g. `$`, `€`,
    `£`, `¥`, `₹`) or a currency character of `CURRENCY_IDEOGRAPHS`. A text of several code points (a cell's
    cluster, `$5`) is none."""
    return (len(ch) == 1 and ucd.category(ch) == "Sc") or ch in CURRENCY_IDEOGRAPHS


def digit_script(digit: str) -> str:
    """The decimal digit script of `digit` (`ARABIC-INDIC`, `FULLWIDTH`, ...), or "" for ASCII and non-digits.
    A number is read as spelled, never by value: `int("٣")` is 3, a digit-script equivalence
    the laws refuse."""
    name = ucd.name(digit, "")
    return name.split(" DIGIT")[0] if " DIGIT" in name else ""


def has_unicode_script_digit(d: str) -> bool:
    """Unicode Standard (Superscripts/Subscripts U+2070..U+209F, Latin-1): script digits exist for
    0-9 only."""
    return d in ASCII_DIGITS and len(d) == 1


def has_math_font_glyph(ch: str) -> bool:
    """Unicode Standard (Mathematical Alphanumeric Symbols U+1D400-1D7FF): styled glyphs exist only for ASCII
    A-Z, a-z, 0-9."""
    return len(ch) == 1 and (ch in ASCII_DIGITS or "A" <= ch <= "Z" or "a" <= ch <= "z")


def script_digit_sym(d: str, *, lowered: bool = False) -> str:
    """Canonical raised (`lowered=False`) or lowered (`lowered=True`) cell symbol for one decimal digit `d`
    of any Unicode `Nd` numeral system: Unicode superscript/subscript glyph for ASCII `0-9`, or
    `\\u207a{d}` / `\\u208b{d}` for non-ASCII `Nd` digits."""
    if has_unicode_script_digit(d):
        return SUBSCRIPT_DIGITS[int(d)] if lowered else SUPERSCRIPT_DIGITS[int(d)]
    return f"\u208b{d}" if lowered else f"\u207a{d}"


def script_form_sym(ch: str, *, sup: bool, sub: bool) -> str:
    """The cell symbol of a letter or a sign written raised (`sup`), lowered (`sub`) or both (a lowered glyph
    inside a raised run): the raised and the lowered form are told apart as digits are."""
    if sup and sub:
        return f"\u207a\u208b{ch}"
    return f"\u207a{ch}" if sup else f"\u208b{ch}"


def script_form_base(sym: str) -> str:
    """The letter or sign under a cell symbol from `script_form_sym`, else `sym` itself: what a cell is,
    whatever form its key keeps at the point (a cell's role never reads the key's form)."""
    if len(sym) <= 1 or sym[0] not in "\u207a\u208b":
        return sym
    if len(sym) > 2 and sym.startswith("\u207a\u208b"):
        return sym[2:]
    return sym[1:]


_SUP_DIGIT_MAP: dict[str, str] | None = None
_SUB_DIGIT_MAP: dict[str, str] | None = None
_ALL_SCRIPT_DIGIT_MAP: dict[str, str] | None = None


def script_digit_plain(sym: str, *, lowered: bool | None = None) -> str | None:
    """Plain decimal digit underlying a raised/lowered digit cell symbol from `script_digit_sym`, or None."""
    n = len(sym)
    if n == 1:
        global _SUP_DIGIT_MAP, _SUB_DIGIT_MAP, _ALL_SCRIPT_DIGIT_MAP
        if _ALL_SCRIPT_DIGIT_MAP is None:
            _SUP_DIGIT_MAP = {ch: str(i) for i, ch in enumerate(SUPERSCRIPT_DIGITS)}
            _SUB_DIGIT_MAP = {ch: str(i) for i, ch in enumerate(SUBSCRIPT_DIGITS)}
            _ALL_SCRIPT_DIGIT_MAP = {**_SUP_DIGIT_MAP, **_SUB_DIGIT_MAP}
        if lowered is None:
            return _ALL_SCRIPT_DIGIT_MAP.get(sym)
        return _SUB_DIGIT_MAP.get(sym) if lowered else _SUP_DIGIT_MAP.get(sym)
    if n == 2:
        c0 = sym[0]
        if c0 == "\u207a":
            if lowered is not True and is_decimal(sym[1]):
                return sym[1]
        elif c0 == "\u208b":
            if lowered is not False and is_decimal(sym[1]):
                return sym[1]
    return None


@functools.cache
def script_decomposition(ch: str) -> tuple[str, str] | None:
    """The form (`sup` or `sub`) and the plain characters of a raised or lowered glyph, read from its
    compatibility decomposition (`<super>` or `<sub>`), or None: the one reading of a script glyph."""
    parts = ucd.decomposition(ch).split()
    if len(parts) < 2 or parts[0] not in ("<super>", "<sub>"):
        return None
    return "sup" if parts[0] == "<super>" else "sub", "".join(chr(int(p, 16)) for p in parts[1:])


def script_form_letter(ch: str) -> tuple[str, str] | None:
    """The plain letter and the form (`sup` or `sub`) of a raised or lowered glyph of a letter (`ᴰ`, `ₐ`), or
    None."""
    found = script_decomposition(ch)
    if found and len(found[1]) == 1 and ucd.category(found[1])[0] == "L":
        return found[1], found[0]
    return None


def script_glyph_plain(ch: str) -> tuple[str, str] | None:
    """The plain character and the form (`sup` or `sub`) of a raised or lowered glyph of a letter or a decimal
    digit, or None."""
    if not is_script_form(ch):
        return None
    form, plain = script_decomposition(ch)
    return plain[0], form


def is_script_form(ch: str) -> bool:
    """Whether `ch` is a raised or lowered glyph of a letter or decimal digit (compatibility decomposition
    `<super>` or `<sub>` of characters in General Category `L*` or `Nd`): the typographic form that the
    Cased fold keeps and the Words fold folds."""
    found = script_decomposition(ch)
    return found is not None and all(
        ucd.category(c) in ("Lu", "Ll", "Lt", "Lm", "Lo", "Nd") for c in found[1]
    )


def script_glyph_form(ch: str) -> str | None:
    """`sup` or `sub` when `ch` is a raised or lowered glyph (a digit, a sign, a bracket or a letter), else
    None."""
    if len(ch) == 2 and ch[0] in "\u207a\u208b":
        return "sup" if ch[0] == "\u207a" else "sub"  # (a symbol cell already in its raised or lowered form)
    if ch in RAISED_GLYPHS:
        return "sup"
    if ch in LOWERED_GLYPHS:
        return "sub"
    found = script_form_letter(ch)
    return found[1] if found else None


@functools.cache
def glyph_kind(c: str) -> str | None:
    """`sup` or `sub` for a Unicode superscript or subscript glyph whose base is ASCII (`²` `₂` `ᵗ` `ʰ` `⁽`
    `₊`), else None. `™` and `℠` are trademark signs, not raised letters."""
    if c in SERVICE_TRADEMARK_MARKS:
        return None
    found = script_decomposition(c)
    if found is None or not found[1].isascii():
        return script_glyph_form(c)  # (the raised and lowered minus stand for U+2212, which is no ASCII)
    return found[0]


def is_category(ch: str, *cats: str) -> bool:
    """Whether `ch` has one of the given Unicode General Categories."""
    return ucd.category(ch) in cats


def is_alnum(ch: str) -> bool:
    """Whether `ch` is a letter or a digit of any script (`str.isalnum`)."""
    return ucd.isalnum(ch)


def is_letter(ch: str) -> bool:
    """Whether `ch` is a letter of any script (`str.isalpha`)."""
    return ucd.isalpha(ch)


def is_decimal(ch: str) -> bool:
    """Whether `ch` is a decimal digit (`str.isdecimal`)."""
    return ucd.isdecimal(ch)


def is_digit(ch: str) -> bool:
    """Whether `ch` is a digit of any kind, raised and lowered ones too (`str.isdigit`)."""
    return ucd.isdigit(ch)


def is_blank(ch: str) -> bool:
    """Whether `ch` is a Unicode White_Space character. `str.isspace` also holds U+001C-U+001F, controls that
    draw nothing and are dropped inside a word, so they are not blanks."""
    return ucd.isspace(ch) and not "\x1c" <= ch <= "\x1f"


def is_mark(ch: str) -> bool:
    """Whether `ch` is a combining mark (General Category `M*`)."""
    return ucd.category(ch)[0] == "M"


def is_nonspacing_mark(ch: str) -> bool:
    """Whether `ch` is a non-spacing or enclosing mark (General Category `Mn`, `Me`)."""
    return is_category(ch, "Mn", "Me")


def is_letter_or_digit_category(ch: str) -> bool:
    """Whether `ch` is a letter (`Lu`, `Ll`, `Lt`, `Lo`) or a decimal digit (`Nd`) by General Category."""
    return is_category(ch, "Lu", "Ll", "Lt", "Lo", "Nd")


def is_word_char(ch: str) -> bool:
    """Whether `ch` is part of a word: a letter, a number or a mark (General Category `L*`, `N*`, `M*`)."""
    return ucd.category(ch)[0] in "LNM"


def is_symbol_glyph(ch: str) -> bool:
    """Whether `ch` is an other symbol or a math symbol (General Category `So`, `Sm`)."""
    return is_category(ch, "So", "Sm")


def is_invisible_or_blank(ch: str) -> bool:
    """Whether `ch` draws nothing: white space, a format or control character, or a separator."""
    return ucd.isspace(ch) or (
        ucd.category(ch) in ("Cf", "Cc", "Zs", "Zl", "Zp") and ch not in VISIBLE_FORMAT
    )


def fold_math_delimiters(text: str) -> str:
    """Read equivalent double delimiters as the same visible bars and brackets."""
    return text.translate(MATH_DELIMITER_FOLD)


def is_raised_non_mark_symbols(text: str) -> bool:
    """Whether a raised run's text is made only of `NOT_FOOTNOTE_MARKS` (`#`):
    `docs/scoring/reader.md` — never a free footnote mark."""
    s = text.strip()
    return bool(s) and all(ch in NOT_FOOTNOTE_MARKS for ch in s)


def _binary_form_by_name(c: str) -> str | None:
    name = ucd.name(c, "")
    if not name.startswith("N-ARY "):
        return None
    for twin in (name[6:], name[6:].removesuffix(" OPERATOR")):
        try:
            return ucd.lookup(twin)
        except KeyError:
            continue
    return None


def letter_script(c: str) -> str:
    """The Unicode script name prefix of `c` (e.g. `'LATIN'`, `'GREEK'`, `'CYRILLIC'`)."""
    return ucd.name(c, "?").split(" ")[0]


def own_math_cell(c: str) -> bool:
    """A math letter or digit that NFKC would fold to a plain one but that stays its own cell: the
    double-struck, fraktur, script, sans-serif and monospace alphabets (`𝔸 𝕏 𝟙 𝒫`) and the letterlike
    letters (`ℓ ℝ ℂ ℘`). The plain bold and italic alphabets are the letter with an attribute: they fold."""
    if ucd.normalize("NFKC", c) == c or c == PLANCK_H:  # (Planck's constant is the italic h)
        return False
    cp = ord(c)
    if 0x1D400 <= cp <= 0x1D7FF:
        style = ucd.name(c, "").removeprefix("MATHEMATICAL ")
        return not style.startswith(("BOLD ITALIC ", "BOLD ", "ITALIC ")) or style.startswith(
            ("BOLD FRAKTUR ", "BOLD SCRIPT ", "BOLD ITALIC SANS", "BOLD SANS")
        )
    return 0x2100 <= cp <= 0x214F and ucd.category(c)[0] == "L"


def compat_tag(ch: str) -> str:
    """The compatibility tag of `ch`'s Unicode decomposition (`<wide>`, `<circle>`, ...), or empty."""
    d = ucd.decomposition(ch)
    return d.split()[0] if d.startswith("<") else ""


def is_enclosed_form(ch: str) -> bool:
    """Whether `ch` is an enclosed alphanumeric that is a symbol of its own: a `<circle>` form (`①`), or a
    negative or dingbat circled numeral (no decomposition: U+24EB-24FF, U+2776-2793)."""
    if compat_tag(ch) == "<circle>":
        return True
    o = ord(ch)
    return not ucd.decomposition(ch) and (0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793)


def in_math_font(text: str, variant: str) -> str:
    prefixes = MATH_FONTS.get(variant)
    if not prefixes:
        return text
    out = []
    for ch in text:
        found = ch
        if has_math_font_glyph(ch):
            kind = (
                "DIGIT " + ucd.name(ch).split()[-1]
                if ucd.isdigit(ch)
                else (("CAPITAL " if "A" <= ch <= "Z" else "SMALL ") + chr(ord(ch) & ~0x20))
            )
            for prefix in prefixes:
                try:
                    found = ucd.lookup(f"{prefix} {kind}")
                    break
                except KeyError:
                    continue
        out.append(found)
    return "".join(out)


def has_math_style(ch: str, style: str) -> bool:
    """Whether the Unicode name contains the requested mathematical style."""
    return style in ucd.name(ch, "")


def fraction_box(numerator: str, denominator: str) -> str:
    """The one reading of a rendered fraction (a vulgar glyph, `\\frac`): a blank on each side of the bar's
    operands, so that the box never fuses with its neighbours and no digit group runs across it. A numerator
    glyph (`⅟`) has no denominator yet: the number after it is its denominator, and no blank closes it."""
    return f" {numerator}/{denominator} " if denominator else f" {numerator}/"


def fraction_parts(c: str) -> tuple[str, str] | None:
    """The numerator and denominator of a vulgar-fraction glyph, from its Unicode decomposition (`<fraction>`:
    `½` is `1`, `2`; the numerator glyph `⅟` is `1`, ``), or None for any other character."""
    parts = ucd.decomposition(c).split()
    if parts[:1] != ["<fraction>"]:
        return None
    numerator, _, denominator = "".join(chr(int(p, 16)) for p in parts[1:]).partition("\u2044")
    return numerator, denominator


def is_fraction_glyph(c: str) -> bool:
    return fraction_parts(c) is not None


def joining_type(c: str) -> str:
    """Classify `c` by its Unicode Arabic joining type: 'T' (transparent), 'D' (joins prev), or 'N'."""
    if JOINER_TRANSPARENT_RE.fullmatch(c):
        return "T"
    if JOINER_JOINS_PREV_RE.fullmatch(c):
        return "D"
    return "N"


def _build_unicode_decomps():
    _ALL_CODE_POINTS = "".join(map(chr, range(0x110000)))
    (
        _SUPER_FORMS,
        _SUB_FORMS,
        SCRIPT_GLYPH_FORMS,
        SPACE_MARK_NFKC,
        VULGAR_FRACTIONS,
        _COMPAT_CANDIDATES,
    ) = _decomposition_tables(_ALL_CODE_POINTS)
    CURRENCY_IDEOGRAPHS = "\u5186\u5143\u5713\u5706\uc6d0"
    return (
        _ALL_CODE_POINTS,
        _SUPER_FORMS,
        _SUB_FORMS,
        SCRIPT_GLYPH_FORMS,
        SPACE_MARK_NFKC,
        VULGAR_FRACTIONS,
        _COMPAT_CANDIDATES,
        CURRENCY_IDEOGRAPHS,
    )


def _build_sign_and_script_sets():
    # docs/scoring/present-number.md#the-number-classes: "A minus sign (`-`, `−`, `－`, `﹣`)"
    MINUS_SIGNS = "-−－﹣"
    # docs/scoring/present-number.md#the-number-classes: "`±5`, `∓5` and `+5` are read as spelled"
    PLUS_SIGNS = "+＋"
    # docs/scoring/present-number.md#the-number-classes: "`±5`, `∓5` and `+5` are read as spelled"
    PLUS_MINUS_SIGNS = "±∓"
    # docs/scoring/reader.md#what-a-quantity-is: "a sign belongs to it when it stands right before the digits"
    ARITHMETIC_SIGNS = PLUS_SIGNS + MINUS_SIGNS
    # docs/scoring/chain.md#symbol-classes: "are `+ ＋ − － ﹣`"
    RAISED_EXPONENT_SIGNS = "+\uff0b\u2212\uff0d\ufe63"
    # docs/scoring/reader.md#what-a-quantity-is: "a sign belongs to it when it stands right before the digits"
    SIGNS = MINUS_SIGNS + PLUS_SIGNS + PLUS_MINUS_SIGNS
    _SUPER_BLOCK = {
        c: b for c, b in _SUPER_FORMS.items() if "\u2070" <= c <= "\u209f" or c in "\u00b2\u00b3\u00b9"
    }
    _SUB_BLOCK = {c: b for c, b in _SUB_FORMS.items() if "\u2070" <= c <= "\u209f"}
    MINUS_SIGN = "\u2212"
    SIGN_SCRIPT_FORMS: dict[str, tuple[str, str]] = {
        ("-" if base == MINUS_SIGN else base): (
            next(c for c, b in _SUPER_BLOCK.items() if b == base),
            next(c for c, b in _SUB_BLOCK.items() if b == base),
        )
        for base in ("+", MINUS_SIGN)
    }
    SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]
    SCRIPT_SIGN_MAP: dict[str, str] = {
        glyph: base for base, forms in SIGN_SCRIPT_FORMS.items() for glyph in forms
    }
    SUPERSCRIPT_SIGNS = "".join(sorted(c for c, b in _SUPER_BLOCK.items() if b in ("+", MINUS_SIGN)))
    TEX_SCRIPT_MARKERS = "_^"
    WRAPPED_TAGS = {"sup": "wrapped:sup", "sub": "wrapped:sub"}
    ABBREVIATION_STOP = "."  # (the full stop that ends an abbreviation and so its word: `al.`)
    ASCII_DIGITS = "0123456789"
    SUPERSCRIPT_DIGITS = "".join(
        sorted((c for c, b in _SUPER_BLOCK.items() if ucd.isdecimal(b)), key=_SUPER_BLOCK.get)
    )
    TO_RAISED_DIGITS = str.maketrans("0123456789", SUPERSCRIPT_DIGITS)
    FROM_RAISED_DIGITS = str.maketrans(SUPERSCRIPT_DIGITS, "0123456789")
    SUBSCRIPT_DIGITS = "".join(
        sorted((c for c, b in _SUB_BLOCK.items() if ucd.isdecimal(b)), key=_SUB_BLOCK.get)
    )
    SUPERSCRIPT_OTHERS = "".join(
        sorted(
            c
            for c, b in _SUPER_BLOCK.items()
            if not ucd.isdecimal(b) and b not in ("+", MINUS_SIGN) and c >= "\u2070"
        )
    )
    SUBSCRIPT_OTHERS = "".join(
        sorted(c for c, b in _SUB_BLOCK.items() if not ucd.isdecimal(b) and b not in ("+", MINUS_SIGN))
    )
    RAISED_GLYPHS = SUPERSCRIPT_SIGNS + SUPERSCRIPT_DIGITS + SUPERSCRIPT_OTHERS
    LOWERED_GLYPHS = (
        SUBSCRIPT_DIGITS + SUBSCRIPT_OTHERS + SIGN_SCRIPT_FORMS["+"][1] + SIGN_SCRIPT_FORMS["-"][1]
    )
    return (
        MINUS_SIGNS,
        PLUS_SIGNS,
        PLUS_MINUS_SIGNS,
        ARITHMETIC_SIGNS,
        RAISED_EXPONENT_SIGNS,
        SIGNS,
        _SUPER_BLOCK,
        _SUB_BLOCK,
        MINUS_SIGN,
        SIGN_SCRIPT_FORMS,
        SUP_MINUS,
        SCRIPT_SIGN_MAP,
        SUPERSCRIPT_SIGNS,
        TEX_SCRIPT_MARKERS,
        WRAPPED_TAGS,
        ABBREVIATION_STOP,
        ASCII_DIGITS,
        SUPERSCRIPT_DIGITS,
        TO_RAISED_DIGITS,
        FROM_RAISED_DIGITS,
        SUBSCRIPT_DIGITS,
        SUPERSCRIPT_OTHERS,
        SUBSCRIPT_OTHERS,
        RAISED_GLYPHS,
        LOWERED_GLYPHS,
    )


def _build_dash_and_leader_sets():
    # docs/scoring/chain.md#underscores-and-leaders: "the dash family `- ‐ ‑ ‒ – — ― −`"
    DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015"
    # docs/scoring/chain.md#underscores-and-leaders: "the dash family `- ‐ ‑ ‒ – — ― −`"
    DASH_FAMILY = "-" + DASHES + "\u2212"
    # docs/scoring/reader.md#the-reader: "A hyphen (`-`, U+2010, U+2011)"
    HYPHENS = "-‐‑"
    # docs/scoring/list_markers.md#how-it-reads: "the wrap hyphens at a line break are `-`, `‐`, `‑`, `‒`,
    # `–`, `—`, soft hyphen, `﹣`, `－`"
    WRAP_HYPHENS = "-‐‑‒–—\xad﹣－"
    # docs/scoring/reader.md#tokens: "a hyphen or apostrophe between two letters is not one: it stays in the
    # word"
    WORD_INNER_MARKS = "-‐‑'’ʼꞌꞋ"
    # docs/scoring/chain.md#digit-runs-rule-digit_runs: "separators (`-`, `,`, `.`, `:`, `;`, `、`"
    DIGIT_RUN_SEPARATORS = "-,.:;\u2010\u2011\u3001"
    ITEM_NUMBER_STOPS = ".)\u3001"
    STOP_NEEDS_NO_BLANK = "".join(
        c for c in ITEM_NUMBER_STOPS if ucd.east_asian_width(c) in ("W", "F")
    )
    LIST_SEPARATORS = ",:;、"
    # docs/scoring/chain.md#symbol-classes: "Edge signs at a word boundary are `- : ‐ ‑`."
    EDGE_SIGNS = "-:‐‑"
    # docs/scoring/chain.md#symbol-classes: "Code separators inside an identifier or code run are `- / . , : ;
    # _ ‐ ‑`."
    CODE_SEPARATORS = "-/.,:;_‐‑"
    # docs/scoring/chain.md#symbol-classes: "Code punctuation inside a quantity code token is `- · / _`."
    CODE_PUNCT = "-·/_"
    # docs/scoring/chain.md#symbol-classes: "Footnote-list range dashes are `- –`"
    RANGE_DASHES = "-–"
    # docs/scoring/chain.md#underscores-and-leaders: "dots, the middle dot `·`, or the dash family"
    ELLIPSIS = "…"
    LEADER_DOTS = ".\u00b7\u3002"
    # docs/scoring/chain.md#symbol-classes: "plain leader/placeholder dots are `. ·`"
    PLAIN_DOTS = ".\u00b7"
    return (
        DASHES,
        DASH_FAMILY,
        HYPHENS,
        WRAP_HYPHENS,
        WORD_INNER_MARKS,
        DIGIT_RUN_SEPARATORS,
        ITEM_NUMBER_STOPS,
        STOP_NEEDS_NO_BLANK,
        LIST_SEPARATORS,
        EDGE_SIGNS,
        CODE_SEPARATORS,
        CODE_PUNCT,
        RANGE_DASHES,
        ELLIPSIS,
        LEADER_DOTS,
        PLAIN_DOTS,
    )


def _build_decimal_and_cjk_sets():
    UNIT_DOTS = "\u00b7\u2219\u22c5"
    VOWEL_MARKS = frozenset(
        c
        for script, lo, hi in (("Arabic", 27, 35), ("Hebrew", 10, 26))
        for c in regex.findall(rf"\p{{Script_Extensions={script}}}", _ALL_CODE_POINTS)
        if ucd.category(c) == "Mn" and lo <= ucd.combining(c) <= hi
    )
    return (
        ".．",
        ".．,'",
        "/⁄",
        "十百千万億兆萬亿",
        ",.",
        "'’ʼ",
        UNIT_DOTS,
        ("\u00b7", "\u22c5", "\u2219", "\\cdot", "\\cdotp", "\\centerdot", "\\sdot"),
        UNIT_DOTS + "\u00d7/",
        "、､﹑",
        "，．：；！？",
        "–—，。；：！？、（）［］｛｝【】「」『』〈〉《》",
        "\u2013\u2014",
        "\u318d\u30fb\uff65\u2027",
        VOWEL_MARKS,
        "".join(c for c in map(chr, range(0x80)) if ucd.category(c) == "Pe"),
        "xX\u00d7\u0445\u0425",
        "\u00a8\u02dc\u02c6\u02da\u00b8\u02d8\u02c7\u02d9\u02dd",
    )


def _build_space_and_quote_sets():
    # docs/scoring/reader.md#what-a-quantity-is: "a thin or narrow no-break space"
    THIN_SPACES, GROUP_SPACES = "\u2009\u202f", " \xa0\u2009\u202f"
    NON_ASCII_GROUP_SPACES, PLAIN_SPACES = "\xa0\u2009\u202f", " \xa0"
    SINGLE_QUOTES, DOUBLE_QUOTES = "‘’‛ʼ`´′ꞌꞋ", "“”‟"
    QUOTES = "\"'" + SINGLE_QUOTES + DOUBLE_QUOTES + "\u201a\u201e\u00ab\u00bb\u2039\u203a"
    MATH_LEADER_GLYPHS = ELLIPSIS + "⋯"
    MATH_DELIMITER_FOLD = str.maketrans(
        {"\u2223": "|", "\u2225": "||", "\u2016": "||", "\u27e6": "[[", "\u27e7": "]]"}
    )
    # docs/scoring/chain.md#symbol-classes: "Closing quotes before a superscript footnote mark are `" ' ” ’ »
    # › “`."
    CLOSING_QUOTES = "\"'\u201d\u2019\u00bb\u203a\u201c"
    # docs/scoring/present-latex.md#how-it-reads: "Unicode prime marks ′"
    PRODUCT_DOTS = frozenset({".", "\u00b7", "\u22c5"})
    MATH_PRIMES = "'\u2032"
    MATH_TRANSPOSE_FOLD = str.maketrans({"⊤": "T", "⊺": "T", "𝖳": "T"})
    ASCII_OPENERS = "".join(c for c in map(chr, range(0x80)) if ucd.category(c) == "Ps")
    OPEN_BRACKETS = ASCII_OPENERS + "<\u27e8\u2308\u230a"
    # docs/scoring/reader.md#what-a-quantity-is: "space, an opening bracket, `=`, an operator or a CJK
    # character"
    SIGN_BEFORE = frozenset(ASCII_OPENERS + "<=:;,/*\u00d7\u00f7^|&~\"'\u201c\u2018\u00ab\u00bf\u00a1")
    # docs/scoring/chain.md#symbol-classes: "Openers before a signed number are `( [ { , ; : = （ ： ； ，`."
    SIGN_BEFORE_OPENERS = ASCII_OPENERS + ",;:=\uff08\uff1a\uff1b\uff0c"
    BOX_OPENER = "["  # (the bracket a box `[ ]`, `[x]` opens with)
    MARK_BRACKET_OPENERS = "(["
    return (
        THIN_SPACES,
        GROUP_SPACES,
        NON_ASCII_GROUP_SPACES,
        PLAIN_SPACES,
        SINGLE_QUOTES,
        DOUBLE_QUOTES,
        QUOTES,
        MATH_LEADER_GLYPHS,
        MATH_DELIMITER_FOLD,
        CLOSING_QUOTES,
        PRODUCT_DOTS,
        MATH_PRIMES,
        MATH_TRANSPOSE_FOLD,
        ASCII_OPENERS,
        OPEN_BRACKETS,
        SIGN_BEFORE,
        SIGN_BEFORE_OPENERS,
        BOX_OPENER,
        MARK_BRACKET_OPENERS,
    )


def _build_list_and_footnote_sets():
    # docs/scoring/reader.md#a-bullet-that-starts-a-line-rule-bullet_free: "A bullet glyph (`•`, `‣`, `◦`,
    # `▪`, `▶`, `∙`, `●`)"
    BULLETS = "\u2022\u2023\u25e6\u25aa\u25b6\u2219\u25cf"
    # docs/scoring/list_markers.md#how-it-reads: "The markdown unordered list bullets are `-`, `+`, `*`"
    MARKDOWN_LIST_MARKERS = "-+*"
    LIST_STYLE_ENUMERATORS = {
        "decimal": "1",
        "decimal-leading-zero": "1",
        "lower-alpha": "a",
        "lower-latin": "a",
        "upper-alpha": "A",
        "upper-latin": "A",
        "lower-roman": "i",
        "upper-roman": "I",
    }
    LIST_STYLE_SYMBOLS = frozenset({"disc", "circle", "square"})
    LIST_STYLE_NONE = "none"
    LIST_TYPE_ATTRS = {
        "1": "decimal",
        "a": "lower-alpha",
        "A": "upper-alpha",
        "i": "lower-roman",
        "I": "upper-roman",
    }
    LATEX_TABLE_ENVS = ("tabular", "tabularx", "tabular*", "longtable")
    BULLET_PAREN = "()"
    TYPED_BULLET_SIGNS = "-*"  # signs that open a typed list item (`+` is a sign, not a marker)
    SYMBOL_BULLETS = frozenset(TYPED_BULLET_SIGNS + BULLETS)
    # docs/scoring/reader.md#tokens:
    # "a `<sup>` of 1 to 3 digits (signs between them included, `a²⁻³`) or `* † ‡ § ¶`"
    FOOTNOTE_MARKS = "*†‡§¶"
    # docs/scoring/chain.md#symbol-classes: "inline dagger symbols whose leading space is free are `† ‡ § ¶`."
    DAGGERS = "†‡§¶"
    # docs/scoring/reader.md#tokens: "`#` is not a footnote mark anywhere"
    NOT_FOOTNOTE_MARKS = "#"
    return (
        BULLETS,
        MARKDOWN_LIST_MARKERS,
        LIST_STYLE_ENUMERATORS,
        LIST_STYLE_SYMBOLS,
        LIST_STYLE_NONE,
        LIST_TYPE_ATTRS,
        LATEX_TABLE_ENVS,
        BULLET_PAREN,
        TYPED_BULLET_SIGNS,
        SYMBOL_BULLETS,
        FOOTNOTE_MARKS,
        DAGGERS,
        NOT_FOOTNOTE_MARKS,
    )


def _build_currency_and_operator_sets():
    # docs/scoring/reader.md#one-reading-of-a-number-claim: "a currency sign (`$ € £ ¥ ￥ ￡ ￠ ＄ ￦`)"
    CURRENCY_SIGNS = (
        "".join(c for c in map(chr, range(sys.maxunicode + 1)) if ucd.category(c) == "Sc")
        + CURRENCY_IDEOGRAPHS
    )
    # docs/scoring/present-number.md#the-number-classes: "A percent sign (`%`, `％`)"
    PERCENT_SIGNS = "".join(
        c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PERCENT SIGN")
    )
    # docs/scoring/present-number.md#the-number-classes: "A per mille sign (`‰`)"
    PER_MILLE = "".join(
        c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PER MILLE SIGN")
    )
    PER_MILLE_SIGN = ucd.lookup("PER MILLE SIGN")
    PER_TEN_THOUSAND = "".join(
        c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PER TEN THOUSAND SIGN")
    )
    # docs/scoring/chain.md#number-notation-three-spacing-propositions-rules-quantity_spec-digit_runs: "the
    # other operator signs `× ÷ · ≤ ≥ ≠ ≈` anywhere"
    OPERATOR_SIGNS = "×÷·≤≥≠≈"
    # docs/scoring/chain.md#number-notation-three-spacing-propositions-rules-quantity_spec-digit_runs: "and
    # for `=` `<` `>` between two numbers"
    COMPARISON_SIGNS = "=<>"
    # docs/scoring/chain.md#symbol-classes: "Exponent operators before a superscript digit are `+ − = < > × ÷
    # ≤ ≥`"
    EXPONENT_OPERATORS = "+−=<>×÷≤≥"
    EXPONENT_OPERATOR_SET = frozenset(EXPONENT_OPERATORS)
    BREAK_OPERATOR_SET = frozenset(PLUS_MINUS_SIGNS + OPERATOR_SIGNS)
    # docs/scoring/chain.md#symbol-classes: "Inline math marks in a text claim are `\ ^ _ = < > + ± × · −`"
    MATH_MARK_CHARS = "\\^_=<>+\u00b1\u00d7\u00b7\u2212"
    # docs/scoring/chain.md#symbol-classes: "plain-math span operators are `± ∓ × ÷ ≤ ≥ ≠ ≈ < > = + − -`"
    PLAIN_MATH_OPS = "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-"
    # docs/scoring/chain.md#symbol-classes: "Formula core operators are `= < > ≤ ≥ ≠ ≈ ± ∓`"
    FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\u2264\u2265\u2260\u2248" + PLUS_MINUS_SIGNS
    # docs/scoring/chain.md#symbol-classes: "multiply/divide signs are `× ÷`"
    MULTIPLY_DIVIDE = "\u00d7\u00f7"
    # docs/scoring/chain.md#symbol-classes: "Gold lint math operators are `= < > ≤ ≥ ± ∓ × ÷ − + / ^ ≈ ≠`"
    GOLD_MATH_OPERATORS = "=<>\u2264\u2265\u00b1\u2213\u00d7\u00f7\u2212+/^\u2248\u2260"
    # docs/scoring/laws.md#equivalent-double-delimiters-read-alike-and-a-single-delimiter-is-distinct: "Plain
    # text keeps its double delimiters (`[[x]]`, `||x||`, `‖x‖`, `⟦x⟧`)"
    DOUBLE_DELIMITERS = frozenset({"||", "[[", "]]"})
    OPERATOR_BOXES = "\u22a0"
    return (
        CURRENCY_SIGNS,
        PERCENT_SIGNS,
        PER_MILLE,
        PER_MILLE_SIGN,
        PER_TEN_THOUSAND,
        OPERATOR_SIGNS,
        COMPARISON_SIGNS,
        EXPONENT_OPERATORS,
        EXPONENT_OPERATOR_SET,
        BREAK_OPERATOR_SET,
        MATH_MARK_CHARS,
        PLAIN_MATH_OPS,
        FORMULA_CORE_OPERATORS,
        MULTIPLY_DIVIDE,
        GOLD_MATH_OPERATORS,
        DOUBLE_DELIMITERS,
        OPERATOR_BOXES,
    )


def _build_checkbox_and_invisible_sets():
    # docs/scoring/present-text.md#checkbox-symbol-classes: "checked boxes `☑ ☒ ⊠ 🗹 ■ ◼ ⬛ ▣ ● ◉`"
    CHECKED_GLYPHS = "☑☒⊠🗹■◼⬛▣●◉"
    # docs/scoring/present-text.md#checkbox-symbol-classes: "ticks `✓ ✔ ✅`"
    TICK_GLYPHS = "✓✔✅"
    # docs/scoring/present-text.md#checkbox-symbol-classes: "crosses `✗ ✘ ✕ ✖ ☓ ❌`"
    CROSS_GLYPHS = "✗✘✕✖☓❌"
    # docs/scoring/present-text.md#checkbox-symbol-classes: "checked boxes `☑ ☒ ⊠ 🗹 ■ ◼ ⬛ ▣ ● ◉`, ticks `✓ ✔
    # ✅`, crosses `✗ ✘ ✕ ✖ ☓ ❌`"
    CHECKED_BOXES_AND_MARKS = CHECKED_GLYPHS + TICK_GLYPHS + CROSS_GLYPHS
    # docs/scoring/present-text.md#checkbox-symbol-classes: "unchecked boxes `☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯`"
    UNCHECKED_GLYPHS = (
        "\u2610\u25a1\u25a2\u25fb\u274f\u2751\u2752\u2b1c\u25ab\u25fd\u2b1a\U0001f532\u25cb\u25ef"
    )
    # docs/scoring/present-text.md#checkbox-symbol-classes: "box fills `■ ◼ ●`"
    BOX_FILLS = "\u25a0\u25fc\u25cf"
    CHECKED_KEY, UNCHECKED_KEY, TICK_KEY, CROSS_KEY = "\u2612", "\u2610", "\u2713", "\u2717"
    CHECKBOX_KEY = {
        **dict.fromkeys(CHECKED_GLYPHS, CHECKED_KEY),
        **dict.fromkeys(UNCHECKED_GLYPHS, UNCHECKED_KEY),
        **dict.fromkeys(TICK_GLYPHS, TICK_KEY),
        **dict.fromkeys(CROSS_GLYPHS, CROSS_KEY),
    }
    CHECKBOX_STATES = CHECKED_KEY + UNCHECKED_KEY + TICK_KEY + CROSS_KEY
    ENCLOSING_CIRCLE = ucd.lookup("COMBINING ENCLOSING CIRCLE")
    AROUND_CIRCLES = ucd.lookup("HEAVY LARGE CIRCLE") + ucd.lookup("LARGE CIRCLE")
    ZERO_WIDTH_JOINERS = "".join(
        c for c in map(chr, range(0x2000, 0x2100)) if regex.match(r"\p{Join_Control}", c)
    )
    MONGOLIAN_FVS = "".join(
        c for c in map(chr, range(0x1800, 0x1900)) if "FREE VARIATION SELECTOR" in ucd.name(c, "")
    )
    PLANCK_H = "ℎ"
    MATH_FONT_FLAG = "~font"
    # docs/scoring/present-text.md#rules: "A soft hyphen, a left-to-right or right-to-left mark, a word joiner
    # or a byte order mark is no text"
    SPLITTING_INVISIBLES = "\xad\u200e\u200f\u2060\ufeff"
    OBJECT_REPLACEMENT_CHAR = "\ufffc"
    # docs/scoring/page_near_empty.md#how-it-reads: "invisible format"
    INVISIBLES_LINT = "\u0640\u200b" + SPLITTING_INVISIBLES
    MATH_INVISIBLES = "\u2061\u2062\u2063\u2064\u200b"
    MATH_NEGATIVE_SPACE_MARK = "\u2063"
    MATH_SPACE_EM = {
        "\u200a": 1 / 36,
        "\u2009": 1 / 6,
        "\u2005": 1 / 4,
        "\u2004": 1 / 3,
        "\u00a0": 1 / 3,
        "\u2002": 1 / 2,
        "\u2003": 1,
    }
    return (
        CHECKED_GLYPHS,
        TICK_GLYPHS,
        CROSS_GLYPHS,
        CHECKED_BOXES_AND_MARKS,
        UNCHECKED_GLYPHS,
        BOX_FILLS,
        CHECKED_KEY,
        UNCHECKED_KEY,
        TICK_KEY,
        CROSS_KEY,
        CHECKBOX_KEY,
        CHECKBOX_STATES,
        ENCLOSING_CIRCLE,
        AROUND_CIRCLES,
        ZERO_WIDTH_JOINERS,
        MONGOLIAN_FVS,
        PLANCK_H,
        MATH_FONT_FLAG,
        SPLITTING_INVISIBLES,
        OBJECT_REPLACEMENT_CHAR,
        INVISIBLES_LINT,
        MATH_INVISIBLES,
        MATH_NEGATIVE_SPACE_MARK,
        MATH_SPACE_EM,
    )


def _build_math_spacing_sets():
    WIDE_SPACE_EM = 5 / 18
    MATH_SPACE_NARROW, MATH_SPACE_WIDE, MATH_SPACE_QUAD = "\u2009", "\u2003", "\u2001"
    DOUBLE_STRUCK_DIGITS = range(0x1D7D8, 0x1D7E2)
    COMBINING_MACRON = "\u0304"
    TEXT_MODE_COMMANDS = (
        "text", "textbf", "textit", "textrm", "textsf", "texttt", "textnormal", "textup", "textmd", "textsl",
        "textsc", "emph", "mbox", "hbox",
    )  # fmt: skip
    TEXT_MODE_ROMAN = ("text", "textrm", "textnormal", "mbox")
    MATH_CELL_SEAM = "\u2002"
    QUAD_EM = 1.0
    MATH_SPACE_WRITTEN = {
        MATH_SPACE_QUAD: "\u2003",
        MATH_SPACE_WIDE: "\u2005\u200a",
        MATH_SPACE_NARROW: "\u2009",
    }
    PRIME_GLYPHS = MATH_PRIMES[1] + "\u2033\u2034"
    return (
        WIDE_SPACE_EM,
        MATH_SPACE_NARROW,
        MATH_SPACE_WIDE,
        MATH_SPACE_QUAD,
        DOUBLE_STRUCK_DIGITS,
        COMBINING_MACRON,
        TEXT_MODE_COMMANDS,
        TEXT_MODE_ROMAN,
        MATH_CELL_SEAM,
        QUAD_EM,
        MATH_SPACE_WRITTEN,
        PRIME_GLYPHS,
    )


def _build_math_root_and_array_sets():
    UNICODE_SPACES = "".join(c for c in map(chr, range(0x80, 0x10000)) if ucd.category(c) == "Zs")
    ARROW_RIGHT, ARROW_LEFT, ARROW_UP = "➔➜➝➞➡⟶⭢⮕", "⟵⬅⭠", "⬆⭡"
    ARROW_DOWN = "\u2b07\u2b63"
    # docs/scoring/present-latex.md#how-it-reads: "Unicode math in plain text is math in the output: a line of
    # plain text holding √, ∛, ∜, ∑, ∏, ∫"
    GOLD_MATH_GLYPHS = "\u221a\u2211\u222b\u2208\u221e"
    # docs/scoring/present-latex.md#how-it-reads: "Unicode math in plain text is math in the output: a line of
    # plain text holding √, ∛, ∜, ∑, ∏, ∫"
    MATH_ROOTS = "".join(ucd.lookup(f"{degree} ROOT") for degree in ("SQUARE", "CUBE", "FOURTH"))
    ARRAY_ENVIRONMENTS = ("array", "tabular", "subarray")
    SPACING_COMMANDS = ("quad", "qquad", "enspace", "thinspace", "negthinspace", "medspace", "thickspace")
    SPACING_SYMBOLS = ",;:! "
    KERN_UNITS = ("em", "ex", "pt", "mu", "px", "cm", "mm", "in", "bp", "pc", "dd", "cc", "sp")
    ROOT_DEGREE = {MATH_ROOTS[0]: "", MATH_ROOTS[1]: "[3]", MATH_ROOTS[2]: "[4]"}
    # docs/scoring/present-latex.md#how-it-reads: "Unicode math in plain text is math in the output: a line of
    # plain text holding √, ∛, ∜, ∑, ∏, ∫"
    UNI_MATH_OPS = "\u2211\u220f\u222b"
    MATH_LARGE_OPERATORS = "".join(
        c for c in ucd.math_class_members("L") if "ROOT" not in ucd.name(c, "")
    )
    BIG_TO_BINARY_NAMED_BY_LAW = {
        "\u2a04": "\u228e",
        "\u2a06": "\u2294",
        "\u2211": "\u03a3",
        "\u220f": "\u03a0",
    }
    return (
        UNICODE_SPACES,
        ARROW_RIGHT,
        ARROW_LEFT,
        ARROW_UP,
        ARROW_DOWN,
        GOLD_MATH_GLYPHS,
        MATH_ROOTS,
        ARRAY_ENVIRONMENTS,
        SPACING_COMMANDS,
        SPACING_SYMBOLS,
        KERN_UNITS,
        ROOT_DEGREE,
        UNI_MATH_OPS,
        MATH_LARGE_OPERATORS,
        BIG_TO_BINARY_NAMED_BY_LAW,
    )


def _build_katex_operator_sets():
    KATEX_OPERATOR_NAMES = frozenset(
        (
            "Pr",
            "arccos",
            "arcctg",
            "arcsin",
            "arctan",
            "arctg",
            "arg",
            "argmax",
            "argmin",
            "ch",
            "cos",
            "cosec",
            "cosh",
            "cot",
            "cotg",
            "coth",
            "csc",
            "ctg",
            "cth",
            "deg",
            "det",
            "dim",
            "exp",
            "gcd",
            "hom",
            "inf",
            "injlim",
            "ker",
            "lg",
            "lim",
            "liminf",
            "limsup",
            "ln",
            "log",
            "max",
            "min",
            "projlim",
            "sec",
            "sh",
            "sin",
            "sinh",
            "sup",
            "tan",
            "tanh",
            "tg",
            "th",
        )
    )
    return (KATEX_OPERATOR_NAMES,)


def _build_math_class_sets():
    BIG_TO_BINARY = {
        c: twin for c in MATH_LARGE_OPERATORS if (twin := _binary_form_by_name(c)) is not None
    } | BIG_TO_BINARY_NAMED_BY_LAW
    LIMIT_RELATION_SIGNS = "=<>\u2260\u2208\u2209\u2264\u2265"
    return (
        BIG_TO_BINARY,
        LIMIT_RELATION_SIGNS,
    )


def _build_overlay_and_compound_sets():
    # docs/scoring/reader.md#who-reads-how: "strike overlay `U+0335`/`U+0336`"
    STRIKE_OVERLAYS = "".join(
        ucd.lookup(f"COMBINING {width} STROKE OVERLAY") for width in ("SHORT", "LONG")
    )
    UNDERLINE_OVERLAY = ucd.lookup("COMBINING LOW LINE") + ucd.lookup(
        "COMBINING DOUBLE LOW LINE"
    )
    OVERLINE_BARS = ucd.lookup("OVERLINE") + ucd.lookup("MODIFIER LETTER MACRON")
    LINE_BARS = OVERLINE_BARS + "_" + UNDERLINE_OVERLAY
    FORMAT_OVERLAYS = UNDERLINE_OVERLAY + STRIKE_OVERLAYS
    STRUCK_OVERLAY_PATTERN = (
        f"((?:[^{FORMAT_OVERLAYS}][{UNDERLINE_OVERLAY}]*[{STRIKE_OVERLAYS}][{FORMAT_OVERLAYS}]*)+)"
    )
    COMPOUND_SEPARATORS = (" ", "-")
    MATH_SIGNS: frozenset[str] = frozenset(SIGNS) | frozenset(SCRIPT_SIGN_MAP)
    BRACKET_CHECKED_CHARS, BRACKET_CHECKED_WORD, BRACKET_UNCHECKED_WORD = "xXvV*", "checked", "unchecked"
    CODE_BEFORE_OPS = COMPARISON_SIGNS + PLUS_SIGNS + "*%&|^~"
    LEADER_UNDERSCORE, LEADER_EQUALS_CHAR, LEADER_STAR_CHAR = "_", "=", "*"
    TEX_QUOTE = "''"
    THREE_DOTS = "..."
    VISIBLE_FORMAT: frozenset[str] = frozenset(
        regex.findall(r"\p{Prepended_Concatenation_Mark}", _ALL_CODE_POINTS)
    )
    LIST_SEPS: frozenset[str] = frozenset(MINUS_SIGNS[:2] + LIST_SEPARATORS)
    DEFAULT_IGNORABLE_LO: frozenset[str] = frozenset(
        regex.findall(r"(?V1)[\p{Default_Ignorable_Code_Point}&&\p{Lo}]", _ALL_CODE_POINTS)
    )
    return (
        STRIKE_OVERLAYS,
        UNDERLINE_OVERLAY,
        OVERLINE_BARS,
        LINE_BARS,
        FORMAT_OVERLAYS,
        STRUCK_OVERLAY_PATTERN,
        COMPOUND_SEPARATORS,
        MATH_SIGNS,
        BRACKET_CHECKED_CHARS,
        BRACKET_CHECKED_WORD,
        BRACKET_UNCHECKED_WORD,
        CODE_BEFORE_OPS,
        LEADER_UNDERSCORE,
        LEADER_EQUALS_CHAR,
        LEADER_STAR_CHAR,
        TEX_QUOTE,
        THREE_DOTS,
        VISIBLE_FORMAT,
        LIST_SEPS,
        DEFAULT_IGNORABLE_LO,
    )


def _build_noncharacter_and_invisible_re():
    NONCHARACTERS: frozenset[str] = frozenset(regex.findall(r"\p{Noncharacter_Code_Point}", _ALL_CODE_POINTS))
    NONCHARACTER_DROP: dict[int, None] = dict.fromkeys(map(ord, NONCHARACTERS))
    READER_MARKS: frozenset[str] = frozenset("\ufde0")
    WAVING_BLACK_FLAG = ucd.lookup("WAVING BLACK FLAG")
    EMOJI_TAG_SEQUENCE: str = "\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f"  # regex source
    _BMP_PRIVATE_USE: str = _class_body(regex.findall(r"\p{Co}", _ALL_CODE_POINTS[:0x10000]))
    SUPPLEMENTARY_PRIVATE_USE: str = _class_body(
        regex.findall(r"\p{Co}", _ALL_CODE_POINTS[0x10000:])
    )  # regex class body
    _TATWEEL = ucd.lookup("ARABIC TATWEEL")
    _DEFAULT_IGNORABLE = _class_body(
        c
        for c in regex.findall(r"\p{Default_Ignorable_Code_Point}", _ALL_CODE_POINTS)
        if ucd.category(c) not in ("Cf", "Lo") and c not in MONGOLIAN_FVS and c not in "\ufe0e\ufe0f"
    )
    DRAWS_NOTHING: re.Pattern[str] = re.compile(
        EMOJI_TAG_SEQUENCE
        + "|["
        + _BMP_PRIVATE_USE
        + SUPPLEMENTARY_PRIVATE_USE
        + "".join(map(re.escape, NONCHARACTERS - READER_MARKS))
        + FORMAT_OVERLAYS
        + _TATWEEL
        + "\ufe0e\ufe0f"
        + _DEFAULT_IGNORABLE
        + "".join(
            re.escape(c)
            for c in map(chr, range(sys.maxunicode + 1))
            if is_category(c, "Cf") and c not in VISIBLE_FORMAT and c not in ZERO_WIDTH_JOINERS
        )
        + "]"
    )
    SARA_AM_SPLIT: dict[str, str] = {
        "".join(chr(int(h, 16)) for h in d[1:]): c
        for c in map(chr, range(0x0E00, 0x0F00))
        if (d := ucd.decomposition(c).split())[:1] == ["<compat>"]
        and len(d) == 3
        and ucd.category(chr(int(d[1], 16))) == "Mn"
        and ucd.category(chr(int(d[2], 16))) == "Lo"
    }
    SARA_AM_WHOLE: frozenset[str] = frozenset(SARA_AM_SPLIT.values())
    ENCLOSED_LETTERS = "".join(
        c for c in map(chr, range(0x2400, 0x2500)) if ucd.name(c, "").startswith("CIRCLED LATIN")
    )
    # docs/scoring/present-latex.md#rules: "The astronomical body signs match as printed"
    SUN_SIGNS = "\u2299\u2609"
    EARTH_SIGNS = "\u2295\u2641\U0001f728"
    return (
        NONCHARACTERS,
        NONCHARACTER_DROP,
        READER_MARKS,
        WAVING_BLACK_FLAG,
        EMOJI_TAG_SEQUENCE,
        _BMP_PRIVATE_USE,
        SUPPLEMENTARY_PRIVATE_USE,
        _TATWEEL,
        _DEFAULT_IGNORABLE,
        DRAWS_NOTHING,
        SARA_AM_SPLIT,
        SARA_AM_WHOLE,
        ENCLOSED_LETTERS,
        SUN_SIGNS,
        EARTH_SIGNS,
    )


def _build_enclosed_and_math_font_sets():
    LEAD_DOTS = frozenset(DECIMAL_POINTS)
    DECIMAL_AND_DIGIT_MARKS = frozenset(DECIMAL_POINTS + DIGIT_MARKS)
    SUP_GLYPH_CHARS = frozenset(SUP_MINUS + SUPERSCRIPT_DIGITS)
    MATH_FONTS = {
        "double-struck": ("DOUBLE-STRUCK", "MATHEMATICAL DOUBLE-STRUCK"),
        "bold": ("MATHEMATICAL BOLD",),
        # (a maths letter's italic is its default shape, so bold-italic draws the bold symbol:
        # `\\boldsymbol{v}` is `\\mathbf{v}`)
        "bold-italic": ("MATHEMATICAL BOLD",),
        "script": ("SCRIPT", "MATHEMATICAL SCRIPT"),
        "bold-script": ("MATHEMATICAL BOLD SCRIPT",),
        "fraktur": ("BLACK-LETTER", "MATHEMATICAL FRAKTUR"),
        "bold-fraktur": ("MATHEMATICAL BOLD FRAKTUR",),
        "sans-serif": ("MATHEMATICAL SANS-SERIF",),
        "bold-sans-serif": ("MATHEMATICAL SANS-SERIF BOLD",),
        "sans-serif-italic": ("MATHEMATICAL SANS-SERIF ITALIC",),
        "monospace": ("MATHEMATICAL MONOSPACE",),
    }
    SUM_PRODUCT = "\u2211\u220f"
    MATH_NO_SPACE_OPS = frozenset("∑∏∫∬∭∮∂∇√∞∅!′″‴°")
    MATH_UNARY_SIGNS = frozenset("+-−±∓")
    MATH_ARITHMETIC = frozenset("+-−±∓×·⋅*∗/∕÷")
    MATH_POSTFIX = frozenset("!%\u2030")
    MATH_CONTINUES = MATH_ARITHMETIC | MATH_POSTFIX
    WIDTH_FOLD: dict[int, str] = {
        c: k
        for c in [
            0xFE6A,  # the small percent sign
            *range(0xFF01, 0xFF5F),
            *range(0xFFE0, 0xFFEF),
            *range(0x1D400, 0x1D800),
            *range(0x1FBF0, 0x1FBFA),
        ]
        if len(k := ucd.normalize("NFKC", chr(c))) == 1
        and k != chr(c)
        and chr(c) not in CJK_CLAUSE_PUNCT
        and not own_math_cell(chr(c))
        and chr(c) not in SARA_AM_WHOLE
    }
    return (
        LEAD_DOTS,
        DECIMAL_AND_DIGIT_MARKS,
        SUP_GLYPH_CHARS,
        MATH_FONTS,
        SUM_PRODUCT,
        MATH_NO_SPACE_OPS,
        MATH_UNARY_SIGNS,
        MATH_ARITHMETIC,
        MATH_POSTFIX,
        MATH_CONTINUES,
        WIDTH_FOLD,
    )


def _build_nfkc_and_script_sets():
    NFKC_KEEP_RE: re.Pattern[str] = re.compile(
        "["
        + re.escape(
            "".join(
                sorted(
                    {c for c in _COMPAT_CANDIDATES if own_math_cell(c) or is_enclosed_form(c)}
                    | {
                        chr(cp)
                        for cp in (*range(0x2460, 0x2500), *range(0x2776, 0x2794))
                        if is_enclosed_form(chr(cp))
                    }
                    | SPACE_MARK_NFKC
                    | SARA_AM_WHOLE
                )
            )
        )
        + "]"
    )
    JOINER_JOINS_NEXT_RE = regex.compile(
        r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Left_Joining}\p{Joining_Type=Join_Causing}]"
    )
    JOINER_JOINS_PREV_RE = regex.compile(
        r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Right_Joining}\p{Joining_Type=Join_Causing}]"
    )
    JOINER_TRANSPARENT_RE = regex.compile(r"\p{Joining_Type=Transparent}")
    JOINER_VIRAMA_RE = regex.compile(r"\p{Indic_Syllabic_Category=Virama}")
    JOINER_CONSONANT_RE = regex.compile(
        r"[\p{Indic_Syllabic_Category=Consonant}\p{Indic_Syllabic_Category=Consonant_Dead}"
        r"\p{Indic_Syllabic_Category=Consonant_With_Stacker}]"
    )
    CHARACTER_SCRIPT = regex.compile(
        r"[\p{Ideographic}\p{Word_Break=Katakana}\p{Script=Hiragana}\p{Script=Han}]"
    )
    PHRASE_SCRIPT = regex.compile(r"[\p{Line_Break=Complex_Context}\p{Script=Tibetan}]")
    CODE_LOOKALIKES: dict[str, str] = {
        "\u0391": "A",
        "\u0410": "A",  # Greek Α, Cyrillic А
        "\u0392": "B",
        "\u0412": "B",  # Greek Β, Cyrillic В
        "\u0421": "C",  # Cyrillic С
        "\u0395": "E",
        "\u0415": "E",  # Greek Ε, Cyrillic Е
        "\u0397": "H",
        "\u041d": "H",  # Greek Η, Cyrillic Н
        "\u039a": "K",
        "\u041a": "K",  # Greek Κ, Cyrillic К
        "\u039c": "M",
        "\u041c": "M",  # Greek Μ, Cyrillic М
        "\u039f": "O",
        "\u041e": "O",  # Greek Ο, Cyrillic О
        "\u03a1": "P",
        "\u0420": "P",  # Greek Ρ, Cyrillic Р
        "\u03a4": "T",
        "\u0422": "T",  # Greek Τ, Cyrillic Т
        "\u03a7": "X",
        "\u0425": "X",
        "\u0430": "a",
        "\u0435": "e",
        "\u03bf": "o",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0443": "y",
        "\u0445": "x",
    }
    return (
        NFKC_KEEP_RE,
        JOINER_JOINS_NEXT_RE,
        JOINER_JOINS_PREV_RE,
        JOINER_TRANSPARENT_RE,
        JOINER_VIRAMA_RE,
        JOINER_CONSONANT_RE,
        CHARACTER_SCRIPT,
        PHRASE_SCRIPT,
        CODE_LOOKALIKES,
    )


def _build_lookalike_and_punct_maps():
    EXPONENT_MARKERS = "eE"
    BREAK = "\u2029"
    LINE_END = re.compile(f"[\n{BREAK}]")
    CJK_PUNCT_MAP: dict[str, str] = {
        "\uff0c": ",",
        "\uff0e": ".",
        "\uff1a": ":",
        "\uff1b": ";",
        "\uff01": "!",
        "\uff1f": "?",
        "\uff08": "(",
        "\uff09": ")",
        "\uff05": "%",
        "\uff1d": "=",
    }
    SCRIPT_PUNCT: dict[str, str] = {
        "\u060c": ",",
        "\u061b": ";",
        "\u061f": "?",
        "\u06d4": ".",
        "\u0964": ".",
        "\u0965": ".",
        "\u0589": ".",
        "\u055e": "?",
        "\u1362": ".",
        "\u1363": ",",
        "\u3002": ".",
        "\u3001": ",",
    }
    return (
        EXPONENT_MARKERS,
        BREAK,
        LINE_END,
        CJK_PUNCT_MAP,
        SCRIPT_PUNCT,
    )


def _build_chillu_and_joining_maps():
    CHILLU_MAP: dict[str, str] = {
        "\u0d23": "\u0d7a",
        "\u0d28": "\u0d7b",
        "\u0d30": "\u0d7c",
        "\u0d32": "\u0d7d",
        "\u0d33": "\u0d7e",
        "\u0d15": "\u0d7f",
        "\u0d2e": "\u0d54",
        "\u0d2f": "\u0d55",
        "\u0d34": "\u0d56",
    }
    CHILLU_VIRAMA_ZWJ = "\u0d4d\u200d"
    ZWNJ, ZWJ = ZERO_WIDTH_JOINERS
    ARABIC_YEH_FARSI, ARABIC_KAF_FARSI, ARABIC_YEH = "ی", "ک", "ي"
    ARABIC_KAF = "\u0643"
    ARABIC_ALEF_MAKSURA = "\u0649"
    YEH_KAF = frozenset(ARABIC_YEH_FARSI + ARABIC_KAF_FARSI)
    return (
        CHILLU_MAP,
        CHILLU_VIRAMA_ZWJ,
        ZWNJ,
        ZWJ,
        ARABIC_YEH_FARSI,
        ARABIC_KAF_FARSI,
        ARABIC_YEH,
        ARABIC_KAF,
        ARABIC_ALEF_MAKSURA,
        YEH_KAF,
    )


def _build_alias_and_fold_maps():
    WINGDINGS_MAP: dict[str, str] = {
        "\uf0fe": "\u2611",
        "\uf0fd": CHECKED_KEY,
        "\uf0fc": TICK_KEY,
        "\uf0fb": CROSS_KEY,
        "\uf078": CHECKED_KEY,
        "\uf06f": UNCHECKED_KEY,
        "\uf0a8": UNCHECKED_KEY,
        "\uf071": UNCHECKED_KEY,
        "\uf072": UNCHECKED_KEY,
    }
    SPACING_ACCENT_COMBINING: dict[str, str] = {
        "\u00a8": "\u0308",
        "\u02dc": "\u0303",
        "\u02c6": "\u0302",
        "\u02da": "\u030a",
        "\u00b8": "\u0327",
        "\u02d8": "\u0306",
        "\u02c7": "\u030c",
        "\u02d9": "\u0307",
        "\u02dd": "\u030b",
    }
    ARROW_RIGHT_KEY, ARROW_LEFT_KEY, ARROW_UP_KEY, ARROW_DOWN_KEY = "\u2192", "\u2190", "\u2191", "\u2193"
    HANGUL_ARAEA = "\u318d"
    PSILI, KORONIS = "\u1fbf", "\u1fbd"
    LATIN_LIGATURES_LO, LATIN_LIGATURES_HI = "\ufb00", "\ufb06"
    PRE_NFKC_MAP: dict[str, str] = {"\u2217": "*"}
    POST_NFKC_MAP: dict[str, str] = {
        "\u015f": "\u0219",
        "\u0163": "\u021b",
        "\u015e": "\u0218",
        "\u0162": "\u021a",
    }
    SYMBOL_ALIASES_MAP: dict[str, str] = {
        "\u223c": "~",
        "\u2662": "\u25ca",
        "\u2266": "\u2264",
        "\u2267": "\u2265",
        "\u2a7d": "\u2264",
        "\u2a7e": "\u2265",
        "\u2ac5": "\u2286",
        "\u2ac6": "\u2287",
        "\u2acb": "\u228a",
        "\u2acc": "\u228b",
        "\u22b2": "\u25c3",
        "\u22b3": "\u25b9",
        "\u27fa": "\u21d4",
        "\u27fc": "\u21a6",
        "\u27f9": "\u21d2",
        "\u27f8": "\u21d0",
        "\u27f6": "\u2192",
        "\u27f5": "\u2190",
        "\u27f7": "\u2194",
        "\u2305": "\u22bc",
        "\u25b4": "\u25b2",
    }
    return (
        WINGDINGS_MAP,
        SPACING_ACCENT_COMBINING,
        ARROW_RIGHT_KEY,
        ARROW_LEFT_KEY,
        ARROW_UP_KEY,
        ARROW_DOWN_KEY,
        HANGUL_ARAEA,
        PSILI,
        KORONIS,
        LATIN_LIGATURES_LO,
        LATIN_LIGATURES_HI,
        PRE_NFKC_MAP,
        POST_NFKC_MAP,
        SYMBOL_ALIASES_MAP,
    )


def _build_math_katex_tables():
    FRACTION_SLASH_CHAR, MATHML_BARS = "\u2044", "\u00af" + OVERLINE_BARS + "\u0305" + COMBINING_MACRON
    MATH_LETTERLIKE_MAP: dict[str, str] = {
        c: ucd.normalize("NFKC", c) for c in "\u2102\u210d\u2115\u2119\u211a\u211d\u2124"
    }
    MATH_OVER_ACCENTS_MAP: dict[str, str] = {
        "\u02c9": COMBINING_MACRON,
        "\u203e": COMBINING_MACRON,
        "\u00af": COMBINING_MACRON,
        COMBINING_MACRON: COMBINING_MACRON,
        "^": "\u0302",
        "\u02c6": "\u0302",
        "\u0302": "\u0302",
        "~": "\u0303",
        "\u02dc": "\u0303",
        "\u0303": "\u0303",
        "\u02d9": "\u0307",
        "\u0307": "\u0307",
        "\u00a8": "\u0308",
        "\u0308": "\u0308",
        "...": "\u20db",
        "....": "\u20dc",
        SINGLE_QUOTES[5]: "\u0301",
        "\u0301": "\u0301",
        "`": "\u0300",
        "\u0300": "\u0300",
        "\u02c7": "\u030c",
        "\u030c": "\u030c",
        "\u02d8": "\u0306",
        "\u0306": "\u0306",
        ARROW_RIGHT_KEY: "\u20d7",
        "\u20d7": "\u20d7",
        "\u02ca": "\u0301",
        "\u02cb": "\u0300",
        "\u02da": "\u030a",
        "\u02dd": "\u030b",
        "\u00b8": "\u0327",
    }
    MATH_ANGLE_FENCES: dict[str, str] = {"<": "\u27e8", ">": "\u27e9"}
    MATH_COMMON_ALIASES: dict[str, str] = {
        "\u2005": "",
        "\u200a": "",
        "\u3008": "\u27e8",
        "\u3009": "\u27e9",
        "\u2329": "\u27e8",
        "\u232a": "\u27e9",
    }
    return (
        FRACTION_SLASH_CHAR,
        MATHML_BARS,
        MATH_LETTERLIKE_MAP,
        MATH_OVER_ACCENTS_MAP,
        MATH_ANGLE_FENCES,
        MATH_COMMON_ALIASES,
    )


def _build_quantity_and_script_re():
    ANGSTROM_SIGN, DEGREE_SIGN, RING_OPERATOR = "Å", "°", "∘"
    ASTERISK_OPERATOR, MULTIPLICATION_SIGN = "\u2217", "\u00d7"
    MATH_RING_OVER_MAP: dict[str, str] = {RING_OPERATOR: "\u02da", DEGREE_SIGN: "\u02da"}
    TRANSPOSE_SIGNS = ("\u22a4", "\u22ba")
    FULLWIDTH_DIGIT_LO, FULLWIDTH_DIGIT_HI = "\uff10", "\uff19"
    SQUARED_UNITS_MAP: dict[str, str] = {
        "\u33a1": "m\u00b2",
        "\u33a5": "m\u00b3",
        "\u33a0": "cm\u00b2",
        "\u33a2": "km\u00b2",
        "\u339f": "mm\u00b2",
        "\u33a6": "km\u00b3",
        "\u33a4": "cm\u00b3",
        "\u33a3": "mm\u00b3",
    }
    OPEN_BOX_SPACE, DOTLESS_I, MODIFIER_CIRCUMFLEX = "␣", "ı", "ˆ"
    COMBINING_CIRCUMFLEX, GREEK_SIGMA, GREEK_BETA_SYMBOL = "̂", "σ", "ϐ"
    LATIN_CAPITAL_I_WITH_DOT, LATIN_I_WITH_DOT_ABOVE, SERVICE_TRADEMARK_MARKS = "İ", "i̇", "℠™"
    HEBREW_FINAL_LETTERS, ZAWGYI_RE = (
        "\u05da\u05dd\u05df\u05e3\u05e5",
        re.compile("(?<![\u1000-\u1021\u103b-\u103e])\u1031[\u1000-\u1021]|[\u1060-\u1097]"),
    )
    ARABIC_TEH_MARBUTA = "\u0629"
    HANGUL_FILLER_RE = regex.compile(
        rf"(?<!\p{{Script=Hangul}})[{re.escape(''.join(sorted(DEFAULT_IGNORABLE_LO)))}]+(?!\p{{Script=Hangul}})"
    )
    ENCLOSED_FORMS_RE, PICTOGRAPH_RE = (
        re.compile(r"[\u2474-\u249b]"),
        regex.compile(r"[\p{Extended_Pictographic}\p{Emoji_Modifier}\ufe0f]"),
    )
    FORBIDDEN_CLAIM_CHARS_RE, LATIN_LETTER_RE = (
        regex.compile(r"(?V1)[\p{Cc}\p{Bidi_Control}\p{Co}\ufffd&&[^\t\n]]"),
        regex.compile(r"\p{Script=Latin}"),
    )
    return (
        ANGSTROM_SIGN,
        DEGREE_SIGN,
        RING_OPERATOR,
        ASTERISK_OPERATOR,
        MULTIPLICATION_SIGN,
        MATH_RING_OVER_MAP,
        TRANSPOSE_SIGNS,
        FULLWIDTH_DIGIT_LO,
        FULLWIDTH_DIGIT_HI,
        SQUARED_UNITS_MAP,
        OPEN_BOX_SPACE,
        DOTLESS_I,
        MODIFIER_CIRCUMFLEX,
        COMBINING_CIRCUMFLEX,
        GREEK_SIGMA,
        GREEK_BETA_SYMBOL,
        LATIN_CAPITAL_I_WITH_DOT,
        LATIN_I_WITH_DOT_ABOVE,
        SERVICE_TRADEMARK_MARKS,
        HEBREW_FINAL_LETTERS,
        ZAWGYI_RE,
        ARABIC_TEH_MARBUTA,
        HANGUL_FILLER_RE,
        ENCLOSED_FORMS_RE,
        PICTOGRAPH_RE,
        FORBIDDEN_CLAIM_CHARS_RE,
        LATIN_LETTER_RE,
    )


def _build_label_and_leader_re():
    LABELS = (
        "text",
        "heading",
        "page_furniture",
        "list",
        "caption",
        "footnote",
        "equation",
        "code",
        "table",
        "form",
        "figure",
    )
    LABEL_SET = frozenset(LABELS)
    SARA_AM_RE = re.compile("|".join(map(re.escape, SARA_AM_SPLIT)))
    LEGACY_CHILLU_RE = re.compile("([" + "".join(CHILLU_MAP) + "])" + CHILLU_VIRAMA_ZWJ)
    BRACKET_CHECKED_RE = re.compile(
        rf"(?<!\[)\[[ \t{BREAK}]*"
        rf"(?:[{BRACKET_CHECKED_CHARS}]|{BRACKET_CHECKED_WORD}|[{TICK_GLYPHS}{CROSS_GLYPHS}{CHECKED_GLYPHS}])"
        rf"[ \t{BREAK}]*\](?!\])",
        re.I,
    )
    BRACKET_UNCHECKED_RE = re.compile(
        rf"(?<!\[)\[[ \t{BREAK}]*[{LEADER_UNDERSCORE}{UNCHECKED_GLYPHS}]?[ \t{BREAK}]*\](?!\])"
        rf"|\[{BRACKET_UNCHECKED_WORD}\]",
        re.I,
    )
    CODE_BEFORE_RE = re.compile(rf"[\w)\]}}]\Z|[{re.escape(CODE_BEFORE_OPS)}][ \t]*\Z")
    _LEADER_DASH = f"[{re.escape(DASH_FAMILY)}]"
    _IN_BLOCK_SPACE = rf"[^\S{BREAK}]"
    _IN_LINE_SPACE = rf"[^\S{BREAK}\n]"
    _LEADER_DOT = f"[{re.escape(LEADER_DOTS + ELLIPSIS)}]"
    _LEADER_ATOM = f"(?:{_LEADER_DOT}|(?<=\\S){_LEADER_DASH}|{_LEADER_DASH}(?!\\d)){_IN_LINE_SPACE}*"
    LEADER_RUN_RE = re.compile(f"(?:{_LEADER_ATOM})+")
    LEADER_UNDERSCORES_RE = re.compile(rf"(?:{LEADER_UNDERSCORE}{_IN_BLOCK_SPACE}*){{3,}}")
    LEADER_EQUALS_RE = re.compile(rf"(?:{LEADER_EQUALS_CHAR}{_IN_BLOCK_SPACE}*){{4,}}")
    STAR_LINE_RE = re.compile(
        rf"^{_IN_BLOCK_SPACE}*(?:{re.escape(LEADER_STAR_CHAR)}{_IN_BLOCK_SPACE}*){{3,}}$"
    )
    DASH_RE = re.compile(f"[{re.escape(DASHES + MINUS_SIGN)}]")
    SQUOTE_RE = re.compile(f"[{re.escape(SINGLE_QUOTES)}]")
    DQUOTE_RE = re.compile(f"[{DOUBLE_QUOTES}]")
    SPACING_ACCENT_RE = re.compile(f"(?<=[^\\W\\d_])([{SPACING_ACCENTS}])")
    return (
        LABELS,
        LABEL_SET,
        SARA_AM_RE,
        LEGACY_CHILLU_RE,
        BRACKET_CHECKED_RE,
        BRACKET_UNCHECKED_RE,
        CODE_BEFORE_RE,
        _LEADER_DASH,
        _IN_BLOCK_SPACE,
        _IN_LINE_SPACE,
        _LEADER_DOT,
        _LEADER_ATOM,
        LEADER_RUN_RE,
        LEADER_UNDERSCORES_RE,
        LEADER_EQUALS_RE,
        STAR_LINE_RE,
        DASH_RE,
        SQUOTE_RE,
        DQUOTE_RE,
        SPACING_ACCENT_RE,
    )


def _build_typography_and_box_re():
    UNICODE_SPACE_RE = re.compile(f"[{re.escape(UNICODE_SPACES)}]")
    ARROW_PATTERNS = (
        (re.compile(f"[{re.escape(ARROW_RIGHT)}]"), ARROW_RIGHT_KEY),
        (re.compile(f"[{re.escape(ARROW_LEFT)}]"), ARROW_LEFT_KEY),
        (re.compile(f"[{re.escape(ARROW_UP)}]"), ARROW_UP_KEY),
        (re.compile(f"[{re.escape(ARROW_DOWN)}]"), ARROW_DOWN_KEY),
    )
    WHITESPACE_RE, CJK_MIDDLE_DOT_RE = re.compile(r"\s+"), re.compile(f"[{CJK_MIDDLE_DOTS}]")
    WORD_RUN_RE = re.compile(r"[^\W\d_]+")
    ANY_BOX_RE = re.compile(
        rf"[{re.escape(''.join(CHECKBOX_KEY))}]|{BRACKET_CHECKED_RE.pattern}|{BRACKET_UNCHECKED_RE.pattern}",
        re.I,
    )
    LINE_BULLET_RE, LINE_BREAK_SPLIT_RE = (
        re.compile(rf"[ \t]*([{BOX_FILLS}])(?=[ \t]*\S)"),
        re.compile(f"([\n{BREAK}])"),
    )
    CIRCLED_BOX_RE, CIRCLED_LABEL_RE = (
        re.compile(rf"[{CHECKED_GLYPHS}{UNCHECKED_GLYPHS}]{ENCLOSING_CIRCLE}"),
        re.compile(rf"([^\s{ENCLOSING_CIRCLE}]+){ENCLOSING_CIRCLE}"),
    )
    AROUND_LABEL_RE, PIECES_RE = (
        re.compile(rf"([{AROUND_CIRCLES}])(?=\S)([^\n{BREAK}]*?\S)\1"),
        re.compile(r"\s+|\S+"),
    )
    JOINED_HYPHEN_RE = regex.compile(rf"(?<=[\p{{L}}\p{{M}}])[{re.escape(HYPHENS)}]\s*(?=[\p{{L}}\p{{M}}])")
    return (
        UNICODE_SPACE_RE,
        ARROW_PATTERNS,
        WHITESPACE_RE,
        CJK_MIDDLE_DOT_RE,
        WORD_RUN_RE,
        ANY_BOX_RE,
        LINE_BULLET_RE,
        LINE_BREAK_SPLIT_RE,
        CIRCLED_BOX_RE,
        CIRCLED_LABEL_RE,
        AROUND_LABEL_RE,
        PIECES_RE,
        JOINED_HYPHEN_RE,
    )


# fmt: off
def _init_tables_0() -> None:
    g = globals()
    names = (
        '_ALL_CODE_POINTS', '_SUPER_FORMS', '_SUB_FORMS', 'SCRIPT_GLYPH_FORMS', 'SPACE_MARK_NFKC',
        'VULGAR_FRACTIONS', '_COMPAT_CANDIDATES', 'CURRENCY_IDEOGRAPHS',
    )
    for k, v in zip(names, _build_unicode_decomps(), strict=True):
        g[k] = v
    names = (
        'MINUS_SIGNS', 'PLUS_SIGNS', 'PLUS_MINUS_SIGNS', 'ARITHMETIC_SIGNS', 'RAISED_EXPONENT_SIGNS',
        'SIGNS', '_SUPER_BLOCK', '_SUB_BLOCK', 'MINUS_SIGN', 'SIGN_SCRIPT_FORMS', 'SUP_MINUS',
        'SCRIPT_SIGN_MAP', 'SUPERSCRIPT_SIGNS', 'TEX_SCRIPT_MARKERS', 'WRAPPED_TAGS',
        'ABBREVIATION_STOP', 'ASCII_DIGITS', 'SUPERSCRIPT_DIGITS', 'TO_RAISED_DIGITS',
        'FROM_RAISED_DIGITS', 'SUBSCRIPT_DIGITS', 'SUPERSCRIPT_OTHERS', 'SUBSCRIPT_OTHERS',
        'RAISED_GLYPHS', 'LOWERED_GLYPHS',
    )
    for k, v in zip(names, _build_sign_and_script_sets(), strict=True):
        g[k] = v
    names = (
        'DASHES', 'DASH_FAMILY', 'HYPHENS', 'WRAP_HYPHENS', 'WORD_INNER_MARKS', 'DIGIT_RUN_SEPARATORS',
        'ITEM_NUMBER_STOPS', 'STOP_NEEDS_NO_BLANK', 'LIST_SEPARATORS', 'EDGE_SIGNS', 'CODE_SEPARATORS',
        'CODE_PUNCT', 'RANGE_DASHES', 'ELLIPSIS', 'LEADER_DOTS', 'PLAIN_DOTS',
    )
    for k, v in zip(names, _build_dash_and_leader_sets(), strict=True):
        g[k] = v
    names = (
        'DECIMAL_POINTS', 'DIGIT_MARKS', 'SLASHES', 'CJK_MAGNITUDES', 'GROUP_MARKS',
        'APOSTROPHE_GROUP_MARKS', 'UNIT_DOTS', 'LOOKALIKE_MARKS', 'UNIT_PRODUCT_SIGNS',
        'IDEOGRAPHIC_COMMAS', 'CJK_CLAUSE_PUNCT', 'CJK_SEPARATORS', 'TYPO_DASHES', 'CJK_MIDDLE_DOTS',
        'VOWEL_MARKS', 'ASCII_CLOSERS', 'TIMES_LETTERS', 'SPACING_ACCENTS',
    )
    for k, v in zip(names, _build_decimal_and_cjk_sets(), strict=True):
        g[k] = v
    names = (
        'THIN_SPACES', 'GROUP_SPACES', 'NON_ASCII_GROUP_SPACES', 'PLAIN_SPACES', 'SINGLE_QUOTES',
        'DOUBLE_QUOTES', 'QUOTES', 'MATH_LEADER_GLYPHS', 'MATH_DELIMITER_FOLD', 'CLOSING_QUOTES',
        'PRODUCT_DOTS', 'MATH_PRIMES', 'MATH_TRANSPOSE_FOLD', 'ASCII_OPENERS', 'OPEN_BRACKETS',
        'SIGN_BEFORE', 'SIGN_BEFORE_OPENERS', 'BOX_OPENER', 'MARK_BRACKET_OPENERS',
    )
    for k, v in zip(names, _build_space_and_quote_sets(), strict=True):
        g[k] = v
    names = (
        'BULLETS', 'MARKDOWN_LIST_MARKERS', 'LIST_STYLE_ENUMERATORS', 'LIST_STYLE_SYMBOLS',
        'LIST_STYLE_NONE', 'LIST_TYPE_ATTRS', 'LATEX_TABLE_ENVS', 'BULLET_PAREN', 'TYPED_BULLET_SIGNS',
        'SYMBOL_BULLETS', 'FOOTNOTE_MARKS', 'DAGGERS', 'NOT_FOOTNOTE_MARKS',
    )
    for k, v in zip(names, _build_list_and_footnote_sets(), strict=True):
        g[k] = v
    names = (
        'CURRENCY_SIGNS', 'PERCENT_SIGNS', 'PER_MILLE', 'PER_MILLE_SIGN', 'PER_TEN_THOUSAND',
        'OPERATOR_SIGNS', 'COMPARISON_SIGNS', 'EXPONENT_OPERATORS', 'EXPONENT_OPERATOR_SET',
        'BREAK_OPERATOR_SET', 'MATH_MARK_CHARS', 'PLAIN_MATH_OPS', 'FORMULA_CORE_OPERATORS',
        'MULTIPLY_DIVIDE', 'GOLD_MATH_OPERATORS', 'DOUBLE_DELIMITERS', 'OPERATOR_BOXES',
    )
    for k, v in zip(names, _build_currency_and_operator_sets(), strict=True):
        g[k] = v
    names = (
        'CHECKED_GLYPHS', 'TICK_GLYPHS', 'CROSS_GLYPHS', 'CHECKED_BOXES_AND_MARKS', 'UNCHECKED_GLYPHS',
        'BOX_FILLS', 'CHECKED_KEY', 'UNCHECKED_KEY', 'TICK_KEY', 'CROSS_KEY', 'CHECKBOX_KEY',
        'CHECKBOX_STATES', 'ENCLOSING_CIRCLE', 'AROUND_CIRCLES', 'ZERO_WIDTH_JOINERS', 'MONGOLIAN_FVS',
        'PLANCK_H', 'MATH_FONT_FLAG', 'SPLITTING_INVISIBLES', 'OBJECT_REPLACEMENT_CHAR',
        'INVISIBLES_LINT', 'MATH_INVISIBLES',
        'MATH_NEGATIVE_SPACE_MARK', 'MATH_SPACE_EM',
    )
    for k, v in zip(names, _build_checkbox_and_invisible_sets(), strict=True):
        g[k] = v


def _init_tables_1() -> None:
    g = globals()
    names = (
        'WIDE_SPACE_EM', 'MATH_SPACE_NARROW', 'MATH_SPACE_WIDE', 'MATH_SPACE_QUAD',
        'DOUBLE_STRUCK_DIGITS', 'COMBINING_MACRON', 'TEXT_MODE_COMMANDS', 'TEXT_MODE_ROMAN',
        'MATH_CELL_SEAM', 'QUAD_EM', 'MATH_SPACE_WRITTEN', 'PRIME_GLYPHS',
    )
    for k, v in zip(names, _build_math_spacing_sets(), strict=True):
        g[k] = v
    names = (
        'UNICODE_SPACES', 'ARROW_RIGHT', 'ARROW_LEFT', 'ARROW_UP', 'ARROW_DOWN', 'GOLD_MATH_GLYPHS',
        'MATH_ROOTS', 'ARRAY_ENVIRONMENTS', 'SPACING_COMMANDS', 'SPACING_SYMBOLS',
        'KERN_UNITS', 'ROOT_DEGREE', 'UNI_MATH_OPS', 'MATH_LARGE_OPERATORS',
        'BIG_TO_BINARY_NAMED_BY_LAW',
    )
    for k, v in zip(names, _build_math_root_and_array_sets(), strict=True):
        g[k] = v
    names = (
        'KATEX_OPERATOR_NAMES',
    )
    for k, v in zip(names, _build_katex_operator_sets(), strict=True):
        g[k] = v
    names = (
        'BIG_TO_BINARY', 'LIMIT_RELATION_SIGNS',
    )
    for k, v in zip(names, _build_math_class_sets(), strict=True):
        g[k] = v
    names = (
        'STRIKE_OVERLAYS', 'UNDERLINE_OVERLAY', 'OVERLINE_BARS', 'LINE_BARS', 'FORMAT_OVERLAYS',
        'STRUCK_OVERLAY_PATTERN', 'COMPOUND_SEPARATORS', 'MATH_SIGNS', 'BRACKET_CHECKED_CHARS',
        'BRACKET_CHECKED_WORD', 'BRACKET_UNCHECKED_WORD', 'CODE_BEFORE_OPS', 'LEADER_UNDERSCORE',
        'LEADER_EQUALS_CHAR', 'LEADER_STAR_CHAR', 'TEX_QUOTE', 'THREE_DOTS', 'VISIBLE_FORMAT',
        'LIST_SEPS', 'DEFAULT_IGNORABLE_LO',
    )
    for k, v in zip(names, _build_overlay_and_compound_sets(), strict=True):
        g[k] = v
    names = (
        'NONCHARACTERS', 'NONCHARACTER_DROP', 'READER_MARKS', 'WAVING_BLACK_FLAG', 'EMOJI_TAG_SEQUENCE',
        '_BMP_PRIVATE_USE', 'SUPPLEMENTARY_PRIVATE_USE', '_TATWEEL', '_DEFAULT_IGNORABLE',
        'DRAWS_NOTHING', 'SARA_AM_SPLIT', 'SARA_AM_WHOLE', 'ENCLOSED_LETTERS', 'SUN_SIGNS',
        'EARTH_SIGNS',
    )
    for k, v in zip(names, _build_noncharacter_and_invisible_re(), strict=True):
        g[k] = v
    names = (
        'LEAD_DOTS', 'DECIMAL_AND_DIGIT_MARKS', 'SUP_GLYPH_CHARS', 'MATH_FONTS', 'SUM_PRODUCT',
        'MATH_NO_SPACE_OPS', 'MATH_UNARY_SIGNS', 'MATH_ARITHMETIC', 'MATH_POSTFIX', 'MATH_CONTINUES',
        'WIDTH_FOLD',
    )
    for k, v in zip(names, _build_enclosed_and_math_font_sets(), strict=True):
        g[k] = v
    names = (
        'NFKC_KEEP_RE', 'JOINER_JOINS_NEXT_RE', 'JOINER_JOINS_PREV_RE', 'JOINER_TRANSPARENT_RE',
        'JOINER_VIRAMA_RE', 'JOINER_CONSONANT_RE', 'CHARACTER_SCRIPT', 'PHRASE_SCRIPT',
        'CODE_LOOKALIKES',
    )
    for k, v in zip(names, _build_nfkc_and_script_sets(), strict=True):
        g[k] = v


def _init_tables_2() -> None:
    g = globals()
    names = (
        'EXPONENT_MARKERS', 'BREAK', 'LINE_END', 'CJK_PUNCT_MAP', 'SCRIPT_PUNCT',
    )
    for k, v in zip(names, _build_lookalike_and_punct_maps(), strict=True):
        g[k] = v
    names = (
        'CHILLU_MAP', 'CHILLU_VIRAMA_ZWJ', 'ZWNJ', 'ZWJ', 'ARABIC_YEH_FARSI', 'ARABIC_KAF_FARSI',
        'ARABIC_YEH', 'ARABIC_KAF', 'ARABIC_ALEF_MAKSURA', 'YEH_KAF',
    )
    for k, v in zip(names, _build_chillu_and_joining_maps(), strict=True):
        g[k] = v
    names = (
        'WINGDINGS_MAP', 'SPACING_ACCENT_COMBINING', 'ARROW_RIGHT_KEY', 'ARROW_LEFT_KEY', 'ARROW_UP_KEY',
        'ARROW_DOWN_KEY', 'HANGUL_ARAEA', 'PSILI', 'KORONIS', 'LATIN_LIGATURES_LO', 'LATIN_LIGATURES_HI',
        'PRE_NFKC_MAP', 'POST_NFKC_MAP', 'SYMBOL_ALIASES_MAP',
    )
    for k, v in zip(names, _build_alias_and_fold_maps(), strict=True):
        g[k] = v
    names = (
        'FRACTION_SLASH_CHAR', 'MATHML_BARS', 'MATH_LETTERLIKE_MAP', 'MATH_OVER_ACCENTS_MAP',
        'MATH_ANGLE_FENCES', 'MATH_COMMON_ALIASES',
    )
    for k, v in zip(names, _build_math_katex_tables(), strict=True):
        g[k] = v
    names = (
        'ANGSTROM_SIGN', 'DEGREE_SIGN', 'RING_OPERATOR', 'ASTERISK_OPERATOR', 'MULTIPLICATION_SIGN',
        'MATH_RING_OVER_MAP', 'TRANSPOSE_SIGNS', 'FULLWIDTH_DIGIT_LO', 'FULLWIDTH_DIGIT_HI',
        'SQUARED_UNITS_MAP', 'OPEN_BOX_SPACE', 'DOTLESS_I', 'MODIFIER_CIRCUMFLEX',
        'COMBINING_CIRCUMFLEX', 'GREEK_SIGMA', 'GREEK_BETA_SYMBOL', 'LATIN_CAPITAL_I_WITH_DOT',
        'LATIN_I_WITH_DOT_ABOVE', 'SERVICE_TRADEMARK_MARKS', 'HEBREW_FINAL_LETTERS', 'ZAWGYI_RE',
        'ARABIC_TEH_MARBUTA', 'HANGUL_FILLER_RE', 'ENCLOSED_FORMS_RE', 'PICTOGRAPH_RE',
        'FORBIDDEN_CLAIM_CHARS_RE', 'LATIN_LETTER_RE',
    )
    for k, v in zip(names, _build_quantity_and_script_re(), strict=True):
        g[k] = v
    names = (
        'LABELS', 'LABEL_SET', 'SARA_AM_RE', 'LEGACY_CHILLU_RE', 'BRACKET_CHECKED_RE',
        'BRACKET_UNCHECKED_RE', 'CODE_BEFORE_RE', '_LEADER_DASH', '_IN_BLOCK_SPACE', '_IN_LINE_SPACE',
        '_LEADER_DOT', '_LEADER_ATOM', 'LEADER_RUN_RE', 'LEADER_UNDERSCORES_RE', 'LEADER_EQUALS_RE',
        'STAR_LINE_RE', 'DASH_RE', 'SQUOTE_RE', 'DQUOTE_RE', 'SPACING_ACCENT_RE',
    )
    for k, v in zip(names, _build_label_and_leader_re(), strict=True):
        g[k] = v
    names = (
        'UNICODE_SPACE_RE', 'ARROW_PATTERNS', 'WHITESPACE_RE', 'CJK_MIDDLE_DOT_RE', 'WORD_RUN_RE',
        'ANY_BOX_RE', 'LINE_BULLET_RE', 'LINE_BREAK_SPLIT_RE', 'CIRCLED_BOX_RE', 'CIRCLED_LABEL_RE',
        'AROUND_LABEL_RE', 'PIECES_RE', 'JOINED_HYPHEN_RE',
    )
    for k, v in zip(names, _build_typography_and_box_re(), strict=True):
        g[k] = v


def _init_tables_3() -> None:
    g = globals()
    names = (
        'READER_COMBINING_CATEGORIES', 'READER_NONSPACING_SPACING_CATEGORIES',
        'READER_FORMAT_COMBINING_CATEGORIES', 'READER_OPENING_PUNCT_CATEGORIES',
        'READER_SUPERSCRIPT_GLYPH_CHARS', 'READER_SCRIPT_TAGS', 'READER_SCAN_FLAGS',
        'READER_CHECKBOX_TYPES', 'READER_CHECK_TAG_NAMES', 'READER_CELL_TAGS', 'READER_LIST_TAGS',
        'READER_HEADING_TAGS', 'READER_HR_BR_TAGS', 'READER_DRAWN_FIGURE_TAGS',
        'READER_LIST_OR_ROW_TAGS', 'READER_DROP_RAW_TAGS', 'READER_UNSEEN_HTML_TAGS',
        'READER_HTML_SELF_CLOSE_VOID', 'READER_TEXT_BLOCK_BREAK_TAGS', 'READER_INLINE_BOUNDARY_TAGS',
        'READER_ALPHA_COUNTER_KINDS', 'READER_ROMAN_COUNTER_KINDS', 'READER_CODE_TAGS',
        'READER_BOLD_WORDS', 'READER_NONBOLD_WORDS', 'READER_SUP_CSS_WORDS', 'READER_DECOMP_SCRIPT_TAGS',
        'READER_CSS_INHERIT_WORDS', 'READER_MARK_TAG_NAMES', 'READER_ITALIC_CSS_WORDS',
        'READER_ITALIC_ONLY_WORDS', 'READER_TEXT_DECORATION_PROPS', 'READER_CSS_RESET_WORDS',
        'READER_MATHML_SCRIPT_WRAP_TAGS',
    )
    for k, v in zip(names, _build_reader_constants(), strict=True):
        g[k] = v
    names = (
        'READER_HEADING_LEVELS', 'READER_TAG_TO_MARK',
    )
    for k, v in zip(names, _build_reader_rules(), strict=True):
        g[k] = v
    names = (
        'STACKED_MARK_SET', 'STRIKE_MARKUP', 'BOLD_MARKUP', 'UNDERLINE_MARKUP', 'ITALIC_MARKUP',
        'BOLD_MATH_MARKUP', 'MATH_VARIANT_MARKUP', 'MATHML_ARITY',
    )
    for k, v in zip(names, _build_math_walk_constants(), strict=True):
        g[k] = v


_ALL_CODE_POINTS = _SUPER_FORMS = _SUB_FORMS = SCRIPT_GLYPH_FORMS = SPACE_MARK_NFKC = None
VULGAR_FRACTIONS = _COMPAT_CANDIDATES = CURRENCY_IDEOGRAPHS = MINUS_SIGNS = PLUS_SIGNS = None
PLUS_MINUS_SIGNS = ARITHMETIC_SIGNS = RAISED_EXPONENT_SIGNS = SIGNS = _SUPER_BLOCK = _SUB_BLOCK = None
MINUS_SIGN = SIGN_SCRIPT_FORMS = SUP_MINUS = SCRIPT_SIGN_MAP = SUPERSCRIPT_SIGNS = None
TEX_SCRIPT_MARKERS = WRAPPED_TAGS = ABBREVIATION_STOP = ASCII_DIGITS = SUPERSCRIPT_DIGITS = None
TO_RAISED_DIGITS = FROM_RAISED_DIGITS = SUBSCRIPT_DIGITS = SUPERSCRIPT_OTHERS = SUBSCRIPT_OTHERS = None
RAISED_GLYPHS = LOWERED_GLYPHS = DASHES = DASH_FAMILY = HYPHENS = WRAP_HYPHENS = WORD_INNER_MARKS = None
DIGIT_RUN_SEPARATORS = ITEM_NUMBER_STOPS = STOP_NEEDS_NO_BLANK = LIST_SEPARATORS = EDGE_SIGNS = None
CODE_SEPARATORS = CODE_PUNCT = RANGE_DASHES = ELLIPSIS = LEADER_DOTS = PLAIN_DOTS = DECIMAL_POINTS = None
DIGIT_MARKS = SLASHES = CJK_MAGNITUDES = GROUP_MARKS = APOSTROPHE_GROUP_MARKS = UNIT_DOTS = None
LOOKALIKE_MARKS = UNIT_PRODUCT_SIGNS = IDEOGRAPHIC_COMMAS = CJK_CLAUSE_PUNCT = CJK_SEPARATORS = None
TYPO_DASHES = CJK_MIDDLE_DOTS = VOWEL_MARKS = ASCII_CLOSERS = TIMES_LETTERS = SPACING_ACCENTS = None
THIN_SPACES = GROUP_SPACES = NON_ASCII_GROUP_SPACES = PLAIN_SPACES = SINGLE_QUOTES = DOUBLE_QUOTES = None
QUOTES = MATH_LEADER_GLYPHS = MATH_DELIMITER_FOLD = CLOSING_QUOTES = PRODUCT_DOTS = MATH_PRIMES = None
MATH_TRANSPOSE_FOLD = ASCII_OPENERS = OPEN_BRACKETS = SIGN_BEFORE = SIGN_BEFORE_OPENERS = None
BOX_OPENER = MARK_BRACKET_OPENERS = BULLETS = MARKDOWN_LIST_MARKERS = LIST_STYLE_ENUMERATORS = None
LIST_STYLE_SYMBOLS = LIST_STYLE_NONE = LIST_TYPE_ATTRS = LATEX_TABLE_ENVS = BULLET_PAREN = None
TYPED_BULLET_SIGNS = SYMBOL_BULLETS = FOOTNOTE_MARKS = DAGGERS = NOT_FOOTNOTE_MARKS = None
CURRENCY_SIGNS = PERCENT_SIGNS = PER_MILLE = PER_MILLE_SIGN = PER_TEN_THOUSAND = OPERATOR_SIGNS = None
COMPARISON_SIGNS = EXPONENT_OPERATORS = EXPONENT_OPERATOR_SET = BREAK_OPERATOR_SET = None
MATH_MARK_CHARS = PLAIN_MATH_OPS = FORMULA_CORE_OPERATORS = MULTIPLY_DIVIDE = GOLD_MATH_OPERATORS = None
DOUBLE_DELIMITERS = OPERATOR_BOXES = CHECKED_GLYPHS = TICK_GLYPHS = CROSS_GLYPHS = None
CHECKED_BOXES_AND_MARKS = UNCHECKED_GLYPHS = BOX_FILLS = CHECKED_KEY = UNCHECKED_KEY = TICK_KEY = None
CROSS_KEY = CHECKBOX_KEY = CHECKBOX_STATES = ENCLOSING_CIRCLE = AROUND_CIRCLES = None
ZERO_WIDTH_JOINERS = MONGOLIAN_FVS = PLANCK_H = MATH_FONT_FLAG = SPLITTING_INVISIBLES = None
OBJECT_REPLACEMENT_CHAR = None
INVISIBLES_LINT = MATH_INVISIBLES = MATH_NEGATIVE_SPACE_MARK = MATH_SPACE_EM = WIDE_SPACE_EM = None
MATH_SPACE_NARROW = MATH_SPACE_WIDE = MATH_SPACE_QUAD = DOUBLE_STRUCK_DIGITS = COMBINING_MACRON = None
TEXT_MODE_COMMANDS = TEXT_MODE_ROMAN = MATH_CELL_SEAM = QUAD_EM = MATH_SPACE_WRITTEN = None
PRIME_GLYPHS = UNICODE_SPACES = ARROW_RIGHT = ARROW_LEFT = ARROW_UP = ARROW_DOWN = None
GOLD_MATH_GLYPHS = MATH_ROOTS = ARRAY_ENVIRONMENTS = SPACING_COMMANDS = None
SPACING_SYMBOLS = KERN_UNITS = ROOT_DEGREE = UNI_MATH_OPS = MATH_LARGE_OPERATORS = None
BIG_TO_BINARY_NAMED_BY_LAW = KATEX_OPERATOR_NAMES = BIG_TO_BINARY = LIMIT_RELATION_SIGNS = None
STRIKE_OVERLAYS = UNDERLINE_OVERLAY = OVERLINE_BARS = LINE_BARS = FORMAT_OVERLAYS = None
STRUCK_OVERLAY_PATTERN = COMPOUND_SEPARATORS = MATH_SIGNS = BRACKET_CHECKED_CHARS = None
BRACKET_CHECKED_WORD = BRACKET_UNCHECKED_WORD = CODE_BEFORE_OPS = LEADER_UNDERSCORE = None
LEADER_EQUALS_CHAR = LEADER_STAR_CHAR = TEX_QUOTE = THREE_DOTS = VISIBLE_FORMAT = LIST_SEPS = None
DEFAULT_IGNORABLE_LO = NONCHARACTERS = NONCHARACTER_DROP = READER_MARKS = WAVING_BLACK_FLAG = None
EMOJI_TAG_SEQUENCE = _BMP_PRIVATE_USE = SUPPLEMENTARY_PRIVATE_USE = _TATWEEL = _DEFAULT_IGNORABLE = None
DRAWS_NOTHING = SARA_AM_SPLIT = SARA_AM_WHOLE = ENCLOSED_LETTERS = SUN_SIGNS = EARTH_SIGNS = None
LEAD_DOTS = DECIMAL_AND_DIGIT_MARKS = SUP_GLYPH_CHARS = MATH_FONTS = SUM_PRODUCT = None
MATH_NO_SPACE_OPS = MATH_UNARY_SIGNS = MATH_ARITHMETIC = MATH_POSTFIX = MATH_CONTINUES = None
WIDTH_FOLD = NFKC_KEEP_RE = JOINER_JOINS_NEXT_RE = JOINER_JOINS_PREV_RE = JOINER_TRANSPARENT_RE = None
JOINER_VIRAMA_RE = JOINER_CONSONANT_RE = CHARACTER_SCRIPT = PHRASE_SCRIPT = CODE_LOOKALIKES = None
EXPONENT_MARKERS = BREAK = LINE_END = CJK_PUNCT_MAP = SCRIPT_PUNCT = CHILLU_MAP = None
CHILLU_VIRAMA_ZWJ = ZWNJ = ZWJ = ARABIC_YEH_FARSI = ARABIC_KAF_FARSI = ARABIC_YEH = ARABIC_KAF = None
ARABIC_ALEF_MAKSURA = YEH_KAF = WINGDINGS_MAP = SPACING_ACCENT_COMBINING = ARROW_RIGHT_KEY = None
ARROW_LEFT_KEY = ARROW_UP_KEY = ARROW_DOWN_KEY = HANGUL_ARAEA = PSILI = KORONIS = None
LATIN_LIGATURES_LO = LATIN_LIGATURES_HI = PRE_NFKC_MAP = POST_NFKC_MAP = SYMBOL_ALIASES_MAP = None
FRACTION_SLASH_CHAR = MATHML_BARS = MATH_LETTERLIKE_MAP = MATH_OVER_ACCENTS_MAP = None
MATH_ANGLE_FENCES = MATH_COMMON_ALIASES = ANGSTROM_SIGN = DEGREE_SIGN = RING_OPERATOR = None
ASTERISK_OPERATOR = MULTIPLICATION_SIGN = MATH_RING_OVER_MAP = TRANSPOSE_SIGNS = None
FULLWIDTH_DIGIT_LO = FULLWIDTH_DIGIT_HI = SQUARED_UNITS_MAP = OPEN_BOX_SPACE = DOTLESS_I = None
MODIFIER_CIRCUMFLEX = COMBINING_CIRCUMFLEX = GREEK_SIGMA = GREEK_BETA_SYMBOL = None
LATIN_CAPITAL_I_WITH_DOT = LATIN_I_WITH_DOT_ABOVE = SERVICE_TRADEMARK_MARKS = HEBREW_FINAL_LETTERS = None
ZAWGYI_RE = ARABIC_TEH_MARBUTA = HANGUL_FILLER_RE = ENCLOSED_FORMS_RE = PICTOGRAPH_RE = None
FORBIDDEN_CLAIM_CHARS_RE = LATIN_LETTER_RE = LABELS = LABEL_SET = SARA_AM_RE = LEGACY_CHILLU_RE = None
BRACKET_CHECKED_RE = BRACKET_UNCHECKED_RE = CODE_BEFORE_RE = _LEADER_DASH = _IN_BLOCK_SPACE = None
_IN_LINE_SPACE = _LEADER_DOT = _LEADER_ATOM = LEADER_RUN_RE = LEADER_UNDERSCORES_RE = None
LEADER_EQUALS_RE = STAR_LINE_RE = DASH_RE = SQUOTE_RE = DQUOTE_RE = SPACING_ACCENT_RE = None
UNICODE_SPACE_RE = ARROW_PATTERNS = WHITESPACE_RE = CJK_MIDDLE_DOT_RE = WORD_RUN_RE = ANY_BOX_RE = None
LINE_BULLET_RE = LINE_BREAK_SPLIT_RE = CIRCLED_BOX_RE = CIRCLED_LABEL_RE = AROUND_LABEL_RE = None
PIECES_RE = JOINED_HYPHEN_RE = None
_init_tables_0()
_init_tables_1()
_init_tables_2()
# fmt: on
SENTENCE_PUNCT_RE = re.compile(f"[.!?;:{ELLIPSIS}]")
LATEX_DIAGRAM_RE = re.compile(r"\\begin\{(?:tikzcd|CD)\}|\\xymatrix|\\begin\{xy\}")
OPEN_NUMBER_LIST_RE = re.compile(r"\(\s*\d+(?:\s*,\s*\d+)+\s*$")
DIGIT_SUB_TAG_RE = re.compile(r"\d<su[bp]>\d")
WORD_START_RE = re.compile(r"(?:^|(?<=[\s(\[]))(\S)")

SCRIPT_TAGS = frozenset(
    {
        "Latn",
        "Cyrl",
        "Grek",
        "Arab",
        "Hebr",
        "Hani",
        "Hang",
        "Deva",
        "Beng",
        "Taml",
        "Telu",
        "Knda",
        "Mlym",
        "Guru",
        "Gujr",
        "Sinh",
        "Khmr",
        "Laoo",
        "Thai",
        "Ethi",
        "Armn",
        "Geor",
        "Jpan",
        "Mymr",
        "Orya",
        "Tibt",
    }
)
CJK_SCRIPT_TAGS = frozenset({"Hani", "Hang", "Jpan"})
INDIC_SCRIPT_TAGS = frozenset({"Deva", "Beng", "Guru", "Gujr", "Orya", "Taml", "Telu", "Knda", "Mlym"})
LEGACY_SCRIPT_TAGS = INDIC_SCRIPT_TAGS | {"Mymr", "Khmr"}


def is_indic_vowel_sign(ch: str) -> bool:
    """Whether `ch` is a combining vowel sign of an Indic block (U+0900..U+0DFF)."""
    return (
        0x0900 <= ord(ch) <= 0x0DFF
        and ucd.category(ch) in ("Mn", "Mc")
        and "VOWEL SIGN" in ucd.name(ch, "")
    )


ARABIC_PRESENTATION_FORMS_RE = re.compile(r"[\ufb50-\ufeff]")
ALPHABETIC_LIGATURES_RE = re.compile(r"[\ufb00-\ufb06]")


# Tag format patterns (`scorers/unit_tests/schema.py`) and gold-lint patterns (`scorers/unit_tests/lint.py`).
FORMAT_MARK_KINDS = ("bold", "italic", "underline", "strike", "sup", "sub", "inserted", "code")
LANG_TAG = re.compile(r"[a-z]{3}")
SCRIPT_TAG = re.compile(r"[A-Z][a-z]{3}")
CENTURY_TAG = re.compile(r"c(?:1[5-9]|2[01])")
REGION_TAG = re.compile(r"[A-Z]{2}")
IGNORABLE_LINT_RE = re.compile(f"[{INVISIBLES_LINT}]")
LATEX_CONTROL_WORD_RE = re.compile(r"\\[A-Za-z]+")
STRAY_MARKER_CHARS = re.escape(DASH_FAMILY) + BULLETS
STRAY_MARKER_SET = frozenset(DASH_FAMILY + BULLETS)
STRAY_MARKER_RE = re.compile(rf"^[{STRAY_MARKER_CHARS}]\s+\S|\S\s+[{re.escape(DASH_FAMILY)}]$")
GOLD_MATH_OP_RE = re.compile(rf"[{re.escape(GOLD_MATH_OPERATORS + GOLD_MATH_GLYPHS)}]")


def is_combining_mark(ch: str) -> bool:
    """Whether `ch` has a Unicode combining mark category (`M*`)."""
    return ucd.category(ch).startswith("M")


def is_private_or_control(ch: str) -> bool:
    """Whether `ch` is a BMP private-use char (U+E000..U+F8FF) or ASCII control char other than \\n/\\t."""
    return 0xE000 <= ord(ch) <= 0xF8FF or (ord(ch) < 32 and ch not in "\n\t")


# Math-claim and gold-lint character classes, markup tags, and script sets (`scorers/unit_tests/`).
VERTICAL_BAR = "|"
SPACE_CHAR = " "
LATEX_DISPLAY_MARKERS = ("\\begin", "\\tag", "\\\\")
MARK_TO_TAG = {
    "bold": "b",
    "italic": "i",
    "underline": "u",
    "inserted": "ins",
    "strike": "s",
    "code": "code",
}
MARKDOWN_HTML_BLOCK_TAGS = (
    "figure",
    "table",
    "div",
    "details",
    "section",
    "aside",
    "p",
    "pre",
    "blockquote",
    "ul",
    "ol",
    "li",
    "dl",
    "center",
    "form",
    "header",
    "footer",
    "article",
    "main",
    "nav",
    "fieldset",
    "figcaption",
)
CARET_OPEN_PAIRS = {"{": "}", "(": ")"}


class Script(StrEnum):
    """Script position of a math piece."""

    PLAIN = ""
    RAISED = "sup"
    LOWERED = "sub"


class Piece(NamedTuple):
    text: str
    script: Script = Script.PLAIN
    marks: frozenset[str] = frozenset()
    prose: bool = False
    boundary: bool = False
    stacked: bool = False


class MathRead(NamedTuple):
    text: str
    pieces: tuple[Piece, ...]


SCRIPT_MARKUP = frozenset({"sub", "sup"})


def in_html_element(tag: str, text: str) -> str:
    """`text` written inside the HTML element `tag` (`<sup>2</sup>`)."""
    return f"<{tag}>{text}</{tag}>"
# the format kinds a run carries in its markup besides its script, a maths run as an HTML one (A2)
TEXT_FORMAT_MARKUP = frozenset(FORMAT_MARK_KINDS) - SCRIPT_MARKUP
STACKED_MARKUP = "stacked"
STACKED_MARK_SET = frozenset({STACKED_MARKUP})
STRIKE_MARKUP = frozenset({"strike"})
BOLD_MARKUP = frozenset({"bold"})
UNDERLINE_MARKUP = frozenset({"underline"})
ITALIC_MARKUP = frozenset({"italic"})
BOLD_MATH_MARKUP = frozenset({"bold", MATH_FONT_FLAG})
OPT_MARK_MARKUP = "opt_mark"
PAGEGAP_MARKUP = "pagegap"
# docs/scoring/reader.md#full-width-marks-between-digits-rule-fullwidth_marks: "full stop or comma (`12。34`"
IDEOGRAPHIC_FULL_STOPS = "\u3002\uff61"


SUP_GLYPH_MAP = None
SUB_GLYPH_MAP = str.maketrans(
    "-" + MINUS_SIGN + "+0123456789",
    SIGN_SCRIPT_FORMS["-"][1] * 2 + SIGN_SCRIPT_FORMS["+"][1] + SUBSCRIPT_DIGITS,
)
STAR_SIGNS = ("*", ASTERISK_OPERATOR)
CLAIM_STOPS = ",;."
CARET_CHAR = "^"

# MathML tag & attribute sets and TeX syntax char sets (math/ gate compliance)
MATHML_SKIP_TAGS = frozenset({"annotation", "annotation-xml", "mspace", "mphantom", "none", "mprescripts"})
MATHML_SCRIPT_TAGS = {"msub": ("sub",), "msup": ("sup",), "msubsup": ("sub", "sup")}
MATHML_LIMIT_TAGS = {"munder": "msub", "mover": "msup", "munderover": "msubsup"}
MATHML_NON_PLAIN_TAGS = frozenset(
    {"msqrt", "mroot", "mover", "munder", "munderover", "mtable", "menclose", "mmultiscripts"}
)
MATHML_UNSAFE_MARK_TAGS = frozenset({"mfrac", "msqrt", "mroot", "mover", "mtable"})
MATHML_CONTAINER_WRAPPERS = ("math", "semantics", "mrow")
MATHML_ROOT_TAGS = ("msqrt", "mroot")
# a MathML table and one of its rows: drawn row by row, cell by cell
MATHML_GRID_TAGS = ("mtable", "mtr")
MATHML_LEAF_TEXT_TAGS = ("mi", "mn", "mo")
MATHML_IDENT_NUM_TAGS = ("mi", "mn")
MATHML_OP_IDENT_TAGS = ("mo", "mi")
MATHML_SINGLE_SCRIPT_TAGS = ("msup", "msub")
MATHML_SUB_SCRIPT_TAGS = ("msub", "msubsup")
MATHML_ZERO_LINE_THICKNESS = ("0", "0px", "0em")
MATHML_PLAIN_VARIANTS = ("normal", "italic")
MATHML_BOLD_ITALIC_TEXT_TAGS = ("mtext",)
MATHML_SIMPLE_EXPR_WRAPPER_TAGS = ("semantics", "math", "msqrt")
MATHML_SET_OVER_TAGS = ("mo", "mi")
TEX_NESTING_OPENERS = ("left", "begin")
TEX_NESTING_CLOSERS = ("right", "end")
TEX_BRACES = "{}"
TEX_ESCAPE = "\\"
TEX_OPEN = "{"
TEX_CLOSE = "}"
TEX_OPTION_OPEN = "["
TEX_OPTION_CLOSE = "]"
TEX_TIE = "~"
TEX_STAR = "*"
TEX_SPACE = " "
TEX_ESCAPED_SPACE = "\\ "
TEX_BEGIN = "\\begin"
TEX_HSPACE = "hspace"
TEX_KERN = "kern"
ROOT_GROUP_OPEN = "("
ROOT_GROUP_CLOSE = ")"
DECIMAL_POINT = "."
KERN_SIGN_CHARS = "-."
ARRAY_INSERT_MARKS = "@!"
TEX_OPEN_AFTER_DOLLAR = "\\([{"
TEX_SCRIPT_CHARS = "_^"
TEX_SYNTAX_CHARS = "\\{}^_"
TEX_BRACE_SCRIPT_OPEN = "{^_[]"
TEX_SPACE_PREV_BLOCK = "{^_["
TEX_SPACE_NEXT_BLOCK = "}^_]"
TEX_DISPLAY_PREFIXES = ("$$", "\\[")
TEX_INLINE_DELIMS = ("\\(", "\\[")
TEX_INLINE_CLOSE_DELIMS = ("\\)", "\\]")

# Compiled regexes for math/ (centralized in classes.py)
MATH_ALPHA_CMD_RE = re.compile(r"[A-Za-z]")
MATH_UNDEFINED_CMD_RE = re.compile(r"Undefined control sequence: (\\[A-Za-z]+)")
MATH_MARK_RE = re.compile(f"[{re.escape(MATH_MARK_CHARS)}]")
MATH_GLYPH_SCRIPT_RE = re.compile(
    rf"^(?:[{re.escape(MINUS_SIGNS)}]?\d+|\d+[{re.escape(ARITHMETIC_SIGNS)}]"
    rf"|[{re.escape(''.join(SIGN_SCRIPT_FORMS))}])$"
)
MATH_SPACING_BLANKS_RE = regex.compile(f"[{MATH_SPACE_QUAD}{MATH_SPACE_WIDE}{MATH_SPACE_NARROW}]+")
MATH_DIGIT_RE = regex.compile(r"\p{Nd}")
MATH_NUMBER_ONLY_RE = regex.compile(rf"[\d{regex.escape(DECIMAL_POINTS + GROUP_MARKS)}]+")

MATH_BRACKET_RE = re.compile(r"\\\((?P<a>.*?)\\\)|\\\[(?P<b>.*?)\\\]", re.S)
MATH_ESCAPE_RE = re.compile(r"\\([$%#&_])")
MATH_BRACKET_DISPLAY_RE = re.compile(rf"\\\[([^{BREAK}]*?)\\\]")
MATH_PAREN_INLINE_RE = re.compile(rf"\\\(([^{BREAK}]*?)\\\)")
MATH_OWN_DOLLAR_RE = re.compile(r"(?<!\\)\$")
_MATH_PLAIN_OPS_ESC = regex.escape(PLAIN_MATH_OPS)
MATH_PLAIN_EXPR_RE = regex.compile(
    rf"[\d{regex.escape(GROUP_MARKS)}\s]*[{_MATH_PLAIN_OPS_ESC}]"
    rf"[\d{regex.escape(GROUP_MARKS)}\s{_MATH_PLAIN_OPS_ESC}]*"
)
_MATH_SUPS = SIGN_SCRIPT_FORMS["-"][0] + SUPERSCRIPT_DIGITS
_MATH_UNIT_FACTOR = rf"\p{{L}}{{1,3}}[{_MATH_SUPS}]*"
MATH_UNIT_CHAIN_RE = regex.compile(
    rf"{_MATH_UNIT_FACTOR}(?:[ {regex.escape(UNIT_PRODUCT_SIGNS)}]{_MATH_UNIT_FACTOR})+"
)
MATH_UNIT_SRC_RE = regex.compile(rf"[\p{{L}}\d\s\\{{}}^_{regex.escape(MINUS_SIGNS + UNIT_PRODUCT_SIGNS)}]*")
MATH_LATEX_MARK_RE = re.compile(rf"\\[A-Za-z]|[{re.escape(TEX_SCRIPT_MARKERS + VULGAR_FRACTIONS)}]")
MATH_LONE_SCRIPT_RE = re.compile(r"\s*[\^_]\s*\{?\s*([^\\{}^_\s]+)\s*\}?\s*")
MATH_ASCII_WS_RE = regex.compile(r"[ \t\r\n]+")
MATH_UNIT_PRODUCT_WS_RE = regex.compile(rf"\s*([{regex.escape(UNIT_PRODUCT_SIGNS)}])\s*")

MATH_SPACED_DIGITS_RE = re.compile(rf"\d[\d{re.escape(GROUP_MARKS)}]*(?:\s+[\d{re.escape(GROUP_MARKS)}]+)+")
MATH_LATEX_MARKUP_RE = re.compile(r"[\\{}~]|[_^](?=\s*\S)")
MATH_STRONG_MARKUP_RE = re.compile(r"[\\{}]|[_^](?=\S)")
MATH_BARE_WORD_RE = re.compile(r"(?<![\\\w])[^\W\d_]{2,}")
_MATH_TEXT_MODE_NAMES = "|".join(sorted(TEXT_MODE_COMMANDS, key=len, reverse=True))
MATH_TEXT_BLOCK_RE = re.compile(
    rf"\\(?:{_MATH_TEXT_MODE_NAMES})\s*\{{(?:[^{{}}]|\{{[^{{}}]*\}})*\}}(?:(?=\s*\\cdot(?![A-Za-z]))|\s*)"
)
MATH_COMMAND_SPACE_RE = re.compile(r"(\\[A-Za-z]+)\s+")
MATH_CONTROL_SPACE_RE = re.compile(r"(?<!\\)\\\s+")
MATH_CURRENCY_RE = re.compile(r"\s?(?:\d|\.\d)")
MATH_CURRENCY_CODE_RE = re.compile(r"(?:^|\s)[A-Z]{1,3}$")
_MATH_OPERAND = rf"[\w{re.escape(GROUP_MARKS)}%()\[\]]+"
MATH_FORMULA_RE = re.compile(rf"{_MATH_OPERAND}(?:\s*[{re.escape(PLAIN_MATH_OPS + '/')}]\s*{_MATH_OPERAND})+")
MATH_FORMULA_OP_RE = re.compile(
    rf"[{re.escape(FORMULA_CORE_OPERATORS)}]|\d\s*[{re.escape(PLUS_SIGNS + MULTIPLY_DIVIDE)}]\s*\d"
)
_MATH_GROUP_RE = re.escape(GROUP_MARKS)
_MATH_NUMBER = (
    rf"[{re.escape(ARITHMETIC_SIGNS + RANGE_DASHES)}]?"
    rf"(?:\d{{1,3}}(?:[ {_MATH_GROUP_RE}]\d{{3}})+(?:[{_MATH_GROUP_RE}]\d+)?"
    rf"|\d+(?:[{_MATH_GROUP_RE}]\d+)?|[{_MATH_GROUP_RE}]\d+)"
)
MATH_ONE_VALUE_RE = re.compile(
    rf"{_MATH_NUMBER}(?:\s*(?:[{re.escape(PERCENT_SIGNS + PER_MILLE)}]"
    rf"|{re.escape(DEGREE_SIGN)}(?:\s?[^\W\d_])?|[^\W\d_]{{1,4}}(?:/[^\W\d_]{{1,4}})?))?"
)
MATH_NEXT_PRICE_RE = re.compile(rf"\s*[{_MATH_GROUP_RE}]?\d")
MATH_TEXT_MODE_OPEN_RE = re.compile(rf"\\(?:{_MATH_TEXT_MODE_NAMES})\s*\{{")
MATH_TEXT_MODE_EMPTY_RE = re.compile(MATH_TEXT_MODE_OPEN_RE.pattern + r"\}")
MATH_RAW_PERCENT_RE = re.compile(r"(?<!\\)((?:\\\\)*)%")
MATH_TEX_COMMENT_RE = re.compile(r"(?<!\\)(?:\\\\)*%[^\n]*")


def replace_tex_command(tex: str, cmd: str, repl: str) -> str:
    """Replace all occurrences of TeX command `cmd` (not followed by ASCII letter) with `repl`."""
    return re.sub(re.escape(cmd) + r"(?![A-Za-z])", lambda _, r=repl: r, tex)


def is_bold_math_glyph(ch: str) -> bool:
    """Whether `ch` is a Mathematical Alphanumeric bold character."""
    return ord(ch) >= 0x1D400 and "BOLD" in ucd.name(ch, "").split()


def _every_code_point() -> str:
    return "".join(map(chr, range(0x110000)))


CURRENCY_IDEOGRAPHS = "\u5186\u5143\u5713\u5706\uc6d0"


def is_format_char(ch: str) -> bool:
    """Whether `ch` is a Unicode format character (General Category `Cf`)."""
    return ucd.category(ch) == "Cf"


def is_control_char(ch: str) -> bool:
    """Whether `ch` is a Unicode control character (General Category `Cc`)."""
    return ucd.category(ch) in ("Cc",)


def is_unassigned(ch: str) -> bool:
    """Whether `ch` is an unassigned Unicode code point (General Category `Cn`)."""
    return bool(ch) and ucd.category(ch) == "Cn"


def is_closing_bracket(ch: str) -> bool:
    """Whether `ch` is a closing bracket of any script (General Category `Pe`)."""
    return ch != "" and ucd.category(ch) == "Pe"


MINUS_SIGNS = "-\u2212\uff0d\ufe63"

PLUS_SIGNS = "+\uff0b"

PLUS_MINUS_SIGNS = "\u00b1\u2213"

ARITHMETIC_SIGNS = PLUS_SIGNS + MINUS_SIGNS

RAISED_EXPONENT_SIGNS = "+\uff0b\u2212\uff0d\ufe63"

SIGNS = MINUS_SIGNS + PLUS_SIGNS + PLUS_MINUS_SIGNS

_SUPER_BLOCK = {
    c: b for c, b in _SUPER_FORMS.items() if "\u2070" <= c <= "\u209f" or c in "\u00b2\u00b3\u00b9"
}

_SUB_BLOCK = {c: b for c, b in _SUB_FORMS.items() if "\u2070" <= c <= "\u209f"}

_MINUS_SIGN = "\u2212"

SIGN_SCRIPT_FORMS: dict[str, tuple[str, str]] = {
    ("-" if base == _MINUS_SIGN else base): (
        next(c for c, b in _SUPER_BLOCK.items() if b == base),
        next(c for c, b in _SUB_BLOCK.items() if b == base),
    )
    for base in ("+", _MINUS_SIGN)
}

SUP_MINUS = SIGN_SCRIPT_FORMS["-"][0]

SCRIPT_SIGN_MAP: dict[str, str] = {
    glyph: base for base, forms in SIGN_SCRIPT_FORMS.items() for glyph in forms
}

SUPERSCRIPT_SIGNS = "".join(sorted(c for c, b in _SUPER_BLOCK.items() if b in ("+", _MINUS_SIGN)))

TEX_SCRIPT_MARKERS = "_^"

ABBREVIATION_STOP = "."  # (the full stop that ends an abbreviation and so its word: `al.`)

SUPERSCRIPT_DIGITS = "".join(
    sorted((c for c, b in _SUPER_BLOCK.items() if ucd.isdecimal(b)), key=_SUPER_BLOCK.get)
)

SUBSCRIPT_DIGITS = "".join(sorted((c for c, b in _SUB_BLOCK.items() if ucd.isdecimal(b)), key=_SUB_BLOCK.get))

SUPERSCRIPT_OTHERS = "".join(
    sorted(
        c
        for c, b in _SUPER_BLOCK.items()
        if not ucd.isdecimal(b) and b not in ("+", _MINUS_SIGN) and c >= "\u2070"
    )
)

SUBSCRIPT_OTHERS = "".join(
    sorted(c for c, b in _SUB_BLOCK.items() if not ucd.isdecimal(b) and b not in ("+", _MINUS_SIGN))
)

RAISED_GLYPHS = SUPERSCRIPT_SIGNS + SUPERSCRIPT_DIGITS + SUPERSCRIPT_OTHERS

LOWERED_GLYPHS = SUBSCRIPT_DIGITS + SUBSCRIPT_OTHERS + SIGN_SCRIPT_FORMS["+"][1] + SIGN_SCRIPT_FORMS["-"][1]

DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015"

DASH_FAMILY = "-" + DASHES + "\u2212"

HYPHENS = "-\u2010\u2011"

WRAP_HYPHENS = "-\u2010\u2011\u2012\u2013\u2014\u00ad\ufe63\uff0d"

WORD_INNER_MARKS = "-\u2010\u2011'\u2019\u02bc\ua78c\ua78b"

ITEM_NUMBER_STOPS = ".)\u3001"

STOP_NEEDS_NO_BLANK = "".join(c for c in ITEM_NUMBER_STOPS if ucd.east_asian_width(c) in ("W", "F"))

ELLIPSIS = "\u2026"

LEADER_DOTS = ".\u00b7\u3002"

DECIMAL_POINTS = ".\uff0e"

DIGIT_MARKS = ".\uff0e,'"

SLASHES = "/\u2044"

CJK_MAGNITUDES = "十百千万億兆萬亿"

GROUP_MARKS = ",."

APOSTROPHE_GROUP_MARKS = "'\u2019\u02bc"

CJK_SEPARATORS = (
    "\u2013\u2014\uff0c\u3002\uff1b\uff1a\uff01\uff1f\u3001\uff08\uff09\uff3b\uff3d\uff5b\uff5d\u3010\u3011"
    "\u300c\u300d\u300e\u300f\u3008\u3009\u300a\u300b"
)

TYPO_DASHES = "\u2013\u2014"

ASCII_CLOSERS = "".join(c for c in map(chr, range(0x80)) if ucd.category(c) == "Pe")

TIMES_LETTERS = "xX\u00d7\u0445\u0425"

SPACING_ACCENTS = "\u00a8\u02dc\u02c6\u02da\u00b8\u02d8\u02c7\u02d9\u02dd"

THIN_SPACES = "\u2009\u202f"

GROUP_SPACES = " \u00a0\u2009\u202f"

PLAIN_SPACES = " \u00a0"

SIGN_BEFORE = frozenset("([{<=:;,/*\u00d7\u00f7^|&~\"'\u201c\u2018\u00ab\u00bf\u00a1")

SIGN_BEFORE_OPENERS = "([{,;:=\uff08\uff1a\uff1b\uff0c"

BOX_OPENER = "["  # (the bracket a box `[ ]`, `[x]` opens with)

BULLETS = "\u2022\u2023\u25e6\u25aa\u25b6\u2219\u25cf"

LIST_STYLE_ENUMERATORS = {
    "decimal": "1",
    "decimal-leading-zero": "1",
    "lower-alpha": "a",
    "lower-latin": "a",
    "upper-alpha": "A",
    "upper-latin": "A",
    "lower-roman": "i",
    "upper-roman": "I",
}

LIST_STYLE_SYMBOLS = frozenset({"disc", "circle", "square"})

LIST_STYLE_NONE = "none"

LIST_TYPE_ATTRS = {
    "1": "decimal",
    "a": "lower-alpha",
    "A": "upper-alpha",
    "i": "lower-roman",
    "I": "upper-roman",
}

LATEX_TABLE_ENVS = ("tabular", "tabularx", "tabular*", "longtable")

BULLET_PAREN = "()"  # what wraps one (`(9)`)

TYPED_BULLET_SIGNS = "-*"  # the signs that open a typed list item (`+` is a sign, not a marker)

FOOTNOTE_MARKS = "*\u2020\u2021\u00a7\u00b6"

CURRENCY_SIGNS = (
    "".join(c for c in map(chr, range(sys.maxunicode + 1)) if ucd.category(c) == "Sc")
    + CURRENCY_IDEOGRAPHS
)

PERCENT_SIGNS = "".join(
    c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PERCENT SIGN")
)

PER_MILLE = "".join(c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PER MILLE SIGN"))

PER_TEN_THOUSAND = "".join(
    c for c in map(chr, range(0x10000)) if ucd.name(c, "").endswith("PER TEN THOUSAND SIGN")
)

DOUBLE_DELIMITERS = frozenset({"||", "[[", "]]"})

OPERATOR_BOXES = "\u22a0"

CHECKED_GLYPHS = "\u2611\u2612\u22a0\U0001f5f9\u25a0\u25fc\u2b1b\u25a3\u25cf\u25c9"

TICK_GLYPHS = "\u2713\u2714\u2705"

CROSS_GLYPHS = "\u2717\u2718\u2715\u2716\u2613\u274c"

UNCHECKED_GLYPHS = "\u2610\u25a1\u25a2\u25fb\u274f\u2751\u2752\u2b1c\u25ab\u25fd\u2b1a\U0001f532\u25cb\u25ef"

BOX_FILLS = "\u25a0\u25fc\u25cf"

CHECKBOX_KEY = {
    **dict.fromkeys(CHECKED_GLYPHS, CHECKED_KEY),
    **dict.fromkeys(UNCHECKED_GLYPHS, UNCHECKED_KEY),
    **dict.fromkeys(TICK_GLYPHS, TICK_KEY),
    **dict.fromkeys(CROSS_GLYPHS, CROSS_KEY),
}

ZERO_WIDTH_JOINERS = "".join(
    c for c in map(chr, range(0x2000, 0x2100)) if regex.match(r"\p{Join_Control}", c)
)

MONGOLIAN_FVS = "".join(
    c for c in map(chr, range(0x1800, 0x1900)) if "FREE VARIATION SELECTOR" in ucd.name(c, "")
)

PLANCK_H = "\u210e"

MATH_FONT_FLAG = "~font"

COMBINING_MACRON = "\u0304"  # the bar over a letter or digit

UNICODE_SPACES = "".join(c for c in map(chr, range(0x80, 0x10000)) if ucd.category(c) == "Zs")

STRIKE_OVERLAYS = "".join(
    ucd.lookup(f"COMBINING {width} STROKE OVERLAY") for width in ("SHORT", "LONG")
)

UNDERLINE_OVERLAY = ucd.lookup("COMBINING LOW LINE") + ucd.lookup("COMBINING DOUBLE LOW LINE")

OVERLINE_BARS = ucd.lookup("OVERLINE") + ucd.lookup("MODIFIER LETTER MACRON")

FORMAT_OVERLAYS = UNDERLINE_OVERLAY + STRIKE_OVERLAYS

STRUCK_OVERLAY_PATTERN = (
    f"((?:[^{FORMAT_OVERLAYS}][{UNDERLINE_OVERLAY}]*[{STRIKE_OVERLAYS}][{FORMAT_OVERLAYS}]*)+)"
)

VISIBLE_FORMAT: frozenset[str] = frozenset(
    regex.findall(r"\p{Prepended_Concatenation_Mark}", _every_code_point())
)

NONCHARACTERS: frozenset[str] = frozenset(map(chr, range(0xFDD0, 0xFDF0))) | frozenset(
    chr(plane + low) for plane in range(0, 0x110000, 0x10000) for low in (0xFFFE, 0xFFFF)
)

NONCHARACTER_DROP: dict[int, None] = dict.fromkeys(map(ord, NONCHARACTERS))

READER_MARKS: frozenset[str] = frozenset("\ufde0")

WAVING_BLACK_FLAG = ucd.lookup("WAVING BLACK FLAG")

EMOJI_TAG_SEQUENCE: str = "\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f"  # regex source

SUPPLEMENTARY_PRIVATE_USE: str = _class_body(
    regex.findall(r"\p{Co}", _every_code_point()[0x10000:])
)  # regex class body

_TATWEEL = ucd.lookup("ARABIC TATWEEL")

SUPERSCRIPT_GLYPHS_MAP = None


def _build_invisible_extras() -> dict[str, object]:
    default_ign = _class_body(
        c
        for c in regex.findall(r"\p{Default_Ignorable_Code_Point}", _every_code_point())
        if ucd.category(c) not in ("Cf", "Lo") and c not in MONGOLIAN_FVS and c not in "\ufe0e\ufe0f"
    )
    draws_nothing = re.compile(
        EMOJI_TAG_SEQUENCE
        + "|[\ue000-\uf8ff"
        + SUPPLEMENTARY_PRIVATE_USE
        + "".join(map(re.escape, NONCHARACTERS - READER_MARKS))
        + FORMAT_OVERLAYS
        + _TATWEEL
        + "\ufe0e\ufe0f"
        + default_ign
        + "".join(
            re.escape(c)
            for c in map(chr, range(sys.maxunicode + 1))
            if is_format_char(c) and c not in VISIBLE_FORMAT and c not in ZERO_WIDTH_JOINERS
        )
        + "]"
    )
    space_mark_nfkc = frozenset(
        chr(cp)
        for cp in range(0x80, 0x110000)
        if (k := ucd.normalize("NFKC", chr(cp))).startswith(" ")
        and len(k) >= 2
        and all(ucd.category(ch).startswith("M") for ch in k[1:])
    )
    superscript_glyphs_map = str.maketrans(
        ASCII_DIGITS + "+-" + _MINUS_SIGN + "=()in",
        SUPERSCRIPT_DIGITS
        + SIGN_SCRIPT_FORMS["+"][0]
        + SIGN_SCRIPT_FORMS["-"][0]
        + SIGN_SCRIPT_FORMS["-"][0]
        + SUPERSCRIPT_OTHERS,
    )
    sup_glyph_map = str.maketrans(
        "-" + MINUS_SIGN + "+0123456789",
        SIGN_SCRIPT_FORMS["-"][0] * 2 + SIGN_SCRIPT_FORMS["+"][0] + SUPERSCRIPT_DIGITS,
    )
    return {
        "_DEFAULT_IGNORABLE": default_ign,
        "DRAWS_NOTHING": draws_nothing,
        "SPACE_MARK_NFKC": space_mark_nfkc,
        "SUPERSCRIPT_GLYPHS_MAP": superscript_glyphs_map,
        "SUP_GLYPH_MAP": sup_glyph_map,
    }


globals().update(_build_invisible_extras())

LEAD_DOTS = frozenset(DECIMAL_POINTS)

DECIMAL_AND_DIGIT_MARKS = frozenset(DECIMAL_POINTS + DIGIT_MARKS)

EXPONENT_MARKERS = "eE"

BREAK = "\u2029"

WINGDINGS_MAP: dict[str, str] = {
    "\uf0fe": "\u2611",
    "\uf0fd": CHECKED_KEY,
    "\uf0fc": TICK_KEY,
    "\uf0fb": CROSS_KEY,
    "\uf078": CHECKED_KEY,
    "\uf06f": UNCHECKED_KEY,
    "\uf0a8": UNCHECKED_KEY,
    "\uf071": UNCHECKED_KEY,
    "\uf072": UNCHECKED_KEY,
}

MINUS_SIGN = "\u2212"

FRACTION_SLASH_CHAR = "\u2044"

NBSP = "\u00a0"

PRIME_CHAR = "\u2032"

SINGLE_QUOTE_FAMILY = "'" + SINGLE_QUOTES

DEGREE_SIGN = "\u00b0"

PLUS_MINUS_SIGN = "\u00b1"
# docs/scoring/present-number.md num-range: "A range joiner is a dash (`–`, `-`, `—`, `−`) or a tilde (`~`,
# `～`)"; the blanks around one between two numbers are free, as around an operator (chain.md N1)
NUMBER_RANGE_JOINERS = frozenset("-\u2013\u2014\u2212~\uff5e")

SUBSCRIPT_ZERO = SUBSCRIPT_DIGITS[0]

IDEOGRAPHIC_COMMA = "\u3001"

FULLWIDTH_PLUS = "\uff0b"

FULLWIDTH_PERCENT = "\uff05"

ASCII_DIGITS = "0123456789"

SUBSCRIPT_DIGIT_MAP = str.maketrans(ASCII_DIGITS, SUBSCRIPT_DIGITS)

CARET = "^"

ASCII_ITEM_NUMBER_STOPS = ".)"

BULLET_BRACKETS = "[]"

SQUARED_UNITS_MAP: dict[str, str] = {
    "\u33a1": "m\u00b2",
    "\u33a5": "m\u00b3",
    "\u33a0": "cm\u00b2",
    "\u33a2": "km\u00b2",
    "\u339f": "mm\u00b2",
    "\u33a6": "km\u00b3",
    "\u33a4": "cm\u00b3",
    "\u33a3": "mm\u00b3",
}


def _unit_characters() -> dict[int, str]:
    """Compatibility unit characters (`℃`, `Ω`, `K`, `㎏`, `µ`, `㎡`, `､`) -> NFKC spelling."""
    table = {}
    for cp in (
        0xB5,
        0x2103,
        0x2109,
        0x2126,
        0x212A,
        0x212B,
        *(c for c in range(0x3371, 0x33E0) if not 0x337B <= c <= 0x337F),
    ):
        k = ucd.normalize("NFKC", chr(cp))
        if k != chr(cp) and all(ucd.isalnum(c) or c in DEGREE_SIGN + "%/" for c in k):
            table[cp] = k
    return table


UNIT_CHARACTERS: dict[int, str] = (
    _unit_characters() | {0xFF64: IDEOGRAPHIC_COMMA} | {ord(k): v for k, v in SQUARED_UNITS_MAP.items()}
)

TEX_ANNOTATION_ENCODINGS = frozenset(
    {"application/x-tex", "text/x-tex", "text/tex", "tex", "application/x-latex", "latex"}
)

NULL_CHAR = "\x00"

CHARGE_BASES = ")]"

ASCII_QUOTES = "\"'"

CLOSING_SENTENCE_PUNCT = ")]}!?"

CLOSING_OR_PERCENT = ")]}%"

READER_SUB_NUMBER_RE = re.compile(rf"\d+(?:[{re.escape(DECIMAL_POINTS + GROUP_MARKS)}]\d+)+")

READER_CARET_RUN_RE = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}]?(?:\d+(?:\.\d+)?|[^\W\d_]+\d*)")

_COMB_ONE = r"(?:[\p{Lu}\p{Lo}]\p{M}*|\p{Nd})"

_COMB_SEP = r"(?: ?\| ?| )"

_COMB_SL = re.escape(SLASHES)

_APOST_DELIM = re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)

READER_COMB_RUN_RE = regex.compile(
    rf"(?<![\w\p{{N}}{_APOST_DELIM}{_COMB_SL}%"
    rf"{re.escape(ARITHMETIC_SIGNS)}])(?P<open>(?:\| ?|\( )?)"
    rf"(?P<run>{_COMB_ONE}(?:{_COMB_SEP}{_COMB_ONE}){{1,}})"
    rf"(?P<close>(?: ?\||\ \))?)"
    rf"(?![\w\p{{N}}%]|(?![{APOSTROPHE_GROUP_MARKS}]s(?!\w))[{_APOST_DELIM}{_COMB_SL}\-]\w)"
)

_COMB_PIECE = r"\d++(?: \d++)*+"

READER_COMB_FIELD_RE = regex.compile(
    rf"(?<![\w{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}{_COMB_SL}%"
    rf"{re.escape(ARITHMETIC_SIGNS)}])"
    rf"(?P<f>{_COMB_PIECE}(?: ?[{_COMB_SL}\-{re.escape(GROUP_MARKS)}] ?{_COMB_PIECE})+)"
    rf"(?![\w%]|[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}{_COMB_SL}\-]\w)"
)

READER_COMB_SPACED_SEP_RE = regex.compile(
    rf"\d [{_COMB_SL}\-{re.escape(GROUP_MARKS)}]|[{_COMB_SL}\-{re.escape(GROUP_MARKS)}] \d"
)

READER_COMB_PARTS_RE = regex.compile(rf"( ?[{_COMB_SL}\-{re.escape(GROUP_MARKS)}] ?)")

READER_COMB_SINGLES_RE = regex.compile(r"(?<!\d)\d(?: \d)+(?!\d)")

_CELL_LINE_TAGS_LIST = (
    "article", "blockquote", "dd", "div", "dl", "dt", "figcaption", "figure",
    "h1", "h2", "h3", "h4", "h5", "h6", "li", "ol", "p", "pre", "section", "ul",
)

READER_CELL_LINE_HINT_RE = re.compile(rf"<(?:br|{'|'.join(_CELL_LINE_TAGS_LIST)})(?:[\s/>]|$)", re.I)

READER_SUP_NEXT_NUM_RE = re.compile(rf"^[{re.escape(SIGNS + DASH_FAMILY)}.]?\d")

READER_CHARREF_RE = re.compile(r"&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\t\n\f <&#;]{1,32};?)")

READER_ORPHAN_CELL_RE = re.compile(r"<(?:td|th)\b", re.I)

READER_ORPHAN_ROW_RE = re.compile(r"<tr\b", re.I)

READER_HAS_TABLE_RE = re.compile(r"<table\b", re.I)

READER_HIDDEN_STYLE_RE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?=;|$)", re.I
)

READER_LIST_STYLE_RE = re.compile(r"(?:^|;)\s*list-style(?:-type)?\s*:\s*([^;]*)", re.I)

READER_HIDDEN_HINT_RE = re.compile(
    r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<template|<noscript", re.I
)

_HTML_ATTRS_PAT = r"""(?:=\s*(?:"[^"<]*"|'[^'<]*')|[^<>])*+"""

_HTML_TAG_PAT = rf"/?[A-Za-z][A-Za-z0-9:-]*(?:\s{_HTML_ATTRS_PAT})?/?>"

READER_STRAY_LT_RE = re.compile(rf"<(?=/?[A-Za-z])(?!{_HTML_TAG_PAT})")

READER_OPEN_TITLE_RE = re.compile(r"<title\b[^>]*>", re.I)

READER_CLOSE_TITLE_RE = re.compile(r"</title", re.I)

READER_CDATA_RE = re.compile(r"<!\[")

READER_FOREIGN_RE = re.compile(r"<(svg|math)\b.*?</\1\s*>", re.I | re.S)

READER_CDATA_SECTION_RE = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)

READER_CDATA_BODY_RE = re.compile(r"<!\[[^>]*>")

READER_CELL_NEWLINE_RE = re.compile(
    rf"[ \t\r\f{re.escape(UNICODE_SPACES)}]*\n[ \t\r\n\f{re.escape(UNICODE_SPACES)}]*"
)

READER_PM_FIGURE_RE = re.compile(rf"\d[\d{re.escape(GROUP_MARKS)}]*(?P<blank>[{GROUP_SPACES}]*)")

READER_OVERLAY_RE = re.compile(f"[{FORMAT_OVERLAYS}]")

READER_STRIKE_OVERLAY_RE = re.compile(f"[{STRIKE_OVERLAYS}]")

READER_STRUCK_OVERLAY_RE = re.compile(STRUCK_OVERLAY_PATTERN)

READER_IMPORTANT_RE = re.compile(r"!\s*important")

READER_DIGITS_RE = re.compile(r"\d+")

READER_DECIMAL_END_RE = regex.compile(rf"\d[{regex.escape(GROUP_MARKS)}]\d+$")


def footnote_res(mark_chars: int):
    """Compiled footnote and superscript-mark regexes parameterized by `caps.MARK_CHARS`."""
    bracket = regex.compile(rf"\[\^\s*\w{{1,{mark_chars}}}\s*\]|\[\s*\d{{1,{mark_chars}}}\s*\]")
    list_re = regex.compile(
        rf"\[\s*\d{{1,{mark_chars}}}"
        rf"(?:\s*[{re.escape(',;' + DASH_FAMILY)}]\s*\d{{1,{mark_chars}}})+\s*\]"
    )
    any_re = regex.compile(bracket.pattern + "|" + list_re.pattern)
    any_length = regex.compile(
        rf"\[\^\s*\w{{1,{mark_chars}}}\s*\]|\[\s*\d+\s*\]"
        rf"|\[\s*\d+(?:\s*[{re.escape(',;' + DASH_FAMILY)}]\s*\d+)+\s*\]"
    )
    sup_mark_body = regex.compile(
        rf"\s*(?:\d{{1,{mark_chars}}}|[{re.escape(FOOTNOTE_MARKS)}]{{1,{mark_chars}}})\s*"
    )
    sup_digits_body = regex.compile(rf"\d{{1,{mark_chars}}}")
    return bracket, any_re, any_length, sup_mark_body, sup_digits_body


READER_SUP_EXPONENT_BODY_RE = regex.compile(rf"\s*([{re.escape(MINUS_SIGNS)}]?\d+)\s*")

READER_DOUBLE_BLANK_RE = regex.compile(rf"{NBSP} | {NBSP}")

READER_SLASH_CHAIN_RE = re.compile(rf"\d+(?:[{re.escape(SLASHES)}]\d+){{2,}}")

READER_RAW_COMMENT_RE = re.compile(r"<!--.*?(?:-->|\Z)", re.S)

READER_RAW_TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:-]*)(?:\s[^<>]*)?(/?)>")

READER_RAW_BRACE_RE = re.compile(r"\\.|[{}]", re.S)

READER_WRAP_NEWLINE_RE = re.compile(r"[\r\n]+")

READER_BODY_WRAP_RE = re.compile(r"^<body[^>]*>|</body>$")

FULLWIDTH_COMMA = "\uff0c"

SMALL_HYPHEN_MINUS = "\ufe63"

FULLWIDTH_HYPHEN_MINUS = "\uff0d"

EM_DASH = "\u2014"

MODIFIER_CIRCUMFLEX = "\u02c6"

COMBINING_CIRCUMFLEX = "\u0302"

COMBINING_OVERLINE = "\u0305"

MACRON = "\u00af"

SOFT_HYPHEN = "\u00ad"

OPEN_BRACKETS = "([{<\u27e8\u2308\u230a"

SERVICE_TRADEMARK_MARKS = "\u2120\u2122"

EN_DASH = "\u2013"

IMAGE_MARK_CHAR = "\ufde0"

READER_FULLWIDTH_COMMA_RE = re.compile(rf"(?<=\d){FULLWIDTH_COMMA}(?=\d)")

READER_FULLWIDTH_BETWEEN_DIGITS_RE = re.compile(rf"(?<=\d){FULLWIDTH_COMMA}(?=\d{{3}}(?!\d))")

READER_NUMBER_RE = re.compile(
    rf"^(?P<open>\()?(?P<sign>[{re.escape(MINUS_SIGNS + EN_DASH)}])?(?P<cur>[{re.escape(CURRENCY_SIGNS)}])?"
    rf"(?P<body>\d{{1,3}}(?:[{re.escape(GROUP_MARKS)}{GROUP_SPACES}]\d{{3}})*"
    rf"(?:[{re.escape(GROUP_MARKS)}]\d+)?|\d+(?:[{re.escape(GROUP_MARKS)}]\d+)?)"
    rf"(?P<pct>[{PERCENT_SIGNS}])?(?P<close>\))?[{re.escape(GROUP_MARKS)};:]?$"
)

SECTION_SIGN = "\u00a7"

READER_INLINE_BLANKS = " \t\f"

READER_ASCII_SIGNS = "-+"

READER_WRAP_HYPHEN_NEWLINE_RE = regex.compile(
    rf"(?<=[\p{{L}}\p{{M}}])[{re.escape(WRAP_HYPHENS)}][ \t\r\f]*\n[ \t\r\n\f]*(?=[\p{{L}}\p{{M}}])"
)

READER_ITEM_NUMBER_PAT = r"\p{Nd}{1,3}(?:\p{L}\p{M}*)?"

READER_ITEM_LABEL_PAT = rf"(?:{READER_ITEM_NUMBER_PAT}|\p{{L}}\p{{M}}*|[ivxlcdm]{{2,6}}|[IVXLCDM]{{2,6}})"

READER_ITEM_NO_BLANK_PAT = f"[{regex.escape(STOP_NEEDS_NO_BLANK)}]"

READER_ITEM_NUMBER_RE = regex.compile(
    rf"^{READER_ITEM_NUMBER_PAT}[{regex.escape(ASCII_ITEM_NUMBER_STOPS)}]?$"
)

READER_ITEM_MARKER_RE = regex.compile(
    rf"{regex.escape(BULLET_PAREN[0])}{READER_ITEM_LABEL_PAT}{regex.escape(BULLET_PAREN[1])}"
    rf"|{READER_ITEM_LABEL_PAT}[{regex.escape(ITEM_NUMBER_STOPS)}]"
    rf"|{regex.escape(BULLET_BRACKETS[0])}\p{{Nd}}{{1,3}}{regex.escape(BULLET_BRACKETS[1])}"
)

READER_SECTION_NUMBER_RE = regex.compile(rf"\s*(?:{SECTION_SIGN}\s*)?\d{{1,3}}(?:\.\d{{1,3}})*\.?\s*")

READER_ITEM_MARKER_RUN_RE = regex.compile(
    rf"(?:(?:{READER_ITEM_MARKER_RE.pattern})(?:\s+|(?<={READER_ITEM_NO_BLANK_PAT})|$))+"
)

READER_NL_SPACE_SPLIT_RE = re.compile(r"([ \t\n\f\r]*\n[ \t\n\f\r]*)")

READER_INLINE_SPACE_SPLIT_RE = re.compile(r"([ \t\f\r]+)")

READER_TEX_SCRIPT_RE = re.compile(rf"([{re.escape(TEX_SCRIPT_MARKERS)}])(\d+)")

READER_COMB_ONE_RE = regex.compile(_COMB_ONE)

READER_COMB_SEP_RE = regex.compile(_COMB_SEP)

READER_COMB_BAR_SPACE_RE = re.compile(r" ?\| ?| ")

READER_GROUP_SPACES_RE = re.compile(f"[{GROUP_SPACES}]")

READER_GROUP_MARKS_RE = re.compile(rf"[{re.escape(GROUP_MARKS)}]")

READER_CF_RAISED_BASE_RE = regex.compile(r"(\d+)\^(\d+)")

READER_CF_PLAIN_NUMBER_RE = regex.compile(rf"[{regex.escape(ARITHMETIC_SIGNS)}]?\d+(?:[.,]\d+)*")

READER_ASCII_WHITESPACE = frozenset(" \t\r\n")

READER_TAG_CHAR_RE = regex.compile(r"[\U000e0020-\U000e007f]")

EDGE_SEARCH_LO, EDGE_SEARCH_HI = 0x378, 0x110000
READER_BLACK_FLAG = "\U0001f3f4"

READER_HEX_LITERAL_RE = re.compile(r"0[xX][0-9a-fA-F]+")


def _build_reader_constants():
    READER_COMBINING_CATEGORIES = frozenset({"Mn", "Mc", "Me"})
    READER_NONSPACING_SPACING_CATEGORIES = frozenset({"Mn", "Mc"})
    READER_FORMAT_COMBINING_CATEGORIES = frozenset({"Cf", "Mn", "Mc", "Me"})
    READER_OPENING_PUNCT_CATEGORIES = frozenset({"Ps", "Pi"})
    READER_SUPERSCRIPT_GLYPH_CHARS = frozenset(chr(k) for k in SUPERSCRIPT_GLYPHS_MAP)
    READER_SCRIPT_TAGS = frozenset({"sup", "sub"})
    READER_SCAN_FLAGS = ("soft", "opens", "closes")
    READER_CHECKBOX_TYPES = frozenset({"checkbox", "radio"})
    READER_CHECK_TAG_NAMES = frozenset({"checked", "unchecked"})
    READER_CELL_TAGS = frozenset({"td", "th"})
    READER_LIST_TAGS = frozenset({"ol", "ul"})
    READER_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
    READER_HR_BR_TAGS = frozenset({"br", "hr"})
    READER_DRAWN_FIGURE_TAGS = frozenset({"svg", "canvas", "object", "embed", "video"})
    READER_LIST_OR_ROW_TAGS = frozenset({"figcaption", "li", "tr"})
    READER_DROP_RAW_TAGS = frozenset({"script", "style", "head", "title"})
    READER_UNSEEN_HTML_TAGS = frozenset({"template", "noscript"})
    READER_HTML_SELF_CLOSE_VOID = frozenset({"hr", "input", "math", "checked", "unchecked"})
    READER_TEXT_BLOCK_BREAK_TAGS = frozenset(
        "br hr header footer nav aside form label select option textarea img".split()
    )
    READER_INLINE_BOUNDARY_TAGS = frozenset(
        "br hr img input math svg textarea select option li ol ul "
        "h1 h2 h3 h4 h5 h6 pre figure figcaption caption table tr td th".split()
    )
    READER_ALPHA_COUNTER_KINDS = ("a", "A")
    READER_ROMAN_COUNTER_KINDS = ("i", "I")
    READER_CODE_TAGS = frozenset({"code", "pre", "kbd", "samp"})
    READER_BOLD_WORDS = frozenset({"bold", "bolder"})
    READER_NONBOLD_WORDS = frozenset({"normal", "lighter"})
    READER_SUP_CSS_WORDS = frozenset({"super", "sup"})
    READER_DECOMP_SCRIPT_TAGS = ("<super>", "<sub>")
    READER_CSS_INHERIT_WORDS = frozenset({"inherit", "initial", "unset", "revert", "revert-layer"})
    READER_MARK_TAG_NAMES = frozenset("b strong i em u ins s strike del sup sub pre code".split())
    READER_ITALIC_CSS_WORDS = frozenset({"italic", "oblique", "normal"})
    READER_ITALIC_ONLY_WORDS = frozenset({"italic", "oblique"})
    READER_TEXT_DECORATION_PROPS = frozenset({"text-decoration", "text-decoration-line"})
    READER_CSS_RESET_WORDS = frozenset({"initial", "unset"})
    READER_MATHML_SCRIPT_WRAP_TAGS = frozenset("msup msub msubsup msqrt mroot mfrac mover".split())
    return (
        READER_COMBINING_CATEGORIES,
        READER_NONSPACING_SPACING_CATEGORIES,
        READER_FORMAT_COMBINING_CATEGORIES,
        READER_OPENING_PUNCT_CATEGORIES,
        READER_SUPERSCRIPT_GLYPH_CHARS,
        READER_SCRIPT_TAGS,
        READER_SCAN_FLAGS,
        READER_CHECKBOX_TYPES,
        READER_CHECK_TAG_NAMES,
        READER_CELL_TAGS,
        READER_LIST_TAGS,
        READER_HEADING_TAGS,
        READER_HR_BR_TAGS,
        READER_DRAWN_FIGURE_TAGS,
        READER_LIST_OR_ROW_TAGS,
        READER_DROP_RAW_TAGS,
        READER_UNSEEN_HTML_TAGS,
        READER_HTML_SELF_CLOSE_VOID,
        READER_TEXT_BLOCK_BREAK_TAGS,
        READER_INLINE_BOUNDARY_TAGS,
        READER_ALPHA_COUNTER_KINDS,
        READER_ROMAN_COUNTER_KINDS,
        READER_CODE_TAGS,
        READER_BOLD_WORDS,
        READER_NONBOLD_WORDS,
        READER_SUP_CSS_WORDS,
        READER_DECOMP_SCRIPT_TAGS,
        READER_CSS_INHERIT_WORDS,
        READER_MARK_TAG_NAMES,
        READER_ITALIC_CSS_WORDS,
        READER_ITALIC_ONLY_WORDS,
        READER_TEXT_DECORATION_PROPS,
        READER_CSS_RESET_WORDS,
        READER_MATHML_SCRIPT_WRAP_TAGS,
    )


READER_COMBINING_CATEGORIES = READER_NONSPACING_SPACING_CATEGORIES = None
READER_FORMAT_COMBINING_CATEGORIES = READER_OPENING_PUNCT_CATEGORIES = None
READER_SUPERSCRIPT_GLYPH_CHARS = READER_SCRIPT_TAGS = READER_SCAN_FLAGS = READER_CHECKBOX_TYPES = None
READER_CHECK_TAG_NAMES = READER_CELL_TAGS = READER_LIST_TAGS = READER_HEADING_TAGS = None
READER_HR_BR_TAGS = READER_DRAWN_FIGURE_TAGS = READER_LIST_OR_ROW_TAGS = READER_DROP_RAW_TAGS = None
READER_UNSEEN_HTML_TAGS = READER_HTML_SELF_CLOSE_VOID = READER_TEXT_BLOCK_BREAK_TAGS = None
READER_INLINE_BOUNDARY_TAGS = READER_ALPHA_COUNTER_KINDS = READER_ROMAN_COUNTER_KINDS = None
READER_CODE_TAGS = READER_BOLD_WORDS = READER_NONBOLD_WORDS = READER_SUP_CSS_WORDS = None
READER_DECOMP_SCRIPT_TAGS = READER_CSS_INHERIT_WORDS = READER_MARK_TAG_NAMES = None
READER_ITALIC_CSS_WORDS = READER_ITALIC_ONLY_WORDS = READER_TEXT_DECORATION_PROPS = None
READER_CSS_RESET_WORDS = READER_MATHML_SCRIPT_WRAP_TAGS = None


def _build_reader_rules():
    READER_HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
    READER_TAG_TO_MARK = {
        "b": "bold",
        "strong": "bold",
        "i": "italic",
        "em": "italic",
        "u": "underline",
        "ins": "underline",
        "s": "strike",
        "strike": "strike",
        "del": "strike",
        "sup": "sup",
        "sub": "sub",
        "pre": "code",
        "code": "code",
    }
    return (READER_HEADING_LEVELS, READER_TAG_TO_MARK)


READER_HEADING_LEVELS = READER_TAG_TO_MARK = None


SPACED, CHARACTER, PHRASE = "spaced", "character", "phrase"


@functools.lru_cache(maxsize=4096)
def script_class(ch: str) -> str:
    """The class of the script of a letter (the base of a cluster): `spaced` (Latin, Hangul, ...), `character`
    (Han and kana) or `phrase`. Combining marks, ZWJ and ZWNJ take the class of their base, so callers
    pass the base."""
    if CHARACTER_SCRIPT.match(ch):
        return CHARACTER
    if PHRASE_SCRIPT.match(ch):
        return PHRASE
    return SPACED


@functools.lru_cache(maxsize=4096)
def code_cluster(ch: str) -> bool:
    """Stable Code classifier, shared across the repeated starts scanned on one line."""
    return script_class(ch) != SPACED


def is_base_letter(ch: str) -> bool:
    if ch.isascii():
        return ucd.isalpha(ch)
    return ucd.category(ch)[0] == "L" and ch not in SPACE_MARK_NFKC


def is_letter_cluster(sym: str) -> bool:
    """Whether a grapheme cluster is one letter with any combining marks (`é` written as e + U+0301)."""
    n = len(sym)
    if n == 1:
        if sym.isascii():
            return ucd.isalpha(sym)
        return ucd.category(sym)[0] == "L" and sym not in SPACE_MARK_NFKC
    if n == 0:
        return False
    has_base = False
    for ch in sym:
        if ch.isascii():
            if not ucd.isalpha(ch):
                return False
            has_base = True
        elif ucd.category(ch)[0] == "L" and ch not in SPACE_MARK_NFKC:
            has_base = True
        elif not is_mark(ch):
            return False
    return has_base


def is_decimal_digit(ch: str) -> bool:
    return is_decimal(ch)


def is_zero_digit(ch: str) -> bool:
    """Whether `ch` is a single Unicode decimal digit of value 0 in any script (`0`, `٠`, `۰`, `०`, ...)."""
    return len(ch) == 1 and is_decimal_digit(ch) and ucd.digit(ch) == 0


def glues(ch: str) -> bool:
    """Whether the character glues to a neighboring number when it is a spaced script's letter, a digit or a
    combining mark: the characters of a run that makes a Word of `x123y`."""
    return is_decimal_digit(ch) or is_mark(ch) or (is_base_letter(ch) and script_class(ch) == SPACED)


def draws_nothing(s: str) -> bool:
    """Return whether `s` contains only whitespace and non-drawing characters (`DRAWS_NOTHING`)."""
    return all(ucd.isspace(c) or bool(DRAWS_NOTHING.fullmatch(c)) for c in s)


def trim_blanks(s: str) -> str:
    """Strip leading and trailing blank characters (`is_blank`) from `s`."""
    lo = next((k for k, ch in enumerate(s) if not is_blank(ch)), len(s))
    hi = next((k for k in range(len(s), 0, -1) if not is_blank(s[k - 1])), 0)
    return s[lo:hi] if hi >= lo else ""


def collapse_blanks(s: str) -> str:
    """Collapse runs of blank characters (`is_blank`) to single ASCII spaces and trim ends."""
    out: list[str] = []
    in_blank = True
    for ch in s:
        if is_blank(ch):
            if not in_blank:
                out.append(" ")
                in_blank = True
        else:
            out.append(ch)
            in_blank = False
    if out and out[-1] == " ":
        out.pop()
    return "".join(out)


def has_visible_text(s: str) -> bool:
    """Whether `s` contains any character that draws visible content."""
    return (
        any(
            not is_blank(c)
            and not DRAWS_NOTHING.fullmatch(c)
            and not HANGUL_FILLER_RE.fullmatch(c)
            and c not in ZERO_WIDTH_JOINERS
            for c in s
        )
        and not draws_nothing(s)
    )


def content_cells(text: str) -> int:
    """How many content cells `text` holds: grapheme clusters that draw a letter or a digit, a base with its
    combining marks counting once. A cell is what an edit costs one of; white space and symbols are no
    content cell. The three text guards count them (`scorers/unit_tests/ops.py`)."""
    return sum(any(is_letter_or_digit_category(c) for c in cluster) for cluster in ucd.clusters(text))


def digit_zero(ch: str) -> int:
    """The code point of the zero of the digit's own run of ten (so two digits are of one script when these
    agree); full-width digits count as ASCII."""
    return ucd.digit_zero(ch)


def numeral_system_change(left: str, right: str) -> bool:
    """Whether two adjacent decimal digits belong to different numeral systems (`7` and `٧`): a token edge."""
    return is_decimal_digit(left) and is_decimal_digit(right) and digit_zero(left) != digit_zero(right)


def last_base(u: str, i: int) -> str:
    """The letter before position `i`, skipping combining marks."""
    j = i - 1
    while j > 0 and is_mark(u[j]):
        j -= 1
    return u[j]


def spaced_letter(u: str, i: int) -> bool:
    """Whether the cluster `u[i]` is in has a spaced-script letter for its base (a mark looks back)."""
    while 0 < i < len(u) and is_mark(u[i]):
        i -= 1
    return 0 <= i < len(u) and is_base_letter(u[i]) and script_class(u[i]) == SPACED


def is_character(u: str, i: int) -> bool:
    """Whether `u[i]` is a Han or kana letter."""
    return 0 <= i < len(u) and is_base_letter(u[i]) and script_class(u[i]) == CHARACTER


def _build_math_walk_constants():
    STACKED_MARK_SET = frozenset({STACKED_MARKUP})
    STRIKE_MARKUP = frozenset({"strike"})
    BOLD_MARKUP = frozenset({"bold"})
    UNDERLINE_MARKUP = frozenset({"underline"})
    ITALIC_MARKUP = frozenset({"italic"})
    BOLD_MATH_MARKUP = frozenset({"bold", MATH_FONT_FLAG})
    MATH_VARIANT_MARKUP = {
        "bold": BOLD_MATH_MARKUP,
        "italic": ITALIC_MARKUP,
        "bold-italic": BOLD_MATH_MARKUP,
    }
    MATHML_ARITY = {
        "msub": 2,
        "msup": 2,
        "msubsup": 3,
        "mfrac": 2,
        "mroot": 2,
        "mover": 2,
        "munder": 2,
        "tagged_row": 4,
    }
    return (
        STACKED_MARK_SET,
        STRIKE_MARKUP,
        BOLD_MARKUP,
        UNDERLINE_MARKUP,
        ITALIC_MARKUP,
        BOLD_MATH_MARKUP,
        MATH_VARIANT_MARKUP,
        MATHML_ARITY,
    )


STACKED_MARK_SET = STRIKE_MARKUP = BOLD_MARKUP = UNDERLINE_MARKUP = ITALIC_MARKUP = BOLD_MATH_MARKUP = None
MATH_VARIANT_MARKUP = MATHML_ARITY = None
_init_tables_3()
MATH_SYNTAX_CHARS = "$^_{}"
CURRENCY_SPACED_SIGN_RE = regex.compile(rf"\p{{Sc}}\s*[{regex.escape(SIGNS)}]\s+\S")
ASCII_HYPHEN = "-"
OPEN_PAREN = "("
CLOSE_PAREN = ")"
ASCII_PERIOD = "."
MATH_RELATIONS = "=<>"
COMMA_SEMICOLON = ",;"
SEMICOLON_COLON = ";:"
DECIMAL_POINT_COMMA = ".,"
TEX_GROUP_CHARS = "^_{}"
TEX_GROUP_OPENERS = "^_{"
ROUND_SQUARE_BRACKETS = "()[]"
LOWERED_COUNT_PREVS = "-).]"
TEX_SCRIPT_OPS = "^_"
LETTER_RUN_RE = regex.compile(r"[^\W\d_]+")
SIGNED_DIGITS_RE = regex.compile(rf"[{regex.escape(MINUS_SIGNS)}]\d+")
GROUP_SPACES_RE = regex.compile(rf"[{GROUP_SPACES}]")
CASE_FRACTION_RE = regex.compile(r"(\d+)/(\d+)")
THIN_GROUPED_RE = regex.compile(rf"\d+(?:[{THIN_SPACES}]\d+)+(?:[{regex.escape(GROUP_MARKS)}]\d+)?")
PLAIN_DECIMAL_RE = regex.compile(
    rf"(?:\.\d+|\d+(?:[{regex.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}]\d+)+)"
)
SCRIPT_DECIMAL_RE = regex.compile(
    rf"(?:\d+\.[\d{regex.escape(SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS)}]+|"
    rf"\.[{regex.escape(SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS)}\d]+)"
)
CURRENCY_NUMBER_RE = regex.compile(
    rf"\d[\d{regex.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}{THIN_SPACES}]*"
)
SIGN_NUMBER_RE = regex.compile(rf"\d+(?:[{regex.escape(GROUP_MARKS)}]\d+)*")
BASE_RAISED_RE = regex.compile(r"(\d+)\^(\d+)")
BASE_RAISED_NEG_RE = regex.compile(r"(\d+)\^-(\d+)")
SIGNED_NUMBER_WORD_RE = regex.compile(
    rf"([{regex.escape(SIGNS)}])(\d+(?:[{regex.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}]\d+)*)[^\W\d_]+"
)
GREEK_SIGMA = "\u03c3"
GREEK_BETA_SYMBOL = "\u03d0"
MIDDLE_DOT = "\u00b7"
SQUARE_ROOT, CUBE_ROOT, FOURTH_ROOT = MATH_ROOTS
FUNCTION_APPLICATION = MATH_INVISIBLES[:1]
PRIME, DOUBLE_PRIME, TRIPLE_PRIME = PRIME_GLYPHS
NARY_SUM, NARY_PRODUCT, INTEGRAL = UNI_MATH_OPS
NO_BREAK_SPACE = NON_ASCII_GROUP_SPACES[:1]
DISPLAY_DOLLARS, DISPLAY_OPEN = TEX_DISPLAY_PREFIXES
DOLLAR = "$"
ESCAPED_DOLLAR = TEX_ESCAPE + DOLLAR
DOUBLE_UNDERSCORE = "__"
HYPHEN_MINUS = "-"
# the row break a maths renderer draws for `\\` and between the rows of an environment
MATH_ROW_BREAK = "\n"
RAISED_RING_FOLD = str.maketrans({RING_OPERATOR: DEGREE_SIGN})  # `^\circ` draws the degree sign
# a script's sign is the sign of the glyph tables
SCRIPT_SIGN_FOLD = str.maketrans({MINUS_SIGN: HYPHEN_MINUS})
# a root's spacing draws nothing
AFTER_ROOT_SPACING_DROP = str.maketrans("", "", MATH_SPACE_WIDE + MATH_SPACE_NARROW)
# the defining colon-equals and its reverse, one sign each (`≔`, `≕`); a page writes them `:=` and `=:`
COLON_EQUALS, EQUALS_COLON = "\u2254", "\u2255"
