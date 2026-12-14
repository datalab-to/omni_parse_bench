"""The symbol classes of the scorer, each defined once: pure data, imported everywhere (docs/design.md: one
reader,
one fold; docs/scoring/principles.md P2, P21). A class is a string of its members; a regex that spells a class
is
built from the constant (`f"[{re.escape(SIGNS)}]"`), never typed again. The source lint rule `class-home`
(`tests/support/principles_lint.py`) fails a literal outside this module that spells two members of one class.

Each constant cites the doc line that lists its members: `# docs/scoring/<file>.md:<line>: "<quoted text>"`;
`tests/metamorphic/test_one_class_table.py` reads those citations and fails when a cited line no longer holds
its
quote or a member the doc lists is missing here.
"""

import unicodedata

# ------------------------------------------------------------------------------------------------- signs
# docs/scoring/present-number.md:222: "A minus sign (`-`, `−`, `－`, `﹣`)"
MINUS_SIGNS = "-\u2212\uff0d\ufe63"
# docs/scoring/present-number.md:223: "`±5`, `∓5` and `+5` are read as spelled (a full-width `＋` is `+`, and
# `∓` is its own value like `±`)"
PLUS_SIGNS = "+\uff0b"
# docs/scoring/present-number.md:223: "`±5`, `∓5` and `+5` are read as spelled (a full-width `＋` is `+`, and
# `∓` is its own value like `±`)"
PLUS_MINUS_SIGNS = "\u00b1\u2213"
# docs/scoring/reader.md:104: "a sign belongs to it when it stands right before the digits"
ARITHMETIC_SIGNS = PLUS_SIGNS + MINUS_SIGNS
# docs/scoring/chain.md:224: "are `+ ＋ − － ﹣`"
RAISED_EXPONENT_SIGNS = "+\uff0b\u2212\uff0d\ufe63"
# docs/scoring/reader.md:104: "a sign belongs to it when it stands right before the digits"
SIGNS = MINUS_SIGNS + PLUS_SIGNS + PLUS_MINUS_SIGNS
# docs/scoring/reader.md:224: "raised signs `⁺` `⁻`"
SIGN_SCRIPT_FORMS: dict[str, tuple[str, str]] = {
    "-": ("\u207b", "\u208b"),
    "+": ("\u207a", "\u208a"),
}
# docs/scoring/reader.md:224: "raised signs `⁺` `⁻`"
SCRIPT_SIGN_MAP: dict[str, str] = {
    glyph: base for base, forms in SIGN_SCRIPT_FORMS.items() for glyph in forms
}
# docs/scoring/reader.md:224: "raised signs `⁺` `⁻`"
SUPERSCRIPT_SIGNS = "\u207a\u207b"
# docs/scoring/format.md:108: "a Unicode superscript or subscript glyph (`²`, `₂`,"
SUPERSCRIPT_DIGITS = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
# docs/scoring/format.md:108: "a Unicode superscript or subscript glyph (`²`, `₂`,"
SUBSCRIPT_DIGITS = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
# docs/scoring/reader.md:224: "`⁼`, `⁽`, `⁾`, `ⁱ`, `ⁿ`"
SUPERSCRIPT_OTHERS = "\u207c\u207d\u207e\u2071\u207f"
# docs/scoring/present-latex.md:104: "superscripts or subscripts is read as the LaTeX it writes"
SUBSCRIPT_OTHERS = (
    "\u208c\u208d\u208e\u2090\u2091\u2092\u2093\u2094\u2095\u2096\u2097\u2098\u2099\u209a\u209b\u209c"
)

