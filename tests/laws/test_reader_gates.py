"""Mechanical checks for the Python reader (the reader).

Each check is AST- or property-based, with zero allowlists, zero skips, and zero pinned counts.
Every failure reports `file:line [rule] ...`.
Includes both-direction self-tests proving each check fails on planted violations and passes on clean code.
"""

from __future__ import annotations

import functools
import inspect
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from omni_parse_bench.reading import classes, reader, ucd
from omni_parse_bench.reading.reader.records import (
    BREAK,
    BULLET,
    IMAGE,
    MARK,
    QTY,
    SPACE,
    SYM,
    WORD,
    WRAP,
    Document,
    Token,
)
from tests.reading.props import oracle
from tests.reading.props import pagegen as g

from . import reader_lint as RL

CLASSES = (BREAK, BULLET, IMAGE, MARK, QTY, SPACE, SYM, WORD, WRAP)
REPO_ROOT = Path(__file__).resolve().parents[2]
PAGES = st.tuples(g.page(), g.STYLES)
ALLOWED_MARKUP = frozenset(classes.FORMAT_MARK_KINDS)


def _format_hits(hits: list[RL.Hit]) -> str:
    return f"{len(hits)} violations:\n" + "\n".join(h.format() for h in hits)


def _drawn_normalized(seq) -> str:
    """Normalize HTML ASCII space runs and line/cell edges (`SEP` -> `\\n`) while preserving
    non-ASCII blanks such as `\\u00a0` and `\\u2003`."""
    out: list[str] = []
    pending_space = False
    pending_sep = False
    for ch in seq:
        if ch == oracle.SEP or ch == "\n":
            if out:
                pending_sep = True
                pending_space = False
        elif ch in (" ", "\t", "\r"):
            if out and not pending_sep:
                pending_space = True
        else:
            if pending_sep:
                out.append("\n")
                pending_sep = False
            elif pending_space:
                out.append(" ")
                pending_space = False
            out.append(ch)
    return "".join(out)


def _here() -> str:
    frame = inspect.currentframe()
    assert frame is not None and frame.f_back is not None
    rel = Path(__file__).resolve().relative_to(REPO_ROOT).as_posix()
    return f"{rel}:{frame.f_back.f_lineno}"


def check_lossless(doc: Document, src: str) -> None:
    joined = "".join(t.text for t in doc.tokens)
    assert joined == doc.text, (
        f"{_here()} [lossless-token-join] joined token text != doc.text: {joined[:80]!r} != {doc.text[:80]!r}"
    )
    pos = 0
    for tok in doc.tokens:
        assert (
            tok.start == pos and tok.end == pos + len(tok.text) and doc.text[tok.start : tok.end] == tok.text
        ), f"{_here()} [lossless-token-spans] bad span ({tok.start}, {tok.end}) at {pos} for {tok.text!r}"
        pos = tok.end
    drawn_str = _drawn_normalized(oracle.drawn(src).items)
    doc_str = _drawn_normalized(doc.text)
    assert doc_str == drawn_str, (
        f"{_here()} [lossless-drawn-text] doc.text != drawn text: {doc_str[:80]!r} != {drawn_str[:80]!r}"
    )


def check_markup(doc: Document, src: str | None = None) -> None:
    drawn_chars = (
        frozenset(ch for ch in oracle.drawn(src).items if len(ch) == 1) if src is not None else None
    )
    for tok in doc.tokens:
        assert tok.cls in CLASSES, f"{_here()} [markup-only-marks] Token.cls {tok.cls!r} not in {CLASSES}"
        for ch in tok.text:
            is_c0_sentinel = ord(ch) < 0x20 and ch not in ("\t", "\n", "\r")
            is_pua_or_obj = ("\ue000" <= ch <= "\uf8ff" or ch == "\ufffc") and (
                drawn_chars is not None and ch not in drawn_chars
            )
            if (is_c0_sentinel and (drawn_chars is None or ch not in drawn_chars)) or is_pua_or_obj:
                raise AssertionError(
                    f"{_here()} [markup-only-marks] in-band sentinel {ch!r} in token {tok.text!r}"
                )
        extra = tok.markup - ALLOWED_MARKUP
        assert not extra, (
            f"{_here()} [markup-only-marks] Token.markup contains non-rendering mark(s) "
            f"{sorted(extra)!r} on token {tok.text!r}"
        )


# ----------------------------------------------------------------------------------- Literal chars


