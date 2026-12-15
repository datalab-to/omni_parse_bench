"""The gold: a page's tests, read from its gold file and checked (`read`). The scorer's `gold(page)` is
built on it."""

from omni_parse_bench.scorers.unit_tests import (
    format_structure,
    headings,
    no_excess,
    no_invented,
    table_shape,
)

from omni_parse_bench.scorers.unit_tests import layout_format

import collections
import functools
import json
import re
import types
import typing
import unicodedata
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from omni_parse_bench import chain, vocab
from omni_parse_bench.chain import equiv
from omni_parse_bench.math import equations
from omni_parse_bench.reading.reader import markmap
from omni_parse_bench.reading import fold, views

from . import empty_page, figure, numbers, repeat, runners, schema, table_cells, text_claims, verbatim

FIELDS = ("id", "test_type", "output_type", "derivation", "tags", "args", "settings")
KINDS = {"text": ("text", "max_diffs"), "number": ("number",), "latex": ("latex",)}
OPTIONAL = {"text": ("place", "exact_case")}  # fields an arg of that kind may have
SIDES = ("up", "down", "left", "right")  # the roles that also take {"empty": true} or {"end": true}
FLAGS = ("empty", "end")
RELATIONS = ("up", "down", "left", "right", "top_heading", "left_heading", "right_heading")
# The roles of each test type's args, the content it compares. Not `vocab.ROLES`, which are tags.
ARG_ROLES = schema.roles()  # the table of the contract (schema.py)
LISTS = frozenset({"headings", "row_groups", "stops", "items", "extra"})  # roles that take a list of args
REQUIRED = schema.required()


LANG_TAG = re.compile(r"[a-z]{3}")  # ISO 639-3 (a role or yes/no tag is not one)
SCRIPT_TAG = re.compile(r"[A-Z][a-z]{3}")  # ISO 15924
CENTURY_TAG = re.compile(r"c(?:1[5-9]|2[01])")  # c15 to c21; c19 is 1801 to 1900
REGION_TAG = re.compile(r"[A-Z]{2}")  # ISO 3166-1 alpha-2, upper case


# A test's params, built once for the `args` and `settings` it holds (a `Test` is a tuple and keeps no cache
# of its own): kept by the identity of those two objects, which the entry holds, so an entry is never read for
# another test. A grading run reads each test's params once, a collection of the dataset reads them again.
_PARAMS: dict[tuple, tuple] = {}
_PARAMS_MAX = 200_000


class Test(NamedTuple):
    """A test says what structure it checks (`test_type`), in which output (`output_type`), on what content
    (`args`), with what else its runner needs (`settings`); how its claim was established (`derivation`);
    and what its content is (`tags`, which grading never reads):

        {"id": "p11_PMC12397559.1_t0_head_17_2", "test_type": "table_cell", "output_type": "html",
         "derivation": "publisher_markup", "tags": ["table", "multi_column"],
         "args": {"cell": {"text": "32 (40.0)", "max_diffs": 0},
                  "headings": [{"text": "No. (%)", "max_diffs": 0}]},
         "settings": {}}

    `args` maps each role of the test type to one arg, or a list of them. An arg is exactly one of
    `{"text", "max_diffs"}`, `{"number"}` or `{"latex"}`: its kind, which says how it is compared. A `Test`
    also names its page, the gold file it came from. It holds `args` and `settings` as the gold states them,
    the one record of what the test asks; `params`, what its runner reads, is made from them.
    """

    id: str
    page_id: str  # the page whose gold file holds it
    test_type: str
    output_type: str
    derivation: str
    tags: tuple[str, ...]
    args: Mapping[str, Any]
    settings: Mapping[str, Any]
    blank: bool = False  # the page's gold declares `"blank": true`: blank, as a `page_near_empty` test says

    @property
    def equiv(self) -> equiv.Equiv | None:
        """The test's own equivalent characters (`args.equiv`), or None; `test` has checked them."""
        return equiv.of(self.args.get(equiv.FIELD))

    @property
    def params(self) -> tuple:
        """The test type's parameter NamedTuple (`runners.TYPES`), what its runner reads, made from `args` and
        `settings`; `parse` has checked they make one."""
        key = (id(self.args), id(self.settings), self.page_id, self.id, self.test_type)
        held = _PARAMS.get(key)
        if held is not None and held[0] is self.args and held[1] is self.settings:
            return held[2]
        params = _params(f"page {self.page_id}, test {self.id}", self.test_type, self.args, self.settings)
        if len(_PARAMS) >= _PARAMS_MAX:
            _PARAMS.clear()
        _PARAMS[key] = (self.args, self.settings, params)
        return params


def read(path: str | Path) -> tuple[Test, ...]:
    """One gold file's tests; its name is the page's id.

    tests = read("dataset/gold/<page_id>.json")   # one page's tests
    tests[0].test_type          # "present"
    tests[0].params             # text_claims.Present(content=text_claims.Text(text="...", max_diffs=1))
    by_page(tests)              # tests by page id
    """
    path = Path(path)
    try:
        doc = json.loads(path.read_text())
    except FileNotFoundError:
        raise ValueError(f"{path.stem}: no gold file at {path}") from None
    except IsADirectoryError:
        raise ValueError(f"{path.stem}: {path} is a folder, not a gold file") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path.stem}: its gold file {path} isn't JSON: {exc}") from None
    return parse(path.stem, doc)


