"""Invariance matrix 2 (M913-M919): cross-script parity of number, separator, raised-run, wrap,
order, and comb laws.

Every test calls the scorer through its real entry point (`UnitTests.score -> compare.score -> runners.run`).
Scripts covered (17):
  Digit scripts (8): ASCII, Arabic-Indic, Extended Arabic-Indic (Persian), Devanagari, Bengali,
  Thai, Lao, Khmer.
  Letter scripts (15): ASCII, Cyrillic, Greek, Armenian, Georgian, Arabic, Hebrew, Devanagari, Bengali,
                       Han, kana, Hangul, Thai, Lao, Khmer.

Laws covered (each cites the doc line stating script-freedom or its exact script restriction):
  M913: decimal comma and point (including `0,250/10`)
  M914: group separators and group spaces
  M915: signs (`-`, `−`, `–`, `+`, `＋`, `±`)
  M916: raised/lowered digits after a host letter (`X<sup>23</sup>`, `X<sub>2</sub>`)
  M917: wrap hyphen joins (`ab-<br>cd`)
  M918: order containment (a claim inside a longer word: spaced vs unspaced scripts)
  M919: combs (digit combs across all digit scripts; capital-letter combs in cased scripts;
  caseless/lowercase not touched)
"""

from typing import Any

import pytest

from metamorphic.common import HOLDS, relation
from omni_parse_bench.scorers.unit_tests import tests as _tests
from omni_parse_bench.scorers.unit_tests.unit_tests import UnitTests

_SCORER = UnitTests()


def _score(test_type: str, args: dict[str, Any], page: str, settings: dict[str, Any] | None = None) -> bool:
    """Run one test through the real entry point: UnitTests.score -> compare.score -> runners.run."""
    doc = {
        "tests": [
            {
                "id": "m_script",
                "test_type": test_type,
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": args,
                "settings": settings or {},
            }
        ],
    }
    parsed = _tests.parse("script_page", doc)
    result = _SCORER.score({"html": page}, parsed)
    assert result.result["scorer_errors"] == 0, result.details
    return result.details[0]["result"] == "pass"


def _present_text(gold: str, page: str) -> bool:
    return _score("present", {"content": {"text": gold, "max_diffs": 0}}, page)


def _present_number(gold: str, page: str) -> bool:
    return _score("present", {"content": {"number": gold}}, page)


def _order(before: str, after: str, page: str) -> bool:
    return _score(
        "order", {"before": {"text": before, "max_diffs": 0}, "after": {"text": after, "max_diffs": 0}}, page
    )


# --------------------------------------------------------------------------- scripts

DIGIT_SCRIPTS: list[tuple[str, str]] = [
    ("ascii", "0123456789"),
    ("arabic_indic", "٠١٢٣٤٥٦٧٨٩"),
    ("persian", "۰۱۲۳۴۵۶۷۸۹"),
    ("devanagari", "०१२३४५६७८९"),
    ("bengali", "০১২৩৪৫৬৭৮৯"),
    ("thai", "๐๑๒๓๔๕๖๗๘๙"),
    ("lao", "໐໑໒໓໔໕໖໗໘໙"),
    ("khmer", "០១២៣៤៥៦៧៨៩"),
]


def _tr(s: str, digits: str) -> str:
    """Translate ASCII digits in `s` into `digits` (0..9)."""
    return s.translate(str.maketrans("0123456789", digits))


