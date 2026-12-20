"""gold.test: what a test must be to load."""

from omni_parse_bench.scorers.unit_tests import format_marks as layout_format

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from omni_parse_bench.reading import classes, views
from omni_parse_bench.scorers.unit_tests import tests as gold


def present(tags: list[str]) -> dict:
    return {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": tags,
        "args": {"content": {"text": "a", "max_diffs": 0}},
        "settings": {},
    }


def test_a_tag_is_a_vocabulary_tag_a_language_or_a_script():
    assert gold.test("p", present(["table", "eng", "Latn"])).tags == ("table", "eng", "Latn")
    for bad in ("english", "none", "language", "LATN"):
        with pytest.raises(ValueError, match="unknown tags"):
            gold.test("p", present([bad]))


def test_century_and_geo_tags_have_fixed_formats():
    good = ["c15", "c19", "c21", "US", "FR", "BR"]
    assert gold.test("p", present(good)).tags == tuple(good)
    # `usa` isn't listed: three lower-case letters are a valid language tag, so it can't be told apart
    for bad in ("c22", "C19", "c9", "c14", "c190", "c1", "c00", "U", "us", "US1", "\u00c9U"):
        with pytest.raises(ValueError, match="unknown tags"):
            gold.test("p", present([bad]))


def test_typo_is_a_yes_no_tag():
    from omni_parse_bench import vocab

    assert "typo" in vocab.YES_NO and vocab.ANSWERS["typo"] == ("typo", "not_typo")
    assert {"century", "geo"} <= set(vocab.COMPUTED)
    assert gold.test("p", present(["typo"])).tags == ("typo",)


def test_a_derivation_is_one_of_the_closed_list():
    ok = present([]) | {"derivation": "computed"}
    assert gold.test("p", ok).derivation == "computed"
    with pytest.raises(ValueError, match="unknown derivation"):
        gold.test("p", present([]) | {"derivation": "guessed"})


def with_args(args: dict, test_type: str = "present", settings: dict | None = None, **fields) -> dict:
    output = {
        "present": "html",
        "order": "html",
        "repeat": "html",
        "page_near_empty": "html",
        "no_excess_repeats": "html",
        "no_invented_text": "html",
        "table_cell": "html",
        "layout_kind": "blocks",
        "layout_absent": "blocks",
        "format": "html",
        "figure_text": "html",
    }[test_type]
    return {
        "id": "t",
        "test_type": test_type,
        "output_type": output,
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    } | fields


