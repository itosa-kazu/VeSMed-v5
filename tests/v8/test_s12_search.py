"""12.4 第 1、2、4 条 (lines 1031-1035, 1039-1044) & s12 orchestration up to 12.3:
- mandatory H0 and _unlisted_disease (even when _unlisted_disease has L1 = -inf);
- single-disease refinement order (L1 > -inf descending) and 3-clause simultaneous stopping rule, single_max_refined cap,
  and candidate exhaustion, with per-clause first-met step and numbers;
- failure accounting: coarse all-failed (L1 = -inf) excluded from order and not blocking clause 3;
  failed_physical_boundary excluded from E_max and posterior denominator;
- exact-set posterior compatibility with v8.hypotheses.Search and v8.posterior.{posterior, by_disease};
- discrete weighted quantiles (q05 / q50 / q95, no interpolation, ties in values and weights, first cum >= q) and
  standardized-to-physical (lag_h, xi) conversion + representative node values (H0 omitted);
- 4-item audit report (including max_m r_m(H*) and r_m > audit_high_residual_nats list on a given representative
  trajectory, outputting only observation_id, timestamp and residual);
- end-to-end s12.run stopping at 12.3 without dumping trajectories / state matrices into result.json.

Given numbers and small toy fixtures only; no fabricated patient."""
from __future__ import annotations

import dataclasses
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

import _config
from _model import Model
from v8 import (
    ask,
    disease as D,
    hypotheses,
    laplace_glue,
    observe,
    posterior,
    s12,
    s12_axis as SA,
    s12_base as SB,
    s12_search as S12S,
    s12_single as SS,
)


def _cfg(**overrides):
    base_cfg = _config.config()
    if not overrides:
        return base_cfg
    return dataclasses.replace(base_cfg, inference={**base_cfg.inference, **overrides})


def _outcome(did: str, evidence: float, *, failed: bool = False, traj: SA.NodeTrajectory | None = None):
    return S12S.SingleOutcome(
        disease_id=did,
        evidence=(-math.inf if failed else float(evidence)),
        failed_physical_boundary=bool(failed),
        representative_trajectory=traj,
    )


