"""Block breaks, sign/currency joins, drawn-bullet joins, and digit cell seams (A2, D3, D4, D13, D14;
chain.md `break_free`, `currency_join`, `sign_join`, `cell_windows`, `row_windows`, `digit_runs`)."""

import itertools

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, schema, text_claims
from omni_parse_bench.scorers.unit_tests.schema import Number, Text


def _found_words(gold, page, k=0, cell=False):
    return chain.match(
        chain.tokens_of_gold(gold, in_cell=cell),
        chain.tokens_of_output(page, in_cell=cell),
        "Words",
        k,
    )


def _present(claim, page, k=0):
    return text_claims.present(schema.Present(schema.Text(claim, k)), views.html(page))[0]


# --- Block breaks between numbers and after list separators


def test_a_break_matches_a_gold_space():
    assert chain.match(chain.tokens_of_gold("a b"), chain.tokens_of_output("<p>a</p><p>b</p>"), "Cased")
    assert chain.match(chain.tokens_of_gold("a b"), chain.tokens_of_output("<p>a<br>b</p>"), "Cased")


@pytest.mark.parametrize("sep", [",", ";", ":"])
@pytest.mark.parametrize(
    "shape",
    [
        "<p>1{s}</p><p>2</p>",
        "<div>1{s}</div><div>2</div>",
        "<ul><li>1{s}</li><li>2</li></ul>",
        "<p>1{s}<br>2</p>",
        "<p>1{s}\n2</p>",
        "<table><tr><td>1{s}</td><td>2</td></tr></table>",
    ],
)
def test_a_break_after_a_list_separator_is_the_gold_blank(sep, shape):
    assert _found_words(f"1{sep} 2", shape.format(s=sep))


@pytest.mark.parametrize(
    ("gold", "page"),
    [
        ("1.5, 2.5", "<p>1.5,</p><p>2.5</p>"),
        ("x 1, 2", "<p>x 1,</p><p>2</p>"),
        ("85: 1851-6.", "<p>85:</p><p>1851-6.</p>"),
        ("12 14", "<p>12</p><p>14</p>"),
        ("a, b", "<p>a,</p><p>b</p>"),
    ],
)
def test_the_neighbours_still_pass(gold, page):
    assert _found_words(gold, page)


@pytest.mark.parametrize("sep", [","])
def test_a_gold_with_no_blank_is_not_met_by_the_split(sep):
    page = f"<p>1{sep}</p><p>2</p>"
    assert not _found_words(f"1{sep}2", page)
    assert not _found_words(f"1{sep}2", f"<p>1{sep}<br>2</p>")


def test_the_blank_after_a_colon_is_free_so_the_split_meets_a_gold_without_it():
    assert _found_words("1:2", "<p>1:</p><p>2</p>")
    assert _found_words("1:2", "<p>1:<br>2</p>")


def test_the_blank_after_a_semicolon_is_free_as_with_a_br():
    for page in ("<p>1;<br>2</p>", "<p>1;</p><p>2</p>", "<p>1; 2</p>"):
        with witness_check(locals()):
            assert _found_words("1;2", page), page


@pytest.mark.parametrize("page", ["<p>1,</p><p>3</p>", "<p>0,</p><p>2</p>", "<p>1;</p><p>2</p>"])
def test_a_changed_digit_or_separator_fails(page):
    assert not _found_words("1, 2", page)


@pytest.mark.parametrize(
    ("gold", "page", "ok"),
    [
        ("48: 105-9.", "48:105-9.", True),
        ("48:105-9.", "48: 105-9.", True),
        ("1: 2", "1:2", True),
        ("1:2", "1: 2", True),
        ("12:30", "12: 30", False),
        ("12: 30", "12:30", False),
        ("12:30:45", "12:30: 45", False),
        ("1:2", "1: 3", False),
        ("1,2", "1, 2", False),
    ],
)
def test_the_blank_after_a_colon_is_free_but_a_time_is_one_quantity(gold, page, ok):
    assert _found_words(gold, f"<p>{page}</p>") is ok


