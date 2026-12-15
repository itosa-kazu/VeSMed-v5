"""integrate_sens: the Rosenbrock-W walk and its forward sensitivities, on small fake systems (no medical content)."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.linalg import expm

from test_integrate import compiled, linear_system, start
from test_jacobian import RANGES, flux_model
from _model import Model
from v8 import absent, integrate, integrate_sens as isens
from v8.background_schema import Action
from v8.integrate import Change
from v8.names import Place

REPO = Path(__file__).resolve().parents[2]
TIGHT = dict(rtol=1e-8, atol=1e-10)
FD = dict(rtol=1e-7, atol=1e-9)        # the difference tests: five walks each
DOSE = {"bg.dose": 0.8}
PLACE = Place("(test)", None, "")


def fake_start(c):
    y, present, found = absent.initial_state(c, {n: 0.5 * sum(RANGES[n]) + 0.1 for n in RANGES})
    assert found == [], found
    return y, present


def act(var, op, value, scaling="none", scale=1.0):
    return Action(var, op, value, scaling, scale, PLACE)


ACTIONS = (act("c.s", "add", 0.2, "add", 0.5), act("c.a", "scale_exp", 0.1, "exp", 0.7),
           act("c.f", "approach_one", 0.3, "exp", 1.0), act("c.t", "subtract", 0.1, "add", 0.3),
           act("c.z", "seed_log", -0.5, "add", 1.0))


def onset(t, xi):
    """Every op of 7.2, plus an input set to e^ξ with a slope (so ∂f/∂τ and ∂f/∂ξ are explicit too)."""
    return isens.Onset(t, xi, ACTIONS, inputs={"bg.dose": (float(np.exp(xi)), 0.01)},
                       d_inputs={"bg.dose": (float(np.exp(xi)), 0.0)})


class LinearSolve(unittest.TestCase):
    def test_lu_keeps_a_row_that_reads_only_itself(self):
        """A cell whose row of W holds only its diagonal, with 0 on the right, is exactly 0 in the solution: the LU
        keeps its pivots on the diagonal (LU_OPTIONS).  On this matrix SuperLU's default partial pivoting takes row 1
        for column 0 and leaves -3e-17 there; GMRES keeps 0 too.  Arbitrary numbers, no medical content."""
        W = sp.csc_matrix(np.array([[1.014, 0.0, 0.0, 0.0], [1.88, 3.477, 0.64, 1.377], [0.262, 2.61, 1.0, 0.0],
                                    [2.144, -2.798, 1.378, -0.946]]))
        b = np.array([0.0, 0.443, 0.051, -0.38])
        stats = {"linear_columns": 0, "gmres_iterations": 0, "gmres_not_converged": 0}
        for kind in ("lu", "gmres"):
            lin = isens.Linear(kind, stats)
            self.assertTrue(lin.factor(W))
            x = lin.solve(b)
            self.assertEqual(x[0], 0.0, kind)
            np.testing.assert_allclose(W @ x, b, atol=1e-9)
        self.assertNotEqual(isens.splu(W).solve(b)[0], 0.0)   # the default pivoting does lose it here
        self.assertEqual(isens.LINEAR, "lu")

    def test_lu_residual_above_the_gmres_line_is_named(self):
        """Every LU solve is measured as GMRES measures its own (Jacobi-scaled residual against GMRES_RTOL x the scaled
        right-hand side).  Diagonal pivots on [[1, 1e10], [1e10, 1]] leave a residual near 2e-7 of b = (1, 1): that
        solve raises LinearMiss (one column of two); the same W with partial pivoting, and a W whose diagonal
        dominates, pass.  Arbitrary numbers, no medical content."""
        stats = {"linear_columns": 0, "gmres_iterations": 0, "gmres_not_converged": 0}
        lin = isens.Linear("lu", stats)
        self.assertTrue(lin.factor(sp.csc_matrix(np.array([[1.0, 1e10], [1e10, 1.0]]))))
        with self.assertRaises(isens.LinearMiss) as got:
            lin.solve(np.array([[1.0, 1.0], [1.0, 0.0]]))
        self.assertGreater(got.exception.worst, integrate.GMRES_RTOL)
        self.assertEqual(got.exception.columns, 1)
        ok = isens.Linear("lu", stats)
        self.assertTrue(ok.factor(sp.csc_matrix(np.array([[4.0, 1.0], [1.0, 3.0]]))))
        ok.solve(np.array([[1.0, 0.0], [1.0, 0.0]]))                 # a zero column passes too (0 <= 0)
        with np.errstate(all="ignore"):
            x = ok.solve(np.array([np.nan, 1.0]))                    # not finite: left to the walk's own checks
        self.assertTrue(np.isnan(x).all())

    def test_a_missed_solve_stops_the_walk_by_name(self):
        """The walk does not try another solver when an LU solve misses: it stops there with the problem named."""
        from unittest import mock
        a, m = linear_system()
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        full = isens.run(c, y, present, 0.0, 10.0, S0=np.eye(4), t_out=[10.0], linear="lu", **FD)
        self.assertEqual(full.stopped, [])
        calls = []

        def miss(B, X):
            calls.append(1)
            if len(calls) == 40:
                raise isens.LinearMiss(3e-7, 1)

        with mock.patch.object(isens.Linear, "residual", side_effect=miss):
            r = isens.run(c, y, present, 0.0, 10.0, S0=np.eye(4), t_out=[10.0], linear="lu", **FD)
        self.assertEqual(len(calls), 40)
        self.assertEqual(len(r.stopped), 1)
        self.assertIn("稀疏 LU", r.stopped[0].message)
        self.assertIn("不换解法", r.stopped[0].message)
        self.assertLess(r.stats["steps"], full.stats["steps"])
        self.assertEqual(r.stats["gmres_iterations"], 0)


HAS_NUMBA = importlib.util.find_spec("numba") is not None


def random_w(rng, n, dense, dominant):
    """A sparse W with every diagonal stored: random pattern, values in [-1, 1], diagonal made dominant or not."""
    A = sp.random(n, n, density=dense, random_state=rng, data_rvs=lambda k: rng.uniform(-1, 1, k)).tocsc()
    A = (A + sp.diags(rng.uniform(1.0, 2.0, n) * (n * dense + 1.0 if dominant else 1.0))).tocsc()
    A.sum_duplicates()
    A.sort_indices()
    return A


@unittest.skipUnless(HAS_NUMBA, "numba not installed")
class NativeLU(unittest.TestCase):
    """Linear("lu_native"): scipy's LU (same options) in machine code.  Arbitrary numbers, no medical content."""

    def stats(self):
        return {"linear_columns": 0, "gmres_iterations": 0, "gmres_not_converged": 0}

    def test_solves_as_scipy_does_to_rounding(self):
        rng = np.random.default_rng(7)
        st = self.stats()
        for k in range(40):
            n = int(rng.integers(2, 60))
            W = random_w(rng, n, float(rng.uniform(0.02, 0.3)), dominant=k % 2 == 0)
            a, b = isens.Linear("lu", st), isens.Linear("lu_native", st)
            if not a.factor(W):
                continue
            self.assertTrue(b.factor(W))
            for B in (rng.normal(size=n), rng.normal(size=(n, 3)), np.zeros((n, 2))):
                try:
                    xa = a.solve(B)
                except isens.LinearMiss as miss:
                    with self.assertRaises(isens.LinearMiss) as got:
                        b.solve(B)
                    self.assertEqual(got.exception.columns, miss.columns)
                    continue
                xb = b.solve(B)
                self.assertEqual(xa.shape, xb.shape)
                np.testing.assert_allclose(xb, xa, rtol=1e-9, atol=1e-12 * float(np.max(np.abs(xa), initial=1.0)))
        self.assertGreater(st["linear_columns"], 0)

    def test_keeps_a_row_that_reads_only_itself(self):
        W = sp.csc_matrix(np.array([[1.014, 0.0, 0.0, 0.0], [1.88, 3.477, 0.64, 1.377], [0.262, 2.61, 1.0, 0.0],
                                    [2.144, -2.798, 1.378, -0.946]]))
        lin = isens.Linear("lu_native", self.stats())
        self.assertTrue(lin.factor(W))
        self.assertIsNotNone(lin.fac)
        x = lin.solve(np.array([0.0, 0.443, 0.051, -0.38]))
        self.assertEqual(x[0], 0.0)
        np.testing.assert_allclose(W @ x, [0.0, 0.443, 0.051, -0.38], atol=1e-9)

    def test_residual_above_the_gmres_line_is_named(self):
        lin = isens.Linear("lu_native", self.stats())
        self.assertTrue(lin.factor(sp.csc_matrix(np.array([[1.0, 1e10], [1e10, 1.0]]))))
        with self.assertRaises(isens.LinearMiss) as got:
            lin.solve(np.array([[1.0, 1.0], [1.0, 0.0]]))
        self.assertGreater(got.exception.worst, integrate.GMRES_RTOL)
        self.assertEqual(got.exception.columns, 1)
        ok = isens.Linear("lu_native", self.stats())
        self.assertTrue(ok.factor(sp.csc_matrix(np.array([[4.0, 1.0], [1.0, 3.0]]))))
        ok.solve(np.array([[1.0, 0.0], [1.0, 0.0]]))
        with np.errstate(all="ignore"):
            x = ok.solve(np.array([np.nan, 1.0]))
        self.assertTrue(np.isnan(x).all())

    def test_a_pivot_off_the_diagonal_is_left_to_scipy(self):
        """A diagonal that is 0 once eliminated (SuperLU takes another row there), a pattern without its diagonal, and
        an exactly singular W: scipy factors them, as kind "lu" does."""
        st = self.stats()
        for W in (sp.csc_matrix(np.array([[2.0, -2.0, -1.0], [1.0, 1.0, -1.0], [-2.0, 1.0, 1.0]])),
                  sp.csc_matrix(np.array([[0.0, 2.0], [3.0, 1.0]]))):
            a, b = isens.Linear("lu", st), isens.Linear("lu_native", st)
            self.assertTrue(a.factor(W))
            self.assertTrue(b.factor(W))
            self.assertIsNone(b.fac)
            B = np.arange(1.0, W.shape[0] + 1)

            def outcome(lin):
                try:
                    with np.errstate(all="ignore"):
                        return lin.solve(B).tobytes()
                except isens.LinearMiss as miss:      # a zero diagonal: the residual's scale d is 0 (both kinds)
                    return repr((miss.worst, miss.columns))
            self.assertEqual(outcome(a), outcome(b))
        self.assertFalse(isens.Linear("lu_native", st).factor(sp.csc_matrix(np.array([[1.0, 2.0], [2.0, 4.0]]))))
        self.assertFalse(isens.Linear("lu_native", st).factor(sp.csc_matrix(np.array([[1.0, np.inf], [0.0, 1.0]]))))

    def test_walk_as_with_scipy(self):
        a, m = linear_system()
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        ra = isens.run(c, y, present, 0.0, 10.0, S0=np.eye(4), t_out=[3.0, 10.0], linear="lu", **FD)
        rb = isens.run(c, y, present, 0.0, 10.0, S0=np.eye(4), t_out=[3.0, 10.0], linear="lu_native", **FD)
        self.assertEqual(rb.stopped, [])
        self.assertEqual(ra.stats, rb.stats)
        np.testing.assert_allclose(rb.y, ra.y, rtol=1e-12)
        np.testing.assert_allclose(rb.S, ra.S, rtol=1e-12, atol=1e-15)


