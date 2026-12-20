"""Markdown-to-HTML conversion contract (A2, D2; reader.md: held spans and markdown emphasis)."""

import re

import pytest
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.harness import markdown
from omni_parse_bench.math import mathspans
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims

_RENDERED = ("<strong>", "<h1>", "<ul>", "<li>", "<pre>", "<em>")
_BEFORE = ["", "intro\n", "intro\n\n"]
_INSIDE = ["x", "\n\n**in**\n\n", "**in**", "\n\n    indented\n\n", "\n\n# head\n\n", "a\n\n- b\n\n"]
_AFTER = [
    ("", False),
    ("\n**out**", False),
    ("\n\n**out**", True),
    ("\n# out", False),
    ("\n\n# out", True),
    ("\n- out", False),
    ("\n\n- out", True),
]


@pytest.mark.parametrize("after", range(len(_AFTER)))
@pytest.mark.parametrize("inside", range(len(_INSIDE)))
@pytest.mark.parametrize("before", range(len(_BEFORE)))
def test_a_table_is_one_html_block_and_its_inside_is_html(before, inside, after):
    tail, rendered = _AFTER[after]
    cell = _INSIDE[inside]
    page = f"{_BEFORE[before]}<table><tr><td>{cell}</td></tr></table>{tail}"
    html = markdown.to_html(page)
    head, _, rest = html.partition("<table>")
    table, _, after_table = rest.partition("</table>")
    assert table == f"<tr><td>{cell}</td></tr>", page
    assert any(tag in after_table for tag in _RENDERED) is rendered, (page, html)
    assert not any(tag in head for tag in ("<strong>", "<h1>", "<ul>")), (page, html)


def test_unclosed_fence_is_not_code():
    h = markdown.to_html("```markdown\n# Title\n\nBody text\n")
    assert "<h1>" in h and "<pre>" not in h


def test_front_matter_is_dropped():
    assert "primary_language" not in markdown.to_html("---\nprimary_language: en\n---\n\nReal text\n")


def test_raw_table_survives_blank_lines_and_indentation():
    h = markdown.to_html("<table>\n  <tr><td>a</td></tr>\n\n    <tr><td>b</td></tr>\n</table>\n")
    assert h.count("<td>") == 2


def test_a_markdown_list_marker_is_the_marker_of_a_list_never_text():
    ordered = markdown.to_html("29. Valstybinių švenčių\n")
    assert '<ol start="29">' in ordered and "<li>Valstybinių švenčių</li>" in ordered
    assert "29." not in views.text(ordered)
    bullet = markdown.to_html("- Hoces probati jedan?\n")
    assert "<ul>" in bullet and "- " not in views.text(bullet)


@pytest.mark.parametrize("line", ["-", "*", "+"])
def test_a_marker_alone_on_its_line_is_an_empty_item_never_text(line):
    html = markdown.to_html(f"Revenue\n\n{line}\n\n12\n")
    assert "<li></li>" in html
    assert views.text(html).split() == ["Revenue", "12"]


@pytest.mark.parametrize(
    "md, tag",
    [
        ("a\n\n---\n\nb\n", "<hr"),
        ("a\n\n***\n\nb\n", "<hr"),
        ("- item\n", "<ul>"),
        ("Title\n---\n", "<h2>Title"),
    ],
)
def test_rules_items_and_underlined_headings_keep_their_reading(md, tag):
    assert tag in markdown.to_html(md)


def test_math_braces_survive_conversion():
    assert r"$\{x\}_1$" in markdown.to_html(r"Intro $\{x\}_1$ end")


@pytest.mark.parametrize(
    "row, cells",
    [
        ("| Net | ($26.9) | $2.5 | ($27.8) |", ["Net", "($26.9)", "$2.5", "($27.8)"]),
        ("| Total | **$24,468** | **$1,200** |", ["Total", "$24,468", "$1,200"]),
        ("| $x_1$ | $y$ |", ["$x_1$", "$y$"]),
        ("| Loss | $f = (f_i)|_{|\\mathcal{B}|}$ |", ["Loss", "$f = (f_i)|_{|\\mathcal{B}|}$"]),
        ("| $5 | x_1 | US$6 |", ["$5", "x_1", "US$6"]),
    ],
)
def test_dollar_amounts_in_a_pipe_table_stay_in_their_cells(row, cells):
    h = markdown.to_html(f"| a | b | c | d |\n|---|---|---|---|\n{row}\n")
    got = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td>(.*?)</td>", h, re.S)]
    assert [c for c in got if c] == cells


