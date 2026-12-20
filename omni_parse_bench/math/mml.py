"""MathML element facts shared by the KaTeX engine wrapper and the MathML walk: the namespace, arities,
script tags and the predicates on one element."""

import xml.etree.ElementTree as ET

from omni_parse_bench.reading import ucd
from omni_parse_bench.reading.classes import (
    BIG_TO_BINARY,
    FUNCTION_APPLICATION,
    MATH_INVISIBLES,
    MATH_LARGE_OPERATORS,
    MATH_NUMBER_ONLY_RE,
    MATH_PRIMES,
    MATH_SPACE_EM,
    MATH_SPACE_NARROW,
    MATH_SPACE_QUAD,
    MATH_SPACE_WIDE,
    MATHML_ARITY,
    MATHML_LIMIT_TAGS,
    MATHML_ROOT_TAGS,
    MATHML_SCRIPT_TAGS,
    MATHML_SKIP_TAGS,
    QUAD_EM,
    ROOT_DEGREE,
    SQUARE_ROOT,
    WIDE_SPACE_EM,
)


NS = "{http://www.w3.org/1998/Math/MathML}"


SKIP_TAGS = MATHML_SKIP_TAGS


BINARY = MATHML_ARITY["msub"]


_TERNARY = MATHML_ARITY["msubsup"]


TAGGED_ROW_CELLS = MATHML_ARITY["tagged_row"]


def is_primes(el: ET.Element) -> bool:
    text = "".join(el.itertext()).strip()
    return bool(text) and all(ch in MATH_PRIMES for ch in text)


def is_math_space(el: ET.Element) -> bool:
    """Whether `el` is the element of a spacing command (the blank of a `\\text` group is no command)."""
    if el.tag.removeprefix(NS) == "mspace":
        return True
    text = "".join(el.itertext())
    return (
        el.tag.removeprefix(NS) == "mtext"
        and not len(el)
        and all(c in MATH_SPACE_EM or c in MATH_INVISIBLES for c in text)
    )


def visible_kids(el: ET.Element) -> list[ET.Element]:
    return [
        c
        for c in el
        if not (
            c.tag.removeprefix(NS) == "mo"
            and not len(c)
            and c.text
            and all(ch in MATH_INVISIBLES for ch in c.text)
        )
    ]


def em_of(width: str) -> float:
    try:
        return float(width.removesuffix("em"))
    except ValueError:
        return 0.0


def space_of(em: float) -> str:
    """The blank a spacing of `em` draws: a quad or more, a wide one (`\\;` or more), a narrow one."""
    return MATH_SPACE_QUAD if em >= QUAD_EM else MATH_SPACE_WIDE if em >= WIDE_SPACE_EM else MATH_SPACE_NARROW


SCRIPTED = MATHML_SCRIPT_TAGS


BIG_OPERATOR_SET = frozenset(MATH_LARGE_OPERATORS)  # (a set: the empty glyph is in no operator)


LIMITS_AS_SCRIPTS = MATHML_LIMIT_TAGS


def script_tag(el: ET.Element) -> str:
    """The tag of `el`, with the limits of an n-ary operator or a function name (a display draws them above
    and below) read as the scripts an inline span draws them as."""
    tag = el.tag.removeprefix(NS)
    if tag not in LIMITS_AS_SCRIPTS or el.get("accent") == "true" or el.get("accentunder") == "true":
        return tag
    base = el[0] if len(el) else None
    if base is not None and (
        (
            base.tag.removeprefix(NS) == "mo"
            and (glyph_of(base) in BIG_TO_BINARY or glyph_of(base) in BIG_OPERATOR_SET)
        )
        or any(_applies_function(k) for k in base)
    ):
        return LIMITS_AS_SCRIPTS[tag]
    return tag


def is_text_group(el: ET.Element) -> bool:
    """Whether `el` is a text-mode group (`\\text{..}`), possibly padded: its words are prose."""
    while el.tag.removeprefix(NS) == "mpadded" and len(el) == 1:
        el = el[0]
    return el.tag.removeprefix(NS) == "mtext"


