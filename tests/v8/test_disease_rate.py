"""The rate an onset comes at (写法约定 t5c §7, 7.1): ln λ from the propensity, ln p(onset at t | person) along a
walked trajectory and its derivative in t.  Toy fixtures (``toy.*``, arbitrary numbers) against closed forms."""
from __future__ import annotations

import math
import unittest

import numpy as np
from scipy import stats

from test_disease import load, toy_model
from v8 import absent, background, disease as D

H = 8766.0
LAG = "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 1.0}\nintensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
FILES = {
    "toy_k": "propensity: {form: log_hazard_per_year, intercept: -2.0}\n",
    "toy_l": "propensity:\n  form: log_hazard_per_year\n  intercept: -1.5\n  terms:\n    - {var: toy.ramp, kernel: ln, weight: 1.0}\n",
    "toy_h": "propensity:\n  form: log_hazard_per_year\n  intercept: -1.0\n  terms:\n"
             "    - {var: toy.ramp, kernel: hill, K: 3.0, n: 2.0, weight: 1.5, gates: [{var: toy.x, transform: sigmoid, "
             "midpoint: 0.5, slope: 2.0}]}\n    - {var: toy.germ, kernel: linear, weight: 4.0}\n"
             "    - {var: toy.x, kernel: power, exponent: 2.0, weight: -0.3}\n",
}
M = toy_model()
for did, text in FILES.items():
    M.files[f"diseases/{did}.yaml"] = f"disease_id: {did}\nname_ja: 玩具\nname_en: Toy\n" + text + LAG
DM = load(M)
C = DM.model.compiled
NONE = D.Held(background.Schedule(20.0, 20.0, 0.0), 0.0)
GRID = np.linspace(0.0, 2000.0, 21)   # every 100 h


def trajectory(grid=GRID) -> D.Trajectory:
    y, p, found = absent.initial_state(C, {"toy.x": 1.0, "toy.ramp": 2.0, "toy.frac": 0.3, "toy.cap": 0.2})
    assert not found
    r = D.walk(DM, y, p, 0.0, float(grid[-1]), (), NONE, t_out=grid, rtol=1e-11, atol=1e-12)
    assert not r.stopped and len(r.t) == len(grid), r.stopped
    return D.trajectory_of(r, NONE.sch, hazard("toy_h"))


def hazard(did: str) -> D.Hazard:
    return D.Hazard(DM.diseases[did], C.cells)


TR = trajectory()