class ClosedForm(unittest.TestCase):
    def test_linear_system_and_its_sensitivity_match_the_matrix_exponential(self):
        a, m = linear_system()
        c = compiled(m)
        x0 = np.array([1.0, 2.0, 3.0, 4.0])
        y, present = start(c, {f"d.s{i}": x0[i] for i in range(4)})
        for linear in ("gmres", "lu"):
            r = isens.run(c, y, present, 0.0, 10.0, S0=np.eye(4), t_out=[3.0, 10.0], linear=linear, **FD)
            self.assertEqual(r.stopped, [])
            self.assertEqual(r.columns, ["v0", "v1", "v2", "v3"])
            for k, t in enumerate((3.0, 10.0)):
                np.testing.assert_allclose(r.y[k], expm(a * t) @ x0, rtol=1e-4, atol=1e-5)
                np.testing.assert_allclose(r.S[k], expm(a * t), rtol=1e-4, atol=1e-5)

    def test_error_falls_as_the_tolerance_tightens(self):
        a, m = linear_system()
        c = compiled(m)
        x0 = np.array([1.0, 2.0, 3.0, 4.0])
        y, present = start(c, {f"d.s{i}": x0[i] for i in range(4)})
        errs = []
        for rtol in (1e-5, 1e-7):
            r = isens.run(c, y, present, 0.0, 3.0, t_out=[3.0], rtol=rtol, atol=rtol * 1e-2)
            errs.append(np.max(np.abs(r.y[0] - expm(a * 3.0) @ x0)))
        self.assertLess(errs[1], errs[0] / 10)


