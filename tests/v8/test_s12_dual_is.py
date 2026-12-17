"""12.2 第 4 条 (lines 976-987), 12.2 第 5 条场景 D (line 991), 12.4 第 4 条 (lines 1034-1039) & 12.4 第 5 条 LOO 款
(lines 1048-1049): dual-disease 4D fixed-budget deterministic Halton importance quadrature (s12_dual_is).

Pure given numbers and known-integral 4D integrands via callbacks; no patient is fabricated and no ODE is run."""
from __future__ import annotations

import json
import math
import unittest
from typing import Any

import numpy as np
from scipy import integrate as sp_integrate, special, stats

import _config
from v8 import model_config, s12_dual_is as SD


def set_cfg(text: str, **overrides: Any) -> str:
    out = text
    for k, v in overrides.items():
        lines = out.splitlines()
        replaced = False
        for idx, ln in enumerate(lines):
            stripped = ln.lstrip()
            if stripped.startswith(f"{k}:"):
                indent = ln[: len(ln) - len(stripped)]
                lines[idx] = f"{indent}{k}: {v}"
                replaced = True
                break
        assert replaced, f"missing key {k}"
        out = "\n".join(lines) + "\n"
    return out


def make_cfg(**overrides: Any) -> model_config.Config:
    return _config.config(set_cfg(_config.CONFIG_YAML, **overrides) if overrides else _config.CONFIG_YAML)


