"""The extraction session (case_extract) with a stand-in for the command line: what its directory holds, that it is
called once with v7's model and a new session, and that a result that does not parse is recorded as it is and
not retried.  No model is called."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from test_case_io import N
from v8 import case_extract as X


class Runner:
    """Stands in for subprocess.run: writes ``body`` as case.json (None: writes nothing) and counts calls."""

    def __init__(self, body: str | None, stdout: str = '{"conversation_id": "c1", "response": "写了 1 条"}'):
        self.body, self.stdout, self.calls = body, stdout, []

    def __call__(self, cmd, cwd, **kw):
        self.calls.append((cmd, cwd, kw))
        if self.body is not None:
            (Path(cwd) / X.RESULT).write_bytes(self.body.encode("utf-8"))
        return SimpleNamespace(returncode=0, stdout=self.stdout, stderr="")


GOOD = json.dumps({"t0_text": "来院時", "age_years": 50, "findings": [
    {"observation_id": "crea", "time": {"day": 0}, "value": 1.2, "unit": "mg/dL", "source": "s"}],
    "background": [], "treatments": [], "unmatched": []}, ensure_ascii=False)


class Session(unittest.TestCase):
    def run_with(self, runner):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name) / "抽取"
        return X.extract("原文", N, work, run=runner), work

    def test_directory_and_command(self):
        r = Runner(GOOD)
        got, work = self.run_with(r)
        self.assertTrue(got.ok)
        self.assertEqual((got.conversation_id, got.reply), ("c1", "写了 1 条"))
        self.assertEqual(sorted(p.name for p in work.iterdir()),
                         sorted([X.CASE_FILE, "抽取规矩.md", "prompt.md", "检查表.md", "背景表.md", "治疗表.md",
                                 X.RESULT, "agy.raw.json", "agy.stderr.txt", "agy.meta.json"]))
        self.assertEqual((work / X.CASE_FILE).read_text(encoding="utf-8"), "原文")
        self.assertEqual(len(r.calls), 1)
        cmd, cwd, _ = r.calls[0]
        self.assertEqual(cwd, str(work))
        self.assertEqual(cmd[cmd.index("--model") + 1], X.AGY_MODEL)
        self.assertEqual(cmd[cmd.index("--settings") + 1], X.AGY_DENY)
        self.assertIn("-p", cmd)
        for flag in ("--conversation", "--continue", "-c", "-r", "--resume", "--dangerously-skip-permissions"):
            self.assertNotIn(flag, cmd)
        self.assertEqual(got.raw["findings"][0]["observation_id"], "crea")

    def test_unparsable_result_recorded_as_is_and_not_retried(self):
        r = Runner('{"findings": [')
        got, work = self.run_with(r)
        self.assertFalse(got.ok)
        self.assertEqual(len(r.calls), 1)
        self.assertIn("解析不了", got.why)
        self.assertEqual((work / X.RESULT).read_text(encoding="utf-8"), '{"findings": [')
        meta = json.loads((work / "agy.meta.json").read_text(encoding="utf-8"))
        self.assertFalse(meta["ok"])

    def test_no_result(self):
        r = Runner(None, stdout="not json")
        got, work = self.run_with(r)
        self.assertEqual((got.ok, got.why, len(r.calls)), (False, f"没有交回 {X.RESULT}", 1))
        self.assertEqual((work / "agy.raw.json").read_text(encoding="utf-8"), "not json")

    def test_runner_that_cannot_start(self):
        def broken(cmd, cwd, **kw):
            raise FileNotFoundError("agy.exe")
        got, _ = self.run_with(broken)
        self.assertFalse(got.ok)
        self.assertIn("FileNotFoundError", got.why)


if __name__ == "__main__":
    unittest.main()
