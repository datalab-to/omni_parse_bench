"""Every class of number the gold uses, one table (a survey of the numbers in the gold;
docs/scoring/present-number.md,
"The number classes").

Each row is (rule, kind, gold, page, forward, reverse): the verdict of the gold on the page, and of
the page written
as the gold on a page that writes the gold (None where the page is not a valid claim, or carries markup).
`kind` is `t` for a text claim and `n` for a number claim. Both directions are pinned, so an
asymmetry is a decision
here, not an accident: a gold less specific than the page passes and the reverse does not
(`$1,234.56` carries the
number `1,234.56`; a gold of `$1,234.56` does not find `1,234.56`), and a lowercase gold ignores
case while a gold
with capitals does not. A row whose rule is not a row of the doc table fails the coverage test, and
so does a rule
of the doc table no row uses.
"""

import re
from pathlib import Path

import pytest
from metamorphic.gate1 import number, para, present
from support.witness import witness_check

from omni_parse_bench.reading.reader import numtext as numbers

DOC = Path(__file__).resolve().parents[2] / "docs" / "scoring" / "present-number.md"


def page(text: str) -> str:
    """A page that writes `text` literally, or as markup when it is raised or lowered text."""
    return f"<p>{text}</p>" if "<su" in text else para(text)


def verdict(kind: str, gold: str, text: str) -> bool:
    return present(gold, page(text)) if kind == "t" else number(gold, page(text))


