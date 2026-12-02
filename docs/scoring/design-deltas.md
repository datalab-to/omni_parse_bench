# Where the scorer departs from the formal specification

Each line is a rule the 1.10.0 formal specification (kept outside this repository) states and the scorer reads differently, with the reason. The relations of
`tests/metamorphic/test_adversarial_rules.py` (M226 on) are the specification of the behaviour below.

- **Digits of a word are exact (`digit_exact`).** The design (sections 5 and 8, rule 5) makes a run of letters and digits
  (`FY2023`, `CO₂`, `INDB0000161`) an ordinary `Word`, whose letters an edit budget may change. The scorer keeps every
  digit of a word exact at any budget, as it does a quantity, so the numbers-kept guarantee of 1.9.0 holds for
  digit-bearing words too (M226).
- **A bracket mark both sides carry is compared (`marks_compared`).** The design deletes `Mark` tokens on both sides. A
  bracket mark (`[12]`, `x[1]`) that the claim and the page both carry is compared (`[12]` is not `[13]`); a mark only
  the page carries, or one the page lacks, is still free (M227).
- **A superscript digit after a letter serves as a digit (`sup_digits`).** The design reads `<sup>1</sup>` after a letter
  as a mark to delete, and the glyph `¹` as a letter of the word. A page's superscript digit after a letter is both: free
  to leave out, and the digit of the claim's `m²` or `Leng¹` (M233).
- **Dashes are folded before the quantities are read (`dash_signs`).** The design folds dashes after the quantity scan and
  lists four sign characters. Every dash variant is a minus sign before a number (M228).
- **No claim ends inside an identifier (`glue_edges`).** The design lets a window start or end at the seam of two glued
  words. Latin camel case and a letter next to a digit are identifiers and are never cut; only a lower-case letter then
  an upper-case one of a cased non-Latin script is a seam, and a region anchor takes no seam at all (M221, M229).
- **The format guard stays.** A negative `format` test is still failed by a page that writes no mark of that kind
  (`fm-neg-no-marks`); the `format_locator` rule is retired (M230). The contract is in [schema.md](schema.md#blank-fields-and-the-negative-format-test).
- **A gold's space between a number and its unit is free (`gold_glued_units`).** The design makes a gold-side space free
  (section 3) and a number with its unit one atomic quantity (section 5), which together fail `10 kg` against `10kg`. The
  gold that spaces a number and its unit, `%` or currency sign is also read glued, at Cased and Words: a page that glues
  them is faithful. A gold that glues them is not matched by a page that spaces them (M234).
