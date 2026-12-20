"""AST, computation, and reproducibility checks for OPB architecture checks 11-31.

Each rule inspects sources (`Mapping[str, str]`, paths relative to `omni_parse_bench/`) or runs
computational / generator checks and returns `Hit(rule, path, line, what)` records so every
failure names `file:line + rule`.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import io
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from collections.abc import Callable, Iterable, Mapping
from enum import Enum
from pathlib import Path
from typing import NamedTuple

from docs.test_public_wording import BANNED, PRIVATE, PROCESS_CODE

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "omni_parse_bench"


class Hit(NamedTuple):
    rule: str
    path: str
    line: int
    what: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: [{self.rule}] {self.what}"


def read_tree(root: Path = PKG, *, exclude_prefixes: tuple[str, ...] = ()) -> dict[str, str]:
    """Read all `.py` files under `root` as `{rel_posix_path: text}`."""
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        if any(rel.startswith(pref) for pref in exclude_prefixes):
            continue
        out[rel] = p.read_text(encoding="utf-8")
    return out


def _tree(path: str, text: str) -> ast.AST | None:
    try:
        return ast.parse(text, filename=path)
    except SyntaxError:
        return None


def _is_dunder(name: str) -> bool:
    return len(name) >= 4 and name.startswith("__") and name.endswith("__")


# --------------------------------------------------------------------------- ONE READING
_READER_ENTRY_ATTRS = frozenset({"read", "tokenize", "visible_html"})
_HTML_PARSERS = frozenset({"html5lib", "lxml", "html.parser", "bs4"})
# the modules of the one LaTeX reader that hold and walk its MathML tree
# (the KaTeX parse, the walk, the reads)
_MATHML_READERS = frozenset({"math/katex.py", "math/mml.py", "math/mmlwalk.py", "math/katexread.py"})
_HTML_PARSER_CALLS = frozenset({"HTMLParser", "BeautifulSoup"})
_HTML_SERIALIZE_CALLS = frozenset({"tostring", "serialize", "innerHTML", "inner_html"})
_READER_INTERNAL_MODS = frozenset(
    {
        "htmltree",
        "htmlwalk",
        "builder",
        "pending",
        "recscan",
        "segwrite",
        "lineends",
        "recemit",
        "linescan",
        "qtyscan",
        "wraps",
        "foldmap",
        "markmap",
    }
)


def check_one_reading(sources: Mapping[str, str]) -> list[Hit]:
    """outside `reading/reader/` (and provider `harness/`), no call to the reader's
    tokenize/parse entry points, html5lib/lxml/html.parser/bs4 parsing, or HTML serialization."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith(("reading/reader/", "harness/", "math/_pykatex/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue

        reader_aliases: set[str] = set()
        imported_entry_names: set[str] = set()
        imported_internal_mods: set[str] = set()
        html_lib_aliases: set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    alias = a.asname or top
                    if a.name in _HTML_PARSERS or top in ("html5lib", "lxml", "bs4"):
                        hits.append(Hit("one-reading", path, node.lineno, f"imports {a.name}"))
                        html_lib_aliases.add(alias)
                    elif a.name.startswith("xml.etree") and path not in _MATHML_READERS:
                        hits.append(Hit("one-reading", path, node.lineno, f"imports {a.name}"))
                        html_lib_aliases.add(a.asname or "ET")
                    elif a.name.endswith("reading.reader"):
                        reader_aliases.add(a.asname or "reader")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                top = mod.split(".")[0]
                if mod in _HTML_PARSERS or top in ("html5lib", "lxml", "bs4"):
                    hits.append(Hit("one-reading", path, node.lineno, f"imports from {mod}"))
                    for a in node.names:
                        html_lib_aliases.add(a.asname or a.name)
                elif mod.startswith("xml.etree") and path not in _MATHML_READERS:
                    hits.append(Hit("one-reading", path, node.lineno, f"imports from {mod}"))
                    for a in node.names:
                        html_lib_aliases.add(a.asname or a.name)
                elif (
                    mod.endswith(tuple(f".{m}" for m in _READER_INTERNAL_MODS))
                    or mod in _READER_INTERNAL_MODS
                ):
                    hits.append(Hit("one-reading", path, node.lineno, f"imports internal reader {mod}"))
                elif mod.endswith(".htmltext") or mod == "htmltext":
                    if path != "reading/views.py":
                        hits.append(Hit("one-reading", path, node.lineno, f"imports internal reader {mod}"))
                elif mod.endswith("reading.reader") or mod == "reader":
                    for a in node.names:
                        alias = a.asname or a.name
                        if a.name in _READER_INTERNAL_MODS or (
                            a.name == "htmltext" and path != "reading/views.py"
                        ):
                            hits.append(
                                Hit("one-reading", path, node.lineno, f"imports reader.{a.name}")
                            )
                            imported_internal_mods.add(alias)
                        elif a.name in _READER_ENTRY_ATTRS:
                            imported_entry_names.add(alias)
                elif mod.endswith("reading") or mod == "reading":
                    for a in node.names:
                        if a.name == "reader":
                            reader_aliases.add(a.asname or "reader")

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                    owner, attr = fn.value.id, fn.attr
                    if owner in reader_aliases and attr in _READER_ENTRY_ATTRS:
                        hits.append(Hit("one-reading", path, node.lineno, f"calls {owner}.{attr}"))
                    elif owner in imported_internal_mods:
                        hits.append(Hit("one-reading", path, node.lineno, f"calls {owner}.{attr}"))
                    elif (
                        owner in html_lib_aliases | imported_internal_mods
                        and attr in _HTML_SERIALIZE_CALLS
                    ) or attr in ("innerHTML", "inner_html"):
                        hits.append(Hit("one-reading", path, node.lineno, f"calls .{attr}()"))
                    elif attr in _HTML_PARSER_CALLS:
                        hits.append(Hit("one-reading", path, node.lineno, f"calls .{attr}()"))
                    elif (
                        attr == "import_module"
                        and node.args
                        and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)
                        and node.args[0].value.split(".")[0] in ("html5lib", "lxml", "bs4")
                    ):
                        hits.append(
                            Hit(
                                "one-reading",
                                path,
                                node.lineno,
                                f"dynamically imports {node.args[0].value}",
                            )
                        )
                elif isinstance(fn, ast.Name):
                    if fn.id in imported_entry_names:
                        hits.append(Hit("one-reading", path, node.lineno, f"calls {fn.id}()"))
                    elif fn.id in _HTML_PARSER_CALLS:
                        hits.append(Hit("one-reading", path, node.lineno, f"calls {fn.id}()"))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value == "html.parser":
                    hits.append(Hit("one-reading", path, node.lineno, "uses 'html.parser'"))

    return hits


