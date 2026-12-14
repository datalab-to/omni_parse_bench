"""Step 5 (Option A2) metamorphic relations (M936-M939): script-agnostic quantities, no dictionaries,
three space-free joins only, bare-number rule, and leading-zero decimal-comma slash parity across all
digit scripts."""

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.test_matrix_scripts import DIGIT_SCRIPTS, _present_number, _present_text, _tr


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x 16 bare-number accept/reject cases (text and number "
    f"claims)",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_bare_number_matches_symbols_unspaced_and_spaced_not_glued_letters(script_name, digits):
    """A bare-number gold (`5` in any digit script) matches `$5` (Unicode Sc), `5%`, `5‰`, `5` beside an
    unspaced-script character (`5円`, `5万`, `5ก`), and a spaced `5 kg`; it does NOT match glued
    number+letters (`5kg`, `5кг`, `5مل`, `5a`, `5th`, `5G`) in either a text or a number claim. [M936]
    Why it matters for a score: Option A2 removes unit dictionaries; glued letters after digits form a word
    and never expose a bare number."""
    d = lambda s: _tr(s, digits)
    five = d("5")
    accepts = [
        f"${five}",
        f"{five}€",
        f"{five}%",
        f"{five}‰",
        f"{five}円",
        f"{five}万",
        f"{five}ก",
        f"{five} kg",
        f"{five} кг",
    ]
    rejects = [
        f"{five}kg",
        f"{five}кг",
        f"{five}مل",
        f"{five}a",
        f"{five}th",
        f"{five}G",
        f"{five}<sup>e</sup>",
        f"x{five}",
    ]
    for page in accepts:
        assert _present_text(five, f"<p>{page}</p>"), (script_name, "text accept", five, page)
        assert _present_number(five, f"<p>{page}</p>"), (script_name, "number accept", five, page)
    for page in rejects:
        assert not _present_text(five, f"<p>{page}</p>"), (script_name, "text reject", five, page)
        assert not _present_number(five, f"<p>{page}</p>"), (script_name, "number reject", five, page)


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x three space-free joins (symbol, unspaced-script, 1-3 "
    f"trailing letters) vs 4+ letters and non-standalone, both directions",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_three_space_free_joins_both_ways_across_scripts(script_name, digits):
    """Option A2 three space-free joins in BOTH directions across every digit script:
    (1) number|symbol (`$5`/`$ 5`, `5€`/`5 €`, `5%`/`5 %`, `5‰`/`5 ‰`, `5°`/`5 °`);
    (2) number|unspaced-script character (`5円`/`5 円`, `5万`/`5 万`, `5한`/`5 한`, `5ก`/`5 ก`,
    `한5`/`한 5`, `ก5`/`ก 5`);
    (3) standalone number|1-3 trailing letters in ANY script (`10kg`/`10 kg`, `10кг`/`10 кг`, `10مل`/`10 مل`,
    `10m`/`10 m`, `10kg/m`/`10 kg/m`, `-10kg`/`-10 kg`, `1,000.50kg`/`1,000.50 kg`).
    4+ trailing letters (`10abcd` vs `10 abcd`), non-standalone numbers (`a10kg` vs `a10 kg`), and changed
    digits or symbols stay distinct in both directions. [M937]
    Why it matters for a score: docs/scoring/reader.md:166 and Option A2 make these three joins symmetric and
    dictionary-free across every script."""
    d = lambda s: _tr(s, digits)
    same_pairs = [
        # Join 1: number | symbol
        ("$" + d("5"), "$ " + d("5")),
        (d("5") + "€", d("5") + " €"),
        (d("5") + "%", d("5") + " %"),
        (d("5") + "‰", d("5") + " ‰"),
        (d("5") + "°", d("5") + " °"),
        # Join 2: number | unspaced-script character
        (d("5") + "円", d("5") + " 円"),
        (d("5") + "万", d("5") + " 万"),
        (d("5") + "한", d("5") + " 한"),
        (d("5") + "ก", d("5") + " ก"),
        ("한" + d("5"), "한 " + d("5")),
        ("ก" + d("5"), "ก " + d("5")),
        # Join 3: standalone number | 1-3 trailing letters in any script (present-number.md:231,247)
        (d("10") + "kg", d("10") + " kg"),
        (d("10") + "кг", d("10") + " кг"),
        (d("10") + "مل", d("10") + " مل"),
        (d("10") + "m", d("10") + " m"),
        (d("10") + "kg/m", d("10") + " kg/m"),
        (d("-10") + "kg", d("-10") + " kg"),
        (d("1,000.50") + "kg", d("1,000.50") + " kg"),
        # NFD vs NFC combining-mark unit clusters (both directions, spaced and glued)
        (d("10") + "m\u00e9", d("10") + " me\u0301"),
        (d("10") + "me\u0301", d("10") + " m\u00e9"),
        (d("10") + "मि", d("10") + " मि"),
        # Expected-flip: decision (a): a 1-3 letter run before a number is part of its quantity and the space
        # is free on either side (present-number.md `num-currency-code`)
        ("CHF" + d("5.00"), "CHF " + d("5.00")),
        ("руб" + d("5.00"), "руб " + d("5.00")),
    ]
    diff_pairs = [
        (d("10") + "abcd", d("10") + " abcd"),
        (d("10") + "абвг", d("10") + " абвг"),
        ("a" + d("10") + "kg", "a" + d("10") + " kg"),
        (d("10") + "kg", d("20") + " kg"),
        (d("5") + "%", d("5") + "‰"),
        (d("5") + "円", d("6") + " 円"),
        ("$" + d("5"), "€" + d("5")),
    ]
    for a, b in same_pairs:
        assert _present_text(a, f"<p>{b}</p>"), (script_name, "fwd", a, b)
        assert _present_text(b, f"<p>{a}</p>"), (script_name, "rev", b, a)
    for a, b in diff_pairs:
        assert not _present_text(a, f"<p>{b}</p>"), (script_name, "diff fwd", a, b)
        assert not _present_text(b, f"<p>{a}</p>"), (script_name, "diff rev", b, a)
    # A changed letter inside an NFD/combining-mark glued unit fails even at budget 1 (mark_glue NFD-safe)
    from omni_parse_bench import chain
    from metamorphic.test_matrix_scripts import _score

    for a, b in [
        (d("10") + "me\u0301", d("10") + "ma\u0301"),
        (d("10") + "m\u00e9", d("10") + "ma\u0301"),
        (d("10") + "मि", d("10") + "कि"),
    ]:
        assert not _score("present", {"content": {"text": a, "max_diffs": 1}}, f"<p>{b}</p>"), (
            script_name,
            "nfd k=1 fwd",
            a,
            b,
        )
        assert not _score("present", {"content": {"text": b, "max_diffs": 1}}, f"<p>{a}</p>"), (
            script_name,
            "nfd k=1 rev",
            b,
            a,
        )
    # Unit glue does not depend on scoring level: a 1-3 letter run adjacent to a number (`5 kg` vs `5 mg`,
    # `1 May` vs `1 Mya`) fails at Text, Cased and Words at every valid k in both directions
    for a, b in ((d("5") + " kg", d("5") + " mg"), (d("1") + " May", d("1") + " Mya")):
        for pt, ks in (("Text", (0, 1, 2, 3)), ("Cased", (0,)), ("Words", (0, 1, 2, 3))):
            for k in ks:
                assert not chain.match(
                    chain.tokens_of_gold(a), chain.tokens_of_output(f"<p>{b}</p>"), pt, k
                ), (
                    script_name,
                    pt,
                    k,
                    a,
                    b,
                )
                assert not chain.match(
                    chain.tokens_of_gold(b), chain.tokens_of_output(f"<p>{a}</p>"), pt, k
                ), (
                    script_name,
                    pt,
                    k,
                    b,
                    a,
                )


@relation(
    HOLDS,
    domain="no ISO4217 currency-code rule, no ordinal table, no 4K/8K hack, no WRAP_CLOSED list, both "
    "directions",
)
def test_no_dictionaries_iso_ordinal_4k_wrap_closed():
    """Option A2 deletes all dictionaries: ISO codes (`CHF`, `USD`) are ordinary letter runs (`CHF 5.00` !=
    `5.00 CHF`, bare `5` not in `5USD`); ordinals (`1st`/`1 st`) and `4K`/`4 K` follow the general 1-3
    letter join in both directions; `foo- and` joins as a flat wrap like `foo- bar` (no WRAP_CLOSED
    list). [M938]
    Why it matters for a score: no English- or European-specific dictionary remains in the reader or chain."""
    assert not _present_text("CHF 5.00", "<p>5.00 CHF</p>")
    assert not _present_text("5.00 CHF", "<p>CHF 5.00</p>")
    assert not _present_text("5", "<p>5USD</p>")
    assert not _present_number("5", "<p>5USD</p>")
    for a, b in [("1st", "1 st"), ("4K", "4 K"), ("8K", "8 K")]:
        assert _present_text(a, f"<p>{b}</p>"), (a, b)
        assert _present_text(b, f"<p>{a}</p>"), (b, a)
    assert _present_text("fooand", "<p>foo- and</p>")
    assert _present_text("foo- and", "<p>fooand</p>")
    test_a_spaced_number_after_a_unit_never_meets_a_raised_exponent()


@relation(
    HOLDS,
    domain=f"{len(DIGIT_SCRIPTS)} digit scripts x leading-zero decimal comma slash (0,250/10 vs 1,250/10)",
)
@pytest.mark.parametrize("script_name,digits", DIGIT_SCRIPTS, ids=[s[0] for s in DIGIT_SCRIPTS])
def test_leading_zero_decimal_comma_slash_across_digit_scripts(script_name, digits):
    """A leading zero before a comma and 3 digits (`0,250/10` in any digit script) is a decimal comma in both
    the reader (`qtyscan._has_decimal`) and the number parser (`numbers.number`: `0,250` -> `0.250`, whereas
    `1,250` -> `1250`), so the slash bounds both numbers (`0,250` and `10` pass, `0,25` fails) and a non-zero
    thousands comma (`1,250/10`) stays one fraction (`1,250` does not pass). [M939]
    Why it matters for a score: decimal-comma parsing and slash bounds (docs/scoring/present-number.md:39-41,
    94) must hold uniformly across every Unicode digit script."""
    from omni_parse_bench.scorers.unit_tests import numbers

    d = lambda s: _tr(s, digits)
    assert numbers.number(d("0,250")) == numbers.Digits(d("0.250"), False, False), script_name
    assert numbers.number(d("1,250")) == numbers.Digits(d("1250"), False, False), script_name
    assert _present_text(d("0,250"), f"<p>{d('0,250/10')}</p>"), script_name
    assert _present_number(d("0,250"), f"<p>{d('0,250/10')}</p>"), script_name
    assert _present_text(d("10"), f"<p>{d('0,250/10')}</p>"), script_name
    assert not _present_text(d("0,25"), f"<p>{d('0,250/10')}</p>"), script_name
    assert not _present_text(d("1,250"), f"<p>{d('1,250/10')}</p>"), script_name


@more_evidence()
def test_a_spaced_number_after_a_unit_never_meets_a_raised_exponent():
    """`m 2` and `m 12` are a word and a number on the line; `m²` and `m¹²` carry a raised exponent.
    They differ both ways at budget 0 (reader.md raised digits, P4: `p 1` vs `p<sup>1</sup>` has min_k=1),
    and a leading currency code joins as freely (`CHF 5.00` == `CHF5.00`, present-number.md
    `num-currency-code`), as trailing
    joins (`5.00 CHF`/`5.00CHF`, `10 kg`/`10kg`) and glued `m2`/`m²` match. [M938]
    Why it matters for a score: a spaced number on the line never matches a raised exponent at budget 0."""
    from metamorphic.test_matrix_scripts import _score

    for a, b in [
        ("m 2", "m²"),
        ("m 12", "m¹²"),
        ("m 123", "m¹²³"),
        ("x m 2 y", "x m² y"),
        ("x m 12 y", "x m¹² y"),
        ("x m 123 y", "x m¹²³ y"),
    ]:
        for gold, page in [(a, b), (b, a)]:
            assert not _score("present", {"content": {"text": gold, "max_diffs": 0}}, f"<p>{page}</p>"), (
                gold,
                page,
            )
    # Expected-flip: decision (a): `CHF 5.00` agrees with `CHF5.00` (present-number.md `num-currency-code`)
    assert _score("present", {"content": {"text": "CHF 5.00", "max_diffs": 0}}, "<p>CHF5.00</p>")
    assert _score("present", {"content": {"text": "CHF5.00", "max_diffs": 0}}, "<p>CHF 5.00</p>")
    for a, b in [("5.00 CHF", "5.00CHF"), ("m2", "m²"), ("10 kg", "10kg")]:
        assert _score("present", {"content": {"text": a, "max_diffs": 0}}, f"<p>{b}</p>"), (a, b)
        assert _score("present", {"content": {"text": b, "max_diffs": 0}}, f"<p>{a}</p>"), (b, a)
