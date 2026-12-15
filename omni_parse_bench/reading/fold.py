"""The one Id -> Text fold (`FOLD`) and its character-normalization operations."""

import functools
import re
import sys
import unicodedata
from collections.abc import Callable
from typing import NamedTuple

import regex

from omni_parse_bench.math import mathread
from omni_parse_bench.reading import joiners, leaders, views
from omni_parse_bench.reading.classes import (
    EARTH_SIGNS,
    SUN_SIGNS,
    ARITHMETIC_SIGNS,
    ARROW_DOWN,
    ARROW_LEFT,
    ARROW_RIGHT,
    ARROW_UP,
    BOX_FILLS,
    BULLETS,
    CHECKED_GLYPHS,
    CJK_MIDDLE_DOTS,
    COMPARISON_SIGNS,
    CROSS_GLYPHS,
    DASHES,
    DASH_FAMILY,
    DOUBLE_QUOTES,
    ELLIPSIS,
    ENCLOSED_LETTERS,
    FOLD_DECIMAL_MIDDOTS,
    FORMAT_OVERLAYS,
    IDEOGRAPHIC_COMMAS,
    LEADER_DOTS,
    PLUS_SIGNS,
    SINGLE_QUOTES,
    SPACING_ACCENTS,
    SUPERSCRIPT_DIGITS,
    TICK_GLYPHS,
    UNCHECKED_GLYPHS,
    UNICODE_SPACES,
    ZERO_WIDTH_JOINERS,
)

_ENCLOSED_LETTERS = frozenset(ENCLOSED_LETTERS)

# fmt: off
_VISIBLE_FORMAT = frozenset("\u0600\u0601\u0602\u0603\u0604\u0605\u06dd\u070f\u0890\u0891\u08e2"
                            "\U000110bd\U000110cd")
_TATWEEL = "\u0640"
_DEFAULT_IGNORABLE = "\u034f\u17b4\u17b5\ufe00-\ufe0d\u2065\ufff0-\ufff8\U000e0000-\U000e0fff"
_FILLERS = regex.compile(r"(?<!\p{Script=Hangul})[\u115f\u1160\u3164\uffa0]+(?!\p{Script=Hangul})")
_INVISIBLE = re.compile("[\ue000-\uf8ff" + FORMAT_OVERLAYS + _TATWEEL + "\ufe0e\ufe0f" + _DEFAULT_IGNORABLE
                         + "".join(
    re.escape(c) for c in map(chr, range(sys.maxunicode + 1))
    if unicodedata.category(c) == "Cf" and c not in _VISIBLE_FORMAT and c not in ZERO_WIDTH_JOINERS) + "]")
# fmt: on


def invisible(s: str) -> str:
    """`s` without its invisible characters: the Cf formatting characters, private use, variation selectors,
    overlays and the tatweel, and the joiners ZWNJ and ZWJ where they draw nothing (`joiners.drop_inert`)."""
    return _INVISIBLE.sub("", _FILLERS.sub("", joiners.drop_inert(s)))