# --------------------------------------------------------------------- TEXT IS NEVER REWRITTEN
def _has_text_kw(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "text":
            return True
        if kw.arg is None and isinstance(kw.value, ast.Dict):
            for k in kw.value.keys:
                if isinstance(k, ast.Constant) and k.value == "text":
                    return True
    return False


def check_text_never_rewritten(sources: Mapping[str, str]) -> list[Hit]:
    """outside `reading/reader/`, no construction of `Token` with a `text` argument and no
    `_replace(text=...)` / `replace(..., text=...)` / `object.__setattr__(..., 'text', ...)`."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith(("reading/reader/", "math/_pykatex/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        token_aliases = {"Token"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
                if node.value.id in token_aliases:
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            token_aliases.add(t.id)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            fn_name = (
                fn.attr
                if isinstance(fn, ast.Attribute)
                else (fn.id if isinstance(fn, ast.Name) else None)
            )
            has_starred = any(isinstance(a, ast.Starred) for a in node.args)
            if fn_name in token_aliases and (_has_text_kw(node) or len(node.args) >= 2 or has_starred):
                hits.append(Hit("text-never-rewritten", path, node.lineno, "constructs Token with text"))
            elif fn_name in ("_replace", "replace") and _has_text_kw(node):
                hits.append(Hit("text-never-rewritten", path, node.lineno, f"calls {fn_name}(..., text=...)"))
            elif (
                isinstance(fn, ast.Attribute)
                and fn.attr == "__setattr__"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value == "text"
            ):
                hits.append(
                    Hit("text-never-rewritten", path, node.lineno, "mutates .text via __setattr__")
                )
    return hits


# -------------------------------------------------------------------------- NO PRIVATE REACH
def check_no_private_reach(sources: Mapping[str, str]) -> list[Hit]:
    """package-wide, no import of an underscore name from another module (`from x import _y`)
    and no `x._y` attribute access across modules."""
    pkg_mods = {Path(p).stem for p in sources} | {p.split("/")[0] for p in sources if "/" in p}
    for p in sources:
        parts = p.split("/")
        for part in parts[:-1]:
            pkg_mods.add(part)

    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith("math/_pykatex/"):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue

        imported_pkg_mods: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    last = a.name.split(".")[-1]
                    if last.startswith("_") and not _is_dunder(last):
                        hits.append(Hit("no-private-reach", path, node.lineno, f"imports {a.name}"))
                    if a.name.startswith("omni_parse_bench"):
                        imported_pkg_mods.add(a.asname or a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                is_pkg_import = mod.startswith("omni_parse_bench") or node.level > 0
                for a in node.names:
                    alias = a.asname or a.name
                    if a.name.startswith("_") and not _is_dunder(a.name):
                        if path == "math/katex.py" and a.name == "_pykatex":
                            continue  # vendored module's one wrapper
                        hits.append(
                            Hit(
                                "no-private-reach",
                                path,
                                node.lineno,
                                f"from {mod or '.'} import {a.name}",
                            )
                        )
                    elif is_pkg_import and a.name in pkg_mods:
                        imported_pkg_mods.add(alias)

        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                cur: ast.AST = node.value
                while isinstance(cur, ast.Attribute):
                    cur = cur.value
                if (
                    isinstance(cur, ast.Name)
                    and cur.id in imported_pkg_mods
                    and node.attr.startswith("_")
                    and not _is_dunder(node.attr)
                ):
                    hits.append(
                        Hit(
                            "no-private-reach",
                            path,
                            node.lineno,
                            f"accesses {ast.unparse(node)}",
                        )
                    )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "getattr"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id in imported_pkg_mods
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
                and node.args[1].value.startswith("_")
                and not _is_dunder(node.args[1].value)
            ):
                hits.append(
                    Hit(
                        "no-private-reach",
                        path,
                        node.lineno,
                        f"getattr({node.args[0].id}, {node.args[1].value!r})",
                    )
                )
    return hits


# -------------------------------------------------------------------------- ONE UNICODE HOME
def check_one_unicode_home(sources: Mapping[str, str]) -> list[Hit]:
    """`unicodedata` / `unicodedata2` imported only in `reading/ucd.py`."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path == "reading/ucd.py":
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[0] in ("unicodedata", "unicodedata2"):
                        hits.append(Hit("one-unicode-home", path, node.lineno, f"imports {a.name}"))
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or "").split(".")[0]
                if mod in ("unicodedata", "unicodedata2"):
                    hits.append(Hit("one-unicode-home", path, node.lineno, f"from {node.module} import ..."))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "import_module"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.split(".")[0] in ("unicodedata", "unicodedata2")
            ):
                hits.append(
                    Hit(
                        "one-unicode-home",
                        path,
                        node.lineno,
                        f"dynamically imports {node.args[0].value}",
                    )
                )
    return hits


# --------------------------------------------------------------------------- NO TYPE SWITCHES
def schema_test_types() -> frozenset[str]:
    """Read the test-type names dynamically from `omni_parse_bench.scorers.unit_tests.schema.ROWS`."""
    from omni_parse_bench.scorers.unit_tests import schema

    return frozenset(r.type for r in schema.ROWS)


def check_no_type_switches(
    sources: Mapping[str, str], test_types: Iterable[str] | None = None
) -> list[Hit]:
    """`reading/` and `chain/` never import `omni_parse_bench.scorers` and never compare
    against test-type names (via `==`, `in`, `match`/`case`, dispatch dicts, or `.startswith()`)."""
    types = frozenset(schema_test_types() if test_types is None else test_types)
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if not path.startswith(("reading/", "chain/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        type_containers: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                if any(
                    isinstance(s, ast.Constant) and isinstance(s.value, str) and s.value in types
                    for s in ast.walk(node.value)
                ):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            type_containers.add(t.id)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if "scorers" in a.name.split("."):
                        hits.append(Hit("no-type-switches", path, node.lineno, f"imports {a.name}"))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if "scorers" in mod.split("."):
                    hits.append(Hit("no-type-switches", path, node.lineno, f"imports from {mod}"))
            elif isinstance(node, ast.Compare):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and sub.value in types:
                        hits.append(
                            Hit("no-type-switches", path, node.lineno, f"compares against {sub.value!r}")
                        )
                    elif isinstance(sub, ast.Name) and sub.id in type_containers:
                        hits.append(
                            Hit("no-type-switches", path, node.lineno, f"compares against {sub.id}")
                        )
            elif isinstance(node, ast.MatchValue):
                if (
                    isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                    and node.value.value in types
                ):
                    hits.append(
                        Hit("no-type-switches", path, node.lineno, f"match case {node.value.value!r}")
                    )
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
                if node.value.id in type_containers:
                    hits.append(
                        Hit("no-type-switches", path, node.lineno, f"dispatches on {node.value.id}")
                    )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("startswith", "endswith")
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value in types
            ):
                hits.append(
                    Hit(
                        "no-type-switches",
                        path,
                        node.lineno,
                        f"calls .{node.func.attr}({node.args[0].value!r})",
                    )
                )
    return hits


# ---------------------------------------------------------------------- NO DOC LINE REFERENCES
_DOC_REF_RE = re.compile(r"[A-Za-z0-9_.-]+\.md(?::\d+|\s+line\s+\d+|\s+section\s+\S+)")


