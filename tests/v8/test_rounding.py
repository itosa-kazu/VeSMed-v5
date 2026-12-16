"""Rounding-level crossings of a cell's physical range: placed on the bound and counted; past atol, stopped by name."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from _model import Model, problems
from v8 import absent, background, disease, ensemble, integrate, integrate_sens, rounding, s12_base
from v8.background_schema import Action
from v8.names import Place

ATOL = 1e-8
PLACE = Place("(test)", None, "")


def base_model() -> Model:
    return (Model().cell("d.z", mean=0.0).cell("d.f", category="fraction", mean=1.0).cell("d.x", mean=4.0)
            .mech("  - {target: d.z, role: clearance, source: d.z, kernel: linear, weight: 1.0}\n"
                  "  - {target: d.f, role: clearance, source: d.f, kernel: linear, weight: 0.0}\n"
                  "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 0.5}\n",
                  ["d.z", "d.f", "d.x"]))


def model():
    loaded = base_model().load()
    assert problems(loaded) == [], problems(loaded)
    c = loaded.compiled
    y, present, found = absent.initial_state(c, {"d.z": 0.0, "d.f": 1.0, "d.x": 4.0})
    assert found == []
    return c, y, present


def disease_with_onset(actions_yaml: str) -> disease.DiseaseModel:
    m = base_model()
    m.files["diseases/toy_j.yaml"] = (
        "disease_id: toy_j\nname_ja: 玩具\nname_en: Toy\n"
        "propensity: {form: log_hazard_per_year, intercept: -3.0}\n"
        "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.5}\n"
        "intensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
        "on_onset:\n" + actions_yaml)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        dm = disease.load(root)
    assert dm.problems == [], [p.text() for p in dm.problems]
    return dm


def pushed(cell: int, by: float, after: float, history: bool = True):
    """Solver.step that, once the walk is past ``after`` hours, moves ``cell`` by ``by`` in the solver's state
    (its value, and with ``history`` also the row its next prediction starts from)."""
    real = integrate.Solver.step

    def step(self):
        message = real(self)
        if self.status != "failed" and self.t > after:
            self.y[cell] += by
            if history:
                self.D[0, cell] += by
        return message
    return mock.patch.object(integrate.Solver, "step", step)


class Settle(unittest.TestCase):
    def test_only_cells_outside_by_at_most_atol_move_and_only_onto_the_bound(self):
        c, _, present = model()
        z, f, x = (c.cells.index(n) for n in ("d.z", "d.f", "d.x"))
        atol = np.full(c.n, ATOL)
        y = np.zeros(c.n)
        y[z], y[f], y[x] = -1e-25, 1.0 + 0.5 * ATOL, -2 * ATOL
        placed = rounding.settle(c, y, present, atol)
        self.assertEqual(sorted((c.cells[i], round(d / ATOL, 6)) for i, d in placed), [("d.f", 0.5), ("d.z", 0.0)])
        self.assertEqual((y[z], y[f], y[x]), (0.0, 1.0, -2 * ATOL))          # past atol: left as it is
        inside = np.array([1e-30, 1.0 - 1e-17, 3.0])
        before = inside.copy()
        self.assertEqual(rounding.settle(c, inside, present, atol), [])
        np.testing.assert_array_equal(inside, before)                        # nothing inside the range moves

    def test_tally_and_its_lines(self):
        tally: dict = {}
        c, _, _ = model()
        z = c.cells.index("d.z")
        rounding.note(tally, c, [(z, 1e-25), (z, 3e-25)], np.full(c.n, ATOL))
        rounding.merge(tally, {"d.z": [2, 2e-25, ATOL], "d.f": [1, 1e-9, ATOL]})
        self.assertEqual(tally, {"d.z": [4, 3e-25, ATOL], "d.f": [1, 1e-9, ATOL]})
        text = rounding.lines(tally, {"d.z": "ゼット"})
        self.assertIn("共 5 次，2 个格", text[0])
        self.assertEqual(text[1], "- d.z（ゼット）：4 次，最大出界量 3e-25（这一格的 atol = 1e-08）")
        self.assertEqual(rounding.lines({})[0][-5:], "：0 次。")


class Walk(unittest.TestCase):
    def test_minus_1e_25_on_an_exact_zero_is_placed_back_and_counted_not_rejected(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        with pushed(z, -1e-25, 1.0):
            r = integrate.run(c, y, present, 0.0, 10.0, t_out=[5.0, 10.0], atol=ATOL)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.stats["rejected"], 0)
        self.assertEqual(r.y[:, z].tolist(), [0.0, 0.0])
        self.assertEqual(r.y_end[z], 0.0)
        count, worst, atol = r.snapped["d.z"]
        self.assertGreater(count, 0)
        self.assertEqual((worst, atol), (1e-25, ATOL))
        self.assertEqual(list(r.snapped), ["d.z"])

    def test_ten_times_atol_stops_by_name_as_before(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        with pushed(z, -10 * ATOL, 1.0, history=False):
            r = integrate.run(c, y, present, 0.0, 10.0, atol=ATOL)
        self.assertTrue(r.stopped)
        text = "\n".join(p.text() for p in r.stopped)
        self.assertIn("model/patient_schema/cells.yaml:3: d.z: t = ", text)
        self.assertIn(f"d.z = {-10 * ATOL:.6g}，出了不为负的范围；往那边推它的通路：没有", text)
        self.assertEqual(r.snapped, {})
        self.assertLess(r.y_end[z], 0.0)                                     # reported as it is, not placed

    def test_at_a_breakpoint_too(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        y[z] = -1e-25
        r = integrate.run(c, y, present, 0.0, 1.0, atol=ATOL)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.snapped, {"d.z": [1, 1e-25, ATOL]})
        y[z] = -10 * ATOL
        r = integrate.run(c, y, present, 0.0, 1.0, atol=ATOL)
        self.assertIn("出了不为负的范围", r.stopped[0].message)


class Jumps(unittest.TestCase):
    """约定 2.4 line 298: discrete jumps (disease onsets and background events) settle cells outside by at most their
    own per-cell atol onto the bound and count in snaps / snapped; past atol stops by name; in-range cells keep every
    bit."""

    def test_onset_jump_settles_within_atol_and_stops_past_atol(self):
        c, y, present = model()
        z, f = c.cells.index("d.z"), c.cells.index("d.f")
        atol_map = {"d.z": 1e-8, "d.f": 3e-7, "d.x": 1e-5}
        atol_vec = np.array([atol_map[n] for n in c.cells], dtype=float)
        f_dist = float((1.0 + 2e-7) - 1.0)     # > d.z's atol (1e-8), < d.f's own atol (3e-7)
        actions_ok = (Action("d.z", "subtract", 4e-9, "none", 1.0, PLACE),
                      Action("d.f", "add", 2e-7, "none", 1.0, PLACE))
        r = integrate_sens.run(c, y, present, 0.0, 5.0, onsets=(integrate_sens.Onset(2.0, 0.0, actions_ok),),
                               S0=np.eye(c.n), t_out=[3.0, 5.0], atol=atol_vec)
        self.assertEqual(r.stopped, [])
        self.assertIsNone(r.halt)
        self.assertEqual((r.y[0, z], r.y_end[z], r.y[0, f], r.y_end[f]), (0.0, 0.0, 1.0, 1.0))
        self.assertEqual(r.snaps, {"d.z": (1, 4e-9), "d.f": (1, f_dist)})

        dm_ok = disease_with_onset("  - {var: d.z, op: subtract, value: 4.0e-9, scale_with_intensity: none}\n"
                                   "  - {var: d.f, op: add, value: 2.0e-7, scale_with_intensity: none}\n")
        none_in = disease.Held(background.Schedule(20.0, 20.0, 0.0), 0.0)
        course = disease.walk(dm_ok, y, present, 0.0, 5.0, [disease.Onset("toy_j", 2.0, 0.0)], none_in,
                              t_out=[3.0, 5.0], atol=atol_vec)
        self.assertEqual(course.stopped, [])
        self.assertEqual((course.y[0, z], course.y_end[z], course.y[0, f], course.y_end[f]), (0.0, 0.0, 1.0, 1.0))
        self.assertEqual(course.snapped, {"d.z": [1, 4e-9, 1e-8], "d.f": [1, f_dist, 3e-7]})

        actions_bad = (Action("d.z", "subtract", 2e-8, "none", 1.0, PLACE),)   # > d.z's atol (1e-8)
        r_bad = integrate_sens.run(c, y, present, 0.0, 5.0, onsets=(integrate_sens.Onset(2.5, 0.0, actions_bad),),
                                   S0=np.eye(c.n), atol=atol_vec)
        self.assertTrue(r_bad.stopped)
        bad_text = "\n".join(p.text() for p in r_bad.stopped)
        self.assertIn("d.z", bad_text)
        self.assertIn("t = 2.5 h", bad_text)
        self.assertEqual(r_bad.snaps, {})

        dm_bad = disease_with_onset("  - {var: d.z, op: subtract, value: 2.0e-8, scale_with_intensity: none}\n")
        course_bad = disease.walk(dm_bad, y, present, 0.0, 5.0, [disease.Onset("toy_j", 2.5, 0.0)], none_in,
                                  atol=atol_vec)
        self.assertTrue(course_bad.stopped)
        course_text = "\n".join(p.text() for p in course_bad.stopped)
        self.assertIn("d.z", course_text)
        self.assertIn("t = 2.5 h", course_text)
        self.assertEqual(course_bad.snapped, {})

    def test_background_event_jump_settles_within_atol_and_stops_past_atol(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        atol_map = {"d.z": 1e-8, "d.f": 3e-7, "d.x": 1e-5}
        atol_vec = np.array([atol_map[n] for n in c.cells], dtype=float)
        jump_ok = background.Jump(3.0, "bg.ev", 0.0, (Action("d.z", "subtract", 6e-9, "none", 1.0, PLACE),))
        r = integrate_sens.run(c, y, present, 0.0, 5.0, onsets=s12_base.onsets_of((jump_ok,)),
                               S0=np.eye(c.n), t_out=[4.0, 5.0], atol=atol_vec)
        self.assertEqual(r.stopped, [])
        self.assertIsNone(r.halt)
        self.assertEqual((r.y[0, z], r.y_end[z]), (0.0, 0.0))
        self.assertEqual(r.snaps, {"d.z": (1, 6e-9)})

        walker = ensemble.Walker(base_model().load_all(), 20.0, 20.0, {}, 1, 0)
        sch_ok = background.Schedule(20.0, 20.0 + 5.0 / 8766.0, 5.0, jumps=[jump_ok])
        tally_ok: dict = {}
        y_end, _, found = walker.walk_one((y, present, sch_ok), atol_vec, tally_ok)
        self.assertEqual(found, [])
        self.assertEqual(y_end[z], 0.0)
        self.assertEqual(tally_ok, {"d.z": [1, 6e-9, 1e-8]})

        jump_bad = background.Jump(3.5, "bg.ev", 0.0, (Action("d.z", "subtract", 2e-8, "none", 1.0, PLACE),))
        r_bad = integrate_sens.run(c, y, present, 0.0, 5.0, onsets=s12_base.onsets_of((jump_bad,)),
                                   S0=np.eye(c.n), atol=atol_vec)
        self.assertTrue(r_bad.stopped)
        bad_text = "\n".join(p.text() for p in r_bad.stopped)
        self.assertIn("d.z", bad_text)
        self.assertIn("t = 3.5 h", bad_text)
        self.assertEqual(r_bad.snaps, {})

        sch_bad = background.Schedule(20.0, 20.0 + 5.0 / 8766.0, 5.0, jumps=[jump_bad])
        tally_bad: dict = {}
        _, _, found_bad = walker.walk_one((y, present, sch_bad), atol_vec, tally_bad)
        self.assertTrue(found_bad)
        walk_text = "\n".join(p.text() for p in found_bad)
        self.assertIn("d.z", walk_text)
        self.assertIn("t = 3.5 h", walk_text)
        self.assertEqual(tally_bad, {})

    def test_in_range_cells_unchanged_bit_for_bit_at_jump_settle(self):
        m = (Model()
             .cell("d.z", mean=0.0)
             .cell("d.x", mean=1e-30)
             .cell("d.f", category="fraction", mean=float(1.0 - 1e-16))
             .cell("d.s", scale="signed", category="balance", mean=-0.7654321098765432)
             .cell("d.l", scale="log", category="load", mean=-1.2345678901234567)
             .cell("d.c", scale="log_capacity", category="capacity", mean=0.3333333333333333)
             .mech("  - {target: d.z, role: clearance, source: d.z, kernel: linear, weight: 0.0}\n", ["d.z"]))
        loaded = m.load_all()
        self.assertEqual(loaded.problems, [])
        c = loaded.compiled
        init = {"d.z": 0.0, "d.x": 1e-30, "d.f": float(1.0 - 1e-16), "d.s": -0.7654321098765432,
                "d.l": -1.2345678901234567, "d.c": 0.3333333333333333}
        y, present, found = absent.initial_state(c, init)
        self.assertEqual(found, [])
        idx = c.index()
        acts = (Action("d.z", "subtract", 3e-9, "none", 1.0, PLACE),
                Action("d.s", "add", 0.125, "none", 1.0, PLACE))
        want = y.copy()
        want[idx["d.s"]] = y[idx["d.s"]] + 0.125
        atol_vec = np.full(c.n, 1e-8)

        r = integrate_sens.run(c, y, present, 0.0, 0.0, onsets=(integrate_sens.Onset(0.0, 0.0, acts),),
                               S0=np.eye(c.n), t_out=[0.0], atol=atol_vec)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.snaps, {"d.z": (1, 3e-9)})
        self.assertEqual(r.y_end[idx["d.z"]], 0.0)
        for name in ("d.x", "d.f", "d.s", "d.l", "d.c"):
            k = idx[name]
            self.assertEqual(r.y_end[k:k + 1].tobytes(), want[k:k + 1].tobytes(), name)
            self.assertEqual(r.y[0, k:k + 1].tobytes(), want[k:k + 1].tobytes(), name)

        sch = background.Schedule(20.0, 20.0, 0.0, jumps=[background.Jump(0.0, "bg.ev", 0.0, acts)])
        tally: dict = {}
        y_w, _, found_w = ensemble.Walker(loaded, 20.0, 20.0, {}, 1, 0).walk_one((y, present, sch), atol_vec, tally)
        self.assertEqual(found_w, [])
        self.assertEqual(tally, {"d.z": [1, 3e-9, 1e-8]})
        self.assertEqual(y_w[idx["d.z"]], 0.0)
        for name in ("d.x", "d.f", "d.s", "d.l", "d.c"):
            k = idx[name]
            self.assertEqual(y_w[k:k + 1].tobytes(), want[k:k + 1].tobytes(), name)


if __name__ == "__main__":
    unittest.main()
