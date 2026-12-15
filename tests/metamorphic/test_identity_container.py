"""M605 and M606: two laws a sweep found broken, as generated relations.

    M605  IDENTITY: a page that prints exactly the gold passes, in every test type that reads text
    (31 harnesses of the sweep), for each of the
          261 strings of the sweep corpus (cases, Turkish, sigma, joiners, leaders, combs, marks,
          carets, fractions, ...).
    M606  CONTAINER: a claim's verdict does not depend on the element that holds the text (`<p>`,
    `<td>`, `<li>`, `<h2>`, `<figcaption>`),
          for present, present with exact_case, order, repeat and verbatim, over the sweep's pairs.

The current failures are listed in KNOWN with their reason; each is a strict xfail (it fails the
moment it is fixed, so the entry is removed).
A string or type that is new fails until it passes."""

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.sweep_strings import STRINGS
from metamorphic.sweep_types import _arg, _run, evaluate_all_types

# (string, type) -> why the identity fails today
_START = (
    "verbatim: the start anchor swallows its own text and part of the region (an anchor that carries "
    "a fraction, comb, mark or leader)"
)
KNOWN: dict[tuple[str, str], str] = {
    (
        "Line Regulation ....",
        "verbatim_content",
    ): "verbatim: a trailing leader of the content is read as text where the page prints it",
}


@pytest.mark.parametrize("family, s", STRINGS, ids=[f"{f}:{i}" for i, (f, _) in enumerate(STRINGS)])
@relation(
    HOLDS,
    domain=f"{len(STRINGS)} strings of the sweep corpus x 31 test types (present, exact_case, absent, "
    f"order, repeat, table_cell and its locators, verbatim, format, heading_levels, list_markers, "
    f"blank_field, figure, no_invented_text)",
    pool=None,
)
def test_a_page_that_prints_exactly_the_gold_passes_every_text_type(family, s):
    """A page whose text is exactly the gold string passes the gold test, in every test type that
    reads text, for every string of the sweep corpus: the identity law (the reader never fails a
    page that prints what the gold says). [M605]
    Why it matters for a score: a page that is the answer must score as the answer; a scorer that
    fails identical text fails every faithful system on that string."""
    res = evaluate_all_types(s, s)
    failing = {k: v[1][:100] for k, v in res.items() if v[0] is False and (s, k) not in KNOWN}
    assert not failing, (s, failing)


CONTAINERS = {
    "p": "<p>{}</p>",
    "td": "<table><tr><td>{}</td></tr></table>",
    "li": "<ul><li>{}</li></ul>",
    "h2": "<h2>{}</h2>",
    "figcaption": "<figure><figcaption>{}</figcaption></figure>",
    # nested containers: a table in a cell, a list in a cell, a list in a list, a table in a list item
    "td>table": "<table><tr><td><table><tr><td>{}</td></tr></table></td></tr></table>",
    "td>li": "<table><tr><td><ul><li>{}</li></ul></td></tr></table>",
    "li>li": "<ul><li><ul><li>{}</li></ul></li></ul>",
    "li>table": "<ul><li><table><tr><td>{}</td></tr></table></li></ul>",
}


@more_evidence()
@pytest.mark.parametrize("s, kind", sorted(KNOWN), ids=[f"{k[:20]}|{t}" for k, t in sorted(KNOWN)])
def test_a_known_identity_failure_still_fails(s, kind):
    """Each KNOWN identity failure is a strict expected failure: when the fix lands this test fails
    and the entry is removed (the identity relation then holds for it). [M605]
    Why it matters for a score: an open identity failure is listed with its reason, never silent."""
    got = evaluate_all_types(s, s)[kind][0]
    assert got is False, f"{s!r} now passes {kind}: remove it from KNOWN"


