"""`format` marks: what an inline style or a maths script does to marks, cell alignment of a span, and linear
work bounds (docs/scoring/format.md)."""

import dataclasses
import re
import string
import sys

import html5lib
import pytest
import unicodedata2 as unicodedata
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic import test_format_marks
from metamorphic.common import escaped, passes, pool_shard
from support.answers import TESTS, answer
from support.witness import witness_check
from support.work_lines import assert_linear_work

from omni_parse_bench import chain
from omni_parse_bench.reading import classes, fold, reader, views
from omni_parse_bench.reading.reader import BULLET, htmltree, records
from omni_parse_bench.scorers.unit_tests import format_marks as layout_format
from omni_parse_bench.scorers.unit_tests import schema, text_claims


def _read(html: str) -> fold.Marked:
    return fold.tokens_to_marked(reader.read(html).tokens)


def _check(html: str, before: str, span: str, after: str, wanted: tuple[str, ...], absent: tuple[str, ...]):
    return layout_format.format_mark(
        layout_format.Format(before or None, span, after or None, 0, wanted, absent),
        views.html(html),
    )


def _kinds(html, span, before="", after=""):
    """The marks `format` finds on `span` in `html`: whether sub and sup tests pass."""
    return {k: _check(html, before, span, after, (k,), ())[0] for k in ("sub", "sup")}


@pytest.mark.parametrize(
    "html",
    [
        "<p>the volume V<sub>1</sub> was</p>",
        "<p>the volume $V_1$ was</p>",
        "<p>the volume $V_{1}$ was</p>",
        r"<p>the volume \(V_1\) was</p>",
        r"<p>the volume \(V_{1}\) was</p>",
        "<p>the volume $$V_1$$ was</p>",
        r"<p>the volume \[V_1\] was</p>",
    ],
)
def test_a_subscript_in_maths_is_a_subscript(html):
    assert _kinds(html, "1", "the volume V", " was") == {"sub": True, "sup": False}


@pytest.mark.parametrize(
    "html, before, span",
    [
        ("$x^2$", "x", "2"),
        ("$x^{2}$", "x", "2"),
        ("<sup>2</sup>", "", "2"),
        ("$0.06^{a}$", "0.06", "a"),
        (r"$\mathrm{LC}_{50}$", "LC", "50"),
        (r"$\text{CO}_2$", "CO", "2"),
        (r"$\mathrm{LC}_{\mathrm{50}}$", "LC", "50"),
        ("$V_{12}$", "V", "12"),
        ("$V_{1,2}$", "V", "1,2"),
        ("$x_1^2$", "x1", "2"),
    ],
)
def test_scripts_in_maths_with_and_without_braces_and_with_text_bases(html, before, span):
    kind = "sup" if "^" in html or "sup" in html else "sub"
    assert _kinds(html, span, before)[kind]


def test_a_subscript_is_one_character_without_braces():
    assert _kinds("$V_12$", "1", "V")["sub"] and not _kinds("$V_12$", "12", "V")["sub"]


@pytest.mark.parametrize(
    "html", ["the volume $V_2$ was", "the volume $V_{12}$ was", "the volume V_1 was", "the volume $V^1$ was"]
)
def test_a_maths_script_that_differs_from_the_span_does_not_pass(html):
    assert not _kinds(html, "1", "the volume V", " was")["sub"]


def test_an_empty_script_makes_no_script_and_a_script_in_an_environment_is_read():
    # format.md: a span with no script makes no mark; every script TeX draws, on whatever base, is one
    assert not any(_kinds("$x_{}$", "1", "").values()) and not any(_kinds("$x_{}$", "x", "").values())
    assert _kinds(r"$\begin{matrix}a_1\end{matrix}$", "1", "")["sub"]
    assert not any(_kinds(r"$\begin{matrix}a_1\end{matrix}$", "a", "").values())


@pytest.mark.parametrize(
    "html, span, kind",
    [
        (r"$\frac{x}{y}_1$", "1", "sub"),
        (r"$\sqrt{x}_1$", "1", "sub"),
        (r"$\bar{x}_1$", "1", "sub"),  # format.md:104: a script on whatever base
        (r"$\hat{x}^2$", "2", "sup"),
        ("$x_{1_2}$", "1", "sub"),
        (r"$x_{\frac{1}{2}}$", "1", "sub"),
    ],
)
def test_a_script_beside_a_root_or_a_fraction_or_on_a_script_is_read_as_drawn(html, span, kind):
    """Proposition: a script after a root or a fraction, and a script on a script, is a lowered or raised
    character
    of what TeX draws (docs/scoring/format.md)."""
    assert _kinds(html, span, "")[kind]


def test_a_fraction_or_root_creates_no_sub_or_sup():
    for html in (r"$\frac{1}{2}$", r"$\sqrt{2}$", r"$\sqrt[3]{2}$"):
        with witness_check(locals()):
            assert not any(_kinds(html, "2", "").values())


