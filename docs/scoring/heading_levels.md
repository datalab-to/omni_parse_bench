# `heading_levels`

<!-- summary:heading-levels -->
This test asks whether headings keep their relative levels: a parent heading above its child, siblings at one level.

**Passes:** `Intro` above `Methods`, output `<h1>Intro</h1><h2>Methods</h2>` (case `hl-pass`); the same at `<h2>` and `<h3>` (case `hl-shift`).

**Fails:** the same test, output `<h2>Intro</h2><h1>Methods</h1>`: the child above its parent (case `hl-swapped`).

- **Free:** the levels themselves (only how they compare is read), a skipped level, case, a written number before a heading and more text after it, and the order the headings are written in.
- **Costs an edit:** nothing: the texts are matched with `max_diffs` 0.
- **Always fails:** a heading written as plain or bold text, a heading the output does not have, and levels that relate otherwise than the gold's.
<!-- /summary -->

**Asks:** the headings named in the gold are headings of the output, and the levels they carry have the same order as
the depths the gold gives them. The test never reads an absolute level: `h1` and `h2` are no more right than `h2` and
`h3`.

Family: format (reported beside the headline, like `list_markers`; the layout family stays blocks-only). Reads: `html`. Tests in the dataset:
<!-- count:type.heading_levels -->220<!-- /count -->.

## Gold example

```json
{"test_type": "heading_levels", "output_type": "html", "derivation": "model_panel", "tags": ["heading"],
 "args": {"headings": [{"text": "Introduction", "max_diffs": 0},
                       {"text": "Related work", "max_diffs": 0},
                       {"text": "Methods", "max_diffs": 0}]},
 "settings": {"depths": [0, 1, 1]}}
```

- `headings`: the texts of two or more headings, each text with `max_diffs` 0 (no place, no `exact_case`), distinct,
  each with a letter or digit. A text is the beginning of the heading, as long as the gold needs to find it.
- `depths`: one whole number for each heading, the heading's depth in the gold: 0 is the highest level, and equal
  numbers are one level. The numbers count from 0 with none left out (`[0, 1, 1]`, never `[0, 2]`): only their order
  matters, and a gold has one way to say it.

## How it reads

**The law.** Read the output's headings: each `<h1>` to `<h6>`, in reading order, hidden markup dropped, with its text
squeezed. A markdown output is read after the harness has turned it into HTML, so `#` and `##` are `<h1>` and
`<h2>`, and so is a line underlined with `=` or `-`. A gold heading is found as a heading of the output whose text
begins with it as `present` reads it (the same chain: case, character forms, footnote marks and wrapped words folded; white space is read, so `ALSO SHOWING` is not `ALSOSHOWING`), behind at most 12 characters that are
no text: nothing, a symbol, a list marker (`1.`, `(a)`, `iv.`) or a section number (`3.2 `, `1 `, `2.1.3 `, `§ 4 `: digit groups joined by points; case hl-folded; law `heading_number`, relations M436 and M437). A prefix with a letter run (`Chapter 3 `) is text. The test passes when the gold headings are
found as distinct headings whose h-numbers relate as their depths do, for every two of them:

> the depth of one is smaller than the depth of the other **if and only if** its h-number is smaller, and the depths
> are equal if and only if the h-numbers are equal.

So a parent is strictly above its child (a smaller h-number), siblings share one h-number, and nothing else is read:
moving every level up or down by the same amount keeps the verdict (case hl-shift), and so does a skipped level
(case hl-gap).

**An element that is not a heading fails.** A text the output holds only as a paragraph, bold text or a heading by
role only (`<div role="heading">`) is not a heading (cases hl-plain, hl-bold, hl-markdown-plain, hl-aria): the
output did not mark it. A heading the page hides is not read (case hl-hidden). A heading element whose text plus ten per element it holds is more than 2,000 holds more than a heading (unclosed tags nest the rest of the page in it): only its first 300 characters of text are read, with the inline elements around them (`<sup>`, `<del>`); attribute bytes are never counted (cases hl-long-attribute-mark, hl-over-cap-mark, hl-over-cap-text; relation M536).