_CHILLU = {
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
_LEGACY_CHILLU = re.compile("([" + "".join(_CHILLU) + "])\u0d4d\u200d")


_RIGHT_JOINING = (
    {
        0x0622,
        0x0623,
        0x0624,
        0x0625,
        0x0627,
        0x0629,
        0x062F,
        0x0630,
        0x0631,
        0x0632,
        0x0648,
        0x0671,
        0x0672,
        0x0673,
        0x0675,
        0x0676,
        0x0677,
        0x06C0,
        0x06CD,
        0x06CF,
        0x06D2,
        0x06D3,
        0x06D5,
        0x06EE,
        0x06EF,
    }
    | set(range(0x0688, 0x069A))
    | set(range(0x06C3, 0x06CC))
    | {0x0698}
)
_YEH_KAF = frozenset("\u06cc\u06a9")


def _joining(c: str) -> str:
    """`D` joins both sides (a letter of the Arabic script, a ZWJ, the tatweel), `R` joins the letter before
    it only, `T` is transparent (a mark), a ZWNJ is `N`: it breaks the join,
    `N` joins nothing."""
    cp = ord(c)
    if c == "\u200d" or c == "\u0640":
        return "D"
    if c == "\u200c":
        return "N"  # a ZWNJ breaks the join: the letter before it is at the end of its word
    if unicodedata.category(c) in ("Mn", "Me") and (
        0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0x08D3 <= cp <= 0x08FF
    ):
        return "T"
    if (
        not (
            0x0620 <= cp <= 0x064A
            or 0x066E <= cp <= 0x06D3
            or 0x06FA <= cp <= 0x06FF
            or 0x0750 <= cp <= 0x077F
            or 0x08A0 <= cp <= 0x08C9
        )
        or unicodedata.category(c)[0] != "L"
    ):
        return "N"
    return "R" if cp in _RIGHT_JOINING else "D"


def arabic_joining(s: str) -> str:
    """`s` with the Persian yeh and keheh written as the Arabic yeh and kaf at the start and in the middle of
    a word, and the Persian yeh as the alef maksura at its end and alone, where the glyphs agree; no other
    letter changes (law `arabic_joining`)."""
    if not any(c in _YEH_KAF for c in s):
        return s
    out = list(s)
    for i, c in enumerate(s):
        if c not in _YEH_KAF:
            continue
        after = next((s[k] for k in range(i + 1, len(s)) if _joining(s[k]) != "T"), "")
        if after != "" and _joining(after) in ("D", "R"):
            out[i] = "\u064a" if c == "\u06cc" else "\u0643"  # at the start and in the middle
        elif c == "\u06cc":
            out[i] = "\u0649"  # at the end and alone: the dotless yeh
    return "".join(out)


def chillu(s: str) -> str:
    """Legacy chillu sequences -> the atomic chillu letters, before the joiners are dropped."""
    if "\u200c" in s or "\u200d" in s:
        s = _LEGACY_CHILLU.sub(lambda m: _CHILLU[m[1]], s)
    return s


# Checkbox rules. A checked box is one of these glyphs, a tick (read as a yes) or a cross
# (read as a no), or a bracket form; an unchecked box is one of the second set. Every checked box folds to
# the neutral ☒, an unchecked one to ☐; the Text point keeps the tick and the cross apart (`marked`), so a
# gold's yes-mark is not the output's no-mark (✓ and ✗ each equal ☒, and not each other).
_TICK = re.compile(
    rf"√(?![\w(\[{{\\√.{re.escape(ARITHMETIC_SIGNS)}]"
    rf"|[ \t{re.escape(UNICODE_SPACES)}]+[{re.escape(ARITHMETIC_SIGNS)}]?[\d(\[{{\\])"
)
_BRACKET_CHECKED = re.compile(
    rf"\[[ \t\u2029]*(?:[xXvV*]|checked|[{TICK_GLYPHS}{CROSS_GLYPHS}{CHECKED_GLYPHS}])[ \t\u2029]*\]", re.I
)
# (any run of blanks in the brackets: the fold's last step collapses a run to one, which a second fold would
# then read as a box)
_BRACKET_UNCHECKED = re.compile(rf"\[[ \t\u2029]*[_{UNCHECKED_GLYPHS}]?[ \t\u2029]*\]|\[unchecked\]", re.I)
_CODE_BEFORE = re.compile(rf"[\w)\]}}]\Z|[{re.escape(COMPARISON_SIGNS + PLUS_SIGNS)}*%&|^~][ \t]*\Z")
_WINGDINGS = str.maketrans(
    {
        "\uf0fe": "☑",
        "\uf0fd": "☒",
        "\uf0fc": "✓",
        "\uf0fb": "✗",
        "\uf078": "☒",
        "\uf06f": "☐",
        "\uf0a8": "☐",
        "\uf071": "☐",
        "\uf072": "☐",
    }
)
_BULLET = re.compile(rf"(?m)^([ \t\u2029]*)[{BULLETS}](?=\s|$)")
_LEADER_DASH = f"[{re.escape(DASH_FAMILY)}]"
_IN_BLOCK_SPACE = r"[^\S\u2029]"
# (space_charged): `...` is content. Dots and dashes are a leader only from 4 units on (`…` counts 3)
# and only at the end of the line or cell, or between text and a following number on that line; mid-text they
# are content. A run of asterisks is a fill line only after a blank or at the start (glued to a word it is
# content: `2.61***`).
# a leader run does not cross a newline: `funny...` and `...` on the next line are two runs of 3,
# content
_IN_LINE_SPACE = r"[^\S\u2029\n]"
_LEADER_DOT = f"[{re.escape(LEADER_DOTS + ELLIPSIS)}]"
_LEADER_ATOM = f"(?:{_LEADER_DOT}|(?<=\\S){_LEADER_DASH}|{_LEADER_DASH}(?!\\d)){_IN_LINE_SPACE}*"
_LEADER_RUN = re.compile(f"(?:{_LEADER_ATOM})+")
_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{3,}}")
_LEADER_EQUALS = re.compile(rf"(?:={_IN_BLOCK_SPACE}*){{3,}}")
_STAR_LINE = re.compile(rf"^{_IN_BLOCK_SPACE}*(?:\*{_IN_BLOCK_SPACE}*){{3,}}$")
_NUMBER_AHEAD = re.compile(rf"[{re.escape(ARITHMETIC_SIGNS)}(]?\s?\d")


