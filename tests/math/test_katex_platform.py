"""KaTeX platform invariance, vendored bundle patches, mhchem support, and runtime/nesting limits."""

import hashlib
import json
import subprocess
import sys
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from support.work_lines import lines_run

from omni_parse_bench.math import _pykatex, katex, katexread, tex_prepass
from omni_parse_bench.reading import caps
from omni_parse_bench.scorers.unit_tests import ops

_FIXTURE_PATH = Path(__file__).with_name("katex_platform_fixture.json")
_FIXTURE_SHA256 = "87c27c50257b3b09caf0e926b7886181338c6b2d3703044266da28912630003a"
FIXTURE = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))

_HASH_PREFIX_LEN = 16
_ERR_PREFIX_LEN = 200
_MIN_FIXTURE_ERRORS = 100
_MIN_FIXTURE_RENDERS = 500
_SUBPROCESS_TIMEOUT_S = 120
_RUNTIME_ERR_TIMEOUT_S = 60
_DEEP_BRACE_COUNT = 10_000
_FAST_FAIL_SECONDS = 2
_PRINTED_BRACE_COUNT = 200
_LONG_SPAN_REPEATS = 2_500_000
_MEDIUM_SPAN_REPEATS = 250_000
_MAX_PYTHON_LINES = 800
_THREAD_POOL_WORKERS = 4
_THREAD_CALL_COUNT = 32
_BUNDLE_VERSION = "KaTeX 0.16.22"
_ADDITION_DOT = "\u22c5"


def render_fixture_entry(tex: str, display: bool) -> str:
    k = katex.runtime()
    try:
        rendered = _pykatex.render(
            tex,
            output="mathml",
            display_mode=display,
            strict="ignore",
            throw_on_error=True,
            trust=False,
            macros=k.macros,
            katex_js=katex.KATEX,
            limits=k.limits,
        )
        return hashlib.sha256(rendered.encode()).hexdigest()[:_HASH_PREFIX_LEN]
    except BaseException as ex:
        return f"ERR:{type(ex).__name__}:{str(ex)[:_ERR_PREFIX_LEN]}"


def drawn(tex: str) -> str:
    return katex.runtime().mathml(tex, False)


