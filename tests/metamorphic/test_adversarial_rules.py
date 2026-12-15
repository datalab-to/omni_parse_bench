"""Relations of the scorer's guarantees about digits, marks, dashes and units, one per finding (M226
and on): what the scorer must keep (a digit of a
word is exact, a bracket number both sides carry is compared, ...) and what it must still allow. The
cases are fixed
strings; some also run over the loaded text strings."""

from omni_parse_bench.scorers.unit_tests import layout_format

import re
import unicodedata

from metamorphic.common import HOLDS, passes, relation, unit_case_is_exact
from metamorphic.test_chain import STRINGS, ordered, page
from omni_parse_bench import chain


from omni_parse_bench.scorers.unit_tests import verbatim
from omni_parse_bench.scorers.unit_tests import text_claims


def found(gold: str, html: str, k: int = 0, point: str = chain.WORDS) -> bool:
    """The gold is found in the html fragment (one paragraph)."""
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{html}</p>"), point, k)


def page_html(x: str) -> str:
    return page(x)[3:-4]


DIGIT_WORDS = [x for x in STRINGS if re.search(r"[^\W\d]\d|\d[^\W\d]", x) and len(x) < 120]


@relation(
    HOLDS,
    domain="digit-bearing words (`FY2023`, `COVID19`, `100mcg`, `CO₂`, `m²`, an IFSC code) with one digit "
    "changed, at a budget "
    "of 0 to 3, with the rule on and off; the loaded strings with such a word, one digit changed",
)
def test_a_digit_of_a_word_is_exact_at_any_budget_and_its_letters_keep_their_case_rule():
    """One digit changed anywhere in a claim's words (`FY2023` against `FY2024`, `CO₂` against
    `CO₃`, `INDB0000161`
    against `INDB0000162`) fails at every budget, only with `digit_exact` on; a letter changed in
    the same word costs
    an edit as ever, and its case does not matter at Words. [M226]
    Why it matters for a score: a code, a year in a label or a formula keeps the guarantee a
    quantity has: an edit
    budget never turns one number into another."""
    for gold, html in [
        ("FY2023 revenue rose", "FY2024 revenue rose"),
        ("the COVID19 pandemic", "the COVID18 pandemic"),
        ("dose 100mcg daily", "dose 200mcg daily"),
        ("emits CO₂ gas", "emits CO₃ gas"),
        ("Code INDB0000161", "Code INDB0000162"),  # `m²` against `m³`: an exponent, exact
        ("A4 sheet", "A5 sheet"),
        ("CO2 gas", "CO gas"),
        ("CO gas", "CO2 gas"),
    ]:
        if "CO2 gas" in (gold, html):
            assert not found(gold, html, 1), (gold, html)
            continue
        for k in (0, 1):  # a budget of 2 may delete the two letters of `CO` and match ` gas` alone
            assert not found(gold, html, k), (gold, html, k)
    assert found("FY2023 revenue", "fy2023 REVENUE") and found("FY2023 revenu", "FY2023 revenue", 1)
    assert found("FY2023 revenue", "FY2023 revnue", 1) and not found("FY2023 revenue", "FY2023 revnue", 0)
    for x in DIGIT_WORDS[:120]:
        m = re.search(r"\d", x)
        other = x[: m.start()] + ("7" if m[0] != "7" else "3") + x[m.end() :]
        if found(x, page_html(x), 0):
            for k in (0, 1, 2):
                assert not found(other, page_html(x), k), (x, other, k)
            words = [
                t.text for t in chain.tokens_of_gold(x) if t.cls == chain.WORD and re.search(r"\d", t.text)
            ]
            for w in words[:1]:
                # (letters straight after a digit may be a unit symbol, `1N` and `7S`: a unit is an
                # exact member of
                # the table, case included, so `S` is not `s`: docs/scoring/chain.md; only the other
                # runs swap)
                unit_like = {i for r in re.finditer(r"(?<=\d)[^\W\d_]+", w) for i in range(*r.span())}
                flipped = "".join(c if i in unit_like else c.swapcase() for i, c in enumerate(w))
                swapped = x.replace(w, flipped, 1)
                same = [t.cls for t in chain.tokens_of_gold(swapped)] == [
                    t.cls for t in chain.tokens_of_gold(x)
                ]
                # letters after a digit whose case two units spell differently (`s`/`S`, `b`/`B`) keep it: the
                # fold binds only a unique unit (chain.md, "Units are exact, letter by letter")
                if same and not unit_case_is_exact(w):
                    assert found(swapped, page_html(x), 0), (x, w)