ROWS = [
    ("num-group-us", "t", "1,234.56", "1,234.56", True, True),
    ("num-group-us", "t", "1,234.56", "1234.56", False, False),
    ("num-group-us", "t", "1,234.56", "1.234,56", False, False),
    ("num-group-us", "t", "1,234.56", "1 234.56", False, False),
    ("num-group-us", "t", "1,234.56", "1,234.5", False, False),
    ("num-group-us", "n", "1,234.56", "1,234.56", True, True),
    ("num-group-us", "n", "1,234.56", "$1,234.56", True, False),
    ("num-group-us", "n", "1,234.56", "1234.56", False, False),
    ("num-group-us", "n", "1,234.56", "1.234,56", False, False),
    ("num-group-eu", "t", "1.234,56", "1.234,56", True, True),
    ("num-group-eu", "t", "1.234,56", "1,234.56", False, False),
    ("num-group-eu", "t", "1.234,56", "1234,56", False, False),
    ("num-group-eu", "t", "1.234,56", "1 234,56", False, False),
    ("num-group-eu", "t", "1.234,56", "1.234,56 €", True, False),
    ("num-group-eu", "n", "1.234,56", "1.234,56", True, True),
    ("num-group-eu", "n", "1.234,56", "1.234,56 €", True, None),
    ("num-group-eu", "n", "1.234,56", "1,234.56", False, False),
    ("num-group-eu", "n", "1.234,56", "1234.56", False, False),
    ("num-group-space", "t", "1\xa0234,56", "1 234,56", True, True),
    ("num-group-space", "t", "1\xa0234,56", "1\u202f234,56", False, False),
    ("num-group-space", "t", "1\xa0234,56", "1\xa0234,56", True, True),
    ("num-group-space", "t", "1\xa0234,56", "1.234,56", False, False),
    ("num-group-space", "t", "1\xa0234,56", "1234,56", False, False),
    ("num-group-space", "t", "1\xa0234,56", "1 234,56", True, True),
    ("num-group-space", "t", "1 234,56", "1\xa0234,56", True, True),
    ("num-group-space", "t", "1 234,56", "1\u202f234,56", False, False),
    ("num-group-space", "t", "1 234,56", "1234,56", False, False),
    ("num-group-space", "t", "1 234,56", "1.234,56", False, False),
    ("num-group-space", "t", "1 234,56", "1 234 56", False, False),
    ("num-group-space", "n", "1 234,56", "1\xa0234,56", True, None),
    ("num-group-space", "n", "1 234,56", "1\u202f234,56", False, None),
    ("num-group-space", "n", "1 234,56", "1234,56", False, None),
    ("num-group-apostrophe", "t", "1'234.56", "1’234.56", True, True),
    ("num-group-apostrophe", "t", "1'234.56", "1'234.56", True, True),
    ("num-group-apostrophe", "t", "1'234.56", "1 234.56", False, False),
    ("num-group-apostrophe", "t", "1'234.56", "1234.56", False, False),
    ("num-group-apostrophe", "t", "1'234.56", "1,234.56", False, False),
    ("num-group-apostrophe", "t", "1’234.56", "1'234.56", True, True),
    ("num-group-apostrophe", "t", "1’234.56", "1’234.56", True, True),
    ("num-group-lakh", "t", "1,23,456", "1,23,456", True, True),
    ("num-group-lakh", "t", "1,23,456", "123,456", False, False),
    ("num-group-lakh", "t", "1,23,456", "123456", False, False),
    ("num-group-lakh", "t", "1,23,456", "1,234,56", False, False),
    ("num-group-lakh", "n", "1,23,456", "1,23,456", True, None),
    ("num-group-lakh", "n", "1,23,456", "123,456", False, False),
    ("num-group-lakh", "n", "1,23,456", "123456", False, False),
    ("num-decimal-comma", "t", "12,5", "12,5", True, True),
    ("num-decimal-comma", "t", "12,5", "12.5", False, False),
    ("num-decimal-comma", "t", "12,5", "12, 5", False, False),
    ("num-decimal-comma", "n", "0,250", "0,250", True, True),
    ("num-decimal-comma", "n", "0,250", "0.250", False, False),
    ("num-arabic-separators", "t", "١٬٢٣٤٫٥٦", "١٬٢٣٤٫٥٦", True, True),
    ("num-arabic-separators", "t", "١٬٢٣٤٫٥٦", "١,٢٣٤.٥٦", False, False),
    ("num-arabic-separators", "t", "١٬٢٣٤٫٥٦", "1,234.56", False, False),
    ("num-arabic-separators", "t", "١٬٢٣٤٫٥٦", "١٢٣٤٫٥٦", False, False),
    ("num-digit-script", "t", "١٢٣", "١٢٣", True, True),
    ("num-digit-script", "t", "١٢٣", "123", False, False),
    ("num-digit-script", "t", "١٢٣", "۱۲۳", False, False),
    ("num-digit-script", "t", "۱۲۳", "۱۲۳", True, True),
    ("num-digit-script", "t", "۱۲۳", "123", False, False),
    ("num-digit-script", "t", "۱۲۳", "١٢٣", False, False),
    ("num-fullwidth", "t", "１２３", "１２３", True, True),
    ("num-fullwidth", "t", "１２３", "123", True, True),
    ("num-fullwidth", "t", "123", "１２３", True, True),
    ("num-digit-script", "t", "१०.५", "१०.५", True, True),
    ("num-digit-script", "t", "१०.५", "10.5", False, False),
    ("num-digit-script", "n", "१०.५", "१०.५", True, True),
    ("num-digit-script", "n", "१०.५", "10.5", False, False),
    ("num-digit-script", "n", "២០១៤", "២០១៤", True, True),
    ("num-digit-script", "n", "២០១៤", "2014", False, False),
    ("num-digit-script", "n", "১.৪", "১.৪", True, True),
    ("num-digit-script", "n", "১.৪", "1.4", False, False),
    ("num-digit-script", "t", "๒๕๖๗", "๒๕๖๗", True, True),
    ("num-digit-script", "t", "๒๕๖๗", "2567", False, False),
    ("num-sign", "t", "−5", "−5", True, True),
    ("num-sign", "t", "−5", "-5", True, True),
    ("num-sign", "t", "−5", "–5", True, True),
    ("num-sign", "t", "−5", "- 5", False, False),
    ("num-sign", "t", "−5", "5", False, False),
    ("num-sign", "t", "-5", "-5", True, True),
    ("num-sign", "t", "-5", "−5", True, True),
    ("num-sign", "t", "-5", "–5", True, True),
    ("num-sign", "t", "-5", "5", False, False),
    ("num-sign", "n", "-5", "-5", True, True),
    ("num-sign", "n", "-5", "−5", True, True),
    ("num-sign", "n", "-5", "–5", True, True),
    ("num-sign", "n", "-5", "5", False, False),
    ("num-sign", "n", "-5", "(5)", False, False),
    ("num-sign", "t", "–5", "–5", True, True),
    ("num-sign", "t", "–5", "-5", True, True),
    ("num-sign", "t", "–5", "−5", True, True),
    ("num-plus-minus", "t", "+5", "+5", True, True),
    ("num-plus-minus", "t", "+5", "5", False, False),
    ("num-plus-minus", "t", "+5", "＋5", True, True),
    ("num-plus-minus", "t", "±5", "±5", True, True),
    ("num-plus-minus", "t", "±5", "5", False, False),
    ("num-plus-minus", "t", "±5", "+/-5", False, False),
    ("num-plus-minus", "t", "±5", "+-5", False, False),
    ("num-accounting-parens", "t", "(1,234)", "(1,234)", True, True),
    ("num-accounting-parens", "t", "(1,234)", "-1,234", False, False),
    ("num-accounting-parens", "t", "(1,234)", "−1,234", False, False),
    ("num-accounting-parens", "t", "(1,234)", "1,234", False, True),
    ("num-accounting-parens", "n", "-1,234", "(1,234)", False, False),
    ("num-accounting-parens", "n", "-1,234", "-1,234", True, True),
    ("num-trailing-minus", "t", "5-", "5-", True, True),
    ("num-trailing-minus", "t", "5-", "-5", False, False),
    ("num-trailing-minus", "t", "5-", "5−", True, True),
    ("num-percent", "t", "5%", "5%", True, True),
    ("num-percent", "t", "5%", "5 %", True, True),
    ("num-percent", "t", "5%", "5\xa0%", True, True),
    ("num-percent", "t", "5%", "5\u202f%", True, True),
    ("num-percent", "t", "5%", "%5", False, False),
    ("num-percent", "t", "5%", "5 percent", False, False),
    ("num-percent", "t", "5%", "5 pct", False, False),
    ("num-percent", "t", "5 %", "5%", True, True),
    ("num-percent", "t", "5 %", "5 %", True, True),
    ("num-percent", "t", "5 %", "%5", False, False),
    ("num-percent-leading", "t", "%5", "%5", True, True),
    ("num-percent-leading", "t", "%5", "5%", False, False),
    ("num-percent-leading", "t", "%5", "% 5", True, True),
    ("num-percent-leading", "t", "%5", "5 %", False, False),
    ("num-percent", "n", "5%", "5%", True, True),
    ("num-percent", "n", "5%", "5 %", True, None),
    ("num-percent", "n", "5%", "%5", False, None),
    ("num-percent", "n", "5%", "5", False, True),
    ("num-percent", "n", "-4.8%", "-4.8 %", True, None),
    ("num-percent", "n", "-4.8%", "−4.8%", True, True),
    ("num-per-mille", "t", "5‰", "5‰", True, True),
    ("num-per-mille", "t", "5‰", "5 ‰", True, True),
    ("num-per-mille", "t", "5‰", "5%", False, False),
    ("num-per-mille", "t", "5‰", "0.5%", False, False),
    ("num-per-mille", "t", "5‰", "5‰", True, True),
    ("num-basis-points", "t", "5‱", "5‱", True, True),
    ("num-basis-points", "t", "5‱", "5‰", False, False),
    ("num-basis-points", "t", "5‱", "50‰", False, False),
    ("num-basis-points", "t", "50 bp", "50 bp", True, True),
    # Expected flip: no unit dictionary, see reader.md
    ("num-basis-points", "t", "50 bp", "50bp", False, False),  # a glued run joins the number
    ("num-basis-points", "t", "50 bp", "50 bps", False, False),
    ("num-basis-points", "t", "50 bp", "0.5%", False, False),
    ("num-currency-placement", "t", "€5", "€5", True, True),
    ("num-currency-placement", "t", "€5", "€ 5", True, True),
    ("num-currency-placement", "t", "€5", "5 €", True, True),
    ("num-currency-placement", "t", "€5", "5€", True, True),
    ("num-currency-placement", "t", "€5", "EUR 5", False, False),
    ("num-currency-placement", "t", "€5", "5 EUR", False, False),
    ("num-currency-placement", "t", "5,00 €", "5,00 €", True, True),
    ("num-currency-placement", "t", "5,00 €", "5,00€", True, True),
    ("num-currency-placement", "t", "5,00 €", "5,00\xa0€", True, True),
    ("num-currency-placement", "t", "5,00 €", "€5,00", True, True),
    ("num-currency-placement", "t", "5,00 €", "5,00 EUR", False, False),
    ("num-currency-placement", "t", "5,00 €", "5.00 €", False, False),
    ("num-currency-placement", "n", "5,00", "5,00 €", True, None),
    ("num-currency-placement", "n", "5,00", "€5,00", True, None),
    ("num-currency-placement", "n", "5,00", "5,00 EUR", True, None),
    ("num-currency-code", "t", "US$5", "US$5", True, True),
    ("num-currency-code", "t", "US$5", "$5", False, True),
    ("num-currency-code", "t", "US$5", "USD 5", False, False),
    ("num-currency-code", "t", "US$5", "US$ 5", True, True),
    ("num-currency-code", "t", "CHF 5.00", "CHF 5.00", True, True),
    ("num-currency-code", "t", "CHF 5.00", "CHF5.00", False, False),  # a spaced code is a word
    # Expected flip: no unit dictionary, see present-number.md
    ("num-currency-code", "t", "CHF 5.00", "5.00 CHF", False, False),
    ("num-currency-code", "t", "CHF 5.00", "Fr. 5.00", False, False),
    ("num-currency-code", "t", "CHF 5.00", "5.00", False, True),
    ("num-currency-code", "n", "5", "$5", True, False),
    ("num-currency-code", "n", "5", "5 $", True, None),
    ("num-currency-code", "n", "5", "US$5", True, None),
    ("num-currency-code", "n", "5", "CHF 5", True, None),
    ("num-currency-code", "n", "5", "5 CHF", True, None),
    ("num-scientific", "t", "1.2E-5", "1.2E-5", True, True),
    ("num-scientific", "t", "1.2E-5", "1.2e-5", False, False),
    ("num-scientific", "t", "1.2E-5", "1.2E−5", True, True),
    ("num-scientific", "t", "1.2E-5", "1.2×10⁻⁵", False, False),
    ("num-scientific", "t", "1.2E-5", "1.2×10^-5", False, False),
    ("num-scientific", "t", "1.2E-5", "1.2·10^-5", False, False),
    ("num-scientific", "t", "1.2E-5", "1.2 × 10<sup>-5</sup>", False, None),
    ("num-scientific", "t", "1.2E-5", "$1.2\\times10^{-5}$", False, False),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2×10⁻⁵", True, True),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2×10^-5", True, True),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2 × 10<sup>-5</sup>", True, None),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2E-5", False, False),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2x10-5", False, False),
    ("num-times-ten", "t", "1.2×10⁻⁵", "1.2·10⁻⁵", False, False),
    ("num-scientific", "n", "1.2E-5", "1.2E-5", True, None),
    ("num-scientific", "n", "1.2E-5", "1.2e-5", False, None),
    ("num-circled", "t", "①", "①", True, True),
    ("num-circled", "t", "①", "1", False, False),
    ("num-circled", "t", "①", "(1)", False, False),
    ("num-circled", "t", "1", "①", False, False),
    ("num-circled", "t", "1", "1", True, True),
    ("num-roman", "t", "Ⅻ", "Ⅻ", True, True),
    ("num-roman", "t", "Ⅻ", "XII", True, True),
    ("num-roman", "t", "Ⅻ", "xii", True, True),
    ("num-roman", "t", "Ⅻ", "ⅻ", True, True),
    ("num-roman", "t", "XII", "XII", True, True),
    ("num-roman", "t", "XII", "Ⅻ", True, True),
    ("num-roman", "t", "XII", "xii", True, True),
    ("num-roman", "t", "ⅷ", "ⅷ", True, True),
    ("num-roman", "t", "ⅷ", "viii", True, True),
    ("num-roman", "t", "ⅷ", "VIII", True, True),
    ("num-raised-lowered", "t", "m²", "m²", True, True),
    ("num-raised-lowered", "t", "m²", "m<sup>2</sup>", True, None),
    ("num-raised-lowered", "t", "m²", "m2", True, True),
    ("num-raised-lowered", "t", "m²", "m^2", True, True),
    ("num-raised-lowered", "t", "m²", "m 2", False, False),
    ("num-raised-lowered", "t", "10⁻³", "10⁻³", True, True),
    ("num-raised-lowered", "t", "10⁻³", "10<sup>-3</sup>", True, None),
    ("num-raised-lowered", "t", "10⁻³", "10^-3", True, True),
    ("num-raised-lowered", "t", "10⁻³", "10-3", True, True),
    ("num-raised-lowered", "t", "H₂O", "H₂O", True, True),
    ("num-raised-lowered", "t", "H₂O", "H<sub>2</sub>O", True, None),
    ("num-raised-lowered", "t", "H₂O", "H2O", True, True),
    ("num-vulgar-fraction", "t", "½", "½", True, True),
    ("num-vulgar-fraction", "t", "½", "1/2", True, True),
    ("num-vulgar-fraction", "t", "½", "1⁄2", True, True),
    ("num-vulgar-fraction", "t", "½", "$\\frac{1}{2}$", True, True),
    ("num-vulgar-fraction", "t", "½", "\\frac{1}{2}", True, True),  # (a bare line of LaTeX is display maths)
    ("num-vulgar-fraction", "t", "½", "0.5", False, False),
    ("num-vulgar-fraction", "t", "½", "1 / 2", False, False),
    ("num-vulgar-fraction", "t", "1/2", "½", True, True),
    ("num-vulgar-fraction", "t", "1/2", "1/2", True, True),
    ("num-vulgar-fraction", "t", "1/2", "1⁄2", True, True),
    ("num-vulgar-fraction", "t", "1/2", "$\\frac{1}{2}$", True, True),
    ("num-vulgar-fraction", "t", "¾", "¾", True, True),
    ("num-vulgar-fraction", "t", "¾", "3/4", True, True),
    ("num-vulgar-fraction", "t", "¾", "$\\frac{3}{4}$", True, True),
    ("num-mixed-fraction", "t", "1½", "1½", True, True),
    ("num-mixed-fraction", "t", "1½", "1 ½", True, True),
    ("num-mixed-fraction", "t", "1½", "1 1/2", True, True),
    ("num-mixed-fraction", "t", "1½", "1+1/2", False, False),
    ("num-mixed-fraction", "t", "1½", "3/2", False, False),
    ("num-mixed-fraction", "t", "1½", "11/2", False, False),
    ("num-mixed-fraction", "t", "1 ½", "1½", True, True),
    ("num-mixed-fraction", "t", "1 ½", "1 1/2", True, True),
    ("num-mixed-fraction", "t", "1 ½", "1 ½", True, True),
    ("num-mixed-fraction", "n", "1½", "1½", True, None),
    ("num-mixed-fraction", "n", "1½", "1 ½", True, None),
    ("num-cjk-numerals", "t", "二〇二四年", "二〇二四年", True, True),
    ("num-cjk-numerals", "t", "二〇二四年", "2024年", False, False),
    ("num-cjk-numerals", "t", "二〇二四年", "二零二四年", False, False),
    ("num-cjk-magnitude", "t", "1.5万", "1.5万", True, True),
    ("num-cjk-magnitude", "t", "1.5万", "15000", False, False),
    ("num-cjk-magnitude", "t", "1.5万", "1.5萬", False, False),
    ("num-cjk-magnitude", "t", "1.5万", "1,5万", False, False),
    ("num-cjk-magnitude", "t", "3億円", "3億円", True, True),
    ("num-cjk-magnitude", "t", "3億円", "3亿円", False, False),
    ("num-cjk-magnitude", "t", "3億円", "300000000円", False, False),
    ("num-cjk-magnitude", "t", "3億円", "3 億円", False, False),  # the blank before a magnitude costs an edit
    ("num-cjk-numerals", "t", "拾", "拾", True, True),
    ("num-cjk-numerals", "t", "拾", "十", False, False),
    ("num-ordinal", "t", "1st", "1st", True, True),
    ("num-ordinal", "t", "1st", "1<sup>st</sup>", True, None),
    # Expected flip: a 1-3 letter run after a number keeps its case
    ("num-ordinal", "t", "1st", "1ST", False, False),
    # Expected flip: no unit dictionary, see reader.md
    ("num-ordinal", "t", "1st", "1 st", False, False),
    ("num-ordinal", "t", "1st", "first", False, False),
    ("num-ordinal", "t", "1er", "1er", True, True),
    ("num-ordinal", "t", "1er", "1<sup>er</sup>", True, None),
    # Expected flip: no unit dictionary, see reader.md
    ("num-ordinal", "t", "1er", "1 er", False, False),
    ("num-ordinal", "t", "1.º", "1.º", True, True),
    ("num-ordinal", "t", "1.º", "1º", False, False),
    ("num-ordinal", "t", "1.º", "1.°", False, False),
    ("num-ordinal", "t", "1.º", "1°", False, False),
    ("num-ordinal", "t", "1-й", "1-й", True, True),
    ("num-ordinal", "t", "1-й", "1й", False, False),
    ("num-ordinal", "t", "1-й", "1 й", False, False),
    ("num-ordinal-dot", "t", "1. Mai", "1. Mai", True, True),
    ("num-ordinal-dot", "t", "1. Mai", "1 Mai", False, False),
    ("num-ordinal-dot", "t", "am 1. Mai", "am 1.Mai", True, True),
    ("num-range", "t", "5–10", "5–10", True, True),
    ("num-range", "t", "5–10", "5-10", True, True),
    ("num-range", "t", "5–10", "5 – 10", True, True),
    ("num-range", "t", "5–10", "5—10", True, True),
    ("num-range", "t", "5–10", "5 to 10", False, False),
    ("num-range", "t", "5–10", "5−10", True, True),
    ("num-range", "t", "5-10", "5-10", True, True),
    ("num-range", "t", "5-10", "5–10", True, True),
    ("num-range", "t", "5-10", "5 - 10", True, True),
    ("num-range", "t", "5~10", "5~10", True, True),
    ("num-range", "t", "5~10", "5〜10", False, False),
    ("num-range", "t", "5~10", "5～10", True, True),
    ("num-range", "t", "5~10", "5–10", False, False),
    ("num-range", "t", "5~10", "5 ~ 10", True, True),
    ("num-range", "t", "5〜10", "5〜10", True, True),
    ("num-range", "t", "5〜10", "5~10", False, False),
    ("num-range", "t", "5〜10", "5～10", False, False),
    ("num-approx", "t", "~5", "~5", True, True),
    ("num-approx", "t", "~5", "≈5", False, False),
    ("num-approx", "t", "~5", "∼5", True, True),
    ("num-approx", "t", "~5", "ca. 5", False, False),
    ("num-approx", "t", "~5", "approx. 5", False, False),
    ("num-approx", "t", "~5", "5", False, True),
    ("num-approx", "t", "≈5", "≈5", True, True),
    ("num-approx", "t", "≈5", "~5", False, False),
    ("num-approx", "t", "≈5", "≈ 5", True, True),
    ("num-time-ratio", "t", "12:30", "12:30", True, True),
    ("num-time-ratio", "t", "12:30", "12.30", False, False),
    ("num-time-ratio", "t", "12:30", "12:30:00", True, False),
    ("num-time-ratio", "t", "12:30", "12h30", False, False),
    ("num-time-ratio", "t", "12:30", "12 : 30", False, False),
    ("num-time-ratio", "t", "12:30", "12.30 Uhr", False, False),
    ("num-time-ratio", "t", "12:30", "12:30 PM", True, False),
    ("num-time-ratio", "n", "12:30", "12:30", True, None),
    ("num-time-ratio", "n", "12:30", "12.30", False, False),
    ("num-time-ratio", "t", "1:2", "1:2", True, True),
    ("num-time-ratio", "t", "1:2", "1 : 2", False, False),
    ("num-time-ratio", "t", "1:2", "1/2", False, False),
    ("num-time-ratio", "t", "1:2", "1∶2", False, False),
    ("num-time-ratio", "t", "1:2", "1:2.", True, False),
    ("num-duration", "t", "1.5h", "1.5h", True, True),
    ("num-duration", "t", "1.5h", "1.5 h", False, False),
    ("num-duration", "t", "1.5h", "1,5h", False, False),
    ("num-duration", "t", "1.5h", "1h30", False, False),
    ("num-unit-glue", "t", "5 kg", "5kg", False, False),  # glued, `kg` joins the number
    ("num-unit-glue", "t", "5 kg", "5 kg", True, True),
    ("num-unit-glue", "t", "5 kg", "5\xa0kg", True, True),
    # a spaced unit is an ordinary word: its case folds at Words
    ("num-unit-glue", "t", "5 kg", "5 KG", True, True),
    ("num-date", "t", "12/31/2020", "12/31/2020", True, True),
    ("num-date", "t", "12/31/2020", "12-31-2020", False, False),
    ("num-date", "t", "12/31/2020", "31/12/2020", False, False),
    ("num-date", "t", "12/31/2020", "2020-12-31", False, False),
    ("num-digit-run", "t", "1234567", "1234567", True, True),
    ("num-digit-run", "t", "1234567", "1 234 567", False, False),
    ("num-digit-run", "t", "1234567", "1,234,567", False, False),
    ("num-digit-run", "t", "1234567", "1.234.567", False, False),
    ("num-digit-run", "n", "821501", "821501", True, True),
    ("num-digit-run", "n", "821501", "821 501", False, False),
]

