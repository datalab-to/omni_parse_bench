"""Relations of an equation inside a larger display (M407, M408) and of a stack of two rows (M409 to
M411): a gold equation that is a whole piece
of the page's one display (a row, or a statement a quad, comma, semicolon or connecting word
separates), or a run of consecutive pieces, passes; a
part of a piece, a gap in a run, a changed piece and a matrix cell do not. `{a \\atop b}`,
`\\substack{a\\\\b}` and `\\underset{b}{a}` are one stack."""

import itertools

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims

# Statements, several beginning with a digit or a sign so that a plain neighbour would continue them.
STATEMENTS = ["x=1", "2y=3", "a_i=4", "3z=5", "b^2=c", "q=7", "-w=8", "f(x)=0"]
# (how the pieces are written together, how a run of them is written as a gold)
SEPARATORS = [
    (r" \quad ", r" \quad "),
    (r" \qquad ", r" \qquad "),
    (r", \quad ", r", \quad "),
    (", ", ", "),
    ("; ", "; "),
    (r" \text{ and } ", r" \text{ and } "),
    (r" \\ ", r" \\ "),
]
ENVIRONMENTS = ["aligned", "gathered", "align*", "gather*", "split", "cases"]


def want(tex: str):
    return text_claims.Present(text_claims.Latex(tex))


def display(body: str) -> str:
    return f"<p>Then $${body}$$ holds.</p>"


def aligned(env: str, rows: list[str]) -> str:
    """`rows` as the rows of an environment, each with an alignment mark before its first relation."""
    return rf"\begin{{{env}}}" + r" \\ ".join(r.replace("=", "&=", 1) for r in rows) + rf"\end{{{env}}}"


@st.composite
def runs(draw):
    """Statements, the bounds of a run of consecutive ones among them, how they are written
    together, and an environment."""
    stmts = draw(st.lists(st.sampled_from(STATEMENTS), min_size=2, max_size=4, unique=True))
    i = draw(st.integers(0, len(stmts) - 1))
    j = draw(st.integers(i, len(stmts) - 1))
    return stmts, i, j, draw(st.sampled_from(SEPARATORS)), draw(st.sampled_from(ENVIRONMENTS))


@relation(
    HOLDS,
    domain="8 statements (a digit or a sign first, an index, an exponent, a function), 2-4 in a display; "
    "one piece or a run of consecutive pieces as the gold; the page writes them with a quad, a "
    "double quad, a comma and a quad, a comma, a semicolon, `\\text{ and }`, a row break, or as "
    "the rows of 6 environments (aligned, gathered, align*, gather*, split, cases); the pieces "
    "outside the run are reordered",
    pool=None,
)
@given(runs())
def test_an_equation_that_is_a_piece_of_a_display_passes(case):
    """A gold equation that is one whole piece of a page's display, or a run of consecutive pieces,
    passes, however the pieces are joined (a quad, a comma before a space, a semicolon, a connecting
    word, a row break, the rows of an aligned, gathered, split or cases environment); putting the
    pieces outside the run in another order keeps the verdict. [M407]
    Why it matters for a score: a page that writes two equations in one display has written both;
    an equation beside its neighbour is not a longer equation."""
    stmts, i, j, (sep, gold_sep), env = case
    gold = gold_sep.join(stmts[i : j + 1])
    assert passes(want(gold), display(sep.join(stmts))), (gold, sep)
    rows = r" \\ ".join(stmts[i : j + 1])
    assert passes(want(rows), display(aligned(env, stmts))), (rows, env)
    outside = stmts[:i] + stmts[j + 1 :]
    for order in itertools.islice(itertools.permutations(outside), 3):
        moved = list(order[:i]) + stmts[i : j + 1] + list(order[i:])
        assert passes(want(gold), display(sep.join(moved))), (gold, moved)


@relation(
    HOLDS,
    domain="8 statements, 3-4 in a display; the gold skips one piece of its run, has one symbol changed, "
    "is a piece with a digit added, or is a cell of a matrix whose next cell begins with a digit; "
    "the page writes the pieces with a quad, a double quad, a comma and a quad, a comma, a semicolon, "
    "`\\text{ and }` or a row break",
    pool=None,
)
@given(
    st.lists(st.sampled_from(STATEMENTS), min_size=3, max_size=4, unique=True), st.sampled_from(SEPARATORS)
)
def test_a_part_of_a_piece_or_a_gap_in_a_run_still_fails(stmts, sep):
    """The same test fails when the gold leaves out a piece between two it names, when one of its
    symbols is changed, when it is a piece with a digit added, and when it is a cell of a matrix (a
    matrix cell is no piece). [M408]
    Why it matters for a score: only a whole equation, or whole equations side by side, are on
    the page; a part of one, a selection with a gap, and another equation are not."""
    gap = f"{stmts[0]}{sep[1]}{stmts[2]}"
    assert not passes(want(gap), display(sep[0].join(stmts))), (gap, sep)
    changed = stmts[0].replace("=", "=9", 1)
    assert not passes(want(changed), display(sep[0].join(stmts))), (changed, sep)
    longer = f"{stmts[0]}0"
    assert not passes(want(longer), display(sep[0].join(stmts))), (longer, sep)
    cells = r"\begin{pmatrix}x=1 & 2y \\ 3 & 4\end{pmatrix}"
    assert not passes(want("x=1"), display(cells)), cells


