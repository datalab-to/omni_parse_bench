"""The near-empty-page test family (law "A blank page yields at most max_chars content cells")."""

from typing import NamedTuple

from omni_parse_bench import page
from omni_parse_bench.scorers.unit_tests import ops, schema
from omni_parse_bench.scorers.unit_tests.schema import Mark, mark


class PageNearEmpty(NamedTuple):
    max_chars: int = schema.DEFAULTS["page_near_empty"]["max_cells"]


def page_near_empty(t: PageNearEmpty, v: page.Reading) -> Mark:
    """A blank page yields at most `max_chars` content cells outside figure regions: a letter or a digit
    (a base with its combining marks is one cell), struck text, footnote marks and the text of maths
    included; white space, symbols, hidden and alt text, and list enumerators are not."""
    n = len(ops.cell_keys([tok for tok in v.tokens() if not ops.in_figure(tok)]))
    return mark(n <= t.max_chars, f"{n} content cells (limit {t.max_chars})")
