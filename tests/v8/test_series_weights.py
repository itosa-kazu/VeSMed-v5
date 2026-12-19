"""写法约定 t6r 0.1 (line 38), 第 9 节细则 7 (lines 832-835), 12.1 第 2/3 条 & 12.2 第 2 条 & 12.4 第 4/5 条：
同一检查（observation_id）多次读数的复合似然证据权 w_m = n_eff / n 单元测试。

全部测试均基于给定读数串与给定状态/解析矩阵的纯算式核对，不构造病例文件或病人叙事。
"""
from __future__ import annotations

import dataclasses
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

import _config
from test_laplace_glue import C_T6P, OB_T6P
from test_model_config import F, RULE, line_of, load as load_cfg_model, setting, without
from test_s12_axis import build_linear_model
from test_s12_layer1 import _load_obs_toy
from v8 import (
    absent,
    laplace_glue as G,
    likelihood as lk,
    model_config as MC,
    posterior,
    s12_axis as SA,
    s12_base as SB,
    s12_layer1 as L1,
    s12_search as S12S,
    s12_sweep as SW,
)


def _cfg_with(**overrides: float | int) -> MC.Config:
    base = _config.config()
    return dataclasses.replace(base, inference={**base.inference, **overrides})


def _state_for_t6p(a_x: float = 1.8, a_y: float = 0.8, a_b: float = -0.25) -> tuple[np.ndarray, np.ndarray]:
    y, present, found = absent.initial_state(C_T6P, {"a.x": a_x, "a.y": a_y})
    assert found == [], found
    ib = C_T6P.cells.index("a.b")
    y[ib], present[ib] = float(a_b), True
    return y, present


