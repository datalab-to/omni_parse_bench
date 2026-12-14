"""Characterization of the quantity recognizer `qtyscan._qty_one` / `_qty_end` before its refactor: every
start of a fixed corpus under every flag combination, pinned by hash of the (end, core) pairs."""

import hashlib
import itertools

from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import qtyscan, tags
from omni_parse_bench.reading.reader import linescan

SUP_OPEN, SUP_CLOSE, SB = tags.SUP_OPEN, tags.SUP_CLOSE, tags.SOFT_BREAK
CORPUS = [
    "12.5 kg",
    "-5",
    "- 5",
    "+ $5",
    "$ 45",
    "$-5",
    "$ - 5",
    "-$5",
    "-USD5",
    "USD 5",
    "100USD12",
    "10USD",
    "10 USD",
    "10USD 5",
    "€5,00",
    "5€",
    "5 %",
    "4.8 %",
    "4.8 kg",
    "3 m²",
    "3 m2",
    "kg-1 5",
    "9 m s-1",
    "2e5",
    "2E-5",
    "1e+3x",
    "3x4",
    "3 × 4",
    "3х4",
    ".5",
    "$ .5",
    "-.5",
    "12/25/2024",
    "2024-12-25",
    "31.12.24",
    "13/13/2024",
    "1/2",
    "1/2/3",
    "1/2 kg",
    "a/1/2",
    "J-800/50",
    "Q-3 m²",
    "RNA-400 mL",
    "12.5,3",
    "1,066.50",
    "7,2016",
    "1 234 567",
    "1'234'567",
    "1’234",
    "12'34",
    "1,234,5",
    "3千5百万",
    "5万",
    "3 万",
    "五万",
    "1.5億",
    "10 mg/mL",
    "5 kg·m/s2",
    "x5",
    "5abc",
    "5a",
    "5 a",
    "٣٤٥ kg",
    "१२३",
    "12٣",
    f"10{SUP_OPEN}-3{SUP_CLOSE} m",
    f"m{SUP_OPEN}2{SUP_CLOSE}",
    "10⁻³",
    "10²",
    "5⁻",
    "5 kg",
    "5 %",
    "5 °C",
    "98.6°F",
    "5 -",
    "5-",
    "5-6",
    "5 - 6",
    "$5.00USD",
    "5 €",
    "£ 5",
    "5 ¥ 6",
    "100%",
    "100 %5",
    "5‰",
    "0.5‰",
    "5'",
    "5″",
]
FLAGS = (
    "sign_ok",
    "sup_exponent",
    "spaced_ok",
    "dot",
    "spaced_suffix",
    "exponent",
    "spaced_unit",
    "spec",
    "second",
)


def digest(fn, flags) -> str:
    h = hashlib.sha256()
    for s in CORPUS:
        for i in range(len(s) + 1):
            for combo in itertools.product((False, True), repeat=len(flags)):
                h.update(repr((s, i, combo, fn(s, i, **dict(zip(flags, combo, strict=True))))).encode())
    return h.hexdigest()[:16]


def test_qty_one_is_pinned():
    assert digest(qtyscan._qty_one, FLAGS) == PINNED["one"]


def test_qty_end_is_pinned():
    assert digest(qtyscan._qty_end, FLAGS[:-1]) == PINNED["end"]


PINNED = {"line": "d74fde16bd79a840", "one": "44b1e132c66be596", "end": "55ce01a89d36db7c"}


LINES = CORPUS + [
    "see [1] and [a] 5[2] x²  ³ note",
    f"foo- bar baz-{SB}qux",
    f"develop- ers and con-{SB}sume",
    "USD 30 and 5 USD, EUR30price",
    "0x1F 4K 8K",
    "A-12b J-800/50 5501_5506del M-1s-1",
    "3.2x-1.5 3x4 2 x 3",
    "kg-1 s⁻¹ m·s-2",
    f"  a \u00a0 b{SB}c  ",
    "日本 語 5万3千 12 ℃",
    "12，345 1。13，3。99 (1，2)",
    "- 5 -5 - x 5 -- 6 +5 ± 3",
    "$30price $+2KG 5$ 5 €",
    "១២៣ ទី១",
    "word　word",
    "",
]
RULE_SETS = {
    "all": reader.RULES,
    "none": (),
    "spec": (*reader.RULES, "in_cell"),
    "fold": (*reader.RULES, "math_fold"),
}


def lines_digest() -> str:
    h = hashlib.sha256()
    for s in LINES:
        for name, rules in RULE_SETS.items():
            for output, cut in itertools.product((False, True), repeat=2):
                recs: list = []
                linescan.tokenize_line(
                    s,
                    [frozenset()] * len(s),
                    lambda *r, recs=recs: recs.append(r),
                    output=output,
                    rules=frozenset(rules),
                    cut=cut,
                    printed=frozenset({1}),
                    no_wrap=frozenset({3}),
                )
                h.update(repr((s, name, output, cut, recs)).encode())
    return h.hexdigest()[:16]


def test_tokenize_line_is_pinned():
    assert lines_digest() == PINNED["line"]
