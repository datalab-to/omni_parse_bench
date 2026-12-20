"""Leader runs (D2, D3, D9; chain.md: underscores and leaders)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from metamorphic.common import escaped, passes
from metamorphic.test_fold_and_case import why_a_deletion_cannot_count
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

_HYP_EXAMPLES = 25
_LEADER_GLYPHS = (".", "·", "_", "=", "。", "｡", "-", "―", "−", "‒", "‐", "‑")
_SPACED_LEADER_GLYPHS = {".", "·", "_", "=", "。"}

_LEADER_TEXTS = [
    "Hevesy Istvan . . . . . Julius Knaack",
    "Name . . . 12",
    "Name ... 12",
    "Name . . . . 12",
    "Name .  .   .   . 12",
    "Net income . . . . -4.8",
    "Net income ....-4.8",
    "Net income . . . . - 4.8",
    "Name · · · · 12",
    "Name ···· 12",
    "Name . · . · 12",
    "Name _ _ _ _ 12",
    "Name = = = = 12",
    "Name * * * * 12",
    "Name …… 12",
    "Name … 12",
    "Name . … 12",
    "Name … … … … 12",
    "U.S. . . . 12",
    "Fig. 3. . . 10",
    "Total — — — — 12",
    "Total ―――― 12",
    "Total . . . . −5",
    "Total ...",
    "Total...",
    "... Total",
    "Total . . .",
    "Total …",
    "Total … ",
    "Total ..",
    "Character: quiet, active, kind, funny ...",
    "Other symptoms/problems related to...",
    "DocuSigned by: Mark Worman 70ABE377123E401...",
]


def _matches(gold: str, page: str, point: str) -> bool:
    return bool(chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{page}</p>"), point, 0))


def _holds(text: str, html: str) -> bool:
    return passes(schema.Present(schema.Text(text, 0)), html)


@settings(max_examples=_HYP_EXAMPLES, deadline=None)
@given(
    glyph=st.sampled_from(_LEADER_GLYPHS),
    n=st.integers(1, 8),
    spaced=st.booleans(),
    point=st.sampled_from(("Cased", "Words")),
)
@example(glyph=".", n=4, spaced=True, point="Cased")
@example(glyph=".", n=3, spaced=True, point="Words")
@example(glyph="―", n=4, spaced=False, point="Cased")
@example(glyph="―", n=3, spaced=False, point="Words")
@example(glyph="。", n=4, spaced=True, point="Words")
@example(glyph="。", n=3, spaced=True, point="Cased")
@example(glyph="｡", n=4, spaced=False, point="Words")
def test_leader_length_threshold_is_optional_from_four(glyph: str, n: int, spaced: bool, point: str) -> None:
    """D2/D3/D9: a run of 4+ identical leader glyphs between words is optional on both sides;
    <=3 is content."""
    if not spaced and glyph == "-" and n == 1:
        # a single glued '-' between words is a hyphen, not a leader
        return
    if spaced and glyph not in _SPACED_LEADER_GLYPHS:
        return
    run = " ".join([glyph] * n) if spaced else glyph * n
    page = f"Name {run} 5"
    bare = "Name 5"
    with witness_check(locals()):
        if n >= 4:
            assert _matches(bare, page, point)
            assert _matches(page, bare, point)
        else:
            assert not _matches(bare, page, point)
            assert not _matches(page, bare, point)


@pytest.mark.parametrize("next_block", ["1,000", "12", "$5", "3.5%", "abc"])
@pytest.mark.parametrize("run", ["...", "…"])
def test_a_run_before_a_block_that_starts_with_a_number_is_content(run, next_block):
    assert _holds(f"$5.00 {run}", f"<p>$5.00 {run}</p>")
    assert _holds(f"$5.00 {run}", f"<p>$5.00 {run}</p><p>{next_block}</p>")
    assert _holds(f"$5.00 {run}", f"<p>{next_block}</p><p>$5.00 {run}</p>")


def test_a_run_before_a_number_on_its_own_line_is_still_a_leader():
    assert _holds("Total 12", "<p>Total ........ 12</p>")


@pytest.mark.parametrize("text", _LEADER_TEXTS)
def test_the_leader_restatement_agrees_with_the_scorer_on_each_deletion(text):
    """The restatement of fold's leader rule agrees with the scorer on fixed texts."""
    p = schema.Present(schema.Text(text, 0))
    assert passes(p, f"<p>{escaped(text)}</p>")
    for i, c in enumerate(text):
        why = why_a_deletion_cannot_count(text, i)
        if why not in (None, "part of a leader run"):
            continue
        gone = text[:i] + text[i + 1 :]
        ok = passes(p, f"<p>{escaped(gone)}</p>")
        with witness_check(locals()):
            assert ok == (why == "part of a leader run"), (text, i, c, why, ok)


@pytest.mark.parametrize(
    "html, number",
    [
        ("<p>Net change ........ -4.8%</p>", "-4.8%"),
        ("<p>Net change -------- -4.8%</p>", "-4.8%"),
        ("<p>Balance ____ -120</p>", "-120"),
    ],
)
def test_a_negative_number_after_leaders_keeps_its_sign(html, number):
    assert text_claims.found(schema.Number(number), views.html(html))[0]