class TestSingleSearchOrderAndStopping(unittest.TestCase):
    """12.4 第 1、2 条 stopping rule on given (coarse_l1, evidence) sequences."""

    def test_clause1_min_refined_holds_until_reached(self):
        # Clauses 2 (consecutive = 2 < E_max - 15) and 3 (coarse gap > 20) hold early, but single_min_refined = 4 holds it.
        cfg = _cfg(
            single_min_refined=4,
            single_max_refined=10,
            single_stop_consecutive=2,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse = {"d1": 100.0, "d2": 70.0, "d3": 68.0, "d4": 66.0, "d5": 64.0, "d6": 62.0}
        ev_map = {"d1": 50.0, "d2": 20.0, "d3": 19.0, "d4": 18.0, "d5": 17.0, "d6": 16.0}
        called: list[str] = []

        def eval_fn(did: str):
            called.append(did)
            return _outcome(did, ev_map[did])

        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=10.0),
            coarse_l1=coarse,
            eval_single=eval_fn,
            config=cfg,
        )
        self.assertEqual(called, ["d1", "d2", "d3", "d4"])
        self.assertEqual(res.s1_order, ("d1", "d2", "d3", "d4"))
        self.assertEqual(res.stop_detail.stopped_by, S12S.STOP_THREE_CRITERIA)
        self.assertEqual(res.stop_detail.stopped_at_step, 4)
        # Clause 3 met at step 1 (70 < 100 - 20 = 80), Clause 2 met at step 3 (d2, d3 both < 35), Clause 1 met at step 4
        self.assertEqual(
            res.stop_detail.first_met_order,
            (S12S.CLAUSE_COARSE_GAP, S12S.CLAUSE_CONSECUTIVE_GAP, S12S.CLAUSE_MIN_REFINED),
        )
        self.assertEqual(res.stop_detail.clauses[S12S.CLAUSE_COARSE_GAP].first_met_step, 1)
        self.assertEqual(res.stop_detail.clauses[S12S.CLAUSE_CONSECUTIVE_GAP].first_met_step, 3)
        self.assertEqual(res.stop_detail.clauses[S12S.CLAUSE_MIN_REFINED].first_met_step, 4)
        self.assertEqual(res.unrefined_valid, ("d5", "d6"))

    def test_clause2_consecutive_evidence_gap_holds_and_resets_on_high_evidence(self):
        # Clauses 1 (min_refined = 2) and 3 (coarse_gap = 20) already met at step 2; d3 has high evidence resetting streak!
        cfg = _cfg(
            single_min_refined=2,
            single_max_refined=10,
            single_stop_consecutive=3,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse = {"d1": 100.0, "d2": 70.0, "d3": 69.0, "d4": 68.0, "d5": 67.0, "d6": 66.0, "d7": 65.0}
        # H0 = 40.0; d1 = 20 (< 25, streak=1), d2 = 19 (< 25, streak=2), d3 = 30 (>= 25 -> resets streak to 0!),
        # d4 = 24 (< 25, streak=1), d5 = 50 (new E_max=50 -> resets streak to 0!), d6 = 34 (< 35, streak=1) -> need more!
        coarse["d8"] = 64.0
        coarse["d9"] = 63.0
        ev_map = {
            "d1": 20.0,
            "d2": 19.0,
            "d3": 30.0,  # >= 40 - 15 = 25 (boundary equality/above resets streak)
            "d4": 55.0,  # new E_max = 55.0 (threshold becomes 40.0), streak = 0
            "d5": 39.9,  # < 40.0, streak = 1
            "d6": 30.0,  # < 40.0, streak = 2
            "d7": 20.0,  # < 40.0, streak = 3 -> STOP at d7!
            "d8": 10.0,
            "d9": 5.0,
        }
        called: list[str] = []
        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=40.0),
            coarse_l1=coarse,
            eval_single=lambda did: (called.append(did) or _outcome(did, ev_map[did])),
            config=cfg,
        )
        self.assertEqual(called, ["d1", "d2", "d3", "d4", "d5", "d6", "d7"])
        self.assertEqual(res.e_max, 55.0)
        self.assertEqual(res.best_key, ("d4",))
        self.assertEqual(res.stop_detail.stopped_by, S12S.STOP_THREE_CRITERIA)
        self.assertEqual(res.stop_detail.stopped_at_step, 7)
        self.assertEqual(res.stop_detail.clauses[S12S.CLAUSE_CONSECUTIVE_GAP].first_met_step, 7)

    def test_clause3_coarse_gap_holds_until_remaining_drops_strictly_below_gap(self):
        # Clauses 1 (min = 2) and 2 (consecutive = 2) met at step 2, but remaining coarse L1 is within 20 of max_S1(100):
        # At d3 (remaining max = 80.0 == 100.0 - 20.0: NOT strictly <), still continues; after d4 (80.0 enters S1,
        # remaining max = 79.9 < 80.0), stops at step 4!
        cfg = _cfg(
            single_min_refined=2,
            single_max_refined=10,
            single_stop_consecutive=2,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse = {"d1": 100.0, "d2": 95.0, "d3": 85.0, "d4": 80.0, "d5": 79.9, "d6": 50.0}
        ev_map = {"d1": 0.0, "d2": -5.0, "d3": -6.0, "d4": -7.0, "d5": -8.0, "d6": -9.0}
        called: list[str] = []
        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=30.0),
            coarse_l1=coarse,
            eval_single=lambda did: (called.append(did) or _outcome(did, ev_map[did])),
            config=cfg,
        )
        self.assertEqual(called, ["d1", "d2", "d3", "d4"])
        self.assertEqual(res.stop_detail.stopped_by, S12S.STOP_THREE_CRITERIA)
        self.assertEqual(res.stop_detail.clauses[S12S.CLAUSE_COARSE_GAP].first_met_step, 4)

    def test_single_max_refined_cap_and_candidates_exhausted(self):
        # 1) Cap hit at single_max_refined = 3 when coarse_gap never opens
        cfg_cap = _cfg(
            single_min_refined=2,
            single_max_refined=3,
            single_stop_consecutive=2,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse_flat = {"d1": 50.0, "d2": 49.0, "d3": 48.0, "d4": 47.0, "d5": 46.0}
        called_cap: list[str] = []
        res_cap = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=40.0),
            coarse_l1=coarse_flat,
            eval_single=lambda did: (called_cap.append(did) or _outcome(did, 0.0)),
            config=cfg_cap,
        )
        self.assertEqual(called_cap, ["d1", "d2", "d3"])
        self.assertEqual(res_cap.stop_detail.stopped_by, S12S.STOP_MAX_REFINED)
        self.assertIsNone(res_cap.stop_detail.clauses[S12S.CLAUSE_COARSE_GAP].first_met_step)

        # 2) Valid candidates exhausted when only 2 valid diseases exist (< single_min_refined = 5)
        cfg_ex = _cfg(single_min_refined=5, single_max_refined=10)
        called_ex: list[str] = []
        res_ex = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=10.0),
            coarse_l1={"d1": 20.0, "d2": 15.0, "dead_a": -math.inf},
            eval_single=lambda did: (called_ex.append(did) or _outcome(did, 12.0)),
            config=cfg_ex,
        )
        self.assertEqual(called_ex, ["d1", "d2"])
        self.assertEqual(res_ex.stop_detail.stopped_by, S12S.STOP_CANDIDATES_EXHAUSTED)
        self.assertEqual(res_ex.coarse_all_failed, ("dead_a",))

    def test_neg_inf_excluded_and_not_blocking_clause3_while_unlisted_all_failed_still_refined(self):
        cfg = _cfg(
            single_min_refined=3,
            single_max_refined=10,
            single_stop_consecutive=2,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse = {
            "_unlisted_disease": -math.inf,
            "bad_1": -math.inf,
            "bad_2": -math.inf,
            "d1": 80.0,
            "d2": 75.0,
            "d3": 50.0,  # 50 < 80 - 20 = 60, so once d1 & d2 are refined, remaining valid d3 has 50 < 60 (Clause 3 met!)
        }
        ev_map = {"_unlisted_disease": -5.0, "d1": -10.0, "d2": -12.0, "d3": -20.0}
        called: list[str] = []
        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=20.0),
            coarse_l1=coarse,
            eval_single=lambda did: (called.append(did) or _outcome(did, ev_map[did])),
            catchall_ids={"_unlisted_disease"},
            config=cfg,
        )
        # _unlisted_disease is refined first (despite L1 = -inf), enters S1; then d1, d2 (consecutive=2, |S1|=3);
        # bad_1 and bad_2 are -inf (neither refined nor blocking Clause 3), and d3 (50 < 80 - 20) is not needed!
        self.assertEqual(called, ["_unlisted_disease", "d1", "d2"])
        self.assertIn("_unlisted_disease", res.s1_order)
        self.assertNotIn("bad_1", called)
        self.assertNotIn("bad_2", called)
        self.assertEqual(res.coarse_all_failed, ("_unlisted_disease", "bad_1", "bad_2"))
        self.assertEqual(res.stop_detail.stopped_by, S12S.STOP_THREE_CRITERIA)
        self.assertEqual(res.counts["unlisted_coarse_all_failed_refined_count"], 1)
        self.assertTrue(res.search.records[("_unlisted_disease",)].catchall)
        self.assertEqual(res.search.records[("_unlisted_disease",)].level, "full")

    def test_failed_physical_boundary_excluded_from_emax_and_posterior_and_resets_consecutive(self):
        cfg = _cfg(
            single_min_refined=2,
            single_max_refined=10,
            single_stop_consecutive=2,
            single_stop_evidence_gap_nats=15.0,
            single_stop_coarse_gap_nats=20.0,
        )
        coarse = {"d1": 100.0, "d2": 70.0, "d3": 60.0, "d4": 50.0, "d5": 20.0}
        outcomes = {
            "d1": _outcome("d1", -5.0),               # < 20 - 15 = 5 -> streak = 1
            "d2": _outcome("d2", 999.0, failed=True), # failed_physical_boundary -> excluded from E_max, resets streak=0!
            "d3": _outcome("d3", -8.0),               # streak = 1
            "d4": _outcome("d4", -9.0),               # streak = 2, |S1| = 4 >= 2, rem max = 20 < 100 - 20 -> STOP!
            "d5": _outcome("d5", -10.0),
        }
        called: list[str] = []
        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=20.0),
            coarse_l1=coarse,
            eval_single=lambda did: (called.append(did) or outcomes[did]),
            config=cfg,
        )
        self.assertEqual(called, ["d1", "d2", "d3", "d4"])
        self.assertEqual(res.e_max, 20.0)
        self.assertEqual(res.failed_physical_boundary, ("d2",))
        self.assertEqual(res.counts["failed_physical_boundary_count"], 1)
        self.assertEqual(res.counts["failed_physical_boundary_in_s1_count"], 1)
        self.assertEqual(res.counts["failed_physical_boundary_consecutive_reset_count"], 1)

        # Feed res.search directly into v8.posterior.posterior and by_disease
        self.assertIsInstance(res.search, hypotheses.Search)
        post = posterior.posterior(res.search)
        by_dis = posterior.by_disease(post)
        # Only H0, d1, d3, d4 are in exact posterior; d2 (failed_physical_boundary) and d5 (unrefined approx) are NOT!
        self.assertEqual(set(post.probs), {(), ("d1",), ("d3",), ("d4",)})
        self.assertNotIn(("d2",), post.probs)
        self.assertNotIn(("d5",), post.probs)
        self.assertNotIn("d2", by_dis)
        self.assertNotIn("d5", by_dis)
        self.assertIn(("d2",), post.unassessed)
        # float64 logsumexp + exp + 4-term summation rounding is ~5 * eps (~1.11e-15) -> places=14.
        self.assertAlmostEqual(sum(post.probs.values()), 1.0, places=14)

        denom = 20.0 + math.log(1.0 + math.exp(-25.0) + math.exp(-28.0) + math.exp(-29.0))
        self.assertAlmostEqual(post.probs[()], math.exp(20.0 - denom), places=14)
        self.assertAlmostEqual(by_dis["d1"], math.exp(-5.0 - denom), places=14)


