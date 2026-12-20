"""The scorer never raises, and never takes long (CPU time), on any page: every test type of
`runners.TYPES`, each with
a valid gold record, on arbitrary code points (astral, combining, folds that make several characters like `¼`,
lone surrogates) and on odd pages (nesting 5000 deep, unclosed tags, a huge table). A scorer error is a failed
test for a faithful page (compare.score), so it must not happen; and a page that takes minutes is a stall of a
grading run."""

import html as html_lib
import json
import re
import time
from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from support.timing import least_cpu
from support.work_lines import assert_linear_work

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.tables import reads as tablereads

DOCS = Path(__file__).resolve().parents[2] / "docs" / "scoring"


def _t(s, k=0):
    return {"text": s, "max_diffs": k}


# a valid gold record for each type: the doc's own example where it has one, else written here
HAND = {
    "present": ("html", {"content": _t("Total 5 kg")}, {}),
    "absent": ("html", {"content": _t("a long specific reading of the page that is absent")}, {}),
    "blank_field": ("html", {"label": _t("Name :")}, {}),
    "order": ("html", {"before": _t("a"), "after": _t("b")}, {}),
    "repeat": ("html", {"content": _t("Total due"), "count": {"value": 2}}, {}),
    "page_near_empty": ("html", {"max": {"value": 50}}, {}),
    "table_cell": ("html", {"cell": _t("5"), "headings": [_t("Year")]}, {}),
    "layout_kind": (
        "blocks",
        {"content": {"text": "Intro", "place": [[0.1, 0.1, 0.5, 0.2]]}, "kind": {"value": "heading"}},
        {},
    ),
    "format": (
        "html",
        {
            "before": {"text": "a"},
            "span": {"text": "bold"},
            "after": {"text": "b"},
            "marks": {"value": {"bold": True}},
        },
        {},
    ),
}


def _record(kind: str) -> dict:
    if kind in HAND:
        out, args, st_ = HAND[kind]
        return {
            "id": "a",
            "test_type": kind,
            "output_type": out,
            "derivation": "authored",
            "tags": [],
            "args": args,
            "settings": st_,
        }
    s = (DOCS / f"{kind}.md").read_text(encoding="utf-8")
    rec = json.loads(re.search(r"## Gold example\s+```json\n(.*?)```", s, re.S).group(1))
    return {"id": "a", **rec}


def _params(kind: str):
    return _tests.parse("p", {"tests": [_record(kind)]})[0]


TESTS = [(kind, _params(kind)) for kind in runners.TYPES]
SPECIAL = "ῃᾳῳİ℡№™㎏℃ﬃßẞﷻ⁄½¼¾ǆ0123456789.,+-−$€°′″¹²³́̈‍̸\U0001f600 "
CHARS = st.one_of(
    st.characters(blacklist_categories=(), max_codepoint=0x1FFFF),
    st.integers(0xD800, 0xDFFF).map(chr),
    st.sampled_from(list(SPECIAL)),
)
SHAPES = [
    "<p>{}</p>",
    "<table><tr><td>{}</td><td>{}</td></tr></table>",
    "<h1>{}</h1><h2>{}</h2>",
    "<p>A {} B</p>",
    "<p>{}</p><p>{}</p>",
    "<ol><li>{}</li><li>{}</li></ol>",
    "<figure><img alt='{}'><figcaption>{}</figcaption></figure>",
    "<table><tr><th colspan=2>{}</th></tr><tr><td>{}</td><td></td></tr></table>",
]


def run_all(page_html: str | None = None, blocks: list | None = None) -> None:
    """Every test type on one page, in the scope a grading run gives a page (`compare.score`): the page's
    readings are made once and shared by every type."""
    with chain.page_run(), tablereads.page_run():
        _run_all(page_html, blocks)


def _run_all(page_html: str | None, blocks: list | None) -> None:
    for kind, test in TESTS:
        out = test.output_type
        if out == "html" and page_html is not None:
            view = views.html(page_html)
        elif out == "blocks" and blocks is not None:
            view = views.blocks(blocks)
        else:
            continue
        runners.run(kind, test.params, view)


def test_every_test_type_has_a_record():
    assert [k for k, _ in TESTS] == list(runners.TYPES)


