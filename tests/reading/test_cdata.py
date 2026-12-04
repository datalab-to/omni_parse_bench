"""CDATA: a section in an HTML body is a bogus comment, which ends at the first ">" (WHATWG), so a ">"
inside it ends it early and what follows is text; the text view and the format reader agree."""
from __future__ import annotations


from omni_parse_bench.math import marks
from omni_parse_bench.reading import views

PAGE = "<p>x <![CDATA[a>b]]>c y</p>"


def test_a_gt_inside_cdata_ends_the_bogus_comment_there():
    text = views.html(PAGE).text
    assert "b]]>c" in text and "CDATA" not in text and "a>" not in text, text
    assert marks.read(PAGE).text == marks.fold(text)
    assert marks.read(PAGE).text == "xb]]>cy"