def _leader_run_sp(m: re.Match, *, token_before: bool = False) -> str:
    """`token_before`: the stretch follows a token (it does not begin a line), so a dot that opens it is glued
    to that token."""
    run, s = m[0], m.string
    # fmt: off
    glued = (
        m.start() == 0 and token_before
        or m.start() > 0 and not s[m.start() - 1].isspace() and s[m.start() - 1] != "\u2029"
    )
    # fmt: on
    if run[0] == "." and len(run) > 1 and run[1].isspace() and glued:
        # law `leader_after_period`: a full stop glued to the word before, then a blank, is the text's own;
        # a leader run only starts after it (`Alpha. ......` is `Alpha.` and a leader, as `Alpha 7. ... 5`)
        return ". " if _leader_run_sp_at(m, run[1:].lstrip(), m.end()) == " " else run
    return _leader_run_sp_at(m, run, m.end())


# ONE leader length (`reading/leaders.py`): a run of leader glyphs (dots, the middle dot, dashes) is a leader
# from this weight on (`…` weighs 3), so `...` and `---` are content and `....` and `----` are layout, in the
# fold, in a cell's content and in a relation's text alike
LEADER_MIN_WEIGHT = leaders.MIN_WEIGHT


def _leader_run_sp_at(m: re.Match, run: str, end: int) -> str:
    """`run`, a leader candidate ending at `end` in the match's string: a space when it is a leader there."""
    s = m.string
    weight = leaders.weight(run)
    rest = s[end:]
    ends = not rest or rest[0] in "\u2029\n" or _NUMBER_AHEAD.match(rest)
    if weight >= LEADER_MIN_WEIGHT and ends:
        return " "
    return run


def _underscore_run_sp(m: re.Match) -> str:
    """A run of 3+ underscores (: never a leader): an identifier's keeps its form, any other is left to
    the reader as bare underscores (a spaced run `_ _ _` closes up), which `chain` reads as ONE token."""
    out = _leader_in_word(m)
    if out != " ":
        return out
    run = m[0].rstrip()
    return "".join(run.split()) + " " * (m.end() > m.start() + len(run))


def leaders_sp(s: str, *, at_start: bool = True) -> str:
    """`_LEADERS` read by the rule above. A stretch that does not begin a line
    (`at_start`
    False: what follows a number the scan took) has no fill run of asterisks at its edge: `2.61***` keeps
    them."""
    s = _LEADER_RUN.sub(lambda m: _leader_run_sp(m, token_before=not at_start), s)
    s = _LEADER_UNDERSCORES.sub(_underscore_run_sp, s)
    s = _LEADER_EQUALS.sub(_leader_in_word, s)
    # a run of three or more asterisks sharing a line with text is content; only a line of nothing
    # but such runs is a thematic break
    return _STAR_LINE.sub(" ", s) if at_start else s


_DASH = re.compile(f"[{re.escape(DASHES + '\u2212')}]")
_SQUOTE = re.compile(f"[{re.escape(SINGLE_QUOTES)}]")
_DQUOTE = re.compile(f"[{DOUBLE_QUOTES}]")
_TEX_QUOTE = "''"  # a run of three single quotes reads its first two as the double quote
# A spacing accent typed after its letter, as a text layer copies it from TeX ("Cuo´"), which NFKC would split
# into a space and a loose accent.
_ACUTE_APOSTROPHE = re.compile("(?<=[^\\W\\d_])´(?=[^\\W\\d_])")
_SPACING_ACCENT = re.compile(f"(?<=[^\\W\\d_])([{SPACING_ACCENTS}])")
_COMBINING = {
    "´": "\u0301",
    "¨": "\u0308",
    "˜": "\u0303",
    "ˆ": "\u0302",
    "˚": "\u030a",
    "¸": "\u0327",
    "˘": "\u0306",
    "ˇ": "\u030c",
    "˙": "\u0307",
    "˝": "\u030b",
}
_SPACE = re.compile(f"[{re.escape(UNICODE_SPACES)}]")
# Each family of arrow glyphs (double, white, heavy, long, ...) folds to its plain arrow.
# fmt: off
_ARROWS = (
    (re.compile(f"[{re.escape(ARROW_RIGHT)}]"), "\u2192"),
    (re.compile(f"[{re.escape(ARROW_LEFT)}]"), "\u2190"),
    (re.compile(f"[{re.escape(ARROW_UP)}]"), "\u2191"),
    (re.compile(f"[{re.escape(ARROW_DOWN)}]"), "\u2193"),
)
_WHITESPACE = re.compile(r"\s+")
_CJK_PUNCT = str.maketrans({
    "，": ",", "．": ".", "：": ":", "；": ";", "！": "!", "？": "?", "（": "(", "）": ")",
    "％": "%", "＝": "=",
})
# fmt: on
_CJK_DIGIT_PUNCT = re.compile(rf"(?<=\d)(?:(。)(?=\d)|[{IDEOGRAPHIC_COMMAS}](?=\d{{3}}(?!\d)))")


