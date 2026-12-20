"""Leading raised-dot vs decimal-point fold property (docs/scoring/reader.md)."""

from hypothesis import given
from hypothesis import strategies as st

from omni_parse_bench import chain
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema, text_claims


@given(
    st.sampled_from(["", "(", "-", "+", "$", "£"]),
    st.sampled_from(["·", "∙"]),
    st.text("0123456789", min_size=1, max_size=12),
)
def test_a_leading_raised_dot_is_not_a_decimal_point_and_its_fold_is_idempotent(prefix, dot, digits):
    raised, point = f"{prefix}{dot}{digits}", f"{prefix}.{digits}"
    folded = chain.fold_text(raised)
    assert folded != chain.fold_text(point)
    assert chain.fold_text(folded) == folded
    assert not text_claims.found(schema.Text(raised, 0), views.html(f"<p>{point}</p>"))[0]
    assert not text_claims.found(schema.Text(point, 0), views.html(f"<p>{raised}</p>"))[0]
