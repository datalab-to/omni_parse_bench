"""Architecture checks 11-31 for the scorer.

Each check is AST- or computation-based, with zero allowlists, skips, or pinned counts,
reports `file:line` and rule name on failure, and has both-direction self-tests.
"""

from __future__ import annotations

import hashlib
import itertools
from enum import Enum
from pathlib import Path

from omni_parse_bench import chain, work
from omni_parse_bench.reading import reader
from omni_parse_bench.scorers.unit_tests import ops

from . import architecture_lint as G


def _format_hits(hits: list[G.Hit]) -> str:
    return f"{len(hits)} violation(s):\n" + "\n".join(h.format() for h in hits)


# --------------------------------------------------------------------------- ONE READING
def test_one_reading_self_test():
    bad = {
        "chain/a.py": "from omni_parse_bench.reading import reader\nreader.tokenize('x')\n",
        "scorers/unit_tests/b.py": "import html5lib\nhtml5lib.parse('<p>x</p>')\n",
        "tables/c.py": "from omni_parse_bench.reading.reader import htmltree\nhtmltree.serialize(x)\n",
        "scorers/unit_tests/d.py": "from html.parser import HTMLParser\nHTMLParser()\n",
        "chain/e.py": "from bs4 import BeautifulSoup\nBeautifulSoup('<p>x</p>', 'xml')\n",
        "chain/f.py": "from omni_parse_bench.reading.reader import builder\nbuilder.Builder()\n",
    }
    hits = G.check_one_reading(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 2, "one-reading"),
        ("chain/e.py", 1, "one-reading"),
        ("chain/e.py", 2, "one-reading"),
        ("chain/f.py", 1, "one-reading"),
        ("chain/f.py", 2, "one-reading"),
        ("scorers/unit_tests/b.py", 1, "one-reading"),
        ("scorers/unit_tests/d.py", 1, "one-reading"),
        ("scorers/unit_tests/d.py", 2, "one-reading"),
        ("tables/c.py", 1, "one-reading"),
        ("tables/c.py", 2, "one-reading"),
    ]

    good = {
        "reading/reader/linescan.py": "import html5lib\nreader.tokenize('x')\n",
        "reading/views.py": "from .reader import htmltext\nhtmltext.visible_views('<p>x</p>')\n",
        "scorers/unit_tests/present.py": "def score(r):\n    return r.segments('text')\n",
        "scorers/unit_tests/json_ok.py": "def dump(obj):\n    return obj.serialize()\n",
    }
    assert G.check_one_reading(good) == []




# --------------------------------------------------------------------- TEXT IS NEVER REWRITTEN
def test_text_never_rewritten_self_test():
    bad = {
        "chain/a.py": "t = Token(WORD, text='hi')\n",
        "chain/b.py": "t = Token(WORD, 'hi', 'hi', 0, 0, 0, 2)\n",
        "chain/c.py": "t2 = t.replace(text='hi')\n",
        "chain/d.py": "t2 = t._replace(text='hi')\n",
        "scorers/e.py": "t2 = dataclasses.replace(t, text='hi')\n",
        "chain/f.py": "T = Token\nt = T(WORD, 'hi')\n",
        "chain/g.py": "t2 = t.replace(**{'text': 'hi'})\n",
        "chain/h.py": "object.__setattr__(t, 'text', 'hi')\n",
    }
    hits = G.check_text_never_rewritten(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "text-never-rewritten"),
        ("chain/b.py", 1, "text-never-rewritten"),
        ("chain/c.py", 1, "text-never-rewritten"),
        ("chain/d.py", 1, "text-never-rewritten"),
        ("chain/f.py", 2, "text-never-rewritten"),
        ("chain/g.py", 1, "text-never-rewritten"),
        ("chain/h.py", 1, "text-never-rewritten"),
        ("scorers/e.py", 1, "text-never-rewritten"),
    ]

    good = {
        "reading/reader/linescan.py": "t = Token(WORD, text='hi')\n",
        "chain/ok.py": "t2 = t.replace(canon='hi')\n",
        "reading/views.py": "v2 = v._replace(html='<p>hi</p>')\n",
    }
    assert G.check_text_never_rewritten(good) == []


def test_text_never_rewritten():
    hits = G.check_text_never_rewritten(G.read_tree())
    assert not hits, _format_hits(hits)