STACKS = [("k", "1"), ("n", "m+1"), (r"\alpha", "j"), ("x_i", "2"), ("a", r"\beta"), ("i", "0")]
CONTEXTS = ["{}", "x_{{{}}}", r"\sum_{{{}}} f", r"\frac{{{}}}{{y}}"]


def stack(kind: int, top: str, bottom: str) -> str:
    """`top` over `bottom` as `\\atop`, `\\substack` or `\\underset`."""
    return [
        f"{{{top} \\atop {bottom}}}",
        f"\\substack{{{top}\\\\{bottom}}}",
        f"\\underset{{{bottom}}}{{{top}}}",
    ][kind]


@relation(
    HOLDS,
    domain="6 stacks (a letter or a symbol over a number, a sum or a Greek letter), 3 writings (`\\atop`, "
    "`\\substack`, `\\underset`) for the gold and the page, in 4 places (alone, an index, a sum's "
    "limit, a fraction's numerator)",
    pool=None,
)
@given(
    st.sampled_from(STACKS), st.sampled_from(range(3)), st.sampled_from(range(3)), st.sampled_from(CONTEXTS)
)
def test_atop_substack_and_underset_are_one_stack(pair, gold_kind, page_kind, context):
    r"""A gold with `{a \atop b}`, `\substack{a\\b}` or `\underset{b}{a}` passes a page that writes
    the same stack with any of the three, alone, in an index, in a limit or in a fraction. [M409]
    Why it matters for a score: the three draw a over b; a page that spells the stack another way
    has written the same equation."""
    top, bottom = pair
    gold = context.format(stack(gold_kind, top, bottom))
    page = context.format(stack(page_kind, top, bottom))
    assert passes(want(gold), display(page)), (gold, page)


@relation(
    HOLDS,
    domain="6 stacks, 3 writings for the gold and the page; the page swaps the rows, changes one, writes "
    "a flat index, `\\overset`, or a fraction",
    pool=None,
)
@given(st.sampled_from(STACKS), st.sampled_from(range(3)), st.sampled_from(range(3)))
def test_a_stack_with_other_rows_or_another_shape_still_fails(pair, gold_kind, page_kind):
    r"""The same test fails when the page's stack has its rows swapped or one changed, and when it
    writes the lower row as a flat index (`k_1`), as an `\overset` (`k^1`), or as a fraction. [M410]
    Why it matters for a score: the stack is the reading of the three writings, and of nothing
    else: `\underset{2}{k}` is not `{k \atop 1}`, and a stack is not an index."""
    top, bottom = pair
    gold = stack(gold_kind, top, bottom)
    wrong = [
        stack(page_kind, bottom, top),
        stack(page_kind, top, bottom + "9"),
        stack(page_kind, top + "9", bottom),
        f"{{{top}}}_{{{bottom}}}",
        f"\\overset{{{bottom}}}{{{top}}}",
        f"\\frac{{{top}}}{{{bottom}}}",
    ]
    for page in wrong:
        assert not passes(want(gold), display(page)), (gold, page)


OPERATORS = [
    (r"\max", "x"),
    (r"\min", r"i \in I"),
    (r"\lim", r"n \to \infty"),
    (r"\arg\min", "w"),
    (r"\sup", "t"),
    (r"\sum", "i=1"),
    (r"\prod", "k=0"),
]


@relation(
    HOLDS,
    domain="7 operators (max, min, lim, arg min, sup, sum, product), each with a limit; the gold writes "
    "`\\operator_{b}`, `\\underset{b}{\\operator}` or `\\operator\\limits_{b}`, the page another "
    "of the three",
    pool=None,
)
@given(st.sampled_from(OPERATORS), st.sampled_from(range(3)), st.sampled_from(range(3)))
def test_an_operator_under_underset_keeps_its_limit_reading(op, gold_kind, page_kind):
    r"""`\underset{b}{\max}`, `\underset{n \to \infty}{\lim}`, `\underset{w}{\arg\min}` and
    `\underset{i=1}{\sum}` read as `\max_b`, `\lim_{n \to \infty}`, `\arg\min_w` and `\sum_{i=1}`,
    with or without `\limits`, as before the stack reading. [M411]
    Why it matters for a score: an operator with a condition under it is the operator's limit,
    not a stack of two rows."""
    name, low = op
    writings = [f"{name}_{{{low}}} f", f"\\underset{{{low}}}{{{name}}} f", f"{name}\\limits_{{{low}}} f"]
    assert passes(want(writings[gold_kind]), display(writings[page_kind])), (
        writings[gold_kind],
        writings[page_kind],
    )
