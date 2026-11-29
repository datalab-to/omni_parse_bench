"""Spec v1.5m-B/C (the Mark law): the scorer agrees with a brute-force model of the law on random short cases.

The model (`mark_law_model.py`, from the red team) works on one-letter words and marks `[1]`, `[2]`. A case where the
scorer disagrees with the model about the same text without any marks is a word-edit matter, not the Mark law's, and
is left out.
"""
from __future__ import annotations

import random

import pytest

from omni_parse_bench import chain, switches

import mark_law_model as model


def _scorer(gold: str, out: str, k: int) -> bool:
    with switches.set_all(True):
        return chain.match(chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>"), "Words", k)


def _cases(seed: int, n: int):
    rnd = random.Random(seed)
    letters = "abcd"
    out_cases = []
    while len(out_cases) < n:
        g = [rnd.choice(letters) for _ in range(rnd.randint(2, 5))]
        for lab in rnd.sample(["[1]", "[2]"], rnd.randint(1, 2)):
            g.insert(rnd.randint(0, len(g)), lab)
        o = list(g)
        for _ in range(rnd.randint(1, 3)):
            op = rnd.choice(["move", "move", "ins", "del", "sub", "extra", "dupword"])
            ms = [i for i, t in enumerate(o) if t.startswith("[")]
            ws = [i for i, t in enumerate(o) if not t.startswith("[")]
            if op == "move" and ms:
                t = o.pop(rnd.choice(ms))
                o.insert(rnd.randint(0, len(o)), t)
            elif op == "ins":
                o.insert(rnd.randint(0, len(o)), rnd.choice(letters))
            elif op == "del" and len(ws) > 1:
                o.pop(rnd.choice(ws))
            elif op == "sub" and ws:
                o[rnd.choice(ws)] = rnd.choice(letters)
            elif op == "extra":
                o.insert(rnd.randint(0, len(o)), rnd.choice(["[1]", "[2]", "[3]"]))
            elif op == "dupword" and ws:
                i = rnd.choice(ws)
                o.insert(i, o[i])
        cost = model.law_cost(g, o)
        if cost is None:
            out_cases.append((g, o, 4, False))
        else:
            out_cases.append((g, o, cost, True))
            if cost:
                out_cases.append((g, o, cost - 1, False))
    return out_cases


# Cases where the model and the cells differ: an UNPAIRED output Mark inside the inserted run ('d [2] c a'): the model
# lets the inserted word touch it (cost 1), the cells (two spaces beside it, one free) charge 2. Raised with the red team.
KNOWN = {("a [2] d a b", "a [2] d [2] c a b b", 1)}


def _plain(tokens):
    return [t for t in tokens if not t.startswith("[")]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_scorer_agrees_with_the_model_of_the_mark_law(seed):
    wrong = []
    for g, o, k, want in _cases(seed, 150):
        words_g, words_o = " ".join(_plain(g)), " ".join(_plain(o))
        plain = model.law_cost(_plain(g), _plain(o))
        if plain is None or _scorer(words_g, words_o, k) != (plain <= k):
            continue  # the words alone already differ from the model
        if (" ".join(g), " ".join(o), k) in KNOWN:
            continue
        if _scorer(" ".join(g), " ".join(o), k) != want:
            wrong.append((" ".join(g), " ".join(o), k, want))
    assert not wrong, wrong[:5]
