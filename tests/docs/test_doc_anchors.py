"""Documentation anchor, markdown link, and symbol-class citation checks for `docs/` and
`reading/classes.py`."""

import re
from pathlib import Path

import pytest
import unicodedata2 as unicodedata

from omni_parse_bench.reading import classes

ROOT = Path(__file__).resolve().parents[2]
CLASSES_FILE = Path(classes.__file__)

_CITE = re.compile(r'^# (docs/scoring/[\w.-]+\.md)#([\w-]+): "(.*)"$')
_ASSIGN = re.compile(r"^([A-Z][A-Z0-9_]*) = ")
_NAMED = [
    (r"\ba space\b(?! of)", " "),
    (r"(?<!narrow )no-break space", "\u00a0"),
    (r"narrow no-break space", "\u202f"),
    (r"thin space", "\u2009"),
    (r"soft hyphen", "\u00ad"),
    (r"left-to-right", "\u200e"),
    (r"right-to-left", "\u200f"),
    (r"word joiner", "\u2060"),
    (r"byte order mark", "\ufeff"),
]


def citations() -> list[dict]:
    """The citations of `classes.py`: `# docs/scoring/<file>.md#<heading>: "<quote>"` above a block of
    constants."""
    out, pending, block = [], [], None
    lines, joined = CLASSES_FILE.read_text(encoding="utf-8").splitlines(), []
    for text in lines:
        s = text.lstrip()
        if joined and joined[-1].startswith("# docs/scoring/") and not joined[-1].endswith('"'):
            if s.startswith("# "):
                joined[-1] += " " + s[2:]
                continue
        joined.append(s)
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
        {"constant": b["constants"][0], "siblings": b["constants"][1:], "file": f, "anchor": n, "quote": q}
        for b in out
        for f, n, q in b["cites"]
    ]


def listed(quote: str) -> list[str]:
    """The characters a quote lists: those in its backticked spans that have no ASCII letter, with digits
    and blanks left out, and the characters it names (`a thin space`)."""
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


def _slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def section(doc: str, anchor: str) -> str:
    """The text under the heading of `doc` whose GitHub anchor is `anchor`, up to the next heading."""
    lines, seen, fence, start = (ROOT / doc).read_text(encoding="utf-8").split("\n"), {}, False, None
    body: list[str] = []
    for line in lines:
        if line.startswith("```"):
            fence = not fence
        if not fence and re.match(r"#{1,6} ", line):
            if start is not None:
                break
            slug = _slug(line.lstrip("#").strip())
            n = seen[slug] = seen.get(slug, -1) + 1
            if (slug if n == 0 else f"{slug}-{n}") == anchor:
                start = True
            continue
        if start:
            body.append(line)
    assert start, f"{doc} has no heading #{anchor}"
    return "\n".join(body)


def _headings_of(doc: Path) -> set[str]:
    """The GitHub anchors of the headings of `doc`."""
    seen: dict[str, int] = {}
    found, fence = set(), False
    for line in doc.read_text(encoding="utf-8").split("\n"):
        if line.startswith("```"):
            fence = not fence
        if not fence and re.match(r"#{1,6} ", line):
            slug = _slug(line.lstrip("#").strip())
            n = seen[slug] = seen.get(slug, -1) + 1
            found.add(slug if n == 0 else f"{slug}-{n}")
    return found


def test_every_doc_anchor_cited_in_code_and_tests_is_a_heading():
    """Every `<page>.md#<anchor>` that a Python file of the package, its tests or its scripts writes names a
    heading that exists in a page of `docs/`."""
    pages: dict[str, list[Path]] = {}
    for page in (ROOT / "docs").rglob("*.md"):
        pages.setdefault(page.name, []).append(page)
    anchors = {page: _headings_of(page) for group in pages.values() for page in group}
    missing = []
    for top in ("omni_parse_bench", "tests", "scripts"):
        for path in sorted((ROOT / top).rglob("*.py")):
            for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
                for name, anchor in re.findall(r"([A-Za-z0-9_.-]+\.md)#([\w-]+)", line):
                    if not any(anchor in anchors[p] for p in pages.get(name, [])):
                        missing.append(f"{path.relative_to(ROOT)}:{n}: {name}#{anchor}")
    assert not missing, "a cited heading is not in any page of docs/:\n" + "\n".join(missing)


CITATIONS = citations()


@pytest.mark.parametrize(
    "cite", CITATIONS, ids=lambda c: f"{c['constant']}@{Path(c['file']).stem}#{c['anchor']}"
)
def test_every_character_the_docs_list_for_a_class_is_in_its_constant(cite):
    """Each constant of `reading/classes.py` cites the doc line that lists its members: the quote is
    still at that line, and every character the quote lists is in the constant."""
    name, where = cite["constant"], f"{cite['file']}#{cite['anchor']}"
    assert cite["quote"] in section(cite["file"], cite["anchor"]), (
        f"{name}: the quote is not under the heading {where}: {cite['quote']!r}"
    )
    members = getattr(classes, name)
    here = {c["constant"] for c in CITATIONS if (c["file"], c["anchor"]) == (cite["file"], cite["anchor"])}
    here |= {
        s
        for c in CITATIONS
        if (c["file"], c["anchor"]) == (cite["file"], cite["anchor"])
        for s in c["siblings"]
    }
    for c in listed(cite["quote"]):
        if c in members:
            continue
        if _kind(members) and _kind(c) not in (None, _kind(members)):
            continue
        if any(c in getattr(classes, other) for other in here - {name}):
            continue
        if _kind(c) and any(
            _kind(v) == _kind(c) and c in v
            for n, v in vars(classes).items()
            if n.isupper() and isinstance(v, str) and n != name and len(v) > 1
        ):
            continue
        pytest.fail(
            f"{name} lacks {c!r} (U+{ord(c):04X} {unicodedata.name(c, '?')}), which {where} lists: "
            f"{cite['quote']!r}"
        )


def test_every_markdown_link_to_an_anchor_in_docs_is_a_heading():
    """Every Markdown link to an anchor, in a page of `docs/` or the README, names a heading
    that exists in the page it points to."""
    missing = []
    for page in sorted([*(ROOT / "docs").rglob("*.md"), ROOT / "README.md"]):
        text, fence = page.read_text(encoding="utf-8"), False
        for n, line in enumerate(text.split("\n"), 1):
            if line.startswith("```"):
                fence = not fence
            if fence:
                continue
            for target, anchor in re.findall(r"\]\(([^)#\s]*)#([\w-]+)\)", line):
                dest = page if not target else (page.parent / target).resolve()
                if dest.suffix != ".md" or not dest.is_file():
                    continue
                if anchor not in _headings_of(dest):
                    missing.append(f"{page.relative_to(ROOT)}:{n}: {target}#{anchor}")
    assert not missing, "links to a heading that does not exist:\n" + "\n".join(missing)