class TestQuantilesAndOnsetIntensityReport(unittest.TestCase):
    """12.4 第 4 条 lines 1041-1043: discrete weighted quantiles on given (value, weight) tables and single-disease report."""

    def test_weighted_quantiles_exact_on_given_tables_with_ties_and_boundaries(self):
        # 1) Unsorted input, exact cumulative thresholds (first cum >= q, no interpolation)
        vals = [40.0, 10.0, 30.0, 20.0]
        wts = [1.0, 1.0, 10.0, 8.0]  # sorted by value: (10: 0.05), (20: 0.45), (30: 0.95), (40: 1.00)
        q05, q50, q95 = S12S.weighted_quantiles(vals, wts)
        self.assertEqual((q05, q50, q95), (10.0, 30.0, 30.0))
        self.assertEqual(S12S.weighted_quantile(vals, wts, 0.45), 20.0)
        self.assertEqual(S12S.weighted_quantile(vals, wts, 0.450001), 30.0)
        self.assertEqual(S12S.weighted_quantile(vals, wts, 0.950001), 40.0)

        # 2) IEEE-754 tricky 0.1 + 0.7 == 0.8 boundary on integer weights [1.0, 7.0, 2.0]
        self.assertEqual(S12S.weighted_quantile([100.0, 200.0, 300.0], [1.0, 7.0, 2.0], 0.8), 200.0)

        # 3) Tied weights [0.5, 0.5] at q = 0.50 -> first node >= 0.50 (10.0, NOT 15.0 or 20.0)
        self.assertEqual(S12S.weighted_quantile([20.0, 10.0], [0.5, 0.5], 0.5), 10.0)

        # 4) Tied values [5.0, 5.0, 9.0] with weights [0.3, 0.3, 0.4] -> cum reaches 0.6 at second 5.0
        self.assertEqual(S12S.weighted_quantiles([9.0, 5.0, 5.0], [0.4, 0.3, 0.3]), (5.0, 5.0, 9.0))

        # 5) Zero-weight particles ignored at both extremes
        self.assertEqual(
            S12S.weighted_quantiles([-999.0, 10.0, 20.0, 999.0], [0.0, 0.5, 0.5, 0.0]),
            (10.0, 10.0, 20.0),
        )

    def test_single_onset_lag_and_intensity_from_partition_nodes(self):
        place = observe.Place("(test)", 1, "d")
        dis = D.Disease(
            disease_id="toy_d",
            name_ja="病",
            name_en="Disease",
            place=place,
            intercept=-2.0,
            terms=(),
            lag=D.Lag(median_h=10.0, log_sd=0.5),
            intensity=D.Intensity(family="normal", mean=1.0, sd=2.0, df=None),
            on_onset=(),
            fluxes=(),
            catchall=False,
        )
        # 3 valid nodes + 1 invalid node:
        # Node 0: u = -1.0 -> lag = 10 * exp(-0.5), xi = 1 + 2*(+1.0) = 3.0; area=1.0, ln_pi_marg=0.0 -> w = 1
        # Node 1 (rep): u = 0.0 -> lag = 10.0, xi = 1 + 2*(0.0) = 1.0; area=2.0, ln_pi_marg=math.log(4.0) -> w = 8
        # Node 2: u = +2.0 -> lag = 10 * exp(1.0), xi = 1 + 2*(-2.0) = -3.0; area=1.0, ln_pi_marg=0.0 -> w = 1
        # Total weight = 10 -> p = [0.1, 0.8, 0.1].
        # For lag ascending: [10 e^-0.5 (0.1), 10.0 (0.9), 10 e^1 (1.0)] -> q05 = 10 e^-0.5, q50 = 10.0, q95 = 10 e^1
        # For xi ascending: [-3.0 (0.1), 1.0 (0.9), 3.0 (1.0)] -> q05 = -3.0, q50 = 1.0, q95 = 3.0
        n0 = SS.PartitionNode(0, -1.0, 1.0, -1.5, -0.5, 0.5, 1.5, 1.0, 2, "sub_level2", True, "ok", None, 0.0, 0.0, 0.0, False, False)
        n1 = SS.PartitionNode(1, 0.0, 0.0, -0.5, 0.5, -0.5, 0.5, 2.0, 3, "zoom_level3", True, "ok", None, 0.0, 0.0, math.log(4.0), True, True)
        n2 = SS.PartitionNode(2, 2.0, -2.0, 1.5, 2.5, -2.5, -1.5, 1.0, 1, "coarse_retained", True, "ok", None, 0.0, 0.0, 0.0, False, False)
        n_bad = SS.PartitionNode(3, -3.0, -3.0, -3.5, -2.5, -3.5, -2.5, 5.0, 2, "sub_level2", False, "trial_invalid", "STATE_OUT_OF_DOMAIN", -math.inf, -math.inf, -math.inf, False, False)

        sr = SS.SingleResult(
            disease_id="toy_d",
            evidence=math.log(10.0),
            e2_diagnostic=math.log(10.0),
            failed_physical_boundary=False,
            delta_bar=0.0,
            nodes=(n0, n1, n2, n_bad),
            covered_level1_area=9.0,
            partition_area=9.0,
            reference_node_index=1,
            reference_node=n1,
            active_axes=None,
            r_indices=(1,),
            r_ok_indices=(1,),
            r_diagnostics=(),
            representative_node_index=1,
            representative_node=n1,
            representative_z_star=np.zeros(0),
            representative_trajectory=None,
            tail_cells=(),
            counts={},
        )
        est = S12S.report_single_onset_intensity(dis, sr)
        self.assertEqual(est.valid_nodes, 3)
        self.assertAlmostEqual(est.lag_q05_h, 10.0 * math.exp(-0.5), places=14)
        self.assertAlmostEqual(est.lag_q50_h, 10.0, places=14)
        self.assertAlmostEqual(est.lag_q95_h, 10.0 * math.exp(1.0), places=14)
        self.assertAlmostEqual(est.lag_representative_h, 10.0, places=14)
        self.assertEqual((est.xi_q05, est.xi_q50, est.xi_q95, est.xi_representative), (-3.0, 1.0, 3.0, 1.0))