# -------------------------------------------------------------------------- NO PRIVATE REACH
def test_no_private_reach_self_test():
    bad = {
        "chain/a.py": "from omni_parse_bench.reading.fold import _helper\n",
        "chain/b.py": "from omni_parse_bench.reading import joiners\nx = joiners._TRANSPARENT\n",
        "chain/c.py": "from omni_parse_bench.reading import reader\nreader.htmltree._priv()\n",
        "chain/d.py": "from omni_parse_bench.reading import fold\ngetattr(fold, '_helper')()\n",
        "reading/fold.py": "from . import _priv\n",
        "reading/joiners.py": "_TRANSPARENT = ''\n",
        "reading/reader/htmltree.py": "def _priv(): pass\n",
    }
    hits = G.check_no_private_reach(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "no-private-reach"),
        ("chain/b.py", 2, "no-private-reach"),
        ("chain/c.py", 2, "no-private-reach"),
        ("chain/d.py", 2, "no-private-reach"),
        ("reading/fold.py", 1, "no-private-reach"),
    ]

    good = {
        "chain/a.py": (
            "from omni_parse_bench.reading import fold\n"
            "class C:\n"
            "    def f(self):\n"
            "        return self._x\n"
        ),
        "reading/fold.py": "def pub():\n    return __name__\n",
    }
    assert G.check_no_private_reach(good) == []




# -------------------------------------------------------------------------- ONE UNICODE HOME
def test_one_unicode_home_self_test():
    bad = {
        "chain/a.py": "import unicodedata2 as unicodedata\n",
        "reading/fold.py": "from unicodedata import normalize\n",
    }
    hits = G.check_one_unicode_home(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "one-unicode-home"),
        ("reading/fold.py", 1, "one-unicode-home"),
    ]

    good = {
        "reading/ucd.py": "import unicodedata2\n",
        "chain/b.py": "from omni_parse_bench.reading import ucd\n",
    }
    assert G.check_one_unicode_home(good) == []




# --------------------------------------------------------------------------- NO TYPE SWITCHES
def test_no_type_switches_self_test():
    types = G.schema_test_types()
    sample_type = sorted(types)[0]
    bad = {
        "reading/a.py": "from omni_parse_bench.scorers.unit_tests.schema import LABELS\n",
        "chain/b.py": f"def f(kind):\n    return kind == {sample_type!r}\n",
        "chain/c.py": f"def g(kind):\n    return kind in ({sample_type!r},)\n",
        "chain/d.py": f"ALLOWED = {{{sample_type!r}}}\ndef h(k):\n    return k in ALLOWED\n",
        "chain/e.py": f"def m(k):\n    match k:\n        case {sample_type!r}:\n            return 1\n",
    }
    hits = G.check_no_type_switches(bad, types)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/b.py", 2, "no-type-switches"),
        ("chain/c.py", 2, "no-type-switches"),
        ("chain/d.py", 3, "no-type-switches"),
        ("chain/e.py", 3, "no-type-switches"),
        ("reading/a.py", 1, "no-type-switches"),
    ]

    good = {
        "reading/ok.py": "def f(kind):\n    return kind == 'word'\n",
        "scorers/unit_tests/tests.py": f"def f(kind):\n    return kind == {sample_type!r}\n",
    }
    assert G.check_no_type_switches(good, types) == []




# ---------------------------------------------------------------------- NO DOC LINE REFERENCES
def test_no_doc_line_references_self_test():
    bad = {
        "chain/a.py": "# see laws.md:833\nx = 1\n",
        "math/d.py": "# see docs/scoring/laws.md line 833\n",
    }
    hits = G.check_no_doc_line_references(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "no-doc-line-references"),
        ("math/d.py", 1, "no-doc-line-references"),
    ]

    good = {
        "chain/a.py": "# See A1 (One reading for everything) and docs/scoring/reader.md#tokens.\n",
        "reading/b.py": '"""Proposition: Verdict is pure."""\n',
        "reading/c.py": "# color #ff0000 and #define guard\n",
    }
    assert G.check_no_doc_line_references(good) == []


def test_no_doc_line_references():
    hits = G.check_no_doc_line_references(G.read_tree())
    assert not hits, _format_hits(hits)


