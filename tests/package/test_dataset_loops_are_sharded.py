"""Every loop over the dataset's tests splits by the pool shard.

With OPB_DATASET set the suite runs over the whole dataset (140,986 tests), and the 32-pod gate
finishes only if every
pod checks its own share: a loop over `TESTS` (or over a pool built from it) is written `for t in
pool_shard(TESTS)`
(tests/support/shard.py). This scan reads the source of every file under tests/ and fails on a
function whose body has
a `for` loop or a comprehension over such a pool that no `pool_shard(...)` surrounds. It runs
without the dataset."""

import ast
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parents[1]

# The pools of the dataset's tests: `TESTS` (support/answers.py) and the lists cut from it in
# metamorphic/common.py.
POOL_NAMES = {
    "TESTS",
    "TEXT",
    "NUMBER",
    "ORDER",
    "REPEAT",
    "REPEAT_NUMBER",
    "CELL",
    "LAYOUT",
    "NO_INVENTED",
    "ORDER_DIGIT",
    "CELL_DIGIT",
}
# Calls that return such a pool.
POOL_CALLS = {"of", "exact_case_tests"}

# (The pool definitions in metamorphic/common.py, `of` and `exact_case_tests`, are no test file and
# are not scanned: they
# filter every test by its type, with no scorer call, so that pool_shard can slice the lists.)
# A loop that must walk a whole pool, as {(path relative to tests/, function, the iterable as
# written): reason}. Each reason
# says why the walk cannot be split and what makes it cheap. Nothing else is exempt.
WHOLE_POOL = {
    (
        "metamorphic/test_red_team_kills.py",
        "of_type",
        "TESTS",
    ): "the pool of one test type, sliced by pool_shard in `real` before the check walks it; an isinstance "
    "filter, "
    "no scorer call, and `real` skips on the whole pool being empty",
    (
        "metamorphic/test_outputs_and_scores.py",
        "test_a_test_whose_output_is_missing_fails_as_no_output_and_the_others_are_unaffected",
        "TESTS",
    ): "the set of pages that hold a blank test: a page's tests may sit in two shards, so it reads "
    "every test; "
    "two attribute reads per test, no scorer call",
    (
        "metamorphic/test_outputs_and_scores.py",
        "test_an_output_of_the_wrong_shape_fails_only_the_tests_that_read_it",
        "TESTS",
    ): "the first five html and the first five blocks tests, for the batch check at the end: a filter "
    "by output "
    "type with no scorer call (two scans of the pool, each well under a second); five pairs are "
    "scored on every pod",
    (
        "metamorphic/test_blank_rule.py",
        "_pages",
        "TESTS",
    ): "groups the tests by page id, once, for the real-page check, which then walks "
    "pool_shard(sorted(pages)): "
    "an attribute read per test, no scorer call",
    (
        "metamorphic/test_step4_rules.py",
        "test_a_space_between_a_cjk_word_and_a_latin_word_is_free_and_a_latin_space_is_not",
        "STRINGS",
    ): "a regex scan of the loaded strings to pick the first 150 seams (and the first 150 Latin words), "
    "then scored: "
    "the scorer sees at most 300 strings on every pod; the scan is well under a second",
    (
        "package/test_properties.py",
        "test_the_real_tests_with_an_edit_budget_are_the_ones_the_certificate_counts",
        "TESTS",
    ): "pins whole-pool counts (37,612 present, 24,349 cells), which a shard cannot reach; isinstance "
    "and attribute "
    "reads only, no scorer call: well under a second",
}


def _is_shard(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", None)) == "pool_shard"
    )


WRAPPERS = {"sorted", "list", "set", "tuple", "reversed", "enumerate", "zip", "frozenset", "filter", "map"}


def _not_sharded(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.Not)
        and isinstance(node.operand, ast.Call)
        and getattr(node.operand.func, "id", None) == "sharded"
    )


def _only_when_whole(node: ast.AST) -> bool:
    """An `if not sharded():` block, or an `and` chain that has `not sharded()` in it."""
    if isinstance(node, ast.If):
        return _not_sharded(node.test) or (
            isinstance(node.test, ast.BoolOp) and any(map(_not_sharded, node.test.values))
        )
    return (
        isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And) and any(map(_not_sharded, node.values))
    )


