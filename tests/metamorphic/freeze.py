"""Compute the populations used by the metamorphic certificate from the loaded tests."""


def real_sizes() -> dict[str, int]:
    """The size of each population of `REAL`, in the loaded tests (the dataset when OPB_DATASET is set)."""
    from metamorphic.common import (
        CELL,
        NO_INVENTED,
        NUMBER,
        ORDER,
        REPEAT,
        REPEAT_NUMBER,
        TEXT,
        of,
        text_strings,
    )
    from metamorphic.test_equivalences import LATEX
    from metamorphic.test_fold_and_case import EXACT, TESTS

    TESTS_ALL = TESTS
    from metamorphic.test_tables_and_layout import SIDED
    from metamorphic.test_text_matching import DIGIT_EDGED, FUZZY_NUMBERED, NUMBERED, VULGAR
    from omni_parse_bench.scorers.unit_tests import headings, list_markers, schema, table_shape

    return {
        "number": len(NUMBER),
        "order": len(ORDER),
        "exact text": len(EXACT),
        "digit-edged text": len(DIGIT_EDGED["present"]),
        "digit-edged repeat": len(DIGIT_EDGED["repeat"]),
        "digit-edged order": len(DIGIT_EDGED["order"]),
        "text strings": sum(len(text_strings(t.params)) for t in TESTS),
        "text tests": len([*TEXT, *ORDER, *REPEAT, *CELL]),
        "latex tests": len(LATEX),
        "fuzzy numbered text": len(FUZZY_NUMBERED),
        "numbered text": len(NUMBERED),
        "table sides": len(SIDED),
        "table tests": len(CELL),
        "present tests": len([t for t in TESTS if isinstance(t.params, schema.Present)]),
        "no_invented_text tests": len(NO_INVENTED),
        "repeat number": len(REPEAT_NUMBER),
        "heading tests": len(of(headings.HeadingLevels)),
        "list tests": len(of(list_markers.ListMarkers)),
        "table-shape tests": len(
            of(table_shape.MaxTables, table_shape.EmptyCellRatio, table_shape.NoBlockInCell)
        ),
        "all tests": len(TESTS_ALL),
        "all-claim tests": len(
            [t for t in TESTS_ALL if getattr(t.params, "blank_after", False)]
        ),
        "repeat tests of one": len(
            [
                t
                for t in TESTS_ALL
                if t.test_type == "repeat"
                and isinstance(t.params.content, schema.Text)
                and t.params.expected_count == 1
            ]
        ),
        "present text tests": len(
            [
                t
                for t in TESTS_ALL
                if isinstance(t.params, schema.Present)
                and isinstance(t.params.content, schema.Text)
            ]
        ),
        "fraction text": sum(
            any(VULGAR.search(x) for x in text_strings(t.params)) for t in TEXT + ORDER + REPEAT + CELL
        ),
    }


def pool_sizes() -> dict[str, int]:
    """The size of each pool of `POOLS`, in the loaded tests."""
    from metamorphic.common import (
        CELL,
        CELL_DIGIT,
        LAYOUT,
        NUMBER,
        ORDER,
        ORDER_DIGIT,
        REPEAT,
        REPEAT_NUMBER,
        TEXT,
    )
    from metamorphic.test_equivalences import LATEX
    from metamorphic.test_fold_and_case import EXACT
    from metamorphic.test_text_matching import DIGIT_EDGED

    return {
        "text, order, table_cell": len(TEXT + ORDER + CELL),
        "repeat": len(REPEAT),
        "repeat number": len(REPEAT_NUMBER),
        "text, number": len(TEXT + NUMBER),
        "layout": len(LAYOUT),
        "number": len(NUMBER),
        "digit-edged text, repeat": len(DIGIT_EDGED["present"]) + len(DIGIT_EDGED["repeat"]),
        "exact text": len(EXACT),
        "text, order, repeat, table_cell": len(TEXT + ORDER + REPEAT + CELL),
        "batch": len(TEXT + NUMBER + ORDER + REPEAT + REPEAT_NUMBER + CELL),
        "latex": len(LATEX),
        "order digit": len(ORDER_DIGIT),
        "table_cell digit": len(CELL_DIGIT),
    }
