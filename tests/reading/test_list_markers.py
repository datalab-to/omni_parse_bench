"""List markers and `<ol>`/`<ul>` enumerators (D12, A2, A5; bullet_free, ol_enumerators)."""

import itertools

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import reader, views
from omni_parse_bench.scorers.unit_tests import schema, table_cells, text_claims

_TAGS = ("ol", "ul")
_WHERE = ("none", "list", "item", "both")
_STYLES = ("none", "decimal", "lower-alpha", "upper-alpha", "lower-roman", "upper-roman", "disc", "square")
_OTHER = "decimal"
_PAGE = '<ol start="3"><li>alpha</li><li>beta</li></ol>'


def _model(tag: str, where: str, style: str, n: int) -> str | None:
    eff = ("decimal" if tag == "ol" else "disc") if where == "none" else style
    if eff == "none":
        return None
    if eff in ("disc", "square"):
        return "\u2022 "
    return {
        "decimal": str(n),
        "lower-alpha": "abcdefg"[n - 1],
        "upper-alpha": "ABCDEFG"[n - 1],
        "lower-roman": ("i", "ii", "iii")[n - 1],
        "upper-roman": ("I", "II", "III")[n - 1],
    }[eff] + ". "


def _style_page(tag: str, where: str, style: str, items: list[str]) -> str:
    ls = f' style="list-style-type: {style}"'
    other = f' style="list-style-type: {_OTHER}"'
    list_attr = {"none": "", "list": ls, "item": "", "both": other}[where]
    item_attr = {"none": "", "list": "", "item": ls, "both": ls}[where]
    return f"<{tag}{list_attr}>" + "".join(f"<li{item_attr}>{w}</li>" for w in items) + f"</{tag}>"


def _texts(html: str) -> list[str]:
    return [t.canon if t.cls == "Bullet" else t.text for t in chain.tokens_of_output(html)]


def _found(claim: str, html: str, k: int = 0) -> bool:
    return text_claims.present(schema.Present(schema.Text(claim, k)), views.html(html))[0]


def _p(gold: str, page: str, k: int, cell: bool = False) -> bool:
    if cell:
        return table_cells.table_cell(
            table_cells.TableCell(gold, {}, k),
            views.html(f"<table><tr><td>{page}</td></tr></table>"),
        )[0]
    return text_claims.found(schema.Text(gold, k), views.html(f"<p>{page}</p>"))[0]


@settings(max_examples=30, deadline=None)
@given(
    tag=st.sampled_from(_TAGS),
    where=st.sampled_from(_WHERE),
    style=st.sampled_from(_STYLES),
    items=st.lists(st.sampled_from(("w1", "w2", "w3")), min_size=1, max_size=3),
)
@example(tag="ol", where="none", style="decimal", items=["w1", "w2", "w3"])
@example(tag="ul", where="list", style="decimal", items=["w1", "w2", "w3"])
@example(tag="ol", where="item", style="disc", items=["w1", "w2", "w3"])
@example(tag="ol", where="both", style="none", items=["w1", "w2", "w3"])
def test_the_marker_drawn_before_an_item_is_set_by_its_list_style(tag, where, style, items):
    """D12/A2: drawn `Bullet` canons follow tag + list-style-type and item words stay untouched."""
    page = _style_page(tag, where, style, items)
    tokens = chain.tokens_of_output(page)
    drawn = [t.canon for t in tokens if t.cls == reader.BULLET]
    want = [m for n in range(1, len(items) + 1) if (m := _model(tag, where, style, n)) is not None]
    with witness_check(locals()):
        assert drawn == want, page
        assert [t.text for t in tokens if t.cls == reader.WORD] == items, page


@pytest.mark.parametrize(
    "tag, attr, marker", [("ol", "a", "a. "), ("ol", "I", "I. "), ("ul", "square", "\u2022 ")]
)
def test_the_type_attribute_sets_the_marker_when_no_style_does(tag, attr, marker):
    tokens = chain.tokens_of_output(f'<{tag} type="{attr}"><li>x</li></{tag}>')
    assert [t.canon for t in tokens if t.cls == reader.BULLET] == [marker]