def whole_pool_refs(node: ast.AST, pools: set[str], helpers: frozenset[str] = frozenset()) -> list[ast.AST]:
    """The pool a loop walks directly: a pool name, a call returning one (`of(...)`, or a helper
    that builds a collection
    from a pool: `_pages()`), or such a name inside a list or tuple display, a `+`, a subscript (not
    a slice, which is
    bounded), `.items()`/`.values()` or a wrapper such as `sorted` or `enumerate`. A pool passed to
    another call
    (`score(out, TESTS)`) is not walked here (`looper_calls` finds the helpers that loop over what
    they are given).
    Under `pool_shard(...)` nothing is returned."""
    if _is_shard(node):
        return []
    if isinstance(node, ast.Name):
        return [node] if node.id in pools else []
    if isinstance(node, ast.Starred):
        return whole_pool_refs(node.value, pools, helpers)
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return [r for e in node.elts for r in whole_pool_refs(e, pools, helpers)]
    if isinstance(node, ast.BinOp):
        return whole_pool_refs(node.left, pools, helpers) + whole_pool_refs(node.right, pools, helpers)
    if isinstance(node, ast.Subscript):
        return [] if isinstance(node.slice, ast.Slice) else whole_pool_refs(node.value, pools, helpers)
    if isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp):
        return [r for g in node.generators for r in whole_pool_refs(g.iter, pools, helpers)]
    if isinstance(node, ast.Call):
        name = getattr(node.func, "id", None)
        if name in POOL_CALLS or name in helpers:
            return [node]
        if name in WRAPPERS:
            return [r for a in node.args for r in whole_pool_refs(a, pools, helpers)]
        if isinstance(node.func, ast.Attribute) and node.func.attr in {"items", "values", "keys"}:
            return whole_pool_refs(node.func.value, pools, helpers)
    return []


def _files():
    for path in sorted(TESTS_DIR.rglob("test_*.py")):
        rel = path.relative_to(TESTS_DIR).as_posix()
        if rel == Path(__file__).relative_to(TESTS_DIR).as_posix() or "/fixtures/" in f"/{rel}":
            continue
        yield rel, path


def _loops(fn: ast.AST):
    """The iterables of every loop and comprehension in a function's (or module's) own statements."""
    for node in ast.walk(fn):
        if isinstance(node, ast.For | ast.AsyncFor):
            yield node.iter
        elif isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
            yield from (g.iter for g in node.generators)


def module_pools(
    tree: ast.Module, derived: frozenset[str] = frozenset(), helpers: frozenset[str] = frozenset()
) -> set[str]:
    """The pool names this module has: the ones it imports (at any depth: a function may import
    `EXACT` or `SAMPLE`),
    and the names it builds from a whole pool at module level (`LATEX = [t for t in TESTS ...]`, or
    a name a module-level
    loop over a pool fills: `for t in TESTS: PAGES.setdefault(...)`; a name it assigns to something
    else, as a `TESTS`
    path, is no pool). `derived` is the set of such names the test files define."""
    pools = {a.asname or a.name for s in ast.walk(tree) if isinstance(s, ast.ImportFrom) for a in s.names}
    pools &= POOL_NAMES | derived
    grew = True
    while grew:
        grew = False
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and whole_pool_refs(stmt.value, pools, helpers):
                filled = [n for t in stmt.targets for n in ast.walk(t)]
            elif isinstance(stmt, ast.For) and whole_pool_refs(stmt.iter, pools, helpers):
                filled = [n.value for n in ast.walk(stmt) if isinstance(n, ast.Attribute | ast.Subscript)]
            else:
                continue
            for name in filled:
                if isinstance(name, ast.Name) and name.id not in pools:
                    pools.add(name.id)
                    grew = True
    return pools


def _facts() -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """(derived pool names, helpers that return a collection built from a pool, helpers that loop
    over an argument),
    over every test file."""
    derived: set[str] = set()
    helpers: set[str] = set()
    loopers: set[str] = set()
    trees = [ast.parse(path.read_text()) for _, path in _files()]
    for tree in trees:
        derived |= module_pools(tree) - POOL_NAMES
    for tree in trees:
        pools = module_pools(tree, frozenset(derived))
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef) or fn.name.startswith("test_"):
                continue
            args = {a.arg for a in fn.args.args}
            if any(whole_pool_refs(it, pools) for it in _loops(fn)) and any(
                isinstance(n, ast.Return) and n.value is not None for n in ast.walk(fn)
            ):
                helpers.add(fn.name)
            if any(isinstance(it, ast.Name) and it.id in args for it in _loops(fn)):
                loopers.add(fn.name)
    return frozenset(derived), frozenset(helpers), frozenset(loopers)


def unsharded_loops(path: Path, facts: tuple | None = None) -> list[tuple[str, int, str]]:
    """(function, line, source of the iterable) for each loop or comprehension over a whole pool in
    a function body, and
    each call that hands a whole pool to a helper that loops over it."""
    derived, helpers, loopers = facts if facts is not None else _facts()
    tree = ast.parse(path.read_text())
    pools = module_pools(tree, derived, helpers)
    found = []
    # what a `pool_shard(...)` call encloses (the sorted string set it slices is built from the
    # whole pool, once) is sharded
    inside = {id(d) for n in ast.walk(tree) if _is_shard(n) for d in ast.walk(n)}
    # and a whole-pool total asserted only `if not sharded()` (a check of the whole pool, which a
    # shard cannot make)
    inside |= {id(d) for n in ast.walk(tree) if _only_when_whole(n) for d in ast.walk(n)}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        # a name the function sets from a pool (`pages = _pages()`, `rows = EXACT`) is a pool in it
        # (not a page of one:
        # `ts = pages[pid]`; and a list built by a loop is flagged where it is built)
        local = set(pools)
        for stm in (d for top in fn.body for d in ast.walk(top)):
            if (
                isinstance(stm, ast.Assign)
                and id(stm) not in inside
                and not isinstance(
                    stm.value, ast.Subscript | ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
                )
                and whole_pool_refs(stm.value, local, helpers)
            ):
                local |= {n.id for t in stm.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
        for node in (d for stmt in fn.body for d in ast.walk(stmt)):  # the body: a decorator runs at import
            if id(node) in inside:
                continue
            if isinstance(node, ast.For | ast.AsyncFor):
                iters = [node.iter]
            elif isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
                iters = [g.iter for g in node.generators]
            else:
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "id", None) in loopers
                    and any(isinstance(a, ast.Name) and a.id in local for a in node.args)
                ):
                    found.append((fn.name, node.lineno, ast.unparse(node)))
                continue
            found += [
                (fn.name, it.lineno, ast.unparse(it)) for it in iters if whole_pool_refs(it, local, helpers)
            ]
    return found


