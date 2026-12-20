"""LaTeX symbols, the published symbol table, and math spacing/script/accent reading laws."""

import csv
import hashlib
import html
import sys
from pathlib import Path

import pytest
from support import tex_symbol_cases as texsymbols

sys.path.insert(0, str(Path(__file__).parent))

import texgen_check as tc  # noqa: E402
import texsymbols as ts  # noqa: E402

from omni_parse_bench import chain  # noqa: E402
from omni_parse_bench.math import katexread, mathread, mathspans  # noqa: E402
from omni_parse_bench.reading import views  # noqa: E402
from omni_parse_bench.scorers import unit_tests as scorer  # noqa: E402
from omni_parse_bench.scorers.unit_tests import (  # noqa: E402
    format_marks as layout_format,
)
from omni_parse_bench.scorers.unit_tests import (
    schema,
    text_claims,  # noqa: E402
)

ROWS = list(csv.DictReader(open(Path(__file__).parent / "tex_symbol_table.csv", encoding="utf-8")))

_UM_SHA256 = "225ad876adb385f1471392a3126c2b7d88996e7e698f7a2eda87441fae90137c"
_KS_SHA256 = "442d2b363f42c32a47a029adc4459b421503a5a17c9e2e95ab093d3f1e1ae82e"
_CONTEXT_CLASS_MIN = 3
_PRODUCT_DOT = "\u22c5"
_DRAWN_OVERRIDES = {
    "implies": "\u27f9",
    "impliedby": "\u27f8",
    "cdotp": _PRODUCT_DOT,
    "centerdot": _PRODUCT_DOT,
    "sdot": _PRODUCT_DOT,
}
CHECKED_BOX_COMMANDS = {"boxtimes", "blacksquare"}


def hexs(s: str) -> str:
    return " ".join(f"U+{ord(c):04X}" for c in s)


def _set_sha256(rows: list[dict[str, str]]) -> str:
    items = sorted((r["command"], r["probe"], r["source"]) for r in rows)
    return hashlib.sha256("\0".join("|".join(x) for x in items).encode()).hexdigest()


def _verdict(t, page: str) -> str:
    if t is None:
        return "refused"
    [v] = scorer.score({"html": page}, [t])
    return "pass" if v.result == "pass" else "fail"


def _claim_latex(c: str):
    try:
        return tc.make_test(c)
    except ValueError:
        return None


def _claim_text(u: str):
    raw = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": u, "max_diffs": 0}},
        "settings": {},
    }
    try:
        return tc.gold_mod.parse("p", {"tests": [raw]})[0]
    except ValueError:
        return None


def passes(gold: str, page: str) -> bool:
    return text_claims.present(schema.Present(schema.Text(gold, 0)), views.html(page))[0]


def latex_passes(claim: str, page: str) -> bool:
    return text_claims.present(schema.Present(schema.Latex(claim)), views.html(f"<p>{page}</p>"))[0]


# ------------------------------------------------------------------ published symbol table


def test_the_table_covers_the_published_symbol_sets():
    um = [r for r in ROWS if "unicode-math" in r["source"]]
    ks = [r for r in ROWS if "katex-symbols" in r["source"]]
    assert _set_sha256(um) == _UM_SHA256
    assert _set_sha256(ks) == _KS_SHA256
    assert all(r["katex"] == "accept" for r in ks)


def test_every_accepted_command_draws_the_recorded_glyph_and_class():
    bad = []
    for r in ROWS:
        o = ts.render(r["probe"])
        if r["katex"] == "reject":
            if ts.ok(o):
                bad.append((r["command"], "now accepted"))
            continue
        if not ts.ok(o):
            bad.append((r["command"], "now rejected"))
            continue
        if hexs(ts.mathml_text(o)) != r["katex_codepoints"]:
            bad.append((r["command"], hexs(ts.mathml_text(o)), r["katex_codepoints"]))
        if r["glyph_command"] == "True" and r["katex_class"]:
            c = ts.render(f"x {r['probe']} y")
            cl = ts.html_classes(c) if ts.ok(c) else []
            got = (
                (cl[1] if len(cl) >= _CONTEXT_CLASS_MIN else (cl[0] if cl else "")).split()[0].lstrip("m")
                if cl
                else ""
            )
            if got != r["katex_class"]:
                bad.append((r["command"], "class", got, r["katex_class"]))
    assert not bad, bad[:10]


