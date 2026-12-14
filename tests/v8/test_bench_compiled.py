"""The bench's fake system, written as model files, reads clean and walks 50 years + 7 days (small size only)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import bench_compiled


class Small(unittest.TestCase):
    def test_forty_cells_clean_and_finite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = bench_compiled.course(Path(tmp) / "model", 40, 1, "lu")
        self.assertNotIn("problems", out, out)
        self.assertEqual(out["chronic_stopped"], [])
        self.assertEqual(out["acute_stopped"], [])
        self.assertTrue(out["final_finite"])


if __name__ == "__main__":
    unittest.main()
