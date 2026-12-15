"""The markers the reader's one parse leaves in a line: the tags of a segment no page can write, and the scan
alphabet, characters of the scanned line that no text can be."""

import unicodedata


class _Tag:
    """A marker in the markup of a segment that no page can write: markup names are strings, a tag is not."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<{self.name}>"


SOFT_TAG = _Tag("soft break")  # a segment that is the source line break inside a text node
MATH_SEG_TAG = _Tag("math span")  # a segment that stands for one math span
MATH_FILL = "\ufdd3"  # the one character a math span takes in the scan: the tag says what it is
MATH_FOLD_TAG = _Tag("folded math span")  # a segment that is a math span read as the text view reads it

# The scan alphabet: characters of `u`, the line the scanner reads, that no text can be.
SUP_OPEN, SUP_CLOSE = "\ufdd0", "\ufdd1"  # wrap a <sup> run on the raw line, so a scan sees it
SOFT_BREAK = "\ufdd2"  # a source line break inside a text node (not a <br>)
SCAN_CHARACTERS = (SUP_OPEN, SUP_CLOSE, SOFT_BREAK)


def unassigned(taken, count: int) -> list[str]:
    """`count` unassigned code points (Unicode category Cn) that `taken` and `SCAN_CHARACTERS` do not use."""
    seen = set(taken) | set(SCAN_CHARACTERS)
    out: list[str] = []
    for cp in range(0x378, 0x110000):
        ch = chr(cp)
        if ch not in seen and unicodedata.category(ch) == "Cn":
            out.append(ch)
            if len(out) == count:
                break
    return out
