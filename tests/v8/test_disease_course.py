"""Onsets on a person (写法约定 t5c §7.2): on_onset at t, the disease's fluxes from t on reading the two local names,
several instances on one person, the analytic Jacobian of the joint system, d/dξ and d/dt in closed form.
Toy fixtures only (``toy.*``, arbitrary numbers), each checked against hand arithmetic or a difference."""
from __future__ import annotations

import math
import unittest
import unittest.mock

import numpy as np

from test_disease import toy_model, load
from v8 import absent, background, disease as D, integrate
from v8.jacobian import AnalyticJacobian
from v8.rhs import Rhs

HEAD = "name_ja: 玩具\nname_en: Toy\npropensity: {form: log_hazard_per_year, intercept: -5.0}\n" \
       "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 1.0}\nintensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
TOY_A = "disease_id: toy_a\n" + HEAD + """on_onset:
  - {var: toy.load, op: add, value: 2.0, scale_with_intensity: exp}
variables_written: [toy.load]
fluxes:
  - {target: toy.load, role: clearance, source: toy.load, kernel: linear, weight: 0.1}
"""
TOY_B = "disease_id: toy_b\n" + HEAD + """variables_written: [toy.acc]
fluxes:
  - {target: toy.acc, role: production, source: disease.time_since_onset_h, kernel: linear, weight: 0.5}
  - {target: toy.acc, role: production, source: disease.intensity, kernel: linear, weight: 0.3}
"""
TOY_C = "disease_id: toy_c\n" + HEAD + """on_onset:
  - {var: toy.germ, op: seed_log, value: 1.0, scale_with_intensity: add}
variables_written: [toy.germ]
fluxes:
  - {target: toy.germ, role: signed_rate, weight: 0.2}
"""
TOY_D = "disease_id: toy_d\n" + HEAD + """on_onset:
  - {var: toy.load, op: add, value: 1.0, scale_with_intensity: exp, intensity_scale: 0.5}
  - {var: toy.x, op: scale_exp, value: 0.2, scale_with_intensity: add}
  - {var: toy.frac, op: approach_one, value: 0.5, scale_with_intensity: exp}
  - {var: toy.cap, op: subtract, value: 0.3, scale_with_intensity: add, intensity_scale: 0.7}
  - {var: toy.germ, op: seed_log, value: 0.5, scale_with_intensity: add}
  - {var: toy.germ, op: seed_log, value: 0.2, scale_with_intensity: exp}
  - {var: toy.load, op: add, value: 0.4, scale_with_intensity: none}
variables_written: [toy.load, toy.x, toy.frac, toy.cap, toy.germ]
fluxes:
  - target: toy.load
    role: clearance
    source: toy.load
    kernel: linear
    weight: 0.2
    gates:
      - {var: disease.time_since_onset_h, transform: sigmoid, midpoint: 5.0, slope: 0.5}
      - {var: toy.x, transform: hill, K: 1.0, n: 2.0}
  - target: toy.x
    role: production
    source: disease.intensity
    kernel: exp
    scale: 0.5
    weight: 0.1
    gates: [{var: toy.load, transform: inv_hill, K: 1.0, n: 1.0}]
  - target: toy.frac
    role: target_equilibrium
    tau_h: 10.0
    base: 0.5
    add_terms:
      - {var: disease.time_since_onset_h, weight: 0.01, gates: [{var: toy.x, transform: hill, K: 1.0, n: 1.0}]}
  - {target: toy.cap, role: signed_rate, source: disease.intensity, kernel: tanh, weight: 0.05}
  - {target: toy.germ, role: signed_rate, source: toy.germ, kernel: linear, scale: -0.1, weight: 1.0}
"""

M = toy_model()
for name, text in (("a", TOY_A), ("b", TOY_B), ("c", TOY_C), ("d", TOY_D)):
    M.files[f"diseases/{name}.yaml"] = text
DM = load(M)
C0 = DM.model.compiled
START = {"toy.x": 1.0, "toy.ramp": 2.0, "toy.frac": 0.3, "toy.cap": 0.2}
NONE = D.Held(background.Schedule(20.0, 20.0, 0.0), 0.0)
TIGHT = dict(rtol=1e-10, atol=1e-12)


def start():
    y, p, found = absent.initial_state(C0, START)
    assert not found, found
    return y, p