# (name, spaced, cased, host, wrap_left, wrap_right, sub_word, longer_word, comb_upper, comb_lower)
LETTER_SCRIPTS: list[
    tuple[str, bool, bool, str, str, str, str, str, tuple[str, str, str], tuple[str, str, str]]
] = [
    # Spaced, cased (5)
    ("ascii", True, True, "X", "ab", "cd", "Total", "Totally", ("A", "B", "C"), ("a", "b", "c")),
    ("cyrillic", True, True, "Ж", "аб", "вг", "Тест", "Тестов", ("Ж", "Д", "Ф"), ("ж", "д", "ф")),
    ("greek", True, True, "Λ", "αβ", "γδ", "Δέλτα", "Δέλταλ", ("Δ", "Λ", "Φ"), ("δ", "λ", "φ")),
    ("armenian", True, True, "Ա", "աբ", "գդ", "Բարև", "Բարևել", ("Ա", "Բ", "Գ"), ("ա", "բ", "գ")),
    ("georgian", True, True, "ბ", "აბ", "გდ", "სახლი", "სახლის", ("Ა", "Ბ", "Გ"), ("ა", "ბ", "გ")),
    # Spaced, caseless (4)
    ("arabic", True, False, "ك", "كت", "اب", "كتاب", "كتابة", ("ك", "ت", "ب"), ("ك", "ت", "ب")),
    ("hebrew", True, False, "ש", "של", "ום", "שלום", "שלומי", ("ש", "ל", "מ"), ("ש", "ל", "מ")),
    ("devanagari", True, False, "क", "नग", "रम", "नगर", "नगरम", ("क", "ख", "ग"), ("क", "ख", "ग")),
    ("bengali", True, False, "ক", "নগ", "রম", "নগর", "নগরম", ("ক", "খ", "গ"), ("ক", "খ", "গ")),
    # Unspaced, caseless (6)
    ("han", False, False, "猫", "研", "究", "研究", "研究方法", ("研", "究", "方"), ("研", "究", "方")),
    ("kana", False, False, "ア", "テス", "ト", "テスト", "テスト名", ("ア", "イ", "ウ"), ("ア", "イ", "ウ")),
    ("hangul", False, False, "한", "한글", "문서", "한국", "한국어", ("한", "국", "어"), ("한", "국", "어")),
    ("thai", False, False, "ก", "ไท", "ย", "ไทย", "ไทยแลนด์", ("ก", "ข", "ค"), ("ก", "ข", "ค")),
    ("lao", False, False, "ກ", "ລາ", "ວ", "ລາວ", "ລາວພາສາ", ("ກ", "ຂ", "ຄ"), ("ກ", "ຂ", "ຄ")),
    ("khmer", False, False, "ក", "កា", "រ", "ការ", "ការងារ", ("ក", "ខ", "គ"), ("ក", "ខ", "គ")),
]

# Scripts whose inter-character space is dropped or free by script rule (reader.md:52, chain.md:19),
# not by comb.
_FREE_SPACE_SCRIPTS = frozenset({"han", "kana", "hangul", "thai", "lao", "khmer"})


