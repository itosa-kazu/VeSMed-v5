"""VeSMed V6 Phase-8 first-principles physiology & POMDP door-triage emergence suite (T1-T6).

All medical terms use 日本語 + English (+ ID) per AGENTS.md:
- T1: Ultra-sparse elderly ER door triage (`80yo F`, `体温 / Body temperature [body_temperature = 37.6]`,
  `発熱の訴え / History of fever [fever_history = 1]`, `倦怠感 / Fatigue or malaise [fatigue_malaise = 1]`,
  vitals/exam/labs unobserved at `t = 0h`):
  1. Symmetric `il6_push` constitutional symptom coupling preserves honest open-world uncertainty
     (`P(__unknown__) >= 0.12`, `verdict == "split"`), preventing premature collapse to `3.2%`.
  2. Dual-clock POMDP optimal stopping selects `Defer(Δτ ≈ 3 min)` (`status == "defer_for_rapid_workup"`,
     `recommended_regimen is None`, `pre_action_specimens == ()`), avoiding premature empiric
     `ピペラシリン・タゾバクタム ＋ アジスロマイシン / Piperacillin-tazobactam + Azithromycin`.
  3. Within-card `(onset, severity)` particle-reweighted EVOI + modality `(tau_tat_h, c_acq)` ranks
     the 5 core bedside vitals (`グラスゴー・コーマ・スケール / Glasgow Coma Scale [glasgow_coma_scale]`,
     `経皮的酸素飽和度 / Peripheral oxygen saturation [oxygen_saturation]`,
     `呼吸数 / Respiratory rate [respiratory_rate]`,
     `収縮期血圧 / Systolic blood pressure [systolic_blood_pressure]`,
     `心拍数 / Heart rate [heart_rate]`) at the top ahead of
     `尿中レジオネラ抗原 / Legionella urinary antigen [legionella_urinary_antigen]` and
     `胆管拡張 / Biliary duct dilation [biliary_duct_dilation]`.
  4. When bedside exam reveals true `筋力低下 / Muscle weakness [muscle_weakness = 1]` with stable vitals,
     the posterior shifts cleanly to `expand_list` (`P(__unknown__) > 0.50`, `"muscle_weakness"` in
     `top_residuals`, `status == "abstain_expand_list"`).
- T2: R1 septic shock / hypoxemic vitals (`収縮期血圧 / Systolic blood pressure [systolic_blood_pressure = 80]`,
  `心拍数 / Heart rate [heart_rate = 120]`, `呼吸数 / Respiratory rate [respiratory_rate = 30]`,
  `経皮的酸素飽和度 / Peripheral oxygen saturation [oxygen_saturation = 88]`) immediately flip optimal
  stopping from `defer_for_rapid_workup` to `recommend_action`, ordering pre-treatment
  `血液培養陽性 / Blood culture positivity [blood_culture_positivity]` +
  `尿培養陽性 / Urine culture positivity [urine_culture_positivity]` followed by broad-spectrum
  empiric antimicrobials (`β-ラクタム系抗菌薬の開始 / Start beta-lactam antibiotics` +
  `非定型カバー抗菌薬（マクロライド・キノロン等）の開始 / Start atypical-coverage antibiotics`).
- T3: R1 stable vitals (`血圧 / Blood pressure 130/76 mmHg`, `心拍数 / Heart rate 78/min`,
  `呼吸数 / Respiratory rate 16/min`, `経皮的酸素飽和度 / Peripheral oxygen saturation 98%`,
  `グラスゴー・コーマ・スケール / Glasgow Coma Scale 15`) with labs/urinalysis/imaging pending still
  select `defer_for_rapid_workup` (`Δτ ≈ 30 min`, `recommended_regimen is None`) and elevate rapid
  inflammatory labs (`プロカルシトニン / Procalcitonin [serum_procalcitonin]`,
  `C反応性蛋白 / C-reactive protein [serum_crp]`), `尿定性・尿沈渣 / Urinalysis [urine_wbc_per_hpf]`,
  and focused bedside imaging in `rank_next_tests_poker`.
- T4: Geriatric pyrexia blunting (`高齢者発熱鈍麻 / Geriatric pyrexia blunting`: `age = 85` attenuates
  hypothalamic temperature rise above `36.8°C` by ~30% [`pyrexia_gain = 0.70`] symmetrically across
  in-deck cards and `U_open`, while `age = None` or `< 60` keeps `pyrexia_gain = 1.0`) + exact healthy
  zero-point (`0.0` excess at `il6_push = 0, ifna_brake = 0`) for constitutional cytokine readouts.
- T5: Pre-drainage (`t <= t_inv_drain`) morphological exudate & closed-space empyema persistence keeps
  `WAVE4A_BACTERIAL_PNEUMONIA_PMC12237708` R5 (`+28d`) single `細菌性肺炎（定型肺炎） / Bacterial pneumonia
  [bacterial_pneumonia]`; pharmacology action alias `"start_macrolide_or_fluoroquinolone"` resolves to
  `"start_atypical_coverage"`; and `run_door_triage_r0` masks real cases to `t_init` chief-complaint
  `symptom` + `body_temperature` + `age/context` only.
- T6: Full `U1-U10` organ faucet hard constraints (`0` violations) and 10-card `selfcheck` gate (`0` exit code).
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from v6.inference import infer_posterior
from v6.open_world import compute_open_world_organ_loglik
from v6.physiology import (
    CONSTITUTIONAL_INFLAMMATORY_ITEMS,
    HostModifiers,
    age_resting_renal_capacity,
    compute_organ_trajectories,
    compute_systemic_coupled_readouts,
    geriatric_pyrexia_gain,
    verify_organ_hard_constraints,
)
from v6.poker_decision import (
    SYSTEMIC_ANTIMICROBIAL_ACTIONS,
    evaluate_actions_poker,
    get_modality_tat_and_cost,
    rank_next_tests_poker,
)
from v6.rolling_horizon import run_door_triage_r0, run_rolling_horizon_case
from v6.schema import (
    DiseaseCard,
    V6Observation,
    V6Patient,
    derive_host_modifiers_from_context,
    load_all_cards,
    load_patient_from_case_json,
    load_v6_vocab,
    resolve_v6_action_id,
)
from v6.selfcheck import run_selfcheck


REPO_ROOT: Path = Path(__file__).resolve().parents[2]
CARDS_DIR: Path = REPO_ROOT / "v6" / "cards"
BLIND_CASES_DIR: Path = REPO_ROOT / "v6" / "blind_cases"


class TestV6Phase8TriageEmergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def _build_r0_elderly_door_triage_patient(self) -> V6Patient:
        host_80 = derive_host_modifiers_from_context((), "80yo female", age_years=80.0)
        return V6Patient(
            case_id="PHASE8_R0_ELDERLY_DOOR_TRIAGE",
            observations=(
                V6Observation("body_temperature", 0.0, 37.6),
                V6Observation("fever_history", 0.0, 1.0),
                V6Observation("fatigue_malaise", 0.0, 1.0),
            ),
            actions=(),
            modifiers=host_80,
            now_h=0.0,
            age_years=80.0,
        )

    def test_t1_r0_elderly_door_triage_defers_empiric_abx_and_prioritizes_vitals(self) -> None:
        """T1: 80yo F with 体温 / Body temperature 37.6 degC + 倦怠感 / Fatigue [fatigue_malaise=1]
        at R0 door triage maintains honest P(__unknown__), defers premature empiric antimicrobials,
        prioritizes core bedside vitals ahead of 尿中レジオネラ抗原 / Legionella urinary antigen,
        and shifts to expand_list if exam reveals 筋力低下 / Muscle weakness [muscle_weakness=1].
        """
        assert self.vocab is not None
        p_r0 = self._build_r0_elderly_door_triage_patient()
        post_r0 = infer_posterior(self.cards, p_r0, self.vocab)
        dec_r0 = evaluate_actions_poker(self.cards, p_r0, post_r0)
        tests_r0 = rank_next_tests_poker(self.cards, p_r0, post_r0, dec_r0, self.vocab, top_k=12)

        # 1. Honest open-world uncertainty and split verdict at unlocalized door triage
        p_unk_r0 = post_r0.full_belief_with_unknown["__unknown__"]
        self.assertEqual(post_r0.verdict, "split")
        self.assertGreaterEqual(p_unk_r0, 0.12)
        self.assertLess(max(post_r0.disease_post.values()), 0.30)

        # 2. Optimal stopping defers blind empiric antimicrobials for ~3 min bedside assessment
        self.assertEqual(dec_r0.status, "defer_for_rapid_workup")
        self.assertIsNone(dec_r0.recommended_regimen)
        self.assertEqual(dec_r0.pre_action_specimens, ())
        self.assertAlmostEqual(dec_r0.defer_horizon_h, 0.05, places=3)
        self.assertGreater(dec_r0.defer_net_advantage, 0.015)

        # 3. Core bedside vitals dominate the top 5 EVOI orders ahead of rapid antigens & imaging
        ordered_ids = [t.item_id for t in tests_r0]
        core_vitals = {
            "systolic_blood_pressure",
            "oxygen_saturation",
            "respiratory_rate",
            "heart_rate",
            "glasgow_coma_scale",
        }
        self.assertEqual(set(ordered_ids[:5]), core_vitals)
        for v_id in core_vitals:
            it_v = self.vocab.items[v_id]
            tau_v, c_v = get_modality_tat_and_cost(it_v)
            self.assertLessEqual(tau_v, 0.05)
            self.assertLessEqual(c_v, 0.002)

        if "legionella_urinary_antigen" in ordered_ids:
            leg_idx = ordered_ids.index("legionella_urinary_antigen")
            self.assertGreater(leg_idx, 4)
        if "biliary_duct_dilation" in ordered_ids:
            bil_idx = ordered_ids.index("biliary_duct_dilation")
            self.assertGreater(bil_idx, 4)

        # 4. R1c: True 筋力低下 / Muscle weakness [muscle_weakness=1] with stable vitals -> expand_list
        p_r1c = V6Patient(
            case_id="PHASE8_R1C_TRUE_MUSCLE_WEAKNESS",
            observations=p_r0.observations
            + (
                V6Observation("systolic_blood_pressure", 0.05, 130.0),
                V6Observation("diastolic_blood_pressure", 0.05, 76.0),
                V6Observation("heart_rate", 0.05, 78.0),
                V6Observation("respiratory_rate", 0.05, 16.0),
                V6Observation("oxygen_saturation", 0.05, 98.0),
                V6Observation("glasgow_coma_scale", 0.05, 15.0),
                V6Observation("muscle_weakness", 0.08, 1.0),
            ),
            actions=(),
            modifiers=p_r0.modifiers,
            now_h=0.08,
            age_years=80.0,
        )
        post_r1c = infer_posterior(self.cards, p_r1c, self.vocab)
        dec_r1c = evaluate_actions_poker(self.cards, p_r1c, post_r1c)
        self.assertEqual(post_r1c.verdict, "expand_list")
        self.assertGreater(post_r1c.full_belief_with_unknown["__unknown__"], 0.50)
        self.assertIn("muscle_weakness", post_r1c.top_residuals)
        self.assertEqual(dec_r1c.status, "abstain_expand_list")
        self.assertIsNone(dec_r1c.recommended_regimen)

    def test_t2_r1_shock_vitals_immediately_flip_to_cultures_then_broad_abx(self) -> None:
        """T2: Adding R1 shock/hypoxemic vitals (収縮期血圧 / SBP 80 mmHg, 呼吸数 / RR 30/min,
        経皮的酸素飽和度 / SpO2 88%, 心拍数 / HR 120/min) immediately exits deferral, orders both
        血液培養陽性 / Blood culture and 尿培養陽性 / Urine culture pre-treatment, and initiates
        broad-spectrum antimicrobials.
        """
        assert self.vocab is not None
        p_r0 = self._build_r0_elderly_door_triage_patient()
        p_r1b = V6Patient(
            case_id="PHASE8_R1B_SHOCK_VITALS",
            observations=p_r0.observations
            + (
                V6Observation("systolic_blood_pressure", 0.05, 80.0),
                V6Observation("heart_rate", 0.05, 120.0),
                V6Observation("respiratory_rate", 0.05, 30.0),
                V6Observation("oxygen_saturation", 0.05, 88.0),
            ),
            actions=(),
            modifiers=p_r0.modifiers,
            now_h=0.05,
            age_years=80.0,
        )
        post_r1b = infer_posterior(self.cards, p_r1b, self.vocab)
        dec_r1b = evaluate_actions_poker(self.cards, p_r1b, post_r1b)

        self.assertEqual(dec_r1b.status, "recommend_action")
        assert dec_r1b.recommended_strategy is not None
        self.assertTrue(
            any(aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS for aid in dec_r1b.recommended_strategy.action_ids)
        )
        self.assertIn("blood_culture_positivity", dec_r1b.pre_action_specimens)
        self.assertIn("urine_culture_positivity", dec_r1b.pre_action_specimens)
        assert dec_r1b.recommended_regimen is not None
        self.assertGreaterEqual(dec_r1b.recommended_regimen.expected_microbial_coverage, 0.85)
        self.assertGreaterEqual(len(dec_r1b.recommended_regimen.agent_ids), 2)

    def test_t3_r1_stable_vitals_still_defer_abx_pending_rapid_labs_urinalysis_cxr(self) -> None:
        """T3: Adding R1 stable vitals (血圧 / BP 130/76 mmHg, 心拍数 / HR 78/min,
        呼吸数 / RR 16/min, 経皮的酸素飽和度 / SpO2 98%, GCS 15) with labs/urinalysis/imaging
        pending keeps status == 'defer_for_rapid_workup' and elevates rapid labs, urinalysis,
        and bedside imaging in rank_next_tests_poker.
        """
        assert self.vocab is not None
        p_r0 = self._build_r0_elderly_door_triage_patient()
        p_r1a = V6Patient(
            case_id="PHASE8_R1A_STABLE_VITALS",
            observations=p_r0.observations
            + (
                V6Observation("systolic_blood_pressure", 0.05, 130.0),
                V6Observation("diastolic_blood_pressure", 0.05, 76.0),
                V6Observation("heart_rate", 0.05, 78.0),
                V6Observation("respiratory_rate", 0.05, 16.0),
                V6Observation("oxygen_saturation", 0.05, 98.0),
                V6Observation("glasgow_coma_scale", 0.05, 15.0),
            ),
            actions=(),
            modifiers=p_r0.modifiers,
            now_h=0.05,
            age_years=80.0,
        )
        post_r1a = infer_posterior(self.cards, p_r1a, self.vocab)
        dec_r1a = evaluate_actions_poker(self.cards, p_r1a, post_r1a)
        tests_r1a = rank_next_tests_poker(self.cards, p_r1a, post_r1a, dec_r1a, self.vocab, top_k=10)

        self.assertEqual(dec_r1a.status, "defer_for_rapid_workup")
        self.assertIsNone(dec_r1a.recommended_regimen)
        self.assertEqual(dec_r1a.pre_action_specimens, ())
        self.assertGreaterEqual(dec_r1a.defer_horizon_h, 0.35)

        top_r1a_ids = {t.item_id for t in tests_r1a}
        self.assertTrue(
            bool(top_r1a_ids & {"serum_crp", "serum_procalcitonin", "white_blood_cell_count"}),
            f"Expected rapid inflammatory blood labs in R1a top EVOI orders, got {top_r1a_ids}",
        )
        self.assertTrue(
            bool(top_r1a_ids & {"urine_wbc_per_hpf", "urine_leukocyte_esterase_positivity"}),
            f"Expected 尿定性・尿沈渣 / Urinalysis in R1a top EVOI orders, got {top_r1a_ids}",
        )
        self.assertTrue(
            bool(
                top_r1a_ids
                & {"pulmonary_consolidation", "biliary_duct_dilation", "hydronephrosis_urinary_obstruction"}
            ),
            f"Expected focused chest/abdominal imaging in R1a top EVOI orders, got {top_r1a_ids}",
        )

    def test_t4_geriatric_pyrexia_blunting_symmetry_and_constitutional_zero_point(self) -> None:
        """T4: 高齢者発熱鈍麻 / Geriatric pyrexia blunting attenuates hypothalamic fever rise
        above 36.8 degC by ~30% at age 85 (1.0 for age=None or <60) symmetrically across
        organ trajectories and U_open, and constitutional cytokine readouts have exact 0.0
        excess at healthy il6_push = 0.
        """
        assert self.vocab is not None
        self.assertEqual(geriatric_pyrexia_gain(None), 1.0)
        self.assertEqual(geriatric_pyrexia_gain(45.0), 1.0)
        self.assertEqual(geriatric_pyrexia_gain(60.0), 1.0)
        self.assertAlmostEqual(geriatric_pyrexia_gain(85.0), 0.70, places=3)
        self.assertLess(age_resting_renal_capacity(85.0), 1.0)
        self.assertGreaterEqual(age_resting_renal_capacity(85.0), 0.85)

        # Exact 0.0 healthy zero-point and monotonic rise on constitutional cytokine readouts
        u_zero = np.zeros((1, 6, 4), dtype=np.float64)
        sys_zero = compute_systemic_coupled_readouts(u_zero, dt_h=2.0)
        for item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS:
            self.assertTrue(np.all(sys_zero[f"{item_id}_excess"] == 0.0))

        u_mod = np.zeros((1, 6, 4), dtype=np.float64)
        u_mod[0, 0, :] = 0.80
        u_high = np.zeros((1, 6, 4), dtype=np.float64)
        u_high[0, 0, :] = 1.50
        sys_mod = compute_systemic_coupled_readouts(u_mod, dt_h=2.0)
        sys_high = compute_systemic_coupled_readouts(u_high, dt_h=2.0)
        for item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS:
            key = f"{item_id}_excess"
            self.assertGreater(float(sys_mod[key][0, -1]), 0.05)
            self.assertGreater(float(sys_high[key][0, -1]), float(sys_mod[key][0, -1]))

        # Symmetric temperature rise attenuation (~30% at age=85) in compute_organ_trajectories
        t_grid = np.arange(-48.0, 2.0, 2.0, dtype=np.float64)
        u_fev = np.zeros((1, 6, len(t_grid)), dtype=np.float64)
        u_fev[0, 0, :] = 1.25
        host_young = HostModifiers()
        host_85 = derive_host_modifiers_from_context((), "85yo patient", age_years=85.0)
        traj_young = compute_organ_trajectories(u_fev, dt_h=2.0, modifiers=host_young)
        traj_85 = compute_organ_trajectories(u_fev, dt_h=2.0, modifiers=host_85)
        rise_young = float(traj_young["body_temperature"][0, -1] - 36.8)
        rise_85 = float(traj_85["body_temperature"][0, -1] - 36.8)
        self.assertGreater(rise_young, 1.0)
        self.assertAlmostEqual(rise_85 / rise_young, 0.70, places=2)

        # Verify demographics.age parsing in load_patient_from_case_json + U_open symmetry
        sample_case = {
            "case_id": "AGE85_LOADER_CHECK",
            "demographics": {"age": 85, "sex": "F"},
            "observations": [
                {"axis_id": "body_temperature", "day": 0, "value": 37.6, "source_text_value": "37.6C"},
                {"axis_id": "fever_history", "day": 0, "value": 1, "source_text_value": "low-grade fever"},
            ],
            "lab_trajectories": [],
            "imaging": [],
            "exposures": [],
            "actions": [],
        }
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / "age85_case.json"
            cp.write_text(json.dumps(sample_case), encoding="utf-8")
            loaded_pat = load_patient_from_case_json(cp, self.vocab)
            self.assertEqual(loaded_pat.age_years, 85.0)
            self.assertAlmostEqual(loaded_pat.modifiers.pyrexia_gain, 0.70, places=3)
            self.assertAlmostEqual(loaded_pat.modifiers.renal_capacity, age_resting_renal_capacity(85.0), places=3)

        # At 37.6 degC, age=85 matches occult systemic inflammation better than young gain=1.0
        from v6.inference import build_adaptive_time_grid, prepare_patient_evidence

        pat_young_376 = V6Patient(
            case_id="YOUNG_376",
            observations=(
                V6Observation("body_temperature", 0.0, 37.6),
                V6Observation("serum_crp", 0.0, 145.0),
            ),
            modifiers=host_young,
            now_h=0.0,
            age_years=35.0,
        )
        pat_old_376 = V6Patient(
            case_id="OLD85_376",
            observations=pat_young_376.observations,
            modifiers=host_85,
            now_h=0.0,
            age_years=85.0,
        )
        prep_y = prepare_patient_evidence(pat_young_376, self.vocab)
        prep_o = prepare_patient_evidence(pat_old_376, self.vocab)
        tg, dte = build_adaptive_time_grid(self.cards, pat_old_376)
        ll_open_y = compute_open_world_organ_loglik(pat_young_376, self.vocab, prep_y, tg, dte)
        ll_open_o = compute_open_world_organ_loglik(pat_old_376, self.vocab, prep_o, tg, dte)
        self.assertGreater(ll_open_o, ll_open_y)

    def test_t5_pre_drainage_exudate_resorption_action_aliases_and_r0_helper(self) -> None:
        """T5: Pre-drainage (t <= t_inv_drain) closed-space collection persistence keeps
        PMC12237708 R5 single 細菌性肺炎（定型肺炎） / Bacterial pneumonia [bacterial_pneumonia];
        pharmacology action alias 'start_macrolide_or_fluoroquinolone' maps to
        'start_atypical_coverage'; and run_door_triage_r0 masks real cases cleanly to R0.
        """
        assert self.vocab is not None

        # 1. Action alias resolution
        self.assertEqual(
            resolve_v6_action_id("start_macrolide_or_fluoroquinolone"),
            "start_atypical_coverage",
        )
        leg_case_path = BLIND_CASES_DIR / "WAVE4B_LEGIONELLA_OR_OBSTRUCTIVE_UTI_PMC4670643.json"
        self.assertTrue(leg_case_path.exists(), f"Missing calibration case {leg_case_path}")
        leg_pat = load_patient_from_case_json(leg_case_path, self.vocab)
        self.assertIn("start_atypical_coverage", [a.action_id for a in leg_pat.actions])

        # 2. PMC12237708 R5 stays single bacterial_pneumonia + R0 door triage helper check
        pna_case_path = BLIND_CASES_DIR / "WAVE4A_BACTERIAL_PNEUMONIA_PMC12237708.json"
        self.assertTrue(pna_case_path.exists(), f"Missing calibration case {pna_case_path}")
        ep = run_rolling_horizon_case(
            pna_case_path,
            self.cards,
            self.vocab,
            true_leaf="bacterial_pneumonia",
            true_parent="pneumonia",
        )
        fin = ep.rounds[-1]
        self.assertEqual(fin.top_hypothesis, "bacterial_pneumonia")
        self.assertEqual(fin.top_leaf, "bacterial_pneumonia")
        self.assertNotIn("+", fin.top_hypothesis)

        r0_rec = run_door_triage_r0(pna_case_path, self.cards, self.vocab)
        self.assertEqual(r0_rec.round_idx, 0)
        self.assertEqual(r0_rec.n_actions_so_far, 0)
        self.assertEqual(r0_rec.decision_status, "defer_for_rapid_workup")
        self.assertIsNone(r0_rec.recommended_regimen_id)
        assert r0_rec.posterior is not None
        # Verify R0 masked out all labs, imaging, physical signs, and non-temperature vitals
        full_pat = load_patient_from_case_json(pna_case_path, self.vocab)
        self.assertLess(r0_rec.n_obs, len(full_pat.observations))
        self.assertTrue(
            bool(
                set(r0_rec.ordered_tests[:5])
                & {
                    "systolic_blood_pressure",
                    "oxygen_saturation",
                    "respiratory_rate",
                    "heart_rate",
                    "glasgow_coma_scale",
                }
            )
        )

    def test_t6_organ_hard_constraints_and_ten_card_selfcheck_gate(self) -> None:
        """T6: All U1-U10 organ faucet & constitutional/geriatric hard constraints have
        0 violations, and 10-card synthetic selfcheck passes with 0 false coronations.
        """
        self.assertEqual(verify_organ_hard_constraints(), [])
        self.assertEqual(run_selfcheck(), 0)


if __name__ == "__main__":
    unittest.main()
