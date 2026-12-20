# How tests are built

What a test is made of, who decides each part and from what evidence, and how to add tests.
[`design.md`](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/design.md) summarizes the test types and the scoring reference, [`docs/scoring/`](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/scoring/README.md), specifies what each one reads, ignores and penalizes, and
[`tagging.md`](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/tagging.md) describes how tags are assigned.

1. [The mental model](#the-mental-model): what a test checks, and what its tags say;
2. [Terms](#terms): the words used for a test's parts;
3. [One test, read part by part](#one-test-read-part-by-part): a table test, field by field;
4. [Test types and their roles](#test-types-and-their-roles): each test type's roles and settings, and the kinds it accepts;
5. [How each part is decided](#how-each-part-is-decided): who decides a test's type, kinds, content, settings and tags, and from what;
6. [The suites](#the-suites): each suite's test types and derivations; and
7. [Adding tests](#adding-tests): the steps, starting from the vocabulary.

## The mental model

A parser reads a page and returns HTML and, where it can, layout blocks (each a labeled box). Each
page has a gold file of tests. Each test checks one fact about one of those outputs and passes or
fails.

A test has two halves:

- what it checks, and how: its test type, its args and its settings. This half decides the verdict;
  and
- what the content is: its tags. This half only decides which tests a query selects. Grading never
  reads tags.

The first half is written when the test is built, by whoever builds it. The second half is decided
afterwards, from the page and its sources but never from the test, and then checked against the
first.

## Terms

- page: one PDF page or one image. Its id is `<suite>-<name>-p<n>`;
- suite: the collection a page belongs to (`tables_derived`, `olmo_arxiv_math`, ...). It records
  provenance only and is never evidence for a tag;
- gold file: `gold/<page_id>.json`, which holds a page's tests under `tests` (and `"blank": true` on a blank page, one the tests do not say is blank with a `page_near_empty` test);
- test: one fact checked about one page's output. It has seven keys: `id`, `test_type`,
  `output_type`, `derivation`, `tags`, `args` and `settings`;
- test type: the check. One runner function per test type, in its family module under `scorers/unit_tests/` and registered in `runners.TYPES`. A new
  test type is added only when the check differs, never because the content differs;
- arg: one piece of gold content the test compares with the output, such as a sentence, a number,
  an equation or a table cell's text;
- arg role: the part an arg plays in its test's check: `content`, `before`, `after`, `cell`,
  `top_heading`, and so on. The test type fixes which roles exist (`scorers.unit_tests.tests.ARG_ROLES`;
  not `vocab.ROLES`, which are the role tags, such as `heading`);
- arg kind: how an arg is compared. An arg holds exactly one of three keys, `text`, `number` or
  `latex`, and the key is the kind. A `text` arg may also hold `place`, a box per line on the page, and `exact_case`
  (true or false, false when omitted), which keeps case in the comparison; for now only on a `present`
  test's `content`; a `present` (text, absent, latex), `order`, `repeat` (text) or `table_cell` test may also
  hold the arg `equiv`, a list of classes of letters the page cannot tell apart
  ([scoring/equiv.md](../scoring/equiv.md));
- settings: the few optional parameters a type reads with a default (`min_run`, `scope`, `min_cells`).
  Never content; a count, a threshold, a kind, marks or depths are args of the form `{"value": v}`;
- output type: which output the test reads: `html`, or `blocks` for `layout_kind` and `layout_absent`;
- derivation: how the test's answer was established (the publisher's XML, the PDF's text layer, a
  model panel, ...). A closed list in `vocab.DERIVATIONS`; and
- tag: a word from a closed vocabulary that says what an arg's content is (`table`, `math`, `spa`,
  `Thai`, `handwriting`, ...). A test's tags are the union of its args' tags.

## One test, read part by part

An illustrative test, in the shape of the PubMed Central table tests:

```json
{"id": "...",
 "test_type": "table_cell",
 "output_type": "html",
 "derivation": "publisher_markup",
 "tags": ["Latn", "eng", "table", "multi_column"],
 "args": {"cell":         {"text": "167.8", "max_diffs": 0},
          "headings":     [{"text": "Dry weight (g)", "max_diffs": 0}],
          "section":      {"text": "A. Overall cohort", "max_diffs": 0},
          "row_groups":   [{"text": "HPV-58", "max_diffs": 0}]},
 "settings": {}}
```

It reads as: "some table in the output has a cell `167.8`, under the column heading `Dry weight
(g)`, below the section row `A. Overall cohort`, with `HPV-58` as a row group to its left".

- `test_type: table_cell` says which check runs;
- the four roles say what part each piece of text plays in that check;
- each arg holds `text`, so each is compared as text, here with no edits allowed;
- `derivation: publisher_markup` says the answer came from the article's JATS XML; and
- `tags` were decided later: `Latn` and `eng` from the heading args (the cell is a number, so it has
  no script or language), `table` from the JATS, and `multi_column` from a model panel.

## Test types and their roles

| test_type | roles | settings | passes when |
|---|---|---|---|
| present | `content` | | the arg is in the html; a text arg `{text, max_diffs, exact_case, place}` with `exact_case: true` is found only in the case it was printed |
| absent | `content` (a text arg) | | the arg is not in the html without its images ([present-absent.md](../scoring/present-absent.md)) |
| blank_field | `label`; optional `printed` and list `stops` (text args, `max_diffs` 0) | | the label is a form label and nothing is written after it, up to the next stop ([present-text.md](../scoring/present-text.md#blank-fields-blank_field)) |
| order | `before`, `after` | | `before` is found before `after` in the html |
| repeat | `content`, `count` (a whole number, 0 or more) | | the arg appears exactly that many times in the html, as whole words; at 0 it has no copy, whatever its length |
| page_near_empty | `max` (a whole number) | | the html has at most `max` content cells (letters and digits) outside figure regions and image alt text |
| no_excess_repeats | `content` | optional `min_run` | no run of `min_run` words is written twice or more while each of its words appears more often than in `content`, the page's full text ([no_excess_repeats.md](../scoring/no_excess_repeats.md)) |
| no_invented_text | `content`; optional list `extra` | optional `scope`, `run`, `min_span`, `edit_rate` | no run of `run` content cells of the html, in its scope, is text that `content`, the page's full text, and `extra` do not hold ([no_invented_text.md](../scoring/no_invented_text.md)) |
| table_cell | `cell`; optional `up`, `down`, `left`, `right`, `top_heading`, `left_heading`, `right_heading`, `section`; optional lists `headings`, `row_groups` | | some table in the html has the cell, with these neighbors and headings |
| figure_text | `content` (any content `present` takes: text with `exact_case`, number, latex) | | the arg is in the html, read with image alt text as text ([figure_text.md](../scoring/figure_text.md)) |
| alt_text | none | none | every image (`<img>` or markdown) carries alt text that is not blank; a page with no image passes ([alt_text.md](../scoring/alt_text.md)) |
| format | `span`; optional `before`, `after`; `marks` (`{mark: true or false}` over `bold`, `italic`, `underline`, `strike`, `sup`, `sub`, `inserted`, `code`) | | every letter of the span carries every mark set true (and no letter of the words around it does), and no letter of it carries a mark set false; read from the html's markup, see [scoring/format.md](../scoring/format.md) |
| max_tables | `max` (a whole number) | | over the html: there are at most that many `<table>` elements, nested ones too ([max_tables.md](../scoring/max_tables.md)) |
| empty_cell_ratio | `max` (a number from 0 up to 1) | optional `min_cells` (a whole number, 1 or more; 20 when absent) | over each table of the html with `min_cells` slots or more (a spanning cell counts its slots): the share of slots with no visible text is at most the ratio ([empty_cell_ratio.md](../scoring/empty_cell_ratio.md)) |
| no_block_in_cell | none | none | over the tables of the html: no cell holds block markup ([no_block_in_cell.md](../scoring/no_block_in_cell.md)) |
| table_shape | `anchors` (list of two or more text args, one shared `max_diffs`); `cols`, `rows` (`[lowest, highest]`) | | the output table(s) holding the most anchors have a column count and a row count in the ranges ([table_shape.md](../scoring/table_shape.md)) |
| list_markers | `items`, a list of two or more | | each item is an item of an `<ol>` or starts with a written marker (`1.`, `(1)`, `a)`), not a bullet ([list_markers.md](../scoring/list_markers.md)) |
| heading_levels | `headings`, a list of two or more; `depths` (one whole number per heading, counted from 0) | | the headings are headings of the html (`<h1>` to `<h6>`), and their levels order as the depths do: a smaller depth has a smaller number, equal depths equal numbers ([heading_levels.md](../scoring/heading_levels.md)) |
| layout_kind | `content`, with its `place`; `kind` | | the smallest block covering at least half of the place is labeled `kind` (one of `views.LABELS`); for `text`, a `list` or `form` block (a list item, or a form field or key-value pair) passes too |
| layout_absent | `kinds` | | no block of the page is labeled one of `kinds` (labels of `views.LABELS` other than `text`, compared as written) ([layout_absent.md](../scoring/layout_absent.md)) |

A test of what the output must not hold (`absent`, `no_excess_repeats`, `no_invented_text`, `layout_absent`, `max_tables`, `empty_cell_ratio`, `no_block_in_cell`, `alt_text`) passes an output
with nothing in it (no visible character, or no block at all) on any page, blank or not; on a blank page (holding a `page_near_empty` test or `"blank": true`), a missing `blocks` output is also read as no blocks ([scoring/README.md](../scoring/README.md#empty-output)).

`page_near_empty` takes one arg, `max` `{"value": N}`, and no settings, where N is a whole number,
0 or more. Judge it from the page: it prints nothing a reader would transcribe beyond what the limit
allows (a stamp, a folio number). Show-through from the other side counts as blank only where it can't
be read as text. The runner counts the content cells (a letter or a digit with its marks) of the seen view outside figure regions, excluding image alt text, invisible format characters
(a zero-width space, a byte-order mark, a soft hyphen) and the marks the text view writes for an element that
holds nothing (an empty `<math>`, an `<li>` whose source holds only white-space characters, a hidden input).
No dataset tests use this type yet.

`no_excess_repeats` takes one role, `content`: the page's full text, in any order, with `max_diffs` 0, and the whole number `min_run` (16 so far), optional (16 when a test names none; the loader refuses a value that is not a whole number of 1 or more). Its words
are counted, so it must hold everything the page prints outside its figures, its tables' text included: a text layer serves only where it is complete. See
[no_excess_repeats.md](../scoring/no_excess_repeats.md#building-a-test).
`no_invented_text` takes `content`, the page's full text in any order, and a list `extra` (it may be empty) of strings
the page prints that `content` lacks, such as table cells, headings and captions; both are text args with `max_diffs` 0. It may name the whole numbers `run`, `min_span` and `edit_rate` (40, 10 and 10 when it names none; each is 1 or more and `min_span` is at most `run`) and a `scope`, `text` (the default) or `table`: a page with tables carries the test twice, once per scope.
See [no_invented_text.md](../scoring/no_invented_text.md#building-a-test).

The table_cell roles mean:

- `cell`: the cell being checked. Always present;
- `up`, `down`, `left`, `right`: the cell next to it in that direction;
- `top_heading`: the heading over its column;
- `left_heading`: the label at the start of its row: a heading cell before it in the html's order (any that the walk reaches, not only the nearest), else the first cell of the row;
- `right_heading`: the label at the end of its row: a heading cell after it in the html's order (any that the walk reaches, not only the nearest), else the last cell of the row;
- `headings`: every heading over its column, from the top down;
- `section`: the nearest row above it that holds one label, such as "A. Overall cohort"; and
- `row_groups`: the cells to its left that span its row and others, from left to right.

`left`, `right`, `left_heading` and `right_heading` follow the order of the cells in the html, which is reading
order: the cell before, the cell after, and the label at the start or the end of the row. A right-to-left table
written in reading order puts its first cell at the right edge, so `left_heading` is the label at the right edge
of the page and `right_heading` the one at the left edge. The same test then reads the same on a left-to-right
table and its mirror. The scorer doesn't read `dir`, so `dir="rtl"` changes nothing: write the roles in the
order of the html, not of the page. A model that copies an RTL table in page order, left to right, fails these
tests, the same way one that reads an RTL page's columns left to right fails an `order` test. For example, an Arabic row `<th>المجموع</th><td>1,240</td>` is
`{"cell": "1,240", "left_heading": "المجموع"}`.

The neighbor roles (`up`, `left`, `top_heading`, ...) come from olmOCR-bench's and fr-bench-pdf2md's
table tests. `headings`, `section` and `row_groups` come from the PubMed Central tests (and our
hand-written form grids); they record the structure JATS stores and flattened tables lose.

Which kinds each type accepts (`scorers/unit_tests/tests.py`):

- `page_near_empty`: no args;
- `no_excess_repeats`: `text` only (`content`, the page's full text, `max_diffs` 0, no `place`, no `exact_case`);
- `no_invented_text`: `text` only (`content` and the list `extra`, `max_diffs` 0, no `place`, no `exact_case`);
- `present`: `text`, `number` or `latex`; `absent`: `text` with at least 2 words or 8 folded characters and
  `max_diffs` at most a quarter of them (no `place`, no `exact_case`);
- `format`: `text` (`span`, `before`, `after`), each with `max_diffs` 0 (the context is found as written, no `place`, no `exact_case`);
- `order`, `repeat` and `table_cell`: `text`; and
- `layout_kind`: `text` with a `place`. Its text is shown to a reader and never compared.
- `layout_absent`: no args;
- `max_tables`, `empty_cell_ratio`, `no_block_in_cell` and `alt_text`: no args;
- `table_shape`: `text` only (`anchors`, a list of two or more with one shared `max_diffs`; the ranges `cols` and `rows` are args of the kind `{"value": [lowest, highest]}`);
- `list_markers`: `text` only (`items`, with `max_diffs` 0, no `place`, no `exact_case`);
- `heading_levels`: `text` only (`headings`, with `max_diffs` 0, no `place`, no `exact_case`; their depths are a setting);

A layout block's `form` label is a form field or a key-value pair (a label with its value), or a
region of them: Reducto's `Key Value`, Extend's `key_value` and LlamaParse's `key-value-region` are
one pair each, and Datalab's `Form` a whole form. A `text` test passes on a `list` or `form` block,
since a list item or a key-value pair is running text, and vendors differ in whether such a line
gets a block of its own. The label is not the `form` tag, which marks content that sits on a form.

## How each part is decided

### Test type and roles: by the builder, from the check it wants

The builder first picks a fact worth checking, then the test type whose check tests it, and the
type fixes the roles. A builder never picks a type for its content: "this equation is present" and
"this form value is present" are both `present`. What the content is goes in its tags.

The builder fills each role from a source that records what part the text plays:

- `cell`, `headings`, `section`, `row_groups` on PubMed Central pages: the article's JATS XML, which
  marks each cell, each heading cell and the table's structure. The cells tested are those whose
  context is hard to keep: under a merged heading, in a section or in a row group;
- `before`, `after`: two passages whose order on the page is known, from the text layer, extractors
  that agree, a page we authored, olmOCR-bench, or a model panel that agreed on the reading; and
- `content`: the passage, number or equation that must appear, from any of the sources below.

A role is a claim the test makes, for example "this text is a column heading over that cell". It is
checked by tagging (below) and by review.

### Arg kind: by the builder, from where the answer came

- `latex` when the answer is LaTeX source, as for arXiv equations. Compared by what KaTeX renders,
  so `\frac{a}{b}` and `\dfrac{a}{b}` are equal;
- `number` when the content must match digit for digit. Strict on digits, separators as written and
  sign, and an output may not drop a percent sign: `-4.8%` never matches `-4.9%`, and `1,240` never
  matches `1240` (a gold with one `.` and exactly three decimals, `8.455`, reads as a decimal; a gold the scorer
  cannot read as one number, `12,5`, is refused when the test loads; see
  [present-number.md](../scoring/present-number.md)); and
- `text` for everything else. Matched on the normalizer chain ([chain.md](../scoring/chain.md)), within the arg's `max_diffs` edits.

The kind is never guessed from the characters: "2024" or "x = 1" could be any of the three, and a
guess would make a heuristic part of grading. Every `table_cell` arg is `text`, even a number.

### Arg content and derivation: from the source

The arg's characters come from a source, and `derivation` records which (`vocab.DERIVATIONS`):

| derivation | where the answer came from |
|---|---|
| `publisher_markup` | the publisher's JATS XML |
| `text_layer` | the PDF's own text layer |
| `authored` | we made the page or filled the form, so we know what is on it |
| `rendered_source` | we rendered the page from markup we hold (a document written with its marks), so each mark is known |
| `upstream_olmocr` | olmOCR-bench's own tests |
| `upstream_frbench` | fr-bench-pdf2md's own tests |
| `source_transcription` | the archive's own transcription of a manuscript (Library of Congress volunteers, HTR-United datasets) |
| `model_panel` | independent models agreed on what the page says |
| `extractor_agreement` | independent text extractors agreed on the line |
| `human_review` | a correction or confirmation by a person, recorded per test |
| `model_review` | a correction by a vision model, used only where a person had not decided and only on test types where it matched a person's decisions |
| `computed` | the value was computed from its definition (a function at the arguments printed on the page), or matched to a digital twin of the page, and the test is kept only where it agrees with the print |

A claim is taken from a source exact by construction (a text layer, JATS, an authored page, a human review), never from a model panel alone, and carries its `derivation`; a source that is not exact for a type is barred from it (`no_excess_repeats` from a text layer that loses words). Case at `Words` is folded for every word, a word of capitals included (`US` meets `us`); a gold that wants its case read sets `exact_case`, and a short claim (three words or fewer) may set it only if its `derivation` verifies the case: by construction (`text_layer`, `publisher_markup`, JATS, `source_transcription`, `authored`), by agreement (`model_panel`, `extractor_agreement`) or by a human (`human_review`). The gold lint refuses it otherwise (`exact-case`, below).

Some models used to establish or verify answers also appear on the leaderboard; they are marked * there and
in the paper. A person correcting a test could see reported systems' readings beside the page, and checked any reading they
took against the page.

### Settings: by the builder

Settings are what the builder knows from the source about the check as a whole: how many times a
phrase appears (`count`), or the block kind a line sits in (`kind`: two models shown the line
boxed on the page, a third on their splits, a person for the rest).

### Tags: after the test is built, from the page, never the test

Tags are decided per arg, for 12 properties: script, language, table, math, form, role (heading,
caption, footnote, list, code, figure, header_footer or none), multi_column, tiny, rotated,
handwriting, degraded and typo. A page also has at most one century (`c15` to `c21`, of the document's
date) and one country (`geo`, ISO 3166-1 alpha-2), which every test of the page carries. Each is decided from the strongest evidence there is: computed where the
answer is a fact (the Unicode script of the letters, a rotation we applied), from a source where one
says (JATS marks tables), and otherwise by a panel of models shown the arg boxed on the page, with a
person deciding what they can't. The evidence is the page and its sources, never the test: its roles,
kinds and type are never shown. Where the tag and the test share a source (JATS tables), the check
below is not independent.

The tags are then checked against what the test claims: every arg of a `table_cell` test must be in a
table, and a `latex` arg must not be tagged non-math. A disagreement goes to a person, who decides
whether the tag or the test is wrong, so a role that puts text in a table where there is none is
caught.
[`tagging.md`](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/tagging.md) has the method.

## The suites

Which test types and derivations each suite holds. Every suite also has `layout_kind` tests, whose
derivation is `model_panel`.

| suite | test types | main derivation |
|---|---|---|
| tables_derived | table_cell, present | publisher_markup |
| olmo_table_tests | table_cell | upstream_olmocr |
| olmo_arxiv_math, olmo_old_scans_math | present (all `latex`) | upstream_olmocr |
| olmo_old_scans | present, order | upstream_olmocr |
| olmo_multi_column | order | upstream_olmocr |
| olmo_long_tiny_text | present | upstream_olmocr |
| synth_copies | present, order, repeat | authored |
| forms_filled | present | authored |
| multilingual | present | text_layer, authored |
| forms_federal | present, table_cell | authored |
| forms_documentcloud, multiling_finepdfs, tiny_plans | present; order on the last two | extractor_agreement |
| realdoc_pages, realdoc_pdfs, docparsing_images | present, order; repeat on realdoc_pdfs | model_panel |
| parsebench_docs | present, order, repeat | text_layer, model_panel |
| handwriting_samples | present | source_transcription |
| frbench_handwriting | present, table_cell | upstream_frbench |
| rotation_skew | present | those of the pages it copies |
| large_format | present | text_layer |

## Adding tests

1. Check the vocabulary first. Does an existing test type check the fact? Does an existing kind
   compare the content correctly? Does an existing tag describe it? If not, extending the vocabulary
   is a design change, recorded in `design.md`, and comes before any data:
   - a new test type only when the check differs, with a runner in a family module under `scorers/unit_tests/`, registered in `runners.TYPES`;
   - a new arg kind only when the content needs a comparison none of the three gives (for example
     code, compared exactly with its whitespace, or a date, equal across written forms), with a
     comparison function, a validation rule and a line in `design.md`; and
   - a new tag with a definition (what it is, what counts, what doesn't) in `vocab.py`.
2. Pick a source of answers for the pages, and set `derivation` from it. Prefer sources that know
   the structure (publisher XML, form fields, pages you authored) over readings of the image.
3. For each fact, pick the test type, fill its roles from the source, pick each arg's kind, and set
   the settings.
4. Check the dataset with `opb check --dataset <folder>`, or in Python with
   `unit_tests.check(data.read_manifest(folder)[1])`. It rejects args with the wrong keys, roles a type
   doesn't allow, kinds a role can't compare, values outside the vocabulary
   (a tag must be a vocabulary tag, a language code or a script code), and a `max_diffs` that would
   let any output pass. Fix or drop what it rejects.
5. Tag the new tests from the page and its sources, as [`tagging.md`](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/tagging.md) describes, never
   from what the test claims.

## Gold lint

`unit_tests.check` refuses a gold that breaks one of these rules (`omni_parse_bench/scorers/unit_tests/lint.py`), except for the claims its root's `lint_exempt.json` lists with their source:

| rule | the gold does not |
|---|---|
| `ignorable` | write a character the fold deletes (zero-width, soft hyphen, bidi marks, the tatweel) in a claim |
| `forbidden-char` | hold a control character, a bidi control, a private-use glyph or U+FFFD in a claim (a `layout_kind` text only labels a place) |
| `duplicate` | repeat a test of one page with the same type, args and settings |
| `layout-source` | write a `layout_kind` test with derivation `source_transcription` in a suite whose source provides no boxes (`SOURCE_BOX_SUITES`, empty until the gold build confirms a suite) |
| `duplicate-layout` | write two `layout_kind` tests of one page with the same kind and a pair of boxes that overlap by more than half (intersection over union above 0.5) |
| `exact-case` (release gate) | on a short `present` claim (three words or fewer, no sentence punctuation, a cased letter): set `exact_case` only with a derivation that verifies the case (`text_layer`, `publisher_markup`, `source_transcription`, `authored`, `model_panel`, `extractor_agreement`, `human_review`), and set it on a claim with no budget from `text_layer`, `publisher_markup`, `source_transcription` or `authored` |
| `budget-rule` (release gate) | give a text arg more `max_diffs` than its ceiling: handwriting `min(3, G//25)`, a degraded or rotated scan `min(2, G//40)`, otherwise 0, and 0 for a math claim or a claim under 12 graphemes; G counts graphemes, halved for CJK |
| `order-containment` | write an order test whose spans are one inside the other |
| `latex-exact` | write `$...\cmd...$` in a text claim with `max_diffs` 0 |
| `latex-diagram` | make a LaTeX claim over a commutative diagram (`tikzcd`, `xymatrix`, `CD`); claim a node label as text |
| `blank-field-own-stop` | give a blank-field test a stop that is its label followed by a blank and a leading part of that stop (label `a`, stop `a a`) |
| `blank-field-label-reach` | give a blank-field test a label that ends in a skippable mark and a stop that begins with the same mark (label `a¹`, stop `¹ c`) |
| `max-tables-scope` | put a `max_tables` test on a page with a figure or in a form suite |
| `max-tables-positive` | give a `max_tables` test a count below 1 (a page with no table is a layout_absent test of kind table) |
| `max-tables-vs-absent` | put a `max_tables` test on a page whose layout_absent test lists `table` |
| `absent-floor` | write an `absent` text of fewer than 2 words and 8 folded characters (a single symbol glyph is the exception) |
| `absent-unique` | write an `absent` text that the page's own gold transcription (the text of its other tests) holds, as the scorer finds it |
| `repeat-zero` | state an absence as a repeat of count 0 (write an `absent` test; a single symbol glyph needs no floor) |
| `nxr-source` | take a `no_excess_repeats` test from the text layer of a math suite, a model panel's reading of an old math scan, handwriting or newspapers |
| `heading-count` | write a `heading_levels` test of fewer than two headings |
| `unclosed-list` | end a text claim in a parenthesis opened on a list of numbers (`(7, 8`) |
| `digit-sub` | write `digit<sub>digit` in a claim |
| `format-enumerator` | open a `format` `before` context with a number and a dot (`19. `, `1780.`, `[45]. `), or a span with no `before` with a list enumerator (`19. `, `3) `): drop the number, or the context when nothing else is left |

## Test schema

A test says its type, its args (what it claims) and, only for a switch that cuts across types (`equiv`), its settings. The loader reads this form only.

| type | args | notes |
|---|---|---|
| `present` | `content` (text, number or latex arg), `equiv` | found in the output |
| `absent` | `content` (text arg with `max_diffs`) | a reading the page does not print; 2 words or 8 folded characters, or one symbol glyph; passes an output with nothing in it |
| `blank_field` | `label` (text arg), `printed`, `stops` | a form field's label followed by nothing |
| `order` | `before`, `after` | |
| `repeat` | `content`, `count` `{"value": N}`, N 0 or more | an absence of a text is better an `absent` test (lint `repeat-zero`) |
| `no_excess_repeats`, `no_invented_text` | `content` (and `extra`), text args with no `max_diffs` | |
| `table_cell` | `cell`, the relation roles; a side may be `{"empty": true}` or `{"edge": true}` | |
| `layout_kind` | `content` (a place label, no `max_diffs`), `kind` `{"value": ...}` | |
| `layout_absent` | `kinds` `{"value": [...]}` | |
| `format` | `span`, `before`, `after` (text args, no `max_diffs`); `marks` `{"value": {mark: true or false}}` | a true mark is on the span, a false one is off it; both may be given |
| `max_tables`, `empty_cell_ratio`, `page_near_empty` | `max` `{"value": n}` | |
| `table_shape` | `anchors`, `cols` and `rows` `{"value": [lowest, highest]}` | |
| `heading_levels` | `headings`, `depths` `{"value": [...]}` | |
| `list_markers`, `figure_text`, `no_block_in_cell`, `alt_text` | as before | |

A threshold, kind, mark or depth is an arg of the kind `{"value": v}`.