# gold -> whether the loader takes it as a `number` argument (one canonical written number, `numbers.number`)
LOADER = {
    "1,234.56": True,
    "1.234,56": True,
    "1\xa0234,56": False,
    "1 234,56": False,
    "1'234.56": False,
    "1’234.56": False,
    "1,23,456": False,
    "12,5": False,
    "0,250": True,
    "١٬٢٣٤٫٥٦": False,
    "١٢٣": True,
    "۱۲۳": True,
    "１２３": True,
    "123": True,
    "१०.५": True,
    "២០១៤": True,
    "১.৪": True,
    "๒๕๖๗": True,
    "−5": True,
    "-5": True,
    "–5": True,
    "+5": False,
    "±5": False,
    "(1,234)": True,
    "-1,234": True,
    "5-": False,
    "5%": True,
    "5 %": False,
    "%5": False,
    "-4.8%": True,
    "5‰": False,
    "5‱": False,
    "50 bp": False,
    "€5": True,
    "5,00 €": False,
    "5,00": False,
    "US$5": False,
    "CHF 5.00": False,
    "5": True,
    "1.2E-5": False,
    "1.2×10⁻⁵": False,
    "①": False,
    "1": True,
    "Ⅻ": False,
    "XII": False,
    "ⅷ": False,
    "m²": False,
    "10⁻³": False,
    "H₂O": False,
    "½": False,
    "1/2": False,
    "¾": False,
    "1½": False,
    "1 ½": False,
    "二〇二四年": False,
    "1.5万": False,
    "3億円": False,
    "拾": False,
    "1st": False,
    "1er": False,
    "1.º": False,
    "1-й": False,
    "1. Mai": False,
    "am 1. Mai": False,
    "5–10": False,
    "5-10": False,
    "5~10": False,
    "5〜10": False,
    "~5": False,
    "≈5": False,
    "12:30": False,
    "1:2": False,
    "1.5h": False,
    "5 kg": False,
    "12/31/2020": False,
    "1234567": True,
    "821501": True,
}


