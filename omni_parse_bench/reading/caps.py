"""Named resource and reading bounds of the scorer (bounds, not text rules)."""

# Cap per-heading candidate pairings in `heading_levels` against pathological decoy pages.
MAX_COMBOS = 20_000
# Cap 2^n line-end hyphen readings in `verbatim`; past this, read only all-kept and all-joined.
MAX_WRAP_CHOICES = 8
# Maximum length of a raised footnote or affiliation mark (docs/scoring/reader.md:51).
MARK_CHARS = 3
# Maximum length of an interlined raised word after a struck run (docs/scoring/reader.md).
INTERLINE_CHARS = 12
# Maximum digits in a raised unit exponent or mark-free boundary glyph (docs/scoring/reader.md).
EXPONENT_DIGITS = 2