# ------------------------------------------------------------------------------------------------- dashes
# docs/scoring/chain.md:113: "the dash family `- ‐ ‑ ‒ – — ― −`"
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015"
# docs/scoring/chain.md:113: "the dash family `- ‐ ‑ ‒ – — ― −`"
DASH_FAMILY = "-" + DASHES + "\u2212"
# docs/scoring/reader.md:17: "A hyphen (`-`, U+2010, U+2011)"
HYPHENS = "-\u2010\u2011"
# docs/scoring/list_markers.md:54: "the wrap hyphens at a line break are `-`, `‐`, `‑`, `‒`, `–`, `—`, soft
# hyphen, `﹣`, `－`"
WRAP_HYPHENS = "-\u2010\u2011\u2012\u2013\u2014\u00ad\ufe63\uff0d"
# docs/scoring/reader.md:48: "a hyphen or apostrophe between two letters is not one: it stays in the word"
WORD_INNER_MARKS = "-\u2010\u2011'\u2019\u02bc"
# docs/scoring/chain.md:128: "separators (`-`, `,`, `.`, `:`, `;`, `、`"
DIGIT_RUN_SEPARATORS = "-,.:;\u2010\u2011\u3001"
LIST_SEPARATORS = ",:;\u3001"
# docs/scoring/chain.md:213: "Edge signs at a word boundary are `- : ‐ ‑`."
EDGE_SIGNS = "-:\u2010\u2011"
# docs/scoring/chain.md:214: "Code separators inside an identifier or code run are `- / . , : ; _ ‐ ‑`."
CODE_SEPARATORS = "-/.,:;_\u2010\u2011"
# docs/scoring/chain.md:217: "Code punctuation inside a quantity code token is `- · / _`."
CODE_PUNCT = "-\u00b7/_"
# docs/scoring/chain.md:223: "Footnote-list range dashes are `- –`"
RANGE_DASHES = "-\u2013"

# ------------------------------------------------------------------------------------------ leader glyphs
# docs/scoring/chain.md:113: "dots, the middle dot `·`, or the dash family"
ELLIPSIS = "\u2026"
LEADER_DOTS = ".\u00b7\u3002"
# docs/scoring/chain.md:223: "plain leader/placeholder dots are `. ·`"
PLAIN_DOTS = ".\u00b7"

