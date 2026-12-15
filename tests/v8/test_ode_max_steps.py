"""s12 card 2: the step count and limit of one ODE walk, and the walk that takes no stand-in Jacobian (写法约定 t6j 2.4
「单次 ODE 前推的确定性步数上限」, 第 4 节 derived, 12.2 第 4 条; q11 R9 = 甲, R6, 补 1; run8 1).

Both walks (integrate_sens's ode23s, integrate's scipy BDF) count every adaptive step tried, accepted and rejected;
``max_steps`` (None: no limit) comes from the caller, and at the limit the walk stops by name (ODE_MAX_STEPS) with
where (s_fail), the step size, the counts, the stiffest cell and the trajectory up to s_fail; every other stop gives
the same record (``halt``).  ``own_jacobian=True``: no walk takes the last finite J for a non-finite one.  With
neither (the old path) every walk is byte for byte what it was: digests taken on the tree before this card (065ac14).
Given small systems only (a 4-cell linear system, the flux model of test_jacobian), no patient."""
from __future__ import annotations

import hashlib
import inspect
import os
import unittest
from unittest import mock

import numpy as np

from test_integrate import compiled, linear_system, start
from test_integrate_sens import DOSE, FD, fake_start
from test_jacobian import flux_model
from _model import Model
from v8 import integrate, integrate_sens as isens
from v8.integrate import Change

LOOSE = dict(rtol=1e-5, atol=1e-6)
NATIVE = os.environ.get("VESMED_V8_NATIVE", "0") == "1"


def lin():
    a, m = linear_system()
    c = compiled(m)
    y, p = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
    return a, c, y, p


def flux():
    c = flux_model()
    y, p = fake_start(c)
    return c, y, p


def nan_j(when):
    """AnalyticJacobian.entries with its first state entry made nan where ``when(t)`` (f untouched; run8's device)."""
    from v8.jacobian import AnalyticJacobian
    orig = AnalyticJacobian.entries

    def entries(jac, t, y):
        rows, cols, vals = orig(jac, t, y)
        if when(t):
            vals = vals.copy()
            vals[np.flatnonzero(cols < jac.n)[0]] = np.nan
        return rows, cols, vals
    return mock.patch.object(AnalyticJacobian, "entries", entries)


OLD_STATS = {"isens": ("steps", "rejected", "nfev", "njev", "linear_columns", "gmres_iterations", "gmres_not_converged",
                       "event_cuts", "stale_jacobian", "jacobian_nonfinite", "sens_nonfinite"),
             "bdf": ("steps", "rejected", "solver_starts", "nfev", "njev", "nlu", "linear_solves", "gmres_not_converged",
                     "nonfinite_newton_matrix", "step_errors", "linear_columns", "singular_newton_matrix",
                     "stale_jacobian")}


def digest(r, kind: str) -> str:
    """The walk's numbers as before this card: outputs, end, stops' words, the stats it had then."""
    h = hashlib.sha256()
    for a in (r.t, r.y, getattr(r, "S", np.zeros(0)), np.asarray(r.t_end), r.y_end, r.present_end):
        h.update(np.ascontiguousarray(a).tobytes())
    h.update(repr([p.text() for p in r.stopped]).encode("utf-8"))
    h.update(repr([(k, r.stats.get(k)) for k in OLD_STATS[kind]]).encode("utf-8"))
    return h.hexdigest()[:16]


