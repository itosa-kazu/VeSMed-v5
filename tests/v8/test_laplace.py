"""laplace: maximum a posteriori point and Laplace evidence, checked on closed forms (no medical content, no cases)."""
from __future__ import annotations

import collections
import math
import unittest

import numpy as np
from scipy.linalg import expm
from scipy.stats import multivariate_normal

from test_integrate import compiled, linear_system, start
from test_integrate_sens import DOSE, fake_start, onset
from test_jacobian import flux_model
from v8 import laplace as lp


class Gaussian:
    """Gaussian readings of chosen cells at chosen times (a stand-in for batch 4's likelihood)."""

    def __init__(self, times, cells, z, sigma):
        self.times, self.cells, self.z, self.sigma = tuple(times), list(cells), np.asarray(z, float), float(sigma)

    def __call__(self, ys, present):
        n = ys.shape[1]
        r = (self.z - ys[:, self.cells]) / self.sigma
        grad = np.zeros_like(ys)
        grad[:, self.cells] = r / self.sigma
        rows = np.zeros((len(self.cells), n))
        rows[np.arange(len(self.cells)), self.cells] = 1.0 / self.sigma
        logp = float(-0.5 * np.sum(r ** 2) - r.size * math.log(self.sigma * math.sqrt(2 * math.pi)))
        return lp.Reading(logp, grad, [rows] * len(self.times))


def linear_forward(M, b):
    """ys = M θ + b, with M (T, n, p) and b (T, n)."""
    def forward(theta):
        return lp.Course(np.einsum("tnp,p->tn", M, theta) + b, M.copy(), np.ones(b.shape, dtype=bool))
    return forward


def analytic(M, b, z, sigma, mu0, cov0):
    """Posterior mean, covariance and log evidence of the linear Gaussian model (all cells read)."""
    Mf, bf, zf = M.reshape(-1, M.shape[2]), b.reshape(-1), z.reshape(-1)
    P0 = np.linalg.inv(cov0)
    A = Mf.T @ Mf / sigma ** 2 + P0
    cov = np.linalg.inv(A)
    mean = cov @ (Mf.T @ (zf - bf) / sigma ** 2 + P0 @ mu0)
    logZ = multivariate_normal(Mf @ mu0 + bf, Mf @ cov0 @ Mf.T + sigma ** 2 * np.eye(len(zf))).logpdf(zf)
    return mean, cov, logZ


def toy(seed, p=3, T=2, n=4):
    rng = np.random.default_rng(seed)
    M, b = rng.normal(size=(T, n, p)), rng.normal(size=(T, n))
    z = rng.normal(size=(T, n))
    mu0, L = rng.normal(size=p), rng.normal(size=(p, p))
    return M, b, z, mu0, L @ L.T + np.eye(p)


def evidence(M, b, z, sigma, mu0, cov0, cells=None):
    cells = list(range(M.shape[1])) if cells is None else cells
    like = Gaussian(range(M.shape[0]), cells, z[:, cells], sigma)
    names = [f"v{k}" for k in range(M.shape[2])]
    return lp.laplace([mu0], linear_forward(M, b), like, lp.gaussian(mu0, cov0), names)


