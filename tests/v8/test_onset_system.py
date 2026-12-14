"""Onsets of diseases with their own fluxes through integrate_sens (the system swaps at the onset): the course
against disease.walk, every sensitivity column against central differences of whole walks, the jump derivatives
of on_onset three ways (b6 ``jump_derivatives``, integrate_sens's S just after the onset, differences of
``background.apply_jump``), and the onset_lag_h prior switch.  Toy fixtures of test_disease_course only."""
from __future__ import annotations

import math
import unittest

import numpy as np

from test_disease_course import C0, DM, NONE, start
from v8 import background, disease as D, integrate_sens as isens, laplace_glue as G

TOL = dict(rtol=1e-9, atol=1e-11)
FD = dict(rtol=1e-8, atol=1e-10)       # the difference tests: two walks per column
FLAT = lambda t: (0.0, 0.0, 0.0)   # noqa: E731  a flat time prior (only the walk is under test here)


def hypothesis(instances, **kw):
    h = G.Onsets(DM, C0, instances, [FLAT] * len(instances), **kw)
    assert h.problems == [], h.problems
    return h


def inputs0(h):
    """The outside inputs of every system the walk may use, at 0 (the Held background; locals come from onsets)."""
    return NONE.inputs_at(h.system_all(), 0.0)


def sens_walk(h, events, t_stop, t_out, S0=None, t0=0.0, y0=None, tol=None):
    y, p = start()
    y = y if y0 is None else y0
    r = isens.run(C0, y, p, t0, t_stop, inputs0=inputs0(h), onsets=h.onsets(np.asarray(events, float)), S0=S0,
                  t_out=t_out, **(tol or TOL))
    assert r.stopped == [], [x.text() for x in r.stopped]
    return r


def basis():
    _, p = start()
    return np.eye(C0.n)[:, np.flatnonzero(p)]


