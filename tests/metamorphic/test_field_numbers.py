"""Relations of a field number before a blank label (M440 and M441; law `field_number`,
docs/scoring/present-text.md): a
number written before the label at the start of its line or cell never makes a blank label
non-blank, in a paragraph and
in a cell alike; a value before the label still does."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, escaped, every_real_test, pool_shard, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import blank_fields, text_claims

LABELS = st.sampled_from(
    ["EMAIL ADDRESS", "Place of birth", "Telephone number", "Signature of the applicant"]
)
NUMBERS = st.sampled_from(
    ["8", "8.", "12 ", "8)", "(8)", "8a)", "a)", "A.", "iv.", "a2", "B7", "1.1", "2.3.4", "8:", "[8]", "9B."]
)
VALUES = st.sampled_from(
    ["12/03/1985", "Smith", "J. Smith", "N/A", "john@x.com", "No. 8", "#8", "Item 8", "8 -", "Paris"]
)
LAYOUTS = ["paragraph", "cell"]


def page(prefix: str, label: str, layout: str) -> str:
    cell = f"{escaped(prefix)} {escaped(label)}".strip()
    return (
        f"<p>{cell}</p><p>NEXT FIELD</p>"
        if layout == "paragraph"
        else f"<table><tr><td>{cell}</td><td>NEXT FIELD</td></tr></table>"
    )


def blank(label: str, html: str) -> bool:
    test = text_claims.Present(text_claims.Text(label, 0), True, None, (text_claims.Text("NEXT FIELD", 0),))
    return blank_fields.blank_after(test, views.html(html))[0]


@relation(
    HOLDS,
    domain="4 labels, 16 field numbers (digits with a letter, point or colon; list markers; a letter "
    "and digits; dotted numbers), a paragraph or a table cell, each with a blank following field",
    pool=None,
)
@given(LABELS, NUMBERS, st.sampled_from(LAYOUTS))
def test_a_field_number_before_a_blank_label_never_makes_it_filled(label, number, layout):
    """A blank_after test passes the page that writes a field number (`8)`, `(8)`, `a)`, `iv.`,
    `[8]`, `a2`, `B7`, `1.1`, `8:`)
    before the label at the start of its line or cell, whenever it passes the page without the number. [M440]
    Why it matters for a score: forms number their fields in many ways, and a number is no answer."""
    assert blank(label, page("", label, layout))
    assert blank(label, page(number, label, layout)), (number, layout)


@relation(
    HOLDS,
    domain="the labels and layouts of M440, a value before the label (a date, a name, initials, N/A, "
    "an address, `No. 8`, `#8`, `Item 8`, `8 -`, a city), alone or after a field number",
    pool=None,
)
@given(LABELS, VALUES, st.sampled_from(["", "8) ", "a2 ", "1.1 "]), st.sampled_from(LAYOUTS))
def test_a_value_before_the_label_still_fills_it(label, value, number, layout):
    """The same test fails the page that writes a value before the label, with or without a field
    number before the value. [M441]
    Why it matters for a score: only the number is free; what a person wrote in the field is not."""
    assert not blank(label, page(f"{number}{value}", label, layout)), (number, value, layout)


@every_real_test(
    {"M440": "exact text", "M441": "exact text"},
    note="every real text test, as a blank_after label that passes its plain page, also passes with "
    "a field number before it and fails with a value before it",
)
def test_every_real_label_ignores_a_field_number_and_reads_a_value():
    """Every real exact text test of one line, made a `blank_after` test of its text, that passes on
    its own page, passes with
    `8) ` or `a2 ` before the text and fails with `Smith ` before it. [M440, M441]
    Why it matters for a score: as above, over the dataset's own strings."""
    from metamorphic.test_fold_and_case import EXACT

    bad, n = [], 0
    for t in pool_shard(EXACT):
        text = t.params.content.text
        if "\n" in text or len(text) > 60:
            continue
        if not blank(text, page("", text, "paragraph")):
            continue
        # a label that starts with its own marker or sign (`[8] Ibukun ...`, `±10 ppm`) is no bare
        # label: `8) [8]` is two
        # markers, not "a field number alone" (present-text.md:479), and `12 ±10` reads as one quantity
        if text[0].isdigit() or text[0] in "[(+-±−–—#" or text[0] in "([{":
            continue
        n += 1
        for number in ("8) ", "a2 "):
            if not blank(text, page(number, text, "paragraph")):
                bad.append((t.id, number))
        if blank(text, page("Smith ", text, "paragraph")):
            bad.append((t.id, "value"))
    assert not bad, f"{len(bad)} of {n} real labels read a field number wrongly: {bad[:5]}"
