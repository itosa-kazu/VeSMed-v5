"""The group walk from the reference age: closed-form toy, stops by name, cache, same bytes under every hash seed."""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_background import REPORTED
from test_background_schema import model
from v8 import ensemble, integrate

REPO = Path(__file__).resolve().parents[2]
CLOCK_FLUX = "  - {target: d.s, role: signed_rate, rate_unit: per_year, source: bg.age_years, kernel: linear, weight: 1.0}\n"


def toy(extra: str = ""):
    return model().mech(CLOCK_FLUX + extra, ["d.s"] + (["d.hb"] if extra else []))


def walk(m, root: Path, reported=REPORTED, n=3, seed=0, **kw):
    m.write(root)
    return ensemble.walk(root, 60.0, reported, n, seed, **kw)


class ClosedForm(unittest.TestCase):
    def test_every_block_against_hand_arithmetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, found = walk(toy(), Path(tmp) / "model", rtol=1e-9)
        self.assertEqual(found, [])
        self.assertEqual(g.stopped, {})
        i = {name: k for k, name in enumerate(g.cells)}
        want = {
            "d.cap": 0.2 - 0.01 * (1.5 * 20 + 0.5 * 10),                    # shift add, then -0.01/yr x smoking
            "d.s": (60.0 ** 2 - 20.0 ** 2) / 2,                               # d/dt = age per year: the clock
            "d.hb": 14.0 * math.exp(-0.1) - 0.5,                              # scale_exp shift, old MI subtract
            "d.scar": 1.0 - math.exp(-0.2 * math.exp(0.4 * -0.4)),            # approach_one at 20 (max(20, 60 - 50))
            "d.load": 1.0 + 1.0 * -0.2,                                       # add, scaling add, 5 h before
            "d.germ": 2.0 + 0.5 * -0.2,                                       # seed_log
        }
        for name, value in want.items():
            np.testing.assert_allclose(g.end[:, i[name]], value, rtol=1e-6, err_msg=name)
        self.assertTrue(g.present[:, i["d.germ"]].all())
        np.testing.assert_allclose(g.start[:, i["d.hb"]], 14.0 * math.exp(-0.1), rtol=1e-15)
        self.assertEqual(g.backgrounds[0]["bg.ckd"], {"reported": True, "when": 8.0, "xi": 0.3, "segments": []})

    def test_below_the_reference_age_only_the_short_window(self):
        """t5c 6.2: no adult walk; baseline_shifts, then subacute_state / recent_exposure in [min(t_ev), t0]."""
        age, short = 15.0, 3000.0 / 8766.0
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            toy().write(root)
            g, found = ensemble.walk(root, age, REPORTED, 2, 0, rtol=1e-9)
            alone, more = ensemble.walk(root, age, {"bg.sex_female": {"present": True}, "bg.preg": {"present": False},
                                                    "bg.allergen": {"present": False}}, 2, 0)
        self.assertEqual((found, more, g.stopped, alone.stopped), ([], [], {}, {}))
        i = {name: k for k, name in enumerate(g.cells)}
        want = {"d.s": (age ** 2 - (age - short) ** 2) / 2,     # the clock over the short window only (ages 15 - 3000 h .. 15)
                "d.cap": 0.2,                                    # the shift; smoking is part of the adult walk
                "d.hb": 14.0 * math.exp(-0.1),                  # no old-MI event
                "d.scar": 0.0, "d.load": 1.0 - 0.2, "d.germ": 2.0 - 0.5 * 0.2}
        for name, value in want.items():
            np.testing.assert_allclose(g.end[:, i[name]], value, rtol=1e-6, atol=1e-12, err_msg=name)
        np.testing.assert_array_equal(alone.end, alone.start)   # nothing short: the state after the shifts

    def test_analytic_jacobian_walk_and_key(self):
        fp = {"model_combined": "m", "code_combined": "c"}
        same = ensemble.group_key(fp, 60.0, {}, 2, 0, 1e-5, "lu")
        # b23n: the key always carries the Jacobian (default integrate.JACOBIAN); b5: treatments only when given
        self.assertEqual(same, ensemble.group_key(fp, 60.0, {}, 2, 0, 1e-5, "lu", integrate.JACOBIAN, ()))
        self.assertNotEqual(same, ensemble.group_key(fp, 60.0, {}, 2, 0, 1e-5, "lu", "difference"))
        with tempfile.TemporaryDirectory() as tmp:
            a, _ = walk(toy(), Path(tmp) / "model", rtol=1e-9, jacobian="analytic")
            b, _ = walk(toy(), Path(tmp) / "model", rtol=1e-9, jacobian="difference")
        np.testing.assert_allclose(a.end, b.end, rtol=1e-6)

    def test_a_person_leaving_a_domain_stops_by_name(self):
        hb_down = "  - {target: d.hb, role: signed_rate, rate_unit: per_year, weight: -1.0}\n"
        with tempfile.TemporaryDirectory() as tmp:
            g, found = walk(toy(hb_down), Path(tmp) / "model", n=2)
        self.assertEqual(found, [])
        self.assertEqual(sorted(g.stopped), [0, 1])
        text = "\n".join(g.stopped[0])
        self.assertIn("第 0 个人: model/patient_schema/cells.yaml:3: d.hb: 约在 t = ", text)
        self.assertIn("越过 0", text)
        self.assertTrue(np.isnan(g.end).all())

    def test_tolerance_per_cell_from_the_group(self):
        c = toy().load_all().compiled
        start = np.full((3, c.n), np.nan)
        i = c.index()
        start[:, i["d.hb"]] = [10.0, -30.0, 20.0]
        start[:, i["d.cap"]] = [5.0, 5.0, 5.0]
        atol = ensemble.tolerances(c, start, 1e-5)
        self.assertEqual(atol[i["d.hb"]], 1e-5 * 20.0)        # median |value|
        self.assertEqual(atol[i["d.cap"]], 1e-5)              # log-stored: one unit of the logarithm
        self.assertEqual(atol[i["d.load"]], ensemble.integrate.ATOL)   # 0 for everyone


