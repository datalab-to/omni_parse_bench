"""`table_shape`: the loader, and a verdict on the table that holds the anchors
(docs/scoring/table_shape.md)."""

from hypothesis import example, given, settings
from hypothesis import strategies as st

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import table_shape as ts
from omni_parse_bench.scorers.unit_tests import tests as gold

GRID = "<table><tr><td>a</td><td>b</td><td>c</td></tr><tr><td>d</td><td>e</td><td>f</td></tr></table>"


def text(x, k=0):
    return {"text": x, "max_diffs": k}


def loaded(args, settings=None):
    rec = {
        "id": "p-ts-0",
        "test_type": "table_shape",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return gold.parse("p", {"tests": [rec]})[0]


def test_the_loader_takes_anchors_and_two_ranges():
    t = loaded({"anchors": [text("a"), text("f")], "cols": {"value": [2, 3]}, "rows": {"value": [1, 2]}})
    assert t.params == ts.TableShape(("a", "f"), (2, 3), (1, 2), 0)
    t = loaded(
        {
            "anchors": [text("Total due", 1), text("Year ended", 1)],
            "cols": {"value": [3, 3]},
            "rows": {"value": [2, 2]},
        }
    )
    assert t.params.max_diffs == 1




def shape(html, anchors=("a", "f"), cols=(3, 3), rows=(2, 2), k=0):
    return ts.table_shape(ts.TableShape(anchors, cols, rows, k), views.html(html))


def test_the_table_with_most_anchors_is_judged_and_the_reason_says_what_is_off():
    assert shape(GRID) == (True, "")
    ok, why = shape(GRID, cols=(4, 5))
    assert not ok and "3 columns, not 4 to 5" in why
    ok, why = shape(GRID, rows=(3, 4))
    assert not ok and "2 rows, not 3 to 4" in why
    assert shape(GRID, anchors=("zzz", "yyy")) == (False, "no table holds the anchors")
    assert shape("<p>a f</p>") == (False, "no table holds the anchors")


def test_an_anchor_is_a_cell_claim_with_the_budget_of_the_test():
    other = "<table><tr><td>Total due</td><td>x</td></tr><tr><td>y</td><td>z</td></tr></table>"
    grid = GRID.replace("<td>a</td>", "<td>Zebra stripes crossing</td>")
    anchors = ("Total dxe", "Zebra stripes crossing")
    # exact, only the grid holds an anchor; with one edit the other table holds one too: a tie, both judged
    assert shape(other + grid, anchors, (3, 3), (2, 2), k=0)[0]
    assert not shape(other + grid, anchors, (3, 3), (2, 2), k=1)[0]


def _uncut(t, v):
    """The verdict with every anchor counted in every table (what the guard does without stopping early)."""
    from omni_parse_bench import tables
    from omni_parse_bench.scorers.unit_tests import ops

    held = []
    for tb in tables.of(v):
        if tb.hidden or tb.figured:
            continue
        n = sum(
            any(ops.cell_matches(a, x, t.max_diffs) for x in tb.text.values())
            for a in t.anchors
        )
        held.append((n, tb))
    best = max((n for n, _ in held), default=0)
    if best == 0:
        return False
    for n, tb in held:
        if n == best and not (
            t.cols[0] <= len(tb.grid[0]) <= t.cols[1] and t.rows[0] <= len(tb.grid) <= t.rows[1]
        ):
            return False
    return True


def _small_table(cells, width):
    rows = [cells[i : i + width] for i in range(0, len(cells), width)]
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table>{body}</table>"


_SAMPLE_TABLES = [
    _small_table(["a", "b", "c", "x"], 2),
    _small_table(["a", "x"], 2),
    _small_table(["b", "c", "x", "y", "z", "w"], 3),
    _small_table(["x", "y"], 1),
    _small_table(["a", "b", "c"], 3),
]
_SHAPES = [((1, 9), (1, 9)), ((2, 2), (2, 2)), ((3, 3), (1, 2)), ((2, 3), (2, 3))]


@settings(deadline=None)
@given(
    picked=st.lists(st.sampled_from(_SAMPLE_TABLES), min_size=1, max_size=3),
    anchors=st.lists(st.sampled_from(("a", "b", "c")), min_size=2, max_size=3, unique=True).map(tuple),
    bounds=st.sampled_from(_SHAPES),
)
@example([_SAMPLE_TABLES[0], _SAMPLE_TABLES[1]], ("a", "b"), ((2, 2), (2, 2)))
@example([_SAMPLE_TABLES[4], _SAMPLE_TABLES[2]], ("a", "b", "c"), ((3, 3), (1, 2)))
def test_stopping_a_table_that_cannot_tie_the_best_never_changes_a_verdict(picked, anchors, bounds):
    """Lossless early-stop: verdict equals counting every anchor in every table
    (docs/scoring/table_shape.md)."""
    cols, rows = bounds
    spec = ts.TableShape(anchors, cols, rows)
    v = views.html("".join(picked))
    assert ts.table_shape(spec, v)[0] == _uncut(spec, v)