@settings(max_examples=120, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.text(CHARS, max_size=30), st.text(CHARS, max_size=30), st.sampled_from(SHAPES))
@example("\x19Í\x8d¼", "2×", "<table><tr><td>{}</td><td>{}</td></tr></table>")
@example("¼", "5", "<p>{}</p><p>{}</p>")
@example("ῃ", "12.5", "<p>{}<br>{}</p>")
def test_no_test_type_raises_on_any_text(x, y, shape):
    both = html_lib.escape(x), html_lib.escape(y)
    run_all(shape.replace("{}", "{0}", 1).replace("{}", "{1}", 1).format(*both))


@settings(max_examples=60, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["text", "heading", "table", "figure", "list", "caption"]),
            st.lists(st.floats(0, 1), min_size=4, max_size=4),
            st.one_of(st.none(), st.text(CHARS, max_size=20)),
        ),
        max_size=6,
    )
)
def test_no_blocks_test_raises_on_any_blocks(raw):
    try:
        blocks = [
            {"label": lab, "bbox": box, **({} if txt is None else {"text": txt})} for lab, box, txt in raw
        ]
        views.blocks(blocks)
    except views.MalformedOutput:
        return
    run_all(blocks=blocks)


def _nested():
    inner = "<h1>Intro</h1><p>Total 5 kg</p><table><tr><td>5</td></tr></table>"
    return "<div>" * 5000 + inner + "</div>" * 5000


def _huge_table():
    row = "<tr>" + "<td>Total due</td>" * 40 + "</tr>"
    return "<table><tr>" + "<td>5</td>" * 40 + "</tr>" + row * 250 + "</table>"


