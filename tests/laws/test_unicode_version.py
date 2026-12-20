"""Unicode Character Database (18.0.0), MathClass (17.0.0), look-alike, and script-class invariants
(`docs/scoring/reader.md`)."""

from __future__ import annotations

import ast
import os
import sys

import pytest
import regex
import unicodedata2
import unicodedata2 as unicodedata

from omni_parse_bench.reading import classes, mathclass_table, ucd
from omni_parse_bench.reading import classes as C
from omni_parse_bench.reading.classes import CHARACTER, PHRASE, SPACED, script_class
from tests.laws.test_architecture import PKG_ROOT, _scorer_py_files


def test_the_declared_unicode_version_is_the_one_in_unicodedata2_and_the_fold_table():
    assert ucd.UNICODE == unicodedata2.unidata_version == "18.0.0"


def test_nothing_reads_the_interpreters_own_unicode_data():
    hits = []
    for p in _scorer_py_files(include_harness=True):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import) and any(a.name == "unicodedata" for a in node.names):
                hits.append(f"{p.relative_to(PKG_ROOT)}:{node.lineno}")
            elif isinstance(node, ast.ImportFrom) and node.module == "unicodedata":
                hits.append(f"{p.relative_to(PKG_ROOT)}:{node.lineno}")
            elif (
                isinstance(node, ast.Attribute)
                and node.attr == "casefold"
                and getattr(node.value, "id", "") != "ucd"
            ):
                hits.append(f"{p.relative_to(PKG_ROOT)}:{node.lineno}: .casefold()")
    assert not hits, "use unicodedata2 and reading.ucd.casefold: " + ", ".join(hits)


def test_regex_general_categories_are_the_declared_unicode_version_on_every_code_point():
    cats = (
        "Lu",
        "Ll",
        "Lt",
        "Lm",
        "Lo",
        "Mn",
        "Mc",
        "Me",
        "Nd",
        "Nl",
        "No",
        "Pc",
        "Pd",
        "Ps",
        "Pe",
        "Pi",
        "Pf",
        "Po",
        "Sm",
        "Sc",
        "Sk",
        "So",
        "Zs",
        "Zl",
        "Zp",
        "Cc",
        "Cf",
        "Cs",
        "Co",
    )
    pats = {c: regex.compile(rf"\p{{{c}}}") for c in cats}
    bad = []
    for cp in range(sys.maxunicode + 1):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        want = unicodedata2.category(chr(cp))
        if want == "Cn":  # `regex` has no working \p{Cn}: unassigned means no other category matches
            if any(p.fullmatch(chr(cp)) for p in pats.values()):
                bad.append((hex(cp), want))
        elif not pats[want].fullmatch(chr(cp)):
            bad.append((hex(cp), want))
            if len(bad) >= 10:
                break
    assert not bad, f"regex disagrees with unicodedata2 {unicodedata2.unidata_version}: {bad}"


def test_the_case_fold_table_is_the_full_case_folding_of_CaseFolding_18_0_0():
    """The table is exactly the C + F lines of the pinned CaseFolding.txt, not the interpreter's folding."""
    from pathlib import Path

    want = {}
    for line in (Path(__file__).parent / "CaseFolding-18.0.0.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            cp, status, target, *_ = (f.strip() for f in line.split(";"))
            if status in ("C", "F"):
                want[int(cp, 16)] = "".join(chr(int(t, 16)) for t in target.split())
    assert {cp: ucd.casefold(chr(cp)) for cp in want} == want
    assert all(
        ucd.casefold(chr(cp)) == chr(cp)
        for cp in range(sys.maxunicode + 1)
        if cp not in want and not 0xD800 <= cp <= 0xDFFF
    )
    assert ucd.casefold("Straße") == "strasse" and ucd.casefold("ǅ") == "ǆ" and ucd.casefold("\u1e9e") == "ss"


_STR_METHODS = {
    "isalpha", "isdecimal", "isdigit", "isnumeric", "isalnum", "isspace", "isupper", "islower", "istitle",
    "lower", "upper",
}  # fmt: skip
_ASCII_MARKUP_FILES = frozenset(  # html tag, attribute and css names: ASCII by the html grammar
    {
        "harness/markdown.py",
        "reading/reader/__init__.py",
        "reading/reader/htmlwalk.py",
        "reading/reader/htmltext.py",
        "reading/reader/htmltree.py",
        "reading/reader/wraps.py",
        "math/tex_prepass.py",
    }
)


# not page or gold text: the command line's yes/no answer, and the reading module that defines the tests
_NOT_TEXT_FILES = frozenset({"reading/ucd.py", "cli.py"})


def test_no_matching_code_reads_text_with_the_interpreters_own_character_tests():
    """`s.isalpha()`, `s.lower()` ... follow the Python build; matching code goes through `reading.ucd`."""
    hits = []
    for p in _scorer_py_files():
        rel = p.relative_to(PKG_ROOT).as_posix()
        if rel in _NOT_TEXT_FILES:
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _STR_METHODS
                and not node.args
            ):
                if node.func.attr in ("lower", "upper") and rel in _ASCII_MARKUP_FILES:
                    continue
                hits.append(f"{rel}:{node.lineno}: .{node.func.attr}()")
    assert not hits, "use reading.ucd: " + ", ".join(hits)


