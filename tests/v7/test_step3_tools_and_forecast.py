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
from v7.vocab_overlay import load_v7_vocab
from v7.block_io import (
    DEFAULT_BLOCKS_DIR,
    load_disease_block,
    load_v7_system,
    refresh_v7_blocks_manifest,
    save_disease_block,
    save_mechanism_block,
    save_patient_block,
    save_readout_block,
    save_state_manual,
    verify_v7_blocks_manifest,
)
from v7.course_report import REPORT_DAYS, build_course_report, render_course_report_markdown
from v7.engine_blocks import (
    DiseaseBlock,
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    ReadoutHead,
    SlotSpec,
    SparseMLPBlock,
    StateManual,
    make_random_mlp,
    make_zero_mlp,
)
from v7.engine_forward import forward_simulate
from v7.engine_inference import CoarseScreener, infer_v7
from v7.fill_context import build_fill_context
from v7.selfcheck_v7 import _synthesize_patient


class TestStep3ForecastAlignmentC1C2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)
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
        """C2：卡与读数头都不动的项（恒为健康范围下方的同一个值），未来预测落在观测值一侧且精确等于 cov_base 条件期望。

        第五步起不再写死 hemoglobin（填数那场给它加了读数头）：从现有块里挑第一个「没有读数头、也没有任何卡的焦点头」的
        非对数连续项来测——测的是预测代码，不是块的内容。
        """
        base_pat = _synthesize_patient(self.system, self.vocab, "bacterial_pneumonia", 1.0)
        modeled = set(self.system.readout_block.heads) | {i for db in self.system.disease_blocks.values() for i in db.focal_heads}
        modeled |= set(self.system.patient_block.baseline_item_ids)
        cands = sorted(
            it.id for it in self.vocab.items.values()
            if it.kind == "continuous" and not it.log_scale and it.healthy_range is not None and it.id not in modeled
        )
        self.assertTrue(cands, "no unmodeled non-log continuous item left in the vocabulary")
        iid = cands[0]
        lo, hi = self.vocab.items[iid].healthy_range
        hb_obs_val = float(lo - 0.35 * (hi - lo))
        extra_obs = (
            V6Observation(t_h=0.0, item_id=iid, value=hb_obs_val),
            V6Observation(t_h=24.0, item_id=iid, value=hb_obs_val),
        )
        pat = V6Patient(
            case_id="SYN_C2_UNMODELED_OFFSET",
            observations=base_pat.observations + extra_obs,
            actions=base_pat.actions,
            modifiers=base_pat.modifiers,
            now_h=base_pat.now_h,
            age_years=base_pat.age_years,
            reported_onset_h=base_pat.reported_onset_h,
            onset_inquired=base_pat.onset_inquired,
        )
        fc_targets = ((iid, 3.0), (iid, 5.0))
        res = infer_v7(
            self.system,
            pat,
            self.vocab,
            screener=self.screener,
            top_k_coarse=len(self.system.disease_blocks),
            forecast_targets=fc_targets,
        )
        # 各卡那几份都走同一条基线条件期望；「都不像」那一份走的是另一条回归式，所以要它的后验可以忽略
        self.assertLess(res.p_unknown, 1e-4)

        hb_item = self.vocab.items[iid]
        mid = float(hb_item.healthy_mid_log())
        # 手算 m=2 观测在 cov_base = (0.75*sig)^2 * 1 + (0.66*sig)^2 * I 下的精确高斯条件期望
        shrink_m2 = (2.0 * (0.75 ** 2)) / (2.0 * (0.75 ** 2) + (0.66 ** 2))
        expected_hb = mid + shrink_m2 * (hb_obs_val - mid)

        for key in fc_targets:
            pred = res.predicted_future_labs[key]
            self.assertLess(abs(pred - hb_obs_val), abs(pred - mid), f"{key}: pred={pred} not closer to obs={hb_obs_val} than mid={mid}")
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
        """D2：旧式卡（无 differentials 字段）读出为空元组；添加 differentials 不改 n_params、不改前向轨迹、读写无损。"""
        vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)
        system = load_v7_system(DEFAULT_BLOCKS_DIR)
        for did, db in system.disease_blocks.items():
            self.assertIsInstance(db.differentials, tuple, f"{did}.differentials must be a tuple")
            for item in db.differentials:
                self.assertIsInstance(item, str)

        src_path = DEFAULT_BLOCKS_DIR / "diseases" / "bacterial_pneumonia.json"
        raw_legacy = json.loads(src_path.read_text(encoding="utf-8"))
        raw_legacy.pop("differentials", None)

        with tempfile.TemporaryDirectory() as td:
            legacy_path = Path(td) / "legacy_no_diff.json"
            legacy_path.write_text(json.dumps(raw_legacy, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            db_legacy = load_disease_block(legacy_path)
            self.assertEqual(db_legacy.differentials, ())

            db_with_diff = DiseaseBlock(
                disease_id=db_legacy.disease_id,
                parent_group=db_legacy.parent_group,
                name_ja=db_legacy.name_ja,
                name_en=db_legacy.name_en,
                read_global_slots=db_legacy.read_global_slots,
                write_drive_slots=db_legacy.write_drive_slots,
                core_net=db_legacy.core_net,
                tau_z_h=db_legacy.tau_z_h,
                etio_treatment_channels=db_legacy.etio_treatment_channels,
                focal_heads=db_legacy.focal_heads,
                differentials=("legionella_pneumonia", "viral_pneumonia"),
            )
            self.assertEqual(db_with_diff.n_params(), db_legacy.n_params())

            # differentials 不进前向计算：有无 differentials 前向状态与读数逐比特一致
            t_h = np.arange(0.0, 48.0 + 1e-6, system.manual.dt_h, dtype=np.float64)
            pat_feat = np.zeros((1, system.patient_block.s0_net.n_in), dtype=np.float64)
            fw_no = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db_legacy,),
                vocab=vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([0.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                only_readout_items=("serum_crp",),
            )
            fw_yes = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db_with_diff,),
                vocab=vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([0.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                only_readout_items=("serum_crp",),
            )
            np.testing.assert_allclose(fw_yes.state_history, fw_no.state_history, rtol=0.0, atol=0.0)
            np.testing.assert_allclose(fw_yes.readout_mu["serum_crp"], fw_no.readout_mu["serum_crp"], rtol=0.0, atol=0.0)

            p_saved = Path(td) / "bp_with_diff.json"
            save_disease_block(db_with_diff, p_saved)
            loaded = load_disease_block(p_saved)
            self.assertEqual(loaded.differentials, ("legionella_pneumonia", "viral_pneumonia"))
            self.assertEqual(loaded.n_params(), db_legacy.n_params())

    def test_fill_context_order_determinism_and_truncation_on_real_3cards(self) -> None:
        """D1/D4/D5/D6：真卡结构次序 0->1->2->3->4、逐字节确定性、截断显式报告；临时目录分别验证空与非空 differentials。"""
        all_real_cards = sorted(p.stem for p in (DEFAULT_BLOCKS_DIR / "diseases").glob("*.json"))
        self.assertGreaterEqual(len(all_real_cards), 3)
        for did in all_real_cards:
            ctx1 = build_fill_context(did, blocks_dir=DEFAULT_BLOCKS_DIR)
            ctx2 = build_fill_context(did, blocks_dir=DEFAULT_BLOCKS_DIR)
            self.assertEqual(ctx1.text, ctx2.text)
            self.assertEqual(ctx1.manifest_dict(), ctx2.manifest_dict())
            self.assertFalse(ctx1.truncated)
            self.assertEqual(ctx1.truncated_units, ())

            pos = [ctx1.text.index(f"## 第 {i} 段：") for i in (0, 1, 2, 3, 4)]
            self.assertEqual(pos, sorted(pos), f"Sections out of order for {did}: {pos}")
            self.assertIn("disease_block_interface", ctx1.text)

            # 第 4 段与当前卡实际声明的 differentials 严格一致（不假设卡当前为空或非空）
            card_raw = json.loads((DEFAULT_BLOCKS_DIR / "diseases" / f"{did}.json").read_text(encoding="utf-8"))
            declared = sorted({str(x) for x in (card_raw.get("differentials") or ()) if str(x) and str(x) != did})
            sec4 = ctx1.sections[4]
            if not declared:
                self.assertEqual(sec4.included_units, ("differentials_none",))
                self.assertIn("无（当前病卡未声明 differentials）", ctx1.text)
            else:
                self.assertEqual(sec4.included_units, tuple(f"differential:{x}" for x in declared))
                for d_id in declared:
                    if d_id in all_real_cards:
                        self.assertIn(f"### differential:{d_id}\n```json", ctx1.text)
                    else:
                        self.assertIn(f"### differential:{d_id} — 尚未成卡", ctx1.text)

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

        # 临时目录可控样本：显式验证 (a) differentials 清空时第 4 段写「无」；(b) 有已成卡+未成卡 differentials 时排序与去重
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            shutil.copytree(DEFAULT_BLOCKS_DIR, bdir, dirs_exist_ok=True)
            cho_path = bdir / "diseases" / "acute_cholangitis.json"
            cho_raw = json.loads(cho_path.read_text(encoding="utf-8"))

            # (a) 清空 differentials
            cho_raw["differentials"] = []
            cho_path.write_text(json.dumps(cho_raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            ctx_empty = build_fill_context("acute_cholangitis", blocks_dir=bdir)
            self.assertEqual(ctx_empty.sections[4].included_units, ("differentials_none",))
            self.assertIn("无（当前病卡未声明 differentials）", ctx_empty.text)

            # (b) 放入未排序的已成卡 + 尚未成卡 differentials
            cho_raw["differentials"] = ["zeta_unauthored_mimic", "bacterial_pneumonia", "alpha_unauthored_mimic"]
            cho_path.write_text(json.dumps(cho_raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            ctx_filled = build_fill_context("acute_cholangitis", blocks_dir=bdir)
            self.assertEqual(
                ctx_filled.sections[4].included_units,
                (
                    "differential:alpha_unauthored_mimic",
                    "differential:bacterial_pneumonia",
                    "differential:zeta_unauthored_mimic",
                ),
            )
            self.assertIn("### differential:alpha_unauthored_mimic — 尚未成卡", ctx_filled.text)
            self.assertIn("### differential:zeta_unauthored_mimic — 尚未成卡", ctx_filled.text)
            self.assertIn("### differential:bacterial_pneumonia\n```json", ctx_filled.text)
            if "disease_card:bacterial_pneumonia" in ctx_filled.sections[3].included_units:
                self.assertIn("— 见第 4 段", ctx_filled.text)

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
        """E：对真卡做内容无关的结构性验证，并在独立临时目录用固定形状合成块验证精确筛项、治疗情形推导与半降指标。"""
        # Part 1：对仓库现存每张真卡做与具体填数无关的结构性校验
        real_sys = load_v7_system(DEFAULT_BLOCKS_DIR)
        for did, db in sorted(real_sys.disease_blocks.items()):
            rep = build_course_report(did, blocks_dir=DEFAULT_BLOCKS_DIR)
            self.assertEqual(rep["report_days"], list(REPORT_DAYS))
            self.assertGreaterEqual(len(rep["scenarios"]), 1)
            self.assertEqual(rep["scenarios"][0]["scenario_id"], "no_tx")
            self.assertGreater(len(rep["moved_continuous_items"]), 0)
            first_iid = rep["moved_continuous_items"][0]
            row_notx = rep["scenarios"][0]["by_severity"]["moderate"]["continuous"][first_iid]
            self.assertEqual(set(row_notx["values_by_day"].keys()), {f"d{d:g}" for d in REPORT_DAYS})
            self.assertIsNone(row_notx["tx_half_decline_h"])
            self.assertTrue(math.isfinite(float(row_notx["peak_val"])))

            md = render_course_report_markdown(rep)
            self.assertIn(db.name_ja, md)
            self.assertIn(db.name_en, md)
            self.assertIn("d14", md)

        # Part 2：独立临时目录里构造 2 格解耦合成系统（slot 0 -> serum_crp, slot 1 -> oxygen_saturation），
        # 精确验证：(a) 仅动 slot 0 时 serum_crp 入选而 oxygen_saturation 绝不入选；
        # (b) 双通道响应卡推导 4 种情形，单通道响应卡（a1 全零）推导 2 种情形；(c) 治疗后半降小时数非空。
        manual = StateManual(
            slots=(
                SlotSpec(slot_id=0, hint="syn_il6", added_on="2026-12-13", default_tau_h=4.0),
                SlotSpec(slot_id=1, hint="syn_vq", added_on="2026-12-13", default_tau_h=4.0),
            ),
            dt_h=2.0,
            max_lag_h=24.0,
            h_dim=8,
        )
        pb = PatientBlock(
            write_s0_slots=(0,),
            h_dim=8,
            s0_net=make_zero_mlp(7, (2,), 1),
            h_net=make_zero_mlp(7, (2,), 8, activation="tanh"),
        )
        # 两个完全解耦的恒等传递子块：slot 0 仅收 du[0]，slot 1 仅收 du[1]
        mb = MechanismBlock(
            subblocks=(
                MechanismSubblock(
                    subblock_id="syn_mech_0",
                    read_slots=(),
                    read_lags_h=(),
                    drive_slots=(0,),
                    phys_treatment_channels=(),
                    write_slots=(0,),
                    net=SparseMLPBlock(
                        weights=(np.asarray([[1.0]], dtype=np.float64),),
                        biases=(np.asarray([0.0], dtype=np.float64),),
                    ),
                ),
                MechanismSubblock(
                    subblock_id="syn_mech_1",
                    read_slots=(),
                    read_lags_h=(),
                    drive_slots=(1,),
                    phys_treatment_channels=(),
                    write_slots=(1,),
                    net=SparseMLPBlock(
                        weights=(np.asarray([[1.0]], dtype=np.float64),),
                        biases=(np.asarray([0.0], dtype=np.float64),),
                    ),
                ),
            )
        )
        rb = ReadoutBlock(
            heads={
                "serum_crp": ReadoutHead(
                    item_id="serum_crp",
                    kind="continuous",
                    read_slots=(0,),
                    read_lags_h=(0.0,),
                    readout_treatment_channels=(),
                    net=SparseMLPBlock(
                        weights=(
                            np.asarray([[1.0]], dtype=np.float64),
                            np.asarray([[4.5], [10.0]], dtype=np.float64),
                        ),
                        biases=(np.asarray([0.0], dtype=np.float64), np.asarray([0.0, -2.0], dtype=np.float64)),
                    ),
                    half_life_h=19.0,
                    lag_h=6.0,
                ),
                "oxygen_saturation": ReadoutHead(
                    item_id="oxygen_saturation",
                    kind="continuous",
                    read_slots=(1,),
                    read_lags_h=(0.0,),
                    readout_treatment_channels=(),
                    net=SparseMLPBlock(
                        weights=(
                            np.asarray([[1.0]], dtype=np.float64),
                            np.asarray([[-8.0], [10.0]], dtype=np.float64),
                        ),
                        biases=(np.asarray([0.0], dtype=np.float64), np.asarray([0.0, -2.0], dtype=np.float64)),
                    ),
                    half_life_h=4.0,
                    lag_h=0.0,
                ),
            }
        )

        # 卡 1：响应 etio ch 0 & ch 1（a0、a1 权重均非零），只推 slot 0
        w0_dual = np.asarray(
            [
                [0.0, 0.0, 1.0, 0.0, -3.0, -3.0],  # u0: sev suppressed by a0 or a1
                [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],    # u1: z0 passthrough
            ],
            dtype=np.float64,
        )
        w1_dual = np.asarray(
            [
                [1.0, 0.0],  # z0_target
                [0.0, 0.0],  # z1_target
                [0.0, 1.0],  # du[0]
            ],
            dtype=np.float64,
        )
        db_dual = DiseaseBlock(
            disease_id="syn_dual_etio",
            parent_group="syn_group",
            name_ja="合成二剤反応疾患",
            name_en="Synthetic dual-channel disease",
            read_global_slots=(),
            write_drive_slots=(0,),
            core_net=SparseMLPBlock(
                weights=(w0_dual, w1_dual),
                biases=(np.zeros(2, dtype=np.float64), np.zeros(3, dtype=np.float64)),
                activation="relu",
            ),
            tau_z_h=(4.0, 12.0),
            etio_treatment_channels=(0, 1),
        )

        # 卡 2：仅响应 etio ch 2（a1 列全零），只推 slot 0
        w0_single = np.asarray(
            [
                [0.0, 0.0, 1.0, 0.0, -3.0, 0.0],
                [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            ],
            dtype=np.float64,
        )
        db_single = DiseaseBlock(
            disease_id="syn_single_etio",
            parent_group="syn_group",
            name_ja="合成単剤反応疾患",
            name_en="Synthetic single-channel disease",
            read_global_slots=(),
            write_drive_slots=(0,),
            core_net=SparseMLPBlock(
                weights=(w0_single, w1_dual),
                biases=(np.zeros(2, dtype=np.float64), np.zeros(3, dtype=np.float64)),
                activation="relu",
            ),
            tau_z_h=(4.0, 12.0),
            etio_treatment_channels=(2, 1),
        )

        extra_docs = {
            "treatments": [
                {"id": "tx_ch0", "waveform": "step", "target": "etio", "channel_idx": 0, "effect": "ch0"},
                {"id": "tx_ch1", "waveform": "step", "target": "etio", "channel_idx": 1, "effect": "ch1"},
                {"id": "tx_ch2", "waveform": "step", "target": "etio", "channel_idx": 2, "effect": "ch2"},
            ]
        }

        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            save_state_manual(manual, bdir / "state_manual.json", extra_docs=extra_docs)
            save_patient_block(pb, bdir / "patient_block.json")
            save_mechanism_block(mb, bdir / "mechanism_block.json")
            save_readout_block(rb, bdir / "readout_block.json")
            save_disease_block(db_dual, bdir / "diseases" / f"{db_dual.disease_id}.json")
            save_disease_block(db_single, bdir / "diseases" / f"{db_single.disease_id}.json")
            refresh_v7_blocks_manifest(bdir)

            rep_dual = build_course_report("syn_dual_etio", blocks_dir=bdir)
            self.assertEqual(rep_dual["report_days"], list(REPORT_DAYS))
            self.assertEqual(len(rep_dual["scenarios"]), 4)
            self.assertIn("serum_crp", rep_dual["moved_continuous_items"])
            self.assertNotIn("oxygen_saturation", rep_dual["moved_continuous_items"])

            crp_notx = rep_dual["scenarios"][0]["by_severity"]["moderate"]["continuous"]["serum_crp"]
            self.assertIsNotNone(crp_notx["onset_10pct_h"])
            self.assertIsNotNone(crp_notx["t50_rise_h"])
            self.assertGreater(crp_notx["peak_val"], 50.0)
            self.assertIsNone(crp_notx["tx_half_decline_h"])

            crp_both = rep_dual["scenarios"][-1]["by_severity"]["moderate"]["continuous"]["serum_crp"]
            self.assertIsNotNone(crp_both["tx_half_decline_h"])

            rep_single = build_course_report("syn_single_etio", blocks_dir=bdir)
            self.assertEqual(len(rep_single["scenarios"]), 2)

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
