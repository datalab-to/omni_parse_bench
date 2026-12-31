"""Public convenience helpers and their exact equivalence with the underlying scorer pipeline."""

import inspect
from types import SimpleNamespace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from omni_bench_core import data as core_data

from omni_parse_bench import data, page, tables
from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers import unit_tests
from omni_parse_bench.tables import grid as tablegrid

# --------------------------------------------------------------------------------------------- data.MANIFEST


def test_data_reexports_manifest_and_uses_it_as_default():
    assert "MANIFEST" in data.__all__
    assert data.MANIFEST == core_data.MANIFEST
    assert inspect.signature(data.read_manifest).parameters["manifest"].default == data.MANIFEST


# ------------------------------------------------------------------------------------- reading.fold.fold_text


@pytest.mark.parametrize(
    "raw, expected",
    [
        pytest.param("", "", id="empty"),
        pytest.param("   \t\n  ", "", id="whitespace-only"),
        pytest.param("  Straße  ", "strasse", id="german-sharp-s"),
        pytest.param("ΟΔΟΣ οδός", "οδοσ οδόσ", id="greek-final-sigma"),
        pytest.param("ﬁx “quote” – …", 'fix "quote" - ...', id="ligature-and-typography"),
        pytest.param("كـتـاب a\u200bb", "كتاب ab", id="tatweel-and-zwsp"),
        pytest.param("Ⓐ  ①  X", "Ⓐ ① x", id="enclosed-kept-exact"),
        pytest.param("■ Yes  [x] Done", "☒ yes ☒ done", id="checkboxes-not-line-start-bullet"),
    ],
)
def test_fold_text_matches_scorer_fold_pipeline(raw, expected):
    pipeline = fold.fold_case(fold.fold_gap(raw, line_start=False, bullet_start=False)).strip()
    got = fold.fold_text(raw)
    assert got == pipeline == expected
    assert "".join(got.split()) == fold.fold_chars(raw)


@settings(derandomize=True, max_examples=100, deadline=None)
@given(st.text(max_size=64))
def test_fold_text_equivalence_and_idempotence(s):
    pipeline = fold.fold_case(fold.fold_gap(s, line_start=False, bullet_start=False)).strip()
    got = fold.fold_text(s)
    assert got == pipeline
    assert fold.fold_text(got) == got
    assert "".join(got.split()) == fold.fold_chars(s)


# ------------------------------------------------------------------------------------ reading.views.html_text


@pytest.mark.parametrize(
    "raw_html",
    [
        pytest.param("", id="empty"),
        pytest.param("plain text &amp; entities", id="plain-entities"),
        pytest.param("<p>Visible</p><div style='display:none'>Secret</div>", id="hidden-style"),
        pytest.param(
            "<p>Keep</p><span hidden>Drop</span><span aria-hidden='true'>Aria</span>",
            id="hidden-attrs",
        ),
        pytest.param("<p>Fig</p><img src='a.png' alt='Chart caption'/>", id="image-with-alt"),
    ],
)
def test_html_text_default_matches_views_html_text(raw_html):
    assert views.html_text(raw_html) == views.html(raw_html).text


def test_html_text_alt_includes_image_alt_while_stripping_hidden():
    doc = "<p>Intro</p><div style='display:none'>Hidden</div><img src='x.png' alt='Plot 1'/>"
    no_alt = views.html_text(doc)
    with_alt = views.html_text(doc, alt=True)
    assert "Intro" in no_alt and "Hidden" not in no_alt and "Plot 1" not in no_alt
    assert "Intro" in with_alt and "Hidden" not in with_alt and "Plot 1" in with_alt
    assert views.text("<img src='x.png' alt='Plot 1'/>").strip() == "Plot 1"


