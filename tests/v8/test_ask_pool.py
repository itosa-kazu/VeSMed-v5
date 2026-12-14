"""The entry with the search on several processes (``--workers``) gives the same result, number for number, as on
one: same records, same order of refinements, same posterior and everything after it.  Only times may differ.
Toy model of test_ask (arbitrary numbers, no medical content)."""
from __future__ import annotations

import json
import pickle
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_ask import case_file, toy_root
from v8 import ask, ask_pool, disease, ensemble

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
            note = [n for r in got["2"]["steps"] if r["step"].startswith("4/6") for n in r["notes"]]
            self.assertTrue(any("个人的前推分给 2 个进程" in n for n in note), note)

    def test_steps_2_to_6_on_the_workers_give_the_same_bytes(self):
        """The group (step 2) and the starts (steps 4/6) walked person by person on two workers are, byte for byte,
        the ones walked in this process: arrays, counts, rounding tallies, stops, and the problem the search starts
        from (no group cache, so both walk)."""
        with tempfile.TemporaryDirectory() as tmp:
            root, case = toy_root(tmp), case_file(tmp)
            held = {}
            for w in (1, 2):
                held[w] = {}
                res = ask.run(case, root, 4, 0, (6.0,), 4, None, {}, None, None, workers=w, hold=held[w])
                self.assertIn("problem", held[w], res["steps"])
            one, two = held[1]["problem"], held[2]["problem"]
            g1, g2 = one.start_at.g, two.start_at.g
            self.assertFalse(g1.from_cache or g2.from_cache)
            self.assertEqual(g1.digest(), g2.digest())
            self.assertEqual((g1.stats, g1.snapped, g1.stopped), (g2.stats, g2.snapped, g2.stopped))
            self.assertGreater(g1.stats["steps"], 0)
            s1, s2 = one.start_at.states, two.start_at.states
            self.assertEqual(list(s1), list(s2))
            self.assertTrue(any(not s.problems for s in s1.values()), s1)
            self.assertEqual(pickle.dumps(s1), pickle.dumps(s2))
            for name in ("centre", "basis", "present"):
                self.assertEqual(getattr(one, name).tobytes(), getattr(two, name).tobytes(), name)
            self.assertEqual(one.start_at.input_notes, two.start_at.input_notes)

    def test_a_worker_walker_is_the_entrys(self):
        """The arguments handed to a worker rebuild the entry's walker: every attribute but the model the same."""
        with tempfile.TemporaryDirectory() as tmp:
            dm = disease.load(toy_root(tmp))
            w = ensemble.Walker(dm.model, 20.0, 40.5, {"x": 1}, 3, 7, "gmres", 1e-6, "difference", None)
            again = ensemble.Walker(dm.model, *ask_pool.walker_args(w))
            mine, theirs = vars(w), vars(again)
            self.assertEqual(set(mine), set(theirs))
            for k in mine:
                if k not in ("m", "c", "bg"):
                    self.assertEqual(mine[k], theirs[k], k)
                else:
                    self.assertIs(mine[k], theirs[k], k)


if __name__ == "__main__":
    unittest.main()
