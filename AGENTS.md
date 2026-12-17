# omni-parse-bench

A document-parsing benchmark: yes/no unit tests on single pages, graded by plain code against a
parser's saved outputs. It is a task package on
[omni-bench-core](https://github.com/datalab-to/omni-bench-core), which runs the predict-and-grade
loop; [omni-extract-bench](https://github.com/datalab-to/omni_extract_bench) is its sibling for
structured extraction. Published to PyPI as `omni-parse-bench`, with the `opb` command. User
documentation: the README and `docs/`.

## Layout

| Path | What it is |
| --- | --- |
| `omni_parse_bench/` | The scorer (`scorers/`, `reading/`, `chain/`, `math/`, `tables/`), the task and the `opb` CLI (`cli.py`) |
| `omni_parse_bench/harness/` | The system adapters that produce predictions; `providers/serve/` has a folder that serves each open model |
| `tests/` | The scorer, harness and package tests, by folder; `tests/README.md` lists them |
| `docs/` | The scoring reference (`scoring/`), API, providers, running, leaderboard, contributor docs and release notes |
| `scripts/` | `doc_counts.py` (the count markers in the docs), `charts.py` (the README's charts), `reproduce_gemini4.py` |
| `licenses/` | The license of each data source |

## Setup and checks

```bash
uv sync --frozen --extra dev
uv run ruff check omni_parse_bench tests
uv run pytest -q -n auto -k "not (graded_quickly or well_under_a_second or stay_fast)"
uv run pytest -q -k "graded_quickly or well_under_a_second or stay_fast"   # timing tests, alone
```

This is what CI runs on every PR (`test.yml`). The timing tests run serially because they time out
when they share cores. CI also runs a smoke subset (`tests/package tests/scorers tests/harness`) on
Python 3.12 and 3.14. The tests need no API keys. Running a system end to end (`opb run`)
needs its API key or a served model, and downloading the dataset needs the `benchmark` extra.

## Rules

- Follow the repo's [CONTRIBUTING.md](CONTRIBUTING.md): it says how to record a change in
  `CHANGELOG.md` and how tests and scoring pages are written. Write PR descriptions with the
  headings in the PR template.
- Title PRs as Conventional Commits, `<type>(<scope>): <description>`; the guide lists the types.
  Add a scope naming the part of the repo you changed, usually a package or top-level folder
  (`fix(cli): ...`); leave it out only when no single part fits. PRs are squash-merged, so the
  title becomes the commit message.
- Keep each PR to one change. Match the patterns and tests near the code you change, and don't
  reformat unrelated files.
- Run the smallest relevant checks first, and say in the PR which checks you didn't run and why.
- Add your change under `## [Unreleased]` in `CHANGELOG.md`, with its score impact, as
  CONTRIBUTING.md says. Don't bump the version unless a maintainer asks: merging a version bump
  publishes to PyPI. When asked, load the `release` skill.
- When you change a CLI flag, Python API, test type or output format, update the README and the
  page in `docs/` that describes it.
- The counts between `<!-- count:... -->` markers are generated from `docs/counts.json`; don't edit
  them by hand. Run `uv run python scripts/doc_counts.py --write` after changing the file.
- Don't commit API keys, model weights, or documents you don't have the rights to share.

## Skills

Skills live in `.agents/skills/`; `.claude/skills` is a link to the same folder.

- `release`: bump the version and write the changelog section.
