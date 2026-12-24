"""What goes on a panel, decided once, for a still and the Lab's page alike.

Two kinds of figure over ``pairs`` -- ``(run name, record)`` in the order the runs are shown:

* :func:`chart_of`, a panel the records declare (``Record.series``): one run alone; several on
  one pair of axes (``runs="one"``: the colour carries the run or the quantity, the other told
  apart by a shade of that hue and a dash, and a trace or band every run holds identically is
  drawn once and said to be); a row each (``"rows"``, on one time axis); or the runs pooled
  into one trace per quantity (``"mean"``, ``"rms"``) where the panel declares that statistic
  -- from 1.23 group by group, a group being the runs that differ in their seed alone, each
  group a colour of its own and each quantity a dash;
* :func:`sweep_of`, one summary number against a setting: every run a point, coloured by the
  settings that tell the runs apart but a replicate (the seed), runs of one colour at one value
  side by side in replicate order, or pooled into their mean or RMS there -- a mean with a bar
  of its runs' sample standard deviation from 1.24.

A setting a run did not apply -- a setting it needs held a value outside its gate (``needs``) --
is read from 1.25 as one value of its own, "does not apply", wherever a figure places, groups or
words a value: it differs from every value the setting can hold, stands at a place of its own on
a number card's bottom axis, and is worded so in its colours and in the lines of pooled groups.

Every keyword is a way of shaping the drawing (a card's controls on the Lab's page, the
developer's answers of 2026-11-17); what the figure cannot draw it refuses in words
(:func:`pool_refusal`, :func:`render.log_refusal`), which a view shows where it greys a control.
Nothing here names a piece: it reads the declarations a record carries. BESS's
``devkit/figure/chart.py``, its chi-square band about a mean of runs being here whatever band
the panel gives for a mean of all their draws (``Series.mean_band``: the formula is the
piece's), and with three departures of its own: runs of different pieces are refused; a run
that does not declare the panel asked for is refused -- left out unsaid, a comparison would
read as complete; and a logarithmic axis the panel declares itself is drawn whatever it holds,
as it was before a drawing could be asked for one (a release takes no chart from a project).
"""

from __future__ import annotations

import contextlib
import contextvars
import dataclasses
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import numpy as np

from runlab.figure.render import (DASHES, MARK_SYMBOLS, Axes, Band, Line, Mark, Panel, Ref,
                                  Ring, log_refusal)
from runlab.figure.style import INK, INK_SECONDARY, NEUTRAL, series_color, shade
from runlab.record import Series, capital
from runlab.record.config import DOES_NOT_APPLY, applied, fields_of, flat, to_dict

__all__ = ["RUNS", "COLOUR_BY", "X", "INDEX_LABEL", "chart_of", "pool_refusal", "sweep_of",
           "distinct", "telling", "series_of", "mean_band_of"]

#: How several runs share a chart: one pair of axes, a row each, or pooled by a statistic.
RUNS = ("one", "rows", "mean", "rms")
#: What the colour tells apart on one pair of axes of several runs; the dash tells the other.
COLOUR_BY = ("run", "quantity")
#: The bottom axis: the panel's own abscissa, or the sample index, labelled ``INDEX_LABEL``.
X = ("own", "index")
INDEX_LABEL = "Sample index [-]"
_POOL_WORDS = {"mean": "mean", "rms": "RMS"}
#: How far apart runs of one colour at one value of a sweep's setting are drawn: a share of the
#: span of the setting's values (a number), or of the step between two names.
_SPREAD_NUMBER, _SPREAD_NAME = 0.012, 0.08

Pairs = Sequence[tuple[str, Any]]


#: Within one drawing (:func:`panels_held`), each record held with its panels asked for, by name.
_HELD: contextvars.ContextVar[dict[int, tuple[Any, dict[str, Series | None]]] | None] = \
    contextvars.ContextVar("runlab_panels_held", default=None)


@contextlib.contextmanager
def panels_held() -> Iterator[None]:
    """Within it, each record's panel is built once a name (from 1.26): a record's ``series()``
    builds every panel it declares, and the page's card over N runs asked each run for its panel
    some 11 N times a draw. Held for the drawing alone, the records with it: a panel may hold its
    record (a band's function), which a cache that outlived the drawing kept for ever."""
    if _HELD.get() is not None:
        yield
        return
    token = _HELD.set({})
    try:
        yield
    finally:
        _HELD.reset(token)


def series_of(record: Any, name: str) -> Series | None:
    """The record's declared panel ``name``, or ``None`` when it declares none by that name;
    within :func:`panels_held`, built once a record and name."""
    held = _HELD.get()
    if held is None:
        return next((s for s in record.series() if s.name == name), None)
    entry = held.get(id(record))
    if entry is None or entry[0] is not record:
        entry = held[id(record)] = (record, {})
    panels = entry[1]
    if name not in panels:
        panels[name] = next((s for s in record.series() if s.name == name), None)
    return panels[name]


def _one_piece(pairs: Pairs) -> None:
    """Refuse runs of different pieces: one chart compares runs of one piece."""
    pieces = sorted({type(rec).component for _, rec in pairs})
    if len(pieces) > 1:
        raise ValueError(f"the runs are of different pieces {pieces}; one chart compares runs "
                         f"of one piece")


def _held(pairs: Pairs, name: str) -> list[tuple[str, Series]]:
    _one_piece(pairs)
    held = [(run, s) for run, rec in pairs if (s := series_of(rec, name)) is not None]
    if not held:
        raise ValueError(f"none of the runs declares a panel {name!r}")
    lacking = [run for run, rec in pairs if series_of(rec, name) is None]
    if lacking:
        raise ValueError(f"{', '.join(lacking)} declare no panel {name!r}; drawn without them, "
                         f"the comparison would leave them out unsaid")
    return held


