# `list_markers`

<!-- summary:list-markers -->
This test asks whether a numbered list keeps its numbers, as an ordered list or as written bullets.

**Passes:** items `alpha one`, `beta two`, `gamma three`, output as an `<ol>` (case `lm-ol`).

**Fails:** the same items, output as a `<ul>` (case `lm-ul`).

- **Free:** an `<ol>`, written bullets (`1.`, `(1)`, `a)`), case, spacing and more text after an item (case `lm-folded`), and any bullet value.
- **Costs an edit:** nothing: items are matched with `max_diffs` 0.
- **Always fails:** a bulleted list, a dash or no bullet, a missing item, and items in another order.
<!-- /summary -->

**Asks:** a numbered list keeps its numbers: each of its items is an item of an `<ol>`, or starts with a written
bullet (`1.`, `(1)`, `a)`), and is not collapsed into a bulleted list or plain paragraphs.

Family: format (reported beside the headline, like `format`). Reads: `html`. Tests in the dataset: <!-- count:type.list_markers -->0<!-- /count -->.

The container propositions that govern it, in [laws.md section 7b](laws.md#7b-containers-tables-format-and-layout): [A heading or an item begins after its marker](laws.md#a-heading-or-an-item-begins-after-its-marker); [A numbered item has a numeral bullet](laws.md#a-numbered-item-has-a-numeral-bullet).

## Gold example

```json
{"test_type": "list_markers", "output_type": "html", "derivation": "authored", "tags": ["list"],
 "args": {"items": [{"text": "Wash the sample twice", "max_diffs": 0},
                    {"text": "Dry it at 60 C", "max_diffs": 0},
                    {"text": "Weigh it", "max_diffs": 0}]},
 "settings": {}}
```

- `items`: the texts of the list's items, two or more, without their bullets, in reading order; each is text with
  `max_diffs` 0 (no place, no `exact_case`). A text is the beginning of the item, as long as the gold needs to find it
  (the item may go on).
- No settings.

**Why a test of its own, not a setting of `format`.** `format` asks whether one span carries a mark (bold, a script)
and reads a context of three texts; this test reads a list of items and the structure around them (an `<ol>`, a
bullet before each). The two have different args and different settings, and the schema table
([schema.md](schema.md)) has a row for each, so a list test is a sibling type in the same family, not a third
setting beside `marks` and `absent`.

## How it reads

**The rule.** The output is read as lines in order: a block element or `<br>` ends a line, and a line that opens no bullet continues the item before it with a blank in its place (cases lm-br-in-li, lm-br-in-marked-p, lm-br-before-unmarked-item), a `<br>` right after a hyphen that follows a letter being a word wrapped at a line end, read as `present` reads it (case lm-wrap-break), and so does a newline inside a block when a written bullet or a bullet follows it (markdown writes a numbered list as one paragraph with a newline between the items, and `markdown.to_html` keeps it so, because a bullet is page text; cases lm-newlines, lm-dash-newlines, lm-unmarked-newlines), hidden markup is
dropped, and white space is squeezed. For each item in turn, a line after the one that held the previous item must
begin with the item's text, compared as `present` reads it (the same chain: case, character forms, footnote
marks and wrapped words folded; white space is read; the item may continue after its text), after no text but a leading run of bullets, other symbols and written bullets, of any length (several bullets may stack, case lm-stacked-bullets). The item is numbered when its line is the first of an `<li>` whose
nearest list is an `<ol>` (case lm-ol), or when what stands before its text is a run of written bullets (cases lm-dot,
lm-paren, lm-letter, lm-lines, lm-newlines), also inside a `<ul>` (case lm-in-ul). The test passes when every item is found,
in order, and numbered.

A written bullet is a number of one to three digits, one letter, or a Roman numeral of two to six letters, followed by `.` or `)`, or in
parentheses, or a number in brackets: `1.`, `1)`, `(1)`, `[1]`, `a)`, `a.`, `(a)`, `iv.`. Its value is never read: `7.`
before the first item, or `3.` before each, is as good as `1.`, `2.` (cases lm-renumbered, lm-wrong-numbers). The markdown unordered list bullets are `-`, `+`, `*`, and the wrap hyphens at a line break are `-`, `‐`, `‑`, `‒`, `–`, `—`, soft hyphen, `﹣`, `－` (minus `−` is no wrap).

## Rules

What the test ignores:

<!-- cases:list-markers-ignored -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| I | an item broken at a line end, written with a hyphen and a space | `the introduction`, `beta two` | `<ol><li>the introduc- tion</li><li>beta two</li></ol>` | pass | `lm-wrap-flat` |
| I | a line break inside an item is a blank, as in every other type | `hello world`, `second item` | `<ol><li>hello<br>world</li><li>second item</li></ol>` | pass | `lm-br-in-li` (M704) |
| I | a line break inside a written item is a blank | `hello world`, `second item` | `<p>1. hello<br>world<br>2. second item</p>` | pass | `lm-br-in-marked-p` (M704) |
| P | a line after a break that opens no bullet continues the item: the second item is not a line of its own, so it is not numbered | `hello`, `second item` | `<p>1. hello<br>second item</p>` | fail | `lm-br-before-unmarked-item` (M704) |
| I | an item broken at a line end by a `<br>` after a hyphen is one item, as `present` reads the wrap | `Introduction`, `Next` | `<ol><li>Introduc-<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-break` |
| I | a hyphen-final item before a marked line: the wrap never swallows the next bullet | `Alpha-`, `Beta` | `<p>1. Alpha-<br>2. Beta</p>` | pass | `lm-wrap-marker` |
| I | a wrap at a `<br>` after U+2010 is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc‐<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-u2010` |
| I | a wrap at a `<br>` after U+2011 is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc‑<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-u2011` |
| I | a wrap at a `<br>` after an en dash is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc–<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-endash` |
| I | a wrap at a `<br>` after a soft hyphen is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc­<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-shy` |
| I | a wrap at a `<br>` after U+2012 is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc‒<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-u2012` |
| I | a wrap at a `<br>` after an em dash is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc—<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-emdash` |
| I | a wrap at a `<br>` after U+FE63 is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc﹣<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-fe63` |
| I | a wrap at a `<br>` after U+FF0D is one item, as `present` reads it | `Introduction`, `Next` | `<ol><li>Introduc－<br>tion</li><li>Next</li></ol>` | pass | `lm-wrap-ff0d` |
| P | a minus sign at a `<br>` is no wrap, as for `present` | `Introduction` | `<ol><li>Introduc−<br>tion</li></ol>` | fail | `lm-wrap-minus` |
| I | a footnote mark inside an item is no text | `alpha one`, `beta two` | `<ol><li>alpha<sup>1</sup> one</li><li>beta two</li></ol>` | pass | `lm-footnote-mark` |
| I | an ordered list | `alpha one`, `beta two`, `gamma three` | `<ol><li>alpha one</li><li>beta two</li><li>gamma three</li></ol>` | pass | `lm-ol` |
| I | items that start `1.` | `alpha one`, `beta two`, `gamma three` | `<p>1. alpha one</p><p>2. beta two</p><p>3. gamma three</p>` | pass | `lm-dot` |
| I | items that start `(1)` | `alpha one`, `beta two`, `gamma three` | `<p>(1) alpha one</p><p>(2) beta two</p><p>(3) gamma three</p>` | pass | `lm-paren` |
| I | items that start `a)` | `alpha one`, `beta two`, `gamma three` | `<p>a) alpha one</p><p>b) beta two</p><p>c) gamma three</p>` | pass | `lm-letter` |
| I | items that start with several written bullets, `(iii) (a) (1)`: bullets are not counted in characters | `alpha one`, `beta two`, `gamma three` | `<p>(iii) (a) (1) alpha one</p><p>(iv) (b) (2) beta two</p><p>(v) (c) (3) gamma three</p>` | pass | `lm-stacked-markers` |
| I | items that start `1.`, one line each in one paragraph | `alpha one`, `beta two`, `gamma three` | `<p>1. alpha one<br>2. beta two<br>3. gamma three</p>` | pass | `lm-lines` |
| P | in-block newlines are blanks (laws.md ~984) and mid-line `2.` is text (D12), so one line holds only one item | `alpha one`, `beta two`, `gamma three` | `<p>1. alpha one\n2. beta two\n3. gamma three</p>` | fail: `item 2 'beta two' is not on a line after the previous item's` | `lm-newlines` |
| I | other numbers: the value of a bullet is not read | `alpha one`, `beta two`, `gamma three` | `<p>7. alpha one</p><p>7. beta two</p><p>2) gamma three</p>` | pass | `lm-renumbered` |
| I | written numbers in a bulleted list element | `alpha one`, `beta two`, `gamma three` | `<ul><li>1. alpha one</li><li>2. beta two</li><li>3. gamma three</li></ul>` | pass | `lm-in-ul` |
| I | case, spacing and more text after the item | `alpha one`, `beta two`, `gamma three` | `<ol><li>ALPHA  one, and more</li><li>Beta two.</li><li>gamma three</li></ol>` | pass | `lm-folded` |
<!-- /cases -->

What it does not look at, so a wrong output passes:

<!-- cases:list-markers-blind -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| B | bullets that do not count up | `alpha one`, `beta two`, `gamma three` | `<p>3. alpha one</p><p>3. beta two</p><p>3. gamma three</p>` | pass | `lm-wrong-numbers` |
| B | an `<ol>` whose style hides its numbers | `alpha one`, `beta two`, `gamma three` | `<ol style='list-style-type:none'><li>alpha one</li><li>beta two</li><li>gamma three</li></ol>` | pass | `lm-ol-style-none` |
<!-- /cases -->