# ----------------------------------------------------------------------------- BOUNDED WORK
def test_bounded_work_self_test():
    bad_hits = G.check_doubling_bound(lambda n: n * n, sizes=(40, 80), label="quadratic")
    assert sorted((h.path, h.line, h.rule) for h in bad_hits) == [
        ("work:quadratic", 40, "bounded-work"),
        ("work:quadratic", 80, "bounded-work"),
    ]

    good_hits = G.check_doubling_bound(lambda n: 3 * n + 5, sizes=(40, 80, 160), label="linear")
    assert good_hits == []


def test_bounded_work_doubling():
    salt = itertools.count(1)

    def read_work(n: int) -> int:
        s = next(salt)
        html = f"<p>s{s} " + " ".join(f"<span><b>w{i % 5}</b></span>" for i in range(n)) + "</p>"
        work.reset()
        reader.read(html)
        return work.COUNTS["emit_runs"]

    def table_read_work(n: int) -> int:
        s = next(salt)
        rows = "".join(f"<tr><td><b>s{s}</b></td><td><i>w{i % 5}</i></td></tr>" for i in range(n))
        work.reset()
        reader.read(f"<table>{rows}</table>")
        return work.COUNTS["emit_runs"]

    def match_work(n: int) -> int:
        html = "<p>" + " ".join(f"w{i % 5}" for i in range(n)) + "</p>"
        gold = chain.tokens_of_gold("w0 w1")
        out = chain.tokens_of_output(html)
        work.reset()
        ops.match(gold, out, "Words", k=1)
        return work.COUNTS["search_states"]

    hits = (
        G.check_doubling_bound(
            read_work, sizes=(40, 80, 160, 320), constant=50, label="reader.read.emit_runs"
        )
        + G.check_doubling_bound(
            table_read_work, sizes=(40, 80, 160, 320), constant=50, label="reader.table.emit_runs"
        )
        + G.check_doubling_bound(
            match_work, sizes=(40, 80, 160, 320), constant=50, label="ops.match.search_states"
        )
    )
    assert not hits, _format_hits(hits)




# ------------------------------------------------------------ GENERATED & VENDORED REPRODUCIBLE
def test_vendored_self_test(tmp_path: Path):
    pkg_dir = tmp_path / "_pykatex"
    pkg_dir.mkdir()
    init = pkg_dir / "__init__.py"
    core = pkg_dir / "core.py"
    init.write_text("# Vendored at commit abc\n", encoding="utf-8")
    core.write_text("def render(): return 1\n", encoding="utf-8")

    # Missing hash list fails
    missing_hits = G.check_vendored_pykatex(pkg_dir)
    assert missing_hits and all(h.rule == "vendored-reproducible" for h in missing_hits)

    # Matching hash list in vendoring note passes
    init_sha = hashlib.sha256(init.read_bytes()).hexdigest()
    core_sha = hashlib.sha256(core.read_bytes()).hexdigest()
    note = pkg_dir / "README.md"
    note.write_text(
        f"__init__.py sha256 {init_sha}\ncore.py sha256 {core_sha}\n",
        encoding="utf-8",
    )
    assert G.check_vendored_pykatex(pkg_dir) == []

    # Tampered file fails with sha256 mismatch
    core.write_text("# tampered\n", encoding="utf-8")
    tamper_hits = G.check_vendored_pykatex(pkg_dir)
    assert tamper_hits and any("sha256 mismatch" in h.what for h in tamper_hits)


def test_generated_casefold_reproducible():
    hits = G.check_casefold_reproducible()
    assert not hits, _format_hits(hits)


def test_generated_mathclass_reproducible():
    hits = G.check_mathclass_reproducible()
    assert not hits, _format_hits(hits)


def test_vendored_pykatex_reproducible():
    hits = G.check_vendored_pykatex()
    assert not hits, _format_hits(hits)


# ----------------------------------------------------------------------- COST FOLLOWS ROLES
def test_cost_follows_roles_self_test():
    bad = {
        "chain/cost.py": (
            "from omni_parse_bench.reading.classes import MATH_SIGNS\n"
            "def f(g, o):\n"
            "    if g.sym == '-' or g.sym in MATH_SIGNS:\n"
            "        return 0\n"
        )
    }
    hits = G.check_cost_follows_roles(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/cost.py", 3, "cost-follows-roles"),
        ("chain/cost.py", 3, "cost-follows-roles"),
    ]

    good = {
        "chain/cost.py": (
            "def f(g, o):\n"
            "    if g.kind == o.kind and g.sym == o.sym:\n"
            "        return 0\n"
            "    if ucd.lower(g.sym) == ucd.lower(o.sym):\n"
            "        return 0\n"
        )
    }
    assert G.check_cost_follows_roles(good) == []