def walk(onsets, t_stop, t_out, t0=0.0):
    y, p = start()
    return D.walk(DM, y, p, t0, t_stop, onsets, NONE, t_out=t_out, **TIGHT)


def col(course, name):
    return course.y[:, C0.index()[name]]


class Onsets(unittest.TestCase):
    def test_fixture_is_clean(self):
        self.assertEqual([p.text() for p in DM.problems], [])

    def test_on_onset_then_clearance(self):
        xi = 0.3
        r = walk([D.Onset("toy_a", 5.0, xi)], 30.0, [0.0, 5.0, 10.0, 30.0])
        self.assertEqual(r.stopped, [])
        want = [0.0, 0.0, 2 * math.exp(xi) * math.exp(-0.5), 2 * math.exp(xi) * math.exp(-2.5)]
        np.testing.assert_allclose(col(r, "toy.load"), want, rtol=1e-8, atol=1e-12)   # at 5.0: just before the onset
        np.testing.assert_allclose(col(r, "toy.ramp"), [2.0, 2.05, 2.1, 2.3], rtol=1e-10)   # the model's own flux runs on

    def test_the_walk_takes_the_group_default_solver_and_notes_rounding(self):
        seen, real = [], integrate.run

        def spy(*a, **kw):
            seen.append((kw["solver"], kw["jacobian"]))
            return real(*a, **kw)

        y, p = start()
        with unittest.mock.patch.object(integrate, "run", spy):
            r = D.walk(DM, y, p, 0.0, 10.0, [D.Onset("toy_a", 5.0, 0.3)], NONE, **TIGHT)
            D.walk(DM, y, p, 0.0, 10.0, [D.Onset("toy_a", 5.0, 0.3)], NONE, solver="lu", jacobian="difference",
                   **TIGHT)
        self.assertEqual(seen, [(integrate.SOLVER, integrate.JACOBIAN)] * 2 + [("lu", "difference")] * 2)
        self.assertEqual(r.snapped, {})   # nothing outside its range here: an empty tally

    def test_onset_at_the_start_shows_after(self):
        r = walk([D.Onset("toy_a", 0.0, -0.2)], 1.0, [0.0])
        self.assertAlmostEqual(col(r, "toy.load")[0], 2 * math.exp(-0.2), places=12)

    def test_local_names_and_instances_side_by_side(self):
        on = [D.Onset("toy_a", 5.0, 0.3, "a1"), D.Onset("toy_a", 12.0, -0.4, "a2"), D.Onset("toy_b", 8.0, 0.7)]
        r = walk(on, 40.0, [20.0, 40.0])
        self.assertEqual(r.stopped, [])
        for k, t in enumerate((20.0, 40.0)):
            # each instance brings its own copy of the clearance: from 12 h on two of them act on toy.load
            load_ = (2 * math.exp(0.3) * math.exp(-0.1 * 7) + 2 * math.exp(-0.4)) * math.exp(-0.2 * (t - 12))
            acc = 0.25 * (t - 8) ** 2 + 0.3 * 0.7 * (t - 8)
            self.assertAlmostEqual(col(r, "toy.load")[k], load_, delta=1e-7 * load_)
            self.assertAlmostEqual(col(r, "toy.acc")[k], acc, delta=1e-8 * acc)
        self.assertEqual([s for s in r.switches if s[2] == "onset"], [(5.0, "a1", "onset"), (8.0, "toy_b", "onset"),
                                                                     (12.0, "a2", "onset")])

    def test_seed_log_activates_an_absent_log_cell(self):
        r = walk([D.Onset("toy_c", 3.0, 0.5)], 10.0, [2.0, 10.0])
        self.assertTrue(math.isnan(col(r, "toy.germ")[0]))
        self.assertAlmostEqual(col(r, "toy.germ")[1], 1.0 + 0.5 + 0.2 * 7.0, places=8)

    def test_problems_are_named(self):
        r = walk([D.Onset("toy_a", -1.0, 0.0)], 5.0, [])
        self.assertIn("早于这一段的起点", r.stopped[0].message)
        r = walk([D.Onset("toy_a", 1.0, 0.0), D.Onset("toy_a", 2.0, 0.0)], 5.0, [])
        self.assertIn("同一个实例名用了两次", r.stopped[0].message)
        r = walk([D.Onset("toy_zz", 1.0, 0.0)], 5.0, [])
        self.assertIn("没有这个病", r.stopped[0].message)

    def test_same_compiled_system(self):
        c = D.compiled_for(DM, (D.Onset("toy_a", 1.0, 0.0, "a1"), D.Onset("toy_b", 2.0, 0.0)))
        self.assertEqual(c.cells, C0.cells)
        self.assertEqual(c.inputs, ("disease.intensity[toy_b]", "disease.time_since_onset_h[toy_b]"))
        self.assertEqual(len(c.x_role), len(C0.x_role) + 3)
        self.assertIs(D.compiled_for(DM, ()), C0)


