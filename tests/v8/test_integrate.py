"""Walking forward, checked against closed-form solutions; stops by name; absent switching; same bytes twice."""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.linalg import expm

from _model import Model, problems
from v8 import absent, integrate
from v8.integrate import Change

TIGHT = dict(rtol=1e-10, atol=1e-12)
REPO = Path(__file__).resolve().parents[2]


def compiled(m: Model, inputs=None):
    loaded = m.load(inputs)
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def start(c, values):
    y, present, found = absent.initial_state(c, values)
    assert found == [], found
    return y, present


def linear_system():
    a = np.array([[-1.0, 0.5, 0.0, 0.0], [0.2, -30.0, 4.0, 0.0], [0.0, 1.0, -0.01, 0.3], [0.1, 0.0, -2.0, -0.5]])
    m = Model()
    for i in range(4):
        m.cell(f"d.s{i}", scale="signed", category="balance", mean=float(i + 1))
    rows = "".join(f"  - {{target: d.s{i}, role: signed_rate, source: d.s{j}, kernel: linear, weight: {float(a[i, j])!r}}}\n"
                   for i in range(4) for j in range(4) if a[i, j] != 0)
    return a, m.mech(rows, [f"d.s{i}" for i in range(4)])


class ClosedForm(unittest.TestCase):
    def test_linear_system_matches_the_matrix_exponential(self):
        a, m = linear_system()
        c = compiled(m)
        x0 = np.array([1.0, 2.0, 3.0, 4.0])
        y, present = start(c, {f"d.s{i}": x0[i] for i in range(4)})
        for solver in ("lu", "gmres"):
            r = integrate.run(c, y, present, 0.0, 10.0, t_out=[3.0, 10.0], solver=solver, **TIGHT)
            self.assertEqual(r.stopped, [])
            for k, t in enumerate((3.0, 10.0)):
                np.testing.assert_allclose(r.y[k], expm(a * t) @ x0, rtol=1e-7, atol=1e-9)

    def test_both_solvers_and_jacobians_are_choices(self):
        _, m = linear_system()
        c = compiled(m)
        self.assertIsInstance(integrate.Run(c, integrate.RTOL, integrate.ATOL, jacobian="analytic").jac,
                              integrate.AnalyticJacobian)
        self.assertIsInstance(integrate.Run(c, integrate.RTOL, integrate.ATOL).jac, integrate.GroupedDifference)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        r = integrate.run(c, y, present, 0.0, 10.0, solver="gmres", jacobian="analytic")
        self.assertGreater(r.stats["linear_solves"], 0)                      # counted only on the GMRES path
        self.assertEqual(integrate.run(c, y, present, 0.0, 10.0).stats["linear_solves"], 0)

    def test_group_walks_solve_newton_with_the_sensitivity_walks_lu(self):
        """One switch (integrate_sens.LINEAR) chooses the linear solver of both walks; the LU path is
        integrate_sens.Linear (diagonal pivots, every solve's residual checked): it agrees with GMRES and
        counts one factorization per Newton matrix."""
        from v8 import integrate_sens
        self.assertEqual(integrate.SOLVER, integrate_sens.LINEAR)
        a, m = linear_system()
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        lu = integrate.run(c, y, present, 0.0, 10.0, t_out=[10.0], solver="lu", jacobian="analytic")
        kr = integrate.run(c, y, present, 0.0, 10.0, t_out=[10.0], solver="gmres", jacobian="analytic")
        self.assertEqual((lu.stats["steps"], lu.stats["rejected"]), (kr.stats["steps"], kr.stats["rejected"]))
        np.testing.assert_allclose(lu.y, kr.y, rtol=1e-8)
        self.assertGreater(lu.stats["nlu"], 0)
        self.assertGreater(lu.stats["linear_columns"], 0)

    def test_lu_residual_above_the_gmres_line_stops_the_walk_by_name(self):
        """A Newton solve whose LU residual is above GMRES's line stops the walk there, by name; nothing else tried."""
        from v8 import integrate_sens
        a, m = linear_system()
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        full = integrate.run(c, y, present, 0.0, 10.0, t_out=[10.0], solver="lu", jacobian="analytic")
        calls = []

        def miss(B, X):
            calls.append(1)
            if len(calls) == 40:
                raise integrate_sens.LinearMiss(3e-7, 1)

        with mock.patch.object(integrate_sens.Linear, "residual", side_effect=miss):
            r = integrate.run(c, y, present, 0.0, 10.0, t_out=[10.0], solver="lu", jacobian="analytic")
        self.assertEqual(len(calls), 40)
        self.assertEqual(len(r.stopped), 1)
        self.assertIn("稀疏 LU", r.stopped[0].message)
        self.assertIn("不换解法", r.stopped[0].message)
        self.assertLess(r.t_end, 10.0)
        self.assertLess(r.stats["steps"], full.stats["steps"])
        self.assertEqual(r.stats["linear_solves"], 0)    # GMRES never ran

    def test_first_order_clearance_half_life(self):
        k = 0.35
        c = compiled(Model().cell("d.x", mean=8.0).cell("d.p", scale="log", category="concentration", mean=1.0)
                     .mech(f"  - {{target: d.x, role: clearance, source: d.x, kernel: linear, weight: {k!r}}}\n"
                           f"  - {{target: d.p, role: clearance, weight: {k!r}}}\n", ["d.x", "d.p"]))
        y, present = start(c, {"d.x": 8.0, "d.p": 1.0})
        half = math.log(2.0) / k
        r = integrate.run(c, y, present, 0.0, 4 * half, t_out=[half, 2 * half, 4 * half], **TIGHT)
        np.testing.assert_allclose(r.y[:, c.cells.index("d.x")], [4.0, 2.0, 0.5], rtol=1e-8)
        np.testing.assert_allclose(r.y[:, c.cells.index("d.p")], [1.0 - math.log(2.0), 1.0 - 2 * math.log(2.0),
                                                                  1.0 - 4 * math.log(2.0)], rtol=1e-9)

    def test_physical_production_on_a_log_cell(self):
        c = compiled(Model().cell("d.p", scale="log", category="concentration", mean=0.0)
                     .mech("  - {target: d.p, role: production, weight: 3.0, space: physical, rate_unit: per_year}\n",
                           ["d.p"]))
        y, present = start(c, {"d.p": math.log(2.0)})
        r = integrate.run(c, y, present, 0.0, 8766.0 * 5, t_out=[8766.0 * 5], **TIGHT)
        self.assertAlmostEqual(r.y[0, 0], math.log(2.0 + 3.0 * 5), places=8)   # C = C0 + P t, P per year

    def test_physical_equilibrium_on_a_log_cell(self):
        # 约定 2.1 第 4 条 (t3): u relaxes to ln(T_eq): u(t) = ln T + (u0 - ln T) e^(-t/tau).
        c = compiled(Model().cell("d.p", scale="log", category="concentration", mean=0.0)
                     .cell("d.q", scale="log_capacity", category="capacity", mean=0.0)
                     .mech("  - {target: d.p, role: target_equilibrium, base: 50.0, tau_h: 3.0, space: physical}\n"
                           "  - {target: d.q, role: target_equilibrium, base: 2.0, tau_h: 3.0, space: physical,\n"
                           "     add_terms: [{var: d.p, transform: exp, weight: 0.0}]}\n", ["d.p", "d.q"]))
        y, present = start(c, {"d.p": math.log(2.0), "d.q": 0.0})
        r = integrate.run(c, y, present, 0.0, 9.0, t_out=[1.0, 9.0], **TIGHT)
        for k, t in enumerate((1.0, 9.0)):
            want_p = math.log(50.0) + (math.log(2.0) - math.log(50.0)) * math.exp(-t / 3.0)
            want_q = math.log(2.0) * (1.0 - math.exp(-t / 3.0))
            self.assertAlmostEqual(r.y[k, c.cells.index("d.p")], want_p, places=8)
            self.assertAlmostEqual(r.y[k, c.cells.index("d.q")], want_q, places=8)

    def test_transfer_conserves(self):
        c = compiled(Model().cell("d.a", mean=5.0).cell("d.b", mean=0.0).mech(
            "  - {role: transfer, from: d.a, to: d.b, kernel: linear, weight: 0.4, stoichiometry: 2.5}\n",
            ["d.a", "d.b"]))
        y, present = start(c, {"d.a": 5.0, "d.b": 0.0})
        r = integrate.run(c, y, present, 0.0, 20.0, t_out=np.linspace(0.0, 20.0, 9), **TIGHT)
        np.testing.assert_allclose(r.y[:, 1] + 2.5 * r.y[:, 0], 12.5, rtol=1e-9)
        np.testing.assert_allclose(r.y[:, 0], 5.0 * np.exp(-0.4 * r.t), rtol=1e-7)

    def test_breakpoints_change_inputs(self):
        c = compiled(Model().cell("d.s", scale="signed", category="balance", mean=0.0).mech(
            "  - {target: d.s, role: signed_rate, source: bg.dose, kernel: linear, weight: 1.0}\n", ["d.s"]),
            ["bg.dose"])
        y, present = start(c, {"d.s": 0.0})
        r = integrate.run(c, y, present, 0.0, 10.0, inputs0={"bg.dose": 2.0},
                          changes=(Change(4.0, inputs={"bg.dose": (1.0, 0.5)}),), t_out=[4.0, 10.0], **TIGHT)
        self.assertAlmostEqual(r.y[0, 0], 8.0, places=8)                     # before the change at t = 4
        self.assertAlmostEqual(r.y[1, 0], 8.0 + 6.0 + 0.5 * 36.0 / 2, places=7)


