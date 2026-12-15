"""Relation of the one fold (M823; C-G2): what the docs decide about a text's folded form holds in
every container.
The chain is the oracle (reader.md, chain.md); the string folds that disagree with it
(`normalize.fold`: a `[1]` read as ` 1`,
a trailing `...` deleted, an in-word `___` as a blank) are what C-G2 removes."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import text_claims

CONTAINERS = [
    "<p>{}</p>",
    "<table><tr><td>{}</td></tr></table>",
    "<ul><li>{}</li></ul>",
    "<div>{}</div>",
    "<figure><figcaption>{}</figcaption></figure>",
]
# (gold, page text, passes) each decided by a doc line: marks are free (chain.md `marks_free`,
# reader.md `Mark`), a wrapped
# hyphen is free (reader.md `wrap_flat`), a raised digit after a number is its exponent (reader.md
# `sup_exponent`), a leader
# between words is a blank (chain.md "Underscores and leaders"), a run of three dots is text (the
# same), underscores that
# touch letters are text (the same).
ROWS = [
    ("Smith and Jones", "Smith[1] and Jones", True),
    ("Smith and Jones", "Smith[^1] and Jones", True),
    ("Smith and Jones", "Smith<sup>1</sup> and Jones", True),
    ("Smith and Jones", "Smith* and Jones", True),
    ("developers", "develop- ers", True),
    ("DEVELOPERS", "DEVELOP- ERS", True),
    ("1,240¹", "1,240<sup>1</sup>", True),
    ("1½", "1½", True),
    ("Name x", "Name .... x", True),
    ("Name x", "Name …… x", True),
    ("Name .... x", "Name x", True),
    ("foo bar", "foo___bar", False),
    ("foo___bar", "foo___bar", True),
    ("wait...", "wait", False),
    ("wait...", "wait...", True),
]


def found(gold: str, html: str) -> bool:
    return text_claims.found(text_claims.Text(gold, 0), views.html(html))[0]


@relation(
    HOLDS,
    domain="15 rows (a footnote mark in four spellings, a wrapped hyphen in lower and upper case, a raised "
    "digit after a number, a fraction glyph, a leader between words in dots and ellipsis, either "
    "side, in-word underscores, three dots) x 5 containers (paragraph, table cell, list item, "
    "div, figure caption)",
    pool=None,
)
@given(st.sampled_from(ROWS))
def test_what_the_docs_decide_about_a_fold_holds_in_every_container(row):
    """A gold is found, or not, in a page as the docs decide (a footnote mark and a wrapped hyphen
    are free, a raised digit after a number is its exponent, a leader between words is a blank,
    three dots and underscores touching letters are text), and the verdict is the same in a
    paragraph, a table cell, a list item, a div and a figure caption. [M823]
    Why it matters for a score: the string folds that disagree with the chain (a `[1]` read as `
    1`, a trailing `...` deleted, an in-word underscore run read as a blank) made a table cell, a
    blank field and a verbatim anchor judge a text the chain judges otherwise."""
    gold, page, expect = row
    for container in CONTAINERS:
        assert found(gold, container.format(page)) is expect, (gold, page, container)
