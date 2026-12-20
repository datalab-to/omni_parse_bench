"""The source lint behind tests/laws/test_architecture.py: AST rules over the package that keep a concept
defined once, in its home module. A rule takes sources (`{path: text}`, paths relative to `omni_parse_bench/`)
and gives `Hit`s; test_architecture.py runs each on a planted violation and on the real tree.
"""

import ast
import importlib.util
import io
import re
import tokenize
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple

PKG = Path(__file__).resolve().parents[2] / "omni_parse_bench"


class Hit(NamedTuple):
    rule: str
    path: str
    line: int
    what: str


# ----------------------------------------------------------------------------------- the concepts with a home
# concept -> (home: the reader, `reading/` (struck: `reading/reader/htmltree.py`, leader:
# `reading/normalize.py`,
# mark: `reading/views.py`, wrap: `reading/reader/wraps.py`, comb: `reading/reader/combs.py`, look-alike:
# `reading/fold.py`) - the rule names the package, the docs the module; path prefixes, names that
# define it, strings that spell it). A definition is a function,
# class or assignment whose name matches; or a string constant that contains one of the spellings.
# the homes: the reader, the chain (marks included) and the math reader (its own normalization)
HOMES = ("reading/", "chain/", "math/")
CONCEPTS: dict[str, tuple[tuple[str, ...], re.Pattern, tuple[str, ...]]] = {
    "struck": (HOMES, re.compile(r"(?i)struck|strike"), ("̵", "̶", "line-through", "s|strike|del")),
    "leader": (HOMES, re.compile(r"(?i)leader"), ()),
    "mark": (HOMES, re.compile(r"(?i)footnote"), ("†‡", "‡§")),
    "wrap": (HOMES, re.compile(r"(?i)wrap|line_?end_?hyphen"), ()),
    "comb": (HOMES, re.compile(r"(?i)comb(?!ining)"), ()),
    "dash": (
        HOMES,
        re.compile(r"(?i)dash|hyphen(?!ated)"),
        ("\u2010\u2011", "\u2013\u2014", "\u2012", "\u2212"),
    ),
    "math-span": (
        HOMES,
        re.compile(r"(?i)math_?span|_MATH_?(SPAN|DELIM\w*)\b|math_?delim|_LATEX_SPAN"),
        ("$$",),
    ),
    "look-alike": (HOMES, re.compile(r"(?i)look_?alike|aliases"), ()),
}
# the files the rules read: the scoring code, never the harness (providers) nor the cli
SCORING = ("reading/", "chain/", "math/", "tables/", "scorers/")
# text normalizers belong to the reader and the chain
NORMALIZER_HOMES = HOMES
NORMALIZER_SCOPE = ("tables/", "scorers/")
_NORMALIZERS = {"casefold", "lower", "upper", "swapcase", "translate", "maketrans"}
# a name that is the cap of a concept (a threshold), and the constants it may be written as
_CAP_NAME = re.compile(
    r"(?i)(struck|strike|leader|mark|wrap|comb)\w*(max|min|chars|words|run|len|width|cap)"
    r"|(max|min|chars|words|run|len|width|cap)\w*(struck|strike|leader|mark|wrap|comb)"
)


def _in(path: str, prefixes: Iterable[str]) -> bool:
    return any(path.startswith(p) for p in prefixes)


def _names(node: ast.AST) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [t.id for t in targets if isinstance(t, ast.Name)]
    return []


def _strings(node: ast.AST) -> Iterable[str]:
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            yield n.value


def _tree(path: str, text: str) -> ast.AST | None:
    try:
        return ast.parse(text, filename=path)
    except SyntaxError:
        return None