@pytest.mark.parametrize(
    "t",
    [
        with_args({"content": {"text": "abc", "max_diffs": -3}}),
        with_args({"content": {"text": "abc", "max_diffs": "2"}}),
        with_args({"content": {"text": "abc", "max_diffs": True}}),
        with_args({"content": {"text": "abc", "max_diffs": 3}}),
        with_args({"content": {"text": " \u200b ", "max_diffs": 0}}),
        with_args({"content": {"text": "", "max_diffs": 0}}),
        with_args({"content": {"latex": ""}}),
        with_args({"content": {"latex": 3}}),
        with_args({"content": {"number": 2}}),
        with_args(
            {"before": {"text": "ab", "max_diffs": 2}, "after": {"text": "abcdef", "max_diffs": 2}}, "order"
        ),
        with_args({"content": {"text": "abc", "max_diffs": 0}}, "repeat", {"expected_count": -1}),
        with_args({"content": {"text": "abc", "max_diffs": 0}}, "repeat", {"expected_count": True}),
        with_args({"content": {"text": "abc", "max_diffs": 0, "exact_case": "yes"}}),
        with_args({"content": {"text": "abc", "max_diffs": 0, "exact_case": 1}}),
        with_args({"content": {"text": "abc", "max_diffs": 0, "exact_case": None}}),
        with_args({"content": {"text": "123 456", "max_diffs": 0, "exact_case": True}}),  # no cased letter
        with_args({"content": {"number": "12", "exact_case": True}}),
        with_args({"content": {"latex": "x", "exact_case": True}}),
        with_args(
            {"content": {"text": "abc", "max_diffs": 0, "exact_case": True}}, settings={"exact_case": True}
        ),
        with_args({"content": {"text": "abc", "max_diffs": 0}}, settings={"exact_case": True}),
        with_args(
            {
                "before": {"text": "abc", "max_diffs": 0, "exact_case": True},
                "after": {"text": "xyz", "max_diffs": 0},
            },
            "order",
        ),
        with_args(
            {"content": {"text": "abc", "max_diffs": 0, "exact_case": True}}, "repeat", {"expected_count": 1}
        ),
        with_args({"cell": {"text": "abc", "max_diffs": 0, "exact_case": True}}, "table_cell"),
        with_args(
            {"content": {"text": "abc", "max_diffs": 0, "exact_case": True, "place": [[0, 0, 1, 1]]}},
            "layout_kind",
            {"kind": "text"},
        ),
        # ambiguous, as in present
        with_args({"content": {"number": "12,5"}}, "repeat", {"expected_count": 2}),
        with_args({"content": {"number": "1,240"}}, "repeat", {"expected_count": True}),
        with_args({"content": {"number": "1,240"}}, "repeat", {}),
        with_args({"content": {"number": "1,240"}}, "repeat", {"expected_count": 2, "max_diffs": 0}),
        with_args({"content": {"number": 1240}}, "repeat", {"expected_count": 2}),
        with_args({"content": {"latex": "x^2"}}, "repeat", {"expected_count": 2}),
        with_args({"content": {"number": "1,240", "max_diffs": 0}}, "repeat", {"expected_count": 2}),
        with_args({"content": {"text": "abc", "max_diffs": 0}}, id=7),
        with_args({"content": {"text": "abc", "max_diffs": 0}}, id=" "),
    ],
)
def test_a_bad_arg_or_setting_is_refused(t):
    with pytest.raises(ValueError):
        gold.test("p", t)


def _roles(exact):
    """One test of every type that takes a text arg, each text arg saying `exact_case: exact`."""
    t = lambda **k: {"text": "abc", "max_diffs": 0, "exact_case": exact} | k
    return {
        "present": with_args({"content": t()}),
        "figure_text": with_args({"content": t()}, "figure_text"),
        "order": with_args({"before": t(), "after": t(text="xyz")}, "order"),
        "repeat": with_args({"content": t(), "count": {"value": 1}}, "repeat"),
        "table_cell": with_args(
            {
                "cell": t(),
                "headings": [t(text="head")],
                "section": t(text="sec"),
                "row_groups": [t(text="grp")],
                "left": t(text="l"),
            },
            "table_cell",
        ),
        "layout_kind": with_args(
            {
                "content": {"text": "abc", "exact_case": exact, "place": [[0.1, 0.1, 0.5, 0.2]]},
                "kind": {"value": "text"},
            },
            "layout_kind",
        ),
    }


@pytest.mark.parametrize("role", ["present", "figure_text", "order", "repeat", "table_cell", "layout_kind"])
def test_an_explicit_exact_case_false_is_accepted_wherever_a_text_arg_is(role):
    t = gold.test("p", _roles(False)[role])
    assert gold.arg_kinds(t.test_type, t.args) in {("text",), ()}  # as without the field


@pytest.mark.parametrize("role", ["order", "repeat", "table_cell", "layout_kind"])
def test_exact_case_true_is_refused_outside_a_present_test(role):
    with pytest.raises(ValueError, match="present or figure_text test only for now"):
        gold.test("p", _roles(True)[role])


@pytest.mark.parametrize("role", ["present", "figure_text"])
def test_exact_case_true_loads_on_present_and_figure_text_content(role):
    """figure_text takes every content present takes, through the same loader."""
    t = gold.test("p", _roles(True)[role])
    assert t.test_type == role


@pytest.mark.parametrize("role", ["present", "order", "table_cell"])
@pytest.mark.parametrize("bad", ["no", "yes", 1, None])
def test_exact_case_must_be_a_bool_on_every_role(role, bad):
    with pytest.raises(ValueError, match="true or false"):
        gold.test("p", _roles(bad)[role])