def _choice(value: Any, allowed: Sequence[Any], what: str) -> None:
    if value not in allowed:
        raise ValueError(f"{what} is one of {list(allowed)}; {value!r} given")


def pool_refusal(pairs: Pairs, name: str, how: str) -> str:
    """Why the runs cannot be pooled by ``how`` (``"mean"`` or ``"rms"``) on panel ``name``,
    ``""`` when they can. The runs pool group by group (:func:`_groups`, from 1.23): the runs of
    each group must be replicates of one run (:func:`_replicate_refusal`) on one time grid,
    giving one band for a mean of all their draws, and some group must hold two runs; groups on
    different grids are drawn side by side."""
    _choice(how, ("mean", "rms"), "a statistic")
    held = _held(pairs, name)
    first = held[0][1]
    if how not in first.pooled:
        return (f"the chart declares no {_POOL_WORDS[how]}" if first.pooled
                else "the chart declares no statistic")
    if len(held) < 2:
        return "one run shown"
    by_run, records = dict(held), dict(pairs)
    groups = [runs for _, runs in _groups(pairs)]
    for runs in groups:
        xs = [np.asarray(by_run[run].x, float) for run in runs]
        if any(x.shape != xs[0].shape or not np.array_equal(x, xs[0]) for x in xs[1:]):
            return "the runs are on different time grids"
    if any([label for label, _ in s.traces] != [label for label, _ in first.traces] for _, s in held):
        return "the runs draw different traces"
    if all(len(runs) < 2 for runs in groups):
        # no group of two: what tells the runs apart beyond their seed, in the words of old
        return _replicate_refusal(list(pairs))
    for runs in groups:
        why = _replicate_refusal([(run, records[run]) for run in runs]) if len(runs) > 1 else ""
        if why:
            return why
    if how != "mean":
        return ""
    for runs in groups:
        n = sum(int(by_run[run].averaged) for run in runs)
        band = mean_band_of(by_run[runs[0]], n)
        if any(not _same_band(mean_band_of(by_run[run], n), band) for run in runs[1:]):
            return f"the runs' charts give different bands for a mean of {n} draws"
    return ""


def _free(fields: dict[str, dict[str, Any]]) -> set[str]:
    """The settings runs of one group may differ in: the replicates (a seed) and the settings
    counting the draws each makes from one (``draws``)."""
    reps = {n: f["draws"] for n, f in fields.items() if f["replicate"]}
    return set(reps) | {d for d in reps.values() if d}


def _groups(pairs: Pairs) -> list[tuple[str, list[str]]]:
    """The runs of ``pairs`` in groups (from 1.23), in the order they are shown: each group the
    runs whose saved settings are all equal but their replicates and draw counts (:func:`_free`),
    with the words that tell it from the other groups -- the settings that differ between them,
    worded as a sweep's colours are (:func:`_words`) -- ``""`` when there is one group."""
    fields = _fields(pairs)
    free = _free(fields)
    apart = [n for n in distinct(pairs) if n not in free]
    groups: dict[tuple, list[str]] = {}
    first: dict[tuple, Any] = {}
    for run, rec in pairs:
        key = tuple(repr(_value(rec, n)) for n in apart)
        groups.setdefault(key, []).append(run)
        first.setdefault(key, rec)
    return [(", ".join(_words(fields[n], _value(first[key], n)) for n in apart), runs)
            for key, runs in groups.items()]


def mean_band_of(s: Series, n: int) -> tuple[tuple, ...]:
    """The bands panel ``s`` gives for a mean of ``n`` draws (``Series.mean_band``), each
    ``(label, lo, hi, *trace)`` with its edges over the abscissa: one ``(label, lo, hi)`` said, or
    several such, each of which may name its trace (from 1.8); ``()`` when it gives none."""
    if s.mean_band is None:
        return ()
    said = s.mean_band(n)
    m = len(s.x)
    out = []
    for label, lo, hi, *of in (said if said and isinstance(said[0], tuple) else (said,)):
        for edge in (lo, hi):
            if np.ndim(edge) and len(edge) != m:
                raise ValueError(f"panel {s.name!r}: its band of a mean of {n} draws has an "
                                 f"edge of {len(edge)} values against {m}")
        out.append((str(label), _edge(lo, m), _edge(hi, m), *of))
    return tuple(out)


def _same_band(a: tuple, b: tuple) -> bool:
    return len(a) == len(b) and all(
        x[0] == y[0] and x[3:] == y[3:] and np.array_equal(x[1], y[1])
        and np.array_equal(x[2], y[2]) for x, y in zip(a, b))


def _replicate_refusal(pairs: Pairs) -> str:
    """Why ``pairs`` are not replicates of one run whose draws can be counted together, ``""``
    when they are: they differ in nothing but their replicates (a seed) and the count of draws
    each makes from one (``draws``), and no two share a draw -- the band of all their draws
    holds for independent draws only."""
    fields = _fields(pairs)
    reps = {n: f["draws"] for n, f in fields.items() if f["replicate"]}
    if not reps:
        return "the runs declare no seed, so nothing says their draws are independent"
    free = _free(fields)
    other = [n for n in distinct(pairs) if n not in free]
    if other:
        return (f"the runs differ in {', '.join(fields[n]['label'] for n in other)}: only runs "
                f"that differ in their {', '.join(fields[n]['label'] for n in reps)} alone pool")

    def drawn(rec: Any) -> list[set]:
        # the draws as saved: a seed and its count are numbers to count with
        return [set(range(_saved(rec, n), _saved(rec, n) + _saved(rec, d))) if d
                else {repr(_saved(rec, n))} for n, d in reps.items()]

    for i, (a, ra) in enumerate(pairs):
        for b, rb in pairs[i + 1:]:
            both = [x & y for x, y in zip(drawn(ra), drawn(rb))]
            if all(both):
                return (f"runs {a} and {b} make the same draw: both use "
                        + ", ".join(f"{n} {min(x)}" for n, x in zip(reps, both)))
    return ""