# --------------------------------------------------------------------------------------- Regex


# ------------------------------------------------------------------------------------ Lossless


@pytest.mark.parametrize(
    "src",
    [
        "<textarea>hello world</textarea>",
        "<svg><text>alpha</text></svg>",
        "<select><option>one</option><option>two</option></select>",
        "<title>Doc Title</title><p>Body</p>",
    ],
)
def test_lossless_extra_constructs(src: str):
    """Lossless check over HTML constructs outside `pagegen.PAGES`."""
    check_lossless(reader.read(src), src)


# ------------------------------------------------------------------ markup holds only rendering marks
@example(
    (
        (g.T("\ue000 A"),),
        g.Style(
            entity="dec",
            upper_tags=False,
            single_quotes=False,
            self_close=False,
            drop_end_tags=False,
            wide_space=False,
            tbody=False,
            seed=0,
        ),
    )
)
@example(
    (
        (g.T("\x1f **"),),
        g.Style(
            entity="dec",
            upper_tags=False,
            single_quotes=False,
            self_close=False,
            drop_end_tags=False,
            wide_space=False,
            tbody=False,
            seed=0,
        ),
    )
)
@settings(derandomize=True)
@given(PAGES)
def test_token_markup_only_rendering_marks(pair):
    """Every value in `Token.markup` over generated pages is in `htmltree.MARKUP.values()`."""
    src = g.render(*pair)
    check_markup(reader.read(src), src)


@pytest.mark.parametrize(
    "src",
    [
        "<textarea>hello</textarea>",
        "<svg><text>alpha</text></svg>",
        "<select><option>one</option></select>",
        "<title>Title</title><p>Body</p>",
        "<p>&#57344; A</p>",
        "<p>&#31; **</p>",
        "&#57344;&#32;&#65;",
    ],
)
def test_token_markup_extra_constructs(src: str):
    """Markup check over HTML constructs outside `pagegen.PAGES`, including entity-encoded PUA/C0."""
    check_markup(reader.read(src), src)


def test_pua_and_c0_between_words_never_merge():
    """Metamorphic relation: inserting any non-Wingdings BMP PUA (U+E000..U+F8FF) or C0 control
    (excluding \\t, \\n, \\r) between two space-separated words never merges them and keeps canon tokens."""
    from omni_parse_bench.reading.classes import WINGDINGS_MAP

    base = reader.read("<p>foo bar</p>")
    base_sig = [(t.cls, t.canon) for t in base.tokens]
    assert base_sig == [(WORD, "foo"), (SPACE, " "), (WORD, "bar")]
    for cp in [*range(0x00, 0x20), *range(0xE000, 0xF900)]:
        ch = chr(cp)
        if ch in "\t\n\r" or ch in WINGDINGS_MAP:
            continue
        src = f"<p>foo {ch} bar</p>"
        doc = reader.read(src)
        assert [(t.cls, t.canon) for t in doc.tokens] == base_sig, f"U+{cp:04X}: {doc.tokens!r}"
        check_markup(doc, src)


def test_no_literal_markup_writes():
    """No literal mark strings written into `Token.markup` in `reading/reader/` outside markmap/htmltree."""
    hits = RL.markup_sources(RL.load_sources())
    assert not hits, _format_hits(hits)


# ------------------------------------------------------------------------------------ Duplication




# -------------------------------------------------------------------------------------- Comments




# --------------------------------------------------------------------------------- Function size


# ----------------------------------------------------------------------------------- Magic ints


# --------------------------------------------------------------------------------- Concentration


# ---------------------------------------------------------------------- No duplicates in classes
@functools.cache
def _cached_classes_audit() -> tuple[RL.Hit, ...]:
    return tuple(RL.classes_no_duplicates(classes, ucd))




