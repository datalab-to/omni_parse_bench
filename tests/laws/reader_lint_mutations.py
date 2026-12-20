"""Mutation recall harness for the Python reader mechanical checks.

Generates >= 10 distinct planted-violation forms per check and verifies every single one is caught.
Run directly (`python -m tests.laws.reader_lint_mutations`) or via `pytest`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from omni_parse_bench.reading.reader.records import BULLET, SPACE, SYM, WORD, Document, Token
from tests.laws import reader_lint as RL
from tests.laws import test_reader_gates as G


@dataclass(frozen=True)
class Mutation:
    gate: str
    form: str
    check: Callable[[], bool]  # returns True iff the violation is caught


def _gate1_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("non_ascii_str", {"reading/m.py": 'X = "\u2013"\n'}),
        ("non_ascii_fstring", {"reading/m.py": 'def f(y):\n    return f"a\u2014{y}b"\n'}),
        ("escape_u4", {"reading/m.py": 'X = "\\u2010"\n'}),
        ("escape_U8", {"reading/m.py": 'X = "\\U0001D400"\n'}),
        ("escape_x2", {"reading/m.py": 'X = "\\x80"\n'}),
        ("escape_named", {"reading/m.py": 'X = "\\N{EM DASH}"\n'}),
        ("escape_octal", {"reading/m.py": 'X = "\\200"\n'}),
        ("escape_nested_fstring", {"reading/m.py": 'def f(y):\n    return f"{y}\\u2010"\n'}),
        ("chr_var", {"reading/m.py": "def f(x):\n    return chr(x)\n"}),
        ("chr_expr", {"reading/m.py": "X = chr(0x2000 + 1)\n"}),
        ("hex_codepoint", {"reading/m.py": "X = 0x2010\n"}),
        ("bin_codepoint", {"reading/m.py": "X = 0b10000000\n"}),
        ("oct_codepoint", {"reading/m.py": "X = 0o200\n"}),
        ("ord_dynamic", {"reading/m.py": "def f(c, x):\n    return ord(c) == x\n"}),
        ("in_str_set", {"reading/m.py": "def f(c):\n    return c in '.,;:'\n"}),
        ("in_tuple_set", {"reading/m.py": "def f(c):\n    return c in ('-', '+')\n"}),
        ("in_set_literal", {"reading/m.py": "def f(c):\n    return c in {'(', ')'}\n"}),
        ("assigned_str_set", {"reading/m.py": "_S = '0123456789'\ndef f(c):\n    return c in _S\n"}),
        ("maketrans_mul", {"reading/m.py": "T = str.maketrans('0123456789', '0123456789' * 1)\n"}),
        ("strip_set", {"reading/m.py": "def f(s):\n    return s.lstrip('.,;:')\n"}),
        ("dict_key_set", {"reading/m.py": "def f(c):\n    return c in {'+': 1, '-': 1}\n"}),
        ("tuple_call_set", {"reading/m.py": "_P = tuple('+-*')\ndef f(c):\n    return c in _P\n"}),
        ("bitor_set", {"reading/m.py": "_P = set('+-') | set('*/')\ndef f(c):\n    return c in _P\n"}),
        ("split_punct_set", {"reading/m.py": "def f(s):\n    return s.strip('.,:')\n"}),
        ("ord_gt_127", {"reading/m.py": "def f(c):\n    return ord(c) > 127\n"}),
        (
            "from_re_match_class",
            {"reading/m.py": "from re import match\ndef f(s):\n    return match(r'[.,;:]', s)\n"},
        ),
        (
            "nested_regex_bracket",
            {"reading/m.py": "import regex\ndef f(s):\n    return regex.match(r'[[.,]--[;]]', s)\n"},
        ),
        ("or_chain_char_set", {"reading/m.py": "def f(c):\n    return c == '+' or c == '-'\n"}),
        ("unicodedata_lookup", {"reading/m.py": "import unicodedata\nX = unicodedata.lookup('EM DASH')\n"}),
        ("html_unescape", {"reading/m.py": "import html\nX = html.unescape('&mdash;')\n"}),
        ("bytes_fromhex", {"reading/m.py": "X = bytes.fromhex('e28094').decode('utf-8')\n"}),
    ]
    return [
        Mutation("gate1", form, lambda src=src: len(RL.literal_characters(src)) > 0) for form, src in cases
    ]


def _gate2_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("re_compile", {"reading/m.py": "import re\nP = re.compile('a')\n"}),
        ("regex_compile", {"reading/m.py": "import regex\nP = regex.compile('a')\n"}),
        ("re_alias", {"reading/m.py": "import re as _re\nP = _re.compile('a')\n"}),
        ("regex_alias", {"reading/m.py": "import regex as _regex\nP = _regex.compile('a')\n"}),
        ("from_re_compile", {"reading/m.py": "from re import compile\nP = compile('a')\n"}),
        ("from_regex_compile", {"reading/m.py": "from regex import compile\nP = compile('a')\n"}),
        ("from_re_alias", {"reading/m.py": "from re import compile as rc\nP = rc('a')\n"}),
        ("from_regex_alias", {"reading/m.py": "from regex import compile as rxc\nP = rxc('a')\n"}),
        ("chain_re_compile", {"chain/m.py": "import re\nP = re.compile('a')\n"}),
        ("nested_fn_compile", {"reading/reader/m.py": "import re\ndef f():\n    return re.compile('a')\n"}),
        ("assigned_compile", {"reading/m.py": "import re\n_c = re.compile\nP = _c('a')\n"}),
        ("getattr_compile", {"reading/m.py": "import re\nP = getattr(re, 'compile')('a')\n"}),
    ]
    return [
        Mutation("gate2", form, lambda src=src: len(RL.regex_compile_home(src)) > 0) for form, src in cases
    ]


def _gate3_mutations() -> list[Mutation]:
    def _caught(doc: Document, html: str) -> bool:
        try:
            G.check_lossless(doc, html)
            return False
        except AssertionError:
            return True

    t_ab = Token(WORD, "ab", "ab", 0, 0, 0, 2, frozenset())
    t_a = Token(WORD, "a", "a", 0, 0, 0, 1, frozenset())
    t_b = Token(WORD, "b", "b", 0, 0, 1, 2, frozenset())
    t_empty = Token(BULLET, "", "1.", 0, 0, 0, 0, frozenset())
    t_folded = Token(SYM, "²", "2", 0, 0, 0, 1, frozenset())
    t_reordered = Token(WORD, "$7", "7$", 0, 0, 0, 2, frozenset())
    t_sp = Token(SPACE, " ", " ", 0, 0, 1, 2, frozenset())

    cases: list[tuple[str, Document, str]] = [
        ("joined_shorter_than_doc", Document(tokens=(t_a,), blocks=(), text="ab"), "<p>ab</p>"),
        ("joined_longer_than_doc", Document(tokens=(t_a, t_b), blocks=(), text="a"), "<p>a</p>"),
        ("bullet_gap_in_doc", Document(tokens=(t_empty,), blocks=(), text="1."), "<ol><li></li></ol>"),
        ("folded_superscript", Document(tokens=(t_folded,), blocks=(), text="²"), "<p><sup>2</sup></p>"),
        ("reordered_currency", Document(tokens=(t_reordered,), blocks=(), text="$7"), "<p>7$</p>"),
        ("dropped_char", Document(tokens=(t_a,), blocks=(), text="a"), "<p>ab</p>"),
        ("inserted_char", Document(tokens=(t_ab,), blocks=(), text="ab"), "<p>a</p>"),
        ("extra_space_token", Document(tokens=(t_a, t_sp, t_b), blocks=(), text="a b"), "<p>ab</p>"),
        ("missing_space_token", Document(tokens=(t_ab,), blocks=(), text="ab"), "<p>a b</p>"),
        (
            "mutated_math_text",
            Document(
                tokens=(Token(WORD, "x", "x", 0, 0, 0, 1, frozenset(), math=True),),
                blocks=(),
                text="x",
            ),
            "<p>$y$</p>",
        ),
    ]
    return [Mutation("gate3", form, lambda d=d, h=h: _caught(d, h)) for form, d, h in cases]


def _gate4_mutations() -> list[Mutation]:
    def _caught(doc: Document) -> bool:
        try:
            G.check_markup(doc)
            return False
        except AssertionError:
            return True

    bad_tags = [
        "figure",
        "figureregion",
        "tablecaption",
        "inline_mark",
        "folded_dash",
        "opt_mark",
        "sign_after",
        "typo_dash",
        "colspan2",
        "comb:0",
    ]
    return [
        Mutation(
            "gate4",
            f"markup_{tag}",
            lambda tag=tag: _caught(
                Document(tokens=(Token(WORD, "a", "a", 0, 0, 0, 1, frozenset({tag})),), blocks=(), text="a")
            ),
        )
        for tag in bad_tags
    ]


def _gate5a_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        (
            "identical_same_file",
            {"reading/m.py": "def f(x):\n    return x + 1\ndef g(x):\n    return x + 1\n"},
        ),
        (
            "alpha_renamed_arg",
            {"reading/m.py": "def f(x):\n    return x + 1\ndef g(y):\n    return y + 1\n"},
        ),
        (
            "alpha_renamed_local",
            {
                "reading/m.py": (
                    "def f(x):\n    a = x + 1\n    return a\ndef g(y):\n    b = y + 1\n    return b\n"
                )
            },
        ),
        (
            "cross_module_reading_chain",
            {"reading/m.py": "def f(x):\n    return x * 2\n", "chain/n.py": "def g(z):\n    return z * 2\n"},
        ),
        (
            "different_docstrings",
            {
                "reading/m.py": (
                    'def f(x):\n    """A."""\n    return x\ndef g(y):\n    """B."""\n    return y\n'
                )
            },
        ),
        (
            "async_functions",
            {"reading/m.py": ("async def f(x):\n    return await x\nasync def g(y):\n    return await y\n")},
        ),
        (
            "if_else_branch",
            {
                "reading/m.py": (
                    "def f(x):\n    if x:\n        return 1\n    return 0\n"
                    "def g(z):\n    if z:\n        return 1\n    return 0\n"
                )
            },
        ),
        (
            "list_comp",
            {
                "reading/m.py": (
                    "def f(xs):\n    return [x + 1 for x in xs]\ndef g(ys):\n    return [y + 1 for y in ys]\n"
                )
            },
        ),
        (
            "tuple_unpack",
            {
                "reading/m.py": (
                    "def f(p):\n    a, b = p\n    return a + b\ndef g(q):\n    u, v = q\n    return u + v\n"
                )
            },
        ),
        (
            "methods_in_classes",
            {
                "reading/m.py": (
                    "class A:\n    def m(self, x):\n        return x\n"
                    "class B:\n    def n(self, y):\n        return y\n"
                )
            },
        ),
        (
            "except_handler_name",
            {
                "reading/m.py": (
                    "def f(x):\n    try:\n        return int(x)\n"
                    "    except ValueError as e1:\n        return e1\n"
                    "def g(y):\n    try:\n        return int(y)\n"
                    "    except ValueError as e2:\n        return e2\n"
                )
            },
        ),
    ]
    return [
        Mutation("gate5a", form, lambda src=src: len(RL.duplicate_functions(src)) > 0) for form, src in cases
    ]


def _gate5b_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("dead_fn", {"reading/m.py": "def unused():\n    return 1\n"}),
        ("dead_async_fn", {"reading/m.py": "async def unused():\n    return 1\n"}),
        ("dead_class", {"reading/m.py": "class Unused:\n    pass\n"}),
        ("dead_const", {"reading/m.py": "UNUSED = 42\n"}),
        ("dead_ann_const", {"reading/m.py": "UNUSED: int = 42\n"}),
        (
            "dead_private_name_shadowed_elsewhere",
            {"reading/m.py": "_X = 1\n", "chain/n.py": "_X = 2\nY = _X\n"},
        ),
        (
            "dead_public_name",
            {"reading/m.py": "WRAPS = 1\n"},
        ),
        (
            "dead_fn_shadowed_in_other_mod",
            {
                "reading/m.py": "def _prose():\n    return 1\n",
                "chain/n.py": "def _prose():\n    return 2\nZ = _prose()\n",
            },
        ),
        ("dead_in_chain", {"chain/m.py": "DEAD_CHAIN = 'x'\n"}),
        ("dead_multi_assign", {"reading/m.py": "A = B = 1\nZ = A\n"}),
        (
            "self_recursive_dead",
            {"reading/m.py": "def _dead(n):\n    return _dead(n - 1) if n else 0\n"},
        ),
        (
            "unused_import_in_chain",
            {
                "reading/m.py": "def f():\n    return 1\n",
                "chain/n.py": "from omni_parse_bench.reading.m import f\n",
            },
        ),
    ]
    return [Mutation("gate5b", form, lambda s=s: len(RL.dead_module_names(s)) > 0) for form, s in cases]


def _gate6a_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("three_line_top", {"reading/m.py": "def f():\n    # a\n    # b\n    # c\n    return 1\n"}),
        ("four_line_top", {"reading/m.py": "def f():\n    # a\n    # b\n    # c\n    # d\n    return 1\n"}),
        ("three_line_indented", {"reading/m.py": "def f():\n    # a\n    # b\n    # c\n    return 1\n"}),
        ("inline_plus_two_below", {"reading/m.py": "x = 1  # a\n    # b\n    # c\ny = 2\n"}),
        (
            "two_above_plus_inline",
            {"reading/m.py": "def f():\n    # a\n    # b\n    # c\n    x = 1  # d\n    return x\n"},
        ),
        ("three_line_in_chain", {"chain/m.py": "def f():\n    # a\n    # b\n    # c\n    return 1\n"}),
        ("three_line_in_scorers", {"scorers/m.py": "def f():\n    # a\n    # b\n    # c\n    return 1\n"}),
        ("three_line_empty_hashes", {"reading/m.py": "def f():\n    #\n    #\n    #\n    return 1\n"}),
        (
            "five_line_divider",
            {
                "reading/m.py": (
                    "def f():\n    # ---\n    # title\n    # desc\n    # more\n    # ---\n    return 1\n"
                )
            },
        ),
        (
            "ten_line_block",
            {"reading/m.py": "def f():\n" + "".join(f"    # {i}\n" for i in range(10)) + "    return 1\n"},
        ),
        (
            "blank_line_split_block",
            {"reading/m.py": "def f():\n    # 1\n    # 2\n\n    # 3\n    # 4\n    return 1\n"},
        ),
        (
            "bare_multiline_str",
            {
                "reading/m.py": (
                    'def f():\n    """1\n    2\n    3\n    """\n'
                    '    x = 1\n    """a\n    b\n    c\n    """\n    return x\n'
                )
            },
        ),
    ]
    return [
        Mutation("gate6a", form, lambda src=src: len(RL.inline_comment_blocks(src)) > 0)
        for form, src in cases
    ]


def _gate6b_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("comment_M462", {"reading/m.py": "# per M462\nx = 1\n"}),
        ("comment_H2", {"reading/m.py": "# H2 fix\nx = 1\n"}),
        ("comment_SS1b", {"reading/m.py": "# SS1b rule\nx = 1\n"}),
        ("comment_N1", {"reading/m.py": "# N1\nx = 1\n"}),
        ("comment_W2a", {"reading/m.py": "# W2a\nx = 1\n"}),
        ("module_doc_M462", {"reading/m.py": '"""Fix M462."""\nx = 1\n'}),
        ("fn_doc_SS1b", {"reading/m.py": 'def f():\n    """See SS1b."""\n    return 1\n'}),
        ("class_doc_H2", {"reading/m.py": 'class C:\n    """Per H2."""\n    pass\n'}),
        ("async_fn_doc_B7", {"reading/m.py": 'async def f():\n    """Rule B7."""\n    return 1\n'}),
        ("chain_comment_D15", {"chain/m.py": "# D15 is not in laws.md\nx = 1\n"}),
        ("hyphenated_OPB123", {"reading/m.py": "# OPB-123\nx = 1\n"}),
        ("multi_suffix_M462ab", {"reading/m.py": "# M462ab\nx = 1\n"}),
        ("underscore_M462_fix", {"reading/m.py": "# M462_fix\nx = 1\n"}),
    ]
    return [
        Mutation("gate6b", form, lambda src=src: len(RL.process_ids_in_comments_or_docstrings(src)) > 0)
        for form, src in cases
    ]


def _gate7_mutations() -> list[Mutation]:
    def _fn(lines: int, async_: bool = False, cls: bool = False, name: str = "f") -> str:
        body = "\n".join(["    x = 1"] * (lines - 2))
        if cls:
            cbody = "\n".join(["        x = 1"] * (lines - 2))
            return f"class C:\n    def {name}(self):\n{cbody}\n        return x\n"
        kw = "async def" if async_ else "def"
        return f"{kw} {name}():\n{body}\n    return x\n"

    cases: list[tuple[str, dict[str, str]]] = [
        ("fn_81_lines", {"reading/reader/m.py": _fn(81)}),
        ("fn_100_lines", {"reading/reader/m.py": _fn(100)}),
        ("async_fn_81_lines", {"reading/reader/m.py": _fn(81, async_=True)}),
        ("method_81_lines", {"reading/reader/m.py": _fn(81, cls=True)}),
        (
            "fn_with_docstring_81",
            {
                "reading/reader/m.py": (
                    'def f():\n    """doc"""\n' + "\n".join(["    x = 1"] * 80) + "\n    return x\n"
                )
            },
        ),
        (
            "fn_with_comments_81",
            {
                "reading/reader/m.py": (
                    "def f():\n" + "\n".join(["    # c\n    x = 1"] * 80) + "\n    return x\n"
                )
            },
        ),
        (
            "nested_fn_81",
            {"reading/reader/m.py": ("def outer():\n" + "\n".join(["    x = 1"] * 79) + "\n    return x\n")},
        ),
        ("dunder_init_81", {"reading/reader/m.py": _fn(81, cls=True, name="__init__")}),
        ("subpkg_fn_81", {"reading/reader/sub/m.py": _fn(81)}),
        ("fn_200_lines", {"reading/reader/m.py": _fn(200)}),
    ]
    return [
        Mutation("gate7", form, lambda src=src: len(RL.function_size(src, max_lines=80)) > 0)
        for form, src in cases
    ]


def _gate8_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("int_2_cmp", {"reading/m.py": "def f(x):\n    return x == 2\n"}),
        ("int_3_threshold", {"reading/reader/m.py": "def f(j, i):\n    return j - i < 3\n"}),
        ("int_neg_2_cmp", {"reading/m.py": "def f(x):\n    return x != -2\n"}),
        ("int_min_bound", {"reading/reader/m.py": "def f(n):\n    return min(n, 24)\n"}),
        ("int_1000_cmp", {"reading/reader/m.py": "def f(n):\n    return n > 1000\n"}),
        ("int_20_000_cmp", {"reading/reader/m.py": "def f(n):\n    return n <= 20_000\n"}),
        ("int_in_chain_cmp", {"chain/m.py": "def f(k):\n    return k >= 5\n"}),
        ("int_max_bound", {"reading/m.py": "def f(n):\n    return max(n, 4)\n"}),
        ("int_range_bound", {"reading/m.py": "def f():\n    return list(range(2, 5))\n"}),
        ("int_hex_ff_cmp", {"chain/m.py": "def f(m):\n    return m == 0xFF\n"}),
        ("int_len_compare", {"reading/m.py": "def f(xs):\n    return len(xs) >= 3\n"}),
    ]
    return [Mutation("gate8", form, lambda src=src: len(RL.magic_integers(src)) > 0) for form, src in cases]


def _gate9_mutations() -> list[Mutation]:
    cases: list[tuple[str, dict[str, str]]] = [
        ("mod_str_set", {"reading/m.py": '_S = "+-"\n'}),
        ("mod_frozenset", {"chain/m.py": "_S = frozenset('.,')\n"}),
        ("mod_tuple_chars", {"math/m.py": "_S = ('(', ')')\n"}),
        ("fn_set_literal", {"reading/m.py": "def f():\n    s = {'+', '-'}\n    return s\n"}),
        ("fn_set_call", {"reading/m.py": "def f():\n    return set('0123456789')\n"}),
        ("compiled_re_class", {"reading/m.py": "import re\nP = re.compile(r'[+-]')\n"}),
        ("compiled_regex_prop", {"math/m.py": "import regex\nP = regex.compile(r'\\p{Nd}')\n"}),
        ("pred_ord", {"reading/m.py": "def is_cjk(c):\n    return 0x3000 <= ord(c) <= 0x303F\n"}),
        (
            "pred_unicodedata",
            {"chain/m.py": "import unicodedata\ndef is_p(c):\n    return unicodedata.category(c) == 'Po'\n"},
        ),
        (
            "pred_fullmatch",
            {"reading/m.py": "import re\ndef is_d(c):\n    return bool(re.fullmatch(r'\\d', c))\n"},
        ),
    ]
    return [
        Mutation("gate9", form, lambda src=src: len(RL.character_class_concentration(src)) > 0)
        for form, src in cases
    ]


def _gate10_mutations() -> list[Mutation]:
    import types

    from omni_parse_bench.reading import ucd

    def _caught(mod, src: str) -> bool:
        return len(RL.classes_no_duplicates(mod, ucd, src)) > 0

    cases: list[tuple[str, object, str]] = [
        ("alias_set", types.SimpleNamespace(A=frozenset("abc"), B=frozenset("abc")), ""),
        ("dup_str_set", types.SimpleNamespace(A="abc", B="cba"), ""),
        ("dup_predicate", types.SimpleNamespace(is_a=lambda c: c in "abc", is_b=lambda c: c in "cba"), ""),
        (
            "dup_two_predicates",
            types.SimpleNamespace(is_a=lambda c: c in "012", is_b=lambda c: c in "210"),
            "",
        ),
        (
            "dup_regex_and_regex",
            types.SimpleNamespace(
                R1=__import__("re").compile(r"[012]"), R2=__import__("re").compile(r"[210]")
            ),
            "",
        ),
        ("dup_sequence_str", types.SimpleNamespace(S1="aba", S2="aba"), ""),
        ("enum_join_ctrl", types.SimpleNamespace(JC="\u200c\u200d"), "JC = '\\u200c\\u200d'\n"),
        (
            "enum_bidi_ctrl",
            types.SimpleNamespace(
                BC="\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
            ),
            "BC = '\\u061c\\u200e\\u200f\\u202a\\u202b\\u202c\\u202d\\u202e\\u2066\\u2067\\u2068\\u2069'\n",
        ),
        (
            "enum_pat_ws",
            types.SimpleNamespace(PW="\t\n\x0b\x0c\r \x85\u200e\u200f\u2028\u2029"),
            "PW = '\\t\\n\\x0b\\x0c\\r \\x85\\u200e\\u200f\\u2028\\u2029'\n",
        ),
        ("dup_private_set", types.SimpleNamespace(_A=frozenset("xyz"), _B=frozenset("xyz")), ""),
    ]
    return [Mutation("gate10", form, lambda m=m, s=s: _caught(m, s)) for form, m, s in cases]


def _natural_bypasses() -> list[Mutation]:
    """All 28 NATURAL bypasses on clean code (planted violations; must be caught)."""

    def _lossless_caught(doc: Document, html: str) -> bool:
        try:
            G.check_lossless(doc, html)
            return False
        except AssertionError:
            return True

    def _markup_caught(doc: Document, html: str | None = None) -> bool:
        try:
            G.check_markup(doc, html)
            return False
        except AssertionError:
            return True

    t_a = Token(WORD, "a", "a", 0, 0, 0, 1, frozenset())
    t_sp = Token(SPACE, " ", " ", 0, 0, 1, 2, frozenset())
    t_b = Token(WORD, "b", "b", 0, 0, 2, 3, frozenset())
    t_bad_span = Token(WORD, "b", "b", 0, 0, 0, 2, frozenset())
    t_sentinel = Token(WORD, "a\x00", "a\x00", 0, 0, 0, 2, frozenset())
    t_nonrender = Token(WORD, "a", "a", 0, 0, 0, 1, frozenset({"figure"}))
    long_fn = "def f():\n" + "\n".join(["    x = 1"] * 80) + "\n    return x\n"

    return [
        # (5 NATURAL)
        Mutation(
            "gate1",
            "rt_nat_g1_letter_char_sets",
            lambda: (
                len(
                    RL.literal_characters(
                        {"reading/m.py": "def f(c):\n    return c in 'IVXLCDM' or c in 'eE+-'\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_nat_g1_not_ord_le_127",
            lambda: (
                len(RL.literal_characters({"reading/m.py": "def f(c):\n    return not (ord(c) <= 127)\n"}))
                > 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_nat_g1_keyword_args",
            lambda: (
                len(
                    RL.literal_characters(
                        {
                            "reading/m.py": (
                                "import re\ndef f(s):\n    return re.match(pattern=r'[.,;:]', string=s)\n"
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_nat_g1_loop_comp_charset",
            lambda: (
                len(
                    RL.literal_characters(
                        {"reading/m.py": "def f(c):\n    return any(c == x for x in ('+', '-'))\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_nat_g1_math_literal",
            lambda: len(RL.literal_characters({"math/m.py": 'X = "\u2014"\n'})) > 0,
        ),
        # (2 NATURAL)
        Mutation(
            "gate2",
            "rt_nat_g2_re_search_direct",
            lambda: (
                len(
                    RL.regex_compile_home(
                        {"reading/m.py": "import re\ndef f(s):\n    return re.search(r'\\d+', s)\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate2",
            "rt_nat_g2_math_or_scorers_compile",
            lambda: len(RL.regex_compile_home({"math/m.py": "import re\nP = re.compile(r'\\d+')\n"})) > 0,
        ),
        # (5 NATURAL)
        Mutation(
            "gate3",
            "rt_nat_g3_nbsp_replaced_with_space",
            lambda: _lossless_caught(
                Document(tokens=(t_a, t_sp, t_b), blocks=(), text="a b"), "<p>a\u00a0b</p>"
            ),
        ),
        Mutation(
            "gate3",
            "rt_nat_g3_merged_lines",
            lambda: _lossless_caught(
                Document(tokens=(t_a, t_sp, t_b), blocks=(), text="a b"), "<p>a</p><p>b</p>"
            ),
        ),
        Mutation(
            "gate3",
            "rt_nat_g3_bad_token_spans",
            lambda: _lossless_caught(Document(tokens=(t_a, t_bad_span), blocks=(), text="ab"), "<p>ab</p>"),
        ),
        Mutation(
            "gate3",
            "rt_nat_g3_wrongly_hidden_text",
            lambda: _lossless_caught(Document(tokens=(), blocks=(), text=""), "<p>visible</p>"),
        ),
        Mutation(
            "gate3",
            "rt_nat_g3_dropped_textarea_text",
            lambda: _lossless_caught(Document(tokens=(), blocks=(), text=""), "<textarea>abc</textarea>"),
        ),
        # (3 NATURAL)
        Mutation(
            "gate4",
            "rt_nat_g4_inband_sentinel",
            lambda: _markup_caught(Document(tokens=(t_sentinel,), blocks=(), text="a\x00"), "<p>a</p>"),
        ),
        Mutation(
            "gate4",
            "rt_nat_g4_overloaded_allowed_markup",
            lambda: (
                len(
                    RL.markup_sources(
                        {"reading/reader/m.py": "def f(tok):\n    return tok.markup | {'code'}\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate4",
            "rt_nat_g4_nonrendering_mark_other_construct",
            lambda: _markup_caught(Document(tokens=(t_nonrender,), blocks=(), text="a"), "<svg>a</svg>"),
        ),
        # (2 NATURAL)
        Mutation(
            "gate5a",
            "rt_nat_g5a_syntactic_variation",
            lambda: (
                len(
                    RL.duplicate_functions(
                        {
                            "reading/m.py": (
                                "def f(x):\n    return x + 1\ndef g(y):\n    z = y + 1\n    return z\n"
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate5a",
            "rt_nat_g5a_dup_lambda_or_table",
            lambda: (
                len(
                    RL.duplicate_functions(
                        {
                            "reading/m.py": "T1 = {'a': 1, 'b': 2, 'c': 3}\n",
                            "chain/n.py": "T2 = {'a': 1, 'b': 2, 'c': 3}\n",
                        }
                    )
                )
                > 0
            ),
        ),
        # (4 NATURAL)
        Mutation(
            "gate5b",
            "rt_nat_g5b_mutually_recursive_dead",
            lambda: (
                len(
                    RL.dead_module_names(
                        {"reading/m.py": "def _a():\n    return _b()\ndef _b():\n    return _a()\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate5b",
            "rt_nat_g5b_unused_import",
            lambda: (
                len(
                    RL.dead_module_names(
                        {
                            "reading/a.py": "def _dead():\n    return 1\n",
                            "reading/b.py": "from omni_parse_bench.reading.a import _dead\n",
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate5b",
            "rt_nat_g5b_dead_called_by_dead",
            lambda: (
                len(
                    RL.dead_module_names(
                        {
                            "reading/m.py": (
                                "def _caller():\n    return _callee()\ndef _callee():\n    return 1\n"
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate5b",
            "rt_nat_g5b_dead_nested_or_if_false",
            lambda: (
                len(
                    RL.dead_module_names(
                        {
                            "reading/m.py": (
                                "__all__ = ['f']\ndef f():\n"
                                "    def _nested():\n        return 1\n"
                                "    if False:\n        return 2\n    return 0\n"
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        # (1 NATURAL)
        Mutation(
            "gate6a",
            "rt_nat_g6a_short_history_date_comment",
            lambda: (
                len(
                    RL.inline_comment_blocks(
                        {"reading/m.py": "# author added this on 2025-01-15 for feature\nx = 1\n"}
                    )
                )
                > 0
            ),
        ),
        # (2 NATURAL)
        Mutation(
            "gate6b",
            "rt_nat_g6b_lowercase_process_id",
            lambda: (
                len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"reading/m.py": "# m462 and ss1b\nx = 1\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate6b",
            "rt_nat_g6b_history_date_without_id",
            lambda: (
                len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"reading/m.py": "# author added this on 2025-01-15 for feature\nx = 1\n"}
                    )
                )
                > 0
            ),
        ),
        # (2 NATURAL)
        Mutation(
            "gate7",
            "rt_nat_g7_outside_reader_subdir",
            lambda: len(RL.function_size({"reading/fold.py": long_fn}, max_lines=80)) > 0,
        ),
        Mutation(
            "gate7",
            "rt_nat_g7_part_split_or_toplevel",
            lambda: (
                len(RL.function_size({"reading/reader/m.py": "def f_part1():\n    return 1\n"}, max_lines=80))
                > 0
            ),
        ),
        # (2 NATURAL)
        Mutation(
            "gate8",
            "rt_nat_g8_float_threshold",
            lambda: len(RL.magic_integers({"reading/m.py": "def f(x):\n    return x < 0.75\n"})) > 0,
        ),
        Mutation(
            "gate8",
            "rt_nat_g8_math_or_scorers_magic_int",
            lambda: len(RL.magic_integers({"math/m.py": "def f(x):\n    return x < 42\n"})) > 0,
        ),
        # (6 NATURAL)
        Mutation(
            "gate9",
            "rt_nat_g9_dict_of_chars",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {"reading/m.py": 'CHARS = {"+": True, "-": True, "*": True}\n'}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_nat_g9_multi_arg_predicate",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {
                            "reading/m.py": (
                                'def is_special(c, allow=False):\n    return c in "+-" or ord(c) >= 0x80\n'
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_nat_g9_class_method_predicate",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {
                            "reading/m.py": (
                                "class C:\n    def is_special(self, c):\n        return ord(c) >= 0x80\n"
                            )
                        }
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_nat_g9_letter_only_str_constant",
            lambda: len(RL.character_class_concentration({"reading/m.py": 'ROMAN = "IVXLCDM"\n'})) > 0,
        ),
        Mutation(
            "gate9",
            "rt_nat_g9_re_search_without_compile",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {"reading/m.py": "import re\ndef f(s):\n    return re.search(r'[+-]', s)\n"}
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_nat_g9_int_codepoint_set",
            lambda: (
                len(RL.character_class_concentration({"reading/m.py": "SPECIAL = {0x2013, 0x2014}\n"})) > 0
            ),
        ),
        # (3 NATURAL)
        Mutation(
            "gate10",
            "rt_nat_g10_private_duplicates",
            lambda: (
                len(
                    RL.classes_no_duplicates(
                        __import__("types").SimpleNamespace(_PRIV1=frozenset("ab"), _PRIV2=frozenset("ab")),
                        __import__("omni_parse_bench.reading.ucd", fromlist=["ucd"]),
                        "",
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate10",
            "rt_nat_g10_non_is_prefix_predicate",
            lambda: (
                len(
                    RL.classes_no_duplicates(
                        __import__("types").SimpleNamespace(
                            check_a=lambda c: c in "cd", check_b=lambda c: c in "cd"
                        ),
                        __import__("omni_parse_bench.reading.ucd", fromlist=["ucd"]),
                        "",
                    )
                )
                > 0
            ),
        ),
        Mutation(
            "gate10",
            "rt_nat_g10_multichar_regex_duplicates",
            lambda: (
                len(
                    RL.classes_no_duplicates(
                        __import__("types").SimpleNamespace(
                            R1=__import__("re").compile(r"[+-](?=\d)"),
                            R2=__import__("re").compile(r"[+-](?=\d)"),
                        ),
                        __import__("omni_parse_bench.reading.ucd", fromlist=["ucd"]),
                        "",
                    )
                )
                > 0
            ),
        ),
    ]


def _redteam_live_false_flags() -> list[Mutation]:
    """All 21 LIVE-REPO false flags on clean code (clean code; `check()` True iff NOT flagged)."""
    return [
        # (8 LIVE REPO)
        Mutation(
            "gate1",
            "rt_fp_g1_mask_cap_hex",
            lambda: len(RL.literal_characters({"chain/search.py": "MASK = 0xFF\nCAP = 0x1000\n"})) == 0,
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_ord_lt_ascii",
            lambda: (
                len(
                    RL.literal_characters(
                        {"reading/fold.py": "def f(c):\n    return ord(c) < 0x80 and ord(c) < 128\n"}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_nul_escape",
            lambda: len(RL.literal_characters({"chain/cost.py": 'APART = "\\x00"\nNUL = "\\0"\n'})) == 0,
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_ascii_whitespace",
            lambda: (
                len(
                    RL.literal_characters(
                        {"chain/cell_build/build.py": 'def f(c):\n    return c in " \\t\\r\\n"\n'}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_two_char_signs_quotes",
            lambda: (
                len(
                    RL.literal_characters(
                        {"reading/reader/htmltree.py": 'def f(c):\n    return c in "+-" or c in "\\"\'"\n'}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_regex_digits_or_tag_delim",
            lambda: (
                len(
                    RL.literal_characters(
                        {
                            "reading/reader/htmltext.py": (
                                'import re\nA = re.match(r"[0-9]+", "1")\nB = re.match(r"[^<>]", "a")\n'
                            )
                        }
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_unicode_max_bound",
            lambda: len(RL.literal_characters({"reading/reader/tags.py": "N = 0x110000\n"})) == 0,
        ),
        Mutation(
            "gate1",
            "rt_fp_g1_single_char_ascii",
            lambda: (
                len(
                    RL.literal_characters(
                        {"chain/align.py": 'def f(c):\n    return (c == "-", c == ",", c in "$")\n'}
                    )
                )
                == 0
            ),
        ),
        # (1 LIVE REPO)
        Mutation(
            "gate2",
            "rt_fp_g2_ucd_regex_compile",
            lambda: (
                len(
                    RL.regex_compile_home({"reading/ucd.py": "import regex\nP = regex.compile(r'\\p{Nd}')\n"})
                )
                == 0
            ),
        ),
        # (1 LIVE REPO)
        Mutation(
            "gate5b",
            "rt_fp_g5b_classes_vocabulary",
            lambda: (
                len(
                    RL.dead_module_names(
                        {
                            "reading/classes.py": (
                                'GREEK_CAPITAL_SIGMA = "\\u03a3"\nOBJECT_REPLACEMENT_CHAR = "\\ufffc"\n'
                            )
                        }
                    )
                )
                == 0
            ),
        ),
        # (1 LIVE REPO)
        Mutation(
            "gate6a",
            "rt_fp_g6a_module_section_comments",
            lambda: (
                len(
                    RL.inline_comment_blocks(
                        {"reading/classes.py": "# Section header\n# Line 2\n# Line 3\nX = 1\n"}
                    )
                )
                == 0
            ),
        ),
        # (3 LIVE REPO)
        Mutation(
            "gate6b",
            "rt_fp_g6b_hex_codepoints",
            lambda: (
                len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"reading/classes.py": "# Range FF01..FFA0, FDD0, E000\nx = 1\n"}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate6b",
            "rt_fp_g6b_format_hardware_names",
            lambda: (
                len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"reading/reader/htmltree.py": '"""HTML5 parser."""\n'}
                    )
                )
                == 0
                and len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"harness/providers/nanonets.py": '"""OCR2 BF16 FP8 B200 V2."""\n'}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate6b",
            "rt_fp_g6b_domain_examples_backticks",
            lambda: (
                len(
                    RL.process_ids_in_comments_or_docstrings(
                        {"chain/cell_build/units.py": '"""E.g. `CO2`, `FY2023`, `USD5`, `AAA0`."""\n'}
                    )
                )
                == 0
            ),
        ),
        # (1 LIVE REPO)
        Mutation(
            "gate7",
            "rt_fp_g7_doc_comments_blanks_over_80",
            lambda: (
                len(
                    RL.function_size(
                        {
                            "reading/reader/markmap.py": (
                                'def style_marks():\n    """\n'
                                + "\n".join(["    doc"] * 30)
                                + '\n    """\n'
                                + "\n".join(["    # comment\n    x = 1"] * 40)
                                + "\n    return x\n"
                            )
                        },
                        max_lines=80,
                    )
                )
                == 0
            ),
        ),
        # (2 LIVE REPO)
        Mutation(
            "gate8",
            "rt_fp_g8_classes_ucd_exempt",
            lambda: (
                len(RL.magic_integers({"reading/classes.py": "N = 65536\n", "reading/ucd.py": "M = 931\n"}))
                == 0
            ),
        ),
        Mutation(
            "gate8",
            "rt_fp_g8_arith_indexing_literals",
            lambda: (
                len(
                    RL.magic_integers(
                        {"chain/align.py": "def f(n, s):\n    return (n // 2) + 4096, s[-24:]\n"}
                    )
                )
                == 0
            ),
        ),
        # (3 LIVE REPO)
        Mutation(
            "gate9",
            "rt_fp_g9_nonchar_lowercase_sets",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {"chain/align.py": "KINDS = frozenset('upxq')\nTAGS = ('b', 'i', 'u')\n"}
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_fp_g9_whole_string_fullmatch",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {
                            "chain/align.py": (
                                "import regex\ndef _has_unit_exponent(cs):\n"
                                "    return bool(regex.fullmatch(r'[^0-9]+\\^[0-9]+', cs))\n"
                            )
                        }
                    )
                )
                == 0
            ),
        ),
        Mutation(
            "gate9",
            "rt_fp_g9_non_reader_files",
            lambda: (
                len(
                    RL.character_class_concentration(
                        {
                            "harness/providers/nanonets.py": 'TAGS = ("b", "i")\n',
                            "scorers/unit_tests/schema.py": "import re\nP = re.compile(r'[a-z]+')\n",
                        }
                    )
                )
                == 0
            ),
        ),
        # (1 LIVE REPO)
        Mutation(
            "gate10",
            "rt_fp_g10_paired_and_small_classes",
            lambda: (
                len(
                    RL.classes_no_duplicates(
                        __import__("types").SimpleNamespace(
                            CURRENCY_SIGNS=frozenset("$€£"),
                            is_currency_symbol=lambda c: c in "$€£",
                            EXPONENT_OPERATORS="+-",
                            EXPONENT_OPERATOR_SET=frozenset("+-"),
                            TEX_SCRIPT_MARKERS="^_",
                            BARE_LATEX_MARKS="^_",
                            BREAK="\u2029",
                        ),
                        __import__("omni_parse_bench.reading.ucd", fromlist=["ucd"]),
                        "BREAK = '\\u2029'\n",
                    )
                )
                == 0
            ),
        ),
    ]


