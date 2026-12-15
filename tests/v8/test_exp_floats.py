"""Exponentials and logarithms at points a fit's trial step or a superposition can reach, where the written formula
leaves the floating-point numbers (raises, or gives 0 / inf / NaN where the true number is an ordinary one, or
where it is itself past the floats and must come out as a value that stops by name rather than an exception).
Each case is checked against the same quantity in closed form; the ordinary range is checked to be the formula
as written, bit for bit.  Toy fixtures of test_disease_course / test_onset_system only (run9 12-15)."""
from __future__ import annotations

import math
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
from scipy import special

from test_disease_course import C0, DM, start
from test_onset_system import basis, hypothesis, inputs0
from v8 import audit_is, background, disease as D, integrate_sens as isens, laplace, likelihood as lk
from v8.integrate import Change

ACTS = DM.diseases["toy_d"].on_onset       # add exp / scale_exp add / approach_one exp / subtract / seed_log add / seed_log exp / add none
APPROACH = ACTS[2]                          # toy.frac approach_one value 0.5, scale_with_intensity exp
SEED_ADD = ACTS[4]                          # toy.germ seed_log value 0.5, scale_with_intensity add


class Truncated(unittest.TestCase):
    """laplace.truncated: log(½ erfcx(−u)) with erfcx(−u) past the floats (u > ~26.6) was +inf; the same number is
    u² + log Φ(√2 u)."""

    def test_one_dimension(self):
        g, a = np.array([60.0]), np.array([[1.0]])
        self.assertAlmostEqual(laplace.truncated(g, a), 1800.0 + float(special.log_ndtr(60.0)), delta=1e-9)
        g = np.array([1.0])                 # the ordinary range: the formula as written
        self.assertEqual(laplace.truncated(g, a), math.log(0.5 * float(special.erfcx(-1.0 / math.sqrt(2.0)))))

    def test_two_dimensions_uncoupled(self):
        """a diagonal: the two one-dimensional terms added (the second one's erfcx past the floats)."""
        g, a = np.array([1.0, 60.0]), np.eye(2)
        want = 0.5 + float(special.log_ndtr(1.0)) + 1800.0 + float(special.log_ndtr(60.0))
        got = laplace.truncated(g, a)
        self.assertTrue(got is not None and math.isfinite(got), got)
        self.assertAlmostEqual(got, want, delta=1e-6 * abs(want))


class Ordinal(unittest.TestCase):
    """likelihood.level_loglik, a middle level with η far below both cut points: p = σ(a) − σ(b) ≈ e^η (1 − e^(−1)),
    d ln p / dη ≈ 1.  σ(a)(1 − σ(a)) rounds to 0 once σ(a) rounds to 1 (slope 0), and exp(−ln p) leaves the floats
    (0 · inf, NaN)."""
    O = SimpleNamespace(cutpoints=[0.0, 1.0], levels=["lo", "mid", "hi"])

    def slope_by_hand(self, eta):
        a, b = 1.0 - eta, -eta
        lsa = float(special.log_expit(a) + special.log_expit(-a))
        lsb = float(special.log_expit(b) + special.log_expit(-b))
        lp = lk.level_loglik(self.O, eta, 1)[0]
        return math.exp(lsb - lp) - math.exp(lsa - lp)

    def test_far_below(self):
        for eta in (-50.0, -800.0):
            lp, d = lk.level_loglik(self.O, eta, 1)
            self.assertTrue(math.isfinite(lp), eta)
            self.assertAlmostEqual(d, 1.0, delta=1e-12, msg=f"eta {eta}")
            self.assertAlmostEqual(d, self.slope_by_hand(eta), delta=1e-12)

    def test_far_above(self):
        for eta in (50.0, 800.0):
            lp, d = lk.level_loglik(self.O, eta, 1)
            self.assertTrue(math.isfinite(lp) and math.isfinite(d), (eta, lp, d))
            self.assertAlmostEqual(d, -1.0, delta=1e-12, msg=f"eta {eta}")

    def test_ordinary_range_as_written(self):
        """since s12 card 1 step 0 the ordinary range is written the same way as far away (test_sigmoid_slope checks
        it against 60 digits)."""
        eta = 0.3
        a, b = 1.0 - eta, -eta
        la, lb = special.log_expit(a), special.log_expit(b)
        lp = float(la + np.log1p(-np.exp(lb - la)))
        self.assertEqual(lk.level_loglik(self.O, eta, 1), (lp, self.slope_by_hand(eta)))


