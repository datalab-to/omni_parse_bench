"""A dataset's unit tests:

- `UnitTests`: the scorer a run is graded with;
- `gold` and `check`: each page's tests, read and checked;
- `lines`: a page's verdicts as test lines; and
- `summarize`: test lines as one summary.
"""

import collections
import concurrent.futures as cf
import dataclasses
import functools
import hashlib
import statistics
import warnings
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures.process import BrokenProcessPool
from typing import Any, ClassVar

from omni_bench_core import run as runs
from omni_bench_core import scorer

from omni_parse_bench import data, errors, pooling, vocab

from . import compare, gold_cache
from . import lint as _lint
from . import tests as _tests
from .compare import Verdict

Line = Mapping[str, Any]  # a test line (`lines`)


@dataclasses.dataclass(frozen=True)
class _PageFile:
    folder: str
    size: int


def _score_page_file(s, job):
    """Let the core read, validate and score one page in the worker."""
    # The pinned omni-bench-core <0.15 supplies Run.at and the private Scorer._read, Scorer._scored,
    # and _score_one interfaces used here and in score_all; a compatibility test pins their signatures.
    row, page = job
    run = runs.Run.at(page.folder)
    failed, ready = scorer.Scorer._read(s, run, [row])
    return row.id, failed[row.id] if failed else scorer.Scorer._scored(s, ready)[row.id]


