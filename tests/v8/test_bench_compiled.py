"""The bench's fake system, written as model files, reads clean and walks 50 years + 7 days (small size only)."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import bench_compiled
from v8 import absent, integrate
from v8.flux_compile import HOURS_PER_YEAR, load

REPO = Path(__file__).resolve().parents[2]


class Small(unittest.TestCase):
    def test_forty_cells_clean_and_finite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = bench_compiled.course(Path(tmp) / "model", 40, 1, "lu")
        self.assertNotIn("problems", out, out)
        self.assertEqual(out["chronic_stopped"], [])
        self.assertEqual(out["acute_stopped"], [])
        self.assertTrue(out["final_finite"])


class WithAlgebra(unittest.TestCase):
    def test_forty_cells_with_derived_and_networks_clean_and_finite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = bench_compiled.course(Path(tmp) / "model", 40, 1, "lu", "analytic", True)
        self.assertNotIn("problems", out, out)
        self.assertEqual((out["derived"], out["blocks"]), (2, 4))
        self.assertEqual((out["chronic_stopped"], out["acute_stopped"]), ([], []))
        self.assertTrue(out["final_finite"])

    def test_same_end_state_twice_and_under_every_hash_seed(self):
        digests = {algebra_digest() for _ in range(2)}
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO), str(REPO / "tests" / "v8")]))
        code = "import test_bench_compiled as t; print(t.algebra_digest())"
        for seed in range(12):
            out = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=REPO,
                                 env=dict(env, PYTHONHASHSEED=str(seed)), capture_output=True, text=True, check=True)
            digests.add(out.stdout.strip())
        self.assertEqual(len(digests), 1, digests)


def algebra_digest() -> str:
    """Compile fingerprint and end state of the 40-cell bench system with derived quantities and networks, 1 year, analytic Jacobian."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        info = bench_compiled.write_model(root, 40, 3)
        bench_compiled.write_algebra(root, 40, 3)
        c = load(root).compiled
    y, present, _ = absent.initial_state(c, info["start"])
    r = integrate.run(c, y, present, 0.0, HOURS_PER_YEAR, inputs0={"bg.bench_exposure": 1.0, "input.bench_abx": 0.0},
                      jacobian="analytic")
    assert r.stopped == [], r.stopped
    h = hashlib.sha256(c.digest().encode())
    h.update(np.ascontiguousarray(r.y_end).tobytes())
    return h.hexdigest()


if __name__ == "__main__":
    unittest.main()
