"""M900 to M903: the symbol classes of `omni_parse_bench/reading/classes.py` are each one table
(docs/design.md:
one reader, one fold; docs/scoring/principles.md P2). M900 holds the table to the docs line each
constant cites;
M901 to M903 hold the scorer to it: every member of a class reads as every other in every place a
page can write it
(a paragraph, a table cell, a list item, a lowered or raised run, a figure caption, a markdown
page), the classes the
docs keep apart stay apart."""

import html
import re
import unicodedata
from pathlib import Path

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.gate1 import present
from omni_parse_bench.reading import classes, markdown

ROOT = Path(__file__).resolve().parents[2]
CLASSES_FILE = Path(classes.__file__)

# ------------------------------------------------------------------------------------------ the doc citations
_CITE = re.compile(r'^# (docs/scoring/[\w.-]+\.md):(\d+): "(.*)"$')
_ASSIGN = re.compile(r"^([A-Z][A-Z0-9_]*) = ")
# phrases of the docs that name one character without writing it (the quote lists it by its name)
_NAMED = [
    (r"\ba space\b(?! of)", " "),
    (r"(?<!narrow )no-break space", " "),
    (r"narrow no-break space", " "),
    (r"thin space", " "),
    (r"soft hyphen", "­"),
    (r"left-to-right", "‎"),
    (r"right-to-left", "‏"),
    (r"word joiner", "⁠"),
    (r"byte order mark", "﻿"),
]


def citations() -> list[dict]:
    """The citations of `classes.py`: `# docs/scoring/<file>.md:<line>: "<quote>"` above a block of
    constants. The first
    constant of the block is the one the citation is for; the others of the block (up to the next comment or
    blank line) are its siblings, which may hold a character the quote lists for the class beside it."""
    out, pending, block = [], [], None
    lines, joined = CLASSES_FILE.read_text(encoding="utf-8").splitlines(), []
    for (
        text
    ) in lines:  # a wrapped citation: its quote goes on in the `# ` lines below, up to the closing quote
        if joined and joined[-1].startswith("# docs/scoring/") and not joined[-1].endswith('"'):
            if text.startswith("# "):
                joined[-1] += " " + text[2:]
                continue
        joined.append(text)
    for text in joined:
        if m := _CITE.match(text):
            pending.append(m.groups())
            block = None
        elif a := _ASSIGN.match(text):
            if pending:
                block = {"constants": [a[1]], "cites": pending}
                out.append(block)
                pending = []
            elif block is not None:
                block["constants"].append(a[1])
        else:
            block = None
            if not text.startswith("#"):
                pending = []
    return [
        {"constant": b["constants"][0], "siblings": b["constants"][1:], "file": f, "line": int(n), "quote": q}
        for b in out
        for f, n, q in b["cites"]
    ]


def listed(quote: str) -> list[str]:
    """The characters a quote lists: those in its backticked spans that have no ASCII letter (an
    example such as
    `125 ng/mL` is not a listing), with digits and blanks left out, and the characters it names
    (`a thin space`)."""
    found = []
    for span in re.findall(r"`([^`]*)`", quote):
        span = re.sub(r"<[^>]*>", "", span)
        if not re.search(r"[A-Za-z]", span):
            found += [c for c in span if not c.isspace() and not (c.isascii() and c.isdigit())]
    found += [c for pattern, c in _NAMED if re.search(pattern, quote, re.I)]
    return list(dict.fromkeys(found))


def _kind(chars: str) -> str | None:
    kinds = {
        "raised"
        if "SUPERSCRIPT" in (n := unicodedata.name(c, "")) or n.startswith("MODIFIER LETTER SMALL")
        else "lowered"
        if "SUBSCRIPT" in n
        else None
        for c in chars
    }
    return kinds.pop() if len(kinds) == 1 else None


CITATIONS = citations()


