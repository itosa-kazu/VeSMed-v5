"""Card 15 item 1: any refused case entry (top / findings / background / treatments / unmatched) stops both the new
s12 path and the old ask path by name with exit code ``case_io.EXIT_CASE_REFUSED`` (6), without quoting ``source``."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_ask import toy_root
from v8 import ask, case_io, case_names, disease, s12


def _write_case(tmp: str, payload: dict, filename: str = "case.json") -> Path:
    p = Path(tmp) / filename
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return p


def _base_case(**overrides) -> dict:
    raw = {
        "t0_text": "来院時",
        "age_years": 64,
        "age_source": "64歳男性原文秘密句",
        "findings": [
            {
                "observation_id": "crea",
                "time": {"day": 0},
                "value": 92.0,
                "unit": "mg/dL",
                "source": "Cr 92 mg/dL 原文句",
            },
            {
                "observation_id": "crea",
                "time": {"day": 1},
                "value": 95.0,
                "unit": "mg/dL",
                "source": "翌日 Cr 95 mg/dL 原文句",
            },
        ],
        "background": [
            {"name": "bg.sex_female", "present": False, "source": "男性原文句"},
        ],
        "treatments": [
            {"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose": 40.0, "dose_unit": "mg", "source": "薬A"},
        ],
        "unmatched": [
            {"what": "某記載", "text": "未収載の原文記述", "reason": "表にない"},
        ],
    }
    raw.update(overrides)
    return raw


class TestCaseStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = toy_root(cls.tmp.name)
        cls.dm = disease.load(cls.root)
        cls.names = case_names.load(cls.root)
        cls.observations = cls.names.observations.entries

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_exit_code_constant_is_six(self):
        self.assertEqual(case_io.EXIT_CASE_REFUSED, 6)

    def test_treatment_dose_text_stops_new_and_old_paths_by_name(self):
        secret_src = "治療原文秘密文_絶対に出さない_tx"
        payload = _base_case(
            treatments=[
                {
                    "treatment_id": "drug_a",
                    "start": {"day": 0},
                    "stop": None,
                    "dose_text": "两片",
                    "source": secret_src,
                }
            ]
        )
        with tempfile.TemporaryDirectory() as sub:
            cpath = _write_case(sub, payload)

            # 1) New path via ask.main(..., "--search", "s12")
            out_s12 = Path(sub) / "out_s12"
            rc_s12 = ask.main([str(cpath), str(self.root), "--out", str(out_s12), "--search", "s12"])
            res_s12 = json.loads((out_s12 / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_s12, case_io.EXIT_CASE_REFUSED)
            s = res_s12["s12"]
            self.assertEqual(s["exit_code"], case_io.EXIT_CASE_REFUSED)
            self.assertNotIn("pre_base", s)
            self.assertNotIn("posterior", s)
            cs_s12 = s["case_stop"]
            self.assertEqual(cs_s12["stop_names"], [case_io.CASE_RX_REFUSED])
            self.assertEqual(cs_s12["section_counts"], {"treatments": 1})
            self.assertEqual(len(cs_s12["items"]), 1)
            self.assertEqual(cs_s12["items"][0]["section"], "treatments")
            self.assertEqual(cs_s12["items"][0]["index"], 0)
            self.assertEqual(cs_s12["items"][0]["name"], "drug_a")
            self.assertEqual(cs_s12["items"][0]["fields"], ["dose_text"])
            self.assertNotIn("source", cs_s12["items"][0])
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_RX_REFUSED}"], 1)
            self.assertEqual(s["counts"]["case_refused_treatments"], 1)
            self.assertEqual(s["counts"]["case_refused_findings"], 0)
            self.assertEqual(s["counts"]["case_refused_background"], 0)
            for piece in (
                case_io.CASE_RX_REFUSED,
                "treatments[0]",
                "dose_text",
                "raw_dose_note",
                "把字段 `dose_text` 改名为 `raw_dose_note`，值原样不动",
            ):
                self.assertIn(piece, s["stop"])
            self.assertNotIn(secret_src, s["stop"])
            self.assertNotIn(secret_src, json.dumps(cs_s12, ensure_ascii=False))

            # Direct s12.run agrees
            direct_res: dict = {}
            direct_words = s12.run(self.dm, direct_res, cpath, self.names, self.observations)
            self.assertEqual(direct_res["s12"]["exit_code"], case_io.EXIT_CASE_REFUSED)
            self.assertEqual(direct_words, s["stop"])

            # 2) Old path via ask.main
            out_old = Path(sub) / "out_old"
            rc_old = ask.main([str(cpath), str(self.root), "--out", str(out_old), "--people", "4", "--audit-budget", "4"])
            res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_old, case_io.EXIT_CASE_REFUSED)
            self.assertNotIn("group", res_old)
            self.assertNotIn("posterior", res_old)
            # section1 and counts are written before stopping so the case report still lists refused entries
            self.assertIn("section1", res_old)
            self.assertEqual(res_old["counts"]["refused_treatments"], 1)
            cs_old = res_old["case_stop"]
            self.assertEqual(cs_old["exit_code"], case_io.EXIT_CASE_REFUSED)
            self.assertEqual(cs_old["stop_names"], [case_io.CASE_RX_REFUSED])
            self.assertEqual(cs_old["items"], cs_s12["items"])
            self.assertNotIn(secret_src, json.dumps(cs_old, ensure_ascii=False))
            step1 = [r for r in res_old["steps"] if r["step"].startswith("1 ")]
            self.assertEqual(len(step1), 1)
            self.assertEqual(step1[0]["stops"], [s["stop"]])
            self.assertNotIn(secret_src, step1[0]["stops"][0])

            # Crash exit code 1 still takes priority over case_stop exit code 6
            out_crash = Path(sub) / "out_crash"

            def boom(*args, **kwargs):
                res_arg = args[7]
                res_arg["case_stop"] = {"exit_code": case_io.EXIT_CASE_REFUSED}
                raise RuntimeError("boom")

            with mock.patch.object(ask, "run", side_effect=boom):
                rc_crash = ask.main([str(cpath), str(self.root), "--out", str(out_crash)])
            self.assertEqual(rc_crash, 1)

    def test_finding_background_top_and_unmatched_refusals_stop_by_their_own_names(self):
        cases = [
            (
                "finding_bad_unit",
                _base_case(
                    findings=[
                        {
                            "observation_id": "crea",
                            "time": {"day": 0},
                            "value": 1.2,
                            "unit": "mmol/L",
                            "source": "所見秘密原文_find",
                        }
                    ]
                ),
                case_io.CASE_FINDING_REFUSED,
                "findings",
                "findings[0]",
                ["unit"],
                "所見秘密原文_find",
            ),
            (
                "background_unknown_name",
                _base_case(
                    background=[
                        {
                            "name": "bg.not_in_table",
                            "present": True,
                            "source": "背景秘密原文_bg",
                        }
                    ]
                ),
                case_io.CASE_BACKGROUND_REFUSED,
                "background",
                "background[0]",
                ["name"],
                "背景秘密原文_bg",
            ),
            (
                "top_unknown_key",
                _base_case(extra_top_key="頂層余分値"),
                case_io.CASE_TOP_REFUSED,
                "top",
                "top extra_top_key",
                ["extra_top_key"],
                "64歳男性原文秘密句",
            ),
            (
                "unmatched_extra_field",
                _base_case(
                    unmatched=[
                        {
                            "what": "痰塗抹",
                            "text": "unmatched秘密原文_unm",
                            "reason": "表にない",
                            "extra_key": 123,
                        }
                    ]
                ),
                case_io.CASE_UNMATCHED_REFUSED,
                "unmatched",
                "unmatched[0]",
                ["extra_key"],
                "unmatched秘密原文_unm",
            ),
        ]

        with tempfile.TemporaryDirectory() as sub:
            for tag, payload, want_stop, want_sec, want_where, want_fields, secret in cases:
                with self.subTest(tag=tag):
                    ci = case_io.read(payload, self.names)
                    if want_sec == "unmatched":
                        self.assertEqual(ci.unmatched, [])
                        self.assertEqual(ci.notes, [])
                    cs = case_io.case_stop(ci)
                    self.assertIsNotNone(cs)
                    assert cs is not None
                    self.assertEqual(cs.stop_names, (want_stop,))
                    self.assertEqual(cs.section_counts, {want_sec: 1})
                    self.assertEqual(cs.items[0]["fields"], want_fields)
                    self.assertIn(want_stop, cs.words)
                    self.assertIn(want_where, cs.words)
                    self.assertIn(case_io.GENERAL_FIX_ADVICE, cs.words)
                    self.assertNotIn(secret, cs.words)

                    cpath = _write_case(sub, payload, f"{tag}.json")
                    res_s12: dict = {}
                    s12.run(self.dm, res_s12, cpath, self.names, self.observations)
                    self.assertEqual(res_s12["s12"]["exit_code"], case_io.EXIT_CASE_REFUSED)
                    self.assertEqual(res_s12["s12"]["case_stop"]["stop_names"], [want_stop])
                    self.assertEqual(res_s12["s12"]["counts"][f"case_stop_{want_stop}"], 1)

                    out_old = Path(sub) / f"old_{tag}"
                    rc_old = ask.main([str(cpath), str(self.root), "--out", str(out_old)])
                    res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
                    self.assertEqual(rc_old, case_io.EXIT_CASE_REFUSED)
                    self.assertEqual(res_old["case_stop"]["stop_names"], [want_stop])
                    self.assertEqual(res_old["case_stop"]["exit_code"], case_io.EXIT_CASE_REFUSED)

    def test_convention_section8_treatment_errors_report_fields_and_stop(self):
        payload = _base_case(
            treatments=[
                {
                    "treatment_id": "drug_a",
                    "start": {"day": 0},
                    "stop": None,
                    "dose": 1.0,
                    "dose_unit": "g",
                    "source": "s1",
                },
                {
                    "treatment_id": "drug_a",
                    "start": {"day": 0},
                    "stop": {"hour": 6},
                    "stop_unreported": True,
                    "source": "s2",
                },
                {
                    "treatment_id": "drug_a",
                    "start": {"day": 0},
                    "stop": None,
                    "dose": 40.0,
                    "relative_dose": 1.0,
                    "source": "s3",
                },
            ]
        )
        ci = case_io.read(payload, self.names)
        cs = case_io.case_stop(ci)
        self.assertIsNotNone(cs)
        assert cs is not None
        self.assertEqual(cs.stop_names, (case_io.CASE_RX_REFUSED,))
        self.assertEqual(cs.stop_counts, {case_io.CASE_RX_REFUSED: 3})
        self.assertEqual([it["fields"] for it in cs.items], [["dose_unit"], ["stop_unreported"], ["relative_dose"]])

    def test_multiple_sections_keep_canonical_order_deduplicate_and_count_each(self):
        payload = _base_case(
            unknown_top_a=1,
            findings=[
                {"observation_id": "crea", "time": {"day": 0}, "value": 1.0, "unit": "bad_u1", "source": "f1"},
                {"observation_id": "no_such_obs", "time": {"day": 1}, "value": 1.0, "unit": None, "source": "f2"},
            ],
            background=[
                {"name": "bg.no_such", "present": True, "source": "b1"},
            ],
            treatments=[
                {"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose_text": "1錠", "source": "t1"},
                {"treatment_id": "no_such_tx", "start": {"day": 0}, "stop": None, "source": "t2"},
                {"treatment_id": "drug_a", "start": {"day": 0}, "source": "t3"},
            ],
            unmatched=[
                {"what": "u1", "text": "txt1", "extra_u": True},
                {"what": "u2"},
            ],
        )
        ci = case_io.read(payload, self.names)
        cs = case_io.case_stop(ci)
        self.assertIsNotNone(cs)
        assert cs is not None
        want_order = (
            case_io.CASE_TOP_REFUSED,
            case_io.CASE_FINDING_REFUSED,
            case_io.CASE_BACKGROUND_REFUSED,
            case_io.CASE_RX_REFUSED,
            case_io.CASE_UNMATCHED_REFUSED,
        )
        self.assertEqual(cs.stop_names, want_order)
        self.assertEqual(
            cs.section_counts,
            {"top": 1, "findings": 2, "background": 1, "treatments": 3, "unmatched": 2},
        )

        with tempfile.TemporaryDirectory() as sub:
            cpath = _write_case(sub, payload)
            res_s12: dict = {}
            s12.run(self.dm, res_s12, cpath, self.names, self.observations)
            s = res_s12["s12"]
            self.assertEqual(s["exit_code"], case_io.EXIT_CASE_REFUSED)
            self.assertEqual(s["case_stop"]["stop_names"], list(want_order))
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_TOP_REFUSED}"], 1)
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_FINDING_REFUSED}"], 2)
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_BACKGROUND_REFUSED}"], 1)
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_RX_REFUSED}"], 3)
            self.assertEqual(s["counts"][f"case_stop_{case_io.CASE_UNMATCHED_REFUSED}"], 2)
            self.assertEqual(s["counts"]["case_refused_findings"], 2)
            self.assertEqual(s["counts"]["case_refused_background"], 1)
            self.assertEqual(s["counts"]["case_refused_treatments"], 3)

            out_old = Path(sub) / "out_old"
            rc_old = ask.main([str(cpath), str(self.root), "--out", str(out_old)])
            res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_old, case_io.EXIT_CASE_REFUSED)
            self.assertEqual(res_old["case_stop"]["stop_names"], list(want_order))
            self.assertEqual(
                res_old["case_stop"]["section_counts"],
                {"top": 1, "findings": 2, "background": 1, "treatments": 3, "unmatched": 2},
            )

    def test_age_stop_keeps_priority_words_and_exit_code(self):
        payload = _base_case(
            age_years=0,
            treatments=[{"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose_text": "两片", "source": "s"}],
        )
        with tempfile.TemporaryDirectory() as sub:
            cpath = _write_case(sub, payload)
            res_s12: dict = {}
            words_s12 = s12.run(self.dm, res_s12, cpath, self.names, self.observations)
            self.assertEqual(res_s12["s12"]["exit_code"], s12.EXIT_SCENARIO_B)
            self.assertIn("年龄读不到", words_s12)
            self.assertNotIn("case_stop", res_s12["s12"])

            out_old = Path(sub) / "out_old"
            rc_old = ask.main([str(cpath), str(self.root), "--out", str(out_old)])
            res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_old, 0)
            self.assertNotIn("case_stop", res_old)
            stops = [w for r in res_old["steps"] for w in r["stops"]]
            self.assertEqual(len(stops), 1)
            self.assertIn("年龄读不到", stops[0])

    def test_all_accepted_case_returns_none_and_both_paths_keep_previous_behavior(self):
        payload = _base_case()
        ci = case_io.read(payload, self.names)
        self.assertEqual(ci.refused, [])
        self.assertIsNone(case_io.case_stop(ci))

        with tempfile.TemporaryDirectory() as sub:
            cpath = _write_case(sub, payload)

            out_s12 = Path(sub) / "out_s12"
            rc_s12 = ask.main([str(cpath), str(self.root), "--out", str(out_s12), "--search", "s12"])
            res_s12 = json.loads((out_s12 / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_s12, s12.EXIT_NOT_BUILT)
            self.assertNotIn("case_stop", res_s12["s12"])
            self.assertEqual(res_s12["s12"]["stopped_at"], "12.3")

            out_old = Path(sub) / "out_old"
            rc_old = ask.main(
                [str(cpath), str(self.root), "--out", str(out_old), "--people", "4", "--audit-budget", "4", "--ahead-h", "6"]
            )
            res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_old, 0)
            self.assertNotIn("case_stop", res_old)
            self.assertAlmostEqual(sum(p for _, p in res_old["posterior"]["ranked"]), 1.0, places=12)


class TestUnknownFindingTimeStops(unittest.TestCase):
    """Card 2a (写法约定 t6r §9 rule 5 clause 2, line 828):
    - malformed ``unknown`` on findings, or ``unknown`` on treatments / background, stops at case reading with
      ``CASE_FINDING_REFUSED`` / ``CASE_RX_REFUSED`` / ``CASE_BACKGROUND_REFUSED`` and exit code 6;
    - valid unknown-time findings read cleanly (``case_stop`` is None), and stop by one single-home stop name
      ``laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT`` at every scoring entry (Layer 1, coarse sweep, and evidence paths)
      with finding index, ``observation_id``, ``时刻不明的所见还没有进账的写法（卡 2b）``, and non-zero exit code."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = toy_root(cls.tmp.name)
        cls.dm = disease.load(cls.root)
        cls.names = case_names.load(cls.root)
        cls.observations = cls.names.observations.entries

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_stop_name_is_defined_in_only_one_place_across_v8(self):
        v8_dir = Path(__file__).resolve().parents[2] / "v8"
        from v8 import laplace_glue

        laplace_glue_stop = laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT
        stop_literal = f'"{laplace_glue_stop}"'
        self.assertEqual(laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT, 7)
        self.assertNotIn(
            laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT,
            {0, 1, 3, s12.EXIT_NOT_BUILT, s12.EXIT_SCENARIO_B, case_io.EXIT_CASE_REFUSED},
        )
        name_hits = []
        code_hits = []
        for path in sorted(v8_dir.glob("*.py")):
            src = path.read_text(encoding="utf-8")
            if stop_literal in src or f"'{laplace_glue_stop}'" in src or f"{laplace_glue_stop} =" in src:
                name_hits.append(path.name)
            if "EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT =" in src:
                code_hits.append(path.name)
        self.assertEqual(name_hits, ["laplace_glue.py"])
        self.assertEqual(code_hits, ["laplace_glue.py"])

    def test_refused_unknown_in_finding_treatment_and_background_stops_cli_with_exit_6(self):
        cases = [
            (
                "finding_unknown_false",
                _base_case(
                    findings=[
                        {"observation_id": "crea", "time": {"unknown": False, "text": "某日"}, "value": 92.0,
                         "unit": "mg/dL", "source": "f_sec"}
                    ]
                ),
                case_io.CASE_FINDING_REFUSED,
            ),
            (
                "finding_unknown_and_day",
                _base_case(
                    findings=[
                        {"observation_id": "crea", "time": {"unknown": True, "day": 0, "text": "来院時"}, "value": 92.0,
                         "unit": "mg/dL", "source": "f_sec"}
                    ]
                ),
                case_io.CASE_FINDING_REFUSED,
            ),
            (
                "finding_unknown_no_text",
                _base_case(
                    findings=[
                        {"observation_id": "crea", "time": {"unknown": True}, "value": 92.0,
                         "unit": "mg/dL", "source": "f_sec"}
                    ]
                ),
                case_io.CASE_FINDING_REFUSED,
            ),
            (
                "treatment_unknown_start",
                _base_case(
                    treatments=[
                        {"treatment_id": "drug_a", "start": {"unknown": True, "text": "以前"}, "stop": None, "source": "t_sec"}
                    ]
                ),
                case_io.CASE_RX_REFUSED,
            ),
            (
                "background_unknown_when",
                _base_case(
                    background=[
                        {"name": "bg.allergen", "present": True,
                         "hours_before_presentation": {"unknown": True, "text": "数日前"}, "source": "b_sec"}
                    ]
                ),
                case_io.CASE_BACKGROUND_REFUSED,
            ),
        ]
        with tempfile.TemporaryDirectory() as sub:
            for tag, payload, want_stop in cases:
                with self.subTest(tag=tag):
                    cpath = _write_case(sub, payload, f"{tag}.json")
                    out_s12 = Path(sub) / f"s12_{tag}"
                    rc_s12 = ask.main([str(cpath), str(self.root), "--out", str(out_s12), "--search", "s12"])
                    res_s12 = json.loads((out_s12 / "result.json").read_text(encoding="utf-8"))
                    self.assertEqual(rc_s12, case_io.EXIT_CASE_REFUSED)
                    self.assertEqual(res_s12["s12"]["case_stop"]["stop_names"], [want_stop])

                    out_old = Path(sub) / f"old_{tag}"
                    rc_old = ask.main([str(cpath), str(self.root), "--out", str(out_old)])
                    res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
                    self.assertEqual(rc_old, case_io.EXIT_CASE_REFUSED)
                    self.assertEqual(res_old["case_stop"]["stop_names"], [want_stop])

    def test_layer1_coarse_sweep_and_evidence_paths_each_stop_by_name_on_unknown_time(self):
        from types import SimpleNamespace
        from v8 import laplace_glue, likelihood, s12_axis, s12_base, s12_layer1, s12_sweep

        obs_crea = self.observations["crea"]
        base = s12_base.pre_base(self.dm.model, self.dm.model.config, s12_base.CaseInputs(64.0, {}, [], [0.0]))
        readings_with_unk = [
            (obs_crea, 0.0, 92.0, "mg/dL"),
            (obs_crea, None, 95.0, "mg/dL"),
        ]

        def assert_unknown_stop(exc: laplace_glue.UnknownFindingTimeNotBuilt) -> None:
            self.assertEqual(exc.stop_name, laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT)
            self.assertEqual(exc.items, ((1, "crea"),))
            msg = str(exc)
            self.assertIn(laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT, msg)
            self.assertIn("findings[1]", msg)
            self.assertIn("第 2 条所见", msg)
            self.assertIn("crea", msg)
            self.assertIn("时刻不明的所见还没有进账的写法（卡 2b）", msg)

        # 1) 第一层残差（s12_layer1.residuals & s12_layer1.analyze_layer1）
        stub_findings = SimpleNamespace(
            c=self.dm.model.compiled,
            readings=readings_with_unk,
            items=[
                (obs_crea, 0.0, likelihood.reading(obs_crea, 92.0, "mg/dL")),
                (obs_crea, None, likelihood.reading(obs_crea, 95.0, "mg/dL")),
            ],
            times=(0.0,),
            inputs_at=lambda _t: {},
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
        )
        states = {0.0: base.p_h0(0.0)}
        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_l1_res:
            s12_layer1.residuals(stub_findings, states)
        assert_unknown_stop(cm_l1_res.exception)

        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_l1_rep:
            s12_layer1.analyze_layer1(self.dm.model, stub_findings, states, self.dm.model.config)
        assert_unknown_stop(cm_l1_rep.exception)

        # 2) 一级粗扫（s12_sweep.coarse_observations & s12_sweep.sweep）
        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_sw_obs:
            s12_sweep.coarse_observations(readings_with_unk, base.plan)
        assert_unknown_stop(cm_sw_obs.exception)

        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_sw:
            s12_sweep.sweep(self.dm, base, readings_with_unk, self.dm.model.config)
        assert_unknown_stop(cm_sw.exception)

        # 3) 证据路（建 Findings / s12_axis.make_findings / ci.readings / ask --search s12 & --search old）
        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_fg:
            laplace_glue.Findings(self.dm.model.compiled, readings_with_unk, weight_mode=laplace_glue.WEIGHT_MODE_OLD)
        assert_unknown_stop(cm_fg.exception)

        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_ax:
            s12_axis.make_findings(base, readings_with_unk)
        assert_unknown_stop(cm_ax.exception)

        payload = _base_case(
            findings=[
                {"observation_id": "crea", "time": {"day": 0}, "value": 92.0, "unit": "mg/dL", "source": "来院時 Cr 92"},
                {"observation_id": "crea", "time": {"unknown": True, "text": "前医にて"}, "value": 95.0, "unit": "mg/dL",
                 "source": "前医にて Cr 95"},
            ]
        )
        ci = case_io.read(payload, self.names)
        self.assertEqual(ci.refused, [])
        self.assertIsNone(case_io.case_stop(ci))
        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm_rd:
            ci.readings(self.observations)
        assert_unknown_stop(cm_rd.exception)

        with tempfile.TemporaryDirectory() as sub:
            cpath = _write_case(sub, payload)

            # New s12 evidence path CLI
            out_s12 = Path(sub) / "out_s12_unk"
            rc_s12 = ask.main([str(cpath), str(self.root), "--out", str(out_s12), "--search", "s12"])
            res_s12 = json.loads((out_s12 / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(rc_s12, 7)
            self.assertEqual(rc_s12, laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT)
            self.assertNotEqual(rc_s12, s12.EXIT_NOT_BUILT)
            self.assertEqual(res_s12["s12"]["exit_code"], 7)
            self.assertNotIn("crash", res_s12)
            self.assertNotIn("posterior", res_s12["s12"])
            self.assertEqual(
                res_s12["s12"]["unknown_time_stop"],
                {"stop_name": laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT, "items": [{"index": 1, "observation_id": "crea"}]},
            )
            for piece in (
                laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT,
                "findings[1]",
                "crea",
                "时刻不明的所见还没有进账的写法（卡 2b）",
            ):
                self.assertIn(piece, res_s12["s12"]["stop"])

            # Old Laplace evidence path CLI
            out_old = Path(sub) / "out_old_unk"
            rc_old = ask.main(
                [str(cpath), str(self.root), "--out", str(out_old), "--search", "old", "--people", "4", "--audit-budget", "4"]
            )
            res_old = json.loads((out_old / "result.json").read_text(encoding="utf-8"))
            explain_old = (out_old / "说明.txt").read_text(encoding="utf-8")
            self.assertEqual(rc_old, 7)
            self.assertEqual(rc_old, laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT)
            self.assertNotIn("crash", res_old)
            self.assertNotIn("posterior", res_old)
            self.assertEqual(
                res_old["unknown_time_stop"],
                {
                    "stop_name": laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT,
                    "items": [{"index": 1, "observation_id": "crea"}],
                    "exit_code": 7,
                },
            )
            for piece in (
                laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT,
                "findings[1]",
                "crea",
                "时刻不明的所见还没有进账的写法（卡 2b）",
            ):
                self.assertIn(piece, explain_old)


if __name__ == "__main__":
    unittest.main()