def old_walks(**new):
    """The walks the digests were taken on; ``new``: the new keywords, passed as their old-path values."""
    _, c, y, p = lin()
    out = {"isens_lin": (isens.run(c, y, p, 0.0, 10.0, sens=False, steps=True, **LOOSE, **new), "isens"),
           "bdf_lin": (integrate.run(c, y, p, 0.0, 10.0, t_out=np.linspace(0, 10, 41), jacobian="analytic", **LOOSE,
                                     **new), "bdf")}
    c, y, p = flux()
    S0 = np.random.default_rng(0).normal(size=(c.n, 2))
    S0[~p] = 0.0
    out["isens_flux"] = (isens.run(c, y, p, 0.0, 10.0, inputs0=DOSE, S0=S0, t_out=[5.0, 10.0], **FD, **new), "isens")
    out["bdf_flux"] = (integrate.run(c, y, p, 0.0, 10.0, inputs0=DOSE, t_out=[2.0, 5.0, 10.0], jacobian="analytic",
                                     **FD, **new), "bdf")
    with nan_j(lambda t: 3.0 <= t <= 4.0):
        out["isens_stand_in"] = (isens.run(c, y, p, 0.0, 10.0, inputs0=DOSE, t_out=[5.0, 10.0], sens=False, **FD, **new),
                                 "isens")
    with nan_j(lambda t: t >= 3.0):
        out["bdf_stand_in"] = (integrate.run(c, y, p, 0.0, 10.0, inputs0=DOSE, changes=(Change(5.0, inputs=DOSE),),
                                             t_out=[2.0, 5.0, 10.0], jacobian="analytic", **FD, **new), "bdf")
    return out


# Taken on 065ac14 (before this card).  The flux model's walks differ at rounding with the machine-code right-hand
# side (VESMED_V8_NATIVE=1), so one table per setting.
BEFORE = {"isens_lin": "f4041056997acfcc", "bdf_lin": "72ace93774d59ce1"} | (
    {"isens_flux": "17d655e280560019", "bdf_flux": "f084691ffc5700d4", "isens_stand_in": "d3319de38ec12572",
     "bdf_stand_in": "a3ac7345e2fb0535"} if NATIVE else
    {"isens_flux": "4bf0064d7f4a8ea8", "bdf_flux": "fffdc2814719ec26", "isens_stand_in": "8f8769142737082d",
     "bdf_stand_in": "289db2cf36ec26f8"})


class OldPathUnchanged(unittest.TestCase):
    def test_no_limit_and_stand_in_as_before(self):
        for name, (r, kind) in old_walks(max_steps=None, own_jacobian=False).items():
            with self.subTest(walk=name):
                self.assertEqual(digest(r, kind), BEFORE[name])
                self.assertIsNone(r.halt) if not r.stopped else self.assertIsNotNone(r.halt)

    def test_without_the_keywords_as_before(self):
        for name, (r, kind) in old_walks().items():
            with self.subTest(walk=name):
                self.assertEqual(digest(r, kind), BEFORE[name])


