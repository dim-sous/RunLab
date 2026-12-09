"""What the rail SHOWS, as plain data -- its rows and the words each wears. No Panel here, and
nothing computed: a value is shown as the record holds it."""

from __future__ import annotations

import difflib
import math
import re
from typing import Any

from runlab.record import number_words

from .form import as_text, term
from .words import say, say_n


def text(value: Any) -> str:
    """A saved value as words: an em dash for nothing, four significant digits, lists joined."""
    if value is None:
        return say("compare.no_value")
    if isinstance(value, bool):
        return as_text(value)
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, (list, tuple)) and value and all(isinstance(v, dict) for v in value):
        # a list of rows: each row's values in its own order, the rows apart (BESS's view.text)
        return "; ".join(" · ".join(text(v) for v in row.values()) for row in value)
    if isinstance(value, (list, tuple)):
        return ", ".join(text(v) for v in value)
    return str(value)


def when(run: dict[str, Any]) -> str:
    """``<date> · <sha>`` from the run's own provenance; empty when it carries none."""
    prov = run.get("provenance") or {}
    date = str(prov.get("date", ""))[:16].replace("T", " ")
    sha = str(prov.get("git_sha", ""))[:7]
    return " \u00b7 ".join(p for p in (date, sha) if p)


def size(n: int) -> str:
    """A file's size in bytes as words: ``512 B``, ``1.44 kB``, ``3.2 MB``, in thousands."""
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.3g} {unit}" if unit != "B" else f"{n} B"
        n /= 1000


def run_rows(runs: list[dict[str, Any]], by: str = "") -> list[dict[str, Any]]:
    """One row per run: its name, why it cannot be read -- empty for a readable run -- a line
    for each way its file departs from what its piece reads now, and the note written on it
    (1.22; empty for none). What sets a run apart is the compare table's to say, not the row's
    (RCWS ``view.run_rows``); but for ``value``, the number ``by`` names when the list is sorted
    by it (:func:`ordered`, 1.21), else empty."""
    valued = by in _numbers_of(runs)
    return [{"name": r["name"], "stale": r["stale"], "notes": r["notes"],
             "note": r.get("note", ""), "value": text((r.get("numbers") or {}).get(by)) if valued else ""}
            for r in runs]


#: A condition in the run filter (1.21): a setting's or a number's variable name, a part's
#: dotted as ``--set`` takes it, then an operator, then a value with no space in it.
_CONDITION = re.compile(r"([\w.]+)\s*(<=|>=|!=|=|<|>)\s*(\S+)")
_COMPARE = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
            ">=": lambda a, b: a >= b}
#: The two orders of the run list that are not by a number (:func:`ordered`); neither can be a
#: number's name.
NEWEST, BY_NAME = ":newest", ":name"


def _numbers_of(runs: list[dict[str, Any]]) -> set[str]:
    return {s["name"] for r in runs for s in r.get("number_specs") or []}


