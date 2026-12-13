"""VeSMed V7 Step-2 Stage-1 单元测试：
1. A：v7/v6_fix7 非侵入式修复验证（无延迟不出界逐比特一致、12h 延迟精确右移 6 步、非对数越界截断、上下文恢复、组合指纹）；
2. B：四条业主裁定（B.1 培养类回报延迟两边同步屏蔽与显式 result_day、B.2 causal vs reveal_future_actions、B.3 名单外不计主项 STE 且 Prompt 同构）；
3. C：三处小尾巴（文件头无 --new-project、两边统一 OUT_OF_DECK、>28,000 字 stream-json 探测脚本 dry-run）；
4. D：partial_replay 严格按 prompt_sha256 重放并导出待重问清单。
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from v6 import fast_kernel as v6_fk
from v6 import inference as v6_inf
from v6.fast_kernel import build_latent_grid, compute_card_channels_batch, simulate_card_batch
from v6.schema import V6Observation, V6Patient, load_all_cards, load_patient_from_case_json, load_v6_vocab
from v7.benchmark_progressive import (
    OUT_OF_DECK_LABEL,
    AgyReaskMissingBackend,
    BenchmarkCaseEntry,
    PartialReplayExportBackend,
    build_clean_vignette,
    build_llm_prompt,
    evaluate_suite,
    extract_future_targets,
    format_markdown_report,
    load_early_patient_with_result_delay,
    run_v6_on_case,
)
from v7.freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest
from v7.tools.probe_agy_stream_json import TAIL_TOKEN, run_probe
from v7.v6_fix7 import (
    _focal_continuous_z_shift_fix7,
    compute_fix7_fingerprint,
    get_non_log_continuous_bounds,
    simulate_card_batch_fix7,
    v6_fix7_context,
)

ROOT = Path(__file__).resolve().parents[2]


class TestV7Step2Fix7AndRulings(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(ROOT / "v6" / "cards", cls.vocab)

    def test_01_frozen_v6_untouched_and_fix7_fingerprint(self) -> None:
        ok, errs = verify_manifest(DEFAULT_MANIFEST_PATH)
        self.assertTrue(ok, f"Frozen V6 must remain untouched: {errs}")
        fp = compute_fix7_fingerprint(DEFAULT_MANIFEST_PATH)
        self.assertEqual(len(fp["frozen_manifest_bundle_sha256"]), 64)
        self.assertEqual(len(fp["fix7_patch_sha256"]), 64)
        self.assertEqual(len(fp["v6_fix7_combined_sha256"]), 64)
        self.assertNotEqual(fp["v6_fix7_combined_sha256"], fp["frozen_manifest_bundle_sha256"])

    def test_02_fix7_bit_exact_when_no_lag_and_in_bounds(self) -> None:
        """在不含延迟、不出界的卡和项上，修后版与冻结版输出必须逐比特完全相等。"""
        card = self.cards["acute_pyelonephritis"]
        # acute_pyelonephritis 的 urine_wbc_per_hpf (lag=0, non-log) 和全部浴缸项、二值项在中度严重度均不出界
        pat = V6Patient(case_id="SYN_IN_BOUNDS", observations=(), actions=(), exposures=(), now_h=48.0)
        grid = build_latent_grid(card, pat, severities=(0.8, 1.0))
        t_h = np.arange(-24.0, 96.0, 2.0, dtype=np.float64)
        items = ("serum_crp", "white_blood_cell_count", "urine_wbc_per_hpf", "flank_pain")

        traj_frozen, fire_frozen = simulate_card_batch(card, pat, grid, t_h, self.vocab, only_items=items)
        traj_fix7, fire_fix7 = simulate_card_batch_fix7(card, pat, grid, t_h, self.vocab, only_items=items)

        self.assertTrue(np.array_equal(fire_frozen, fire_fix7))
        for iid in items:
            self.assertTrue(
                np.array_equal(traj_frozen[iid], traj_fix7[iid]),
                f"Mismatch on no-lag in-bounds item {iid}",
            )

    def test_03_fix7_continuous_lag_shifts_exact_steps(self) -> None:
        """军团菌肺炎 serum_sodium 写了 lag_h=12.0h，dt=2.0h 时修后曲线须严格等于冻结版右移 6 步。"""
        card = self.cards["legionella_pneumonia"]
        fr = card.focal_readouts["serum_sodium"]
        self.assertEqual(fr.lag_h, 12.0)

        pat = V6Patient(case_id="SYN_LEG_NA", observations=(), actions=(), exposures=(), now_h=72.0)
        grid = build_latent_grid(card, pat, severities=(1.0,))
        dt_h = 2.0
        t_h = np.arange(-24.0, 120.0, dt_h, dtype=np.float64)
        steps = int(round(fr.lag_h / dt_h))
        self.assertEqual(steps, 6)

        traj_frozen, fire_f = simulate_card_batch(card, pat, grid, t_h, self.vocab, only_items=("serum_sodium",))
        traj_fix7, _ = simulate_card_batch_fix7(card, pat, grid, t_h, self.vocab, only_items=("serum_sodium",))

        na_frozen = traj_frozen["serum_sodium"]
        na_fix7 = traj_fix7["serum_sodium"]
        h_mid = self.vocab.items["serum_sodium"].healthy_mid_log()

        # 前 6 步尚未触发延迟应保持健康中位数，第 6 步起严格等于冻结版往后移 6 步（均在 [100, 180] 界内）
        self.assertTrue(np.allclose(na_fix7[:, :steps], h_mid, atol=1e-12))
        self.assertTrue(np.allclose(na_fix7[:, steps:], na_frozen[:, :-steps], atol=1e-12))
        self.assertFalse(np.allclose(na_fix7, na_frozen), "Shifted curve must differ from unshifted frozen curve")

        # 同步校验 _focal_continuous_z_shift_fix7（双病路径）也精确右移 6 步
        v_na = self.vocab.items["serum_sodium"]
        dz_frozen = v6_inf._focal_continuous_z_shift(card, fire_f, grid.severity, v_na, h_mid, dt_h)
        dz_fix7 = _focal_continuous_z_shift_fix7(card, fire_f, grid.severity, v_na, h_mid, dt_h)
        self.assertTrue(np.allclose(dz_fix7[:, :steps], 0.0, atol=1e-12))
        self.assertTrue(np.allclose(dz_fix7[:, steps:], dz_frozen[:, :-steps], atol=1e-12))

    def test_04_fix7_clips_out_of_bounds_non_log_continuous_items(self) -> None:
        """非对数连续项在极端严重度下冻结版会越出物理极限，修后版必须被截到生理上下限之内。"""
        card = self.cards["legionella_pneumonia"]
        pat = V6Patient(case_id="SYN_OOB", observations=(), actions=(), exposures=(), now_h=72.0)
        # 用极端高 severity 逼出非对数项越界（如 glasgow_coma_scale < 3、serum_sodium < 100、urine_protein_dipstick > 4）
        grid = build_latent_grid(card, pat, severities=(12.0,))
        t_h = np.arange(-12.0, 96.0, 2.0, dtype=np.float64)

        items = ("glasgow_coma_scale", "serum_sodium", "urine_protein_dipstick")
        traj_frozen, _ = simulate_card_batch(card, pat, grid, t_h, self.vocab, only_items=items)
        traj_fix7, _ = simulate_card_batch_fix7(card, pat, grid, t_h, self.vocab, only_items=items)

        gcs_lo, gcs_hi = get_non_log_continuous_bounds(self.vocab.items["glasgow_coma_scale"])
        self.assertLess(float(np.min(traj_frozen["glasgow_coma_scale"])), gcs_lo)
        self.assertGreaterEqual(float(np.min(traj_fix7["glasgow_coma_scale"])), gcs_lo)
        self.assertLessEqual(float(np.max(traj_fix7["glasgow_coma_scale"])), gcs_hi)

        na_lo, na_hi = get_non_log_continuous_bounds(self.vocab.items["serum_sodium"])
        self.assertLess(float(np.min(traj_frozen["serum_sodium"])), na_lo)
        self.assertGreaterEqual(float(np.min(traj_fix7["serum_sodium"])), na_lo)
        self.assertLessEqual(float(np.max(traj_fix7["serum_sodium"])), na_hi)

        up_lo, up_hi = get_non_log_continuous_bounds(self.vocab.items["urine_protein_dipstick"])
        self.assertGreater(float(np.max(traj_frozen["urine_protein_dipstick"])), up_hi)
        self.assertGreaterEqual(float(np.min(traj_fix7["urine_protein_dipstick"])), up_lo)
        self.assertLessEqual(float(np.max(traj_fix7["urine_protein_dipstick"])), up_hi)

    def test_05_fix7_context_restores_original_functions(self) -> None:
        orig_fk = v6_fk.simulate_card_batch
        orig_inf = v6_inf.simulate_card_batch
        orig_shift = v6_inf._focal_continuous_z_shift
        with v6_fix7_context():
            self.assertIs(v6_fk.simulate_card_batch, simulate_card_batch_fix7)
            self.assertIs(v6_inf._focal_continuous_z_shift, _focal_continuous_z_shift_fix7)
        self.assertIs(v6_fk.simulate_card_batch, orig_fk)
        self.assertIs(v6_inf.simulate_card_batch, orig_inf)
        self.assertIs(v6_inf._focal_continuous_z_shift, orig_shift)

    def test_06_ruling_b1_delayed_culture_masked_for_both_v6_and_llm(self) -> None:
        """裁定 B.1：day 0 采样的血培养在 cutoff=1.0 时两边同步屏蔽；cutoff=2.0 或显式 result_day<=1.0 时揭晓。"""
        cap_path = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"
        pat_d1, masked_d1 = load_early_patient_with_result_delay(cap_path, self.vocab, cutoff_day=1.0)
        obs_ids_d1 = {o.item_id for o in pat_d1.observations}
        self.assertNotIn("blood_culture_positivity", obs_ids_d1)
        self.assertTrue(any(m["item_id"] == "blood_culture_positivity" for m in masked_d1))

        # LLM vignette 也不得包含被屏蔽的血培养
        pat_full = load_patient_from_case_json(cap_path, self.vocab)
        targets = extract_future_targets(pat_full, self.vocab, 1.0, 9.0)
        vig = build_clean_vignette(cap_path, pat_d1, targets, self.vocab, cutoff_day=1.0)
        self.assertNotIn("blood_culture_positivity", vig)

        # cutoff_day = 2.0 时（day 0 + 2.0d <= 2.0d）正常揭晓
        pat_d2, _ = load_early_patient_with_result_delay(cap_path, self.vocab, cutoff_day=2.0)
        self.assertIn("blood_culture_positivity", {o.item_id for o in pat_d2.observations})

        # 显式 result_day = 0.5 时在 cutoff=1.0 揭晓
        with tempfile.TemporaryDirectory() as td:
            syn_case = {
                "case_id": "SYN_EXPLICIT_RESULT_DAY",
                "demographics": {"age": 50, "sex": "M"},
                "observations": [
                    {"axis_id": "blood_culture_positivity", "value": 1, "day": 0, "result_day": 0.5},
                ],
            }
            p_syn = Path(td) / "syn.json"
            p_syn.write_text(json.dumps(syn_case), encoding="utf-8")
            pat_ex, masked_ex = load_early_patient_with_result_delay(p_syn, self.vocab, cutoff_day=1.0)
            self.assertIn("blood_culture_positivity", {o.item_id for o in pat_ex.observations})
            self.assertEqual(masked_ex, [])

    def test_07_ruling_b3_out_of_deck_excluded_from_primary_ste_and_label_unified(self) -> None:
        """裁定 B.3 & 小尾巴 C.2：名单外统一标 OUT_OF_DECK，不计入主项 STE，只计第二项拒答。"""
        nsti_path = ROOT / "research" / "infection_family" / "cases" / "NSTI_GROUP_A_STREP_PMC13398231.json"
        entry = BenchmarkCaseEntry(nsti_path, "NSTI_GROUP_A_STREP_PMC13398231", None, None, cutoff_day=1.0, horizon_end_day=7.0)
        res = run_v6_on_case(entry, self.cards, self.vocab, condition="full_deck", v6_variant="fix7")
        self.assertEqual(res.true_leaf, OUT_OF_DECK_LABEL)
        self.assertFalse(res.included_in_primary_ste)
        self.assertIsNone(res.traj_bathtub_open)
        self.assertTrue(res.rejected)

    def test_08_cleanup_c1_header_no_new_project_and_c3_stream_json_probe_dry_run(self) -> None:
        """小尾巴 C.1 文件头无 --new-project；小尾巴 C.3 >28,000 字探测脚本 dry-run 触发 stream-json 零截断。"""
        header_lines = (ROOT / "v7" / "benchmark_progressive.py").read_text(encoding="utf-8").splitlines()[:25]
        self.assertFalse(any("agy --new-project" in l for l in header_lines))

        res = run_probe(dry_run=True)
        self.assertTrue(res["success"])
        self.assertTrue(res["triggered_stream_json"])
        self.assertGreater(res["prompt_chars"], 28000)
        self.assertIn("--input-format", res["cmd"])
        self.assertIn("stream-json", res["cmd"])
        self.assertEqual(res["expected_tail_token"], TAIL_TOKEN)

    def test_09_partial_replay_and_agy_reask_missing_match_prompt_sha256(self) -> None:
        """按 prompt_sha256 严格逐字重放：未变重放、变动导出待重问且报表第 1 行明写待重问数。"""
        live_jsonl = ROOT / "v7" / "pilot_practice_run_live" / "raw_llm_responses.jsonl"
        self.assertTrue(live_jsonl.exists(), "Expected live LLM responses from Step 1")

        # 选 1 例未受 B.1 影响（DILI）+ 1 例受 B.1 影响（CAP）
        dili_path = ROOT / "research" / "liver_slice" / "cases" / "DILI_AZITHROMYCIN_PMC13578465.json"
        cap_path = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"
        entries = [
            BenchmarkCaseEntry(dili_path, "DILI_AZITHROMYCIN_PMC13578465", "dili_hepatocellular", "dili", cutoff_day=1.0, horizon_end_day=7.0),
            BenchmarkCaseEntry(cap_path, "PNEUMONIA_BACTERIAL_CAP_PMC13402538", "bacterial_pneumonia", "pneumonia", cutoff_day=1.0, horizon_end_day=9.0),
        ]

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            pending_file = out_dir / "pending_reask_prompts.jsonl"
            backend = PartialReplayExportBackend(live_jsonl, pending_file)
            report = evaluate_suite(
                entries,
                llm_backend=backend,
                llm_repeats=2,
                out_dir=out_dir,
                verify_freeze=True,
                v6_variant="fix7",
            )
            fs = report["llm_failure_summary"]
            # DILI 4 条应全部逐字重放命中，CAP 4 条因血培养被 B.1 屏蔽应全部标记待重问
            self.assertEqual(fs["pending_reask_calls"], 4)
            self.assertEqual(fs["pending_reask_case_ids"], ["PNEUMONIA_BACTERIAL_CAP_PMC13402538"])
            self.assertEqual(fs["failed_calls"], 0)
            self.assertEqual(report["aggregate"]["primary_verdict_v6_vs_llm"], "INCOMPLETE_PENDING_REASK")

            pending_rows = [json.loads(l) for l in pending_file.read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(pending_rows), 4)

            md = format_markdown_report(report)
            self.assertIn("INCOMPLETE / PENDING REASK", md.splitlines()[0])
            self.assertIn("4 条提示", md.splitlines()[0])

            # 校验 AgyReaskMissingBackend 仅对变了的 4 条调 live backend（DILI 4 条直接复用不调）
            reask_backend = AgyReaskMissingBackend(live_jsonl, work_dir=Path(td) / "empty_cwd")
            with mock.patch.object(reask_backend._live_backend, "invoke") as m_live:
                m_live.side_effect = lambda req: backend.invoke(req)  # dummy return
                evaluate_suite(
                    entries,
                    llm_backend=reask_backend,
                    llm_repeats=2,
                    out_dir=Path(td) / "out2",
                    verify_freeze=True,
                    max_consecutive_failures=10,
                )
            self.assertEqual(m_live.call_count, 4)


if __name__ == "__main__":
    unittest.main()
