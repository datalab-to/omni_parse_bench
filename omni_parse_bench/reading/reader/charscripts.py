"""The reader's character helpers: the script classes of a letter's cluster, and letter, mark, digit
and glue tests.
"""

import functools
import unicodedata

import regex


# The four script classes of section 8 of the design, for a letter's cluster.
SPACED, HANGUL, CHARACTER, PHRASE = "spaced", "hangul", "character", "phrase"


_HAN = regex.compile(r"\p{Script=Han}")


_KANA = regex.compile(r"[\p{Script=Hiragana}\p{Script=Katakana}ーｰ]")


_HANGUL = regex.compile(r"\p{Script=Hangul}")


_PHRASE = regex.compile(
    r"[\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Myanmar}\p{Script=Tibetan}]"
)


CLUSTER_RE = regex.compile(r"\X")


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
def code_cluster(ch: str) -> bool:
    """Stable Code classifier, shared across the repeated starts scanned on one line."""
    return script_class(ch) != SPACED


def is_letter(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "L"


def is_mark(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "M"


def is_letter_cluster(sym: str) -> bool:
    """Whether a grapheme cluster is one letter with any combining marks (`é` written as e + U+0301)."""
    return bool(sym) and all(is_letter(ch) or is_mark(ch) for ch in sym) and any(is_letter(ch) for ch in sym)


def is_digit(ch: str) -> bool:
    return unicodedata.category(ch) == "Nd"


def is_zero_digit(ch: str) -> bool:
    """Whether `ch` is a single Unicode decimal digit of value 0 in any script (`0`, `٠`, `۰`, `०`, ...)."""
    return len(ch) == 1 and is_digit(ch) and unicodedata.digit(ch) == 0


def digit_zero(ch: str) -> int:
    """The code point of the zero of the digit's own run of ten (so two digits are of one script when these
    agree); full-width digits count as ASCII."""
    z = ord(ch) - unicodedata.digit(ch)
    return 0x30 if z == 0xFF10 else z


def glues(ch: str) -> bool:
    """Whether the character glues to a neighboring number when it is a spaced script's letter, a digit or a
    combining mark: the characters of a run that makes a Word of `x123y`."""
    return is_digit(ch) or is_mark(ch) or (is_letter(ch) and script_class(ch) == SPACED)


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
    return 0 <= i < len(u) and is_letter(u[i]) and script_class(u[i]) == SPACED


def is_character(u: str, i: int) -> bool:
    """Whether `u[i]` is a Han or kana letter."""
    return 0 <= i < len(u) and is_letter(u[i]) and script_class(u[i]) == CHARACTER


def glues_or_underscore(ch: str) -> bool:
    return ch == "_" or ch.isalnum()
