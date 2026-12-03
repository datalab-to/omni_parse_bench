"""markdown.to_html, views.text and normalize.fold: the rules each module's docstring lists."""
from __future__ import annotations

import re

import pytest

from omni_parse_bench.reading import markdown, normalize, views


from omni_parse_bench.scorers.unit_tests import table_cells
from omni_parse_bench.scorers.unit_tests import text_claims
def test_unclosed_fence_is_not_a_code_block():
    h = markdown.to_html("```markdown\n# Title\n\nBody text\n")
    assert "<h1>" in h and "<pre>" not in h


def test_front_matter_is_dropped():
    assert "primary_language" not in markdown.to_html("---\nprimary_language: en\n---\n\nReal text\n")


def test_raw_table_survives_blank_lines_and_indentation():
    h = markdown.to_html("<table>\n  <tr><td>a</td></tr>\n\n    <tr><td>b</td></tr>\n</table>\n")
    assert h.count("<td>") == 2


def test_list_markers_stay_in_the_text():
    assert "29." in views.text(markdown.to_html("29. Valstybinių švenčių\n"))
    assert "- Hoces" in views.text(markdown.to_html("- Hoces probati jedan?\n"))


@pytest.mark.parametrize("line", ["-", "*", "+"])
def test_a_marker_alone_on_its_line_stays_in_the_text(line):
    assert views.text(markdown.to_html(f"Revenue\n\n{line}\n\n12\n")).split() == ["Revenue", line, "12"]


@pytest.mark.parametrize("md, tag", [("a\n\n---\n\nb\n", "<hr"), ("a\n\n***\n\nb\n", "<hr"),
                                     ("- item\n", "<p>- item"), ("Title\n---\n", "<h2>Title")])
def test_rules_items_and_underlined_headings_keep_their_reading(md, tag):
    assert tag in markdown.to_html(md)


def test_math_braces_survive_conversion():
    assert r"$\{x\}_1$" in markdown.to_html(r"Intro $\{x\}_1$ end")


@pytest.mark.parametrize("row, cells", [
    ("| Net | ($26.9) | $2.5 | ($27.8) |", ["Net", "($26.9)", "$2.5", "($27.8)"]),
    ("| Total | **$24,468** | **$1,200** |", ["Total", "$24,468", "$1,200"]),
    ("| $x_1$ | $y$ |", ["$x_1$", "$y$"]),
    ("| Loss | $f = (f_i)|_{|\\mathcal{B}|}$ |", ["Loss", "$f = (f_i)|_{|\\mathcal{B}|}$"]),
    ("| $5 | x_1 | US$6 |", ["$5", "x_1", "US$6"]),
])
def test_dollar_amounts_in_a_pipe_table_stay_in_their_cells(row, cells):
    h = markdown.to_html(f"| a | b | c | d |\n|---|---|---|---|\n{row}\n")
    got = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td>(.*?)</td>", h, re.S)]
    assert [c for c in got if c] == cells


def test_math_spanning_held_display_math_releases_both():
    h = markdown.to_html(r"$,$$\lambda$$\text{lambda}$, $n$$\text{lambda}$")
    assert views.HOLD_OPEN not in h and r"$$\lambda$$" in h
    normalize.fold(views.text(h))


@pytest.mark.parametrize("n", [0, 5])
def test_markers_the_page_wrote_are_dropped_not_released(n):
    s = f"$a$ $b{views.HOLD_OPEN}{n}{views.HOLD_CLOSE}$"
    assert normalize.fold(views.text(markdown.to_html(s))) == f"a b{n}"
    assert normalize.fold(f"$\\text{{a}} {views.HOLD_OPEN}{n}{views.HOLD_CLOSE}$") == f"a {n}"


def test_math_with_a_pipe_outside_a_table_is_held_whole():
    assert "$3 - 2|x| < 2$" in markdown.to_html("The set $3 - 2|x| < 2$ is open\n")
    block = "$$\n\\text{O} \\\\\n| \\quad | \\\\\n$$"
    assert block in markdown.to_html(f"Before\n\n{block}\n\nAfter\n")


