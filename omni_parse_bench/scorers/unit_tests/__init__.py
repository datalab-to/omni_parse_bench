"""The unit-test scorer: yes/no tests on single pages. Its public functions are imported here.

tests.py          what a test is, and how a page's gold file of tests is read and checked
runners.py        the dispatch: `TYPES` (test type -> parameters and runner), `VALID`, and `run`
text_claims.py    present, absent and order: content found in the output
math_claims.py    LaTeX and math-expression boundary matching (`match_math`)
blank_fields.py   present with blank_after: a form label followed by nothing
repeat.py         a text or a number appears exactly so many times
table_cells.py    a table cell under its neighbors, headings, section and row groups
table_shape.py    table structure checks (`max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `table_shape`)
no_excess.py      no run of words repeated more often than the gold has it
no_invented.py    no run of letters the page's text does not hold
degenerate.py     size and nesting floors for degenerate HTML before parsing
layout.py         layout kind and absence
format_marks.py   format marks
list_markers.py   numbered list markers (`list_markers`)
headings.py       heading hierarchy and level-order matching (`heading_levels`)
figure.py         figure text and image alt text (`figure_text`, `alt_text`)
empty_page.py     page_near_empty, and what the text view counts as nothing
ops.py            match, count, seq, non_overlapping selection, and the chain bridge
schema.py         the gold schema of each test type
lint.py           the gold lint rules and release gate
gold_cache.py     disk cache for validated gold loading (`unit_tests.check`)
compare.py        one page: every test run against its outputs, a verdict each (`score`)
unit_tests.py     a dataset: each page's tests read and checked, the verdicts summarized, and `UnitTests`,
                  the scorer as omni-bench-core grades a run
"""

from . import compare, lint, runners, tests
from .compare import Verdict, score
from .tests import Test
from .unit_tests import UnitTests, check, gold, lines, summarize

__all__ = [
    "Test",
    "UnitTests",
    "Verdict",
    "check",
    "compare",
    "gold",
    "lines",
    "lint",
    "runners",
    "score",
    "summarize",
    "tests",
]
