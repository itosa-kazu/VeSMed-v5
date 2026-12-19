"""写法约定 t6r 第 9 节细则 2（812-818 行）与 12.2 第 2 条（967、972-977、980-984、986 行）：
surprise_eps > 0 时两阶段严格正定高斯-牛顿主轴边际化的四条护栏测试（全用玩具模型与给定常数，不读不写任何病例）。
"""
from __future__ import annotations

import dataclasses
import math
import unittest

import numpy as np

from _model import AXIS, Model
import test_s12_axis
from test_s12_axis import build_linear_model, load_dm
from v8 import (
    disease as D,
    integrate_sens,
    s12_axis as SA,
    s12_base as SB,
    treatment,
)

LOG_2PI = math.log(2.0 * math.pi)
SQRT_2 = math.sqrt(2.0)


# ------------------------------------------- closed-form density helpers ---

def _norm_logpdf(z: float) -> float:
    """标准正态对数密度 ln φ(z) = -½ ln(2π) - ½ z²。"""
    return -0.5 * LOG_2PI - 0.5 * z * z


def _norm_pdf(z: float) -> float:
    """标准正态密度 φ(z) = (2π)^(-1/2) exp(-½ z²)。"""
    return math.exp(_norm_logpdf(z))


def _norm_cdf(z: float) -> float:
    """标准正态累积分布 Φ(z) = ½ erfc(-z / √2)（远左尾不丢有效数字）。"""
    return 0.5 * math.erfc(-z / SQRT_2)


def _norm_sf(z: float) -> float:
    """标准正态生存函数 1 - Φ(z) = Φ(-z) = ½ erfc(z / √2)（远右尾不发生 1 - Φ 抵消）。"""
    return 0.5 * math.erfc(z / SQRT_2)


def _student_t_logpdf(r: float, nu: float) -> float:
    """标准 Student-t(ν) 闭式对数密度 ln f_{t_ν}(r)。"""
    return (
        math.lgamma(0.5 * (nu + 1.0))
        - math.lgamma(0.5 * nu)
        - 0.5 * math.log(nu * math.pi)
        - 0.5 * (nu + 1.0) * math.log1p((r * r) / nu)
    )


def _logaddexp(a: float, b: float) -> float:
    hi = a if a >= b else b
    lo = b if a >= b else a
    if hi == -math.inf:
        return -math.inf
    return hi + math.log1p(math.exp(lo - hi))


def _gamma_from_log_densities(ln_p_model: float, ln_p_wide: float, eps: float) -> float:
    """写法约定 813、818 行：γ = (1 - ε) p_model / [(1 - ε) p_model + ε p_wide]，按对数差闭式计算。"""
    ln_a = math.log1p(-eps) + ln_p_model
    ln_b = math.log(eps) + ln_p_wide
    return math.exp(ln_a - _logaddexp(ln_a, ln_b))


def _wide_logpdf_linear(y: float, mu0: float, scale: float, scale_rel: float, wide_lin_mult: float) -> float:
    """写法约定 815、817 行：on: linear 未删失无 resolution 宽分布闭式 ln p_wide(y)，s0 在中心 mu0 处合成。"""
    s0 = math.hypot(scale, scale_rel * mu0) if scale_rel else scale
    s_wide = wide_lin_mult * s0
    zw = (y - mu0) / s_wide
    return _norm_logpdf(zw) - math.log(s_wide)


def _wide_logpdf_log(y: float, mu0: float, wide_log_sd: float) -> float:
    """写法约定 815-816 行：on: log 未删失无 resolution 宽分布闭式 ln p_wide(y)（含雅可比 -ln y）。"""
    zw = (math.log(y) - math.log(mu0)) / wide_log_sd
    return _norm_logpdf(zw) - math.log(wide_log_sd) - math.log(y)


def _build_single_axis_signed_model(mean_x: float, extra_obs: str, cfg_overrides: dict | None = None):
    """单轴（ax_a）零漂移玩具模型：d.x 为无界 signed 格（mean = mean_x, loading = 1.0），对一切 z ∈ R 有 x(z) = mean_x + z。"""
    m = Model()
    m.cells.append("  - {name: d.x, name_ja: X, name_en: X, unit: u, scale: signed, category: balance}\n")
    m.pops.append(f"    - {{name: d.x, mean: {mean_x!r}, sd: 0.0, loadings: {{ax_a: 1.0}}}}\n")
    m.bg(
        "background_inputs:\n"
        "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary,"
        " prior: {link: constant, probability: 0.5}}\n",
        "background_mechanisms/00_in.yaml",
    )
    m.files["observations/obs.yaml"] = "module_id: obs_single_ax\nobservations:\n" + extra_obs
    return load_dm(m, axes_yaml=AXIS, cfg_overrides=cfg_overrides)


def _trapezoid_log_integral_std_normal_measure(z_grid: np.ndarray, log_vals: np.ndarray) -> float:
    """计算 ln ∫ (2π)^(-1/2) exp(log_vals(z)) dz 的复合梯形求积值（log-sum-exp 防上下溢）。

    写法约定 967-968、986 行归一化口径说明：
    F(z) = Σ w_m ell_m(z) + Σ ln(Δt_pres · λ) - ½ ‖z‖² 只含标准正态先验 z ~ N(0, I_{d_ax}) 的指数核 -½ ‖z‖²，
    未减先验归一化常数 -(d_ax / 2) ln(2π)。在终点二次模型 Q(z) = F(z*) + g(z*)ᵀ(z - z*) - ½ (z - z*)ᵀ H_pos(z - z*)
    下，高斯积分 ∫_{R^d} exp(Q(z)) dz = (2π)^(d/2) (det H_pos)^(-1/2) exp(F(z*) + ½ gᵀ H_pos⁻¹ g)，乘上先验测度因子
    (2π)^(-d/2) 后 (2π)^(±d/2) 精确抵消，恰得 986 行闭式：
        ln Z_ax^NL = ln ∫_{R^d} (2π)^(-d/2) exp(Q(z)) dz = F(z*) + ½ gᵀ H_pos⁻¹ g - ½ ln det H_pos。
    故单轴（d_ax = 1）下 ln_z_nl 对应的精确积分为 ln ∫_{-∞}^{+∞} (2π)^(-1/2) exp(F(z)) dz。
    """
    h = float(z_grid[1] - z_grid[0])
    weights = np.full(len(z_grid), h, dtype=float)
    weights[0] = 0.5 * h
    weights[-1] = 0.5 * h
    m = float(np.max(log_vals))
    scaled_sum = float(np.sum(weights * np.exp(log_vals - m)))
    return m + math.log(scaled_sum) - 0.5 * LOG_2PI