def test_math_element_reads_as_text():
    assert "$Q(1)^2$" in views.text("<p>Let <math>Q(1)^2</math> hold</p>")


def test_form_value_reads_as_text():
    assert "ZQX184001TOKEN" in views.text('<input type="text" value="ZQX184001TOKEN"/>')


def test_controls_read_as_ballot_boxes():
    v = views.text('<input type="checkbox"/> CDI <input type="checkbox" checked/> CDD')
    assert views.UNCHECKED in v and views.CHECKED in v


def test_every_checked_glyph_folds_to_the_checked_box_and_every_unchecked_one_to_the_unchecked():
    from omni_parse_bench.reading.normalize import boxes
    # Hunter 2026-12-02 checkbox rules: the complete lists. After a label, so that a ■ ◼ ● is no list bullet.
    for g in "☑☒■◼▣✓✔✗✘✕✖☓❌✅🗹⬛●◉":
        assert boxes(f"Q {g} Yes") == "Q ☒ Yes", g
    for g in "☐□◻❏▢⬜❑❒▫◽⬚🔲○◯":
        assert boxes(f"Q {g} No") == "Q ☐ No", g


def test_a_tick_and_a_cross_stay_apart_in_the_text_reading_only():
    from omni_parse_bench.reading.normalize import boxes
    assert boxes("✓ ✔ ✅ ✗ ✘ ❌ ☑ ☒", marked=True) == "✓ ✓ ✓ ✗ ✗ ✗ ☒ ☒"    # Hunter 2026-12-02 checkbox rules
    assert boxes("✓ ✗", marked=False) == "☒ ☒"


def test_a_square_or_circle_that_opens_a_line_with_text_is_a_bullet_unless_the_line_holds_another_box():
    from omni_parse_bench.reading.normalize import boxes
    assert boxes("■ Optional filters") == "• Optional filters"
    assert boxes("■Optional filters") == "•Optional filters"
    assert boxes("a\n◼ one\n● two", line_start=True) == "a\n• one\n• two"
    assert boxes("■ Yes ☐ No") == "☒ Yes ☐ No"
    assert boxes("■") == "☒" and boxes("● ") == "☒ "
    assert boxes("Q ■ Yes") == "Q ☒ Yes"
    assert boxes("■ Yes", line_start=False) == "☒ Yes"


def test_image_alt_is_text():
    assert "Figure 13: caption" in views.text('<img src="x.png" alt="Figure 13: caption"/>')


def test_doctype_is_not_text():
    assert views.text("<!DOCTYPE html>\n<html><body><p>6</p></body></html>").strip().startswith("6")


def test_less_than_sign_is_not_a_tag():
    assert "0.05" in views.text("<p>P < 0.05 and the rest of the page</p>")


def test_a_less_than_sign_before_a_letter_does_not_swallow_the_blocks_after_it():
    html = "<p>p <q</p><p>Total due</p><p>r> s</p>"
    assert views.text(html).split() == ["p", "<q", "Total", "due", "r>", "s"]
    assert text_claims.found(text_claims.Text("Total due", 0), views.html(html))[0]


def test_a_comment_leaves_no_space():
    assert views.text("<p>12<!-- a note -->5</p>").strip() == "125"
    assert text_claims.found(text_claims.Number("125"), views.html("<p>12<!-- -->5</p>"))[0]


@pytest.mark.parametrize("html", [
    "<p>Total<o:p></o:p> due</p>",
    "<p><w:sdt>Total</w:sdt> due<o:p/></p>",
])
def test_a_namespaced_tag_is_dropped_like_any_tag(html):
    assert views.text(html).split() == ["Total", "due"]


@pytest.mark.parametrize("html", [
    '<p><a title="x>y">Total</a> due</p>',
    "<p><span title='a>b' class=\"c\">Total</span> due</p>",
])
def test_a_greater_than_sign_in_a_quoted_attribute_does_not_end_the_tag(html):
    assert views.text(html).split() == ["Total", "due"]


