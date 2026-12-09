"""Equations compared by what they render, not by how their LaTeX is written: `symbols` turns an equation into
what it renders, `spans` finds the math in an output, `appears` says whether a test's equation is in it, and
`in_text` whether plain text writes it.
"""
from __future__ import annotations

import atexit
import bisect
import contextvars
import functools
import html as _html
import json
import re
import threading
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from omni_parse_bench.chain import equiv
from omni_parse_bench.reading import normalize, views

KATEX = Path(__file__).parent / "katex" / "katex.js"   # KaTeX 0.16.22, MIT (LICENSE beside it)
# Note: KaTeX bundles mathtools' pre-2022 \coloneq (":-"); since 2022 it prints ":=", as \coloneqq does.
# Note: KaTeX defines a literal U+00B7 as \cdotp, which is math-only and fails inside \text{..} ("Undefined
# control sequence" for a macro the source never wrote, so recovery deletes nothing and the whole span
# reads as empty). It is redefined to its math symbol in either mode.
_LETTERLIKE = {"ℂ": "C", "ℍ": "H", "ℕ": "N", "ℙ": "P", "ℚ": "Q", "ℝ": "R", "ℤ": "Z"}
_RENDER = """(tex, display) => {
  try {
    const macros = {"\\\\coloneq": "\\\\coloneqq", "\\\\Coloneq": "\\\\Coloneqq",
                    "\u00b7": "\\\\TextOrMath{$\\\\cdotp$}{\\\\cdotp}", ...LETTERLIKE};
    return {mathml: katex.renderToString(tex, {output: "mathml", displayMode: display, strict: "ignore",
                                                throwOnError: true, trust: false, macros})};
  } catch (e) {
    return {error: String(e.message || e).slice(0, 300)};
  }
}"""
_NS = "{http://www.w3.org/1998/Math/MathML}"
# Note: bold is dropped, so a bold script or fraktur letter is its plain script or fraktur letter.
_KEPT_FONTS = {"double-struck": "double-struck", "script": "script", "fraktur": "fraktur",
               "bold-script": "script", "bold-fraktur": "fraktur"}
_ALIASES = str.maketrans({"⩽": "≤", "⩾": "≥", "∥": "‖", "−": "-", "′": "'", "∣": "|", "⋅": "·",
                          "∗": "*", "⋆": "*", "ϵ": "ε", "ϕ": "φ", "ϑ": "θ", "∶": ":",
                          "…": "⋯", "\\": "∖", "♯": "#", "≔": ":=", "≕": "=:", "≦": "≤", "≧": "≥",
                          "ϱ": "ρ", "ϰ": "κ", "〈": "⟨", "〉": "⟩", "〈": "⟨", "〉": "⟩"})
# These folds apply to rendered math, not the plain-text fallback.
_MATH_ALIASES = str.maketrans({"⟶": "→", "⟼": "↦", "⟵": "←", "⟹": "⇒", "⟸": "⇐", "⟺": "⇔", "⟷": "↔",
                               "⊲": "◃", "⊳": "▹", "⫋": "⊊", "⫌": "⊋", "⫅": "⊆", "⫆": "⊇"})
_BIG_OPERATORS = {"⋃": "∪", "⋂": "∩", "⨁": "⊕", "⨂": "⊗", "⨀": "⊙", "⋁": "∨", "⋀": "∧", "⨆": "⊔"}
_DOTS, _VDOTS = {"⋯", "·", "."}, {"⋮", "⋱", "⋰"}
_INVISIBLE = {"⁡", "⁢", "⁣", "⁤", "​"}
_DROPPED = {"mspace", "mphantom", "annotation", "annotation-xml", "none", "mprescripts"}
# Note: only the spans the text view does not write as math: MathML with no TeX in it, and an environment.
# `$..$`, `$$..$$`, `\(..\)`, `\[..\]` and a <math> holding TeX are read from the text view (`_spans`), the
# same text and the same reader as the text path's. A bare line is a line with no span in it.
_SPANS = re.compile(
    r"<math\b(?P<mattr>[^<>]*)>(?P<m>.*?)</math>"
    r"|(?P<env>\\begin\{(?P<name>(?:equation|align|alignat|aligned|gather|gathered|multline|eqnarray|"
    r"displaymath)\*?)\}.*?\\end\{(?P=name)\})", re.S | re.I)
_CROSSES_BLOCK = re.compile(r"\n(?=</?(?:table|thead|tbody|tfoot|tr|td|th|p|div|li|ul|ol|dl|dt|dd|h[1-6]|"
                            r"section|article|figure|figcaption|blockquote|pre|caption)\b)", re.I)
_BARE = re.compile(r"(?:^|(?<=>))(?P<bare>(?:[^<>$\n\\\x01]|\\(?![(\[]))+)(?=<|$)", re.M)
# Note: only real HTML tags, so the angle brackets of "\left< a, b \right>" stay math.
_TAG = re.compile(r"</?(?:a|abbr|b|big|br|cite|code|del|dfn|em|font|i|img|ins|kbd|mark|q|s|samp|small|span|"
                  r"strike|strong|sub|sup|tt|u|var|wbr|table|thead|tbody|tfoot|tr|td|th|p|div|li|ul|ol|dl|dt|dd|"
                  r"h[1-6]|section|article|figure|figcaption|blockquote|pre|caption)(?:\s[^<>]*)?/?>", re.I)
# Note: a line break before each block tag, so an inline $..$ never spans two blocks
# ("<p>$5</p><p>$$x$$</p>").
# Not <br> or <img>: a break or an image may sit inside a span. A tag must close
# before any other "<", so "0<p\leq 1" and "0<p \leq 1" aren't tags.
_BLOCK = re.compile(r"(?=</?(?:table|thead|tbody|tfoot|tr|td|th|p|div|li|ul|ol|dl|dt|dd|h[1-6]|section|"
                    r"article|figure|figcaption|blockquote|pre|caption)(?=(?:\s[^<>]*)?/?>))", re.I)