# ------------------------------------------------------------------ NO SWITCHES BEYOND PRESETS
def test_no_switches_beyond_presets_self_test():
    presets = {"present.text", "absent"}
    bad_hits = G.check_no_switches_beyond_presets(
        presets,
        chain_rules=("present.text", "extra_rule"),
        locator_options=("absent", "scoped"),
        op_flags={"match": ("whole",)},
    )
    assert sorted((h.path, h.rule) for h in bad_hits) == [
        ("chain/core.py", "no-switches-beyond-presets"),
        ("chain/policy.py", "no-switches-beyond-presets"),
        ("scorers/unit_tests/ops.py", "no-switches-beyond-presets"),
    ]
    assert all(h.line > 0 for h in bad_hits)

    good_hits = G.check_no_switches_beyond_presets(
        presets,
        chain_rules=("present.text",),
        locator_options=("absent",),
        op_flags={"match": ("present.text",)},
    )
    assert good_hits == []

    # Negative self-test: an undocumented flag (`secret_hack`) is still rejected even when
    # `ops.seq`'s docstring cites a proposition section containing ∀/∃.
    undoc_hits = G.check_no_switches_beyond_presets(
        presets,
        chain_rules=(),
        locator_options=(),
        op_flags={"seq": ("secret_hack",)},
    )
    assert len(undoc_hits) == 1 and "secret_hack" in undoc_hits[0].what




# ------------------------------------------------------------------------------ ONE SEARCH
def test_one_search_self_test():
    bad = {
        "chain/cost.py": "def sub(g, o, r): return 0\n",
        "chain/search.py": (
            "from .cost import sub\n"
            "def search(): return sub(1, 2, 3)\n"
            "def other(): return sub(1, 2, 3)\n"
        ),
        "scorers/unit_tests/ops.py": (
            "from omni_parse_bench.chain.search import search\n"
            "def match(): return search()\n"
            "def count(): return 0\n"
            "def seq(): return False\n"
        ),
    }
    hits = G.check_one_search(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/search.py", 3, "one-search"),
        ("scorers/unit_tests/ops.py", 331, "one-search"),
        ("scorers/unit_tests/ops.py", 467, "one-search"),
    ]

    good = {
        "chain/cost.py": "def sub(g, o, r): return 0\n",
        "chain/search.py": "from .cost import sub\ndef search(): return sub(1, 2, 3)\n",
        "scorers/unit_tests/ops.py": (
            "from omni_parse_bench.chain.search import search\n"
            "def match(): return search()\n"
            "def count(): return match()\n"
            "def seq(): return match()\n"
        ),
    }
    assert G.check_one_search(good) == []


def test_one_search():
    hits = G.check_one_search(G.read_tree())
    assert not hits, _format_hits(hits)


# ------------------------------------------------------------------------ NO SENTINEL FIELDS
def test_no_sentinel_fields_self_test():
    class _Kind(Enum):
        C = "c"

    bad = {
        "chain/other.py": "c = Cell('x', 'c', 0, True, True, False, 0)\n",
        "reading/other.py": "t = Token('WORD', 'x', 'x', 0, 0, 0, 1, frozenset({'b'}))\n",
    }
    hits = G.check_no_sentinel_fields(bad, cell_kind_type=str, token_cls_type=str)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/core.py", 71, "no-sentinel-fields"),
        ("chain/other.py", 1, "no-sentinel-fields"),
        ("reading/other.py", 1, "no-sentinel-fields"),
        ("reading/reader/records.py", 72, "no-sentinel-fields"),
    ]

    good = {
        "chain/core.py": "c = Cell('x', 'c', 0, True, True, False, 0)\n",
        "reading/reader/records.py": "t = Token('WORD', 'x', 'x', 0, 0, 0, 1, frozenset({'b'}))\n",
        "chain/other.py": "c = Cell(sym_val, kind_enum, 0, True, True, False, 0)\n",
    }
    assert G.check_no_sentinel_fields(good, cell_kind_type=_Kind, token_cls_type=_Kind) == []




