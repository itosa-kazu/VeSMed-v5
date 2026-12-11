"""VeSMed V6 Phase-7 first-principles emergence verification suite (S1-S5).

All medical terms use 日本語 + English (+ ID) per AGENTS.md:
- S1: 3-channel systemic multi-organ `U_open` basis + elimination of phantom shock-spillover
  hepatobiliary claiming (`総ビリルビン / Total bilirubin [serum_bilirubin_total]`,
  `直接ビリルビン / Direct bilirubin [serum_bilirubin_direct]`) + symmetric gross organ
  symptom grounding (`喀血・肺出血 / Hemoptysis [hemoptysis]`, `黄疸 / Jaundice [jaundice]`)
  + `O(N_obs)`-invariant `bounded_pos_gain` prevents false `coinfection_identified` on
  out-of-deck `重症黄疸型レプトスピラ症（ワイル病） / Severe icteric leptospirosis (Weil's disease)`.
- S2: Standard routine blood culture fastidious exclusion (`血液培養陽性 / Blood culture
  positivity [blood_culture_positivity = 1]` rules out pure `atypical_intracellular`
  `レジオネラ肺炎 / Legionella pneumonia [legionella_pneumonia]`) + narrow-spectrum
  `ベンジルペニシリン・アンピシリン / Benzylpenicillin or ampicillin [benzylpenicillin]`
  resolution and pneumococcal AST targeted de-escalation.
- S3: Slow macrophage resorption (`t_1/2 = 192h`) of morphological `imaging` exudates
  (`肺浸潤影（コンソリデーション） / Pulmonary consolidation [pulmonary_consolidation]`,
  `胸水 / Pleural effusion [pleural_effusion]`), exponential Markov persistence innovation
  weights on repeated binary observations, and undrained closed-space parapneumonic
  collection decay floor preserve `細菌性肺炎（定型肺炎） / Bacterial pneumonia
  [bacterial_pneumonia]` identification under `ベンジルペニシリン / Benzylpenicillin`.
- S4: Etiology-grounded coupling `eta_cs` for `全身ステロイド投与の開始 / Start systemic
  corticosteroids [start_corticosteroids]` prevents blind pre-ultrasound corticosteroid
  play on afebrile obstructive jaundice (`肝外胆管閉塞 / Extrahepatic biliary obstruction
  [biliary_obstruction]`), preferring `経過観察 / Watchful waiting [wait_and_observe]` +
  EVOI #1 `胆管拡張 / Biliary duct dilation [biliary_duct_dilation]` until ultrasound
  flips play to `ERCP・胆道ドレナージ / ERCP or biliary drainage [ercp_biliary_drainage]`.
- S5: Full `U1-U10` organ faucet hard constraints (`0` violations) and `O(1)` open-world
  normal-lab invariance under the 3-channel multi-organ `U_open` basis.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from v6.inference import infer_posterior, prepare_patient_evidence
from v6.microbiology import (
    parse_ast_susceptibility_profile,
    resolve_agents_from_action,
    routine_culturable_fraction,
)
from v6.physiology import verify_organ_hard_constraints
from v6.poker_decision import (
    evaluate_actions_poker,
    rank_next_tests_poker,
    recommend_culture_guided_regimen,
)
from v6.schema import (
    DiseaseCard,
    V6ActionEvent,
    V6Observation,
    V6Patient,
    load_all_cards,
    load_v6_vocab,
)

CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6Phase7Emergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_s1_three_channel_open_world_basis_and_phantom_bilirubin_elimination(self) -> None:
        """S1: Non-hepatobiliary cards do not phantom-claim `serum_bilirubin_total`/`direct`,
        and out-of-deck multi-organ `重症黄疸型レプトスピラ症 / Weil's disease` mimic outputs
        `expand_list` without false `acute_pyelonephritis+viral_pneumonia` coronation.
        """
        assert self.vocab is not None

        for non_hep_id in ("acute_pyelonephritis", "obstructive_pyelonephritis", "bacterial_pneumonia", "viral_pneumonia"):
            claimed_bt = self.cards[non_hep_id].active_bathtub_items()
            self.assertNotIn("serum_bilirubin_total", claimed_bt)
            self.assertNotIn("serum_bilirubin_direct", claimed_bt)
            self.assertNotIn("serum_alkaline_phosphatase", claimed_bt)

        # Multi-day dense serial observations (testing O(N_obs) invariance + 3-channel U_open)
        serial_obs = [
            V6Observation("biliary_duct_dilation", 0.0, 0.0),
            V6Observation("gallbladder_wall_thickening", 0.0, 0.0),
            V6Observation("hydronephrosis_urinary_obstruction", 0.0, 0.0),
            V6Observation("blood_culture_positivity", 0.0, 0.0),
            V6Observation("acute_viral_hepatitis_serology", 0.0, 0.0),
            V6Observation("pulmonary_infiltrate", 0.0, 1.0),
            V6Observation("hemoptysis", 0.0, 1.0),
            V6Observation("jaundice", 0.0, 1.0),
            V6Observation("myalgia", 0.0, 1.0),
            V6Observation("shock", 0.0, 1.0),
            V6Observation("urine_wbc_per_hpf", 0.0, 28.0),
            V6Observation("urine_rbc_per_hpf", 0.0, 45.0),
            V6Observation("urine_protein_dipstick", 0.0, 2.0),
        ]
        for day_i, (crp_v, tbil_v, dbil_v, cr_v, spo2_v, plt_v) in enumerate(
            (
                (285.0, 11.4, 8.2, 4.2, 84.0, 42.0),
                (240.0, 15.2, 10.6, 5.1, 86.0, 38.0),
                (190.0, 17.1, 11.9, 5.5, 88.0, 48.0),
                (110.0, 14.8, 10.1, 4.6, 92.0, 75.0),
                (45.0, 8.6, 5.9, 2.8, 95.0, 140.0),
            )
        ):
            th = float(day_i * 24.0)
            serial_obs.extend(
                (
                    V6Observation("body_temperature", th, 38.8 if day_i < 2 else 37.2),
                    V6Observation("serum_crp", th, crp_v),
                    V6Observation("serum_bilirubin_total", th, tbil_v),
                    V6Observation("serum_bilirubin_direct", th, dbil_v),
                    V6Observation("serum_creatinine", th, cr_v),
                    V6Observation("oxygen_saturation", th, spo2_v),
                    V6Observation("platelet_count", th, plt_v),
                )
            )

        pat_weil = V6Patient(
            case_id="WEIL_DISEASE_MULTIORGAN_MIMIC",
            observations=tuple(serial_obs),
            actions=(V6ActionEvent("start_betalactam_antibiotics", 0.0, "IV ceftriaxone initiated"),),
            now_h=96.0,
        )
        post_w = infer_posterior(self.cards, pat_weil, self.vocab)
        self.assertEqual(post_w.verdict, "expand_list")
        self.assertEqual(post_w.parent_verdict, "expand_list")
        self.assertNotEqual(post_w.verdict, "coinfection_identified")
        self.assertEqual(evaluate_actions_poker(self.cards, pat_weil, post_w).status, "abstain_expand_list")

    def test_s2_fastidious_routine_blood_culture_exclusion_and_benzylpenicillin_ast(self) -> None:
        """S2: Positive routine `blood_culture_positivity` excludes pure intracellular
        `legionella_pneumonia`, resolves `benzylpenicillin`, and de-escalates to `benzylpenicillin`
        on penicillin-susceptible pneumococcal bacteremia.
        """
        assert self.vocab is not None

        self.assertAlmostEqual(routine_culturable_fraction(self.cards["bacterial_pneumonia"].pathogen_distribution), 1.0)
        self.assertEqual(routine_culturable_fraction(self.cards["legionella_pneumonia"].pathogen_distribution), 0.0)
        self.assertEqual(routine_culturable_fraction(self.cards["viral_pneumonia"].pathogen_distribution), 0.0)

        resolved_pcg = resolve_agents_from_action(
            "start_betalactam_antibiotics",
            "Started on empirical intravenous penicillin 2 million IU every 6 hours",
        )
        self.assertEqual(resolved_pcg, ("benzylpenicillin",))

        ast_pcg = parse_ast_susceptibility_profile(
            "Blood cultures positive for Streptococcus pneumoniae serotype 3, sensitive to penicillin."
        )
        self.assertTrue(ast_pcg.pan_susceptible)
        self.assertIn("benzylpenicillin", ast_pcg.confirmed_susceptible_agents)

        pat_bact_cap = V6Patient(
            case_id="BACTEREMIC_PNEUMOCOCCAL_CAP",
            observations=(
                V6Observation("body_temperature", 0.0, 39.3),
                V6Observation("body_temperature", 72.0, 37.3),
                V6Observation("white_blood_cell_count", 0.0, 16.4),
                V6Observation("serum_crp", 0.0, 320.0),
                V6Observation("serum_crp", 72.0, 110.0),
                V6Observation("oxygen_saturation", 0.0, 91.0),
                V6Observation("cough", 0.0, 1.0),
                V6Observation("pleuritic_chest_pain", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("blood_culture_positivity", 24.0, 1.0),
                V6Observation("gram_negative_bacteremia", 24.0, 0.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    "intravenous ceftriaxone 2 g q24h initiated",
                ),
            ),
            now_h=72.0,
        )
        post_cap = infer_posterior(self.cards, pat_bact_cap, self.vocab)
        self.assertFalse(post_cap.fits["legionella_pneumonia"].passes_fit)
        self.assertIn(
            "fastidious_blood_culture_contradiction(blood_culture_positivity)",
            post_cap.fits["legionella_pneumonia"].fit_fail_reasons,
        )
        self.assertEqual(post_cap.top_hypothesis, "bacterial_pneumonia")
        self.assertEqual(post_cap.verdict, "identified")

        reg_deesc = recommend_culture_guided_regimen(
            self.cards,
            pat_bact_cap,
            post_cap,
            pan_susceptible_isolated=ast_pcg.pan_susceptible,
            isolated_group="gpc_streptococci_mssa",
            ast_profile=ast_pcg,
        )
        assert reg_deesc is not None
        self.assertEqual(reg_deesc.regimen_id, "benzylpenicillin")

    def test_s3_slow_morphological_imaging_resorption_and_closed_space_effusion_kinetics(self) -> None:
        """S3: Repeated binary imaging observations use Markov persistence innovation weights,
        and undrained `pleural_effusion` + slow radiographic resorption preserve
        `bacterial_pneumonia` identification under `benzylpenicillin`.
        """
        assert self.vocab is not None

        pat_persist_test = V6Patient(
            case_id="BINARY_PERSISTENCE_WEIGHT_CHECK",
            observations=(
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 96.0, 1.0),
                V6Observation("pulmonary_consolidation", 2880.0, 0.0),
            ),
            now_h=2880.0,
        )
        prep = prepare_patient_evidence(pat_persist_test, self.vocab)
        blk_c = prep["pulmonary_consolidation"][0]
        assert blk_c.obs_weights is not None
        self.assertAlmostEqual(float(blk_c.obs_weights[0]), 1.0, places=6)
        self.assertLess(float(blk_c.obs_weights[1]), 0.40)  # correlated 4d persistence < 0.40
        self.assertAlmostEqual(float(blk_c.obs_weights[2]), 1.0, places=6)  # polarity flip 1 -> 0 has full weight 1.0

        # Bacteremic pneumonia with parapneumonic `pleural_effusion` on IV penicillin (slower Day 4 CRP plateau)
        pat_empyema_cap = V6Patient(
            case_id="PARAPNEUMONIC_EFFUSION_PENICILLIN_CAP",
            observations=(
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("body_temperature", 96.0, 37.8),
                V6Observation("body_temperature", 168.0, 37.0),
                V6Observation("white_blood_cell_count", 0.0, 12.0),
                V6Observation("white_blood_cell_count", 96.0, 15.2),
                V6Observation("white_blood_cell_count", 168.0, 9.4),
                V6Observation("serum_crp", 0.0, 367.0),
                V6Observation("serum_crp", 96.0, 312.0),
                V6Observation("serum_crp", 168.0, 118.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 96.0, 1.0),
                V6Observation("pulmonary_infiltrate", 0.0, 1.0),
                V6Observation("pulmonary_infiltrate", 96.0, 1.0),
                V6Observation("pleural_effusion", 96.0, 1.0),
                V6Observation("pleural_effusion", 168.0, 1.0),
                V6Observation("pleuritic_chest_pain", 0.0, 1.0),
                V6Observation("blood_culture_positivity", 24.0, 1.0),
                V6Observation("gram_negative_bacteremia", 24.0, 0.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    "intravenous penicillin 2 million IU every 6 hours",
                ),
            ),
            now_h=168.0,
        )
        post_emp = infer_posterior(self.cards, pat_empyema_cap, self.vocab)
        self.assertEqual(post_emp.top_hypothesis, "bacterial_pneumonia")
        self.assertEqual(post_emp.verdict, "identified")
        self.assertGreater(
            post_emp.fits["bacterial_pneumonia"].action_efficacy_post["start_betalactam_antibiotics"],
            0.35,
        )

    def test_s4_etiologic_coupling_for_empiric_corticosteroids_pre_ultrasound(self) -> None:
        """S4: Afebrile obstructive jaundice before biliary imaging avoids blind
        `start_corticosteroids` and blind `ercp_biliary_drainage`, orders `biliary_duct_dilation`
        as high-EVOI test, and switches to `ercp_biliary_drainage` once dilation is confirmed.
        """
        assert self.vocab is not None

        pat_lemmel_pre_us = V6Patient(
            case_id="AFEBRILE_OBSTRUCTIVE_JAUNDICE_PRE_US",
            observations=(
                V6Observation("body_temperature", 0.0, 36.7),
                V6Observation("fever_history", 0.0, 0.0),
                V6Observation("systolic_blood_pressure", 0.0, 128.0),
                V6Observation("heart_rate", 0.0, 74.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("pruritus", 0.0, 1.0),
                V6Observation("dark_urine", 0.0, 1.0),
                V6Observation("right_upper_quadrant_pain", 0.0, 1.0),
                V6Observation("serum_bilirubin_total", 0.0, 6.8),
                V6Observation("serum_bilirubin_direct", 0.0, 5.1),
                V6Observation("serum_alkaline_phosphatase", 0.0, 510.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 590.0),
                V6Observation("serum_alt", 0.0, 180.0),
                V6Observation("serum_ast", 0.0, 150.0),
                V6Observation("white_blood_cell_count", 0.0, 6.4),
                V6Observation("serum_crp", 0.0, 4.2),
            ),
            now_h=0.0,
        )
        post_pre = infer_posterior(self.cards, pat_lemmel_pre_us, self.vocab)
        self.assertEqual(post_pre.verdict, "split")
        dec_pre = evaluate_actions_poker(self.cards, pat_lemmel_pre_us, post_pre)
        assert dec_pre.recommended_strategy is not None
        self.assertNotIn("start_corticosteroids", dec_pre.recommended_strategy.action_ids)
        self.assertNotIn("ercp_biliary_drainage", dec_pre.recommended_strategy.action_ids)

        orders_pre = rank_next_tests_poker(self.cards, pat_lemmel_pre_us, post_pre, dec_pre, self.vocab, top_k=5)
        self.assertEqual(orders_pre[0].item_id, "biliary_duct_dilation")
        self.assertGreater(orders_pre[0].evoi, 0.10)

        pat_lemmel_post_us = V6Patient(
            case_id="AFEBRILE_OBSTRUCTIVE_JAUNDICE_POST_US",
            observations=pat_lemmel_pre_us.observations + (V6Observation("biliary_duct_dilation", 0.0, 1.0),),
            now_h=0.0,
        )
        post_after = infer_posterior(self.cards, pat_lemmel_post_us, self.vocab)
        self.assertEqual(post_after.top_hypothesis, "biliary_obstruction")
        self.assertEqual(post_after.verdict, "identified")
        dec_after = evaluate_actions_poker(self.cards, pat_lemmel_post_us, post_after)
        assert dec_after.recommended_strategy is not None
        self.assertEqual(dec_after.recommended_strategy.strategy_id, "ercp_biliary_drainage")

    def test_s5_organ_constraints_and_normal_lab_invariance_regression_gate(self) -> None:
        """S5: `U1-U10` organ constraints have 0 violations and `O(1)` open-world normal-lab
        invariance (`< 0.75 nats` across 10 normal chemistry/ABG labs) holds under 3-channel `U_open`.
        """
        assert self.vocab is not None
        self.assertEqual(verify_organ_hard_constraints(), [])

        base_obs = (
            V6Observation("body_temperature", 0.0, 38.9),
            V6Observation("white_blood_cell_count", 0.0, 14.2),
            V6Observation("serum_crp", 0.0, 150.0),
            V6Observation("pulmonary_consolidation", 0.0, 1.0),
            V6Observation("cough", 0.0, 1.0),
        )
        extra_normal_labs = (
            V6Observation("hemoglobin", 0.0, 14.2),
            V6Observation("serum_potassium", 0.0, 4.1),
            V6Observation("serum_chloride", 0.0, 102.0),
            V6Observation("serum_calcium", 0.0, 9.4),
            V6Observation("serum_magnesium", 0.0, 2.0),
            V6Observation("serum_phosphorus", 0.0, 3.4),
            V6Observation("serum_glucose", 0.0, 98.0),
            V6Observation("arterial_ph", 0.0, 7.40),
            V6Observation("arterial_paco2", 0.0, 39.0),
            V6Observation("serum_bicarbonate", 0.0, 24.0),
        )
        p_small = infer_posterior(self.cards, V6Patient("S5_SMALL", base_obs, now_h=0.0), self.vocab)
        p_large = infer_posterior(self.cards, V6Patient("S5_LARGE", base_obs + extra_normal_labs, now_h=0.0), self.vocab)
        bf_shift = abs(
            p_large.fits["bacterial_pneumonia"].log_bf_vs_unknown
            - p_small.fits["bacterial_pneumonia"].log_bf_vs_unknown
        )
        self.assertLess(bf_shift, 0.75)


if __name__ == "__main__":
    unittest.main()