_UNTAG = re.compile(r"\\(?:tag\*?|label)\s*\{|\\(?:notag|nonumber)(?![A-Za-z])")
_UNDEFINED = re.compile(r"Undefined control sequence: (\\[A-Za-z]+)")
_LATEX = re.compile(r"\\[A-Za-z]|[\^_]")
_WORD = re.compile(r"(?<![\\\w])[^\W\d_]{3,}")
_BRACED = re.compile(r"\{[^{}]*\}")
_MAX_UNDEFINED = 5
# Note: KaTeX reads nested groups, and a run of \dots (each looks ahead at the next), by recursion. Deep
# enough, the embedded V8 overruns its thread's stack and kills the whole process (SIGBUS, exit 138) instead
# of raising. Two bounds: math nested more than MAX_NESTING groups deep (`{`, \left, \begin) does not render,
# and V8 itself stops at STACK_KB (the backstop for what the count does not see: \dots\dots.., \sqrt\sqrt..).
# Both read as "does not render": no symbols, as for a span with an error.
MAX_NESTING = 64
STACK_KB = 256
_GROUP = re.compile(r"\\[{}]|\\(?:left|begin)(?![A-Za-z])|\\(?:right|end)(?![A-Za-z])|[{}]")
# Between spans: whitespace only (soft), or prose (hard); a full stop, comma or semicolon right after
# a span (its own token). The tokens aren't symbols KaTeX makes.
_SOFT, _HARD, _GAP, _SPACE, _DISPLAY_END = "\0~", "\0#", "\0", " ", "\0$"
_PUNCT = {",": ",", ";": ";", ".": "·"}
_ROW = "\\\\"
_SIGNS = frozenset("-+±∓")
# What stands between symbols and leaves the expressions on either side whole.
_OPS = frozenset("=<>≤≥≠≈∼≃≅≡∝≪≫∈∉∋⊂⊆⊃⊇→←↔⇒⇐⇔↦+-±∓·×÷*/∘∪∩∧∨⊕⊗,;:") | {":=", "=:", _ROW}


class _KaTeX:
    """KaTeX in an embedded V8 (mini-racer), shared by the threads of a scoring run."""

    def __init__(self) -> None:
        import py_mini_racer

        py_mini_racer.init_mini_racer(flags=(*py_mini_racer.DEFAULT_V8_FLAGS, f"--stack-size={STACK_KB}"),
                                      ignore_duplicate_init=True)
        # Note: a V8 context runs one call at a time, so the threads take turns.
        self.lock = threading.Lock()
        self.ctx = py_mini_racer.MiniRacer()
        self.ctx.eval(KATEX.read_text())
        macros = {ch: "\\TextOrMath{" + letter + "}{\\mathbb{" + letter + "}}"
                  for ch, letter in _LETTERLIKE.items()}
        macros.update({"\\mbox": "\\text", "\\mathds": "\\mathbb"})
        self.ctx.eval(f"var LETTERLIKE = {json.dumps(macros, ensure_ascii=True)}")
        self.ctx.eval(f"var render = {_RENDER}")

    def render(self, tex: str, display: bool) -> dict:
        if _too_deep(tex): return {"error": "nested too deeply"}
        with self.lock:
            return self.ctx.call("render", tex, display)

    def mathml(self, tex: str, display: bool) -> str | None:
        # A raw percent in math is a printed sign, unless escaping it makes valid TeX fail to render.
        escaped = re.sub(r"(?<!\\)((?:\\\\)*)%", lambda m: m[1] + r"\%", tex)
        if escaped != tex:
            if mathml := self.render(escaped, display).get("mathml"): return mathml
        return self.render(tex, display).get("mathml")

    def close(self) -> None:
        # Note: takes the lock, so a thread mid-call finishes before the context goes away.
        with self.lock:
            self.ctx.close()


def _too_deep(tex: str) -> bool:
    """Whether `tex` nests groups deeper than MAX_NESTING."""
    depth = 0
    for m in _GROUP.finditer(tex):
        t = m[0]
        if t.startswith("\\") and len(t) == 2: continue    # \{ and \}: a printed brace
        depth += 1 if t in ("{", "\\left", "\\begin") else -1
        if depth > MAX_NESTING: return True
    return False


@functools.cache
def _katex() -> _KaTeX:
    katex = _KaTeX()
    # Note: closed here, while Python can still run threads. Left to its finalizer at interpreter exit, the
    # context joins its event-loop thread, which can't take the GIL by then, and the process never exits.
    atexit.register(katex.close)
    return katex


def symbols(tex: str, display: bool = False) -> tuple[str, ...] | None:
    """`_symbols` for the declaration in force: with `args.equiv` in force a letter written as a unit after
    a Number carries its role (`_Unit`, a `str` equal to its letter), which the rest of the pipeline
    ignores."""
    return _symbols(tex, display, equiv.current() is not None)


class _Unit(str):
    """A letter set as a unit (`\\mathrm`, `\\text`, `\\operatorname`) right after a Number: an ordinary
    string to every comparison, marked for `_search`, where `args.equiv` never maps it."""

    __slots__ = ()


_UNIT_ROLES: contextvars.ContextVar[bool] = contextvars.ContextVar("opb_unit_roles", default=False)


@functools.lru_cache(maxsize=200_000)
def _symbols(tex: str, display: bool, roles: bool) -> tuple[str, ...] | None:
    r"""What `tex` renders to, as a flat sequence of symbols and structure; None if it doesn't parse.

    KaTeX (one embedded V8 per process) turns the LaTeX into MathML, where every symbol is its final character
    (`\to` and `\rightarrow` are both →) and the structure is explicit: fractions, scripts, roots, rows of an
    array. This walks that MathML into a flat sequence, leaving out what doesn't change the equation:

        spacing                  \quad, \, and friends: dropped
        alignment                `&`, and how rows are split into cells: dropped; rows are kept, and a row of
                                 nothing but dots is one ellipsis, whatever its dots (vertical and diagonal
                                 dots one kind, horizontal another)
        fonts                    upright, italic and bold: dropped; blackboard, script and fraktur kept
        invisible operators      function application, invisible times: dropped
        look-alikes              ⩽, ≦ and ≤, ⩾, ≧ and ≥, ∥ and ‖, − and -, ′ and ', … and ⋯, ≔ and :=,
                                 ° and a degree written ^\circ, ϵ and ε, ϕ and φ, ϑ and θ,
                                 ∖ and a backslash, ♯ and #, ⋆ and *, . and ·
        equation numbers         \tag and \label, and a number after dot leaders ending a display formula
                                 (". . . (2)"): dropped, on both sides
        negations                a relation with a slash through it (\not\in) and its negated character (∉)
        restrictions             a | opening a subscript and a | just before it (φ_{|S} and φ|_S)
        transpose                ⊤, ⊺ and plain T in superscripts, except indexed symbols
        double bars              two adjacent | and ‖
        double brackets          ⟦ and ⟧, or pairs of square brackets
        constructions            `cases` and `\left\{ \begin{aligned} … \right.` render alike already

    These stay differences: \setminus and a minus, one letter font for another, and a dropped blackboard
    font."""
    mathml = _katex().mathml(_unitex(_spaced_columns(tex)), display)
    return None if mathml is None else _from_mathml(mathml, roles)


# the wrapper is the public cache
symbols.cache_clear, symbols.cache_info = _symbols.cache_clear, _symbols.cache_info


# Unicode math written as plain text: root and operator signs, and runs of raised or lowered characters.
_UNI_MATH = re.compile(r"[√∛∜∑∏∫]|[\u2070-\u209f\u00b2\u00b3\u00b9]")
_ROOT = re.compile(r"(?P<sign>[√∛∜])\s*(?:\((?P<group>[^()]*)\)|(?P<run>[^\W_]+(?:\.\d+)?))")