def test_adversarial_natural_recall():
    """Verbatim recall suite for adversarial bypass cases."""
    types = G.schema_test_types()
    # natural bypasses
    assert G.check_one_reading(
        {"chain/rt1.py": 'from bs4 import BeautifulSoup\nBeautifulSoup(html, "xml")\n'}
    )
    assert G.check_one_reading({"chain/rt2.py": "import xml.etree.ElementTree as ET\nET.fromstring(html)\n"})
    assert G.check_one_reading(
        {"chain/rt3.py": "from omni_parse_bench.reading.reader import builder\nbuilder.build(html)\n"}
    )
    # natural bypasses
    assert G.check_text_never_rewritten({"chain/rt1.py": 'T = Token\nt = T(WORD, "hi", "hi", 0, 0, 0, 2)\n'})
    assert G.check_text_never_rewritten({"chain/rt2.py": 't2 = t.replace(**{"text": "hi"})\n'})
    assert G.check_text_never_rewritten({"chain/rt3.py": "t = Token(*fields)\n"})
    # natural bypasses
    assert G.check_no_private_reach(
        {
            "chain/rt1.py": "from omni_parse_bench.reading import reader\nreader.htmltree._priv()\n",
            "reading/reader/htmltree.py": "def _priv(): pass\n",
        }
    )
    assert G.check_no_private_reach(
        {
            "chain/rt2.py": "import omni_parse_bench.reading.fold\nomni_parse_bench.reading.fold._helper()\n",
            "reading/fold.py": "def _helper(): pass\n",
        }
    )
    # natural bypasses
    assert G.check_no_type_switches(
        {"chain/rt1.py": 'ALLOWED = {"present"}\nif kind in ALLOWED:\n    pass\n'}, types
    )
    assert G.check_no_type_switches(
        {"chain/rt2.py": 'match kind:\n    case "present":\n        pass\n'}, types
    )
    assert G.check_no_type_switches(
        {"chain/rt3.py": 'HANDLERS = {"present": fn}\nHANDLERS[kind]()\n'}, types
    )
    assert G.check_no_type_switches({"chain/rt4.py": 'kind.startswith("present")\n'}, types)
    # natural bypasses
    assert G.check_no_doc_line_references({"chain/rt1.py": "# see docs/scoring/laws.md line 833\n"})
    # natural bypasses
    assert G.check_cost_follows_roles({"chain/cost.py": "def f(c):\n    s = c.sym\n    return s == '+'\n"})
    assert G.check_cost_follows_roles({"chain/cost.py": "def f(c):\n    return c.sym.startswith('+')\n"})
    assert G.check_cost_follows_roles(
        {"chain/cost.py": "WEIGHTS = {'+': 1}\ndef f(c):\n    return WEIGHTS.get(c.sym, 0)\n"}
    )
    assert G.check_cost_follows_roles(
        {"chain/cost.py": "_ops = {'+', '-'}\ndef f(c):\n    return c.sym in _ops\n"}
    )
    # natural bypasses
    assert G.check_one_search(
        {
            "chain/cost.py": "def sub(g, o, r): return 0\n",
            "chain/extra.py": "from . import cost\ndef f(): return cost.sub(1, 2, 3)\n",
            "chain/search.py": "from .cost import sub\ndef search(): return sub(1, 2, 3)\n",
        }
    )
    assert G.check_one_search(
        {
            "chain/cost.py": "def sub(g, o, r): return 0\n",
            "chain/extra.py": (
                "import omni_parse_bench.chain.cost\n"
                "def f(): return omni_parse_bench.chain.cost.sub(1, 2, 3)\n"
            ),
            "chain/search.py": "from .cost import sub\ndef search(): return sub(1, 2, 3)\n",
        }
    )
    assert G.check_one_search(
        {
            "chain/cost.py": "def sub(g, o, r): return 0\n",
            "chain/search.py": "from .cost import sub\ndef search(): return sub(1, 2, 3)\n",
            "scorers/unit_tests/ops.py": (
                "import re\ndef match(): return 1\n"
                "def count(): return re.search('a', 'b')\ndef seq(): return 1\n"
            ),
        }
    )
    # natural bypasses
    from enum import Enum

    class _K(Enum):
        X = "x"

    assert G.check_no_sentinel_fields(
        {"chain/a.py": "k = 'SENTINEL'\nc = Cell(sym=k, kind=k)\n"}, cell_kind_type=_K, token_cls_type=_K
    )
    assert G.check_no_sentinel_fields(
        {"chain/a.py": "t2 = t.replace(cls='SENTINEL')\n"}, cell_kind_type=_K, token_cls_type=_K
    )
    assert G.check_no_sentinel_fields(
        {"chain/a.py": "b = Block(kind='heading')\n"}, cell_kind_type=_K, token_cls_type=_K
    )
    assert G.check_no_sentinel_fields(
        {"chain/a.py": "t = make_tok(cls='Word')\n"}, cell_kind_type=_K, token_cls_type=_K
    )
    # natural bypasses (4-stmt run + module-level E731 lambdas)
    assert G.check_no_duplicate_bodies(
        {
            "chain/a.py": "def f(x):\n    a = x + 1\n    b = a * 2\n    c = b - 3\n    return c\n",
            "chain/b.py": "def g(y):\n    p = y + 1\n    q = p * 2\n    r = q - 3\n    return r\n",
        }
    )
    assert G.check_no_duplicate_bodies(
        {
            "chain/a.py": "f = lambda x: (x + 1) * (x - 2) + (x * 3)\n",
            "chain/b.py": "g = lambda y: (y + 1) * (y - 2) + (y * 3)\n",
        }
    )
    # natural bypasses (import omni_parse_bench; type_module -> type_module)
    assert G.check_import_layers(
        {"reading/a.py": "import omni_parse_bench\nomni_parse_bench.math.mathread.foo()\n"}
    )
    assert G.check_import_layers(
        {
            "scorers/unit_tests/text_claims.py": (
                "from omni_parse_bench.scorers.unit_tests import blank_fields\n"
            )
        }
    )
    assert G.check_import_layers(
        {
            "scorers/unit_tests/ops.py": "from omni_parse_bench.chain import equiv\n__all__ = ['equiv']\n",
            "scorers/unit_tests/text_claims.py": (
                "from omni_parse_bench.scorers.unit_tests.ops import equiv\n"
            ),
        }
    )
    # natural bypasses (blank-line comment block, trailing comments, OPB-123)
    assert G.check_comment_rules({"chain/a.py": "# 1\n# 2\n\n# 3\n# 4\nx = 1\n"})
    assert G.check_comment_rules({"chain/b.py": "x = 1  # 1\ny = 2  # 2\nz = 3  # 3\n"})
    assert G.check_comment_rules({"chain/c.py": "# OPB-123\n"})
    # natural bypasses (from pytest import skip, reversed len, suppress)
    assert G.check_no_test_weakening({"tests/a.py": "from pytest import skip\nskip('no')\n"})
    assert G.check_no_test_weakening({"tests/b.py": "def test_x(xs):\n    assert 42 == len(xs)\n"})
    assert G.check_no_test_weakening(
        {"tests/c.py": "from contextlib import suppress\nwith suppress(AssertionError):\n    assert False\n"}
    )


