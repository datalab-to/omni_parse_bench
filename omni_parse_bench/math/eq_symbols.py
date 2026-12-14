"""Canonical flat symbol sequences extracted from KaTeX MathML trees for equation comparison.

Flattens MathML structure (fractions, scripts, roots, arrays, accents) and normalises look-alike glyphs,
negations, primes, degrees, double fences, and display equation numbers.
"""

import contextvars
import functools
import re
import unicodedata
import xml.etree.ElementTree as ET

from omni_parse_bench.math import katexread
from omni_parse_bench.reading import fold, views
from omni_parse_bench.reading.classes import (
    EARTH_SIGNS,
    LIMIT_RELATION_SIGNS,
    MATH_BIG_OPERATORS,
    MATH_INVISIBLES,
    MATH_ROOTS,
    PLAIN_DOTS,
    SUN_SIGNS,
    VULGAR_FRACTIONS,
)

ROW = "\\\\"
SPACE = " "
STOP = "\0\u2024"  # sentence-ending full stop in math text: boundary, matches dot in gold
PUNCT = {",": ",", ";": ";", ".": "·"}
BIG_OPERATORS = {"⋃": "∪", "⋂": "∩", "⨁": "⊕", "⨂": "⊗", "⨀": "⊙", "⋁": "∨", "⋀": "∧", "⨆": "⊔"}
LIMIT_RELATIONS = frozenset(LIMIT_RELATION_SIGNS)
ALIASES = str.maketrans(
    {
        "⩽": "≤",
        "⩾": "≥",
        "∥": "‖",
        "−": "-",
        "′": "'",
        "∣": "|",
        "⋅": "·",
        "∗": "*",
        "⋆": "*",
        "ϵ": "ε",
        "ϕ": "φ",
        "ϑ": "θ",
        "∶": ":",
        "…": "⋯",
        "\\": "∖",
        "♯": "#",
        "≔": ":=",
        "≕": "=:",
        "≦": "≤",
        "≧": "≥",
        "ϱ": "ρ",
        "ϰ": "κ",
        "〈": "⟨",
        "〉": "⟩",
        "〈": "⟨",
        "〉": "⟩",
    }
)
MATH_ALIASES = str.maketrans(
    {
        **dict.fromkeys(SUN_SIGNS[1:], SUN_SIGNS[0]),
        **dict.fromkeys(EARTH_SIGNS[1:], EARTH_SIGNS[0]),
        "⟶": "→",
        "⟼": "↦",
        "⟵": "←",
        "⟹": "⇒",
        "⟸": "⇐",
        "⟺": "⇔",
        "⟷": "↔",
        "⊲": "◃",
        "⊳": "▹",
        "⫋": "⊊",
        "⫌": "⊋",
        "⫅": "⊆",
        "⫆": "⊇",
    }
)
VULGAR_RE = re.compile(f"[{re.escape(VULGAR_FRACTIONS)}]")

_KEPT_FONTS = {
    "double-struck": "double-struck",
    "script": "script",
    "fraktur": "fraktur",
    "bold-script": "script",
    "bold-fraktur": "fraktur",
}
_DOTS, _VDOTS = {"⋯", "·", "."}, {"⋮", "⋱", "⋰"}
_UNIT_ROLES: contextvars.ContextVar[bool] = contextvars.ContextVar("opb_unit_roles", default=False)
_WALK_MARKS: contextvars.ContextVar[tuple[set[int], set[int]]] = contextvars.ContextVar(
    "opb_walk_marks", default=(set(), set())
)


class Unit(str):
    """A unit-styled letter (`\\mathrm`, `\\text`, `\\operatorname`) right after a number,
    immune to `args.equiv`."""

    __slots__ = ()


def symbols(tex: str, display: bool = False) -> tuple[str, ...] | None:
    """Canonical flat symbol sequence for `tex`, or None if KaTeX cannot render it."""
    return _symbols(tex, display, views.EQUIV_CURRENT.get() is not None)


@functools.lru_cache(maxsize=200_000)
def _symbols(tex: str, display: bool, roles: bool) -> tuple[str, ...] | None:
    root = katexread.parse_equation_mathml(tex, display)
    return None if root is None else from_tree(root, roles)


symbols.cache_clear, symbols.cache_info = _symbols.cache_clear, _symbols.cache_info