@relation(
    HOLDS,
    domain='every `# docs/scoring/<file>.md:<line>: "<quote>"` citation of classes.py (one test each): '
    "the quote at its line, "
    "and every character it lists in the constant",
    pool=None,
)
@pytest.mark.parametrize(
    "cite", CITATIONS, ids=lambda c: f"{c['constant']}@{Path(c['file']).stem}:{c['line']}"
)
def test_every_character_the_docs_list_for_a_class_is_in_its_constant(cite):
    """Each constant of `reading/classes.py` cites the doc line that lists its members: the quote is
    still at that line, and
    every character the quote lists is in the constant (or in a constant the same doc line is cited
    for, or, for a raised or lowered glyph, in
    another constant of raised or lowered glyphs). [M900]
    Why it matters for a score: the class table is the one place a class is spelled; a member the
    docs list and the table lacks is a page that reads
    differently from the docs, in every type at once."""
    name, where = cite["constant"], f"{cite['file']}:{cite['line']}"
    doc_lines = (ROOT / cite["file"]).read_text(encoding="utf-8").splitlines()
    assert cite["quote"] in doc_lines[cite["line"] - 1], (
        f"{name}: the quote is not at {where}: {cite['quote']!r}"
    )
    members = getattr(classes, name)
    here = {c["constant"] for c in CITATIONS if (c["file"], c["line"]) == (cite["file"], cite["line"])}
    here |= {
        s for c in CITATIONS if (c["file"], c["line"]) == (cite["file"], cite["line"]) for s in c["siblings"]
    }
    for c in listed(cite["quote"]):
        if c in members:
            continue
        if _kind(members) and _kind(c) not in (None, _kind(members)):
            continue  # a lowered glyph listed beside a raised class: another class lists it
        if any(c in getattr(classes, other) for other in here - {name}):
            continue  # another class of the same doc line holds it
        if _kind(c) and any(
            _kind(v) == _kind(c) and c in v
            for n, v in vars(classes).items()
            if n.isupper() and isinstance(v, str) and n != name and len(v) > 1
        ):
            continue  # a raised or lowered glyph that another table of raised or lowered glyphs holds
        pytest.fail(
            f"{name} lacks {c!r} (U+{ord(c):04X} {unicodedata.name(c, '?')}), which {where} lists: "
            f"{cite['quote']!r}"
        )


# -----------------------------------------------------------------------------------------------
# the containers
def containers(before: str, token: str, after: str) -> dict[str, str]:
    """The pages that write `before + token + after`: in a paragraph, a table cell, a list item,
    with the token in a
    lowered run or a raised run, in a figure caption, and as a markdown page."""
    e = lambda s: html.escape(s, quote=False)
    text = before + token + after
    return {
        "p": f"<p>{e(text)}</p>",
        "td": f"<table><tr><td>{e(text)}</td></tr></table>",
        "li": f"<ul><li>{e(text)}</li></ul>",
        "sub": f"<p>{e(before)}<sub>{e(token)}</sub>{e(after)}</p>",
        "sup": f"<p>{e(before)}<sup>{e(token)}</sup>{e(after)}</p>",
        "figcaption": f"<figure><img src='a.png' alt=''><figcaption>{e(text)}</figcaption></figure>",
        "markdown": markdown.to_html(text),
    }


FLAT = (
    "p",
    "td",
    "li",
    "figcaption",
    "markdown",
)  # the places a claim is read as written (a lowered or raised run reads as a mark)

# class -> (members, text before the token, the token with `{}` for the member, text after; the doc
# line that says they agree)
EQUIVALENT = {
    "MINUS_SIGNS": (classes.MINUS_SIGNS, "x = ", "{}5", "", "present-number.md `num-sign`"),
    "PLUS_SIGNS": (classes.PLUS_SIGNS, "x = ", "{}5", "", "present-number.md `num-plus-minus`"),
    "GROUP_SPACES": (classes.GROUP_SPACES, "n ", "1{0}234{0}567", "", "present-number.md:215"),
    "APOSTROPHE_GROUP_MARKS": (classes.APOSTROPHE_GROUP_MARKS, "n ", "1{}234", "", "present-number.md:216"),
    "DECIMAL_POINTS": (classes.DECIMAL_POINTS, "pi ", "3{}14", "", "reader.md:139"),
    "IDEOGRAPHIC_COMMAS + FULLWIDTH_COMMA + ','": (
        classes.IDEOGRAPHIC_COMMAS + "\uff0c,",
        "n ",
        "1{}234",
        "",
        "present-number.md:250",
    ),
    "DASH_FAMILY": (classes.DASH_FAMILY, "a", "{}", "b c", "present-text.md:47 `text-dash`"),
    "BULLETS": (classes.BULLETS, "", "{} alpha", "", "reader.md:220"),
    "CURRENCY_DOLLAR": ("$\uff04", "", "{}5", "", "reader.md:124"),
    "CURRENCY_YEN": ("\u00a5\uffe5", "", "{}5", "", "reader.md:124"),
    "CURRENCY_POUND": ("\u00a3\uffe1", "", "{}5", "", "reader.md:124"),
}


