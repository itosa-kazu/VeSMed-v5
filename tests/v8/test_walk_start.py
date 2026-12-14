"""The walk's start bounds the onset times (stack-2 乙3): an onset before it stops the forward by name
(laplace.ONSET_BEFORE_WALK_START); a fit whose maximum sits on the start holds the onset there and gives the truncated
boundary evidence with an onset_boundary_hit note (约定 t6b 7.1, q4 answer 4), exact when L is quadratic;
``walk(..., sens=False)`` gives the same values without columns.  Toy fixtures of _hyp_toy (4-cell linear system,
Gaussian readings of every cell) and a forward linear in θ."""
from __future__ import annotations

import unittest

import numpy as np
from scipy import stats

from _hyp_toy import EarlyToy, Gaussian, ToyHyp, walk_onset
from test_integrate import compiled, linear_system, start
from v8 import laplace as lp

MU, COV, MASS = {"ta": np.array([1.0, 0.0])}, {"ta": np.diag([1.0, 1.0])}, {"ta": 0.0}
TIMES = (1.0, 2.0, 3.0)


def toy():
    _, m = linear_system()
    c = compiled(m)
    y0, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
    return c, y0, present, ToyHyp(("ta",), MU, COV, MASS, walk_onset)


class WalkStart(unittest.TestCase):
    def test_an_onset_before_the_start_stops_by_name(self):
        c, y0, present, hyp = toy()
        f = lp.walk(c, y0, np.zeros((c.n, 0)), present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9)
        self.assertEqual(f.t0, 0.0)
        course = f(np.array([-0.5, 0.3]))
        self.assertTrue(course.stopped and course.stopped[0].startswith(lp.ONSET_BEFORE_WALK_START), course.stopped)

    def test_a_maximum_on_the_start_is_held_there_with_an_evidence(self):
        # the readings come from an onset at -1 h, the walk starts at 0 h: L rises all the way to the start
        toy = EarlyToy()
        problem = toy.problem(0.0)
        hyp = toy.hyp((toy.name,))
        f = problem.forward(hyp, None)
        prior = lp.joint(problem.v_prior, problem.d, hyp)
        pk = lp.fit(np.array([0.0, 0.5, 0.3]), f, toy.likelihood, prior, lp.names_of(problem.d, hyp))
        self.assertIn(f"{lp.ONSET_BOUNDARY_HIT}：ta#0 ", pk.message)
        self.assertEqual(pk.boundary, ("ta#0",))
        self.assertTrue(pk.converged, pk.message)
        self.assertEqual(pk.theta[1], 0.0)
        self.assertLess(pk.grad[1], 0.0)                       # L still rises towards earlier times
        self.assertLess(pk.iterations, 40)
        z, distinct, notes = lp.combine([pk])
        self.assertTrue(np.isfinite(z))
        self.assertEqual(notes, [])

    def test_values_only(self):
        c, y0, present, hyp = toy()
        basis = np.array([[0.3], [0.0], [0.2], [0.1]])
        th = np.array([0.1, 0.5, 0.3])
        a = lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9)(th)
        b = lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9, sens=False)(th)
        self.assertEqual(b.stopped, [])
        self.assertEqual(b.S.shape, (len(TIMES), c.n, 0))
        np.testing.assert_array_equal(a.ys, b.ys)
        self.assertFalse(hasattr(lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, sens=False), "final"))


class Linear:
    """θ -> a course linear in θ (ys = M θ + b, S = M) with a walk's start: L is exactly quadratic."""

    def __init__(self, M, b, t0, T, n):
        self.M, self.b, self.t0, self.T, self.n = M, b, t0, T, n

    def __call__(self, theta):
        p = len(theta)
        return lp.Course((self.M @ theta + self.b).reshape(self.T, self.n), self.M.reshape(self.T, self.n, p),
                         np.ones((self.T, self.n), bool), [])


def quadratic_case(names, truth, prior_mean):
    """Readings made at ``truth`` (onset times before 0 h), the walk's start at 0 h; the exact evidence over the
    allowed side t ≥ 0 from the unconstrained Gaussian (its maximum, precision, and P(t ≥ 0) under it)."""
    rng = np.random.default_rng(7)
    T, n, p = 2, 3, len(names)
    M, b = rng.normal(size=(T * n, p)), rng.normal(size=T * n)
    f = Linear(M, b, 0.0, T, n)
    lik = Gaussian(TIMES[:T], range(n), f(np.asarray(truth, float)).ys, 1.0)
    prior = lp.gaussian(np.asarray(prior_mean, float), 4.0 * np.eye(p))
    A = M.T @ M + np.eye(p) / 4.0
    m = np.linalg.solve(A, M.T @ (lik.z.ravel() - b) + np.asarray(prior_mean, float) / 4.0)
    Lm = lik(f(m).ys, None).logp + prior(m)[0]
    full = Lm + 0.5 * p * np.log(2 * np.pi) - 0.5 * np.linalg.slogdet(A)[1]
    ts = [j for j, name in enumerate(names) if name.startswith("t[")]
    cov = np.linalg.inv(A)[np.ix_(ts, ts)]
    inside = stats.multivariate_normal(mean=-m[ts], cov=cov).logcdf(np.zeros(len(ts))) if len(ts) > 1 else \
        stats.norm.logsf(0.0, loc=m[ts[0]], scale=np.sqrt(cov[0, 0]))
    return f, lik, prior, m, full + inside


class TruncatedBoundary(unittest.TestCase):
    """The truncated boundary approximation is the integral of exp(L) over t ≥ start when L is quadratic."""

    def test_one_onset_on_the_start(self):
        names = ["v0", "t[a]", "xi[a]"]
        f, lik, prior, m, exact = quadratic_case(names, [0.2, -1.0, 0.5], [0.0, 1.0, 0.0])
        self.assertLess(m[1], 0.0)                             # the free maximum is before the start
        pk = lp.fit(np.array([0.0, 2.0, 0.0]), f, lik, prior, names)
        self.assertEqual((pk.boundary, pk.theta[1]), (("a",), 0.0))
        self.assertTrue(pk.converged, pk.message)
        self.assertAlmostEqual(pk.log_evidence, exact, places=5)

    def test_two_onsets_on_the_start(self):
        names = ["t[a]", "xi[a]", "t[b]", "xi[b]"]
        f, lik, prior, m, exact = quadratic_case(names, [-1.0, 0.5, -0.8, 0.3], [1.0, 0.0, 1.0, 0.0])
        self.assertTrue(m[0] < 0.0 and m[2] < 0.0, m)
        pk = lp.fit(np.array([2.0, 0.0, 2.0, 0.0]), f, lik, prior, names)
        self.assertEqual(pk.boundary, ("a", "b"))
        self.assertTrue(pk.converged, pk.message)
        self.assertAlmostEqual(pk.log_evidence, exact, places=4)

    def test_the_correction_alone(self):
        self.assertAlmostEqual(lp.truncated(np.zeros(1), np.eye(1)), np.log(0.5), places=12)
        a, g = np.diag([2.0, 0.5]), np.array([-1.5, -0.2])
        one = lp.truncated(g[:1], a[:1, :1]) + lp.truncated(g[1:], a[1:, 1:])
        self.assertAlmostEqual(lp.truncated(g, a), one, places=6)
        self.assertAlmostEqual(lp.truncated(np.array([-40.0]), np.eye(1)),                 # far tail, no underflow
                               stats.norm.logcdf(-40.0) + 800.0, places=6)
        self.assertIsNone(lp.truncated(np.zeros(3), np.eye(3)))


if __name__ == "__main__":
    unittest.main()
