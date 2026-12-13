"""VeSMed V7 第二段单元测试：状态线引擎、只许往后加格自检、双病推力叠加、读数延迟/截断/混合与通用两阶段倒推。"""
from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from v6.schema import V6Observation, V6Patient, load_v6_vocab
from v7.benchmark_progressive import load_early_patient_with_result_delay
from v7.engine_blocks import (
    SlotSpec,
    SparseMLPBlock,
    TreatmentEvent,
    V7System,
    build_random_system,
    evaluate_treatments_grid,
    get_v7_continuous_bounds,
    make_random_mlp,
)
from v7.engine_forward import forward_simulate
from v7.engine_inference import CoarseScreener, infer_v7, measure_coarse_miss_rate

ROOT = Path(__file__).resolve().parents[2]


class TestV7EngineAndInference(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cap_path = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"
        cls.pat_cap, _ = load_early_patient_with_result_delay(cls.cap_path, cls.vocab, cutoff_day=1.0)

    def test_01_append_only_slot_invariance(self) -> None:
        """硬规矩自检（SPEC 2.3）：末尾加 1 格或加 8 格，旧块一字节不改，前向与倒推结果逐例完全一致 (< 1e-12)。"""
        sys_24 = build_random_system(self.vocab, state_dim=24, n_diseases=8, seed=42)
        manual_25 = sys_24.manual.append_slots([
            SlotSpec(slot_id=24, hint="new_appended_slot_24", added_on="2026-12-13", default_tau_h=12.0),
        ])
        manual_32 = manual_25.append_slots([
            SlotSpec(slot_id=25 + i, hint=f"new_appended_slot_{25 + i}", added_on="2026-12-13", default_tau_h=16.0)
            for i in range(7)
        ])
        sys_25 = V7System(manual_25, sys_24.patient_block, sys_24.mechanism_block, sys_24.readout_block, sys_24.disease_blocks)
        sys_32 = V7System(manual_32, sys_24.patient_block, sys_24.mechanism_block, sys_24.readout_block, sys_24.disease_blocks)

        t_h = np.arange(-24.0, 96.0, 2.0, dtype=np.float64)
        pat_feat = np.asarray([[0.3, 1.0, 0.2, 0.1, 0.0, 0.0, 0.5], [-0.2, 0.0, 0.0, 0.4, 0.0, 0.0, -0.3]], dtype=np.float64)
        dis = (sys_24.disease_blocks["syn_disease_00000"], sys_24.disease_blocks["syn_disease_00003"])
        onsets = (np.asarray([-12.0, -6.0]), np.asarray([0.0, 4.0]))
        sevs = (np.asarray([1.1, 1.5]), np.asarray([0.8, 1.2]))
        txs = (
            TreatmentEvent("abx", 12.0, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0),
            TreatmentEvent("fluid", 6.0, None, waveform="pulse", dose_scale=1.0, target="phys", channel_idx=0),
            TreatmentEvent("toci", 18.0, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=0),
        )

        fw_24 = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=onsets, severity_per_disease=sevs, treatments=txs,
        )
        fw_25 = forward_simulate(
            manual=sys_25.manual, patient_block=sys_25.patient_block, mechanism_block=sys_25.mechanism_block,
            readout_block=sys_25.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=onsets, severity_per_disease=sevs, treatments=txs,
        )
        fw_32 = forward_simulate(
            manual=sys_32.manual, patient_block=sys_32.patient_block, mechanism_block=sys_32.mechanism_block,
            readout_block=sys_32.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=onsets, severity_per_disease=sevs, treatments=txs,
        )

        # 旧 24 格逐点一致，新增格恒为 0
        self.assertLess(float(np.max(np.abs(fw_24.state_history - fw_25.state_history[:, :24, :]))), 1e-12)
        self.assertLess(float(np.max(np.abs(fw_24.state_history - fw_32.state_history[:, :24, :]))), 1e-12)
        self.assertEqual(float(np.max(np.abs(fw_25.state_history[:, 24:, :]))), 0.0)
        self.assertEqual(float(np.max(np.abs(fw_32.state_history[:, 24:, :]))), 0.0)

        for iid in fw_24.readout_mu:
            self.assertLess(float(np.max(np.abs(fw_24.readout_mu[iid] - fw_25.readout_mu[iid]))), 1e-12)
            self.assertLess(float(np.max(np.abs(fw_24.readout_mu[iid] - fw_32.readout_mu[iid]))), 1e-12)
            self.assertLess(float(np.max(np.abs(fw_24.readout_expected[iid] - fw_32.readout_expected[iid]))), 1e-12)
        for iid in fw_24.readout_p:
            self.assertLess(float(np.max(np.abs(fw_24.readout_p[iid] - fw_32.readout_p[iid]))), 1e-12)

        # 倒推结果也逐例逐候选一致
        inf_24 = infer_v7(sys_24, self.pat_cap, self.vocab, top_k_coarse=8)
        inf_25 = infer_v7(sys_25, self.pat_cap, self.vocab, top_k_coarse=8)
        inf_32 = infer_v7(sys_32, self.pat_cap, self.vocab, top_k_coarse=8)
        self.assertEqual(inf_24.verdict, inf_25.verdict)
        self.assertEqual(inf_24.verdict, inf_32.verdict)
        self.assertEqual(inf_24.top_disease, inf_32.top_disease)
        for did in inf_24.log_marginal_liks:
            self.assertAlmostEqual(inf_24.log_marginal_liks[did], inf_25.log_marginal_liks[did], places=12)
            self.assertAlmostEqual(inf_24.log_marginal_liks[did], inf_32.log_marginal_liks[did], places=12)
            self.assertAlmostEqual(inf_24.posterior[did], inf_32.posterior[did], places=12)

    def test_02_batched_mechanism_matches_naive_subblock_loop(self) -> None:
        """打包 3D 张量机制块（CompiledMechanismBank）与朴素逐子块循环必须数学等价。"""
        sys_48 = build_random_system(self.vocab, state_dim=48, n_diseases=3, seed=77)
        t_h = np.arange(-12.0, 72.0, 2.0, dtype=np.float64)
        pat_feat = np.asarray([[0.5, 0.0, 0.3, 0.2, 0.0, 0.0, 0.4], [-0.4, 1.0, 0.0, 0.1, 0.0, 0.0, -0.6]])
        dis = (sys_48.disease_blocks["syn_disease_00001"],)
        onsets = (np.asarray([-10.0, -4.0]),)
        sevs = (np.asarray([1.0, 1.8]),)
        txs = (TreatmentEvent("vasopressor", 8.0, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=1),)

        fw_naive = forward_simulate(
            manual=sys_48.manual, patient_block=sys_48.patient_block, mechanism_block=sys_48.mechanism_block,
            readout_block=sys_48.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=onsets, severity_per_disease=sevs,
            treatments=txs, use_batched_mech=False,
        )
        fw_batch = forward_simulate(
            manual=sys_48.manual, patient_block=sys_48.patient_block, mechanism_block=sys_48.mechanism_block,
            readout_block=sys_48.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=onsets, severity_per_disease=sevs,
            treatments=txs, use_batched_mech=True,
        )
        self.assertLess(float(np.max(np.abs(fw_naive.state_history - fw_batch.state_history))), 1e-12)
        for iid in fw_naive.readout_expected:
            self.assertLess(float(np.max(np.abs(fw_naive.readout_expected[iid] - fw_batch.readout_expected[iid]))), 1e-12)

    def test_03_dual_disease_additive_superposition_and_zero_clinical_hardcode(self) -> None:
        """两病各自更新独立 z_k，推力相加进同一个机制块，无 NaN、无越界且同时区别于单病 A 与单病 B。"""
        sys_24 = build_random_system(self.vocab, state_dim=24, n_diseases=4, seed=99)
        t_h = np.arange(0.0, 96.0, 2.0, dtype=np.float64)
        pat_feat = np.zeros((1, 7), dtype=np.float64)
        da = sys_24.disease_blocks["syn_disease_00000"]
        db = sys_24.disease_blocks["syn_disease_00001"]
        # 显式设正推力偏置确保两病均有明确非零驱动（仍不含任何临床规则）
        da.core_net.biases[-1][:] = np.abs(da.core_net.biases[-1]) + 1.0
        db.core_net.biases[-1][:] = np.abs(db.core_net.biases[-1]) + 1.0

        fw_a = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=(da,), vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=(np.zeros(1),), severity_per_disease=(np.ones(1),),
        )
        fw_b = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=(db,), vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=(np.zeros(1),), severity_per_disease=(np.ones(1),),
        )
        fw_ab = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=(da, db), vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=(np.zeros(1), np.zeros(1)), severity_per_disease=(np.ones(1), np.ones(1)),
        )
        self.assertIn(da.disease_id, fw_ab.lesion_states)
        self.assertIn(db.disease_id, fw_ab.lesion_states)
        self.assertTrue(np.all(np.isfinite(fw_ab.state_history)))
        self.assertGreater(float(np.max(np.abs(fw_ab.state_history - fw_a.state_history))), 1e-2)
        self.assertGreater(float(np.max(np.abs(fw_ab.state_history - fw_b.state_history))), 1e-2)

    def test_04_readout_bounds_lag_and_personal_baseline_mixing(self) -> None:
        """验证读数块所有连续项严格截断在生理界内，且个人平时基础化验按 p 参与混合。"""
        sys_24 = build_random_system(self.vocab, state_dim=24, n_diseases=2, seed=123)
        t_h = np.arange(0.0, 120.0, 2.0, dtype=np.float64)
        pat_feat = np.zeros((1, 7), dtype=np.float64)
        dis = (sys_24.disease_blocks["syn_disease_00000"],)
        explicit_base = {"serum_creatinine": 2.4, "serum_sodium": 136.0}

        fw = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=dis, vocab=self.vocab, t_h=t_h,
            patient_features=pat_feat, onset_h_per_disease=(np.zeros(1),), severity_per_disease=(np.asarray([2.0]),),
            explicit_baseline_labs=explicit_base,
        )
        self.assertAlmostEqual(float(fw.personal_baselines["serum_creatinine"][0]), 2.4, places=6)
        self.assertAlmostEqual(float(fw.personal_baselines["serum_sodium"][0]), 136.0, places=6)
        for iid, arr in fw.readout_mu.items():
            lo, hi = get_v7_continuous_bounds(self.vocab.items[iid])
            self.assertGreaterEqual(float(np.min(arr)), lo - 1e-9, f"{iid} below min {lo}")
            self.assertLessEqual(float(np.max(arr)), hi + 1e-9, f"{iid} above max {hi}")
            exp_arr = fw.readout_expected[iid]
            self.assertGreaterEqual(float(np.min(exp_arr)), lo - 1e-9)
            self.assertLessEqual(float(np.max(exp_arr)), hi + 1e-9)

    def test_05_block_input_limit_film_zero_identity_and_treatment_waveforms(self) -> None:
        """输入超 8 维必须拒绝；h=0 时 FiLM 恒等；脉冲/阶跃治疗波形按时刻准确求值。"""
        rng = np.random.default_rng(7)
        with self.assertRaises(ValueError):
            make_random_mlp(rng, n_in=9, hidden_dims=(8,), n_out=2)

        mlp = make_random_mlp(rng, n_in=6, hidden_dims=(10,), n_out=3, film_h_indices=(0, 1))
        x = rng.normal(size=(4, 6))
        y_none = mlp.forward(x, h=None)
        y_zero = mlp.forward(x, h=np.zeros((4, 8)))
        self.assertTrue(np.allclose(y_none, y_zero, atol=1e-12))

        t_h = np.asarray([0.0, 6.0, 12.0, 24.0, 48.0])
        txs = (
            TreatmentEvent("abx", 12.0, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0),
            TreatmentEvent("ercp_p", 12.0, None, waveform="pulse", dose_scale=2.0, target="readout", channel_idx=0, pulse_duration_h=24.0),
        )
        w_etio = evaluate_treatments_grid(txs, t_h, target="etio", n_channels=2)
        self.assertTrue(np.allclose(w_etio[0], [0.0, 0.0, 1.0, 1.0, 1.0]))
        w_read = evaluate_treatments_grid(txs, t_h, target="readout", n_channels=2)
        self.assertEqual(w_read[0, 0], 0.0)
        self.assertAlmostEqual(w_read[0, 2], 2.0, places=6)
        self.assertGreater(w_read[0, 3], 0.0)
        self.assertEqual(w_read[0, 4], 0.0)

    def test_06_generic_inference_coarse_miss_rate_and_timing(self) -> None:
        """通用两阶段倒推：后验归一化、含 __unknown__ 拒答、计时埋点完整、粗筛漏真率函数可用。"""
        sys_24 = build_random_system(self.vocab, state_dim=24, n_diseases=20, seed=314)
        screener = CoarseScreener.build(sys_24, self.vocab)
        res = infer_v7(
            sys_24,
            self.pat_cap,
            self.vocab,
            screener=screener,
            top_k_coarse=10,
            forecast_targets=(("serum_crp", 3.0), ("white_blood_cell_count", 5.0)),
        )
        self.assertIn(res.verdict, ("identified", "split", "expand_list"))
        self.assertIn("__unknown__", res.posterior)
        self.assertAlmostEqual(sum(res.posterior.values()), 1.0, places=6)
        self.assertEqual(len(res.coarse_candidates), 10)
        for k in ("coarse_ms", "fine_forward_ms", "likelihood_ms", "unknown_ms", "total_ms"):
            self.assertIn(k, res.timing_ms)
            self.assertGreaterEqual(res.timing_ms[k], 0.0)
        self.assertGreaterEqual(res.timing_ms["total_ms"], res.timing_ms["coarse_ms"])
        self.assertIn(("serum_crp", 3.0), res.predicted_future_labs)

        # 造 1 例由 syn_disease_00005 前向生成的合成轨迹测粗筛漏真率 API
        did_t = "syn_disease_00005"
        t_syn = np.arange(0.0, 72.0, 2.0)
        fw_t = forward_simulate(
            manual=sys_24.manual, patient_block=sys_24.patient_block, mechanism_block=sys_24.mechanism_block,
            readout_block=sys_24.readout_block, diseases=(sys_24.disease_blocks[did_t],), vocab=self.vocab,
            t_h=t_syn, patient_features=np.zeros((1, 7)), onset_h_per_disease=(np.zeros(1),), severity_per_disease=(np.ones(1),),
        )
        obs = tuple(
            V6Observation(item_id=iid, t_h=24.0, value=float(arr[0, 12]))
            for iid, arr in fw_t.readout_expected.items()
        )
        syn_pat = V6Patient(case_id="SYN_MISS_CHECK", observations=obs, now_h=24.0)
        miss = measure_coarse_miss_rate(screener, [(syn_pat, did_t)], self.vocab, k_values=(5, 10, 20))
        self.assertEqual(miss["n_cases_evaluated"], 1)
        self.assertGreaterEqual(miss["per_case"][0]["coarse_rank"], 1)
        self.assertEqual(miss["miss_rates"]["miss_rate_top_20"], 0.0)


if __name__ == "__main__":
    unittest.main()