@dataclasses.dataclass(frozen=True)
class UnitTests(scorer.Scorer[data.Page, tuple[_tests.Test, ...], Mapping[str, Any]]):
    """Omni Parse Bench's scorer: each page's yes/no tests, run against its outputs. A test on an output the
    system didn't produce fails as "no <output> output", so a system with html alone scores 0 on layout.

    `outputs` names the outputs the system can produce, when it can't produce them all (html alone:
    `("html",)`). A test on any other output is then `unsupported`: neither passed nor failed, left out
    of every count, and a family it empties is left out of the summary. A run whose headline family is
    unsupported has no headline (`score` None), as a mean over the rest would rank it against systems
    graded on more. None, the default, grades every test.

    - A page's line in scores.jsonl holds `tests`, `passed` and `ids` (a digest of its test ids, which
      marks a line that carries the digests below), and `per_family` (each family's `tests` and `passed`)
      and the same counts by `per_tag`, `per_test_type`, `per_arg_kind` and `per_derivation`, with an `ids`
      digest for each tag and arg kind; its `row` holds the page's `document` and `suite`;
    - its details (`details/<page_id>.jsonl`) hold one test line per test (`lines`); and
    - the summary is `summarize` over every page, a failed one with all its tests failed (`score_failure`):
      the families in the order text, tables, layout, format, and the mean of the first three as the headline
      (`vocab.HEADLINE_FAMILIES`), then the same scores by tag, suite, test type, arg kind and derivation."""

    name: ClassVar[str] = "unit_tests"
    headline: ClassVar[str] = "score"
    batch_size: ClassVar[int | None] = None
    outputs: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.outputs is None:
            return
        outputs = tuple(self.outputs)
        if not outputs or not set(outputs) <= set(vocab.OUTPUT_TYPES) or len(set(outputs)) != len(outputs):
            raise ValueError(
                f"unit_tests outputs {self.outputs!r}: give the outputs the system can produce, each once, "
                f"from {list(vocab.OUTPUT_TYPES)}, or None for all"
            )
        object.__setattr__(self, "outputs", tuple(sorted(outputs)))

    def options(self) -> dict[str, Any]:
        """The scorer's options; `outputs` only when it is set, so the default keeps 1.13.2's options (`{}`)
        and with them its results folder (`unit_tests/`) and every saved run's grading."""
        out = super().options()
        if self.outputs is None:
            out.pop("outputs", None)
        else:
            out["outputs"] = list(self.outputs)
        return out

    def _read(self, run, rows):
        if type(self) is not UnitTests or self.pool != "process" or self.workers <= 1 or self.cache:
            return super()._read(run, rows)
        ready = []
        for row in rows:
            path = run.predictions / f"{row.id}.json"
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            ready.append((row, _PageFile(str(run.folder), size), None))
        return {}, ready

    def _scored(self, ready):
        if not ready or not isinstance(ready[0][1], _PageFile):
            return super()._scored(ready)
        jobs = sorted(
            ((dataclasses.replace(row, extra={}), page) for row, page, _ in ready),
            key=lambda x: x[1].size,
            reverse=True,
        )
        try:
            with cf.ProcessPoolExecutor(min(self.workers, len(jobs))) as pool:
                return dict(pool.map(functools.partial(_score_page_file, self), jobs, chunksize=1))
        except BrokenProcessPool as exc:
            raise ValueError(f"{self.name} scoring processes could not start or died") from exc

    def score_all(self, rows, preds, golds):
        """Score long outputs first in one process pool, returning results in page order."""
        if self.pool != "process" or min(self.workers, len(rows)) <= 1:
            return super().score_all(rows, preds, golds)

        def size(i):
            html = preds[i].get("html")
            return len(html.encode("utf-8", errors="surrogatepass")) if isinstance(html, str) else 0

        order = sorted(range(len(rows)), key=size, reverse=True)
        try:
            with cf.ProcessPoolExecutor(min(self.workers, len(rows))) as pool:
                results = list(
                    pool.map(
                        functools.partial(scorer._score_one, self),
                        (rows[i].id for i in order),
                        (preds[i] for i in order),
                        (golds[i] for i in order),
                        chunksize=1,
                    )
                )
        except BrokenProcessPool as exc:
            raise ValueError(
                f"{self.name} scores in {min(self.workers, len(rows))} processes, "
                "and they couldn't start or died. "
                "In a script, put the code that runs the benchmark under `if __name__ == "
                '"__main__":`, because each process imports the script again (macOS and Windows); '
                "otherwise a process ran out of memory"
            ) from exc
        out = [None] * len(rows)
        for i, result in zip(order, results, strict=True):
            out[i] = result
        return out

    def gold(self, row: data.Page) -> tuple[_tests.Test, ...]:
        """The page's tests."""
        return gold(row)

    def prediction(self, output: Any) -> Mapping[str, Any]:
        """The page's outputs: the one page of the prediction's `pages`, as a row is one page. A prediction
        that isn't `{"pages": [an object of outputs]}` is the system's failure: the page fails. An output
        of the wrong shape inside it fails only its own tests (`views.MalformedOutput`)."""
        pages = output.get("pages") if isinstance(output, dict) else None
        if not (isinstance(pages, list) and len(pages) == 1 and isinstance(pages[0], dict)):
            got = f"{len(pages)} pages" if isinstance(pages, list) else f"a JSON {type(output).__name__}"
            raise errors.SystemFailed(
                f'the prediction is {got}, not {{"pages": [the page\'s outputs]}}: a row is one page'
            )
        return pages[0]

    def score(self, pred: Mapping[str, Any], tests: Sequence[_tests.Test]) -> scorer.Score:
        unsupported = [] if self.outputs is None else [t for t in tests if t.output_type not in self.outputs]
        if unsupported:
            tests = [t for t in tests if t.output_type in self.outputs]
        vs = compare.score(pred, tests)
        by_id = {t.id: t for t in tests}
        result = {
            "tests": len(vs),
            "passed": sum(v.result == "pass" for v in vs),
            "ids": _ids(v.id for v in vs),
            "scorer_errors": sum(v.why.startswith(compare.SCORER_ERROR) for v in vs),
        }
        result |= _count(
            (
                v.result == "pass",
                (t := by_id[v.id]).test_type,
                t.derivation,
                t.tags,
                _tests.arg_kinds(t.test_type, t.args),
                t.id,
            )
            for v in vs
        )
        if self.outputs is not None:
            result["unsupported"] = dict(
                collections.Counter(vocab.FAMILIES[t.test_type] for t in unsupported)
            )
        return scorer.Score(
            result,
            [_test_line(v, by_id[v.id]) for v in vs]
            + [
                _test_line(
                    Verdict(t.id, "unsupported", f"the system doesn't produce {t.output_type} output"), t
                )
                for t in unsupported
            ],
        )

    def score_failure(self, tests: Sequence[_tests.Test]) -> scorer.Score:
        """A failed page: the score of a prediction with no outputs, so every test fails and the page costs
        its tests, not a page's share of the headline."""
        return self.score({}, tests)

    def detail_fields(self, row: data.Page) -> dict[str, Any]:
        """Each detail line's page (`page_id`, `suite`, `document`), so a page's details are test lines that
        `summarize` reads."""
        return {"page_id": row.page_id, "suite": row.suite, "document": row.document}

    def row_fields(self, row: data.Page) -> dict[str, Any]:
        return {"document": row.document, "suite": row.suite}

    def summarize(self, lines: Sequence[Line]) -> dict[str, Any]:
        """`score`, `families` and the slices (`per_tag`, `per_suite`, `per_test_type`, `per_arg_kind`,
        `per_derivation`), over every page's counts, a failed page's from `score_failure`. A line without a
        slice count or `row.suite` adds nothing to that slice. With `outputs`, `unsupported` counts each
        family's unsupported tests, and `score` is None when a headline family has any."""
        out = _summary(lines)
        if self.outputs is not None:
            out.setdefault("unsupported", {})
        return out

    def check_gold(self, rows: Sequence[data.Page]) -> None:
        """Every page's tests read and checked (`check`), before any call."""
        check(rows)


