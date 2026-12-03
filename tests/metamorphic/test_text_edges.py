# ruff: noqa: E501
"""Text-reading edges found by an adversarial hunt (M320 to M327): each is one optional reading that every
claim family (`present`, `repeat`, `order`, `absent`, `table_cell`, and a number claim for a bare number) reads alike."""
from __future__ import annotations

from metamorphic.common import HOLDS, relation
from metamorphic.test_fold_steps_and_table_rules import claim_verdicts


def _page(p: str) -> str:
    return p if p.startswith("<") else f"<p>{p}</p>"


def _agree(pairs: list[tuple[str, str]], expected: bool) -> list:
    """The (gold, page, verdicts) of the pairs on which the claims disagree or do not give `expected`."""
    bad = []
    for gold, page in pairs:
        v = claim_verdicts(gold, _page(page))
        if set(v.values()) != {expected}:
            bad.append((gold, page, v))
    return bad


_PADDED_TEXT = [("Total", "$ Total $"), ("Total", "$ Total$"), ("Total", "$Total $"), ("kg", "$ kg $"),
                ("a b", "$ a b $"), ("mg/L", "$ mg/L $"), ("Total due", "$ Total due $"),
                ("1 000", "\\(1 000\\)"), ("n = 15", "$ n = 15 $"),
                ("Total", "<table><tr><td>$ Total $</td></tr></table>")]
_PADDED_TEXT_WRONG = [("Totals", "$ Total $"), ("Total", "$ Totals $"), ("1 001", "\\(1 000\\)"),
                      ("a c", "$ a b $")]


@relation(HOLDS, domain=f"{len(_PADDED_TEXT)} golds against their padded inline LaTeX, and "
                        f"{len(_PADDED_TEXT_WRONG)} with a wrong word or digit")
def test_a_table_cell_reads_padded_inline_latex_as_the_text_it_renders():
    """Plain text written as inline LaTeX, padded inside its dollars (`$ Total $`, `$ kg $`, `$ a b $`) or
    written `\\(..\\)`, is read as the text by `table_cell` as by `present`, `order` and `repeat`; a wrong
    word or digit in it fails every claim alike. [M320]
    Why it matters for a score: a cell read one way by the cell claim and another by the text claims."""
    assert not _agree(_PADDED_TEXT, True)
    assert not _agree(_PADDED_TEXT_WRONG, False)


_VALUES = [".77", "5 kg", "10 mg", "1 000", "5%", "31.5%", "−0.5", "-0.5", "12", "0.77"]
_PADS = ["$ {} $", "$ {}$", "${} $", "${}$"]
_PADDED_VALUE = [(v, p.format(v)) for v in _VALUES for p in _PADS]
_PADDED_VALUE_WRONG = [("0.78", "$ .77 $"), ("5 g", "$ 5 kg $"), ("6%", "$ 5% $"), ("0.5", "$ −0.5 $")]
_TWO_PRICES = [("5 - 3", "$ 5 - 3 $")]


@relation(HOLDS, domain=f"{len(_VALUES)} numbers and values x {len(_PADS)} paddings, "
                        f"{len(_PADDED_VALUE_WRONG)} wrong values and two prices")
def test_a_padded_number_or_value_in_dollars_is_math_as_rendered():
    """A padded span `$ x $` (also `$ x$` and `$x $`) whose body is one number or one value (`.77`, `5 kg`,
    `1 000`, `5%`, `−0.5`) is read as math, as the unpadded `$x$` is, by every claim; a different value
    fails, and two prices (`$ 5 - 3 $`) stay text. [M321]
    Why it matters for a score: a page that pads its math scored differently from one that does not."""
    assert not _agree(_PADDED_VALUE, True)
    assert not _agree(_PADDED_VALUE_WRONG, False)
    assert not _agree(_TWO_PRICES, False)


_QUOTES = [("“", "”"), ("‘", "’"), ("«", "»"), ("„", "“"), ("(", ")"), ('"', '"'), ("'", "'")]
_QUOTED = [(f"{a}{w}{b}", f"{a}{w}<sup>{m}</sup>{b}") for a, b in _QUOTES for w in ("Appearance", "a")
           for m in ("a", "ab")]