def _x(s: Series, x: str = "own") -> np.ndarray:
    """The panel's abscissa, or with ``x="index"`` its samples counted from 0."""
    if x == "index":
        return np.arange(len(s.x), dtype=float)
    return np.asarray(s.x, dtype=float)


def _edge(edge: Any, n: int) -> np.ndarray:
    return np.full(n, float(edge)) if np.ndim(edge) == 0 else np.asarray(edge, dtype=float)


def _band_owner(s: Series, label: str, of: Sequence[Any] = ()) -> int | None:
    """The trace a band is the uncertainty of: the one it names (``of``, from 1.5), else the one
    whose label the band's label starts with -- the longest such, so a band of ``x_hat`` is not
    ``x``'s (code review, 2026-10-27) -- else the only trace there is, else ``None``: a band
    about the panel, not one quantity (RCWS ``figure/draw.py``, ``_band_owner``)."""
    labels = [trace for trace, _ in s.traces]
    if of:
        return labels.index(of[0])
    starts = [i for i, trace in enumerate(labels) if trace and label.startswith(trace)]
    if starts:
        return max(starts, key=lambda i: len(labels[i]))
    return 0 if len(labels) == 1 else None


def _ref_dash(r: int) -> str:
    """The dash of a panel's ``r``-th reference line: the patterns after the solid one, in turn.
    A reference line is never solid, as a trace is, and two of one panel are told apart (drawn
    solid in one colour, an upper and a lower bound of one run could not be)."""
    return DASHES[1 + r % (len(DASHES) - 1)]


def _ref_colour(s: Series, of: Sequence[Any], colour: Callable[[int], str]) -> str:
    """A reference line's colour: its trace's, ``colour(j)``, when it names the trace it belongs
    to (from 1.5); else the secondary ink, as a line about the panel."""
    return colour([label for label, _ in s.traces].index(of[0])) if of else INK_SECONDARY


def _trace_x(s: Series, xs: np.ndarray, j: int, x: str) -> np.ndarray:
    """Trace ``j``'s abscissa: its own when the panel gives each trace one (``trace_x``), else
    the panel's ``xs``."""
    return np.asarray(s.trace_x[j], dtype=float) if s.trace_x and x == "own" else xs


def _rings(s: Series) -> tuple[Ring, ...]:
    """A ring in the colour it names (from 1.10), else the reference ink."""
    return tuple(Ring(label, float(r), colour[0] if colour else INK_SECONDARY, _ref_dash(k))
                 for k, (label, r, *colour) in enumerate(s.rings))


def _hue(s: Series, j: int) -> str:
    """Trace ``j``'s colour: its own where the chart names one (``Series.colours``), else the
    ``j``-th of the cycle."""
    return s.colours[j] if s.colours else series_color(j)


def _marks(s: Series, colour: str, prefix: str = "") -> tuple[Mark, ...]:
    return tuple(Mark(f"{prefix}{label}", float(mx), float(my), colour,
                      MARK_SYMBOLS[k % len(MARK_SYMBOLS)][0])
                 for k, (label, mx, my) in enumerate(s.marks))


def _alone(s: Series, xs: np.ndarray, points: bool, stack: str = "",
           x: str = "own") -> tuple[tuple, ...]:
    """One run's lines, bands, references, rings and marks: colours by position, the i-th trace
    slot i; a band its trace's colour (:func:`_band_owner`), a band about the panel the
    neutral; a reference line its trace's when it names one. A stacked panel's lines are
    stacked under ``stack``."""
    n = len(xs)
    lines = tuple(Line(label, _trace_x(s, xs, i, x), np.asarray(y, float), _hue(s, i),
                       points=points, stack=stack if s.stacked else "")
                  for i, (label, y) in enumerate(s.traces))
    bands = tuple(Band(label, xs, _edge(lo, n), _edge(hi, n),
                       NEUTRAL if (owner := _band_owner(s, label, of)) is None
                       else _hue(s, owner))
                  for label, lo, hi, *of in s.bands)
    refs = tuple(Ref(label, float(v), _ref_colour(s, of, lambda j: _hue(s, j)), _ref_dash(r))
                 for r, (label, v, *of) in enumerate(s.refs))
    return lines, bands, refs, _rings(s), _marks(s, INK)


def _identical(held: list[tuple[str, Series]], x: str, kind: str) -> list[str]:
    """The labels of the traces (``kind="traces"``) or bands (``"bands"``) every run in ``held``
    holds on the same abscissa with the same numbers: one source -- a truth both runs were
    scored against -- drawn once. Decided on the numbers, never on the label alone (RCWS
    ``figure/overlay.py``, ``_shared``)."""
    if len(held) < 2:
        return []

    def by_label(s: Series) -> dict[str, tuple[np.ndarray, ...]]:
        xs = _x(s, x)
        if kind == "traces":
            return {label: (xs, np.asarray(y, dtype=float)) for label, y in s.traces}
        return {label: (xs, *(np.asarray(v, dtype=float) for v in rest))
                for label, *rest in [(b[0], b[1], b[2]) for b in s.bands]}

    first, *others = [by_label(s) for _, s in held]
    return [label for label, arrays in first.items()
            if all(label in o and all(a.shape == b.shape and np.array_equal(a, b, equal_nan=True)
                                      for a, b in zip(arrays, o[label]))
                   for o in others)]