DOC_RULES = set(re.findall(r"^\| `(num-[a-z-]+)` \|", DOC.read_text(encoding="utf-8"), re.M))


@pytest.mark.parametrize("rule, kind, gold, text, forward, reverse", ROWS)
def test_a_class_row_gives_its_verdict_in_the_direction_written(rule, kind, gold, text, forward, reverse):
    assert verdict(kind, gold, text) is forward, (rule, gold, text)


@pytest.mark.parametrize("rule, kind, gold, text, forward, reverse", [r for r in ROWS if r[5] is not None])
def test_a_class_row_gives_its_verdict_in_the_other_direction(rule, kind, gold, text, forward, reverse):
    assert verdict(kind, text, gold) is reverse, (rule, text, gold)


@pytest.mark.parametrize("gold, accepted", sorted(LOADER.items()))
def test_the_loader_takes_a_gold_as_a_number_argument_as_documented(gold, accepted):
    assert (numbers.number(gold) is not None) is accepted, gold


@pytest.mark.parametrize(
    "rule, kind, gold, text, forward, reverse", [r for r in ROWS if r[1] == "t" and LOADER[r[2]]]
)
def test_a_number_claim_and_a_text_claim_of_one_gold_give_one_verdict(
    rule, kind, gold, text, forward, reverse
):
    """reader.md: the number path and the text path give one verdict on one claim."""
    assert number(gold, page(text)) is forward, (rule, gold, text)