# --------------------------------------------------------------------------- decimal points and raised dots
# docs/scoring/reader.md:139: "A decimal point in decimal position is any of `.`, `．`, `·`, `∙`, `・`, `･`"
DECIMAL_POINTS = ".\uff0e\u00b7\u2219\u30fb\uff65"
# docs/scoring/reader.md:139: "any of `.`, `．`, `·`, `∙`, `・`, `･`, a leading one too"
RAISED_DOTS = "\u00b7\u2219\u30fb\uff65"
# docs/scoring/reader.md:139: "A decimal point in decimal position is any of `.`, `．`, `·`, `∙`, `・`, `･`"
FOLD_DECIMAL_MIDDOTS = "\u00b7\u2219"
# docs/scoring/chain.md:225: "Digit marks between two digits in a quantity are `. ． · ∙ , '`."
DIGIT_MARKS = ".\uff0e\u00b7\u2219,'"
# docs/scoring/reader.md:141: "`⋅` and `•` are not decimal points."
NOT_DECIMAL_POINTS = "\u22c5\u2022"
# docs/scoring/reader.md:124: "with thousands marks (`,`, `.`"
GROUP_MARKS = ",."
# docs/scoring/present-number.md:216: "The Swiss group mark `'` and `’` are one mark"
APOSTROPHE_GROUP_MARKS = "'\u2019"
# docs/scoring/reader.md:191: "`×` or `/` (`125 ng/mL`, `250 kb/s`, `0.25 m²`, `0.010 mol·kg⁻¹`)"
UNIT_DOTS = "\u00b7\u2219\u22c5"
# docs/scoring/reader.md:191: "`×` or `/` (`125 ng/mL`, `250 kb/s`, `0.25 m²`, `0.010 mol·kg⁻¹`)"
UNIT_PRODUCT_SIGNS = UNIT_DOTS + "\u00d7/"
# docs/scoring/chain.md:223: "unit slash/dot separators are `/ ·`"
UNIT_SLASH_DOT = "/\u00b7"
# docs/scoring/present-number.md:250: "An ideographic comma `、`, a half-width `､` and a small ideographic
# comma `﹑`"
IDEOGRAPHIC_COMMAS = "\u3001\uff64\ufe51"
# docs/scoring/reader.md:150: "An ideographic or half-width full stop between two digits (`12。34`)"
IDEOGRAPHIC_FULL_STOPS = "\u3002\uff61"
# docs/scoring/reader.md:293: "CJK clause punctuation kept outside the width fold is `， ． ： ； ！ ？`."
CJK_CLAUSE_PUNCT = "\uff0c\uff0e\uff1a\uff1b\uff01\uff1f"
# docs/scoring/reader.md:294: "CJK separators that bound a run are `– — ， 。 ； ： ！ ？ 、 （ ） ［ ］ ｛ ｝
# 【 】 「 」 『 』 〈 〉 《 》`."
CJK_SEPARATORS = (
    "\u2013\u2014\uff0c\u3002\uff1b\uff1a\uff01\uff1f\u3001\uff08\uff09\uff3b\uff3d\uff5b\uff5d\u3010\u3011"
    "\u300c\u300d\u300e\u300f\u3008\u3009\u300a\u300b"
)
# docs/scoring/reader.md:295: "CJK middle dots folded to middle dot are `ㆍ ・ ･ ‧`."
CJK_MIDDLE_DOTS = "\u318d\u30fb\uff65\u2027"
# docs/scoring/reader.md:296: "Full-width closing brackets are `） ］ ｝`."
ASCII_CLOSERS = ")]}"
FULLWIDTH_CLOSERS = "\uff09\uff3d\uff5d"
# docs/scoring/chain.md:216: "Multiplication-letter marks between operands are `x`, `X`, `×`, `х`, `Х`."
TIMES_LETTERS = "xX\u00d7\u0445\u0425"
# docs/scoring/reader.md:297: "Spacing accents combined onto a preceding letter are `´ ¨ ˜ ˆ ˚ ¸ ˘ ˇ ˙ ˝`."
SPACING_ACCENTS = "\u00b4\u00a8\u02dc\u02c6\u02da\u00b8\u02d8\u02c7\u02d9\u02dd"

# ----------------------------------------------------------------------------- group spaces and thin spaces
# docs/scoring/reader.md:108: "a thin space between two digits"
THIN_SPACES = "\u2009\u202f"
# docs/scoring/present-number.md:215: "A space, a no-break space, a thin space and a narrow no-break space are
# one group mark"
GROUP_SPACES = " \u00a0\u2009\u202f"
# docs/scoring/present-number.md:215: "a no-break space, a thin space and a narrow no-break space"
NON_ASCII_GROUP_SPACES = "\u00a0\u2009\u202f"
# docs/scoring/chain.md:223: "plain spaces are a space and a no-break space"
PLAIN_SPACES = " \u00a0"

