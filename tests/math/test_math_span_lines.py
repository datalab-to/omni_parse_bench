"""Math spans across inline markup and display math over source line breaks."""

from omni_parse_bench.reading import reader


def test_a_math_span_reads_across_inline_markup_and_a_display_goes_over_its_source_lines():
    toks = reader.read("<p>a $x <b>y</b> z$ b</p>").tokens
    assert any(t.math for t in toks)
    assert any(t.math for t in reader.read("<p>$$\nE=mc^2\n$$</p>").tokens)
