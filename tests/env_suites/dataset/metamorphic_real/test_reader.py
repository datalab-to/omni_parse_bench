"""Dataset-mode @every_real_test checks from test_reader.py."""

from __future__ import annotations

import re

import unicodedata2 as unicodedata
from metamorphic.common import escaped, every_real_test, passes, text_strings
from metamorphic.test_html_and_visibility import _written as written
from metamorphic.test_html_and_visibility import RESERVED

from omni_parse_bench.reading import reader
from omni_parse_bench.scorers.unit_tests import ops
from omni_parse_bench.scorers.unit_tests import tests as gold

from ._helpers import run_meta


def raw_test(kind: str, x: str) -> dict:
    base = {"id": "a", "derivation": "authored", "tags": [], "output_type": "html"}
    if kind == "present":
        return base | {
            "test_type": "present",
            "args": {"content": {"text": x, "max_diffs": 0}},
            "settings": {},
        }
    return base | {
        "test_type": "present",
        "args": {"content": {"text": x, "max_diffs": 0}},
        "settings": {"absent": True},
    }


def loadable(kind: str, x: str) -> bool:
    try:
        gold.parse("p", {"tests": [raw_test(kind, x)]})
    except ValueError:
        return False
    return True


def passes_as(kind: str, x: str, page: str) -> bool:
    """Whether a `kind` test of the text `x` passes on `page`."""
    (t,) = gold.parse("p", {"tests": [raw_test(kind, x)]})
    return passes(t.params, page)


def nfkc(s: str) -> str:
    """A unit's compatibility character is its NFKC spelling in the Quantity that holds it (`0 µM`
    reads `0 μM`;
    spec Q4, qtyscan)."""
    return unicodedata.normalize("NFKC", s)


@every_real_test(
    "text strings", note="each as gold hidden, written as alt text, split across cells, and tokenized"
)
def test_every_real_text_string_is_hidden_by_markup_and_is_covered_by_its_tokens(dataset_ctx, sample_pools):
    """Every real text string, hidden in `display:none` markup, fails its `present` test and passes
    its `absent` test; tokenized, it is covered by its tokens. [M199, M203]
    Why it matters for a score: as for M199 and M203, over the dataset's own strings."""
    strings = sorted({x for t in sample_pools.tests for x in text_strings(t.params)})
    loose = str.maketrans("", "", "\u200b\u200c\u200d^")

    def _check(x: str, _state) -> list[str]:
        if not x.strip() or RESERVED.search(x):
            return []
        errs: list[str] = []
        toks = reader.tokenize(x)
        if nfkc(re.sub(r"\s+", "", "".join(t.text for t in toks))).translate(loose) != nfkc(
            re.sub(r"\s+", "", re.sub(r"(?<=[぀-ヿ一-鿿])\s+(?=[぀-ヿ一-鿿])", "", written(x)))
        ).translate(loose):
            errs.append(f"tokens:{x[:40]}")
        if ops.absent_floor_ok(x) and loadable("absent", x):
            clear = [
                f
                for f in ("Other text on the page.", "Unrelated words about nothing.")
                if passes_as("absent", x, f"<p>{f}</p>")
            ]
            if not clear:
                return [f"no_clear_filler:{x[:40]}"]
            hidden = f'<p>{clear[0]}</p><span style="display:none">{escaped(x)}</span>'
            if not (not passes_as("present", x, hidden) and passes_as("absent", x, hidden)):
                errs.append(f"hidden:{x[:40]}")
        return errs

    bad = run_meta(dataset_ctx, "reader_hidden_and_tokens", strings, _check, item_id=lambda x: ("-", x[:40]))
    assert strings, "no real string: the check is empty"
    assert not bad, f"{len(bad)} strings break, e.g. {bad[:5]}"