def test_maths_makes_the_style_its_command_names_and_nothing_else():
    # one form: styled letter = element = LaTeX command
    for html, kind in (
        (r"the $\mathbf{total}$ due", "bold"),
        (r"the $\textit{total}$ due", "italic"),
        (r"the $\textbf{total}$ due", "bold"),
    ):
        with witness_check(locals()):
            assert _check(html, "the ", "total", " due", (kind,), ())[0], html
    m = _read(r"the $\mathrm{total}_1$ due")
    with witness_check(locals()):
        assert set().union(*m.marks) <= {"sub"}
    for kind in ("bold", "italic"):
        with witness_check(locals()):
            assert not _check(r"the $\mathrm{total}_1$ due", "the ", "total", " due", (kind,), ())[0]
    # A maths letter is drawn italic already, which is no mark: maths makes only the marks its commands name
    # (format.md, cases fm-latex-italic and fm-latex-absent-bold), so neither $total_1$ nor \mathit{total} is.
    for html in ("the $total_1$ due", r"the $\mathit{total}$ due"):
        with witness_check(locals()):
            assert not _check(html, "the ", "total", "", ("italic",), ())[0]


def test_mathit_marks_identically_in_both_orders_and_fractions():
    """\\mathit is italic on a digit (format.md, case fm-latex-italic), independent of order and fractions."""
    assert _check(r"$\sqrt{2}+\mathit{3}$", "√2+", "3", "", ("italic",), ())[0]
    assert _check(r"$\mathit{3}+\sqrt{2}$", "", "3", "+√2", ("italic",), ())[0]
    assert _check(r"$\frac{\mathit{3}}{2}$", "", "3", "/2", ("italic",), ())[0]
    assert _check(r"$\frac{2}{\mathit{3}}$", "2/", "3", "", ("italic",), ())[0]
    m1, m2 = _read(r"$\sqrt{a}+\mathit{3}$"), _read(r"$\mathit{3}+\sqrt{a}$")
    assert "italic" in m1.marks[m1.text.index("3")] and "italic" in m2.marks[m2.text.index("3")]


def test_an_absent_subscript_test_fails_on_a_maths_subscript():
    ok, why = _check("<p>the volume $V_1$ was</p>", "the volume V", "1", " was", (), ("sub",))
    assert not ok and "sub" in why


def test_prices_are_not_maths():
    assert not any(_kinds("it cost $5 and then $6_1", "5").values())


# --- regression rows

ABSENT_OTHERS = ("bold", "italic", "underline", "strike")


@pytest.mark.parametrize("kind", ABSENT_OTHERS)
@pytest.mark.parametrize(
    "html", ["<p>the total due</p><p>$x_1$</p>", r"<p>the total due</p><p>\(x^{2}\)</p>"]
)
def test_maths_is_no_mark_so_an_absent_bold_italic_underline_or_strike_test_passes(kind, html):
    # laws.md section 7b: an absent claim needs no mark anywhere on the page
    assert _check(html, "the ", "total", " due", (), (kind,))[0]


@pytest.mark.parametrize("kind", ["sub", "sup"])
def test_maths_is_evidence_for_an_absent_sub_or_sup_test(kind):
    ok, _ = _check("<p>the total due</p><p>$x_1^2$</p>", "the ", "total", " due", (), (kind,))
    assert ok


def test_a_real_mark_elsewhere_still_is_evidence_for_every_absent_test():
    for kind in ABSENT_OTHERS:
        with witness_check(locals()):
            assert _check("<p>the total due</p><p><b>x</b> $y_1$</p>", "the ", "total", " due", (), (kind,))[
                0
            ]


@pytest.mark.parametrize(
    "html, before, span, kind",
    [
        (r"$1.5 \times 10^{-3}$ m", "1.5×10", "-3", "sup"),
        (r"$5 \times 10^{5}$", "5×10", "5", "sup"),
        (r"$\sim 10^{5}$ K", "∼10", "5", "sup"),
        (r"$\pm 0.5\,\mathrm{cm}^{2}$", "±0.5cm", "2", "sup"),
        (r"$\mu m^2$", "μm", "2", "sup"),
        (r"$E = mc^{2} + \alpha$", "E=mc", "2", "sup"),
        (r"$\Delta T_c$", "ΔT", "c", "sub"),
        (r"$\left( x^2 \right)$", "(x", "2", "sup"),
        (r"$\epsilon_r$ end", "ε", "r", "sub"),
        (r"$\mu_0$", "μ", "0", "sub"),
        (r"$\sigma_{x}$", "σ", "x", "sub"),
        (r"$\beta_{1}$", "β", "1", "sub"),
        (r"$T_{\max}$", "T", "max", "sub"),
        (r"$\lambda_{\max}$", "λ", "max", "sub"),
    ],
)
def test_a_command_with_no_argument_is_a_symbol_and_the_scripts_around_it_are_read(html, before, span, kind):
    assert _check(html, before, span, "", (kind,), ())[0], _read(html)


