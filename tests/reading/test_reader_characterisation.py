"""Characterization of `reader.read` and `reader.tokenize` before their refactor: the exact tokens, blocks and
text of a fixed corpus under every rule on and every rule off are pinned by hash of their repr."""

import dataclasses
import hashlib

import pytest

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
            f for f in dataclasses.fields(x) if not (isinstance(x, reader.Token) and f.name == "_marks")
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


def run(i: int, rules, output: bool) -> str:
    return digest(reader.read(CORPUS[i], rules=rules, output=output))


@pytest.mark.parametrize("config", ["all_out", "all_in", "none_out", "none_in", "fold_out", "fold_in"])
def test_read_corpus(config):
    rules = {"all": reader.RULES, "none": (), "fold": (*reader.RULES, "math_fold")}[config.split("_")[0]]
    output = config.endswith("out")
    got = [run(i, rules, output) for i in range(len(CORPUS))]
    assert got == PINNED[config]


@pytest.mark.parametrize("output", [False, True])
def test_tokenize_corpus(output):
    got = [_h(reader.tokenize(h, output=output, rules=reader.RULES)) for h in CORPUS]
    assert got == PINNED[f"tok_{output}"]


PINNED: dict[str, list[str]] = {
    "all_out": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "91f4a2742631afa4",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "85171b7173b63e4f",
        "b56b2b711a498a87",
        "eb26e29c454c450c",
        "aba024b21e6f51b1",
        "b4145739f8cadcf3",
        "a3f56424e651424a",
        "a3273f5b74a37e9e",
        "21f891cd5dca6636",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "924241e8185f2258",
        "0a95d2ad9b628790",  # Expected-flip: difflib removed from foldmap; exact fold map (fold_gap_map)
        "24cc2d7f673d710e",
        "4c05c3503e0b967a",
        "00234bfbdd170e4d",
        "b2e3fb5adf2f7413",
        "40f2fe7dfde71a0e",
        "ea39a4979c38ed95",
        "5ce0311398c53950",
    ],
    "all_in": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "91f4a2742631afa4",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "85171b7173b63e4f",
        "b56b2b711a498a87",
        "eb26e29c454c450c",
        "aba024b21e6f51b1",
        "b4145739f8cadcf3",
        "a3f56424e651424a",
        "40e1b640826eb03f",
        "21f891cd5dca6636",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "924241e8185f2258",
        "0a95d2ad9b628790",  # Expected-flip: difflib removed from foldmap; exact fold map (fold_gap_map)
        "24cc2d7f673d710e",
        "4c05c3503e0b967a",
        "cf163dfe0a49dc75",
        "b2e3fb5adf2f7413",
        "3cd00748701d03db",
        "ea39a4979c38ed95",
        "5ce0311398c53950",
    ],
    "none_out": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "cc2be6589666719f",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "0b7ed433e0ebd706",
        "1a6a00f61ad0aa67",
        "e8339f77803cd73f",
        "aba024b21e6f51b1",
        # Expected flip (e34358ac, docs/scoring/reader.md:59): stray '<' is always escaped
        "b4145739f8cadcf3",
        "d04ff230b10680a3",
        "25341c671df04ba2",
        "907f66887c2b5ed0",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "7e9ff71348bdb510",
        "16ba7b78148bd7d6",
        "24cc2d7f673d710e",
        "1fdc46043dafa9e6",
        "f8d9f01794dc0ca5",
        "50f1d968cb7660a6",
        "9c2c7fa952465eec",
        "ccce764a1115be72",
        "5ce0311398c53950",
    ],
    "none_in": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "cc2be6589666719f",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "0b7ed433e0ebd706",
        "1a6a00f61ad0aa67",
        "e8339f77803cd73f",
        "aba024b21e6f51b1",
        # Expected flip (e34358ac, docs/scoring/reader.md:59): stray '<' is always escaped
        "b4145739f8cadcf3",
        "d04ff230b10680a3",
        "25341c671df04ba2",
        "907f66887c2b5ed0",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "7e9ff71348bdb510",
        "16ba7b78148bd7d6",
        "24cc2d7f673d710e",
        "1fdc46043dafa9e6",
        "f8d9f01794dc0ca5",
        "50f1d968cb7660a6",
        "9c2c7fa952465eec",
        "ccce764a1115be72",
        "5ce0311398c53950",
    ],
    "fold_out": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "91f4a2742631afa4",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "85171b7173b63e4f",
        "b56b2b711a498a87",
        "eb26e29c454c450c",
        "aba024b21e6f51b1",
        "b4145739f8cadcf3",
        "a3f56424e651424a",
        "a3273f5b74a37e9e",
        "21f891cd5dca6636",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "924241e8185f2258",
        "0a95d2ad9b628790",  # Expected-flip: difflib removed from foldmap; exact fold map (fold_gap_map)
        "24cc2d7f673d710e",
        "4c05c3503e0b967a",
        "00234bfbdd170e4d",
        "b2e3fb5adf2f7413",
        "40f2fe7dfde71a0e",
        "ea39a4979c38ed95",
        "5ce0311398c53950",
    ],
    "fold_in": [
        "e8339f77803cd73f",
        "6024f7988a3b11eb",
        "ffc11ba8a37a10ec",
        "91f4a2742631afa4",
        "98b3f342c61a61a1",
        "3be7f1951e77e28b",
        "85171b7173b63e4f",
        "b56b2b711a498a87",
        "eb26e29c454c450c",
        "aba024b21e6f51b1",
        "b4145739f8cadcf3",
        "a3f56424e651424a",
        "40e1b640826eb03f",
        "21f891cd5dca6636",
        "5c43b8a61abdc3f5",
        "0f0500dbfcbfce5b",
        "6b0c578aff0266a6",
        "44084d73953edffb",
        "924241e8185f2258",
        "0a95d2ad9b628790",  # Expected-flip: difflib removed from foldmap; exact fold map (fold_gap_map)
        "24cc2d7f673d710e",
        "4c05c3503e0b967a",
        "cf163dfe0a49dc75",
        "b2e3fb5adf2f7413",
        "3cd00748701d03db",
        "ea39a4979c38ed95",
        "5ce0311398c53950",
    ],
    "tok_False": [
        "4f53cda18c2baa0c",
        "dd2197583d52ff37",
        "3b443ad0132ed9bd",
        "2ead43a86d49ac5b",
        "15581e878ae2b5e1",
        "19de16496d96fa48",
        "cce22a1c9da41bbe",
        "c19df8f6fa0895a5",
        "03bd31faaeaf9989",
        "245abcb91c1bfcc4",
        "308470a3e3109acc",
        "26fe21702ed6b4c9",
        "af91147b6b8a290e",
        "80f1d939c988ba61",
        "dd5a0b4fda9e06f2",
        "bb586ed46f4e929b",
        "9d66188a5aa9bc4f",
        "464e6d01ee465b91",
        "fa3dff429f049362",
        "e8402b50018a2d93",
        "04c4b807a80c495f",
        "ad22b338760803e9",
        "b144e7c958a5655e",
        "144c5956aa7540c1",
        "833ace5f4fe04c4e",
        "405c84c86594c6fc",
        "6cdebb4d3929ad75",
    ],
    "tok_True": [
        "4f53cda18c2baa0c",
        "dd2197583d52ff37",
        "3b443ad0132ed9bd",
        "2ead43a86d49ac5b",
        "15581e878ae2b5e1",
        "19de16496d96fa48",
        "cce22a1c9da41bbe",
        "c19df8f6fa0895a5",
        "03bd31faaeaf9989",
        "245abcb91c1bfcc4",
        "308470a3e3109acc",
        "26fe21702ed6b4c9",
        "acddad2cf70996c9",
        "80f1d939c988ba61",
        "dd5a0b4fda9e06f2",
        "bb586ed46f4e929b",
        "9d66188a5aa9bc4f",
        "464e6d01ee465b91",
        "fa3dff429f049362",
        "e8402b50018a2d93",
        "04c4b807a80c495f",
        "ad22b338760803e9",
        "53f63a0bec03c10b",
        "144c5956aa7540c1",
        "3d92142e44931e7e",
        "405c84c86594c6fc",
        "6cdebb4d3929ad75",
    ],
}
