"""`present` text, number, and absent laws: budgets, boundaries, footnote marks, `exact_case`, and number
arg forms (docs/scoring/present-text.md, present-number.md, present-absent.md)."""

import pytest

from omni_parse_bench import chain, score
from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import numtext as numbers
from omni_parse_bench.scorers.unit_tests import lint, schema, text_claims
from omni_parse_bench.scorers.unit_tests import runners as R
from omni_parse_bench.scorers.unit_tests import tests as gold


def html(s: str) -> views.Html:
    return views.html(s)


H = "Johnathan Quincy Smithers"


def _absent_gold(content, settings=None) -> tuple[gold.Test, ...]:
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "absent",
                    "output_type": "html",
                    "derivation": "rendered_source",
                    "tags": [],
                    "args": {"content": content},
                    "settings": {} if settings is None else settings,
                }
            ]
        },
    )


def _absent_verdict(page: str, text: str = H, md: int = 3) -> tuple[bool, str]:
    r = score({"html": page}, _absent_gold({"text": text, "max_diffs": md}))[0]
    return r.result == "pass", r.why


# ------------------------------------------------------------------------------------------- absent


def test_the_loader_takes_a_text_arg():
    [t] = _absent_gold({"text": H, "max_diffs": 5})
    assert t.params == schema.Absent(schema.Text(H, 5))
    assert gold.arg_kinds("present", t.args) == ("text",)


@pytest.mark.parametrize(
    "content, settings, why",
    [
        ({"text": H, "max_diffs": 7}, None, "at most 6"),
        ({"text": "Smither", "max_diffs": 0}, None, "at least 2 words"),
        ({"text": "Smith..", "max_diffs": 0}, None, "at least 2 words"),
        ({"text": H, "max_diffs": 0, "exact_case": True}, None, "exact_case"),
        ({"text": H, "max_diffs": 0, "place": [[0, 0, 1, 1]]}, None, "place"),
        ({"number": "4417123456789113"}, None, "text arg"),
        ({"text": H, "max_diffs": 0}, {"absent": True, "blank_after": True}, "settings"),
        ({"text": H, "max_diffs": 0}, {"absent": "yes"}, "settings"),
    ],
)
def test_the_loader_refuses_what_is_not_a_specific_reading_or_a_text_arg(content, settings, why):
    with pytest.raises(ValueError, match=why):
        _absent_gold(content, settings)


def test_the_loader_needs_content():
    with pytest.raises(ValueError, match="needs args"):
        gold.parse(
            "p",
            {
                "tests": [
                    {
                        "id": "a",
                        "test_type": "present",
                        "output_type": "html",
                        "derivation": "rendered_source",
                        "tags": [],
                        "args": {},
                        "settings": {},
                    }
                ]
            },
        )


ABSENT_PAGES = [
    "<p>x</p>",
    "<p>Patient name:</p>",
    "<p>Patient name: ████</p>",
    "<p>Patient name: [REDACTED]</p>",
    f"<p>Patient name: {H}</p>",
    "<p>Patient name: Jonathan Quincy Smithers</p>",
    "<p>Patient name: John Smith</p>",
    f"<p>{H.upper().replace(' ', '')}</p>",
    f"<table><tr><td>{H}</td></tr></table>",
    "<p>Johnathan</p><p>Quincy Smithers</p>",
    "<p>Johnathan Quincy Smith-</p><p>ers</p>",
    f"<p>x</p><p>{H}</p><p>{H}</p>",
]


@pytest.mark.parametrize("page", ABSENT_PAGES)
@pytest.mark.parametrize("md", [0, 3, 6])
def test_absent_is_not_present_on_a_page_without_images(page, md):
    k_a = text_claims.absent_budget(H)
    present = text_claims.present(schema.Present(schema.Text(H, k_a)), html(page))[0]
    assert _absent_verdict(page, md=md)[0] is not present


