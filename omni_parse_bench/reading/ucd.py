"""The one Unicode Character Database: version 18.0.0, declared here and held by one law test.

Everything that reads a character property goes through `unicodedata2` (18.0.0, pinned in pyproject), the
`regex` module's own tables (asserted equal to it by tests/laws), and `casefold` below, built from the 18.0.0
CaseFolding.txt. The interpreter's own `unicodedata` and `str.casefold` follow the Python build and are
not used.
"""

import functools

import regex
import unicodedata2

from omni_parse_bench.reading.casefold_table import FULL_FOLD, LOWER, UNICODE_VERSION, UPPER
from omni_parse_bench.reading.mathclass_table import CLASS_RANGES

UNICODE = "18.0.0"

category = unicodedata2.category
combining = unicodedata2.combining
decomposition = unicodedata2.decomposition
east_asian_width = unicodedata2.east_asian_width
lookup = unicodedata2.lookup
name = unicodedata2.name
normalize = unicodedata2.normalize

assert unicodedata2.unidata_version == UNICODE == UNICODE_VERSION, (
    f"Unicode {UNICODE} is the one UCD: unicodedata2 {unicodedata2.unidata_version}, "
    f"casefold table {UNICODE_VERSION}"
)

_FOLD_TABLE = {cp: "".join(map(chr, tgt)) for cp, tgt in FULL_FOLD.items()}
_LOWER_TABLE = {cp: "".join(map(chr, tgt)) for cp, tgt in LOWER.items()}
_UPPER_TABLE = {cp: "".join(map(chr, tgt)) for cp, tgt in UPPER.items()}
_FINAL_SIGMA = regex.compile(r"(?<=\p{Cased}\p{Case_Ignorable}*)\u03A3(?!\p{Case_Ignorable}*\p{Cased})")


def casefold(s: str) -> str:
    """Full Unicode case folding (CaseFolding.txt `C` + `F`): `str.casefold` on 18.0.0."""
    return s.translate(_FOLD_TABLE)


_ND = regex.compile(r"\p{Nd}+")
_ZS = regex.compile(r"\p{Zs}")


# The `str` character tests on Unicode 18.0.0.
def _all(s: str, test) -> bool:
    return bool(s) and all(test(c) for c in s)


_alpha1 = functools.cache(lambda c: unicodedata2.category(c)[0] == "L")
_digit1 = functools.cache(lambda c: unicodedata2.digit(c, None) is not None)
_numeric1 = functools.cache(lambda c: unicodedata2.numeric(c, None) is not None)
_space1 = functools.cache(
    lambda c: unicodedata2.bidirectional(c) in ("WS", "B", "S") or bool(_ZS.fullmatch(c))
)


def isalpha(s: str) -> bool:
    if s.isascii():
        return s.isalpha()
    return _alpha1(s) if len(s) == 1 else _all(s, _alpha1)


def isdecimal(s: str) -> bool:
    if s.isascii():
        return s.isdecimal()
    return bool(_ND.fullmatch(s))


def isdigit(s: str) -> bool:
    if s.isascii():
        return s.isdigit()
    return bool(s) and (_digit1(s) if len(s) == 1 else all(_digit1(c) for c in s))


def isnumeric(s: str) -> bool:
    if s.isascii():
        return s.isnumeric()
    return _all(s, _numeric1)


def isalnum(s: str) -> bool:
    if s.isascii():
        return s.isalnum()
    return _all(s, lambda c: _alpha1(c) or _numeric1(c))


def isspace(s: str) -> bool:
    if not s:
        return False
    if s.isascii():
        return s.isspace()
    return _space1(s) if len(s) == 1 else all(_space1(c) for c in s)


_CASED = regex.compile(r"[\p{Cased}]")
_NOT_LOWER = regex.compile(r"[\p{Uppercase}\p{Lt}]")
_NOT_UPPER = regex.compile(r"[\p{Lowercase}\p{Lt}]")


def isupper(s: str) -> bool:
    return bool(_CASED.search(s)) and not _NOT_UPPER.search(s)


def islower(s: str) -> bool:
    return bool(_CASED.search(s)) and _NOT_LOWER.search(s) is None


