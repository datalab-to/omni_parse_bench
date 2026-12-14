"""docs/scoring/principles.md is the register of the scorer's and the gold's principles. Here: every
principle has
an enforcement entry; every test, relation and lint rule an entry names exists (and a test is collected); each
lint rule of `tests/support/principles_lint.py` fails on a planted violation and the real tree holds only its
pinned debt."""

import ast
import json
import re
import subprocess
import sys
from collections import namedtuple
from functools import cache
from pathlib import Path

import pytest

from omni_parse_bench.scorers.unit_tests import schema
from support import principles_lint as L
from support.paths import ROOT, TESTS_DIR

DOC = ROOT / "docs" / "scoring" / "principles.md"
sys.path[:0] = [str(TESTS_DIR / "scoring_probes")]

FIELDS = ("Statement", "Scope", "Why", "Source", "Enforcement")
PENDING_FIELDS = ("Status", "Enforcement")


@cache
def principles() -> dict[int, dict]:
    """{n: {"title", "text", "fields": {name: text}, "items": [backticked items of the enforcement]}}."""
    out = {}
    parts = re.split(r"^### P(\d+)\. (.*)$", DOC.read_text(encoding="utf-8"), flags=re.M)
    for n, title, body in zip(parts[1::3], parts[2::3], parts[3::3], strict=True):
        body = re.split(r"^## ", body, flags=re.M)[0]
        fields = {
            m[1]: m[2].strip() for m in re.finditer(r"- \*\*(\w+)\.\*\*(.*?)(?=\n- \*\*|\Z)", body, re.S)
        }
        out[int(n)] = {
            "title": title,
            "text": body,
            "fields": fields,
            "items": re.findall(r"`([^`\n]+)`", fields.get("Enforcement", "")),
        }
    return out


def named_tests_in(items):
    return [i for i in items if "::" in i]


def relations_of(items):
    return [i for i in items if re.fullmatch(r"M\d+[a-z]?", i)]


def lints_of(items):
    return [i.split(":", 1)[1] for i in items if i.startswith("lint:")]


# ------------------------------------------------------------------------------------------- the register
def test_the_register_numbers_its_principles_one_to_n_without_a_gap():
    got = sorted(principles())
    assert got and got == list(range(1, len(got) + 1))


@pytest.mark.parametrize("n", sorted(principles()))
def test_every_principle_has_its_fields_and_an_enforcement_entry(n):
    p = principles()[n]
    pending = "Status" in p["fields"] and "PENDING" in p["fields"]["Status"]
    for f in PENDING_FIELDS if pending else FIELDS:
        assert p["fields"].get(f), f"P{n} has no {f}"
    enf = p["fields"]["Enforcement"]
    assert p["items"] or "MISSING" in enf or "PENDING" in enf, (
        f"P{n} names no test, relation or lint and does not say MISSING"
    )
    if not pending:
        # a rule's source is the spec or the law it comes from: a link to a page, a backticked case
        # or law, or "doc only"
        assert re.search(r"\]\(|`[^`]+`|doc only", p["fields"]["Source"]), (
            f"P{n} names no spec section, law or case as its source"
        )


PENDING_ENFORCEMENT: set[int] = (
    set()
)  # principles whose enforcement is not complete (strict xfail: it flips when it is)


@pytest.mark.parametrize(
    "n",
    [
        pytest.param(
            n,
            marks=pytest.mark.xfail(
                reason="the principle's wording is pending or its enforcement is not complete", strict=True
            ),
        )
        if n in PENDING_ENFORCEMENT
        else n
        for n in sorted(principles())
    ],
)
def test_no_principle_lacks_its_enforcement(n):
    enf = principles()[n]["fields"]["Enforcement"]
    assert "MISSING" not in enf and "PENDING" not in enf, (
        f"P{n} ({principles()[n]['title']}) is {'MISSING' if 'MISSING' in enf else 'PENDING'}: {enf[-300:]}"
    )