def gold(page: data.Page) -> tuple[_tests.Test, ...]:
    """The page's tests, from its gold file (`page.gt_path`) alone; refuses a page whose manifest `outputs`
    disagree with what its tests read."""
    if (cached := gold_cache.lookup_page(page)) is not None:
        return cached
    ts = _tests.read(page.gt_path)
    if not ts:
        raise ValueError(
            f"page {page.page_id!r}: its gold {page.gt_path} has no tests; give it tests, "
            "or drop the page from the manifest"
        )
    if frozenset(page.outputs) != _tests.wants(ts):
        raise ValueError(
            f"page {page.page_id!r}: the manifest says it is asked for "
            f"{list(page.outputs)}, but its tests read {sorted(_tests.wants(ts))}; the "
            "manifest is out of step with the gold"
        )
    return ts


def check(pages: Sequence[data.Page], references: Mapping[str, str] | None = None) -> tuple[_tests.Test, ...]:
    """Every test of `pages`, each page's checked (`gold`), and what no single page can show: a test id used
    twice. It is what publishing a dataset checks; grading needs none of it.

    Note: a gold file no manifest names isn't refused, since a dataset may hold several manifests, each naming
    some of the gold files."""
    root = pages[0].gt_path.parent.parent if pages else None
    if references is None and (hit := gold_cache.load_check(pages, root)) is not None:
        every, order_warnings = hit
        for msg in order_warnings:
            warnings.warn(msg, stacklevel=2)
        return every
    every = tuple(t for p in pages for t in gold(p))
    if twice := [i for i, n in collections.Counter(t.id for t in every).items() if n > 1]:
        raise ValueError(
            f"test ids used more than once, across the dataset: "
            f"{errors.counted(len(twice), 'id')}, e.g. {twice[:3]}; each test's id is "
            "unique in its dataset"
        )
    if empty := sorted({p.page_id for p in pages} - {t.page_id for t in every}):
        raise ValueError(
            f"pages with no tests: {errors.counted(len(empty), 'page')}, e.g. "
            f"{empty[:3]}; remove them or give them tests"
        )
    # `references` maps a page id to the transcription its tests were written from; a dataset ships none
    # today, so the loader's own run lints only the text of each pair (the repeated-copy check needs one)
    by_page = collections.defaultdict(list)
    for t in every:
        by_page[t.page_id].append(t)
    lint = [x for pid, ts in by_page.items() for x in _lint.order_lint(ts, (references or {}).get(pid))]
    order_warnings: list[str] = []
    if lint:
        msg = (
            f"order tests that may pass on unrelated copies: {errors.counted(len(lint), 'test')}, "
            f"e.g. {lint[:3]}"
        )
        order_warnings.append(msg)
        warnings.warn(msg, stacklevel=2)
    # the gold lint (lint.py): a gold that breaks a rule is refused, but for the claims its root lists as kept
    if hits := _lint.lint(pages, every, _lint.exemptions(root) if root else None):
        raise ValueError(f"gold lint: {_lint.counts(hits)}; e.g. {[tuple(h) for h in hits[:3]]}")
    if references is None:
        gold_cache.save_check(pages, root, every, order_warnings)
    return every


