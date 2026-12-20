"""`no_invented_text`: what a gold file may say, and the verdicts it gives on faithful pages,
reordered blocks and
cells, invented text of 40 letters or more and of fewer, figures, extra strings, misread cells and
empty outputs
(docs/scoring/no_invented_text.md)."""

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.witness import witness_check

from omni_parse_bench import score
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import no_invented as ni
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


def gold_of(content, extra=None, settings=None, scope=None) -> tuple[gold.Test, ...]:
    numbers = {"run": 40, "min_span": 10, "edit_rate": 10}

    def bare(a):
        return {k: v for k, v in a.items() if not (k == "max_diffs" and v == 0)} if isinstance(a, dict) else a

    args = {"content": bare(content)} | ({} if extra is None else {"extra": [bare(e) for e in extra]})
    settings = numbers | (settings or {}) | ({} if scope is None else {"scope": scope})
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


def verdict(html: str, page: str = PAGE, extra: tuple[str, ...] = (), scope=None) -> tuple[bool, str]:
    r = score({"html": html}, gold_of(text(page), [text(x) for x in extra], scope=scope))[0]
    return r.result == "pass", r.why


# ------------------------------------------------------------------------------------------- the loader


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
    assert not ok and why.startswith(
        "95 content cells in a row that the page's text does not hold: 'The harbour"
    )
    assert verdict(f"<p>{A}</p><p>{THIRTY}</p><p>{B}</p>") == (True, "")
    assert not verdict(f"<p>{A}</p><p>{THIRTY}</p><p>{THIRTY} again</p><p>{B}</p>")[
        0
    ]  # adding up across blocks


def test_invented_cells_add_up_across_a_row():
    cells = "<td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td>"
    assert not verdict(f"<p>{A}</p><p>{B}</p><table><tr>{cells}</tr></table>", scope="table")[0]
    assert verdict(
        f"<p>{A}</p><p>{B}</p><table><tr><td>Hydraulic pontoon sensors</td></tr></table>", scope="table"
    )[0]