def parse(page_id: str, doc: Mapping[str, Any]) -> tuple[Test, ...]:
    """A gold file's contents as the page's tests."""
    if not isinstance(doc, dict):
        raise ValueError(
            f'{page_id}: a gold file is an object, {{"tests": [...]}}, not a JSON {type(doc).__name__}'
        )
    if unknown := set(doc) - {"tests", "blank"}:
        raise ValueError(
            f"{page_id}: unknown keys {sorted(unknown)}; a gold file holds only 'tests' and, "
            "for a blank page, 'blank'"
        )
    if "blank" in doc and doc["blank"] is not True:
        raise ValueError(f"{page_id}: 'blank' is true or left out, not {doc['blank']!r:.40}")
    if not isinstance(doc.get("tests"), list):
        raise ValueError(
            f"{page_id}: a gold file holds 'tests', the list of the page's tests: {{\"tests\": [...]}}"
        )
    return tuple(test(page_id, t)._replace(blank="blank" in doc) for t in doc["tests"])


def by_page(tests: Iterable[Test]) -> dict[str, tuple[Test, ...]]:
    """Each page's tests, in their order, by page id."""
    out: dict[str, list[Test]] = collections.defaultdict(list)
    for t in tests:
        out[t.page_id].append(t)
    return {p: tuple(ts) for p, ts in out.items()}


def wants(tests: Iterable[Test]) -> frozenset[str]:
    """The output types the tests read: what their page is asked for."""
    return frozenset(t.output_type for t in tests)


def test(page_id: str, t: Mapping[str, Any]) -> Test:
    """One test of a page's gold file, checked."""
    if not isinstance(t, dict):
        raise ValueError(f"{page_id}: each test is an object, not {t!r:.80}")
    where = f"{page_id}: test {t.get('id')!r}"
    if missing := [f for f in FIELDS if f not in t]:
        raise ValueError(f"{where} lacks {missing}")
    if unknown := [f for f in t if f not in FIELDS]:
        raise ValueError(f"{where}: unknown fields {unknown}; a test has {list(FIELDS)}")
    if not (isinstance(t["id"], str) and t["id"].strip()):
        raise ValueError(f"{where}: id must be a non-empty string")
    test_type, output_type = t["test_type"], t["output_type"]
    if test_type not in runners.TYPES:
        raise ValueError(f"{where}: unknown test_type {test_type!r}; known: {sorted(runners.TYPES)}")
    if output_type != vocab.READS[test_type]:
        raise ValueError(f"{where}: {test_type} reads {vocab.READS[test_type]!r}, not {output_type!r}")
    if t["derivation"] not in vocab.DERIVATIONS:
        raise ValueError(f"{where}: unknown derivation {t['derivation']!r}; known: {vocab.DERIVATIONS}")
    if not isinstance(t["tags"], list) or not all(isinstance(x, str) for x in t["tags"]):
        raise ValueError(f"{where}: tags must be a list of strings, not {t['tags']!r:.80}")
    if unknown := [x for x in t["tags"] if not _tag(x)]:
        raise ValueError(
            f"{where}: unknown tags {unknown}; a tag is one of {[*vocab.ROLES, *vocab.YES_NO]}, "
            "a language (ISO 639-3, e.g. eng), a script (ISO 15924, e.g. Latn), "
            "a century (c15 to c21) or a country (ISO 3166-1 alpha-2, upper case, e.g. FR)"
        )
    params = _params(where, test_type, t["args"], t["settings"])
    for name, hint in _hints(type(params)).items():
        if not _typed(getattr(params, name), hint):
            raise ValueError(f"{where}: {name}={getattr(params, name)!r:.80} isn't a {hint}")
    if test_type in runners.VALID and not (rule := runners.VALID[test_type])[0](params):
        raise ValueError(f"{where}: {rule[1]}")
    # the declaration of the test's own equivalence, checked against the test
    equiv.load(where, *legacy(where, test_type, t["args"], t["settings"]))
    return Test(
        t["id"], page_id, test_type, output_type, t["derivation"], tuple(t["tags"]), t["args"], t["settings"]
    )


def _tag(x: str) -> bool:
    """A vocabulary tag, a language code, a script code, a century or a country code."""
    return (
        x in vocab.ROLES
        or x in vocab.YES_NO
        or any(r.fullmatch(x) for r in (LANG_TAG, SCRIPT_TAG, CENTURY_TAG, REGION_TAG))
    )


# The target schema's threshold args: `{"value": v}` under the role named here, for the type, and the setting
# it is read as (the form the runners were built on, still accepted; the gold lint refuses it).
_VALUE_ROLES = {
    "repeat": ("count", "expected_count"),
    "page_near_empty": ("max", "max_chars"),
    "max_tables": ("max", "max_tables"),
    "empty_cell_ratio": ("max", "max_empty_cell_ratio"),
    "min_alt_images": ("min", "min"),
    "layout_absent": ("kinds", "kinds"),
    "layout_kind": ("kind", "kind"),
    "heading_levels": ("depths", "depths"),
}
NO_BUDGET = frozenset({"format", "verbatim", "layout_kind", "no_excess_repeats", "no_invented_text"})


def _value(where: str, role: str, a: Any) -> Any:
    if not (isinstance(a, dict) and set(a) == {"value"}):
        raise ValueError(f"{where}: {role} is a threshold arg {{value}}, not {a!r:.80}")
    return a["value"]


