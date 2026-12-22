"""The gold: a page's tests, read from its gold file and checked (`read`). The scorer's `gold(page)` is
built on it."""

import collections
import functools
import json
import types
import typing
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from omni_parse_bench import chain, vocab
from omni_parse_bench.chain import equiv
from omni_parse_bench.math import katexread
from omni_parse_bench.reading import classes, reader, views
from omni_parse_bench.scorers.unit_tests import ops

from . import (
    empty_page,
    figure,
    format_marks,
    headings,
    layout,
    list_markers,
    no_excess,
    no_invented,
    repeat,
    runners,
    schema,
    table_cells,
    table_shape,
    text_claims,
)

ABSENT_MIN_WORDS = schema.ABSENT_MIN_WORDS
ABSENT_MIN_CHARS = schema.ABSENT_MIN_CHARS
ABSENT_MAX_DIFFS_SHARE = schema.ABSENT_MAX_DIFFS_SHARE

FIELDS = ("id", "test_type", "output_type", "derivation", "tags", "args", "settings")
KINDS = {"text": ("text", "max_diffs"), "number": ("number",), "latex": ("latex",)}
OPTIONAL = {"text": ("place", "exact_case")}  # fields an arg of that kind may have
SIDES = ("up", "down", "left", "right")  # the roles that also take {"empty": true} or {"edge": true}
FLAGS = ("empty", "edge")
_VALUE_ROLES = frozenset({"count", "max", "kinds", "kind", "depths", "marks", "cols", "rows"})
NO_BUDGET = frozenset({"format", "layout_kind", "no_excess_repeats", "no_invented_text"})
ARG_ROLES = schema.roles()  # the table of the contract (schema.py)

LISTS = frozenset({"headings", "row_groups", "stops", "items", "extra", "anchors"})  # list-valued roles
REQUIRED = schema.required()

_MIN_ITEMS = 2
_MIN_HEADINGS = 2
_MIN_ANCHORS = 2
_RANGE_LEN = 2
_BOX_LEN = 4
_BOX_X1 = 2
_BOX_Y1 = 3

# Params cache keyed by identity of `args` and `settings`.
_PARAMS: dict[tuple, tuple] = {}
_PARAMS_MAX = 200_000


class Test(NamedTuple):
    """A test says what structure it checks (`test_type`), in which output (`output_type`), on what content
    (`args`), with what else its runner needs (`settings`); how its claim was established (`derivation`);
    and what its content is (`tags`, which grading never reads):

        {"id": "sample_t0_head_17_2", "test_type": "table_cell", "output_type": "html",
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
    def distinct(self) -> frozenset[str]:
        """The test's own exact-kept characters (`args.distinct`), or empty; `test` has checked them."""
        return equiv.distinct_of(self.args.get(equiv.DISTINCT_FIELD))

    @property
    def params(self) -> tuple:
        """The test type's parameter NamedTuple (`runners.TYPES`), what its runner reads, made from `args` and
        `settings`; `parse` has checked they make one."""
        key = (self.page_id, self.id, self.test_type, _frozen(self.args), _frozen(self.settings))
        held = _PARAMS.get(key)
        if held is not None:
            return held
        params = _params(f"page {self.page_id}, test {self.id}", self.test_type, self.args, self.settings)
        if len(_PARAMS) >= _PARAMS_MAX:
            _PARAMS.clear()
        _PARAMS[key] = params
        return params


