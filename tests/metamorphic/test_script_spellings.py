"""Relations of a raised or lowered run of digits in a `verbatim` region (M438 and M439; law
`script_spellings`,
docs/scoring/verbatim.md): `<sup>2</sup>`, `$^{2}$`, `$^2$` and the glyph `²` read alike, and so do
the lowered forms; a raised
run is never a lowered one, and another digit still fails."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import verbatim

BASE = st.sampled_from(["R", "x", "Mg", "cm", "Table"])
DIGITS = st.sampled_from(["2", "3", "12", "10"])
TAIL = st.sampled_from([" of", " was", ", and"])
GLYPH = {"sup": "⁰¹²³⁴⁵⁶⁷⁸⁹", "sub": "₀₁₂₃₄₅₆₇₈₉"}


def glyphs(kind: str, d: str) -> str:
    return "".join(GLYPH[kind][int(c)] for c in d)


def spellings(kind: str, d: str) -> list[str]:
    mark = "^" if kind == "sup" else "_"
    return [
        f"<{kind}>{d}</{kind}>",
        f"${mark}{{{d}}}$",
        *([f"${mark}{d}$"] if len(d) == 1 else []),
        glyphs(kind, d),
    ]


# region markers no real string holds (the letters S and E occur in `U.S.C.` and open or close the
# region twice)
START, END = "ZQXS", "ZQXE"


def region(content: str, html: str) -> bool:
    return verbatim.verbatim(
        verbatim.Verbatim(START, END, " " + content, 0), views.html(f"<p>{START} {html} {END}</p>")
    )[0]


@relation(
    HOLDS,
    domain="5 bases, 4 digit runs, 3 tails, raised and lowered; a content written with a space before "
    "a raised run, or with the glyph; each of the 3 or 4 spellings of the script in the page",
    pool=None,
)
@given(BASE, DIGITS, TAIL, st.sampled_from(["sup", "sub"]))
def test_every_spelling_of_a_script_meets_a_content_that_writes_it_as_a_word_or_a_glyph(base, d, tail, kind):
    """A verbatim test whose content writes a raised run as a word of its own (`R 2 of`) or as its
    glyph (`R² of`) passes the
    page that writes the run as an element (`<sup>2</sup>`), as inline math (`$^{2}$`, `$^2$`) or as
    the glyph; so does the
    lowered run (`R₂ of`, `<sub>`, `$_{2}$`). [M438]
    Why it matters for a score: models write a superscript in any of these ways, and a gold from
    a text layer has it as a word."""
    # a raised run is a word of its own in a text layer (`R 2`); a lowered one is written glued, so
    # its content is the glyph
    for content in ((f"{base} {d}{tail}",) if kind == "sup" else ()) + (f"{base}{glyphs(kind, d)}{tail}",):
        for spelled in spellings(kind, d):
            assert region(content, f"{base}{spelled}{tail}"), (content, spelled)


@relation(
    HOLDS,
    domain="the bases, digit runs and tails of M438; the page's run another digit, the opposite kind "
    "of script (raised for lowered), or no script",
    pool=None,
)
@given(BASE, DIGITS, TAIL, st.sampled_from(["sup", "sub"]), st.integers(0, 1))
def test_another_digit_or_the_other_script_still_fails(base, d, tail, kind, how):
    """The same test fails a page whose script has another digit, or is raised where the content's
    is lowered (and the other way
    round). [M439]
    Why it matters for a score: the spellings are free; the digits and the position of the script are not."""
    other = "sub" if kind == "sup" else "sup"
    wrong = str((int(d[0]) + 1) % 10) + d[1:]
    for content in (
        f"{base} {d}{tail}" if kind == "sup" else f"{base}{glyphs(kind, d)}{tail}",
        f"{base}{glyphs(kind, d)}{tail}",
    ):
        for spelled in spellings(other if how else kind, d if how else wrong):
            if how and kind == "sub" and content == f"{base}{glyphs(kind, d)}{tail}":
                # a lowered GLYPH (`R₂`) is the digit of `R2`, which a raised figure after a letter
                # is too (sup_digits, add-only)
                continue
            if how and kind == "sup" and content.startswith(f"{base} "):
                continue  # a word `R 2` is the raised run's spelling; a lowered run is no word of its own
            assert not region(content, f"{base}{spelled}{tail}"), (content, spelled)


@every_real_test(
    {"M438": "text strings", "M439": "text strings"},
    note="every real text string with a letter and a space and a digit passes as a verbatim region "
    "against that digit written raised in each spelling, and fails with the digit changed",
)
def test_every_real_word_digit_pair_meets_each_spelling_of_a_raised_digit():
    """Every real text string holding a letter, a space and a digit (`R 2`), as a verbatim region,
    passes the page that writes the
    digit as `<sup>`, `$^{d}$` or the glyph, and fails the one that writes another digit. [M438, M439]
    Why it matters for a score: as above, over the dataset's own strings."""
    import re

    from metamorphic.common import TESTS, pool_shard, text_strings

    pattern = re.compile(r"(?<=[A-Za-z]) (\d)(?= |$)")
    bad, n = [], 0
    for t in pool_shard(TESTS):
        for x in text_strings(t.params):
            m = pattern.search(x)
            if not m or "\n" in x or any(c in x for c in "$<>&\\") or len(x) > 80:
                continue
            # a digit in a comb (`0 0 0 6`: one raised digit breaks the comb), a percent (`8 %`) or
            # beside a single-letter unit
            # (`2 F 4 M`) is not a raised digit of a word; the law reads a run of digits after a
            # word (verbatim.md)
            tail = x[m.end() :]
            if (
                re.match(r" \d(?: |$)", tail)
                or re.match(r" (?:%|[A-Z](?: |$))", tail)
                or re.search(r"(?:^|\s)\d [A-Za-z]$", x[: m.start() + 1])
            ):
                continue
            n += 1
            d = m[1]
            wrong = str((int(d) + 1) % 10)
            for spelled in (f"<sup>{d}</sup>", f"$^{{{d}}}$", glyphs("sup", d)):
                page = x[: m.start()] + spelled + x[m.end() :]
                if not region(x, page):
                    bad.append((t.id, spelled))
            if region(x, x[: m.start()] + f"<sup>{wrong}</sup>" + x[m.end() :]):
                bad.append((t.id, "wrong"))
    assert not bad, f"{len(bad)} of {n} strings read a raised digit wrongly: {bad[:5]}"
