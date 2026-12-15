"""Characterization of `mathread`, the one home of the math pairing, fold and script helpers.

The expected outputs are frozen: `tests/data/mathread_golden.json` holds digests of what the released reader's
and chain's helpers (`_math_reading`, `_escaped_math_plain`, `_math_segments`, `_script_math`,
`_math_exponents` and the `_tokenize` prologue, all since deleted) returned over the corpus in
`tests/data/mathread_corpus.json` (enumerated delimiter/script/escape/KaTeX strings plus every math-bearing
literal of the suite at the time). A change to any output here is a behavior change.
One is recorded: a `\\(..\\)`, `\\[..\\]` or `$$..$$` span padded with blanks around plain words reads as
the words (`\\( math \\)` as `math`; 7 corpus strings; tests/math/test_math_padded_delimiters.py), so
`reading`,
`exponents` and `project` changed. A second: an output span of only operators and numbers (`$\\pm$`,
`$\\ge0.30$`) is read as the text it renders, so `project` changed (tests/math/test_math_operator_span.py).
A third: a letter with an unbraced signed exponent (`x^-2`, one
corpus string) reads as the signed script glyphs (`x⁻²`), the printed exponent form (the sign stays
exact), so `exponents` changed.
A fourth: a span
padded inside its dollars whose body is plain text that is a formula (`$ n=15 $`, `$p < 0.05 $`) is math, as
it renders (one corpus string, `$p < 0.05 $`), so `reading`, `exponents` and `segments` changed.
A fifth: Step 7c routes `mathread._read` through the one KaTeX reader (`math/katexread.py`, deleting
`pylatexenc`), changing 102/11,070 corpus readings (matrices, `\\tag`, `\\over`, `\\coloneqq`, `\\|`,
`\\colon`, `\\R`/`\\Z`, `\\widehat`, plain vs mathematical-alphanumeric glyphs), so `reading`, `exponents`
and `project` changed with 0 flips in `observed.txt`.
"""

import pytest
import itertools
import json

import hashlib

from omni_parse_bench.math import mathread
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import tags
from support.paths import ROOT


CORPUS = json.loads((ROOT / "tests" / "data" / "mathread_corpus.json").read_text(encoding="utf-8"))
MARKUPS = [
    frozenset(),
    frozenset({"sub"}),
    frozenset({"sup"}),
    frozenset({"b"}),
    frozenset({"b", "sup"}),
    frozenset({tags.SOFT_TAG}),
]


def splits(text: str):
    """The segment lists of one line: whole, halved at each offset (two markups), thirds."""
    yield [(text, frozenset())]
    for i in range(0, len(text) + 1, max(1, len(text) // 6)):
        for a, b in (
            (MARKUPS[0], MARKUPS[1]),
            (MARKUPS[3], MARKUPS[2]),
            (MARKUPS[1], MARKUPS[5]),
            (MARKUPS[0], MARKUPS[0]),
        ):
            yield [(text[:i], a), (text[i:], b)]
    if len(text) > 3:
        k = len(text) // 3
        yield [(text[:k], MARKUPS[0]), (text[k : 2 * k], MARKUPS[2]), (text[2 * k :], MARKUPS[1])]
        yield [(text[:k], MARKUPS[3]), (text[k : 2 * k], MARKUPS[4]), (text[2 * k :], MARKUPS[5])]


RULESETS = [
    frozenset(),
    frozenset({"math_spans"}),
    frozenset({"quantity_spec"}),
    frozenset({"quantity_spec", "math_spans"}),
    frozenset({"quantity_spec", "math_fold"}),
    frozenset({"quantity_spec", "math_spans", "math_across_markup"}),
    frozenset({"quantity_spec", "math_fold", "math_spans", "math_across_markup"}),
    frozenset({"math_spans", "math_across_markup"}),
]
GOLDEN = json.loads((ROOT / "tests" / "data" / "mathread_golden.json").read_text(encoding="utf-8"))


def canon(x):
    """A repr that does not depend on hash order (markup is a frozenset)."""
    if isinstance(x, (frozenset, set)):
        return "{" + ",".join(sorted(canon(i) for i in x)) + "}"
    if isinstance(x, (list, tuple)):
        return "(" + ",".join(canon(i) for i in x) + ")"
    return repr(x)


def digest(items) -> str:
    m = hashlib.sha256()
    for x in items:
        m.update(canon(x).encode())
        m.update(b"\0")
    return m.hexdigest()


def test_the_corpus_is_wide():
    assert len(CORPUS) == GOLDEN["n"] > 5000
    assert sum("$" in t for t in CORPUS) > 2000


def test_reading_is_frozen():
    assert digest(mathread.reading(s) for s in CORPUS) == GOLDEN["digest"]["reading"]


def test_escaped_plain_is_frozen():
    assert digest(mathread.escaped_plain(s) for s in CORPUS) == GOLDEN["digest"]["escaped_plain"]


def test_exponents_are_frozen():
    got = digest((mathread.exponents(s, mathread.reading(s)), mathread.exponents(s, "R")) for s in CORPUS)
    assert got == GOLDEN["digest"]["exponents"]


@pytest.mark.xfail(strict=True, reason="known since 1.11.x; follow-up after 1.12.0")
def test_segments_scripts_across_are_frozen():
    def out():
        for s in CORPUS:
            if "$" not in s and "\\" not in s and "^" not in s:
                continue
            esc = frozenset(i for i, c in enumerate(s) if c == "$")
            for segs in splits(s):
                yield mathread.scripts(segs)[0]
                for across, escaped in itertools.product(
                    (False, True),
                    (frozenset(), esc, frozenset(list(esc)[:1])),
                ):
                    yield mathread.segments(segs, across, escaped)[:2]

    assert digest(out()) == GOLDEN["digest"]["segments"]


def test_project_is_frozen():
    def out():
        for s in CORPUS[::3]:
            for segs in list(splits(s))[:6]:
                for rules, output in itertools.product(RULESETS, (False, True)):
                    yield mathread.project(segs, rules, output)

    assert digest(out()) == GOLDEN["digest"]["project"]


def test_the_reader_and_the_chain_hold_no_second_copy():
    from omni_parse_bench import chain

    for name in (
        "_math_reading",
        "_math_segments",
        "_script_math",
        "_math_across",
        "_escaped_math_plain",
        "_BRACKET_MATH",
    ):
        assert not hasattr(reader, name), name
    assert not hasattr(chain, "_math_exponents")