class LinearGaussian(unittest.TestCase):
    def test_map_covariance_and_evidence_match_the_closed_form(self):
        M, b, z, mu0, cov0 = toy(0)
        mean, cov, logZ = analytic(M, b, z, 0.3, mu0, cov0)
        got, peaks, problems = evidence(M, b, z, 0.3, mu0, cov0)
        self.assertEqual((problems, len(peaks)), ([], 1))
        self.assertTrue(peaks[0].converged, peaks[0].message)
        np.testing.assert_allclose(peaks[0].theta, mean, rtol=1e-9, atol=1e-10)
        np.testing.assert_allclose(peaks[0].cov, cov, rtol=1e-9, atol=1e-12)
        self.assertAlmostEqual(got, logZ, places=9)

    def test_two_hypotheses_give_the_closed_form_bayes_factor(self):
        M, b, z, mu0, cov0 = toy(1)
        M2, b2 = M[:, :, :2] * 0.5, b + 0.4          # another hypothesis: two unknowns, another offset
        mu2, cov2 = mu0[:2], cov0[:2, :2] * 2.0
        bf = analytic(M, b, z, 0.3, mu0, cov0)[2] - analytic(M2, b2, z, 0.3, mu2, cov2)[2]
        got = evidence(M, b, z, 0.3, mu0, cov0)[0] - evidence(M2, b2, z, 0.3, mu2, cov2)[0]
        self.assertAlmostEqual(got, bf, places=9)

    def test_dropping_a_finding_changes_the_evidence_by_its_predictive_density(self):
        M, b, z, mu0, cov0 = toy(2)
        full = evidence(M, b, z, 0.3, mu0, cov0)[0]
        fewer = evidence(M, b, z, 0.3, mu0, cov0, cells=[0, 1, 2])[0]   # cell 3 no longer read (both times)
        mean, cov, _ = analytic(M[:, :3], b[:, :3], z[:, :3], 0.3, mu0, cov0)
        pred = multivariate_normal(M[:, 3] @ mean + b[:, 3], M[:, 3] @ cov @ M[:, 3].T + 0.09 * np.eye(2))
        self.assertAlmostEqual(full - fewer, pred.logpdf(z[:, 3]), places=9)

    def test_dropping_the_finding_that_tells_them_apart_moves_the_factor_towards_one(self):
        M, b, z, mu0, cov0 = toy(3)
        b2 = b.copy()
        b2[:, 3] += 2.0                                # H2 predicts cell 3 two units higher; nothing else differs
        z = z.copy()
        rest = analytic(M[:, :3], b[:, :3], z[:, :3], 0.3, mu0, cov0)[0]
        z[:, 3] = M[:, 3] @ rest + b[:, 3]             # cell 3 seen where H1 expects it, given the other cells
        bf_all = evidence(M, b, z, 0.3, mu0, cov0)[0] - evidence(M, b2, z, 0.3, mu0, cov0)[0]
        bf_drop = (evidence(M, b, z, 0.3, mu0, cov0, cells=[0, 1, 2])[0]
                   - evidence(M, b2, z, 0.3, mu0, cov0, cells=[0, 1, 2])[0])
        self.assertGreater(bf_all, 0.0)
        self.assertAlmostEqual(bf_drop, 0.0, places=9)

    def test_a_direction_nothing_bounds_is_named_and_gets_no_evidence(self):
        M, b, z, mu0, cov0 = toy(4)
        M[:, :, 2] = 0.0                               # the findings do not see v2 ...
        gauss = lp.gaussian(mu0[:2], cov0[:2, :2])

        def prior(theta):                              # ... and the prior says nothing of it
            v, g, I = gauss(theta[:2])
            return v, np.r_[g, 0.0], np.pad(I, ((0, 1), (0, 1)))
        like = Gaussian(range(2), range(4), z, 0.3)
        logZ, peaks, problems = lp.laplace([mu0], linear_forward(M, b), like, prior, ["v0", "v1", "v2"])
        self.assertIsNone(logZ)
        self.assertIsNone(peaks[0].log_evidence)
        self.assertEqual(len(peaks[0].unconstrained), 1)
        self.assertTrue(peaks[0].unconstrained[0].startswith("v2"), peaks[0].unconstrained)
        self.assertIn("v2", problems[0])


