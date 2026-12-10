"""V6 推理层与打牌决策层硬性单元测试：
1. 轨迹级有界意外定理（合并症极端血糖 515->198 不掀翻主诊断，自动归入 residual_items）；
2. 治疗未生效（耐药/引流前）分支后验推断；
3. 整手底牌范围 + 保命红线（75% ウイルス性 + 25% 細菌性 -> 经验性覆盖 β-ラクタム系薬）；
4. 出牌改变价值 EVOI vs 香农熵（同治法亚型检查 EVOI=0 自动让位给改变治法的检查）；
5. 牌堆外鬼牌（髄膜炎所见不在肺/肝胆牌堆内 -> expand_list 零假加冕）。
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from vocab.vocab import Vocab, load_vocab
from v6.inference import LOG_EPS_OUTLIER, infer_posterior
from v6.physiology import BATHTUB_SPECS
from v6.poker_decision import evaluate_actions_poker, rank_next_tests_poker
from v6.rolling_horizon import extract_sealed_envelope, run_rolling_horizon_case
from v6.schema import (
    ActionEffect,
    DiseaseCard,
    FocalReadout,
    RangeH,
    V6ActionEvent,
    V6Exposure,
    V6Observation,
    V6Patient,
    load_v6_vocab,
)


def _make_toy_card(
    vocab: Vocab,
    disease_id: str,
    parent_group: str,
    name_ja: str,
    name_en: str,
    driver_mode: str,
    channels: dict[str, tuple[float, float]],
    actions: dict[str, tuple[float, float]],
    focals: dict[str, FocalReadout],
    plateau_h: tuple[float, float] | None = None,
) -> DiseaseCard:
    non_bath = set(vocab.items.keys()) - set(BATHTUB_SPECS.keys())
    unaff = frozenset(non_bath - set(focals.keys()))
    return DiseaseCard(
        disease_id=disease_id,
        parent_group=parent_group,
        name_ja=name_ja,
        name_en=name_en,
        vocab_version=vocab.version,
        distilled_from="unit_test_fixture",
        driver_mode=driver_mode,
        onset_window_h=RangeH(12.0, 96.0) if driver_mode == "exposure" else RangeH(-96.0, -12.0),
        ramp_up_h=RangeH(6.0, 24.0),
        fire_decay_hl_h=RangeH(6.0, 18.0),
        plateau_h=RangeH(*plateau_h) if plateau_h else None,
        channel_drives={k: RangeH(*v) for k, v in channels.items()},
        action_effects={k: ActionEffect(k, v[0], v[1]) for k, v in actions.items()},
        focal_readouts=focals,
        unaffected=unaff,
    )


class TestInferenceAndPokerDecision(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_vocab()
        cls.bact_pna_a = _make_toy_card(
            cls.vocab,
            "bact_pna_subtype_a",
            "pneumonia",
            "定型細菌性肺炎A",
            "Bacterial pneumonia subtype A",
            "persistent_lesion",
            channels={"il6_push": (1.0, 1.5), "alveolar_shunt": (0.7, 1.1)},
            actions={"start_betalactam_antibiotics": (0.0, 0.90)},
            focals={
                "pulmonary_consolidation": FocalReadout("pulmonary_consolidation", "binary", p_present=0.88),
                "purulent_sputum": FocalReadout("purulent_sputum", "binary", p_present=0.82),
                "pleural_effusion": FocalReadout("pleural_effusion", "binary", p_present=0.75),
            },
        )
        cls.bact_pna_b = _make_toy_card(
            cls.vocab,
            "bact_pna_subtype_b",
            "pneumonia",
            "定型細菌性肺炎B",
            "Bacterial pneumonia subtype B",
            "persistent_lesion",
            channels={"il6_push": (1.0, 1.5), "alveolar_shunt": (0.7, 1.1)},
            actions={"start_betalactam_antibiotics": (0.0, 0.90)},
            focals={
                "pulmonary_consolidation": FocalReadout("pulmonary_consolidation", "binary", p_present=0.88),
                "purulent_sputum": FocalReadout("purulent_sputum", "binary", p_present=0.82),
                "pleural_effusion": FocalReadout("pleural_effusion", "binary", p_present=0.08),
            },
        )
        cls.viral_pna = _make_toy_card(
            cls.vocab,
            "viral_pna",
            "pneumonia",
            "ウイルス性肺炎",
            "Viral pneumonia",
            "self_limited",
            channels={"il6_push": (0.25, 0.45), "ifna_brake": (0.8, 1.2), "alveolar_shunt": (0.4, 0.7)},
            actions={"start_antivirals": (0.5, 0.70)},
            focals={
                "ground_glass_opacity": FocalReadout("ground_glass_opacity", "binary", p_present=0.85),
                "cough": FocalReadout("cough", "binary", p_present=0.85),
            },
            plateau_h=(72.0, 144.0),
        )
        cls.biliary_obs = _make_toy_card(
            cls.vocab,
            "biliary_obs",
            "biliary",
            "肝外胆管閉塞",
            "Extrahepatic biliary obstruction",
            "persistent_lesion",
            channels={"biliary_stasis": (0.9, 1.4)},
            actions={"ercp_biliary_drainage": (0.0, 0.94)},
            focals={
                "biliary_duct_dilation": FocalReadout("biliary_duct_dilation", "binary", p_present=0.88),
                "right_upper_quadrant_pain": FocalReadout("right_upper_quadrant_pain", "binary", p_present=0.75),
            },
        )

    def test_bounded_surprise_theorem_with_diabetic_hyperglycemia(self) -> None:
        """合并症极端血糖轨迹 (515 -> 240 -> 185 mg/dL) 对肺炎卡的单条目惩罚严格 >= ln(0.05)，且被列入残余所见。"""
        patient = V6Patient(
            case_id="PNA_WITH_DM",
            observations=(
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("serum_crp", 0.0, 185.0),
                V6Observation("white_blood_cell_count", 0.0, 17.5),
                V6Observation("oxygen_saturation", 0.0, 91.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("purulent_sputum", 0.0, 1.0),
                # 未控糖尿病血糖轨迹（两张卡都把 serum_glucose 放在 unaffected）
                V6Observation("serum_glucose", 0.0, 515.0),
                V6Observation("serum_glucose", 24.0, 240.0),
                V6Observation("serum_glucose", 48.0, 185.0),
            ),
            now_h=48.0,
        )
        cards = {"bact_a": self.bact_pna_a, "biliary": self.biliary_obs}
        post = infer_posterior(cards, patient, self.vocab)
        self.assertGreater(post.disease_post["bact_a"], 0.95)
        glucose_bf = post.fits["bact_a"].item_log_bf["serum_glucose"]
        self.assertGreaterEqual(glucose_bf, LOG_EPS_OUTLIER - 0.05)
        self.assertIn("serum_glucose", post.fits["bact_a"].residual_items)

    def test_treatment_non_response_branch_inference(self) -> None:
        """当第 0 小时给药但第 24~48 小时高烧和 CRP/WBC 仍在冲顶，引擎推断该次药物大概率未起效，而不误判非该病。"""
        chole = _make_toy_card(
            self.vocab,
            "cholecystitis",
            "biliary",
            "急性胆嚢炎",
            "Acute cholecystitis",
            "persistent_lesion",
            channels={"il6_push": (0.9, 1.4)},
            actions={
                "start_antibiotics": (0.20, 0.55),
                "cholecystectomy_or_gallbladder_drainage": (0.0, 0.95),
            },
            focals={
                "gallbladder_wall_thickening": FocalReadout("gallbladder_wall_thickening", "binary", p_present=0.90),
                "right_upper_quadrant_tenderness": FocalReadout("right_upper_quadrant_tenderness", "binary", p_present=0.88),
            },
        )
        patient = V6Patient(
            case_id="CHOLE_ABX_NONRESP",
            observations=(
                V6Observation("body_temperature", 0.0, 38.6),
                V6Observation("body_temperature", 24.0, 39.1),
                V6Observation("body_temperature", 48.0, 39.2),
                V6Observation("white_blood_cell_count", 0.0, 14.0),
                V6Observation("white_blood_cell_count", 48.0, 19.5),
                V6Observation("serum_crp", 0.0, 110.0),
                V6Observation("serum_crp", 48.0, 220.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
            ),
            actions=(V6ActionEvent("start_antibiotics", 0.0),),
            now_h=48.0,
        )
        post = infer_posterior({"cholecystitis": chole, "viral_pna": self.viral_pna}, patient, self.vocab)
        self.assertEqual(post.verdict, "identified")
        p_abx_worked = post.fits["cholecystitis"].action_efficacy_post["start_antibiotics"]
        # 先验 p_effective=0.55，看到 48h 仍高热 WBC 19.5 后，生效后验显著下降
        self.assertLess(p_abx_worked, 0.35)

    def test_poker_whole_range_redline_and_evoi_vs_entropy(self) -> None:
        """打牌决策核心验证：
        1. 即使ウイルス性肺炎占多数（~70%），只要重度細菌性肺炎占 ~30%，保命红线促使先上 β-ラクタム系薬；
        2. 两个治法完全相同的細菌性肺炎亚型 A/B 各占 ~40%，胆道閉塞占 ~20%：
           - 胸水(pleural_effusion)能大幅区分 A vs B（高熵减），但不改变治法 -> EVOI 接近 0；
           - 胆管拡張(biliary_duct_dilation)一旦阳性就把治法翻转为 ERCP -> EVOI 显著高于胸水！"""
        # 场景 1：70% viral vs 30% severe bacterial
        cards_1 = {"viral_pna": self.viral_pna, "bact_a": self.bact_pna_a}
        pat_ambig = V6Patient(
            case_id="AMBIG_PNA",
            observations=(
                V6Observation("body_temperature", 0.0, 38.8),
                V6Observation("oxygen_saturation", 0.0, 92.5),
                V6Observation("serum_crp", 0.0, 55.0),
                V6Observation("white_blood_cell_count", 0.0, 9.2),
                V6Observation("cough", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_1 = infer_posterior(cards_1, pat_ambig, self.vocab)
        # 构造显式 72% viral / 28% bacterial 信念测试保命红线出牌
        post_1.disease_post = {"viral_pna": 0.72, "bact_a": 0.28}
        post_1.verdict = "split"
        dec_1 = evaluate_actions_poker(cards_1, pat_ambig, post_1)
        self.assertEqual(dec_1.status, "recommend_action")
        assert dec_1.recommended_strategy is not None
        self.assertEqual(dec_1.recommended_strategy.strategy_id, "start_betalactam_antibiotics")

        # 场景 2a：纯粹同治法亚型之争（亚型 A 50% vs 亚型 B 50%，最优出牌都是 β-ラクタム系薬）
        # 胸水(pleural_effusion)能大幅降低诊断熵（info_gain > 0.20），但不管阴阳都不改治法 -> EVOI 严格等于 0！
        cards_2a = {"bact_a": self.bact_pna_a, "bact_b": self.bact_pna_b}
        pat_2 = V6Patient(
            case_id="SUBTYPE_VS_ACTION_FLIP",
            observations=(V6Observation("body_temperature", 0.0, 38.2),),
            now_h=0.0,
        )
        post_2a = infer_posterior(cards_2a, pat_2, self.vocab)
        post_2a.disease_post = {"bact_a": 0.50, "bact_b": 0.50}
        post_2a.verdict = "split"
        dec_2a = evaluate_actions_poker(cards_2a, pat_2, post_2a)
        tests_2a = {t.item_id: t for t in rank_next_tests_poker(cards_2a, pat_2, post_2a, dec_2a, self.vocab, top_k=20)}
        self.assertIn("pleural_effusion", tests_2a)
        self.assertGreater(tests_2a["pleural_effusion"].info_gain_nats, 0.20)
        self.assertEqual(tests_2a["pleural_effusion"].evoi, 0.0)
        self.assertEqual(tests_2a["pleural_effusion"].p_action_flip, 0.0)

        # 场景 2b：加入治法完全不同的胆道閉塞 (24% -> 需 ERCP)：胆管拡張(biliary_duct_dilation)的 EVOI 远超胸水！
        cards_2b = {"bact_a": self.bact_pna_a, "bact_b": self.bact_pna_b, "biliary": self.biliary_obs}
        post_2b = infer_posterior(cards_2b, pat_2, self.vocab)
        post_2b.disease_post = {"bact_a": 0.38, "bact_b": 0.38, "biliary": 0.24}
        post_2b.verdict = "split"
        dec_2b = evaluate_actions_poker(cards_2b, pat_2, post_2b)
        ranked_tests = rank_next_tests_poker(cards_2b, pat_2, post_2b, dec_2b, self.vocab, top_k=20)
        by_id = {t.item_id: t for t in ranked_tests}
        self.assertGreater(by_id["biliary_duct_dilation"].evoi, by_id["pleural_effusion"].evoi)
        self.assertGreater(by_id["biliary_duct_dilation"].p_action_flip, 0.50)
        idx_bil = [t.item_id for t in ranked_tests].index("biliary_duct_dilation")
        idx_pleural = [t.item_id for t in ranked_tests].index("pleural_effusion")
        self.assertLess(idx_bil, idx_pleural)

    def test_out_of_deck_meningitis_triggers_expand_list(self) -> None:
        """名单里只有肺炎和胆管閉塞时，输入典型的急性細菌性髄膜炎观察（髄液細胞数 2400 + 項部硬直 + 髄液蛋白高），必须诚实报 expand_list！"""
        pat_meningitis = V6Patient(
            case_id="OUT_OF_DECK_MENINGITIS",
            observations=(
                V6Observation("body_temperature", 0.0, 39.5),
                V6Observation("serum_crp", 0.0, 210.0),
                V6Observation("neck_stiffness", 0.0, 1.0),
                V6Observation("altered_mental_status", 0.0, 1.0),
                V6Observation("csf_wbc_count", 0.0, 2400.0),
                V6Observation("csf_protein", 0.0, 260.0),
                V6Observation("csf_glucose", 0.0, 18.0),
                V6Observation("pulmonary_consolidation", 0.0, 0.0),
            ),
            now_h=12.0,
        )
        cards = {"bact_a": self.bact_pna_a, "viral_pna": self.viral_pna, "biliary": self.biliary_obs}
        post = infer_posterior(cards, pat_meningitis, self.vocab)
        self.assertEqual(post.verdict, "expand_list")
        dec = evaluate_actions_poker(cards, pat_meningitis, post)
        self.assertEqual(dec.status, "abstain_expand_list")

    def test_rolling_horizon_sealed_clincher_unsealing(self) -> None:
        """双钟动态迷雾打牌验证：
        1. 首轮浓雾（无快速抗原、遮蔽影像）下，定型細菌性肺炎与レジオネラ肺炎分裂，打牌层稳妥覆盖，EVOI 主动点名尿中レジオネラ抗原；
        2. 第二轮拆开 confirmatory_evidence 密封信封（Legionella urinary antigen positive）后，信念坍缩至レジオネラ肺炎并精准出牌 start_atypical_coverage。"""
        v6_vocab = load_v6_vocab()
        bact_card = _make_toy_card(
            v6_vocab,
            "bact_cap",
            "pneumonia",
            "細菌性肺炎",
            "Bacterial pneumonia",
            "persistent_lesion",
            channels={"il6_push": (1.0, 1.4), "alveolar_shunt": (0.7, 1.1)},
            actions={"start_betalactam_antibiotics": (0.0, 0.90)},
            focals={
                "pulmonary_consolidation": FocalReadout("pulmonary_consolidation", "binary", p_present=0.85),
                "pneumococcal_rapid_antigen": FocalReadout("pneumococcal_rapid_antigen", "binary", p_present=0.60),
            },
        )
        leg_card = _make_toy_card(
            v6_vocab,
            "legionella_cap",
            "pneumonia",
            "レジオネラ肺炎",
            "Legionella pneumonia",
            "persistent_lesion",
            channels={"il6_push": (1.0, 1.4), "alveolar_shunt": (0.7, 1.1)},
            actions={"start_atypical_coverage": (0.0, 0.92), "start_betalactam_antibiotics": (1.0, 1.0)},
            focals={
                "pulmonary_consolidation": FocalReadout("pulmonary_consolidation", "binary", p_present=0.82),
                "legionella_urinary_antigen": FocalReadout("legionella_urinary_antigen", "binary", p_present=0.86),
            },
        )
        synth_case = {
            "case_id": "SYNTH_ROLLING_LEGIONELLA",
            "snapshot_day": 0,
            "observations": [
                {"axis_id": "body_temperature", "value": 39.6, "unit": "C", "day": 0},
                {"axis_id": "serum_crp", "value": 190.0, "unit": "mg/L", "day": 0},
                {"axis_id": "white_blood_cell_count", "value": 15.2, "unit": "10^9/L", "day": 0},
                {"axis_id": "oxygen_saturation", "value": 90.0, "unit": "%", "day": 0},
            ],
            "imaging": [
                {"axis_id": "pulmonary_consolidation", "value": 1, "day": 0},
            ],
            "confirmatory_evidence": {
                "use_in_ranking": False,
                "items": [
                    {"what": "Legionella urinary antigen (BinaxNOW)", "day": 0, "result": "positive"},
                ],
            },
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rolling_case.json"
            p.write_text(json.dumps(synth_case), encoding="utf-8")
            env = extract_sealed_envelope(p)
            self.assertEqual(len(env), 1)
            self.assertEqual(env[0].item_id, "legionella_urinary_antigen")
            self.assertEqual(env[0].value, 1.0)

            ep = run_rolling_horizon_case(
                p,
                {"bact_cap": bact_card, "legionella_cap": leg_card},
                v6_vocab,
                true_leaf="legionella_cap",
                true_parent="pneumonia",
                expected_actions=("start_atypical_coverage", "start_betalactam_antibiotics+start_atypical_coverage"),
            )
            # 第 1 轮信封尚未拆开，双方约五五开 (split)
            self.assertEqual(ep.rounds[0].verdict, "split")
            self.assertEqual(ep.rounds[0].newly_unsealed, ())
            # EVOI 主动点名尿中レジオネラ抗原并在后续轮次拆开信封，最终精准 identified 为 legionella_cap！
            self.assertIn("legionella_urinary_antigen(+)", ep.unsealed_clinchers)
            self.assertEqual(ep.rounds[-1].top_leaf, "legionella_cap")
            self.assertEqual(ep.rounds[-1].verdict, "identified")
            self.assertGreater(ep.rounds[-1].top_leaf_prob, 0.95)


if __name__ == "__main__":
    unittest.main()
