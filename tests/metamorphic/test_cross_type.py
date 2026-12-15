"""Relations between test types (M515 to M522): what one type's pass says about another's, on pages built from
a few words. Each is a relation stated on the cards of the test-type zoo."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests

WORDS = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "omega", "sigma"]
phrase = st.lists(st.sampled_from(WORDS), min_size=2, max_size=3, unique=True).map(" ".join)
other = st.lists(st.sampled_from(WORDS), min_size=2, max_size=3, unique=True).map(" ".join)


def mk(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def tx(s, md=0):
    return {"text": s, "max_diffs": md}


def ok(kind, params, page):
    return runners.run(kind, params, views.html(page))[0]


@relation(
    HOLDS,
    domain="a phrase as the page's text, white space, an image alone, a table; an absent claim of another "
    "phrase",
    pool=None,
)
@given(
    phrase, st.sampled_from(["", "   ", "<p></p><br>", "<img src='a.png' alt='alpha beta gamma'>"]), phrase
)
def test_a_page_with_no_visible_text_passes_every_absent_claim(claim, page, reading):
    """A page that passes `page_near_empty` at 0 passes every `absent` claim, whatever the text; the
    converse does not hold. [M515]
    Why it matters for a score: nothing written is nothing wrong written (README, "Empty output")."""
    near = mk("page_near_empty", {"max": {"value": 0}})
    assert ok("page_near_empty", near, page)
    text = f"{reading} {claim} unusual reading"
    assert ok("present", mk("absent", {"content": tx(text, 0)}), page)
    assert not ok("present", mk("absent", {"content": tx(text, 0)}), f"<p>{text}</p>")


@relation(
    HOLDS,
    domain="a verbatim region between two anchors, the content words right; the region's anchors in order",
    pool=None,
)
@given(phrase, phrase, phrase)
def test_a_verbatim_pass_is_an_order_pass_on_each_side_of_its_content(start, content, end):
    """`verbatim(start, content, end)` passing implies `order(start, content)` and `order(content,
    end)` pass. [M516]
    Why it matters for a score: a region found between its anchors is read in that order."""
    page = f"<p>Start {start}</p><p>{content}</p><p>Finish {end}</p>"
    v = mk("verbatim", {"start": tx("Start " + start), "content": tx(content), "end": tx("Finish " + end)})
    if ok("verbatim", v, page):
        assert ok("order", mk("order", {"before": tx("Start " + start), "after": tx(content)}), page)
        assert ok("order", mk("order", {"before": tx(content), "after": tx("Finish " + end)}), page)


@relation(HOLDS, domain="a claim written 0, 1 and 2 times on the page", pool=None)
@given(phrase, st.integers(0, 2))
def test_a_repeat_of_one_is_a_present_that_finds_one_copy(claim, copies):
    """`repeat(c, 1)` passes exactly when `present(c)` passes and the copy is the only one. [M517]
    Why it matters for a score: the two types read a claim alike; a count adds the uniqueness."""
    page = "".join(f"<p>Line {i}: {claim}</p>" for i in range(copies))
    found = ok("present", mk("present", {"content": tx(claim)}), page)
    once = ok("repeat", mk("repeat", {"content": tx(claim), "count": {"value": 1}}), page)
    assert once == (copies == 1) and (not once or found)


@relation(
    HOLDS,
    domain="a page with no text, a page with an unrelated sentence; no_excess_repeats and no_invented_text "
    "of a phrase",
    pool=None,
)
@given(phrase)
def test_leaving_text_out_costs_the_negative_text_tests_nothing(claim):
    """`no_excess_repeats(c)` and `no_invented_text(c)` can pass where `present(c)` fails: text left
    out is free to them. [M518]
    Why it matters for a score: they ask what the page does not hold, not what it does."""
    text = claim + " " + claim.upper() + " and some further words for the page"
    nxr = mk("no_excess_repeats", {"content": tx(text)})
    assert ok("no_excess_repeats", nxr, "")
    assert not ok("present", mk("present", {"content": tx(claim)}), "")
    nit = mk("no_invented_text", {"content": tx(text), "extra": []})
    assert ok("no_invented_text", nit, "")  # nothing written is nothing invented
    assert ok("no_invented_text", nit, f"<p>{text}</p>") and not ok(
        "present", mk("present", {"content": tx("zzqq " + claim)}), f"<p>{text}</p>"
    )


@relation(HOLDS, domain="a page with 0 and 1 and 2 tables; table_cell and max_tables(0)", pool=None)
@given(phrase, st.integers(0, 2))
def test_a_table_cell_and_max_tables_of_zero_cannot_both_pass(cell, tables):
    """A `table_cell` test and `max_tables` 0 never both pass one page: a cell needs a table. [M519]
    Why it matters for a score: the two types disagree about tables by construction."""
    page = "<p>x</p>" + f"<table><tr><th>Name</th></tr><tr><td>{cell}</td></tr></table>" * tables
    tc = mk("table_cell", {"cell": tx(cell), "headings": [tx("Name")]})
    mt = mk("max_tables", {"max": {"value": 0}})
    assert not (ok("table_cell", tc, page) and ok("max_tables", mt, page))


@relation(
    HOLDS,
    domain="a page with 2 or 3 headings and list items, each also written as plain text or not",
    pool=None,
)
@given(phrase, other.filter(lambda x: True))
def test_a_heading_or_list_test_that_passes_finds_its_texts_as_present(a, b):
    """`heading_levels(H)` passing implies `present(h)` for each heading text, and
    `list_markers(items)` passing implies `present(item)` for each item. [M520]
    Why it matters for a score: the structure tests read the same text the text tests read."""
    if a == b:
        return
    page = f"<h1>{a}</h1><h2>{b}</h2><ol><li>{a} one</li><li>{b} two</li></ol>"
    hl = mk("heading_levels", {"headings": [tx(a), tx(b)]}, {"depths": [0, 1]})
    if ok("heading_levels", hl, page):
        for h in (a, b):
            assert ok("present", mk("present", {"content": tx(h)}), page)
    lm = mk("list_markers", {"items": [tx(a + " one"), tx(b + " two")]})
    if ok("list_markers", lm, page):
        for h in (a + " one", b + " two"):
            assert ok("present", mk("present", {"content": tx(h)}), page)


@relation(
    HOLDS, domain="a label with the field empty, and filled; blank_field and present of the label", pool=None
)
@given(phrase, st.booleans())
def test_a_blank_field_that_passes_has_its_label_present(label, filled):
    """`blank_field(label)` passing implies `present(label)` passes. [M521]
    Why it matters for a score: a field is found by its label first."""
    page = f"<p>{label}: {'filled value' if filled else ''}</p>"
    bf = mk("blank_field", {"label": tx(label)})
    if ok("present", bf, page):
        assert ok("present", mk("present", {"content": tx(label)}), page)


@relation(
    HOLDS,
    domain="a sentence with a bold span, written 6 ways: spaced, space inside the bold, no space after "
    "it, two bold runs, a footnote mark after the span, a line break after it",
    pool=None,
)
@given(st.sampled_from(range(6)))
def test_a_format_pass_is_not_a_present_pass_of_its_context(way):
    """`format(span, M)` passing does not imply `present(before span after)` passes: `format` folds
    without white space (`due now<b>is payable` glued passes format, fails present). The converse no
    longer fails on a footnote mark after the span: the context only locates the span by its letters
    (M801) and a footnote mark is free in `present` (P23), so both pass. [M523]
    Why it matters for a score: the two types read the same text at different folds (format.md);
    a system can pass one and fail the other, so the relation of the zoo card does not hold."""
    page = [
        "<p>The total <b>due now</b> is payable.</p>",
        "<p>The total<b> due now</b> is payable.</p>",
        "<p>The total <b>due now</b>is payable.</p>",
        "<p>The total <b>due</b> <b>now</b> is payable.</p>",
        "<p>The total <b>due now</b><sup>1</sup> is payable.</p>",
        "<p>The total <b>due now</b>\n is payable.</p>",
    ][way]
    f = mk(
        "format",
        {"before": tx("The total"), "span": tx("due now"), "after": tx("is payable")},
        {"marks": ["bold"]},
    )
    p = mk("present", {"content": tx("The total due now is payable")})
    got = (ok("format", f, page), ok("present", p, page))
    assert got == {2: (True, False)}.get(way, (True, True)), (way, got)


@relation(
    HOLDS,
    domain="every test type, with 1 to 3 random tags, arg kinds and derivations, passing or failing",
    pool=None,
)
@given(
    st.sampled_from(sorted(runners.TYPES)),
    st.booleans(),
    st.lists(st.sampled_from(["Latn", "table", "form", "c21"]), max_size=3),
    st.lists(st.sampled_from(["text", "number", "latex"]), max_size=3),
    st.sampled_from(["", "authored", "computed"]),
)
def test_a_tests_family_depends_on_its_test_type_alone(test_type, ok, tags, kinds, derivation):
    """A test counts in the family `vocab.FAMILIES` gives its test type, whatever its args, tags,
    arg kinds, derivation or verdict, and `vocab.FAMILIES` maps each test type to one family. [M524]
    Why it matters for a score: a family's weight never depends on how a test is written; a
    `figure_text` is a figure test, a `present` is a text test, whatever it reads
    (docs/design.md, "How a score is built")."""
    from omni_parse_bench import vocab
    from omni_parse_bench.scorers.unit_tests import unit_tests

    counts = unit_tests._count([(ok, test_type, derivation, tags, kinds, None)])
    assert list(counts["per_family"]) == [vocab.FAMILIES[test_type]]
    assert vocab.FAMILIES[test_type] in vocab.FAMILY_ORDER
    assert set(vocab.FAMILIES) == set(runners.TYPES)
