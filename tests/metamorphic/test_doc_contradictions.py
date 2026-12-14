"""Relations of the readings that contradicted docs/scoring/chain.md, present-text.md and present-latex.md:
the blanks beside a gold's spaced comma, a math span read as plain text, a unit across a line break, a unit's
exponent in math, and the `\\( \\)` delimiters (M293 to M297)."""

from hypothesis import assume, given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, escaped, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, table_cells, text_claims


def reads(gold: str, page: str) -> bool:
    return passes(
        text_claims.Present(text_claims.Text(gold, 0)),
        page if page.startswith("<") else f"<p>{escaped(page)}</p>",
    )


NUM = st.integers(min_value=1000, max_value=999999)


@relation(
    HOLDS,
    domain="two numbers of 4 to 6 digits, a comma, the page writing no blank, a blank before, "
    "after or both, two blanks, or a different digit",
)
def test_a_gold_with_a_blank_on_each_side_of_its_separator_meets_any_blanks_there():
    """A gold that writes a comma between two numbers with a blank on each side (`878519 , 878520`)
    passes on a page that writes the separator with no blank, one blank before it, one after it, both, or two
    after it; it fails on a page whose second number has another digit; and a gold with no blank beside its
    comma (`878519,878520`) keeps meeting only the page that writes the same, or the blanks it is read with.
    [M293]
    Why it matters for a score: a page that tightens the typewriter spacing of a list of numbers
    writes the same
    numbers; the blank beside a comma costs nothing, as beside any punctuation."""

    @given(NUM, NUM)
    def check(a, b):
        sep = ","
        gold = f"{a} {sep} {b}"
        for page in (
            f"{a}{sep}{b}",
            f"{a} {sep}{b}",
            f"{a}{sep} {b}",
            f"{a} {sep} {b}",
            f"{a}{sep}&nbsp; {b}",
            f"{a} {sep}  {b}",
        ):
            assert reads(gold, f"<p>{page}</p>"), (gold, page)
        assert not reads(gold, f"<p>{a}{sep} {b + 1}</p>"), gold
        assert not reads(gold, f"<p>{a}; {b}</p>"), gold
        # And a gold with no blank beside its comma keeps its digits exact: a blank the page adds is
        # a different number
        assert not reads(f"{a}{sep}{b}", f"<p>{a}{sep} {b}</p>")

    check()


@relation(
    HOLDS,
    domain="a colon, a degree sign with a number after it, a range, the plain gold and the page in math; a "
    "changed digit or separator",
)
def test_a_math_span_reads_its_colon_degree_and_range_as_plain_text_does():
    """A gold of plain text passes on a page that writes it inside a math span when the span only
    holds what the
    text holds: a time or ratio with a colon (`$1:22$`), a number and a degree sign written `^\\circ` then a
    number (`$09^\\circ 15$`), a range inside `\\text` (`$\\text{x 12-34}$`); with one digit or the separator
    changed it fails. [M294]
    Why it matters for a score: a system that sets a time or an angle in math has transcribed the
    same text."""

    @given(st.integers(0, 9), st.integers(10, 59), st.integers(10, 59))
    def check(h, m, n):
        for gold, math in (
            (f"{h}:{m}", f"${h}:{m}$"),
            (f"0{h}° {m}", f"$0{h}^\\circ {m}$"),
            (f"x {m}-{m + 1}", f"$\\text{{x {m}-{m + 1}}}$"),
        ):
            assert reads(gold, f"<p>{math}</p>"), (gold, math)
        assert not reads(f"{h}:{m}", f"<p>${h}:{m + 1}$</p>")
        assert not reads(f"{h}:{m}", f"<p>${h};{m}$</p>")
        assert not reads(f"0{h}° {m}", f"<p>$0{h}^\\circ {m + 1}$</p>")
        assert not reads(f"x {m}-{m + 1}", f"<p>$\\text{{x {m}-{m + 2}}}$</p>")

    check()