def run_isolated_subprocess(code: str) -> subprocess.CompletedProcess:
    """Run `code` in a fresh isolated interpreter on this checkout's package (never an installed copy)."""
    root = Path(katexread.__file__).parents[2]
    head = f"import sys\nsys.path.insert(0, {str(root)!r})\n"
    return subprocess.run(
        [sys.executable, "-I", "-c", head + textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=_SUBPROCESS_TIMEOUT_S,
    )


# ------------------------------------------------------------------ platform fixture


def test_every_fixture_string_renders_to_the_recorded_result():
    assert hashlib.sha256(_FIXTURE_PATH.read_bytes()).hexdigest() == _FIXTURE_SHA256
    wrong = {
        t[:60]: (want, got)
        for t, modes in FIXTURE.items()
        for m, want in modes.items()
        if (got := render_fixture_entry(t, m == "True")) != want
    }
    assert not wrong, list(wrong.items())[:3]


def test_the_fixture_holds_both_renders_and_the_display_only_errors():
    values = [v for modes in FIXTURE.values() for v in modes.values()]
    errors = sum(v.startswith("ERR:") for v in values)
    assert errors >= _MIN_FIXTURE_ERRORS and len(values) - errors > _MIN_FIXTURE_RENDERS
    assert "[(N) / (Z)]^{1/2}" in FIXTURE


# ------------------------------------------------------------------ bundle patches and mhchem


@pytest.mark.parametrize("align", ["l", "r", "c"])
def test_the_bundle_reads_the_cfrac_alignment_argument(align):
    """A continued fraction's alignment argument draws nothing, and a fraction of two whole numbers draws
    as its glyph's decomposition, about the fraction slash (`½` is `1⁄2`)."""
    drawn_ = katexread.to_text(rf"\cfrac[{align}]{{1}}{{2}}")
    assert drawn_ == katexread.to_text(r"\cfrac{1}{2}") == " 1\u20442 "


def test_the_mhchem_file_is_of_the_bundles_version():
    folder = Path(katexread.__file__).parent / "katex"
    assert _BUNDLE_VERSION in (folder / "README.md").read_text()
    assert "mhchem" in (folder / "mhchem.js").read_text()


def test_a_count_is_drawn_as_a_subscript_and_a_charge_as_a_superscript():
    assert "<msub>" in drawn(r"\ce{H2O}")
    assert "<msup>" in drawn(r"\ce{SO4^2-}")


def test_the_full_stop_of_a_hydrate_is_drawn_as_the_addition_dot():
    ml = drawn(r"\ce{CuSO4.5H2O}")
    assert "<mo" in ml and _ADDITION_DOT in ml
    assert katexread.to_text(r"\ce{CuSO4.5H2O}") == katexread.to_text(r"\ce{CuSO4 \cdot 5H2O}")


# ------------------------------------------------------------------ nesting, cost and runtime limits


@pytest.mark.parametrize(
    "span",
    [
        "'$' + r'\\dots ' * 15000 + '$'",
        "'$$' + r'\\dots\\dots' * 5000 + '$$'",
        "'$' + '{' * 3000 + 'x' + '}' * 3000 + '$'",
        "r'$\\frac{1}{' * 500 + 'x' + '}$' * 500",
        "'$' + r'\\sqrt' * 3000 + ' x$'",
        "'$' + r'\\left(' * 3000 + 'x' + r'\\right)' * 3000 + '$'",
    ],
)
def test_pathological_math_fails_cleanly_instead_of_killing_the_process(span):
    out = run_isolated_subprocess(f"""
        from omni_parse_bench.math import katexread
        from omni_parse_bench.scorers.unit_tests import ops
        html = "<p>" + {span} + "</p>"
        print(ops.match_math(r"a \\dots b", html)[0])
    """)
    assert out.returncode == 0, (out.returncode, out.stderr[-300:])
    assert out.stdout.split("\n")[:1] == ["False"], out.stdout


def test_a_page_that_survives_a_pathological_span_still_scores_its_other_math():
    out = run_isolated_subprocess(r"""
        from omni_parse_bench.scorers.unit_tests import ops
        html = "<p>$x^2 + y$</p><p>$" + r"\dots " * 15000 + "$</p>"
        print(ops.match_math("x^2 + y", html))
    """)
    assert out.returncode == 0, (out.returncode, out.stderr)
    assert out.stdout.strip() == "(True, '')", out.stdout


def test_nesting_at_the_bound_renders_and_one_past_it_does_not():
    def nested(n: int) -> str:
        return r"\frac{1}{" * n + "x" + "}" * n

    assert katexread.symbols(nested(caps.MAX_NESTING)) is not None
    assert katexread.symbols(nested(caps.MAX_NESTING + 1)) is None
    assert katexread.symbols(r"\left(" * caps.MAX_NESTING + "x" + r"\right)" * caps.MAX_NESTING)
    too_many = caps.MAX_NESTING + 1
    assert katexread.symbols("{" * too_many + "x" + "}" * too_many) is None


def test_ten_thousand_nested_braces_fail_fast_with_bounded_cost():
    """Math nested more than `MAX_NESTING` groups deep is not read; the guard fails before KaTeX renders."""
    deep = "{" * _DEEP_BRACE_COUNT + "x" + "}" * _DEEP_BRACE_COUNT
    started = time.perf_counter()
    assert tex_prepass.too_deep(deep)
    assert katexread.symbols(deep) is None
    assert time.perf_counter() - started < _FAST_FAIL_SECONDS


def test_printed_braces_do_not_count_toward_the_nesting_bound():
    assert katexread.symbols(r"\{" * _PRINTED_BRACE_COUNT + "x" + r"\}" * _PRINTED_BRACE_COUNT) is not None


def test_a_test_whose_own_equation_is_too_deep_says_it_does_not_render():
    deep = r"\frac{1}{" * (caps.MAX_NESTING + 1) + "x" + "}" * (caps.MAX_NESTING + 1)
    assert ops.match_math(deep, "<p>$x$</p>") == (False, "the test's LaTeX doesn't render")


def test_a_five_million_character_span_is_cut_off_within_the_limit():
    def cold() -> None:
        katexread.clear_caches()
        katex.parse_equation_mathml.cache_clear()

    tex = "x+" * _LONG_SPAN_REPEATS
    cold()
    assert katexread.symbols(tex) is None
    for span in ("x+" * _MEDIUM_SPAN_REPEATS, tex):
        cold()
        lines, cut = lines_run(lambda span=span: katexread.symbols(span))
        assert cut is None
        assert lines <= _MAX_PYTHON_LINES, (len(span), lines)
    assert katexread.symbols("x^2 + y") is not None


def test_each_thread_reads_math_on_its_own_context_without_a_global_lock():
    with ThreadPoolExecutor(_THREAD_POOL_WORKERS) as pool:
        got = list(pool.map(lambda n: katexread.symbols(f"x_{n} + y"), range(_THREAD_CALL_COUNT)))
    assert all(g is not None for g in got) and len(set(got)) == _THREAD_CALL_COUNT


def test_a_missing_math_runtime_is_an_environment_error_never_an_unrenderable_equation():
    root = Path(katexread.__file__).parents[2]
    code = (
        f"import sys\nsys.path.insert(0, {str(root)!r})\nsys.modules['quickjs'] = None\n"
        "from omni_parse_bench.math import katex, katexread\n"
        "from omni_parse_bench.scorers.unit_tests import ops, tests\n"
        "for call in (lambda: katexread.symbols('x', False), lambda: ops.match_math('x', '<p>$x$</p>'),\n"
        "             lambda: tests._renders('t', 'gold', {'latex': 'x'})):\n"
        "    try: print('VERDICT', call())\n"
        "    except katex.MathRuntimeError as e: print('ENV', str(e)[:30])\n"
        "    except Exception as e: print('OTHER', type(e).__name__, str(e)[:60])\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=_RUNTIME_ERR_TIMEOUT_S,
    ).stdout
    assert out.split("\n")[:3] == ["ENV the math runtime is missing: i"] * 3, out


def test_a_runtime_that_cannot_start_is_an_environment_error(monkeypatch):
    def boom(*a, **k):
        raise _pykatex.BundleError("failed to initialize KaTeX bundle")

    monkeypatch.setattr(_pykatex, "render", boom)
    with pytest.raises(katex.MathRuntimeError):
        katex.runtime().render("x", False)
    monkeypatch.undo()
    assert katex.runtime().render(r"\frac{", False).get("error")