def _test_line(v: Verdict, t: _tests.Test) -> dict[str, Any]:
    """One test verdict serialized as a detail/test line."""
    return {
        "test_id": t.id,
        "test_type": t.test_type,
        "output_type": t.output_type,
        "derivation": t.derivation,
        "tags": list(t.tags),
        "args": t.args,
        "settings": t.settings,
        "result": v.result,
        "why": v.why,
    }


def lines(verdicts: Iterable[Verdict], tests: Iterable[_tests.Test], page: data.Page) -> list[dict[str, Any]]:
    """Each verdict of `page` as a test line: `page_id`, `suite`, `document`, `test_id`, `test_type`,
    `output_type`, `derivation`, `tags`, `args` and `settings` (the test's own, as its gold file states them),
    `result` and `why`. `summarize` reads any set of them."""
    by_id = {t.id: t for t in tests}
    on = {"page_id": page.page_id, "suite": page.suite, "document": page.document}
    return [on | _test_line(v, by_id[v.id]) for v in verdicts]


def summarize(lines: Iterable[Line]) -> dict[str, Any]:
    """Test lines (from `lines`) as one summary: `score`, the mean of the headline families' scores (text,
    tables, layout; all families present when none of them is), and `families`,
    each family's `score` (the share of its tests passed), `tests`, `documents` and `effective_documents`;
    then `per_tag`, `per_suite`, `per_test_type`, `per_arg_kind` and `per_derivation`, each a slice's entries
    shaped as a family's. `score` is None when there are no tests, and a slice with no tests is left out.

    Note: a test with several tags counts under each, so the tag slices' `tests` add up to at least the
    total; the suite, test type and derivation slices each add up to it exactly. The arg kind slice (text,
    number, latex: how the test's content is compared) counts a test under each kind its args use, and a
    `layout_kind` test under none, since its text only labels a place. A slice's score is its
    share of tests passed, not part of the headline.

    Note: a page's lines are those sharing a `page_id` (unique in a dataset); a line without `suite`,
    `tags` or `derivation` adds nothing to that slice.

    Note: a mean over families, each flat over its tests, so how many tests a family has never sets its
    weight. A document's tests pass or fail together (one misread table fails all its cells), so
    `documents` says how much a score rests on: a raw count. Scores are pooled over tests, so a document
    with many tests weighs more, and `effective_documents` is what the documents are worth as equal-sized
    ones (their test counts, summed over a document's pages, squared and summed, over the sum of their
    squares), rounded to 1 decimal.

    Note: a tag (or arg kind) that has the same tests as another of its slice, by a 64-bit digest of their
    ids (a collision is not impossible, only negligible), carries `same_tests_as`, the other keys, sorted.
    Nothing is merged or dropped; a report can show the group once. Only the tag and arg kind slices can
    have twins, since every test has one suite, test type and derivation. A key is compared only when every
    page carries the page-level `ids` digest and every page that holds the key carries its digest.

    Note: lines whose `result` is `"unsupported"` (from `UnitTests(outputs=...)`) are neither passed nor
    failed and are left out of every count and slice; when any are present, `unsupported` counts them by
    family and `score` is None if a headline family has any."""
    by_page: dict[str, list[Line]] = collections.defaultdict(list)
    unsupported: collections.Counter[str] = collections.Counter()
    for x in lines:
        if x["result"] == "unsupported":
            unsupported[vocab.FAMILIES[x["test_type"]]] += 1
            continue
        by_page[x.get("page_id", x["document"])].append(x)
    out = _summary(
        {
            "row": {"document": xs[0]["document"], **({"suite": xs[0]["suite"]} if "suite" in xs[0] else {})},
            "tests": len(xs),
            "passed": sum(x["result"] == "pass" for x in xs),
        }
        | ({"ids": _ids(x["test_id"] for x in xs)} if all("test_id" in x for x in xs) else {})
        | _count(
            (
                x["result"] == "pass",
                x["test_type"],
                x.get("derivation", ""),
                x.get("tags", ()),
                _tests.arg_kinds(x["test_type"], x.get("args", {})),
                x.get("test_id"),
            )
            for x in xs
        )
        for xs in by_page.values()
    )
    if unsupported:
        out["unsupported"] = dict(sorted(unsupported.items()))
        if set(unsupported) & set(vocab.HEADLINE_FAMILIES):
            out["score"] = None
    return out


