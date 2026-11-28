"""Helpers of the Gate 1 tests (`test_gate1_<row>.py`): one verdict per test type, at one point.

These tests state what a fix to a queued formal-core row must make true. They were written from the old
scorer's guarantees (docs, probes) and the signed rulings, not from the fixes, so each one has a faithful case
(correct output passes) beside a nearby counterexample (a wrong output fails). They all run with every switch
on, whatever `OPB_SWITCHES` says.

Points: `text` is the chain at Text (spacing and marks kept); `words` is what `present` runs by default;
`cased` is `present` with `exact_case` (budget 0 only, a chain rule).
"""
from __future__ import annotations

import html as _html

from omni_parse_bench import chain, switches, views
from omni_parse_bench.scorers.unit_tests import runners as R

BUDGETS = (0, 1, 2, 3)


def para(text: str) -> str:
    """A one-paragraph page that writes `text` literally."""
    return f"<p>{_html.escape(text, quote=False)}</p>"


def at(gold: str, page: str, point: str, k: int = 0) -> bool:
    """Whether the gold is found in the HTML `page` at the chain's `point` ('text', 'cased', 'words')."""
    p = {"text": chain.TEXT, "cased": chain.CASED, "words": chain.WORDS}[point]
    k = 0 if point == "cased" else k  # exact_case claims run at k=0 (runners.Text)
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), p, k)


def present(gold: str, page: str, k: int = 0, *, exact: bool = False) -> bool:
    with switches.set_all(True):
        return R.present(R.Present(R.Text(gold, 0 if exact else k, exact_case=exact)), views.html(page))[0]


def absent(gold: str, page: str, k: int = 0) -> bool:
    """The verdict of an absent test: passes when the page does not print the reading."""
    with switches.set_all(True):
        return R.present(R.Present(R.Text(gold, k), absent=True), views.html(page))[0]


def order(before: str, after: str, page: str, k: int = 0) -> bool:
    with switches.set_all(True):
        return R.order(R.Order(before, after, k), views.html(page))[0]


def repeat(gold: str, n: int, page: str) -> bool:
    with switches.set_all(True):
        return R.repeat(R.Repeat(R.Text(gold, 0), n), views.html(page))[0]


def number(gold: str, page: str) -> bool:
    with switches.set_all(True):
        return R.present(R.Present(R.Number(gold)), views.html(page))[0]


def cell(gold: str, page_text: str, k: int = 0) -> bool:
    page = f"<table><tr><td>{_html.escape(page_text, quote=False)}</td></tr></table>"
    with switches.set_all(True):
        return R.table_cell(R.TableCell(gold, {}, k), views.html(page))[0]


def types(gold: str, text: str, k: int = 0) -> dict[str, bool]:
    """Present, order (gold before a marker paragraph) and table_cell on a page that writes `text`."""
    return {"present": present(gold, para(text), k),
            "order": order(gold, "zzzz", f"{para(text)}<p>zzzz</p>", k),
            "cell": cell(gold, text, k)}


def all_types(gold: str, text: str, k: int = 0) -> bool:
    return all(types(gold, text, k).values())


def no_type(gold: str, text: str, k: int = 0) -> bool:
    return not any(types(gold, text, k).values())