# ------------------------------------------------------------------ NO DUPLICATE BODIES (DRY)
def test_no_duplicate_bodies_self_test():
    bad = {
        "scorers/unit_tests/a.py": (
            "def _mark(passed, why):\n"
            "    return Mark(passed, why if EXPLAIN else ('ok' if passed else 'fail'))\n"
        ),
        "scorers/unit_tests/b.py": (
            "def _mark(ok, msg):\n"
            "    return Mark(ok, msg if EXPLAIN else ('yes' if ok else 'no'))\n"
        ),
        "reading/reader/x.py": (
            "def f1(u, i):\n"
            "    a = i + 1\n"
            "    b = a * 2\n"
            "    c = b - 3\n"
            "    d = c + 4\n"
            "    return d\n"
        ),
        "reading/reader/y.py": (
            "def f2(s, k):\n"
            "    x = k + 1\n"
            "    y = x * 2\n"
            "    z = y - 3\n"
            "    w = z + 4\n"
            "    return w\n"
        ),
    }
    hits = G.check_no_duplicate_bodies(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("reading/reader/y.py", 1, "no-duplicate-bodies"),
        ("reading/reader/y.py", 1, "no-duplicate-bodies"),
        ("scorers/unit_tests/b.py", 1, "no-duplicate-bodies"),
    ]

    good = {
        "scorers/unit_tests/a.py": "def f(x):\n    return x + 1\n",
        "scorers/unit_tests/b.py": "def g(x):\n    y = x * 2\n    return y + 3\n",
    }
    assert G.check_no_duplicate_bodies(good) == []




