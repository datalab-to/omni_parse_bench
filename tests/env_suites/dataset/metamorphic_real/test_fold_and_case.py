"""Dataset-mode @every_real_test checks from test_fold_and_case.py."""

from __future__ import annotations

import collections
import re

from metamorphic.common import (
    answer_page,
    comb_case_is_open,
    escaped,
    every_real_test,
    greek_lookalike_case_is_open,
    iso_suffix_case_is_open,
    passes,
    text_strings,
    unit_case_is_exact,
)
from metamorphic.test_fold_and_case import (
    CASE_FLIP_NOTE,
    CASE_NOTE,
    ENCLOSED_LETTER,
    FOLD_TWICE_SHAPE,
    SKIPPED_NOTE,
    STRING_END_HYPHEN,
    _makes_caps_unit,
    case_changes_letters,
    deletions,
    exact,
    flipped,
    has_cased_letter,
    outside_math,
    why_a_deletion_cannot_count,
    with_strings_changed,
)

from omni_parse_bench.chain import fold_text as fold

from ._helpers import run_meta


@every_real_test("text strings", note="all except the strings of the documented shapes of M1a, M1b, M1c, M1e")
def test_every_real_text_string_folds_to_the_same_text_twice(dataset_ctx, sample_pools):
    """Every real text string folds to the same text twice as once, except those of the shapes M1a, M1b, M1c
    and M1e give. [M1a, M1b, M1c, M1d, M1e]
    Why it matters for a score: a string outside those shapes that folds differently twice would be a rule
    nobody wrote."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for n, x in enumerate(text_strings(t.params)):
            if fold(fold(x)) != fold(x) and not any(shape.search(x) for shape in FOLD_TWICE_SHAPE.values()):
                errs.append(f"{t.id}#{n}:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "fold_idempotent", sample_pools.tests, _check)
    assert not bad, bad[:6]


@every_real_test("exact text", note=SKIPPED_NOTE)
def test_every_real_exact_text_fails_with_any_character_deleted(dataset_ctx, sample_pools):
    """Every real text test with no edits allowed fails with one character deleted, but those skipped. [M14]
    Why it matters for a score: as for M14, over the sampled real tests."""
    selected = sample_pools.exact
    assert selected, "no exact text tests loaded"
    skipped: collections.Counter[str] = collections.Counter()

    def _check(t, _state) -> list[str]:
        why, still_pass = deletions(t)
        skipped.update(why)
        return [f"{t.id}@{i}:{gone[:60]}" for i, gone in still_pass]

    bad = run_meta(dataset_ctx, "exact_char_deletions", selected, _check)
    assert not bad, f"{len(bad)} deletions still pass over {len(selected)} tests, e.g. {bad[:8]}"
    expected = collections.Counter(
        why
        for t in selected
        for i in range(len(t.params.content.text))
        if (why := why_a_deletion_cannot_count(t.params.content.text, i))
    )
    assert skipped == expected


LETTER_GLUED_TO_DIGIT = re.compile(r"[^\W\d_]\d|\d[^\W\d_]")


@every_real_test("text tests", note=CASE_NOTE)
def test_every_real_text_test_passes_on_its_answer_in_another_case(dataset_ctx, sample_pools):
    """Every real text test passes on its answer in another case, and gets the same verdict on it in upper
    case as in lower case, except exact-case units and strings whose upper case changes their letters. [M15a,
    M2e, M15b]
    Why it matters for a score: checks M2e over sampled real tests and that M15b is the only way a case
    changes a verdict."""
    tests = [
        t
        for t in (*sample_pools.text, *sample_pools.order, *sample_pools.repeat, *sample_pools.cell)
        if not any(map(unit_case_is_exact, text_strings(t.params)))
    ]

    def _is_changed(t) -> bool:
        xs = text_strings(t.params)
        return (
            any(map(case_changes_letters, xs))
            or any(len(ch.lower()) != 1 or len(ch.upper()) != 1 for x in xs for ch in x)
            or any(map(greek_lookalike_case_is_open, xs))
            or any(STRING_END_HYPHEN.search(x) for x in xs)
            or any(map(iso_suffix_case_is_open, xs))
            or any(map(comb_case_is_open, xs))
            or any(ENCLOSED_LETTER.search(x) for x in xs)
            # a letter glued to a digit is part of one quantity, which keeps its case (chain.md `Folded`)
            or any(LETTER_GLUED_TO_DIGIT.search(x) for x in xs)
        )

    def _check(t, _state) -> list[str]:
        if _is_changed(t):
            return []
        up = passes(t.params, answer_page(with_strings_changed(t.params, outside_math(str.upper))))
        sw = passes(t.params, answer_page(with_strings_changed(t.params, outside_math(str.swapcase))))
        lo = passes(t.params, answer_page(with_strings_changed(t.params, outside_math(str.lower))))
        errs: list[str] = []
        if up != lo:
            errs.append(f"upper_vs_lower:{t.id}")
        if not (up and sw):
            errs.append(f"case_fail:{t.id}")
        return errs

    bad = run_meta(dataset_ctx, "case_invariance", tests, _check)
    assert not bad, bad[:6]


@every_real_test("text strings", note=CASE_FLIP_NOTE)
def test_every_real_text_string_fails_with_one_letter_case_swapped_under_exact_case(
    dataset_ctx, sample_pools
):
    """Every real text string, were it the text of an arg that sets exact_case, fails with its first cased
    letter swapped, and passes in its own case, but those with a checkbox. [M30, M29]
    Why it matters for a score: checks the setting on real strings."""

    def _check(t, _state) -> list[str]:
        errs: list[str] = []
        for n, text in enumerate(text_strings(t.params)):
            if not has_cased_letter(text) or re.search(r"\[[xX]\]", text):
                continue
            e = exact(text)
            if not passes(e, answer_page(e), exact=True):
                errs.append(f"own:{t.id}#{n}")
            swapped = flipped(text, 0)
            if _makes_caps_unit(text, swapped):
                continue
            if passes(e, f"<p>{escaped(swapped)}</p>", exact=True):
                errs.append(f"flip:{t.id}#{n}")
        return errs

    bad = run_meta(dataset_ctx, "exact_case_flip", sample_pools.tests, _check)
    assert not bad, bad[:6]
