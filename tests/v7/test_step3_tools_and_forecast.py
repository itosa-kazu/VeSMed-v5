"""VeSMed 第三步单元测试：预测噪声对齐 (C1/C2)、填卡上下文 (D)、病程核对表与指纹刷新 (E)。

全部使用合成患者与临时目录，不读取任何真实病例目录。
"""
from __future__ import annotations

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from v6.schema import HostModifiers, V6ActionEvent, V6Observation, V6Patient, load_v6_vocab
from v7.block_io import (
    DEFAULT_BLOCKS_DIR,
    load_disease_block,
    load_v7_system,
    refresh_v7_blocks_manifest,
    save_disease_block,
    verify_v7_blocks_manifest,
)
from v7.course_report import REPORT_DAYS, build_course_report, render_course_report_markdown
from v7.engine_blocks import DiseaseBlock, make_random_mlp
from v7.engine_forward import forward_simulate
from v7.engine_inference import CoarseScreener, infer_v7
from v7.fill_context import build_fill_context
from v7.selfcheck_v7 import _synthesize_patient


class TestStep3ForecastAlignmentC1C2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.system = load_v7_system(DEFAULT_BLOCKS_DIR)
        cls.screener = CoarseScreener.build(cls.system, cls.vocab)

    def test_c1_crp_prediction_respects_locked_19h_halflife_under_antibiotics(self) -> None:
        """C1：合成細菌性肺炎 / Bacterial pneumonia (sev=1.6, 0h β-ラクタム) 早期 CRP 明显升高后，
        任意相邻预测日（24h 间隔）CRP 超基线部分的下降不得快于 19 小时半衰期允许的下限。
        """
        db = self.system.disease_blocks["bacterial_pneumonia"]
        onset_h = -48.0
        sev = 1.6
        t_h = np.arange(onset_h, 24.0 + 1e-6, self.system.manual.dt_h, dtype=np.float64)
        pat_feat = np.zeros((1, self.system.patient_block.s0_net.n_in), dtype=np.float64)
        all_cont = sorted(
            {iid for iid, rh in self.system.readout_block.heads.items() if rh.kind == "continuous"}
            | {iid for iid, fh in db.focal_heads.items() if fh.kind == "continuous"}
        )
        all_bin = sorted(
            {iid for iid, rh in self.system.readout_block.heads.items() if rh.kind == "binary"}
            | {iid for iid, fh in db.focal_heads.items() if fh.kind == "binary"}
        )
        fw0 = forward_simulate(
            manual=self.system.manual,
            patient_block=self.system.patient_block,
            mechanism_block=self.system.mechanism_block,
            readout_block=self.system.readout_block,
            diseases=(db,),
            vocab=self.vocab,
            t_h=t_h,
            patient_features=pat_feat,
            onset_h_per_disease=(np.asarray([onset_h]),),
            severity_per_disease=(np.asarray([sev]),),
            treatments=(),
            only_readout_items=tuple(sorted(set(all_cont) | set(all_bin))),
            enable_feedback=True,
        )
        idx0 = int(np.argmin(np.abs(t_h - 0.0)))
        obs: list[V6Observation] = []
        for iid in all_cont:
            if iid in fw0.readout_mu:
                obs.append(V6Observation(t_h=0.0, item_id=iid, value=round(float(fw0.readout_mu[iid][0, idx0]), 4)))
        for iid in all_bin:
            if iid in fw0.readout_p:
                p0 = float(fw0.readout_p[iid][0, idx0])
                if p0 >= 0.50:
                    obs.append(V6Observation(t_h=0.0, item_id=iid, value=1.0))
                elif p0 <= 0.12:
                    obs.append(V6Observation(t_h=0.0, item_id=iid, value=0.0))

        crp_d0 = float(fw0.readout_mu["serum_crp"][0, idx0])
        self.assertGreater(crp_d0, 80.0, "Synthetic severe bacterial pneumonia should have high Day-0 CRP")

        pat = V6Patient(
            case_id="SYN_C1_CRP_DECAY",
            observations=tuple(obs),
            actions=(V6ActionEvent(action_id="start_betalactam_antibiotics", t_h=0.0),),
            modifiers=HostModifiers(),
            now_h=0.0,
            age_years=45.0,
            reported_onset_h=onset_h,
            onset_inquired=True,
        )
        fc_days = (1.0, 2.0, 3.0, 4.0)
        res = infer_v7(
            self.system,
            pat,
            self.vocab,
            screener=self.screener,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=tuple(("serum_crp", d) for d in fc_days),
        )
        self.assertEqual(res.top_disease, "bacterial_pneumonia")
        self.assertLess(res.p_unknown, 0.05)

        crp_base = float(self.vocab.items["serum_crp"].untransform(self.vocab.items["serum_crp"].healthy_mid_log()))
        min_24h_ratio = 0.5 ** (24.0 / 19.0)  # ~0.4166
        preds = [res.predicted_future_labs[("serum_crp", d)] for d in fc_days]
        self.assertGreater(preds[0], 50.0, f"Day-1 CRP should still be elevated under 19h t1/2, got {preds}")
        for k in range(len(fc_days) - 1):
            ex_cur = max(preds[k] - crp_base, 1e-6)
            ex_nxt = preds[k + 1] - crp_base
            self.assertGreaterEqual(
                ex_nxt / ex_cur,
                0.90 * min_24h_ratio,
                f"CRP fell faster than 19h half-life between d{fc_days[k]} ({preds[k]:.2f}) "
                f"and d{fc_days[k+1]} ({preds[k+1]:.2f})",
            )

    def test_c2_unmodeled_item_persistent_offset_matches_gaussian_conditional_expectation(self) -> None:
        """C2：卡与读数头都不动的项（hemoglobin 恒为 10.6），未来预测落在 10.6 一侧且精确等于 cov_base 条件期望。"""
        base_pat = _synthesize_patient(self.system, self.vocab, "bacterial_pneumonia", 1.0)
        self.assertNotIn("hemoglobin", self.system.readout_block.heads)
        for db in self.system.disease_blocks.values():
            self.assertNotIn("hemoglobin", db.focal_heads)

        hb_obs_val = 10.6
        extra_obs = (
            V6Observation(t_h=0.0, item_id="hemoglobin", value=hb_obs_val),
            V6Observation(t_h=24.0, item_id="hemoglobin", value=hb_obs_val),
        )
        pat = V6Patient(
            case_id="SYN_C2_HB_OFFSET",
            observations=base_pat.observations + extra_obs,
            actions=base_pat.actions,
            modifiers=base_pat.modifiers,
            now_h=base_pat.now_h,
            age_years=base_pat.age_years,
            reported_onset_h=base_pat.reported_onset_h,
            onset_inquired=base_pat.onset_inquired,
        )
        fc_targets = (("hemoglobin", 3.0), ("hemoglobin", 5.0))
        res = infer_v7(
            self.system,
            pat,
            self.vocab,
            screener=self.screener,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        self.assertLess(res.p_unknown, 1e-4)

        hb_item = self.vocab.items["hemoglobin"]
        mid = float(hb_item.healthy_mid_log())
        # 手算 m=2 观测在 cov_base = (0.75*sig)^2 * 1 + (0.66*sig)^2 * I 下的精确高斯条件期望
        shrink_m2 = (2.0 * (0.75 ** 2)) / (2.0 * (0.75 ** 2) + (0.66 ** 2))
        expected_hb = mid + shrink_m2 * (hb_obs_val - mid)

        for key in fc_targets:
            pred = res.predicted_future_labs[key]
            self.assertLess(abs(pred - hb_obs_val), abs(pred - mid), f"{key}: pred={pred} not closer to 10.6 than mid={mid}")
            self.assertAlmostEqual(pred, expected_hb, places=3, msg=f"{key}: pred={pred} != exact conditional mean {expected_hb}")

    def test_c3_unobserved_early_items_use_constant_prior_or_baseline(self) -> None:
        """C3：早期未观测的建模项使用恒定先验 p_item（不随时间衰减）；早期未观测的未建模项回到个人基线。"""
        base_pat = _synthesize_patient(self.system, self.vocab, "bacterial_pneumonia", 1.0)
        # 移除 serum_ferritin 的早期观测，保留其余观测
        obs_no_fer = tuple(o for o in base_pat.observations if o.item_id != "serum_ferritin")
        pat = V6Patient(
            case_id="SYN_C3_UNOBS",
            observations=obs_no_fer,
            actions=base_pat.actions,
            modifiers=base_pat.modifiers,
            now_h=base_pat.now_h,
            age_years=base_pat.age_years,
            reported_onset_h=base_pat.reported_onset_h,
            onset_inquired=base_pat.onset_inquired,
        )
        self.assertNotIn("serum_calcium", self.system.readout_block.heads)
        res = infer_v7(
            self.system,
            pat,
            self.vocab,
            screener=self.screener,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=(("serum_ferritin", 3.0), ("serum_ferritin", 5.0), ("serum_calcium", 3.0)),
        )
        fer_item = self.vocab.items["serum_ferritin"]
        fer_base = float(fer_item.untransform(fer_item.healthy_mid_log()))
        self.assertGreater(res.predicted_future_labs[("serum_ferritin", 3.0)], fer_base * 1.5)
        self.assertGreater(res.predicted_future_labs[("serum_ferritin", 5.0)], fer_base * 1.5)

        ca_item = self.vocab.items["serum_calcium"]
        ca_base = float(ca_item.untransform(ca_item.healthy_mid_log()))
        self.assertAlmostEqual(res.predicted_future_labs[("serum_calcium", 3.0)], ca_base, places=6)


class TestStep3FillContextAndDifferentials(unittest.TestCase):
    def test_differentials_backward_compat_and_zero_param_impact(self) -> None:
        """D2：三张现存卡读出 differentials 为空；添加 differentials 不改变 n_params，且读写无损。"""
        for did in ("acute_cholangitis", "bacterial_pneumonia", "legionella_pneumonia"):
            db = load_disease_block(DEFAULT_BLOCKS_DIR / "diseases" / f"{did}.json")
            self.assertEqual(db.differentials, ())

        db_orig = load_disease_block(DEFAULT_BLOCKS_DIR / "diseases" / "bacterial_pneumonia.json")
        db_with_diff = DiseaseBlock(
            disease_id=db_orig.disease_id,
            parent_group=db_orig.parent_group,
            name_ja=db_orig.name_ja,
            name_en=db_orig.name_en,
            read_global_slots=db_orig.read_global_slots,
            write_drive_slots=db_orig.write_drive_slots,
            core_net=db_orig.core_net,
            tau_z_h=db_orig.tau_z_h,
            etio_treatment_channels=db_orig.etio_treatment_channels,
            focal_heads=db_orig.focal_heads,
            differentials=("legionella_pneumonia", "viral_pneumonia"),
        )
        self.assertEqual(db_with_diff.n_params(), db_orig.n_params())
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bp.json"
            save_disease_block(db_with_diff, p)
            loaded = load_disease_block(p)
            self.assertEqual(loaded.differentials, ("legionella_pneumonia", "viral_pneumonia"))
            self.assertEqual(loaded.n_params(), db_orig.n_params())

    def test_fill_context_order_determinism_and_truncation_on_real_3cards(self) -> None:
        """D1/D4/D5/D6：三张真卡次序 0->1->2->3->4、第 4 段写「无」、逐字节确定性、截断显式报告。"""
        for did in ("acute_cholangitis", "bacterial_pneumonia", "legionella_pneumonia"):
            ctx1 = build_fill_context(did, blocks_dir=DEFAULT_BLOCKS_DIR)
            ctx2 = build_fill_context(did, blocks_dir=DEFAULT_BLOCKS_DIR)
            self.assertEqual(ctx1.text, ctx2.text)
            self.assertEqual(ctx1.manifest_dict(), ctx2.manifest_dict())
            self.assertFalse(ctx1.truncated)
            self.assertEqual(ctx1.truncated_units, ())

            pos = [ctx1.text.index(f"## 第 {i} 段：") for i in (0, 1, 2, 3, 4)]
            self.assertEqual(pos, sorted(pos), f"Sections out of order for {did}: {pos}")
            self.assertIn("无（当前病卡未声明 differentials）", ctx1.text)
            self.assertIn("disease_block_interface", ctx1.text)
            self.assertIn("unit_notes", ctx1.text)

        # 截断测试
        full_ctx = build_fill_context("acute_cholangitis", blocks_dir=DEFAULT_BLOCKS_DIR)
        limit = full_ctx.total_chars // 2
        tr_ctx = build_fill_context("acute_cholangitis", blocks_dir=DEFAULT_BLOCKS_DIR, max_chars=limit)
        self.assertTrue(tr_ctx.truncated)
        self.assertLessEqual(len(tr_ctx.text), limit)
        self.assertGreater(len(tr_ctx.truncated_units), 0)
        self.assertIn("因字数上限", tr_ctx.text)
        for uid in tr_ctx.truncated_units:
            self.assertIn(uid, tr_ctx.text)

    def test_fill_context_with_100_synthetic_cards_overlap_sort_dedup_and_truncation(self) -> None:
        """D6：100 张随机假卡时，第 3 段仅收重合 > 0、排序严格 (-overlap, unit_id)、与第 4 段不重复、截断不超限且有报、两次逐字节一致。"""
        rng = np.random.default_rng(20261213)
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            for fname in ("state_manual.json", "patient_block.json", "mechanism_block.json", "readout_block.json"):
                shutil.copy2(DEFAULT_BLOCKS_DIR / fname, bdir / fname)
            dis_dir = bdir / "diseases"
            dis_dir.mkdir(parents=True, exist_ok=True)

            target_id = "syn_card_000"
            diff_existing = "syn_card_005"
            diff_missing = "unauthored_mimic_999"
            target_slots = {0, 1, 8, 9}

            card_slots_map: dict[str, set[int]] = {}
            for i in range(100):
                cid = f"syn_card_{i:03d}"
                if i == 0:
                    r_slots = (9,)
                    w_slots = (0, 1, 8)
                    diffs = (diff_existing, diff_missing)
                elif i == 5:
                    # 明确制造与 target 有重合的鉴别卡，检验第 3 段仅写「见第 4 段」不重复正文
                    r_slots = ()
                    w_slots = (0, 8, 12)
                    diffs = ()
                elif i == 1:
                    # 明确制造 0 重合假卡，检验绝不进第 3 段
                    r_slots = ()
                    w_slots = (15, 16, 17)
                    diffs = ()
                else:
                    n_w = int(rng.integers(2, 6))
                    chosen = sorted(int(x) for x in rng.choice(24, size=n_w, replace=False))
                    r_slots = ()
                    w_slots = tuple(chosen)
                    diffs = ()

                card_slots_map[cid] = set(r_slots) | set(w_slots)
                cnet = make_random_mlp(rng, 6 + len(r_slots), (4,), 2 + len(w_slots), scale=0.1)
                db = DiseaseBlock(
                    disease_id=cid,
                    parent_group="syn_group",
                    name_ja=f"合成疾患{i:03d}",
                    name_en=f"Synthetic disease {i:03d}",
                    read_global_slots=r_slots,
                    write_drive_slots=w_slots,
                    core_net=cnet,
                    differentials=diffs,
                )
                save_disease_block(db, dis_dir / f"{cid}.json")

            ctx_a = build_fill_context(target_id, blocks_dir=bdir)
            ctx_b = build_fill_context(target_id, blocks_dir=bdir)
            self.assertEqual(ctx_a.text, ctx_b.text)

            sec3 = ctx_a.sections[3]
            sec4 = ctx_a.sections[4]
            self.assertEqual(sec4.included_units, (f"differential:{diff_existing}", f"differential:{diff_missing}"))
            self.assertIn(f"### differential:{diff_missing} — 尚未成卡", ctx_a.text)
            self.assertIn(f"### disease_card:{diff_existing}", ctx_a.text)
            self.assertIn("— 见第 4 段", ctx_a.text)
            self.assertNotIn("disease_card:syn_card_001", sec3.included_units)

            # 检验第 3 段仅含重合 > 0 且按 (-overlap, unit_id) 严格排序
            mech_raw = json.loads((bdir / "mechanism_block.json").read_text(encoding="utf-8"))
            read_raw = json.loads((bdir / "readout_block.json").read_text(encoding="utf-8"))
            overlap_lookup: dict[str, int] = {}
            for sb in mech_raw["subblocks"]:
                ss = set(sb["read_slots"]) | set(sb["drive_slots"]) | set(sb["write_slots"])
                overlap_lookup[f"mechanism_subblock:{sb['subblock_id']}"] = len(ss & target_slots)
            for iid, rh in read_raw["heads"].items():
                overlap_lookup[f"readout_head:{iid}"] = len(set(rh["read_slots"]) & target_slots)
            for cid, ss in card_slots_map.items():
                if cid != target_id:
                    overlap_lookup[f"disease_card:{cid}"] = len(ss & target_slots)

            sort_keys: list[tuple[int, str]] = []
            for uid in sec3.included_units:
                ov = overlap_lookup[uid]
                self.assertGreater(ov, 0, f"Zero-overlap unit leaked into section 3: {uid}")
                sort_keys.append((-ov, uid))
            self.assertEqual(sort_keys, sorted(sort_keys), "Section 3 units not sorted by (-overlap, unit_id)")

            # 截断测试：不超上限、有报告、且确定性
            cap = max(2000, ctx_a.total_chars // 2)
            ctx_tr1 = build_fill_context(target_id, blocks_dir=bdir, max_chars=cap)
            ctx_tr2 = build_fill_context(target_id, blocks_dir=bdir, max_chars=cap)
            self.assertEqual(ctx_tr1.text, ctx_tr2.text)
            self.assertTrue(ctx_tr1.truncated)
            self.assertLessEqual(len(ctx_tr1.text), cap)
            self.assertGreater(len(ctx_tr1.truncated_units), 0)
            self.assertIn("因字数上限", ctx_tr1.text)


class TestStep3CourseReportAndManifestRefresh(unittest.TestCase):
    def test_course_report_scenarios_and_metrics(self) -> None:
        """E：合成病程表自动推导响应治疗通道，输出 11 个时间点与起升/半程/峰值/半降指标。"""
        rep_cho = build_course_report("acute_cholangitis", blocks_dir=DEFAULT_BLOCKS_DIR)
        self.assertEqual(rep_cho["report_days"], list(REPORT_DAYS))
        # 急性胆管炎响应 ch 0 (抗菌薬) 与 ch 1 (ERCP) -> 4 种情形（无治疗 + ch0 + ch1 + 联合）
        self.assertEqual(len(rep_cho["scenarios"]), 4)
        self.assertIn("serum_crp", rep_cho["moved_continuous_items"])
        self.assertIn("serum_bilirubin_total", rep_cho["moved_continuous_items"])
        self.assertNotIn("oxygen_saturation", rep_cho["moved_continuous_items"])

        crp_mod_notx = rep_cho["scenarios"][0]["by_severity"]["moderate"]["continuous"]["serum_crp"]
        self.assertIsNotNone(crp_mod_notx["onset_10pct_h"])
        self.assertIsNotNone(crp_mod_notx["t50_rise_h"])
        self.assertGreater(crp_mod_notx["peak_val"], 100.0)
        self.assertIsNone(crp_mod_notx["tx_half_decline_h"])

        crp_mod_both = rep_cho["scenarios"][-1]["by_severity"]["moderate"]["continuous"]["serum_crp"]
        self.assertIsNotNone(crp_mod_both["tx_half_decline_h"])

        md = render_course_report_markdown(rep_cho)
        self.assertIn("急性胆管炎", md)
        self.assertIn("Acute cholangitis", md)
        self.assertIn("d14", md)

        # レジオネラ肺炎仅响应 ch 2（a1 重み 0）-> 2 种情形（无治疗 + 非定型抗菌薬）
        rep_leg = build_course_report("legionella_pneumonia", blocks_dir=DEFAULT_BLOCKS_DIR)
        self.assertEqual(len(rep_leg["scenarios"]), 2)

    def test_refresh_manifest_roundtrip_in_temp_dir(self) -> None:
        """E：refresh_v7_blocks_manifest 在独立目录可重算并过 verify_v7_blocks_manifest。"""
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            shutil.copytree(DEFAULT_BLOCKS_DIR, bdir, dirs_exist_ok=True)
            m = refresh_v7_blocks_manifest(bdir)
            ok, errs, bundle = verify_v7_blocks_manifest(bdir)
            self.assertTrue(ok, f"verify failed after refresh: {errs}")
            self.assertEqual(bundle, m["bundle_sha256"])


if __name__ == "__main__":
    unittest.main()
