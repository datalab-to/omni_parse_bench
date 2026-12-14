"""A `Qty` token whose per-character marks are not as long as its text (`³/₄`: one mark set for three
characters) must not make the marks reader raise: the scorer must never raise on any output. Each character
of such a token takes the marks all of its marks share, so the words around it keep their own marks."""

from omni_parse_bench import chain
from omni_parse_bench.reading.reader import markmap

MISMATCHED = "³/₄"


def _marked(html: str) -> markmap.Marked:
    return markmap.tokens_to_marked(chain.tokens_of_output(html))


def test_the_page_has_a_mismatched_token():
    toks = chain.tokens_of_output(f"<p>a {MISMATCHED} b</p>")
    assert any(len(t.text) != len(t.marks) for t in toks)


def test_mismatched_token_does_not_raise_and_streams_agree():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    assert len(got.text) == len(got.char_tok) == len(got.marks)


def test_italic_span_beside_mismatched_token_is_italic():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    at = got.text.index("limb")
    assert all("italic" in got.marks[k] for k in range(at, at + 4))


def test_plain_span_beside_mismatched_token_is_not_italic():
    got = _marked(f"<p>reaching {MISMATCHED} of the <i>limb</i></p>")
    at = got.text.index("of")
    assert all("italic" not in got.marks[k] for k in range(at, at + 2))
