"""Cases for docs/scoring/heading_levels.md."""

from cases import heading_levels, table

IM = ("Intro", "Methods")
IMD = ("Intro", "Methods", "Data")

TABLES = [
    table(
        "heading-levels-ignored",
        heading_levels(
            "hl-wrap-flat",
            "I",
            "a heading broken at a line end, written with a hyphen and a space",
            ("Introduction to methods", "Results"),
            (0, 1),
            "<h1>Introduc- tion to methods</h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-footnote-mark",
            "I",
            "a footnote mark inside a heading is no text",
            ("Related work", "Results"),
            (0, 1),
            "<h1>Related<sup>1</sup> work</h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-long-attribute-mark",
            "I",
            "a long attribute is no heading text: the footnote mark is still no text (a heading is "
            "its first line; attribute bytes are never read)",
            ("Related work", "Results"),
            (0, 1),
            '<h1><span data-id="' + "x" * 2200 + '">Related<sup>1</sup> work</span></h1><h2>Results</h2>',
            show='`<h1><span data-id="xxxx…2200 characters">Related<sup>1</sup> work</span></h1>`',
        ),
        heading_levels(
            "hl-over-cap-mark",
            "I",
            "a heading that holds a page is its first line, the text before the first nested block "
            "(length does not matter): the footnote mark is still no text",
            ("Related work", "Results"),
            (0, 1),
            "<h1>Related<sup>1</sup> work<p>" + "and more text here " * 120 + "</p></h1><h2>Results</h2>",
            show="`<h1>Related<sup>1</sup> work<p>` and 2,280 characters of text in the `<p>`",
        ),
        heading_levels(
            "hl-over-cap-text",
            "P",
            "a text the first line of a heading that holds a page does not begin with is not found",
            ("Other words", "Results"),
            (0, 1),
            "<h1>Related<sup>1</sup> work<p>" + "and more text here " * 120 + "</p></h1><h2>Results</h2>",
            show="`<h1>Related<sup>1</sup> work<p>` and 2,280 characters of text in the `<p>`",
        ),
        heading_levels(
            "hl-mark-as-digit",
            "I",
            "a gold that writes the footnote mark as a digit is read too (the page's mark is kept "
            "as text in the other reading)",
            ("REVEGETATION AMENDMENTS 1", "Results"),
            (0, 1),
            "<h1>REVEGETATION AMENDMENTS <sup>1</sup></h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-mark-superscript-figure",
            "I",
            "a gold with a superscript figure is the superscript digit of the page",
            ("ORDERING INFORMATION²", "Results"),
            (0, 1),
            "<h1>ORDERING INFORMATION<sup>2</sup></h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-mark-after-symbol",
            "I",
            "a footnote mark between a leading symbol and the text is no text",
            ("■ SENSORS", "Results"),
            (0, 1),
            "<h1>■<sup>1</sup> SENSORS</h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-math-mark",
            "P",
            "a superscript math span set off before the text is a token of its own, part of the heading's "
            "text "
            "("
            "laws.md#a-superscript-run-is-an-optional-mark-only-when-glued-to-the-end-of-a-word)",
            ("(15) Results", "Methods"),
            (0, 1),
            "<h1>\\( ^{14} \\) (15) Results</h1><h2>Methods</h2>",
        ),
        heading_levels(
            "hl-persian-yeh",
            "I",
            "Persian yeh and kaf are the Arabic letters",
            ("كيف", "النتائج"),
            (0, 1),
            "<h1>کیف</h1><h2>النتائج</h2>",
        ),
        heading_levels(
            "hl-pass", "I", "a parent above its child", IM, (0, 1), "<h1>Intro</h1><h2>Methods</h2>"
        ),
        heading_levels(
            "hl-shift", "I", "every level moved down by one", IM, (0, 1), "<h2>Intro</h2><h3>Methods</h3>"
        ),
        heading_levels(
            "hl-gap",
            "I",
            "a level skipped between parent and child",
            IM,
            (0, 1),
            "<h1>Intro</h1><h4>Methods</h4>",
        ),
        heading_levels(
            "hl-same",
            "I",
            "two headings at one level",
            ("Methods", "Data"),
            (0, 0),
            "<h3>Methods</h3><h3>Data</h3>",
        ),
        heading_levels(
            "hl-three",
            "I",
            "a parent and two siblings",
            IMD,
            (0, 1, 1),
            "<h2>Intro</h2><h3>Methods</h3><h3>Data</h3>",
        ),
        heading_levels(
            "hl-markdown", "I", "markdown headings", IM, (0, 1), "# Intro\n\n## Methods", from_markdown=True
        ),
        heading_levels(
            "hl-setext",
            "I",
            "markdown headings underlined",
            IM,
            (0, 1),
            "Intro\n=====\n\nMethods\n-------",
            from_markdown=True,
        ),
        heading_levels(
            "hl-folded",
            "I",
            "case, a written number and more text after the heading",
            IM,
            (0, 1),
            "<h1>1. INTRO</h1><h2>Methods and data</h2>",
        ),
        heading_levels(
            "hl-long-section-number",
            "I",
            "a section number of any length is no text before the heading",
            IM,
            (0, 1),
            "<h1>1.1.1.1.1.1.1.1 Intro</h1><h2>Methods</h2>",
        ),
        heading_levels(
            "hl-between",
            "I",
            "other headings and text between",
            IM,
            (0, 1),
            "<h1>Intro</h1><p>text</p><h3>Other</h3><h2>Methods</h2>",
        ),
    ),
    table(
        "heading-levels-blind",
        heading_levels(
            "hl-order",
            "B",
            "the headings in the other order: only the levels are read",
            IM,
            (0, 1),
            "<h2>Methods</h2><h1>Intro</h1>",
        ),
        heading_levels(
            "hl-copy",
            "B",
            "a heading written twice: some pairing of copies decides",
            IM,
            (0, 1),
            "<h2>Intro</h2><h2>Methods</h2><h1>Intro</h1>",
        ),
    ),
    table(
        "heading-levels-penalized",
        heading_levels(
            "hl-glued-words",
            "P",
            "white space is read as `present` reads it: a heading with its words run together "
            "is another text",
            ("ALSO SHOWING", "Results"),
            (0, 1),
            "<h1>ALSOSHOWING</h1><h2>Results</h2>",
        ),
        heading_levels(
            "hl-swapped",
            "P",
            "the child above its parent",
            IM,
            (0, 1),
            "<h2>Intro</h2><h1>Methods</h1>",
            why=True,
        ),
        heading_levels(
            "hl-flat",
            "P",
            "a parent and its child at one level",
            IM,
            (0, 1),
            "<h2>Intro</h2><h2>Methods</h2>",
            why=True,
        ),
        heading_levels(
            "hl-split",
            "P",
            "two headings at one level written at two",
            ("Methods", "Data"),
            (0, 0),
            "<h2>Methods</h2><h3>Data</h3>",
            why=True,
        ),
        heading_levels(
            "hl-plain",
            "P",
            "a heading written as a paragraph",
            IM,
            (0, 1),
            "<h1>Intro</h1><p>Methods</p>",
            why=True,
        ),
        heading_levels(
            "hl-bold",
            "P",
            "a heading written as bold text",
            IM,
            (0, 1),
            "<h1>Intro</h1><p><b>Methods</b></p>",
        ),
        heading_levels(
            "hl-markdown-plain",
            "P",
            "a heading written as bold markdown",
            IM,
            (0, 1),
            "# Intro\n\n**Methods**",
            from_markdown=True,
        ),
        heading_levels(
            "hl-missing",
            "P",
            "a heading the page does not have",
            IM,
            (0, 1),
            "<h1>Intro</h1><h2>Results</h2>",
            why=True,
        ),
        heading_levels(
            "hl-one-heading",
            "P",
            "one heading for two texts",
            ("Intro", "Intro and aims"),
            (0, 1),
            "<h1>Intro and aims</h1>",
            why=True,
        ),
        heading_levels(
            "hl-aria",
            "P",
            "an element that is a heading only by its role",
            IM,
            (0, 1),
            "<h1>Intro</h1><div role='heading' aria-level='2'>Methods</div>",
        ),
        heading_levels(
            "hl-hidden", "P", "a heading the page hides", IM, (0, 1), "<h1>Intro</h1><h2 hidden>Methods</h2>"
        ),
        heading_levels(
            "hl-one-of-three",
            "P",
            "one of three out of line",
            IMD,
            (0, 1, 1),
            "<h1>Intro</h1><h2>Methods</h2><h3>Data</h3>",
            why=True,
        ),
    ),
]