def test_seen_view_leaves_out_image_alt_text():
    v = views.html('<p>A caption</p><img src="x.png" alt="a chart of sales"/>')
    # alt_text_out (design 2, decision 4): the text view leaves out alt text, so it is in neither view
    assert "a chart of sales" not in v.text and "a chart of sales" not in v.seen and "A caption" in v.seen


@pytest.mark.parametrize("a, b", [
    ("Ethnic & Racial", "ethnic &amp; racial"),
    ("PAGE 1 — café", "page 1 - café"),
    ("match。", "match."),
    ("\u21e8 Post-deal", "\u21d2 post-deal"),
    ("As much as I always could........ 0", "as much as i always could 0"),
    (r"$c_{\text{MC}}$ (g L$^{-1}$)", "cmc (g l-1)"),
    ("the Mann-Whitney $U$ test", "the Mann-Whitney U test"),
    (r"into $\mathrm { Q }$ systems", "into Q systems"),
    (r"at $x _ { k } ( t _ { 0 } )$ we", "at xk(t0) we"),
    ("the develop-\ners of", "the developers of"),
    ("the effi- cient detector", "the efficient detector"),
    (r"$$2 . 5 5 \pm 0 . 5 1$$", "2.55±0.51"),
    ("$$4 0$$ patients", "40 patients"),
    ("the develop\u2010\ners of", "the developers of"),
    (r"$x\ y$", "x y"),
    (r"$$\mathrm{mg} \ \mathrm{kg}$$", "mg kg"),
    (r"$\operatorname{arg\,max} x$", "arg max x"),
    (r"$\text{a {b} c}$", "a b c"),
    ("\u2018\u2018quoted\u2019\u2019", '"quoted"'),
    ("Cuo\u00b4 and Mu\u00a8ller", "Cu\u00f3 and M\u00fcller"),
    ("it\u00b4s", "it's"),
    ("re\ua78c anmatoom", "re' anmatoom"),
    ("Re\ua78b anmatoom", "re' anmatoom"),
    ("/\u02c8m\u026an\u026at/", "/'m\u026an\u026at/"),
    ("<math>T = 20.3, p &lt; 0.0001</math>", "T = 20.3, p < 0.0001"),
    ("$T = 20.3$, $p < 0.0001$", "T = 20.3, p < 0.0001"),
])
def test_fold_equates_both_sides(a, b):
    assert normalize.fold(views.text(a)) == normalize.fold(views.text(b))


@pytest.mark.parametrize("a, b", [
    ("乔治‧华盛顿", "乔治·华盛顿"), ("ㆍ제주", "·제주"), ("ヴァン・ゴッホ", "ヴァン·ゴッホ"),
    ("ﾏﾘｱ･ｼｮﾊﾟﾝ", "マリア·ショパン"),
    ("\u2217\u2217\u2217", "***"),
    ("Bucure\u015fti, \u0162ara", "Bucure\u0219ti, \u021aara"),
    ("pa\u0163i", "pa\u021bi"), ("\u0218TIRI", "\u015eTIRI"),
    ("a\u301cb", "a~b"), ("10\u301c20", "10~20"), ("p\u2217", "p*"),
    ("\u05e6\u05d4\u05f4\u05dc", '\u05e6\u05d4"\u05dc'),
])
def test_fold_equates_look_alike_glyphs(a, b):
    assert normalize.fold(a) == normalize.fold(b)


@pytest.mark.parametrize("a, b", [
    ("2\u22c53", "2.3"),  # a multiplication dot is not a decimal point
    ("a\u22c5b", "a\u00b7b"),
    ("Bucure\u015fti", "Bucuresti"), ("pa\u021bi", "pati"),
    ("a\u301cb", "a-b"), ("p\u2217", "p"), ("\u05e6\u05d4\u05f4\u05dc", "\u05e6\u05d4\u05dc"),
    ("a\u30fbb", "a b"),
    ("3\u30fb11", "3.11"), ("3\uff65" "5", "3.5"), ("1\u20275", "1.5"),
    ("3\u30fb\u200b5", "3.5"), ("3\u30fb\u00b2", "3.2"), ("\u00b2\u30fb3", "2.3"),
    ("3\u30fb\u2460", "3.1"),
])
def test_fold_keeps_look_alike_glyph_neighbours_apart(a, b):
    assert normalize.fold(a) != normalize.fold(b)