# --------------------------------------------------------------------------- M913: decimal comma and point


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x 12 decimal point/comma and decimal-slash cases (incl. "
    f"0,250/10)",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_decimal_comma_and_point_parity_across_digit_scripts(script_name, digits):
    """Decimal point, decimal comma, and decimal-slash bounds (including `0,250/10`) give the same verdict in
    every digit script: `12.5` is not `12,5` or `12.50`; `12,5` is not `12.5` or `12, 5`; `0,250/10` holds
    `0,250` and `10` (not `0,25`); `0.23/0.14` holds `0.23` and `0.14` (not `0.23` in `0.231/0.14`). [M913]
    Why it matters for a score: docs/scoring/reader.md:107-108 ('digits of one script, with `.`, `,`...'),
    docs/scoring/present-number.md:39-41 ('A slash between two numbers, at least one written with a
    decimal point
    or comma, bounds both as a space would'), and docs/scoring/present-number.md:198,200 (`num-decimal-comma`,
    `num-digit-script`) state these laws script-free."""
    d = lambda s: _tr(s, digits)
    checks = [
        # Decimal point (Text and Number)
        ("12.5 pass text", _present_text(d("12.5"), f"<p>{d('12.5')}</p>"), True),
        ("12.5 pass number", _present_number(d("12.5"), f"<p>{d('12.5')}</p>"), True),
        ("12.5 vs 12,5", _present_text(d("12.5"), f"<p>{d('12,5')}</p>"), False),
        ("12.5 vs 12,5 number", _present_number(d("12.5"), f"<p>{d('12,5')}</p>"), False),
        ("12.5 vs 12.50", _present_text(d("12.5"), f"<p>{d('12.50')}</p>"), False),
        # Decimal comma (Text; loader refuses 12,5 as Number per present-number.md:95)
        ("12,5 pass", _present_text(d("12,5"), f"<p>{d('12,5')}</p>"), True),
        ("12,5 vs 12.5", _present_text(d("12,5"), f"<p>{d('12.5')}</p>"), False),
        ("12,5 vs 12, 5", _present_text(d("12,5"), f"<p>{d('12, 5')}</p>"), False),
        # Decimal-point slash: 0.23/0.14 (present-number.md:39-41)
        ("0.23 in 0.23/0.14", _present_text(d("0.23"), f"<p>{d('0.23/0.14')}</p>"), True),
        ("0.14 in 0.23/0.14", _present_text(d("0.14"), f"<p>{d('0.23/0.14')}</p>"), True),
        ("0.23 not in 0.231/0.14", _present_text(d("0.23"), f"<p>{d('0.231/0.14')}</p>"), False),
        # Decimal-comma slash: 0,250/10 (present-number.md:39-41,94)
        ("0,250 in 0,250/10 text", _present_text(d("0,250"), f"<p>{d('0,250/10')}</p>"), True),
        ("0,250 in 0,250/10 number", _present_number(d("0,250"), f"<p>{d('0,250/10')}</p>"), True),
        ("10 in 0,250/10", _present_text(d("10"), f"<p>{d('0,250/10')}</p>"), True),
        ("0,25 not in 0,250/10", _present_text(d("0,25"), f"<p>{d('0,250/10')}</p>"), False),
    ]
    bad = [f"{script_name}: {name} got {got}, expected {exp}" for name, got, exp in checks if got is not exp]
    assert not bad, "; ".join(bad)


# --------------------------------------------------------------------------- M914: group separators
# and spaces


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x 12 group-separator and group-space cases "
    f"(US, EU, space/NBSP/NNBSP, "
    f"apostrophe)",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_group_separators_and_spaces_parity_across_digit_scripts(script_name, digits):
    """Thousands separators (comma, dot, apostrophe) and group spaces (space, NBSP, narrow NBSP) obey the same
    strict-spelling and space-equivalence laws in every digit script. [M914]
    Why it matters for a score: docs/scoring/reader.md:107-108,122 and docs/scoring/present-number.md:193-196
    (`num-group-us`, `num-group-eu`, `num-group-space`, `num-group-apostrophe`) define grouping over
    'digits of
    one script' with no script restriction."""
    d = lambda s: _tr(s, digits)
    # US grouping (comma)
    assert _present_number(d("1,234"), f"<p>{d('1,234')}</p>"), (script_name, "1,234 pass")
    assert not _present_number(d("1,234"), f"<p>{d('1234')}</p>"), (script_name, "1,234 vs 1234")
    assert not _present_number(d("1,234"), f"<p>{d('1.234')}</p>"), (script_name, "1,234 vs 1.234")
    assert not _present_number(d("1,234"), f"<p>{d('1 234')}</p>"), (script_name, "1,234 vs 1 234")

    # Space grouping (ASCII space, NBSP U+00A0, narrow NBSP U+202F)
    assert _present_number(d("1 234"), f"<p>{d('1\u00a0234')}</p>"), (script_name, "1 234 vs NBSP")
    assert _present_number(d("1 234"), f"<p>{d('1\u202f234')}</p>"), (script_name, "1 234 vs NNBSP")
    assert not _present_number(d("1 234"), f"<p>{d('1234')}</p>"), (script_name, "1 234 vs 1234")
    assert not _present_number(d("1 234"), f"<p>{d('1,234')}</p>"), (script_name, "1 234 vs 1,234")

    # EU grouping (dot + decimal comma, with currency sign)
    assert _present_number(d("1.234,56"), f"<p>{d('1.234,56')} €</p>"), (script_name, "1.234,56 in EU €")
    assert not _present_number(d("1.234,56"), f"<p>{d('1,234.56')}</p>"), (script_name, "1.234,56 vs US")

    # Apostrophe grouping (' and ’)
    assert _present_text(d("1'234"), f"<p>{d('1’234')}</p>"), (script_name, "1'234 vs curly")
    assert not _present_text(d("1'234"), f"<p>{d('1234')}</p>"), (script_name, "1'234 vs 1234")


# --------------------------------------------------------------------------- M915: signs


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x 12 sign cases (-, −, –, +, ＋, ±; pass and fail)",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_signs_parity_across_digit_scripts(script_name, digits):
    """Signs (`-`, `−`, `–`, `+`, `＋`, `±`) bind to numbers identically in every digit script: `-`,
    `−`, and `–`
    are one minus sign; `+` and `＋` are one plus sign; a dropped, added, or spaced sign fails. [M915]
    Why it matters for a score: docs/scoring/reader.md:104-106 and
    docs/scoring/present-number.md:33-34,202-203
    (`num-sign`, `num-plus-minus`) state sign binding script-free."""
    d = lambda s: _tr(s, digits)
    # Minus sign equivalence & strictness
    assert _present_number(d("-12"), f"<p>{d('-12')}</p>"), (script_name, "-12 pass")
    assert _present_number(d("-12"), f"<p>{d('−12')}</p>"), (script_name, "-12 vs U+2212")
    assert _present_number(d("-12"), f"<p>{d('–12')}</p>"), (script_name, "-12 vs en-dash")
    assert not _present_number(d("-12"), f"<p>{d('12')}</p>"), (script_name, "-12 vs 12")
    assert not _present_number(d("-12"), f"<p>{d('- 12')}</p>"), (script_name, "-12 vs - 12")

    # Bare number never matches a signed number
    assert not _present_number(d("12"), f"<p>{d('-12')}</p>"), (script_name, "12 not in -12")
    assert not _present_number(d("12"), f"<p>{d('−12')}</p>"), (script_name, "12 not in −12")
    assert not _present_number(d("12"), f"<p>{d('+12')}</p>"), (script_name, "12 not in +12")
    assert not _present_number(d("12"), f"<p>{d('±12')}</p>"), (script_name, "12 not in ±12")

    # Plus and plus-minus (Text claims; loader refuses +5/±5 as Number per reader.md:122)
    assert _present_text(d("+5"), f"<p>{d('＋5')}</p>"), (script_name, "+5 vs fullwidth ＋5")
    assert not _present_text(d("+5"), f"<p>{d('5')}</p>"), (script_name, "+5 vs 5")
    assert _present_text(d("±5"), f"<p>{d('±5')}</p>"), (script_name, "±5 pass")
    assert not _present_text(d("±5"), f"<p>{d('5')}</p>"), (script_name, "±5 vs 5")


# --------------------------------------------------------------------------- M916: raised/lowered
# digits after host


@relation(
    HOLDS,
    domain=f"{len(LETTER_SCRIPTS)} letter scripts x 6 raised/lowered digit cases (X<sup>23</sup>, "
    f"X<sub>2</sub>)",
)
@pytest.mark.parametrize("spec", LETTER_SCRIPTS, ids=[s[0] for s in LETTER_SCRIPTS])
def test_raised_and_lowered_digits_after_host_letter_across_scripts(spec):
    """After a host letter `X` of any script, `X<sup>23</sup>` passes `X` (free footnote mark) and
    `X23` (glued
    raised digits) and fails `X2` (whole-run atomicity) and `X24` (wrong digit); `X<sub>2</sub>`
    passes `X2` and
    fails `X3`. [M916]
    Why it matters for a score: docs/scoring/chain.md:33 (`sup_digits`), docs/scoring/reader.md:214-224
    (`raised-run-whole`) and 287-294 (`marks_any`), and docs/scoring/present-text.md:607-608 state raised and
    lowered runs after a host letter script-free."""
    script_name, _, _, host = spec[:4]
    sub_page = f"<p>{host}<sub>2</sub></p>"
    sup_page = f"<p>{host}<sup>23</sup></p>"
    checks = [
        (f"{host}2 in {sub_page}", _present_text(f"{host}2", sub_page), True),
        (f"{host}3 not in {sub_page}", _present_text(f"{host}3", sub_page), False),
        (f"{host} in {sup_page}", _present_text(host, sup_page), True),
        (f"{host}23 in {sup_page}", _present_text(f"{host}23", sup_page), True),
        (f"{host}2 not in {sup_page}", _present_text(f"{host}2", sup_page), False),
        (f"{host}24 not in {sup_page}", _present_text(f"{host}24", sup_page), False),
    ]
    bad = [f"{script_name}: {name} got {got}, expected {exp}" for name, got, exp in checks if got is not exp]
    assert not bad, "; ".join(bad)


# --------------------------------------------------------------------------- M917: wrap hyphen joins


@relation(
    HOLDS,
    domain=f"{len(LETTER_SCRIPTS)} letter scripts x 3 wrap hyphen cases (ab-<br>cd matches abcd and ab-cd, "
    f"fails wrong)",
)
@pytest.mark.parametrize("spec", LETTER_SCRIPTS, ids=[s[0] for s in LETTER_SCRIPTS])
def test_wrap_hyphen_join_parity_across_letter_scripts(spec):
    """A hyphen wrapped over a `<br>` line end (`ab-<br>cd`) joins its word across every letter script (cased
    lowercase and caseless): `abcd` and `ab-cd` both pass, while a wrong second half fails. [M917]
    Why it matters for a score: docs/scoring/chain.md:46 (`wrap_free`), docs/scoring/reader.md:191-196
    (`wrap_flat`), and docs/scoring/present-text.md:766-767 (`blank-cjk-wrap-flat`, showing CJK
    `数-<br>学方法`)
    apply line-end hyphen joins across scripts."""
    script_name, _, _, _, left, right = spec[:6]
    page = f"<p>{left}-<br>{right}</p>"
    assert _present_text(f"{left}{right}", page), (script_name, f"{left}{right} in {page}")
    assert _present_text(f"{left}-{right}", page), (script_name, f"{left}-{right} in {page}")
    assert not _present_text(f"{left}zzz", page), (script_name, f"wrong word must fail {page}")


# --------------------------------------------------------------------------- M918: order containment


@relation(
    HOLDS,
    domain=f"{len(LETTER_SCRIPTS)} letter scripts (9 spaced, 6 unspaced) x 2 order-containment checks",
)
@pytest.mark.parametrize("spec", LETTER_SCRIPTS, ids=[s[0] for s in LETTER_SCRIPTS])
def test_order_containment_respects_spaced_vs_unspaced_scripts(spec):
    """In `order`, a claim inside a longer word of a spaced script (ASCII, Cyrillic, Greek,
    Armenian, Georgian,
    Arabic, Hebrew, Devanagari, Bengali) is NOT found (`word_edges`), whereas in an unspaced script
    (Han, kana,
    Hangul, Thai, Lao, Khmer) each cluster is a token so the substring IS found and ordered. [M918]
    Why it matters for a score: docs/scoring/chain.md:36 (`word_edges`), docs/scoring/order.md:19,70, and
    docs/scoring/repeat.md:22-26 explicitly restrict unspaced token boundaries to Han, kana, Hangul,
    Thai, Lao,
    Khmer, Myanmar, and Tibetan, keeping spaced scripts bounded at whole words."""
    script_name, spaced, _, _, _, _, sub_word, longer_word = spec[:8]
    page = f"<p>{longer_word}</p><p>ZZEND</p>"
    got = _order(sub_word, "ZZEND", page)
    if spaced:
        assert not got, (script_name, f"spaced script: {sub_word!r} must not match inside {longer_word!r}")
        assert _order(longer_word, "ZZEND", page), (script_name, f"whole word {longer_word!r} must pass")
    else:
        assert got, (script_name, f"unspaced script: {sub_word!r} must match inside {longer_word!r}")
        assert not _order("ZZEND", sub_word, page), (
            script_name,
            f"reversed order must fail for {sub_word!r}",
        )


# --------------------------------------------------------------------------- M919: combs


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts (spaced + barred digit combs) + {len(LETTER_SCRIPTS)} "
    f"letter scripts "
    "(cased uppercase joins, cased lowercase & caseless scripts not touched)",
)
@pytest.mark.parametrize(
    "kind,label,payload",
    [("digit", name, digits) for name, digits in DIGIT_SCRIPTS]
    + [("letter", spec[0], spec) for spec in LETTER_SCRIPTS],
    ids=[f"digit:{name}" for name, _ in DIGIT_SCRIPTS] + [f"letter:{spec[0]}" for spec in LETTER_SCRIPTS],
)
def test_comb_law_and_documented_script_restriction(kind, label, payload):
    """Digit combs (`1 2 3 4` and `|1|2|3|4|` <-> `1234`) join in every digit script; single
    capital-letter combs
    (`A B C` <-> `ABC`) join in cased scripts; lowercase single letters and scripts without capitals are NOT
    touched by the comb rule (Han/kana/Hangul drop inter-character spaces by their own space rule,
    not combs). [M919]
    Why it matters for a score: docs/scoring/reader.md:268 ('two or more single capital letters or
    digits') states
    digit and capital combs script-free, while docs/scoring/reader.md:281 ('Not touched: lower-case
    single letters;
    scripts without capitals') explicitly restricts letter combs to cased uppercase letters."""
    if kind == "digit":
        digits = payload
        d = lambda s: _tr(s, digits)
        assert _present_text(d("1234"), f"<p>{d('1 2 3 4')}</p>"), (label, "spaced digit comb -> joined")
        assert _present_text(d("1 2 3 4"), f"<p>{d('1234')}</p>"), (label, "joined -> spaced digit comb")
        assert _present_text(d("1234"), f"<p>|{d('1')}|{d('2')}|{d('3')}|{d('4')}|</p>"), (
            label,
            "barred digit comb",
        )
        assert not _present_text(d("1235"), f"<p>{d('1 2 3 4')}</p>"), (label, "changed digit fails")
    else:
        script_name, _, cased, _, _, _, _, _, upper, lower = payload
        u_joined = "".join(upper)
        u_spaced = " ".join(upper)
        l_joined = "".join(lower)
        l_spaced = " ".join(lower)
        if cased:
            assert _present_text(u_joined, f"<p>{u_spaced}</p>"), (
                script_name,
                f"upper comb {u_spaced!r} -> {u_joined!r}",
            )
            assert _present_text(u_spaced, f"<p>{u_joined}</p>"), (
                script_name,
                f"upper comb {u_joined!r} -> {u_spaced!r}",
            )
            # Lowercase single letters are NOT touched (reader.md:281)
            assert not _present_text(l_joined, f"<p>{l_spaced}</p>"), (
                script_name,
                f"lower {l_spaced!r} must not join",
            )
        elif script_name not in _FREE_SPACE_SCRIPTS:
            # Caseless scripts with charged spaces are NOT touched by combs (reader.md:281)
            assert not _present_text(l_joined, f"<p>{l_spaced}</p>"), (
                script_name,
                f"caseless {l_spaced!r} must not join",
            )
            assert _present_text(l_spaced, f"<p>{l_spaced}</p>"), (
                script_name,
                f"caseless {l_spaced!r} matches itself",
            )
        else:
            # Han, kana, Hangul: barred comb `|x|y|z|` is NOT touched because caseless (reader.md:281)
            barred = f"|{lower[0]}|{lower[1]}|{lower[2]}|"
            assert not _present_text(l_joined, f"<p>{barred}</p>"), (
                script_name,
                f"caseless barred {barred!r} must not join",
            )
