"""v8 fingerprints: same bytes -> same digests; a changed, added or removed file is named."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from v8 import manifest


class Manifest(unittest.TestCase):
    def test_same_twice_and_changes_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            (root / "s").mkdir(parents=True)
            (root / "s" / "a.yaml").write_bytes(b"a: 1\n")
            (root / "b.yaml").write_bytes(b"b: 2\n")
            first = manifest.build(root)
            self.assertEqual(manifest.dumps(first), manifest.dumps(manifest.build(root)))
            self.assertEqual(sorted(first["model_files"]), ["b.yaml", "s/a.yaml"])
            self.assertIn("manifest.py", first["code_files"])
            self.assertEqual(manifest.compare(first, manifest.build(root)), [])
            saved = json.loads(manifest.dumps(first))
            (root / "s" / "a.yaml").write_bytes(b"a: 1\r\n")  # one byte of line ending is a change
            (root / "b.yaml").unlink()
            (root / "c.yaml").write_bytes(b"c: 3\n")
            now = manifest.build(root)
            self.assertNotEqual(now["model_combined"], first["model_combined"])
            self.assertEqual(now["code_combined"], first["code_combined"])
            lines = manifest.compare(saved, now)
            self.assertEqual([ln.split(": ")[0] for ln in lines],
                             ["模型文件 b.yaml", "模型文件 c.yaml", "模型文件 s/a.yaml"])
            self.assertIn("现在没有了", lines[0])
            self.assertIn("新多出来的", lines[1])
            self.assertIn("内容变了", lines[2])

    def test_combined_is_order_free(self):
        self.assertEqual(manifest.combined({"b": "2", "a": "1"}), manifest.combined({"a": "1", "b": "2"}))


if __name__ == "__main__":
    unittest.main()