def _shared(items: list[tuple[str, tuple, Any]], runs: int) -> list[tuple[str, Any]]:
    """``(run, key, item)`` grouped by ``key``: one entry per distinct item, named by its label
    alone when every run holds it, else prefixed by the runs that do."""
    groups: dict[tuple, list] = {}
    for run, key, item in items:
        groups.setdefault(key, [item, []])[1].append(run)
    return [(("" if len(held) == runs else ", ".join(held) + " — "), item)
            for item, held in groups.values()]


def chart_of(pairs: Pairs, name: str, *, runs: str = "one", colour_by: str = "run",
             points: bool | None = None, cold_start: bool = False, x: str = "own",
             x_log: bool | None = None,
             y_log: bool | None = None,
             x_range: tuple[float, float] | None = None, words: str = "names") -> Panel:
    """Panel ``name`` over ``pairs``, in ``words`` (``Series.in_words``: the words its quantities
    make, by name or by symbol), shaped by the keywords (the module): the runs shared as
    ``runs`` says (:data:`RUNS`), the colour telling apart what ``colour_by`` names
    (:data:`COLOUR_BY`), each sample marked (``points``; ``None``, as the panel declares) or
    joined, over the bottom axis ``x``
    (:data:`X`). ``x_log`` and ``y_log`` start at what the panel declares (``None``; over the
    sample index it declares no logarithm) and override it when given; ``x_range`` is the span
    of the bottom axis drawn, in the axis's own units, ``None`` for all of it. Refused in words:
    no run declaring the panel, runs labelling its axes differently, a statistic the runs cannot
    be pooled by (:func:`pool_refusal`), a logarithmic axis the panel does not declare over a
    value at or below zero (:func:`render.log_refusal`), a span that does not run from low to
    high or that a logarithmic axis cannot show."""
    _choice(runs, RUNS, "runs"); _choice(colour_by, COLOUR_BY, "colour_by"); _choice(x, X, "x")
    held = [(run, s.in_words(words)) for run, s in _held(pairs, name)]
    if not cold_start:
        held = [(run, past_cold_start(s)) for run, s in held]
    first = held[0][1]
    points = first.points if points is None else points
    if first.trace_x and x == "index":
        raise ValueError(f"panel {name!r} gives each trace its own abscissa; it has no sample "
                         f"index to draw on")
    if first.trace_x and runs in ("mean", "rms"):
        raise ValueError(f"panel {name!r} gives each trace its own abscissa; there is no one "
                         f"tick to pool its runs at")
    if first.rows:
        # a row per quantity, each drawn as a panel of its own over the same runs, stacked
        if runs == "rows":
            raise ValueError(f"panel {name!r} is drawn a row per quantity; its runs are "
                             f"overlaid, not split")
        # each row drawn over the runs that hold a row of its name (1.32), not over the rows in
        # the same place: on 1.29 RCWS named its fitted-values chart by its noise axes so that
        # a run's noise along the motion was not drawn over another's on the nose
        built = [_drawn(pairs, name, holders, runs, colour_by, points, x,
                        alone=len(held) == 1)
                 for _key, holders in _rows_by_name(held)]
        panel = Panel(name, first.x_label if x == "own" else INDEX_LABEL,
                      tuple(b.axes[0] for b in built), first.doc,
                      equal_aspect=first.equal_aspect)
        return _finished(panel, x_log, y_log, (first.x_log if x == "own" else False,
                                                first.y_log), x_range)
    for what in ("x_label", "y_label"):
        said = {getattr(s, what) for _, s in held}
        if len(said) > 1:
            raise ValueError(f"the runs label panel {name!r}'s {what[0]} axis differently: "
                             f"{sorted(said)}")
    panel = dataclasses.replace(_drawn(pairs, name, held, runs, colour_by, points, x),
                                equal_aspect=first.equal_aspect)
    return _finished(panel, x_log, y_log, (first.x_log if x == "own" else False, first.y_log),
                     x_range)


def _row_keys(s: Series) -> list[tuple[str, int]]:
    """Each row of ``s`` by its name and how many rows of that name come before it in ``s``: a
    name a run gives two rows matches the first with the first (1.32)."""
    seen: dict[str, int] = {}
    keys = []
    for row in s.rows:
        keys.append((row.name, seen.get(row.name, 0)))
        seen[row.name] = seen.get(row.name, 0) + 1
    return keys


def _rows_by_name(held: list[tuple[str, Series]]) -> list[tuple[tuple[str, int], list[tuple[str, Series]]]]:
    """The rows of the runs ``held`` matched by name (:func:`_row_keys`), in the first run's
    order with any row a later run adds after them: each with the runs that hold it and their
    row (1.32)."""
    order: list[tuple[str, int]] = []
    rows: dict[tuple[str, int], list[tuple[str, Series]]] = {}
    for run, s in held:
        for key, row in zip(_row_keys(s), s.rows):
            if key not in rows:
                order.append(key)
                rows[key] = []
            rows[key].append((run, row))
    return [(key, rows[key]) for key in order]


def rows_lacking(pairs: Pairs, name: str) -> list[tuple[str, list[str]]]:
    """Each row of chart ``name`` that some of the runs ``pairs`` declaring it do not hold, by
    its name, with those runs (1.32); none for a chart whose runs hold the same rows."""
    held = [(run, s) for run, rec in pairs if (s := series_of(rec, name)) is not None]
    runs = [run for run, _ in held]
    out = []
    for (row, _n), holders in _rows_by_name(held):
        holding = {run for run, _ in holders}
        if len(holding) < len(runs):
            out.append((row, [run for run in runs if run not in holding]))
    return out


