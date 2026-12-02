# ruff: noqa: E501
"""Cases for docs/scoring/code_block.md."""
from cases import code_block, table

CODE = "def f(x):\n    y = x + 1\n    return y"
F, L = "def f(x):", "return y"

TABLES = [
    table(
        "code-block-ignored",
        code_block("cb-pre", "I", "a `<pre>`", F, L, 3, 3, f"<pre>{CODE}</pre>"),
        code_block("cb-fence", "I", "a `<pre><code>`, what a markdown fence becomes", F, L, 3, 3, f"<pre><code>{CODE}</code></pre>"),
        code_block("cb-code-br", "I", "a `<code>` with line breaks", F, L, 3, 3, "<code>def f(x):<br>    y = x + 1<br>    return y</code>"),
        code_block("cb-spacing", "I", "indentation, white space inside a line and case", F, L, 3, 3, "<pre>DEF  f(x):\ny = x+1\n  Return y</pre>"),
        code_block("cb-trailing", "I", "blank lines after the code", F, L, 3, 3, f"<pre>{CODE}\n\n\n</pre>"),
        code_block("cb-before", "I", "lines before the first line are not counted", F, L, 3, 3, f"<pre># a note\nimport os\n{CODE}</pre>"),
        code_block("cb-bounds", "I", "a count inside wide bounds", F, L, 2, 9, f"<pre>{CODE}</pre>"),
        code_block("cb-a-copy", "I", "one of two blocks is whole", F, L, 3, 3, f"<pre>def f(x):\n    return y</pre><pre>{CODE}</pre>"),
    ),
    table(
        "code-block-blind",
        code_block("cb-wrong-middle", "B", "a wrong line between the first and the last", F, L, 3, 3, "<pre>def f(x):\n    y = 0\n    return y</pre>"),
        code_block("cb-other-code", "B", "other code with the same first and last lines", F, L, 3, 3, "<pre>def f(x):\n    print('hi')\n    return y</pre>"),
    ),
    table(
        "code-block-penalized",
        code_block("cb-paragraph", "P", "code set as paragraphs", F, L, 3, 3, f"<p>{CODE.replace(chr(10), '<br>')}</p>", why=True),
        code_block("cb-raw-newlines", "P", "a `<code>` with raw newlines, which the page draws as one line", F, L, 3, 3, f"<code>{CODE}</code>", why=True),
        code_block("cb-too-short", "P", "fewer lines than the bounds", F, L, 4, 9, f"<pre>{CODE}</pre>", why=True),
        code_block("cb-too-long", "P", "more lines than the bounds: the code runs on", F, "return y", 1, 3, f"<pre>{CODE}\n{CODE}\n{CODE}</pre>"),
        code_block("cb-truncated", "P", "code cut in the middle of its last line", F, L, 2, 3, "<pre>def f(x):\n    y = x + 1\n    ret</pre>", why=True),
        code_block("cb-cut-lines", "P", "code with its last lines missing", F, L, 1, 3, "<pre>def f(x):\n    y = x + 1</pre>"),
        code_block("cb-no-first", "P", "no element holds the first line", F, L, 3, 3, "<pre>y = x + 1\nreturn y</pre>"),
    ),
]