# ---------------------------------------------------------------------------- P16: every fold op has a class
# one letter or mark drawn in two forms (encoding, width, ligature, regional form, a compat glyph)
SAME = "same-mark"
LAYOUT = "layout"  # what is not text: invisible, wrap, marks, leaders, boxes, bullets, white space
TOKEN = (
    "token"  # a reader rule that cuts the page into tokens, quantities and windows; it folds nothing written
)
FOLD_CLASS = {
    "nfc": SAME,
    "primes": SAME,
    "nfkc": SAME,
    "wingdings": SAME,
    "chillu": SAME,
    "arabic_joining": SAME,
    "invisible": LAYOUT,
    "boxes": LAYOUT,
    "bullets": LAYOUT,
    "leaders": LAYOUT,
    "typography": SAME,
    "ellipsis_cjk": SAME,
    "middot": SAME,
    "aliases": SAME,
    "whitespace": LAYOUT,
    "nfkc_again": SAME,
}
RULE_CLASS = {
    "visibility": LAYOUT,
    "alt_text_out": LAYOUT,
    "bullet_free": LAYOUT,
    "mark_space": LAYOUT,
    "comb_runs": LAYOUT,
    "wrap_flat": LAYOUT,
    "text_fold": SAME,
    "dash_signs": SAME,
    "fullwidth_marks": SAME,
    "stray_lt": TOKEN,
    "cell_windows": TOKEN,
    "row_windows": TOKEN,
    "tokens": TOKEN,
    "sup_exponent": TOKEN,
    "separator_dash": TOKEN,
    "window_edges": TOKEN,
    "leading_dot": TOKEN,
    "math_spans": TOKEN,
    "math_across_markup": TOKEN,
    "quantity_spec": TOKEN,
    "qty_spaced_suffix": TOKEN,
    "qty_suffix_across_sup": TOKEN,
    "space_charged": TOKEN,
    "unit_after_number": TOKEN,
    "unit_exponent_dash": TOKEN,
    "caret_exponent": TOKEN,
}


def test_every_fold_op_and_reader_rule_carries_a_principle_class():
    """P16: an op of `fold.FOLD` or a rule of `reader.RULES` with no class is a hit, and so is a
    class for none."""
    from omni_parse_bench.reading import fold, reader

    ops, rules = {o.name for o in fold.FOLD}, set(reader.RULES)
    assert not (new := sorted(ops - set(FOLD_CLASS))), f"fold ops with no class (same-mark or layout): {new}"
    assert not (gone := sorted(set(FOLD_CLASS) - ops)), f"classes for fold ops that do not exist: {gone}"
    assert not (new := sorted(rules - set(RULE_CLASS))), f"reader rules with no class: {new}"
    assert not (gone := sorted(set(RULE_CLASS) - rules)), (
        f"classes for reader rules that do not exist: {gone}"
    )
    assert set(FOLD_CLASS.values()) <= {SAME, LAYOUT} and set(RULE_CLASS.values()) <= {SAME, LAYOUT, TOKEN}


def test_an_op_with_no_class_fails_the_registry(monkeypatch):
    from omni_parse_bench.reading import fold

    extra = fold.FoldOp(fold.ID_TEXT, "rot13", lambda s: s, False, "a planted private fold")
    monkeypatch.setattr(fold, "FOLD", (*fold.FOLD, extra))
    with pytest.raises(AssertionError, match="rot13"):
        test_every_fold_op_and_reader_rule_carries_a_principle_class()


# ----------------------------------------------------------------------------------- the entries are real
@cache
def _defs(path: str) -> dict[str, int]:
    f = ROOT / path
    assert f.exists(), f"{path}: no such file"
    tree = ast.parse(f.read_text(encoding="utf-8"))
    return {n.name: n.lineno for n in tree.body if isinstance(n, ast.FunctionDef)}


def _named_tests():
    return sorted({t for p in principles().values() for t in named_tests_in(p["items"])})


def test_every_named_test_exists_in_a_test_file():
    bad = []
    for t in _named_tests():
        path, _, name = t.partition("::")
        if not (path.startswith("tests/") and Path(path).name.startswith("test_") and path.endswith(".py")):
            bad.append(f"{t}: not a test file")
        elif name not in _defs(path) or not name.startswith("test_"):
            bad.append(f"{t}: no such test function")
    assert not bad, bad


