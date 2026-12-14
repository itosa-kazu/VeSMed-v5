"""v8 files are stored without line-ending conversion, so fingerprints over disk bytes match git."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PATHS = ("v8", "tests/v8")


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True).stdout


class LineEndings(unittest.TestCase):
    def tracked(self) -> list[str]:
        return git("ls-files", "-z", "--", *PATHS).decode("utf-8").split("\0")[:-1]

    def test_attribute_text_is_unset(self):
        files = self.tracked()
        self.assertTrue(files, "no v8 files are tracked yet")
        out = git("check-attr", "-z", "text", "--", *files).decode("utf-8").split("\0")[:-1]
        values = dict(zip(out[0::3], out[2::3]))
        self.assertEqual({f: values[f] for f in files}, {f: "unset" for f in files})

    def test_working_tree_bytes_equal_head(self):
        changed = set(git("diff", "--name-only", "-z", "HEAD", "--", *PATHS).decode("utf-8").split("\0"))
        for rel in self.tracked():
            if rel in changed:
                continue
            self.assertEqual((REPO / rel).read_bytes(), git("show", f"HEAD:{rel}"), rel)

    def test_fresh_checkout_bytes_equal_blob(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp).as_posix() + "/"
            files = self.tracked()
            git("checkout-index", f"--prefix={prefix}", "--", *files)
            for rel in files:
                self.assertEqual((Path(tmp) / rel).read_bytes(), git("cat-file", "blob", f":{rel}"), rel)


if __name__ == "__main__":
    unittest.main()