def test_fold_keeps_other_modifier_letters():
    for kept in ("ˉ", "ˌ", "ꞎ", "ʻ"):
        assert normalize.fold(f"a{kept}b") == f"a{kept}b"


@pytest.mark.parametrize("pair", ["'’", "’'", "`'", "‘’", "‘'", "'′", "``", "''"])
def test_two_single_quotes_of_any_mix_are_a_double_quote(pair):
    # The quote family is one character before TeX's doubled quote is read, so a gold written '' matches
    # a page that writes '’, and folding the result again changes nothing.
    assert normalize.fold(f"{pair}x{pair}") == normalize.fold("''x''") == '"x"'
    assert normalize.fold(normalize.fold(pair)) == normalize.fold(pair) == '"'
    assert normalize.fold("it’s") == "it's"


def test_an_accent_that_stays_on_its_letter_does_not_end_a_word_for_the_capitals_hyphen():
    # fold reads the whole word before and after the hyphen, marks included
    assert normalize.fold("Пе\u0301РЕ- ДЕЛ") == "пе\u0301ре- дел"   # mixed case before the hyphen: it is kept
    assert normalize.fold("AB- Q\u0301r") == "ab- q\u0301r"          # mixed case after it
    assert normalize.fold("ПЕ\u0301РЕ- ДЕЛ") == "пе\u0301редел"       # all capitals on both sides: joined


def test_a_run_of_three_single_quotes_reads_its_first_two_as_a_double_quote():
    assert normalize.fold("a'''b") == "a\"'b"
    assert normalize.fold("a‘’’b") == normalize.fold("a'''b")


def test_fold_leaves_money_alone():
    assert "$1,000.01" in normalize.fold("b $1,000.01 to $2,000.00")
    # prose between two "$" with one LaTeX-like character in it isn't math
    form = "Amount enclosed $____ Date paid ____ Balance $"
    assert normalize.fold(form) == "amount enclosed $ date paid balance $"


def test_fold_normalizes_decimal_middle_dots_only_between_digits():
    assert normalize.fold("4·5 and 0∙7") == "4.5 and 0.7"
    assert normalize.fold("mol·dm") == "mol·dm"


def test_fold_normalizes_equivalent_diamond_and_less_equal_glyphs():
    assert normalize.fold("♢ ≦ 10") == normalize.fold("◊ ≤ 10")


def test_a_line_end_dash_isnt_a_hyphen():
    assert normalize.fold("north\u2014\nsouth") != normalize.fold("northsouth")


def test_a_line_end_hyphen_before_a_capital_stays():
    assert normalize.fold("well-\nKnown") != normalize.fold("wellKnown")


@pytest.mark.parametrize("upper, lower", [
    ("RE- M", "re- m"), ("R- M", "r- m"), ("DEVELOP-\nERS", "develop-\ners"),
    ("ANGLO- SAXON", "anglo- saxon"), ("CAFÉ- ALI", "café- ali"),
    ("<p>HEAD-</p><p>QUARTERS</p>", "<p>head-</p><p>quarters</p>"),
])
def test_a_line_end_hyphen_in_capitals_folds_as_in_lower_case(upper, lower):
    # A heading in capitals broken across a line: both sides all capitals, so the word joins.
    assert normalize.fold(views.text(upper)) == normalize.fold(views.text(lower))
    assert "-" not in normalize.fold(views.text(upper))


@pytest.mark.parametrize("s", ["Anglo- Saxon", "aB- C", "a- B", "RE- Mx", "AB- 1", "AB- \u4e2d"])
def test_a_capital_after_a_word_in_lower_or_mixed_case_keeps_the_hyphen(s):
    # Only a lowercase letter, or capitals on both sides, joins: the rest keep the hyphen.
    assert "- " in normalize.fold(s)


