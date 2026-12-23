"""The run view's form as plain data -- what each control offers and says, which settings a gate
shuts, the sweep row, and the runs the form queues. No Panel here.

Everything is read off :func:`record.config.fields_of`; the form restates no rule the Config
holds. A field back at its declared default is **unset** (an empty box runs as the default);
only set fields become ``--set`` words. A gate (``needs``) is read against the typed value of
the setting it names, or against the sweep rungs when that setting is the sweep axis.
"""

from __future__ import annotations

from pathlib import PurePath
from typing import Any, Optional

from runlab.record.config import as_text, interval_ends

from .words import say, say_n


def term(f: dict[str, Any]) -> str:
    """``<label> [unit]``, the words a control wears."""
    return f"{f['label']} [{f['unit']}]" if f.get("unit") else f["label"]


def interval(f: dict[str, Any]) -> str:
    """The range a number declares, in the page's words (``form.range``); empty when none."""
    ends = interval_ends(f)
    return say("form.range", low=ends[0], high=ends[1]) if ends else ""


class Form:
    """One piece's form: the typed values, the sweep row and the record name, as plain data."""

    def __init__(self, piece: dict[str, Any]) -> None:
        self.piece = piece
        self.fields: list[dict[str, Any]] = list(piece["fields"])
        self.by_name = {f["name"]: f for f in self.fields}
        self.set: dict[str, str] = {}
        self.name = ""
        self.sweep_field = ""
        self.sweep_values = ""
        #: What the last edit took back from behind a gate that shut. Said in :meth:`note`,
        #: because a typed value that vanishes without a word is a value the run ignores.
        self.taken: list[str] = []
        #: Each piece's saved runs that can be read, as paths: what a setting naming one
        #: (``record_of``) offers. The page fills it from the folder it reads.
        self.saved: dict[str, list[str]] = {}
        #: What a picked saved run sets in place of the settings set here (``replaces``, from
        #: 1.11): setting -> (value, the run's name). The page fills it when such a run is picked.
        self.replaced: dict[str, tuple[Any, str]] = {}

    # -- words
    def label(self, name: str) -> str:
        return self.by_name[name]["label"]

    def effective(self, name: str) -> str:
        """The text the run would use: typed, else the declared default."""
        return self.set.get(name, as_text(self.by_name[name]["default"]))

    def shown_default(self, f: dict[str, Any]) -> str:
        """What an empty box runs as -- the placeholder: the declared default, or the words
        for one the run resolves (``code_default``: ``None`` in the Config, resolved by the run
        and saved in its record's constants; an empty placeholder said nothing of what the run
        would use)."""
        held = self.replaced.get(f["name"])
        if held is not None:
            return say("form.replaced", value=as_text(held[0]), run=held[1])
        looked = f.get("default_from")
        if looked and not f.get("element_fields"):
            other = self.effective(looked["field"])
            values = looked["values"]
            if values is None:
                return other
            if other in values:
                return as_text(values[other])
        return say("form.code_default") if f.get("code_default") else as_text(f["default"])

    def registered_rows(self, f: dict[str, Any]) -> Optional[list[dict[str, Any]]]:
        """The rows registered for a list of rows called by name and looked up (``by_name`` and
        ``default_from``, from 1.14): those against the other setting's value as the run would
        use it, or those registered once (no other setting); ``None`` for any other field."""
        looked = f.get("default_from")
        if not (looked and f.get("element_fields") and f.get("by_name")):
            return None
        other = "" if looked["field"] is None else self.effective(looked["field"])
        return list((looked["values"] or {}).get(other) or [])

    def options(self, f: dict[str, Any]) -> Optional[list[dict[str, str]]]:
        """What a pick list offers: ``{value, words}`` per option, the empty value first
        worded as the default; ``None`` for a typed box. A setting naming a saved run offers
        that piece's runs, each worded by its name -- and the path it holds, when no saved run
        is that path, so a run's own is never swapped for another."""
        default = as_text(f["default"])
        if f.get("record_of"):
            paths = [p for p in self.saved.get(f["record_of"], []) if p != default]
            held = self.set.get(f["name"], "")
            paths += [held] if held and held not in paths else []
            # runs of more than one piece: each worded with its piece's folder, as two may share
            # a name
            spread = len({PurePath(p).parent.name for p in paths}) > 1
            named = lambda p: (f"{PurePath(p).parent.name}/{PurePath(p).stem}" if spread
                               else PurePath(p).stem)
            return ([{"value": "", "words": say("form.default", value=PurePath(default).stem)}]
                    + [{"value": p, "words": named(p)} for p in paths])
        if f.get("choices"):
            values = [as_text(c) for c in f["choices"]]
        elif f["type"] == "bool":
            values = ["true", "false"]
        else:
            return None
        first = say("form.code_default") if f.get("code_default") else say("form.default", value=default)
        out = [{"value": "", "words": first}]
        out += [{"value": v, "words": v} for v in values if v != default]
        return out

    # -- the sweep row
    def rungs(self) -> list[str]:
        """The sweep values as the runner splits them (on commas); ``[]`` while empty. Read to
        decide what a gate sees; the run itself is given the typed text."""
        return [v.strip() for v in self.sweep_values.split(",") if v.strip()]

    def swept(self) -> str:
        """The swept field: named AND given something. Whether each value given reads as the
        setting reads it, and lies in its bounds, Run says under the sweep row
        (:func:`lab.jobs.refusals`); a repeated value or a path separator is the runner's answer,
        in its own words."""
        return self.sweep_field if self.sweep_field and self.sweep_values.strip() else ""

    def axes(self) -> list[tuple[str, str]]:
        """What the sweep row can vary: every setting but a list of numbers, a list of rows and
        one of another kind (a matrix), whose own commas the runner would split as the sweep's,
        and but a saved run's path, which the name of the record each rung writes cannot hold."""
        return [(f["name"], term(f)) for f in self.fields
                if f["type"] not in ("list", "rows") and not f.get("other")
                and not f.get("record_of")]

    # -- gates
    @staticmethod
    def holds(gate: dict[str, Any], value: str) -> bool:
        return value in [as_text(v) for v in gate.get("in", [])]

    def gate_status(self, other: str, gate: dict[str, Any]) -> str:
        """``all`` / ``none`` / ``some``: whether the setting ``other`` opens ``gate`` -- read
        against the sweep rungs when ``other`` is the sweep axis."""
        if other == self.swept():
            opens = [self.holds(gate, v) for v in self.rungs()]
            return "all" if all(opens) else "none" if not any(opens) else "some"
        return "all" if self.holds(gate, self.effective(other)) else "none"

    def state_of(self, f: dict[str, Any]) -> tuple[bool, str]:
        """``(off, reason)``: greyed behind a closed gate or as the sweep axis, with the reason
        the page writes on its row; ``(False, "")`` otherwise. A gate only some rungs open greys
        nothing: :meth:`note` warns when such a setting is set."""
        if f["name"] == self.swept():
            return True, say("form.sweep_axis")
        for other, gate in (f.get("needs") or {}).items():
            if self.gate_status(other, gate) == "none":
                wanted = " or ".join(as_text(v) for v in gate.get("in", []))
                return True, say("form.gated", other=self.label(other), wanted=wanted)
        return False, ""

    # -- typing
    def type_or_pick(self, name: str, text: str) -> list[str]:
        """Set (or clear, back at the default or empty) one field, then take back every set
        field left behind a gate that shut; returns the names taken back."""
        text = (text or "").strip()
        if not text or text == as_text(self.by_name[name]["default"]):
            self.set.pop(name, None)
        else:
            self.set[name] = text
        return self._shut_back()

    def sweep(self, field_name: str, values: str) -> list[str]:
        """Set the sweep row; the axis's own typed value is taken back (a setting is swept once,
        and not also set)."""
        self.sweep_field, self.sweep_values = field_name or "", values or ""
        return self._shut_back()

    def _shut_back(self) -> list[str]:
        """Drop every set field now behind a shut gate, or now the sweep axis. What went is kept
        in :attr:`taken` so :meth:`note` says so: the alternative is a value the run would
        silently ignore, which is the thing ``record.config.gated`` refuses outright."""
        taken: list[str] = []
        for name in list(self.set):
            if self.state_of(self.by_name[name])[0]:
                del self.set[name]
                taken.append(name)
        self.taken = taken
        return taken

    def note(self) -> tuple[str, bool]:
        """``(words, warns)``: how many settings are set, what the last edit took back, and the
        warnings the runner itself would act on."""
        words = say("form.set", n=len(self.set))
        warnings = []
        if self.taken:
            warnings.append(say_n("form.taken", len(self.taken),
                                  settings=", ".join(self.label(n) for n in self.taken)))
        rungs = self.rungs()
        if len(set(rungs)) != len(rungs):
            warnings.append(say("form.sweep_repeats"))
        for f in self.fields:
            for other, gate in (f.get("needs") or {}).items():
                if other == self.swept() and self.gate_status(other, gate) == "some" \
                        and f["name"] in self.set:
                    warnings.append(say("form.some_rungs", setting=f["label"]))
        if warnings:
            return f"{words} — " + "; ".join(warnings), True
        return words, False

    # -- names
    def would_write(self, name: str) -> list[str]:
        """The record names this form would write under ``name``: one per sweep rung, named as
        the runner names them (``<name>-<setting>-<value>``), else ``name`` alone."""
        swept = self.swept()
        if not swept:
            return [name]
        return [f"{name}-{swept}-{v}" for v in self.rungs()] or [name]

    def _held(self, runs: list[dict[str, Any]]) -> set[str]:
        return {r["name"] for r in runs if r["piece"] == self.piece["name"]}

    def free_name(self, runs: list[dict[str, Any]]) -> str:
        """The first ``<piece>-N`` no record uses, a sweep's suffixed names included: a held
        ``<piece>-1-Ts-0.1`` means ``<piece>-1`` is the name of a sweep already run."""
        held = self._held(runs)
        stem = self.piece["name"]
        n = 1
        while any(h == f"{stem}-{n}" or h.startswith(f"{stem}-{n}-") for h in held):
            n += 1
        return f"{stem}-{n}"

    def name_note(self, runs: list[dict[str, Any]]) -> str:
        """Which records this run would overwrite, by name -- under the name in the box, or the
        one the placeholder offers when it is empty."""
        name = self.name.strip() or self.free_name(runs)
        held = self._held(runs)
        over = [n for n in self.would_write(name) if n in held]
        if not over:
            return ""
        return say_n("form.overwrites", len(over), names=", ".join(over))

    # -- from a run, and back to nothing
    def use(self, config: dict[str, Any]) -> tuple[int, list[str]]:
        """Load a saved config's values away from the defaults. Returns ``(landed, dropped)``:
        what the form now holds, and the keys this Config no longer declares. The gates checked
        are today's, not the saved run's -- a record older than the settings it ran under is
        exactly what ``state._stale`` marks."""
        self.set = {}
        self.name = ""
        self.sweep_field = self.sweep_values = ""
        self.replaced = {}
        dropped = []
        # a registered option that IS a set of this Config's settings opens at those settings
        # (``stands_for``, from 1.11): its run is one to edit, not a name to keep
        for f in self.fields:
            stood = (f.get("stands_for") or {}).get(as_text(config.get(f["name"])))
            if stood:
                config = {**config, **stood}
        for key, value in config.items():
            f = self.by_name.get(key)
            if f is None:
                dropped.append(key)
            elif as_text(value) != as_text(f["default"]):
                self.set[key] = as_text(value)
        self._shut_back()
        return len(self.set), dropped

    def clear(self) -> None:
        self.set = {}
        self.name = ""
        self.sweep_field = self.sweep_values = ""
        self.taken = []

    # -- the command
    def launch_words(self) -> tuple[list[str], list[str]]:
        """``(overrides, sweeps)`` as ``--set`` and ``--sweep`` take them; the swept field only
        in ``sweeps``, carrying the values as they were typed: each is checked at Run first
        (:func:`lab.jobs.refusals`), and a repeat or a path separator the runner refuses itself."""
        swept = self.swept()
        overrides = [f"{k}={v}" for k, v in self.set.items() if k != swept]
        sweeps = [f"{swept}={self.sweep_values.strip()}"] if swept else []
        return overrides, sweeps
