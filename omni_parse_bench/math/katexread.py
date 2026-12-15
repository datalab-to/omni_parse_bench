"""The one LaTeX reader: KaTeX (0.16.22 via vendored `_pykatex`), cached per span.

Every LaTeX consumer — equation symbols (`eq_symbols.py`), text projection (`mathread.py`),
format marks (`reading/reader/texmarks.py`), and script/plain classifiers — reads from this cached tree.
"""

import functools
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from omni_parse_bench.math import _pykatex, tex_prepass
from omni_parse_bench.math.tex_prepass import MAX_NESTING, too_deep
from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    GROUP_SPACES,
    MATH_BIG_OPERATORS,
    MATH_INVISIBLES,
    MATH_LARGE_OPERATORS,
    MATH_MARK_CHARS,
    MATH_ROOTS,
    MINUS_SIGNS,
    PER_MILLE,
    SIGN_SCRIPT_FORMS,
    SUBSCRIPT_DIGITS,
    SUPERSCRIPT_DIGITS,
    UNDERLINE_BARS,
)

KATEX = Path(__file__).parent / "katex" / "katex.js"  # KaTeX 0.16.22, MIT
NS = "{http://www.w3.org/1998/Math/MathML}"
SKIP_TAGS = frozenset({"annotation", "annotation-xml", "mspace", "mphantom", "none", "mprescripts"})
STACK_KB = 1024
TIME_MS = 5000
MEMORY_MB = 256

_LETTERLIKE = {"ℂ": "C", "ℍ": "H", "ℕ": "N", "ℙ": "P", "ℚ": "Q", "ℝ": "R", "ℤ": "Z"}
_UNDERLINE_BARS = frozenset(UNDERLINE_BARS)
_OVER_ACCENTS = {
    "ˉ": "\u0304",
    "‾": "\u0304",
    "¯": "\u0304",
    "\u0304": "\u0304",
    "^": "\u0302",
    "ˆ": "\u0302",
    "\u0302": "\u0302",
    "~": "\u0303",
    "˜": "\u0303",
    "\u0303": "\u0303",
    "˙": "\u0307",
    "\u0307": "\u0307",
    "¨": "\u0308",
    "\u0308": "\u0308",
    "´": "\u0301",
    "\u0301": "\u0301",
    "`": "\u0300",
    "\u0300": "\u0300",
    "ˇ": "\u030c",
    "\u030c": "\u030c",
    "˘": "\u0306",
    "\u0306": "\u0306",
}
_MATHIT_COLOR = "crimson"
_COMMON_ALIASES = {
    "∘": "°",
    "−": "-",
    "∗": "*",
    "⋅": "·",
    "∣": "|",
    "\u2005": "",
    "\u200a": "",
}
_TEXT_ALIASES = str.maketrans({**_COMMON_ALIASES, "⊠": "☒", "■": "☒", "\\": "∖", "\u00a0": " "})
_MARKS_ALIASES = str.maketrans(_COMMON_ALIASES)
_GLYPH_SCRIPT_RE = re.compile(
    rf"^(?:[{re.escape(MINUS_SIGNS)}]?\d{{1,3}}|\d{{1,2}}[{re.escape(ARITHMETIC_SIGNS)}])$"
)
_SUP_GLYPHS = str.maketrans(
    "-+0123456789", SIGN_SCRIPT_FORMS["-"][0] + SIGN_SCRIPT_FORMS["+"][0] + SUPERSCRIPT_DIGITS
)
_SUB_GLYPHS = str.maketrans(
    "-+0123456789", SIGN_SCRIPT_FORMS["-"][1] + SIGN_SCRIPT_FORMS["+"][1] + SUBSCRIPT_DIGITS
)
_UNDEFINED = re.compile(r"Undefined control sequence: (\\[A-Za-z]+)")
_MAX_UNDEFINED = 5
_UNSAFE_FOR_SIMPLE_MARKS = frozenset({"mfrac", "msqrt", "mroot", "mover", "mtable"})
_MATH_MARK_RE = re.compile(f"[{re.escape(MATH_MARK_CHARS)}]")
_NON_PLAIN_MML = frozenset(
    {"msqrt", "mroot", "mover", "munder", "munderover", "mtable", "menclose", "mmultiscripts"}
)
_BIG_OP_TEXT = frozenset(MATH_BIG_OPERATORS + MATH_LARGE_OPERATORS)

