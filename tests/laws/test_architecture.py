"""Fast-tier architectural principle checks for the scorer (`omni_parse_bench`).

Enforces:
1. No person names, dates, or ruling/decision citations in scorer comments or docstrings.
2. No inline `unicodedata.category(...) == "<code>"` tests outside `reading/classes.py`.
3. No private (`_`-prefixed) symbols imported across modules in `omni_parse_bench`.
4. No function whose body only returns a constant literal.
5. No ASCII `[0-9]` digit regex in the scorer outside HTML/XML/TeX syntax parsers.
6. Scorers read no text: no regex, `unicodedata` or character-test method in `scorers/` (schema.py holds the
   metadata formats; lint.py is the gold lint and is not a scorer).
"""

from __future__ import annotations

import ast
import re
import tokenize
from pathlib import Path

import pytest
from support.private_wording import private_wording

from . import source_lint as L
from .conftest import witness_check

PKG_ROOT = Path(__file__).resolve().parents[2] / "omni_parse_bench"

# Vendored or provider-integration paths exempt from scorer-comment checks.
_COMMENT_ALLOWLIST = ("math/katex/", "math/_pykatex/", "harness/")
_PROSE_BAN_RE = re.compile(r"\b(?:ruling|decision)\b|20\d\d-\d\d", re.I)
# names of people kept outside the repository (support.private_wording)
_PRIVATE_BAN_RE = private_wording()


def _prose_ban(text: str) -> re.Match[str] | None:
    return _PROSE_BAN_RE.search(text) or (_PRIVATE_BAN_RE.search(text) if _PRIVATE_BAN_RE else None)


# Internal package boundaries exempt from cross-module underscore import checks.
_PRIVATE_IMPORT_ALLOWLIST = frozenset({"_pykatex", "_runtime", "_cache"})

# HTML/XML/TeX syntax parsers where ASCII [0-9] is part of the wire syntax (tags, entities, CSS, TeX).
_DIGIT_REGEX_ALLOWLIST = frozenset(
    {
        "chain/readings.py",
        "reading/classes.py",  # READER_CHARREF_RE HTML wire-syntax parser
        "reading/reader/htmltext.py",
        "reading/reader/htmltree.py",
        "reading/reader/rawscan.py",
        "math/tex_prepass.py",
    }
)
_INLINE_CAT_RE = re.compile(r'unicodedata2?\.category\([^)]+\)\s*[!=]=\s*["\'][A-Z][a-z]["\']')
_ASCII_DIGIT_REGEX_RE = re.compile(r"\[0-9\]")


def _scorer_py_files(*, include_harness: bool = False) -> list[Path]:
    out: list[Path] = []
    for p in sorted(PKG_ROOT.rglob("*.py")):
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel.startswith(("math/katex/", "math/_pykatex/")):
            continue
        if not include_harness and rel.startswith("harness/"):
            continue
        out.append(p)
    return out


_FORMER_SENTINELS = [chr(c) for c in range(0xFDD0, 0xFDD4)]


def test_the_reader_writes_no_in_band_sentinel_into_its_scan():
    """The reader's scan carries its runs as typed positions beside the text, never as characters that mean
    something: none of the noncharacters it once wrote (U+FDD0 to U+FDD3) stands in the package."""
    hits: list[str] = []
    for p in _scorer_py_files(include_harness=True):
        text = p.read_text(encoding="utf-8")
        for ch in _FORMER_SENTINELS:
            for form in (ch, f"\\u{ord(ch):04x}", f"\\u{ord(ch):04X}"):
                if form in text:
                    hits.append(f"{p.relative_to(PKG_ROOT).as_posix()}: U+{ord(ch):04X}")
    assert not hits, hits


def test_no_people_dates_or_rulings_in_scorer_comments():
    """Scorer comments and docstrings state propositions in plain English, never people, dates, or rulings."""
    hits: list[str] = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel.startswith(_COMMENT_ALLOWLIST):
            continue
        with p.open("rb") as fh:
            for tok in tokenize.tokenize(fh.readline):
                if tok.type == tokenize.COMMENT and _prose_ban(tok.string):
                    hits.append(f"{rel}:{tok.start[0]}: {tok.string.strip()}")
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if doc and (m := _prose_ban(doc)):
                    ln = getattr(node, "lineno", 1)
                    hits.append(f"{rel}:{ln}: docstring matches {m.group(0)!r}")
    assert not hits, "Found people/dates/rulings in scorer comments:\n" + "\n".join(hits[:20])


