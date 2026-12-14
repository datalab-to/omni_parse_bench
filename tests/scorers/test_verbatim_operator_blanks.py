"""The blanks beside a math operator sign are not content, a line break among them either
(docs/scoring/chain.md, N1).
Real case: tables_derived-PMC2346484.1_doc-p2-vc-14, a verbatim whose gold wraps its line after
`38.4 ±` and whose
outputs write `38.4±38.8`."""

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, runners, text_claims, verbatim

REAL = (
    "number of ME cells per 1000 ductal cells on cytology\nsmears was 5.1 ± 5.5, 30.8 ± 25, 28.3 "
    "± 20.2, and 38.4 ±\n"
    "38.8 in malignant, carcinoma in situ, PBD and benign\nbreast lesions"
)


def page(text: str) -> views.Html:
    return views.html("<p>" + text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</p>")


def verbatim_ok(gold: str, text: str) -> bool:
    return verbatim.verbatim(verbatim.Verbatim(None, None, gold, 0), page(text))[0]


def present_ok(gold: str, text: str) -> bool:
    return runners.TYPES["present"][1](text_claims.Present(text_claims.Text(gold, 0)), page(text))[0]


def repeat_ok(gold: str, text: str) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Text(gold, 0), 1), page(text))[0]


@pytest.mark.parametrize(
    "out",
    [
        "number of ME cells per 1000 ductal cells on cytology smears was 5.1±5.5, 30.8±25, 28.3±20.2, "
        "and 38.4±38.8 in malignant, carcinoma in situ, PBD and benign breast lesions",
        "number of ME cells per 1000 ductal cells on cytology smears was 5.1 ± 5.5, 30.8 ± 25, "
        "28.3 ± 20.2, and 38.4 ± 38.8 in malignant, carcinoma in situ, PBD and benign breast lesions",
        "number of ME cells per 1000 ductal cells on cytology smears was 5.1 ±5.5, 30.8± 25, 28.3 "
        "± 20.2, and 38.4 ±38.8 in malignant, carcinoma in situ, PBD and benign breast lesions",
    ],
)
def test_the_real_gold_with_a_wrapped_line_beside_a_sign_is_one_text(out):
    assert verbatim_ok(REAL, out)


@pytest.mark.parametrize("sign", ["±", "×", "÷", "≤", "≥", "≠", "≈"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("a {s}\nb", "a{s}b"),
        ("a {s}\nb", "a {s} b"),
        ("5 {s}\n3 mm", "5{s}3 mm"),
        ("a{s}b", "a {s}\nb"),
        ("a {s} b", "a{s}b"),
        ("a{s}b", "a {s} b"),
        ("x {s}\n5", "x{s}5"),
    ],
)
def test_a_blank_or_a_line_break_beside_a_sign_is_free(sign, gold, out):
    gold, out = gold.format(s=sign), out.format(s=sign)
    assert verbatim_ok(gold, out) and present_ok(gold, out) and repeat_ok(gold, out)


@pytest.mark.parametrize(
    "gold, out", [("5 =\n3", "5=3"), ("5 <\n3", "5<3"), ("5 >\n3", "5>3"), ("12,5 =\n3", "12,5 = 3")]
)
def test_an_equals_or_comparison_between_numbers_is_free_too(gold, out):
    assert verbatim_ok(gold, out)


@pytest.mark.parametrize(
    "gold, out",
    [
        ("a ±\nb", "a×b"),
        ("5.1 ± 5.5", "5.1 ± 5.6"),
        ("5.1 ±\n5.5", "5.1±5.6"),
        ("38.4 ±\n38.8", "38.4±3.88"),
        ("a ×\nb", "ab"),
        ("a ×\nb", "a b"),
    ],
)
def test_a_changed_sign_or_number_still_fails(gold, out):
    assert not verbatim_ok(gold, out)
