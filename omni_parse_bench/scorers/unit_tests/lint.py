"""The gold lint: rules about how a gold states its claims, each citing the law it enforces.

A rule reads the tests (and the suite of their page) and returns a `Hit` for each test that breaks it. It
reads no output and changes no score: a gold that breaks a rule is a gold to rewrite. `lint(pages, tests)`
runs every rule; `check` raises when any hits. A test a rule must not touch (a claim a person rated real) is
listed under its rule in the gold root's `lint_exempt.json` (`{rule: {test id: source}}`), which `exemptions`
reads: the list is part of the gold, with the source of each entry.
"""

import collections
import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import regex

from omni_parse_bench import data, vocab
from omni_parse_bench.reading import fold
from omni_parse_bench.math import mathspans
from omni_parse_bench.reading.reader import charscripts
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.reading.classes import (
    BULLETS,
    DASH_FAMILY,
    GOLD_MATH_GLYPHS,
    GOLD_MATH_OPERATORS,
    INVISIBLES_LINT,
)

EXEMPT_FILE = "lint_exempt.json"


class Hit(NamedTuple):
    rule: str
    test_id: str
    why: str


def _page_texts(v: Any) -> Iterable[str]:
    """Only the page text of a test's args: the `text` fields (a `kind` or `marks` value is a label, not
    printed text)."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "text" and isinstance(x, str):
                yield x
            elif k != "place":
                yield from _page_texts(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _page_texts(x)


def _strings(v: Any) -> Iterable[str]:
    """The text of a test's args (a `place` is numbers)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            if k != "place":
                yield from _strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)


# Characters a claim is written without: the fold deletes them (normalize: zero-width and format characters,
# the tatweel), so a claim that holds one is the same claim written twice.
_IGNORABLE_RE = re.compile(f"[{INVISIBLES_LINT}]")
_FORBIDDEN_RE = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069\ue000-\uf8ff\ufffd"
    r"\U000f0000-\U000ffffd\U00100000-\U0010fffd]"
)


def r_ignorable(t: _tests.Test, suite: str) -> list[Hit]:
    """`ignorable`: a text claim holds no character that the fold deletes (reader.md `text_fold`: invisible
    characters, the tatweel); the claim is written without it."""
    for s in _strings(t.args):
        if m := _IGNORABLE_RE.search(s):
            return [Hit("ignorable", t.id, f"U+{ord(m[0]):04X} in {s[:40]!r}")]
    return []


def r_forbidden(t: _tests.Test, suite: str) -> list[Hit]:
    """`forbidden-char`: a claim holds no control character, bidi control, private-use glyph or U+FFFD
    (building-tests.md: a claim is what the page prints). A layout_kind's text only labels a place."""
    if t.test_type == "layout_kind":
        return []
    for s in _strings(t.args):
        if m := _FORBIDDEN_RE.search(s):
            return [Hit("forbidden-char", t.id, f"U+{ord(m[0]):04X} in {s[:40]!r}")]
    return []


def r_repeat_zero(t: _tests.Test, suite: str) -> list[Hit]:
    """`repeat-zero`: one claim, one form (present-absent.md): an absence is a present test with `absent`, not
    a repeat of count 0."""
    if t.test_type == "repeat" and t.settings.get("expected_count") == 0:
        return [Hit("repeat-zero", t.id, "a repeat of count 0 is an absence: write present with absent")]
    return []


# no_excess_repeats takes its text from the page's own words once and in order (no_excess_repeats.md): a math
# page's text layer, an old math scan's panel reading, handwriting and a newspaper do not give that.
_MATH_SUITES = frozenset({"olmo_arxiv_math", "books_math"})
_OLD_MATH_SUITES = frozenset({"olmo_old_scans_math"})
_NO_EXCESS_SUITES = frozenset({"frbench_handwriting", "handwriting_samples", "newspapers"})


def r_no_excess_source(t: _tests.Test, suite: str) -> list[Hit]:
    """`nxr-source`: a no_excess_repeats test is not taken from the text layer of a math suite, a model
    panel's reading of an old math suite, handwriting or newspapers (no_excess_repeats.md)."""
    if t.test_type != "no_excess_repeats":
        return []
    bad = (
        suite in _NO_EXCESS_SUITES
        or suite in _OLD_MATH_SUITES
        or (suite in _MATH_SUITES and t.derivation == "text_layer")
    )
    return [Hit("nxr-source", t.id, f"no_excess_repeats from {t.derivation} in suite {suite}")] if bad else []


def r_heading_count(t: _tests.Test, suite: str) -> list[Hit]:
    """`heading-count`: heading_levels orders two or more headings (heading_levels.md)."""
    if t.test_type == "heading_levels" and len(t.args.get("headings", ())) < 2:
        return [Hit("heading-count", t.id, "heading_levels with fewer than two headings")]
    return []


def _spaced_letter(ch: str) -> bool:
    return ch.isalpha() and charscripts.script_class(ch) == charscripts.SPACED


def _inside(a: str, b: str) -> bool:
    """`a` is in `b` as whole words: a hit that is a longer word's start or end (`cancer` in `cancers`) is a
    different
    word, not a copy. In a script that does not part its words (CJK, Thai, ...) any substring counts."""
    i = b.find(a)
    while i >= 0 and a:
        j = i + len(a)
        if not (
            (i > 0 and _spaced_letter(a[0]) and _spaced_letter(b[i - 1]))
            or (j < len(b) and _spaced_letter(a[-1]) and _spaced_letter(b[j]))
        ):
            return True
        i = b.find(a, i + 1)
    return False