def test_greek_in_maths_lines_up_with_the_letter_in_html():
    assert _read(r"$\epsilon_r$").text == _read("ε<sub>r</sub>").text


@pytest.mark.parametrize(
    "html, before, span, kind",
    [
        (r"$\mathrm{H_2O}$", "H", "2", "sub"),
        (r"$\mathrm{IC_{50}}$", "IC", "50", "sub"),
        (r"word${}^{a}$ note", "word", "a", "sup"),
        (r"${}^{14}\mathrm{C}$", "", "14", "sup"),
        ("$x _ 1$", "x", "1", "sub"),
        ("$x ^ 2$", "x", "2", "sup"),
        ("$x_ 1$", "x", "1", "sub"),
        (r"$\mathrm{H_2O}$", "H", "2", "sub"),
    ],
)
def test_scripts_inside_a_font_group_after_an_empty_base_and_after_spaces_are_read(html, before, span, kind):
    assert _check(html, before, span, "", (kind,), ())[0], _read(html)


def test_underscore_in_text_mode_takes_lossless_source_fallback():
    # D2: an underscore in \text{} is a TeX error, so the span reads as its written source without marks.
    m = _read(r"$\text{CO_2}$")
    assert m.text == r"\text{co_2}" and not any(m.marks)


@pytest.mark.parametrize(
    "html",
    [
        "<code>$a_1$</code>",
        "<pre>echo $a_1 $b_2</pre>",
        "<p><kbd>$a_1$</kbd></p>",
        "<samp>\\(a_1\\)</samp>",
        "<code>$a_1$",
        "<pre>\\[ a_1 \\]</pre>",
    ],
)
def test_maths_inside_code_is_not_read(html):
    out = _read(html)
    assert not any(m & {"sub", "sup"} for m in out.marks)
    assert not _check(html, "a", "1", "", ("sub",), ())[0]


def test_code_ends_where_it_closes_and_maths_after_it_is_read():
    html = "<code>$a_1$</code> and $b_2$"
    assert _check(html, "and b", "2", "", ("sub",), ())[0]
    assert not _check(html, "a", "1", "", ("sub",), ())[0]


@pytest.mark.parametrize("opener", ["\\[", "\\("])
def test_unclosed_maths_openers_are_read_in_one_pass(opener):
    from omni_parse_bench.math import mathread

    def body(n: int) -> str:
        return f"{opener} x_1 " * n

    sizes = (1000, 2000, 4000)
    # Measured: `spans` runs 27 lines at every size (13 of them the bare-line check); the whole read 1.78M
    # lines at 1000 openers (1.78k each)
    assert_linear_work(lambda n: lambda: mathread.spans(body(n)), sizes=sizes, per_unit=0.04)
    assert_linear_work(lambda n: lambda: _read("<p>" + body(n) + "</p>"), sizes=sizes, per_unit=3600)
    assert mathread.spans(body(20000)) == []
    out = _read("<p>" + body(20000) + "</p>")
    assert not any(out.marks)


def test_an_unclosed_opener_before_a_closed_span_does_not_hide_it():
    assert _check("\\( stray and $V_1$", "and V", "1", "", ("sub",), ())[0]


# --- `inserted`: read from `<ins>` only; bare `<ins>` is decoupled from `underline`


def _on(html: str, span: str = "total") -> frozenset[str]:
    out = _read(html)
    i = out.text.index(span)
    return out.marks[i]


def test_ins_is_inserted_and_not_underlined():
    assert _on("the <ins>total</ins> due") == {"inserted"}
    assert _on('the <ins style="text-decoration:underline">total</ins> due') == {"inserted", "underline"}


@pytest.mark.parametrize(
    "html",
    [
        "the <u>total</u> due",
        "the <sup>total</sup> due",
        "the ^total due",
        "the <del>total</del> due",
        'the <span style="text-decoration:underline">total</span> due',
        "the <mark>total</mark> due",
    ],
)
def test_nothing_but_ins_is_inserted(html):
    assert "inserted" not in _on(html)


def test_text_decoration_none_leaves_ins_inserted():
    assert _on('the <ins style="text-decoration:none">total</ins> due') == {"inserted"}


def test_inserted_runs_across_nested_and_crossed_marks():
    assert _on("the <ins><b>total</b></ins> due") == {"inserted", "bold"}
    # WHATWG HTML5 §13.2.4.3 (reader.md "One parser"): `<ins>` is not a formatting element, so `</i>`
    # closes `<ins>` and `<i>` without reopening `<ins>` (`total` is plain)
    assert _on("the <i><ins>big</i> total</ins> due", "big") == {"italic", "inserted"}
    assert _on("the <i><ins>big</i> total</ins> due", "total") == frozenset()