@pytest.mark.parametrize(
    "page",
    [
        "<p>AB 12</p><p>14 CD</p>",
        "<p>AB 12<br>14 CD</p>",
        "<p>AB 12\n14 CD</p>",
        "<ul><li>AB 12</li><li>14 CD</li></ul>",
        "<div>AB 12</div><div>14 CD</div>",
        "<p>AB 12 14 CD</p>",
    ],
)
def test_a_break_between_two_numbers_is_the_gold_blank(page):
    assert _found_words("AB 12 14 CD", page)


def test_the_real_case():
    page = "<p>EC-87/NAT.12</p><p>14 March 2018</p><p>ENGLISH only</p>"
    assert _found_words("EC-87/NAT.12 14 March 2018 ENGLISH only", page)


@pytest.mark.parametrize(
    "page",
    ["<p>AB 12</p><p>14 CD</p>", "<p>AB 12<br>14 CD</p>", "<ul><li>AB 12</li><li>14 CD</li></ul>"],
)
def test_a_gold_without_a_blank_is_not_met_by_a_break(page):
    assert not _found_words("AB 1214 CD", page)


@pytest.mark.parametrize(
    "page",
    ["<p>AB 12</p><p>15 CD</p>", "<p>AB 13</p><p>14 CD</p>", "<p>AB 12</p><p>1 CD</p>"],
)
def test_a_changed_digit_still_fails(page):
    assert not _found_words("AB 12 14 CD", page)


def test_a_unit_binds_across_a_line_break_and_not_across_a_block_break():
    assert not _found_words("10 kg", "<p>10</p><p>kg</p>")
    assert _found_words("10 kg", "<p>10<br>kg</p>")


@pytest.mark.parametrize("page", ["<p>12</p><p>500</p>", "<p>Page 12</p><p>500 items</p>"])
def test_a_break_does_not_join_one_grouped_number(page):
    assert not _found_words("12 500", page)


@pytest.mark.parametrize("page", ["<p>12<br>500</p>", "<p>12\n500</p>"])
def test_a_line_break_still_does(page):
    assert _found_words("12 500", page)


# --- Sign-break join law


_SIGN_BREAKS = (
    "<p>{s}<br>{n}</p>",
    "<p>{s}</p><p>{n}</p>",
    "<div>{s}</div><div>{n}</div>",
    "<ul><li>{s}</li><li>{n}</li></ul>",
)


@settings(deadline=None)
@given(
    sign=st.sampled_from(["+", "−", "±"]),
    shape=st.sampled_from(_SIGN_BREAKS),
    num=st.sampled_from(["0.687", "5", "2.5", "12", "42"]),
    cell=st.booleans(),
)
@example(sign="−", shape="<p>{s}<br>{n}</p>", num="0.687", cell=False)
def test_a_break_after_a_sign_is_the_gold_blank(sign, shape, num, cell):
    """Spaced `sign num` matches across a break at k=0; unspaced fails at k=0, passes at k=1."""
    page = shape.format(s=sign, n=num)
    assert _found_words(f"{sign} {num}", page, k=0, cell=cell)
    assert not _found_words(f"{sign}{num}", page, k=0, cell=cell)
    assert _found_words(f"{sign}{num}", page, k=1, cell=cell)
    assert not _found_words("−0.687", "<p>− 0.687</p>", k=0, cell=cell)


@pytest.mark.parametrize("shape", _SIGN_BREAKS)
@pytest.mark.parametrize("sign", ["-", "–"])
def test_a_hyphen_is_a_sign_in_a_cell(sign, shape):
    assert _found_words(f"{sign} 0.40", shape.format(s=sign, n="0.40"), cell=True)


@pytest.mark.parametrize("shape", _SIGN_BREAKS)
@pytest.mark.parametrize("sign", ["-", "–"])
def test_a_hyphen_in_text_stays_a_dash_with_a_blank(sign, shape):
    assert _found_words(f"{sign} 5", shape.format(s=sign, n="5"))


