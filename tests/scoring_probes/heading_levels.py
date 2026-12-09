# ruff: noqa: E501
"""Cases for docs/scoring/heading_levels.md."""
from cases import heading_levels, table

IM = ("Intro", "Methods")
IMD = ("Intro", "Methods", "Data")

TABLES = [
    table(
        "heading-levels-ignored",
        heading_levels("hl-pass", "I", "a parent above its child", IM, (0, 1), "<h1>Intro</h1><h2>Methods</h2>"),
        heading_levels("hl-shift", "I", "every level moved down by one", IM, (0, 1), "<h2>Intro</h2><h3>Methods</h3>"),
        heading_levels("hl-gap", "I", "a level skipped between parent and child", IM, (0, 1), "<h1>Intro</h1><h4>Methods</h4>"),
        heading_levels("hl-same", "I", "two headings at one level", ("Methods", "Data"), (0, 0), "<h3>Methods</h3><h3>Data</h3>"),
        heading_levels("hl-three", "I", "a parent and two siblings", IMD, (0, 1, 1), "<h2>Intro</h2><h3>Methods</h3><h3>Data</h3>"),
        heading_levels("hl-markdown", "I", "markdown headings", IM, (0, 1), "# Intro\n\n## Methods", from_markdown=True),
        heading_levels("hl-setext", "I", "markdown headings underlined", IM, (0, 1), "Intro\n=====\n\nMethods\n-------", from_markdown=True),
        heading_levels("hl-folded", "I", "case, a written number and more text after the heading", IM, (0, 1), "<h1>1. INTRO</h1><h2>Methods and data</h2>"),
        heading_levels("hl-between", "I", "other headings and text between", IM, (0, 1), "<h1>Intro</h1><p>text</p><h3>Other</h3><h2>Methods</h2>"),
    ),
    table(
        "heading-levels-blind",
        heading_levels("hl-order", "B", "the headings in the other order: only the levels are read", IM, (0, 1), "<h2>Methods</h2><h1>Intro</h1>"),
        heading_levels("hl-copy", "B", "a heading written twice: some pairing of copies decides", IM, (0, 1), "<h2>Intro</h2><h2>Methods</h2><h1>Intro</h1>"),
    ),
    table(
        "heading-levels-penalized",
        heading_levels("hl-swapped", "P", "the child above its parent", IM, (0, 1), "<h2>Intro</h2><h1>Methods</h1>", why=True),
        heading_levels("hl-flat", "P", "a parent and its child at one level", IM, (0, 1), "<h2>Intro</h2><h2>Methods</h2>", why=True),
        heading_levels("hl-split", "P", "two headings at one level written at two", ("Methods", "Data"), (0, 0), "<h2>Methods</h2><h3>Data</h3>", why=True),
        heading_levels("hl-plain", "P", "a heading written as a paragraph", IM, (0, 1), "<h1>Intro</h1><p>Methods</p>", why=True),
        heading_levels("hl-bold", "P", "a heading written as bold text", IM, (0, 1), "<h1>Intro</h1><p><b>Methods</b></p>"),
        heading_levels("hl-markdown-plain", "P", "a heading written as bold markdown", IM, (0, 1), "# Intro\n\n**Methods**", from_markdown=True),
        heading_levels("hl-missing", "P", "a heading the page does not have", IM, (0, 1), "<h1>Intro</h1><h2>Results</h2>", why=True),
        heading_levels("hl-one-heading", "P", "one heading for two texts", ("Intro", "Intro and aims"), (0, 1), "<h1>Intro and aims</h1>", why=True),
        heading_levels("hl-aria", "P", "an element that is a heading only by its role", IM, (0, 1), "<h1>Intro</h1><div role='heading' aria-level='2'>Methods</div>"),
        heading_levels("hl-hidden", "P", "a heading the page hides", IM, (0, 1), "<h1>Intro</h1><h2 hidden>Methods</h2>"),
        heading_levels("hl-one-of-three", "P", "one of three out of line", IMD, (0, 1, 1), "<h1>Intro</h1><h2>Methods</h2><h3>Data</h3>", why=True),
    ),
]
