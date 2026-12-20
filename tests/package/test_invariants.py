"""What must hold for every test, whatever its content: on tests/data/fixtures/invariants/, and on the
published dataset when OPB_DATASET is set to its root.

    empty      an empty output (html "", blocks []) passes no test except a page_near_empty test, a present
               test with {absent: true}, a layout_absent test, which it passes by definition;
    answer     a test's own answer written as the output (`answer`) passes it; and
    determined scoring a page twice, caches cleared, gives the same verdicts.

    OPB_DATASET=path/to/omni_parse_bench pytest tests/package/test_invariants.py
"""

import html as _html
import itertools
import re
from collections.abc import Sequence

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from support.answers import TESTS, answer, fixture_tests, table
from support.shard import pool_shard
from support.strategies import MARK, MARKS, WORD
from support.witness import witness_check

from omni_parse_bench.math import katexread
from omni_parse_bench.reading import views
from omni_parse_bench.scorers import unit_tests as scorer
from omni_parse_bench.scorers.unit_tests import (
    empty_page,
    figure,
    no_excess,
    no_invented,
    table_cells,
    table_shape,
)
from omni_parse_bench.scorers.unit_tests import layout as layout_format
from omni_parse_bench.scorers.unit_tests import tests as gold

EMPTY = {"html": "", "blocks": []}