ALL_PAIRS = [(a, b) for (_, a), (_, b) in zip(STRINGS[::2], STRINGS[1::2], strict=False)] + [
    (b, a) for (_, a), (_, b) in zip(STRINGS[::2], STRINGS[1::2], strict=False)
]
# a value on a `<br>` line above the label: the field is not blank in a paragraph, and must not be in a cell
ALL_PAIRS += [("Name", "Vu<br>Name"), ("Name", "Vu <br> Name")]
PAIRS = ALL_PAIRS


def families(gold: str, out: str) -> dict[str, dict[str, bool | None]]:
    """family -> {container: verdict}: where the text sits changes nothing (a claim in a
    paragraph, a cell, a list item, a caption)."""
    fam: dict[str, dict[str, bool | None]] = {}
    for name, wrap in CONTAINERS.items():
        page = wrap.format(out)
        fam.setdefault("present", {})[name] = _run("present", {"content": _arg(gold)}, page)[0]
        fam.setdefault("present_exact", {})[name] = _run(
            "present", {"content": _arg(gold, exact_case=True)}, page
        )[0]
        fam.setdefault("order", {})[name] = _run(
            "order", {"before": _arg(gold), "after": _arg("ZZAFTER")}, page + "<p>ZZAFTER</p>"
        )[0]
        fam.setdefault("repeat", {})[name] = _run(
            "repeat", {"content": _arg(gold)}, page, {"expected_count": 1}
        )[0]
        fam.setdefault("verbatim", {})[name] = _run(
            "verbatim",
            {"start": _arg("ZZSTART"), "content": _arg(gold), "end": _arg("ZZEND")},
            "<p>ZZSTART</p>" + page + "<p>ZZEND</p>",
        )[0]
    # a blank field: the label (and its colon) in a paragraph, a cell beside an empty cell, a list
    # item, a heading
    blank = {"blank_after": True}
    for name, page in {
        "p": f"<p>{out} :</p>",
        "td": f"<table><tr><td>{out} :</td><td></td></tr></table>",
        "li": f"<ul><li>{out} :</li></ul>",
        "h2": f"<h2>{out} :</h2>",
    }.items():
        fam.setdefault("blank_field", {})[name] = _run(
            "present", {"content": _arg(gold + " :")}, page, blank
        )[0]
    # a table cell: the text as the cell and as each locator, in a td or a th
    for role in (
        "left",
        "right",
        "up",
        "down",
        "section",
        "top_heading",
        "left_heading",
        "right_heading",
        "headings",
    ):
        for name, tag in {"td": "td", "th": "th"}.items():
            arg = [_arg(gold)] if role == "headings" else _arg(gold)
            if role in ("left", "left_heading"):
                page = f"<table><tr><{tag}>{out}</{tag}><td>999</td></tr></table>"
            elif role in ("right", "right_heading"):
                page = f"<table><tr><td>999</td><{tag}>{out}</{tag}></tr></table>"
            elif role in ("up", "top_heading", "headings"):
                page = f"<table><tr><{tag}>{out}</{tag}></tr><tr><td>999</td></tr></table>"
            elif role == "down":
                page = f"<table><tr><td>999</td></tr><tr><{tag}>{out}</{tag}></tr></table>"
            else:
                page = (
                    f"<table><tr><{tag} colspan=2>{out}</{tag}></tr><tr><td>999</td><td>2</td></tr></table>"
                )
            fam.setdefault(f"table_cell:{role}", {})[name] = _run(
                "table_cell", {"cell": _arg("999"), role: arg}, page
            )[0]
    for name, tag in {"td": "td", "th": "th"}.items():
        fam.setdefault("table_cell:cell", {})[name] = _run(
            "table_cell",
            {"cell": _arg(gold), "left": _arg("RowLabel")},
            f"<table><tr><td>RowLabel</td><{tag}>{out}</{tag}></tr></table>",
        )[0]
    # a list: the item in an ordered list and written with its number
    fam["list_markers"] = {
        "ol": _run(
            "list_markers",
            {"items": [_arg(gold), _arg("second item")]},
            f"<ol><li>{out}</li><li>second item</li></ol>",
        )[0],
        "written": _run(
            "list_markers",
            {"items": [_arg(gold), _arg("second item")]},
            f"<p>1. {out}</p><p>2. second item</p>",
        )[0],
    }
    # a heading, at depth 0 and as the second level of two
    fam["heading_levels"] = {
        "h1": _run(
            "heading_levels",
            {"headings": [_arg(gold), _arg("Second heading")]},
            f"<h1>{out}</h1><h2>Second heading</h2>",
            {"depths": [0, 1]},
        )[0],
        "p": _run(
            "heading_levels",
            {"headings": [_arg(gold), _arg("Second heading")]},
            f"<h2>{out}</h2><h3>Second heading</h3>",
            {"depths": [0, 1]},
        )[0],
    }
    # format: a bold span in a paragraph, a cell, a list item
    for name, wrap in {
        "p": "<p>alpha <b>{}</b> omega</p>",
        "td": "<table><tr><td>alpha <b>{}</b> omega</td></tr></table>",
        "li": "<ul><li>alpha <b>{}</b> omega</li></ul>",
    }.items():
        fam.setdefault("format", {})[name] = _run(
            "format",
            {"before": _arg("alpha "), "span": _arg(gold), "after": _arg(" omega")},
            wrap.format(out),
            {"marks": ["bold"]},
        )[0]
    return fam