@pytest.mark.parametrize("arg, kind", [({"number": "12"}, "number"), ({"latex": "x"}, "latex")])
@pytest.mark.parametrize("value", [True, False])
def test_exact_case_on_a_number_or_latex_arg_names_its_kind(arg, kind, value):
    with pytest.raises(ValueError, match=f"exact_case compares text only, not a {kind}"):
        gold.test("p", with_args({"content": arg | {"exact_case": value}}))


def test_exact_case_is_a_bool_arg_field_of_a_present_text():
    t = gold.test("p", with_args({"content": {"text": "iPhone", "max_diffs": 0, "exact_case": True}}))
    assert t.params.content.exact_case is True
    assert gold.arg_kinds(t.test_type, t.args) == ("text",)
    t = gold.test("p", with_args({"content": {"text": "iPhone", "max_diffs": 0, "exact_case": False}}))
    assert t.params.content.exact_case is False


@pytest.mark.parametrize(
    "content",
    [
        {"text": "\u2610", "max_diffs": 0},
        {"text": "\u2612", "max_diffs": 0},
        {"text": "a", "max_diffs": 0},
        {"number": "1,240"},
    ],
)
def test_repeat_takes_a_count_of_zero_with_content_of_any_length(content):
    t = gold.test("p", with_args({"content": content, "count": {"value": 0}}, "repeat"))
    assert t.params.expected_count == 0


@pytest.mark.parametrize("n", [-1, True, "0", 0.0])
def test_repeat_refuses_a_count_that_is_no_whole_number_from_zero(n):
    with pytest.raises(ValueError):
        gold.test(
            "p", with_args({"content": {"text": "abc", "max_diffs": 0}, "count": {"value": n}}, "repeat")
        )


@pytest.mark.parametrize("number", ["1,240", "-4.8%", "12.5", "0.0472", "1,240.00", "8.455"])
def test_repeat_takes_a_number_and_a_count(number):
    t = gold.test("p", with_args({"content": {"number": number}, "count": {"value": 3}}, "repeat"))
    # a number claim is a text claim (law: Number verdict rule equals exact text)
    assert t.params.content.text == number and t.params.expected_count == 3
    assert gold.arg_kinds(t.test_type, t.args) == ("number",)


@pytest.mark.parametrize("limit", [0, 1, 20])
def test_page_near_empty_takes_no_args_and_a_limit(limit):
    t = gold.test("p", with_args({"max": {"value": limit}}, "page_near_empty"))
    assert t.params.max_chars == limit
    assert t.output_type == "html"
    assert gold.arg_kinds(t.test_type, t.args) == ()


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"max_chars": -1},
        {"max_chars": 2.5},
        {"max_chars": True},
        {"max_chars": "0"},
        {"max_chars": None},
        {"max_chars": 0, "extra": 1},
    ],
)
def test_page_near_empty_refuses_invalid_settings(settings):
    with pytest.raises(ValueError):
        gold.test("p", with_args({}, "page_near_empty", settings))


def test_page_near_empty_refuses_args_and_non_html_outputs():
    with pytest.raises(ValueError, match="no role"):
        gold.test(
            "p", with_args({"content": {"text": "abc", "max_diffs": 0}}, "page_near_empty", {"max_chars": 20})
        )
    with pytest.raises(ValueError, match="reads 'html'"):
        gold.test("p", with_args({}, "page_near_empty", {"max_chars": 0}, output_type="blocks"))


def test_max_diffs_may_be_one_less_than_the_folded_text():
    t = gold.test("p", with_args({"content": {"text": "ABC", "max_diffs": 2}}))
    assert t.params.content.max_diffs == 2
    assert gold.test("p", with_args({"content": {"latex": "x^2"}})).params.content.latex == "x^2"


@pytest.mark.parametrize(
    "latex, why",
    [
        (r"\frac{a}{", "doesn't render"),
        (r"\notacommand", "renders to nothing"),
        (r"\quad", "renders to nothing"),
        (r"\, \;", "renders to nothing"),
    ],
)
def test_latex_must_render_to_something(latex, why):
    with pytest.raises(ValueError, match=why) as e:
        gold.test("p", with_args({"content": {"latex": latex}}))
    assert "test 't'" in str(e.value) and repr(latex)[:20] in str(e.value)