def cjk_punct(s: str) -> str:
    """`…` as `...`, the full-width compatibility marks as ASCII, and 。 、 as `.` `,` between two digits."""
    s = s.replace(ELLIPSIS, "...").translate(_CJK_PUNCT)
    return _CJK_DIGIT_PUNCT.sub(lambda m: "." if m[1] else ",", s)


_DECIMAL_MIDDOT = regex.compile(rf"(?<=\d)[{FOLD_DECIMAL_MIDDOTS}](?=\d)")
_MIDDLE_DOT = re.compile(f"[{CJK_MIDDLE_DOTS}]")


_PSILI, _KORONIS = "\u1fbf", "\u1fbd"


_FORMS = (0x2474, 0x249B)  # the parenthesized and full-stop numerals, which NFKC folds
_FORMS_RE = re.compile(r"[\u2474-\u249b]")


def fold_numerals_mapped(s: str, signs: bool = True, forms: bool = False) -> tuple[str, list[int], list[int]]:
    """With `forms`, each parenthesized or full-stop numeral (`⑴`, `⒏`) folded as NFKC folds it (`(1)`,
    `8.`), with its source index and pad (-1 before digits, 0 on digits, 1 after digits) per character."""
    out: list[str] = []
    src: list[int] = []
    pad: list[int] = []
    for i, c in enumerate(s):
        if forms and _FORMS[0] <= ord(c) <= _FORMS[1]:
            n = unicodedata.normalize("NFKC", c)
            out.append(n)
            src.extend([i] * len(n))
            seen = False
            for ch in n:
                seen = seen or ch.isdigit()
                pad.append(0 if ch.isdigit() else 1 if seen else -1)
            continue
        out.append(c)
        src.append(i)
        pad.append(0)
    return "".join(out), src, pad


def has_numeral(s: str, forms: bool = False) -> bool:
    return bool(forms and not s.isascii() and _FORMS_RE.search(s))


def enclosed(c: str) -> bool:
    """The enclosed alphanumerics NFKC leaves alone U+2460-24FF, U+2776-2793 and U+3251-32BF, the circled
    numerals among them (`①` is not `1`), less the parenthesized and full-stop forms, which fold. The rest of
    the U+3200 block folds (`㋀` is `1月`, `㈀` is `(ᄀ)`)."""
    o = ord(c)
    if 0x2474 <= o <= 0x249B:
        return False
    return 0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793 or 0x3251 <= o <= 0x32BF


def _capital_ligatures(s: str) -> str:
    """A Latin ligature (ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ) inside a word of capitals is its letters in capitals (`OﬃCE` is
    `OFFICE`,
    not `OffiCE`): a ligature has no case of its own, so it takes the case of the word it is set in."""

    def word(m):
        w = m.group(0)
        rest = [c for c in w if c.isalpha() and not "\ufb00" <= c <= "\ufb06"]
        if rest and all(c.isupper() for c in rest):
            return "".join(
                unicodedata.normalize("NFKC", c).upper() if "\ufb00" <= c <= "\ufb06" else c for c in w
            )
        return w

    return re.sub(r"[^\W\d_]+", word, s)


_ENCLOSED_OR_PSILI_RE = re.compile(
    r"[\u2460-\u2473\u249c-\u24ff\u2776-\u2793\u3251-\u32bf" + re.escape(_PSILI) + "]"
)


def nfkc(s: str) -> str:
    """NFKC, except the enclosed alphanumerics in `enclosed` (circled/dingbat forms keep their glyph;
    parenthesized/full-stop forms fold) and Greek psili."""
    if s.isascii():
        return s  # NFKC leaves ASCII alone, and no ASCII character is an enclosed alphanumeric
    s = s.replace(_KORONIS, _PSILI)  # one glyph, two code points: the elision mark of Ancient Greek
    if not s.isascii() and any("\ufb00" <= c <= "\ufb06" for c in s):
        s = _capital_ligatures(s)
    if not _ENCLOSED_OR_PSILI_RE.search(s):
        return unicodedata.normalize("NFKC", s)
    out: list[str] = []
    run: list[str] = []
    for c in s:
        if enclosed(c) or c == _PSILI:
            out.append(unicodedata.normalize("NFKC", "".join(run)))
            run = []
            out.append(c)
        else:
            run.append(c)
    out.append(unicodedata.normalize("NFKC", "".join(run)))
    return "".join(out)


def _digit_at(s: str, i: int, step: int) -> bool:
    """Whether the first character from `i` going `step`, skipping invisible format characters (which
    `fold` strips later), is a digit once NFKC has folded it (², ₂, ②, ０)."""
    while 0 <= i < len(s):
        if unicodedata.category(s[i]) != "Cf":
            return unicodedata.normalize("NFKC", s[i]).isdecimal()
        i += step
    return False


def _fold_middle_dot(m: re.Match) -> str:
    s = m.string
    if _digit_at(s, m.start() - 1, -1) and _digit_at(s, m.end(), 1):
        return m[0]
    return "·"