_ARRAY_SPEC = re.compile(r"\\begin\s*\{(?:array|tabular|subarray)\*?\}(?:\s*\[[a-z]\])?\s*\{")
_SPACING = re.compile(
    r"(?:\s|\\(?:quad|qquad|enspace|thinspace|negthinspace|medspace|thickspace|,|;|:|!| )(?![A-Za-z])"
    r"|\\hspace\*?\s*\{[^{}]*\}|\\kern\s*-?[\d.]+\s*(?:em|ex|pt|mu|px|cm|mm|in|bp|pc|dd|cc|sp)|~)*")


def _spaced_columns(tex: str) -> str:
    r"""`tex` without the inter-column inserts of an array's column spec that only space (`@{\qquad}`,
    `!{\hspace{1em}}`, `@{}`): KaTeX does not know them and refuses the whole span, and a spacing insert draws
    nothing. An insert with any other content stays (and the span stays unread, as before)."""
    if "@" not in tex and "!" not in tex: return tex
    out, i = [], 0
    for m in _ARRAY_SPEC.finditer(tex):
        if m.start() < i: continue
        depth, j = 1, m.end()
        while j < len(tex) and depth:
            depth += {"{": 1, "}": -1}.get(tex[j], 0) if tex[j - 1] != "\\" else 0
            j += 1
        spec = tex[m.end():j - 1]
        kept, k = [], 0
        while k < len(spec):
            if spec[k] in "@!" and spec[k + 1:k + 2] == "{":
                depth, e = 1, k + 2
                while e < len(spec) and depth:
                    depth += {"{": 1, "}": -1}.get(spec[e], 0) if spec[e - 1] != "\\" else 0
                    e += 1
                if depth == 0 and _SPACING.fullmatch(spec[k + 2:e - 1]):
                    k = e
                    continue
                kept.append(spec[k:e])
                k = e
            else:
                kept.append(spec[k])
                k += 1
        out.append(tex[i:m.end()] + "".join(kept) + ("}" if depth == 0 else ""))
        i = j
    return "".join(out) + tex[i:]


def _unitex(tex: str) -> str:
    r"""`tex` with Unicode math read as LaTeX: √x as \sqrt{x} (∛ and ∜ as cube and fourth roots), ∑ ∏ ∫ as
    their commands, and each run of Unicode superscripts or subscripts as a script (ⁿ is ^{n}, ᵢ₌₁ is
    _{i=1})."""
    if not _UNI_MATH.search(tex): return tex
    index = {"√": "", "∛": "[3]", "∜": "[4]"}
    root = lambda m: f"\\sqrt{index[m['sign']]}{{{m['group'] if m['group'] is not None else m['run']}}}"  # noqa: E731
    tex = _ROOT.sub(root, tex)
    tex = tex.translate({ord("∑"): "\\sum ", ord("∏"): "\\prod ", ord("∫"): "\\int "})
    out, i = [], 0
    while i < len(tex):
        if tex[i] in _SCRIPTS:
            kind, j = _SCRIPTS[tex[i]][0], i
            while j < len(tex) and tex[j] in _SCRIPTS and _SCRIPTS[tex[j]][0] == kind: j += 1
            out.append(f"{kind[0]}{{{''.join(_SCRIPTS[c][1] for c in tex[i:j])}}}")
            i = j
        else:
            out.append(tex[i])
            i += 1
    return "".join(out)


def _from_mathml(mathml: str, roles: bool | None = None) -> tuple[str, ...] | None:
    roles = equiv.current() is not None if roles is None else roles
    token = _UNIT_ROLES.set(roles)
    try:
        root = ET.fromstring(re.sub(r"^<span[^>]*>|</span>$", "", mathml.strip()))
        got = _flatten(root)
        return _unit_roles(got) if roles else got
    except (ET.ParseError, RecursionError):    # Note: or MathML nested past Python's own limit
        return None
    finally:
        _UNIT_ROLES.reset(token)


def _unit_roles(xs: tuple[str, ...]) -> tuple[str, ...]:
    """Keeps the unit role only of a unit-styled letter whose nearest token before it (spacing aside) ends a
    number."""
    out: list[str] = []
    for x in xs:
        before = next((t for t in reversed(out) if t != _SPACE), "")
        out.append(x if not isinstance(x, _Unit) or before[-1:].isdigit() else str(x))
    return tuple(out)


def _flatten(root: ET.Element) -> tuple[str, ...]:
    if root.get("display") == "block":
        def rows(e: ET.Element, in_table: bool = False) -> None:
            in_table = in_table or e.tag.removeprefix(_NS) == "mtable"
            if not in_table and e.tag.removeprefix(_NS) == "mspace" and e.get("linebreak") == "newline":
                e.set("data-row", "true")
            for child in e: rows(child, in_table)
        rows(root)
    return tuple(_brackets(_bars(_degrees(_canonical(_walk(root))))))


def _brackets(xs: list[str]) -> list[str]:
    """Double-bracket glyphs read as two brackets, preserving matches inside nested expressions."""
    return [t for x in xs for t in ({"⟦": ["[", "["], "⟧": ["]", "]"]}.get(x, [x]))]


def _bars(xs: list[str]) -> list[str]:
    """A double bar reads as two bars, preserving matches inside nested expressions."""
    return [t for x in xs for t in (["|", "|"] if x == "‖" else [x])]


def _degrees(xs: list[str]) -> list[str]:
    """A degree written as an exponent (^\\circ) as the degree sign."""
    out: list[str] = []
    for x in xs:
        if x == ")" and out[-2:] == ["^(", "∘"]: out[-2:] = ["°"]
        else: out.append(x)
    return out


def _unnumber(xs: tuple[str, ...]) -> tuple[str, ...]:
    """A display formula without the number an old book prints after dot leaders ("… (1),"), keeping
    the punctuation that ends it."""
    body, tail = (xs[:-1], xs[-1:]) if xs and xs[-1] in _PUNCT.values() else (xs, ())
    # Note: a starred number, (4)^* or (4*), is a number too.
    body = body[:-3] if body[-3:] == ("^(", "*", ")") else body
    if not body or body[-1] != ")" or "(" not in body: return xs
    j = len(body) - 1 - body[::-1].index("(")
    number = body[j + 1:-1]
    if not 0 < len(number) <= 8 or not number[0].isdigit(): return xs
    if not all(t.isalnum() or t in ".·'*" for t in number): return xs
    # Note: only after dot leaders; a number after a single dot is a factor (2\cdot(3)).
    k = j
    while k and body[k - 1] in ("⋯", "·"): k -= 1
    return body[:k] + tail if "⋯" in body[k:j] else xs


