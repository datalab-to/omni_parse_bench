"""`match` maths propositions: KaTeX equivalences, inline/display equations, fonts, operators,
roots, matrices, and array layout (`docs/scoring/laws.md` §3)."""

from __future__ import annotations

import itertools

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from support import tex_symbol_cases as texsymbols

from omni_parse_bench import chain
from omni_parse_bench.math import katexread, mathspans
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    repeat,
    schema,
    text_claims,
)

from .conftest import witness_check, witness_note
from .registry import (
    CountingScorer,
    check_witness,
    esc,
    load_examples_json,
    mismatch,
    mk_test,
    run_examples,
    run_law,
    verdict_word,
)

_OPB_BLANKS = st.sampled_from(["", " ", "\xa0", "  ", "\n"])

_OPB_ANYWHERE = ["×", "÷", "≤", "≥", "≠", "≈"]

KATEX_EQUIVALENCE_EXAMPLES = load_examples_json("katex_equivalences.json")

INLINE_MATH_TEXT_EXAMPLES = load_examples_json("inline_math_text.json")

DISPLAY_PIECE_EXAMPLES = {
    "single_quad_piece_of_display": {
        "claim": mk_test("ex_dp_1", "present", {"content": {"latex": "2y=3"}}),
        "html": r"<p>$$x=1 \quad 2y=3$$</p>",
        "expect": True,
    },
    "two_contiguous_quad_pieces_of_display": {
        "claim": mk_test("ex_dp_2", "present", {"content": {"latex": r"2y=3 \quad 3z=5"}}),
        "html": r"<p>$$x=1 \quad 2y=3 \quad 3z=5$$</p>",
        "expect": True,
    },
}

MATH_STOP_EXAMPLES = {
    "trailing_full_stop_in_linear_equation": {
        "claim": mk_test("ex_ms_1", "present", {"content": {"latex": "x+1=0"}}),
        "html": "<p>$x + 1 = 0.$</p>",
        "expect": True,
    },
    "trailing_full_stop_beside_square_root": {
        "claim": mk_test("ex_ms_2", "present", {"content": {"latex": r"f = \sqrt{n} = 0"}}),
        "html": r"<p>$f = \sqrt{n} = 0.$</p>",
        "expect": True,
    },
}

@given(
    st.integers(1, 99),
    st.integers(1, 99),
    st.sampled_from(["a", "b", "x", "y", "n"]),
    st.sampled_from(["a", "b", "x", "y", "n"]),
)
def test_padded_minus_plus_formula_span_matches_like_plus_minus(n1, n2, a, b):
    """A padded inline math span with ∓ is read as a formula span, unlike stray currency spans."""
    assert text_claims.present(
        schema.Present(schema.Text(f"{n1} ∓ {n2}", 0)), views.html(f"<p>$ {n1} ∓ {n2} $</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(f"{a} ∓ {b}", 0)), views.html(f"<p>$ {a} ∓ {b} $</p>")
    )[0]
    assert mathspans._stray_currency(f"{n1} - {n2}")
    assert mathspans._stray_currency(f"{n1} / {n2}")
    assert not mathspans._stray_currency(f"{n1} ∓ {n2}")

_TEX_COMMANDS = sorted(texsymbols.SYMBOLS)

_TEX_WRAPPERS = ["${}$", "$${}$$", "\\({}\\)", "\\[{}\\]"]

@example(command="neg", wrapper="${}$", operand="p")
@given(st.sampled_from(_TEX_COMMANDS), st.sampled_from(_TEX_WRAPPERS), st.sampled_from(["p", "xy", "A"]))
def test_a_symbol_in_latex_and_its_character_are_the_same_to_a_text_test(command, wrapper, operand):
    """A LaTeX symbol in math and its KaTeX-rendered Unicode character match in either direction."""
    char = katexread.to_text(f"\\{command}").strip()
    latex, written = f"{operand} \\{command} {operand}", f"{operand}{char}{operand}"
    assert text_claims.present(
        schema.Present(schema.Text(written, 0)),
        views.html(f"<p>{wrapper.replace('{}', latex)}</p>"),
    )[0]
    assert text_claims.present(
        schema.Present(schema.Text(f"${latex}$", 0)), views.html(f"<p>{written}</p>")
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Text(written, 0)), views.html(f"<p>{operand}{operand}</p>")
    )[0]
    other = f"{operand} \\partial {operand}"
    assert not text_claims.present(
        schema.Present(schema.Text(written, 0)),
        views.html(f"<p>{wrapper.replace('{}', other)}</p>"),
    )[0]

@given(
    st.sampled_from(list(texsymbols.TEXT)),
    st.sampled_from(_TEX_WRAPPERS),
    st.sampled_from(["if", "and", "then"]),
)
def test_text_in_math_reads_as_text_whatever_the_command(command, wrapper, word):
    """Folded in \\mbox, \\texttt, \\textsf, \\textmd, and \\textup read as plain text."""
    target = f"x{word} y"
    body = f"x \\{command}{{{word} }} y"
    page = f"<p>{wrapper.replace('{}', body)}</p>"
    same = f"<p>{wrapper.replace('{}', body.replace(command, 'text'))}</p>"
    assert text_claims.present(schema.Present(schema.Text(target, 0)), views.html(same))[0]
    assert text_claims.present(schema.Present(schema.Text(target, 0)), views.html(page))[0]
    assert not text_claims.present(schema.Present(schema.Text(target, 0)), views.html("<p>x y</p>"))[0]

_EDGE_OPERATORS = ["+", "-", r"\times", r"\cdot", "/"]

def test_a_latex_claim_matches_a_whole_expression_never_across_an_operator_at_either_edge():
    """`a=b` is not in `a=b+c` or `c+a=b`; a stop, a comma or a neighbouring span does not continue it."""

    def found_latex(claim, html):
        return text_claims.present(schema.Present(schema.Latex(claim)), views.html(html))[0]

    law = 'Proposition "A LaTeX claim matches a whole expression, never across an operator at either edge"'
    for op in _EDGE_OPERATORS:
        for html in (f"<p>$a=b {op} c$</p>", f"<p>$c {op} a=b$</p>"):
            got = found_latex("a=b", html)
            with witness_check(locals()):
                assert not got, f"{law} broke: `a=b` wrongly found in {html!r}"
        for html in (f"<p>$a=b$ $ {op} c$</p>", f"<p>$c {op}$ $a=b$</p>"):
            got = found_latex("a=b", html)
            with witness_check(locals()):
                assert got, f"{law} broke: `a=b` not found in {html!r}, a span border is an expression border"
    for html in ("<p>$a=b.$</p>", "<p>$x=1, a=b$</p>", "<p>$a=b, c$</p>"):
        got = found_latex("a=b", html)
        with witness_check(locals()):
            assert got, f"{law} broke: `a=b` not found in {html!r}, a stop or comma ends an expression"
    got = found_latex("-a=b", "<p>$x$ $-a=b$</p>"), found_latex("-a=b", "<p>$x-a=b$</p>")
    with witness_check(locals()):
        assert got == (True, False), f"{law} broke: a signed equation after another span, got {got}"

def _block_tags() -> list[str]:
    from omni_parse_bench.reading.reader import htmltree

    # (table structure, the document's own tags, a void element and the form controls take part in no inline
    # run)
    structural = {"html", "body", "table", "thead", "tbody", "tfoot", "tr", "td", "th", "caption", "hr"}
    structural |= {"option", "select", "textarea"}
    return sorted(htmltree.LINE_BREAKING_TAGS - structural)

def _equation_beside_block(tag: str, form: str) -> tuple[str, str]:
    inner = {"math": "$x = 1$", "text": "x = 1", "alt": "<img alt='x = 1'>"}[form]
    return f"<div>{inner}<{tag}>c</{tag}></div>", f"<div><{tag}>c</{tag}>{inner}</div>"

@pytest.mark.parametrize("form", ["math", "text", "alt"])
@pytest.mark.parametrize("image", ["<img src='a.png'>", "<img src='a.png' alt='q'>"])
def test_an_image_beside_an_equation_is_a_boundary_of_it(image, form):
    """Proposition: A LaTeX claim matches a whole expression, never across an operator at either edge (an
    image floats: it is a boundary of the text as for every claim, so `x = 1` is found beside `<img>c`
    as beside `<p>c`, written as maths, text or an image's alt text)."""
    inner = {"math": "$x = 1$", "text": "x = 1", "alt": "<img alt='x = 1'>"}[form]
    for page in (f"<div>{inner}{image}c</div>", f"<div>c{image}{inner}</div>"):
        with witness_check(locals()):
            from omni_parse_bench.scorers.unit_tests import figure

            if form == "alt":
                got = figure.figure_text(figure.FigureText(schema.Latex("x = 1")), views.html(page))[0]
            else:
                got = text_claims.present(schema.Present(schema.Latex("x = 1")), views.html(page))[0]
            assert got, page

@pytest.mark.parametrize("form", ["math", "text", "alt"])
@pytest.mark.parametrize("tag", _block_tags())
def test_a_block_element_beside_an_equation_is_a_boundary_of_it(tag, form):
    """Proposition: A LaTeX claim matches a whole expression, never across an operator at either edge (a block
    element, every line-breaking tag of the reader, ends an equation: `x = 1` is found beside `<figcaption>c`
    as beside `<p>c`; written as maths, as text or as an image's alt text)."""
    for page in _equation_beside_block(tag, form):
        with witness_check(locals()):
            if form == "alt":
                from omni_parse_bench.scorers.unit_tests import figure

                got = figure.figure_text(figure.FigureText(schema.Latex("x = 1")), views.html(page))[0]
            else:
                got = text_claims.present(schema.Present(schema.Latex("x = 1")), views.html(page))[0]
            assert got, page

_SCORER_CLASS_CASES = [
    *[("EXPONENT_OPERATORS", c) for c in "+\u2212=<>\u00d7\u00f7\u2264\u2265"],
    *[("MATH_MARK_CHARS", c) for c in "\\^_=<>+\u00b1\u00d7\u00b7\u2212"],
    *[("PLAIN_MATH_OPS", c) for c in "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-"],
    *[("FORMULA_CORE_OPERATORS", c) for c in "=<>\u2264\u2265\u2260\u2248\u00b1\u2213"],
    *[("MULTIPLY_DIVIDE", c) for c in "\u00d7\u00f7"],
]