def test_every_named_test_is_collected():
    files = sorted({t.partition("::")[0] for t in _named_tests()})
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *files],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=900,
    )
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    ids = {re.sub(r"\[.*\]$", "", line) for line in run.stdout.splitlines() if "::" in line}
    assert not (gone := [t for t in _named_tests() if t not in ids]), f"named but not collected: {gone}"


@cache
def _labels() -> set[str]:
    """The relation labels the certificate states and the tests carry in a docstring (`[M530]`)."""
    cert = set(
        re.findall(
            r"^\| (M\d+[a-z]?) \|",
            (TESTS_DIR / "metamorphic" / "CERTIFICATE.md").read_text(encoding="utf-8"),
            re.M,
        )
    )
    carried = set()
    for f in (TESTS_DIR / "metamorphic").glob("test_*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and (d := ast.get_docstring(node)):
                for m in re.finditer(r"\[(M\d+[a-z]?(?:, M\d+[a-z]?)*)\]", " ".join(d.split())):
                    carried.update(m[1].split(", "))
    return cert & carried


def test_every_named_relation_is_in_the_certificate_and_stated_by_a_test():
    named = {r for p in principles().values() for r in relations_of(p["items"])}
    assert not (gone := sorted(named - _labels())), f"relations that are not stated by a test: {gone}"


def test_every_named_lint_rule_exists_and_has_a_planted_violation_test():
    rules = {r for p in principles().values() for r in lints_of(p["items"])}
    assert rules == set(PLANTED), f"named {sorted(rules)}, planted {sorted(PLANTED)}"
    here = globals()
    for rule, name in PLANTED.items():
        assert name in here, f"{rule}: no test {name}"


# ------------------------------------------------------------------------------------- the lint on a plant
def sources(**files):
    return {k.replace("__", "/").replace("_py", ".py"): v for k, v in files.items()}


def test_the_predicate_home_rule_fails_on_a_planted_second_definition():
    for what, src in {
        "struck": "import re\n_STRUCK = re.compile('<s>')\n",
        "struck-def": "def is_struck(t):\n    return t.cls == 'x'\n",
        "struck-overlay": "OVERLAY = '\\u0335\\u0336'\n",
        "leader": "def _leader_run(s):\n    return s\n",
        "mark": "MARKS = frozenset('†‡*§¶')\n",
        "wrap": "def block_wrap(t):\n    return False\n",
        "comb": "def split_comb(s):\n    return s\n",
        "look-alike": "ALIASES = {}\n",
    }.items():
        found = L.predicate_home({"scorers/unit_tests/new.py": src})
        assert found and found[0].rule == "predicate-home", what
        assert L.predicate_home({"chain/new.py": src}) == [] == L.predicate_home({"math/new.py": src}), (
            what
        )  # homes
        assert L.predicate_home({"reading/new.py": src}) == [], what  # the home is the reader
        assert L.predicate_home({"harness/new.py": src}) == [], what  # providers are not the scorer


def test_the_predicate_home_rule_catches_the_ascii_only_line_end_hyphen_of_format_structure():
    src = 'import re\n_LINE_END_HYPHEN = re.compile(r"([A-Za-z])-[ \\t]*\\n[ \\t]*")\n'
    found = L.predicate_home({"scorers/unit_tests/format_structure.py": src})
    assert [(h.rule, h.what) for h in found] == [("predicate-home", "wrap: _LINE_END_HYPHEN")]


def test_the_predicate_home_rule_catches_a_dash_class_and_a_math_span_regex_outside_the_reader():
    dashes = 'import re\n_WRAP_DASHES = re.compile("[-\\u2010\\u2011]")\n'
    span = 'import re\n_MATH_SPAN = re.compile(r"\\$\\$.+?\\$\\$|\\\\\\(.+?\\\\\\)")\n'
    found = L.predicate_home({"scorers/unit_tests/format_structure.py": dashes})
    assert [h.what.split(":")[1] for h in found] == [" _WRAP_DASHES"]  # a wrap or a dash class: one hit
    assert [h.what for h in L.predicate_home({"scorers/unit_tests/no_invented.py": span})] == [
        "math-span: _MATH_SPAN"
    ]
    assert (
        L.predicate_home({"chain/new.py": dashes.replace("_WRAP_DASHES", "_DASHES")}) == []
    )  # the chain is a home
    assert L.predicate_home({"reading/new.py": span}) == []


def test_the_normalizer_rule_fails_on_a_planted_normalizer_outside_the_reader_and_the_chain():
    for src in (
        "def f(s):\n    return s.casefold()\n",
        "import unicodedata\ndef f(s):\n    return unicodedata.normalize('NFKC', s)\n",
        "def f(s):\n    return s.translate({1: 2})\n",
        "def f(s):\n    return s.lower()\n",
    ):
        assert L.normalizer_home({"scorers/unit_tests/new.py": src})[0].rule == "normalizer-home"
        assert L.normalizer_home({"reading/new.py": src}) == [] == L.normalizer_home({"chain/new.py": src})


def test_the_numeric_rule_fails_on_a_planted_numeric_normalizer():
    for src in (
        "def f(s):\n    return float(s.replace(',', ''))\n",
        "def f(s):\n    return s.replace('.', '')\n",
        "from decimal import Decimal\ndef f(s):\n    return Decimal(s)\n",
    ):
        assert L.numeric_normalizer({"scorers/unit_tests/new.py": src})[0].rule == "numeric-normalizer"
        assert (
            L.numeric_normalizer({"reading/new.py": src}) == [] == L.numeric_normalizer({"chain/new.py": src})
        )


def test_the_threshold_rule_fails_on_a_planted_magic_cap_outside_the_home():
    assert L.named_threshold({"chain/new.py": "_MARK_CHARS = 3\n"})[0].rule == "named-threshold"
    assert L.named_threshold({"scorers/unit_tests/new.py": "STRUCK_MAX_WORDS = 2\n"})
    assert L.named_threshold({"chain/new.py": "def f(struck_len):\n    return struck_len > 20\n"})
    assert (
        L.named_threshold({"reading/new.py": "STRUCK_MAX_WORDS = 2\n"}) == []
    )  # in its home it is the named constant
    assert L.named_threshold({"chain/new.py": "def f(n):\n    return n > 20\n"}) == []  # no concept in it


def test_the_off_chain_rule_fails_on_a_planted_row_without_a_reason():
    Row = namedtuple("Row", "name point")
    rows = [Row("a", "Words"), Row("b", "off chain (x)"), Row("c", "off chain (y)")]
    good = {"b": schema.MATH, "c": schema.STRUCTURE}
    assert L.off_chain_without_reason(rows, good, schema.REASONS) == []
    assert [
        h.what.split(":")[0] for h in L.off_chain_without_reason(rows, {"b": schema.MATH}, schema.REASONS)
    ] == ["c"]
    assert L.off_chain_without_reason(rows, {**good, "c": "because"}, schema.REASONS)
    assert L.off_chain_without_reason(
        rows, {**good, "a": schema.MATH}, schema.REASONS
    )  # on the chain with a reason
    assert L.off_chain_without_reason(rows, {**good, "z": schema.MATH}, schema.REASONS)  # a reason for no row


def test_the_case_rule_fails_on_a_planted_case_with_no_relation():
    cross = {"M1": ["covered-case"]}
    assert L.case_without_relation(["old", "covered-case"], ["old"], cross) == []
    assert [h.what for h in L.case_without_relation(["old", "new-case", "covered-case"], ["old"], cross)] == [
        "new-case"
    ]


def test_the_monotone_rule_fails_on_a_planted_deviation():
    cert = "".join(f"| {m} | x |\n" for m in L.MONOTONE)
    assert L.monotone_relations_hold({}, cert) == []
    assert L.monotone_relations_hold({"M3": {}}, cert)
    assert L.monotone_relations_hold({}, cert.replace("| M25b |", "| M25c |"))


def test_the_skip_rule_fails_on_a_planted_skip_without_a_reason():
    bad = (
        "import pytest\n@pytest.mark.skip\ndef t(): pass\n",
        "import pytest\n@pytest.mark.skip()\ndef t(): pass\n",
        "import pytest\n@pytest.mark.xfail(strict=True)\ndef t(): pass\n",
        "import pytest\n@pytest.mark.skipif(True)\ndef t(): pass\n",
        "import pytest\ndef t():\n    pytest.skip()\n",
    )
    for src in bad:
        found = L.skip_without_reason({"t.py": src})  # a bare `@pytest.mark.skip` is read too
        assert found and found[0].rule == "skip-without-reason", src
    ok = (
        "import pytest\n@pytest.mark.skip(reason='r')\ndef t(): pass\n",
        "import pytest\n@pytest.mark.skipif(True, reason='r')\ndef t(): pass\n",
        "import pytest\ndef t():\n    pytest.skip('r')\n",
    )
    for src in ok:
        assert L.skip_without_reason({"t.py": src}) == []


# ------------------------------------------------------------------------------- P3: claims never fork
# (gold, the page's way of writing it): a fold, a wrap, a mark, a struck run, a comb, a leader, a
# case
FORKS = [
    ("Related work here", "Related<sup>1</sup> work here"),
    ("Introduction to methods", "Introduc- tion to methods"),
    ("Total due now", "Total <s>x</s>due now"),
    ("كيف كتاب", "کیف کتاب"),
    ("Name 18505 end", "Name 1 8 5 0 5 end"),
    ("Total due 5", "Total due ........ 5"),
    ("Smith and Jones", "SMITH AND JONES"),
    ("Total 45% due", "Total 45 % due"),
    ("Smith and Jones", "Smith and Smith"),  # a claim not on the page: every type agrees on no
]


@pytest.mark.parametrize(("gold", "page"), FORKS)
def test_present_repeat_and_order_agree_on_one_text(gold, page):
    """P3: `present` finds the text, `repeat` of one finds one copy, and `order` of its first and
    last words (read
    on the same page) agrees; no type gives its own verdict on one text."""
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import runners, tests as parse

    def mk(kind, args):
        t = {
            "id": "a",
            "test_type": kind,
            "output_type": "html",
            "derivation": "authored",
            "tags": [],
            "args": args,
            "settings": {},
        }
        return parse.parse("p", {"tests": [t]})[0].params

    def run(kind, params):
        return runners.run(kind, params, views.html(f"<p>{page}</p>"))[0]

    def a(s):
        return {"text": s, "max_diffs": 0}

    words = gold.split()
    first, last = " ".join(words[: len(words) // 2]), " ".join(words[len(words) // 2 :])
    present = run("present", mk("present", {"content": a(gold)}))
    assert run("repeat", mk("repeat", {"content": a(gold), "count": {"value": 1}})) == present, (
        "repeat forks from present"
    )
    if present:
        assert run("order", mk("order", {"before": a(first), "after": a(last)})), (
            "present finds it, order does not"
        )


PLANTED = {
    "predicate-home": "test_the_predicate_home_rule_fails_on_a_planted_second_definition",
    "normalizer-home": "test_the_normalizer_rule_fails_on_a_planted_normalizer_outside_the_reader_and_the"
    "_chain",
    "numeric-normalizer": "test_the_numeric_rule_fails_on_a_planted_numeric_normalizer",
    "named-threshold": "test_the_threshold_rule_fails_on_a_planted_magic_cap_outside_the_home",
    "off-chain-without-reason": "test_the_off_chain_rule_fails_on_a_planted_row_without_a_reason",
    "case-without-relation": "test_the_case_rule_fails_on_a_planted_case_with_no_relation",
    "monotone-relations-hold": "test_the_monotone_rule_fails_on_a_planted_deviation",
    "skip-without-reason": "test_the_skip_rule_fails_on_a_planted_skip_without_a_reason",
    "class-home": "test_the_class_home_rule_fails_on_a_planted_second_spelling_of_a_class",
}


def test_the_class_home_rule_fails_on_a_planted_second_spelling_of_a_class():
    for what, src in {
        "two members of a class in a literal": 'SIGNS_AGAIN = "−±"\n',
        "a regex class of a class": 'import re\nX = re.compile("[−\\\\-]")\n',
        "a bare set of ASCII members of an ASCII class": 'X = "-+"\n',
        "a membership test of one non-ASCII member": 'def f(c):\n    return c in "−"\n',
        "a regex class of one non-ASCII member": 'import re\nX = re.compile("[†]")\n',
        "a spelled escape": 'X = "\\u2212\\u00b1"\n',
    }.items():
        found = L.class_home({"scorers/unit_tests/new.py": src})
        assert found and found[0].rule == "class-home", what
        assert L.class_home({"chain/new.py": src}), f"{what}: the chain is no home of a class"
        assert L.class_home({"reading/classes.py": src}) == [], what  # the one home
        assert L.class_home({"harness/new.py": src}) == [], what  # providers are not the scorer
    assert (
        L.class_home(
            {"chain/new.py": 'from omni_parse_bench.reading.classes import SIGNS\nX = f"[{SIGNS}]"\n'}
        )
        == []
    )
    assert L.class_home({"chain/new.py": 'X = "a, b."\n'}) == []  # ordinary prose spells no class


def test_the_package_spells_no_symbol_class_outside_its_home():
    hits = L.class_home(L.read_tree(L.PKG, "**/*.py"))
    assert not hits, "\n".join(f"{h.path}:{h.line}: {h.what}" for h in hits)


def test_the_package_holds_no_second_definitions_normalizers_or_caps():
    src = L.read_tree(L.PKG, "**/*.py")
    hits = [
        h
        for rule in (L.predicate_home, L.normalizer_home, L.numeric_normalizer, L.named_threshold)
        for h in rule(src)
    ]
    assert not hits, "\n".join(f"{h.rule}: {h.path}:{h.line}: {h.what}" for h in hits)


def test_every_schema_row_is_on_the_chain_or_has_a_listed_reason():
    assert L.off_chain_without_reason(schema.ROWS, schema.OFF_CHAIN, schema.REASONS) == []


def test_every_case_written_after_the_baseline_has_a_relation():
    import render

    labels = [c.label for tables, _ in render.load().values() for t in tables for c in t.cases]
    baseline = (TESTS_DIR / "support" / "case_baseline.txt").read_text(encoding="utf-8").split()
    open_rows = [
        ln.split()[0]
        for ln in (TESTS_DIR / "support" / "case_open.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    cross = json.loads((TESTS_DIR / "metamorphic" / "relation_cases.json").read_text(encoding="utf-8"))
    covered = {c for v in cross.values() for c in v}
    assert not (done := [c for c in open_rows if c in covered or c not in labels]), (
        f"a relation now covers these (or the row is gone): remove them from tests/support/case_open.txt: "
        f"{done}"
    )
    assert not (bad := L.case_without_relation(labels, [*baseline, *open_rows], cross)), (
        f"a case row needs a relation that lists it in tests/metamorphic/relation_cases.json: "
        f"{[h.what for h in bad]}"
    )


def test_the_monotonicity_relations_hold_and_are_in_the_certificate():
    deviations = json.loads((TESTS_DIR / "metamorphic" / "known_deviations.json").read_text(encoding="utf-8"))
    cert = (TESTS_DIR / "metamorphic" / "CERTIFICATE.md").read_text(encoding="utf-8")
    assert L.monotone_relations_hold(deviations, cert) == []


def test_no_test_is_skipped_or_expected_to_fail_without_a_reason():
    hits = L.skip_without_reason(L.read_tree(TESTS_DIR, "**/*.py"))
    assert not hits, [tuple(h) for h in hits]


def test_the_normalizer_rule_catches_a_local_label_fold_like_blank_fields():
    src = (
        "import re\n\n\ndef fold(text):\n    return \" \".join(re.sub(r'[\\W_]+', ' ', "
        "text.casefold()).split())\n"
    )
    found = L.normalizer_home({"scorers/unit_tests/blank_fields.py": src})
    assert sorted(h.what for h in found) == ["casefold", "def fold"]
    assert L.normalizer_home({"reading/x.py": src}) == [] == L.normalizer_home({"chain/x.py": src})