def test_a_style_beats_the_type_attribute_and_the_shorthand_is_read():
    page = '<ol type="a" style="list-style: none"><li>x</li></ol>'
    assert not [t for t in chain.tokens_of_output(page) if t.cls == reader.BULLET]
    page = '<ul style="list-style: upper-roman inside"><li>x</li></ul>'
    tokens = chain.tokens_of_output(page)
    assert [t.canon for t in tokens if t.cls == reader.BULLET] == ["I. "]


def test_a_claim_that_writes_a_bullet_finds_the_drawn_one_whatever_the_style():
    for style, k0 in itertools.product(["disc", "decimal", "none"], [0]):
        page = f'<ul style="list-style-type: {style}"><li>one</li></ul>'
        assert _found("one", page)
        assert _found("\u2022 one", page, k0) is (style == "disc"), page
        assert _found("1. one", page, k0) is (style == "decimal"), page


@pytest.mark.parametrize("bad", ["②", "²", "-②", "①②"])
def test_an_ol_start_that_is_not_a_decimal_number_counts_from_one(bad):
    assert _texts(f'<ol start="{bad}"><li>a</li><li>b</li></ol>') == _texts("<ol><li>a</li><li>b</li></ol>")


@pytest.mark.parametrize("bad", ["②", "²", "-②"])
def test_an_li_value_that_is_not_a_decimal_number_is_ignored(bad):
    assert _texts(f'<ol><li value="{bad}">a</li><li>b</li></ol>') == _texts("<ol><li>a</li><li>b</li></ol>")


def test_a_fullwidth_number_is_read_as_before():
    assert _texts('<ol><li value="５">a</li><li>b</li></ol>') == _texts(
        '<ol><li value="5">a</li><li>b</li></ol>'
    )
    assert _texts('<ol start="５"><li>a</li></ol>') == _texts('<ol start="5"><li>a</li></ol>')


def test_an_ascii_start_or_value_numbers_the_list_as_before():
    assert _texts('<ol start="3"><li>a</li><li>b</li></ol>') == ["3. ", "a", "\n", "4. ", "b"]
    assert _texts('<ol><li value="7">a</li><li>b</li></ol>') == ["7. ", "a", "\n", "8. ", "b"]


def test_the_view_prints_no_number_of_its_own():
    assert "3." not in views.text(_PAGE) and "alpha" in views.text(_PAGE)


def test_a_printed_number_stays_text():
    assert "3. alpha" in views.text("<ol><li>3. alpha</li></ol>")


def test_the_chain_reads_the_browser_number_before_an_ol_item_as_free():
    def match(gold, html, point="Words"):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(html), point, 0)

    three = "<ol><li>a</li><li>b</li><li>X</li></ol>"
    assert match("3. X", three) and not match("2. X", three) and match("X", three)
    assert match("3. X", "<ol><li>3. X</li></ol>")
    assert not match("3. X", "<ul><li>a</li><li>b</li><li>X</li></ul>")


@settings(max_examples=25, deadline=None)
@given(
    claim=st.sampled_from(("a bb", "x bb", "a. bb", "bb", " bb", "1. bb", "1.bb", ". bb")),
    k=st.integers(0, 2),
)
@example(claim="a bb", k=0)
@example(claim="1.bb", k=1)
@example(claim=". bb", k=2)
def test_an_ol_item_gives_the_verdict_of_a_paragraph_for_a_claim_that_does_not_write_the_numeral(claim, k):
    if claim.startswith("1."):
        return
    assert _found(claim, "<ol><li>bb</li></ol>", k) == _found(claim, "<p>bb</p>", k)


def test_a_claim_that_writes_the_numeral_meets_it_whole():
    assert _found("1. bb", "<ol><li>bb</li></ol>", 0)
    assert not _found("2. bb", "<ol><li>bb</li></ol>", 1)
    assert _found("2. bb", "<ol start=2><li>bb</li></ol>", 0)


