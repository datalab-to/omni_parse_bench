"""Hypothesis strategies the properties share: filler words and the marks a page prints around its text."""

from hypothesis import strategies as st

# Filler no test asks for, and the marks a page prints around its text. Note: no bare "$": two of them
# around LaTeX-like text ("$ _ P < 0.05 $") read as math, as an OCR model's spaced "$ x_1 $" must.
WORD = st.sampled_from(["lorem", "ipsum", "dolor", "amet", "sed", "ut", "Vel", "QUIS", "A7", "x9"])
MARKS = [
    "$5.00",
    "$1,000",
    "US$5",
    "%",
    "____",
    "_",
    "x_1",
    "[1]",
    "...",
    "•",
    "—",
    "-",
    "(",
    ")",
    "e.g.",
    "1,000",
    "12",
    "0.5",
    "&",
    "<",
    "¹",
    "ﬁ",
    " ",
]
MARK = st.sampled_from(MARKS)

DIGIT_SCRIPTS = {
    "ascii": "0123456789",
    "arabic_indic": "٠١٢٣٤٥٦٧٨٩",
    "persian": "۰۱۲۳۴۵۶۷۸۹",
    "devanagari": "०१२३४५६७८९",
    "thai": "๐๑๒๓४५६७८९",
}
