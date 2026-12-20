"""The scoring pages and the law tests use the terms of docs/scoring/glossary.md, not the names it retired."""

import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# retired name -> the term that replaced it (the glossary lists both); only names that mean one thing
RETIRED = {
    r"reading points?": "match level",
    r"scoring points?": "match level",
    r"optional sites?": "skippable cell",
    r"hard edges?": "boundary",
    r"\bpresets?\b": "verdict rule",
    r"\blist markers?\b": "list bullet",
    r"\bwritten markers?\b": "list bullet",
    r"\bnumeral markers?\b": "list bullet",
    r"\bfootnote markers?\b": "footnote mark",
    r"\braised (?:runs?|digits?|letters?|forms?|marks?|exponents?)\b": "superscript run",
    r"\blowered (?:runs?|digits?|forms?)\b": "subscript run",
    r"\braised or lowered\b": "superscript or subscript",
    r"\bgates?\b(?<!release gate)": "page check",
    r"(?<!read as )\bWords\b(?!, marks and bullets)": "folded",
    r"\b(?:its|their|whose|another) keys?\b"
    r"|\bthe keys (?:are|meet)\b"
    r"|\b(?:changes?|no) (?:a|the)? ?key\b": "compared form",
    r"\b(?:Home|home) (?:\d|of)\b": "family",
    r"(?<![\w/.\-])[Ll]aws?\b(?!\.md)(?![\w/])": "proposition",
    r"\bP[1-6]\b": "axiom",
}
RX = re.compile("|".join(f"(?:{p})" for p in RETIRED))


def _prose(line: str) -> str:
    """A line without its code spans and link targets: only the words a reader reads."""
    return re.sub(r"`[^`]*`", "", re.sub(r"\]\([^)]*\)", "]", line))


def retired_in_markdown(path: Path) -> list[str]:
    found, fence = [], False
    for n, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if line.startswith("```"):
            fence = not fence
        elif not fence and not line.lstrip().startswith("<!--"):
            found += [f"{path.name}:{n}: {m.group(0)}" for m in RX.finditer(_prose(line))]
    return found


def retired_in_python(path: Path) -> list[str]:
    """Retired names in the comments and docstrings of a test file; its identifiers and data are code."""
    found, prev = [], None
    toks = list(tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline))
    for i, tok in enumerate(toks):
        text = None
        if tok.type == tokenize.COMMENT:
            text = tok.string
        elif tok.type == tokenize.STRING and i + 1 < len(toks) and toks[i + 1].type == tokenize.NEWLINE:
            if prev in (None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
                text = tok.string
        if text:
            for k, row in enumerate(text.split("\n")):
                found += [f"{path.name}:{tok.start[0] + k}: {m.group(0)}" for m in RX.finditer(_prose(row))]
        if tok.type not in (tokenize.NL, tokenize.COMMENT):
            prev = tok.type
    return found


def retired_terms(root: Path = ROOT) -> list[str]:
    found = []
    pages = [*sorted((root / "docs" / "scoring").glob("*.md")), root / "README.md"]
    pages.append(root / "tests" / "laws" / "README.md")
    for page in pages:
        if page.name != "glossary.md":
            found += retired_in_markdown(page)
    for path in sorted((root / "tests" / "laws").glob("*.py")):
        found += retired_in_python(path)
    return found


def test_no_retired_term_in_the_scoring_pages_or_the_law_tests():
    found = retired_terms()
    assert not found, "retired names (the glossary has the terms that replace them):\n" + "\n".join(found)


def test_the_glossary_names_every_retired_term_and_its_replacement():
    glossary = (ROOT / "docs" / "scoring" / "glossary.md").read_text(encoding="utf-8").lower()
    missing = sorted({term for term in RETIRED.values() if term.lower() not in glossary})
    assert not missing, f"the glossary lacks the terms {missing}"


def test_every_axiom_and_definition_cite_names_the_one_that_carries_its_id():
    """A cite `Name (D4)` or `Name (A2)` carries the id of the axiom or definition it names in section 0, so a
    renumbering that reaches one cite and not another is caught (a bare `(A4)` is no name)."""
    laws = (ROOT / "docs" / "scoring" / "laws.md").read_text(encoding="utf-8")
    heads = re.findall(r"^\d+\. \*\*([^*]+?) \(([AD]\d+)\)\.\*\*", laws, re.M)
    carried = {i: n for n, i in heads}
    assert set(carried) == {
        "A1", "A2", "A3", "A4", "A5", "A6",
        "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11", "D12", "D13", "D14",
    }, "section 0 and 0b no longer carry the ids as `**Name (Dn).**`"
    wrong = []
    for page in sorted((ROOT / "docs").rglob("*.md")):
        text = page.read_text(encoding="utf-8")
        for m in re.finditer(r"\(([AD]\d+)\)", text):
            before = text[: m.start()].rstrip(" ")
            named = [i for i, n in carried.items() if before.endswith(n)]
            if named and named != [m.group(1)]:
                line = text.count("\n", 0, m.start()) + 1
                where = f"{page.relative_to(ROOT)}:{line}"
                wrong.append(f"{where}: `{m.group(0)}` follows the name of {named[0]}")
    assert not wrong, "a cite does not name the definition that carries its id:\n" + "\n".join(wrong)