def test_ins_multi_mark_claims_and_ancestor_underline_cascade():
    # Multi-mark claims: `{inserted: True, underline: False}` and its symmetric counterpart
    assert _check(
        "<p>the <ins>total</ins> due</p>", "the ", "total", " due", ("inserted",), ("underline",)
    )[0]
    ok, why = _check(
        '<p>the <ins style="text-decoration:underline">total</ins> due</p>',
        "the ",
        "total",
        " due",
        ("inserted",),
        ("underline",),
    )
    assert not ok and why == "the span carries ['underline']"
    assert _check("<p>the <u>total</u> due</p>", "the ", "total", " due", ("underline",), ("inserted",))[0]
    ok2, why2 = _check(
        '<p>the <ins style="text-decoration:underline">total</ins> due</p>',
        "the ",
        "total",
        " due",
        ("underline",),
        ("inserted",),
    )
    assert not ok2 and why2 == "the span carries ['inserted']"

    # Ancestor-inherited underline & CSS cascade
    assert _on("the <u><ins>total</ins></u> due") == {"inserted", "underline"}
    assert _on("the <ins><u>total</u></ins> due") == {"inserted", "underline"}
    assert _on('the <u><ins style="text-decoration:none">total</ins></u> due') == {"inserted", "underline"}
    assert _on('the <ins><u style="text-decoration:none">total</u></ins> due') == {"inserted"}
    assert _on(
        'the <ins style="text-decoration:underline"><span style="text-decoration:none">total</span></ins> due'
    ) == {"inserted", "underline"}


def test_ins_underline_spill_decoupling_and_del_redlines():
    # Underline spill decoupling: bare `<ins>` around or adjacent to `<u>` never spills underline
    assert _check("<p><ins>the <u>total</u> due</ins></p>", "the ", "total", " due", ("underline",), ())[0]
    assert _check("<p>the <ins>total</ins> <u>due</u></p>", "total ", "due", "", ("underline",), ())[0]

    # Redline `<del>` + `<ins>` combinations (adjacent and nested)
    adj = "<p>the <del>old</del> <ins>total</ins> due</p>"
    assert _on(adj, "old") == {"strike"}
    assert _on(adj, "total") == {"inserted"}
    assert _check(adj, "the ", "total", " due", ("inserted",), ("underline", "strike"))[0]
    assert _on("<p>the <del><ins>total</ins></del> due</p>") == {"strike", "inserted"}
    assert _on("<p>the <ins><del>total</del></ins> due</p>") == {"strike", "inserted"}


def test_inserted_is_a_kind():
    from omni_parse_bench.reading import classes

    assert "inserted" in classes.FORMAT_MARK_KINDS


# --- `inserted` is no evidence for the absent tests of the other kinds (M52c): their verdicts are the
# same as before `inserted` existed, on every page

OLD_KINDS = ("bold", "italic", "underline", "strike", "sup", "sub")


@pytest.mark.parametrize("kind", OLD_KINDS)
@pytest.mark.parametrize(
    "html",
    [
        '<p>the <ins style="text-decoration:none">total</ins> due</p>',  # on the span
        '<p>the total due</p><p><ins style="text-decoration:none">x</ins></p>',  # elsewhere
    ],
)
def test_an_ins_with_no_underline_is_no_mark_so_an_absent_test_of_an_old_kind_passes(kind, html):
    assert _check(html, "the ", "total", " due", (), (kind,))[0]


@pytest.mark.parametrize("kind", OLD_KINDS)
def test_a_plain_ins_passes_absent_tests_of_other_marks(kind):
    assert _check("<p>the total due</p><p><ins>x</ins></p>", "the ", "total", " due", (), (kind,))[0]
    assert _check("<p>the <ins>total</ins> due</p>", "the ", "total", " due", (), (kind,))[0]


def test_any_mark_is_evidence_for_an_absent_inserted_test():
    for html in (
        "<p>the total due</p><p><b>x</b></p>",
        '<p>the total due</p><p><ins style="text-decoration:none">x</ins></p>',
    ):
        with witness_check(locals()):
            assert _check(html, "the ", "total", " due", (), ("inserted",))[0]
    # and none is needed (laws.md section 7b)
    assert _check("<p>the total due</p>", "the ", "total", " due", (), ("inserted",))[0]


@pytest.mark.parametrize("kind", ["bold", "italic", "underline", "strike", "sup", "sub", "inserted"])
def test_code_is_evidence_for_an_absent_code_test_only(kind):
    html = "<p>the total due</p><pre>x = 1</pre>"
    page = _read(html)
    assert _check(html, "the ", "total", " due", (), (kind,))[0] is True  # no mark of that kind, none needed
    assert _check(html, "the ", "total", " due", (), ("code",))[0] is True
    assert not any(m - {"code"} for m in page.marks)


