# ruff: noqa: E501
"""Relations of the five reading rules of the formal core's fourth step, each in both directions: what the rule
accepts (and accepts only with the rule on), and what it must still reject or still anchor. M221 `glue_edges`,
M222 `qty_spaced_suffix`, M223 `unit_exponent_dash`, M224 `cjk_latin_space`, M225 `qty_suffix_across_sup`.
The cases are fixed strings; M224 also runs over the loaded text strings."""
from __future__ import annotations

import re

from metamorphic.common import HOLDS, relation
from metamorphic.test_chain import STRINGS, found, ordered, page
from omni_parse_bench import chain, switches

CJK = re.compile("[一-鿿가-힣]")


def holds(gold: str, html: str, **off: bool) -> bool:
    """The gold is found in the html fragment (written as one paragraph) with every rule on and the named ones off."""
    with switches.set_all(True), switches.using(**off):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), chain.WORDS, 0)


def only_with(rule: str, accepts: list[tuple[str, str]]) -> None:
    for gold, html in accepts:
        assert holds(gold, html), (rule, gold, html)
        assert not holds(gold, html, **{rule: False}), (rule, gold, html, "does not need the rule")


def rejects(cases: list[tuple[str, str]]) -> None:
    for gold, html in cases:
        assert not holds(gold, html), (gold, html)


@relation(HOLDS, domain="6 claims found inside a glued word, with the rule on and off; 7 claims that must not be")
def test_glue_edges_let_a_claim_end_at_a_seam_of_a_glued_word_and_no_other_edge(
):
    """A word written as two glued words (a lower-case letter then a capital, or a letter then a digit) can be matched by
    either part alone only with `glue_edges` on; a cut inside an ordinary word, a quantity cut from its word, and the
    gold's own space are not made free by it. [M221]
    Why it matters for a score: `McDonald` credits a claim for `Mc` or `Donald`, but `Don` or `15` are still not found."""
    only_with("glue_edges", [("Mc", "McDonald"), ("Donald", "McDonald"), ("iPhone", "iPhone15"), ("Pro", "iPhone15Pro"),
                             ("Total", "Total5"), ("Data", "dataData")])
    rejects([("Don", "McDonald"), ("15", "iPhone15"), ("ab", "abcd"), ("cd", "abcd"), ("5", "Total5"),
             ("iPhone 15", "iPhone15"), ("McDonald", "Mc Donald")])


@relation(HOLDS, domain="3 spaced and unspaced CJK magnitudes, with the rule on and off; 6 Latin suffixes that must not be bound")
def test_a_space_before_a_cjk_magnitude_is_free_and_a_space_before_a_latin_suffix_is_not():
    """`2100万` and `2100 万` are one claim in either direction only with `qty_spaced_suffix` on; `2100 m` and `2100m`,
    `5 kg` and `5kg`, `220 ab` and `220ab` stay different quantities. [M222]
    Why it matters for a score: a magnitude written in CJK is spaced as the writer pleases, but a number followed by a
    unit or a letter is the number with its own unit, and a different spacing there is not a free edit."""
    only_with("qty_spaced_suffix", [("2100万", "2100 万"), ("2100 万", "2100万"), ("5 万円", "5万円")])
    rejects([("2100 m", "2100m"), ("2100m", "2100 m"), ("5 kg", "5kg"), ("5 GB", "5GB"), ("220 ab", "220ab"),
             ("Revenue 3 M", "Revenue 3M")])


@relation(HOLDS, domain="3 exponents of a unit written with braces or a superscript; 8 spellings of an exponent that must stay different")
def test_the_dash_of_a_unit_exponent_is_a_symbol_and_every_other_exponent_spelling_stays_different():
    """The `1` of `kg^{-1}` is found, but not the `-1`, only with `unit_exponent_dash` on; `kg^{-1}` is not `kg-1`,
    `kg -1` is not `kg-1`, `kg-1` is not `kg-2` or `kg 1`, and a bare `-1` is not read inside a unit. [M223]
    Why it matters for a score: the rule frees the dash of an exponent from the quantity next to it and nothing else:
    two exponents, or an exponent and a sign, are never taken as equal."""
    assert holds("1", "kg^{-1}") and not holds("1", "kg^{-1}", unit_exponent_dash=False)
    assert holds("1", "kg{-1}") and not holds("1", "kg{-1}", unit_exponent_dash=False)
    assert holds("kg-1", "kg<sup>-1</sup>") and holds("kg-1", "kg<sup>−1</sup>")
    rejects([("kg-1", "kg^{-1}"), ("kg^{-1}", "kg-1"), ("kg-1", "kg{-1}"), ("kg{-1}", "kg^{-1}"), ("kg -1", "kg-1"),
             ("kg-1", "kg -1"), ("kg-1", "kg-2"), ("kg-1", "kg 1"), ("kg-1", "kg<sup>1</sup>"), ("-1", "kg^{-1}"),
             ("kg^{-1}", "kg<sup>-1</sup>")])