@relation(
    HOLDS,
    domain="3 units, a number, the gold blank written as a source line break; another unit, a unit in the "
    "next block",
)
def test_a_line_break_matches_the_blank_between_a_number_and_its_unit():
    """A gold `N unit` (`10 kg`, `5 m/s`, `50 W/kg`) passes on a page that writes the blank as a source line
    break; another unit across the break fails, and so does the unit in the next paragraph or after
    a `<br>`. [M295]
    Why it matters for a score: a page wrapped between a number and its unit has the same quantity."""

    @given(st.integers(1, 999), st.sampled_from([("kg", "mg"), ("m/s", "m/h"), ("W/kg", "W/g")]))
    def check(n, units):
        unit, other = units
        gold = f"{n} {unit}"
        assert reads(gold, f"<p>{n}\n{unit}</p>"), gold
        assert not reads(gold, f"<p>{n}\n{other}</p>"), gold
        assert not reads(gold, f"<p>{n}</p><p>{unit}</p>"), gold
        assert not reads(gold, f"<p>{n}<br>{unit}</p>"), gold

    check()


@relation(
    HOLDS,
    domain="3 units, a digit 1 to 3, with and without a number before, the text, the `<sup>` and the math "
    "spelling; another digit, another unit",
)
def test_a_unit_exponent_in_math_is_the_exponent_the_text_writes():
    """A gold that writes a listed unit with a negative exponent (`24 h−1`, `kg−1`) passes on a page
    that writes it
    as `<sup>` and on one that writes it in math (`24 $h^{-1}$`, `$kg^{-1}$`); the same with another digit or
    another unit fails. [M296]
    Why it matters for a score: a unit set in math is the unit of the text; an exponent the gold
    keeps exact stays
    exact."""

    @given(st.integers(2, 99), st.sampled_from(["h", "kg", "m", "g"]), st.integers(1, 3))
    def check(n, unit, e):
        for gold, sup, tex in (
            (f"{n} {unit}−{e}", f"<p>{n} {unit}<sup>−{e}</sup></p>", f"<p>{n} ${unit}^{{-{e}}}$</p>"),
            (f"{unit}−{e}", f"<p>{unit}<sup>−{e}</sup></p>", f"<p>${unit}^{{-{e}}}$</p>"),
        ):
            assert reads(gold, sup), (gold, sup)
            assert reads(gold, tex), (gold, tex)
            assert reads(gold, tex.replace(f"{{-{e}}}", f"{{{{-{e}}}}}")), (gold, tex)
            assert not reads(gold, tex.replace(f"-{e}", f"-{e + 1}")), (gold, tex)
        assert not reads(f"{n} {unit}−{e}", f"<p>{n} $x^{{-{e}}}$</p>")

    check()


@relation(HOLDS, domain="a number with a letter exponent in `$`, `\\( \\)` and `\\[ \\]`; a changed digit")
def test_a_number_in_math_is_found_whatever_the_delimiter():
    """A gold `r = −0.23` passes on a page whose math holds `r = -0.23^b` in `$ $`, `\\( \\)` or `\\[ \\]`
    delimiters alike; with another digit it fails in each. [M297]
    Why it matters for a score: the delimiters are how a system writes math, not what it says."""

    @given(st.integers(10, 99), st.sampled_from(["b", "a", "*"]))
    def check(d, mark):
        for left, right in (("$", "$"), ("\\(", "\\)"), ("\\[", "\\]")):
            assert reads(f"r = −0.{d}", f"<p>{left} r = -0.{d}^{mark} {right}</p>"), (left, d)
            assert not reads(f"r = −0.{d}", f"<p>{left} r = -0.{d + 1}^{mark} {right}</p>"), (left, d)

    check()


