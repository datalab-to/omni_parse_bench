"""The registry behind CERTIFICATE.md, the tests the relations run on, and the helpers several files use."""

from omni_parse_bench.scorers.unit_tests import layout_format

import hashlib
import html
import inspect
import json
import os
import re
import unicodedata
import types
from pathlib import Path

import pytest
from support.answers import answer
from support.answers import LIVE, TESTS
from support import shard

from omni_parse_bench import data
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners

from omni_parse_bench.scorers.unit_tests import no_invented
from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims

if os.environ.get("OPB_DATASET") and not LIVE:
    raise RuntimeError(f"OPB_DATASET={os.environ['OPB_DATASET']!r} holds no dataset (no manifest)")

# ------------------------------------------------------------------------------------------- registry

HOLDS = "HOLDS"
INTENDED = "DEVIATES (intended, documented)"
LIMITATION = "DEVIATES (known limitation)"
BUG = "DEVIATES (bug)"
# The same statuses as known_deviations.json writes them.
pool_shard = shard.pool_shard  # the slow real-pool loops of several files
sharded = shard.sharded

DEVIATION_STATUS = {INTENDED: "intended and documented", LIMITATION: "known limitation", BUG: "bug"}

DEVIATIONS = json.loads((Path(__file__).parent / "known_deviations.json").read_text())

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
    skip = pytest.mark.skipif(not LIVE, reason="needs the dataset: set OPB_DATASET to its root")
    return lambda fn: _register(skip(fn), "real", over=over, note=note)


def deviation(label: str):
    """The strict xfail of a relation the scorer does not keep: it must fail, by an assertion."""
    return pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason=f"{DEVIATIONS[label]['description']} See known_deviations.json, {label}.",
    )


def known_ids(label: str) -> set[str]:
    """The real ids listed as deviating for one relation in known_deviations.json (none when it holds)."""
    return set(DEVIATIONS.get(label, {}).get("real_ids", []))


# ---------------------------------------------------------------------------------------- the tests


def is_exact(p) -> bool:
    """Whether a test's params ask for `exact_case` (only a `present` text arg can)."""
    content = p.content if isinstance(p, text_claims.Present) else None
    return isinstance(content, text_claims.Text) and content.exact_case


def of(*kinds):
    # Note: the relations that say case does not matter (M2a, M2e, M3, M7, M13a, M14, M15a/b, ...) draw their
    # tests here, and a test that sets `exact_case` is left out of every one of them (`exact_case_tests`
    # holds them): `passes` refuses such a test too, so that case-insensitivity cannot be weakened by one.
    return [t for t in TESTS if isinstance(t.params, kinds) and not is_exact(t.params)]


def exact_case_tests():
    """The loaded tests whose text arg sets `exact_case` (the fixtures hold two; M29 runs them)."""
    return [t for t in TESTS if is_exact(t.params)]


TEXT = [t for t in of(text_claims.Present) if isinstance(t.params.content, text_claims.Text)]
NUMBER = [t for t in of(text_claims.Present) if isinstance(t.params.content, text_claims.Number)]
ORDER = of(text_claims.Order)
REPEAT = [t for t in of(repeat.Repeat) if isinstance(t.params.content, text_claims.Text)]
REPEAT_NUMBER = [t for t in of(repeat.Repeat) if isinstance(t.params.content, text_claims.Number)]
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
    assert _tests, f"no {_name} tests: check tests/fixtures/invariants/ or OPB_DATASET"


def text_strings(p) -> list[str]:
    """The text strings a test compares, in the order an id's `#n` counts them from 0: a present test's text;
    an order test's `before`, `after`; a repeat test's text; a table_cell test's cell, headings, section, row
    groups and relations. A number, latex or layout_kind test has none."""
    if isinstance(p, text_claims.Present):
        return [p.content.text] if isinstance(p.content, text_claims.Text) else []
    if isinstance(p, text_claims.Order):
        return [p.before, p.after]
    if isinstance(p, repeat.Repeat):
        return [p.content.text] if isinstance(p.content, text_claims.Text) else []
    if isinstance(p, table_cells.TableCell):
        section = [p.section] if p.section else []
        return [p.cell, *p.headings, *section, *p.row_groups, *p.relations.values()]
    return []


ORDER_DIGIT = [t for t in ORDER if any(c.isdigit() for x in text_strings(t.params) for c in x)]
CELL_DIGIT = [t for t in CELL if any(c.isdigit() for x in text_strings(t.params) for c in x)]