__all__ = [
    "KATEX",
    "MAX_NESTING",
    "MEMORY_MB",
    "NS",
    "SKIP_TAGS",
    "STACK_KB",
    "TIME_MS",
    "KaTeX",
    "MathRuntimeError",
    "is_letter_exponent",
    "is_lowered_digits",
    "is_plain_text",
    "is_raised_digits",
    "is_raised_math_run",
    "parse_equation_mathml",
    "parse_equation_recovered",
    "parse_mathml",
    "parse_raw_mathml",
    "raised_digits_only",
    "raised_math_base_len",
    "runtime",
    "script_shape",
    "to_mark_runs",
    "to_text",
    "too_deep",
]


class MathRuntimeError(RuntimeError):
    """The math runtime (quickjs-ng / KaTeX bundle) cannot start — an environment error, never a verdict."""


class KaTeX:
    """Thread-local QuickJS KaTeX renderer with per-call time, memory, and stack limits."""

    def __init__(self) -> None:
        self.limits = _pykatex.Limits(time_limit_ms=TIME_MS, memory_limit_mb=MEMORY_MB, max_stack_kb=STACK_KB)
        macros = {
            ch: "\\TextOrMath{" + letter + "}{\\mathbb{" + letter + "}}" for ch, letter in _LETTERLIKE.items()
        }
        macros.update(
            {
                "\\mbox": "\\text",
                "\\mathds": "\\mathbb",
                "\\permil": PER_MILLE,
                "\\textperthousand": PER_MILLE,
                "\\st": "\\sout",
                "\\angstrom": "Å",
                "\\ce": "#1",
                "\\mathit": "\\textcolor{" + _MATHIT_COLOR + "}{#1}",
            }
        )
        self.macros = {
            "\\coloneq": "\\coloneqq",
            "\\Coloneq": "\\Coloneqq",
            "\u00b7": "\\TextOrMath{$\\cdotp$}{\\cdotp}",
            **macros,
        }

    def render(self, tex: str, display: bool) -> dict:
        if too_deep(tex):
            return {"error": "nested too deeply"}
        try:
            return {
                "mathml": _pykatex.render(
                    tex,
                    output="mathml",
                    display_mode=display,
                    strict="ignore",
                    throw_on_error=True,
                    trust=False,
                    macros=self.macros,
                    katex_js=KATEX,
                    limits=self.limits,
                )
            }
        except (ImportError, _pykatex.BundleError, OSError) as e:
            raise MathRuntimeError(f"the math runtime cannot start: {e}") from e
        except Exception as e:
            return {"error": str(e)[:300]}

    def mathml(self, tex: str, display: bool) -> str | None:
        # Raw `%` is a printed sign unless escaping it breaks otherwise valid TeX.
        escaped = re.sub(r"(?<!\\)((?:\\\\)*)%", lambda m: m[1] + r"\%", tex)
        if escaped != tex and (mathml := self.render(escaped, display).get("mathml")):
            return mathml
        return self.render(tex, display).get("mathml")


@functools.lru_cache(maxsize=1)
def runtime() -> KaTeX:
    """Return the process-wide `KaTeX` instance, raising `MathRuntimeError` if `quickjs` is missing."""
    if not _runtime_present():
        raise MathRuntimeError(
            "the math runtime is missing: install quickjs-ng (a dependency of omni-parse-bench; an install "
            "with --no-deps leaves it out). No LaTeX can be read or scored without it."
        )
    return KaTeX()


@functools.lru_cache(maxsize=16384)
def parse_mathml(tex: str, display: bool = False) -> ET.Element | None:
    """Cached read-only KaTeX `<math>` ElementTree for `tex`, or None when KaTeX cannot render it."""
    tex = tex_prepass.strip_cfrac_align(tex_prepass.text_groups_with_scripts(tex))
    raw = runtime().mathml(tex, display)
    if not raw and not display and ("\\begin{" in tex or "\\tag" in tex or "\\eqno" in tex):
        raw = runtime().mathml(tex, True)
    return parse_raw_mathml(raw) if raw else None


