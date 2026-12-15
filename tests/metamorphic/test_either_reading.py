"""M601: the either-reading law as ONE generated relation: a feature a page may or may not print (a
struck run, a comb, a raised run, a
footnote mark) gives the page two readings (as printed, and with the feature out), and a positive
claim passes on either, at any length of
the feature, in every positive test type; a negative claim sees the printed reading. It replaces the
per-feature, per-type rows M313, M502,
M503, M527, M570, M571 and M572 (their case rows stay), so a new feature, type or length is one
entry in a table below."""

import pytest

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests


def parse(kind, args, settings=None):
    t = {
        "id": "a",
        "test_type": kind,
        "output_type": "html",
        "derivation": "authored",
        "tags": [],
        "args": args,
        "settings": settings or {},
    }
    return _tests.parse("p", {"tests": [t]})[0].params


def a(s):
    return {"text": s, "max_diffs": 0}


def run(kind, args, html, settings=None):
    return runners.run(kind, parse(kind, args, settings), views.html(html))[0]


# the positive test types: (gold reading, the page's inner html) -> verdict
def present(r, inner):
    return run("present", {"content": a(r)}, f"<p>{inner}</p>")


def order(r, inner):
    return run("order", {"before": a("Start"), "after": a(r)}, f"<p>Start</p><p>{inner}</p>")


def verbatim(r, inner):
    return run(
        "verbatim",
        {"start": a("ZZSTART"), "content": a(r), "end": a("ZZEND")},
        f"<p>ZZSTART {inner} ZZEND</p>",
    )


def repeat(r, inner):
    return run(
        "present", {"content": a(r)}, f"<p>{inner}</p><p>{inner}</p>"
    )  # the claim "at least once" (repeat >= 1) is present


def table_cell(r, inner):
    return run("table_cell", {"cell": a(r)}, f"<table><tr><td>{inner}</td></tr></table>")


def heading(r, inner):
    return run(
        "heading_levels",
        {"headings": [a(r), a("Next heading")]},
        f"<h1>{inner}</h1><h2>Next heading</h2>",
        {"depths": [0, 1]},
    )


def list_item(r, inner):
    return run(
        "list_markers", {"items": [a(r), a("second item")]}, f"<ol><li>{inner}</li><li>second item</li></ol>"
    )


TYPES = {
    "present": present,
    "order": order,
    "verbatim": verbatim,
    "repeat": repeat,
    "table_cell": table_cell,
    "heading": heading,
    "list": list_item,
}


def struck(n):
    """A struck run of n characters (n // 6 + 1 words) in 4 spellings, glued or spaced: readings
    with and without it."""
    run_ = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    out = []
    for tag in (
        "<s>{}</s>",
        "<del>{}</del>",
        "<strike>{}</strike>",
        '<span style="text-decoration: line-through">{}</span>',
    ):
        out.append(
            (
                f"Smith {tag.format(run_)} and Jones",
                ["Smith and Jones", f"Smith {run_} and Jones"],
                ["Smith and Jonas"],
            )
        )
        out.append(
            (f"Smith{tag.format(run_)} and Jones", ["Smith and Jones"], ["Smith and Jonas"])
        )  # glued to the word
        out.append((f"Smith and Jones{tag.format(run_)}", ["Smith and Jones"], ["Smith and Jonas"]))
    return out


def comb(n):
    """A comb of n+1 boxes (digits): joined and as written."""
    boxes = [str((3 * k + 4) % 10) for k in range(n + 1)]
    joined, spaced = "".join(boxes), " ".join(boxes)
    wrong = list(boxes)
    wrong[0] = "9" if boxes[0] != "9" else "5"
    return [
        (f"N° {sep.join(boxes)}", [f"N° {joined}", f"N° {spaced}"], [f"N° {' '.join(wrong)}"])
        for sep in (" ", "|", " | ")
    ]


