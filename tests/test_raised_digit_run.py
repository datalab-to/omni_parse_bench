"""1117 17:35 (spec_decisions_v15; v1.5 line 448, 09:30): the form change of a plain digit run glued after
letters against the output's raised run costs ONE edit at Text for the run (free at Cased/Words); a blank
before a raised digit run is ordinary (one edit at Words); a spaced plain digit against a spaced raised digit
never matches. space_charged.
Tags: H = ruled rows, K = kept rows."""


import pytest

from omni_parse_bench import chain


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


def min_k(gold, out, point):
    return next((k for k in range(4) if at(gold, out, point, k)), None)


ROWS = [  # (tag, gold, output, min k at Text, min k at Words)
    ("H", "p12", "p<sup>12</sup>", 1, 0),
    ("H", "p 12", "p<sup>12</sup>", 2, 1),
    ("H", "Name 1", "Name <sup>1</sup>", None, None),
    ("H", "p 12", "p <sup>12</sup>", None, None),
    ("K", "p 1", "p$^{1}$", 2, 1),
    ("K", "p 1", "p$_{1}$", 2, 1),
    ("K", "a x b", "a<sub>x</sub>b", 2, 0),
    ("K", "Name 1", "Name<sup>1</sup>", 2, 1),
    ("K", "p1", "p<sup>1</sup>", 1, 0),
    ("K", "p 1", "p<sup>1</sup>", 2, 1),
# SD = ~/git/.hv/1117-opus-opb-overseer/rewrite/spec_decisions_v15.md (line numbers of the 1.10.0 rulings)
    ("H", "a ‡ b", "a<sup>‡</sup>b", 0, 0),  # SP-W (SD:658-662): the blanks beside a dagger are free
    ("H", "axb", "a <sub>x</sub> b", 2, 0),
    ("H", "a x b", "a<sub>x</sub>b", 2, 0),
]


def test_h_a_blank_beside_a_lowered_digit_run_stays_ordinary():
    assert not at("a 2 b", "a<sub>2</sub>b", "Words", 0)


@pytest.mark.parametrize(
    "tag, gold, out, text_k, words_k", ROWS, ids=[f"{t}-{g}~{o}" for t, g, o, _, _ in ROWS],
)
def test_rows(tag, gold, out, text_k, words_k):
    assert min_k(gold, out, "Text") == text_k
    assert min_k(gold, out, "Words") == words_k
