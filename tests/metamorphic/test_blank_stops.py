"""Relations of the stops of a `blank_after` test (M820, M821): a stop is located by one matcher,
whatever holds it (a paragraph, a cell
to the right of the label, a cell below it) and however the page writes it."""

import itertools

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import blank_fields, text_claims

LABEL = "Name:"
# (the stop as the gold writes it, the ways a page writes it: marks after the word, a blank the gold
# has or lacks, a final sigma)
STOPS = {
    "Address:": [
        "Address:",
        "Address<sup>1</sup>:",
        "Address<sup>a</sup>:",
        "Address[1]:",
        "Address*:",
        "Address<sup>*</sup>:",
    ],
    "M (SD):": ["M (SD):", "M(SD):"],
    "5个Inception:": ["5个Inception:", "5 个Inception:", "5个Inception<sup>2</sup>:"],
    "τέλος:": ["τέλος:", "τέλοσ:", "τέλος<sup>1</sup>:"],
    "1: 2:": ["1: 2:", "1:2:"],
    "2.1 ± 0.1:": ["2.1 ± 0.1:", "2.1±0.1:", "2.1 ±0.1:"],
}
CONTAINERS = ["paragraph", "cell right", "cell below"]
NUMBERS = ["", "9G. ", "12 "]


def blank(stop: str, html: str) -> bool:
    test = text_claims.Present(text_claims.Text(LABEL, 0), True, None, (text_claims.Text(stop, 0),))
    return blank_fields.blank_after(test, views.html(html))[0]


def page(container: str, cell: str) -> str:
    """The label with its blank, and a field `cell` after it: in the next paragraph, the cell to its
    right, or the cell below it
    (a two-column table, with a value cell beside the next field)."""
    if container == "paragraph":
        return f"<p>{LABEL}</p><p>{cell}</p>"
    if container == "cell right":
        return f"<table><tr><td>{LABEL}</td><td>{cell}</td></tr></table>"
    return f"<table><tr><td>{LABEL}</td><td></td></tr><tr><td>{cell}</td><td>Ann</td></tr></table>"


def broken(spelling: str) -> str:
    """The same spelling with its first character another: not the stop."""
    return "Q" + spelling[1:]


@relation(
    HOLDS,
    domain="6 stops (a footnote mark, a blank inside, a final sigma, a Han glyph after a digit, two numbers, "
    "a number with a sign) x 1 to 6 spellings x a field number before it or not x a paragraph, "
    "the cell to the right and the cell below, with the stop as written or with its first character "
    "changed, a value after it",
    pool=None,
)
@given(st.sampled_from(sorted(STOPS)), st.sampled_from(NUMBERS), st.sampled_from(CONTAINERS))
def test_a_stop_in_the_next_field_ends_the_blank_the_same_in_a_paragraph_and_in_a_cell(
    stop, number, container
):
    """A `blank_after` test whose stop is the next field's label passes the blank label however the
    page writes that stop (a footnote mark, a blank, a final sigma),
    in the next paragraph, in the cell to the right and in the cell below alike: one matcher locates
    it. A next field that is not the stop, with a value, fills the blank in each. [M820]
    Why it matters for a score: a table form that writes `Address<sup>1</sup>: 12 Main` beside a
    blank `Name:` failed a faithful output the same form in paragraphs passes."""
    number = (
        number if container != "paragraph" else ""
    )  # a number before a stop in a paragraph is a value of the field before it
    for spelling in STOPS[stop]:
        value = f"{number}{spelling} 12 Main"
        assert blank(stop, page(container, value)), (stop, spelling, number, container)
        assert not blank(stop, page(container, f"{number}{broken(spelling)} 12 Main")), (
            stop,
            spelling,
            number,
            container,
        )
    for a, b in itertools.combinations(CONTAINERS, 2):
        for spelling in STOPS[stop]:
            value = f"{spelling} 12 Main"
            assert blank(stop, page(a, value)) == blank(stop, page(b, value)), (stop, spelling, a, b)