class Stops(unittest.TestCase):
    def test_below_zero_stops_by_name(self):
        c = compiled(Model().cell("d.x", mean=2.0).mech("  - {target: d.x, role: signed_rate, weight: -1.0}\n",
                                                        ["d.x"]))
        y, present = start(c, {"d.x": 2.0})
        r = integrate.run(c, y, present, 0.0, 10.0)
        self.assertEqual(len(r.stopped), 3, r.stopped)   # last good time, crossing time, the state seen
        text = r.stopped[2].text()
        self.assertTrue(text.startswith("model/patient_schema/cells.yaml:3: d.x: t = "), text)
        self.assertIn("出了不为负的范围；往那边推它的通路：model/mechanisms/m.yaml:5 fluxes[0]（signed_rate，-1/h）", text)
        self.assertLess(r.y_end[0], 0.0)                                        # reported as it is, not clipped
        crossing = [p for p in r.stopped if p.message.startswith("约在 t = ")]
        self.assertEqual(len(crossing), 1)
        self.assertAlmostEqual(float(crossing[0].message.split("t = ")[1].split(" h")[0]), 2.0, places=6)

    def test_fraction_above_one_and_curve_domain(self):
        c = compiled(Model().cell("d.f", category="fraction", mean=0.5)
                     .mech("  - {target: d.f, role: signed_rate, weight: 0.1}\n", ["d.f"]))
        y, present = start(c, {"d.f": 0.5})
        r = integrate.run(c, y, present, 0.0, 100.0)
        self.assertIn("出了 0 到 1 的范围", r.stopped[2].message)
        self.assertEqual(r.stopped[1].message, "约在 t = 5 h 越过 1")
        c = compiled(Model().cell("d.s", scale="signed", category="balance", mean=1.0)
                     .cell("d.y", scale="signed", category="balance", mean=0.0)
                     .mech("  - {target: d.s, role: signed_rate, weight: -1.0}\n"
                           "  - {target: d.y, role: signed_rate, weight: 1.0, gates: [{var: d.s, transform: ln}]}\n",
                           ["d.s", "d.y"]))
        y, present = start(c, {"d.s": 1.0, "d.y": 0.0})
        r = integrate.run(c, y, present, 0.0, 5.0, t_out=[0.5])
        text = "\n".join(p.text() for p in r.stopped)
        # batch 23n: the stop names the flux whose ln reads outside its domain on the solver's trial direction,
        # the cell it reads, and what pushes that cell there
        self.assertIn("model/mechanisms/m.yaml:7: fluxes[1]: t = ", text)
        self.assertRegex(text, r"ln 要求 x \+ offset > 0，读到 -[0-9.e-]+（来自 d.s）")
        self.assertIn("往那边推它的通路：model/mechanisms/m.yaml:6 fluxes[0]（signed_rate，-1/h）", text)
        self.assertAlmostEqual(r.t_end, 1.0, places=6)                           # where ln(d.s) runs out
        self.assertEqual(r.t.tolist(), [0.5])                                    # outputs before the stop are kept

    def test_reversed_production_stops_at_once(self):
        c = compiled(Model().cell("d.s", scale="signed", category="balance", mean=1.0).cell("d.x", mean=1.0)
                     .mech("  - {target: d.s, role: signed_rate, weight: -1.0}\n"
                           "  - {target: d.x, role: production, weight: 1.0, gates: [{var: d.s, transform: ln}]}\n"
                           "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n",
                           ["d.s", "d.x"]))
        y, present = start(c, {"d.s": 1.0, "d.x": 1.0})
        r = integrate.run(c, y, present, 0.0, 5.0)
        self.assertTrue(any("方向反转了" in p.message for p in r.stopped), [p.text() for p in r.stopped])
        self.assertEqual(r.stats["rejected"], 1)

    def test_step_too_small_names_the_flux_its_trial_point_reads_outside_a_domain(self):
        # batch 23n: a log cell's stored value read by hill; it falls to 0, the solver's trial points go below 0,
        # the hill turns nan there and scipy shrinks the step to nothing -- the stop names the flux and the cell.
        c = compiled(Model().cell("d.l", scale="log", category="load", mean=0.5).cell("d.y", mean=0.0).mech("""\
  - {target: d.l, role: clearance, weight: 1.0}
  - {target: d.y, role: target_equilibrium, base: 1.0, tau_h: 2.0,
     gates: [{var: d.l, transform: hill, K: 1.0, n: 2.0}]}
""", ["d.l", "d.y"]))
        y, present = start(c, {"d.l": 0.5, "d.y": 0.0})
        for how in (dict(solver="lu", jacobian="difference"), dict(solver="gmres", jacobian="analytic")):
            r = integrate.run(c, y, present, 0.0, 2.0, **how)
            self.assertAlmostEqual(r.t_end, 0.5, places=9)
            text = [p.text() for p in r.stopped]
            self.assertIn("步长缩到不能再缩", text[0])
            self.assertIn("沿解法的试探方向", text[0])
            self.assertTrue(text[1].startswith("model/mechanisms/m.yaml:7: fluxes[1]: t = "), text)
            self.assertRegex(text[1], r"hill 要求输入 x ≥ 0，读到 -[0-9.e-]+（来自 d.l）$")
            cell = [t for t in text if t.startswith("model/patient_schema/cells.yaml:3: d.l: ")]
            self.assertEqual(len(cell), 1, text)
            self.assertIn("往那边推它的通路：model/mechanisms/m.yaml:6 fluxes[0]（clearance，-1/h）", cell[0])

    def test_step_too_small_keeps_the_solver_sentence_when_nothing_is_found(self):
        c = compiled(Model().cell("d.x", mean=1.0).mech(
            "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n", ["d.x"]))
        y, present = start(c, {"d.x": 1.0})
        run = integrate.Run(c, integrate.RTOL, integrate.ATOL)
        out = run.explain(0.0, y, 1e-12, "the solver's words")
        self.assertEqual(out[0].message, "t = 0 h: 步长缩到不能再缩，解法走不下去：the solver's words")

    def test_decay_to_zero_is_not_a_violation(self):
        c = compiled(Model().cell("d.x", mean=50.0).cell("d.y", mean=0.0).mech("""\
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}
  - {target: d.y, role: target_equilibrium, base: 1.0, tau_h: 2.0,
     gates: [{var: d.x, transform: hill, K: 1.0, n: 1.5}]}
""", ["d.x", "d.y"]))
        y, present = start(c, {"d.x": 50.0, "d.y": 0.0})
        r = integrate.run(c, y, present, 0.0, 8766.0 * 50)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.t_end, 8766.0 * 50)