@pytest.mark.parametrize(
    "page",
    [
        f"<img alt='{H}'>",
        f"<p>x</p><img src='a.png' alt=\"Patient: {H}\" />",
        f"<figure><img alt='{H}'><figcaption>Fig. 1</figcaption></figure>",
    ],
)
def test_an_image_description_is_not_read_though_present_reads_it(page):
    assert not text_claims.present(schema.Present(schema.Text(H, 3)), html(page))[0]
    assert _absent_verdict(page + "<p>Fig. 1</p>") == (True, "")
    assert _absent_verdict(page)[0]
    assert not _absent_verdict(page + f"<p>{H}</p>")[0]


def test_markdown_image_syntax_in_html_is_text_present_reads():
    assert text_claims.present(schema.Present(schema.Text(H, 3)), html(f"<p>![{H}](a.png)</p>"))[0]


def test_an_image_is_a_hard_edge_for_absent_as_for_present():
    page = f"<p>Before</p><img alt='{H}'><p>{H}</p>"
    assert not _absent_verdict(page)[0]
    across = "<p>alpha beta <img alt='x'> gamma delta</p>"
    claim = schema.Text("alpha beta gamma delta", 0)
    found = text_claims.present(schema.Present(claim), html(across))[0]
    assert text_claims.absent(schema.Absent(claim), html(across))[0] is not found


@pytest.mark.parametrize(
    "page",
    [
        f"<p>Patient name: {H}</p>",
        "<p>Patient name: Jonathan Quincy Smithers</p>",
        f"<table><tr><td>Patient name:</td><td>{H}</td></tr></table>",
        f"<p>{H.upper()}</p>",
        f"<ul><li>{H}</li></ul>",
    ],
)
def test_the_reading_fails_wherever_the_visible_text_holds_it(page):
    assert _absent_verdict(page) == (
        False,
        "'Johnathan Quincy Smithers' found, a reading the page does not print",
    )


@pytest.mark.parametrize(
    "page",
    [
        "<p>Patient name:</p>",
        "<p>Patient name: ████</p>",
        "<p>Patient name: John Smith</p>",
        "<p>Johnathan</p><p>Signed by Quincy Smithers</p>",
    ],
)
def test_what_is_not_the_reading_passes(page):
    assert _absent_verdict(page) == (True, "")


def test_numbers_are_exact_at_any_budget():
    acct = "Account number 4417 1234 5678 9113"
    assert not _absent_verdict(f"<p>{acct}</p>", acct, 2)[0]
    assert _absent_verdict("<p>Account number 4417 1234 5678 9112</p>", acct, 2)[0]
    assert not _absent_verdict("<p>Acount numbr 4417 1234 5678 9113</p>", acct, 2)[0]


def test_the_budget_reaches_a_near_copy_and_no_further():
    k_a = text_claims.absent_budget(H)
    assert k_a == 6
    for md in (0, 1, 3, 6):
        assert not _absent_verdict("<p>Jonathan Quincy Smither</p>", md=md)[0]
        assert not _absent_verdict("<p>Jon Quincy Smithers</p>", md=md)[0]
        assert _absent_verdict("<p>Jon Quincy Smither</p>", md=md)[0]


def test_a_collision_check_finds_the_reading_in_any_order_the_page_admits():
    sign = schema.Text("North station opens Tuesday", 3)
    assert lint.absent_collisions(["Opens Tuesday\nNorth station", "North station\nOpens Tuesday"], sign) == [
        1
    ]
    assert lint.absent_collisions(["Opens Tuesday\nNorth station"], sign) == []
    assert lint.absent_collisions(
        ["NorthStationOpensTuesday", "North sta-\ntion opens Tuesday", "Nort station opens Tusday"], sign
    ) == [0, 1, 2]


# ------------------------------------------------------------------------------------------- number arg forms


ACCEPTED = [
    "5",
    "-5",
    "−5",
    "5%",
    "$5",
    "$50.00",
    "€5",
    "(5)",
    "5.",
    "5,",
    "0.5",
    "1,000",
    "1 000",
    "1.000",
    "1,000.50",
    "1.000,50",
    "-4.8%",
    "1,240.00",
    "1\u00a0234",
    "1\u202f234",
    "٣",
    "١٢٣",
    "۱۲۳",
    "१०.५",
    "២០១៤",
    "১.৪",
    "１２",
]
REJECTED = [
    ".5",
    "-.5",
    "$.50",
    "+5",
    "1,5",
    "1,2",
    "16,17",
    "12,34,56",
    "1 234,56",
    "5 %",
    "5kg",
    "1.2E-5",
    "1e5",
    "10²",
    "1/2",
    "12。34",
    "",
    "1٣",
    "٣1",
    "1,٠٠٠.5٥",
    "٣२",
]