@pytest.mark.parametrize("cell", [False, True])
@pytest.mark.parametrize(
    "page",
    ["<p>−<br>0.688</p>", "<p>+<br>0.687</p>", "<p>0.687</p>", "<p>−</p><p>0.68</p>"],
)
def test_another_number_or_sign_fails(page, cell):
    assert not _found_words("− 0.687", page, cell=cell)


@pytest.mark.parametrize(
    ("gold", "page"),
    [("+", "<p>+</p><p>12</p>"), ("−", "<p>−</p><p>0.687</p>"), ("-", "<p>-</p><p>5</p>")],
)
def test_the_join_is_add_only(gold, page):
    assert _found_words(gold, page)
    assert _found_words(gold, page, cell=True)


# --- Currency-break join law


_CURRENCY_SPLITS = [
    "<table><tr><td>{s}</td><td>{n}</td></tr></table>",
    "<p>{s}</p><p>{n}</p>",
    "<div>{s}</div><div>{n}</div>",
    "<ul><li>{s}</li><li>{n}</li></ul>",
]


@pytest.mark.parametrize("shape", _CURRENCY_SPLITS)
@pytest.mark.parametrize("sign", ["$", "€", "£", "¥"])
def test_a_break_between_the_sign_and_its_number_is_the_gold_blank(shape, sign):
    assert _found_words(f"{sign} 422,091", shape.format(s=sign, n="422,091"))
    assert _found_words(f"{sign} 422,091", "<p>Total</p>" + shape.format(s=sign, n="422,091") + "<p>x</p>")


def test_the_break_may_have_words_around_it():
    row = "<table><tr><td>Total</td><td>$</td><td>422,091</td><td>x</td></tr></table>"
    assert _found_words("Total $ 422,091 x", row)
    assert _found_words("Total $ 422,091 x", "<p>Total $</p><p>422,091 x</p>")


def test_the_real_case_four_amounts_in_a_row():
    row = "".join(f"<td>$</td><td>{n}</td>" for n in ("422,091", "413,590", "429,180", "406,998"))
    assert _found_words("$ 422,091 $ 413,590 $ 429,180 $ 406,998", f"<table><tr>{row}</tr></table>")


@pytest.mark.parametrize("shape", _CURRENCY_SPLITS[1:])
def test_a_gold_with_no_blank_is_not_met_by_a_block_break(shape):
    assert not _found_words("$422,091", shape.format(s="$", n="422,091"))


def test_a_cell_seam_between_the_sign_and_its_number_is_free_both_ways():
    assert _found_words("$422,091", _CURRENCY_SPLITS[0].format(s="$", n="422,091"))


@pytest.mark.parametrize("shape", _CURRENCY_SPLITS)
def test_another_number_or_another_currency_fails(shape):
    assert not _found_words("$ 422,091", shape.format(s="$", n="422,092"))
    assert not _found_words("$ 422,091", shape.format(s="€", n="422,091"))
    assert not _found_words("€ 422,091", shape.format(s="$", n="422,091"))


def test_the_page_written_in_one_string_is_unchanged():
    assert _found_words("$ 422,091", "<p>$ 422,091</p>")
    assert _found_words("$422,091", "<p>$ 422,091</p>")
    assert _found_words("$422,091", "<p>$422,091</p>")


def test_a_br_is_no_such_break():
    assert not _found_words("$ 422,091", "<p>$<br>422,091</p>")


def test_a_break_before_a_signed_number_or_a_word_is_no_currency_prefix():
    assert not _found_words("$ -5", "<p>$</p><p>5</p>")
    assert not _found_words("$ 5", "<p>$</p><p>five</p>")


# --- Gated join-site equivalence & caching


_BOTH = frozenset({"currency_join", "sign_join"})
_PIECES = ["$", "-", "−", "+", ".", "A", "€", "＄"]
_BREAKS = ["", "<br>", "</p><p>", " "]
_NUMBERS = ["422,091", "0.687", "12", "x", "3²"]


def _windows_with_sites(page: str, gold: str, point: str, sites):
    out = chain.tokens_of_output(page)
    original = chain.align.join_sites
    chain.align.join_sites = lambda tokens: sites(tokens)
    try:
        with chain.page_run():
            return chain.windows(chain.tokens_of_gold(gold), out, point)
    finally:
        chain.align.join_sites = original


