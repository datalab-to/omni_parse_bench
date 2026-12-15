"""Pure-string TeX source pre-passes run before KaTeX rendering.

Handles nesting-depth guards, `\\tag`/`\\label` stripping, array spacing-insert removal, Unicode-to-TeX
conversion, top-level equation piece splitting, exponent/mhchem normalisation, and space preservation.
"""

import re
import unicodedata

import regex

from omni_parse_bench.reading.classes import (
    ARITHMETIC_SIGNS,
    MATH_ROOTS,
    SCRIPT_SIGN_MAP,
    SUBSCRIPT_DIGITS,
    SUBSCRIPT_OTHERS,
    SUPERSCRIPT_DIGITS,
    SUPERSCRIPT_OTHERS,
    UNI_MATH_OPS,
)

MAX_NESTING = 64

# Unicode superscript/subscript characters mapped to `(kind, base_text)`.
SCRIPTS: dict[str, tuple[str, str]] = {
    ch: (kind, unicodedata.normalize("NFKC", ch))
    for ch in map(chr, range(0xA0, 0x2100))
    for kind, form in (("^(", "<super>"), ("_(", "<sub>"))
    if unicodedata.decomposition(ch).startswith(form)
}

_GROUP = re.compile(r"\\[{}]|\\(?:left|begin)(?![A-Za-z])|\\(?:right|end)(?![A-Za-z])|[{}]")
_TEXT_MODE_CMDS = frozenset({"\\text", "\\textrm", "\\textnormal", "\\mbox"})
_ALL_TEXT_MODE_CMDS = _TEXT_MODE_CMDS | frozenset(
    {"\\textbf", "\\textit", "\\textsf", "\\texttt", "\\textmd", "\\textup", "\\emph"}
)
_CFRAC_ALIGN = re.compile(r"\\cfrac\s*\[\s*[lr]\s*\]")
_PRIMES = str.maketrans({"′": "'", "″": "''", "‴": "'''"})
_UNTAG = re.compile(r"\\(?:tag\*?|label)\s*\{|\\(?:notag|nonumber)(?![A-Za-z])")
_ARRAY_SPEC = re.compile(r"\\begin\s*\{(?:array|tabular|subarray)\*?\}(?:\s*\[[a-z]\])?\s*\{")
_SPACING = re.compile(
    r"(?:\s|\\(?:quad|qquad|enspace|thinspace|negthinspace|medspace|thickspace|,|;|:|!| )(?![A-Za-z])"
    r"|\\hspace\*?\s*\{[^{}]*\}|\\kern\s*-?[\d.]+\s*(?:em|ex|pt|mu|px|cm|mm|in|bp|pc|dd|cc|sp)|~)*"
)
_SCRIPT_GLYPHS = (
    SUPERSCRIPT_DIGITS + SUBSCRIPT_DIGITS + SUPERSCRIPT_OTHERS + SUBSCRIPT_OTHERS + "".join(SCRIPT_SIGN_MAP)
)
_UNI_MATH = re.compile(rf"[{re.escape(MATH_ROOTS + UNI_MATH_OPS + _SCRIPT_GLYPHS)}]")
_ROOT = re.compile(
    rf"(?P<sign>[{re.escape(MATH_ROOTS)}])\s*(?:\((?P<group>[^()]*)\)|(?P<run>[^\W_]+(?:\.\d+)?))"
)
_ROW_ENVS = {"aligned", "align", "alignat", "gathered", "gather", "split", "cases", "eqnarray"}
_WRAP_ENVS = {"equation", "displaymath"}
_EQUATION_COLUMNS = re.compile(r"l|(?:rl)+|(?:rcl)+|lcl")
_CONNECTORS = {"and", "or", "for", "if", "when", "where", "with"}
_TOP = re.compile(
    r"\\\\(?:\s*\[[^\]]*\])?|\\(?P<quad>quad|qquad)(?![A-Za-z])|\\(?P<open>left|begin)(?![A-Za-z])"
    r"|\\(?P<close>right|end)(?![A-Za-z])"
    r"|\\(?:text|mbox|textrm|mathrm)\s*\{\s*(?P<word>[A-Za-z]+)\s*\}|\\[{}]|\\[A-Za-z]+|\\.|(?P<mark>[{}&;,])"
)
_SPACED = re.compile(r"\s|\\(?:quad|qquad|enspace|,|;|:|!| )(?![A-Za-z])|~|$")
_MAX_PIECES = 24
_DOUBLE_GROUP = regex.compile(
    rf"(?<=\p{{L}})([\^_])\{{\s*\{{\s*(-?\d{{1,3}}|\d{{1,2}}[{regex.escape(ARITHMETIC_SIGNS)}])\s*\}}\s*\}}"
)
_SIGNED_LETTER = regex.compile(r"\s*(?:\$|\\\()?\s*\p{L}\s*\^\s*-\s*\d{1,2}\s*(?:\$|\\\))?\s*")
_EMPTY_BASE = regex.compile(r"^\s*\{\s*\}\s*(\^\s*(?:\{\s*-?\d{1,2}\s*\}|\d))\s*$")
_CE = regex.compile(r"\\ce\{([^{}]*)\}")


