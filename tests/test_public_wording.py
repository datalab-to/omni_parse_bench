"""The repository states what the scorer does and why, not the process that produced a rule.

Fails, listing file:line, when a tracked text file holds one of the phrases below."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANNED = re.compile(
    r"\bred[ -]?team\w*|\bruling\w*|\bformal spec\w*|\breference implementation\b"
    r"|\bkept outside this repository\b",
    re.IGNORECASE,
)
SKIP_PARTS = ("licenses/", "tests/data/")
SKIP_NAMES = ("uv.lock", "tests/test_public_wording.py")
TEXT_SUFFIXES = {".py", ".md", ".txt", ".toml", ".yml", ".yaml", ".cfg", ".ini", ".json", ".js", ".sh"}


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f]


def test_no_reference_to_internal_process_in_tracked_text():
    hits = []
    for name in _tracked():
        if name in SKIP_NAMES or any(p in name for p in SKIP_PARTS) or Path(name).suffix not in TEXT_SUFFIXES:
            continue
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if m := BANNED.search(line):
                hits.append(f"{name}:{number}: {m.group(0)!r}")
    assert not hits, "internal-process wording in tracked files:\n" + "\n".join(hits)
