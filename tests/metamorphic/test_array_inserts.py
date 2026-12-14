"""Relations of an array's column spec (M368, M369): an inter-column insert that only spaces
(`@{\\qquad}`) reads as absent,
and one with other content (`@{:}`) is not read."""

import re

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, of, passes, relation
from omni_parse_bench.scorers.unit_tests import text_claims
from support.shard import pool_shard

SPACING = [
    "\\quad",
    "\\qquad",
    "\\,",
    "\\;",
    "\\:",
    "\\!",
    "\\hspace{1em}",
    "\\hspace*{3pt}",
    "\\kern 2pt",
    "",
    "\\,\\,",
]
OTHER = [":", "x", "\\alpha", "\\text{ }", "="]
SPECS = st.sampled_from(["lrcl", "rl", "ccc", "l|r", "cc"])
BODY = {"lrcl": "a & b & = & c", "rl": "a & = b", "ccc": "a & b & c", "l|r": "a & b", "cc": "a & b"}
LATEX = [t for t in of(text_claims.Present) if isinstance(t.params.content, text_claims.Latex)]


def array(spec: str, insert: str | None = None, at: int = 1, kind: str = "@") -> str:
    """The array of column spec `spec` with `insert` after its `at`-th column letter (none when
    `insert` is None)."""
    body, marked = BODY[spec], spec
    if insert is not None:
        letters = [i for i, c in enumerate(spec) if c in "lcr"]
        k = letters[min(at, len(letters)) - 1] + 1
        marked = spec[:k] + f"{kind}{{{insert}}}" + spec[k:]
    return f"\\begin{{array}}{{{marked}}} {body} \\end{{array}}"


def page(tex: str) -> str:
    return f'<p><math display="block">{tex}</math></p>'


@relation(
    HOLDS,
    domain="5 column specs, 11 spacing inserts (`@` and `!`), an insert after the first or the last column",
    pool=None,
)
@given(SPECS, st.sampled_from(SPACING), st.sampled_from(["@", "!"]), st.integers(1, 3))
def test_a_spacing_insert_in_a_column_spec_never_changes_a_verdict(spec, insert, kind, at):
    """An equation written as an array passes a page that writes the same array with a spacing-only
    insert in its column
    spec (`@{\\qquad}`, `!{\\hspace{1em}}`, `@{}`), and the reverse. [M368]
    Why it matters for a score: the insert only spaces the columns; KaTeX refuses the whole span for
    it, which failed an
    answer that is right."""
    plain, spaced = array(spec), array(spec, insert, at, kind)
    for gold, out in ((plain, spaced), (spaced, plain), (spaced, spaced)):
        assert passes(text_claims.Present(text_claims.Latex(gold)), page(out)), (gold, out)


@relation(
    HOLDS,
    domain="5 column specs, 5 inserts with content (`:`, a letter, a Greek letter, a text space, `=`)",
    pool=None,
)
@given(SPECS, st.sampled_from(OTHER), st.integers(1, 3))
def test_an_insert_with_content_in_a_column_spec_is_still_not_read(spec, insert, at):
    """The same test fails on a page that writes an insert with other content in the column spec, as
    it did: the span is
    no math. [M369]
    Why it matters for a score: only an insert that draws nothing reads as absent."""
    plain = array(spec)
    assert not passes(text_claims.Present(text_claims.Latex(plain)), page(array(spec, insert, at)))


def inserted(tex: str, text: str) -> str:
    """`tex` with `@{text}` after each column letter of its first array's spec."""

    def columns(m):
        return re.sub(r"([lcr])", lambda c: c[1] + "@{" + text + "}", m[0])

    return re.sub(r"(?<=\\begin\{array\}\{)[lcr|]+", columns, tex, count=1)


@every_real_test(
    {"M368": "latex tests", "M369": "latex tests"},
    note="every real equation test that writes an array passes its answer page written with a spacing "
    "insert after each column, and fails with an insert of content",
)
def test_every_real_array_equation_ignores_spacing_inserts():
    """Every real equation test with an array passes its own answer with a spacing-only insert after
    every column
    letter of the array's spec, and fails it with an insert of content, whenever it passes its
    answer. [M368, M369]
    Why it matters for a score: as above, over the dataset's own strings."""
    bad = []
    for t in pool_shard(LATEX):
        tex = t.params.content.latex
        spec = re.search(r"\\begin\{array\}\{([lcr|]+)\}", tex)
        if not spec or not passes(t.params, page(tex)):
            continue

        if not passes(t.params, page(inserted(tex, "\\qquad"))):
            bad.append(t.id)
        if passes(t.params, page(inserted(tex, ":"))):
            bad.append(t.id + " (content)")
    assert not bad, f"{len(bad)} array equation tests read spacing inserts wrongly: {bad[:6]}"