@pytest.mark.parametrize("gold, page", PAIRS, ids=[f"pair{i}" for i in range(len(PAIRS))])
@relation(
    HOLDS,
    domain=f"{len(PAIRS)} (gold, page) pairs of the sweep corpus (both directions) x the claims present, "
    f"present exact_case, order, repeat, verbatim, blank_field, table_cell (the cell and every "
    f"locator), list_markers, heading_levels and format x the elements that hold the text (p, td, "
    f"th, li, h2, figcaption, ol/written)",
    pool=None,
)
def test_a_claims_verdict_does_not_depend_on_the_element_that_holds_the_text(gold, page):
    """For the same gold and page text, `present`, `present` with exact_case, `order`, `repeat`,
    `verbatim`, a `blank_field` label, a `table_cell` (cell and each locator), `list_markers`,
    `heading_levels` and `format` give the same verdict whether the text sits in a paragraph, a
    table cell (td or th), a list item, a heading or a figure caption, or an ordered list item
    against a written number, or in a table or list nested in a cell or a list item: the container
    law. [M606]
    Why it matters for a score: where the model puts the text is a layout choice, not a reading of it.
    Scope: the law is about the container of ONE run of text. A block boundary inside a word is a
    break by design (`ab` is not found in `<ul><li>a</li></ul>b`: a list item and the text after
    it are two blocks, so a word never spans them); the pairs here never split a word across
    containers."""
    split = {}
    for fam, per in families(gold, page).items():
        seen = {v for v in per.values() if v is not None}
        if len(seen) > 1:
            split[fam] = per
    assert not split, (gold, page, split)


@more_evidence()
def test_a_word_is_not_found_across_a_block_boundary():
    """The scope of the container law (M606), pinned: `ab` is not found in `<ul><li>a</li></ul>b` or
    in `<p>a</p><p>b</p>`, because a list item, a paragraph and a cell are blocks and a word never
    spans two of them; the same text inside one block is found. [M606]
    Why it matters for a score: a block break is a real break in the text, so it is outside the
    container law by design."""
    page = lambda html: _run("present", {"content": _arg("ab")}, html)[0]
    assert (
        not page("<ul><li>a</li></ul>b")
        and not page("<p>a</p><p>b</p>")
        and not page("<table><tr><td>a</td><td>b</td></tr></table>")
    )
    assert page("<p>ab</p>") and page("<ul><li>ab</li></ul>")
