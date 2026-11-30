"""Characterisation: `mathread` (the ported math helpers) equals the reader's and the chain's originals everywhere.

No behaviour is asserted of the originals beyond equality: a port that differs on any input here is a refactor bug.
"""
from __future__ import annotations

import ast
import itertools
import json
import re
from pathlib import Path

import pytest

from omni_parse_bench import chain, mathread, reader

ROOT = Path(__file__).resolve().parents[1]

ATOMS = [
    "$", "$$", "\\$", "\\(", "\\)", "\\[", "\\]", "x", "a b", "x^2", "x_i", "x^{10}", "x ^2", "10^5", "H_2O", "\\alpha", "\\pi",
    "\\frac{a}{b}", "\\mathrm{kg}", "\\text{ m}^{-1}", "5", "12.5", " ", "  ", "\n", "%", "\\%", "\\&", "\\_", "\\#", "€", "US$5",
    "\\sqrt{2}", "\\sum_{i=1}^{n}", "<", "é", "$5", "5$", "\\", "^", "_", "{", "}", "\\\\", "\\mathbf{U}", "\\left(", "\\right)",
]


def enumerations(limit: int = 3) -> list[str]:
    out = {""}
    for n in range(1, limit + 1):
        out.update("".join(c) for c in itertools.product(ATOMS[:24], repeat=n) if n < 3 or sum(len(x) for x in c) < 12)
    out.update("".join(c) for c in itertools.product(ATOMS[24:], repeat=2))
    return sorted(out)


def harvested() -> list[str]:
    out: set[str] = set()
    for p in (ROOT / "tests").rglob("*.py"):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and ("$" in n.value or "\\(" in n.value or "\\[" in n.value or "^" in n.value):
                out.add(n.value)
    for p in (ROOT / "tests" / "data").glob("*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            out.add(row.get("html", ""))
            out.update(re.findall(r'"text": "([^"]*)"', line))
            for t in re.findall(r">([^<]+)<", row.get("html", "")):
                out.add(t)
    return sorted(out)


CORPUS = sorted(set(enumerations()) | set(harvested()))
MARKUPS = [frozenset(), frozenset({"sub"}), frozenset({"sup"}), frozenset({"b"}), frozenset({"b", "sup"}), frozenset({reader._SOFT})]


def splits(text: str):
    """The segment lists of one line: whole, halved at each offset (two markups), thirds."""
    yield [(text, frozenset())]
    for i in range(0, len(text) + 1, max(1, len(text) // 6)):
        for a, b in ((MARKUPS[0], MARKUPS[1]), (MARKUPS[3], MARKUPS[2]), (MARKUPS[1], MARKUPS[5]), (MARKUPS[0], MARKUPS[0])):
            yield [(text[:i], a), (text[i:], b)]
    if len(text) > 3:
        k = len(text) // 3
        yield [(text[:k], MARKUPS[0]), (text[k : 2 * k], MARKUPS[2]), (text[2 * k :], MARKUPS[1])]
        yield [(text[:k], MARKUPS[3]), (text[k : 2 * k], MARKUPS[4]), (text[2 * k :], MARKUPS[5])]


def test_the_corpus_is_wide():
    assert len(CORPUS) > 5000
    assert sum("$" in t for t in CORPUS) > 2000


def test_reading_and_escaped_plain_and_exponents_equal_the_originals():
    for s in CORPUS:
        assert mathread.reading(s) == reader._math_reading(s), s
        assert mathread.escaped_plain(s) == reader._escaped_math_plain(s), s
        assert mathread.exponents(s, mathread.reading(s)) == chain._math_exponents(s, reader._math_reading(s)), s
        assert mathread.exponents(s, "R") == chain._math_exponents(s, "R"), s


def test_segments_scripts_across_equal_the_originals():
    for s in CORPUS:
        if "$" not in s and "\\" not in s and "^" not in s:
            continue
        esc = frozenset(i for i, c in enumerate(s) if c == "$")
        for segs in splits(s):
            assert mathread.scripts(segs) == reader._script_math(segs), segs
            for across, escaped in itertools.product((False, True), (frozenset(), esc, frozenset(list(esc)[:1]))):
                assert mathread.segments(segs, across, escaped) == reader._math_segments(segs, across, escaped), (segs, across, escaped)


def test_the_pairing_primitive_equals_the_three_inline_copies():
    from omni_parse_bench import mathspans

    for s in CORPUS:
        brackets = [m for m in reader._BRACKET_MATH.finditer(s) if "$" not in m[0][2:-2]]
        apart = tuple((m.start(), m.end()) for m in brackets)
        old = sorted({(m.start(), m.end()) for m in brackets} | {(x.start, x.end) for x in mathspans.find(s, apart=apart)})
        assert mathread.spans(s) == old, s


@pytest.mark.parametrize("src", ["$a$", "x_{1}^{2}", "\\alpha+\\beta", "$$\\frac{1}{2}$$", "\\(x\\)", "<math>"])
def test_known_readings_do_not_regress(src):
    assert mathread.reading(src) == reader._math_reading(src)


def _inline(segs, rules, output):
    """The reader's `_tokenize` prologue, verbatim from the original, over the original helpers."""
    maths: list = []
    escaped: set[int] = set()
    if "quantity_spec" in rules and any("\\$" in t for t, _ in segs):
        plain, pos = [], 0
        for text, markup in segs:
            head, *rest = text.split("\\$")
            for part in rest:
                escaped.add(pos + len(head))
                head += "$" + part
            plain.append((head, markup))
            pos = pos + len(head)
        segs = plain
    if output and "quantity_spec" in rules and any("sub" in m or "sup" in m for _, m in segs):
        segs = reader._script_math(segs)
    if "math_spans" in rules and (output or "quantity_spec" not in rules):
        segs, maths = reader._math_segments(segs, "math_across_markup" in rules, frozenset(escaped))
    elif "quantity_spec" in rules and ("math_fold" in rules or (not output and "math_spans" in rules)):
        segs, spans = reader._math_segments(segs, "math_across_markup" in rules, frozenset(escaped))
        segs = [
            (chain._math_exponents(src := spans.pop(0), reader._math_reading(src)), (m - {reader._MATH_SEG}) | {reader._MATH_FOLD}) if reader._MATH_SEG in m else (t, m)
            for t, m in segs
        ]
    return segs, maths


RULESETS = [
    frozenset(), frozenset({"math_spans"}), frozenset({"quantity_spec"}), frozenset({"quantity_spec", "math_spans"}),
    frozenset({"quantity_spec", "math_fold"}), frozenset({"quantity_spec", "math_spans", "math_across_markup"}),
    frozenset({"quantity_spec", "math_fold", "math_spans", "math_across_markup"}), frozenset({"math_spans", "math_across_markup"}),
]


def test_project_equals_the_tokenize_prologue():
    for s in CORPUS[::3]:
        for segs in list(splits(s))[:6]:
            for rules, output in itertools.product(RULESETS, (False, True)):
                assert mathread.project(segs, rules, output) == _inline(segs, rules, output), (segs, rules, output)
