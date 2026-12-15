"""Relations of a punctuation class in `args.equiv` (M376 to M379): a test that declares `[["·",
"."]]` reads a medieval
punctus and a full stop alike, in either direction; without the declaration the two stay apart; the
class never lets the mark
match a letter or a space; and a class that mixes letters with punctuation is a load error."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.chain import equiv
from omni_parse_bench.scorers.unit_tests import text_claims, tests as gold

CLASS = [["·", "."]]
WORDS = st.sampled_from(
    ["doit", "tenir", "pour", "temps", "perdu", "Et", "dit", "il", "mesmes", "Saint", "dce", "meffait"]
)
SENTENCES = st.lists(WORDS, min_size=3, max_size=6)
POSITIONS = st.lists(st.booleans(), min_size=6, max_size=6)


def text_of(words: list[str], marks: list[bool], mark: str, spaced: bool = True) -> str:
    """The words, with `mark` after each word where `marks` says (a blank before it when
    `spaced`), never at the end."""
    out = []
    for i, w in enumerate(words):
        glued = i < len(words) - 1 and marks[i]
        out.append(w + ("" if not glued else f" {mark}" if spaced else mark))
    return " ".join(out)


def run(gold_text: str, page_text: str, declared: bool) -> bool:
    test = text_claims.Present(text_claims.Text(gold_text, 0))
    with equiv.using(equiv.of(CLASS) if declared else None):
        return passes(test, f"<p>{page_text}</p>")


@relation(
    HOLDS,
    domain="12 words, 3-6 per text, a mark after any of them (spaced or glued), the gold and the page "
    "each with `·` or `.`",
    pool=None,
)
@given(SENTENCES, POSITIONS, st.booleans(), st.sampled_from(["·", "."]), st.sampled_from(["·", "."]))
def test_a_declared_punctuation_class_reads_the_marks_alike(words, marks, spaced, in_gold, in_page):
    """A text test that declares `equiv: [["·", "."]]` passes a page that writes `.` where its gold
    writes `·`, and the reverse,
    whenever it passes the page that writes the gold's own mark. [M376]
    Why it matters for a score: a medieval punctus and a full stop are one mark on a page whose
    transcription cannot tell them
    apart; swapping them must never change a verdict."""
    own = text_of(words, marks, in_gold, spaced)
    swapped = text_of(words, marks, in_page, spaced)
    assert run(own, own, True)
    assert run(own, swapped, True), (own, swapped)
    # a changed word beside the mark still fails, with either mark
    assert not run(own, swapped.replace(words[0], words[0] + "x", 1), True)


@relation(
    HOLDS, domain="12 words, 3-6 per text, at least one mark, the page writing the other mark", pool=None
)
@given(SENTENCES, POSITIONS, st.booleans(), st.sampled_from([("·", "."), (".", "·")]))
def test_without_the_declaration_the_two_marks_stay_apart(words, marks, spaced, pair):
    """The same test without the declaration passes a page that writes its own mark and fails a page
    that writes the
    other one wherever its gold writes a mark. [M377]
    Why it matters for a score: without a declaration `·` is its own symbol (the Catalan `l·l`, a
    product, a list dot)."""
    gold_mark, page_mark = pair
    marks = [True, *marks[1:]]
    g, p = text_of(words, marks, gold_mark, spaced), text_of(words, marks, page_mark, spaced)
    assert run(g, g, False)
    assert not run(g, p, False), (g, p)
    assert run(g, p, True)


@relation(
    HOLDS,
    domain="12 words, 3-6 per text, a spaced mark after one word, the page writing a letter, a space, "
    "another mark, or nothing instead of the mark",
    pool=None,
)
@given(SENTENCES, st.integers(0, 4), st.sampled_from(["o", "x", "", " ", ",", ":", ";", "-", "'"]))
def test_the_class_never_lets_the_mark_match_a_letter_or_a_space(words, at, other):
    """The same test, declared, fails a page that writes a letter, a space, nothing or a punctuation
    mark outside the class where
    its gold writes `·`. [M378]
    Why it matters for a score: the class says two marks are one, not that a mark is optional or a letter."""
    at %= len(words) - 1
    head, tail = " ".join(words[: at + 1]), " ".join(words[at + 1 :])
    g = f"{head} · {tail}"
    p = f"{head} {other} {tail}" if other else f"{head} {tail}"
    assert run(g, f"{head} . {tail}", True)
    assert not run(g, p, True), (g, p)


@relation(
    HOLDS,
    domain="3 letter-and-punctuation mixes, 2 protected marks (a dash, a percent sign), a bracket, a "
    "space, a non-symbol, each loaded in a test",
    pool=None,
)
@given(st.sampled_from([["·", "a"], ["a", "·"], ["I", "."], [".", "J", "·"]]))
def test_a_class_that_mixes_letters_and_punctuation_is_a_load_error(decl):
    """A test whose `equiv` holds a class of both letters and punctuation marks is refused at load,
    with an error that names
    the test and the class; so is a class of a protected mark (a dash, a percent sign, a bracket, a
    space). [M379]
    Why it matters for a score: a class must be one kind of atom, or a letter could be read as a mark."""

    def load(d):
        return gold.test(
            "page",
            {
                "id": "t-mix",
                "test_type": "present",
                "output_type": "html",
                "derivation": "authored",
                "tags": [],
                "args": {"content": {"text": "I a · . J b", "max_diffs": 0}, "equiv": [d]},
                "settings": {},
            },
        )

    with pytest.raises(ValueError, match=r"t-mix.*equiv class"):
        load(decl)
    for bad in (["·", "-"], ["·", "%"], ["·", "("], ["·", " "], ["·", "ab"]):
        with pytest.raises(ValueError, match="t-mix"):
            load(bad)
    assert load(["·", "."]).equiv is not None