def test_no_inline_unicodedata_category_equality_outside_classes():
    """Inline `unicodedata.category(...) == '<code>'` checks live only in `reading/classes.py`."""
    hits: list[str] = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel == "reading/classes.py":
            continue
        for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if _INLINE_CAT_RE.search(line):
                hits.append(f"{rel}:{ln}: {line.strip()}")
    assert not hits, "Inline unicodedata.category equality outside classes.py:\n" + "\n".join(hits[:20])


def test_no_private_symbols_imported_across_modules():
    """An underscore prefix means private to its own module; cross-module imports must be public."""
    hits: list[str] = []
    for p in _scorer_py_files(include_harness=True):
        rel = p.relative_to(PKG_ROOT).as_posix()
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    name = alias.name
                    if (
                        name.startswith("_")
                        and not (name.startswith("__") and name.endswith("__"))
                        and name not in _PRIVATE_IMPORT_ALLOWLIST
                    ):
                        hits.append(f"{rel}:{node.lineno}: imports private {name!r}")
    assert not hits, "Cross-module private imports found:\n" + "\n".join(hits[:20])


def test_no_constant_only_functions_in_scorer():
    """No top-level scorer function exists solely to return a constant literal."""
    hits: list[str] = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                body = body[1:]
            if len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Constant):
                hits.append(f"{rel}:{node.lineno}: {node.name}() returns constant {body[0].value.value!r}")
    assert not hits, "Constant-only functions found:\n" + "\n".join(hits[:20])


def test_no_ascii_digit_regex_outside_syntax_parsers():
    """No `[0-9]` regex in the scorer outside HTML/XML/TeX wire-syntax parsers."""
    hits: list[str] = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel in _DIGIT_REGEX_ALLOWLIST:
            continue
        for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if _ASCII_DIGIT_REGEX_RE.search(line):
                hits.append(f"{rel}:{ln}: {line.strip()}")
    assert not hits, "ASCII [0-9] regex found outside syntax parsers:\n" + "\n".join(hits[:20])


def test_unicode_names_are_confined_to_character_classes_and_mapping_modules():
    """Unicode-name character classification has one family; mapping modules derive their tables."""
    allowed = {
        "reading/classes.py",
        "reading/fold.py",
        "reading/reader/foldmap.py",
        "reading/reader/markmap.py",
    }
    hits = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel in allowed or rel.startswith("scorers/"):
            continue  # scorer sites are being moved by the parallel scorer cleanup
        tree = ast.parse(p.read_text(encoding="utf-8"))
        modules, names = {"unicodedata"}, set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(
                    a.asname or a.name for a in node.names if a.name in ("unicodedata", "unicodedata2")
                )
            elif isinstance(node, ast.ImportFrom) and node.module in ("unicodedata", "unicodedata2"):
                names.update(a.asname or a.name for a in node.names if a.name == "name")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if (
                isinstance(f, ast.Attribute)
                and f.attr == "name"
                and isinstance(f.value, ast.Name)
                and f.value.id in modules
            ) or (isinstance(f, ast.Name) and f.id in names):
                hits.append(f"{rel}:{node.lineno}")
    assert not hits, "Unicode-name uses outside shared classes and mapping modules: " + ", ".join(hits)


# schema.py is the metadata formats (not page text); lint.py is the gold lint, which becomes its own submodule
# and is not a scorer.
_SCORER_TEXT_EXEMPT = frozenset({"scorers/unit_tests/schema.py", "scorers/unit_tests/lint.py"})
_TEXT_MODULES = frozenset({"re", "regex", "unicodedata", "unicodedata2"})
_CHAR_TESTS = frozenset(
    {
        "isalnum",
        "isalpha",
        "isdigit",
        "isdecimal",
        "isnumeric",
        "isascii",
        "isspace",
        "isupper",
        "islower",
        "casefold",
    }
)