def _canonical(xs: list[str]) -> list[str]:
    """A slash through a relation made its negated character, a | opening a subscript moved before
    it, and three dots an ellipsis."""
    out: list[str] = []
    for x in xs:
        if out and "\u0338" in (out[-1], x) and len(neg := unicodedata.normalize(
                "NFC", (x if out[-1] == "\u0338" else out[-1]) + "\u0338")) == 1:
            out[-1] = neg
        elif out and out[-1] == "_(" and x == "|":
            out[-1:] = ["|", "_("]
        elif x == "·" and out[-2:] == ["·", "·"]:
            out[-2:] = ["⋯"]
        elif x == "'" and out and out[-1] == ")" and "^(" in out and all(
                t == "'" for t in out[len(out) - 1 - out[::-1].index("^(") + 1:-1]):
            out[-1:-1] = ["'"]
        elif x == "'" and out and out[-1] != "'" and _operand(out[-1]):
            out += ["^(", "'", ")"]
        else:
            out.append(x)
    return out


def _walk(e: ET.Element) -> list[str]:
    tag = e.tag.removeprefix(_NS)
    # Note: KaTeX can put the invisible function application after an operator name as a child of its
    # own (d_{\\min}^{C} is <msubsup> of d, min, U+2061 and C), which would shift the children read by
    # position below. Only an invisible operator is dropped: an empty <mo> holds a place
    # (\mathbin{}^{2} is <msup> of an empty <mo> and 2).
    kids = [k for k in e if not (k.tag.removeprefix(_NS) == "mo" and not len(k) and _invisible(k.text))]
    if tag == "mspace" and e.get("data-row") == "true": return [_ROW]
    if tag in _DROPPED: return []
    if tag == "semantics": return _walk(kids[0]) if kids else []
    if tag in ("mi", "mn", "mo", "mtext", "ms"):
        if tag == "mi" and len(kids) == 1 and _underset_stack(kids[0]):
            # Note: `\\underset{b}{a}` is a over b, the stack `{a \\atop b}` and `\\substack{a\\\\b}` draw.
            base, under = (_walk(k) for k in kids[0][:2])
            return ["binom(", *base, ",", *under, ")"]
        if tag == "mi" and len(kids) == 1 and _overset_ring(kids[0]):
            # Note: `\\overset{\\circ}{A}` draws the ring `\\mathring{A}` does.
            return ["accent(", "˚", ")(", *_walk(kids[0][0]), ")"]
        if kids:  # Note: KaTeX nests some symbols, an <mi> inside an <mo> (\\coloneqq)
            return [s for k in kids for s in _walk(k)]
        # Note: a space in text ends a word (\\text{of } a): kept as `_SPACE`, which a match may skip.
        words = (e.text or "").split() if tag == "mtext" else [e.text or ""]
        return [t for i, w in enumerate(words) for t in [*([_SPACE] if i else []), *_leaf(tag, w, e)]]
    if tag == "mfrac":
        num, den = (_walk(k) for k in kids[:2])
        if e.get("linethickness") in ("0", "0px", "0em"): return ["binom(", *num, ",", *den, ")"]
        # Note: a stacked fraction is its slash form, a/b when each part is one atom and
        # (a+b)/c with parentheses on the parts that are not.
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
        return [*(_operator_base(kids) if sup or primes else _walk(kids[0])),
                *(["^(", *primes, ")"] if primes else []), *(["^(", *sup, ")"] if sup else [])]
    if tag in ("msubsup", "munderover"):
        sub, sup = _walk(kids[1]), _superscript(kids[2])
        primes, sup = _split_primes(sup) if tag == "msubsup" else ([], sup)
        return [*(_operator_base(kids) if sub or sup or primes else _walk(kids[0])),
                *(["^(", *primes, ")"] if primes else []),
                *(["_(", *sub, ")"] if sub else []), *(["^(", *sup, ")"] if sup else [])]
    if tag == "msqrt":
        return ["sqrt(", *[s for k in kids for s in _walk(k)], ")"]
    if tag == "mroot":
        return ["root(", *_walk(kids[1]), ")(", *_walk(kids[0]), ")"]
    if (tag == "mtable" and e.get("rowspacing") == "0.1em" and len(kids) == 2
            and all(len(r) == 1 for r in kids)):
        # Note: `\\substack{a\\b}` of two rows is `{a \\atop b}` and `\\genfrac{}{}{0pt}{}{a}{b}`: all three
        # draw the same stack, and read as one.
        top, bottom = ([s for cell in row for s in _walk(cell)] for row in kids)
        return ["binom(", *top, ",", *bottom, ")"]
    if tag == "mtable":
        # Note: rows are kept, and a row's cells joined: where `&` splits a row is alignment.
        out = []
        for i, row in enumerate(kids):
            if i: out.append("\\\\")
            cells = [s for cell in row for s in _walk(cell)]
            # Note: a row of nothing but dots elides rows, whatever the dots' style or number; vertical
            # and diagonal dots are one kind, horizontal ones another.
            if cells and set(cells) <= _DOTS | _VDOTS: cells = ["⋮" if set(cells) & _VDOTS else "⋯"]
            out += cells
        return out
    return _walk_run(kids)


def _walk_run(kids: list[ET.Element]) -> list[str]:
    r"""The symbols of siblings, with `\surd` and its radicand read as `\sqrt`: when the radicand is one
    braced group, or one symbol that no operand follows (`\surd 2 + 1`, not `\surd 2x`)."""
    out, i = [], 0
    while i < len(kids):
        k, nxt = kids[i], kids[i + 1] if i + 1 < len(kids) else None
        after = kids[i + 2] if i + 2 < len(kids) else None
        kind = nxt.tag.removeprefix(_NS) if nxt is not None else ""
        if _is_surd(k) and (kind == "mrow" or kind in ("mi", "mn") and not _continues(after)):
            out += ["sqrt(", *_walk(nxt), ")"]
            i += 2
        else:
            out += _walk(k)
            i += 1
    return out


def _is_surd(e: ET.Element) -> bool:
    return e.tag.removeprefix(_NS) == "mi" and not len(e) and (e.text or "") == "√"


def _continues(e: ET.Element | None) -> bool:
    """Whether `e` goes on with an operand (a symbol, a number, a group, a fence opening, a script)."""
    if e is None: return False
    tag = e.tag.removeprefix(_NS)
    return tag != "mo" or (e.text or "") in {"(", "[", "{", "⟨", "|", "⌊", "⌈", "‖"}


def _overset_ring(e: ET.Element) -> bool:
    r"""Whether `e` is what KaTeX writes for `\overset{\circ}{A}`: a <mover> inside an <mi>, ringed."""
    return (e.tag.removeprefix(_NS) == "mover" and len(e) == 2 and e.get("accent") != "true"
            and _walk(e[1]) == ["∘"])


