"""Relations of the one LaTeX reader (Step 7c; M950, M951): `math/katexread.py` (KaTeX via `_pykatex`) is the
single cached LaTeX parser serving `equations`, `mathread` (text/exponent projection), and `texmarks` (format
marks). Both directions are tested, along with cache sharing and bounded cost on malformed TeX.
"""

import time

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, more_evidence, passes, relation
from omni_parse_bench.math import katexread, mathread
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import texmarks
from omni_parse_bench.scorers.unit_tests import layout_format, text_claims


def _fmt(
    before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None
):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def _present(gold: str):
    return text_claims.Present(text_claims.Text(gold, 0))


# (label, tex_html, equiv_html, test, expected) — both positive and negative directions
FORMAT_PAIRS = [
    (
        "mathbf-pos",
        r"<p>the $\mathbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "mathbf-neg",
        r"<p>the $\mathbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", absent="bold"),
        False,
    ),
    (
        "textbf-pos",
        r"<p>the $\textbf{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "boldsymbol-pos",
        r"<p>the $\boldsymbol{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="bold"),
        True,
    ),
    (
        "boldsymbol-not-italic",
        r"<p>the $\boldsymbol{total}$ due</p>",
        "<p>the <b>total</b> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        False,
    ),
    (
        "mathit-pos",
        r"<p>the $\mathit{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        True,
    ),
    (
        "mathit-neg",
        r"<p>the $\mathit{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", absent="italic"),
        False,
    ),
    (
        "textit-pos",
        r"<p>the $\textit{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        True,
    ),
    (
        "emph-pos",
        r"<p>the $\emph{total}$ due</p>",
        "<p>the <i>total</i> due</p>",
        _fmt("the ", "total", " due", kind="italic"),
        True,
    ),
    (
        "underline-pos",
        r"<p>the $\underline{total}$ due</p>",
        "<p>the <u>total</u> due</p>",
        _fmt("the ", "total", " due", kind="underline"),
        True,
    ),
    (
        "sout-pos",
        r"<p>the $\sout{total}$ due</p>",
        "<p>the <s>total</s> due</p>",
        _fmt("the ", "total", " due", kind="strike"),
        True,
    ),
    (
        "st-pos",
        r"<p>the $\st{total}$ due</p>",
        "<p>the <s>total</s> due</p>",
        _fmt("the ", "total", " due", kind="strike"),
        True,
    ),
    (
        "sub-pos",
        r"<p>the volume $V_1$ was</p>",
        "<p>the volume V<sub>1</sub> was</p>",
        _fmt("the volume V", "1", " was", kind="sub"),
        True,
    ),
    (
        "sub-neg",
        r"<p>the volume $V_1$ was</p>",
        "<p>the volume V<sub>1</sub> was</p>",
        _fmt("the volume V", "1", " was", absent="sub"),
        False,
    ),
    (
        "sup-pos",
        r"<p>value $x^{2}$ here</p>",
        "<p>value x<sup>2</sup> here</p>",
        _fmt("value x", "2", " here", kind="sup"),
        True,
    ),
    (
        "max-sub-pos",
        r"<p>peak $T_{\max}$ value</p>",
        "<p>peak T<sub>max</sub> value</p>",
        _fmt("peak T", "max", " value", kind="sub"),
        True,
    ),
    (
        "text-script-pos",
        r"<p>gas $\text{CO_2}$ level</p>",
        "<p>gas CO<sub>2</sub> level</p>",
        _fmt("gas CO", "2", " level", kind="sub"),
        True,
    ),
    (
        "text-script-neg",
        r"<p>gas $\text{CO_2}$ level</p>",
        "<p>gas CO<sub>2</sub> level</p>",
        _fmt("gas CO", "2", " level", absent="sub"),
        False,
    ),
    (
        "plain-no-italic",
        r"<p>the $total_1$ due</p><p><b>x</b></p>",
        "<p>the total<sub>1</sub> due</p><p><b>x</b></p>",
        _fmt("the ", "total", "1 due", absent="italic"),
        True,
    ),
    (
        "frac-no-script",
        r"<p>ratio $\frac{x}{y}_1$ end</p><p><b>x</b></p>",
        "<p>ratio x/y1 end</p><p><b>x</b></p>",
        _fmt(None, "1", None, kind="sub"),
        False,
    ),
]

