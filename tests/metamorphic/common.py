"""The relation registry, the tests the relations run on, and the helpers several files use."""

import html
import inspect
import re
import types
from pathlib import Path

import unicodedata2 as unicodedata
from support import schema_form, shard
from support.answers import TESTS, answer

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import layout as layout_format
from omni_parse_bench.scorers.unit_tests import no_invented, repeat, runners, schema, table_cells, text_claims

# ------------------------------------------------------------------------------------------- registry

HOLDS = "HOLDS"
pool_shard = shard.pool_shard  # the slow real-pool loops of several files
sharded = shard.sharded

RELATIONS: dict[str, dict] = {}  # label -> its promise, its status and the test that states it
CHECKS: list[dict] = []  # every registered test function, in the order the files define them


def _register(
    fn,
    role: str,
    status: str | None = None,
    over: str | None = None,
    note: str | None = None,
    pool: str | None = None,
    case_of: dict[str, dict] | None = None,
):
    """Reads the docstring: '<promise> [<labels>]', then a line 'Why it matters for a score: ...'."""
    first, why, _ = inspect.cleandoc(fn.__doc__).partition("\nWhy it matters for a score: ")
    found = re.fullmatch(r"(.*\S) \[(M\d+[a-z]?(?:, M\d+[a-z]?)*)\]", " ".join(first.split()))
    assert found and why, f"{fn.__name__}: the docstring opens '<promise> [M1a]', then 'Why it matters ...'"
    promise, labels = found[1], found[2].split(", ")
    CHECKS.append(
        {
            "fn": fn,
            "role": role,
            "labels": labels,
            "over": over,
            "note": note,
            "pool": pool,
            "case_of": case_of or {},
        }
    )
    if role == "relation":
        assert len(labels) == 1 and labels[0] not in RELATIONS, f"{fn.__name__}: one new label per relation"
        RELATIONS[labels[0]] = {"promise": promise, "status": status, "fn": fn}
    return fn


def relation(status: str, domain: str | None = None, pool: str | None = None):
    """Registers the test that states a relation: its docstring opens with the promise and its label.
    `domain` describes its input space in words ('12 combinations: ...'); `pool` (a key of POOLS) names the
    loaded tests its examples are drawn from. Both are shown in the certificate."""
    return lambda fn: _register(fn, "relation", status=status, note=domain, pool=pool)


def more_evidence(pool: str | None = None, case_of: dict[str, dict] | None = None):
    """Registers a further test of the relations its docstring labels (fixed cases, or the loaded tests).
    `case_of` maps a label to the parametrize values of the items that test it, when not every item does
    ({"M13a": {"kind": "present"}}); the certificate counts only those items for that label."""
    return lambda fn: _register(fn, "more", pool=pool, case_of=case_of)


def every_real_test(over: str | dict[str, str], note: str | None = None):
    """Registers a check over every real test in `over` (a key of REAL, or one per label); it needs the
    dataset. `note` is shown in the certificate beside the count."""
    return lambda fn: _register(fn, "real", over=over, note=note)


# ---------------------------------------------------------------------------------------- the tests


def is_exact(p) -> bool:
    """Whether a test's params ask for `exact_case` (only a `present` text arg can)."""
    content = p.content if isinstance(p, schema.Present) else None
    return isinstance(content, schema.Text) and content.exact_case


def of(*kinds):
    # Note: the relations that say case does not matter (M2a, M2e, M3, M7, M13a, M14, M15a/b, ...) draw their
    # tests here, and a test that sets `exact_case` is left out of every one of them (`exact_case_tests`
    # holds them): `passes` refuses such a test too, so that case-insensitivity cannot be weakened by one.
    return [t for t in TESTS if isinstance(t.params, kinds) and not is_exact(t.params)]


def exact_case_tests():
    """The loaded tests whose text arg sets `exact_case` (the fixtures hold two; M29 runs them)."""
    return [t for t in TESTS if is_exact(t.params)]


def _is_number_preset(t) -> bool:
    """Whether `t` was authored as a `number` arg (expanded by the loader to exact `Text`)."""
    c = t.args.get("content") if isinstance(t.args, dict) else None
    return isinstance(c, dict) and "number" in c