@pytest.mark.parametrize("cls_name,op", _SCORER_CLASS_CASES, ids=lambda x: f"{x}")
def test_every_operator_class_member_determines_matching_and_formula_reading(cls_name, op):
    """Every member of each scorer operator class changes a concrete public-entry verdict or check."""
    from omni_parse_bench.reading import reader

    if cls_name == "EXPONENT_OPERATORS":
        html = f"<p>a {op} x<sup>2</sup> end</p>"
        assert not text_claims.present(
            schema.Present(schema.Text(f"a {op} x end", 0)), views.html(html)
        )[0]
        assert text_claims.present(schema.Present(schema.Text(f"a {op} x2 end", 0)), views.html(html))[
            0
        ]
        assert text_claims.present(
            schema.Present(schema.Text("a x end", 0)), views.html("<p>a x<sup>2</sup> end</p>")
        )[0]
    elif cls_name == "MATH_MARK_CHARS":
        samples = {"\\": r"\alpha x", "^": "x^2", "_": "x_1"}
        assert katexread.is_plain_text(samples.get(op, f"a{op}b"))
        assert not katexread.is_plain_text("2024-01")
        assert not katexread.is_plain_text("1/2")
    elif cls_name == "PLAIN_MATH_OPS":
        assert text_claims.present(
            schema.Present(schema.Text(f"1{op}2", 0)), views.html(f"<p>1${op}$2</p>")
        )[0]
        # (a span of one operator reads as the operator it draws, `$1/2$` as `1/2`: A2)
        drawn = lambda h: [(t.cls, t.canon) for t in reader.read(h).tokens]  # noqa: E731
        assert drawn(f"<p>1${op}$2</p>") == drawn(f"<p>1{katexread.to_text(op)}2</p>")
        assert drawn("<p>$1/2$</p>") == drawn("<p>1/2</p>")
    elif cls_name == "FORMULA_CORE_OPERATORS":
        assert text_claims.present(
            schema.Present(schema.Text(f"val a {op} b end", 0)),
            views.html(f"<p>val $ a {op} b $ end</p>"),
        )[0]
    elif cls_name == "MULTIPLY_DIVIDE":
        assert text_claims.present(
            schema.Present(schema.Text(f"val 2 {op} 3 end", 0)),
            views.html(f"<p>val $ 2 {op} 3 $ end</p>"),
        )[0]
        assert not text_claims.present(
            schema.Present(schema.Text(f"val a {op} b end", 0)),
            views.html(f"<p>val $ a {op} b $ end</p>"),
        )[0]

def test_equivalent_katex_renderings_preserve_a_math_match():
    """Proposition: Same rendering, same verdict.
    KaTeX-equivalent rewrites (scripts, braces, display style, \\left/\\right, spacing) preserve match."""

    def check(t, p, sc: CountingScorer):
        x = p.claim_text
        assert x is not None
        rewrites = [f"<p>{esc(d)}</p>" for d in (f"${x}$", f"$${x}$$", rf"\({x}\)", rf"\[{x}\]")]
        rewrites.append(f"<p>$${esc('{' + x + '}')}$$</p>")
        if r"\frac" in x:
            rewrites.append(f"<p>$${esc(x.replace(r'\frac', r'\dfrac'))}$$</p>")
            rewrites.append(f"<p>$${esc(x.replace(r'\frac', r'\tfrac'))}$$</p>")
        if "z_1^2" in x:
            rewrites.append(f"<p>$${esc(x.replace('z_1^2', 'z^2_1'))}$$</p>")
        if r"\left(" in x and r"\right)" in x:
            rewrites.append(f"<p>$${esc(x.replace(r'\left(', '(').replace(r'\right)', ')'))}$$</p>")
        if "+" in x:
            rewrites.append(f"<p>$${esc(x.replace('+', r'\,+\,'))}$$</p>")
        for html in rewrites:
            ok, why = sc.verdict({"html": html}, t)
            if not ok:
                witness_note(
                    mismatch(html, "pass", "fail", why or "KaTeX-equivalent rewrite did not match"), locals()
                )
        return None

    run_law(
        law_name="equivalent_katex_renderings_preserve_a_math_match",
        statement=(
            "KaTeX-equivalent rewrites (script order, braces, display style, fences, spacing) preserve match."
        ),
        home="match",
        cost_contract="O(1)·V (5-8 calls)",
        domain=lambda p, t: (
            p.preset in ("present.latex.plain", "present.latex.non_plain") and p.claim_text is not None
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )
    run_examples(
        law_name="equivalent_katex_renderings_preserve_a_math_match__examples",
        statement=(
            "KaTeX-equivalent rewrites (script order, braces, display style, fences, spacing) preserve match."
        ),
        home="match",
        cost_contract=f"O(1)·V ({len(KATEX_EQUIVALENCE_EXAMPLES)} witnesses)",
        examples=KATEX_EQUIVALENCE_EXAMPLES,
        check=check_witness,
    )

_FRAC_ATOMS = ["a", "b", "12", "x", "2.5", "(a+b)", "(x-1)", "x^2"]  # (a scripted symbol is one symbol)

_FRAC_PARTS = _FRAC_ATOMS + ["a+b", "x-1", "a b"]

@given(st.sampled_from(_FRAC_PARTS), st.sampled_from(_FRAC_PARTS))
def test_rewriting_a_fraction_between_stacked_and_parenthesized_slash_form_never_changes_a_verdict(num, den):
    """A stacked LaTeX fraction and its parenthesized slash form match identically in both directions."""
    wrap = lambda p: p if p in _FRAC_ATOMS else f"({p})"
    stacked, slash = rf"\frac{{{num}}}{{{den}}}", f"{wrap(num)}/{wrap(den)}"
    for gold, page in ((stacked, slash), (slash, stacked), (stacked, stacked), (slash, slash)):
        with witness_check(locals()):
            assert text_claims.present(
                schema.Present(schema.Latex(gold)), views.html(f"<p>${page}$</p>")
            )[0]
    if num not in _FRAC_ATOMS:
        bare = f"{num}/{den if den in _FRAC_ATOMS else f'({den})'}"
        assert not text_claims.present(
            schema.Present(schema.Latex(stacked)), views.html(f"<p>${bare}$</p>")
        )[0]

_SURD_RADICANDS = [
    ("2", "2"),
    ("x", "x"),
    (r"\alpha", r"\alpha"),
    ("{x+1}", "x+1"),
    ("{2x}", "2x"),
    ("{a^2+b^2}", "a^2+b^2"),
    ("{n}", "n"),
]

_SURD_AROUND = [
    ("", ""),
    ("x=", ""),
    ("", " + 1"),
    ("y=", r" \cdot z"),
    ("", " = 3"),
    (r"\left(", r"\right)"),
]

_SURD_RUNS = [
    ("2x", "2x", "2", "x"),
    ("xy", "xy", "x", "y"),
    ("ab+1", "ab+1", "a", "b+1"),
    (r"2\alpha", r"2\alpha", "2", r"\alpha"),
    ("x^2", "x^2", "x", "^2"),
    ("2(x)", "2(x)", "2", "(x)"),
    ("x_i", "x_i", "x", "_i"),
]

_RING_LETTERS = ["A", "a", "U", r"\alpha", "x", "e"]

_RING_FORMS = [r"\mathring{%s}", r"\overset{\circ}{%s}", r"\overset{\circ}%s"]

@given(st.sampled_from(_SURD_RADICANDS), st.sampled_from(_SURD_AROUND))
def test_surd_before_one_symbol_or_group_is_sqrt(radicand, around):
    """\\surd before one symbol or braced group matches \\sqrt in both directions."""
    surd, root = radicand
    before, after = around
    assert text_claims.present(
        schema.Present(schema.Latex(f"{before}\\sqrt{{{root}}}{after}")),
        views.html(f"<p>Then ${before}\\surd {surd}{after}$ holds.</p>"),
    )[0]
    assert text_claims.present(
        schema.Present(schema.Latex(f"{before}\\surd {surd}{after}")),
        views.html(f"<p>Then ${before}\\sqrt{{{root}}}{after}$ holds.</p>"),
    )[0]

@given(st.sampled_from(_SURD_RUNS))
def test_surd_before_a_longer_run_is_not_sqrt(run):
    """\\surd followed by a multi-symbol run does not match \\sqrt of the run (case tex-surd-run)."""
    text, root, first, rest = run
    for g, p in (
        (f"\\sqrt{{{root}}}", f"\\surd {text}"),
        (f"\\surd {text}", f"\\sqrt{{{root}}}"),
    ):
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Latex(g)), views.html(f"<p>Then ${p}$ holds.</p>")
            )[0]

@given(
    st.sampled_from(_RING_LETTERS),
    st.sampled_from(range(3)),
    st.sampled_from(range(3)),
    st.sampled_from(["", "+B", "=0"]),
)
def test_overset_ring_is_mathring(letter, gold_kind, page_kind, tail):
    """\\mathring and \\overset{\\circ} spellings over one letter match identically."""
    gold = _RING_FORMS[gold_kind].replace("%s", letter) + tail
    out = _RING_FORMS[page_kind].replace("%s", letter) + tail
    assert text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>Then ${out}$ holds.</p>")
    )[0]


_ARR_SPACING = [
    "\\quad",
    "\\qquad",
    "\\,",
    "\\;",
    "\\:",
    "\\!",
    "\\hspace{1em}",
    "\\hspace*{3pt}",
    "\\kern 2pt",
    "",
    "\\,\\,",
]

_ARR_OTHER = [":", "x", "\\alpha", "\\text{ }", "="]

_ARR_SPECS = st.sampled_from(["lrcl", "rl", "ccc", "l|r", "cc"])

_ARR_BODY = {"lrcl": "a & b & = & c", "rl": "a & = b", "ccc": "a & b & c", "l|r": "a & b", "cc": "a & b"}

def _make_array(spec: str, insert: str | None = None, at: int = 1, kind: str = "@") -> str:
    body, marked = _ARR_BODY[spec], spec
    if insert is not None:
        letters = [i for i, c in enumerate(spec) if c in "lcr"]
        k = letters[min(at, len(letters)) - 1] + 1
        marked = spec[:k] + f"{kind}{{{insert}}}" + spec[k:]
    return f"\\begin{{array}}{{{marked}}} {body} \\end{{array}}"