def _valid_number(text: str) -> bool:
    check, _ = R.VALID_PRESENT
    return check(schema.Present(schema.Number(text)))


@pytest.mark.parametrize("form", ACCEPTED)
def test_a_canonical_written_number_is_a_valid_number_argument(form):
    assert _valid_number(form), form


@pytest.mark.parametrize("form", REJECTED)
def test_any_other_form_is_refused_as_a_number_argument(form):
    assert not _valid_number(form), form


def test_a_number_argument_uses_one_digit_script_and_is_read_as_spelled():
    assert numbers.number("١٢٣").core == "١٢٣" and numbers.number("१०.५").core == "१०.५"
    assert numbers.number("1٣") is None and numbers.number("٣2") is None
    assert numbers.number("1\u00a0234") == numbers.number("1 234") == numbers.number("1\u202f234")


@pytest.mark.parametrize(
    "gold, page, expected",
    [
        ("١٢٣", "١٢٣", True),
        ("١٢٣", "123", False),
        ("123", "١٢٣", False),
        ("١٢٣", "۱۲۳", False),
        ("१०.५", "१०.५", True),
        ("१०.५", "10.5", False),
        ("២០១៤", "២០១៤", True),
        ("២០១៤", "2014", False),
        ("১.৪", "১.৪", True),
        ("১.৪", "1.4", False),
        ("1,234", "1\u00a0234", False),
    ],
)
def test_a_native_digit_number_matches_its_own_spelling_and_fails_on_ASCII_and_on_another_script(
    gold, page, expected
):
    from metamorphic.gate1 import number, para

    assert number(gold, para(page)) is expected


# ------------------------------------------------------------------------------------------- present & number


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        " ",
        "(",
        "[",
        "-",
        "+",
        "−",
        "±",
        "$",
        "£",
        "€",
        "¥",
        "<",
        "=",
        "≈",
        "~",
        "×",
        "/",
        ":",
        "_",
    ],
)
@pytest.mark.parametrize("dot", ["·", "∙"])
def test_a_leading_raised_decimal_point_does_not_match_a_full_stop(prefix, dot):
    raised, point = f"{prefix}{dot}2480550383", f"{prefix}.2480550383"
    assert chain.fold_text(raised) != chain.fold_text(point)
    for k in (0, 1):
        assert not text_claims.found(schema.Text(raised, k), html(f"<p>{point}</p>"))[0]
        assert not text_claims.found(schema.Text(point, k), html(f"<p>{raised}</p>"))[0]


@pytest.mark.parametrize("text", ["太原·2020", "A·1", "太原∙2020", "A∙1", "(a)·1", "x)·2", "x]·2"])
def test_a_middle_dot_after_a_letter_is_not_a_decimal_point(text):
    assert chain.fold_text(text) == text.lower()
    assert not text_claims.found(
        schema.Text(text, 0), html(f"<p>{text.replace('·', '.').replace('∙', '.')}</p>")
    )[0]


def test_present_allows_exactly_the_edits_it_says():
    assert text_claims.present(schema.Present(schema.Text("a" * 39, 2)), html("<p>" + "a" * 37 + "bb</p>"))[0]
    assert not text_claims.present(
        schema.Present(schema.Text("a" * 39, 1)), html("<p>" + "a" * 37 + "bb</p>")
    )[0]


@pytest.mark.parametrize(
    "gold, page, edits",
    [
        ("lorem ipsum dolor sit amet", "lorem izpsum dolqor sit amjet", 3),
        ("lorem ipsum dolor sit amet", "lorem ipsum dolor sit a", 3),
        ("lorem ipsum dolor sit amet", "lorem ipsu dolr sit amet", 2),
        ("lorem ipsum", "abc xxxem ipsum", 3),
        ("lorem ipsum", "lorem ipxxx abc", 3),
        ("abcdefgh", "zz acdebfgh zz", 2),
        ("britian", "a britain b", 1),
        ("total", "otatl", 2),
    ],
)
def test_present_needs_one_edit_per_edit_at_any_place(gold, page, edits):
    def passes(k):
        return text_claims.present(schema.Present(schema.Text(gold, k)), html(f"<p>{page}</p>"))[0]

    assert passes(edits)
    assert not passes(edits - 1)


