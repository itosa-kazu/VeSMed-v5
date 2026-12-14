"""Predicted distributions and log-likelihoods of observations (写法约定 t5c §9): each noise family against the
formula written out by hand, censored readings against the normal CDF, binary and ordinal by hand, the slopes
against central differences, and the same input giving the same bytes under every hash seed."""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

from _model import Model, problems
from v8 import absent, likelihood as lk, observe

REPO = Path(__file__).resolve().parents[2]

OBS = """\
module_id: obs
observations:
  - {observation_id: t_log, name_ja: 甲, name_en: A, kind: continuous, reads: a.x, unit: u,
     noise: {family: student_t, df: 5.0, on: log, scale: 0.2}}
  - {observation_id: t_log_r, name_ja: 甲, name_en: A, kind: continuous, reads: a.x, unit: u,
     alt_units: {k: {scale: 0.001}, f: {scale: 0.5, offset: -16.0}}, noise: {family: student_t, df: 5.0, on: log, scale: 0.2},
     detection_limit: {lower: 0.5, upper: 9.0}, resolution: 0.1}
  - {observation_id: n_lin, name_ja: 乙, name_en: B, kind: continuous, expr: "100 * b.d", unit: "%",
     noise: {family: normal, on: linear, scale: 2.0, scale_rel: 0.1}, detection_limit: {lower: 1.0, upper: 400.0}}
  - {observation_id: n_load, name_ja: 丙, name_en: C, kind: continuous, expr: "exp(a.b) + a.x", unit: u,
     noise: {family: normal, on: linear, scale: 0.3}}
  - observation_id: bin
    name_ja: 所見
    name_en: Finding
    kind: binary
    probability:
      link: logistic
      p_min: 0.02
      p_max: 0.9
      intercept: -1.0
      terms:
        - vars:
            - {var: a.b, transform: exp, weight: 2.0}
            - {var: a.x, weight: 1.0}
          transform: ln
          offset: 1.0
          weight: 1.5
          gates:
            - {var: a.y, transform: inv_hill, K: 2.0, n: 1.5}
            - {vars: [{var: a.b, transform: exp}], transform: hill, K: 1.0, n: 1.0}
        - {var: b.d, kernel: sigmoid, midpoint: 1.0, slope: 2.0, weight: 0.7}
        - {var: a.b, kernel: linear, weight: 5.0}
  - observation_id: ord
    name_ja: 等級
    name_en: Grade
    kind: ordinal
    levels: ["none", "1+", "2+", "3+"]
    latent_score:
      intercept: 0.5
      terms:
        - {var: a.x, kernel: ratio_to_ref, ref: 2.0, weight: 2.0}
        - {var: b.d, kernel: hill, K: 1.0, n: 2.0, weight: -1.0}
    cutpoints: [-1.0, 0.5, 2.5]
"""


def model() -> Model:
    m = (Model().cell("a.x", mean=1.5).cell("a.y", mean=0.8)
         .cell("a.b", scale="log", category="load", absent=True))
    m.mech("  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 1.0}\n"
           "  - {target: a.y, role: clearance, source: a.y, kernel: linear, weight: 1.0}\n"
           "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.y", "a.b"])
    m.files["mechanisms/00_derived.yaml"] = (
        "derived:\n  - {name: b.d, name_ja: 量, name_en: D, unit: u, expr: \"a.x * sqrt(a.y) + 0.1\"}\n")
    m.files["observations/o.yaml"] = OBS
    return m


def setup():
    loaded = model().load()
    assert problems(loaded) == [], problems(loaded)
    os_ = observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes)
    assert os_.problems == [], os_.problems
    return loaded.compiled, os_.entries


C, OB = setup()


def state(b=None, x=1.5, y=0.8):
    yv, present, found = absent.initial_state(C, {"a.x": x, "a.y": y})
    assert found == []
    if b is not None:
        yv[C.cells.index("a.b")], present[C.cells.index("a.b")] = b, True
    return lk.State(C, yv, present)


def t_logpdf(z, nu):
    return (math.lgamma((nu + 1) / 2) - math.lgamma(nu / 2) - 0.5 * math.log(nu * math.pi)
            - (nu + 1) / 2 * math.log1p(z * z / nu))


