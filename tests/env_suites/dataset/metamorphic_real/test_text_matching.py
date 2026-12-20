"""Dataset-mode @every_real_test checks from test_text_matching.py."""

from __future__ import annotations

import re

import pytest
from metamorphic.common import answer_page, escaped, every_real_test, passes, text_strings
from metamorphic.test_text_matching import (
    GLUED_GLYPH,
    VULGAR,
    ascii_fractions,
    digit_edged,
    glued_pages,
    letters_changed,
    number_changes,
    spaced_digits,
)

from omni_parse_bench.chain import fold_text as fold
from omni_parse_bench.reading.reader import BULLET
from omni_parse_bench.scorers.unit_tests import ops, schema

from ._helpers import run_meta


@every_real_test("order")
def test_every_real_order_test_fails_on_its_items_swapped(dataset_ctx, sample_pools):
    """Every real order test fails on a page holding its `after` text before its `before` text. [M4]
    Why it matters for a score: as for M4, over the sampled real tests."""

    def _check(t, _state) -> list[str]:
        swapped = f"<p>{escaped(t.params.after)}</p><p>{escaped(t.params.before)}</p>"
        return [t.id] if passes(t.params, swapped) else []

    bad = run_meta(dataset_ctx, "order_swapped", sample_pools.order, _check)
    assert not bad, f"{len(bad)}/{len(sample_pools.order)} real order tests pass swapped, e.g. {bad[:5]}"


@every_real_test("order")
def test_every_real_order_item_is_present_in_either_order(dataset_ctx, sample_pools):
    """Both items of every real order test pass a present test on their page, in either order. [M4]
    Why it matters for a score: as for M4, over the sampled real tests."""

    def _check(t, _state) -> list[str]:
        p = t.params
        errs: list[str] = []
        for page in (
            f"<p>{escaped(p.before)}</p><p>{escaped(p.after)}</p>",
            f"<p>{escaped(p.after)}</p><p>{escaped(p.before)}</p>",
        ):
            for x in (p.before, p.after):
                if not passes(schema.Present(schema.Text(x, p.max_diffs)), page):
                    errs.append(f"{t.id}:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "order_items_present", sample_pools.order, _check)
    assert not bad, f"{len(bad)} item/page pairs fail present, e.g. {bad[:5]}"


@every_real_test({"M13a": "digit-edged text", "M13b": "digit-edged repeat", "M13c": "digit-edged order"})
@pytest.mark.parametrize("kind", ["present", "repeat", "order"])
def test_every_real_digit_edged_test_fails_with_a_digit_glued(dataset_ctx, sample_pools, kind: str):
    """Every real text, repeat or order test whose ASCII string starts or ends with a digit fails, at its own
    max_diffs, with any ASCII digit glued to that end. [M13a, M13b, M13c]
    Why it matters for a score: as for M13a to M13c, over the sampled real tests."""
    pools = {
        "present": digit_edged(sample_pools.text),
        "order": digit_edged(sample_pools.order),
        "repeat": digit_edged(sample_pools.repeat),
    }
    tests = pools[kind]

    def _check(t, _state) -> list[str]:
        return [
            f"{t.id}:{page[:60]}"
            for d in "0123456789"
            for page in glued_pages(t.params, d)
            if passes(t.params, page)
        ]

    bad = run_meta(dataset_ctx, f"digit_edged_{kind}", tests, _check)
    assert not bad, f"{kind}: {len(bad)} glued digits still pass over {len(tests)} tests, e.g. {bad[:6]}"


@every_real_test({"M88": "fuzzy numbered text", "M89": "numbered text"})
def test_every_real_text_test_with_a_number_keeps_it_exact(dataset_ctx, sample_pools):
    """Every real text test with edits to spend whose text holds a number passes with up to its budget of
    letters substituted, and every real text test whose text holds a number fails with any one of its ASCII
    numbers changed. [M88, M89]
    Why it matters for a score: as for M88 and M89, over the sampled real tests."""
    numbered = [
        t
        for t in sample_pools.text
        if any(c.isdigit() for c in fold(t.params.content.text)) and isinstance(t.params, schema.Present)
    ]
    fuzzy_numbered = [t for t in numbered if t.params.content.max_diffs > 0]

    def _check_fuzzy(t, _state) -> list[str]:
        x = letters_changed(t.params.content.text, t.params.content.max_diffs)
        if x is None:
            return []
        return [] if passes(t.params, f"<p>{escaped(x)}</p>") else [f"{t.id}:{x[:60]}"]

    def _check_exact_num(t, _state) -> list[str]:
        # a leading list enumerator (`2. `) is free on the page and exact on its numeral (D12): dropping its
        # number is no changed number, so the changes are made to the text after it
        text = t.params.content.text
        toks = ops.tokens_of_gold(text)
        head = toks[0].text if toks and toks[0].cls == BULLET else ""
        return [
            f"{t.id}:{x[:60]}"
            for x in (head + y for y in number_changes(text[len(head) :], t.params.content.max_diffs))
            if passes(t.params, f"<p>{escaped(x)}</p>")
        ]

    lost = run_meta(dataset_ctx, "fuzzy_numbered_letters", fuzzy_numbered, _check_fuzzy)
    assert not lost, f"{len(lost)} letter edits within budget fail, e.g. {lost[:6]}"
    kept = run_meta(dataset_ctx, "numbered_digit_changed", numbered, _check_exact_num)
    assert not kept, f"{len(kept)} changed numbers still pass, e.g. {kept[:6]}"


@every_real_test("fraction text")
def test_every_real_test_with_a_vulgar_fraction_passes_it_written_in_ascii(dataset_ctx, sample_pools):
    """Every real text, order, repeat and table_cell test whose strings hold a vulgar fraction passes on its
    answer with each fraction written in spaced ASCII. [M90]
    Why it matters for a score: as for M90, on the fractions the tests really hold."""
    tests = [
        t
        for t in (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)
        if any(VULGAR.search(x) for x in text_strings(t.params))
    ]

    def _check(t, _state) -> list[str]:
        pg = answer_page(t.params)
        if (
            GLUED_GLYPH.search(pg)
            or re.search("\\d-" + VULGAR.pattern, pg)
            or re.search(VULGAR.pattern + "-\\d", pg)
        ):
            return []
        return [] if passes(t.params, ascii_fractions(pg)) else [t.id]

    bad = run_meta(dataset_ctx, "vulgar_fraction_ascii", tests, _check)
    assert not bad, bad


@every_real_test(
    "text tests",
    note="each test that passes on its answer page, with every digit run of that page written one digit "
    "per box",
)
def test_every_real_test_passing_on_its_answer_still_passes_with_its_digits_spaced(dataset_ctx, sample_pools):
    """Every real text, order, repeat or table_cell test that passes on the page that writes its answer still
    passes when that page writes each run of three or more digits one digit per box. [M270]
    Why it matters for a score: a model that prints a number in comb boxes must not lose a test."""
    pool = (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)

    def _check(t, _state) -> list[str]:
        pg = answer_page(t.params)
        if passes(t.params, pg) and (spaced := spaced_digits(pg)) != pg and not passes(t.params, spaced):
            return [t.id]
        return []

    bad = run_meta(dataset_ctx, "spaced_digits", pool, _check)
    assert not bad, f"{len(bad)} real tests fail with their digits spaced, e.g. {bad[:6]}"
