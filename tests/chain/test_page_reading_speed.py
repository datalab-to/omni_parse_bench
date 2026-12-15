"""Small stand-ins for long struck-through forms and leader-heavy newspaper pages."""

from omni_parse_bench import chain


def test_struck_form_maps_dropped_tokens_once_per_search(monkeypatch):
    html = "<p>" + "ordinary field text " * 100 + "<s>wrong</s> corrected value</p>"
    out = chain.tokens_of_output(html)
    gold = chain.tokens_of_gold("corrected value")
    calls = 0
    original = chain.readings.dropped_struck

    def counted(tokens):
        nonlocal calls
        calls += 1
        return original(tokens)

    monkeypatch.setattr(chain.readings, "dropped_struck", counted)
    with chain.page_run():
        assert chain.windows(gold, out, chain.WORDS)
    # One calculation to find the deleted spans; no scan for each output token.
    assert calls <= 2


def test_repeated_claims_reuse_alternate_newspaper_readings_and_cells(monkeypatch):
    html = "<p>" + "entry ......... value and 12<sup>3</sup> " * 40 + "</p>"
    out = chain.tokens_of_output(html)
    gold = chain.tokens_of_gold("entry value")
    original = chain.align._cells
    builds = []

    def counted(tokens, point, **kwargs):
        if not kwargs["gold"]:
            builds.append(id(tokens))
        return original(tokens, point, **kwargs)

    monkeypatch.setattr(chain.align, "_cells", counted)
    with chain.page_run():
        first = chain.windows(gold, out, chain.WORDS)
        count = len(builds)
        second = chain.windows(gold, out, chain.WORDS)
    assert first == second
    assert count > 0
    assert len(builds) == count


def test_cached_readings_stay_unchanged_across_claims():
    out = chain.tokens_of_output("<p>entry ....... value 12<sup>3</sup></p>")
    with chain.page_run():
        chain.windows(chain.tokens_of_gold("entry value"), out, chain.WORDS)
        page = chain.readings._PAGE_RUN.get()
        cached = {
            key: value[1]
            for key, value in page.items()
            if key[0] in {"set_apart", "leader_blanked"} and value[0] is out and value[1] is not None
        }
        assert {key[0] for key in cached} == {"set_apart", "leader_blanked"}
        snapshots = {key: tuple(value) for key, value in cached.items()}
        chain.windows(chain.tokens_of_gold("value"), out, chain.WORDS)
        for key, value in cached.items():
            assert page[key][1] is value
            assert tuple(value) == snapshots[key]