class TwoPeaks(unittest.TestCase):
    def test_each_peak_has_its_own_evidence_and_they_add(self):
        """y = θ², one reading near 1: two maxima near ±1; Laplace per peak, summed, against quadrature."""
        sigma, s0, zv = 0.05, 3.0, 1.0

        def forward(theta):
            return lp.Course(np.array([[theta[0] ** 2]]), np.array([[[2 * theta[0]]]]), np.ones((1, 1), bool))
        like = Gaussian([0.0], [0], [[zv]], sigma)
        prior = lp.gaussian(np.zeros(1), np.array([[s0 ** 2]]))
        logZ, peaks, problems = lp.laplace([np.array([0.5]), np.array([-0.4]), np.array([0.7])], forward, like,
                                           prior, ["v0"])
        self.assertEqual((problems, len(peaks)), ([], 2))                  # 0.5 and 0.7 reach the same peak
        self.assertAlmostEqual(abs(peaks[0].theta[0]), abs(peaks[1].theta[0]), places=8)
        x = np.linspace(-3, 3, 600001)
        dens = np.exp(-0.5 * ((zv - x ** 2) / sigma) ** 2 - 0.5 * (x / s0) ** 2) / (2 * math.pi * sigma * s0)
        exact = math.log(np.sum(dens) * (x[1] - x[0]))
        self.assertAlmostEqual(logZ, exact, places=2)       # Laplace's own error for this curvature (~1e-3)
        self.assertAlmostEqual(logZ - peaks[0].log_evidence, math.log(2.0), places=8)


class NonFinite(unittest.TestCase):
    """run8 2: a trial point whose L is finite but whose slopes are not (here S made nan in a ball; no medical content).
    Before: laplace.evaluate checked L only, the fit took such a point, and the peak's log Z came out nan, which the
    sums downstream dropped as if the hypothesis were not there.  Now the point is turned down and counted by why,
    and a peak whose evidence is not a finite number is named and gives no evidence (as one nothing bounds)."""

    def setUp(self):
        self.M, self.b, self.z, self.mu0, self.cov0 = toy(0)
        self.mean = analytic(self.M, self.b, self.z, 0.3, self.mu0, self.cov0)[0]
        self.like = Gaussian(range(2), range(4), self.z, 0.3)
        self.prior = lp.gaussian(self.mu0, self.cov0)

    def forward(self, bad):
        lin = linear_forward(self.M, self.b)

        def forward(theta):
            c = lin(theta)
            if bad(theta):
                c.S[0, 0, 0] = np.nan
            return c
        forward.tally = collections.Counter()
        return forward

    def test_finite_value_with_non_finite_slopes_is_turned_down_and_counted(self):
        f = self.forward(lambda th: True)
        self.assertIsNone(lp.evaluate(self.mu0, f, self.like, self.prior))
        self.assertEqual(dict(f.tally), {lp.TALLY_SLOPES: 1})

    def test_a_fit_whose_peak_has_non_finite_slopes_gives_no_nan(self):
        f = self.forward(lambda th: np.linalg.norm(th - self.mean) < 0.05)
        logZ, peaks, problems = lp.laplace([self.mu0], f, self.like, self.prior, ["v0", "v1", "v2"])
        self.assertFalse(logZ is not None and not math.isfinite(logZ), logZ)
        self.assertTrue(all(pk.log_evidence is None or math.isfinite(pk.log_evidence) for pk in peaks))
        self.assertGreater(f.tally[lp.TALLY_SLOPES], 0)

    def test_a_peak_whose_evidence_is_not_finite_is_named(self):
        import dataclasses
        logZ, peaks, problems = evidence(self.M, self.b, self.z, 0.3, self.mu0, self.cov0)
        far = dataclasses.replace(peaks[0], theta=peaks[0].theta + 100.0, log_evidence=math.nan)
        got, distinct, notes = lp.combine([peaks[0], far])
        self.assertEqual(len(distinct), 2)
        self.assertIsNone(got)
        self.assertEqual(len(notes), 1)
        self.assertIn("不是有限数", notes[0])