class TestSeriesWeightsFormulaAndSwitch(unittest.TestCase):
    """细则 7 算式、显式开关（无默认值）、单次读数逐位一致、同刻合一、远距渐近、手算 R 核对与 subset 重算。"""

    def test_explicit_weight_mode_required_with_no_default_and_config_validated(self):
        o = OB_T6P["n_lin"]
        readings = [(o, 0.0, 2.0, None)]

        # Missing weight_mode must fail with TypeError (no default allowed)
        with self.assertRaises(TypeError):
            G.Findings(C_T6P, readings)  # type: ignore[call-arg]

        # Invalid weight_mode values rejected by ValueError
        for bad_mode in ("", "new", "S12", "OLD", None, True, False, 1):
            with self.assertRaises(ValueError):
                G.Findings(C_T6P, readings, weight_mode=bad_mode, config=_config.config())  # type: ignore[arg-type]

        # s12 mode requires config with valid series_corr_floor in [0.0, 1.0) and series_corr_tau_h > 0
        with self.assertRaises(ValueError):
            G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12)
        with self.assertRaises(ValueError):
            G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=None)

        for bad_rho in (-1e-9, -0.5, 1.0, 1.2, math.nan, math.inf, True):
            with self.assertRaises(ValueError):
                G.Findings(
                    C_T6P,
                    readings,
                    weight_mode=G.WEIGHT_MODE_S12,
                    config=_cfg_with(series_corr_floor=bad_rho),
                    at_t0=_state_for_t6p(),
                )
        for bad_tau in (0.0, -1.0, math.nan, math.inf, False):
            with self.assertRaises(ValueError):
                G.Findings(
                    C_T6P,
                    readings,
                    weight_mode=G.WEIGHT_MODE_S12,
                    config=_cfg_with(series_corr_tau_h=bad_tau),
                    at_t0=_state_for_t6p(),
                )

        # posterior.FindingsSplit explicitly uses WEIGHT_MODE_OLD
        split_old = posterior.FindingsSplit(C_T6P, [(o, 0.0, 2.0, None), (o, 0.0, 2.5, None)])
        self.assertEqual(split_old.weight_mode, G.WEIGHT_MODE_OLD)
        np.testing.assert_array_equal(split_old.weights, np.ones(2, dtype=float))

    def test_single_reading_per_observation_is_bit_identical_to_old_mode(self):
        y0, pr0 = _state_for_t6p(1.8, 0.8, -0.25)
        y1, pr1 = _state_for_t6p(2.1, 0.5, 0.15)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)

        # Distinct observation_ids (every item read once, n = 1) across all observation / noise kinds
        readings = [
            (OB_T6P["n_load"], 0.0, 2.1, None),
            (OB_T6P["n_lin"], 4.0, 3.2, None),
            (OB_T6P["n_log_expb"], 0.0, 0.9, None),
            (OB_T6P["t_lin"], 4.0, 2.0, None),
            (OB_T6P["t_lin_r"], 0.0, 1.8, None),
            (OB_T6P["t_lin_rel"], 4.0, 8.5, None),
            (OB_T6P["t_log"], 0.0, 1.7, None),
            (OB_T6P["t_log_r"], 4.0, 0.0, None),
            (OB_T6P["t_log_expb"], 4.0, "<1.5", None),
            (OB_T6P["bin"], 0.0, "有", None),
            (OB_T6P["ord"], 4.0, "2+", None),
        ]
        cfg = _cfg_with(series_corr_floor=0.65, series_corr_tau_h=36.0, surprise_eps=0.0)
        f_old = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_s12 = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))

        np.testing.assert_array_equal(f_s12.weights, np.ones(len(readings), dtype=float))
        for o, _, _, _ in readings:
            self.assertEqual(f_s12.series[o.id], {"n": 1, "n_eff": 1.0, "weight": 1.0})

        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            each_old, tot_old, grad_old, rows_old = f_old.read(ys, prs, curv_mode, slopes=True)
            each_s12, tot_s12, grad_s12, rows_s12 = f_s12.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(each_s12, each_old))
            self.assertEqual(tot_s12, tot_old)
            self.assertTrue(np.array_equal(grad_s12, grad_old))
            self.assertEqual(len(rows_s12), len(rows_old))
            for rk_s12, rk_old in zip(rows_s12, rows_old):
                self.assertEqual(len(rk_s12), len(rk_old))
                for r_a, r_b in zip(rk_s12, rk_old):
                    self.assertTrue(np.array_equal(r_a, r_b))

        rd_old = f_old(ys, prs)
        rd_s12 = f_s12(ys, prs)
        self.assertEqual(rd_s12.logp, rd_old.logp)
        self.assertTrue(np.array_equal(rd_s12.grad, rd_old.grad))
        self.assertEqual(f_s12.value(ys, prs), f_old.value(ys, prs))
        self.assertTrue(np.array_equal(f_s12.each(ys, prs), f_old.each(ys, prs)))

        # Old mode with repeated observation_id stays bit-for-bit unweighted
        rep_readings = [(OB_T6P["n_lin"], 0.0, 2.2, None), (OB_T6P["n_lin"], 0.0, 2.8, None)]
        f_rep_old = G.Findings(C_T6P, rep_readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_0 = G.Findings(C_T6P, [rep_readings[0]], weight_mode=G.WEIGHT_MODE_OLD)
        f_1 = G.Findings(C_T6P, [rep_readings[1]], weight_mode=G.WEIGHT_MODE_OLD)
        ys1, prs1 = np.array([y0]), np.array([pr0])
        _, tot_ro, grad_ro, rows_ro = f_rep_old.read(ys1, prs1, G.CURVATURE_EXPECTED_FISHER)
        _, tot_0, grad_0, rows_0 = f_0.read(ys1, prs1, G.CURVATURE_EXPECTED_FISHER)
        _, tot_1, grad_1, rows_1 = f_1.read(ys1, prs1, G.CURVATURE_EXPECTED_FISHER)
        self.assertEqual(tot_ro, tot_0 + tot_1)
        self.assertTrue(np.array_equal(grad_ro, grad_0 + grad_1))
        self.assertTrue(np.array_equal(rows_ro[0][0], rows_0[0][0]))
        self.assertTrue(np.array_equal(rows_ro[0][1], rows_1[0][0]))

    def test_same_timestamp_duplicate_readings_collapse_to_one_effective_reading(self):
        y0, pr0 = _state_for_t6p(1.6, 0.8, -0.1)
        ys = np.array([y0])
        prs = np.array([pr0])
        o = OB_T6P["t_lin_rel"]
        cfg = _cfg_with(series_corr_floor=0.35, series_corr_tau_h=48.0)

        f_single = G.Findings(C_T6P, [(o, 3.0, 2.4, None)], weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))
        _, tot_1, grad_1, rows_ef_1 = f_single.read(ys, prs, G.CURVATURE_EXPECTED_FISHER)
        _, _, _, rows_po_1 = f_single.read(ys, prs, G.CURVATURE_POSITIVE_OBSERVED)
        H_ef_1 = rows_ef_1[0][0][:, None] @ rows_ef_1[0][0][None, :]
        H_po_1 = rows_po_1[0][0][:, None] @ rows_po_1[0][0][None, :]

        for n in (2, 3, 5, 10, 25):
            with self.subTest(n=n):
                f_dup = G.Findings(
                    C_T6P,
                    [(o, 3.0, 2.4, None)] * n,
                    weight_mode=G.WEIGHT_MODE_S12,
                    config=cfg,
                    at_t0=(y0, pr0),
                )
                st_info = f_dup.series[o.id]
                self.assertEqual(st_info["n"], n)
                # Regularized closed form for R = 1 1^T: n_eff = n / (n + 1e-9), within 1e-6 (in fact < 1e-9) of 1.0
                want_neff = float(n) / (float(n) + 1.0e-9)
                self.assertLess(abs(st_info["n_eff"] - 1.0), 1.0e-6)
                self.assertAlmostEqual(st_info["n_eff"], want_neff, places=13)
                self.assertAlmostEqual(st_info["weight"], want_neff / float(n), places=14)
                np.testing.assert_allclose(f_dup.weights, np.full(n, want_neff / float(n)), rtol=0, atol=1e-15)

                # n identical readings at the same timestamp sum to 1 effective reading in score, grad and curvature
                _, tot_n, grad_n, rows_ef_n = f_dup.read(ys, prs, G.CURVATURE_EXPECTED_FISHER)
                _, _, _, rows_po_n = f_dup.read(ys, prs, G.CURVATURE_POSITIVE_OBSERVED)
                R_ef_n = np.vstack(rows_ef_n[0])
                R_po_n = np.vstack(rows_po_n[0])
                self.assertAlmostEqual(tot_n, tot_1, delta=1e-8)
                np.testing.assert_allclose(grad_n, grad_1, rtol=1e-9, atol=1e-9)
                np.testing.assert_allclose(R_ef_n.T @ R_ef_n, H_ef_1, rtol=1e-9, atol=1e-9)
                np.testing.assert_allclose(R_po_n.T @ R_po_n, H_po_1, rtol=1e-9, atol=1e-9)

    def test_far_apart_long_series_n_eff_approaches_reciprocal_of_rho_inf(self):
        tau = 24.0
        step_h = 100.0 * tau  # exp(-100) ~ 3.7e-44 == 0 in float64 relative to rho, so R = rho * 1 1^T + (1 - rho) * I
        ns = (10, 50, 200, 800)
        for rho in (0.2, 0.5, 0.8):
            limit_neff = 1.0 / rho
            neffs: list[float] = []
            gaps: list[float] = []
            for n in ns:
                obs_times = [("obs_long", float(k) * step_h) for k in range(n)]
                weights, series = G.compute_series_weights(obs_times, rho_inf=rho, tau_h=tau)
                st = series["obs_long"]
                self.assertEqual(st["n"], n)
                # Unregularized closed form on R = rho * 1 1^T + (1 - rho) * I is n / (1 + (n - 1) * rho);
                # adding 1e-9 * I changes the eigenvalue on 1 from (1 + (n - 1) * rho) to (1 + (n - 1) * rho + 1e-9),
                # shifting n_eff by relative factor 1e-9 / (1 + (n - 1) * rho + 1e-9) <= 1e-9 (rtol=2e-9 covers ridge + float64 Cholesky).
                closed_neff = float(n) / (1.0 + float(n - 1) * rho)
                np.testing.assert_allclose(st["n_eff"], closed_neff, rtol=2.0e-9, atol=0.0)
                self.assertLess(st["n_eff"], limit_neff)
                np.testing.assert_allclose(weights, np.full(n, st["n_eff"] / float(n)), rtol=0.0, atol=1e-15)
                neffs.append(float(st["n_eff"]))
                gaps.append(limit_neff - float(st["n_eff"]))
            # Monotonically approaches 1 / rho_inf from below as n increases:
            for k in range(len(ns) - 1):
                self.assertLess(neffs[k], neffs[k + 1])
                self.assertGreater(gaps[k], gaps[k + 1])
            self.assertGreater(gaps[-1], 0.0)

        # Boundary rho_inf = 0.0 allowed by 0.1 (0.0 <= p < 1.0): closed form n / (1 + 0) = n, shifted by <= 1e-9 relatively
        w_zero, s_zero = G.compute_series_weights([("obs_ind", float(k) * 5000.0) for k in range(40)], 0.0, 10.0)
        np.testing.assert_allclose(s_zero["obs_ind"]["n_eff"], 40.0, rtol=2.0e-9, atol=0.0)
        np.testing.assert_allclose(w_zero, np.ones(40, dtype=float), rtol=2.0e-9, atol=0.0)

    def test_hand_calculated_R_and_n_eff_for_n2_and_n3_and_no_hardcoded_constants(self):
        o_a = OB_T6P["n_lin"]
        o_b = OB_T6P["t_log"]

        # 1) Hand-calculated 2x2: M = [[1 + eps, r], [r, 1 + eps]] -> n_eff = 2 / (1 + r + eps), w = 1 / (1 + r + eps)
        for rho, tau, t1, t2 in ((0.5, 72.0, -24.0, 48.0), (0.25, 18.0, -6.0, 30.0), (0.0, 12.0, 0.0, 6.0)):
            r12 = rho + (1.0 - rho) * math.exp(-abs(t1 - t2) / tau)
            want_neff_2 = 2.0 / (1.0 + r12 + 1.0e-9)
            want_w_2 = 1.0 / (1.0 + r12 + 1.0e-9)
            cfg = _cfg_with(series_corr_floor=rho, series_corr_tau_h=tau)
            f2 = G.Findings(
                C_T6P,
                [(o_a, t1, 1.5, None), (o_a, t2, 2.0, None)],
                weight_mode=G.WEIGHT_MODE_S12,
                config=cfg,
                at_t0=_state_for_t6p(),
            )
            self.assertAlmostEqual(f2.series[o_a.id]["n_eff"], want_neff_2, places=14)
            self.assertAlmostEqual(f2.series[o_a.id]["weight"], want_w_2, places=14)
            np.testing.assert_allclose(f2.weights, np.array([want_w_2, want_w_2]), rtol=0, atol=1e-15)

        # 2) Hand-calculated 3x3 unevenly spaced via explicit Cramer's rule / cofactor adjugate (no np.linalg in want):
        rho3, tau3 = 0.35, 24.0
        ts3 = (-10.0, 2.0, 50.0)
        d = 1.0 + 1.0e-9
        a = rho3 + (1.0 - rho3) * math.exp(-abs(ts3[0] - ts3[1]) / tau3)  # R_01
        b = rho3 + (1.0 - rho3) * math.exp(-abs(ts3[0] - ts3[2]) / tau3)  # R_02
        c = rho3 + (1.0 - rho3) * math.exp(-abs(ts3[1] - ts3[2]) / tau3)  # R_12
        # det([[d, a, b], [a, d, c], [b, c, d]]) = d^3 + 2 a b c - d (a^2 + b^2 + c^2)
        det_m = d * d * d + 2.0 * a * b * c - d * (a * a + b * b + c * c)
        # Co-factors of symmetric 3x3:
        c00 = d * d - c * c
        c11 = d * d - b * b
        c22 = d * d - a * a
        c01 = -(a * d - b * c)
        c02 = a * c - b * d
        c12 = -(c * d - a * b)
        want_neff_3 = (c00 + c11 + c22 + 2.0 * (c01 + c02 + c12)) / det_m
        want_w_3 = want_neff_3 / 3.0

        cfg3 = _cfg_with(series_corr_floor=rho3, series_corr_tau_h=tau3)
        f3 = G.Findings(
            C_T6P,
            [
                (o_a, ts3[0], 1.1, None),
                (o_b, 0.0, 1.8, None),
                (o_a, ts3[1], 1.4, None),
                (o_a, ts3[2], 1.9, None),
            ],
            weight_mode=G.WEIGHT_MODE_S12,
            config=cfg3,
            at_t0=_state_for_t6p(),
        )
        self.assertEqual(f3.series[o_a.id]["n"], 3)
        self.assertAlmostEqual(f3.series[o_a.id]["n_eff"], want_neff_3, places=14)
        self.assertAlmostEqual(f3.series[o_a.id]["weight"], want_w_3, places=14)
        self.assertEqual(f3.series[o_b.id], {"n": 1, "n_eff": 1.0, "weight": 1.0})
        np.testing.assert_allclose(f3.weights, np.array([want_w_3, 1.0, want_w_3, want_w_3]), rtol=0, atol=1e-14)

        # Changing config numbers changes weights (proving zero hardcoded 0.5 / 72.0):
        f3_alt = G.Findings(
            C_T6P,
            f3.readings,
            weight_mode=G.WEIGHT_MODE_S12,
            config=_cfg_with(series_corr_floor=0.75, series_corr_tau_h=120.0),
            at_t0=_state_for_t6p(),
        )
        self.assertLess(f3_alt.series[o_a.id]["n_eff"], f3.series[o_a.id]["n_eff"] - 0.3)

    def test_subset_recomputes_weights_on_remaining_readings_and_coarse_vs_all_differ(self):
        o_a = OB_T6P["n_lin"]
        o_b = OB_T6P["t_lin"]
        o_c = OB_T6P["bin"]
        cfg = _cfg_with(series_corr_floor=0.4, series_corr_tau_h=30.0)
        readings = [
            (o_a, 0.0, 1.2, None),
            (o_a, 10.0, 1.5, None),
            (o_a, 60.0, 1.9, None),
            (o_b, 0.0, 2.0, None),
            (o_b, 20.0, 2.5, None),
            (o_c, 10.0, "有", None),
        ]
        f_all = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=_state_for_t6p())

        # Drop middle reading (index 1) of o_a: o_a recomputes for (0.0, 60.0), while o_b and o_c stay identical
        keep = [0, 2, 3, 4, 5]
        f_sub = f_all.subset(keep)
        self.assertEqual(f_sub.weight_mode, G.WEIGHT_MODE_S12)
        self.assertEqual(f_sub.times, f_all.times)

        f_fresh_a = G.Findings(
            C_T6P,
            [(o_a, 0.0, 1.2, None), (o_a, 60.0, 1.9, None)],
            weight_mode=G.WEIGHT_MODE_S12,
            config=cfg,
            at_t0=_state_for_t6p(),
        )
        self.assertEqual(f_sub.series[o_a.id]["n"], 2)
        self.assertAlmostEqual(f_sub.series[o_a.id]["n_eff"], f_fresh_a.series[o_a.id]["n_eff"], places=15)
        self.assertAlmostEqual(f_sub.series[o_a.id]["weight"], f_fresh_a.series[o_a.id]["weight"], places=15)
        self.assertGreater(f_sub.series[o_a.id]["weight"], f_all.series[o_a.id]["weight"])
        # Unrelated series o_b and o_c are bit-for-bit unchanged (12.4 line 1067):
        self.assertEqual(f_sub.series[o_b.id], f_all.series[o_b.id])
        self.assertEqual(f_sub.series[o_c.id], f_all.series[o_c.id])

        # Drop another o_a reading so only 1 o_a reading remains -> weight returns to exact 1.0
        f_sub1 = f_sub.subset([1, 2, 3, 4])
        self.assertEqual(f_sub1.series[o_a.id], {"n": 1, "n_eff": 1.0, "weight": 1.0})
        self.assertEqual(float(f_sub1.weights[0]), 1.0)

        # Old mode subset preserves WEIGHT_MODE_OLD and all-1.0 weights
        f_old = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_old_sub = f_old.subset(keep)
        self.assertEqual(f_old_sub.weight_mode, G.WEIGHT_MODE_OLD)
        np.testing.assert_array_equal(f_old_sub.weights, np.ones(len(keep), dtype=float))

        # M_coarse vs M_all recomputation when a treatment starts at t0 = 0.0 h:
        dm, obs = build_linear_model(rates=False, with_tx=True)
        tx = [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 12.0}]
        rd_all = [
            (obs["obs_x"], -6.0, 1.0, None),
            (obs["obs_x"], 6.0, 1.4, None),  # after t_tx_first = 0.0 -> excluded from M_coarse
        ]
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, tx, [-6.0, 6.0]))
        sw = SW.sweep(dm, base, rd_all, dm.model.config)
        f_m_all = SA.make_findings(base, rd_all, config=dm.model.config)
        # In M_coarse, obs_x has n = 1 -> weight = 1.0; in M_all, obs_x has n = 2 -> weight < 1.0
        self.assertEqual(sw.coarse_weights, (1.0,))
        self.assertEqual(sw.coarse_series["obs_x"], {"n": 1, "n_eff": 1.0, "weight": 1.0})
        self.assertEqual(f_m_all.series["obs_x"]["n"], 2)
        self.assertLess(f_m_all.series["obs_x"]["weight"], 1.0)


