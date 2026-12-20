"""Soundness of zero-budget whole-cell matching against the full chain across all Unicode scripts."""

import html as html_lib

from hypothesis import example, given
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import ops

ZERO_BUDGET = 0
MIN_TOKEN_LEN = 1
MAX_TOKEN_LEN = 12

UNICODE_LETTERS = st.text(
    alphabet=st.characters(categories=("L",)),
    min_size=MIN_TOKEN_LEN,
    max_size=MAX_TOKEN_LEN,
)
UNICODE_ALNUM = st.text(
    alphabet=st.characters(categories=("L", "Nd")),
    min_size=MIN_TOKEN_LEN,
    max_size=MAX_TOKEN_LEN,
)


def _distinct_plain_alnum(want: str, got: str) -> bool:
    return (
        want.isascii() and want.isalpha() and got.isascii() and got.isalnum() and got.lower() != want.lower()
    )


def _spans_cell_public(gold: list, out: list) -> bool:
    if not any(t.cls in chain.CONTENT for t in gold):
        if chain.equal(gold, out, chain.WORDS, ZERO_BUDGET):
            return True
        if not gold or any(t.cls != chain.MARK for t in gold):
            return False
    with chain.spanning():
        return bool(chain.match(gold, out, chain.WORDS, ZERO_BUDGET))


def _full_chain_k0(want: str, got: str) -> bool:
    gold = chain.tokens_of_gold(want, in_cell=True)
    page = f"<p>{html_lib.escape(got, quote=False)}</p>"
    out = chain.tokens_of_output(page, in_cell=True)
    return _spans_cell_public(gold, out)


@given(want=UNICODE_ALNUM, got=UNICODE_ALNUM)
@example(want="Smith", got="SMITH")
@example(want="IV", got="IX")
@example(want="MCM", got="XL")
@example(want="kg", got="mg")
@example(want="a1", got="a2")
@example(want="m2", got="m10")
@example(want="Total", got="Totally")
@example(want="1,240", got="124")
@example(want="1 2", got="12")
@example(want="....", got=".....")
@example(want="___", got="____")
@example(want="+5", got="-12")
@example(want="a-b", got="a-\nb")
@example(want="Smith[1]", got="Smith1")
@example(want="αβ", got="αβ")
@example(want="Москва", got="москва")
@example(want="合計", got="合計1")
@example(want="العربية", got="العربية")
@example(want="नमस्ते", got="नमस्ते")
def test_cell_matches_agrees_with_full_chain_at_zero_budget(want: str, got: str) -> None:
    with witness_check(locals()):
        assert ops.cell_matches(want, got, ZERO_BUDGET, lines=False) == _full_chain_k0(want, got)


@given(want=UNICODE_LETTERS, got=UNICODE_ALNUM)
@example(want="Smith", got="Smith1")
@example(want="IV", got="iv")
@example(want="I", got="1")
@example(want="O", got="0")
@example(want="US", got="USA")
@example(want="kg", got="5kg")
@example(want="Total", got="TotalDue")
@example(want="FY", got="FY2023")
@example(want="Ω", got="ω")
@example(want="Ж", got="ж1")
def test_distinct_plain_word_and_alnum_never_match_at_zero_budget(want: str, got: str) -> None:
    if _distinct_plain_alnum(want, got):
        with witness_check(locals()):
            assert not _full_chain_k0(want, got)
            assert not ops.cell_matches(want, got, ZERO_BUDGET, lines=False)
    with witness_check(locals()):
        assert ops.cell_matches(want, got, ZERO_BUDGET, lines=False) == _full_chain_k0(want, got)