class Absent(unittest.TestCase):
    def test_seed_and_extinction(self):
        c = compiled(Model().cell("d.b", scale="log", category="load", absent=True, extinction=-5.0)
                     .cell("d.g", scale="signed", category="balance", mean=0.0).mech("""\
  - {target: d.b, role: clearance, weight: 1.0}
  - target: d.g
    role: production
    weight: 2.0
    gates: [{vars: [{var: d.b, transform: exp}], transform: hill, K: 1.0, n: 2.0}]
  - {target: d.g, role: target_equilibrium, tau_h: 3.0, base: 0.0}
""", ["d.b", "d.g"]))
        y, present = start(c, {"d.g": 0.0})
        r = integrate.run(c, y, present, 0.0, 20.0, changes=(Change(2.0, seeds={"d.b": 2.0}),),
                          t_out=[1.0, 3.0, 8.0, 10.0, 20.0], **TIGHT)
        self.assertEqual(r.stopped, [])
        self.assertEqual([(s[1], s[2]) for s in r.switches], [("d.b", "seeded"), ("d.b", "absent")])
        self.assertEqual(r.switches[0][0], 2.0)
        self.assertAlmostEqual(r.switches[1][0], 9.0, places=8)               # 2 - (t - 2) = -5
        b = c.cells.index("d.b")
        self.assertEqual(r.present[:, b].tolist(), [False, True, True, False, False])
        self.assertTrue(np.isnan(r.y[0, b]) and np.isnan(r.y[3, b]))
        self.assertAlmostEqual(r.y[1, b], 1.0, places=8)
        g = c.cells.index("d.g")
        self.assertEqual(r.y[0, g], 0.0)                                       # gate reads absent -> 0
        decay = r.y[4, g] / r.y[3, g]
        self.assertAlmostEqual(decay, math.exp(-10.0 / 3.0), places=6)        # no push once absent again

    def test_seed_problems_stop_the_run(self):
        c = compiled(Model().cell("d.x", mean=1.0).mech(
            "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n", ["d.x"]))
        y, present = start(c, {"d.x": 1.0})
        r = integrate.run(c, y, present, 0.0, 5.0, changes=(Change(1.0, seeds={"d.x": 0.0}),))
        self.assertIn("seed_log 只用于 scale: log 的格", r.stopped[0].message)
        self.assertEqual(r.t_end, 1.0)


