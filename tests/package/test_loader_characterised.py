"""Characterization of the gold loader (`tests.test`, `tests._params`): each (test type,
args, settings) maps to the exact parameters it loads to, or to the exact `ValueError` message. Nothing here
is a new rule."""

import json

import pytest
from support.paths import TESTS_DIR

from omni_parse_bench.scorers.unit_tests import tests as T

GOLDEN = json.loads((TESTS_DIR / "data" / "characterisation" / "loader_golden.json").read_text())


def t(text, d=0, **kw):
    return {"text": text, "max_diffs": d, **kw}


def nb(text, **kw):
    return {"text": text, **kw}


BOX = [[0.1, 0.1, 0.5, 0.5]]
CASES = {
    # args and settings shape
    "args_not_dict": ("present", [], {}),
    "settings_not_dict": ("present", {"content": t("abc")}, []),
    "unknown_role": ("present", {"content": t("abc"), "zzz": t("x")}, {}),
    "missing_role": ("present", {}, {}),
    "list_for_one": ("present", {"content": [t("abc")]}, {}),
    "one_for_list": ("table_cell", {"cell": t("a"), "headings": t("h")}, {}),
    # args
    "present_ok": ("present", {"content": t("hello world", 1)}, {}),
    "present_place": ("present", {"content": t("hello world", 0, place=BOX)}, {}),
    "present_place_bad": ("present", {"content": t("hello world", 0, place=[[0.5, 0, 0.1, 1]])}, {}),
    "present_place_notlist": ("present", {"content": t("hello world", 0, place="x")}, {}),
    "present_number": ("present", {"content": {"number": "1,240"}}, {}),
    "present_latex": ("present", {"content": {"latex": "x^2"}}, {}),
    "present_latex_blank": ("present", {"content": {"latex": " "}}, {}),
    "present_latex_spacing": ("present", {"content": {"latex": "\\quad"}}, {}),
    "present_bad_arg": ("present", {"content": {"txt": "a"}}, {}),
    "present_text_notstr": ("present", {"content": t(5)}, {}),
    "present_diffs_big": ("present", {"content": t("abc", 3)}, {}),
    "present_diffs_neg": ("present", {"content": t("abc", -1)}, {}),
    "present_diffs_bool": ("present", {"content": t("abc", True)}, {}),
    "present_diffs_empty_fold": ("present", {"content": t("...", 0)}, {}),
    "present_diffs_claim": ("present", {"content": t("12.5 kg", 4)}, {}),
    "exact_case_ok": ("present", {"content": t("Hello", 0, exact_case=True)}, {}),
    "exact_case_false": ("order", {"before": t("Hello", 0, exact_case=False), "after": t("World", 0)}, {}),
    "exact_case_nonbool": ("present", {"content": t("Hello", 0, exact_case=1)}, {}),
    "exact_case_number": ("present", {"content": {"number": "1", "exact_case": True}}, {}),
    "exact_case_other_type": ("order", {"before": t("Hello", 0, exact_case=True), "after": t("World")}, {}),
    "exact_case_other_role": (
        "repeat",
        {"content": t("Hello", 0, exact_case=True), "count": {"value": 2}},
        {},
    ),
    "exact_case_uncased": ("present", {"content": t("12345", 0, exact_case=True)}, {}),
    "exact_case_budget": ("present", {"content": t("Hello", 1, exact_case=True)}, {}),
    "flag_outside": ("present", {"content": {"empty": True}}, {}),
    # blank_field and absent
    "present_blank_after": (
        "blank_field",
        {"label": t("Label:"), "printed": t("x y"), "stops": [t("Next:")]},
        {},
    ),
    "present_blank_after_min": ("blank_field", {"label": t("Label:")}, {}),
    "present_blank_after_diffs": ("blank_field", {"label": t("Label:", 1)}, {}),
    "present_blank_after_number": ("blank_field", {"label": {"number": "1"}}, {}),
    "present_blank_after_stop_self": ("blank_field", {"label": t("Label:"), "stops": [t("label:")]}, {}),
    "present_blank_after_stops_dup": (
        "blank_field",
        {"label": t("Label:"), "stops": [t("Next:"), t("next:")]},
        {},
    ),
    "present_blank_after_false": ("present", {"content": t("Label:")}, {"blank_after": False}),
    "present_extra_roles": ("present", {"content": t("Label:"), "printed": t("x y")}, {}),
    "present_settings_bad": ("present", {"content": t("Label:")}, {"zz": 1}),
    "present_absent": ("absent", {"content": t("a long enough unusual reading", 2)}, {}),
    "present_absent_short": ("absent", {"content": t("short")}, {}),
    "present_absent_diffs": ("absent", {"content": t("a long enough unusual reading", 20)}, {}),
    "present_absent_number": ("absent", {"content": {"number": "1"}}, {}),
    "present_absent_extra": (
        "absent",
        {"content": t("a long enough unusual reading"), "printed": t("x y")},
        {},
    ),
    "present_absent_false": ("present", {"content": t("a long enough unusual reading")}, {"absent": False}),
    # order
    "order_ok": ("order", {"before": t("first thing", 1), "after": t("second thing", 1)}, {}),
    "order_diffs_differ": ("order", {"before": t("first thing", 1), "after": t("second thing", 2)}, {}),
    "order_settings": ("order", {"before": t("first thing"), "after": t("second thing")}, {"x": 1}),
    "order_number": ("order", {"before": {"number": "1"}, "after": t("second thing")}, {}),
    # repeat
    "repeat_ok": ("repeat", {"content": t("abc def"), "count": {"value": 3}}, {}),
    "repeat_number": ("repeat", {"content": {"number": "1,240.00"}, "count": {"value": 2}}, {}),
    "repeat_number_bad": ("repeat", {"content": {"number": "abc"}, "count": {"value": 2}}, {}),
    "repeat_latex": ("repeat", {"content": {"latex": "x"}, "count": {"value": 2}}, {}),
    "repeat_diffs": ("repeat", {"content": t("abc def", 1), "count": {"value": 2}}, {}),
    "repeat_settings": ("repeat", {"content": t("abc def"), "count": {"value": 2}}, {"z": 1}),
    "repeat_count_bad": ("repeat", {"content": t("abc def"), "count": {"value": "2"}}, {}),
    # page_near_empty
    "pne_settings": ("page_near_empty", {}, {}),
    "pne_ok": ("page_near_empty", {"max": {"value": 20}}, {}),
    "pne_bad": ("page_near_empty", {"max": {"value": -1}}, {}),
    # no_excess_repeats
    "ner_ok": ("no_excess_repeats", {"content": nb("some words on the page")}, {}),
    "ner_min_run": ("no_excess_repeats", {"content": nb("some words on the page")}, {"min_run": 16}),
    "ner_min_run_zero": ("no_excess_repeats", {"content": nb("some words on the page")}, {"min_run": 0}),
    "ner_settings": ("no_excess_repeats", {"content": nb("some words")}, {"a": 1}),
    "ner_diffs": ("no_excess_repeats", {"content": t("some words", 1)}, {}),
    "ner_place": ("no_excess_repeats", {"content": nb("some words", place=BOX)}, {}),
    "ner_noword": ("no_excess_repeats", {"content": nb("123 456")}, {}),
    "ner_unsegmented": ("no_excess_repeats", {"content": nb("日本語のテキスト words")}, {}),
    # no_invented_text
    "nit_ok": ("no_invented_text", {"content": nb("some words on the page")}, {}),
    "nit_extra": (
        "no_invented_text",
        {"content": nb("some words"), "extra": [nb("a cell"), nb("Another cell")]},
        {},
    ),
    "nit_extra_empty": ("no_invented_text", {"content": nb("some words"), "extra": []}, {}),
    "nit_extra_one": ("no_invented_text", {"content": nb("some words"), "extra": nb("a cell")}, {}),
    "nit_extra_diffs": ("no_invented_text", {"content": nb("some words"), "extra": [t("a cell", 1)]}, {}),
    "nit_extra_number": ("no_invented_text", {"content": nb("some words"), "extra": [{"number": "12"}]}, {}),
    "nit_settings": ("no_invented_text", {"content": nb("some words")}, {"a": 1}),
    "nit_diffs": ("no_invented_text", {"content": t("some words", 1)}, {}),
    "nit_place": ("no_invented_text", {"content": nb("some words", place=BOX)}, {}),
    "nit_noletter": ("no_invented_text", {"content": nb("123 456")}, {}),
    "nit_numbers_named": (
        "no_invented_text",
        {"content": nb("some words on the page")},
        {"run": 40, "min_span": 10, "edit_rate": 10},
    ),
    "nit_min_span_over_run": (
        "no_invented_text",
        {"content": nb("some words")},
        {"run": 5, "min_span": 10},
    ),
    "nit_scope_table": ("no_invented_text", {"content": nb("some words")}, {"scope": "table"}),
    "nit_scope_bad": ("no_invented_text", {"content": nb("some words")}, {"scope": "both"}),
    "nit_missing": ("no_invented_text", {"extra": []}, {}),
    "nit_unspaced": ("no_invented_text", {"content": nb("日本語のテキスト")}, {}),
    # layout
    "lk_ok": ("layout_kind", {"content": nb("a place", place=BOX), "kind": {"value": "table"}}, {}),
    "lk_settings": ("layout_kind", {"content": nb("a place", place=BOX)}, {}),
    "la_ok": ("layout_absent", {"kinds": {"value": ["table", "image"]}}, {}),
    "la_settings": ("layout_absent", {}, {"x": 1}),
    "la_notlist": ("layout_absent", {"kinds": {"value": "table"}}, {}),
    "la_empty": ("layout_absent", {"kinds": {"value": []}}, {}),
    "la_unknown": ("layout_absent", {"kinds": {"value": ["zzz"]}}, {}),
    "la_dup": ("layout_absent", {"kinds": {"value": ["table", "table"]}}, {}),
    "la_text": ("layout_absent", {"kinds": {"value": ["text"]}}, {}),
    # format
    "fmt_ok": (
        "format",
        {
            "before": nb("pre text"),
            "span": nb("bold part"),
            "after": nb("post text"),
            "marks": {"value": {"bold": True}},
        },
        {},
    ),
    "fmt_absent": ("format", {"span": nb("bold part"), "marks": {"value": {"bold": False}}}, {}),
    "fmt_settings": (
        "format",
        {"span": nb("bold part"), "marks": {"value": {"bold": True}}},
        {"zz": ["bold"]},
    ),
    "fmt_empty": ("format", {"span": nb("bold part"), "marks": {"value": {}}}, {}),
    "fmt_notstr": ("format", {"span": nb("bold part"), "marks": {"value": {1: True}}}, {}),
    "fmt_place": ("format", {"span": nb("bold part", place=BOX), "marks": {"value": {"bold": True}}}, {}),
    "fmt_diffs": (
        "format",
        {"before": t("pre text", 1), "span": t("bold part", 2), "marks": {"value": {"bold": True}}},
        {},
    ),
    "fmt_number": ("format", {"span": {"number": "1"}, "marks": {"value": {"bold": True}}}, {}),
    # table_cell
    "tc_ok": (
        "table_cell",
        {
            "cell": t("32 (40.0)"),
            "headings": [t("No. (%)")],
            "up": t("Head"),
            "section": t("Sec"),
            "row_groups": [t("Grp")],
            "left": {"empty": True},
            "right": {"edge": True},
        },
        {},
    ),
    "tc_min": ("table_cell", {"cell": t("abc")}, {}),
    "tc_settings": ("table_cell", {"cell": t("abc")}, {"a": 1}),
    "tc_number_cell": ("table_cell", {"cell": {"number": "1"}}, {}),
    "tc_flag_cell": ("table_cell", {"cell": {"empty": True}}, {}),
    "tc_flag_heading": ("table_cell", {"cell": t("abc"), "headings": [{"edge": True}]}, {}),
    "tc_flag_false": ("table_cell", {"cell": t("abc"), "up": {"empty": False}}, {}),
    "tc_flag_extra": ("table_cell", {"cell": t("abc"), "up": {"empty": True, "x": 1}}, {}),
    "tc_diffs_differ": ("table_cell", {"cell": t("abcd", 1), "up": t("efgh", 2)}, {}),
    "tc_diffs_flag": ("table_cell", {"cell": t("abcd", 1), "up": {"empty": True}}, {}),
    "tc_headings_latex": ("table_cell", {"cell": t("abc"), "headings": [{"latex": "x"}]}, {}),
    "tc_top_heading": ("table_cell", {"cell": t("abc"), "top_heading": t("Top")}, {}),
    "unknown_type_probe": ("present", {"content": t("abc"), "stops": []}, {}),
}


def load(tt, args, settings):
    where = "pg: test 'x'"
    try:
        p = T._params(where, tt, args, settings)
        return {"ok": repr(p)}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def loaded(tt, args, settings):
    spec = {
        "id": "x",
        "test_type": tt,
        "output_type": T.vocab.READS[tt],
        "derivation": next(iter(T.vocab.DERIVATIONS)),
        "tags": [],
        "args": args,
        "settings": settings,
    }
    try:
        return {"ok": repr(T.test("pg", spec))}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


@pytest.mark.parametrize("name", sorted(CASES))
def test_params(name):
    assert load(*CASES[name]) == GOLDEN["params"][f"{name}/all"]


@pytest.mark.parametrize("name", sorted(CASES))
def test_full_check(name):
    assert loaded(*CASES[name]) == GOLDEN["test"][f"{name}/all"]