# ============================================================================== Both-direction self-tests
def test_selftest_literal_characters():
    clean = {
        "reading/classes.py": 'X = "\\u2010"\nY = chr(0x2000)\n',
        "reading/ucd.py": 'Z = "\\x80"\n',
        "reading/tbl.py": '"""Generated by tools/gen.py. Do not edit."""\nT = {0x1234: "a"}\n',
        "reading/ok.py": (
            'ASCII_MAX = 0x7F\ndef f(c: str) -> bool:\n    return ord(c) <= ASCII_MAX and c == "a"\n'
        ),
    }
    assert RL.literal_characters(clean) == []

    bad = {
        "reading/a.py": 'A = "\u2010"\n',
        "reading/b.py": 'B = "\\u2010"\nC = "\\N{HYPHEN}"\nD = "\\200"\n',
        "reading/c.py": "def f(x, c):\n    return chr(x), ord(c) == x, 0b10000000, 0o200\n",
        "reading/d.py": '_S = "-+"\ndef g(c):\n    return c in ("-", "+"), c in {"-", "+"}, c in _S\n',
    }
    hits = RL.literal_characters(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("reading/a.py", 1, "literal-non-ascii"),
        ("reading/b.py", 1, "literal-escape"),
        ("reading/b.py", 1, "literal-non-ascii"),
        ("reading/b.py", 2, "literal-escape"),
        ("reading/b.py", 2, "literal-non-ascii"),
        ("reading/b.py", 3, "literal-escape"),
        ("reading/b.py", 3, "literal-non-ascii"),
        ("reading/c.py", 2, "literal-codepoint"),
        ("reading/c.py", 2, "literal-codepoint"),
        ("reading/c.py", 2, "literal-codepoint"),
        ("reading/c.py", 2, "literal-codepoint"),
        ("reading/d.py", 3, "literal-char-set"),
        ("reading/d.py", 3, "literal-char-set"),
    ]


def test_selftest_regex_compile_home():
    clean = {"reading/classes.py": "import regex\nP = regex.compile('a')\n", "reading/ok.py": "x = 1\n"}
    assert RL.regex_compile_home(clean) == []

    bad = {
        "reading/a.py": "import re\nP = re.compile('a')\n",
        "chain/b.py": "import regex as _regex\nQ = _regex.compile('b')\n",
        "reading/c.py": "from re import compile as rc\nR = rc('c')\n",
    }
    hits = RL.regex_compile_home(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/b.py", 2, "regex-compile-home"),
        ("reading/a.py", 2, "regex-compile-home"),
        ("reading/c.py", 2, "regex-compile-home"),
    ]


def test_selftest_lossless():
    tok = Token(WORD, "ab", "ab", 0, 0, 0, 2, frozenset())
    good_doc = Document(tokens=(tok,), blocks=(), text="ab")
    check_lossless(good_doc, "<p>ab</p>")

    bad_join = Document(tokens=(tok,), blocks=(), text="abc")
    with pytest.raises(AssertionError, match=r"lossless-token-join"):
        check_lossless(bad_join, "<p>abc</p>")

    bad_drawn = Document(tokens=(tok,), blocks=(), text="ab")
    with pytest.raises(AssertionError, match=r"lossless-drawn-text"):
        check_lossless(bad_drawn, "<p>xy</p>")


def test_selftest_markup():
    good_tok = Token(WORD, "a", "a", 0, 0, 0, 1, frozenset({"bold", "sup"}))
    check_markup(Document(tokens=(good_tok,), blocks=(), text="a"))

    bad_tok = Token(WORD, "a", "a", 0, 0, 0, 1, frozenset({"figure"}))
    with pytest.raises(AssertionError, match=r"markup-only-marks"):
        check_markup(Document(tokens=(bad_tok,), blocks=(), text="a"))

    assert RL.markup_sources({"reading/reader/ok.py": "def f(m):\n    return m\n"}) == []
    assert sorted(
        (h.path, h.line, h.rule)
        for h in RL.markup_sources({"reading/reader/bad.py": "def f(t):\n    return t.markup | {'code'}\n"})
    ) == [("reading/reader/bad.py", 2, "markup-only-marks")]
    assert sorted(
        (h.path, h.line, h.rule)
        for h in RL.markup_sources(
            {
                "reading/reader/bad2.py": (
                    "def f(t):\n    return Token('Sym', 'a', 'a', 0, 0, 0, 1, t.markup)\n"
                )
            }
        )
    ) == [("reading/reader/bad2.py", 2, "markup-only-marks")]


def test_selftest_duplication_and_dead_names():
    clean_pkg = {
        "reading/a.py": (
            '__all__ = ["exported_fn", "f", "P1", "P2"]\n'
            "def f(x):\n    y = x + 1\n    return y\n"
            "def exported_fn():\n    return 1\n"
            "class P1:\n    def m(self):\n        ...\n"
            "class P2:\n    def n(self):\n        raise NotImplementedError()\n"
        )
    }
    assert RL.duplicate_functions(clean_pkg) == []
    assert RL.dead_module_names(clean_pkg) == []

    dup_pkg = {
        "reading/a.py": "def f(x):\n    y = x + 1\n    return y\n",
        "chain/b.py": "def g(z):\n    w = z + 1\n    return w\n",
    }
    assert sorted((h.path, h.line, h.rule) for h in RL.duplicate_functions(dup_pkg)) == [
        ("reading/a.py", 1, "duplicate-ast-body"),
    ]
    assert sorted((h.path, h.line, h.rule) for h in RL.dead_module_names(dup_pkg)) == [
        ("chain/b.py", 1, "dead-module-name"),
        ("reading/a.py", 1, "dead-module-name"),
    ]