class Swap(unittest.TestCase):
    INSTANCES = [("toy_d", ""), ("toy_b", ""), ("toy_a", "")]
    EVENTS = [2.0, 0.35, 3.5, 0.4, 5.0, 0.2]
    OUT = [1.0, 2.5, 4.0, 6.0, 9.0]

    def test_the_course_is_disease_walks(self):
        h = hypothesis(self.INSTANCES)
        r = sens_walk(h, self.EVENTS, 9.0, self.OUT)
        y, p = start()
        ons = [D.Onset(did, self.EVENTS[2 * k], self.EVENTS[2 * k + 1], label) for k, (did, label) in enumerate(self.INSTANCES)]
        ref = D.walk(DM, y, p, 0.0, 9.0, ons, NONE, t_out=self.OUT, **TOL)
        self.assertEqual(ref.stopped, [])
        np.testing.assert_array_equal(r.present, ref.present)
        np.testing.assert_allclose(np.nan_to_num(r.y), np.nan_to_num(ref.y), rtol=1e-6, atol=1e-8)
        self.assertTrue(np.any(np.abs(np.diff(np.nan_to_num(r.y)[:, C0.index()["toy.acc"]])) > 0.1))  # toy_b's own fluxes ran

    def test_every_column_against_central_differences(self):
        """S (rtol 1e-8) against two whole walks per column (step 1e-3): each onset's t and ξ through its swap, and
        two starting directions; compared on each column's own scale (cells it barely moves are integrator noise)."""
        h = hypothesis(self.INSTANCES)
        B = basis()
        y0, _ = start()
        r = sens_walk(h, self.EVENTS, 9.0, self.OUT, S0=B, tol=FD)
        d = B.shape[1]
        self.assertEqual(r.columns[d:], ["t[0]", "xi[0]", "t[1]", "xi[1]", "t[2]", "xi[2]"])
        late = [k for k, t in enumerate(self.OUT) if t > 5.0]          # after every onset
        ix = C0.index()
        cols = [(d + j, j, None) for j in range(len(self.EVENTS))] + \
               [(int(np.flatnonzero(B[ix[name]])[0]), None, ix[name]) for name in ("toy.x", "toy.frac")]
        for col, j, cell in cols:
            e = 1e-3
            walks = []
            for s in (e, -e):
                ev, y = np.array(self.EVENTS), y0.copy()
                if j is not None:
                    ev[j] += s
                else:
                    y[cell] += s
                walks.append(np.nan_to_num(sens_walk(h, ev, 9.0, self.OUT, y0=y, tol=FD).y))
            fd = (walks[0] - walks[1]) / (2 * e)
            for k in late:
                scale = float(np.max(np.abs(fd[k])))
                self.assertGreater(scale, 1e-3, r.columns[col])
                np.testing.assert_allclose(r.S[k][:, col], fd[k], rtol=1e-4, atol=1e-4 * scale,
                                           err_msg=f"column {r.columns[col]} t={self.OUT[k]}")

    def test_one_moment_two_instances_act_by_name(self):
        """Two instances of one disease (two labels) and a third disease at the same time: order by instance name,
        as disease.walk (b6 第 13 条); the course agrees, the instances carry their own locals."""
        inst = [("toy_d", "zz"), ("toy_a", "a2"), ("toy_a", "a1"), ("toy_b", "")]
        ev = [2.0, 0.3, 2.0, 0.1, 3.0, -0.2, 2.0, 0.5]
        h = hypothesis(inst)
        ons = h.onsets(np.array(ev))
        self.assertEqual([o.name for o in ons], ["zz", "a2", "a1", "toy_b"])
        self.assertIn(D.local(D.LOCAL_TIME, "zz"), ons[0].system.inputs if ons[0].system is not None else ())
        r = sens_walk(h, ev, 6.0, [1.0, 2.5, 4.0, 6.0])
        y, p = start()
        ref = D.walk(DM, y, p, 0.0, 6.0, [D.Onset(did, ev[2 * k], ev[2 * k + 1], lab) for k, (did, lab) in enumerate(inst)],
                     NONE, t_out=[1.0, 2.5, 4.0, 6.0], **TOL)
        np.testing.assert_allclose(np.nan_to_num(r.y), np.nan_to_num(ref.y), rtol=1e-6, atol=1e-8)

    def test_input_no_system_reads_is_still_named(self):
        h = hypothesis([("toy_b", "")])
        y, p = start()
        r = isens.run(C0, y, p, 0.0, 3.0, inputs0={"nobody.reads": 1.0}, onsets=h.onsets(np.array([1.0, 0.0])), **TOL)
        self.assertTrue(any("没有通路读这个输入" in x.text() for x in r.stopped), [x.text() for x in r.stopped])


class JumpDerivatives(unittest.TestCase):
    """on_onset's five ops (toy_d: add exp / scale_exp add / approach_one exp / subtract add / seed_log add into an
    absent cell / seed_log exp into a present one / add none) three ways."""
    XI = 0.35

    def test_b6_integrate_sens_and_differences_agree(self):
        y, p = start()
        acts = DM.diseases["toy_d"].on_onset
        diag, dxi = D.jump_derivatives(C0, y, p, acts, self.XI)

        def jumped(y0, xi):
            y1, p1 = y0.copy(), p.copy()
            self.assertEqual(background.apply_jump(C0, y1, p1, background.Jump(0.0, "toy_d", xi, acts)), [])
            return y1
        e = 1e-6
        fd_xi = (jumped(y, self.XI + e) - jumped(y, self.XI - e)) / (2 * e)
        h = hypothesis([("toy_d", "")])
        B = basis()
        r = sens_walk(h, [0.0, self.XI], 0.0, [0.0], S0=B)    # onset at t0, output at t0: just after it
        d = B.shape[1]
        S = r.S[0]
        np.testing.assert_allclose(dxi, fd_xi, rtol=1e-7, atol=1e-10)
        np.testing.assert_allclose(S[:, d + 1], fd_xi, rtol=1e-7, atol=1e-10)
        for col, i in enumerate(np.flatnonzero(p).tolist()):
            if C0.domain[i] >= 1 and y[i] < e:      # a linear cell at its bound 0 (untouched here): identity row
                self.assertEqual((diag[i], S[i, col]), (1.0, 1.0), C0.cells[i])
                continue
            up, dn = y.copy(), y.copy()
            up[i] += e
            dn[i] -= e
            fd = (jumped(up, self.XI)[i] - jumped(dn, self.XI)[i]) / (2 * e)
            self.assertAlmostEqual(diag[i], fd, places=7, msg=C0.cells[i])
            self.assertAlmostEqual(S[i, col], fd, places=7, msg=C0.cells[i])
            off = np.delete(S[:, col], i)
            self.assertFalse(np.any(off), C0.cells[i])     # each op changes only its own cell
        self.assertEqual(diag[C0.index()["toy.germ"]], 0.0)


