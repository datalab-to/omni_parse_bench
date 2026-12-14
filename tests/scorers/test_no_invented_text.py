"""`no_invented_text`: what a gold file may say, and the verdicts it gives on faithful pages,
reordered blocks and
cells, invented text of 40 letters or more and of fewer, figures, extra strings, misread cells and
empty outputs
(docs/scoring/no_invented_text.md)."""

import pytest

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import no_invented
from omni_parse_bench.scorers.unit_tests import tests as gold

A = "The committee met on Monday to review the budget and the plans for the new library downtown."
B = "Members asked for a second estimate before the vote."
PAGE = f"{A} {B}"
NEW = (
    "The harbour authority will install floating pontoons along the northern quay before the summer "
    "festival begins."
)
THIRTY = "Tickets cost twelve euros each today"  # 31 letters
C1, C2 = (
    "Annual maintenance of the heating plant, boilers and the pumps",
    "Replacement of the roof membrane over the east wing",
)


def text(x):
    return {"text": x, "max_diffs": 0}


def gold_of(content, extra=None, settings=None) -> tuple[gold.Test, ...]:
    args = {"content": content} | ({} if extra is None else {"extra": extra})
    return gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "p-nit-0",
                    "test_type": "no_invented_text",
                    "output_type": "html",
                    "derivation": "text_layer",
                    "tags": [],
                    "args": args,
                    "settings": settings or {},
                }
            ]
        },
    )


def verdict(html: str, page: str = PAGE, extra: tuple[str, ...] = ()) -> tuple[bool, str]:
    r = score({"html": html}, gold_of(text(page), [text(x) for x in extra]))[0]
    return r.result == "pass", r.why


# ------------------------------------------------------------------------------------------- the loader


def test_the_loader_takes_the_pages_text_and_the_extra_strings():
    [t] = gold_of(text(PAGE), [text(C1)])
    assert t.params == no_invented.NoInventedText(PAGE, (C1,))
    [t] = gold_of(text(PAGE))
    assert t.params == no_invented.NoInventedText(PAGE, ())
    assert gold.arg_kinds("no_invented_text", t.args) == ("text",)


@pytest.mark.parametrize(
    "content, extra, settings, why",
    [
        (text(PAGE) | {"max_diffs": 1}, [], {}, "text arg"),
        (text(PAGE) | {"exact_case": False}, [], {}, "no exact_case"),
        (text(PAGE) | {"place": [[0, 0, 1, 1]]}, [], {}, "no place"),
        ({"number": "12"}, [], {}, "text arg"),
        (text("123 456"), [], {}, "no letter to read"),
        (text(PAGE), [{"text": "a cell", "max_diffs": 1}], {}, "extra is a text arg"),
        (text(PAGE), text("a cell"), {}, "takes a list"),
        (text(PAGE), [], {"n": 8}, "no settings expected"),
    ],
)
def test_the_loader_refuses_what_the_test_cannot_read(content, extra, settings, why):
    with pytest.raises(ValueError, match=why):
        gold_of(content, extra, settings)


def test_the_loader_needs_content():
    with pytest.raises(ValueError, match="needs args"):
        gold.parse(
            "p",
            {
                "tests": [
                    {
                        "id": "a",
                        "test_type": "no_invented_text",
                        "output_type": "html",
                        "derivation": "text_layer",
                        "tags": [],
                        "args": {},
                        "settings": {},
                    }
                ]
            },
        )


# ------------------------------------------------------------------------------------------- verdicts


@pytest.mark.parametrize(
    "html",
    [
        f"<p>{A}</p><p>{B}</p>",
        f"<p>{B}</p><p>{A}</p>",
        f"<p>{A} {B}</p>",
        f"<h1>{A}</h1><ul><li>{B}</li></ul>",
        f"<p>{A.upper()}</p><p>{B}</p>",
        f"<p>{A}</p>",
    ],
)
def test_an_exact_copy_reordered_or_cut_passes(html):
    assert verdict(html) == (True, "")


def test_blocks_reordered_pass():
    assert verdict(f"<p>{B}</p><p>{A}</p>")[0]
    assert verdict(f"<p>{A[40:]}</p><p>{B}</p><p>{A[:40]}</p>")[0]