def read(path: str | Path) -> tuple[Test, ...]:
    """One gold file's tests; its name is the page's id.

    tests = read("dataset/gold/<page_id>.json")   # one page's tests
    tests[0].test_type          # "present"
    tests[0].params             # schema.Present(content=schema.Text(text="...", max_diffs=1))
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
    test_type, args, settings = older_form(t["test_type"], t["args"], t["settings"])
    t = {**t, "test_type": test_type, "args": args, "settings": settings}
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
            "a century tag (c and two digits, 15 to 21) "
            "or a country (ISO 3166-1 alpha-2, upper case, e.g. FR)"
        )
    params = _params(where, test_type, t["args"], t["settings"])
    key = (page_id, t["id"], test_type, _frozen(t["args"]), _frozen(t["settings"]))
    if len(_PARAMS) >= _PARAMS_MAX:
        _PARAMS.clear()
    _PARAMS[key] = params
    for name, hint in _hints(type(params)).items():
        if not _typed(getattr(params, name), hint):
            raise ValueError(f"{where}: {name}={getattr(params, name)!r:.80} isn't a {hint}")
    if test_type in runners.VALID and not (rule := runners.VALID[test_type])[0](params):
        raise ValueError(f"{where}: {rule[1]}")
    # the declaration of the test's own equivalence, checked against the test
    equiv.load(where, test_type, t["args"], t["settings"])
    equiv.load_distinct(where, test_type, t["args"], t["settings"])
    return Test(
        t["id"], page_id, test_type, output_type, t["derivation"], tuple(t["tags"]), t["args"], t["settings"]
    )


# The older form of a test (the published v1.0 dataset writes it): what is now an arg, as a setting.
_OLDER_SETTINGS = {
    "expected_count": "count",
    "kind": "kind",
    "kinds": "kinds",
    "depths": "depths",
    "cols": "cols",
    "rows": "rows",
    "max_tables": "max",
    "max_empty_cell_ratio": "max",
    "max_chars": "max",
}


def older_form(test_type: Any, args: Any, settings: Any) -> tuple[Any, Any, Any]:
    """A test written in the older form, as (test type, args, settings) of the one form the loader checks:
    `present` with `absent` or `blank_after` is the `absent` or `blank_field` type; a threshold, kind, count
    or depths setting is an arg `{"value": v}`; a type with no budget
    drops a `max_diffs` of 0; `table_cell`'s flag `end` is `edge`. A test in the one form is as it is."""
    if not (isinstance(args, dict) and isinstance(settings, dict)):
        return test_type, args, settings
    args, settings = dict(args), dict(settings)
    if test_type == "present" and settings.get("absent") is True:
        test_type = "absent"
        del settings["absent"]
    elif test_type == "present" and settings.get("blank_after") is True:
        test_type, args["label"] = "blank_field", args.pop("content", None)
        del settings["blank_after"]
    for key, role in _OLDER_SETTINGS.items():
        if key in settings and role in ARG_ROLES.get(test_type, ()) and role not in args:
            args[role] = {"value": settings.pop(key)}
    if test_type in NO_BUDGET:
        args = {r: _without_zero_budget(a) for r, a in args.items()}
    if test_type == "table_cell":
        args = {r: ({"edge": True} if a == {"end": True} else a) for r, a in args.items()}
    return test_type, args, settings


def _without_zero_budget(a: Any) -> Any:
    if isinstance(a, list):
        return [_without_zero_budget(x) for x in a]
    if isinstance(a, dict) and a.get("max_diffs") == 0:
        return {k: v for k, v in a.items() if k != "max_diffs"}
    return a


def _tag(x: str) -> bool:
    """A vocabulary tag, a language code, a script code, a century or a country code."""
    return x in vocab.ROLES or x in vocab.YES_NO or schema.is_content_tag(x)


def _value(where: str, role: str, a: Any) -> Any:
    if not (isinstance(a, dict) and set(a) == {"value"}):
        raise ValueError(f"{where}: {role} is a threshold arg {{value}}, not {a!r:.80}")
    return a["value"]


