"""Runs pooled into their mean are weighted by the draws each is a mean of, and drawn inside the
band their panel gives for a mean of all their draws (``Series.averaged``, ``Series.mean_band``).
On the made-up wave's y: the mean of ``draws`` Gaussian draws about u, its band u ± z σ/√n."""

from __future__ import annotations

import dataclasses
import importlib
import json
from statistics import NormalDist

import numpy as np
import pytest

from runlab import Series, cli
from runlab.figure.chart import chart_of, mean_band_of, pool_refusal
from runlab.testing import check_project
from tests.toy import wave

SIGMA = 0.5
Z = NormalDist().inv_cdf(0.975)
#: The module, which the package's own ``draw`` function hides under its name.
draw_module = importlib.import_module("runlab.figure.draw")


def _run(name: str, seed: int, draws: int, **more) -> tuple[str, wave.Record]:
    cfg = wave.Config(noise=SIGMA, seed=seed, draws=draws, **more)
    return name, dataclasses.replace(wave.run(cfg), name=name)


def _noise(seed: int) -> np.ndarray:
    return np.random.default_rng(seed).standard_normal(wave.Config().samples)


#: Three runs that share no draw: seed 1; seeds 2, 3, 4; seeds 5, 6. Six draws in all.
def _three() -> list[tuple[str, wave.Record]]:
    return [_run("a", 1, 1), _run("b", 2, 3), _run("c", 5, 2)]


def test_a_run_of_several_draws_is_their_mean_from_the_seed_on() -> None:
    _, one = _run("one", 7, 1)
    assert np.array_equal(one.y, one.u + SIGMA * _noise(7)), "one draw: the seed's own"
    _, three = _run("three", 7, 3)
    assert np.array_equal(three.y, three.u + SIGMA * np.mean([_noise(7), _noise(8), _noise(9)],
                                                             axis=0))


def test_runs_pool_into_the_mean_of_all_their_draws_inside_its_band() -> None:
    pairs = _three()
    assert pool_refusal(pairs, "y", "mean") == ""
    [axes] = chart_of(pairs, "y", runs="mean").axes
    [line], [band] = axes.lines, axes.bands
    (_, a), (_, b), (_, c) = pairs
    assert line.label == "Mean of 3 runs · y"
    assert np.array_equal(line.y, (1 * a.y + 3 * b.y + 2 * c.y) / 6), "each run by its draws"
    every = a.u + SIGMA * np.mean([_noise(seed) for seed in range(1, 7)], axis=0)
    assert np.allclose(line.y, every, rtol=0, atol=1e-14), "the mean of the six draws themselves"
    half = Z * SIGMA / np.sqrt(6)
    assert band.label == "95% interval of the mean, N = 6"
    assert np.array_equal(band.lo, a.u - half) and np.array_equal(band.hi, a.u + half)


def test_runs_pool_into_their_rms_by_their_draws_with_no_band() -> None:
    pairs = _three()
    [axes] = chart_of(pairs, "y", runs="rms").axes
    (_, a), (_, b), (_, c) = pairs
    assert np.array_equal(axes.lines[0].y, np.sqrt((a.y ** 2 + 3 * b.y ** 2 + 2 * c.y ** 2) / 6))
    assert axes.bands == ()


def test_the_band_of_a_mean_is_drawn_for_pooled_runs_only() -> None:
    pairs = _three()
    assert chart_of(pairs[:1], "y").axes[0].bands == (), "one run alone"
    assert chart_of(pairs, "y").axes[0].bands == (), "overlaid"
    assert all(ax.bands == () for ax in chart_of(pairs, "y", runs="rows").axes), "a row each"


def test_runs_that_share_a_draw_do_not_pool() -> None:
    pairs = [_run("a", 1, 3), _run("b", 3, 1)]
    assert pool_refusal(pairs, "y", "mean") == "runs a and b make the same draw: both use seed 3"
    with pytest.raises(ValueError, match="cannot be pooled by mean: runs a and b make the same"):
        chart_of(pairs, "y", runs="mean")


def test_runs_whose_panels_give_different_bands_do_not_pool_by_their_mean() -> None:
    (_, a), (_, b) = _run("a", 1, 1), _run("b", 2, 1)
    pairs = [("a", a), ("b", dataclasses.replace(b, u=b.u + 1.0))]
    assert pool_refusal(pairs, "y", "mean") == \
        "the runs' charts give different bands for a mean of 2 draws"
    assert pool_refusal(pairs, "y", "rms") == "", "an RMS draws no band"