def parse_raw_mathml(mathml: str) -> ET.Element | None:
    """Parse a raw MathML string into its `<math>` ElementTree node, or None on parse/recursion error."""
    try:
        root = ET.fromstring(mathml.strip())
    except (ET.ParseError, RecursionError):
        return None
    if root.tag == f"{NS}math" or root.tag == "math":
        return root
    return root.find(f".//{NS}math")


@functools.lru_cache(maxsize=65536)
def parse_equation_mathml(
    tex: str, display: bool = False, *, legacy: bool = False, raw_render: bool = False
) -> ET.Element | None:
    """Cached KaTeX `<math>` ElementTree for an equation span."""
    if raw_render:
        raw = runtime().render(tex, display).get("mathml")
    elif legacy:
        raw = (
            runtime().render(tex, display).get("mathml") if "%" not in tex else runtime().mathml(tex, display)
        )
    else:
        raw = runtime().mathml(tex_prepass.prepare_equation(tex), display)
    return parse_raw_mathml(raw) if raw else None


def parse_equation_recovered(tex: str, display: bool = False, *, legacy: bool = False) -> ET.Element | None:
    """Parse an equation span, stripping up to `_MAX_UNDEFINED` unknown control sequences if KaTeX
    rejects them."""
    tex = tex_prepass.untag(tex)
    for _ in range(_MAX_UNDEFINED):
        el = parse_equation_mathml(tex, display, legacy=legacy)
        if el is not None:
            return el
        err = runtime().render(tex, display).get("error", "")
        if not (m := _UNDEFINED.search(err)):
            break
        tex = re.sub(re.escape(m[1]) + r"(?![A-Za-z])", " ", tex)
    return None


@functools.lru_cache(maxsize=16384)
def to_text(
    tex: str, display: bool = False, keep_blanks: bool = False, glyph_scripts: bool = False
) -> str | None:
    """Plain-text projection of `tex` from the cached KaTeX MathML tree, or None if KaTeX rejects `tex`."""
    fed = tex_prepass.preserve_spaces(tex, keep_blanks)
    math_el = parse_mathml(fed, display)
    if math_el is None and fed != tex:
        math_el = parse_mathml(tex, display)
    return None if math_el is None else _mml_text(math_el, glyph_scripts=glyph_scripts, src=tex)