def test_leaders_fold_away_however_they_are_spaced():
    assert chain.fold_text("Total 12 .  .  .  . 3") == "total 12 .... 3"
    assert chain.fold_text("Total 12 . . . 3") == "total 12 . . . 3"
    for point in ("Cased", "Words"):
        assert _matches("Total 12 3", "Total 12 .  .  .  . 3", point)
        assert _matches("Total 12 .  .  .  . 3", "Total 12 3", point)
        assert not _matches("Total 12 3", "Total 12 . . . 3", point)
        assert not _matches("Total 12 . . . 3", "Total 12 3", point)


def test_a_full_stop_before_a_blank_stays():
    assert chain.fold_text("Sign here. ________") == "sign here. ____"


@pytest.mark.parametrize("mark", ["_", ".", "-", "=", "*"])
def test_a_block_break_stops_a_leader_run(mark):
    page = f"<p>a {mark}</p><p>{mark * 2}</p>"
    assert chain.fold_text(views.text(page)) == f"a {mark} {mark * 2}"
    assert text_claims.found(schema.Text(f"a {mark}", 0), views.html(page))[0]
    want = "a ___ b" if mark == "_" else f"a {mark} {mark} {mark} b"
    for inside in (
        f"<p>a {mark} {mark} {mark} b</p>",
        f"<p>a {mark}<br>{mark * 2} b</p>",
        f"<p>a {mark}\n{mark * 2} b</p>",
    ):
        got = chain.fold_text(views.text(inside))
        with witness_check(locals()):
            if mark == "_":
                assert got == want, inside
            else:
                assert got.startswith("a ") and got.endswith(" b") and mark in got, inside


@pytest.mark.parametrize(
    "text, folded, bare",
    [
        ("Introduction. . . . . 5", "introduction. .... 5", "Introduction. 5"),
        ("Chapter 1. . . 7", "chapter 1. . . 7", None),
    ],
)
def test_spaced_dot_leaders_fold_after_a_word(text, folded, bare):
    assert chain.fold_text(text) == folded
    for point in ("Cased", "Words"):
        if bare is not None:
            assert _matches(text, bare, point) and _matches(bare, text, point)
        else:
            assert _matches(text, text, point) and not _matches(text, "Chapter 1 7", point)


@pytest.mark.parametrize(
    "text, folded",
    [
        ("Butterfield hospital...............-.-", "butterfield hospital...............-.-"),
        ("Total ---------5", "total ----5"),
        ("Page ......-5", "page ......-5"),
        ("Total ---- 5", "total ---- 5"),
        ("Net ........ -4.8%", "net .... -4.8%"),
        ("Balance ____ -120", "balance ____ -120"),
        ("- - - - item", "---- item"),
    ],
)
def test_mixed_dot_and_dash_leaders_fold_and_four_spaced_signs_are_one_leader(text, folded):
    assert chain.fold_text(views.text(text)) == folded


@pytest.mark.parametrize(
    "text, folded",
    [
        ("Name ―――― 5", "name ---- 5"),
        ("Name −−−− 5", "name ---- 5"),
        ("Name ‒‒‒‒ 5", "name ---- 5"),
        ("Name ‐‐‐‐ 5", "name ---- 5"),
        ("Name ‑‑‑‑ 5", "name ---- 5"),
        ("Total ―――――5", "total ----5"),
        ("Net ―――― −4.8%", "net ---- -4.8%"),
        ("Name ――― 5", "name --- 5"),
        ("Name ―― 5", "name -- 5"),
        ("5–7 and a — b", "5-7 and a - b"),
        ("a −5", "a -5"),
    ],
)
def test_leaders_are_any_dash_of_the_dash_family_but_a_pair_or_a_sign_stays(text, folded):
    assert chain.fold_text(text) == folded
    assert chain.fold_text(folded) == folded


@pytest.mark.parametrize(
    "text, folded, bare",
    [
        ("Name 。。。。 5", "name 。。。。 5", "Name 5"),
        ("Name ｡｡｡｡ 5", "name 。。。。 5", "Name 5"),
        ("目次。。。。5", "目次。。。。5", "目次5"),
        ("Name 。｡。。 5", "name 。。。。 5", "Name 5"),
        ("Name 。.。。 5", "name 。.。。 5", None),
        ("Name 。 。 。 。 5", "name 。。。。 5", "Name 5"),
        ("Name 。。。 5", "name 。。。 5", None),
        ("Name 。。 5", "name 。。 5", None),
        ("好。", "好。", None),
        ("3。5", "3。5", None),
    ],
)
def test_a_run_of_ideographic_full_stops_is_a_leader_but_a_pair_stays(text, folded, bare):
    assert chain.fold_text(text) == folded
    for point in ("Cased", "Words"):
        assert _matches(text, text, point)
        if bare is not None:
            assert _matches(text, bare, point), (text, point)
            if " " in text:
                assert _matches(bare, text, point), (text, point)
        elif "。" in text and " " in text:
            assert not _matches(text, "Name 5", point) and not _matches("Name 5", text, point), (text, point)
    if text == "3。5":
        assert not _matches(text, "3.5", "Words")