class ThroughTheWalk(unittest.TestCase):
    def test_linear_system_evidence_against_the_matrix_exponential(self):
        a, m = linear_system()
        c = compiled(m)
        centre = np.array([1.0, 2.0, 3.0, 4.0])
        y, present = start(c, {f"d.s{i}": centre[i] for i in range(4)})
        B = np.array([[1.0, 0.0], [0.5, 1.0], [0.0, -1.0], [0.2, 0.3]])
        times = (1.0, 3.0)
        M = np.stack([expm(a * t) @ B for t in times])
        b = np.stack([expm(a * t) @ centre for t in times])
        z = b + np.array([[0.1, -0.2, 0.05, 0.3], [-0.1, 0.1, 0.2, -0.05]])
        mu0, cov0 = np.zeros(2), np.diag([0.5, 2.0])
        mean, cov, logZ = analytic(M, b, z, 0.2, mu0, cov0)
        fwd = lp.walk(c, centre, B, present, 0.0, times, rtol=1e-7, atol=1e-9)
        got, peaks, problems = lp.laplace([mu0], fwd, Gaussian(times, range(4), z, 0.2), lp.gaussian(mu0, cov0),
                                          lp.names_of(2, None))
        self.assertEqual(problems, [])
        np.testing.assert_allclose(peaks[0].theta, mean, atol=1e-4)
        np.testing.assert_allclose(peaks[0].cov, cov, rtol=1e-3)
        self.assertAlmostEqual(got, logZ, places=3)


class OneOnset:
    """A hypothesis with one onset (every op of 7.2 plus an input), Gaussian prior on (t, ξ)."""
    names = ("d",)

    def __init__(self, mean, cov):
        self.prior = lp.gaussian(mean, cov)

    def onsets(self, events):
        return (onset(float(events[0]), float(events[1])),)

    def log_prior(self, events):
        return self.prior(events)


class Nonlinear(unittest.TestCase):
    TOL = dict(rtol=1e-7, atol=1e-9)

    def setup(self):
        c = flux_model()
        y, present = fake_start(c)
        basis = np.zeros((c.n, 1))
        basis[c.index()["c.b"], 0] = 0.3
        truth = np.array([0.0, 2.0, 0.2])                       # v0, t, ξ
        hyp = OneOnset(truth[1:], np.diag([1.0, 0.25]))
        times = (3.0, 5.0, 8.0)
        cells = [c.index()[n] for n in ("c.a", "c.b", "c.s", "c.f", "c.z")]
        clean = lp.walk(c, y, basis, present, 0.0, times, hyp, inputs0=DOSE, **self.TOL)(truth)
        like = Gaussian(times, cells, clean.ys[:, cells], 0.02)
        fwd = lp.walk(c, y, basis, present, 0.0, times, hyp, inputs0=DOSE, **self.TOL)
        prior = lp.joint(lp.gaussian(np.zeros(1), np.eye(1)), 1, hyp)
        return truth, fwd, like, prior, lp.names_of(1, hyp)

    def test_gradient_against_central_differences(self):
        truth, fwd, like, prior, names = self.setup()
        theta = truth + np.array([0.4, 0.3, -0.15])
        st = lp.evaluate(theta, fwd, like, prior)
        for k in range(3):
            e = np.zeros(3)
            e[k] = 1e-4
            up, dn = lp.evaluate(theta + e, fwd, like, prior), lp.evaluate(theta - e, fwd, like, prior)
            fd = (up.value - dn.value) / 2e-4
            self.assertAlmostEqual(st.grad[k] / fd, 1.0, delta=5e-3, msg=f"{names[k]}: {st.grad[k]} vs {fd}")

    def test_converges_to_the_known_maximum(self):
        truth, fwd, like, prior, names = self.setup()
        pk = lp.fit(truth + np.array([0.4, 0.3, -0.15]), fwd, like, prior, names)
        self.assertEqual(names, ["v0", "t[d]", "xi[d]"])
        np.testing.assert_allclose(pk.theta, truth, atol=2e-3)
        self.assertIsNotNone(pk.log_evidence)


if __name__ == "__main__":
    unittest.main()
