"""Relations of a primed symbol with a script (M362, M363) and of stacked indices (M364, M365): a
prime or several primes followed by a superscript or
subscript read the same whether the primed base is braced (`{x'}^2`) or not (`x'^2`, `x^{\\prime
2}`), and a changed
exponent or a changed number of primes still fails."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, of, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard

BASES = st.sampled_from(["p", "q", "x", r"\alpha", "T", "w"])
PRIMES = st.integers(1, 3)
SCRIPTS = st.sampled_from(
    [("", "2"), ("", "n"), ("", "{12}"), ("n", ""), ("{ij}", ""), ("i", "2"), ("k", "{n+1}")]
)


def forms(base: str, n: int, sub: str, sup: str) -> list[str]:
    """The spellings of `base` with `n` primes, a subscript and a superscript (either may be empty)
    that read as one
    equation: the primed base braced, the primes merged with the script, and the primes written as `\\prime`
    inside the exponent."""
    primes, subscript = "'" * n, f"_{sub}" if sub else ""
    braced = f"{{{base}{primes}}}{subscript}" + (f"^{sup}" if sup else "")
    merged = f"{base}{primes}" + (f"^{sup}{subscript}" if sup else subscript)
    inside = f"{base}{subscript}^{{{'\\prime ' * n}{sup.strip('{}')}}}"
    return [braced, merged, inside]


def page(tex: str) -> str:
    return f'<p>Before.</p><p><math display="block">y = {tex} + 1</math></p>'


def plain_page(tex: str) -> str:
    return f'<p><math display="block">{tex}</math></p>'


LATEX = [t for t in of(text_claims.Present) if isinstance(t.params.content, text_claims.Latex)]


@relation(
    HOLDS,
    domain="6 bases, 1-3 primes, 7 scripts (superscript, subscript, both); each written braced, merged "
    "and with \\prime",
    pool=None,
)
@given(BASES, PRIMES, SCRIPTS)
def test_primes_before_a_script_read_alike_braced_or_not(base, n, script):
    """An equation with a primed symbol and a script passes a page that writes the primed base
    braced (`{x'}^2`),
    merged (`x'^2`), or with the primes inside the exponent (`x^{\\prime 2}`), whichever form the
    test is written in. [M362]
    Why it matters for a score: TeX reads `x'^2` as one superscript and `{x'}^2` as two levels, but
    both mean (x')²;
    a correct answer must not fail for the brace the author did or did not write."""
    sub, sup = script
    for gold in forms(base, n, sub, sup):
        for out in forms(base, n, sub, sup):
            assert passes(text_claims.Present(text_claims.Latex(f"y = {gold} + 1")), page(out)), (gold, out)


@relation(
    HOLDS,
    domain="6 bases, 1-3 primes, 7 scripts; the output has one prime more or less, or another exponent "
    "or subscript, in any written form",
    pool=None,
)
@given(BASES, PRIMES, SCRIPTS, st.sampled_from(["prime", "script"]))
def test_primes_before_a_script_with_another_count_or_exponent_still_fail(base, n, script, what):
    """The same test fails when the page writes one prime more or less, or another script, in any of
    the forms. [M363]
    Why it matters for a score: the reading joins two spellings of one equation and no others."""
    sub, sup = script
    test = text_claims.Present(text_claims.Latex(f"y = {forms(base, n, sub, sup)[0]} + 1"))
    if what == "prime":
        others = forms(base, n + 1, sub, sup) + (
            forms(base, n - 1, sub, sup)
            if n > 1
            else [f"{base}" + (f"_{sub}" if sub else "") + (f"^{sup}" if sup else "")]
        )
    else:
        others = forms(base, n, sub + "x" if sub else sub, sup + "x" if sup else sup)
    assert others
    for out in others:
        assert not passes(test, page(out)), out


PRIMED = re.compile(r"(?<![\^_\w}])\{([^{}\s]*?)('+)\}(?=[\^_])")


def swap(tex: str, to_braced: bool) -> str:
    return (
        re.sub(r"(?<![\w}])([A-Za-z]|\\[A-Za-z]+)('+)(?=[\^_])", r"{\1\2}", tex)
        if to_braced
        else PRIMED.sub(r"\1\2", tex)
    )


@every_real_test(
    {"M362": "latex tests", "M363": "latex tests"},
    note="every real equation test with a primed symbol before a script passes its answer page written "
    "with that group braced or unbraced, and fails the page with one prime more",
)
def test_every_real_primed_equation_reads_alike_braced_or_not():
    """Every real equation test that writes a prime next to a script passes its own answer with the primed
    groups braced and with them unbraced, and fails the answer with one more prime on the first
    group. [M362, M363]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad, seen = [], 0
    for t in pool_shard(LATEX):
        tex = t.params.content.latex
        braced, plain = swap(tex, True), swap(tex, False)
        if not re.search(r"'+\}?[\^_]", tex) or tex.count("$") or "\\begin" in tex:
            continue
        seen += 1
        want = passes(t.params, plain_page(tex))
        if not want:
            continue
        for variant in (braced, plain):
            other = text_claims.Present(text_claims.Latex(variant))
            if not passes(other, plain_page(tex)) or not passes(t.params, plain_page(variant)):
                bad.append(t.id)
        more = re.sub(r"'(?=[\^_}])", "''", plain, count=1)
        if more != plain and passes(t.params, plain_page(more)):
            bad.append(t.id + " (extra prime)")
    assert not bad, f"{len(bad)} of {seen} primed equation tests read differently by braces: {bad[:6]}"


STACK = re.compile(r"\\substack\{([^{}\\]+?)\\\\([^{}\\]+?)\}")
ATOP = re.compile(r"\{([^{}\\]+?) \\atop ([^{}\\]+?)\}")
GENFRAC = r"\genfrac{}{}{0pt}{}{\1}{\2}"
LETTERS = st.sampled_from(["k", "i=n", "j", "1", "2", r"\alpha", "m+1"])


def stacks(a: str, b: str) -> list[str]:
    return [f"{{{a} \\atop {b}}}", f"\\substack{{{a}\\\\{b}}}", f"\\genfrac{{}}{{}}{{0pt}}{{}}{{{a}}}{{{b}}}"]


@relation(
    HOLDS,
    domain="7 index texts twice, an index of two stacked rows in a sum, a product and a sequence index, "
    "each written with \\atop, \\substack and \\genfrac",
    pool=None,
)
@given(LETTERS, LETTERS, st.sampled_from([r"\sum_{%s} x", r"a_{%s\cdot b}", r"\prod^{%s} y"]))
def test_stacked_indices_read_alike_however_written(top, bottom, frame):
    """An equation with two indices stacked in a script passes a page that writes the stack with
    `\\atop`, with
    `\\substack` or with `\\genfrac` and no rule, whichever form the test is written in. [M364]
    Why it matters for a score: the three draw the same stack; a correct answer must not fail for
    the command the
    author chose."""
    for gold in stacks(top, bottom):
        for out in stacks(top, bottom):
            assert passes(text_claims.Present(text_claims.Latex(frame % gold)), plain_page(frame % out)), (
                gold,
                out,
            )


@relation(
    HOLDS,
    domain="7 index texts twice, an index of two stacked rows in a sum; the page swaps the rows, drops "
    "the stack for a flat index, or changes a row",
    pool=None,
)
@given(LETTERS, LETTERS)
def test_stacked_indices_with_other_content_still_fail(top, bottom):
    """The same test fails when the page swaps the two rows, writes them side by side, or changes
    one of them. [M365]
    Why it matters for a score: the reading joins three spellings of one stack and nothing else."""
    if top == bottom:
        return
    test = text_claims.Present(text_claims.Latex(r"\sum_{" + stacks(top, bottom)[0] + "} x"))
    others = [r"\sum_{" + s + "} x" for s in stacks(bottom, top) + stacks(top, bottom + "x")]
    others += [rf"\sum_{{{top}_{{{bottom}}}}} x", rf"\sum_{{{top} {bottom}}} x"]
    for out in others:
        assert not passes(test, plain_page(out)), out


@every_real_test(
    {"M364": "latex tests", "M365": "latex tests"},
    note="every real equation test with two stacked indices passes its answer written with the other "
    "two commands, and fails with the rows swapped",
)
def test_every_real_stacked_index_reads_alike_however_written():
    """Every real equation test that stacks two indices passes its own answer written with `\\atop`,
    `\\substack`
    and `\\genfrac`, and fails the answer with the two rows swapped, whenever it passes its answer.
    [M364, M365]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad, seen = [], 0
    for t in pool_shard(LATEX):
        tex = t.params.content.latex
        if not (STACK.search(tex) or ATOP.search(tex)):
            continue
        seen += 1
        if not passes(t.params, plain_page(tex)):
            continue
        variants = [
            ATOP.sub(lambda m, i=i: stacks(m[1], m[2])[i], STACK.sub(lambda m: stacks(m[1], m[2])[0], tex))
            for i in (0, 1, 2)
        ]
        if not all(passes(t.params, plain_page(v)) for v in variants):
            bad.append(t.id)
        swapped = STACK.sub(lambda m: stacks(m[2], m[1])[1], ATOP.sub(lambda m: stacks(m[2], m[1])[0], tex))
        if (
            swapped != tex
            and any(m[1] != m[2] for m in [*STACK.finditer(tex), *ATOP.finditer(tex)])
            and passes(t.params, plain_page(swapped))
        ):
            bad.append(t.id + " (swapped)")
    assert not bad, f"{len(bad)} of {seen} stacked-index tests read differently by command: {bad[:6]}"