TEXT = [
    t
    for t in of(schema.Present)
    if isinstance(t.params.content, schema.Text) and not _is_number_preset(t)
]
NUMBER = [t for t in of(schema.Present) if _is_number_preset(t)]
ORDER = of(text_claims.Order)
REPEAT = [
    t
    for t in of(repeat.Repeat)
    if isinstance(t.params.content, schema.Text) and not _is_number_preset(t)
]
REPEAT_NUMBER = [t for t in of(repeat.Repeat) if _is_number_preset(t)]
CELL, LAYOUT = of(table_cells.TableCell), of(layout_format.LayoutKind)

NO_INVENTED = [t for t in TESTS if isinstance(t.params, no_invented.NoInventedText)]  # none in the fixtures

for _name, _tests in [
    ("text", TEXT),
    ("number", NUMBER),
    ("order", ORDER),
    ("repeat", REPEAT),
    ("table_cell", CELL),
    ("layout_kind", LAYOUT),
]:
    assert _tests, f"no {_name} tests: check tests/data/fixtures/invariants/ or OPB_DATASET"


def text_strings(p) -> list[str]:
    """The text strings a test compares, in the order an id's `#n` counts them from 0: a present test's text;
    an order test's `before`, `after`; a repeat test's text; a table_cell test's cell, headings, section, row
    groups and relations. A number, latex or layout_kind test has none."""
    if isinstance(p, schema.Present):
        return [p.content.text] if isinstance(p.content, schema.Text) else []
    if isinstance(p, text_claims.Order):
        return [p.before, p.after]
    if isinstance(p, repeat.Repeat):
        return [p.content.text] if isinstance(p.content, schema.Text) else []
    if isinstance(p, table_cells.TableCell):
        section = [p.section] if p.section else []
        return [p.cell, *p.headings, *section, *p.row_groups, *p.relations.values()]
    return []


ORDER_DIGIT = [t for t in ORDER if any(c.isdigit() for x in text_strings(t.params) for c in x)]
CELL_DIGIT = [t for t in CELL if any(c.isdigit() for x in text_strings(t.params) for c in x)]


# The loaded test pools and their fixture sizes.
POOLS = {
    "text, order, table_cell": ("text, order and table_cell tests", 10),
    "repeat": ("repeat tests with text", 1),
    "repeat number": ("repeat tests with a number", 6),
    "text, number": ("text and number tests", 7),
    "layout": ("layout_kind tests", 3),
    "number": ("number tests", 2),
    "digit-edged text, repeat": ("text and repeat tests with a digit at an end", 2),
    "exact text": ("text tests with max_diffs 0", 4),
    "text, order, repeat, table_cell": ("text, order, repeat and table_cell tests", 11),
    "batch": ("text, number, order, repeat and table_cell tests", 19),
    "latex": ("equation tests (present with a latex arg)", 3),
    "order digit": ("order tests with a digit", 1),
    "table_cell digit": ("table_cell tests with a digit", 4),
}

# The Hypothesis tests whose input space runs out in CI before the profile's max_examples, and how many
# examples each draws there (per parametrized case; @example cases not counted). The certificate prints these
# counts; test_certificate.py counts them again.
RUN_IN_CI = {
    "test_a_footnote_mark_after_the_answer_does_not_change_a_present_verdict": 5,
    "test_a_span_starting_in_an_images_alt_text_is_read_the_same": 12,
    "test_an_equation_in_an_equivalent_form_passes_its_test": 8,
    "test_changing_one_digit_of_a_number_fails_its_test": 72,
    "test_a_digit_glued_to_a_number_fails_its_test": 40,
    "test_deleting_a_character_of_an_exact_text_fails_its_test": 4,
    "test_a_page_in_another_case_passes_every_text_test": 20,
    "test_a_digit_glued_to_a_loaded_digit_edged_test_fails_it": 10,
}

