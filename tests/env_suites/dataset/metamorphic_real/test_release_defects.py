"""Dataset-mode @every_real_test checks from test_release_defects.py."""

from __future__ import annotations

from html import escape

from metamorphic.common import every_real_test

from omni_parse_bench.scorers.unit_tests import degenerate

from ._helpers import run_meta


@every_real_test(
    {"M479": "no_invented_text tests"},
    note="the page's complete text, one paragraph per line, is under every work bound",
)
def test_no_faithful_page_reaches_a_work_bound(dataset_ctx, sample_pools):
    """A page that writes a gold page's complete text as printed (one paragraph per line) is under every work
    bound of the guard, so a bound never decides a verdict on a faithful output. [M479]
    Why it matters for a score: a faithful output must never fail every test for its size."""
    pool = [
        t
        for t in sample_pools.tests
        if t.test_type in ("no_excess_repeats", "no_invented_text") and isinstance(t.params.content, str)
    ]
    assert pool, "no gold page with its complete text in this dataset"

    def _check(t, _state) -> list[str]:
        html = "".join(f"<p>{escape(x)}</p>" for x in t.params.content.split("\n"))
        why = degenerate.check(html)
        return [f"{t.id}:{why}"] if why is not None else []

    over = run_meta(dataset_ctx, "faithful_page_work_bound", pool, _check)
    assert not over, f"{len(over)} faithful pages reach a work bound, e.g. {over[:3]}"
