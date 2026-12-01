"""C9 (math close), real row num_tables_derived_768745cf_p5_6: `($ R^{2}=0,237 $),` against the gold
`0,237),`. A math span whose only markup is a script (`R_{1}=237`) is still math once the script is read as
its glyph: the span's delimiters never stay in the reading (`237 $` is not the number 237's token). The oracle
passes every row here at k0. space_charged."""

import pytest

from omni_parse_bench import chain, switches


@pytest.fixture(autouse=True)
def rules_on():
    with switches.set_all(True):
        yield


def at(gold, out, point, k=0):
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), point, k)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("0,237),", "weak ($ R^{2}=0,237 $), but"),
        ("237 x", "a $ R_{1}=237 $ x"),
        ("237) x", "weak ($ R^{2}=237 $) x"),
        ("237 x", "a $ R_{1}= 237 $ x"),
        ("0.237)", "weak ($ R^{2}=0.237 $) but"),
    ],
)
def test_script_only_math_close_is_no_part_of_the_number(gold, out, point):
    assert at(gold, out, point)


def test_a_command_span_is_unchanged():
    assert at("237 x", "a $ \\beta_{1}=237 $ x", "Words")
