"""What must hold for every test, whatever its content: on tests/fixtures/invariants/, and on the
published dataset when OPB_DATASET is set to its root.

    empty      an empty output (html "", blocks []) passes no test except a page_near_empty test, a region
               test with no anchors and no content, a present test with {absent: true}, a layout_absent
               test, which it passes by definition;
    answer     a test's own answer written as the output (`answer`) passes it; and
    determined scoring a page twice, caches cleared, gives the same verdicts.

    OPB_DATASET=path/to/omni_parse_bench pytest tests/package/test_invariants.py
"""

from omni_parse_bench.scorers.unit_tests import layout_format

from collections.abc import Sequence

import pytest

from omni_parse_bench import data, tables
from omni_parse_bench.math import equations
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import verbatim
from omni_parse_bench.scorers.unit_tests import empty_page, no_excess, no_invented, table_shape
from omni_parse_bench.scorers.unit_tests import tests as gold
from support.answers import DATASET, answer, fixture_tests, table
from support.shard import pool_shard

EMPTY = {"html": "", "blocks": []}


@pytest.fixture(scope="module", params=["fixture", "dataset"])
def tests(request) -> tuple[gold.Test, ...]:
    if request.param == "fixture":
        return fixture_tests()
    if not (DATASET / data.MANIFEST).exists():
        pytest.skip("set OPB_DATASET to a dataset root")
    return scorer.check(data.read_manifest(DATASET)[1])


def failures(tests: Sequence[gold.Test], outputs, want: str) -> list[str]:
    """The tests whose verdict on `outputs(t)` isn't `want`, with why."""
    out = []
    for t in tests:
        [v] = scorer.score(outputs(t), [t])
        if v.result != want:
            out.append(f"{t.id}: {v.result} ({v.why[:100]})")
    return out


def passes_empty(t: gold.Test) -> bool:
    """Whether the test passes an empty output by definition: a page_near_empty or layout_absent test, a
    present test with `absent`, a region test with no anchors and no content."""
    exempt = (
        empty_page.PageNearEmpty
        | layout_format.LayoutAbsent
        | no_excess.NoExcessRepeats
        | no_invented.NoInventedText
        | table_shape.MaxTables
        | table_shape.EmptyCellRatio
        | table_shape.NoBlockInCell
    )
    return (
        isinstance(t.params, exempt)
        or getattr(t.params, "absent", False) is True
        or t.params == verbatim.Verbatim(None, None, None, 0)
    )


def test_an_empty_output_passes_no_test(tests):
    # A page_near_empty test asks for a page with at most max_chars characters, so an empty output passes
    # it by definition; the next test checks that it fails one character over.
    # A verbatim test with no anchors and no content asks for an empty page too, and a present test with
    # {absent: true} asks for a reading not to be written, so an empty output passes both.
    # A layout_absent test passes an empty block list by definition too.
    asked = [t for t in pool_shard(tests) if not passes_empty(t)]
    bad = failures(asked, lambda t: EMPTY, "fail")
    assert not bad, f"{len(bad)} tests pass on an empty output, e.g. {bad[:5]}"


def test_a_page_near_empty_test_passes_a_blank_page_and_fails_one_character_over_its_limit(tests):
    blank = [t for t in pool_shard(tests) if isinstance(t.params, empty_page.PageNearEmpty)]
    assert not failures(blank, lambda t: EMPTY, "pass")
    over = lambda t: {"html": f"<p>{'x' * (t.params.max_chars + 1)}</p>"}
    bad = failures(blank, over, "fail")
    assert not bad, f"{len(bad)} page_near_empty tests pass a page over their limit, e.g. {bad[:5]}"


def test_a_blank_llm_reply_scores_as_an_empty_page(tests):
    # What the LLM adapter returns for a model's empty reply is an empty page: it passes the near-empty tests
    # and fails the rest.
    from omni_parse_bench.harness.providers import llm

    reply = {"choices": [{"finish_reason": "stop", "message": {"content": ""}}]}
    html = llm.parse(reply, llm.contract.Request(frozenset({"html"}), {}))[0]["html"]
    assert html == ""
    out = {"html": html, "blocks": []}
    for t in pool_shard(tests):
        [v] = scorer.score(out, [t])
        passing = passes_empty(t)
        assert v.result == ("pass" if passing else "fail"), (t.id, v.why)


def test_each_tests_own_answer_passes_it(tests):
    bad = failures(pool_shard(tests), answer, "pass")
    assert not bad, f"{len(bad)} tests fail on their own answer, e.g. {bad[:5]}"


def test_scoring_is_deterministic(tests):
    for page, ts in pool_shard(gold.by_page(tests).items()):
        outputs = {
            "html": "".join(answer(t).get("html", "") for t in ts),
            "blocks": [b for t in ts for b in answer(t).get("blocks", [])],
        }
        first = scorer.score(outputs, ts)
        tables.parse.cache_clear()
        equations.symbols.cache_clear()
        assert scorer.score(outputs, ts) == first, page


@pytest.mark.parametrize(
    "change",
    [
        {"section": "Age"},
        {"headings": ("Controls", "No. (%)")},
        {"row_groups": ("Male",)},
        {"relations": {"up": "12 (15.0)"}},
        {"relations": {"left": ">60 y"}},
    ],
)
def test_the_table_builder_puts_each_arg_where_the_runner_looks(change):
    [t] = [t for t in fixture_tests() if t.id == "fx_table_everything"]
    other = t.params._replace(
        **{k: t.params.relations | v if k == "relations" else v for k, v in change.items()}
    )
    assert not table_cells.table_cell(t.params, views.html(table(other)))[0]


def test_the_table_builder_puts_right_heading_at_the_end_of_the_row():
    p = table_cells.TableCell("1,240", {"left_heading": "Total", "right": "3", "right_heading": "Sum"}, 0)
    assert table_cells.table_cell(p, views.html(table(p)))[0]
    wrong = p._replace(relations=p.relations | {"right_heading": "Total"})
    assert not table_cells.table_cell(wrong, views.html(table(p)))[0]
