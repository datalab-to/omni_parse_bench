"""LaTeX claim matching on a page's token stream (`docs/scoring/present-latex.md`)."""

from typing import Any

from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests.schema import Mark


def match_math(latex: str, page: Any) -> Mark:
    """Match a LaTeX claim as a display span (`docs/scoring/present-latex.md`,
    `docs/scoring/laws.md#a-source-blank-inside-a-maths-span-draws-nothing`)."""
    reading = ops.reading_of(page)
    gold = ops.prepare_math_claim(latex)
    if gold is None:
        return False, "the test's LaTeX doesn't render"
    out = reading.tokens()
    ok = any(ops.whole_expression(out, w, gold) for w in ops.match(gold, out, "cased", 0))
    if not ok and (plain := ops.as_written(out)) is not None:
        # Struck maths is optional both ways: read the page with struck text kept too.
        ok = any(ops.whole_expression(plain, w, gold) for w in ops.match(gold, plain, "cased", 0))
    return ok, "" if ok else "equation not found"
