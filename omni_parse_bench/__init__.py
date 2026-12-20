"""Omni Parse Bench: yes/no tests on single pages, graded against a system's outputs.

- `data`: a dataset's pages;
- `task`: the parse task;
- `benchmark.default()`: the whole benchmark;
- `scorers.unit_tests`: grading, on its own, with no files and no network; and
- `harness`: producing predictions (`pip install 'omni-parse-bench[harness]'`), which grading never imports.

Under grading sit the layers the scorers share: `reading` (an output's HTML read into blocks, lines and
tokens), the normalizer chain that matches a test's text against them, `tables`, and the math, mark and
quantity readers. `views` and `markdown` are re-exported here for code that imports them from the
package.

docs/design.md has the full design.
"""

from omni_parse_bench import data, scorers
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import UnitTests, Verdict, check, gold, lines, score, summarize


def __getattr__(name: str):
    if name == "markdown":
        from omni_parse_bench.harness import markdown

        return markdown
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "check",
    "data",
    "gold",
    "lines",
    "markdown",
    "score",
    "scorers",
    "summarize",
    "UnitTests",
    "Verdict",
    "views",
]