**A text found twice.** A text written as the heading more than once may be any of its copies: the test passes when
some choice of one copy for each gold heading satisfies the law (case hl-copy). The choices are tried in one fixed
order: each gold heading's copies in reading order, the last gold heading's copy changing fastest, and at most the
first 20,000 choices are tried. A page where the copies make more choices than that (every one of 15 or more gold
headings written twice or more: 2^15 is 32,768) is judged on those first 20,000 only, so a choice that fits further
along is not found and the test fails with the reason of the first choice tried. Two gold texts never share one
heading of the output (case hl-one-heading).

**Order.** The test reads levels, not order: headings written in another order pass when their levels relate as
the gold's (case hl-order). Order is what `order` tests.

## Rules

What the test ignores:

<!-- cases:heading-levels-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a heading broken at a line end, written with a hyphen and a space | `Introduction to methods` (0), `Results` (1) | `<h1>Introduc- tion to methods</h1><h2>Results</h2>` | pass | `hl-wrap-flat` |
| I | a footnote mark inside a heading is no text | `Related work` (0), `Results` (1) | `<h1>Related<sup>1</sup> work</h1><h2>Results</h2>` | pass | `hl-footnote-mark` |
| I | a long attribute is no heading text: the footnote mark is still no text (the cap counts text and elements, not attribute bytes) | `Related work` (0), `Results` (1) | `<h1><span data-id="xxxx…2200 characters">Related<sup>1</sup> work</span></h1>` | pass | `hl-long-attribute-mark` |
| I | a heading that holds a page (over the cap) is read from its first 300 characters of text with its inline elements: the footnote mark is still no text | `Related work` (0), `Results` (1) | `<h1>Related<sup>1</sup> work` and 2,280 more characters of text | pass | `hl-over-cap-mark` |
| P | a text the first 300 characters of an over-cap heading do not begin with is not found | `Other words` (0), `Results` (1) | `<h1>Related<sup>1</sup> work` and 2,280 more characters of text | fail | `hl-over-cap-text` |
| I | a gold that writes the footnote mark as a digit is read too (the page's mark is kept as text in the other reading) | `REVEGETATION AMENDMENTS 1` (0), `Results` (1) | `<h1>REVEGETATION AMENDMENTS <sup>1</sup></h1><h2>Results</h2>` | pass | `hl-mark-as-digit` |
| I | a gold with a superscript figure is the raised digit of the page | `ORDERING INFORMATION²` (0), `Results` (1) | `<h1>ORDERING INFORMATION<sup>2</sup></h1><h2>Results</h2>` | pass | `hl-mark-superscript-figure` |
| I | a footnote mark between a leading symbol and the text is no text | `■ SENSORS` (0), `Results` (1) | `<h1>■<sup>1</sup> SENSORS</h1><h2>Results</h2>` | pass | `hl-mark-after-symbol` |
| I | a raised math span before the text is the footnote mark written in TeX | `(15) Results` (0), `Methods` (1) | `<h1>\( ^{14} \) (15) Results</h1><h2>Methods</h2>` | pass | `hl-math-mark` |
| I | Persian yeh and kaf are the Arabic letters | `كيف` (0), `النتائج` (1) | `<h1>کیف</h1><h2>النتائج</h2>` | pass | `hl-persian-yeh` |
| I | a parent above its child | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><h2>Methods</h2>` | pass | `hl-pass` |
| I | every level moved down by one | `Intro` (0), `Methods` (1) | `<h2>Intro</h2><h3>Methods</h3>` | pass | `hl-shift` |
| I | a level skipped between parent and child | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><h4>Methods</h4>` | pass | `hl-gap` |
| I | two headings at one level | `Methods` (0), `Data` (0) | `<h3>Methods</h3><h3>Data</h3>` | pass | `hl-same` |
| I | a parent and two siblings | `Intro` (0), `Methods` (1), `Data` (1) | `<h2>Intro</h2><h3>Methods</h3><h3>Data</h3>` | pass | `hl-three` |
| I | markdown headings | `Intro` (0), `Methods` (1) | `# Intro\n\n## Methods` | pass | `hl-markdown` |
| I | markdown headings underlined | `Intro` (0), `Methods` (1) | `Intro\n=====\n\nMethods\n-------` | pass | `hl-setext` |
| I | case, a written number and more text after the heading | `Intro` (0), `Methods` (1) | `<h1>1. INTRO</h1><h2>Methods and data</h2>` | pass | `hl-folded` (M436, M437) |
| I | other headings and text between | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><p>text</p><h3>Other</h3><h2>Methods</h2>` | pass | `hl-between` |
<!-- /cases -->

Blind spots:

<!-- cases:heading-levels-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | the headings in the other order: only the levels are read | `Intro` (0), `Methods` (1) | `<h2>Methods</h2><h1>Intro</h1>` | pass | `hl-order` |
| B | a heading written twice: some pairing of copies decides | `Intro` (0), `Methods` (1) | `<h2>Intro</h2><h2>Methods</h2><h1>Intro</h1>` | pass | `hl-copy` |
<!-- /cases -->

What it penalizes:

<!-- cases:heading-levels-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | white space is read as `present` reads it: a heading with its words run together is another text | `ALSO SHOWING` (0), `Results` (1) | `<h1>ALSOSHOWING</h1><h2>Results</h2>` | fail | `hl-glued-words` |
| P | the child above its parent | `Intro` (0), `Methods` (1) | `<h2>Intro</h2><h1>Methods</h1>` | fail: `[heading] 'Intro' (h2) is not above 'Methods' (h1)` | `hl-swapped` |
| P | a parent and its child at one level | `Intro` (0), `Methods` (1) | `<h2>Intro</h2><h2>Methods</h2>` | fail: `[heading] 'Intro' (h2) is not above 'Methods' (h2)` | `hl-flat` |
| P | two headings at one level written at two | `Methods` (0), `Data` (0) | `<h2>Methods</h2><h3>Data</h3>` | fail: `[heading] 'Methods' (h2) is not at the level of 'Data' (h3)` | `hl-split` |
| P | a heading written as a paragraph | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><p>Methods</p>` | fail: `[heading] 'Methods' is written but not as a heading` | `hl-plain` |
| P | a heading written as bold text | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><p><b>Methods</b></p>` | fail | `hl-bold` |
| P | a heading written as bold markdown | `Intro` (0), `Methods` (1) | `# Intro\n\n**Methods**` | fail | `hl-markdown-plain` |
| P | a heading the page does not have | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><h2>Results</h2>` | fail: `[heading] 'Methods' is not a heading of the page` | `hl-missing` |
| P | one heading for two texts | `Intro` (0), `Intro and aims` (1) | `<h1>Intro and aims</h1>` | fail: `[heading] two of the texts are one heading of the page` | `hl-one-heading` |
| P | an element that is a heading only by its role | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><div role='heading' aria-level='2'>Methods</div>` | fail | `hl-aria` |
| P | a heading the page hides | `Intro` (0), `Methods` (1) | `<h1>Intro</h1><h2 hidden>Methods</h2>` | fail | `hl-hidden` |
| P | one of three out of line | `Intro` (0), `Methods` (1), `Data` (1) | `<h1>Intro</h1><h2>Methods</h2><h3>Data</h3>` | fail: `[heading] 'Methods' (h2) is not at the level of 'Data' (h3)` | `hl-one-of-three` |
<!-- /cases -->

## Why it fails

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:heading-levels -->
| reason | rule | cases |
|---|---|---|
| `[heading] {x} (h{n}) is not {relation} {x} (h{n})` | [How it reads](#how-it-reads) | `hl-swapped`, `hl-flat`, `hl-split`, `hl-one-of-three` |
| `[heading] {x} is not a heading of the page` | [An element that is not a heading fails](#how-it-reads) | `hl-over-cap-text`, `hl-glued-words`, `hl-missing`, `hl-hidden` |
| `[heading] {x} is written but not as a heading` | [An element that is not a heading fails](#how-it-reads) | `hl-plain`, `hl-bold`, `hl-markdown-plain`, `hl-aria` |
| `[heading] two of the texts are one heading of the page` | [A text found twice](#how-it-reads) | `hl-one-heading` |
<!-- /why -->

## See also

[order.md](order.md) (the order of two strings), [layout_kind.md](layout_kind.md) (a block's label), [list_markers.md](list_markers.md) (the other structure test), [schema.md](schema.md).
