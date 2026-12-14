"""The alignment of two readings of a page (`chain.readings._twins`) is bounded (law `bounded_pages`): below
`TWIN_CELLS` pairs of tokens it is difflib's; above it the stretch is cut at the tokens both readings hold
once, and only a stretch no such token cuts goes unpaired."""

from omni_parse_bench import chain
from omni_parse_bench.reading.reader import SYM, WORD, Token


def _tokens(texts: list[str]) -> list[Token]:
    kind = lambda t: WORD if t.isalnum() else SYM
    return [Token(kind(t), t, t, 0, 0, i * 2, i * 2 + 1, frozenset()) for i, t in enumerate(texts)]


def test_a_stretch_under_the_bound_is_aligned_by_difflib():
    a = ["x"] + [f"a{i}" for i in range(50)] + ["y"]
    b = ["x"] + [f"b{i}" for i in range(50)] + ["y"]
    twin = chain.readings._twins(_tokens(a), _tokens(b))
    assert twin[0] == 0 and twin[-1] == len(a) - 1


def test_a_long_stretch_is_cut_at_the_tokens_held_once_and_each_part_is_paired():
    n = int(chain.readings.TWIN_CELLS**0.5) + 50
    a = ["x"] + [f"a{i % 7}" for i in range(n)] + ["u1", "u2"] + [f"a{i % 7}" for i in range(n)] + ["y"]
    b = ["x"] + [f"b{i % 5}" for i in range(n)] + ["u1", "u2"] + [f"b{i % 5}" for i in range(n)] + ["y"]
    twin = chain.readings._twins(_tokens(a), _tokens(b))
    assert twin[0] == 0 and twin[-1] == len(a) - 1
    assert twin[n + 1] == n + 1 and twin[n + 2] == n + 2  # the tokens both hold once, side by side
    assert set(twin[1 : n + 1]) == {-1}  # a part no token cuts, over the bound, has no twin


def test_a_token_held_once_with_nothing_equal_beside_it_is_no_cut():
    n = int(chain.readings.TWIN_CELLS**0.5) + 50
    a = ["x"] + [f"a{i % 7}" for i in range(n)] + ["u1"] + [f"a{i % 7}" for i in range(n)] + ["y"]
    b = ["x"] + [f"b{i % 5}" for i in range(n)] + ["u1"] + [f"b{i % 5}" for i in range(n)] + ["y"]
    twin = chain.readings._twins(_tokens(a), _tokens(b))
    assert twin[n + 1] == -1  # a chance twin: no item beside it is the same in both


def test_a_long_stretch_that_differs_in_one_place_is_paired_everywhere_else():
    n = int(chain.readings.TWIN_CELLS**0.5) + 50
    a = [f"w{i}" for i in range(n)]
    b = a[:100] + ["new", "tokens"] + a[100:]
    twin = chain.readings._twins(_tokens(a), _tokens(b))
    assert [t for t in twin if t < 0] == [-1, -1]
