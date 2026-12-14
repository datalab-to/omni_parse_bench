"""The literal and folded readings of an output carry offsets in the paired reading's text, whether or not
every math span of the page is a paired `Math` token. A span the paired reading leaves as plain text (a
digit-only `<math>31 + 0</math>`) used to shift what followed it, so a window of the literal reading was
placed on tokens before it and an anchor seemed to occur twice."""

import pytest

from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import verbatim
from omni_parse_bench.scorers.unit_tests.verbatim import Verbatim
from omni_parse_bench.reading import views

PLAIN = "<math>31 + 0</math>"
PAIRED = "<math>x_{n}^2</math>"
HTML = f"<p>{PLAIN} pad pad {PAIRED} Prior to the regression model. End here.</p>"
LOCATED = verbatim.policy.locator_rules(verbatim.policy.LOCATED)
PAGES = [
    HTML,
    f"<p>{PAIRED} a {PLAIN} Prior to the regression model. End here.</p>",
    f"<p>{PLAIN} {PLAIN} {PLAIN} Prior to the regression model. End here. {PLAIN}</p>",
    f"<p>a \\geq 35 + 0 b {PAIRED} Prior to the regression model. End here.</p>",
    f"<p>{PLAIN}</p><p>{PAIRED} Prior to</p><p>the regression model. End here.</p>",
]


# the literal readings exist only for a page with a paired span
READ_PAGES = [h for h in PAGES if PAIRED in h]


def read_of(out, name):
    return {"literal": out.literal, "folded": out.folded, "folded_blanks": out.folded_blanks}[name]


def test_an_anchor_after_an_unpaired_span_is_found_once():
    out = chain.tokens_of_output(HTML)
    gold = chain.tokens_of_gold("Prior to the regression")
    found = chain.windows(gold, out, chain.WORDS, 0, rules=LOCATED)
    assert [(out[w.first].text, out[w.last].text) for w in found] == [("Prior", "regression")]


@pytest.mark.parametrize("html", PAGES)
def test_a_region_after_unpaired_spans_is_graded_on_its_one_anchor(html):
    view = views.html(html)
    ok = Verbatim(start="Prior to the regression", content="model.", end="End here.", max_diffs=0)
    assert verbatim.verbatim(ok, view)[0]
    wrong = ok._replace(content="models.")
    assert not verbatim.verbatim(wrong, view)[0]


@pytest.mark.parametrize("name", ["literal", "folded", "folded_blanks"])
@pytest.mark.parametrize("html", READ_PAGES)
def test_a_reading_with_unpaired_spans_is_placed_on_the_paired_tokens(name, html):
    out = chain.tokens_of_output(html)
    read = read_of(out, name)
    assert read is not None
    starts = [t.start for t in read]
    assert starts == sorted(starts)  # in order
    assert all(0 <= t.start < t.end <= len(out.text) + 1 for t in read)
    paired = {t.start: t for t in out}
    for t in read:
        if t.text in {"Prior", "regression", "model", "End", "here"}:
            assert t.start in paired and paired[t.start].text == t.text, (t.text, t.start)


@pytest.mark.parametrize("name", ["literal", "folded"])
def test_a_paired_spans_tokens_stay_inside_its_math_token(name):
    out = chain.tokens_of_output(HTML)
    (math,) = [t for t in out if t.cls == chain.MATH]
    inside = [t for t in read_of(out, name) if t.math and math.start <= t.start < math.end]
    assert inside, "the paired span's letters are read inside its Math token"
    assert all(t.end <= math.end for t in inside)
    assert all(not (math.start <= t.start < math.end) for t in read_of(out, name) if not t.math)


def test_the_unpaired_spans_are_read_where_the_paired_reading_has_them():
    out = chain.tokens_of_output(HTML)
    folded = {t.start: t.text for t in out.folded}
    assert folded[0] == "31" and out[0].text == "31"
    assert [t.text for t in out[:5]] == ["31", " ", "+", " ", "0"]
