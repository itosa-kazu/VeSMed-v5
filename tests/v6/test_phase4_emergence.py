"""VeSMed V6 Phase-4 longitudinal physics, causal context, and source-control emergence tests (P1-P5).

All medical terms use Japanese + English per AGENTS.md:
- P1: Pre-ultrasound 尿路感染症 / Urinary tract infection (urinary_infection) sepsis
  surfaces 水腎症・尿路閉塞 / Hydronephrosis or urinary obstruction
  (hydronephrosis_urinary_obstruction) in top EVOI; hydronephrosis_urinary_obstruction = 1
  converges to 閉塞性尿路感染症・結石性腎盂腎炎（感染性水腎症） / Obstructive pyelonephritis
  (obstructive_pyelonephritis) and co-recommends <antibiotic> + 尿路閉塞の解除（尿管ステント・腎瘻） /
  Urinary obstruction relief (urinary_obstruction_relief, NOT ERCP・胆道ドレナージ /
  ercp_biliary_drainage); hydronephrosis_urinary_obstruction = 0 converges to
  非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis (acute_pyelonephritis)
  and recommends systemic antibiotic WITHOUT ureteral stenting.
- P2: Time-translation-invariant onset grid allows a patient calm/afebrile on admission
  (t = 0h: 体温 / Body temperature 37.3 degC, CRP / C-reactive protein 10 mg/L,
  乳酸 / Serum lactate 1.5 mmol/L) who ignites in-hospital at t = +18h
  (体温 40.1 degC, CRP 155 mg/L, 乳酸 4.2 mmol/L, 水腎症・尿路閉塞 = 1, 側腹部痛 / Flank pain = 1)
  to be cleanly identified as obstructive_pyelonephritis (__unknown__ < 0.20) rather than
  dumped into expand_list.
- P3: Causal graph separation of category == "context" host attributes
  (妊娠・産褥期 / Pregnancy or postpartum [pregnancy_postpartum] and
  尿道カテーテル留置 / Indwelling urinary catheter [indwelling_urinary_catheter_present])
  incurs 0.0 log-BF penalty against __unknown__ when unaffected and never enters
  residual_items.
- P4: Dual-timescale organ faucet slow states produce:
  (a) transient early エンドトキシン血管内マージネーション白血球減少 / Endotoxemic leukopenia
      (白血球数 / White blood cell count < 4.5 x 10^9/L in 2-10h) followed by
      骨髄動員性白血球増多 / Marrow-mobilized leukocytosis (> 14.0 x 10^9/L by 30-48h);
  (b) sustained post-shock 虚血性急性尿細管壊死 / Ischemic acute tubular necrosis (ATN)
      with クレアチニン / Serum creatinine > 2.2 mg/dL at +72h after complete shock
      resolution, while mild non-shock inflammation keeps serum_creatinine < 1.2 mg/dL.
- P5: Full 10-card synthetic mutual recognition (10/10 leaf top-1, 10/10 parent top-1)
  and 10/10 expand_list / 0/10 false coronation under true-parent deletion.
"""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

from v6.inference import infer_posterior
from v6.physiology import (
    CHANNEL_INDEX,
    CHANNELS,
    compute_organ_trajectories,
    verify_organ_hard_constraints,
)
from v6.poker_decision import (
    evaluate_actions_poker,
    rank_next_tests_poker,
)
from v6.schema import (
    DiseaseCard,
    V6Observation,
    V6Patient,
    load_all_cards,
    load_v6_vocab,
)
from v6.selfcheck import run_selfcheck


CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6Phase4Emergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_p1_obstructive_vs_non_obstructive_pyelonephritis_emergence(self) -> None:
        """P1: Pre-ultrasound 尿路感染症 / Urinary tract infection sepsis orders
        水腎症・尿路閉塞 / Hydronephrosis or urinary obstruction in top EVOI;
        hydronephrosis = 1 -> obstructive_pyelonephritis + <antibiotic> + urinary_obstruction_relief;
        hydronephrosis = 0 -> acute_pyelonephritis + <antibiotic> alone (no stenting, no ERCP).
        """
        assert self.vocab is not None

        # 1. Pre-ultrasound urinary sepsis presentation
        base_obs = (
            V6Observation("body_temperature", 0.0, 39.4),
            V6Observation("white_blood_cell_count", 0.0, 16.5),
            V6Observation("neutrophil_fraction", 0.0, 88.0),
            V6Observation("serum_crp", 0.0, 175.0),
            V6Observation("flank_pain", 0.0, 1.0),
            V6Observation("cva_tenderness", 0.0, 1.0),
            V6Observation("urine_wbc_per_hpf", 0.0, 70.0),
            V6Observation("urine_leukocyte_esterase_positivity", 0.0, 1.0),
            V6Observation("urine_nitrite_positivity", 0.0, 1.0),
        )
        pat_pre_us = V6Patient(
            case_id="P1_URINARY_SEPSIS_PRE_ULTRASOUND",
            observations=base_obs,
            now_h=0.0,
        )
        post_pre = infer_posterior(self.cards, pat_pre_us, self.vocab)
        self.assertEqual(post_pre.parent_verdict, "identified")
        self.assertGreater(post_pre.parent_post["urinary_infection"], 0.85)

        dec_pre = evaluate_actions_poker(self.cards, pat_pre_us, post_pre)
        top_orders = rank_next_tests_poker(
            self.cards, pat_pre_us, post_pre, dec_pre, self.vocab, top_k=5
        )
        ordered_ids = [t.item_id for t in top_orders]
        self.assertIn(
            "hydronephrosis_urinary_obstruction",
            ordered_ids,
            f"Expected 水腎症・尿路閉塞 / hydronephrosis_urinary_obstruction in top EVOI orders, got {ordered_ids}",
        )
        hydro_test = next(t for t in top_orders if t.item_id == "hydronephrosis_urinary_obstruction")
        self.assertGreater(hydro_test.evoi, 0.0)

        # 2. Renal ultrasound reveals 水腎症・尿路閉塞 / Hydronephrosis = 1.0
        pat_obs = V6Patient(
            case_id="P1_OBSTRUCTIVE_PYELONEPHRITIS_POST_US",
            observations=base_obs + (V6Observation("hydronephrosis_urinary_obstruction", 0.0, 1.0),),
            now_h=0.0,
        )
        post_obs = infer_posterior(self.cards, pat_obs, self.vocab)
        self.assertEqual(post_obs.top_hypothesis, "obstructive_pyelonephritis")
        self.assertEqual(post_obs.verdict, "identified")
        self.assertGreater(post_obs.disease_post["obstructive_pyelonephritis"], 0.90)

        dec_obs = evaluate_actions_poker(self.cards, pat_obs, post_obs)
        self.assertEqual(dec_obs.status, "recommend_action")
        assert dec_obs.recommended_strategy is not None
        self.assertIn("urinary_obstruction_relief", dec_obs.recommended_strategy.action_ids)
        self.assertNotIn("ercp_biliary_drainage", dec_obs.recommended_strategy.action_ids)

        self.assertIsNotNone(dec_obs.recommended_regimen)
        assert dec_obs.recommended_regimen is not None
        self.assertEqual(
            dec_obs.recommended_regimen.companion_action_ids,
            ("urinary_obstruction_relief",),
            f"Expected companion urinary_obstruction_relief (NOT ERCP), got {dec_obs.recommended_regimen.regimen_id}",
        )
        self.assertGreaterEqual(len(dec_obs.recommended_regimen.agent_ids), 1)

        # 3. Renal ultrasound excludes 水腎症・尿路閉塞 / Hydronephrosis = 0.0
        pat_nonobs = V6Patient(
            case_id="P1_NON_OBSTRUCTIVE_PYELONEPHRITIS_POST_US",
            observations=base_obs + (V6Observation("hydronephrosis_urinary_obstruction", 0.0, 0.0),),
            now_h=0.0,
        )
        post_nonobs = infer_posterior(self.cards, pat_nonobs, self.vocab)
        self.assertEqual(post_nonobs.top_hypothesis, "acute_pyelonephritis")
        self.assertEqual(post_nonobs.verdict, "identified")
        self.assertGreaterEqual(post_nonobs.disease_post["acute_pyelonephritis"], 0.88)

        dec_nonobs = evaluate_actions_poker(self.cards, pat_nonobs, post_nonobs)
        assert dec_nonobs.recommended_strategy is not None
        self.assertNotIn("urinary_obstruction_relief", dec_nonobs.recommended_strategy.action_ids)
        self.assertNotIn("ercp_biliary_drainage", dec_nonobs.recommended_strategy.action_ids)
        assert dec_nonobs.recommended_regimen is not None
        self.assertEqual(dec_nonobs.recommended_regimen.companion_action_ids, ())

    def test_p2_time_translation_invariant_in_hospital_ignition(self) -> None:
        """P2: Calm/afebrile patient at t = 0h (体温 37.3 degC, CRP 10, 乳酸 1.5)
        who ignites in-hospital at t = +18h (体温 40.1 degC, CRP 155, 乳酸 4.2,
        水腎症・尿路閉塞 = 1, 側腹部痛 = 1) is cleanly identified as
        閉塞性尿路感染症・結石性腎盂腎炎 / Obstructive pyelonephritis (__unknown__ < 0.20).
        """
        assert self.vocab is not None
        pat_inhosp = V6Patient(
            case_id="P2_IN_HOSPITAL_IGNITION_AT_18H",
            observations=(
                V6Observation("body_temperature", 0.0, 37.3),
                V6Observation("serum_crp", 0.0, 10.0),
                V6Observation("serum_lactate", 0.0, 1.5),
                V6Observation("flank_pain", 0.0, 1.0),
                V6Observation("hydronephrosis_urinary_obstruction", 0.0, 1.0),
                V6Observation("body_temperature", 18.0, 40.1),
                V6Observation("serum_crp", 18.0, 155.0),
                V6Observation("serum_lactate", 18.0, 4.2),
                V6Observation("hydronephrosis_urinary_obstruction", 18.0, 1.0),
                V6Observation("flank_pain", 18.0, 1.0),
            ),
            now_h=18.0,
        )
        post = infer_posterior(self.cards, pat_inhosp, self.vocab)
        self.assertNotEqual(post.verdict, "expand_list")
        self.assertEqual(post.verdict, "identified")
        self.assertEqual(post.top_hypothesis, "obstructive_pyelonephritis")
        p_unk = post.primary_Plus_coinfection_belief.get("__unknown__", 0.0)
        self.assertLess(p_unk, 0.20)
        fit_obs = post.fits["obstructive_pyelonephritis"]
        map_onset_h = float(fit_obs.grid.onset_h[fit_obs.map_index])
        self.assertGreaterEqual(map_onset_h, -6.0)

    def test_p3_causal_neutrality_of_context_category_items(self) -> None:
        """P3: Adding category == 'context' host boundary items
        (妊娠・産褥期 / pregnancy_postpartum = 1 and 尿道カテーテル留置 /
        indwelling_urinary_catheter_present = 1) incurs 0.0 penalty vs __unknown__
        on cards where they are unaffected, and neither enters residual_items.
        """
        assert self.vocab is not None
        base_obs = (
            V6Observation("body_temperature", 0.0, 39.3),
            V6Observation("white_blood_cell_count", 0.0, 15.8),
            V6Observation("serum_crp", 0.0, 160.0),
            V6Observation("flank_pain", 0.0, 1.0),
            V6Observation("hydronephrosis_urinary_obstruction", 0.0, 1.0),
            V6Observation("urine_wbc_per_hpf", 0.0, 60.0),
        )
        pat_no_ctx = V6Patient(
            case_id="P3_BASE_NO_CONTEXT",
            observations=base_obs,
            now_h=0.0,
        )
        pat_with_ctx = V6Patient(
            case_id="P3_WITH_PREGNANCY_AND_CATHETER_CONTEXT",
            observations=base_obs
            + (
                V6Observation("pregnancy_postpartum", 0.0, 1.0),
                V6Observation("indwelling_urinary_catheter_present", 0.0, 1.0),
            ),
            now_h=0.0,
        )

        post_no_ctx = infer_posterior(self.cards, pat_no_ctx, self.vocab)
        post_ctx = infer_posterior(self.cards, pat_with_ctx, self.vocab)

        for ctx_item in ("pregnancy_postpartum", "indwelling_urinary_catheter_present"):
            self.assertEqual(self.vocab.items[ctx_item].category, "context")
            for did, card in self.cards.items():
                fit = post_ctx.fits[did]
                self.assertNotIn(
                    ctx_item,
                    fit.residual_items,
                    f"Context item {ctx_item} must never appear in residual_items of {did}",
                )
                if ctx_item in card.unaffected:
                    self.assertAlmostEqual(
                        fit.item_log_bf.get(ctx_item, 0.0),
                        0.0,
                        places=12,
                        msg=f"Expected 0.0 log-BF penalty for unaffected context item {ctx_item} on {did}",
                    )

        # Since both context items are in unaffected across all 10 current cards,
        # posterior beliefs and open-world log-BF must remain invariant.
        self.assertEqual(post_ctx.top_hypothesis, post_no_ctx.top_hypothesis)
        self.assertAlmostEqual(
            post_ctx.primary_Plus_coinfection_belief["__unknown__"],
            post_no_ctx.primary_Plus_coinfection_belief["__unknown__"],
            places=12,
        )

    def test_p4_dual_timescale_organ_physics_biphasic_leukopenia_and_atn(self) -> None:
        """P4: Dual-timescale organ faucet physics:
        1) Hyperacute severe il6_push + direct_shock step causes early transient
           エンドトキシン血管内マージネーション白血球減少 / Endotoxemic leukopenia
           (WBC < 4.5 in 2-10h) followed by 骨髄動員性白血球増多 / Marrow-mobilized
           leukocytosis (WBC > 14.0 by 30-48h);
        2) Severe 12h shock pulse followed by 96h complete shock resolution (u = 0)
           leaves sustained 虚血性急性尿細管壊死 / Post-shock ATN (Cr > 2.2 mg/dL at +72h
           post-shock), while mild non-shock inflammation keeps Cr < 1.2 mg/dL.
        """
        dt_h = 1.0
        idx_il6 = CHANNEL_INDEX["il6_push"]
        idx_shk = CHANNEL_INDEX["direct_shock"]

        # 1. Hyperacute endotoxemic sepsis step (0..60h)
        u_hyper = np.zeros((1, len(CHANNELS), 61), dtype=np.float64)
        u_hyper[0, idx_il6, :] = 1.75
        u_hyper[0, idx_shk, :] = 0.85
        traj_hyper = compute_organ_trajectories(u_hyper, dt_h=dt_h)
        wbc_curve = traj_hyper["white_blood_cell_count"][0]

        early_wbc_nadir = float(np.min(wbc_curve[2:11]))  # 2h..10h
        late_wbc_peak = float(np.max(wbc_curve[30:49]))   # 30h..48h
        self.assertLess(
            early_wbc_nadir,
            4.5,
            f"Expected early endotoxemic WBC nadir < 4.5 x 10^9/L in 2-10h, got {early_wbc_nadir:.3f}",
        )
        self.assertGreater(
            late_wbc_peak,
            14.0,
            f"Expected marrow-mobilized WBC > 14.0 x 10^9/L in 30-48h, got {late_wbc_peak:.3f}",
        )

        # 2. Severe 12h shock pulse followed by 96h of complete shock resolution (u = 0)
        t_steps = 12 + 96 + 1  # 0..108h
        u_shock_pulse = np.zeros((1, len(CHANNELS), t_steps), dtype=np.float64)
        u_shock_pulse[0, idx_il6, :12] = 1.65
        u_shock_pulse[0, idx_shk, :12] = 1.15

        u_mild_nonshock = np.zeros((1, len(CHANNELS), t_steps), dtype=np.float64)
        u_mild_nonshock[0, idx_il6, :48] = 0.65

        traj_atn = compute_organ_trajectories(u_shock_pulse, dt_h=dt_h)
        traj_mild = compute_organ_trajectories(u_mild_nonshock, dt_h=dt_h)

        cr_72h_post_shock = float(traj_atn["serum_creatinine"][0, 12 + 72])
        cr_mild_peak = float(np.max(traj_mild["serum_creatinine"][0]))
        self.assertGreater(
            cr_72h_post_shock,
            2.2,
            f"Expected sustained post-shock ATN serum_creatinine > 2.2 mg/dL at +72h post-shock, got {cr_72h_post_shock:.3f}",
        )
        self.assertLess(
            cr_mild_peak,
            1.2,
            f"Expected mild non-shock inflammation serum_creatinine < 1.2 mg/dL, got {cr_mild_peak:.3f}",
        )

    def test_p5_full_ten_card_selfcheck_and_organ_constraints(self) -> None:
        """P5: Full 10-card synthetic self-check (10/10 leaf top-1, 10/10 parent top-1,
        10/10 expand_list and 0/10 false coronation on parent deletion) + organ faucet
        hard constraints check.
        """
        self.assertEqual(len(self.cards), 10)
        self.assertEqual(verify_organ_hard_constraints(), [])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_selfcheck(CARDS_DIR)
        out = buf.getvalue()
        self.assertEqual(rc, 0, f"run_selfcheck failed:\n{out}")
        self.assertIn("leaf top-1 = 10/10", out)
        self.assertIn("parent top-1 = 10/10", out)
        self.assertIn("expand_list = 10/10", out)
        self.assertIn("false coronation = 0/10", out)


if __name__ == "__main__":
    unittest.main()
