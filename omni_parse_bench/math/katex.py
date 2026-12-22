"""The KaTeX engine (0.16.22 via vendored `_pykatex`) and the cached MathML tree of a span, with its spacing
elements settled: the one parse every LaTeX reading starts from."""

import functools
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

from omni_parse_bench.math import _pykatex, mathspans, tex_prepass
from omni_parse_bench.math.tex_prepass import too_deep
from omni_parse_bench.reading import caps
from omni_parse_bench.reading.classes import (
    LATEX_DISPLAY_MARKERS,
    ANGSTROM_SIGN,
    COLON_EQUALS,
    EQUALS_COLON,
    CHECKED_KEY,
    DOUBLE_PRIME,
    INTEGRAL,
    MATH_INVISIBLES,
    MATH_LETTERLIKE_MAP,
    MATH_NEGATIVE_SPACE_MARK,
    MATH_SPACE_EM,
    MATH_SPACE_WRITTEN,
    MATHML_SIMPLE_EXPR_WRAPPER_TAGS,
    MIDDLE_DOT,
    NARY_PRODUCT,
    NARY_SUM,
    PER_MILLE_SIGN,
    PRIME,
    TRIPLE_PRIME,
)
from omni_parse_bench.math.mml import (
    NS,
    SCRIPTED,
    em_of,
    is_math_space,
    script_tag,
    space_of,
)


KATEX = Path(__file__).parent / "katex" / "katex.js"  # KaTeX 0.16.22, MIT


_LETTERLIKE = MATH_LETTERLIKE_MAP


class MathRuntimeError(RuntimeError):
    """The math runtime (quickjs-ng / KaTeX bundle) cannot start — an environment error, never a verdict."""


class KaTeX:
    """Thread-local QuickJS KaTeX renderer with per-call time, memory, and stack limits."""

    def __init__(self) -> None:
        self.limits = _pykatex.Limits(
            time_limit_ms=caps.TIME_MS, memory_limit_mb=caps.MEMORY_MB, max_stack_kb=caps.STACK_KB
        )
        macros = {
            ch: "\\TextOrMath{" + letter + "}{\\mathbb{" + letter + "}}" for ch, letter in _LETTERLIKE.items()
        }
        macros.update(
            {
                # the Unicode primes are the LaTeX ones: a prime after a subscript sets on the base (`L_i′`)
                PRIME: "'",
                DOUBLE_PRIME: "''",
                TRIPLE_PRIME: "'''",
                "\\mbox": "\\text",
                # an equation's label and numbering switches draw nothing
                "\\label": "\\phantom{#1}",
                # `\\eqno` introduces the equation's number, as a leader does
                "\\eqno": "\\ldots",
                "\\notag": "",
                "\\nonumber": "",
                "\\mathds": "\\mathbb",
                "\\permil": PER_MILLE_SIGN,
                "\\textperthousand": PER_MILLE_SIGN,
                "\\st": "\\sout",
                # a circle drawn around an option selects it: the option, then its checked box
                "\\circled": "\\text{#1}\\ \\text{" + CHECKED_KEY + "}",
                "\\textcircled": "\\text{#1}\\ \\text{" + CHECKED_KEY + "}",
                "\\angstrom": ANGSTROM_SIGN,
                # a defining colon-equals is its two signs, as a page writes it (`:=`), and the reverse `=:`;
                # `\\coloneq` stays the mathtools `:−` and `\\eqcolon` its reverse
                "\\coloneqq": ":=",
                "\\colonequals": ":=",
                COLON_EQUALS: ":=",
                "\\eqqcolon": "=:",
                "\\equalscolon": "=:",
                EQUALS_COLON: "=:",
            }
        )
        self.macros = {
            MIDDLE_DOT: '\\TextOrMath{\\char"B7\\relax}{\\mathbin{\\char"B7\\relax}}',
            # the Unicode big operators are the LaTeX ones
            NARY_SUM: "\\sum ",
            NARY_PRODUCT: "\\prod ",
            INTEGRAL: "\\int ",
            **macros,
        }

    def render(self, tex: str, display: bool) -> dict:
        if len(tex) > caps.MAX_SPAN_CHARS:
            return {"error": "too long"}
        if too_deep(tex):
            return {"error": "nested too deeply"}
        try:
            out = _pykatex.render(
                tex,
                output="mathml",
                display_mode=display,
                strict="ignore",
                throw_on_error=False,
                trust=False,
                macros=self.macros,
                katex_js=KATEX,
                limits=self.limits,
            )
            return {"mathml": out} if "<math" in out else {"error": out[:300]}
        except (ImportError, _pykatex.BundleError, OSError) as e:
            raise MathRuntimeError(f"the math runtime cannot start: {e}") from e
        except Exception as e:
            return {"error": str(e)[:300]}

    def mathml_with_error(self, tex: str, display: bool) -> tuple[str | None, str]:
        # Raw `%` is a printed sign: escape once.
        res = self.render(mathspans.escape_raw_percent(tex), display)
        return res.get("mathml"), res.get("error", "")

    def mathml(self, tex: str, display: bool) -> str | None:
        return self.mathml_with_error(tex, display)[0]