def test_a_line_end_hyphen_after_a_decomposed_letter_is_joined_as_after_a_composed_one():
    assert normalize.fold("caf\u0065\u0301- ali") == normalize.fold("caf\u00e9- ali") == "caféali"


def test_math_keeps_the_space_after_a_command_and_in_text():
    assert normalize.fold(r"$\alpha b$") == "αb"
    assert "is the" in normalize.fold(r"$\text{is the}$")


@pytest.mark.parametrize("style", ["dfrac", "tfrac", "cfrac"])
def test_a_fraction_style_folds_as_a_frac(style):
    assert normalize.fold(rf"$\{style}{{1}}{{2}}$") == normalize.fold(r"$\frac{1}{2}$") == "1/2"
    assert normalize.fold(views.text(f"<td>12$\\{style}{{1}}{{2}}$</td>")) == "121/2"


def test_a_fraction_style_keeps_its_numerator_and_denominator_apart():
    assert normalize.fold(r"$\dfrac{1}{23}$") != normalize.fold(r"$\dfrac{12}{3}$")


@pytest.mark.parametrize("alignment", ["l", "r"])
def test_an_aligned_cfrac_folds_as_a_frac(alignment):
    assert normalize.fold(rf"$\cfrac[{alignment}]{{1}}{{2}}$") == normalize.fold(r"$\frac{1}{2}$") == "1/2"


@pytest.mark.parametrize("alignment", ["l", "r"])
def test_an_aligned_cfrac_keeps_its_numerator_and_denominator_apart(alignment):
    assert normalize.fold(rf"$\cfrac[{alignment}]{{1}}{{23}}$") != normalize.fold(
        rf"$\cfrac[{alignment}]{{12}}{{3}}$"
    )


def test_squeeze_joins_superscripts():
    assert normalize.squeeze("Probiotic 1") == normalize.squeeze("Probiotic1")


def test_a_documents_head_and_title_are_not_page_text():
    html = "<html><head><title>Report</title><meta charset='utf-8'></head><body><p>Report</p></body></html>"
    assert views.text(html).split() == ["Report"]


@pytest.mark.parametrize("a, b", [
    ("Ac​me", "Acme"),
    ("Ac⁠me", "Acme"),
    ("Ac᠎me", "Acme"),
    ("؜Acme﻿", "Acme"),
    ("in­tegral", "integral"),
])
def test_fold_drops_every_invisible_format_character(a, b):
    assert normalize.fold(a) == normalize.fold(b)


def test_fold_keeps_the_printed_number_signs():
    assert "؀" in normalize.fold("؀١٢")
    assert normalize.fold("۝12") != normalize.fold("12")


def test_a_superscript_never_joins_the_number_before_it():
    assert normalize.fold(views.text("1,240<sup>1</sup>")) == normalize.fold("1,240¹") == "1,240 1"
    # text still finds a superscript written inline, by squeeze
    assert normalize.squeeze(views.text("x<sup>2</sup>")) == normalize.squeeze("x2")


def test_a_rule_opening_the_page_is_not_front_matter():
    v = views.text(markdown.to_html("---\n\nIntro paragraph.\n\nSecond paragraph.\n\n---\n\n3\n"))
    assert "Intro paragraph." in v and "Second paragraph." in v


@pytest.mark.parametrize("md, kept", [
    ("Text\n\n```python\ndef __init__(self, *args):\n    x = a*b*c\n# a comment\n```\n\nAfter\n",
     "def __init__(self, *args):\n    x = a*b*c\n# a comment"),
    ("```\ncode *x*\n```\n\nmore text\n", "code *x*"),
    ("```markdown\n# Title\n\n```python\nx = a*b\n```\n\nEnd\n```", "x = a*b"),
])
def test_a_fenced_listing_in_the_page_stays_code(md, kept):
    assert kept in views.text(markdown.to_html(md))


def test_a_fence_around_the_page_is_removed():
    h = markdown.to_html("```markdown\n# Title\n\nBody\n```")
    assert "<h1>" in h and "<pre>" not in h