def test_a_panel_declares_the_band_of_a_mean_only_with_a_mean_and_at_least_one_draw() -> None:
    held = dict(name="p", x=[0.0, 1.0], x_label="t", y_label="y", traces=(("y", [0.0, 1.0]),))
    with pytest.raises(ValueError, match="declares the band of a mean but no 'mean' pooling"):
        Series(**held, pooled=("rms",), mean_band=lambda n: ("band", 0.0, 1.0))
    with pytest.raises(ValueError, match="averages 0 draws; at least 1"):
        Series(**held, pooled=("mean",), averaged=0)
    plain = Series(**held, pooled=("mean",))
    assert plain.averaged == 1 and mean_band_of(plain, 4) == ()


def test_a_band_edge_of_another_length_is_refused_and_the_projects_check_finds_it(
        tmp_path, monkeypatch) -> None:
    path = wave.run(wave.Config(noise=SIGMA)).save(tmp_path / "results" / "wave" / "held.json")
    check_project(runs=[path], sources=[])
    monkeypatch.setattr(wave.Record, "_interval", lambda self, n: ("band", self.u[:-1], 1.0))
    with pytest.raises(AssertionError, match="the chart 'y' does not draw .*its band of a mean "
                                             "of 1 draws has an edge of 39 values against 40"):
        check_project(runs=[path], sources=[])


# --- runs of several settings pool group by group (1.23) -------------------------------------

def _groups(amplitudes=(1.0, 2.0), seeds=(1, 2, 3), **more) -> list[tuple[str, wave.Record]]:
    """A run per amplitude and seed: a group per amplitude, its runs differing in the seed."""
    return [_run(f"A{a:g}-s{s}", s, 1, amplitude=a, **more) for a in amplitudes for s in seeds]


def _no_band(monkeypatch, *, u: bool = False) -> None:
    """The wave's y pooled by its mean with no band of a mean declared (and, with ``u``, the wave
    beside it as a second trace)."""
    def series(self):
        traces = (("y", self.y),) + ((("u", self.u),) if u else ())
        return (Series(name="y", x=self.t, x_label="t", y_label="y", traces=traces,
                       pooled=("mean", "rms"), averaged=self.config.draws),)
    monkeypatch.setattr(wave.Record, "series", series)


def test_runs_of_two_amplitudes_pool_into_a_line_per_group_each_inside_its_own_band() -> None:
    pairs = _groups()
    assert pool_refusal(pairs, "y", "mean") == "" and pool_refusal(pairs, "y", "rms") == ""
    [axes] = chart_of(pairs, "y", runs="mean").axes
    assert [ln.label for ln in axes.lines] == ["A = 1 — Mean of 3 runs · y",
                                               "A = 2 — Mean of 3 runs · y"]
    assert axes.lines[0].color != axes.lines[1].color, "a colour per group"
    for line, band, group in zip(axes.lines, axes.bands, (pairs[:3], pairs[3:])):
        ys = np.array([rec.y for _, rec in group])
        assert np.array_equal(line.y, np.ones(3) @ ys / 3), "the mean of the group's own runs"
        half = Z * SIGMA / np.sqrt(3)
        u = group[0][1].u
        assert band.label.endswith("95% interval of the mean, N = 3")
        assert np.array_equal(band.lo, u - half) and np.array_equal(band.hi, u + half)
        assert band.color == line.color, "a group's band in its group's colour"
    [rms] = chart_of(pairs, "y", runs="rms").axes
    for line, group in zip(rms.lines, (pairs[:3], pairs[3:])):
        ys = np.array([rec.y for _, rec in group])
        assert np.array_equal(line.y, np.sqrt(np.ones(3) @ ys ** 2 / 3))
    assert rms.bands == ()


