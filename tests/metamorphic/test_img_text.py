"""Relations of the text a pipeline read out of a figure region, `<p class="img-text">` (M426 and M427; law
`figure_text_unread`, docs/scoring/no_excess_repeats.md, "What is not read"): `no_excess_repeats`
reads a figure's text
as it reads a `<figure>`'s, not at all, so a passage written again only there is no repeat, and one
written again in the
body still is."""

import math

import pytest

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import (
    HOLDS,
    TESTS,
    escaped,
    every_real_test,
    passes,
    pool_shard,
    relation,
    sharded,
    text_strings,
)
from omni_parse_bench.scorers.unit_tests import no_excess

RUN = 16  # the documented run (docs/scoring/no_excess_repeats.md), not read from the scorer
WORDS = [f"w{i}" for i in range(120)]
WHERE = st.sampled_from(["p.img-text", "figure", "div.img-text", "p.img-text caption", "both"])


def region(where: str, text: str) -> str:
    """`text` written where the test does not read it."""
    return {
        "p.img-text": f'<p class="img-text">{text}</p>',
        "figure": f"<figure><p>{text}</p></figure>",
        "div.img-text": f'<div class="img-text">{text}</div>',
        "p.img-text caption": f'<p class="figure img-text caption">{text}</p>',
        "both": f'<figure><p class="img-text">{text}</p></figure>',
    }[where]


@st.composite
def a_page(draw):
    n = draw(st.integers(RUN, 80))
    cuts = sorted(set(draw(st.lists(st.integers(1, n - 1), max_size=3))))
    edges = [0, *cuts, n]
    return WORDS[:n], [" ".join(WORDS[a:b]) for a, b in zip(edges, edges[1:], strict=False)]


@relation(
    HOLDS,
    domain="pages of 16 to 80 distinct words x 1 to 4 blocks x a run of 16 or more of its words, or the "
    'whole page, written again in 5 places a figure\'s text goes (`<p class="img-text">`, a figure, '
    "a div of that class, a paragraph with the class among others, both) x 1 to 3 copies",
    pool=None,
)
@given(a_page(), st.integers(RUN, 80), WHERE, st.integers(1, 3))
def test_a_passage_written_again_only_in_figure_text_is_no_repeat(page, k, where, copies):
    """An output that writes the page as printed passes `no_excess_repeats`, and still passes when a
    passage of 16 or
    more of its words, or all of them, is written once more, or several times, only inside `<p
    class="img-text">` (or
    another element of that class, or a `<figure>`). [M426]
    Why it matters for a score: a pipeline that reads a figure's text out as `img-text` and keeps it
    in the body does not loop;
    the test says a figure's text is not read, as for a `<figure>`."""
    words, bs = page
    out = "".join(f"<p>{b}</p>" for b in bs)
    assert passes(no_excess.NoExcessRepeats(" ".join(words)), out)
    extra = " ".join(words[: min(k, len(words))])
    assert passes(no_excess.NoExcessRepeats(" ".join(words)), out + region(where, extra) * copies), (
        where,
        copies,
    )


@relation(
    HOLDS,
    domain="pages of 16 to 80 distinct words x 1 to 4 blocks x a run of 16 or more of its words written "
    "again in the body (a paragraph, a list item, a table cell) beside a copy in the places of "
    "M426 x 1 to 3 copies",
    pool=None,
)
@given(a_page(), st.integers(RUN, 80), WHERE, st.sampled_from(["p", "li", "td"]), st.integers(1, 3))
def test_a_passage_written_again_in_the_body_still_fails_beside_figure_text(page, k, where, body, copies):
    """The same page with a passage of 16 or more of its words written once more in a body
    paragraph, list item or table
    cell fails, whether or not the passage is also written in `<p class="img-text">` or a figure. [M427]
    Why it matters for a score: only the figure text is unread; a repeat in the body is a repeat, and the same
    passage in a figure does not make it an excuse."""
    words, bs = page
    out = "".join(f"<p>{b}</p>" for b in bs)
    extra = " ".join(words[: min(k, len(words))])
    dup = {
        "p": f"<p>{extra}</p>",
        "li": f"<ul><li>{extra}</li></ul>",
        "td": f"<table><tr><td>{extra}</td></tr></table>",
    }[body]
    gold = no_excess.NoExcessRepeats(" ".join(words))
    assert not passes(gold, out + dup)
    assert not passes(gold, out + region(where, extra) * copies + dup), (where, body)


@every_real_test(
    {"M426": "text strings", "M427": "text strings"},
    note="each text string of the real text, order, repeat and table_cell tests, as a page's full text, "
    "passes written once in the body and m times in `img-text`, and fails written m times in the "
    "body",
)
def test_every_real_text_string_is_free_in_img_text_and_counted_in_the_body():
    """Each text string of the loaded text, order, repeat and table_cell tests, as a page's full
    text, passes when
    it is written once in the body and m times in `<p class="img-text">` paragraphs (m the fewest
    copies that hold a
    run of 16 of its words twice), and fails when it is written m times in the body. [M426, M427]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.test_page_repeats import BROKEN_END, MATH

    n, bad = 0, []
    for t in pool_shard(TESTS):
        for x in text_strings(t.params):
            w = no_excess.words(x)
            if not w or any(d in x for d in MATH) or BROKEN_END.search(x):
                continue
            n += 1
            m = math.ceil(RUN / len(w)) + 1
            gold = no_excess.NoExcessRepeats(x)
            body = f"<p>{escaped(x)}</p>"
            if (
                passes(gold, body + "".join(f'<p class="img-text">{escaped(x)}</p>' for _ in range(m)))
                is not True
            ):
                bad.append((t.id, x[:40], "img-text", x))
            if passes(gold, body * m) is not False:
                bad.append((t.id, x[:40], "body", x))
    assert n or sharded(), "no loaded text string"
    # 1.10.1 (ledger: no-excess-gold-footnote-bracket): the page's `[n]` brackets are dropped from
    # its words, the gold's
    # are not, so m (from the gold's words) is one copy short for a string with a bracket: a strict
    # xfail, as in
    # test_page_repeats (the 373 breaks of the dataset run are all of this kind, and all in the body half)
    from metamorphic.test_page_repeats import BRACKET

    known = [b for b in bad if BRACKET.search(b[3])]
    bad = [b[:3] for b in bad if not BRACKET.search(b[3])]
    assert not bad, f"{len(bad)} of {n * 2} cases break, e.g. {bad[:5]}"
    if known:
        pytest.xfail(
            f"1.10.1 ledger no-excess-gold-footnote-bracket: {len(known)} cases, strings whose "
            f"gold holds a `[n]`"
        )
    if not sharded() and any(
        len(no_excess.words(x)) != len(no_excess.words(BRACKET.sub("", x)))
        for t in TESTS
        for x in text_strings(t.params)
    ):
        pytest.fail(
            "the `[n]` asymmetry (ledger no-excess-gold-footnote-bracket) is fixed: remove this xfail"
        )