@pytest.mark.parametrize("md, text", [
    (r"Revenue \$5 and costs \$6 here", "Revenue $5 and costs $6 here"),
    ("| a | b |\n|---|---|\n| \\$5 | \\$6 |", "$5"),
])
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
        markdown.to_html("References\n\n[1]: https://doi.org/10.1000/xyz\n\nEnd."))


@pytest.mark.parametrize("html, number", [
    ("<p>Fee: $____</p><p>12</p><p>34</p><p>$____</p>", "12"),
    ("<p>Deposit $___ 10% of $___</p>", "10%"),
])
def test_dollars_around_a_form_blank_arent_math(html, number):
    assert text_claims.found(text_claims.Number(number), views.html(html))[0]


def test_two_prices_are_never_the_ends_of_one_math_span():
    assert normalize.fold("$92,000; Net +$60,000") == "$92,000; net +$60,000"
    assert normalize.fold("Gross 8% / $92,000; Net +5% / +$60,000") == (
        "gross 8% / $92,000; net +5% / +$60,000")


def test_a_price_beside_math_is_not_its_span():
    html = "<p>Cost was US$5 and the Mann-Whitney $U$ test was run</p>"
    assert text_claims.found(text_claims.Text("the Mann-Whitney U test", 0), views.html(html))[0]


def test_inline_math_still_reads_as_its_text():
    assert normalize.fold(r"Let $c_{\text{MC}}$ and $x_1$ be") == "let cmc and x1 be"


def test_a_bullet_starting_a_paragraph_reads_as_it_does_inline():
    html = "<p>P.O. BOX 2000</p><p>• CORTLAND, NY 13045-0900</p>"
    claim = text_claims.Text("P.O. BOX 2000 • CORTLAND, NY 13045-0900", 0)
    assert text_claims.found(claim, views.html(html))[0]


def test_a_table_cell_is_matched_by_one_of_its_paragraphs():
    # a block element in a cell makes a line, as `<br>` does (owner-approved)
    html = "<table><tr><td><p>2024</p><p>2025</p></td><td>1,240</td></tr></table>"
    page = views.html(html)
    assert table_cells.table_cell(table_cells.TableCell("2024", {"right": "1,240"}, 0), page)[0]
    assert not table_cells.table_cell(table_cells.TableCell("2026", {"right": "1,240"}, 0), page)[0]


@pytest.mark.parametrize("html, number", [
    ("<p>Net change ........ -4.8%</p>", "-4.8%"),
    ("<p>Net change -------- -4.8%</p>", "-4.8%"),
    ("<p>Balance ____ -120</p>", "-120"),
])
def test_a_negative_number_after_leaders_keeps_its_sign(html, number):
    assert text_claims.found(text_claims.Number(number), views.html(html))[0]


def test_leaders_fold_away_however_they_are_spaced():
    assert normalize.fold("Total ____  _ 12 .  .  . 3") == "total 12 3"


def test_a_full_stop_before_a_blank_stays():
    assert normalize.fold("Sign here. ________") == "sign here."


@pytest.mark.parametrize("mark", ["_", ".", "-", "=", "*"])
def test_a_block_break_stops_a_leader_run(mark):
    page = f"<p>a {mark}</p><p>{mark * 2}</p>"
    assert normalize.fold(views.text(page)) == f"a {mark} {mark * 2}"
    assert text_claims.found(text_claims.Text(f"a {mark}", 0), views.html(page))[0]
    # Within a block, white space and a <br> or a newline still sit inside a run
    for inside in (f"<p>a {mark} {mark} {mark} b</p>", f"<p>a {mark}<br>{mark * 2} b</p>",
                   f"<p>a {mark}\n{mark * 2} b</p>"):
        assert normalize.fold(views.text(inside)) == "a b", inside