def _underset_stack(e: ET.Element) -> bool:
    """Whether `e` is what KaTeX writes for `\\underset{b}{a}` (a <munder> inside an <mi>) over a base that
    is not an operator: an operator name (`\\max`, `\\arg\\min`, `\\lim`) or a big operator keeps its limit
    reading, as `\\max_x` and `\\sum_i` do."""
    if e.tag.removeprefix(_NS) != "munder" or len(e) != 2 or e.get("accentunder") == "true": return False
    if any(_invisible(t.text) for t in e[0].iter()): return False
    base = _walk(e[0])
    return bool(base) and base[0] not in _BIG_OPERATORS and base[0] not in "∑∏∐∫∮∬∭"


def _atom(xs: list[str]) -> list[str]:
    """`xs` as one operand of a slash: as it is when it is a symbol, a number or a group in its own
    parentheses, else in parentheses."""
    if len(xs) == 1 and xs[0][-1:].isalnum() or xs and all(x.isdigit() or x == "·" for x in xs): return xs
    if xs[:1] == ["("] and xs[-1:] == [")"]:
        depth = 0
        for i, x in enumerate(xs):
            depth += (x == "(") - (x == ")")
            if not depth and i < len(xs) - 1: break
        else: return xs
    return ["(", *xs, ")"]


def _superscript(e: ET.Element) -> list[str]:
    """Transpose marks in a superscript, preserving kept fonts and indexed symbols."""
    return _transpose(_walk(e))


def _split_primes(sup: list[str]) -> tuple[list[str], list[str]]:
    """A superscript's leading primes and the rest. TeX merges a prime with the exponent after it (`x'^2` is
    the superscript `'2`), while `{x'}^2` raises a primed base. The primes read as a superscript of their own,
    before the subscript and the exponent, so `{x'}^n`, `x'^n` and `x^{\\prime n}` compare alike, and with a
    subscript too (`{x'}_n`, `x'_n`)."""
    n = 0
    while n < len(sup) and sup[n] == "'": n += 1
    return sup[:n], sup[n:]


def _operator_base(kids: list[ET.Element]) -> list[str]:
    """Big binary operators with scripts, and sum/product with an explicit lower limit."""
    base = _walk(kids[0])
    if len(base) != 1: return base
    if base[0] in _BIG_OPERATORS: return [_BIG_OPERATORS[base[0]]]
    if base[0] in ("Σ", "∑", "Π", "∏") and any(
            t in {"=", "≠", "∈", "∉", "≤", "≥"} for t in _canonical(_walk(kids[1]))):
        return [{"∑": "Σ", "∏": "Π"}.get(base[0], base[0])]
    return base


def _accent(base: list[str], accent: list[str]) -> list[str]:
    """A bar on one symbol and an arrow on one letter have short and long forms."""
    if len(base) == 1:
        if accent == ["‾"]: return ["ˉ"]
        if accent == ["→"] and base[0].split(":")[-1].isalpha(): return ["⃗"]
    return accent


def _transpose(xs: list[str]) -> list[str]:
    out, stack = [], []
    for i, x in enumerate(xs):
        if x in (")", ")(") and stack: stack.pop()
        if x in {"T", "⊤", "⊺"} and "_(" not in stack and xs[i + 1:i + 2] not in (["_("], ["^("]):
            x = "⊤"
        out.append(x)
        if x.endswith("("): stack.append(x)
    return out


def _leaf(tag: str, text: str, e: ET.Element) -> list[str]:
    if tag == "mo" and e.get("fence") == "true": text = {"<": "⟨", ">": "⟩"}.get(text, text)
    text = "".join(ch for ch in text if ch not in _INVISIBLE and not ch.isspace()).translate(_ALIASES)
    text = text.translate(_MATH_ALIASES)
    text = text.replace("″", "''").replace("‴", "'''").replace("∬", "∫∫").replace("∭", "∫∫∫")
    # Note: a point is a raised dot, whether it is a decimal point, multiplies or ends a sentence.
    text = text.replace(".", "·")
    font = e.get("mathvariant")
    out = []
    for ch in text:
        name = unicodedata.name(ch, "")
        style = next((v for k, v in (("DOUBLE-STRUCK", "double-struck"), ("SCRIPT", "script"),
                                      ("FRAKTUR", "fraktur")) if k in name), None)
        normalized = unicodedata.normalize("NFKC", ch) if name.startswith("MATHEMATICAL ") else ch
        kept = _KEPT_FONTS.get(font) or style
        unit = _UNIT_ROLES.get() and not kept and (tag == "mtext" or font == "normal")
        out += [f"{kept}:{c}" if kept else _Unit(c) if unit and c.isalpha() else c for c in normalized]
    return out


def _invisible(s: str | None) -> bool:
    """Whether `s` holds an invisible operator and nothing else visible."""
    return bool(s) and any(ch in _INVISIBLE for ch in s) and all(ch in _INVISIBLE or ch.isspace() for ch in s)


def spans(html: str) -> list[tuple[str, bool]]:
    """The math in an output, in order: each span's LaTeX (or MathML) and whether it is display math."""
    return [(tex, display) for tex, display, _, _ in _spans(html)]


def _blocks(html: str) -> str:
    return _BLOCK.sub("\n", html)


def _spans(html: str) -> list[tuple[str, bool, int, int]]:
    """Each math span of `html`: its LaTeX or MathML, whether it is display math, and where
    in `_blocks(html)`.
    Where two spans overlap, the one that starts first is the span.

    The dollar and bracket spans are read from the text the text path reads (`views.reading`, then
    `normalize.read_math`), so both paths pair the same dollars and read the same spans; each span's body is
    that text's, and its place is where its characters came from in the HTML."""
    s = _blocks(html)
    found = []
    for m in _SPANS.finditer(s):
        if _CROSSES_BLOCK.search(m[0]) and m["m"] is None:    # an environment does not hold a block break
            continue
        if m["m"] is not None:
            body = m["m"].strip()
            if not views.mathml_only(body): continue    # TeX: the text view writes it as `$..$`
            span = (f"<math>{body}</math>", "block" in (m["mattr"] or ""))
        else:
            span = (_html.unescape(_TAG.sub(" ", m["env"])), True)
        found.append((m.start(), 0, 0, (*span, m.start(), m.end())))
    q, parens, dollars = normalize.read_math(views.reading(views.Seq.tracking(html)))
    inserted = [m.start() for m in _BLOCK.finditer(html)]    # where `_blocks` wrote a "\n" into the HTML
    end = 0
    for x in sorted((*parens, *dollars), key=lambda x: x.start):    # in the text: no two share a place
        if x.start < end: continue
        end = x.end
        lo, hi = q.source(x.start, x.end)
        lo, hi = lo + bisect.bisect_right(inserted, lo), hi + bisect.bisect_left(inserted, hi)
        found.append((lo, 1, x.start, (x.body, x.display, lo, hi)))
    out, taken, last_other, last_text = [], list(s), 0, 0
    # Note: two spans of the text may come from one place of the HTML (an <img alt> or a <math>), so they only
    # have to keep clear of the spans the text does not hold (an environment, MathML).
    for lo, in_text, _, span in sorted(found, key=lambda f: f[:3]):
        if lo >= last_other and (in_text or lo >= last_text):
            out.append(span)
            last_other, last_text = (last_other, max(last_text, span[3])) if in_text else (span[3], last_text)
            taken[span[2]:span[3]] = "\x01" * (span[3] - span[2])
    # Note: a bare line is a line with no span in it.
    for m in _BARE.finditer("".join(taken)):
        # Note: Unicode math in plain text (√x, ∑ᵢ₌₁ⁿ xᵢ) is a candidate as the LaTeX it writes.
        if _bare(tex := _unitex(_html.unescape(m["bare"]).strip())):
            out.append((tex, True, m.start(), m.end()))
    return sorted(out, key=lambda x: x[2])