def r_order_containment(t: _tests.Test, suite: str) -> list[Hit]:
    """`order-containment`: the two spans of an order test are not one inside the other (order.md: such a
    test passes on unrelated copies). Whole words: `cancer` in `cancers` is another word."""
    if t.test_type != "order":
        return []
    a, b = (
        fold.fold(t.args[r]["text"]) for r in ("before", "after")
    )  # the fold the scorer reads: case and spacing do not part them
    if _inside(a, b) or _inside(b, a):
        return [Hit("order-containment", t.id, "before and after: one is inside the other")]
    return []


def r_latex_exact(t: _tests.Test, suite: str) -> list[Hit]:
    """`latex-exact`: a text claim of a present, order or repeat test with `max_diffs` 0 holds no
    `$...\\cmd...$` span: LaTeX is a math claim, not text (present-latex.md)."""
    if t.test_type not in ("present", "order", "repeat"):
        return []
    roles = [t.args["before"], t.args["after"]] if t.test_type == "order" else list(t.args.values())
    for v in roles:
        if (
            isinstance(v, dict)
            and v.get("max_diffs") == 0
            and isinstance(v.get("text"), str)
            and any(re.search(r"\\[A-Za-z]+", sp.body) for sp in mathspans.find(v["text"]))
        ):
            return [Hit("latex-exact", t.id, f"LaTeX in an exact text claim: {v['text'][:40]!r}")]
    return []


# a list of numbers opened and never closed in one claim (`(7, 8` cut at a line end), and a digit set lowered
# by a tag between two digits (`1<sub>2`): a claim is what the page prints, whole.
_OPEN_LIST = re.compile(r"\(\s*\d+(?:\s*,\s*\d+)+\s*$")
_DIGIT_SUB = re.compile(r"\d<su[bp]>\d")


# Suites whose source transcription carries boxes. Empty: a suite is added only when the gold build confirms
# its
# source provides them (a layout_kind box taken from a transcription that has none is an estimate).
SOURCE_BOX_SUITES: frozenset[str] = frozenset()


def r_layout_source(t: _tests.Test, suite: str) -> list[Hit]:
    """`layout-source`: a layout_kind test with derivation `source_transcription` is only in a suite whose
    source
    provides boxes (`SOURCE_BOX_SUITES`)."""
    if (
        t.test_type == "layout_kind"
        and t.derivation == "source_transcription"
        and suite not in SOURCE_BOX_SUITES
    ):
        return [
            Hit(
                "layout-source",
                t.id,
                f"source_transcription layout_kind in {suite}, whose source has no boxes",
            )
        ]
    return []


def r_unclosed_list(t: _tests.Test, suite: str) -> list[Hit]:
    """`unclosed-list`: a text claim does not end in a parenthesis opened on a list of numbers and not closed
    (`(7, 8`); a math claim (a backslash) is not read."""
    if t.test_type in ("layout_kind", "no_excess_repeats"):
        return []
    for s in _strings(t.args):
        if "\\" not in s and (m := _OPEN_LIST.search(s)):
            return [Hit("unclosed-list", t.id, f"{s[max(0, m.start() - 10) : m.end() + 10]!r}")]
    return []


def r_digit_sub(t: _tests.Test, suite: str) -> list[Hit]:
    """`digit-sub`: a text claim holds no `digit<sub>digit` (markup of the source, not the page's text)."""
    for s in _strings(t.args):
        if m := _DIGIT_SUB.search(s):
            return [Hit("digit-sub", t.id, f"{s[max(0, m.start() - 10) : m.end() + 10]!r}")]
    return []


_LEGACY_SETTINGS = frozenset(
    {
        "absent",
        "blank_after",
        "expected_count",
        "max_chars",
        "max_tables",
        "max_empty_cell_ratio",
        "min",
        "kinds",
        "kind",
        "depths",
        "marks",
    }
)


def r_legacy_form(t: _tests.Test, suite: str) -> list[Hit]:
    """`legacy-form`: one claim, one form: a test is written in the target schema (test types `absent` and
    `blank_field`; thresholds, kinds, marks and depths as args `{value}`; no `max_diffs` on a type with no
    budget; the table_cell flag `edge`), not in the older one the loader still reads (docs/contributors/
    building-tests.md, "Test schema")."""
    old = sorted(_LEGACY_SETTINGS & set(t.settings))
    if old:
        return [Hit("legacy-form", t.id, f"{t.test_type} with settings {old}: write it as args")]
    if t.test_type in _tests.NO_BUDGET:
        for v in t.args.values():
            for x in v if isinstance(v, (list, tuple)) else [v]:
                if isinstance(x, dict) and "max_diffs" in x:
                    return [Hit("legacy-form", t.id, f"{t.test_type} has no budget: leave max_diffs out")]
    if t.test_type == "format" and (
        "forbidden" in t.args or isinstance((t.args.get("marks") or {}).get("value"), list)
    ):
        return [Hit("legacy-form", t.id, "format's marks are one dict {mark: true|false}")]
    if t.test_type == "table_cell" and any(v == {"end": True} for v in t.args.values()):
        return [Hit("legacy-form", t.id, "table_cell's flag end is written edge")]
    return []


_FORM_SUITES = frozenset(
    {"forms_filled", "forms_documentcloud", "realdoc_pdfs", "realdoc_pages", "docparsing_images"}
)


