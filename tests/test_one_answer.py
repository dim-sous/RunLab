"""One answer for each question the page asks about a run (1.27, the developer's plan
`runlab/branches/60-the-run-table.md` in the notes): the run table, made in `lab/state.py`,
answers it once, and every other module of the page reads that answer. Grown one question a
branch: here, a setting's value."""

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