def to_mark_runs(
    tex: str, base_fmt: frozenset[str], from_maths_flag: str
) -> list[tuple[str, frozenset[str]]] | None:
    """Format-mark `(text, marks)` runs of `tex` from the cached KaTeX MathML tree, or None for
    unparseable, non-simple, or unmarked spans."""
    math_el = parse_mathml(tex, False)
    if math_el is None:
        return None
    out: list[tuple[str, frozenset[str]]] = []
    marked = False

    def walk(el: ET.Element, cur: frozenset[str], in_script: bool) -> bool:
        nonlocal marked
        tag = el.tag.removeprefix(NS)
        if tag in SKIP_TAGS:
            return True
        if tag in _UNSAFE_FOR_SIMPLE_MARKS:
            return False
        if tag in ("msub", "msup", "msubsup"):
            if in_script:
                return False
            kids = _visible_kids(el)
            if tag == "msub" and len(kids) == 2:
                if not walk(kids[0], cur, False):
                    return False
                before = len(out)
                if not walk(kids[1], cur | {"sub", from_maths_flag}, True) or len(out) == before:
                    return False
                marked = True
                return True
            if tag == "msup" and len(kids) == 2:
                if not walk(kids[0], cur, False):
                    return False
                before = len(out)
                if not walk(kids[1], cur | {"sup", from_maths_flag}, True) or len(out) == before:
                    return False
                marked = True
                return True
            if tag == "msubsup" and len(kids) == 3:
                if not walk(kids[0], cur, False):
                    return False
                b1 = len(out)
                if not walk(kids[1], cur | {"sub", from_maths_flag}, True) or len(out) == b1:
                    return False
                b2 = len(out)
                if not walk(kids[2], cur | {"sup", from_maths_flag}, True) or len(out) == b2:
                    return False
                marked = True
                return True
            return False
        if tag == "munder":
            kids = list(el)
            if len(kids) == 2 and _mml_text(kids[1]) in _UNDERLINE_BARS:
                marked = True
                return walk(kids[0], cur | {"underline"}, in_script)
            return False
        if tag == "menclose" and "horizontalstrike" in el.attrib.get("notation", ""):
            marked = True
            cur = cur | {"strike"}
        if tag == "mstyle" and el.attrib.get("mathcolor") == _MATHIT_COLOR:
            marked = True
            cur = cur | {"italic"}
        mv = el.attrib.get("mathvariant", "")
        if mv == "bold":
            marked, cur = True, cur | {"bold"}
        elif mv == "italic":
            marked, cur = True, cur | {"italic"}
        elif mv == "bold-italic":
            marked = True
            cur = cur | ({"bold", "italic"} if tag == "mtext" else {"bold"})
        if el.text and (t := "".join(_clean_text(el.text, _MARKS_ALIASES).split())):
            out.append((t, cur))
        for c in el:
            if not walk(c, cur, in_script):
                return False
            if c.tail and (t := "".join(_clean_text(c.tail, _MARKS_ALIASES).split())):
                out.append((t, cur))
        return True

    if not walk(math_el, base_fmt, False) or not marked:
        return None
    merged: list[tuple[str, frozenset[str]]] = []
    for text, mk in out:
        if merged and merged[-1][1] == mk:
            merged[-1] = (merged[-1][0] + text, mk)
        else:
            merged.append((text, mk))
    return merged


@functools.lru_cache(maxsize=16384)
def script_shape(src: str) -> tuple[str, str, str] | None:
    """When `src` is a single `<msup>` or `<msub>` MathML node, return `(kind, base_text, script_text)`."""
    body = src.strip()
    if (body.startswith("$$") and body.endswith("$$") and len(body) >= 4) or (
        body.startswith(("\\(", "\\[")) and body.endswith(("\\)", "\\]")) and len(body) >= 4
    ):
        body = body[2:-2]
    elif body.startswith("$") and body.endswith("$") and len(body) >= 2:
        body = body[1:-1]
    body = body.strip()
    if not body:
        return None
    el = parse_mathml(body, False)
    if el is None:
        return None
    while True:
        kids = [c for c in el if c.tag.removeprefix(NS) not in SKIP_TAGS]
        tag = el.tag.removeprefix(NS)
        if tag in ("math", "semantics", "mrow") and len(kids) == 1:
            el = kids[0]
            continue
        break
    tag = el.tag.removeprefix(NS)
    if tag not in ("msup", "msub"):
        return None
    kids = [c for c in _visible_kids(el) if c.tag.removeprefix(NS) not in SKIP_TAGS]
    if len(kids) != 2:
        return None
    return ("sup" if tag == "msup" else "sub"), _mml_text(kids[0]).strip(), _mml_text(kids[1]).strip()


def is_raised_math_run(src: str) -> bool:
    """Whether `src` is a standalone non-digit raised or lowered math run (`$_{x}$`, `$^{x}$`)."""
    shape = script_shape(src)
    return (
        shape is not None
        and not shape[1]
        and bool(shape[2])
        and not shape[2][0].isdigit()
        and shape[2][0] != "-"
    )


def raised_math_base_len(src: str) -> int:
    """Length of the rendered base when `src` is a base + non-digit script (`$p_{H_2}$`), else 0."""
    shape = script_shape(src)
    if shape is None or not shape[1] or not shape[2] or shape[2][0].isdigit() or shape[2][0] == "-":
        return 0
    return len(shape[1])


def is_letter_exponent(src: str) -> bool:
    """Whether `src` is a single letter with a 1-to-3 ASCII digit superscript (`$x^2$`, `$\\alpha^{12}$`)."""
    shape = script_shape(src)
    return (
        shape is not None
        and shape[0] == "sup"
        and len(shape[1]) == 1
        and shape[1].isalpha()
        and shape[2].isascii()
        and shape[2].isdigit()
        and 1 <= len(shape[2]) <= 3
    )