# ------------------------------------------------------------------------------------------ predicate-home
def predicate_home(sources: Mapping[str, str]) -> list[Hit]:
    """A single-concept predicate defined outside its home module: a function, class or name for the
    concept, or a regex or set spelling it, in a scoring module that is not the concept's home."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if not _in(path, SCORING) or (tree := _tree(path, text)) is None:
            continue
        for concept, (homes, name_re, spellings) in CONCEPTS.items():
            if _in(path, homes):
                continue
            for node in ast.walk(tree):
                if not _names(node) and not isinstance(node, (ast.Assign, ast.AnnAssign)):
                    continue
                if any(h.line == getattr(node, "lineno", -1) and h.path == path for h in hits):
                    continue  # one hit per definition, for the first concept it belongs to
                if any(name_re.search(n) for n in _names(node)):
                    hits.append(Hit("predicate-home", path, node.lineno, f"{concept}: {_names(node)[0]}"))
                elif spellings and isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    if any(s in v for v in _strings(node.value) for s in spellings):
                        hits.append(Hit("predicate-home", path, node.lineno, f"{concept}: {_names(node)[0]}"))
    return hits


# ---------------------------------------------------------------------------------------- normalizer-home
def normalizer_home(sources: Mapping[str, str]) -> list[Hit]:
    """A text normalizer (`casefold`, `lower`, `upper`, `swapcase`, `translate`, `maketrans`,
    `unicodedata.normalize`) in scoring code that is not the reader or the chain."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if (
            not _in(path, NORMALIZER_SCOPE)
            or _in(path, NORMALIZER_HOMES)
            or (tree := _tree(path, text)) is None
        ):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and re.match(
                r"_?(fold|casefold|normali[sz]e)\w*$", node.name
            ):
                hits.append(Hit("normalizer-home", path, node.lineno, f"def {node.name}"))  # a local fold
                continue
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if (
                name in _NORMALIZERS
                or (name == "normalize" and "unicodedata" in ast.unparse(f))
                or (isinstance(f, ast.Name) and f.id == "normalize")
            ):
                hits.append(Hit("normalizer-home", path, node.lineno, name))
    return hits


# ---------------------------------------------------------------------------------------- numeric-normalizer
_SEPARATORS = {",", ".", "\u00a0", "\u202f", "\u2009"}