@pytest.mark.parametrize("exact", [False, True])
def test_a_sans_serif_bold_letter_is_its_own_symbol_and_is_drawn_bold(exact):
    """Proposition: A maths font is a distinct symbol and upright is italic: a sans-serif alphabet is its own
    cell, so
    the plain `total` is not found in the same word in sans-serif bold at any point; the page is what it
    draws (D3), so a bold test spelled in those letters passes."""
    from omni_parse_bench.scorers.unit_tests import schema

    span = "".join(chr(0x1D5EE + ord(c) - ord("a")) for c in "total")
    html = f"<p>the {span} due</p>"
    found = text_claims.present(schema.Present(schema.Text("total", 0, (), exact)), views.html(html))[0]
    assert found is False
    assert _check(html, "the ", span, " due", ("bold",), ())[0] is True


def test_a2_raised_forms_in_sup_wrapper_give_same_verdict():
    """A2: `<sup>x²</sup>`, `<sup>x<sup>2</sup></sup>`, and `<sup>$x^2$</sup>` give the same verdict."""
    from omni_parse_bench.scorers.unit_tests import schema

    pages = ("<p><sup>x²</sup></p>", "<p><sup>x<sup>2</sup></sup></p>", "<p><sup>$x^2$</sup></p>")
    for claim in ("x^2", "x²", "<sup>x^2</sup>", "<sup>x²</sup>", "y^2"):
        verdicts = [
            text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(p))[0] for p in pages
        ]
        assert verdicts[0] == verdicts[1] == verdicts[2], (claim, verdicts)
    for need in (("sup",), ("bold",)):
        fmt_verdicts = [_check(p, "x", "2", "", need, ())[0] for p in pages]
        assert fmt_verdicts[0] == fmt_verdicts[1] == fmt_verdicts[2], (need, fmt_verdicts)


def _found(page: str, before: str, span: str, after: str) -> bool:
    t = layout_format.Format(before=before, span=span, after=after, max_diffs=0, marks=("bold",), absent=())
    return layout_format.format_mark(t, views.html(page))[0]


def test_format_reads_the_marks_of_the_span_and_the_words_around_it():
    p = layout_format.Format("the ", "total", " due", 0, ("bold",), ())
    assert layout_format.format_mark(p, views.html("<p>the <b>total</b> due</p>")) == (True, "")
    assert layout_format.format_mark(p, views.html("<p>the total due</p>")) == (
        False,
        "the span lacks ['bold']",
    )
    assert layout_format.format_mark(p, views.html("<p><b>the total due</b></p>")) == (
        False,
        "['bold'] runs onto the text around the span",
    )
    assert layout_format.format_mark(p, views.html("<p>nothing</p>")) == (
        False,
        "the context is not in the output",
    )
    no = p._replace(marks=(), absent=("bold",))
    assert layout_format.format_mark(no, views.html("<p>the total due</p><p><b>x</b></p>")) == (True, "")
    assert layout_format.format_mark(no, views.html("<p>the total due</p>"))[0] is True
    assert layout_format.format_mark(no, views.html("<p>the <b>total</b> due</p>")) == (
        False,
        "the span carries ['bold']",
    )


def test_format_does_not_change_what_a_text_test_reads():
    page = views.html("<p>Total <b>due</b> <sup>1</sup></p>")
    assert text_claims.found(schema.Text("Total due", 0), page) == (True, "")
    assert layout_format.format_mark(layout_format.Format("Total ", "due", None, 0, ("bold",), ()), page)[0]
    assert not layout_format.format_mark(
        layout_format.Format("Total ", "due", None, 0, ("italic",), ()), page
    )[0]


@pytest.mark.parametrize("conjunct", ["ल्क", "क्ष", "ക്ക", "ស្ក"])
def test_a_conjunct_is_found_where_the_letters_are_matched_by_cells(conjunct):
    assert _found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", conjunct, " y")
    assert _found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", conjunct, " y") == _found(
        f"<p>i <b>{conjunct}</b> y</p>", "i ", conjunct, " y"
    )


@pytest.mark.parametrize("conjunct, changed", [("ल्क", "ल्ख"), ("ക്ക", "ക്ഷ"), ("ស្ក", "ស្ខ")])
def test_a_changed_conjunct_still_fails(conjunct, changed):
    assert not _found(f"<p>I <b>{conjunct}</b> y</p>", "ı ", changed, " y")


def _cells(text: str, *, gold: bool) -> list[tuple[str, str]]:
    toks = chain.tokens_of_gold(text) if gold else chain.tokens_of_output(text)
    out = []
    for c in chain.cells(toks, chain.WORDS, gold=gold, keep_marks=True):
        if not gold and toks[c.tok].cls == BULLET:
            continue
        if (
            c.kind == "c"
            and classes.is_alnum(c.sym[:1])
            and not (classes.is_digit(c.sym[:1]) and not classes.is_decimal(c.sym[:1]))
            and sum(classes.is_alnum(ch) for ch in fold.fold_chars(c.sym)) == 1
        ):
            out.append((c.sym, c.kind))
        else:
            for ch in fold.fold_chars(c.sym):
                if classes.is_alnum(ch):
                    out.append((ch, "c"))
    return out