def test_every_row_names_a_documented_rule_and_every_documented_rule_has_a_row():
    used = {r[0] for r in ROWS}
    assert used <= DOC_RULES, f"rows name rules the doc does not: {sorted(used - DOC_RULES)}"
    assert DOC_RULES - used - {"num-comma-glyphs"} == set(), (
        f"documented rules no row pins: {sorted(DOC_RULES - used)}"
    )


# The comma glyphs: every glyph x digits after it (finding 16). `1,234` has the glyph for its comma.
FOLDING = {
    "，": (1, 2, 3, 4),
    "﹐": (1, 2, 3, 4),
    "、": (),
    "､": (),
    "﹑": (),
}  # glyph -> counts that fold; the ideographic commas are their own marks (a law of laws.md)
COUNTS = (1, 2, 3, 4)


def _digits(n: int) -> str:
    return "1234"[:n]


@pytest.mark.parametrize("glyph", sorted(FOLDING))
@pytest.mark.parametrize("count", COUNTS)
def test_a_comma_glyph_between_digits_is_the_comma_where_the_rule_says_and_nowhere_else(glyph, count):
    """`num-comma-glyphs`: both directions, as a text claim and as a number claim; the full-width comma is
    the ASCII comma for any count, and an ideographic comma is its own mark for every count."""
    ascii_form, glyph_form = f"1,{_digits(count)}", f"1{glyph}{_digits(count)}"
    folds = count in FOLDING[glyph]
    assert present(ascii_form, para(glyph_form)) is folds, (glyph, count)
    assert present(glyph_form, para(ascii_form)) is folds, (glyph, count)