def too_deep(tex: str) -> bool:
    """Whether `tex` nests groups (`{`, `\\left`, `\\begin`) deeper than `MAX_NESTING`."""
    depth = 0
    for m in _GROUP.finditer(tex):
        t = m[0]
        if t.startswith("\\") and len(t) == 2:
            continue
        depth += 1 if t in ("{", "\\left", "\\begin") else -1
        if depth > MAX_NESTING:
            return True
    return False


def prepare_equation(tex: str) -> str:
    """Apply Unicode-prime, array-column, and Unicode-math pre-passes to an equation string."""
    return unitex(spaced_columns(tex.translate(_PRIMES)))


def strip_cfrac_align(tex: str) -> str:
    """Remove optional `[l]`/`[r]` alignment arguments from `\\cfrac`, which KaTeX rejects."""
    return _CFRAC_ALIGN.sub(r"\\cfrac", tex) if "\\cfrac" in tex else tex


def untag(tex: str) -> str:
    r"""`tex` without `\tag`, `\label`, `\notag`, or `\nonumber` (including nested braces)."""
    out, i = [], 0
    while m := _UNTAG.search(tex, i):
        out.append(tex[i : m.start()] + " ")
        i = m.end()
        if m[0].endswith("{"):
            i, _ = _skip_braced(tex, i)
    return "".join(out) + tex[i:]


def spaced_columns(tex: str) -> str:
    r"""`tex` without spacing-only `@{\qquad}`/`!{\hspace{...}}` inserts in array column specs."""
    if "@" not in tex and "!" not in tex:
        return tex
    out, i = [], 0
    for m in _ARRAY_SPEC.finditer(tex):
        if m.start() < i:
            continue
        j, outer_depth = _skip_braced(tex, m.end())
        spec = tex[m.end() : j - 1]
        kept, k = [], 0
        while k < len(spec):
            if spec[k] in "@!" and spec[k + 1 : k + 2] == "{":
                e, inner_depth = _skip_braced(spec, k + 2)
                if inner_depth == 0 and _SPACING.fullmatch(spec[k + 2 : e - 1]):
                    k = e
                    continue
                kept.append(spec[k:e])
                k = e
            else:
                kept.append(spec[k])
                k += 1
        out.append(tex[i : m.end()] + "".join(kept) + ("}" if outer_depth == 0 else ""))
        i = j
    return "".join(out) + tex[i:]


def unitex(tex: str) -> str:
    r"""Rewrite Unicode roots (`√`, `∛`, `∜`), big operators (`∑`, `∏`, `∫`), and script runs as LaTeX."""
    if not _UNI_MATH.search(tex):
        return tex
    index = {MATH_ROOTS[0]: "", MATH_ROOTS[1]: "[3]", MATH_ROOTS[2]: "[4]"}

    def root(m):
        return f"\\sqrt{index[m['sign']]}{{{m['group'] if m['group'] is not None else m['run']}}}"

    tex = _ROOT.sub(root, tex)
    tex = tex.translate(
        {ord(UNI_MATH_OPS[0]): "\\sum ", ord(UNI_MATH_OPS[1]): "\\prod ", ord(UNI_MATH_OPS[2]): "\\int "}
    )
    out, i = [], 0
    while i < len(tex):
        if tex[i] in SCRIPTS:
            kind, j = SCRIPTS[tex[i]][0], i
            while j < len(tex) and tex[j] in SCRIPTS and SCRIPTS[tex[j]][0] == kind:
                j += 1
            out.append(f"{kind[0]}{{{''.join(SCRIPTS[c][1] for c in tex[i:j])}}}")
            i = j
        else:
            out.append(tex[i])
            i += 1
    return "".join(out)