def raised_digits_only(src: str, max_digits: int = 3) -> str | None:
    """The digits when `src` is a lone raised digit run (`$^1$`, `${}^1$`) of <= `max_digits`, else None."""
    shape = script_shape(src)
    if (
        shape is not None
        and shape[0] == "sup"
        and not shape[1]
        and shape[2].isascii()
        and shape[2].isdigit()
        and 1 <= len(shape[2]) <= max_digits
    ):
        return shape[2]
    return None


def is_raised_digits(src: str) -> bool:
    """Whether `src` is a standalone raised 1-to-2 digit (optionally signed) exponent (`$^2$`, `$^{-1}$`)."""
    shape = script_shape(src)
    if shape is None or shape[0] != "sup" or shape[1]:
        return False
    s = shape[2][1:] if shape[2][:1] == "-" else shape[2]
    return s.isascii() and s.isdigit() and 1 <= len(s) <= 2


def is_lowered_digits(src: str) -> bool:
    """Whether `src` is a standalone lowered digit run (`$_2$`, `\\(_{12}\\)`)."""
    shape = script_shape(src)
    return (
        shape is not None and shape[0] == "sub" and not shape[1] and shape[2].isascii() and shape[2].isdigit()
    )


@functools.lru_cache(maxsize=4096)
def is_plain_text(latex: str) -> bool:
    """Whether plain text writes `latex` without loss of structure, decided from the KaTeX MathML tree."""
    if not latex or not _MATH_MARK_RE.search(latex):
        return False
    el = parse_mathml(latex, False)
    if el is None or not _mml_is_plain(el):
        return False
    return len("".join(_mml_text(el).split())) >= 2


# ------------------------------------------------------------------------------------------ helpers


@functools.lru_cache(maxsize=1)
def _runtime_present() -> bool:
    return importlib.util.find_spec("quickjs") is not None


def _visible_kids(el: ET.Element) -> list[ET.Element]:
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


def _clean_text(s: str, table: dict[int, str | int | None]) -> str:
    if not s:
        return ""
    s = s.translate(table)
    if any(c in MATH_INVISIBLES for c in s):
        s = "".join(c for c in s if c not in MATH_INVISIBLES)
    return s


def _script_glyph(s: str, table: dict[int, int]) -> str:
    return s.translate(table) if _GLYPH_SCRIPT_RE.fullmatch(s) else s