# ------------------------------------------------------------------------------------------ quotes
# docs/scoring/chain.md:169: "single quotes ``‘ ’ ‚ ‛ ʼ ` ´ ′ ꞌ Ꞌ ˈ``, double quotes `“ ” „ ‟ « »`, ASCII `'`
# `"` and angle quote `›`"
SINGLE_QUOTES = "\u2018\u2019\u201a\u201b\u02bc`\u00b4\u2032\ua78c\ua78b\u02c8"
# docs/scoring/chain.md:169: "single quotes ``‘ ’ ‚ ‛ ʼ ` ´ ′ ꞌ Ꞌ ˈ``, double quotes `“ ” „ ‟ « »`, ASCII `'`
# `"` and angle quote `›`"
DOUBLE_QUOTES = "\u201c\u201d\u201e\u201f\u00ab\u00bb"
# docs/scoring/chain.md:169: "single quotes ``‘ ’ ‚ ‛ ʼ ` ´ ′ ꞌ Ꞌ ˈ``, double quotes `“ ” „ ‟ « »`, ASCII `'`
# `"` and angle quote `›`"
QUOTES = "\"'" + SINGLE_QUOTES + DOUBLE_QUOTES + "\u203a"
# docs/scoring/chain.md:222: "Closing quotes before a raised footnote mark are `" ' ” ’ » › “`."
CLOSING_QUOTES = "\"'\u201d\u2019\u00bb\u203a\u201c"
# docs/scoring/present-latex.md:92: "Unicode prime marks ′"
MATH_PRIMES = "'\u2032"
# docs/scoring/reader.md:105: "space, an opening bracket, `=`, an operator or a CJK character"
SIGN_BEFORE = "([{<=:;,/*\u00d7\u00f7^|&~\"'\u201c\u2018\u00ab\u00bf\u00a1"
# docs/scoring/chain.md:215: "Openers before a signed number are `( [ { , ; : = （ ： ； ，`."
SIGN_BEFORE_OPENERS = "([{,;:=\uff08\uff1a\uff1b\uff0c"
ASCII_OPENERS = "([{"

# ------------------------------------------------------------------------------------------ bullets
# docs/scoring/reader.md:211: "A bullet glyph (`•`, `‣`, `◦`, `▪`, `▶`, `∙`, `●`)"
BULLETS = "\u2022\u2023\u25e6\u25aa\u25b6\u2219\u25cf"
# docs/scoring/list_markers.md:54: "The markdown unordered list markers are `-`, `+`, `*`"
MARKDOWN_LIST_MARKERS = "-+*"

# --------------------------------------------------------------------------------------- footnote marks
# docs/scoring/reader.md:51: "a `<sup>` of 1 to 3 digits or `* † ‡ § ¶`"
FOOTNOTE_MARKS = "*\u2020\u2021\u00a7\u00b6"
# docs/scoring/chain.md:224: "inline dagger symbols whose leading space is free are `† ‡ § ¶`."
DAGGERS = "\u2020\u2021\u00a7\u00b6"


# docs/scoring/reader.md:51: "`#` is not a footnote mark anywhere"
NOT_FOOTNOTE_MARKS = "#"


def is_raised_non_mark_symbols(text: str) -> bool:
    """Whether a raised run's text is made only of `NOT_FOOTNOTE_MARKS` (`#`):
    `docs/scoring/reader.md:51` — never a free footnote mark."""
    s = text.strip()
    return bool(s) and all(ch in NOT_FOOTNOTE_MARKS for ch in s)


# ------------------------------------------------------------------- currency and percent signs
# docs/scoring/reader.md:124: "a currency sign (`$ € £ ¥ ￥ ￡ ￠ ＄ ￦`)"
CURRENCY_SIGNS = "$\u20ac\u00a3\u00a5\uffe5\uffe1\uffe0\uff04\uffe6"
# docs/scoring/present-number.md:226: "A percent sign (`%`, `％`)"
PERCENT_SIGNS = "%\uff05"
# docs/scoring/present-number.md:228: "A per mille sign (`‰`)"
PER_MILLE = "\u2030"
# docs/scoring/present-number.md:229: "A per ten thousand sign (`‱`)"
PER_TEN_THOUSAND = "\u2031"