@functools.lru_cache(maxsize=1)
def runtime() -> KaTeX:
    """Return the process-wide `KaTeX` instance, raising `MathRuntimeError` if `quickjs` is missing."""
    if not _runtime_present():
        raise MathRuntimeError(
            "the math runtime is missing: install quickjs-ng (a dependency of omni-parse-bench; an install "
            "with --no-deps leaves it out). No LaTeX can be read or scored without it."
        )
    return KaTeX()


@functools.lru_cache(maxsize=65536)
def _parse_mathml_cached(tex: str, display: bool = False) -> tuple[ET.Element | None, str]:
    """The one cached KaTeX parse entry point returning `(math_el, error)`. A span whose source holds what
    only a display equation draws (an environment, an equation number, a line break) is read as a display
    equation whatever its delimiters: the span draws the same equation either way (A2), and claim and page
    read the same source the same way (A1)."""
    if len(tex) > caps.MAX_SPAN_CHARS:
        return None, ""
    display = display or any(mark in tex for mark in LATEX_DISPLAY_MARKERS)
    fed = tex_prepass.without_column_spacing(tex_prepass.unicode_forms(tex))
    raw, err = runtime().mathml_with_error(fed, display)
    if not raw:
        return None, err
    return parse_raw_mathml(raw), err


@functools.lru_cache(maxsize=16384)
def parse_mathml(tex: str, display: bool = False) -> ET.Element | None:
    """Cached read-only KaTeX `<math>` ElementTree for `tex`, or None when KaTeX cannot render it."""
    return _parse_mathml_cached(tex, display)[0]


def parse_raw_mathml(mathml: str) -> ET.Element | None:
    """Parse a raw MathML string into its `<math>` ElementTree node, or None on parse/recursion error."""
    try:
        root = ET.fromstring(mathml.strip())
    except (ET.ParseError, RecursionError):
        return None
    math = root if root.tag in (f"{NS}math", "math") else root.find(f".//{NS}math")
    if math is not None:
        _settle_spacing_elements(math)
    return math


def _space_em(el: ET.Element) -> float:
    """The signed width a spacing element draws, in em: `\\!` is a kern of `-3mu`, and spacing commands that
    stand together draw one gap of the sum of their widths."""
    if el.tag.removeprefix(NS) == "mspace":
        return em_of(el.get("width", "0"))
    text = "".join(el.itertext())
    width = sum(MATH_SPACE_EM.get(c, 0.0) for c in text)
    if MATH_NEGATIVE_SPACE_MARK in text and not any(
        c in MATH_INVISIBLES and c != MATH_NEGATIVE_SPACE_MARK for c in text
    ):
        return -width  # (a negative kern: KaTeX writes `\!` as the thin space and a mark)
    return 0.0 if any(c in MATH_INVISIBLES for c in text) else width


