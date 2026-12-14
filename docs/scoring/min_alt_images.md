# `min_alt_images`

<!-- summary:min-alt-images -->
This test asks whether at least N images of the output carry alt text.

**Passes:** at least 2 images, output two images with alt text (case `ma-two`).

**Fails:** at least 1 image, output `<img src="c.png">`: no alt attribute (case `ma-no-alt`).

- **Free:** more images than asked, a markdown image with alt text, and one blank alt beside enough with text.
- **Costs an edit:** nothing: the test has no edit budget.
- **Always fails:** an image with no alt or a blank alt, a description written only as page text, and an empty output.
<!-- /summary -->

**Asks:** at least N images of the output carry a description: an `<img>` with alt text, or a markdown image with
alt text. It tests the whole output, not what an image says (`figure_text` reads a figure's text). It catches a
system that drops its images or leaves them undescribed.

Family: figure (figure transcription; reported beside the headline, and never inside it). Reads: `html`. Tests in the
dataset: <!-- count:type.min_alt_images -->0<!-- /count -->.

## Gold example

```json
{"test_type": "min_alt_images", "output_type": "html", "derivation": "authored", "tags": ["figure"],
 "args": {},
 "settings": {"min": 2}}
```

- No args: the test reads the whole output.
- `settings` are exactly `min`, a whole number from 1: the fewest images whose alt text is not blank.

## How it reads

The output is read with its image alt text kept, hidden markup (`<template>`, `hidden`, `display:none`, a script)
taken out as for every html test. An image counts when it is an `<img>` element, or a markdown image
`![alt](src)`, whose alt is not blank. An alt of white space only is blank (case ma-space-alt), and so is an alt of characters that draw nothing (cases ma-zwsp-alt, ma-invisible-alt, relation M706); a markdown image written inside `<code>` or `<pre>` is literal text, not an image (cases ma-code-image, ma-pre-image); as is no alt attribute
(case ma-no-alt) and an empty one (cases ma-empty-alt, ma-markdown-empty). The count is of images, not of different
descriptions or of words (cases ma-two, ma-more). The test passes at `min` or more (case ma-too-few).

**Empty output.** The test needs images with alt text, a positive reading, so an output with nothing in it fails
already (case ma-no-output); it needs no `page_near_empty` test and does not read one. Description written as page text,
with no image, is not an image (case ma-text-only).

## Rules

What the test ignores, and what it penalizes:

<!-- cases:min-alt-images-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | two images with alt text, when two are asked | `min` 2 | `<img alt="a chart"><img alt="a map">` | pass | `ma-two` |
| I | more images than asked | `min` 1 | `<img alt="a chart"><img alt="a map"><img alt="a plot">` | pass | `ma-more` |
| I | a markdown image with alt text | `min` 1 | `![a chart](chart.png)` | pass | `ma-markdown` |
| I | an image among page text | `min` 1 | `<p>The chart:</p><p><img src="c.png" alt="a chart"></p>` | pass | `ma-in-text` |
| I | one blank alt beside enough with text | `min` 1 | `<img alt=""><img alt="a map">` | pass | `ma-one-blank` |
<!-- /cases -->

<!-- cases:min-alt-images-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | no output at all | `min` 1 | `""` | fail: `0 images carry alt text, fewer than 1` | `ma-no-output` |
| P | an image with no alt attribute | `min` 1 | `<img src="c.png">` | fail: `0 images carry alt text, fewer than 1` | `ma-no-alt` |
| P | an image with an empty alt | `min` 1 | `<img alt="">` | fail: `0 images carry alt text, fewer than 1` | `ma-empty-alt` |
| P | an alt of white space only is empty | `min` 1 | `<img alt="   ">` | fail: `0 images carry alt text, fewer than 1` | `ma-space-alt` |
| P | fewer images with alt text than asked | `min` 2 | `<img alt="a chart"><img alt="">` | fail: `1 images carry alt text, fewer than 2` | `ma-too-few` |
| P | a markdown image with no alt text | `min` 1 | `![](chart.png)` | fail: `0 images carry alt text, fewer than 1` | `ma-markdown-empty` |
| P | an alt of a zero-width space draws nothing, so it is no description | `min` 1 | `<img alt="​">` | fail | `ma-zwsp-alt` (M706) |
| P | an alt of characters that draw nothing (a combining grapheme joiner, a word joiner) is blank | `min` 1 | `<img alt="͏ ⁠">` | fail | `ma-invisible-alt` (M706) |
| P | a markdown image written inside `<code>` is literal text, not an image | `min` 1 | `<p><code>![a chart](chart.png)</code></p>` | fail | `ma-code-image` (M706) |
| P | a markdown image written inside `<pre>` is literal text, not an image | `min` 1 | `<pre>![a chart](chart.png)</pre>` | fail | `ma-pre-image` (M706) |
| P | the description written as page text, with no image | `min` 1 | `<p>A chart of revenue.</p>` | fail: `0 images carry alt text, fewer than 1` | `ma-text-only` |
<!-- /cases -->

## Why it fails

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:min-alt-images -->
| reason | rule | cases |
|---|---|---|
| `{n} images carry alt text, fewer than {n}` | [How it reads](#how-it-reads) | `ma-no-output`, `ma-no-alt`, `ma-empty-alt`, `ma-space-alt`, `ma-too-few` (+6 more) |
<!-- /why -->

## See also

[figure_text.md](figure_text.md), [reader.md](reader.md), [README.md](README.md#what-the-tests-cannot-see).