@relation(
    HOLDS,
    domain="3 pairs of listed units, a digit 1 to 3 each, the math, split-math and `<sup>` spellings, "
    "bare, in "
    "brackets and after a word; another digit, a missing second unit",
)
def test_a_run_of_unit_exponents_in_math_is_the_run_the_text_writes():
    """A gold that writes two listed units glued, each with a negative exponent (`M−1s−1`, `(M−1s−1)`,
    `kon (M−1s−1)`), passes on a page that writes the run in one math span, in one span per exponent and as
    `<sup>`; the run with another digit, or with only the first unit, fails. [M303]
    Why it matters for a score: a rate constant (`M−1s−1`) set in math is the text the gold writes; the single
    exponent already read so, the run of two did not."""

    @given(st.sampled_from([("M", "s"), ("g", "h"), ("kg", "s")]), st.integers(1, 3), st.integers(1, 3))
    def check(units, e, f):
        a, b = units
        gold = f"{a}−{e}{b}−{f}"
        pages = (
            f"<p>${a}^{{-{e}}}{b}^{{-{f}}}$</p>",
            f"<p>{a}<sup>−{e}</sup>{b}<sup>−{f}</sup></p>",
            f"<p>({a}$^{{-{e}}}${b}$^{{-{f}}}$)</p>",
            f"<p>$({a}^{{-{e}}}{b}^{{-{f}}})$</p>",
            f"<p>$k_{{on}} ({a}^{{-{e}}}{b}^{{-{f}}})$</p>",
        )
        for page in pages:
            wrapped = f"({gold})" if "(" in page else gold
            wrapped = f"kon {wrapped}" if "k_{on}" in page else wrapped
            assert reads(wrapped, page), (wrapped, page)
            other = page.replace(f"{b}^{{-{f}}}", f"{b}^{{-{f + 1}}}")
            if other != page:
                assert not reads(wrapped, other), (wrapped, other)
        assert not reads(gold, f"<p>${a}^{{-{e}}}$</p>"), gold

    check()


@relation(
    HOLDS,
    domain="pairs of numbers of 1 to 6 digits, a `<p>`, `<br>`, `<li>`, `<div>` and a source newline "
    "between them (not two single digits, which are a comb), with and without words around; a "
    "glued gold, a changed digit",
)
def test_a_break_between_two_numbers_is_the_gold_blank():
    """A gold that writes two numbers with a blank (`AB 12 14 CD`) passes on a page that puts a
    paragraph, a list
    item, a div, a `<br>` or a source newline between them, for a present claim and for the `before`
    and `after`
    texts of an order claim; a gold that writes them glued (`AB 1214 CD`) and a page whose second number has
    another digit fail. [M305]
    Why it matters for a score: a page that sets two numbers of one line in separate paragraphs reads as the
    gold reads; a break is a blank, as it is for any other neighbor."""
    seps = ("</p><p>", "<br>", "\n", "</div><div>", "</li><li>")

    @given(st.integers(1, 999999), st.integers(1, 999999))
    def check(a, b):
        # `12 500` is one grouped number, which a paragraph break must not join: not a group-shaped pair
        assume(not (len(str(a)) <= 3 and len(str(b)) == 3))
        # two single digits spaced by a blank are a comb (rule `comb_runs`: `1 1` is also `11`), not
        # two numbers
        assume(not (a < 10 and b < 10))
        gold = f"AB {a} {b} CD"
        for sep in seps:
            page = (
                f"<p>AB {a}{sep}{b} CD</p>"
                if sep not in ("</p><p>", "</div><div>", "</li><li>")
                else (
                    {
                        "</p><p>": f"<p>AB {a}</p><p>{b} CD</p>",
                        "</div><div>": f"<div>AB {a}</div><div>{b} CD</div>",
                        "</li><li>": f"<ul><li>AB {a}</li><li>{b} CD</li></ul>",
                    }[sep]
                )
            )
            assert reads(gold, page), (gold, page)
            assert passes(text_claims.Order(f"AB {a} {b}", "CD", 0), page), (gold, page)
            assert not reads(f"AB {a}{b} CD", page), (gold, page)
            changed = page.replace(f"{b} CD", f"{b + 1} CD")
            assert not reads(gold, changed), (gold, changed)

    check()