def past_cold_start(s: Series) -> Series:
    """``s`` without its run's cold start (from 1.9): every sample at or before its
    ``cold_start_end`` left out of its abscissa, its traces, its bands and every row's, at once,
    so the axes are scaled to what is drawn; ``s`` itself when it declares none. A band of a
    mean is cut the same way. Carried from RCWS's ``figure/draw.py`` (``without_cold_start``)."""
    end = s.cold_start_end
    if end is None:
        return s
    keep = np.asarray(s.x, dtype=float) > float(end)

    def cut(values: Any) -> Any:
        return np.asarray(values, dtype=float)[keep] if np.ndim(values) else values

    def cut_of(r: Series) -> dict[str, Any]:
        return {"x": cut(r.x), "traces": tuple((label, cut(y)) for label, y in r.traces),
                "bands": tuple((b[0], cut(b[1]), cut(b[2]), *b[3:]) for b in r.bands),
                "cold_start_end": None}

    rows = tuple(dataclasses.replace(r, **cut_of(r)) for r in s.rows)
    band = s.mean_band
    if band is not None:
        def cut_band(n: int, said: Callable = band) -> Any:
            got = said(n)
            many = bool(got) and isinstance(got[0], tuple)
            out = tuple((b[0], cut(b[1]), cut(b[2]), *b[3:]) for b in (got if many else (got,)))
            return out if many else out[0]
        band = cut_band
    return dataclasses.replace(s, **cut_of(s), rows=rows, mean_band=band)


def _drawn(pairs: Pairs, name: str, held: list[tuple[str, Series]], runs: str, colour_by: str,
           points: bool, x: str, alone: bool | None = None) -> Panel:
    """:func:`chart_of`'s panel over ``held``, its runs' Series of the panel (or of one of its
    rows), before its axes are finished; drawn as one run's when ``alone`` (``None``: when
    ``held`` is one run). A row one run of several holds is not drawn alone: it keeps that
    run's colour (1.32)."""
    first = held[0][1]
    dots = bool(points)
    x_label = first.x_label if x == "own" else INDEX_LABEL

    if runs in ("mean", "rms"):
        why = pool_refusal(pairs, name, runs)
        if why:
            raise ValueError(f"panel {name!r} cannot be pooled by {_POOL_WORDS[runs]}: {why}")
        by_run = dict(held)
        # a row some runs lack is pooled over the runs that hold it (1.32): a group with none of
        # them is left out
        groups = [(words, [(run, by_run[run]) for run in members if run in by_run])
                  for words, members in _groups(pairs)]
        groups = [(words, group) for words, group in groups if group]
        pooled = [_pooled(group, runs, None if len(groups) == 1 else g, x, dots)
                  for g, (_, group) in enumerate(groups)]
        lines, bands = _across_groups(groups, pooled, runs, len(held))
        refs = tuple(Ref(label, float(v), _ref_colour(first, of, lambda j: _hue(first, j)),
                         _ref_dash(r))
                     for r, (label, v, *of) in enumerate(first.refs))
        panel = Panel(name, x_label,
                      (Axes(first.y_label, lines, bands, refs, _rings(first)),),
                      first.doc)
    elif len(held) == 1 if alone is None else alone:
        panel = Panel(name, x_label,
                      (Axes(first.y_label, *_alone(first, _x(first, x), dots, held[0][0], x)),),
                      first.doc)
    elif runs == "rows":
        axes = tuple(Axes(run, *_alone(s, _x(s, x), dots, run, x)) for run, s in held)
        panel = Panel(name, x_label, axes, first.doc, quantity=first.y_label)
    else:
        # a run wears the slot of its place among ALL the runs given, so a view that colours
        # its runs by the order shown keeps each run's colour when one of them lacks the panel
        slot = {run: i for i, (run, _) in enumerate(pairs)}

        def colour(i: int, j: int) -> str:
            """Run ``i``'s quantity ``j``: the run's hue in the quantity's shade, or the
            transpose when colour carries the quantity (RCWS ``overlay._axes``); a quantity that
            names its colour keeps it, each run a shade of it (from 1.10)."""
            if first.colours:
                return shade(first.colours[j], i)
            return shade(series_color(i), j) if colour_by == "run" else shade(series_color(j), i)

        def dash(i: int, j: int) -> str:
            return DASHES[(j if colour_by == "run" else i) % len(DASHES)]

        same_lines, same_bands = _identical(held, x, "traces"), _identical(held, x, "bands")
        # two runs are named, three or more counted: in RCWS a line 8 runs shared was named
        # with 333 characters of run names
        every = ", ".join(run for run, _ in held) if len(held) < 3 else f"{len(held)} runs"
        # a line every run holds takes the first colour slot no run -- or, with colour by
        # quantity, no quantity -- wears (code review, 2026-10-27: after the runs alone, it took
        # the third quantity's colour)
        after = len(pairs) if colour_by == "run" else max(len(s.traces) for _, s in held)
        lines, bands, ref_items, ring_items, marks = [], [], [], [], []
        for k, (run, s) in enumerate(held):
            i = slot[run]
            xs = _x(s, x)
            n = len(xs)
            own = [label for label, _ in s.traces if label not in same_lines]
            for j, (label, y) in enumerate(s.traces):
                if label in same_lines:
                    if k == 0:
                        lines.append(Line(f"{every} — {label} (identical)", xs,
                                          np.asarray(y, float),
                                          s.colours[j] if s.colours else
                                          series_color(after + same_lines.index(label)),
                                          points=dots))
                    continue
                lines.append(Line(run if len(own) == 1 else f"{run} — {label}",
                                  _trace_x(s, xs, j, x), np.asarray(y, float), colour(i, j),
                                  dash(i, j), dots, stack=run if s.stacked else ""))
            for label, lo, hi, *of in s.bands:
                lo_, hi_ = _edge(lo, n), _edge(hi, n)
                if label in same_bands:
                    if k == 0:
                        bands.append(Band(f"{every} — {label} (identical)", xs, lo_, hi_,
                                          series_color(after + len(same_lines)
                                                       + same_bands.index(label))))
                    continue
                owner = _band_owner(s, label, of)
                bands.append(Band(f"{run} — {label}", xs, lo_, hi_,
                                  NEUTRAL if owner is None else colour(i, owner)))
            for r, (label, v, *of) in enumerate(s.refs):
                hue = _ref_colour(s, of, lambda j, i=i: colour(i, j))
                ref_items.append((run, (label, float(v), hue),
                                  Ref(label, float(v), hue, _ref_dash(r))))
            for ring in _rings(s):
                ring_items.append((run, (ring.label, ring.radius), ring))
            marks.extend(_marks(s, series_color(i), f"{run} — "))
        refs = tuple(Ref(f"{pre}{r.label}", r.value, r.color, r.dash)
                     for pre, r in _shared(ref_items, len(held)))
        rings = tuple(Ring(f"{pre}{r.label}", r.radius, r.color, r.dash)
                      for pre, r in _shared(ring_items, len(held)))
        panel = Panel(name, x_label,
                      (Axes(first.y_label, tuple(lines), tuple(bands), refs, rings,
                            tuple(marks)),), first.doc)
    return panel