@relation(
    HOLDS,
    domain="11 classes x each member as the gold's and each member as the page's, in 7 places a page "
    "writes it (a paragraph, a table "
    "cell, a list item, a lowered run, a raised run, a figure caption, a markdown page)",
    pool=None,
)
@pytest.mark.parametrize("cls", sorted(EQUIVALENT))
def test_a_claim_with_one_member_of_a_class_reads_the_same_when_the_page_writes_another(cls):
    """A claim that writes one member of a symbol class (a sign before a number, a group space, a
    decimal point, a comma glyph, a dash
    between words, a bullet) is found, or not found, on a page that writes another member of the
    class exactly as on a page that writes the claim's
    own: in a paragraph, a table cell, a list item, a lowered or raised run, a figure caption and a
    markdown page, in both directions. A
    claim written as is on a page is found in every place a claim is read as written. [M901]
    Why it matters for a score: the members of a class are one symbol on the page; a model that
    writes the other member, in a table or in a list, is
    not failed for it."""
    members, before, token, after, _doc = EQUIVALENT[cls]
    wrong = []
    for m in members:
        claim = before + token.format(m) + after
        own = {c: present(claim, page) for c, page in containers(before, token.format(m), after).items()}
        wrong += [f"{cls}: the claim {claim!r} is not found as written in {c}" for c in FLAT if not own[c]]
        for m2 in members:
            for c, page in containers(before, token.format(m2), after).items():
                if present(claim, page) != own[c]:
                    wrong.append(
                        f"{cls}: claim {m!r} ({claim!r}), page {m2!r} in {c}: {present(claim, page)}, "
                        f"as written {own[c]}"
                    )
    assert not wrong, f"{len(wrong)} verdicts differ:\n" + "\n".join(wrong[:20])


# class -> (members, text before the token, the token with `{}` for the member, text after, the
# claim, the doc line)
FREE = {
    "FOOTNOTE_MARKS": (
        classes.FOOTNOTE_MARKS,
        "word",
        "{}",
        " next",
        "word next",
        "reader.md:51, present-text.md:10",
    ),
    "BULLETS": (classes.BULLETS, "", "{} alpha", "", "alpha", "reader.md:220"),
}


@relation(
    HOLDS,
    domain="2 classes (a glued footnote mark after a word, a bullet at a line start) x each member x "
    "7 places; `#` glued to a word "
    "is text",
    pool=None,
)
@pytest.mark.parametrize("cls", sorted(FREE))
def test_a_gold_without_a_free_mark_is_found_on_a_page_that_writes_any_member_of_its_class(cls):
    """A gold that leaves out a footnote mark glued to a word (`word`) or a bullet at the start of a
    line (`alpha`) is found on a page that
    writes any member of the class there, in a paragraph, a table cell, a list item, a lowered or
    raised run, a figure caption and a markdown
    page; a `#` glued to a word is text, and the gold `word` is not found in `word#`. [M902]
    Why it matters for a score: a page's footnote mark or list bullet is free whichever glyph the
    model chose."""
    members, before, token, after, claim, _doc = FREE[cls]
    wrong = [
        f"{cls}: claim {claim!r}, page {m!r} in {c}"
        for m in members
        for c, page in containers(before, token.format(m), after).items()
        if not present(claim, page)
    ]
    assert not wrong, f"{len(wrong)} pages do not hold the claim:\n" + "\n".join(wrong[:20])
    if cls == "FOOTNOTE_MARKS":  # the docs' rule: `#` is not a footnote mark anywhere
        assert not present("word next", "<p>word# next</p>"), (
            "a `#` glued to a word is text (reader.md:51), `word next` is not found in `word# next`"
        )
        assert not present("word next", "<p>word<sup>#</sup> next</p>"), (
            "`#` is not a footnote mark anywhere (reader.md:51), `word next` is not "
            "found in `word<sup>#</sup> "
            "next`"
        )


# class -> (members, before, token, after, doc): members that are different values, none read as another
DISTINCT = {
    "CURRENCY_SIGNS": (
        "".join(dict.fromkeys(unicodedata.normalize("NFKC", c) for c in classes.CURRENCY_SIGNS)),
        "",
        "{}5",
        "",
        "present-text.md:25: a quantity matches only its own spelling",
    ),
    "PERCENT, PER_MILLE, PER_TEN_THOUSAND": (
        "%" + classes.PER_MILLE + classes.PER_TEN_THOUSAND,
        "",
        "5{}",
        "",
        "present-number.md:228-229: `%` is another sign than `‰`, `‱`",
    ),
    "DECIMAL_POINTS vs NOT_DECIMAL_POINTS": (
        ".⋅•",
        "pi ",
        "3{}14",
        "",
        "reader.md:141: `⋅` and `•` are not decimal points",
    ),
    "SIGNS: minus, plus, plus-minus": (
        "-+\u00b1",
        "x = ",
        "{}5",
        "",
        "present-number.md:223: `±5` and `+5` are read as spelled",
    ),
}


