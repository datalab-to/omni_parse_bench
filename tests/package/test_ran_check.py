"""The ran-check of the certificate (tests/metamorphic/ran_check.py) names a relation none of
whose tests ran."""

from metamorphic import ran_check
from metamorphic.common import CHECKS, RELATIONS
from metamorphic.render_certificate import checks_of, load_every_test_file


def test_a_relation_with_no_test_that_ran_is_named_and_one_with_a_ran_test_is_not():
    load_every_test_file()
    every = {c["fn"].__name__ for c in CHECKS}
    assert ran_check.unbacked(every) == []
    label = next(iter(RELATIONS))
    only_this = {c["fn"].__name__ for c in checks_of(label)}
    # when every test of one relation is left out of what ran (skipped or deselected), that
    # relation, and only it, is named
    missing = ran_check.unbacked(every - only_this)
    assert label in missing
    assert all(not (set(c["fn"].__name__ for c in checks_of(m)) - only_this) for m in missing)
    # a single test that ran backs it again
    one = next(iter(only_this))
    assert label not in ran_check.unbacked((every - only_this) | {one})


def test_a_run_that_saw_every_certificate_file_is_a_whole_suite_run_and_a_narrow_one_is_not():
    from pathlib import Path

    files = {f"tests/metamorphic/{p.name}" for p in (Path(ran_check.__file__).parent).glob("test_*.py")}
    assert ran_check.whole_suite(files)
    assert not ran_check.whole_suite(set(list(files)[1:]))


def test_the_session_hook_fails_a_whole_suite_run_with_a_relation_that_never_ran():
    """The conftest hook, on a stubbed whole-suite run in which one relation's tests were all
    skipped, fails the run and names the relation."""
    import types
    from pathlib import Path

    import conftest
    import pytest

    load_every_test_file()
    label = next(iter(RELATIONS))
    skip_names = {c["fn"].__name__ for c in checks_of(label)}
    files = {c["fn"].__module__.split(".")[-1]: c["fn"].__name__ for c in CHECKS}
    stats = {"passed": [], "skipped": []}
    for c in CHECKS:
        node = f"tests/metamorphic/{c['fn'].__module__.split('.')[-1]}.py::{c['fn'].__name__}"
        (stats["skipped"] if c["fn"].__name__ in skip_names else stats["passed"]).append(
            types.SimpleNamespace(nodeid=node)
        )
    for p in Path(ran_check.__file__).parent.glob(
        "test_*.py"
    ):  # a file whose tests all ran or none registered
        stats["passed"].append(types.SimpleNamespace(nodeid=f"tests/metamorphic/{p.name}::test_x"))
    lines = []
    reporter = types.SimpleNamespace(stats=stats, write_sep=lambda *a: None, write_line=lines.append)
    cfg = types.SimpleNamespace(
        option=types.SimpleNamespace(keyword="", markexpr="", collectonly=False),
        pluginmanager=types.SimpleNamespace(get_plugin=lambda name: reporter),
    )
    session = types.SimpleNamespace(config=cfg, exitstatus=0)
    conftest.pytest_sessionfinish(session, 0)
    assert session.exitstatus == pytest.ExitCode.TESTS_FAILED and label in lines[0] and files


def test_the_results_of_several_runs_are_read_from_verbose_text_and_junit(tmp_path):
    text = tmp_path / "pod1.log"
    text.write_text(
        "[gw3] [ 42%] PASSED tests/metamorphic/test_a.py::test_one[x]\n[gw1] [ 43%] "
        "SKIPPED tests/metamorphic/test_a.py::test_two\n"
        "tests/metamorphic/test_b.py::test_three[y] FAILED\n"
    )
    junit = tmp_path / "pod2.xml"
    junit.write_text(
        '<testsuites><testsuite><testcase classname="tests.metamorphic.test_c" name="test_four[z]"/>'
        '<testcase classname="tests.metamorphic.test_c" name="test_five"><skipped '
        'type="pytest.skip"/></testcase>'
        '<testcase classname="tests.metamorphic.test_c" name="test_six"><skipped '
        'type="pytest.xfail"/></testcase>'
        "</testsuite></testsuites>"
    )
    ran, seen = ran_check.read_results([str(text), str(junit)])
    assert ran == {"test_one", "test_three", "test_four", "test_six"}
    assert seen == {
        "tests/metamorphic/test_a.py",
        "tests/metamorphic/test_b.py",
        "tests/metamorphic/test_c.py",
    }