class SensLimit(unittest.TestCase):
    """integrate_sens: accepted + rejected counted, a limit stops by name at exactly the limit."""

    def unlimited(self, sens=False):
        _, c, y, p = lin()
        kw = dict(S0=np.eye(4)[:, :2]) if sens else {}
        return c, y, p, isens.run(c, y, p, 0.0, 10.0, sens=sens, steps=True, **LOOSE, **kw), kw

    def test_stops_at_the_limit_with_its_rejections(self):
        from v8 import ode_halt
        for sens in (False, True):
            c, y, p, full, kw = self.unlimited(sens)
            total = full.stats["steps"] + full.stats["rejected"]
            self.assertEqual(full.stopped, [])
            self.assertGreater(full.stats["rejected"], 0)
            for limit in (1, 7, total - 1):
                with self.subTest(sens=sens, limit=limit):
                    r = isens.run(c, y, p, 0.0, 10.0, sens=sens, steps=True, max_steps=limit, **LOOSE, **kw)
                    h = r.halt
                    self.assertEqual(h.kind, ode_halt.ODE_MAX_STEPS)
                    self.assertEqual(r.stats["steps"] + r.stats["rejected"], limit)
                    self.assertEqual((h.accepted, h.rejected, h.limit), (r.stats["steps"], r.stats["rejected"], limit))
                    self.assertEqual(h.t, r.t_end)
                    self.assertEqual(r.t[-1], h.t)
                    self.assertTrue(np.isfinite(h.h) and h.h > 0)
                    n = len(r.t)                    # the trajectory up to s_fail: the unlimited walk's, byte for byte
                    self.assertTrue(np.array_equal(r.t, full.t[:n]))
                    self.assertTrue(np.array_equal(r.y, full.y[:n], equal_nan=True))
                    self.assertTrue(np.array_equal(r.S, full.S[:n]))
                    self.assertTrue(np.array_equal(r.y_end, full.y[n - 1], equal_nan=True))
                    self.assertEqual(len(r.stopped), 1)
                    self.assertIn("ODE_MAX_STEPS", r.stopped[0].message)
                    self.assertIn(f"{limit}", r.stopped[0].message)
                    if limit == total - 1:
                        self.assertEqual(r.stats["rejected"], full.stats["rejected"])
            r = isens.run(c, y, p, 0.0, 10.0, sens=sens, steps=True, max_steps=total, **LOOSE, **kw)
            self.assertEqual(r.stopped, [])        # exactly the steps it needs: it arrives
            self.assertIsNone(r.halt)

    def test_the_stiffest_cell_and_its_writers(self):
        a, c, y, p = lin()
        r = isens.run(c, y, p, 0.0, 10.0, sens=False, max_steps=9, **LOOSE)
        s = r.halt.stiffest
        self.assertEqual(s.cell, "d.s1")              # |J_ii| largest: -30 on the diagonal of the given matrix
        self.assertEqual(s.diagonal, -30.0)
        self.assertEqual(len(s.writers), int(np.count_nonzero(a[1])))
        self.assertTrue(all(":" in w for w in s.writers), s.writers)
        self.assertEqual(r.stopped[0].where, "d.s1")

    def test_counted_across_breakpoints_and_an_onset(self):
        """One walk = from its start to its end: changes and onsets do not start the count again."""
        from test_integrate_sens import onset
        c, y, p = flux()
        kw = dict(inputs0=DOSE, changes=(Change(1.5, inputs={"bg.dose": 1.3}),), onsets=(onset(3.0, 0.2),),
                  t_out=[2.0, 7.0], **FD)
        full = isens.run(c, y, p, 0.0, 7.0, **kw)
        total = full.stats["steps"] + full.stats["rejected"]
        self.assertEqual(full.stopped, [])
        r = isens.run(c, y, p, 0.0, 7.0, max_steps=total - 1, **kw)
        self.assertEqual(r.halt.kind, "ODE_MAX_STEPS")
        self.assertGreater(r.halt.t, 3.0)
        r = isens.run(c, y, p, 0.0, 7.0, max_steps=total, **kw)
        self.assertEqual(r.stopped, [])

    def test_with_checkpoints_the_same(self):
        from v8 import walk_ckpt
        c, y, p = flux()
        kw = dict(inputs0=DOSE, t_out=[2.0, 7.0], sens=False, **FD)
        ref = isens.run(c, y, p, 0.0, 7.0, max_steps=40, **kw)
        cache = walk_ckpt.Cache()
        isens.run(c, y, p, 0.0, 7.0, ckpt=cache, **kw)                       # a history without a limit
        isens.run(c, y, p, 0.0, 7.0, max_steps=40, ckpt=cache, **kw)
        r = isens.run(c, y, p, 0.0, 7.0, max_steps=40, ckpt=cache, **kw)     # resumed from the limited one's
        for got in (r,):
            self.assertEqual((got.halt.t, got.halt.accepted, got.halt.rejected), (ref.halt.t, ref.halt.accepted,
                                                                                 ref.halt.rejected))
            self.assertTrue(np.array_equal(got.y_end, ref.y_end, equal_nan=True))


