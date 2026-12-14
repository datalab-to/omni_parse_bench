"""Relations of the figure family (`figure_text`, `min_alt_images`): text in a figure is found as
alt text or as page
text, only these tests read alt text, and the images that carry alt text are counted
(docs/scoring/figure_text.md,
min_alt_images.md)."""

import html as _html

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import markdown, views
from omni_parse_bench.scorers.unit_tests import figure, repeat, table_cells, text_claims

LETTERS = st.text("abcdefghij", min_size=4, max_size=8)
# Note: a text of two to four words and a number, so a wrong digit and a wrong letter are both drawn
PHRASE = st.tuples(st.lists(LETTERS, min_size=2, max_size=4), st.integers(10, 99999)).map(
    lambda t: " ".join(t[0]) + f" {t[1]}"
)
OTHER = st.text("klmnopqrstuvwxyz", min_size=4, max_size=8)


def alt(x: str) -> str:
    return f'<img alt="{_html.escape(x, quote=True)}">'


def ft(text: str, d: int = 0) -> figure.FigureText:
    return figure.FigureText(text_claims.Text(text, d))


def ft_ok(params, page) -> bool:
    return figure.figure_text(params, views.html(page))[0]


def present_ok(text: str, page: str) -> bool:
    return text_claims.found(text_claims.Text(text, 0), views.html(page))[0]


def wrong(text: str, k: int) -> str:
    """`text` with one character changed to another of its kind: a digit to another digit, a
    letter to another."""
    chars = [i for i, c in enumerate(text) if c.isalnum()]
    i = chars[k % len(chars)]
    c = text[i]
    new = str((int(c) + 1) % 10) if c.isdigit() else "abcdefghij"[("abcdefghij".index(c) + 1) % 10]
    return text[:i] + new + text[i + 1 :]


@relation(
    HOLDS,
    domain="random texts of 2 to 4 words and a number x written as alt text, as page text, as "
    "both, as a markdown image's alt, or in neither; with one digit or letter wrong",
)
@settings(max_examples=80)
@given(PHRASE, OTHER, st.integers(0, 50))
def test_figure_text_is_found_in_alt_or_page_text_and_not_when_wrong_or_missing(text, noise, k):
    """`figure_text` passes on the same text written as an image's alt text, as page text, in both,
    or as a markdown
    image's alt; it fails when the text is in neither, and when one digit or one letter of the text is wrong,
    wherever it is written. On a page with no alt text it gives `present`'s verdict. [M339]
    Why it matters for a score: a system that describes a figure in its alt text and one that writes
    the figure's
    text on the page are graded alike, and a misread figure is caught either way."""
    t = ft(text)
    pages = (
        f"<p>{noise}</p>{alt(text)}",
        f"<p>{noise}</p><p>{text}</p>",
        f"<p>{text}</p>{alt(text)}",
        markdown.to_html(f"{noise}\n\n![{text}](f.png)"),
    )
    for page in pages:
        assert ft_ok(t, page), page
    assert not ft_ok(t, f"<p>{noise}</p>{alt(noise)}")
    bad = wrong(text, k)
    assume(bad != text)
    for page in (f"<p>{noise}</p>{alt(bad)}", f"<p>{noise}</p><p>{bad}</p>"):
        assert not ft_ok(t, page), page
    for claim in (text, bad):
        for page in (f"<p>{noise}</p><p>{text}</p>", f"<p>{noise}</p><p>{bad}</p>", f"<p>{noise}</p>"):
            assert ft_ok(ft(claim), page) is present_ok(claim, page), (claim, page)


LATEX = st.sampled_from(
    [r"\alpha^2+\beta^2", r"x_1+y_1=z", r"\frac{a}{b}", "E=mc^2", r"\sigma\le 3", r"a\cdot b"]
)
NUMBER = st.integers(10, 99999).map(lambda n: f"{n}.5")


def contents(text: str, number: str, latex: str) -> dict[str, text_claims.Arg]:
    """One content of each kind `present` takes, as the builder makes it from its args."""
    from omni_parse_bench.scorers.unit_tests import tests as builders

    args = {
        "text": {"text": text, "max_diffs": 0},
        "exact_case": {"text": text, "max_diffs": 0, "exact_case": True},
        "number": {"number": number},
        "latex": {"latex": latex},
    }
    return {k: builders._present("m", {"content": a}, {}).content for k, a in args.items()}


