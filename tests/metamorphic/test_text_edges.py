"""Text-reading edges found by an edge search (M320 to M327): each is one optional reading that every
claim family (`present`, `repeat`, `order`, `absent`, `table_cell`, and a number claim for a bare
number) reads alike."""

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


_PADDED_TEXT = [
    ("Total", "$ Total $"),
    ("Total", "$ Total$"),
    ("Total", "$Total $"),
    ("kg", "$ kg $"),
    ("a b", "$ a b $"),
    ("mg/L", "$ mg/L $"),
    ("Total due", "$ Total due $"),
    ("1 000", "\\(1 000\\)"),
    ("n = 15", "$ n = 15 $"),
    ("Total", "<table><tr><td>$ Total $</td></tr></table>"),
]
_PADDED_TEXT_WRONG = [
    ("Totals", "$ Total $"),
    ("Total", "$ Totals $"),
    ("1 001", "\\(1 000\\)"),
    ("a c", "$ a b $"),
]


@relation(
    HOLDS,
    domain=f"{len(_PADDED_TEXT)} golds against their padded inline LaTeX, and "
    f"{len(_PADDED_TEXT_WRONG)} with a wrong word or digit",
)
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


@relation(
    HOLDS,
    domain=f"{len(_VALUES)} numbers and values x {len(_PADS)} paddings, "
    f"{len(_PADDED_VALUE_WRONG)} wrong values and two prices",
)
def test_a_padded_number_or_value_in_dollars_is_math_as_rendered():
    """A padded span `$ x $` (also `$ x$` and `$x $`) whose body is one number or one value (`.77`, `5 kg`,
    `1 000`, `5%`, `−0.5`) is read as math, as the unpadded `$x$` is, by every claim; a different value
    fails, and two prices (`$ 5 - 3 $`) stay text. [M321]
    Why it matters for a score: a page that pads its math scored differently from one that does not."""
    assert not _agree(_PADDED_VALUE, True)
    assert not _agree(_PADDED_VALUE_WRONG, False)
    assert not _agree(_TWO_PRICES, False)


_QUOTES = [("“", "”"), ("‘", "’"), ("«", "»"), ("„", "“"), ("(", ")"), ('"', '"'), ("'", "'")]
_QUOTED = [
    (f"{a}{w}{b}", f"{a}{w}<sup>{m}</sup>{b}")
    for a, b in _QUOTES
    for w in ("Appearance", "a")
    for m in ("a", "ab", "abcd", "wrong text", "1234567890123")
]
_QUOTED_WRONG = [
    ("“Appearance”", "“Appearances<sup>a</sup>”"),
    ("“Appearance”", "“Appearanc<sup>wrong text</sup>”"),
    ("“Appearance”", "“Appearance<sup>abcd</sup>s”"),
]


@relation(
    HOLDS,
    domain=f"{len(_QUOTES)} closing marks x 2 words x 5 raised runs (1 to 13 characters, with a blank), and "
    f"{len(_QUOTED_WRONG)} wrong golds",
)
def test_a_raised_letter_run_before_a_closing_quote_is_a_free_mark():
    """A raised run of any length (a letter, a word, thirteen digits) glued to a word before a
    closing curly or angle
    quote (`“Appearance<sup>a</sup>”`) is a free footnote mark, as it is before `)` and a straight
    `"`, in every
    claim (the marks law: a raised run is read as printed and as a mark, no length cliff); a wrong
    word or a raised
    run that continues the word (`Appearance<sup>abcd</sup>s`) still fails. [M322]
    Why it matters for a score: the closing quote folded the raised letters into the word; a length
    limit made the
    verdict depend on how long the note is."""
    assert not _agree(_QUOTED, True)
    assert not _agree(_QUOTED_WRONG, False)


