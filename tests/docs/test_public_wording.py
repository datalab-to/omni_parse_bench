"""The repository states what the scorer does and why, not the process that produced a rule.

Fails, listing file:line, when a tracked text file holds one of the phrases below."""

import re
import subprocess
from pathlib import Path

from support.private_wording import private_wording

ROOT = Path(__file__).resolve().parents[2]
BANNED = re.compile(
    r"\bred[ -]?team\w*|\bruling\w*|\bformal spec\w*|\breference implementation\b"
    r"|\bkept outside this repository\b"
    r"|\bruled (?:set|verdict|reading|law|trade-?offs?)\b|\bas ruled\b|\bruled, not\b",
    re.IGNORECASE,
)
# A rule or relation cited by a code of the process that made it ("R4", "decision (a)"), and a date or a time
# of
# day of the work, state nothing of what the scorer does. (Dates of released versions and of measured runs
# stay in the changelog, the leaderboard and the provider notes, which are not scanned for them.)
# names of people, agents and internal tools: kept outside the repository (support.private_wording)
PRIVATE = private_wording()
PROCESS_CODE = re.compile(r"\(R\d{1,2}[\s,):-]|\bdecision \([a-z]\)|\b2026-12-\d\d\b|\b12-1\d [0-2]\d:\d\d\b")
DATED_PARTS = ("tests/",)
SKIP_PARTS = ("licenses/", "tests/data/")
SKIP_NAMES = ("uv.lock", "tests/docs/test_public_wording.py", "tests/laws/test_architecture.py")
TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".toml",
    ".yml",
    ".yaml",
    ".cfg",
    ".ini",
    ".json",
    ".js",
    ".sh",
}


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
            if (
                (m := BANNED.search(line))
                or (PRIVATE is not None and (m := PRIVATE.search(line)))
                or (name.startswith(DATED_PARTS) and (m := PROCESS_CODE.search(line)))
            ):
                hits.append(f"{name}:{number}: {m.group(0)!r}")
    assert not hits, "internal-process wording in tracked files:\n" + "\n".join(hits)
