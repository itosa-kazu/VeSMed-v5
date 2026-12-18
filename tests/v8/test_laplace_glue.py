"""The glue (laplace_glue) on a toy: one toy disease (on_onset only) and toy checks, through laplace to a finite
evidence; the curvature rows against the likelihood's own second derivative (arbitrary numbers, no medical content)."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate as sp_integrate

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

    def test_a_log_scale_reading_of_a_value_near_zero_gives_a_finite_row(self):
        """run6 case2 (12-15 10:18, serum_ast at a superposition trial, mu = 7.8e-192): on the log scale the
        information about mu is c/(s mu)², beyond the floats there (OverflowError); the row is the information
        about ln mu times d ln mu / d cells = slope / mu, an ordinary number.  Above that, rows as before."""
        o, i = OB["t_log"], C.cells.index("a.x")
        for x in (1e-170, 1e-300):
            y, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
            y[i] = x
            f = G.Findings(C, [(o, 0.0, 2.0, None)], weight_mode=G.WEIGHT_MODE_OLD)
            rd = f(np.array([y]), np.array([present]))
            self.assertTrue(np.isfinite(rd.logp))
            row = rd.info[0][0]
            self.assertTrue(np.all(np.isfinite(row)))
            nu = o.noise.df
            self.assertAlmostEqual(row[i] * x * o.noise.scale, math.sqrt((nu + 1) / (nu + 3)), places=12)
        y, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
        st = lk.State(C, y, present)
        pred = lk.predict(o, st)
        r = lk.reading(o, 2.0)
        slope = np.asarray(pred.slope, dtype=float)
        self.assertTrue(
            np.array_equal(
                G.information_row(o, pred, r, slope, G.CURVATURE_EXPECTED_FISHER),
                math.sqrt(G.fisher(o, pred, r)) * slope,
            )
        )

    def test_a_relative_spread_of_a_huge_prediction_is_not_squared_past_the_floats(self):
        """The mirror of the case above: a linear-noise reading with scale_rel at a predicted value near 1e160
        ((scale_rel mu)² beyond the floats: OverflowError) has spread scale_rel |mu| and a finite log-likelihood."""
        o, i = OB["n_lin"], C.cells.index("a.x")
        y, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
        y[i] = 1e160
        rd = G.Findings(C, [(o, 0.0, 2.0, None)], weight_mode=G.WEIGHT_MODE_OLD)(np.array([y]), np.array([present]))
        self.assertTrue(np.isfinite(rd.logp))
        self.assertTrue(np.all(np.isfinite(rd.info[0][0])) and np.all(np.isfinite(rd.grad)))
        mu = 1e165
        self.assertEqual(lk._sigma(o, mu)[0], math.hypot(o.noise.scale, o.noise.scale_rel * mu))
        self.assertEqual(lk._sigma(o, 3.0)[0], math.sqrt(o.noise.scale ** 2 + (o.noise.scale_rel * 3.0) ** 2))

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
        for lo in (-3.0, -20.0, -400.0):    # t6d 7.1: each onset prior carries the presentation window 168 h
            want = -9.0 + math.log(168.0) + math.log(norm.cdf((math.log(-lo) - math.log(10.0)) / 0.5))
            self.assertAlmostEqual(h.log_mass(0, lo), want, delta=2e-4)
        t = -7.0
        self.assertEqual(h.onset_log_prior(0, t)[0] + G.intensity_prior(DM.diseases["toy_a"], 0.3)[0],
                         h.log_prior(np.array([t, 0.3]))[0])

    def test_each_instance_carries_the_presentation_window_and_a_repeated_disease_its_symmetry(self):
        """q6 第 1 条 (写法约定 t6d 7.1): ln p_d(t) = ln(Δt_pres · λ_h) + ln p_lag, Δt_pres = 168 h, once per instance;
        the same disease twice in one hypothesis takes off ln 2!; two different diseases take off nothing."""
        d = DM.diseases["toy_a"]
        tp = lambda t: (-9.0, 0.0, 0.0)
        one = G.Onsets(DM, C, [("toy_a", "")], [tp])
        self.assertAlmostEqual(one.onset_log_prior(0, -7.0)[0], -9.0 + math.log(168.0) + G.lag_prior(d, 7.0)[0],
                               places=12)
        self.assertAlmostEqual(one.log_prior(np.array([-7.0, 0.3]))[0],
                               -9.0 + math.log(168.0) + G.lag_prior(d, 7.0)[0] + G.intensity_prior(d, 0.3)[0], places=12)
        two = G.Onsets(DM, C, [("toy_a", "toy_a#1"), ("toy_a", "toy_a#2")], [tp, tp])
        e = np.array([-7.0, 0.3, -5.0, -0.2])
        each = [-9.0 + math.log(168.0) + G.lag_prior(d, -t)[0] + G.intensity_prior(d, x)[0]
                for t, x in ((-7.0, 0.3), (-5.0, -0.2))]
        self.assertAlmostEqual(two.log_prior(e)[0], sum(each) - math.log(2.0), places=12)
        self.assertEqual(G.log_symmetry(["a", "b"]), 0.0)
        self.assertAlmostEqual(G.log_symmetry(["a", "b", "a", "a"]), math.log(6.0), places=14)

    def test_a_held_start_reads_y0_until_the_first_onset_and_walks_from_there(self):
        """q6 第 2 条 (写法约定 t6d 6.2): laplace.walk(hold_until=H) from t0 < H: y0 as it is until the first onset or H;
        an onset in the held stretch walks from itself with y0 (values as a walk started there), its t column from rest
        (against a central difference of the held walk itself); an onset after H: held until H, walked from H."""
        y0, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
        hyp = G.Onsets(DM, C, [("toy_a", "")], [lambda t: (0.0, 0.0, 0.0)], lag=False)
        times = (-30.0, -12.0, 2.0, 6.0)
        none = np.zeros((C.n, 0))
        tight = dict(final=False, rtol=1e-9, atol=1e-13)     # the toy's cells decay at 1 / h
        held = laplace.walk(C, y0, none, present, -50.0, times, hyp, hold_until=0.0, **tight)
        th = np.array([-20.0, 0.3])
        a = held(th)
        self.assertEqual(a.stopped, [])
        y_held = np.where(present, y0, 0.0)
        np.testing.assert_array_equal(a.ys[0], y_held)
        from_onset = laplace.walk(C, y0, none, present, -20.0, times[1:], hyp, **tight)(th)
        np.testing.assert_array_equal(a.ys[1:], from_onset.ys)
        h = 1e-4
        fd = (held(th + [h, 0.0]).ys - held(th - [h, 0.0]).ys) / (2 * h)
        np.testing.assert_allclose(a.S[1:, :, 0], fd[1:], rtol=1e-6, atol=1e-10)
        self.assertGreater(np.abs(a.S[1:, :, 0] - from_onset.S[:, :, 0]).max(), 1e-4)   # f(y0) moves: not from rest
        late = held(np.array([3.0, 0.3]))
        np.testing.assert_array_equal(late.ys[:2], [y_held, y_held])
        from_h = laplace.walk(C, y0, none, present, 0.0, times[2:], hyp, **tight)(np.array([3.0, 0.3]))
        np.testing.assert_array_equal(late.ys[2:], from_h.ys)

    def test_a_one_sample_trajectory_is_read_as_held(self):
        """t6d 6.2: everything before presentation held (t_traj_start = 0 h) leaves the pre-onset trajectory one row;
        the onset prior reads that row (no 0 / 0 between two samples), slope 0."""
        import warnings
        y0, present, _ = absent.initial_state(C, {"a.x": 1.5, "a.y": 0.8})
        hz = D.Hazard(DM.diseases["toy_a"], C.cells)
        tr = D.Trajectory(np.array([0.0]), np.array([y0]), np.array([present]), [{"bg.q": 2.0}])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            got = G.onset_time_prior(hz, tr)(-30.0)
        self.assertEqual(got, (hz.log_rate(np.nan_to_num(y0), present, {"bg.q": 2.0})[0] - math.log(8766.0), 0.0, 0.0))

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
        lik = G.Findings(c, raw, weight_mode=G.WEIGHT_MODE_OLD)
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


EXTRA_T6P_OBS = """\
module_id: obs_t6p
observations:
  - {observation_id: t_lin, name_ja: 線形T, name_en: LinT, kind: continuous, reads: a.x, unit: u,
     noise: {family: student_t, df: 4.0, on: linear, scale: 0.6}}
  - {observation_id: t_lin_r, name_ja: 線形TR, name_en: LinTR, kind: continuous, reads: a.x, unit: u,
     noise: {family: student_t, df: 4.0, on: linear, scale: 0.6}, resolution: 0.2}
  - {observation_id: t_lin_rel, name_ja: 比T, name_en: RelT, kind: continuous, reads: a.x, unit: u,
     noise: {family: student_t, df: 4.5, on: linear, scale: 0.5, scale_rel: 0.25},
     detection_limit: {lower: 0.1, upper: 20.0}}
  - {observation_id: t_lin_rel_r, name_ja: 比TR, name_en: RelTR, kind: continuous, reads: a.x, unit: u,
     noise: {family: student_t, df: 4.5, on: linear, scale: 0.5, scale_rel: 0.25}, resolution: 0.25}
  - {observation_id: t_log_expb, name_ja: 指数対T, name_en: ExpLogT, kind: continuous, expr: "exp(a.b)", unit: u,
     noise: {family: student_t, df: 5.0, on: log, scale: 0.2}}
  - {observation_id: n_log_expb, name_ja: 指数対N, name_en: ExpLogN, kind: continuous, expr: "exp(a.b)", unit: u,
     noise: {family: normal, on: log, scale: 0.2}}