def _bare(tex: str) -> bool:
    """Whether a line without delimiters is LaTeX: it has a command or a script, no prose word outside
    its braces, and renders."""
    if not _LATEX.search(tex) or "__" in tex: return False
    words = tex
    while (unbraced := _BRACED.sub(" ", words)) != words: words = unbraced
    return not _WORD.search(words) and symbols(tex, True) is not None


def _untag(tex: str) -> str:
    r"""`tex` without its \tag, \label, \notag and \nonumber, braces nested in a tag and all
    (\tag{\text{$\dagger$}})."""
    out, i = [], 0
    while m := _UNTAG.search(tex, i):
        out.append(tex[i:m.start()] + " ")
        i = m.end()
        if m[0].endswith("{"):
            depth = 1
            while i < len(tex) and depth:
                depth += {"{": 1, "}": -1}.get(tex[i], 0) if tex[i - 1] != "\\" else 0
                i += 1
    return "".join(out) + tex[i:]


def _span_symbols(tex: str, display: bool, legacy: bool = False) -> tuple[str, ...]:
    if tex.startswith("<math>"):
        return _from_mathml(f'<math xmlns="http://www.w3.org/1998/Math/MathML">{tex[6:-7]}</math>') or ()
    tex = _untag(tex)
    # Note: a command KaTeX doesn't know is left out, not the whole span with it.
    for _ in range(_MAX_UNDEFINED):
        if legacy:
            mathml = _katex().render(tex, display).get("mathml")
            got = _from_mathml(mathml) if mathml is not None else None
        else:
            got = symbols(tex, display)
        if got is not None:
            return tuple(x for x in got if x != _ROW) if legacy and r"\begin" not in tex else got
        if not (m := _UNDEFINED.search(_katex().render(tex, display).get("error", ""))): break
        tex = re.sub(re.escape(m[1]) + r"(?![A-Za-z])", " ", tex)
    return ()


# Note: a span read as its pieces (`_pieces`): the rows of a top-level row structure, and the statements
# within a row that a quad, a comma before a space, a semicolon or a connecting word separates.
_ROW_ENVS = {"aligned", "align", "alignat", "gathered", "gather", "split", "cases", "eqnarray"}
_WRAP_ENVS = {"equation", "displaymath"}
# A column spec that lays out equations (a statement or a relation per row), as against a matrix's `ccc`.
_EQUATION_COLUMNS = re.compile(r"l|(?:rl)+|(?:rcl)+|lcl")
_CONNECTORS = {"and", "or", "for", "if", "when", "where", "with"}
_TOP = re.compile(
    r"\\\\(?:\s*\[[^\]]*\])?|\\(?P<quad>quad|qquad)(?![A-Za-z])|\\(?P<open>left|begin)(?![A-Za-z])"
    r"|\\(?P<close>right|end)(?![A-Za-z])"
    r"|\\(?:text|mbox|textrm|mathrm)\s*\{\s*(?P<word>[A-Za-z]+)\s*\}|\\[{}]|\\[A-Za-z]+|\\.|(?P<mark>[{}&;,])")
_SPACED = re.compile(r"\s|\\(?:quad|qquad|enspace|,|;|:|!| )(?![A-Za-z])|~|$")
_MAX_PIECES = 24


def _top_level(tex: str) -> list[tuple[str, int, int]]:
    """The row breaks (`row`), alignment marks (`amp`) and statement separators (`sep`) of `tex` outside
    braces, `\\left..\\right` and environments, each with its place; none if the groups do not close."""
    out, depth = [], 0
    for m in _TOP.finditer(tex):
        t = m[0]
        if m["open"] or t == "{":
            if m["word"] is None: depth += 1
            continue
        if m["close"] or t == "}":
            depth -= 1
            if depth < 0: return []
            continue
        if depth: continue
        if t.startswith("\\\\"): out.append(("row", m.start(), m.end()))
        elif t == "&": out.append(("amp", m.start(), m.end()))
        elif (m["quad"] or t == ";" or (m["word"] or "").lower() in _CONNECTORS
              or t == "," and _SPACED.match(tex, m.end())):
            out.append(("sep", m.start(), m.end()))
    return out if depth == 0 else []


def _unwrap(tex: str) -> str | None:
    r"""`tex` without the one environment that holds all of it, when that environment lays out rows or only
    wraps a display; None for another (a matrix has no pieces). Text with no environment is its own."""
    while m := re.fullmatch(r"\\begin\s*\{(\w+)(\*?)\}(.*)\\end\s*\{\1\2\}", tex, re.S):
        name, body = m[1], m[3]
        if name in _WRAP_ENVS:
            tex = body.strip()
            continue
        if name == "alignat": body = re.sub(r"^\s*\{\d+\}", "", body)
        if name == "array":
            spec = re.match(r"\s*(?:\[[a-z]\])?\s*\{([^{}]*)\}", body)
            if not spec or not _EQUATION_COLUMNS.fullmatch(re.sub(r"[@!]\{[^{}]*\}|[|\s]", "", spec[1])):
                return None
            body = body[spec.end():]
        elif name not in _ROW_ENVS:
            return None
        return body.strip()
    return tex


def _pieces(tex: str) -> tuple[str, list[tuple[int, int]]]:
    r"""The top-level pieces of a span's LaTeX: its text with each row's alignment `&` removed and the rows
    joined by `\\`, and where each piece lies in it. A row of a row structure is a piece, and each statement
    within a row. No pieces for a span of one, a matrix, or MathML."""
    if tex.startswith("<math>") or (body := _unwrap(_untag(tex).strip())) is None: return "", []
    rows, start = [], 0
    marks = _top_level(body)
    for kind, a, b in marks:
        if kind == "row":
            rows.append(body[start:a])
            start = b
    rows.append(body[start:])
    text, spans = "", []
    for row in filter(str.strip, rows):
        inside = _top_level(row)
        alignment = {a for k, a, _ in inside if k == "amp"}
        row = "".join(" " if i in alignment else ch for i, ch in enumerate(row))
        cuts = [(a, b) for k, a, b in inside if k == "sep"]
        edges = [0, *(x for cut in cuts for x in cut), len(row)]
        offset = len(text) + (4 if text else 0)
        for lo, hi in zip(edges[::2], edges[1::2], strict=True):
            chunk = row[lo:hi]
            if chunk.strip():
                begin = offset + lo + len(chunk) - len(chunk.lstrip())
                spans.append((begin, offset + lo + len(chunk.rstrip())))
        text += (" \\\\ " if text else "") + row
    return (text, spans) if 2 <= len(spans) <= _MAX_PIECES else ("", [])


