"""1117 17:55 (Q4): inside one plain form the word+Code merge (`p H₂` against the page's `pH₂`) is a role
change, not a free blank: Text 3 and Words 3. The blank before a lowered run is free only when the page really
has a lowered run (`p<sub>H₂</sub>`, nested, math). The page's own blank costs as before (gold `pH₂` against
`p H₂`: 1). space_charged. Oracle (~/git/.hv/1128-sonnet-spec-ref/reference): T3/W3 for the ruled rows and 1/1
for the reverse; its Cased k0 fails."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def verdicts(gold, out):
    return tuple(
        next(
            (
                k for k in (range(1) if p == "Cased" else range(5))
                if chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), p, k)
            ),
            None,
        )
        for p in ("Text", "Cased", "Words")
    )


@pytest.mark.parametrize("gold, out, want", [
    ("steady p H₂ values", "steady pH₂ values", (3, None, 3)),
    ("steady p H2 values", "steady pH2 values", (3, None, 3)),
    ("steady pH₂ values", "steady p H₂ values", (1, None, 1)),
    ("steady pH2 values", "steady p H2 values", (1, None, 1)),
    ("steady p Hx values", "steady pHx values", (1, None, 1)),
    ("steady p H₂ values", "steady p<sub>H₂</sub> values", (1, 0, 0)),
    ("steady p H₂ values", "steady p<sub>H<sub>2</sub></sub> values", (1, 0, 0)),
    ("steady p H₂ values", "steady $p_{H_2}$ values", (1, 0, 0)),
    ("steady pH₂ values", "steady p<sub>H₂</sub> values", (0, 0, 0)),
    ("steady pH₂ values", "steady p<sub>H<sub>2</sub></sub> values", (0, 0, 0)),
    ("steady pH₂ values", "steady $p_{H_2}$ values", (0, 0, 0)),
])
def test_h_rows(gold, out, want):
    assert verdicts(gold, out) == want


@pytest.mark.parametrize("gold", ["$x + y$ H₂O ok", "мир H₂O ok", "$x + y$ H2O ok"])
def test_h_a_blank_after_a_math_span_or_another_script_is_no_word_code_merge(gold):
    """Q4's role change is a Latin word and a Code in plain text: the blank after the end of a math span, or
    after a Cyrillic word, stays an ordinary blank (test_d17_fz1064k1p...)."""
    page = gold.replace("$x + y$ ", "$x + y$").replace("мир ", "мир")
    assert any(
        chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{page}</p>"), "Words", k)
        for k in (1,)
    )
