"""VeSMed V6 Phase-2 microbial spectrum pharmacology & regimen emergence tests (M1-M6).

All medical terms use Japanese + English per AGENTS.md:
- M1: 急性胆嚢炎 / Acute cholecystitis (acute_cholecystitis) rejects narrow
  セファゾリン / Cefazolin (cefazolin, coverage < 0.50); biliary-appropriate
  セフメタゾール / Cefmetazole (cefmetazole), タゾバクタム・ピペラシリン /
  Piperacillin-tazobactam (piperacillin_tazobactam), and スルバクタム・アンピシリン /
  Ampicillin-sulbactam (ampicillin_sulbactam) strictly beat cefazolin.
- M2: Severity-driven spectrum escalation from mild Grade I biliary infection
  to severe septic 急性胆管炎 / Acute cholangitis (acute_cholangitis),
  selecting タゾバクタム・ピペラシリン / Piperacillin-tazobactam (or メロペネム /
  Meropenem) paired with ERCP・胆道ドレナージ / ERCP biliary drainage.
- M3: Confirmed 細菌性肺炎（定型肺炎） / Bacterial pneumonia selects SBT/ABPC or
  CTRX (beating CEZ and MEPM); confirmed レジオネラ肺炎 / Legionella pneumonia
  selects AZM or LVFX (pure beta-lactams 0.0 coverage); undifferentiated severe
  肺炎 / Pneumonia fog selects dual typical + atypical coverage.
- M4: 48h セファゾリン / Cefazolin failure in 急性胆嚢炎 / Acute cholecystitis
  drives efficacy posterior < 0.10, Bayes-shifts pathogen_post onto CEZ-resistant
  腸球菌 / Enterococcus + 嫌気性菌 / Bacteroides + ESBL/AmpC, and escalates to
  胆嚢摘出・胆嚢ドレナージ（PTGBD） / Cholecystectomy or gallbladder drainage.
- M5: 48h culture-guided de-escalation on stabilized pan-susceptible Gram-negative
  急性腎盂腎炎 / Acute pyelonephritis selects narrow セファゾリン / Cefazolin
  over CTRX / TAZ-PIPC / MEPM purely from lowest ecological stewardship_harm.
- M6: Full 9-card schema/pathogen contract & synthetic self-check regression gate.
"""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from v6.inference import infer_posterior
from v6.microbiology import ANTIMICROBIAL_AGENTS, compute_regimen_coverage
from v6.poker_decision import (
    evaluate_actions_poker,
    evaluate_antimicrobial_regimens_poker,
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
from v6.selfcheck import run_selfcheck


CARDS_DIR: Path = Path(__file__).resolve().parents[2] / "v6" / "cards"


class TestV6MicrobialSpectrumEmergence(unittest.TestCase):
    vocab = None
    cards: dict[str, DiseaseCard] = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(CARDS_DIR, cls.vocab)

    def test_m1_acute_cholecystitis_rejects_cefazolin(self) -> None:
        """M1: 急性胆嚢炎 / Acute cholecystitis (acute_cholecystitis) rejects
        セファゾリン / Cefazolin (coverage < 0.50); CMZ, TAZ/PIPC, and SBT/ABPC
        all strictly beat CEZ in 72h expected loss.
        """
        assert self.vocab is not None
        chole_card = self.cards["acute_cholecystitis"]
        cez_cov = compute_regimen_coverage(chole_card.pathogen_distribution, ("cefazolin",))
        self.assertLess(cez_cov, 0.50)

        pat_chole = V6Patient(
            case_id="M1_ACUTE_CHOLECYSTITIS_GRADE_I",
            observations=(
                V6Observation("right_upper_quadrant_pain", 0.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 38.2),
                V6Observation("white_blood_cell_count", 0.0, 12.8),
                V6Observation("serum_crp", 0.0, 145.0),
                V6Observation("serum_bilirubin_total", 0.0, 1.2),
                V6Observation("serum_alkaline_phosphatase", 0.0, 185.0),
                V6Observation("serum_alt", 0.0, 24.0),
                V6Observation("serum_ast", 0.0, 22.0),
            ),
            now_h=0.0,
        )
        post = infer_posterior(self.cards, pat_chole, self.vocab)
        self.assertEqual(post.top_hypothesis, "acute_cholecystitis")

        dec = evaluate_actions_poker(self.cards, pat_chole, post)
        self.assertIsNotNone(dec.recommended_regimen)
        assert dec.recommended_regimen is not None
        self.assertNotEqual(dec.recommended_regimen.agent_ids, ("cefazolin",))

        single_regs = {
            r.regimen_id: r
            for r in evaluate_antimicrobial_regimens_poker(
                self.cards, pat_chole, post, include_procedures=False
            )
        }
        for better_biliary_agent in ("cefmetazole", "piperacillin_tazobactam", "ampicillin_sulbactam"):
            self.assertLess(
                single_regs[better_biliary_agent].total_loss_72h,
                single_regs["cefazolin"].total_loss_72h,
                f"Expected {better_biliary_agent} to beat cefazolin on 急性胆嚢炎 / Acute cholecystitis",
            )

    def test_m2_severity_driven_spectrum_escalation_in_biliary_sepsis(self) -> None:
        """M2: Mild Grade I biliary infection selects stewardship-sparing coverage,
        while severe hypotensive 急性胆管炎 / Acute cholangitis (acute_cholangitis)
        escalates to TAZ/PIPC or MEPM paired with ERCP・胆道ドレナージ / ERCP biliary drainage.
        """
        assert self.vocab is not None

        # 1. Mild Grade I biliary infection (no shock, normal BP & lactate)
        pat_mild = V6Patient(
            case_id="M2_MILD_BILIARY",
            observations=(
                V6Observation("right_upper_quadrant_pain", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 37.9),
                V6Observation("systolic_blood_pressure", 0.0, 126.0),
                V6Observation("serum_lactate", 0.0, 1.1),
                V6Observation("white_blood_cell_count", 0.0, 11.2),
                V6Observation("serum_crp", 0.0, 58.0),
                V6Observation("serum_bilirubin_total", 0.0, 2.8),
                V6Observation("serum_alkaline_phosphatase", 0.0, 340.0),
            ),
            now_h=0.0,
        )
        post_mild = infer_posterior(self.cards, pat_mild, self.vocab)
        dec_mild = evaluate_actions_poker(self.cards, pat_mild, post_mild)
        assert dec_mild.recommended_regimen is not None
        mild_agents = dec_mild.recommended_regimen.agent_ids

        # 2. Severe hypotensive/septic 急性胆管炎 / Acute cholangitis
        pat_severe = V6Patient(
            case_id="M2_SEVERE_SEPTIC_CHOLANGITIS",
            observations=(
                V6Observation("right_upper_quadrant_pain", 0.0, 1.0),
                V6Observation("jaundice", 0.0, 1.0),
                V6Observation("biliary_duct_dilation", 0.0, 1.0),
                V6Observation("body_temperature", 0.0, 39.6),
                V6Observation("systolic_blood_pressure", 0.0, 84.0),
                V6Observation("heart_rate", 0.0, 124.0),
                V6Observation("serum_lactate", 0.0, 4.5),
                V6Observation("white_blood_cell_count", 0.0, 19.4),
                V6Observation("serum_crp", 0.0, 225.0),
                V6Observation("serum_procalcitonin", 0.0, 16.0),
                V6Observation("serum_bilirubin_total", 0.0, 6.2),
                V6Observation("serum_alkaline_phosphatase", 0.0, 620.0),
                V6Observation("serum_alt", 0.0, 210.0),
                V6Observation("serum_ast", 0.0, 240.0),
            ),
            now_h=0.0,
        )
        post_severe = infer_posterior(self.cards, pat_severe, self.vocab)
        self.assertEqual(post_severe.top_hypothesis, "acute_cholangitis")
        dec_severe = evaluate_actions_poker(self.cards, pat_severe, post_severe)
        self.assertIsNotNone(dec_severe.recommended_regimen)
        assert dec_severe.recommended_regimen is not None

        self.assertIn(
            dec_severe.recommended_regimen.agent_ids,
            (("piperacillin_tazobactam",), ("meropenem",)),
            f"Expected TAZ/PIPC or MEPM in severe septic cholangitis, got {dec_severe.recommended_regimen.regimen_id}",
        )
        self.assertEqual(
            dec_severe.recommended_regimen.companion_action_ids,
            ("ercp_biliary_drainage",),
        )
        # Confirm spectrum/stewardship escalation relative to mild presentation
        mild_harm = sum(ANTIMICROBIAL_AGENTS[a].stewardship_harm for a in mild_agents)
        severe_harm = sum(ANTIMICROBIAL_AGENTS[a].stewardship_harm for a in dec_severe.recommended_regimen.agent_ids)
        self.assertGreater(severe_harm, mild_harm)

    def test_m3_pneumonia_cap_vs_legionella_vs_undifferentiated_fog(self) -> None:
        """M3: Confirmed typical CAP -> SBT/ABPC or CTRX (beating CEZ and MEPM);
        confirmed Legionella -> AZM or LVFX (all pure beta-lactams 0.0 coverage);
        undifferentiated severe pneumonia fog -> dual typical + atypical combination.
        """
        assert self.vocab is not None

        # A. Confirmed mild/moderate 細菌性肺炎（定型肺炎） / Bacterial pneumonia (Legionella ruled out)
        pat_cap = V6Patient(
            case_id="M3_CONFIRMED_TYPICAL_CAP",
            observations=(
                V6Observation("body_temperature", 0.0, 38.4),
                V6Observation("white_blood_cell_count", 0.0, 13.8),
                V6Observation("serum_crp", 0.0, 105.0),
                V6Observation("serum_procalcitonin", 0.0, 1.5),
                V6Observation("oxygen_saturation", 0.0, 95.5),
                V6Observation("respiratory_rate", 0.0, 19.0),
                V6Observation("cough", 0.0, 1.0),
                V6Observation("purulent_sputum", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("legionella_urinary_antigen", 0.0, 0.0),
            ),
            now_h=0.0,
        )
        post_cap = infer_posterior(self.cards, pat_cap, self.vocab)
        self.assertEqual(post_cap.top_hypothesis, "bacterial_pneumonia")
        dec_cap = evaluate_actions_poker(self.cards, pat_cap, post_cap)
        assert dec_cap.recommended_regimen is not None
        self.assertIn(
            dec_cap.recommended_regimen.agent_ids,
            (("ampicillin_sulbactam",), ("ceftriaxone",)),
        )
        cap_regs = {r.regimen_id: r for r in dec_cap.ranked_regimens}
        best_cap_loss = dec_cap.recommended_regimen.total_loss_72h
        self.assertLess(best_cap_loss, cap_regs["cefazolin"].total_loss_72h)
        self.assertLess(best_cap_loss, cap_regs["meropenem"].total_loss_72h)

        # B. Confirmed レジオネラ肺炎 / Legionella pneumonia
        pat_leg = V6Patient(
            case_id="M3_CONFIRMED_LEGIONELLA",
            observations=(
                V6Observation("body_temperature", 0.0, 39.6),
                V6Observation("white_blood_cell_count", 0.0, 13.8),
                V6Observation("serum_crp", 0.0, 230.0),
                V6Observation("serum_sodium", 0.0, 129.0),
                V6Observation("oxygen_saturation", 0.0, 91.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
                V6Observation("legionella_urinary_antigen", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_leg = infer_posterior(self.cards, pat_leg, self.vocab)
        self.assertEqual(post_leg.top_hypothesis, "legionella_pneumonia")
        dec_leg = evaluate_actions_poker(self.cards, pat_leg, post_leg)
        assert dec_leg.recommended_regimen is not None
        self.assertIn(
            dec_leg.recommended_regimen.agent_ids,
            (("azithromycin",), ("levofloxacin",)),
        )
        leg_regs = {r.regimen_id: r for r in dec_leg.ranked_regimens}
        for bl_id, spec in ANTIMICROBIAL_AGENTS.items():
            if spec.parent_action_id == "start_betalactam_antibiotics":
                self.assertEqual(
                    leg_regs[bl_id].coverage_by_disease["legionella_pneumonia"],
                    0.0,
                    f"Pure beta-lactam {bl_id} must have 0.0 coverage on Legionella",
                )

        # C. Undifferentiated severe pneumonia fog (before Legionella/Pneumococcal rapid antigens)
        pat_fog = V6Patient(
            case_id="M3_SEVERE_PNEUMONIA_FOG",
            observations=(
                V6Observation("body_temperature", 0.0, 39.8),
                V6Observation("white_blood_cell_count", 0.0, 16.5),
                V6Observation("serum_crp", 0.0, 245.0),
                V6Observation("serum_procalcitonin", 0.0, 3.8),
                V6Observation("serum_sodium", 0.0, 131.0),
                V6Observation("oxygen_saturation", 0.0, 88.5),
                V6Observation("respiratory_rate", 0.0, 28.0),
                V6Observation("cough", 0.0, 1.0),
                V6Observation("dyspnea", 0.0, 1.0),
                V6Observation("pulmonary_consolidation", 0.0, 1.0),
            ),
            now_h=0.0,
        )
        post_fog = infer_posterior(self.cards, pat_fog, self.vocab)
        dec_fog = evaluate_actions_poker(self.cards, pat_fog, post_fog)
        assert dec_fog.recommended_regimen is not None
        self.assertEqual(len(dec_fog.recommended_regimen.agent_ids), 2)
        parent_classes = {
            ANTIMICROBIAL_AGENTS[a].parent_action_id for a in dec_fog.recommended_regimen.agent_ids
        }
        self.assertEqual(
            parent_classes,
            {"start_betalactam_antibiotics", "start_atypical_coverage"},
            f"Expected dual typical + atypical regimen in severe pneumonia fog, got {dec_fog.recommended_regimen.regimen_id}",
        )

    def test_m4_48h_cefazolin_failure_bayes_shifts_pathogen_and_escalates(self) -> None:
        """M4: Day-0 急性胆嚢炎 / Acute cholecystitis treated with セファゾリン / Cefazolin
        that worsens at 48h drives CEZ efficacy posterior < 0.10, shifts pathogen_post
        onto CEZ-resistant Enterococcus + Bacteroides + ESBL/AmpC, and escalates to
        胆嚢摘出・胆嚢ドレナージ（PTGBD） + broad coverage.
        """
        assert self.vocab is not None
        chole_card = self.cards["acute_cholecystitis"]
        prior_dist = chole_card.pathogen_distribution
        cez_resistant_groups = (
            "enterococcus_faecalis",
            "oral_biliary_anaerobes",
            "enteric_gnr_esbl_ampc",
        )
        prior_resistant_mass = sum(prior_dist.get(m, 0.0) for m in cez_resistant_groups)

        pat_48h = V6Patient(
            case_id="M4_CHOLECYSTITIS_48H_CEFAZOLIN_FAILURE",
            observations=(
                V6Observation("right_upper_quadrant_pain", 0.0, 1.0),
                V6Observation("right_upper_quadrant_pain", 48.0, 1.0),
                V6Observation("right_upper_quadrant_tenderness", 0.0, 1.0),
                V6Observation("gallbladder_wall_thickening", 0.0, 1.0),
                V6Observation("gallbladder_wall_thickening", 48.0, 1.0),
                V6Observation("white_blood_cell_count", 0.0, 11.4),
                V6Observation("white_blood_cell_count", 48.0, 15.6),
                V6Observation("serum_crp", 0.0, 153.0),
                V6Observation("serum_crp", 48.0, 196.0),
                V6Observation("body_temperature", 48.0, 38.7),
                V6Observation("serum_bilirubin_total", 0.0, 1.5),
                V6Observation("serum_bilirubin_total", 48.0, 0.7),
                V6Observation("serum_alkaline_phosphatase", 0.0, 206.0),
                V6Observation("serum_alkaline_phosphatase", 48.0, 270.0),
                V6Observation("serum_alt", 0.0, 10.0),
                V6Observation("serum_alt", 48.0, 10.0),
                V6Observation("serum_ast", 0.0, 20.0),
                V6Observation("serum_ast", 48.0, 16.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    source_text="treated conservatively with antibiotics (cefazolin sodium 3 g/day)",
                ),
            ),
            now_h=48.0,
        )
        post_48h = infer_posterior(self.cards, pat_48h, self.vocab)
        self.assertEqual(post_48h.top_hypothesis, "acute_cholecystitis")

        fit_chole = post_48h.fits["acute_cholecystitis"]
        p_cez_worked = fit_chole.action_efficacy_post["start_betalactam_antibiotics"]
        self.assertLess(p_cez_worked, 0.10)

        post_resistant_mass = sum(fit_chole.pathogen_post.get(m, 0.0) for m in cez_resistant_groups)
        self.assertGreater(post_resistant_mass, prior_resistant_mass + 0.15)

        dec_48h = evaluate_actions_poker(self.cards, pat_48h, post_48h)
        assert dec_48h.recommended_strategy is not None
        self.assertIn(
            "cholecystectomy_or_gallbladder_drainage",
            dec_48h.recommended_strategy.action_ids,
        )
        assert dec_48h.recommended_regimen is not None
        self.assertIn(
            "cholecystectomy_or_gallbladder_drainage",
            dec_48h.recommended_regimen.companion_action_ids,
        )
        self.assertIn(
            dec_48h.recommended_regimen.agent_ids,
            (("piperacillin_tazobactam",), ("meropenem",), ("cefmetazole",)),
        )

    def test_m5_48h_culture_guided_deescalation_to_cefazolin(self) -> None:
        """M5: Stabilized 急性腎盂腎炎 / Acute pyelonephritis at +48h with matured
        pan-susceptible Gram-negative bacteremia (*E. coli*) de-escalates to narrow
        セファゾリン / Cefazolin (CEZ) over CTRX, TAZ/PIPC, and MEPM.
        """
        assert self.vocab is not None
        pat_pyelo_48h = V6Patient(
            case_id="M5_PYELONEPHRITIS_48H_PAN_SUSCEPTIBLE_ECOLI",
            observations=(
                V6Observation("body_temperature", 0.0, 39.5),
                V6Observation("body_temperature", 48.0, 37.0),
                V6Observation("white_blood_cell_count", 0.0, 16.8),
                V6Observation("white_blood_cell_count", 48.0, 8.4),
                V6Observation("serum_crp", 0.0, 185.0),
                V6Observation("serum_crp", 48.0, 62.0),
                V6Observation("cva_tenderness", 0.0, 1.0),
                V6Observation("urine_wbc_per_hpf", 0.0, 75.0),
                V6Observation("urine_leukocyte_esterase_positivity", 0.0, 1.0),
                V6Observation("urine_nitrite_positivity", 0.0, 1.0),
                V6Observation("urine_culture_positivity", 0.0, 1.0),
                V6Observation("blood_culture_positivity", 0.0, 1.0),
                V6Observation("gram_negative_bacteremia", 0.0, 1.0),
            ),
            actions=(
                V6ActionEvent(
                    "start_betalactam_antibiotics",
                    0.0,
                    source_text="empiric intravenous ceftriaxone 2 g/day",
                ),
            ),
            now_h=48.0,
        )
        post_48h = infer_posterior(self.cards, pat_pyelo_48h, self.vocab)
        self.assertEqual(post_48h.top_hypothesis, "acute_pyelonephritis")

        deesc = recommend_culture_guided_regimen(
            self.cards,
            pat_pyelo_48h,
            post_48h,
            pan_susceptible_isolated=True,
        )
        self.assertIsNotNone(deesc)
        assert deesc is not None
        self.assertEqual(deesc.regimen_id, "cefazolin")

        all_deesc = {
            r.regimen_id: r
            for r in evaluate_antimicrobial_regimens_poker(
                self.cards,
                pat_pyelo_48h,
                post_48h,
                pan_susceptible_confirmed=True,
                include_procedures=False,
            )
        }
        for broader_id in ("ceftriaxone", "piperacillin_tazobactam", "meropenem"):
            self.assertLess(
                all_deesc["cefazolin"].total_loss_72h,
                all_deesc[broader_id].total_loss_72h,
                f"Expected cefazolin to beat {broader_id} after pan-susceptible *E. coli* confirmation",
            )

    def test_m6_full_ten_card_regression_and_selfcheck_gate(self) -> None:
        """M6: All 10 cards validate with valid pathogen_distribution and pass 10/10 selfcheck."""
        bacterial_cards = {
            "acute_cholecystitis",
            "acute_cholangitis",
            "acute_pyelonephritis",
            "obstructive_pyelonephritis",
            "bacterial_pneumonia",
            "legionella_pneumonia",
        }
        non_bacterial_cards = {
            "viral_pneumonia",
            "biliary_obstruction",
            "dili_hepatocellular",
            "dili_cholestatic",
        }
        self.assertEqual(set(self.cards.keys()), bacterial_cards | non_bacterial_cards)
        for did in bacterial_cards:
            self.assertAlmostEqual(sum(self.cards[did].pathogen_distribution.values()), 1.0, places=3)
        for did in non_bacterial_cards:
            self.assertEqual(self.cards[did].pathogen_distribution, {})

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_selfcheck(CARDS_DIR)
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