_PRE_NFKC = str.maketrans({"∗": "*"})
_POST_NFKC = str.maketrans({"ş": "ș", "ţ": "ț", "Ş": "Ș", "Ţ": "Ț"})
_SYMBOL_ALIASES = str.maketrans(
    {
        **dict.fromkeys(SUN_SIGNS[1:], SUN_SIGNS[0]),
        **dict.fromkeys(EARTH_SIGNS[1:], EARTH_SIGNS[0]),
        "∼": "~",
        "♢": "◊",
        "≦": "≤",
        "≧": "≥",
        "⩽": "≤",
        "⩾": "≥",
        "⨀": "⊙",
        "⨁": "⊕",
        "⨂": "⊗",
        "⨄": "⊎",
        "⨆": "⊔",
        "⫅": "⊆",
        "⫆": "⊇",
        "⫋": "⊊",
        "⫌": "⊋",
        "⊲": "◃",
        "⊳": "▹",
        "⟺": "⇔",
        "⟷": "↔",
        "⌅": "⊼",
        "▴": "▲",
    }
)


def _leader_in_word(m: re.Match) -> str:
    """A leader run folds to a space, unless it is underscores alone touching a letter or a digit on either
    side: part of an identifier ("foo___bar", "token____", "____init"), not a line to write on."""
    run = m[0].rstrip()
    s, i, j = m.string, m.start(), m.start() + len(run)
    touches = (i and _LETTER_OR_DIGIT.match(s, i - 1)) or (j < len(s) and _LETTER_OR_DIGIT.match(s, j))
    return run + " " * (j < m.end()) if touches and set(run) == {"_"} else " "


_LETTER_OR_DIGIT = re.compile(r"[^\W_]")


_PLAIN_BOXES = str.maketrans(
    {
        **dict.fromkeys(map(ord, TICK_GLYPHS + CROSS_GLYPHS + CHECKED_GLYPHS), views.CHECKED),
        **dict.fromkeys(map(ord, UNCHECKED_GLYPHS), views.UNCHECKED),
    }
)
# the Text reading: a tick glyph stays ✓ and a cross glyph stays ✗, so the chain can tell a yes-mark from a
# no-mark; each is still a checked box, equal to ☒ and to the other forms
TICK, CROSS = "✓", "✗"
MARKED_BOXES = str.maketrans(
    {
        **_PLAIN_BOXES,
        **dict.fromkeys(map(ord, TICK_GLYPHS), TICK),
        **dict.fromkeys(map(ord, CROSS_GLYPHS), CROSS),
    }
)
_ANY_BOX = re.compile(
    rf"[{TICK_GLYPHS}{CROSS_GLYPHS}{CHECKED_GLYPHS}{UNCHECKED_GLYPHS}]|{_BRACKET_CHECKED.pattern}|{_BRACKET_UNCHECKED.pattern}",
    re.I,
)
_LINE_BULLET = re.compile(rf"[ \t]*([{BOX_FILLS}])(?=[ \t]*\S)")


def _bullet_boxes(s: str, line_start: bool) -> str:
    """`s` with each ■ ◼ ● that opens a line and has text after it, spaced or glued (`■Measurement`), written
    as •: a bullet, not a box, unless the line holds another box (a form line, `■ Yes ☐ No`). A glyph alone on
    its line stays a box."""
    if not any(c in s for c in BOX_FILLS):
        return s
    parts = re.split("([\n\u2029])", s)
    for k in range(0, len(parts), 2):
        if k == 0 and not line_start:
            continue
        line = parts[k]
        m = _LINE_BULLET.match(line)
        if m and not _ANY_BOX.search(line, m.end()):
            parts[k] = line[: m.start(1)] + "•" + line[m.end(1) :]
    return "".join(parts)


def _bracket_box(m: re.Match, box: str, marked: bool) -> str:
    """A bracket box: code (`a[x]`, `m[i][j]`, `a = []`) when a word character, a closing bracket or an
    operator comes before it."""
    if _CODE_BEFORE.search(m.string[max(0, m.start() - 8) : m.start()]):
        return m[0]
    inner = m[0].strip("[] \u2029")
    if marked and len(inner) == 1 and inner in TICK_GLYPHS:
        return TICK
    if marked and len(inner) == 1 and inner in CROSS_GLYPHS:
        return CROSS
    return box


def boxes(s: str, *, line_start: bool = True, marked: bool = False) -> str:
    """`s` with every checked box, a glyph or a bracket, as ☒ and every unchecked one as ☐. With `marked`
    (the Text reading of a gold or an output) a tick glyph (✓ ✔ ✅) is ✓ and a cross glyph
    (✗ ✘ ✕ ✖ ☓ ❌) is ✗, each still a checked box. A ■ ◼ ● that opens a line as a bullet is a bullet
    (`line_start`: whether `s` starts a line)."""
    s = _bullet_boxes(s, line_start)
    s = _BRACKET_UNCHECKED.sub(lambda m: _bracket_box(m, views.UNCHECKED, marked), s)
    s = _BRACKET_CHECKED.sub(lambda m: _bracket_box(m, views.CHECKED, marked), s)
    s = _TICK.sub(views.CHECKED, s)
    return s.translate(MARKED_BOXES if marked else _PLAIN_BOXES)


