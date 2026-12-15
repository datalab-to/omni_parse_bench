"""No tracked file holds a merge-conflict marker (a cherry-pick left some in generated files twice)."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKER = re.compile(r"^(<{7}( |$)|>{7}( |$)|={7}$)", re.M)


def test_no_tracked_file_holds_a_merge_marker():
    names = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    bad = []
    for name in filter(None, names):
        path = ROOT / name
        if not path.is_file() or path.suffix in {".png", ".jpg", ".pdf", ".gz", ".zip", ".woff2"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if MARKER.search(text):
            bad.append(name)
    assert not bad, bad
