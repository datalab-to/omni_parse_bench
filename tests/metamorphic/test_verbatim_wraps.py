"""Relations of the hyphens a line broke after in a verbatim content (M370, M371): each is read kept
or joined on its own,
and a hyphen that is no line-end hyphen, or a wrap read as a space, is still text."""

import itertools
import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, of, passes, relation
from omni_parse_bench.scorers.unit_tests.verbatim import Verbatim
from support.shard import pool_shard

HALVES = [
    ("mod", "ule"),
    ("hypo", "reactivity"),
    ("self", "aware"),
    ("devel", "oper"),
    ("neuro", "plastic"),
    ("photo", "synthesis"),
]
WRAPPED = st.lists(st.sampled_from(HALVES), min_size=1, max_size=3, unique=True)
LINE_END = re.compile(r"([^\W\d_])-\n")


def content_of(parts: list[tuple[str, str]]) -> str:
    """A content of the words `parts`, each broken after a hyphen at a line end, between plain words."""
    return " ".join(f"a {a}-\n{b}" for a, b in parts) + " end of it"


def forms(parts: list[tuple[str, str]]) -> list[str]:
    """The page texts of the content, one per way of keeping or joining each of its wrapped hyphens."""
    return [
        " ".join(f"a {a}{'' if j else '-'}{b}" for (a, b), j in zip(parts, joined, strict=True))
        + " end of it"
        for joined in itertools.product((False, True), repeat=len(parts))
    ]


def page(text: str) -> str:
    return f"<p>Begin {text} Finish</p>"


@relation(
    HOLDS,
    domain="1-3 distinct words broken at a line end out of 6, every one of the 2^n ways to keep or join "
    "each hyphen in the page",
    pool=None,
)
@given(WRAPPED)
def test_each_line_end_hyphen_is_kept_or_joined_on_its_own(parts):
    """A verbatim test whose content breaks words after hyphens at line ends passes a page that
    writes each of those
    words with its hyphen kept or joined, in any combination, whenever it passes the page that keeps
    all of them. [M370]
    Why it matters for a score: one wrap is free either way; two wraps in one region must be too,
    each on its own."""
    test = Verbatim("Begin", "Finish", content_of(parts), 0)
    assert passes(test, page(forms(parts)[0]))
    for text in forms(parts):
        assert passes(test, page(text)), text


@relation(
    HOLDS,
    domain="1-3 distinct words broken at a line end out of 6, every one of them read as a space, or with "
    "a plain hyphen dropped",
    pool=None,
)
@given(WRAPPED, st.integers(0, 3))
def test_a_wrap_read_as_a_space_or_another_hyphen_still_fails(parts, which):
    """The same test fails when the page writes one of the broken words as two (a space at the
    wrap), or changes a letter
    beside the wrap, or drops the hyphen of a compound the content writes mid-line, in any
    combination of the other wraps. [M371]
    Why it matters for a score: a wrap is free to be kept or joined; it is not free to be a space."""
    which %= len(parts)
    test = Verbatim("Begin", "Finish", content_of(parts) + " re-sign it", 0)
    for text in forms(parts):
        a, b = parts[which]
        spaced = (
            text.replace(f"{a}-{b}", f"{a} {b}")
            if f"{a}-{b}" in text
            else text.replace(f"{a}{b}", f"{a} {b}")
        )
        assert spaced != text
        assert not passes(test, page(spaced + " re-sign it")), spaced
        assert not passes(test, page(text + " resign it")), text
        assert passes(test, page(text + " re-sign it")), text


@every_real_test(
    {"M370": "verbatim tests", "M371": "verbatim tests"},
    note="every real verbatim test whose content breaks words after a hyphen at line ends passes its "
    "content written with each combination of kept and joined hyphens (up to 4 at once)",
)
def test_every_real_verbatim_reads_each_line_end_hyphen_on_its_own():
    """Every real verbatim test with line-end hyphens in its content passes a page that writes its
    region with every
    combination of kept and joined hyphens, whenever it passes the page that keeps them. [M370, M371]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(of(Verbatim)):
        p = t.params
        found = list(LINE_END.finditer(p.content or ""))
        if not found or len(found) > 4 or p.max_diffs or p.start is None or p.end is None:
            continue
        base = f"<p>{p.start} {(p.content or '').replace('-' + chr(10), '-')} {p.end}</p>"
        if not passes(p, base):
            continue
        for joined in itertools.product((False, True), repeat=len(found)):
            text, at = [], 0
            for m, j in zip(found, joined, strict=True):
                text += [p.content[at : m.start()], m[1] + ("" if j else "-")]
                at = m.end()
            text = "".join(text) + p.content[at:]
            if not passes(p, f"<p>{p.start} {text} {p.end}</p>"):
                bad.append(t.id)
                break
    assert not bad, f"{len(bad)} verbatim tests read line-end hyphens wrongly: {bad[:6]}"
