"""Dataset-mode @every_real_test checks from test_bracket_surd_heading.py."""

from __future__ import annotations

import re

from metamorphic.common import every_real_test
from metamorphic.test_cross_type_invariances import present
from metamorphic.test_math_and_equations import eq

from omni_parse_bench.scorers.unit_tests import schema

from ._helpers import run_meta


@every_real_test(
    {"M432": "exact text", "M433": "exact text"},
    note="every real text test whose string has a number list `N, N` that passes its own string also "
    "passes it with a bracket closed after it, and fails with a number changed",
)
def test_every_real_text_with_a_number_list_ignores_a_bracket_closed_after_it(dataset_ctx, sample_pools):
    """Every real present text test whose string holds a list `N, N` and no bracket, that passes its
    own string, passes the page that writes the string inside a closed bracket opened before it, and
    the page with the list's last number changed fails. [M432, M433]
    Why it matters for a score: as above, over the dataset's own strings."""
    pattern = re.compile(r"\d+, \d+$")

    def _check(t, _state) -> list[str]:
        text = t.params.content.text
        if (
            not isinstance(t.params, schema.Present)
            or "(" in text
            or ")" in text
            or "\n" in text
            or not pattern.search(text)
            or not present(text, text)
        ):
            return []
        errs: list[str] = []
        if not present(text, f"({text})"):
            errs.append(t.id + " (closed)")
        if present(text, f"({text[:-1]}{(int(text[-1]) + 1) % 10})"):
            errs.append(t.id + " (changed)")
        return errs

    bad = run_meta(dataset_ctx, "bracket_number_list", sample_pools.exact, _check)
    assert not bad, f"{len(bad)} real text tests read a closed bracket wrongly: {bad[:6]}"


@every_real_test(
    {"M434": "latex tests", "M435": "latex tests"},
    note="every real equation test that writes `\\surd` passes its own latex with a thin space after "
    "its last symbol",
)
def test_every_real_surd_equation_ignores_a_spacing_after_it(dataset_ctx, sample_pools):
    """Every real equation test whose latex writes `\\surd`, that passes its own latex, also passes
    it with `\\,` appended, and fails it with the root's following symbol changed. [M434, M435]
    Why it matters for a score: as above, over the dataset's own strings."""

    def _check(t, _state) -> list[str]:
        c = t.params.content
        if not isinstance(c, schema.Latex) or "\\surd" not in c.latex or not eq(c.latex, c.latex):
            return []
        errs: list[str] = []
        if not eq(c.latex, c.latex + " \\,"):
            errs.append(t.id + " (spacing)")
        if eq(c.latex, c.latex.replace("\\surd", "\\partial", 1)):
            errs.append(t.id + " (changed)")
        return errs

    bad = run_meta(dataset_ctx, "surd_spacing", sample_pools.latex, _check)
    assert not bad, f"{len(bad)} real surd equations read spacing wrongly: {bad[:6]}"