TEXT_PAIRS = [
    ("frac", r"<p>ratio $\frac{1}{2}$ end</p>", "<p>ratio 1/2 end</p>", _present("ratio 1/2 end"), True),
    ("dfrac", r"<p>ratio $\dfrac{3}{4}$ end</p>", "<p>ratio 3/4 end</p>", _present("ratio 3/4 end"), True),
    ("tfrac", r"<p>ratio $\tfrac{5}{6}$ end</p>", "<p>ratio 5/6 end</p>", _present("ratio 5/6 end"), True),
    ("cfrac", r"<p>ratio $\cfrac{7}{8}$ end</p>", "<p>ratio 7/8 end</p>", _present("ratio 7/8 end"), True),
    (
        "cfrac-aligned",
        r"<p>ratio $\cfrac[l]{7}{8}$ end</p>",
        "<p>ratio 7/8 end</p>",
        _present("ratio 7/8 end"),
        True,
    ),
    ("sqrt", r"<p>val $\sqrt{x}$ end</p>", "<p>val √x end</p>", _present("val √x end"), True),
    ("cbrt", r"<p>val $\sqrt[3]{x}$ end</p>", "<p>val ∛x end</p>", _present("val ∛x end"), True),
    ("bar", r"<p>mean $\bar{x}$ end</p>", "<p>mean x\u0304 end</p>", _present("mean x\u0304 end"), True),
    ("hat", r"<p>est $\hat{x}$ end</p>", "<p>est x\u0302 end</p>", _present("est x\u0302 end"), True),
    ("ce-water", r"<p>sample $\ce{H2O}$ end</p>", "<p>sample H₂O end</p>", _present("sample H₂O end"), True),
    ("ce-wrong", r"<p>sample $\ce{H2O}$ end</p>", "<p>sample H₂O end</p>", _present("sample H₃O end"), False),
    ("backslash", r"<p>set $a \backslash b$ end</p>", "<p>set a∖b end</p>", _present("set a∖b end"), True),
    (
        "blacktriangle-small",
        r"<p>mark $a \blacktriangle b$ end</p>",
        "<p>mark a▴b end</p>",
        _present("mark a▴b end"),
        True,
    ),
    (
        "blacktriangle-large",
        r"<p>mark $a \blacktriangle b$ end</p>",
        "<p>mark a▲b end</p>",
        _present("mark a▲b end"),
        True,
    ),
]

ALL_PAIRS = FORMAT_PAIRS + TEXT_PAIRS


@relation(
    HOLDS,
    domain="34 LaTeX-vs-HTML/Unicode pairs (9 style commands, 5 script forms incl. \\text{CO_2}, "
    "plain/complex "
    "non-marks, 5 fraction styles incl. \\cfrac[l], roots, bars/hats, mhchem, backslash, \\blacktriangle) "
    "across format and present in both directions",
    pool=None,
)
@given(st.sampled_from(ALL_PAIRS))
def test_one_katex_reader_gives_text_and_format_marks_in_both_directions(case):
    """Text projection (`mathread`) and format marks (`texmarks`) both read from the one cached KaTeX tree
    (`math/katexread.py`), so every style, script, fraction, root, accent, chemical formula and symbol agrees
    with its HTML/Unicode equivalent in both positive and negative directions. [M950]
    Why it matters for a score: deleting pylatexenc and the hand-written `_seq`/`_argument` TeX parser ensures
    equations, text projections and format marks never disagree on what a LaTeX span says."""
    label, tex_html, equiv_html, test, expected = case
    v_tex = passes(test, tex_html)
    v_eq = passes(test, equiv_html)
    assert v_tex is expected, (label, tex_html, v_tex, expected)
    assert v_eq is expected, (label, equiv_html, v_eq, expected)
    assert v_tex is v_eq, (label, tex_html, equiv_html, v_tex, v_eq)


@more_evidence(pool=None)
def test_mathread_and_texmarks_share_one_cached_katex_parse():
    """`mathread.reading` and `texmarks.math_runs` reuse the same cached `katexread.parse_mathml` tree
    without invoking KaTeX a second time. [M950]
    Why it matters for a score: one cached parse per distinct span keeps pages with hundreds of math spans
    fast and guarantees text and marks come from the exact same KaTeX tree."""
    body = r"\mathrm{LC}_{50}"
    katexread.parse_mathml.cache_clear()
    katexread.to_text.cache_clear()
    mathread.reading.cache_clear()

    read = mathread.reading(f"${body}$")
    assert read == "LC50"
    before = katexread.parse_mathml.cache_info()
    runs = texmarks.math_runs(body)
    after = katexread.parse_mathml.cache_info()
    assert runs is not None
    assert after.misses == before.misses, (
        f"texmarks reparsed instead of hitting KaTeX cache: {before} -> {after}"
    )
    assert after.hits == before.hits + 1, f"expected one KaTeX cache hit: {before} -> {after}"


MALFORMED_TEX = [
    ("deep-braces", "<p>before $" + "{" * 200 + "x" + "}" * 200 + "$ after</p>"),
    ("deep-sqrt", "<p>before $" + "\\sqrt" * 200 + "{x}$ after</p>"),
    ("unclosed-left", "<p>before $" + "\\left(" * 100 + "x$ after</p>"),
]


@relation(
    HOLDS,
    domain="3 malformed TeX pages (200 nested braces, 200 nested \\sqrt, 100 unclosed \\left() timed "
    "under 1 s each",
    pool=None,
)
@given(st.sampled_from(MALFORMED_TEX))
def test_malformed_tex_is_bounded_under_one_second_and_never_raises(case):
    """Malformed or deeply nested TeX spans (`{` x 200, `\\sqrt` x 200, unclosed `\\left(` x 100) are bounded
    by `katexread.too_deep` and QuickJS limits: `reader.read`, `present` and `format` return cleanly in under
    1 s each without hanging or raising. [M951]
    Why it matters for a score: a broken model output with adversarial LaTeX must never stall a
    grading run."""
    label, html = case
    katexread.parse_mathml.cache_clear()
    katexread.to_text.cache_clear()
    mathread.reading.cache_clear()
    t0 = time.perf_counter()
    doc = reader.read(html)
    ok_p = passes(_present("before"), html)
    ok_f = passes(_fmt("before ", "x", " after", kind="bold"), html)
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0, (label, elapsed)
    assert doc.tokens and ok_p is True and ok_f is False