def _pooled(group: list[tuple[str, Series]], how: str, g: int | None, x: str,
            dots: bool) -> tuple[list[Line], list[Band]]:
    """One group's runs pooled by ``how``: a line per quantity, and with a mean the band the
    chart gives for a mean of all their draws; where it gives none (from 1.23), the runs' spread
    about their mean at each tick, ±1 sample standard deviation (``n - 1``), drawn for a group
    of two runs or more that are each a mean of as many draws. ``g`` is the group's place among
    several, its colour, each quantity a dash; ``None`` for the one group, each quantity in its
    own colour as before 1.23."""
    first = group[0][1]
    xs = _x(first, x)
    # each run weighs as many draws as its traces are a mean of, so the mean of the runs
    # is the mean of all their draws (BESS's ``chart_of``)
    w = np.array([int(s.averaged) for _, s in group], dtype=float)

    def hue(j: int) -> str:
        if g is None:
            return _hue(first, j)
        return shade(first.colours[j], g) if first.colours else shade(series_color(g), j)

    stack = ("pooled" if g is None else f"pooled {g}") if first.stacked else ""
    lines, bands, values = [], [], []
    for j, (label, _) in enumerate(first.traces):
        ys = np.array([np.asarray(s.traces[j][1], float) for _, s in group])
        y = (w @ ys) / w.sum() if how == "mean" else np.sqrt((w @ ys ** 2) / w.sum())
        lines.append(Line(f"{capital(_POOL_WORDS[how])} of {len(group)} runs · {label}", xs, y,
                          hue(j), "solid" if g is None else DASHES[j % len(DASHES)],
                          points=dots, stack=stack))
        values.append(ys)
    if how != "mean":
        return lines, bands
    # a band of a mean wears its trace's colour only where it names the trace (from 1.8); one
    # naming none is about the panel, in the neutral, as before -- among several groups it is
    # its group's, in the colour of the trace it is about or else the group's first (1.23)
    for label, lo, hi, *of in mean_band_of(first, int(w.sum())):
        owner = _band_owner(first, label, of)
        colour = ((hue(owner) if of else NEUTRAL) if g is None
                  else hue(0 if owner is None else owner))
        bands.append(Band(label, xs, lo, hi, colour))
    if first.mean_band is None and len(group) > 1 and bool(np.all(w == w[0])):
        for j, (label, _) in enumerate(first.traces):
            sd = values[j].std(axis=0, ddof=1)
            bands.append(Band(f"±1 standard deviation of {len(group)} runs · {label}", xs,
                              lines[j].y - sd, lines[j].y + sd, hue(j)))
    return lines, bands


def _alike(a: Line | Band, b: Line | Band, *, labels: bool = True) -> bool:
    """Two lines, or two bands, drawn alike: the same numbers on the same abscissa, and with
    ``labels`` the same words."""
    if labels and a.label != b.label:
        return False
    names = ("x", "y") if isinstance(a, Line) else ("x", "lo", "hi")
    return all(np.shape(getattr(a, n)) == np.shape(getattr(b, n))
               and np.array_equal(np.asarray(getattr(a, n), float),
                                  np.asarray(getattr(b, n), float), equal_nan=True)
               for n in names)