# ------------------------------------------------------------------------------------------ operators
# docs/scoring/chain.md:140: "the other operator signs `× ÷ · ≤ ≥ ≠ ≈` anywhere"
OPERATOR_SIGNS = "\u00d7\u00f7\u00b7\u2264\u2265\u2260\u2248"
# docs/scoring/chain.md:140: "and for `=` `<` `>` between two numbers"
COMPARISON_SIGNS = "=<>"
# docs/scoring/present-latex.md:137: "Equation binary operators are `+ ＋ - − － ﹣ ± ∓ · × ÷ * / ∘`"
MATH_BINARY_OPERATORS = SIGNS + "\u00b7\u00d7\u00f7*/\u2218"
# docs/scoring/chain.md:140: "The operators across the scorer are `= < > ≤ ≥ ≠ ≈ ∼ ≃ ≅ ≡ ∝ ≪ ≫ ∈ ∉ ∋ ⊂ ⊆ ⊃ ⊇ +
# ＋ - − － ﹣ ± ∓ · × ÷ * / ^ ∘ ∪ ∩ ∧ ∨ ⊕ ⊗`."
OPERATORS = (
    COMPARISON_SIGNS
    + "\u2264\u2265\u2260\u2248\u223c\u2243\u2245\u2261\u221d\u226a\u226b"
    + "\u2208\u2209\u220b\u2282\u2286\u2283\u2287"
    + MATH_BINARY_OPERATORS
    + "^\u222a\u2229\u2227\u2228\u2295\u2297"
)
# docs/scoring/chain.md:218: "Exponent operators before a raised digit are `+ − = < > × ÷ ≤ ≥`"
# Role: unconditional exponent operators (ASCII hyphen-minus is guarded separately for surrounding spaces).
EXPONENT_OPERATORS = "+\u2212=<>\u00d7\u00f7\u2264\u2265"
# docs/scoring/chain.md:219: "Inline math marks in a text claim are `\ ^ _ = < > + ± × · −`"
# Role: LaTeX command/script syntax and math symbols (excludes ASCII hyphen-minus and slash).
MATH_MARK_CHARS = "\\^_=<>+\u00b1\u00d7\u00b7\u2212"
# docs/scoring/chain.md:219: "plain-math span operators are `± ∓ × ÷ ≤ ≥ ≠ ≈ < > = + − -`"
# Role: inline operator+number math spans (excludes slash so fractions stay math spans; padded formula spans
# add slash).
PLAIN_MATH_OPS = "\u00b1\u2213\u00d7\u00f7\u2264\u2265\u2260\u2248<>=+\u2212-"
# docs/scoring/chain.md:220: "Formula core operators are `= < > ≤ ≥ ≠ ≈ ± ∓`"
# Role: non-price formula operators needing no digit operands.
FORMULA_CORE_OPERATORS = COMPARISON_SIGNS + "\u2264\u2265\u2260\u2248" + PLUS_MINUS_SIGNS
# docs/scoring/chain.md:220: "multiply/divide signs are `× ÷`"
# Role: binary arithmetic signs requiring digit operands in padded formula detection.
MULTIPLY_DIVIDE = "\u00d7\u00f7"
# docs/scoring/chain.md:221: "Gold lint math operators are `= < > ≤ ≥ ± ∓ × ÷ − + / ^ ≈ ≠`"
# Role: count-only w-order-math-edge lint warning (excludes ASCII hyphen-minus so hyphenated words in parens
# do not warn).
GOLD_MATH_OPERATORS = "=<>\u2264\u2265\u00b1\u2213\u00d7\u00f7\u2212+/^\u2248\u2260"

