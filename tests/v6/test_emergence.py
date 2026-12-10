"""VeSMed V6 emergence verification suite (4 bedside clinical challenges).

All medical terms use Japanese + English per AGENTS.md:
- E1: Unlocalized febrile presentation does NOT prematurely coronate
  肺炎 / Pneumonia (pneumonia) before 胸部画像 / Chest imaging and
  尿定性・尿沈渣 / Urinalysis; dirty urine + negative chest consolidation
  flips cleanly to 急性腎盂腎炎 / Acute pyelonephritis (acute_pyelonephritis).
- E2: 2-stage (0h -> 48h) POMDP + viable organism sterilization physics
  emergently orders 血液培養陽性 / Blood culture positivity
  (blood_culture_positivity) BEFORE 全身抗菌薬 / Systemic antibiotics in febrile
  sepsis, while ordering zero blood cultures in pure
  肝細胞障害型薬物性肝障害 / Hepatocellular DILI (dili_hepatocellular).
- E3: Additive 6-channel superposition + Noisy-OR + Occam's prior crowns
  細菌性肺炎＋ウイルス性肺炎 / Bacterial pneumonia + Viral pneumonia
  (bacterial_pneumonia+viral_pneumonia) when both viral rapid assay and severe
  bacterial consolidation/procalcitonin signatures co-occur, while keeping
  co-infection < 0.15 on pure ウイルス性肺炎 / Viral pneumonia (viral_pneumonia).
- E4: Full 9-card synthetic mutual recognition & parent-deletion zero false
  coronation self-check.
"""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from v6.inference import infer_posterior
from v6.physiology import verify_organ_hard_constraints
from v6.poker_decision import (
     SYSTEMIC_ANTIMICROBIAL_ACTIONS,
    evaluate_actions_poker,
    rank_next_tests_poker,
)
from v6.schema import (
    DiseaseCard,
    V6Exposure,
    V6Observation,
    V6Patient,
    load_all_cards,
    load_v6_vocab,
)
from v6.selfcheck import run_selfcheck


CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6FirstPrinciplesEmergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    @staticmethod
    def _build_unlocalized_febrile_patient() -> V6Patient:
        """Round-1 pre-imaging, pre-urinalysis febrile presentation:
        体温 / Body temperature 40.4 degC, 白血球数 / White blood cell count 13.4,
        好中球分画 / Neutrophil fraction 85.5%, CRP / C-reactive protein 215 mg/L,
        ナトリウム / Sodium 132 mmol/L, AST / Aspartate aminotransferase 56 U/L,
        ALT / Alanine aminotransferase 47 U/L, LDH / Lactate dehydrogenase 388 U/L,
        経皮的酸素飽和度 / SpO2 96%, 呼吸数 / Respiratory rate 12/min,
        咳嗽 / Cough = 0, 呼吸困難 / Dyspnea = 0, 断続性ラ音 / Crackles = 1.
        """
        return V6Patient(
            case_id="UNLOCALIZED_FEVER_PRE_WORKUP",
            observations=(
                V6Observation("body_temperature", 0.0, 40.4),
                V6Observation("white_blood_cell_count", 0.0, 13.4),
                V6Observation("neutrophil_fraction", 0.0, 85.5),
                V6Observation("serum_crp", 0.0, 215.0),
                V6Observation("serum_sodium", 0.0, 132.0),
                V6Observation("serum_ast", 0.0, 56.0),
                V6Observation("serum_alt", 0.0, 47.0),
                V6Observation("serum_ldh", 0.0, 388.0),
                V6Observation("oxygen_saturation", 0.0, 96.0),
                V6Observation("respiratory_rate", 0.0, 12.0),
                V6Observation("cough", 0.0, 0.0),
                V6Observation("dyspnea", 0.0, 0.0),
                V6Observation("crackles", 0.0, 1.0),
            ),
            now_h=0.0,
        )

    def test_e1_unlocalized_fever_no_premature_pneumonia_coronation_and_urine_flip(self) -> None:
        """Test E1: Unlocalized systemic fever must not prematurely coronate 肺炎 / Pneumonia,
        must surface both 胸部画像 / Chest imaging and 尿定性・尿沈渣 / Urinalysis in top EVOI,
        and must flip cleanly to 急性腎盂腎炎 / Acute pyelonephritis once pyuria + negative chest
        consolidation arrive.
        """
        assert self.vocab is not None
        pat_r1 = self._build_unlocalized_febrile_patient()
        post_r1 = infer_posterior(self.cards, pat_r1, self.vocab)

        # 1. Must NOT coronate at leaf or parent level before chest imaging & urinalysis
        self.assertNotEqual(post_r1.verdict, "identified")
        self.assertNotEqual(post_r1.parent_verdict, "identified")
        self.assertLess(post_r1.parent_post["pneumonia"], 0.80)

        competing_mass = (
            post_r1.parent_post.get("urinary_infection", 0.0)
            + post_r1.primary_Plus_coinfection_belief.get("__unknown__", 0.0)
        )
        self.assertGreaterEqual(competing_mass, 0.20)

        # 2. Top EVOI workup orders must include BOTH chest imaging AND urinary workup / rapid antigen
        dec_r1 = evaluate_actions_poker(self.cards, pat_r1, post_r1)
        top_orders = rank_next_tests_poker(self.cards, pat_r1, post_r1, dec_r1, self.vocab, top_k=8)
        ordered_ids = {t.item_id for t in top_orders}

        chest_imaging_ids = {"pulmonary_consolidation", "pulmonary_infiltrate", "ground_glass_opacity"}
        urinalysis_ids = {
            "urine_wbc_per_hpf",
            "urine_leukocyte_esterase_positivity",
            "urine_nitrite_positivity",
        }
        urinary_or_rapid_ids = urinalysis_ids | {"legionella_urinary_antigen"}

        self.assertTrue(
            bool(ordered_ids & chest_imaging_ids),
            f"Expected 胸部画像 / Chest imaging in top EVOI orders, got {ordered_ids}",
        )
        self.assertTrue(
            bool(ordered_ids & urinalysis_ids),
            f"Expected 尿定性・尿沈渣 / Urinalysis in top EVOI orders, got {ordered_ids}",
        )
        self.assertTrue(
            bool(ordered_ids & urinary_or_rapid_ids),
            f"Expected urinary workup / rapid antigen in top EVOI orders, got {ordered_ids}",
        )

        # 3. Add dirty urine (膿尿・亜硝酸塩陽性 / Pyuria & nitrite positivity) + negative chest consolidation
        pat_pyelo = V6Patient(
            case_id="UNLOCALIZED_FEVER_AFTER_URINALYSIS_AND_CXR",
            observations=pat_r1.observations
            + (
                V6Observation("pulmonary_consolidation", 0.0, 0.0),
                V6Observation("urine_wbc_per_hpf", 0.0, 65.0),
                V6Observation("urine_leukocyte_esterase_positivity", 0.0, 1.0),
                V6Observation("urine_nitrite_positivity", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_pyelo = infer_posterior(self.cards, pat_pyelo, self.vocab)
        self.assertEqual(post_pyelo.top_hypothesis, "acute_pyelonephritis")
        self.assertEqual(post_pyelo.verdict, "identified")
        self.assertEqual(post_pyelo.parent_verdict, "identified")
        self.assertGreater(post_pyelo.disease_post["acute_pyelonephritis"], 0.90)
        self.assertGreater(post_pyelo.parent_post["urinary_infection"], 0.88)

    def test_e2_culture_before_antibiotics_emerges_for_sepsis_not_for_dili(self) -> None:
        """Test E2: 血液培養陽性 / Blood culture positivity (blood_culture_positivity)
        emerges in pre_action_specimens before 全身抗菌薬 / Systemic antibiotics on febrile
        sepsis, and stays empty () on pure 肝細胞障害型薬物性肝障害 / Hepatocellular DILI.
        """
        assert self.vocab is not None

        # A. Febrile infection patient -> systemic antibiotics recommended, blood culture ordered BEFORE antibiotics
        pat_sepsis = self._build_unlocalized_febrile_patient()
        post_sepsis = infer_posterior(self.cards, pat_sepsis, self.vocab)
        dec_sepsis = evaluate_actions_poker(self.cards, pat_sepsis, post_sepsis)

        self.assertEqual(dec_sepsis.status, "recommend_action")
        assert dec_sepsis.recommended_strategy is not None
        self.assertTrue(
            any(aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS for aid in dec_sepsis.recommended_strategy.action_ids),
            f"Expected systemic antimicrobial action, got {dec_sepsis.recommended_strategy.strategy_id}",
        )
        self.assertIn("blood_culture_positivity", dec_sepsis.pre_action_specimens)
        net_pre, net_post = dec_sepsis.culture_evoi_48h["blood_culture_positivity"]
        self.assertGreater(net_pre, 0.0)
        self.assertGreater(net_pre, net_post)

        # B. Pure 肝細胞障害型薬物性肝障害 / Hepatocellular DILI (dili_hepatocellular) -> zero blood culture ordered
        pat_dili = V6Patient(
            case_id="PURE_HEPATOCELLULAR_DILI",
            observations=(
                V6Observation("serum_alt", 0.0, 1300.0),
                V6Observation("serum_ast", 0.0, 950.0),
                V6Observation("serum_alkaline_phosphatase", 0.0, 150.0),
                V6Observation("serum_bilirubin_total", 0.0, 4.5),
                V6Observation("body_temperature", 0.0, 36.9),
                V6Observation("white_blood_cell_count", 0.0, 6.8),
                V6Observation("serum_crp", 0.0, 8.0),
            ),
            exposures=(V6Exposure("suspected_hepatotoxic_drug", -336.0, None),),
            now_h=0.0,
        )
        post_dili = infer_posterior(self.cards, pat_dili, self.vocab)
        dec_dili = evaluate_actions_poker(self.cards, pat_dili, post_dili)

        self.assertEqual(post_dili.top_hypothesis, "dili_hepatocellular")
        assert dec_dili.recommended_strategy is not None
        self.assertEqual(dec_dili.recommended_strategy.strategy_id, "stop_suspected_drug")
        self.assertEqual(dec_dili.pre_action_specimens, ())
        dili_pre, dili_post = dec_dili.culture_evoi_48h["blood_culture_positivity"]
        self.assertLessEqual(dili_pre, 0.0)
        self.assertAlmostEqual(dili_pre, dili_post, places=6)

    def test_e3_coinfection_superposition_emerges_only_when_warranted(self) -> None:
        """Test E3: Additive superposition crowns 細菌性肺炎＋ウイルス性肺炎 /
        Bacterial pneumonia + Viral pneumonia on dual viral-PCR(+) + severe bacterial
        consolidation/procalcitonin presentation, while Occam's prior keeps single
        ウイルス性肺炎 / Viral pneumonia on top (co-infection < 0.15) for pure viral pneumonia.
        """
        assert self.vocab is not None

        # A. Dual-infection presentation: respiratory_viral_antigen_or_pcr(+) + CRP 380, PCT 14.0, WBC 21.0, consolidation(+), purulent sputum(+)
        pat_dual = V6Patient(
            case_id="DUAL_VIRAL_BACTERIAL_PNEUMONIA",
            observations=(
                V6Observation("respiratory_viral_antigen_or_pcr", 0.0, 1.0),
                V6Observation("serum_crp", 0.0, 380.0),
                V6Observation("serum_procalcitonin", 0.0, 14.0),
                V6Observation("white_blood_cell_count", 0.0, 21.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("purulent_sputum", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_dual = infer_posterior(self.cards, pat_dual, self.vocab)
        self.assertIn("+", post_dual.top_hypothesis)
        self.assertEqual(
            frozenset(post_dual.top_hypothesis.split("+")),
            frozenset(("bacterial_pneumonia", "viral_pneumonia")),
        )
        pair_prob = post_dual.primary_Plus_coinfection_belief[post_dual.top_hypothesis]
        self.assertGreater(pair_prob, post_dual.primary_Plus_coinfection_belief["viral_pneumonia"])
        self.assertGreater(pair_prob, post_dual.primary_Plus_coinfection_belief["bacterial_pneumonia"])

        dec_dual = evaluate_actions_poker(self.cards, pat_dual, post_dual)
        self.assertEqual(dec_dual.status, "recommend_action")
        assert dec_dual.recommended_strategy is not None
        self.assertTrue(
            any(
                aid in ("start_betalactam_antibiotics", "start_antibiotics")
                for aid in dec_dual.recommended_strategy.action_ids
            ),
            f"Expected antibacterial coverage for co-infection, got {dec_dual.recommended_strategy.strategy_id}",
        )

        # B. Pure viral control: respiratory_viral_antigen_or_pcr(+) + moderate fever, normal WBC 5.4, low CRP 24, low PCT 0.08, GGO(+)
        pat_pure_viral = V6Patient(
            case_id="PURE_VIRAL_PNEUMONIA_CONTROL",
            observations=(
                V6Observation("respiratory_viral_antigen_or_pcr", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 38.8),
                V6Observation("white_blood_cell_count", 0.0, 5.4),
                V6Observation("serum_crp", 0.0, 24.0),
                V6Observation("serum_procalcitonin", 0.0, 0.08),
                V6Observation("ground_glass_opacity", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_viral = infer_posterior(self.cards, pat_pure_viral, self.vocab)
        self.assertEqual(post_viral.top_hypothesis, "viral_pneumonia")
        total_coinfection_mass = sum(post_viral.coinfection_post.values())
        self.assertLess(total_coinfection_mass, 0.15)

    def test_e4_ten_card_organ_constraints_and_synthetic_selfcheck(self) -> None:
        """Test E4: All 10 Weight-Space disease cards pass organ faucet hard constraints,
        10/10 synthetic mutual recognition, and 0/10 false coronation under true-parent deletion.
        """
        self.assertEqual(len(self.cards), 10)
        self.assertIn("acute_pyelonephritis", self.cards)
        self.assertIn("obstructive_pyelonephritis", self.cards)
        self.assertEqual(verify_organ_hard_constraints(), [])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_selfcheck(CARDS_DIR)
        out = buf.getvalue()
        self.assertEqual(rc, 0, f"run_selfcheck failed:\n{out}")
        self.assertIn("leaf top-1 = 10/10", out)
        self.assertIn("parent top-1 = 10/10", out)
        self.assertIn("false coronation = 0/10", out)


if __name__ == "__main__":
    unittest.main()