def check_no_doc_line_references(sources: Mapping[str, str]) -> list[Hit]:
    """no `name.md:<digits>` (or `name.md line N` / `section X`) doc line references in
    comments or docstrings (`*.md#anchor` citations are checked separately)."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith("math/_pykatex/"):
            continue
        try:
            for tok in tokenize.generate_tokens(io.StringIO(text).readline):
                if tok.type == tokenize.COMMENT:
                    m = _DOC_REF_RE.search(tok.string[1:])
                    if m:
                        hits.append(
                            Hit(
                                "no-doc-line-references",
                                path,
                                tok.start[0],
                                f"comment references {m.group(0)!r}",
                            )
                        )
        except tokenize.TokenError:
            pass
        tree = _tree(path, text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if doc:
                    m = _DOC_REF_RE.search(doc)
                    if m:
                        ln = getattr(node, "lineno", 1)
                        hits.append(
                            Hit(
                                "no-doc-line-references",
                                path,
                                ln,
                                f"docstring references {m.group(0)!r}",
                            )
                        )
    return hits


# ----------------------------------------------------------------------------- BOUNDED WORK
def check_doubling_bound(
    fn: Callable[[int], int],
    sizes: Iterable[int] = (40, 80, 160),
    *,
    max_factor: float = 2.0,
    constant: int = 200,
    label: str = "work",
) -> list[Hit]:
    """Check that `fn(2 * n) <= max_factor * fn(n) + constant` for each `n` in `sizes`."""
    hits: list[Hit] = []
    for n in sizes:
        w1 = fn(n)
        w2 = fn(2 * n)
        if w2 > max_factor * w1 + constant:
            hits.append(
                Hit(
                    "bounded-work",
                    f"work:{label}",
                    n,
                    f"{label}({2 * n})={w2} > {max_factor} * {label}({n})={w1} + {constant}",
                )
            )
    return hits


def missing_work_counters() -> list[Hit]:
    """Report which of the reader and match/count/seq entry points lack an exposed `work.COUNTS`
    operation counter that scales with input size (not a dummy constant)."""
    from omni_parse_bench import chain, work
    from omni_parse_bench.reading import reader
    from omni_parse_bench.scorers.unit_tests import ops

    hits: list[Hit] = []

    def _run_scaled(fn: Callable[[int], None]) -> bool:
        work.reset()
        fn(20)
        c1 = sum(work.COUNTS.values())
        work.reset()
        fn(40)
        c2 = sum(work.COUNTS.values())
        return c1 > 0 and c2 > c1

    if not _run_scaled(
        lambda n: reader.read(f"<p>s{n} " + " ".join(f"<b>w{i % 5}</b>" for i in range(n)) + "</p>")
    ):
        hits.append(
            Hit("bounded-work", "reading/reader/__init__.py", 100, "reader.read lacks scaling work counter")
        )

    if not _run_scaled(lambda n: reader.tokenize(" ".join(f"w{i % 5}" for i in range(n)))):
        hits.append(
            Hit(
                "bounded-work",
                "reading/reader/__init__.py",
                116,
                "reader.tokenize lacks scaling work counter",
            )
        )

    gold1 = chain.tokens_of_gold("w0 w1")
    gold2 = chain.tokens_of_gold("w2 w3")
    if not _run_scaled(
        lambda n: ops.match(
            gold1,
            chain.tokens_of_output("<p>" + " ".join(f"w{i % 5}" for i in range(n)) + "</p>"),
            "Words",
            k=1,
        )
    ):
        hits.append(
            Hit("bounded-work", "scorers/unit_tests/ops.py", 31, "ops.match lacks scaling work counter")
        )

    def _count_n(n: int) -> None:
        out = chain.tokens_of_output("<p>" + " ".join(f"w{i % 5}" for i in range(n)) + "</p>")
        work.reset()
        ops.count(gold1, out, "folded", 1, k=1)

    if not _run_scaled(_count_n):
        hits.append(
            Hit("bounded-work", "scorers/unit_tests/ops.py", 331, "ops.count lacks scaling work counter")
        )

    def _seq_n(n: int) -> None:
        out = chain.tokens_of_output("<p>" + " ".join(f"w{i % 5}" for i in range(n)) + "</p>")
        w1 = ops.match(gold1, out, "Words", k=1)
        w2 = ops.match(gold2, out, "Words", k=1)
        work.reset()
        ops.seq([w1, w2], [None])

    if not _run_scaled(_seq_n):
        hits.append(
            Hit("bounded-work", "scorers/unit_tests/ops.py", 467, "ops.seq lacks scaling work counter")
        )

    return hits


# ------------------------------------------------------------ GENERATED & VENDORED REPRODUCIBLE
def check_casefold_reproducible(repo_root: Path = REPO_ROOT) -> list[Hit]:
    """Run `tools/gen_casefold.py` in a temp tree and compare byte-identically to
    `omni_parse_bench/reading/casefold_table.py`."""
    target = repo_root / "omni_parse_bench/reading/casefold_table.py"
    gen = repo_root / "tools/gen_casefold.py"
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        (td / "tools").mkdir()
        (td / "omni_parse_bench/reading").mkdir(parents=True)
        shutil.copy2(gen, td / "tools/gen_casefold.py")
        proc = subprocess.run(
            [sys.executable, str(td / "tools/gen_casefold.py"), "18.0.0"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            return [
                Hit(
                    "generated-reproducible",
                    "tools/gen_casefold.py",
                    1,
                    f"generator failed: {proc.stderr.strip()}",
                )
            ]
        produced = (td / "omni_parse_bench/reading/casefold_table.py").read_bytes()
        if produced != target.read_bytes():
            return [
                Hit(
                    "generated-reproducible",
                    "omni_parse_bench/reading/casefold_table.py",
                    1,
                    "tools/gen_casefold.py does not reproduce casefold_table.py byte-identically",
                )
            ]
    return []


def check_mathclass_reproducible(repo_root: Path = REPO_ROOT) -> list[Hit]:
    """Run `tools/gen_mathclass.py` offline against the vendored `tests/laws/MathClass-{version}.txt`
    snapshot and compare byte-identically to `omni_parse_bench/reading/mathclass_table.py`."""
    target = repo_root / "omni_parse_bench/reading/mathclass_table.py"
    target_text = target.read_text(encoding="utf-8")
    ver_m = re.search(r"MATH_CLASS_VERSION\s*=\s*\"([^\"]+)\"", target_text)
    sha_m = re.search(r"sha256\s+([0-9a-f]{64})", target_text)
    version = ver_m.group(1) if ver_m else "17.0.0"
    pinned_sha = sha_m.group(1) if sha_m else ""
    local_snapshot = repo_root / f"tests/laws/MathClass-{version}.txt"
    if not local_snapshot.exists():
        return [
            Hit(
                "generated-reproducible",
                f"tests/laws/MathClass-{version}.txt",
                1,
                f"missing vendored MathClass-{version}.txt snapshot (offline test)",
            )
        ]
    actual_sha = hashlib.sha256(local_snapshot.read_bytes()).hexdigest()
    if pinned_sha and actual_sha != pinned_sha:
        return [
            Hit(
                "generated-reproducible",
                f"tests/laws/MathClass-{version}.txt",
                1,
                f"vendored sha256 {actual_sha[:12]}... != pinned {pinned_sha[:12]}...",
            )
        ]
    url = local_snapshot.as_uri()
    gen = repo_root / "tools/gen_mathclass.py"
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        (td / "tools").mkdir()
        (td / "omni_parse_bench/reading").mkdir(parents=True)
        shutil.copy2(gen, td / "tools/gen_mathclass.py")
        proc = subprocess.run(
            [sys.executable, str(td / "tools/gen_mathclass.py"), url],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            return [
                Hit(
                    "generated-reproducible",
                    "tools/gen_mathclass.py",
                    1,
                    f"generator failed: {proc.stderr.strip()}",
                )
            ]
        produced_bytes = (td / "omni_parse_bench/reading/mathclass_table.py").read_bytes()
        produced_text = produced_bytes.decode("utf-8")
        if pinned_sha and pinned_sha not in produced_text:
            return [
                Hit(
                    "generated-reproducible",
                    "omni_parse_bench/reading/mathclass_table.py",
                    1,
                    f"upstream MathClass.txt sha256 drifted from pinned {pinned_sha[:12]}...",
                )
            ]
        if produced_bytes != target.read_bytes():
            return [
                Hit(
                    "generated-reproducible",
                    "omni_parse_bench/reading/mathclass_table.py",
                    1,
                    "tools/gen_mathclass.py does not reproduce mathclass_table.py byte-identically",
                )
            ]
    return []


_SHA256_ENTRY_RE = re.compile(
    r"(?:(?P<file1>[A-Za-z0-9_./-]+\.py)\s*[:=]?\s*(?:sha256\s*[:=]?\s*)?(?P<hex1>[0-9a-f]{64})"
    r"|(?P<hex2>[0-9a-f]{64})\s+(?P<file2>[A-Za-z0-9_./-]+\.py))"
)


def check_vendored_pykatex(pykatex_dir: Path | None = None) -> list[Hit]:
    """Verify all files in `math/_pykatex` match the sha256 hash list recorded in its vendoring note."""
    root = pykatex_dir or (PKG / "math/_pykatex")
    vendored_files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
        and p.name not in ("README.md", "VENDORING.md")
    )
    if not vendored_files:
        return [Hit("vendored-reproducible", "omni_parse_bench/math/_pykatex/__init__.py", 1, "no files")]

    recorded: dict[str, str] = {}
    note_files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".txt")
    )
    for p in note_files:
        text = p.read_text(encoding="utf-8")
        for m in _SHA256_ENTRY_RE.finditer(text):
            fname = m.group("file1") or m.group("file2")
            digest = m.group("hex1") or m.group("hex2")
            recorded[Path(fname).name] = digest

    if not recorded:
        return [
            Hit(
                "vendored-reproducible",
                "omni_parse_bench/math/_pykatex/__init__.py",
                1,
                "no sha256 hash list recorded in vendoring note",
            )
        ]

    hits: list[Hit] = []
    for p in vendored_files:
        rel_sub = p.relative_to(root).as_posix()
        rel = f"omni_parse_bench/math/_pykatex/{rel_sub}"
        expected = recorded.get(rel_sub) or recorded.get(p.name)
        if expected is None:
            hits.append(
                Hit("vendored-reproducible", rel, 1, f"missing sha256 in vendoring note for {rel_sub}")
            )
            continue
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        if actual != expected:
            hits.append(
                Hit(
                    "vendored-reproducible",
                    rel,
                    1,
                    f"sha256 mismatch: expected {expected[:12]}..., got {actual[:12]}...",
                )
            )
    return hits


# ----------------------------------------------------------------------- COST FOLLOWS ROLES
_CELL_TEXT_ATTRS = frozenset({"sym", "text", "canon"})


def _uses_cell_text_attr(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Attribute) and sub.attr in _CELL_TEXT_ATTRS:
            return True
    return False


def _is_literal_or_class_const(node: ast.AST, class_consts: set[str]) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return True
    if isinstance(node, ast.Name) and node.id in class_consts:
        return True
    if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
        return bool(node.elts) and any(_is_literal_or_class_const(e, class_consts) for e in node.elts)
    if isinstance(node, ast.BinOp):
        return _is_literal_or_class_const(node.left, class_consts) or _is_literal_or_class_const(
            node.right, class_consts
        )
    if isinstance(node, ast.Subscript):
        return _is_literal_or_class_const(node.value, class_consts)
    return False


def check_cost_follows_roles(sources: Mapping[str, str]) -> list[Hit]:
    """in `chain/cost.py`, no condition compares a cell's `sym`/`text`/`canon` (directly or
    via local var, string method, or dict lookup) to a literal or a `classes.py` constant."""
    text = sources.get("chain/cost.py")
    if text is None:
        return []
    tree = _tree("chain/cost.py", text)
    if tree is None:
        return []

    class_consts: set[str] = set()
    str_dicts: set[str] = set()
    cell_text_vars: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and "classes" in node.module:
            for a in node.names:
                name = a.asname or a.name
                if name.isupper():
                    class_consts.add(name)
        elif isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Dict) and any(
                isinstance(k, ast.Constant) and isinstance(k.value, str) for k in node.value.keys if k
            ):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        str_dicts.add(t.id)
            elif _is_literal_or_class_const(node.value, class_consts) or any(
                isinstance(s, ast.Name) and s.id in class_consts for s in ast.walk(node.value)
            ):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        class_consts.add(t.id)
            elif _uses_cell_text_attr(node.value):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        cell_text_vars.add(t.id)

    def _has_cell_text(n: ast.AST) -> bool:
        if _uses_cell_text_attr(n):
            return True
        return any(isinstance(s, ast.Name) and s.id in cell_text_vars for s in ast.walk(n))

    hits: list[Hit] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if any(_has_cell_text(s) for s in sides) and any(
                _is_literal_or_class_const(s, class_consts) for s in sides
            ):
                hits.append(
                    Hit(
                        "cost-follows-roles",
                        "chain/cost.py",
                        node.lineno,
                        f"compares cell text/sym/canon to literal/class constant: {ast.unparse(node)}",
                    )
                )
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("startswith", "endswith", "find", "count")
            and _has_cell_text(node.func.value)
            and node.args
            and _is_literal_or_class_const(node.args[0], class_consts)
        ):
            hits.append(
                Hit(
                    "cost-follows-roles",
                    "chain/cost.py",
                    node.lineno,
                    f"calls .{node.func.attr}() on cell text/sym/canon: {ast.unparse(node)}",
                )
            )
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in str_dicts
            and node.args
            and _has_cell_text(node.args[0])
        ):
            hits.append(
                Hit(
                    "cost-follows-roles",
                    "chain/cost.py",
                    node.lineno,
                    f"dict lookup on cell text/sym/canon: {ast.unparse(node)}",
                )
            )
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id in str_dicts
            and _has_cell_text(node.slice)
        ):
            hits.append(
                Hit(
                    "cost-follows-roles",
                    "chain/cost.py",
                    node.lineno,
                    f"dict subscript on cell text/sym/canon: {ast.unparse(node)}",
                )
            )
    return hits


# ------------------------------------------------------------------ NO SWITCHES BEYOND PRESETS
def presets_named_in_laws(laws_path: Path | None = None) -> frozenset[str]:
    """Parse the parameter names declared in `docs/scoring/laws.md` at test time."""
    path = laws_path or (REPO_ROOT / "docs/scoring/laws.md")
    text = path.read_text(encoding="utf-8")
    presets: set[str] = set()
    for m in re.finditer(r"preset\s*(?:==|∈)\s*(?:\{([^}]+)\}|([A-Za-z0-9_.]+))", text):
        if m.group(1):
            for p in m.group(1).split(","):
                presets.add(p.strip())
        elif m.group(2) and m.group(2) != "all":
            presets.add(m.group(2).strip())
    for m in re.finditer(r"interval\s*`\[([A-Za-z_]+),\s*[A-Za-z_]+\]`", text):
        presets.add(m.group(1))
    return frozenset(presets)


def _find_def_line(path: str, name: str) -> int:
    src = PKG / path
    if not src.exists():
        return 1
    tree = _tree(path, src.read_text(encoding="utf-8"))
    if tree is None:
        return 1
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node.lineno
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return node.lineno
    return 1


def _section_text(md_path: Path, anchor: str) -> str | None:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    collecting = False
    buf: list[str] = []
    for line in lines:
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            slug = re.sub(r"[^\w\s-]", "", title.lower()).replace(" ", "-")
            slug = re.sub(r"-+", "-", slug).strip("-")
            if collecting:
                break
            if slug == anchor.lower():
                collecting = True
        elif collecting:
            buf.append(line)
    return "\n".join(buf) if collecting else None


def check_no_switches_beyond_presets(
    laws_presets: Iterable[str] | None = None,
    *,
    chain_rules: Iterable[str] | None = None,
    locator_options: Iterable[str] | None = None,
    op_flags: Mapping[str, Iterable[str]] | None = None,
) -> list[Hit]:
    """every rule switch in `CHAIN_RULES`, `policy.LOCATOR_OPTIONS`, and keyword flags of
    `ops.match`/`ops.count`/`ops.seq` must be named as a parameter in `docs/scoring/laws.md`."""
    from omni_parse_bench.chain import core
    from omni_parse_bench.scorers.unit_tests import ops

    presets = frozenset(presets_named_in_laws() if laws_presets is None else laws_presets)
    rules_iter = core.CHAIN_RULES if chain_rules is None else chain_rules
    opts_iter = () if locator_options is None else locator_options
    if op_flags is None:
        op_flags = {}
        for name in ("match", "count", "seq"):
            sig = inspect.signature(getattr(ops, name))
            op_flags[name] = [
                p.name
                for p in sig.parameters.values()
                if p.kind == inspect.Parameter.KEYWORD_ONLY and p.name != "k"
            ]

    chain_rules_ln = _find_def_line("chain/core.py", "CHAIN_RULES")
    locator_opts_ln = _find_def_line("chain/policy.py", "LOCATOR_OPTIONS")
    op_lines = {
        fn_name: _find_def_line("scorers/unit_tests/ops.py", fn_name) for fn_name in op_flags
    }

    hits: list[Hit] = []
    for r in rules_iter:
        if r not in presets:
            hits.append(
                Hit(
                    "no-switches-beyond-presets",
                    "chain/core.py",
                    chain_rules_ln,
                    f"CHAIN_RULES switch {r!r} not in laws",
                )
            )
    for opt in opts_iter:
        if opt not in presets:
            hits.append(
                Hit(
                    "no-switches-beyond-presets",
                    "chain/policy.py",
                    locator_opts_ln,
                    f"LOCATOR_OPTIONS switch {opt!r} not in laws",
                )
            )
    for fn_name, flags in op_flags.items():
        fn_obj = getattr(ops, fn_name, None)
        doc = inspect.getdoc(fn_obj) or "" if fn_obj is not None else ""
        doc_anchors = _SCORING_ANCHOR_RE.findall(doc)
        for flag in flags:
            if flag in presets:
                continue
            law_justified = False
            for fname, anchor in doc_anchors:
                md_file = REPO_ROOT / "docs/scoring" / fname
                sec = _section_text(md_file, anchor) if md_file.exists() else None
                if sec and re.search(rf"(?<![A-Za-z0-9_]){re.escape(flag)}(?![A-Za-z0-9_])", sec):
                    law_justified = True
                    break
            if not law_justified:
                hits.append(
                    Hit(
                        "no-switches-beyond-presets",
                        "scorers/unit_tests/ops.py",
                        op_lines.get(fn_name, 1),
                        f"{fn_name} keyword flag {flag!r} not in laws",
                    )
                )
    if chain_rules is None and locator_options is None:
        for rel in (
            "chain/policy.py",
            "chain/core.py",
            "chain/equiv.py",
            "chain/align.py",
            "chain/windows.py",
            "scorers/unit_tests/ops.py",
        ):
            p = PKG / rel
            if not p.exists():
                continue
            tree = _tree(rel, p.read_text(encoding="utf-8"))
            if tree is None:
                continue
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "settings"
                    and node.func.attr == "get"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and node.args[0].value not in presets
                ):
                    hits.append(
                        Hit(
                            "no-switches-beyond-presets",
                            rel,
                            node.lineno,
                            f"settings.get({node.args[0].value!r}) not in laws",
                        )
                    )
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    val = node.value
                    target = node.targets[0] if isinstance(node, ast.Assign) else node.target
                    if not isinstance(target, ast.Name):
                        continue
                    if target.id in ("CHAIN_RULES", "LOCATOR_OPTIONS", "RULES", "READER_RULES"):
                        continue
                    if isinstance(val, ast.Dict) and val.keys:
                        for k, v in zip(val.keys, val.values, strict=False):
                            if (
                                isinstance(k, ast.Constant)
                                and isinstance(k.value, str)
                                and k.value not in presets
                                and isinstance(v, (ast.Constant, ast.Name, ast.Lambda, ast.Call))
                                and (not isinstance(v, ast.Constant) or isinstance(v.value, bool))
                            ):
                                hits.append(
                                    Hit(
                                        "no-switches-beyond-presets",
                                        rel,
                                        node.lineno,
                                        f"switch table {target.id}[{k.value!r}] not in laws",
                                    )
                                )
    return hits


# ------------------------------------------------------------------------------ ONE SEARCH
def check_one_search(sources: Mapping[str, str]) -> list[Hit]:
    """`cost.sub` / `cost.gap` have exactly one caller in the package (the one DP in
    `chain/search.py`), and `ops.match`/`ops.count`/`ops.seq` each reach that DP in the call graph."""
    hits: list[Hit] = []
    # 1. Find all call sites of cost.sub / cost.gap across the package (excluding chain/cost.py)
    callers: list[tuple[str, str, int, str]] = []  # (path, func_name, lineno, target)
    func_calls: dict[tuple[str, str], set[str]] = {}

    for path, text in sorted(sources.items()):
        if path.startswith(("harness/", "math/_pykatex/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue

        imported_cost_fns: dict[str, str] = {}
        cost_aliases: set[str] = set()
        non_pkg_mods: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    alias = a.asname or a.name.split(".")[0]
                    if a.name.endswith(".cost") or a.name == "cost":
                        cost_aliases.add(a.asname or a.name)
                    elif not a.name.startswith("omni_parse_bench"):
                        non_pkg_mods.add(alias)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod.endswith("cost"):
                    for a in node.names:
                        if a.name in ("sub", "gap"):
                            imported_cost_fns[a.asname or a.name] = a.name
                elif mod.endswith("chain") or (node.level > 0 and mod == ""):
                    for a in node.names:
                        if a.name == "cost":
                            cost_aliases.add(a.asname or "cost")
            elif (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Attribute)
                and isinstance(node.value.value, ast.Name)
                and node.value.value.id in cost_aliases
                and node.value.attr in ("sub", "gap")
            ):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        imported_cost_fns[t.id] = node.value.attr

        class _Visitor(ast.NodeVisitor):
            def __init__(
                self,
                cur_path: str,
                cost_fns: dict[str, str],
                aliases: set[str],
                ext_mods: set[str],
            ) -> None:
                self.cur_fn = "<module>"
                self.cur_path = cur_path
                self.cost_fns = cost_fns
                self.aliases = aliases
                self.ext_mods = ext_mods

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                prev = self.cur_fn
                self.cur_fn = node.name
                self.generic_visit(node)
                self.cur_fn = prev

            def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
                prev = self.cur_fn
                self.cur_fn = node.name
                self.generic_visit(node)
                self.cur_fn = prev

            def visit_Call(self, node: ast.Call) -> None:
                fn = node.func
                callee: str | None = None
                if isinstance(fn, ast.Name):
                    callee = fn.id
                    if self.cur_path != "chain/cost.py" and fn.id in self.cost_fns:
                        callers.append(
                            (self.cur_path, self.cur_fn, node.lineno, self.cost_fns[fn.id])
                        )
                elif isinstance(fn, ast.Attribute):
                    if not (isinstance(fn.value, ast.Name) and fn.value.id in self.ext_mods):
                        callee = fn.attr
                    full_owner = ast.unparse(fn.value)
                    if (
                        self.cur_path != "chain/cost.py"
                        and full_owner in self.aliases
                        and fn.attr in ("sub", "gap")
                    ):
                        callers.append((self.cur_path, self.cur_fn, node.lineno, fn.attr))
                if callee:
                    func_calls.setdefault((self.cur_path, self.cur_fn), set()).add(callee)
                self.generic_visit(node)

        _Visitor(path, imported_cost_fns, cost_aliases, non_pkg_mods).visit(tree)

    distinct_caller_fns = {(p, fn) for p, fn, _, _ in callers}
    dp_target = ("chain/search.py", "search")
    if not callers:
        hits.append(Hit("one-search", "chain/search.py", 1, "no caller of cost.sub/cost.gap found"))
    elif distinct_caller_fns != {dp_target}:
        for p, fn, ln, target in callers:
            if (p, fn) != dp_target:
                hits.append(
                    Hit(
                        "one-search",
                        p,
                        ln,
                        f"extra caller {fn}() of cost.{target} (expected only {dp_target[1]})",
                    )
                )

    # 2. Call-graph reachability from ops.match, ops.count, ops.seq to the DP function name
    name_to_nodes: dict[str, list[tuple[str, str]]] = {}
    for p, fn in func_calls:
        name_to_nodes.setdefault(fn, []).append((p, fn))

    def reaches_dp(start: tuple[str, str]) -> bool:
        seen: set[tuple[str, str]] = set()
        stack = [start]
        while stack:
            cur = stack.pop()
            if cur == dp_target:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            for callee_name in func_calls.get(cur, ()):
                for nxt in name_to_nodes.get(callee_name, ()):
                    if nxt not in seen:
                        stack.append(nxt)
        return False

    ops_path = "scorers/unit_tests/ops.py"
    if ops_path in sources:
        for entry, ln in (("match", 31), ("count", 331), ("seq", 467)):
            if not reaches_dp((ops_path, entry)):
                hits.append(
                    Hit(
                        "one-search",
                        ops_path,
                        ln,
                        f"ops.{entry} does not reach {dp_target[0]}:{dp_target[1]}",
                    )
                )

    return hits


# ------------------------------------------------------------------------ NO SENTINEL FIELDS
def _contains_str_literal(node: ast.AST) -> bool:
    """A string literal is a value in `node`; a join separator (`"".join(...)`) builds one, it is not one."""
    separators = {
        id(sub.func.value)
        for sub in ast.walk(node)
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr == "join"
    }
    return any(
        isinstance(sub, ast.Constant) and isinstance(sub.value, str) and id(sub) not in separators
        for sub in ast.walk(node)
    )


def check_no_sentinel_fields(
    sources: Mapping[str, str],
    *,
    cell_kind_type: type | None = None,
    token_cls_type: type | None = None,
) -> list[Hit]:
    """`Cell(...)` and `Token(...)` never pass string literals for `sym`/`kind`/`markup`/role
    fields outside their defining module, and kinds come from one declared `Enum`."""
    hits: list[Hit] = []

    if cell_kind_type is None or token_cls_type is None:
        from omni_parse_bench.chain.cell_build.cell import Cell
        from omni_parse_bench.reading.reader.records import Token

        cell_kind_type = Cell.__annotations__.get("kind") if hasattr(Cell, "__annotations__") else str
        token_cls_type = Token.__annotations__.get("cls") if hasattr(Token, "__annotations__") else str

    if not (isinstance(cell_kind_type, type) and issubclass(cell_kind_type, Enum)):
        hits.append(Hit("no-sentinel-fields", "chain/core.py", 71, "Cell.kind is not a declared Enum"))
    if not (isinstance(token_cls_type, type) and issubclass(token_cls_type, Enum)):
        hits.append(
            Hit("no-sentinel-fields", "reading/reader/records.py", 72, "Token.cls is not a declared Enum")
        )

    cell_kw = frozenset({"sym", "kind", "caps", "role"})
    token_kw = frozenset({"cls", "text", "canon", "markup", "script"})

    for path, text in sorted(sources.items()):
        if path.startswith(("harness/", "math/_pykatex/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        str_vars: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _contains_str_literal(node.value):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        str_vars.add(t.id)

        def _has_sentinel(n: ast.AST, svars: set[str] = str_vars) -> bool:
            if _contains_str_literal(n):
                return True
            return any(isinstance(s, ast.Name) and s.id in svars for s in ast.walk(n))

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            fn_name = (
                fn.attr
                if isinstance(fn, ast.Attribute)
                else (fn.id if isinstance(fn, ast.Name) else None)
            )
            if fn_name == "Cell" and path != "chain/core.py":
                bad = any(
                    i in (0, 1) and _has_sentinel(arg) for i, arg in enumerate(node.args)
                ) or any(kw.arg in cell_kw and _has_sentinel(kw.value) for kw in node.keywords)
                if bad:
                    hits.append(
                        Hit(
                            "no-sentinel-fields",
                            path,
                            node.lineno,
                            "Cell(...) passes string literal for sym/kind/role outside chain/core.py",
                        )
                    )
            elif fn_name == "Token" and path != "reading/reader/records.py":
                bad = any(
                    i in (0, 1, 2, 7, 9) and _has_sentinel(arg) for i, arg in enumerate(node.args)
                ) or any(kw.arg in token_kw and _has_sentinel(kw.value) for kw in node.keywords)
                if bad:
                    hits.append(
                        Hit(
                            "no-sentinel-fields",
                            path,
                            node.lineno,
                            "Token(...) passes string literal for cls/text/canon/markup/script "
                            "outside records.py",
                        )
                    )
            elif path not in ("chain/core.py", "reading/reader/records.py"):
                sentinel_kw = (cell_kw | token_kw) - {"text", "canon", "script"}
                if fn_name in ("_replace", "replace"):
                    if any(
                        kw.arg in (cell_kw | token_kw) and _has_sentinel(kw.value) for kw in node.keywords
                    ):
                        hits.append(
                            Hit(
                                "no-sentinel-fields",
                                path,
                                node.lineno,
                                f"{fn_name}(...) sets sentinel field to string literal",
                            )
                        )
                elif any(kw.arg in sentinel_kw and _has_sentinel(kw.value) for kw in node.keywords):
                    hits.append(
                        Hit(
                            "no-sentinel-fields",
                            path,
                            node.lineno,
                            f"{fn_name or 'call'}(...) passes string literal for sentinel field",
                        )
                    )
    return hits


# ------------------------------------------------------------------ NO DUPLICATE BODIES (DRY)
class _AstNormalizer(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id="_v", ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg="_a", annotation=None), node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, (str, int, float, bytes)):
            return ast.copy_location(ast.Constant(value="_c"), node)
        return node


def _strip_docstring(stmts: list[ast.stmt]) -> list[ast.stmt]:
    if (
        stmts
        and isinstance(stmts[0], ast.Expr)
        and isinstance(stmts[0].value, ast.Constant)
        and isinstance(stmts[0].value.value, str)
    ):
        return stmts[1:]
    return stmts


def _is_constant_binding(stmt: ast.stmt) -> bool:
    """`name = constant`: a binding carries no logic, so runs of them are not duplicated code."""
    return (
        isinstance(stmt, ast.Assign)
        and all(isinstance(t, ast.Name) for t in stmt.targets)
        and isinstance(stmt.value, ast.Constant)
    )


def _norm_stmt(stmt: ast.stmt) -> str:
    cloned = ast.fix_missing_locations(_AstNormalizer().visit(ast.parse(ast.unparse(stmt)).body[0]))
    return ast.dump(cloned, annotate_fields=False)


_MIN_DUP_AST_NODES = 10
_MIN_RUN_STMTS = 4


def check_no_duplicate_bodies(sources: Mapping[str, str]) -> list[Hit]:
    """no two functions/methods in scoring `omni_parse_bench/` (excluding `harness/` and
    vendored `math/_pykatex/`) share an identical normalized AST body (min 10 AST nodes) or a
    contiguous run of 4 normalized statements."""
    whole_seen: dict[str, tuple[str, str, int]] = {}
    run_seen: dict[tuple[str, ...], tuple[str, str, int]] = {}
    hits: list[Hit] = []

    for path, text in sorted(sources.items()):
        if path.startswith(("math/_pykatex/", "harness/")):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        ret = ast.Return(value=node.value.body)
                        ast.copy_location(ret, node.value)
                        norm = _norm_stmt(ret)
                        ncount = sum(1 for _ in ast.walk(node.value.body))
                        if ncount >= _MIN_DUP_AST_NODES:
                            if norm in whole_seen:
                                p0, fn0, ln0 = whole_seen[norm]
                                hits.append(
                                    Hit(
                                        "no-duplicate-bodies",
                                        path,
                                        node.lineno,
                                        f"{t.id}() duplicates AST body of {p0}:{ln0} {fn0}()",
                                    )
                                )
                            else:
                                whole_seen[norm] = (path, t.id, node.lineno)
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = _strip_docstring(list(node.body))
            if not body:
                continue
            norm_stmts = [_norm_stmt(s) for s in body]
            node_count = sum(1 for s in body for _ in ast.walk(s))
            if node_count >= _MIN_DUP_AST_NODES:
                sig = "\n".join(norm_stmts)
                if sig in whole_seen:
                    p0, fn0, ln0 = whole_seen[sig]
                    hits.append(
                        Hit(
                            "no-duplicate-bodies",
                            path,
                            node.lineno,
                            f"{node.name}() duplicates AST body of {p0}:{ln0} {fn0}()",
                        )
                    )
                else:
                    whole_seen[sig] = (path, node.name, node.lineno)

            if len(norm_stmts) >= _MIN_RUN_STMTS:
                for i in range(len(norm_stmts) - _MIN_RUN_STMTS + 1):
                    if all(_is_constant_binding(s) for s in body[i : i + _MIN_RUN_STMTS]):
                        continue
                    win = tuple(norm_stmts[i : i + _MIN_RUN_STMTS])
                    if win in run_seen:
                        p0, fn0, ln0 = run_seen[win]
                        if (p0, fn0, ln0) != (path, node.name, node.lineno):
                            hits.append(
                                Hit(
                                    "no-duplicate-bodies",
                                    path,
                                    node.lineno,
                                    f"{node.name}() shares {_MIN_RUN_STMTS}-stmt run with "
                                    f"{p0}:{ln0} {fn0}()",
                                )
                            )
                            break
                    else:
                        run_seen[win] = (path, node.name, node.lineno)
    return hits


# --------------------------------------------------------------------------- IMPORT LAYERS
# Layer DAG (declared once): reading (0) -> chain (1) -> tables/math (2) -> scorers.ops (3) -> type (4)
def _registered_type_modules() -> frozenset[str]:
    """Derive test-type scorer module paths dynamically from `runners.TYPES` and `schema.ROWS`."""
    from omni_parse_bench.scorers.unit_tests import runners, schema

    mods = {
        fn.__module__.removeprefix("omni_parse_bench.").replace(".", "/") + ".py"
        for _, fn in runners.TYPES.values()
        if not fn.__module__.endswith(".runners")
    }
    type_stems = {r.type for r in schema.ROWS} | {f"{r.type}s" for r in schema.ROWS}
    for stem in type_stems:
        cand = f"scorers/unit_tests/{stem}.py"
        if (PKG / cand).exists():
            mods.add(cand)
    return frozenset(mods)


def _layer_of(path: str, type_mods: frozenset[str]) -> str | None:
    if path.startswith("reading/"):
        return "reading"
    if path.startswith("chain/"):
        return "chain"
    if path.startswith("tables/"):
        return "tables"
    if path.startswith("math/"):
        return "math"
    if path in type_mods:
        return "type_module"
    if path.startswith("scorers/"):
        return "ops"
    return None


_LAYER_RANK = {
    "reading": 0,
    "chain": 1,
    "tables": 2,
    "math": 2,
    "ops": 3,
    "type_module": 4,
}


def _target_layer(mod: str, src_path: str, type_mods: frozenset[str]) -> tuple[str | None, str]:
    """Resolve an imported module string to `(layer, normalized_mod)`."""
    if mod.startswith("omni_parse_bench."):
        sub = mod.removeprefix("omni_parse_bench.")
    elif mod.startswith("."):
        dots = len(mod) - len(mod.lstrip("."))
        parts = src_path.split("/")[:-dots]
        rest = mod.lstrip(".")
        sub = ".".join(parts + ([rest] if rest else []))
    else:
        return None, mod
    top = sub.split(".")[0]
    if top in ("reading", "chain", "tables", "math"):
        return top, sub
    if sub.startswith("scorers"):
        mod_file = sub.replace(".", "/") + ".py"
        if mod_file in type_mods:
            return "type_module", sub
        return "ops", sub
    return None, sub


def check_import_layers(sources: Mapping[str, str]) -> list[Hit]:
    """enforce the DAG `reading -> chain -> (tables, math) -> scorers/ops -> type modules`;
    no upward imports, no cross-imports between `tables` and `math`, no `chain/`/`math/` imports
    re-exported in facade `__all__`, and type modules never import `math`/`chain`."""
    type_mods = _registered_type_modules()
    ops_reexports: dict[str, set[str]] = {}
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if _layer_of(path, type_mods) == "ops":
            tree = _tree(path, text)
            if tree is None:
                continue
            reexp: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    tgt_layer, _ = _target_layer(
                        node.module or ("." * node.level if node.level else ""), path, type_mods
                    )
                    if tgt_layer in ("chain", "math"):
                        for a in node.names:
                            reexp.add(a.asname or a.name)
            if reexp:
                mod_key = path.removesuffix(".py").replace("/", ".")
                ops_reexports[mod_key] = reexp
                for node in tree.body:
                    if isinstance(node, (ast.Assign, ast.AnnAssign)):
                        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets) and node.value:
                            for sub in ast.walk(node.value):
                                if (
                                    isinstance(sub, ast.Constant)
                                    and isinstance(sub.value, str)
                                    and sub.value in reexp
                                ):
                                    hits.append(
                                        Hit(
                                            "import-layers",
                                            path,
                                            sub.lineno,
                                            f"facade __all__ re-exports chain/math symbol {sub.value!r}",
                                        )
                                    )
    for path, text in sorted(sources.items()):
        src_layer = _layer_of(path, type_mods)
        if src_layer is None:
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        src_rank = _LAYER_RANK[src_layer]
        has_top_pkg = False
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
                if any(a.name == "omni_parse_bench" for a in node.names):
                    has_top_pkg = True
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ("." * node.level if node.level else "")
                mods = [base]
                if (
                    base in ("omni_parse_bench", ".")
                    or base.endswith(("omni_parse_bench", "scorers.unit_tests"))
                ):
                    mods = [f"{base}.{a.name}".lstrip(".") for a in node.names]
                if src_layer == "type_module":
                    _, resolved_base = _target_layer(base, path, type_mods)
                    reexp_names = ops_reexports.get(resolved_base, set())
                    for a in node.names:
                        if a.name in reexp_names:
                            hits.append(
                                Hit(
                                    "import-layers",
                                    path,
                                    node.lineno,
                                    f"type module imports chain/math re-export {a.name} via {resolved_base}",
                                )
                            )
            elif has_top_pkg and isinstance(node, ast.Attribute):
                unparsed = ast.unparse(node)
                if unparsed.startswith("omni_parse_bench."):
                    mods = [unparsed]
            for mod in mods:
                tgt_layer, sub = _target_layer(mod, path, type_mods)
                if tgt_layer is None:
                    continue
                tgt_rank = _LAYER_RANK[tgt_layer]
                if tgt_rank > src_rank:
                    hits.append(
                        Hit(
                            "import-layers",
                            path,
                            node.lineno,
                            f"{src_layer} imports upward from {tgt_layer} ({sub})",
                        )
                    )
                elif (
                    src_layer in ("tables", "math")
                    and tgt_layer in ("tables", "math")
                    and src_layer != tgt_layer
                ):
                    hits.append(
                        Hit(
                            "import-layers",
                            path,
                            node.lineno,
                            f"{src_layer} imports sibling {tgt_layer} ({sub})",
                        )
                    )
                elif src_layer == "type_module" and tgt_layer in ("math", "chain", "type_module"):
                    hits.append(
                        Hit(
                            "import-layers",
                            path,
                            node.lineno,
                            f"type module imports {tgt_layer} ({sub})",
                        )
                    )
    return hits


# --------------------------------------------------------------------------- COMMENT RULES
_SCRATCH_RE = re.compile(r"\b(?:wait:|TODO|XXX|hmm)\b", re.I)
_FINDING_ID_RE = re.compile(r"\b(?:[FM]\d{1,4}|OPB-\d+|SS\d+[a-z]?|H\d+)\b")
_DATE_SHA_RE = re.compile(
    r"20\d\d-\d\d(?:-\d\d)?"
    r"|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b",
    re.I,
)


def check_comment_rules(sources: Mapping[str, str]) -> list[Hit]:
    """inline comment blocks <= 2 lines; no scratch markers, finding ids, agent/person
    names, dates, SHAs, or doc line numbers in comments or docstrings."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith(("math/_pykatex/", "harness/")):
            continue
        comment_lines: list[tuple[int, str]] = []
        try:
            for tok in tokenize.generate_tokens(io.StringIO(text).readline):
                if tok.type == tokenize.COMMENT:
                    comment_lines.append((tok.start[0], tok.string))
        except tokenize.TokenError:
            pass

        lines_src = text.splitlines()
        run_start = -1
        run_len = 0
        prev_ln = -1
        for ln, _ in comment_lines:
            between_blank_only = (
                run_len > 0
                and ln > prev_ln + 1
                and all(not lines_src[k - 1].strip() for k in range(prev_ln + 1, ln))
            )
            if run_len > 0 and (ln == prev_ln + 1 or between_blank_only):
                run_len += 1
            else:
                if run_len > 2:
                    hits.append(
                        Hit(
                            "comment-rules",
                            path,
                            run_start,
                            f"inline comment block has {run_len} lines (> 2)",
                        )
                    )
                run_start = ln
                run_len = 1
            prev_ln = ln
        if run_len > 2:
            hits.append(
                Hit("comment-rules", path, run_start, f"inline comment block has {run_len} lines (> 2)")
            )

        for ln, s in comment_lines:
            body = s[1:]
            for pat, label in (
                (_SCRATCH_RE, "scratch marker"),
                (_FINDING_ID_RE, "finding id"),
                (BANNED, "internal-process wording"),
                (PRIVATE, "private name"),
                (PROCESS_CODE, "process code"),
                (_DATE_SHA_RE, "date/sha"),
            ):
                if pat is not None and (m := pat.search(body)):
                    hits.append(Hit("comment-rules", path, ln, f"comment has {label}: {m.group(0)!r}"))

        tree = _tree(path, text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if not doc:
                    continue
                ln = getattr(node, "lineno", 1)
                for pat, label in (
                    (_SCRATCH_RE, "scratch marker"),
                    (_FINDING_ID_RE, "finding id"),
                    (BANNED, "internal-process wording"),
                    (PRIVATE, "private name"),
                    (PROCESS_CODE, "process code"),
                    (_DATE_SHA_RE, "date/sha"),
                ):
                    if pat is not None and (m := pat.search(doc)):
                        hits.append(
                            Hit("comment-rules", path, ln, f"docstring has {label}: {m.group(0)!r}")
                        )
    return hits


# ----------------------------------------------------------------------- NO TEST WEAKENING
_SKIP_ATTRS = frozenset({"skip", "xfail", "skipif", "importorskip"})


def check_no_test_weakening(sources: Mapping[str, str]) -> list[Hit]:
    """in `tests/` (excluding model-harness tests `harness/`), no `xfail`/`skip`/`skipif`/`importorskip`, no
    `assert len(...) == N` against production/generated data, and no `try/except`/`suppress` around an
    `assert`."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if path.startswith("harness/"):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        imported_skips: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(("pytest", "unittest")):
                for a in node.names:
                    if a.name in _SKIP_ATTRS:
                        imported_skips.add(a.asname or a.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in _SKIP_ATTRS:
                owner = ast.unparse(node.value)
                if owner.startswith(("pytest", "unittest")):
                    hits.append(Hit("no-test-weakening", path, node.lineno, f"uses {owner}.{node.attr}"))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in imported_skips
            ):
                hits.append(Hit("no-test-weakening", path, node.lineno, f"uses {node.func.id}()"))
            elif isinstance(node, ast.Try):
                if any(isinstance(sub, ast.Assert) for stmt in node.body for sub in ast.walk(stmt)):
                    hits.append(
                        Hit("no-test-weakening", path, node.lineno, "try/except wraps an assert")
                    )
            elif isinstance(node, ast.With):
                if any(
                    isinstance(item.context_expr, ast.Call)
                    and "suppress" in ast.unparse(item.context_expr.func)
                    for item in node.items
                ) and any(isinstance(sub, ast.Assert) for stmt in node.body for sub in ast.walk(stmt)):
                    hits.append(
                        Hit("no-test-weakening", path, node.lineno, "suppress() wraps an assert")
                    )
            elif isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
                sides = [node.test.left, *node.test.comparators]
                has_nonlit_len = any(
                    isinstance(s, ast.Call)
                    and isinstance(s.func, ast.Name)
                    and s.func.id == "len"
                    and s.args
                    and not isinstance(s.args[0], (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Constant))
                    for s in sides
                )
                has_int = any(
                    isinstance(s, ast.Constant) and isinstance(s.value, int) and not isinstance(s.value, bool)
                    for s in sides
                )
                if has_nonlit_len and has_int:
                    hits.append(
                        Hit(
                            "no-test-weakening",
                            path,
                            node.lineno,
                            f"asserts literal count {ast.unparse(node.test)}",
                        )
                    )
    return hits


# ------------------------------------------------------------ LOSSLESS ROUND-TRIP PROPERTY
def check_lossless_roundtrip(html_samples: Iterable[str]) -> list[Hit]:
    """`''.join(t.text for t in doc.tokens) == doc.text`, spans tile `doc.text`, and
    `doc.text` matches `oracle.drawn(src)` (visible text as written)."""
    from omni_parse_bench.reading import reader
    from tests.reading.props import oracle

    hits: list[Hit] = []
    for i, src in enumerate(html_samples, 1):
        doc = reader.read(src)
        joined = "".join(t.text for t in doc.tokens)
        if joined != doc.text:
            hits.append(
                Hit(
                    "lossless-roundtrip",
                    "reading/reader/__init__.py",
                    i,
                    f"joined token text != doc.text: {joined[:60]!r} != {doc.text[:60]!r}",
                )
            )
        pos = 0
        for tok in doc.tokens:
            if (
                tok.start != pos
                or tok.end != pos + len(tok.text)
                or doc.text[tok.start : tok.end] != tok.text
            ):
                hits.append(
                    Hit(
                        "lossless-roundtrip",
                        "reading/reader/builder.py",
                        i,
                        f"bad token span ({tok.start}, {tok.end}) at {pos} for {tok.text!r}",
                    )
                )
                break
            pos = tok.end
        drawn = "".join(
            "\n" if c == oracle.SEP else c for c in oracle.drawn(src).items
        )
        if " ".join(doc.text.split()) != " ".join(drawn.split()):
            hits.append(
                Hit(
                    "lossless-roundtrip",
                    "reading/reader/__init__.py",
                    i,
                    f"doc.text != oracle.drawn: {doc.text[:60]!r} != {drawn[:60]!r}",
                )
            )
    return hits


# ----------------------------------------------------------- ADVERSARIAL WORK DOUBLING
def adversarial_work_shapes() -> list[tuple[str, Callable[[int, int], str]]]:
    """Five adversarial input shapes for work-doubling checks (salted to avoid reader cache)."""
    return [
        (
            "hidden-siblings-with-tails",
            lambda n, s: (
                f"<p>s{s} "
                + "".join(f"<span style='display:none'>h{i}</span>t{i % 3}" for i in range(n))
                + "</p>"
            ),
        ),
        (
            "long-line",
            lambda n, s: f"<p>s{s} " + " ".join(f"w{i % 7}" for i in range(n)) + "</p>",
        ),
        (
            "deep-nesting",
            lambda n, s: "<span>" * n + f"x{s}" + "</span>" * n,
        ),
        (
            "many-marks",
            lambda n, s: (
                f"<p>s{s} " + " ".join(f"w{i % 5}<b><sup>{i % 9}</sup></b>" for i in range(n)) + "</p>"
            ),
        ),
        (
            "many-cells",
            lambda n, s: (
                f"<table><tr><td>s{s}</td>"
                + "".join(f"<td><b>c{i % 5}</b></td>" for i in range(n))
                + "</tr></table>"
            ),
        ),
        (
            "latex-spans",
            lambda n, s: f"<p>s{s} " + " ".join(f"$x_{{{i % 9}}}$" for i in range(n)) + "</p>",
        ),
        (
            "nested-tables",
            lambda n, s: (
                f"<table><tr><td>s{s}</td>"
                + "".join(f"<td><table><tr><td>n{i % 5}</td></tr></table></td>" for i in range(n))
                + "</tr></table>"
            ),
        ),
    ]


def measure_reader_work(html: str, *, use_visible_html: bool = False) -> tuple[int, int]:
    """Measure `(trace_steps, peak_bytes)` in `omni_parse_bench/reading/` via `sys.settrace`
    and `tracemalloc`, independent of internal function or variable names."""
    import tracemalloc

    from omni_parse_bench.reading import reader, views

    steps = 0

    def _tracer(frame, event, arg):
        nonlocal steps
        if event == "line" and "/omni_parse_bench/reading/" in frame.f_code.co_filename:
            steps += 1
        return _tracer

    tracemalloc.start()
    tracemalloc.reset_peak()
    sys.settrace(_tracer)
    try:
        if use_visible_html:
            views.html(html)
        else:
            reader.read(html)
    finally:
        sys.settrace(None)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return steps, peak


def check_reader_quadratic_ops(sources: Mapping[str, str]) -> list[Hit]:
    """Name-independent AST check for quadratic patterns in `reading/`: `+=` on a string-initialized
    variable or `.remove()`/`.index()` inside a loop."""
    hits: list[Hit] = []
    for path, text in sorted(sources.items()):
        if not path.startswith("reading/"):
            continue
        tree = _tree(path, text)
        if tree is None:
            continue
        str_vars: set[str] = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        str_vars.add(t.id)
        seen_lines: set[int] = set()
        for node in ast.walk(tree):
            if not isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                continue
            for sub in ast.walk(node):
                ln = getattr(sub, "lineno", 0)
                if ln in seen_lines:
                    continue
                if (
                    isinstance(sub, ast.AugAssign)
                    and isinstance(sub.op, ast.Add)
                    and isinstance(sub.target, ast.Name)
                    and sub.target.id in str_vars
                ):
                    seen_lines.add(ln)
                    hits.append(
                        Hit("bounded-work", path, ln, f"string `+=` in loop: {ast.unparse(sub)}")
                    )
                elif (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr in ("remove", "index")
                ):
                    seen_lines.add(ln)
                    hits.append(
                        Hit(
                            "bounded-work",
                            path,
                            ln,
                            f".{sub.func.attr}() in loop: {ast.unparse(sub)}",
                        )
                    )
    return hits


# ------------------------------------------------------------------ WRITING INVARIANCE (A2)
def check_writing_invariance_pairs(
    pairs: Iterable[tuple[str, str, str]],
) -> list[Hit]:
    """metamorphic pairs `(name, html_a, html_b)` give identical `canon`, `marks`, and
    `chain.cells`."""
    from omni_parse_bench import chain
    from omni_parse_bench.reading import reader

    hits: list[Hit] = []
    for i, (name, html_a, html_b) in enumerate(pairs, 1):
        da = reader.read(html_a)
        db = reader.read(html_b)
        ca = [(t.cls, t.canon) for t in da.tokens]
        cb = [(t.cls, t.canon) for t in db.tokens]
        if ca != cb:
            hits.append(
                Hit("writing-invariance", "reading/reader/", i, f"{name}: cls/canon differs {ca} != {cb}")
            )
        ma = [t.marks for t in da.tokens]
        mb = [t.marks for t in db.tokens]
        if ma != mb:
            hits.append(
                Hit("writing-invariance", "reading/reader/", i, f"{name}: marks differ {ma} != {mb}")
            )
        for pt in ("Cased", "Words"):
            xa = [(c.sym, c.kind) for c in chain.cells(da.tokens, pt, gold=False, rules=chain.RULES)]
            xb = [(c.sym, c.kind) for c in chain.cells(db.tokens, pt, gold=False, rules=chain.RULES)]
            if xa != xb:
                hits.append(
                    Hit(
                        "writing-invariance",
                        "chain/cell_build/",
                        i,
                        f"{name} ({pt}): cells differ {xa} != {xb}",
                    )
                )
    return hits


# ---------------------------------------------------------------------- LAW ANCHORS RESOLVE
_SCORING_ANCHOR_RE = re.compile(r"(?:docs/scoring/)?(?P<file>[A-Za-z0-9_-]+\.md)#(?P<anchor>[A-Za-z0-9_-]+)")


def _heading_slugs(md_path: Path) -> frozenset[str]:
    slugs: set[str] = set()
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            slug = re.sub(r"[^\w\s-]", "", title.lower()).replace(" ", "-")
            slug = re.sub(r"-+", "-", slug).strip("-")
            if slug:
                slugs.add(slug)
    return frozenset(slugs)


def check_law_anchors_resolve(
    sources: Mapping[str, str],
    docs_scoring_dir: Path | None = None,
) -> list[Hit]:
    """every `docs/scoring/*.md#anchor` cited in code exists as a heading, and every
    constant in `reading/caps.py` cites one."""
    docs_dir = docs_scoring_dir or (REPO_ROOT / "docs/scoring")
    slug_cache: dict[str, frozenset[str]] = {}
    hits: list[Hit] = []

    for path, text in sorted(sources.items()):
        if path.startswith(("math/_pykatex/", "harness/")):
            continue
        for ln, line in enumerate(text.splitlines(), 1):
            for m in _SCORING_ANCHOR_RE.finditer(line):
                fname, anchor = m.group("file"), m.group("anchor").lower()
                md_file = docs_dir / fname
                if not md_file.exists():
                    hits.append(
                        Hit(
                            "law-anchors-resolve",
                            path,
                            ln,
                            f"referenced doc docs/scoring/{fname} does not exist",
                        )
                    )
                    continue
                if fname not in slug_cache:
                    slug_cache[fname] = _heading_slugs(md_file)
                if anchor not in slug_cache[fname]:
                    hits.append(
                        Hit(
                            "law-anchors-resolve",
                            path,
                            ln,
                            f"anchor #{anchor} not found in docs/scoring/{fname}",
                        )
                    )

    caps_text = sources.get("reading/caps.py")
    if caps_text is not None:
        caps_lines = caps_text.splitlines()
        tree = _tree("reading/caps.py", caps_text)
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    if not any(isinstance(t, ast.Name) and t.id.isupper() for t in targets):
                        continue
                    ln = node.lineno
                    prev = caps_lines[ln - 2] if ln >= 2 else ""
                    cur = caps_lines[ln - 1]
                    if not (_SCORING_ANCHOR_RE.search(prev) or _SCORING_ANCHOR_RE.search(cur)):
                        hits.append(
                            Hit(
                                "law-anchors-resolve",
                                "reading/caps.py",
                                ln,
                                "constant in reading/caps.py lacks docs/scoring/*.md#anchor citation",
                            )
                        )
    return hits