class Activation(unittest.TestCase):
    """约定 1.3 (t5b): a production (or a transfer's to end) strictly > 0 into an absent log cell activates it at
    extinction_log + 0.5, or -1.5 without an extinction_log."""

    def test_at_once_and_in_a_chain(self):
        c = compiled(Model().cell("d.a", scale="log", category="load", absent=True, extinction=-4.0)
                     .cell("d.b", scale="log", category="load", absent=True)
                     .cell("d.c", scale="log", category="load", absent=True)
                     .mech("""\
  - {target: d.a, role: production, weight: 0.3}
  - {target: d.b, role: production, source: d.a, kernel: exp, weight: 0.2}
  - {target: d.c, role: clearance, weight: 1.0}
""", ["d.a", "d.b", "d.c"]))
        y, present = start(c, {})
        r = integrate.run(c, y, present, 0.0, 1.0, t_out=[0.0, 1.0], **TIGHT)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.switches, [(0.0, "d.a", "activated"), (0.0, "d.b", "activated")])
        a, b, cc = (c.cells.index(n) for n in ("d.a", "d.b", "d.c"))
        self.assertEqual((r.y[0, a], r.y[0, b]), (-3.5, -1.5))
        self.assertAlmostEqual(r.y[1, a], -3.5 + 0.3, places=9)
        self.assertFalse(r.present[1, cc])                     # a clearance never activates

    def test_when_the_inflow_turns_positive_inside_a_step(self):
        c = compiled(Model().cell("d.s", scale="signed", category="balance", mean=0.0)
                     .cell("d.l", scale="log", category="load", absent=True, extinction=-6.0)
                     .cell("d.k", scale="log", category="load", absent=True)
                     .mech("""\
  - {target: d.s, role: signed_rate, weight: 1.0}
  - {target: d.l, role: production, source: d.s, kernel: linear, weight: 1.0}
  - {role: transfer, from: d.l, to: d.k, kernel: exp, weight: 0.1, space: physical}
""", ["d.s", "d.l", "d.k"]))
        y, present = start(c, {"d.s": -2.0})
        r = integrate.run(c, y, present, 0.0, 5.0, t_out=[1.0, 5.0], **TIGHT)
        self.assertEqual(r.stopped, [])
        self.assertEqual([(w, n) for _, n, w in r.switches], [("activated", "d.l"), ("activated", "d.k")])
        self.assertAlmostEqual(r.switches[0][0], 2.0, places=8)           # d.s = -2 + t turns positive at t = 2
        self.assertEqual(r.switches[1][0], r.switches[0][0])               # its transfer feeds d.k at once
        l = c.cells.index("d.l")
        self.assertTrue(np.isnan(r.y[0, l]))
        self.assertAlmostEqual(r.y[1, l], -5.5 + 4.5 - 0.3, places=6)      # d lnC/dt = d.s - e^-u (0.1 C)