# --------------------------------------------------------------------------------------- checkboxes
# docs/scoring/present-text.md:938: "checked boxes `☑ ☒ 🗹 ■ ◼ ⬛ ▣ ● ◉`"
CHECKED_GLYPHS = "\u2611\u2612\U0001f5f9\u25a0\u25fc\u2b1b\u25a3\u25cf\u25c9"
# docs/scoring/present-text.md:938: "ticks `✓ ✔ ✅`"
TICK_GLYPHS = "\u2713\u2714\u2705"
# docs/scoring/present-text.md:938: "crosses `✗ ✘ ✕ ✖ ☓ ❌`"
CROSS_GLYPHS = "\u2717\u2718\u2715\u2716\u2613\u274c"
# docs/scoring/present-text.md:938: "checked boxes `☑ ☒ 🗹 ■ ◼ ⬛ ▣ ● ◉`, ticks `✓ ✔ ✅`,
# crosses `✗ ✘ ✕ ✖ ☓ ❌`"
CHECKED_BOXES = CHECKED_GLYPHS + TICK_GLYPHS + CROSS_GLYPHS
# docs/scoring/present-text.md:938: "unchecked boxes `☐ □ ▢ ◻ ❏ ❑ ❒ ⬜ ▫ ◽ ⬚ 🔲 ○ ◯`"
UNCHECKED_GLYPHS = "\u2610\u25a1\u25a2\u25fb\u274f\u2751\u2752\u2b1c\u25ab\u25fd\u2b1a\U0001f532\u25cb\u25ef"
# docs/scoring/present-text.md:938: "box fills `■ ◼ ●`"
BOX_FILLS = "\u25a0\u25fc\u25cf"
# docs/scoring/present-text.md:938: "folded checkboxes `☒ ✓ ✗`"
FOLDED_CHECKBOXES = "\u2612\u2713\u2717"
CHECKBOX_STATES = FOLDED_CHECKBOXES + "\u2610"
# docs/scoring/present-text.md:938: "checkbox-x letters `X`, `x`, `×`"
CHECKBOX_X_LETTERS = "Xx\u00d7"
# docs/scoring/present-text.md:938: "blank-field placeholder boxes `☐ □ ▢ ◻ ⬜`"
BLANK_BOX_GLYPHS = "\u2610\u25a1\u25a2\u25fb\u2b1c"

# ----------------------------------------------------------------------------------- invisible characters
# docs/scoring/reader.md:55: "A ZWJ or ZWNJ that draws something"
ZERO_WIDTH_JOINERS = "\u200c\u200d"
MONGOLIAN_FVS = "\u180b\u180c\u180d\u180f"
PLANCK_H = "\u210e"
# docs/scoring/present-text.md:343: "A soft hyphen, a left-to-right or right-to-left mark, a word joiner or a
# byte order mark is no text"
SPLITTING_INVISIBLES = "\u00ad\u200e\u200f\u2060\ufeff"
# docs/scoring/page_near_empty.md:22: "Invisible format characters (a zero-width"
INVISIBLES_LINT = "\u0640\u200b" + SPLITTING_INVISIBLES
# MathML invisible operators (function application, invisible times/separator/plus) and zero-width space
MATH_INVISIBLES = "\u2061\u2062\u2063\u2064\u200b"
# Unicode vulgar fraction glyphs (¼..¾, ⅐..⅞, ↉)
VULGAR_FRACTIONS = "\u00bc\u00bd\u00be" + "".join(chr(c) for c in range(0x2150, 0x215F)) + "\u2189"

