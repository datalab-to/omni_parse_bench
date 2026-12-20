"""Characterization of `reader.read` and `reader.tokenize` before their refactor: the exact tokens, blocks and
text of a fixed corpus under every rule on and every rule off are pinned by hash of their repr."""

import dataclasses
import hashlib

from omni_parse_bench.reading import reader

CORPUS = [
    "",
    "plain text 12.5 kg and 3 m/s",
    "<p>a<b>b</b><i>c<u>d</u></i> e</p><p>f</p>",
    "<table><tr><td>1</td><td colspan=2>2 kg</td></tr><tr><td "
    "rowspan=2>3</td><td>4</td><td>5</td></tr><tr><td>6</td><td>7</td></tr></table>",
    "<td>stray cell</td><tr><td>x",
    "<ol start=3><li>one<li>two<ul><li>nested</ul></ol>",
    "<pre>a  b\n c</pre><p>a  b\n c</p>",
    "<div hidden>no</div><span style='display:none'>no</span><p "
    "style='visibility:hidden'>x</p>yes<script>1</script><style>p{}</style>",
    "<title>unclosed <p>shown</p>",
    "<head><title>t</title></head><body>body</body>",
    "<p>x <y then and <z</p>",
    "<img alt='an alt' src=a> ![md alt](u.png) <input type=checkbox checked> <input type=radio> <input "
    "value=v> <input type=hidden value=h>",
    "<p>inline $x^2$ and <math><msup><mi>x</mi><mn>2</mn></msup></math> and <math "
    "display='block'><annotation encoding='application/x-tex'>E=mc^2</annotation></math></p>",
    "<math><msub><mi>a</mi><mi>b</mi></msub></math><math><mi>q</mi><mo>+</mo></math>",
    "line<br>break<br/>wbr<wbr>here<br>",
    "<figcaption>cap</figcaption><h1>h</h1><blockquote>q</blockquote><code>c</code>",
    "<p>unclosed <b>bold <i>both</b> italic</i>",
    "<table><table><tr><td>in</td></tr></table></table>",
    "<template>t</template><noscript>n</noscript>vis",
    "日本語のテキスト 12 ℃   x y",
    "<checked></checked><unchecked></unchecked>",
    "<p>costs \\$5 and \\$6, 5 \\% off, a\\$b</p>",
    "<p>$a$ then \\$ then $b+c$ and $x^2$ 3 m^2 and $$d$$</p>",
    "<p>x<sup>2</sup> y<sub>1</sub> z<sup>n</sup><sub>m</sub> 10<sup>-3</sup> m<sup>2</sup></p>",
    "<p>$\\alpha \\le \\beta$ <b>$q</b> r$ \\( s \\) $unclosed</p>",
    "<p>a\u0001b \ufffd a\ue000b 5\u00b0C 12 \u00b5m 3\u2009kg</p>",
    "<table><tr><td>- item</td><td>1 - 2</td></tr></table><p>- item 4-<br>ing</p>",
]


def stable(x):
    """`x` with every set sorted, so the hash does not depend on string hash randomization."""
    if isinstance(x, (set, frozenset)):
        return sorted(stable(e) for e in x)
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        fields = [
            f
            for f in dataclasses.fields(x)
            # (a token's marks are read through `.marks`; its `parts` are only a Bullet's)
            if not (
                isinstance(x, reader.Token) and (f.name == "marks" or (f.name == "parts" and not x.parts))
            )
        ]
        return (type(x).__name__, [stable(getattr(x, f.name)) for f in fields])
    if isinstance(x, (list, tuple)):
        return [stable(e) for e in x]
    if isinstance(x, dict):
        return {k: stable(v) for k, v in x.items()}
    return x


def digest(doc) -> str:
    return _h((doc.tokens, doc.blocks, doc.text))


def _h(x) -> str:
    return hashlib.sha256(repr(stable(x)).encode()).hexdigest()[:16]


def run(i: int) -> str:
    return digest(reader.read(CORPUS[i]))


def test_read_corpus():
    got = [run(i) for i in range(len(CORPUS))]
    assert got == PINNED["all_out"]


def test_tokenize_corpus():
    got = [_h(reader.tokenize(h)) for h in CORPUS]
    assert got == PINNED["tok_False"]


PINNED: dict[str, list[str]] = {
    "all_out": [
        "e8339f77803cd73f",
        "358ed53da2e0f239",
        "d7a5b20671de8259",
        "5b2a36929e0c1412",
        "a23e18cde15d8dc4",
        "6fd2e4c8b9b7ced5",
        "a592fb4e956b6cc4",
        "b080760ed8d8da5f",
        "f257655f48f8c930",
        "dd7fe70223383c50",
        "09806b4049790180",
        "bc72f6d8526f2d34",
        "383ec386bece76f9",
        "741d7b33e018e33f",
        "564e6f0cbb7fe1dc",
        "910d2da57d3ef14b",
        "50a129be50d8ea99",
        "e8e9574f6cda6f8b",
        "a238ade63c5cec00",
        "b3fff495dd0a4afa",
        "15cabbc2e893e8ee",
        "25f30337c6fad168",
        "5c04a1e30ae6cac4",
        "ca9a37799cd4eb4d",
        "4b0d5e7957663491",
        "3f87db9feda015b5",
        "5000e10ed77c7099",
    ],
    "tok_False": [
        "4f53cda18c2baa0c",
        "e968c454adbf36f9",
        "c476b01694121c5b",
        "667908bab9b7e617",
        "3f2c93c7a51cfaf3",
        "bc2641f22df80b45",
        "a01152b5ce65b61f",
        "f201984bee3958d9",
        "09eddcbad1654751",
        "ec07606a781f4a66",
        "193d87c99b16381a",
        "85cde4082f5392e3",
        "422f7d353f778604",
        "7409c9b21090188f",
        "2acba6928152fa5f",
        "f7835327692fae75",
        "9ccd931941000a8c",
        "f4015a84eb9c631e",
        "7c8be3e02eaa3f4c",
        "10e93acd296b268c",
        "1932524755c20c5d",
        "5dc38c17ad31b77f",
        "6d6d74d529f153e3",
        "e552b967537353ff",
        "f1a4979adbc7d3d0",
        "be46de288b4444df",
        "549c10d1c13ec6c5",
    ],
}
