# `figure_text`

<!-- summary:figure-text -->
This test asks whether text printed inside a figure is in the output, as page text or as an image's alt text.

**Passes:** `Revenue 2024: 12.5M`, output `<p>Chart</p><img alt="Revenue 2024: 12.5M">` (case `ft-alt`).

**Fails:** the same test, output `<p>Chart</p><img alt='a chart'>`: the text is in neither place (case `ft-neither`).

- **Free:** the text in alt text or page text, case, spacing and typography, and the alt text of a markdown image (converted to html before scoring).
- **Costs an edit:** each edit within the test's `max_diffs` (case `ft-within-budget`).
- **Always fails:** a wrong digit or number, an empty alt text, and an image the page hides.
<!-- /summary -->

**Asks:** text printed inside a figure, chart or diagram (an axis label, a legend, a label on a drawing) is in the
output, written either as page text or as the figure's image description (an `<img>`'s `alt`; a markdown image is an `<img>` by the time
the output is scored). It is `present`'s claim, of any kind (a text, a text with `exact_case`, a number, latex), read with alt text as text.

Family: figure (figure transcription; reported beside the headline, like `format`, and never inside it). Reads: `html`.
Tests in the dataset: <!-- count:type.figure_text -->0<!-- /count -->.

## Gold example

```json
{"test_type": "figure_text", "output_type": "html", "derivation": "authored", "tags": ["figure"],
 "args": {"content": {"text": "Revenue 2024: 12.5M", "max_diffs": 0}},
 "settings": {}}
```

- `content`: any content `present` takes, built and checked by the same code: a text (`text`, `max_diffs`, optional
  `place` and `exact_case`), a number (`number`) or latex (`latex`).
- No settings.

## How it reads

