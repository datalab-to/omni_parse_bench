# API

The public functions and commands of omni-parse-bench. It is built on
[omni-bench-core](https://github.com/datalab-to/omni-bench-core), which runs the loop: planning, predicting,
resuming and grading. This package adds what is particular to parsing: the rows (`data.Page`), the task
(`task.Parse`), the adapters (`harness`) and the scorer (`scorers.unit_tests`).

Contents:

1. [Run](#run): one system on a dataset, from a config;
2. [Resume](#resume): a run that stopped part way;
3. [Grade](#grade): a run again, or predictions of your own;
4. [Score](#score): one page's outputs against its tests;
5. [Predict](#predict): one page through one system;
6. [Adapters](#adapters): the systems, and your own;
7. [The dataset](#the-dataset): its folder, its manifest and its tests;
8. [Your own scorer](#your-own-scorer): grading another way;
9. [What a run writes](#what-a-run-writes): the files, and slicing them;
10. [Intervals and comparisons](#intervals-and-comparisons): how far a score can be trusted; and
11. [Reliability](#reliability): which slices rank systems reproducibly.

## Run

```bash
opb init datalab > datalab.yaml                                   # a config at the system's defaults, on our dataset
opb run --config datalab.yaml --set rows.sample=20 --out runs/    # predict, then grade: a new run
opb run --config datalab.yaml --set 'rows.only=[<page_id>, <page_id>]'
opb run --config datalab.yaml --set dataset=my-dataset/           # another dataset
opb run --config runs/<run>/config.yaml                           # the same question again, as a new run
```

A config has every key written out, and nothing has a default:

- `dataset`: a folder, or `hf://datasets/<repo>[@<revision>]`;
- `manifest`: a manifest inside the dataset;
- `scorers`: `unit_tests: {}` (or `unit_tests: {outputs: [html]}` for a system that can't produce every output);
- `rows`: `sample` N evenly spaced, `limit` the first N (0 for every page), or `only` these ids;
- `timeout`: seconds each page may take;
- `workers`: pages in flight at once, 0 for the system's default; and
- `system`: one system and every option it has.

`--set path=value` changes one value the file has, read as YAML. A path the file hasn't is refused, with the
nearest one it has. A missing key, an unknown one or a value of the wrong kind is refused at its key.

`opb run` shows the plan and asks before calling any system; `-y`, or no terminal, skips the question. Any answer
but yes prints "not run" and exits 1. It shows a live table of the run's progress, and prints the grading as JSON,
`{"run", "cost", "scorers"}`, whose `run` is the run folder's name.

A run works in three stages:

1. plan: checks the options, the keys, every page and every gold before any call;
2. predict: calls the system on every page the run has no record of; and
3. grade: grades the run, when it is finished.

Each page asks for the outputs its tests read (its manifest row's `outputs`), and a system is asked only for those
it can produce (`SUPPORTS`). A page that wants none of them isn't sent; its tests fail as "no <output> output",
and it isn't a failed page.

The dataset is downloaded whole the first time (about 1.5 GB) into the Hugging Face cache, even for a few pages.
Set `HF_TOKEN` (or run `hf auth login`) to download faster.

In Python:

```python
from omni_parse_bench import benchmark, harness

if __name__ == "__main__":
    b = benchmark.default()                                  # or benchmark.default("my-dataset/", manifest)
    g = b.run(harness.system("datalab", {"mode": "accurate"}), out="runs", sample=20)
```

`run` takes one adapter, and `sample`, `limit` and `only`, `timeout` and `workers`, as a config does.

Code that runs or grades a benchmark goes under `if __name__ == "__main__":`. A scorer or an executor that works in
several processes imports your script again in each one on macOS and Windows, and the guard keeps that from
starting the run a second time.

## Resume

```bash
opb resume runs/<run>                                       # continue where it stopped
opb resume runs/<run> --retry-failed                        # also ask again for timeouts, outages, 429s and 5xx
opb resume runs/<run> --retry-failed --set timeout=1800     # more time per page
opb reread runs/<run>                                       # read saved answers again after a fix to `parse`
```

A run folder answers one question: the system and its options (`served` included), the dataset, the manifest,
the task and `rows`. A resume reads the run's own `config.yaml`, and asks only for the pages with no record.
`--set` may change `timeout` and `workers`, which aren't part of the question; a change to anything else is
refused, naming the keys that differ. A model server's address, `base_url`, may change between attempts.

A failed page has a record, so it is asked again only with `--retry-failed`, and only when its failure may not
recur: a timeout, a system that couldn't be reached, a 429 or a 5xx. A refusal or an answer that couldn't be read
stays failed.

`opb reread` reads every saved answer of a run again, with no call, after a fix to a `parse` that gave wrong
outputs without raising. It rebuilds the system from the run's settings.json. Grade the run again afterwards.

In Python, `b.run(system, out="runs", resume="<run>", retry_failed=True)` and `b.reread(folder, system)`.

## Grade

```bash
opb grade runs/<run>                                # the dataset and manifest its settings.json names
opb grade runs/<run> --outputs html                 # html-only system: blocks tests are unsupported
opb grade mine/ --dataset my-dataset/               # your own predictions/<page_id>.json
opb grade runs/<run> --partial                      # an unfinished run: what's missing fails
```

```python
if __name__ == "__main__":
    benchmark.default().grade("runs/<run>")
    benchmark.default(outputs=("html",)).grade("runs/<run>")
    benchmark.default("my-dataset/").grade("mine/", partial=True)
```

A run is graded over the pages it chose, on every test of those pages, and only when it is finished: every page
has an answer or a recorded failure. Otherwise grading refuses and names the pages. `--partial` counts them as 0,
and the summary counts them under `partial`.

For a system that cannot produce every output (such as an html-only parser without `blocks`), pass `--outputs`
(or set `scorers.unit_tests.outputs` in a config, or `UnitTests(outputs=("html",))` in Python). Output names are
canonicalized in sorted order, so `("html", "blocks")` and `("blocks", "html")` share one option set and folder
hash. Tests on any other output get verdict `unsupported`: neither passed nor failed, left out of every count and
slice, and counted per family under `unsupported`. A family emptied by unsupported tests drops out of `families`,
and `score` (the headline) is `null` (`None`) whenever a headline family has any unsupported test. Results go into
`unit_tests-<8 hex>/` beside `unit_tests/`, leaving any default grading untouched.

For your own predictions, write one file per page, `predictions/<page_id>.json`, each
`{"pages": [{"html": ..., "blocks": [...]}]}`, as a system's output is. Such a folder is graded over the whole
manifest; a page whose file lacks an output fails that output's tests. Without `--dataset`, it is graded against
our dataset. `--manifest` picks another manifest inside the dataset.

A prediction that isn't `{"pages": [one object of outputs]}` is the system's failure: the page fails. An
output of the wrong shape inside it fails only that output's tests.

A page that failed counts with every test failed (`UnitTests.score_failure`), so it costs its tests, not a page's share
of the headline. The summary's `failed` counts those pages by cause, and `coverage` is the share of pages scored.

## Score

```python
unit_tests.score(pred, tests) -> [Verdict(id, result, why)]   # pred: one page's {"html": ..., "blocks": [...]}
unit_tests.lines(verdicts, tests, page) -> [test line]        # each verdict beside its page and its test
unit_tests.summarize(lines) -> {"score", "families", "auxiliary", "per_tag", "per_suite", "per_test_type", "per_arg_kind", "per_derivation"}
unit_tests.UnitTests(outputs=None)                            # the same, as an omni-bench-core scorer
```

```bash
opb score --pred outputs.json --gold gold/<page_id>.json     # outputs.json: one page's {"html": ..., "blocks": [...]}
```

A verdict is `pass`, `fail` or `unsupported`, with `why`. A test whose output is missing or malformed fails;
when `UnitTests(outputs=...)` is given, a test whose `output_type` is not in `outputs` is `unsupported` instead,
excluded from every count and slice, and counted per family under `unsupported`. `unit_tests.summarize(lines)`
applies the same rule to test lines (including `details/<page_id>.jsonl`): `unsupported` lines are never counted
as failed, and `score` is `None` when a headline family has any. A summary holds
`score`, the headline (the mean of the available text, tables and layout family scores; if none are present,
the mean of the available families), and `families`, in the order text, tables, layout, format: each
family's `score` (the share of its tests passed), `tests`, `documents` (the source documents its tests are
from, a raw count) and `effective_documents` (what those documents are worth: scores are pooled over tests, so a
document with many tests weighs more, and this is the number of equal-sized documents that would carry the same
information, rounded to 1 decimal). `auxiliary.format` repeats the format family score and counts and adds
`per_suite`, with the same numbers for each suite containing format tests. The top-level `per_suite` pools only
headline-family tests; suites containing only auxiliary tests appear only under `auxiliary`. `per_tag`, `per_suite`, `per_test_type`, `per_arg_kind` and `per_derivation` give
the same four numbers for each slice; they are not part of the headline, a test with several tags counts under each,
and an empty slice is left out. When two or more tags, or two arg kinds, have the same tests (by a 64-bit digest of their test ids: a collision is not
impossible, only negligible), each of those entries also has `same_tests_as`, the other keys, sorted, so a report can
show the group once; nothing is merged or dropped, and an entry with no twin has no such key. Suites, test types and
derivations cannot have twins, since each test has exactly one of each. A tag pair that differs only by layout tests is
not marked as twins when `per_tag` counts those tests: it counts them, so the pair differs. The digests are in a
page's line in `scores.jsonl` (`ids`), so a run graded before them has none and makes no twins (a key is compared
only when every page's line has `ids` and every page that holds the key has its digest); grade it again to add them.
`per_arg_kind` slices by how a test's content is compared (`text`, `number` or `latex`): a test counts under each
kind its args use, and a `layout_kind` test under none, since its text only labels a place. Run results kept
before the slice existed have no `per_arg_kind` until they are graded again.

## Predict

```python
from pathlib import Path

from omni_parse_bench import harness
from omni_parse_bench.scorers import unit_tests

datalab = harness.system("datalab", {"mode": "accurate"})
record = harness.predict(datalab, harness.Input(Path("pages/<page_id>.pdf"), frozenset({"html", "blocks"})))
record["output"]                             # {"pages": [{"html": ..., "blocks": [...]}]}: one entry per page

unit_tests.score(record["output"]["pages"][0], unit_tests.tests.read("gold/<page_id>.json"))
```

```bash
opb predict --system datalab --page pages/<page_id>.pdf [--outputs html] [--options JSON] [--timeout 900] [--raw]
```

`harness.predict` sends one page under the rules a run uses: one time budget, transient failures retried, other
failures recorded as the page's answer. It returns the record ([What a run writes](#what-a-run-writes)). A
missing key is refused before the call.

`opb predict` prints the record as JSON, without the raw answers unless `--raw`, and exits 1 when the page
failed. A page file has no manifest row, so it asks for every output the system supports, or for `--outputs`:
html alone tries a page with fewer calls. `--options` takes the system's options, or the same keyed by the
system's name.

## Adapters

```bash
opb systems              # every system, the outputs it can produce, and its key
opb systems datalab      # one system's options, their defaults, and its environment
```

```python
harness.ADAPTERS                       # name -> adapter class
harness.system(name, options)          # an adapter at its options, checked; a model id is the LLM adapter
```

### Your own adapter

Subclass `harness.Parser` as a frozen dataclass whose fields are its options. It is written for one page:

- `SUPPORTS`: the outputs it can produce, `html` and `blocks`;
- `keys`: the environment variables it needs, checked before any call;
- `requests(wants)`: the calls that produce `wants`, a non-empty subset of `SUPPORTS`;
- `send(page, request, *, timeout)`: makes one call and returns its answer as received; and
- `parse(raw, request)`: the outputs in one answer, and why any is missing.

`Parser` turns these into a document's call: it splits a PDF into its pages, makes each page's requests in order
within the document's one time budget, and keeps each answer whole. `send` runs on several threads at once, so a
library that isn't thread-safe needs a lock (render a PDF with `raster`, which holds pdfium's). A model you serve
subclasses `harness.Served`: its `served` option names the weights and their revision, and before any call the
server must say the same at its `/served` route.

Give an instance to `benchmark.default().run(...)`, or declare the class under the entry-point group
`omni_parse_bench.adapters` so a config finds it by name.

A page fails, every test failed, only when code raises `SystemFailed` on purpose. Any other exception stops the run, and resuming
after the fix costs nothing for the pages already answered. So:

- in `send`, raise `harness.errors.SystemFailed` for a refusal, an error status or an unusable answer, and read
  the system's fields (a job id, a status) inside `omni_bench_core.adapter.reading`, which turns a `ValueError`,
  `KeyError`, `IndexError`, `TypeError` or `AttributeError` into a `SystemFailed`;
- in `parse`, raise `SystemFailed` (or read inside `reading`) when the answer holds no usable page: the page is
  recorded as `Unreadable` and keeps its raw answer. For one output it can't read, leave it out and give the
  reason in the second value, so only that output's tests fail;
- a model server that refuses the connection stops the run, with a note saying how to start it; and
- anything else is a bug: the run stops, and a bug in `parse` keeps the answer unread, so resuming after the fix
  reads it with no call.

[`providers.md`](./providers.md) describes each adapter, and `harness.Parser`'s docstring has the rest.

## The dataset

```
my-dataset/
  manifest.parquet        one row per page: page_id, document, suite, doc_path, gt_path, outputs
  pages/<page_id>.pdf     the page that is sent (or .png)
  gold/<page_id>.json     its tests: {"tests": [...]}, and "blank": true for a blank page
```

Paths are relative to the dataset's folder and stay inside it. A gold file is named for its page, `<page_id>.json`,
in any folder; pages may share one page file. Any other manifest column is kept on the page as `page.extra`,
unread.

A test is a JSON object with `id`, `test_type`, `output_type`, `derivation`, `tags`, `args` and `settings`. A
test's `id` is unique across its dataset, and every page has at least one test. One of each type:

```json
{"id": "t1", "test_type": "present", "output_type": "html", "derivation": "authored", "tags": ["math"],
 "args": {"content": {"latex": "f(0)"}}, "settings": {}}
{"id": "t2", "test_type": "order", "output_type": "html", "derivation": "authored", "tags": ["eng"],
 "args": {"before": {"text": "May 22nd, 1914.", "max_diffs": 0},
          "after": {"text": "Theodore Roosevelt", "max_diffs": 0}}, "settings": {}}
{"id": "t3", "test_type": "repeat", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {"content": {"text": "$ 422,091", "max_diffs": 0}, "count": {"value": 3}}, "settings": {}}
{"id": "t4", "test_type": "table_cell", "output_type": "html", "derivation": "authored", "tags": ["table"],
 "args": {"cell": {"text": "5%", "max_diffs": 0}, "up": {"text": "7%", "max_diffs": 0}}, "settings": {}}
{"id": "t5", "test_type": "layout_kind", "output_type": "blocks", "derivation": "authored", "tags": ["table"],
 "args": {"content": {"text": "6.00", "place": [[0.303, 0.533, 0.314, 0.54]]}, "kind": {"value": "table"}},
 "settings": {}}
```

Case is folded by default. A `present` test's text arg may also set `exact_case`, to be found only in the case it
was printed (every other fold still applies; `max_diffs` must be 0, and the text needs a cased letter):

```json
{"id": "t6", "test_type": "present", "output_type": "html", "derivation": "authored", "tags": ["Latn"],
 "args": {"content": {"text": "eLife", "max_diffs": 0, "exact_case": true}}, "settings": {}}
```

```python
data.read_manifest(dataset, manifest="manifest.parquet")  # (folder, pages): every page, with full local paths
unit_tests.gold(page)                                    # one page's tests, checked
unit_tests.check(pages)                                  # every page's tests, and the dataset as a whole
unit_tests.tests.read(path)                              # one gold file
```

None needs the harness; an `hf://` dataset needs the Hugging Face client (`[benchmark]`). A manifest or a test
that breaks the dataset's rules is a `ValueError` naming what's wrong. A page's `outputs` must be what its tests
read.

Grading your own model is a loop over pages:

```python
from omni_parse_bench import data
from omni_parse_bench.scorers import unit_tests

_, pages = data.read_manifest("my-dataset/")
xs = []
for p in pages:
    pred = my_model(p.doc_path, p.outputs)          # one page's {"html": ..., "blocks": [...]}
    tests = unit_tests.gold(p)
    xs += unit_tests.lines(unit_tests.score(pred, tests), tests, p)
unit_tests.summarize(xs)
```

```bash
opb check --dataset my-dataset/ [--manifest M]                  # is it a dataset opb can run? no call
opb tests --dataset my-dataset/ [--manifest M] > tests.jsonl    # every test as a JSON line
```

`opb check` stops at the first problem, naming its row. A dataset that passes prints
`{"ok": true, "manifest", "pages", "suites", "inputs"}`, `inputs` being the distinct page files. `opb tests` writes
every test with its page's `page_id`, `suite` and `document`: a flat table to query with DuckDB, polars or pandas.

## Your own scorer

A scorer is a frozen dataclass with `gold(row)`, `score(pred, gold)` and `summarize(lines)`. To grade with one
beside `UnitTests`, build the benchmark directly with `omni_bench_core.benchmark.Benchmark(task.Parse(), dataset,
[unit_tests.UnitTests(), Mine()])`. Scorers aren't part of a run's question, so grading a run you already have
adds the new scorer's folder beside `unit_tests/`. omni-bench-core's
[overview](https://github.com/datalab-to/omni-bench-core/blob/main/OVERVIEW.md#scorer) explains scorers.

### Code a scorer can share

The code that reads an output and matches a test's text lives in subpackages of `omni_parse_bench`:
`reading` (the HTML reader and its `views` and `fold`), `chain` (the normalizer chain,
its `policy`, and the cell, cost and search modules), `math` (math spans, quantities, marks) and
`tables`. Import from the module that owns a name: `from omni_parse_bench.reading import reader`,
`from omni_parse_bench.chain import policy`. Two modules are also re-exported from the package itself:
`from omni_parse_bench import views, markdown` (the same module objects as `omni_parse_bench.reading.views` and
`omni_parse_bench.harness.markdown`).

Common convenience entry points that reuse the scorer's exact pipeline:

- `data.MANIFEST`: the default manifest filename (`"manifest.parquet"`).
- `reading.fold.fold_text(s)`: the one character fold (`fold_gap`), case-folded and trimmed while keeping
  single spaces.
- `reading.views.html_text(s, *, alt=False)`: the scorer's visible text for an HTML page (`views.html(s).text`,
  stripping hidden elements; pass `alt=True` to include image `alt` text where each image stands, falling
  back to `views.html(s).text` if expanding `alt` exceeds a cap). Over a size or depth cap (`reading.caps`),
  returns `""`. Unlike `views.text`, which keeps hidden elements, applies no caps and defaults to `alt=True`.
- `tables.parse(html)`: every non-empty `Table` in `html`, read through the one reading
  (`tables.of(page.reading_of(html))`).
- `tables.grid.place(specs)`: place row specs `(text, rowspan, colspan, is_heading[, has_figure[, blank[, bold[, labelled]]]])`
  onto a rectangular `PlacedGrid` (`None` when empty). `rowspan` and `colspan` must be integers `>= 1`
  (HTML's `rowspan="0"` shorthand is rejected) and are clamped to `reading.caps.MAX_SPAN` (`1000`). When
  `blank` is omitted or `None`, it follows the scorer's `cell_blank` rule (treating whitespace, `-`, `—`,
  `...`, `☐`, `$ $` and invisible characters as blank, and `has_figure=True` as non-blank), and `labelled`
  defaults to `not blank`. A row (or first column) of two or more slots whose every non-blank cell is `bold`
  promotes those cells to `headings`. Raises `ValueError` on wrong field counts, non-string `text`, or
  invalid spans.
- `scorers.unit_tests.lint`: gold lint rules (`lint`, `check`, `Hit`, `counts`, `exemptions`) alongside
  `unit_tests.tests` (`read`, `parse`, `test`) and `unit_tests.score`.

## What a run writes

```
runs/datalab-20261021-160012-3f9a/       <system>-<YYYYMMDD-HHMMSS>-<4 hex>
  config.yaml                            the config as run, every --set applied and every option written out
  settings.json                          the question it answers, and the launch
  server.json                            for a model you serve: what its server said it serves, at each launch
  records/<page_id>.json                 what the system returned for each page
  predictions/<page_id>.json             each page's outputs alone; all grading reads
  unit_tests/                            or unit_tests-<8 hex>/ when graded with `outputs`
    summary.json                         the grade (`score` is null when a headline family is unsupported)
    scores.jsonl                         one line per page: id, status, row.document, row.suite, tests, passed, ids, per_family, per_tag,
                                         per_test_type, per_arg_kind, per_derivation (and unsupported, with `outputs`)
    details/<page_id>.jsonl              one line per test: page_id, suite, document, test_id, test_type,
                                         output_type, derivation, tags, args, settings, result (`pass`/`fail`/`unsupported`) and why
```

`settings.json` is written before the first call. A resume is checked against it, and you don't edit it. It holds
`run`, `system`, `options`, `dataset`, `manifest`, `task` (`"parse"`), `rows`, `dataset_commit` (for an `hf://`
dataset), `timeout_s`, `located` (where a model you serve was, as of the latest launch), `started` and `launch`.

A record holds `system`, `options`, `package`, `output` (null on a failure), `raw` (each call's answer, so a
fixed `parse` can read it again), `sent`, `error` (its `type`, `status`, `transient`, `message` and `traceback`),
`cost`, `job_id`, `timeout_s`, `captured_at`, and `unread: true` for an answer a bug in `parse` left unread.

### A slice of the benchmark

The summary holds `score` (the headline) and the families only, beside the core's counts. Every other breakdown (by tag, test type, suite,
derivation) comes from the files: each test's verdict is in `details/<page_id>.jsonl`. With DuckDB, the
handwriting tests of every run:

```sql
select regexp_extract(filename, '([^/]+)/unit_tests/details/', 1) as run,
       avg((result = 'pass')::int) as score, count(*) as tests
from read_json('runs/**/unit_tests/details/*.jsonl', filename = true)
where list_contains(tags, 'handwriting') group by 1 order by score desc;
```

and one run's pass rate per suite:

```sql
select suite, avg((result = 'pass')::int) as score, count(*) as tests
from read_json('runs/<run>/unit_tests/details/*.jsonl')
group by 1 order by 1;
```

`unit_tests.summarize` gives the benchmark's own numbers on a slice:

```python
import glob, json
from omni_parse_bench.scorers import unit_tests

lines = [json.loads(x) for f in glob.glob("runs/<run>/unit_tests/details/*.jsonl") for x in open(f)]
unit_tests.summarize([x for x in lines if x["suite"] == "tables"])
```

A failed page's details are its tests, each failed, so a slice counts them as the headline does.

## Intervals and comparisons

A document's tests pass or fail together, so a score rests on its documents more than on its tests. Two commands
read a graded run's `unit_tests/scores.jsonl` (or `unit_tests-<8 hex>/scores.jsonl` when graded with `--outputs`)
and print JSON to stdout; the run's summary is not changed. When a run has multiple `unit_tests*` gradings, pass
`--outputs` or the scorer folder directly (e.g. `runs/<run>/unit_tests-<8 hex>`).

```
opb intervals RUN [--outputs ...] [--resamples 1000] [--seed 0] [--level 0.95]
opb compare RUN_A RUN_B [--outputs ...] [--resamples 1000] [--seed 0] [--level 0.95]
```

`opb intervals` prints the summary's shape (`headline`, `families`, `per_tag`, `per_suite`, `per_test_type`,
`per_arg_kind`, `per_derivation`) with each entry as `{"score", "low", "high", "tests", "documents", "effective_documents", "draws"}`,
`low` and `high` being the central `--level` of its score over `--resamples` draws of the documents (a cluster
bootstrap). Every entry shares each draw, so the headline and the families agree. A slice with no tests is left
out. The headline is a mean over every family, so a draw missing a family is not one of its draws; `draws` is
how many draws an entry was present in. When a run has `unsupported` tests, `intervals` excludes them from every
count, includes `unsupported` per family, and returns `"headline": null` whenever a headline family has any
unsupported tests (never averaging the remaining headline families). Likewise, `compare` returns `"headline": null`
and `"headline_families": []` when either run marks a headline family unsupported on the paired documents.

Scores are pooled over tests, so a document with many tests weighs more than one with a few, and the
bootstrap, which draws whole documents, already reflects that. `documents` is a raw count;
`effective_documents` is what the information is worth: (the sum of the documents' test counts) squared, over the sum
of their squared test counts, which is the document count when the documents are the same size and falls as they differ (for
`compare`, over the paired documents, using the mean of the two runs' counts). Documents hold from 1 to over 100
tests, and the tests in one are strongly correlated, so a slice of 54 documents can act like about 30.

`low` and `high` are null for an entry of fewer than 5 documents, or one absent from more than 5% of the draws:
the draws left would be those where it was present, and would show a score as surer than it is. A percentile
interval on few documents is also optimistic: in a simulation a 95% interval covered the true score about 88% of
the time at 10 documents and 93% at 30. Read a slice of few documents as rough.

`opb compare` uses the documents both runs have, one draw for both, and prints for the headline, each family and
each slice `{"a", "b", "gap", "low", "high", "documents", "effective_documents", "draws", "excludes_zero"}`: `gap` is A minus B, and
`excludes_zero` is whether its interval leaves out 0 (false when the interval is null). It says nothing about
significance across slices: with many slices, some will exclude 0 by chance. `a` and `b` are scores over the
paired documents only, so they need not equal each run's own summary, and an entry's `documents` is the union of
the two runs' documents within the paired set. The headline is the mean over `headline_families`, those both
runs have tests for. `documents_paired` and `documents_unpaired` (`{"a", "b"}`) say what was paired and what was
left out; `entries_unpaired` (`{"a", "b"}`) counts the entries only one run has, which get no gap;
`documents_mismatched` counts paired documents whose number of tests differs between the runs, a sign the two
were not graded on the same tests. It raises when the runs share no document.

Both are deterministic for a `--seed`, need at least 100 `--resamples`, and take several seconds to about half a
minute for a full benchmark at the default. In Python, they take the score lines (`scores.jsonl`'s lines, read
as JSON) and the same options as keywords:

```python
from omni_parse_bench import uncertainty

uncertainty.intervals(pages, resamples=1000, seed=0, level=0.95)
uncertainty.paired(pages_a, pages_b, resamples=1000, seed=0, level=0.95)
```

Pages of one `document` are one cluster. Copies of a page, or one source under several `document` values, count
as separate documents, and an interval covers this dataset's documents only: see
[design](design.md#score) for why.

## Reliability

A slice that ranks systems the same way on different documents is reliable; one that does so by something the
other tests don't capture is worth reading on its own.

```
opb reliability RUN RUN RUN RUN RUN ... [--outputs ...] [--splits 100] [--seed 0] [--threshold 0.7] [--min-documents 10] [--random-halves] [--flagged]
```

It needs at least 5 graded runs (a rank correlation over fewer systems takes too few values to say anything),
named by their folders, and prints JSON to stdout. It uses the documents every run has, with the same number of
tests in each (the rest are counted in `documents_dropped`), splits them into two halves `--splits` times (the
same splits for every slice and run), and takes each run's pass rate on the slice in each half. The halves are
balanced by test count: the documents, ordered by their number of tests, are cut into consecutive pairs and each
pair is split between the halves at random (an odd one out goes to a random half), so the halves hold nearly equal
numbers of tests, which matters because scores are pooled over tests and a few large documents would otherwise
fall mostly in one half. `--random-halves` (`balanced=False`) splits the documents purely at random instead.

- `agreement` is the median over splits of the Spearman correlation between the two halves' rankings of the runs
  (ties by average rank), stepped up with Spearman-Brown, `2r / (1 + r)` (r is clipped to [-1, 1], and -1 stays
  -1).
- `beyond_headline` fits, in each half, the runs' slice pass rates on their pass rates on the other tests by
  least squares across the runs, and takes the same corrected correlation between half A's residuals and half B's.
  It asks whether the slice ranks the runs by something the other tests don't. (The name is the stable key; the
  quantity is not the headline.)
- `flag` is true when `beyond_headline` is below `--threshold`, and then `kind` is `noisy` if `agreement` is below it
  too (the slice cannot rank these runs reproducibly at all), else `redundant` (it ranks them, but only as the other
  tests do). A slice that is not flagged ranks the runs reproducibly by more than the other tests.

The other tests are all the tests outside the slice, taken from each page line's `tests` and `passed` less the
slice's. A test with several tags counts under each of them, so the other tests of a tag slice leave out only the
tests that carry that tag, and co-tagged tests stay in the other tests of the other tags.

Each slice (the kinds `intervals` prints) holds `{"documents", "effective_documents", "tests", "agreement", "beyond_headline", "flag",
"splits_used": {"agreement", "beyond_headline"}}`, and `kind` when flagged. A split is skipped for a number when it
is undefined: a half has no slice tests (or, for `beyond_headline`, no tests outside the slice), or the runs'
pass rates in a half (for `beyond_headline`, their pass rates on the other tests) have no variance. A number
undefined in more than 20% of the splits is null, with a `reason`, and `flag` is false. A slice of fewer than
`--min-documents` effective documents (compared with `effective_documents`, not the raw `documents`: ten documents
of which one holds nearly all the tests are worth about one), or one covering all the tests ("no tests outside the slice"), also has null numbers.
The counts `slices_with_numbers` and `slices_without_numbers` always cover every slice, also with `--flagged`,
which prints only the flagged ones.

The flag depends on the runs given: a few near-identical systems rank by noise, and a half of few documents is
noisy. It says a slice can't rank these systems reproducibly, or only as the other tests do, on this dataset, not
that its tests are wrong, and it isn't corrected for reading many slices at once. In Python:

```python
from omni_parse_bench import uncertainty

uncertainty.reliability({"run-a": pages_a, "run-b": pages_b, ...},   # at least 5
                        splits=100, seed=0, threshold=0.7, min_documents=10)
```