class AuditProposal(unittest.TestCase):
    """audit_is.proposal: a peak whose evidence is ~800 below the top has weight e^(−800) = 0 in floats, and
    math.log(0) raised; its log weight is ev − logsumexp(ev)."""

    def peak(self, theta, ev):
        cov = np.eye(1)
        return laplace.Peak(np.array([theta]), 0.0, 0.0, 0.0, np.zeros(1), np.eye(1), cov, ev, [], True, 1, "")

    def test_a_far_lower_peak(self):
        peaks = [self.peak(0.0, 0.0), self.peak(3.0, -800.0)]
        _, logq = audit_is.proposal(peaks)
        x = 2.0
        terms = [0.0 - 0.5 * (x * x + math.log(2 * math.pi)), -800.0 - 0.5 * (1.0 + math.log(2 * math.pi))]
        self.assertAlmostEqual(logq(np.array([x])), float(np.logaddexp(*terms)), delta=1e-12)

    def test_ordinary_weights_as_written(self):
        peaks = [self.peak(0.0, 0.0), self.peak(3.0, -2.0)]
        _, logq = audit_is.proposal(peaks)
        pi = np.exp(np.array([0.0, -2.0]))
        pi /= pi.sum()
        x = 2.0
        terms = [math.log(pi[0]) - 0.5 * (float(x * x) + 0.0 + math.log(2 * math.pi)),
                 math.log(pi[1]) - 0.5 * (float(1.0) + 0.0 + math.log(2 * math.pi))]
        top = max(terms)
        self.assertEqual(logq(np.array([x])), top + math.log(sum(math.exp(t - top) for t in terms)))