_INTERLINED = [
    ("−1.61", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("-1.61", "<p><del>x</del><sup>ab</sup> -1.61</p>"),
    ("–5", "<p><del>x</del><sup>ab</sup> –5</p>"),
    ("+5", "<p><del>x</del><sup>ab</sup> +5</p>"),
    ("[25]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("[25]", "<p>foo<sup>ab</sup> [25]</p>"),
    ("”a", "”<sup>a</sup>a"),
    ("“a", "“<sup>a</sup>a"),
    ("”a", "”<sup>ab</sup>a"),
]
_INTERLINED_WRONG = [
    ("−1.62", "<p><del>x</del><sup>ab</sup> −1.61</p>"),
    ("[26]", "<p><del>x</del><sup>ab</sup> [25]</p>"),
    ("”b", "”<sup>a</sup>a"),
]


@relation(
    HOLDS, domain=f"{len(_INTERLINED)} interlined or quoted pages and {len(_INTERLINED_WRONG)} wrong golds"
)
def test_an_interlined_raised_word_is_a_free_mark_before_a_signed_number_in_every_claim():
    """A raised word that is also a unit (`<sup>ab</sup>`) after a struck run is a mark, not the
    unit of the signed
    number after it, so `−1.61`, `-1.61`, `–5` and `[25]` are found, ordered and counted as `+5` is; a
    cell counts as `present` does; a raised letter run glued after a quote
    (`”<sup>a</sup>a`) is a free mark in a cell as in `present`; a different number or letter still
    fails. [M323]
    Why it matters for a score: the blank before the sign was charged as the blank before a minus."""
    assert not _agree(_INTERLINED, True)
    assert not _agree(_INTERLINED_WRONG, False)


_LEADERS = [
    ("x.... a b", "x.... a .... b"),
    ("x..... a b", "x..... a .... b"),
    ("etc..... a b", "etc..... a .... b"),
    ("[double meaning] ok.... etc.....", "[double .... meaning] ok.... etc....."),
    ("a b c", "a .... b .... c"),
    ("a.... b c d", "a.... b .... c .... d"),
    ("a b.... c", "a .... b.... c"),
    ("x…. a b", "x…. a …. b"),
]
_LEADERS_WRONG = [
    ("x.... a b", "x.... a .... c"),
    ("x.... a b", "x... a .... b"),
    ("x.... a b", "x.... a ..b"),
    ("x.... a b", "x.... a ... b"),
    ("x... a b", "x... a ... b"),
]


@relation(
    HOLDS,
    domain=f"{len(_LEADERS)} golds with and without a dot run of their own against pages with "
    f"interior leaders, and {len(_LEADERS_WRONG)} with a wrong word or a shorter run",
)
def test_a_gold_with_its_own_dot_run_meets_the_page_leaders():
    """A gold that writes a leader run of four or more dots itself (`x.... a b`) meets the page's
    run as written, and
    the page's interior leader is still the gold's blank (`x.... a .... b`), in every claim; a wrong word, a
    run of two or three dots (an ellipsis is text) fails. [M324]
    Why it matters for a score: the page's leaders were all read as blanks, so the gold's own dots had no run
    to meet."""
    assert not _agree(_LEADERS, True)
    assert not _agree(_LEADERS_WRONG, False)


_WRAPPED = [
    ("Meet", "Me-\net"),
    ("Meet", "me-\net"),
    ("Moet", "Mo-\net"),
    ("Develop", "Deve-\nlop"),
    ("develop", "de-\nvelop"),
    ("Developers", "Develop-\ners"),
    ("Meeting", "Meet-\ning"),
    ("Mee", "Me-\ne"),
    ("Meet", "Me-\n et"),
]
_WRAPPED_WRONG = [("Meat", "Me-\net"), ("Meet", "Me-\nat"), ("Me et", "Me-\net")]


@relation(
    HOLDS,
    domain=f"{len(_WRAPPED)} words wrapped at a hyphen before a line end, capitalized or not, and "
    f"{len(_WRAPPED_WRONG)} with another letter or a blank",
)
def test_a_table_cell_reads_a_line_end_wrap_as_the_page_reads_it():
    """A hyphen that ends a source line of a cell (`<td>Me-\\net</td>`) joins its word as it does in the text
    (`<p>Me-\\net</p>`): `Meet` is found by `present`, `order`, `repeat` and `table_cell` alike, with a
    capitalized first part and a short second part (`et`); another letter or more text fails. [M325]
    Why it matters for a score: the cell read the raw newline as a blank, and a flat `Me- et` is no wrap."""
    assert not _agree([(g, f"<p>{p}</p>") for g, p in _WRAPPED], True)
    assert not _agree([(g, f"<p>{p}</p>") for g, p in _WRAPPED_WRONG], False)


_NAMES = ["FL", "AB", "ABC", "TNFSF", "FeS", "ID"]
_CLOSED = [(f"{n}160", p.format(n=n, d="160")) for n in _NAMES for p in ("${n}${d}", "\\({n}\\){d}")]
_CLOSED += [(f"{n}10", f"$ {n} $10") for n in ("TNFSF", "FL", "AB")] + [("FL 160", "$FL$ 160")]
_CLOSED_WRONG = [("FL161", "$FL$160"), ("FM160", "$FL$160"), ("TNFSF11", "$ TNFSF $10")]
_PRICES = [("US$5", "US$5"), ("5 $5", "5 $5"), ("$5 $6", "$5 $6")]


@relation(
    HOLDS,
    domain=f"{len(_CLOSED)} names closed on digits in `$..$` and `\\(..\\)`, padded or not, "
    f"{len(_CLOSED_WRONG)} with a wrong name or digit and {len(_PRICES)} price runs",
)
def test_the_closing_dollar_of_a_math_span_is_never_a_price_sign():
    """A `$` that closes a math span is no currency sign before digits: `$FL$160`, `$AB$160` and `$ TNFSF $10`
    are `FL160`, `AB160` and `TNFSF10` in every claim, as `$TNFSF$10` and `\\(FL\\)160` are; a different name
    or digit fails, and prices (`US$5`, `$5 $6`) stay prices. [M326]
    Why it matters for a score: the closing dollar was read as the price sign of the digits after it."""
    assert not _agree(_CLOSED, True)
    assert not _agree(_CLOSED_WRONG, False)
    assert not _agree(_PRICES, True)


_CH = "്\u200d"  # virama + ZWJ, the legacy tail of a chillu
_CHILLU_PAIRS = [
    (a, f"{c}{_CH}") for a, c in (("ൺ", "ണ"), ("ൻ", "ന"), ("ർ", "ര"), ("ൽ", "ല"), ("ൾ", "ള"), ("ൿ", "ക"))
]
_CHILLU_SAME = []
for _atomic, _legacy in _CHILLU_PAIRS:
    for _a, _b in ((f"എഴുതാ{_atomic}", f"എഴുതാ{_legacy}"), (f"എഴുതാ{_legacy}", f"എഴുതാ{_atomic}")):
        _CHILLU_SAME.append((_a, _b))
_CHILLU_SAME += [
    ("ക്ലിക്ക് ചെയ്ത്", "ക്ലിക്ക്\u200c ചെയ്ത്\u200c"),
    ("സാധിക്കില്ല", "സാധിക്കി\u200dല്ല"),
]  # a ZWJ after a vowel sign draws nothing
_CHILLU_WRONG = [
    ("എഴുതാൻ", "എഴുതാൽ"),  # ൻ against ൽ
    ("എഴുതാൻ", "എഴുതാന്\u200d".replace("ന", "ല")),
    ("എഴുതാൻ", "എഴുതാന"),  # no virama: ന
    ("എഴുതാൻ", "എഴുതാന\u200d"),
    ("സാധിക്കില്ല", "സാധിക്കില്\u200cല"),
]  # a ZWNJ after a virama before a consonant is drawn
_PERSIAN = [("می\u200cخواهم", "میخواهم"), ("میخواهم", "می\u200cخواهم")]


@relation(
    HOLDS,
    domain=f"{len(_CHILLU_SAME)} Malayalam texts with a chillu atomic or as consonant + virama + ZWJ "
    f"(both directions) or with a ZWJ that draws nothing, {len(_CHILLU_WRONG)} with another "
    f"chillu, a missing virama or a ZWNJ after a virama, and {len(_PERSIAN)} Persian texts with "
    f"and without a ZWNJ between joining letters (not equal)",
)
def test_a_chillu_is_one_letter_however_it_is_encoded_and_indic_joiners_are_free():
    """In Indic scripts a chillu written atomic (U+0D7A-U+0D7F) or as consonant + virama + ZWJ is one letter,
    and a ZWJ or ZWNJ after a chillu letter is no text, in every claim, on either side; a different chillu
    (`ൻ` against `ൽ`) or a missing virama (`ന`) fails; a ZWNJ between two Arabic-script letters that join is
    drawn (Persian `می‌خواهم` is not `میخواهم`): the joiners are dropped only where they draw nothing
    (reading/joiners.py, M586). [M330]
    Why it matters for a score: an OCR that wrote the legacy sequence or a ZWNJ failed the same
    Malayalam word."""
    assert not _agree(_CHILLU_SAME, True)
    assert not _agree(_CHILLU_WRONG, False)
    assert not _agree(_PERSIAN, False)


_CDOT_GOLDS = [
    ("3 kJ·mol", "kJ", "mol", ""),
    ("−252.79 kJ·mol⁻¹", "kJ", "mol", "^{-1}"),
    ("0.010 mol·kg⁻¹", "mol", "kg", "^{-1}"),
    ("5 mg·L", "mg", "L", ""),
    ("kJ·mol", "kJ", "mol", ""),
]
_CDOT_SAME = []
for _g, _a, _b, _e in _CDOT_GOLDS:
    _num = "-252.79 " if _g.startswith("\u2212") else _g.split(" ")[0] + " " if _g[0].isdigit() else ""
    for _cmd in ("text", "mathrm"):
        for _sp in ((" ", " "), ("", ""), (" ", ""), ("", " ")):
            for _lead in ("", " "):
                if _cmd == "mathrm" and _lead:
                    continue
                _CDOT_SAME.append(
                    (_g, f"${_num}\\{_cmd}{{{_lead}{_a}}}{_sp[0]}\\cdot{_sp[1]}\\{_cmd}{{{_b}}}{_e}$")
                )
_CDOT_WRONG = [
    ("3 kJ·mol", "$3 \\text{ kJ} \\cdot \\text{kg}$"),
    ("3 kJ·mol", "$3 \\text{ J} \\cdot \\text{mol}$"),
    ("−252.79 kJ·mol⁻¹", "$-252.79 \\text{ kJ} \\cdot \\text{mol}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}^{-2}$"),
    ("0.010 mol·kg⁻¹", "$0.010 \\text{ mol} \\cdot \\text{kg}$"),
    ("0.010 mol·kg⁻¹", "$0.011 \\text{ mol} \\cdot \\text{kg}^{-1}$"),
]


@relation(
    HOLDS,
    domain=f"{len(_CDOT_SAME)} unit products of two words in TeX text groups (`\\text`, `\\mathrm`, a "
    f"blank inside "
    f"the group or around `\\cdot` or not), with and without a number and an exponent, against the gold "
    f"`kJ·mol`; {len(_CDOT_WRONG)} with another unit, exponent or number",
)
def test_a_blank_in_a_text_group_around_a_cdot_is_not_text():
    """A product of units written `\\text{ kJ} \\cdot \\text{mol}` (blanks inside the group, around
    the middle dot)
    reads as `\\mathrm{kJ} \\cdot \\mathrm{mol}` and `\\text{kJ}\\cdot\\text{mol}` do, as the gold
    `kJ·mol` (with a number
    and an exponent too), in every claim; another unit, exponent or number fails. [M331]
    Why it matters for a score: a model that writes its units in `\\text` with blanks failed a gold
    that dots.mocr
    and lightonocr's outputs matched in every other form."""
    assert not _agree(_CDOT_SAME, True)
    assert not _agree(_CDOT_WRONG, False)


_TILDES = ("~", "\u223c", "\uff5e", "$\\sim$")
_TILDE_SAME = []
for _frame in ("at {} 1 bar", "pressures {} 1 bar.", "a {} b", "{}1 bar", "T {} 300 K"):
    for _x in _TILDES:
        for _y in _TILDES:
            if _x != _y:
                _TILDE_SAME.append((_frame.format(_x if _x != "$\\sim$" else "\u223c"), _frame.format(_y)))
_TILDE_WRONG = [
    ("at ~ 1 bar", "at - 1 bar"),
    ("at ~ 1 bar", "at \u2248 1 bar"),
    ("at \u223c 1 bar", "at \u2248 1 bar"),
    ("a ~ b", "a - b"),
    ("at ~ 1 bar", "at $\\approx 1$ bar"),
    ("at ~ 1 bar", "at ~ 2 bar"),
    ("at $\\sim 1$ bar", "at - 1 bar"),
]


@relation(
    HOLDS,
    domain=f"{len(_TILDE_SAME)} texts with a tilde written `~`, `\u223c`, `\uff5e` or `$\\sim$`, each "
    f"against "
    f"another spelling, in 5 frames; {len(_TILDE_WRONG)} with a hyphen, `\u2248` or another number",
)
def test_every_spelling_of_the_tilde_is_one_symbol():
    """The ASCII tilde, the tilde operator (U+223C), the full-width tilde (U+FF5E) and `\\sim` are the same
    symbol, as gold or as page, in every claim; a hyphen, an almost-equal sign (U+2248) or another number
    is not it. [M332]
    Why it matters for a score: a gold typed `~ 1 bar` failed six systems that wrote `\u223c` or
    `$\\sim 1$`."""
    assert not _agree(_TILDE_SAME, True)
    assert not _agree(_TILDE_WRONG, False)


_GROUPS = [
    "Mg(OH)\u2082 x",
    "Ca(OH)\u2082 is",
    "Al\u2082(SO\u2084)\u2083 here",
    "(NH\u2084)\u2082SO\u2084 is",
    "Fe(NO\u2083)\u2083 x",
    "Ca\u2083(PO\u2084)\u2082 x",
    "pH\u2082 x",
    "CaCO\u2083 x",
]
_PLAIN = str.maketrans("\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089", "0123456789")
_LOWERED = {"\u2082": "<sub>2</sub>", "\u2083": "<sub>3</sub>", "\u2084": "<sub>4</sub>"}
_GROUP_SAME = []
for _g in _GROUPS:
    _GROUP_SAME.append((_g, _g.translate(_PLAIN)))
    _GROUP_SAME.append((_g, "".join(_LOWERED.get(_c, _c) for _c in _g)))
_GROUP_WRONG = [
    ("Mg(OH)\u2082 x", "Mg(OH)3 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)\u2083 x"),
    ("Mg(OH)\u2082 x", "Mg(OH) x"),
    ("Al\u2082(SO\u2084)\u2083 here", "Al2(SO4)2 here"),
    ("Fe(NO\u2083)\u2083 x", "Fe(NO3)4 x"),
    ("Mg(OH)\u2082 x", "Mg(OH)\u00b2 x"),
]


@relation(
    HOLDS,
    domain=f"{len(_GROUP_SAME)} formulas with a lowered digit after a closing bracket or a "
    f"letter (`Mg(OH)\u2082`, "
    f"`Al\u2082(SO\u2084)\u2083`, `pH\u2082`) against the plain digits and the `<sub>` form; "
    f"{len(_GROUP_WRONG)} with another digit, a lost digit or a raised digit",
)
def test_a_lowered_digit_after_a_closing_bracket_reads_as_after_a_letter():
    """A lowered digit glued after `)` counts the group as it counts a letter: the gold
    `Mg(OH)\u2082 x` is found
    in `Mg(OH)2 x` and in `Mg(OH)<sub>2</sub> x`, as `pH\u2082` is in `pH2`; another digit, a lost
    digit or a raised
    digit is not it. [M333]
    Why it matters for a score: an output that wrote the plain digit of a hydroxide or sulfate group failed a
    gold with the glyph, while the same digit after a letter passed."""
    assert not _agree(_GROUP_SAME, True)
    assert not _agree(_GROUP_WRONG, False)