def test_math_spanning_held_display_math_releases_both():
    h = markdown.to_html(r"$,$$\lambda$$\text{lambda}$, $n$$\text{lambda}$")
    assert "OPBHOLD" not in h and r"$$\lambda$$" in h
    chain.fold_text(views.text(h))


@pytest.mark.parametrize(
    ("open_ch", "close_ch", "open_ent", "close_ent"),
    [
        ("\ue000", "\ue001", "&#xe000;", "&#xe001;"),
        ("\U0001039f", "\U000103d0", "&#x1039f;", "&#x103d0;"),
    ],
)
@pytest.mark.parametrize("n", [0, 5])
def test_hold_markers_are_unforgeable_and_real_chars_kept(open_ch, close_ch, open_ent, close_ent, n):
    assert not hasattr(views, "HOLD_OPEN") and not hasattr(views, "HOLD_OPEN_P")
    lit = f"{open_ch}{n}{close_ch}"
    assert lit in markdown.to_html(f"$a$ $b{lit}$")
    assert lit in views.text(f"<p>$a$ $b{lit}$</p>")
    ent = f"{open_ent}{n}{close_ent}"
    assert ent in markdown.to_html(f"$a$ $b{ent}$")
    assert lit in views.text(markdown.to_html(f"$a$ $b{ent}$"))
    assert lit in views.text(f"<p>$a$ $b{ent}$</p>")
    assert lit in views.text(markdown.to_html(f"$a$ {ent}"))
    assert lit in mathspans.dense(f"\\text{{a}} {lit}")


def test_math_with_a_pipe_outside_a_table_is_held_whole():
    assert "$3 - 2|x| < 2$" in markdown.to_html("The set $3 - 2|x| < 2$ is open\n")
    block = "$$\n\\text{O} \\\\\n| \\quad | \\\\\n$$"
    assert block in markdown.to_html(f"Before\n\n{block}\n\nAfter\n")


def test_a_rule_opening_the_page_is_not_front_matter():
    v = views.text(markdown.to_html("---\n\nIntro paragraph.\n\nSecond paragraph.\n\n---\n\n3\n"))
    assert "Intro paragraph." in v and "Second paragraph." in v


@pytest.mark.parametrize(
    "md, kept",
    [
        (
            "Text\n\n```python\ndef __init__(self, *args):\n    x = a*b*c\n# a comment\n```\n\nAfter\n",
            "def __init__(self, *args):\n    x = a*b*c\n# a comment",
        ),
        ("```\ncode *x*\n```\n\nmore text\n", "code *x*"),
        ("```markdown\n# Title\n\n```python\nx = a*b\n```\n\nEnd\n```", "x = a*b"),
    ],
)
def test_a_fenced_listing_in_the_page_stays_code(md, kept):
    assert kept in views.text(markdown.to_html(md))


def test_a_fence_around_the_page_is_removed():
    h = markdown.to_html("```markdown\n# Title\n\nBody\n```")
    assert "<h1>" in h and "<pre>" not in h


@pytest.mark.parametrize(
    "md, text",
    [
        (r"Revenue \$5 and costs \$6 here", "Revenue $5 and costs $6 here"),
        ("| a | b |\n|---|---|\n| \\$5 | \\$6 |", "$5"),
    ],
)
def test_an_escaped_dollar_is_a_price(md, text):
    v = views.text(markdown.to_html(md))
    assert text in v and "\\" not in v


def test_an_address_in_brackets_is_text():
    line = "Sherry Tenison <tw@example.com>"
    assert line in views.text(markdown.to_html(line))


def test_no_escape_is_left_inside_a_raw_html_block():
    assert "\\" not in views.text(markdown.to_html("<p>\n29. Item one\n- dash item\n</p>\n"))


def test_a_reference_list_is_text():
    assert "[1]: https://doi.org/10.1000/xyz" in views.text(
        markdown.to_html("References\n\n[1]: https://doi.org/10.1000/xyz\n\nEnd.")
    )


def test_a_trailing_underscore_before_a_bullet_blank_passes_as_markdown_and_as_html():
    md = markdown.to_html("lorem _\n\n• ____\n")
    html = "<p>lorem _</p><p>• ____</p>"
    for page in (md, html):
        with witness_check(locals()):
            assert text_claims.found(schema.Text("lorem _", 0), views.html(page))[0], page