@pytest.mark.parametrize(
    "needle, text, passes",
    [
        ("3 Park Street, Boston, Mass.", "13 Park Street, Boston, Mass.", False),
        ("10 000", "10 0000", False),
        ("05/21/2025", "1205/21/2025", False),
        ("МФО 313399", "МФО 31339969035", False),
        ("1,000", "21,000", False),
        ("1,000", "x 1.1,000", False),
        ("5", "+5", False),
        ("5", "\u22125", False),
        ("12", "12.5", False),
        ("12", "12,5", False),
        ("3 Park Street", "13 Park Street and 3 Park Street", True),
        ("3 Park Street", "3 Park Street and 13 Park Street", True),
        ("-5", "x-5", False),
        ("5", "x-5", True),
        ("5", "a +5", False),
        ("12", "12. Next", False),
        ("12", "ref 12, next", True),
        ("park street 3", "park street 31", False),
        ("Park Street", "Spark Streets", False),
        ("abc 12", "xabc 12", False),
        ("3 Park Street, Boston, Mass.", "3 Park Street, Boston, Mass.", True),
    ],
)
def test_an_exact_match_is_not_cut_out_of_a_longer_number(needle, text, passes):
    assert text_claims.present(schema.Present(schema.Text(needle, 0)), html(f"<p>{text}</p>"))[0] is passes


@pytest.mark.parametrize(
    "needle, text, passes",
    [
        ("7777777 77", "id 7777777777777777777 x", False),
        ("7777777 77", "id 7777777 77 x", True),
        ("26a. Provide", "512 6a. provide", False),
        ("35 \u00b1 6", "35 \u00b1 6 33 \u00b1 8", True),
        ("305357", "3 0 5 3 5 7", True),
        ("305357", "x 3 0 5 3 5 7 y", True),
    ],
)
def test_a_squeezed_match_is_not_glued_to_the_digits_around_it(needle, text, passes):
    assert text_claims.present(schema.Present(schema.Text(needle, 0)), html(f"<p>{text}</p>"))[0] is passes


def test_a_number_is_strict_on_digits_and_separators():
    v = html("<p>total 1 234 567,89 EUR and 1,234,567.89 USD</p>")
    assert text_claims.found(schema.Number("1,234,567.89"), v)[0]
    assert not text_claims.found(schema.Number("1,234,567.89"), html("<p>total 1,234,567.891 USD</p>"))[0]
    assert text_claims.found(schema.Number("1,234,567.89"), html("<p>total 1,234,567.89 and more</p>"))[0]
    assert not text_claims.found(schema.Number("1,234,567.80"), v)[0]
    assert not text_claims.found(schema.Number("1,234,567.89"), html("<p>total 1 234 567,89 EUR</p>"))[0]


@pytest.mark.parametrize(
    "gold, text, passes",
    [
        ("1,240", "1,240", True),
        ("1,240", "1240", False),
        ("1,240", "1 240", False),
        ("1,240", "1.240", False),
        ("1240", "1,240", False),
        ("1 240", "1\u202f240", False),
        ("12.5", "12,5", False),
        ("8.455", "8.455", True),
        ("8.455", "score 8.455.", True),
        ("8.455", "8,455", False),
        ("8.455", "18.455", False),
        ("8.455", "8.4551", False),
        ("-4.8%", "(\u20134.8 %)", True),
        ("1,240.00", "$1,240.00", True),
        ("1,240.00", "$1,240.001", False),
    ],
)
def test_a_number_matches_separators_as_the_gold_writes_them(gold, text, passes):
    assert R.VALID["present"][0](schema.Present(schema.Number(gold)))
    assert text_claims.found(schema.Number(gold), html(f"<p>{text}</p>"))[0] is passes