class SensOtherStops(unittest.TestCase):
    """The stops that were there already give the same record (kind, s_fail, h, counts)."""

    def test_a_real_crossing(self):
        c = compiled(Model().cell("d.x", mean=2.0).mech("  - {target: d.x, role: signed_rate, weight: -1.0}\n",
                                                        ["d.x"]))
        y, present = start(c, {"d.x": 2.0})
        r = isens.run(c, y, present, 0.0, 10.0, rtol=1e-6, atol=1e-8, t_out=[0.5, 1.0, 1.5])
        self.assertEqual(r.halt.kind, "STATE_OUT_OF_DOMAIN")
        self.assertLess(r.halt.t, 2.0)
        self.assertEqual((r.halt.accepted, r.halt.rejected, r.halt.limit), (r.stats["steps"], r.stats["rejected"], None))
        self.assertLessEqual(r.t[-1], r.halt.t)

    def test_a_non_finite_jacobian_with_sensitivities(self):
        c, y, p = flux()
        S0 = np.random.default_rng(0).normal(size=(c.n, 2))
        S0[~p] = 0.0
        with nan_j(lambda t: 3.0 <= t <= 4.0):
            r = isens.run(c, y, p, 0.0, 10.0, inputs0=DOSE, S0=S0, t_out=[5.0, 10.0], **FD)
        self.assertIn(r.halt.kind, ("JACOBIAN_NONFINITE", "SENS_NONFINITE"))
        self.assertEqual(r.halt.t, r.t_end)


class BdfLimit(unittest.TestCase):
    """integrate (scipy's BDF): the steps scipy rejects inside one step() are counted in the Solver."""

    def test_scipy_reads_newton_tol_once_per_newton_solve(self):
        """What the count rests on: in BDF._step_impl, ``self.newton_tol`` is read only as the argument of
        solve_bdf_system, and ``self.jac(`` is called only to refresh J after a solve that did not converge."""
        from scipy.integrate._ivp import bdf
        src = inspect.getsource(bdf.BDF._step_impl)
        self.assertEqual(src.count("self.newton_tol"), 1)
        self.assertEqual(src.count("solve_bdf_system("), 1)
        call = src[src.index("solve_bdf_system("):]
        self.assertIn("self.newton_tol", call[:call.index(")")])
        self.assertEqual(src.count("self.jac("), 1)

    def test_rejections_counted_against_the_solves_scipy_makes(self):
        from scipy.integrate._ivp import bdf
        _, c, y, p = lin()
        calls, orig = [], bdf.solve_bdf_system

        def spy(*a, **k):
            out = orig(*a, **k)
            calls.append(out[0])
            return out
        with mock.patch.object(bdf, "solve_bdf_system", spy):
            r = integrate.run(c, y, p, 0.0, 10.0, jacobian="analytic", **LOOSE)
        refreshed = r.stats["njev"] - r.stats["solver_starts"]
        self.assertGreater(r.stats["bdf_rejected"], 0)
        self.assertEqual(r.stats["steps"] + r.stats["rejected"] + r.stats["bdf_rejected"], len(calls) - refreshed)

    def test_stops_at_the_limit(self):
        from v8 import ode_halt
        _, c, y, p = lin()
        outs = np.linspace(0, 10, 201)
        full = integrate.run(c, y, p, 0.0, 10.0, t_out=outs, jacobian="analytic", **LOOSE)
        total = full.stats["steps"] + full.stats["rejected"] + full.stats["bdf_rejected"]
        self.assertEqual(full.stopped, [])
        for limit in (1, 5, total - 1):
            with self.subTest(limit=limit):
                r = integrate.run(c, y, p, 0.0, 10.0, t_out=outs, jacobian="analytic", max_steps=limit,
                                  steps_before=(0, 0), **LOOSE)
                h = r.halt
                self.assertEqual(h.kind, ode_halt.ODE_MAX_STEPS)
                self.assertEqual(r.stats["steps"] + r.stats["rejected"] + r.stats["bdf_rejected"], limit)
                self.assertEqual((h.accepted, h.rejected), (r.stats["steps"], r.stats["rejected"] + r.stats["bdf_rejected"]))
                self.assertEqual(h.t, r.t_end)
                n = len(r.t)
                self.assertTrue(np.all(r.t <= h.t))
                self.assertTrue(np.array_equal(r.t, full.t[:n]))
                self.assertTrue(np.array_equal(r.y, full.y[:n], equal_nan=True))
                self.assertEqual(h.stiffest.cell, "d.s1")
                self.assertIn("ODE_MAX_STEPS", r.stopped[0].message)
                if limit == total - 1:
                    self.assertEqual(r.stats["bdf_rejected"], full.stats["bdf_rejected"])
        r = integrate.run(c, y, p, 0.0, 10.0, t_out=outs, jacobian="analytic", max_steps=total,
                          steps_before=(0, 0), **LOOSE)
        self.assertEqual(r.stopped, [])

    def test_a_real_crossing(self):
        c = compiled(Model().cell("d.x", mean=2.0).mech("  - {target: d.x, role: signed_rate, weight: -1.0}\n",
                                                        ["d.x"]))
        y, present = start(c, {"d.x": 2.0})
        r = integrate.run(c, y, present, 0.0, 10.0, rtol=1e-6, atol=1e-8, jacobian="analytic")
        self.assertEqual(r.halt.kind, "STATE_OUT_OF_DOMAIN")
        self.assertLess(r.halt.t, 2.0)