_COMPARED = (
    "isalpha", "isdecimal", "isdigit", "isnumeric", "isalnum",
    "isspace", "isupper", "islower", "lower", "upper",
)  # fmt: skip


def test_the_ucd_character_tests_and_case_maps_are_the_str_methods_on_this_database():
    """Equal to the interpreter's on every code point both versions assign; only characters whose
    property changed between the interpreter's Unicode and 18.0.0 may differ (the diff is bounded)."""
    import unicodedata as interpreter

    diffs = {}
    for cp in range(sys.maxunicode + 1):
        c = chr(cp)
        if 0xD800 <= cp <= 0xDFFF or interpreter.category(c) == "Cn" or unicodedata2.category(c) == "Cn":
            continue
        for name in _COMPARED:
            if getattr(ucd, name)(c) != getattr(c, name)():
                diffs.setdefault(name, []).append(hex(cp))
    assert sum(map(len, diffs.values())) < 60, diffs  # data revisions between the two versions, not logic
    for w in ("ΟΔΟΣ", "ΑΣ ΒΣ", "a.Σ", "ΑΣ.Β", "İstanbul", "ﬃ", "ǅ"):
        assert ucd.lower(w) == w.lower() and ucd.upper(w) == w.upper(), w

ALL = [chr(cp) for cp in range(0x110000)]


def decomp(c):
    d = unicodedata.decomposition(c).split()
    if not d or not d[0].startswith("<"):
        return "", []
    return d[0], [chr(int(h, 16)) for h in d[1:]]


def forms(tag, base_ok, lo="\u2070", hi="\u209f", extra=""):
    return {
        c
        for c in ALL
        if (lo <= c <= hi or c in extra)
        and decomp(c)[0] == tag
        and len(decomp(c)[1]) == 1
        and base_ok(decomp(c)[1][0])
    }


def test_raised_and_subscript_forms_are_the_super_and_sub_decompositions_of_the_block():
    is_sign = lambda b: b in "+\u2212"
    is_digit = lambda b: b.isdecimal()
    assert set(C.SUPERSCRIPT_SIGNS) == forms("<super>", is_sign)
    assert set(C.SUPERSCRIPT_DIGITS) == forms("<super>", is_digit, extra="\u00b2\u00b3\u00b9")
    assert set(C.SUBSCRIPT_DIGITS) == forms("<sub>", is_digit)
    assert set(C.SUPERSCRIPT_OTHERS) == forms("<super>", lambda b: not is_sign(b) and not is_digit(b))
    assert set(C.SUBSCRIPT_OTHERS) == forms("<sub>", lambda b: not is_sign(b) and not is_digit(b))
    assert C.SUPERSCRIPT_DIGITS == "".join(sorted(C.SUPERSCRIPT_DIGITS, key=lambda c: int(decomp(c)[1][0])))
    assert set(C.RAISED_GLYPHS) == forms("<super>", lambda b: True, extra="\u00b2\u00b3\u00b9")
    assert set(C.LOWERED_GLYPHS) == forms("<sub>", lambda b: True)


def test_a_subscript_letter_unicode_assigned_late_is_lowered():
    assert {"\u209d", "\u209e", "\u209f"} <= set(C.SUBSCRIPT_OTHERS) <= set(C.LOWERED_GLYPHS)


