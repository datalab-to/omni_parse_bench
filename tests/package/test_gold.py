"""gold.test: what a test must be to load."""

from omni_parse_bench.scorers.unit_tests import layout_format

import pytest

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
        "verbatim": "html",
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
        with_args({"content": {"text": "abcdef", "max_diffs": 1, "exact_case": True}}),  # budget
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
        with_args({"content": {"text": "abc", "max_diffs": 1}}, "repeat", {"expected_count": 2}),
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
        "repeat": with_args({"content": t()}, "repeat", {"expected_count": 1}),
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
            {"content": t(place=[[0.1, 0.1, 0.5, 0.2]])}, "layout_kind", {"kind": "text"}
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
def test_exact_case_must_be_a_bool_on_every_role(role):
    with pytest.raises(ValueError, match="true or false"):
        gold.test("p", _roles("no")[role])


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
    t = gold.test("p", with_args({"content": content}, "repeat", {"expected_count": 0}))
    assert t.params.expected_count == 0


@pytest.mark.parametrize("n", [-1, True, "0", 0.0])
def test_repeat_refuses_a_count_that_is_no_whole_number_from_zero(n):
    with pytest.raises(ValueError):
        gold.test(
            "p", with_args({"content": {"text": "abc", "max_diffs": 0}}, "repeat", {"expected_count": n})
        )


@pytest.mark.parametrize("number", ["1,240", "-4.8%", "12.5", "0.0472", "1,240.00", "8.455"])
def test_repeat_takes_a_number_and_a_count(number):
    t = gold.test("p", with_args({"content": {"number": number}}, "repeat", {"expected_count": 3}))
    assert t.params.content.number == number and t.params.expected_count == 3
    assert gold.arg_kinds(t.test_type, t.args) == ("number",)


@pytest.mark.parametrize("limit", [0, 1, 20])
def test_page_near_empty_takes_no_args_and_a_limit(limit):
    t = gold.test("p", with_args({}, "page_near_empty", {"max_chars": limit}))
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
        (r"\notacommand x", "doesn't render"),
        (r"\quad", "renders to nothing"),
        (r"\, \;", "renders to nothing"),
    ],
)
def test_latex_must_render_to_something(latex, why):
    with pytest.raises(ValueError, match=why) as e:
        gold.test("p", with_args({"content": {"latex": latex}}))
    assert "test 't'" in str(e.value) and repr(latex)[:20] in str(e.value)


@pytest.mark.parametrize("budget", [1, 2])
def test_exact_case_and_an_edit_budget_exclude_each_other(budget):
    """exact_case with max_diffs above 0 is refused at load, and the message names both and the way out."""
    t = with_args({"content": {"text": "abcdef", "max_diffs": budget, "exact_case": True}})
    with pytest.raises(
        ValueError, match=r"exact_case and max_diffs \d exclude each other.*Set max_diffs to 0"
    ):
        gold.test("p", t)
    # and either alone is fine
    gold.test("p", with_args({"content": {"text": "abcdef", "max_diffs": budget}}))
    gold.test("p", with_args({"content": {"text": "abcdef", "max_diffs": 0, "exact_case": True}}))


def fmt_args(**roles) -> dict:
    base = {"before": "the ", "span": "total", "after": " due"}
    return {r: {"text": t, "max_diffs": 0} for r, t in base.items() if r not in roles} | {
        r: {"text": t, "max_diffs": 0} for r, t in roles.items() if t is not None
    }


def test_a_format_test_loads_with_its_marks_or_its_absent_marks():
    t = gold.test("p", with_args(fmt_args(), "format", {"marks": ["bold", "italic"]}))
    assert t.params == layout_format.Format("the ", "total", " due", 0, ("bold", "italic"), ())
    t = gold.test("p", with_args(fmt_args(before=None), "format", {"absent": ["sup"]}))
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
