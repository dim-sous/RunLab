"""One answer for each question the page asks about a run (1.27, the developer's plan
`runlab/branches/60-the-run-table.md` in the notes): the run table, made in `lab/state.py`,
answers it once, and every other module of the page reads that answer. Grown one question a
branch: a setting's value (1.27), the actions a run can take (1.28)."""

from __future__ import annotations

import re
from pathlib import Path

import runlab.lab as lab

#: A run's settings as its file saved them, read straight off a listed run.
_SAVED = re.compile(r"""\[["']config["']\]|\.get\(["']config["']""")

#: The one read allowed outside the run table, with its reason: Use puts in the form the
#: settings the file saved, not the ones read at their defaults.
_ALLOWED = {("app.py", 'n, dropped = self.form.use(run["config"])')}


def test_only_the_run_table_reads_a_runs_saved_settings() -> None:
    """A setting's value, to show, compare or filter by, is the run table's ``values``; no
    module of the page reads the file's saved settings itself, so no two read them by two
    rules (on 1.26 the filter compared as numbers or lower-case text, the compare table as
    exact text, and neither read a setting the file did not hold at its default)."""
    found = []
    for path in sorted(Path(lab.__file__).parent.glob("*.py")):
        if path.name == "state.py":
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if _SAVED.search(line) and (path.name, line.strip()) not in _ALLOWED:
                found.append(f"{path.name}: {line.strip()}")
    assert found == [], "read the run table's `values` instead"


#: Whether a run can be read, or how its file departs, read straight off a listed run.
_STATE = re.compile(r"""\[["'](stale|notes)["']\]|\.get\(["'](stale|notes)["']""")

#: The reads allowed outside the run table, both to word them: the run list's rows carry
#: both, and a chart's foot says how a run it leaves out departs from its piece (1.32).
_SHOWN = {("view.py", 'return [{"name": r["name"], "stale": r["stale"], "notes": r["notes"],'),
          ("app.py", 'notes = {r["name"]: r["notes"] for r in self.runs()}')}


def test_only_the_run_table_decides_what_a_run_can_take() -> None:
    """Which actions a run can take is the run table's ``actions`` (1.28); no module of the page
    decides it from the run's staleness or its notes (on 1.27 re-fly was offered by the run
    list's own script on a run with notes alone, and five checks in the app read staleness)."""
    found = []
    for path in sorted(Path(lab.__file__).parent.glob("*.py")):
        if path.name == "state.py":
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if _STATE.search(line) and (path.name, line.strip()) not in _SHOWN:
                found.append(f"{path.name}: {line.strip()}")
    assert found == [], "read the run table's `actions` instead"
    script = (Path(lab.__file__).parent / "runlist.py").read_text(encoding="utf-8")
    assert "notes || []).length" not in script, "the run list decides no action itself"

