"""Relations of a bracketed list of numbers in a code block (M366, M367): in a `<pre>` or `<code>`
it is a value of the
code and holds its numbers for a repeat test; in prose it is a citation and holds none."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, REPEAT_NUMBER, every_real_test, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims
from support.shard import pool_shard


def copies(number: str, page: str) -> int:
    """How many copies of `number` the page holds: the count a repeat test over it passes at."""
    v = views.html(page)
    found = [k for k in range(40) if repeat.repeat(repeat.Repeat(text_claims.Number(number), k), v)[0]]
    assert len(found) == 1, (page, found)
    return found[0]


TARGET = "832"
OTHERS = st.sampled_from(["1", "3", "7", "12", "45", "90"])
LISTS = st.tuples(OTHERS, OTHERS).map(lambda p: f"[{p[0]}, {TARGET}, {p[1]}]")
WRAPS = st.sampled_from(["pre", "code"])
LEAD = st.sampled_from(["Shape", "The tensor shape", "Output"])


def count(page: str) -> int:
    """How many copies of the number the page holds, as a repeat test counts them."""
    return copies(TARGET, page)


@relation(
    HOLDS,
    domain="36 bracketed lists of three numbers holding 832, `pre` or `code`, 3 lead words, 0-3 copies "
    "of 832 in prose",
    pool=None,
)
@given(LISTS, WRAPS, LEAD, st.integers(0, 3))
def test_a_bracketed_list_in_code_is_counted_and_in_prose_is_not(items, wrap, lead, extra):
    """A bracketed list of numbers written in a `<pre>` or `<code>` holds one copy of 832 more than
    the same list in a
    paragraph, which holds none: moving it from code to prose drops it, and wrapping it in code
    never lowers a count. [M366]
    Why it matters for a score: `torch.Size([1, 832, 3, 3])` is a tensor shape; a citation list
    `[1, 3, 5]` is not a number."""
    prose = " and ".join([TARGET] * extra)
    in_prose = count(f"<p>{lead} {items} {prose}</p>")
    in_code = count(f"<p>{lead} <{wrap}>{items}</{wrap}> {prose}</p>")
    as_block = count(f"<{wrap}>{items}</{wrap}><p>{prose}</p>")
    assert in_prose == extra
    assert in_code == extra + 1
    assert as_block == extra + 1
    assert in_code >= in_prose


@relation(
    HOLDS,
    domain="36 bracketed lists, `pre` or `code`; the code holds a list of other numbers, or the prose "
    "a single bracketed number",
    pool=None,
)
@given(LISTS, WRAPS)
def test_code_brackets_change_only_the_code_they_stand_in(items, wrap):
    """A paragraph's citation after a code block is still dropped, and the code's own brackets are
    not read as a citation
    for its neighbours: the copies of 832 of `<code>[1, 832]</code> [2, 832]` are one, not two. [M367]
    Why it matters for a score: the rule is about the text inside the code block, not the page."""
    assert count(f"<p><{wrap}>{items}</{wrap}> and a citation {items}</p>") == 1
    assert count(f"<p>a citation {items}<{wrap}>x = 832</{wrap}></p>") == 1


@every_real_test(
    {"M366": "repeat number", "M367": "repeat number"},
    note="every real number repeat test passes its answer page, and moving a bracketed list of its "
    "number from prose to code adds one copy",
)
def test_every_real_number_repeat_counts_code_brackets_and_not_prose_brackets():
    """For every real repeat test over a number, a bracketed list holding the number counts one copy
    in `<code>` and none in
    prose, added to the copies the answer page holds. [M366, M367]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(REPEAT_NUMBER):
        num = t.params.content.number
        # the scorer's footnote-list rule drops only entries of 1-3 digits, so a zero-padded 4-char
        # code (`0112`) in prose is a count
        if not num.isdigit() or int(num) > 999 or len(num) > 3:
            continue
        base = f"<p>pad {' and '.join([num] * t.params.expected_count)}</p>"
        spare = [x for x in "0123456789" if x not in num][:2]
        if len(spare) < 2:
            continue
        a, b = spare
        listed = f"[{a}, {num}, {b}]"
        before = copies(num, base)
        if copies(num, base + f"<p>{listed}</p>") != before:
            bad.append(t.id + " (prose)")
        if copies(num, base + f"<p><code>{listed}</code></p>") != before + 1:
            bad.append(t.id + " (code)")
    assert not bad, f"{len(bad)} number repeat tests read code brackets wrongly: {bad[:6]}"
