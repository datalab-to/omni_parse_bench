"""A character that `str.isdigit()` accepts is not always one `int()` accepts (`②`, `²`). A list number or a
raised mark written with such a character is read as it is, never raised as a scorer error: an `<ol start>`
or `<li value>` that is not a decimal number counts from 1 (or goes on counting), a circled digit in a
`<sup>` is a Mark. A number written in decimal digits of any script (fullwidth `５`) is read as before."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import compare
from omni_parse_bench.scorers.unit_tests import tests as _tests


def texts(html: str) -> list[str]:
    return [t.text for t in chain.tokens_of_output(html)]


@pytest.mark.parametrize("bad", ["②", "²", "-②", "①②"])
def test_an_ol_start_that_is_not_a_decimal_number_counts_from_one(bad):
    assert texts(f'<ol start="{bad}"><li>a</li><li>b</li></ol>') == texts("<ol><li>a</li><li>b</li></ol>")


@pytest.mark.parametrize("bad", ["②", "²", "-②"])
def test_an_li_value_that_is_not_a_decimal_number_is_ignored(bad):
    assert texts(f'<ol><li value="{bad}">a</li><li>b</li></ol>') == texts("<ol><li>a</li><li>b</li></ol>")


def test_a_fullwidth_number_is_read_as_before():
    assert texts('<ol><li value="５">a</li><li>b</li></ol>') == texts(
        '<ol><li value="5">a</li><li>b</li></ol>'
    )
    assert texts('<ol start="５"><li>a</li></ol>') == texts('<ol start="5"><li>a</li></ol>')


def test_an_ascii_start_or_value_numbers_the_list_as_before():
    assert texts('<ol start="3"><li>a</li><li>b</li></ol>') == ["3", ".", " ", "a", "\n", "4", ".", " ", "b"]
    assert texts('<ol><li value="7">a</li><li>b</li></ol>') == ["7", ".", " ", "a", "\n", "8", ".", " ", "b"]


# the page whose `-ent-1` test raised `invalid literal for int() with base 10: '②'` (a circled digit in a
# `<sup>` after a letter, where the raised digit is read as a digit mark)
REAL = (
    '<img alt="logo: 向青春举杯">\n'
    "<h1>吟诵青春</h1>\n"
    "<p>忆往昔峥嵘岁月稠<sup>①</sup>。\n"
    "恰<sup>②</sup>同学少年，\n"
    "风华正茂；\n"
    "书生意气，\n"
    "挥斥方遒<sup>③</sup>。\n"
    "指点江山，\n"
    "激扬文字<sup>④</sup>，\n"
    "粪土当年万户侯<sup>⑤</sup>。\n"
    "曾记否，\n"
    "到中流击水<sup>⑥</sup>，\n"
    "浪遏<sup>⑦</sup>飞舟？</p>\n"
    "<p>1925 年</p>\n"
    '<img alt="image: calligraphy of Mao Zedong&#x27;s poem">\n'
    "<p>毛泽东《沁园春·长沙》手迹</p>\n"
    "<hr/>\n"
    "<p>① [峥嵘岁月稠] 不寻常的日子很多。峥嵘，山势高峻，比喻超越寻常，不平常。稠，多。\n"
    "② [恰] 正当，正好。 ③ [书生意气，挥斥方遒(qiú)] 青年学生意气奔放。</p>\n"
    "<p>4</p>\n"
)
GOLD = {
    "id": "p-ent-1",
    "test_type": "present",
    "output_type": "html",
    "derivation": "model_panel",
    "tags": ["Hani", "cmn"],
    "args": {"content": {"text": "向青春举杯", "max_diffs": 0}},
    "settings": {},
}


def test_the_real_page_scores_without_a_scorer_error(monkeypatch):
    monkeypatch.setenv("OPB_RAISE_SCORER_ERRORS", "1")
    (v,) = compare.score({"html": REAL}, [_tests.test("p", GOLD)])
    assert not v.why.startswith(compare.SCORER_ERROR)


@pytest.mark.parametrize("mark", ["②", "①", "⑩", "２"])
def test_a_non_ascii_digit_mark_after_a_letter_never_raises(mark, monkeypatch):
    monkeypatch.setenv("OPB_RAISE_SCORER_ERRORS", "1")
    g = chain.tokens_of_gold("Leng")
    for html in (f"<p>Leng<sup>{mark}</sup></p>", f"<p>3250 m<sup>{mark}</sup></p>"):
        chain.match(g, chain.tokens_of_output(html), "Words", 0)