# --------------------------------------------------------------------------- IMPORT LAYERS
def test_import_layers_self_test():
    bad = {
        "reading/a.py": "from omni_parse_bench.chain import core\n",
        "tables/b.py": "from omni_parse_bench.math import katexread\n",
        "scorers/unit_tests/text_claims.py": "from omni_parse_bench.chain import search\n",
    }
    hits = G.check_import_layers(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("reading/a.py", 1, "import-layers"),
        ("scorers/unit_tests/text_claims.py", 1, "import-layers"),
        ("tables/b.py", 1, "import-layers"),
    ]

    good = {
        "chain/a.py": "from omni_parse_bench.reading import ucd\n",
        "scorers/unit_tests/text_claims.py": "from omni_parse_bench.scorers.unit_tests import ops, schema\n",
    }
    assert G.check_import_layers(good) == []




# --------------------------------------------------------------------------- COMMENT RULES
def test_comment_rules_self_test():
    bad = {
        "chain/a.py": "# line 1\n# line 2\n# line 3\nx = 1\n",
        "chain/b.py": "# TODO: fix F12 from 2025-01-15 (sonnet)\n",
    }
    hits = G.check_comment_rules(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "comment-rules"),
        ("chain/b.py", 1, "comment-rules"),
        ("chain/b.py", 1, "comment-rules"),
        ("chain/b.py", 1, "comment-rules"),
    ]

    good = {
        "chain/a.py": "# Short comment.\n# Second line.\nx = 1\n",
        "chain/c.py": "# defaced in 1 sentence.\nx = 1\n",
        "chain/b.py": '"""Plain English proposition (A1)."""\n',
    }
    assert G.check_comment_rules(good) == []




# ----------------------------------------------------------------------- NO TEST WEAKENING
def test_no_test_weakening_self_test():
    bad = {
        "tests/t1.py": "import pytest\n@pytest.mark.skip\ndef test_x(): pass\n",
        "tests/t2.py": (
            "def test_y():\n"
            "    try:\n"
            "        assert 1 == 2\n"
            "    except AssertionError:\n"
            "        pass\n"
        ),
        "tests/t3.py": "def test_z(rows):\n    assert len(rows) == 140\n",
    }
    hits = G.check_no_test_weakening(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("tests/t1.py", 2, "no-test-weakening"),
        ("tests/t2.py", 2, "no-test-weakening"),
        ("tests/t3.py", 2, "no-test-weakening"),
    ]

    good = {
        "tests/t1.py": "def test_x():\n    assert len([1, 2]) == 2\n    obj.skip()\n",
    }
    assert G.check_no_test_weakening(good) == []


def test_no_test_weakening():
    hits = G.check_no_test_weakening(G.read_tree(G.REPO_ROOT / "tests"))
    assert not hits, _format_hits(hits)


# ------------------------------------------------------------ LOSSLESS ROUND-TRIP PROPERTY
def test_lossless_roundtrip_self_test():
    samples = [
        "<p>hello world</p>",
        "<p>plain text and numbers 123</p>",
    ]
    assert G.check_lossless_roundtrip(samples) == []




# ----------------------------------------------------------- ADVERSARIAL WORK DOUBLING
def test_adversarial_work_doubling_self_test():
    bad = G.check_doubling_bound(lambda n: n * n, sizes=(40, 80), label="tail-concat")
    assert sorted((h.path, h.line, h.rule) for h in bad) == [
        ("work:tail-concat", 40, "bounded-work"),
        ("work:tail-concat", 80, "bounded-work"),
    ]
    good = G.check_doubling_bound(lambda n: 2 * n + 10, sizes=(40, 80, 160), label="linear")
    assert good == []


