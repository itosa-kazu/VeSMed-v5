"""VeSMed V6 Phase-5 first-principles emergence verification suite (Q1-Q6).

All medical terms use Japanese + English (+ ID) per AGENTS.md:
- Q1: Universal structured `mapped_axis_id` + non-viable PCR/antigen vs viable culture
  envelope extraction, `cutoff_day` truncation consistency, and Bush-Jacoby-Medeiros
  beta-lactamase AST de-escalation (`セファゾリン / Cefazolin` vs `セフトリアキソン / Ceftriaxone`).
- Q2: Action ontology subsumption (`ActionSpec.parent_action_id` + orthogonal microbial
  spectrum check) and causal asymmetric washout (`プロカルシトニン / Procalcitonin` rapid
  normalization maintains high treatment efficacy and `経過観察 / Watchful waiting`).
- Q3: Shared systemic physiology (`ショック / Clinical shock`, `拡張期血圧 / Diastolic blood pressure`,
  Hy's Law severe parenchymal necrosis `総ビリルビン / Total bilirubin`, and reactive
  `胆嚢壁肥厚 / Gallbladder wall thickening`) prevents false cross-parent coronation of
  `急性胆嚢炎＋肝細胞障害型薬物性肝障害 / Acute cholecystitis + Hepatocellular DILI` and unsafe
  cholecystectomy.
- Q4: Causal anatomical coupling of mechanical decompression (`尿路閉塞の解除 / Relief of urinary obstruction`
  coupled to `水腎症・尿路閉塞 / Hydronephrosis`) and anchored comorbidity tolerance
  (`腸管壁肥厚 / Bowel wall thickening` enters `top_residuals` without false veto when
  `胆嚢壁肥厚 / Gallbladder wall thickening` anchors `急性胆嚢炎 / Acute cholecystitis`).
- Q5: Probability-conserving open-world `O(1)` normal-lab invariance, out-of-deck
  `急性膵炎 / Acute pancreatitis` (`リパーゼ / Serum lipase`, `アミラーゼ / Serum amylase`,
  `膵腫大・膵周囲炎症 / Pancreatic inflammatory change`) honest `expand_list` abstention,
  and channel-coupled `orderable_assays.json` + pre-antibiotic `血液培養陽性 / Blood culture positivity`.
- Q6: Active-treatment dual bacterial pneumonia superposition
  (`細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia + Legionella pneumonia`)
  stability under `セフトリアキソン / Ceftriaxone` + `アジスロマイシン / Azithromycin` with negative
  `呼吸器ウイルス迅速抗原・PCR陽性 / Respiratory viral antigen or PCR` and positive
  `尿中肺炎球菌抗原・喀痰グラム陽性双球菌陽性 / Pneumococcal rapid antigen or PCR`.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from v6.inference import infer_posterior
from v6.microbiology import parse_ast_susceptibility_profile
from v6.physiology import CHANNELS, compute_organ_trajectories, verify_organ_hard_constraints
from v6.poker_decision import (
    evaluate_actions_poker,
    rank_next_tests_poker,
    recommend_culture_guided_regimen,
)
from v6.rolling_horizon import extract_sealed_envelope
from v6.schema import (
    DiseaseCard,
    V6ActionEvent,
    V6Exposure,
    V6Observation,
    V6Patient,
    load_all_cards,
    load_patient_from_case_json,
    load_v6_vocab,
)

import numpy as np


CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6Phase5Emergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_q1_universal_sealed_envelope_pcr_polarity_and_ast_betalactamase_deescalation(self) -> None:
        """Q1: Structured mapped_axis_id + non-viable PCR extraction, Format-A cutoff_day
        truncation, and beta-lactamase AST targeted de-escalation (CEZ vs CTRX).
        """
        assert self.vocab is not None
        sample_case = {
            "case_id": "SYNTH_ENVELOPE_AND_TRUNCATION",
            "presentation_observations": [
                {"item_id": "body_temperature", "day": 0, "value": 39.2, "source_text_value": "39.2 C"},
                {"item_id": "serum_crp", "day": 0, "value": 180.0, "source_text_value": "180 mg/L"},
                {"item_id": "serum_crp", "day": 3, "value": 45.0, "source_text_value": "45 mg/L"},
            ],
            "actions": [
                {"action_id": "start_betalactam_antibiotics", "day": 0, "source_text_value": "ceftriaxone started"},
                {"action_id": "start_atypical_coverage", "day": 2, "source_text_value": "azithromycin added"},
            ],
            "confirmatory_evidence_not_used_in_ranking": [
                {
                    "day": 1,
                    "finding": "Urine Legionella pneumophila serogroup 1 antigen positive",
                    "mapped_axis_id": "legionella_urinary_antigen",
                    "use_in_ranking": False,
                },
                {
                    "day": 2,
                    "finding": "Multiplex respiratory viral PCR panel (influenza A/B, RSV, SARS-CoV-2): Not Detected",
                    "use_in_ranking": False,
                },
                {
                    "day": 2,
                    "finding": "Sputum Streptococcus pneumoniae lytA PCR positive; no other bacterial or viral pathogens were identified",
                    "use_in_ranking": False,
                },
                {
                    "day": 2,
                    "finding": "Hepatitis A IgM, HBsAg, HCV Ab: non-reactive",
                    "mapped_axis_id": "acute_viral_hepatitis_serology",
                    "use_in_ranking": False,
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            cpath = Path(tmpdir) / "case.json"
            cpath.write_text(json.dumps(sample_case), encoding="utf-8")

            # 1. Envelope extraction: polarity + non-viable PCR + mapped_axis_id
            env = {e.item_id: e for e in extract_sealed_envelope(cpath)}
            self.assertIn("legionella_urinary_antigen", env)
            self.assertEqual(env["legionella_urinary_antigen"].value, 1.0)
            self.assertIn("respiratory_viral_antigen_or_pcr", env)
            self.assertEqual(env["respiratory_viral_antigen_or_pcr"].value, 0.0)
            self.assertIn("pneumococcal_rapid_antigen", env)
            self.assertEqual(env["pneumococcal_rapid_antigen"].value, 1.0)
            self.assertIn("acute_viral_hepatitis_serology", env)
            self.assertEqual(env["acute_viral_hepatitis_serology"].value, 0.0)

            # 2. Format-A cutoff_day truncation consistency
            pat_d0 = load_patient_from_case_json(cpath, self.vocab, cutoff_day=0)
            self.assertTrue(all(o.t_h <= 0.0 for o in pat_d0.observations))
            self.assertEqual(len(pat_d0.actions), 1)
            self.assertEqual(pat_d0.actions[0].action_id, "start_betalactam_antibiotics")

        # 3. Bush-Jacoby-Medeiros beta-lactamase AST hierarchy de-escalation on
        # 非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis (acute_pyelonephritis)
        pat_pyelo = V6Patient(
            case_id="PYELO_AST_DEESC",
            observations=(
                V6Observation("body_temperature", 0.0, 39.0),
                V6Observation("body_temperature", 48.0, 37.0),
                V6Observation("serum_crp", 0.0, 185.0),
                V6Observation("serum_crp", 48.0, 62.0),
                V6Observation("urine_wbc_per_hpf", 0.0, 80.0),
                V6Observation("urine_culture_positivity", 48.0, 1.0),
                V6Observation("gram_negative_bacteremia", 48.0, 1.0),
                V6Observation("hydronephrosis_urinary_obstruction", 0.0, 0.0),
            ),
            actions=(V6ActionEvent("start_betalactam_antibiotics", 0.0, "intravenous meropenem initiated"),),
            now_h=48.0,
        )
        post_pyelo = infer_posterior(self.cards, pat_pyelo, self.vocab)
        self.assertEqual(post_pyelo.top_hypothesis, "acute_pyelonephritis")

        ast_pan = parse_ast_susceptibility_profile(
            "Blood and urine cultures grew Escherichia coli susceptible to ampicillin, cefazolin, and ceftriaxone."
        )
        self.assertTrue(ast_pan.pan_susceptible)
        reg_pan = recommend_culture_guided_regimen(
            self.cards, pat_pyelo, post_pyelo, pan_susceptible_isolated=ast_pan.pan_susceptible, ast_profile=ast_pan
        )
        assert reg_pan is not None
        self.assertEqual(reg_pan.regimen_id, "cefazolin")

        ast_amp_res = parse_ast_susceptibility_profile(
            "Blood culture grew Salmonella enterica resistant to ampicillin and cefazolin, but susceptible to ceftriaxone."
        )
        self.assertFalse(ast_amp_res.pan_susceptible)
        self.assertTrue(ast_amp_res.esbl_ruled_out)
        self.assertIn("ceftriaxone", ast_amp_res.confirmed_susceptible_agents)
        self.assertIn("cefazolin", ast_amp_res.confirmed_resistant_agents)
        reg_ctrx = recommend_culture_guided_regimen(
            self.cards,
            pat_pyelo,
            post_pyelo,
            pan_susceptible_isolated=ast_amp_res.pan_susceptible,
            ast_profile=ast_amp_res,
        )
        assert reg_ctrx is not None
        self.assertEqual(reg_ctrx.regimen_id, "ceftriaxone")

    def test_q2_action_ontology_subsumption_and_causal_asymmetric_washout(self) -> None:
        """Q2: Active effective specific antibiotics subsume generic `start_antibiotics`
        and redundant spectrum-overlapping classes; rapid `プロカルシトニン / Procalcitonin`
        washout (72 -> 16 -> 0.09 ng/mL) maintains high treatment efficacy and watchful waiting.
        """
        assert self.vocab is not None

        # A. Active タゾバクタム・ピペラシリン / Piperacillin-tazobactam on stabilized acute_pyelonephritis
        pat_pyelo_tx = V6Patient(
            case_id="PYELO_ACTIVE_TAZ_PIPC",
            observations=(
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("body_temperature", 24.0, 37.3),
                V6Observation("serum_crp", 0.0, 160.0),
                V6Observation("serum_crp", 24.0, 88.0),
                V6Observation("urine_wbc_per_hpf", 0.0, 75.0),
                V6Observation("hydronephrosis_urinary_obstruction", 0.0, 0.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    "empirical intravenous piperacillin/tazobactam 4.5 g q8h initiated",
                ),
            ),
            now_h=24.0,
        )
        post_p = infer_posterior(self.cards, pat_pyelo_tx, self.vocab)
        dec_p = evaluate_actions_poker(self.cards, pat_pyelo_tx, post_p)
        assert dec_p.recommended_strategy is not None
        self.assertEqual(dec_p.recommended_strategy.strategy_id, "wait_and_observe")

        # B. Rapid プロカルシトニン / Procalcitonin normalization (72.5 -> 16.1 -> 0.09 ng/mL) on
        # レジオネラ肺炎 / Legionella pneumonia (legionella_pneumonia) under レボフロキサシン / Levofloxacin
        pat_leg_washout = V6Patient(
            case_id="LEGIONELLA_RAPID_PCT_WASHOUT",
            observations=(
                V6Observation("body_temperature", 0.0, 39.4),
                V6Observation("body_temperature", 96.0, 37.1),
                V6Observation("body_temperature", 144.0, 36.8),
                V6Observation("legionella_urinary_antigen", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("serum_procalcitonin", 96.0, 72.5),
                V6Observation("serum_procalcitonin", 120.0, 16.1),
                V6Observation("serum_procalcitonin", 144.0, 0.09),
            ),
            actions=(
                V6ActionEvent("start_atypical_coverage", 12.0, "intravenous levofloxacin 750 mg q24h initiated"),
            ),
            now_h=144.0,
        )
        post_leg = infer_posterior(self.cards, pat_leg_washout, self.vocab)
        self.assertEqual(post_leg.top_hypothesis, "legionella_pneumonia")
        self.assertEqual(post_leg.verdict, "identified")
        tx_eff = post_leg.fits["legionella_pneumonia"].action_efficacy_post["start_atypical_coverage"]
        self.assertGreaterEqual(tx_eff, 0.85)
        dec_leg = evaluate_actions_poker(self.cards, pat_leg_washout, post_leg)
        assert dec_leg.recommended_strategy is not None
        self.assertEqual(dec_leg.recommended_strategy.strategy_id, "wait_and_observe")

    def test_q3_shared_systemic_physiology_hys_law_and_reactive_gallbladder_edema(self) -> None:
        """Q3: Hy's Law bilirubin excretory block + shared shock/DBP + reactive gallbladder
        wall edema pass all U1-U10 constraints and prevent false cholecystitis coronation or
        cholecystectomy on severe afebrile 肝細胞障害型薬物性肝障害 / Hepatocellular DILI.
        """
        assert self.vocab is not None
        self.assertEqual(verify_organ_hard_constraints(), [])

        # Verify Hy's Law canalicular excretory failure in severe parenchymal necrosis (nec = 2.0)
        u_severe_nec = np.zeros((len(CHANNELS), 120), dtype=np.float64)
        u_severe_nec[2, :] = 2.0  # hepatocyte_necrosis = 2.0, biliary_stasis = 0.0
        trajs_nec = compute_organ_trajectories(u_severe_nec, dt_h=2.0)
        self.assertGreaterEqual(float(np.max(trajs_nec["serum_bilirubin_total"])), 12.0)

        # Severe afebrile non-tender Hepatocellular DILI with reactive gallbladder wall edema & shock
        pat_severe_dili = V6Patient(
            case_id="SEVERE_HYS_LAW_DILI",
            observations=(
                V6Observation("serum_alt", 0.0, 2425.0),
                V6Observation("serum_ast", 0.0, 2909.0),
                V6Observation("serum_alkaline_phosphatase", 0.0, 148.0),
                V6Observation("serum_bilirubin_total", 0.0, 21.4),
                V6Observation("prothrombin_time_inr", 0.0, 2.3),
                V6Observation("body_temperature", 0.0, 36.7),
                V6Observation("fever_history", 0.0, 0.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 0.0),
                V6Observation("biliary_duct_dilation", 0.0, 0.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("diastolic_blood_pressure", 0.0, 54.0),
                V6Observation("shock", 0.0, 1.0),
                V6Observation("jaundice", 0.0, 1.0),
            ),
            exposures=(V6Exposure("hepatotoxic_drug", -360.0, None),),
            now_h=0.0,
        )
        post_dili = infer_posterior(self.cards, pat_severe_dili, self.vocab)
        self.assertEqual(post_dili.top_hypothesis, "dili_hepatocellular")
        self.assertEqual(post_dili.verdict, "identified")
        self.assertNotIn("acute_cholecystitis+dili_hepatocellular", post_dili.coinfection_post)

        dec_dili = evaluate_actions_poker(self.cards, pat_severe_dili, post_dili)
        assert dec_dili.recommended_strategy is not None
        self.assertEqual(dec_dili.recommended_strategy.strategy_id, "stop_suspected_drug")
        self.assertNotIn("cholecystectomy_or_gallbladder_drainage", dec_dili.recommended_strategy.action_ids)

        orders_dili = rank_next_tests_poker(self.cards, pat_severe_dili, post_dili, dec_dili, self.vocab, top_k=5)
        ordered_ids = [t.item_id for t in orders_dili]
        self.assertIn("acute_viral_hepatitis_serology", ordered_ids)
        self.assertNotIn("respiratory_viral_antigen_or_pcr", ordered_ids)
        self.assertNotIn("legionella_urinary_antigen", ordered_ids)

    def test_q4_causal_anatomical_decompression_coupling_and_anchored_comorbidity_tolerance(self) -> None:
        """Q4: Unlocalized abdominal sepsis never blindly inserts ureteral stent before
        imaging/urinalysis (while EVOI of `hydronephrosis_urinary_obstruction` > 0);
        anchored `急性胆嚢炎 / Acute cholecystitis` tolerates single unclaimed
        `腸管壁肥厚 / Bowel wall thickening` in `top_residuals` without false veto.
        """
        assert self.vocab is not None

        # A. Unlocalized abdominal sepsis (zero urinalysis, zero CVA tenderness, unobserved hydronephrosis)
        pat_unloc = V6Patient(
            case_id="UNLOCALIZED_ABDOMINAL_SEPSIS",
            observations=(
                V6Observation("body_temperature", 0.0, 39.3),
                V6Observation("white_blood_cell_count", 0.0, 15.8),
                V6Observation("neutrophil_fraction", 0.0, 91.5),
                V6Observation("serum_crp", 0.0, 275.0),
                V6Observation("serum_procalcitonin", 0.0, 48.0),
                V6Observation("serum_creatinine", 0.0, 3.2),
                V6Observation("lower_abdominal_pain", 0.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 0.0),
            ),
            now_h=0.0,
        )
        post_u = infer_posterior(self.cards, pat_unloc, self.vocab)
        dec_u = evaluate_actions_poker(self.cards, pat_unloc, post_u)
        if dec_u.recommended_strategy is not None:
            self.assertNotIn(
                "urinary_obstruction_relief",
                dec_u.recommended_strategy.action_ids,
                f"Must not blindly recommend ureteral stent without urinary localization, got {dec_u.recommended_strategy.strategy_id}",
            )
        top_u = rank_next_tests_poker(self.cards, pat_unloc, post_u, dec_u, self.vocab, top_k=6)
        hydro_evoi = [t for t in top_u if t.item_id == "hydronephrosis_urinary_obstruction"]
        self.assertTrue(len(hydro_evoi) == 1 and hydro_evoi[0].evoi > 0.0)

        # B. Structurally anchored 急性胆嚢炎 / Acute cholecystitis + reactive 腸管壁肥厚 / Bowel wall thickening
        pat_chole_comorb = V6Patient(
            case_id="ANCHORED_CHOLECYSTITIS_WITH_BOWEL_BYSTANDER",
            observations=(
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("white_blood_cell_count", 0.0, 14.8),
                V6Observation("neutrophil_fraction", 0.0, 89.5),
                V6Observation("serum_crp", 0.0, 240.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("murphy_sign", 0.0, 1.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 0.0),
                V6Observation("bowel_wall_thickening", 0.0, 1.0),
                V6Observation("serum_bilirubin_total", 0.0, 0.55),
                V6Observation("serum_alkaline_phosphatase", 0.0, 68.0),
            ),
            now_h=0.0,
        )
        post_c = infer_posterior(self.cards, pat_chole_comorb, self.vocab)
        self.assertEqual(post_c.top_hypothesis, "acute_cholecystitis")
        self.assertEqual(post_c.verdict, "identified")
        self.assertIn("bowel_wall_thickening", post_c.top_residuals)

    def test_q5_open_world_normal_lab_invariance_pancreatitis_abstention_and_channel_evoi(self) -> None:
        """Q5: Open-world normal-lab invariance (`O(1)` bounded shift under 12 normal labs),
        out-of-deck `急性膵炎 / Acute pancreatitis` honest `expand_list` abstention, and
        pre-antibiotic blood culture + rapid antigen EVOI on censored-PCT febrile pneumonia.
        """
        assert self.vocab is not None

        # A. Normal-lab invariance: adding 10 normal general chemistry/hematology labs must not inflate log_bf_vs_unknown by +4 nats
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
        p_small = infer_posterior(self.cards, V6Patient("NORM_SMALL", base_obs, now_h=0.0), self.vocab)
        p_large = infer_posterior(
            self.cards, V6Patient("NORM_LARGE", base_obs + extra_normal_labs, now_h=0.0), self.vocab
        )
        bf_shift = abs(
            p_large.fits["bacterial_pneumonia"].log_bf_vs_unknown
            - p_small.fits["bacterial_pneumonia"].log_bf_vs_unknown
        )
        self.assertLess(bf_shift, 0.75, f"Expected O(1) normal-lab invariance (<0.75 nats), got {bf_shift:.3f}")

        # B. Out-of-deck 急性膵炎 / Acute pancreatitis -> expand_list + abstain_expand_list
        pat_pancreatitis = V6Patient(
            case_id="OUT_OF_DECK_ACUTE_PANCREATITIS",
            observations=(
                V6Observation("epigastric_pain", 0.0, 1.0),
                V6Observation("abdominal_pain", 0.0, 1.0),
                V6Observation("nausea", 0.0, 1.0),
                V6Observation("vomiting", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 38.3),
                V6Observation("white_blood_cell_count", 0.0, 16.8),
                V6Observation("serum_crp", 0.0, 195.0),
                V6Observation("serum_lipase", 0.0, 2240.0),
                V6Observation("serum_amylase", 0.0, 980.0),
                V6Observation("pancreatic_inflammatory_change", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 0.0),
            ),
            now_h=0.0,
        )
        post_pan = infer_posterior(self.cards, pat_pancreatitis, self.vocab)
        self.assertEqual(post_pan.verdict, "expand_list")
        dec_pan = evaluate_actions_poker(self.cards, pat_pancreatitis, post_pan)
        self.assertEqual(dec_pan.status, "abstain_expand_list")

        # C. Censored high プロカルシトニン / Procalcitonin (>16 ng/mL) febrile Legionella pneumonia
        # orders pre-antibiotic `blood_culture_positivity` and `legionella_urinary_antigen` (zero viral hepatitis serology)
        pat_cens_leg = V6Patient(
            case_id="CENSORED_PCT_LEGIONELLA",
            observations=(
                V6Observation("body_temperature", 0.0, 38.9),
                V6Observation("serum_procalcitonin", 0.0, None, censor_rule="above", censor_threshold=16.0),
                V6Observation("serum_sodium", 0.0, 127.0),
                V6Observation("serum_creatine_kinase", 0.0, 4800.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("diarrhea", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_cl = infer_posterior(self.cards, pat_cens_leg, self.vocab)
        dec_cl = evaluate_actions_poker(self.cards, pat_cens_leg, post_cl)
        self.assertIn("blood_culture_positivity", dec_cl.pre_action_specimens)
        orders_cl = rank_next_tests_poker(self.cards, pat_cens_leg, post_cl, dec_cl, self.vocab, top_k=5)
        ord_cl_ids = [t.item_id for t in orders_cl]
        self.assertIn("legionella_urinary_antigen", ord_cl_ids)
        self.assertNotIn("acute_viral_hepatitis_serology", ord_cl_ids)

    def test_q6_active_treatment_dual_bacterial_coinfection_stability(self) -> None:
        """Q6: Dual bacterial pneumonia `細菌性肺炎（定型肺炎）＋レジオネラ肺炎 /
        Bacterial pneumonia + Legionella pneumonia` under active `セフトリアキソン / Ceftriaxone`
        + `アジスロマイシン / Azithromycin` at +48h with `pneumococcal_rapid_antigen(+)`
        and `respiratory_viral_antigen_or_pcr(-)` stays on `bacterial_pneumonia+legionella_pneumonia`
        and recommends `wait_and_observe` (zero viral drift, zero antivirals).
        """
        assert self.vocab is not None
        pat_dual_tx = V6Patient(
            case_id="DUAL_PNEUMOCOCCAL_LEGIONELLA_ON_TX",
            observations=(
                V6Observation("body_temperature", 0.0, 39.8),
                V6Observation("body_temperature", 48.0, 37.9),
                V6Observation("white_blood_cell_count", 0.0, 18.5),
                V6Observation("white_blood_cell_count", 48.0, 13.8),
                V6Observation("serum_crp", 0.0, 385.0),
                V6Observation("serum_crp", 48.0, 245.0),
                V6Observation("serum_procalcitonin", 0.0, 24.0),
                V6Observation("serum_procalcitonin", 48.0, 14.5),
                V6Observation("serum_sodium", 0.0, 128.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("purulent_sputum", 0.0, 1.0),
                V6Observation("pleuritic_chest_pain", 0.0, 1.0),
                V6Observation("diarrhea", 0.0, 1.0),
                V6Observation("legionella_urinary_antigen", 24.0, 1.0),
                V6Observation("pneumococcal_rapid_antigen", 48.0, 1.0),
                V6Observation("respiratory_viral_antigen_or_pcr", 48.0, 0.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    "empirical ceftriaxone and azithromycin initiated",
                ),
                V6ActionEvent(
                    "start_atypical_coverage",
                    0.0,
                    "empirical ceftriaxone and azithromycin initiated",
                ),
            ),
            now_h=48.0,
        )
        post_dt = infer_posterior(self.cards, pat_dual_tx, self.vocab)
        self.assertEqual(post_dt.top_hypothesis, "bacterial_pneumonia+legionella_pneumonia")
        self.assertEqual(post_dt.verdict, "coinfection_identified")
        self.assertLess(post_dt.primary_Plus_coinfection_belief.get("viral_pneumonia", 0.0), 0.01)

        dec_dt = evaluate_actions_poker(self.cards, pat_dual_tx, post_dt)
        assert dec_dt.recommended_strategy is not None
        self.assertEqual(dec_dt.recommended_strategy.strategy_id, "wait_and_observe")
        self.assertNotIn("start_antivirals", dec_dt.recommended_strategy.action_ids)

    def test_q7_unlocalized_shock_with_specific_non_deck_sign_rejects_false_coinfection(self) -> None:
        """Q7: Fulminant non-pulmonary septic shock with elevated systemic inflammation,
        rhabdomyolysis (`CK` / `Myoglobin`), ZERO respiratory/biliary/urinary objective
        organ-localizing imaging or pathogen support, and high-specificity non-deck physical
        signs (`不釣り合いな激痛 / Pain out of proportion [pain_out_of_proportion]`, `p0 = 0.001`;
        `皮膚・軟部組織感染所見 / Skin and soft tissue infection signs [skin_soft_tissue_infection_signs]`,
        `p0 = 0.005`) NEVER stacks two pneumonia cards into false `coinfection_identified`,
        and honestly outputs `expand_list` at both leaf and parent levels.
        """
        assert self.vocab is not None
        pat_nsti_shock = V6Patient(
            case_id="FULMINANT_NON_DECK_SOFT_TISSUE_SHOCK",
            observations=(
                V6Observation("body_temperature", 0.0, 39.6),
                V6Observation("heart_rate", 0.0, 152.0),
                V6Observation("systolic_blood_pressure", 0.0, 68.0),
                V6Observation("diastolic_blood_pressure", 0.0, 36.0),
                V6Observation("oxygen_saturation", 0.0, 88.0),
                V6Observation("shock", 0.0, 1.0),
                V6Observation("white_blood_cell_count", 0.0, 34.5),
                V6Observation("white_blood_cell_count", 24.0, 56.0),
                V6Observation("serum_crp", 0.0, 385.0),
                V6Observation("serum_crp", 24.0, 440.0),
                V6Observation("serum_procalcitonin", 0.0, 22.0),
                V6Observation("serum_lactate", 0.0, 7.8),
                V6Observation("serum_creatinine", 0.0, 3.0),
                V6Observation("serum_sodium", 0.0, 131.0),
                V6Observation("serum_creatine_kinase", 0.0, 890.0),
                V6Observation("serum_myoglobin", 0.0, 1050.0),
                V6Observation("pain_out_of_proportion", 0.0, 1.0),
                V6Observation("skin_soft_tissue_infection_signs", 0.0, 1.0),
                V6Observation("urine_culture_positivity", 0.0, 0.0),
            ),
            now_h=24.0,
        )
        post_nsti = infer_posterior(self.cards, pat_nsti_shock, self.vocab)
        self.assertEqual(post_nsti.verdict, "expand_list")
        self.assertEqual(post_nsti.parent_verdict, "expand_list")
        self.assertNotEqual(post_nsti.verdict, "coinfection_identified")
        self.assertGreater(post_nsti.primary_Plus_coinfection_belief["__unknown__"], 0.55)
        self.assertEqual(len(post_nsti.pair_fits), 0)

        dec_nsti = evaluate_actions_poker(self.cards, pat_nsti_shock, post_nsti)
        self.assertEqual(dec_nsti.status, "abstain_expand_list")

        # B. Even if secondary septic ARDS/pleuritis adds reactive `pulmonary_infiltrate = 1.0` and
        # `pleural_effusion = 1.0`, 2+ distinct unclaimed high-specificity non-deck hallmarks
        # (`skin_soft_tissue_infection_signs` + `vesicular_bullous_rash`) represent an unexplained
        # extra-card syndrome and still prevent false pneumonia co-infection coronation.
        pat_tss_ards = V6Patient(
            case_id="FULMINANT_TSS_WITH_SECONDARY_ARDS_INFILTRATE",
            observations=pat_nsti_shock.observations
            + (
                V6Observation("pulmonary_infiltrate", 0.0, 1.0),
                V6Observation("pleural_effusion", 0.0, 1.0),
                V6Observation("vesicular_bullous_rash", 0.0, 1.0),
            ),
            now_h=24.0,
        )
        post_tss = infer_posterior(self.cards, pat_tss_ards, self.vocab)
        self.assertEqual(post_tss.verdict, "expand_list")
        self.assertEqual(post_tss.parent_verdict, "expand_list")
        self.assertNotEqual(post_tss.verdict, "coinfection_identified")


if __name__ == "__main__":
    unittest.main()
