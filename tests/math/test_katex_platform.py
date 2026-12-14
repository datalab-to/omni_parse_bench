"""The same LaTeX renders to the same MathML (or the same error) on every platform: a committed fixture of the
gold latex strings (a stable sample and every one that errors, such as `\\tag` outside display mode) with the
hash of each result, taken on macOS and found identical on Linux (sky jobs 11371 and 11372: all 6,298 gold
strings, both modes, digest 237fa821df7bba05). CI on Linux and development on macOS check one file (P7)."""

import hashlib
import json
from pathlib import Path

from omni_parse_bench.math import _pykatex, katexread

FIXTURE = json.loads((Path(__file__).with_name("katex_platform_fixture.json")).read_text(encoding="utf-8"))


def render(tex: str, display: bool) -> str:
    k = katexread.runtime()
    try:
        r = _pykatex.render(
            tex,
            output="mathml",
            display_mode=display,
            strict="ignore",
            throw_on_error=True,
            trust=False,
            macros=k.macros,
            katex_js=katexread.KATEX,
            limits=k.limits,
        )
        return hashlib.sha256(r.encode()).hexdigest()[:16]
    except BaseException as ex:
        return f"ERR:{type(ex).__name__}:{str(ex)[:200]}"


def test_every_fixture_string_renders_to_the_recorded_result():
    assert len(FIXTURE) > 500
    wrong = {
        t[:60]: (want, got)
        for t, modes in FIXTURE.items()
        for m, want in modes.items()
        if (got := render(t, m == "True")) != want
    }
    assert not wrong, list(wrong.items())[:3]


def test_the_fixture_holds_both_renders_and_the_display_only_errors():
    values = [v for modes in FIXTURE.values() for v in modes.values()]
    errors = sum(v.startswith("ERR:") for v in values)
    assert errors >= 100 and len(values) - errors > 500
    assert "[(N) / (Z)]^{1/2}" in FIXTURE