def test_adversarial_work_doubling():
    from omni_parse_bench import chain, work
    from omni_parse_bench.reading import reader
    from omni_parse_bench.scorers.unit_tests import ops

    salt = itertools.count(1)
    hits: list[G.Hit] = []
    for name, mk in G.adversarial_work_shapes():
        def _read_w(n: int, _mk=mk, _salt=salt) -> int:
            work.reset()
            reader.read(_mk(n, next(_salt)))
            return work.COUNTS["emit_runs"]

        def _match_w(n: int, _mk=mk, _salt=salt) -> int:
            gold = chain.tokens_of_gold("w0 w1")
            out = chain.tokens_of_output(_mk(n, next(_salt)))
            work.reset()
            ops.match(gold, out, "Words", k=1)
            return work.COUNTS["search_states"]

        hits += G.check_doubling_bound(_read_w, sizes=(40, 80, 160), constant=50, label=f"read:{name}")
        hits += G.check_doubling_bound(_match_w, sizes=(40, 80, 160), constant=50, label=f"match:{name}")

    # Trace steps & peak allocated bytes on hidden-siblings-with-tails and long-line/many-marks
    def _s_tail(n: int) -> str:
        return (
            f"<p><span>v{next(salt)}</span>"
            + "".join(f"<span hidden>h{i}</span>" + "t" * 10 for i in range(n))
            + "</p>"
        )

    def _s_lead(n: int) -> str:
        return (
            f"<p><span>s{next(salt)}</span>"
            + "".join(f"<span>{'x' * 10}</span>" for _ in range(n))
            + "</p>"
        )

    hits += G.check_doubling_bound(
        lambda n: G.measure_reader_work(_s_tail(n), use_visible_html=True)[0],
        sizes=(100, 200),
        constant=500,
        label="visible_html:trace_steps",
    )
    hits += G.check_doubling_bound(
        lambda n: G.measure_reader_work(_s_lead(n), use_visible_html=False)[0],
        sizes=(100, 200),
        constant=500,
        label="reader.read:trace_steps",
    )
    hits += G.check_doubling_bound(
        lambda n: G.measure_reader_work(_s_lead(n), use_visible_html=False)[1],
        sizes=(200, 400),
        constant=200_000,
        label="reader.read:peak_bytes",
    )
    hits += G.check_reader_quadratic_ops(G.read_tree())
    assert not hits, _format_hits(hits)


# ------------------------------------------------------------------ WRITING INVARIANCE (A2)
def test_writing_invariance_self_test():
    bad = [("diff", "<p>hello</p>", "<p>world</p>")]
    assert G.check_writing_invariance_pairs(bad)
    good = [("same", "<p>hello</p>", "<div>hello</div>")]
    assert G.check_writing_invariance_pairs(good) == []


def test_writing_invariance():
    pairs = [
        ("b-vs-strong", "<p><b>hello</b></p>", "<p><strong>hello</strong></p>"),
        ("i-vs-em", "<p><i>hello</i></p>", "<p><em>hello</em></p>"),
        ("sup2", "<p>x<sup>2</sup></p>", "<p>x²</p>"),
        ("sub2", "<p>H<sub>2</sub>O</p>", "<p>H₂O</p>"),
        ("nbsp", "<p>a&nbsp;b</p>", "<p>a\u00a0b</p>"),
        ("amp", "<p>a&amp;b</p>", "<p>a&b</p>"),
    ]
    hits = G.check_writing_invariance_pairs(pairs)
    assert not hits, _format_hits(hits)

    # reader.md / laws.md: `<br>` is Break and source newline is Space, so token streams
    # differ while present-match verdict on `'a b'` agrees (`cell_lines`/`no_block_in_cell` excluded).
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests import schema, text_claims

    claim = schema.Present(schema.Text("a b", 0))
    for html in (
        "<table><tr><td>a<br>b</td></tr></table>",
        "<table><tr><td>a\nb</td></tr></table>",
    ):
        assert text_claims.present(claim, views.html(html))[0], html


# ---------------------------------------------------------------------- LAW ANCHORS RESOLVE
def test_law_anchors_resolve_self_test(tmp_path: Path):
    docs = tmp_path / "docs/scoring"
    docs.mkdir(parents=True)
    (docs / "reader.md").write_text("# Reader\n## Tokens\n", encoding="utf-8")

    bad = {
        "chain/a.py": f"# docs/scoring/reader.md{'#'}nonexistent\n",
        "reading/caps.py": "MAX_X = 5\n",
    }
    hits = G.check_law_anchors_resolve(bad, docs)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/a.py", 1, "law-anchors-resolve"),
        ("reading/caps.py", 1, "law-anchors-resolve"),
    ]

    good = {
        "chain/a.py": "# docs/scoring/reader.md#tokens\n",
        "reading/caps.py": "# (docs/scoring/reader.md#tokens)\nMAX_X = 5\n",
    }
    assert G.check_law_anchors_resolve(good, docs) == []


def test_law_anchors_resolve():
    hits = G.check_law_anchors_resolve(G.read_tree())
    assert not hits, _format_hits(hits)