def test_the_script_sign_forms_are_those_of_plus_and_minus():
    assert {k: tuple(decomp(g)[1][0] for g in v) for k, v in C.SIGN_SCRIPT_FORMS.items()} == {
        "+": ("+", "+"),
        "-": ("\u2212", "\u2212"),
    }
    assert C.SCRIPT_SIGN_MAP == {g: k for k, v in C.SIGN_SCRIPT_FORMS.items() for g in v}


def test_brackets_percent_signs_and_fractions_are_read_from_the_database():
    ascii_ = [c for c in ALL[:128]]
    assert set(C.ASCII_CLOSERS) == {c for c in ascii_ if unicodedata.category(c) == "Pe"}
    assert set(C.ASCII_OPENERS) == {c for c in ascii_ if unicodedata.category(c) == "Ps"}
    assert set(C.PER_MILLE) == {c for c in ALL if "PER MILLE SIGN" in unicodedata.name(c, "")}
    assert set(C.PER_TEN_THOUSAND) == {c for c in ALL if "PER TEN THOUSAND SIGN" in unicodedata.name(c, "")}
    assert set(C.VULGAR_FRACTIONS) == {
        c for c in ALL if unicodedata.name(c, "").startswith("VULGAR FRACTION")
    }
    assert set(C.ENCLOSED_LETTERS) == {c for c in ALL if unicodedata.name(c, "").startswith("CIRCLED LATIN")}
    assert set(C.UNICODE_SPACES) == {c for c in ALL[0x80:] if unicodedata.category(c) == "Zs"}
    assert "\u1680" in C.UNICODE_SPACES


def test_invisible_sets_are_the_binary_properties():
    s = "".join(ALL)
    assert set(C.ZERO_WIDTH_JOINERS) == set(regex.findall(r"\p{Join_Control}", s))
    assert C.VISIBLE_FORMAT == frozenset(regex.findall(r"\p{Prepended_Concatenation_Mark}", s))
    assert C.DEFAULT_IGNORABLE_LO == {
        c for c in regex.findall(r"\p{Default_Ignorable_Code_Point}", s) if unicodedata.category(c) == "Lo"
    }
    assert set(C.MONGOLIAN_FVS) == {
        c for c in ALL[0x1800:0x1900] if "FREE VARIATION SELECTOR" in unicodedata.name(c, "")
    }
    private = {c for c in ALL[0x10000:] if unicodedata.category(c) == "Co"}
    assert {c for c in ALL[0x10000:] if regex.fullmatch(f"[{C.SUPPLEMENTARY_PRIVATE_USE}]", c)} == private


def test_the_default_ignorable_class_with_format_characters_and_fillers_is_every_default_ignorable():
    di = set(regex.findall(r"\p{Default_Ignorable_Code_Point}", "".join(ALL)))
    cls = {c for c in ALL if regex.fullmatch(f"[{C._DEFAULT_IGNORABLE}]", c)}
    covered = (
        cls
        | {c for c in di if unicodedata.category(c) in ("Cf", "Lo")}
        | set(C.MONGOLIAN_FVS)
        | {"\ufe0e", "\ufe0f"}
    )
    assert di <= covered and cls <= di


def test_the_sara_am_pairs_are_the_compatibility_decompositions_of_mark_and_letter():
    want = {}
    for c in ALL[0x0E00:0x0F00]:
        tag, parts = decomp(c)
        if (
            tag == "<compat>"
            and len(parts) == 2
            and unicodedata.category(parts[0]) == "Mn"
            and unicodedata.category(parts[1]) == "Lo"
        ):
            want["".join(parts)] = c
    assert C.SARA_AM_SPLIT == want and C.SARA_AM_WHOLE == set(want.values()) == {"\u0e33", "\u0eb3"}