class AgainstScipy(unittest.TestCase):
    def test_same_course_as_the_bdf_walk(self):
        c = flux_model()
        y, present = fake_start(c)
        ch = (Change(10.0, inputs={"bg.dose": (1.2, -0.01)}),)
        a = integrate.run(c, y, present, 0.0, 20.0, inputs0=DOSE, changes=ch, t_out=[5.0, 10.0, 20.0],
                          rtol=1e-11, atol=1e-13, jacobian="analytic")
        for linear in ("gmres", "lu"):
            b = isens.run(c, y, present, 0.0, 20.0, inputs0=DOSE, changes=ch, t_out=[5.0, 10.0, 20.0],
                          linear=linear, **TIGHT)
            self.assertEqual((a.stopped, b.stopped), ([], []))
            np.testing.assert_array_equal(a.present, b.present)
            np.testing.assert_allclose(b.y, a.y, rtol=1e-5, atol=1e-6)


class Sensitivity(unittest.TestCase):
    def fd(self, run, e):
        up, dn = run(+e), run(-e)
        self.assertEqual((up.stopped, dn.stopped), ([], []))
        return (np.nan_to_num(up.y) - np.nan_to_num(dn.y)) / (2 * e)

    def check(self, got, fd, scale, margin=2e-4):
        np.testing.assert_allclose(got, fd, rtol=0, atol=margin * scale)

    def test_starting_directions(self):
        c = flux_model()
        y, present = fake_start(c)
        S0 = np.random.default_rng(0).normal(size=(c.n, 2))
        S0[~present] = 0.0
        outs = [5.0, 10.0]
        r = isens.run(c, y, present, 0.0, 10.0, inputs0=DOSE, S0=S0, t_out=outs, **FD)
        for k in range(2):
            fd = self.fd(lambda e: isens.run(c, y + e * S0[:, k], present, 0.0, 10.0, inputs0=DOSE, t_out=outs,
                                             **FD), 1e-4)
            self.check(r.S[:, :, k], fd, np.max(np.abs(fd)))

    def test_jump_intensity_and_jump_time(self):
        c = flux_model()
        y, present = fake_start(c)
        tau, xi, outs = 2.0, 0.2, [4.0, 8.0]
        r = isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(tau, xi),), t_out=outs, **FD)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.columns, ["t[0]", "xi[0]"])
        self.assertTrue(r.present[0, c.index()["c.z"]])
        for col, run in ((1, lambda e: isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(tau, xi + e),),
                                                 t_out=outs, **FD)),
                         (0, lambda e: isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(tau + e, xi),),
                                                 t_out=outs, **FD))):
            fd = self.fd(run, 1e-4)
            self.check(r.S[:, :, col], fd, np.max(np.abs(fd)))

    def test_the_time_column_has_the_jump_in_the_right_hand_side(self):
        """Right after the onset, d y / d τ = G f- - f+ (nothing before τ depends on τ)."""
        c = flux_model()
        y, present = fake_start(c)
        tau = 3.0
        r = isens.run(c, y, present, 0.0, tau, inputs0=DOSE, onsets=(onset(tau, 0.2),), **FD)
        before = isens.run(c, y, present, 0.0, tau, inputs0=DOSE, **FD)
        w = isens.Walk(c, 1e-8, 1e-10, "lu", 0, None)
        integrate.set_inputs(c, w.rhs, tau, DOSE, first=True)
        w.rhs.present = before.present_end.copy()
        y_b = np.nan_to_num(before.y_end)
        f_minus = w.f(tau, y_b)
        G = np.ones(c.n)
        ix = c.index()
        G[ix["c.a"]] = np.exp(0.1 * np.exp(0.7 * 0.2))
        G[ix["c.f"]] = np.exp(-0.3 * np.exp(0.2))
        integrate.set_inputs(c, w.rhs, tau, {"bg.dose": (float(np.exp(0.2)), 0.01)}, first=False)
        w.rhs.present = r.present_end.copy()
        f_plus = w.f(tau, np.nan_to_num(r.y_end))
        np.testing.assert_allclose(r.S_end[:, 0], G * f_minus - f_plus, rtol=1e-9, atol=1e-12)

    def test_through_an_extinction_and_a_seed(self):
        """A log cell seeded by an onset at e^ξ-scaled size, then falling below its extinction_log."""
        _, m = linear_system()
        m.cell("d.l", scale="log", category="load", absent=True, extinction=-3.0)
        m.mech("  - {target: d.l, role: signed_rate, weight: -1.0}\n"
               "  - {target: d.l, role: signed_rate, source: d.s1, kernel: linear, weight: -0.3}\n"
               "  - {target: d.s0, role: signed_rate, source: d.l, kernel: exp, weight: 0.3}\n", ["d.l", "d.s0"],
               file="mechanisms/load.yaml")
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        seed = (act("d.l", "seed_log", 0.5, "exp", 0.4),)
        outs = [6.0, 8.0]

        def go(tau, xi, S0=None):
            return isens.run(c, y, present, 0.0, 8.0, onsets=(isens.Onset(tau, xi, seed),), S0=S0, t_out=outs,
                             **FD)
        S0 = np.zeros((c.n, 1))
        S0[c.index()["d.s1"], 0] = 1.0
        r = go(1.0, 0.1, S0)
        self.assertEqual(r.stopped, [])
        self.assertIn("absent", [w for _, _, w in r.switches])
        self.assertFalse(r.present[-1, c.index()["d.l"]])
        for col, run in ((1, lambda e: go(1.0 + e, 0.1)), (2, lambda e: go(1.0, 0.1 + e)),
                         (0, lambda e: isens.run(c, y + e * S0[:, 0], present, 0.0, 8.0,
                                                 onsets=(isens.Onset(1.0, 0.1, seed),), t_out=outs, **FD))):
            # error control is on the state only; across the extinction the columns are good to a few
            # parts in 1e3 at rtol 1e-7 and the gap falls about 50x at rtol 1e-9 (both sides converge)
            fd = self.fd(run, 1e-4)
            self.check(r.S[:, :, col], fd, np.max(np.abs(fd)), margin=1e-2)

    def test_through_an_activation_inside_a_step(self):
        """An absent log cell fed once a signed cell turns positive: activated at a time that moves with p."""
        m = Model()
        m.cell("e.x", scale="signed", category="balance", mean=-1.0)
        m.cell("e.l", scale="log", category="load", absent=True)
        m.mech("  - {target: e.x, role: signed_rate, weight: 0.4}\n"
               "  - {target: e.l, role: production, source: e.x, kernel: linear, weight: 2.0}\n"
               "  - {target: e.l, role: signed_rate, weight: -0.3}\n", ["e.x", "e.l"])
        c = compiled(m)
        y, present = start(c, {"e.x": -1.0})
        S0 = np.zeros((c.n, 1))
        S0[c.index()["e.x"], 0] = 1.0
        outs = [5.0, 9.0]
        r = isens.run(c, y, present, 0.0, 9.0, S0=S0, t_out=outs, **FD)
        self.assertEqual(r.stopped, [])
        self.assertEqual([w for _, _, w in r.switches], ["activated"])
        fd = self.fd(lambda e: isens.run(c, y + e * S0[:, 0], present, 0.0, 9.0, t_out=outs, **FD), 1e-4)
        self.check(r.S[:, :, 0], fd, np.max(np.abs(fd)))


