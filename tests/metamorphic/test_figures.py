"""Figure text and alt-text laws (`figure_text.md`, `alt_text.md`): text in a figure is found in alt
text or page text, `<p class="img-text">` is unread by repeat guards, equations in alt text read as
captions, and `alt_text` counts only images with visible alt descriptions."""

import html as _html

from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from metamorphic.common import passes
from omni_parse_bench.harness import markdown
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import figure, no_excess, repeat, schema, table_cells, text_claims
from omni_parse_bench.scorers.unit_tests import tests as builders

LETTERS = st.text("abcdefghij", min_size=4, max_size=8)
PHRASE = st.tuples(st.lists(LETTERS, min_size=2, max_size=4), st.integers(10, 99999)).map(
    lambda t: " ".join(t[0]) + f" {t[1]}"
)
OTHER = st.text("klmnopqrstuvwxyz", min_size=4, max_size=8)


def alt(x: str) -> str:
    return f'<img alt="{_html.escape(x, quote=True)}">'


def ft(text: str, d: int = 0) -> figure.FigureText:
    return figure.FigureText(schema.Text(text, d))


def ft_ok(params, page) -> bool:
    return figure.figure_text(params, views.html(page))[0]


def present_ok(text: str, page: str) -> bool:
    return text_claims.found(schema.Text(text, 0), views.html(page))[0]


def wrong(text: str, k: int) -> str:
    """`text` with one character changed to another of its kind: a digit to another digit, a
    letter to another."""
    chars = [i for i, c in enumerate(text) if c.isalnum()]
    i = chars[k % len(chars)]
    c = text[i]
    new = str((int(c) + 1) % 10) if c.isdigit() else "abcdefghij"[("abcdefghij".index(c) + 1) % 10]
    return text[:i] + new + text[i + 1 :]


@settings(max_examples=80)
@given(PHRASE, OTHER, st.integers(0, 50))
def test_figure_text_is_found_in_alt_or_page_text_and_not_when_wrong_or_missing(text, noise, k):
    """`figure_text` passes on the same text written as an image's alt text, as page text, in both,
    or as a markdown image's alt; it fails when the text is in neither, and when one digit or one letter
    of the text is wrong."""
    t = ft(text)
    pages = (
        f"<p>{noise}</p>{alt(text)}",
        f"<p>{noise}</p><p>{text}</p>",
        f"<p>{text}</p>{alt(text)}",
        markdown.to_html(f"{noise}\n\n![{text}](f.png)"),
    )
    for page in pages:
        with witness_check(locals()):
            assert ft_ok(t, page), page
    assert not ft_ok(t, f"<p>{noise}</p>{alt(noise)}")
    bad = wrong(text, k)
    assume(bad != text)
    for page in (f"<p>{noise}</p>{alt(bad)}", f"<p>{noise}</p><p>{bad}</p>"):
        with witness_check(locals()):
            assert not ft_ok(t, page), page
    for claim in (text, bad):
        for page in (f"<p>{noise}</p><p>{text}</p>", f"<p>{noise}</p><p>{bad}</p>", f"<p>{noise}</p>"):
            with witness_check(locals()):
                assert ft_ok(ft(claim), page) is present_ok(claim, page), (claim, page)


LATEX = st.sampled_from(
    [r"\alpha^2+\beta^2", r"x_1+y_1=z", r"\frac{a}{b}", "E=mc^2", r"\sigma\le 3", r"a\cdot b"]
)
NUMBER = st.integers(10, 99999).map(lambda n: f"{n}.5")


def contents(text: str, number: str, latex: str) -> dict[str, schema.Arg]:
    """One content of each kind `present` takes, as the builder makes it from its args."""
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


@settings(max_examples=60)
@given(PHRASE, NUMBER, LATEX, OTHER, st.integers(0, 50))
def test_figure_text_is_presents_verdict_on_a_page_without_alt_for_every_kind_of_content(
    text, number, latex, noise, k
):
    """On a page with no image alt text, `figure_text` gives `present`'s verdict for every kind of
    content `present` takes: text, `exact_case`, number, and latex."""
    cs = contents(text, number, latex)
    mis = (wrong(text, k), f"{number}1", r"\beta+\alpha=q")
    for kind, arg in cs.items():
        for page in (
            f"<p>{noise}</p><p>{written(kind, text, number, latex)}</p>",
            f"<p>{noise}</p><p>{written(kind, *mis)}</p>",
            f"<p>{noise}</p>",
            f"<p>{text.upper()}</p>",
        ):
            with witness_check(locals()):
                assert ft_arg(arg, page) is present_arg(arg, page), (kind, page)
        with witness_check(locals()):
            assert ft_arg(arg, f"<p>{noise}</p><p>{written(kind, text, number, latex)}</p>"), kind


