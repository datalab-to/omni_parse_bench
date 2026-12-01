# Running and grading

The parts of the quickstart in the README, in full: a run, its config, models you serve, resuming, grading, and
the commands that read a graded run.

## A run

A run is one system on one dataset. It works in three stages:

1. Plan: check the config, the system's keys and the dataset's files before any call;
2. Predict: send each page to the system and save each answer in the run's folder; and
3. Grade: score the saved answers. Grading calls no system, so it can be done again for free.

## A config

A run is one config: a YAML file with every key written out. `opb init` writes one for a registered system, every
option at its default, and on our dataset:

```bash
opb init datalab > datalab.yaml
```

```yaml
dataset: hf://datasets/datalab-to/omni_parse_bench   # a folder, or a Hugging Face dataset
manifest: manifest.parquet                           # which of its pages, with which files
scorers:
  unit_tests: {}
rows:
  sample: 0
  limit: 0
  only: null
timeout: 900.0           # seconds
workers: 0               # pages in flight at once; 0 for the system's default
system:
  datalab:
    mode: accurate
    ...
```

`opb systems` lists every system you can run; `opb systems <name>` shows its options and the key it needs.

`--set path=value` changes one value the file has, read as YAML, and refuses a path it hasn't. This runs Datalab
on 5 pages:

```bash
export DATALAB_API_KEY=...
opb run --config datalab.yaml --set rows.sample=5 --out runs/
```

`opb run` shows the plan and asks before calling any system (`-y` skips the question).

## Models you serve

Each open model has a folder, `omni_parse_bench/harness/providers/serve/<model>/`, that serves it on any GPU host:

```bash
docker build -t opb-chandra-ocr omni_parse_bench/harness/providers/serve/chandra-ocr
docker run --gpus all -p 8001:8001 opb-chandra-ocr
opb init chandra-ocr > chandra.yaml
opb run --config chandra.yaml --set system.chandra-ocr.base_url=http://<host>:8001
```

The system's `served` option names the weights and their revision. Before any call, opb asks the server what it
serves, and refuses a run whose server serves something else.
[docs/providers.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/providers.md#serving-an-open-model)
has more information.

## The run folder

```
runs/datalab-20261026-185915-9c9e/
  config.yaml                         # resolved config; point to this to rerun
  settings.json                       # the question it answers and the launch; resume checks against it
  server.json                         # for a model you serve: what its server said it serves
  records/<page_id>.json              # the system's response in full (cost, raw response)
  predictions/<page_id>.json          # each page's outputs alone; all grading reads these
  unit_tests/summary.json             # the grade
  unit_tests/scores.jsonl             # one line per page
  unit_tests/details/<page_id>.jsonl  # one line per test, with its verdict
```

[docs/API.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/API.md#what-a-run-writes) lists every
field, and says [how to run on your own dataset](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/API.md#the-dataset).

## Resume

You can resume a run by giving a path to its folder.

```bash
opb resume runs/<run>                                         # continue where it stopped
opb resume runs/<run> --retry-failed                          # also ask again for timeouts, etc.
opb resume runs/<run> --retry-failed --set timeout=1800       # increase timeout
```

`opb reread runs/<run>` reads each run's saved answers again with the current adapter code, with no call; grade
the run again afterwards.

## Grade

`opb run` and `opb resume` grade their run when they finish. To grade a run again, or a folder of your own
predictions:

```bash
opb grade runs/datalab-20261021-160012-3f9a        # a run knows its own dataset
opb grade mine/ --dataset my-dataset/              # your predictions on your own dataset
```

A summary looks like this:

```json
{
  "scorer": "unit_tests",
  "run": "datalab-20261021-160012-3f9a",
  "rows": 5,
  "failed": {"system": 1, "unusable": 0, "no_answer": 0, "not_scored": 0},
  "coverage": 0.8,
  "headline": 0.657,
  "headline_is": "score",
  "score": 0.657,
  "families": {
    "text": {"score": 0.72, "tests": 120, "documents": 5},
    "tables": {"score": 0.59, "tests": 40, "documents": 3},
    "layout": {"score": 0.66, "tests": 30, "documents": 5}
  }
}
```

A failed page counts with all its tests failed (`UnitTests.score_failure`), in the headline and in each family.
`failed` says why pages failed, and `coverage` is the share of pages scored. `--partial` grades an unfinished run
anyway: its pages with no answer (or no score) fail, and the summary counts them under `partial`.

One page's outputs against its gold file, from the command line:

```bash
opb score --pred outputs.json --gold gold/<page_id>.json
```

## Reading a graded run

```bash
opb intervals runs/<run>                 # each score with an interval over its documents
opb compare runs/<a> runs/<b>            # the gap over the documents both runs have, with an interval
opb reliability runs/<r1> ... runs/<r5>  # which slices rank systems reproducibly, over 5 or more runs
```

`intervals` and `compare` take `--resamples`, `--seed` and `--level`; `reliability` takes `--splits`, `--seed`,
`--threshold` and `--min-documents`. [docs/API.md](https://github.com/datalab-to/omni_parse_bench/blob/main/docs/API.md#intervals-and-comparisons)
has the functions behind them.