_QUOTED_WRONG = [("“Appearance”", "“Appearance<sup>abcd</sup>”"), ("“Appearance”", "“Appearance<sup>wrong text</sup>”")]


@relation(HOLDS, domain=f"{len(_QUOTES)} closing marks x 2 words x 2 raised letter runs, and "
                        f"{len(_QUOTED_WRONG)} runs longer than a mark")
def test_a_raised_letter_run_before_a_closing_quote_is_a_free_mark():
    """A raised run of letters (up to three characters) glued to a word before a closing curly or angle quote
    (`“Appearance<sup>a</sup>”`) is a free footnote mark, as it is before `)` and a straight `"`, in every
    claim; a longer raised run stays text. [M322]
    Why it matters for a score: the closing quote folded the raised letters into the word."""
    assert not _agree(_QUOTED, True)
    assert not _agree(_QUOTED_WRONG, False)


_INTERLINED = [("−1.61", "<p><del>x</del><sup>ab</sup> −1.61</p>"), ("-1.61", "<p><del>x</del><sup>ab</sup> -1.61</p>"),
               ("–5", "<p><del>x</del><sup>ab</sup> –5</p>"), ("+5", "<p><del>x</del><sup>ab</sup> +5</p>"),
               ("[25]", "<p><del>x</del><sup>ab</sup> [25]</p>"), ("[25]", "<p>foo<sup>ab</sup> [25]</p>"),
               ("”a", "”<sup>a</sup>a"), ("“a", "“<sup>a</sup>a"), ("”a", "”<sup>ab</sup>a")]
