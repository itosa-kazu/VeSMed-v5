"""VeSMed V6 Phase-9 active history-taking POMDP, sensorium filter, causal C->D priors & symptom symmetry suite (T1-T7).

All medical terms strictly use 日本語 + English (+ story_id) per AGENTS.md:
- T1: R_CC Chief-Complaint `黄疸 / Jaundice [jaundice]` active anamnesis & drug exposure probe:
  * Starting with ONLY `age = 72, jaundice = 1`, `rank_next_history_questions_poker` surfaces
    `服薬歴・新規薬剤/サプリメント曝露の問診 / Medication & recent drug/supplement exposure history [history_drug_exposure]`,
    `発症時期・症状経過速度の問診 / Symptom onset timing & temporal course history [history_symptom_onset]`,
    and biliary/cholestatic localizers (`掻痒感 / Pruritus [pruritus]`, `右上腹部痛 / Right upper quadrant pain [right_upper_quadrant_pain]`,
    `発熱の訴え / History of fever [fever_history]`) at verbal anamnesis latency (`tau_tat_h = 0.01h, c_acq = 0.0004`).
  * Unsealing `WAVE5A_CHOLESTATIC_OR_BILIARY_OBSTRUCTION_PMC13457025` via `run_chief_complaint_anamnesis_r_cc`
    unseals `セファドロキシル / Cefadroxil` (`history_drug_exposure(+:cefadroxil)`), `-14.0d` onset, and `掻痒感 / Pruritus [pruritus(+)]`,
    with zero fabricated negatives on unrecorded symptoms, elevating
    `胆汁うっ滞型薬物性肝障害 / Cholestatic drug-induced liver injury [dili_cholestatic]`.
  * Conversely, explicit pertinent-negative drug inquiry (`exposure_inquired = True, exposures = ()`)
    suppresses `exposure` cards (`胆汁うっ滞型薬物性肝障害 / Cholestatic DILI [dili_cholestatic]`,
    `肝細胞障害型薬物性肝障害 / Hepatocellular DILI [dili_hepatocellular]`) relative to unasked `exposure_inquired = False`.
- T2: R_CC Chief-Complaint `発熱の訴え / History of fever [fever_history]` active anamnesis & 2-Step Workup-Routing EVOI:
  * `run_chief_complaint_anamnesis_r_cc` on `WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342`
    (`ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]`) asks respiratory clues
    (`咳嗽 / Cough [cough]`, `呼吸困難 / Dyspnea [dyspnea]`), tightens posterior entropy (`posterior_tightening_nats > 0.25`),
    and routes downstream workup toward objective chest/viral diagnostics
    (`肺浸潤影・コンソリデーション / Pulmonary consolidation [pulmonary_consolidation]`,
    `呼吸器ウイルス迅速抗原・PCR / Respiratory viral antigen or PCR [respiratory_viral_antigen_or_pcr]`).
- T3: Smooth C^1 Human Sensorium Filter `r_sens(age, GCS, altered_mental_status)`:
  * Lucid 28yo (`グラスゴー・コーマ・スケール / Glasgow Coma Scale [glasgow_coma_scale = 15]`) has `r_sens == 1.0`,
    giving explicit negative focal symptoms (`排尿時痛 / Dysuria [dysuria = 0]`,
    `右上腹部痛 / Right upper quadrant pain [right_upper_quadrant_pain = 0]`,
    `側腹部痛・腰背部痛 / Flank pain [flank_pain = 0]`) full Bayesian exclusionary weight.
  * Delirious 85yo (`glasgow_coma_scale = 10`, `意識障害・錯乱 / Altered mental status [altered_mental_status = 1]`)
    has smooth `r_sens < 0.45`, attenuating negative-symptom exclusion against visceral infection
    (`非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis [acute_pyelonephritis]`,
    `急性胆嚢炎 / Acute cholecystitis [acute_cholecystitis]`) and dropping verbal symptom EVOI relative to objective workup.
- T4: Causal Arrow Separation (`C -> D` vs `D -> Y`) & Microbial Resistance Drift — Zero False Coronation:
  * `尿道カテーテル留置 / Indwelling urinary catheter [indwelling_urinary_catheter_present = 1]` +
    `最近の手術・器具操作 / Recent surgery or instrumentation [recent_surgery_instrumentation = 1]` increases prior/posterior
    mass on `閉塞性腎盂腎炎 / Obstructive pyelonephritis [obstructive_pyelonephritis]` and shifts `infer_pathogen_posterior`
    toward healthcare/resistant flora (`ESBL/AmpC産生腸内細菌目 / ESBL or AmpC Enterobacterales [enteric_gnr_esbl_ampc]`,
    `緑膿菌等ブドウ糖非発酵菌 / Pseudomonas & non-fermenters [nonfermenter_pseudomonas]`,
    `腸球菌 / Enterococcus faecalis [enterococcus_faecalis]`),
  * WHILE leaving `log_bf_vs_unknown` (`log_bf_open`) 100% invariant (`0.0` downstream inflation) and preserving
    `expand_list` (`0` false coronations) on out-of-deck `WAVE5B_MIMIC_GERIATRIC_IMMOBILITY_FEVER_PMC5658533`
    (`クラウン・デンス症候群・両膝偽痛風 / Crowned dens syndrome & bilateral knee pseudogout`) even when
    `indwelling_urinary_catheter_present = 1` and `糖尿病 / Diabetes mellitus [diabetes_mellitus = 1]` are added.
- T5: Open-World Organ-Channel Symptom Symmetry:
  * On `WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342` (`ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]`) at `R0`
    (`run_door_triage_r0`, 13 respiratory/flu symptoms without vitals/labs/CXR), `P(__unknown__) >= 0.12` and
    `verdict == "split"`, while full `R1-R5` (`run_rolling_horizon_case`) converges cleanly to `identified` `viral_pneumonia`.
- T6: Temporal `reported_onset_h` Anchor across `persistent_lesion`, `self_limited`, and `exposure` `driver_mode` cards.
- T7: 10-Card `context_priors` 14-item epidemiological contract + `U1-U10` organ faucet hard constraints + `v6.selfcheck`.
"""
from __future__ import annotations