def test_scorers_read_no_text():
    """A scorer composes the reader's tokens and the chain's match/count/seq; the grammar of a character, a
    number, a marker or a line lives in `reading/`. So no regex, no `unicodedata` and no character-test
    method (`isalnum`, `isdigit`, `isascii` ...) in `scorers/`."""
    hits: list[str] = []
    for p in sorted((PKG_ROOT / "scorers").rglob("*.py")):
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel in _SCORER_TEXT_EXEMPT:
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                hits += [
                    f"{rel}:{node.lineno}: import {a.name}" for a in node.names if a.name in _TEXT_MODULES
                ]
            elif isinstance(node, ast.ImportFrom) and node.module in _TEXT_MODULES:
                hits.append(f"{rel}:{node.lineno}: from {node.module} import ...")
            elif isinstance(node, ast.Attribute) and node.attr in _CHAR_TESTS:
                hits.append(f"{rel}:{node.lineno}: .{node.attr}")
    assert not hits, "Scorers read text:\n" + "\n".join(hits[:30])


def _charset_literal(node: ast.AST) -> bool:
    """Whether `node` is a str, or a set/frozenset/tuple/list of one-character strs, holding a character that
    is neither a letter nor a digit (a character set of page text: a symbol list, a punctuation list)."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"set", "frozenset"}
    ):
        return len(node.args) == 1 and _charset_literal(node.args[0])
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return any(not c.isalnum() for c in node.value) and len(node.value) <= 40
    if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
        items = node.elts
        return (
            bool(items)
            and all(
                isinstance(e, ast.Constant) and isinstance(e.value, str) and len(e.value) == 1 for e in items
            )
            and any(not e.value.isalnum() for e in items)
        )
    return False


def test_scorers_hold_no_character_set_literals():
    """No character set of page text in `scorers/`: a literal (or a module name bound to one) tested with `in`
    or combined with a set operation. Such a set is a character class, and lives in `reading/classes.py`."""
    hits: list[str] = []
    for p in sorted((PKG_ROOT / "scorers").rglob("*.py")):
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel in _SCORER_TEXT_EXEMPT:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        bound = {
            t.id
            for n in tree.body
            if isinstance(n, ast.Assign) and _charset_literal(n.value)
            for t in n.targets
            if isinstance(t, ast.Name)
        }

        def sets(e: ast.AST, bound=bound) -> bool:
            return _charset_literal(e) or (isinstance(e, ast.Name) and e.id in bound)

        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for op, right in zip(node.ops, node.comparators, strict=True):
                    if isinstance(op, (ast.In, ast.NotIn)) and sets(right):
                        hits.append(f"{rel}:{node.lineno}: character set tested with in")
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitOr, ast.BitAnd, ast.Sub)):
                if sets(node.left) or sets(node.right):
                    hits.append(f"{rel}:{node.lineno}: character set in a set operation")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    node.func.attr in {"strip", "lstrip", "rstrip", "translate"}
                    and node.args
                    and sets(node.args[0])
                ):
                    hits.append(f"{rel}:{node.lineno}: character set passed to .{node.func.attr}")
    assert not hits, "Scorers hold character sets:\n" + "\n".join(hits[:40])


# ------------------------------------------------------------ every fold op and reader rule has a class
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
    "sara_am": SAME,
    "arabic_joining": SAME,
    "invisible": LAYOUT,
    "boxes": LAYOUT,
    "leaders": LAYOUT,
    "typography": SAME,
    "ellipsis_cjk": SAME,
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


def test_every_fold_op_and_reader_rule_carries_a_fold_class():
    """An op of `fold.FOLD` with no class is a hit, and so is a class for none."""
    from omni_parse_bench.reading import fold

    ops = {o.name for o in fold.FOLD}
    assert not (new := sorted(ops - set(FOLD_CLASS))), f"fold ops with no class (same-mark or layout): {new}"
    assert not (gone := sorted(set(FOLD_CLASS) - ops)), f"classes for fold ops that do not exist: {gone}"
    assert set(FOLD_CLASS.values()) <= {SAME, LAYOUT} and set(RULE_CLASS.values()) <= {SAME, LAYOUT, TOKEN}


def test_an_op_with_no_class_fails_the_registry(monkeypatch):
    from omni_parse_bench.reading import fold

    extra = fold.FoldOp(fold.ID_TEXT, "rot13", lambda s: s, False, "a planted private fold")
    monkeypatch.setattr(fold, "FOLD", (*fold.FOLD, extra))
    with pytest.raises(AssertionError, match="rot13"):
        test_every_fold_op_and_reader_rule_carries_a_fold_class()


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
        with witness_check(locals()):
            assert found and found[0].rule == "predicate-home", what
        with witness_check(locals()):
            assert L.predicate_home({"chain/new.py": src}) == [] == L.predicate_home({"math/new.py": src}), (
                what
            )  # homes
        with witness_check(locals()):
            assert L.predicate_home({"reading/new.py": src}) == [], what  # the home is the reader
        with witness_check(locals()):
            assert L.predicate_home({"harness/new.py": src}) == [], what  # providers are not the scorer


def test_the_predicate_home_rule_catches_the_ascii_only_line_end_hyphen_of_list_markers():
    src = 'import re\n_LINE_END_HYPHEN = re.compile(r"([A-Za-z])-[ \\t]*\\n[ \\t]*")\n'
    found = L.predicate_home({"scorers/unit_tests/list_markers.py": src})
    assert [(h.rule, h.what) for h in found] == [("predicate-home", "wrap: _LINE_END_HYPHEN")]


def test_the_predicate_home_rule_catches_a_dash_class_and_a_math_span_regex_outside_the_reader():
    dashes = 'import re\n_WRAP_DASHES = re.compile("[-\\u2010\\u2011]")\n'
    span = 'import re\n_MATH_SPAN = re.compile(r"\\$\\$.+?\\$\\$|\\\\\\(.+?\\\\\\)")\n'
    found = L.predicate_home({"scorers/unit_tests/list_markers.py": dashes})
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
        with witness_check(locals()):
            assert L.normalizer_home({"scorers/unit_tests/new.py": src})[0].rule == "normalizer-home"
        with witness_check(locals()):
            assert (
                L.normalizer_home({"reading/new.py": src}) == [] == L.normalizer_home({"chain/new.py": src})
            )


def test_the_numeric_rule_fails_on_a_planted_numeric_normalizer():
    for src in (
        "def f(s):\n    return float(s.replace(',', ''))\n",
        "def f(s):\n    return s.replace('.', '')\n",
        "from decimal import Decimal\ndef f(s):\n    return Decimal(s)\n",
    ):
        with witness_check(locals()):
            assert L.numeric_normalizer({"scorers/unit_tests/new.py": src})[0].rule == "numeric-normalizer"
        with witness_check(locals()):
            assert (
                L.numeric_normalizer({"reading/new.py": src})
                == []
                == L.numeric_normalizer({"chain/new.py": src})
            )


def test_the_threshold_rule_fails_on_a_planted_magic_cap_outside_the_home():
    assert L.named_threshold({"chain/new.py": "_MARK_CHARS = 3\n"})[0].rule == "named-threshold"
    assert L.named_threshold({"scorers/unit_tests/new.py": "STRUCK_MAX_WORDS = 2\n"})
    assert L.named_threshold({"chain/new.py": "def f(struck_len):\n    return struck_len > 20\n"})
    assert (
        L.named_threshold({"reading/new.py": "STRUCK_MAX_WORDS = 2\n"}) == []
    )  # in its home it is the named constant
    assert L.named_threshold({"chain/new.py": "def f(n):\n    return n > 20\n"}) == []  # no concept in it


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
        with witness_check(locals()):
            assert found and found[0].rule == "class-home", what
        with witness_check(locals()):
            assert L.class_home({"chain/new.py": src}), f"{what}: the chain is no home of a class"
        with witness_check(locals()):
            assert L.class_home({"reading/classes.py": src}) == [], what  # the one family
        with witness_check(locals()):
            assert L.class_home({"harness/new.py": src}) == [], what  # providers are not the scorer
    assert (
        L.class_home(
            {"chain/new.py": 'from omni_parse_bench.reading.classes import SIGNS\nX = f"[{SIGNS}]"\n'}
        )
        == []
    )
    assert L.class_home({"chain/new.py": 'X = "a, b."\n'}) == []  # ordinary prose spells no class




def test_no_new_literal_non_ascii_code_points_outside_classes():
    """Literal non-ASCII code points, escape forms, and `chr(0x...)` constants belong in the declared
    character home (`reading/classes.py` + `reading/ucd.py` + generated tables)."""
    for src in (
        'CHECKED = "☒"\n',
        'BREAK = "\\u2029"\n',
        'X = "±"\n',
        'DOT = r"\\u22c5"\n',
        'I = chr(0x131)\n',
    ):
        assert L.literal_non_ascii({"reading/views.py": src})
        assert L.literal_non_ascii({"reading/classes.py": src}) == []
    hits = L.literal_non_ascii(L.read_tree(L.PKG, "**/*.py"))
    assert not hits, "Literal non-ASCII code points outside reading/classes.py:\n" + "\n".join(
        f"{h.path}:{h.line}: {h.what}" for h in hits
    )


def test_the_package_holds_no_second_definitions_normalizers_or_caps():
    src = L.read_tree(L.PKG, "**/*.py")
    hits = [
        h
        for rule in (L.predicate_home, L.normalizer_home, L.numeric_normalizer, L.named_threshold)
        for h in rule(src)
    ]
    assert not hits, "\n".join(f"{h.rule}: {h.path}:{h.line}: {h.what}" for h in hits)


def test_the_normalizer_rule_catches_a_local_label_fold_like_blank_fields():
    src = (
        "import re\n\n\ndef fold(text):\n    return \" \".join(re.sub(r'[\\W_]+', ' ', "
        "text.casefold()).split())\n"
    )
    found = L.normalizer_home({"scorers/unit_tests/blank_fields.py": src})
    assert sorted(h.what for h in found) == ["casefold", "def fold"]
    assert L.normalizer_home({"reading/x.py": src}) == [] == L.normalizer_home({"chain/x.py": src})


# ------------------------------------------------------------------------- claims never fork
LAWS_MD = PKG_ROOT.parent / "docs" / "scoring" / "laws.md"


def _law_headings() -> list[str]:
    """The headings a skip reason may name: a proposition of laws.md or a hygiene rule of the propositions
    README."""
    readme = PKG_ROOT.parent / "tests" / "laws" / "README.md"
    return [
        h for p in (LAWS_MD, readme) for h in re.findall(r"^### (.+)$", p.read_text(encoding="utf-8"), re.M)
    ]


def test_the_skip_rule_fails_on_a_planted_skip_without_a_law():
    heading = "Verdict is pure"
    bad = (
        "import pytest\n@pytest.mark.skip\ndef t(): pass\n",
        "import pytest\n@pytest.mark.skip()\ndef t(): pass\n",
        'import pytest\n@pytest.mark.skip(reason="flaky")\ndef t(): pass\n',
        'import pytest\n@pytest.mark.xfail(strict=True, reason="a bug")\ndef t(): pass\n',
        'import pytest\n@pytest.mark.skipif(True, reason="no dataset")\ndef t(): pass\n',
        "import pytest\ndef t():\n    pytest.skip()\n",
        'import pytest\ndef t():\n    pytest.skip("no dataset")\n',
    )
    for src in bad:
        found = L.skip_without_law({"t.py": src}, [heading])
        with witness_check(locals()):
            assert found and found[0].rule == "skip-without-law", src
    good = (
        f'import pytest\n@pytest.mark.xfail(reason="law: {heading}")\ndef t(): pass\n',
        f'import pytest\n@pytest.mark.skipif(True, reason="{heading}: input missing")\ndef t(): pass\n',
        f'import pytest\ndef t():\n    pytest.skip("{heading}")\n',
    )
    for src in good:
        with witness_check(locals()):
            assert L.skip_without_law({"t.py": src}, [heading]) == [], src




# --- a scorer sees the page only through its Reading (docs/scoring/reader.md, "One reading") ---------------

# What parses or reads a page: the reader's parser and string-grammar modules and the html/markdown libraries.
_READER_PARSER_MODULES = frozenset(
    {"htmltree", "htmltext", "rawscan", "itemmarks", "wraps"}
)
_PAGE_LIBRARIES = frozenset({"html", "markdown", "markdown_it", "bs4", "lxml", "html5lib"})
_READING_CALLS = {
    ("reader", "read"),
    ("reader", "visible_html"),
    ("views", "text"),
    ("views", "markdown"),
    ("views", "html"),
    ("views", "Html"),
    ("views", "with_alt"),
    ("views", "reading"),
    ("chain", "unstruck"),
    ("chain", "tokens_of_output"),
}
# Modules of `scorers/unit_tests` that parse or lint a gold, or hold a schema or the orchestration: they never
# see an output's page. `degenerate.py` judges the output string before any reading (malformed, too deep).
_NOT_A_TEST_TYPE_SCORER = frozenset(
    {
        "tests.py",
        "schema.py",
        "lint.py",
        "unit_tests.py",
        "__init__.py",
        "gold_cache.py",
        "compare.py",
        "degenerate.py",
    }
)


def _page_access_violations() -> list[str]:
    hits: list[str] = []
    for p in sorted((PKG_ROOT / "scorers" / "unit_tests").glob("*.py")):
        if p.name in _NOT_A_TEST_TYPE_SCORER:
            continue
        rel = p.relative_to(PKG_ROOT).as_posix()
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod.endswith("reading.reader"):
                    hits += [
                        f"{rel}:{node.lineno}: imports reader.{a.name}"
                        for a in node.names
                        if a.name in _READER_PARSER_MODULES
                    ]
                elif mod.split(".")[0] in _PAGE_LIBRARIES or mod.endswith(
                    tuple(f"reader.{m}" for m in _READER_PARSER_MODULES)
                ):
                    hits.append(f"{rel}:{node.lineno}: imports {mod}")
            elif isinstance(node, ast.Import):
                hits += [
                    f"{rel}:{node.lineno}: imports {a.name}"
                    for a in node.names
                    if a.name.split(".")[0] in _PAGE_LIBRARIES
                ]
            elif isinstance(node, ast.Attribute):
                owner = node.value.id if isinstance(node.value, ast.Name) else None
                if (owner, node.attr) in _READING_CALLS:
                    hits.append(f"{rel}:{node.lineno}: uses {owner}.{node.attr}")
                elif node.attr == "html" and owner not in {"views", "reader", "chain", "tables"}:
                    hits.append(f"{rel}:{node.lineno}: reads the page's html (.{node.attr})")
                elif owner in _READER_PARSER_MODULES:
                    hits.append(f"{rel}:{node.lineno}: uses {owner}.{node.attr}")
    return sorted(set(hits))


def test_a_scorer_sees_the_page_only_through_its_reading():
    """Proposition (reader.md, "One reading"): a test type's scorer takes the output's one `Reading` and
    nothing else. It imports no reader parser or string-grammar module and no html or markdown library,
    reads no `.html` of the output, and calls no second reading (`reader.read`, `reader.visible_html`,
    `views.text`, `views.markdown`, `views.html`, `chain.tokens_of_output`, `chain.unstruck`). There is
    no allowlist: the test names every violation until none is left."""
    hits = _page_access_violations()
    assert not hits, (
        f"{len(hits)} places where a scorer reaches the page other than through its Reading:\n"
        + "\n".join(hits)
    )


def test_no_scorer_reads_the_output_as_markdown():
    """Markdown is converted once, by the adapter that stores it; the scorers read the stored HTML once.
    No module of `scorers/`, `tables/`, `chain/` or `page.py` names the Markdown converter."""
    root = Path(__file__).resolve().parents[2] / "omni_parse_bench"
    files: list[Path] = []
    for d in ("scorers", "tables", "chain"):
        files += sorted((root / d).rglob("*.py"))
    files.append(root / "page.py")
    hits = [
        f"{f.relative_to(root)}:{n}"
        for f in files
        for n, line in enumerate(f.read_text().splitlines(), 1)
        if "to_html" in line or "views.markdown" in line or "read_markdown" in line
    ]
    assert not hits, hits


def test_a_facet_is_a_view_of_the_one_reading_not_a_parse_of_the_page():
    """Proposition (reader.md, "One reading"): the `Reading`'s facets are views of the one token stream.
    Inside `page.py` the only parse of an output is `read` (through `views.html`) and the only tokens
    are `tokens`; a facet that parses the page (`htmltree`, `reader.read`, `reader.visible_html`,
    `views.text`) or reads it again (`chain.tokens_of_output`) is a second reading in a new home. The
    test names each one until none is left."""
    allowed = {
        ("read", "views", "html"),
        ("tokens", "chain", "tokens_of_output"),
    }
    hits: list[str] = []
    tree = ast.parse((PKG_ROOT / "page.py").read_text(encoding="utf-8"))
    for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)):
                continue
            owner, attr = node.value.id, node.attr
            bad = owner in {"htmltree"} or (owner, attr) in {
                ("reader", "read"),
                ("reader", "visible_html"),
                ("views", "text"),
                ("views", "html"),
                ("views", "markdown"),
                ("chain", "tokens_of_output"),
            }
            if bad and (fn.name, owner, attr) not in allowed:
                hits.append(f"page.py:{node.lineno}: {fn.name} uses {owner}.{attr}")
    assert not hits, f"{len(hits)} second readings inside page.py:\n" + "\n".join(sorted(set(hits)))