@given(_ARR_SPECS, st.sampled_from(_ARR_SPACING), st.sampled_from(["@", "!"]), st.integers(1, 3))
def test_a_spacing_insert_in_a_column_spec_never_changes_a_verdict(spec, insert, kind, at):
    """A spacing-only insert in an array column spec reads as absent in both directions."""
    plain, spaced = _make_array(spec), _make_array(spec, insert, at, kind)
    for gold, out in ((plain, spaced), (spaced, plain), (spaced, spaced)):
        with witness_check(locals()):
            assert text_claims.present(
                schema.Present(schema.Latex(gold)),
                views.html(f'<p><math display="block">{out}</math></p>'),
            )[0]

@given(_ARR_SPECS, st.sampled_from(_ARR_OTHER), st.integers(1, 3))
def test_an_insert_with_content_in_a_column_spec_is_still_not_read(spec, insert, at):
    """An array column-spec insert carrying visible content is not silently dropped."""
    plain = _make_array(spec)
    other = _make_array(spec, insert, at)
    assert not text_claims.present(
        schema.Present(schema.Latex(plain)),
        views.html(f'<p><math display="block">{other}</math></p>'),
    )[0]

_PR_BASES = st.sampled_from(["p", "q", "x", r"\alpha", "T", "w"])

_PR_SCRIPTS = st.sampled_from(
    [("", "2"), ("", "n"), ("", "{12}"), ("n", ""), ("{ij}", ""), ("i", "2"), ("k", "{n+1}")]
)

def _prime_forms(base: str, n: int, sub: str, sup: str) -> list[str]:
    primes, subscript = "'" * n, f"_{sub}" if sub else ""
    braced = f"{{{base}{primes}}}{subscript}" + (f"^{sup}" if sup else "")
    merged = f"{base}{primes}" + (f"^{sup}{subscript}" if sup else subscript)
    inside = f"{base}{subscript}^{{{'\\prime ' * n}{sup.strip('{}')}}}"
    return [braced, merged, inside]

@given(_PR_BASES, st.integers(1, 3), _PR_SCRIPTS)
def test_primes_before_a_script_read_alike_braced_or_not(base, n, script):
    """Primed symbols before a script match across braced, merged, and \\prime-inside spellings."""
    sub, sup = script
    for gold in _prime_forms(base, n, sub, sup):
        for out in _prime_forms(base, n, sub, sup):
            html = f'<p>Before.</p><p><math display="block">y = {out} + 1</math></p>'
            with witness_check(locals()):
                assert text_claims.present(
                    schema.Present(schema.Latex(f"y = {gold} + 1")), views.html(html)
                )[0]

@given(_PR_BASES, st.integers(1, 3), _PR_SCRIPTS, st.sampled_from(["prime", "script"]))
def test_primes_before_a_script_with_another_count_or_exponent_still_fail(base, n, script, what):
    """Changing the prime count or script on a primed symbol breaks the match."""
    sub, sup = script
    test = schema.Present(schema.Latex(f"y = {_prime_forms(base, n, sub, sup)[0]} + 1"))
    if what == "prime":
        others = _prime_forms(base, n + 1, sub, sup) + (
            _prime_forms(base, n - 1, sub, sup)
            if n > 1
            else [f"{base}" + (f"_{sub}" if sub else "") + (f"^{sup}" if sup else "")]
        )
    else:
        others = _prime_forms(base, n, sub + "x" if sub else sub, sup + "x" if sup else sup)
    for out in others:
        html = f'<p>Before.</p><p><math display="block">y = {out} + 1</math></p>'
        with witness_check(locals()):
            assert not text_claims.present(test, views.html(html))[0]

_U_OPS = [
    (r"\int", "∫", r"\oint", "∮"),
    (r"\oint", "∮", r"\int", "∫"),
    (r"\sum", "∑", r"\prod", "∏"),
    (r"\prod", "∏", r"\sum", "∑"),
    (r"\bigcup", "⋃", r"\bigcap", "⋂"),
    (r"\bigcap", "⋂", r"\bigcup", "⋃"),
    (r"\int", "∫", r"\sum", "∑"),
]

_U_SCRIPTS = [
    (r"_{i \in I}", "", "<sub>i∈I</sub>", r"_{i \in J}", "<sub>i∈J</sub>"),
    (r"_0^\infty", "", "<sub>0</sub><sup>∞</sup>", r"_0^1", "<sub>0</sub><sup>1</sup>"),
    (r"_{\alpha \le n}", "", "<sub>α≤n</sub>", r"_{\alpha \ge n}", "<sub>α≥n</sub>"),
    (r"_\Omega", "", "<sub>Ω</sub>", r"_\Gamma", "<sub>Γ</sub>"),
    ("_{i=1}^{n}", "", "<sub>i=1</sub><sup>n</sup>", "_{i=1}^{m}", "<sub>i=1</sub><sup>m</sup>"),
    ("_a^b", "", "<sub>a</sub><sup>b</sup>", "_b^a", "<sub>b</sub><sup>a</sup>"),
    ("_{k}", "", "<sub>k</sub>", "", ""),
    ("_{0}^{1}", "", "<sub>0</sub><sup>1</sup>", "_{0}^{2}", "<sub>0</sub><sup>2</sup>"),
]

_U_BODY = st.sampled_from([("f dx", "fdx"), ("a_i", "a<sub>i</sub>"), ("x_k^2", "x<sub>k</sub><sup>2</sup>")])

_U_FENCES = [
    (r"\langle", r"\rangle", "⟨", "⟩"),
    (r"\lfloor", r"\rfloor", "⌊", "⌋"),
    (r"\lceil", r"\rceil", "⌈", "⌉"),
    (r"\lVert", r"\rVert", "‖", "‖"),
    (r"\|", r"\|", "‖", "‖"),
    (r"\vert", r"\vert", "|", "|"),
    (r"\lvert", r"\rvert", "|", "|"),
]

_U_INNER = st.sampled_from(
    [("u, v", "u, v"), ("x", "x"), ("x + 1", "x + 1"), ("a_i", "a<sub>i</sub>"), ("x^2", "x<sup>2</sup>")]
)


@given(st.sampled_from(_U_OPS), st.sampled_from(_U_SCRIPTS), _U_BODY)
def test_a_wrong_operator_or_script_still_fails(op, sc, body):
    """A different big operator, swapped/changed limit, or missing script fails."""
    latex, glyph, _, other_glyph = op
    low, _, markup, _, other_markup = sc
    gold = f"{latex}{low} {body[0]}"
    assert not text_claims.present(
        schema.Present(schema.Latex(gold)),
        views.html(f"<p>Then {other_glyph}{markup} {body[1]} holds.</p>"),
    )[0]
    if other_markup:
        assert not text_claims.present(
            schema.Present(schema.Latex(gold)),
            views.html(f"<p>Then {glyph}{other_markup} {body[1]} holds.</p>"),
        )[0]
    assert not text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>Then {glyph} {body[1]} holds.</p>")
    )[0]

@given(st.sampled_from(_U_FENCES), _U_INNER)
def test_unicode_fences_read_as_their_latex_commands(fence, inner):
    """Unicode mathematical fences (⟨⟩, ⌊⌋, ⌈⌉, ‖, |) match their LaTeX commands."""
    lo, hi, ulo, uhi = fence
    gold = f"{lo} {inner[0]} {hi}"
    assert text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>Then {ulo}{inner[1]}{uhi} holds.</p>")
    )[0]
    assert text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>Then ${gold}$ holds.</p>")
    )[0]

@given(st.sampled_from(_U_FENCES), _U_INNER)
def test_a_wrong_fence_still_fails(fence, inner):
    """Parentheses, a different fence, or missing fences do not match."""
    lo, hi, ulo, uhi = fence
    gold = f"{lo} {inner[0]} {hi}"
    wrong = [f"({inner[1]})", f"[{inner[1]}]", inner[1]]
    wrong += [
        f"{a}{inner[1]}{b}"
        for a, b in (("⟨", "⟩"), ("⌊", "⌋"), ("⌈", "⌉"), ("‖", "‖"), ("|", "|"))
        if (a, b) != (ulo, uhi)
    ]
    for page in wrong:
        if ulo == "|" and page.startswith("‖"):
            continue
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Latex(gold)), views.html(f"<p>Then {page} holds.</p>")
            )[0]

_DP_STACKS = [("k", "1"), ("n", "m+1"), (r"\alpha", "j"), ("x_i", "2"), ("a", r"\beta"), ("i", "0")]

_DP_CONTEXTS = ["{}", "x_{{{}}}", r"\sum_{{{}}} f", r"\frac{{{}}}{{y}}"]

_DP_OPS = [
    (r"\max", "x"),
    (r"\min", r"i \in I"),
    (r"\lim", r"n \to \infty"),
    (r"\arg\min", "w"),
    (r"\sup", "t"),
    (r"\sum", "i=1"),
    (r"\prod", "k=0"),
]

def _dp_stack(kind: int, top: str, bottom: str) -> str:
    return [
        f"{{{top} \\atop {bottom}}}",
        f"\\substack{{{top}\\\\{bottom}}}",
        f"\\underset{{{bottom}}}{{{top}}}",
    ][kind]

@given(
    st.sampled_from(_DP_STACKS),
    st.sampled_from(range(3)),
    st.sampled_from(range(3)),
    st.sampled_from(_DP_CONTEXTS),
)
def test_atop_substack_and_underset_are_one_stack(pair, gold_kind, page_kind, context):
    """\\atop, \\substack, and \\underset match identically as one stack."""
    top, bottom = pair
    gold = context.format(_dp_stack(gold_kind, top, bottom))
    page = context.format(_dp_stack(page_kind, top, bottom))
    assert text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>Then $${page}$$ holds.</p>")
    )[0]

@given(st.sampled_from(_DP_STACKS), st.sampled_from(range(3)), st.sampled_from(range(3)))
def test_a_stack_with_other_rows_or_another_shape_still_fails(pair, gold_kind, page_kind):
    """A stack with swapped/changed rows or written as index/overset/fraction fails."""
    top, bottom = pair
    gold = _dp_stack(gold_kind, top, bottom)
    for page in (
        _dp_stack(page_kind, bottom, top),
        _dp_stack(page_kind, top, bottom + "9"),
        _dp_stack(page_kind, top + "9", bottom),
        f"{{{top}}}_{{{bottom}}}",
        f"\\overset{{{bottom}}}{{{top}}}",
        f"\\frac{{{top}}}{{{bottom}}}",
    ):
        with witness_check(locals()):
            assert not text_claims.present(
                schema.Present(schema.Latex(gold)), views.html(f"<p>Then $${page}$$ holds.</p>")
            )[0]