def from_tree(root: ET.Element, roles: bool | None = None) -> tuple[str, ...] | None:
    """Flatten a parsed KaTeX `<math>` ElementTree into canonical symbols without mutating `root`."""
    roles = views.EQUIV_CURRENT.get() is not None if roles is None else roles
    token = _UNIT_ROLES.set(roles)
    try:
        got = _flatten(root)
        return _unit_roles(got) if roles else got
    except RecursionError:
        return None
    finally:
        _UNIT_ROLES.reset(token)


def from_mathml(mathml: str, roles: bool | None = None) -> tuple[str, ...] | None:
    """Parse a raw MathML string and flatten it into canonical symbols."""
    root = katexread.parse_raw_mathml(mathml)
    return None if root is None else from_tree(root, roles)


def unnumber(xs: tuple[str, ...]) -> tuple[str, ...]:
    """Strip a trailing equation number after dot leaders (`… (1),`), keeping trailing punctuation."""
    body, tail = (xs[:-1], xs[-1:]) if xs and xs[-1] in PUNCT.values() else (xs, ())
    body = body[:-3] if body[-3:] == ("^(", "*", ")") else body
    if not body or body[-1] != ")" or "(" not in body:
        return xs
    j = len(body) - 1 - body[::-1].index("(")
    number = body[j + 1 : -1]
    if not 0 < len(number) <= 8 or not number[0].isdigit():
        return xs
    if not all(t.isalnum() or t in "'*" + PLAIN_DOTS for t in number):
        return xs
    k = j
    while k and body[k - 1] in ("⋯", "·"):
        k -= 1
    return body[:k] + tail if "⋯" in body[k:j] else xs


def brackets(xs: list[str]) -> list[str]:
    """Expand double-bracket glyphs `⟦`/`⟧` into pairs of square brackets."""
    return [t for x in xs for t in ({"⟦": ["[", "["], "⟧": ["]", "]"]}.get(x, [x]))]


def bars(xs: list[str]) -> list[str]:
    """Expand double-bar glyph `‖` into two vertical bars."""
    return [t for x in xs for t in (["|", "|"] if x == "‖" else [x])]


def transpose(xs: list[str]) -> list[str]:
    """Normalise `T`, `⊤`, `⊺` in a superscript to `⊤`, except indexed symbols."""
    out, stack = [], []
    for i, x in enumerate(xs):
        if x in (")", ")(") and stack:
            stack.pop()
        if x in {"T", "⊤", "⊺"} and "_(" not in stack and xs[i + 1 : i + 2] not in (["_("], ["^("]):
            x = "⊤"
        out.append(x)
        if x.endswith("("):
            stack.append(x)
    return out


def operand(t: str) -> bool:
    """Whether a token ends an operand, so a following sign is binary."""
    return t[-1:].isalnum() and not t.startswith("\0") or t in (")", "]", "}", "|", "‖", "!", "'")


# ------------------------------------------------------------------------------------------ tree flattening


def _unit_roles(xs: tuple[str, ...]) -> tuple[str, ...]:
    out: list[str] = []
    for x in xs:
        before = next((t for t in reversed(out) if t != SPACE), "")
        out.append(x if not isinstance(x, Unit) or before[-1:].isdigit() else str(x))
    return tuple(out)


def _flatten(root: ET.Element) -> tuple[str, ...]:
    row_els: set[int] = set()
    if root.get("display") == "block":

        def rows(e: ET.Element, in_table: bool = False) -> None:
            in_table = in_table or e.tag.removeprefix(katexread.NS) == "mtable"
            if (
                not in_table
                and e.tag.removeprefix(katexread.NS) == "mspace"
                and e.get("linebreak") == "newline"
            ):
                row_els.add(id(e))
            for child in e:
                rows(child, in_table)

        rows(root)
    stop_els: set[int] = set()
    tok = _WALK_MARKS.set((row_els, stop_els))
    try:
        _full_stops(root)
        return tuple(brackets(bars(_degrees(_canonical(_walk(root))))))
    finally:
        _WALK_MARKS.reset(tok)