def test_vowel_marks_are_the_fixed_position_marks_of_arabic_and_hebrew():
    """Arabic harakat: nonspacing marks of classes 27-35; Hebrew points: classes 10-26 (reader.md, tokens)."""
    want = set()
    for cp in range(0x110000):
        c = chr(cp)
        if unicodedata.category(c) != "Mn":
            continue
        cc = unicodedata.combining(c)
        if (27 <= cc <= 35 and regex.match(r"\p{scx=Arabic}", c)) or (
            10 <= cc <= 26 and regex.match(r"\p{scx=Hebrew}", c)
        ):
            want.add(c)
    assert set(C.VOWEL_MARKS) == want
    for cp in (0x064B, 0x0652, 0x0670, 0x05B0, 0x05C2, 0x05C7, 0x0618, 0xFB1E):
        assert chr(cp) in C.VOWEL_MARKS
    assert "\u05c4" not in C.VOWEL_MARKS and "\u05c5" not in C.VOWEL_MARKS


def test_single_character_constants_are_found_by_their_unicode_name():
    assert C.ENCLOSING_CIRCLE == "\u20dd" and C.AROUND_CIRCLES == "\u2b55\u25ef"
    assert C.WAVING_BLACK_FLAG == "\U0001f3f4" and C._TATWEEL == "\u0640"
    assert C.OVERLINE_BARS == "\u203e\u02c9" and C.UNDERLINE_OVERLAY == "\u0332\u0333"
    assert C.STRIKE_OVERLAYS == "\u0335\u0336"


def test_one_set_closes_an_item_number():
    assert C.ITEM_NUMBER_STOPS == ".)\u3001" and not hasattr(C, "BULLET_CLOSERS")

ALL = [chr(cp) for cp in range(0x110000)]


def test_the_math_class_data_is_the_declared_file_version():
    assert mathclass_table.MATH_CLASS_VERSION == "17.0.0"
    assert ucd.UNICODE == "18.0.0"  # the two versions are declared apart, as the data files are


def test_the_math_class_reads_known_characters():
    for ch, cls in {
        "∑": "L",
        "√": "L",
        "→": "R",
        "=": "R",
        "+": "V",
        "×": "B",
        "(": "O",
        ")": "C",
        "7": "N",
    }.items():
        assert ucd.math_class(ch) == cls, ch


def test_the_large_operators_are_class_l_less_the_radicals():
    want = [c for c in ALL if ucd.math_class(c) == "L" and "ROOT" not in unicodedata.name(c, "")]
    assert list(classes.MATH_LARGE_OPERATORS) == want
    assert "\u2a04" in classes.MATH_LARGE_OPERATORS  # the n-ary union with plus, a key of BIG_TO_BINARY
    assert not set(classes.MATH_LARGE_OPERATORS) & set(classes.MATH_ROOTS)


def test_the_roots_are_the_named_radicals_in_degree_order():
    assert [unicodedata.name(c) for c in classes.MATH_ROOTS] == ["SQUARE ROOT", "CUBE ROOT", "FOURTH ROOT"]
    assert all(ucd.math_class(c) == "L" for c in classes.MATH_ROOTS)


def test_the_binary_forms_are_the_names_and_the_four_the_law_names():
    named = {
        c: unicodedata.lookup(n) for c, n in {"⋃": "UNION", "⋂": "INTERSECTION", "⨁": "CIRCLED PLUS"}.items()
    }
    assert all(classes.BIG_TO_BINARY[c] == twin for c, twin in named.items())
    assert set(classes.BIG_TO_BINARY_NAMED_BY_LAW) <= set(classes.BIG_TO_BINARY)
    assert {c for c in classes.BIG_TO_BINARY if unicodedata.name(c).startswith("N-ARY ")} | set(
        classes.BIG_TO_BINARY_NAMED_BY_LAW
    ) == set(classes.BIG_TO_BINARY)
    assert all(ucd.math_class(c) == "L" for c in classes.BIG_TO_BINARY)


def test_each_arrow_of_a_direction_is_named_for_it_and_none_is_dashed():
    for chars, word in (
        (classes.ARROW_RIGHT, "RIGHTWARDS"),
        (classes.ARROW_LEFT, "LEFTWARDS"),
        (classes.ARROW_UP, "UPWARDS"),
        (classes.ARROW_DOWN, "DOWNWARDS"),
    ):
        for c in chars:
            name = unicodedata.name(c)
            assert word in name and "ARROW" in name and "DASHED" not in name, (c, name)


