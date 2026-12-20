"""The Python reader against a reference reader, on generated pages.

The reference is a program (`diffharness.py`: JSON lines in, JSON lines out). The stub (`stub_reference.py`)
is an independent HTML visibility model: it is what the harness is checked with, and it holds the reader
to the same visibility rules on every census page. A disagreement is reported by class (the constructs the
page holds) with the shortest page of each class.
"""

from __future__ import annotations

import sys

from hypothesis import given, settings
from hypothesis import strategies as st

from . import diffharness as dh
from . import pagegen as g

STUB = f"{sys.executable} -m tests.reading.props.stub_reference"

SOURCES = st.lists(st.tuples(g.page(), g.STYLES).map(lambda p: g.render(*p)), min_size=5, max_size=30)


def report(found: dict[str, list[tuple[str, str]]]) -> str:
    return "; ".join(
        f"[{cls}] {len(rows)} pages, shortest {rows[0][0]!r}: {rows[0][1]}"
        for cls, rows in sorted(found.items())
    )


@settings(max_examples=25)
@given(SOURCES)
def test_the_python_reader_reads_the_lines_of_the_visibility_model(sources):
    """(D2: what the page shows) Hidden text is not read, an image is one mark, a line-breaking element
    opens a line: the Python reader and the independent model agree on every census page."""
    found = dh.disagreements(sources, STUB)
    assert not found, report(found)


def test_the_harness_names_a_disagreement_by_its_construct(monkeypatch):
    """A reference that drops table cells is a disagreement of class `table`, with the page that shows it."""
    monkeypatch.setenv("STUB_PLANT", "drop_td")
    sources = ["<p>a</p>", "<table><tr><td>x<td>y</table>", "<b>q</b>"]
    found = dh.disagreements(sources, STUB)
    assert list(found) == ["table"]
    assert found["table"][0][0] == sources[1]
