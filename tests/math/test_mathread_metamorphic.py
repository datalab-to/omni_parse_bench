"""Unit tests for `mathread` statelessness, single-parse caching, and malformed TeX bounds."""

from hypothesis import given
from hypothesis import strategies as st
from metamorphic.common import passes
from support.work_lines import lines_run

from omni_parse_bench.math import katex, katexread, mathread
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader.records import QTY
from omni_parse_bench.scorers.unit_tests import format_marks as layout_format
from omni_parse_bench.scorers.unit_tests import schema


def _fmt(
    before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None
):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


@given(st.sampled_from([r"$\mathrm{A} \mathrm{B}$", r"$x \ge 0$", r"$a \times b$"]))
def test_mathread_keep_blanks_is_explicit_and_stateless(src):
    """`mathread.reading` threads `keep_blanks` as an explicit parameter without shared state."""
    a1 = mathread.reading(src, keep_blanks=False)
    b1 = mathread.reading(src, keep_blanks=True)
    a2 = mathread.reading(src, keep_blanks=False)
    b2 = mathread.reading(src, keep_blanks=True)
    assert a1 == a2 and b1 == b2
    assert mathread.math_to_text(src, keep_blanks=False) == a1
    assert mathread.math_to_text(src, keep_blanks=True) == b1


def test_a_maths_span_is_parsed_once_for_its_text_and_its_format_marks():
    """Reading a page parses each distinct maths span once: the text it draws and the format marks of each
    of its characters come from that one cached `katex.parse_mathml` tree."""
    body = r"\mathrm{LC}_{50}"
    katex.parse_mathml.cache_clear()
    katexread.clear_caches()
    mathread.reading.cache_clear()
    mathread.rendered_span.cache_clear()

    doc = reader.read(f"<p>The ${body}$ value.</p>")
    html = reader.read("<p>The LC<sub>50</sub> value.</p>")
    drawn = [(t.cls, t.canon, t.marks) for t in doc.tokens]
    assert drawn == [(t.cls, t.canon, t.marks) for t in html.tokens]
    assert (QTY, "50", (frozenset({"sub"}), frozenset({"sub"}))) in drawn
    info = katex.parse_mathml.cache_info()
    assert info.misses == 1, f"the span was parsed more than once: {info}"


MALFORMED_TEX = [
    ("deep-braces", "<p>before $" + "{" * 200 + "x" + "}" * 200 + "$ after</p>"),
    ("deep-sqrt", "<p>before $" + "\\sqrt" * 200 + "{x}$ after</p>"),
    ("unclosed-left", "<p>before $" + "\\left(" * 100 + "x$ after</p>"),
]

LINES = {"deep-braces": 6_500_000, "deep-sqrt": 10_000_000, "unclosed-left": 6_500_000}


@given(st.sampled_from(MALFORMED_TEX))
def test_malformed_tex_is_bounded_under_one_second_and_never_raises(case):
    """Malformed or deeply nested TeX spans are bounded by `tex_prepass.too_deep` and QuickJS limits."""
    label, html = case
    katex.parse_mathml.cache_clear()
    katexread.clear_caches()
    mathread.reading.cache_clear()

    def read():
        doc = reader.read(html)
        ok_p = passes(schema.Present(schema.Text("before", 0)), html)
        ok_f = passes(_fmt("before ", "x", " after", kind="bold"), html)
        return doc, ok_p, ok_f

    lines, (doc, ok_p, ok_f) = lines_run(read)
    assert lines <= LINES[label], (label, lines)
    assert doc.tokens and ok_p is True and ok_f is False
