"""A read costs work that grows with the page, in every family of pages the census can grow.

Laws: Edit cost (D3: "work per call is bounded as a resource limit rather than a verdict rule"), Same input,
same verdict (D1). A family is a page written for a size `n` out of one construct; reading it at four times
the size costs at most eight times the work (a per-position copy costs sixteen). The counts of the work
bound (`work.check_read`) are enforced in every test of this folder; these compare CPU time, so they run
serially (`-m cpu_relative`).
"""

from __future__ import annotations

import time

import pytest

from omni_parse_bench.reading import reader

FAMILIES = {
    "one long word": lambda n: "<p>" + "a" * n + "</p>",
    "many words": lambda n: "<p>" + "ab " * n + "</p>",
    "many quantities": lambda n: "<p>" + "-1.5e3 kg " * (n // 3) + "</p>",
    "long digit run": lambda n: "<p>" + "1234567890" * (n // 10) + "</p>",
    "many dollar signs": lambda n: "<p>" + "$ " * n + "</p>",
    "many maths spans": lambda n: "<p>" + "$x^2$ " * (n // 3) + "</p>",
    "one long maths span": lambda n: "<p>$" + "x+" * (n // 2) + "$</p>",
    "many carets": lambda n: "<p>" + "x^2 " * n + "</p>",
    "many entities": lambda n: "<p>" + "&amp;&#65;&lt;" * n + "</p>",
    "many comments": lambda n: "<p>" + "a<!--c-->" * n + "</p>",
    "many marks": lambda n: "<p>" + "<b>a</b><i>b</i>" * n + "</p>",
    "nested marks": lambda n: "<b>" * (n // 4) + "a" + "</b>" * (n // 4),
    "nested divs": lambda n: "<div>" * (n // 4) + "a" + "</div>" * (n // 4),
    "many raised runs": lambda n: "<p>" + "x<sup>2</sup> " * n + "</p>",
    "many paragraphs": lambda n: "<p>a</p>" * n,
    "many line breaks": lambda n: "<p>" + "a<br>" * n + "</p>",
    "many list items": lambda n: "<ol>" + "<li>a</li>" * n + "</ol>",
    "many table cells": lambda n: "<table><tr>" + "<td>a</td>" * n + "</tr></table>",
    "many table rows": lambda n: "<table>" + "<tr><td>a</td></tr>" * n + "</table>",
    "large spans": lambda n: (
        "<table><tr>" + "<td colspan=1000 rowspan=1000>a</td>" * (n // 20) + "</tr></table>"
    ),
    "many stray angle brackets": lambda n: "<p>" + "a <b " * n + "</p>",
    "many wrap hyphens": lambda n: "<p>" + "ab-<br>cd " * n + "</p>",
    "many combining marks": lambda n: "<p>a" + "\u0301" * n + "</p>",
    "many strike overlays": lambda n: "<p>" + "a\u0336" * n + "</p>",
    "many spaced letters": lambda n: "<p>" + "a " * n + "</p>",
}
SMALL, LARGE = 2000, 8000


def cpu(source: str) -> float:
    best = float("inf")
    for _ in range(3):
        start = time.process_time()
        reader.read(source)
        best = min(best, time.process_time() - start)
    return best


@pytest.mark.cpu_relative
@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_four_times_the_page_costs_at_most_eight_times_the_work(family):
    """(D3, D1) Reading the family at 8 000 costs at most eight times reading it at 2 000 (plus a floor for
    the first call's setup)."""
    make = FAMILIES[family]
    small, large = cpu(make(SMALL)), cpu(make(LARGE))
    assert large <= 8 * small + 0.05, f"{family}: {small:.3f}s at {SMALL}, {large:.3f}s at {LARGE}"
