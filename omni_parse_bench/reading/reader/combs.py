"""The reader's comb rule (`comb_runs`): a form field drawn as one box per character is read as the characters
joined, so a gold `185052505611913` and a page `1 8 5 0 5 2 5 0 5 6 1 1 9 1 3` or `|1|8|5|0|5|` agree. A run
of two or more boxes is a comb, with no minimum: the page and the gold are read both joined and as written,
and a positive claim passes on either (docs/scoring/reader.md, "Two readings").
"""

import regex as re
from omni_parse_bench.reading.classes import APOSTROPHE_GROUP_MARKS, ARITHMETIC_SIGNS, GROUP_MARKS

# one box: a digit or a capital letter (a form's boxes hold capitals; lower-case single letters are words, and
# scripts without case or spaces are no combs); the separator of two boxes: one ASCII space, or a `|` with an
# optional space beside it
_ONE = r"[\p{Lu}\p{Nd}]"
_SEP = r"(?: ?\| ?| )"
# a run of two or more single characters. It starts where no letter, digit or number sign or point comes
# before, and ends where none comes after (a digit before `.5`, a `%`), so `1.2 3 4`, `A-1 2 3` and `1 2 3%`
# are no comb; a possessive `’s` after the run is no letter of it (`8 1 0’s` is `810’s`). A `|` just outside
# the run goes with it when the run has a `|` inside.
_RUN = re.compile(
    rf"(?<![\w\p{{N}}{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\u2044%"
    rf"{re.escape(ARITHMETIC_SIGNS)}])(?P<open>(?:\| ?|\( )?)"
    rf"(?P<run>{_ONE}(?:{_SEP}{_ONE}){{1,}})"
    rf"(?P<close>(?: ?\||\ \))?)"
    rf"(?![\w\p{{N}}%]|"
    rf"(?![{APOSTROPHE_GROUP_MARKS}]s(?!\w))[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\u2044\-]\w)"
)


# A segmented field: digit pieces (groups of digits one space apart) with a printed separator between them
# (`12 / 03 / 1980`, `1 2 / 0 3`, `1 250 , 00`, `1 2 3 - 4 5 6 7`).
_PIECE = r"\d++(?: \d++)*+"
_FIELD = re.compile(
    rf"(?<![\w{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\u2044%"
    rf"{re.escape(ARITHMETIC_SIGNS)}])"
    rf"(?P<f>{_PIECE}(?: ?[/\u2044\-{re.escape(GROUP_MARKS)}] ?{_PIECE})+)"
    rf"(?![\w%]|[{re.escape(GROUP_MARKS + APOSTROPHE_GROUP_MARKS)}/\u2044\-]\w)"
)
# a quick test: a field has a spaced separator
_SPACED_SEPARATOR = re.compile(
    rf"\d [/\u2044\-{re.escape(GROUP_MARKS)}]|[/\u2044\-{re.escape(GROUP_MARKS)}] \d"
)
_PARTS = re.compile(rf"( ?[/\u2044\-{re.escape(GROUP_MARKS)}] ?)")
_SINGLES = re.compile(r"(?<!\d)\d(?: \d)+(?!\d)")  # two or more single digits, one space apart


def _join_field(m: re.Match, decimal: bool = True) -> str:
    """A segmented field with the spaces round its printed separators taken out, and the single digits of a
    piece joined, where a separator qualifies: `,` or `.` with a space either side; `/` or `-` with a space
    either side, twice in the field or with a piece of single digits on both sides. A list
    (`1, 2, 3`) and a range (`10 - 20`) are kept."""
    parts = _PARTS.split(m["f"])
    pieces, seps = parts[0::2], parts[1::2]
    combed = [bool(_SINGLES.search(x)) for x in pieces]
    keep = []
    for k, sep in enumerate(seps):
        spaced = sep.startswith(" ") and sep.endswith(" ")  # `.31` or `- 38` one-sided is no box separator
        if sep.strip() in GROUP_MARKS:
            keep.append(spaced and (decimal or sep.strip() == "."))
        else:
            # a spaced slash or hyphen between two plain numbers is no fraction or range and stays
            # (`6351 / 409`, `10 - 20`); a date has two spaced slashes, a box field a comb on both sides
            same = [x.replace("\u2044", "/") for x in seps]  # (the fraction slash is the stroke)
            keep.append(spaced and (same.count(same[k]) > 1 or (combed[k] and combed[k + 1])))
    if not any(keep):
        return m["f"]
    out = []
    for k, piece in enumerate(pieces):
        near = (k > 0 and keep[k - 1]) or (k < len(seps) and keep[k])
        out.append(_SINGLES.sub(lambda x: x[0].replace(" ", ""), piece) if near else piece)
        if k < len(seps):
            out.append(seps[k].strip() if keep[k] else seps[k])
    return "".join(out)


def join_combs(s: str, decimal: bool = True) -> str:
    """`s` with every comb (two or more single letters or digits, each one box, separated by one space or
    by `|`) written as its characters joined; a group of two or more characters and a word are kept.
    With `decimal` false a spaced comma of a segmented field keeps its blanks (the gold's other reading,
    `chain.tokens_of_gold`)."""
    if len(s) < 3 or (" " not in s and "|" not in s):
        return s
    if _SPACED_SEPARATOR.search(s):
        s = _FIELD.sub(lambda m: _join_field(m, decimal), s)

    def join(m: re.Match) -> str:
        run, tail = m["run"], ""
        boxes = re.findall(_ONE, run)
        if "|" not in run and boxes[-1].isupper() and boxes[-2].isdigit() and not boxes[-1].isdigit():
            # a unit or label letter after the digits of a run of blanks (`0.005 8 8 S`) is no box: it keeps
            # its blank. A `|` draws a box, so in a barred run (`1|2|A`) every cell is one: no exception
            cut = run.rindex(boxes[-1])
            run, tail = run[:cut].rstrip(" |"), run[len(run[:cut].rstrip(" |")) :]
            if len(boxes) < 3:
                return m[0]  # one box and its unit are no comb
        text = re.sub(r" ?\| ?| ", "", run)
        # a `|` just outside goes when the run has one inside or sits against the run (`|1|8|5|`, `|1 8 5|`)
        barred = "|" in m["run"]
        opened = m["open"].rstrip() if m["open"] == "( " else m["open"]
        opened = "" if barred or m["open"] == "|" else opened
        closed = m["close"].lstrip() if m["close"] == " )" else m["close"]
        closed = "" if barred or m["close"] == "|" else closed
        return f"{opened}{text}{tail}{closed}" if tail else f"{opened}{text}{closed}"

    return _RUN.sub(join, s)


def has_comb(s: str) -> bool:
    """Whether `s` holds a comb or a segmented field that `join_combs` joins (a quick test first)."""
    return (" " in s or "|" in s) and join_combs(s) != s
