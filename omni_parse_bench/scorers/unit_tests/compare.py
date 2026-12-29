"""One page's tests run against its outputs: a verdict per test (`score`). Each output is read once into its
view (`views`), and each test runs on its output's view (`runners`). A test fails when it fails, or when its
output is missing or malformed. A test that raises on a well-formed output is a bug of the scorer's: it fails
with the reason `scorer error: ...` and is logged at ERROR with its id, so one bad test never ends a grade
run (pass `raise_errors=True`, as the test suite does, to raise it instead).
"""

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, NamedTuple

from omni_parse_bench import chain, work
from omni_parse_bench.chain import equiv
from omni_parse_bench import page
from omni_parse_bench.reading import views
from omni_parse_bench.tables import reads as tablereads

from . import degenerate, runners
from . import tests as _tests

log = logging.getLogger("omni_parse_bench.scorer")
SCORER_ERROR = "scorer error: "  # the start of the reason of a test that raised
BOUNDED = "bounded"  # explicit outcome marker when a work bound is exceeded
Result = Literal["pass", "fail", "unsupported"]  # unsupported: only `UnitTests(outputs=...)` gives it
_RAISE_ERRORS: ContextVar[bool] = ContextVar("opb_raise_scorer_errors", default=False)


@contextmanager
def raising_errors(enabled: bool = True):
    """Enable or disable re-raising unexpected scorer errors in this context."""
    token = _RAISE_ERRORS.set(enabled)
    try:
        yield
    finally:
        _RAISE_ERRORS.reset(token)


@contextmanager
def _explain_scope(enabled: bool):
    prev = os.environ.get("OPB_EXPLAIN")
    if enabled:
        os.environ["OPB_EXPLAIN"] = "1"
    else:
        os.environ.pop("OPB_EXPLAIN", None)
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("OPB_EXPLAIN", None)
        else:
            os.environ["OPB_EXPLAIN"] = prev


VIEWS: dict[str, Callable[[Any], Any]] = {
    "html": page.read,
    "blocks": views.blocks,
}


class Verdict(NamedTuple):
    id: str
    result: Result
    why: str


def score(
    pred: Mapping[str, Any],
    gold: Sequence[_tests.Test],
    *,
    explain: bool | None = None,
    enforce_work: bool | None = None,
    raise_errors: bool | None = None,
) -> list[Verdict]:
    """One verdict per test of `gold`, the page's tests. `pred` maps an output type to its value, or to None
    when it errored. A test whose output is missing fails."""
    work_ctx = nullcontext() if enforce_work is None else work.enforcing(enforce_work)
    explain_ctx = nullcontext() if explain is None else _explain_scope(explain)
    should_raise = _RAISE_ERRORS.get() if raise_errors is None else raise_errors
    with chain.page_run(), tablereads.page_run(), work_ctx, explain_ctx:
        work.BREACHES.clear()
        return _score_page(pred, gold, enforce_work=enforce_work, raise_errors=should_raise)


def _score_page(
    pred: Mapping[str, Any],
    gold: Sequence[_tests.Test],
    *,
    enforce_work: bool | None = None,
    raise_errors: bool = False,
) -> list[Verdict]:
    # On a blank page (`page_near_empty` or `"blank": true`), a missing `blocks` output is read as no
    # blocks when another output exists (docs/scoring/README.md, "Empty output").
    blank = any(g.blank or g.test_type == "page_near_empty" for g in gold)
    if blank and pred.get("blocks") is None and any(v is not None for v in pred.values()):
        pred = {**pred, "blocks": []}
    built: dict[str, Any] = {}  # output type -> its view, or the Verdict its tests all get
    read_bounds: dict[str, list[str]] = {}  # output type -> the work bounds its reading went over
    out = []
    for t in gold:
        if pred.get(t.output_type) is None:
            out.append(Verdict(t.id, "fail", f"no {t.output_type} output"))
            continue
        if t.output_type not in built:
            read_from = len(work.BREACHES)
            built[t.output_type] = _view(t.output_type, pred[t.output_type])
            read_bounds[t.output_type] = work.BREACHES[read_from:]
        if isinstance(v := built[t.output_type], Verdict):
            out.append(v._replace(id=t.id))
            continue
        try:
            ran_from = len(work.BREACHES)
            with equiv.using(t.equiv, t.distinct):  # the test's own equiv & distinct, for this test only
                passed, why = runners.run(t.test_type, t.params, v)
            # a breach of a work bound leaves the verdict as computed; the result says so
            over = read_bounds.get(t.output_type, []) + work.BREACHES[ran_from:]
            if over:
                why = f"{why}; {BOUNDED}: {over[0]}" if why else f"{BOUNDED}: {over[0]}"
        except work.WorkBoundExceeded as e:
            if work.is_enforcing() and raise_errors:
                raise
            out.append(Verdict(t.id, "fail", f"{BOUNDED}: {e}"))
            continue
        except Exception as e:
            e.add_note(f"while running test {t.id} ({t.test_type}) of page {t.page_id}")
            if raise_errors:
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
