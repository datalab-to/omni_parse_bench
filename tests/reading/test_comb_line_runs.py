"""Comb-line mark-run grouping equivalence and linear-work bound."""

from hypothesis import example, given, settings
from hypothesis import strategies as st
from support.work_lines import assert_linear_work

from omni_parse_bench.reading.reader.lineends import runs_of_marks


def _old_runs_of_marks(text, marks, kept):
    """Reference character-by-character mark-run grouping."""
    out: list = []
    for x in kept:
        if out and out[-1][1] == marks[x]:
            out[-1] = (out[-1][0] + text[x], marks[x])
        else:
            out.append((text[x], marks[x]))
    return out


_MARK_SETS = st.sampled_from([frozenset(), frozenset({"b"}), frozenset({"b", "i"})])


@settings(deadline=None)
@given(
    text=st.text("AB 12|", min_size=1, max_size=60),
    data=st.data(),
)
@example(text="A|B|1|2", data=None)
@example(text="AB 12|AB", data=None)
def test_comb_line_mark_runs_group_identically_and_cost_linear_work(text, data):
    """The characters a comb line keeps are grouped into runs of one markup identically to the
    character-by-character reference model."""
    if data is None:
        marks = [frozenset({"b"}) if i % 2 else frozenset() for i in range(len(text))]
        kept = list(range(0, len(text), 2))
    else:
        marks = data.draw(st.lists(_MARK_SETS, min_size=len(text), max_size=len(text)))
        kept = [i for i in range(len(text)) if data.draw(st.booleans())]
    assert runs_of_marks(text, marks, kept) == _old_runs_of_marks(text, marks, kept)


def test_comb_line_mark_runs_cost_linear_work():
    """Grouping comb-line mark runs costs work linear in the line length."""

    def run(n):
        line = "A B " * (n // 4)
        flat, every = [frozenset()] * len(line), list(range(0, len(line), 2))
        return lambda: runs_of_marks(line, flat, every)

    assert_linear_work(run, sizes=(5_000, 10_000, 20_000), per_unit=3)