def test_gated_joins_find_the_windows_of_every_join_read_everywhere():
    golds = ["$ 422,091", "- 0.687", "− 0.687", "422,091", "Total", "A 12", "+ 12"]
    for (sign, brk, num), gold in itertools.product(itertools.product(_PIECES, _BREAKS, _NUMBERS), golds):
        page = f"<p>Total {sign}{brk}{num} and more text.</p>"
        for point in (chain.CASED, chain.WORDS):
            both = _windows_with_sites(page, gold, point, lambda t: _BOTH)
            with witness_check(locals()):
                assert _windows_with_sites(page, gold, point, chain.align.join_sites) == both, (
                    page,
                    gold,
                    point,
                )


def test_a_join_still_reads_where_the_output_has_its_place():
    assert chain.join_sites(chain.tokens_of_output("<p>Total $</p><p>422,091</p>")) == {"currency_join"}
    assert chain.join_sites(chain.tokens_of_output("<p>Total −<br>0.687</p>")) == {"sign_join"}
    assert not chain.join_sites(chain.tokens_of_output("<p>Total.</p><p>12</p>"))
    assert chain.windows(
        chain.tokens_of_gold("$ 422,091"), chain.tokens_of_output("<p>$</p><p>422,091</p>"), chain.WORDS
    )


def test_a_page_without_a_place_for_a_join_builds_its_cells_once_per_point(monkeypatch):
    out = chain.tokens_of_output("<p>entry.</p><p>12</p>" * 60)
    gold = chain.tokens_of_gold("entry")
    original = chain.align.build.cells
    builds = []

    def counted(tokens, point, **kwargs):
        if not kwargs["gold"]:
            used = {
                name
                for flag, name in (
                    (kwargs.get("currency_join"), "currency_join"),
                    (kwargs.get("sign_join"), "sign_join"),
                )
                if flag
            }
            builds.append(frozenset(used))
        return original(tokens, point, **kwargs)

    monkeypatch.setattr(chain.align.build, "cells", counted)
    with chain.page_run():
        assert chain.windows(gold, out, chain.WORDS)
    assert builds and not any(builds)


# --- Joins read through a drawn bullet


_BULLET_SIGNS = ["$", "\u20ac", "-", "\u2212", "+", "\u00a3"]
_BULLET_LISTS = [
    "<ul><li>{x}</li></ul>",
    "<ol><li>{x}</li></ol>",
    "<ul><li>{x}</li><li>{x}</li></ul>",
    "<p>{x}</p>",
]
_BULLET_NUMBERS = ["5", "0.687", "1,240", "12"]
_BULLET_LEADS = ["", "a "]


@pytest.mark.parametrize(
    "lead, sign, number, wrap",
    list(itertools.product(_BULLET_LEADS, _BULLET_SIGNS, _BULLET_NUMBERS, _BULLET_LISTS)),
)
def test_a_sign_meets_the_number_of_the_next_item_as_it_meets_it_in_a_paragraph(lead, sign, number, wrap):
    page = f"<p>{lead}{sign}</p>" + wrap.format(x=number)
    plain = f"<p>{lead}{sign}</p><p>{number}</p>"
    for claim in (f"{sign}{number}", f"{sign} {number}", number):
        if sign == "-" and claim.startswith("- ") and "<ul>" in wrap:
            continue
        assert _present(claim, page) is _present(claim, plain), (claim, page)


def test_a_page_with_two_signs_and_two_lists_reads_as_it_does_with_paragraphs():
    page = "<p>$</p><ul><li>5</li><li>6</li></ul><p>$</p><ul><li>7</li></ul>"
    plain = "<p>$</p><p>5</p><p>6</p><p>$</p><p>7</p>"
    for claim in ("$5", "$ 5", "$7", "$ 7", "5", "6", "7", "$ 5 6", "6 $ 7"):
        assert _present(claim, page) is _present(claim, plain), claim