def test_html_text_rejects_non_string():
    with pytest.raises(views.MalformedOutput):
        views.html_text(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------- tables.parse


_SURYA_HTML = (
    "<table><tr><th>Exposure</th><th>Disease</th><th>pval</th></tr>"
    "<tr><td rowspan=2>PM2.5</td><td rowspan=4>Hypertension</td><td>0.01</td></tr>"
    "<tr><td>0.02</td></tr>"
    "<tr><td colspan=2 rowspan=2>PM10</td><td>0.03</td></tr>"
    "<tr><td>0.04</td></tr></table>"
)
_NESTED_HTML = (
    "<table><tr><th>Outer</th></tr>"
    "<tr><td>Before<table><tr><td>Inner</td></tr></table></td></tr></table>"
)


@pytest.mark.parametrize(
    "raw_html, expected_count",
    [
        pytest.param("", 0, id="empty"),
        pytest.param("<p>No table here</p>", 0, id="no-table"),
        pytest.param(
            "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>",
            1,
            id="simple",
        ),
        pytest.param(_SURYA_HTML, 1, id="overlapping-spans"),
        pytest.param(_NESTED_HTML, 2, id="nested-tables"),
        pytest.param(
            "<div style='display:none'><table><tr><td>X</td></tr></table></div>",
            0,
            id="hidden-table",
        ),
    ],
)
def test_tables_parse_equals_tables_of_reading_of(raw_html, expected_count):
    assert "parse" in tables.__all__
    parsed = tables.parse(raw_html)
    expected = tables.of(page.reading_of(raw_html))
    assert parsed == expected
    assert len(parsed) == expected_count
    assert tables.parse(views.html(raw_html)) == expected


def test_tables_parse_rejects_non_string():
    with pytest.raises(views.MalformedOutput):
        tables.parse(123)  # type: ignore[arg-type]


# ----------------------------------------------------------------------------------------- tables.grid.place


def test_grid_place_empty_returns_none():
    assert "place" in tablegrid.__all__
    assert tablegrid.place([]) is None
    assert tablegrid.place([[]]) is None


def test_grid_place_matches_place_cells_on_overlapping_spans():
    specs = [
        [("h", 1, 3, True)],
        [("a", 2, 1, False), ("e", 4, 1, False), ("v", 1, 1, False)],
        [("w", 1, 1, False)],
        [("p", 2, 2, False), ("x", 1, 1, False)],
    ]
    placed = tablegrid.place(specs)
    assert isinstance(placed, tablegrid.PlacedGrid)
    manual = tablegrid.place_cells(
        [
            tablegrid.PlacedCell(0, 0, 1, 3, "h", True, False, False, False, True),
            tablegrid.PlacedCell(1, 0, 2, 1, "a", False, False, False, False, True),
            tablegrid.PlacedCell(1, 1, 4, 1, "e", False, False, False, False, True),
            tablegrid.PlacedCell(1, 2, 1, 1, "v", False, False, False, False, True),
            tablegrid.PlacedCell(2, 2, 1, 1, "w", False, False, False, False, True),
            tablegrid.PlacedCell(3, 0, 2, 2, "p", False, False, False, False, True),
            tablegrid.PlacedCell(3, 2, 1, 1, "x", False, False, False, False, True),
        ]
    )
    assert placed == manual
    assert [placed.grid[r][1] for r in range(1, 5)] == [(1, 1)] * 4
    assert placed.grid[3][0] == (3, 0) and placed.grid[3][2] == (3, 2)
    assert placed.headings == {(0, 0)}


def test_grid_place_supports_optional_figure_blank_bold_labelled_fields():
    specs = [
        [
            ("Col A", 1, 1, False, False, False, True, True),
            ("Col B", 1, 1, False, False, False, True, True),
        ],
        [
            ("", 1, 1, False, True),
            ("   ", 1, 1, False),
        ],
    ]
    placed = tablegrid.place(specs)
    assert placed is not None
    assert placed.headings == {(0, 0), (0, 1)}
    assert placed.figures == {(1, 0)}
    assert placed.blank == {(1, 1)}
    assert placed.labelled == {(0, 0), (0, 1), (1, 0)}


@pytest.mark.parametrize(
    "bad_specs",
    [
        pytest.param([[("a", 1, 1)]], id="too-few-fields"),
        pytest.param([[("a", 1, 1, False, False, False, False, True, "extra")]], id="too-many-fields"),
        pytest.param([[("a", 0, 1, False)]], id="zero-rowspan"),
        pytest.param([[("a", 1, -1, False)]], id="negative-colspan"),
        pytest.param([[("a", True, 1, False)]], id="bool-rowspan"),
    ],
)
def test_grid_place_rejects_invalid_specs(bad_specs):
    with pytest.raises(ValueError):
        tablegrid.place(bad_specs)


# --------------------------------------------------------------------------------- scorers.unit_tests.lint


def test_unit_tests_reexports_lint_and_grades_witness():
    assert "lint" in unit_tests.__all__
    raw = {
        "id": "t_helper_smoke",
        "test_type": "present",
        "output_type": "html",
        "derivation": "human_review",
        "tags": ["Latn", "eng"],
        "args": {"content": {"text": "Straße", "max_diffs": 0}},
        "settings": {},
    }
    parsed = unit_tests.tests.test("p1", raw)
    hits = unit_tests.lint.lint([SimpleNamespace(page_id="p1", suite="synth_exact")], [parsed])
    assert hits == []
    [verdict] = unit_tests.score({"html": "<p>STRASSE</p>"}, [parsed])
    assert verdict.result == "pass"
