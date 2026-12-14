"""The entry with the search on several processes (``--workers``) gives the same result, number for number, as on
one: same records, same order of refinements, same posterior and everything after it.  Only times may differ.
Toy model of test_ask (arbitrary numbers, no medical content)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from test_ask import case_file, toy_root
from v8 import ask

TIMES = {"seconds", "seconds_total", "starts_seconds", "steps", "group", "notes"}


def strip(x):
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if k not in TIMES}
    if isinstance(x, list):
        return [strip(v) for v in x]
    return x


class Workers(unittest.TestCase):
    def test_two_processes_give_what_one_gives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, case = toy_root(tmp), case_file(tmp)
            got = {}
            for w in ("1", "2"):
                out = Path(tmp) / f"out{w}"
                rc = ask.main([str(case), str(root), "--out", str(out), "--people", "4", "--audit-budget", "4",
                               "--ahead-h", "6", "--workers", w])
                got[w] = json.loads((out / "result.json").read_text(encoding="utf-8"))
                self.assertEqual(rc, 0, got[w].get("traceback"))
            self.assertGreater(len(got["1"]["search"]["rows"]), 3)
            self.assertEqual(strip(got["1"]["search"]["rows"]), strip(got["2"]["search"]["rows"]))
            self.assertEqual(strip(got["1"]), strip(got["2"]))
            note = [n for r in got["2"]["steps"] if r["step"].startswith("7") for n in r["notes"]]
            self.assertTrue(any("2 个进程" in n for n in note), note)
            # steps 8-11's walks went to the same two workers, and those steps ran to the end
            note = [n for r in got["2"]["steps"] if r["step"].startswith("11") for n in r["notes"]]
            self.assertTrue(any("8 到 11 步的" in n and "分给 2 个进程" in n for n in note), note)
            self.assertNotIn("8 到 11 步", " ".join(n for r in got["1"]["steps"] for n in r["notes"]))
            self.assertGreater(got["2"]["audit"]["n"], 0)
            self.assertTrue(got["2"]["now"] and got["2"]["ahead"], got["2"].keys())


if __name__ == "__main__":
    unittest.main()