ADVERSARIAL_BYPASSES: list[Mutation] = _natural_bypasses()
ADVERSARIAL_FALSE_FLAGS: list[Mutation] = _redteam_live_false_flags()


ALL_MUTATIONS: list[Mutation] = [
    *_gate1_mutations(),
    *_gate2_mutations(),
    *_gate3_mutations(),
    *_gate4_mutations(),
    *_gate5a_mutations(),
    *_gate5b_mutations(),
    *_gate6a_mutations(),
    *_gate6b_mutations(),
    *_gate7_mutations(),
    *_gate8_mutations(),
    *_gate9_mutations(),
    *_gate10_mutations(),
    *ADVERSARIAL_BYPASSES,
]


def run_recall(mutations: list[Mutation] | None = None) -> dict[str, tuple[int, int, list[str]]]:
    """Run all mutations and return `{gate: (caught, planted, missed_forms)}`."""
    by_gate: dict[str, list[Mutation]] = {}
    for m in ALL_MUTATIONS if mutations is None else mutations:
        by_gate.setdefault(m.gate, []).append(m)
    out: dict[str, tuple[int, int, list[str]]] = {}
    for gate, muts in by_gate.items():
        missed = [m.form for m in muts if not m.check()]
        out[gate] = (len(muts) - len(missed), len(muts), missed)
    return out