@relation(
    HOLDS,
    domain="4 groups of symbols the docs keep apart (currency signs, percent and per mille and per ten "
    "thousand, a decimal point and the "
    "dot operator and the bullet, minus and plus and plus-minus) x every ordered pair x 7 places",
    pool=None,
)
@pytest.mark.parametrize("group", sorted(DISTINCT))
def test_symbols_the_docs_keep_apart_are_not_read_as_each_other_anywhere(group):
    """A claim that writes a currency sign, a percent sign, a per mille or per ten thousand sign, a
    decimal point, or a plus or a minus before a
    number is not found on a page that writes another of them there, in a paragraph, a table cell, a
    list item, a lowered or raised run, a figure
    caption and a markdown page, and is found when the page writes the same one. [M903]
    Why it matters for a score: `$5` and `€5` are different amounts, `5%` and `5‰` different
    rates; a class that folded them would credit a wrong value."""
    members, before, token, after, _doc = DISTINCT[group]
    wrong = []
    for m in members:
        claim = before + token.format(m) + after
        wrong += [
            f"{group}: {claim!r} is not found as written in {c}"
            for c, page in containers(before, token.format(m), after).items()
            if c in FLAT and not present(claim, page)
        ]
        for m2 in members:
            if m2 != m:
                wrong += [
                    f"{group}: claim {m!r} found on a page that writes {m2!r} in {c}"
                    for c, page in containers(before, token.format(m2), after).items()
                    if present(claim, page)
                ]
    assert not wrong, f"{len(wrong)} verdicts are wrong:\n" + "\n".join(wrong[:20])


@more_evidence()
def test_acceptance_arabic_indic_digits_and_a_comma_read_like_ascii_ones():
    """Gold `٠,٢٥٠` is found in `<p>٠,٢٥٠/١٠</p>` as gold `0,250` is found in `<p>0,250/10</p>`. [M901]
    Why it matters for a score: a digit script written with a group or decimal comma and a slash
    must not read differently from the ASCII digits."""
    assert present("٠,٢٥٠", "<p>٠,٢٥٠/١٠</p>") == present("0,250", "<p>0,250/10</p>"), (
        "the Arabic-Indic digits read differently from the ASCII ones"
    )
    assert present("0,250", "<p>0,250/10</p>"), "gold 0,250 is not found in 0,250/10"
    assert present("٠,٢٥٠", "<p>٠,٢٥٠/١٠</p>"), "gold ٠,٢٥٠ is not found in ٠,٢٥٠/١٠"


@more_evidence()
@pytest.mark.parametrize("sp", list(classes.GROUP_SPACES), ids=lambda c: f"U+{ord(c):04X}")
def test_acceptance_a_unit_in_a_lowered_run_after_any_group_space(sp):
    """Gold `5 kg/m` is found in `<p>5<sp><sub>kg/m</sub></p>` for every group space, like in `<p>5
    <sub>kg/m</sub></p>`, and the gold written
    with the space is found in the plain-space page. [M901]
    Why it matters for a score: a model that writes a no-break or thin space before a lowered
    unit is not failed for it."""
    assert present("5 kg/m", f"<p>5{sp}<sub>kg/m</sub></p>") == present(
        "5 kg/m", "<p>5 <sub>kg/m</sub></p>"
    ), "the space changes the verdict"
    assert present(f"5{sp}kg/m", "<p>5 <sub>kg/m</sub></p>") == present(
        "5 kg/m", "<p>5 <sub>kg/m</sub></p>"
    ), "the space in the gold changes the verdict"
    assert present("5 kg/m", "<p>5 <sub>kg/m</sub></p>"), "gold `5 kg/m` is not found in `5 <sub>kg/m</sub>`"


@more_evidence()
@pytest.mark.parametrize("point", ["\u30fb", "\uff65"], ids=lambda c: f"U+{ord(c):04X}")
def test_acceptance_a_katakana_or_half_width_middle_dot_after_a_digit_is_a_decimal_point(point):
    """Gold `3.31` is found in `<p>3・31</p>` and `<p>3･31</p>`, and the gold written with that dot
    is found in `<p>3.31</p>` (reader.md:137-139). [M901]
    Why it matters for a score: the docs list these dots as decimal points after a digit."""
    assert present("3.31", f"<p>3{point}31</p>"), f"gold 3.31 not found in 3{point}31"
    assert present(f"3{point}31", "<p>3.31</p>"), f"gold 3{point}31 not found in 3.31"