@pytest.mark.parametrize("stop", ["。", "｡"])
@pytest.mark.parametrize("count", COUNTS)
def test_the_ideographic_full_stop_between_digits_is_its_own_mark_for_any_count(stop, count):
    """Proposition: Script punctuation equals its Latin counterpart at folded and differs at cased; between
    two
    digits it is the number's and never folds."""
    ascii_form, glyph_form = f"1.{_digits(count)}", f"1{stop}{_digits(count)}"
    assert not present(ascii_form, para(glyph_form)) and not present(glyph_form, para(ascii_form))


@pytest.mark.parametrize("glyph", ["、", "､", "﹑"])
def test_an_ideographic_comma_is_its_own_mark_when_a_blank_or_a_letter_stands_beside_it(glyph):
    assert not present("1,123", para(f"1 {glyph}123")), glyph
    # beside a letter it is a mark of its own script: it equals the Latin comma at Words
    assert present("a,123", para(f"a{glyph}123")), glyph


@pytest.mark.parametrize("glyph", sorted(FOLDING))
def test_a_number_claim_with_a_comma_takes_the_full_width_comma_and_no_ideographic_one(glyph):
    assert bool(number("1,234", para(f"1{glyph}234"))) is bool(FOLDING[glyph]), glyph


def test_a_native_digit_number_matches_its_own_spelling_and_neither_ASCII_nor_another_script():
    """P11 (M438, M439 style): the number claim is matched by spelling, never by value (`int("٣")` is 3)."""
    scripts = {
        "arabic-indic": "٠١٢٣٤٥٦٧٨٩",
        "persian": "۰۱۲۳۴۵۶۷۸۹",
        "devanagari": "०१२३४५६७८९",
        "bengali": "০১২৩৪৫৬৭৮৯",
        "khmer": "០១២៣៤៥៦៧៨៩",
        "kannada": "೦೧೨೩೪೫೬೭೮೯",
        "thai": "๐๑๒๓๔๕๖๗๘๙",
        "ascii": "0123456789",
    }
    for name, digits in scripts.items():
        claim = digits[1] + digits[2] + digits[3]
        with witness_check(locals()):
            assert numbers.number(claim) is not None and numbers.number(claim).core == claim, name
        with witness_check(locals()):
            assert number(claim, para(claim)), name
        for other, odigits in scripts.items():
            if other != name:
                with witness_check(locals()):
                    assert not number(claim, para(odigits[1] + odigits[2] + odigits[3])), (name, other)