What it penalizes:

<!-- cases:list-markers-penalized -->
| | difference | gold | output | verdict | case |
|---|---|---|---|---|---|
| P | a bulleted list | `alpha one`, `beta two`, `gamma three` | `<ul><li>alpha one</li><li>beta two</li><li>gamma three</li></ul>` | fail: `item 1 'alpha one' is a bullet list item, not numbered` | `lm-ul` |
| P | items that start with a bullet glyph | `alpha one`, `beta two`, `gamma three` | `<p>• alpha one</p><p>• beta two</p><p>• gamma three</p>` | fail: `item 1 'alpha one' is marked '•', not numbered` | `lm-bullet-glyph` |
| P | items that start with a dash | `alpha one`, `beta two`, `gamma three` | `<p>- alpha one</p><p>- beta two</p><p>- gamma three</p>` | fail | `lm-dash` |
| P | items that start with a dash, one paragraph with newlines | `alpha one`, `beta two`, `gamma three` | `<p>- alpha one\n- beta two\n- gamma three</p>` | fail: `item 1 'alpha one' is marked '-', not numbered` | `lm-dash-newlines` |
| P | items with no bullet, one paragraph with newlines | `alpha one`, `beta two`, `gamma three` | `<p>alpha one\nbeta two\ngamma three</p>` | fail: `item 1 'alpha one' is unmarked, not numbered` | `lm-unmarked-newlines` |
| P | items with no bullet | `alpha one`, `beta two`, `gamma three` | `<p>alpha one</p><p>beta two</p><p>gamma three</p>` | fail: `item 1 'alpha one' is unmarked, not numbered` | `lm-unmarked` |
| P | one item of a numbered list is a bullet | `alpha one`, `beta two`, `gamma three` | `<p>1. alpha one</p><p>- beta two</p><p>3. gamma three</p>` | fail | `lm-one-bullet` |
| P | an item that is not there | `alpha one`, `beta two`, `gamma three` | `<ol><li>alpha one</li><li>beta two</li></ol>` | fail: `item 3 'gamma three' is not on a line after the previous item's` | `lm-missing` |
| P | items in another order | `alpha one`, `beta two`, `gamma three` | `<ol><li>beta two</li><li>alpha one</li><li>gamma three</li></ol>` | fail: `item 2 'beta two' is not on a line after the previous item's` | `lm-order` |
| P | text before an item's own text is no bullet | `alpha one`, `beta two`, `gamma three` | `<ol><li>the alpha one</li><li>beta two</li><li>gamma three</li></ol>` | fail | `lm-prefix-word` |
| P | an ordered list the page hides | `alpha one`, `beta two`, `gamma three` | `<ol hidden><li>alpha one</li><li>beta two</li><li>gamma three</li></ol><ul><li>alpha one</li><li>beta two</li><li>gamma three</li></ul>` | fail | `lm-hidden` |
<!-- /cases -->

## Building a test

- **Use it for a list the page prints with numbers or letters** (a procedure, an enumerated clause), not for a
  bulleted one, a reference list or a numbered heading.
- **Give the items' own words, not their numbers.** A gold item that begins with its bullet finds no line.
- **Give every item of the list**, or at least its first two and its last: the test passes only when every item
  it names is numbered, so a list that a system numbers for some items and bullets for others fails.

## Blind spots

- **Numbers that do not count up** pass (case lm-wrong-numbers): the test asks whether the list kept numbers, and the
  value of a bullet is for a text test.
- **An `<ol>` whose style hides its numbers** passes (case lm-ol-style-none): a style sheet is not read.

## Why it fails

The why reads `item <n> '<text>' is a bullet list item, not numbered`, `... is marked '<marker>', not numbered`,
`... is unmarked, not numbered`, or `item <n> '<text>' is not on a line after the previous item's`.

Each reason is the text a failed test records, with `{x}` for text from the page or the gold and `{n}` for a number ([reading a reason](README.md#reading-a-reason)). The rule column links to the section that explains it.

<!-- why:list-markers -->
| reason | rule | cases |
|---|---|---|
| `item {n} {x} is {how}, not numbered` | [How it reads](#how-it-reads) | `lm-ul`, `lm-bullet-glyph`, `lm-dash`, `lm-dash-newlines`, `lm-unmarked-newlines` (+3 more) |
| `item {n} {x} is not on a line after the previous item's` | [How it reads](#how-it-reads) | `lm-br-before-unmarked-item`, `lm-wrap-minus`, `lm-newlines`, `lm-missing`, `lm-order` (+1 more) |
<!-- /why -->

## See also

[format.md](format.md).