def _full_stops(e: ET.Element) -> None:
    """Mark sentence-ending full stops (before `<mtext>` or ending `<mtext>`) so they never multiply."""
    _, stop_els = _WALK_MARKS.get()
    kids = list(e)
    terms = [k for k in kids if not _blank(k)]
    cell = e.tag.removeprefix(katexread.NS) == "mtd"
    for a, b in zip(terms, terms[1:], strict=False):
        tag = a.tag.removeprefix(katexread.NS)
        if (
            tag in ("mo", "mi", "mn")
            and (a.text or "").rstrip().endswith(".")
            and not len(a)
            and b.tag.removeprefix(katexread.NS) == "mtext"
        ):
            stop_els.add(id(a))
    for k, a in enumerate(kids):
        if (
            a.tag.removeprefix(katexread.NS) == "mtext"
            and not len(a)
            and (a.text or "").rstrip().endswith(".")
            and (k + 1 < len(kids) or cell)
        ):
            stop_els.add(id(a))
    for k in kids:
        _full_stops(k)


def _degrees(xs: list[str]) -> list[str]:
    out: list[str] = []
    for x in xs:
        if x == ")" and out[-2:] == ["^(", "∘"]:
            out[-2:] = ["°"]
        else:
            out.append(x)
    return out


def _canonical(xs: list[str]) -> list[str]:
    """Compose combining negation slashes (`\\not\\in` -> `∉`), move restriction `|` before `_(`,
    collapse three dots to `⋯`, and normalise primes."""
    out: list[str] = []
    for x in xs:
        if (
            out
            and "\u0338" in (out[-1], x)
            and len(neg := unicodedata.normalize("NFC", (x if out[-1] == "\u0338" else out[-1]) + "\u0338"))
            == 1
        ):
            out[-1] = neg
        elif out and out[-1] == "_(" and x == "|":
            out[-1:] = ["|", "_("]
        elif x == "·" and out[-2:] == ["·", "·"]:
            out[-2:] = ["⋯"]
        elif (
            x == "'"
            and out
            and out[-1] == ")"
            and "^(" in out
            and all(t == "'" for t in out[len(out) - 1 - out[::-1].index("^(") + 1 : -1])
        ):
            out[-1:-1] = ["'"]
        elif x == "'" and out and out[-1] != "'" and operand(out[-1]):
            out += ["^(", "'", ")"]
        else:
            out.append(x)
    return out