def _primes(s: str) -> str:
    """The folds that must run before NFKC, which would split ″ ‴ and a spacing accent, turn ㆍ into a
    jamo and ･ into ・, and leave ∗ alone: ″ ‴ as ", ∗ as *, CJK middle dots as "·"."""
    s = s.replace("″", '"').replace("‴", '"').translate(_PRE_NFKC)
    s = _MIDDLE_DOT.sub(_fold_middle_dot, s)
    return _SPACING_ACCENT.sub(lambda m: _COMBINING[m[1]], _ACUTE_APOSTROPHE.sub("'", s))


# U+2044 FRACTION SLASH is the `/` of a fraction: the one definition the text fold and the math reader share
FRACTION_SLASH = str.maketrans({"\u2044": "/"})


def _typography_forms(s: str, *, preserve_dashes: bool = False) -> str:
    """Dash, quote, space, fraction-slash and arrow families (after `primes`, `nfkc`, `invisible` have
    run)."""
    s = s.translate(FRACTION_SLASH)
    if not preserve_dashes:
        s = _DASH.sub("-", s)
    s = s.translate(_POST_NFKC)
    s = _SQUOTE.sub("'", s).replace(_TEX_QUOTE, '"')
    s = _DQUOTE.sub('"', s)
    s = _SPACE.sub(" ", s)
    for pattern, arrow in _ARROWS:
        s = pattern.sub(arrow, s)
    return s


def typography(s: str, *, preserve_dashes: bool = False) -> str:
    """`s` with its character forms unified (compatibility forms, invisibles, dashes, quotes,
    spaces, arrows) and nothing else: markup such as `**` and case are left alone."""
    s = invisible(nfkc(_primes(s)))
    return _typography_forms(s, preserve_dashes=preserve_dashes)


ID_TEXT, TEXT_CASED, CASED_WORDS = "Id->Text", "Text->Cased", "Cased->Words"


class FoldOp(NamedTuple):
    step: str
    name: str
    fn: Callable[[str], str]
    preserving: bool  # True when every output has the length of its input (one character for one character)
    case: str  # the case id of the operation: what it is for, in a word


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _wingdings(s: str) -> str:
    return s.translate(_WINGDINGS)


def _boxes(s: str, line_start: bool = True) -> str:
    """The Text reading of a box: ✓ and ✗ stay apart (a yes-mark is not a no-mark), the rest is ☒ or ☐."""
    return boxes(s, line_start=line_start, marked=True)


def _bullets(s: str) -> str:
    return _BULLET.sub(r"\1 ", s)


def _leaders(s: str, at_start: bool = True) -> str:
    """A leader run folds to a space, except underscores alone that touch a letter or a digit on either side
    (`token____`, `foo___bar`, `____init`): part of an identifier, which Text keeps."""
    return leaders_sp(s, at_start=at_start)


def _middot(s: str) -> str:
    return _DECIMAL_MIDDOT.sub(".", s)


def _aliases(s: str) -> str:
    return s.translate(_SYMBOL_ALIASES)


def _whitespace(s: str) -> str:
    return _WHITESPACE.sub(" ", s)


FOLD: tuple[FoldOp, ...] = (
    FoldOp(ID_TEXT, "nfc", nfc, False, "a letter written as base and accent is one letter"),
    FoldOp(ID_TEXT, "primes", _primes, False, "what NFKC would split or leave alone"),
    FoldOp(ID_TEXT, "nfkc", nfkc, False, "compatibility forms"),
    FoldOp(ID_TEXT, "wingdings", _wingdings, True, "Wingdings check boxes (private use) are boxes"),
    FoldOp(ID_TEXT, "chillu", chillu, False, "a chillu is one letter however encoded"),
    FoldOp(
        ID_TEXT,
        "arabic_joining",
        arabic_joining,
        True,
        "Arabic and Persian yeh and kaf that draw one glyph are one letter",
    ),
    FoldOp(ID_TEXT, "invisible", invisible, False, "invisible, private-use and bidi-control characters"),
    FoldOp(ID_TEXT, "boxes", _boxes, False, "checkbox glyphs and bracket boxes"),
    FoldOp(ID_TEXT, "bullets", _bullets, True, "a bullet glyph starting a line"),
    FoldOp(ID_TEXT, "leaders", _leaders, False, "runs of dots, dashes or underscores"),
    FoldOp(ID_TEXT, "typography", _typography_forms, False, "dash, quote, space and arrow families"),
    FoldOp(ID_TEXT, "ellipsis_cjk", cjk_punct, False, "the ellipsis and CJK full-width punctuation"),
    FoldOp(ID_TEXT, "middot", _middot, True, "a decimal middle dot"),
    FoldOp(ID_TEXT, "aliases", _aliases, True, "look-alike symbols"),
    FoldOp(ID_TEXT, "whitespace", _whitespace, False, "runs of white space"),
    FoldOp(ID_TEXT, "nfkc_again", nfkc, False, "the composed map stops at a fixed point"),
)