def test_the_arithmetic_signs_are_math_class_v_or_b_and_the_postfix_signs_are_none_of_them():
    """`MATH_ARITHMETIC` holds the signs (V) and the products and quotients (B), plus the two ASCII forms
    `-` and `*` (class N) of `−` and `∗`; the postfix `! % ‰` are no operator (C, N, none), so they are
    their own set."""
    by_class = {c: ucd.math_class(c) for c in classes.MATH_ARITHMETIC}
    assert {c for c, k in by_class.items() if k not in ("V", "B")} == {"-", "*"}
    assert not classes.MATH_ARITHMETIC & classes.MATH_POSTFIX
    assert classes.MATH_CONTINUES == classes.MATH_ARITHMETIC | classes.MATH_POSTFIX


def test_the_unary_signs_are_class_v_and_the_ascii_hyphen_and_the_limit_relations_are_class_r():
    assert set(classes.MATH_UNARY_SIGNS) == {
        c for c in map(chr, range(0x110000)) if ucd.math_class(c) == "V"
    } | {"-"}
    assert all(ucd.math_class(c) == "R" for c in classes.LIMIT_RELATION_SIGNS)

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "confusables_greek_cyrillic_18.0.0.txt")


def _skeleton() -> dict[str, str]:
    pairs = {}
    for line in open(DATA, encoding="utf-8"):
        row = line.split("#")[0].strip()
        if row:
            source, target, _ = (x.strip() for x in row.split(";"))
            pairs[chr(int(source, 16))] = "".join(chr(int(x, 16)) for x in target.split())
    return pairs


def test_the_data_is_the_declared_unicode_version():
    from omni_parse_bench.reading import ucd

    head = open(DATA, encoding="utf-8").readline()
    assert f"Version: {ucd.UNICODE_VERSION}" in head


def test_every_look_alike_pair_is_a_confusable_pair_with_the_same_twin():
    skeleton = _skeleton()
    assert {c: skeleton.get(c) for c in classes.CODE_LOOKALIKES} == classes.CODE_LOOKALIKES


def test_the_set_is_narrower_than_the_skeleton_by_the_letters_a_word_uses_as_symbols():
    """`σ` `α` `ν` are Greek letters used as symbols beside a digit (`3σ`, `5α`): never a look-alike."""
    skeleton = _skeleton()
    for symbol in "σαν":
        assert symbol in skeleton and symbol not in classes.CODE_LOOKALIKES

LETTERS = [c for c in map(chr, range(0x110000)) if unicodedata.category(c)[0] == "L"]


def test_every_letter_is_classed_by_its_unicode_properties():
    bad = []
    for c in LETTERS:
        if regex.match(r"[\p{Line_Break=Complex_Context}\p{Script=Tibetan}]", c):
            want = PHRASE
        elif regex.match(r"[\p{Ideographic}\p{Word_Break=Katakana}\p{Script=Hiragana}\p{Script=Han}]", c):
            want = CHARACTER
        else:
            want = SPACED
        if script_class(c) != want:
            bad.append(hex(ord(c)))
    assert not bad, bad[:10]


@pytest.mark.parametrize(
    "ch, cls",
    [
        ("\ud55c", SPACED),  # Hangul syllable: Word_Break=ALetter
        ("\u1100", SPACED),  # Hangul jamo
        ("\u05d0", SPACED),  # Hebrew letter
        ("a", SPACED),
        ("\u0f40", PHRASE),  # Tibetan: not Complex_Context, but the reader names it (reader.md)
        ("\u4e2d", CHARACTER),
        ("\u3042", CHARACTER),  # Hiragana A
        ("\u30a2", CHARACTER),  # Katakana A
        ("\u30fc", CHARACTER),  # the prolonged sound mark
        ("\uff71", CHARACTER),  # half-width Katakana
        ("\u3005", CHARACTER),  # the iteration mark is Han but no ideograph
        ("\U00017000", CHARACTER),  # a Tangut ideograph: Ideographic
        ("\u0e01", PHRASE),  # Thai
        ("\u0e81", PHRASE),  # Lao
        ("\u1780", PHRASE),  # Khmer
        ("\u1000", PHRASE),  # Myanmar
        ("\u1950", PHRASE),  # Tai Le: Complex_Context
    ],
)
def test_the_named_scripts_have_the_class_unicode_gives_them(ch, cls):
    assert script_class(ch) == cls