@relation(
    HOLDS,
    domain="a cell spanning 2 to 5 columns with k lines of distinct numbers, k equal to, below and "
    "above the span, each line under every heading of the span, in the span's own column "
    "and in another one",
)
def test_a_line_of_a_cell_spanning_columns_is_under_its_own_column_only():
    """A cell that spans k > 1 columns and holds k lines has line i under column i only; with any other number
    of lines, each line is under the heading that covers the whole span and under no single spanned column;
    the whole text of a colspan cell stays under every spanned heading. [M310]
    Why it matters for a score: a model that merges a table's columns into one cell cannot pass every column
    of a gold by writing the lines of all of them in it, but a page that writes one value per column does."""

    @given(st.integers(2, 5), st.integers(-1, 1), st.integers(100, 999))
    def check(k, extra, base):
        n = max(1, k + extra)
        values = [str(base + 7 * i) for i in range(n)]
        heads = [f"H{i}" for i in range(k)]
        page = (
            "<table><tr><th></th>"
            + f'<th colspan="{k}">TOP</th></tr><tr><th></th>'
            + "".join(f"<th>{h}</th>" for h in heads)
            + f'</tr><tr><td>r</td><td colspan="{k}">'
            + "<br>".join(values)
            + "</td></tr></table>"
        )

        def holds(cell, headings):
            return passes(table_cells.TableCell(cell, {}, 0, tuple(headings)), page)

        for i, v in enumerate(values):
            assert holds(v, ["TOP"]), (page, v)
            for j, h in enumerate(heads):
                if n == 1:
                    assert holds(v, ["TOP", h]), (page, v, h)  # a single line is the whole cell
                else:
                    assert holds(v, ["TOP", h]) == (n == k and i == j), (page, v, h)
        assert not holds(str(base + 7 * n), ["TOP"]), page

    check()


@relation(
    HOLDS,
    domain="4 currency signs, amounts of 1 to 7 digits with and without a group comma, a cell "
    "boundary, `<p>`, `<div>` and `<li>` between the sign and the number, bare and with words "
    "around; a glued gold, another amount, another sign, a `<br>`",
)
def test_a_break_between_a_currency_sign_and_its_number_is_the_gold_blank():
    """A gold that writes a currency sign, a blank and a number (`$ 422,091`) passes on a page that
    puts a cell
    boundary, a paragraph, a div or a list item between the sign and the number, for a present claim, for a
    repeat claim counting every copy, and in an order claim; a gold that writes them glued
    (`$422,091`), a page
    with another amount or another currency sign, and a `<br>` between them fail. [M311]
    Why it matters for a score: a table that sets the sign and the amount in two cells is the amount the gold
    reads; a break is a blank, as it is between two numbers."""
    shapes = (
        "<table><tr><td>{s}</td><td>{n}</td></tr></table>",
        "<p>{s}</p><p>{n}</p>",
        "<div>{s}</div><div>{n}</div>",
        "<ul><li>{s}</li><li>{n}</li></ul>",
    )

    @given(st.sampled_from("$€£¥"), st.integers(1, 9999999), st.booleans())
    def check(sign, amount, grouped):
        n = f"{amount:,}" if grouped else str(amount)
        other = "€" if sign != "€" else "$"
        gold = f"{sign} {n}"
        for shape in shapes:
            page = shape.format(s=sign, n=n)
            assert reads(gold, page), (gold, page)
            assert passes(text_claims.Order(f"{sign} {n}", "x", 0), page + "<p>x</p>"), (gold, page)
            copies = repeat.Repeat(text_claims.Text(gold, 0), 2)
            assert passes(copies, page + page), (gold, page)
            assert not passes(copies, page + page + page), (gold, page)
            assert not reads(f"{sign}{n}", page), (gold, page)
            assert not reads(gold, shape.format(s=sign, n=f"{amount + 1:,}" if grouped else str(amount + 1)))
            assert not reads(gold, shape.format(s=other, n=n)), (gold, page)
        assert not reads(gold, f"<p>{sign}<br>{n}</p>")

    check()