def test_selftest_scans_cross_package_only():
    """counts references across the whole package (`harness/`, `chain/`) and `tests/`,
    including module-attribute access (`caps.MAX_MARK_RUN`), while unreferenced names stay dead."""
    cross_pkg = {
        "reading/caps.py": "MAX_MARK_RUN = 20\nDEAD = 2\n",
        "reading/reader/tags.py": "MARKDOWN_HTML_BLOCK_TAGS = ('div',)\nTEST_REF = 1\n",
        "chain/cell_build/x.py": (
            "from omni_parse_bench.reading import caps\ndef run():\n    return caps.MAX_MARK_RUN\n"
        ),
        "harness/markdown.py": (
            "from omni_parse_bench.reading.reader.tags import MARKDOWN_HTML_BLOCK_TAGS\n"
            "X = MARKDOWN_HTML_BLOCK_TAGS\n"
        ),
        "tests/reading/test_x.py": (
            "from omni_parse_bench.reading.reader.tags import TEST_REF\n"
            "from omni_parse_bench.chain.cell_build.x import run\n"
            "assert TEST_REF == 1 and run() == 20\n"
        ),
    }
    hits = RL.dead_module_names(cross_pkg)
    assert [(h.path, h.what) for h in hits] == [
        ("reading/caps.py", "DEAD has zero live references"),
    ]
    pkg_sources = RL.load_sources(RL.PKG, include_tests=True)
    assert "harness/markdown.py" in pkg_sources
    assert any(k.startswith("tests/") for k in pkg_sources)


def test_selftest_comments():
    clean = {
        "reading/a.py": (
            '"""Axiom A1 and definition D14 hold here."""\n'
            "def f():\n"
            "    # line 1 (D1)\n"
            "    # line 2 (A6)  # noqa: E501\n"
            "    return 1\n"
        )
    }
    assert RL.inline_comment_blocks(clean) == []
    assert RL.process_ids_in_comments_or_docstrings(clean) == []

    bad = {
        "reading/b.py": (
            '"""Ticket SS1b."""\n'
            "def f():\n"
            "    # line 1\n"
            "    # line 2\n"
            "    # line 3 M462 H2\n"
            "    return 1\n"
        )
    }
    assert sorted((h.path, h.line, h.rule) for h in RL.inline_comment_blocks(bad)) == [
        ("reading/b.py", 3, "comment-block-size"),
    ]
    assert sorted((h.path, h.line, h.rule) for h in RL.process_ids_in_comments_or_docstrings(bad)) == [
        ("reading/b.py", 1, "process-id-in-docstring"),
        ("reading/b.py", 5, "process-id-in-comment"),
    ]

    for fname, comment, pid in (
        ("reading/d1.py", "# m462\n", "m462"),
        ("reading/d2.py", "# ss1b\n", "ss1b"),
        ("reading/d3.py", "# OPB-123\n", "OPB-123"),
        ("reading/d4.py", "# DAT-479\n", "DAT-479"),
        ("reading/d5.py", "# 4eff6954\n", "4eff6954"),
    ):
        assert [
            (h.path, h.line, h.rule) for h in RL.process_ids_in_comments_or_docstrings({fname: comment})
        ] == [(fname, 1, "process-id-in-comment")], pid

    fp_ok = {
        "reading/c.py": (
            '"""SHA-256, MD5, and UTF-8 standard names."""\n'
            "def f():\n"
            "    # SHA-256 MD5 UTF-8\n"
            "    return 1\n"
        )
    }
    assert RL.process_ids_in_comments_or_docstrings(fp_ok) == []
    assert [
        (h.path, h.line, h.rule)
        for h in RL.process_ids_in_comments_or_docstrings({"reading/d6.py": "# c15\n"})
    ] == [("reading/d6.py", 1, "process-id-in-comment")]
    assert [
        (h.path, h.line, h.rule)
        for h in RL.process_ids_in_comments_or_docstrings({"reading/d7.py": "# p11\n"})
    ] == [("reading/d7.py", 1, "process-id-in-comment")]