BRACKETED = [x for x in STRINGS if re.search(r"(?<!\d)\[\d{1,3}\](?!\d)", x) and len(x) < 160]


@relation(
    HOLDS,
    domain="claims with a bracket mark (`[12]`, `x[1]`) against the page with its number changed, deleted, "
    "or "
    "added; the loaded strings with a bracket mark, their number changed and the mark deleted in the page",
)
def test_a_bracket_mark_both_sides_carry_is_compared_and_a_mark_only_the_page_lacks_is_free():
    """A page whose bracket mark has another number than the claim's (`[13]` for `[12]`, `x[2]` for
    `x[1]`) fails at
    budget 0, at Cased and at Words, only with `marks_compared` on; the page without the mark fails
    too (B19: the claim's mark is its text), and a page with a mark where the claim
    has none passes. [M227]
    Why it matters for a score: a reference list or an array index keeps its number: a wrong citation is not a
    transcription of the right one, while a page that drops its footnote marks is still faithful."""
    for gold, html in [
        ("[12] Smith, J. Deep learning.", "[13] Smith, J. Deep learning."),
        ("x[1] = 5", "x[2] = 5"),
        ("Smith [12] J. Deep", "Smith [13] J. Deep"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert not found(gold, html, 0, point), (gold, html, point)
    # B19: a bracket mark the claim writes is text, a page without it does not hold the claim
    for gold, html in [
        ("[12] Smith, J. Deep learning.", "Smith, J. Deep learning."),
        ("Smith [12] J.", "Smith J."),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert not found(gold, html, 0, point), (gold, html, point)
    for gold, html in [
        ("[12] Smith", "[12] Smith"),
        ("Smith, J. Deep", "[3] Smith, J. Deep"),
        ("x[1] = 5", "x[1] = 5"),
        ("[12] Smith", "[12][3] Smith"),
    ]:  # a page mark the claim lacks is free, also beside a kept one
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, html, 0, point), (gold, html, point)
    for x in BRACKETED[:80]:
        m = re.search(r"(?<!\d)\[(\d{1,3})\](?!\d)", x)
        other = x[: m.start(1)] + str(int(m[1]) + 1) + x[m.end(1) :]
        without = (x[: m.start()] + x[m.end() :]).strip()
        if without and found(x, page_html(x), 0):
            assert not found(x, page_html(other), 0), (x, other)
            # B19 (docs/scoring/reader.md, `marks_compared`): a mark the claim writes is its text, so the page
            # without it does not hold the claim (the free mark is the one only the page carries)
            assert not found(x, page_html(without), 0), (x, without)


DASHES = "‐‑‒–—―﹣－−"
SIGNED = [x for x in STRINGS if re.search(r"(?<![\w\-−])[-−]\d", x) and len(x) < 160]


@relation(
    HOLDS,
    domain="a minus sign written as each of 10 dash variants, in the claim or in the page, before a number; "
    "a bare "
    "number against a page that negates it with each variant; the loaded strings with a signed number",
)
def test_any_dash_before_a_number_is_its_minus_sign_in_the_claim_and_in_the_page():
    """`-12.5` written as a hyphen, a figure dash, an en dash, an em dash, a minus sign or any other
    dash variant is one
    claim, on either side, and a bare `3.31` is not found in a page that writes `–3.31`, `‒3.31` or
    `−3.31`, with the
    rule on, at any budget of 0 to 2. [M228]
    Why it matters for a score: PDF text prints a minus as an en dash: a negative number is still
    negative, and a loss
    is never read as a profit."""
    for d in DASHES:
        assert found("change -12.5 pct", f"change {d}12.5 pct"), d
        assert found(f"change {d}12.5 pct", "change -12.5 pct"), d
        assert found(f"change {d}12.5 pct", f"change {chr(0x2212)}12.5 pct"), d
        for k in (0, 1, 2):
            assert not found("3.31", f"Net income: {d}3.31", k), (d, k)
            assert not found(f"change {d}12.5 pct", "change 12.5 pct", min(k, 1)), (d, k)
    assert (
        found("pages 10–20", "pages 10-20")
        and found("pages 10-20", "pages 10–20")
        and found("a – b", "a - b")
    )
    for x in SIGNED[:80]:
        if found(x, page_html(x)):
            for d in DASHES:
                other = re.sub(r"(?<![\w\-−])[-−](\d)", d + r"\1", x)
                assert found(x, page_html(other)) and found(other, page_html(x)), (x, d)


def blank_test(label: str, stops: tuple[str, ...] = ()) -> text_claims.Present:
    return text_claims.Present(
        text_claims.Text(label, 0),
        True,
        text_claims.Text("__/__/____", 0),
        tuple(text_claims.Text(x, 0) for x in stops),
    )


@relation(
    HOLDS,
    domain="a blank-field label and a verbatim region's ends, each with a word or a number glued on in "
    "the page, in "
    "Latin, Cyrillic and Greek; the same ends with the glued text spaced",
)
def test_a_region_anchor_never_ends_inside_a_glued_word_in_any_script():
    """A filled field whose value is glued to its label (`SignatureJohnDoe`, `ПідписІванов`,
    `ΥπογραφήΙωάννης`) fails the
    blank-field test, and a verbatim region whose start or end is glued to the text next to it
    (`Total1,000 due END`,
    `ПочатокЗайве слова тут Кінець`) is never read with that text dropped; with a space between, the
    verdicts are
    the field's own. [M229]
    Why it matters for a score: a locator is where the page prints it, at word edges: a field with a
    value reads as
    filled, and a region keeps every word and number the page prints between its ends."""
    for label, value in [
        ("Signature", "JohnDoe"),
        ("Підпис", "Іванов"),
        ("Υπογραφή", "Ιωάννης"),
        ("Подпись", "Иванов"),
    ]:
        t = blank_test(label)
        assert not passes(t, f"<p>{label}{value}</p>"), (label, value)
        assert not passes(t, f"<p>{label} {value}</p>"), (label, value)
        assert passes(t, f"<p>{label}</p>"), label
    for start, end, content, extra in [
        ("Total", "END", "due", "1,000"),
        ("Begin", "End", "words", "here"),
        ("Початок", "Кінець", "слова тут", "Зайве"),
        ("Αρχή", "Τέλος", "λέξεις εδώ", "Επιπλέον"),
    ]:
        glued, spaced = f"<p>{start}{extra} {content} {end}</p>", f"<p>{start} {extra} {content} {end}</p>"
        glued_end = f"<p>{start} {content} {extra}{end}</p>"
        v = verbatim.Verbatim(start, end, content, 0)
        assert not passes(v, glued), (start, glued)
        assert not passes(v, glued_end), (start, glued_end)
        assert not passes(v, spaced), (start, spaced)
        assert passes(v, f"<p>{start} {content} {end}</p>"), start


@relation(
    HOLDS,
    domain="a negative and a positive format test on one span, on a page with its marks, with none, with "
    "an empty "
    "element, and with a mark elsewhere",
)
def test_a_negative_format_test_is_not_passed_by_a_page_that_writes_no_mark_at_all():
    """A `format` test that asks a span not to be bold fails a page that writes no mark of that kind
    anywhere (plain text,
    or only an empty `<b></b>` or an icon), and passes a page that writes marks elsewhere and leaves
    the span plain; the
    positive test on the same span fails on the plain page. [M230]
    Why it matters for a score: a system that never writes marks gets no credit for not marking:
    stripping every mark
    from a page never turns a failing negative test into a passing one."""
    absent = layout_format.Format("the ", "total", " due", 0, (), ("bold",))
    wanted = layout_format.Format("the ", "total", " due", 0, ("bold",), ())
    for page_html_ in ["<p>the total due</p>", "<p>the total due</p><b></b><i class=fa></i>"]:
        assert not passes(absent, page_html_) and not passes(wanted, page_html_), page_html_
    assert passes(absent, "<p>the total due</p><p><i>other</i></p>")
    assert not passes(absent, "<p>the <b>total</b> due</p>") and passes(wanted, "<p>the <b>total</b> due</p>")


@relation(
    HOLDS,
    domain="a page with a literal U+FFFC, or a reader's own placeholder, before a math span; one character "
    "inserted into "
    "unrelated text",
)
def test_a_stray_object_character_in_a_page_moves_no_math_span():
    """A page that holds a literal U+FFFC (an inline object a PDF extractor writes), or the
    characters the reader uses for
    its own bookkeeping, before an inline math span reads the span where it is: in `￼ and $x+1$ end`
    the span `x+1` comes
    after `and`, never before it, whichever character stands in front. [M231]
    Why it matters for a score: an order test is never passed by a page that writes the two the
    wrong way round because
    of a symbol in front of them."""
    html = "<p>￼ and $x+1$ end</p>"
    toks = chain.tokens_of_output(html)
    assert [t.text for t in toks if t.cls == chain.MATH] == ["$x+1$"]
    assert found("x+1 end", "￼ and $x+1$ end") and not ordered("x+1", "and", html)
    assert ordered("and", "x+1", html)
    for stray in ["￼", "﷐", "﷑", "﷒", "﷓", "�"]:
        h = f"<p>{stray} and $x+1$ end</p>"
        assert not ordered("x+1", "and", h) and ordered("and", "x+1", h), stray
        assert found("x+1 end", f"{stray} and $x+1$ end"), stray


@relation(
    HOLDS,
    domain="inline math spans written with and without spaces inside, against the claim written as plain "
    "text, "
    "present and order, with the rule on and off",
)
def test_inline_math_with_spaces_inside_is_one_math_token_and_its_closing_dollar_is_no_currency():
    """`we set $n = 10$ samples` holds the claim `n = 10 samples`, and `with $\\alpha = 0.05$ and`
    holds `0.05`, as the
    unspaced `$n=10$` does; two spans in one paragraph are found in order; only with `math_spans` on. [M232]
    Why it matters for a score: the spaces a writer puts inside a formula do not decide whether the formula is
    read: its closing `$` is a delimiter, never the currency suffix of the number before it."""
    for gold, html in [
        ("n = 10 samples", "we set $n = 10$ samples"),
        ("n = 10 samples", "we set $n=10$ samples"),
        ("n=10 samples", "we set $n=10$ samples"),
        ("0.05", "with $\\alpha = 0.05$ and"),
        ("0.05", "with $\\alpha=0.05$ and"),
        ("a = 1 then", "first $a = 1$ then $b = 2$"),
        ("b = 2", "first $a = 1$ then $b = 2$"),
    ]:
        assert found(gold, html), (gold, html)
    both = "<p>first $a = 1$ then $b = 2$</p>"
    assert ordered("a = 1", "b = 2", both) and not ordered("b = 2", "a = 1", both)
    assert not found("n = 11 samples", "we set $n = 10$ samples") and not found(
        "0.06", "with $\\alpha = 0.05$ and"
    )


UNICODE_SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


@relation(
    HOLDS,
    domain="a digit written as a superscript glyph in the claim or as `<sup>` in the page after a letter, "
    "at Cased and Words, "
    "with the rule on and off; the digit changed in the page; the mark left out of the page",
)
def test_a_superscript_digit_after_a_letter_is_the_glyph_and_a_different_digit_is_not():
    """The claim `area 50 m² total` is found in `area 50 m<sup>2</sup> total`, and `Huaqian Leng¹,
    Ji Zhang⁵` in the page
    that writes `<sup>1</sup>` and `<sup>5</sup>`, at Cased and at Words, only with `sup_digits` on;
    with another digit
    in the `<sup>` (`m<sup>3</sup>`, `Leng<sup>2</sup>`), or none, the claim is not found, and a
    claim without the digit is
    found in a page that has the mark. [M233]
    Why it matters for a score: an author list with affiliation marks and a unit with an exponent
    are written both ways
    by the systems: the digit is compared as the digit it is, and a page that adds a footnote
    mark stays faithful."""
    for gold, html in [
        ("area 50 m² total", "area 50 m<sup>2</sup> total"),
        ("Huaqian Leng¹, Ji Zhang⁵", "Huaqian Leng<sup>1</sup>, Ji Zhang<sup>5</sup>"),
        ("Leng¹", "Leng<sup>1</sup>"),
        ("CO₂ gas", "CO<sub>2</sub> gas"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, html, 0, point), (gold, html, point)
    for gold, html in [
        ("area 50 m² total", "area 50 m<sup>3</sup> total"),
        ("area 50 m² total", "area 50 m total"),
        ("Huaqian Leng¹, Ji Zhang⁵", "Huaqian Leng<sup>2</sup>, Ji Zhang<sup>5</sup>"),
        ("Huaqian Leng¹, Ji Zhang⁵", "Huaqian Leng, Ji Zhang"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            for k in (0,) if point == chain.CASED else (0, 1):  # a Cased claim keeps its budget at 0
                assert not found(gold, html, k, point), (gold, html, point, k)
    assert found("Huaqian Leng, Ji Zhang", "Huaqian Leng<sup>1</sup>, Ji Zhang<sup>5</sup>")
    for n in "0123456789":
        assert found(f"m{n.translate(UNICODE_SUP)} here", f"m<sup>{n}</sup> here"), n
        assert not found(f"m{n.translate(UNICODE_SUP)} here", f"m<sup>{(int(n) + 1) % 10}</sup> here"), n


UNITS = [x for x in STRINGS if re.search(r"\d [A-Za-z%$€£]|[$€£] \d", x) and len(x) < 140]


@relation(
    HOLDS,
    domain="claims that space a number and its unit, `%` or currency sign, against pages that glue or "
    "space them, at "
    "Cased and Words, with the rule on and off; the loaded strings with such a spacing, glued in the page",
)
def test_a_page_may_glue_a_number_and_its_unit_the_claim_spaces_but_not_the_other_way_round():
    """The claims `weight 10 kg net`, `rate 45 % up` and `cost $ 45 total` are found in the pages
    that write `10kg`, `45%`
    and `$45`, at Cased and at Words, only with `gold_glued_units` on; a claim that glues them is
    not found in a page that
    spaces them, a different number is not found, and the number of a glued quantity is never split. [M234]
    Why it matters for a score: a gold that spaces a number and its unit is not wrong for the page
    that prints them
    together, but the page that splits what the claim glues is a different spelling."""
    for gold, html in [
        ("weight 10 kg net", "weight 10kg net"),
        ("rate 45 % up", "rate 45% up"),
        ("cost $ 45 total", "cost $45 total"),
        ("PREMIUM: $ 5,120", "PREMIUM: $5,120"),
        ("10 kg and 20 kg", "10kg and 20 kg"),
        ("weight 10 kg net", "weight 10 kg net"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, html, 0, point), (gold, html, point)
    # R19: the space between a number and its unit is free both ways at Cased and Words
    for gold, html in [
        ("weight 10kg net", "weight 10 kg net"),
        ("rate 45% up", "rate 45 % up"),
        ("cost $45 total", "cost $ 45 total"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, html, 0, point), (gold, html, point)
    for gold, html in [("weight 10 kg net", "weight 20kg net"), ("rate 45 % up", "rate 46% up")]:
        for point in (chain.CASED, chain.WORDS):
            assert not found(gold, html, 0, point), (gold, html, point)
    from omni_parse_bench.chain.cell_build.units import is_short_letter_run

    for x in UNITS[:100]:
        toks = chain.tokens_of_gold(x)
        # Expected-flip: A2, reader.md:166
        spots = [
            i
            for i, t in enumerate(toks)
            if t.cls == chain.SPACE
            and 0 < i < len(toks) - 1
            and t.text == " "
            and (
                (
                    toks[i - 1].cls == chain.QTY
                    and (toks[i + 1].text == "%" or is_short_letter_run(toks[i + 1].text))
                )
                or (toks[i - 1].text in "$€£" and toks[i + 1].cls == chain.QTY)
            )
        ]
        if len(spots) == 1 and found(x, page_html(x)):
            i = spots[0]
            glued = "".join(t.text for j, t in enumerate(toks) if j != i)
            assert found(x, page_html(glued)), (x, glued)


GREEK = [
    x for x in STRINGS if "ς" in x and len(x) < 120 and unicodedata.normalize("NFD", x) == x
]  # no accents


@relation(
    HOLDS,
    domain="Greek words that end in a final sigma, in lower case and in capitals, claim and page, at "
    "Words, with the rule on and "
    "off; the loaded strings with a `ς`, written as the page in capitals",
)
def test_the_case_of_a_greek_word_that_ends_in_sigma_changes_no_verdict_at_words():
    """`κοσμος` is found in `ΚΟΣΜΟΣ`, `ΚΟΣΜΟΣ` in `κοσμος`, and a word with a final sigma in its
    capitals, at Words, only
    with `final_sigma` on; a different letter is still a different word, and at Cased the case still
    counts. [M235]
    Why it matters for a score: a page set in capitals is not wrong for a Greek word because the
    capital sigma has one
    lower case and the claim writes the other."""
    for gold, html in [
        ("κοσμος", "ΚΟΣΜΟΣ"),
        ("ο κοσμος", "Ο ΚΟΣΜΟΣ"),
        ("λογος και σοφος", "ΛΟΓΟΣ ΚΑΙ ΣΟΦΟΣ"),
    ]:
        assert found(gold, html), (gold, html)
        assert not found(gold, html, 0, chain.CASED), (gold, html)
    assert found("ΚΟΣΜΟΣ", "κοσμος") and found("ΚΟΣΜΟΣ", "ΚΟΣΜΟΣ")
    assert not found("κοσμος", "ΚΟΣΜΟΝ") and not found("κοσμος", "ΚΟΣΜΟ")
    for x in GREEK[:80]:
        if found(x, page_html(x)):
            assert found(x, page_html(x.upper())) and found(x.upper(), page_html(x)), x


@relation(
    HOLDS,
    domain="Greek words with a final sigma, written with `ς` or with `σ`, claim and page, at Cased (case "
    "kept) and Words, and at Text, with an `exact_case` claim",
    pool=None,
)
def test_a_final_sigma_is_the_sigma_from_cased_on_and_not_at_text():
    """`λόγοσ` is found in `λόγος` and `λόγος` in `λόγοσ` at Cased (a claim that keeps its case,
    `exact_case`, too) and at Words, with `final_sigma` on; at Text they are two letters; the
    capital `ΛΌΓΟΣ` is still not the lower case `λόγος` where the case is kept, and a different
    letter is a different word. [M603]
    Why it matters for a score: `ς` is the form of the lower-case sigma at the end of a word, not
    another case of it."""
    for gold, html in [
        ("λόγοσ", "λόγος"),
        ("λόγος", "λόγοσ"),
        ("ο κοσμος", "ο κοσμοσ"),
        ("ο κοσμοσ", "ο κοσμος"),
    ]:
        assert found(gold, html, 0, chain.CASED) and found(gold, html), (gold, html)
        assert not found(gold, html, 0, chain.TEXT), (gold, html)
        exact = text_claims.Present(text_claims.Text(gold, 0, exact_case=True))
        assert passes(exact, f"<p>{html}</p>", exact=True), (gold, html)
    assert not found("λόγος", "ΛΌΓΟΣ", 0, chain.CASED)
    assert not found("λόγοσ", "λόγον", 0, chain.CASED)


@relation(
    HOLDS,
    domain="a word of capitals with a final `ς` or a Latin ligature (`ΛΟΓΟς`, `OﬃCE`), against the same "
    "word written with the capital sigma or the capital letters, with the case kept",
    pool=None,
)
def test_a_word_of_capitals_takes_its_ligature_and_final_sigma_as_capitals():
    """`ΛΟΓΟς` is `ΛΟΓΟΣ` and `OﬃCE` is `OFFICE`, either way round, where the case is kept (Cased,
    `exact_case`): a word of capitals has no final form of its capital sigma and a ligature has no
    case of its own, so each takes the case of its word; a capitalised or lower-case word keeps its
    own (`OFFICE` is not `Oﬃce`, `λόγος` is not `ΛΟΓΟΣ`). [M611]
    Why it matters for a score: a typesetter's glyph is not a different letter or another case."""
    for gold, html in [
        ("ΛΟΓΟς test", "ΛΟΓΟΣ test"),
        ("ΛΟΓΟΣ test", "ΛΟΓΟς test"),
        ("OﬃCE work", "OFFICE work"),
        ("OFFICE work", "OﬃCE work"),
        ("Oﬃce", "Office"),
    ]:
        assert found(gold, html, 0, chain.CASED), (gold, html)
        assert passes(
            text_claims.Present(text_claims.Text(gold, 0, exact_case=True)), f"<p>{html}</p>", exact=True
        ), (gold, html)
    assert not found("OFFICE", "Oﬃce", 0, chain.CASED) and not found("λόγος", "ΛΟΓΟΣ", 0, chain.CASED)


LOWER_START = [x for x in STRINGS if re.match(r"[a-z]{3,}\b", x) and "\n" not in x and len(x) < 120]


@relation(
    HOLDS,
    domain="claims that begin or end with the half of a word the page wraps at a hyphen (`non-⏎toxic`), "
    "against the same "
    "page with the hyphen inline; the loaded strings that begin with a lower-case word, behind `non-⏎`",
)
def test_the_half_of_a_word_the_page_wraps_at_a_hyphen_is_found_as_it_is_in_an_inline_hyphen_word():
    """`toxic here` is not found in `it is non-⏎toxic here` (nor `likely` in `un-⏎likely`, nor `it
    is non` before the
    wrap), as it is not in `it is non-toxic here`; the whole word `non-toxic`, and the claim before
    the wrap, are still
    found. [M236]
    Why it matters for a score: the wrapped spelling of a word is one word: a claim about `toxic` is
    not credited by
    `non-toxic`, nor a claim about `likely` by `unlikely`."""
    wrapped, inline = "it is non-\ntoxic here", "it is non-toxic here"
    for gold in ["toxic here", "it is non", "national", "likely", "non", "toxic"]:
        html = {"national": "inter-\nnational", "likely": "un-\nlikely"}.get(gold, wrapped)
        plain = {"national": "inter-national", "likely": "un-likely"}.get(gold, inline)
        assert not found(gold, html) and not found(gold, plain), gold
    assert found("it is", wrapped) and found("non-toxic here", wrapped) and found("it is non-toxic", wrapped)
    assert found("nontoxic here", wrapped)  # the wrap's hyphen is free to leave out
    for x in LOWER_START[:100]:
        assert found(x, "non-\n" + page_html(x)) == found(x, "non-" + page_html(x)), x