class SameBytes(unittest.TestCase):
    def test_twice_and_under_every_hash_seed(self):
        digests = {run_digest() for _ in range(2)}
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO), str(REPO / "tests" / "v8")]))
        code = "import test_integrate as t; print(t.run_digest())"
        for seed in range(12):
            out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=dict(env, PYTHONHASHSEED=str(seed)),
                                 capture_output=True, text=True, check=True)
            digests.add(out.stdout.strip())
        self.assertEqual(len(digests), 1, digests)


def run_digest() -> str:
    _, m = linear_system()
    m.cell("d.l", scale="log", category="load", absent=True, extinction=-3.0)
    m.mech("  - {target: d.l, role: signed_rate, source: d.s1, kernel: linear, weight: -0.5}\n", ["d.l"],
           file="mechanisms/load.yaml")
    c = compiled(m)
    y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
    r = integrate.run(c, y, present, 0.0, 50.0, changes=(Change(1.0, seeds={"d.l": 0.5}),), t_out=[25.0, 50.0])
    assert r.stopped == [], r.stopped
    h = hashlib.sha256(c.digest().encode())
    h.update(r.y_end.tobytes() + r.y.tobytes() + repr(r.switches).encode())
    return h.hexdigest()


if __name__ == "__main__":
    unittest.main()