class OwnJacobian(unittest.TestCase):
    """The switch of 第 4 节 derived: a walk without sensitivities takes no stand-in either; a non-finite J rejects the
    step and shrinks it, at the bottom the walk stops by name, counted."""

    def test_values_only_ode23s(self):
        c, y, p = flux()
        with nan_j(lambda t: 3.0 <= t <= 4.0):
            r = isens.run(c, y, p, 0.0, 10.0, inputs0=DOSE, t_out=[5.0, 10.0], sens=False, own_jacobian=True, **FD)
        self.assertEqual(r.halt.kind, "JACOBIAN_NONFINITE")
        self.assertIn(isens.JACOBIAN_NONFINITE, r.stopped[0].message)
        self.assertGreater(r.stats["jacobian_nonfinite"], 0)
        self.assertEqual(r.stats["stale_jacobian"], 0)
        self.assertLess(r.t_end, 4.0)
        self.assertGreaterEqual(r.t_end, 3.0 - 1e-9)

    def test_bdf(self):
        c, y, p = flux()
        with nan_j(lambda t: t >= 3.0):
            r = integrate.run(c, y, p, 0.0, 10.0, inputs0=DOSE, changes=(Change(5.0, inputs=DOSE),),
                              t_out=[2.0, 5.0, 10.0], jacobian="analytic", own_jacobian=True, **FD)
        self.assertEqual(r.halt.kind, "JACOBIAN_NONFINITE")
        self.assertIn("JACOBIAN_NONFINITE", r.stopped[0].message)
        self.assertGreater(r.stats["jacobian_nonfinite"], 0)
        self.assertEqual(r.stats["stale_jacobian"], 0)
        self.assertLessEqual(r.t_end, 5.0)

    def test_off_takes_the_stand_in_as_before(self):
        c, y, p = flux()
        with nan_j(lambda t: t >= 3.0):
            r = integrate.run(c, y, p, 0.0, 10.0, inputs0=DOSE, changes=(Change(5.0, inputs=DOSE),),
                              t_out=[2.0, 5.0, 10.0], jacobian="analytic", **FD)
        self.assertEqual(r.stopped, [])
        self.assertGreater(r.stats["stale_jacobian"], 0)
        self.assertEqual(r.stats["jacobian_nonfinite"], 0)



