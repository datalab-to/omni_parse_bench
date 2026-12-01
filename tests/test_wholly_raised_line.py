"""1117 c3.4-Y: a raised or lowered digit counts as raised (an exponent, a subscript, a footnote Mark) only
next to baseline text on the same line; a line or block wholly inside `<sup>` or `<sub>` reads as baseline
text. quantity_spec."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point="Words", k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(out), point, k)


@pytest.mark.parametrize("tag", ["sup", "sub"])
@pytest.mark.parametrize("point", ["Cased", "Words", "Text"])
def test_a_wholly_raised_page_reads_as_ordinary_text(tag, point):
    page = f"<{tag}><p>1. Introduction</p><p>2. Methods</p></{tag}>"
    for gold in ("1. Introduction", "2. Methods", "1. Introduction\n2. Methods"):
        assert at(gold, page, point), (gold, page)


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_wholly_raised_block_or_line_reads_as_ordinary_text(tag):
    assert at("2. Methods", f"<p>1. Introduction</p><p><{tag}>2. Methods</{tag}></p>")
    assert at("2 Methods", f"<p><{tag}>1 Intro<br>2 Methods</{tag}></p>", "Text")


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_wholly_raised_number_is_that_number(tag):
    assert at("1,240", f"<p><{tag}>1,240</{tag}></p>", "Text")
    assert at("1,240", f"<{tag}>1,240</{tag}>", "Text")
    assert at("2", f"<p><{tag}>2</{tag}></p>", "Text")


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_wholly_raised_sentence_reads_as_that_sentence_quantities_included(tag):
    gold = "Quarterly revenue rose 12% on the year."
    for point in ("Words", "Text"):
        assert at(gold, f"<{tag}><p>{gold}</p></{tag}>", point, 1)
        assert at(gold, f"<p><{tag}>{gold}</{tag}></p>", point)
        assert at("rose 3.5 kg", f"<p><{tag}>rose 3.5 kg</{tag}></p>", point)
    assert not at(gold, f"<p><{tag}>Quarterly revenue rose 13% on the year.</{tag}></p>", "Text")


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_wholly_raised_line_with_a_math_span_reads_as_that_line(tag):
    gold = "the Mann-Whitney $U$ test"
    assert at(gold, f"<{tag}><p>{gold}</p></{tag}>", "Text")
    assert not at("the Mann-Whitney $V$ test", f"<{tag}><p>{gold}</p></{tag}>", "Text")
    # beside baseline text on its line the span stays an exponent of what it follows
    assert not at(gold, f"<p>the Mann-Whitney<{tag}> $U$ test</{tag}></p>", "Text")


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_wholly_raised_line_is_not_another_text(tag):
    assert not at("2. Method", f"<{tag}><p>1. Introduction</p><p>2. Methods</p></{tag}>", "Text")
    assert not at("1,241", f"<p><{tag}>1,240</{tag}></p>", "Text")


@pytest.mark.parametrize("tag", ["sup", "sub"])
def test_a_raised_digit_next_to_baseline_text_still_reads_as_raised(tag):
    assert not at("x2", f"<p>x<{tag}>2</{tag}></p>", "Text")
    assert at("x2", f"<p>x<{tag}>2</{tag}></p>", "Words")
    assert not at("51", f"<p>5<{tag}>1</{tag}></p>", "Text")
    assert not at("Total 1,2401", f"<p>Total 1,240<{tag}>1</{tag}></p>", "Text")


def test_a_footnote_mark_after_a_number_is_still_not_one_of_its_digits():
    # c3.4-I revised (sup_exponent, Hunter M126): a raised digit after a number reads set apart from it, so a
    # gold 'n' passes 'n<sup>1</sup>' while the digits never merge into '51'
    assert at("5", "<p>5<sup>1</sup></p>", "Text")
    assert not at("51", "<p>5<sup>1</sup></p>", "Text")


def test_a_raised_digit_on_its_own_line_beside_a_baseline_line_is_judged_by_its_own_line():
    # the lone raised digit's line has no baseline text: it reads as a digit, and a baseline line beside it
    # does not make it an exponent
    assert at("Total\n1", "<p>Total<br><sup>1</sup></p>", "Text")


def test_a_superscript_glyph_beside_a_raised_digit_is_baseline_text():
    # grid1 L4: a gold `⁵` is not `⁵<sup>1</sup>`; the glyph is no markup-raised text, so the line is not
    # wholly raised
    assert not any(at("⁵", "<p>⁵<sup>1</sup></p>", pt, k) for pt in ("Text", "Words") for k in range(4))