def test_a_claim_that_begins_before_the_list_meets_the_marker_inside_it():
    assert _found("x 1. bb", "<p>x</p><ol><li>bb</li></ol>", 0)
    assert _found("x bb", "<p>x</p><ol><li>bb</li></ol>", 0)


@pytest.mark.parametrize("claim", ["7", "%7", "-7", "a 7"])
@pytest.mark.parametrize("body", ["- 7", "- 7 x", "<sup>7</sup> 7", "7 - 7"])
@pytest.mark.parametrize("k", [0, 1, 2])
def test_the_number_an_ol_item_is_printed_with_is_no_left_operand_of_its_text(claim, body, k):
    page = f"<p>{body}</p>" if body.startswith("- ") else f"<p>1. {body}</p>"
    assert _found(claim, f"<ol><li>{body}</li></ol>", k) == _found(claim, page, k)


@pytest.mark.parametrize("claim", ["7", "\u2077", "77"])
@pytest.mark.parametrize(
    "body", ["<sup>7</sup>", "\u2077", "$^7$", "<sup>7</sup> <sup>7</sup>", "\u2077 \u2077", "$^7$$^7$"]
)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_a_line_that_is_only_a_raised_run_reads_the_same_after_the_number_of_an_ol_item(claim, body, k):
    one = schema.Present(schema.Text(claim, k, exact_case=True))
    ol = text_claims.present(one, views.html(f"<ol><li>{body}</li></ol>"))[0]
    assert ol == text_claims.present(one, views.html(f"<p>{body}</p>"))[0]


_RAISED_BODIES = ["⁷.", "⁷ .", "⁷ a", "⁷..", "⁷.a", "<sup>7</sup>.", "$^7$.", "<sup>7</sup><sup>7</sup>."]


@pytest.mark.parametrize("body", _RAISED_BODIES)
@pytest.mark.parametrize("claim", ["7", "⁷", "7a", "77", "⁷7", "⁷⁷"])
@pytest.mark.parametrize("point", ["Cased", "Words"])
def test_a_raised_run_in_an_item_reads_as_in_a_paragraph(body, claim, point):
    gold = chain.tokens_of_gold(claim)
    for k in (0, 1):
        in_item = chain.match(gold, chain.tokens_of_output(f"<ol><li>{body}</li></ol>"), point, k)
        in_para = chain.match(gold, chain.tokens_of_output(f"<p>{body}</p>"), point, k)
        assert in_item == in_para


@pytest.mark.parametrize(
    "claim, page, k, found",
    [
        ("1. one", "<p>1) one</p>", 0, False),
        ("1. one", "<p>1) one</p>", 1, True),
        ("2. one", "<p>1) one</p>", 3, False),
        ("x", "<p>2024. x</p>", 0, True),
        ("2024. x", "<ol start=2024><li>x</li></ol>", 0, True),
        ("2024. x", "<p>2024. x</p>", 0, True),
    ],
)
def test_a_typed_number_is_one_numeral_and_a_closer(claim, page, k, found):
    assert _found(claim, page, k) is found


@pytest.mark.parametrize(
    "page",
    ["<p><sup>*</sup> Intro</p>", "<p><sup>*</sup>Intro</p>", "<ol><li><sup>*</sup> Intro</li></ol>"],
)
def test_a_raised_symbol_that_starts_a_line_is_its_own_token_never_a_bullet(page):
    cls_list = [t.cls for t in chain.tokens_of_output(page) if t.cls not in (reader.SPACE, reader.BULLET)]
    assert cls_list == [reader.SYM, reader.WORD]


