"""Repository hygiene guards: no dead skips and no merge conflict markers."""

import ast
from pathlib import Path
import re
import subprocess
import sys

from support.paths import TESTS_DIR

# --------------------------------------------------------------------------------------- no dead tests

_ROOT = TESTS_DIR.parent
_ALLOWED_SKIP = re.compile(
    r"dataset|history|git |shallow|platform|linux|darwin|windows|macos|not "
    r"installed|optional|installed|needs "
    r"the|run report|saved outputs|OPB_OUTPUTS|interpreter|in this set|is loaded|no test of these "
    r"types|no math test|no number-repeat",
    re.I,
)


def _constants(tree: ast.Module) -> dict[str, object]:
    seen: dict[str, list[object]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            seen.setdefault(node.targets[0].id, []).append(
                ast.literal_eval(node.value) if isinstance(node.value, ast.Constant) else ...
            )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            seen.setdefault(node.target.id, []).append(
                ast.literal_eval(node.value) if isinstance(node.value, ast.Constant) else ...
            )
    return {k: v[0] for k, v in seen.items() if len(v) == 1 and v[0] is not ...}


def _is_constant(cond: ast.AST, consts: dict[str, object]) -> bool:
    if isinstance(cond, ast.Constant):
        return True
    if isinstance(cond, ast.Name):
        return cond.id in consts
    if isinstance(cond, ast.UnaryOp):
        return _is_constant(cond.operand, consts)
    if isinstance(cond, ast.BoolOp):
        return all(_is_constant(v, consts) for v in cond.values)
    if isinstance(cond, ast.Compare):
        return _is_constant(cond.left, consts) and all(_is_constant(c, consts) for c in cond.comparators)
    return False


def _skip_reason(call: ast.Call) -> str:
    texts = [a.value for a in call.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    texts += [k.value.value for k in call.keywords if k.arg == "reason" and isinstance(k.value, ast.Constant)]
    return (
        " ".join(texts)
        or "".join(ast.unparse(k.value) for k in call.keywords if k.arg == "reason")
        or (ast.unparse(call.args[0]) if call.args else "")
    )


def _dead_skip_findings() -> list[str]:
    out = []
    for path in sorted(TESTS_DIR.rglob("*.py")):
        if path.name == Path(__file__).name:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        consts = _constants(tree)
        rel = path.relative_to(_ROOT)
        parents: dict[ast.AST, ast.AST] = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func)
            if name == "pytest.skip":
                conds, parent = [], node
                while parent in parents:
                    parent = parents[parent]
                    if isinstance(parent, (ast.If, ast.IfExp)):
                        conds.append(parent.test)
                    elif isinstance(parent, ast.ExceptHandler):
                        conds.append(ast.Name(id="an exception was raised", ctx=ast.Load()))
                    if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
                        break
                where = f"{rel}:{node.lineno}"
                if not conds:
                    out.append(f"{where}: pytest.skip with no condition")
                elif all(
                    _is_constant(c, consts)
                    for c in conds
                    if not (isinstance(c, ast.Name) and c.id == "an exception was raised")
                ) and not any(isinstance(c, ast.Name) and c.id == "an exception was raised" for c in conds):
                    out.append(
                        f"{where}: pytest.skip under a condition fixed by the source "
                        f"({ast.unparse(conds[0])[:60]})"
                    )
                elif not _ALLOWED_SKIP.search(_skip_reason(node)):
                    reason = _skip_reason(node)[:70]
                    out.append(f"{where}: skip reason names no missing resource ({reason!r})")
            elif name in ("pytest.mark.skip", "pytest.mark.skipif"):
                where = f"{rel}:{node.lineno}"
                if name.endswith(".skip"):
                    out.append(f"{where}: pytest.mark.skip with no condition")
                elif not node.args or _is_constant(node.args[0], consts):
                    out.append(f"{where}: pytest.mark.skipif with a condition fixed by the source")
                elif not _ALLOWED_SKIP.search(_skip_reason(node)):
                    reason = _skip_reason(node)[:70]
                    out.append(f"{where}: skipif reason names no missing resource ({reason!r})")
    return out


def test_no_test_skips_unconditionally_and_every_skip_names_its_missing_resource():
    found = _dead_skip_findings()
    assert not found, "dead or unexplained skips:\n" + "\n".join(found)


_COLLECT = """
import sys, pytest
class P:
    def __init__(self): self.empty, self.n = [], 0
    def pytest_collection_modifyitems(self, items):
        self.n = len(items)
        for it in items:
            for m in it.iter_markers("skip"):
                self.empty.append(it.nodeid + " :: " + str(m.kwargs.get("reason") or m.args))
p = P()
code = pytest.main(["--collect-only", "-q", "-p", "no:cacheprovider", "tests"], plugins=[p])
print("COLLECTED", p.n, code)
for e in p.empty: print("SKIPPED", e)
"""


def test_no_test_is_skipped_at_collection_and_no_parametrization_is_empty():
    done = subprocess.run(
        [sys.executable, "-c", _COLLECT], cwd=_ROOT, capture_output=True, text=True, timeout=900
    )
    lines = done.stdout.splitlines()
    assert any(x.startswith("COLLECTED") for x in lines), done.stderr[-500:]
    bad = [x for x in lines if x.startswith("SKIPPED")]
    assert not bad, "tests skipped at collection (an empty parametrization or a skip mark):\n" + "\n".join(
        bad[:40]
    )


# ------------------------------------------------------------------------------------------- no merge markers

_MERGE_MARKER = re.compile(r"^(<{7}( |$)|>{7}( |$)|={7}$)", re.M)


def test_no_tracked_file_holds_a_merge_marker():
    names = subprocess.run(
        ["git", "ls-files"], cwd=_ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    bad = []
    for name in filter(None, names):
        path = _ROOT / name
        if not path.is_file() or path.suffix in {".png", ".jpg", ".pdf", ".gz", ".zip", ".woff2"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if _MERGE_MARKER.search(text):
            bad.append(name)
    assert not bad, bad
