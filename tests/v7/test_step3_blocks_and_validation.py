"""VeSMed Step 2 第三段成品块与四张体检表自动化单元测试。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from v6.schema import V6ActionEvent, V6Patient, load_v6_vocab
from v7.vocab_overlay import load_v7_vocab
from v7.block_io import DEFAULT_BLOCKS_DIR, load_v7_system, verify_v7_blocks_manifest
from v7.build_and_validate_diseases import run_disease_pharmacology_checks
from v7.engine_blocks import (
    SlotSpec,
    StateManual,
    TreatmentEvent,
    V7System,
)
from v7.engine_forward import forward_simulate
from v7.engine_inference import CoarseScreener, infer_v7
from v7.selfcheck_v7 import _synthesize_patient, run_synthetic_selfcheck
from v7.validate_block import run_four_health_tables


class TestStep3FilledBlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)
        cls.blocks_dir = DEFAULT_BLOCKS_DIR
        cls.system = load_v7_system(cls.blocks_dir)

    def test_manifest_verification_passes(self) -> None:
        ok, msgs, bundle_sha = verify_v7_blocks_manifest(self.blocks_dir)
        self.assertTrue(ok, f"Manifest verification failed: {msgs}")
        raw = json.loads((self.blocks_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["bundle_sha256"], bundle_sha)
        self.assertEqual(len(bundle_sha), 64)
        for key in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
            self.assertIn(key, raw["shared_blocks"])
        for did in ("bacterial_pneumonia", "legionella_pneumonia", "acute_cholangitis"):
            self.assertIn(did, raw["disease_blocks"])

    def test_block_dimensions_and_input_limits(self) -> None:
        # 第六步之二：格编号不删不重排（>= 24）；名单 = Gemini 照业主点头的拆法方案铺的 66 张（急性心不全、間質性肺炎 两张解体）
        self.assertGreaterEqual(self.system.manual.state_dim, 24)
        self.assertEqual(self.system.manual.dt_h, 2.0)
        self.assertEqual(
            set(self.system.disease_blocks.keys()),
            {
                "acute_aortic_dissection", "acute_asthma_exacerbation", "acute_bronchitis", "acute_cholangitis",
                "acute_eosinophilic_pneumonia", "acute_epiglottitis", "acute_exacerbation_of_copd", "acute_exacerbation_of_ipf",
                "acute_hemorrhagic_anemia", "acute_mitral_regurgitation", "acute_myocardial_infarction", "acute_myocarditis",
                "acute_pericarditis", "acute_pyelonephritis", "anaphylaxis", "aspiration_pneumonia",
                "aspiration_pneumonitis", "bacterial_pleuritis", "bacterial_pneumonia", "cardiac_tamponade",
                "chronic_thromboembolic_pulmonary_hypertension", "complete_av_block", "covid19_pneumonia", "cryptogenic_organizing_pneumonia",
                "ctd_interstitial_lung_disease", "decompensated_liver_cirrhosis", "diabetic_ketoacidosis", "diastolic_heart_failure_decompensation",
                "diffuse_alveolar_hemorrhage", "dilated_cardiomyopathy_decompensation", "drug_induced_pneumonitis", "empyema",
                "end_stage_renal_disease", "foreign_body_aspiration", "guillain_barre_syndrome", "hemolytic_anemia",
                "hypersensitivity_pneumonitis", "hypertensive_emergency", "hyperventilation_syndrome", "idiopathic_pulmonary_fibrosis",
                "influenza_pneumonia", "invasive_pulmonary_aspergillosis", "iron_deficiency_anemia", "ischemic_cardiomyopathy_decompensation",
                "legionella_pneumonia", "lung_abscess", "malignant_pleuritis", "myasthenic_crisis",
                "mycoplasma_pneumonia", "nontuberculous_mycobacterial_disease", "paroxysmal_supraventricular_tachycardia", "pneumocystis_pneumonia",
                "primary_lung_cancer", "pulmonary_arterial_hypertension", "pulmonary_embolism", "pulmonary_lymphangitic_carcinomatosis",
                "pulmonary_sarcoidosis", "pulmonary_tuberculosis", "rapid_atrial_fibrillation", "severe_aortic_stenosis",
                "spontaneous_pneumothorax", "tension_pneumothorax", "thyrotoxicosis", "tuberculous_pleuritis",
                "ventricular_tachycardia", "viral_pleuritis",
            },
        )
        for sb in self.system.mechanism_block.subblocks:
            self.assertLessEqual(sb.net.n_in, 8)
        for rh in self.system.readout_block.heads.values():
            self.assertLessEqual(rh.net.n_in, 8)
        for db in self.system.disease_blocks.values():
            self.assertLessEqual(db.core_net.n_in, 8)
            for fh in db.focal_heads.values():
                self.assertIn(fh.item_id, self.vocab.items)
                self.assertLessEqual(fh.net.n_in, 8)

    def test_append_only_slot_invariance_on_real_blocks(self) -> None:
        """在真实填好的成品块末尾再加一格（旧块不碰新格），各病块逐时刻轨迹与加格前完全一致（第五步起 D 不再写死 24）。"""
        d0 = self.system.manual.state_dim
        manual_25 = StateManual(
            slots=self.system.manual.slots
            + (
                SlotSpec(
                    slot_id=d0,
                    hint="test_future_slot_24",
                    added_on="2026-12-13",
                    default_tau_h=12.0,
                ),
            ),
            dt_h=self.system.manual.dt_h,
            max_lag_h=self.system.manual.max_lag_h,
            h_dim=self.system.manual.h_dim,
            treatment_table=self.system.manual.treatment_table,
        )
        t_h = np.arange(-24.0, 96.0 + 1e-6, 2.0, dtype=np.float64)
        pat_feat = np.zeros((1, self.system.patient_block.s0_net.n_in), dtype=np.float64)
        tx = (TreatmentEvent("abx", 24.0, None, "step", 1.0, "etio", 0),)

        for did, db in self.system.disease_blocks.items():
            fw24 = forward_simulate(
                manual=self.system.manual,
                patient_block=self.system.patient_block,
                mechanism_block=self.system.mechanism_block,
                readout_block=self.system.readout_block,
                diseases=(db,),
                vocab=self.vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([-24.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                treatments=tx,
                enable_feedback=True,
            )
            fw25 = forward_simulate(
                manual=manual_25,
                patient_block=self.system.patient_block,
                mechanism_block=self.system.mechanism_block,
                readout_block=self.system.readout_block,
                diseases=(db,),
                vocab=self.vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([-24.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                treatments=tx,
                enable_feedback=True,
            )
            np.testing.assert_allclose(fw25.state_history[:, :d0, :], fw24.state_history, rtol=0.0, atol=1e-12)
            np.testing.assert_allclose(fw25.state_history[:, d0, :], 0.0, rtol=0.0, atol=1e-12)
            for iid in fw24.readout_expected:
                np.testing.assert_allclose(
                    fw25.readout_expected[iid], fw24.readout_expected[iid], rtol=0.0, atol=1e-12,
                    err_msg=f"Append-only invariance broken for {did} item {iid}",
                )

    # 2026-12-13 第五步拆开（业主 22:03「别让程序插手语意的事」）：
    # 原来这一条把「没病保持正常」和一串医学期望（CRP 半程窗、AST 先于 ALT、药效多快、宿主背景……）混在一起断言。
    # 现在只断言机械的（读得了、格式和格数对、数有限、算得动、没病保持正常、接线），
    # 带医学含义的拆进下一条：照旧门槛算、只报告、不断言（门槛的数原样留在 v7/medical_expectations.py 的报告里）。
    def test_mechanical_gate_passes(self) -> None:
        from v7.mechanical_check import run_mechanical_checks

        problems, n_checks = run_mechanical_checks(self.blocks_dir, self.vocab)
        self.assertGreater(n_checks, 0)
        self.assertEqual(problems, [], f"Mechanical gate problems: {problems}")

    def test_medical_expectations_report_only(self) -> None:
        """只报告、不断言：每条旧期望都算出来并写下对不对得上；对不上不让测试失败。"""
        from v7.medical_expectations import build_report, render_markdown

        rep = build_report(self.blocks_dir, with_selfcheck=False)
        med = [r for r in rep["rows"] if r["kind"] == "medical"]
        self.assertGreater(len(med), 0)
        for r in med:
            self.assertIsInstance(r["matches_old"], bool)
            self.assertTrue(r["old_expectation"])
        md = render_markdown(rep)
        self.assertIn("对不上", md)
        n_off = sum(1 for r in med if not r["matches_old"])
        print(f"\n[medical expectations, report only] {len(med)} rows, off old expectation: {n_off}")

    # 第五步：合成互认、删父组拒答的门槛也是带医学含义的旧期望，改成只报告（门槛原样在 v7/medical_expectations.py 的
    # selfcheck_* 三行里，照旧算、写进报告）；这里只断言自检跑得完、报告结构齐全。原来的 expectedFailure 标记随之摘掉。
    def test_synthetic_selfcheck_runs_report_only(self) -> None:
        # 第六步之二：66 张卡时整副合成互认一趟要一个半小时以上；这条只查「跑得完、结构齐」，
        # 所以用同一套共用块 + 4 张卡的小名单走同一条代码路。整副的数照旧由 medical_expectations / selfcheck_v7 只报告地跑。
        import dataclasses
        keep = [d for d in ("bacterial_pneumonia", "legionella_pneumonia", "acute_cholangitis", "pulmonary_embolism")
                if d in self.system.disease_blocks]
        sub = dataclasses.replace(self.system, disease_blocks={d: self.system.disease_blocks[d] for d in keep})
        rep = run_synthetic_selfcheck(sub, self.vocab)
        s = rep["summary"]
        for k in ("n_synthetic_cases", "full_deck_leaf_top1", "leave_leaf_out_rejected", "leave_leaf_out_false_coronation",
                  "leave_parent_out_rejected", "leave_parent_out_false_coronation", "all_in_deck_top1_pass",
                  "all_leave_parent_rejected_pass"):
            self.assertIn(k, s)
        self.assertGreater(s["n_synthetic_cases"], 0)
        print(f"\n[synthetic selfcheck, report only] {s}")

    def test_post_cutoff_actions_change_predictions_unless_channel_already_active(self) -> None:
        """锁住截止后治疗行为（任务 B）：
        1. 合成中度急性胆管炎 / Acute cholangitis 在截止日后（72h）新增 ercp_biliary_drainage，
           必须显著改变 infer_v7 第 5、7 天 predicted_future_labs；
        2. 若 β-ラクタム系抗菌薬 / beta-lactam 通道在截止前（0h）已开启，截止后（72h）再次开启同通道，
           预测结果必须逐数不变（evaluate_treatments_grid 取大合并）。
        """
        base_pat = _synthesize_patient(self.system, self.vocab, "acute_cholangitis", 1.0)
        scr = CoarseScreener.build(self.system, self.vocab)
        fc_targets = (
            ("serum_bilirubin_total", 5.0),
            ("serum_bilirubin_total", 7.0),
            ("serum_crp", 5.0),
            ("serum_crp", 7.0),
            ("serum_alkaline_phosphatase", 5.0),
            ("serum_alkaline_phosphatase", 7.0),
        )

        def _with_actions(actions: tuple[V6ActionEvent, ...]) -> V6Patient:
            return V6Patient(
                case_id=base_pat.case_id,
                observations=base_pat.observations,
                exposures=base_pat.exposures,
                actions=actions,
                modifiers=base_pat.modifiers,
                now_h=base_pat.now_h,
                age_years=base_pat.age_years,
                reported_onset_h=base_pat.reported_onset_h,
                onset_inquired=base_pat.onset_inquired,
            )

        # (1) 截止后新增 ercp_biliary_drainage (72h) 必须改变第 5 天及以后的未来化验预测
        res_no_tx = infer_v7(
            self.system,
            base_pat,
            self.vocab,
            screener=scr,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        pat_ercp = _with_actions((V6ActionEvent(action_id="ercp_biliary_drainage", t_h=72.0),))
        res_ercp = infer_v7(
            self.system,
            pat_ercp,
            self.vocab,
            screener=scr,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        self.assertEqual(set(res_no_tx.predicted_future_labs.keys()), set(fc_targets))
        self.assertEqual(set(res_ercp.predicted_future_labs.keys()), set(fc_targets))
        self.assertLess(
            res_ercp.predicted_future_labs[("serum_bilirubin_total", 7.0)],
            0.85 * res_no_tx.predicted_future_labs[("serum_bilirubin_total", 7.0)],
            "Post-cutoff ERCP at 72h must lower Day-7 bilirubin prediction",
        )
        self.assertLess(
            res_ercp.predicted_future_labs[("serum_crp", 7.0)],
            0.70 * res_no_tx.predicted_future_labs[("serum_crp", 7.0)],
            "Post-cutoff ERCP at 72h must lower Day-7 CRP prediction",
        )

        # (2) 同通道在截止前已开启（0h start_betalactam_antibiotics），截止后 72h 再次开启，预测逐数不变
        pat_abx_once = _with_actions((V6ActionEvent(action_id="start_betalactam_antibiotics", t_h=0.0),))
        pat_abx_twice = _with_actions(
            (
                V6ActionEvent(action_id="start_betalactam_antibiotics", t_h=0.0),
                V6ActionEvent(action_id="start_betalactam_antibiotics", t_h=72.0),
            )
        )
        res_once = infer_v7(
            self.system,
            pat_abx_once,
            self.vocab,
            screener=scr,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        res_twice = infer_v7(
            self.system,
            pat_abx_twice,
            self.vocab,
            screener=scr,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        for key in fc_targets:
            self.assertAlmostEqual(
                res_once.predicted_future_labs[key],
                res_twice.predicted_future_labs[key],
                places=12,
                msg=f"Redundant post-cutoff same-channel action changed prediction at {key}",
            )


if __name__ == "__main__":
    unittest.main()
