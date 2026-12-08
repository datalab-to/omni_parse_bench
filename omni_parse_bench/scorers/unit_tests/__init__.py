"""The unit-test scorer: yes/no tests on single pages. Its public functions are imported here.

    tests.py          what a test is, and how a page's gold file of tests is read and checked
    runners.py        the dispatch: `TYPES` (test type -> parameters and runner), `VALID`, and `run`
    text_claims.py    present, absent and order: content found in the output
    blank_fields.py   present with blank_after: a form label followed by nothing
    verbatim.py       the region between two anchors holds exactly the content (with `regions.py`)
    numbers.py        what a number claim may be (`number`, `Digits`)
    repeat.py         a text or a number appears exactly so many times
    table_cells.py    a table cell under its neighbors, headings, section and row groups
    no_excess.py      no run of words repeated more often than the gold has it
    no_invented.py    no run of letters the page's text does not hold
    layout_format.py  layout kind and absence, and format marks
    empty_page.py     page_near_empty, and what the text view counts as nothing
    quantifiers.py    which windows count as copies
    schema.py         the gold schema of each test type
    compare.py        one page: every test run against its outputs, a verdict each (`score`)
    unit_tests.py     a dataset: each page's tests read and checked, the verdicts summarized, and `UnitTests`,
                      the scorer as omni-bench-core grades a run
"""
from . import compare, runners, tests
from .compare import Verdict, score
from .tests import Test
from .unit_tests import UnitTests, check, gold, lines, summarize

__all__ = ["Test", "UnitTests", "Verdict", "check", "compare", "gold", "lines", "runners",
           "score", "summarize", "tests"]