def test_selftest_schema_name_sets_and_tags():
    """flags char/tag sets outside classes.py, allows unique schema name sets, flags dupes."""
    unique_pkg = {"reading/u.py": "ROLES = frozenset({'word', 'qty', 'sym'})\n"}
    assert RL.literal_characters(unique_pkg) == []

    ascii_str_pkg = {"reading/v.py": "def f(c):\n    return c in 'aeiou'\n"}
    assert [(h.rule, h.path) for h in RL.literal_characters(ascii_str_pkg)] == [
        ("literal-char-set", "reading/v.py")
    ]

    any_tag_pkg = {"reading/t.py": "def f(t):\n    return t in ('div', 'custom_widget')\n"}
    assert [(h.rule, h.path) for h in RL.literal_characters(any_tag_pkg)] == [
        ("literal-char-set", "reading/t.py")
    ]

    char_pkg = {"reading/c.py": "def f(x):\n    return x in ('a', 'b')\n"}
    assert [(h.rule, h.path) for h in RL.literal_characters(char_pkg)] == [
        ("literal-char-set", "reading/c.py")
    ]

    dup_pkg = {
        "reading/a.py": "ROLES = frozenset({'word', 'qty', 'sym'})\n",
        "chain/b.py": "KINDS = frozenset({'word', 'qty', 'sym'})\n",
    }
    assert [(h.rule, h.path) for h in RL.literal_characters(dup_pkg)] == [
        ("duplicate-name-set", "reading/a.py")
    ]


def test_selftest_plain_const_assigns():
    """does not count plain module-level constant assignments as executable top-level logic."""
    const_lines = "\n".join(f"C{i} = {i}" for i in range(90)) + "\n"
    assert RL.function_size({"reading/consts.py": const_lines}) == []
    exec_lines = "\n".join(f"x{i} = foo({i})" for i in range(85)) + "\n"
    assert [(h.path, h.line, h.rule) for h in RL.function_size({"reading/exec_top.py": exec_lines})] == [
        ("reading/exec_top.py", 1, "function-size")
    ]


def test_selftest_function_size():
    ok_body = "\n".join(["    x = 1"] * 78)
    bad_body = "\n".join(["    x = 1"] * 79)
    clean = {"reading/reader/a.py": f"def ok():\n{ok_body}\n    return x\n"}
    assert RL.function_size(clean, max_lines=80) == []

    bad = {"reading/reader/a.py": f"def too_long():\n{bad_body}\n    return x\n"}
    hits = RL.function_size(bad, max_lines=80)
    assert [(h.path, h.line, h.rule) for h in hits] == [("reading/reader/a.py", 1, "function-size")]


def test_selftest_magic_integers():
    clean = {
        "reading/caps.py": "MAX_WRAP = 100\n",
        "reading/tbl.py": '"""Generated by tools/gen.py. Do not edit."""\nT = {42: 99}\n',
        "reading/ok.py": "def f(x: bool) -> int:\n    return -1 if x else (0 if True else 1)\n",
    }
    assert RL.magic_integers(clean) == []

    bad = {
        "reading/a.py": "def f(x):\n    return x < 3\n",
        "chain/b.py": "def g(n):\n    return min(n, 24), list(range(2))\n",
    }
    hits = RL.magic_integers(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/b.py", 2, "magic-integer"),
        ("chain/b.py", 2, "magic-integer"),
        ("reading/a.py", 2, "magic-integer"),
    ]


def test_selftest_concentration():
    clean = {
        "reading/classes.py": 'SIGNS = "+-"\n',
        "reading/ucd.py": 'X = "\\u03a3"\n',
        "reading/tbl.py": '"""Generated by tools/gen.py. Do not edit."""\nT = ("a", "b")\n',
        "reading/ok.py": "from .classes import SIGNS\ndef f(c: str) -> bool:\n    return c in SIGNS\n",
    }
    assert RL.character_class_concentration(clean) == []

    bad = {
        "reading/a.py": 'LOCAL = "+-"\n',
        "chain/b.py": "def f():\n    s = {'(', ')'}\n    return s\n",
        "math/c.py": "import re\nP = re.compile(r'[+-]')\n",
        "reading/d.py": "import unicodedata\ndef is_punct(c):\n    return unicodedata.category(c) == 'Po'\n",
    }
    hits = RL.character_class_concentration(bad)
    assert sorted((h.path, h.line, h.rule) for h in hits) == [
        ("chain/b.py", 2, "char-class-concentration"),
        ("math/c.py", 2, "char-class-concentration"),
        ("reading/a.py", 1, "char-class-concentration"),
        ("reading/d.py", 2, "char-class-concentration"),
    ]


