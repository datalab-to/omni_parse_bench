"""Named resource and reading bounds of the scorer (bounds, not text rules)."""

# Maximum length of a raised footnote or affiliation mark (docs/scoring/reader.md#tokens).
MARK_CHARS = 3
# Maximum length of an interlined raised word after a struck run (docs/scoring/reader.md#tokens).
INTERLINE_CHARS = 12
# Maximum digits in a raised unit exponent or mark-free boundary glyph (docs/scoring/reader.md#tokens).
EXPONENT_DIGITS = 2
# Number of coordinates in a normalized block bounding box (docs/scoring/reader.md#one-reading).
BBOX_COORDS = 4
# Lookback window before `[` for code-like context (docs/scoring/present-text.md#checkbox-symbol-classes).
CODE_BEFORE_LOOKBACK = 8
# Step stride over alternating `[text, separator, text, ...]` split lists (docs/scoring/reader.md#tokens).
SPLIT_STEP = 2
# KaTeX engine CPU time per span (D7: docs/scoring/laws.md#work-stays-within-the-bound).
TIME_MS = 5000
# KaTeX engine memory per span (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MEMORY_MB = 256
# KaTeX engine stack per span (D7: docs/scoring/laws.md#work-stays-within-the-bound).
STACK_KB = 1024
# A TeX span longer than this reads as no math, refused on its length before any parse
# (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_SPAN_CHARS = 100_000
# Math span max chars (docs/scoring/present-text.md#math-spans-and-their-limits).
MATH_SPAN_MAX_LEN = 120
# Math span max rendered blanks (docs/scoring/present-text.md#math-spans-and-their-limits).
MATH_SPAN_MAX_SPACES = 4
# Degenerate-output raw character cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_RAW = 1_000_000
# Degenerate-output plain text character cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_TEXT = 200_000
# Degenerate-output element nesting cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_DEPTH = 200
# Degenerate-output total element count cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_ELEMENTS = 50_000
# Degenerate-output unclosed formatting elements cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_UNCLOSED = 2000
# Degenerate-output TeX brace nesting cap (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_GROUPS = 200
# Max letters in a short letter-only math span (docs/scoring/reader.md#tokens).
MATH_SPAN_LETTERS_MAX = 3
# Span length cap for comb/mark alignment (docs/scoring/laws.md#work-stays-within-the-bound).
MAX_SPAN = 1000
# Maximum lines per document (docs/scoring/laws.md#work-stays-within-the-bound).
LINES_MAX = 20_000
# Lookahead cap for HTML tag scanning (docs/scoring/laws.md#work-stays-within-the-bound).
HTML_TAG_LOOKAHEAD = 32
# Lookahead cap for HTML text scanning (docs/scoring/laws.md#work-stays-within-the-bound).
HTML_TEXT_LOOKAHEAD = 64

# Maximum length of a glued raised footnote mark run (docs/scoring/chain.md#free-cells-in-a-window).
MAX_MARK_RUN = 20
# Groups (`{`, `\\left`, `\\begin`) deep a math span may nest: past it the span is not read
# (D7: docs/scoring/laws.md#work-stays-within-the-bound).
MAX_NESTING = 64