def _across_groups(groups: list[tuple[str, list[tuple[str, Series]]]],
                   pooled: list[tuple[list[Line], list[Band]]], how: str,
                   runs: int) -> tuple[tuple[Line, ...], tuple[Band, ...]]:
    """The groups' pooled lines and bands on one pair of axes (from 1.23): one group's as they
    are; of several, each named by its group's words, but a line or band every group holds
    alike -- one truth -- drawn once and said to be, in the first colour no group wears, as the
    overlay draws a trace every run holds."""
    if len(groups) == 1:
        lines, bands = pooled[0]
        return tuple(lines), tuple(bands)
    first = groups[0][1][0][1]
    same = [j for j in range(len(pooled[0][0]))
            if all(_alike(pooled[0][0][j], p[0][j], labels=False) for p in pooled[1:])]
    held = [{b.label: b for b in group_bands} for _, group_bands in pooled]
    same_bands = [label for label, b in held[0].items()
                  if all(label in other and _alike(b, other[label]) for other in held[1:])]
    after = len(groups)
    lines, bands = [], []
    for g, ((words, _), (group_lines, group_bands)) in enumerate(zip(groups, pooled)):
        for j, line in enumerate(group_lines):
            if j not in same:
                lines.append(dataclasses.replace(line, label=f"{words} — {line.label}"))
            elif g == 0:
                lines.append(dataclasses.replace(
                    line, label=f"{capital(_POOL_WORDS[how])} of {runs} runs · "
                                f"{first.traces[j][0]} (identical in every group)",
                    color=first.colours[j] if first.colours else series_color(after + same.index(j)),
                    dash="solid"))
        for band in group_bands:
            if band.label not in same_bands:
                bands.append(dataclasses.replace(band, label=f"{words} — {band.label}"))
            elif g == 0:
                bands.append(dataclasses.replace(
                    band, label=f"{band.label} (identical in every group)",
                    color=series_color(after + len(same) + same_bands.index(band.label))))
    return tuple(lines), tuple(bands)


def _finished(panel: Panel, x_log: bool | None, y_log: bool | None,
              declared: tuple[bool, bool] = (False, False),
              x_range: tuple[float, float] | None = None) -> Panel:
    """``panel`` on the axes asked for, ``None`` being what it declares (``declared``, its
    bottom axis then its ordinate), over the span ``x_range`` of its bottom axis. A logarithmic
    axis it does not declare is refused over a value at or below zero; one it declares is drawn
    as it always was."""
    logs = []
    for axis, asked, own, words in (("x", x_log, declared[0], "bottom axis"),
                                    ("y", y_log, declared[1], "ordinate")):
        log = own if asked is None else bool(asked)
        if log and not own:
            why = log_refusal(panel, axis)
            if why:
                raise ValueError(f"panel {panel.name!r} cannot take a logarithmic {words}: {why}")
        logs.append(log)
    span = None if x_range is None else (float(x_range[0]), float(x_range[1]))
    if span is not None and not span[0] < span[1]:
        raise ValueError(f"an x range runs from low to high; {x_range!r} given")
    if span is not None and logs[0] and span[0] <= 0.0:
        raise ValueError(f"panel {panel.name!r}: a logarithmic bottom axis shows no span from "
                         f"{span[0]!r}")
    return dataclasses.replace(panel, x_log=logs[0], y_log=logs[1], x_range=span)


# --- a number against a setting --------------------------------------------------------------

def _fields(pairs: Pairs) -> dict[str, dict[str, Any]]:
    return {f["name"]: f for f in fields_of(type(pairs[0][1].config))}


def _saved(record: Any, name: str) -> Any:
    """A setting as its record saved it: a list of rows as its dicts, which compare by what they
    hold (a row object carries an instance name of its own, so two equal lists never matched)."""
    return flat(type(record.config), to_dict(record.config))[name]


def _value(record: Any, name: str) -> Any:
    """A setting as the run applied it: as saved (:func:`_saved`), or :data:`DOES_NOT_APPLY`
    where a setting it needs held a value outside its gate (from 1.25)."""
    cls = type(record.config)
    return applied(cls, flat(cls, to_dict(record.config)))[name]


def distinct(pairs: Pairs, *, but: Sequence[str] = ()) -> list[str]:
    """The settings whose values differ across the runs, in declared order, but ``but``: a
    setting one run did not apply and another did differs (:func:`_value`, from 1.25)."""
    out = []
    for name in _fields(pairs):
        if name not in but and len({repr(_value(rec, name)) for _, rec in pairs}) > 1:
            out.append(name)
    return out


def telling(pairs: Pairs, vs: str) -> list[str]:
    """The settings that tell the runs apart on a sweep over ``vs``: the ones that differ, but
    ``vs`` and the replicates (a seed)."""
    fields = _fields(pairs)
    return [n for n in distinct(pairs, but=(vs,)) if not fields[n]["replicate"]]


def _words(f: dict[str, Any], value: Any) -> str:
    if value is DOES_NOT_APPLY:
        return f"{f['label']}: {value!r}"
    text = f"{value:.4g}" if isinstance(value, float) else str(value)
    return f"{f['label']} = {text}" + (f" {f['unit']}" if f["unit"] else "")


