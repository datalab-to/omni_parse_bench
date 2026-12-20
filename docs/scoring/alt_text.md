# `alt_text`

<!-- summary:alt-text -->
This test asks whether every image of the output carries alt text.

**Passes:** two images, both with alt text (case `at-two`), and a page that draws no image (case `at-no-image`).

**Fails:** an image with no alt attribute (case `at-no-alt`), and one blank alt among images with text (case `at-one-blank`).

- **Free:** how many images there are, an image with alt text, and a page with no image.
- **Costs an edit:** nothing: the test has no edit budget.
- **Always fails:** an image with no alt or a blank alt, whatever else the page draws.
<!-- /summary -->

**Asks:** every image the output draws carries a description: each `<img>` has alt text. A markdown image
is one by then: the adapter turns markdown into html before the output is stored. It tests the whole output, not what an image says (`figure_text` reads a figure's text). It catches
a system that leaves some of its images undescribed. A page that draws no image passes: the test says what the
output must not hold, not that an image is there.

Family: figure (figure transcription; reported beside the headline, and never inside it). Reads: `html`. Tests in the
dataset: <!-- count:type.alt_text -->0<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [Every image the output draws carries alt text](laws.md#every-image-the-output-draws-carries-alt-text).

## Gold example

```json
{"test_type": "alt_text", "output_type": "html", "derivation": "authored", "tags": ["figure"],
 "args": {},
 "settings": {}}
```

- No args: the test reads the whole output.
- No settings. (The test replaces `min_alt_images`, which asked for at least `min` images with alt text.)

## How it reads

The output is read with its image alt text kept, hidden markup (`<template>`, `hidden`, `display:none`, a script)
taken out as for every html test. An image is an `<img>` element. The scorer reads stored html, and markdown is converted by the adapter before it is stored, so a
markdown image arrives as an `<img>`; `![alt](src)` that stands in html text, in a paragraph, in `<code>` or in `<pre>`, is literal text, not an image (cases at-code-image, at-pre-image). The
test passes when every image has alt text that draws something, and when there is no image (cases at-no-image,
at-no-output). An alt of white space only is blank (case at-space-alt), and so is an alt of characters that draw
nothing (cases at-zwsp-alt, at-invisible-alt), no alt attribute (case at-no-alt) and an empty one
(cases at-empty-alt, at-markdown-empty). One blank alt fails the page whatever the other images carry (case
at-one-blank). The count of images and of different descriptions never matters.

**Empty output.** An output with nothing in it draws no image and passes (case at-no-output); description written as
page text, with no image, is no image either.

## Rules

What the test ignores, and what it penalizes:

<!-- cases:alt-text-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | one image with alt text | every image has alt text | `<img alt="a chart">` | pass | `at-one` |
| I | two images, both with alt text | every image has alt text | `<img alt="a chart"><img alt="a map">` | pass | `at-two` |
| I | a markdown output with an image with alt text (converted to html first) | every image has alt text | `![a chart](chart.png)` | pass | `at-markdown` |
| I | an image among page text | every image has alt text | `<p>The chart:</p><p><img src="c.png" alt="a chart"></p>` | pass | `at-in-text` |
| I | a page that draws no image | every image has alt text | `<p>Revenue rose.</p>` | pass | `at-no-image` |
| I | no output at all: no image is drawn | every image has alt text | `""` | pass | `at-no-output` |
| I | a markdown image written inside `<code>` is literal text, not an image | every image has alt text | `<p><code>![](chart.png)</code></p>` | pass | `at-code-image` (M706) |
| I | a markdown image written inside `<pre>` is literal text, not an image | every image has alt text | `<pre>![](chart.png)</pre>` | pass | `at-pre-image` (M706) |
<!-- /cases -->

<!-- cases:alt-text-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | an image with no alt attribute | every image has alt text | `<img src="c.png">` | fail: `1 of 1 images carry no alt text that draws` | `at-no-alt` |
| P | an image with an empty alt | every image has alt text | `<img alt="">` | fail: `1 of 1 images carry no alt text that draws` | `at-empty-alt` |
| P | an alt of white space only is empty | every image has alt text | `<img alt="   ">` | fail: `1 of 1 images carry no alt text that draws` | `at-space-alt` |
| P | one blank alt beside an image with text: every image needs alt text | every image has alt text | `<img alt="a chart"><img alt="">` | fail: `1 of 2 images carry no alt text that draws` | `at-one-blank` |
| P | a markdown output with an image with no alt text (converted to html first) | every image has alt text | `![](chart.png)` | fail: `1 of 1 images carry no alt text that draws` | `at-markdown-empty` |
| P | an alt of a zero-width space draws nothing, so it is no description | every image has alt text | `<img alt="​">` | fail | `at-zwsp-alt` (M706) |
| P | an alt of characters that draw nothing (a combining grapheme joiner, a word joiner) is blank | every image has alt text | `<img alt="͏ ⁠">` | fail | `at-invisible-alt` (M706) |
<!-- /cases -->

## Why it fails

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:alt-text -->
| reason | rule | cases |
|---|---|---|
| `{n} of {n} images carry no alt text that draws` | [How it reads](#how-it-reads) | `at-no-alt`, `at-empty-alt`, `at-space-alt`, `at-one-blank`, `at-markdown-empty` (+2 more) |
<!-- /why -->

## See also

[figure_text.md](figure_text.md), [reader.md](reader.md), [README.md](README.md#what-the-tests-cannot-see).
