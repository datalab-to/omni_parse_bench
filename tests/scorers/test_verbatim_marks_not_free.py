"""A footnote mark inside a verbatim region is content: verbatim compares at Text, with no `marks_free`
(probe vb-footnote). A `<sup>` digit the content does not write fails the region; the same text with no
mark passes; a bracketed mark is text as before."""

from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold


def verdict(page: str, content: str, start: str = "Abstract", end: str = "Introduction") -> bool:
    args = {
        "start": {"text": start, "max_diffs": 0},
        "end": {"text": end, "max_diffs": 0},
        "content": {"text": content, "max_diffs": 0},
    }
    tests = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "verbatim",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": args,
                    "settings": {},
                }
            ]
        },
    )
    [v] = score({"html": page}, tests)
    return v.result == "pass"


def page(body: str) -> str:
    return f"<p>Abstract</p><p>{body}</p><p>Introduction</p>"


def test_a_sup_digit_the_content_does_not_write_fails_the_region():
    assert not verdict(page("We study parsing.<sup>1</sup>"), "We study parsing.")
    assert not verdict(page("We study<sup>2</sup> parsing."), "We study parsing.")


def test_the_same_region_without_the_mark_passes():
    assert verdict(page("We study parsing."), "We study parsing.")


def test_a_bracketed_mark_the_content_does_not_write_still_fails():
    assert not verdict(page("We study parsing.[1]"), "We study parsing.")


def test_a_footnote_mark_reads_as_the_text_view_writes_it():
    # where marks are content, the mark is a blank and its digit, as the text view writes a superscript
    assert verdict(page("We study parsing.<sup>1</sup>"), "We study parsing. 1")
    assert verdict(page("We study<sup>2</sup> parsing."), "We study 2 parsing.")
    assert not verdict(page("We study<sup>2</sup> parsing."), "We study parsing.")


def test_a_mark_the_content_writes_is_the_mark_the_page_writes():
    # a gold reads a `[2]` or a raised glyph as a Mark too: both sides are read as the text view writes them
    bodies = ("Charles [2]", "Charles [ 12 ]", "x [0, 327]", "Smith et al. [4].", "² Contact our service")
    for body in bodies:
        assert verdict(page(body), body), body


def test_a_mark_the_content_writes_is_compared_with_the_mark_of_the_page():
    assert not verdict(page("Charles"), "Charles [2]")
    assert not verdict(page("Charles [3]"), "Charles [2]")
    assert not verdict(page("Charles [2]"), "Charles")