def phi(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def upper(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


class ByHand(unittest.TestCase):
    def test_student_t_on_log_density(self):
        o = OB["t_log"]
        p = lk.predict(o, state())
        self.assertEqual(p.value, 1.5)
        y = 2.0
        z = (math.log(y) - math.log(1.5)) / 0.2
        want = t_logpdf(z, 5.0) - math.log(0.2) - math.log(y)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, y))[0], want, places=12)

    def test_normal_on_linear_with_scale_rel(self):
        o = OB["n_lin"]
        p = lk.predict(o, state())
        mu = 100 * (1.5 * math.sqrt(0.8) + 0.1)
        self.assertAlmostEqual(p.value, mu, places=12)
        s = math.sqrt(2.0 ** 2 + (0.1 * mu) ** 2)
        y = 120.0
        want = -0.5 * ((y - mu) / s) ** 2 - math.log(s * math.sqrt(2 * math.pi))
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, y))[0], want, places=12)

    def test_censored_readings_by_the_normal_cdf(self):
        o = OB["n_lin"]
        p = lk.predict(o, state())
        mu = p.value
        s = math.sqrt(4.0 + (0.1 * mu) ** 2)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, "<"))[0], math.log(phi((1.0 - mu) / s)), places=10)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, "<150"))[0], math.log(phi((150.0 - mu) / s)), places=12)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, ">"))[0], math.log(upper((400.0 - mu) / s)), places=10)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, "> 140"))[0], math.log(upper((140.0 - mu) / s)),
                               places=12)

    def test_resolution_is_the_rounding_interval(self):
        o = OB["t_log_r"]
        p = lk.predict(o, state())
        from scipy import stats
        lo, hi = (math.log(1.95) - math.log(1.5)) / 0.2, (math.log(2.05) - math.log(1.5)) / 0.2
        want = math.log(stats.t(5.0).cdf(hi) - stats.t(5.0).cdf(lo))
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, 2.0))[0], want, places=12)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, 2000.0, unit="k"))[0], want, places=12)
        # 约定 9 细则 1: main = other * scale + offset (2.0 = 36.0 * 0.5 - 16.0)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, 36.0, unit="f"))[0], want, places=12)
        self.assertEqual(lk.reading(o, "<34", unit="f"), lk.reading(o, "<1.0"))
        self.assertEqual(lk.reading(o, "36", unit="f"), lk.reading(o, 2.0))
        want_below = math.log(stats.t(5.0).cdf((math.log(0.5) - math.log(1.5)) / 0.2))
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, "<"))[0], want_below, places=12)

    def test_binary_by_hand(self):
        o = OB["bin"]
        b, x, y = math.log(0.7), 1.5, 0.8
        p = lk.predict(o, state(b=b))
        d = x * math.sqrt(y) + 0.1
        t0 = 1.5 * math.log(2 * 0.7 + x + 1.0) * (2 ** 1.5 / (2 ** 1.5 + y ** 1.5)) * (0.7 / (1.0 + 0.7))
        t1 = 0.7 / (1 + math.exp(-2.0 * (d - 1.0)))
        eta = -1.0 + t0 + t1 + 5.0 * b
        want = 0.02 + 0.88 / (1 + math.exp(-eta))
        self.assertAlmostEqual(p.value, want, places=14)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, "有"))[0], math.log(want), places=14)
        self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, False))[0], math.log(1 - want), places=14)

    def test_absent_cell_is_physical_load_zero(self):
        """§1.3: an absent part contributes 0 (its when_absent); a term all absent contributes 0; continuous exp of
        an absent log cell is 0."""
        o = OB["bin"]
        x, y = 1.5, 0.8
        d = x * math.sqrt(y) + 0.1
        # term 0: a.b absent contributes 0 to the sum; its hill gate (all absent) is 0, so the term is 0
        eta = -1.0 + 0.0 + 0.7 / (1 + math.exp(-2.0 * (d - 1.0))) + 0.0
        self.assertAlmostEqual(lk.predict(o, state()).value, 0.02 + 0.88 / (1 + math.exp(-eta)), places=14)
        self.assertEqual(lk.predict(OB["n_load"], state()).value, 1.5)

    def test_ordinal_by_hand(self):
        o = OB["ord"]
        x, y = 1.5, 0.8
        d = x * math.sqrt(y) + 0.1
        eta = 0.5 + 2.0 * x / 2.0 - d * d / (1 + d * d)
        p = lk.predict(o, state())
        self.assertAlmostEqual(p.value, eta, places=14)
        sig = lambda v: 1 / (1 + math.exp(-v))   # noqa: E731
        cum = [sig(c - eta) for c in (-1.0, 0.5, 2.5)] + [1.0]
        want = [cum[0]] + [cum[k] - cum[k - 1] for k in range(1, 4)]
        np.testing.assert_allclose(p.probs, want, rtol=1e-13)
        for k, level in enumerate(o.levels):
            self.assertAlmostEqual(lk.loglik(o, p, lk.reading(o, level))[0], math.log(want[k]), places=13)

    def test_not_computable_said_by_name(self):
        p = lk.predict(OB["t_log"], state(x=-0.5))
        self.assertIn("t_log: noise on: log 要预测值 > 0，算出来是 -0.5", p.problem)
        p = lk.predict(OB["n_lin"], state(y=-1.0))
        self.assertIn("n_lin 读的代数量 b.d 算不出来", p.problem)
        with self.assertRaises(ValueError):
            lk.reading(OB["ord"], "5+")