# --- Digit cell seams across table cells


_CELLS = "<table><tr><td>{}</td><td>{}</td></tr></table>"


def _found_claim(arg, page):
    return text_claims.found(arg, views.html(page))[0]


@pytest.mark.parametrize("gold", ["123 456", "12 34", "1 000", "999 100", "2 345"])
@pytest.mark.parametrize(
    "make",
    [
        lambda a, b: _CELLS.format(a, b),
        lambda a, b: f"<p>{a}<br>{b}</p>",
        lambda a, b: f"<p>{a} {b}</p>",
    ],
)
def test_a_text_claims_ascii_spaced_digits_are_found_across_cells_and_lines(gold, make):
    a, b = gold.split(" ")
    assert _found_claim(Text(gold, 0), make(a, b))


def test_the_row_of_the_panel_in_three_cells():
    gold = "VITAMIN B12 352 200-1100 pg/mL"
    page = "<table><tr><td>VITAMIN B12</td><td>352</td><td>200-1100 pg/mL</td></tr></table>"
    assert _found_claim(Text(gold, 0), page)
    assert _found_claim(Text(gold, 0), f"<p>{gold}</p>")
    assert _found_claim(Text(gold, 0, exact_case=True), page)


def test_the_cells_still_do_not_join_into_one_number_or_swap_places():
    assert not _found_claim(Text("123456", 0), _CELLS.format("123", "456"))
    assert not _found_claim(Text("123 456", 0), _CELLS.format("456", "123"))
    assert not _found_claim(Text("123 456", 0), _CELLS.format("123", "457"))
    assert not _found_claim(Text("123 456", 0), "<table><tr><td>123</td></tr><tr><td>456</td></tr></table>")


@pytest.mark.parametrize("gold", ["123\u00a0456", "123\u2009456", "123\u202f456"])
def test_a_gold_grouped_by_a_no_break_or_thin_space_is_not_found_across_cells(gold):
    assert not _found_claim(Text(gold, 0), _CELLS.format("123", "456"))
    assert _found_claim(Text(gold, 0), f"<p>{gold}</p>")


def test_a_number_claim_is_not_found_across_cells():
    grouped = "123\u00a0456"
    assert not _found_claim(Number(grouped), _CELLS.format("123", "456"))
    assert _found_claim(Number(grouped), "<p>123\u00a0456</p>")
    assert not repeat.repeat(repeat.Repeat(Number(grouped), 1), views.html(_CELLS.format("123", "456")))[0]
    assert repeat.repeat(repeat.Repeat(Text("123 456", 0), 1), views.html(_CELLS.format("123", "456")))[0]


# --- A hyphen at the end of a block is no wrap (laws.md blank cost: a wrap joins only inside one block)

_BLOCK_JOINS = ["<p>{a}</p>\n\n<p>{b}</p>", "<p>{a}</p><p>{b}</p>", "<div>{a}</div><div>{b}</div>"]


@pytest.mark.parametrize("join", _BLOCK_JOINS)
@pytest.mark.parametrize(
    ("end", "start"),
    [("SIR-", "JUST A LINE"), ("sir-", "just a line"), ("Sir-", "just a line"), ("СЭР-", "ЛИШЬ СТРОКА")],
)
def test_the_text_after_a_block_ending_hyphen_is_found_whole(join, end, start):
    # the repro: a claim that starts the second block is found whatever the case of the hyphenated word
    assert _present(start, join.format(a=end, b=start + " OF GOOD WISHES"))
    assert _present(start + " OF GOOD", join.format(a=end, b=start + " OF GOOD WISHES"))


@pytest.mark.parametrize("join", _BLOCK_JOINS)
def test_the_text_after_a_block_ending_hyphen_still_fails_when_it_differs(join):
    page = join.format(a="SIR-", b="JUST A LINE OF GOOD WISHES")
    assert not _present("JUST A LINE OF GOOD WISHEZ", page)
    assert not _present("JUST A LINE OF BAD WISHES", page)
    assert not _present("DEAR JUST A LINE", page)  # (the first block's word does not join the second's)


