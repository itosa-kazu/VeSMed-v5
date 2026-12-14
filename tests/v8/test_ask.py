"""The entry (``v8.ask``) and the explanation (``v8.explain``) on a toy model: the steps go through, all nine
sections come out, a step that stops carries its words into the explanation.  Fixtures only (arbitrary numbers,
no medical content); nothing here scores a result."""
from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_case_names import model
from v8 import ask, ask_start, explain

LAG = ("onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.5}\n"
       "intensity: {distribution: normal, mean: 0.0, sd: 1.0}\n")
OBS = """\
module_id: obs
observations:
  - observation_id: crea
    name_ja: 血清クレアチニン
    name_en: Serum creatinine
    kind: continuous
    reads: d.g
    unit: mg/dL
    noise: {family: student_t, df: 7.0, on: linear, scale: 5.0}
    delay_h: 0.0
"""
DISEASES = {
    "toy_a": "propensity: {form: log_hazard_per_year, intercept: -2.0}\n",
    "toy_b": "propensity: {form: log_hazard_per_year, intercept: -3.0}\n",
}


def toy_root(tmp: str) -> Path:
    m = model(OBS)   # one check on a cell the background holds (the fixture's own decays to 0)
    m.pops = [line.replace("sd: 0.0", "sd: 0.2") for line in m.pops]   # people differ (the fixture's own are equal)
    for did, text in DISEASES.items():
        m.files[f"diseases/{did}.yaml"] = f"disease_id: {did}\nname_ja: 玩具{did[-1]}\nname_en: Toy {did[-1]}\n" + text + LAG
    root = Path(tmp) / "model"
    m.write(root)
    return root


def case_file(tmp: str, **top) -> Path:
    raw = {"t0_text": "来院時", "age_years": 64, "age_source": "64 歳",
           "findings": [{"observation_id": "crea", "time": {"day": d}, "value": v, "unit": "mg/dL", "source": "s"}
                        for d, v in ((0, 92.0), (1, 95.0))],
           "background": [], "treatments": [], "unmatched": [{"what": "x", "text": "x", "reason": "toy"}]}
    raw.update(top)
    p = Path(tmp) / "case.json"
    p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return p


class Entry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = toy_root(cls.tmp.name)
        cls.out = Path(cls.tmp.name) / "out"
        cls.rc = ask.main([str(case_file(cls.tmp.name)), str(cls.root), "--out", str(cls.out), "--people", "4",
                           "--audit-budget", "4", "--ahead-h", "6"])
        cls.res = json.loads((cls.out / "result.json").read_text(encoding="utf-8"))
        cls.text = (cls.out / "说明.txt").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_step_went_through(self):
        self.assertEqual(self.rc, 0, self.res.get("traceback"))
        self.assertNotIn("crash", self.res)
        self.assertEqual([r["stops"] for r in self.res["steps"]], [[] for _ in self.res["steps"]])
        self.assertEqual([r["step"].split()[0] for r in self.res["steps"]],
                         ["0", "1", "2", "3", "5", "4/6", "7", "8", "9", "身体此刻与往后", "10", "11"])

    def test_the_posterior_sums_to_one_over_what_was_assessed(self):
        total = sum(p for _, p in self.res["posterior"]["ranked"])
        self.assertAlmostEqual(total, 1.0, places=12)
        self.assertEqual(self.res["readings_used"], 2)

    def test_nine_sections(self):
        for title in explain.TITLES:
            self.assertIn(f"【{title}】", self.text)
        self.assertNotIn("这一段写不出来", self.text)
        self.assertIn("急性病都没有", self.text)   # the toy diseases move nothing; the background-only one leads

    def test_the_pairs_bound_carries_both_onset_priors_mass(self):
        """丙1 (DESIGN §6): a pair's bound is log p_sat + log m_a + log m_b, m the mass of each disease's own onset prior
        over its walk's window: here a constant rate e^intercept per year (no covariates) times the lag (median 5 h,
        log_sd 0.5) over [reach, 0), reach the lag's 1 − tol quantile, times the presentation window 168 h (t6d 7.1), so
        log m = intercept − ln 8766 + ln 168 + ln(1 − tol); the same disease twice takes off ln 2! (t6d 7.1), as the
        evidence's own prior does (laplace_glue.Onsets.log_prior)."""
        import re
        from v8 import hypotheses
        rows = {r["key"]: r for r in self.res["search"]["rows"]}
        m = {d: float(DISEASES[d].split("intercept: ")[1].split("}")[0]) - math.log(8766.0) + math.log(168.0)
             + math.log(1.0 - hypotheses.TOL) for d in DISEASES}
        for a, b in (("toy_a", "toy_a"), ("toy_a", "toy_b"), ("toy_b", "toy_b")):
            why = [w for w in rows[f"{a}+{b}"]["why"] if w.startswith("上界：")]
            self.assertEqual(len(why), 1, rows[f"{a}+{b}"]["why"])
            got = float(re.search(r"log m (\S+)$", why[0]).group(1))
            self.assertAlmostEqual(got, m[a] + m[b] - (math.log(2.0) if a == b else 0.0), delta=2e-4)

    def test_unassessed_words_carried_as_they_are(self):
        rows = {r["key"]: r for r in self.res["search"]["rows"]}
        for k in self.res["search"]["unassessed"]:
            for why in rows[k]["why"]:
                self.assertIn(why, self.text)