def _mml_text(el: ET.Element, glyph_scripts: bool = False, src: str = "") -> str:
    tag = el.tag.removeprefix(NS)
    if tag in SKIP_TAGS:
        return ""
    if tag in ("msub", "msup", "msubsup"):
        kids = _visible_kids(el)
        if tag == "msub" and len(kids) == 2:
            sub = _mml_text(kids[1], glyph_scripts, src)
            return _mml_text(kids[0], glyph_scripts, src) + (
                _script_glyph(sub, _SUB_GLYPHS) if glyph_scripts else sub
            )
        if tag == "msup" and len(kids) == 2:
            sup = _mml_text(kids[1], glyph_scripts, src)
            return _mml_text(kids[0], glyph_scripts, src) + (
                _script_glyph(sup, _SUP_GLYPHS) if glyph_scripts else sup
            )
        if tag == "msubsup" and len(kids) == 3:
            base = _mml_text(kids[0], glyph_scripts, src)
            sub = _mml_text(kids[1], glyph_scripts, src)
            sup = _mml_text(kids[2], glyph_scripts, src)
            sub_s = _script_glyph(sub, _SUB_GLYPHS) if glyph_scripts else sub
            sup_s = _script_glyph(sup, _SUP_GLYPHS) if glyph_scripts else sup
            if src and base and re.search(re.escape(base[-1]) + r"\s*\^", src):
                return base + sup_s + sub_s
            return base + sub_s + sup_s
    if tag == "mfrac":
        kids = list(el)
        if len(kids) == 2:
            return f"{_mml_text(kids[0], glyph_scripts, src)}/{_mml_text(kids[1], glyph_scripts, src)}"
    if tag == "msqrt":
        inner = "".join(_mml_text(c, glyph_scripts, src) for c in el)
        return f"{MATH_ROOTS[0]}{inner}" if len(inner) == 1 else f"{MATH_ROOTS[0]}({inner})"
    if tag == "mroot":
        kids = list(el)
        if len(kids) == 2:
            base, idx = _mml_text(kids[0], glyph_scripts, src), _mml_text(kids[1], glyph_scripts, src)
            sym = {"3": MATH_ROOTS[1], "4": MATH_ROOTS[2]}.get(idx, MATH_ROOTS[0])
            return f"{sym}{base}" if len(base) == 1 else f"{sym}({base})"
    if tag == "mover":
        kids = list(el)
        if len(kids) == 2:
            base, over = _mml_text(kids[0], glyph_scripts, src), _mml_text(kids[1], glyph_scripts, src)
            if (comb := _OVER_ACCENTS.get(over)) is not None and len(base) == 1:
                return base + comb
            return base
    if tag == "munder":
        kids = list(el)
        if len(kids) == 2:
            base, under = _mml_text(kids[0], glyph_scripts, src), _mml_text(kids[1], glyph_scripts, src)
            return base if under in _UNDERLINE_BARS else base + under
    if tag == "menclose" and el.attrib.get("notation") == "box":
        inner = "".join(_mml_text(c, glyph_scripts, src) for c in el).strip()
        return "☒" if inner == "×" else inner
    if tag == "mtable":
        rows = [_mml_text(r, glyph_scripts, src) for r in el]
        return "\n".join(r for r in rows if r)
    if tag == "mtr":
        cells = [_mml_text(c, glyph_scripts, src) for c in el]
        return " ".join(c for c in cells if c)
    parts: list[str] = []
    if el.text:
        parts.append(_clean_text(el.text, _TEXT_ALIASES))
    for c in el:
        piece = _mml_text(c, glyph_scripts, src)
        inner = c[0] if c.tag.removeprefix(NS) == "mstyle" and len(c) == 1 else c  # `\dfrac` wraps its mfrac
        if inner.tag.removeprefix(NS) == "mfrac" and piece[:1].isdigit():
            head = "".join(parts).rstrip(GROUP_SPACES)
            if head[-1:].isdigit():  # `1\frac{1}{2}`, `1\,\frac{1}{2}`: the mixed number, not `11/2` (P22)
                parts[:] = [head, " "]
        parts.append(piece)
        if c.tail:
            parts.append(_clean_text(c.tail, _TEXT_ALIASES))
    return "".join(parts)


def _mml_is_plain(el: ET.Element, in_script: bool = False) -> bool:
    tag = el.tag.removeprefix(NS)
    if tag in SKIP_TAGS:
        return True
    if tag in _NON_PLAIN_MML:
        if tag in ("munder", "munderover"):
            kids = [c for c in el if c.tag.removeprefix(NS) not in SKIP_TAGS]
            if kids and _mml_text(kids[0]).strip() in _BIG_OP_TEXT:
                return all(_mml_is_plain(k, in_script=True) for k in kids[1:])
        return False
    mv = el.attrib.get("mathvariant", "")
    if mv and mv not in ("normal", "italic"):
        return False
    if _MATHIT_COLOR in (el.attrib.get("style") or ""):
        return False
    if tag == "mfrac":
        return not in_script and all(_mml_is_plain(c, in_script=False) for c in el)
    if tag in ("msup", "msub", "msubsup"):
        if in_script:
            return False
        kids = [c for c in el if c.tag.removeprefix(NS) not in SKIP_TAGS]
        return (
            bool(kids)
            and _mml_is_plain(kids[0], in_script=False)
            and all(_mml_is_plain(k, in_script=True) for k in kids[1:])
        )
    if not in_script and tag == "mo" and (el.text or "").strip() in ("⊤", "⊺"):
        return False
    return all(_mml_is_plain(c, in_script=in_script) for c in el)