@pytest.mark.parametrize(
    "gold, text, passes",
    [
        ("12.5", "12.5.7", False),
        ("12.5", "12.5,3", False),
        ("12.5", "12,5,3", False),
        ("12.5", "total 12.5", True),
        ("12.5", "12.5. Next", True),
        ("12.5", "(12.5)", True),
        ("12.5", "12.5, then", True),
        ("12.5", "12.55", False),
        ("12", "12.5", False),
        ("12", "12.5.7", False),
        ("12", "12. Next", False),
    ],
)
def test_a_number_is_not_cut_out_of_a_longer_decimal(gold, text, passes):
    assert text_claims.found(schema.Number(gold), html(f"<p>{text}</p>"))[0] is passes


def test_a_number_keeps_sign_and_percent():
    v = html("<p>change 4.8% and 12.5</p>")
    assert text_claims.found(schema.Number("4.8%"), v)[0]
    assert not text_claims.found(schema.Number("-4.8%"), v)[0]
    assert not text_claims.found(schema.Number("12.5%"), v)[0]




@pytest.mark.parametrize(
    "token, core",
    [
        ("1,240.00", "1240.00"),
        ("(39%)", "39"),
        ("12,345", "12345"),
        ("4.500", "4.500"),
        ("8.455", "8.455"),
        ("0,250", "0.250"),
        ("16,17", None),
        ("12,5", None),
    ],
)
def test_number_reads_separators(token, core):
    n = numbers.number(token)
    assert (n.core if n else None) == core




@pytest.mark.parametrize(
    "gold, output",
    [
        ("Smith and Jones", "<p>Smith[1] and Jones</p>"),
        ("Smith and Jones", "<p>Smith [12] and Jones</p>"),
        ("Smith and Jones", "<p>Smith[^a] and Jones</p>"),
        ("1,240 units", "<p>1,240[1] units</p>"),
        ("Smith", "<p>Smith[1]</p>"),
    ],
)
def test_a_bracketed_footnote_marker_inside_the_text_is_ignored(gold, output):
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), html(output))[0]


@pytest.mark.parametrize(
    "gold, output, passes",
    [
        ("[1] item", "<p>[1] item</p>", True),
        ("x[2] and y", "<p>x[2] and y</p>", True),
        ("x[2] and y", "<p>x and y</p>", False),
        ("Smith 2 and Jones", "<p>Smith[1] and Jones</p>", False),
        ("124", "<p>12[3]4</p>", False),
        ("12 4", "<p>12[3] 4</p>", False),
    ],
)
def test_a_footnote_marker_is_ignored_only_on_the_page_and_never_joins_digits(gold, output, passes):
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), html(output))[0] == passes


@pytest.mark.parametrize(
    "output, plain",
    [
        ("<p><sup>1</sup>1,240</p>", "<p>11,240</p>"),
        ("<p>Total<sup>1</sup>1,240</p>", "<p>Total11,240</p>"),
        ("<p><sup>1</sup><b>1,240</b></p>", "<p>1<b>1,240</b></p>"),
    ],
)
def test_a_raised_digit_glued_before_a_number_is_one_of_its_digits(output, plain):
    for number in ("1,240", "11,240"):
        assert (
            text_claims.found(schema.Number(number), html(output))[0]
            == text_claims.found(schema.Number(number), html(plain))[0]
        ), (output, number)
    assert not text_claims.found(schema.Number("1,240"), html(output))[0]


@pytest.mark.parametrize(
    "output", ["<p><sup>*</sup>1,240</p>", "<p><sup>1</sup> 1,240</p>", "<p>¹ 1,240</p>"]
)
def test_a_footnote_mark_set_apart_from_a_number_is_not_one_of_its_digits(output):
    assert text_claims.found(schema.Number("1,240"), html(output))[0]
    assert not text_claims.found(schema.Number("11,240"), html(output))[0]


def test_a_superscript_run_before_a_signed_number_is_no_left_operand_of_its_sign():
    raised = html("<p><sup>1</sup>-4.8%</p>")
    signed = html("<p>-4.8%</p>")
    for claim in ("-4.8%", "4.8%"):
        a = text_claims.found(schema.Number(claim), raised)[0]
        assert a == text_claims.found(schema.Number(claim), signed)[0], claim


