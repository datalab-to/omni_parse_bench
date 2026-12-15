"""Cases for docs/scoring/min_alt_images.md."""

from cases import min_alt_images, table

TABLES = [
    table(
        "min-alt-images-ignored",
        min_alt_images(
            "ma-two",
            "I",
            "two images with alt text, when two are asked",
            2,
            '<img alt="a chart"><img alt="a map">',
        ),
        min_alt_images(
            "ma-more",
            "I",
            "more images than asked",
            1,
            '<img alt="a chart"><img alt="a map"><img alt="a plot">',
        ),
        min_alt_images(
            "ma-markdown",
            "I",
            "a markdown image with alt text",
            1,
            "![a chart](chart.png)",
            from_markdown=True,
        ),
        min_alt_images(
            "ma-in-text",
            "I",
            "an image among page text",
            1,
            '<p>The chart:</p><p><img src="c.png" alt="a chart"></p>',
        ),
        min_alt_images(
            "ma-one-blank", "I", "one blank alt beside enough with text", 1, '<img alt=""><img alt="a map">'
        ),
    ),
    table(
        "min-alt-images-penalized",
        min_alt_images("ma-no-output", "P", "no output at all", 1, "", why=True),
        min_alt_images("ma-no-alt", "P", "an image with no alt attribute", 1, '<img src="c.png">', why=True),
        min_alt_images("ma-empty-alt", "P", "an image with an empty alt", 1, '<img alt="">', why=True),
        min_alt_images(
            "ma-space-alt", "P", "an alt of white space only is empty", 1, '<img alt="   ">', why=True
        ),
        min_alt_images(
            "ma-too-few",
            "P",
            "fewer images with alt text than asked",
            2,
            '<img alt="a chart"><img alt="">',
            why=True,
        ),
        min_alt_images(
            "ma-markdown-empty",
            "P",
            "a markdown image with no alt text",
            1,
            "![](chart.png)",
            from_markdown=True,
            why=True,
        ),
        min_alt_images(
            "ma-zwsp-alt",
            "P",
            "an alt of a zero-width space draws nothing, so it is no description",
            1,
            '<img alt="\u200b">',
        ),
        min_alt_images(
            "ma-invisible-alt",
            "P",
            "an alt of characters that draw nothing (a combining grapheme joiner, a word joiner) is blank",
            1,
            '<img alt="\u034f \u2060">',
        ),
        min_alt_images(
            "ma-code-image",
            "P",
            "a markdown image written inside `<code>` is literal text, not an image",
            1,
            "<p><code>![a chart](chart.png)</code></p>",
        ),
        min_alt_images(
            "ma-pre-image",
            "P",
            "a markdown image written inside `<pre>` is literal text, not an image",
            1,
            "<pre>![a chart](chart.png)</pre>",
        ),
        min_alt_images(
            "ma-text-only",
            "P",
            "the description written as page text, with no image",
            1,
            "<p>A chart of revenue.</p>",
            why=True,
        ),
    ),
]