@pytest.mark.parametrize("end", [")", "?"])
def test_a_maths_script_digit_is_the_digit_of_the_sub_and_sup_forms(end):
    assert _cells(f"x{end}$_{{2}}$", gold=False) == _cells(f"x{end}<sub>2</sub>", gold=False)
    assert _cells(f"x{end}$^{{2}}$", gold=False) == _cells(f"x{end}<sup>2</sup>", gold=False)
    assert _cells(f"x{end}$_{{2}}$", gold=False) == _cells(f"x{end}$_{{2}}$", gold=True)


@pytest.mark.parametrize("end", [")", "?"])
def test_a_wrong_script_digit_still_differs(end):
    assert _cells(f"x{end}$_{{3}}$", gold=False) != _cells(f"x{end}<sub>2</sub>", gold=False)
    assert not _found(f"<p>ab<i>x</i>{end}$_{{3}}$ y</p>", "ab", "x", f"{end}₂ y")


def test_a_dotted_capital_i_is_not_the_plain_capital_i():
    assert not _found("<p>a <b>ISTANBUL</b> y</p>", "a ", "İSTANBUL", " y")
    assert _found("<p>a <b>ıstanbul</b> y</p>", "a ", "ISTANBUL", " y")


@pytest.mark.parametrize("accented", ["é", "é"])
def test_a_letter_with_its_accent_stays_one_cell(accented):
    c_a, c_e = _cells(f"a {accented}", gold=True)
    assert c_a == ("a", "c") and c_e == ("é", "c")
    assert not _found("<p>a <b>e</b> y</p>", "a ", accented, " y")
    assert _found(f"<p>a <b>{accented}</b> y</p>", "a ", accented, " y")


def test_format_mark_on_large_page_is_linear_in_counted_work():
    page = "<p>" + ("ab " * 50_000) + "<b>target</b> end</p>"
    t = layout_format.Format(
        before="ab ", span="target", after=" end", max_diffs=0, marks=("bold",), absent=()
    )

    def run(n: int):
        small = "<p>" + ("ab " * n) + "<b>target</b> end</p>"
        return lambda: layout_format.format_mark(t, views.html(small))

    assert_linear_work(run, (1000, 2000), per_unit=9200)
    assert layout_format.format_mark(t, views.html(page))[0]


def test_format_mark_skips_footnote_mark_digits_between_words():
    page = "<p>the <b>one</b><sup>2</sup> two</p>"
    t = layout_format.Format(before="the ", span="one", after=" two", max_diffs=0, marks=("bold",), absent=())
    assert layout_format.format_mark(t, views.html(page))[0]


@settings(deadline=None)
@given(
    want=st.text("ab0123", min_size=1, max_size=6),
    text=st.text("ab0123", min_size=1, max_size=20),
)
@example("01", "0123")
@example("ab", "aab")
def test_format_mark_bold_span_matches_digit_boundary_oracle(want: str, text: str):
    pat = re.compile(re.escape(want))
    ref = bool(pat.search(text)) and not (
        all(classes.is_digit(c) for c in want)
        and all(classes.is_digit(c) for c in text)
        and len(want) < len(text)
    )
    t = layout_format.Format(before="", span=want, after="", max_diffs=0, marks=("bold",), absent=())
    assert layout_format.format_mark(t, views.html(f"<p><b>{text}</b></p>"))[0] is ref


def test_format_mark_adversarial_digit_runs_is_linear():
    t1 = layout_format.Format(
        before="123456789012345x", span="target", after="", max_diffs=0, marks=("italic",), absent=()
    )
    t2 = layout_format.Format(
        before="123456789012345", span="target", after="", max_diffs=0, marks=("italic",), absent=()
    )

    def adversarial(n: int):
        p1 = views.html("<p><b>" + ("0123456789" * n) + "</b></p>")
        p2 = views.html("<p><b>" + ("1" * (10 * n)) + "</b></p>")
        return lambda: (layout_format.format_mark(t1, p1), layout_format.format_mark(t2, p2))

    assert_linear_work(adversarial, (500, 1000, 2000))
    r1, r2 = adversarial(10_000)()
    assert not r1[0] and not r2[0]