class InputColumns(unittest.TestCase):
    def test_explicit_terms_against_central_differences(self):
        """∂f/∂p and ∂f/∂t now come from the analytic Jacobian's input columns; the central difference on the
        input (the first round's way) and on t give the same numbers."""
        c = flux_model()
        y, present = fake_start(c)
        w = isens.Walk(c, 1e-8, 1e-10, "lu", 2, None)
        w.rhs.present = present
        t, tau, xi, b = 5.0, 3.0, 0.2, 0.01
        integrate.set_inputs(c, w.rhs, tau, {"bg.dose": (float(np.exp(xi)), b)}, first=True)
        j = c.inputs.index("bg.dose")
        w.owner[j] = (0, 1, b, float(np.exp(xi)), 0.0, tau)
        got = w.Fp(t, y)
        value = w.rhs.inputs.at(t)
        e = np.zeros(len(c.inputs))
        e[j] = 1e-6 * max(1.0, abs(value[j]))
        col = (w.shifted(t, y, e).dy - w.shifted(t, y, -e).dy) / (2 * e[j])
        want = np.outer(col, w.input_dirs(t)[j])
        self.assertGreater(float(np.abs(want).max()), 1e-3)
        np.testing.assert_allclose(got, want, rtol=1e-6, atol=1e-9 * float(np.abs(want).max()))
        f0 = w.f(t, y)
        dt = 1e-4
        dfdt = (w.f(t + dt, y) - w.f(t - dt, y)) / (2 * dt)
        np.testing.assert_allclose(w.T(t, y, f0), dfdt, rtol=1e-6, atol=1e-9 * max(1.0, float(np.abs(dfdt).max())))