def _walk(e: ET.Element) -> list[str]:
    tag = e.tag.removeprefix(katexread.NS)
    # Drop bare invisible-operator `<mo>` children that would shift positional MathML child indices;
    # keep empty `<mo>` placeholders (e.g. `\mathbin{}^{2}`).
    kids = [
        k for k in e if not (k.tag.removeprefix(katexread.NS) == "mo" and not len(k) and _invisible(k.text))
    ]
    if tag == "mspace" and id(e) in _WALK_MARKS.get()[0]:
        return [ROW]
    if tag in katexread.SKIP_TAGS:
        return []
    if tag == "semantics":
        return _walk(kids[0]) if kids else []
    if tag in ("mi", "mn", "mo", "mtext", "ms"):
        if tag == "mi" and len(kids) == 1 and _underset_stack(kids[0]):
            base, under = (_walk(k) for k in kids[0][:2])
            return ["binom(", *base, ",", *under, ")"]
        if tag == "mi" and len(kids) == 1 and _overset_ring(kids[0]):
            return ["accent(", "˚", ")(", *_walk(kids[0][0]), ")"]
        if kids:
            return [s for k in kids for s in _walk(k)]
        words = (e.text or "").split() if tag == "mtext" else [e.text or ""]
        return [t for i, w in enumerate(words) for t in [*([SPACE] if i else []), *_leaf(tag, w, e)]]
    if tag == "mfrac":
        num, den = (_walk(k) for k in kids[:2])
        if e.get("linethickness") in ("0", "0px", "0em"):
            return ["binom(", *num, ",", *den, ")"]
        return [*_atom(num), "/", *_atom(den)]
    if tag == "munder" and e.get("accentunder") == "true":
        return ["underaccent(", *_walk(kids[1]), ")(", *_walk(kids[0]), ")"]
    if tag in ("msub", "munder"):
        sub = _walk(kids[1])
        return [*(_operator_base(kids) if sub else _walk(kids[0])), *(["_(", *sub, ")"] if sub else [])]
    if tag in ("msup", "mover"):
        if tag == "mover" and e.get("accent") == "true":
            base, accent = _walk(kids[0]), _walk(kids[1])
            return ["accent(", *_accent(base, accent), ")(", *base, ")"]
        sup = _superscript(kids[1])
        primes, sup = _split_primes(sup) if tag == "msup" else ([], sup)
        inner = kids[0]
        while inner.tag.removeprefix(katexread.NS) == "mrow" and len(inner) == 1:
            inner = inner[0]
        if (
            primes
            and not sup
            and inner.tag.removeprefix(katexread.NS) == "msub"
            and len(inner) == 2
            and (subscript := _walk(inner[1]))
        ):
            return [*_operator_base(list(inner)), "^(", *primes, ")", "_(", *subscript, ")"]
        return [
            *(_operator_base(kids) if sup or primes else _walk(kids[0])),
            *(["^(", *primes, ")"] if primes else []),
            *(["^(", *sup, ")"] if sup else []),
        ]
    if tag in ("msubsup", "munderover"):
        sub, sup = _walk(kids[1]), _superscript(kids[2])
        primes, sup = _split_primes(sup) if tag == "msubsup" else ([], sup)
        return [
            *(_operator_base(kids) if sub or sup or primes else _walk(kids[0])),
            *(["^(", *primes, ")"] if primes else []),
            *(["_(", *sub, ")"] if sub else []),
            *(["^(", *sup, ")"] if sup else []),
        ]
    if tag == "msqrt":
        return ["sqrt(", *[s for k in kids for s in _walk(k)], ")"]
    if tag == "mroot":
        return ["root(", *_walk(kids[1]), ")(", *_walk(kids[0]), ")"]
    if (
        tag == "mtable"
        and e.get("rowspacing") == "0.1em"
        and len(kids) == 2
        and all(len(r) == 1 for r in kids)
    ):
        top, bottom = ([s for cell in row for s in _walk(cell)] for row in kids)
        return ["binom(", *top, ",", *bottom, ")"]
    if tag == "mtable":
        out = []
        for i, row in enumerate(kids):
            if i:
                out.append(ROW)
            cells = [s for cell in row for s in _walk(cell)]
            if cells and set(cells) <= _DOTS | _VDOTS:
                cells = ["⋮" if set(cells) & _VDOTS else "⋯"]
            out += cells
        return out
    return _walk_run(kids)


def _walk_run(kids: list[ET.Element]) -> list[str]:
    """Walk sibling elements, reading `\\surd` + single radicand as `\\sqrt`."""
    out, i = [], 0
    kept = [x for x, k in enumerate(kids) if not _blank(k)]
    where = {x: p for p, x in enumerate(kept)}
    while i < len(kids):
        k = kids[i]
        at = where.get(i, -1)
        nxt = kids[kept[at + 1]] if at >= 0 and at + 1 < len(kept) else None
        after = kids[kept[at + 2]] if at >= 0 and at + 2 < len(kept) else None
        kind = _unscripted(nxt).tag.removeprefix(katexread.NS) if nxt is not None else ""
        if _is_surd(k) and (kind == "mrow" or kind in ("mi", "mn") and not _continues(after)):
            out += ["sqrt(", *_walk(nxt), ")"]
            i = kept[at + 1] + 1
        else:
            out += _walk(k)
            i += 1
    return out


def _unscripted(e: ET.Element) -> ET.Element:
    while e.tag.removeprefix(katexread.NS) in ("msub", "msup", "msubsup") and len(e):
        tag = e.tag.removeprefix(katexread.NS)
        scripts = [
            _superscript(k) if (tag == "msup" or (tag == "msubsup" and n == 2)) else _walk(k)
            for n, k in enumerate(e)
            if n
        ]
        if any(scripts):
            break
        e = e[0]
    return e


def _blank(e: ET.Element) -> bool:
    tag = e.tag.removeprefix(katexread.NS)
    return (tag == "mspace" and id(e) not in _WALK_MARKS.get()[0]) or (
        tag == "mtext" and not len(e) and all(ch in MATH_INVISIBLES or ch.isspace() for ch in e.text or "")
    )


def _is_surd(e: ET.Element) -> bool:
    return e.tag.removeprefix(katexread.NS) == "mi" and not len(e) and (e.text or "") == MATH_ROOTS[0]


