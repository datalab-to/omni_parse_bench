"""Phrases the public-wording checks ban that the repository does not spell out: one regular expression
per line (`#` starts a comment) in the file the `OPB_PRIVATE_WORDING` environment variable names, matched
without case. With the variable unset the checks apply only their public phrases."""

import os
import re
from pathlib import Path


def private_wording() -> re.Pattern[str] | None:
    path = os.environ.get("OPB_PRIVATE_WORDING")
    if not path:
        return None
    lines = [s.strip() for s in Path(path).read_text(encoding="utf-8").splitlines()]
    phrases = [s for s in lines if s and not s.startswith("#")]
    return re.compile("|".join(f"(?:{s})" for s in phrases), re.IGNORECASE) if phrases else None