class Rate(unittest.TestCase):
    def test_fixture_is_clean(self):
        self.assertEqual([p.text() for p in DM.problems], [])

    def test_constant_rate_is_the_exponential_distribution(self):
        lam = math.exp(-2.0) / H
        for t in (0.0, 300.0, 1234.5, 2000.0):
            value, slope = D.onset_log_density(hazard("toy_k"), TR, t)
            self.assertAlmostEqual(value, float(stats.expon(scale=1 / lam).logpdf(t)), places=12)
            self.assertAlmostEqual(slope, -lam, places=15)
        value, _ = D.onset_log_density(hazard("toy_k"), TR, 1234.5, t_from=300.0)
        self.assertAlmostEqual(value, math.log(lam) - lam * 934.5, places=12)

    def test_rate_linear_in_time_against_hand_arithmetic(self):
        # toy.ramp = 2 + 0.01 t (its mechanism); kernel ln: λ = e^-1.5 * toy.ramp per year
        a = math.exp(-1.5) / H
        for t, t_from in ((1234.5, 0.0), (2000.0, 0.0), (777.0, 300.0), (300.0, 300.0)):
            x = 2.0 + 0.01 * t
            cum = a * ((2.0 * t + 0.005 * t * t) - (2.0 * t_from + 0.005 * t_from ** 2))
            value, slope = D.onset_log_density(hazard("toy_l"), TR, t, t_from)
            self.assertAlmostEqual(value, math.log(a * x) - cum, places=9)
            self.assertAlmostEqual(slope, 0.01 / x - a * x, places=12)

    def test_derivative_is_that_of_the_value(self):
        hz = hazard("toy_h")
        for t in (123.4, 1050.0, 1999.0):
            h = 1e-3
            up, dn = D.onset_log_density(hz, TR, t + h)[0], D.onset_log_density(hz, TR, t - h)[0]
            self.assertAlmostEqual(D.onset_log_density(hz, TR, t)[1], (up - dn) / (2 * h), delta=1e-9)

    def test_log_rate_gradient_and_absent_term(self):
        hz = hazard("toy_h")
        y, p = np.nan_to_num(TR.y[3]), TR.present[3]
        ix = C.index()
        self.assertFalse(p[ix["toy.germ"]])
        value, grad, gin = hz.log_rate(y, p, {})
        ramp, x = y[ix["toy.ramp"]], y[ix["toy.x"]]
        hill = ramp ** 2 / (9.0 + ramp ** 2)
        gate = 1 / (1 + math.exp(-2.0 * (x - 0.5)))
        self.assertAlmostEqual(value, -1.0 + 1.5 * hill * gate - 0.3 * x ** 2, places=12)   # the absent germ adds 0
        for name in ("toy.ramp", "toy.x"):
            i, h = ix[name], 1e-6
            up, dn = y.copy(), y.copy()
            up[i] += h
            dn[i] -= h
            self.assertAlmostEqual(grad[i], (hz.log_rate(up, p, {})[0] - hz.log_rate(dn, p, {})[0]) / (2 * h), places=8)
        self.assertEqual(gin, {})

    def test_bg_input_read_along_the_schedule(self):
        # 6.4.5 warns; the value then comes from the person's schedule (here the clock, bg.age_years)
        m = toy_model()
        m.files["diseases/k.yaml"] = ("disease_id: toy_k\nname_ja: 玩具\nname_en: Toy\npropensity:\n  form: log_hazard_per_year\n"
                                      "  intercept: 0.0\n  terms:\n    - {var: bg.age_years, kernel: linear, weight: 0.1}\n" + LAG)
        dm = load(m)
        self.assertEqual([p.text() for p in dm.problems], [])
        self.assertEqual(len(dm.ds.warnings), 1)
        hz = D.Hazard(dm.diseases["toy_k"], dm.model.compiled.cells)
        sch = background.Schedule(40.0, 60.0, 20 * H)
        course = D.walk(dm, *absent.initial_state(dm.model.compiled, {"toy.x": 1.0, "toy.ramp": 2.0, "toy.frac": 0.3,
                                                                      "toy.cap": 0.2})[:2], 0.0, H, (), D.Held(sch, 0.0),
                        t_out=np.linspace(0.0, H, 11))
        tr = D.trajectory_of(course, sch, hz)
        self.assertAlmostEqual(tr.inputs[-1]["bg.age_years"], 41.0)
        # ln λ = 0.1 * age, age = 40 + t / 8766: d ln λ / dt = 0.1 / 8766 exactly on the straight line
        value, slope = D.onset_log_density(hz, tr, 0.5 * H)
        lam = math.exp(0.1 * 40.5) / H
        self.assertAlmostEqual(slope, 0.1 / H - lam, places=12)
        # the rate alone (7.1 now, no survival term): ln λ_h = 0.1 * age - ln 8766, slope 0.1 / 8766
        value, slope = D.onset_log_rate(hz, tr, 0.5 * H)
        self.assertAlmostEqual(value, 0.1 * 40.5 - math.log(H), places=12)
        self.assertAlmostEqual(slope, 0.1 / H, places=15)
        # through the glue, before the trajectory's first sample P_pre is held there (q4 第 4 条): value there, slope 0
        from v8 import laplace_glue as G
        prior = G.onset_time_prior(hz, tr, offset=0.0)
        self.assertEqual(prior(-5.0 * H), (D.onset_log_rate(hz, tr, 0.0)[0], 0.0, 0.0))
        self.assertEqual(prior(0.5 * H)[:2], D.onset_log_rate(hz, tr, 0.5 * H))
        self.assertEqual(prior(2.0 * H)[0], -math.inf)

    def test_the_rate_is_the_density_without_its_survival_term(self):
        hz = hazard("toy_l")
        for t in (300.0, 1234.5, 1999.0):
            self.assertEqual(D.onset_log_rate(hz, TR, t)[0], D.onset_log_density(hz, TR, t, t_from=t)[0])

    def test_outside_the_samples_is_refused(self):
        with self.assertRaises(ValueError):
            D.onset_log_density(hazard("toy_k"), TR, 2000.5)


if __name__ == "__main__":
    unittest.main()
