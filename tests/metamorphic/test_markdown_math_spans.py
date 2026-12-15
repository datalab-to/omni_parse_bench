"""Relations of math in markdown (M416, M417): the converter leaves a math span as written, padded
with spaces or not, in every delimiter, and
reads the markdown around it as before."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, more_evidence, passes, relation
from omni_parse_bench.reading import markdown
from omni_parse_bench.scorers.unit_tests import text_claims

# Bodies whose underscores and asterisks markdown would read as emphasis.
BODIES = [
    r"{X_i}_{i>n_0}",
    r"\sigma({W_i}_{i})",
    "a_1*b_2",
    "x_i_j",
    r"\{x\}",
    "a*b_1*c",
    r"\frac{a_1}{b_2}_k",
    "u_{n}_m",
]
DELIMITERS = ["$ {} $", "${}$", "$$ {} $$", "$${}$$", r"\( {} \)", r"\({}\)", r"\[ {} \]"]


@relation(
    HOLDS,
    domain="8 bodies (underscores and asterisks that would pair as emphasis, braces, a fraction), "
    "7 delimiters "
    "(`$` and `$$` and `\\(` and `\\[`, padded with spaces or not), alone, after emphasis, and "
    "before emphasis",
    pool=None,
)
@given(st.sampled_from(BODIES), st.sampled_from(DELIMITERS))
def test_math_in_markdown_is_left_as_written_and_the_rest_is_read(body, delimiter):
    """The markdown converter returns a math span byte for byte, padded with spaces or not, in
    `$..$`, `$$..$$`, `\\(..\\)` and `\\[..\\]`, and still reads the emphasis outside it. [M416]
    Why it matters for a score: an underscore inside math is a subscript, not emphasis; a page
    that writes `$ X_i $` has written the equation, which markdown must not change."""
    math = delimiter.replace("{}", body, 1)
    assert math in markdown.to_html(f"Then {math} holds."), math
    html = markdown.to_html(f"*e* then {math} and _f_ then")
    assert math in html and "<em>e</em>" in html and "<em>f</em>" in html, (math, html)


PRICES = ["costs $5 and $6 today", "$5 and $6", "a $5 fee, a $6 fee, and _more_", "from $10 to $20 *each*"]


@relation(HOLDS, domain="4 sentences with two prices, one with emphasis after them", pool=None)
@given(st.sampled_from(PRICES))
def test_two_prices_are_not_math_and_convert_as_before(text):
    """A sentence with two prices (`$5 and $6`) is no math span: its dollars stay as written and the
    emphasis around them converts as it does without dollars. [M417]
    Why it matters for a score: a price is not an equation, so protecting math must not hold the
    text between two prices."""
    plain = markdown.to_html(text.replace("$", "USD"))
    assert markdown.to_html(text) == plain.replace("USD", "$"), text


@more_evidence()
def test_a_page_with_padded_math_and_underscores_passes_its_equation():
    """A markdown page that pads its inline math with spaces passes the test of its equation. [M416]
    Why it matters for a score: the page's `_` pairs were read as emphasis, and the equation was
    not on the page."""
    page = markdown.to_html(r"sequence $ {X_i}_{i>n_0} $, and $ \sigma({W_i}_{i}) $")
    assert "<em>" not in page, page
    for gold in (r"{X_i}_{i>n_0}", r"\sigma({W_i}_{i})"):
        assert passes(text_claims.Present(text_claims.Latex(gold)), page), gold


HELD_SPANS = [
    "$x$",
    "$ x $",
    "$$x$$",
    r"\(x\)",
    r"\[x\]",
    r"$\alpha+1$",
    "<table><tr><td>a</td></tr></table>",
]
MARKS = ["**", "__", "*", "_", "~~"]
NEIGHBOURS = ["", "w", ".", " ", "("]


@relation(
    HOLDS,
    domain="7 held spans (math in `$`, `$$`, `\\(`, `\\[`, padded or not, and a table) x 5 emphasis markers "
    "(`**`, `__`, `*`, `_`, `~~`) x the marker glued before or after the span x 5 neighbours on "
    "its other side (none, a letter, a full stop, a space, a bracket)",
    pool=None,
)
@given(
    st.sampled_from(HELD_SPANS),
    st.sampled_from(MARKS),
    st.sampled_from(NEIGHBOURS),
    st.sampled_from(["before", "after"]),
)
def test_holding_a_span_is_invisible_to_the_markdown_parse(span, mark, neighbour, side):
    """The markdown converter opens and closes emphasis beside a held span (math, a table) as it
    does beside the text it stands for: a stand-in of the same first and last character class, left
    unheld, gives the same emphasis. [M695]
    Why it matters for a score: `**a** $x$**. Later we show** $y$ **b**` lost its bold when the
    placeholder read as a letter beside the marker, and a page's emphasis shifts the words a text
    test finds."""
    stand = "".join("!" if not c.isalnum() else c for c in (span[0], "q", span[-1]))
    if side == "before":
        make = lambda s: f"{mark}a{neighbour}{mark}{s} z"
    else:
        make = lambda s: f"z {s}{mark}{neighbour}a{mark}"
    got = markdown.to_html(make(span)).replace(span, "S")
    want = markdown.to_html(make(stand)).replace(stand, "S")
    assert got == want, (make(span), got, want)
    assert markdown.to_html("**a** $x$**. Later we show** $y$ **b**").count("<strong>") == 3
