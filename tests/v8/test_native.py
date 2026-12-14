"""native.py / native_kernel.py: the machine-code right-hand side and Jacobian entries against the Python ones
(fixture systems, no medical content).  Skipped where numba is not installed; the switch is off by default."""
from __future__ import annotations

import importlib.util
import unittest

import numpy as np

import _algebra_model as fx
import test_jacobian as tj
from v8 import absent, native
from v8.jacobian import AnalyticJacobian
from v8.rhs import Inputs, Rhs

HAS_NUMBA = importlib.util.find_spec("numba") is not None
ARRAYS = ("part_in", "factor_in", "part_absent", "factor_absent", "factor", "product", "tau", "base", "target",
          "flux", "flux_off", "contribution", "dy")


class SwitchOff(unittest.TestCase):
    def test_off_means_python(self):
        keep = native.ON
        native.ON = False
        try:
            c = tj.flux_model()
            self.assertIsNone(native.attach(c))
            self.assertIsNone(Rhs(c).native)
            self.assertIsNone(AnalyticJacobian(c, Rhs(c)).native)
        finally:
            native.ON = keep


@unittest.skipUnless(HAS_NUMBA, "numba not installed")
class AgainstPython(unittest.TestCase):
    def setUp(self):
        self.keep = native.ON
        native.ON = True

    def tearDown(self):
        native.ON = self.keep

    def check(self, c, points):
        plan = native.attach(c)
        self.assertIsNotNone(plan)
        rhs = Rhs(c)
        jac = AnalyticJacobian(c, rhs)
        for t, y, inputs, present in points:
            rhs.present, rhs.inputs = present.copy(), inputs
            want, want_e = rhs.compute(t, y), AnalyticJacobian.compute_entries(_python(jac), t, y)
            got, got_e = plan.compute(rhs, t, y), plan.entries(jac, t, y)
            for name in ARRAYS:
                a, b = getattr(want, name), getattr(got, name)
                self.assertEqual(a.dtype, b.dtype, name)
                np.testing.assert_allclose(b, a, rtol=1e-13, atol=1e-15, err_msg=name)
            if want.algebra is not None:
                for name in ("v", "absent", "out_value", "out_rate"):
                    np.testing.assert_allclose(getattr(got.algebra, name), getattr(want.algebra, name), rtol=1e-13,
                                               atol=1e-15, err_msg=name)
            np.testing.assert_array_equal(got_e[0], want_e[0])
            np.testing.assert_array_equal(got_e[1], want_e[1])
            np.testing.assert_allclose(got_e[2], want_e[2], rtol=1e-12, atol=1e-15)
            rhs.memo.clear()
            rhs.evaluate(t, y)                       # kept with its machine-code evaluation: the Jacobian starts there
            self.assertIsNotNone(getattr(next(iter(rhs.memo.values())), "native", None))
            kept = plan.entries(jac, t, y)
            self.assertEqual([a.tobytes() for a in kept], [a.tobytes() for a in got_e])

    def test_add_row_z_gives_add_rows_bits(self):
        """add_row_z (only the unit entry or a derived row's entries that are not 0) against add_row (every column) on
        accumulators built from +0 by adds: rows holding -0, nan and inf, scales negative, inf and nan.  Arbitrary
        numbers, no medical content."""
        K = native.kernel()
        rng = np.random.default_rng(11)
        width, nd = 7, 3
        for trial in range(300):
            G = np.where(rng.random((nd, width)) < 0.5, 0.0, rng.normal(size=(nd, width)))
            G[rng.random((nd, width)) < 0.15] = -0.0
            G[rng.random((nd, width)) < 0.05] = rng.choice([np.nan, np.inf, -np.inf])
            gdone = np.ones(nd, dtype=np.int64)
            nzc, nzn = np.empty((nd, width), dtype=np.int64), np.zeros(nd, dtype=np.int64)
            for d in range(nd):
                K.mark_nz(G, d, nzc, nzn, width)
            a, b = np.zeros(width), np.zeros(width)
            for _ in range(6):
                slot = int(rng.integers(0, width + nd))
                scale = float(rng.choice([rng.normal(), -abs(rng.normal()), 0.0, -0.0, np.inf, -np.inf, np.nan],
                                         p=[0.4, 0.3, 0.1, 0.05, 0.05, 0.05, 0.05]))
                with np.errstate(all="ignore"):
                    K.add_row(a, slot, scale, G, gdone, width)
                    K.add_row_z(b, slot, scale, G, gdone, width, nzc, nzn)
                self.assertEqual(a.tobytes(), b.tobytes(), (trial, slot, scale))

    def test_fluxes_with_an_absent_cell_and_inputs_with_slopes(self):
        c = tj.flux_model()
        rng = np.random.default_rng(3)
        pts = []
        for k in range(6):
            y = np.zeros(c.n)
            for name, (lo, hi) in tj.RANGES.items():
                y[c.cells.index(name)] = rng.uniform(lo, hi)
            present = np.ones(c.n, dtype=bool)
            if k % 2:
                present[c.cells.index("c.z")] = False
            else:
                y[c.cells.index("c.z")] = rng.uniform(-1.0, 1.0)
            pts.append((float(rng.uniform(0, 30)), y, Inputs(np.array([0.8]), np.array([0.02]), 4.0), present))
        self.check(c, pts)

    def test_formulas_products_blocks_and_their_inputs(self):
        for c in (tj.compiled_algebra(), tj.inputs_model()):
            y0, present, found = absent.initial_state(c, fx.START)
            self.assertEqual(found, [])
            rng = np.random.default_rng(4)
            ni = len(c.inputs)
            pts = [(float(rng.uniform(0, 30)), y0 + rng.uniform(-0.1, 0.1, c.n),
                    Inputs(rng.uniform(0.2, 0.9, ni), rng.uniform(-0.01, 0.01, ni), 1.0), present) for _ in range(6)]
            self.check(c, pts)

    def test_the_guard_precheck_is_quiet_only_where_guard_check_finds_nothing(self):
        """native.Guard.quiet against guard.check run in Python, on points that are fine and points that break cells,
        curves' domains and fluxes (wide random values, some not finite, cells absent)."""
        from v8 import guard
        rng = np.random.default_rng(5)
        seen = {True: 0, False: 0}
        for c in (tj.flux_model(), tj.compiled_algebra(), tj.inputs_model()):
            g = native.guard(c)
            self.assertIsNotNone(g)
            y0, present0, _ = absent.initial_state(c, fx.START) if c.algebra is not None else \
                (np.zeros(c.n), np.ones(c.n, dtype=bool), [])
            rhs = Rhs(c)
            for k in range(300):
                wide = k % 3 == 0
                y = y0 + (rng.uniform(-3.0, 3.0, c.n) if wide else rng.uniform(0.0, 0.5, c.n))
                if k % 17 == 0:
                    y[rng.integers(0, c.n)] = np.nan
                present = present0.copy()
                if k % 4 == 1:
                    present[rng.integers(0, c.n)] = False
                ni = len(c.inputs)
                rhs.present, rhs.inputs = present, Inputs(rng.uniform(-0.5, 0.9, ni), rng.uniform(-0.01, 0.01, ni), 1.0)
                with np.errstate(all="ignore"):
                    ev = rhs.compute(float(k), y)
                    native.ON = False
                    try:
                        want = guard.check(c, ev, y, present)
                    finally:
                        native.ON = True
                    quiet = g.quiet(ev, y, present)
                self.assertEqual(quiet, not want, (k, [p.message for p in want]))
                seen[quiet] += 1
        self.assertGreater(seen[True], 50)
        self.assertGreater(seen[False], 50)

    def test_a_stop_is_named_by_the_python_evaluation(self):
        """A curve of the algebra read outside its domain: the machine code hands the point back, and the Eval (with
        its bad_curves) and the entries are the Python ones."""
        c = tj.compiled_algebra()
        y0, present, _ = absent.initial_state(c, fx.START)
        y = y0.copy()
        y[c.cells.index("a.x")] = -1.0           # hill reads a.x < 0
        rhs = Rhs(c)
        rhs.present = present
        jac = AnalyticJacobian(c, rhs)
        plan = native.attach(c)
        got = plan.compute(rhs, 0.0, y)
        want = rhs.compute(0.0, y)
        self.assertTrue(want.algebra.bad_curves)
        self.assertEqual(got.algebra.bad_curves, want.algebra.bad_curves)
        self.assertIsNone(plan.entries(jac, 0.0, y))
        for name in ARRAYS:
            np.testing.assert_array_equal(getattr(got, name), getattr(want, name))

    def test_the_walk_with_the_switch_on_lands_where_python_does(self):
        from v8 import integrate
        c = tj.compiled_algebra()
        y0, present, _ = absent.initial_state(c, fx.START)
        out = {}
        for on in (False, True):
            native.ON = on
            r = integrate.run(c, y0, present, 0.0, 48.0, jacobian="analytic")
            out[on] = r
        self.assertTrue(native.attach(c) is not None)
        np.testing.assert_allclose(out[True].y_end, out[False].y_end, rtol=1e-9, atol=1e-12)