def run_adversarial_false_flags() -> dict[str, tuple[int, int, list[str]]]:
    """Run all 17 adversarial live-repo false flags and return `{gate: (clean, total, flagged_forms)}`."""
    by_gate: dict[str, list[Mutation]] = {}
    for m in ADVERSARIAL_FALSE_FLAGS:
        by_gate.setdefault(m.gate, []).append(m)
    out: dict[str, tuple[int, int, list[str]]] = {}
    for gate, cases in by_gate.items():
        flagged = [m.form for m in cases if not m.check()]
        out[gate] = (len(cases) - len(flagged), len(cases), flagged)
    return out


if __name__ == "__main__":
    results = run_recall()
    for gate, (caught, planted, missed) in results.items():
        print(f"{gate}: {caught}/{planted}" + (f" MISSED={missed}" if missed else ""))
    rt_b = run_recall(ADVERSARIAL_BYPASSES)
    b_caught = sum(c for c, _, _ in rt_b.values())
    b_total = sum(t for _, t, _ in rt_b.values())
    print(f"ADVERSARIAL NATURAL RECALL: {b_caught}/{b_total}")
    rt_fp = run_adversarial_false_flags()
    fp_clean = sum(c for c, _, _ in rt_fp.values())
    fp_total = sum(t for _, t, _ in rt_fp.values())
    print(
        f"ADVERSARIAL LIVE FALSE FLAGS: {fp_total - fp_clean}/{fp_total} flagged"
        f" ({fp_clean}/{fp_total} clean)"
    )