def numeric_normalizer(sources: Mapping[str, str]) -> list[Hit]:
    """A numeric normalizer in scoring code outside the reader and the chain: `float(`, `Decimal(`, or a
    `.replace` that strips a digit separator, which would make `1,000` equal `1000` ."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if (
            not _in(path, NORMALIZER_SCOPE)
            or _in(path, NORMALIZER_HOMES)
            or (tree := _tree(path, text)) is None
        ):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if (
                isinstance(f, ast.Name)
                and f.id in ("float", "Decimal")
                or (isinstance(f, ast.Attribute) and f.attr == "Decimal")
            ):
                hits.append(Hit("numeric-normalizer", path, node.lineno, ast.unparse(f)))
            elif (
                isinstance(f, ast.Attribute)
                and f.attr == "replace"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value in _SEPARATORS
            ):
                hits.append(Hit("numeric-normalizer", path, node.lineno, "replace of a separator"))
    return hits


# ---------------------------------------------------------------------------------------- named-threshold
def _bare_int(n: ast.AST) -> bool:
    return (
        isinstance(n, ast.Constant)
        and isinstance(n.value, int)
        and not isinstance(n.value, bool)
        and n.value > 1
    )


def named_threshold(sources: Mapping[str, str]) -> list[Hit]:
    """A cap of a concept with a home that is not a named constant in the concept's home module: a constant
    named for the cap (`_MARK_CHARS`) assigned outside the home, or a comparison of something named for
    the concept with a bare integer outside the home."""
    hits: list[Hit] = []
    homes = ["reading/"]  # the caps live in the reader
    for path, text in sources.items():
        if not _in(path, SCORING) or _in(path, homes) or (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.Assign, ast.AnnAssign))
                and node.value is not None
                and _bare_int(node.value)
            ):
                for n in _names(node):
                    if _CAP_NAME.search(n):
                        hits.append(
                            Hit("named-threshold", path, node.lineno, f"{n} defined outside its home")
                        )
            if isinstance(node, ast.Compare):
                sides = [node.left, *node.comparators]
                if any(_bare_int(s) for s in sides) and any(
                    _CAP_NAME.search(n.id if isinstance(n, ast.Name) else n.attr)
                    for s in sides
                    for n in ast.walk(s)
                    if isinstance(n, (ast.Name, ast.Attribute))
                ):
                    hits.append(
                        Hit("named-threshold", path, node.lineno, "a bare integer against a concept cap")
                    )
    return hits


# ---------------------------------------------------------------------------------------------- class-home
CLASSES_PATH = "reading/classes.py"
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})")
_BRACKET = re.compile(r"\[\^?((?:\\.|[^\]\\])+)\]")


def _class_table() -> dict[str, frozenset[str]]:
    """{constant: its members} of the symbol classes of `reading/classes.py`: every public string of 2 or more
    characters."""
    spec = importlib.util.spec_from_file_location("_opb_classes", PKG / CLASSES_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {
        n: frozenset(v) for n, v in vars(module).items() if n.isupper() and isinstance(v, str) and len(v) >= 2
    }


def _decoded(lit: str) -> str:
    return _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1) or m.group(2), 16)), lit)


# the classes whose ASCII members alone (two of them in a bare set or a regex `[...]`) spell the class
ASCII_CLASSES = frozenset({"SIGNS", "MINUS_SIGNS", "PLUS_SIGNS", "FOOTNOTE_MARKS", "MARKDOWN_LIST_MARKERS"})


def _spelling(lit: str, every: frozenset[str]) -> tuple[set[str], set[str], set[str]]:
    """The characters a string literal spells with: (every non-ASCII character, the ASCII characters of a
    bare set or a regex `[...]`, the characters inside a regex `[...]`)."""
    text = _decoded(lit)
    ascii_set: set[str] = set()
    if len(text) <= 48 and text and all(c in every for c in text):
        ascii_set |= {c for c in text if ord(c) < 128}  # a bare set: a literal made only of class members
    bracketed: set[str] = set()
    for m in _BRACKET.finditer(text):
        body = m.group(1)
        escaped = {body[i + 1] for i in range(len(body) - 1) if body[i] == "\\"}
        plain = re.sub(r"\\.", "", body)
        bracketed |= (
            set(plain) - {"-"} | ({"-"} if plain.startswith("-") or plain.endswith("-") else set()) | escaped
        )
    return {c for c in text if ord(c) > 127}, ascii_set | {c for c in bracketed if ord(c) < 128}, bracketed


def class_home(sources: Mapping[str, str]) -> list[Hit]:
    """A string literal outside `reading/classes.py` (and the harness) that spells a symbol class again:
    two members of one class of `reading/classes.py`, or one non-ASCII member beside an ASCII one, in a
    membership test (`x in "..."`) or in a regex `[...]`. A class is defined once, in
    `reading/classes.py`, and imported. An ASCII character counts only in a bare set (a literal made
    only of class members) or a regex `[...]`, and two ASCII ones only for `ASCII_CLASSES`."""
    table = _class_table()
    every = frozenset(c for members in table.values() for c in members)
    hits: list[Hit] = []
    for path, text in sources.items():
        if path == CLASSES_PATH or path.startswith("harness/") or (tree := _tree(path, text)) is None:
            continue
        docs = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body
            and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
        }
        tests = {
            id(c)
            for n in ast.walk(tree)
            if isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops)
            for c in n.comparators
            if isinstance(c, ast.Constant) and isinstance(c.value, str)
        }
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docs:
                continue
            non_ascii, ascii_set, bracketed = _spelling(node.value, every)
            for name, members in table.items():
                wide, narrow = non_ascii & members, ascii_set & members
                if (
                    len(wide) >= 2
                    or (wide and (narrow or id(node) in tests or wide & bracketed))
                    or (name in ASCII_CLASSES and len(narrow) >= 2)
                ):
                    hits.append(
                        Hit("class-home", path, node.lineno, f"{name}: {''.join(sorted(wide | narrow))!r}")
                    )
                    break
    return hits


# ------------------------------------------------------------------------------------------ skip-without-law
def _literal(v: ast.AST) -> str:
    """The text of a string constant, or the literal parts of an f-string ('' for anything computed)."""
    if isinstance(v, ast.Constant) and isinstance(v.value, str):
        return v.value
    if isinstance(v, ast.JoinedStr):
        return "".join(p.value for p in v.values if isinstance(p, ast.Constant) and isinstance(p.value, str))
    return ""


def _reason_text(node: ast.Call, name: str) -> str:
    """The reason a skip or xfail call gives, as a string: its literal text ('' when it gives none or a
    computed one)."""
    for k in node.keywords:
        if k.arg == "reason" and _literal(k.value):
            return _literal(k.value)
    pos = 1 if name.endswith("skipif") else 0
    if name.endswith(("mark.skip", "mark.xfail")) and node.args:
        pos = 0
    if len(node.args) > pos:
        return _literal(node.args[pos])
    return ""


def skip_without_law(sources: Mapping[str, str], headings: Iterable[str]) -> list[Hit]:
    """A skip, `skipif` or `xfail` (a mark or a call) in a test whose reason names no proposition heading
    of laws.md: a test is not skipped or expected to fail without a written proposition."""
    laws = [h.strip().lower() for h in headings if h.strip()]
    hits: list[Hit] = []
    for path, text in sources.items():
        if (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for d in node.decorator_list:  # a bare `@pytest.mark.skip` has no reason either
                    if not isinstance(d, ast.Call) and ast.unparse(d).endswith(("mark.skip", "mark.xfail")):
                        hits.append(Hit("skip-without-law", path, d.lineno, ast.unparse(d)))
            if not isinstance(node, ast.Call):
                continue
            f = ast.unparse(node.func)
            if not f.endswith(("mark.skip", "mark.xfail", "mark.skipif", "pytest.skip", "pytest.xfail")):
                continue
            reason = _reason_text(node, f).lower()
            if not any(h in reason for h in laws):
                hits.append(Hit("skip-without-law", path, node.lineno, f))
    return hits


_UNICODE_ESCAPE_RE = re.compile(r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|N\{[^}]+\})")


def literal_non_ascii(sources: Mapping[str, str]) -> list[Hit]:
    """A literal non-ASCII code point, escape form (`\\uXXXX`, `\\UXXXXXXXX`, `\\N{...}`), or `chr(0x...)`
    constant (outside docstrings) outside the declared character home (`reading/classes.py`, `reading/ucd.py`,
    and generated tables; plus `harness/`, `math/katex/`, `math/_pykatex/`)."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if (
            path in (CLASSES_PATH, "reading/ucd.py")
            or path.startswith(("harness/", "math/katex/", "math/_pykatex/"))
            or (tree := _tree(path, text)) is None
        ):
            continue
        docs = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body
            and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
            and isinstance(n.body[0].value.value, str)
        }
        doc_lines = {
            n.body[0].value.lineno
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.body
            and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
            and isinstance(n.body[0].value.value, str)
        }
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.STRING and tok.start[0] not in doc_lines:
                if m := _UNICODE_ESCAPE_RE.search(tok.string):
                    hits.append(Hit("non-ascii-literal", path, tok.start[0], m.group(0)))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docs
                and any(ord(c) >= 128 for c in node.value)
            ):
                hits.append(Hit("non-ascii-literal", path, node.lineno, repr(node.value[:40])))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "chr"
                and len(node.args) == 1
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, int)
            ):
                hits.append(Hit("non-ascii-literal", path, node.lineno, ast.unparse(node)))
    return hits


def read_tree(root: Path, *globs: str) -> dict[str, str]:
    """{path relative to root: source} of the python files under it."""
    return {
        str(p.relative_to(root)): p.read_text(encoding="utf-8")
        for g in globs
        for p in sorted(root.glob(g))
        if "vendor" not in p.parts
    }