class Pieces(unittest.TestCase):
    def test_batched_gmres_against_a_dense_solve(self):
        rng = np.random.default_rng(1)
        n = 40
        A = sp.random(n, n, density=0.1, random_state=2, format="csr") + sp.diags(4.0 + rng.random(n))
        B = rng.normal(size=(n, 7))
        X, iters, ok = isens.gmres_columns(A, A.diagonal(), B)
        self.assertTrue(ok)
        np.testing.assert_allclose(X, np.linalg.solve(A.toarray(), B), rtol=1e-8, atol=1e-10)

    def test_rounding_past_a_bound_is_put_back_and_counted(self):
        c = flux_model()
        w = isens.Walk(c, 1e-5, 1e-6, "gmres", 0, None)
        y, present = fake_start(c)
        a, f = c.index()["c.a"], c.index()["c.f"]
        y[a], y[f] = -1e-25, 1.0 + 1e-9
        small, big = w.settle(y)
        self.assertEqual(sorted(i for i, _ in small), sorted([a, f]))
        self.assertEqual(big, [])
        y[a] = -1e-5                                   # ten times the tolerance: not rounding
        small, big = w.settle(y)
        self.assertEqual(big, [(a, 0.0, -1)])

    def test_a_real_crossing_stops_by_name(self):
        c = compiled(Model().cell("d.x", mean=2.0).mech("  - {target: d.x, role: signed_rate, weight: -1.0}\n",
                                                        ["d.x"]))
        y, present = start(c, {"d.x": 2.0})
        r = isens.run(c, y, present, 0.0, 10.0, rtol=1e-6, atol=1e-8)
        crossing = [p for p in r.stopped if p.message.startswith("约在 t = ")]
        self.assertEqual(len(crossing), 1, r.stopped)
        self.assertEqual(crossing[0].where, "d.x")
        self.assertAlmostEqual(float(crossing[0].message.split("t = ")[1].split(" h")[0]), 2.0, places=5)