def pieces(tex: str) -> tuple[str, list[tuple[int, int]]]:
    """Split a multi-row or multi-statement equation into `(joined_text, [(start, end), ...])`."""
    if tex.startswith("<math>") or (body := _unwrap(untag(tex).strip())) is None:
        return "", []
    rows, start = [], 0
    for kind, a, b in _top_level(body):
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


def prepare_exponents(tex: str) -> str:
    """Normalise `\\ce`, empty-base, double-braced, and signed-letter scripts before KaTeX rendering."""
    if "\\ce{" in tex:
        tex = _CE.sub(_ce_scripts, tex)
    if "^" not in tex and "_" not in tex:
        return tex
    tex = _EMPTY_BASE.sub(r"\1", tex)
    tex = _DOUBLE_GROUP.sub(r"\1{\2}", tex)
    if _SIGNED_LETTER.fullmatch(tex.strip()):
        tex = regex.sub(r"\^\s*-\s*(\d)", r"^{-\1}", tex)
    return tex


def group_blanks(src: str, sentinel: str) -> str:
    """Replace each blank run between two words inside a brace group with `sentinel`."""
    out, depth, i, n = [], 0, 0, len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            j = i + 2 if i + 1 < n and not src[i + 1].isalpha() else i + 1
            while j < n and j > i + 1 and src[j].isalpha():
                j += 1
            out.append(src[i:j])
            i = j
            continue
        depth += (c == "{") - (c == "}" and depth > 0)
        if c.isspace() and depth and out and out[-1][-1:].strip() and out[-1][-1:] not in "{\\":
            j = i
            while j < n and src[j].isspace():
                j += 1
            if (
                j < n
                and src[j] not in "{}\\^_"
                and not (out[-1][0] == "\\" and out[-1][-1:].isalpha() and len(out[-1]) > 1)
            ):
                out.append(sentinel)
                i = j
                continue
        out.append(c)
        i += 1
    return "".join(out)


def text_groups_with_scripts(tex: str) -> str:
    """Rewrite text-mode groups holding unescaped `_` or `^` to `\\mathrm` so KaTeX parses scripts
    (docs/scoring/format.md:97)."""
    if ("_" not in tex and "^" not in tex) or "\\" not in tex:
        return tex
    out: list[str] = []
    i, n = 0, len(tex)
    while i < n:
        if tex[i] == "\\":
            j = min(i + 2, n)
            if i + 1 < n and tex[i + 1].isalpha():
                while j < n and tex[j].isalpha():
                    j += 1
            cmd = tex[i:j]
            if cmd in _TEXT_MODE_CMDS:
                k = j
                while k < n and tex[k].isspace():
                    k += 1
                if k < n and tex[k] == "{":
                    depth, m, has_script = 1, k + 1, False
                    while m < n and depth > 0:
                        ch = tex[m]
                        if ch == "\\" and m + 1 < n:
                            m += 2
                            continue
                        if ch == "{":
                            depth += 1
                        elif ch == "}":
                            depth -= 1
                        elif ch in "_^":
                            has_script = True
                        m += 1
                    if depth == 0 and has_script:
                        out.append("\\mathrm")
                        out.append(tex[k:m])
                        i = m
                        continue
            out.append(cmd)
            i = j
            continue
        out.append(tex[i])
        i += 1
    return "".join(out)


