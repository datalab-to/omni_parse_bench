"""Characterisation of the quantity recogniser `reader._qty_one` / `_qty_end` before its refactor: every start of
a fixed corpus under every flag combination, pinned by hash of the (end, core) pairs."""

from __future__ import annotations

import hashlib
import itertools

from omni_parse_bench import reader

SUP_OPEN, SUP_CLOSE = reader.SUP_OPEN, reader.SUP_CLOSE
CORPUS = [
    "12.5 kg", "-5", "- 5", "+ $5", "$ 45", "$-5", "$ - 5", "-$5", "-USD5", "USD 5", "100USD12", "10USD", "10 USD", "10USD 5",
    "€5,00", "5€", "5 %", "4.8 %", "4.8 kg", "3 m²", "3 m2", "kg-1 5", "9 m s-1", "2e5", "2E-5", "1e+3x", "3x4", "3 × 4", "3х4",
    ".5", "$ .5", "-.5", "12/25/2024", "2024-12-25", "31.12.24", "13/13/2024", "1/2", "1/2/3", "1/2 kg", "a/1/2", "J-800/50",
    "Q-3 m²", "RNA-400 mL", "12.5,3", "1,066.50", "7,2016", "1 234 567", "1'234'567", "1’234", "12'34", "1,234,5",
    "3千5百万", "5万", "3 万", "五万", "1.5億", "10 mg/mL", "5 kg·m/s2", "x5", "5abc", "5a", "5 a", "٣٤٥ kg", "१२३", "12٣",
    f"10{SUP_OPEN}-3{SUP_CLOSE} m", f"m{SUP_OPEN}2{SUP_CLOSE}", "10⁻³", "10²", "5⁻", "5 kg", "5 %", "5 °C", "98.6°F",
    "5 -", "5-", "5-6", "5 - 6", "$5.00USD", "5 €", "£ 5", "5 ¥ 6", "100%", "100 %5", "5‰", "0.5‰", "5'", "5″",
]
FLAGS = ("sign_ok", "sup_exponent", "spaced_ok", "dot", "spaced_suffix", "exponent", "spaced_unit", "spec", "second")


def digest(fn, flags) -> str:
    h = hashlib.sha256()
    for s in CORPUS:
        for i in range(len(s) + 1):
            for combo in itertools.product((False, True), repeat=len(flags)):
                h.update(repr((s, i, combo, fn(s, i, **dict(zip(flags, combo, strict=True))))).encode())
    return h.hexdigest()[:16]


def test_qty_one_is_pinned():
    assert digest(reader._qty_one, FLAGS) == PINNED["one"]


def test_qty_end_is_pinned():
    assert digest(reader._qty_end, FLAGS[:-1]) == PINNED["end"]


PINNED = {"one": "d81d8bbb1f1667e1", "end": "885c7b72d9d61ef6"}