# ------------------------------------------------------------------- the case flag and the edit budget
# P12 (ii): `exact_case` is set where a short claim's case is exact by construction; P15: a claim's budget is
# `min(stored, rule)`. Both are rules of the gold (docs/scoring/principles.md), run by the release gate.
_CASE_BY_CONSTRUCTION = frozenset({"text_layer", "publisher_markup", "source_transcription", "authored"})
_CASE_FLAG_ALLOWED = _CASE_BY_CONSTRUCTION | {"model_panel", "extractor_agreement", "human_review"}
_SENTENCE_PUNCT = re.compile("[.!?;:\u2026]")
_HANDWRITING_SUITES = frozenset(
    {
        "frbench_handwriting",
        "handwriting_samples",
        "hpl_manuscripts",
        "math_manuscripts",
        "format_hpl_manuscripts",
    }
)
_SCRIPT_TAGS = frozenset(
    {
        "Latn",
        "Cyrl",
        "Grek",
        "Arab",
        "Hebr",
        "Hani",
        "Hang",
        "Deva",
        "Beng",
        "Taml",
        "Telu",
        "Knda",
        "Mlym",
        "Guru",
        "Gujr",
        "Sinh",
        "Khmr",
        "Laoo",
        "Thai",
        "Ethi",
        "Armn",
        "Geor",
        "Jpan",
        "Mymr",
        "Orya",
        "Tibt",
    }
)
_CJK_TAGS = frozenset({"Hani", "Hang", "Jpan"})


def _short_claim(text: str) -> bool:
    """Three words or fewer, no sentence punctuation, a cased letter."""
    return (
        len(text.split()) <= 3
        and not _SENTENCE_PUNCT.search(text)
        and any(unicodedata.category(c) in ("Lu", "Ll", "Lt") for c in text)
    )


def r_exact_case(t: _tests.Test, suite: str) -> list[Hit]:
    """`exact-case`: a present test's short claim sets `exact_case` where its case is exact by construction
    (derivation text_layer, publisher_markup, source_transcription, authored; budget 0) and only where a
    derivation vouches for it (those, or model_panel, extractor_agreement, human_review) (P12)."""
    c = t.args.get("content") if t.test_type == "present" else None
    if not (isinstance(c, dict) and isinstance(c.get("text"), str)) or not _short_claim(c["text"]):
        return []
    flag = bool(c.get("exact_case"))
    if flag and t.derivation not in _CASE_FLAG_ALLOWED:
        return [Hit("exact-case", t.id, f"exact_case on a short claim of derivation {t.derivation}")]
    if not flag and t.derivation in _CASE_BY_CONSTRUCTION and c.get("max_diffs") == 0:
        return [
            Hit("exact-case", t.id, f"a short {t.derivation} claim leaves exact_case out: {c['text'][:30]!r}")
        ]
    return []


