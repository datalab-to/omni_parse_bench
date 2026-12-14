"""Every relation of the certificate is backed by a test that ran.

A relation whose every test was skipped or deselected in a run is a row of the certificate that
nothing checked. `unbacked` names such
relations given the names of the test functions that ran (passed, failed or failed as expected; not
skipped, not deselected); the conftest
applies it at the end of a whole-suite run and fails the run on any."""

HERE_FILES = "tests/metamorphic/"


def unbacked(ran: set[str]) -> list[str]:
    """The labels of the registered relations none of whose tests is among the function names `ran`."""
    from metamorphic.render_certificate import checks_of, in_label_order, load_every_test_file
    from metamorphic.common import RELATIONS

    load_every_test_file()
    return [
        label
        for label in in_label_order(RELATIONS)
        if not any(c["fn"].__name__ in ran for c in checks_of(label))
    ]


def whole_suite(seen_files: set[str]) -> bool:
    """Whether a run saw every test file of the certificate (so a relation without a ran test is
    a hole, not a narrowed run)."""
    from pathlib import Path

    here = Path(__file__).parent
    return {f"{HERE_FILES}{p.name}" for p in here.glob("test_*.py")} <= seen_files


# ------------------------------------------------------------------------------------ the merged
# result of several runs


def read_results(paths: list[str]) -> tuple[set[str], set[str]]:
    """(function names that ran, files seen) from pytest outputs: a junit xml (`--junitxml`), or the
    text of `pytest -v` lines such as
    `[gw3] [ 42%] PASSED tests/metamorphic/test_x.py::test_y[param]` (the xdist form) or
    `tests/...::test_y[param] PASSED`."""
    import re
    import xml.etree.ElementTree as ET

    ran: set[str] = set()
    seen: set[str] = set()
    line = re.compile(
        r"(?:(PASSED|FAILED|XFAIL|XPASS|SKIPPED|ERROR)\s+)?(tests/\S+?\.py)::(\S+)(?:\s+(PASSED|FAILED|XFAIL|XPASS|SKIPPED|ERROR))?"
    )
    for path in paths:
        text = open(path, encoding="utf-8", errors="replace").read()
        if text.lstrip().startswith("<"):
            for case in ET.fromstring(text).iter("testcase"):
                module = (case.get("classname") or "").split(".")
                file = "/".join(module[:3]) + ".py" if module[:1] == ["tests"] else ""
                seen.add(file)
                kinds = {c.tag: c for c in case}
                skipped = "skipped" in kinds and kinds["skipped"].get("type") != "pytest.xfail"
                if not skipped and file:
                    ran.add((case.get("name") or "").split("[")[0])
        else:
            for m in line.finditer(text):
                status = m[1] or m[4]
                seen.add(m[2])
                if status and status not in ("SKIPPED", "ERROR"):
                    ran.add(m[3].split("[")[0].split("::")[-1])
    return ran, seen


def main(argv: list[str]) -> int:
    """`python tests/metamorphic/ran_check.py RESULT...` (PYTHONPATH=.:tests): the relations of the
    certificate with no test that ran, over the
    merged results (junit xml files or pytest -v text); exit 1 when a relation has none, or when
    the results do not cover every test file."""
    ran, seen = read_results(argv)
    if not whole_suite(seen):
        from pathlib import Path

        have = {f"{HERE_FILES}{p.name}" for p in Path(__file__).parent.glob("test_*.py")}
        print(
            "the results do not cover every certificate test file; missing:", ", ".join(sorted(have - seen))
        )
        return 1
    holes = unbacked(ran)
    print("relations with no test that ran:", ", ".join(holes) if holes else "none")
    return 1 if holes else 0


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1]))
    sys.exit(main(sys.argv[1:]))