@relation(
    HOLDS,
    domain="pairs of numbers of 1 to 4 digits, with and without a decimal part, a `,` `;` or `:` "
    "between them, a `<p>`, `<div>`, `<li>` and `<br>` after the separator; a glued gold, a "
    "changed digit",
)
def test_a_break_after_a_list_separator_between_numbers_is_the_gold_blank():
    """A gold that writes two numbers with a comma, a semicolon or a colon and a blank (`1, 2`, `1.5; 2.5`)
    passes on a page that puts a paragraph, a div, a list item or a `<br>` after the separator, for a present
    claim, for a repeat claim counting every copy, and in an order claim; a gold with no blank after
    a comma or
    a colon (`1,2`) and a page with another digit fail. [M318]
    Why it matters for a score: a page that sets the items of a list of numbers one to a paragraph
    reads as the
    gold reads; a break is a blank, as it is between two numbers with no separator."""
    shapes = (
        "<p>{a}{s}</p><p>{b}</p>",
        "<div>{a}{s}</div><div>{b}</div>",
        "<ul><li>{a}{s}</li><li>{b}</li></ul>",
        "<p>{a}{s}<br>{b}</p>",
    )

    @given(st.sampled_from(",;:"), st.integers(1, 9999), st.integers(1, 9999), st.booleans())
    def check(sep, a, b, decimal):
        a, b = (f"{a}.5", f"{b}.5") if decimal else (str(a), str(b))
        gold = f"{a}{sep} {b}"
        for shape in shapes:
            page = shape.format(a=a, s=sep, b=b)
            assert reads(gold, page), (gold, page)
            assert passes(text_claims.Order(gold, "x", 0), page + "<p>x</p>"), (gold, page)
            copies = repeat.Repeat(text_claims.Text(gold, 0), 2)
            assert passes(copies, page + page), (gold, page)
            assert not passes(copies, page + page + page), (gold, page)
            assert not reads(gold, shape.format(a=a, s=sep, b=f"{b}1")), (gold, page)
            if sep == ",":  # the blank after a `;` is free (N3), and after a colon (M329, N4 superseded)
                assert not reads(f"{a}{sep}{b}", page), (gold, page)
            elif sep == ":" and not (len(b.split(".")[0]) == 2 and not decimal and int(a) < 25):
                assert reads(f"{a}{sep}{b}", page), (
                    gold,
                    page,
                )  # a time (hour:two digits) stays one quantity

    check()


@relation(
    HOLDS,
    domain="signs minus (U+2212), plus and plus-minus, and the hyphen and en dash for a table cell, "
    "numbers of 1 to 4 digits with and without a decimal part, a `<br>`, `<p>`, `<div>` and "
    "`<li>` after the sign, in text and in a cell; a glued gold, another digit, another sign",
)
def test_a_break_after_a_sign_is_the_gold_blank():
    """A gold that writes a sign, one blank and a number (`− 0.687`, `+ 5`) passes on a page that
    puts a `<br>`, a
    paragraph, a div or a list item between the sign and the number, for a present claim, in an
    order claim and
    for a table cell (where a hyphen or an en dash is a sign too); a gold that writes no blank
    (`−0.687`) fails
    at budget 0 and meets the page at budget 1, as it meets `− 0.687`; another digit and another
    sign fail. [M319]
    Why it matters for a score: a page that breaks the line after a sign reads as the gold reads; a break is a
    blank, and the blank of a sign still costs one when the gold has none."""
    shapes = (
        "<p>{s}<br>{n}</p>",
        "<p>{s}</p><p>{n}</p>",
        "<div>{s}</div><div>{n}</div>",
        "<ul><li>{s}</li><li>{n}</li></ul>",
    )

    def cell_reads(gold, page, k=0):
        return table_cells.table_cell(
            table_cells.TableCell(gold, {}, k), views.html(f"<table><tr><td>{page}</td></tr></table>")
        )[0]

    @given(st.sampled_from("−+±-–"), st.integers(1, 9999), st.booleans())
    def check(sign, n, decimal):
        num = f"{n}.5" if decimal else str(n)
        gold = f"{sign} {num}"
        for shape in shapes:
            page = shape.format(s=sign, n=num)
            if sign not in "-–":
                assert reads(gold, page), (gold, page)
                assert passes(text_claims.Order(gold, "x", 0), page + "<p>x</p>"), (gold, page)
                assert not reads(f"{sign}{num}", page), (gold, page)
                assert not reads(gold, shape.format(s=sign, n=f"{num}1")), (gold, page)
            assert cell_reads(gold, page), (gold, page)
            assert not cell_reads(f"{sign}{num}", page), (gold, page)
            assert cell_reads(f"{sign}{num}", page, 1), (gold, page)
            assert not cell_reads(gold, shape.format(s=sign, n=f"{num}1")), (gold, page)
            assert not cell_reads(gold, shape.format(s="±" if sign != "±" else "+", n=num)), (gold, page)

    check()
