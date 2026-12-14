"""Relations of inline math inside running text (M374, M375): a passage of words, numbers and
operators reads the same
typed plainly and written inside `$..$` with the LaTeX spelling, in a verbatim region as in a
present text, however the
passage is split between the two."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from omni_parse_bench.scorers.unit_tests.verbatim import Verbatim

VARIABLES = st.sampled_from(["SBP", "p", "n", "r", "DBP"])
NUMBERS = st.sampled_from(["0.402", "90.8", "0.068", "15", "2.5", "0.03"])
WORDS = st.sampled_from(["body weight", "fat mass", "age", "heart rate"])
OPERATORS = st.sampled_from([("=", "="), ("+", "+"), ("×", "\\times"), ("<", "<")])
SPLITS = st.integers(0, 4)


def parts(var: str, num: str, word: str, num2: str, op: tuple[str, str]) -> list[tuple[str, str]]:
    """The passage `var = num <op> word + num2`, each part as (plain, LaTeX)."""
    return [
        (var, var),
        ("=", "="),
        (num, num),
        (op[0], op[1]),
        (word, f"\\text{{{word}}}"),
        ("+", "+"),
        (num2, num2),
    ]


def plain(ps: list[tuple[str, str]]) -> str:
    return " ".join(p for p, _ in ps)


def mixed(ps: list[tuple[str, str]], lo: int, hi: int, text_var: bool = False) -> str:
    """The passage with the parts lo..hi inside one inline math span (LaTeX spelling), the others plain."""
    inside = " ".join(
        f"\\text{{{p}}}" if text_var and i == 0 and lo == 0 else t for i, (p, t) in enumerate(ps[lo:hi], lo)
    )
    return " ".join([*(p for p, _ in ps[:lo]), f"${inside}$", *(p for p, _ in ps[hi:])]).strip()


def spans(ps: list[tuple[str, str]], a: int, b: int) -> tuple[int, int]:
    a, b = a % len(ps), b % len(ps)
    return (a, b + 1) if a <= b else (b, a + 1)


def present(text: str) -> text_claims.Present:
    return text_claims.Present(text_claims.Text(text, 0))


@relation(
    HOLDS,
    domain="5 variables, 6 numbers, 4 word groups, 4 operators, every run of the passage inside the math "
    "(any start and end), the variable plain or in \\text",
    pool=None,
)
@given(VARIABLES, NUMBERS, WORDS, NUMBERS, OPERATORS, SPLITS, SPLITS, st.booleans())
def test_inline_math_reads_as_the_text_typed_plainly(var, num, word, num2, op, a, b, text_var):
    """A verbatim test and a present test whose text is a passage of words, numbers and operators
    pass a page that writes any
    run of the passage inside an inline `$..$` span, spelled in LaTeX (`\\times`, `\\text{..}`),
    whenever they pass the page that
    types it plainly. [M374]
    Why it matters for a score: `(p = 0.068)` and `($p = 0.068$)` print the same text; the dollars
    are a markup choice of the
    system, not a difference in what it read."""
    ps = parts(var, num, word, num2, op)
    lo, hi = spans(ps, a, b)
    verbatim = Verbatim("Begin", "Finish", plain(ps), 0)
    assert passes(verbatim, f"<p>Begin {plain(ps)} Finish</p>")
    assert passes(present(plain(ps)), f"<p>Begin {plain(ps)} Finish</p>")
    page = mixed(ps, lo, hi, text_var)
    assert passes(verbatim, f"<p>Begin {page} Finish</p>"), page
    assert passes(present(plain(ps)), f"<p>Begin {page} Finish</p>"), page


@relation(
    HOLDS,
    domain="5 variables, 6 numbers, 4 word groups, 4 operators, the passage plain in the page and the "
    "gold inside the math in the same ways, a number or a word changed inside the math",
    pool=None,
)
@given(VARIABLES, NUMBERS, WORDS, NUMBERS, OPERATORS, SPLITS, SPLITS)
def test_a_changed_number_or_word_inside_inline_math_still_fails(var, num, word, num2, op, a, b):
    """The same tests fail when the page changes a number (or a word) inside the math span, exactly
    as they fail when it
    changes it in plain text; a gold typed with its math in `$..$` is met by the page that types it
    plainly. [M375]
    Why it matters for a score: reading the dollars away must not read the content away."""
    ps = parts(var, num, word, num2, op)
    lo, hi = spans(ps, a, b)
    verbatim = Verbatim("Begin", "Finish", plain(ps), 0)
    for i in (2, 4, 6):
        if lo <= i < hi:
            wrong = list(ps)
            changed = "9" + wrong[i][0] if i != 4 else wrong[i][0] + "s"
            wrong[i] = (changed, changed if i != 4 else f"\\text{{{changed}}}")
            page = mixed(wrong, lo, hi)
            assert not passes(verbatim, f"<p>Begin {page} Finish</p>"), page
            assert not passes(present(plain(ps)), f"<p>Begin {page} Finish</p>"), page
            assert not passes(verbatim, f"<p>Begin {plain(wrong)} Finish</p>")