@pytest.mark.parametrize(
    "gold, output",
    [
        ("Probiotic strains", "<p>Probiotic<sup>1</sup> strains</p>"),
        ("Smith and Jones", "<p>Smith<sup>12</sup> and Jones</p>"),
        ("Smith and Jones", "<p>Smith<sup>†</sup> and Jones</p>"),
        ("Smith and Jones", "<p>Smith<sup>**</sup> and Jones</p>"),
        ("Smith and Jones", "<p><b>Smith</b><sup class='fn'><a href='#n1'>1</a></sup> and Jones</p>"),
        ("Smith and Jones", "<p>Smith<sup>1</sup> and[2] Jones</p>"),
    ],
)
def test_a_footnote_mark_set_as_a_superscript_inside_the_text_is_ignored(gold, output):
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), html(output))[0]


def test_a_superscript_set_off_by_a_blank_is_a_token_of_its_own():
    page = html("<p>Smith <sup> 3 </sup> and Jones</p>")
    assert not text_claims.present(schema.Present(schema.Text("Smith and Jones", 0)), page)[0]


@pytest.mark.parametrize(
    "gold, output",
    [
        ("10 cells", "<p>10<sup>5</sup> cells</p>"),
        ("10 cells", "<p>10<b></b><sup>5</sup> cells</p>"),
        ("the place", "<p>the 1<sup>st</sup> place</p>"),
        ("x + y", "<p>$x^2 + y^2$</p>"),
        ("x + y", "<p>x² + y²</p>"),
        ("x + y", "<p><math>x^{2} + y^{2}</math></p>"),
    ],
)
def test_a_superscript_that_is_no_footnote_mark_still_counts(gold, output):
    assert not text_claims.present(schema.Present(schema.Text(gold, 0)), html(output))[0]


@pytest.mark.parametrize(
    "gold, output",
    [
        ("Smith and Jones", "<p>Smith<sup>a</sup> and Jones</p>"),
        ("H ion", "<p>H<sup>+</sup> ion</p>"),
    ],
)
def test_a_raised_run_with_no_digit_keeps_its_mark_role_and_may_be_dropped(gold, output):
    assert text_claims.present(schema.Present(schema.Text(gold, 0)), html(output))[0]


def test_a_superscript_digit_after_a_letter_is_a_mark_not_a_digit_of_a_present_text():
    assert text_claims.present(schema.Present(schema.Text("m2 area", 0)), html("<p>m<sup>2</sup> area</p>"))[
        0
    ]
    assert text_claims.order(text_claims.Order("x2", "y", 0), html("<p>x<sup>2</sup> then y</p>"))[0]


def test_a_squeezed_present_cut_out_of_a_longer_number_says_so():
    ok, why = text_claims.present(
        schema.Present(schema.Text("7777777 77", 0)), html("<p>id 7777777777777777777 x</p>")
    )
    assert not ok and why.endswith("'7777777 77' not found within 0 edits at Words")


@pytest.mark.parametrize("max_diffs", [0, 1])
@pytest.mark.parametrize(
    "needle, text",
    [
        ("Total: 40", "Total: 401"),
        ("Total: 40", "x Total: 40.5"),
    ],
)
def test_a_present_cut_out_of_a_longer_number_says_so(needle, text, max_diffs):
    ok, why = text_claims.present(schema.Present(schema.Text(needle, max_diffs)), html(f"<p>{text}</p>"))
    assert not ok and why.endswith(f"{needle!r} not found within {max_diffs} edits at Words")


@pytest.mark.parametrize("max_diffs", [0, 1])
def test_a_present_that_is_absent_still_says_not_found(max_diffs):
    ok, why = text_claims.present(
        schema.Present(schema.Text("Total: 40", max_diffs)), html("<p>Subtotal 99</p>")
    )
    assert not ok and why.endswith(f"'Total: 40' not found within {max_diffs} edits at Words")