class Repeat(unittest.TestCase):
    def test_cache_and_unreported_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, cache = Path(tmp) / "model", Path(tmp) / "cache"
            first, _ = walk(toy(), root, reported={"bg.sex_female": {"present": True}}, n=6, seed=4, cache_dir=cache)
            second, _ = walk(toy(), root, reported={"bg.sex_female": {"present": True}}, n=6, seed=4, cache_dir=cache)
            other, _ = walk(toy(), root, reported={"bg.sex_female": {"present": True}}, n=6, seed=5, cache_dir=cache)
        self.assertEqual((first.from_cache, second.from_cache), (False, True))
        self.assertEqual(first.digest(), second.digest())
        self.assertNotEqual(first.digest(), other.digest())
        self.assertEqual(len(first.backgrounds), 6)

    def test_same_bytes_under_every_hash_seed(self):
        code = ("import sys; from pathlib import Path; sys.path.insert(0, 'tests/v8'); "
                "from test_ensemble import toy; from v8 import ensemble; root = Path(sys.argv[1]); "
                "g, _ = ensemble.walk(root, 60.0, {}, 4, 11); print(g.digest())")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            toy().write(root)
            env = dict(os.environ, PYTHONPATH=str(REPO))
            digests = {subprocess.run([sys.executable, "-c", code, str(root)], cwd=REPO, capture_output=True, text=True,
                                      check=True, env=dict(env, PYTHONHASHSEED=str(seed))).stdout.strip()
                       for seed in range(12)}
            here, _ = ensemble.walk(root, 60.0, {}, 4, 11)
        self.assertEqual(digests, {here.digest()})


if __name__ == "__main__":
    unittest.main()
