"""Equivalence and linear-time bound for `table_cells._run_gone` (trailing leader runs)."""

import itertools
import random
import re
import time

from omni_parse_bench.reading import leaders
from omni_parse_bench.scorers.unit_tests import table_cells

_REF = re.compile(rf"(?:\s*[{re.escape(leaders.GLYPHS)}])+(?=\s*(?:</[^>]+>\s*)*\Z)")


def _ref_run_gone(text: str) -> str:
    m = _REF.search(text)
    if m is None or m.start() == 0 and not text[m.end() :].strip():
        return text
    return text[: m.start()] + text[m.end() :]


def test_run_gone_matches_reference_exhaustively_and_randomly() -> None:
    alph = ("a", " ", ".", "…", "<", "/", ">")
    for length in range(6):
        for tup in itertools.product(alph, repeat=length):
            s = "".join(tup)
            assert table_cells._run_gone(s) == _ref_run_gone(s), s
    rng = random.Random(42)
    ralph = list("ab \t\n.,-—…·</>") + ["</b>", "</td>", "</span >", "… ", " . "]
    for _ in range(20_000):
        s = "".join(rng.choice(ralph) for _ in range(rng.randint(0, 12)))
        assert table_cells._run_gone(s) == _ref_run_gone(s), s


def test_run_gone_is_linear_on_long_non_trailing_leader_runs() -> None:
    for size in (5_000, 20_000):
        cell = "…" * size + " x"
        t0 = time.perf_counter()
        assert table_cells._run_gone(cell) == cell
        assert time.perf_counter() - t0 < 0.1
    tagged = "…" * 10_000 + "</b>" * 1_000 + " x"
    t0 = time.perf_counter()
    assert table_cells._run_gone(tagged) == tagged
    assert time.perf_counter() - t0 < 0.1
