"""Dataset-mode @every_real_test checks from test_equivalences.py."""

from __future__ import annotations

import re

import unicodedata2 as unicodedata
from metamorphic.common import escaped, every_real_test, passes, text_test
from metamorphic.test_math_and_equations import (
    DISTINCT_REWRITES,
    EQUIVALENT_REWRITES,
    FIXED_LATEX,
    _skipped,
    format_test,
)
from metamorphic.test_math_and_equations import OTHER

from omni_parse_bench.chain import fold_text as fold
from omni_parse_bench.scorers.unit_tests import schema

from ._helpers import run_meta


@every_real_test("text strings")
def test_every_real_text_string_beside_a_leading_decimal_or_a_separator_dot_keeps_its_relation(
    dataset_ctx, sample_pools
):
    """After each real text string, a raised dot and digits: a test for the string with a full stop fails on
    the page with a raised dot, whatever the string ends in, and the other way round. [M80, M81]
    Why it matters for a score: it is M80 and M81 on the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        p = t.params
        if not isinstance(p, schema.Present) or not isinstance(p.content, schema.Text):
            return []
        x = p.content.text
        if not x or re.search(r"[$\\<>&]", x) or x[-1] in "·∙.":
            return []
        x = "".join(ch for ch in x if unicodedata.category(ch) != "Cf")
        if not x or x[-1] in "™℠|":
            return []
        shown = fold(x + "|")
        last = shown[-2:-1] if shown.endswith("|") else ""
        if not last or last.isdigit():
            return []
        stop, raised = f"{x}.5", f"{x}·5"
        got = (
            passes(text_test(stop), f"<p>{escaped(raised)}</p>"),
            passes(text_test(raised), f"<p>{escaped(stop)}</p>"),
        )
        return [] if got == (False, False) else [f"{t.id}:{x[-20:]}:{got}"]

    bad = run_meta(dataset_ctx, "raised_dot_decimal", sample_pools.tests, _check)
    assert not bad, f"{len(bad)} real strings: {bad[:6]}"


@every_real_test("text strings")
def test_every_real_text_string_as_the_base_of_a_script_in_maths_or_markup_gives_the_same_verdicts(
    dataset_ctx, sample_pools
):
    """After each real text string, a script `2` written in maths (`$_{2}$`) or in markup (`<sub>2</sub>`)
    gets the same verdict from a subscript test, a superscript test and the negative test for each. [M83]
    Why it matters for a score: it is M83 on the dataset's own contexts."""

    def _check(t, _state) -> list[str]:
        p = t.params
        if not isinstance(p, schema.Present) or not isinstance(p.content, schema.Text):
            return []
        x = p.content.text
        if not x or re.search(r"[$\\<>&]", x) or not re.search(r"[A-Za-z]", x):
            return []
        before = x.strip()
        errs: list[str] = []
        for kind, tag in (("sub", "_"), ("sup", "^")):
            maths = f"<p>{escaped(before)}${tag}{{2}}$</p>"
            markup = f"<p>{escaped(before)}<{kind}>2</{kind}></p>"
            for q in (
                format_test(before, "2", "", marks=[kind]),
                format_test(before, "2", "", marks=[OTHER[kind]]),
                format_test(before, "2", "", absent=[kind]),
                format_test(before, "2", "", absent=[OTHER[kind]]),
            ):
                if passes(q, maths) != passes(q, markup):
                    errs.append(f"{t.id}:{before[-20:]}:{kind}:{q.marks}:{q.absent}")
        return errs

    bad = run_meta(dataset_ctx, "script_base_maths_vs_markup", sample_pools.tests, _check)
    assert not bad, f"{len(bad)} real strings: {bad[:6]}"


@every_real_test("latex tests")
def test_every_real_equation_passes_on_its_answer_in_each_equivalent_spelling_and_fails_in_a_different_one(
    dataset_ctx, sample_pools
):
    """Every real equation test passes on the page holding exactly its answer, and for each rewrite of M78
    and M79 that applies to its gold, the rewritten gold passes on that page and the page rewritten passes
    the gold when the rewrite keeps the symbols and neither when it changes them. [M78, M79]
    Why it matters for a score: runs M78 and M79 on real equations from the dataset."""
    golds = [(t.page_id, t.id, t.params.content.latex) for t in sample_pools.latex] + [
        ("fixed", f"fixed_{i}", g) for i, g in enumerate(FIXED_LATEX)
    ]

    def _check_item(item: tuple[str, str, str], _state) -> list[str]:
        _pid, tid, tex = item
        errs: list[str] = []
        if not tid.startswith("fixed_"):
            original = schema.Present(schema.Latex(tex))
            if not passes(original, f"<p>$${escaped(tex)}$$</p>"):
                errs.append(f"own:{tid}")
        if _skipped(tex):
            return errs
        original = schema.Present(schema.Latex(tex))
        for rewrites, expect in ((EQUIVALENT_REWRITES, True), (DISTINCT_REWRITES, False)):
            for name, rewrite in rewrites.items():
                alt = rewrite(tex)
                if alt is None:
                    continue
                both = (
                    passes(schema.Present(schema.Latex(alt)), f"<p>$${escaped(tex)}$$</p>"),
                    passes(original, f"<p>$${escaped(alt)}$$</p>"),
                )
                if both != (expect, expect):
                    errs.append(f"{name}:{tid}:{both}")
        return errs

    bad = run_meta(
        dataset_ctx,
        "latex_rewrites",
        golds,
        _check_item,
        item_id=lambda item: (item[0], item[1]),
    )
    assert not bad, f"{len(bad)} latex rewrite failures, e.g. {bad[:5]}"
