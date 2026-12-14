"""Differential test proving `chain.readings._HAS_SLASH` never skips `slash_bounds` when `slash_bounds` would
change the tokens of an HTML page (covering every slash-like char, HTML entity, attribute vs text `/`,
closing/self-closing tags, vulgar fractions, and LaTeX `\\frac`)."""

import unicodedata

import pytest

from omni_parse_bench import chain
from omni_parse_bench.reading import reader


def _expected_tokens(html: str):
    rules = chain.reader_rules() | {"slash_bounds"}
    return list(chain.readings._read_output(html, rules))


def _actual_tokens(html: str):
    with chain.slash_bounds("0.23"):
        return list(chain.tokens_of_output(html))


_CASES = [
    # Direct slash-like characters
    "<p>0.23/0.14</p>",
    "<p>0.23\u20440.14</p>",
    "<p>0.23\u22150.14</p>",
    "<p>0.23\uff0f0.14</p>",
    "<p>0.23\u29f80.14</p>",
    # HTML named & numeric entities (including leading zeros and semicolon-less forms)
    "<p>0.23&sol;0.14</p>",
    "<p>0.23&frasl;0.14</p>",
    "<p>0.23&#47;0.14</p>",
    "<p>0.23&#047;0.14</p>",
    "<p>0.23&#47 0.14</p>",
    "<p>0.23&#x2f;0.14</p>",
    "<p>0.23&#X002F;0.14</p>",
    "<p>0.23&#8260;0.14</p>",
    "<p>0.23&#x2044;0.14</p>",
    "<p>0.23&#8725;0.14</p>",
    "<p>0.23&#x2215;0.14</p>",
    "<p>0.23&#10744;0.14</p>",
    "<p>0.23&#x29f8;0.14</p>",
    "<p>0.23&#65295;0.14</p>",
    "<p>0.23&#xff0f;0.14</p>",
    # Attributes vs text, closing tags, self-closing tags
    '<p title="0.23/0.14">0.23 0.14</p>',
    '<a href="https://example.com/0.23/0.14">0.23</a>',
    '<img alt="0.23/0.14" src="x.png"/>',
    "<p>0.23</p><p>0.14</p>",
    "<p>0.23<br/>0.14</p>",
    "<table><tr><td>0.23</td><td>0.14</td></tr></table>",
    "<p>0.23/>0.14</p>",
    "<p>0.23</0.14</p>",
    # Vulgar fractions and LaTeX math
    "<p>1\u00bd and 0.23\u215f0.14</p>",
    r"<p>$\frac{0.23}{0.14}$</p>",
]


@pytest.mark.parametrize("html", _CASES)
def test_has_slash_fast_path_matches_unconditional_slash_bounds(html: str) -> None:
    assert _actual_tokens(html) == _expected_tokens(html)


def test_every_nfkc_slash_unicode_char_matches_unconditional_slash_bounds() -> None:
    base = frozenset(reader.RULES)
    for cp in range(0x110000):
        ch = chr(cp)
        nf = unicodedata.normalize("NFKC", ch)
        if "/" in nf or "\u2044" in nf:
            html = f"<p>0.23{ch}0.14</p>"
            assert _actual_tokens(html) == _expected_tokens(html), f"mismatch on U+{cp:04X}"
            # Also confirm reader.read agrees when _HAS_SLASH skips slash_bounds
            if not chain.readings._HAS_SLASH.search(html):
                assert (
                    reader.read(html, rules=base).tokens
                    == reader.read(html, rules=base | {"slash_bounds"}).tokens
                ), f"skipped U+{cp:04X} despite difference"
