# Design decisions of the 1.10.0 reading

Each line below is a rule of the scorer that goes beyond the plain reading of a word, a mark, a dash or a unit, with the reason. The relations of
`tests/metamorphic/test_adversarial_rules.py` (M226 on) state the behavior below.

- **Digits of a word are exact (`digit_exact`).** A run of letters and digits
  (`FY2023`, `CO₂`, `INDB0000161`) is an ordinary `Word`, whose letters an edit budget may change; the scorer keeps every
  digit of a word exact at any budget, as it does a quantity, so the numbers-kept guarantee of 1.9.0 holds for
  digit-bearing words too (M226).
- **A bracket mark both sides carry is compared (`marks_compared`).** A `Mark` token is otherwise free on both sides. A
  bracket mark (`[12]`, `x[1]`) that the claim and the page both carry is compared (`[12]` is not `[13]`); a mark only
  the page carries, or one the page lacks, is still free (M227).
- **A superscript digit after a letter serves as a digit (`sup_digits`).** `<sup>1</sup>` after a letter
  is a mark that may be left out, and the glyph `¹` is a letter of the word. A page's superscript digit after a letter is both: free
  to leave out, and the digit of the claim's `m²` or `Leng¹` (M233).
- **Dashes are folded before the quantities are read (`dash_signs`).** The fold comes before the quantity scan, not after it, and
  every dash variant (not only four sign characters) is a minus sign before a number (M228).
- **No claim ends inside an identifier (`glue_edges`).** A window could otherwise start or end at the seam of two glued
  words. Latin camel case and a letter next to a digit are identifiers and are never cut; only a lower-case letter then
  an upper-case one of a cased non-Latin script is a seam, and a region anchor takes no seam at all (M221, M229).
- **The format guard stays.** A negative `format` test is still failed by a page that writes no mark of that kind
  (`fm-neg-no-marks`); the `format_locator` rule is retired (M230). The contract is in [schema.md](../scoring/schema.md#blank-fields-and-the-negative-format-test).
- **A gold's space between a number and its unit is free (`gold_glued_units`).** A gold-side space is free and a number with its unit is one atomic quantity, which together would fail `10 kg` against `10kg`. The
  gold that spaces a number and its unit, `%` or currency sign is also read glued, at Cased and Words: a page that glues
  them is faithful. A gold that glues them is not matched by a page that spaces them (M234).