@pytest.mark.parametrize("budget", [1, 2])
def test_a_repeat_claim_may_not_spend_an_edit_budget(budget):
    """Counting is forbidden above a zero budget (law: Home 2, `count`): a repeat claim takes max_diffs 0."""
    t = with_args({"content": {"text": "abc", "max_diffs": budget}, "count": {"value": 2}}, "repeat")
    with pytest.raises(ValueError, match="counting is forbidden"):
        gold.test("p", t)
    gold.test("p", with_args({"content": {"text": "abc", "max_diffs": 0}, "count": {"value": 2}}, "repeat"))


@pytest.mark.parametrize("budget", [1, 2])
def test_exact_case_and_an_edit_budget_are_independent(budget):
    """A claim may keep its case and spend edits (law: Looser points and larger budgets never lose a
    match)."""
    t = with_args({"content": {"text": "abcdef", "max_diffs": budget, "exact_case": True}})
    assert gold.test("p", t).params.content.exact_case is True
    gold.test("p", with_args({"content": {"text": "abcdef", "max_diffs": budget}}))


def fmt_args(**roles) -> dict:
    base = {"before": "the ", "span": "total", "after": " due"}
    return {r: {"text": t} for r, t in base.items() if r not in roles} | {
        r: {"text": t} for r, t in roles.items() if t is not None
    }


def test_a_format_test_loads_with_its_marks_or_its_absent_marks():
    t = gold.test(
        "p", with_args(fmt_args() | {"marks": {"value": {"bold": True, "italic": True}}}, "format")
    )
    assert t.params == layout_format.Format("the ", "total", " due", 0, ("bold", "italic"), ())
    t = gold.test(
        "p", with_args(fmt_args(before=None) | {"marks": {"value": {"sup": False}}}, "format")
    )
    assert t.params == layout_format.Format(None, "total", " due", 0, (), ("sup",))


def one(text: str) -> dict:
    return {"text": text, "max_diffs": 0}


def short(text: str) -> dict:
    return {"span": one(text)}


def fmt_test(settings: dict, args: dict | None = None) -> dict:
    return with_args(fmt_args() if args is None else args, "format", settings)


@pytest.mark.parametrize(
    "t",
    [
        fmt_test({}),
        fmt_test({"marks": []}),
        fmt_test({"marks": ["bold", "bold"]}),
        fmt_test({"marks": ["glow"]}),
        fmt_test({"marks": "bold"}),
        fmt_test({"marks": ["bold"], "extra": 1}),
        fmt_test({"marks": ["bold"]}, {"before": {"text": "a", "max_diffs": 0}}),
        fmt_test({"marks": ["bold"]}, fmt_args(span=" \u200b ")),
        fmt_test({"marks": ["bold"]}, fmt_args(span="ab") | {"before": {"text": "x", "max_diffs": 1}}),
        fmt_test({"marks": ["bold"]}, {"span": {"text": "ab", "max_diffs": 2}}),
        fmt_test({"marks": ["bold"]}, fmt_args() | {"content": {"text": "x", "max_diffs": 0}}),
        fmt_test({"marks": ["sup", "sub"]}),
        fmt_test({"marks": ["bold"]}, {"span": {"text": "ab", "max_diffs": 0}}),
        fmt_test({"marks": ["bold"]}, short("ab") | {"before": one("...")}),
        fmt_test({"marks": ["bold"]}, short("...") | {"before": one("the")}),
        fmt_test({"marks": ["bold"]}, short("\u0301\u0302") | {"before": one("e")}),
        fmt_test({"marks": ["bold"]}, fmt_args(span="abcdefgh") | {"before": {"text": "xx", "max_diffs": 1}}),
        fmt_test({"marks": ["bold"]}, {"span": one("total") | {"place": [[0.1, 0.1, 0.2, 0.2]]}}),
        fmt_test({"marks": ["bold"]}, {"span": {"text": "total", "max_diffs": 0, "exact_case": True}}),
    ],
)
def test_a_format_test_that_asks_nothing_or_nonsense_does_not_load(t):
    with pytest.raises(ValueError):
        _ = gold.test("p", t).params


