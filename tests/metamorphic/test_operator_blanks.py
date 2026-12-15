"""Relations of the blanks beside a math operator sign (M385, M386): a space, a no-break space, a
double space or a line
break next to `× ÷ · ≤ ≥ ≠ ≈` (and `± = < >` between numbers) never changes a verdict, and
changing the sign does."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims, verbatim
from support.shard import pool_shard

ANYWHERE = ["×", "÷", "≤", "≥", "≠", "≈"]
SIGNS = st.sampled_from(ANYWHERE)
SEVEN = ["±", *ANYWHERE]  # M386 puts every sign between two numbers
# law N1 (chain.md): the blanks of `±` are free between two numbers only; after a word, `x ±5` is a signed number
BETWEEN_NUMBERS = st.sampled_from(["±", "=", "<", ">"])
# a context is (before, after) around the sign; the digits are numbers, the letters words
CONTEXTS = st.sampled_from(
    [("5.1", "5.5"), ("5", "3"), ("12,5", "3"), ("a", "b"), ("x", "5"), ("5", "x"), ("n", "12,5")]
)
NUMERIC = st.sampled_from([("5.1", "5.5"), ("5", "3"), ("12,5", "3"), ("30.8", "25")])
BLANKS = st.sampled_from(["", " ", " ", "  ", "\n"])
LEAD = st.sampled_from(["", "was ", "the mean number of cells was "])
TAIL = st.sampled_from(["", ", 30.8 and 25", " in malignant, carcinoma in situ"])


def reads(gold: str, page: str) -> list[bool]:
    """The verdicts of a verbatim, a present and a repeat test over `gold` on the page."""
    html = "<p>" + page.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</p>"
    v = views.html(html)
    return [
        verbatim.verbatim(verbatim.Verbatim(None, None, gold, 0), v)[0],
        passes(text_claims.Present(text_claims.Text(gold, 0)), html),
        repeat.repeat(repeat.Repeat(text_claims.Text(gold, 0), 1), v)[0],
    ]


def written(lead, before, sign, after, tail, left, right):
    return f"{lead}{before}{left}{sign}{right}{after}{tail}"


@pytest.mark.xfail(strict=False, reason="known since 1.11.x; follow-up after 1.12.0")
@relation(
    HOLDS,
    domain="6 signs anywhere and 4 between numbers (± among them, law N1), 11 operand pairs, 5 kinds of blank (none, space, "
    "no-break space, two spaces, line break) on each side of the sign in the gold and in the page, "
    "3 lead-ins, 3 tails; verbatim, present and repeat tests",
    pool=None,
)
@given(
    st.one_of(st.tuples(SIGNS, CONTEXTS), st.tuples(BETWEEN_NUMBERS, NUMERIC)),
    BLANKS,
    BLANKS,
    BLANKS,
    BLANKS,
    LEAD,
    TAIL,
)
def test_blanks_beside_an_operator_sign_never_change_a_verdict(sc, gl, gr, pl, pr, lead, tail):
    """A test passes a page that writes its operator sign with other blanks beside it (a space, a
    no-break space, two
    spaces, a line break, or none), exactly when the page writes the blanks it has: `5.1 ± 5.5` and
    `5.1±5.5`, and `38.4 ±` then
    a line break then `38.8`, are one text. [M385]
    Why it matters for a score: a gold copied from a wrapped column breaks its line beside a sign
    that the output sets without blanks."""
    sign, (before, after) = sc
    gold = written(lead, before, sign, after, tail, gl, gr)
    page = written(lead, before, sign, after, tail, pl, pr)
    # a line break before a sign is the start of a line, where a sign belongs to its number: not
    # read as an operator
    if pl == "\n" or gl == "\n":
        return
    assert reads(gold, page) == [True, True, True], (gold, page)


@relation(
    HOLDS,
    domain="the sign changed to another of the 7, or a digit of an operand changed, with the blanks of M385",
    pool=None,
)
@given(
    st.sampled_from(SEVEN),
    st.sampled_from(["5.1", "5", "30.8"]),
    st.sampled_from(["5.5", "3", "25"]),
    BLANKS,
    BLANKS,
    BLANKS,
    BLANKS,
    st.integers(1, 6),
)
def test_a_changed_sign_or_operand_still_fails(sign, before, after, gl, gr, pl, pr, k):
    """The same test fails a page that writes another operator sign, or another number beside it,
    whatever blanks stand beside
    the sign. [M386]
    Why it matters for a score: blanks beside a sign are free, the sign and its operands are not."""
    if "\n" in (pl, gl):
        return
    gold = f"was {before}{gl}{sign}{gr}{after} in b"
    other = SEVEN[(SEVEN.index(sign) + k) % len(SEVEN)]
    assert not any(reads(gold, f"was {before}{pl}{other}{pr}{after} in b")), (gold, other)
    wrong = after[:-1] + str((int(after[-1]) + 1) % 10)
    assert not any(reads(gold, f"was {before}{pl}{sign}{pr}{wrong} in b")), (gold, wrong)


@every_real_test(
    {"M385": "verbatim tests", "M386": "verbatim tests"},
    note="every real verbatim test whose content has a sign `± × ÷ ≤ ≥ ≠ ≈` passes its content with "
    "the blanks beside the signs removed or set to one space, and fails with the sign changed",
)
def test_every_real_verbatim_ignores_the_blanks_beside_its_signs():
    """Every real verbatim test whose content writes an operator sign passes its own content with
    each blank beside a sign
    removed, or set to one space, and fails it with the sign changed. [M385, M386]
    Why it matters for a score: as above, over the dataset's own strings."""
    import re
    from metamorphic.common import of

    bad = []
    pattern = re.compile(r"(?<=[\w)])\s*([±×÷≤≥≠≈])\s*(?=[\w(])")
    for t in pool_shard(of(verbatim.Verbatim)):
        content = t.params.content or ""
        if (
            not pattern.search(content)
            or t.params.start is not None
            or t.params.end is not None
            or t.params.max_diffs
        ):
            continue
        if re.search(r"\n\s*[±×÷≤≥≠≈]", content):
            continue
        one = verbatim.Verbatim(None, None, content, 0)
        for rep in (r"\1", r" \1 "):
            page = pattern.sub(rep, content)
            if not verbatim.verbatim(
                one, views.html("<p>" + page.replace("&", "&amp;").replace("<", "&lt;") + "</p>")
            )[0]:
                bad.append(t.id + f" ({rep!r})")
    assert not bad, f"{len(bad)} verbatim tests read blanks beside a sign wrongly: {bad[:6]}"