@pytest.mark.parametrize(
    "claim, page, k, found",
    [
        ("bb", "<ul><li>bb</li></ul>", 0, True),
        ("- bb", "<ul><li>bb</li></ul>", 0, True),
        ("\u2022 bb", "<ul><li>bb</li></ul>", 0, True),
        ("* bb", "<ul><li>bb</li></ul>", 0, True),
        ("- bb", "<p>\u2022 bb</p>", 0, True),
        ("- a - b", "<ul><li>a</li><li>b</li></ul>", 0, True),
        ("1. bb", "<ul><li>bb</li></ul>", 3, False),
        ("- bb", "<p>bb</p>", 0, False),
        ("- bb", "<p>bb</p>", 1, True),
    ],
)
def test_a_ul_item_is_drawn_with_a_symbol_bullet_every_symbol_matches(claim, page, k, found):
    assert _found(claim, page, k) is found


@pytest.mark.parametrize(
    "claim, page, k, found",
    [
        ("* one", "<ul><li>* one</li></ul>", 0, True),
        ("one", "<ul><li>* one</li></ul>", 0, True),
        ("* one", "<ul><li>one</li></ul>", 0, True),
        ("1. a", "<ol><li>1. a</li></ol>", 0, True),
        ("1. 1. a", "<ol><li>1. a</li></ol>", 0, True),
        ("a", "<ol><li>1. a</li></ol>", 0, True),
        ("3. X", "<ol><li>3. X</li></ol>", 0, True),
        ("4. X", "<ol start=2><li>3. X</li></ol>", 2, False),
        ("a 7", "<ul><li>- 7</li></ul>", 1, False),
    ],
)
def test_a_marker_typed_at_the_start_of_an_items_content_is_a_bullet_after_the_drawn_one(
    claim, page, k, found
):
    assert _found(claim, page, k) is found


def test_line_start_ordinal_dot_reads_as_item_number():
    """D12: line-start '1. Mai' reads '1.' as an item number (Bullet), not text."""
    toks = reader.read("<p>1. Mai</p>").tokens
    assert toks[0].cls == reader.BULLET and toks[0].canon.strip() == "1."


@pytest.mark.parametrize("gold, out", [("12", "- 12"), ("12 kg", "- 12 kg")])
def test_a_hyphen_and_a_blank_at_the_start_of_a_block_is_a_list_marker(gold, out):
    assert _p(gold, out, 0) and _p(gold, out, 1)


@pytest.mark.parametrize("gold, out", [("−12", "- 12"), ("-12", "- 12"), ("- 12", "−12")])
def test_a_hyphen_and_a_blank_at_the_start_of_a_cell_is_a_list_marker_and_no_sign(gold, out):
    assert not any(_p(gold, out, k, cell=True) for k in range(5)), (gold, out)
    assert _p(gold, out, 1) == _p(gold, out, 1, cell=True), (gold, out)


@pytest.mark.parametrize(
    "gold, out, k, found_", [("12", "- 12", 0, True), ("- 12", "12", 0, False), ("- 12", "12", 1, True)]
)
def test_a_bullet_at_the_start_of_a_cell_is_free_on_the_page_and_costs_in_the_claim(gold, out, k, found_):
    assert _p(gold, out, k, cell=True) is found_ is _p(gold, out, k), (gold, out, k)


def test_a_bullet_starting_a_paragraph_reads_as_it_does_inline():
    html = "<p>P.O. BOX 2000</p><p>• CORTLAND, NY 13045-0900</p>"
    claim = schema.Text("P.O. BOX 2000 • CORTLAND, NY 13045-0900", 0)
    assert text_claims.found(claim, views.html(html))[0]


@pytest.mark.parametrize("lead", ["", '<img src="x">', '<img src="x"><img src="y">'])
@pytest.mark.parametrize("gap", [" ", "<span> </span>", "<span> </span><span> </span>"])
def test_a_box_bullet_takes_its_trailing_blanks_whatever_empty_segments_come_before_it(lead, gap):
    """A box bullet (`■`) is read with the blanks after it, as one marker, whether or not an image or other
    empty segment opens the line before it: the box is the line's first character, not its first segment."""
    kinds = [t.cls.value for t in chain.tokens_of_output(f"<p>{lead}■{gap}foo</p>")]
    assert kinds[:2] == ["Bullet", "Word"], kinds