def raised(n):
    """A raised run of n digits after a host word: read as a mark (the host alone) and as text
    (the host with its digits)."""
    digits = "".join(str((7 * k + 3) % 10) for k in range(n))
    glyphs = digits.translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return [
        (
            f"Smith{form(digits, glyphs)} and Jones",
            ["Smith and Jones", f"Smith{digits} and Jones"],
            ["Smyth and Jones"],
        )
        for form in (lambda d, g: f"<sup>{d}</sup>", lambda d, g: g)
    ] + [
        (
            f"Smith [{digits}] and Jones",
            ["Smith and Jones", f"Smith [{digits}] and Jones"],
            ["Smyth and Jones"],
        )
    ]


FEATURES = {"struck": struck, "comb": comb, "raised": raised}
LENGTHS = [1, 2, 3, 4, 5, 8, 12, 13, 20, 21, 30, 45]
# (feature, type) -> why a type does not read a feature as `present` does
EXCEPT = {
    (
        "raised",
        "verbatim",
    ): "verbatim reads a footnote mark inside the region as text (verbatim.md, The comparison)",
}


def blank_field_struck(n):
    """A struck entry (n characters) in a blank field, in a paragraph, a table cell and a list
    item, and the value written beside it."""
    entry = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    label = "Date of birth:"
    blank = lambda page: run("present", {"content": a(label)}, page, {"blank_after": True})
    bad = []
    for tag in ("<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"):
        struck_ = tag.format(entry)
        for page in (
            f"<p>{label} {struck_}</p>",
            f"<table><tr><td>{label}</td><td>{struck_}</td></tr></table>",
            f"<ul><li>{label} {struck_}</li></ul>",
        ):
            if not blank(page):
                bad.append(("must pass", n, page))
        if blank(f"<p>{label} {struck_} 01/02/1990</p>"):
            bad.append(("must fail", n, "value beside the struck entry"))
    return bad


def format_struck(n):
    """`format` (a bold span followed by a context): a struck run inside the span, before it and after it."""
    entry = " ".join("x" * 5 for _ in range(n // 6 + 1))[:n].strip(" ") or "x"
    bad = []
    for tag in ("<s>{}</s>", "<del>{}</del>", "<strike>{}</strike>"):
        t = tag.format(entry)
        for shown in (
            f"<b>Sm{t}ith</b> and Jones",
            f"{t}<b>Smith</b> and Jones",
            f"<b>Smith</b>{t} and Jones",
        ):
            if not run(
                "format",
                {"span": a("Smith"), "after": a("and Jones"), "marks": {"value": {"bold": True}}},
                f"<p>{shown}</p>",
            ):
                bad.append(("must pass", n, shown))
    return bad


@pytest.mark.parametrize(
    "feature, kind",
    [(f, k) for f in FEATURES for k in TYPES if (f, k) not in EXCEPT]
    + [("struck", "blank_field"), ("struck", "format")],
)
@relation(
    HOLDS,
    domain="3 features (struck run in 4 spellings, comb of 2 to 46 boxes in 3 separators, raised run "
    "or bracketed number in 3 forms) x 7 positive test types x 12 lengths (the old cliffs at 2, "
    "3, 4, 12, 13, 20 and 21 among them), glued and spaced",
    pool=None,
)
def test_a_positive_claim_passes_on_either_reading_at_any_length(feature, kind):
    """A feature a page may or may not print (a struck run, a comb of boxes, a raised or bracketed
    footnote mark) gives the page two readings, as printed and with the feature out; a positive
    claim (`present`, `order`, `verbatim`, `repeat`, `table_cell`, `heading_levels`, `list_markers`,
    a `blank_field` beside a struck entry, and `format` around one) passes on either, at every
    length of the feature; a changed value fails. [M601]
    Why it matters for a score: a limit on the feature's length is a cliff (a run of 20
    characters read, one of 21 not); the law is one: both readings are read and a claim passes on
    either."""
    bad = []
    if kind in ("blank_field", "format"):
        for n in LENGTHS:
            bad += (blank_field_struck if kind == "blank_field" else format_struck)(n)
        assert not bad, (feature, kind, len(bad), bad[:3])
        return
    check = TYPES[kind]
    for n in LENGTHS:
        for inner, passes, fails in FEATURES[feature](n):
            for r in passes:
                if not check(r, inner):
                    bad.append(("must pass", n, r, inner))
            for r in fails:
                if check(r, inner):
                    bad.append(("must fail", n, r, inner))
    assert not bad, (feature, kind, len(bad), bad[:3])