def is_one_symbol(s: str) -> bool:
    return bool(MATH_NUMBER_ONLY_RE.fullmatch(s)) or len(ucd.clusters(s)) == 1


def is_one_radicand(body: str) -> bool:
    """Whether a root's body is one symbol or one number (`\\sqrt{22}` is `√22`: a number is one atom)."""
    return len(body) == 1 or bool(MATH_NUMBER_ONLY_RE.fullmatch(body))


def glyph_of(el: ET.Element) -> str:
    """The glyph of an operator element, or of the one operator it wraps."""
    if el.text and el.text.strip():
        return el.text.strip()
    return glyph_of(el[0]) if len(el) == 1 else ""


def closed_root(text: str) -> str:
    """A root written with its operand in brackets: what is written against a root is not more of its operand
    (`\\sqrt{2}2` is `√(2)2`, `\\sqrt{22}` is `√22`)."""
    if len(text) > 1 and text[0] in ROOT_DEGREE and text[1] != "(":
        return f"{text[0]}({text[1:]})"
    return text


def is_row(el: ET.Element) -> bool:
    """Whether `el` is a row of more than one element (a braced group of several)."""
    return el.tag.removeprefix(NS) == "mrow" and len(el) > 1


def is_bare_surd(el: ET.Element) -> bool:
    """Whether `el` is the radical sign `\\surd` written as a symbol, not as a root."""
    return el.tag.removeprefix(NS) == "mi" and (el.text or "") == SQUARE_ROOT


def is_set_over(base: ET.Element) -> bool:
    """Whether the base of an over- or under-script is the wrapper `\\overset` and `\\underset` write (an
    operator row that holds the base)."""
    return len(base) > 0 and base.tag.removeprefix(NS) == "mo"


def scripted_number(el: ET.Element) -> bool:
    """Whether `el` is a number whose scripts are digits (`2^2`, `2_{12}`): a script of a letter already ends
    the run of digits, so a space after it changes no token."""
    if el.tag.removeprefix(NS) not in SCRIPTED or len(el) < BINARY or el[0].tag.removeprefix(NS) != "mn":
        return False
    return all(ucd.isdigit("".join(k.itertext()).strip()) for k in el[1:])


def is_root(el: ET.Element) -> bool:
    return el.tag.removeprefix(NS) in (*MATHML_ROOT_TAGS, "mfrac")


def is_spacing(el: ET.Element) -> bool:
    """Whether `el` is a spacing command's element (an `mspace`, or a text of blanks)."""
    tag = el.tag.removeprefix(NS)
    blank = all(ucd.isspace(c) or c in MATH_INVISIBLES for c in "".join(el.itertext()))
    return tag == "mspace" or (tag == "mtext" and not len(el) and blank)


def is_script_on_script(el: ET.Element) -> bool:
    """Whether `el` is a script whose base is a script (`{2_x}^y`): the base is a group, which ends digits."""
    return el.tag.removeprefix(NS) in SCRIPTED and len(el) > 0 and el[0].tag.removeprefix(NS) in SCRIPTED


def _applies_function(el: ET.Element) -> bool:
    """Whether `el` is the invisible function application KaTeX writes after a function name."""
    return el.tag.removeprefix(NS) == "mo" and (el.text or "").strip() == FUNCTION_APPLICATION


__all__ = [
    "BIG_OPERATOR_SET",
    "BINARY",
    "LIMITS_AS_SCRIPTS",
    "NS",
    "SCRIPTED",
    "SKIP_TAGS",
    "TAGGED_ROW_CELLS",
    "closed_root",
    "em_of",
    "glyph_of",
    "is_bare_surd",
    "is_math_space",
    "is_one_radicand",
    "is_one_symbol",
    "is_primes",
    "is_root",
    "is_row",
    "is_script_on_script",
    "is_set_over",
    "is_spacing",
    "is_text_group",
    "script_tag",
    "scripted_number",
    "space_of",
    "visible_kids",
]