def _merged_space(run: list[ET.Element]) -> ET.Element:
    """One spacing element for the commands that stand together: their widths added."""
    if len(run) == 1:
        return run[0]
    total = sum(_space_em(k) for k in run)
    merged = ET.Element(f"{NS}mtext")
    # (written as the characters KaTeX writes: a quad, a `\\;` and a `\\,`)
    merged.text = "" if total <= 0 else MATH_SPACE_WRITTEN[space_of(total)]
    merged.tail = run[-1].tail
    return merged


def _splice_edge_spaces(row: ET.Element) -> None:
    """A group in a row that starts or ends with a spacing command lays that space between its neighbours
    (the braces draw nothing: `2^2{\\;2}` is `2^2\\;2`)."""
    for el in list(row):
        if el.tag.removeprefix(NS) != "mrow" or not len(el) or el.text:
            continue
        kids = list(el)
        if (is_math_space(kids[0]) or is_math_space(kids[-1])) and not any(
            k.tag.removeprefix(NS) == "mtext" and not is_math_space(k) for k in kids
        ):
            at = list(row).index(el)
            kids[-1].tail = el.tail
            row.remove(el)
            for off, k in enumerate(kids):
                row.insert(at + off, k)


def _settle_spacing_elements(root: ET.Element) -> None:
    """What TeX draws of the spacing commands of a row (laws: a spacing command draws nothing): the commands
    that stand together are one space, of their widths added (a negative one adds nothing), and the spacing
    at the edge of a row or a root is no space of it; a group left holding one element is that element."""
    up = {child: parent for parent in root.iter() for child in parent}
    for parent in list(root.iter()):
        kids = list(parent)
        if not kids or not any(is_math_space(k) for k in kids):
            continue
        holder = up.get(parent)
        edge = (
            parent.tag.removeprefix(NS) == "msqrt"
            or (
                parent.tag.removeprefix(NS) == "mrow"
                and holder is not None
                and (
                    holder.tag.removeprefix(NS) in MATHML_SIMPLE_EXPR_WRAPPER_TAGS
                    or script_tag(holder) in SCRIPTED
                    or holder.tag.removeprefix(NS) == "mfrac"
                )
            )
        ) and not any(
            k.tag.removeprefix(NS) == "mtext" and not is_math_space(k) for k in kids
        )  # (the blank at the end of a text group is the group's)
        run: list[ET.Element] = []
        out: list[ET.Element] = []
        for k in [*kids, None]:
            if k is not None and is_math_space(k):
                run.append(k)
                continue
            if run:
                between_texts = (
                    out
                    and k is not None
                    and out[-1].tag.removeprefix(NS) == "mtext"
                    and k.tag.removeprefix(NS) == "mtext"
                )
                # (the blank between two text groups is a word blank, not a spacing command)
                out.extend(run if between_texts else [_merged_space(run)])
                run = []
            if k is not None:
                out.append(k)
        while edge and out and is_math_space(out[0]) and len(out) > 1:
            out.pop(0)
        while edge and out and is_math_space(out[-1]) and len(out) > 1:
            out.pop()
        for k in kids:
            parent.remove(k)
        parent.extend(out)
    for parent in list(root.iter()):
        if parent.tag.removeprefix(NS) == "mrow":
            _splice_edge_spaces(parent)
        for n, el in enumerate(list(parent)):
            if (
                el.tag.removeprefix(NS) == "mrow"
                and len(el) == 1
                and (script_tag(parent) in SCRIPTED and n == 0 or parent.tag.removeprefix(NS) == "mrow")
                and not el.text
                and not el[0].tail
            ):
                el[0].tail = el.tail
                parent[n] = el[0]  # (a group of one element is that element: `{~2_2}_i` is `{2_2}_i`)


@functools.lru_cache(maxsize=65536)
def parse_equation_mathml(tex: str, display: bool = False) -> ET.Element | None:
    """Cached KaTeX `<math>` ElementTree for an equation span."""
    return parse_mathml(tex, display)


@functools.lru_cache(maxsize=1)
def _runtime_present() -> bool:
    return importlib.util.find_spec("quickjs") is not None


__all__ = [
    "KATEX",
    "KaTeX",
    "MathRuntimeError",
    "parse_equation_mathml",
    "parse_mathml",
    "parse_raw_mathml",
    "runtime",
]