def _format_work(rows: int) -> tuple[int, int, bool]:
    page = "<p><i>FCA441</i></p>" + "".join(
        f"<p>136/136 136/138 120/124 118/122 140/144 row{k}</p>" for k in range(rows)
    )
    t = layout_format.Format(
        before=" 136/136 136/138 120/124 ",
        span="FCA441",
        after=" ATCGGTAGGTAGGTAGATATAG;",
        max_diffs=0,
        marks=("italic",),
        absent=(),
    )
    views_html = views.html(page)
    lines = [0]

    def line_counter(frame, event, arg):
        lines[0] += event == "line"
        return line_counter

    def tracer(frame, event, arg):
        return line_counter if frame.f_code.co_filename.endswith(("numtext.py", "format_marks.py")) else None

    sys.settrace(tracer)
    try:
        passed, _ = layout_format.format_mark(t, views_html)
    finally:
        sys.settrace(None)
    return lines[0], len(page), passed


def test_format_mark_on_numeric_table_page_is_bounded():
    small, small_len, passed_small = _format_work(90)
    large, large_len, passed_large = _format_work(180)
    assert not passed_small and not passed_large
    with witness_check(locals()):
        assert small <= 30 * small_len, (small, small_len)
    with witness_check(locals()):
        assert large <= 2.5 * small, (small, large)


LETTERS = st.text(string.ascii_lowercase, min_size=3, max_size=7)

TRIPLE = st.lists(LETTERS, min_size=3, max_size=3, unique=True).map(
    lambda ws: (ws[0] + " ", ws[1], " " + ws[2])
)


def _fmt(
    before: str | None, span: str, after: str | None, kind: str | None = None, absent: str | None = None
):
    return layout_format.Format(before, span, after, 0, (kind,) if kind else (), (absent,) if absent else ())


def _token_flat(doc: records.Document) -> tuple[str, tuple[frozenset[str], ...]]:
    """Flatten `doc.tokens` via `fold.tokens_to_marked` and verify `len(t.marks)` on every token."""
    for t in doc.tokens:
        s = t.text
        assert len(t.marks) == len(s), f"len(marks)={len(t.marks)} != len({s!r})={len(s)} on {t!r}"
    m = fold.tokens_to_marked(doc.tokens)
    return m.text, m.marks


def _non_mark_fields(t: reader.Token) -> tuple:
    return tuple(getattr(t, f.name) for f in dataclasses.fields(reader.Token) if f.name != "marks")


def test_marks_read_reuses_the_readers_cached_parse_without_reparsing(monkeypatch):
    """`format_mark` reuses the reader's cached parse of the output HTML without reparsing it.

    Gold/claim strings intentionally go through `reader.tokenize` -> `htmltree.parse_readonly`
    (docs/scoring/reader.md "One reader"), so the invariant is that the output HTML `h` itself is
    never re-sent to `html5lib.parse` during `format_mark`."""
    h = "<p>the <b>total</b> due and <i>tax</i></p>"
    htmltree.parse_readonly.cache_clear()
    views.html.cache_clear()
    v = views.html(h)
    parsed_docs: list[str] = []
    orig_parse = html5lib.parse

    def _spy(doc, *args, **kwargs):
        parsed_docs.append(doc)
        return orig_parse(doc, *args, **kwargs)

    monkeypatch.setattr(html5lib, "parse", _spy)
    ok, _ = layout_format.format_mark(_fmt("the ", "total", " due", kind="bold"), v)
    ok2, _ = layout_format.format_mark(_fmt("and ", "tax", None, kind="italic"), v)
    assert ok and ok2
    assert h not in parsed_docs, f"format_mark reparsed output HTML instead of reusing cache: {parsed_docs}"


@pytest.mark.parametrize(
    "digits",
    [
        "١٢",  # Arabic-Indic
        "۱۲",  # Extended Arabic-Indic (Persian)
        "१२",  # Devanagari
        "๑๒",  # Thai
    ],
)
def test_format_mark_order_and_digits_preserve_verdicts_without_reparsing(monkeypatch, digits):
    """Metamorphic relation (both directions): reordering two format checks and transliterating
    digits across Arabic-Indic, Persian, Devanagari, and Thai preserve verdicts and never reparse
    the output HTML."""
    h = f"<p>the <b>total {digits}</b> due and <i>tax</i></p>"
    h_ascii = "<p>the <b>total 12</b> due and <i>tax</i></p>"
    v, v_ascii = views.html(h), views.html(h_ascii)
    f_num = _fmt("the ", f"total {digits}", " due", kind="bold")
    f_num_ascii = _fmt("the ", "total 12", " due", kind="bold")
    f_tax = _fmt("and ", "tax", None, kind="italic")
    f_tax_absent = _fmt("and ", "tax", None, absent="italic")

    parsed_docs: list[str] = []
    orig_parse = html5lib.parse

    def _spy(doc, *args, **kwargs):
        parsed_docs.append(doc)
        return orig_parse(doc, *args, **kwargs)

    monkeypatch.setattr(html5lib, "parse", _spy)
    # Forward and reversed evaluation order yield identical verdicts.
    r_fwd = (layout_format.format_mark(f_num, v), layout_format.format_mark(f_tax, v))
    r_rev = (layout_format.format_mark(f_tax, v), layout_format.format_mark(f_num, v))
    assert r_fwd == (r_rev[1], r_rev[0])
    assert r_fwd[0][0] is True and r_fwd[1][0] is True
    # Positive/negative direction and digit-script invariance agree with ASCII.
    assert layout_format.format_mark(f_num, v)[0] == layout_format.format_mark(f_num_ascii, v_ascii)[0]
    assert layout_format.format_mark(f_tax_absent, v)[0] is False
    assert h not in parsed_docs and h_ascii not in parsed_docs