@relation(HOLDS, domain="5 spaced and unspaced seams of a CJK word and a Latin word or a quantity; 5 Latin and anchor cases that must not be; "
                        "the loaded strings with such a seam, spaced and unspaced in the page")
def test_a_space_between_a_cjk_word_and_a_latin_word_is_free_and_a_latin_space_is_not():
    """`东京Tokyo` and `东京 Tokyo` (and `东京2020`, `Tokyo东京`, `한국Seoul`) are one claim in either direction,
    only with `cjk_latin_space` on; Latin words stay apart (`abcd` is not `ab cd`, `Tokyo 2020` is not `Tokyo2020`), and
    a quantity with its unit in brackets is still an anchor (`2 m (6.5 ft)`, in order and as a whole). [M224]
    Why it matters for a score: a model that spaces CJK and Latin differently from the gold is not marked wrong, but
    Latin words are not glued or split by it, and the rule does not make an order test or a quantity loose."""
    only_with("cjk_latin_space", [("东京Tokyo", "东京 Tokyo"), ("东京2020", "东京 2020"), ("Tokyo东京", "Tokyo 东京"),
                                   ("한국Seoul", "한국 Seoul")])
    assert holds("东京 Tokyo", "东京Tokyo")
    rejects([("abcd", "ab cd"), ("Tokyo 2020", "Tokyo2020"), ("2 m (6.5 ft)", "2 m"), ("2 m (6.5 ft)", "6.5 ft (2 m)"),
             ("2 m (6.5 ft)", "(6.5 ft) 2 m")])
    assert holds("2 m (6.5 ft)", "2 m (6.5 ft)")
    both = page("2 m (6.5 ft)") + page("Next")
    assert ordered("2 m (6.5 ft)", "Next", both) and not ordered("Next", "2 m (6.5 ft)", both)
    # the loaded strings: a seam written with the other spacing, and a space put inside a Latin word
    seams = [s for s in STRINGS if re.search("[一-鿿]\\s?[A-Za-z]{2,}|[A-Za-z]{2,}\\s?[一-鿿]", s)][:150]
    for s in seams:
        m = re.search("([一-鿿])([A-Za-z]{2,})", s)
        if m:
            assert found(s, page(s[: m.end(1)] + " " + s[m.end(1):])), s
    for s in [s for s in STRINGS if not CJK.search(s) and re.search("[a-z]{5}", s)][:150]:
        m = re.search("[a-z]{5}", s)
        i = m.start() + 2
        cut = s[:i] + " " + s[i:]
        assert not found(s, page(cut)), (s, cut)


@relation(HOLDS, domain="3 suffixes written after a superscript, with the rule on and off; 4 claims that must stay different")
def test_a_suffix_after_a_superscript_binds_to_its_quantity_and_a_different_exponent_does_not():
    """`kon (M-1s-1)` is found in `M<sup>−1</sup>s<sup>−1</sup>` only with `qty_suffix_across_sup` on; a different exponent
    (`s-2`), a spaced suffix, a word that only starts like a suffix, and the exponent without its sign are not. [M225]
    Why it matters for a score: a unit written as a superscript is the unit, but the number inside it is still compared."""
    page_html = "kon (M<sup>−1</sup>s<sup>−1</sup>)"
    only_with("qty_suffix_across_sup", [("kon (M-1s-1)", page_html), ("kon (M−1s−1)", page_html)])
    rejects([("kon (M-1s-2)", page_html), ("kon (M-1s-1)", "kon (M<sup>-1</sup> s<sup>-1</sup>)"),
             ("a1second", "a<sup>1</sup>second"), ("kon (M-1s)", page_html)])
