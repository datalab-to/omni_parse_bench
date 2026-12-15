"""Relations of the fold cuts of principle P16 (docs/scoring/principles.md): the Id to Text fold
merges one mark
drawn in two forms and layout that is not text, never which character is written."""

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import fold, views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _present(gold: str, page: str) -> bool:
    t = {
        "id": "a",
        "test_type": "present",
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": {"content": {"text": gold, "max_diffs": 0}},
        "settings": {},
    }
    return runners.run("present", _tests.parse("p", {"tests": [t]})[0].params, views.html(f"<p>{page}</p>"))[
        0
    ]


@relation(
    HOLDS,
    domain="3 Hebrew abbreviations written with a gershayim or an ASCII double quote, as gold and as "
    "page, in the 4 pairings",
    pool=None,
)
@given(st.sampled_from(["צה{}ל", "רא{}ח", "עו{}ד"]), st.booleans(), st.booleans())
def test_the_hebrew_gershayim_is_not_the_ascii_double_quote(form, gold_gershayim, page_gershayim):
    """A gold written with the Hebrew gershayim `״` or the ASCII `"` is found in a page that writes
    the same mark, and not in a page that writes the other one. [M550]
    Why it matters for a score: the gershayim is a mark of its own (principle P16: the fold
    merges one mark drawn in two forms, never a different character); folding it to `"` credited
    a page for a mark it did not print."""
    mark = {True: "״", False: '"'}
    gold, page = form.format(mark[gold_gershayim]), form.format(mark[page_gershayim])
    assert _present(gold, page) == (gold_gershayim == page_gershayim), (gold, page)


@relation(
    HOLDS,
    domain="4 prefixes, 2 raised dots, 3 digit runs: a raised dot between two digits and one leading, "
    "after a sign, a bracket, a currency sign or nothing",
    pool=None,
)
@given(
    st.sampled_from(["", "(", "-", "$"]), st.sampled_from(["·", "∙"]), st.sampled_from(["5", "25", "2480"])
)
def test_a_raised_dot_is_a_decimal_point_in_the_fold_only_between_two_digits(prefix, dot, digits):
    """The Text fold makes a raised dot `.` only between two digits (`2·3` is `2.3`); a leading one
    (`·5`, `(·5)`, `$·5`) stays a raised dot. [M551]
    Why it matters for a score: the fold merges one mark drawn in two forms and never makes a
    character a different one (principle P16); the quantity scan, not the fold, reads a leading
    raised decimal."""
    assert fold.fold(f"{prefix}{dot}{digits}") == f"{prefix}{dot}{digits}".lower().replace("∙", "∙")
    assert fold.fold(f"2{dot}{digits}") == f"2.{digits}"


@relation(
    HOLDS,
    domain="the ideographic full stop and comma between two letters, between a letter and a space, and "
    "between two digits; their full-width compatibility forms",
    pool=None,
)
@given(st.sampled_from(["a{}b", "x a{} b", "日{}本"]), st.sampled_from([("。", "."), ("、", ",")]))
def test_the_ideographic_full_stop_and_comma_fold_only_between_two_digits(form, marks):
    """`。` is folded to `.` between two digits, and `、` to `,` between two digits when exactly
    three follow (a thousands separator); both are left alone elsewhere (`3、5` stays); the
    full-width `．` and `，` are the ASCII marks everywhere. [M552]
    Why it matters for a score: they are CJK marks of their own, not one mark drawn in two forms
    (principle P16); a gold with `a、b` is not found in `a,b`."""
    own, ascii_mark = marks
    tail = "5" if own == "。" else "500"
    assert fold.fold("3" + own + tail) == "3" + ascii_mark + tail
    assert own == "。" or fold.fold("3、5") == "3、5" and fold.fold("3、5000") == "3、5000"
    assert fold.fold(form.format(own)) == form.format(own).lower()
    assert not _present(form.format(own), form.format(ascii_mark)) and not _present(
        form.format(ascii_mark), form.format(own)
    )
    full = {".": "．", ",": "，"}[ascii_mark]
    assert _present(form.format(full), form.format(ascii_mark))