"""


def setup_t6p():
    m = obs_model()
    m.files["observations/o_t6p.yaml"] = EXTRA_T6P_OBS
    loaded = m.load()
    assert not loaded.problems, [p.text() for p in loaded.problems]
    os_ = observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes)
    assert os_.problems == [], os_.problems
    return loaded.compiled, os_.entries


C_T6P, OB_T6P = setup_t6p()


class PositiveObservedCurvatureRows(unittest.TestCase):
    """写法约定 t6q 12.1 line 924 & 12.2 lines 951, 957-962: dual curvature modes on information_row and Findings.read."""

    def _state_pred(self, obs_id: str, a_x: float = 1.8, a_y: float = 0.8, a_b: float | None = None):
        y, present, found = absent.initial_state(C_T6P, {"a.x": a_x, "a.y": a_y})
        self.assertEqual(found, [])
        if a_b is not None:
            ib = C_T6P.cells.index("a.b")
            y[ib], present[ib] = float(a_b), True
        st = lk.State(C_T6P, y, present, slopes=True)
        o = OB_T6P[obs_id]
        pred = lk.predict(o, st)
        self.assertTrue(pred.ok, pred.problem)
        return y, present, o, pred, np.asarray(pred.slope, dtype=float)

    def test_1a_expectation_of_raw_observed_info_recovers_expected_fisher_linear_with_scale_rel(self):
        _, _, o, pred, _ = self._state_pred("t_lin_rel", a_x=2.2)
        mu = pred.value
        s, ds = lk._sigma(o, mu)
        nu = o.noise.df
        self.assertGreater(abs(ds), 0.0)

        for y_chk in (-4.0, 0.5, 2.2, 3.0, 9.0):
            r_chk = lk.Reading("value", y_chk)
            raw_val = G.student_t_observed_info_raw(o, pred, r_chk)
            row_val = G.information_row(o, pred, r_chk, np.array([1.0]), G.CURVATURE_POSITIVE_OBSERVED)[0]
            self.assertAlmostEqual(max(0.0, raw_val), row_val * row_val, places=13)

        def integrand(y_val: float) -> float:
            r_y = lk.Reading("value", y_val)
            dens = math.exp(lk.loglik(o, pred, r_y)[0])
            return G.student_t_observed_info_raw(o, pred, r_y) * dens

        left, _ = sp_integrate.quad(integrand, -np.inf, mu, epsabs=1e-13, epsrel=1e-13, limit=200)
        right, _ = sp_integrate.quad(integrand, mu, np.inf, epsabs=1e-13, epsrel=1e-13, limit=200)
        expected_num = left + right
        want = (nu + 1.0) / (nu + 3.0) * (1.0 / s) ** 2 + 2.0 * nu / (nu + 3.0) * (ds / s) ** 2
        self.assertAlmostEqual(expected_num, want, places=10)
        self.assertAlmostEqual(expected_num, G.fisher(o, pred, lk.Reading("value", mu)), places=10)

    def test_1b_expectation_of_raw_observed_info_recovers_expected_fisher_linear_without_scale_rel(self):
        _, _, o, pred, _ = self._state_pred("t_lin", a_x=1.7)
        mu = pred.value
        s, ds = lk._sigma(o, mu)
        nu = o.noise.df
        self.assertEqual(ds, 0.0)

        def integrand(y_val: float) -> float:
            r_y = lk.Reading("value", y_val)
            dens = math.exp(lk.loglik(o, pred, r_y)[0])
            return G.student_t_observed_info_raw(o, pred, r_y) * dens

        left, _ = sp_integrate.quad(integrand, -np.inf, mu, epsabs=1e-13, epsrel=1e-13, limit=200)
        right, _ = sp_integrate.quad(integrand, mu, np.inf, epsabs=1e-13, epsrel=1e-13, limit=200)
        expected_num = left + right
        want = (nu + 1.0) / (nu + 3.0) * (1.0 / s) ** 2
        self.assertAlmostEqual(expected_num, want, places=10)
        self.assertAlmostEqual(expected_num, G.fisher(o, pred, lk.Reading("value", mu)), places=10)

    def test_1c_expectation_of_raw_observed_info_recovers_expected_fisher_log(self):
        _, _, o, pred, _ = self._state_pred("t_log", a_x=1.8)
        mu = pred.value
        s, ds = lk._sigma(o, mu)
        nu = o.noise.df
        self.assertEqual(ds, 0.0)

        # Substitute y = mu * exp(u) (dy = y du, u in (-inf, +inf)): lk.loglik already includes the -ln(y) Jacobian
        # of p_Y(y | mu) on on: log, so p_Y(y | mu) dy = exp(lk.loglik(y) + ln(y)) du with zero endpoint singularity.
        def integrand_u(u_val: float) -> float:
            y_val = mu * math.exp(u_val)
            r_y = lk.Reading("value", y_val)
            log_p_y = lk.loglik(o, pred, r_y)[0]
            return G.student_t_observed_info_raw(o, pred, r_y) * math.exp(log_p_y + math.log(y_val))

        half_span = 80.0  # |r| = 80 / 0.2 = 400 SDs; remaining Student-t(df=5) tail < 1e-15
        left, _ = sp_integrate.quad(integrand_u, -half_span, 0.0, epsabs=1e-13, epsrel=1e-13, limit=200)
        right, _ = sp_integrate.quad(integrand_u, 0.0, half_span, epsabs=1e-13, epsrel=1e-13, limit=200)
        expected_num = left + right
        want = (nu + 1.0) / (nu + 3.0) * (1.0 / (mu * s)) ** 2
        self.assertAlmostEqual(expected_num, want, places=10)
        self.assertAlmostEqual(expected_num, G.fisher(o, pred, lk.Reading("value", mu)), places=10)

    def test_2_zero_scale_derivative_zeros_outliers_at_or_beyond_sqrt_nu_and_positive_inside(self):
        ix = C_T6P.cells.index("a.x")
        # 1) Linear without scale_rel (nu = 4.0 -> sqrt(nu) = 2.0 exact in float64)
        _, _, o_lin, pred_lin, slope_lin = self._state_pred("t_lin", a_x=1.5)
        s_lin = o_lin.noise.scale
        for r_out in (-20.0, -2.5, -2.0, 2.0, 2.5, 20.0):
            y_out = pred_lin.value + r_out * s_lin
            row = G.information_row(o_lin, pred_lin, lk.Reading("value", y_out), slope_lin, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(row == 0.0), (r_out, row))
        for r_in in (-1.99, -0.75, 0.0, 0.75, 1.99):
            y_in = pred_lin.value + r_in * s_lin
            row = G.information_row(o_lin, pred_lin, lk.Reading("value", y_in), slope_lin, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertGreater(row[ix], 0.0, r_in)
            res = (y_in - pred_lin.value) / s_lin
            want_i = (5.0 / (4.0 + res * res) ** 2) * (4.0 - res * res) / (s_lin * s_lin)
            self.assertAlmostEqual(row[ix], math.sqrt(want_i) * slope_lin[ix], places=14)

        # 2) Log scale (s' = 0, nu = 5.0 -> sqrt(nu) = sqrt(5))
        _, _, o_log, pred_log, slope_log = self._state_pred("t_log", a_x=1.5)
        s_log = o_log.noise.scale
        root5 = math.sqrt(5.0)
        for r_out in (-8.0, -(root5 + 1e-6), root5 + 1e-6, 8.0):
            y_out = pred_log.value * math.exp(r_out * s_log)
            row = G.information_row(o_log, pred_log, lk.Reading("value", y_out), slope_log, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(row == 0.0), (r_out, row))
        for r_in in (-(root5 - 1e-3), -0.8, 0.0, 0.8, root5 - 1e-3):
            y_in = pred_log.value * math.exp(r_in * s_log)
            row = G.information_row(o_log, pred_log, lk.Reading("value", y_in), slope_log, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertGreater(row[ix], 0.0, r_in)

    def test_3_student_t_with_resolution_matches_unrounded_continuous_row_bit_for_bit(self):
        pairs = [
            ("t_log", "t_log_r", [0.4, 1.5, 1.8, 2.3, 12.0]),
            ("t_lin", "t_lin_r", [-5.0, 0.4, 1.8, 2.4, 9.0]),
            ("t_lin_rel", "t_lin_rel_r", [-3.0, 0.8, 1.8, 2.5, 15.0]),
        ]
        for id_plain, id_res, ys in pairs:
            y_st, pr_st, o_p, pred_p, slope_p = self._state_pred(id_plain, a_x=1.8)
            _, _, o_r, pred_r, slope_r = self._state_pred(id_res, a_x=1.8)
            self.assertIsNone(o_p.resolution)
            self.assertIsNotNone(o_r.resolution)
            for y_val in ys:
                rp = lk.reading(o_p, y_val)
                rr = lk.reading(o_r, y_val)
                # Rounded vs unrounded log-likelihoods differ, while curvature rows use the identical unrounded formula:
                self.assertNotEqual(lk.loglik(o_p, pred_p, rp)[0], lk.loglik(o_r, pred_r, rr)[0])
                row_p = G.information_row(o_p, pred_p, rp, slope_p, G.CURVATURE_POSITIVE_OBSERVED)
                row_r = G.information_row(o_r, pred_r, rr, slope_r, G.CURVATURE_POSITIVE_OBSERVED)
                self.assertTrue(np.array_equal(row_p, row_r), (id_plain, y_val, row_p, row_r))
                f_p = G.Findings(C_T6P, [(o_p, 0.0, y_val, None)], weight_mode=G.WEIGHT_MODE_OLD)
                f_r = G.Findings(C_T6P, [(o_r, 0.0, y_val, None)], weight_mode=G.WEIGHT_MODE_OLD)
                _, _, _, rows_fp = f_p.read(np.array([y_st]), np.array([pr_st]), G.CURVATURE_POSITIVE_OBSERVED)
                _, _, _, rows_fr = f_r.read(np.array([y_st]), np.array([pr_st]), G.CURVATURE_POSITIVE_OBSERVED)
                self.assertTrue(np.array_equal(rows_fp[0][0], rows_fr[0][0]))

    def test_4_non_uncensored_student_t_classes_are_bit_identical_across_both_modes(self):
        y, present, _, _, _ = self._state_pred("n_lin", a_x=1.5, a_y=0.8, a_b=-0.3)
        st = lk.State(C_T6P, y, present, slopes=True)
        cases = [
            ("n_load", 2.1),
            ("n_lin", 120.0),
            ("n_log_expb", 0.9),
            ("n_lin", "<2.0"),
            ("n_lin", ">300.0"),
            ("t_log_r", "<0.6"),
            ("t_log_r", ">8.5"),
            ("t_lin_rel", "<0.2"),
            ("t_lin_rel", ">18.0"),
            ("bin", "有"),
            ("bin", "没有"),
            ("ord", "none"),
            ("ord", "1+"),
            ("ord", "2+"),
            ("ord", "3+"),
        ]
        for oid, raw_val in cases:
            o = OB_T6P[oid]
            pred = lk.predict(o, st)
            self.assertTrue(pred.ok, (oid, pred.problem))
            r = lk.reading(o, raw_val)
            slope = np.asarray(pred.slope, dtype=float)
            row_ef = G.information_row(o, pred, r, slope, G.CURVATURE_EXPECTED_FISHER)
            row_po = G.information_row(o, pred, r, slope, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(np.isfinite(row_ef)), (oid, raw_val, row_ef))
            self.assertTrue(np.array_equal(row_ef, row_po), (oid, raw_val))

        f_mix = G.Findings(
            C_T6P,
            [(OB_T6P[oid], 0.0, raw_val, None) for oid, raw_val in cases],
            weight_mode=G.WEIGHT_MODE_OLD,
        )
        _, _, _, rows_ef = f_mix.read(np.array([y]), np.array([present]), G.CURVATURE_EXPECTED_FISHER)
        _, _, _, rows_po = f_mix.read(np.array([y]), np.array([present]), G.CURVATURE_POSITIVE_OBSERVED)
        for r_a, r_b in zip(rows_ef[0], rows_po[0]):
            self.assertTrue(np.array_equal(r_a, r_b))

    def test_5_expected_fisher_mode_matches_closed_form_fisher_bit_for_bit(self):
        y, present, _, _, _ = self._state_pred("t_log", a_x=1.5, a_y=0.8, a_b=-0.2)
        st = lk.State(C_T6P, y, present, slopes=True)
        checks = [
            ("t_log", 9.0),
            ("t_log_r", 1.6),
            ("t_lin", 8.0),
            ("t_lin_rel", 7.0),
            ("n_lin", 50.0),
            ("n_load", 2.0),
            ("n_lin", "<2.0"),
            ("t_log_r", ">8.0"),
            ("bin", "有"),
            ("ord", "2+"),
        ]
        for oid, raw_val in checks:
            o = OB_T6P[oid]
            pred = lk.predict(o, st)
            self.assertTrue(pred.ok, (oid, pred.problem))
            r = lk.reading(o, raw_val)
            slope = np.asarray(pred.slope, dtype=float)
            got = G.information_row(o, pred, r, slope, G.CURVATURE_EXPECTED_FISHER)
            want = math.sqrt(G.fisher(o, pred, r)) * slope
            self.assertTrue(np.array_equal(got, want), oid)
            f_one = G.Findings(C_T6P, [(o, 0.0, raw_val, None)], weight_mode=G.WEIGHT_MODE_OLD)
            called = f_one(np.array([y]), np.array([present]))
            self.assertTrue(np.array_equal(called.info[0][0], want), oid)

    def test_6_missing_or_invalid_curvature_mode_raises(self):
        y, present, o, pred, slope = self._state_pred("t_lin", a_x=1.5)
        r = lk.reading(o, 2.0)
        f = G.Findings(C_T6P, [(o, 0.0, 2.0, None)], weight_mode=G.WEIGHT_MODE_OLD)
        ys = np.array([y])
        prs = np.array([present])

        with self.assertRaises(TypeError):
            G.information_row(o, pred, r, slope)  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            f.read(ys, prs)  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            f.read(ys, prs, slopes=False)  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            f.read(ys, prs, slopes=True)  # type: ignore[call-arg]

        for bad_mode in ("", "fisher", "observed", "EXPECTED_FISHER", None, True, False, 0):
            with self.assertRaises(ValueError) as cm_row:
                G.information_row(o, pred, r, slope, bad_mode)  # type: ignore[arg-type]
            self.assertIn(G.CURVATURE_EXPECTED_FISHER, str(cm_row.exception))
            self.assertIn(G.CURVATURE_POSITIVE_OBSERVED, str(cm_row.exception))
            self.assertIn(repr(bad_mode), str(cm_row.exception))

            with self.assertRaises(ValueError) as cm_read:
                f.read(ys, prs, bad_mode, slopes=False)  # type: ignore[arg-type]
            self.assertIn(repr(bad_mode), str(cm_read.exception))

    def test_7_log_scale_tiny_mu_positive_observed_does_not_overflow_and_is_finite(self):
        # 1) Direct linear-stored cell a.x at 1e-170 and 1e-300 (slope = e_x, (1/(mu*s))^2 overflows float64):
        ix = C_T6P.cells.index("a.x")
        o_log = OB_T6P["t_log"]
        s = o_log.noise.scale
        nu = o_log.noise.df
        for x_tiny in (1e-170, 1e-300):
            y_st, pr_st, _, pred_t, slope_t = self._state_pred("t_log", a_x=x_tiny)
            # Outlier y = 2.0 -> |r| >> sqrt(5) -> exact 0 row without overflow
            row_out = G.information_row(o_log, pred_t, lk.reading(o_log, 2.0), slope_t, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(np.isfinite(row_out)))
            self.assertTrue(np.all(row_out == 0.0))
            # Inlier y = x_tiny * exp(0.1) -> r = 0.5 < sqrt(5) -> finite positive row without squaring 1/mu
            y_in = x_tiny * math.exp(0.1)
            row_in = G.information_row(o_log, pred_t, lk.reading(o_log, y_in), slope_t, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(np.isfinite(row_in)))
            res = (math.log(y_in) - math.log(x_tiny)) / s
            want_info_g = (nu + 1.0) / (nu + res * res) ** 2 * (nu - res * res) / (s * s)
            self.assertAlmostEqual(row_in[ix] * x_tiny, math.sqrt(want_info_g), places=12)

        # 2) Log-stored cell a.b read via exp(a.b) down to subnormal mu = exp(-720) (~1.85e-313, where 1/mu is +inf
        #    yet slope / mu == 1.0!):
        ib = C_T6P.cells.index("a.b")
        o_expb = OB_T6P["t_log_expb"]
        for log_b in (-400.0, -700.0, -720.0):
            _, _, _, pred_b, slope_b = self._state_pred("t_log_expb", a_b=log_b)
            mu_b = pred_b.value
            self.assertGreater(mu_b, 0.0)
            row_out_b = G.information_row(o_expb, pred_b, lk.reading(o_expb, 2.0), slope_b, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(np.isfinite(row_out_b)), (log_b, row_out_b))
            self.assertTrue(np.all(row_out_b == 0.0), (log_b, row_out_b))
            y_in_b = mu_b * math.exp(0.08)
            row_b = G.information_row(o_expb, pred_b, lk.reading(o_expb, y_in_b), slope_b, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertTrue(np.all(np.isfinite(row_b)), (log_b, row_b))
            res_b = (math.log(y_in_b) - math.log(mu_b)) / s
            want_ig = (nu + 1.0) / (nu + res_b * res_b) ** 2 * (nu - res_b * res_b) / (s * s)
            self.assertAlmostEqual(row_b[ib], math.sqrt(want_ig), places=12)

        # 3) t6q 12.2 第 2 条 960 行改了原 t6p 临时读法：on: log 带 resolution 的有效读数 y <= 0 取精确极限 I_m = 0（全零行，不再返回 NaN）；
        #    预测值 mu <= 0 或 on: log 不带 resolution 而 y <= 0 的情形照旧返回 NaN 行：
        y_st_r, pr_st_r, o_res, pred_res, slope_res = self._state_pred("t_log_r", a_x=1.5)
        want_ef_res = math.sqrt(G.fisher(o_res, pred_res, lk.Reading("value", 0.0))) * slope_res
        for nonpos_y in (0.0, -0.5):
            rd_np = lk.Reading("value", nonpos_y)
            self.assertEqual(G.student_t_observed_info_raw(o_res, pred_res, rd_np), 0.0)
            self.assertTrue(G.student_t_positive_observed_is_zero(o_res, pred_res, rd_np))
            row_zero = G.information_row(o_res, pred_res, rd_np, slope_res, G.CURVATURE_POSITIVE_OBSERVED)
            self.assertFalse(np.any(np.isnan(row_zero)))
            self.assertTrue(np.array_equal(row_zero, np.zeros_like(slope_res)))
            # Expected-Fisher mode stays untouched:
            row_ef = G.information_row(o_res, pred_res, rd_np, slope_res, G.CURVATURE_EXPECTED_FISHER)
            self.assertTrue(np.array_equal(row_ef, want_ef_res))

        # mu <= 0 on t_log_r still returns NaN (never masked to 0 even when y <= 0):
        for bad_mu in (0.0, -0.4):
            pred_bad_mu = lk.Prediction("continuous", bad_mu, slope_res)
            for y_chk in (1.5, 0.0, -0.5):
                rd_chk = lk.Reading("value", y_chk)
                self.assertTrue(math.isnan(G.student_t_observed_info_raw(o_res, pred_bad_mu, rd_chk)))
                self.assertFalse(G.student_t_positive_observed_is_zero(o_res, pred_bad_mu, rd_chk))
                row_bad_mu = G.information_row(
                    o_res, pred_bad_mu, rd_chk, slope_res, G.CURVATURE_POSITIVE_OBSERVED
                )
                self.assertTrue(np.all(np.isnan(row_bad_mu)))

        # on: log WITHOUT resolution and y <= 0 still returns NaN:
        _, _, _, pred_plain, slope_plain = self._state_pred("t_log", a_x=1.5)
        for nonpos_y in (0.0, -0.5):
            rd_np = lk.Reading("value", nonpos_y)
            self.assertTrue(math.isnan(G.student_t_observed_info_raw(o_log, pred_plain, rd_np)))
            self.assertFalse(G.student_t_positive_observed_is_zero(o_log, pred_plain, rd_np))
            row_plain_bad = G.information_row(
                o_log, pred_plain, rd_np, slope_plain, G.CURVATURE_POSITIVE_OBSERVED
            )
            self.assertTrue(np.all(np.isnan(row_plain_bad)))

        # Findings.read positive_observed counters on log+resolution y <= 0 + outlier + inlier:
        f_cnt = G.Findings(
            C_T6P,
            [
                (o_res, 0.0, 0.0, None),    # log + resolution, y <= 0 -> zero row, nonpos_log=1, zero_curv=1
                (o_res, 0.0, -0.02, None),  # log + resolution, y <= 0 (within [-0.05, 0.05) bin) -> nonpos_log=2, zero_curv=2
                (o_res, 0.0, 1.5, None),    # inlier r = 0 -> I_m > 0
                (OB_T6P["t_lin"], 0.0, 20.0, None),  # linear student_t outlier -> I_m = 0, zero_curv=3
            ],
            weight_mode=G.WEIGHT_MODE_OLD,
        )
        _, total_po, _, rows_po = f_cnt.read(
            np.array([y_st_r]), np.array([pr_st_r]), G.CURVATURE_POSITIVE_OBSERVED, slopes=True
        )
        self.assertTrue(math.isfinite(total_po))
        self.assertTrue(np.array_equal(rows_po[0][0], np.zeros_like(slope_res)))
        self.assertTrue(np.array_equal(rows_po[0][1], np.zeros_like(slope_res)))
        self.assertTrue(np.any(rows_po[0][2] != 0.0))
        self.assertTrue(np.array_equal(rows_po[0][3], np.zeros_like(slope_res)))
        self.assertEqual(f_cnt.last_pos_obs_nonpositive_log_reading_count, 2)
        self.assertEqual(f_cnt.last_pos_obs_zero_curv_count, 3)

        # Zero-slope prediction with I_m > 0 is NOT counted as zero curvature (checks I_m itself, not slope):
        zero_slope_pred = lk.Prediction("continuous", 1.5, np.zeros_like(slope_res))
        self.assertFalse(G.student_t_positive_observed_is_zero(o_res, zero_slope_pred, lk.Reading("value", 1.5)))


if __name__ == "__main__":
    unittest.main()