# ------------------------------------------------------------ spaces, arrows, phonetic, math glyphs
# docs/scoring/present-number.md:24: "A space of any width"
UNICODE_SPACES = "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
# docs/scoring/present-latex.md:32: "Short and long arrows match in each direction: →/⟶, ↦/⟼, ←/⟵, ⇒/⟹, ⇐/⟸,
# ⇔/⟺ and ↔/⟷."
MATH_ARROWS = "\u2192\u2190\u2194\u21d2\u21d0\u21d4\u21a6"
# docs/scoring/table_cell.md:42: "Unicode `ᵃ`, `¹`"
RAISED_PHONETIC = (
    "".join(chr(c) for c in range(0x1D2C, 0x1DC0))
    + "".join(chr(c) for c in range(0x02B0, 0x02B9))
    + "".join(chr(c) for c in range(0x02E0, 0x02E5))
)
# docs/scoring/reader.md:24: "`typography` (dash, quote, space and arrow families"
ARROW_RIGHT = (
    "\u21a0\u21a3\u21a6\u21aa\u21ac\u21b3\u21c0\u21c1\u21c9\u21d2"
    "\u21db\u21dd\u21e2\u21e5\u21e8\u21f0\u21fe\u27a1\u2794"
    + "".join(chr(c) for c in range(0x2798, 0x27B0))
    + "".join(chr(c) for c in range(0x27B1, 0x27BF))
    + "\u27f6\u27f9\u27fc\u27fe\u2b95\u2b62\u2b6c\u2b72\u2b8a\u2ba9"
)
# docs/scoring/reader.md:24: "`typography` (dash, quote, space and arrow families"
ARROW_LEFT = (
    "\u219e\u21a2\u21a4\u21a9\u21ab\u21b2\u21bc\u21bd\u21c7\u21d0"
    "\u21da\u21dc\u21e0\u21e4\u21e6\u21fd\u27f5\u27f8\u27fb\u27fd"
    "\u2b05\u2b60\u2b6a\u2b70\u2b88"
)
# docs/scoring/reader.md:24: "`typography` (dash, quote, space and arrow families"
ARROW_UP = "\u219f\u21a5\u21be\u21bf\u21c8\u21d1\u21de\u21e1\u21e7\u21ea\u2b06\u2b61\u2b6b\u2b71\u2b89"
# docs/scoring/reader.md:24: "`typography` (dash, quote, space and arrow families"
ARROW_DOWN = "\u21a1\u21a7\u21c2\u21c3\u21ca\u21d3\u21df\u21e3\u21e9\u2b07\u2b63\u2b6d\u2b73\u2b8b"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
GOLD_MATH_GLYPHS = "\u221a\u2211\u222b\u2208\u221e"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
MATH_ROOTS = "\u221a\u221b\u221c"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
UNI_MATH_OPS = "\u2211\u220f\u222b"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
MATH_BIG_OPERATORS = "\u2211\u220f\u2210\u222b\u222e\u222c\u222d"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
MATH_LARGE_OPERATORS = "\u22c3\u22c2\u2a01\u2a02\u2a00\u22c1\u22c0\u2a06"
# docs/scoring/present-latex.md:103: "Unicode math in plain text is math in the output: a line of plain text
# holding √, ∛, ∜, ∑, ∏, ∫"
LIMIT_RELATION_SIGNS = "=\u2260\u2208\u2209\u2264\u2265"

# ----------------------------------------------------------------------------------- combining overlays
# docs/scoring/principles.md:175: "letters with a strike overlay `U+0335`/`U+0336`"
STRIKE_OVERLAYS = "\u0335\u0336"
# docs/scoring/format.md: combining low line U+0332 (underline)
UNDERLINE_OVERLAY = "\u0332"
# docs/scoring/format.md: combining low line U+0332 (underline)
OVERLINE_BARS = "\u203e\u02c9"
# docs/scoring/format.md: combining low line U+0332 (underline)
UNDERLINE_BARS = OVERLINE_BARS + "_" + UNDERLINE_OVERLAY + "\u0333"
# docs/scoring/format.md: combining underline + strike overlays
FORMAT_OVERLAYS = UNDERLINE_OVERLAY + STRIKE_OVERLAYS

# ----------------------------------------------------------------------------------- enclosed symbols
# Enclosed Latin letters U+24B6-U+24E9 (Ⓐ..Ⓩ, ⓐ..ⓩ): Unicode category So (symbols without case),
# read caselessly by both the text fold and the chain (M686).
ENCLOSED_LETTERS = "".join(chr(cp) for cp in range(0x24B6, 0x24EA))


# docs/scoring/present-latex.md:338: "The astronomical body signs match as printed"
# The first sign of each is the canonical form (⨀ and ⨁ already fold to ⊙ and ⊕).
SUN_SIGNS = "\u2299\u2609"
EARTH_SIGNS = "\u2295\u2641\U0001f728"


# ----------------------------------------------------------------------------------- cross-script helpers
def letter_script(c: str) -> str:
    """The Unicode script name prefix of `c` (e.g. `'LATIN'`, `'GREEK'`, `'CYRILLIC'`)."""
    return unicodedata.name(c, "?").split(" ")[0]