def test_a_line_end_hyphen_joins_across_a_block_break_as_across_a_line_break():
    # An output that writes one paragraph per printed line breaks its words at a block break
    for page in ("<p>Head-</p>\n<p>quarters</p>", "<p>Head-</p><p>quarters</p>", "<p>Head-<br>quarters</p>",
                 "<p>Head-\nquarters</p>"):
        assert normalize.fold(views.text(page)) == "headquarters", page
    assert text_claims.order(text_claims.Order("Progressive Head- quarters", "New York", 0),
                         views.html("<p>at the Progressive Head-</p>\n<p>quarters in New York</p>"))[0]


def test_a_trailing_underscore_before_a_bullet_blank_passes_as_markdown_and_as_html():
    md = markdown.to_html("lorem _\n\n• ____\n")
    html = "<p>lorem _</p><p>• ____</p>"
    for page in (md, html):
        assert text_claims.found(text_claims.Text("lorem _", 0), views.html(page))[0], page


@pytest.mark.parametrize("text, folded", [
    (r"$\ge$2 cas", "≥2 cas"), (r"$\pm$13.33", "±13.33"), (r"p $<$0.05", "p <0.05"), (r"n $=$12", "n =12"),
    (r"$-$5 dB", "-5 db"), (r"$x^2$1", "x21"), (r"$5\times$10", "5×10"), (r"$1.5\pm$0.2", "1.5±0.2"),
    ("$5$²", "5 2"),
])
def test_math_right_before_a_number_still_reads_as_math(text, folded):
    assert normalize.fold(text) == folded


@pytest.mark.parametrize("text, folded", [
    ("$5$6", "$5$6"), ("$100-$200", "$100-$200"),
])
def test_digit_bounded_dollars_without_latex_stay_text(text, folded):
    assert normalize.fold(text) == folded


def test_a_too_long_math_span_stays_text_and_the_next_span_still_converts():
    long = "x" * 130
    assert normalize.fold(f"${long}$,$y$") == f"${long}$,y"


@pytest.mark.parametrize("text, folded", [
    ("Introduction. . . . . 5", "introduction 5"), ("Chapter 1. . . 7", "chapter 1 7"),
])
def test_spaced_dot_leaders_fold_after_a_word(text, folded):
    assert normalize.fold(text) == folded


def test_paren_and_bracket_math_before_a_digit_is_not_two_prices():
    assert normalize.fold(views.text(r"\(5\)6")) == "56"
    assert normalize.fold(views.text(r"\(2\)3 and \(4\)")) == "23 and 4"
    assert normalize.fold(views.text(r"\[5\]6")) == "56"


def test_a_freed_dollar_does_not_make_the_words_between_two_spans_a_variable():
    assert normalize.fold(views.text("$a$ and $b__c$ and $d$")) == "a and $b__c$ and d"


@pytest.mark.parametrize("text, folded", [
    ("$$ x $$", "x"), ("$$\nx\n$$", "x"), (r"\[ x \]", "x"), ("<p>$$ n $$</p>", "n"), ("$$a<br>$$", "a"),
])
def test_a_spaced_variable_in_display_math_reads_as_text(text, folded):
    assert normalize.fold(views.text(text)) == folded


def test_spaced_variables_between_plain_dollars_are_prose():
    assert normalize.fold(views.text("$a$ and $b__c$ and $d$")) == "a and $b__c$ and d"


@pytest.mark.parametrize("text, folded", [
    ("Butterfield hospital...............-.-", "butterfield hospital"),
    ("Total ---------5", "total 5"), ("Page ......-5", "page 5"), ("Total ---- 5", "total 5"),
    ("Net ........ -4.8%", "net -4.8%"), ("Balance ____ -120", "balance -120"),
    ("- - - - item", "item"),
])
def test_mixed_dot_and_dash_leaders_fold_but_a_spaced_sign_stays(text, folded):
    assert normalize.fold(views.text(text)) == folded


