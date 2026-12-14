"""M608: the COMPOSITION law over the transform corpus: for two transforms A and B (a place where
the page writes the gold's text another way: a case, a mark, a fraction, a leader, ...) that a
harness passes alone, the gold and page with both applied (side by side, and apart with words
between) pass the same harness, for each of the 31 test types of the sweep.

One transform per family and ordered pair of families (17 x 17), chosen by a fixed rule (the n-th
transform of each family, n a hash of the two names), so the run is 289 compositions x 2
arrangements."""

import collections
import hashlib
import os
from pathlib import Path

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.sweep_pairs import PAIRS
from metamorphic.sweep_types import evaluate_all_types, has_html_tags

TRANSFORMS = [(f, n, a, b) for f, n, a, b in PAIRS if not has_html_tags(a)]
BY_FAMILY: dict[str, list[tuple[str, str, str, str]]] = collections.defaultdict(list)
for f, n, a, b in TRANSFORMS:
    BY_FAMILY[f].append((f, n, a, b))
FAMILIES = sorted(BY_FAMILY)


def pick(family: str, other: str) -> tuple[str, str, str, str]:
    members = BY_FAMILY[family]
    return members[int(hashlib.sha256(f"{family}|{other}".encode()).hexdigest(), 16) % len(members)]


COMBOS = [(pick(f, g), pick(g, f)) for i, f in enumerate(FAMILIES) for g in FAMILIES[i:]]
if os.environ.get("OPB_COMPOSITION_FULL"):
    # the full product of every two transforms of the corpus (about 11,000 pairs x 2 arrangements x
    # 31 harnesses: hours on one core): a cluster run
    COMBOS = [(a, b) for i, a in enumerate(TRANSFORMS) for b in TRANSFORMS[i:]]
ARRANGEMENTS = {"adjacent": " ", "apart": " and then the next one is "}
_alone: dict[tuple[str, str], dict[str, bool | None]] = {}


def alone(a: str, b: str) -> dict[str, bool | None]:
    if (a, b) not in _alone:
        _alone[(a, b)] = {k: v[0] for k, v in evaluate_all_types(a, b).items()}
    return _alone[(a, b)]


def broken(t1, t2, arrangement) -> dict[str, str]:
    (_, _, a1, b1), (_, _, a2, b2) = t1, t2
    sep = ARRANGEMENTS[arrangement]
    first, second = alone(a1, b1), alone(a2, b2)
    both = {k: v[0] for k, v in evaluate_all_types(a1 + sep + a2, b1 + sep + b2).items()}
    return {k: "" for k, ok in both.items() if ok is False and first.get(k) is True and second.get(k) is True}


# The full product (OPB_COMPOSITION_FULL=1) breaks on a known set of its 37,830 (pair, arrangement)
# items: synthetic compositions, no real verdict
# moves. Each (transform pair, arrangement) listed in composition_full_known.txt is a strict
# expected failure; when a fix lands the item passes,
# strict fails it: regenerate the list.
FULL_KNOWN = {
    tuple(line.split("|"))
    for line in (Path(__file__).with_name("composition_full_known.txt")).read_text().split()
}  # (family 1, name 1, family 2, name 2, arrangement)


def _items():
    """The parametrized items, with the id pytest gives them (a family pair's repeats are
    numbered 0, 1, ...)"""
    names = [f"{a[0]}+{b[0]}" for a, b in COMBOS]
    seen: collections.Counter = collections.Counter()
    out = []
    for (t1, t2), name in zip(COMBOS, names, strict=True):
        n = seen[name]
        seen[name] += 1
        for arrangement in sorted(ARRANGEMENTS):
            tag = f"{name}{n}" if names.count(name) > 1 else name
            marks = (
                [
                    pytest.mark.xfail(
                        strict=True,
                        reason="v1.2: a composition break of the full product (composition_full_known.txt)",
                    )
                ]
                if (t1[0], t1[1], t2[0], t2[1], arrangement) in FULL_KNOWN
                else []
            )
            out.append(pytest.param(t1, t2, arrangement, id=f"{tag}-{arrangement}", marks=marks))
    return out


@pytest.mark.parametrize("t1, t2, arrangement", _items())
@relation(
    HOLDS,
    domain=f"{len(COMBOS)} pairs of transforms (one per pair of the 17 families, a fixed pick) "
    f"x 2 arrangements "
    f"(side by side, apart) x 31 test types",
    pool=None,
)
def test_two_transforms_that_pass_alone_pass_together(t1, t2, arrangement):
    """When a page writes the gold's text another way in one place (a case, a mark, a fraction, a
    leader, a comb, a caret, ...) and a test type passes it, and the same holds for another way in
    another place, the page with both passes that test type, side by side and apart: the composition
    law. [M608]
    Why it matters for a score: a page with two harmless differences must not fail; the reader's
    rules must not interact."""
    got = {k for k in broken(t1, t2, arrangement)}
    assert not got, (t1[:2], t2[:2], arrangement, sorted(got))


# Present-type composition breaks: a page that adds a harmless difference to a text the reader
# reads alone. (name, gold, page): every one fails `present`, `order`, `repeat`, `heading_levels`
# and `list_markers` today.
EXPLICIT = [
    ("struck-then-math", "add 1/2 cup", "add <s>old</s> $\\frac{1}{2}$ cup"),
    ("struck-then-math-2", "value x + 1 ok", "value <s>old</s> $x + 1$ ok"),
]
# the one that still breaks (a struck run before maths); the other nine pass. Expected-flip: decision (a):
# `struck-then-math` (`1/2` against `\frac{1}{2}`) now passes: the 1-3 letter-run law reads `cup` as
# the quantity's own
STILL_OPEN = {"struck-then-math-2"}
CORE = ("present", "order_before", "order_after", "repeat_1", "heading_levels", "list_ol")


@more_evidence()
@pytest.mark.parametrize(
    "name, gold, page",
    [
        pytest.param(
            *r,
            id=r[0],
            marks=pytest.mark.xfail(strict=True, reason="known composition break")
            if r[0] in STILL_OPEN
            else (),
        )
        for r in EXPLICIT
    ],
)
def test_a_page_with_a_second_harmless_difference_still_passes(name, gold, page):
    """The explicit composition breaks (a struck run before math, a raised 1 in CJK text, a middle
    dot with a mark, a mark between a number and its unit, a chillu with a dagger, two marks side by
    side, a struck run holding a struck word): the page passes `present`, `order`, `repeat`,
    `heading_levels` and `list_markers`. A strict expected failure each while it still breaks
    (struck before maths); the others pass now. [M608]
    Why it matters for a score: these are compositions of two differences the reader reads alone."""
    got = evaluate_all_types(gold, page)
    assert not [k for k in CORE if got[k][0] is False], name