def check() -> None:
    """The loader's rule: a length-changing operation only in the Id -> Text step."""
    bad = [op.name for op in FOLD if not op.preserving and op.step != ID_TEXT]
    if bad:
        raise ValueError(f"length-changing fold operations outside Id -> Text: {bad}")


check()


def fold_gap(
    s: str,
    *,
    line_start: bool = False,
    leader_start: bool | None = None,
    bullet_start: bool | None = None,
) -> str:
    """The Text reading of a stretch of text: every operation of `FOLD` once, in order. A bullet glyph is
    folded only at the start of a line (`line_start`)."""
    for op in FOLD:
        if op.name == "bullets" and not line_start:
            continue
        if op.name == "leaders":
            s = op.fn(s, at_start=line_start if leader_start is None else leader_start)
        elif op.name == "boxes":
            # a ■ ◼ ● that opens a line is a bullet even where the bullet itself is kept (`bullet_free`)
            s = op.fn(s, line_start if bullet_start is None else bullet_start)
        else:
            s = op.fn(s)
    return s


def _map_step(
    s: str,
    s2: str,
    lo: list[int],
    hi: list[int],
    fn,
) -> tuple[list[int], list[int]]:
    """Propagate `(lo, hi)` source spans across one `FOLD` step `s -> s2` without an external aligner."""
    if s2 == s or len(s2) == len(s):
        return lo, hi
    if not s2:
        return [], []
    if not s:
        return [0] * len(s2), [0] * len(s2)
    # Exact per-character propagation when the step is char-independent (nfkc, invisible, typography, etc.)
    pieces = [fn(ch) for ch in s]
    if "".join(pieces) == s2:
        nlo: list[int] = []
        nhi: list[int] = []
        for i, r in enumerate(pieces):
            if r:
                nlo.extend([lo[i]] * len(r))
                nhi.extend([hi[i]] * len(r))
        return nlo, nhi
    # Otherwise map each word and each run of white space on its own when the step reads them alike, so the
    # text between two changes keeps its exact source offsets; the step read as one piece is the fallback.
    pieces = _PIECES.findall(s)
    if len(pieces) > 1:
        outs = [fn(pc) for pc in pieces]
        if "".join(outs) == s2:
            nlo, nhi, at = [], [], 0
            for pc, out in zip(pieces, outs, strict=True):
                a, b = _align(pc, out, lo[at : at + len(pc)], hi[at : at + len(pc)])
                nlo.extend(a)
                nhi.extend(b)
                at += len(pc)
            return nlo, nhi
    return _align(s, s2, lo, hi)


_PIECES = re.compile(r"\s+|\S+")
_ANCHOR_CELLS = 4096  # the most cells of the longest-common-substring table filled for one changed span


def _longest_common(a: str, b: str) -> tuple[int, int, int]:
    """`(i, j, n)`: the longest substring of `a` and `b` is `a[i:i+n] == b[j:j+n]` (`n` is 0 for none)."""
    best = (0, 0, 0)
    prev = [0] * (len(b) + 1)
    for x in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for y in range(1, len(b) + 1):
            if a[x - 1] == b[y - 1]:
                cur[y] = prev[y - 1] + 1
                if cur[y] > best[2]:
                    best = (x - cur[y], y - cur[y], cur[y])
        prev = cur
    return best


def _align(s: str, s2: str, lo: list[int], hi: list[int], edge: int = 0) -> tuple[list[int], list[int]]:
    """The spans of `s2`, a rewrite of `s` that changed its length: the common prefix and suffix keep their
    spans, the rewritten middle takes the source range it replaces; a long common stretch inside the middle
    splits it, so the text between two changes keeps its own spans. A rewrite of nothing takes `edge`."""
    if not s:
        return [edge] * len(s2), [edge] * len(s2)
    p = 0
    lim = min(len(s), len(s2))
    while p < lim and s[p] == s2[p]:
        p += 1
    q = 0
    while q < lim - p and s[-1 - q] == s2[-1 - q]:
        q += 1
    a, b = s[p : len(s) - q], s2[p : len(s2) - q]
    if len(a) * len(b) <= _ANCHOR_CELLS and a and b:
        i, j, n = _longest_common(a, b)
        if n >= 2:
            left = _align(a[:i], b[:j], lo[p : p + i], hi[p : p + i], lo[p + i])
            end = len(s) - q
            right = _align(
                a[i + n :], b[j + n :], lo[p + i + n : end], hi[p + i + n : end], hi[p + i + n - 1]
            )
            nlo = lo[:p] + left[0] + lo[p + i : p + i + n] + right[0] + lo[len(s) - q :]
            nhi = hi[:p] + left[1] + hi[p + i : p + i + n] + right[1] + hi[len(s) - q :]
            return nlo, nhi
    mid_out = len(s2) - p - q
    a0 = lo[p] if p < len(lo) else lo[-1]
    a1 = hi[len(s) - q - 1] if len(s) - q > p else a0
    nlo = lo[:p] + [a0] * mid_out + (lo[len(s) - q :] if q else [])
    nhi = hi[:p] + [a1] * mid_out + (hi[len(s) - q :] if q else [])
    return nlo, nhi


