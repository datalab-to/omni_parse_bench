import pytest

from omni_parse_bench import switches



def test_the_environment_is_read_per_string_and_follows_a_change(monkeypatch):
    """Speed: `OPB_SWITCHES` is parsed once per distinct string; a changed string, `set_all` and `pinned`
    still win in their order."""
    monkeypatch.setenv("OPB_SWITCHES", "none")
    assert not switches.on("osa")
    monkeypatch.setenv("OPB_SWITCHES", "all,-osa")
    assert switches.on("word_edges") and not switches.on("osa")
    monkeypatch.setenv("OPB_SWITCHES", "none")
    assert not switches.on("word_edges")
    with switches.set_all(True):
        assert switches.on("word_edges")
        with switches.pinned(word_edges=False):
            assert not switches.on("word_edges")
    monkeypatch.setenv("OPB_SWITCHES", "nosuchswitch")
    with pytest.raises(ValueError):
        switches.on("osa")