@settings(max_examples=60)
@given(PHRASE, NUMBER, LATEX, OTHER)
def test_content_only_in_an_alt_text_passes_figure_text_and_fails_present(text, number, latex, noise):
    """With the content written only as an image's alt text, `figure_text` passes and `present` fails,
    for text, `exact_case`, number, and latex."""
    for kind, arg in contents(text, number, latex).items():
        page = f"<p>{noise}</p>{alt(written(kind, text, number, latex))}"
        with witness_check(locals()):
            assert ft_arg(arg, page), (kind, page)
        with witness_check(locals()):
            assert not present_arg(arg, page), (kind, page)
        with witness_check(locals()):
            assert not ft_arg(arg, f"<p>{noise}</p>{alt(noise)}"), kind


@settings(max_examples=60)
@given(PHRASE, OTHER)
def test_exact_case_fails_a_case_change_in_figure_text_as_in_present(text, noise):
    """With `exact_case`, the text written in another case fails `figure_text` and `present`, as page
    text and as an alt text."""
    exact, folded = contents(text, "1.5", "x")["exact_case"], contents(text, "1.5", "x")["text"]
    i = next(i for i, c in enumerate(text) if c.isalpha())
    changed = {text.upper(), text[:i] + text[i].upper() + text[i + 1 :]}
    for same in (f"<p>{noise}</p><p>{text}</p>", f"<p>{noise}</p>{alt(text)}"):
        with witness_check(locals()):
            assert ft_arg(exact, same)
    assert present_arg(exact, f"<p>{noise}</p><p>{text}</p>")
    for bad in changed:
        for page in (f"<p>{noise}</p><p>{bad}</p>", f"<p>{noise}</p>{alt(bad)}"):
            with witness_check(locals()):
                assert not ft_arg(exact, page), page
            with witness_check(locals()):
                assert ft_arg(folded, page), page
        with witness_check(locals()):
            assert not present_arg(exact, f"<p>{noise}</p><p>{bad}</p>")
        with witness_check(locals()):
            assert present_arg(folded, f"<p>{noise}</p><p>{bad}</p>")


@settings(max_examples=60)
@given(PHRASE, PHRASE)
def test_text_moved_into_alt_changes_no_other_test(a, b):
    """Adding an image whose alt text is `b` to a page changes no verdict of a `present`, `absent`,
    `order`, `repeat`, or `table_cell` test."""
    assume(a != b)
    b_absent = schema.Absent(schema.Text(b, 0))
    assume(text_claims.absent(b_absent, views.html(f"<p>{a}</p>"))[0])
    table = f"<table><tr><td>{a}</td><td>x</td></tr></table>"
    claims = [
        lambda p: text_claims.found(schema.Text(a, 0), views.html(p))[0],
        lambda p: text_claims.found(schema.Text(b, 0), views.html(p))[0],
        lambda p: text_claims.absent(schema.Absent(schema.Text(b, 0)), views.html(p))[0],
        lambda p: text_claims.order(text_claims.Order(a, b, 0), views.html(p))[0],
        lambda p: repeat.repeat(repeat.Repeat(schema.Text(a, 0), 1), views.html(p))[0],
        lambda p: repeat.repeat(repeat.Repeat(schema.Text(b, 0), 1), views.html(p))[0],
        lambda p: table_cells.table_cell(table_cells.TableCell(a, {}, 0), views.html(p))[0],
    ]
    for page in (f"<p>{a}</p>", table, f"<p>{a}</p><p>{b}</p>"):
        with_alt = page + alt(b)
        for claim in claims:
            with witness_check(locals()):
                assert claim(page) is claim(with_alt), (page, with_alt)
    only_alt = f"<p>{a}</p>{alt(b)}"
    assert not claims[1](only_alt) and not claims[3](only_alt) and not claims[5](only_alt)
    assert claims[2](only_alt)
    assert ft_ok(ft(b), only_alt) and ft_ok(ft(a), only_alt)


@given(
    st.integers(0, 6),
    st.integers(0, 4),
    st.booleans(),
    st.sampled_from(["", " ", "  \n "]),
)
def test_alt_text_passes_exactly_when_every_image_carries_alt_text(n, blank, markdown_image, empty):
    """`alt_text` passes exactly when no image has a blank alt (empty, white-space, or missing)."""

    def page(count: int, bad: int) -> str:
        described = "".join(f'<img alt="figure {i}">' for i in range(count))
        return described + "".join(f'<img alt="{empty}">' if i % 2 else "<img>" for i in range(bad))

    run = lambda p: figure.alt_text(figure.AltText(), views.html(p))[0]
    assert run(page(n, blank)) is (blank == 0)
    assert figure.alt_images(views.html(page(n, blank))) == n
    assert run(page(n, blank) + alt("one more")) is (blank == 0)
    assert not run(page(n, blank) + "<img>")
    assert run(page(n, 0) + alt("one more"))
    if markdown_image:
        md = markdown.to_html("\n\n".join(f"![figure {i}](f.png)" for i in range(n)) or "text")
        assert figure.alt_images(views.html(md)) == n
        assert run(md)
        lines = [*(f"![figure {i}](f.png)" for i in range(n)), "![](f.png)"]
        assert not run(markdown.to_html("\n\n".join(lines)))
        assert run("![](f.png)")


RUN = 16
WORDS = [f"w{i}" for i in range(120)]
WHERE = st.sampled_from(["p.img-text", "figure", "div.img-text", "p.img-text caption", "both"])