class BeforeTheTrajectory(unittest.TestCase):
    """q6 第 2 条 (写法约定 t6d 6.2 新子条): at 20 years the people's walk starts at presentation (t_traj_start = 0 h);
    a finding a day earlier and every disease's earliest onset (its lag's reach, before 0 h) take the state held at
    that start: every step goes through with a note, and every hypothesis is built (before: step 4/6 stopped)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = toy_root(cls.tmp.name)
        out = Path(cls.tmp.name) / "out"
        findings = [{"observation_id": "crea", "time": {"day": d}, "value": v, "unit": "mg/dL", "source": "s"}
                    for d, v in ((-1, 90.0), (0, 92.0), (1, 95.0))]
        cls.rc = ask.main([str(case_file(cls.tmp.name, age_years=20, age_source="20 歳", findings=findings)), str(root),
                           "--out", str(out), "--people", "4", "--audit-budget", "4", "--ahead-h", "6"])
        cls.res = json.loads((out / "result.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_step_goes_through_and_says_the_findings_were_earlier(self):
        self.assertEqual(self.rc, 0, self.res.get("traceback"))
        self.assertEqual([r["stops"] for r in self.res["steps"]], [[] for _ in self.res["steps"]])
        notes = [n for r in self.res["steps"] for n in r["notes"] if "早于病前轨迹起点" in n]
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("有 1 个所见时刻早于病前轨迹起点 0 h（最早 -24 h）", notes[0])
        self.assertEqual(self.res["readings_used"], 3)

    def test_every_hypothesis_is_built(self):
        rows = self.res["search"]["rows"]
        self.assertTrue(any(r["key"] == "toy_a" for r in rows))
        self.assertEqual([r for r in rows if r["level"] == "failed" or any("建不起来" in w for w in r["why"])], [])


class UnevenTrajectoryStarts(unittest.TestCase):
    """t6e 6.2 「多人团的轨迹起点不齐」 (工头 12-15 08:10 第 3 处): below the reference age the people's short windows
    start at different hours (here made so: person k's walk starts 2 (k + 1) h before presentation); the case does
    not stop: each person is held at their own start, the group's common start is the earliest of them (-8 h), and a
    finding before it reads the state and inputs held there (before: step 4/6 stopped on the uneven starts)."""

    @classmethod
    def setUpClass(cls):
        from unittest import mock
        from v8 import ensemble
        cls.tmp = tempfile.TemporaryDirectory()
        root = toy_root(cls.tmp.name)
        out = Path(cls.tmp.name) / "out"
        findings = [{"observation_id": "crea", "time": {"day": d}, "value": v, "unit": "mg/dL", "source": "s"}
                    for d, v in ((-1, 90.0), (0, 92.0), (1, 95.0))]
        real = ensemble.Walker.prepare

        def uneven(self, people, k):
            plan, items, found = real(self, people, k)
            plan[2].t_start = plan[2].t_end - 2.0 * (k + 1)
            return plan, items, found
        with mock.patch.object(ensemble.Walker, "prepare", uneven):
            cls.rc = ask.main([str(case_file(cls.tmp.name, age_years=15, age_source="15 歳", findings=findings)),
                               str(root), "--out", str(out), "--people", "4", "--audit-budget", "4", "--ahead-h", "6"])
        cls.res = json.loads((out / "result.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_no_stop_and_the_group_starts_at_the_earliest(self):
        self.assertEqual(self.rc, 0, self.res.get("traceback"))
        self.assertEqual([r["stops"] for r in self.res["steps"]], [[] for _ in self.res["steps"]])
        notes = [n for r in self.res["steps"] for n in r["notes"]]
        self.assertTrue(any("有 1 个所见时刻早于病前轨迹起点 -8 h（最早 -24 h）" in n for n in notes), notes)
        self.assertTrue(any("起点不齐" in n and "-8 h" in n for n in notes), notes)

    def test_every_hypothesis_is_built(self):
        rows = self.res["search"]["rows"]
        self.assertTrue(any(r["key"] == "toy_a" for r in rows))
        self.assertEqual([r for r in rows if r["level"] == "failed" or any("建不起来" in w for w in r["why"])], [])


class Stops(unittest.TestCase):
    def test_no_age_stops_by_name_and_the_words_reach_the_explanation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = toy_root(tmp)
            out = Path(tmp) / "out"
            ask.main([str(case_file(tmp, age_years=None, age_source=None)), str(root), "--out", str(out)])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            text = (out / "说明.txt").read_text(encoding="utf-8")
        stops = [w for r in res["steps"] for w in r["stops"]]
        self.assertTrue(stops)
        self.assertIn("年龄读不到", stops[0])
        self.assertIn(stops[0], text)
        for title in explain.TITLES:
            self.assertIn(f"【{title}】", text)
        self.assertIn("没有算出来", text)

    def test_an_age_not_above_zero_stops_by_name(self):
        """q6 第 10 条 (写法约定 t6d 6.4 第 1 条): 「每份病例必须给出就诊年龄（age_t0 > 0，缺就诊年龄或 <= 0 停下报错）」."""
        for age in (0, -3.5):
            with tempfile.TemporaryDirectory() as tmp:
                root = toy_root(tmp)
                out = Path(tmp) / "out"
                ask.main([str(case_file(tmp, age_years=age)), str(root), "--out", str(out)])
                res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            stops = [w for r in res["steps"] for w in r["stops"]]
            self.assertEqual(len(stops), 1, stops)
            self.assertIn("年龄读不到", stops[0])
            self.assertIn(f"要 > 0，写的是 {age!r}", stops[0])
            self.assertIn("6.4 第 1 条", stops[0])

    def test_a_treatment_without_a_start_reads_with_the_ages(self):
        """t6c 8 第 2 条 start_h: null: the entry passes the presentation age and the reference age to
        treatment.read, so step 1 reads it (before, it stopped: the start needs both ages)."""
        tx = [{"treatment_id": "drug_a", "start": None, "stop": None, "source": "a"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = toy_root(tmp)
            out = Path(tmp) / "out"
            ask.main([str(case_file(tmp, treatments=tx)), str(root), "--out", str(out), "--people", "4",
                      "--audit-budget", "4", "--ahead-h", "6"])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
        step1 = [r for r in res["steps"] if r["step"].startswith("1 ")]
        self.assertEqual([r["stops"] for r in step1], [[]], res.get("traceback"))


class Coordinates(unittest.TestCase):
    def test_every_person_is_centre_plus_basis_times_their_v(self):
        rng = np.random.default_rng(0)

        class G:   # the fields ``coordinates`` reads
            n, stopped, cells = 5, {}, ("p", "q", "r")
            end = rng.normal(size=(5, 3))
            present = np.ones((5, 3), bool)
        co, why = ask_start.coordinates(G)
        self.assertEqual(why, [])
        np.testing.assert_allclose(co.centre + co.v_people @ co.basis.T, G.end, atol=1e-12)
        np.testing.assert_allclose(co.v_people.mean(axis=0), 0.0, atol=1e-12)
        np.testing.assert_allclose(np.cov(co.v_people.T), co.v_cov, atol=1e-12)


if __name__ == "__main__":
    unittest.main()