def _map_whitespace(s: str, lo: list[int], hi: list[int]) -> tuple[str, list[int], list[int]]:
    """Exact span propagation for `_whitespace` (`_WHITESPACE.sub(' ', s)`)."""
    parts: list[str] = []
    nlo: list[int] = []
    nhi: list[int] = []
    pos = 0
    for m in _WHITESPACE.finditer(s):
        a, b = m.span()
        if a > pos:
            parts.append(s[pos:a])
            nlo.extend(lo[pos:a])
            nhi.extend(hi[pos:a])
        parts.append(" ")
        nlo.append(lo[a])
        nhi.append(hi[b - 1])
        pos = b
    if pos == 0 and not parts:
        return s, lo, hi
    if pos < len(s):
        parts.append(s[pos:])
        nlo.extend(lo[pos:])
        nhi.extend(hi[pos:])
    return "".join(parts), nlo, nhi


def fold_gap_map(
    s: str,
    *,
    line_start: bool = False,
    leader_start: bool | None = None,
    bullet_start: bool | None = None,
) -> tuple[str, tuple[tuple[int, int], ...]]:
    """`fold_gap` together with the `(first, last)` source index in `s` for each character of the folded
    result, tracked directly through `FOLD`."""
    lo = list(range(len(s)))
    hi = list(range(len(s)))
    for op in FOLD:
        if op.name == "bullets" and not line_start:
            continue
        if op.name == "whitespace":
            s, lo, hi = _map_whitespace(s, lo, hi)
            continue
        if op.name == "leaders":
            at = line_start if leader_start is None else leader_start
            s2 = op.fn(s, at_start=at)
            lo, hi = _map_step(s, s2, lo, hi, lambda ch, f=op.fn, a=at: f(ch, at_start=a))
        elif op.name == "boxes":
            bs = line_start if bullet_start is None else bullet_start
            s2 = op.fn(s, bs)
            lo, hi = _map_step(s, s2, lo, hi, lambda ch, f=op.fn, b=bs: f(ch, b))
        else:
            s2 = op.fn(s)
            lo, hi = _map_step(s, s2, lo, hi, op.fn)
        s = s2
    return s, tuple(zip(lo, hi, strict=True))


def fold_cased(s: str) -> str:
    """The one Text fold of a plain string, with case kept: math spans projected (`mathread.math_to_text`),
    then `fold_gap` at line start, trimmed."""
    return fold_gap(mathread.math_to_text(s), line_start=True).strip()


def fold(s: str) -> str:
    """The one fold of a plain string: `fold_cased`, lowercased (enclosed letters are caseless symbols,
    M686)."""
    t = fold_cased(s)
    if t.isascii() or not any(c in _ENCLOSED_LETTERS for c in t):
        return t.lower()
    return "".join(c if c in _ENCLOSED_LETTERS else c.lower() for c in t)


@functools.lru_cache(maxsize=65536)
def fold_cached(s: str) -> str:
    """`fold(s)`, cached per distinct string."""
    return fold(s)


def fold_case(s: str) -> str:
    """Case-fold a string through the one normalizer home (enclosed letters are caseless symbols, M686)."""
    if s.isascii() or not any(c in _ENCLOSED_LETTERS for c in s):
        return s.casefold()
    return "".join(c if c in _ENCLOSED_LETTERS else c.casefold() for c in s)


def has_cased_letter(s: str) -> bool:
    """Whether the folded string holds at least one cased letter."""
    return any(c not in _ENCLOSED_LETTERS and c.lower() != c.upper() for c in fold_cased(s))


_TO_RAISED = str.maketrans("0123456789", SUPERSCRIPT_DIGITS)
_FROM_RAISED = str.maketrans(SUPERSCRIPT_DIGITS, "0123456789")


def to_raised_digits(s: str) -> str:
    """Translate ASCII digits in `s` to Unicode superscript digits."""
    return s.translate(_TO_RAISED)


def from_raised_digits(s: str) -> str:
    """Translate Unicode superscript digits in `s` to ASCII digits."""
    return s.translate(_FROM_RAISED)
