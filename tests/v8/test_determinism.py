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
