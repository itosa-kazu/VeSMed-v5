"""写法约定 t6r 第 9 节细则 2（812–818 行）、细则 5 第 2 款（828–830 行）与第 12 节（920–922、939、966–967、972–977、981 行）：
新路（s12）连续量读数混合宽尾（意外扣分上限）单元测试。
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
from test_ask import case_file, toy_root
from test_laplace_glue import C_T6P, OB_T6P
from test_s12_axis import build_linear_model, set_cfg
from v8 import (
    absent,
    ask,
    disease as D,
    laplace_glue as G,
    likelihood as lk,
    model_config as MC,
    s12,
    s12_axis as SA,
    s12_base as SB,
    s12_layer1 as L1,
    s12_sweep as SW,
)


def _cfg_with(**overrides: float | int) -> MC.Config:
    base = _config.config()
    return dataclasses.replace(base, inference={**base.inference, **overrides})


def _state_t6p(a_x: float = 1.8, a_y: float = 0.8, a_b: float | None = -0.25) -> tuple[np.ndarray, np.ndarray]:
    y, present, found = absent.initial_state(C_T6P, {"a.x": a_x, "a.y": a_y})
    assert found == [], found
    if a_b is not None:
        ib = C_T6P.cells.index("a.b")
        y[ib], present[ib] = float(a_b), True
    return y, present


def _hand_norm_logpdf(z: float) -> float:
    return -0.5 * math.log(2.0 * math.pi) - 0.5 * z * z


def _hand_norm_logcdf(z: float) -> float:
    return math.log(0.5 * math.erfc(-z / math.sqrt(2.0)))


def _hand_norm_logsf(z: float) -> float:
    return math.log(0.5 * math.erfc(z / math.sqrt(2.0)))


def _hand_student_t_logpdf(nu: float, z: float) -> float:
    return (
        math.lgamma(0.5 * (nu + 1.0))
        - math.lgamma(0.5 * nu)
        - 0.5 * math.log(nu * math.pi)
        - 0.5 * (nu + 1.0) * math.log1p((z * z) / nu)
    )


def _hand_logaddexp(a: float, b: float) -> float:
    hi = a if a >= b else b
    lo = b if a >= b else a
    return hi + math.log1p(math.exp(lo - hi))


class TestHandCalculatedSingleMixture(unittest.TestCase):
    """手算小例：on: log 与 on: linear 未删失读数的 ln p_mix、导数、gamma 与有限差分，以及 binary / ordinal 不加宽尾。"""

    def test_uncensored_log_and_linear_hand_formulas_and_finite_differences(self):
        eps = 0.05
        wide_log_sd = 1.0
        wide_lin_mult = 10.0

        # 1) on: log 未删失读数（t_log：student_t, df=5.0, scale=0.2, 无 resolution，含雅可比 1/y；宽分布为对数正态）
        o_log = OB_T6P["t_log"]
        y_log = 2.6
        mu_log = 1.8
        mu0_log = 1.5
        rd_log = lk.reading(o_log, y_log)
        pred_log = lk.Prediction("continuous", mu_log, None)

        nu = 5.0
        s_log = 0.2
        z_log = (math.log(y_log) - math.log(mu_log)) / s_log
        dz_log = -1.0 / (mu_log * s_log)
        ln_p_model_log = _hand_student_t_logpdf(nu, z_log) - math.log(s_log) - math.log(y_log)
        d_model_log = (-(nu + 1.0) * z_log / (nu + z_log * z_log)) * dz_log

        zw_log = (math.log(y_log) - math.log(mu0_log)) / wide_log_sd
        ln_p_wide_log = _hand_norm_logpdf(zw_log) - math.log(wide_log_sd) - math.log(y_log)

        a_log = math.log1p(-eps) + ln_p_model_log
        b_log = math.log(eps) + ln_p_wide_log
        want_ln_mix_log = _hand_logaddexp(a_log, b_log)
        want_gamma_log = math.exp(a_log - want_ln_mix_log)
        want_d_mix_log = want_gamma_log * d_model_log

        got_ln_log, got_d_log, got_g_log = lk.loglik_mix(
            o_log, pred_log, rd_log, eps, mu0_log, wide_log_sd, wide_lin_mult
        )
        self.assertAlmostEqual(got_ln_log, want_ln_mix_log, places=14)
        self.assertAlmostEqual(got_g_log, want_gamma_log, places=14)
        self.assertAlmostEqual(got_d_log, want_d_mix_log, places=14)
        self.assertGreater(got_g_log, 0.0)
        self.assertLess(got_g_log, 1.0)

        # 中心差分步长取 h = 1e-5 * mu（近 eps_mach^(1/3) * mu ≈ 6e-6 * mu）：
        # 截断误差 ~(h / (mu * s))^2 / 6 ≈ 4e-10，双侧浮点相消误差 ~eps_mach * |f| / (h * |f'|) ≈ 8e-12，相对容差取 1e-7。
        h_log = 1.0e-5 * mu_log
        lp_hi_log, _, _ = lk.loglik_mix(
            o_log, lk.Prediction("continuous", mu_log + h_log, None), rd_log, eps, mu0_log, wide_log_sd, wide_lin_mult
        )
        lp_lo_log, _, _ = lk.loglik_mix(
            o_log, lk.Prediction("continuous", mu_log - h_log, None), rd_log, eps, mu0_log, wide_log_sd, wide_lin_mult
        )
        fd_log = (lp_hi_log - lp_lo_log) / (2.0 * h_log)
        np.testing.assert_allclose(got_d_log, fd_log, rtol=1.0e-7, atol=0.0)

        # 2) on: linear 未删失读数（n_lin：normal, scale=2.0, scale_rel=0.1；s0 严格在 mu0 处合成）
        o_lin = OB_T6P["n_lin"]
        y_lin = 145.0
        mu_lin = 120.0
        mu0_lin = 100.0
        rd_lin = lk.reading(o_lin, y_lin)
        pred_lin = lk.Prediction("continuous", mu_lin, None)

        s_mu = math.sqrt(2.0 ** 2 + (0.1 * mu_lin) ** 2)
        ds_mu = (0.1 ** 2) * mu_lin / s_mu
        z_lin = (y_lin - mu_lin) / s_mu
        dz_lin = -1.0 / s_mu - z_lin * ds_mu / s_mu
        ln_p_model_lin = _hand_norm_logpdf(z_lin) - math.log(s_mu)
        d_model_lin = (-z_lin) * dz_lin - ds_mu / s_mu

        s0_lin = math.sqrt(2.0 ** 2 + (0.1 * mu0_lin) ** 2)
        s_wide_lin = wide_lin_mult * s0_lin
        zw_lin = (y_lin - mu0_lin) / s_wide_lin
        ln_p_wide_lin = _hand_norm_logpdf(zw_lin) - math.log(s_wide_lin)

        a_lin = math.log1p(-eps) + ln_p_model_lin
        b_lin = math.log(eps) + ln_p_wide_lin
        want_ln_mix_lin = _hand_logaddexp(a_lin, b_lin)
        want_gamma_lin = math.exp(a_lin - want_ln_mix_lin)
        want_d_mix_lin = want_gamma_lin * d_model_lin

        got_ln_lin, got_d_lin, got_g_lin = lk.loglik_mix(
            o_lin, pred_lin, rd_lin, eps, mu0_lin, wide_log_sd, wide_lin_mult
        )
        self.assertAlmostEqual(got_ln_lin, want_ln_mix_lin, places=14)
        self.assertAlmostEqual(got_g_lin, want_gamma_lin, places=14)
        self.assertAlmostEqual(got_d_lin, want_d_mix_lin, places=14)
        self.assertGreater(got_g_lin, 0.0)
        self.assertLess(got_g_lin, 1.0)

        # 同上取 h = 1e-5 * mu = 1.2e-3：截断误差 ~(h / s(mu))^2 / 6 ≈ 1.6e-9，相消误差 ~6e-12，相对容差取 1e-7。
        h_lin = 1.0e-5 * mu_lin
        lp_hi_lin, _, _ = lk.loglik_mix(
            o_lin, lk.Prediction("continuous", mu_lin + h_lin, None), rd_lin, eps, mu0_lin, wide_log_sd, wide_lin_mult
        )
        lp_lo_lin, _, _ = lk.loglik_mix(
            o_lin, lk.Prediction("continuous", mu_lin - h_lin, None), rd_lin, eps, mu0_lin, wide_log_sd, wide_lin_mult
        )
        fd_lin = (lp_hi_lin - lp_lo_lin) / (2.0 * h_lin)
        np.testing.assert_allclose(got_d_lin, fd_lin, rtol=1.0e-7, atol=0.0)

        # 3) on: linear 无 scale_rel 的 student_t（t_lin：df=4.0, scale=0.6）：宽分布一律为正态 N(mu0, (10 * 0.6)^2)
        o_tlin = OB_T6P["t_lin"]
        y_tl, mu_tl, mu0_tl = 3.2, 1.9, 1.5
        rd_tl = lk.reading(o_tlin, y_tl)
        pred_tl = lk.Prediction("continuous", mu_tl, None)
        z_tl = (y_tl - mu_tl) / 0.6
        ln_pm_tl = _hand_student_t_logpdf(4.0, z_tl) - math.log(0.6)
        dm_tl = (-5.0 * z_tl / (4.0 + z_tl * z_tl)) * (-1.0 / 0.6)
        s_wide_tl = wide_lin_mult * 0.6
        ln_pw_tl = _hand_norm_logpdf((y_tl - mu0_tl) / s_wide_tl) - math.log(s_wide_tl)
        want_ln_tl = _hand_logaddexp(math.log1p(-eps) + ln_pm_tl, math.log(eps) + ln_pw_tl)
        want_g_tl = math.exp(math.log1p(-eps) + ln_pm_tl - want_ln_tl)
        got_ln_tl, got_d_tl, got_g_tl = lk.loglik_mix(
            o_tlin, pred_tl, rd_tl, eps, mu0_tl, wide_log_sd, wide_lin_mult
        )
        self.assertAlmostEqual(got_ln_tl, want_ln_tl, places=14)
        self.assertAlmostEqual(got_g_tl, want_g_tl, places=14)
        self.assertAlmostEqual(got_d_tl, want_g_tl * dm_tl, places=14)

        # 4) 带 resolution 舍入区间读数（t_lin_r, resolution=0.2）宽分布同样按区间概率计算，导数对有限差分
        o_res = OB_T6P["t_lin_r"]
        rd_res = lk.reading(o_res, 2.4)
        mu_res, mu0_res = 1.7, 1.5
        ln_pm_res, dm_res = lk.loglik(o_res, lk.Prediction("continuous", mu_res, None), rd_res)
        sw_res = wide_lin_mult * 0.6
        pw_res = 0.5 * (
            math.erfc(-(2.5 - mu0_res) / (sw_res * math.sqrt(2.0)))
            - math.erfc(-(2.3 - mu0_res) / (sw_res * math.sqrt(2.0)))
        )
        want_ln_res = _hand_logaddexp(math.log1p(-eps) + ln_pm_res, math.log(eps) + math.log(pw_res))
        want_g_res = math.exp(math.log1p(-eps) + ln_pm_res - want_ln_res)
        got_ln_res, got_d_res, got_g_res = lk.loglik_mix(
            o_res, lk.Prediction("continuous", mu_res, None), rd_res, eps, mu0_res, wide_log_sd, wide_lin_mult
        )
        self.assertAlmostEqual(got_ln_res, want_ln_res, places=14)
        self.assertAlmostEqual(got_g_res, want_g_res, places=14)
        self.assertAlmostEqual(got_d_res, want_g_res * dm_res, places=14)
        # 同上取 h = 1e-5 * mu：截断误差 ~(h / s)^2 / 6 ≈ 1.3e-10，相消误差 ~1.5e-11，相对容差取 1e-7。
        h_r = 1.0e-5 * mu_res
        hi_r = lk.loglik_mix(
            o_res, lk.Prediction("continuous", mu_res + h_r, None), rd_res, eps, mu0_res, wide_log_sd, wide_lin_mult
        )[0]
        lo_r = lk.loglik_mix(
            o_res, lk.Prediction("continuous", mu_res - h_r, None), rd_res, eps, mu0_res, wide_log_sd, wide_lin_mult
        )[0]
        np.testing.assert_allclose(got_d_res, (hi_r - lo_r) / (2.0 * h_r), rtol=1.0e-7, atol=0.0)

        # 5) binary 与 ordinal 不加宽尾：gamma 恒为 1.0，分与导数和 loglik 逐位相同
        y_st, pr_st = _state_t6p(1.6, 0.9, -0.2)
        st = lk.State(C_T6P, y_st, pr_st, slopes=True)
        for oid, raw in (("bin", "有"), ("bin", "没有"), ("ord", "none"), ("ord", "2+")):
            o_bo = OB_T6P[oid]
            pred_bo = lk.predict(o_bo, st)
            rd_bo = lk.reading(o_bo, raw)
            want_ll, want_d = lk.loglik(o_bo, pred_bo, rd_bo)
            got_ll, got_d, got_g = lk.loglik_mix(o_bo, pred_bo, rd_bo, eps, None, wide_log_sd, wide_lin_mult)
            self.assertEqual(got_ll, want_ll)
            self.assertEqual(got_d, want_d)
            self.assertEqual(got_g, 1.0)


class TestSurpriseFloorOutliersAndCensored(unittest.TestCase):
    """离谱读数的扣分下界：未删失（log、linear）与删失（< x、> x）在几十到上百个噪声尺度外单调降并趋近 ln eps + ln p_wide。"""

    def test_uncensored_log_and_linear_monotone_and_bounded_by_hand_wide_floor(self):
        eps = 0.05
        wide_log_sd = 1.0
        wide_lin_mult = 10.0

        # 1) on: linear（n_load: normal, scale=0.3）
        o_lin = OB_T6P["n_load"]
        y_lin, mu0_lin, s_lin = 2.1, 1.5, 0.3
        rd_lin = lk.reading(o_lin, y_lin)
        s_wide_lin = wide_lin_mult * s_lin
        zw_lin = (y_lin - mu0_lin) / s_wide_lin
        floor_lin = math.log(eps) + _hand_norm_logpdf(zw_lin) - math.log(s_wide_lin)

        ks = (0.0, 1.0, 3.0, 10.0, 30.0, 60.0, 100.0, 200.0)
        for sign in (1.0, -1.0):
            vals: list[float] = []
            gammas: list[float] = []
            for k in ks:
                mu = y_lin + sign * k * s_lin
                lp, _, gm = lk.loglik_mix(
                    o_lin, lk.Prediction("continuous", mu, None), rd_lin, eps, mu0_lin, wide_log_sd, wide_lin_mult
                )
                self.assertTrue(math.isfinite(lp))
                self.assertGreaterEqual(lp, floor_lin)
                vals.append(lp)
                gammas.append(gm)
            for a, b in zip(vals, vals[1:]):
                self.assertGreaterEqual(a, b)
            self.assertGreater(vals[0], vals[3])
            self.assertGreater(vals[2], vals[4])
            self.assertAlmostEqual(vals[-1], floor_lin, places=14)
            self.assertAlmostEqual(gammas[-1], 0.0, places=14)

        # 2) on: log（n_log_expb: normal, on: log, scale=0.2；以及 t_log: student_t, df=5.0, on: log, scale=0.2）
        y_log, mu0_log, s_log = 2.4, 1.5, 0.2
        zw_log = (math.log(y_log) - math.log(mu0_log)) / wide_log_sd
        floor_log = math.log(eps) + _hand_norm_logpdf(zw_log) - math.log(wide_log_sd) - math.log(y_log)

        for oid, ks_log in (
            ("n_log_expb", (0.0, 1.0, 3.0, 10.0, 30.0, 60.0, 100.0, 200.0)),
            ("t_log", (0.0, 1.0, 5.0, 20.0, 50.0, 100.0, 300.0)),
        ):
            o_lg = OB_T6P[oid]
            rd_lg = lk.reading(o_lg, y_log)
            for sign in (1.0, -1.0):
                vals_lg: list[float] = []
                for k in ks_log:
                    mu = y_log * math.exp(sign * k * s_log)
                    lp, _, _ = lk.loglik_mix(
                        o_lg, lk.Prediction("continuous", mu, None), rd_lg, eps, mu0_log, wide_log_sd, wide_lin_mult
                    )
                    self.assertTrue(math.isfinite(lp))
                    self.assertGreaterEqual(lp, floor_log)
                    vals_lg.append(lp)
                for a, b in zip(vals_lg, vals_lg[1:]):
                    self.assertGreaterEqual(a, b)
                self.assertGreater(vals_lg[0], vals_lg[3])
                mu_last = y_log * math.exp(sign * ks_log[-1] * s_log)
                z_last = (math.log(y_log) - math.log(mu_last)) / s_log
                if o_lg.noise.family == "student_t":
                    ln_pm_last = (
                        _hand_student_t_logpdf(float(o_lg.noise.df), z_last) - math.log(s_log) - math.log(y_log)
                    )
                else:
                    ln_pm_last = _hand_norm_logpdf(z_last) - math.log(s_log) - math.log(y_log)
                a_last = math.log1p(-eps) + ln_pm_last
                want_last = _hand_logaddexp(a_last, floor_log)
                want_model_contrib = math.log1p(math.exp(a_last - floor_log))
                self.assertAlmostEqual(vals_lg[-1], want_last, places=14)
                self.assertAlmostEqual(vals_lg[-1] - floor_log, want_model_contrib, places=14)

    def test_censored_below_and_above_log_and_linear_monotone_and_bounded_by_hand_wide_tail(self):
        eps = 0.05
        wide_log_sd = 1.0
        wide_lin_mult = 10.0
        ks = (-2.0, 0.0, 2.0, 10.0, 30.0, 60.0, 100.0, 200.0)

        # 1) on: linear 删失读数（n_load: normal, scale=0.3）: "< 2.0" 与 "> 2.0"
        o_lin = OB_T6P["n_load"]
        x_lin, mu0_lin, s_lin = 2.0, 1.5, 0.3
        s_wide_lin = wide_lin_mult * s_lin
        zw_lin = (x_lin - mu0_lin) / s_wide_lin

        floor_lin_below = math.log(eps) + _hand_norm_logcdf(zw_lin)
        rd_lin_below = lk.reading(o_lin, f"<{x_lin}")
        vals_lb: list[float] = []
        for k in ks:
            mu = x_lin + k * s_lin  # k 越大，预测越远离 <= x_lin 一侧
            lp, _, _ = lk.loglik_mix(
                o_lin, lk.Prediction("continuous", mu, None), rd_lin_below, eps, mu0_lin, wide_log_sd, wide_lin_mult
            )
            self.assertGreaterEqual(lp, floor_lin_below)
            vals_lb.append(lp)
        for a, b in zip(vals_lb, vals_lb[1:]):
            self.assertGreaterEqual(a, b)
        self.assertGreater(vals_lb[0], vals_lb[3])
        self.assertAlmostEqual(vals_lb[-1], floor_lin_below, places=14)

        floor_lin_above = math.log(eps) + _hand_norm_logsf(zw_lin)
        rd_lin_above = lk.reading(o_lin, f">{x_lin}")
        vals_la: list[float] = []
        for k in ks:
            mu = x_lin - k * s_lin  # k 越大，预测越远离 >= x_lin 一侧
            lp, _, _ = lk.loglik_mix(
                o_lin, lk.Prediction("continuous", mu, None), rd_lin_above, eps, mu0_lin, wide_log_sd, wide_lin_mult
            )
            self.assertGreaterEqual(lp, floor_lin_above)
            vals_la.append(lp)
        for a, b in zip(vals_la, vals_la[1:]):
            self.assertGreaterEqual(a, b)
        self.assertGreater(vals_la[0], vals_la[3])
        self.assertAlmostEqual(vals_la[-1], floor_lin_above, places=14)

        # 2) on: log 删失读数（n_log_expb: normal, on: log, scale=0.2）: "< 1.8" 与 "> 1.8"
        o_log = OB_T6P["n_log_expb"]
        x_log, mu0_log, s_log = 1.8, 1.5, 0.2
        zw_log = (math.log(x_log) - math.log(mu0_log)) / wide_log_sd

        floor_log_below = math.log(eps) + _hand_norm_logcdf(zw_log)
        rd_log_below = lk.reading(o_log, f"<{x_log}")
        vals_gb: list[float] = []
        for k in ks:
            mu = x_log * math.exp(k * s_log)
            lp, _, _ = lk.loglik_mix(
                o_log, lk.Prediction("continuous", mu, None), rd_log_below, eps, mu0_log, wide_log_sd, wide_lin_mult
            )
            self.assertGreaterEqual(lp, floor_log_below)
            vals_gb.append(lp)
        for a, b in zip(vals_gb, vals_gb[1:]):
            self.assertGreaterEqual(a, b)
        self.assertGreater(vals_gb[0], vals_gb[3])
        self.assertAlmostEqual(vals_gb[-1], floor_log_below, places=14)

        floor_log_above = math.log(eps) + _hand_norm_logsf(zw_log)
        rd_log_above = lk.reading(o_log, f">{x_log}")
        vals_ga: list[float] = []
        for k in ks:
            mu = x_log * math.exp(-k * s_log)
            lp, _, _ = lk.loglik_mix(
                o_log, lk.Prediction("continuous", mu, None), rd_log_above, eps, mu0_log, wide_log_sd, wide_lin_mult
            )
            self.assertGreaterEqual(lp, floor_log_above)
            vals_ga.append(lp)
        for a, b in zip(vals_ga, vals_ga[1:]):
            self.assertGreaterEqual(a, b)
        self.assertGreater(vals_ga[0], vals_ga[3])
        self.assertAlmostEqual(vals_ga[-1], floor_log_above, places=14)


class TestEpsZeroAndOldPathBitIdentity(unittest.TestCase):
    """eps = 0 时混合函数与 Findings.read 和不加宽尾逐位相同；old 开关与 loglik 改前改后逐位相同。"""

    def test_eps_zero_loglik_mix_and_s12_findings_read_are_bit_identical_to_unmixed(self):
        y0, pr0 = _state_t6p(1.7, 0.85, -0.2)
        y1, pr1 = _state_t6p(2.3, 0.55, 0.3)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)
        st0 = lk.State(C_T6P, y0, pr0, slopes=True)

        # 1) 单条 loglik_mix 在 eps = 0.0 时与 loglik 逐位相同
        single_checks = [
            ("n_load", 2.4, 1.5),
            ("n_lin", 180.0, 120.0),
            ("n_lin", "<50.0", 120.0),
            ("n_lin", ">250.0", 120.0),
            ("t_lin", 25.0, 1.7),
            ("t_lin_r", 1.8, 1.7),
            ("t_log", 3.1, 1.7),
            ("t_log_r", 0.0, 1.7),
            ("t_log_expb", "<0.9", 0.8),
            ("bin", "有", None),
            ("ord", "2+", None),
        ]
        for oid, raw, mu0 in single_checks:
            o = OB_T6P[oid]
            pred = lk.predict(o, st0)
            rd = lk.reading(o, raw)
            ll_orig, d_orig = lk.loglik(o, pred, rd)
            ll_mix, d_mix, gamma = lk.loglik_mix(o, pred, rd, 0.0, mu0, 1.0, 10.0)
            self.assertEqual(ll_mix, ll_orig, oid)
            self.assertEqual(d_mix, d_orig, oid)
            self.assertEqual(gamma, 1.0, oid)

        # 2) s12 Findings 在 surprise_eps = 0.0 且每项 1 条（w_m = 1）时与 WEIGHT_MODE_OLD 逐位相同
        cfg_eps0 = _cfg_with(surprise_eps=0.0, surprise_wide_log_sd=1.0, surprise_wide_lin_mult=10.0)
        distinct_readings = [
            (OB_T6P["n_load"], 0.0, 2.5, None),
            (OB_T6P["n_lin"], 4.0, 260.0, None),
            (OB_T6P["t_lin"], 0.0, 15.0, None),
            (OB_T6P["t_lin_r"], 4.0, 2.0, None),
            (OB_T6P["t_log"], 0.0, 4.2, None),
            (OB_T6P["t_log_r"], 4.0, 0.0, None),
            (OB_T6P["n_log_expb"], 0.0, ">1.2", None),
            (OB_T6P["bin"], 0.0, "有", None),
            (OB_T6P["ord"], 4.0, "1+", None),
        ]
        f_old = G.Findings(C_T6P, distinct_readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_s12_0 = G.Findings(C_T6P, distinct_readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg_eps0, at_t0=(y0, pr0))
        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            e_old, tot_old, g_old, r_old = f_old.read(ys, prs, curv_mode, slopes=True)
            e_0, tot_0, g_0, r_0 = f_s12_0.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(e_0, e_old))
            self.assertEqual(tot_0, tot_old)
            self.assertTrue(np.array_equal(g_0, g_old))
            for rk_0, rk_old in zip(r_0, r_old):
                self.assertEqual(len(rk_0), len(rk_old))
                for ra, rb in zip(rk_0, rk_old):
                    self.assertTrue(np.array_equal(ra, rb))

        # 3) s12 Findings 在 surprise_eps = 0.0 且含同 observation_id 多次读数（w_m < 1）时，与改前带权无宽尾算式逐位相同
        rep_readings = [
            (OB_T6P["t_lin"], 0.0, 1.9, None),
            (OB_T6P["t_lin"], 4.0, 18.0, None),
            (OB_T6P["n_lin"], 0.0, 110.0, None),
            (OB_T6P["n_lin"], 4.0, "<80.0", None),
        ]
        f_rep_0 = G.Findings(C_T6P, rep_readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg_eps0, at_t0=(y0, pr0))
        f_rep_old = G.Findings(C_T6P, rep_readings, weight_mode=G.WEIGHT_MODE_OLD)
        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            e_r0, tot_r0, g_r0, rows_r0 = f_rep_0.read(ys, prs, curv_mode, slopes=True)
            e_ro, _, _, rows_ro = f_rep_old.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(e_r0, e_ro))
            want_tot = 0.0
            for k, t_val in enumerate(f_rep_0.times):
                mine = [i for i, (_, ts, _) in enumerate(f_rep_0.items) if ts == t_val]
                st_k = lk.State(C_T6P, ys[k], prs[k], slopes=True, t=t_val)
                want_gk = np.zeros(C_T6P.n, dtype=float)
                for pos, idx_m in enumerate(mine):
                    om, _, rm = f_rep_0.items[idx_m]
                    pm = lk.predict(om, st_k)
                    vm, dm_val = lk.loglik(om, pm, rm)
                    wm = float(f_rep_0.weights[idx_m])
                    swm = float(f_rep_0._sqrt_weights[idx_m])
                    want_tot += wm * vm
                    want_gk += (wm * dm_val) * np.asarray(pm.slope, dtype=float)
                    self.assertTrue(np.array_equal(rows_r0[k][pos], swm * rows_ro[k][pos]))
                self.assertTrue(np.array_equal(g_r0[k], want_gk))
            self.assertEqual(tot_r0, want_tot)

    def test_old_path_loglik_findings_and_ask_cli_bit_identical(self):
        # 1) likelihood.loglik 与独立原式逐位核对，且 WEIGHT_MODE_OLD 的 Findings 不受宽尾配置影响
        y0, pr0 = _state_t6p(1.5, 0.9, -0.3)
        ys = np.array([y0])
        prs = np.array([pr0])
        readings = [
            (OB_T6P["n_load"], 0.0, 9.5, None),
            (OB_T6P["t_log"], 0.0, 8.0, None),
            (OB_T6P["n_lin"], 0.0, "<30.0", None),
            (OB_T6P["bin"], 0.0, "有", None),
            (OB_T6P["ord"], 0.0, "3+", None),
        ]
        f_old_a = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_old_b = G.Findings(
            C_T6P,
            readings,
            weight_mode=G.WEIGHT_MODE_OLD,
            config=_cfg_with(surprise_eps=0.45, surprise_wide_log_sd=3.0, surprise_wide_lin_mult=50.0),
        )
        st = lk.State(C_T6P, y0, pr0, slopes=True, t=0.0)
        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            ea, ta, ga, ra = f_old_a.read(ys, prs, curv_mode, slopes=True)
            eb, tb, gb, rb = f_old_b.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(ea, eb))
            self.assertEqual(ta, tb)
            self.assertTrue(np.array_equal(ga, gb))
            want_tot = 0.0
            want_g = np.zeros(C_T6P.n, dtype=float)
            for idx_m, (o, _, r_obj) in enumerate(f_old_a.items):
                pred = lk.predict(o, st)
                v, d = lk.loglik(o, pred, r_obj)
                slope = np.asarray(pred.slope, dtype=float)
                self.assertEqual(ea[idx_m], v)
                want_tot += v
                want_g += d * slope
                want_row = G.information_row(o, pred, r_obj, slope, curv_mode)
                self.assertTrue(np.array_equal(ra[0][idx_m], want_row))
                self.assertTrue(np.array_equal(rb[0][idx_m], want_row))
            self.assertEqual(ta, want_tot)
            self.assertTrue(np.array_equal(ga[0], want_g))

        # 2) 旧路 CLI (--search old) 在改 surprise_eps 前后产出的 log_evidence 与后验逐位一致
        with tempfile.TemporaryDirectory() as tmp:
            root_0 = toy_root(Path(tmp) / "m0")
            cfg_p0 = root_0 / "model_config.yaml"
            cfg_p0.write_text(set_cfg(cfg_p0.read_text(encoding="utf-8"), surprise_eps=0.0), encoding="utf-8")

            root_25 = toy_root(Path(tmp) / "m25")
            cfg_p25 = root_25 / "model_config.yaml"
            cfg_p25.write_text(set_cfg(cfg_p25.read_text(encoding="utf-8"), surprise_eps=0.25), encoding="utf-8")

            cpath = case_file(tmp)
            out_0 = Path(tmp) / "out_old_0"
            out_25 = Path(tmp) / "out_old_25"
            rc0 = ask.main(
                [
                    str(cpath),
                    str(root_0),
                    "--out",
                    str(out_0),
                    "--search",
                    "old",
                    "--people",
                    "4",
                    "--audit-budget",
                    "4",
                    "--ahead-h",
                    "6",
                ]
            )
            rc25 = ask.main(
                [
                    str(cpath),
                    str(root_25),
                    "--out",
                    str(out_25),
                    "--search",
                    "old",
                    "--people",
                    "4",
                    "--audit-budget",
                    "4",
                    "--ahead-h",
                    "6",
                ]
            )
            self.assertEqual(rc0, 0)
            self.assertEqual(rc25, 0)
            res0 = json.loads((out_0 / "result.json").read_text(encoding="utf-8"))
            res25 = json.loads((out_25 / "result.json").read_text(encoding="utf-8"))

        self.assertEqual(res0["posterior"], res25["posterior"])


class TestWideSkipAndResultJson(unittest.TestCase):
    """on: log 且 mu0 <= 0 或非有限时跳过宽尾并计数；t0 不可算或 linear 非有限的临时读法计数；写入 result.json。"""

    def test_skip_wide_when_log_mu0_nonpositive_or_nonfinite_and_result_json_keys(self):
        # t0 状态：a.b 缺席（absent -> ln 0 = -inf -> t_log_expb 的 mu0 = exp(-inf) = 0.0 <= 0，跳过宽尾）
        y_t0, pr_t0 = _state_t6p(1.5, 0.8, a_b=None)
        self.assertFalse(bool(pr_t0[C_T6P.cells.index("a.b")]))
        # t = 4.0 h 评价状态：病后 a.b 在场（a.b = 0.2 -> exp(0.2) > 0），预测完全可算
        y_eval, pr_eval = _state_t6p(1.5, 0.8, a_b=0.2)
        ys = np.array([y_eval])
        prs = np.array([pr_eval])

        cfg = _cfg_with(surprise_eps=0.05, surprise_wide_log_sd=1.0, surprise_wide_lin_mult=10.0)
        readings = [
            (OB_T6P["t_log_expb"], 4.0, 12.0, None),   # mu0 = 0.0 -> 跳过宽尾，gamma = 1
            (OB_T6P["n_log_expb"], 4.0, 9.0, None),    # mu0 = 0.0 -> 跳过宽尾，gamma = 1
            (OB_T6P["t_log"], 4.0, 12.0, None),        # mu0 = 1.5 > 0 -> 正常加宽尾，gamma < 1
        ]
        f = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y_t0, pr_t0))
        self.assertEqual(f.mu0, (None, None, 1.5))
        self.assertEqual(f.surprise_wide_skipped_count, 2)
        self.assertEqual(f.surprise_wide_skipped_observation_ids, ("t_log_expb", "n_log_expb"))
        self.assertEqual(f.surprise_wide_uncomputable_count, 0)

        st_eval = lk.State(C_T6P, y_eval, pr_eval, slopes=True, t=4.0)
        each, _, grad, rows = f.read(ys, prs, G.CURVATURE_EXPECTED_FISHER, slopes=True)

        # 前两条跳过宽尾：单条分、梯度、曲率行与 loglik（gamma = 1）逐位一致
        for idx_skip in (0, 1):
            o_s, _, r_s = f.items[idx_skip]
            pred_s = lk.predict(o_s, st_eval)
            want_ll, _ = lk.loglik(o_s, pred_s, r_s)
            self.assertEqual(each[idx_skip], want_ll)
            self.assertTrue(
                np.array_equal(
                    rows[0][idx_skip],
                    G.information_row(o_s, pred_s, r_s, np.asarray(pred_s.slope, dtype=float), G.CURVATURE_EXPECTED_FISHER),
                )
            )
            # 直接对 loglik_mix 传入 mu0 <= 0 或非有限数，同样返回 gamma = 1.0 与 ln p_model
            for bad_mu0 in (0.0, -2.5, -math.inf, math.nan):
                ll_b, d_b, g_b = lk.loglik_mix(o_s, pred_s, r_s, 0.05, bad_mu0, 1.0, 10.0)
                self.assertEqual((ll_b, d_b, g_b), (*lk.loglik(o_s, pred_s, r_s), 1.0))

        # 第三条 mu0 = 1.5 > 0：确实混入宽尾（分严格高于纯 student_t 模型分）
        o_ok, _, r_ok = f.items[2]
        pred_ok = lk.predict(o_ok, st_eval)
        ll_unmixed_ok, d_unmixed_ok = lk.loglik(o_ok, pred_ok, r_ok)
        self.assertGreater(each[2], ll_unmixed_ok)
        _, d_mix_ok, g_ok = lk.loglik_mix(o_ok, pred_ok, r_ok, 0.05, 1.5, 1.0, 10.0)
        self.assertLess(g_ok, 0.5)
        want_grad_total = (
            lk.loglik(f.items[0][0], lk.predict(f.items[0][0], st_eval), f.items[0][2])[1]
            * np.asarray(lk.predict(f.items[0][0], st_eval).slope, dtype=float)
            + lk.loglik(f.items[1][0], lk.predict(f.items[1][0], st_eval), f.items[1][2])[1]
            * np.asarray(lk.predict(f.items[1][0], st_eval).slope, dtype=float)
            + d_mix_ok * np.asarray(pred_ok.slope, dtype=float)
        )
        np.testing.assert_allclose(grad[0], want_grad_total, rtol=0.0, atol=1e-14)

        # 端到端核对 s12.run 写入 result.json 的跳过宽尾键（含 on: log mu0 <= 0 与临时读法 t0 式子越界两类）
        with tempfile.TemporaryDirectory() as tmp:
            from _model import Model

            root = Path(tmp) / "model"
            # d.x 在病前 t0 处为 -0.5（<= 0），就诊后治疗 raise_x 在 [0, 6] h 将 d.x 推升至 t = 4 h 处的 +1.5（> 0）：
            # - obs_x_log（on: log, reads: d.x）在 mu_pre(t0) 上 mu0 = -0.5 <= 0 -> 计入 skipped_log_nonpositive_or_nonfinite_mu0
            # - obs_ln_x（on: linear, expr: "ln(d.x)"）在 mu_pre(t0) 上因 ln(-0.5) 越界算不出 -> 计入临时读法 skipped_t0_uncomputable_or_linear_nonfinite_mu0
            # - obs_x（on: linear, reads: d.x）在 mu_pre(t0) 上 mu0 = -0.5 有限 -> 正常加宽尾
            m = Model()
            m.cells.append("  - {name: d.x, name_ja: X, name_en: X, unit: u, scale: signed, category: balance}\n")
            m.pops.append("    - {name: d.x, mean: -0.5, sd: 0.0, loadings: {ax_a: 0.2}}\n")
            m.bg(
                "background_inputs:\n"
                "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary, prior: {link: constant, probability: 0.5}}\n",
                "background_mechanisms/00_in.yaml",
            )
            m.files["treatments/tx.yaml"] = (
                "module_id: tx_up\n"
                "treatments:\n"
                "  - {treatment_id: raise_x, name_ja: 昇X, name_en: RaiseX, mode: continuous, default_route: iv}\n"
                "variables_written: [d.x]\n"
                "fluxes:\n"
                "  - {target: d.x, role: signed_rate, source: input.raise_x, kernel: linear, weight: 0.5}\n"
            )
            m.files["observations/obs.yaml"] = (
                "module_id: obs_skip_json\n"
                "observations:\n"
                "  - {observation_id: obs_x_log, name_ja: 対X, name_en: LogX, kind: continuous,\n"
                "     reads: d.x, unit: u, noise: {family: normal, on: log, scale: 0.3}}\n"
                "  - {observation_id: obs_ln_x, name_ja: 式対X, name_en: ExprLnX, kind: continuous,\n"
                "     expr: \"ln(d.x)\", unit: u, noise: {family: normal, on: linear, scale: 0.4}}\n"
                "  - {observation_id: obs_x, name_ja: 観X, name_en: ObsX, kind: continuous, reads: d.x, unit: u,\n"
                "     noise: {family: normal, on: linear, scale: 0.5}}\n"
            )
            m.files["diseases/germ_d.yaml"] = (
                "disease_id: germ_d\n"
                "name_ja: 菌病\n"
                "name_en: Germ D\n"
                "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.x, op: add, value: 1.2, scale_with_intensity: none}\n"
            )
            m.files["model_config.yaml"] = set_cfg(
                _config.CONFIG_YAML,
                coarse_u_points=2,
                coarse_xi_points=2,
                coarse_fallback_u_points=2,
                coarse_fallback_xi_points=2,
                refine_single_cells=1,
                refine_sub_u=2,
                refine_sub_xi=1,
                refine_zoom_sub_u=2,
                refine_zoom_sub_xi=1,
            )
            m.write(root)
            dm_json = D.load(root)
            self.assertEqual(dm_json.problems, [])
            cpath = Path(tmp) / "case_skip.json"
            cpath.write_text(
                json.dumps(
                    {
                        "t0_text": "来院時",
                        "age_years": 25,
                        "age_source": "25歳",
                        "findings": [
                            {"observation_id": "obs_x_log", "time": {"hour": 4}, "value": 1.5, "unit": "u", "source": "s1"},
                            {"observation_id": "obs_ln_x", "time": {"hour": 4}, "value": 0.4, "unit": "u", "source": "s2"},
                            {"observation_id": "obs_x", "time": {"hour": 4}, "value": 1.5, "unit": "u", "source": "s3"},
                        ],
                        "background": [{"name": "bg.sex_female", "present": False, "source": "男"}],
                        "treatments": [
                            {"treatment_id": "raise_x", "start": {"hour": 0}, "stop": {"hour": 6}, "source": "tx"}
                        ],
                        "unmatched": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            out_dir = Path(tmp) / "out_s12"
            rc = ask.main([str(cpath), str(root), "--out", str(out_dir), "--search", "s12"])
            res = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))

        self.assertEqual(rc, s12.EXIT_NOT_BUILT)
        sm = res["s12"]["surprise_mixture"]
        self.assertEqual(sm["skipped_log_nonpositive_or_nonfinite_mu0_count"], 1)
        self.assertEqual(sm["skipped_log_nonpositive_or_nonfinite_mu0_observation_ids"], ["obs_x_log"])
        self.assertEqual(sm["skipped_t0_uncomputable_or_linear_nonfinite_mu0_count"], 1)
        self.assertEqual(sm["skipped_t0_uncomputable_or_linear_nonfinite_mu0_observation_ids"], ["obs_ln_x"])
        self.assertEqual(len(sm["skipped_t0_uncomputable_or_linear_nonfinite_mu0_items"]), 1)
        self.assertEqual(sm["skipped_t0_uncomputable_or_linear_nonfinite_mu0_items"][0]["observation_id"], "obs_ln_x")
        self.assertEqual(res["s12"]["counts"]["surprise_wide_skipped_log_mu0_count"], 1)
        self.assertEqual(res["s12"]["counts"]["surprise_wide_skipped_t0_uncomputable_or_linear_nonfinite_count"], 1)


class TestUnknownTimeAndSubsetInvariance(unittest.TestCase):
    """时刻不明连续量读数的混合 ell_m、omega_k 与曲率叠行；subset / 留一法后 mu0 原样保留不重算。"""

    def test_unknown_time_continuous_reading_hand_ell_omega_grad_and_rows(self):
        y0, pr0 = _state_t6p(1.4, 0.75, -0.3)
        y1, pr1 = _state_t6p(2.7, 1.35, 0.2)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)

        eps = 0.05
        wide_log_sd = 1.0
        wide_lin_mult = 10.0
        cfg = _cfg_with(
            series_corr_floor=0.4,
            series_corr_tau_h=36.0,
            surprise_eps=eps,
            surprise_wide_log_sd=wide_log_sd,
            surprise_wide_lin_mult=wide_lin_mult,
        )

        st0 = lk.State(C_T6P, y0, pr0, slopes=True, t=0.0)
        st1 = lk.State(C_T6P, y1, pr1, slopes=True, t=4.0)

        for oid, raw_val in (("n_lin", 240.0), ("t_lin", 4.5), ("t_log", 3.8)):
            o_u = OB_T6P[oid]
            for share_series in (False, True):
                with self.subTest(oid=oid, share_series=share_series):
                    if not share_series:
                        readings = [
                            (OB_T6P["bin"], 0.0, "有", None),
                            (OB_T6P["ord"], 4.0, "1+", None),
                            (o_u, None, raw_val, None),
                        ]
                    else:
                        readings = [
                            (o_u, 0.0, raw_val, None),
                            (OB_T6P["ord"], 4.0, "1+", None),
                            (o_u, None, raw_val, None),
                        ]
                    f = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))
                    self.assertEqual(f.T, (0.0, 4.0))
                    mu0_u = f.mu0[2]
                    self.assertIsNotNone(mu0_u)
                    assert mu0_u is not None
                    self.assertAlmostEqual(mu0_u, lk.predict(o_u, st0).value, places=15)

                    rd_u = lk.reading(o_u, raw_val)
                    pred_u0 = lk.predict(o_u, st0)
                    pred_u1 = lk.predict(o_u, st1)
                    ll_m0, d_m0 = lk.loglik(o_u, pred_u0, rd_u)
                    ll_m1, d_m1 = lk.loglik(o_u, pred_u1, rd_u)
                    ll_pw = lk.wide_loglik(o_u, rd_u, mu0_u, wide_log_sd, wide_lin_mult)

                    p_m0, p_m1, p_w = math.exp(ll_m0), math.exp(ll_m1), math.exp(ll_pw)
                    p_mix0 = (1.0 - eps) * p_m0 + eps * p_w
                    p_mix1 = (1.0 - eps) * p_m1 + eps * p_w
                    want_ell = math.log(0.5 * (p_mix0 + p_mix1))
                    omega0 = (1.0 - eps) * p_m0 / (p_mix0 + p_mix1)
                    omega1 = (1.0 - eps) * p_m1 / (p_mix0 + p_mix1)
                    # 因宽尾占比 > 0，omega0 + omega1 严格小于 1.0
                    self.assertLess(omega0 + omega1, 1.0 - 1e-6)

                    f0_only = f.subset([0])
                    f1_only = f.subset([1])
                    w0, w1, wu = (float(f.weights[k]) for k in range(3))

                    for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
                        each, total, grad, rows = f.read(ys, prs, curv_mode, slopes=True)
                        e0, _, g0_single, r0_single = f0_only.read(ys, prs, curv_mode, slopes=True)
                        e1, _, g1_single, r1_single = f1_only.read(ys, prs, curv_mode, slopes=True)

                        self.assertAlmostEqual(float(each[2]), want_ell, places=14)
                        self.assertAlmostEqual(float(total), w0 * float(e0[0]) + w1 * float(e1[0]) + wu * want_ell, places=14)

                        sl0 = np.asarray(pred_u0.slope, dtype=float)
                        sl1 = np.asarray(pred_u1.slope, dtype=float)
                        want_g0 = w0 * g0_single[0] + (wu * omega0 * d_m0) * sl0
                        want_g1 = w1 * g1_single[1] + (wu * omega1 * d_m1) * sl1
                        np.testing.assert_allclose(grad[0], want_g0, rtol=0.0, atol=1e-13)
                        np.testing.assert_allclose(grad[1], want_g1, rtol=0.0, atol=1e-13)

                        want_row_u0 = math.sqrt(wu * omega0) * G.information_row(o_u, pred_u0, rd_u, sl0, curv_mode)
                        want_row_u1 = math.sqrt(wu * omega1) * G.information_row(o_u, pred_u1, rd_u, sl1, curv_mode)
                        np.testing.assert_allclose(rows[0][0], math.sqrt(w0) * r0_single[0][0], rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(rows[1][0], math.sqrt(w1) * r1_single[1][0], rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(rows[0][1], want_row_u0, rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(rows[1][1], want_row_u1, rtol=0.0, atol=1e-14)

                    # 状态中心有限差分核对梯度
                    _, _, grad_ef, _ = f.read(ys, prs, G.CURVATURE_EXPECTED_FISHER, slopes=True)
                    h_fd = 1.0e-6
                    for slot_k in (0, 1):
                        for cell_j in range(C_T6P.n):
                            if not prs[slot_k, cell_j]:
                                continue
                            yp = ys.copy()
                            ym = ys.copy()
                            yp[slot_k, cell_j] += h_fd
                            ym[slot_k, cell_j] -= h_fd
                            fd = (f.value(yp, prs) - f.value(ym, prs)) / (2.0 * h_fd)
                            np.testing.assert_allclose(float(grad_ef[slot_k, cell_j]), fd, rtol=1e-6, atol=1e-7)

        # K = 1（无带时刻所见，T = (0.0,)）退化核对：omega_0 = gamma_0 < 1，与 t = 0.0 带时刻读数逐位一致
        ys1, prs1 = np.array([y1]), np.array([pr1])
        f_k1_unk = G.Findings(
            C_T6P, [(OB_T6P["t_lin"], None, 5.5, None)], weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0)
        )
        f_k1_t0 = G.Findings(
            C_T6P, [(OB_T6P["t_lin"], 0.0, 5.5, None)], weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0)
        )
        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            eu, tu, gu, ru = f_k1_unk.read(ys1, prs1, curv_mode, slopes=True)
            e0, t0_tot, g0, r0 = f_k1_t0.read(ys1, prs1, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(eu, e0))
            self.assertEqual(tu, t0_tot)
            self.assertTrue(np.array_equal(gu, g0))
            self.assertTrue(np.array_equal(ru[0][0], r0[0][0]))

    def test_subset_preserves_mu0_without_recomputation_and_validates_s12_args(self):
        y_t0, pr_t0 = _state_t6p(1.6, 0.85, a_b=None)
        y_t4, pr_t4 = _state_t6p(2.5, 1.2, a_b=0.1)
        ys = np.stack([y_t0, y_t4], axis=0)
        prs = np.stack([pr_t0, pr_t4], axis=0)
        cfg = _cfg_with(surprise_eps=0.05, surprise_wide_log_sd=1.0, surprise_wide_lin_mult=10.0)

        t0_input_calls = {"n": 0}

        def tracked_inputs_at(t: float):
            if float(t) == 0.0:
                t0_input_calls["n"] += 1
            return {}

        readings = [
            (OB_T6P["n_lin"], 0.0, 150.0, None),
            (OB_T6P["n_lin"], 4.0, 210.0, None),
            (OB_T6P["t_log"], 4.0, 3.2, None),
            (OB_T6P["t_log_expb"], 4.0, 2.0, None),  # mu0 = 0 -> skipped
            (OB_T6P["t_lin"], None, 4.0, None),      # unknown time
        ]
        f_all = G.Findings(
            C_T6P,
            readings,
            inputs_at=tracked_inputs_at,
            weight_mode=G.WEIGHT_MODE_S12,
            config=cfg,
            at_t0=(y_t0, pr_t0),
        )
        self.assertEqual(t0_input_calls["n"], 1)
        orig_mu0 = f_all.mu0
        self.assertIsNotNone(orig_mu0[0])
        self.assertEqual(orig_mu0[0], orig_mu0[1])
        self.assertEqual(orig_mu0[2], 1.6)
        self.assertIsNone(orig_mu0[3])
        self.assertEqual(orig_mu0[4], 1.6)
        self.assertEqual(f_all.surprise_wide_skipped_count, 1)

        # subset（包括删掉 t = 0 的第 0 条读数）完全不重算 t0 状态（inputs_at(0.0) 调用次数不变），mu0 逐位保持原值
        keep = [1, 2, 3, 4]
        f_sub = f_all.subset(keep)
        self.assertEqual(t0_input_calls["n"], 1)
        self.assertEqual(f_sub.mu0, tuple(orig_mu0[i] for i in keep))
        self.assertEqual(f_sub.surprise_wide_skipped_count, 1)
        self.assertEqual(f_sub.surprise_wide_skipped_observation_ids, ("t_log_expb",))

        # 连续多轮链式 subset 同样保持 mu0 与单条混合似然 each 不变（仅串权 w_m 重算）
        f_sub2 = f_sub.subset([0, 2, 3])
        self.assertEqual(t0_input_calls["n"], 1)
        self.assertEqual(f_sub2.mu0, (orig_mu0[1], orig_mu0[3], orig_mu0[4]))

        each_all = f_all.each(ys, prs)
        each_sub = f_sub.each(ys, prs)
        each_sub2 = f_sub2.each(ys, prs)
        for j, i_orig in enumerate(keep):
            self.assertEqual(each_sub[j], each_all[i_orig])
        self.assertEqual(each_sub2[0], each_all[1])
        self.assertEqual(each_sub2[1], each_all[3])
        self.assertEqual(each_sub2[2], each_all[4])

        # WEIGHT_MODE_S12 显式要求 at_t0 或 mu0（缺省或同时传均报错），且校验三个宽尾键
        with self.assertRaises(ValueError):
            G.Findings(C_T6P, readings[:1], weight_mode=G.WEIGHT_MODE_S12, config=cfg)
        with self.assertRaises(ValueError):
            G.Findings(C_T6P, readings[:1], weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y_t0, pr_t0), mu0=[100.0])
        for miss_k in ("surprise_eps", "surprise_wide_log_sd", "surprise_wide_lin_mult"):
            bad_inf = dict(cfg.inference)
            del bad_inf[miss_k]
            with self.assertRaises(KeyError):
                G.Findings(
                    C_T6P,
                    readings[:1],
                    weight_mode=G.WEIGHT_MODE_S12,
                    config=dataclasses.replace(cfg, inference=bad_inf),
                    at_t0=(y_t0, pr_t0),
                )


class TestEllMaxLayer1AndPositiveDefiniteH(unittest.TestCase):
    """ell_max（未删失取混合、删失仍 0.0）与第一层残差口径一致；两种曲率口径的 H_ax 最小特征值 >= 1。"""

    def test_ell_max_mixed_for_uncensored_zero_for_censored_and_layer1_residual_consistency(self):
        cfg = _cfg_with(surprise_eps=0.05, surprise_wide_log_sd=1.0, surprise_wide_lin_mult=10.0)
        eps = 0.05

        # 1) 未删失连续量（含无 resolution 与有 resolution、on: linear 与 on: log）取 mu = y 处的混合对数似然
        for oid, y_val, mu0_val in (
            ("n_load", 2.7, 1.5),
            ("n_lin", 160.0, 110.0),
            ("t_lin", 3.4, 1.6),
            ("t_lin_r", 2.2, 1.6),
            ("t_log", 3.5, 1.6),
            ("t_log_r", 2.5, 1.6),
        ):
            o = OB_T6P[oid]
            rd = lk.reading(o, y_val)
            got_emax = L1.ell_max(o, rd, config=cfg, mu0=mu0_val)
            ll_m_at_y, _ = lk.loglik(o, lk.Prediction("continuous", y_val, None), rd)
            ll_w = lk.wide_loglik(o, rd, mu0_val, 1.0, 10.0)
            want_emax = _hand_logaddexp(math.log1p(-eps) + ll_m_at_y, math.log(eps) + ll_w)
            self.assertAlmostEqual(got_emax, want_emax, places=15, msg=oid)
            self.assertLess(got_emax, ll_m_at_y)  # 远于宽分布峰值或宽尾更平缓时，mu = y 处混合峰值严格低于纯模型峰值

        # 未删失连续量不传 mu0 报错（不设默认值）
        with self.assertRaises(ValueError):
            L1.ell_max(OB_T6P["t_lin"], lk.reading(OB_T6P["t_lin"], 2.0), config=cfg)

        # 2) 单侧删失读数与 on: log + resolution 的 y <= 0（且 y + r/2 > 0）仍取 0.0；binary 与 ordinal 照旧
        self.assertEqual(L1.ell_max(OB_T6P["n_lin"], lk.reading(OB_T6P["n_lin"], "<50.0")), 0.0)
        self.assertEqual(L1.ell_max(OB_T6P["n_lin"], lk.reading(OB_T6P["n_lin"], ">200.0")), 0.0)
        self.assertEqual(L1.ell_max(OB_T6P["t_log_r"], lk.reading(OB_T6P["t_log_r"], "<0.5")), 0.0)
        self.assertEqual(L1.ell_max(OB_T6P["t_log_r"], lk.reading(OB_T6P["t_log_r"], ">9.0")), 0.0)
        self.assertEqual(L1.ell_max(OB_T6P["t_log_r"], lk.reading(OB_T6P["t_log_r"], 0.0)), 0.0)
        self.assertAlmostEqual(L1.ell_max(OB_T6P["bin"], "有"), math.log(0.9), places=15)
        self.assertAlmostEqual(L1.ell_max(OB_T6P["bin"], "没有"), math.log1p(-0.02), places=15)
        self.assertEqual(L1.ell_max(OB_T6P["ord"], "none"), 0.0)

        # 3) _eval_findings_detail / residuals 与 Findings.each 口径一致：mu = y 处 r_m == 0，极端离谱处 r_m 有上限
        y_t0, pr_t0 = _state_t6p(1.5, 1.0, 0.0)
        y_eq, pr_eq = _state_t6p(3.2, 1.0, 0.0)
        y_far, pr_far = _state_t6p(120.0, 1.0, 0.0)  # 离读数 3.2 超过 190 个噪声尺度
        readings_l1 = [
            (OB_T6P["t_lin"], 0.0, 3.2, None),
            (OB_T6P["t_log"], 0.0, 3.2, None),
            (OB_T6P["t_lin"], None, 3.2, None),
        ]
        f_l1 = G.Findings(C_T6P, readings_l1, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y_t0, pr_t0))
        r_at_eq = L1.residuals(f_l1, (np.array([y_eq]), np.array([pr_eq])))
        np.testing.assert_array_equal(r_at_eq, np.zeros(3, dtype=float))

        r_at_far = L1.residuals(f_l1, (np.array([y_far]), np.array([pr_far])))
        y_read_l1 = 3.2
        mu_far_l1 = 120.0
        mu0_l1 = 1.5
        for idx_m, oid in ((0, "t_lin"), (1, "t_log"), (2, "t_lin")):
            o_m = OB_T6P[oid]
            rd_m = lk.reading(o_m, y_read_l1)
            nu_m = float(o_m.noise.df)
            s_m = float(o_m.noise.scale)
            if o_m.noise.on == "log":
                ln_pm_opt = _hand_student_t_logpdf(nu_m, 0.0) - math.log(s_m) - math.log(y_read_l1)
                z_far_m = (math.log(y_read_l1) - math.log(mu_far_l1)) / s_m
                ln_pm_far = _hand_student_t_logpdf(nu_m, z_far_m) - math.log(s_m) - math.log(y_read_l1)
                ln_pw_m = (
                    _hand_norm_logpdf((math.log(y_read_l1) - math.log(mu0_l1)) / 1.0)
                    - math.log(1.0)
                    - math.log(y_read_l1)
                )
            else:
                ln_pm_opt = _hand_student_t_logpdf(nu_m, 0.0) - math.log(s_m)
                z_far_m = (y_read_l1 - mu_far_l1) / s_m
                ln_pm_far = _hand_student_t_logpdf(nu_m, z_far_m) - math.log(s_m)
                sw_m = 10.0 * s_m
                ln_pw_m = _hand_norm_logpdf((y_read_l1 - mu0_l1) / sw_m) - math.log(sw_m)
            floor_m = math.log(eps) + ln_pw_m
            emax_m = _hand_logaddexp(math.log1p(-eps) + ln_pm_opt, floor_m)
            self.assertAlmostEqual(L1.ell_max(o_m, rd_m, config=cfg, mu0=mu0_l1), emax_m, places=14)
            a_far_m = math.log1p(-eps) + ln_pm_far
            want_ll_far = _hand_logaddexp(a_far_m, floor_m)
            max_possible_r = emax_m - floor_m
            want_r_far = emax_m - want_ll_far
            want_model_contrib = math.log1p(math.exp(a_far_m - floor_m))
            self.assertLessEqual(float(r_at_far[idx_m]), max_possible_r)
            self.assertAlmostEqual(float(r_at_far[idx_m]), want_r_far, places=14)
            self.assertAlmostEqual(max_possible_r - float(r_at_far[idx_m]), want_model_contrib, places=14)

    def test_both_curvature_modes_h_ax_min_eigenvalue_at_least_one_and_sweep_consistent(self):
        extra_obs = (
            "  - {observation_id: st_x, name_ja: 学生X, name_en: StX, kind: continuous, reads: d.x, unit: u,\n"
            "     noise: {family: student_t, df: 4.0, on: linear, scale: 0.5},\n"
            "     detection_limit: {lower: -5.0, upper: 20.0}}\n"
        )
        convex_d = (
            "disease_id: convex_mix_d\n"
            "name_ja: 凸率混合病\n"
            "name_en: Convex Mix\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -4.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 2.0, weight: 3.5}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 0.8, scale_with_intensity: none}\n"
        )
        dm, obs = build_linear_model(
            rates=True,
            extra_obs=extra_obs,
            extra_diseases={"convex_mix_d.yaml": convex_d},
            cfg_overrides={
                "surprise_eps": 0.05,
                "surprise_wide_log_sd": 1.0,
                "surprise_wide_lin_mult": 10.0,
                "coarse_u_points": 1,
                "coarse_xi_points": 1,
            },
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0, 2.0]))
        readings = [
            (obs["st_x"], 0.0, 40.0, None),         # 极端离群 student_t（gamma -> 0, I_pos = 0）
            (obs["st_x"], 2.0, 1.1, None),          # 近中心 student_t（0 < gamma < 1, I_ef != I_pos）
            (obs["st_x"], 2.0, "<0.5", None),       # 删失读数加宽尾
            (obs["obs_log_pos"], 2.0, 2.6, None),   # on: log 连续量
            (obs["obs_y"], None, 1.7, None),        # 时刻不明连续量
        ]
        findings = SA.make_findings(base, readings, config=cfg)
        inst = (SA.Instance("convex_mix_d", 0.0, 0.0),)
        ctx = SA._build_context(base, dm, cfg, inst, findings)

        for z_pt in (
            np.zeros(2, dtype=float),
            np.array([0.4, -0.3], dtype=float),
            np.array([-1.2, 0.9], dtype=float),
        ):
            ev = SA._eval_point(ctx, (0, 1), z_pt, want_sens=True)
            self.assertTrue(ev.ok)
            assert ev.H_fisher is not None and ev.H_pos is not None and ev.g_ax is not None
            np.testing.assert_allclose(ev.H_fisher, ev.H_fisher.T, rtol=0.0, atol=1e-15)
            np.testing.assert_allclose(ev.H_pos, ev.H_pos.T, rtol=0.0, atol=1e-15)
            eigs_fisher = np.linalg.eigvalsh(ev.H_fisher)
            eigs_pos = np.linalg.eigvalsh(ev.H_pos)
            self.assertGreaterEqual(float(np.min(eigs_fisher)), 1.0 - 1e-12)
            self.assertGreaterEqual(float(np.min(eigs_pos)), 1.0 - 1e-12)

            # g_ax 与 F(z) 中心有限差分一致
            h = 1.0e-6
            fd_g = np.zeros(2, dtype=float)
            for j in range(2):
                dz = np.zeros(2, dtype=float)
                dz[j] = h
                f_hi = SA._eval_point(ctx, (0, 1), z_pt + dz, want_sens=False).F
                f_lo = SA._eval_point(ctx, (0, 1), z_pt - dz, want_sens=False).F
                fd_g[j] = (f_hi - f_lo) / (2.0 * h)
            np.testing.assert_allclose(ev.g_ax, fd_g, rtol=1e-5, atol=1e-6)

        res = SA.marginalize_node(base, dm, cfg, inst, findings, (0, 1))
        self.assertTrue(res.valid)
        self.assertGreaterEqual(float(np.min(np.linalg.eigvalsh(res.H_ax))), 1.0 - 1e-12)

        # 粗扫 1x1 格点期望 Fisher 行与混合得分亦同步使用同一套 mu0 与 sqrt(w * gamma) / sqrt(w * omega_k)
        sw = SW.sweep(dm, base, readings, cfg)
        ds = sw.diseases["convex_mix_d"]
        self.assertTrue(math.isfinite(float(ds.ell[0, 0])))
        pt0 = sw.state("convex_mix_d", 0, 0, 0.0)
        pt2 = sw.state("convex_mix_d", 0, 0, 2.0)
        ys_sw = np.stack([np.where(pt0.present, pt0.y, 0.0), np.where(pt2.present, pt2.y, 0.0)], axis=0)
        prs_sw = np.stack([pt0.present, pt2.present], axis=0)
        rd_sw = findings(ys_sw, prs_sw)
        R_sw = np.vstack([r for r in rd_sw.info if r.shape[0] > 0])
        proj = SW.project_axes(rd_sw.grad.sum(axis=0), R_sw, base.at_t0.J)
        assert proj is not None
        tau0 = float(ds.tau_nodes[0])
        pt_on = base.mu_pre(-tau0)
        hz = D.Hazard(dm.diseases["convex_mix_d"], base.c.cells)
        lr, _, _ = hz.log_rate(np.where(pt_on.present, pt_on.y, 0.0), pt_on.present, {})
        lp_prop = float(lr) + math.log(float(cfg.model["presentation_window_h"])) - math.log(8766.0)
        want_ell_00 = (
            float(rd_sw.logp)
            + lp_prop
            + SW.log_std_u_prior(float(ds.u_nodes[0]))
            + SW.log_std_intensity_prior(dm.diseases["convex_mix_d"].intensity, float(ds.xi_nodes[0]))
            + proj[2]
        )
        self.assertAlmostEqual(float(ds.ell[0, 0]), want_ell_00, places=13)


if __name__ == "__main__":
    unittest.main()
