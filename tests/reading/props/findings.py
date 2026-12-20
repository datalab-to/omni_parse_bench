"""Collect the distinct disagreements of a same-rendering property, one shortest witness each.

    uv run python -m tests.reading.props.findings [examples]

Not a test: it runs the pair generators without failing on the first miss and prints, per rewrite and
per first-differing-token signature, the shortest pair of sources that read differently.
"""

from __future__ import annotations

import sys
import unicodedata

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from omni_parse_bench.reading import classes

from . import pagegen as g
from .test_same_rendering import stream


# disagreements already reported: a source holding one is left out so the next one shows
def _text(nodes) -> str:
    return "".join(n.text if isinstance(n, g.T) else _text(n.kids) for n in nodes)


KNOWN = [
    lambda text: any(c in classes.NONCHARACTERS for c in text),  # an entity that writes a noncharacter
    lambda text: "\\%" in text or "\\$" in text,  # an escape split by an element or a comment
]


def signature(x, y) -> str:
    tx, ty = x[0], y[0]
    for a, b in zip(tx, ty, strict=False):
        if a != b:
            ca = "".join(sorted({unicodedata.category(c) for c in a[1]}))
            cb = "".join(sorted({unicodedata.category(c) for c in b[1]}))
            return (
                f"token {a[0]}[{ca}] vs {b[0]}[{cb}]"
                + (" markup" if a[3] != b[3] else "")
                + (" cell" if a[4] != b[4] else "")
            )
    if len(tx) != len(ty):
        return "token count"
    return "blocks/headings/lists"


def main(n: int) -> None:
    best: dict[tuple[str, str], tuple[int, str, str]] = {}

    @settings(
        max_examples=n,
        deadline=None,
        database=None,
        derandomize=False,
        suppress_health_check=list(HealthCheck),
    )
    @given(g.page(), g.STYLES, g.STYLES, st.integers(0, 5), st.sampled_from(["style"] + sorted(g.REWRITES)))
    def run(tree, sa, sb, seed, name):
        if name == "style":
            a, b = g.render(tree, sa), g.render(tree, sb)
        else:
            a, b = g.render(tree, sa), g.render(g.REWRITES[name](tree, seed), sa)
        if any(k(_text(tree)) for k in KNOWN):
            return
        x, y = stream(a), stream(b)
        if x != y:
            key = (name, signature(x, y))
            if key not in best or len(a) + len(b) < best[key][0]:
                best[key] = (len(a) + len(b), a, b)

    run()
    for (name, sig), (_, a, b) in sorted(best.items()):
        print(f"[{name}] {sig}\n   {a!r}\n   {b!r}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