def ft_arg(arg, page: str) -> bool:
    return figure.figure_text(figure.FigureText(arg), views.html(page))[0]


def present_arg(arg, page: str) -> bool:
    return text_claims.found(arg, views.html(page))[0]


def written(kind: str, text: str, number: str, latex: str) -> str:
    """What each kind of content is, as it is written in an output."""
    return {"text": text, "exact_case": text, "number": number, "latex": f"${latex}$"}[kind]


@relation(
    HOLDS,
    domain="random texts, numbers and LaTeX (as a text, a text with exact_case, a number, latex) x a "
    "page with no image alt that holds the content, a wrong one, another, or nothing",
)
@settings(max_examples=60)
@given(PHRASE, NUMBER, LATEX, OTHER, st.integers(0, 50))
def test_figure_text_is_presents_verdict_on_a_page_without_alt_for_every_kind_of_content(
    text, number, latex, noise, k
):
    """On a page with no image alt text, `figure_text` gives `present`'s verdict for every kind of
    content `present`
    takes: a text, a text with `exact_case`, a number and latex; on a page that holds it, on one
    that holds another
    reading, and on one that holds nothing of it. [M342]
    Why it matters for a score: a figure's text is graded by the rules of the same claim on the
    page, whatever the
    claim is made of; only where the text is written (an alt text or the page) differs."""
    cs = contents(text, number, latex)
    mis = (wrong(text, k), f"{number}1", r"\beta+\alpha=q")
    for kind, arg in cs.items():
        for page in (
            f"<p>{noise}</p><p>{written(kind, text, number, latex)}</p>",
            f"<p>{noise}</p><p>{written(kind, *mis)}</p>",
            f"<p>{noise}</p>",
            f"<p>{text.upper()}</p>",
        ):
            assert ft_arg(arg, page) is present_arg(arg, page), (kind, page)
        assert ft_arg(arg, f"<p>{noise}</p><p>{written(kind, text, number, latex)}</p>"), kind


@relation(
    HOLDS,
    domain="random texts, numbers and LaTeX (as a text, a text with exact_case, a number, latex) x a "
    "page whose only copy of the content is an image's alt text",
)
@settings(max_examples=60)
@given(PHRASE, NUMBER, LATEX, OTHER)
def test_content_only_in_an_alt_text_passes_figure_text_and_fails_present(text, number, latex, noise):
    """With the content written only as an image's alt text, `figure_text` passes and `present`
    fails, for a text, a
    text with `exact_case`, a number and latex (a LaTeX equation in the alt is read as the math it
    renders, as on the
    page); with the alt text replaced by another, `figure_text` fails too. [M343]
    Why it matters for a score: a figure's text in its description is credited by `figure_text`
    alone, in every kind
    of claim, and no other test is moved by it."""
    for kind, arg in contents(text, number, latex).items():
        page = f"<p>{noise}</p>{alt(written(kind, text, number, latex))}"
        assert ft_arg(arg, page), (kind, page)
        assert not present_arg(arg, page), (kind, page)
        assert not ft_arg(arg, f"<p>{noise}</p>{alt(noise)}"), kind


@relation(
    HOLDS,
    domain="random texts with letters of both cases x an exact_case claim, the text written as it is, in "
    "another case, as page text or as an alt text",
)
@settings(max_examples=60)
@given(PHRASE, OTHER)
def test_exact_case_fails_a_case_change_in_figure_text_as_in_present(text, noise):
    """With `exact_case`, the text written in another case (upper case, or with one letter changed
    to its other case)
    fails `figure_text` and `present`, as page text and as an alt text; written as it is, it passes
    `figure_text`
    wherever it is and `present` on the page; without `exact_case` the case change passes both. [M344]
    Why it matters for a score: a figure's text that a test says is case-bearing (a name, a unit) is
    not credited in
    another case, in an alt text any more than on the page."""
    exact, folded = contents(text, "1.5", "x")["exact_case"], contents(text, "1.5", "x")["text"]
    i = next(i for i, c in enumerate(text) if c.isalpha())
    changed = {text.upper(), text[:i] + text[i].upper() + text[i + 1 :]}
    for same in (f"<p>{noise}</p><p>{text}</p>", f"<p>{noise}</p>{alt(text)}"):
        assert ft_arg(exact, same)
    assert present_arg(exact, f"<p>{noise}</p><p>{text}</p>")
    for bad in changed:
        for page in (f"<p>{noise}</p><p>{bad}</p>", f"<p>{noise}</p>{alt(bad)}"):
            assert not ft_arg(exact, page), page
            assert ft_arg(folded, page), page
        assert not present_arg(exact, f"<p>{noise}</p><p>{bad}</p>")
        assert present_arg(folded, f"<p>{noise}</p><p>{bad}</p>")


