"""A bracketed number list in code is a value of the code, in prose a citation (docs/scoring/repeat.md)."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims


def copies(page: str, number: str = "832") -> int:
    v = views.html(page)
    return next(k for k in range(9) if repeat.repeat(repeat.Repeat(text_claims.Number(number), k), v)[0])


@pytest.mark.parametrize(
    "page, want",
    [
        ("<pre>torch.Size([1, 832, 3, 3])</pre>", 1),
        ("<code>torch.Size([1, 832, 3, 3])</code>", 1),
        ("<p>shape <code>[1, 832]</code> here</p>", 1),
        ("<pre><code>x = [1, 832, 3, 3]</code></pre>", 1),
        ("<pre>[1, 832, 3, 3]\n[2, 832]</pre>", 2),
        ("<p>torch.Size([1, 832, 3, 3])</p>", 0),
        ("<p>citation [1, 832, 3] here</p>", 0),
        ("<p><code>[1, 832]</code> and a citation [2, 832]</p>", 1),
        ("<p>a citation [2, 832] and <code>[1, 832]</code></p>", 1),
    ],
)
def test_brackets_count_in_code_and_not_in_prose(page, want):
    assert copies(page) == want


def test_the_repeat_test_of_a_tensor_shape_passes_with_five_copies():
    page = "<p>832 and 832 and 832 and 832</p><pre>torch.Size([1, 832, 3, 3])</pre>"
    assert repeat.repeat(repeat.Repeat(text_claims.Number("832"), 5), views.html(page))[0]
    prose = "<p>832 and 832 and 832 and 832</p><p>torch.Size([1, 832, 3, 3])</p>"
    assert not repeat.repeat(repeat.Repeat(text_claims.Number("832"), 5), views.html(prose))[0]