def test_selftest_classes_duplicates():
    import types

    import unicodedata2

    clean_mod = types.SimpleNamespace(
        A_SET=frozenset("abc"),
        B_SET=frozenset("def"),
        SEQ_A="aba",
        SEQ_B="cdc",
        is_ef=lambda c: c in ("e", "f"),
    )
    assert RL.classes_no_duplicates(clean_mod, ucd, "") == []

    join_ctrl = "".join(chr(cp) for cp in range(0x110000) if unicodedata2.category(chr(cp)) == "Zl")
    assert join_ctrl == "\u2028"
    bad_mod = types.SimpleNamespace(
        A_SET=frozenset("abc"),
        ALIAS_SET=frozenset("abc"),
        SEQ_1="aba",
        SEQ_2="aba",
        JOIN_CTRL="\u200c\u200d",
    )
    bad_src = (
        "A_SET = frozenset('abc')\n"
        "ALIAS_SET = A_SET\n"
        "SEQ_1 = 'aba'\n"
        "SEQ_2 = 'aba'\n"
        "JOIN_CTRL = '\\u200c\\u200d'\n"
    )
    hits = RL.classes_no_duplicates(bad_mod, ucd, bad_src)
    rules = {h.rule for h in hits}
    assert {
        "classes-duplicate-membership",
        "classes-duplicate-sequence",
        "classes-enumerated-unicode-prop",
    } <= rules

    import re as _re

    from omni_parse_bench.reading import classes as _classes

    dup_re_mod = types.SimpleNamespace(
        R1=_re.compile(r"[a-z]"),
        R2=_re.compile(r"[a-z]"),
        G1=_re.compile(r"\s?\d+"),
        G2=_re.compile(r"\s?\d+"),
    )
    dup_re_hits = RL.classes_no_duplicates(dup_re_mod, ucd, "")
    assert {h.rule for h in dup_re_hits} == {
        "classes-duplicate-membership",
        "classes-duplicate-sequence",
    }

    math_grammar_mod = types.SimpleNamespace(
        MATH_CURRENCY_RE=_classes.MATH_CURRENCY_RE,
        MATH_ONE_VALUE_RE=_classes.MATH_ONE_VALUE_RE,
        MATH_NEXT_PRICE_RE=_classes.MATH_NEXT_PRICE_RE,
    )
    assert RL.classes_no_duplicates(math_grammar_mod, ucd, "") == []


def test_mutations_recall():
    """Every planted violation form in `reader_lint_mutations` must be caught (100% recall)."""
    from . import reader_lint_mutations as M

    results = M.run_recall()
    for gate, (caught, planted, missed) in results.items():
        assert planted >= 10, f"{gate} has only {planted} mutations (< 10)"
        assert caught == planted, f"{gate} missed {missed} ({caught}/{planted})"


def test_no_false_flags_on_clean_code():
    """Every live-repo false-flag case on clean code must pass clean (0% false-flag rate)."""
    from . import reader_lint_mutations as M

    results = M.run_adversarial_false_flags()
    for gate, (clean, total, flagged) in results.items():
        assert clean == total, f"{gate} false-flagged {flagged} ({total - clean}/{total})"


def test_token_markup_subset_of_format_mark_kinds_on_sup_and_math():
    """Every `Token.markup` (including the tokens a maths span draws and `opt_mark` sites) is a subset of
    `FORMAT_MARK_KINDS`."""
    from omni_parse_bench.reading import reader
    from omni_parse_bench.reading.classes import FORMAT_MARK_KINDS

    allowed = set(FORMAT_MARK_KINDS)
    samples = [
        "<p>⋃<sub>0</sub><sup>1</sup></p>",
        "<p>x<sup>foo bar</sup> y</p>",
        "<p>x<sub>0</sub> x<sup>2</sup></p>",
        "<p><b>$E$</b></p>",
        "<p>10<sup>5</sup> 10⁵</p>",
        "<p><b><i>hello</i></b></p>",
    ]
    for html in samples:
        doc = reader.read(html)
        for tok in doc.tokens:
            assert tok.markup <= allowed, (html, tok)


