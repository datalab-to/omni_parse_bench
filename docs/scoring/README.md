# Scoring reference

These pages say what each test of the benchmark checks: what it ignores, what it penalizes, and what it cannot
see. [design.md](../design.md) says why the tests are built this way. Every rule shown in a table here is a small
case that is run against the scorer in CI.

## Contents

- [How a score is built](#how-a-score-is-built): pass or fail, the family score, the headline.
- [Terms](#terms), [How to read the tables](#how-to-read-the-tables) and [Reading a reason](#reading-a-reason).
- [What the tests cannot see](#what-the-tests-cannot-see) and [Empty output](#empty-output).
- Test types, by family (each page opens with an example, then the rules and the reasons it fails):
  - Text: [present-text.md](present-text.md), [present-number.md](present-number.md),
    [present-latex.md](present-latex.md), [present-absent.md](present-absent.md), [order.md](order.md),
    [repeat.md](repeat.md), [verbatim.md](verbatim.md), [no_excess_repeats.md](no_excess_repeats.md), [no_invented_text.md](no_invented_text.md),
    [page_near_empty.md](page_near_empty.md).
  - Tables: [table_cell.md](table_cell.md), [max_tables.md](max_tables.md), [empty_cell_ratio.md](empty_cell_ratio.md),
    [no_block_in_cell.md](no_block_in_cell.md).
  - Layout: [layout_kind.md](layout_kind.md), [layout_absent.md](layout_absent.md).
  - Format: [format.md](format.md), [list_markers.md](list_markers.md), [heading_levels.md](heading_levels.md).
  - Figure (figure transcription): [figure_text.md](figure_text.md), [min_alt_images.md](min_alt_images.md).
- Concepts:
  - [chain.md](chain.md): the chain (Id, Text, Cased, Words), the one distance, and the rules that decide a text
    match, each a named rule.
  - [reader.md](reader.md): the reader behind the text views: what it drops (hidden text, alt text), cells, tokens,
    scripts and quantities, and the rules that read them.
  - [equiv.md](equiv.md): a test's own equivalent characters.
  - [principles.md](principles.md): the principles the scorer and the gold keep, each with its source and what
    enforces it (tests, relations, lint).
  - [schema.md](schema.md): the claim contract, one row per test type, its quantifier and its gate on an empty
    output; what `order`, the `verbatim` region and the label order add.
- [Not covered](#not-covered).
- For contributors, in [docs/contributors](../contributors/): [style.md](../contributors/style.md) (how these pages
  are written and kept true), [internals.md](../contributors/internals.md) (how an output becomes the text the
  tests read), [design-deltas.md](../contributors/design-deltas.md) (the places where the scorer reads a rule in a
  particular way, with the reason) and [building-tests.md](../contributors/building-tests.md).

## How a score is built

1. **A test passes or fails.** Nothing is partial and nothing is weighted. A test that fails has a short reason
   (its why), kept with the run's results in `unit_tests/details/<page_id>.jsonl` ([API.md](../API.md)).
2. **A family score is the share of its tests that pass.** A test's family is a function of its test type alone (`vocab.FAMILIES`), never of an arg: `figure_text` is a figure test and `present` a text test, whatever either reads (M524). Text, tables and layout are headline families; format is an auxiliary family.
3. **The headline is the plain mean of the headline family scores.** Each family weighs a third, however many tests it
   has. A run over part of the dataset averages the headline families it holds; when it holds none, it
   averages the families it has, format included.

| test type | asks | family | tests in the dataset | page |
|---|---|---|---:|---|
| `present`, text arg | this string is on the page | text | <!-- count:type.present_text -->36,623<!-- /count --> | [present-text.md](present-text.md) |
| `present`, number arg | this number is on the page | text | <!-- count:type.present_number -->13,803<!-- /count --> | [present-number.md](present-number.md) |
| `present`, latex arg | this equation is in the page's math | text | <!-- count:type.present_latex -->6,365<!-- /count --> | [present-latex.md](present-latex.md) |
| `order` | this string comes before that one | text | <!-- count:type.order -->13,831<!-- /count --> | [order.md](order.md) |
| `repeat` | this line appears exactly N times | text | <!-- count:type.repeat -->10,339<!-- /count --> | [repeat.md](repeat.md) |
| `page_near_empty` | a blank page holds at most N characters | text | <!-- count:type.page_near_empty -->775<!-- /count --> | [page_near_empty.md](page_near_empty.md) |
| `verbatim` | the text between two anchors is this, verbatim within the test's edit budget | text | <!-- count:type.verbatim -->6,271<!-- /count --> | [verbatim.md](verbatim.md) |
| `no_excess_repeats` | no passage is repeated more often than the page prints its words | text | <!-- count:type.no_excess_repeats -->3,225<!-- /count --> | [no_excess_repeats.md](no_excess_repeats.md) |
| `no_invented_text` | no run of 40 letters of the output is text the page does not hold | text | <!-- count:type.no_invented_text -->542<!-- /count --> | [no_invented_text.md](no_invented_text.md) |
| `present`, `{"absent": true}` | a reading the page does not print is not in the output | text | <!-- count:type.present_absent -->973<!-- /count --> | [present-absent.md](present-absent.md) |
| `table_cell` | a table has this cell, with these neighbors and headings | tables | <!-- count:type.table_cell -->24,349<!-- /count --> | [table_cell.md](table_cell.md) |
| `max_tables` | the output holds no more than N tables | tables | <!-- count:type.max_tables -->661<!-- /count --> | [max_tables.md](max_tables.md) |
| `empty_cell_ratio` | each table of 20 or more cells is not mostly empty cells | tables | <!-- count:type.empty_cell_ratio -->608<!-- /count --> | [empty_cell_ratio.md](empty_cell_ratio.md) |
| `no_block_in_cell` | no cell holds block markup | tables | <!-- count:type.no_block_in_cell -->858<!-- /count --> | [no_block_in_cell.md](no_block_in_cell.md) |
| `heading_levels` | these headings keep their relative levels: a parent above its child, siblings at one level | format | <!-- count:type.heading_levels -->220<!-- /count --> | [heading_levels.md](heading_levels.md) |
| `layout_kind` | the layout block on this line has this label | layout | <!-- count:type.layout_kind -->12,110<!-- /count --> | [layout_kind.md](layout_kind.md) |
| `layout_absent` | no layout block on the page has one of these labels | layout | <!-- count:type.layout_absent -->1,737<!-- /count --> | [layout_absent.md](layout_absent.md) |
| `format` | this span carries (or lacks) these marks | format | <!-- count:type.format -->6,989<!-- /count --> | [format.md](format.md) |
| `list_markers` | a numbered list keeps its numbers (an ordered list, or written markers) | format | <!-- count:type.list_markers -->0<!-- /count --> | [list_markers.md](list_markers.md) |
| `figure_text` | text printed inside a figure is found, in the page text or in an image's alt text | figure | <!-- count:type.figure_text -->686<!-- /count --> | [figure_text.md](figure_text.md) |
| `min_alt_images` | at least N images carry alt text | figure | <!-- count:type.min_alt_images -->0<!-- /count --> | [min_alt_images.md](min_alt_images.md) |

Counts are of the published dataset: <!-- count:tests -->140,965<!-- /count --> tests on <!-- count:pages -->7,089<!-- /count --> pages. Every row but `layout_kind` and
`layout_absent` reads the page's `html` output; those two read its `blocks`.

<!-- cases:readme-scoring -->
| rule | input | reads as | case |
|---|---|---|---|
| the headline is the mean of the family scores | text 3 of 4 passed, tables 0 of 1, layout 1 of 1 | `headline 0.58 (text 0.75, tables 0.00, layout 1.00)` | `score-headline` |
| a run without a family averages the families it has | text 1 of 2 passed, layout 1 of 1 | `headline 0.75 (text 0.50, layout 1.00)` | `score-subset` |
| an output the system did not give fails the tests that read it | html only, for a text, a table and a layout test | `pass; fail: no tables found; fail: no blocks output` | `score-missing-output` |
| an output of the wrong shape fails the tests that read it | html that is not a string, no blocks | `fail: malformed html output; fail: malformed html output; fail: no blocks output` | `score-malformed` |
| a failed page (refused, crashed, wrong shape) fails every test | the same three tests | `fail: no html output; fail: no html output; fail: no blocks output` | `score-failed-page` |
<!-- /cases -->

What this means for a reader of scores:

- **A test type's weight follows its count inside its family.** The text family has <!-- count:family.text -->92,747<!-- /count --> tests, of which <!-- count:type.present_latex -->6,365<!-- /count -->
  are equations, so equations are about <!-- count:share.latex_of_text -->7%<!-- /count --> of the text score and about <!-- count:share.latex_of_headline -->2.3%<!-- /count --> of the headline.
- **The headline is not the share of all tests passed.** A system that passes only the layout tests has a
  headline of 33.3% but passes <!-- count:share.layout_of_tests -->9.8%<!-- /count --> of the tests. One that passes only the equation tests has a headline of <!-- count:share.latex_of_headline -->2.3%<!-- /count -->
  and passes <!-- count:share.latex_of_tests -->4.5%<!-- /count --> of the tests.
- **A missing output costs only the tests that read it.** The scorer gives a system with no layout output 0 on
  layout, which is a third of its headline. The leaderboard shows no headline for such a system and lists its text
  and table scores apart ([leaderboard](../leaderboard.md#no-layout-output-no-headline)).
- **A failed page costs its tests, nothing more.** A page the system refused or could not answer, or answered in
  the wrong shape, counts with every test failed.
- **Tests of one document are graded on their own but often fail together** (one misread table fails many cells).
  The summary counts `documents` next to `tests`; a score over few documents says less than its test count.

## Terms

These terms mean one thing on every page.

- **gold**: what a test asks for (a string, a number, an equation, a label), written from the page.
- **output**: what a system returned for a page: `html`, and `blocks` for layout. A failed page has none.
- **test**: one check with a gold. It passes or fails. A **test type** is a kind of test (`present`, `order`, ...).
- **budget**: `max_diffs`, the number of edits a text test allows. An **edit** is one grapheme cluster
  substituted, inserted or deleted, or two adjacent ones swapped.
- **scoring point**: where on the chain the gold and the output are read: Id, Text, Cased or Words (below).
- **the chain**: the gold and the output are read as tokens by one reader and compared at one scoring point of
  Id < Text < Cased < Words, by one edit distance ([chain.md](chain.md)).
  - Text folds typography (dashes, quotes, ligatures, full-width digits, leaders) and reads math as text.
  - Cased frees a line break (a block break only beside punctuation or a symbol) and the gold's spaces. Footnote marks are free at every point unless a test turns `marks_free` off.
  - Words also folds case. An arg with `exact_case` is read at Cased instead.
  - Diacritics, punctuation and digits are kept at every point.
  - A quantity (`$5.00`, `4.8%`, `10kg`) matches only its own spelling.
- **equiv**: a test's own equivalent characters, an optional arg of `present`, `order`, `repeat` and `table_cell`
  that makes the letters of a class equal for that test only ([equiv.md](equiv.md)).
- **the space charge**: a space between two letters or digits costs one edit, whichever side lacks it
  (`TotalDue` against `Total Due`). A space beside punctuation or a symbol is free both ways.
- **the why**: the short reason a failed test records.

## How to read the tables

Each row is one case: a gold (what the test asks for), an output (the html a system returned), and the verdict
the scorer gives. An output written without tags is run as `<p>output</p>`. `md` is `max_diffs`, the number of
character edits a text test allows. The first column says what the row shows:

- **I** (ignored): the output is right, and the difference from the gold does not change the verdict.
- **B** (blind): the output is wrong, but the test does not look at the difference, so it passes.
- **P** (penalized): the difference makes the test fail.

The last column names the case. The same name appears in [observed.txt](../../tests/scoring_probes/observed.txt)
and in the case files under [tests/scoring_probes](../../tests/scoring_probes/).

## Reading a reason

A failed test records a short reason (its why). Each type page ends with a table of the reasons its tests give,
each with the rule it comes from and the cases that show it. A reason is written as a template:

- `{x}` is text from the page or the gold, quoted and often cut short.
- `{n}` is a number, such as an edit budget, a count or a position.
- A name in braces (`{point}`, `{relation}`, `{label}`) is one of a small fixed set of words.
- A reason that begins `[chain]` names the rules whose removal alone would have passed the test when the scorer is
  run with `OPB_EXPLAIN=1` (such as `[word_edges]` or `[qty_atomic]`); a grading run writes `[chain]`.
- A test can give several reasons joined with `; `, and a trailing `(and {n} more)` counts the ones left out; each
  reason is listed once.

Two reasons belong to every test type. A test whose output is missing or has the wrong shape fails with one of
these, before any rule is read:

<!-- why:readme-scoring -->
| reason | rule | cases |
|---|---|---|
| `no {output} output` | [How a score is built](#how-a-score-is-built) | `score-failed-page` |
| `malformed {output} output: {detail}` | [How a score is built](#how-a-score-is-built) | `score-malformed` |
<!-- /why -->

## What the tests cannot see

| blind spot | example | test types | shown by |
|---|---|---|---|
| where on the page the string is | `42` is found in `Page 42 of 100` | `present`, `repeat` | (case num-context) |
| styling | bold and italic are dropped; a struck run of any length is optional: a positive claim passes if the page read as printed or without its struck text satisfies it (reader.md) | every html test but `format` | (case text-strike) |
| table structure, outside `table_cell` | two adjacent cells read as one string | `present`, `order` | (case text-table-flat) |
| image alt text | a figure's label written only as an image's `alt` is not found, and an `absent` test passes on one; only `figure_text` reads alt text (and `min_alt_images` counts it) | every html test but `figure_text` and `min_alt_images` | (case ft-absent-in-alt) |
| the slack of an edit budget | with 1 edit, `ab` is found in `a` | `present` | (case text-short-fuzzy) |
| letters around an equation | `xy` is found in `$wxy$` | `present` (latex) | (case tex-letter-beside) |
| unknown LaTeX commands | `x+y` is found in `$x+\foo y$` | `present` (latex) | (case tex-unknown-macro) |
| a second copy elsewhere | `Alpha` before `Beta` passes on `Beta Alpha Beta` | `order` | (case ord-any-pair) |
| a marked copy elsewhere | a bold test passes on a page with one plain and one bold copy of its phrase | `format` | (case fm-a-copy) |
| the text of a layout block | a block with the right label and box passes, whatever its text | `layout_kind` | (case lay-text-unread) |
| one block for the whole page | a page-sized `table` block passes every `table` test | `layout_kind` | (case lay-page-block) |
| extra content | a loop that repeats the string passes; only `repeat` caps a count, `verbatim` a closed stretch and `no_excess_repeats` a page's repeats | all but `repeat`, `verbatim` and `no_excess_repeats` | (case text-loop) |

## Empty output

A test that only says what the output must not hold (`absent`, `no_excess_repeats`, `no_invented_text`, `layout_absent`, `max_tables`,
`empty_cell_ratio`, `no_block_in_cell`) passes an output with nothing in it: html with no character a reader sees
outside image descriptions (as `page_near_empty` counts), or no block at all. Nothing written is nothing wrong
written, on a blank page or not. (`no_invented_text` still fails an output with some letters but under a quarter of the page's.) Every other test type needs its text, cell, anchor or label and fails an empty
output. A page is blank when its gold holds a `page_near_empty` test or declares `"blank": true` (a field of the gold
file, beside `tests`); on a blank page an output with no `blocks` is read as no blocks, so the layout tests see an empty
list (a system that returns only text is not failed for what it has no way to say about a page with nothing on it). A
page with no output at all, a failed page, fails every test. So an empty output, on a page that is not blank, passes
the negative tests and `page_near_empty` (and a `verbatim` test with no anchor and no content, which asks the page to
be blank), and fails every other test. Each type's page gives its cases.

## Degenerate output

Law `bounded_pages`: grading a page costs a bounded amount whatever the output holds. An output is *degenerate* when its raw text is over 1,000,000 characters, its read text (the output without its tags and comments) is over 200,000 characters, its elements nest deeper than 200, or it holds more than 50,000 elements (every start tag, table cells included), or it leaves more than 2,000 start tags of one formatting element (`b`, `i`, `a`, `s`, `u`, `em`, `strong`, `font`, `code`, `small`, `big`, `tt`) without an end tag (the html parser costs the square of them: 0.2 s at 2,000, 2.7 s at 8,000, 18 s at 20,000), or its braces `{ }` nest deeper than 200 (a linear scan of the raw text; math nested more than 64 groups is not read, and a page of `$^{x^{x…}}$` 49,000 deep cost 39 CPU seconds and 827 MB to read), or the text that `no_excess_repeats` reads (the text view without figures, image text and math) is 20,000 characters or more and one run of 16 consecutive words of it occurs 500 times or more (the words are those of `no_excess_repeats`: letters, digits and marks, a Han or kana character a word of its own). This check parses the page once, after the other caps. The measured basis, over every page of the published runs: a faithful output of 20,000 characters of text or more repeats one such run at most 88 times (a margin of 5.7), while the sheets of map labels that repeat one 521 to 868 times are all under 17,000 characters; the loops that cost minutes write one thousands of times (106 of the 117 slowest pages are over the caps). The reason names the count: `degenerate output: a 16-word passage written N times`. A degenerate output fails every test of its page, tests that ask for absence and guards included, with the reason `degenerate output: <the cap>`. The check is one linear scan of the raw text, run before any reading of the page, so it costs the same for any output. The caps sit above every page of the published runs (the largest has 129K characters of text, nesting of 43, 46,903 elements and 503K raw characters): only loops reach them. Writing the right words into a degenerate output does not rescue it (relations M479 to M481, M489 and M490).

### Measured cost at the caps

Grading cost grows linearly with the size of the output on every adversarial family the release was measured on (law `bounded_pages`); no quadratic path was found. The worst page of each family inside the caps (32,000 tokens of text, or up to 48,000 elements) was graded against every kind of test (829 family and test pairs) on one idle core of a cloud pod, about 2.5 times slower than a laptop core. Each row is the slowest test of the family and its seconds of CPU. Peak memory was at most 0.44 GB.

| Family (what the page is) | Slowest test | CPU seconds |
|---|---|---|
| `math`: 16,000 inline `$x_i$` spans | `verbatim` | 20.0 |
| `br`: a line break after every few words | blank-field (`present_blank_after`) | 19.3 |
| `cellwall`: one table row of 8,000 cells | blank-field (`present_blank_after`) | 18.7 |
| `rowwall`: a table of 16,000 rows | table cell (`section`) | 13.9 |
| `dot_leaders`: a leader after every word | `verbatim` | 13.6 |
| `raised_glyph`: a raised glyph after every word | `verbatim` | 11.0 |
| `echo_paras`, `echo`, `struck`, `bigcell`, `headings` | `verbatim_region`, `present` (k=2), blank-field | 9.4 to 9.9 |
| every other family (numbers, marks, glyphs, figures, nested tables, lists, inline markup) | any | 6.2 or less |

A page at the caps costs at most about 20 CPU seconds on the pod.

### Measured cost of a whole page

The table above is one test on one adversarial page. A page is graded by all its tests (about a hundred), so its cost is measured over every page of the published runs (59 runs, on the pod):

- The slowest real page takes 45.7 s (`synth_exact` Polish, a loop that repeats a passage 311 times, under the loop cap of 500).
- Six real pages take 20 to 46 s: three dense newspaper pages and three loops under the loop cap. Every other page takes 13 s or less.
- On the adversarial families, no test takes more than 20.0 s (table above) and none is killed at the time limit; memory stays at 0.44 GB or less.
- The guard (law `bounded_pages`) catches 671 outputs of the published runs and no faithful one: every output it catches is a loop.

## Not covered

These pages do not show:

- how a run's `coverage` is computed (outside this repository);
- the full lists of arrow and space characters that fold treats as one, and of the html tags that end a line;
- whether a nested table's rows also count in the outer table, and that a table split over two `<table>`
  elements is two tables whose relations do not cross;
- how providers handle a rotated or cropped page for `layout_kind` places;
- which unit test pins which rule;
- counts by suite, by `max_diffs` and by table role.
