"""1117 17:11: a blank at a math group (`\\underline{Global Agricultural}`) is an ORDINARY blank: the text view drops it, the page's
words stay two, so the gold `Global Agricultural` meets the span at k0 at every point (real row realdoc_pdfs_b7d38de8_p1_panelq_2).
The oracle passes every row here at k0. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("a (SCAC) Global Agricultural", "a (SCAC) $ \\underline{Global Agricultural} $"),
        ("a Global Agricultural b", "a $ \\underline{Global Agricultural} $ b"),
        ("a GlobalAgricultural b", "a $ \\underline{Global Agricultural} $ b"),
        ("a Global Agricultural b", "a $ \\mathrm{Global Agricultural} $ b"),
        ("Global Agricultural b", "a $ \\underline{Global Agricultural} $ b"),
    ],
)
def test_a_group_blank_is_free(gold, out, point):
    assert at(gold, out, point)