def test_the_reader_and_the_verdicts_are_as_recorded():
    bad = []
    for r in ROWS:
        if r["katex"] != "accept":
            continue
        tex = r["probe"]
        rd = mathread.reading(f"${tex}$")
        if hexs(rd) != r["reader_codepoints"]:
            bad.append((r["command"], "reader", hexs(rd), r["reader_codepoints"]))
        if r["glyph_command"] != "True":
            continue
        u = "".join(chr(int(x[2:], 16)) for x in r["katex_codepoints"].split())
        lt = _claim_latex(tex)
        got = {
            "tex-claim/prose-page": _verdict(lt, f"<p>{html.escape(u, quote=False)}</p>"),
            "prose-claim/tex-page Words": _verdict(
                _claim_text(u), f"<p>${html.escape(tex, quote=False)}$</p>"
            ),
        }
        recorded = dict(x.split("=", 1) for x in r["verdicts"].split(";") if "=" in x)
        for k, v in got.items():
            if (v == "fail") != (recorded.get(k) == "fail"):
                bad.append((r["command"], k, v, recorded.get(k)))
    assert not bad, bad[:10]


# ------------------------------------------------------------------ text-view symbol readings


def test_negation_in_latex_reads_as_the_negation_sign():
    assert chain.fold_text(r"$\neg p$") == chain.fold_text(r"$\lnot p$") == "¬p"
    assert passes("¬p", r"<p>$\neg p$</p>")
    assert passes(r"$\neg p$", "<p>¬p</p>")


def test_a_dropped_negation_is_not_the_proposition():
    assert not passes("¬p", "<p>p</p>")
    assert not passes("¬p", r"<p>$p \wedge q$</p>")


@pytest.mark.parametrize("command, char", sorted(texsymbols.SYMBOLS.items()))
def test_every_added_symbol_matches_its_character_both_ways(command, char):
    char = _DRAWN_OVERRIDES.get(command, char)
    latex, written = rf"$a \{command} b$", f"a{char}b"
    assert chain.fold_text(latex) == chain.fold_text(written)
    assert passes(written, f"<p>{latex}</p>")
    assert passes(latex, f"<p>{written}</p>")


@pytest.mark.parametrize(
    "command, other",
    [
        ("neg", r"\wedge"),
        ("land", r"\lor"),
        ("ne", r"\leq"),
        ("rarr", r"\larr"),
        ("iff", r"\implies"),
        ("empty", r"\in"),
        ("sub", r"\supe"),
        ("infin", r"\partial"),
    ],
)
def test_a_different_symbol_still_fails(command, other):
    assert not passes(rf"$a \{command} b$", rf"<p>$a {other} b$</p>")
    assert not passes(rf"$a {other} b$", rf"<p>$a \{command} b$</p>")


@pytest.mark.parametrize(
    "command, char", sorted((k, v) for k, v in texsymbols.SYMBOLS.items() if k not in CHECKED_BOX_COMMANDS)
)
def test_every_added_symbol_is_what_the_equation_test_renders(command, char):
    rendered = katexread.symbols(rf"a \{command} b")
    assert rendered is not None and len(rendered) == _CONTEXT_CLASS_MIN, command
    assert chain.fold_text(rendered[1]) == chain.fold_text(char), (command, rendered[1], char)


@pytest.mark.parametrize("pylatexenc_char, katex_char", [("⟺", "⇔"), ("⟷", "↔"), ("⌅", "⊼")])
def test_a_glyph_pylatexenc_writes_folds_with_the_one_katex_renders(pylatexenc_char, katex_char):
    assert chain.fold_text(f"a{pylatexenc_char}b") == chain.fold_text(f"a{katex_char}b")