@pytest.mark.parametrize("text, folded", [
    ("Name ――― 5", "name 5"), ("Name −−− 5", "name 5"), ("Name ‒‒‒‒ 5", "name 5"),
    ("Name ‐‐‐ 5", "name 5"), ("Name ‑‑‑ 5", "name 5"), ("Total ―――――5", "total 5"),
    ("Net ―――― −4.8%", "net -4.8%"),
    ("Name ―― 5", "name -- 5"), ("5–7 and a — b", "5-7 and a - b"), ("a −5", "a -5"),
])
def test_leaders_are_any_dash_of_the_dash_family_but_a_pair_or_a_sign_stays(text, folded):
    assert normalize.fold(text) == folded
    assert normalize.fold(folded) == folded


@pytest.mark.parametrize("text, folded", [
    ("Name 。。。 5", "name 5"), ("Name ｡｡｡ 5", "name 5"), ("目次。。。。5", "目次 5"),
    ("Name 。｡。 5", "name 5"), ("Name 。.。 5", "name 5"), ("Name 。 。 。 5", "name 5"),
    ("Name 。。 5", "name .. 5"), ("好。", "好."),
])
def test_a_run_of_ideographic_full_stops_is_a_leader_but_a_pair_stays(text, folded):
    assert normalize.fold(text) == folded


@pytest.mark.parametrize("text, folded", [
    ("·79", ".79"), (" ·2480550383", ".2480550383"), ("a ·2", "a .2"), ("(·5)", "(.5)"), ("[·5]", "[.5]"),
    ("{·5}", "{.5}"),
    ("-·25", "-.25"), ("+·25", "+.25"), ("−·25", "-.25"), ("±·25", "±.25"),
    ("$·5", "$.5"), ("£·5", "£.5"), ("€·5", "€.5"), ("¥·5", "¥.5"), ("2·3", "2.3"),
    ("p<·05", "p<.05"), ("p=·05", "p=.05"), ("r=·45", "r=.45"), ("≈·5", "≈.5"), ("~·5", "~.5"),
    ("×·5", "×.5"),
    ("a/·5", "a/.5"), ("a:·5", "a:.5"), ('"·5', '".5'), ("≥·5", "≥.5"), ("%·5", "%.5"), ("<·5", "<.5"),
])
def test_a_raised_decimal_folds_at_a_start_after_space_a_bracket_a_sign_or_a_currency_symbol(text, folded):
    assert normalize.fold(text) == folded


@pytest.mark.parametrize("text", ["(a)·1", "x)·2", "A·1", "太原·2020", "a·1", "x]·2", "x}·2", "ab·5", "Ö·5"])
def test_a_raised_dot_after_anything_else_is_a_separator_not_a_decimal(text):
    assert "·" in normalize.fold(text) and "." not in normalize.fold(text).replace("·", "")


@pytest.mark.parametrize("text, folded", [
    ("√ Distributed offsetting receipts", "☒ distributed offsetting receipts"),
    ("（ √ ）公告邀请", "( ☒ )公告邀请"), ("√", "☒"), ("Done √", "done ☒"), ("√.", "√."),
    ("√ Next", "☒ next"),
])
def test_a_square_root_sign_with_no_operand_is_a_checked_box(text, folded):
    assert normalize.fold(text) == folded


@pytest.mark.parametrize("text", ["√2", "√x", "√(a+b)", "√{x}", r"√\alpha", "√-1", "√√2", "√ 2", "√ (a+b)",
                                  "SD × √1 − r", "x=√2", "√2.5"])
def test_a_square_root_sign_before_an_operand_stays_a_root(text):
    assert "☒" not in normalize.fold(text)
    assert "√" in normalize.fold(text)


def test_a_tick_written_as_a_root_sign_matches_the_checked_box_glyphs_both_ways():
    for glyph in "√✓✔☑☒":
        assert text_claims.found(text_claims.Text(f"{glyph} Done", 0), views.html("<p>√ Done</p>"))[0]
        assert text_claims.found(text_claims.Text("√ Done", 0), views.html(f"<p>{glyph} Done</p>"))[0]
    assert not text_claims.found(text_claims.Text("√ Done", 0), views.html("<p>☐ Done</p>"))[0]
    assert not text_claims.found(text_claims.Text("√2 Done", 0), views.html("<p>☒2 Done</p>"))[0]