REAL = {
    "number": ("real number tests",),
    "order": ("real order tests",),
    "exact text": ("real text tests with max_diffs 0",),
    "digit-edged text": ("real text tests with an ASCII string starting or ending with a digit",),
    "digit-edged repeat": ("real repeat tests with an ASCII string starting or ending with a digit",),
    "digit-edged order": ("real order tests with an ASCII string starting or ending with a digit",),
    "text strings": ("text strings of the real text, order, repeat and table_cell tests",),
    "text tests": ("real text, order, repeat and table_cell tests",),
    "latex tests": ("real equation tests (present with a latex arg)",),
    "fuzzy numbered text": ("real text tests with edits to spend and a digit",),
    "numbered text": ("real text tests with a digit",),
    "table sides": ("real table_cell tests with an up, down, left or right neighbor unlike the cell",),
    "table tests": ("real table_cell tests",),
    "present tests": ("real present tests (text, number and equation)",),
    "no_invented_text tests": ("real no_invented_text tests",),
    "repeat number": ("real repeat tests over a number",),
    "heading tests": ("real heading_levels tests",),
    "list tests": ("real list_markers tests",),
    "table-shape tests": ("real max_tables, empty_cell_ratio and no_block_in_cell tests",),
    "present text tests": ("real present tests with a text arg that are not absent",),
    "all tests": ("real tests of every type",),
    "all-claim tests": ("real blank_field tests",),
    "repeat tests of one": ("real repeat tests with a text and a count of one",),
    "fraction text": ("real text, order, repeat and table_cell tests with a vulgar fraction",),
}

# --------------------------------------------------------------------------------------------- helpers


def escaped(s: str) -> str:
    return html.escape(s, quote=False)


def passes(params, page: str, *, exact: bool = False) -> bool:
    """Whether the HTML `page` passes a test with these params. `exact` says the params set `exact_case`: a
    relation about the folded comparison (the default) refuses params that set it, and one about
    `exact_case` refuses params that do not, so neither can run on the other's tests."""
    assert is_exact(params) == exact, f"exact_case is {is_exact(params)}, the relation expects {exact}"
    kind = next(k for k, (cls, _) in runners.TYPES.items() if isinstance(params, cls))
    return runners.TYPES[kind][1](params, views.html(page))[0]


def answer_page(params) -> str:
    """The HTML page that writes exactly what a test with these params asks for (`test_invariants.answer`)."""
    return answer(types.SimpleNamespace(params=params))["html"]


def unit_case_is_exact(x: str) -> bool:
    """Whether a string holds a unit whose letters keep their case (docs/scoring/chain.md).

    Consult the scorer's token rule so script boundaries beside a unit are read consistently, then cover
    glued units and raised exponents in the remaining spellings.
    """
    from omni_parse_bench import chain
    from omni_parse_bench.chain.cell_build.units import is_unit_token
    from omni_parse_bench.reading.reader import qtyscan

    tokens = chain.tokens_of_gold(x)
    if any(is_unit_token(tokens, i) for i in range(len(tokens))):
        return True

    # a run of one to three letters glued to the front of a number is a code and keeps its case too
    # (laws.md "A run of one to three letters glued to a number, on either side": `QH302`, `L44776`, `F₁`)
    if re.search(r"(?<![^\W\d_])[^\W\d_]{1,3}(?=[\d\u00b2\u00b3\u00b9\u2070-\u2079\u2080-\u2089])", x):
        return True

    # (a signed exponent in ASCII, `kg-1`, `min-1`, is a raised one for the chain: `kg-1` is not `KG-1`)
    for m in re.finditer(r"([^\W\d_²³¹⁰⁴-⁹⁻]+)([²³¹⁻⁰⁴-⁹^]|<sup>|(?<=[A-Za-z])[-\u2212]\d)?", x):
        before = x[: m.start(1)].rstrip(" \u00a0")
        # a vulgar fraction (`24½ m`) is a number (chain.md, "Units are exact, letter by letter")
        number_end = before[-1:].isdigit() or unicodedata.category(before[-1:] or " ") == "No"
        after_number = (before[-1:] in tuple("°/·⋅") or number_end) and (
            m.start(1) == len(before) or number_end
        )
        raised = bool(m.group(2))
        if not (after_number or raised):
            continue
        if raised or qtyscan.is_short_letter_run(m.group(1)):
            return True
    return False


def comb_case_is_open(x: str) -> bool:
    """Whether a string holds three or more single letters one space apart that read as a comb field in
    capitals and as words otherwise (`A x E`): the comb rule (`comb_runs`) reads a box as a capital or a
    digit, so upper-casing them joins them into one word (`AXE`)."""
    from omni_parse_bench.reading.reader import combs

    return bool(combs._RUN.search(x.upper())) != bool(combs._RUN.search(x.lower()))


def iso_suffix_case_is_open(x: str) -> bool:
    """No ISO currency-code dictionary under Option A2."""
    return False


_GREEK_CAPITAL_LOOKALIKES = frozenset("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ")