class Derivatives(unittest.TestCase):
    T_ON, XI, T = 4.0, 0.35, 9.0

    def state(self):
        """toy_d active since T_ON, walked to T: (compiled, rhs with inputs set, y)."""
        on = D.Onset("toy_d", self.T_ON, self.XI)
        r = walk([on], self.T, [])
        self.assertEqual(r.stopped, [])
        c = D.compiled_for(DM, (on,))
        rhs = Rhs(c)
        rhs.present = r.present_end.copy()
        self.assertEqual(integrate.set_inputs(c, rhs, self.T, D.local_inputs(c, (on,), self.T), first=True), [])
        return c, rhs, np.where(r.present_end, r.y_end, 0.0)

    def test_analytic_jacobian_of_the_joint_system(self):
        c, rhs, y = self.state()
        J = AnalyticJacobian(c, rhs)(self.T, y).toarray()
        fd = np.zeros_like(J)
        for j in range(c.n):
            h = 1e-6 * max(1.0, abs(y[j]))
            up, dn = y.copy(), y.copy()
            up[j] += h
            dn[j] -= h
            fd[:, j] = (rhs(self.T, up) - rhs(self.T, dn)) / (2 * h)
        np.testing.assert_allclose(J, fd, rtol=1e-6, atol=1e-9)
        ix = c.index()
        for row, column in (("toy.load", "toy.x"), ("toy.x", "toy.load"), ("toy.frac", "toy.x"), ("toy.germ", "toy.germ")):
            self.assertNotEqual(J[ix[row], ix[column]], 0.0, (row, column))

    def test_rate_against_xi_and_onset_time(self):
        c, rhs, y = self.state()
        xi_name, tau_name = D.local("disease.intensity", "toy_d"), D.local("disease.time_since_onset_h", "toy_d")
        cols = D.input_columns(c, rhs, self.T, y, [xi_name, tau_name, "nobody.reads"])
        self.assertFalse(cols["nobody.reads"].any())
        for name, base in ((xi_name, self.XI), (tau_name, self.T - self.T_ON)):
            h = 1e-6
            other = {xi_name: self.XI, tau_name: (self.T - self.T_ON, 1.0)}
            f = []
            for v in (base + h, base - h):
                given = dict(other)
                given[name] = v if name == xi_name else (v, 1.0)
                integrate.set_inputs(c, rhs, self.T, given, first=False)
                f.append(rhs(self.T, y))
            np.testing.assert_allclose(cols[name], (f[0] - f[1]) / (2 * h), rtol=1e-6, atol=1e-10)
            self.assertTrue(cols[name].any(), name)

    def test_jump_against_xi_and_state(self):
        y, p = start()
        acts = DM.diseases["toy_d"].on_onset
        diag, dxi = D.jump_derivatives(C0, y, p, acts, self.XI)

        def jumped(y0, xi):
            y1, p1 = y0.copy(), p.copy()
            self.assertEqual(background.apply_jump(C0, y1, p1, background.Jump(0.0, "toy_d", xi, acts)), [])
            return y1
        h = 1e-6
        np.testing.assert_allclose(dxi, (jumped(y, self.XI + h) - jumped(y, self.XI - h)) / (2 * h), rtol=1e-7, atol=1e-10)
        ix = C0.index()
        for name in ("toy.load", "toy.x", "toy.frac", "toy.cap"):
            i = ix[name]
            up, dn = y.copy(), y.copy()
            up[i] += h
            dn[i] -= h
            self.assertAlmostEqual(diag[i], (jumped(up, self.XI)[i] - jumped(dn, self.XI)[i]) / (2 * h), places=7)
        self.assertEqual(diag[ix["toy.germ"]], 0.0)   # absent before: seeded, no earlier value to depend on
        self.assertEqual(diag[ix["toy.ramp"]], 1.0)


if __name__ == "__main__":
    unittest.main()