MASK = 2**64
TWINS = ("per_tag", "per_arg_kind")  # the slices whose keys can select the same tests
_TEST_ID_INDEX = 5
_DIGEST_BYTES = 8


def _id_hash(test_id: str) -> int:
    digest = hashlib.blake2b(test_id.encode("utf-8", "surrogatepass"), digest_size=_DIGEST_BYTES).digest()
    return int.from_bytes(digest, "big")


def _ids(test_ids: Iterable[str]) -> int:
    """An order-independent digest of a set of test ids: the sum modulo 2**64 of a stable 64-bit hash of
    each (blake2b, not `hash()`, which changes between runs). Two sets of tests with the same count and
    digest have the same tests, up to a collision of 64 bits. A test id that is a lone surrogate still
    encodes (`surrogatepass`)."""
    return sum(map(_id_hash, test_ids)) % MASK


def _count(
    marks: Iterable[tuple[bool, str, str, Iterable[str], Iterable[str], str | None]],
) -> dict[str, dict[str, dict[str, int]]]:
    """One page's counts, each as `{key: {"tests", "passed"}}`: `per_family`, `per_tag`,
    `per_test_type`, `per_arg_kind` and `per_derivation`, from its tests' (passed, test type, derivation,
    tags, arg kinds, test id). A test counts once under each of its tags and of its arg kinds; a blank
    derivation counts under none; a test of a family outside the headline (`format`) counts in none of the
    tag, arg kind and derivation slices. The tag and arg kind counts also hold `ids`, the digest of the key's
    test ids (`_ids`), the only slices that can have twins; it is left out when a test has no id."""
    marks = list(marks)
    with_ids = all(m[_TEST_ID_INDEX] is not None for m in marks)
    out: dict[str, dict[str, dict[str, int]]] = {
        "per_family": {},
        "per_tag": {},
        "per_test_type": {},
        "per_arg_kind": {},
        "per_derivation": {},
    }
    for ok, test_type, derivation, tags, arg_kinds, test_id in marks:
        # Note: the format family is reported as a family, a suite and a test type, and in none of the slices
        # a text test's tags, arg kind and derivation pool: those are for what the headline families measure
        own = vocab.FAMILIES[test_type] not in vocab.HEADLINE_FAMILIES
        keys = {
            "per_family": [vocab.FAMILIES[test_type]],
            "per_tag": {} if own else dict.fromkeys(tags),
            "per_test_type": [test_type],
            "per_arg_kind": {} if own else dict.fromkeys(arg_kinds),
            "per_derivation": [derivation] if derivation and not own else [],
        }
        id_hash = _id_hash(str(test_id)) if with_ids else 0
        for slice_, ks in keys.items():
            for k in ks:
                c = out[slice_].setdefault(k, {"tests": 0, "passed": 0})
                c["tests"] += 1
                c["passed"] += ok
                if with_ids and slice_ in TWINS:
                    c["ids"] = (c.get("ids", 0) + id_hash) % MASK
    return out