def legacy(where: str, test_type: str, args: Any, settings: Any) -> tuple[str, Any, Any]:
    """A test written in the target schema as (test type, args, settings) of the form the runners read:
    `absent` and `blank_field` are `present`; a threshold arg `{value}` is a setting; a type with no budget
    has no `max_diffs`; `format`'s `marks` ({mark: true|false}) are its marks and absent lists;
    `table_cell`'s flag `edge` is `end`. A test already in that form is returned as it is."""
    if not (isinstance(args, dict) and isinstance(settings, dict)):
        return test_type, args, settings
    args, settings = dict(args), dict(settings)
    if test_type == "absent":
        if settings:
            raise ValueError(f"{where}: absent has no settings, not {sorted(settings)}")
        return "present", args, {"absent": True}
    if test_type == "blank_field":
        if settings:
            raise ValueError(f"{where}: blank_field has no settings, not {sorted(settings)}")
        if "label" not in args:
            raise ValueError(f"{where}: blank_field needs a label")
        args["content"] = args.pop("label")
        return "present", args, {"blank_after": True}
    if test_type == "format" and any(r in args for r in ("marks", "forbidden")):
        if "marks" in args:
            wanted = _value(where, "marks", args.pop("marks"))
            if isinstance(wanted, dict):  # the target form: {mark: true (on) | false (off)}
                if bad := [k for k, v in wanted.items() if not isinstance(v, bool)]:
                    raise ValueError(f"{where}: format's marks say true or false for each mark: {bad}")
                for key, flag in (("marks", True), ("absent", False)):
                    if kinds := [k for k, v in wanted.items() if v is flag]:
                        settings[key] = kinds
            else:  # a list, as the first target form wrote it
                settings["marks"] = wanted
        if "forbidden" in args:
            settings["absent"] = _value(where, "forbidden", args.pop("forbidden"))
    elif test_type in _VALUE_ROLES and _VALUE_ROLES[test_type][0] in args:
        role, key = _VALUE_ROLES[test_type]
        if settings:
            raise ValueError(f"{where}: {test_type} takes {role} as an arg, with no settings")
        settings[key] = _value(where, role, args.pop(role))
        if test_type == "repeat" and settings[key] == 0:
            raise ValueError(f"{where}: repeat's count is 1 or more; an absence is an absent test")
    if test_type in NO_BUDGET:
        args = {r: _budgeted(a) for r, a in args.items()}
    if test_type == "table_cell":
        args = {r: ({"end": True} if a == {"edge": True} else a) for r, a in args.items()}
    return test_type, args, settings


def _budgeted(a: Any) -> Any:
    """A text arg of a type with no budget, given the `max_diffs` 0 the runners read."""
    if isinstance(a, list):
        return [_budgeted(x) for x in a]
    if isinstance(a, dict) and "text" in a and "max_diffs" not in a:
        return {**a, "max_diffs": 0}
    return a


def _params(where: str, test_type: str, args: Any, settings: Any) -> Any:
    """The runner's parameters from a test's args and settings."""
    test_type, args, settings = legacy(where, test_type, args, settings)
    if isinstance(args, dict):
        # `equiv` is the test's own, no role (`chain/equiv.py`)
        args = {r: v for r, v in args.items() if r != equiv.FIELD}
    _check_roles(where, test_type, args, settings)
    return _build(where, test_type, args, settings)


def _check_roles(where: str, test_type: str, args: Any, settings: Any) -> None:
    """Whether args and settings are objects, and each role of the args is the test type's own, present when
    required, a list or one arg as it takes, and an arg of the kind its fields say (or a table_cell flag)."""
    if not isinstance(args, dict) or not isinstance(settings, dict):
        raise ValueError(f"{where}: args and settings must be objects")
    roles = ARG_ROLES[test_type]
    if unknown := [r for r in args if r not in roles]:
        raise ValueError(f"{where}: {test_type} has no role {unknown}; its roles: {list(roles)}")
    if missing := [r for r in REQUIRED[test_type] if r not in args]:
        raise ValueError(f"{where}: {test_type} needs args {missing}")
    for r, v in args.items():
        if (r in LISTS) != isinstance(v, list):
            raise ValueError(f"{where}: {r} takes {'a list of args' if r in LISTS else 'one arg'}")
        for a in v if isinstance(v, list) else [v]:
            if isinstance(a, dict) and "exact_case" in a:
                if "text" not in a and (kind := next((k for k in ("number", "latex") if k in a), None)):
                    raise ValueError(f"{where}: {r}: exact_case compares text only, not a {kind}")
                if "text" in a and not isinstance(a["exact_case"], bool):
                    raise ValueError(
                        f"{where}: {r}'s exact_case must be true or false, not {a['exact_case']!r:.80}"
                    )
                # Note: an explicit false is the default, so any text arg may say it; true is for the content
                # of a present or figure_text test only for now (figure_text takes what present takes).
                if (
                    "text" in a
                    and a["exact_case"]
                    and not (test_type in ("present", "figure_text") and r == "content")
                ):
                    raise ValueError(
                        f"{where}: exact_case: true is supported on the text content of a "
                        f"present or figure_text test only for now, not on {test_type}'s {r}"
                    )
            if _flag(a):
                if not (test_type == "table_cell" and r in SIDES):
                    raise ValueError(
                        f"{where}: {r}={a!r:.80}: {{empty: true}} and {{end: true}} are args of "
                        f"table_cell's {list(SIDES)} only"
                    )
                continue
            match _kind(where, r, a):
                case "text":
                    _diffs(where, r, a)
                case "latex":
                    _renders(where, r, a)