def greek_lookalike_case_is_open(x: str) -> bool:
    """Whether a string holds a word with a Greek letter whose capital looks like a Latin one and an ASCII
    Latin letter (`μm`, `εp`). Inside such a word the capital reads as the Latin letter, so the capital
    `ΜM` is `MM` while the lowercase `μm` stays Greek: a case change is another word there."""
    return any(
        any(ch.upper() in _GREEK_CAPITAL_LOOKALIKES for ch in w) and re.search("[A-Za-z]", w)
        for w in re.findall(r"[^\W\d_]+", x)
    )


def text_test(gold: str, max_diffs: int = 0):
    from omni_parse_bench.scorers.unit_tests import schema

    return schema.Present(schema.Text(gold, max_diffs))


def reads(gold: str, page: str, max_diffs: int = 0) -> bool:
    return passes(text_test(gold, max_diffs), f"<p>{page}</p>")


def cell_test(cell, relations=None, max_diffs=0, headings=(), section=None, row_groups=()):
    from omni_parse_bench.scorers.unit_tests import table_cells

    return table_cells.TableCell(
        cell, relations or {}, max_diffs, tuple(headings), section, tuple(row_groups)
    )


def cell_passes(t, page: str) -> bool:
    return passes(t, page)


def td(text: str, **attrs) -> str:
    return f"<td{''.join(f' {k}={v}' for k, v in attrs.items())}>{escaped(text)}</td>"


def th(text: str, **attrs) -> str:
    return f"<th{''.join(f' {k}={v}' for k, v in attrs.items())}>{escaped(text)}</th>"


def rows_html(rows: list[list[str]]) -> str:
    return "<table>" + "".join("<tr>" + "".join(r) + "</tr>" for r in rows) + "</table>"


def ru_a(s: str, max_diffs: int = 0) -> dict:
    return {"text": s, "max_diffs": max_diffs}


def ru_parse(kind: str, args: dict, settings: dict | None = None):
    from omni_parse_bench.scorers.unit_tests import tests as gold_tests

    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        **schema_form.placed(kind, args, settings),
    }
    return gold_tests.parse("p", {"tests": [t]})[0].params


def ru_verdicts(g: str, out: str, tags=lambda page: page) -> dict[str, bool]:
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import runners

    def run(kind, params, page):
        return runners.run(kind, params, views.html(tags(page)))[0]

    long_gold, long_out = (g + " . ") * 14, (out + " . ") * 14
    return {
        "present": run("present", ru_parse("present", {"content": ru_a(g)}), f"<p>{out}</p>"),
        "no_invented_text": run(
            "no_invented_text",
            ru_parse(
                "no_invented_text",
                {"content": {"text": long_gold}, "extra": [], "run": 40, "min_span": 10, "edit_rate": 10},
            ),
            f"<p>{long_out}</p>",
        ),
        "heading_levels": run(
            "heading_levels",
            ru_parse(
                "heading_levels",
                {"headings": [ru_a(g), ru_a("Second heading")]},
                {"depths": [0, 1]},
            ),
            f"<h1>{out}</h1><h2>Second heading</h2>",
        ),
        "list_markers": run(
            "list_markers",
            ru_parse("list_markers", {"items": [ru_a(g), ru_a("second item")]}),
            f"<ol><li>{out}</li><li>second item</li></ol>",
        ),
        "blank_field": run(
            "present",
            ru_parse("blank_field", {"label": ru_a(g + " :")}),
            f"<table><tr><td>{out} :</td><td></td></tr></table>",
        ),
        "table_cell": run(
            "table_cell",
            ru_parse("table_cell", {"cell": ru_a("X"), "section": ru_a(g)}),
            f"<table><tr><td colspan=2>{out}</td></tr><tr><td>X</td><td>2</td></tr></table>",
        ),
    }


def load_every_test_file() -> None:
    """Imports every relation test file, which fills the registry `RELATIONS`."""
    import importlib

    here = Path(__file__).parent
    for p in sorted(here.glob("test_*.py")):
        if not p.stem.startswith("test_gate1_"):
            importlib.import_module(f"metamorphic.{p.stem}")
    real = here.parent / "env_suites" / "dataset" / "metamorphic_real"
    for p in sorted(real.glob("test_*.py")):
        importlib.import_module(f"env_suites.dataset.metamorphic_real.{p.stem}")