def _entries(
    counts: Iterable[tuple[Any, ...]], order: Sequence[str] = (), twins: bool = False
) -> dict[str, Any]:
    """From (key, document, passed, tests[, ids]) counts, each key's `score`, `tests`, `documents` (a raw
    count), `effective_documents` (what the documents are worth as equal-sized ones, `pooling`, from each
    document's tests summed over its pages) and, when `twins`, `same_tests_as`: the other keys selecting
    the same tests (same `tests` and `ids` digest, see `_ids`), sorted. A key is compared only when every
    page that holds it has `ids`. The keys of `order` come first, then the rest
    sorted; a key with no tests is left out."""
    tests: collections.Counter[str] = collections.Counter()
    passed: collections.Counter[str] = collections.Counter()
    per_doc: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    digest: dict[str, int] = collections.defaultdict(int)
    missing: set[str] = set()
    for key, document, k, n, *ids in counts:
        tests[key] += n
        passed[key] += k
        per_doc[key][document] += n
        if ids and ids[0] is not None:
            digest[key] = (digest[key] + ids[0]) % MASK
        else:
            missing.add(key)
    keys = [*order, *sorted(tests.keys() - set(order))]
    out = {
        k: {
            "score": passed[k] / n,
            "tests": n,
            "documents": len(per_doc[k]),
            "effective_documents": round(pooling.effective_documents(per_doc[k].values()), 1),
        }
        for k in keys
        if (n := tests[k])
    }
    if twins:
        same: dict[tuple[int, int], list[str]] = collections.defaultdict(list)
        for k in out:
            if k not in missing:
                same[tests[k], digest[k]].append(k)
        for group in same.values():
            for k in group:
                if len(group) > 1:
                    out[k]["same_tests_as"] = sorted(set(group) - {k})
    return out


def _summary(pages: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """`score`, `families` and the slices, from score lines (a page's `row`, `tests`, `passed` and `_count`s);
    the families in `vocab.FAMILY_ORDER`, the test types in `vocab.FAMILIES` order, the arg kinds in
    `tests.KINDS` order, the other slices' keys sorted. A line without a count, or without `row.suite`, adds
    nothing to that slice."""
    pages = list(pages)
    # Twins require the page-level `ids` digest on every page line.
    twins = all("ids" in x for x in pages)

    def counted(name: str) -> Iterable[tuple[str, str, int, int, int | None]]:
        return (
            (k, x["row"]["document"], c["passed"], c["tests"], c.get("ids"))
            for x in pages
            for k, c in x.get(name, {}).items()
        )

    families = _entries(counted("per_family"), vocab.FAMILY_ORDER)
    head = [x["score"] for k, x in families.items() if k in vocab.HEADLINE_FAMILIES] or [
        x["score"] for x in families.values()
    ]
    suites = _entries(
        (x["row"]["suite"], x["row"]["document"], c["passed"], c["tests"])
        for x in pages
        if "suite" in x["row"]
        for k, c in x.get("per_family", {}).items()
        if k in vocab.HEADLINE_FAMILIES
    )
    auxiliary = {}
    for family in vocab.AUXILIARY_FAMILIES:
        if family not in families:
            continue
        per_suite = _entries(
            (x["row"]["suite"], x["row"]["document"], c["passed"], c["tests"])
            for x in pages
            if "suite" in x["row"]
            for k, c in x.get("per_family", {}).items()
            if k == family
        )
        auxiliary[family] = families[family] | {"per_suite": per_suite}
    errors_by_suite: dict[str, int] = collections.Counter()
    unsupported: collections.Counter[str] = collections.Counter()
    for x in pages:
        if "suite" in x["row"]:
            errors_by_suite[x["row"]["suite"]] += x.get("scorer_errors", 0)
        unsupported.update(x.get("unsupported", {}))
    unsupported_counts = dict(sorted((k, n) for k, n in unsupported.items() if n))
    score = (
        None
        if set(unsupported_counts) & set(vocab.HEADLINE_FAMILIES)
        else (statistics.fmean(head) if head else None)
    )
    out = {
        "score": score,
        "scorer_errors": sum(x.get("scorer_errors", 0) for x in pages),
        "scorer_errors_by_suite": {k: errors_by_suite.get(k, 0) for k in sorted(suites)},
        "families": families,
        "auxiliary": auxiliary,
        "per_tag": _entries(counted("per_tag"), twins=twins),
        "per_suite": dict(sorted(suites.items())),
        "per_test_type": _entries(counted("per_test_type"), tuple(vocab.FAMILIES)),
        "per_arg_kind": _entries(counted("per_arg_kind"), tuple(_tests.KINDS), twins=twins),
        "per_derivation": _entries(counted("per_derivation")),
    }
    if unsupported_counts:
        out["unsupported"] = unsupported_counts
    return out