def _build(where: str, test_type: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """The test type's parameter tuple from args that `_check_roles` has passed; what its type adds is checked
    by its builder, and a TypeError from building it is a load error."""
    try:
        return _BUILDERS[test_type](where, args, settings)
    except TypeError as e:
        raise ValueError(f"{where}: {e}") from None


def _text(where: str, test_type: str, args: Mapping[str, Any], r: str) -> str:
    """The text of role `r`, which must be a text arg."""
    if (k := _kind(where, r, args[r])) != "text":
        raise ValueError(f"{where}: {test_type}'s {r} compares text only, not {k}")
    return args[r]["text"]


def _shared_diffs(where: str, args: Mapping[str, Any], rs: list[str]) -> int:
    """The one max_diffs the args of roles `rs` share."""
    ds = {a["max_diffs"] for r in rs for a in (args[r] if isinstance(args[r], list) else [args[r]])}
    if len(ds) != 1:
        raise ValueError(f"{where}: its args must share max_diffs, not {sorted(ds)}")
    return ds.pop()


def _present(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> text_claims.Present:
    if "absent" in settings:
        return _absent(where, args, settings)
    blank = _blank_after(where, args, settings)
    content = _arg(where, "content", args["content"])
    if not blank:
        return text_claims.Present(content)
    return text_claims.Present(
        content,
        True,
        _arg(where, "printed", args["printed"]) if "printed" in args else None,
        tuple(_arg(where, "stops", a) for a in args.get("stops", [])),
    )


def _order(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> text_claims.Order:
    _no(where, settings)
    b, a = (args[r]["max_diffs"] for r in ("before", "after"))
    return text_claims.Order(
        _text(where, "order", args, "before"), _text(where, "order", args, "after"), b, None if a == b else a
    )


def _repeat(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> repeat.Repeat:
    content = args["content"]
    if _kind(where, "content", content) == "latex":
        raise ValueError(f"{where}: repeat's content compares text or a number, not latex")
    if "number" in content and not (
        isinstance(content["number"], str) and numbers.number(content["number"]) is not None
    ):
        raise ValueError(f"{where}: repeat's number must read as one number, e.g. 1,240.00 or -4.8%")
    if "text" in content and content["max_diffs"] != 0:
        raise ValueError(f"{where}: repeat counts exact text: max_diffs must be 0")
    if set(settings) != {"expected_count"}:
        raise ValueError(
            f"{where}: repeat's settings are exactly {{expected_count}}, how many "
            f"times its content appears, not {sorted(settings)}"
        )
    return repeat.Repeat(_arg(where, "content", content), settings["expected_count"])


def _page_near_empty(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> empty_page.PageNearEmpty:
    if set(settings) != {"max_chars"}:
        raise ValueError(f"{where}: page_near_empty's settings are exactly {{max_chars}}")
    return empty_page.PageNearEmpty(settings["max_chars"])


def _no_excess_repeats(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> no_excess.NoExcessRepeats:
    _no(where, settings)
    c = args["content"]
    if not (isinstance(c, dict) and set(c) == {"text", "max_diffs"} and c["max_diffs"] == 0):
        raise ValueError(
            f"{where}: no_excess_repeats's content is the page's full text, a text "
            f"arg {{text, max_diffs: 0}} (no place, no exact_case; its words are "
            f"counted, not matched), not {c!r:.80}"
        )
    if not no_excess.words(c["text"]):
        raise ValueError(f"{where}: no_excess_repeats's content has no word to count")
    if m := no_excess.UNSEGMENTED.search(c["text"]):
        raise ValueError(
            f"{where}: no_excess_repeats's content holds {m[0]!r}, of a script "
            "written without spaces between words, which the test cannot count"
        )
    return no_excess.NoExcessRepeats(c["text"])


def _full_text(where: str, role: str, a: Any) -> str:
    """The text of a `no_invented_text` arg: a text arg {text, max_diffs: 0}, nothing else."""
    if not (isinstance(a, dict) and set(a) == {"text", "max_diffs"} and a["max_diffs"] == 0):
        raise ValueError(
            f"{where}: no_invented_text's {role} is a text arg {{text, max_diffs: 0}} (no "
            f"place, no exact_case; its letters are read, not matched), not {a!r:.80}"
        )
    return a["text"]


def _no_invented_text(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> no_invented.NoInventedText:
    """A no_invented_text test's parameters: no settings; `content` the page's full text, with at least one
    letter; `extra` a list (it may be empty) of strings the page prints that `content` may lack."""
    _no(where, settings)
    content = _full_text(where, "content", args["content"])
    if not no_invented.letters(content):
        raise ValueError(f"{where}: no_invented_text's content has no letter to read")
    extra = tuple(_full_text(where, "extra", a) for a in args.get("extra", []))
    return no_invented.NoInventedText(content, extra)


def _layout_kind(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> layout_format.LayoutKind:
    if set(settings) != {"kind"}:
        raise ValueError(f"{where}: layout_kind's settings are exactly {{kind}}")
    return layout_format.LayoutKind(_arg(where, "content", args["content"]), settings["kind"])


def _format(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> layout_format.Format:
    if not settings or set(settings) - {"marks", "absent"}:
        raise ValueError(
            f"{where}: format's settings are {{marks}} (what the span carries), {{absent}} (what it must "
            f"not carry) or both, lists of {markmap.KINDS}, not {sorted(settings)}"
        )
    for key, kinds in settings.items():
        if not (isinstance(kinds, list) and kinds and all(isinstance(k, str) for k in kinds)):
            raise ValueError(f"{where}: format's {key} is a non-empty list of marks, not {kinds!r:.80}")
    if bad := [r for r, a in args.items() if set(a) != {"text", "max_diffs"}]:
        raise ValueError(
            f"{where}: format's args are text and max_diffs only (no place, no exact_case): {bad}"
        )
    return layout_format.Format(
        *(_text(where, "format", args, r) if r in args else None for r in ("before", "span", "after")),
        _shared_diffs(where, args, [r for r in ARG_ROLES["format"] if r in args]),
        tuple(settings.get("marks", ())),
        tuple(settings.get("absent", ())),
    )


def _table_cell(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> table_cells.TableCell:
    _no(where, settings)
    for r in args:
        for a in args[r] if r in LISTS else [args[r]]:
            if "text" not in a and not _flag(a):
                raise ValueError(f"{where}: table_cell's {r} compares text only")
    shapes = {r: f for r in SIDES if r in args and (f := _flag(args[r]))}

    def text(r):
        return _text(where, "table_cell", args, r)

    return table_cells.TableCell(
        text("cell"),
        {r: text(r) for r in RELATIONS if r in args and r not in shapes},
        _shared_diffs(where, args, [r for r in args if r not in shapes]),
        tuple(_frozen([a["text"] for a in args.get("headings", [])])),
        text("section") if "section" in args else None,
        tuple(_frozen([a["text"] for a in args.get("row_groups", [])])),
        shapes,
    )


def _blank_after(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> bool:
    """Whether a present test is a `blank_after` test (its settings are exactly `{"blank_after": true}`),
    checking what it needs: a text label (exact match, case folded), and the optional roles `printed` and
    `stops` exact text of their own. A present test without the setting has no `printed` or `stops`."""
    if not settings:
        if extra := [r for r in ("printed", "stops") if r in args]:
            raise ValueError(f"{where}: present's {extra} are roles of {{blank_after: true}} only")
        return False
    if not (set(settings) == {"blank_after"} and settings["blank_after"] is True):
        raise ValueError(
            f'{where}: present\'s settings are {{}}, exactly {{"blank_after": true}} or '
            f'exactly {{"absent": true}}, not {dict(settings)!r:.80}'
        )
    given = [
        ("content", args["content"]),
        *[("printed", args[r]) for r in ("printed",) if r in args],
        *[("stops", a) for a in args.get("stops", [])],
    ]
    for r, a in given:
        if not (isinstance(a, dict) and set(a) == {"text", "max_diffs"}):
            raise ValueError(
                f"{where}: blank_after's {r} is a text arg {{text, max_diffs}} (no place, no "
                f"exact_case, no number or latex), not {a!r:.80}"
            )
        if a["max_diffs"] != 0:
            raise ValueError(
                f"{where}: blank_after's {r} is matched exactly: max_diffs must be 0, since a "
                "fuzzy match has no exact boundary"
            )
    stops = [fold.fold(a["text"]) for a in args.get("stops", [])]
    if fold.fold(args["content"]["text"]) in stops:
        raise ValueError(
            f"{where}: blank_after's stops must not include its own label {args['content']['text']!r:.80}"
        )
    if len(set(stops)) != len(stops):
        raise ValueError(f"{where}: blank_after's stops repeat a label")
    return True


def _verbatim(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> verbatim.Verbatim:
    """A verbatim test's parameters, checked: text args only, with no place and no exact_case; `start` and
    `end` matched exactly (max_diffs 0, as an anchor needs an exact boundary), with no hyphen after a letter
    (an output may join or split it and lose the anchor: `verbatim.WRAPS`), distinct, and neither found in
    the content, which would cut the region short or open another; no settings."""
    _no(where, settings)
    for r, a in args.items():
        if not (isinstance(a, dict) and set(a) == {"text", "max_diffs"}):
            raise ValueError(
                f"{where}: verbatim test's {r} is a text arg {{text, max_diffs}} (no place, no "
                f"exact_case, no number or latex), not {a!r:.80}"
            )
        if r != "content" and a["max_diffs"] != 0:
            raise ValueError(
                f"{where}: verbatim test's {r} is matched exactly: max_diffs must be 0, since a "
                "fuzzy match has no exact boundary"
            )
        from omni_parse_bench.reading.reader import wraps as _wraps

        if isinstance(a["text"], str) and _wraps.ANCHOR_WRAP in a["text"]:
            raise ValueError(f"{where}: verbatim test's {r} holds a NUL character, which a page never shows")
        if r != "content" and isinstance(a["text"], str) and _wraps.WRAPS.search(fold.fold(a["text"])):
            raise ValueError(
                f"{where}: verbatim test's {r} {a['text']!r:.80} holds a hyphen after a letter, "
                "which an output may join or split ('Self-aware' written 'Selfaware' or "
                "'Self aware' loses the anchor, so the test would fail on the layout, not the "
                "region); choose an anchor without one"
            )
    start, end = (args[r]["text"] if r in args else None for r in ("start", "end"))
    if start is not None and end is not None and fold.fold(start) == fold.fold(end):
        raise ValueError(f"{where}: verbatim test's start and end must differ, not both {start!r:.80}")
    content = args.get("content")
    for r, x in (("start", start), ("end", end)):
        if x is not None and content is not None and verbatim.anchor_spans(x, fold.fold(content["text"])):
            raise ValueError(
                f"{where}: verbatim test's content holds its {r} {x!r:.80}, which would cut the "
                "region there; choose another anchor"
            )
    return verbatim.Verbatim(
        start, end, content["text"] if content else None, content["max_diffs"] if content else 0
    )


def _absent(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> text_claims.Present:
    """A present test with `{"absent": true}`, checked: its settings are exactly that, its one role a text arg
    of at least `ABSENT_MIN_WORDS` words or `ABSENT_MIN_CHARS` folded characters (a specific reading; whether
    the page prints it is the author's check, `text_claims.absent_collisions`), with `max_diffs` at most
    `ABSENT_MAX_DIFFS_SHARE` of them;
    no place, no exact_case."""
    if not (set(settings) == {"absent"} and settings["absent"] is True):
        raise ValueError(
            f'{where}: present\'s settings are {{}}, exactly {{"blank_after": true}} or '
            f'exactly {{"absent": true}}, not {dict(settings)!r:.80}'
        )
    if extra := [r for r in ("printed", "stops") if r in args]:
        raise ValueError(f"{where}: present's {extra} are roles of {{blank_after: true}} only")
    c = args["content"]
    if not (isinstance(c, dict) and set(c) == {"text", "max_diffs"}):
        raise ValueError(
            f"{where}: an absent content is a text arg {{text, max_diffs}} (no place, no "
            f"exact_case, no number or latex), not {c!r:.80}"
        )
    n = len(fold.fold(c["text"])) if isinstance(c["text"], str) else 0
    if not text_claims.absent_floor_ok(c["text"]) and not text_claims.is_glyph(c["text"]):
        raise ValueError(
            f"{where}: an absent content must have at least {text_claims.ABSENT_MIN_WORDS} words or "
            f"{text_claims.ABSENT_MIN_CHARS} characters after folding (it has {n}), so that it names a "
            f"specific reading"
        )
    share = text_claims.ABSENT_MAX_DIFFS_SHARE
    if isinstance(c["max_diffs"], int) and c["max_diffs"] > (top := int(n * share)):
        raise ValueError(
            f"{where}: an absent content's max_diffs must be at most {top} (a quarter of its "
            f"{n} folded characters), not {c['max_diffs']}"
        )
    return text_claims.Present(_arg(where, "content", c), absent=True)


def _layout_absent(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> layout_format.LayoutAbsent:
    """A layout_absent test's parameters, checked (its args are none, as `ARG_ROLES` says): settings exactly
    `{"kinds": [...]}`, a list of distinct block labels other than `text`."""
    if set(settings) != {"kinds"}:
        raise ValueError(f"{where}: layout_absent's settings are exactly {{kinds}}, not {sorted(settings)}")
    kinds = settings["kinds"]
    if not (isinstance(kinds, list) and kinds and all(isinstance(k, str) for k in kinds)):
        raise ValueError(
            f"{where}: layout_absent's kinds is a non-empty list of block labels, not {kinds!r:.80}"
        )
    if unknown := [k for k in kinds if k not in views.LABELS]:
        raise ValueError(f"{where}: layout_absent's kinds {unknown} are not block labels {views.LABELS}")
    if len(set(kinds)) != len(kinds):
        raise ValueError(f"{where}: layout_absent's kinds repeat a label")
    if "text" in kinds:
        raise ValueError(
            f"{where}: layout_absent cannot forbid text (page_near_empty reads text, and a list "
            "or form block is text to layout_kind)"
        )
    return layout_format.LayoutAbsent(tuple(kinds))


def _exact_texts(where: str, test_type: str, args: Mapping[str, Any], roles: Iterable[str]) -> list[str]:
    """The texts of text args that must be exact (`max_diffs` 0, no place, no exact_case)."""
    out = []
    for r in roles:
        for a in args[r] if isinstance(args[r], list) else [args[r]]:
            if set(a) != {"text", "max_diffs"} or a["max_diffs"] != 0:
                raise ValueError(f"{where}: {test_type}'s {r} is text and max_diffs 0 only")
            out.append(a["text"])
    return out


def _int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _max_tables(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> table_shape.MaxTables:
    """A max_tables test's parameters, checked (its args are none): settings exactly `max_tables`, a whole
    number, 0 or more."""
    if set(settings) != {"max_tables"}:
        raise ValueError(f"{where}: max_tables' settings are exactly {{max_tables}}, not {sorted(settings)}")
    if not (_int(settings["max_tables"]) and settings["max_tables"] >= 0):
        raise ValueError(
            f"{where}: max_tables' max_tables is a whole number, 0 or more, "
            f"not {settings['max_tables']!r:.80}"
        )
    return table_shape.MaxTables(settings["max_tables"])


def _empty_cell_ratio(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> table_shape.EmptyCellRatio:
    """An empty_cell_ratio test's parameters, checked (its args are none): settings exactly
    `max_empty_cell_ratio`, a number from 0 up to, not including, 1."""
    if set(settings) != {"max_empty_cell_ratio"}:
        raise ValueError(
            f"{where}: empty_cell_ratio's settings are exactly {{max_empty_cell_ratio}}, not "
            f"{sorted(settings)}"
        )
    ratio = settings["max_empty_cell_ratio"]
    if not (isinstance(ratio, (int, float)) and not isinstance(ratio, bool) and 0 <= ratio < 1):
        raise ValueError(
            f"{where}: empty_cell_ratio's max_empty_cell_ratio is a number from 0 up to 1, not {ratio!r:.80}"
        )
    return table_shape.EmptyCellRatio(ratio + 0.0)


def _no_block_in_cell(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> table_shape.NoBlockInCell:
    """A no_block_in_cell test's parameters: no args and no settings."""
    _no(where, settings)
    return table_shape.NoBlockInCell()


def _list_markers(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> format_structure.ListMarkers:
    """A list_markers test's parameters: no settings; `items` two or more exact texts, each without its
    marker, in reading order."""
    _no(where, settings)
    items = _exact_texts(where, "list_markers", args, ["items"])
    if len(items) < 2:
        raise ValueError(f"{where}: list_markers' items are two or more, the texts of a list's items")
    return format_structure.ListMarkers(tuple(items))


def _heading_levels(
    where: str, args: Mapping[str, Any], settings: Mapping[str, Any]
) -> headings.HeadingLevels:
    """A heading_levels test's parameters: `headings` two or more exact texts; settings exactly `depths`, one
    whole number per heading, 0 or more, the distinct values 0, 1, 2 ... with none left out."""
    texts = _exact_texts(where, "heading_levels", args, ["headings"])
    if len(texts) < 2:
        raise ValueError(f"{where}: heading_levels' headings are two or more texts")
    folded_headings = ["".join(fold.fold(x).split()) for x in texts]
    if len(set(folded_headings)) < len(texts) or not all(folded_headings):
        raise ValueError(f"{where}: heading_levels' headings are distinct texts with a letter or digit")
    if set(settings) != {"depths"}:
        raise ValueError(f"{where}: heading_levels' settings are exactly {{depths}}, not {sorted(settings)}")
    d = settings["depths"]
    if not (
        isinstance(d, list)
        and len(d) == len(texts)
        and all(_int(x) and x >= 0 for x in d)
        and set(d) == set(range(max(d) + 1))
    ):
        raise ValueError(
            f"{where}: heading_levels' depths are one whole number per heading, counted from 0 "
            f"with none left out (0 is the highest), not {d!r:.80}"
        )
    return headings.HeadingLevels(tuple(texts), tuple(d))


def _figure_text(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> figure.FigureText:
    """A figure_text test's parameters: no settings; `content` is any content a present test takes (a text
    with its `exact_case`, a number, latex), built and checked by `_present`."""
    _no(where, settings)
    return figure.FigureText(_present(where, args, {}).content)


def _min_alt_images(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> figure.MinAltImages:
    """A min_alt_images test's parameters (its args are none): settings exactly `min`, a whole number, 1 or
    more."""
    if set(settings) != {"min"}:
        raise ValueError(f"{where}: min_alt_images' settings are exactly {{min}}, not {sorted(settings)}")
    if not (_int(settings["min"]) and settings["min"] >= 1):
        raise ValueError(
            f"{where}: min_alt_images' min is a whole number, 1 or more, not {settings['min']!r:.80}"
        )
    return figure.MinAltImages(settings["min"])


_BUILDERS = {
    "figure_text": _figure_text,
    "min_alt_images": _min_alt_images,
    "max_tables": _max_tables,
    "empty_cell_ratio": _empty_cell_ratio,
    "no_block_in_cell": _no_block_in_cell,
    "list_markers": _list_markers,
    "heading_levels": _heading_levels,
    "present": _present,
    "order": _order,
    "repeat": _repeat,
    "page_near_empty": _page_near_empty,
    "verbatim": _verbatim,
    "no_excess_repeats": _no_excess_repeats,
    "no_invented_text": _no_invented_text,
    "layout_kind": _layout_kind,
    "layout_absent": _layout_absent,
    "format": _format,
    "table_cell": _table_cell,
}


def arg_kinds(test_type: str, args: Mapping[str, Any]) -> tuple[str, ...]:
    """The kinds (text, number, latex) of the args a test compares, each once, in `KINDS` order. A
    `layout_kind` test's text only labels its place and is never compared, so it has none. `args` is read
    as the gold states it; anything that isn't an arg is skipped, not refused (`parse` checks them)."""
    if test_type == "layout_kind":
        return ()
    found: set[str] = set()
    for a in args.values():
        for x in a if isinstance(a, list) else [a]:
            for k, fs in KINDS.items():
                if isinstance(x, dict) and set(fs) <= set(x) <= {*fs, *OPTIONAL.get(k, ())}:
                    found.add(k)
    return tuple(k for k in KINDS if k in found)


def _arg(where: str, role: str, a: Any) -> text_claims.Arg:
    """An arg as the runner's content: its kind is its key, never guessed from its value."""
    match _kind(where, role, a):
        case "text":
            if not isinstance(exact := a.get("exact_case", False), bool):
                raise ValueError(f"{where}: {role}'s exact_case must be true or false, not {exact!r:.80}")
            if exact and not fold.has_cased_letter(str(a["text"])):
                # Note: nothing in it has a case, so the flag would do nothing, and a test that says it checks
                # case should check it.
                raise ValueError(
                    f"{where}: {role}'s exact_case needs a text with a cased letter, "
                    f"and {a['text']!r:.80} has none"
                )
            if exact and a["max_diffs"] != 0:
                # Note: a case flip costs one edit, so any budget would let the wrong case pass.
                raise ValueError(
                    f"{where}: {role}'s exact_case and max_diffs {a['max_diffs']!r} exclude each other: "
                    f"a changed letter case costs one edit, so a budget would let the wrong case pass. "
                    f"Set max_diffs to 0, or drop exact_case"
                )
            return text_claims.Text(a["text"], a["max_diffs"], _place(where, role, a.get("place", [])), exact)
        case "number":
            return text_claims.Number(a["number"])
        case _:
            return text_claims.Latex(a["latex"])


def _flag(a: Any) -> str | None:
    """`empty` or `end` when `a` is exactly `{"empty": true}` or `{"end": true}`, else None. A dict that
    uses the name any other way (false, extra fields) is no flag, and `_kind` refuses it."""
    if isinstance(a, dict) and len(a) == 1 and (k := next(iter(a))) in FLAGS and a[k] is True:
        return k
    return None


def _kind(where: str, role: str, a: Any) -> str:
    """The kind of an arg (text, number or latex), checking it has that kind's fields and no others."""
    k = next(
        (
            k
            for k, fs in KINDS.items()
            if isinstance(a, dict) and set(fs) <= set(a) <= {*fs, *OPTIONAL.get(k, ())}
        ),
        None,
    )
    if k is None:
        raise ValueError(
            f"{where}: {role}={a!r:.80} isn't an arg: the fields "
            f"{{text, max_diffs[, place][, exact_case]}}, {{number}} or {{latex}}"
        )
    return k


_ASCII_ALNUM = re.compile(r"[A-Za-z0-9]")
_LINE_SPLIT = re.compile(f"[\n{views.BREAK}]")
_LETTER_OR_DIGIT_CATS = frozenset(("Lu", "Ll", "Lt", "Lo", "Nd"))
# Default_Ignorable_Code_Point chars in Lo (Hangul fillers) excluded defensively from the fast path
_DEFAULT_IGNORABLE_LO = frozenset("\u115f\u1160\u3164\uffa0")


def _has_nonzero_cost(text: str) -> bool:
    """Fast sufficient check that `len(normalize.fold(text)) >= 1` and `chain.claim_cost(text)` is
    None or >= 1 (never 0). A line without `$` or `\\` (no math span or TeX command) that holds any
    non-Default_Ignorable letter or decimal digit (Unicode Lu/Ll/Lt/Lo/Nd) always yields at least one
    non-free or exact cell."""
    for line in _LINE_SPLIT.split(text):
        if "$" in line or "\\" in line:
            continue
        if _ASCII_ALNUM.search(line):
            return True
        if any(
            ch not in _DEFAULT_IGNORABLE_LO and unicodedata.category(ch) in _LETTER_OR_DIGIT_CATS
            for ch in line
        ):
            return True
    return False


def _diffs(where: str, role: str, a: Mapping[str, Any]) -> None:
    """A text arg's max_diffs: a whole number of edits, below the chain's cost of deleting the whole claim."""
    text, d = a["text"], a["max_diffs"]
    if (
        isinstance(text, str)
        and isinstance(d, int)
        and not isinstance(d, bool)
        and d == 0
        and _has_nonzero_cost(text)
    ):
        return
    if not isinstance(text, str):
        raise ValueError(
            f"{where}: {role}'s text must be a string with something left after folding, not {text!r:.80}"
        )
    cost = chain.claim_cost(text)
    if cost == 0:
        raise ValueError(
            f"{where}: {role}'s text must be a string with something left after folding, not {text!r:.80}"
        )
    if not (isinstance(d, int) and not isinstance(d, bool) and d >= 0):
        raise ValueError(f"{where}: {role}'s max_diffs must be a non-negative whole number, not {d!r}")
    if cost is not None and d >= cost:
        # Note: N4a: at `cost` edits the claim is deleted whole and any output passes.
        raise ValueError(
            f"{where}: {role}'s max_diffs {d} reaches the cost of deleting the whole claim "
            f"({cost} edits): any output would pass"
        )


def _renders(where: str, role: str, a: Mapping[str, Any]) -> None:
    """A latex arg's equation: KaTeX renders it to at least one symbol."""
    tex = a["latex"]
    if not (isinstance(tex, str) and tex.strip()):
        raise ValueError(f"{where}: {role}'s latex must be a non-empty string, not {tex!r:.80}")
    # Note: a test whose LaTeX doesn't render fails on every output, and one rendering to no symbol
    # ("\\quad") passes on every output (`equations.appears`).
    if (got := equations.symbols(tex, True)) is None:
        raise ValueError(f"{where}: {role}'s latex {tex!r:.80} doesn't render in KaTeX; fix its LaTeX")
    if not got:
        raise ValueError(
            f"{where}: {role}'s latex {tex!r:.80} renders to nothing (only spacing or "
            "invisible marks); give it the equation's symbols or remove the test"
        )


def _place(where: str, role: str, place: Any) -> tuple[tuple[float, float, float, float], ...]:
    """An arg's place: a box `[x0, y0, x1, y1]` per line, fractions of the page as displayed."""
    if not isinstance(place, list) or not all(
        isinstance(b, list)
        and len(b) == 4
        and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b)
        and b[0] < b[2]
        and b[1] < b[3]
        for b in place
    ):
        raise ValueError(
            f"{where}: {role}'s place must be a list of [x0, y0, x1, y1] boxes from 0 to 1, not {place!r:.80}"
        )
    return tuple(tuple(x + 0.0 for x in b) for b in place)


def _no(where: str, settings: Mapping[str, Any]) -> None:
    if settings:
        raise ValueError(f"{where}: no settings expected, got {sorted(settings)}")


@functools.cache
def _hints(Params: type) -> dict[str, Any]:
    return typing.get_type_hints(Params)  # each parameter type resolves its names in its own module


def _typed(v: Any, hint: Any) -> bool:
    """Whether `v` fits `hint`; strings must also be non-empty."""
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Literal:
        return v in args
    if origin in (typing.Union, types.UnionType):
        return any(_typed(v, a) for a in args)
    if origin is tuple:
        if not isinstance(v, tuple):
            return False
        if len(args) == 2 and args[1] is Ellipsis:
            return all(_typed(x, args[0]) for x in v)
        return len(v) == len(args) and all(_typed(x, a) for x, a in zip(v, args, strict=True))
    if origin is dict:
        return isinstance(v, dict) and all(_typed(k, args[0]) and _typed(x, args[1]) for k, x in v.items())
    if hint is type(None):
        return v is None
    if isinstance(hint, type) and issubclass(hint, tuple) and hasattr(hint, "_fields"):
        return isinstance(v, hint) and all(_typed(getattr(v, f), h) for f, h in _hints(hint).items())
    if hint is float:
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if hint is int:
        return isinstance(v, int) and not isinstance(v, bool)
    if hint is str:
        return isinstance(v, str) and bool(v.strip())
    return isinstance(v, hint)


def _frozen(v: Any) -> Any:
    """JSON lists as tuples, so a runner can't change its parameters."""
    if isinstance(v, list):
        return tuple(_frozen(x) for x in v)
    return v


def order_lint(tests: Iterable[Test], reference: str | None = None) -> list[tuple[str, str]]:
    """The `order` tests that may pass on unrelated copies, as (test id, why): `before` and `after` the same
    text or one inside the other, or either found more than once in `reference`, the transcription the test
    was written from, when one is given. A flagged test is rewritten to unique spans through the gold process;
    the scorer still reads it as exists-over-copies, and says when a pass used a copy other than the first."""
    from omni_parse_bench import chain

    found: list[tuple[str, str]] = []
    for t in tests:
        if t.test_type != "order":
            continue
        a, b = (fold.fold(t.args[r]["text"]) for r in ("before", "after"))
        if a == b:
            found.append((t.id, "before and after are the same text"))
        elif a in b or b in a:
            found.append((t.id, "before and after: one is inside the other"))
        if reference is not None:
            ref = chain.tokens_of_gold(reference)
            for role in ("before", "after"):
                n = len(chain.windows(chain.tokens_of_gold(t.args[role]["text"]), ref, chain.WORDS, 0))
                if n > 1:
                    found.append((t.id, f"{role} is found {n} times in the reference text"))
    return found
