"""CDATA under `visibility`: a section in an HTML body is a bogus comment, which ends at the first ">"
(WHATWG), so a ">" inside it ends it early and what follows is text; the text view and the format reader
agree. With the switch off, both read it as before: as text."""
from __future__ import annotations

import pytest

from omni_parse_bench import marks, switches, views

PAGE = "<p>x <![CDATA[a>b]]>c y</p>"


@pytest.mark.parametrize("alt", [True, False], ids=["alt_text_out", "alt_text_in"])
def test_a_gt_inside_cdata_ends_the_bogus_comment_there(alt):
    with switches.set_all(True), switches.using(alt_text_out=alt):
        text = views.html(PAGE).text
        assert "b]]>c" in text and "CDATA" not in text and "a>" not in text, text
        assert marks.read(PAGE).text == marks.fold(text)
        assert marks.read(PAGE).text == "xb]]>cy"


def test_with_visibility_off_cdata_is_read_as_text_as_before():
    with switches.set_all(False):
        assert "<![CDATA[a>b]]>c" in views.html(PAGE).text
        assert marks.read(PAGE).text == "x<![cdata[a>b]]>cy"