@given(st.sampled_from(_DP_OPS), st.sampled_from(range(3)), st.sampled_from(range(3)))
def test_an_operator_under_underset_keeps_its_limit_reading(op, gold_kind, page_kind):
    """An operator with \\underset keeps its limit reading across _{}, \\underset, and \\limits_{}."""
    name, low = op
    writings = [f"{name}_{{{low}}} f", f"\\underset{{{low}}}{{{name}}} f", f"{name}\\limits_{{{low}}} f"]
    assert text_claims.present(
        schema.Present(schema.Latex(writings[gold_kind])),
        views.html(f"<p>Then $${writings[page_kind]}$$ holds.</p>"),
    )[0]

_MATH_BLANKS = [
    ("1 000", False),
    ("1\\,000", False),
    ("1\\;000", True),
    ("1\\:000", False),
    ("1\\!000", False),
    ("1~000", True),
]

@pytest.mark.parametrize("delimiters", [("$", "$"), ("\\(", "\\)")])
@pytest.mark.parametrize("body,spaced", _MATH_BLANKS)
def test_inline_maths_reads_as_the_text_it_renders_blanks_included(body, spaced, delimiters):
    """Proposition: Same rendering, same verdict (a plain space in TeX maths renders nothing, so
    `$1 000$` reads `1000`; the spacing commands that render a space read as the group space of `1 000`)."""
    page = f"<p>{delimiters[0]}{body}{delimiters[1]}</p>"
    got_spaced = text_claims.present(schema.Present(schema.Text("1 000", 0)), views.html(page))[0]
    got_plain = text_claims.present(schema.Present(schema.Text("1000", 0)), views.html(page))[0]
    # the page has one reading, the span pairing: `$1 000$` renders `1000`, in both delimiters
    with witness_check(locals()):
        assert (got_spaced, got_plain) == (spaced, not spaced), (body, got_spaced, got_plain)

_EDGE_BESIDE = ["7", "a", "-", "+", "(", "%"]

@pytest.mark.parametrize("delimiters", [("$", "$"), ("\\(", "\\)")])
@pytest.mark.parametrize("side", ["before", "after"])
@pytest.mark.parametrize("beside", _EDGE_BESIDE)
@pytest.mark.parametrize("inside", ["7", "a"])
def test_a_maths_spans_edge_renders_nothing_whatever_character_is_beside_it(inside, beside, side, delimiters):
    """Proposition: Same rendering, same verdict (a span's edge renders nothing: the text inside joins the
    text beside the span the same way for a digit, a letter, a sign and a bracket, `$7$7` is `77` as
    `$7$a` is `7a`, in both delimiters and on both sides)."""
    span = f"{delimiters[0]}{inside}{delimiters[1]}"
    gold, page = (beside + inside, beside + span) if side == "before" else (inside + beside, span + beside)
    with witness_check(locals()):
        assert text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(f"<p>{page}</p>"))[
            0
        ]

_IMT_VARS = st.sampled_from(["SBP", "p", "n", "r", "DBP"])

_IMT_NUMS = st.sampled_from(["0.402", "90.8", "0.068", "15", "2.5", "0.03"])

_IMT_WORDS = st.sampled_from(["body weight", "fat mass", "age", "heart rate"])

_IMT_OPS = st.sampled_from([("=", "="), ("+", "+"), ("×", "\\times"), ("<", "<")])

_IMT_SPLITS = st.integers(0, 4)

def _imt_parts(var, num, word, num2, op):
    return [
        (var, var),
        ("=", "="),
        (num, num),
        (op[0], op[1]),
        (word, f"\\text{{{word}}}"),
        ("+", "+"),
        (num2, num2),
    ]

def _imt_mixed(ps, lo, hi, text_var=False):
    inside = " ".join(
        f"\\text{{{p}}}" if text_var and i == 0 and lo == 0 else t for i, (p, t) in enumerate(ps[lo:hi], lo)
    )
    return " ".join([*(p for p, _ in ps[:lo]), f"${inside}$", *(p for p, _ in ps[hi:])]).strip()

@given(_IMT_VARS, _IMT_NUMS, _IMT_WORDS, _IMT_NUMS, _IMT_OPS, _IMT_SPLITS, _IMT_SPLITS, st.booleans())
def test_inline_math_reads_as_the_text_typed_plainly(var, num, word, num2, op, a, b, text_var):
    """Proposition: Same rendering, same verdict (from test_inline_math_text.py — folded & cased)."""
    ps = _imt_parts(var, num, word, num2, op)
    a, b = a % len(ps), b % len(ps)
    lo, hi = (a, b + 1) if a <= b else (b, a + 1)
    plain_s = " ".join(p for p, _ in ps)
    page = _imt_mixed(ps, lo, hi, text_var)
    for exact in (False, True):
        claim = schema.Present(schema.Text(plain_s, 0, exact_case=exact))
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(f"<p>Begin {plain_s} Finish</p>"))[0]
        with witness_check(locals()):
            assert text_claims.present(claim, views.html(f"<p>Begin {page} Finish</p>"))[0], page

@given(_IMT_VARS, _IMT_NUMS, _IMT_WORDS, _IMT_NUMS, _IMT_OPS, _IMT_SPLITS, _IMT_SPLITS)
def test_a_changed_number_or_word_inside_inline_math_still_fails(var, num, word, num2, op, a, b):
    """Proposition: Same rendering, same verdict (from test_inline_math_text.py — negative guard)."""
    ps = _imt_parts(var, num, word, num2, op)
    a, b = a % len(ps), b % len(ps)
    lo, hi = (a, b + 1) if a <= b else (b, a + 1)
    plain_s = " ".join(p for p, _ in ps)
    for i in (2, 4, 6):
        if lo <= i < hi:
            wrong = list(ps)
            changed = "9" + wrong[i][0] if i != 4 else wrong[i][0] + "s"
            wrong[i] = (changed, changed if i != 4 else f"\\text{{{changed}}}")
            page = _imt_mixed(wrong, lo, hi)
            for exact in (False, True):
                claim = schema.Present(schema.Text(plain_s, 0, exact_case=exact))
                with witness_check(locals()):
                    assert not text_claims.present(claim, views.html(f"<p>Begin {page} Finish</p>"))[0], page

_OPB_BETWEEN = st.sampled_from(["±", "=", "<", ">"])

_OPB_CONTEXTS = st.sampled_from(
    [("5.1", "5.5"), ("5", "3"), ("12,5", "3"), ("a", "b"), ("x", "5"), ("5", "x"), ("n", "12,5")]
)

_OPB_NUMERIC = st.sampled_from([("5.1", "5.5"), ("5", "3"), ("12,5", "3"), ("30.8", "25")])

_OPB_LEAD = st.sampled_from(["", "was ", "the mean number of cells was "])

_OPB_TAIL = st.sampled_from(["", ", 30.8 and 25", " in malignant, carcinoma in situ"])

def _opb_reads(gold: str, page: str) -> list[bool]:
    html = "<p>" + page.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</p>"
    v = views.html(html)
    return [
        text_claims.present(schema.Present(schema.Text(gold, 0, exact_case=True)), v)[0],
        text_claims.present(schema.Present(schema.Text(gold, 0)), v)[0],
        repeat.repeat(repeat.Repeat(schema.Text(gold, 0), 1), v)[0],
    ]

@given(
    st.one_of(
        st.tuples(st.sampled_from(_OPB_ANYWHERE), _OPB_CONTEXTS), st.tuples(_OPB_BETWEEN, _OPB_NUMERIC)
    ),
    _OPB_BLANKS,
    _OPB_BLANKS,
    _OPB_BLANKS,
    _OPB_BLANKS,
    _OPB_LEAD,
    _OPB_TAIL,
)
def test_blanks_beside_an_operator_sign_never_change_a_verdict(sc, gl, gr, pl, pr, lead, tail):
    """Proposition: Same rendering, same verdict (from test_operator_blanks.py — cased, folded, Repeat)."""
    sign, (before, after) = sc
    if pl == "\n" or gl == "\n":
        return
    gold = f"{lead}{before}{gl}{sign}{gr}{after}{tail}"
    page = f"{lead}{before}{pl}{sign}{pr}{after}{tail}"
    assert _opb_reads(gold, page) == [True, True, True], (gold, page)

_MSP_VOCAB = [
    "alpha",
    "bravo",
    "cobalt",
    "delta",
    "ember",
    "fjord",
    "garnet",
    "harbor",
    "island",
    "juniper",
    "kestrel",
    "lantern",
    "meadow",
    "nectar",
    "orchid",
    "pebble",
    "quartz",
    "ripple",
    "saffron",
    "timber",
]

_MSP_SPANS = st.lists(
    st.sampled_from(
        [
            "<math>31 + 0</math>",
            "<math>\\geq 35 + 0</math>",
            "<math>12 - 4</math>",
            "<math>7 \\times 3</math>",
            "<math>x_{n}^2</math>",
            "<math>\\alpha + \\beta</math>",
            "<math>\\frac{a}{b}</math>",
        ]
    ),
    min_size=1,
    max_size=4,
)

_MSP_WORDS = st.lists(st.sampled_from(_MSP_VOCAB), min_size=9, max_size=12, unique=True)

@given(_MSP_WORDS, _MSP_SPANS, _MSP_SPANS, st.integers(0, 3))
def test_math_spans_around_a_claim_never_change_its_verdict(words, before, after, pad):
    """Proposition: Same rendering, same verdict (from test_math_spans_placement.py)."""
    start, body, end = " ".join(words[:2]), " ".join(words[2:-2]), " ".join(words[-2:])
    pads = " ".join(["pad"] * pad)
    marked = f"<p>{' '.join(before)} {pads} {start} {body} {end} {' '.join(after)}</p>"
    assert text_claims.present(
        schema.Present(schema.Text(body, 0, exact_case=True)), views.html(marked)
    )[0]
    assert text_claims.present(schema.Present(schema.Text(body, 0)), views.html(marked))[0]
    assert text_claims.order(text_claims.Order(start, end, 0), views.html(marked))[0]

