"""Compare equations by what they render rather than how their LaTeX is written.

Public API: `symbols` (render LaTeX to canonical symbols), `spans` (find math spans in HTML),
`appears` (match an equation in output math), and `in_text` (match a plain equation in output text).
"""

import re

from omni_parse_bench.math import eq_match, eq_symbols, katexread, mathread, mathspans, tex_prepass
from omni_parse_bench.math.eq_symbols import symbols
from omni_parse_bench.reading import fold, views
from omni_parse_bench.reading.classes import ARITHMETIC_SIGNS
from omni_parse_bench.reading.reader import case_fractions, htmltree

__all__ = ["appears", "in_text", "spans", "symbols"]

_ENV_SPAN = re.compile(
    r"\\begin\{(?P<name>(?:equation|align|alignat|aligned|gather|gathered|multline|eqnarray|"
    r"displaymath)\*?)\}(?:(?!\u2029).)*?\\end\{(?P=name)\}",
    re.S | re.I,
)
_LATEX = re.compile(r"\\[A-Za-z]|[\^_]|" + eq_symbols.VULGAR_RE.pattern)
_SIGNED_EXPONENT = re.compile(rf"(?<=[^\W_)\]}}])\^([{re.escape(ARITHMETIC_SIGNS)}])([^\W_]+)")


def spans(html: str) -> list[tuple[str, bool]]:
    """The math spans in `html` in reading order as `(source, is_display)`."""
    _, _, found = _spans_view(html)
    return [(tex, display) for tex, display, _, _ in found]


def appears(test_tex: str, html: str) -> tuple[bool, str]:
    """Whether `test_tex` appears as a whole expression in the math spans of `html`, and why not."""
    want = symbols(tex_prepass.untag(test_tex), True)
    if want is None:
        return False, "the test's LaTeX doesn't render"
    want = eq_symbols.unnumber(want)
    if not want:
        return True, ""
    _, q, spans_ = _spans_view(html)
    s = q.s

    def read(legacy: bool) -> tuple[list[str], int]:
        hay, end, got = [eq_match.HARD], 0, 0
        for tex, display, start, stop in spans_:
            if not (part := _span_symbols(tex, display, legacy)):
                continue
            part = eq_symbols.unnumber(part) if display else part
            hay += [*(_gap(s[end:start]) if end else []), *part, *([eq_match.DISPLAY_END] if display else [])]
            end, got = stop, got + len(part)
        return [*hay, *_gap(s[end:]), eq_match.HARD], got

    hay, got = read(False)
    if not got:
        return False, "no math in the output"
    if eq_match.search(want, hay):
        return True, ""
    if any(_piece_run(want, tex) for tex, _, _, _ in spans_):
        return True, ""
    # Fallback for raw `%` TeX comments and top-level `\\` rows (docs/scoring/present-latex.md).
    if (
        "%" in test_tex
        or eq_symbols.ROW in want
        or eq_symbols.ROW in hay
        or any("%" in tex for tex, _, _, _ in spans_)
    ):
        original = katexread.parse_equation_mathml(tex_prepass.untag(test_tex), True, raw_render=True)
        prior = eq_symbols.from_tree(original) if original is not None else None
        if prior is not None:
            if r"\begin" not in test_tex:
                prior = tuple(x for x in prior if x != eq_symbols.ROW)
            legacy_hay, _ = read(True)
            if eq_match.search(eq_symbols.unnumber(prior), legacy_hay):
                return True, ""
    return False, f"equation not found ({len(want)} symbols; the output's math has {got})"


def in_text(test_tex: str, html: str) -> bool:
    """Whether `test_tex` appears in the plain text of `html` (with scripts and embedded math spans)."""
    want = symbols(tex_prepass.untag(test_tex), True)
    if not want:
        return False
    html = html.translate(eq_match.WIDTH).translate(fold.FRACTION_SLASH)
    cleaned, q, found = _spans_view(html)
    out: list[str] = []
    parts: dict[str, tuple[str, ...]] = {}
    end = 0
    for tex, display, q_start, q_end in found:
        lo, hi = q.source(q_start, q_end)
        if lo < end:
            continue
        parts[mark := chr(0xF0000 + len(parts))] = _span_symbols(tex, display)
        out += [cleaned[end:lo], mark]
        end = hi
    text = htmltree.text_with_scripts("".join(out) + cleaned[end:])
    text = case_fractions.fold_unicode_case_fractions(text)
    tokens = eq_match.big_operators(eq_match.text_tokens(text, parts))
    return eq_match.search(want, [eq_match.HARD, *tokens, eq_match.HARD], words=True)


