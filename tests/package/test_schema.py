"""The contract's table (schema.py), its selection (`ops.non_overlapping`) and the gate they give an
empty output."""

import pytest
from support.paths import ROOT
from support.witness import witness_check

from omni_parse_bench import chain, vocab
from omni_parse_bench.scorers.unit_tests import (
    format_marks,
    layout,
    lint,
    ops,
    runners,
    schema,
    table_cells,
    tests,
)

DOC = ROOT / "docs" / "scoring" / "schema.md"


def W(lo: int, hi: int) -> chain.Window:
    return chain.Window(lo, hi, 0, lo, hi)


def test_every_test_type_has_a_row_and_the_vocabulary_agrees():
    assert set(schema.TYPES) == set(runners.TYPES) == set(vocab.READS) == set(vocab.FAMILIES)
    for r in schema.ROWS:
        with witness_check(locals()):
            assert vocab.READS[r.type] == r.reads and vocab.FAMILIES[r.type] == r.family


def test_the_loader_reads_its_roles_from_the_table():
    assert tests.ARG_ROLES == schema.roles() and tests.REQUIRED == schema.required()


def test_the_gate_of_an_empty_output_is_the_tables():
    negative = {r.type for r in schema.ROWS if r.gate == schema.BLANK}
    assert negative == {
        "absent",
        "no_excess_repeats",
        "no_invented_text",
        "layout_absent",
        "max_tables",
        "empty_cell_ratio",
        "no_block_in_cell",
        "alt_text",
    }
    assert schema.SCHEMA["absent"].gate == schema.BLANK and schema.SCHEMA["present"].gate == schema.FAIL
    assert schema.SCHEMA["repeat"].gate == schema.COUNTED == schema.SCHEMA["page_near_empty"].gate


def test_the_page_shows_the_table():
    assert DOC.read_text(encoding="utf-8").count(schema.render()) == 1, (
        "docs/scoring/schema.md differs from schema.render(); regenerate its table"
    )


def test_a_selection_keeps_the_most_non_overlapping_windows():
    # Selection law: earliest-end greedy selects the
    # greatest number of non-overlapping windows.
    cands = [W(0, 1), W(0, 3), W(3, 4), W(5, 6), W(2, 5)]
    assert [(w.first, w.last) for w in ops.non_overlapping(cands)] == [(0, 1), (3, 4), (5, 6)]


def test_a_selection_reads_positions_so_a_shared_space_overlaps():
    # two overlapping windows are one candidate; touching windows are two
    assert [(w.first, w.last) for w in ops.non_overlapping([W(0, 3), W(2, 5)])] == [(0, 3)]
    assert [(w.first, w.last) for w in ops.non_overlapping([W(0, 2), W(2, 4)])] == [(0, 2), (2, 4)]


def test_the_quantifiers():
    g = ops.tokens_of_gold("a")
    o1 = ops.tokens_of_gold("a")
    o0 = ops.tokens_of_gold("b")
    o2 = ops.tokens_of_gold("a a")
    o4 = ops.tokens_of_gold("a a a a")
    assert ops.count(g, o1, "folded", 1) and not ops.count(g, o0, "folded", 1)
    assert ops.count(g, o0, "folded", 0, 0) and not ops.count(g, o1, "folded", 0, 0)
    assert ops.count(g, o2, "folded", 2, 2) and not ops.count(g, o2, "folded", 3, 3)
    assert ops.count(g, o1, "folded", 1, 3) and not ops.count(g, o4, "folded", 1, 3)


@pytest.mark.parametrize("row", schema.ROWS, ids=lambda r: r.name)
def test_a_row_is_well_formed(row):
    assert row.quantifier in schema.QUANTIFIERS and row.gate in schema.GATES
    assert set(row.required) <= set(row.roles)


def test_the_label_order_is_list_and_form_below_text_only():
    le = schema.label_le
    assert le("list", "text") and le("form", "text") and le("text", "text") and le("list", "list")
    assert not le("text", "list") and not le("caption", "text") and not le("footnote", "text")
    assert not le("list", "form") and not le("heading", "text")
    assert schema.below("text") == frozenset({"text", "list", "form"})


def test_layout_absent_reads_the_label_order():
    from omni_parse_bench.reading.views import Block

    blocks = [Block("list", (0.0, 0.0, 1.0, 1.0), "a list")]
    t = layout.LayoutAbsent(("text",))
    assert not layout.layout_absent(t, blocks)[0]
    assert layout.layout_absent(layout.LayoutAbsent(("form",)), blocks)[0]


def _order(i: str, before: str, after: str):
    return tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": i,
                    "derivation": "authored",
                    "tags": [],
                    "output_type": "html",
                    "test_type": "order",
                    "args": {
                        "before": {"text": before, "max_diffs": 0},
                        "after": {"text": after, "max_diffs": 0},
                    },
                    "settings": {},
                }
            ]
        },
    )[0]


