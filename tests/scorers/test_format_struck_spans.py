"""Format marks ignore struck text inside a span while `absent=('strike',)` catches partial strikes."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import format_marks as layout_format


@pytest.mark.parametrize(
    "page, marks, absent, expected",
    [
        ("the <b>to<del>wrong text that is long here</del>tal</b> due", ("bold",), (), True),
        ("the <b>to<del>wrong text that is long here</del>tal due</b>", ("bold",), (), False),
        ("the <s>t</s>otal due", (), ("strike",), False),
    ],
)
def test_format_mark_ignores_struck_text_inside_span_in_both_directions(page, marks, absent, expected):
    """Format marks are measured on the drawn cells of the span, not across a struck run inside it,
    while `absent=('strike',)` still catches a partially struck span."""
    p = layout_format.Format(
        before="the ",
        span="total",
        after=" due",
        max_diffs=0,
        marks=marks,
        absent=absent,
    )
    assert layout_format.format_mark(p, views.html(f"<p>{page}</p>"))[0] is expected
