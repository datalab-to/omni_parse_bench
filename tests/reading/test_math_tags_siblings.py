"""`htmltext.math_tags_to_tex` with several `<math>` siblings in one parent: no IndexError, text and tails kept,
and the output equals the old snapshot-index implementation wherever that one did not crash."""

import copy
import glob
import re

from omni_parse_bench import score
from omni_parse_bench.reading.reader import htmltext
from omni_parse_bench.reading.reader.htmltree import parse_readonly, serialize
from omni_parse_bench.scorers.unit_tests import tests as gold


def _old_math_tags_to_tex(markup: str) -> str:
    """The pre-fix function, verbatim (reads `list(parent)[idx - 1]` live after removals)."""
    if "<math" not in markup.lower():
        return markup
    root = copy.deepcopy(parse_readonly(markup))
    changed = False
    for parent in list(root.iter()):
        for idx, child in enumerate(list(parent)):
            if isinstance(child.tag, str) and child.tag == "math":
                rep = htmltext.math_element_text(child)
                tail = child.tail or ""
                if idx:
                    prev = list(parent)[idx - 1]
                    prev.tail = (prev.tail or "") + rep + tail
                else:
                    parent.text = (parent.text or "") + rep + tail
                parent.remove(child)
                changed = True
    if not changed:
        return markup
    body = root.find("body")
    return serialize(body if body is not None else root)


def _m(tex: str) -> str:
    return f'<math><semantics><annotation encoding="application/x-tex">{tex}</annotation></semantics></math>'


def test_two_and_three_sibling_maths_keep_text_and_tails() -> None:
    two = f"<td>a {_m('x')} b {_m('y')} c</td>"
    out2 = htmltext.math_tags_to_tex(f"<div>{two}</div>")
    assert "<math" not in out2
    assert re.sub(r"<[^>]+>", "", out2).split() == ["a", "$x$", "b", "$y$", "c"]
    three = f"<td>{_m('x')}p{_m('y')}<b>q</b>r{_m('z')}s</td>"
    out3 = htmltext.math_tags_to_tex(f"<div>{three}</div>")
    assert "<math" not in out3
    assert "<b>q</b>" in out3
    assert re.sub(r"<[^>]+>", "", out3) == "$x$p$y$qr$z$s"


def test_matches_old_where_old_did_not_crash() -> None:
    cases = [
        f"<td>a {_m('x')} b</td>",
        f"<td>{_m('x')} b</td>",
        f"<td><i>i</i>{_m('x')}t<b>b</b></td>",
        "<td>no math</td>",
    ]
    for path in sorted(glob.glob("tests/**/*.html", recursive=True)):
        with open(path, encoding="utf-8", errors="replace") as fh:
            cases.append(fh.read())
    checked = 0
    for markup in cases:
        try:
            want = _old_math_tags_to_tex(markup)
        except IndexError:
            continue
        assert htmltext.math_tags_to_tex(markup) == want
        checked += 1
    assert checked >= 4


def test_table_cell_passes_on_cell_with_several_math_siblings() -> None:
    html = f"<table><tr><td>a {_m('x')} b {_m('y')} c {_m('z')}</td><td>d</td></tr></table>"
    tests = gold.parse(
        "p",
        {
            "tests": [
                {
                    "id": "a",
                    "test_type": "table_cell",
                    "output_type": "html",
                    "derivation": "authored",
                    "tags": [],
                    "args": {
                        "cell": {"text": "a $x$ b $y$ c $z$", "max_diffs": 0},
                        "right": {"text": "d", "max_diffs": 0},
                    },
                    "settings": {},
                }
            ]
        },
    )
    res = score({"html": html}, tests)[0]
    assert res.result == "pass", res