# ------------------------------------------------------------------------------------------ span extraction


def _spans_view(html: str) -> tuple[str, views.Seq, list[tuple[str, bool, int, int]]]:
    """Extract math spans from `html` via `htmltree` + `views.reading` + `mathread.read_math`."""
    cleaned, mathml_map = htmltree.extract_mathml(html)
    q, parens, dollars = mathread.read_math(views.reading(views.Seq.tracking(cleaned)))
    s = q.s
    found: list[tuple[int, int, int, tuple[str, bool, int, int]]] = []
    if mathml_map:
        for mark, (xml_str, disp) in mathml_map.items():
            idx = s.find(mark)
            if idx >= 0:
                found.append((idx, 0, 0, (xml_str, disp, idx, idx + 1)))
    for m in _ENV_SPAN.finditer(s):
        found.append((m.start(), 0, 0, (m[0], True, m.start(), m.end())))
    end = 0
    for x in sorted((*parens, *dollars), key=lambda x: x.start):
        if x.start < end:
            continue
        end = x.end
        found.append((x.start, 1, x.start, (x.body, x.display, x.start, x.end)))
    out: list[tuple[str, bool, int, int]] = []
    taken = list(s)
    last_other, last_text = 0, 0
    for lo, in_text_flag, _, span in sorted(found, key=lambda f: f[:3]):
        if lo >= last_other and (in_text_flag or lo >= last_text):
            out.append(span)
            last_other, last_text = (
                (last_other, max(last_text, span[3])) if in_text_flag else (span[3], last_text)
            )
            taken[span[2] : span[3]] = "\x01" * (span[3] - span[2])
    masked = "".join(taken)
    pos = 0
    for chunk in re.split(r"([\n\u2029])", masked):
        n = len(chunk)
        if chunk and chunk not in ("\n", "\u2029") and "\x01" not in chunk and "$" not in chunk:
            seg_start = pos
            for k in range(pos + 1, pos + n + 1):
                at_end = k == pos + n
                tag_gap = (
                    not at_end
                    and q.lo is not None
                    and q.hi is not None
                    and q.lo[k] > q.hi[k - 1]
                    and "<" in cleaned[q.hi[k - 1] : q.lo[k]]
                )
                if at_end or tag_gap:
                    piece = masked[seg_start:k]
                    bare = case_fractions.fold_unicode_case_fractions(piece)
                    if _bare(tex := _SIGNED_EXPONENT.sub(r"^{\1\2}", tex_prepass.unitex(bare.strip()))):
                        out.append((tex, True, seg_start, k))
                    seg_start = k
        pos += n
    return cleaned, q, sorted(out, key=lambda x: x[2])


def _bare(tex: str) -> bool:
    if not _LATEX.search(tex) or "__" in tex:
        return False
    return not mathspans.has_bare_word(tex) and symbols(tex, True) is not None


def _span_symbols(tex: str, display: bool, legacy: bool = False) -> tuple[str, ...]:
    if tex.startswith("<math>"):
        return (
            eq_symbols.from_mathml(f'<math xmlns="http://www.w3.org/1998/Math/MathML">{tex[6:-7]}</math>')
            or ()
        )
    root = katexread.parse_equation_recovered(tex, display, legacy=legacy)
    if root is None:
        return ()
    got = eq_symbols.from_tree(root)
    if got is None:
        return ()
    return tuple(x for x in got if x != eq_symbols.ROW) if legacy and r"\begin" not in tex else got


def _piece_run(want: tuple[str, ...], tex: str) -> bool:
    text, piece_spans = tex_prepass.pieces(tex)
    if not piece_spans:
        return False
    lengths = [len(_span_symbols(text[a:b], True)) for a, b in piece_spans]
    for i in range(len(piece_spans)):
        for j in range(i, len(piece_spans)):
            if sum(lengths[i : j + 1]) > len(want) + 2:
                break
            got = _span_symbols(text[piece_spans[i][0] : piece_spans[j][1]], True)
            for part in (
                eq_symbols.unnumber(got),
                eq_symbols.unnumber(got)[:-1] if got[-1:] == ("·",) else (),
            ):
                if part and eq_match.search(want, [eq_match.HARD, *part, eq_match.HARD], exact=True):
                    return True
    return False


def _gap(text: str) -> list[str]:
    text = text.lstrip()
    punct = [eq_match.GAP + eq_symbols.PUNCT[text[0]]] if text[:1] in eq_symbols.PUNCT else []
    return [*punct, eq_match.SOFT if not text[len(punct) :].strip() else eq_match.HARD]