class BdfWholeWalk(unittest.TestCase):
    """工头裁定 2（s12 卡 2 NEED_FOREMAN 第 2 条，卡 2b 第一步）: one walk forward done in several ``integrate.run``
    calls takes the whole walk's limit and the steps its earlier runs used (``steps_before`` = (accepted, rejected),
    no default: with ``max_steps`` it must be given); the comparison and the counts the stop reports by name are the
    whole walk's, and ``stats`` hands back the running total for the caller to pass on as it is."""

    def halves(self, limit, mid=5.0):
        _, c, y, p = lin()
        a = integrate.run(c, y, p, 0.0, mid, jacobian="analytic", max_steps=limit, steps_before=(0, 0), **LOOSE)
        if a.halt is not None:
            return a, None
        b = integrate.run(c, a.y_end, a.present_end, mid, 10.0, jacobian="analytic", max_steps=limit,
                          steps_before=(a.stats["walk_accepted"], a.stats["walk_rejected"]), **LOOSE)
        return a, b

    def test_the_two_numbers_go_together(self):
        _, c, y, p = lin()
        with self.assertRaises(ValueError):
            integrate.run(c, y, p, 0.0, 1.0, jacobian="analytic", max_steps=10, **LOOSE)
        with self.assertRaises(ValueError):
            integrate.run(c, y, p, 0.0, 1.0, jacobian="analytic", steps_before=(0, 0), **LOOSE)

    def test_running_total_in_stats(self):
        a, b = self.halves(10 ** 6)
        own = lambda r: (r.stats["steps"], r.stats["rejected"] + r.stats["bdf_rejected"])   # noqa: E731
        self.assertEqual((a.stats["walk_accepted"], a.stats["walk_rejected"]), own(a))
        self.assertEqual((b.stats["walk_accepted"], b.stats["walk_rejected"]),
                         (own(a)[0] + own(b)[0], own(a)[1] + own(b)[1]))
        self.assertEqual(b.stopped, [])

    def test_no_running_total_without_a_limit(self):
        _, c, y, p = lin()
        r = integrate.run(c, y, p, 0.0, 10.0, jacobian="analytic", **LOOSE)
        self.assertNotIn("walk_accepted", r.stats)
        self.assertNotIn("walk_rejected", r.stats)

    def test_the_limit_is_the_whole_walks(self):
        from v8 import ode_halt
        a, b = self.halves(10 ** 6)
        used = a.stats["walk_accepted"] + a.stats["walk_rejected"]
        total = b.stats["walk_accepted"] + b.stats["walk_rejected"]
        self.assertGreater(total - used, 3)
        for limit in (used + 1, used + 3, total - 1):
            with self.subTest(limit=limit):
                a2, b2 = self.halves(limit)
                self.assertIsNone(a2.halt)
                h = b2.halt
                self.assertEqual(h.kind, ode_halt.ODE_MAX_STEPS)
                self.assertEqual(h.limit, limit)
                self.assertEqual(h.accepted + h.rejected, limit)
                self.assertEqual((h.accepted, h.rejected), (b2.stats["walk_accepted"], b2.stats["walk_rejected"]))
                self.assertEqual(h.accepted, a2.stats["steps"] + b2.stats["steps"])
                self.assertIn(f"上限 {limit}（接受 {h.accepted} + 拒绝 {h.rejected}）", b2.stopped[0].message)
        a3, b3 = self.halves(total)
        self.assertEqual(b3.stopped, [])

    def test_already_at_the_limit(self):
        from v8 import ode_halt
        _, c, y, p = lin()
        r = integrate.run(c, y, p, 0.0, 10.0, jacobian="analytic", max_steps=7, steps_before=(5, 2), **LOOSE)
        self.assertEqual(r.halt.kind, ode_halt.ODE_MAX_STEPS)
        self.assertEqual((r.halt.accepted, r.halt.rejected), (5, 2))
        self.assertEqual(r.stats["steps"] + r.stats["rejected"] + r.stats["bdf_rejected"], 0)
        self.assertEqual(r.halt.t, 0.0)


if __name__ == "__main__":
    unittest.main()