@pytest.mark.parametrize("budget", [0])
@pytest.mark.parametrize(
    "gold_text, page",
    [
        ("hello world", "<p>hello world</p>"),
        ("hello world", "<p>hello wrld</p>"),
        ("hello world", "<p>hallo wrld</p>"),
        ("hello world", "<p>hxxxx wxxxd</p>"),
        ("hello world", "<p>nothing here</p>"),
    ],
)
def test_a_repeat_at_no_edit_agrees_with_present(budget, gold_text, page):
    """Proposition: Repeat verdict rule agrees with present and absent: one copy counted at no edit exists
    exactly
    when
    present finds the text (a count above a zero budget is forbidden)."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import repeat, schema, text_claims

    claim = schema.Text(gold_text, budget)
    found = text_claims.found(claim, views.html(page))[0]
    once = repeat.repeat(repeat.Repeat(claim, 1), views.html(page))[0]
    assert once == found, (budget, gold_text, page)


# --------------------------------------------------------------------------------------- degenerate claims


def _load_present(text: str, k: int) -> tuple[gold.Test, ...]:
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "present",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {"content": {"text": text, "max_diffs": k}},
                    "settings": {},
                }
            ]
        },
    )


@pytest.mark.parametrize("text, k", [("x y", 3), ("a b c", 5), ("ab", 2)])
def test_a_budget_that_reaches_the_cost_of_the_whole_claim_is_a_load_error(text, k):
    with pytest.raises(ValueError, match="max_diffs"):
        _load_present(text, k)


@pytest.mark.parametrize(
    "text, k",
    [
        ("①", 0),
        ("①", 1),
        ("A①", 1),
        ("A①", 2),
        ("x y", 1),
        ("a b c", 2),
        ("ab", 1),
        ("pay 10 now", 2),
        ("FY2023", 3),
        ("USD 5", 4),
        ("5 mg", 3),
    ],
)
def test_a_budget_below_the_cost_of_the_claim_or_a_claim_with_a_quantity_loads(text, k):
    assert _load_present(text, k)


@pytest.mark.parametrize(
    "claim", ["[25]", "[28]", "[2]", "[1,2]", "[12] [12]", "x [25]", "[25] a", "25", "(25)", "[25.1]"]
)
def test_a_claim_with_a_numeric_citation_mark_is_never_deleted(claim):
    from omni_parse_bench import chain

    assert chain.claim_cost(claim) is None, claim


@pytest.mark.parametrize("text", ["[25]", "[28]"])
def test_a_present_claim_that_is_a_numeric_citation_mark_loads_at_budget_zero_and_one(text):
    assert _load_present(text, 0) and _load_present(text, 1)


def test_a_page_of_braces_nested_49000_deep_is_stopped_before_any_reading():
    import tracemalloc

    from support.work_lines import assert_linear_work

    from omni_parse_bench.reading import caps
    from omni_parse_bench.scorers.unit_tests import compare, degenerate

    spec = {
        "id": "t",
        "test_type": "present",
        "output_type": "html",
        "derivation": "publisher_markup",
        "tags": [],
        "args": {"content": {"text": "hello", "max_diffs": 0}},
        "settings": {},
    }

    def braces(n):
        return "<p>hello $" + "^{x" * n + "1" + "}" * n + "$</p>"

    def grade(page):
        return compare.score({"html": page}, gold.parse("p", {"tests": [spec]}))

    for scan in (degenerate.check, grade):
        sizes = (2450, 4900, 9800)
        assert_linear_work(lambda n, scan=scan: (lambda: scan(braces(n))), sizes=sizes)
    page = braces(49000)
    tracemalloc.start()
    got = degenerate.check(page)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert got == f"braces nested deeper than {caps.MAX_GROUPS} groups"
    assert peak < 100e6, peak
    [v] = grade(page)
    assert v.result == "fail" and v.why.startswith("degenerate output: braces")


# --------------------------------------------------------------------------------------- claim_cost / fold


def _extract_texts(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        if "text" in obj and isinstance(obj["text"], str):
            out.append(obj["text"])
        for v in obj.values():
            out.extend(_extract_texts(v))
    elif isinstance(obj, list):
        for x in obj:
            out.extend(_extract_texts(x))
    return out


def _has_plain_alnum(text: str) -> bool:
    """Whether `text` holds a non-Default_Ignorable letter or decimal digit on a non-math line."""
    for line in views.lines(text):
        if "$" in line or "\\" in line:
            continue
        if any(
            ch not in classes.DEFAULT_IGNORABLE_LO and classes.is_letter_or_digit_category(ch)
            for ch in line
        ):
            return True
    return False


_EDGE_CHARS = "abcXYZ01239 \t\n\u2029$\\^_{}[]().,-—–•·*†‡§¶#\u00a0\u200b\u0640αβγАБВабвمرحبا中文Հ①②¹²³½"


@settings(max_examples=500, deadline=None)
@given(
    st.one_of(
        st.text(alphabet=_EDGE_CHARS, min_size=0, max_size=40),
        st.text(min_size=0, max_size=30),
    )
)
def test_has_nonzero_cost_implies_nonempty_fold_and_nonzero_claim_cost(text: str) -> None:
    from omni_parse_bench import chain

    if _has_plain_alnum(text):
        assert chain.fold_text(text), f"empty fold for {text!r}"
        cost = chain.claim_cost(text)
        assert cost is None or cost >= 1, f"zero claim_cost for {text!r}"


def test_exhaustive_unicode_codepoints_for_has_nonzero_cost() -> None:
    import regex
    from support.witness import witness_check

    from omni_parse_bench import chain

    di = regex.compile(r"\p{Default_Ignorable_Code_Point}")
    checked = 0
    for cp in range(0x110000):
        ch = chr(cp)
        if not _has_plain_alnum(ch):
            continue
        checked += 1
        with witness_check(locals()):
            assert not di.match(ch), f"Default_Ignorable U+{cp:04X} accepted as plain letter/digit"
        with witness_check(locals()):
            assert chain.fold_text(ch), f"empty fold for U+{cp:04X}"
        cost = chain.claim_cost(ch)
        with witness_check(locals()):
            assert cost is None or cost >= 1, f"zero claim_cost for U+{cp:04X}"
    assert checked > 130_000


def test_has_nonzero_cost_matches_slow_path_on_fixtures() -> None:
    from pathlib import Path

    from support.witness import witness_check

    from omni_parse_bench import chain

    fixture = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "invariants"
    checked = 0
    for f in sorted((fixture / "gold").glob("*.json")):
        for t in gold.read(f):
            for text in _extract_texts(t.args):
                if _has_plain_alnum(text):
                    with witness_check(locals()):
                        assert chain.fold_text(text)
                    cost = chain.claim_cost(text)
                    with witness_check(locals()):
                        assert cost is None or cost >= 1
                    checked += 1
    assert checked > 0


def test_has_nonzero_cost_matches_slow_path_on_dataset_sample() -> None:
    import os
    from pathlib import Path

    from omni_parse_bench import chain, data
    from omni_bench_core import data as core_data
    from support.witness import witness_check

    ds = os.environ.get("OPB_DATASET", "")
    if not ds or not (Path(ds) / core_data.MANIFEST).exists():
        return
    _, pages = data.read_manifest(ds)
    step = max(len(pages) / 200.0, 1.0)
    sample = [pages[int(i * step)] for i in range(min(200, len(pages)))]
    checked = 0
    for p in sample:
        try:
            ts = gold.read(p.gt_path)
        except ValueError:
            continue
        for t in ts:
            for text in _extract_texts(t.args):
                if _has_plain_alnum(text):
                    with witness_check(locals()):
                        assert chain.fold_text(text)
                    cost = chain.claim_cost(text)
                    with witness_check(locals()):
                        assert cost is None or cost >= 1
                    checked += 1
    assert checked > 0
