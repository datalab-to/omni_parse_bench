"""Tests for `lint._blank_field_labels`: numbered form labels stay distinct (`docs/scoring/present-text.md`,
"A label printed twice")."""

from omni_parse_bench.scorers.unit_tests import lint
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _blank_test(test_id: str, label: str, stops: tuple[str, ...] = ()) -> _tests.Test:
    args: dict = {"label": {"text": label, "max_diffs": 0}}
    if stops:
        args["stops"] = [{"text": s, "max_diffs": 0} for s in stops]
    return _tests.test(
        "p1",
        {
            "id": test_id,
            "test_type": "blank_field",
            "output_type": "html",
            "derivation": "authored",
            "tags": ["form"],
            "args": args,
            "settings": {},
        },
    )


def test_numbered_blank_field_labels_stay_distinct():
    """Distinct numbered labels (`19. City` vs `14. City`) do not collide under `blank-field-label`."""
    ts = [
        _blank_test("bf_14", "14. City"),
        _blank_test("bf_19", "19. City"),
    ]
    assert lint._blank_field_labels(ts) == []


def test_identical_numbered_blank_field_labels_still_collide():
    """Duplicate numbered labels (`19. City` and `19. City`) still trigger `blank-field-label`."""
    ts = [
        _blank_test("bf_a", "19. City"),
        _blank_test("bf_b", "19. City"),
    ]
    hits = lint._blank_field_labels(ts)
    assert {h.test_id for h in hits} == {"bf_a", "bf_b"}
    assert all(h.rule == "blank-field-label" for h in hits)


def test_unnumbered_label_inside_numbered_label_still_flags():
    """An unnumbered label (`City`) lying inside a numbered label (`19. City`) still flags unless exempted by
    its own stops."""
    ts = [
        _blank_test("bf_bare", "City"),
        _blank_test("bf_num", "19. City"),
    ]
    hits = lint._blank_field_labels(ts)
    assert [(h.rule, h.test_id) for h in hits] == [("blank-field-label", "bf_bare")]

    ts_stopped = [
        _blank_test("bf_bare", "City", stops=("19. City",)),
        _blank_test("bf_num", "19. City"),
    ]
    assert lint._blank_field_labels(ts_stopped) == []