def test_an_invented_sentence_of_forty_letters_or_more_fails_and_one_of_thirty_passes():
    ok, why = verdict(f"<p>{A}</p><p>{B}</p><p>{NEW}</p>")
    assert not ok and why.startswith("95 letters in a row that the page's text does not hold: 'theharbour")
    assert verdict(f"<p>{A}</p><p>{THIRTY}</p><p>{B}</p>") == (True, "")
    assert not verdict(f"<p>{A}</p><p>{THIRTY}</p><p>{THIRTY} again</p><p>{B}</p>")[
        0
    ]  # adding up across blocks


def test_invented_cells_add_up_across_a_row():
    cells = "<td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td>"
    assert not verdict(f"<p>{A}</p><p>{B}</p><table><tr>{cells}</tr></table>")[0]
    assert verdict(f"<p>{A}</p><p>{B}</p><table><tr><td>Hydraulic pontoon sensors</td></tr></table>")[0]


def test_table_cells_are_matched_in_any_order():
    page = f"{PAGE} {C1} {C2}"
    for rows in ((C1, C2), (C2, C1)):
        html = f"<p>{B}</p><p>{A}</p><table>" + "".join(f"<tr><td>{c}</td></tr>" for c in rows) + "</table>"
        assert verdict(html, page) == (True, "")
    assert not verdict(f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>")[
        0
    ]  # not in the page's text


def test_a_figure_body_is_not_read_and_its_caption_is():
    fig = lambda body, cap: f"<figure><img src='a.png'><p>{body}</p><figcaption>{cap}</figcaption></figure>"
    assert verdict(f"<p>{A}</p><p>{B}</p>{fig(NEW, 'Figure 1.')}") == (True, "")
    assert not verdict(f"<p>{A}</p><p>{B}</p>{fig('x', NEW)}")[0]


def test_an_image_description_is_not_read():
    assert verdict(f"<p>{A}</p><p>{B}</p><img alt='{NEW}'>") == (True, "")


def test_an_output_with_no_letter_passes_and_one_with_few_fails():
    assert verdict("") == (True, "") and verdict("<p>   </p>")[0]
    ok, why = verdict("<p>The committee met.</p>")
    assert not ok and why.startswith("no output: ") and "under a quarter of the page's" in why
    assert not verdict("<p>The committee met on Monday.</p>")[0]  # under a quarter of the letters
    assert verdict(f"<p>{A}</p>")[0]  # over a quarter


def test_the_extra_strings_count_as_support():
    html = f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>"
    assert not verdict(html)[0]
    assert verdict(html, extra=(C1,)) == (True, "")
    assert verdict(html, extra=(C1, "x", PAGE.upper())) == (
        True,
        "",
    )  # a short or already-held extra adds nothing


def test_the_extra_filter_is_idempotent():
    plain = no_invented.Support(PAGE, (C1,))
    assert no_invented.Support(PAGE, (C1, C1, "x", B, "1 2")).S == plain.S


def test_a_misread_letter_in_a_short_cell_passes():
    page = f"{PAGE} {C1}"
    assert verdict(
        f"<p>{A}</p><p>{B}</p><table><tr><td>Annual maintenance of the heating plant, boilers and "
        f"the pumpe</td></tr></table>",
        page,
    )[0]
    assert verdict(
        f"<p>{A}</p><p>{B}</p><table><tr><td>Annval maintenance of the heating plant, boilers and "
        f"the pumps</td></tr></table>",
        page,
    )[0]


def test_ocr_edits_of_one_in_ten_pass_in_a_cell_of_up_to_eighty_letters():
    cell = "Replacement of the roof membrane over the east wing"  # 40 letters: 4 edits allowed
    edited = "Replacemant of the roof membrane ovar the est wing"
    assert verdict(f"<p>{A}</p><p>{B}</p><table><tr><td>{edited}</td></tr></table>", f"{PAGE} {cell}")[0]


def test_digits_and_punctuation_are_not_letters():
    assert no_invented.letters("Ünïcode 12 – \\alpha β-x") == "ünïcodeβx"
    assert verdict(f"<p>{A}</p><p>{B}</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993</p>") == (
        True,
        "",
    )


def test_a_copy_of_the_pages_text_passes():
    assert verdict(f"<p>{A}</p><p>{A}</p><p>{A}</p><p>{B}</p>") == (True, "")


def test_a_passage_written_twice_in_one_block_fails_but_in_blocks_of_its_own_passes():
    assert not verdict(f"<p>{A} {A}</p><p>{B}</p>")[0]
    assert verdict(f"<p>{A}</p><p>{A}</p><p>{B}</p>")[0]