def test_table_cells_are_matched_in_any_order():
    page = f"{PAGE} {C1} {C2}"
    for rows in ((C1, C2), (C2, C1)):
        html = f"<p>{B}</p><p>{A}</p><table>" + "".join(f"<tr><td>{c}</td></tr>" for c in rows) + "</table>"
        with witness_check(locals()):
            assert verdict(html, page, scope="table") == (True, "")
    # a cell the page's text lacks is invented in the table scope and unread in the text scope
    assert not verdict(f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>", scope="table")[0]
    assert verdict(f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>")[0]


def test_a_figure_body_is_not_read_and_its_caption_is():
    fig = lambda body, cap: f"<figure><img src='a.png'><p>{body}</p><figcaption>{cap}</figcaption></figure>"
    assert verdict(f"<p>{A}</p><p>{B}</p>{fig(NEW, 'Figure 1.')}") == (True, "")
    assert not verdict(f"<p>{A}</p><p>{B}</p>{fig('x', NEW)}")[0]


def test_an_image_description_is_not_read():
    assert verdict(f"<p>{A}</p><p>{B}</p><img alt='{NEW}'>") == (True, "")


def test_an_output_with_no_content_cell_passes_and_a_short_supported_one_passes():
    assert verdict("") == (True, "") and verdict("<p>   </p>")[0]
    # a few words of the page are no invention, and an invented sentence of fewer than `run` cells passes
    assert verdict("<p>The committee met on Monday.</p>")[0]
    assert verdict(f"<p>{A}</p>")[0]


def test_the_extra_strings_count_as_support():
    html = f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>"
    assert not verdict(html, scope="table")[0]
    assert verdict(html, extra=(C1,), scope="table") == (True, "")
    assert verdict(html, extra=(C1, "x", PAGE.upper()), scope="table") == (
        True,
        "",
    )  # a short or already-held extra adds nothing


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


def test_digits_are_content_cells_and_punctuation_is_not():
    from omni_parse_bench.reading import classes

    assert (
        "".join(c for c in "Ünïcode 12 – \\alpha β-x" if classes.is_letter_or_digit_category(c))
        == "Ünïcode12alphaβx"
    )
    # numbers are cells, read as atoms: a long run of numbers the page lacks is invented text
    assert not verdict(
        f"<p>{A}</p><p>{B}</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993 7,402,118 63,550</p>"
    )[0]


def test_a_copy_of_the_pages_text_passes():
    assert verdict(f"<p>{A}</p><p>{A}</p><p>{A}</p><p>{B}</p>") == (True, "")


def test_a_passage_written_twice_is_covered_wherever_the_copies_stand():
    """A repeat is `no_excess_repeats`'s business, in one block or two (docs/scoring/no_invented_text.md)."""
    assert verdict(f"<p>{A} {A}</p><p>{B}</p>")[0]
    assert verdict(f"<p>{A}</p><p>{A}</p><p>{B}</p>")[0]


def test_the_three_numbers_of_the_law_are_settings_and_the_tuned_numbers_when_absent():
    """`run`, `min_span` and `edit_rate` (laws.md, `A table guard is the text guard run on the cells`) are
    optional settings; absent, the numbers the benchmark was tuned with, so a test that names them as they are
    reads as a test that does not; a smaller `run` fails a page the tuned number passes."""
    tuned = {"run": 40, "min_span": 10, "edit_rate": 10}
    [bare] = gold_of(text(PAGE))
    [named] = gold_of(text(PAGE), settings=tuned)
    assert named.params == bare.params

    def result(html, settings):
        return score({"html": html}, gold_of(text(PAGE), settings=settings))[0]

    page = f"<p>{PAGE}</p><p>{THIRTY}.</p>"  # 31 invented letters: under the tuned run of 40
    assert result(page, {}).result == "pass"
    assert result(page, {"run": 20}).result == "fail"
    for scope in ({}, {"scope": "table"}):
        for html in (f"<p>{PAGE}</p>", page, f"<table><tr><td>{THIRTY}</td></tr></table>"):
            assert result(html, scope) == result(html, {**scope, **tuned})


REGRESSION_ROWS = [
    ("free-blank-no-edit", "hello, world", "<p>zzzzz hello,world</p>", 10, 8, 10, True, ()),
    (
        "a-swap-in-the-only-window-uncovers-it",
        "ba cdefghij",
        "<p>zzzzzzzzz ab cdefghij</p>",
        10,
        10,
        10,
        False,
        (),
    ),
    (
        "optional-run-hides-invention",
        "abcdefghij",
        '<ol start="100"><li>abcde<del>qqqqq</del>fghij zzzzzzzzzz</li></ol>',
        10,
        10,
        10,
        False,
        (),
    ),
    ("enumerator-counts-no-cell", "abcdefghij", "<ol><li>zzzzzzzzz</li></ol>", 10, 10, 10, True, ()),
    ("dotless-i-is-the-same-cell", "Iab Icd Ief Igh", "<p>zzzzz ıab ıcd ıef ıgh</p>", 8, 12, 10, True, ()),
    (
        "a-vowelled-cluster-is-one-cell",
        "كَتَبَ الطَّالِبُ دَرْسَهُ",
        "<p>zzzzz كَتَبَ الطَّالِبُ دَرْسَهُ</p>",
        8,
        12,
        10,
        True,
        (),
    ),
    ("short-unit-free-blanks", "ab, cd, ef, gh, ij", "<p>ab,cd,ef,gh,ij</p>", 8, 15, 10, True, ()),
    ("short-unit-free-blanks-2", "abcd, e, f, g, h, i, j", "<p>abcd,e,f,g,h,i,j</p>", 8, 15, 10, True, ()),
    ("a-swap-in-a-window-of-four-uncovers-it", "abcd", "<p>zzzzz acbd</p>", 6, 4, 4, False, ()),
    ("comb-on-the-gold", "1 8 5 0 2 3 4 5 6 7", "<p>1850234567</p>", 8, 10, 10, True, ()),
    ("leading-raised-run", "abcdefghij", "<p><sup>123</sup>abcdefghij z</p>", 2, 10, 10, True, ()),
    ("free-blank-beside-mark", "abcd efgh", "<p>zzzzz abcd<sup>1</sup> efgh</p>", 6, 8, 10, True, ()),
    (
        "free-blanks-beside-marks",
        "ab cd ef gh ij kl",
        "<p>zzzzz ab<sup>1</sup> cd<sup>2</sup> ef<sup>3</sup> gh<sup>4</sup> ij<sup>5</sup> kl</p>",
        6,
        8,
        6,
        True,
        (),
    ),
    (
        "short-unit-blanks-beside-marks",
        "ab cd ef gh ij",
        "<p>ab<sup>1</sup> cd<sup>2</sup> ef<sup>3</sup> gh<sup>4</sup> ij</p>",
        6,
        15,
        10,
        True,
        (),
    ),
    (
        "free-blanks-beside-struck-words",
        "ab cd ef gh ij",
        "<p>ab <del>x</del> cd <del>y</del> ef <del>z</del> gh <del>w</del> ij</p>",
        6,
        10,
        10,
        True,
        (),
    ),
    ("one-cell-extra", "hello world", "<p>X</p>", 1, 1, 10, True, ("X",)),
]


@pytest.mark.parametrize("row", REGRESSION_ROWS, ids=[r[0] for r in REGRESSION_ROWS])
def test_a_reproducer_gets_the_verdict_the_law_gives(row):
    _, gold, html, run, min_span, edit_rate, passes, extra = row
    test = ni.NoInventedText(gold, extra, run, min_span, edit_rate)
    got, why = ni.no_invented_text(test, views.html(html))
    assert got is passes, f"{why or 'passed'}: gold {gold!r}, output {html!r}"


_LINEAR = 4  # cells read per output or gold cell: the readings of a unit and the page's readings


def _gram_work(got: dict[str, int]) -> int:
    """The coverage work: output cells read into runs plus gold cells indexed."""
    assert got.get("invented_gram_cells", 0) > 0, got
    return got.get("invented_gram_cells", 0) + got.get("invented_index_cells", 0)


def _filter_bound_check(cells: int, seed: int) -> None:
    import random

    from omni_parse_bench import work

    rnd = random.Random(seed)

    def words(n: int) -> str:
        return " ".join("".join(rnd.choice("abc") for _ in range(rnd.randint(3, 6))) for _ in range(n // 4))

    gold, out = words(cells), words(cells)
    t = ni.NoInventedText(gold, (), 40, 20, 10)
    work.reset()
    ni._verdict(t, views.html(f"<p>{out}</p>"))
    got = work.snapshot()
    n = sum(1 for c in out if c.isalpha())
    p = sum(1 for c in gold if c.isalpha())
    assert _gram_work(got) <= _LINEAR * (n + p + 2), got


@settings(deadline=None)
@given(cells=st.integers(50, 200), seed=st.integers(0, 10_000))
@example(50, 50)
@example(100, 100)
@example(200, 200)
def test_the_coverage_work_on_common_runs_is_linear(cells: int, seed: int):
    """The coverage work stays linear in the output and gold cells (docs/scoring/no_invented_text.md)."""
    _filter_bound_check(cells, seed)


@pytest.mark.parametrize("words", [50, 100, 200])
def test_a_common_run_page_with_one_invented_word_is_covered_in_linear_work(words):
    from omni_parse_bench import chain, work

    gold = " ".join(["ab"] * words)
    out = " ".join(["ab"] * (words - 1) + ["xyzzy"])
    t = ni.NoInventedText(gold, (), 40, 20, 10)
    work.reset()
    ni._verdict(t, views.html(f"<p>{out}</p>"))
    n = len(chain.cells(chain.tokens_of_output(f"<p>{out}</p>"), chain.WORDS, gold=False))
    p = len(chain.cells(chain.tokens_of_output(f"<p>{gold}</p>"), chain.WORDS, gold=False))
    assert _gram_work(work.snapshot()) <= _LINEAR * (n + p + 2), work.snapshot()


@pytest.mark.parametrize("reps", [33, 66, 132])
def test_a_common_run_unit_with_an_invented_tail_is_covered_in_linear_work(reps):
    from omni_parse_bench import chain, work

    gold, out = "ab " * reps, "ab " * reps + "z" * 15
    work.reset()
    ni._verdict(ni.NoInventedText(gold, (), 10, 10, 10), views.html(f"<p>{out}</p>"))
    n = len(chain.cells(chain.tokens_of_output(f"<p>{out}</p>"), chain.WORDS, gold=False))
    p = len(chain.cells(chain.tokens_of_output(f"<p>{gold}</p>"), chain.WORDS, gold=False))
    assert _gram_work(work.snapshot()) <= _LINEAR * (n + p + 2), work.snapshot()


def test_legacy_chillu_at_word_end_and_struck_either_reading():
    """Legacy chillu (`virama + ZWJ`) at word end folds to atomic chillu, and struck runs match either way."""
    assert ni._verdict(
        ni.NoInventedText("മൺ വൻ " * 12),
        views.html("<p>" + "മണ്\u200d വന്\u200d " * 12 + "</p>"),
    ) == (True, "")
    assert ni._verdict(
        ni.NoInventedText("Smithx " * 20),
        views.html("<p>" + "Smith<del>x</del> " * 20 + "</p>"),
    ) == (True, "")