class NonFiniteJacobian(unittest.TestCase):
    """run8 1: a J with non-finite entries (here one state entry made nan for 3 <= t <= 4, f untouched; no medical
    content).  Before: the walk with sensitivities took the last finite J for S' = J S + F_p as well and went
    through with S silently wrong.  Now it stops by name and counts; the values-only walk still steers its W with the
    last finite J (a W-method takes any matrix there) and counts that."""

    def walk(self, sens):
        from unittest import mock
        from v8.jacobian import AnalyticJacobian
        orig = AnalyticJacobian.entries

        def entries(jac, t, y):
            rows, cols, vals = orig(jac, t, y)
            if 3.0 <= t <= 4.0:
                vals = vals.copy()
                vals[np.flatnonzero(cols < jac.n)[0]] = np.nan
            return rows, cols, vals

        c = flux_model()
        y, present = fake_start(c)
        S0 = np.random.default_rng(0).normal(size=(c.n, 2))
        S0[~present] = 0.0
        with mock.patch.object(AnalyticJacobian, "entries", entries):
            return isens.run(c, y, present, 0.0, 10.0, inputs0=DOSE, S0=S0, t_out=[5.0, 10.0], sens=sens, **FD)

    def test_no_stand_in_in_the_sensitivities(self):
        r = self.walk(True)
        self.assertEqual(len(r.stopped), 1, r.stopped)
        self.assertTrue(isens.JACOBIAN_NONFINITE in r.stopped[0].message or isens.SENS_NONFINITE in r.stopped[0].message,
                        r.stopped[0].message)
        self.assertGreater(r.stats["jacobian_nonfinite"], 0)
        self.assertEqual(r.stats["stale_jacobian"], 0)
        self.assertLess(r.t_end, 4.0)
        self.assertTrue(np.all(np.isfinite(r.S)))

    def test_values_only_walk_steers_with_the_last_finite_one(self):
        r = self.walk(False)
        self.assertEqual(r.stopped, [])
        self.assertGreater(r.stats["stale_jacobian"], 0)
        self.assertEqual(r.stats["jacobian_nonfinite"], 0)


class SameBytes(unittest.TestCase):
    def test_twice_and_under_every_hash_seed(self):
        digests = {run_digest() for _ in range(2)}
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO), str(REPO / "tests" / "v8")]))
        code = "import test_integrate_sens as t; print(t.run_digest())"
        for seed in range(12):
            out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=dict(env, PYTHONHASHSEED=str(seed)),
                                 capture_output=True, text=True, check=True)
            digests.add(out.stdout.strip())
        self.assertEqual(len(digests), 1, digests)


def run_digest() -> str:
    c = flux_model()
    y, present = fake_start(c)
    S0 = np.zeros((c.n, 1))
    S0[c.index()["c.a"], 0] = 1.0
    r = isens.run(c, y, present, 0.0, 4.0, inputs0=DOSE, onsets=(onset(1.0, 0.2),), S0=S0, t_out=[2.0, 4.0],
                  rtol=1e-5, atol=1e-7)
    assert r.stopped == [], r.stopped
    h = hashlib.sha256(c.digest().encode())
    h.update(r.y.tobytes() + r.S.tobytes() + repr(r.switches).encode() + repr(sorted(r.stats.items())).encode())
    return h.hexdigest()


if __name__ == "__main__":
    unittest.main()