def test_the_order_lint_flags_a_pair_that_can_pass_on_unrelated_copies():
    ts = [
        _order("same", "Total Due", "total due"),
        _order("inside", "Total", "Total Due"),
        _order("ok", "Total Due", "Signature"),
        _order("twice", "Total", "Signature"),
    ]
    flagged = dict(lint.order_lint(ts))
    assert set(flagged) == {"same", "inside"}
    assert {i for i, _ in lint.order_lint(ts, "Total and Total then Signature")} == {
        "same",
        "inside",
        "twice",
    }


def test_a_table_cell_with_a_shape_is_a_for_all_row():
    plain = table_cells.TableCell(schema.Text("x", 0), {}, 0, (), None, (), {})
    shaped = plain._replace(shapes={"right": "empty"})
    assert schema.variant("table_cell", plain).quantifier == schema.EXISTS
    assert schema.variant("table_cell", shaped).quantifier == schema.ALL


def test_a_negative_format_test_is_a_locator_and_a_claim():
    from omni_parse_bench.reading import views

    t = format_marks.Format(None, "Total", None, 0, (), ("bold",))
    plain, bold = views.html("<p>Total due</p>"), views.html("<p><b>Total</b> due</p>")
    absent_target = views.html("<p>Nothing here</p>")
    other_mark = views.html("<p>Total due</p><p><i>other</i></p>")
    assert format_marks.format_mark(t, plain)[0]  # no marks anywhere: the span carries no bold (laws.md 7b)
    assert format_marks.format_mark(t, other_mark)[
        0
    ]  # the target is there, carries no bold, a mark is written
    assert not format_marks.format_mark(t, bold)[0]  # the claim has a witness
    assert not format_marks.format_mark(t, absent_target)[0]  # the locator has none
    assert not format_marks.format_mark(t, views.html(""))[0]


# ---------------------------------------------------------------------------- the reader-uniformity law


def test_every_row_reads_on_the_chain_or_says_why_not():
    """A rule: a row reads text on the chain (its point is Id, Text, Cased or Words), or it has a
    reason from the fixed list in `schema.OFF_CHAIN`; a row that says it is off the chain without a reason, a
    reason that is not on the list, and a reason on a row that is on the chain all fail. So a new
    type or a new
    text reader cannot be added without one."""
    chain_points = ("Id", "Text", "Cased", "Words")
    for r in schema.ROWS:
        on_chain = r.point.startswith(chain_points)
        if on_chain:
            with witness_check(locals()):
                assert r.name not in schema.OFF_CHAIN, f"{r.name} is on the chain: drop its reason"
        else:
            with witness_check(locals()):
                assert r.point.startswith("off chain"), (
                    f"{r.name}: point {r.point!r} is neither a chain point nor off chain"
                )
            with witness_check(locals()):
                assert schema.OFF_CHAIN.get(r.name) in schema.REASONS, (
                    f"{r.name} reads off the chain without a written reason: add it to schema.OFF_CHAIN "
                    f"with one of "
                    f"{sorted(schema.REASONS)}"
                )
    assert set(schema.OFF_CHAIN) <= {r.name for r in schema.ROWS}


def test_the_reasons_are_the_agreed_exceptions():
    """present.latex (math semantics), the six structure types."""
    by = {}
    for name, why in schema.OFF_CHAIN.items():
        by.setdefault(why, set()).add(name)
    assert by[schema.MATH] == {"present.latex"}
    assert by[schema.STRUCTURE] == {
        "layout_kind",
        "layout_absent",
        "max_tables",
        "empty_cell_ratio",
        "no_block_in_cell",
        "alt_text",
    }


def test_every_regime_names_a_row_and_a_reason():
    """A regime inside an on-chain row (`schema.REGIMES`) names a row of the schema and says what
    it reads instead."""
    for name, (row, why) in schema.REGIMES.items():
        with witness_check(locals()):
            assert row in schema.SCHEMA and len(why) > 40, name


def test_schema_rows_have_unique_names_and_valid_contracts():
    assert len(schema.SCHEMA) == len(schema.ROWS)
    assert all(r.quantifier in schema.QUANTIFIERS and r.gate in schema.GATES for r in schema.ROWS)


def test_all_types_agree_on_roles_and_readings():
    assert set(tests.ARG_ROLES) == set(tests.REQUIRED) == set(runners.TYPES) == set(vocab.READS)
    assert set(vocab.READS) == set(vocab.FAMILIES)
    assert all(vocab.READS[r.type] == r.reads and vocab.FAMILIES[r.type] == r.family for r in schema.ROWS)
    for name, (params, runner) in runners.TYPES.items():
        with witness_check(locals()):
            assert hasattr(params, "_fields") and callable(runner), name


def test_tag_definitions_and_answers_cover_vocabulary():
    assert set(vocab.TAG_DEFINITIONS) == {*vocab.ROLES, *vocab.YES_NO, *vocab.COMPUTED}
    assert set(vocab.ANSWERS) == set(vocab.YES_NO)