def _params(where: str, test_type: str, args: Any, settings: Any) -> Any:
    """The runner's parameters from a test's args and settings."""
    if isinstance(args, dict):
        # `equiv` and `distinct` are the test's own, no role (`chain/equiv.py`)
        args = {r: v for r, v in args.items() if r not in (equiv.FIELD, equiv.DISTINCT_FIELD)}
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
    no_budget = test_type in NO_BUDGET
    for r, v in args.items():
        if r in _VALUE_ROLES:
            _value(where, r, v)
            continue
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
                # Explicit false is default on any text arg; true is for present/figure_text content.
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
                        f"{where}: {r}={a!r:.80}: {{empty: true}} and {{edge: true}} are args of "
                        f"table_cell's {list(SIDES)} only"
                    )
                continue
            if no_budget and isinstance(a, dict) and "text" in a:
                if "max_diffs" in a:
                    raise ValueError(f"{where}: {test_type} has no budget: leave max_diffs out")
                a = {**a, "max_diffs": 0}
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


def _number_as_text(where: str, number: Any, label: str = "a number") -> Any:
    """Validate a number string via `reader.number_claim` and return it as an exact `Text` claim."""
    if not isinstance(number, str) or reader.number_claim(number) is None:
        raise ValueError(f"{where}: {label} must read as one number, e.g. 1,240.00 or -4.8%")
    return schema.Text(number, 0)