@pytest.fixture(scope="module")
def tests() -> tuple[gold.Test, ...]:
    return fixture_tests()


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
    present test with `absent`."""
    exempt = (
        empty_page.PageNearEmpty
        | layout_format.LayoutAbsent
        | no_excess.NoExcessRepeats
        | no_invented.NoInventedText
        | table_shape.MaxTables
        | table_shape.EmptyCellRatio
        | table_shape.NoBlockInCell
        | figure.AltText
    )
    return isinstance(t.params, exempt) or getattr(t.params, "absent", False) is True


def test_an_empty_output_passes_no_test(tests):
    # A page_near_empty test asks for a page with at most max_chars content cells, so an empty output passes
    # it by definition; the next test checks that it fails one cell over.
    # A present test with {absent: true} asks for a reading not to be written, so an empty output passes it.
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
        with witness_check(locals()):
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
        katexread.clear_caches()
        with witness_check(locals()):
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


# ----------------------------------------------------------------------------------- answers & reflexivity


_LINE_BREAK_TEXTS = ["4\nR", "2012\nMay", "9\nw", "a\nR", "line one\nline two\n12 kg\nnext", "x 1.5\nUnit"]


@pytest.mark.parametrize("exact", [False, True])
@pytest.mark.parametrize("text", _LINE_BREAK_TEXTS)
def test_a_claim_with_a_line_break_passes_on_its_own_answer(text, exact):
    from omni_parse_bench.scorers.unit_tests import compare, schema

    base = next(
        t for t in fixture_tests() if t.test_type == "present" and isinstance(t.params.content, schema.Text)
    )
    t = base._replace(
        args={"content": {"text": text, "max_diffs": 0, **({"exact_case": True} if exact else {})}}
    )
    out = answer(t)
    assert "\n" not in out["html"] and out["html"].count("<br>") == text.count("\n")
    [v] = compare.score(out, [t])
    assert v.result == "pass", (text, v)


@pytest.mark.parametrize(
    "claim",
    [
        "\\begin{vmatrix}\na_1 & b_1 \\\\\na_2 & b_2\n\\end{vmatrix}",
        "f=\\begin{vmatrix}\n0, & f_{12}\\\\\nf_{21}, & 0\n\\end{vmatrix}",
        "\\frac{1}{(1 - z)^{m}}\n  = 1 + mz + \\dots",
    ],
)
def test_a_display_claim_of_several_lines_passes_against_its_own_answer(claim):
    from omni_parse_bench.scorers.unit_tests import ops, schema

    class T:
        params = schema.Present(schema.Latex(claim))

    page = answer(T)["html"]
    assert "<br>" not in page
    assert ops.match_math(claim, views.html(page).html)[0], page


@settings(derandomize=True, max_examples=100, deadline=None)
@given(st.lists(st.one_of(WORD, MARK), min_size=1, max_size=8))
def test_a_gold_scored_as_its_own_output_passes(tokens):
    text = " ".join(tokens)
    spec = {
        "id": "gen",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": text, "max_diffs": 0}},
        "settings": {},
    }
    tests = gold.parse("p", {"tests": [spec]})
    verdict = scorer.score({"html": f"<p>{_html.escape(text, quote=False)}</p>"}, tests)[0]
    assert str(verdict.result).lower() == "pass"


# ------------------------------------------------------------------------ package-wide Hypothesis properties

_HTML_TESTS = [t for t in pool_shard(TESTS) if "html" in answer(t)]
_SURROUNDABLE = [t for t in _HTML_TESTS if not isinstance(t.params, empty_page.PageNearEmpty)]
_INLINE_TESTS = [t for t in _SURROUNDABLE if answer(t)["html"].startswith("<p>")]
_TOKENS = st.lists(st.one_of(WORD, MARK), max_size=12)
_JOINING = {"$5.00", "$1,000", "US$5", "____", "_", "...", "—", "-", "e.g.", "%"}
_DISTINCT = st.lists(st.one_of(WORD, MARK), max_size=24, unique=True)
_DISTINCT_APART = st.lists(
    st.one_of(WORD, st.sampled_from([m for m in MARKS if m not in _JOINING])), max_size=24, unique=True
)


def _paragraphs(xs: list[str]) -> str:
    return "".join(f"<p>{_html.escape(x, quote=False)}</p>" for x in xs)


def _around(tokens: list[str], cut: int) -> tuple[list[str], list[str]]:
    cut = min(cut, len(tokens))
    group = lambda xs: [" ".join(xs[i : i + 4]) for i in range(0, len(xs), 4)]
    return group(tokens[:cut]), group(tokens[cut:])


@given(st.sampled_from(_SURROUNDABLE), _DISTINCT, st.integers(0, 24))
def test_an_answer_passes_with_paragraphs_around_it(t, tokens, cut):
    cut = len(tokens) if t.test_type == "blank_field" else cut
    before, after = _around(tokens, cut)
    [v] = scorer.score({"html": _paragraphs(before) + answer(t)["html"] + _paragraphs(after)}, [t])
    assert v.result == "pass", v.why


@given(st.sampled_from(_INLINE_TESTS), _DISTINCT_APART, st.integers(0, 24))
def test_an_answer_passes_with_text_around_it_in_its_paragraph(t, tokens, cut):
    before, after = (" ".join(x) for x in (tokens[:cut], tokens[cut:]))
    if t.test_type == "repeat" and (number := getattr(t.params.content, "number", None)):
        assume(not any(d in x for d in re.findall(r"\d+", number) for x in tokens))
    h = answer(t)["html"]
    if t.test_type == "blank_field":
        [v] = scorer.score({"html": f"<p>{_html.escape(' '.join(tokens), quote=False)}</p>{h}"}, [t])
        assert v.result == "pass", v.why
        return
    head, tail = h[: -len("</p>")].replace("<p>", f"<p>{_html.escape(before, quote=False)} ", 1), "</p>"
    [v] = scorer.score({"html": f"{head} {_html.escape(after, quote=False)}{tail}"}, [t])
    assert v.result == "pass", v.why


@given(_TOKENS.filter(bool), st.data())
def test_text_folds_the_same_however_an_output_splits_it_into_blocks(tokens, data):
    from omni_parse_bench import chain

    assume(not any("$" in x for x in tokens))
    cuts = sorted(data.draw(st.sets(st.integers(1, max(1, len(tokens) - 1)), max_size=len(tokens) - 1)))
    tag = data.draw(st.sampled_from(["p", "td", "li", "div"]))
    lines = [" ".join(tokens[i:j]) for i, j in zip([0, *cuts], [*cuts, len(tokens)], strict=True)]
    ends = [(a.rstrip()[-1:], b.lstrip()[:1]) for a, b in itertools.pairwise(lines)]
    assume(not any(x in "._-—" and y in "._-—" for x, y in ends if x and y))
    html = "".join(f"<{tag}>{_html.escape(x, quote=False)}</{tag}>" for x in lines)
    assert chain.fold_text(views.text(html)) == chain.fold_text(" ".join(tokens))