class TestCurvatureModesAndLayer1Weights(unittest.TestCase):
    """两种曲率口径均乘 sqrt(w) 且 H >= I；第一层块残差和带权、逐条残差与审计 (3) 不带权；结果字典带 w / n_eff / n；键表 61。"""

    def test_both_curvature_modes_multiply_rows_by_sqrt_w_and_h_ax_at_least_identity(self):
        y0, pr0 = _state_for_t6p(1.5, 0.7, -0.2)
        y1, pr1 = _state_for_t6p(1.9, 1.1, 0.3)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)
        cfg = _cfg_with(series_corr_floor=0.45, series_corr_tau_h=40.0, surprise_eps=0.0)

        readings = [
            (OB_T6P["t_lin"], 0.0, 1.7, None),       # student_t inlier (I_pos > 0, I_ef != I_pos)
            (OB_T6P["t_lin"], 6.0, 30.0, None),      # student_t outlier (I_pos == 0, I_ef > 0)
            (OB_T6P["t_log_r"], 0.0, 0.0, None),     # log + resolution y <= 0 (I_pos == 0)
            (OB_T6P["t_log_r"], 6.0, 1.8, None),     # log + resolution inlier
            (OB_T6P["n_lin"], 0.0, 2.2, None),       # normal continuous
            (OB_T6P["n_lin"], 6.0, "<1.0", None),    # censored continuous
            (OB_T6P["bin"], 0.0, "有", None),        # binary
            (OB_T6P["bin"], 6.0, "没有", None),
            (OB_T6P["ord"], 0.0, "1+", None),        # ordinal
            (OB_T6P["ord"], 6.0, "2+", None),
        ]
        f_s12 = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))
        f_old = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_OLD)
        self.assertTrue(np.all((f_s12.weights > 0.0) & (f_s12.weights < 1.0)))

        # Build arbitrary sensitivity matrices S_k (n_cells x 3) to verify H = I + sum (R_tilde S)^T (R_tilde S) >= I
        rng = np.random.default_rng(20261218)
        S_by_k = [rng.normal(size=(C_T6P.n, 3)) for _ in f_s12.times]

        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            each_s12, tot_s12, grad_s12, rows_s12 = f_s12.read(ys, prs, curv_mode, slopes=True)
            each_old, _, _, rows_old = f_old.read(ys, prs, curv_mode, slopes=True)

            # each stays single-item unweighted loglik; Findings.read accumulates total in self.times order whereas
            # np.sum accumulates in reading-index order (float64 addition non-associativity at ~1 ULP -> rtol=1e-14),
            # while summing in the identical self.times order matches bit-for-bit:
            self.assertTrue(np.array_equal(each_s12, each_old))
            np.testing.assert_allclose(tot_s12, float(np.sum(f_s12.weights * each_s12)), rtol=1.0e-14, atol=0.0)

            # Verify gradient and every curvature row at each timestamp against w_m and sqrt(w_m)
            want_tot_time_order = 0.0
            H_mat = np.eye(3, dtype=float)
            for k, t in enumerate(f_s12.times):
                mine = [i for i, (_, ts, _) in enumerate(f_s12.items) if ts == t]
                st = lk.State(C_T6P, ys[k], prs[k], slopes=True, t=t)
                want_grad_k = np.zeros(C_T6P.n, dtype=float)
                self.assertEqual(len(rows_s12[k]), len(mine))
                for pos_in_k, idx_m in enumerate(mine):
                    o_m, _, r_m = f_s12.items[idx_m]
                    pred_m = lk.predict(o_m, st)
                    _, d_m = lk.loglik(o_m, pred_m, r_m)
                    slope_m = np.asarray(pred_m.slope, dtype=float)
                    w_m = float(f_s12.weights[idx_m])
                    sw_m = math.sqrt(w_m)
                    want_tot_time_order += w_m * float(each_s12[idx_m])
                    want_grad_k += (w_m * d_m) * slope_m
                    want_row = sw_m * rows_old[k][pos_in_k]
                    self.assertTrue(np.array_equal(rows_s12[k][pos_in_k], want_row))
                np.testing.assert_allclose(grad_s12[k], want_grad_k, rtol=0, atol=1e-14)
                Rk = np.vstack(rows_s12[k])
                RS = Rk @ S_by_k[k]
                H_mat = H_mat + RS.T @ RS
            self.assertEqual(tot_s12, want_tot_time_order)

            H_mat = 0.5 * (H_mat + H_mat.T)
            eigs = np.linalg.eigvalsh(H_mat)
            self.assertTrue(np.all(eigs >= 1.0 - 1e-12), (curv_mode, eigs))

    def test_layer1_block_sums_weighted_while_item_residuals_and_audit_stay_unweighted_and_json_fields(self):
        cells = [
            ("inflam.a", "signed", "balance", 0.0, "01_inflammation_immune.yaml"),
            ("resp.b", "signed", "balance", 0.0, "02_respiratory.yaml"),
            ("hepato.c", "signed", "balance", 0.0, "04_hepatobiliary_gi.yaml"),
        ]
        mech_yaml = (
            "derived:\n"
            "  - {name: d.ab, name_ja: 合, name_en: AB, unit: u, expr: \"inflam.a + resp.b\"}\n"
        )
        obs_yaml = (
            "module_id: obs_l1_w\n"
            "observations:\n"
            "  - {observation_id: obs_ab, name_ja: 観AB, name_en: ObsAB, kind: continuous, reads: d.ab, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_c, name_ja: 観C, name_en: ObsC, kind: continuous, reads: hepato.c, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
        )
        model, obs = _load_obs_toy(
            {"mechanisms/00_m.yaml": mech_yaml, "observations/01_obs.yaml": obs_yaml},
            cells=cells,
        )
        c = model.compiled
        cfg = dataclasses.replace(
            model.config,
            inference={
                **model.config.inference,
                "series_corr_floor": 0.5,
                "series_corr_tau_h": 72.0,
                "surprise_eps": 0.0,
                "dual_skip_high_residual_item_nats": 2.0,
                "audit_high_residual_nats": 3.0,
            },
        )
        # All state cells at 0.0 -> standard normal residual is r_m = 0.5 * y_m^2:
        # m=0: obs_ab @ 0.0 h, y = 2.2 -> unweighted r_0 = 2.42 (> 2.0!), while w_ab * r_0 ≈ 1.26 (< 2.0!)
        # m=1: obs_ab @ 12.0 h, y = 1.8 -> unweighted r_1 = 1.62 (<= 2.0, excluded from block_sums)
        # m=2: obs_ab @ 36.0 h, y = 3.0 -> unweighted r_2 = 4.50 (> 2.0 and > 3.0!)
        # m=3: obs_c  @ 0.0 h, y = 2.6 -> unweighted r_3 = 3.38 (> 2.0 and > 3.0!, n = 1 -> w_c = 1.0)
        readings = [
            (obs["obs_ab"], 0.0, 2.2, None),
            (obs["obs_ab"], 12.0, 1.8, None),
            (obs["obs_ab"], 36.0, 3.0, None),
            (obs["obs_c"], 0.0, 2.6, None),
        ]
        pt0 = SB.Point(0.0, np.zeros(c.n, dtype=float), np.ones(c.n, dtype=bool), None)
        findings = G.Findings(c, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=pt0)
        states = {0.0: pt0, 12.0: pt0, 36.0: pt0}

        # Old-mode findings rejected by analyze_layer1
        f_old = G.Findings(c, readings, weight_mode=G.WEIGHT_MODE_OLD)
        with self.assertRaises(ValueError):
            L1.analyze_layer1(model, f_old, states, cfg)

        want_r = np.array([0.5 * 2.2 ** 2, 0.5 * 1.8 ** 2, 0.5 * 3.0 ** 2, 0.5 * 2.6 ** 2], dtype=float)
        r_vec = L1.residuals(findings, states)
        np.testing.assert_allclose(r_vec, want_r, rtol=0, atol=1e-14)

        rep = L1.analyze_layer1(model, findings, states, cfg)
        np.testing.assert_allclose(rep.r, want_r, rtol=0, atol=1e-14)
        # Single-item threshold check uses unweighted r_m > 2.0 -> m=0 (2.42), m=2 (4.50), m=3 (3.38): count == 3!
        self.assertEqual(rep.above_threshold_count, 3)

        w_ab = float(findings.series["obs_ab"]["weight"])
        self.assertLess(w_ab, 0.55)
        self.assertLess(w_ab * want_r[0], 2.0)  # weighted r_0 is below 2.0, yet unweighted r_0 > 2.0 enters block_sums!
        want_blk_01_02 = (w_ab * want_r[0]) / 2.0 + (w_ab * want_r[2]) / 2.0
        want_blk_04 = 1.0 * want_r[3]
        self.assertAlmostEqual(rep.sums["01_inflammation_immune.yaml"], want_blk_01_02, places=14)
        self.assertAlmostEqual(rep.sums["02_respiratory.yaml"], want_blk_01_02, places=14)
        self.assertAlmostEqual(rep.sums["04_hepatobiliary_gi.yaml"], want_blk_04, places=14)

        # block_sums requires explicit weights (no default) and validates length, finiteness and > 0:
        with self.assertRaises(TypeError):
            L1.block_sums(want_r, rep.B, 2.0)  # type: ignore[call-arg]
        for bad_w in (
            None,
            True,
            np.ones(len(want_r) - 1, dtype=float),
            np.array([1.0, 0.0, 1.0, 1.0]),
            np.array([1.0, -0.2, 1.0, 1.0]),
            np.array([1.0, math.nan, 1.0, 1.0]),
            np.array([1.0, math.inf, 1.0, 1.0]),
        ):
            with self.assertRaises(ValueError):
                L1.block_sums(want_r, rep.B, 2.0, bad_w)  # type: ignore[arg-type]

        # Result JSON dict carries per-finding weight and per-observation (n, n_eff, weight)
        d_l1 = json.loads(json.dumps(rep.to_dict(), allow_nan=False))
        self.assertEqual(len(d_l1["findings"]), 4)
        for idx_m, item in enumerate(d_l1["findings"]):
            self.assertAlmostEqual(item["weight"], float(findings.weights[idx_m]), places=15)
            self.assertAlmostEqual(item["residual_nats"], float(want_r[idx_m]), places=14)
        self.assertEqual(set(d_l1["observation_series"].keys()), {"obs_ab", "obs_c"})
        self.assertEqual(d_l1["observation_series"]["obs_ab"]["n"], 3)
        self.assertAlmostEqual(
            d_l1["observation_series"]["obs_ab"]["n_eff"], findings.series["obs_ab"]["n_eff"], places=15
        )
        self.assertAlmostEqual(d_l1["observation_series"]["obs_ab"]["weight"], w_ab, places=15)
        self.assertEqual(d_l1["observation_series"]["obs_c"], {"n": 1, "n_eff": 1.0, "weight": 1.0})

        # Audit (3) on H* representative trajectory also uses unweighted r_m (4.50 and 3.38 > 3.0),
        # read directly from srch.audit fields (coarse_l1={} leaves single_unrefined_minus_refined=None):
        traj = SA.NodeTrajectory(
            0.0,
            36.0,
            np.array([0.0, 12.0, 36.0], dtype=float),
            np.zeros((3, c.n), dtype=float),
            np.ones((3, c.n), dtype=bool),
        )
        srch = S12S.run_single_search(
            h0=S12S.H0Outcome(valid=True, evidence=1.0, trajectory=traj),
            coarse_l1={},
            eval_single=lambda _did: (_ for _ in ()).throw(AssertionError("unreachable")),
            config=cfg,
            findings=findings,
        )
        self.assertEqual(srch.audit.best_key, ())
        self.assertAlmostEqual(srch.audit.max_residual_nats, 4.5, places=14)
        self.assertEqual(len(srch.audit.high_residuals), 2)
        self.assertEqual(
            [(it["observation_id"], it["t_h"]) for it in srch.audit.high_residuals],
            [("obs_ab", 36.0), ("obs_c", 0.0)],
        )
        self.assertAlmostEqual(srch.audit.high_residuals[0]["residual_nats"], 4.5, places=14)
        self.assertAlmostEqual(srch.audit.high_residuals[1]["residual_nats"], 3.38, places=14)

        # Coarse sweep JSON summary also carries m_coarse_weights, m_coarse_findings, and m_coarse_observation_series
        dm_sw, obs_sw = build_linear_model(rates=False)
        base_sw = SB.pre_base(
            dm_sw.model,
            dm_sw.model.config,
            SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [-12.0, 0.0]),
        )
        sw = SW.sweep(
            dm_sw,
            base_sw,
            [(obs_sw["obs_x"], -12.0, 0.5, None), (obs_sw["obs_x"], 0.0, 0.8, None), (obs_sw["obs_y"], 0.0, 1.0, None)],
            dm_sw.model.config,
        )
        # SweepResult requires coarse_weights and coarse_series (no defaults), and summary rejects length mismatch:
        with self.assertRaises(TypeError):
            SW.SweepResult(base_sw, sw.m_coarse, sw.diseases, sw.all_failed, sw.failures)  # type: ignore[call-arg]
        with self.assertRaises(ValueError) as cm_len:
            SW.summary(dataclasses.replace(sw, coarse_weights=(1.0,)))
        self.assertIn("1", str(cm_len.exception))
        self.assertIn("3", str(cm_len.exception))

        sw_sum = SW.summary(sw)
        sw_json = json.loads(
            json.dumps(
                {
                    k: sw_sum[k]
                    for k in ("m_coarse_weights", "m_coarse_findings", "m_coarse_observation_series")
                },
                allow_nan=False,
            )
        )
        self.assertEqual(len(sw_json["m_coarse_weights"]), 3)
        self.assertEqual(len(sw_json["m_coarse_findings"]), 3)
        self.assertEqual(sw_json["m_coarse_observation_series"]["obs_x"]["n"], 2)
        self.assertLess(sw_json["m_coarse_observation_series"]["obs_x"]["n_eff"], 2.0)
        self.assertEqual(sw_json["m_coarse_observation_series"]["obs_y"], {"n": 1, "n_eff": 1.0, "weight": 1.0})
        for idx_c, cf_item in enumerate(sw_json["m_coarse_findings"]):
            self.assertEqual(cf_item["weight"], sw_json["m_coarse_weights"][idx_c])

    def test_config_61_keys_and_out_of_domain_stops_by_file_line_key(self):
        self.assertEqual(MC.CONVENTION, "t6r")
        self.assertEqual((len(MC.KEYS["model_config"]), len(MC.KEYS["inference_config"])), (5, 61))
        for key in (
            "series_corr_floor",
            "series_corr_tau_h",
            "surprise_eps",
            "surprise_wide_log_sd",
            "surprise_wide_lin_mult",
        ):
            self.assertIn(key, MC.KEYS["inference_config"])

        bad_cases = (
            ("series_corr_floor", "-0.01", "实数，0.0 <= p < 1.0", "-0.01"),
            ("series_corr_floor", "1.0", "实数，0.0 <= p < 1.0", "1.0"),
            ("series_corr_tau_h", "0.0", "有限正实数（> 0）", "0.0"),
            ("surprise_eps", "-1e-6", "实数，0.0 <= p < 1.0", "-1e-06"),
            ("surprise_eps", "1", "实数，0.0 <= p < 1.0", "1"),
            ("surprise_wide_log_sd", "0", "有限正实数（> 0）", "0"),
            ("surprise_wide_lin_mult", "-2.5", "有限正实数（> 0）", "-2.5"),
        )
        for key, raw_val, kind, shown in bad_cases:
            with self.subTest(key=key, raw_val=raw_val):
                txt = setting(key, raw_val)
                ln = line_of(txt, key)
                want = f"{F}:{ln}: inference_config.{key}: 要写{kind}，读到的是 {shown}，超出定义域{RULE}"
                probs, m = load_cfg_model(txt)
                self.assertIsNone(m.compiled)
                self.assertEqual([p for p in probs if p.startswith(F)], [want])
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp) / "model"
                    root.mkdir()
                    (root / "model_config.yaml").write_bytes(txt.encode("utf-8"))
                    with self.assertRaises(MC.ConfigError) as cm:
                        MC.load(root)
                    self.assertEqual([p.text() for p in cm.exception.problems], [want])

        # Missing key stops by name too
        for key in ("series_corr_floor", "series_corr_tau_h", "surprise_eps", "surprise_wide_log_sd", "surprise_wide_lin_mult"):
            txt_miss = without(key)
            inf_ln = line_of(txt_miss, "inference_config")
            kind = MC.KEYS["inference_config"][key]
            want_miss = f"{F}:{inf_ln}: inference_config.{key}: 缺这个键（{kind}）{RULE}"
            probs_m, m_m = load_cfg_model(txt_miss)
            self.assertIsNone(m_m.compiled)
            self.assertEqual([p for p in probs_m if p.startswith(F)], [want_miss])


if __name__ == "__main__":
    unittest.main()