def region(where: str, text: str) -> str:
    """`text` written where the repeat guard does not read it."""
    return {
        "p.img-text": f'<p class="img-text">{text}</p>',
        "figure": f"<figure><p>{text}</p></figure>",
        "div.img-text": f'<div class="img-text">{text}</div>',
        "p.img-text caption": f'<p class="figure img-text caption">{text}</p>',
        "both": f'<figure><p class="img-text">{text}</p></figure>',
    }[where]


@st.composite
def a_page(draw):
    n = draw(st.integers(RUN, 80))
    cuts = sorted(set(draw(st.lists(st.integers(1, n - 1), max_size=3))))
    edges = [0, *cuts, n]
    return WORDS[:n], [" ".join(WORDS[a:b]) for a, b in zip(edges, edges[1:], strict=False)]


@given(a_page(), st.integers(RUN, 80), WHERE, st.integers(1, 3))
def test_a_passage_written_again_only_in_figure_text_is_no_repeat(page, k, where, copies):
    """An output that writes the page as printed passes `no_excess_repeats`, and still passes when a
    passage is written again only inside `<p class="img-text">` or `<figure>`."""
    words, bs = page
    out = "".join(f"<p>{b}</p>" for b in bs)
    assert passes(no_excess.NoExcessRepeats(" ".join(words), RUN), out)
    extra = " ".join(words[: min(k, len(words))])
    assert passes(no_excess.NoExcessRepeats(" ".join(words), RUN), out + region(where, extra) * copies), (
        where,
        copies,
    )


@given(a_page(), st.integers(RUN, 80), WHERE, st.sampled_from(["p", "li", "td"]), st.integers(1, 3))
def test_a_passage_written_again_in_the_body_still_fails_beside_figure_text(page, k, where, body, copies):
    """A passage written again in a body paragraph, list item, or table cell fails `no_excess_repeats`,
    whether or not it also appears in `<p class="img-text">` or `<figure>`."""
    words, bs = page
    out = "".join(f"<p>{b}</p>" for b in bs)
    extra = " ".join(words[: min(k, len(words))])
    dup = {
        "p": f"<p>{extra}</p>",
        "li": f"<ul><li>{extra}</li></ul>",
        "td": f"<table><tr><td>{extra}</td></tr></table>",
    }[body]
    gold = no_excess.NoExcessRepeats(" ".join(words), RUN)
    assert not passes(gold, out + dup)
    assert not passes(gold, out + region(where, extra) * copies + dup), (where, body)


@given(
    st.sampled_from(
        [
            "\u200b",
            "\u034f",
            "\u2060",
            "\ufeff",
            "\u00ad",
            "\u3164",
            " \u200b ",
            "\u180b\u200b"[1:],
            "\ufe00",
            "\U000e0001",
            "\u17b4",
            " ",
            "\u0332",
            "\u0333",
            "\u0335",
            "\u0336",
            "\u0640",
            "\ue000",
            "\ufff9",
        ]
    ),
    st.sampled_from(["img", "md", "code", "pre"]),
)
@example(blank="\u0332", wrapper="img")
@example(blank="\u0333", wrapper="img")
@example(blank="\u0335", wrapper="img")
@example(blank="\u0336", wrapper="img")
@example(blank="\u0640", wrapper="img")
@example(blank="\ue000", wrapper="img")
@example(blank="\ufff9", wrapper="img")
def test_an_alt_that_draws_nothing_and_markdown_image_syntax_in_text_count_for_no_image(blank, wrapper):
    """`alt_text` counts an image only when its alt text has content that draws (an alt of
    zero-width, combining-stroke, tatweel, PUA, or other ignorable characters has none), and never counts
    markdown image syntax written in html text, in `<code>`, or in `<pre>`."""

    def n(html):
        return figure.alt_images(views.html(html))

    assert n(f'<img alt="{blank}">') == 0 and n(f"<p>![{blank}](x.png)</p>") == 0
    assert n('<img alt="a chart">') == 1 and n("<p>![a chart](x.png)</p>") == 0
    assert n("<code>![a chart](x.png)</code>") == 0 and n("<pre>![a chart](x.png)</pre>") == 0
    if wrapper == "img":
        assert n(f'<img alt="{blank}"><img alt="a chart">') == 1


@given(st.sampled_from([(r"\sqrt{2}", "√2", "√3"), ("x^2", "x²", "x³"), (r"\sqrt{9}", "√9", "√8")]))
def test_an_equation_in_alt_text_is_read_as_one_in_a_caption(pair):
    """`figure_text` of an equation finds it in an image's alt text exactly when it finds it in a
    caption or the page's text, and does not find another equation."""
    tex, same, other = pair
    ft_fn = lambda t, page: figure.figure_text(figure.FigureText(schema.Latex(tex)), views.html(page))[0]
    for t, verdict in ((same, True), (other, False)):
        with witness_check(locals()):
            assert (
                ft_fn(t, f'<img alt="{t}">')
                is ft_fn(t, f"<figure><img><figcaption>{t}</figcaption></figure>")
                is ft_fn(t, f"<p>{t}</p>")
                is verdict
            )
