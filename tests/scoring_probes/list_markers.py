# ruff: noqa: E501
"""Cases for docs/scoring/list_markers.md."""
from cases import list_markers, table

AB = ("alpha one", "beta two", "gamma three")

TABLES = [
    table(
        "list-markers-ignored",
        list_markers("lm-ol", "I", "an ordered list", AB, "<ol><li>alpha one</li><li>beta two</li><li>gamma three</li></ol>"),
        list_markers("lm-dot", "I", "items that start `1.`", AB, "<p>1. alpha one</p><p>2. beta two</p><p>3. gamma three</p>"),
        list_markers("lm-paren", "I", "items that start `(1)`", AB, "<p>(1) alpha one</p><p>(2) beta two</p><p>(3) gamma three</p>"),
        list_markers("lm-letter", "I", "items that start `a)`", AB, "<p>a) alpha one</p><p>b) beta two</p><p>c) gamma three</p>"),
        list_markers("lm-lines", "I", "items that start `1.`, one line each in one paragraph", AB, "<p>1. alpha one<br>2. beta two<br>3. gamma three</p>"),
        list_markers("lm-newlines", "I", "items that start `1.`, one line each in one paragraph with a newline between them, what markdown writes", AB, "<p>1. alpha one\n2. beta two\n3. gamma three</p>"),
        list_markers("lm-renumbered", "I", "other numbers: the value of a marker is not read", AB, "<p>7. alpha one</p><p>7. beta two</p><p>2) gamma three</p>"),
        list_markers("lm-in-ul", "I", "written numbers in a bulleted list element", AB, "<ul><li>1. alpha one</li><li>2. beta two</li><li>3. gamma three</li></ul>"),
        list_markers("lm-folded", "I", "case, spacing and more text after the item", AB, "<ol><li>ALPHA  one, and more</li><li>Beta two.</li><li>gamma three</li></ol>"),
    ),
    table(
        "list-markers-blind",
        list_markers("lm-wrong-numbers", "B", "markers that do not count up", AB, "<p>3. alpha one</p><p>3. beta two</p><p>3. gamma three</p>"),
        list_markers("lm-ol-style-none", "B", "an `<ol>` whose style hides its numbers", AB, "<ol style='list-style-type:none'><li>alpha one</li><li>beta two</li><li>gamma three</li></ol>"),
    ),
    table(
        "list-markers-penalized",
        list_markers("lm-ul", "P", "a bulleted list", AB, "<ul><li>alpha one</li><li>beta two</li><li>gamma three</li></ul>", why=True),
        list_markers("lm-bullet-glyph", "P", "items that start with a bullet glyph", AB, "<p>• alpha one</p><p>• beta two</p><p>• gamma three</p>", why=True),
        list_markers("lm-dash", "P", "items that start with a dash", AB, "<p>- alpha one</p><p>- beta two</p><p>- gamma three</p>"),
        list_markers("lm-dash-newlines", "P", "items that start with a dash, one paragraph with newlines", AB, "<p>- alpha one\n- beta two\n- gamma three</p>", why=True),
        list_markers("lm-unmarked-newlines", "P", "items with no marker, one paragraph with newlines", AB, "<p>alpha one\nbeta two\ngamma three</p>", why=True),
        list_markers("lm-unmarked", "P", "items with no marker", AB, "<p>alpha one</p><p>beta two</p><p>gamma three</p>", why=True),
        list_markers("lm-one-bullet", "P", "one item of a numbered list is a bullet", AB, "<p>1. alpha one</p><p>- beta two</p><p>3. gamma three</p>"),
        list_markers("lm-missing", "P", "an item that is not there", AB, "<ol><li>alpha one</li><li>beta two</li></ol>", why=True),
        list_markers("lm-order", "P", "items in another order", AB, "<ol><li>beta two</li><li>alpha one</li><li>gamma three</li></ol>", why=True),
        list_markers("lm-prefix-word", "P", "text before an item's own text is no marker", AB, "<ol><li>the alpha one</li><li>beta two</li><li>gamma three</li></ol>"),
        list_markers("lm-hidden", "P", "an ordered list the page hides", AB, "<ol hidden><li>alpha one</li><li>beta two</li><li>gamma three</li></ol><ul><li>alpha one</li><li>beta two</li><li>gamma three</li></ul>"),
    ),
]
