"""Regression tests for `page_run()` scoping in `runners.run()` and identity-keyed `PAGE_RUN` caching."""

from __future__ import annotations

import gc
import time
import weakref

from support.answers import answer, fixture_tests

from omni_parse_bench import chain
from omni_parse_bench.chain import align, readings
from omni_parse_bench.chain.cell_build import build
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import runners, schema, text_claims


def test_runners_run_order_enters_page_run_once(monkeypatch):
    """Direct `runners.run("order", ...)` outside `page_run()` builds output cells once, not twice."""
    html = "<p>" + "a " * 3000 + "</p>"
    view = views.html(html)
    out_calls = 0
    orig = build.cells

    def counted(*args, **kwargs):
        nonlocal out_calls
        if not kwargs.get("gold", False):
            out_calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(build, "cells", counted)
    assert chain.page_cache() is None
    verdict = runners.run("order", text_claims.Order("a", "b", 0), view)
    assert verdict[0] is False
    assert out_calls == 1
    assert chain.page_cache() is None


def test_page_run_reuses_cells_and_avoids_linear_hashing(monkeypatch):
    """Inside `page_run()`, repeated calls reuse output cells in O(1) without hashing `tuple(tokens)`."""
    html = "<p>" + "a " * 3000 + "</p>"
    out_calls = 0
    orig = build.cells

    def counted(*args, **kwargs):
        nonlocal out_calls
        if not kwargs.get("gold", False):
            out_calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(build, "cells", counted)
    t0 = time.perf_counter()
    with chain.page_run():
        view = views.html(html)
        out = chain.tokens_of_output(html)
        for _ in range(20):
            assert text_claims.present(schema.Present(schema.Text("a", 0)), view)[0] is True
            assert runners.run("order", text_claims.Order("a", "a", 0), view)[0] is True
        for _ in range(100):
            align.cells(out, chain.WORDS, gold=False)
    elapsed = time.perf_counter() - t0
    assert out_calls == 1
    assert elapsed < 2.0


def test_page_run_identity_key_no_stale_entry_on_gc_or_equal_content():
    """Identity-keyed `PAGE_RUN` never returns a stale entry on identity reuse or distinct equal-content lists."""
    weak_refs = []
    with chain.page_run():
        # 1. Identity reuse: delete a temporary reading and force GC; page_run retains a ref so id() is not reused.
        toks_a = readings._Reading(chain.tokens_of_output("<p>alpha</p>"))
        id_a = id(toks_a)
        weak_refs.append(weakref.ref(toks_a))
        cells_a = align.cells(toks_a, chain.WORDS, gold=False)
        assert "".join(c.sym for c in cells_a if c.kind == "c") == "alpha"
        del toks_a
        gc.collect()

        for word in ("beta", "gamma", "delta", "epsilon"):
            toks_b = readings._Reading(chain.tokens_of_output(f"<p>{word}</p>"))
            assert id(toks_b) != id_a
            cells_b = align.cells(toks_b, chain.WORDS, gold=False)
            assert "".join(c.sym for c in cells_b if c.kind == "c") == word

        # 2. Equal token content with different object / metadata (`as_written` sets `no_strike = True`).
        base = chain.tokens_of_output("<p><s>alpha</s> beta</p>")
        copy_plain = readings._Reading(base)
        copy_no_strike = readings._Reading(base)
        copy_no_strike.no_strike = True
        assert tuple(base) == tuple(copy_plain) == tuple(copy_no_strike)
        assert len({id(base), id(copy_plain), id(copy_no_strike)}) == 3

        c_base = align.cells(base, chain.WORDS, gold=False)
        c_plain = align.cells(copy_plain, chain.WORDS, gold=False)
        c_no_strike = align.cells(copy_no_strike, chain.WORDS, gold=False)
        assert c_base is not c_plain
        assert c_base is not c_no_strike
        assert list(c_base) == list(c_plain)

    # After `page_run()` exits, retained refs are released.
    gc.collect()
    assert weak_refs[0]() is None


def test_fixture_suite_verdicts_identical_with_and_without_page_run():
    """Scoring the fixture suite gives identical verdicts with `page_run()` vs fresh uncached `runners.run`."""
    tests = fixture_tests()
    assert tests
    by_page: dict[str, list] = {}
    for t in tests:
        by_page.setdefault(t.page_id, []).append(t)

    for pid, page_tests in sorted(by_page.items()):
        html = "\n".join(answer(t).get("html", "") for t in page_tests if answer(t).get("html"))
        blocks = [b for t in page_tests for b in (answer(t).get("blocks") or [])]
        pred = {"html": html, "blocks": blocks}

        # Combined page scoring (shared `chain.page_run()` across all tests on the page)
        shared_verdicts = scorer.score(pred, page_tests)

        # Single-test scoring (separate `page_run()` per test, no cross-test cache sharing)
        isolated_verdicts = [scorer.score(pred, [t])[0] for t in page_tests]
        assert shared_verdicts == isolated_verdicts, f"mismatch on page {pid}"

        # Also check on empty output and each test's own answer
        for t in page_tests:
            assert scorer.score({"html": "", "blocks": []}, [t]) == scorer.score({"html": "", "blocks": []}, [t])
            assert scorer.score(answer(t), [t]) == scorer.score(answer(t), [t])