import math
import unittest
from pathlib import Path

import numpy as np

from v6.fast_kernel import build_latent_grid
from v6.inference import (
    build_adaptive_time_grid,
    compute_context_prior_log_shifts,
    infer_posterior,
)
from v6.microbiology import infer_pathogen_posterior
from v6.physiology import (
    compute_symptom_sensorium_reliability,
    patient_sensorium_reliability,
    verify_organ_hard_constraints,
)
from v6.poker_decision import (
    evaluate_actions_poker,
    get_modality_tat_and_cost,
    rank_next_history_questions_poker,
    rank_next_tests_poker,
)
from v6.rolling_horizon import (
    extract_history_envelope,
    run_chief_complaint_anamnesis_r_cc,
    run_door_triage_r0,
    run_rolling_horizon_case,
)
from v6.schema import (
    DiseaseCard,
    V6Exposure,
    V6Observation,
    V6Patient,
    derive_host_modifiers_from_context,
    load_all_cards,
    load_patient_from_case_json,
    load_v6_vocab,
)
from v6.selfcheck import run_selfcheck


REPO_ROOT: Path = Path(__file__).resolve().parents[2]
CARDS_DIR: Path = REPO_ROOT / "v6" / "cards"
BLIND_CASES_DIR: Path = REPO_ROOT / "v6" / "blind_cases"


