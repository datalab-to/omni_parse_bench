# Contributing

## Changelog

`CHANGELOG.md` records every release. Add your change under a `## [Unreleased]` heading at the top (create it if absent) in the same pull request.

- **Score impact.** A pull request that can change a verdict or a score adds a line under a `### Score impact`
  heading in `Unreleased`. That covers the scorer, normalization, the views, the test types, the summary's
  numbers, and the dataset expectations. Say which test types or folds change, and the direction (more or fewer
  passes). Give the counts from a regrade of saved predictions if you have them, or say they were not measured.
  If no verdict can change, say so.
- Put other changes under `Added`, `Changed`, `Fixed`, `Removed` or `Data and format`, one line each, with the
  pull request number.
- At release time, the `Unreleased` entries move under the new version's heading, with its tag date. Say whether
  the published leaderboard was regraded.

## Tests and scoring pages

How tests are built is in [docs/contributors/building-tests.md](docs/contributors/building-tests.md). How the scoring
pages are written, and the checks that keep their tables, reasons and counts true, is in
[docs/contributors/style.md](docs/contributors/style.md). The mechanics behind the tests are in
[docs/contributors/internals.md](docs/contributors/internals.md), and the places where the scorer reads a rule in a
particular way are in [docs/contributors/design-deltas.md](docs/contributors/design-deltas.md).

The case tables, counts and the schema table in `docs/scoring` are generated and equal what the code gives, and a page cites only cases that exist (`tests/docs/test_why_tables.py`, `tests/docs/test_scoring_reference.py`).