@pytest.mark.parametrize("join", _BLOCK_JOINS)
def test_a_word_is_not_wrapped_across_a_block_break(join):
    page = join.format(a="develop-", b="ers of it")
    assert not _present("developers", page)  # (the seam is a charged blank, not a free join)
    assert _present("developers", page, 2)
    assert _present("ers of it", page)  # (the second half is a word of its own)
    assert _present("ers of it", "<p>develop-<br>ers of it</p>") is False  # (a line wrap keeps it one word)


# --- A marker at the start of a table cell is in its cell's group (D12; chain.md `cell_windows`)

_ROW_BEFORE = [
    "<table><tr><td>Foo</td></tr><tr><td>{c}</td></tr></table>",
    "<table><tr><td>Foo</td></tr></table><p>{c}</p>",
    "<table><tr><td>Foo</td><td>x</td></tr><tr><td>y</td><td>{c}</td></tr></table>",
    "<table><tr><td>Foo</td></tr><tr><td>x</td></tr><tr><td>{c}</td></tr></table>",
    "<table><tr><td>Foo<br>{c}</td></tr></table>",
    "<table><tr><td>{c}</td></tr><tr><td>Foo</td></tr></table>",
    "<p>Foo</p><p>{c}</p>",
]


@pytest.mark.parametrize("page", _ROW_BEFORE)
@pytest.mark.parametrize("marker", ["3.", "3)", "A.", "-", "•"])
def test_a_cell_that_starts_with_a_marker_is_found_after_any_content(page, marker):
    # a claim that passes in a paragraph by itself passes in a cell after other content
    claim = f"{marker} Wind direction across incident"
    assert _present(claim, f"<p>{claim}</p>")
    assert _present(claim, page.format(c=claim + " Away"))
    assert _present(claim + " Away", page.format(c=claim + " Away"))


@pytest.mark.parametrize("page", _ROW_BEFORE)
def test_a_cell_that_starts_with_a_marker_still_fails_when_it_differs(page):
    cell = page.format(c="3. Wind direction Away")
    assert not _present("4. Wind direction Away", cell)  # (a numeral is never edited)
    assert not _present("3. Wind direction Awaz", cell)
    assert not _present("- Wind direction Away", cell)  # (a symbol marker is not a numbered one)


# --- A saltillo is an apostrophe (laws.md quotes fold; reader.md word-inner marks)


@pytest.mark.parametrize("mark", ["'", "’", "ʼ", "ꞌ", "Ꞌ"])
@pytest.mark.parametrize("other", ["'", "’", "ʼ", "ꞌ", "Ꞌ"])
@pytest.mark.parametrize("exact", [False, True])
def test_every_apostrophe_reads_as_every_other_inside_a_word(mark, other, exact):
    claim = schema.Present(schema.Text(f"na{mark}ko Pa{mark}ulus", 0, exact_case=exact))
    assert text_claims.present(claim, views.html(f"<p>na{other}ko Pa{other}ulus</p>"))[0]


@pytest.mark.parametrize("stays", ["ʻ", "ˈ", "‚", "ʾ", ""])
def test_an_okina_a_stress_mark_or_no_apostrophe_is_still_another_spelling(stays):
    claim = schema.Present(schema.Text("naꞌko", 0))
    assert not text_claims.present(claim, views.html(f"<p>na{stays}ko</p>"))[0]


_WITHIN = ["<p>develop-<br>ers of it</p>", "<p>develop-\ners of it</p>", "<p>develop- ers of it</p>"]


@pytest.mark.parametrize("within", _WITHIN)
def test_a_hyphen_wrap_inside_one_block_still_joins(within):
    # the other direction of the block-break relation: inside one block the word is wrapped and joins
    assert _present("developers of it", within)
    assert _present("develop-ers of it", within)
    assert not _present("ers of it", within)  # (a half of a wrapped word is no word edge)
    across = "<p>develop-</p><p>ers of it</p>"
    assert not _present("developers of it", across)  # (across blocks it is two words)
    assert _present("ers of it", across)