def _budget_rule(t: _tests.Test, suite: str, text: str) -> int:
    """P15: a claim's edit-budget rule: min(3, G // 25) on a handwriting page, min(2, G // 40) on a degraded
    or
    rotated one, else 0; G in graphemes (CJK at half); under 12 graphemes, and a math claim, 0."""
    from omni_parse_bench.math import mathspans

    tags = set(t.tags)
    letters = sum(c.isalpha() or unicodedata.category(c).startswith("M") for c in text)
    solid = sum(not c.isspace() for c in text)
    if "math" in tags or mathspans.find(text) or (solid and letters / solid < 0.5):
        return 0
    g = len(regex.findall(r"\X", text))
    if next((x for x in t.tags if x in _SCRIPT_TAGS), None) in _CJK_TAGS:
        g //= 2
    if g < 12:
        return 0
    if "handwriting" in tags or suite in _HANDWRITING_SUITES:
        return min(3, g // 25)
    if tags & {"degraded", "rotated"}:
        return min(2, g // 40)
    return 0


def r_budget_rule(t: _tests.Test, suite: str) -> list[Hit]:
    """`budget-rule`: no text arg's `max_diffs` is above its rule (P15, `_budget_rule`)."""
    for role, v in t.args.items():
        for a in v if isinstance(v, list) else [v]:
            if isinstance(a, dict) and isinstance(a.get("text"), str) and isinstance(a.get("max_diffs"), int):
                if a["max_diffs"] > _budget_rule(t, suite, a["text"]):
                    return [
                        Hit(
                            "budget-rule",
                            t.id,
                            f"{role}: max_diffs {a['max_diffs']} over the rule "
                            f"{_budget_rule(t, suite, a['text'])}",
                        )
                    ]
    return []


Rule = Callable[[_tests.Test, str], list[Hit]]
# A list item's marker is not part of its text: a claim that opens with a dash or bullet and a space, or
# closes
# with a space and a dash, took the marker from the page's list or a wrapped line. (A sign glued to a number,
# "-35",
# and a footnote star are the text itself.)
# Only a present or order claim is checked: trimming its marker keeps a substring of the old claim, so nothing
# that
# passed fails. A verbatim gap, a format context and a repeat count compare the text around the marker, which
# the
# page may print: a marker at the edge of those is not a hit (trimming one took a printed dash out of 9
# verbatim gaps).
_STRAY_TYPES = frozenset({"present", "order"})
_STRAY_MARK = re.escape(DASH_FAMILY) + BULLETS  # the reader's dashes and the bullets
_STRAY_MARK_SET = frozenset(
    DASH_FAMILY + BULLETS
)  # a minus before a formula, or a dash on both ends ("\u2014 CONTINUED \u2014"), is not a list marker
_STRAY_RE = re.compile(
    rf"^[{_STRAY_MARK}]\s+\S|\S\s+[{re.escape(DASH_FAMILY)}]$"
)  # a closing bullet or point is the page's punctuation (a medieval hand ends a line with one)


def _text_args(v: Any) -> Iterable[str]:
    """The `text` of a test's text args (not a `latex` or a number)."""
    if isinstance(v, dict):
        if isinstance(v.get("text"), str):
            yield v["text"]
        else:
            for x in v.values():
                yield from _text_args(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _text_args(x)


def r_stray_marker(t: _tests.Test, suite: str) -> list[Hit]:
    """`stray-marker`: a text claim does not open or close with a list marker (a dash or bullet set off by a
    space)."""
    if t.test_type not in _STRAY_TYPES or t.settings.get("absent"):
        return []
    return [
        Hit("stray-marker", t.id, repr(s[:40]))
        for s in _text_args(t.args)
        if _STRAY_RE.search(s.strip())
        and "\\" not in s
        and not (s.strip()[0] in _STRAY_MARK_SET and s.strip()[-1] in _STRAY_MARK_SET)
    ]


PER_TEST: tuple[Rule, ...] = (
    r_ignorable,
    r_forbidden,
    r_repeat_zero,
    r_no_excess_source,
    r_heading_count,
    r_order_containment,
    r_latex_exact,
    r_unclosed_list,
    r_digit_sub,
    r_layout_source,
)
# The gate of a release also refuses the older form the loader still reads (`unit_tests.check` does not, so a
# fixture or a user's gold in it still loads).
STRICT: tuple[Rule, ...] = (*PER_TEST, r_legacy_form, r_exact_case, r_budget_rule, r_stray_marker)


# ---------------------------------------------------------------------------------------- count-only rules
# Signs that a gold read from a PDF text layer is broken (visual order, a legacy font, a lost ligature). These
# rules only count: `warn` lists their hits for a gold's author and `lint` ignores them, until each is ruled
# on.
_INDIC_SCRIPTS = frozenset({"Deva", "Beng", "Guru", "Gujr", "Orya", "Taml", "Telu", "Knda", "Mlym"})
_LEGACY_SCRIPTS = _INDIC_SCRIPTS | {"Mymr", "Khmr"}
_RTL_FINAL_HEBREW = "\u05da\u05dd\u05df\u05e3\u05e5"  # ך ם ן ף ץ: they close a word, never open one
# Zawgyi writes the vowel sign E before its consonant (Unicode after it, so a consonant or medial stands
# before it), and
# its stacked consonants in U+1060 to U+1097
_ZAWGYI = re.compile("(?<![\u1000-\u1021\u103b-\u103e])\u1031[\u1000-\u1021]|[\u1060-\u1097]")
_WORD_START = re.compile(r"(?:^|(?<=[\s(\[]))(\S)")
_LATIN_LETTER = re.compile(r"[A-Za-z\u00c0-\u024f]")


def _scripts(t: _tests.Test) -> set[str]:
    return {x for x in t.tags if _tests.SCRIPT_TAG.fullmatch(x)}


def _vowel_sign(ch: str) -> bool:
    return (
        0x0900 <= ord(ch) <= 0x0DFF
        and unicodedata.category(ch) in ("Mn", "Mc")
        and "VOWEL SIGN" in unicodedata.name(ch, "")
    )


def w_presentation_forms(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-presentation-forms`: Arabic presentation forms (U+FB50 to U+FEFF) in a gold: a text layer's glyph
    forms, not the letters."""
    return [
        Hit("w-presentation-forms", t.id, repr(s[:40]))
        for s in _strings(t.args)
        if any(0xFB50 <= ord(c) <= 0xFEFF for c in s)
    ]


def w_private_or_control(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-private-or-control`: a private-use character (U+E000 to U+F8FF) or a control character (U+0002 ...)
    in a gold."""
    return [
        Hit("w-private-or-control", t.id, repr(s[:40]))
        for s in _strings(t.args)
        if any(0xE000 <= ord(c) <= 0xF8FF or (ord(c) < 32 and c not in "\n\t") for c in s)
    ]


def w_indic_vowel_first(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-indic-vowel-first`: a dependent vowel sign of an Indic script opens a word (visual-order
    extraction)."""
    if not _scripts(t) & _INDIC_SCRIPTS:
        return []
    return [
        Hit("w-indic-vowel-first", t.id, repr(s[:40]))
        for s in _strings(t.args)
        if any(_vowel_sign(m[1]) for m in _WORD_START.finditer(s))
    ]


def w_legacy_font(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-legacy-font`: a gold in an Indic, Myanmar or Khmer script whose letters are mostly Latin (a
    legacy-font text layer)."""
    if not _scripts(t) & _LEGACY_SCRIPTS or not suite.startswith(
        "multiling_"
    ):  # elsewhere a script tag marks a Latin text on a page of that language
        return []
    out = []
    for s in _page_texts(t.args):  # not a `kind` label such as "page_furniture"
        letters = [c for c in s if c.isalpha()]
        if len(letters) >= 8 and sum(1 for c in letters if _LATIN_LETTER.match(c)) * 2 > len(letters):
            out.append(Hit("w-legacy-font", t.id, repr(s[:40])))
    return out


def w_zawgyi(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-zawgyi`: Zawgyi markers in Myanmar text: the vowel sign E before its consonant, or a Zawgyi-only
    sign."""
    if "mya" not in t.tags:  # Shan and Mon use U+1060 to U+1097 in Unicode
        return []
    return [Hit("w-zawgyi", t.id, repr(s[:40])) for s in _strings(t.args) if _ZAWGYI.search(s)]


def w_ligature(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-ligature`: a ligature character (U+FB00 to U+FB06) in a gold."""
    return [
        Hit("w-ligature", t.id, repr(s[:40]))
        for s in _strings(t.args)
        if any(0xFB00 <= ord(c) <= 0xFB06 for c in s)
    ]


def w_reversed_rtl(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-reversed-rtl`: a Hebrew word that opens with a final-form letter, or an Arabic one that opens with
    teh marbuta: letters in visual order."""
    out = []
    for s in _strings(t.args):
        if any(m[1] in _RTL_FINAL_HEBREW or m[1] == "\u0629" for m in _WORD_START.finditer(s)):
            out.append(Hit("w-reversed-rtl", t.id, repr(s[:40])))
    return out


_MATH_OP = re.compile(rf"[{re.escape(GOLD_MATH_OPERATORS + GOLD_MATH_GLYPHS)}]")


def w_order_math_edge(t: _tests.Test, suite: str) -> list[Hit]:
    """`w-order-math-edge`: an order anchor that opens or closes inside a bracket around an operator
    (`(>97, >99,`): its edge cuts a formula or a range."""
    if t.test_type != "order":
        return []
    out = []
    for k in ("before", "after"):
        s = t.args[k]["text"]
        if (s.count("(") != s.count(")") or s.count("[") != s.count("]")) and _MATH_OP.search(s):
            out.append(Hit("w-order-math-edge", t.id, repr(s[:40])))
    return out


WARN: tuple[Rule, ...] = (
    w_presentation_forms,
    w_private_or_control,
    w_indic_vowel_first,
    w_legacy_font,
    w_zawgyi,
    w_ligature,
    w_reversed_rtl,
    w_order_math_edge,
)


def warn(pages: Sequence[data.Page], tests: Iterable[_tests.Test]) -> list[Hit]:
    """Every hit of the count-only rules (`WARN`); they never fail `lint` or `check`."""
    suite_of = {p.page_id: p.suite for p in pages}
    return [h for t in tests for rule in WARN for h in rule(t, suite_of[t.page_id])]


def _duplicates(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`duplicate`: a page states a claim once: no two of its tests have the same type, args and settings."""
    seen: dict[tuple, str] = {}
    out = []
    for t in tests:
        key = (
            t.page_id,
            t.test_type,
            json.dumps(t.args, sort_keys=True, ensure_ascii=False, default=list),
            json.dumps(t.settings, sort_keys=True, default=list),
        )
        if key in seen:
            out.append(Hit("duplicate", t.id, f"same type, args and settings as {seen[key]}"))
        else:
            seen[key] = t.id
    return out


def _iou(a: Sequence[float], b: Sequence[float]) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    inter = max(w, 0.0) * max(h, 0.0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _duplicate_layout(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`duplicate-layout`: a page labels a region once: no two layout_kind tests of one page have the same
    kind
    and a pair of boxes that overlap by more than half (intersection over union above 0.5)."""
    seen: dict[tuple[str, str], list[tuple[Sequence[float], str]]] = {}
    out = []
    for t in tests:
        if t.test_type != "layout_kind":
            continue
        boxes = [tuple(b) for b in t.params.content.place or ()]
        earlier = seen.setdefault((t.page_id, t.params.kind), [])
        twin = next((other for box in boxes for b, other in earlier if _iou(box, b) > 0.5), None)
        if twin:
            out.append(Hit("duplicate-layout", t.id, f"same kind and a box over half shared with {twin}"))
        earlier.extend((box, t.id) for box in boxes)
    return out


def _absent_contradiction(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-contradiction`: a page does not both claim and forbid a class: no layout_kind test claims a
    kind
    that a layout_absent test of the same page lists as absent. The hit names the layout_kind test."""
    absent: dict[str, dict[str, str]] = {}
    for t in tests:
        if t.test_type == "layout_absent":
            for k in t.params.kinds:
                absent.setdefault(t.page_id, {}).setdefault(k, t.id)
    return [
        Hit(
            "absent-contradiction",
            t.id,
            f"claims kind {t.params.kind!r}, which {absent[t.page_id][t.params.kind]} lists as absent",
        )
        for t in tests
        if t.test_type == "layout_kind" and t.params.kind in absent.get(t.page_id, ())
    ]


def _words_text(text: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", fold.fold(text)).split())


def _claimed(t: _tests.Test) -> str:
    """The folded text a present, absent or verbatim test is about (a number is its digits; a formula,
    none)."""
    c = t.params.content
    return (
        _words_text(getattr(c, "text", None) or getattr(c, "number", None) or "")
        if t.test_type != "verbatim"
        else _words_text(c or "")
    )


def _absent_in_present(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-in-present`: a page does not require text it forbids: no absent test's text lies inside the
    text
    of a present or verbatim test of the same page. The hit names the absent test."""
    present: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type in ("present", "verbatim") and (c := _claimed(t)):
            present[t.page_id].append((c, t.id))
    out = []
    for t in tests:
        if t.test_type == "absent" and (a := _claimed(t)):
            if twin := next((i for c, i in present[t.page_id] if a in c), None):
                out.append(Hit("absent-in-present", t.id, f"its text lies inside {twin}'s"))
    return out


def _reach(adj: Mapping[str, set[str]], src: str) -> set[str]:
    seen: set[str] = set()
    todo = [src]
    while todo:
        for w in adj.get(todo.pop(), ()):
            if w not in seen:
                seen.add(w)
                todo.append(w)
    return seen


def _order_cycle(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`order-cycle`: a page does not require both orders: the order tests of a page, as a graph of before
    to after (the gold's own texts), have no cycle, and no test has the same text before and after. The hit
    names every
    order test on a cycle."""
    by_page: dict[str, list[_tests.Test]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type == "order":
            by_page[t.page_id].append(t)
    out = []
    for orders in by_page.values():
        edges = [(t.params.before, t.params.after, t.id) for t in orders]
        adj: dict[str, set[str]] = collections.defaultdict(set)
        for a, b, _ in edges:
            adj[a].add(b)

        back = {a: _reach(adj, a) for a in list(adj)}
        out += [
            Hit("order-cycle", i, "its after-text leads back to its before-text")
            for a, b, i in edges
            if a == b or a in back.get(b, ())
        ]
    return out


def _repeat_counts(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`repeat-counts`: one count for one text: no two repeat tests of a page give the same text two counts.
    The hit names the later test."""
    seen: dict[tuple[str, str], tuple[int, str]] = {}
    out = []
    for t in tests:
        if t.test_type != "repeat":
            continue
        c = t.params.content
        key = (t.page_id, (getattr(c, "text", None) or getattr(c, "number", "")).strip())
        if key in seen and seen[key][0] != t.params.expected_count:
            out.append(Hit("repeat-counts", t.id, f"the count differs from {seen[key][1]}'s"))
        seen.setdefault(key, (t.params.expected_count, t.id))
    return out


def _format_both_ways(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`format-both-ways`: a span is not claimed with and without a style: no mark is in one format test's
    marks and another's absent list for the same span, before-text and after-text (nor in both lists of
    one)."""
    spans: dict[tuple[str, str, str, str], list[tuple[set[str], set[str], str]]] = collections.defaultdict(
        list
    )
    out = []
    for t in tests:
        if t.test_type != "format":
            continue
        p = t.params
        key = (t.page_id, _words_text(p.span), _words_text(p.before or ""), _words_text(p.after or ""))
        on, off = set(p.marks), set(p.absent)
        twin = next((i for m, a, i in spans[key] if on & a or off & m), None)
        if twin or on & off:
            out.append(Hit("format-both-ways", t.id, f"a mark is claimed both ways with {twin or 'itself'}"))
        spans[key].append((on, off, t.id))
    return out


def _layout_kind_overlap(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`layout-kind-overlap`: a region has one kind: no two layout_kind tests of one page with different kinds
    have boxes that overlap by more than half (intersection over union above 0.5). The hit names the later."""
    seen: dict[str, list[tuple[Sequence[float], str, str]]] = collections.defaultdict(list)
    out = []
    for t in tests:
        if t.test_type != "layout_kind":
            continue
        boxes = [tuple(b) for b in t.params.content.place or ()]
        twin = next(
            (i for box in boxes for b, k, i in seen[t.page_id] if k != t.params.kind and _iou(box, b) > 0.5),
            None,
        )
        if twin:
            out.append(
                Hit("layout-kind-overlap", t.id, f"another kind, over half the box shared with {twin}")
            )
        seen[t.page_id].extend((box, t.params.kind, t.id) for box in boxes)
    return out


def _blank_field_labels(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`blank-field-label`: a gold uses a label that is unique on the page (present-text.md, "A label printed
    twice"). The gold holds no page text, so the check is of the page's own blank_field tests: a label that is
    another test's, or that lies as whole words inside another test's label or stop (`Name` in `Last Name`),
    is a label the page probably prints twice. A longer stop the test itself lists holds a copy that is that
    stop's, not a second copy ("A copy inside a longer stop"), so it is no hit."""
    fold = _words_text
    by_page: dict[str, list[_tests.Test]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type == "blank_field" or t.settings.get("blank_after"):
            by_page[t.page_id].append(t)
    out = []
    for fields in by_page.values():
        labels = [fold((t.args.get("label") or t.args["content"])["text"]) for t in fields]
        own = [{fold(x["text"]) for x in t.args.get("stops", ())} for t in fields]
        for i, (t, label) in enumerate(zip(fields, labels, strict=True)):
            others = [x for j, x in enumerate(labels) if j != i]
            twin = label in others
            held = {x for j, st in enumerate(own) if j != i for x in st} | set(others)
            inside = next((x for x in sorted(held - own[i]) if x != label and f" {label} " in f" {x} "), None)
            if twin or inside:
                also = "another test's" if twin else repr(inside)
                out.append(Hit("blank-field-label", t.id, f"the label is also {also}"))
    return out


def _max_tables_scope(tests: Sequence[_tests.Test], suite_of: Mapping[str, str]) -> list[Hit]:
    """`max-tables-scope`: no max_tables test on a page that has a figure (a figure_text test or a layout_kind
    figure), or in a form suite, where a table count is not the page's (max_tables.md)."""
    figure = {
        t.page_id
        for t in tests
        if t.test_type == "figure_text" or (t.test_type == "layout_kind" and t.params.kind == "figure")
    }
    return [
        Hit("max-tables-scope", t.id, "max_tables on a page with a figure or in a form suite")
        for t in tests
        if t.test_type == "max_tables" and (t.page_id in figure or suite_of[t.page_id] in _FORM_SUITES)
    ]


def _max_tables_value(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`max-tables-positive`: a max_tables test allows at least one table (`max` >= 1): a page that must hold
    none is claimed by a layout_absent test of kind table, not by a count of 0."""
    return [
        Hit("max-tables-positive", t.id, f"max_tables is {t.params.max_tables}, below 1")
        for t in tests
        if t.test_type == "max_tables" and t.params.max_tables < 1
    ]


def _max_tables_vs_absent(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`max-tables-vs-absent`: a page does not both count its tables and forbid them: no max_tables test on a
    page
    whose layout_absent test lists `table`. The hit names the max_tables test."""
    absent = {t.page_id: t.id for t in tests if t.test_type == "layout_absent" and "table" in t.params.kinds}
    return [
        Hit(
            "max-tables-vs-absent",
            t.id,
            f"max_tables on a page where {absent[t.page_id]} lists table as absent",
        )
        for t in tests
        if t.test_type == "max_tables" and t.page_id in absent
    ]


_TRANSCRIPTION_TYPES = frozenset(
    {"present", "order", "repeat", "verbatim", "no_excess_repeats", "table_cell", "figure_text"}
)


def _absent_floor(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-floor`: an absent text is long enough to name a reading: 2 words or 8 folded characters, or one
    symbol glyph (`text_claims.absent_floor_ok`, the loader's floor)."""
    return [
        Hit(
            "absent-floor",
            t.id,
            f"{t.params.content.text!r} is under {text_claims.ABSENT_MIN_WORDS} words and "
            f"{text_claims.ABSENT_MIN_CHARS} characters",
        )
        for t in tests
        if t.test_type == "absent"
        and not (
            text_claims.absent_floor_ok(t.params.content.text) or text_claims.is_glyph(t.params.content.text)
        )
    ]


def _absent_unique(tests: Sequence[_tests.Test]) -> list[Hit]:
    """`absent-unique`: an absent text is not on its page. The page's true text is its gold transcription (the
    text of its other tests, one line per string); an absent test the scorer finds in it (`absent_collisions`,
    the edit budget included) forbids what the page prints, so a model that reads the page right fails it."""
    lines: dict[str, list[str]] = collections.defaultdict(list)
    for t in tests:
        if t.test_type in _TRANSCRIPTION_TYPES and not t.settings.get("absent"):
            lines[t.page_id].extend(s for s in _page_texts(t.args) if s.strip())
    return [
        Hit("absent-unique", t.id, "the scorer finds its text in the page's own gold transcription")
        for t in tests
        if t.test_type == "absent"
        and lines.get(t.page_id)
        and text_claims.absent_collisions(["\n".join(lines[t.page_id])], t.params.content)
    ]


_ERA_TAG = re.compile(r"c\d\d")
_NOT_LANG = frozenset(vocab.ROLES) | frozenset(vocab.YES_NO)
_KIND_ROLE = {
    "equation": "math",
    "page_furniture": "header_footer",
    "footnote": "footnote",
    "table": "table",
    "caption": "caption",
    "heading": "heading",
    "figure": "figure",
}

# What a page may lack, by Hunter's decision (the era and region of a page its source does not date or place):
# the suite (or page) and the reason. A page of any other suite carries both, and a gap is a gap to fill.
_SYNTHETIC = ("synth_copies", "synth_exact", "multiling_retypeset", "rotation_skew")
_BORN_DIGITAL = (
    "olmo_arxiv_math",
    "olmo_long_tiny_text",
    "olmo_multi_column",
    "olmo_table_tests",
    "multiling_finepdfs",
)
# Suites with pages the source neither dates nor places (Hunter, 2026-12-13): no fact to tag from, so no tag.
_NO_SOURCE_ERA = (
    "olmo_old_scans",
    "olmo_old_scans_math",
    "multiling_wikisource",
    "forms_filled",
    "realdoc_pages",
    "handwriting_samples",
    "gov_declassified",
    "realdoc_pdfs",
    "tiny_plans",
    "docparsing_images",
    "large_format",
    "parsebench_docs",
    "numbers_gov",
    "forms_documentcloud",
)
_NO_SOURCE_REGION = (
    "olmo_old_scans",
    "olmo_old_scans_math",
    "docparsing_images",
    "multiling_wikisource",
    "realdoc_pdfs",
    "parsebench_docs",
    "realdoc_pages",
    "tables_derived",
    "numbers_records",
    "forms_documentcloud",
    "newspapers",
    "handwriting_samples",
)
TAG_EXEMPT_SUITES: dict[str, dict[str, str]] = {
    "century": {
        **dict.fromkeys(_SYNTHETIC, "synthetic page: no source date"),
        "blank_pages": "blank or near-blank scans: no printed date",
        "books_math": "classic works: the date of the work is not a fact of the scan",
        **dict.fromkeys(_BORN_DIGITAL, "no source: undated born-digital page"),
        **dict.fromkeys(_NO_SOURCE_ERA, "no source: the page is undated"),
    },
    "geo": {
        **dict.fromkeys(_SYNTHETIC, "synthetic page: no source country"),
        "blank_pages": "blank or near-blank scans: no printed country",
        "books_math": "classic works: the country of the work is not a fact of the scan",
        **dict.fromkeys(_BORN_DIGITAL, "born-digital arXiv, OLMo or FinePDFs page: no source country"),
        **dict.fromkeys(_NO_SOURCE_REGION, "no source: the page's country is not stated"),
    },
}
# Pages exempt one by one: the 13 filled immigration forms whose issuing country the form does not state.
TAG_EXEMPT_PAGES: dict[str, dict[str, str]] = {
    "geo": dict.fromkeys(
        (
            "forms_filled-fv2_0362bbf571-p1",
            "forms_filled-fv2_0362bbf571-p2",
            "forms_filled-fv2_12b32af096-p3",
            "forms_filled-fv2_2af6a209b2-p1",
            "forms_filled-fv2_5ef537ffb6-p2",
            "forms_filled-fv2_9400fb2148-p8",
            "forms_filled-fv2_c301437faa-p1",
            "forms_filled-fv2_c301437faa-p4",
            "forms_filled-fv2_d3e0d19a00-p1",
            "forms_filled-fv2_d3e0d19a00-p3",
            "forms_filled-fv2_d9ee300ca1-p1",
            "forms_filled-fv2_deb98b08fb-p1",
            "forms_filled-fv2_deb98b08fb-p3",
        ),
        "immigration form: the issuing country is ambiguous",
    ),
}


def _tag_coverage(tests: Sequence[_tests.Test], suite_of: Mapping[str, str]) -> list[Hit]:
    """`tag-coverage`: tags state what a page is, and a page states it completely (tags never grade).
    (a) `tag-script` / `tag-language`: a test that prints letters has a script tag (the Unicode script of its
    letters) and a language tag; (b) `tag-role`: a layout_kind of a
    kind with a role tag (`_KIND_ROLE`), and a table_cell, carries that tag; (c) `tag-single`: one era and one
    region per test; (d) `tag-page-era` / `tag-page-region`: every page of a suite not in `TAG_EXEMPT_SUITES`,
    and not
    in `TAG_EXEMPT_PAGES`, carries an era and a region on some test."""
    by_page: dict[str, list[_tests.Test]] = collections.defaultdict(list)
    for t in tests:
        by_page[t.page_id].append(t)

    def of(t: _tests.Test, rx: re.Pattern[str], lang: bool = False) -> list[str]:
        return [x for x in t.tags if rx.fullmatch(x) and not (lang and x in _NOT_LANG)]

    out = []
    for page, ts in by_page.items():
        suite = suite_of[page]
        for t in ts:
            if any(c.isalpha() for s in _page_texts(t.args) for c in s):
                if not of(t, _tests.SCRIPT_TAG):
                    out.append(Hit("tag-script", t.id, "prints letters but has no script tag"))
                if not of(t, _tests.LANG_TAG, True):
                    out.append(Hit("tag-language", t.id, "prints letters but has no language tag"))
            role = (
                _KIND_ROLE.get(t.settings.get("kind"))
                if t.test_type == "layout_kind"
                else "table"
                if t.test_type == "table_cell"
                else None
            )
            if role and role not in t.tags:
                out.append(
                    Hit(
                        "tag-role",
                        t.id,
                        f"a {t.settings.get('kind', t.test_type)} test without the {role} tag",
                    )
                )
            for rx, what in ((_ERA_TAG, "era"), (_tests.REGION_TAG, "region")):
                if len(of(t, rx)) > 1:
                    out.append(Hit("tag-single", t.id, f"more than one {what} tag: {of(t, rx)}"))
        for rx, what, key in ((_ERA_TAG, "era", "century"), (_tests.REGION_TAG, "region", "geo")):
            if (
                suite not in TAG_EXEMPT_SUITES[key]
                and page not in TAG_EXEMPT_PAGES.get(key, ())
                and not any(of(t, rx) for t in ts)
            ):
                out.append(
                    Hit(
                        f"tag-page-{what}",
                        ts[0].id,
                        f"no test of the page carries an {what} tag, and suite {suite} is not exempt",
                    )
                )
    return out


def exemptions(root: Path) -> dict[str, dict[str, str]]:
    """The gold's `lint_exempt.json` (`{rule: {test id: source}}`), or none."""
    f = Path(root) / EXEMPT_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def lint(
    pages: Sequence[data.Page],
    tests: Iterable[_tests.Test],
    exempt: Mapping[str, Mapping[str, str]] | None = None,
    strict: bool = False,
) -> list[Hit]:
    """Every hit of every rule over `tests` (the tests of `pages`) that its rule's exemptions do not list;
    with `strict`, the release's rules (`STRICT`), which refuse the older form of a test as well."""
    suite_of = {p.page_id: p.suite for p in pages}
    tests = list(tests)
    rules = STRICT if strict else PER_TEST
    hits = [h for t in tests for rule in rules for h in rule(t, suite_of[t.page_id])]
    hits += _duplicates(tests)
    hits += _duplicate_layout(tests)
    hits += _max_tables_scope(tests, suite_of)
    hits += _max_tables_value(tests)
    hits += _max_tables_vs_absent(tests)
    if strict:
        hits += _absent_contradiction(tests)
        for rule in (
            _absent_floor,
            _absent_unique,
            _absent_in_present,
            _order_cycle,
            _repeat_counts,
            _format_both_ways,
            _layout_kind_overlap,
        ):
            hits += rule(tests)
    if strict:
        hits += _tag_coverage(tests, suite_of)
    if strict:  # a judgement of the page's labels, for the release gate: a person rules the hits
        hits += _blank_field_labels(tests)
    return [h for h in hits if h.test_id not in (exempt or {}).get(h.rule, ())]


def counts(hits: Iterable[Hit]) -> dict[str, int]:
    return dict(sorted(collections.Counter(h.rule for h in hits).items()))


def check(
    pages: Sequence[data.Page],
    tests: Iterable[_tests.Test],
    exempt: Mapping[str, Mapping[str, str]] | None = None,
) -> None:
    """The release gate: raise when any rule has a hit, `legacy-form` included, naming the count per rule and
    a few tests."""
    hits = lint(pages, tests, exempt, strict=True)
    if hits:
        raise ValueError(f"gold lint: {counts(hits)}; e.g. {[tuple(h) for h in hits[:3]]}")
