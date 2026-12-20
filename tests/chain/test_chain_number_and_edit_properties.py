"""Hypothesis properties for chain number matching and edit budgets (docs/scoring/chain.md)."""

import html as _html
import re

from hypothesis import assume, given
from hypothesis import strategies as st
from support.strategies import MARK, WORD

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import numtext as numbers
from omni_parse_bench.scorers.unit_tests import schema, text_claims

PARAGRAPH = st.lists(st.one_of(WORD, MARK), max_size=12).map(" ".join)


def _written(digits: str, sep: str, frac: str, negative: bool, percent: bool) -> str:
    groups = [digits[max(0, i - 3) : i] for i in range(len(digits), 0, -3)][::-1]
    return f"{'-' if negative else ''}{sep.join(groups)}{'.' + frac if frac else ''}{'%' if percent else ''}"


@given(
    st.integers(1_000, 10**9).map(str),
    st.sampled_from([",", " ", ""]),
    st.sampled_from(["", "5", "25"]),
    st.booleans(),
    st.booleans(),
    st.integers(0, 9),
    PARAGRAPH,
)
def test_a_number_is_found_as_written_and_never_with_a_digit_changed(digits, sep, frac, neg, pct, i, before):
    i %= len(digits)
    changed = digits[:i] + str((int(digits[i]) + 1) % 10) + digits[i + 1 :]
    assume(changed[0] != "0")
    s, other = _written(digits, sep, frac, neg, pct), _written(changed, sep, frac, neg, pct)

    def page(x):
        return views.html(f"<p>{_html.escape(before, quote=False)}</p><p>{x}</p>")

    assume(numbers.number(s) is not None and not text_claims.found(schema.Number(s), page(""))[0])
    assert text_claims.found(schema.Number(s), page(s))[0]
    assert not text_claims.found(schema.Number(s), page(other))[0]


@given(st.integers(1, 10**9).map(str), st.text("0123456789", min_size=1, max_size=3), st.booleans())
def test_digits_inside_a_longer_digit_run_are_not_present(digits, glue, front):
    page = views.html(f"<p>{glue + digits if front else digits + glue}</p>")
    assert not text_claims.present(schema.Present(schema.Text(digits, 0)), page)[0]


@given(st.integers(1, 10**6).map(str), st.text("0123456789", min_size=1, max_size=3), st.booleans())
def test_an_order_item_with_a_digit_glued_on_never_passes(digits, glue, front):
    item = f"{digits}. Alpha" if front else f"Alpha {digits}"
    glued = f"{glue}{item}" if front else f"{item}{glue}"
    page = views.html(f"<p>{glued} then Omega</p>")
    assert not text_claims.order(text_claims.Order(item, "Omega", 0), page)[0]


@given(st.lists(WORD, min_size=2, max_size=8).map(" ".join), st.data())
def test_text_within_its_edits_is_found(text, data):
    k = data.draw(st.integers(1, max(1, len(text) // 5)))
    edits = data.draw(
        st.lists(
            st.tuples(st.integers(0, len(text) - 1), st.sampled_from("sid")),
            min_size=k,
            max_size=k,
            unique_by=lambda e: e[0],
        )
    )
    out = list(text)
    for i, kind in sorted(edits, reverse=True):
        if kind == "s":
            out[i] = "#"
        elif kind == "i":
            out.insert(i, "#")
        else:
            del out[i]
    kept = re.findall(r"\d+", text) == re.findall(r"\d+", "".join(out))
    identifiers = [m.span() for m in re.finditer(r"[^\W\d_]+\d+|\d+[^\W\d_]+", text)]
    assume(not any(a - 1 <= i <= b for i, _ in edits for a, b in identifiers))
    assume(not any(kind == "s" and text[i] == " " for i, kind in edits))
    deleted = {i for i, kind in edits if kind == "d"}
    wholly = sum(1 for m in re.finditer(r"\S+", text) if set(range(*m.span())) <= deleted)
    page = views.html(f"<p>{''.join(out)}</p>")
    assert text_claims.found(schema.Text(text, k + wholly), page)[0] is kept