def test_space_text_only_blanks_and_maths_tokens_have_math_true():
    """Every `Space` token's `text` holds only blank characters, and every token a page that is one maths
    span draws has `math=True` (with `mathblank=False` on `Space`)."""
    from omni_parse_bench.reading import reader
    from omni_parse_bench.reading.reader import SPACE
    from omni_parse_bench.reading.reader.tags import is_blank

    samples = [
        ("<p>$5%+3$</p>", True),
        (r"<p>$CaCl_2 \cdot 6H_2O$</p>", True),
        (r"<p>$\|x\|$</p>", True),
        (r"<p>$a \quad + \quad b$</p>", True),
        (r"<p>$\text{if } x$</p>", True),
        ("<p>a\t b\n c</p>", False),
    ]
    for html, maths in samples:
        doc = reader.read(html)
        for tok in doc.tokens:
            if tok.cls == SPACE:
                assert all(is_blank(ch) for ch in tok.text), (html, tok)
            if maths:
                assert tok.math is True, (html, tok)
                if tok.cls == SPACE:
                    assert tok.mathblank is False, (html, tok)


def test_one_reading_entries():
    """In `chain/`, only `core.py` and `readings.py` call `reader.read`/`reader.tokenize`; no `rules=`."""
    hits = RL.one_reading_entries(RL.load_sources())
    assert not hits, _format_hits(hits)


def test_selftest_one_reading():
    """allows `chain/core.py` and `chain/readings.py` without `rules=` and flags all others."""
    clean = {
        "chain/core.py": "from omni_parse_bench.reading import reader\nt = reader.tokenize('a')\n",
        "chain/readings.py": "from omni_parse_bench.reading import reader\nd = reader.read('<p>a</p>')\n",
    }
    assert RL.one_reading_entries(clean) == []

    bad = {
        "chain/cuts.py": (
            "from omni_parse_bench.reading import reader\n"
            "t = reader.tokenize('a', rules=R)\n"
        ),
        "chain/core.py": "from omni_parse_bench.reading import reader\nt = reader.tokenize('a', rules=R)\n",
        "scorers/x.py": "from omni_parse_bench.reading.reader import read\nd = read('<p>a</p>', rules=R)\n",
    }
    hits = RL.one_reading_entries(bad)
    assert [(h.path, h.line, h.rule) for h in hits] == [
        ("chain/core.py", 2, "one-reading"),
        ("chain/cuts.py", 2, "one-reading"),
        ("chain/cuts.py", 2, "one-reading"),
        ("scorers/x.py", 2, "one-reading"),
    ]


def test_no_token_rewrites():
    """No `Token(...)` construction outside `reading/reader/` and no `Token.replace(...)` anywhere."""
    hits = RL.no_token_rewrites(RL.load_sources())
    assert not hits, _format_hits(hits)


def test_selftest_no_token_rewrites():
    """allows `str.replace` and `Token(...)` in `reading/reader/`, flags `Token.replace` anywhere."""
    clean = {
        "reading/reader/builder.py": "t = Token('Word', 'a', 'a', 0, 0, 0, 1, frozenset())\n",
        "chain/ok.py": "def f(s: str) -> str:\n    return s.replace('a', 'b')\n",
    }
    assert RL.no_token_rewrites(clean) == []

    bad = {
        "chain/a.py": "t = Token('Word', 'a', 'a', 0, 0, 0, 1, frozenset())\n",
        "chain/b.py": "def f(tok: Token):\n    return tok.replace(cls='Sym', canon='b')\n",
        "chain/c.py": "def g(x):\n    return x.replace(inline_mark=True)\n",
        "chain/d.py": "def h(tok):\n    return reclassify(tok, cls='Sym')\n",
        "chain/e.py": "def k(tok: Token):\n    return dataclasses.replace(tok, text='b')\n",
        "chain/f.py": "def m(tok: Token):\n    return replace(tok, colspan=2)\n",
        "reading/reader/g.py": "def n(tok: Token):\n    return tok.replace(wrap_ok=True)\n",
        "reading/reader/h.py": "def p(tok: Token):\n    return dataclasses.replace(tok, start=0)\n",
        "reading/reader/i.py": "def q(tok):\n    return reclassify(tok, cls='Sym')\n",
    }
    hits = RL.no_token_rewrites(bad)
    assert [(h.path, h.line, h.rule) for h in hits] == [
        ("chain/a.py", 1, "no-token-rewrites"),
        ("chain/b.py", 2, "no-token-rewrites"),
        ("chain/c.py", 2, "no-token-rewrites"),
        ("chain/d.py", 2, "no-token-rewrites"),
        ("chain/e.py", 2, "no-token-rewrites"),
        ("chain/f.py", 2, "no-token-rewrites"),
        ("reading/reader/g.py", 2, "no-token-rewrites"),
        ("reading/reader/h.py", 2, "no-token-rewrites"),
        ("reading/reader/i.py", 2, "no-token-rewrites"),
    ]


