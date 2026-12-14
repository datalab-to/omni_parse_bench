"""Proof tests for v1.2 perf optimizations:
1. Shared ET tree (`htmltree.parse_readonly`) is never mutated across `tokens_of_output` (all 4
   readings), `reader.read`, or `tables.parse` over all `tests/` HTML fixtures and random pages.
2. Plain `<p>...</p>` fast path in `reader.read` and `htmltree.parse` is differentially identical
   to full `html5lib` parsing over entities, whitespace, nbsp, comments, CDATA-like text, and
   malformed HTML.
"""

import glob
import random

import html5lib

from omni_parse_bench import chain, tables
from omni_parse_bench.reading import reader
from omni_parse_bench.reading.reader import builder, htmltree, htmlwalk, records, wraps


def _snapshot(el) -> tuple:
    return (
        el.tag,
        tuple(sorted(el.attrib.items())),
        el.text,
        el.tail,
        tuple(_snapshot(c) for c in el),
    )


def _full_html5lib_read(h: str, rules=None, output: bool = True) -> records.Document:
    """Reference `reader.read` bypassing the `<p>` fast path (parses directly via `html5lib`)."""
    rules = records.resolve_rules(rules)
    if "visibility" in rules and "<" in h:
        h = htmltree.OPEN_TITLE.sub(
            lambda m: "<div>" if not htmltree.CLOSE_TITLE.search(h, m.end()) else m[0], h
        )
    h_in = htmltree._STRAY_LT.sub("&lt;", h) if "stray_lt" in rules else h
    root = html5lib.parse(h_in, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    maths: dict[int, str] = {}
    bare: set[int] = set()
    for el in list(root.iter("math")):
        maths[id(el)] = wraps.math_source(el)
        if (
            "space_charged" in rules
            and len(el) == 0
            and el.attrib.get("display") != "block"
            and maths[id(el)]
            and "$" not in maths[id(el)]
        ):
            bare.add(id(el))
        el.text = None
        for kid in list(el):
            el.remove(kid)
    hidden = (
        (lambda el: el.tag in htmltree.DROP_TAGS or htmltree.is_hidden_element(el))
        if "visibility" in rules
        else (lambda el: el.tag in ("script", "style", "head", "title"))
    )
    b = builder.Builder(rules, output)
    htmlwalk.traverse(root, hidden, b, rules, maths, bare)
    return b.finish()


def _random_html_pages(n: int = 120) -> list[str]:
    rng = random.Random(20261212)
    frags = [
        "<p>hello world</p>",
        "<p>$x^2 + y^{3}$</p>",
        "<math><mi>x</mi><mo>+</mo><mn>1</mn></math>",
        "<table><tr><th>A</th><td>10<sup>2</sup></td></tr></table>",
        "<div style='display:none'>hidden</div>",
        "<script>var a = 1;</script>",
        "<!-- comment -->",
        "<span>a &amp; b &nbsp; c</span>",
        "<p>a ![alt](x.png) b</p>",
        "<p>1 2 3 4</p>",
        "<s>struck</s>",
        "<p>line1<br/>line2</p>",
    ]
    pages = []
    for _ in range(n):
        k = rng.randint(1, 10)
        pages.append("".join(rng.choice(frags) for _ in range(k)))
    return pages


def test_shared_tree_unmutated_across_all_readings():
    fixture_paths = sorted(glob.glob("tests/**/*.html", recursive=True))
    pages = [open(p, encoding="utf-8").read() for p in fixture_paths] + _random_html_pages(2000)
    assert len(pages) >= 2000

    for h in pages:
        htmltree.parse_readonly.cache_clear()
        root = htmltree.parse_readonly(h)
        before = _snapshot(root)

        # Run all readings that share `_parse_readonly`
        reader.read(h)
        chain.tokens_of_output(h, in_cell=False)
        chain.tokens_of_output(h, in_cell=True)
        tables.parse(h)

        after = _snapshot(root)
        assert after == before, "shared ET tree was mutated during reading"


def test_plain_p_fast_path_differential_vs_html5lib():
    adversarial_bodies = [
        "",
        " ",
        "   \t\n\f  ",
        "hello world",
        "a\u00a0b",
        "a &amp; b &lt; c &nbsp; d",
        "<!-- comment -->",
        "<![CDATA[raw]]>",
        "a < b > c",
        "x\ry\r\nz",
        "a\x00b",
        "$x^2 + y^2$",
        r"\(a + b\)",
        "a ![Secret phrase](x.png) b",
        "<s>struck</s>",
        "<p>nested</p>",
        "unclosed <span",
        "100% αβγ ①②③ ½",
        "A B C D",
        "  leading and trailing  ",
    ]
    rng = random.Random(42)
    alphabet = "abc123 \t\n\r\f\u00a0<>&$![]()-_\x00αβ"
    for _ in range(200):
        adversarial_bodies.append("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40))))

    for body in adversarial_bodies:
        h = f"<p>{body}</p>"
        got = reader.read(h)
        ref = _full_html5lib_read(h)
        assert got.tokens == ref.tokens, f"tokens mismatch for {h!r}"
        assert got.blocks == ref.blocks, f"blocks mismatch for {h!r}"
        assert got.text == ref.text, f"text mismatch for {h!r}"
        assert got.combed == ref.combed, f"combed mismatch for {h!r}"
