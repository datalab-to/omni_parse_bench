"""Relations for the three rules the release scorer settled last (M237 to M239): a line-end hyphen
kept, the last
character of a leader run, a footnote mark in a verbatim region. Each holds in both directions, on
fixed strings and
on the loaded text strings (the fixture's, or the dataset's when OPB_DATASET is set)."""

import re

from metamorphic.common import HOLDS, relation
from metamorphic.test_chain import STRINGS, page
from omni_parse_bench import chain, score
from omni_parse_bench.scorers.unit_tests import tests as gold_tests

CLOSED = {"and", "or", "to", "of", "the", "a", "an", "in", "on", "at", "by", "for", "with"}
COMPOUNDS = [
    x for x in STRINGS if re.search(r"(?<![\w-])[A-Za-z]{3,}-[A-Za-z]{3,}(?![\w-])", x) and len(x) < 100
]
Labeled = [x for x in STRINGS if re.fullmatch(r"[A-Za-z][A-Za-z ]{2,30} [1-9]\d{0,5}", x)]
# (not a string holding the anchors the verbatim region is built on: such a test is refused by its builder)
SENTENCES = [
    x
    for x in STRINGS
    if re.fullmatch(r"[A-Za-z][A-Za-z ]{8,60}[a-z]", x) and not re.search(r"abstract|introduction", x, re.I)
]


def found(gold: str, html: str, point: str, k: int = 0) -> bool:
    return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, k)


def split_compound(x: str, gap: str) -> str | None:
    m = re.search(r"(?<![\w-])([A-Za-z]{3,})-([A-Za-z]{3,})(?![\w-])", x)
    if not m or m[1].lower() in CLOSED or m[2].lower() in CLOSED:
        return None
    return x[: m.end(1) + 1] + gap + x[m.start(2) :]


@relation(
    HOLDS,
    domain="`Anglo-Saxon`, `Self-Aware`, `well-known` and the loaded strings with a hyphen between two "
    "words, "
    "written inline or with a line-end hyphen and a space or a line break, in either direction, "
    "at Cased and Words",
    pool="text, order, table_cell",
)
def test_a_line_end_hyphen_before_white_space_may_be_kept_in_either_direction():
    """A claim with a hyphen between two words is found in the page that breaks the line after the
    hyphen (a space or a line
    break after it), and the claim that breaks there is found in the page that writes the word
    whole, at Cased and at Words,
    whatever the case of the two halves; a different second word is not found. [M237]
    Why it matters for a score: a page's line wrap must not decide whether `Anglo-Saxon` or
    `Self-Aware` is found."""
    for gold, html in [
        ("Anglo-Saxon law", "Anglo- Saxon law"),
        ("Self-Aware", "Self- Aware"),
        ("the well-known law", "the well- known law"),
        ("Anglo-Saxon law", "Anglo-\nSaxon law"),
        ("Anglo- Saxon law", "Anglo-Saxon law"),
        ("Self- Aware", "Self-Aware"),
    ]:
        for point in (chain.CASED, chain.WORDS):
            assert found(gold, f"<p>{html}</p>", point), (gold, html, point)
    assert not found("Anglo-Saxon law", "<p>Anglo- Norman law</p>", chain.WORDS)
    assert not found("Anglo-Saxon law", "<p>Anglo- Saxons law</p>", chain.WORDS)
    for x in COMPOUNDS[:150]:
        for gap in (" ", "\n"):
            broken = split_compound(x, gap)
            if broken is None:
                continue
            for point in (chain.CASED, chain.WORDS):
                assert found(x, page(broken), point), (x, broken, point)
                assert found(broken, page(x), point), (broken, x, point)


@relation(
    HOLDS,
    domain="`Revenue 5`, `Revenue -5`, `Revenue .5` with a leader run of dashes or dots glued before "
    "the number, and the loaded "
    "strings that end in a number, with a run of five dashes or five dots before it; at Text and Words",
    pool="text, order, table_cell",
)
def test_the_last_character_of_a_leader_run_is_no_sign_or_point():
    """A number after a leader run (`Revenue -----5`, `Revenue .....5`) is the number written
    (`Revenue 5`), never the signed or
    fractional one (`Revenue -5`, `Revenue .5`); a short run keeps its sign or point (`Revenue -5`
    is `-5`). [M238]
    Why it matters for a score: the dots or dashes that lead to a figure in a table of contents or a
    price list are layout; one of
    them must not turn 5 into -5 or .5."""
    for point in (chain.TEXT, chain.WORDS):
        assert found("Revenue 5", "<p>Revenue -----5</p>", point) and found(
            "Revenue 5", "<p>Revenue .....5</p>", point
        )
        assert not found("Revenue -5", "<p>Revenue -----5</p>", point) and not found(
            "Revenue .5", "<p>Revenue .....5</p>", point
        )
        assert found("Revenue -5", "<p>Revenue -5</p>", point) and not found(
            "Revenue 5", "<p>Revenue -5</p>", point
        )
        assert not found("Revenue 5", "<p>Revenue ...5</p>", point)
    for x in Labeled[:150]:
        label, number = x.rsplit(" ", 1)
        for run, sign in (("-----", "-"), (".....", ".")):
            for point in (chain.TEXT, chain.WORDS):
                assert found(x, f"<p>{label} {run}{number}</p>", point), (x, run, point)
                assert not found(f"{label} {sign}{number}", f"<p>{label} {run}{number}</p>", point), (
                    x,
                    run,
                    point,
                )


def verdict(html: str, content: str) -> bool:
    args = {
        "start": {"text": "Abstract", "max_diffs": 0},
        "end": {"text": "Introduction", "max_diffs": 0},
        "content": {"text": content, "max_diffs": 0},
    }
    tests = gold_tests.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "verbatim",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    [v] = score({"html": html}, tests)
    return v.result == "pass"


def region(body: str) -> str:
    return f"<p>Abstract</p><p>{body}</p><p>Introduction</p>"


@relation(
    HOLDS,
    domain="`We study parsing.` and the loaded sentences, with a `<sup>` digit after the text or inside "
    "it, in the content "
    "or not",
    pool="text, order, table_cell",
)
def test_a_footnote_mark_in_a_verbatim_region_is_content_and_reads_as_the_text_view_writes_it():
    """A verbatim region whose page carries a `<sup>` digit the content does not write fails; the
    content that writes it as the text
    view does (a blank and the digit) passes, as does the digit glued (`parsing.1`, as `present`
    reads it), and the region without the mark passes. [M239]
    Why it matters for a score: the content of a verbatim test is what the page holds between its
    anchors; a mark a system adds
    or drops there changes what it wrote."""
    assert verdict(region("We study parsing."), "We study parsing.")
    assert not verdict(region("We study parsing.<sup>1</sup>"), "We study parsing.")
    assert verdict(region("We study parsing.<sup>1</sup>"), "We study parsing. 1")
    assert verdict(region("We study parsing.<sup>1</sup>"), "We study parsing.1")  # as `present` reads it
    for x in SENTENCES[:120]:
        assert verdict(region(x), x), x
        assert not verdict(region(f"{x}<sup>1</sup>"), x), x
        assert verdict(region(f"{x}<sup>1</sup>"), f"{x} 1"), x
        assert verdict(region(f"{x}<sup>1</sup>"), f"{x}1"), x
