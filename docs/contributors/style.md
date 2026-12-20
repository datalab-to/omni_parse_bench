# Style of the scoring pages

How the pages of [docs/scoring](../scoring/README.md) are written and kept true. Readers of the scoring reference do not
need this page.

## Writing

- Plain English, short sentences. One term per concept: use the words defined in
  [Terms](../scoring/README.md#terms).
- A rule is stated once, on the page that owns it. Other pages link to it.
- A test-type page has these sections, in this order, and leaves out any that do not apply: a one-sentence
  **Asks**, a plain-English opening (see below), a line of facts (family, output read, tests in the dataset),
  **Gold example**, **How it reads**, **Rules** (the generated case tables), **Building a test**, **Blind spots**,
  **Why it fails**, **See also**.
- A concept page ([chain.md](../scoring/chain.md), [reader.md](../scoring/reader.md),
  [internals.md](internals.md)) opens with one paragraph on what it covers, then one `##` section per rule, grouped by
  topic. Each section starts with the rule and names it in the heading, in backticks.
- The case tables, the counts and the case columns of the reason tables are generated. Do not edit them by hand.

## Markers

Pages carry markers that tools read. Their names are fixed.

| marker | holds | written by |
|---|---|---|
| `<!-- summary:NAME -->` ... `<!-- /summary -->` | the plain-English opening right under a type page's title: one passing example, one failing example, and three bullets (what is free, what costs an edit, what always fails). `NAME` is the name of the page's cases markers (the part before `-ignored`, `-blind` or `-penalized`, or the single name). | by hand, from the page's own cases |
| `<!-- cases:NAME -->` ... `<!-- /cases -->` | a table of cases | `tests/scoring_probes/render.py` |
| `<!-- why:NAME -->` ... `<!-- /why -->` | the reasons a type's tests give: `reason`, `rule` (a link to a section of the page) and `cases` | `reason` and `rule` by hand; `cases` by `tests/scoring_probes/reasons.py --write` |
| `<!-- count:KEY -->` ... `<!-- /count -->` | one number from the dataset | `scripts/doc_counts.py` |

A page whose tests give no reason of their own (they give those of another type) holds a sentence between its
`why` markers, with a link, instead of a table.

## Keeping the pages true

The tables are written by `tests/scoring_probes/render.py` from the case files, and
`tests/docs/test_scoring_reference.py` fails in CI when a case no longer gives what it claims, when the recorded
results change, when a page's tables were edited by hand, or when a page cites a case that does not exist. After
a deliberate scorer change, update the cases and the text around them, then run:

```
python tests/docs/test_scoring_reference.py --regenerate
```

`tests/docs/test_why_tables.py` collects every reason the scorer can give (from the recorded results of the cases, from
the failures of an output that is missing or malformed, and from a few failures the cases do not show) and fails
when a reason is in no table or in two, when a table lists a reason the scorer does not give, when a rule link
does not reach a heading, or when a `cases` cell is out of date. After a change to a reason, run:

```
python tests/scoring_probes/reasons.py --write
```

`tests/docs/test_doc_counts.py` fails when a count in the docs differs from `docs/counts.json`; with `OPB_PUBLISHED_DATASET`
set it also counts the published dataset and fails when the file differs. After a change to it, run:

```
python scripts/doc_counts.py --dataset path/to/omni_parse_bench --write
```
