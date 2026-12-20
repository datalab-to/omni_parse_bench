"""Characterization of `mathread`, the one home of the math pairing, fold and script helpers.

The expected outputs are frozen: `tests/data/mathread_golden.json` holds digests of what `mathread`'s
helpers (`reading`, `escaped_plain`, `segments`, `scripts`, `exponents`, and `project_math`) return over
the corpus in `tests/data/mathread_corpus.json`. Any change to a digest here is a behavior change.
"""

import hashlib
import itertools
import json

from support.paths import ROOT
from support.witness import witness_check

from omni_parse_bench.math import mathread
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import tags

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
    assert len(CORPUS) == GOLDEN["n"] and digest(CORPUS) == GOLDEN["corpus_sha256"]


def test_reading_is_frozen():
    assert digest(mathread.reading(s) for s in CORPUS) == GOLDEN["digest"]["reading"]


def test_escaped_plain_is_frozen():
    assert digest(mathread.escaped_plain(s) for s in CORPUS) == GOLDEN["digest"]["escaped_plain"]


def test_exponents_are_frozen():
    got = digest((mathread.exponents(s, mathread.reading(s)), mathread.exponents(s, "R")) for s in CORPUS)
    assert got == GOLDEN["digest"]["exponents"]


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
                for baseline in (False, True):
                    segs_u, escaped = mathread.unescape(segs)
                    yield mathread.project_math(segs_u, escaped, baseline)[:3]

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
        with witness_check(locals()):
            assert not hasattr(reader, name), name
    assert not hasattr(chain, "_math_exponents")