@given(
    st.lists(st.tuples(st.sampled_from(test_format_marks.PIECES), LETTERS), min_size=1, max_size=6),
    st.lists(test_format_marks._tree(3), min_size=1, max_size=4),
    TRIPLE,
    st.integers(0, 27),
)
def test_token_marks_match_marks_read_on_whatwg_pieces_and_tree_domains(pieces, trees, triple, case_idx):
    """On every page in `PIECES`, every WHATWG-equivalent pair, and every nested-mark tree, each token
    character's `Token.marks` matches the WHATWG tree's marks identically for page and gold."""
    pieces_html = "".join(piece.format(w=w) for piece, w in pieces)
    got_out = _token_flat(reader.read(pieces_html))
    got_gold = _token_flat(reader.read(pieces_html))
    assert got_out == got_gold, (pieces_html, got_out, got_gold)
    assert got_out[0] == fold.fold_chars(reader.read(pieces_html).text)

    tree_html = "<p>" + "".join(test_format_marks._html(t) for t in trees) + "</p>"
    body = html5lib.parse(tree_html, treebuilder="etree", namespaceHTMLElements=False, scripting=True).find(
        "body"
    )
    expected_words = test_format_marks._expected_et(body)
    expected_text = "".join(w for w, _ in expected_words)
    expected_marks = tuple(mk for w, mk in expected_words for _ in w)
    for _out in (True, False):
        got = _token_flat(reader.read(tree_html))
        with witness_check(locals()):
            assert got == (expected_text, expected_marks), (tree_html, got, expected_words)

    before, span, after = triple
    label, raw_html, canon_html, _, _ = test_format_marks._whatwg_cases(before, span, after)[case_idx]
    for _out in (True, False):
        got_raw = _token_flat(reader.read(raw_html))
        got_canon = _token_flat(reader.read(canon_html))
        with witness_check(locals()):
            assert got_raw == got_canon, (label, raw_html, canon_html, got_raw, got_canon)




_STYLE_SPECS = [
    ("bold", '<span style="font-weight:bold">{}</span>', '<span style="font-weight:normal">{}</span>'),
    ("italic", '<span style="font-style:italic">{}</span>', '<span style="font-style:normal">{}</span>'),
    (
        "underline",
        '<span style="text-decoration:underline">{}</span>',
        '<span style="text-decoration:none">{}</span>',
    ),
    (
        "sup",
        '<span style="vertical-align:super">{}</span>',
        '<span style="vertical-align:baseline">{}</span>',
    ),
    ("sub", '<span style="vertical-align:sub">{}</span>', '<span style="vertical-align:baseline">{}</span>'),
]






def test_format_scorer_agrees_with_token_marks_across_real_fixture_format_tests():
    """Every fixture `format` test passes on its own answer via `layout_format.format_mark` and gets the
    opposite verdict on the unmarked plain page."""
    fmt_tests = [t for t in pool_shard(TESTS) if t.test_type == "format"]
    for t in fmt_tests:
        ans = answer(t)["html"]
        with witness_check(locals()):
            assert passes(t.params, ans), (t.id, t.params, ans)
        plain = (
            f"<p>{escaped(t.params.before or '')}{escaped(t.params.span)}{escaped(t.params.after or '')}</p>"
        )
        raised = {"sup": "<super>", "sub": "<sub>"}
        if t.params.marks and all(
            any(unicodedata.decomposition(c).startswith(raised.get(m, "?")) for m in t.params.marks)
            for c in t.params.span
        ):
            with witness_check(locals()):
                assert passes(t.params, plain), (t.id, plain)
        elif t.params.marks:
            with witness_check(locals()):
                assert not passes(t.params, plain), (t.id, plain)
        else:
            ev = test_format_marks.elsewhere(t.params.absent[0])
            with witness_check(locals()):
                assert passes(t.params, plain + ev), (t.id, plain + ev)
            with witness_check(locals()):
                assert passes(t.params, plain), (t.id, plain)
            tag = {"bold": "b", "italic": "i", "underline": "u", "strike": "s"}.get(t.params.absent[0])
            if tag:
                hit = test_format_marks.page(
                    t.params.before or "", t.params.span, t.params.after or "", f"<{tag}>{{}}</{tag}>"
                )
                with witness_check(locals()):
                    assert not passes(t.params, hit), (t.id, hit)
