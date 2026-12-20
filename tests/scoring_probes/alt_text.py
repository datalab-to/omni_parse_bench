"""Cases for docs/scoring/alt_text.md."""

from cases import alt_text, table

TABLES = [
    table(
        "alt-text-ignored",
        alt_text("at-one", "I", "one image with alt text", '<img alt="a chart">'),
        alt_text("at-two", "I", "two images, both with alt text", '<img alt="a chart"><img alt="a map">'),
        alt_text(
            "at-markdown",
            "I",
            "a markdown output with an image with alt text (converted to html first)",
            "![a chart](chart.png)",
            from_markdown=True,
        ),
        alt_text(
            "at-in-text",
            "I",
            "an image among page text",
            '<p>The chart:</p><p><img src="c.png" alt="a chart"></p>',
        ),
        alt_text("at-no-image", "I", "a page that draws no image", "<p>Revenue rose.</p>"),
        alt_text("at-no-output", "I", "no output at all: no image is drawn", ""),
        alt_text(
            "at-code-image",
            "I",
            "a markdown image written inside `<code>` is literal text, not an image",
            "<p><code>![](chart.png)</code></p>",
        ),
        alt_text(
            "at-pre-image",
            "I",
            "a markdown image written inside `<pre>` is literal text, not an image",
            "<pre>![](chart.png)</pre>",
        ),
    ),
    table(
        "alt-text-penalized",
        alt_text("at-no-alt", "P", "an image with no alt attribute", '<img src="c.png">', why=True),
        alt_text("at-empty-alt", "P", "an image with an empty alt", '<img alt="">', why=True),
        alt_text("at-space-alt", "P", "an alt of white space only is empty", '<img alt="   ">', why=True),
        alt_text(
            "at-one-blank",
            "P",
            "one blank alt beside an image with text: every image needs alt text",
            '<img alt="a chart"><img alt="">',
            why=True,
        ),
        alt_text(
            "at-markdown-empty",
            "P",
            "a markdown output with an image with no alt text (converted to html first)",
            "![](chart.png)",
            from_markdown=True,
            why=True,
        ),
        alt_text(
            "at-zwsp-alt",
            "P",
            "an alt of a zero-width space draws nothing, so it is no description",
            '<img alt="\u200b">',
        ),
        alt_text(
            "at-invisible-alt",
            "P",
            "an alt of characters that draw nothing (a combining grapheme joiner, a word joiner) "
            "is blank",
            '<img alt="\u034f \u2060">',
        ),
    ),
]