@pytest.mark.parametrize("left_glyph, right_glyph", [("⟺", "⇔"), ("⟷", "↔"), ("⌅", "⊼")])
def test_equivalent_arrow_and_operator_glyphs_fold_together(left_glyph, right_glyph):
    assert chain.fold_text(f"a{left_glyph}b") == chain.fold_text(f"a{right_glyph}b")


@pytest.mark.parametrize(
    "latex, gold",
    [
        (r"\Longleftrightarrow", "⟺"),
        (r"\Longleftrightarrow", "⇔"),
        (r"\blacktriangle", "▴"),
        (r"\barwedge", "⌅"),
        (r"\barwedge", "⊼"),
        (r"\blacksquare", "■"),
        (r"\blacksquare", "☒"),
    ],
)
def test_a_gold_in_either_glyph_of_these_commands_still_passes(latex, gold):
    assert passes(f"a{gold}b", rf"<p>$a {latex} b$</p>")


@pytest.mark.parametrize("command", texsymbols.TEXT)
def test_text_in_math_keeps_its_words(command):
    assert chain.fold_text(rf"$x \{command}{{if }} y$") == chain.fold_text(r"$x \text{if } y$") == "xif y"
    assert passes("xif y", rf"<p>$x \{command}{{if }} y$</p>")
    assert not passes("x y", rf"<p>$x \{command}{{if }} y$</p>")


@pytest.mark.parametrize(
    "latex, unicode",
    [
        (r"\leqslant", "≤"),
        (r"\geqslant", "≥"),
        (r"\leqq", "≤"),
        (r"\geqq", "≥"),
        (r"\subseteqq", "⊆"),
        (r"\supsetneqq", "⊋"),
    ],
)
def test_slanted_and_double_line_relations_read_as_the_plain_relation(latex, unicode):
    assert passes(f"a{unicode}b", rf"<p>$a {latex} b$</p>")
    assert passes(rf"$a {latex} b$", f"<p>a{unicode}b</p>")
    assert not passes(f"a{unicode}b", r"<p>$a \neq b$</p>")


def test_what_the_table_leaves_alone_is_unchanged():
    assert chain.fold_text(r"$a \ldots b$") == chain.fold_text("a...b") == "a...b"
    assert chain.fold_text(r"$30^\circ$") == "30°"
    assert not passes(r"$a \preceq b$", r"<p>$a \prec b$</p>")


# ------------------------------------------------------------------ accents, slashes, spacing and scripts


def test_overset_is_not_a_stack_and_keeps_both_operands():
    assert latex_passes(r"\overset{x}{y}", r"$\overset{x}{y}$")
    assert not latex_passes(r"{x \atop y}", r"$\overset{x}{y}$")
    assert not latex_passes(r"\overset{x}{y}", "$y$")
    assert latex_passes(r"{x \atop y}", r"$\underset{y}{x}$")


def test_three_and_four_dots_over_a_letter_are_its_accent():
    assert katexread.to_text(r"\dddot{x}", False) == "x\u20db"
    assert katexread.to_text(r"\ddddot{x}", False) == "x\u20dc"
    assert latex_passes(r"\dddot{x}", r"$\dddot{x}$")


def test_a_drawn_backslash_is_a_backslash_and_the_set_minus_is_the_set_minus():
    assert katexread.to_text(r"\backslash", False) == "\\"
    assert latex_passes(r"\backslash", "\\")
    assert latex_passes(r"a\backslash b", r"a \ b")
    assert latex_passes(r"a\setminus b", "a∖b")
    assert not latex_passes(r"\backslash", "∖")
    assert not latex_passes(r"a\setminus b", r"a \ b")


def test_the_dollar_after_an_escaped_dollar_closes_the_span():
    assert [(s.start, s.end) for s in mathspans.find(r"$\$$")] == [(0, 4)]
    assert [(s.start, s.end) for s in mathspans.find(r"$x\$$")] == [(0, 5)]
    assert latex_passes(r"\$", "$")
    assert latex_passes(r"x\$", "x$")