def _gap(text: str) -> list[str]:
    """The tokens for the text between two spans: a full stop, comma or semicolon just after the first,
    then whether the rest is whitespace (`_SOFT`) or prose (`_HARD`)."""
    text = views.text(text).lstrip()
    punct = [_GAP + _PUNCT[text[0]]] if text[:1] in _PUNCT else []
    return [*punct, _SOFT if not text[len(punct):].strip() else _HARD]


def appears(test_tex: str, html: str) -> tuple[bool, str]:
    r"""Whether the test's equation is in the output's math, and why not.

    Its spans (`$…$`, `$ … $` holding LaTeX, `$$…$$`, `\(…\)`, `\[…\]`, a bare `\begin{equation}`, `<math>`
    holding LaTeX or MathML, and a line of nothing but LaTeX) in order must hold the test's sequence unbroken.
    Two spans join only across whitespace and block tags, never prose; a comma, semicolon or full stop of the
    test's may stand between them, or just after the last, instead of inside ("$\rho_{AB}$, $\sigma$"); one
    ending the test may be left out at the end of a display formula; and a row break between display spans
    stands for the test's `\\`. The match is a whole expression: no letter, digit or sign before it continues
    its first term, and no letter, digit or script after it its last ("x+1=0" isn't in "-x+1=0", nor "E=mc"
    in "E=mc^2"). A span with a command KaTeX doesn't know is read without it. A different symbol, a missing
    or added index, exponent or term, or a dropped condition fails.
    """
    want = symbols(_untag(test_tex), True)
    if want is None:
        return False, "the test's LaTeX doesn't render"
    want = _unnumber(want)
    if not want:
        return True, ""
    s = _blocks(html)
    spans_ = _spans(html)

    def read(legacy: bool) -> tuple[list[str], int]:
        hay, end, got = [_HARD], 0, 0
        for tex, display, start, stop in spans_:
            if not (part := _span_symbols(tex, display, legacy)): continue
            part = _unnumber(part) if display else part
            hay += [*(_gap(s[end:start]) if end else []), *part, *([_DISPLAY_END] if display else [])]
            end, got = stop, got + len(part)
        return [*hay, *_gap(s[end:]), _HARD], got

    hay, got = read(False)
    if not got:
        return False, "no math in the output"
    if _search(want, hay):
        return True, ""
    if any(_piece_run(want, tex) for tex, _, _, _ in spans_): return True, ""
    # Preserve matches of original TeX comments and top-level row breaks, before those were interpreted.
    if "%" in test_tex or _ROW in want or _ROW in hay or any("%" in tex for tex, _, _, _ in spans_):
        original = _katex().render(_untag(test_tex), True).get("mathml")
        prior = _from_mathml(original) if original is not None else None
        if prior is not None:
            if r"\begin" not in test_tex: prior = tuple(x for x in prior if x != _ROW)
            legacy_hay, _ = read(True)
            if _search(_unnumber(prior), legacy_hay): return True, ""
    return False, f"equation not found ({len(want)} symbols; the output's math has {got})"


def _piece_run(want: tuple[str, ...], tex: str) -> bool:
    """Whether `want` is one whole piece of the span `tex`, or a run of consecutive whole pieces of it
    (`_pieces`): the equation of a display that holds several, which a neighbouring digit, sign or
    exponent would otherwise keep from standing as a whole."""
    text, spans = _pieces(tex)
    if not spans: return False
    lengths = [len(_span_symbols(text[a:b], True)) for a, b in spans]
    for i in range(len(spans)):
        for j in range(i, len(spans)):
            if sum(lengths[i:j + 1]) > len(want) + 2: break
            got = _span_symbols(text[spans[i][0]:spans[j][1]], True)
            for part in (_unnumber(got), _unnumber(got)[:-1] if got[-1:] == ("·",) else ()):
                if part and _search(want, [_HARD, *part, _HARD], exact=True): return True
    return False


def _search(want: tuple[str, ...], hay: list[str], words: bool = False, exact: bool = False) -> bool:
    """Whether `hay` holds `want` as a whole expression, across soft gaps; with `words`, also not inside
    a word; with `exact`, `hay` is nothing else."""
    eq = equiv.current()
    if eq is not None:
        # the test's own equivalent letters (one law on single letter atoms): a token is equal to the
        # tokens of its own spelling, as without the declaration, and to those of its class, unless either
        # is a unit set after a Number
        mark = lambda t: "\x02" + t if isinstance(t, _Unit) else str(t)  # noqa: E731
        want, hay = tuple(map(mark, want)), [mark(t) for t in hay]
    seen_hay = set(hay)

    def same(w: str, h: str) -> bool:
        return w.lstrip("\x02") == h.lstrip("\x02") or (
            eq is not None and not w.startswith("\x02") and not h.startswith("\x02")
            and eq.math(w) == eq.math(h))
    # Note: tokens are coded as one character each, so the match is a regex over strings.
    code: dict[str, str] = {}
    enc = lambda t: re.escape(code.setdefault(t, chr(0xE000 + len(code))))  # noqa: E731

    def one(t: str, last: bool) -> str:
        alts = [enc(t)]
        if eq is not None and t[-1:].isalpha():
            alts += [enc(h) for h in sorted(seen_hay) if h != t and same(t, h)]
        # Note: a full stop outside math ends the test's equation; it never multiplies.
        if t in _PUNCT.values() and (t != "·" or last): alts.append(enc(_GAP + t))
        # Note: a display formula may leave out the sentence's punctuation that ends it.
        if t in _PUNCT.values() and last: alts.append(f"(?={skip}{enc(_DISPLAY_END)})")
        if t == _ROW: alts.append(enc(_SOFT))
        return f"(?:{'|'.join(alts)})"

    if not (want := tuple(t for t in want if t != _SPACE)): return True
    skip = f"(?:{enc(_SOFT)}|{enc(_SPACE)}|{enc(_DISPLAY_END)})*"
    body = skip.join(one(t, i == len(want) - 1) for i, t in enumerate(want))
    text = "".join(enc(t) for t in hay)
    digits = "".join(c for t, c in code.items() if t.isdigit() or t == ".")
    signs = "".join(c for t, c in code.items() if t in _SIGNS)
    operators = "".join(c for t, c in code.items() if not _operand(t))
    scripts = "".join(c for t, c in code.items() if t in ("^(", "_(", "'"))
    # Note: a match is a whole expression: no digit continues a number it starts or ends with, no sign
    # before it negates its first term (one after an operand is a binary + or -), no script after it
    # raises its last; a letter beside it is a factor of a longer product, which a test may quote.
    letters = "".join(c for t, c in code.items() if words and t[-1:].isalnum() and not t.startswith(_GAP))
    # Note: a point between digits joins them (2.5, and 2\cdot 5 as a product), so no number ends at one.
    points = "".join(c for t, c in code.items() if t in ("·", "."))
    edges = [f"(?<![{letters}])" if want[0][-1:].isalnum() and letters else "",
             f"(?<![{digits}])" if want[0].isdigit() and digits else "",
             f"(?<![{digits}][{points}])" if want[0].isdigit() and digits and points else "",
             f"(?<![{operators}][{signs}])" if want[0] not in _OPS and signs and operators else ""]
    ends = [f"(?![{letters}])" if want[-1][-1:].isalnum() and letters else "",
            f"(?![{digits}])" if want[-1].isdigit() and digits else "",
            f"(?![{points}][{digits}])" if _last_digit(want) and digits and points else "",
            f"(?![{scripts}])" if want[-1] not in _OPS and scripts else ""]
    if exact: return re.fullmatch(enc(_HARD) + skip + body + skip + enc(_HARD), text) is not None
    return re.search("".join(edges) + body + "".join(ends), text) is not None


