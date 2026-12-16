"""Per-cell ODE absolute tolerances from the 20-year deterministic start (写法约定 t6k 2.4, lines 302-303)."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model
from v8 import s12_base, s12_tol


def small_model():
    m = (Model()
         .cell("d.log_pos", scale="log", category="load", mean=2.3)
         .cell("d.log_zero", scale="log", category="load", mean=0.0)
         .cell("d.log_abs", scale="log", category="load", absent=True)
         .cell("d.cap_zero", scale="log_capacity", category="capacity", mean=0.0)
         .cell("d.cap_neg", scale="log_capacity", category="capacity", mean=-0.4)
         .cell("d.lin_nz", scale="linear", category="concentration", mean=14.0)
         .cell("d.frac_nz", scale="linear", category="fraction", mean=0.25)
         .cell("d.sig_neg", scale="signed", category="balance", mean=-3.5)
         .cell("d.sig_pos", scale="signed", category="temperature", mean=36.8)
         .cell("d.lin_abs", scale="linear", category="volume", absent=True)
         .cell("d.frac_zero", scale="linear", category="fraction", mean=0.0)
         .cell("d.sig_zero", scale="signed", category="balance", mean=0.0))
    loaded = m.load()
    assert not loaded.problems, [p.text() for p in loaded.problems]
    y, present, _, _, problems = s12_base.start_state(loaded.compiled, loaded.schema)
    assert not problems, problems
    return loaded.compiled, y, present


class Tolerances(unittest.TestCase):
    def test_four_cell_classes_and_absent_log_nan(self):
        c, y, present = small_model()
        idx = c.index()
        rtol, atol_zero = 2.0e-6, 4.0e-7              # distinct numbers so rtol * 1.0 != atol_zero
        got = s12_tol.atol(c, y, rtol, atol_zero)
        self.assertEqual(got.shape, (c.n,))
        want = {
            "d.log_pos": rtol * 1.0,
            "d.log_zero": rtol * 1.0,
            "d.log_abs": rtol * 1.0,
            "d.cap_zero": rtol * 1.0,
            "d.cap_neg": rtol * 1.0,
            "d.lin_nz": rtol * 14.0,
            "d.frac_nz": rtol * 0.25,
            "d.sig_neg": rtol * 3.5,
            "d.sig_pos": rtol * 36.8,
            "d.lin_abs": atol_zero,
            "d.frac_zero": atol_zero,
            "d.sig_zero": atol_zero,
        }
        for name, expected in want.items():
            with self.subTest(cell=name):
                self.assertEqual(got[idx[name]], expected)
        y_with_nan = np.where(present, y, np.nan)
        np.testing.assert_array_equal(s12_tol.atol(c, y_with_nan, rtol, atol_zero), got)

    def test_two_rtol_tiers_scale_proportionally_and_keep_zero_cells_fixed(self):
        c, y, _ = small_model()
        idx = c.index()
        rtol_chronic, rtol_acute, atol_zero = 1.0e-6, 1.5e-5, 3.0e-7
        ratio = rtol_acute / rtol_chronic
        a_chronic = s12_tol.atol(c, y, rtol_chronic, atol_zero)
        a_acute = s12_tol.atol(c, y, rtol_acute, atol_zero)
        zero_cells = {"d.lin_abs", "d.frac_zero", "d.sig_zero"}
        for name, i in idx.items():
            with self.subTest(cell=name):
                if name in zero_cells:
                    self.assertEqual(a_chronic[i], atol_zero)
                    self.assertEqual(a_acute[i], atol_zero)
                else:
                    self.assertAlmostEqual(a_acute[i], ratio * a_chronic[i], places=20)

    def test_rejects_bad_arguments(self):
        c, y, _ = small_model()
        idx = c.index()
        for bad in (0.0, -1e-6, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                s12_tol.atol(c, y, bad, 1e-6)
            with self.assertRaises(ValueError):
                s12_tol.atol(c, y, 1e-6, bad)
        with self.assertRaises(ValueError):
            s12_tol.atol(c, y[:-1], 1e-6, 1e-6)
        with self.assertRaises(ValueError):
            s12_tol.atol(c, y[None, :], 1e-6, 1e-6)
        bad_y = y.copy()
        bad_y[idx["d.lin_nz"]] = np.nan
        with self.assertRaises(ValueError):
            s12_tol.atol(c, bad_y, 1e-6, 1e-6)


if __name__ == "__main__":
    unittest.main()