@pytest.mark.parametrize(
    "plain, spaced, same",
    [
        (r"x^a\alpha", r"x^a\quad\alpha", False),
        (r"x^a b", r"x^a\quad b", False),
        (r"x^{ab}\alpha", r"x^{ab}\quad\alpha", False),
        (r"x^y i", r"x^y\quad i", False),
        (r"x^a b", r"x^a\qquad b", False),
    ],
)
def test_a_quad_after_a_script_draws_nothing_a_reading_keeps(plain, spaced, same):
    assert latex_passes(plain, f"${spaced}$") is same
    assert latex_passes(spaced, f"${plain}$") is same


@pytest.mark.parametrize("thin, quad", [(r"x_2\,2", r"x_2\quad2"), (r"x_2\,a", r"x_2\quad a")])
def test_no_number_forms_across_a_lowered_digit_so_a_thin_space_and_a_quad_read_alike(thin, quad):
    assert latex_passes(thin, f"${quad}$")
    assert latex_passes(quad, f"${thin}$")


def test_a_thin_space_between_digits_still_differs_from_a_quad():
    assert not latex_passes(r"2\,2", r"$2\quad2$")
    assert not latex_passes(r"2\quad2", r"$2\,2$")


@pytest.mark.parametrize(
    "a, b", [(r"x^2\,2", r"x^2\quad2"), (r"x^2\,2", "x^2 2"), (r"x^{12}\,2", r"x^{12}\quad2")]
)
def test_a_raised_run_never_joins_a_baseline_digit_run(a, b):
    assert latex_passes(a, f"${b}$")
    assert latex_passes(b, f"${a}$")


def test_a_raised_digit_then_a_digit_is_not_one_number():
    assert not latex_passes(r"x^2\,2", "x22")
    assert not latex_passes(r"x^2\quad2", "x22")


@pytest.mark.parametrize(
    "a, b",
    [
        (r"2i\,2", r"2i\quad2"),
        (r"2i2", r"2i\quad2"),
        (r"x\,\alpha^2", r"x\quad\alpha^2"),
        (r"iy^2", r"i\quad y^2"),
        (r"x\,y", r"x\quad y"),
    ],
)
def test_outside_a_digit_seam_a_spacing_command_leaves_no_symbol(a, b):
    assert latex_passes(a, f"${b}$")
    assert latex_passes(b, f"${a}$")


@pytest.mark.parametrize(
    "a, b",
    [
        (r"2^x\,2", r"2^x\;2"),
        (r"x_2\,a", r"x_2\quad a"),
        (r"2_2\,2", r"2_22"),
        (r"2^2\,2", r"2^22"),
        (r"\sqrt{2}\,2", r"\sqrt{2}\quad2"),
        (r"\sqrt{2}\,2", r"\sqrt{2}2"),
        (r"\frac{2}{3}\,2", r"\frac{2}{3}\quad2"),
        (r"\frac{2}{3}2", r"\frac{2}{3}\;2"),
        (r"x_{\,2}", r"x_{\quad2}"),
        (r"2^{2\,}", r"2^{2\quad}"),
        (r"\frac{2\,}{2}", r"\frac{2\quad}{2}"),
        (r"\frac{2}{\,2}", r"\frac{2}{\quad2}"),
        (r"x\,2^2", r"x2^2"),
        (r"2^2\,\alpha", r"2^2\quad\alpha"),
        (r"i2^2", r"i\!2^2"),
        (r"2^x2", r"2^x\;2"),
        (r"x\quad y_2", r"xy_2"),
        (r"\alpha\quad\alpha_2", r"\alpha\,\alpha_2"),
        (r"x\quad2^2", r"x2^2"),
        (r"\alpha\,2^2", r"\alpha\quad2^2"),
        (r"i\quad2^2", r"i2^2"),
        (r"2^x\quad2", r"2^x2"),
        (r"2^x\,2", r"2^x\quad2"),
    ],
)
def test_a_blank_beside_a_script_a_root_or_a_fraction_leaves_no_symbol(a, b):
    assert latex_passes(a, f"${b}$")
    assert latex_passes(b, f"${a}$")