_INTERLINED_WRONG = [("−1.62", "<p><del>x</del><sup>ab</sup> −1.61</p>"), ("[26]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
                     ("”b", "”<sup>a</sup>a")]


@relation(HOLDS, domain=f"{len(_INTERLINED)} interlined or quoted pages and "
                        f"{len(_INTERLINED_WRONG)} wrong golds")
def test_an_interlined_raised_word_is_a_free_mark_before_a_signed_number_in_every_claim():
    """A raised word that is also a unit (`<sup>ab</sup>`) after a struck run is a mark, not the unit of the signed
    number after it, so `−1.61`, `-1.61`, `–5` and `[25]` are found, ordered and counted as `+5` is; a
    cell counts as `present` does; a raised letter run glued after a quote
    (`”<sup>a</sup>a`) is a free mark in a cell as in `present`; a different number or letter still fails. [M323]
    Why it matters for a score: the blank before the sign was charged as the blank before a minus."""
    assert not _agree(_INTERLINED, True)
    assert not _agree(_INTERLINED_WRONG, False)
_LEADERS = [("x... a b", "x... a ... b"), ("x.... a b", "x.... a ... b"), ("etc.... a b", "etc.... a ... b"),
            ("[double meaning] ok... etc....", "[double ... meaning] ok... etc...."),
            ("a b c", "a ... b ... c"), ("a... b c d", "a... b ... c ... d"), ("a b... c", "a ... b... c"),
            ("x… a b", "x… a … b")]
_LEADERS_WRONG = [("x... a b", "x... a ... c"), ("x... a b", "x.. a ... b"),
                  ("x... a b", "x... a ..b")]


@relation(HOLDS, domain=f"{len(_LEADERS)} golds with and without a dot run of their own against pages with "
                        f"interior leaders, and {len(_LEADERS_WRONG)} with a wrong word or a shorter run")
def test_a_gold_with_its_own_dot_run_meets_the_page_leaders():
    """A gold that writes a run of three or more dots itself (`x... a b`) meets the page's run as written, and
    the page's interior leader is still the gold's blank (`x... a ... b`), in every claim; a wrong word or a
    run of two dots fails. [M324]
    Why it matters for a score: the page's leaders were all read as blanks, so the gold's own dots had no run
    to meet."""
    assert not _agree(_LEADERS, True)
    assert not _agree(_LEADERS_WRONG, False)


_WRAPPED = [("Meet", "Me-\net"), ("Meet", "me-\net"), ("Moet", "Mo-\net"), ("Develop", "Deve-\nlop"),
            ("develop", "de-\nvelop"), ("Developers", "Develop-\ners"), ("Meeting", "Meet-\ning"),
            ("Mee", "Me-\ne"), ("Meet", "Me-\n et")]
_WRAPPED_WRONG = [("Meat", "Me-\net"), ("Meet", "Me-\nat"), ("Me et", "Me-\net")]


@relation(HOLDS, domain=f"{len(_WRAPPED)} words wrapped at a hyphen before a line end, capitalised or not, and "
                        f"{len(_WRAPPED_WRONG)} with another letter or a blank")
def test_a_table_cell_reads_a_line_end_wrap_as_the_page_reads_it():
    """A hyphen that ends a source line of a cell (`<td>Me-\\net</td>`) joins its word as it does in the text
    (`<p>Me-\\net</p>`): `Meet` is found by `present`, `order`, `repeat` and `table_cell` alike, with a
    capitalised first part and a short second part (`et`); another letter or more text fails. [M325]
    Why it matters for a score: the cell read the raw newline as a blank, and a flat `Me- et` is no wrap."""
    assert not _agree([(g, f"<p>{p}</p>") for g, p in _WRAPPED], True)
    assert not _agree([(g, f"<p>{p}</p>") for g, p in _WRAPPED_WRONG], False)


_NAMES = ["FL", "AB", "ABC", "TNFSF", "FeS", "ID"]
_CLOSED = [(f"{n}160", p.format(n=n, d="160")) for n in _NAMES for p in ("${n}${d}", "\\({n}\\){d}")]
_CLOSED += [(f"{n}10", f"$ {n} $10") for n in ("TNFSF", "FL", "AB")] + [("FL 160", "$FL$ 160")]
_CLOSED_WRONG = [("FL161", "$FL$160"), ("FM160", "$FL$160"), ("TNFSF11", "$ TNFSF $10")]
_PRICES = [("US$5", "US$5"), ("5 $5", "5 $5"), ("$5 $6", "$5 $6")]


@relation(HOLDS, domain=f"{len(_CLOSED)} names closed on digits in `$..$` and `\\(..\\)`, padded or not, "
                        f"{len(_CLOSED_WRONG)} with a wrong name or digit and {len(_PRICES)} price runs")
def test_the_closing_dollar_of_a_math_span_is_never_a_price_sign():
    """A `$` that closes a math span is no currency sign before digits: `$FL$160`, `$AB$160` and `$ TNFSF $10`
    are `FL160`, `AB160` and `TNFSF10` in every claim, as `$TNFSF$10` and `\\(FL\\)160` are; a different name
    or digit fails, and prices (`US$5`, `$5 $6`) stay prices. [M326]
    Why it matters for a score: the closing dollar was read as the price sign of the digits after it."""
    assert not _agree(_CLOSED, True)
    assert not _agree(_CLOSED_WRONG, False)
    assert not _agree(_PRICES, True)


_GLUED = [(f"{w} {d}", f"{w}{form}") for w in ("ab", "Name", "Fe", "x", "kg", "m") for d in "12"
          for form in (f"<sup>{d}</sup>", f"$^{{{d}}}$", "¹²"[int(d) - 1] if d in "12" else d)]
_GLUED_WRONG = [("ab 2", "ab$^{3}$"), ("ab 2", "ab³"), ("ab 1", "ab<sup>2</sup>"), ("ab 1", "ab¹²"),
                ("ab 12", "ab¹²"), ("Name 1", "Name<sup>12</sup>")]


@relation(HOLDS, domain=f"{len(_GLUED)} golds with a blank and a digit against the digit raised and glued to "
                        f"its word, and {len(_GLUED_WRONG)} with another digit or a longer run")
def test_a_raised_digit_glued_to_a_word_is_the_gold_digit_after_its_blank():
    """A raised digit (`<sup>2</sup>`, `$^{2}$`, `²`) glued to a standalone word is the digit a gold writes
    after a blank (`ab 2` meets `ab$^{2}$` and `ab²`, as it meets `ab <sup>2</sup>`), the gold's blank free
    beside it, in every claim; a different digit and a longer raised run fail. [M327]
    Why it matters for a score: the page set the digit raised against its word, the gold set it apart."""
    assert not _agree(_GLUED, True)
    assert not _agree(_GLUED_WRONG, False)
