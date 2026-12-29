"""HTML/CSS format-mark semantics and character-level mark extraction for the reader:
tag/style tables, combining overlays, script glyphs, and Mathematical Alphanumeric styled letters.

This module is the single home of HTML/CSS format-mark semantics for the reader and format scorer.
"""

import functools

from ..fold import fold_chars
from omni_parse_bench.reading.classes import (
    glyph_kind,
    MATH_FONT_FLAG,
    PLANCK_H,
    READER_DIGITS_RE,
    READER_BOLD_WORDS,
    READER_CODE_TAGS,
    READER_CSS_INHERIT_WORDS,
    READER_CSS_RESET_WORDS,
    READER_IMPORTANT_RE,
    READER_ITALIC_CSS_WORDS,
    READER_ITALIC_ONLY_WORDS,
    READER_NONBOLD_WORDS,
    READER_SUP_CSS_WORDS,
    READER_TAG_TO_MARK,
    READER_TEXT_DECORATION_PROPS,
    READER_OVERLAY_RE,
    READER_STRIKE_OVERLAY_RE,
    READER_STRUCK_OVERLAY_RE,
    STRIKE_OVERLAYS,
    UNDERLINE_OVERLAY,
)
from omni_parse_bench.reading import ucd

_BOLD_WEIGHT = 600

# element -> the mark it makes (`<ins>` is decoupled from `underline`: it carries `inserted` only
# unless explicitly styled with `text-decoration: underline`, so redline insertions do not trip
# negative `format(marks={"underline": false})` claims)
TAGS = READER_TAG_TO_MARK
# Note: `inserted` is read from `<ins>` only (no `<u>`, `<sup>`, style or caret character)
ALSO = {"ins": "inserted"}
# elements whose text is read but carries no mark
INERT = frozenset({"math"})
# elements whose text is not scanned for LaTeX math spans
CODE_TAGS = READER_CODE_TAGS

# a combining mark drawn over or under the letter before it, and the mark that draws: strike or underline
OVERLAYS = {
    **{c: "strike" for c in STRIKE_OVERLAYS},
    **{c: "underline" for c in UNDERLINE_OVERLAY},
}
OVERLAY_RE = READER_OVERLAY_RE
STRIKE_OVERLAY_RE = READER_STRIKE_OVERLAY_RE
STRUCK_OVERLAY_RE = READER_STRUCK_OVERLAY_RE

_IMPORTANT = READER_IMPORTANT_RE
_NUMBER = READER_DIGITS_RE


def _bold(word: str) -> bool | None:
    """Whether a font weight is bold (True), plain (False) or not one (None)."""
    if word in READER_BOLD_WORDS:
        return True
    if word in READER_NONBOLD_WORDS:
        return False
    return int(word) >= _BOLD_WEIGHT if _NUMBER.fullmatch(word) else None


def _collect_style_decls(style: str) -> tuple[bool | None, bool | None, list[str] | None, str | None]:
    bold: bool | None = None
    italic: bool | None = None
    deco: list[str] | None = None
    vertical: str | None = None
    important: set[str] = set()

    def wins(prop: str, imp: bool) -> bool:
        if prop in important and not imp:
            return False
        if imp:
            important.add(prop)
        return True

    for decl in ucd.lower(style).split(";"):
        name, _, value = decl.partition(":")
        name = name.strip()
        imp = _IMPORTANT.search(value) is not None
        words = _IMPORTANT.sub("", value).split()
        if not words or "var(" in value:
            continue
        keyword = words[0] if words[0] in READER_CSS_INHERIT_WORDS else None
        plain = keyword == "initial"
        if name == "font-weight" and wins("weight", imp):
            weight = _bold(words[0])
            bold = False if plain else None if keyword else weight if weight is not None else bold
        elif name == "font-style" and wins("style", imp):
            if keyword:
                italic = False if plain else None
            elif words[0] in READER_ITALIC_CSS_WORDS:
                italic = words[0] != "normal"
        elif name == "font":
            set_weight, set_style = wins("weight", imp), wins("style", imp)
            if keyword:
                if set_weight:
                    bold = False if plain else None
                if set_style:
                    italic = False if plain else None
                continue
            named: set[str] = set()
            for w in words:
                if ucd.isdigit(w[0]) and not _NUMBER.fullmatch(w):
                    break
                if w in READER_ITALIC_ONLY_WORDS:
                    named.add("italic")
                elif _bold(w):
                    named.add("bold")
            if set_weight:
                bold = "bold" in named
            if set_style:
                italic = "italic" in named
        elif name in READER_TEXT_DECORATION_PROPS and wins("deco", imp):
            deco = ["none"] if keyword in READER_CSS_RESET_WORDS else None if keyword else words
        elif name == "vertical-align" and wins("vertical", imp):
            vertical = "baseline" if keyword in READER_CSS_RESET_WORDS else None if keyword else words[0]
    return bold, italic, deco, vertical


def style_marks(style: str) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """What an inline `style` attribute does to marks: `(add, drop, own)`."""
    bold, italic, deco, vertical = _collect_style_decls(style)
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
    if vertical in READER_SUP_CSS_WORDS:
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
    if ucd.is_math_alphanumeric(c) and (name := ucd.name(c, "")).startswith("MATHEMATICAL "):
        words = name.split()
        styles = frozenset(k for k, w in (("bold", "BOLD"), ("italic", "ITALIC")) if w in words)
        if "bold" in styles:
            styles = styles | {MATH_FONT_FLAG}  # (the maths font's bold, not the page's)
    return glyph_kind(c), styles


def glyph_marks(marks: frozenset[str], kind: str) -> frozenset[str]:
    """The marks of a glyph in a context of `marks`: its script replaces the other."""
    other = "sub" if kind == "sup" else "sup"
    return (marks - {other}) | {kind}


def char_marks(
    text: str, fmt: frozenset[str], inert: bool, *, strip_overlays: bool = False
) -> tuple[str, tuple[frozenset[str], ...]]:
    """The single per-character format-mark loop for `text` with enclosing marks `fmt`.

    When `strip_overlays` is True, combining stroke/low-line overlays (`OVERLAYS`) are stripped from the
    returned string and folded onto the preceding character's mark set; when False, `text` is returned
    as-is with per-character script-glyph and Mathematical Alphanumeric marks applied.
    """
    if not text:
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
        kind, styles = char_class(c)
        m = glyph_marks(fmt, kind) if kind else fmt
        fmts.append(m | styles if styles else m)
    return ("".join(chars) if strip_overlays else text), tuple(fmts)


def letters(s: str) -> int:
    """How many letters and digits `s` has once folded: a span of punctuation or combining marks has none."""
    return sum(ucd.isalnum(c) for c in fold_chars(s))


def written_marks(ch: str) -> frozenset[str]:
    """The marks a character is written with: its script (`sup`/`sub`) and its styles (`bold`/`italic`), so a
    typed `𝐱` carries the bold that `\\mathbf{x}` draws and a typed `²` the raise of `2`."""
    kind, styles = char_class(ch)
    return styles | ({kind} if kind else frozenset())