class ValuesOnly(unittest.TestCase):
    """``sens=False`` (stack-2 乙3): the same walk without the columns; ``steps=True`` records every step and both
    sides of each onset."""

    def test_same_values_no_columns(self):
        h = hypothesis(Swap.INSTANCES)
        y, p = start()
        on = h.onsets(np.asarray(Swap.EVENTS, float))
        kw = dict(inputs0=inputs0(h), onsets=on, t_out=Swap.OUT, **TOL)
        a = isens.run(C0, y, p, 0.0, 9.0, S0=basis(), **kw)
        b = isens.run(C0, y, p, 0.0, 9.0, S0=basis(), sens=False, **kw)
        self.assertEqual(b.stopped, [])
        self.assertEqual(b.S.shape, (len(Swap.OUT), C0.n, 0))
        self.assertEqual(b.columns, [])
        np.testing.assert_array_equal(a.present, b.present)
        np.testing.assert_array_equal(a.t, b.t)
        np.testing.assert_allclose(np.nan_to_num(a.y), np.nan_to_num(b.y), rtol=0, atol=0)   # error control on y only
        self.assertEqual(a.stats["steps"], b.stats["steps"])

    def test_steps_record_both_sides_of_an_onset(self):
        h = hypothesis(Swap.INSTANCES)
        y, p = start()
        r = isens.run(C0, y, p, 0.0, 9.0, inputs0=inputs0(h), onsets=h.onsets(np.asarray(Swap.EVENTS, float)),
                      sens=False, steps=True, **TOL)
        self.assertEqual(r.stopped, [])
        self.assertGreater(len(r.t), r.stats["steps"])
        self.assertTrue(np.all(np.diff(r.t) >= 0))
        for k in range(3):
            at = np.flatnonzero(r.t == Swap.EVENTS[2 * k])
            self.assertGreaterEqual(len(at), 2, Swap.EVENTS[2 * k])
            if k == 0:          # toy_d's on_onset moves cells: the two records differ
                self.assertFalse(np.array_equal(np.nan_to_num(r.y[at[0]]), np.nan_to_num(r.y[at[-1]])))


class LagPrior(unittest.TestCase):
    def test_closed_form_against_scipy_and_differences(self):
        d = DM.diseases["toy_a"]
        for dt in (0.5, 5.0, 40.0):
            v, g, info = G.lag_prior(d, dt)
            self.assertAlmostEqual(v, d.lag.logpdf(dt), places=12)
            e = 1e-5 * dt
            self.assertAlmostEqual(g, (d.lag.logpdf(dt + e) - d.lag.logpdf(dt - e)) / (2 * e), places=6)
            d2 = (d.lag.logpdf(dt + e) - 2 * v + d.lag.logpdf(dt - e)) / e ** 2
            self.assertAlmostEqual(info, -d2, delta=1e-4 * max(1.0, abs(d2)))
        self.assertEqual(G.lag_prior(d, 0.0)[0], -math.inf)

    def test_switch_adds_exactly_the_lag_density(self):
        off = hypothesis([("toy_a", "")], lag=False)
        on = hypothesis([("toy_a", "")], presented_at=0.0)        # on by default (7.1)
        ev = np.array([-6.0, 0.2])
        a, b = off.log_prior(ev), on.log_prior(ev)
        lv, lg, li = G.lag_prior(DM.diseases["toy_a"], 6.0)
        self.assertAlmostEqual(b[0] - a[0], lv, places=12)
        self.assertAlmostEqual(b[1][0] - a[1][0], -lg, places=12)
        self.assertAlmostEqual(b[2][0, 0] - a[2][0, 0], li, places=12)
        self.assertEqual(on.log_prior(np.array([1.0, 0.2]))[0], -math.inf)    # onset after presentation


if __name__ == "__main__":
    unittest.main()