def _number(value: Any) -> float | None:
    """``value`` as a number to compare, or ``None``: a yes/no is not one."""
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def listed(runs: list[dict[str, Any]], query: str,
           fields: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """The runs whose names or notes hold every word of ``query``, each anywhere in either
    (``Ts 0.1``; notes from 1.22), and that
    meet every condition in it (1.21): ``amplitude >= 2`` on a setting of ``fields``,
    ``rms_y < 1`` on a number the runs save, a name read as a setting's first. ``<``, ``<=``,
    ``>`` and ``>=`` compare numbers; ``=`` and ``!=`` numbers as numbers, anything else as the
    text ``--set`` takes, in any case. A run that saved no such value does not meet it. Then the
    words of a condition it cannot read, with no run: no list stands in for one it was not
    asked for; else empty words."""
    settings = {f["name"] for f in fields}
    names = settings | _numbers_of(runs)
    tests = []
    for name, op, typed in _CONDITION.findall(query):
        if name not in names:
            # a name it begins first: for ``ampl`` among the wave's, difflib's closest was
            # ``samples``
            close = ([n for n in sorted(names) if n.startswith(name)]
                     or difflib.get_close_matches(name, sorted(names), n=1))
            return [], (say("runs.unknown_close", name=name, close=close[0]) if close
                        else say("runs.unknown", name=name))
        if op in _COMPARE and _number(typed) is None:
            return [], say("runs.not_numbers", condition=f"{name} {op} {typed}", op=op)
        tests.append((name in settings, name, op, typed))
    words = _CONDITION.sub(" ", query).lower().split()

    def meets(run: dict[str, Any], setting: bool, name: str, op: str, typed: str) -> bool:
        held = (run["config"] if setting else run.get("numbers") or {}).get(name)
        if held is None:
            return False
        a, b = _number(held), _number(typed)
        if op in _COMPARE:
            return a is not None and _COMPARE[op](a, b)
        same = a == b if a is not None and b is not None else (
            as_text(held).lower() == typed.lower())
        return same if op == "=" else not same

    return [r for r in runs
            if all(w in r["name"].lower() or w in r.get("note", "").lower() for w in words)
            and all(meets(r, *t) for t in tests)], ""


def _natural(name: str) -> list[Any]:
    """A name's key in an order where the numbers in names count: ``run-2`` before ``run-10``."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def ordered(runs: list[dict[str, Any]], by: str, highest: bool = True) -> list[dict[str, Any]]:
    """``runs`` (as listed: newest first) in the order ``by`` names (1.21): :data:`NEWEST` as
    they are, :data:`BY_NAME` by :func:`_natural`, else by the number of that name, ``highest``
    first or lowest; a run holding none of it (or not a number) last. Runs of equal value keep
    their order."""
    if by == NEWEST:
        return list(runs)
    if by == BY_NAME:
        return sorted(runs, key=lambda r: _natural(r["name"]))
    pairs = [(_number((r.get("numbers") or {}).get(by)), r) for r in runs]
    held = [(v, r) for v, r in pairs if v is not None and not math.isnan(v)]
    return ([r for _v, r in sorted(held, key=lambda p: p[0], reverse=highest)]
            + [r for v, r in pairs if v is None or math.isnan(v)])


def sort_options(runs: list[dict[str, Any]], words: str) -> dict[str, dict[str, str]]:
    """The run list's orders as a menu of groups (1.21): the run's own two under the list's
    heading, then every number the runs save, in the compare table's groups and words."""
    out = {say("runs.heading"): {say("runs.sort_newest"): NEWEST, say("runs.sort_name"): BY_NAME}}
    # one run per list of numbers, in their order: the first to declare a number still
    # declares it, as compare_rows reads it, and the menu is made once per list, not per run
    distinct: dict[tuple[str, ...], dict[str, Any]] = {}
    for r in runs:
        distinct.setdefault(tuple(s["name"] for s in r["number_specs"]), {**r, "numbers": {}})
    for row in compare_rows(list(distinct.values()), [], words=words):
        if row["kind"] == "number":
            out.setdefault(row["group"], {})[row["term"]] = row["key"]
    return out


def filter_names(runs: list[dict[str, Any]], fields: list[dict[str, Any]],
                 words: str) -> list[dict[str, str]]:
    """What the filter box suggests while a name is typed (1.21): each setting of ``fields`` and
    each number the runs save, as ``name`` (what a condition is written with), ``label`` (the
    words the page shows it by: the form's for a setting, the compare table's for a number) and
    ``group`` (its group there); the settings first, as the form lists them."""
    out = [{"name": f["name"], "label": term(f), "group": f["group"]} for f in fields]
    for group, terms in list(sort_options(runs, words).items())[1:]:
        out += [{"name": key, "label": label, "group": group} for label, key in terms.items()]
    return out


def filter_hint(fields: list[dict[str, Any]]) -> str:
    """The filter box's hint: its words, then a condition on the piece's first setting that is
    a number with a default, at it, written as ``--set`` takes it (1.21); its words alone for a
    piece with none."""
    first = next((f for f in fields if f.get("type") in ("int", "float")
                  and f.get("default") is not None), None)
    if first is None:
        return say("runs.filter")
    return (say("runs.filter") + " · " + say(
        "runs.filter_hint", condition=f"{first['name']} >= {as_text(first['default'])}"))


def varying(runs: list[dict[str, Any]], fields: list[dict[str, Any]]) -> list[str]:
    """The settings whose saved values differ across ``runs``; nothing differs under one run."""
    if len(runs) < 2:
        return []
    out = []
    for f in fields:
        if len({as_text(r["config"].get(f["name"])) for r in runs}) > 1:
            out.append(f["name"])
    return out


def _in_declared_order(runs: list[dict[str, Any]], key: str, name_of) -> list[str]:
    """The names under ``key`` across ``runs``, in the first run's own declared order, with any
    a later run adds appended: a record declares its order and the page does not re-sort it."""
    order: list[str] = []
    for run in runs:
        for item in run[key]:
            name = name_of(item)
            if name not in order:
                order.append(name)
    return order


def chart_rows(runs: list[dict[str, Any]], open_names: list[str],
               words: str = "names") -> list[dict[str, Any]]:
    """One row per panel the shown runs declare, in the first group a run declaring it puts it in
    (``""`` when none does), plus any chart already open that none of them declares -- an open
    card must always keep the control that closes it. Each titled in ``words``: by name, or by
    symbol (a run's ``panel_symbols``)."""
    titles_key = "panel_symbols" if words == "symbols" else "panel_titles"
    declared = _in_declared_order(runs, "panels", lambda p: p)
    rows = []
    for panel in declared + [p for p in open_names if p not in declared]:
        holders = [r for r in runs if panel in r["panels"]]
        if not holders:
            sub = say("figures.held_by_none")
        elif len(holders) == len(runs):
            sub = ""
        else:
            sub = say("figures.held_by_some", held=len(holders), runs=len(runs))
        # the first group a holder names: a run whose file predates groups names none, and
        # must not blank the chart's group for the runs that do (code review, 2026-10-27)
        group = next((g for r in holders if (g := (r.get("panel_groups") or {}).get(panel, ""))),
                     "")
        title = next((w for r in holders if (w := (r.get(titles_key) or {}).get(panel, ""))),
                     panel)
        rows.append({"name": panel, "title": title, "open": panel in open_names, "sub": sub,
                     "group": group})
    return rows


def grouped(rows: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """``rows`` under their groups, the groups in the order they first appear."""
    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        out.setdefault(row["group"], []).append(row)
    return list(out.items())


def _flat(held: Any, prefix: str = "") -> dict[str, Any]:
    """A nested dict of constants as one level, keyed ``group · key``."""
    out: dict[str, Any] = {}
    if not isinstance(held, dict):
        return out
    for key, value in held.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flat(value, f"{name} · "))
        else:
            out[name] = value
    return out


#: What the compare table shows beside the numbers: no settings, the ones that differ, or all.
SETTINGS = ("none", "differ", "all")


def compare_rows(runs: list[dict[str, Any]], fields: list[dict[str, Any]], *,
                 settings: str = "none", constants: list[Any] | None = None,
                 declared: list[dict[str, Any]] | None = None,
                 words: str = "names") -> list[dict[str, Any]]:
    """The shown runs column by column: first the note written on each (1.22; an em dash for
    none, never marked as differing), then the NUMBERS, in the groups their record declares
    (``Number.group``; ``"Numbers"`` for a file written before groups) and the headline ones
    first within a group; then, whatever ``settings`` asks, where each run came from
    (:func:`_origin_rows`, 1.20); then, as ``settings`` asks (:data:`SETTINGS`), the settings
    group by group and the CONSTANTS a run used beyond its Config (``constants``: one dict per
    run, read off the loaded record, ``None`` for a run that carries none; nested dicts read
    ``group · key``). Each group opens with a ``head`` row of its own name.

    Every value is the one its record holds, worded by :func:`text`; a number a run does not
    carry is an em dash. A number row's ``key`` is its name, which opens its card.
    ``declared`` are the number declarations as the first run's class makes them now, which a
    page reads off the loaded record so that a file written before its numbers were grouped is
    compared in its class's groups; ``None`` reads each file's own header.

    Last, whatever ``settings`` asks, the FILES the runs wrote (``files``, as
    :func:`state.records` lists them): a row per file name, each run's cell its size, an em
    dash for a run that wrote no such file, and the words for one its run file lists that is
    no longer in its folder. The sizes differ as saved, in bytes.

    Whether a row differs is decided on the SAVED values, never on the words they are shown by:
    0.00267124 and 0.00267139 both read ``0.002671`` at four digits, and a table that called
    those equal would certify a refactor that moved the numbers (CLAUDE.md ``[B4]``).
    """
    if settings not in SETTINGS:
        raise ValueError(f"settings is one of {SETTINGS}; {settings!r} given")
    held = ([{**run, "number_specs": declared} for run in runs[:1]] + runs[1:]
            if declared is not None and runs else runs)
    specs: dict[str, dict[str, Any]] = {}
    for run in held:
        for spec in run["number_specs"]:
            specs.setdefault(spec["name"], spec)
    declared_order = _in_declared_order(held, "number_specs", lambda s: s["name"])
    order = sorted(declared_order, key=lambda n: not specs[n].get("headline"))  # headline first
    groups = list(dict.fromkeys(specs[n].get("group") or say("compare.numbers_group")
                                for n in declared_order))

    rows: list[dict[str, Any]] = []

    def add(kind: str, group: str, key: str, words: str, held: list[Any]) -> None:
        rows.append({"kind": kind, "group": group, "key": key, "term": words,
                     "values": [text(v) for v in held],
                     "differs": len({as_text(v) for v in held}) > 1})

    if runs:
        rows.append({"kind": "note", "group": "", "key": "", "term": say("compare.note"),
                     "values": [text(r.get("note") or None) for r in runs], "differs": False})
    for group in groups:
        in_group = [n for n in order
                    if (specs[n].get("group") or say("compare.numbers_group")) == group]
        add("head", group, "", group, [])
        for name in in_group:
            label, unit = number_words(specs[name], words)    # by name or by symbol
            add("number", group, name, f"{label} [{unit}]" if unit else label,
                [r["numbers"].get(name) for r in runs])
    if runs:
        rows += _origin_rows(runs)
    if settings != "none":
        _settings_rows(add, runs, fields, settings, constants)
    wrote = [{"files": r.get("files") or []} for r in runs]
    names = _in_declared_order(wrote, "files", lambda f: f["name"])
    if names:
        files = say("compare.files")
        add("head", files, "", files, [])
        for name in names:
            held = [next((f for f in r["files"] if f["name"] == name), None) for r in wrote]
            rows.append({"kind": "file", "group": files, "key": name, "term": name,
                         "values": [text(None) if f is None else size(f["bytes"]) if f["there"]
                                    else say("compare.file_gone", size=size(f["bytes"]))
                                    for f in held],
                         "differs": len({f and f["bytes"] for f in held}) > 1})
    return rows


#: The rows of where a run came from that say whether its code differs (:func:`compare_count`):
#: all but when it was made and how long it took.
_NOT_CODE = ("date", "duration_s")


def _origin_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Where each run came from, read off its provenance (1.20): the code version, whether it had
    uncommitted edits, when it was made (to the minute, UTC, as saved), how long it took, and
    every version it saved: Python's first, RunLab's last (``benchlab`` before the rename, 1.0),
    the project's libraries between in the first run's order. An entry a run did not save is an
    em dash. Whether a row differs is decided on the saved values, as in :func:`compare_rows`."""
    group = say("compare.origin")
    prov = [r.get("provenance") or {} for r in runs]
    versions = [{("runlab" if k == "benchlab" else k): v for k, v in (p.get("versions") or {}).items()}
                for p in prov]
    out = [{"kind": "head", "group": group, "key": "", "term": group, "values": [],
            "differs": False}]

    def row(key: str, term: str, saved: list[Any], shown: list[Any]) -> None:
        out.append({"kind": "origin", "group": group, "key": key, "term": term,
                    "values": [text(v) for v in shown],
                    "differs": len({as_text(v) for v in saved}) > 1})

    shas = [p.get("git_sha") for p in prov]
    row("git_sha", say("compare.code_version"), shas, shas)
    dirty = [p.get("git_dirty") for p in prov]
    row("git_dirty", say("compare.edits"), dirty,
        [None if d is None else say("compare.edits_yes" if d else "compare.edits_none")
         for d in dirty])
    dates = [p.get("date") for p in prov]
    row("date", say("compare.made"), dates,
        [None if d is None else str(d)[:16].replace("T", " ") for d in dates])
    took = [p.get("duration_s") for p in prov]
    row("duration_s", say("compare.took"), took, took)
    libs = _in_declared_order([{"libs": list(v)} for v in versions], "libs", lambda k: k)
    # sorted, not in the first run's order alone: a 0.5.0 run, saved with no Python, put Python
    # after RunLab when it was listed first.
    for lib in sorted(libs, key=lambda k: {"python": 0, "runlab": 2}.get(k, 1)):
        held = [v.get(lib) for v in versions]
        row(f"versions.{lib}", {"python": say("compare.python"),
                                "runlab": say("compare.runlab")}.get(lib, lib), held, held)
    return out


def _settings_rows(add, runs: list[dict[str, Any]], fields: list[dict[str, Any]], settings: str,
                   constants: list[Any] | None) -> None:
    """The settings group by group, then the constants: :func:`compare_rows`' middle part."""
    differ = set(varying(runs, fields))
    for group in dict.fromkeys(f["group"] for f in fields):
        in_group = [f for f in fields if f["group"] == group
                    and (settings == "all" or f["name"] in differ)]
        if not in_group:
            continue
        add("head", group, "", group, [])
        for f in in_group:
            held = [r["config"].get(f["name"]) for r in runs]
            # one of another kind (a matrix) as the text it is typed as, its shape kept
            add("setting", group, f["name"], term(f),
                [None if v is None else as_text(v) for v in held] if f.get("other") else held)

    flat = [_flat(c) for c in (constants or [])]
    if any(flat):
        keys: list[str] = []
        for held in flat:
            keys.extend(k for k in held if k not in keys)
        kept = [k for k in keys
                if settings == "all" or len({as_text(h.get(k)) for h in flat}) > 1]
        if kept:
            constants = say("compare.constants")
            add("head", constants, "", constants, [])
            for key in kept:
                add("constant", constants, key, key, [h.get(key) for h in flat])


def compare_count(rows: list[dict[str, Any]], runs: list[dict[str, Any]],
                  fields: list[dict[str, Any]]) -> str:
    """What the table holds: how many numbers under one run; under several, how many settings
    and numbers differ -- the settings counted whether or not the table shows them. Under one
    run nothing is being compared, so it does not say that nothing differs; under none it says
    nothing (the developer, 2026-12-07: "0 numbers; tick another run to compare" stood over the
    table's own "No run shown: tick one above"). Under several, it also says when the code
    differs: the code version, the uncommitted edits or a version (1.20)."""
    if not runs:
        return ""
    numbers = sum(1 for r in rows if r["kind"] == "number")
    if len(runs) < 2:
        return say_n("compare.alone", numbers)
    settings = len(varying(runs, fields))
    moved = sum(1 for r in rows if r["kind"] == "number" and r["differs"])
    said = (say_n("compare.same", numbers) if not settings and not moved
            else say_n("compare.differ_settings", settings) + " · "
            + say_n("compare.differ_numbers", moved))
    code = any(r["kind"] == "origin" and r["differs"] and r["key"] not in _NOT_CODE
               for r in rows)
    return said + (" · " + say("compare.code_differs") if code else "")