_GREEK_CAPITAL_SIGMA = chr(0x03A3)
GREEK_FINAL_SIGMA = chr(0x03C2)


def lower(s: str) -> str:
    """Full lowercase mapping (UnicodeData + unconditional SpecialCasing, and Final_Sigma), as `str.lower`."""
    if s.isascii():
        return s.lower()
    if _GREEK_CAPITAL_SIGMA in s:
        s = _FINAL_SIGMA.sub(GREEK_FINAL_SIGMA, s)
    return s.translate(_LOWER_TABLE)


def upper(s: str) -> str:
    """Full uppercase mapping (UnicodeData + unconditional SpecialCasing), as `str.upper`."""
    return s.translate(_UPPER_TABLE)


def digit(ch: str) -> int:
    """The integer digit value of `ch` in the pinned UCD."""
    return unicodedata2.digit(ch)


def digit_zero(ch: str) -> int:
    """Code point of the zero of `ch`'s decimal digit run (fullwidth mapped to ASCII 0x30)."""
    z = ord(ch) - unicodedata2.digit(ch)
    return 0x30 if z == 0xFF10 else z


def canon_digit(ch: str) -> str:
    """Canonical ASCII digit character for any Unicode decimal digit."""
    return chr(0x30 + unicodedata2.digit(ch)) if ord(ch) >= 128 else ch


def math_class_members(cls: str) -> str:
    """The characters of UTR #25 math class `cls` (`L` large, `R` relation, `B` binary, ...), in code point
    order. The data file versions apart from the UCD (`MATH_CLASS_VERSION`): a character newer than it has no
    math class."""
    return "".join(chr(c) for lo, hi in CLASS_RANGES.get(cls, ()) for c in range(lo, hi + 1))


def math_class(ch: str) -> str | None:
    """The UTR #25 math class letter of `ch`, or None."""
    cp = ord(ch)
    for cls, spans in CLASS_RANGES.items():
        if any(lo <= cp <= hi for lo, hi in spans):
            return cls
    return None


_GRAPHEME = regex.compile(r"\X")


def clusters(text: str) -> list[str]:
    """The extended grapheme clusters of `text` (UAX #29)."""
    return _GRAPHEME.findall(text)


def cluster_spans(text: str):
    """The matches of the extended grapheme clusters of `text`, with their positions."""
    return _GRAPHEME.finditer(text)


_LT = regex.compile(r"\p{Lt}")


def istitle(ch: str) -> bool:
    """A titlecase letter (one character: `str.istitle` also holds for an uppercase one)."""
    return _LT.fullmatch(ch) is not None


_CJK_BLOCKS = regex.compile(r"[\p{Block=CJK_Symbols_and_Punctuation}\p{Block=Halfwidth_and_Fullwidth_Forms}]")
_MATH_ALNUM_BLOCK = regex.compile(r"\p{Block=Mathematical_Alphanumeric_Symbols}")


@functools.cache
def is_cjk_punct(ch: str) -> bool:
    """Whether `ch` is a punctuation mark in the CJK Symbols & Punctuation or Halfwidth/Fullwidth blocks."""
    return bool(_CJK_BLOCKS.fullmatch(ch)) and unicodedata2.category(ch).startswith("P")


@functools.cache
def is_math_alphanumeric(ch: str) -> bool:
    """Whether `ch` is in the Mathematical Alphanumeric Symbols block."""
    return len(ch) == 1 and _MATH_ALNUM_BLOCK.fullmatch(ch) is not None


def char(cp: int) -> str:
    """Return the Unicode character for code point `cp`."""
    return chr(cp)


@functools.cache
def is_close_bracket(ch: str) -> bool:
    """Whether `ch` is a closing bracket (General Category Pe)."""
    return len(ch) == 1 and category(ch) == "Pe"


def nfkc(s: str) -> str:
    """Return the Unicode NFKC normalization of `s`."""
    return unicodedata2.normalize("NFKC", s)


@functools.cache
def is_bracket_punct(ch: str) -> bool:
    """Whether `ch` is an opening/closing bracket or quote (Ps, Pe, Pi, Pf)."""
    return len(ch) == 1 and category(ch) in ("Ps", "Pe", "Pi", "Pf")