@pytest.mark.parametrize(
    "a, b",
    [
        (r"2^2\;2", "2^22"),
        (r"2^2\;2", r"2^2\,2"),
        (r"2_2\;2", "2_22"),
        (r"2_2\quad2", "2_22"),
        ("2^2~2", "2^22"),
    ],
)
def test_a_script_on_a_number_ends_its_run_and_a_blank_after_it_is_a_blank(a, b):
    assert not latex_passes(a, f"${b}$")
    assert not latex_passes(b, f"${a}$")


@pytest.mark.parametrize(
    "claim, page",
    [
        (r"\int_a^b f dx", "Then ∫<sub>a</sub><sup>b</sup> fdx holds."),
        (r"\sum_{i}^{n} x", "Then ∑<sub>i</sub><sup>n</sup> x holds."),
        (r"\sum_i^n x", "Then $\\sum_i^n\\, x$ holds."),
        (r"\prod_{i=1}^{n} y", "Then ∏<sub>i=1</sub><sup>n</sup> y holds."),
        (r"\bigcup_{0}^{1} f dx", "Then ⋃<sub>0</sub><sup>1</sup> fdx holds."),
        (r"\bigcap_{0}^{1} f dx", "Then $\\bigcap_{0}^{1}\\, f dx$ holds."),
        (r"\bigcap_{0}^{1} f dx", "Then ⋂<sub>0</sub><sup>1</sup> fdx holds."),
        (r"\bigcup_0 f dx", "Then ⋃<sub>0</sub> fdx holds."),
    ],
)
def test_a_big_operator_with_its_limits_ends_a_run_so_no_word_glues_across_it(claim, page):
    assert latex_passes(claim, page)


@pytest.mark.parametrize(
    "src, read, exponents",
    [
        (r"$\{x\}$", "{x}", "{x}"),
        (r"$M = \{m_1, \dots, m_r\}$", "M={m1,…,mr}", "M={m₁,…,mr}"),
        (r"$\left\{ a \right.$", "{a", "{a"),
        (r"$a\_b$", "a_b", "a_b"),
        (r"$x^٢$", "x٢", "x^٢"),
        (r"$x^{٢٣}$", "x٢٣", "x^٢٣"),
        (r"$f_{٢}$", "f٢", "f_٢"),
    ],
)
def test_the_reader_leaves_no_residue_and_loses_no_drawn_brace_or_script_marker(src, read, exponents):
    assert mathread.reading(src) == read
    assert mathread.exponents(src, read) == exponents


@pytest.mark.parametrize("accent", [r"\bar", r"\hat", r"\tilde", r"\vec"])
@pytest.mark.parametrize("form, mark", [("sub", "_"), ("sup", "^")])
@pytest.mark.parametrize("script", ["1", "ab"])
def test_a_script_on_an_accent_is_a_script_as_one_on_a_root_or_a_symbol_is(accent, form, mark, script):
    tex = f"${accent}{{x}}{mark}{{{script}}}$"
    base = mathread.reading(f"${accent}{{x}}$")
    page = views.html(f"<p>{tex}</p>")
    assert layout_format.format_mark(layout_format.Format(base, script, None, 0, (form,), ()), page)[0]
    other = "sup" if form == "sub" else "sub"
    assert not layout_format.format_mark(layout_format.Format(base, script, None, 0, (other,), ()), page)[0]
    assert not layout_format.format_mark(layout_format.Format(base, script, None, 0, (), (form,)), page)[0]


@pytest.mark.parametrize(
    "newline, blank",
    [
        ("$7\na$", "$7 a$"),
        ("$x\n+\ny$", "$x+y$"),
        ("$a\n\\frac {1}\n{2}$", r"$a\frac{1}{2}$"),
        ("$$x\ny$$", "$$xy$$"),
    ],
)
def test_a_line_break_in_the_source_of_a_span_draws_nothing(newline, blank):
    def tokens(page):
        return [(t.cls, t.text) for t in chain.tokens_of_output(f"<p>{page}</p>")]

    assert tokens(newline) == tokens(blank)
    assert latex_passes(blank.strip("$"), f"<p>{newline}</p>")


def test_a_dollar_amount_across_a_line_break_is_still_currency():
    assert passes("$5", "<p>It costs $5\nor $6.</p>") and passes("$6", "<p>It costs $5\nor $6.</p>")
