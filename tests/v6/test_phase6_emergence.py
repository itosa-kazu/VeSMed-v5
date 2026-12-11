"""VeSMed V6 Phase-6 first-principles emergence verification suite (R1-R6).

All medical terms use 日本語 + English (+ ID) per AGENTS.md:
- R1: Upstream `category == "context"` causal projection (`透析用バスキュラーアクセス /
  Hemodialysis vascular access [hemodialysis_access_present]`, `慢性腎臓病 / Chronic kidney
  disease [chronic_kidney_disease]`, `非代償性肝硬変 / Decompensated cirrhosis
  [decompensated_cirrhosis]`) -> `HostModifiers`, hyperbolic ESRD `クレアチニン / Serum
  creatinine [serum_creatinine]` steady-state (`>= 8.0 mg/dL` at `renal_capacity = 0.08`,
  `U1-U10` = `0` violations), and zero premature `閉塞性尿路感染症・結石性腎盂腎炎 /
  Obstructive pyelonephritis [obstructive_pyelonephritis]` coronation on out-of-deck
  hemodialysis bacteremia / `感染性心内膜炎 / Infective endocarditis`.
- R2: Intrahepatic severe `胆汁うっ滞 / Biliary stasis [biliary_stasis > 0.95]` reactive
  non-calculous `胆嚢壁肥厚 / Gallbladder wall thickening [gallbladder_wall_thickening]`
  serosal edema + `ULN` continuous boundary smoothness (`血小板数 / Platelet count
  [platelet_count = 451]`) + bounded single residual (`リパーゼ / Serum lipase
  [serum_lipase = 215]`) identifies `胆汁うっ滞型薬物性肝障害 / Cholestatic DILI
  [dili_cholestatic]` once `胆管拡張 / Biliary duct dilation [biliary_duct_dilation = 0]`
  rules out extrahepatic obstruction.
- R3: Post-procedural `ERCP・胆道ドレナージ / ERCP or biliary drainage
  [ercp_biliary_drainage]` transient papillary `アミラーゼ / Serum amylase [serum_amylase]`
  pulse and `副腎皮質ステロイドの開始 / Start systemic corticosteroids
  [start_corticosteroids]` finite Marginated Granulocyte Pool (MGP) neutrophil
  demargination (`白血球数 / White blood cell count [white_blood_cell_count]`,
  `好中球比率 / Neutrophil fraction [neutrophil_fraction]`) preserve `identified` on
  resolving `急性胆管炎 / Acute cholangitis [acute_cholangitis]` and `ウイルス性肺炎 /
  Viral pneumonia [viral_pneumonia]`.
- R4: Strict anatomical target coupling `eta` for `ercp_biliary_drainage`: stable
  pre-ultrasound cholestatic jaundice with active drug exposure avoids premature
  `acute_cholangitis` coronation and blind invasive `ERCP`, recommends `被疑薬の中止 /
  Stop suspected drug [stop_suspected_drug]`, and surfaces positive Decision-Flip EVOI
  for `biliary_duct_dilation`, while fulminant cholangitic `ショック / Clinical shock
  [shock]` retains emergency decompression.
- R5: Focal Organ Anchor Identifiability prevents leaf/parent `identified` when zero
  positive primary target-organ focal anchors exist (e.g. `肺血栓塞栓症 / Pulmonary
  embolism` mimic with `胸水 / Pleural effusion [pleural_effusion]` + `右室負荷・右心機能不全 /
  Right ventricular dysfunction [right_ventricular_dysfunction]`), plus `"2019-nCoV"`
  molecular RT-PCR sealed envelope extraction.
- R6: Strongly anchored `obstructive_pyelonephritis` (`水腎症・尿路閉塞 / Hydronephrosis
  [hydronephrosis_urinary_obstruction = 1]` + `尿培養陽性 / Urine culture positivity
  [urine_culture_positivity = 1]`) tolerates 2 local purulent extension findings
  (`腎周囲膿瘍・液体貯留 / Perinephric collection [perinephric_collection]` +
  `腹膜刺激徴候 / Peritoneal signs [peritoneal_signs]`) in `top_residuals` while staying
  `identified`, and same-parent coinfection mutual anchor & Pareto rescate gate rejects
  unanchored `acute_cholecystitis+biliary_obstruction`.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from v6.inference import infer_posterior
from v6.physiology import (
    CHANNELS,
    HostModifiers,
    apply_steroid_demargination_to_trajectories,
    compute_action_physiological_effects,
    compute_organ_trajectories,
    compute_systemic_coupled_readouts,
    verify_organ_hard_constraints,
)
from v6.poker_decision import evaluate_actions_poker, rank_next_tests_poker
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

CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6Phase6Emergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_r1_context_to_host_modifiers_projection_and_esrd_neutrality(self) -> None:
        """R1: Upstream `category == 'context'` items project into `HostModifiers`, pass
        `U1-U10` with ESRD steady-state `serum_creatinine >= 8.0 mg/dL`, and prevent false
        `obstructive_pyelonephritis` coronation on maintenance hemodialysis bacteremia.
        """
        assert self.vocab is not None
        self.assertEqual(verify_organ_hard_constraints(), [])

        # 1. Hyperbolic GFR clearance steady-state check: ESRD vs healthy rest
        zero_u = np.zeros((len(CHANNELS), 80), dtype=np.float64)
        healthy_cr = float(
            compute_organ_trajectories(zero_u, dt_h=2.0, modifiers=HostModifiers(), only_items=("serum_creatinine",))[
                "serum_creatinine"
            ][-1]
        )
        esrd_trajs = compute_organ_trajectories(
            zero_u,
            dt_h=2.0,
            modifiers=HostModifiers(renal_capacity=0.08),
            only_items=("serum_creatinine", "blood_urea_nitrogen"),
        )
        self.assertTrue(0.6 <= healthy_cr <= 1.1)
        self.assertGreaterEqual(float(esrd_trajs["serum_creatinine"][-1]), 8.0)
        self.assertGreaterEqual(float(esrd_trajs["blood_urea_nitrogen"][-1]), 40.0)

        # 2. Format-A JSON auto-projects `hemodialysis_access_present = 1` & `decompensated_cirrhosis = 1`
        sample_hd_case = {
            "case_id": "SYNTH_HD_CONTEXT_PROJECTION",
            "observations": [
                {"axis_id": "hemodialysis_access_present", "day": 0, "value": 1, "source_text_value": "AV fistula"},
                {"axis_id": "decompensated_cirrhosis", "day": 0, "value": 1, "source_text_value": "Child-Pugh C"},
                {"axis_id": "body_temperature", "day": 0, "value": 39.1, "source_text_value": "39.1 C"},
                {"axis_id": "serum_creatinine", "day": 0, "value": 10.6, "source_text_value": "10.6 mg/dL"},
                {"axis_id": "blood_urea_nitrogen", "day": 0, "value": 46.0, "source_text_value": "46 mg/dL"},
            ],
            "actions": [],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            cpath = Path(tmpdir) / "hd_case.json"
            cpath.write_text(json.dumps(sample_hd_case), encoding="utf-8")
            pat_loaded = load_patient_from_case_json(cpath, self.vocab)
            self.assertAlmostEqual(pat_loaded.modifiers.renal_capacity, 0.08, places=4)
            self.assertAlmostEqual(pat_loaded.modifiers.liver_capacity, 1.0 / 3.0, places=4)

        # 3. Pre-echocardiography febrile bacteremia on maintenance hemodialysis (zero urinary findings)
        pat_hd_fog = V6Patient(
            case_id="HD_FEBRILE_FOG_PRE_ECHO",
            observations=(
                V6Observation("hemodialysis_access_present", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("heart_rate", 0.0, 114.0),
                V6Observation("white_blood_cell_count", 0.0, 15.6),
                V6Observation("neutrophil_fraction", 0.0, 88.0),
                V6Observation("serum_crp", 0.0, 210.0),
                V6Observation("serum_procalcitonin", 0.0, 50.3),
                V6Observation("serum_creatinine", 0.0, 10.6),
                V6Observation("blood_urea_nitrogen", 0.0, 46.0),
            ),
            now_h=0.0,
        )
        self.assertAlmostEqual(pat_hd_fog.modifiers.renal_capacity, 0.08, places=4)
        post_fog = infer_posterior(self.cards, pat_hd_fog, self.vocab)
        self.assertNotIn(post_fog.verdict, ("identified", "coinfection_identified"))
        self.assertNotIn(post_fog.parent_verdict, ("identified", "coinfection_identified"))

        dec_fog = evaluate_actions_poker(self.cards, pat_hd_fog, post_fog)
        if dec_fog.recommended_strategy is not None:
            self.assertNotIn("urinary_obstruction_relief", dec_fog.recommended_strategy.action_ids)

        # Once `心エコー上の疣腫 / Cardiac vegetation [cardiac_vegetation = 1]` is revealed -> honest `expand_list`
        pat_hd_ie = V6Patient(
            case_id="HD_TRICUSPID_IE_POST_ECHO",
            observations=pat_hd_fog.observations
            + (
                V6Observation("cardiac_vegetation", 6.0, 1.0),
                V6Observation("new_regurgitant_murmur", 6.0, 1.0),
            ),
            now_h=6.0,
        )
        post_ie = infer_posterior(self.cards, pat_hd_ie, self.vocab)
        self.assertEqual(post_ie.verdict, "expand_list")
        self.assertEqual(evaluate_actions_poker(self.cards, pat_hd_ie, post_ie).status, "abstain_expand_list")

    def test_r2_intrahepatic_cholestasis_reactive_gallbladder_edema_and_uln_smoothness(self) -> None:
        """R2: Severe intrahepatic `biliary_stasis` drives reactive non-calculous
        `gallbladder_wall_thickening`, and `ULN` boundary smoothness (`platelet_count = 451`)
        + single bounded residual (`serum_lipase = 215`) identifies `dili_cholestatic`.
        """
        assert self.vocab is not None

        u_rest = np.zeros((len(CHANNELS), 96), dtype=np.float64)
        sys_rest = compute_systemic_coupled_readouts(u_rest, dt_h=2.0)
        self.assertEqual(float(np.max(sys_rest["gallbladder_wall_thickening_reactive"])), 0.0)

        u_chol = np.zeros((len(CHANNELS), 96), dtype=np.float64)
        u_chol[3, :] = 1.85  # severe intrahepatic biliary_stasis, zero hepatocyte_necrosis
        sys_chol = compute_systemic_coupled_readouts(u_chol, dt_h=2.0)
        self.assertGreater(float(sys_chol["gallbladder_wall_thickening_reactive"][-1]), 0.30)
        self.assertIn("gallbladder_wall_thickening", self.cards["dili_cholestatic"].active_systemic_coupled_items())

        pat_chol_dili = V6Patient(
            case_id="CHOLESTATIC_DILI_REACTIVE_GB_WALL",
            observations=(
                V6Observation("body_temperature", 0.0, 36.8),
                V6Observation("fever_history", 0.0, 0.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("pruritus", 0.0, 1.0),
                V6Observation("dark_urine", 0.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 0.0),
                V6Observation("murphy_sign", 0.0, 0.0),
                V6Observation("serum_alkaline_phosphatase", 0.0, 560.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 620.0),
                V6Observation("serum_bilirubin_total", 0.0, 9.8),
                V6Observation("serum_bilirubin_direct", 0.0, 7.4),
                V6Observation("serum_alt", 0.0, 145.0),
                V6Observation("serum_ast", 0.0, 118.0),
                V6Observation("white_blood_cell_count", 0.0, 7.6),
                V6Observation("serum_crp", 0.0, 6.5),
                V6Observation("platelet_count", 0.0, 451.0),
                V6Observation("serum_lipase", 0.0, 215.0),
                V6Observation("biliary_duct_dilation", 0.0, 0.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("acute_viral_hepatitis_serology", 0.0, 0.0),
            ),
            exposures=(V6Exposure("trimethoprim_sulfamethoxazole", -264.0, None),),
            now_h=0.0,
        )
        post = infer_posterior(self.cards, pat_chol_dili, self.vocab)
        self.assertEqual(post.top_hypothesis, "dili_cholestatic")
        self.assertEqual(post.verdict, "identified")
        self.assertIn("serum_lipase", post.top_residuals)
        self.assertNotIn("platelet_count", post.top_residuals)

        dec = evaluate_actions_poker(self.cards, pat_chol_dili, post)
        assert dec.recommended_strategy is not None
        self.assertEqual(dec.recommended_strategy.strategy_id, "stop_suspected_drug")
        self.assertNotIn("ercp_biliary_drainage", dec.recommended_strategy.action_ids)
        self.assertNotIn("cholecystectomy_or_gallbladder_drainage", dec.recommended_strategy.action_ids)

    def test_r3_post_ercp_papillary_hyperamylasemia_and_steroid_mgp_saturation(self) -> None:
        """R3: Post-`ercp_biliary_drainage` transient papillary `serum_amylase` spike and
        `start_corticosteroids` finite MGP demargination preserve `identified` on resolving
        `acute_cholangitis` and `viral_pneumonia`.
        """
        assert self.vocab is not None

        # 1. Finite Marginated Granulocyte Pool (MGP) saturation check
        t_grid = np.linspace(0.0, 72.0, 37)
        fx_cs = compute_action_physiological_effects((("start_corticosteroids", 0.0),), t_grid, dt_h=2.0)
        trajs_viral_base = {
            "white_blood_cell_count": np.full((1, len(t_grid)), 6.0),
            "neutrophil_fraction": np.full((1, len(t_grid)), 58.0),
        }
        apply_steroid_demargination_to_trajectories(trajs_viral_base, fx_cs)
        self.assertGreater(float(np.max(trajs_viral_base["white_blood_cell_count"])), 10.0)
        self.assertGreater(float(np.max(trajs_viral_base["neutrophil_fraction"])), 70.0)

        trajs_bact_saturated = {
            "white_blood_cell_count": np.full((1, len(t_grid)), 16.5),
            "neutrophil_fraction": np.full((1, len(t_grid)), 89.0),
        }
        apply_steroid_demargination_to_trajectories(trajs_bact_saturated, fx_cs)
        self.assertAlmostEqual(float(np.max(trajs_bact_saturated["white_blood_cell_count"])), 16.5, places=6)
        self.assertAlmostEqual(float(np.max(trajs_bact_saturated["neutrophil_fraction"])), 89.0, places=6)

        # 2. Resolving 急性胆管炎 / Acute cholangitis with post-ENBD/ERCP transient hyperamylasemia (74 -> 486 -> 78 U/L)
        pat_ercp_chol = V6Patient(
            case_id="POST_ERCP_TRANSIENT_AMYLASE_CHOLANGITIS",
            observations=(
                V6Observation("body_temperature", 0.0, 39.4),
                V6Observation("body_temperature", 48.0, 37.2),
                V6Observation("body_temperature", 96.0, 36.8),
                V6Observation("serum_crp", 0.0, 215.0),
                V6Observation("serum_crp", 48.0, 88.0),
                V6Observation("serum_crp", 96.0, 24.0),
                V6Observation("serum_bilirubin_total", 0.0, 6.4),
                V6Observation("serum_bilirubin_total", 96.0, 1.8),
                V6Observation("serum_alkaline_phosphatase", 0.0, 480.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 520.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 1.0),
                V6Observation("choledocholithiasis", 0.0, 1.0),
                V6Observation("serum_amylase", 0.0, 74.0),
                V6Observation("serum_amylase", 24.0, 486.0),
                V6Observation("serum_amylase", 48.0, 310.0),
                V6Observation("serum_amylase", 96.0, 78.0),
            ),
            actions=(
                V6ActionEvent("start_betalactam_antibiotics", 2.0, "piperacillin-tazobactam initiated"),
                V6ActionEvent("ercp_biliary_drainage", 4.0, "endoscopic nasobiliary drainage performed"),
            ),
            now_h=96.0,
        )
        post_chol = infer_posterior(self.cards, pat_ercp_chol, self.vocab)
        self.assertEqual(post_chol.top_hypothesis, "acute_cholangitis")
        self.assertEqual(post_chol.verdict, "identified")
        self.assertFalse(
            any("serum_amylase" in r for r in post_chol.fits["acute_cholangitis"].fit_fail_reasons),
            f"Unexpected post-ERCP amylase mismatch: {post_chol.fits['acute_cholangitis'].fit_fail_reasons}",
        )

        # 3. ウイルス性肺炎 / Viral pneumonia on systemic corticosteroids with neutrophil demargination
        pat_viral_cs = V6Patient(
            case_id="VIRAL_PNEUMONIA_STEROID_DEMARGINATION",
            observations=(
                V6Observation("body_temperature", 0.0, 38.7),
                V6Observation("body_temperature", 72.0, 36.9),
                V6Observation("oxygen_saturation", 0.0, 88.0),
                V6Observation("oxygen_saturation", 72.0, 95.0),
                V6Observation("serum_crp", 0.0, 92.0),
                V6Observation("serum_crp", 72.0, 26.0),
                V6Observation("serum_procalcitonin", 0.0, 0.14),
                V6Observation("white_blood_cell_count", 0.0, 5.8),
                V6Observation("white_blood_cell_count", 72.0, 14.6),
                V6Observation("neutrophil_fraction", 0.0, 62.0),
                V6Observation("neutrophil_fraction", 72.0, 83.0),
                V6Observation("ground_glass_opacity", 0.0, 1.0),
                V6Observation("respiratory_viral_antigen_or_pcr", 0.0, 1.0),
            ),
            actions=(
                V6ActionEvent("start_corticosteroids", 2.0, "dexamethasone 6 mg IV daily"),
                V6ActionEvent("start_antivirals", 4.0, "remdesivir IV"),
            ),
            now_h=72.0,
        )
        post_vp = infer_posterior(self.cards, pat_viral_cs, self.vocab)
        self.assertEqual(post_vp.top_hypothesis, "viral_pneumonia")
        self.assertEqual(post_vp.verdict, "identified")

    def test_r4_strict_ercp_anatomical_target_coupling_before_biliary_imaging(self) -> None:
        """R4: Stable pre-ultrasound cholestasis with active drug exposure avoids premature
        `acute_cholangitis` coronation and blind invasive `ERCP`, recommends `stop_suspected_drug`,
        and surfaces positive EVOI for `biliary_duct_dilation`; septic shock retains rescue ERCP.
        """
        assert self.vocab is not None

        pat_pre_us = V6Patient(
            case_id="STABLE_PRE_US_CHOLESTASIS_WITH_DRUG",
            observations=(
                V6Observation("body_temperature", 0.0, 36.9),
                V6Observation("systolic_blood_pressure", 0.0, 126.0),
                V6Observation("heart_rate", 0.0, 78.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("pruritus", 0.0, 1.0),
                V6Observation("serum_alkaline_phosphatase", 0.0, 540.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 610.0),
                V6Observation("serum_bilirubin_total", 0.0, 9.2),
                V6Observation("serum_alt", 0.0, 138.0),
                V6Observation("serum_ast", 0.0, 112.0),
                V6Observation("white_blood_cell_count", 0.0, 7.4),
                V6Observation("serum_crp", 0.0, 7.0),
                V6Observation("serum_lipase", 0.0, 215.0),
            ),
            exposures=(V6Exposure("trimethoprim_sulfamethoxazole", -240.0, None),),
            now_h=0.0,
        )
        post_pre = infer_posterior(self.cards, pat_pre_us, self.vocab)
        self.assertEqual(post_pre.verdict, "split")
        dec_pre = evaluate_actions_poker(self.cards, pat_pre_us, post_pre)
        assert dec_pre.recommended_strategy is not None
        self.assertIn("stop_suspected_drug", dec_pre.recommended_strategy.action_ids)
        self.assertNotIn("ercp_biliary_drainage", dec_pre.recommended_strategy.action_ids)

        orders_pre = rank_next_tests_poker(self.cards, pat_pre_us, post_pre, dec_pre, self.vocab, top_k=6)
        bil_orders = [t for t in orders_pre if t.item_id == "biliary_duct_dilation"]
        self.assertTrue(len(bil_orders) == 1 and bil_orders[0].evoi > 0.0)

        # Fulminant cholangitic septic shock (Charcot triad + hypotension/shock) retains urgent ERCP rescue
        pat_shock_chol = V6Patient(
            case_id="SEPTIC_SHOCK_CHOLANGITIS_PRE_US",
            observations=(
                V6Observation("body_temperature", 0.0, 39.7),
                V6Observation("systolic_blood_pressure", 0.0, 76.0),
                V6Observation("shock", 0.0, 1.0),
                V6Observation("serum_lactate", 0.0, 5.4),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("serum_bilirubin_total", 0.0, 7.8),
                V6Observation("serum_alkaline_phosphatase", 0.0, 510.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 580.0),
                V6Observation("white_blood_cell_count", 0.0, 19.4),
                V6Observation("serum_crp", 0.0, 260.0),
                V6Observation("serum_procalcitonin", 0.0, 38.0),
            ),
            now_h=0.0,
        )
        post_shk = infer_posterior(self.cards, pat_shock_chol, self.vocab)
        dec_shk = evaluate_actions_poker(self.cards, pat_shock_chol, post_shk)
        assert dec_shk.recommended_strategy is not None
        self.assertIn("ercp_biliary_drainage", dec_shk.recommended_strategy.action_ids)

    def test_r5_focal_organ_anchor_identifiability_blocks_unanchored_coronation(self) -> None:
        """R5: Out-of-deck `肺血栓塞栓症 / Pulmonary embolism` mimic (`pleural_effusion = 1`,
        `pleuritic_chest_pain = 1`, `right_ventricular_dysfunction = 1`, zero parenchymal
        pneumonia imaging/antigen) never coronates `pneumonia`, and `2019-nCoV` RT-PCR unseals.
        """
        assert self.vocab is not None

        pat_pe_mimic = V6Patient(
            case_id="PE_PLEURITIC_EFFUSION_MIMIC",
            observations=(
                V6Observation("dyspnea", 0.0, 1.0),
                V6Observation("pleuritic_chest_pain", 0.0, 1.0),
                V6Observation("pleural_effusion", 0.0, 1.0),
                V6Observation("right_ventricular_dysfunction", 0.0, 1.0),
                V6Observation("oxygen_saturation", 0.0, 89.0),
                V6Observation("respiratory_rate", 0.0, 28.0),
                V6Observation("heart_rate", 0.0, 118.0),
                V6Observation("body_temperature", 0.0, 37.9),
                V6Observation("serum_crp", 0.0, 85.0),
                V6Observation("d_dimer", 0.0, 12.4),
            ),
            now_h=0.0,
        )
        post_pe = infer_posterior(self.cards, pat_pe_mimic, self.vocab)
        for pna_id in ("bacterial_pneumonia", "legionella_pneumonia", "viral_pneumonia"):
            self.assertFalse(post_pe.fits[pna_id].has_focal_organ_anchor)
        self.assertNotIn(post_pe.verdict, ("identified", "coinfection_identified"))
        self.assertNotIn(post_pe.parent_verdict, ("identified", "coinfection_identified"))

        # Early-2020 `2019-nCoV` RT-PCR nomenclature extraction check
        ncov_case = {
            "case_id": "SYNTH_2019_NCOV_ENVELOPE",
            "presentation_observations": [
                {"item_id": "body_temperature", "day": 0, "value": 38.6, "source_text_value": "38.6 C"},
            ],
            "confirmatory_evidence_not_used_in_ranking": [
                {
                    "day": 1,
                    "finding": "Throat swab real-time RT-PCR positive for 2019-nCoV nucleic acid",
                    "use_in_ranking": False,
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            cpath = Path(tmpdir) / "ncov.json"
            cpath.write_text(json.dumps(ncov_case), encoding="utf-8")
            env = {e.item_id: e for e in extract_sealed_envelope(cpath)}
            self.assertIn("respiratory_viral_antigen_or_pcr", env)
            self.assertEqual(env["respiratory_viral_antigen_or_pcr"].value, 1.0)

    def test_r6_anchored_local_extension_tolerance_and_pareto_coinfection_gate(self) -> None:
        """R6: Strongly anchored `obstructive_pyelonephritis` (`hydronephrosis = 1`,
        `urine_culture = 1`, `cva_tenderness = 1`) tolerates 2 local extension findings
        (`perinephric_collection` + `peritoneal_signs`) in `top_residuals` while maintaining
        `identified`; unanchored same-parent `acute_cholecystitis+biliary_obstruction` is rejected.
        """
        assert self.vocab is not None

        # 1. Strongly anchored 閉塞性尿路感染症 / Obstructive pyelonephritis + 2 local extensions
        pat_obs_ext = V6Patient(
            case_id="OBSTRUCTIVE_PYELO_WITH_PERINEPHRIC_EXTENSION",
            observations=(
                V6Observation("body_temperature", 0.0, 39.6),
                V6Observation("body_temperature", 96.0, 37.0),
                V6Observation("white_blood_cell_count", 0.0, 22.4),
                V6Observation("white_blood_cell_count", 96.0, 8.6),
                V6Observation("neutrophil_fraction", 0.0, 93.0),
                V6Observation("serum_crp", 0.0, 310.0),
                V6Observation("serum_crp", 96.0, 42.0),
                V6Observation("serum_procalcitonin", 0.0, 64.0),
                V6Observation("cva_tenderness", 0.0, 1.0),
                V6Observation("flank_pain", 0.0, 1.0),
                V6Observation("urine_wbc_per_hpf", 0.0, 100.0),
                V6Observation("urine_nitrite", 0.0, 1.0),
                V6Observation("urine_culture_positivity", 48.0, 1.0),
                V6Observation("blood_culture_positivity", 48.0, 1.0),
                V6Observation("gram_negative_bacteremia", 48.0, 1.0),
                V6Observation("hydronephrosis_urinary_obstruction", 48.0, 1.0),
                V6Observation("perinephric_collection", 48.0, 1.0),
                V6Observation("peritoneal_signs", 48.0, 1.0),
            ),
            actions=(
                V6ActionEvent("start_betalactam_antibiotics", 0.0, "meropenem initiated"),
                V6ActionEvent("urinary_obstruction_relief", 48.0, "double-J ureteral stent placed"),
            ),
            now_h=96.0,
        )
        post_obs = infer_posterior(self.cards, pat_obs_ext, self.vocab)
        self.assertEqual(post_obs.top_hypothesis, "obstructive_pyelonephritis")
        self.assertEqual(post_obs.verdict, "identified")
        self.assertIn("perinephric_collection", post_obs.top_residuals)
        self.assertIn("peritoneal_signs", post_obs.top_residuals)

        # 2. Bile-duct-only sepsis (`biliary_duct_dilation = 1`, `choledocholithiasis = 1`, zero gallbladder findings)
        pat_cbd_only = V6Patient(
            case_id="CBD_SLUDGE_CHOLANGITIS_NO_GB_ANCHOR",
            observations=(
                V6Observation("body_temperature", 0.0, 39.2),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 1.0),
                V6Observation("choledocholithiasis", 0.0, 1.0),
                V6Observation("serum_bilirubin_total", 0.0, 5.6),
                V6Observation("serum_alkaline_phosphatase", 0.0, 430.0),
                V6Observation("serum_gamma_glutamyl_transferase", 0.0, 490.0),
                V6Observation("serum_alt", 0.0, 260.0),
                V6Observation("serum_ast", 0.0, 310.0),
                V6Observation("white_blood_cell_count", 0.0, 16.2),
                V6Observation("serum_crp", 0.0, 185.0),
            ),
            now_h=0.0,
        )
        post_cbd = infer_posterior(self.cards, pat_cbd_only, self.vocab)
        self.assertEqual(post_cbd.top_hypothesis, "acute_cholangitis")
        self.assertEqual(post_cbd.verdict, "identified")
        if "acute_cholecystitis+biliary_obstruction" in post_cbd.pair_fits:
            self.assertFalse(post_cbd.pair_fits["acute_cholecystitis+biliary_obstruction"].passes_fit)


if __name__ == "__main__":
    unittest.main()