class SurpriseGnEpsGuardrailTests(unittest.TestCase):
    """surprise_eps > 0（默认 0.05）下两阶段 GN 的四条护栏测试。"""

    def test_1_gamma_varies_with_z_q_rem_fisher_and_stage_switch(self):
        """第 1 条（约定 812-818、980-982 行）：γ 随 z 变化时两阶段的 q_rem^Fisher 手拼与按当前 z 重算 γ 驱动的单向切换。"""
        # 在 build_linear_model(rates=False) 的 H0 上，d.pos 初值 mean = 2.0，loadings = {ax_a: 0.5}（ax_b 为 0），
        # 故仅读 d.pos 的观测集自动选出单活跃轴 ("ax_a",)；当 z >= 0 时保域注入 Φ(2.0, 0.5 z) = 2.0 + 0.5 z（d_Φ = 1）。
        # 三条不同 observation_id 的观测（串权 w_m = 1.0，t = 1.0 h）：
        # - ep_n1, ep_n2：expr = exp(2*(d.pos - 2)) = exp(z)，normal(on: linear, scale = 0.25)，读数 y = 2.0：
        #     z = 0 处 μ(0) = 1.0（宽分布中心 μ0 = 1.0，s_wide = 2.5），r(0) = 4.0，γ_N(0) ≈ 0.064587（远小于 1）；
        #     第 0 轮（fisher）迈一步到 z₁ ≈ 0.696538 后，μ(z₁) = exp(z₁) ≈ 2.006794，r(z₁) ≈ -0.0272，
        #     γ_N(z₁) ≈ 0.995163（与 z = 0 处的 0.064587 相差 +0.9306）。
        # - ep_st：reads = d.pos，student_t(df = 4.0, on: linear, scale = 0.5)，读数 y_t = 2.24：
        #     μ_t(z) = 2.0 + 0.5 z（μ0 = 2.0，s_wide = 5.0），γ_t(0) ≈ 0.993607，γ_t(z₁) ≈ 0.994250；
        #     同时使阶段 1 H_Fisher 与阶段 2 H_pos 真正区分。
        # 在 z = 0 与 z₁ 处：
        #     q_rem^Fisher(0)                    ≈ 0.916114 nats
        #     q_rem^Fisher(z₁; 重算 γ(z₁))       ≈ 0.007505 nats
        #     q_rem^Fisher(z₁; 冻住 γ = γ(0))    ≈ 0.048897 nats（仅冻 H_Fisher 时 ≈ 0.097215 nats）
        # 取 ax_gn_switch_q_nats = 0.025 ∈ (0.007505, 0.048897) 且 < 0.916114：
        # 第 0 轮因 0.916114 > 0.025 留在 fisher；第 1 轮只有按 z₁ 重算 γ(z₁) 得 0.007505 <= 0.025 才会切到 positive_observed。
        extra_obs = (
            "  - {observation_id: ep_n1, name_ja: 指正一, name_en: ExpN1, kind: continuous,\n"
            "     expr: \"exp(2.0 * (d.pos - 2.0))\", unit: u, noise: {family: normal, on: linear, scale: 0.25}}\n"
            "  - {observation_id: ep_n2, name_ja: 指正二, name_en: ExpN2, kind: continuous,\n"
            "     expr: \"exp(2.0 * (d.pos - 2.0))\", unit: u, noise: {family: normal, on: linear, scale: 0.25}}\n"
            "  - {observation_id: ep_st, name_ja: 学位, name_en: PosSt, kind: continuous,\n"
            "     reads: d.pos, unit: u, noise: {family: student_t, df: 4.0, on: linear, scale: 0.5}}\n"
        )
        switch_q = 0.025
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=extra_obs,
            cfg_overrides={"ax_gn_switch_q_nats": switch_q, "ax_gn_tol_nats": 1.0e-9},
        )
        cfg = dm.model.config
        self.assertEqual(cfg.inference["surprise_eps"], 0.05)
        self.assertEqual(cfg.inference["surprise_wide_log_sd"], 1.0)
        self.assertEqual(cfg.inference["surprise_wide_lin_mult"], 10.0)

        eps = float(cfg.inference["surprise_eps"])
        wide_mult = float(cfg.inference["surprise_wide_lin_mult"])

        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        readings = [
            (obs["ep_n1"], 1.0, 2.0, None),
            (obs["ep_n2"], 1.0, 2.0, None),
            (obs["ep_st"], 1.0, 2.24, None),
        ]
        findings = SA.make_findings(base, readings)
        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertEqual(res.active.axes, ("ax_a",))

        def hand_assemble_at_z(z_scalar: float) -> dict[str, float]:
            self.assertGreaterEqual(z_scalar, 0.0)
            # 1) ep_n1, ep_n2: θ_N(z) = exp(z), dθ_N/dz = exp(z), y_N = 2.0, s_N = 0.25, μ0_N = 1.0
            mu_n = math.exp(z_scalar)
            dmu_n_dz = mu_n
            s_n = 0.25
            r_n = (2.0 - mu_n) / s_n
            ln_p_mod_n = _norm_logpdf(r_n) - math.log(s_n)
            ln_p_wide_n = _wide_logpdf_linear(2.0, 1.0, s_n, 0.0, wide_mult)
            gamma_n = _gamma_from_log_densities(ln_p_mod_n, ln_p_wide_n, eps)
            g_mod_n_z = ((2.0 - mu_n) / (s_n * s_n)) * dmu_n_dz
            info_n_z = (dmu_n_dz / s_n) ** 2

            # 2) ep_st: θ_t(z) = 2.0 + 0.5 z, dθ_t/dz = 0.5, y_t = 2.24, ν = 4.0, s_t = 0.5, μ0_t = 2.0
            mu_t = 2.0 + 0.5 * z_scalar
            dmu_t_dz = 0.5
            nu = 4.0
            s_t = 0.5
            r_t = (2.24 - mu_t) / s_t
            ln_p_mod_t = _student_t_logpdf(r_t, nu) - math.log(s_t)
            # 顺带核对 ν = 4 标准 t 密度闭式 (3/8)*(1 + r²/4)^(-5/2)（浮点初等运算舍入 ~1e-15）
            self.assertAlmostEqual(
                math.exp(ln_p_mod_t),
                (0.375 * ((1.0 + 0.25 * r_t * r_t) ** -2.5)) / s_t,
                places=14,
            )
            ln_p_wide_t = _wide_logpdf_linear(2.24, 2.0, s_t, 0.0, wide_mult)
            gamma_t = _gamma_from_log_densities(ln_p_mod_t, ln_p_wide_t, eps)
            g_mod_t_z = ((nu + 1.0) / (nu + r_t * r_t)) * (r_t / s_t) * dmu_t_dz
            info_t_fisher_z = ((nu + 1.0) / (nu + 3.0)) * ((dmu_t_dz / s_t) ** 2)

            g_ax = 2.0 * gamma_n * g_mod_n_z + gamma_t * g_mod_t_z - z_scalar
            H_fisher = 1.0 + 2.0 * gamma_n * info_n_z + gamma_t * info_t_fisher_z
            q_rem_fisher = 0.5 * (g_ax * g_ax) / H_fisher
            return {
                "gamma_n": gamma_n,
                "gamma_t": gamma_t,
                "g_mod_n_z": g_mod_n_z,
                "info_n_z": info_n_z,
                "g_mod_t_z": g_mod_t_z,
                "info_t_fisher_z": info_t_fisher_z,
                "g_ax": g_ax,
                "H_fisher": H_fisher,
                "q_rem_fisher": q_rem_fisher,
            }

        h0 = hand_assemble_at_z(0.0)
        # z = 0 处 γ_N(0) ≈ 0.064587 明显小于 1；第 0 步 α = 1 落点 z₁ = H_Fisher(0)⁻¹ g_ax(0) ≈ 0.696538
        self.assertLess(h0["gamma_n"], 0.07)
        self.assertGreater(h0["gamma_n"], 0.06)
        z1 = h0["g_ax"] / h0["H_fisher"]
        h1 = hand_assemble_at_z(z1)
        # z₁ 处 γ_N(z₁) ≈ 0.995163，与 γ_N(0) ≈ 0.064587 相差 > 0.93
        self.assertGreater(h1["gamma_n"], 0.99)
        self.assertGreater(h1["gamma_n"] - h0["gamma_n"], 0.90)

        # 临时读法：约定 980-982 行定义了每轮按当前 z 算 γ(z) 组装 g_ax 与 H_Fisher，未定义反事实量「z₁ 处把 γ 冻在 γ(0) 算的
        # q_rem^Fisher」是同时冻住 g_ax 与 H_Fisher 中的 γ，还是仅冻住 H_Fisher 中的 γ。此处主读法取「在 z₁ 处将 g_ax 与
        # H_Fisher 公式中的 γ_m 均固定为 γ_m(0)（状态、灵敏度、模型得分与基底 Fisher 信息均取 z₁ 处值）」，并同步核对仅冻住
        # H_Fisher 中 γ_m 的值同样严格大于 ax_gn_switch_q_nats。
        g_ax_frozen = (
            2.0 * h0["gamma_n"] * h1["g_mod_n_z"]
            + h0["gamma_t"] * h1["g_mod_t_z"]
            - z1
        )
        H_fisher_frozen = (
            1.0
            + 2.0 * h0["gamma_n"] * h1["info_n_z"]
            + h0["gamma_t"] * h1["info_t_fisher_z"]
        )
        q1_frozen_both = 0.5 * (g_ax_frozen * g_ax_frozen) / H_fisher_frozen
        q1_frozen_h_only = 0.5 * (h1["g_ax"] * h1["g_ax"]) / H_fisher_frozen

        # 核对严格序关系：q₁(γ(z₁)) ≈ 0.007505 < switch_q = 0.025 < q₁_frozen ≈ 0.048897 < q₀ ≈ 0.916114
        self.assertLess(h1["q_rem_fisher"], switch_q)
        self.assertLess(switch_q, q1_frozen_both)
        self.assertLess(switch_q, q1_frozen_h_only)
        self.assertLess(q1_frozen_both, h0["q_rem_fisher"])

        # 对程序 rounds[0] 与 rounds[1] 记录的 q_rem_fisher_start 与 grad_norm_start：
        # 零漂移系统无 ODE 截断误差，闭式手拼与程序仅差 float64 浮点运算次序舍入（~1e-14 -> atol=1e-12, rtol=1e-12）。
        self.assertGreaterEqual(len(res.rounds), 2)
        r0, r1 = res.rounds[0], res.rounds[1]
        np.testing.assert_allclose(r0["q_rem_fisher_start"], h0["q_rem_fisher"], rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(r0["grad_norm_start"], abs(h0["g_ax"]), rtol=1e-12, atol=1e-12)
        self.assertEqual(r0["accepted_alpha"], 1.0)
        np.testing.assert_allclose(r1["z_norm_start"], abs(z1), rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(r1["q_rem_fisher_start"], h1["q_rem_fisher"], rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(r1["grad_norm_start"], abs(h1["g_ax"]), rtol=1e-12, atol=1e-12)

        # 第 0 轮留在 fisher，第 1 轮单向切到 positive_observed（且切过去后还在阶段 2 真正走了步）
        self.assertEqual(r0["stage"], SA.STAGE_FISHER)
        self.assertFalse(r0["switched"])
        self.assertEqual(r1["stage"], SA.STAGE_POSITIVE_OBSERVED)
        self.assertTrue(r1["switched"])
        self.assertEqual(res.stats["switch_round"], 1)
        self.assertEqual(res.stats["phase1_steps"], 1)
        self.assertGreaterEqual(res.stats["phase2_steps"], 1)

    def test_2_h_ax_hand_assembly_with_sub_unit_gamma_across_reading_kinds(self):
        """第 2 条（约定 812-820、833-835、972-979、984 行）：γ < 1 时终点 H_ax = I + Σ(√(wγ) R S)ᵀ(√(wγ) R S) 手拼。"""
        # 在带漂移（rates=True）的单病 lin_d 节点（t_onset = -10 h, ξ = 0.2；病前基准 μ_pre(t0) 处 d.x = 0.0, d.y = 1.0）上：
        # z = 0 轨迹状态可由线性常系数矩阵指数推得：d.x(0.5) = 1.6 exp(-0.525) ≈ 0.9465，d.y(0.5) = 2.6 exp(-0.315) - 1.6 exp(-0.525)
        # ≈ 0.9510，d.x(2.0) = 1.6 exp(-0.60) ≈ 0.8781，d.y(2.0) = 2.6 exp(-0.36) - 1.6 exp(-0.60) ≈ 0.9359。
        # 先放两条高精度锚定正态读数 pin_x @ 0.5 h (0.95) 与 pin_y @ 0.5 h (0.95)（scale = 0.05 -> 单格精度 400，γ_pin > 0.99）：
        # 由 det S_ax(0.5) = exp(-0.525 - 0.315) * det J_init = 0.4317 * 1.20 = 0.5181 及 ‖S_ax(0.5)‖_F² ≈ 1.070，
        # S_ax(0.5)ᵀ S_ax(0.5) 最小特征值 ≈ 0.395，仅两条锚定读数即令 λ_min(H_ax) > 1 + 396 * 0.395 > 157。
        # 其余读数与 propensity 的合力梯度范数 < 2.5，故终点偏移严格满足 ‖z*‖₂ < 2.5 / 157 < 0.02（状态偏移 |Δd.x|, |Δd.y| < 0.02）。
        # 在此被钉死的终点状态附近设置四条待测连续读数，使实际 z* 处各自的 γ 均稳居中间段 [0.05, 0.95]（约 0.23~0.46）：
        # - obs_x @ 0.5 h (-0.75) 与 @ 2.0 h (-0.80)：正态连续量（scale = 0.5），同 observation_id 触发串权 w ≈ 0.5026 < 1，
        #   在 z* 处 |r| ≈ 3.35~3.40 -> γ ≈ 0.36~0.42 ∈ [0.05, 0.95]；
        # - st30_x_rel @ 2.0 h (+2.95)：student_t(df = 30.0, scale = 0.5, scale_rel = 0.2) 连续量，在 z* 处 r ≈ +3.91 < √30
        #   且 r > 0, μ > 0 使 978 行三项正部观测信息 I_pos(z*) ≈ 2.7 > 0.5 严格非零，γ ≈ 0.26 ∈ [0.05, 0.95]；
        # - obs_y @ 2.0 h (">2.85")：右删失读数（scale = 0.8），z_c ≈ 2.39 -> γ ≈ 0.28 ∈ [0.05, 0.95]；
        # 外加 bin_y @ 0.5 h (False) 与 ord_y @ 2.0 h ("mid")（γ ≡ 1）。
        extra_obs = (
            test_s12_axis.T6pPositiveObservedAxisCurvatureTests.STUDENT_T_OBS_YAML
            + "  - {observation_id: pin_x, name_ja: 釘X, name_en: PinX, kind: continuous,\n"
            + "     reads: d.x, unit: u, noise: {family: normal, on: linear, scale: 0.05}}\n"
            + "  - {observation_id: pin_y, name_ja: 釘Y, name_en: PinY, kind: continuous,\n"
            + "     reads: d.y, unit: u, noise: {family: normal, on: linear, scale: 0.05}}\n"
            + "  - {observation_id: st30_x_rel, name_ja: 学生三十X, name_en: St30RelX, kind: continuous,\n"
            + "     reads: d.x, unit: u, noise: {family: student_t, df: 30.0, on: linear, scale: 0.5, scale_rel: 0.2}}\n"
        )
        dm, obs = build_linear_model(
            rates=True,
            extra_obs=extra_obs,
            cfg_overrides={"ax_gn_steps": 5, "ax_gn_tol_nats": 1.0e-12},
        )
        cfg = dm.model.config
        self.assertEqual(cfg.inference["surprise_eps"], 0.05)
        eps = float(cfg.inference["surprise_eps"])
        wide_mult = float(cfg.inference["surprise_wide_lin_mult"])
        rho_inf = float(cfg.inference["series_corr_floor"])
        tau_h = float(cfg.inference["series_corr_tau_h"])

        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.5, 2.0]))
        readings = [
            (obs["pin_x"], 0.5, 0.95, None),
            (obs["pin_y"], 0.5, 0.95, None),
            (obs["obs_x"], 0.5, -0.75, None),
            (obs["obs_x"], 2.0, -0.80, None),
            (obs["st30_x_rel"], 2.0, 2.95, None),
            (obs["obs_y"], 2.0, ">2.85", None),
            (obs["bin_y"], 0.5, False, None),
            (obs["ord_y"], 2.0, "mid", None),
        ]
        findings = SA.make_findings(base, readings)
        inst = (SA.Instance("lin_d", 0.0, 0.0),)
        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        self.assertTrue(zero.valid)
        act = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(act.axes, ("ax_a", "ax_b"))

        res = SA.marginalize_node(base, dm, cfg, inst, findings, act)
        self.assertTrue(res.valid)
        # 验证锚定刚度界：‖z*‖₂ < 0.05，终点被钉在 z = 0 邻域内
        self.assertLess(float(np.linalg.norm(res.z_star)), 0.05)

        # 与 test_s12_axis.test_9 相同方式，在终点 z* 走同一前向灵敏度 ODE 取出各时刻状态 y(t_m; z*) 与 S_ax(t_m; z*)
        ctx = SA._build_context(base, dm, cfg, inst, findings)
        cols = list(act.indices)
        d_ax = len(cols)
        z_star = res.z_star
        J_init = ctx.pt_init.J[:, cols]
        y0, d_init = SA._phi_inject(base.c, ctx.pt_init.y, ctx.pt_init.present, J_init @ z_star)
        S0 = d_init[:, None] * J_init
        inputs0_pre, changes_pre, onsets_pre = SA._pre_t0_schedule(ctx, 0.0)
        r1 = integrate_sens.run(
            c=base.c, y0=y0, present0=ctx.pt_init.present.copy(), t0=ctx.t_init, t_stop=0.0,
            inputs0=inputs0_pre, changes=changes_pre, onsets=onsets_pre, S0=S0, t_out=[],
            rtol=ctx.cfg.rtol, atol=ctx.atol, linear=integrate_sens.LINEAR, sens=True,
            rest=(ctx.t_init < base.t_traj_start), max_steps=ctx.cfg.max_steps, own_jacobian=True,
        )
        r2 = integrate_sens.run(
            c=ctx.c_all, y0=np.where(r1.present_end, r1.y_end, 0.0), present0=r1.present_end.copy(),
            t0=0.0, t_stop=2.0,
            inputs0={
                **treatment.after_presentation(ctx.c_all, base.sch, base.plan, 0.0),
                **D.local_inputs(ctx.c_all, ctx.active_d_onsets, 0.0),
            },
            changes=base.plan.changes(ctx.c_all, 0.0, 2.0), onsets=(), S0=r1.S_end[:, :d_ax].copy(),
            t_out=[0.5, 2.0], rtol=ctx.cfg.rtol, atol=ctx.atol, linear=integrate_sens.LINEAR, sens=True,
            rest=False, max_steps=ctx.cfg.max_steps, own_jacobian=True,
        )
        s_by_t = {float(tt): r2.S[idx_t, :, :d_ax] for idx_t, tt in enumerate(r2.t.tolist())}
        y_by_t = {float(tt): r2.y[idx_t] for idx_t, tt in enumerate(r2.t.tolist())}

        idx_cell = base.c.index()
        ix, iy = idx_cell["d.x"], idx_cell["d.y"]
        n_cells = base.c.n

        # 病前 t0 处无病基准状态 μ_pre(t0)（约定 815 行）：age = 20.0 时 d.x = 0.0, d.y = 1.0
        mu0_dx = float(base.at_t0.y[ix])
        mu0_dy = float(base.at_t0.y[iy])
        self.assertEqual((mu0_dx, mu0_dy), (0.0, 1.0))

        # 串权闭式（约定 833-835 行）：obs_x 在 0.5 h 与 2.0 h 共 n = 2 次，2x2 相关矩阵 (R + 1e-9 I) 对全 1 特征值为 1 + 1e-9 + R_12
        r12_obs_x = rho_inf + (1.0 - rho_inf) * math.exp(-abs(2.0 - 0.5) / tau_h)
        w_obs_x = 1.0 / (1.0 + 1.0e-9 + r12_obs_x)
        hand_weights = [1.0, 1.0, w_obs_x, w_obs_x, 1.0, 1.0, 1.0, 1.0]
        # 2x2 Cholesky 求解与代数闭式仅差 ~1e-15 浮点舍入
        np.testing.assert_allclose(findings.weights, np.array(hand_weights), rtol=1e-14, atol=1e-14)

        def unit_row(cell_idx: int, scale_val: float) -> np.ndarray:
            out = np.zeros((1, n_cells), dtype=float)
            out[0, cell_idx] = scale_val
            return out

        # 逐条按闭式计算 γ_m(z*) 与未乘 √(wγ) 的基底正部观测曲率行 R_m^pos(z*)（不调 loglik_mix / wide_loglik / information_row）：
        hand_gammas: list[float] = []
        base_rows_pos: list[tuple[float, np.ndarray]] = []

        # (0) & (1) 锚定正态读数 pin_x @ 0.5 h (0.95) 与 pin_y @ 0.5 h (0.95)：normal(on: linear, scale = 0.05)
        for cell_i, mu0_i, y_pin in ((ix, mu0_dx, 0.95), (iy, mu0_dy, 0.95)):
            mu_p = float(y_by_t[0.5][cell_i])
            s_p = 0.05
            r_p = (y_pin - mu_p) / s_p
            ln_pm_p = _norm_logpdf(r_p) - math.log(s_p)
            ln_pw_p = _wide_logpdf_linear(y_pin, mu0_i, s_p, 0.0, wide_mult)
            hand_gammas.append(_gamma_from_log_densities(ln_pm_p, ln_pw_p, eps))
            base_rows_pos.append((0.5, unit_row(cell_i, 1.0 / s_p)))

        # (2) & (3) 待测正态连续量 obs_x @ 0.5 h (-0.75) 与 @ 2.0 h (-0.80)：normal(on: linear, scale = 0.5)
        for t_m, y_val in ((0.5, -0.75), (2.0, -0.80)):
            mu_m = float(y_by_t[t_m][ix])
            s_m = 0.5
            r_m = (y_val - mu_m) / s_m
            ln_pm = _norm_logpdf(r_m) - math.log(s_m)
            ln_pw = _wide_logpdf_linear(y_val, mu0_dx, s_m, 0.0, wide_mult)
            gm = _gamma_from_log_densities(ln_pm, ln_pw, eps)
            hand_gammas.append(gm)
            # 未删失正态基底信息 I_m = (1 / s)² -> R_base = (1 / s) e_{d.x}
            base_rows_pos.append((t_m, unit_row(ix, 1.0 / s_m)))

        # (4) 待测 student_t 连续量 st30_x_rel @ 2.0 h (+2.95)：student_t(df = 30.0, on: linear, scale = 0.5, scale_rel = 0.2)
        mu_st = float(y_by_t[2.0][ix])
        nu_st, sc_st, rel_st = 30.0, 0.5, 0.2
        s_st = math.hypot(sc_st, rel_st * mu_st)
        ds_st = (rel_st * rel_st * mu_st) / s_st
        r_st = (2.95 - mu_st) / s_st
        ln_pm_st = _student_t_logpdf(r_st, nu_st) - math.log(s_st)
        ln_pw_st = _wide_logpdf_linear(2.95, mu0_dx, sc_st, rel_st, wide_mult)
        gamma_st = _gamma_from_log_densities(ln_pm_st, ln_pw_st, eps)
        hand_gammas.append(gamma_st)
        # 约定 978 行含 scale_rel 三项正部观测信息：
        a_st, b_st = 1.0 / s_st, ds_st / s_st
        raw_info_st = ((nu_st + 1.0) / ((nu_st + r_st * r_st) ** 2)) * (
            (nu_st - r_st * r_st) * (a_st * a_st)
            + 4.0 * nu_st * r_st * a_st * b_st
            + 2.0 * nu_st * (r_st * r_st) * (b_st * b_st)
        )
        # 断言该未删失 student_t 读数在 z* 处的正部观测信息严格为正（非零曲率行，γ 真正乘进非零项）
        self.assertGreater(raw_info_st, 0.5)
        base_rows_pos.append((2.0, unit_row(ix, math.sqrt(raw_info_st))))

        # (5) 待测右删失读数 obs_y @ 2.0 h (">2.85")：normal(on: linear, scale = 0.8)
        mu_cy = float(y_by_t[2.0][iy])
        s_cy = 0.8
        zc = (2.85 - mu_cy) / s_cy
        p_mod_cy = _norm_sf(zc)
        p_wide_cy = _norm_sf((2.85 - mu0_dy) / (wide_mult * s_cy))
        gamma_cy = _gamma_from_log_densities(math.log(p_mod_cy), math.log(p_wide_cy), eps)
        hand_gammas.append(gamma_cy)
        # 约定 979 行删失基底信息 I_m = (f(z_c) dz_c/dμ)² / (F(z_c)(1 - F(z_c)))
        info_cy = ((_norm_pdf(zc) * (-1.0 / s_cy)) ** 2) / (_norm_cdf(zc) * _norm_sf(zc))
        self.assertGreater(info_cy, 0.02)
        base_rows_pos.append((2.0, unit_row(iy, math.sqrt(info_cy))))

        # (6) bin_y @ 0.5 h (False)：binary（intercept = -0.2, weight = 0.8 on d.y, p_min = 0, p_max = 1），γ ≡ 1
        eta_bin = -0.2 + 0.8 * float(y_by_t[0.5][iy])
        p_bin = 1.0 / (1.0 + math.exp(-eta_bin))
        hand_gammas.append(1.0)
        # dp/dy = p(1-p)*0.8, I_bin = 1/(p(1-p)) -> R_base = √(p(1-p)) * 0.8 e_{d.y}
        base_rows_pos.append((0.5, unit_row(iy, math.sqrt(p_bin * (1.0 - p_bin)) * 0.8)))

        # (7) ord_y @ 2.0 h ("mid")：ordinal（cutpoints = [-0.5, 0.8], intercept = 0.1, weight = 0.7 on d.y），γ ≡ 1
        eta_ord = 0.1 + 0.7 * float(y_by_t[2.0][iy])
        c0_ord, c1_ord = -0.5, 0.8
        s_c0 = 1.0 / (1.0 + math.exp(-(c0_ord - eta_ord)))
        s_c1 = 1.0 / (1.0 + math.exp(-(c1_ord - eta_ord)))
        p0_ord = s_c0
        d0_ord = -(1.0 - s_c0)
        p1_ord = s_c1 - s_c0
        d1_ord = (s_c0 * (1.0 - s_c0) - s_c1 * (1.0 - s_c1)) / p1_ord
        p2_ord = 1.0 - s_c1
        d2_ord = s_c1
        info_ord = p0_ord * (d0_ord ** 2) + p1_ord * (d1_ord ** 2) + p2_ord * (d2_ord ** 2)
        hand_gammas.append(1.0)
        base_rows_pos.append((2.0, unit_row(iy, math.sqrt(info_ord) * 0.7)))

        # 核对两条锚定读数 γ > 0.99；四条待测连续读数（下标 2..5：正态 x2、student_t x1、删失 x1）在实际 z* 处均落在明显中间段
        # [0.05, 0.95] 内（使得 γ、√γ、γ² 任一幂次写错均无法蒙混过关）；binary 与 ordinal 恒为 1.0
        for idx_pin in (0, 1):
            self.assertGreater(hand_gammas[idx_pin], 0.99, f"pin {idx_pin}: gamma={hand_gammas[idx_pin]}")
        for idx_mid in (2, 3, 4, 5):
            self.assertGreaterEqual(hand_gammas[idx_mid], 0.05, f"item {idx_mid}: gamma={hand_gammas[idx_mid]}")
            self.assertLessEqual(hand_gammas[idx_mid], 0.95, f"item {idx_mid}: gamma={hand_gammas[idx_mid]}")
        self.assertEqual(hand_gammas[6:], [1.0, 1.0])

        # 手拼 H_hand = I + Σ (√(w_m γ_m) R_m S_ax(t_m))ᵀ (√(w_m γ_m) R_m S_ax(t_m)) 与 γ ≡ 1 的对照矩阵 H_gamma_one
        H_hand = np.eye(d_ax, dtype=float)
        H_gamma_one = np.eye(d_ax, dtype=float)
        for w_m, g_m, (t_m, r_base) in zip(hand_weights, hand_gammas, base_rows_pos):
            S_t = s_by_t[t_m]
            rs_weighted = (math.sqrt(w_m * g_m) * r_base) @ S_t
            rs_gamma_one = (math.sqrt(w_m) * r_base) @ S_t
            H_hand = H_hand + rs_weighted.T @ rs_weighted
            H_gamma_one = H_gamma_one + rs_gamma_one.T @ rs_gamma_one
        H_hand = 0.5 * (H_hand + H_hand.T)
        H_gamma_one = 0.5 * (H_gamma_one + H_gamma_one.T)

        # 同一终点灵敏度轨迹上 float64 矩阵外积累加仅差 ~1e-14 浮点舍入，对 res.H_ax 到 1e-12 量级
        np.testing.assert_allclose(res.H_ax, H_hand, rtol=1e-12, atol=1e-12)
        # 各条 (1 - γ_m) w_m (R_m S)ᵀ (R_m S) 半正定同向累加，在 ax_a 对角元上相差约 2.5 > 1.5，证明 γ 真正乘进了曲率行
        self.assertGreater(float(np.max(np.abs(res.H_ax - H_gamma_one))), 1.5)

    def test_3_single_axis_outlier_ln_z_nl_matches_dense_grid_within_quadratic_bound(self):
        """第 3 条（约定 812-818、967-968、986 行）：带离群读数的单轴小例对密格直接积分及非拍脑袋二次误差上界。"""
        # 单轴 H0（ax_a, d.x mean = 0.0, loading = 1.0, rates = False, t = 0.0 h）：
        # 8 条一致正态读数（对称分布在 1.0 附近，均值 1.00，scale = 0.5）+ 1 条极端离群正态读数（y_out = 15.0，30σ），
        # 共 9 个独立 observation_id（每条串权 w_m = 1.0）。
        # - ε = 0.05（默认）时：离群读数 γ_out(z*) ≈ 10^(-175) ≈ 0，主峰稳在 z* ≈ 0.9698，H_ax(z*) ≈ 32.83（σ_Q ≈ 0.1745）；
        # - ε = 0 时：精确高斯解被 y_out = 15.0 一把拉到 z*_{ε=0} = 4*(8 + 15) / (1 + 36) = 92/37 ≈ 2.4865（拉开 +1.517 ≈ 8.7 σ_Q）。
        #
        # 密格与窗宽充分性说明：
        # - 全域密格 G = [-6.0, 20.0]，均匀步长 h = 0.04（共 651 点）：
        #     左端 -6.0 距主峰 > 39 σ_Q（先验 exp(-18)），右端 +20.0 越过离群值 15.0 达 10 σ_obs（先验 exp(-200)）；
        #     因每条混合对数似然 ell_m(z) <= ell_m^max = ln((1-ε)/(√(2π)*0.5) + ε/(√(2π)*5)) < -0.22，
        #     G 之外真解析积分尾质量 <= exp(9*(-0.22)) * [Φ(-6.0) + Φ(-20.0)] < 2e-10（相对主峰 Z ~ exp(-14.6) 也 < 5e-4 * 1e-6 < 1e-9）；
        #     步长 h = 0.04 ≈ 0.23 σ_Q，对高斯平滑峰的复合梯形离散误差 ~ O(exp(-2π² σ_Q² / h²)) + 端点截断 < 1e-11。
        # - 二次近似核心窗 W = [a, b] ⊂ G：取最靠近 [μ_Q - 0.64, μ_Q + 0.64]（半宽 ≈ 3.6 σ_Q）的格点对齐闭区间：
        #     窗内一致读数 |r_m| <= 1.35，由于 H_pos(z*) 在主峰处精确抵消 ln p_mix 的二阶导，F - Q 从四阶余项起步，
        #     sup_{z ∈ W} |F(z) - Q(z)| ≈ 0.018 nats；两边窗外相对质量 τ_F ≈ τ_Q ≈ 4e-4；
        #     窗 W = [a, b] 上 Q 的复合梯形求积离散度 ε_quad,Q 由有界区间 Euler-Maclaurin 端点项
        #     (h²/12)|f'(b) - f'(a)| / I_W(Q) 主导（窗边在 ~3.55 σ_Q 处 f' 非零，量级 ~2.3e-5 nats）；
        #     合成严格上界 ≈ 0.019 nats < 0.035 nats（远小于 0.05 nats），而实际 |ln_z_nl - ln_z_grid| ≈ 2.7e-4 nats。
        consistent_ys = (0.97, 0.98, 0.99, 1.00, 1.00, 1.01, 1.02, 1.03)
        y_outlier = 15.0
        obs_lines = "".join(
            f"  - {{observation_id: obs_c{k}, name_ja: 一致{k}, name_en: C{k}, kind: continuous,\n"
            f"     reads: d.x, unit: u, noise: {{family: normal, on: linear, scale: 0.5}}}}\n"
            for k in range(len(consistent_ys))
        ) + (
            "  - {observation_id: obs_out, name_ja: 離群, name_en: Out, kind: continuous,\n"
            "     reads: d.x, unit: u, noise: {family: normal, on: linear, scale: 0.5}}\n"
        )

        dm, obs = _build_single_axis_signed_model(mean_x=0.0, extra_obs=obs_lines)
        cfg = dm.model.config
        self.assertEqual(cfg.inference["surprise_eps"], 0.05)

        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        readings = [(obs[f"obs_c{k}"], 0.0, y_c, None) for k, y_c in enumerate(consistent_ys)] + [
            (obs["obs_out"], 0.0, y_outlier, None)
        ]
        findings = SA.make_findings(base, readings)

        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertEqual(res.active.axes, ("ax_a",))
        z_star = float(res.z_star[0])
        g_star = float(res.g_ax[0])
        H_star = float(res.H_ax[0, 0])

        # 在覆盖主峰与 y_out = 15.0 全域质量的密格 G = [-6.0, 20.0]（h = 0.04，651 点）上逐点调用 SA.eval_at_z
        h_grid = 0.04
        n_grid = int(round((20.0 - (-6.0)) / h_grid)) + 1
        self.assertEqual(n_grid, 651)
        z_grid = np.linspace(-6.0, 20.0, n_grid, dtype=float)
        F_grid = np.array(
            [SA.eval_at_z(base, dm, cfg, (), findings, ("ax_a",), np.array([zv], dtype=float)) for zv in z_grid],
            dtype=float,
        )
        self.assertTrue(np.all(np.isfinite(F_grid)))

        # 归一化口径照 986 行闭式：ln Z_grid = ln ∫ (2π)^(-1/2) exp(F(z)) dz
        ln_z_grid = _trapezoid_log_integral_std_normal_measure(z_grid, F_grid)
        # 抽偶下标子格（步长 2h = 0.08）验证梯形求积离散误差远小于 1e-8 nats
        ln_z_coarse_check = _trapezoid_log_integral_std_normal_measure(z_grid[::2], F_grid[::2])
        self.assertLess(abs(ln_z_grid - ln_z_coarse_check), 1.0e-8)

        # 终点二次模型 Q(z) = F(z*) + g*(z - z*) - ½ H*(z - z*)²（其全实轴 (2π)^(-1/2) 积分对数即 res.ln_z_nl）
        dz_grid = z_grid - z_star
        Q_grid = float(res.f_star) + g_star * dz_grid - 0.5 * H_star * (dz_grid * dz_grid)
        mu_Q = z_star + g_star / H_star
        sigma_Q = 1.0 / math.sqrt(H_star)

        # 格点对齐核心窗 W = [a, b] ⊂ G（半宽 ≈ 0.64 ≈ 3.67 σ_Q）
        idx_lo = int(np.searchsorted(z_grid, mu_Q - 0.64, side="left"))
        idx_hi = int(np.searchsorted(z_grid, mu_Q + 0.64, side="right")) - 1
        a_win, b_win = float(z_grid[idx_lo]), float(z_grid[idx_hi])
        self.assertLess(a_win, z_star)
        self.assertGreater(b_win, z_star)

        # 临时读法：约定 986 行给出二次闭式 ln Z_ax^NL，未规定数值检验时如何把局部窗 W = [a, b] 上的 sup|F - Q| 与两边窗外质量
        # 合成为对数积分误差上界。由严格积分分解 Z = I_W + T_{W^c}（ln I_W = ln Z + ln(1 - τ)）：
        #   |ln Z_grid - ln Z_NL|
        #     <= |ln I_W^grid(F) - ln I_W^grid(Q)| + |ln I_W^grid(Q) - ln I_W(Q)| + |ln(1 - τ_F) - ln(1 - τ_Q)|
        #     <= sup_{z ∈ W}|F(z) - Q(z)| + ε_quad,Q - ln(1 - τ_F) - ln(1 - τ_Q)
        # 其中 τ_F 为密格上 F 在 G \ W 的相对窗外质量，τ_Q 为 Q 在 R \ W 的精确高斯尾质量 Φ((a-μ_Q)/σ_Q) + Φ((μ_Q-b)/σ_Q)，
        # ε_quad,Q = |ln I_W^grid(Q) - (ln Z_NL + ln(1 - τ_Q))| 为有界窗 W 上 Q 的复合梯形离散度（Euler-Maclaurin 端点项 ~2.3e-5）。
        sup_diff_W = float(np.max(np.abs(F_grid[idx_lo : idx_hi + 1] - Q_grid[idx_lo : idx_hi + 1])))
        ln_I_W_F = _trapezoid_log_integral_std_normal_measure(
            z_grid[idx_lo : idx_hi + 1], F_grid[idx_lo : idx_hi + 1]
        )
        ln_I_W_Q_grid = _trapezoid_log_integral_std_normal_measure(
            z_grid[idx_lo : idx_hi + 1], Q_grid[idx_lo : idx_hi + 1]
        )
        # T_{G \ W}^grid(F) = [0..idx_lo] 左段梯形积分 + [idx_hi..end] 右段梯形积分（与全格梯形权重逐点可加，恒等和 = Z_grid）
        ln_T_left_F = _trapezoid_log_integral_std_normal_measure(z_grid[: idx_lo + 1], F_grid[: idx_lo + 1])
        ln_T_right_F = _trapezoid_log_integral_std_normal_measure(z_grid[idx_hi:], F_grid[idx_hi:])
        tau_F = math.exp(_logaddexp(ln_T_left_F, ln_T_right_F) - ln_z_grid)
        tau_Q = _norm_cdf((a_win - mu_Q) / sigma_Q) + _norm_sf((b_win - mu_Q) / sigma_Q)
        self.assertLess(tau_F, 1.0e-3)
        self.assertLess(tau_Q, 1.0e-3)
        # 验证梯形分段可加恒等式 I_W^grid(F) + T_{G\W}^grid(F) == Z_grid（float64 舍入 ~1e-14）
        self.assertAlmostEqual(math.exp(ln_I_W_F - ln_z_grid) + tau_F, 1.0, places=13)

        ln_I_W_Q_exact = float(res.ln_z_nl) + math.log1p(-tau_Q)
        eps_quad_Q = abs(ln_I_W_Q_grid - ln_I_W_Q_exact)
        # 有界窗 W = [a, b] 上对 f(z) = (2π)^(-1/2) exp(Q(z)) 的 Euler-Maclaurin 严格上界：
        # |T_h(f) - ∫_a^b f| <= (h²/12)|f'(b) - f'(a)| + (h⁴/720)(b - a) max_z |f''''(z)|，
        # 其中 f(z) / Z_NL = φ(u) / σ_Q（u = (z - μ_Q)/σ_Q），f'(z) / Z_NL = -u φ(u) / σ_Q²，max_z |f''''(z)| / Z_NL = 3 φ(0) / σ_Q⁵。
        u_a, u_b = (a_win - mu_Q) / sigma_Q, (b_win - mu_Q) / sigma_Q
        df_diff_over_z = abs((-u_b * _norm_pdf(u_b) + u_a * _norm_pdf(u_a)) / (sigma_Q ** 2))
        max_f4_over_z = (3.0 * _norm_pdf(0.0)) / (sigma_Q ** 5)
        em_rel_err = (
            ((h_grid ** 2) / 12.0) * df_diff_over_z
            + ((h_grid ** 4) / 720.0) * (b_win - a_win) * max_f4_over_z
        ) / (1.0 - tau_Q)
        em_quad_upper_bound = -math.log1p(-em_rel_err)
        self.assertLessEqual(eps_quad_Q, em_quad_upper_bound)
        self.assertLess(em_quad_upper_bound, 1.0e-4)

        pure_window_tail_bound = sup_diff_W - math.log1p(-tau_F) - math.log1p(-tau_Q)
        rigorous_upper_bound = pure_window_tail_bound + eps_quad_Q

        err_nl_vs_grid = abs(float(res.ln_z_nl) - ln_z_grid)
        self.assertLessEqual(err_nl_vs_grid, pure_window_tail_bound)
        self.assertLessEqual(err_nl_vs_grid, rigorous_upper_bound)
        # 上界本身约为 0.0192 nats（实际误差约 2.7e-4 nats），远小于 0.05 nats（断言 < 0.035 nats）
        self.assertLess(rigorous_upper_bound, 0.035)

        # z* 落在密格上 F 的全局主峰（z ≈ 0.970，距主峰格点 <= 1 个格距 h = 0.04，绝未被 y_out = 15.0 拉走）
        z_grid_peak = float(z_grid[int(np.argmax(F_grid))])
        self.assertLessEqual(abs(z_star - z_grid_peak), h_grid)
        self.assertLess(abs(z_star - 1.0), 0.10)

        # 同一例把 surprise_eps 设为 0.0 时，z* 被 y_out = 15.0 拉至 92/37 ≈ 2.486486（与 ε = 0.05 时的 ~0.9698 拉开 > 1.4）
        cfg_eps0 = dataclasses.replace(cfg, inference={**cfg.inference, "surprise_eps": 0.0})
        findings_eps0 = SA.make_findings(base, readings, config=cfg_eps0)
        res_eps0 = SA.marginalize_h0(base, dm, cfg_eps0, findings_eps0)
        self.assertTrue(res_eps0.valid)
        z_star_eps0 = float(res_eps0.z_star[0])
        want_z_eps0 = (4.0 * (sum(consistent_ys) + y_outlier)) / (1.0 + 9.0 * 4.0)
        self.assertAlmostEqual(z_star_eps0, want_z_eps0, places=13)
        self.assertGreater(z_star_eps0 - z_star, 1.4)

    def test_4_bounded_influence_across_linear_and_log_outlier_tiers(self):
        """第 4 条（约定 812-818 行推论）：on: linear 与 on: log 四档离群读数的有界影响、解析小余量与渐近紧致性。"""
        # 单轴 H0（ax_a, d.x mean = 1.5, loading = 1.0 -> x(z) = 1.5 + z, rates = False, t = 0.0 h）：
        # - 基底固定读数（4 条各自独立 observation_id：base_1..base_4 = 1.40, 1.45, 1.55, 1.60，normal on: linear, scale = 0.20）：
        #     关于病前中心 μ0_lin = 1.5 对称，串权均为 1.0；「不带 y」时精确驻点 z0* = 0.0（g0(0) = 0, q0* = 0），
        #     H0(0) ≈ 100.44（后验标准差 σ0 ≈ 0.0998 < 0.10，使密格对 z 卷积后的边缘噪声 √(σ0² + s²) 与单点噪声 s 仅差 2%~5%，
        #     单点 GN 与密格积分同步衰减）。在 |z| <= 0.25 内每条基底读数 |r_b| <= 1.75 -> γ_b >= 0.976, (1 - γ_b) r_b² <= 0.075，
        #     故 -F0''(z) = 1 + 25 Σ_b γ_b [1 - (1 - γ_b) r_b²] >= c0 = 90.0（强凹常数），且对称性使 H0(z) <= H0(0)。
        # - 待测单独 observation_id 连续读数 y（全病例仅此 1 条，串权 w = 1.0，不改变 base_1..base_4 串权）：
        #     (1) on: linear 组（probe_lin：reads = d.x, normal on: linear, scale = 0.50）：
        #         病前中心 μ0 = 1.5，s_wide = 10 * 0.50 = 5.0，主轴未乘 γ 信息 i_y = (1 / 0.50)² = 4.0；
        #         四档 y ∈ (3.50, 4.10, 4.70, 5.30)（对应 4.0σ, 5.2σ, 6.4σ, 7.6σ；γ* 跨越 ~7e-2 -> ~7e-11）。
        #     (2) on: log 组（probe_log：expr = exp(0.5 * d.x), normal on: log, scale = 0.15）：
        #         对一切 z ∈ R 有 μ_log(z) = exp(0.75 + 0.5 z) > 0；病前中心 μ0 = exp(0.75) ≠ 1，s_wide = 1.0（默认），
        #         d(ln μ_log)/dz = 0.5 为常数，主轴未乘 γ 信息 i_y = (0.5 / 0.15)² = 100/9 ≈ 11.111；
        #         四档 y ∈ (3.86, 4.62, 5.53, 6.52)（对应对数尺度 ~4.0σ 到 ~7.5σ；γ* 跨越 ~5e-2 -> ~1.5e-10）。
        #
        # 解析小余量推导（写明来路，零自由拍脑袋常数）：
        # 记 B(y) = -ln ε - ln p_wide(y)，D_NL(y) = ln Z_不带^NL - ln Z_带^NL。由 986 行闭式与 ell_mix(z) = -B(y) - ln(1 - γ_y(z))：
        #   D_NL(y) - B(y) = ln(1 - γ_y*) + [F0(0) - F0(z_y*)] + (0 - q_y*) + ½ ln(H_y(z_y*) / H0(0))
        # 其中：
        # - ln(1 - γ_y*) <= 0，-q_y* <= 0；
        # - 来自 H_ax 多出来的那一行：H_y(z_y*) = H0(z_y*) + γ_y* i_y，且 |z_y*| <= 0.25 内 H0(z_y*) <= H0(0) 且 H0(z_y*) >= c0，
        #   故 ½ ln(H_y(z_y*) / H0(0)) <= ½ ln(1 + γ_y* i_y / c0) <= (γ_y* i_y) / (2 c0)；
        # - 来自 GN 终点位移：在 [0, z_opt] 上 H_y(z) >= -F_y''(z) > 0，GN 自 0 单调欠阻尼移向驻点（0 <= z_y* <= z_opt），
        #   终点处 g_y(z_y*) = g0(z_y*) + γ_y* d_model,y(z_y*) >= 0 且 g0(z_y*) <= 0，故 |g0(z_y*)| <= γ_y* |d_model,y(z_y*)|；
        #   由 F0 在 [-0.25, 0.25] 上 c0-强凹得 F0(0) - F0(z_y*) <= |g0(z_y*)|² / (2 c0) <= (γ_y* d_model,y(z_y*))² / (2 c0)。
        # 合并得严格解析小余量（γ_y* 越小余量越小，γ_y* -> 0 时单调趋于 0）：
        #   margin(y) = (γ_y* i_y) / (2 c0) + (γ_y* d_model,y(z_y*))² / (2 c0)，其中 c0 = 90.0。
        base_values = (1.40, 1.45, 1.55, 1.60)
        obs_yaml = "".join(
            f"  - {{observation_id: base_{k + 1}, name_ja: 基{k + 1}, name_en: Base{k + 1}, kind: continuous,\n"
            f"     reads: d.x, unit: u, noise: {{family: normal, on: linear, scale: 0.20}}}}\n"
            for k in range(len(base_values))
        ) + (
            "  - {observation_id: probe_lin, name_ja: 探線, name_en: ProbeLin, kind: continuous,\n"
            "     reads: d.x, unit: u, noise: {family: normal, on: linear, scale: 0.50}}\n"
            "  - {observation_id: probe_log, name_ja: 探対, name_en: ProbeLog, kind: continuous,\n"
            "     expr: \"exp(0.5 * d.x)\", unit: u, noise: {family: normal, on: log, scale: 0.15}}\n"
        )
        dm, obs = _build_single_axis_signed_model(
            mean_x=1.5,
            extra_obs=obs_yaml,
            cfg_overrides={"ax_gn_tol_nats": 1.0e-18, "ax_gn_steps": 6},
        )
        cfg = dm.model.config
        self.assertEqual(cfg.inference["surprise_eps"], 0.05)
        self.assertEqual(cfg.inference["surprise_wide_log_sd"], 1.0)
        self.assertEqual(cfg.inference["surprise_wide_lin_mult"], 10.0)
        eps = float(cfg.inference["surprise_eps"])
        wide_log_sd = float(cfg.inference["surprise_wide_log_sd"])
        wide_lin_mult = float(cfg.inference["surprise_wide_lin_mult"])

        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        base_readings = [(obs[f"base_{k + 1}"], 0.0, bv, None) for k, bv in enumerate(base_values)]
        f_without = SA.make_findings(base, base_readings)
        res_without = SA.marginalize_h0(base, dm, cfg, f_without)
        self.assertTrue(res_without.valid)
        self.assertEqual(res_without.active.axes, ("ax_a",))
        self.assertAlmostEqual(float(res_without.z_star[0]), 0.0, places=14)

        # 全域密格 G = [-2.0, 5.0]，步长 h = 0.02（共 351 点）：左端 -2.0 距主峰 z = 0 达 20 σ0（σ0 ≈ 0.10），
        # 右端 +5.0 覆盖离群读数对应位置（z <= 3.80）后再留 > 12 σ0 余量，外尾质量 < 1e-20；h = 0.20 σ0 梯形离散误差 < 1e-14。
        z_grid = np.linspace(-2.0, 5.0, 351, dtype=float)
        F0_grid = np.array(
            [SA.eval_at_z(base, dm, cfg, (), f_without, ("ax_a",), np.array([zv], dtype=float)) for zv in z_grid],
            dtype=float,
        )
        ln_z_grid_without = _trapezoid_log_integral_std_normal_measure(z_grid, F0_grid)
        ln_z_nl_without = float(res_without.ln_z_nl)

        # 病前 t0 处宽分布中心 μ0（约定 815 行）：d.x(t0; z=0) = 1.5 -> linear 中心 1.5，log 中心 exp(0.5 * 1.5) = exp(0.75)
        mu0_lin = 1.5
        mu0_log = math.exp(0.5 * 1.5)
        c0_strong_concave = 90.0

        linear_tiers = (3.50, 4.10, 4.70, 5.30)
        log_tiers = (3.86, 4.62, 5.53, 6.52)

        for mode_kind, probe_obs, tiers in (
            ("linear", obs["probe_lin"], linear_tiers),
            ("log", obs["probe_log"], log_tiers),
        ):
            gaps_grid: list[float] = []
            gaps_nl_bound: list[float] = []
            gaps_nl_raw: list[float] = []
            margins: list[float] = []

            for y_val in tiers:
                readings_with = base_readings + [(probe_obs, 0.0, y_val, None)]
                f_with = SA.make_findings(base, readings_with)
                # 核对串权：全部 5 条均为独立 observation_id，串权恒为 1.0，其余读数串权不受影响
                np.testing.assert_array_equal(f_with.weights, np.ones(len(readings_with), dtype=float))

                res_with = SA.marginalize_h0(base, dm, cfg, f_with)
                self.assertTrue(res_with.valid)
                self.assertEqual(res_with.active.axes, ("ax_a",))
                zy_star = float(res_with.z_star[0])
                self.assertGreaterEqual(zy_star, 0.0)
                self.assertLessEqual(zy_star, 0.25)

                Fy_grid = np.array(
                    [SA.eval_at_z(base, dm, cfg, (), f_with, ("ax_a",), np.array([zv], dtype=float)) for zv in z_grid],
                    dtype=float,
                )
                ln_z_grid_with = _trapezoid_log_integral_std_normal_measure(z_grid, Fy_grid)
                ln_z_nl_with = float(res_with.ln_z_nl)

                # 按闭式计算 ln p_wide(y)、终点 γ_y(z_y*)、未乘 γ 主轴信息 i_y 与模型对 z 导数 d_model,y(z_y*)
                if mode_kind == "linear":
                    s_mod = 0.50
                    ln_p_wide = _wide_logpdf_linear(y_val, mu0_lin, s_mod, 0.0, wide_lin_mult)
                    mu_star = 1.5 + zy_star
                    r_star = (y_val - mu_star) / s_mod
                    ln_p_mod_star = _norm_logpdf(r_star) - math.log(s_mod)
                    i_y = 1.0 / (s_mod * s_mod)
                    d_model_z_star = (y_val - mu_star) / (s_mod * s_mod)
                else:
                    s_mod = 0.15
                    ln_p_wide = _wide_logpdf_log(y_val, mu0_log, wide_log_sd)
                    ln_mu_star = 0.5 * (1.5 + zy_star)
                    r_star = (math.log(y_val) - ln_mu_star) / s_mod
                    ln_p_mod_star = _norm_logpdf(r_star) - math.log(s_mod) - math.log(y_val)
                    # ln μ(z) = 0.75 + 0.5 z -> d(ln μ)/dz = 0.5
                    i_y = (0.5 / s_mod) ** 2
                    d_model_z_star = ((math.log(y_val) - ln_mu_star) / (s_mod * s_mod)) * 0.5

                gamma_y_star = _gamma_from_log_densities(ln_p_mod_star, ln_p_wide, eps)
                raw_upper_bound = -math.log(eps) - ln_p_wide

                # 验证推导前提 |g0(z_y*)| <= γ_y* |d_model,y(z_y*)| 严格成立（仅加 1e-15 浮点舍入保护）
                g0_at_zy = -zy_star
                for y_b in base_values:
                    rb = (y_b - (1.5 + zy_star)) / 0.20
                    gb = _gamma_from_log_densities(
                        _norm_logpdf(rb) - math.log(0.20),
                        _wide_logpdf_linear(y_b, mu0_lin, 0.20, 0.0, wide_lin_mult),
                        eps,
                    )
                    g0_at_zy += gb * ((y_b - (1.5 + zy_star)) / 0.04)
                self.assertLessEqual(abs(g0_at_zy), gamma_y_star * abs(d_model_z_star) + 1.0e-15)

                margin = (gamma_y_star * i_y) / (2.0 * c0_strong_concave) + (
                    (gamma_y_star * d_model_z_star) ** 2
                ) / (2.0 * c0_strong_concave)

                drop_grid = ln_z_grid_without - ln_z_grid_with
                drop_nl = ln_z_nl_without - ln_z_nl_with

                # (a) 密格精确积分在同一网格正权求和下精确满足 drop_grid <= -ln ε - ln p_wide(y)，只差 float64 舍入 (~1e-14 -> 1e-12)
                self.assertLessEqual(drop_grid, raw_upper_bound + 1.0e-12)

                # (b) 程序 ln_z_nl 的降幅 <= -ln ε - ln p_wide(y) + 解析小余量 margin（含 1e-12 浮点舍入余地）
                self.assertLessEqual(drop_nl, raw_upper_bound + margin + 1.0e-12)

                gaps_grid.append(raw_upper_bound - drop_grid)
                gaps_nl_bound.append((raw_upper_bound + margin) - drop_nl)
                gaps_nl_raw.append(raw_upper_bound - drop_nl)
                margins.append(margin)

            # (c) 临时读法：约定 812-818 行未明写边际化后「上界减降幅趋于 0」在精确积分与 GN 二次配方下各自减哪个上界；
            # 此处对 (a) 取 B(y) - drop_grid，对 (b) 同时检验 (B(y) + margin(y)) - drop_nl、B(y) - drop_nl 与 margin(y) 自身：
            # 四档选在差距 ∈ [7e-11, 1e-1]（远高于 float64 舍入底噪 ~1e-14），故每推进一档差距严格缩小 > 20 倍，最远档 < 1e-7 nats。
            for k in range(len(tiers) - 1):
                self.assertGreater(gaps_grid[k], 0.0)
                self.assertLess(gaps_grid[k + 1], 0.05 * gaps_grid[k])
                self.assertGreater(gaps_nl_bound[k], 0.0)
                self.assertLess(gaps_nl_bound[k + 1], 0.05 * gaps_nl_bound[k])
                self.assertGreater(gaps_nl_raw[k], 0.0)
                self.assertLess(gaps_nl_raw[k + 1], 0.05 * gaps_nl_raw[k])
                self.assertLess(margins[k + 1], 0.05 * margins[k])
            self.assertGreater(gaps_grid[-1], 0.0)
            self.assertLess(gaps_grid[-1], 1.0e-7)
            self.assertGreater(gaps_nl_bound[-1], 0.0)
            self.assertLess(gaps_nl_bound[-1], 1.0e-7)
            self.assertGreater(gaps_nl_raw[-1], 0.0)
            self.assertLess(gaps_nl_raw[-1], 1.0e-7)
            self.assertLess(margins[-1], 1.0e-7)


if __name__ == "__main__":
    unittest.main()
