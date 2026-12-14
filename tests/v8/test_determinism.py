"""Reading the same files gives the same bytes under every hash seed (PYTHONHASHSEED=0..11)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SEEDS = range(12)


def write_fixture(root: Path) -> None:
    (root / "s").mkdir(parents=True)
    rows = "\n".join(f"  - name: d{i % 3}.v{i:03d}\n    unit: u\n    k: {i}e-3\n    flag: no" for i in range(60))
    (root / "s" / "one.yaml").write_text("variables:\n" + rows + "\n  - name: d0.v000\n", encoding="utf-8")
    (root / "two.yaml").write_text("variables:\n  - name: d0.v001\n    k: 1\n    k: 2\n", encoding="utf-8")
    (root / "bad.yaml").write_text("a:\n\tb: 1\n", encoding="utf-8")
    (root / "patient_schema").mkdir()
    cells = "".join(f"  - {{name: c{i % 4}.v{i:03d}, name_ja: セル{i}, name_en: Cell {i}, unit: u, "
                    f"scale: {('linear', 'log', 'log_capacity', 'signed')[i % 4]}, "
                    f"category: {('volume', 'load', 'capacity', 'balance')[i % 4]}}}\n" for i in range(40))
    pops = "".join(f"    - {{name: c{i % 4}.v{i:03d}, mean: {i}e-1, sd: 0.{i % 7}, "
                   f"loadings: {{ax_{i % 3}: {i % 5 - 2}, ax_{(i + 1) % 3}: 0.5}}}}\n" for i in range(0, 40, 2))
    axes = "".join(f"    - {{axis_id: ax_{k}, name_ja: 軸{k}, name_en: Axis {k}}}\n" for k in (2, 0, 1))
    (root / "patient_schema" / "cells.yaml").write_text("variables:\n" + cells, encoding="utf-8")
    (root / "patient_schema" / "pop.yaml").write_text(
        "population:\n  reference_age_years: 20.0\n  axes:\n" + axes + "  variables:\n" + pops, encoding="utf-8")


def run_probe(root: Path, seed: int) -> str:
    env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONPATH=str(REPO))
    out = subprocess.run([sys.executable, str(REPO / "tests" / "v8" / "_probe.py"), str(root)], cwd=REPO, env=env,
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


class Determinism(unittest.TestCase):
    def test_same_digest_under_every_hash_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            write_fixture(root)
            digests = {seed: run_probe(root, seed) for seed in SEEDS}
            self.assertEqual(len(set(digests.values())), 1, digests)
            self.assertEqual(len(next(iter(digests.values()))), 64)


if __name__ == "__main__":
    unittest.main()