class DualISConfigAndPrimitivesTests(unittest.TestCase):
    """Config reading (约定 0.1), 1-based 4D Halton, truncated normal, N_prior, and proposal construction."""

    def test_config_strict_reading_without_defaults(self) -> None:
        base_cfg = make_cfg()
        required_keys = (
            "dual_is_samples",
            "dual_prop_prior_mix",
            "dual_prop_scale",
            "dual_prop_min_sd",
            "dual_path_b_prop_sd",
            "ax_refine_mass_cover",
            "ax_refine_max_nodes",
            "dual_is_min_ess",
            "dual_is_adapt_gap_nats",
        )
        d1 = SD.DiseasePriorSpec("d_a", u_max=1.5, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d_b", u_max=1.2, intensity_family="normal")
        spec_b = SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0))

        for missing in required_keys:
            inf_copy = dict(base_cfg.inference)
            del inf_copy[missing]
            broken = model_config.Config(dict(base_cfg.model), inf_copy, base_cfg.file, dict(base_cfg.lines))
            cbs = SD.DualCallbacks(
                eval_pi0=lambda xs, obs: [-10.0] * len(xs),
                select_active=lambda idx, x, obs: (),
                eval_linear=lambda idxs, xs, act, obs: [-10.0] * len(idxs),
                upgrade_nodes=lambda r_idxs, xs, act, obs: [
                    SD.UpgradeEval(True, -10.0, 0.0, 0.0, np.zeros(0, dtype=float)) for _ in r_idxs
                ],
            )
            with self.assertRaises(KeyError, msg=f"missing {missing} must raise KeyError"):
                SD.evaluate_dual(d1, d2, spec_b, cbs, broken, e_max=-5.0)

        bad_overrides = [
            ("dual_is_samples", True),
            ("dual_is_samples", 64.0),
            ("dual_is_samples", 0),
            ("dual_prop_prior_mix", 0.0),
            ("dual_prop_prior_mix", 1.0),
            ("dual_prop_scale", 0.0),
            ("dual_prop_min_sd", -0.1),
            ("dual_path_b_prop_sd", 0.0),
            ("ax_refine_mass_cover", 0.0),
            ("ax_refine_mass_cover", 1.1),
            ("ax_refine_max_nodes", 0),
            ("dual_is_min_ess", 0.0),
            ("dual_is_adapt_gap_nats", 0.0),
        ]
        for key, bad_val in bad_overrides:
            inf_copy = dict(base_cfg.inference)
            inf_copy[key] = bad_val
            broken = model_config.Config(dict(base_cfg.model), inf_copy, base_cfg.file, dict(base_cfg.lines))
            with self.assertRaises(ValueError, msg=f"bad {key}={bad_val!r} must raise ValueError"):
                SD.build_proposal(d1, d2, spec_b, broken)

    def test_halton_first_terms_against_hand_values(self) -> None:
        # 12.2 第 4 条 line 983: 1-based deterministic Halton sequence in prime bases [2, 3, 5, 7].
        self.assertEqual(SD.HALTON_PRIMES, (2, 3, 5, 7))
        hand = np.array(
            [
                [1.0 / 2.0, 1.0 / 3.0, 1.0 / 5.0, 1.0 / 7.0],      # j = 1
                [1.0 / 4.0, 2.0 / 3.0, 2.0 / 5.0, 2.0 / 7.0],      # j = 2
                [3.0 / 4.0, 1.0 / 9.0, 3.0 / 5.0, 3.0 / 7.0],      # j = 3
                [1.0 / 8.0, 4.0 / 9.0, 4.0 / 5.0, 4.0 / 7.0],      # j = 4
                [5.0 / 8.0, 7.0 / 9.0, 1.0 / 25.0, 5.0 / 7.0],     # j = 5
                [3.0 / 8.0, 2.0 / 9.0, 6.0 / 25.0, 6.0 / 7.0],     # j = 6
                [7.0 / 8.0, 5.0 / 9.0, 11.0 / 25.0, 1.0 / 49.0],   # j = 7
            ],
            dtype=float,
        )
        got = SD.halton_4d(7)
        self.assertEqual(got.shape, (7, 4))
        np.testing.assert_array_equal(got, hand)
        # Repeat call is 100% deterministic with zero state or RNG drift.
        np.testing.assert_array_equal(SD.halton_4d(7), got)
        self.assertEqual(SD.halton_4d(0).shape, (0, 4))
        with self.assertRaises(ValueError):
            SD.radical_inverse(0, 2)

    def test_truncated_normal_normalization_and_inverse_cdf(self) -> None:
        # At mu = 0.4, sigma = 0.75, u_max = 0.4: Phi((u_max - mu)/sigma) = Phi(0) = 0.5 exact.
        lp_at_cap = SD.trunc_norm_logpdf(0.4, mu=0.4, sigma=0.75, u_max=0.4)
        want_lp = -0.5 * math.log(2.0 * math.pi) - math.log(0.75) - math.log(0.5)
        self.assertAlmostEqual(lp_at_cap, want_lp, places=15)
        self.assertEqual(SD.trunc_norm_logpdf(0.4000001, mu=0.4, sigma=0.75, u_max=0.4), -math.inf)

        # At mu = 0, sigma = 1, u_max = 0, q = 0.5: F^-1(0.5) = Phi^-1(0.5 * Phi(0)) = Phi^-1(0.25).
        self.assertAlmostEqual(
            float(SD.trunc_norm_ppf(0.5, mu=0.0, sigma=1.0, u_max=0.0)),
            float(special.ndtri(0.25)),
            places=15,
        )

        cases = [
            (0.0, 1.0, 1.3),
            (0.8, 1.25, -0.2),
            (-0.6, 0.35, 2.5),
            (5.0, 0.5, -10.0),  # z_b = -30 deep in left tail
        ]
        qs = [0.005, 0.05, 0.25, 0.5, 0.75, 0.95, 0.995]
        for mu, sigma, u_max in cases:
            # Numerical integration on (-inf, u_max] equals 1.
            lo = min(mu - 12.0 * sigma, u_max - 12.0 * sigma)
            mass, _ = sp_integrate.quad(
                lambda x: math.exp(SD.trunc_norm_logpdf(x, mu=mu, sigma=sigma, u_max=u_max)),
                lo,
                u_max,
                epsabs=1e-13,
                epsrel=1e-13,
            )
            self.assertAlmostEqual(mass, 1.0, places=11)
            for q in qs:
                x_q = float(SD.trunc_norm_ppf(q, mu=mu, sigma=sigma, u_max=u_max))
                self.assertLessEqual(x_q, u_max)
                cdf_back = SD.trunc_norm_cdf(x_q, mu=mu, sigma=sigma, u_max=u_max)
                self.assertAlmostEqual(cdf_back, q, places=11)

        # PriorProposal with normal + student_t (df = 4.5) matches exact analytical marginals and Halton inverse CDF.
        d1 = SD.DiseasePriorSpec("d1", u_max=0.6, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=-0.3, intensity_family="student_t", intensity_df=4.5)
        qp = SD.PriorProposal(d1, d2)
        pt = (0.2, -0.7, -0.5, 1.4)
        want_prior_lp = (
            float(stats.norm.logpdf(pt[0]) - special.log_ndtr(0.6))
            + float(stats.norm.logpdf(pt[1]))
            + float(stats.norm.logpdf(pt[2]) - special.log_ndtr(-0.3))
            + float(stats.t.logpdf(pt[3], df=4.5))
        )
        self.assertAlmostEqual(qp.logpdf(pt), want_prior_lp, places=14)
        self.assertEqual(qp.logpdf((0.61, 0.0, -0.5, 0.0)), -math.inf)
        self.assertEqual(qp.logpdf((0.2, 0.0, -0.29, 0.0)), -math.inf)

        pts_p = qp.sample_halton(3)
        h3 = SD.halton_4d(3)
        self.assertAlmostEqual(pts_p[0, 3], float(stats.t.ppf(h3[0, 3], df=4.5)), places=14)
        self.assertTrue(np.all(pts_p[:, 0] <= 0.6))
        self.assertTrue(np.all(pts_p[:, 2] <= -0.3))

    def test_n_prior_round_and_max_one(self) -> None:
        # Default 64 * 0.15 = 9.6 -> round = 10
        self.assertEqual(SD.prior_sample_count(64, 0.15), 10)
        # Floor at 1 when round(p * N) == 0: 4 * 0.05 = 0.2 -> round = 0 -> max(1, 0) = 1
        self.assertEqual(SD.prior_sample_count(4, 0.05), 1)
        self.assertEqual(SD.prior_sample_count(1, 0.15), 1)
        # Python round-half-to-even checks: 10 * 0.15 = 1.5 -> 2; 10 * 0.25 = 2.5 -> 2; 10 * 0.35 = 3.5 -> 4
        self.assertEqual(SD.prior_sample_count(10, 0.15), 2)
        self.assertEqual(SD.prior_sample_count(10, 0.25), 2)
        self.assertEqual(SD.prior_sample_count(10, 0.35), 4)

    def test_path_a_path_b_and_same_disease_symmetrization(self) -> None:
        cfg = make_cfg()  # scale = 1.25, min_sd = 0.35, path_b_sd = 0.75
        d1 = SD.DiseasePriorSpec("d_a", u_max=1.4, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d_b", u_max=0.9, intensity_family="normal")

        # Path A: scale by 1.25 and floor at 0.35 inside s12_dual_is
        spec_a = SD.PathALocalSpec(mean=(0.1, -0.2, 0.3, -0.4), raw_sd=(0.0, 0.20, 0.28, 0.80))
        q_loc_a = SD.build_local_proposal(d1, d2, spec_a, cfg)
        self.assertFalse(q_loc_a.symmetrized)
        self.assertEqual(q_loc_a.mean, (0.1, -0.2, 0.3, -0.4))
        self.assertAlmostEqual(q_loc_a.sd[0], 0.35, places=15)
        self.assertAlmostEqual(q_loc_a.sd[1], 0.35, places=15)
        self.assertAlmostEqual(q_loc_a.sd[2], 0.35, places=15)
        self.assertAlmostEqual(q_loc_a.sd[3], 1.00, places=15)

        # Path B: center + dual_path_b_prop_sd (0.75) on all 4 dims
        spec_b = SD.PathBLocalSpec(center=(-0.5, 0.25, 0.4, -0.9))
        q_loc_b = SD.build_local_proposal(d1, d2, spec_b, cfg)
        self.assertFalse(q_loc_b.symmetrized)
        self.assertEqual(q_loc_b.mean, (-0.5, 0.25, 0.4, -0.9))
        self.assertEqual(q_loc_b.sd, (0.75, 0.75, 0.75, 0.75))

        # Same-disease pair (d1 = d2): q_local(x1, x2) == q_local(x2, x1) = 1/2 [q_raw(x1, x2) + q_raw(x2, x1)]
        d_same = SD.DiseasePriorSpec("d_same", u_max=1.1, intensity_family="student_t", intensity_df=5.0)
        asym_a = SD.PathALocalSpec(mean=(-1.3, 0.6, 0.5, -0.8), raw_sd=(0.10, 0.48, 0.72, 0.20))
        cfg_small = make_cfg(dual_is_samples=6, dual_prop_prior_mix=0.15)  # N_prior = 1, N_local = 5 (odd split 2 + 3)
        prop_same = SD.build_proposal(d_same, d_same, asym_a, cfg_small)
        q_sym = prop_same.q_local
        self.assertTrue(q_sym.symmetrized)

        x_12 = (-0.9, 0.3, 0.7, -0.4)
        x_21 = (0.7, -0.4, -0.9, 0.3)
        raw_12 = q_sym.raw_logpdf(x_12)
        raw_21 = q_sym.raw_logpdf(x_21)
        self.assertNotAlmostEqual(raw_12, raw_21, places=2)

        top = max(raw_12, raw_21)
        want_sym = top + math.log(0.5 * math.exp(raw_12 - top) + 0.5 * math.exp(raw_21 - top))
        self.assertEqual(q_sym.logpdf(x_12), q_sym.logpdf(x_21))
        self.assertAlmostEqual(q_sym.logpdf(x_12), want_sym, places=15)
        self.assertEqual(prop_same.log_q_mis(x_12), prop_same.log_q_mis(x_21))

        # Verify Halton split on N_local = 5: first floor(5/2) = 2 from j=1..2 in q_raw,
        # last ceil(5/2) = 3 from j=1..3 in swapped-order q_raw^swap.
        pts_b1, strata = prop_same.sample_batch1()
        self.assertEqual(pts_b1.shape, (6, 4))
        self.assertEqual(strata, ("prior", "local_raw", "local_raw", "local_swap", "local_swap", "local_swap"))
        h2 = SD.halton_4d(2)
        h3 = SD.halton_4d(3)
        # First local_raw particle (index 1) maps h2[0] through (mean_0, mean_1, mean_2, mean_3)
        self.assertAlmostEqual(
            pts_b1[1, 0],
            float(SD.trunc_norm_ppf(h2[0, 0], q_sym.mean[0], q_sym.sd[0], 1.1)),
            places=15,
        )
        self.assertAlmostEqual(pts_b1[1, 1], q_sym.mean[1] + q_sym.sd[1] * float(special.ndtri(h2[0, 1])), places=15)
        # First local_swap particle (index 3) restarts at j = 1 (h3[0]) mapped into q_raw^swap (dims 2,3 then 0,1)
        self.assertAlmostEqual(
            pts_b1[3, 0],
            float(SD.trunc_norm_ppf(h3[0, 0], q_sym.mean[2], q_sym.sd[2], 1.1)),
            places=15,
        )
        self.assertAlmostEqual(pts_b1[3, 1], q_sym.mean[3] + q_sym.sd[3] * float(special.ndtri(h3[0, 1])), places=15)
        self.assertAlmostEqual(
            pts_b1[3, 2],
            float(SD.trunc_norm_ppf(h3[0, 2], q_sym.mean[0], q_sym.sd[0], 1.1)),
            places=15,
        )
        self.assertAlmostEqual(pts_b1[3, 3], q_sym.mean[1] + q_sym.sd[1] * float(special.ndtri(h3[0, 3])), places=15)


class DualISQuadratureAndAdaptationTests(unittest.TestCase):
    """Exact known-integral tests, reference selection, Batch 2 rules, LOO mode, 2N cap, and failure accounting."""

    def test_integrand_proportional_to_q_prior_has_ess_equal_n_and_exact_evidence(self) -> None:
        # Use unaltered default CONFIG_YAML (N = 64, scale = 1.25, min_sd = 0.35, prior_mix = 0.15):
        # raw_sd = 0.8 -> 0.8 * 1.25 = 1.0 >= 0.35 and mean = 0.0 makes q_local == q_prior identically!
        cfg = make_cfg()
        n_cfg = int(cfg.inference["dual_is_samples"])
        c_const = -3.25
        spec_match = SD.PathALocalSpec(mean=(0.0, 0.0, 0.0, 0.0), raw_sd=(0.8, 0.8, 0.8, 0.8))

        def std_norm_4d_logpdf(xs: np.ndarray) -> list[float]:
            # ln pi~_0(x) = C + sum_{k=0}^3 ln N(x_k; 0, 1) on {u1 <= u_max1, u2 <= u_max2}
            c0 = -2.0 * math.log(2.0 * math.pi)
            return [c_const + c0 - 0.5 * float(np.dot(row, row)) for row in xs]

        cbs = SD.DualCallbacks(
            eval_pi0=lambda xs, obs: std_norm_4d_logpdf(xs),
            select_active=lambda idx, x, obs: ("ax_a",),
            eval_linear=lambda idxs, xs, act, obs: std_norm_4d_logpdf(xs),
            upgrade_nodes=lambda r_idxs, xs, act, obs: [
                SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=val,
                    nl_minus_lin=0.0,
                    grad_norm=0.0,
                    z_star=np.zeros(1, dtype=float),
                    ln_z_lin=c_const,
                    ln_z_nl=c_const,
                )
                for val in std_norm_4d_logpdf(xs)
            ],
        )

        # 1) Distinct pair d1 != d2: integral = exp(C) * Phi(0.7) * Phi(1.2), multiplicity 1! * 1! = 1
        d1 = SD.DiseasePriorSpec("d_one", u_max=0.7, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d_two", u_max=1.2, intensity_family="normal")
        res_diff = SD.evaluate_dual(d1, d2, spec_match, cbs, cfg, e_max=0.0)
        want_e_diff = c_const + float(special.log_ndtr(0.7)) + float(special.log_ndtr(1.2))
        self.assertFalse(res_diff.adapted)
        self.assertEqual(res_diff.total_particles, n_cfg)
        self.assertAlmostEqual(res_diff.ess, float(n_cfg), places=13)
        self.assertAlmostEqual(res_diff.ess_batch1, float(n_cfg), places=13)
        self.assertAlmostEqual(res_diff.evidence, want_e_diff, places=13)
        self.assertAlmostEqual(res_diff.evidence_batch1, want_e_diff, places=13)

        # 2) Same-disease pair d1 == d2: integral / 2! -> subtract ln(2!) = ln(2)
        d_same = SD.DiseasePriorSpec("d_dup", u_max=0.9, intensity_family="normal")
        res_same = SD.evaluate_dual(d_same, d_same, spec_match, cbs, cfg, e_max=0.0)
        want_e_same = c_const + 2.0 * float(special.log_ndtr(0.9)) - math.log(2.0)
        self.assertFalse(res_same.adapted)
        self.assertAlmostEqual(res_same.ess, float(n_cfg), places=13)
        self.assertAlmostEqual(res_same.evidence, want_e_same, places=13)

    def test_reference_particle_picks_highest_w_raw0_breaks_ties_by_order_and_batch2_reuses_active(self) -> None:
        # N = 6 particles in Batch 1: craft ln_pi0 and delta_act so:
        # - raw ln_pi0 ranking picks particle 4 (ln_pi0[4] > ln_pi0[0] + 2.0 because q_local sits around (1.5, 5, 1.5, 5))
        # - W^0 = exp(ln_pi_lin - ln_q_mis) ranking picks particle 3 (huge delta_act = +14.0 -> ESS ~ 1.0 < 6.0)
        # - W_raw^0 = exp(ln_pi0 - ln_q_mis) has an EXACT 0.0 == 0.0 bit-for-bit tie between particle 0 and particle 4!
        #   Generation order must pick particle 0 (not 3, not 4), and Batch 2 must NOT re-call select_active.
        cfg = make_cfg(dual_is_samples=6, dual_is_min_ess=6.0, dual_is_adapt_gap_nats=15.0)
        d1 = SD.DiseasePriorSpec("d1", u_max=2.0, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=2.0, intensity_family="normal")
        prop = SD.build_proposal(d1, d2, SD.PathBLocalSpec((1.5, 5.0, 1.5, 5.0)), cfg)
        pts_b1, _ = prop.sample_batch1()
        lq_b1 = [prop.log_q_mis(pts_b1[i]) for i in range(6)]

        ln_pi0_b1 = [
            lq_b1[0],          # idx 0 (prior): ln W_raw^0 == 0.0 exact
            lq_b1[1] - 0.3,    # idx 1: ln W_raw^0 == -0.3
            lq_b1[2] - 5.0,    # idx 2: ln W_raw^0 == -5.0
            lq_b1[3] - 4.5,    # idx 3: ln W_raw^0 == -4.5, but huge delta_act = +14.0 -> ln W^0 = +9.5!
            lq_b1[4],          # idx 4 (local): ln W_raw^0 == 0.0 exact, AND much higher raw ln_pi0 than idx 0!
            lq_b1[5] - 9.0,    # idx 5: ln W_raw^0 == -9.0
        ]
        self.assertEqual(ln_pi0_b1[0] - lq_b1[0], 0.0)
        self.assertEqual(ln_pi0_b1[4] - lq_b1[4], 0.0)
        self.assertGreater(ln_pi0_b1[4], ln_pi0_b1[0] + 2.0)
        self.assertEqual(
            SD.pick_reference_particle([-10.0, -5.0, -5.0, -7.0], [-2.0, -1.0, -1.0, -2.0]),
            1,
        )

        # Delta_act values on Batch 1: particle 3 gets +14.0 so it dominates W^0 and forces ESS_batch1 ~ 1.0 < 6.0!
        delta_b1 = [0.1, 0.0, 0.0, 14.0, 0.1, 0.0]
        batch_calls = 0
        select_calls: list[int] = []
        seen_actives_linear: list[Any] = []
        seen_actives_upgrade: list[Any] = []
        shared_marker = ("ax_only_from_b1_idx0",)

        def eval_pi0(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal batch_calls
            batch_calls += 1
            if batch_calls == 1:
                return list(ln_pi0_b1)
            # Batch 2 particles get huge ln_pi0 (+25.0) which would win W_raw^0 if Batch 2 ever re-selected!
            return [25.0] * len(xs)

        def select_active(idx: int, x: np.ndarray, obs: Any) -> Any:
            select_calls.append(idx)
            return shared_marker if idx == 0 else ("wrong_axis_set", idx)

        def eval_linear(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[float]:
            seen_actives_linear.append(act)
            out: list[float] = []
            for gi in idxs:
                if gi < 6:
                    out.append(ln_pi0_b1[gi] + delta_b1[gi])
                else:
                    out.append(25.5)
            return out

        def upgrade_nodes(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            seen_actives_upgrade.append(act)
            out: dict[int, SD.UpgradeEval] = {}
            for gi in r_idxs:
                base_lin = (ln_pi0_b1[gi] + delta_b1[gi]) if gi < 6 else 25.5
                out[gi] = SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=base_lin + 0.25,
                    nl_minus_lin=0.25,
                    grad_norm=1.0e-3,
                    z_star=np.array([0.42], dtype=float),
                )
            return out

        # Verify raw ln_pi0 ranking picks particle 4 and W^0 ranking picks particle 3 while W_raw^0 picks particle 0:
        raw_pi0_winner = max(range(6), key=lambda i: ln_pi0_b1[i])
        self.assertNotEqual(raw_pi0_winner, 0)
        w0_winner = max(range(6), key=lambda i: (ln_pi0_b1[i] + delta_b1[i]) - lq_b1[i])
        self.assertEqual(w0_winner, 3)

        cbs = SD.DualCallbacks(
            eval_pi0=eval_pi0,
            select_active=select_active,
            eval_linear=eval_linear,
            upgrade_nodes=upgrade_nodes,
        )
        res = SD.evaluate_dual_with_proposal(prop, cbs, cfg, e_max=-100.0)
        self.assertTrue(res.adapted)
        self.assertEqual(res.total_particles, 12)
        self.assertEqual(select_calls, [0])
        self.assertEqual(res.reference_particle_index, 0)
        self.assertIs(res.active_axes, shared_marker)
        self.assertEqual(len(seen_actives_linear), 2)
        self.assertTrue(all(a is shared_marker for a in seen_actives_linear))
        self.assertTrue(all(a is shared_marker for a in seen_actives_upgrade))

    def test_adaptation_two_conditions_each_missing_does_not_adapt_and_hard_caps_at_2n(self) -> None:
        cfg = make_cfg(dual_is_samples=8, dual_is_min_ess=6.0, dual_is_adapt_gap_nats=15.0)
        d1 = SD.DiseasePriorSpec("d1", u_max=1.8, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=1.8, intensity_family="normal")
        prop = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg)
        pts_b1, _ = prop.sample_batch1()
        lq_b1 = [prop.log_q_mis(pts_b1[i]) for i in range(8)]

        # 1) Missing condition 1 (ESS >= dual_is_min_ess, while E >= E_max - gap):
        #    Equal weights log W_n = -4.0 -> ESS = 8.0 >= 6.0, E = -4.0 >= -2.0 - 15.0 -> NO adaptation!
        cbs_high_ess = SD.DualCallbacks(
            eval_pi0=lambda xs, obs: [lq_b1[i] - 4.0 for i in range(len(xs))],
            select_active=lambda idx, x, obs: ("ax_a",),
            eval_linear=lambda idxs, xs, act, obs: [lq_b1[gi] - 4.0 for gi in idxs],
            upgrade_nodes=lambda r_idxs, xs, act, obs: [
                SD.UpgradeEval(True, lq_b1[gi] - 4.0, 0.0, 0.0, np.array([0.0])) for gi in r_idxs
            ],
        )
        res_no_1 = SD.evaluate_dual_with_proposal(prop, cbs_high_ess, cfg, e_max=-2.0)
        self.assertAlmostEqual(res_no_1.ess_batch1, 8.0, places=13)
        self.assertFalse(res_no_1.adapted)
        self.assertEqual(res_no_1.total_particles, 8)

        # 2) Low ESS (particle 0 has log W = 0.0, particles 1..7 have log W = -30.0 -> ESS ~ 1.0 < 6.0):
        #    Batch 1 E = ln((1 + 7 * exp(-30)) / 8) = -ln(8) + ln(1 + 7e-30) = -2.0794415416798357.
        e_b1_exact = math.log((1.0 + 7.0 * math.exp(-30.0)) / 8.0)
        pi0_calls = 0

        def make_spike_cbs() -> SD.DualCallbacks:
            def ep0(xs: np.ndarray, obs: Any) -> list[float]:
                nonlocal pi0_calls
                pi0_calls += 1
                if pi0_calls == 1:
                    return [lq_b1[0] + 0.0] + [lq_b1[i] - 30.0 for i in range(1, 8)]
                # Make Batch 2 also spiky (only 1 particle high, rest -40) so merged 2N ESS is STILL < 6.0!
                # Hard cap 2N must prevent any 3rd batch!
                return [10.0] + [-40.0] * (len(xs) - 1)

            def elin(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[float]:
                out = []
                for gi in idxs:
                    if gi == 0:
                        out.append(lq_b1[0] + 0.0)
                    elif gi < 8:
                        out.append(lq_b1[gi] - 30.0)
                    elif gi == 8:
                        out.append(10.0)
                    else:
                        out.append(-40.0)
                return out

            def upg(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
                vals = dict(zip(r_idxs, elin(r_idxs, xs, act, obs)))
                return {
                    gi: SD.UpgradeEval(True, vals[gi], 0.0, 2.5e-4, np.array([0.15]))
                    for gi in r_idxs
                }

            return SD.DualCallbacks(
                eval_pi0=ep0,
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=elin,
                upgrade_nodes=upg,
            )

        # Missing condition 2: E_batch1 < E_max - 15.0 (set E_max = E_batch1 + 15.0 + 0.05) -> NO adaptation!
        pi0_calls = 0
        res_no_2 = SD.evaluate_dual_with_proposal(
            prop, make_spike_cbs(), cfg, e_max=e_b1_exact + 15.0 + 0.05
        )
        self.assertLess(res_no_2.ess_batch1, 1.01)
        self.assertAlmostEqual(res_no_2.evidence_batch1, e_b1_exact, places=13)
        self.assertFalse(res_no_2.adapted)
        self.assertEqual(res_no_2.total_particles, 8)
        self.assertEqual(pi0_calls, 1)

        # Both conditions satisfied at exact equality E_batch1 == E_max - 15.0 -> adapts ONCE and hard-caps at 2N = 16
        # even though merged ESS remains < 6.0!
        pi0_calls = 0
        res_yes = SD.evaluate_dual_with_proposal(
            prop, make_spike_cbs(), cfg, e_max=e_b1_exact + 15.0
        )
        self.assertTrue(res_yes.adapted)
        self.assertEqual(pi0_calls, 2)
        self.assertEqual(res_yes.total_particles, 16)
        self.assertEqual(len(res_yes.particles), 16)
        self.assertLess(res_yes.ess, 6.0)  # still < dual_is_min_ess, yet capped at 2N!

    def test_loo_mode_reuses_batch1_two_component_q_mis_and_ignores_e_max(self) -> None:
        # 12.4 第 5 条 LOO 款 lines 1048-1049:
        # First run full-obs where Batch 2 triggers (producing 3-component q_MIS^(2) on full_res).
        # Then run LOO with full_res.proposal and observation subset M_minus_1:
        # - reuses the 2-component Batch 1 q_MIS (NOT full_res's 3-component q_MIS^(2));
        # - uses the identical Batch 1 Halton particle positions;
        # - re-selects active axes on the NEW LOO W_raw^0 winner;
        # - adapts when ESS < dual_is_min_ess regardless of how negative E is (ignores E_max).
        cfg = make_cfg(dual_is_samples=8, dual_is_min_ess=6.0, dual_is_adapt_gap_nats=15.0)
        d1 = SD.DiseasePriorSpec("d1", u_max=1.6, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=1.4, intensity_family="student_t", intensity_df=6.0)
        spec_a = SD.PathALocalSpec(mean=(0.2, -0.3, -0.4, 0.5), raw_sd=(0.4, 0.5, 0.3, 0.6))

        # Full-observation run: spike on particle 1 -> reference particle = 1, triggers adaptation to 2N = 16.
        full_b = 0

        def full_pi0(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal full_b
            full_b += 1
            self.assertEqual(obs, ("m1", "m2", "m3"))
            if full_b == 1:
                return [-50.0, -2.0] + [-50.0] * 6
            return [-4.0] * len(xs)

        full_cbs = SD.DualCallbacks(
            eval_pi0=full_pi0,
            select_active=lambda idx, x, obs: ("ax_full", idx),
            eval_linear=lambda idxs, xs, act, obs: [(-1.8 if gi == 1 else (-50.0 if gi < 8 else -3.8)) for gi in idxs],
            upgrade_nodes=lambda r_idxs, xs, act, obs: [
                SD.UpgradeEval(True, (-1.5 if gi == 1 else -3.5), 0.3, 1.0e-4, np.array([0.2, -0.1]))
                for gi in r_idxs
            ],
        )
        full_res = SD.evaluate_dual(d1, d2, spec_a, full_cbs, cfg, e_max=0.0, observations=("m1", "m2", "m3"))
        self.assertTrue(full_res.adapted)
        self.assertEqual(full_res.total_particles, 16)
        self.assertEqual(full_res.reference_particle_index, 1)
        # On full_res, particles[0].ln_q_mis is 3-component q_MIS^(2), differing from 2-component proposal.log_q_mis!
        x0 = full_res.particles[0].x_tilde
        self.assertNotAlmostEqual(full_res.particles[0].ln_q_mis, full_res.proposal.log_q_mis(x0), places=3)

        # LOO run on ("m1", "m3"): spike moves to particle 5 with deep negative score -600.0 (hundreds of nats below 0).
        loo_obs = ("m1", "m3")
        seen_obs: list[Any] = []
        loo_b = 0

        def loo_pi0(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal loo_b
            loo_b += 1
            seen_obs.append(obs)
            if loo_b == 1:
                return [-640.0 if i != 5 else -600.0 for i in range(len(xs))]
            return [-602.0] * len(xs)

        loo_cbs = SD.DualCallbacks(
            eval_pi0=loo_pi0,
            select_active=lambda idx, x, obs: ("ax_loo", idx, obs),
            eval_linear=lambda idxs, xs, act, obs: [
                (-599.5 if gi == 5 else (-640.0 if gi < 8 else -601.5)) for gi in idxs
            ],
            upgrade_nodes=lambda r_idxs, xs, act, obs: [
                SD.UpgradeEval(True, (-599.0 if gi == 5 else -601.0), 0.5, 2.0e-4, np.array([-0.3]))
                for gi in r_idxs
            ],
        )
        loo_res = SD.evaluate_dual_loo(full_res.proposal, loo_cbs, cfg, observations=loo_obs)
        self.assertTrue(loo_res.loo)
        self.assertEqual(seen_obs, [loo_obs, loo_obs])
        # Batch 1 particle coordinates in LOO match full-obs Batch 1 particle coordinates bit-for-bit:
        for i in range(8):
            self.assertEqual(loo_res.particles[i].x_tilde, full_res.particles[i].x_tilde)
            # And LOO Batch 1 used the 2-component q_MIS from full_res.proposal, NOT full_res's q_MIS^(2):
            self.assertEqual(loo_res.particles[i].ln_q_mis_batch1, full_res.proposal.log_q_mis(loo_res.particles[i].x_tilde))

        # LOO re-selected active axes on new W_raw^0 winner (particle 5) and adapted without checking E_max:
        self.assertEqual(loo_res.reference_particle_index, 5)
        self.assertEqual(loo_res.active_axes, ("ax_loo", 5, loo_obs))
        self.assertLess(loo_res.evidence_batch1, -550.0)
        self.assertTrue(loo_res.adapted)
        self.assertEqual(loo_res.total_particles, 16)

    def test_failed_particles_only_in_denominator_and_all_failed_marks_boundary_and_json(self) -> None:
        # N = 8, ax_refine_max_nodes = 3, ax_refine_mass_cover = 0.95, dual_is_min_ess = 1.5 (surviving ESS = 1.9738 > 1.5
        # -> 1 batch; then also verify weighted_moments_4d for q_adapt excludes failed particles!).
        cfg_1b = make_cfg(
            dual_is_samples=8,
            ax_refine_max_nodes=3,
            ax_refine_mass_cover=0.95,
            dual_is_min_ess=1.5,
        )
        d1 = SD.DiseasePriorSpec("d1", u_max=2.0, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=2.0, intensity_family="normal")
        prop = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg_1b)
        pts, _ = prop.sample_batch1()
        lq = [prop.log_q_mis(pts[i]) for i in range(8)]

        # 8 particles:
        # - idx 0: fails in eval_pi0 (INIT_OUT_OF_DOMAIN)
        # - idx 1: fails in select_active (returns None -> SLOPES_NONFINITE; give idx 1 highest W_raw^0 so it is tried first!)
        # - idx 2: fails in eval_linear (SLOPES_NONFINITE)
        # - idx 3: lower W_raw^0 (-1.1) than idx 4 (-0.2), then highest W^0 (0.0) so enters R and fails at z = 0!
        # - idx 4: second highest W_raw^0 (-0.2) -> wins select_active after idx 1 fails; enters R_ok with log W^0 = -1.0
        # - idx 5: enters R_ok with log W^0 = -2.0, nl_minus_lin = -0.2, grad_norm = 0.02
        #   (Cumulative W^0 over {3, 4, 5, 6, 7} with log W^0 = [0.0, -1.0, -2.0, -2.5, -3.0]:
        #    top 2 = 0.8366 < 0.95, top 3 = 0.9193 < 0.95 -> max_nodes = 3 caps R to (3, 4, 5)!)
        # - idx 6, 7: valid outside R (log W^0 = -2.5, -3.0), shifted by delta_bar over R_ok = (4, 5) ONLY!
        def ep0(xs: np.ndarray, obs: Any) -> list[SD.Pi0Eval]:
            raw_targets = {
                1: 0.5,   # highest W_raw^0 -> tried first for select_active, fails there!
                4: -0.2,  # wins select_active after idx 1 fails!
                3: -1.1,
                2: -1.5,
                5: -2.1,
                6: -2.6,
                7: -3.1,
            }
            out: list[SD.Pi0Eval] = []
            for i in range(8):
                if i == 0:
                    out.append(SD.Pi0Eval(valid=False, ln_pi0=-math.inf, failure_reason="INIT_OUT_OF_DOMAIN"))
                else:
                    out.append(SD.Pi0Eval(valid=True, ln_pi0=lq[i] + raw_targets[i]))
            return out

        def sel_act(idx: int, x: np.ndarray, obs: Any) -> Any:
            if idx == 1:
                return None  # Scenario D failure during active-axis selection
            return ("ax_a", "ax_b")

        log_w0_targets = {3: 0.0, 4: -1.0, 5: -2.0, 6: -2.5, 7: -3.0}

        def elin(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[SD.LinearEval]:
            out: list[SD.LinearEval] = []
            for gi in idxs:
                if gi == 2:
                    out.append(SD.LinearEval(valid=False, ln_pi_lin=-math.inf, failure_reason="SLOPES_NONFINITE"))
                else:
                    out.append(SD.LinearEval(valid=True, ln_pi_lin=lq[gi] + log_w0_targets[gi]))
            return out

        def upg(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            self.assertEqual(tuple(r_idxs), (3, 4, 5))
            return {
                3: SD.UpgradeEval(
                    valid=False,
                    ln_pi_marg=-math.inf,
                    nl_minus_lin=math.nan,
                    grad_norm=math.nan,
                    z_star=np.zeros(2, dtype=float),
                    failure_reason="PROPENSITY_OUT_OF_DOMAIN",
                ),
                4: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=lq[4] + log_w0_targets[4] + 0.6,
                    nl_minus_lin=0.6,
                    grad_norm=0.01,
                    z_star=np.array([0.5, -0.25]),
                ),
                5: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=lq[5] + log_w0_targets[5] - 0.2,
                    nl_minus_lin=-0.2,
                    grad_norm=0.02,
                    z_star=np.array([0.1, 0.3]),
                ),
            }

        res = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(eval_pi0=ep0, select_active=sel_act, eval_linear=elin, upgrade_nodes=upg),
            cfg_1b,
            e_max=0.0,
        )
        self.assertFalse(res.failed_physical_boundary)
        self.assertFalse(res.adapted)
        self.assertEqual(res.reference_particle_index, 4)
        self.assertEqual(res.r_indices, (3, 4, 5))
        self.assertEqual(res.r_ok_indices, (4, 5))

        # Hand-calculated delta_bar over R_ok = (4, 5) ONLY (failed idx 3 excluded):
        w0_4 = math.exp(-1.0)
        w0_5 = math.exp(-2.0)
        want_delta_bar = (w0_4 * 0.6 + w0_5 * (-0.2)) / (w0_4 + w0_5)
        self.assertAlmostEqual(res.delta_bar, want_delta_bar, places=15)

        # Surviving particles are {4, 5, 6, 7}; failed particles {0, 1, 2, 3} have ln_weight = -inf, norm_weight = 0:
        for bad_i in (0, 1, 2, 3):
            self.assertFalse(res.particles[bad_i].valid)
            self.assertEqual(res.particles[bad_i].ln_weight, -math.inf)
            self.assertEqual(res.particles[bad_i].norm_weight, 0.0)
            self.assertNotIn("weight", res.particles[bad_i].to_dict())

        want_ln_w = {
            4: -1.0 + 0.6,
            5: -2.0 - 0.2,
            6: -2.5 + want_delta_bar,
            7: -3.0 + want_delta_bar,
        }
        want_w = {k: math.exp(v) for k, v in want_ln_w.items()}
        sum_w = sum(want_w.values())
        for ok_i, w_val in want_w.items():
            self.assertTrue(res.particles[ok_i].valid)
            self.assertAlmostEqual(res.particles[ok_i].ln_weight, want_ln_w[ok_i], places=14)
            self.assertAlmostEqual(res.particles[ok_i].norm_weight, w_val / sum_w, places=14)
            self.assertNotIn("weight", res.particles[ok_i].to_dict())

        sum_w2 = sum(v * v for v in want_w.values())
        # Denominator of E MUST be N = 8 (total drawn particles), NOT 4 surviving particles!
        want_e = math.log(sum_w / 8.0)
        want_ess = (sum_w * sum_w) / sum_w2
        self.assertAlmostEqual(res.evidence, want_e, places=14)
        self.assertNotAlmostEqual(res.evidence, math.log(sum_w / 4.0), places=2)
        self.assertAlmostEqual(res.ess, want_ess, places=14)

        # Representative particle is in R_ok = (4, 5) maximizing ln_pi_marg (NOT ln W!):
        rep_want = 4 if (lq[4] - 0.4) >= (lq[5] - 2.2) else 5
        self.assertEqual(res.representative_particle_index, rep_want)
        np.testing.assert_array_equal(
            res.representative_z_star,
            np.array([0.5, -0.25]) if rep_want == 4 else np.array([0.1, 0.3]),
        )
        self.assertEqual(res.counts["trial_invalid"], 4)
        self.assertEqual(res.counts["trial_invalid_by_reason"]["INIT_OUT_OF_DOMAIN"], 1)
        self.assertEqual(res.counts["trial_invalid_by_reason"]["SLOPES_NONFINITE"], 2)
        self.assertEqual(res.counts["trial_invalid_by_reason"]["PROPENSITY_OUT_OF_DOMAIN"], 1)

        # Also verify q_adapt weighted moments strictly exclude failed particles (p_n = 0 on {0, 1, 2, 3}):
        ln_ws = [p.ln_weight for p in res.particles]
        got_mean, got_raw_sd = SD.weighted_moments_4d(pts, ln_ws)
        for dim in range(4):
            want_m = sum((want_w[i] / sum_w) * float(pts[i, dim]) for i in (4, 5, 6, 7))
            want_s = math.sqrt(sum((want_w[i] / sum_w) * (float(pts[i, dim]) - want_m) ** 2 for i in (4, 5, 6, 7)))
            self.assertAlmostEqual(got_mean[dim], want_m, places=14)
            self.assertAlmostEqual(got_raw_sd[dim], want_s, places=14)

        # Strict JSON compliance (no NaN / Inf anywhere in to_dict()):
        encoded_ok = json.dumps(res.to_dict(), allow_nan=False)
        self.assertIsInstance(json.loads(encoded_ok), dict)

        # 100% particle failure -> failed_physical_boundary = True, E = -inf (None in JSON), ESS = 0.0, no adaptation:
        res_all_fail = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(
                eval_pi0=lambda xs, obs: [SD.Pi0Eval(False, -math.inf, failure_reason="INIT_OUT_OF_DOMAIN")] * len(xs),
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=lambda idxs, xs, act, obs: [],
                upgrade_nodes=lambda r_idxs, xs, act, obs: {},
            ),
            make_cfg(dual_is_samples=8, dual_is_min_ess=6.0),
            e_max=-100.0,
        )
        self.assertTrue(res_all_fail.failed_physical_boundary)
        self.assertFalse(res_all_fail.adapted)
        self.assertEqual(res_all_fail.evidence, -math.inf)
        self.assertEqual(res_all_fail.ess, 0.0)
        self.assertIsNone(res_all_fail.reference_particle_index)
        self.assertIsNone(res_all_fail.representative_particle_index)
        self.assertEqual(res_all_fail.counts["trial_invalid"], 8)
        encoded_fail = json.dumps(res_all_fail.to_dict(), allow_nan=False)
        parsed_fail = json.loads(encoded_fail)
        self.assertTrue(parsed_fail["failed_physical_boundary"])
        self.assertIsNone(parsed_fail["evidence"])

    def test_deep_negative_log_weights_same_disease_adapt_and_empty_r_ok_fallback(self) -> None:
        # 1) Deep negative log-weights (-1200 nats, where math.exp underflows to 0.0) + same-disease d1 == d2 Batch 2
        #    q_adapt symmetrization + zero duplicate upgrade calls for Batch 1 R_1 particles:
        cfg = make_cfg(
            dual_is_samples=6,
            ax_refine_max_nodes=2,
            ax_refine_mass_cover=0.99,
            dual_is_min_ess=5.0,
            dual_is_adapt_gap_nats=15.0,
        )
        d_same = SD.DiseasePriorSpec("d_dup", u_max=1.5, intensity_family="normal")
        prop = SD.build_proposal(d_same, d_same, SD.PathALocalSpec((0.2, -0.2, -0.4, 0.3), (0.3, 0.4, 0.5, 0.3)), cfg)
        pts_b1, _ = prop.sample_batch1()
        lq_b1 = [prop.log_q_mis(pts_b1[i]) for i in range(6)]

        upgraded_seen: list[int] = []
        b_num = 0

        def deep_pi0(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal b_num
            b_num += 1
            if b_num == 1:
                # Particle 2 has log W = -1200.0; others have log W = -1230.0 -> ESS ~ 1.0 < 5.0 at -1200 nats!
                return [lq_b1[i] + (-1200.0 if i == 2 else -1230.0) for i in range(6)]
            return [-1201.0] * len(xs)

        def deep_lin(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[float]:
            return [
                (lq_b1[gi] + (-1200.0 if gi == 2 else -1230.0)) if gi < 6 else -1201.0
                for gi in idxs
            ]

        def deep_upg(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            for gi in r_idxs:
                self.assertNotIn(gi, upgraded_seen, f"particle {gi} must not be upgraded twice")
                upgraded_seen.append(gi)
            return {
                gi: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=((lq_b1[gi] - 1199.5) if gi == 2 else (-1200.5 if gi >= 6 else lq_b1[gi] - 1229.5)),
                    nl_minus_lin=0.5,
                    grad_norm=3.0e-4,
                    z_star=np.array([0.75]),
                )
                for gi in r_idxs
            }

        res_deep = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(
                eval_pi0=deep_pi0,
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=deep_lin,
                upgrade_nodes=deep_upg,
            ),
            cfg,
            e_max=-1200.0,
        )
        self.assertTrue(res_deep.adapted)
        self.assertIsNotNone(res_deep.q_adapt)
        assert res_deep.q_adapt is not None
        self.assertTrue(res_deep.q_adapt.symmetrized)
        self.assertEqual(
            res_deep.q_adapt.logpdf((-0.4, 0.2, 0.7, -0.5)),
            res_deep.q_adapt.logpdf((0.7, -0.5, -0.4, 0.2)),
        )
        # Verify 3-component q_MIS^(2) formula and non-underflowing ln_weight / norm_weight on every particle:
        for p in res_deep.particles:
            want_lq2 = SD.log_q_mis_batch2(prop, res_deep.q_adapt, p.x_tilde)
            self.assertAlmostEqual(p.ln_q_mis, want_lq2, places=15)
            self.assertTrue(math.isfinite(p.ln_weight))
            self.assertGreater(p.norm_weight, 0.0)
            self.assertNotIn("weight", p.to_dict())
        self.assertTrue(math.isfinite(res_deep.evidence_batch1))
        self.assertTrue(math.isfinite(res_deep.evidence))
        self.assertAlmostEqual(sum(p.norm_weight for p in res_deep.particles), 1.0, places=14)

        # 2) Empty R_ok while valid non-R particles survive: delta_bar == 0.0, rep is highest ln_pi_lin with z* = 0:
        cfg_rok = make_cfg(dual_is_samples=4, ax_refine_max_nodes=1, dual_is_min_ess=1.0)
        d1 = SD.DiseasePriorSpec("d1", u_max=1.5, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=1.5, intensity_family="normal")
        prop_rok = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg_rok)
        pts4, _ = prop_rok.sample_batch1()
        lq4 = [prop_rok.log_q_mis(pts4[i]) for i in range(4)]
        # Make particle 0 win W^0 (so R = (0,)) and fail at z = 0; among remaining {1, 2, 3}, particle 2 has highest ln_pi_lin:
        lin4 = [lq4[0] + 2.0, -25.0, -12.0, -18.0]
        res_empty_rok = SD.evaluate_dual_with_proposal(
            prop_rok,
            SD.DualCallbacks(
                eval_pi0=lambda xs, obs: list(lin4),
                select_active=lambda idx, x, obs: ("ax_a", "ax_b"),
                eval_linear=lambda idxs, xs, act, obs: [lin4[gi] for gi in idxs],
                upgrade_nodes=lambda r_idxs, xs, act, obs: {
                    0: SD.UpgradeEval(False, -math.inf, math.nan, math.nan, np.zeros(2), failure_reason="INIT_OUT_OF_DOMAIN")
                },
            ),
            cfg_rok,
            e_max=100.0,
        )
        self.assertEqual(res_empty_rok.r_indices, (0,))
        self.assertEqual(res_empty_rok.r_ok_indices, ())
        self.assertEqual(res_empty_rok.delta_bar, 0.0)
        self.assertFalse(res_empty_rok.failed_physical_boundary)
        self.assertEqual(res_empty_rok.representative_particle_index, 2)
        np.testing.assert_array_equal(res_empty_rok.representative_z_star, np.zeros(2, dtype=float))

    def test_batch2_reselection_caps_r_reuses_and_reverts_with_bit_exact_evidence(self) -> None:
        # Reading (甲) for 12.2 第 4 条 lines 985 & 987:
        # - ax_refine_max_nodes = 3 (read from cfg.inference), dual_is_samples = 6 (2N = 12), ax_refine_mass_cover = 1.0
        # - Batch 1 selects R_1 = (2, 1, 0) (3 particles):
        #     * particle 2 succeeds with shift +0.50
        #     * particle 1 succeeds with huge shift +1.70 (will be evicted from R^(2) and MUST revert to lin + delta_bar)
        #     * particle 0 fails at z = 0 (PROPENSITY_OUT_OF_DOMAIN; evicted from R^(2) and MUST stay trial_invalid!)
        # - Batch 2 triggers (ESS_batch1 ~ 1.0 < 5.0) and under q_MIS^(2) the merged 2N pool re-selects R^(2) = (8, 2, 10):
        #     * |R_1 U R^(2)| = |{0, 1, 2, 8, 10}| = 5 > ax_refine_max_nodes (3), while final |R| = |R^(2)| = 3 <= 3!
        #     * particle 2 is reused from Batch 1 (not upgraded a second time);
        #     * particles 8 and 10 are newly upgraded in Batch 2 (total upgrade callback particles = 3 + 2 = 5);
        #     * particle 1 reverts to ln_pi_lin + delta_bar^(2) (count r_reverted_to_linear = 1);
        #     * particle 0 stays invalid (-inf, NOT reverted to linear);
        #     * final E(d1, d2) matches the independent hand calculation bit-for-bit!
        cfg = make_cfg(
            dual_is_samples=6,
            ax_refine_max_nodes=3,
            ax_refine_mass_cover=1.0,
            dual_is_min_ess=5.0,
            dual_is_adapt_gap_nats=15.0,
        )
        max_nodes_cfg = int(cfg.inference["ax_refine_max_nodes"])
        d1 = SD.DiseasePriorSpec("d_left", u_max=1.6, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d_right", u_max=1.4, intensity_family="normal")
        prop = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg)
        pts_b1, _ = prop.sample_batch1()
        lq_b1 = [prop.log_q_mis(pts_b1[i]) for i in range(6)]

        b1_w0_offsets = {2: 0.0, 1: -12.0, 0: -13.0, 3: -15.0, 4: -16.0, 5: -17.0}
        ln_pi_lin_b1 = [lq_b1[i] + b1_w0_offsets[i] for i in range(6)]
        shifts = {2: 0.50, 1: 1.70, 8: 0.40, 10: -0.30}

        # Pre-compute deterministic Batch 1 log-weights (R_1,ok = (2, 1); idx 0 failed at z = 0) to get exact Batch 2 lq2:
        lw0_2_b1 = ln_pi_lin_b1[2] - lq_b1[2]
        lw0_1_b1 = ln_pi_lin_b1[1] - lq_b1[1]
        top_b1 = max(lw0_2_b1, lw0_1_b1)
        rw2_b1, rw1_b1 = math.exp(lw0_2_b1 - top_b1), math.exp(lw0_1_b1 - top_b1)
        rw_b1_sum = math.fsum([rw2_b1, rw1_b1])
        dbar_b1 = math.fsum([(rw2_b1 / rw_b1_sum) * shifts[2], (rw1_b1 / rw_b1_sum) * shifts[1]])
        ln_ws_b1: list[float] = []
        for i in range(6):
            if i == 0:
                ln_ws_b1.append(-math.inf)
            elif i in (2, 1):
                ln_ws_b1.append((ln_pi_lin_b1[i] + shifts[i]) - lq_b1[i])
            else:
                ln_ws_b1.append((ln_pi_lin_b1[i] + dbar_b1) - lq_b1[i])

        q_adapt_want = SD.build_adapt_proposal(d1, d2, pts_b1, ln_ws_b1, cfg)
        pts_b2_want, _ = q_adapt_want.sample_halton(6)
        all_pts_want = np.vstack([pts_b1, pts_b2_want])
        lq2 = [SD.log_q_mis_batch2(prop, q_adapt_want, all_pts_want[i]) for i in range(12)]

        # Under lq2, particle 2 has 0-step log-weight lw0_idx2_b2 >> -11.3 >= max_{i in {1,3,4,5}} (ln_pi_lin[i] - lq2[i]).
        # Place particle 8 above particle 2 (+1.0) and particle 10 right below particle 2 (-1.0) so R^(2) = (8, 2, 10):
        lw0_idx2_b2 = ln_pi_lin_b1[2] - lq2[2]
        self.assertGreater(lw0_idx2_b2 - 1.0, max(ln_pi_lin_b1[i] - lq2[i] for i in (1, 3, 4, 5)) + 4.0)
        ln_pi_lin_b2 = [
            lq2[6 + k] + (lw0_idx2_b2 + 1.0 if (6 + k) == 8 else (lw0_idx2_b2 - 1.0 if (6 + k) == 10 else lw0_idx2_b2 - 8.0))
            for k in range(6)
        ]
        ln_pi_lin_all = ln_pi_lin_b1 + ln_pi_lin_b2

        upgrade_call_batches: list[tuple[int, ...]] = []
        pi0_call = 0

        def ep0(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal pi0_call
            pi0_call += 1
            return list(ln_pi_lin_b1) if pi0_call == 1 else list(ln_pi_lin_b2)

        def elin(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[float]:
            return [ln_pi_lin_all[gi] for gi in idxs]

        def upg(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            upgrade_call_batches.append(tuple(r_idxs))
            out: dict[int, SD.UpgradeEval] = {}
            for gi in r_idxs:
                if gi == 0:
                    out[gi] = SD.UpgradeEval(
                        valid=False,
                        ln_pi_marg=-math.inf,
                        nl_minus_lin=math.nan,
                        grad_norm=math.nan,
                        z_star=np.zeros(1, dtype=float),
                        failure_reason="PROPENSITY_OUT_OF_DOMAIN",
                    )
                else:
                    sh = shifts[gi]
                    out[gi] = SD.UpgradeEval(
                        valid=True,
                        ln_pi_marg=ln_pi_lin_all[gi] + sh,
                        nl_minus_lin=sh,
                        grad_norm=1.0e-4 * (gi + 1),
                        z_star=np.array([0.1 * gi], dtype=float),
                    )
            return out

        res = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(
                eval_pi0=ep0,
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=elin,
                upgrade_nodes=upg,
            ),
            cfg,
            e_max=0.0,
        )

        # 1) R_1 = (2, 1, 0), R^(2) = (8, 2, 10): |R_1 U R^(2)| == 5 > max_nodes_cfg (3), while final |R| <= max_nodes_cfg:
        self.assertTrue(res.adapted)
        self.assertEqual(res.r_batch1_indices, (2, 1, 0))
        self.assertEqual(res.r_indices, (8, 2, 10))
        self.assertEqual(res.r_ok_indices, (8, 2, 10))
        self.assertGreater(len(set(res.r_batch1_indices) | set(res.r_indices)), max_nodes_cfg)
        self.assertLessEqual(len(res.r_indices), max_nodes_cfg)

        # 2) Callback call counts and split counts match Reading (甲):
        self.assertEqual(upgrade_call_batches, [(2, 1, 0), (8, 10)])
        self.assertEqual(res.counts["r_upgrade_calls_batch1"], 3)
        self.assertEqual(res.counts["r_upgrade_calls_batch2_new"], 2)
        self.assertEqual(res.counts["r_upgrade_calls_total"], 5)
        self.assertEqual(res.counts["r_reused_from_batch1"], 1)
        self.assertEqual(res.counts["r_reverted_to_linear"], 1)
        self.assertEqual(res.counts["r_size"], 3)
        self.assertEqual(res.counts["r_ok_size"], 3)

        # 3) r_diagnostics distinguishes final R members (2, 8, 10) from evicted Batch 1 trials (1, 0):
        self.assertEqual([d.particle_index for d in res.r_diagnostics], [2, 1, 0, 8, 10])
        self.assertEqual([d.particle_index for d in res.r_diagnostics if d.in_final_r], [2, 8, 10])
        self.assertEqual([d.particle_index for d in res.r_diagnostics if d.in_final_r_ok], [2, 8, 10])
        self.assertEqual([d.particle_index for d in res.r_diagnostics if not d.in_final_r], [1, 0])
        self.assertTrue(all("in_final_r" in d.to_dict() for d in res.r_diagnostics))

        # 4) Independent hand calculation of delta_bar^(2), reverted particle 1, invalid particle 0, and bit-exact E:
        lw0_final_r = [ln_pi_lin_all[i] - lq2[i] for i in (8, 2, 10)]
        top_ok = max(lw0_final_r)
        raw_ok = [math.exp(v - top_ok) for v in lw0_final_r]
        raw_ok_sum = math.fsum(raw_ok)
        want_delta_bar = math.fsum(
            (w / raw_ok_sum) * shifts[i] for w, i in zip(raw_ok, (8, 2, 10))
        )
        self.assertEqual(res.delta_bar, want_delta_bar)

        # Evicted valid Batch 1 particle 1 reverted from (ln_pi_lin + 1.70) to (ln_pi_lin + want_delta_bar):
        self.assertFalse(res.particles[1].in_r)
        self.assertFalse(res.particles[1].in_r_ok)
        self.assertTrue(res.particles[1].valid)
        self.assertEqual(res.particles[1].ln_pi_marg, ln_pi_lin_all[1] + want_delta_bar)
        self.assertNotAlmostEqual(res.particles[1].ln_pi_marg, ln_pi_lin_all[1] + shifts[1], places=2)

        # Evicted z=0 failed Batch 1 particle 0 stayed invalid (-inf), NOT resurrected to linear + delta_bar:
        self.assertFalse(res.particles[0].in_r)
        self.assertFalse(res.particles[0].valid)
        self.assertEqual(res.particles[0].ln_pi_marg, -math.inf)
        self.assertEqual(res.particles[0].ln_weight, -math.inf)
        self.assertEqual(res.particles[0].norm_weight, 0.0)

        want_ln_weights: list[float] = []
        for i in range(12):
            if i == 0:
                continue
            marg_i = (ln_pi_lin_all[i] + shifts[i]) if i in (8, 2, 10) else (ln_pi_lin_all[i] + want_delta_bar)
            self.assertEqual(res.particles[i].ln_pi_marg, marg_i)
            want_ln_weights.append(marg_i - lq2[i])

        top_w = max(want_ln_weights)
        sum_u = math.fsum(math.exp(lw - top_w) for lw in want_ln_weights)
        want_e = float(top_w + math.log(sum_u) - math.log(12.0))
        self.assertEqual(res.evidence, want_e)

    def test_gn_three_stop_reason_counts_endpoint_q_rem_and_all_active_select_fail(self) -> None:
        # 1) Single-batch run with R = (0, 1, 2, 3) covering all three GN stop reasons + one z = 0 trial_invalid:
        cfg_1b = make_cfg(
            dual_is_samples=6,
            ax_refine_max_nodes=4,
            ax_refine_mass_cover=0.99,
            dual_is_min_ess=1.5,
        )
        d1 = SD.DiseasePriorSpec("d1", u_max=1.8, intensity_family="normal")
        d2 = SD.DiseasePriorSpec("d2", u_max=1.6, intensity_family="normal")
        prop = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg_1b)
        pts_1b, _ = prop.sample_batch1()
        lq_1b = [prop.log_q_mis(pts_1b[i]) for i in range(6)]
        w0_offsets = [0.0, -0.4, -0.8, -1.2, -5.0, -6.0]
        lins_1b = [lq_1b[i] + w0_offsets[i] for i in range(6)]

        def upg_1b(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            self.assertEqual(tuple(r_idxs), (0, 1, 2, 3))
            return {
                0: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=lins_1b[0] + 0.10,
                    nl_minus_lin=0.10,
                    grad_norm=0.05,
                    z_star=np.array([0.12]),
                    stop_reason=SD.STOP_Q_REM_TOL,
                    q_rem_star=0.0125,
                ),
                1: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=lins_1b[1] + 0.05,
                    nl_minus_lin=0.05,
                    grad_norm=0.80,
                    z_star=np.array([0.0]),
                    stop_reason=SD.STOP_NOT_IMPROVED,
                    q_rem_star=0.425,
                ),
                2: SD.UpgradeEval(
                    valid=True,
                    ln_pi_marg=lins_1b[2] + 0.30,
                    nl_minus_lin=0.30,
                    grad_norm=0.35,
                    z_star=np.array([-0.4]),
                    stop_reason=SD.STOP_MAX_STEPS,
                    q_rem_star=0.1875,
                ),
                3: SD.UpgradeEval(
                    valid=False,
                    ln_pi_marg=-math.inf,
                    nl_minus_lin=math.nan,
                    grad_norm=math.nan,
                    z_star=np.zeros(1, dtype=float),
                    failure_reason="INIT_OUT_OF_DOMAIN",
                ),
            }

        res_1b = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(
                eval_pi0=lambda xs, obs: list(lins_1b),
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=lambda idxs, xs, act, obs: [lins_1b[gi] for gi in idxs],
                upgrade_nodes=upg_1b,
            ),
            cfg_1b,
            e_max=0.0,
        )
        self.assertEqual(res_1b.r_ok_indices, (0, 1, 2))
        self.assertEqual(res_1b.counts["gn_stop_q_rem_tol"], 1)
        self.assertEqual(res_1b.counts["gn_stop_not_improved"], 1)
        self.assertEqual(res_1b.counts["gn_stop_max_steps"], 1)
        self.assertEqual([d.q_rem_star for d in res_1b.r_diagnostics], [0.0125, 0.425, 0.1875, None])
        self.assertEqual(
            [d.stop_reason for d in res_1b.r_diagnostics],
            [SD.STOP_Q_REM_TOL, SD.STOP_NOT_IMPROVED, SD.STOP_MAX_STEPS, None],
        )
        dumped_1b = json.loads(json.dumps(res_1b.to_dict(), allow_nan=False))
        self.assertEqual(dumped_1b["counts"]["gn_stop_q_rem_tol"], 1)
        self.assertEqual(dumped_1b["counts"]["gn_stop_not_improved"], 1)
        self.assertEqual(dumped_1b["counts"]["gn_stop_max_steps"], 1)
        self.assertEqual(
            [d["q_rem_star"] for d in dumped_1b["r_diagnostics"]],
            [0.0125, 0.425, 0.1875, None],
        )

        # 2) Adaptive Batch 2 run: evicted Batch 1 particle keeps its diagnostic q_rem_star / stop_reason with
        #    in_final_r=False, while counts["gn_stop_*"] tally final_r_ok only:
        cfg_2b = make_cfg(
            dual_is_samples=6,
            ax_refine_max_nodes=2,
            ax_refine_mass_cover=1.0,
            dual_is_min_ess=5.0,
            dual_is_adapt_gap_nats=15.0,
        )
        prop_2b = SD.build_proposal(d1, d2, SD.PathBLocalSpec((0.0, 0.0, 0.0, 0.0)), cfg_2b)
        pts_b1, _ = prop_2b.sample_batch1()
        lq_b1 = [prop_2b.log_q_mis(pts_b1[i]) for i in range(6)]
        lin_b1 = [lq_b1[i] + (0.0 if i == 0 else (-12.0 if i == 1 else -20.0)) for i in range(6)]
        b_seen = 0

        def ep0_2b(xs: np.ndarray, obs: Any) -> list[float]:
            nonlocal b_seen
            b_seen += 1
            if b_seen == 1:
                return list(lin_b1)
            return [8.0 if k == 0 else -30.0 for k in range(len(xs))]

        def elin_2b(idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> list[float]:
            return [(lin_b1[gi] if gi < 6 else (8.0 if gi == 6 else -30.0)) for gi in idxs]

        def upg_2b(r_idxs: Any, xs: np.ndarray, act: Any, obs: Any) -> dict[int, SD.UpgradeEval]:
            out: dict[int, SD.UpgradeEval] = {}
            for gi in r_idxs:
                base_val = lin_b1[gi] if gi < 6 else 8.0
                if gi == 0:
                    out[gi] = SD.UpgradeEval(
                        True, base_val + 0.2, 0.2, 0.04, np.array([0.1]),
                        stop_reason=SD.STOP_Q_REM_TOL, q_rem_star=0.02,
                    )
                elif gi == 1:
                    out[gi] = SD.UpgradeEval(
                        True, base_val + 0.1, 0.1, 0.70, np.array([0.0]),
                        stop_reason=SD.STOP_NOT_IMPROVED, q_rem_star=0.55,
                    )
                else:
                    out[gi] = SD.UpgradeEval(
                        True, base_val + 0.3, 0.3, 0.25, np.array([-0.2]),
                        stop_reason=SD.STOP_MAX_STEPS, q_rem_star=0.09,
                    )
            return out

        res_2b = SD.evaluate_dual_with_proposal(
            prop_2b,
            SD.DualCallbacks(
                eval_pi0=ep0_2b,
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=elin_2b,
                upgrade_nodes=upg_2b,
            ),
            cfg_2b,
            e_max=0.0,
        )
        self.assertTrue(res_2b.adapted)
        self.assertEqual(set(res_2b.r_ok_indices), {0, 6})
        self.assertEqual(res_2b.counts["gn_stop_q_rem_tol"], 1)
        self.assertEqual(res_2b.counts["gn_stop_not_improved"], 0)
        self.assertEqual(res_2b.counts["gn_stop_max_steps"], 1)
        evicted_diag = [d for d in res_2b.r_diagnostics if d.particle_index == 1][0]
        self.assertFalse(evicted_diag.in_final_r)
        self.assertEqual(evicted_diag.stop_reason, SD.STOP_NOT_IMPROVED)
        self.assertEqual(evicted_diag.q_rem_star, 0.55)

        # 3) Non-finite q_rem_star marks NL_MARGINAL_NONFINITE; unknown stop_reason raises ValueError:
        res_nf_q = SD.evaluate_dual_with_proposal(
            prop,
            SD.DualCallbacks(
                eval_pi0=lambda xs, obs: list(lins_1b),
                select_active=lambda idx, x, obs: ("ax_a",),
                eval_linear=lambda idxs, xs, act, obs: [lins_1b[gi] for gi in idxs],
                upgrade_nodes=lambda r_idxs, xs, act, obs: {
                    gi: SD.UpgradeEval(
                        True, lins_1b[gi], 0.0, 0.0, np.array([0.0]),
                        stop_reason=SD.STOP_Q_REM_TOL,
                        q_rem_star=(math.nan if gi == r_idxs[0] else 0.01),
                    )
                    for gi in r_idxs
                },
            ),
            cfg_1b,
            e_max=0.0,
        )
        self.assertEqual(res_nf_q.counts["trial_invalid_r_nonfinite"], 1)
        self.assertEqual(res_nf_q.counts["gn_stop_q_rem_tol"], 3)

        with self.assertRaises(ValueError):
            SD.evaluate_dual_with_proposal(
                prop,
                SD.DualCallbacks(
                    eval_pi0=lambda xs, obs: list(lins_1b),
                    select_active=lambda idx, x, obs: ("ax_a",),
                    eval_linear=lambda idxs, xs, act, obs: [lins_1b[gi] for gi in idxs],
                    upgrade_nodes=lambda r_idxs, xs, act, obs: {
                        gi: SD.UpgradeEval(True, lins_1b[gi], 0.0, 0.0, np.array([0.0]), stop_reason="unknown_reason")
                        for gi in r_idxs
                    },
                ),
                cfg_1b,
                e_max=0.0,
            )

        # 4) 12.2 第 2 条 line 951: all Batch 1 candidates failing select_active -> failed_physical_boundary, no Batch 2:
        sel_attempts: list[int] = []
        res_all_sel_fail = SD.evaluate_dual_with_proposal(
            prop_2b,
            SD.DualCallbacks(
                eval_pi0=lambda xs, obs: list(lin_b1),
                select_active=lambda idx, x, obs: (sel_attempts.append(idx) or None),
                eval_linear=lambda idxs, xs, act, obs: (_ for _ in ()).throw(AssertionError("eval_linear must not run")),
                upgrade_nodes=lambda r_idxs, xs, act, obs: (_ for _ in ()).throw(AssertionError("upgrade must not run")),
            ),
            cfg_2b,
            e_max=0.0,
        )
        self.assertEqual(len(sel_attempts), 6)
        self.assertEqual(res_all_sel_fail.counts["trial_invalid_active_select"], 6)
        self.assertEqual(res_all_sel_fail.counts["trial_invalid"], 6)
        self.assertFalse(res_all_sel_fail.adapted)
        self.assertTrue(res_all_sel_fail.failed_physical_boundary)
        self.assertEqual(res_all_sel_fail.evidence, -math.inf)
        self.assertIsNone(res_all_sel_fail.reference_particle_index)


if __name__ == "__main__":
    unittest.main()