def test_reader_public_imports_only():
    """`chain/`, `tables/`, `scorers/` may import only `read`, `tokenize`, and record classes."""
    hits = RL.reader_public_imports_only(RL.load_sources())
    assert not hits, _format_hits(hits)


def test_selftest_reader_public_imports_only():
    """allows `read`, `tokenize`, and record classes; flags internal reader helpers/submodules."""
    clean = {
        "chain/core.py": "from omni_parse_bench.reading.reader import WORD, Token, tokenize\n",
        "chain/readings.py": "from omni_parse_bench.reading.reader import Document, read\n",
        "scorers/unit_tests/ops.py": "from omni_parse_bench.reading.reader.records import BULLET\n",
        "scorers/unit_tests/runners.py": "from omni_parse_bench.reading.reader import number_claim\n",
    }
    assert RL.reader_public_imports_only(clean) == []

    bad = {
        "chain/core.py": "from ..reading.reader.case_fractions import case_fractions\n",
        "chain/cuts.py": "from ..reading.reader import qtyscan\n",
        "scorers/unit_tests/runners.py": "from omni_parse_bench.reading.reader import numtext\n",
        "tables/__init__.py": "from omni_parse_bench.reading.reader import markmap\n",
        "chain/r.py": "from omni_parse_bench.reading.reader import RULES, IMAGE_MARK\n",
    }
    hits = RL.reader_public_imports_only(bad)
    assert [(h.path, h.line, h.rule) for h in hits] == [
        ("chain/core.py", 1, "reader-import"),
        ("chain/cuts.py", 1, "reader-import"),
        ("chain/r.py", 1, "reader-import"),
        ("chain/r.py", 1, "reader-import"),
        ("scorers/unit_tests/runners.py", 1, "reader-import"),
        ("tables/__init__.py", 1, "reader-import"),
    ]


def test_module_attributes_resolve():
    """Every `mod.attr` access on an imported package module resolves statically."""
    hits = RL.module_attributes_resolve(RL.load_sources(RL.PKG, include_tests=True))
    assert not hits, _format_hits(hits)


def test_selftest_module_attributes_resolve():
    """passes valid module attributes and catches missing ones in package and tests."""
    clean = {
        "reading/ucd.py": "def nfkc(s: str) -> str:\n    return s\n",
        "reading/caps.py": "MAX_MARK_RUN = 20\n",
        "chain/cell_build/words.py": (
            "from omni_parse_bench.reading import caps, ucd\n"
            "def f(s: str) -> tuple[str, int]:\n    return ucd.nfkc(s), caps.MAX_MARK_RUN\n"
        ),
        "tests/reading/test_x.py": (
            "from omni_parse_bench.reading import ucd\n"
            "def f():\n    ucd = object()\n    return ucd.write_text('x')\n"
            "assert ucd.nfkc('a') == 'a'\n"
        ),
    }
    assert RL.module_attributes_resolve(clean) == []

    bad = {
        "reading/ucd.py": "def nfc(s: str) -> str:\n    return s\n",
        "reading/caps.py": "MAX_TEXT = 100\n",
        "chain/cell_build/words.py": (
            "from omni_parse_bench.reading import caps, ucd\n"
            "def f(s: str) -> tuple[str, int]:\n    return ucd.nfkc(s), caps.MAX_MARK_RUN\n"
        ),
        "tests/reading/test_x.py": (
            "from omni_parse_bench.reading import ucd\nassert ucd.missing('a')\n"
        ),
    }
    hits = RL.module_attributes_resolve(bad)
    assert [(h.path, h.what) for h in hits] == [
        ("chain/cell_build/words.py", "ucd.nfkc not in reading.ucd"),
        ("chain/cell_build/words.py", "caps.MAX_MARK_RUN not in reading.caps"),
        ("tests/reading/test_x.py", "ucd.missing not in reading.ucd"),
    ]