@given(_MSP_WORDS, _MSP_SPANS, _MSP_SPANS, st.integers(0, 3), st.integers(0, 5), st.booleans())
def test_math_spans_around_a_wrong_claim_never_pass_it(words, before, after, pad, at, drop):
    """Proposition: Same rendering, same verdict (from test_math_spans_placement.py — negative)."""
    start, body, end = " ".join(words[:2]), " ".join(words[2:-2]), " ".join(words[-2:])
    pads = " ".join(["pad"] * pad)
    marked = f"<p>{' '.join(before)} {pads} {start} {body} {end} {' '.join(after)}</p>"
    content = list(words[2:-2])
    at %= len(content)
    if drop:
        del content[at]
    else:
        content[at] = "zzz"
    wrong = " ".join(content)
    page = marked.replace(body, wrong)
    assert not text_claims.present(
        schema.Present(schema.Text(body, 0, exact_case=True)), views.html(page)
    )[0]

def test_inline_maths_reads_as_the_text_it_renders():
    """A text claim matches output that writes the same text as an inline maths span."""
    run_examples(
        law_name="inline_maths_reads_as_the_text_it_renders",
        statement="A text claim matches output that writes the same text as an inline maths span.",
        home="match",
        cost_contract=f"O(1)·V ({len(INLINE_MATH_TEXT_EXAMPLES)} witnesses)",
        examples=INLINE_MATH_TEXT_EXAMPLES,
        check=check_witness,
    )