@relation(
    HOLDS,
    domain="random texts x a page with an image whose alt holds other text, added or the text moved "
    "into it, read by present, absent, order, repeat and table_cell tests",
)
@settings(max_examples=60)
@given(PHRASE, PHRASE)
def test_text_moved_into_alt_changes_no_other_test(a, b):
    """Adding an image whose alt text is `b` to a page changes no verdict of a `present`, `present`
    with `absent`,
    `order`, `repeat` or `table_cell` test, whatever its claim: they do not read alt text. Text that
    is only in an
    alt text is not found by `present` and `order` and `repeat` (a claim of it fails, as it did
    before), and an
    `absent` test of it passes, while `figure_text` finds it. [M340]
    Why it matters for a score: only `figure_text` credits a figure's alt text, so the headline
    scores are the same
    whether a system describes its images or not."""
    assume(a != b)
    table = f"<table><tr><td>{a}</td><td>x</td></tr></table>"
    claims = [
        lambda p: text_claims.found(text_claims.Text(a, 0), views.html(p))[0],
        lambda p: text_claims.found(text_claims.Text(b, 0), views.html(p))[0],
        lambda p: text_claims.absent(text_claims.Present(text_claims.Text(b, 0), absent=True), views.html(p))[
            0
        ],
        lambda p: text_claims.order(text_claims.Order(a, b, 0), views.html(p))[0],
        lambda p: repeat.repeat(repeat.Repeat(text_claims.Text(a, 0), 1), views.html(p))[0],
        lambda p: repeat.repeat(repeat.Repeat(text_claims.Text(b, 0), 1), views.html(p))[0],
        lambda p: table_cells.table_cell(table_cells.TableCell(a, {}, 0), views.html(p))[0],
    ]
    for page in (f"<p>{a}</p>", table, f"<p>{a}</p><p>{b}</p>"):
        with_alt = page + alt(b)
        for claim in claims:
            assert claim(page) is claim(with_alt), (page, with_alt)
    only_alt = f"<p>{a}</p>{alt(b)}"
    assert not claims[1](only_alt) and not claims[3](only_alt) and not claims[5](only_alt)
    assert claims[2](only_alt)
    assert ft_ok(ft(b), only_alt) and ft_ok(ft(a), only_alt)


@relation(
    HOLDS,
    domain="0 to 6 images with alt text and 0 to 4 with a blank or white-space alt or none, a "
    "markdown image or not, x a minimum of 1 to 7",
)
@given(
    st.integers(0, 6),
    st.integers(0, 4),
    st.integers(1, 7),
    st.booleans(),
    st.sampled_from(["", " ", "  \n "]),
)
def test_min_alt_images_counts_the_images_that_carry_alt_text(n, blank, minimum, markdown_image, empty):
    """`min_alt_images` counts the images with alt text that is not blank: it passes exactly when
    there are at least
    `min` of them; adding an image with alt text adds one to the count and so never turns a pass into a fail;
    images with an empty, white-space or missing alt count for nothing; and removing images from a
    passing page
    until fewer than `min` are left fails. [M341]
    Why it matters for a score: a system is credited for the figures it describes, not for the image tags it
    writes, and dropping a described figure is caught at the threshold."""

    def page(count: int) -> str:
        described = "".join(f'<img alt="figure {i}">' for i in range(count))
        return described + "".join(f'<img alt="{empty}">' if i % 2 else "<img>" for i in range(blank))

    t = figure.MinAltImages(minimum)
    run = lambda p: figure.min_alt_images(t, views.html(p))[0]
    assert figure.alt_images(views.html(page(n))) == n
    assert run(page(n)) is (n >= minimum)
    assert figure.alt_images(views.html(page(n) + alt("one more"))) == n + 1
    assert not run(page(n) + alt("one more")) or n + 1 >= minimum
    if run(page(n)):
        assert run(page(n) + alt("one more"))
        assert not run(page(minimum - 1))
    if markdown_image:
        md = markdown.to_html("\n\n".join(f"![figure {i}](f.png)" for i in range(n)) or "text")
        assert figure.alt_images(views.html(md)) == n