class TestAuditAndEndToEndS12(unittest.TestCase):
    """12.4 第 4 条 line 1044 4-item audit on given representative trajectory, and end-to-end s12.run stopping at 12.3."""

    def test_audit_item3_on_given_representative_trajectory_and_four_audit_items(self):
        m = Model().cell("d.x", scale="signed", category="balance", mean=0.0)
        m.files["observations/01_obs.yaml"] = """\
module_id: obs_a
observations:
  - observation_id: marker_a
    name_ja: A
    name_en: Marker A
    kind: continuous
    reads: d.x
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}
    delay_h: 1.0
  - observation_id: marker_b
    name_ja: B
    name_en: Marker B
    kind: continuous
    reads: d.x
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}
    delay_h: 0.0
"""
        loaded = m.load_all()
        self.assertEqual(loaded.problems, [])
        os_ = observe.check_observations(loaded.loaded.tree, loaded.loaded.schema, loaded.loaded.fluxes)
        self.assertEqual(os_.problems, [])
        c = loaded.compiled

        # Three findings:
        # m=0: marker_a at t_obs = 1.0 (delay 1.0 -> t_m = 0.0), y = 3.0; on H* state d.x(0.0) = 0.0 -> r = 4.5 (> 3.0)
        # m=1: marker_b at t_obs = 0.0 (t_m = 0.0), y = 2.0; on H* state d.x(0.0) = 0.0 -> r = 2.0 (<= 3.0)
        # m=2: marker_b at t_obs = 4.0 (t_m = 4.0), y = -2.6; on H* state d.x(4.0) = 0.2 -> r = 0.5 * 2.8^2 = 3.92 (> 3.0)
        readings = [
            (os_.entries["marker_a"], 1.0, 3.0, None),
            (os_.entries["marker_b"], 0.0, 2.0, None),
            (os_.entries["marker_b"], 4.0, -2.6, None),
        ]
        cfg = _cfg(
            single_min_refined=1,
            single_max_refined=5,
            single_stop_consecutive=1,
            single_stop_evidence_gap_nats=10.0,
            single_stop_coarse_gap_nats=10.0,
            audit_high_residual_nats=3.0,
            surprise_eps=0.0,
        )
        findings = laplace_glue.Findings(
            c,
            readings,
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=cfg,
            at_t0=(np.zeros(c.n, dtype=float), np.ones(c.n, dtype=bool)),
        )

        # H0 trajectory has huge residual (d.x = -10.0), while optimal single disease d_win has given rep trajectory:
        traj_h0 = SA.NodeTrajectory(0.0, 4.0, np.array([0.0, 4.0]), np.array([[-10.0], [-10.0]]), np.ones((2, 1), dtype=bool))
        traj_win = SA.NodeTrajectory(0.0, 4.0, np.array([0.0, 4.0]), np.array([[0.0], [0.2]]), np.ones((2, 1), dtype=bool))
        coarse = {"d_win": 40.0, "d_lose": 35.0, "d_left": 12.0, "d_dead": -math.inf}
        outcomes = {
            "d_win": _outcome("d_win", 25.0, traj=traj_win),
            "d_lose": _outcome("d_lose", 5.0, traj=traj_h0),
            "d_left": _outcome("d_left", 0.0, traj=traj_h0),
        }
        res = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=10.0, trajectory=traj_h0),
            coarse_l1=coarse,
            eval_single=lambda did: outcomes[did],
            config=cfg,
            findings=findings,
        )
        self.assertEqual(res.best_key, ("d_win",))
        aud = res.audit.to_dict()

        # Audit (1)
        a1 = aud["item1_refinement_and_stop"]
        self.assertEqual(a1["single_refined_count"], 2)
        self.assertEqual(a1["dual_refined_count"], 0)
        self.assertIn(S12S.DUAL_NOT_BUILT, a1["dual_stop_reason"])

        # Audit (2)
        a2 = aud["item2_coarse_gap"]
        self.assertAlmostEqual(a2["single_max_refined_coarse"], 40.0, places=14)
        self.assertAlmostEqual(a2["single_max_unrefined_coarse"], 12.0, places=14)
        self.assertAlmostEqual(a2["single_unrefined_minus_refined"], -28.0, places=14)
        self.assertAlmostEqual(a2["single_refined_minus_unrefined"], 28.0, places=14)
        self.assertEqual(a2["single_coarse_all_failed"], ["d_dead"])
        self.assertEqual(a2["dual"]["status"], S12S.DUAL_NOT_BUILT)

        # Audit (3): evaluated on d_win's representative trajectory, NOT H0's!
        a3 = aud["item3_best_trajectory_residuals"]
        self.assertEqual(a3["best_hypothesis"], "d_win")
        self.assertAlmostEqual(a3["max_residual_nats"], 4.5, places=14)
        self.assertEqual(len(a3["high_residuals"]), 2)
        for entry in a3["high_residuals"]:
            self.assertEqual(set(entry.keys()), {"observation_id", "t_h", "residual_nats"})
        self.assertEqual(a3["high_residuals"][0]["observation_id"], "marker_a")
        self.assertEqual(a3["high_residuals"][0]["t_h"], 0.0)   # t_m = t_obs(1.0) - delay_h(1.0) = 0.0
        self.assertAlmostEqual(a3["high_residuals"][0]["residual_nats"], 4.5, places=14)
        self.assertEqual(a3["high_residuals"][1]["observation_id"], "marker_b")
        self.assertEqual(a3["high_residuals"][1]["t_h"], 4.0)
        self.assertAlmostEqual(a3["high_residuals"][1]["residual_nats"], 3.92, places=14)

        # Audit (4)
        a4 = aud["item4_dual_is"]
        self.assertEqual(a4["status"], S12S.DUAL_NOT_BUILT)
        self.assertEqual(a4["pairs"], [])

    def test_empty_disease_list_and_none_audit_fields_serialize_to_json_null(self):
        cfg = _cfg()
        # 1) Empty disease list (coarse_l1={}) + findings=None: unrefined_minus_refined, refined_minus_unrefined,
        #    max_residual_nats, and posterior.catchall are all None -> to_dict / summary_* must not crash and write null.
        res_empty = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=-2.5),
            coarse_l1={},
            eval_single=lambda d: _outcome(d, 0.0),
            config=cfg,
        )
        self.assertIsNone(res_empty.audit.single_unrefined_minus_refined)
        self.assertIsNone(res_empty.audit.single_refined_minus_unrefined)
        self.assertIsNone(res_empty.audit.max_residual_nats)
        self.assertIsNone(res_empty.posterior.catchall)

        aud_empty = json.loads(json.dumps(res_empty.audit.to_dict(), allow_nan=False))
        self.assertIsNone(aud_empty["item2_coarse_gap"]["single_max_refined_coarse"])
        self.assertIsNone(aud_empty["item2_coarse_gap"]["single_max_unrefined_coarse"])
        self.assertIsNone(aud_empty["item2_coarse_gap"]["single_unrefined_minus_refined"])
        self.assertIsNone(aud_empty["item2_coarse_gap"]["single_refined_minus_unrefined"])
        self.assertIsNone(aud_empty["item3_best_trajectory_residuals"]["max_residual_nats"])

        post_empty = json.loads(json.dumps(res_empty.summary_posterior(), allow_nan=False))
        self.assertIsNone(post_empty["catchall"])
        ss_empty = json.loads(json.dumps(res_empty.summary_single_search(), allow_nan=False))
        self.assertEqual(ss_empty["refined_count"], 0)
        h0_empty = json.loads(json.dumps(S12S.summarize_h0(res_empty.h0, elapsed_s=None), allow_nan=False))
        self.assertIsNone(h0_empty["elapsed_s"])

        # 2) All diseases refined (zero unrefined diseases): single_unrefined_minus_refined serializes to JSON null
        res_all_ref = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=-4.0),
            coarse_l1={"d_only": -3.0},
            eval_single=lambda d: _outcome(d, -2.0),
            config=cfg,
        )
        self.assertEqual(res_all_ref.unrefined_valid, ())
        aud_all_ref = json.loads(json.dumps(res_all_ref.audit.to_dict(), allow_nan=False))
        self.assertIsNone(aud_all_ref["item2_coarse_gap"]["single_max_unrefined_coarse"])
        self.assertIsNone(aud_all_ref["item2_coarse_gap"]["single_unrefined_minus_refined"])
        self.assertIsNone(aud_all_ref["item2_coarse_gap"]["single_refined_minus_unrefined"])
        self.assertIsNone(aud_all_ref["item3_best_trajectory_residuals"]["max_residual_nats"])
        sr_sum = json.loads(
            json.dumps(S12S.summarize_single(res_all_ref.single_results["d_only"], -3.0, elapsed_s=None), allow_nan=False)
        )
        self.assertIsNone(sr_sum["elapsed_s"])

        # 3) End-to-end CLI s12 on an empty diseases/ directory writes result.json with null coarse-gap fields
        from test_ask import case_file, toy_root

        with tempfile.TemporaryDirectory() as tmp:
            root = toy_root(tmp)
            for d_yaml in (root / "diseases").glob("*.yaml"):
                d_yaml.unlink()
            out = Path(tmp) / "out_empty_diseases"
            rc = ask.main([str(case_file(tmp)), str(root), "--out", str(out), "--search", "s12"])
            res_cli = json.loads((out / "result.json").read_text(encoding="utf-8"))

        self.assertNotIn("crash", res_cli, res_cli.get("traceback"))
        self.assertEqual(rc, s12.EXIT_NOT_BUILT)
        a2_cli = res_cli["s12"]["audit"]["item2_coarse_gap"]
        self.assertIsNone(a2_cli["single_unrefined_minus_refined"])
        self.assertIsNone(a2_cli["single_refined_minus_unrefined"])

    def test_s12_end_to_end_with_unlisted_stops_at_12_3_without_trajectories_in_json(self):
        from test_ask import case_file, toy_root

        with tempfile.TemporaryDirectory() as tmp:
            root = toy_root(tmp)
            # Add _unlisted_disease to verify catchall & onset/intensity reporting in full s12 pipeline
            (root / "diseases" / "_unlisted_disease.yaml").write_text(
                "disease_id: _unlisted_disease\n"
                "name_ja: 未収載病因\n"
                "name_en: Unlisted disease\n"
                "is_unlisted_catchall: true\n"
                "propensity: {form: log_hazard_per_year, intercept: -3.5}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 12.0, log_sd: 0.6}\n"
                "intensity: {distribution: student_t, mean: 0.0, sd: 0.8, df: 4.0}\n",
                encoding="utf-8",
            )
            out = Path(tmp) / "out"
            rc = ask.main([str(case_file(tmp)), str(root), "--out", str(out), "--search", "s12"])
            raw_text = (out / "result.json").read_text(encoding="utf-8")
            res = json.loads(raw_text)

        self.assertNotIn("crash", res, res.get("traceback"))
        self.assertEqual(rc, s12.EXIT_NOT_BUILT)
        s = res["s12"]
        self.assertEqual(s["stopped_at"], "12.3")
        self.assertEqual(s["exit_code"], s12.EXIT_NOT_BUILT)
        self.assertIn("layer1", s)
        self.assertIn("h0", s)
        self.assertIn("single_search", s)
        self.assertIn("posterior", s)
        self.assertIn("onset_and_intensity", s)
        self.assertIn("audit", s)

        # Posterior sums to 1 over H0, _unlisted_disease, toy_a, toy_b; catchall reported; H0 omitted from onset report
        ranked = dict(s["posterior"]["ranked"])
        self.assertEqual(set(ranked), {"()", "_unlisted_disease", "toy_a", "toy_b"})
        self.assertAlmostEqual(sum(ranked.values()), 1.0, places=12)
        self.assertAlmostEqual(s["posterior"]["catchall"], ranked["_unlisted_disease"], places=15)
        self.assertEqual(set(s["onset_and_intensity"]), {"_unlisted_disease", "toy_a", "toy_b"})
        self.assertNotIn("()", s["onset_and_intensity"])

        # No full trajectory or state matrix dumped in h0 or single_search; t6q timing & node diagnostics present
        self.assertNotIn("trajectory", s["h0"])
        self.assertNotIn("H_ax", s["h0"])
        self.assertIsInstance(s["h0"]["elapsed_s"], float)
        self.assertGreaterEqual(s["h0"]["elapsed_s"], 0.0)
        for diag_key in (
            "phase1_steps",
            "phase2_steps",
            "stop_stage",
            "switch_round",
            "max_step_norm",
            "pos_obs_zero_curv_count",
        ):
            self.assertIn(diag_key, s["h0"])
        self.assertEqual(s["h0"]["phase1_steps"] + s["h0"]["phase2_steps"], s["h0"]["counts"]["gn_steps"])
        for did_entry in s["single_search"]["diseases"].values():
            self.assertNotIn("representative_trajectory", did_entry)
            self.assertTrue(did_entry["nodes"])
            self.assertIn("counts", did_entry)
            self.assertIsInstance(did_entry["elapsed_s"], float)
            self.assertGreaterEqual(did_entry["elapsed_s"], 0.0)
            self.assertIn("r_ok_nl_minus_lin_min", did_entry["counts"])
            self.assertIn("r_ok_nl_minus_lin_max", did_entry["counts"])
            for r_diag in did_entry["r_diagnostics"]:
                for diag_key in (
                    "phase1_steps",
                    "phase2_steps",
                    "stop_stage",
                    "switch_round",
                    "max_step_norm",
                    "pos_obs_zero_curv_count",
                ):
                    self.assertIn(diag_key, r_diag)

    def test_missing_or_invalid_inference_config_keys_raise(self):
        cfg = _config.config()
        for key in (
            "single_min_refined",
            "single_max_refined",
            "single_stop_consecutive",
            "single_stop_evidence_gap_nats",
            "single_stop_coarse_gap_nats",
            "audit_high_residual_nats",
        ):
            bad_missing = dataclasses.replace(cfg, inference={k: v for k, v in cfg.inference.items() if k != key})
            with self.assertRaises(KeyError):
                S12S.run_single_search(
                    h0=S12S.H0Outcome(valid=True, evidence=0.0),
                    coarse_l1={},
                    eval_single=lambda d: _outcome(d, 0.0),
                    config=bad_missing,
                )


if __name__ == "__main__":
    unittest.main()