def test_mark_wrappers_around_maths_are_invisible():
    """Inline formatting wrappers (bold, italic) around a maths span are invisible."""

    def check(t, p, sc: CountingScorer):
        x = p.claim_text
        assert x is not None
        for html in (f"<p><b>${esc(x)}$</b></p>", f"<p><i>$${esc(x)}$$</i></p>"):
            ok, why = sc.verdict({"html": html}, t)
            if not ok:
                witness_note(
                    mismatch(html, "pass", "fail", why or "bold/italic wrapper broke maths match"), locals()
                )
        return None

    run_law(
        law_name="mark_wrappers_around_maths_are_invisible",
        statement="Mark wrappers around maths (bold, italic) are invisible.",
        home="match",
        cost_contract="O(1)·V (2 calls)",
        domain=lambda p, t: (
            p.preset in ("present.latex.plain", "present.latex.non_plain") and p.claim_text is not None
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )

def test_changing_a_math_symbol_breaks_a_non_plain_match():
    """Changing any symbol of a non-plain LaTeX claim breaks a single match."""

    def check(t, p, sc: CountingScorer):
        x = p.claim_text
        assert x is not None
        wrong = (
            x.replace("2", "9", 1)
            if "2" in x
            else (x.replace("1", "7", 1) if "1" in x else x.replace("a", "z", 1))
        )
        html = f"<p>$${esc(wrong)}$$</p>"
        if sc.verdict({"html": html}, t)[0]:
            return mismatch(html, "fail", "pass", f"perturbed symbol in {x!r} still matched")
        return None

    run_law(
        law_name="changing_a_math_symbol_breaks_a_non_plain_match",
        statement="Changing any symbol of a non-plain LaTeX claim breaks a single match.",
        home="match",
        cost_contract="O(1)·V (1 call)",
        domain=lambda p, t: (
            p.preset == "present.latex.non_plain"
            and p.claim_text is not None
            and any(ch in p.claim_text for ch in ("2", "1", "a"))
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )

def test_plain_latex_matches_as_text_with_scripts_kept():
    """A plain LaTeX claim matches as text at point cased with budget zero and scripts kept."""

    def check(t, p, sc: CountingScorer):
        x = p.claim_text
        assert x is not None
        rendered = katexread.to_text(x, glyph_scripts=True)
        if "^{2}" in x and "y^{2}" in x:
            ok_sup, why_sup = sc.verdict({"html": f"<p>{esc(rendered)}</p>"}, t)
            if not ok_sup:
                return mismatch(
                    f"<p>{rendered}</p>", "pass", "fail", why_sup or "superscript plain text failed"
                )
            if sc.verdict({"html": "<p>x2 + y2</p>"}, t)[0]:
                return mismatch(
                    "<p>x2 + y2</p>", "fail", "pass", "flattened scripts wrongly matched plain LaTeX"
                )
            return None
        as_text = mk_test(f"{t.id}_txt", "present", {"content": {"text": rendered, "max_diffs": 0}})
        for page in (f"<p>{esc(rendered)}</p>", f"<p>${esc(x)}$</p>", "<p>Unrelated prose.</p>"):
            vp, _ = sc.verdict({"html": page}, as_text)
            vl, _ = sc.verdict({"html": page}, t)
            if vp != vl:
                witness_note(
                    mismatch(
                        page,
                        verdict_word(vp),
                        verdict_word(vl),
                        f"exact text {rendered!r} gave {verdict_word(vp)} "
                        f"while Latex({x!r}) gave {verdict_word(vl)}",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="plain_latex_matches_as_text_with_scripts_kept",
        statement="A plain LaTeX claim matches as text at point Cased with budget zero and scripts kept.",
        home="match",
        cost_contract="O(1)·V (2-6 calls)",
        domain=lambda p, t: (
            p.preset == "present.latex.plain"
            and p.claim_text is not None
            and bool(katexread.to_text(p.claim_text, glyph_scripts=True))
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )

def test_plain_latex_verdict_rule_equals_exact_text():
    """Proposition: Plain LaTeX matches as text with scripts kept (the claim gives the same verdict as
    present(Text(plain_text(x), k=0, cased)); in maths `x` is not `X`)."""

    def check(t, p, sc: CountingScorer):
        x = p.claim_text
        assert x is not None
        rendered = katexread.to_text(x, glyph_scripts=True)
        as_text = mk_test(
            f"{t.id}_txt", "present", {"content": {"text": rendered, "max_diffs": 0, "exact_case": True}}
        )
        for page in (f"<p>{esc(rendered)}</p>", f"<p>${esc(x)}$</p>", "<p>Unrelated prose.</p>"):
            vp, _ = sc.verdict({"html": page}, as_text)
            vl, _ = sc.verdict({"html": page}, t)
            if vp != vl:
                witness_note(
                    mismatch(
                        page,
                        verdict_word(vp),
                        verdict_word(vl),
                        f"Text({rendered!r}, k=0, Cased) gave {verdict_word(vp)} "
                        f"while Latex({x!r}) gave {verdict_word(vl)}",
                    ),
                    locals(),
                )
        return None

    run_law(
        law_name="plain_latex_preset_equals_exact_text",
        statement="For plain LaTeX x, present(Latex(x)) equals present(Text(plain_text(x), k=0, Cased)).",
        home="presets",
        cost_contract="O(1)·V (6 calls)",
        domain=lambda p, t: (
            p.preset == "present.latex.plain"
            and p.claim_text is not None
            and bool(katexread.to_text(p.claim_text, glyph_scripts=True))
        ),
        check=check,
        allow_empty_in_gold_cell=True,
    )
    # In maths, case is significant (x != X): $X^2$ vs x² fails, $x^2$ vs x² passes
    assert not text_claims.present(schema.Present(schema.Latex("X^2")), views.html("<p>x²</p>"))[0]
    assert text_claims.present(schema.Present(schema.Latex("x^2")), views.html("<p>x²</p>"))[0]

def test_a_claim_may_match_a_contiguous_piece_of_a_display_equation():
    """A LaTeX claim matches any contiguous piece of a display equation (rows or aligned parts)."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "contiguous piece of display equation did not match",
            )
        return None

    run_examples(
        law_name="a_claim_may_match_a_contiguous_piece_of_a_display_equation",
        statement="A claim may match a contiguous piece of a display equation (its rows or aligned parts).",
        home="match",
        cost_contract="O(1)·V (2 examples)",
        examples=DISPLAY_PIECE_EXAMPLES,
        check=check,
    )

_DP_STMTS = ["x=1", "2y=3", "a_i=4", "3z=5", "b^2=c", "q=7", "-w=8", "f(x)=0"]

_DP_SEPS = [
    (r" \quad ", r" \quad "),
    (r" \qquad ", r" \qquad "),
    (r", \quad ", r", \quad "),
    ("; ", "; "),  # (a comma is no separator of pieces: `1, 2y` reads as one run of digits and letters)
    (r" \text{ and } ", r" \text{ and } "),
    (r" \\ ", r" \\ "),
]

_DP_ENVS = ["aligned", "gathered", "align*", "gather*", "split", "cases"]

@st.composite
def _dp_runs(draw):
    stmts = draw(st.lists(st.sampled_from(_DP_STMTS), min_size=2, max_size=4, unique=True))
    i = draw(st.integers(0, len(stmts) - 1))
    j = draw(st.integers(i, len(stmts) - 1))
    return stmts, i, j, draw(st.sampled_from(_DP_SEPS)), draw(st.sampled_from(_DP_ENVS))


@given(st.lists(st.sampled_from(_DP_STMTS), min_size=3, max_size=4, unique=True), st.sampled_from(_DP_SEPS))
def test_a_part_of_a_piece_or_a_gap_in_a_run_still_fails(stmts, sep):
    """Skipping a piece, changing a symbol, adding a digit, or matching a matrix cell still fails."""
    body = f"<p>Then $${sep[0].join(stmts)}$$ holds.</p>"
    assert not text_claims.present(
        schema.Present(schema.Latex(f"{stmts[0]}{sep[1]}{stmts[2]}")), views.html(body)
    )[0]
    assert not text_claims.present(
        schema.Present(schema.Latex(stmts[0].replace("=", "=9", 1))), views.html(body)
    )[0]
    assert not text_claims.present(schema.Present(schema.Latex(f"{stmts[0]}0")), views.html(body))[0]
    cells = r"<p>Then $$\begin{pmatrix}x=1 & 2y \\ 3 & 4\end{pmatrix}$$ holds.</p>"
    assert not text_claims.present(schema.Present(schema.Latex("x=1")), views.html(cells))[0]

_MATHS_FONTS = [
    ("bold", r"\mathbf{v}"),
    ("bold", r"\boldsymbol{v}"),
    ("script", r"\mathcal{A}"),
    ("script", r"\mathscr{A}"),
    ("blackboard", r"\mathbb{R}"),
    ("fraktur", r"\mathfrak{g}"),
    ("plain-v", "v"),
    ("plain-A", "A"),
    ("plain-R", "R"),
    ("plain-g", "g"),
    ("d-x", r"\mathrm{d}x"),
    ("d-x", "dx"),
    ("sin", r"\operatorname{sin}x"),
    ("sin", r"\sin x"),
    ("sin", "sin x"),
    ("bold-R", r"\mathbf{R}"),
]

def _pairs_by_class(table):
    return [(a, b, ca == cb) for i, (ca, a) in enumerate(table) for cb, b in table[i + 1 :]]

@pytest.mark.parametrize("a,b,equal", _pairs_by_class(_MATHS_FONTS))
def test_a_maths_font_is_a_distinct_symbol_and_upright_is_italic(a, b, equal):
    """Proposition: A maths font is a distinct symbol and upright is italic."""
    with witness_check(locals()):
        assert _latex_found(a, b) is equal, (a, b, equal)
        assert _latex_found(b, a) is equal, (b, a, equal)

def test_a_text_command_in_maths_is_plain_text():
    """Proposition: A maths font is a distinct symbol and upright is italic (`\\text{...}` is plain text)."""
    page = views.html("<p>$\\text{rate}$</p>")
    got = text_claims.present(schema.Present(schema.Text("rate", 0)), page)[0]
    with witness_check(locals()):
        assert got

_MATHS_SIZES = [
    ("paren", r"\left( x \right)"),
    ("paren", r"\big( x \big)"),
    ("paren", r"\bigl( x \bigr)"),
    ("paren", "( x )"),
    ("square", "[ x ]"),
    ("angle", r"\langle x \rangle"),
    ("less", "< x >"),
    ("brace", r"\{ x \}"),
    ("space", r"a\,b"),
    ("space", r"a\;b"),
    ("space", r"a\:b"),
    ("space", r"a\!b"),
    ("space", r"a\quad b"),
    ("space", r"a\qquad b"),
    ("space", "a~b"),
    ("space", "ab"),
]

@pytest.mark.parametrize("a,b,equal", _pairs_by_class(_MATHS_SIZES))
def test_size_and_spacing_in_maths_draw_nothing_and_bracket_shape_counts(a, b, equal):
    """Proposition: Size and spacing in maths draw nothing and bracket shape counts."""
    with witness_check(locals()):
        assert _latex_found(a, b) is equal, (a, b, equal)
        assert _latex_found(b, a) is equal, (b, a, equal)

_ALIGNED = r"\begin{aligned} a &= 1 \\ b &= 2 \\ c &= 3 \end{aligned}"

_PMATRIX = r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}"

_MATHS_ROWS = [
    ("a=1", _ALIGNED, True),
    ("b=2", _ALIGNED, True),
    (r"a=1 \\ b=2", _ALIGNED, True),
    (r"b=2 \\ c=3", _ALIGNED, True),
    (r"a=1 \\ c=3", _ALIGNED, False),  # a row left out of the run
    ("1 b", _ALIGNED, False),  # across the row break
    ("a = 1", _ALIGNED, True),  # `&` draws nothing
    (r"\begin{pmatrix} a & b \end{pmatrix}", r"\begin{pmatrix} a & b \end{pmatrix}", True),
    (r"\left(\begin{matrix} a & b \end{matrix}\right)", r"\begin{pmatrix} a & b \end{pmatrix}", True),
    (r"\begin{pmatrix} a & b \end{pmatrix}", r"\begin{bmatrix} a & b \end{bmatrix}", False),
    (r"\begin{bmatrix} a & b \end{bmatrix}", r"\begin{vmatrix} a & b \end{vmatrix}", False),
    (r"\begin{pmatrix} a & b \end{pmatrix}", r"\begin{vmatrix} a & b \end{vmatrix}", False),
    (r"a \\ d", _PMATRIX, False),  # a matrix row is a boundary
    (r"b \\ c", _PMATRIX, False),
]

@pytest.mark.parametrize("claim,display,found", _MATHS_ROWS, ids=[str(i) for i in range(len(_MATHS_ROWS))])
def test_a_row_break_of_a_matrix_or_an_aligned_display_is_a_boundary_of_a_maths_claim(claim, display, found):
    """Proposition: A row break of a matrix or an aligned display is a boundary of a maths claim."""
    page = views.html(f"<p>$${display}$$</p>")
    got = text_claims.present(schema.Present(schema.Latex(claim)), page)[0]
    with witness_check(locals()):
        assert got is found, (claim, display, got, found)

_CELLS = r"a & b \\ c & d"

_ALIGNED_ENVS = ["aligned", "align*", "split", "gathered", "alignedat{2}", "alignat*{2}"]


_DIAGRAMS = [
    r"\begin{tikzcd} A \arrow[r] & B \end{tikzcd}",
    r"\xymatrix{A \ar[r] & B}",
    r"\begin{CD} A @>>> B \end{CD}",
]

@pytest.mark.parametrize("diagram", _DIAGRAMS)
def test_no_equation_claim_is_made_over_a_commutative_diagram(diagram):
    """Proposition: No equation claim is made over a commutative diagram (the lint rule `latex-diagram`; a
    node label is text and may be claimed as text)."""
    from types import SimpleNamespace

    from omni_parse_bench.scorers.unit_tests import lint

    t = SimpleNamespace(id="a", test_type="present", args={"content": {"latex": diagram}})
    with witness_check(locals()):
        assert [h.rule for h in lint.r_latex_diagram(t, "synth_exact")] == ["latex-diagram"], diagram
    label = schema.Present(schema.Text("B", 0))
    with witness_check(locals()):
        assert text_claims.present(label, views.html(f"<p>$${diagram}$$</p>"))[0], diagram

def test_a_sentence_stop_beside_a_maths_span_is_not_part_of_the_maths():
    """A trailing sentence stop beside or at the end of a maths span is not part of the maths."""

    def check(name, case, sc: CountingScorer):
        ok, why = sc.verdict({"html": case["html"]}, case["claim"])
        if ok != case["expect"]:
            return mismatch(
                case["html"],
                verdict_word(case["expect"]),
                verdict_word(ok),
                why or "trailing sentence stop broke the maths match",
            )
        return None

    run_examples(
        law_name="a_sentence_stop_beside_a_maths_span_is_not_part_of_the_maths",
        statement="A sentence stop beside a maths span is not part of the maths.",
        home="match",
        cost_contract="O(1)·V (2 examples)",
        examples=MATH_STOP_EXAMPLES,
        check=check,
    )

_SURD_RADICANDS = st.sampled_from(["2", "q", "x", "{x+1}", "n"])

_SURD_SPACES = st.sampled_from(["\\,", "\\;", "\\:", "\\quad", "\\ ", "\\qquad", "\\!"])

_SURD_SYMBOLS = st.sampled_from(["\\surd", "\\sqrt"])

_SURD_LEFT = st.sampled_from(["a ", "x + ", "f = "])

_SURD_RIGHT = st.sampled_from(["= 0", "+ 1", ""])


@pytest.mark.parametrize(
    "gold,page", [(r"\sqrt{2}", r"\sqrt{2}."), (r"\sqrt{2}.", r"\sqrt{2}"), (r"\sqrt{2}.", r"\sqrt{2}.")]
)
def test_a_stop_after_the_digit_of_a_radicand_is_the_sentence_stop(gold, page):
    """Proposition: Spacing or a stop beside a root sign never changes an equation verdict (after a digit
    too)."""
    with witness_check(locals()):
        assert text_claims.present(
            schema.Present(schema.Latex(gold)), views.html(f"<p>$${page}$$</p>")
        )[0]

@given(_SURD_SYMBOLS, _SURD_RADICANDS, _SURD_SPACES, _SURD_LEFT, _SURD_RIGHT, st.integers(0, 1))
def test_a_changed_radicand_or_symbol_still_fails_beside_spacing(sym, rad, space, left, right, how):
    """Changing the radicand or root symbol still fails beside any spacing command."""
    gold = f"{left}{sym} {rad} {right}".strip()
    other_rad = "k" if rad != "k" else "m"
    page = (
        f"{left}{sym} {other_rad} {space} {right}".strip()
        if how == 0
        else f"{left}\\partial {rad} {space} {right}".strip()
    )
    assert not text_claims.present(
        schema.Present(schema.Latex(gold)), views.html(f"<p>$${page}$$</p>")
    )[0]

def _latex_found(claim, display, delim="$"):
    page = display if delim == "html" else f"<p>{delim}{display}{delim}</p>"
    return text_claims.present(schema.Present(schema.Latex(claim)), views.html(page))[0]

_TRANSPOSE_ROWS = [
    ("x^T", "x^{\\top}"),
    ("x^T", "x^{\\intercal}"),
    ("x^{\\top}", "x^{\\intercal}"),
    ("A^{\\top}", "A^T"),
    ("x'^2", "x^{\\prime 2}"),
    ("f'^{2}", "f^{\\prime 2}"),
    (r"A^{\top}", r"A^{\mathsf T}"),
    (r"A^{\top}", r"A^{\mathrm{T}}"),
]

_PLAIN_TRANSPOSE_ROWS = [
    ("x^T", "x<sup>T</sup>"),
    ("A^T", "A\u1d40"),
    (r"A^\top", "A\u1d40"),
    (r"A^{-\top}", "A<sup>-T</sup>"),
]

@pytest.mark.parametrize("claim,page", _PLAIN_TRANSPOSE_ROWS)
def test_a_transpose_in_plain_text_reads_as_the_maths_one(claim, page):
    """Proposition: A transpose is one reading however it is written (in plain text)."""
    with witness_check(locals()):
        assert _latex_found(claim, f"<p>{page}</p>", "html")

@pytest.mark.parametrize("claim,display", _TRANSPOSE_ROWS)
def test_a_transpose_and_a_prime_are_one_reading_however_they_are_written(claim, display):
    """Proposition: A transpose is one reading however it is written."""
    with witness_check(locals()):
        assert _latex_found(claim, display) and _latex_found(display, claim)

_DELIMITER_ROWS = [
    ("\\|x\\|", "\\Vert x\\Vert", True),
    ("\\Vert x\\Vert", "\\|x\\|", True),
    ("\\|x\\|", "\u2016x\u2016", True),
    ("\\|x\\|", "||x||", True),
    ("\\|x\\|", "|x|", False),
    ("|x|", "\\|x\\|", False),
    ("|x|", "\\Vert x\\Vert", False),
    ("|x|", "\u2016x\u2016", False),
    ("||x||", r"\lVert x\rVert", True),
    (r"W\llbracket z\rrbracket", "W[[z]]", True),
    (r"W\llbracket z\rrbracket", r"W[\![z]\!]", True),
    (r"W\llbracket z\rrbracket", "W\u27e6z\u27e7", True),
]

_PLAIN_DELIMITER_ROWS = [
    ("[[x]]", "[[x]]"),
    ("||x||", "||x||"),
    ("|a||b|", "|a||b|"),
    (r"\llbracket x\rrbracket", "\u27e6x\u27e7"),
    (r"\|x\|", "\u2016x\u2016"),
]

@pytest.mark.parametrize("claim,page", _PLAIN_DELIMITER_ROWS)
def test_plain_text_keeps_its_double_delimiters(claim, page):
    """Proposition: Equivalent double delimiters read alike and a single delimiter is distinct (plain text
    keeps them)."""
    with witness_check(locals()):
        assert _latex_found(claim, f"<p>{page}</p>", "html")

_PLAIN_TEXT_DELIMITER_CLAIMS = [  # (text claim, plain-text page, found at k = 0)
    ("|x|", "\u2016x\u2016", False),
    ("|x|", "||x||", False),
    ("\u2016x\u2016", "|x|", False),
    ("||x||", "|x|", False),
    ("[x]", "[[x]]", False),
    ("[x]", "\u27e6x\u27e7", False),
    ("[[x]]", "[x]", False),
    ("[[x]]", "\u27e6x\u27e7", True),
    ("\u27e6x\u27e7", "[[x]]", True),
    ("\u2016x\u2016", "||x||", True),
    ("||x||", "\u2016x\u2016", True),
]


@pytest.mark.parametrize("claim,display,found", _DELIMITER_ROWS)
def test_equivalent_double_delimiters_read_alike_and_a_single_delimiter_is_distinct(claim, display, found):
    """Proposition: Equivalent double delimiters read alike and a single delimiter is distinct."""
    with witness_check(locals()):
        assert _latex_found(claim, display) is found

_LAYOUT_ROWS = [
    (r"\begin{array}{cc}a&b\end{array}", r"\begin{array}{ll}a&b\end{array}", True),
    (r"\begin{array}{c|c}a&b\end{array}", r"\begin{array}{cc}a&b\end{array}", True),
    (r"\begin{array}{cc}a&b\end{array}", r"\begin{array}{cc}b&a\end{array}", False),
    ("x=1", r"x=1\tag{1}", True),
    (r"x=1\tag{1}", "x=1", True),
    ("x=1", r"x=1\label{eq}", True),
    (r"x=1\label{a}", r"x=1\label{b}", True),
    (r"x=1\tag{1}", r"x=1\tag{2}", True),
    (
        r"\begin{array}{lrcl} a & b & = & c \end{array}",
        r"\begin{array}{l@{\hspace{1em}}rcl} a & b & = & c \end{array}",
        True,
    ),
    (
        r"\begin{array}{lrcl} a & b & = & c \end{array}",
        r"\begin{array}{l@{}rcl} a & b & = & c \end{array}",
        True,
    ),
    (
        r"\begin{array}{lrcl} a & b & = & c \end{array}",
        r"\begin{array}{l!{\quad}rcl} a & b & = & c \end{array}",
        True,
    ),
    (r"a=b \tag{\text{$\dagger$}}", "a=b \\tag{\u2020}", True),
    (r"a=b \label{eq:{x}}", "a=b", True),
]

_DISPLAY_LAYOUT_ROWS = [
    (r"\begin{aligned}a&=b\\c&=d\end{aligned}", r"a=b\\c=d", True),
    (r"a=b\\c=d", r"\begin{aligned}a&=b\\c&=d\end{aligned}", True),
]

@pytest.mark.parametrize("claim,display,found", _DISPLAY_LAYOUT_ROWS)
def test_the_rows_of_a_top_level_display_read_as_an_aligned_environment(claim, display, found):
    """Proposition: An array's alignment specification and a tag or label are layout and metadata (the rows
    of a top-level display read as an aligned environment)."""
    with witness_check(locals()):
        assert _latex_found(claim, display, "$$") is found


_LEADER_ROWS = [
    (r"x=2\cdot(3)", "$x=2$", False),
    (r"x=2\cdot(3)", r"$x=2\cdot(4)$", False),
    (r"x=2\cdot(3)", r"$x=2\cdot(3)$", True),
    (r"a=b \dots (3)", "$$a=b$$", True),
    (r"a=b \dots (3a)", "$$a=b$$", True),
    (r"f=g\cdots(x)", r"$$f=g\cdots(y)$$", False),
]

@pytest.mark.parametrize("claim,page,found", _LEADER_ROWS)
def test_only_a_number_after_dot_leaders_is_an_equation_number(claim, page, found):
    """Proposition: Only a number after dot leaders is an equation number."""
    with witness_check(locals()):
        assert _latex_found(claim, f"<p>{page}</p>", "html") is found

_PERCENT_ROWS = [(r"5\%+3", "$$5%+\n3$$")]

@pytest.mark.parametrize("claim,page", _PERCENT_ROWS)
def test_a_raw_percent_in_a_display_is_its_printed_sign(claim, page):
    """Proposition: A raw percent in a display is its printed sign."""
    with witness_check(locals()):
        assert _latex_found(claim, f"<p>{page}</p>", "html")

def _text_found(claim, page, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(f"<p>{page}</p>")
    )[0]

@pytest.mark.parametrize("group", ["text", "mbox", "textrm"])
def test_a_blank_inside_a_text_group_draws_as_in_prose(group):
    """Proposition: A source blank inside a maths span draws nothing (in a text group a blank draws as in
    prose)."""
    spaced, glued = rf"\{group}{{a b}}", rf"\{group}{{ab}}"
    with witness_check(locals()):
        for claim, page in ((spaced, glued), (glued, spaced)):
            assert not _latex_found(claim, page)

_SOURCE_BLANK_ROWS = [
    ("x+y", "x + y"),
    ("ab", "a b"),
    ("x+y", " x+y "),
    ("x^2", "x ^ 2"),
    ("x_1", "x _ 1"),
    (r"\frac{a}{b}", r"\frac {a} {b}"),
    (r"\alpha\beta", r"\alpha \beta"),
    ("12", "1 2"),
    (r"\mathrm{ab}", r"\mathrm{a b}"),
]

@pytest.mark.parametrize("delim", ["$", "$$"])
@pytest.mark.parametrize("claim,display", _SOURCE_BLANK_ROWS)
def test_a_source_blank_inside_a_maths_span_draws_nothing(claim, display, delim):
    """Proposition: A source blank inside a maths span draws nothing."""
    with witness_check(locals()):
        assert _latex_found(claim, display, delim) and _latex_found(display, claim, delim)

def test_a_source_line_end_inside_a_display_span_draws_nothing():
    """Proposition: A source blank inside a maths span draws nothing (a line end too, in a display: an inline
    span never pairs across a line end)."""
    with witness_check(locals()):
        assert _latex_found("x=1", "x\n=\n1", "$$") and _latex_found("x\n=\n1", "x=1", "$$")

_OWN_CELL_ROWS = [  # (claim, page): never found, both ways, as text
    ("\u2113", "l"),
    ("\u211d", "R"),
    ("\u2102", "C"),
    ("\U0001d538", "A"),
    ("\U0001d7d9", "1"),
    ("\U0001d49c", "A"),
    ("\U0001d5a0", "A"),
    ("\U0001d670", "A"),
    ("\u2a06", "\u2294"),
    ("\u2a00", "\u2299"),
    ("\u2a01", "\u2295"),
]

_ATTRIBUTE_ROWS = [  # (claim, page): found as text, the attribute is ignored
    ("x", "\U0001d431"),
    ("\U0001d431", "x"),
    ("x", "\U0001d465"),
    ("\U0001d465", "x"),
    ("1", "\U0001d7cf"),
]

@pytest.mark.parametrize("claim,page", _OWN_CELL_ROWS)
def test_a_math_alphabet_a_letterlike_letter_and_an_n_ary_operator_are_their_own_cell(claim, page):
    """Proposition: A maths font is a distinct symbol and upright is italic (an own cell in claim and page
    alike)."""
    with witness_check(locals()):
        assert not _text_found(claim, page) and not _text_found(page, claim)

@pytest.mark.parametrize("claim,page", _ATTRIBUTE_ROWS)
def test_a_plain_bold_or_italic_math_letter_is_the_letter_with_an_attribute(claim, page):
    """Proposition: A maths font is a distinct symbol and upright is italic (a text claim ignores the
    attribute)."""
    with witness_check(locals()):
        assert _text_found(claim, page)

def test_a_maths_claim_compares_the_bold_attribute():
    """Proposition: A maths font is a distinct symbol and upright is italic (a maths claim compares the
    attribute)."""
    with witness_check(locals()):
        assert not _latex_found("v", "\U0001d42f") and not _latex_found("\\mathbf{v}", "v")
        assert _latex_found("\\mathbf{v}", "\U0001d42f") and _latex_found("x", "\U0001d465")

_NARY_ROWS = [
    (r"\bigoplus_i", "\u2a01_i", True),
    ("\u2a01_i", "\u2295_i", True),
    (r"\bigoplus_i", "\u2295_i", True),
    (r"\sum_{i=1}^n", r"\Sigma_{i=1}^n", True),
    (r"\sum_{i<n}", r"\Sigma_{i<n}", True),
    (r"\sum_i", r"\Sigma_i", False),
    # (a stack of limits is a limit: it holds a relation or it does not)
    (r"\sum_{\substack{i=1\\j=2}}", r"\Sigma_{\substack{i=1\\j=2}}", True),
    (r"\sum_{\substack{i\\j}}", r"\Sigma_{\substack{i\\j}}", False),
    (r"\sum", r"\Sigma", False),
    ("\u2a06", "\u2294", False),
    (r"\bigsqcup", r"\sqcup", False),
    # the four binary forms the Unicode names do not give are named by the proposition
    ("\u2a04_i", "\u228e_i", True),
    ("\u2a06_i", "\u2294_i", True),
    ("\u220f_{i=1}^n", r"\Pi_{i=1}^n", True),
    ("\u2211_{i=1}^n", r"\Sigma_{i=1}^n", True),
]

@pytest.mark.parametrize("claim,display,found", _NARY_ROWS)
def test_an_n_ary_operator_drawn_with_a_limit_is_its_binary_form(claim, display, found):
    """Proposition: An n-ary operator drawn with a limit is its binary form."""
    with witness_check(locals()):
        assert _latex_found(claim, display) is found and _latex_found(display, claim) is found

_FUNCTION_ROWS = [
    (r"\sin x", r"\operatorname{sin} x", True),
    (r"\sin x", "sin x", True),
    (r"\sin(x)", "sin(x)", True),
    (r"\sin(x)", r"\operatorname{sin}(x)", True),
    (r"\sin(x)", r"\sin x", False),
]

@pytest.mark.parametrize("claim,display,found", _FUNCTION_ROWS)
def test_a_function_name_and_its_argument_are_set_apart(claim, display, found):
    """Proposition: A function name and its argument are set apart."""
    with witness_check(locals()):
        assert _latex_found(claim, display) is found and _latex_found(display, claim) is found

_BARE_LATEX_ROWS = [
    (r"\alpha^2+x_1", r"\alpha^2+x_1", True),
    ("x_1+y_2", "x_1+y_2", True),
    (r"\frac{1}{2}", r"\frac{1}{2}", True),
    (r"\alpha^2", r"see \alpha^2 here", False),
    ("x__1", "x__1", False),
    # a prose word is a run of two or more letters that names no maths operator, outside braces
    ("a_1+ab", "a_1+ab", False),  # RED today: the classifier measures three letters
    ("dx_1", "dx_1", False),  # RED today
    ("x_1 is", "x_1 is", False),  # RED today
    ("a_1+abc", "a_1+abc", False),
    ("a_1+ABC", "a_1+ABC", False),  # any case
    ("x_1 sin x", "x_1 sin x", True),  # RED today: an operator name is no prose word
    ("x_1 log y", "x_1 log y", True),  # RED today
    (r"x^{abc}", r"x^{abc}", True),  # inside braces
    (r"x_1 \alpha", r"x_1 \alpha", True),  # a control word is no prose word
]


def test_a_display_span_goes_over_the_source_line_breaks_inside_it():
    """Proposition: A source blank inside a maths span draws nothing (a display span goes over line
    breaks)."""
    with witness_check(locals()):
        assert _latex_found("a=b", "<p>\\[a\n=b\\]</p>", "html")
        assert _latex_found("a=b", "<p>$$\na=b\n$$</p>", "html")

@pytest.mark.parametrize(
    "claim,display,found",
    [
        ("{xy}^2", "xy^2", True),
        ("xy^2", "{xy}^2", True),
        ("(xy)^2", "xy^2", False),
        ("xy^2", "(xy)^2", False),
        ("{xy}^2", "(xy)^2", False),
    ],
)
def test_moving_a_scripts_group_without_visible_delimiters_changes_nothing(claim, display, found):
    """Proposition: Moving a script's group without visible delimiters changes nothing."""
    got = text_claims.present(schema.Present(schema.Latex(claim)), views.html(f"<p>${display}$</p>"))[0]
    with witness_check(locals()):
        assert got is found, (claim, display, got, found)

@pytest.mark.parametrize(
    "claim,page,classes,found",
    [
        (r"\nu", "v", [["v", "\u03bd"]], True),
        (r"\nu", "v", [], False),
        (r"v", "\\nu", [["v", "\u03bd"]], True),
        (r"v", "\\nu", [], False),
    ],
)
def test_a_latex_claim_obeys_its_tests_own_identifications(claim, page, classes, found):
    """Proposition: A test's own identifications only add matches and its separations only remove them (a
    LaTeX claim reads `args.equiv` like a text claim)."""
    args = {"content": {"latex": claim}}
    if classes:
        args["equiv"] = classes
    t = mk_test("eq_latex", "present", args)
    got = {v.id: v.result for v in scorer.score({"html": f"<p>${page}$</p>"}, [t])}[t.id] == "pass"
    with witness_check(locals()):
        assert got is found, (claim, page, classes, got, found)

@pytest.mark.parametrize("point", ["Cased", "Words"])
@pytest.mark.parametrize("text", ["$0-1y^{-1}$", "\\[2-1+^{-1}\\]", "$^10-1S$5", "$1_{-1}$", "$1.5+^2$"])
def test_a_math_gold_matches_its_own_page(text, point):
    """A gold that is a page's own inline or display math matches itself at cased and folded."""
    assert chain.match(chain.tokens_of_gold(text), chain.tokens_of_output(f"<p>{text}</p>"), point, 0)

@pytest.mark.exhaustive
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_atoms_of_a_math_span_match_themselves(point):
    """Every 3- and 4-atom math span containing ^ or _ matches itself at cased and folded."""
    atoms = ["0", "1", "-", "+", "^", "_", "{", "}", "y", "S"]
    bad = [
        t
        for n in (3, 4)
        for c in itertools.product(atoms, repeat=n)
        if "^" in (t := "$" + "".join(c) + "$") or "_" in t
        if not chain.match(chain.tokens_of_gold(t), chain.tokens_of_output(f"<p>{t}</p>"), point, 0)
    ]
    assert not bad[:5], bad[:5]

@pytest.mark.parametrize("span", ["$x$", "$ x $", "$$x$$", r"\(x\)", r"\[x\]", r"$\alpha+1$"])
@pytest.mark.parametrize("mark", ["**", "__", "*", "_", "~~"])
def test_a_markdown_output_reads_as_its_html_with_maths_and_tables_held_out(span, mark):
    """Proposition: Same rendering, same verdict (a markdown output is read as its html with its maths
    spans held out of the markdown parse: holding is invisible to the emphasis)."""
    from omni_parse_bench.harness import markdown

    stand = "".join("!" if not c.isalnum() else c for c in (span[0], "q", span[-1]))
    got = markdown.to_html(f"{mark}a{mark}{span} z").replace(span, "S")
    want = markdown.to_html(f"{mark}a{mark}{stand} z").replace(stand, "S")
    with witness_check(locals()):
        assert got == want, (span, mark, got, want)
        assert markdown.to_html("**a** $x$**. Later we show** $y$ **b**").count("<strong>") == 3

def _html_found(claim, html, k=0, case=False):
    return text_claims.present(
        schema.Present(schema.Text(claim, k, exact_case=case)), views.html(html)
    )[0]

_MATRIX_CELL_ROWS = [
    ("12", r"\begin{matrix}1 & 2\end{matrix}", False),  # `&` in a matrix is a cell seam, not nothing
    ("1 & 2", r"\begin{matrix}1 & 2\end{matrix}", True),  # its own writing is found
    (r"1 \quad 2", r"\begin{matrix}1 & 2\end{matrix}", True),
    ("x=1", r"\begin{aligned}x&=1\end{aligned}", True),  # an alignment point draws nothing
    ("x&=1", r"\begin{aligned}x&=1\end{aligned}", True),
    ("1&2", r"\begin{matrix}1 & 2\end{matrix}", True),
    ("1 & 2", r"\begin{matrix}12\end{matrix}", False),  # the cells' seam is no nothing, by either fork
    ("1 & 2", r"\begin{aligned}12\end{aligned}", False),
]


@pytest.mark.parametrize("cmd", ["text", "mbox", "textrm"])
def test_a_text_group_keeps_its_blank(cmd):
    """Proposition: A text group keeps its blank: `\\text{a b}` and `\\text{ab}` are different words."""
    for gold, page in ((f"\\{cmd}{{a b}}", f"\\{cmd}{{ab}}"), (f"\\{cmd}{{ab}}", f"\\{cmd}{{a b}}")):
        got = text_claims.present(schema.Present(schema.Latex(gold)), views.html(f"<p>${page}$</p>"))[0]
        with witness_check(locals()):
            assert got is False, (gold, page)
    same = f"\\{cmd}{{a b}}"
    assert text_claims.present(schema.Present(schema.Latex(same)), views.html(f"<p>${same}$</p>"))[0]

_EXPONENT_SLASH_WRITINGS = ["$\\frac{x^2}{y}$", "x^2/y", "(x^2)/y", "x\u00b2/y", "$x^2/y$", "$(x^2)/y$"]

@pytest.mark.parametrize("point", ["Words", "Cased"])
@pytest.mark.parametrize("claim", _EXPONENT_SLASH_WRITINGS)
@pytest.mark.parametrize("page", _EXPONENT_SLASH_WRITINGS)
def test_exponents_bind_before_the_slash_so_the_writings_are_one_content(claim, page, point):
    """Proposition: A fraction written in its linear notation is the fraction (exponents bind before the
    slash)."""
    got = _html_found(claim, f"<p>{page}</p>", 0, point == "Cased")
    with witness_check(locals()):
        assert got, (claim, page, point)

@pytest.mark.parametrize(
    "claim, page, found",
    [
        # (a source blank inside a maths span draws nothing: `aab aac` is `aabaac`)
        ("see aabaac now", "<p>see <math>aab aac</math> now</p>", True),
        ("see aab aac now", "<p>see <math>aab aac</math> now</p>", False),
        ("see $aab aac$ now", "<p>see <math>aab aac</math> now</p>", False),  # typed dollars: prose
        ("see $ab$ now", "<p>see <math>ab</math> now</p>", True),
        # the markup names the span maths: its text is never re-judged as prose, so the literal-dollar claim
        # (the prose reading) is not found
        ("see \\$aab aac\\$ now", "<p>see <math>aab aac</math> now</p>", False),
        ("see \\$ab\\$ now", "<p>see <math>ab</math> now</p>", False),
        ("see \\$aab aac\\$ now", "<p>see $aab aac$ now</p>", True),  # typed dollars: prose by the test
    ],
)
def test_a_span_the_markup_names_maths_is_maths_whatever_it_holds(claim, page, found):
    """Proposition: A dollar sign opens a maths span only where a closing one leaves maths between them (a
    span the markup names maths, a `<math>` element, is maths whatever it holds: the two-prose-words test
    applies only to typed dollar delimiters)."""
    got = text_claims.present(schema.Present(schema.Text(claim, 0)), views.html(page))[0]
    with witness_check(locals()):
        assert got is found
