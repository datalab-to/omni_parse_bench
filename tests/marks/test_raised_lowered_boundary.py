"""A form boundary is a token boundary; raised to lowered is a form change.
`z<sup>n</sup><sub>m</sub>` stays two tokens (n raised, m lowered), as `z<sub>n</sub><sup>m</sup>` does; two
adjacent runs of ONE form still read as one word (`z<sub>a</sub><sub>b</sub>` is `zab`). Verdicts frozen
(minimal k at Text/Words; k=3 of a gold with
no blank is a DegenerateBudget, so only rows whose minimum is at most 2 or that fail at all four k are
frozen). space_charged."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import reader


def stream(html):
    return [
        (t.text, tuple(sorted(t.markup))) for t in reader.read(html, output=True).tokens if t.text.strip()
    ]


def test_sup_then_sub_is_two_tokens():
    assert stream("<p>z<sup>n</sup><sub>m</sub> k</p>") == [
        ("z", ()),
        ("n", ("sup",)),
        ("m", ("sub",)),
        ("k", ()),
    ]


def test_sub_then_sup_is_two_tokens():
    assert stream("<p>z<sub>n</sub><sup>m</sup> k</p>") == [
        ("z", ()),
        ("n", ("sub",)),
        ("m", ("sup",)),
        ("k", ()),
    ]


def test_idx_23_like_line():
    got = stream("<p>x<sup>2</sup> y<sub>1</sub> z<sup>n</sup><sub>m</sub> 10<sup>-3</sup> m<sup>2</sup></p>")
    # Option A2: `m` after `10<sup>-3</sup>` is a separate Word token (`('m', ())`), not absorbed into Qty
    assert [("n", ("sup",)), ("m", ("sub",)), ("m", ())] == [t for t in got if t[0] in ("n", "m")]
    assert "nm" not in [t[0] for t in got]


@pytest.mark.parametrize(
    "html, want",
    [
        ("<p>z<sub>a</sub><sub>b</sub> k</p>", [("z", ()), ("ab", ("sub",)), ("k", ())]),
        ("<p>z<sup>a</sup><sup>b</sup> k</p>", [("z", ()), ("ab", ("sup",)), ("k", ())]),
    ],
)
def test_same_form_runs_stay_one_word(html, want):
    assert stream(html) == want


def verdicts(gold, out):
    """The minimal k (None: none of 0-3) at Text and at Words of the chain, the page being `<p>out</p>`."""
    page = f"<p>{out}</p>"

    def first(point):
        p = {"Text": chain.TEXT, "Words": chain.WORDS}[point]
        return next(
            (
                k
                for k in range(4)
                if chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(page), p, k)
            ),
            None,
        )

    return first("Text"), first("Words")


SUP_SUB, SUB_SUP = "z<sup>n</sup><sub>m</sub>", "z<sub>n</sub><sup>m</sup>"


@pytest.mark.parametrize("out", [SUP_SUB, SUB_SUP])
@pytest.mark.parametrize("gold, text", [("z n m", 2), ("znm", 0), ("zn m", 1), ("z nm", 1)])
def test_a_form_boundary_blank_is_free_both_ways_at_words(gold, text, out):
    # Consistent with the form-boundary rule: every form boundary (plain|raised, raised|lowered,
    # lowered|raised) is a token boundary whose blank is free both ways at Cased and Words; at Text it costs
    got = verdicts(gold, out)
    assert got == (text, 0)


@pytest.mark.parametrize("out", ["z<sub>a</sub><sub>b</sub>", "z<sup>a</sup><sup>b</sup>"])
@pytest.mark.parametrize("gold, want", [("z a b", (2, 1)), ("zab", (0, 0)), ("z ab", (1, 0))])
def test_chain_verdicts_same_form_reads_as_one_word(gold, out, want):
    assert verdicts(gold, out) == want