@unittest.skipUnless(HAS_NUMBA, "numba not installed")
class SparseProducts(unittest.TestCase):
    def test_the_walks_products_give_scipys_bits(self):
        """integrate_sens.times and native_lu.csc_mv_cols / csc_mv1 against scipy's J @ S, J[:, cols] @ X[cols] and
        J @ x, byte for byte, with repeated rows, explicit zeros, nan and inf.  Arbitrary numbers, no medical content."""
        import scipy.sparse as sp
        from v8 import integrate_sens as isens, native_lu
        keep = native.ON
        native.ON = True
        try:
            rng = np.random.default_rng(5)
            for trial in range(60):
                n, k, m = int(rng.integers(1, 30)), int(rng.integers(1, 12)), int(rng.integers(1, 5))
                J = sp.random(n, k, density=float(rng.uniform(0.05, 0.6)), random_state=rng, format="csc")
                J.data[rng.random(len(J.data)) < 0.1] = 0.0
                J.data[rng.random(len(J.data)) < 0.03] = rng.choice([np.nan, np.inf, -np.inf])
                X = rng.normal(size=(k, m))
                X[rng.random((k, m)) < 0.1] = -0.0
                cols = np.flatnonzero(rng.random(k) < 0.5).astype(np.int64)
                with np.errstate(all="ignore"):
                    if n == k:
                        self.assertEqual(isens.times(J, X).tobytes(), (J @ X).tobytes())
                    self.assertEqual(native_lu.csc_mv(n, J.indptr, J.indices, J.data, X).tobytes(), (J @ X).tobytes())
                    got = native_lu.csc_mv_cols(n, J.indptr, J.indices, J.data, cols, X)
                    self.assertEqual(got.tobytes(), np.asarray(J[:, cols.tolist()] @ X[cols]).tobytes())
                    x = np.ascontiguousarray(X[:, 0])
                    self.assertEqual(native_lu.csc_mv1(n, J.indptr, J.indices, J.data, x).tobytes(),
                                     np.asarray(J @ x).ravel().tobytes())
        finally:
            native.ON = keep


def _python(jac):
    """A view of ``jac`` whose entries are computed in Python (its rhs, too)."""
    clone = AnalyticJacobian.__new__(AnalyticJacobian)
    clone.__dict__.update(jac.__dict__)
    clone.native = None
    rhs = Rhs.__new__(Rhs)
    rhs.__dict__.update(jac.rhs.__dict__)
    rhs.native, rhs.memo = None, {}
    clone.rhs = rhs
    return clone


if __name__ == "__main__":
    unittest.main()