class Jumps(unittest.TestCase):
    """7.2's Δ = value · e^(scale ξ) and the ops that exponentiate Δ (scale_exp, approach_one) or a log cell
    (seed_log, a fixed-time seed), at ξ / Δ / stored values where e^(...) is past the floats."""

    def test_delta_tiny_value_huge_exponent(self):
        a = replace(APPROACH, value=1e-300, intensity_scale=1.0)
        self.assertAlmostEqual(background.delta(a, 710.0) / math.exp(math.log(1e-300) + 710.0), 1.0, delta=1e-12)
        self.assertEqual(background.delta(replace(a, value=1.0), 800.0), math.inf)
        self.assertAlmostEqual(D.delta_slope(a, 710.0) / math.exp(math.log(1e-300) + 710.0), 1.0, delta=1e-12)
        a = replace(APPROACH, value=0.5, intensity_scale=1.0)       # ordinary: as written
        self.assertEqual(background.delta(a, 0.35), 0.5 * math.exp(0.35))

    def test_apply_jump_approach_one_past_the_floats(self):
        """Δ = 0.5 e^1000 is past the floats: toy.frac goes to 1 (1 − (1 − 0.3) e^(−Δ)), nothing stops."""
        y, p = start()
        found = background.apply_jump(C0, y, p, background.Jump(0.0, "toy_d", 1000.0, (APPROACH,)))
        self.assertEqual(found, [])
        self.assertEqual(y[C0.index()["toy.frac"]], 1.0)
        diag, dxi = D.jump_derivatives(C0, *start(), (APPROACH,), 1000.0)
        i = C0.index()["toy.frac"]
        self.assertEqual((diag[i], dxi[i]), (0.0, 0.0))

    def test_apply_jump_scale_exp_past_the_floats_stops_by_name(self):
        """scale_exp by e^800.2: toy.x = 1 · e^800.2 is itself past the floats; the person stops by name (the
        cell named, not finite) instead of an OverflowError."""
        y, p = start()
        act = ACTS[1]                                   # toy.x scale_exp value 0.2 add (Δ = 0.2 + ξ)
        found = background.apply_jump(C0, y, p, background.Jump(0.0, "toy_d", 800.0, (act,)))
        self.assertTrue(any("toy.x" in f.text() for f in found), [f.text() for f in found])

    def walk(self, onsets, changes=(), t_stop=3.0, t_out=(0.5, 1.5, 2.5, 3.0)):
        h = hypothesis([("toy_d", "")])
        y, p = start()
        return isens.run(C0, y, p, 0.0, t_stop, inputs0=inputs0(h), onsets=tuple(onsets), changes=tuple(changes),
                         S0=basis(), t_out=list(t_out), rtol=1e-9, atol=1e-11)

    def onset(self, t, xi, acts):
        h = hypothesis([("toy_d", "")])
        return replace(h.onsets(np.array([t, xi]))[0], actions=tuple(acts))

    def test_walk_approach_one_past_the_floats(self):
        """the walk with sensitivities through an approach_one onset with Δ = 1e308 e^2 past the floats (ξ itself
        ordinary, so the disease's own fluxes are too): just after it toy.frac = 1 and its row of S is 0 but for the t column (the ξ
        column e^(−Δ) dΔ/dξ → 0, not 0 · inf = NaN); every entry finite."""
        act = replace(APPROACH, value=1e308, intensity_scale=1.0)
        r = self.walk([self.onset(1.0, 2.0, [act])], t_out=(0.5, 1.0 + 1e-9, 1.5, 3.0))
        self.assertEqual(r.stopped, [], [x.text() for x in r.stopped])
        i = C0.index()["toy.frac"]
        self.assertGreater(float(r.y[1][i]), 1.0 - 1e-9)        # 1e-9 h after the onset
        self.assertTrue(all(np.all(np.isfinite(S)) for S in r.S))
        d = basis().shape[1]                                     # starting directions, then t[0], ξ[0]
        row = r.S[1][i]
        self.assertTrue(np.all(np.abs(row[:d]) < 1e-6) and abs(row[d + 1]) < 1e-6, row)

    def test_walk_seed_log_into_a_present_cell_far_above(self):
        """seed_log of ln C0 = 800 into toy.germ at ~0.5 (seeded the hour before): weights e^(z − ln C0) / (1 + ...)
        with e^(800 − 0.5) past the floats; the walk goes on, toy.germ ≈ 800 just after it, S finite."""
        first = self.onset(1.0, 0.0, [SEED_ADD])
        second = replace(self.onset(2.0, 0.0, [replace(SEED_ADD, value=800.0)]), name="z2")
        r = self.walk([first, second], t_out=(0.5, 1.5, 2.0 + 1e-9, 3.0))
        self.assertEqual(r.stopped, [], [x.text() for x in r.stopped])
        i = C0.index()["toy.germ"]
        self.assertAlmostEqual(float(r.y[2][i]), 800.0, delta=1e-6)    # 1e-9 h after the seed (then it decays)
        self.assertTrue(all(np.all(np.isfinite(S)) for S in r.S))

    def test_walk_fixed_time_seed_far_above(self):
        """a fixed-time seed of ln C0 = 800 into toy.germ, present since the onset at 1: S's row scaled by
        1 / (1 + e^(800 − u)) without raising."""
        r = self.walk([self.onset(1.0, 0.0, [SEED_ADD])], [Change(2.0, seeds={"toy.germ": 800.0})])
        self.assertEqual(r.stopped, [], [x.text() for x in r.stopped])
        self.assertTrue(all(np.all(np.isfinite(S)) for S in r.S))


if __name__ == "__main__":
    unittest.main()