class Slopes(unittest.TestCase):
    def central_by_cells(self, o, b):
        st = state(b=b)
        got = lk.predict(o, st).slope
        for name in ("a.x", "a.y", "a.b"):
            i = C.cells.index(name)
            if not st.present[i]:
                self.assertEqual(got[i], 0.0)
                continue
            h = 1e-6
            up, down = st.y.copy(), st.y.copy()
            up[i] += h
            down[i] -= h
            fd = (lk.predict(o, lk.State(C, up, st.present)).value
                  - lk.predict(o, lk.State(C, down, st.present)).value) / (2 * h)
            self.assertAlmostEqual(got[i], fd, delta=1e-6 * max(1.0, abs(fd)), msg=(o.id, name))

    def test_prediction_slopes_against_central_differences(self):
        for oid in ("t_log", "n_lin", "n_load", "bin", "ord"):
            for b in (None, math.log(0.7), math.log(3.0)):
                self.central_by_cells(OB[oid], b)

    def test_loglik_slopes_against_central_differences(self):
        st = state(b=math.log(0.7))
        cases = [("t_log", 2.0), ("t_log_r", 2.0), ("t_log_r", "<"), ("t_log_r", ">"), ("n_lin", 120.0),
                 ("n_lin", "<"), ("n_lin", ">140"), ("bin", "有"), ("bin", "没有")] + [("ord", lv) for lv in OB["ord"].levels]
        for oid, raw in cases:
            o = OB[oid]
            p = lk.predict(o, st)
            r = lk.reading(o, raw)
            got = lk.loglik(o, p, r)[1]
            h = 1e-6 * max(1.0, abs(p.value))
            fd = (lk.loglik(o, lk.Prediction(o.kind, p.value + h, None), r)[0]
                  - lk.loglik(o, lk.Prediction(o.kind, p.value - h, None), r)[0]) / (2 * h)
            self.assertAlmostEqual(got, fd, delta=1e-5 * max(1.0, abs(fd)), msg=(oid, raw))


def digest() -> str:
    h = hashlib.sha256()
    for b in (None, math.log(0.7)):
        st = state(b=b)
        for oid in sorted(OB):
            p = lk.predict(OB[oid], st)
            h.update(np.float64(p.value).tobytes() + np.asarray(p.slope).tobytes() + np.asarray(p.probs).tobytes())
    return h.hexdigest()


class Determinism(unittest.TestCase):
    def test_twice_and_under_every_hash_seed(self):
        self.assertEqual(digest(), digest())
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO), str(REPO / "tests" / "v8")]))
        code = "import test_likelihood as t; print(t.digest())"
        seen = set()
        for seed in range(12):
            env["PYTHONHASHSEED"] = str(seed)
            out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
            seen.add(out.stdout.strip())
        self.assertEqual(seen, {digest()})


if __name__ == "__main__":
    unittest.main()