def scan() -> dict[tuple[str, str, str], int]:
    loops: dict[tuple[str, str, str], int] = {}
    facts = _facts()
    for rel, path in _files():
        for fn, line, src in unsharded_loops(path, facts):
            loops.setdefault((rel, fn, src), []).append(line)
    return loops


def test_no_function_loops_over_the_dataset_without_the_pool_shard():
    bad = {k: v for k, v in scan().items() if k not in WHOLE_POOL}
    assert not bad, (
        "loops over a pool of the dataset's tests without pool_shard (tests/support/shard.py):\n"
        + "\n".join(
            f"  {rel}:{line} {fn}: {src}" for (rel, fn, src), lines in sorted(bad.items()) for line in lines
        )
    )


def test_every_whole_pool_exemption_is_still_needed():
    stale = [k for k in WHOLE_POOL if k not in scan()]
    assert not stale, f"exempt, but no loop over a whole pool is left: {stale}"


def test_the_scan_sees_an_unsharded_loop_and_a_sharded_one(tmp_path):
    src = (
        "from support.shard import pool_shard, sharded\nfrom support.answers import TESTS, TEXT, ORDER\n"
        "LATEX = [t for t in TESTS if t.x]\n"
        "def test_a():\n    for t in TESTS: pass\n"
        "def test_b():\n    return [t for t in LATEX]\n"
        "def test_c():\n    for t in pool_shard(TESTS): pass\n    return [t for t in pool_shard(LATEX)]\n"
        "def test_d():\n    for t in [*TEXT, *ORDER]: pass\n"
        "def test_e():\n    if not sharded():\n        return sum(1 for t in TESTS)\n"
        "def test_f():\n    return score(out, TESTS[:4]), score(out, TESTS)\n"
    )
    f = tmp_path / "x.py"
    f.write_text(src)
    assert [fn for fn, _, _ in unsharded_loops(f)] == ["test_a", "test_b", "test_d"]


def test_the_scan_sees_the_derived_pools_that_slipped_by(tmp_path):
    """The three forms that ran whole on every pod: a name imported inside a function from another
    test file (`EXACT`),
    a helper that builds a collection from the pool (`_pages()`, then `.items()` or a name set from
    it), and a module
    level sample filled by a loop over the pool; and a helper that loops over its argument."""
    src = (
        "from support.shard import pool_shard\nfrom support.answers import TESTS\n"
        "PAGES = {}\nfor _t in TESTS:\n    PAGES.setdefault(_t.page_id, []).append(_t)\n"
        "SAMPLE = {p: ts for i, (p, ts) in enumerate(PAGES.items()) if i % 20 == 0}\n"
        "SHARE = dict(pool_shard([(p, ts) for p, ts in PAGES.items()]))\n"
        "def _pages():\n    out = {}\n    for t in TESTS:\n        out.setdefault(t.page_id, []).append(t)\n "
        "   return out\n"
        "def edit_counts(ts):\n    for t in ts: pass\n"
        "def test_exact():\n    from metamorphic.test_fold_and_case import EXACT\n    for t in EXACT: pass\n"
        "def test_exact_ok():\n    from metamorphic.test_fold_and_case import EXACT\n    for t "
        "in pool_shard(EXACT): pass\n"
        "def test_pages():\n    pages = _pages()\n    for pid, ts in pages.items(): pass\n"
        "def test_pages_ok():\n    pages = _pages()\n    for pid in pool_shard(sorted(pages)):\n "
        "       ts = pages[pid]\n"
        "def test_sample():\n    return [p for p in SAMPLE]\n"
        "def test_sample_ok():\n    return [p for p in SHARE]\n"
        "def test_arg():\n    from metamorphic.test_fold_and_case import EXACT\n  "
        "  return edit_counts(EXACT)\n"
        "def test_arg_ok():\n    from metamorphic.test_fold_and_case import EXACT\n    return "
        "edit_counts(pool_shard(EXACT))\n"
    )
    f = tmp_path / "x.py"
    f.write_text(src)
    facts = (frozenset({"EXACT", "SAMPLE"}), frozenset({"_pages"}), frozenset({"edit_counts"}))
    got = sorted({fn for fn, _, _ in unsharded_loops(f, facts)})
    assert got == ["_pages", "test_arg", "test_exact", "test_pages", "test_sample"], got