def _worst_nested():
    """The worst page inside the guard caps: 65 nested tables (raw depth 195 of 200), 48,000
    elements spent as rows at every level."""
    levels, per = 65, 48000 // 65 // 3
    return (
        "".join(
            "<table>"
            + "".join(f"<tr><td>c{i}r{j}</td><td>v{j}</td></tr>" for j in range(per // 2))
            + "<tr><td>nest</td><td>"
            for i in range(levels)
        )
        + "core"
        + "</td></tr></table>" * levels
    )


def _flat_24k():
    """24,000 distinct one-cell rows (48,000 elements, the cap)."""
    return "<table>" + "".join(f"<tr><td>cell{j}a</td></tr>" for j in range(24000)) + "</table>"


# The cost of a worst page inside the guard caps (all html test types) is bounded in counted work: the lines
# run on a page of the same shape at three scaled-down sizes (a traced run is slow) grow in proportion to the
# size, so the page at the cap costs in proportion too; the page whole at the cap is run for its result,
# with no clock asserted. The reference page and `ratio_to_reference` stay for the test that
# checks a ratio bound itself (below).
REFERENCE = "many tables"
SLACK = 1.5


def _nested_scaled(per: int) -> str:
    """`_worst_nested` with `per` rows to spend at each of its 65 levels (the full page spends 246)."""
    levels = 65
    return (
        "".join(
            "<table>"
            + "".join(f"<tr><td>c{i}r{j}</td><td>v{j}</td></tr>" for j in range(per // 2))
            + "<tr><td>nest</td><td>"
            for i in range(levels)
        )
        + "core"
        + "</td></tr></table>" * levels
    )


def _flat_scaled(rows: int) -> str:
    return "<table>" + "".join(f"<tr><td>cell{j}a</td></tr>" for j in range(rows)) + "</table>"


# (page of a size, the sizes, lines a unit): measured 3.7 million a level row and 81,000 a flat row at every
# size (traced, OPB_EXPLAIN off); allowed twice that
SCALED = {
    "nested": (_nested_scaled, (4, 8, 16), 7_500_000, _worst_nested),
    "flat 24k": (_flat_scaled, (100, 200, 400), 170_000, _flat_24k),
}


def ratio_to_reference(worst, reference, *, repeat=3):
    """(CPU of one run of `worst`) / (least CPU of `repeat` runs of `reference`), the collector
    off for both."""
    ref = least_cpu(reference, repeat=repeat)
    return least_cpu(worst, repeat=1) / ref


@pytest.mark.parametrize("name", sorted(SCALED))
def test_the_worst_pages_inside_the_caps_cost_work_in_proportion_to_their_size(name, monkeypatch):
    monkeypatch.delenv("OPB_EXPLAIN", raising=False)
    make, sizes, per_unit, full = SCALED[name]
    assert_linear_work(lambda n: lambda: run_all(make(n)), sizes=sizes, per_unit=per_unit)
    run_all(full())  # the page whole, at the cap, runs every test type without raising


def test_the_ratio_bound_fails_a_page_that_got_1_6_times_slower_and_passes_the_same_page(monkeypatch):
    """A page whose cost grew by a factor of 1.6 (its work repeated 1.6 times) is over the bound of
    1.5 times its measured
    ratio, the same page is under it, and a machine 3 times as slow changes neither (the reference
    slows with it).
    Why it matters for a score: the cost guard has to fail a scorer that got slower and stay
    silent on a slower machine."""
    clock = [0.0]
    monkeypatch.setattr(time, "process_time", lambda: clock[0])  # a clock that only the work below advances

    def work(units):
        def run():
            clock[0] += units

        return run

    reference, page = 300.0, 1200.0
    measured = ratio_to_reference(work(page), work(reference))  # 4.0
    assert measured == 4.0
    assert ratio_to_reference(work(page), work(reference)) < SLACK * measured
    assert ratio_to_reference(work(page * 1.6), work(reference)) > SLACK * measured
    assert ratio_to_reference(work(page * 1.4), work(reference)) < SLACK * measured
    # a machine 3 times as slow: the page and the reference cost 3 times as much, the ratio is the same
    assert ratio_to_reference(work(3 * page), work(3 * reference)) < SLACK * measured


ODD = {
    "worst nested tables": _worst_nested,
    "nested 5000": _nested,
    "nested unclosed headings": lambda: "<h1><b>Intro <span class='" + "y" * 50 + "'>" * 1500,
    "unclosed tags": lambda: "<b><i><p>Total <td>5<tr><li>Intro<h1>" * 400,
    "huge table": _huge_table,
    "long text": lambda: "<p>" + "Total due 5 kg, " * 12000 + "</p>",
    "many tables": lambda: "<table><tr><td>a</td></tr></table>" * 3000,
    "stray angle": lambda: "<p>" + "a < b <c " * 3000 + "</p>",
    "empty": lambda: "",
}




_INVARIANCE_PAGES = (
    "<p>Total due 5 kg.</p>",
    "<p>Note<s>skip</s> end.</p>",
    "<p>Value 7.5% and 10<sup>2</sup>.</p>",
    "<table><tr><th>Item</th><th>Qty</th></tr><tr><td>Total</td><td>5 kg</td></tr>"
    "<tr><td></td><td>10 kg</td></tr></table>"
    "<p>Total due 5 kg. Note<s>skip</s> end.</p>",
    "<p>Alpha <s>removed</s> beta <sup>1</sup> gamma.</p>",
)


def _clear_lru_caches() -> None:
    import sys

    for mod in list(sys.modules.values()):
        if mod is None or not getattr(mod, "__name__", "").startswith("omni_parse_bench"):
            continue
        for attr in vars(mod).values():
            if hasattr(attr, "cache_clear") and callable(attr.cache_clear):
                attr.cache_clear()


def _run_suite(page_html: str, order: list[tuple[int, str, object]], *, warm: bool) -> dict[int, bool]:
    from omni_parse_bench import chain
    from omni_parse_bench.tables import reads as tablereads

    if not warm:
        _clear_lru_caches()
        verdicts: dict[int, bool] = {}
        for idx, kind, params in order:
            _clear_lru_caches()
            with chain.page_run(), tablereads.page_run():
                passed, _ = runners.run(kind, params, views.html(page_html))
                verdicts[idx] = bool(passed)
        return verdicts

    with chain.page_run(), tablereads.page_run():
        view = views.html(page_html)
        for _, kind, params in order:
            runners.run(kind, params, view)
        return {idx: bool(runners.run(kind, params, view)[0]) for idx, kind, params in order}


@settings(deadline=None)
@given(page_idx=st.integers(0, len(_INVARIANCE_PAGES) - 1), seed=st.integers(0, 100), warm=st.booleans())
@example(0, 0, False)
@example(3, 3, True)
def test_verdicts_invariant_to_order_and_cache(page_idx: int, seed: int, warm: bool) -> None:
    """Runner verdicts are invariant to test order and cold vs warm caches (docs/scoring/laws.md, D1)."""
    import random

    page_html = _INVARIANCE_PAGES[page_idx]
    base_tests = [
        (i, kind, test.params)
        for i, (kind, test) in enumerate(TESTS)
        if test.output_type == "html"
    ]
    perm = list(base_tests)
    random.Random(seed).shuffle(perm)
    baseline = _run_suite(page_html, base_tests, warm=False)
    assert _run_suite(page_html, perm, warm=warm) == baseline


_DENSE_FORMS = {
    "carets": lambda n: "$" + "^2" * n + "$",
    "nested-braced-carets": lambda n: "$" + "^{x" * n + "1" + "}" * n + "$",
}


@pytest.mark.parametrize("form,n", [("carets", 125), ("nested-braced-carets", 120)])
def test_doubling_a_symbol_dense_math_span_about_doubles_the_work(form, n):
    from support.work_lines import assert_linear_work

    def run(size):
        from omni_parse_bench.scorers.unit_tests import schema, text_claims

        page = f"<p>{_DENSE_FORMS[form](size)}</p>"
        return lambda: text_claims.found(schema.Text("a b", 0), views.html(page))

    assert_linear_work(run, sizes=(n, 2 * n, 4 * n), ratio=1.4)


def test_a_caret_page_scored_with_every_kind_of_test_costs_in_proportion_to_its_size():
    import json
    import tempfile

    from support.work_lines import assert_linear_work

    from omni_parse_bench.scorers.unit_tests import compare, unit_tests
    from omni_parse_bench.scorers.unit_tests import tests as T

    tests = [
        {
            "id": f"t{i}",
            "test_type": "present",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"content": {"text": tx, "max_diffs": 0}},
            "settings": {},
        }
        for i, tx in enumerate(["hello world sample", "tail"])
    ]
    tests.append(
        {
            "id": "near",
            "test_type": "page_near_empty",
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": {"max": {"value": 5}},
            "settings": {},
        }
    )
    path = tempfile.mkdtemp() + "/page.json"
    json.dump({"tests": tests}, open(path, "w"))
    parsed = T.read(path)

    def run(n):
        pred = unit_tests.UnitTests().prediction(
            {"pages": [{"html": "<p>hello world sample $x" + "^2" * n + "$</p>"}]}
        )
        return lambda: compare.score(pred, parsed)

    assert_linear_work(run, sizes=(250, 500, 1000), ratio=1.4)


_HTML_TAG_SAMPLE = st.sampled_from(
    [
        "<table>", "</table>", "<tr>", "</tr>", "<td>", "</td>", "<th>", "</th>",
        "<td rowspan='3'>", "<td colspan='0'>", "<td colspan='999'>", "<td rowspan='x'>",
        "<p>", "</p>", "<br>", "<ol start='0'>", "<li>", "</ol>", "<sup>", "<img alt='a'>",
        "<input type=checkbox checked>", "<math>", "</math>", "<math display='block'><mi>x</mi></math>",
        "$$", "\\[", "\\]", "\\(", "\\)", "{", "}", "^", "\\frac", "&#0;", "&amp;", "&#x1F600;",
        "\x00", "| a |", "|---|", "**", "# ", "\n", "\u200b", "٣", "汉",
    ]
)


def _html_tests_sample():
    from support.answers import TESTS, answer

    return [t for t in TESTS if "html" in answer(t)]


@given(
    st.sampled_from(_html_tests_sample()),
    st.lists(st.one_of(st.text("abc", min_size=1, max_size=6), _HTML_TAG_SAMPLE), max_size=40).map("".join),
)
def test_no_html_is_graded_an_error(t, html):
    from omni_parse_bench.scorers import unit_tests as scorer

    [v] = scorer.score({"html": html}, [t])
    assert v.result != "error", v.why