def _continues(e: ET.Element | None) -> bool:
    if e is None:
        return False
    tag = e.tag.removeprefix(katexread.NS)
    if tag in ("mi", "mo") and not len(e) and (e.text or "") in {".", ",", ";", ":"}:
        return False
    return tag != "mo" or (e.text or "") in {"(", "[", "{", "⟨", "|", "⌊", "⌈", "‖"}


def _overset_ring(e: ET.Element) -> bool:
    return (
        e.tag.removeprefix(katexread.NS) == "mover"
        and len(e) == 2
        and e.get("accent") != "true"
        and _walk(e[1]) == ["∘"]
    )


def _underset_stack(e: ET.Element) -> bool:
    if e.tag.removeprefix(katexread.NS) != "munder" or len(e) != 2 or e.get("accentunder") == "true":
        return False
    if any(_invisible(t.text) for t in e[0].iter()):
        return False
    base = _walk(e[0])
    return bool(base) and base[0] not in BIG_OPERATORS and base[0] not in MATH_BIG_OPERATORS


def _atom(xs: list[str]) -> list[str]:
    if len(xs) == 1 and xs[0][-1:].isalnum() or xs and all(x.isdigit() or x == "·" for x in xs):
        return xs
    if xs[:1] == ["("] and xs[-1:] == [")"]:
        depth = 0
        for i, x in enumerate(xs):
            depth += (x == "(") - (x == ")")
            if not depth and i < len(xs) - 1:
                break
        else:
            return xs
    return ["(", *xs, ")"]


def _superscript(e: ET.Element) -> list[str]:
    return transpose(_walk(e))


def _split_primes(sup: list[str]) -> tuple[list[str], list[str]]:
    n = 0
    while n < len(sup) and sup[n] == "'":
        n += 1
    return sup[:n], sup[n:]


def _operator_base(kids: list[ET.Element]) -> list[str]:
    base = _walk(kids[0])
    if len(base) != 1:
        return base
    if base[0] in BIG_OPERATORS:
        return [BIG_OPERATORS[base[0]]]
    if base[0] in ("Σ", "∑", "Π", "∏") and any(t in LIMIT_RELATIONS for t in _canonical(_walk(kids[1]))):
        return [{"∑": "Σ", "∏": "Π"}.get(base[0], base[0])]
    return base


def _accent(base: list[str], accent: list[str]) -> list[str]:
    if len(base) == 1:
        if accent == ["‾"]:
            return ["ˉ"]
        if accent == ["→"] and base[0].split(":")[-1].isalpha():
            return ["⃗"]
    return accent


def _leaf(tag: str, text: str, e: ET.Element) -> list[str]:
    if tag == "mo" and e.get("fence") == "true":
        text = {"<": "⟨", ">": "⟩"}.get(text, text)
    text = "".join(ch for ch in text if ch not in MATH_INVISIBLES and not ch.isspace()).translate(ALIASES)
    text = text.translate(MATH_ALIASES)
    text = VULGAR_RE.sub(lambda m: unicodedata.normalize("NFKD", m[0]), text)
    text = text.translate(fold.FRACTION_SLASH)
    text = text.replace("″", "''").replace("‴", "'''").replace("∬", "∫∫").replace("∭", "∫∫∫")
    text = text.replace(".", "·")
    font = e.get("mathvariant")
    out = []
    for ch in text:
        name = unicodedata.name(ch, "")
        style = next(
            (
                v
                for k, v in (("DOUBLE-STRUCK", "double-struck"), ("SCRIPT", "script"), ("FRAKTUR", "fraktur"))
                if k in name
            ),
            None,
        )
        normalized = unicodedata.normalize("NFKC", ch) if name.startswith("MATHEMATICAL ") else ch
        kept = _KEPT_FONTS.get(font) or style
        unit = _UNIT_ROLES.get() and not kept and (tag == "mtext" or font == "normal")
        out += [f"{kept}:{c}" if kept else Unit(c) if unit and c.isalpha() else c for c in normalized]
    if id(e) in _WALK_MARKS.get()[1] and out[-1:] == ["·"]:
        out[-1] = STOP
    return out


def _invisible(s: str | None) -> bool:
    return (
        bool(s)
        and any(ch in MATH_INVISIBLES for ch in s)
        and all(ch in MATH_INVISIBLES or ch.isspace() for ch in s)
    )
