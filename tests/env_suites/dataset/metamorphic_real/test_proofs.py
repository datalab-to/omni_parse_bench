"""Dataset-mode @every_real_test checks from test_proofs.py."""

from __future__ import annotations

from metamorphic.common import every_real_test
from metamorphic.test_cross_type_invariances import (
    answer_of,
    assert_nothing_invariants,
    check_l5,
    edit_counts,
    nothing_flips,
    run_on,
)
from support import schema_form

from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests import tests as _gold_tests

from ._helpers import run_meta


def mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return _gold_tests.parse("p", {"tests": [t]})[0]


def tx(s, md=0):
    return {"text": s, "max_diffs": md}


@every_real_test(
    {"M540": "all-claim tests"},
    note="each with its own answer, written twice, in upper and lower case, with a value after the label",
)
def test_every_real_all_claim_reads_its_locators_at_words_with_no_edits(dataset_ctx, sample_pools):
    """The same check over sampled real blank_field tests. [M540]
    Why it matters for a score: as above, over the dataset's own tests."""
    ts = [t for t in sample_pools.tests if t.test_type == "blank_field"]

    def _check(t, _state) -> list[str]:
        _n, bad = check_l5([t])
        return [str(b) for b in bad]

    bad = run_meta(dataset_ctx, "blank_field_locators", ts, _check)
    assert ts, "no blank_field tests in sample"
    assert not bad, f"{len(bad)} cases break, e.g. {bad[:8]}"


@every_real_test(
    {"M545": "all tests"},
    note="on 6 other outputs with nothing in them (white space, empty markup, an image without "
    "text, a null html, an empty table, a missing output)",
)
def test_every_real_test_gets_the_empty_verdict_on_an_output_with_nothing_in_it(dataset_ctx, sample_pools):
    """Over sampled released tests, whitespace, empty markup, an image without text and an empty table
    get the empty output's verdict; null html and a missing output can only take passes away. [M545]
    Why it matters for a score: as above, over the dataset."""
    flips: dict[str, list] = {}

    def _check(t, _state) -> list[str]:
        for k, vs in nothing_flips([t]).items():
            flips.setdefault(k, []).extend(vs)
        return []

    run_meta(dataset_ctx, "nothing_variants", sample_pools.tests, _check)
    assert_nothing_invariants(flips)


@every_real_test(
    {"M517": "repeat tests of one"},
    note="repeat tests with text and a count of one, on 0, 1 and 2 copies of the text",
)
def test_every_real_repeat_of_one_is_a_present_that_finds_one_copy(dataset_ctx, sample_pools):
    """For every real repeat test with a text and a count of one, on a page with 0, 1 and 2 copies
    of its text, the repeat passes exactly when there is one copy, and passes only where `present`
    of the text passes. [M517]
    Why it matters for a score: as above, over the dataset's own strings."""
    pool = [
        t
        for t in sample_pools.repeat
        if isinstance(t.params.content, schema.Text) and t.params.expected_count == 1
    ]

    def _check(t, _state) -> list[str]:
        x = t.params.content.text
        present = mk("present", {"content": tx(x)})
        errs: list[str] = []
        for copies in (0, 1, 2):
            pg = "".join(f"<p>Line {i}: {x}</p>" for i in range(copies))
            once, found = run_on(t, pg), run_on(present, pg)
            if once != (copies == 1) or (once and not found):
                errs.append(f"{t.id}:{copies}:{once}:{found}")
        return errs

    bad = run_meta(dataset_ctx, "repeat_of_one", pool, _check)
    assert not bad, f"{len(bad)} break, e.g. {bad[:6]}"


@every_real_test(
    {"M520": "heading tests"}, note="its own answer, and each heading's text with one character deleted"
)
def test_every_real_heading_pass_finds_each_heading_as_present(dataset_ctx, sample_pools):
    """On the answer of every real heading_levels test, and on that answer with one character of a
    heading deleted, a pass of the heading test is a pass of `present` for each of its headings. [M520]
    Why it matters for a score: as above, over the dataset's own heading tests."""

    def _check(t, _state) -> list[str]:
        p = t.params
        pages = [answer_of(p)]
        for i, h in enumerate(p.headings):
            if len(h) > 1:
                m = len(h) // 2
                pages.append(
                    answer_of(
                        p._replace(headings=(*p.headings[:i], h[:m] + h[m + 1 :], *p.headings[i + 1 :]))
                    )
                )
        errs: list[str] = []
        for pg in pages:
            if run_on(t, pg):
                errs.extend(
                    f"{t.id}:{h[:30]}"
                    for h in p.headings
                    if not run_on(mk("present", {"content": tx(h)}), pg)
                )
        return errs

    bad = run_meta(dataset_ctx, "heading_implies_present", sample_pools.headings, _check)
    assert not bad, f"{len(bad)} break, e.g. {bad[:6]}"


@every_real_test(
    {"M521": "all-claim tests"},
    note="blank_field tests: the label alone, and the label with a value after it",
)
def test_every_real_blank_field_pass_finds_its_label_as_present(dataset_ctx, sample_pools):
    """For every real blank_field test, on a page that holds its label alone, the label with a value
    after it, and the label with a line to fill, a pass of the blank_field test is a pass of `present`
    of the label. [M521]
    Why it matters for a score: as above, over the dataset's own blank_field tests."""
    pool = [t for t in sample_pools.tests if t.test_type == "blank_field"]

    def _check(t, _state) -> list[str]:
        x = t.params.content.text
        pres = mk("present", {"content": tx(x)})
        errs: list[str] = []
        for pg in (answer_of(t.params), f"<p>{x} filled value</p>", f"<p>{x}: ____</p>"):
            if run_on(t, pg) and not run_on(pres, pg):
                errs.append(f"{t.id}:{x[:30]}")
        return errs

    bad = run_meta(dataset_ctx, "blank_field_implies_present", pool, _check)
    assert not bad, f"{len(bad)} break, e.g. {bad[:6]}"


@every_real_test(
    {"M546": "exact text"},
    note="every letter or digit substituted, and a letter inserted inside a word",
)
def test_every_real_exact_text_fails_with_any_character_substituted_or_inserted(dataset_ctx, sample_pools):
    """Every real text test with no edits allowed fails with one letter or digit substituted or one
    letter inserted inside a word, but at the positions M14's oracle skips. [M546]
    Why it matters for a score: as above, over the sampled real tests."""

    def _check(t, _state) -> list[str]:
        _tried, bad = edit_counts([t])
        return [str(b) for b in bad]

    bad = run_meta(dataset_ctx, "exact_char_edits", sample_pools.exact, _check)
    assert not bad, f"{len(bad)} edits still pass, e.g. {bad[:8]}"