def _last_digit(want: tuple[str, ...]) -> bool:
    """Whether `want` ends with a digit, inside closing scripts or not (x^2, x_{12})."""
    end = len(want)
    while end and want[end - 1] == ")": end -= 1
    return end > 0 and want[end - 1].isdigit()


def _operand(t: str) -> bool:
    """Whether a token ends an operand, so a sign after it is binary."""
    return t[-1:].isalnum() and not t.startswith(_GAP) or t in (")", "]", "}", "|", "‖", "!", "'")


# Unicode's superscript and subscript characters, and what each writes.
_SCRIPTS = {ch: (kind, unicodedata.normalize("NFKC", ch))
            for ch in map(chr, range(0xA0, 0x2100))
            for kind, form in (("^(", "<super>"), ("_(", "<sub>"))
            if unicodedata.decomposition(ch).startswith(form)}
_HTML_SCRIPT = re.compile(r"<(sup|sub)\b[^<>]*>(.*?)</\1>", re.I | re.S)


def in_text(test_tex: str, html: str) -> bool:
    """Whether the test's equation is in the output's text, with its scripts written as scripts: the
    text read as symbols, each math span as what it renders ("ex$(n, C_5)$")."""
    want = symbols(_untag(test_tex), True)
    if not want: return False
    s = _blocks(html)
    out, parts, end = [], {}, 0
    for tex, display, start, stop in _spans(html):
        parts[mark := chr(0xF0000 + len(parts))] = _span_symbols(tex, display)
        out += [s[end:start], mark]
        end = stop
    script = lambda m: f"{'^' if m[1].lower() == 'sup' else '_'}{{{m[2]}}}"  # noqa: E731
    s = _HTML_SCRIPT.sub(script, "".join(out) + s[end:])
    return _search(want, [_HARD, *_big_operators(_text_tokens(views.text(s), parts)), _HARD], words=True)


def _big_operators(xs: list[str]) -> list[str]:
    """Text's big operators as rendered math reads them (`_operator_base`): ⋃ ⋂ ⨁ ... with a script are the
    binary glyph, and ∑ ∏ whose first script holds a relation (`∑<sub>i=1</sub>`) are Σ and Π."""
    out = list(xs)
    for i, x in enumerate(xs):
        if i + 1 >= len(xs) or xs[i + 1] not in ("^(", "_("): continue
        if x in _BIG_OPERATORS:
            out[i] = _BIG_OPERATORS[x]
        elif x in ("∑", "∏"):
            depth, j = 0, i + 1
            while j < len(xs):
                depth += {"^(": 1, "_(": 1, ")": -1}.get(xs[j], 0)
                if not depth: break
                j += 1
            if any(t in {"=", "≠", "∈", "∉", "≤", "≥"} for t in xs[i + 2:j]): out[i] = {"∑": "Σ", "∏": "Π"}[x]
    return out


def _text_tokens(text: str, parts: dict[str, tuple[str, ...]]) -> list[str]:
    """Text as symbols: what `symbols` makes of the same characters, a space as `_SOFT`, and each
    span's mark (`parts`) as its symbols."""
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in parts:
            out += parts[ch]
        elif ch.isspace() or ch in _INVISIBLE:
            if out and out[-1] != _SOFT: out.append(_SOFT)
        elif ch in _SCRIPTS:
            kind = _SCRIPTS[ch][0]
            j = i
            while j < len(text) and text[j] in _SCRIPTS and _SCRIPTS[text[j]][0] == kind: j += 1
            body = _chars("".join(_SCRIPTS[c][1] for c in text[i:j]))
            out += [kind, *(_transpose(body) if kind == "^(" else body), ")"]
            i = j
            continue
        elif ch in "^_" and i + 1 < len(text) and not text[i + 1].isspace():
            j = text.find("}", i) + 1 if text[i + 1] == "{" else i + 2
            j = j or len(text)
            # Note: unbraced digits after ^ or _ are one script ("x^23" is x^{23}, never x^{2}3).
            while text[i + 1].isdigit() and j < len(text) and (text[j].isdigit() or text[j] == "." and
                                                              text[j + 1:j + 2].isdigit()): j += 1
            body = _chars(text[i + 1:j].strip("{}"))
            out += [f"{ch}(", *(_transpose(body) if ch == "^" else body), ")"]
            i = j
            continue
        elif m := _SPACED_DOTS.match(text, i):
            out.append("⋯")
            i = m.end()
            continue
        elif ch in "'′":
            out += ["^(", "'", ")"]
        elif ch == ".":
            decimal = 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit()
            out.append("·" if decimal else _GAP + "·")
        else:
            out += _chars(ch)
        i += 1
    return out


# Three or more dots, spaced or not, are an ellipsis ("...", ". . .").
_SPACED_DOTS = re.compile(r"\.(?:\s*\.){2,}")
# Note: a dash stands for a minus in typewritten text.
_DASHES = str.maketrans(dict.fromkeys("‐‑‒–—―", "-"))


def _chars(s: str) -> list[str]:
    # Note: NFKC would make an ellipsis three full stops.
    s = unicodedata.normalize("NFKC", s.replace("…", "⋯"))
    s = s.translate(_ALIASES).translate(_MATH_ALIASES).translate(_DASHES)
    s = "".join(ch for ch in s if not ch.isspace() and ch not in _INVISIBLE)
    # Note: a point between digits is a decimal point, read as in math; any other ends a sentence.
    xs = [ch if ch != "." else "·" if s[i - 1:i].isdigit() and s[i + 1:i + 2].isdigit() else _GAP + "·"
          for i, ch in enumerate(s)]
    return _brackets(_bars(xs))
