"""A run of four to six ideographic full stops between two words is a leader (a space), as four
dots are (reading/leaders.py holds the one glyph set: dots, the ideographic full stops, middle
dots, the dash family). It was an open strict xfail until the leader-glyph generalisation; it
holds, so the marker is gone."""

import pytest

from metamorphic.gate1 import at, para


@pytest.mark.parametrize("run", ["。。。。", "。。。。。", "｡｡｡｡"])
def test_a_run_of_four_or_more_ideographic_full_stops_between_two_words_is_a_leader(run):
    assert at("a b", para(f"a {run} b"), "text")
