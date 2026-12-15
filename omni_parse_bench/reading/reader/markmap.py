"""HTML/CSS format-mark semantics and character-level mark extraction for the reader:
tag/style tables, combining overlays, script glyphs, and Mathematical Alphanumeric styled letters.

This module is the single home of HTML/CSS format-mark semantics for the reader and format scorer.
"""

import functools
import re
import unicodedata
from typing import NamedTuple

from .. import fold
from .records import MATH
from omni_parse_bench.reading.classes import (
    FOOTNOTE_MARKS,
    FORMAT_OVERLAYS,
    PLANCK_H,
    STRIKE_OVERLAYS,
    UNDERLINE_OVERLAY,
)

KINDS = ("bold", "italic", "underline", "strike", "sup", "sub", "inserted", "code")
# Note: on a character whose script `texmarks` read from LaTeX, beside its "sub" or "sup"; never a kind
FROM_MATHS = "~maths"

# element -> the mark it makes
TAGS = {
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
# Note: `<ins>` is an insertion as well as underlined: `inserted` is read from it only (no `<u>`, `<sup>`,
# style or caret character), and `text-decoration: none` takes off its underline, not the insertion
ALSO = {"ins": "inserted"}
# elements whose text is read but carries no mark
INERT = frozenset({"math"})
# elements whose text is not scanned for LaTeX math spans
CODE_TAGS = frozenset({"code", "pre", "kbd", "samp"})

# a combining mark drawn over or under the letter before it, and the mark that draws: strike or underline
OVERLAYS = {**{c: "strike" for c in STRIKE_OVERLAYS}, UNDERLINE_OVERLAY: "underline"}
# single compiled overlay patterns from `reading/classes.py`
OVERLAY_RE = re.compile(f"[{FORMAT_OVERLAYS}]")
STRIKE_OVERLAY_RE = re.compile(f"[{STRIKE_OVERLAYS}]")
STRUCK_OVERLAY_RE = re.compile(
    f"([^{FORMAT_OVERLAYS}][{UNDERLINE_OVERLAY}]*[{STRIKE_OVERLAYS}][{FORMAT_OVERLAYS}]*)"
)

_IMPORTANT = re.compile(r"!\s*important")  # CSS allows white space after the `!`
_NUMBER = re.compile(r"\d+")


def _bold(word: str) -> bool | None:
    """Whether a font weight is bold (True), plain (False) or not one (None)."""
    if word in ("bold", "bolder"):
        return True
    if word in ("normal", "lighter"):
        return False
    return int(word) >= 600 if _NUMBER.fullmatch(word) else None


def style_marks(style: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """What an inline `style` attribute does to marks: the ones it adds, the ones it takes off the text, and
    the ones it takes off the element's own default mark. Bold and italic can be taken off the text
    (`font-weight: normal` inside a `<b>`, and a `font` shorthand that names no weight or style); an
    underline, a strikethrough or a script only off the element that makes it
    (`<u style="text-decoration: none">`), since a browser draws one an ancestor makes whatever the style
    says. `vertical-align` replaces the other script: a `<sup style="vertical-align: sub">` is a subscript.
    A later declaration replaces an earlier one, unless the earlier is `!important` and it is not; a CSS-wide
    keyword (`inherit`, `unset`, `revert`) takes an earlier declaration back and `initial` is the plain
    value; a variable changes nothing."""
    bold: bool | None = None
    italic: bool | None = None
    deco: list[str] | None = None
    vertical: str | None = None
    # the properties an `!important` declaration has set: a later plain one loses
    important: set[str] = set()

    def wins(prop: str, imp: bool) -> bool:
        if prop in important and not imp:
            return False
        if imp:
            important.add(prop)
        return True

    for decl in style.lower().split(";"):
        name, _, value = decl.partition(":")
        name = name.strip()
        imp = _IMPORTANT.search(value) is not None
        words = _IMPORTANT.sub("", value).split()
        if not words or "var(" in value:
            continue
        # Note: a CSS-wide keyword replaces an earlier declaration: `initial` is the property's plain value,
        # the others leave it to the parent's (all four properties here are inherited or drawn through)
        keyword = words[0] if words[0] in ("inherit", "initial", "unset", "revert", "revert-layer") else None
        plain = keyword == "initial"
        if name == "font-weight" and wins("weight", imp):
            weight = _bold(words[0])
            bold = False if plain else None if keyword else weight if weight is not None else bold
        elif name == "font-style" and wins("style", imp):
            if keyword:
                italic = False if plain else None
            elif words[0] in ("italic", "oblique", "normal"):
                italic = words[0] != "normal"
        elif name == "font":
            # Note: each half of the shorthand loses alone to an earlier `!important` on that half
            set_weight, set_style = wins("weight", imp), wins("style", imp)
            if keyword:
                if set_weight:
                    bold = False if plain else None
                if set_style:
                    italic = False if plain else None
                continue
            # Note: the shorthand sets the weight and the style, plain unless it names them; they come
            # before the size, which ends them
            named: set[str] = set()
            for w in words:
                if w[0].isdigit() and not _NUMBER.fullmatch(w):
                    break
                if w in ("italic", "oblique"):
                    named.add("italic")
                elif _bold(w):
                    named.add("bold")
            if set_weight:
                bold = "bold" in named
            if set_style:
                italic = "italic" in named
        elif name in ("text-decoration", "text-decoration-line") and wins("deco", imp):
            deco = ["none"] if keyword in ("initial", "unset") else None if keyword else words
        elif name == "vertical-align" and wins("vertical", imp):
            vertical = "baseline" if keyword in ("initial", "unset") else None if keyword else words[0]
    add: set[str] = set()
    drop: set[str] = set()
    own: set[str] = set()
    if bold is not None:
        (add if bold else drop).add("bold")
    if italic is not None:
        (add if italic else drop).add("italic")
    if deco is not None:
        add |= {m for w, m in (("underline", "underline"), ("line-through", "strike")) if w in deco}
        if "none" in deco:
            own |= {"underline", "strike"}
    if vertical in ("super", "sup"):
        add.add("sup")
        drop.add("sub")
    elif vertical == "sub":
        add.add("sub")
        drop.add("sup")
    elif vertical == "baseline":
        own |= {"sup", "sub"}
    return frozenset(add), frozenset(drop - add), frozenset(own - add)


def push_element_marks(parent_fmt: frozenset[str], tag: str, style: str, inert: bool) -> frozenset[str]:
    """Compute the format mark set on entering element `tag` with inline `style`."""
    if inert:
        return frozenset()
    if style:
        add_m, drop_m, own_m = style_marks(style)
    else:
        add_m = drop_m = own_m = frozenset()
    default_m = frozenset({TAGS[tag]} if tag in TAGS else ()) - own_m
    if tag in ALSO:
        default_m |= {ALSO[tag]}
    return (parent_fmt | default_m | add_m) - drop_m


@functools.cache
def char_class(c: str) -> tuple[str | None, frozenset[str]]:
    """The script (`sup`/`sub`) and the styles (`bold`/`italic`) a character is written with: a Unicode
    superscript or subscript glyph, a Mathematical Alphanumeric letter or digit (`𝐭`, `𝑡`, `𝒕`)."""
    styles = frozenset({"italic"}) if c == PLANCK_H else frozenset()  # Planck's constant is the italic h
    if ord(c) >= 0x1D400 and (name := unicodedata.name(c, "")).startswith("MATHEMATICAL "):
        words = name.split()
        styles = frozenset(k for k, w in (("bold", "BOLD"), ("italic", "ITALIC")) if w in words)
    return glyph_kind(c), styles


@functools.cache
def glyph_kind(c: str) -> str | None:
    """`sup` or `sub` for a Unicode superscript or subscript glyph whose base is ASCII (`²` `₂` `ᵗ` `ʰ` `⁽`
    `₊`), else None. `™` and `℠` are trademark signs, not raised letters."""
    if c in "\u2120\u2122":
        return None
    d = unicodedata.decomposition(c).split()
    if not d or d[0] not in ("<super>", "<sub>") or not all(int(h, 16) < 128 for h in d[1:]):
        return None
    return "sup" if d[0] == "<super>" else "sub"


def glyph_marks(marks: frozenset[str], kind: str) -> frozenset[str]:
    """The marks of a glyph in a context of `marks`: its script replaces the other, and is flagged as read
    when the markup did not already make it (so it is evidence for an absent `sub`/`sup` test only)."""
    other = "sub" if kind == "sup" else "sup"
    flag = frozenset() if kind in marks else frozenset({FROM_MATHS})
    return (marks - {other}) | {kind} | flag


def char_marks(
    text: str, fmt: frozenset[str], inert: bool, *, strip_overlays: bool = False
) -> tuple[str, tuple[frozenset[str], ...]]:
    """The single per-character format-mark loop for `text` with enclosing marks `fmt`.

    When `strip_overlays` is True, combining stroke/low-line overlays (`OVERLAYS`) are stripped from the
    returned string and folded onto the preceding character's mark set; when False, `text` is returned
    as-is with per-character script-glyph and Mathematical Alphanumeric marks applied.
    """
    if not text or text.isascii():
        return text, (fmt,) * len(text)
    if inert:
        s = OVERLAY_RE.sub("", text) if strip_overlays else text
        return s, (fmt,) * len(s)
    chars: list[str] = []
    fmts: list[frozenset[str]] = []
    for c in text:
        if strip_overlays and c in OVERLAYS:
            if fmts:
                fmts[-1] = fmts[-1] | {OVERLAYS[c]}
            continue
        if strip_overlays:
            chars.append(c)
        if c.isascii():
            fmts.append(fmt)
        else:
            kind, styles = char_class(c)
            m = glyph_marks(fmt, kind) if kind else fmt
            fmts.append(m | styles if styles else m)
    return ("".join(chars) if strip_overlays else text), tuple(fmts)


class Marked(NamedTuple):
    """An output's folded text built directly from reader tokens and their `Token.marks`."""

    text: str
    marks: tuple[frozenset[str], ...]
    char_tok: tuple[int, ...]  # index into the source token list for each character of `text`
    emitted: bool  # whether some letter or digit of the text carries a mark
    # whether some letter or digit carries a mark the markup makes, not one read from a script
    written: bool = True
    # whether some letter or digit carries any mark, `inserted` too: the evidence for an absent `inserted`
    marked: bool = True
    # whether some letter or digit carries any mark at all, `code` too: the evidence for an absent `code`
    anything: bool = True


_FOOTNOTE_SET = frozenset(FOOTNOTE_MARKS)


def fold_chars(s: str) -> str:
    """The one fold (`reading/fold.py:fold_gap`), case-folded, with no whitespace."""
    return "".join(fold.fold_case(fold.fold_gap(s, line_start=False, bullet_start=False)).split())


def footnote_symbols(s: str) -> bool:
    """Whether `s`, folded, is made only of footnote-mark symbols (`†‡*§¶`)."""
    f = fold_chars(s)
    return bool(f) and all(c in _FOOTNOTE_SET for c in f)


def letters(s: str) -> int:
    """How many letters and digits `s` has once folded: a span of punctuation or combining marks has none."""
    return sum(c.isalnum() for c in fold_chars(s))


def tokens_to_marked(tokens) -> Marked:
    """Build a `Marked` character stream directly from reader `tokens` and their per-character `Token.marks`
    using the one fold (`reading/fold.py`)."""
    chars: list[str] = []
    out_marks: list[frozenset[str]] = []
    char_tok: list[int] = []
    for i, t in enumerate(tokens):
        if "enumerator" in t.markup:
            continue
        if t.cls == MATH and not t.text:
            continue
        s = t.canon if t.cls == MATH else t.text
        tm = t.marks
        if len(tm) != len(s):
            # a token whose marks do not line up with its characters (a `Qty` folded from raw text of another
            # length): every character gets the marks all of them share, so the streams stay one length
            shared = frozenset.intersection(*tm) if tm else frozenset()
            tm = (shared,) * len(s)
        if s.isascii():
            if s.isspace():
                continue
            if " " not in s and "\t" not in s and "\n" not in s and "\r" not in s:
                chars.append(s.lower())
                out_marks.extend(tm)
                char_tok.extend([i] * len(s))
                continue
        for ch, mk in zip(s, tm, strict=True):
            if ch.isspace():
                continue
            if ch.isascii():
                chars.append(ch.lower())
                out_marks.append(mk)
                char_tok.append(i)
            else:
                f = fold_chars(ch)
                if f:
                    chars.append(f)
                    out_marks.extend([mk] * len(f))
                    char_tok.extend([i] * len(f))
    flat = "".join(chars)
    old = [m - {"inserted", "code"} for m in out_marks]
    plain = [m - {"code"} for m in out_marks]

    def shown(c: str, m: frozenset[str]) -> bool:
        return c.isalnum() and bool(
            m - {FROM_MATHS} if FROM_MATHS not in m else m - {FROM_MATHS, "sub", "sup"}
        )

    return Marked(
        flat,
        tuple(out_marks),
        tuple(char_tok),
        any(m and c.isalnum() for c, m in zip(flat, old, strict=True)),
        any(shown(c, m) for c, m in zip(flat, old, strict=True)),
        any(shown(c, m) for c, m in zip(flat, plain, strict=True)),
        any(shown(c, m) for c, m in zip(flat, out_marks, strict=True)),
    )
