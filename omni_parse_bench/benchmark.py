"""Omni Parse Bench: the parse task (`task.Parse`) on a dataset, graded by its unit tests (`UnitTests`)."""

from pathlib import Path

from omni_bench_core import benchmark as core

from omni_bench_core import data as core_data

from omni_parse_bench import data, task
from omni_parse_bench.scorers.unit_tests import UnitTests


def default(dataset: str | Path = data.DEFAULT_DATASET, manifest: str = core_data.MANIFEST) -> core.Benchmark:
    """Omni Parse Bench on `dataset`'s `manifest`: each page asks for the outputs its tests read, and every
    test is graded. Another task or other scorers make another benchmark, built directly with
    `omni_bench_core.benchmark.Benchmark`.

        from omni_parse_bench import benchmark
        from omni_parse_bench.harness.providers import datalab

        if __name__ == "__main__":
            b = benchmark.default()                               # the published dataset
            b.run(datalab.Datalab(mode="accurate"), out="runs", sample=20)
            b.grade("mine/")                                      # a folder of your own predictions"""
    return core.Benchmark(task.Parse(), dataset, [UnitTests()], manifest)