def preserve_spaces(tex: str, keep_blanks: bool) -> str:
    """Turn meaningful math-mode spaces into TeX control spaces (`\\ `) so KaTeX preserves them."""
    if " " not in tex:
        return tex
    out: list[str] = []
    i, n = 0, len(tex)
    text_depth = 0
    brace_depth = 0
    text_depths: list[int] = []
    while i < n:
        c = tex[i]
        if c == "\\":
            j = min(i + 2, n)
            if i + 1 < n and tex[i + 1].isalpha():
                while j < n and tex[j].isalpha():
                    j += 1
            cmd = tex[i:j]
            out.append(cmd)
            if cmd in _ALL_TEXT_MODE_CMDS:
                text_depths.append(brace_depth + 1)
            i = j
            if i < n and tex[i] == " ":
                k = i
                while k < n and tex[k] == " ":
                    k += 1
                if keep_blanks and not text_depth and k < n and tex[k] not in "{^_[]":
                    out.append("\\ ")
                else:
                    out.append(" ")
                i = k
            continue
        if c == "{":
            brace_depth += 1
            if text_depths and brace_depth == text_depths[-1]:
                text_depth += 1
            out.append(c)
            i += 1
            continue
        if c == "}":
            if text_depths and brace_depth == text_depths[-1]:
                text_depths.pop()
                text_depth = max(0, text_depth - 1)
            brace_depth = max(0, brace_depth - 1)
            out.append(c)
            i += 1
            continue
        if c == " " and not text_depth:
            k = i
            while k < n and tex[k] == " ":
                k += 1
            prev = out[-1][-1:] if out else ""
            nxt = tex[k] if k < n else ""
            if prev and nxt and prev not in "{^_[" and nxt not in "}^_]":
                out.append("\\ ")
            else:
                out.append(" ")
            i = k
            continue
        out.append(c)
        i += 1
    return "".join(out)


# ------------------------------------------------------------------------------------------ helpers


def _skip_braced(s: str, start: int) -> tuple[int, int]:
    depth, j = 1, start
    while j < len(s) and depth:
        if s[j - 1] != "\\":
            depth += (s[j] == "{") - (s[j] == "}")
        j += 1
    return j, depth


def _ce_scripts(m: regex.Match) -> str:
    def count(k):
        return "_" + (k[1] if len(k[1]) == 1 else "{" + k[1] + "}")

    body = regex.sub(r"(?<=[A-Za-z)\]])(\d+)", count, m[1])
    body = regex.sub(rf"\^(\d{{1,2}}[{regex.escape(ARITHMETIC_SIGNS)}])", r"^{\1}", body)
    body = regex.sub(r"(?<=[A-Za-z0-9)\]}])\.(?=\d)", r"\\cdot ", body)
    return "\\ce{" + body + "}"


def _top_level(tex: str) -> list[tuple[str, int, int]]:
    out, depth = [], 0
    for m in _TOP.finditer(tex):
        t = m[0]
        if m["open"] or t == "{":
            if m["word"] is None:
                depth += 1
            continue
        if m["close"] or t == "}":
            depth -= 1
            if depth < 0:
                return []
            continue
        if depth:
            continue
        if t.startswith("\\\\"):
            out.append(("row", m.start(), m.end()))
        elif t == "&":
            out.append(("amp", m.start(), m.end()))
        elif (
            m["quad"]
            or t == ";"
            or (m["word"] or "").lower() in _CONNECTORS
            or t == ","
            and _SPACED.match(tex, m.end())
        ):
            out.append(("sep", m.start(), m.end()))
    return out if depth == 0 else []


def _unwrap(tex: str) -> str | None:
    while m := re.fullmatch(r"\\begin\s*\{(\w+)(\*?)\}(.*)\\end\s*\{\1\2\}", tex, re.S):
        name, body = m[1], m[3]
        if name in _WRAP_ENVS:
            tex = body.strip()
            continue
        if name == "alignat":
            body = re.sub(r"^\s*\{\d+\}", "", body)
        if name == "array":
            spec = re.match(r"\s*(?:\[[a-z]\])?\s*\{([^{}]*)\}", body)
            if not spec or not _EQUATION_COLUMNS.fullmatch(re.sub(r"[@!]\{[^{}]*\}|[|\s]", "", spec[1])):
                return None
            body = body[spec.end() :]
        elif name not in _ROW_ENVS:
            return None
        return body.strip()
    return tex
