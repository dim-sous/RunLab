"""The form, the run list and the compare table as plain data (DeePC's ``tests/test_lab_form.py``
and the half of its ``tests/test_lab.py`` that reads the run list, moved here onto the made-up
project in branch R1): what a control offers and says, which settings a gate shuts, the sweep row,
the runs the form queues, and the records read off their files -- read off the pieces' own
declarations, never restated here."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
from importlib.metadata import version
from pathlib import Path

import pytest

import tests.toy as toy
from runlab import cli
from runlab.cli import folder_of
from runlab.lab import jobs, state, view
from runlab.lab.form import Form, as_text, interval, term
from runlab.lab.words import say
from runlab.project import get_component, piece_names
from runlab.record import AbsentField, differences
from runlab.record.config import DOES_NOT_APPLY, coerce_value, fields_of
from runlab.record.files import note_of


@pytest.fixture
def piece() -> dict:
    return state.pieces()[0]


@pytest.fixture
def lag() -> dict:
    return next(p for p in state.pieces() if p["name"] == "lag")


def _runs(*names: str) -> list[dict]:
    return [{"piece": "wave", "name": n, "config": {}, "values": {}, "defaulted": [],
             "provenance": {}, "stale": "", "actions": state.actions("")} for n in names]


# --- the form ------------------------------------------------------------------------------

def test_the_lab_opens_on_the_first_piece_registered(piece) -> None:
    assert piece["name"] == piece_names()[0] == "wave"


def test_a_gate_that_shuts_takes_the_value_behind_it_back_with_the_reason(piece) -> None:
    form = Form(piece)
    assert form.type_or_pick("shape", "square") == []
    assert form.type_or_pick("duty", "0.3") == [] and form.set == {"shape": "square", "duty": "0.3"}
    assert form.type_or_pick("shape", "sine") == ["duty"]
    assert form.set == {}
    w, gate = form.label("duty"), form.label("shape")
    off, words = form.state_of(form.by_name["duty"])
    assert off and words == f"{w} applies only when {gate} is square; it is sine"
    # taken back, and SAID: a typed value that vanishes silently is one the run would ignore
    assert form.note() == (f"0 set — {w} taken back: the run would ignore it", True)


def test_a_gate_is_read_against_the_sweep_rungs_not_the_axis_default(piece) -> None:
    form = Form(piece)
    assert form.sweep("shape", "square,sine") == []
    assert form.type_or_pick("duty", "0.3") == []                 # some rungs open it: kept
    assert form.state_of(form.by_name["duty"]) == (False, ""), "not greyed: the note warns, below"
    assert form.note() == (f"1 set — {form.label('duty')} is set, and only some sweep values "
                           f"open it", True)
    assert form.sweep("shape", "sine") == ["duty"]                # no rung opens it: taken back
    assert form.state_of(form.by_name["duty"])[0]
    form.sweep("shape", "square, sine, sine")
    words, warns = form.note()
    assert warns and "repeats a value — Run refuses it" in words


def test_the_sweep_axis_is_swept_once_and_not_also_set(piece) -> None:
    form = Form(piece)
    form.type_or_pick("amplitude", "10")
    form.type_or_pick("samples", "20")
    assert form.sweep("amplitude", "1,5") == ["amplitude"]
    label = form.by_name["amplitude"]["label"]
    assert form.state_of(form.by_name["amplitude"]) == (
        True, f"{label} is the sweep axis; its values come from the sweep row")
    assert form.launch_words() == (["samples=20"], ["amplitude=1,5"])
    assert form.sweep("amplitude", "") == [] and form.swept() == ""
    assert form.launch_words() == (["samples=20"], [])
    # the values go as they were typed: what is an acceptable list is the runner's rule
    form.sweep("amplitude", " 1 , 5 ")
    assert form.launch_words()[1] == ["amplitude=1 , 5"]


def test_a_pick_list_offers_the_default_first(piece) -> None:
    form = Form(piece)
    by = form.by_name
    assert [(o["value"], o["words"]) for o in form.options(by["shape"])] == [
        ("", "sine (default)"), ("square", "square")]
    assert [(o["value"], o["words"]) for o in form.options(by["noisy"])] == [
        ("", "false (default)"), ("true", "true")]
    assert form.options(by["amplitude"]) is None


def test_a_default_the_code_resolves_is_said_so_not_left_blank(piece, lag) -> None:
    """``None`` in the Config is the code's own value, resolved by the run; an empty placeholder
    and a pick worded " (default)" said nothing about it."""
    form = Form(lag)
    by = form.by_name
    assert by["gain"]["code_default"] and form.shown_default(by["gain"]) == say("form.code_default")
    assert [(o["value"], o["words"]) for o in form.options(by["hold"])] == [
        ("", say("form.code_default")), ("exact", "exact"), ("euler", "euler")]
    assert Form(piece).shown_default(Form(piece).by_name["samples"]) == "40"


def test_a_saved_run_setting_offers_the_runs_that_carry_what_it_asks_for(lag) -> None:
    """RCWS's ``record_of``: the lag's drive run is picked from the saved runs that carry u, a
    wave's or a lag's (1.4), each worded by its piece's folder and its name when they come from
    more than one piece, by its name alone when from one; the run it holds stays offered."""
    form = Form(lag)
    f = form.by_name["wave_run"]
    assert f["record_of"] == "u"
    assert form.options(f) == [{"value": "", "words": "default (default)"}]
    form.saved = {"wave": ["results/wave/noisy.json", "results/wave/default.json"],
                  "lag": ["results/lag/x.json"],
                  "u": ["results/wave/noisy.json", "results/wave/default.json",
                        "results/lag/x.json"]}
    assert [(o["value"], o["words"]) for o in form.options(f)] == [
        ("", "default (default)"), ("results/wave/noisy.json", "wave/noisy"),
        ("results/lag/x.json", "lag/x")]
    form.saved = {"u": ["results/wave/noisy.json", "results/wave/default.json"]}
    assert [o["words"] for o in form.options(f)] == ["default (default)", "noisy"]
    form.type_or_pick("wave_run", "elsewhere/gone.json")
    assert [o["words"] for o in form.options(f)] == ["default (default)", "wave/noisy",
                                                     "elsewhere/gone"]
    assert form.launch_words() == (["wave_run=elsewhere/gone.json"], [])
    assert "wave_run" not in dict(form.axes()), "a path cannot name a sweep's records"


def test_a_list_of_numbers_goes_as_the_runner_reads_it_and_is_no_sweep_axis(lag) -> None:
    """A run's own list loads into its box as the JSON ``--set`` reads back, and the sweep row
    does not offer a list, because the sweep splits its values on commas."""
    form = Form(lag)
    form.use({"limits": [10.0, 10.0, 1.0]})
    assert form.launch_words() == (["limits=[10.0, 10.0, 1.0]"], [])
    limits = get_component("lag").Config.param["limits"]
    assert coerce_value(limits, form.set["limits"]) == [10.0, 10.0, 1.0]
    assert {"limits", "keep"}.isdisjoint(dict(form.axes()))


def test_a_control_wears_its_label_and_its_unit(lag) -> None:
    by = Form(lag).by_name
    assert term(by["tau"]) == "τ [s]" and term(by["hold"]) == "Hold"


def test_a_setting_declares_its_range_as_an_interval(piece, lag) -> None:
    """A square bracket for an end the value may take, a round one for an end it may not, ∞ for
    none (BESS's ``test_a_hover_carries_the_bounds_a_field_declares_as_an_interval``, the range
    alone)."""
    wave, lags = Form(piece).by_name, Form(lag).by_name
    assert interval(wave["duty"]) == "(0 … 1)", "both ends excluded"
    assert interval(wave["noise"]) == "[0 … 10]", "both ends included"
    assert interval(wave["samples"]) == "[2 … ∞)", "no upper end"
    assert interval(lags["tau"]) == "(0 … ∞)"
    assert interval({"low": None, "high": 5, "low_exclusive": False,
                     "high_exclusive": False}) == "(-∞ … 5]"
    assert interval(wave["shape"]) == "", "no bounds, no interval"


def test_a_name_says_when_run_overwrites_a_record(piece) -> None:
    form = Form(piece)
    assert form.free_name(_runs("wave-1", "wave-2", "other")) == "wave-3"
    assert form.free_name([]) == "wave-1"
    form.name = "other"
    assert form.name_note(_runs("other")) == "other exists — Run overwrites it"
    assert form.name_note(_runs("else")) == ""

    # a sweep writes one record per rung, named as the runner names them
    held = _runs("wave-1-amplitude-2", "wave-1-amplitude-5")
    fresh = Form(piece)
    assert fresh.free_name(held) == "wave-2"
    fresh.sweep("amplitude", "2,5")
    assert fresh.would_write("wave-1") == ["wave-1-amplitude-2", "wave-1-amplitude-5"]
    assert fresh.name_note(held) == ""                 # the offered name is free: nothing to warn
    fresh.name = "wave-1"
    assert fresh.name_note(held) == ("wave-1-amplitude-2, wave-1-amplitude-5 exist "
                                     "— Run overwrites them")


def test_a_value_is_written_the_way_set_reads_it_back() -> None:
    assert [as_text(v) for v in (None, True, False, 2, 2.0, 0.25, 1e-06, "hold")] == [
        "", "true", "false", "2", "2", "0.25", "1e-06", "hold"]


def test_typing_the_default_leaves_the_field_unset(piece) -> None:
    form = Form(piece)
    assert form.type_or_pick("samples", "40") == [] and form.set == {}
    form.type_or_pick("samples", " 7 ")
    assert form.set == {"samples": "7"} and form.effective("samples") == "7"
    assert form.effective("shape") == "sine"


def test_use_loads_what_a_run_held_away_from_the_defaults_and_clear_empties(lag) -> None:
    form = Form(lag)
    form.type_or_pick("tau", "10")
    form.name, form.sweep_field, form.sweep_values = "x", "gain", "1,2"
    n, dropped = form.use({"wave_run": "results/wave/noisy.json", "tau": 50.0, "gain": None,
                           "limits": [-1.0, 1.0], "ancient": 7})
    assert n == 2 and form.set == {"wave_run": "results/wave/noisy.json", "tau": "50"}
    assert dropped == ["ancient"]        # named, not silently loaded as if it still were one
    assert form.name == "" and form.swept() == ""
    form.clear()
    assert form.set == {} and form.launch_words() == ([], [])


# --- the run list, read off its files ------------------------------------------------------

@pytest.fixture
def own_runs(two_runs) -> tuple[str, str]:
    return two_runs


def test_the_pieces_are_the_registry_with_their_own_declarations() -> None:
    pieces = state.pieces()
    assert [p["name"] for p in pieces] == list(piece_names())
    for p in pieces:
        component = get_component(p["name"])
        assert p["fields"] == fields_of(component.Config)
        assert p["label"] == component.Record.label and p["produced_by"]
        assert all(f["group"] and f["label"] for f in p["fields"])


def test_an_empty_out_dir_is_an_empty_list_not_an_error(tmp_path: Path) -> None:
    assert state.records(str(tmp_path), "results") == []


def test_a_setting_a_file_did_not_hold_is_listed_at_its_default_and_said_so(two_runs) -> None:
    """1.27: one answer for a run's settings, the record's own (``README.md``, "When a piece's
    `Record` changes"): a setting added after the run was saved reads at its default, in the
    filter and the compare table alike, and the table says it was not saved; one the run did
    not apply is "does not apply"."""
    root, out_dir = two_runs
    path = Path(root) / out_dir / "wave" / "first.json"
    raw = json.loads(path.read_text())
    raw["config"]["shape"] = "square"
    del raw["config"]["amplitude"]                      # saved before A was a setting
    path.write_text(json.dumps(raw))
    runs = {r["name"]: r for r in state.records(root, out_dir)}
    first, second = runs["first"], runs["second"]
    assert first["values"]["amplitude"] == 1.0 and first["defaulted"] == ["amplitude"]
    assert "amplitude" not in first["config"], "the saved settings stay as saved, for Use"
    assert second["values"]["duty"] is DOES_NOT_APPLY and second["defaulted"] == []
    fields = state.pieces()[0]["fields"]
    assert _names(view.listed([first, second], "amplitude = 1", fields)) == ["first"]
    rows = {r["key"]: r for r in view.compare_rows([first, second], fields, settings="all")
            if r["kind"] == "setting"}
    assert rows["amplitude"]["values"] == ["1 (not saved: default)", "2"]
    assert rows["duty"]["values"] == ["0.5", "does not apply"] and rows["duty"]["differs"]


def test_records_are_read_off_their_files_newest_first(two_runs) -> None:
    root, out_dir = two_runs
    rows = state.records(root, out_dir)
    assert [r["name"] for r in rows] == ["second", "first"]
    for r in rows:
        assert set(r) == set(state.RECORD_KEYS)
        assert r["piece"] == "wave" and r["stale"] == "" and r["panels"] == ["u", "y"]
        assert {n["name"] for n in r["number_specs"]} == set(r["numbers"])
        assert r["provenance"]["git_sha"]
        json.dumps(r)                                    # plain data, nothing exotic
    assert rows[0]["config"]["amplitude"] == 2 and rows[1]["config"]["amplitude"] == 1


def test_a_record_is_re_read_only_when_its_file_changes(two_runs) -> None:
    root, out_dir = two_runs
    before = next(r for r in state.records(root, out_dir) if r["name"] == "second")
    assert state.records(root, out_dir)[0] is before
    path = Path(before["path"])
    os.utime(path, (time.time() + 5, time.time() + 5))
    after = next(r for r in state.records(root, out_dir) if r["name"] == "second")
    assert after is not before and after["name"] == before["name"]


def test_a_runs_note_is_read_at_every_listing_and_its_run_file_is_untouched(two_runs) -> None:
    """Written or deleted between two listings, it shows at the second (1.22); the run file is
    not re-read for it, and keeps its place among the runs."""
    root, out_dir = two_runs

    def first() -> dict:
        return next(r for r in state.records(root, out_dir) if r["name"] == "first")

    before = first()
    assert before["note"] == ""
    note = note_of(before["path"])
    note.write_text("  louder, to hear the noise \n", encoding="utf-8")
    assert first()["note"] == "louder, to hear the noise"
    assert first()["mtime"] == before["mtime"]
    assert [r["name"] for r in state.records(root, out_dir)] == ["second", "first"]
    note.unlink()
    assert first() is before, "with no note, the row read before"


@pytest.mark.parametrize("body,words", [('{"a": 1}', "carries no 'component' header"),
                                         ("not json at all", "not JSON")])
def test_a_json_that_is_not_a_record_is_listed_with_the_refusal_as_its_words(
        tmp_path: Path, body: str, words: str) -> None:
    """A kept settings file or a stray sidecar must not take the page down: the row carries
    ``read_header``'s refusal and the rest of the folder still lists."""
    folder = tmp_path / "results" / "wave"
    folder.mkdir(parents=True)
    (folder / "stray.json").write_text(body)
    rows = state.records(str(tmp_path), "results")
    assert len(rows) == 1 and rows[0]["name"] == "stray"
    assert words in rows[0]["stale"] and rows[0]["config"] == {} and rows[0]["panels"] == []


def test_a_record_the_class_has_moved_past_is_listed_with_a_line_per_difference(
        two_runs, tmp_path: Path) -> None:
    """In its fields, in where it came from and in its settings; it can be shown all the same
    (``stale`` is empty)."""
    root, out_dir = two_runs
    raw = json.loads((Path(root) / out_dir / "wave" / "first.json").read_text())
    raw.pop("y")
    raw["mood"] = [1, 2]
    raw["provenance"]["python"] = "3.13.1"
    raw["provenance"].pop("duration_s")
    raw["config"].pop("amplitude")
    raw["config"]["volume"] = 11
    folder = tmp_path / "elsewhere" / "results" / "wave"
    folder.mkdir(parents=True)
    (folder / "old.json").write_text(json.dumps(raw))
    [row] = state.records(str(tmp_path / "elsewhere"), "results")
    assert row["stale"] == ""
    assert row["notes"] == ["predates the field y", "holds gone field mood",
                            "predates the setting amplitude: today's default is read",
                            "holds gone setting volume",
                            "where it came from holds no duration_s",
                            "where it came from also holds python"]


def test_delete_takes_only_what_it_names_and_refuses_anything_else(own_runs) -> None:
    root, out_dir = own_runs
    folder = Path(root) / out_dir / "wave"
    with pytest.raises(ValueError, match="no record 'absent'"):
        jobs.delete("wave", records=["absent"], root=root, out_dir=out_dir)
    with pytest.raises(ValueError, match="cannot name a record"):
        jobs.delete("wave", records=["../second"], root=root, out_dir=out_dir)
    assert (folder / "second.json").exists()
    gone = jobs.delete("wave", records=["first"], root=root, out_dir=out_dir)
    assert gone == [os.path.join(out_dir, "wave", "first.json")]
    assert not (folder / "first.json").exists() and (folder / "second.json").exists()


def test_a_draw_of_many_runs_writes_a_folder_a_filesystem_takes() -> None:
    assert folder_of(["a", "b"]) == "a+b"
    names = [f"default-amplitude-{20 + i}-run-{i}" for i in range(20)]
    many = folder_of(names)
    assert len(many.encode()) <= 255 and many.startswith(names[0] + "+19-more-")
    assert many != folder_of(names[:-1] + ["other"]), "two sets of runs, two folders"


def test_a_shown_record_is_loaded_through_its_own_class_in_its_own_words(own_runs) -> None:
    """Loading is reading: the class decodes the file. A file that lacks a field its charts read
    loads all the same, and the field says so, in words, when a chart reads it."""
    root, out_dir = own_runs
    run = next(r for r in state.records(root, out_dir) if r["name"] == "first")
    record = state.load(run)
    assert type(record) is get_component("wave").Record
    assert [s.name for s in record.series()] == run["panels"]
    broken = Path(root) / out_dir / "wave" / "broken.json"
    shutil.copy(run["path"], broken)
    broken.write_text(broken.read_text().replace('"t": [', '"tim": [', 1))
    record = state.load(dict(run, path=str(broken)))
    differs = differences(type(record), json.loads(broken.read_text()))
    assert [(d.kind, d.names) for d in differs] == [("lacks", ("t",)), ("extra", ("tim",))]
    assert record.numbers == state.load(run).numbers, "what the file holds is read"
    with pytest.raises(AbsentField, match="the file broken.json holds no 't'"):
        record.series()


# --- the rail, the chart list and the compare table ----------------------------------------

def test_a_chart_takes_the_first_group_a_run_names_for_it() -> None:
    """A run whose file predates groups names none, and must not blank the chart's group for the
    runs that do (BESS code review, 2026-10-27)."""
    runs = [{"name": "old", "panels": ["p"], "panel_groups": {}},
            {"name": "new", "panels": ["p"], "panel_groups": {"p": "Solver"}}]
    assert [row["group"] for row in view.chart_rows(runs, [])] == ["Solver"]


def test_a_rail_row_is_the_runs_name_why_it_cannot_be_read_and_how_its_file_differs() -> None:
    """RCWS's row: the name alone, a stale run's reason under it, and under a run that can be
    shown a line per difference; what sets a run apart is the compare table's to say. Every run
    carries every action (1.28): a run that cannot be read takes delete alone, and says why."""
    stale = "is a 'lag' record in the wave folder"
    runs = [{"piece": "wave", "name": "a", "config": {"amplitude": 5.0},
             "provenance": {"date": "2026-10-04T18:02:11+00:00", "git_sha": "0ff4c32abc",
                            "git_dirty": True},
             "stale": "", "notes": [], "note": "louder, to hear the noise",
             "actions": state.actions("")},
            {"piece": "wave", "name": "c", "config": {}, "provenance": {},
             "stale": "", "notes": ["predates the field y"], "actions": state.actions("")},
            {"piece": "wave", "name": "d", "config": {}, "provenance": {},
             "stale": stale, "notes": [], "actions": state.actions(stale)}]
    can = dict.fromkeys(state.ACTIONS, "")
    cannot = {**dict.fromkeys(state.ACTIONS, say("runs.cannot_read")), "delete": ""}
    assert view.run_rows(runs) == [
        {"name": "a", "stale": "", "notes": [], "note": "louder, to hear the noise", "value": "",
         "actions": can},
        {"name": "c", "stale": "", "notes": ["predates the field y"], "note": "", "value": "",
         "actions": can},
        {"name": "d", "stale": stale, "notes": [], "note": "", "value": "", "actions": cannot}]
    assert view.when(runs[0]) == "2026-10-04 18:02 · 0ff4c32" and view.when(runs[1]) == ""
    assert view.text(None) == "—" and view.text(0.123456) == "0.1235" and view.text(True) == "true"


_SPECS = [{"name": "rms_y", "label": "RMS of y", "unit": "V", "headline": True,
           "doc": "The RMS of the wave with its noise", "group": "Outputs"},
          {"name": "run_time_s", "label": "Run time", "unit": "s", "headline": False,
           "doc": "Wall-clock time of the run", "group": "Timing"}]


def _run(name: str, numbers: dict, config: dict, panels=("u", "y"), specs=None) -> dict:
    """A listed record row, as ``state.records`` hands one over."""
    return {"piece": "wave", "name": name, "config": config, "values": config, "defaulted": [],
            "numbers": numbers,
            "panels": list(panels), "number_specs": list(specs if specs is not None else _SPECS),
            "provenance": {}, "stale": "", "mtime": 0.0, "path": f"{name}.json",
            "actions": state.actions("")}


def test_the_chart_list_is_the_panels_the_shown_runs_declare_in_their_own_order() -> None:
    both = [_run("a", {}, {}), _run("b", {}, {}, panels=("u", "y", "spectrum"))]
    rows = view.chart_rows(both, ["y"])
    assert [(r["name"], r["open"], r["sub"]) for r in rows] == [
        ("u", False, ""), ("y", True, ""), ("spectrum", False, "1 of 2 runs")]
    assert view.chart_rows([], []) == []


def test_the_compare_table_puts_the_numbers_first_and_the_settings_by_group(piece) -> None:
    runs = [dict(_run("a", {"rms_y": 0.00267, "run_time_s": 3.0},
                      {"amplitude": 1.0, "samples": 40, "shape": "sine"}), note="louder"),
            _run("b", {"rms_y": 0.00412}, {"amplitude": 5.0, "samples": 40, "shape": "sine"})]
    rows = view.compare_rows(runs, piece["fields"], settings="all")

    assert rows[0] == {"kind": "note", "group": "", "key": "", "term": "Note",
                       "values": ["louder", "—"], "differs": False}, \
        "the notes first, an em dash for a run with none, never marked as differing"
    assert rows[1] == {"kind": "head", "group": "Outputs", "key": "", "term": "Outputs",
                       "values": [], "differs": False}
    numbers = [r for r in rows if r["kind"] == "number"]
    assert [r["key"] for r in numbers] == ["rms_y", "run_time_s"], "a row opens its card"
    assert [r["term"] for r in numbers] == ["RMS of y [V]", "Run time [s]"]
    assert numbers[0]["values"] == ["0.00267", "0.00412"] and numbers[0]["differs"]
    assert numbers[1]["values"] == ["3", "—"], "a number a run does not carry is an em dash"

    heads = [r["term"] for r in rows if r["kind"] == "head"]
    assert heads == ["Outputs", "Timing", "Where it came from"] + list(
        dict.fromkeys(f["group"] for f in piece["fields"]))
    assert [r["kind"] for r in view.compare_rows(runs, piece["fields"])].count("setting") == 0, \
        "the numbers alone until the settings are asked for"
    old = [dict(r, number_specs=[{k: v for k, v in s.items() if k != "group"} for s in _SPECS])
           for r in runs]
    assert view.compare_rows(old, piece["fields"])[1]["term"] == "Numbers", \
        "a file written before groups lists its numbers under one heading"
    by_term = {r["term"]: r for r in rows if r["kind"] == "setting"}
    fields = {f["name"]: f for f in piece["fields"]}
    amplitude = by_term[term(fields["amplitude"])]
    assert amplitude["values"] == ["1", "5"] and amplitude["differs"]
    shape = by_term[term(fields["shape"])]
    assert not shape["differs"] and shape["values"] == ["sine", "sine"]
    assert by_term[term(fields["frequency"])]["values"] == ["—", "—"], \
        "a setting a run's file does not hold is an em dash"


def test_only_the_settings_that_differ_keeps_every_number_and_drops_the_rest(piece) -> None:
    runs = [_run("a", {"rms_y": 1.0}, {"amplitude": 1.0, "shape": "sine"}),
            _run("b", {"rms_y": 2.0}, {"amplitude": 5.0, "shape": "sine"})]
    rows = view.compare_rows(runs, piece["fields"], settings="differ")
    settings = [r for r in rows if r["kind"] == "setting"]
    assert [r["values"] for r in settings] == [["1", "5"]]
    assert [r["kind"] for r in rows].count("number") == 2, "numbers are what runs are compared on"
    assert view.compare_count(rows, runs, piece["fields"]) == "1 setting · 1 number differ"
    hidden = view.compare_rows(runs, piece["fields"])
    assert view.compare_count(hidden, runs, piece["fields"]) == "1 setting · 1 number differ", \
        "a setting that differs is counted whether or not the table shows it"
    with pytest.raises(ValueError, match="settings is one of"):
        view.compare_rows(runs, piece["fields"], settings="some")


def test_the_count_says_what_differs_and_never_compares_one_run_with_itself(piece) -> None:
    one = [_run("a", {"rms_y": 1.0}, {})]
    alone = view.compare_rows(one, piece["fields"])
    assert view.compare_count(alone, one, piece["fields"]) == "2 numbers; tick another run to compare"
    assert view.compare_count(view.compare_rows([], piece["fields"]), [], piece["fields"]) == "", \
        "no run: the table says to tick one, the count nothing (1.18)"
    pair = [_run("a", {"rms_y": 1.0}, {"shape": "sine"}), _run("b", {"rms_y": 1.0}, {"shape": "sine"})]
    same = view.compare_rows(pair, piece["fields"])
    assert view.compare_count(same, pair, piece["fields"]) == "2 numbers, none of them differs"
    assert view.varying([_run("a", {}, {"shape": "sine"}), _run("b", {}, {"shape": "square"})],
                        piece["fields"]) == ["shape"]


def test_a_row_differs_on_the_saved_values_not_on_the_words_they_are_shown_by(piece) -> None:
    """Four digits hide the sixth, and this table is where a refactor's numbers are checked."""
    runs = [_run("a", {"rms_y": 0.00267124}, {}), _run("b", {"rms_y": 0.00267139}, {})]
    rows = view.compare_rows(runs, piece["fields"])
    row = next(r for r in rows if r["kind"] == "number")
    assert row["values"] == ["0.002671", "0.002671"] and row["differs"]
    assert view.compare_count(rows, runs, piece["fields"]) == "0 settings · 1 number differ"


def _commit(code: Path, message: str) -> str:
    """A commit of nothing in the scratch repository ``code``; its short id."""
    subprocess.run(["git", "-C", str(code), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", message], check=True)
    return subprocess.run(["git", "-C", str(code), "rev-parse", "--short", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()


def _origin(rows: list[dict]) -> dict[str, dict]:
    return {r["term"]: r for r in rows if r["kind"] == "origin"}


def test_where_two_runs_came_from_says_their_code_differs(piece, monkeypatch, tmp_path) -> None:
    """Two runs of the made-up project in a repository of their own: a commit between them, and
    the second made with an edit not committed (#66)."""
    code = tmp_path / "code"
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    monkeypatch.setattr(toy, "ROOT", code)
    out = str(tmp_path / "results")
    first = _commit(code, "one")
    cli.main(["run", "wave", "--name", "first", "--out-dir", out])
    second = _commit(code, "two")
    (code / "edit.py").write_text("")
    cli.main(["run", "wave", "--set", "amplitude=2", "--name", "second", "--out-dir", out])
    runs = sorted(state.records(str(tmp_path), "results"), key=lambda r: r["name"])

    rows = view.compare_rows(runs, piece["fields"])
    heads = [r["term"] for r in rows if r["kind"] == "head"]
    assert heads[-1] == "Where it came from", "under the numbers, the settings hidden"
    origin = _origin(rows)
    assert list(origin) == ["Code version", "Uncommitted edits", "Made", "Took [s]",
                            "Python", *toy.LIBRARIES, "RunLab"]
    assert origin["Code version"]["values"] == [first, second] and origin["Code version"]["differs"]
    assert origin["Uncommitted edits"]["values"] == ["none", "yes"]
    assert origin["RunLab"]["values"] == [version("runlab")] * 2
    assert not origin["RunLab"]["differs"] and not origin["Python"]["differs"]
    assert view.compare_count(rows, runs, piece["fields"]) == \
        "1 setting · 2 numbers differ · the code differs"


def test_when_a_run_was_made_and_how_long_it_took_never_make_its_code_differ(piece) -> None:
    made = {"git_sha": "0c99bf1", "git_dirty": False, "versions": {"python": "3.13.1"}}
    runs = [dict(_run("a", {"rms_y": 1.0}, {}),
                 provenance=dict(made, date="2026-12-07T13:54:58+00:00", duration_s=0.05)),
            dict(_run("b", {"rms_y": 1.0}, {}),
                 provenance=dict(made, date="2026-12-08T09:01:02+00:00", duration_s=0.07))]
    rows = view.compare_rows(runs, piece["fields"])
    origin = _origin(rows)
    assert origin["Made"]["values"] == ["2026-12-07 13:54", "2026-12-08 09:01"]
    assert origin["Made"]["differs"] and origin["Took [s]"]["differs"]
    assert not origin["Code version"]["differs"]
    assert view.compare_count(rows, runs, piece["fields"]) == "2 numbers, none of them differs"
    newer = [runs[0], dict(runs[1], provenance=dict(runs[1]["provenance"],
                                                    versions={"python": "3.13.2"}))]
    assert view.compare_count(view.compare_rows(newer, piece["fields"]), newer,
                              piece["fields"]) == \
        "2 numbers, none of them differs · the code differs", "a version differing is the code"


def test_a_run_saved_under_the_old_name_shows_its_version_on_the_runlab_row(piece,
                                                                            tmp_path) -> None:
    """0.5.0 saved RunLab's version as ``benchlab`` and Python's not at all."""
    folder = tmp_path / "results" / "wave"
    folder.mkdir(parents=True)
    shutil.copy(Path(__file__).parent / "runs" / "v0.5.0.json", folder / "old.json")
    cli.main(["run", "wave", "--name", "new", "--out-dir", str(tmp_path / "results")])
    runs = sorted(state.records(str(tmp_path), "results"),
                  key=lambda r: r["provenance"]["date"])            # the old run first
    origin = _origin(view.compare_rows(runs, piece["fields"]))
    assert origin["RunLab"]["values"] == ["0.5.0", version("runlab")]
    assert origin["Python"]["values"] == [view.text(None), platform.python_version()]
    assert list(origin)[4:] == ["Python", *toy.LIBRARIES, "RunLab"], \
        "Python first and RunLab last, though the run listed first saved no Python"


@pytest.mark.parametrize("settings", view.SETTINGS)
def test_where_a_run_came_from_is_shown_whatever_the_settings_switch_says(piece,
                                                                          settings) -> None:
    one = [dict(_run("a", {"rms_y": 1.0}, {}),
                provenance={"git_sha": "0c99bf1", "git_dirty": True})]
    origin = _origin(view.compare_rows(one, piece["fields"], settings=settings))
    assert origin["Code version"]["values"] == ["0c99bf1"]
    assert origin["Uncommitted edits"]["values"] == ["yes"]
    assert origin["Made"]["values"] == ["—"], "a run that saved no date shows an em dash"
    assert not any(r["differs"] for r in origin.values()), "one run differs from nothing"


def test_a_chart_already_open_keeps_a_row_even_when_no_shown_run_draws_it() -> None:
    rows = view.chart_rows([_run("a", {}, {}, panels=("u",))], ["u", "y"])
    assert [(r["name"], r["open"], r["sub"]) for r in rows] == [
        ("u", True, ""), ("y", True, "No shown run draws it")]


def test_the_chart_list_is_in_the_groups_the_records_declare() -> None:
    a = dict(_run("a", {}, {}, panels=("u", "y", "spectrum")),
             panel_groups={"u": "Inputs", "y": "Outputs", "spectrum": "Outputs"})
    rows = view.chart_rows([a], [])
    assert [(g, [r["name"] for r in rs]) for g, rs in view.grouped(rows)] == [
        ("Inputs", ["u"]), ("Outputs", ["y", "spectrum"])]
    assert [r["group"] for r in view.chart_rows([_run("old", {}, {})], [])] == ["", ""], \
        "a file written before groups lists ungrouped"


def test_the_run_filter_takes_conditions_alone_never_a_runs_name_or_note(piece) -> None:
    """1.29, the developer: "i want only one" rule. A run's name and its note are not searched:
    a word that is no condition is refused, with no run; nothing typed lists every run."""
    runs = [dict(_run(n, {}, {}), note="louder") for n in ("sweep-amplitude-1", "default")]
    assert view.listed(runs, "  ", piece["fields"]) == (runs, "")
    assert view.listed(runs, "sweep", piece["fields"]) == (
        [], "sweep: not a condition; write a setting or a number, then = and a value")
    assert view.listed(runs, "louder", piece["fields"])[0] == []
    assert view.listed(runs, "amplitude >= 2 sweep", piece["fields"])[1].startswith("sweep:")


def _names(listed: tuple[list[dict], str]) -> list[str]:
    runs, refused = listed
    assert refused == "", refused
    return [r["name"] for r in runs]


def test_a_condition_in_the_filter_keeps_the_runs_whose_values_meet_it(piece, lag) -> None:
    """#68: a setting by its variable name, a number by its name, mixed with name words."""
    runs = [_run("sweep-a-1", {"rms_y": 0.7}, {"amplitude": 1.0, "shape": "sine", "noisy": False}),
            _run("sweep-a-2", {"rms_y": 1.4}, {"amplitude": 2.0, "shape": "sine", "noisy": True}),
            _run("square", {"rms_y": 2.0}, {"amplitude": 2.0, "shape": "square"}),
            _run("old", {}, {})]
    fields = piece["fields"]
    assert _names(view.listed(runs, "amplitude >= 2", fields)) == ["sweep-a-2", "square"]
    assert _names(view.listed(runs, "amplitude>=2 noisy = true", fields)) == ["sweep-a-2"], \
        "with spaces or none, and two conditions at once"
    assert _names(view.listed(runs, "rms_y < 1.5", fields)) == ["sweep-a-1", "sweep-a-2"]
    assert _names(view.listed(runs, "shape = SINE", fields)) == ["sweep-a-1", "sweep-a-2"]
    assert _names(view.listed(runs, "shape != sine", fields)) == ["square"], \
        "a run that saved no such value does not meet the condition"
    assert _names(view.listed(runs, "noisy = true", fields)) == ["sweep-a-2"]
    assert _names(view.listed(runs, "amplitude = 2.0", fields)) == ["sweep-a-2", "square"], \
        "a number equals a number however it is written"
    parted = [_run("x", {}, {"wave.amplitude": 3.0}), _run("y", {}, {"wave.amplitude": 1.0})]
    assert _names(view.listed(parted, "wave.amplitude > 2", lag["fields"])) == ["x"], \
        "a part's setting by its dotted name, as --set takes it"


def test_a_condition_the_filter_cannot_read_lists_no_run_and_says_why(piece) -> None:
    runs = [_run("a", {"rms_y": 0.7}, {"amplitude": 1.0, "shape": "sine"})]
    fields = piece["fields"]
    assert view.listed(runs, "ampl >= 2", fields) == (
        [], "No setting or number is named ampl (amplitude?)")
    assert view.listed(runs, "zzz = 1", fields) == ([], "No setting or number is named zzz")
    assert view.listed(runs, "shape < sine", fields) == ([], "shape < sine: < compares numbers")
    assert view.filter_hint(fields) == "Filter runs · duty >= 0.5", \
        "the piece's first setting that is a number, at its default"
    assert view.filter_hint([f for f in fields if f["type"] not in ("int", "float")]) == \
        "Filter runs"


def test_a_typed_value_is_read_as_its_setting_is_declared(piece, lag) -> None:
    """1.27: a number with its unit, a choice by a part of its word that one choice alone holds,
    and a part's setting by the end of its dotted name. On 1.26 ``fit_memory_s = 1s`` and
    ``noise_axes = mo`` listed no run and said nothing (RCWS, 2026-12-23)."""
    lags = [_run("fast", {}, {"tau": 0.05, "wave.amplitude": 3.0}),
            _run("slow", {}, {"tau": 1.0, "wave.amplitude": 1.0})]
    fields = lag["fields"]
    for typed in ("tau = 1s", "tau = 1 s", "tau=1s", "tau = 1"):
        assert _names(view.listed(lags, typed, fields)) == ["slow"], typed
    assert _names(view.listed(lags, "tau < 0.1 s wave.amplitude > 2", fields)) == ["fast"], \
        "the unit taken with the value, the condition after it still a condition"
    assert view.listed(lags, "tau = 1ms", fields) == ([], "tau = 1ms: a number in s is wanted")
    assert _names(view.listed(lags, "amplitude > 2", fields)) == ["fast"], \
        "a part's setting by the end of its dotted name"
    runs = [_run("a", {}, {"shape": "sine", "fail": "no"}),
            _run("b", {}, {"shape": "square", "fail": "crash"})]
    fields = piece["fields"]
    assert _names(view.listed(runs, "shape = sq", fields)) == ["b"]
    assert _names(view.listed(runs, "shape = SI", fields)) == ["a"]
    assert view.listed(runs, "fail = r", fields) == (
        [], "fail = r: fits more than one of crash, refuse")
    assert view.listed(runs, "shape = zz", fields) == ([], "shape = zz: is one of sine, square")


def test_a_filter_no_run_meets_says_which_condition_and_what_the_runs_hold(piece) -> None:
    runs = [_run("a", {}, {"amplitude": 1.0}), _run("b", {}, {"amplitude": 1.0}),
            _run("c", {}, {"amplitude": 2.0})]
    assert view.listed(runs, "amplitude = 3", piece["fields"]) == (
        [], "No run meets amplitude = 3; they hold 1 (2), 2 (1)")


def test_the_filter_offers_each_differing_settings_values_and_a_pick_writes_its_condition(
        piece) -> None:
    runs = [_run("a", {}, {"amplitude": 1.0, "shape": "sine"}),
            _run("b", {}, {"amplitude": 2.0, "shape": "sine"}),
            _run("c", {}, {"amplitude": 2.0, "shape": "sine"})]
    assert view.pick_values(runs, piece["fields"]) == [
        {"name": "amplitude", "label": "A", "values": [
            {"shown": "2", "typed": "2", "count": 2}, {"shown": "1", "typed": "1", "count": 1}]}], \
        "only the settings that differ, the most held value first"
    assert view.with_condition("seed amplitude >= 3", "amplitude", "2") == "seed amplitude = 2"
    assert view.with_condition("", "tracker.noise_axes", "motion") == "tracker.noise_axes = motion"
    assert view.with_condition("noise_axes = mo x", "tracker.noise_axes", "motion") == \
        "x tracker.noise_axes = motion", "a condition by the end of the dotted name is replaced"


def test_the_runs_sort_by_name_or_by_a_number_each_way_with_none_last() -> None:
    runs = [dict(r, notes=[]) for r in (
        _run("run-10", {"rms_y": 2.0}, {}), _run("run-2", {"rms_y": 1.0}, {}),
        _run("run-1", {"rms_y": 2.0}, {}), _run("old", {}, {}, specs=[]))]
    assert [r["name"] for r in view.ordered(runs, view.NEWEST)] == [r["name"] for r in runs]
    assert [r["name"] for r in view.ordered(runs, view.BY_NAME)] == [
        "old", "run-1", "run-2", "run-10"], "the numbers in names in order"
    assert [r["name"] for r in view.ordered(runs, "rms_y")] == [
        "run-10", "run-1", "run-2", "old"], "highest first, equal values newest first, none last"
    assert [r["name"] for r in view.ordered(runs, "rms_y", highest=False)] == [
        "run-2", "run-10", "run-1", "old"]
    assert [row["value"] for row in view.run_rows(runs, "rms_y")] == ["2", "1", "2", "—"]
    assert [row["value"] for row in view.run_rows(runs, view.BY_NAME)] == ["", "", "", ""]
    menu = view.sort_options(runs, "names")
    assert menu == {"Runs": {"Newest first": view.NEWEST, "Name": view.BY_NAME},
                    "Outputs": {"RMS of y [V]": "rms_y"}, "Timing": {"Run time [s]": "run_time_s"}}


def test_the_filter_suggests_each_setting_and_number_by_its_name_and_the_words_shown(piece) -> None:
    """The names a condition is written with, beside the words the page shows them by: the
    form's for a setting, the compare table's for a number, the settings first."""
    runs = [_run("a", {"rms_y": 0.7}, {})]
    names = view.filter_names(runs, piece["fields"], "names")
    settings = [n for n in names if n["name"] in {f["name"] for f in piece["fields"]}]
    assert names[:len(settings)] == settings == [
        {"name": f["name"], "label": term(f), "group": f["group"]} for f in piece["fields"]]
    assert names[len(settings):] == [
        {"name": "rms_y", "label": "RMS of y [V]", "group": "Outputs"},
        {"name": "run_time_s", "label": "Run time [s]", "group": "Timing"}]