def sweep_of(pairs: Pairs, number: str, *, vs: str, by: Sequence[str] | None = None,
             runs: str = "each", points: bool = True, x_log: bool = False,
             y_log: bool = False, words: str = "names") -> Panel:
    """Summary number ``number`` against setting ``vs`` over ``pairs`` (the module), its words
    in ``words`` (``Number.in_words``: by name or by symbol, when made from parts). ``by`` are
    the settings each colour stands for, ``None`` for every one that tells the runs apart
    (:func:`telling`), ``()`` for one colour over every run; ``runs`` is ``"each"`` (a point per
    run) or the statistic of a colour's runs at one value (``"mean"``, ``"rms"``); ``points``
    marks each run, or joins a colour's; a logarithmic axis over a value at or below zero is
    refused (:func:`render.log_refusal`)."""
    _choice(runs, ("each", "mean", "rms"), "runs")
    if not pairs:
        raise ValueError("a sweep needs at least one run")
    _one_piece(pairs)
    fields = _fields(pairs)
    if vs not in fields:
        raise ValueError(f"{vs!r} is not a setting of these runs; they hold {sorted(fields)}")
    by = tuple(telling(pairs, vs) if by is None else by)
    unknown = sorted(set(by) - set(fields))
    if unknown:
        raise ValueError(f"{unknown} are not settings of these runs")
    spec = next((n for n in pairs[0][1].number_specs() if n.name == number), None)
    if spec is None:
        raise ValueError(f"the runs declare no number {number!r}")
    spec = spec.in_words(words)
    lacking = [run for run, rec in pairs if number not in rec.numbers]
    if lacking:
        raise ValueError(f"{lacking} carry no {number!r}")
    # the numbers declared the reference of this one that every run carries
    references = [n.in_words(words) for n in pairs[0][1].number_specs()
                  if n.reference_of == number and all(n.name in rec.numbers for _, rec in pairs)]

    values = [_value(rec, vs) for _, rec in pairs]
    def is_number(v: Any) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    numeric = all(is_number(v) for v in values)
    # keyed by repr: a list setting (Q, R) is placed by name, as a choice is, and a list cannot
    # key a dict (TypeError, code review 2026-11-11)
    names = list(dict.fromkeys(repr(v) for v in values))
    if any(v is DOES_NOT_APPLY for v in values):
        # a run that did not apply the setting stands at a place of its own, after the values,
        # and those, all numbers, in their order (from 1.25)
        held = {repr(v): v for v in values if v is not DOES_NOT_APPLY}
        names = sorted(held, key=held.get) if all(is_number(v) for v in held.values()) else list(held)
        names.append(repr(DOES_NOT_APPLY))
    where = ({repr(v): float(v) for v in values} if numeric
             else {repr(v): float(names.index(repr(v))) for v in values})
    xs_all = np.array([where[repr(v)] for v in values])
    # on a log bottom axis the runs at one value are spread by a share of the decades the
    # values span, so a point never lands at or below zero (BESS's ``sweep_of``)
    geometric = numeric and x_log and bool(np.all(xs_all > 0))
    if geometric:
        span = float(np.log10(xs_all.max() / xs_all.min())) or 1.0
    else:
        span = float(xs_all.max() - xs_all.min()) or (abs(float(xs_all.max())) or 1.0)
    step = _SPREAD_NUMBER * span if numeric else _SPREAD_NAME
    replicates = [n for n, f in fields.items() if f["replicate"]]

    colours: dict[tuple, list[tuple[str, Any]]] = {}
    for run, rec in pairs:
        colours.setdefault(tuple(repr(_value(rec, b)) for b in by), []).append((run, rec))
    lines = []
    for g, members in enumerate(colours.values()):
        label = (", ".join(_words(fields[b], _value(members[0][1], b)) for b in by)
                 or spec.label)
        at: dict[float, list[tuple[str, Any]]] = {}
        for run, rec in sorted(members, key=lambda m: [repr(_value(m[1], r)) for r in replicates]):
            at.setdefault(where[repr(_value(rec, vs))], []).append((run, rec))
        px, py, texts, spread, err, counts = [], [], [], [], [], []
        for xv in sorted(at):
            here = at[xv]
            if runs != "each" and len(here) > 1:
                ys = np.array([rec.numbers[number] for _, rec in here], dtype=float)
                px.append(xv); spread.append(0.0)
                py.append(float(ys.mean() if runs == "mean" else np.sqrt(np.mean(ys ** 2))))
                texts.append(f"{capital(_POOL_WORDS[runs])} of " + ", ".join(r for r, _ in here))
                # a mean's bar: its runs' sample standard deviation, n - 1 (from 1.24)
                err.append(float(ys.std(ddof=1)) if runs == "mean" else float("nan"))
                counts.append(len(here))
                continue
            for i, (run, rec) in enumerate(here):
                px.append(xv); py.append(float(rec.numbers[number])); texts.append(run)
                k = (i - (len(here) - 1) / 2) * step
                spread.append(xv * (10.0 ** k - 1.0) if geometric else k)
                err.append(float("nan")); counts.append(1)
        # bars and counts only where some point pools two runs or more: a line of single runs
        # is drawn as before 1.24
        pooled = any(c > 1 for c in counts)
        lines.append(Line(label, px, py, series_color(g), points=bool(points),
                          texts=tuple(texts), spread=tuple(spread),
                          err=tuple(err) if pooled and runs == "mean" else (),
                          counts=tuple(counts) if pooled else ()))
        # the numbers this one is the published or stated value of: dashed in its colour, at
        # the same places, by the same statistic
        for ref in references:
            words = ref.label
            rx, ry, rspread = [], [], []
            for xv in sorted(at):
                here = at[xv]
                vals = np.array([rec.numbers[ref.name] for _, rec in here], dtype=float)
                if runs != "each" and len(here) > 1:
                    rx.append(xv); rspread.append(0.0)
                    ry.append(float(vals.mean() if runs == "mean"
                                    else np.sqrt(np.mean(vals ** 2))))
                    continue
                for i, v in enumerate(vals):
                    k = (i - (len(here) - 1) / 2) * step
                    rx.append(xv); ry.append(float(v))
                    rspread.append(xv * (10.0 ** k - 1.0) if geometric else k)
            lines.append(Line(f"{label}: {words}" if by else words, rx, ry, series_color(g),
                              dash=DASHES[1], points=bool(points), spread=tuple(rspread)))
    f = fields[vs]
    x_label = f["label"] + (f" [{f['unit']}]" if f["unit"] else "")
    y_label = spec.label + (f" [{spec.unit}]" if spec.unit else " [-]")
    shown = {repr(v): str(v) for v in values}
    ticks = None if numeric else tuple((float(i), shown[n]) for i, n in enumerate(names))
    panel = Panel(f"{number}-vs-{vs}", x_label, (Axes(y_label, tuple(lines)),), spec.doc,
                  x_ticks=ticks)
    return _finished(panel, x_log, y_log)
