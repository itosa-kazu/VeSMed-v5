"""The glue (laplace_glue) on a toy: one toy disease (on_onset only) and toy checks, through laplace to a finite
evidence; the curvature rows against the likelihood's own second derivative (arbitrary numbers, no medical content)."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_likelihood import model as obs_model
from v8 import absent, disease as D, laplace, laplace_glue as G, likelihood as lk, observe

TOY = """disease_id: toy_a
name_ja: 玩具A
name_en: Toy A
propensity: {form: log_hazard_per_year, intercept: 3.0}
onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}
intensity: {distribution: normal, mean: 0.0, sd: 1.0}
on_onset:
  - {var: a.x, op: add, value: 2.0, scale_with_intensity: exp}
"""


def setup():
    m = obs_model()
    m.files["diseases/a.yaml"] = TOY
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        dm = D.load(root)
    assert dm.problems == [], [p.text() for p in dm.problems]
    c = dm.model.compiled
    os_ = observe.check_observations(dm.model.loaded.tree, dm.model.loaded.schema, dm.model.loaded.fluxes)
    assert os_.problems == [], os_.problems
    return dm, c, os_.entries


DM, C, OB = setup()


class Glue(unittest.TestCase):
    def test_fisher_rows_against_the_likelihood(self):
        """For a normal value on a linear scale without scale_rel the information is 1/s²; for a binary reading
        1/(p(1-p)): the expected curvature of loglik in the predicted value."""
        y, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
        st = lk.State(C, y, present)
        o = OB["n_load"]
        pred = lk.predict(o, st)
        self.assertAlmostEqual(G.fisher(o, pred, lk.reading(o, 2.0)), 1.0 / 0.3 ** 2, places=12)
        o = OB["bin"]
        pred = lk.predict(o, st)
        self.assertAlmostEqual(G.fisher(o, pred, lk.reading(o, "有")), 1.0 / (pred.value * (1 - pred.value)), places=12)
        o = OB["ord"]
        pred = lk.predict(o, st)
        h, e = 1e-4, pred.value
        want = 0.0
        for k, level in enumerate(o.levels):
            p = math.exp(lk.level_loglik(o, e, k)[0])
            d2 = (lk.level_loglik(o, e + h, k)[0] - 2 * lk.level_loglik(o, e, k)[0] + lk.level_loglik(o, e - h, k)[0]) / h ** 2
            want -= p * d2            # E[-∂² ln P] = Σ P_k (∂ ln P_k)²
        self.assertAlmostEqual(G.fisher(o, pred, lk.reading(o, "1+")), want, places=5)

    def test_a_disease_with_fluxes_carries_its_system(self):
        m = obs_model()
        m.files["diseases/a.yaml"] = TOY + ("variables_written: [a.x, a.y]\nfluxes:\n"
                                            "  - {target: a.y, role: production, source: disease.intensity, kernel: linear, weight: 1.0}\n")
        with tempfile.TemporaryDirectory() as tmp:
            m.write(Path(tmp) / "model")
            dm = D.load(Path(tmp) / "model")
        h = G.Onsets(dm, dm.model.compiled, [("toy_a", "")], [lambda t: (0.0, 0.0, 0.0)])
        self.assertEqual(h.problems, [])
        on, = h.onsets(np.array([1.0, 0.3]))
        self.assertIs(on.system, h.system_all())
        self.assertEqual(on.inputs, {D.local(D.LOCAL_INTENSITY, "toy_a"): 0.3})
        self.assertEqual(on.name, "toy_a")

    def test_the_onset_mass_is_the_time_prior_times_the_lag_over_the_window(self):
        """丙1: m of the pairs' bound = ∫ over the window of the very onset prior log_prior adds (here a constant time
        prior c and the toy's lognormal lag, median 10 h, log_sd 0.5): c · Φ((ln Δt_max − ln 10) / 0.5)."""
        from scipy.stats import norm
        h = G.Onsets(DM, C, [("toy_a", "")], [lambda t: (-9.0, 0.0, 0.0)], presented_at=0.0)
        for lo in (-3.0, -20.0, -400.0):
            want = -9.0 + math.log(norm.cdf((math.log(-lo) - math.log(10.0)) / 0.5))
            self.assertAlmostEqual(h.log_mass(0, lo), want, delta=2e-4)
        t = -7.0
        self.assertEqual(h.onset_log_prior(0, t)[0] + G.intensity_prior(DM.diseases["toy_a"], 0.3)[0],
                         h.log_prior(np.array([t, 0.3]))[0])

    def test_toy_disease_and_checks_give_a_finite_evidence(self):
        c, d = C, DM.diseases["toy_a"]
        y0, present, found = absent.initial_state(c, {"a.x": 1.5, "a.y": 0.8})
        self.assertEqual(found, [])
        hz = D.Hazard(d, c.cells)
        tr = D.Trajectory(np.array([-10.0, 20.0]), np.array([y0, y0]), np.array([present, present]), [{}, {}])
        # the findings -> evidence path only: the onset falls after the walk's start at 0 h and no presentation time is
        # given, so the onset_lag_h factor (on by default, 7.1; its own tests in test_onset_system) is left out here
        hyp = G.Onsets(DM, c, [("toy_a", "")], [G.onset_time_prior(hz, tr)], lag=False)
        self.assertEqual(hyp.problems, [])
        truth = np.array([1.0, 0.3])
        readings = [(OB["n_lin"], 2.0), (OB["t_log"], 3.0), (OB["bin"], 3.0), (OB["ord"], 4.0), (OB["n_load"], 0.5)]
        # readings at the toy's own noise-free prediction under the true onset
        fwd = laplace.walk(c, y0, np.zeros((c.n, 0)), present, 0.0, sorted({t for _, t in readings}), hyp)
        course = fwd(truth)
        self.assertEqual(course.stopped, [])
        times = sorted({t for _, t in readings})
        raw = []
        for o, t in readings:
            k = times.index(t)
            pred = lk.predict(o, lk.State(c, course.ys[k], course.present[k], t=t))
            value = pred.value if o.kind == "continuous" else ("有" if pred.value > 0.5 else "没有") \
                if o.kind == "binary" else o.levels[int(np.argmax(pred.probs))]
            raw.append((o, t, value, None))
        lik = G.Findings(c, raw)
        self.assertEqual(lik.times, tuple(times))
        # every reading's own log-likelihood in one call (values only) = each one alone = the whole, summed
        each, whole = lik.each(course.ys, course.present), lik(course.ys, course.present)
        self.assertAlmostEqual(float(np.sum(each)), whole.logp, places=10)
        self.assertEqual(lik.value(course.ys, course.present), whole.logp)
        for i in range(len(raw)):
            one = lik.subset([i])
            self.assertEqual(one.times, lik.times)
            self.assertEqual(one(course.ys, course.present).logp, each[i])
        self.assertEqual(lik.labels[0], f"{OB['n_lin'].id} @ 2 h")
        prior = laplace.joint(lambda th: (0.0, np.zeros(0), np.zeros((0, 0))), 0, hyp)
        names = laplace.names_of(0, hyp)
        self.assertEqual(names, ["t[toy_a]", "xi[toy_a]"])
        forward = laplace.walk(c, y0, np.zeros((c.n, 0)), present, 0.0, lik.times, hyp)
        ev, peaks, problems = laplace.laplace([np.array([1.5, 0.0])], forward, lik, prior, names)
        self.assertEqual(problems, [])
        self.assertIsNotNone(ev)
        self.assertTrue(math.isfinite(ev), ev)
        self.assertEqual(lik.problems, [])
        np.testing.assert_allclose(peaks[0].theta, truth, atol=0.3)


if __name__ == "__main__":
    unittest.main()
