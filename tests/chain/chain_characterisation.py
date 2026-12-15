"""Records what `chain.cells` and `chain.windows` produce on the repository's data rows, for the refactor of
`chain/__init__.py`.

Not a test of any rule: it pins the current output (the cell tuples, the token-to-span map they index, the
actual windows and their budgets) so that moving code out of `chain.cells` / `chain._search` / the Mark
lattice can be checked before any verdict is. `record(row)` returns one digest per (gold, output
variant, point, budget, keep_marks) so a diff names the first change.
"""

import hashlib
import json
from pathlib import Path

from omni_parse_bench import chain

DATA = Path(__file__).resolve().parents[1] / "data"  # also run as a script: no `support` import
ROW_FILES = ("reflexive_rows", "mark_rework_rows")
PINS = Path(__file__).resolve().parent / "chain_characterisation_pins.json"


def rows() -> list[dict]:
    out = []
    for name in ROW_FILES:
        out += [
            json.loads(line) for line in (DATA / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        ]
    return out


def golds(test: dict) -> list[str]:
    args = test["args"]
    if test["test_type"] == "order":
        return [args["before"]["text"], args["after"]["text"]]
    if test["test_type"] == "verbatim":
        return [args["content"]["text"], args["start"]["text"], args["end"]["text"]]
    return [args["content"]["text"]]


def variants(html: str):
    yield "id", html
    if len(html) > 12:
        k = len(html) // 2
        yield "dropchar", html[:k] + html[k + 1 :]
    yield "table", f"<table><tr><td>{html}</td><td>x</td></tr></table>"


def _h(parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, default=repr).encode()).hexdigest()[:12]


# cost-only fields added after the pins were first recorded: the windows pin their effect
_NEW_FIELDS = ("cont", "role", "block", "lone", "num_edge")


def _cell(c) -> tuple:
    """The cell as the pins hash it: the fields of the original tuple (`cont`, `role`, `block` and `lone` only
    change costs or where a digit gap ends: the windows pin them)."""
    return tuple(v for f, v in zip(type(c)._fields, c, strict=True) if f not in _NEW_FIELDS)


def record(row: dict) -> str:
    """One digest for a row : cells of both sides, the token spans, every
    window and budget."""
    parts = []
    for text in golds(row["test"]):
        g = chain.tokens_of_gold(text)
        for vname, html in variants(row["html"]):
            o = chain.tokens_of_output(html)
            keeps = (False, True)
            for point in chain.POINTS:
                for keep in keeps:
                    parts.append(
                        [
                            text[:20],
                            vname,
                            point,
                            keep,
                            [repr(t) for t in g],
                            [repr(t) for t in o],
                            [_cell(c) for c in chain.cells(g, point, gold=True, keep_marks=keep)],
                            [_cell(c) for c in chain.cells(o, point, gold=False, keep_marks=keep)],
                            [
                                _cell(c)
                                for c in chain.cells(
                                    o,
                                    point,
                                    gold=False,
                                    keep_marks=keep,
                                    free_marks=True,
                                )
                            ],
                        ]
                    )
                for k in (0,) if point == chain.CASED else (0, 1):
                    parts.append(
                        [
                            text[:20],
                            vname,
                            point,
                            k,
                            [tuple(w) for w in chain.windows(g, o, point, k)],
                            [tuple(w) for w in chain.windows(g, o, point, k, whole=True)],
                        ]
                    )
    return _h(parts)


def record_all() -> dict[str, dict[str, str]]:
    return {"all": {r["id"] + "#" + str(i): record(r) for i, r in enumerate(rows())}}


if __name__ == "__main__":  # python tests/chain/chain_characterisation.py --write
    import sys

    recorded = record_all()
    if "--write" in sys.argv:
        PINS.write_text(json.dumps(recorded, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print({c: _h(sorted(d.items())) for c, d in recorded.items()})