**Everything is `present`'s**, the same chain, number guard, edit budget, case level (`exact_case` is cased) and search
(`text_claims.found`), for text, number and latex alike; only the page differs. `present` and every other test read the page without image alt text (the reader's `alt_text_out`), so a
label that a system wrote only as an `alt` is not found by them (case ft-present-no-alt). `figure_text` reads the same page with
`alt_text_out` off: an `<img alt>` is text where the image is (a markdown image is one by then), so a figure's label passes
whether the system wrote it as page text, as alt text, or both (cases ft-alt, ft-page-text, ft-both, ft-markdown-alt),
and fails when it is in neither (case ft-neither) or a digit or letter in it is wrong (cases ft-wrong-digit,
ft-wrong-letter, ft-number-wrong). An empty alt adds nothing (case ft-blank-alt); hidden markup is not read, an image
the page hides included (case ft-hidden-image).

Latex is read as `present` reads it: by the math the output holds, or by its plain text when plain text writes it
without loss. The page it reads is the one with alt kept, so an equation written in an `alt` (`$..$`) counts as it does
on the page (cases ft-latex-alt, ft-latex-page); `present` does not read it (case ft-present-latex-no-alt). With
`exact_case`, a changed case fails in an alt as on the page (case ft-exact-case-changed).

It is a test type of its own, with its own view, not a setting of `present`: no other claim changes how it reads alt
text. Moving text into an image's alt never makes a `present`, `order`, `repeat`, `absent` or `table_cell` test pass.

## Rules

What the test ignores, and what it penalizes:

<!-- cases:figure-text-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a letter drawn with a strike overlay (U+0336) in the alt text is struck, and optional | `Smith and Jones` | `<img alt="Smith o̶l̶d̶ and Jones">` | pass | `ft-alt-struck-overlay` |
| I | the struck letters read as plain letters too | `Smith old and Jones` | `<img alt="Smith o̶l̶d̶ and Jones">` | pass | `ft-alt-struck-overlay-text` |
| I | an equation the alt text writes as text is read as a caption's text is (a root) | latex `\sqrt{2}` | `<img alt="√2">` | pass | `ft-alt-latex-root` |
| I | a script written superscript in the alt text | latex `x^2` | `<img alt="x²">` | pass | `ft-alt-latex-script` |
| P | another root in the alt text | latex `\sqrt{2}` | `<img alt="√3">` | fail | `ft-alt-latex-other` |
| I | a number whose one digit is drawn with a strike overlay in the alt text, the digit out | number `1234` | `<img alt="val 129̶34">` | pass | `ft-alt-number-struck-digit` |
| I | the text is the alt text of an image | `Revenue 2024: 12.5M` | `<p>Chart</p><img alt="Revenue 2024: 12.5M">` | pass | `ft-alt` |
| I | the same text written as page text | `Revenue 2024: 12.5M` | `<p>Chart</p><p>Revenue 2024: 12.5M</p>` | pass | `ft-page-text` |
| I | in the alt text and in the page text | `Revenue 2024: 12.5M` | `<p>Revenue 2024: 12.5M</p><img alt="Revenue 2024: 12.5M">` | pass | `ft-both` |
| I | the alt text of a markdown output's image (converted to html first) | `Revenue 2024: 12.5M` | `![Revenue 2024: 12.5M](chart.png)` | pass | `ft-markdown-alt` |
| I | case, spacing and typography, as for `present` | `Revenue 2024: 12.5M` | `<img alt="REVENUE  2024:   12.5M">` | pass | `ft-folded` |
| I | an edit inside the budget | `Revenue 2024: 12.5M` (md 1) | `<img alt="Revenua 2024: 12.5M">` | pass | `ft-within-budget` |
| I | a number in the alt text | number `12.5M` | `<img alt="Revenue 2024: 12.5M">` | pass | `ft-number` |
| I | the case as it is, with `exact_case` | `Revenue 2024: 12.5M` (exact case) | `<img alt="Revenue 2024: 12.5M">` | pass | `ft-exact-case` |
| I | a LaTeX equation written in the alt text | latex `\alpha^2+\beta^2` | `<img alt="$\alpha^2+\beta^2$">` | pass | `ft-latex-alt` |
| I | the same equation written on the page | latex `\alpha^2+\beta^2` | `<p>$\alpha^2+\beta^2$</p>` | pass | `ft-latex-page` |
| I | the text inside a longer description | `Revenue 2024: 12.5M` | `<img alt="A bar chart. Revenue 2024: 12.5M, up 3%.">` | pass | `ft-in-a-longer-alt` |
<!-- /cases -->

What it does not see: a test of what the page does not print reads no alt text either.

<!-- cases:figure-text-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | an absent test passes on a page whose alt text holds the reading it forbids: alt text is not read | not `Revenue 2024: 12.9M` | `<p>Chart</p><img alt="Revenue 2024: 12.9M">` | pass | `ft-absent-in-alt` |
<!-- /cases -->

<!-- cases:figure-text-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | the text is in neither the alt nor the page | `Revenue 2024: 12.5M` | `<p>Chart</p><img alt='a chart'>` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-neither` |
| P | a digit is wrong in the alt text | `Revenue 2024: 12.5M` | `<img alt="Revenue 2024: 12.6M">` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-wrong-digit` |
| P | a letter is wrong, with no budget | `Revenue 2024: 12.5M` | `<img alt="Revenue 2O24: 12.5M">` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-wrong-letter` |
| P | a different number in the alt text | number `12.5M` | `<img alt="Revenue 2024: 13.5M">` | fail: `[chain] '12.5M' not found within 0 edits at Words` | `ft-number-wrong` |
| P | a case change in the alt text, with `exact_case` | `Revenue 2024: 12.5M` (exact case) | `<img alt="REVENUE 2024: 12.5M">` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Cased` | `ft-exact-case-changed` |
| P | a different equation in the alt text | latex `\alpha^2+\beta^2` | `<img alt="$\alpha^2+\beta^3$">` | fail: `equation not found` | `ft-latex-wrong` |
| P | an empty alt text | `Revenue 2024: 12.5M` | `<img alt="">` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-blank-alt` |
| P | an image the page hides | `Revenue 2024: 12.5M` | `<img alt="Revenue 2024: 12.5M" hidden>` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-hidden-image` |
| P | `present` on the same equation in an alt only: it does not read alt text | `\alpha^2+\beta^2` | `<img alt="$\alpha^2+\beta^2$">` | fail: `equation not found` | `ft-present-latex-no-alt` |
| P | `present` on the same alt-only page: it does not read alt text | `Revenue 2024: 12.5M` | `<p>Chart</p><img alt="Revenue 2024: 12.5M">` | fail: `[chain] 'Revenue 2024: 12.5M' not found within 0 edits at Words` | `ft-present-no-alt` |
<!-- /cases -->

## Why it fails

<!-- why:figure-text -->
A failed `figure_text` test gives the reasons of the `present` test that reads the same kind of content: the text reasons are listed under [`present` with a text arg](present-text.md#why-it-fails) and the equation reasons under [`present` with a latex arg](present-latex.md#why-it-fails).
<!-- /why -->

## See also

[present-text.md](present-text.md), [alt_text.md](alt_text.md), [reader.md](reader.md),
[README.md](README.md#what-the-tests-cannot-see).