class TestV6Phase9HistoryEmergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_t1_r_cc_jaundice_active_anamnesis_and_pertinent_negative_drug_exposure(self) -> None:
        """T1: Starting with ONLY age=72 and 黄疸 / Jaundice [jaundice=1], rank_next_history_questions_poker
        surfaces history_drug_exposure, history_symptom_onset, and hepatobiliary/cholestatic localizers;
        unsealing PMC13457025 elevates 胆汁うっ滞型薬物性肝障害 / Cholestatic DILI [dili_cholestatic];
        explicit pertinent-negative drug history (exposure_inquired=True) suppresses exposure cards.
        """
        assert self.vocab is not None

        # 1. Pure R_CC door arrival: 72yo patient presenting solely with 黄疸 / Jaundice [jaundice=1]
        obs_jaundice = (V6Observation("jaundice", 0.0, 1.0),)
        host_72 = derive_host_modifiers_from_context(obs_jaundice, vocab=self.vocab, age_years=72.0)
        pat_cc_jaundice = V6Patient(
            case_id="PHASE9_T1_PURE_JAUNDICE_CC",
            observations=obs_jaundice,
            exposures=(),
            actions=(),
            modifiers=host_72,
            now_h=0.0,
            age_years=72.0,
            reported_onset_h=None,
            onset_inquired=False,
            exposure_inquired=False,
        )
        post_cc = infer_posterior(self.cards, pat_cc_jaundice, self.vocab)
        dec_cc = evaluate_actions_poker(self.cards, pat_cc_jaundice, post_cc)
        hx_qs = rank_next_history_questions_poker(
            self.cards, pat_cc_jaundice, post_cc, dec_cc, self.vocab, top_k=6
        )
        asked_ids = [q.item_id for q in hx_qs]

        self.assertGreaterEqual(len(hx_qs), 4)
        for q in hx_qs:
            self.assertAlmostEqual(q.tau_tat_h, 0.01, places=4)
            self.assertAlmostEqual(q.c_acq, 0.0004, places=5)

        # Verify modality physical (tau_tat_h, c_acq) separation for verbal 問診 / Anamnesis
        tau_sym, c_sym = get_modality_tat_and_cost(self.vocab.items["pruritus"])
        tau_ctx, c_ctx = get_modality_tat_and_cost(self.vocab.items["recent_antibiotic_exposure"])
        self.assertAlmostEqual(tau_sym, 0.01, places=4)
        self.assertAlmostEqual(c_sym, 0.0004, places=5)
        self.assertAlmostEqual(tau_ctx, 0.01, places=4)
        self.assertAlmostEqual(c_ctx, 0.0004, places=5)

        self.assertTrue(
            "history_drug_exposure" in asked_ids or "recent_antibiotic_exposure" in asked_ids,
            f"Expected medication/antibiotic exposure probe in top 黄疸 / Jaundice anamnesis, got {asked_ids}",
        )
        self.assertIn(
            "history_drug_exposure",
            [
                q.item_id
                for q in rank_next_history_questions_poker(
                    self.cards, pat_cc_jaundice, post_cc, dec_cc, self.vocab, top_k=8
                )
            ],
        )
        biliary_cholestatic_probes = {
            "history_drug_exposure",
            "history_symptom_onset",
            "pruritus",
            "right_upper_quadrant_pain",
            "fever_history",
            "chills_rigors",
            "recent_antibiotic_exposure",
            "recent_surgery_instrumentation",
        }
        self.assertGreaterEqual(
            len(set(asked_ids) & biliary_cholestatic_probes),
            3,
            f"Expected >=3 hepatobiliary/exposure/onset probes for 黄疸 / Jaundice, got {asked_ids}",
        )

        # 2. Active R_CC -> R_PostHx unsealing on PMC13457025 (セファドロキシル関連胆汁うっ滞型薬物性肝障害 / Cefadroxil cholestatic DILI)
        dili_case = BLIND_CASES_DIR / "WAVE5A_CHOLESTATIC_OR_BILIARY_OBSTRUCTION_PMC13457025.json"
        self.assertTrue(dili_case.exists(), f"Missing calibration case {dili_case}")

        env_dili = extract_history_envelope(dili_case, self.vocab)
        assert env_dili.chief_complaint_obs is not None
        self.assertEqual(env_dili.chief_complaint_obs.item_id, "jaundice")
        # Unmentioned symptoms must return 'unrecorded' (zero fabricated negatives)
        self.assertEqual(env_dili.probe_answer_status("dysuria"), "unrecorded")
        self.assertEqual(env_dili.probe_answer_status("cough"), "unrecorded")

        rep_dili = run_chief_complaint_anamnesis_r_cc(
            dili_case,
            cards=self.cards,
            vocab=self.vocab,
            ask_top_k=6,
            true_leaf="dili_cholestatic",
            true_parent="dili",
        )
        clues_str = " | ".join(rep_dili.unsealed_history_clues).lower()
        self.assertIn("cefadroxil", clues_str)
        self.assertIn("history_symptom_onset(-14.0d)", rep_dili.unsealed_history_clues)
        self.assertIn("pruritus(+)", rep_dili.unsealed_history_clues)
        self.assertGreater(rep_dili.posterior_tightening_nats, 0.15)

        assert rep_dili.r_cc_round.posterior is not None
        assert rep_dili.r_post_hx_round.posterior is not None
        p_dili_cc = rep_dili.r_cc_round.posterior.disease_post["dili_cholestatic"]
        p_dili_hx = rep_dili.r_post_hx_round.posterior.disease_post["dili_cholestatic"]
        self.assertGreater(p_dili_hx, p_dili_cc + 0.06)
        self.assertGreater(p_dili_hx, p_dili_cc * 1.50)
        self.assertGreater(rep_dili.target_parent_gain, 0.0)

        ep_dili_full = run_rolling_horizon_case(
            dili_case,
            self.cards,
            self.vocab,
            true_leaf="dili_cholestatic",
            true_parent="dili",
            include_r_cc=True,
        )
        self.assertEqual(ep_dili_full.rounds[-1].top_leaf, "dili_cholestatic")
        self.assertEqual(ep_dili_full.rounds[-1].verdict, "identified")
        self.assertTrue(ep_dili_full.final_zero_false_coronation)

        # Guard meta-history probes inside rolling_horizon rapid-assay scan (e.g. PMC13847163 急性胆嚢炎 / Acute cholecystitis)
        chole_case = BLIND_CASES_DIR / "WAVE4A_ACUTE_CHOLECYSTITIS_OR_CHOLANGITIS_PMC13847163.json"
        ep_chole = run_rolling_horizon_case(
            chole_case,
            self.cards,
            self.vocab,
            true_leaf="acute_cholecystitis",
            true_parent="biliary_disease",
        )
        self.assertEqual(ep_chole.rounds[-1].top_leaf, "acute_cholecystitis")
        self.assertEqual(ep_chole.rounds[-1].verdict, "identified")

        # 3. Explicit pertinent-negative drug inquiry (exposure_inquired=True, exposures=()) suppresses exposure cards
        pat_exp_neg = V6Patient(
            case_id="PHASE9_T1_EXPLICIT_NO_DRUG_EXPOSURE",
            observations=obs_jaundice,
            exposures=(),
            actions=(),
            modifiers=host_72,
            now_h=0.0,
            age_years=72.0,
            exposure_inquired=True,
        )
        post_exp_neg = infer_posterior(self.cards, pat_exp_neg, self.vocab)
        expected_delta_ll = math.log(0.10 / 0.35)
        for exp_did in ("dili_cholestatic", "dili_hepatocellular"):
            delta_ll = (
                post_exp_neg.fits[exp_did].log_marginal_lik
                - post_cc.fits[exp_did].log_marginal_lik
            )
            self.assertAlmostEqual(delta_ll, expected_delta_ll, places=4)
            self.assertLess(
                post_exp_neg.disease_post[exp_did],
                post_cc.disease_post[exp_did] * 0.55,
            )
        self.assertLess(post_exp_neg.parent_post["dili"], post_cc.parent_post["dili"] * 0.55)

    def test_t2_r_cc_fever_active_anamnesis_and_two_step_workup_routing(self) -> None:
        """T2: R_CC Chief-Complaint 発熱の訴え / History of fever [fever_history] on PMC8776342
        (ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]) asks 咳嗽 / Cough [cough] and
        呼吸困難 / Dyspnea [dyspnea], tightens posterior entropy (>0.25 nats), and routes
        downstream workup toward objective chest/viral diagnostics.
        """
        assert self.vocab is not None
        viral_case = BLIND_CASES_DIR / "WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342.json"
        self.assertTrue(viral_case.exists(), f"Missing calibration case {viral_case}")

        rep_fev = run_chief_complaint_anamnesis_r_cc(
            viral_case,
            cards=self.cards,
            vocab=self.vocab,
            ask_top_k=6,
            true_leaf="viral_pneumonia",
            true_parent="pneumonia",
        )
        assert rep_fev.history_envelope.chief_complaint_obs is not None
        self.assertEqual(rep_fev.history_envelope.chief_complaint_obs.item_id, "fever_history")

        asked_ids = {q.item_id for q in rep_fev.asked_questions}
        self.assertTrue(
            {"cough", "dyspnea"} <= asked_ids,
            f"Expected 咳嗽 / Cough and 呼吸困難 / Dyspnea in R_CC fever questions, got {asked_ids}",
        )
        self.assertIn("cough(+)", rep_fev.unsealed_history_clues)
        self.assertIn("dyspnea(+)", rep_fev.unsealed_history_clues)
        self.assertGreater(rep_fev.posterior_tightening_nats, 0.25)
        self.assertGreater(rep_fev.target_parent_gain, 0.25)
        self.assertNotIn(rep_fev.r_cc_round.verdict, ("identified", "coinfection_identified"))
        self.assertNotIn(rep_fev.r_post_hx_round.verdict, ("identified", "coinfection_identified"))

        # At pure R_PostHx (vitals still unmeasured), respiratory vitals (oxygen_saturation, respiratory_rate)
        # jump directly to ranks #1 and #2 of the bedside primary survey!
        self.assertEqual(
            set(rep_fev.r_post_hx_round.ordered_tests[:2]),
            {"oxygen_saturation", "respiratory_rate"},
        )

        # Once baseline bedside vitals are measured, post-anamnesis (fever_history + cough + dyspnea)
        # routes downstream workup directly to objective chest/respiratory diagnostics and drops abdominal scans
        measured_vitals = (
            V6Observation("body_temperature", 0.0, 38.2),
            V6Observation("systolic_blood_pressure", 0.0, 126.0),
            V6Observation("diastolic_blood_pressure", 0.0, 76.0),
            V6Observation("heart_rate", 0.0, 88.0),
            V6Observation("respiratory_rate", 0.0, 18.0),
            V6Observation("oxygen_saturation", 0.0, 96.0),
            V6Observation("glasgow_coma_scale", 0.0, 15.0),
        )
        obs_routed = measured_vitals + (
            V6Observation("fever_history", 0.0, 1.0),
            V6Observation("cough", 0.0, 1.0),
            V6Observation("dyspnea", 0.0, 1.0),
        )
        pat_routed = V6Patient(
            case_id="PMC8776342_POST_HX_ROUTING",
            observations=obs_routed,
            modifiers=derive_host_modifiers_from_context(
                obs_routed, vocab=self.vocab, age_years=rep_fev.history_envelope.age_years
            ),
            now_h=0.0,
            age_years=rep_fev.history_envelope.age_years,
        )
        post_routed = infer_posterior(self.cards, pat_routed, self.vocab)
        dec_routed = evaluate_actions_poker(self.cards, pat_routed, post_routed)
        routed_orders = [
            t.item_id
            for t in rank_next_tests_poker(
                self.cards, pat_routed, post_routed, dec_routed, self.vocab, top_k=10
            )
        ]
        chest_respiratory_workup = {
            "pulmonary_consolidation",
            "ground_glass_opacity",
            "respiratory_viral_antigen_or_pcr",
            "legionella_urinary_antigen",
            "pneumococcal_rapid_antigen",
        }
        self.assertGreaterEqual(
            len(set(routed_orders) & chest_respiratory_workup),
            3,
            f"Expected >=3 downstream chest/respiratory workup items after Cough + Dyspnea anamnesis, got {routed_orders}",
        )
        self.assertNotIn("biliary_duct_dilation", routed_orders)
        self.assertNotIn("hydronephrosis_urinary_obstruction", routed_orders)

        # In PMC8776342 rolling horizon, EVOI actively orders and unseals respiratory_viral_antigen_or_pcr(+)
        ep_viral = run_rolling_horizon_case(
            viral_case,
            self.cards,
            self.vocab,
            true_leaf="viral_pneumonia",
            true_parent="pneumonia",
        )
        self.assertIn("respiratory_viral_antigen_or_pcr(+)", ep_viral.unsealed_clinchers)

    def test_t3_human_sensorium_filter_attenuates_delirious_negative_symptoms_and_verbal_evoi(self) -> None:
        """T3: Lucid 28yo (グラスゴー・コーマ・スケール / GCS 15) has r_sens == 1.0 so explicit negative
        focal symptoms (排尿時痛 / Dysuria [dysuria=0], 右上腹部痛 / RUQ pain [right_upper_quadrant_pain=0])
        carry full Bayesian exclusionary weight, whereas 85yo delirious patient (GCS 10,
        意識障害・錯乱 / Altered mental status [altered_mental_status=1]) has smooth r_sens < 0.45,
        attenuating negative-symptom penalty against visceral infection and dropping verbal symptom EVOI.
        """
        assert self.vocab is not None

        # 1. Smooth C^1 monotonic reliability bounds
        r_lucid_28 = compute_symptom_sensorium_reliability(age_years=28.0, gcs=15.0, altered_mental_status=0.0)
        r_lucid_65 = compute_symptom_sensorium_reliability(age_years=65.0, gcs=15.0, altered_mental_status=0.0)
        r_lucid_80 = compute_symptom_sensorium_reliability(age_years=80.0, gcs=15.0, altered_mental_status=0.0)
        r_lucid_85 = compute_symptom_sensorium_reliability(age_years=85.0, gcs=15.0, altered_mental_status=0.0)
        r_lucid_95 = compute_symptom_sensorium_reliability(age_years=95.0, gcs=15.0, altered_mental_status=0.0)
        r_delir_85 = compute_symptom_sensorium_reliability(age_years=85.0, gcs=10.0, altered_mental_status=1.0)

        self.assertEqual(r_lucid_28, 1.0)
        self.assertEqual(r_lucid_65, 1.0)
        self.assertAlmostEqual(r_lucid_80, 0.82, places=2)
        self.assertAlmostEqual(r_lucid_85, 0.76, places=2)
        self.assertAlmostEqual(r_lucid_95, 0.70, places=2)
        self.assertGreaterEqual(r_delir_85, 0.30)
        self.assertLess(r_delir_85, 0.45)

        # 2. Bayesian exclusionary weight attenuation on negative visceral focal symptoms
        common_vitals_labs = (
            V6Observation("body_temperature", 0.0, 38.4),
            V6Observation("systolic_blood_pressure", 0.0, 124.0),
            V6Observation("diastolic_blood_pressure", 0.0, 74.0),
            V6Observation("heart_rate", 0.0, 88.0),
            V6Observation("respiratory_rate", 0.0, 18.0),
            V6Observation("oxygen_saturation", 0.0, 97.0),
            V6Observation("white_blood_cell_count", 0.0, 14.6),
            V6Observation("serum_crp", 0.0, 108.0),
        )
        neg_focal_syms = (
            V6Observation("dysuria", 0.0, 0.0),
            V6Observation("flank_pain", 0.0, 0.0),
            V6Observation("right_upper_quadrant_pain", 0.0, 0.0),
        )
        obs_28_base = common_vitals_labs + (V6Observation("glasgow_coma_scale", 0.0, 15.0),)
        obs_85_base = common_vitals_labs + (
            V6Observation("glasgow_coma_scale", 0.0, 10.0),
            V6Observation("altered_mental_status", 0.0, 1.0),
        )

        pat_28_base = V6Patient(
            case_id="PHASE9_T3_LUCID_28_BASE",
            observations=obs_28_base,
            modifiers=derive_host_modifiers_from_context(obs_28_base, vocab=self.vocab, age_years=28.0),
            now_h=0.0,
            age_years=28.0,
        )
        pat_28_neg = V6Patient(
            case_id="PHASE9_T3_LUCID_28_NEG",
            observations=obs_28_base + neg_focal_syms,
            modifiers=pat_28_base.modifiers,
            now_h=0.0,
            age_years=28.0,
        )
        pat_85_base = V6Patient(
            case_id="PHASE9_T3_DELIR_85_BASE",
            observations=obs_85_base,
            modifiers=derive_host_modifiers_from_context(obs_85_base, vocab=self.vocab, age_years=85.0),
            now_h=0.0,
            age_years=85.0,
        )
        pat_85_neg = V6Patient(
            case_id="PHASE9_T3_DELIR_85_NEG",
            observations=obs_85_base + neg_focal_syms,
            modifiers=pat_85_base.modifiers,
            now_h=0.0,
            age_years=85.0,
        )

        self.assertEqual(patient_sensorium_reliability(pat_28_base.observations, 28.0, 0.0), 1.0)
        self.assertLess(patient_sensorium_reliability(pat_85_base.observations, 85.0, 0.0), 0.45)

        post_28_base = infer_posterior(self.cards, pat_28_base, self.vocab)
        post_28_neg = infer_posterior(self.cards, pat_28_neg, self.vocab)
        post_85_base = infer_posterior(self.cards, pat_85_base, self.vocab)
        post_85_neg = infer_posterior(self.cards, pat_85_neg, self.vocab)

        for visceral_did in ("acute_pyelonephritis", "acute_cholecystitis"):
            pen_28 = (
                post_28_base.fits[visceral_did].log_marginal_lik
                - post_28_neg.fits[visceral_did].log_marginal_lik
            )
            pen_85 = (
                post_85_base.fits[visceral_did].log_marginal_lik
                - post_85_neg.fits[visceral_did].log_marginal_lik
            )
            self.assertGreater(pen_28, 1.0)
            self.assertLess(
                pen_85,
                0.55 * pen_28,
                f"Expected delirious 85yo negative-symptom penalty ({pen_85:.3f}) < 0.55 * lucid 28yo ({pen_28:.3f}) on {visceral_did}",
            )

        # 3. Verbal symptom EVOI & information gain drop sharply in delirious 85yo relative to objective workup
        triage_vitals = (
            V6Observation("body_temperature", 0.0, 37.7),
            V6Observation("fever_history", 0.0, 1.0),
            V6Observation("systolic_blood_pressure", 0.0, 130.0),
            V6Observation("diastolic_blood_pressure", 0.0, 76.0),
            V6Observation("heart_rate", 0.0, 78.0),
            V6Observation("respiratory_rate", 0.0, 16.0),
            V6Observation("oxygen_saturation", 0.0, 98.0),
        )
        p_triage_28 = V6Patient(
            case_id="PHASE9_T3_TRIAGE_LUCID_28",
            observations=triage_vitals + (V6Observation("glasgow_coma_scale", 0.0, 15.0),),
            modifiers=derive_host_modifiers_from_context(triage_vitals, vocab=self.vocab, age_years=28.0),
            now_h=0.0,
            age_years=28.0,
        )
        p_triage_85 = V6Patient(
            case_id="PHASE9_T3_TRIAGE_DELIR_85",
            observations=triage_vitals
            + (
                V6Observation("glasgow_coma_scale", 0.0, 10.0),
                V6Observation("altered_mental_status", 0.0, 1.0),
            ),
            modifiers=derive_host_modifiers_from_context(triage_vitals, vocab=self.vocab, age_years=85.0),
            now_h=0.0,
            age_years=85.0,
        )
        po_t28 = infer_posterior(self.cards, p_triage_28, self.vocab)
        po_t85 = infer_posterior(self.cards, p_triage_85, self.vocab)
        dec_28 = evaluate_actions_poker(self.cards, p_triage_28, po_t28)
        dec_85 = evaluate_actions_poker(self.cards, p_triage_85, po_t85)

        hx_28 = rank_next_history_questions_poker(
            self.cards, p_triage_28, po_t28, dec_28, self.vocab, top_k=10
        )
        hx_85 = rank_next_history_questions_poker(
            self.cards, p_triage_85, po_t85, dec_85, self.vocab, top_k=10
        )
        sym_evoi_28 = max(
            (q.evoi for q in hx_28 if q.item_id in self.vocab.items and self.vocab.items[q.item_id].category == "symptom"),
            default=0.0,
        )
        sym_evoi_85 = max(
            (q.evoi for q in hx_85 if q.item_id in self.vocab.items and self.vocab.items[q.item_id].category == "symptom"),
            default=0.0,
        )
        sym_ig_28 = max(
            (
                q.info_gain_nats
                for q in hx_28
                if q.item_id in self.vocab.items and self.vocab.items[q.item_id].category == "symptom"
            ),
            default=0.0,
        )
        sym_ig_85 = max(
            (
                q.info_gain_nats
                for q in hx_85
                if q.item_id in self.vocab.items and self.vocab.items[q.item_id].category == "symptom"
            ),
            default=0.0,
        )
        self.assertGreater(sym_evoi_28, 0.015)
        self.assertLess(sym_evoi_85, 0.35 * sym_evoi_28)
        self.assertLess(sym_ig_85, 0.35 * sym_ig_28)

        # In delirious 85yo, top mixed workup orders yield 100% to objective diagnostics (0 verbal symptoms in top 6)
        mixed_85 = rank_next_tests_poker(
            self.cards, p_triage_85, po_t85, dec_85, self.vocab, top_k=6
        )
        mixed_85_cats = [
            self.vocab.items[t.item_id].category if t.item_id in self.vocab.items else "meta_history"
            for t in mixed_85
        ]
        self.assertNotIn("symptom", mixed_85_cats)
        obj_ig_85 = max(
            (
                t.info_gain_nats
                for t in mixed_85
                if t.item_id in self.vocab.items
                and self.vocab.items[t.item_id].category not in ("symptom", "context")
            ),
            default=0.0,
        )
        self.assertGreater(obj_ig_85, 3.0 * sym_ig_85)

    def test_t4_causal_arrow_separation_resistance_drift_and_zero_false_coronation(self) -> None:
        """T4: 尿道カテーテル留置 / Indwelling urinary catheter [indwelling_urinary_catheter_present=1] +
        最近の手術・器具操作 / Recent surgery or instrumentation [recent_surgery_instrumentation=1]
        boosts prior mass on 閉塞性腎盂腎炎 / Obstructive pyelonephritis [obstructive_pyelonephritis]
        and shifts infer_pathogen_posterior toward resistant healthcare flora, WHILE leaving log_bf_open
        100% invariant (0.0 inflation) and preserving expand_list on out-of-deck PMC5658533
        (クラウン・デンス症候群・両膝偽痛風 / Crowned dens syndrome & pseudogout).
        """
        assert self.vocab is not None

        # 1. Undifferentiated febrile host: C -> D prior shift + AMR drift + exact 0.0 log_bf_open inflation
        base_obs = (
            V6Observation("body_temperature", 0.0, 38.5),
            V6Observation("systolic_blood_pressure", 0.0, 122.0),
            V6Observation("heart_rate", 0.0, 94.0),
            V6Observation("respiratory_rate", 0.0, 18.0),
            V6Observation("oxygen_saturation", 0.0, 97.0),
            V6Observation("glasgow_coma_scale", 0.0, 15.0),
            V6Observation("white_blood_cell_count", 0.0, 14.2),
            V6Observation("serum_crp", 0.0, 112.0),
        )
        ctx_obs = base_obs + (
            V6Observation("indwelling_urinary_catheter_present", 0.0, 1.0),
            V6Observation("recent_surgery_instrumentation", 0.0, 1.0),
        )
        pat_base = V6Patient(
            case_id="PHASE9_T4_NO_CTX",
            observations=base_obs,
            modifiers=derive_host_modifiers_from_context(base_obs, vocab=self.vocab, age_years=74.0),
            now_h=0.0,
            age_years=74.0,
        )
        pat_ctx = V6Patient(
            case_id="PHASE9_T4_CATHETER_SURGERY_CTX",
            observations=ctx_obs,
            modifiers=derive_host_modifiers_from_context(ctx_obs, vocab=self.vocab, age_years=74.0),
            now_h=0.0,
            age_years=74.0,
        )

        shifts_ctx = compute_context_prior_log_shifts(self.cards, pat_ctx, self.vocab)
        self.assertGreater(shifts_ctx["obstructive_pyelonephritis"], 0.80)

        post_base = infer_posterior(self.cards, pat_base, self.vocab)
        post_ctx = infer_posterior(self.cards, pat_ctx, self.vocab)

        self.assertGreater(
            post_ctx.disease_post["obstructive_pyelonephritis"],
            post_base.disease_post["obstructive_pyelonephritis"] * 1.25,
        )
        self.assertGreater(
            post_ctx.disease_post["obstructive_pyelonephritis"],
            post_base.disease_post["obstructive_pyelonephritis"] + 0.05,
        )

        # Strict causal separation: 0.0 downstream likelihood inflation on log_bf_vs_unknown & P(__unknown__)
        for did in self.cards:
            self.assertAlmostEqual(
                post_ctx.fits[did].log_bf_vs_unknown,
                post_base.fits[did].log_bf_vs_unknown,
                places=9,
                msg=f"Context items must cause 0.0 downstream log_bf_open inflation on {did}",
            )
            self.assertNotIn("indwelling_urinary_catheter_present", post_ctx.fits[did].residual_items)
            self.assertNotIn("recent_surgery_instrumentation", post_ctx.fits[did].residual_items)

        self.assertAlmostEqual(
            post_ctx.full_belief_with_unknown["__unknown__"],
            post_base.full_belief_with_unknown["__unknown__"],
            places=9,
        )

        # Microbial resistance drift toward ESBL/AmpC, Pseudomonas, and Enterococcus
        obst_prior = self.cards["obstructive_pyelonephritis"].pathogen_distribution
        pp_clean = infer_pathogen_posterior(obst_prior, base_obs)
        pp_cath_surg = infer_pathogen_posterior(
            obst_prior,
            ctx_obs,
            context_flags={
                "indwelling_urinary_catheter_present": 1.0,
                "recent_surgery_instrumentation": 1.0,
            },
        )
        pp_plus_abx = infer_pathogen_posterior(
            obst_prior,
            ctx_obs,
            context_flags={
                "indwelling_urinary_catheter_present": 1.0,
                "recent_surgery_instrumentation": 1.0,
                "recent_antibiotic_exposure": 1.0,
            },
        )
        resistant_groups = ("enteric_gnr_esbl_ampc", "nonfermenter_pseudomonas", "enterococcus_faecalis")
        res_mass_clean = sum(pp_clean[g] for g in resistant_groups)
        res_mass_cath = sum(pp_cath_surg[g] for g in resistant_groups)
        res_mass_abx = sum(pp_plus_abx[g] for g in resistant_groups)
        self.assertAlmostEqual(sum(pp_cath_surg.values()), 1.0, places=9)
        self.assertAlmostEqual(sum(pp_plus_abx.values()), 1.0, places=9)
        self.assertGreater(res_mass_cath, res_mass_clean + 0.08)
        self.assertGreater(res_mass_abx, res_mass_cath + 0.08)

        fit_pp_ctx = post_ctx.fits["obstructive_pyelonephritis"].pathogen_post
        fit_pp_base = post_base.fits["obstructive_pyelonephritis"].pathogen_post
        self.assertGreater(
            sum(fit_pp_ctx[g] for g in resistant_groups),
            sum(fit_pp_base[g] for g in resistant_groups) + 0.08,
        )

        # 2. Zero False Coronation on out-of-deck PMC5658533 (クラウン・デンス症候群・両膝偽痛風 / Crowned dens syndrome & pseudogout)
        cds_case = BLIND_CASES_DIR / "WAVE5B_MIMIC_GERIATRIC_IMMOBILITY_FEVER_PMC5658533.json"
        self.assertTrue(cds_case.exists(), f"Missing out-of-deck mimic case {cds_case}")
        pat_cds = load_patient_from_case_json(cds_case, self.vocab)
        obs_cds_injected = pat_cds.observations + (
            V6Observation("indwelling_urinary_catheter_present", 0.0, 1.0),
            V6Observation("diabetes_mellitus", 0.0, 1.0),
        )
        pat_cds_injected = V6Patient(
            case_id=pat_cds.case_id + "_WITH_CATHETER_DM",
            observations=obs_cds_injected,
            exposures=pat_cds.exposures,
            actions=pat_cds.actions,
            modifiers=derive_host_modifiers_from_context(
                obs_cds_injected, vocab=self.vocab, age_years=pat_cds.age_years
            ),
            now_h=pat_cds.now_h,
            age_years=pat_cds.age_years,
            reported_onset_h=pat_cds.reported_onset_h,
            onset_inquired=pat_cds.onset_inquired,
            exposure_inquired=pat_cds.exposure_inquired,
        )
        post_cds_orig = infer_posterior(self.cards, pat_cds, self.vocab)
        post_cds_inj = infer_posterior(self.cards, pat_cds_injected, self.vocab)
        dec_cds_inj = evaluate_actions_poker(self.cards, pat_cds_injected, post_cds_inj)

        for did in self.cards:
            self.assertAlmostEqual(
                post_cds_inj.fits[did].log_bf_vs_unknown,
                post_cds_orig.fits[did].log_bf_vs_unknown,
                places=9,
            )
        self.assertEqual(post_cds_inj.verdict, "expand_list")
        self.assertGreater(post_cds_inj.full_belief_with_unknown["__unknown__"], 0.90)
        self.assertEqual(dec_cds_inj.status, "abstain_expand_list")

    def test_t5_open_world_organ_channel_symptom_symmetry_on_pmc8776342(self) -> None:
        """T5: On WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342 (ウイルス性肺炎 / Viral pneumonia
        [viral_pneumonia]), R0 door triage (13 respiratory/flu symptoms without vitals/labs/CXR)
        maintains honest P(__unknown__) >= 0.12 and verdict == 'split', while full R1-R5 converges
        cleanly to identified viral_pneumonia.
        """
        assert self.vocab is not None
        viral_case = BLIND_CASES_DIR / "WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342.json"
        self.assertTrue(viral_case.exists(), f"Missing calibration case {viral_case}")

        r0 = run_door_triage_r0(viral_case, cards=self.cards, vocab=self.vocab)
        self.assertEqual(r0.verdict, "split")
        self.assertGreaterEqual(
            r0.p_unknown,
            0.12,
            f"Expected honest open-world P(__unknown__) >= 0.12 at R0 on PMC8776342, got {r0.p_unknown:.4f}",
        )

        ep = run_rolling_horizon_case(
            viral_case,
            self.cards,
            self.vocab,
            true_leaf="viral_pneumonia",
            true_parent="pneumonia",
        )
        fin = ep.rounds[-1]
        self.assertEqual(fin.top_leaf, "viral_pneumonia")
        self.assertEqual(fin.verdict, "identified")
        self.assertTrue(ep.final_leaf_top1_ok)
        self.assertTrue(ep.final_parent_top1_ok)
        self.assertTrue(ep.final_zero_false_coronation)

    def test_t6_temporal_reported_onset_anchor_across_all_driver_modes(self) -> None:
        """T6: build_latent_grid smoothly weights acute (-24h) vs subacute (-240h) reported_onset_h
        particles while preserving a strictly positive covert-prodrome floor across persistent_lesion,
        self_limited, and exposure driver_mode cards.
        """
        assert self.vocab is not None

        mode_exemplars = (
            ("biliary_obstruction", "persistent_lesion", ()),
            ("viral_pneumonia", "self_limited", ()),
            (
                "dili_cholestatic",
                "exposure",
                (V6Exposure("cefadroxil", -360.0, None, "cefadroxil started day -15"),),
            ),
        )

        for did, expected_mode, exps in mode_exemplars:
            card = self.cards[did]
            self.assertEqual(card.driver_mode, expected_mode)

            pat_acute = V6Patient(
                case_id=f"PHASE9_T6_{did}_ACUTE",
                observations=(V6Observation("fever_history", 0.0, 1.0),),
                exposures=exps,
                now_h=0.0,
                reported_onset_h=-24.0,
                onset_inquired=True,
                exposure_inquired=bool(exps),
            )
            pat_subacute = V6Patient(
                case_id=f"PHASE9_T6_{did}_SUBACUTE",
                observations=(V6Observation("fever_history", 0.0, 1.0),),
                exposures=exps,
                now_h=0.0,
                reported_onset_h=-240.0,
                onset_inquired=True,
                exposure_inquired=bool(exps),
            )

            g_ac = build_latent_grid(card, pat_acute)
            g_sb = build_latent_grid(card, pat_subacute)

            # Normalized prior weights with strictly positive covert-prodrome floor
            self.assertAlmostEqual(float(np.sum(g_ac.prior_weights)), 1.0, places=9)
            self.assertAlmostEqual(float(np.sum(g_sb.prior_weights)), 1.0, places=9)
            self.assertGreater(float(np.min(g_ac.prior_weights)), 0.0)
            self.assertGreater(float(np.min(g_sb.prior_weights)), 0.0)

            if card.driver_mode == "exposure":
                st_ac = exps[0].start_h + g_ac.onset_h
                st_sb = exps[0].start_h + g_sb.onset_h
            else:
                st_ac = g_ac.onset_h
                st_sb = g_sb.onset_h

            mean_st_ac = float(np.sum(g_ac.prior_weights * st_ac))
            mean_st_sb = float(np.sum(g_sb.prior_weights * st_sb))
            self.assertLess(
                mean_st_sb,
                mean_st_ac - 24.0,
                f"Expected subacute reported_onset_h=-240h mean onset ({mean_st_sb:.1f}h) earlier than acute -24h ({mean_st_ac:.1f}h) on {did}",
            )

            t_grid_sb, _ = build_adaptive_time_grid(self.cards, pat_subacute)
            self.assertLessEqual(float(t_grid_sb[0]), -252.0)

    def test_t7_ten_card_context_priors_contract_hard_constraints_and_selfcheck(self) -> None:
        """T7: All 10 cards declare all 14 closed context items in context_priors in [0.50, 6.00]
        while preserving them in unaffected; verify_organ_hard_constraints() has 0 violations;
        and run_selfcheck() passes 10/10 with 0/10 false coronations.
        """
        assert self.vocab is not None
        closed_context_ids = {
            iid for iid, it in self.vocab.items.items() if it.category == "context"
        }
        self.assertEqual(len(closed_context_ids), 14)
        self.assertEqual(len(self.cards), 10)

        for did, card in self.cards.items():
            self.assertEqual(
                set(card.context_priors.keys()),
                closed_context_ids,
                f"Card {did} missing or extra context_priors keys",
            )
            for cid, rr in card.context_priors.items():
                self.assertTrue(math.isfinite(rr), f"Non-finite RR on {did}.{cid}")
                self.assertGreaterEqual(rr, 0.50, f"RR < 0.50 on {did}.{cid}: {rr}")
                self.assertLessEqual(rr, 6.00, f"RR > 6.00 on {did}.{cid}: {rr}")
                self.assertEqual(card.context_prior_multiplier(cid), float(rr))
                self.assertIn(
                    cid,
                    card.unaffected,
                    f"Context item {cid} must remain in unaffected on {did} for downstream neutrality",
                )

        violations = verify_organ_hard_constraints()
        self.assertEqual(violations, [], f"Organ faucet U1-U10 violations: {violations}")
        self.assertEqual(run_selfcheck(), 0)


if __name__ == "__main__":
    unittest.main()