# Each population a check over every real test runs over, and its size in the published dataset.
DATASET_REVISION = "d70182b9f901d1660a27e60bf6be6d6e6ea83013"
# The sha256 of that revision's manifest.parquet (the Hugging Face file's LFS sha256). `--run` and
# test_certificate.py check it when OPB_DATASET is set. It pins the list of pages, not the gold files.
MANIFEST_SHA256 = "fb8ee996fb07c01ae491ee18a60188acf60ca92d1458ad6b1ccc145f33ea5507"
# test_certificate.py checks these sizes against the dataset when OPB_DATASET is set.
# The loaded tests examples are drawn from: how many the fixtures hold (CI) and the dataset (checked by
# test_certificate.py, the fixtures always and the dataset when OPB_DATASET is set).
POOLS = {
    "text, order, table_cell": ("text, order and table_cell tests", 10, 70_727),
    "repeat": ("repeat tests with text", 1, 8_241),
    "repeat number": ("repeat tests with a number", 6, 2_098),
    "text, number": ("text and number tests", 7, 46_350),
    "layout": ("layout_kind tests", 3, 12_110),
    "number": ("number tests", 2, 13_803),
    "digit-edged text, repeat": ("text and repeat tests with a digit at an end", 2, 5_200),
    "exact text": ("text tests with max_diffs 0", 4, 30_687),
    "text, order, repeat, table_cell": ("text, order, repeat and table_cell tests", 11, 78_968),
    "batch": ("text, number, order, repeat and table_cell tests", 19, 94_869),
    "latex": ("equation tests (present with a latex arg)", 3, 6_365),
    "order digit": ("order tests with a digit", 1, 5_942),
    "table_cell digit": ("table_cell tests with a digit", 4, 20_817),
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
    "number": ("real number tests", 13_803),
    "order": ("real order tests", 13_832),
    "exact text": ("real text tests with max_diffs 0", 30_687),
    "digit-edged text": ("real text tests with an ASCII string starting or ending with a digit", 4_423),
    "digit-edged repeat": ("real repeat tests with an ASCII string starting or ending with a digit", 777),
    "digit-edged order": ("real order tests with an ASCII string starting or ending with a digit", 1_531),
    "text strings": ("text strings of the real text, order, repeat and table_cell tests", 153_052),
    "text tests": ("real text, order, repeat and table_cell tests", 78_968),
    "latex tests": ("real equation tests (present with a latex arg)", 6_365),
    "fuzzy numbered text": ("real text tests with edits to spend and a digit", 286),
    "numbered text": ("real text tests with a digit", 9_048),
    "table sides": ("real table_cell tests with an up, down, left or right neighbor unlike the cell", 2_071),
    "table tests": ("real table_cell tests", 24_348),
    "present tests": ("real present tests (text, number and equation)", 57_764),
    "no_invented_text tests": ("real no_invented_text tests", 542),
    "repeat number": ("real repeat tests over a number", 2_098),
    "verbatim tests": ("real verbatim tests", 6_271),
    "heading tests": ("real heading_levels tests", 220),
    "list tests": ("real list_markers tests (none in the published dataset yet)", 0),
    "table-shape tests": ("real max_tables, empty_cell_ratio and no_block_in_cell tests", 2_127),
    "present text tests": ("real present tests with a text arg that are not absent", 36_623),
    "all tests": ("real tests of every type", 140_965),
    "all-claim tests": ("real verbatim and blank_field tests", 6_608),
    "repeat tests of one": ("real repeat tests with a text and a count of one", 1_011),
    "fraction text": ("real text, order, repeat and table_cell tests with a vulgar fraction", 148),
}

# --------------------------------------------------------------------------------------------- helpers


def manifest_sha256(dataset: str | Path) -> str:
    """The sha256 of a dataset folder's manifest file."""
    return hashlib.sha256((Path(dataset) / data.MANIFEST).read_bytes()).hexdigest()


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
    """Whether a string holds letters of a unit whose case is part of its spelling, so that another case is
    another quantity (docs/scoring/chain.md, "Units are exact, letter by letter"; `30AB` is not `30ab`).
    These are letters after a number, a degree sign or a unit operator (`/`, `·`) that the fold binds to a
    unit only when exactly one member of the unit table U has their case fold and no reserved form does
    (`775 nm` is `775 NM`, but `b`/`B`, `s`/`S` and `ft`/`fT` have two members, and `A` and `N` are reserved
    forms), and letters that carry a raised exponent (`m²`, `K⁻¹`), which are exact at every level."""
    from omni_parse_bench.reading.reader import qtyscan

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
    Latin letter (`μm`, `εp`). Inside such a word the capital reads as the Latin letter (M268), so the capital
    `ΜM` is `MM` while the lowercase `μm` stays Greek: a case change is another word there."""
    return any(
        any(ch.upper() in _GREEK_CAPITAL_LOOKALIKES for ch in w) and re.search("[A-Za-z]", w)
        for w in re.findall(r"[^\W\d_]+", x)
    )
