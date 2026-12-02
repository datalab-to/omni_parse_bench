# `code_block`

**Asks:** a span of code is set as code (a `<pre>` or a `<code>`, which a markdown fence becomes), has the number of
lines the page's code has, and ends with the page's last line. It catches code that a system sets as prose and code that is cut off (a length limit, a
loop).

Family: format (reported beside the headline, like `format`). Reads: `html`. Tests in the dataset: 0.

## Gold example

```json
{"test_type": "code_block", "output_type": "html", "derivation": "authored", "tags": ["code"],
 "args": {"first": {"text": "def total(xs):", "max_diffs": 0},
          "last": {"text": "return s", "max_diffs": 0}},
 "settings": {"min_lines": 4, "max_lines": 6}}
```

- `first` and `last`: the first and the last line of the code, each text with `max_diffs` 0 (no place, no
  `exact_case`). They may be one line when the code has one.
- `min_lines` and `max_lines`: whole numbers, `1 <= min_lines <= max_lines`: the bounds on the number of lines from `first`
  to the end of the code, both inclusive. Give a margin where a system may write a line more or less (a blank line
  inside the code counts as a line).

**Why a test of its own, not a setting of `format`.** `format` asks whether a span of letters carries a mark; this test
reads an element and counts its lines. The types differ in args and settings (a schema row each), so it is a
sibling type in the same family.

## How it reads

**The rule.** Every `<pre>` and every `<code>` that is not inside a `<pre>` is a code element. Its text is read
with its lines: a `<br>` and a newline inside a `<pre>` end a line, and a newline in a `<code>` outside a `<pre>` is
white space, as the page draws it (case cb-raw-newlines). Blank lines at its end are dropped. A line is compared as
`marks.fold` leaves it (case, white space and the character forms unified, cases cb-spacing). The test passes when some
code element has a line equal to `first`, and the lines from it to the end of the element, counted, are from
`min_lines` to `max_lines` and end with `last`. Lines before `first` are not counted (case cb-before); a page with
several code elements passes when any one passes (case cb-a-copy). Code written as paragraphs is not set as code (case cb-paragraph).

The why is the one failure of the nearest code element: `no <pre> or <code> element has '<first>' as a line`, `the
code has <n> lines, not <min> to <max>`, or `its last line is '<line>', not '<last>'`.

## Rules

What the test ignores:

<!-- cases:code-block-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | a `<pre>` | `def f(x):` to `return y`, 3 to 3 lines | `<pre>def f(x):\n    y = x + 1\n    return y</pre>` | pass | `cb-pre` |
| I | a `<pre><code>`, what a markdown fence becomes | `def f(x):` to `return y`, 3 to 3 lines | `<pre><code>def f(x):\n    y = x + 1\n    return y</code></pre>` | pass | `cb-fence` |
| I | a `<code>` with line breaks | `def f(x):` to `return y`, 3 to 3 lines | `<code>def f(x):<br>    y = x + 1<br>    return y</code>` | pass | `cb-code-br` |
| I | indentation, white space inside a line and case | `def f(x):` to `return y`, 3 to 3 lines | `<pre>DEF  f(x):\ny = x+1\n  Return y</pre>` | pass | `cb-spacing` |
| I | blank lines after the code | `def f(x):` to `return y`, 3 to 3 lines | `<pre>def f(x):\n    y = x + 1\n    return y\n\n\n</pre>` | pass | `cb-trailing` |
| I | lines before the first line are not counted | `def f(x):` to `return y`, 3 to 3 lines | `<pre># a note\nimport os\ndef f(x):\n    y = x + 1\n    return y</pre>` | pass | `cb-before` |
| I | a count inside wide bounds | `def f(x):` to `return y`, 2 to 9 lines | `<pre>def f(x):\n    y = x + 1\n    return y</pre>` | pass | `cb-bounds` |
| I | one of two blocks is whole | `def f(x):` to `return y`, 3 to 3 lines | `<pre>def f(x):\n    return y</pre><pre>def f(x):\n    y = x + 1\n    return y</pre>` | pass | `cb-a-copy` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:code-block-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | a wrong line between the first and the last | `def f(x):` to `return y`, 3 to 3 lines | `<pre>def f(x):\n    y = 0\n    return y</pre>` | pass | `cb-wrong-middle` |
| B | other code with the same first and last lines | `def f(x):` to `return y`, 3 to 3 lines | `<pre>def f(x):\n    print('hi')\n    return y</pre>` | pass | `cb-other-code` |
<!-- /cases -->

What it penalizes:

<!-- cases:code-block-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | code set as paragraphs | `def f(x):` to `return y`, 3 to 3 lines | `<p>def f(x):<br>    y = x + 1<br>    return y</p>` | fail: `no <pre> or <code> element has 'def f(x):' as a line` | `cb-paragraph` |
| P | a `<code>` with raw newlines, which the page draws as one line | `def f(x):` to `return y`, 3 to 3 lines | `<code>def f(x):\n    y = x + 1\n    return y</code>` | fail: `no <pre> or <code> element has 'def f(x):' as a line` | `cb-raw-newlines` |
| P | fewer lines than the bounds | `def f(x):` to `return y`, 4 to 9 lines | `<pre>def f(x):\n    y = x + 1\n    return y</pre>` | fail: `the code has 3 lines, not 4 to 9` | `cb-too-short` |
| P | more lines than the bounds: the code runs on | `def f(x):` to `return y`, 1 to 3 lines | `<pre>def f(x):\n    y = x + 1\n    return y\ndef f(x):\n    y = x + 1\n    return y\ndef f(x):\n    y = x + 1\n    return y</pre>` | fail | `cb-too-long` |
| P | code cut in the middle of its last line | `def f(x):` to `return y`, 2 to 3 lines | `<pre>def f(x):\n    y = x + 1\n    ret</pre>` | fail: `its last line is 'ret', not 'return y'` | `cb-truncated` |
| P | code with its last lines missing | `def f(x):` to `return y`, 1 to 3 lines | `<pre>def f(x):\n    y = x + 1</pre>` | fail | `cb-cut-lines` |
| P | no element holds the first line | `def f(x):` to `return y`, 3 to 3 lines | `<pre>y = x + 1\nreturn y</pre>` | fail | `cb-no-first` |
<!-- /cases -->

## Building a test

- **Use it for a block of source code, a command or a configuration** that the page sets apart, with a first and a
  last line a system can be held to; not for a variable name in prose.
- **Take the bounds from the page's own count** with a margin of a line or two, so a system that wraps or joins one
  line is not failed; a count far outside the bounds is a truncation or a run-on.
- **Use a `last` line that is not also a middle line**: the last line compared is the element's own last line, so a
  repeated line is no help.

## Blind spots

- **A wrong line between the first and the last** passes (case cb-wrong-middle): the middle of the code is for a
  `present` test.
- **Other code with the same ends and length** passes (case cb-other-code).

## See also

[format.md](format.md), [list_markers.md](list_markers.md).
