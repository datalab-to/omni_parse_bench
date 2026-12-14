"""One page's tests run against its outputs: a verdict per test (`score`). Each output is read once into its
view (`views`), and each test runs on its output's view (`runners`). A test fails when it fails, or when its
output is missing or malformed. A test that raises on a well-formed output is a bug of the scorer's: it fails
with the reason `scorer error: ...` and is logged at ERROR with its id, so one bad test never ends a grade
run (set `OPB_RAISE_SCORER_ERRORS=1`, as the test suite does, to raise it instead).
"""

import logging
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, NamedTuple

from omni_parse_bench import chain
from omni_parse_bench.chain import equiv
from omni_parse_bench.reading import views
from omni_parse_bench.tables import reads as tablereads

from . import degenerate, runners
from . import tests as _tests

log = logging.getLogger("omni_parse_bench.scorer")
SCORER_ERROR = "scorer error: "  # the start of the reason of a test that raised
Result = Literal["pass", "fail"]


VIEWS: dict[str, Callable[[Any], Any]] = {
    "html": views.html,
    "blocks": views.blocks,
}


class Verdict(NamedTuple):
    id: str
    result: Result
    why: str


def score(pred: Mapping[str, Any], gold: Sequence[_tests.Test]) -> list[Verdict]:
    """One verdict per test of `gold`, the page's tests. `pred` maps an output type to its value, or to None
    when it errored. A test whose output is missing fails."""
    with chain.page_run(), tablereads.page_run():
        return _score_page(pred, gold)


def _score_page(pred: Mapping[str, Any], gold: Sequence[_tests.Test]) -> list[Verdict]:
    # A page is blank when its gold holds a `page_near_empty` test or declares `"blank": true`. On one
    # a missing blocks output is read as no blocks, when the page has another output (a failed page, with
    # none, fails every test); see docs/scoring/README.md, "Empty output"
    blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)
    if blank and pred.get("blocks") is None and any(v is not None for v in pred.values()):
        pred = {**pred, "blocks": []}
    built: dict[str, Any] = {}  # output type -> its view, or the Verdict its tests all get
    out = []
    for t in gold:
        if pred.get(t.output_type) is None:
            out.append(Verdict(t.id, "fail", f"no {t.output_type} output"))
            continue
        if t.output_type not in built:
            built[t.output_type] = _view(t.output_type, pred[t.output_type])
        if isinstance(v := built[t.output_type], Verdict):
            out.append(v._replace(id=t.id))
            continue
        try:
            with equiv.using(t.equiv):  # the test's own letters, for this test only
                passed, why = runners.run(t.test_type, t.params, v, blank)
        except Exception as e:
            e.add_note(f"while running test {t.id} ({t.test_type}) of page {t.page_id}")
            if os.environ.get("OPB_RAISE_SCORER_ERRORS"):
                raise
            log.error("scorer error on test %s (%s) of page %s: %r", t.id, t.test_type, t.page_id, e)
            out.append(Verdict(t.id, "fail", f"{SCORER_ERROR}{type(e).__name__}: {e}"))
            continue
        out.append(Verdict(t.id, "pass" if passed else "fail", why))
    return out


def _view(output_type: str, value: Any) -> Any:
    """The output's view; or, when it is of the wrong shape (the provider's fault), the `fail` each of its
    tests gets. Building it raising otherwise is a bug of ours, raised."""
    if (over := degenerate.check(value)) is not None:
        return Verdict("", "fail", f"degenerate output: {over}")
    try:
        return VIEWS[output_type](value)
    except views.MalformedOutput as e:
        return Verdict("", "fail", f"malformed {output_type} output: {e}")