def test_where_no_band_of_a_mean_is_declared_each_group_is_drawn_inside_its_spread(
        monkeypatch) -> None:
    _no_band(monkeypatch)
    pairs = _groups()
    [axes] = chart_of(pairs, "y", runs="mean").axes
    assert [b.label for b in axes.bands] == [
        "A = 1 — ±1 standard deviation of 3 runs · y", "A = 2 — ±1 standard deviation of 3 runs · y"]
    for band, group in zip(axes.bands, (pairs[:3], pairs[3:])):
        ys = np.array([rec.y for _, rec in group])
        sd = ys.std(axis=0, ddof=1)
        assert np.allclose(band.lo, ys.mean(axis=0) - sd, rtol=0, atol=1e-14)
        assert np.allclose(band.hi, ys.mean(axis=0) + sd, rtol=0, atol=1e-14)
    # one group: the same spread, under the words of old
    [alone] = chart_of(pairs[:3], "y", runs="mean").axes
    assert [b.label for b in alone.bands] == ["±1 standard deviation of 3 runs · y"]
    # no spread of one run, nor of runs that are means of different numbers of draws, nor an RMS
    lonely = pairs[:3] + [_run("A2-s1", 1, 1, amplitude=2.0)]
    assert [b.label for b in chart_of(lonely, "y", runs="mean").axes[0].bands] == [
        "A = 1 — ±1 standard deviation of 3 runs · y"]
    mixed = [_run("a", 1, 1), _run("b", 2, 3)]
    assert chart_of(mixed, "y", runs="mean").axes[0].bands == ()
    assert chart_of(pairs, "y", runs="rms").axes[0].bands == ()


def test_a_trace_every_group_holds_alike_is_drawn_once_and_said_to_be(monkeypatch) -> None:
    _no_band(monkeypatch, u=True)
    quiet = [(f"quiet-s{s}", dataclasses.replace(wave.run(wave.Config(noise=0.25, seed=s)),
                                                 name=f"quiet-s{s}")) for s in (4, 5, 6)]
    pairs = _groups(amplitudes=(1.0,)) + quiet          # two groups: σ 0.5 and 0.25, one wave u
    [axes] = chart_of(pairs, "y", runs="mean").axes
    assert [ln.label for ln in axes.lines] == [
        "σ = 0.5 — Mean of 3 runs · y", "Mean of 6 runs · u (identical in every group)",
        "σ = 0.25 — Mean of 3 runs · y"]
    assert np.allclose(axes.lines[1].y, pairs[0][1].u, rtol=0, atol=1e-15), "the one wave"


def test_groups_are_refused_as_one_group_is_and_drawn_on_their_own_grids() -> None:
    shared = _groups(seeds=(1, 2))[:2] + [_run("A2-s1", 1, 3, amplitude=2.0),
                                          _run("A2-s3", 3, 1, amplitude=2.0)]
    assert pool_refusal(shared, "y", "mean") == \
        "runs A2-s1 and A2-s3 make the same draw: both use seed 3"
    alone = [_run("A1", 1, 1, amplitude=1.0), _run("A2", 1, 1, amplitude=2.0)]
    assert pool_refusal(alone, "y", "mean") == \
        "the runs differ in A: only runs that differ in their Seed alone pool", "no group of two"
    grids = _groups(amplitudes=(1.0,)) + [_run(f"N20-s{s}", s, 1, samples=20) for s in (4, 5)]
    [axes] = chart_of(grids, "y", runs="rms").axes
    assert [len(ln.x) for ln in axes.lines] == [40, 20], "each group on its own grid"
    split = [grids[0], (grids[1][0], dataclasses.replace(grids[1][1], t=grids[1][1].t * 2))]
    assert pool_refusal(split, "y", "mean") == "the runs are on different time grids"


def test_saved_runs_of_several_draws_pool_into_a_still_with_its_band(tmp_path, monkeypatch) -> None:
    out = tmp_path / "results"
    for name, seed, draws in (("a", 1, 1), ("b", 2, 3)):
        cli.main(["run", "wave", "--set", f"noise={SIGMA}", "--set", f"seed={seed}",
                  "--set", f"draws={draws}", "--name", name, "--out-dir", str(out)])
    records = sorted(str(p) for p in (out / "wave").glob("*.json"))
    assert json.loads((out / "wave" / "b.json").read_text())["config"]["draws"] == 3
    drawn, panels = tmp_path / "drawn", []
    render = draw_module.render
    monkeypatch.setattr(draw_module, "render",
                        lambda panel, *a, **k: panels.append(panel) or render(panel, *a, **k))
    assert cli.main(["draw", *records, "--panel", "y", "--runs", "mean",
                     "--out-dir", str(drawn)]) == 0
    assert (drawn / "y.png").is_file()
    assert json.loads((drawn / "y.png.json").read_text())["traces"] == ["Mean of 2 runs · y"]
    assert [b.label for b in panels[0].axes[0].bands] == ["95% interval of the mean, N = 4"]