def _present(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    content = _arg(where, "content", args["content"])
    if isinstance(content, schema.Number):
        content = _number_as_text(where, content.number)
    return schema.Present(content)


def _order(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    b, a = (args[r]["max_diffs"] for r in ("before", "after"))
    return text_claims.Order(
        _text(where, "order", args, "before"), _text(where, "order", args, "after"), b, None if a == b else a
    )


def _repeat(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    content = args["content"]
    if _kind(where, "content", content) == "latex":
        raise ValueError(f"{where}: repeat's content compares text or a number, not latex")
    count = _value(where, "count", args["count"])
    if not (_int(count) and count >= 0):
        raise ValueError(f"{where}: repeat's count is a whole number from 0, not {count!r}")
    claim = _arg(where, "content", content)
    if isinstance(claim, schema.Number):
        claim = _number_as_text(where, claim.number, "repeat's number")
    if claim.max_diffs > 0:
        # a count is defined at no edits; with a budget only existence and non-existence are (law: count)
        raise ValueError(f"{where}: counting is forbidden with max_diffs {claim.max_diffs}: repeat takes 0")
    return repeat.Repeat(claim, count)


def _page_near_empty(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> Any:
    _no(where, settings)
    return empty_page.PageNearEmpty(_value(where, "max", args["max"]))


def _no_excess_repeats(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> Any:
    """A no_excess_repeats test's parameters: `content` the page's full text; the setting `min_run` (a whole
    number, 1 or more, `schema.DEFAULTS['no_excess_repeats']['min_run']` when absent): the length, in
    content cells, of a run written twice that is a repeat."""
    if not set(settings) <= {"min_run"}:
        raise ValueError(f"{where}: no_excess_repeats's only setting is min_run, not {sorted(settings)}")
    min_run = settings.get("min_run", schema.DEFAULTS["no_excess_repeats"]["min_run"])
    if not (_int(min_run) and min_run >= 1):
        raise ValueError(
            f"{where}: no_excess_repeats's min_run is a whole number, 1 or more, not {min_run!r:.80}"
        )
    c = args["content"]
    if not (isinstance(c, dict) and set(c) == {"text"}):
        raise ValueError(
            f"{where}: no_excess_repeats's content is the page's full text, a text "
            f"arg {{text}} (no place, no exact_case, no max_diffs), not {c!r:.80}"
        )
    txt = c["text"]
    if not ops.cell_keys(ops.tokens_of_gold(txt), gold=True, word_level=True):
        raise ValueError(f"{where}: no_excess_repeats's content has no word to count")
    if ch := next(
        (ch for ch in dict.fromkeys(c["text"]) if classes.script_class(ch) != classes.SPACED),
        None,
    ):
        raise ValueError(
            f"{where}: no_excess_repeats's content holds {ch!r}, of a script "
            "written without spaces between words, which the test cannot count"
        )
    return no_excess.NoExcessRepeats(c["text"], min_run)


def _full_text(where: str, role: str, a: Any) -> str:
    """The text of a `no_invented_text` arg: a text arg {text}, nothing else."""
    if not (isinstance(a, dict) and set(a) == {"text"}):
        raise ValueError(
            f"{where}: no_invented_text's {role} is a text arg {{text}} (no "
            f"place, no exact_case, no max_diffs), not {a!r:.80}"
        )
    return a["text"]


def _no_invented_text(
    where: str,
    args: Mapping[str, Any],
    settings: Mapping[str, Any],
) -> Any:
    """A no_invented_text test's parameters: the settings `scope` (`text`, the default, or `table`) and the
    three numbers of the law (`docs/scoring/no_invented_text.md`), `run`, `min_span` and `edit_rate` (whole
    numbers, 1 or more, defaulting to `schema.DEFAULTS["no_invented_text"]`); `content` the page's full text,
    with at least one letter or digit; `extra` a list (it may be empty) of strings the page prints that
    `content` may lack."""
    names = {"scope", "run", "min_span", "edit_rate"}
    if not set(settings) <= names:
        raise ValueError(
            f"{where}: no_invented_text's settings are scope, run, min_span and edit_rate, "
            f"not {sorted(settings)}"
        )
    scope = settings.get("scope", "text")
    if scope not in ops.SCOPES:
        raise ValueError(f"{where}: no_invented_text's scope is one of {list(ops.SCOPES)}, not {scope!r:.80}")
    numbers = {}
    for name, default in (
        ("run", schema.DEFAULTS["no_invented_text"]["run"]),
        ("min_span", schema.DEFAULTS["no_invented_text"]["min_span"]),
        ("edit_rate", schema.DEFAULTS["no_invented_text"]["edit_rate"]),
    ):
        value = settings.get(name, default)
        if not (_int(value) and value >= 1):
            raise ValueError(
                f"{where}: no_invented_text's {name} is a whole number, 1 or more, not {value!r:.80}"
            )
        numbers[name] = value
    content = _full_text(where, "content", args["content"])
    if not classes.content_cells(content):
        raise ValueError(f"{where}: no_invented_text's content has no letter or digit to read")
    extra = tuple(_full_text(where, "extra", a) for a in args.get("extra", []))
    if numbers["min_span"] > numbers["run"]:
        raise ValueError(
            f"{where}: no_invented_text's min_span ({numbers['min_span']}) "
            f"is at most its run ({numbers['run']})"
        )
    return no_invented.NoInventedText(content, extra, scope=scope, **numbers)


def _layout_kind(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    content = {**args["content"], "max_diffs": 0}
    return layout.LayoutKind(_arg(where, "content", content), _value(where, "kind", args["kind"]))


def _format(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    wanted = _value(where, "marks", args["marks"])
    if not (isinstance(wanted, dict) and wanted):
        raise ValueError(f"{where}: format's marks is a non-empty dict {{mark: true|false}}")
    if bad := [k for k, v in wanted.items() if not isinstance(k, str) or not isinstance(v, bool)]:
        raise ValueError(f"{where}: format's marks say true or false for each mark: {bad}")
    text_roles = ("before", "span", "after")
    if bad := [r for r in text_roles if r in args and set(args[r]) != {"text"}]:
        raise ValueError(f"{where}: format's text args take text only (no place, no exact_case): {bad}")
    marks = tuple(k for k, v in wanted.items() if v is True)
    absent = tuple(k for k, v in wanted.items() if v is False)
    return format_marks.Format(
        *(args[r]["text"] if r in args else None for r in text_roles),
        0,
        marks,
        absent,
    )


def _table_cell(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    _no(where, settings)
    for r in args:
        for a in args[r] if r in LISTS else [args[r]]:
            if "text" not in a and not _flag(a):
                raise ValueError(f"{where}: table_cell's {r} compares text only")
    shapes = {r: ("end" if f == "edge" else f) for r in SIDES if r in args and (f := _flag(args[r]))}

    def text(r):
        return _text(where, "table_cell", args, r)

    return table_cells.TableCell(
        text("cell"),
        {r: text(r) for r in schema.RELATIONS if r in args and r not in shapes},
        _shared_diffs(where, args, [r for r in args if r not in shapes]),
        tuple(_frozen([a["text"] for a in args.get("headings", [])])),
        text("section") if "section" in args else None,
        tuple(_frozen([a["text"] for a in args.get("row_groups", [])])),
        shapes,
    )


def _blank_field(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A `blank_field` test: `label` (required), optional `printed` and `stops`, all exact text args
    (`max_diffs: 0`), with no settings (`docs/scoring/present-text.md`)."""
    _no(where, settings)
    given = [
        ("label", args["label"]),
        *[("printed", args[r]) for r in ("printed",) if r in args],
        *[("stops", a) for a in args.get("stops", [])],
    ]
    for r, a in given:
        if not (isinstance(a, dict) and set(a) == {"text", "max_diffs"}):
            raise ValueError(
                f"{where}: blank_field's {r} is a text arg {{text, max_diffs}} (no place, no "
                f"exact_case, no number or latex), not {a!r:.80}"
            )
        if a["max_diffs"] != 0:
            raise ValueError(
                f"{where}: blank_field's {r} is matched exactly: max_diffs must be 0, since a "
                "fuzzy match has no exact boundary"
            )
    stops = [ops.gold_cells_text(a["text"]) for a in args.get("stops", [])]
    if ops.gold_cells_text(args["label"]["text"]) in stops:
        raise ValueError(
            f"{where}: blank_field's stops must not include its own label {args['label']['text']!r:.80}"
        )
    if len(set(stops)) != len(stops):
        raise ValueError(f"{where}: blank_field's stops repeat a label")
    return schema.BlankField(
        _arg(where, "label", args["label"]),
        _arg(where, "printed", args["printed"]) if "printed" in args else None,
        tuple(_arg(where, "stops", a) for a in args.get("stops", [])),
    )


def absent_floor_met(text: str) -> bool:
    """Whether `text` meets the length floor for an `absent` claim (word/char floor or symbol glyph)."""
    return ops.absent_floor_ok(text) or ops.is_glyph(text)


def _absent(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """An `absent` test: `content` (text arg of at least `ABSENT_MIN_WORDS` words or `ABSENT_MIN_CHARS`
    folded cells, `max_diffs` at most `ABSENT_MAX_DIFFS_SHARE` of them), with no settings
    (`docs/scoring/present-absent.md`)."""
    _no(where, settings)
    c = args["content"]
    if not (isinstance(c, dict) and set(c) == {"text", "max_diffs"}):
        raise ValueError(
            f"{where}: an absent content is a text arg {{text, max_diffs}} (no place, no "
            f"exact_case, no number or latex), not {c!r:.80}"
        )
    n = ops.absent_cell_count(c["text"])
    if not absent_floor_met(c["text"]):
        raise ValueError(
            f"{where}: an absent content must have at least {schema.ABSENT_MIN_WORDS} words or "
            f"{schema.ABSENT_MIN_CHARS} cells after folding (it has {n}), so that it names a "
            f"specific reading"
        )
    share = ABSENT_MAX_DIFFS_SHARE
    if isinstance(c["max_diffs"], int) and c["max_diffs"] > (top := int(n * share)):
        raise ValueError(
            f"{where}: an absent content's max_diffs must be at most {top} (a quarter of its "
            f"{n} folded cells), not {c['max_diffs']}"
        )
    return schema.Absent(_arg(where, "content", c))


def _layout_absent(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A layout_absent test's parameters: `kinds: {"value": [...]}` (distinct block labels other than
    `text`), with no settings."""
    _no(where, settings)
    kinds = _value(where, "kinds", args["kinds"])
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
    return layout.LayoutAbsent(tuple(kinds))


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


def _max_tables(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A max_tables test's parameters: `max: {"value": n}` (whole number, 0 or more), no settings."""
    _no(where, settings)
    n = _value(where, "max", args["max"])
    if not (_int(n) and n >= 0):
        raise ValueError(f"{where}: max_tables' max is a whole number, 0 or more, not {n!r:.80}")
    return table_shape.MaxTables(n)


def _empty_cell_ratio(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """An empty_cell_ratio test's parameters: `max: {"value": ratio}` in `[0, 1)`, optional `min_cells`
    setting (1 or more, defaulting to `schema.DEFAULTS["empty_cell_ratio"]["min_cells"]`)."""
    if not set(settings) <= {"min_cells"}:
        raise ValueError(f"{where}: empty_cell_ratio's only setting is min_cells, not {sorted(settings)}")
    min_cells = settings.get("min_cells", schema.DEFAULTS["empty_cell_ratio"]["min_cells"])
    if not (_int(min_cells) and min_cells >= 1):
        raise ValueError(
            f"{where}: empty_cell_ratio's min_cells is a whole number, 1 or more, not {min_cells!r:.80}"
        )
    ratio = _value(where, "max", args["max"])
    if not (isinstance(ratio, (int, float)) and not isinstance(ratio, bool) and 0 <= ratio < 1):
        raise ValueError(f"{where}: empty_cell_ratio's max is a number from 0 up to 1, not {ratio!r:.80}")
    return table_shape.EmptyCellRatio(ratio + 0.0, min_cells)


def _empty_builder(cls: type):
    """Builder for a test type with no args and no settings."""
    return lambda where, args, settings: (_no(where, settings), cls())[1]


def _list_markers(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A list_markers test's parameters: no settings; `items` two or more exact texts, each without its
    marker, in reading order."""
    _no(where, settings)
    items = _exact_texts(where, "list_markers", args, ["items"])
    if len(items) < _MIN_ITEMS:
        raise ValueError(f"{where}: list_markers' items are two or more, the texts of a list's items")
    return list_markers.ListMarkers(tuple(items))


def _heading_levels(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A heading_levels test's parameters: `headings` two or more exact texts, `depths: {"value": [...]}`
    (0, 1, 2 ... with none left out), no settings."""
    _no(where, settings)
    texts = _exact_texts(where, "heading_levels", args, ["headings"])
    if len(texts) < _MIN_HEADINGS:
        raise ValueError(f"{where}: heading_levels' headings are two or more texts")
    folded_headings = ["".join(c for c in ops.gold_cells_text(x) if not classes.is_blank(c)) for x in texts]
    if len(set(folded_headings)) < len(texts) or not all(folded_headings):
        raise ValueError(f"{where}: heading_levels' headings are distinct texts with a letter or digit")
    d = _value(where, "depths", args["depths"])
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


def _range(where: str, role: str, v: Any) -> tuple[int, int]:
    """A table_shape range: two whole numbers, `1 <= lo <= hi`."""
    if not (isinstance(v, list) and len(v) == _RANGE_LEN and all(_int(x) for x in v) and 1 <= v[0] <= v[1]):
        raise ValueError(
            f"{where}: table_shape's {role} is [lowest, highest], whole numbers "
            f"1 <= lowest <= highest, not {v!r:.80}"
        )
    return v[0], v[1]


def _table_shape(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A table_shape test's parameters: `anchors`, two or more distinct cell texts of one table (text args
    sharing one `max_diffs`), `cols` and `rows` as `{value: [lo, hi]}`, no settings."""
    _no(where, settings)
    texts = [_text(where, "table_shape", {"anchors": a}, "anchors") for a in args["anchors"]]
    folded = ["".join(c for c in ops.gold_cells_text(x) if not classes.is_blank(c)) for x in texts]
    if len(texts) < _MIN_ANCHORS or len(set(folded)) < len(texts) or not all(folded):
        raise ValueError(f"{where}: table_shape's anchors are two or more distinct cell texts")
    return table_shape.TableShape(
        tuple(texts),
        _range(where, "cols", _value(where, "cols", args["cols"])),
        _range(where, "rows", _value(where, "rows", args["rows"])),
        _shared_diffs(where, args, ["anchors"]),
    )


def _figure_text(where: str, args: Mapping[str, Any], settings: Mapping[str, Any]) -> Any:
    """A figure_text test's parameters: no settings; `content` is any content a present test takes (a text
    with its `exact_case`, a number, latex), built and checked by `_present`."""
    _no(where, settings)
    return figure.FigureText(_present(where, args, {}).content)


_BUILDERS = {
    "absent": _absent,
    "blank_field": _blank_field,
    "figure_text": _figure_text,
    "alt_text": _empty_builder(figure.AltText),
    "table_shape": _table_shape,
    "max_tables": _max_tables,
    "empty_cell_ratio": _empty_cell_ratio,
    "no_block_in_cell": _empty_builder(table_shape.NoBlockInCell),
    "list_markers": _list_markers,
    "heading_levels": _heading_levels,
    "present": _present,
    "order": _order,
    "repeat": _repeat,
    "page_near_empty": _page_near_empty,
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


def _arg(where: str, role: str, a: Any) -> Any:
    """An arg as the runner's content: its kind is its key, never guessed from its value."""
    match _kind(where, role, a):
        case "text":
            if not isinstance(exact := a.get("exact_case", False), bool):
                raise ValueError(f"{where}: {role}'s exact_case must be true or false, not {exact!r:.80}")
            if exact and not any(
                c not in classes.ENCLOSED_LETTERS and classes.is_category(c, "Lu", "Ll", "Lt")
                for c in ops.gold_cells_text(str(a["text"]), cased=True)
            ):
                # Note: nothing in it has a case, so the flag would do nothing, and a test that says it checks
                # case should check it.
                raise ValueError(
                    f"{where}: {role}'s exact_case needs a text with a cased letter, "
                    f"and {a['text']!r:.80} has none"
                )
            return schema.Text(a["text"], a["max_diffs"], _place(where, role, a.get("place", [])), exact)
        case "number":
            return schema.Number(a["number"])
        case _:
            return schema.Latex(a["latex"])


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


def _diffs(where: str, role: str, a: Mapping[str, Any]) -> None:
    """A text arg's max_diffs: a whole number of edits, below the chain's cost of deleting the whole claim."""
    text, d = a["text"], a["max_diffs"]
    if not isinstance(text, str):
        raise ValueError(
            f"{where}: {role}'s text must be a string with something left after folding, not {text!r:.80}"
        )
    if _int(d) and d >= 0 and chain.claim_cost_exceeds(text, d):
        return
    cost = chain.claim_cost(text)
    if cost == 0:
        raise ValueError(
            f"{where}: {role}'s text must be a string with something left after folding, not {text!r:.80}"
        )
    if not (_int(d) and d >= 0):
        raise ValueError(f"{where}: {role}'s max_diffs must be a non-negative whole number, not {d!r}")
    if cost is not None and d >= cost:
        # At `cost` edits the claim is deleted whole and any output passes.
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
    # ("\\quad") passes on every output (the equation test).
    if (got := katexread.symbols(tex, True)) is None:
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
        and len(b) == _BOX_LEN
        and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b)
        and b[0] < b[_BOX_X1]
        and b[1] < b[_BOX_Y1]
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
        if len(args) == _RANGE_LEN and args[1] is Ellipsis:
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
    """JSON lists/dicts as tuples, so a runner can't change its parameters and caches key by value."""
    if isinstance(v, list):
        return tuple(_frozen(x) for x in v)
    if isinstance(v, Mapping):
        return tuple(sorted((k, _frozen(val)) for k, val in v.items()))
    return v