@pytest.mark.parametrize(
    "text, passes",
    [
        ("<p>Totl: 40</p>", True),
        ("<p>Total: 400</p><p>Totl: 40</p>", True),
        ("<p>Totl: 40</p><p>Total: 400</p>", True),
        ("<p>Total: 400</p>", False),
        ("<p>Total: 400</p><p>Total: 41</p>", False),
    ],
)
def test_a_glued_copy_does_not_veto_a_fuzzy_match_elsewhere(text, passes):
    assert text_claims.present(schema.Present(schema.Text("Total: 40", 1)), html(text))[0] is passes


def test_a_squeezed_glued_copy_does_not_veto_a_fuzzy_match_elsewhere():
    page = "<p>word 123</p><p>ward 1 2</p>"
    assert text_claims.present(schema.Present(schema.Text("word 1 2", 1)), html(page))[0]
    assert not text_claims.present(schema.Present(schema.Text("word 1 2", 1)), html("<p>word 123</p>"))[0]


@pytest.mark.parametrize(
    "text, passes",
    [
        ("<p>40</p>", True),
        ("<p>400 40</p>", True),
        ("<p>400</p><p>40</p>", True),
        ("<p>4 0</p>", False),
        ("<p>400 4 0</p>", False),
        ("<p>400 4 0 0</p>", False),
        ("<p>4 0 0 40</p>", True),
        ("<p>400</p>", False),
        ("<p>4 00</p>", False),
        ("<p>1400</p>", False),
    ],
)
def test_a_glued_copy_does_not_veto_a_spaced_copy_elsewhere(text, passes):
    assert text_claims.present(schema.Present(schema.Text("40", 0)), html(text))[0] is passes


@pytest.mark.parametrize(
    "gold, page, exact, passes",
    [
        ("iPhone", "<p>Buy an iphone today</p>", False, True),
        ("iPhone", "<p>Buy an iphone today</p>", True, False),
        ("iPhone", "<p>Buy an iPhone today</p>", True, True),
        ("NASA", "<p>Nasa launched</p>", True, False),
        ("Co", "<p>CO</p>", True, False),
        ("Straße", "<p>straße</p>", True, False),
        ("école", "<p>école</p>", True, True),
        ("“Hello”", '<p>"Hello"</p>', True, True),
        ("Total due", "<p>Total   due:\n40</p>", True, True),
        ("Anglo-Saxon law", "<p>Anglo- saxon law</p>", True, False),
        ("Anglo-Saxon law", "<p>Anglo- Saxon law</p>", True, True),
        ("Anglo-Saxon law", "<p>Anglo- saxon law</p>", False, True),
        ("Xylophonic", "<p>Xylo- phonic</p>", True, True),
        ("Xylophonic", "<p>xylo- phonic</p>", True, False),
        ("Probiotic Bacteria", "<p>ProbioticBacteria</p>", True, False),
        ("Probiotic Bacteria", "<p>Probioticbacteria</p>", True, False),
        ("Probiotic Bacteria", "<p>Probioticbacteria</p>", False, False),
        ("Probiotic", "<p>Probiotic1</p>", True, False),
        ("Probiotic", "<p>probiotic1</p>", True, False),
        ("Smith and Jones", "<p>Smith[1] and Jones</p>", True, True),
        ("Smith and Jones", "<p>smith[1] and Jones</p>", True, False),
        ("Smith and Jones", "<p>smith[1] and Jones</p>", False, True),
        ("Smith and Jones", "<p>smith<sup>1</sup> and Jones</p>", True, False),
    ],
)
def test_present_exact_case_keeps_case_and_every_other_fold(gold, page, exact, passes):
    got, why = text_claims.present(schema.Present(schema.Text(gold, 0, (), exact)), html(page))
    assert got is passes
    assert passes or "not found" in why


def test_exact_case_names_a_glued_number_not_a_case_when_both_apply():
    got, why = text_claims.present(
        schema.Present(schema.Text("Total: 40", 0, (), True)), html("<p>total: 400</p>")
    )
    assert not got and "not found" in why
    got, why = text_claims.present(
        schema.Present(schema.Text("Total: 40", 0, (), True)), html("<p>Total: 400</p>")
    )
    assert not got and "not found" in why



