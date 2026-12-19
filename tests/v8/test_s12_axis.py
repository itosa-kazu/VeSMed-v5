"""12.2 第 2 条 (lines 941-970): domain-preserving Φ injection, active-axis selection, 0-step linear estimate, and
fixed-step strictly positive-definite Gauss-Newton marginalization ln Z_ax (shared by H0, single-disease and
dual-disease nodes), plus t_m / t_obs,max horizon (line 903), scenario D & clock-shift rounding rule (12.2 第 5 条
lines 996-997), and LOO findings subsets (12.4 第 5 条 lines 1050-1054).  Small given matrices and toy systems only;
no patient."""
from __future__ import annotations

import dataclasses
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import linalg as la, stats

import _config
from _model import Model
from v8 import (
    disease as D,
    integrate_sens,
    laplace_glue,
    likelihood as lk,
    observe,
    ode_halt,
    s12_axis as SA,
    s12_base as SB,
    s12_tol,
    treatment,
)

H = 8766.0

AXES_2 = (
    "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n"
    "    - {axis_id: ax_b, name_ja: 軸B, name_en: Axis B}\n"
)

TREATMENTS_YAML = """\
module_id: tx_toy
treatments:
  - treatment_id: drug_a
    name_ja: 薬A
    name_en: Drug A
    mode: continuous
    default_route: iv
    dose_unit: mg
    standard_dose:
      default: 10.0
      prior: {distribution: lognormal, median: 10.0, log_sd: 0.2}
variables_written: [d.x]
fluxes:
  - {target: d.x, role: signed_rate, source: input.drug_a, kernel: linear, weight: -0.04}
"""


def set_cfg(text: str, **overrides) -> str:
    out = text
    for k, v in overrides.items():
        lines = out.splitlines()
        replaced = False
        for idx, ln in enumerate(lines):
            stripped = ln.lstrip()
            if stripped.startswith(f"{k}:"):
                indent = ln[:len(ln) - len(stripped)]
                lines[idx] = f"{indent}{k}: {v}"
                replaced = True
                break
        assert replaced, f"missing key {k}"
        out = "\n".join(lines) + "\n"
    return out


def load_dm(m: Model, axes_yaml: str = AXES_2, cfg_overrides: dict | None = None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        if cfg_overrides:
            m.files["model_config.yaml"] = set_cfg(_config.CONFIG_YAML, **cfg_overrides)
        m.write(root)
        pop_path = root / "patient_schema" / "pop.yaml"
        pop_text = pop_path.read_text(encoding="utf-8")
        pop_text = pop_text.replace(
            "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n",
            axes_yaml,
        )
        pop_path.write_bytes(pop_text.encode("utf-8"))
        dm = D.load(root)
    assert not dm.problems, [p.text() for p in dm.problems]
    os_ = observe.check_observations(dm.model.loaded.tree, dm.model.loaded.schema, dm.model.loaded.fluxes)
    assert not os_.problems, [p.text() for p in os_.problems]
    return dm, os_.entries


def build_linear_model(rates: bool = True, cfg_overrides: dict | None = None,
                       extra_diseases: dict[str, str] | None = None,
                       extra_obs: str = "", with_tx: bool = False,
                       extra_mech: tuple[str, list[str]] | None = None,
                       extra_files: dict[str, str] | None = None):
    """3-cell, 2-axis linear toy model with linear-Gaussian observations and linear/nonlinear toy diseases."""
    m = Model()
    m.cells.append("  - {name: d.x, name_ja: X, name_en: X, unit: u, scale: signed, category: balance}\n")
    m.cells.append("  - {name: d.y, name_ja: Y, name_en: Y, unit: u, scale: signed, category: balance}\n")
    m.cells.append("  - {name: d.pos, name_ja: P, name_en: P, unit: u, scale: linear, category: concentration}\n")
    m.pops.append("    - {name: d.x, mean: 0.0, sd: 0.0, loadings: {ax_a: 1.2, ax_b: -0.4}}\n")
    m.pops.append("    - {name: d.y, mean: 1.0, sd: 0.0, loadings: {ax_a: 0.3, ax_b: 0.9}}\n")
    m.pops.append("    - {name: d.pos, mean: 2.0, sd: 0.0, loadings: {ax_a: 0.5}}\n")
    m.bg(
        "background_inputs:\n"
        "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary, prior: {link: constant, probability: 0.5}}\n"
        "  - name: bg.hit\n"
        "    name_ja: 曝露\n"
        "    name_en: Hit\n"
        "    kind: recent_exposure\n"
        "    prior:\n"
        "      presence: {link: constant, probability: 0.1}\n"
        "      hours_before_presentation: {distribution: lognormal, median: 4.0, log_sd: 0.5}\n"
        "      intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n",
        "background_mechanisms/00_in.yaml",
    )
    m.bg(
        "variables_written: [d.y]\n"
        "events:\n"
        "  - trigger: bg.hit\n"
        "    actions:\n"
        "      - {var: d.y, op: add, value: 0.25, scale_with_intensity: add, intensity_scale: 0.1}\n",
        "background_mechanisms/01_ev.yaml",
    )
    if rates:
        m.mech(
            "  - {target: d.x, role: signed_rate, source: d.x, kernel: linear, weight: -0.05}\n"
            "  - {target: d.y, role: signed_rate, source: d.x, kernel: linear, weight: 0.02}\n"
            "  - {target: d.y, role: signed_rate, source: d.y, kernel: linear, weight: -0.03}\n",
            ["d.x", "d.y"],
        )
    if extra_mech is not None:
        m.mech(extra_mech[0], extra_mech[1], file="mechanisms/extra_m.yaml")
    if extra_files:
        for rel, text in extra_files.items():
            m.files[rel] = text
    if with_tx:
        m.files["treatments/tx.yaml"] = TREATMENTS_YAML
    obs_yaml = (
        "module_id: obs_toy\n"
        "observations:\n"
        "  - {observation_id: obs_x, name_ja: 観X, name_en: ObsX, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.5}}\n"
        "  - {observation_id: obs_y, name_ja: 観Y, name_en: ObsY, kind: continuous, reads: d.y, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.8}}\n"
        "  - {observation_id: obs_weak, name_ja: 弱, name_en: Weak, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 20.0}}\n"
        "  - {observation_id: obs_log_pos, name_ja: 対数P, name_en: LogP, kind: continuous, reads: d.pos, unit: u,\n"
        "     noise: {family: normal, on: log, scale: 0.4}}\n"
        "  - {observation_id: obs_exp_x, name_ja: 指数X, name_en: ExpX, kind: continuous, expr: \"exp(d.x)\", unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.5}}\n"
        "  - {observation_id: obs_ln_x, name_ja: 対数X, name_en: LnX, kind: continuous, expr: \"ln(d.x)\", unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.5}}\n"
        + extra_obs
    )
    m.files["observations/obs.yaml"] = obs_yaml
    m.files["diseases/lin_d.yaml"] = (
        "disease_id: lin_d\n"
        "name_ja: 線形病\n"
        "name_en: Linear Disease\n"
        "propensity:\n"
        "  form: log_hazard_per_year\n"
        "  intercept: -2.0\n"
        "  terms:\n"
        "    - {var: d.x, kernel: linear, weight: 0.4}\n"
        "onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}\n"
        "intensity: {distribution: normal, mean: 0.2, sd: 0.6}\n"
        "on_onset:\n"
        "  - {var: d.x, op: add, value: 1.5, scale_with_intensity: add, intensity_scale: 0.5}\n"
    )
    if extra_diseases:
        for rel, text in extra_diseases.items():
            m.files[f"diseases/{rel}"] = text
    return load_dm(m, cfg_overrides=cfg_overrides)


class ActiveFiltering(unittest.TestCase):
    """12.2 第 2 条 lines 949-951: A_jj >= active_axis_min_info or |b_j| >= active_axis_min_grad."""

    def test_both_thresholds_on_the_boundary(self):
        cfg = _config.config()
        min_info = cfg.inference["active_axis_min_info"]   # 0.05
        min_grad = cfg.inference["active_axis_min_grad"]   # 0.25
        axes = ("ax_0", "ax_1", "ax_2", "ax_3", "ax_4", "ax_5")
        J_t0 = np.eye(6)
        g_obs = np.array([0.0, 0.0, min_grad, -min_grad, -(min_grad - 1e-12), -0.4])
        H_obs = np.diag([min_info, min_info - 1e-12, 0.0, 0.0, 0.0, 0.2])

        act = SA.active_from_obs(J_t0, axes, g_obs, H_obs, cfg)
        self.assertFalse(hasattr(SA, "_active_from_rows"))
        self.assertEqual(act.indices, (0, 2, 3, 5))
        self.assertEqual(act.axes, ("ax_0", "ax_2", "ax_3", "ax_5"))
        self.assertEqual(act.d_ax, 4)
        # Identity projection J_t0 = I_6: exact up to float64 matrix-multiply roundoff (~1 ulp = 2.2e-16).
        np.testing.assert_allclose(act.b, g_obs, rtol=0, atol=1e-15)
        np.testing.assert_allclose(act.A, H_obs, rtol=0, atol=1e-15)

        b_act = act.b[list(act.indices)]
        A_act = act.A[np.ix_(act.indices, act.indices)]
        M = np.eye(4) + A_act
        want_gain = 0.5 * float(b_act @ np.linalg.solve(M, b_act)) - 0.5 * float(np.linalg.slogdet(M)[1])
        # Cholesky logdet vs slogdet + solve in float64 (~1e-15 roundoff -> places=14).
        self.assertAlmostEqual(SA.delta_ax_gain(b_act, A_act), want_gain, places=14)
        self.assertEqual(SA.delta_ax_gain(np.zeros(0), np.zeros((0, 0))), 0.0)

    def test_explicit_active_parameter_is_not_reselected(self):
        dm, obs = build_linear_model(rates=False, cfg_overrides={"surprise_eps": 0.0})
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [2.0]))
        # Strong reading on d.x: both ax_a and ax_b would be selected if re-selected.
        findings = SA.make_findings(base, [(obs["obs_x"], 2.0, 5.0, None)])
        auto_act = SA.select_active_h0(base, findings, dm.model.config)
        self.assertEqual(auto_act.axes, ("ax_a", "ax_b"))

        # Explicitly pass only ("ax_b",): must NOT re-select ax_a.
        forced = SA.marginalize_node(base, dm, dm.model.config, (), findings, ("ax_b",))
        self.assertTrue(forced.valid)
        self.assertEqual(forced.active.axes, ("ax_b",))
        self.assertEqual(forced.active.indices, (1,))
        self.assertEqual(forced.z_star.shape, (1,))
        self.assertEqual(forced.H_ax.shape, (1, 1))
        full = forced.z_full()
        self.assertEqual(full.shape, (2,))
        self.assertEqual(full[0], 0.0)
        # Direct element scatter into z_full(): float64 exact (~1e-16 -> places=15).
        self.assertAlmostEqual(full[1], forced.z_star[0], places=15)


class InitTimeBranches(unittest.TestCase):
    """12.2 第 2 条 lines 942-948: t_init = min({t0 - lag_i} U {max(t_traj_start, t_obs_min), t0})."""

    def test_all_branches_of_t_init_and_held_findings_before_t_traj_start(self):
        dm, obs = build_linear_model(rates=True)
        cfg = dm.model.config
        # age_years = 20.01 -> t_end = 87.66 h, so t_traj_start = -87.66 h, t_birth = -20.01 * 8766 h.
        case = SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-200.0, -30.0, 5.0])
        base = SB.pre_base(dm.model, cfg, case)
        # (20.01 - 20.0) * 8766 loses ~4 binary digits from subtracting 20.0 (~2e-11 -> places=10).
        self.assertAlmostEqual(base.t_traj_start, -0.01 * H, places=10)

        # 1. H0, no findings -> t_obs_min = t0 = 0.0 -> t_init = 0.0
        f_empty = SA.make_findings(base, [])
        self.assertEqual(SA.init_time(base, dm, (), f_empty), 0.0)
        r_empty = SA.marginalize_h0(base, dm, cfg, f_empty)
        self.assertTrue(r_empty.valid)
        self.assertEqual((r_empty.t_init, r_empty.ln_z_lin, r_empty.ln_z_nl), (0.0, 0.0, 0.0))

        # 2. H0, all findings > 0 -> t_obs_min = 5.0 -> max(t_traj_start, 5.0) = 5.0 -> min(5.0, 0.0) = 0.0
        f_pos = SA.make_findings(base, [(obs["obs_x"], 5.0, 0.2, None)])
        self.assertEqual(SA.init_time(base, dm, (), f_pos), 0.0)

        # 3. H0, finding in [t_traj_start, 0) -> t_init = -30.0
        f_mid = SA.make_findings(base, [(obs["obs_x"], -30.0, 0.2, None), (obs["obs_x"], 5.0, 0.2, None)])
        self.assertEqual(SA.init_time(base, dm, (), f_mid), -30.0)

        # 4. H0, finding < t_traj_start -> max(t_traj_start, -200) = t_traj_start -> t_init = t_traj_start
        f_early = SA.make_findings(base, [(obs["obs_y"], -200.0, 1.1, None), (obs["obs_x"], 5.0, 0.2, None)])
        # Same (20.01 - 20.0) * 8766 float64 cancellation scale (~2e-11 -> places=10).
        self.assertAlmostEqual(SA.init_time(base, dm, (), f_early), base.t_traj_start, places=10)
        r_early = SA.marginalize_h0(base, dm, cfg, f_early)
        self.assertTrue(r_early.valid)
        # Held finding at -200.0 reads P_pre(t_traj_start; z*) = Φ(mu_pre(t_traj_start), J_ax(t_traj_start) z*)
        # with no ODE stepping before t_traj_start (float64 dot-product roundoff -> 1e-12).
        pt_hold = base.mu_pre(base.t_traj_start)
        delta_hold = (pt_hold.J[:, list(r_early.active.indices)] @ r_early.z_star
                      if r_early.active.d_ax else np.zeros(base.c.n, dtype=float))
        want_y_hold, _ = SA._phi_inject(base.c, pt_hold.y, pt_hold.present, delta_hold)
        np.testing.assert_allclose(r_early.trajectory.point(-200.0).y, want_y_hold, rtol=1e-12, atol=1e-12)

        # 5. k = 1, onset (-10 h) earlier than post-t0 finding -> t_init = -10.0 (closed-form exp(0) -> places=12)
        inst_10 = (SA.Instance("lin_d", 0.0, 0.0),)   # median_h = 10 -> lag = 10 -> t_onset = -10.0
        self.assertAlmostEqual(SA.init_time(base, dm, inst_10, f_pos), -10.0, places=12)

        # 6. k = 1, finding (-30 h) earlier than onset (-10 h) -> t_init = -30.0 (exact literal -> places=12)
        self.assertAlmostEqual(SA.init_time(base, dm, inst_10, f_mid), -30.0, places=12)

        # 7. k = 1, finding (-200 h < t_traj_start) and onset (-10 h > t_traj_start) -> t_init = t_traj_start (places=10)
        self.assertAlmostEqual(SA.init_time(base, dm, inst_10, f_early), base.t_traj_start, places=10)

        # 8. k = 2, one onset earlier than t_traj_start (-87.66 h): u_tilde = 5.0 -> lag = 10 * exp(2.5) = 121.825 h
        u_deep = 5.0
        want_onset = -10.0 * math.exp(0.5 * u_deep)
        self.assertLess(want_onset, base.t_traj_start)
        inst_two = (SA.Instance("lin_d", u_deep, 0.0), SA.Instance("lin_d", 0.0, 0.5))
        # Closed-form -median_h * exp(log_sd * u_tilde) in float64 (~1e-14 -> places=12).
        self.assertAlmostEqual(SA.init_time(base, dm, inst_two, f_early), want_onset, places=12)
        z_deep = SA.eval_zero(base, dm, cfg, inst_two, f_early)
        self.assertTrue(z_deep.valid)
        act_deep = SA.select_active(base, z_deep.trajectory, f_early, cfg)
        r_deep = SA.marginalize_node(base, dm, cfg, inst_two, f_early, act_deep)
        self.assertTrue(r_deep.valid)
        self.assertAlmostEqual(r_deep.t_init, want_onset, places=12)


class ZeroActiveAxes(unittest.TestCase):
    """12.2 第 2 条 lines 951, 955: d_ax = 0 -> Δ^act = 0 and ln Z^NL = ln Z^lin = F(0)."""

    def test_d_ax_zero_for_h0_and_single_disease(self):
        dm, obs = build_linear_model(rates=True)
        cfg = dm.model.config
        # 10 h chronic span so J_ax(t0) stays O(1) (~0.6-0.7); obs_x selects axes while obs_weak (sigma=20) gives d_ax=0.
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0 + 10.0 / H, {"bg.sex_female": {"present": False}}, [], [4.0]))
        self.assertGreater(SA.select_active_h0(base, SA.make_findings(base, [(obs["obs_x"], 4.0, 0.0, None)]), cfg).d_ax, 0)
        findings = SA.make_findings(base, [(obs["obs_weak"], 4.0, 0.0, None)])

        res_h0 = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res_h0.valid)
        self.assertEqual(res_h0.active.d_ax, 0)
        self.assertEqual(res_h0.delta_act, 0.0)
        self.assertEqual(res_h0.ln_z_lin, res_h0.f0)
        self.assertEqual(res_h0.ln_z_nl, res_h0.f0)
        self.assertEqual((res_h0.z_star.shape, res_h0.H_ax.shape, res_h0.grad_norm), ((0,), (0, 0), 0.0))
        self.assertEqual(res_h0.rounds, [])
        self.assertEqual((res_h0.stats["gn_steps"], res_h0.stats["sens_walks"], res_h0.stats["value_walks"]), (0, 0, 1))
        self.assertEqual((res_h0.stats["f_gain"], res_h0.stats["z_step_norm"]), (0.0, 0.0))

        inst = (SA.Instance("lin_d", -0.5, 0.4),)
        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        self.assertTrue(zero.valid)
        act_d = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(act_d.d_ax, 0)
        res_d = SA.marginalize_node(base, dm, cfg, inst, findings, act_d)
        self.assertTrue(res_d.valid)
        self.assertEqual(res_d.active.d_ax, 0)
        self.assertEqual(res_d.ln_z_nl, zero.f0)
        self.assertEqual(res_d.ln_z_lin, zero.f0)
        self.assertEqual(res_d.ln_pi_marg, zero.ln_pi0)


class LinearGaussianExact(unittest.TestCase):
    """Linear-Gaussian small system: 1 GN step reaches the closed-form truth; 3 GN steps stay there."""

    def closed_form_expm(self, t_traj_start: float, dm, cfg, inst: SA.Instance, obs_specs):
        """Purely analytical closed-form (z*, H, F(0), ln Z) propagated from the 20-year start at t_traj_start via
        exact matrix exponentials expm(M * dt), with zero numerical ODE calls anywhere."""
        M = np.array([[-0.05, 0.0], [0.02, -0.03]])
        y_start = np.array([0.0, 1.0])
        J_start = np.array([[1.2, -0.4], [0.3, 0.9]])

        def pre_xy(t: float):
            dt = max(0.0, float(t) - float(t_traj_start))
            Phi0 = la.expm(M * dt)
            return Phi0 @ y_start, Phi0 @ J_start

        d = dm.diseases[inst.disease_id]
        lag = d.lag.median_h * math.exp(d.lag.log_sd * inst.u_tilde)
        t_on = -lag
        xi = d.intensity.mean + d.intensity.sd * inst.xi_tilde
        t_obs_min = min(t for _, t, _, _ in obs_specs)
        t_init = min(t_on, max(t_traj_start, t_obs_min), 0.0)

        mu_init, J_init = pre_xy(t_init)
        jump = np.array([1.5 + 0.5 * xi, 0.0])

        def state_and_sens(t: float):
            Phi = la.expm(M * (t - t_init))
            mu = Phi @ mu_init
            S = Phi @ J_init
            if t > t_on:
                mu = mu + la.expm(M * (t - t_on)) @ jump
            return mu, S

        mu_on, J_on = pre_xy(t_on)
        dt_pres = cfg.model["presentation_window_h"]
        f_prop0 = d.intercept + 0.4 * float(mu_on[0]) + math.log(dt_pres) - math.log(H)
        g_prop = 0.4 * J_on[0, :].copy()

        w_obs, _ = laplace_glue.compute_series_weights(
            [(f"obs_{which}", float(t)) for which, t, _, _ in obs_specs],
            rho_inf=float(cfg.inference["series_corr_floor"]),
            tau_h=float(cfg.inference["series_corr_tau_h"]),
        )
        f_obs0 = 0.0
        g_obs = np.zeros(2)
        H_ax = np.eye(2)
        for idx_m, (which, t, y_read, sigma) in enumerate(obs_specs):
            wm = float(w_obs[idx_m])
            mu_t, S_t = state_and_sens(t)
            row_idx = 0 if which == "x" else 1
            pred0 = float(mu_t[row_idx])
            s_vec = S_t[row_idx, :]
            f_obs0 += wm * float(stats.norm.logpdf(y_read, loc=pred0, scale=sigma))
            g_obs += wm * ((y_read - pred0) / (sigma ** 2)) * s_vec
            H_ax += wm * np.outer(s_vec, s_vec) / (sigma ** 2)

        f0 = f_obs0 + f_prop0
        g0 = g_obs + g_prop
        z_true = np.linalg.solve(H_ax, g0)
        ln_z_true = f0 + 0.5 * float(g0 @ z_true) - 0.5 * float(np.linalg.slogdet(H_ax)[1])
        return z_true, H_ax, f0, ln_z_true

    def closed_form_on_same_walk(self, base, dm, cfg, inst: SA.Instance, obs_specs):
        """Closed-form Gaussian integral formed directly from the z = 0 ode23s walk (same rtol = ode_rtol_acute)."""
        d = dm.diseases[inst.disease_id]
        lag = d.lag.median_h * math.exp(d.lag.log_sd * inst.u_tilde)
        t_on = -lag
        xi = d.intensity.mean + d.intensity.sd * inst.xi_tilde
        t_obs_min = min(t for _, t, _, _ in obs_specs)
        t_init = min(t_on, max(base.t_traj_start, t_obs_min), 0.0)
        t_stop = max(t for _, t, _, _ in obs_specs)

        y_ref, _, _, _, _ = SB.start_state(base.c, dm.model.loaded.schema)
        rtol = float(cfg.inference["ode_rtol_acute"])
        atol = s12_tol.atol(base.c, y_ref, rtol, float(cfg.inference["ode_atol_zero"]))
        p_init = base.mu_pre(t_init)
        on_pre = (integrate_sens.Onset(t=t_on, xi=xi, actions=d.on_onset, name="lin_d"),)

        pre_ts = sorted({t for _, t, _, _ in obs_specs if t < 0.0})
        post_ts = sorted({t for _, t, _, _ in obs_specs if t > 0.0})
        r1 = integrate_sens.run(
            c=base.c, y0=np.where(p_init.present, p_init.y, 0.0), present0=p_init.present.copy(),
            t0=t_init, t_stop=0.0, inputs0=base.sch.inputs_at(base.c, base.t_end + t_init),
            onsets=on_pre, S0=p_init.J.copy(), t_out=pre_ts,
            rtol=rtol, atol=atol, linear=integrate_sens.LINEAR, sens=True,
            max_steps=cfg.inference["ode_max_steps_acute"], own_jacobian=True,
        )
        assert r1.halt is None
        r2 = integrate_sens.run(
            c=base.c, y0=np.where(r1.present_end, r1.y_end, 0.0), present0=r1.present_end.copy(),
            t0=0.0, t_stop=t_stop, inputs0={}, onsets=(), S0=r1.S_end[:, :2].copy(), t_out=post_ts,
            rtol=rtol, atol=atol, linear=integrate_sens.LINEAR, sens=True,
            max_steps=cfg.inference["ode_max_steps_acute"], own_jacobian=True,
        )
        assert r2.halt is None
        at_time = {}
        for k, tt in enumerate(r1.t.tolist()):
            at_time[float(tt)] = (r1.y[k], r1.S[k, :, :2])
        for k, tt in enumerate(r2.t.tolist()):
            at_time[float(tt)] = (r2.y[k], r2.S[k, :, :2])

        idx = base.c.index()
        ix, iy = idx["d.x"], idx["d.y"]
        p_on = base.mu_pre(t_on)
        dt_pres = cfg.model["presentation_window_h"]
        f_prop0 = d.intercept + 0.4 * float(p_on.y[ix]) + math.log(dt_pres) - math.log(H)
        g_prop = 0.4 * p_on.J[ix, :].copy()

        w_obs, _ = laplace_glue.compute_series_weights(
            [(f"obs_{which}", float(t)) for which, t, _, _ in obs_specs],
            rho_inf=float(cfg.inference["series_corr_floor"]),
            tau_h=float(cfg.inference["series_corr_tau_h"]),
        )
        f_obs0 = 0.0
        g_obs = np.zeros(2)
        H_ax = np.eye(2)
        for idx_m, (which, t, y_read, sigma) in enumerate(obs_specs):
            wm = float(w_obs[idx_m])
            y_t, S_t = at_time[float(t)]
            cell_i = ix if which == "x" else iy
            pred0 = float(y_t[cell_i])
            s_vec = S_t[cell_i, :]
            f_obs0 += wm * float(stats.norm.logpdf(y_read, loc=pred0, scale=sigma))
            g_obs += wm * ((y_read - pred0) / (sigma ** 2)) * s_vec
            H_ax += wm * np.outer(s_vec, s_vec) / (sigma ** 2)

        f0 = f_obs0 + f_prop0
        g0 = g_obs + g_prop
        z_true = np.linalg.solve(H_ax, g0)
        ln_z_true = f0 + 0.5 * float(g0 @ z_true) - 0.5 * float(np.linalg.slogdet(H_ax)[1])
        return z_true, H_ax, f0, ln_z_true

    def test_one_step_hits_closed_form_and_three_steps_do_not_move(self):
        # 10 h chronic span so J_ax(t_init) is O(1) and z* moves O(1) (~0.8) in 1 step.
        age = 20.0 + 10.0 / H
        dm1, obs1 = build_linear_model(rates=True, cfg_overrides={"ax_gn_steps": 1, "surprise_eps": 0.0})
        dm3, obs3 = build_linear_model(rates=True, cfg_overrides={"ax_gn_steps": 3, "surprise_eps": 0.0})
        case = SB.CaseInputs(age, {"bg.sex_female": {"present": False}}, [], [-9.0, 4.0, 12.0])
        base1 = SB.pre_base(dm1.model, dm1.model.config, case)
        base3 = SB.pre_base(dm3.model, dm3.model.config, case)

        inst = SA.Instance("lin_d", -0.4, 0.3)   # lag = 10 * exp(-0.2) = 8.187 h -> t_on = -8.187 h in (-9.0, 0.0)
        specs = [("x", -9.0, 0.8, 0.5), ("x", 4.0, 2.4, 0.5), ("y", 12.0, 0.1, 0.8)]
        z_walk, H_walk, f0_walk, ln_z_walk = self.closed_form_on_same_walk(base1, dm1, dm1.model.config, inst, specs)
        z_expm, H_expm, f0_expm, ln_z_expm = self.closed_form_expm(-10.0, dm1, dm1.model.config, inst, specs)
        self.assertGreater(float(np.linalg.norm(z_walk)), 0.5)

        f1 = SA.make_findings(base1, [(obs1["obs_x"], -9.0, 0.8, None), (obs1["obs_x"], 4.0, 2.4, None),
                                      (obs1["obs_y"], 12.0, 0.1, None)])
        f3 = SA.make_findings(base3, [(obs3["obs_x"], -9.0, 0.8, None), (obs3["obs_x"], 4.0, 2.4, None),
                                      (obs3["obs_y"], 12.0, 0.1, None)])

        r1 = SA.marginalize_node(base1, dm1, dm1.model.config, (inst,), f1, (0, 1))
        r3 = SA.marginalize_node(base3, dm3, dm3.model.config, (inst,), f3, (0, 1))
        self.assertTrue(r1.valid and r3.valid)
        self.assertEqual((r1.stats["gn_steps"], r1.stats["final_sens_ran"]), (1, True))

        # Both r1 at z = 0 and closed_form_on_same_walk run the identical z = 0 ode23s walk (float64 roundoff -> 1e-13).
        self.assertAlmostEqual(r1.f0, f0_walk, places=13)
        np.testing.assert_allclose(r1.z_star, z_walk, rtol=1e-12, atol=1e-12)
        # r1's endpoint walk at z* uses ode_rtol_acute = 1e-5 with adaptive steps on y(t; z*), differing from z = 0
        # step sizes at O(ode_rtol_acute = 1e-5) -> rtol=2e-5 (atol=2e-4 on |ln Z| ~ 12; grad_norm ~ O(10 * rtol)).
        np.testing.assert_allclose(r1.H_ax, H_walk, rtol=2e-5, atol=2e-5)
        np.testing.assert_allclose(r1.ln_z_nl, ln_z_walk, rtol=2e-5, atol=2e-4)
        self.assertLess(r1.grad_norm, 2e-4)

        # Multi-tier check against purely analytical expm from the 20-year start:
        # integrate_sens implements ode23s (order-2 advancing step y+ = y + h k2 with order-3 local error estimate
        # O(h^3) controlled per step to rtol without local extrapolation), so step size h ~ rtol^(1/3) and global
        # accumulated error scales as O(rtol^(2/3)): each 1000x tightening in rtol shrinks global error by 1000^(2/3) = 100x.
        # Tier 0 (default rtol_chronic = 1e-6, rtol_acute = 1e-5): (1e-5)^(2/3) = 4.6e-4 -> abs <= 1e-3, rel <= 1e-4.
        np.testing.assert_allclose(r1.f0, f0_expm, rtol=1e-4, atol=1e-3)
        np.testing.assert_allclose(r1.ln_z_nl, ln_z_expm, rtol=1e-4, atol=1e-3)
        err0_f0 = abs(r1.f0 - f0_expm)
        err0_lnz = abs(r1.ln_z_nl - ln_z_expm)

        # Tier 1 (1000x tighter: rtol_chronic = 1e-9, rtol_acute = 1e-8, atol_zero = 1e-10):
        # global error ~ (1e-8)^(2/3) = 4.6e-6 (~100x smaller than Tier 0) -> abs <= 1e-5, rel <= 1e-6.
        dm_t1, obs_t1 = build_linear_model(rates=True,
                                           cfg_overrides={"ax_gn_steps": 1, "ode_rtol_chronic": 1.0e-9,
                                                          "ode_rtol_acute": 1.0e-8, "ode_atol_zero": 1.0e-10,
                                                          "surprise_eps": 0.0})
        base_t1 = SB.pre_base(dm_t1.model, dm_t1.model.config, case)
        ft1 = SA.make_findings(base_t1, [(obs_t1["obs_x"], -9.0, 0.8, None), (obs_t1["obs_x"], 4.0, 2.4, None),
                                         (obs_t1["obs_y"], 12.0, 0.1, None)])
        rt1 = SA.marginalize_node(base_t1, dm_t1, dm_t1.model.config, (inst,), ft1, (0, 1))
        np.testing.assert_allclose(rt1.f0, f0_expm, rtol=1e-6, atol=1e-5)
        np.testing.assert_allclose(rt1.z_star, z_expm, rtol=1e-6, atol=1e-5)
        np.testing.assert_allclose(rt1.H_ax, H_expm, rtol=1e-6, atol=1e-5)
        np.testing.assert_allclose(rt1.ln_z_nl, ln_z_expm, rtol=1e-6, atol=1e-5)
        err1_f0 = abs(rt1.f0 - f0_expm)
        err1_lnz = abs(rt1.ln_z_nl - ln_z_expm)

        # Tier 2 (another 1000x tighter: rtol_chronic = 1e-12, rtol_acute = 1e-11, atol_zero = 1e-13):
        # global error ~ (1e-11)^(2/3) = 4.6e-8 (another ~100x smaller), proving zero systematic discrepancy.
        dm_t2, obs_t2 = build_linear_model(rates=True,
                                           cfg_overrides={"ax_gn_steps": 1, "ode_rtol_chronic": 1.0e-12,
                                                          "ode_rtol_acute": 1.0e-11, "ode_atol_zero": 1.0e-13,
                                                          "surprise_eps": 0.0})
        base_t2 = SB.pre_base(dm_t2.model, dm_t2.model.config, case)
        ft2 = SA.make_findings(base_t2, [(obs_t2["obs_x"], -9.0, 0.8, None), (obs_t2["obs_x"], 4.0, 2.4, None),
                                         (obs_t2["obs_y"], 12.0, 0.1, None)])
        rt2 = SA.marginalize_node(base_t2, dm_t2, dm_t2.model.config, (inst,), ft2, (0, 1))
        np.testing.assert_allclose(rt2.f0, f0_expm, rtol=1e-8, atol=1e-7)
        np.testing.assert_allclose(rt2.z_star, z_expm, rtol=1e-8, atol=1e-7)
        np.testing.assert_allclose(rt2.H_ax, H_expm, rtol=1e-8, atol=1e-7)
        np.testing.assert_allclose(rt2.ln_z_nl, ln_z_expm, rtol=1e-8, atol=1e-7)
        err2_f0 = abs(rt2.f0 - f0_expm)
        err2_lnz = abs(rt2.ln_z_nl - ln_z_expm)
        # Theoretical 1000^(2/3) = 100x global error reduction per tier (require > 50x shrinkage at each step).
        self.assertLess(err1_f0, 0.02 * err0_f0)
        self.assertLess(err2_f0, 0.02 * err1_f0)
        self.assertLess(err1_lnz, 0.02 * err0_lnz)
        self.assertLess(err2_lnz, 0.02 * err1_lnz)

        # 3 steps stay at the 1-step solution: z moves by at most O(ode_rtol_acute = 1e-5), while ln Z near the
        # stationary point varies only quadratically O(||dz||^2) ~ 1e-10 (checked at 1e-8).
        np.testing.assert_allclose(r3.z_star, r1.z_star, rtol=1e-5, atol=1e-5)
        np.testing.assert_allclose(r3.ln_z_nl, r1.ln_z_nl, rtol=1e-8, atol=1e-8)

        # Static linear-Gaussian (zero ODE drift): 1 step exact to float64 roundoff (~1e-14), 3 steps identical.
        dm0_1, obs0_1 = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 1, "surprise_eps": 0.0})
        dm0_3, obs0_3 = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 3, "surprise_eps": 0.0})
        b0_1 = SB.pre_base(dm0_1.model, dm0_1.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [2.0]))
        b0_3 = SB.pre_base(dm0_3.model, dm0_3.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [2.0]))
        s0_1 = SA.marginalize_h0(b0_1, dm0_1, dm0_1.model.config,
                                 SA.make_findings(b0_1, [(obs0_1["obs_x"], 2.0, 1.7, None), (obs0_1["obs_y"], 2.0, -0.5, None)]))
        s0_3 = SA.marginalize_h0(b0_3, dm0_3, dm0_3.model.config,
                                 SA.make_findings(b0_3, [(obs0_3["obs_x"], 2.0, 1.7, None), (obs0_3["obs_y"], 2.0, -0.5, None)]))
        self.assertLess(s0_1.grad_norm, 1e-13)
        self.assertAlmostEqual(s0_1.ln_z_lin, s0_1.ln_z_nl, places=14)
        np.testing.assert_allclose(s0_3.z_star, s0_1.z_star, rtol=0, atol=1e-14)
        self.assertAlmostEqual(s0_3.ln_z_nl, s0_1.ln_z_nl, places=14)


class PositiveDefinitePrecision(unittest.TestCase):
    """12.2 第 2 条 lines 957-962: H_ax = I + sum (R_m S_ax)^T (R_m S_ax) >= I (propensity curvature omitted)."""

    def test_negative_propensity_curvature_leaves_h_ax_strictly_above_identity(self):
        convex_prop = (
            "disease_id: convex_d\n"
            "name_ja: 凸率病\n"
            "name_en: Convex Propensity\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -5.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 2.0, weight: 3.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(rates=False, extra_diseases={"convex_d.yaml": convex_prop})
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # True -d²F/dz_a² at z=0 is 1 + (1.2 / 0.5)^2 - 3.0 * (2.0 * 1.2)^2 = -10.52 < 0 (indefinite Hessian!).
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, 0.0, None)])
        inst_c = (SA.Instance("convex_d", 0.0, 0.0),)
        zero_c = SA.eval_zero(base, dm, dm.model.config, inst_c, findings)
        self.assertTrue(zero_c.valid)
        act_c = SA.select_active(base, zero_c.trajectory, findings, dm.model.config)
        res = SA.marginalize_node(base, dm, dm.model.config, inst_c, findings, act_c)
        self.assertTrue(res.valid)
        eigs = np.linalg.eigvalsh(res.H_ax)
        # H_ax = I + R^T R >= I up to float64 symmetric eigensolver roundoff (1e-12).
        self.assertTrue(np.all(eigs >= 1.0 - 1e-12), eigs)
        self.assertTrue(math.isfinite(res.ln_z_nl))
        L = res.cov_cholesky()
        # Lower-triangular zero upper entries (1e-15) and Cholesky factor product L L^T = H_ax^{-1} in float64 (1e-12).
        np.testing.assert_allclose(L, np.tril(L), rtol=0, atol=1e-15)
        np.testing.assert_allclose(L @ L.T, np.linalg.inv(res.H_ax), rtol=1e-12, atol=1e-12)


class BacktrackingAndFullRounds(unittest.TestCase):
    """12.2 第 2 条 lines 965-966 & 第 5 条 scenario D line 996: backtracking up to ax_gn_backtrack_max, early exit vs full
    rounds, and per-round trace (F_start, ‖g_ax‖, tried α outcomes, accepted α, endpoint F(z*) & ‖g_ax(z*)‖)."""

    def test_exhausting_backtrack_max_stops_early_without_extra_sens_walk(self):
        sharp_prop = (
            "disease_id: sharp_d\n"
            "name_ja: 急壁病\n"
            "name_en: Sharp Penalty\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -1.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 8.0, weight: -10.0}\n"
            "    - {var: d.x, kernel: linear, weight: 81.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 3, "ax_gn_backtrack_max": 4},
                                     extra_diseases={"sharp_d.yaml": sharp_prop})
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_weak"], 1.0, 0.0, None)])
        res = SA.marginalize_node(base, dm, dm.model.config, (SA.Instance("sharp_d", 0.0, 0.0),), findings, ("ax_a",))
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["gn_steps"], 0)
        self.assertEqual(res.stats["gn_rounds_entered"], 1)
        self.assertEqual(res.stats["backtracks"], 4)
        self.assertEqual(res.stats["line_search_trials"], 4)
        self.assertTrue(res.stats["early_stopped"])
        self.assertFalse(res.stats["final_sens_ran"])
        self.assertEqual(res.stats["sens_walks"], 1)
        self.assertEqual(res.stats["value_walks"], 4)
        np.testing.assert_array_equal(res.z_star, np.zeros(1))

        # Per-round trace: 1 round entered, 4 α trials all not_improved, accepted_alpha is None (JSON null)
        self.assertEqual(len(res.rounds), 1)
        rnd = res.rounds[0]
        self.assertIsNone(rnd["accepted_alpha"])
        # Same z = 0 evaluation reported in round 0 and NodeResult (float64 exact -> places=14).
        self.assertAlmostEqual(rnd["f_start"], res.f0, places=14)
        self.assertAlmostEqual(rnd["grad_norm_start"], res.grad_norm, places=14)
        self.assertEqual([t["alpha"] for t in rnd["trials"]], [1.0, 0.5, 0.25, 0.125])
        self.assertTrue(all(t["outcome"] == SA.OUTCOME_NOT_IMPROVED
                            and t["failure_reason"] is None and t["failure_detail"] is None
                            for t in rnd["trials"]))
        self.assertEqual((res.stats["f_gain"], res.stats["z_step_norm"]), (0.0, 0.0))
        dumped = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertIsNone(dumped["rounds"][0]["accepted_alpha"])

    def test_backtracking_halves_across_domain_invalid_trial_points(self):
        # Under domain-preserving Φ (lines 942-948), t_init injection on d.pos (mean 2.0, loading 0.5) stays strictly
        # positive even at α=1 (z_a ≈ -7.10 -> d.pos(0) ≈ 0.339 > 0, zero INIT_OUT_OF_DOMAIN).
        # 1) Non-negative derived drv.margin = 3.0 + 0.5 * d.x crosses < 0 at α=1 (d.x ≈ -8.52 -> drv.margin ≈ -1.26)
        #    and triggers scenario D halving; α=0.5 (d.x ≈ -4.26 -> drv.margin ≈ +0.87 >= 0) is valid and accepted.
        drv_yaml = (
            "module_id: drv_toy\n"
            "derived:\n"
            "  - {name: drv.margin, name_ja: 余裕, name_en: Margin, unit: u, category: concentration,\n"
            "     expr: \"3.0 + 0.5 * d.x\"}\n"
        )
        dm, obs = build_linear_model(
            rates=False,
            cfg_overrides={"ax_gn_steps": 1, "ax_gn_backtrack_max": 4, "surprise_eps": 0.0},
            extra_files={"mechanisms/drv.yaml": drv_yaml},
        )
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, -10.0, None)])
        res = SA.marginalize_node(base, dm, dm.model.config, (), findings, ("ax_a",))
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["gn_steps"], 1)
        self.assertEqual(res.stats["backtracks"], 1)
        self.assertEqual(res.stats["line_search_trials"], 2)
        self.assertEqual(res.stats["trial_failures"].get(SA.INIT_OUT_OF_DOMAIN, 0), 0)
        self.assertGreaterEqual(res.stats["trial_failures"].get(ode_halt.AT_BREAKPOINT, 0), 1)
        self.assertGreater(res.f_star, res.f0)

        rnd = res.rounds[0]
        self.assertEqual(rnd["accepted_alpha"], 0.5)
        t0_rec = rnd["trials"][0]
        self.assertEqual(t0_rec["alpha"], 1.0)
        self.assertEqual(t0_rec["outcome"], SA.OUTCOME_INVALID)
        self.assertIsNone(t0_rec["f_trial"])
        self.assertEqual(t0_rec["failure_reason"], ode_halt.AT_BREAKPOINT)
        # First named failure detail records the offending derived quantity, negative value, and domain boundary.
        self.assertIsInstance(t0_rec["failure_detail"], str)
        self.assertIn("drv.margin = -", t0_rec["failure_detail"])
        self.assertIn("不为负", t0_rec["failure_detail"])
        self.assertEqual(rnd["trials"][1]["alpha"], 0.5)
        self.assertEqual(rnd["trials"][1]["outcome"], SA.OUTCOME_ACCEPTED)
        self.assertIsNone(rnd["trials"][1]["failure_reason"])
        self.assertIsNone(rnd["trials"][1]["failure_detail"])
        dumped_bt = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertEqual(dumped_bt["rounds"][0]["trials"][0]["failure_detail"], t0_rec["failure_detail"])

        # 2) Subsequent ODE crossing (d(d.pos)/dt = d.x): Φ keeps d.pos(0) ≈ 0.339 > 0 at α=1, then ODE walk over
        #    [0, 0.1] crosses d.pos < 0 (STATE_OUT_OF_DOMAIN) and halves to α=0.5 where d.pos(0.1) ≈ 0.397 > 0.
        dm_ode, obs_ode = build_linear_model(
            rates=False,
            cfg_overrides={"ax_gn_steps": 1, "ax_gn_backtrack_max": 4, "surprise_eps": 0.0},
            extra_mech=("  - {target: d.pos, role: signed_rate, source: d.x, kernel: linear, weight: 1.0}\n", ["d.pos"]),
        )
        base_ode = SB.pre_base(dm_ode.model, dm_ode.model.config,
                               SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.1]))
        f_ode = SA.make_findings(base_ode, [(obs_ode["obs_x"], 0.1, -10.0, None)])
        res_ode = SA.marginalize_node(base_ode, dm_ode, dm_ode.model.config, (), f_ode, ("ax_a",))
        self.assertTrue(res_ode.valid)
        self.assertEqual(res_ode.stats["gn_steps"], 1)
        self.assertEqual(res_ode.stats["backtracks"], 1)
        self.assertEqual(res_ode.stats["trial_failures"].get(SA.INIT_OUT_OF_DOMAIN, 0), 0)
        self.assertEqual(res_ode.stats["trial_failures"].get(ode_halt.STATE_OUT_OF_DOMAIN, 0), 1)
        self.assertEqual(res_ode.rounds[0]["trials"][0]["failure_reason"], ode_halt.STATE_OUT_OF_DOMAIN)
        self.assertEqual(res_ode.rounds[0]["accepted_alpha"], 0.5)
        self.assertGreater(res_ode.f_star, res_ode.f0)

    def test_running_full_gn_steps_adds_one_final_sensitivity_walk(self):
        dm, obs = build_linear_model(
            rates=False,
            cfg_overrides={"ax_gn_steps": 3, "ax_gn_backtrack_max": 4, "surprise_eps": 0.0},
        )
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_exp_x"], 1.0, 8.0, None)])
        res = SA.marginalize_h0(base, dm, dm.model.config, findings)
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["gn_steps"], 3)
        self.assertFalse(res.stats["early_stopped"])
        self.assertTrue(res.stats["final_sens_ran"])
        self.assertEqual(res.stats["sens_walks"], 4)
        self.assertEqual(len(res.rounds), 3)
        f_seq = [r["f_start"] for r in res.rounds] + [res.f_star]
        self.assertTrue(all(a < b for a, b in zip(f_seq, f_seq[1:])), f_seq)
        # Endpoint stats mirror NodeResult fields and quadratic completion in float64 (~1e-15 -> places=14).
        self.assertAlmostEqual(res.stats["f0"], res.f0, places=14)
        self.assertAlmostEqual(res.stats["f_star"], res.f_star, places=14)
        self.assertAlmostEqual(res.stats["f_gain"], res.f_star - res.f0, places=14)
        self.assertAlmostEqual(res.stats["grad_norm_star"], res.grad_norm, places=14)
        self.assertAlmostEqual(res.stats["z_step_norm"], float(np.linalg.norm(res.z_star)), places=14)
        self.assertLess(res.stats["grad_norm_star"], res.stats["grad_norm_0"])
        quad = 0.5 * float(res.g_ax @ np.linalg.solve(res.H_ax, res.g_ax)) - 0.5 * float(np.linalg.slogdet(res.H_ax)[1])
        self.assertAlmostEqual(res.ln_z_nl, res.f_star + quad, places=14)


class TrialInvalidAtZero(unittest.TestCase):
    """12.2 第 5 条 scenario D: z = 0 failure -> trial_invalid, counted, no exception."""

    def test_state_crossing_at_zero_marks_node_trial_invalid(self):
        bad_disease = (
            "disease_id: crash_d\n"
            "name_ja: 越界病\n"
            "name_en: Crash Disease\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 4.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.pos, op: subtract, value: 10.0, scale_with_intensity: none}\n"
        )
        dm, obs = build_linear_model(rates=True, extra_diseases={"crash_d.yaml": bad_disease})
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [2.0]))
        findings = SA.make_findings(base, [(obs["obs_x"], 2.0, 0.5, None)])

        zero = SA.eval_zero(base, dm, dm.model.config, (SA.Instance("crash_d", 0.0, 0.0),), findings)
        self.assertFalse(zero.valid)
        self.assertEqual(zero.status, SA.TRIAL_INVALID)
        self.assertEqual(zero.f0, -math.inf)
        self.assertEqual(zero.ln_pi0, -math.inf)
        self.assertIsNotNone(zero.stats["failure_reason"])

        res = SA.marginalize_node(base, dm, dm.model.config, (SA.Instance("crash_d", 0.0, 0.0),), findings, ("ax_a",))
        self.assertFalse(res.valid)
        self.assertEqual(res.status, SA.TRIAL_INVALID)
        self.assertEqual(res.ln_z_nl, -math.inf)
        self.assertEqual(res.ln_z_lin, -math.inf)
        self.assertEqual(res.stats["failure_reason"], ode_halt.AT_BREAKPOINT)
        self.assertEqual(res.rounds, [])
        dumped_bad = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertEqual(dumped_bad["status"], SA.TRIAL_INVALID)
        self.assertIsNone(dumped_bad["ln_z_nl"])

        # Observation prediction out of domain at z = 0 (d.x = 0 -> ln(d.x) fails) -> trial_invalid
        bad_obs_f = SA.make_findings(base, [(obs["obs_ln_x"], 2.0, 0.0, None)])
        res_obs = SA.marginalize_h0(base, dm, dm.model.config, bad_obs_f)
        self.assertFalse(res_obs.valid)
        self.assertEqual(res_obs.status, SA.TRIAL_INVALID)
        self.assertEqual(res_obs.stats["failure_reason"], SA.OBSERVATION_INVALID)

    def test_step_limit_accumulated_across_t0_in_one_forward_walk(self):
        dm, obs = build_linear_model(rates=True)
        case = SB.CaseInputs(20.02, {"bg.sex_female": {"present": False}}, [], [-12.0, 40.0])
        base = SB.pre_base(dm.model, dm.model.config, case)
        findings = SA.make_findings(base, [(obs["obs_x"], -12.0, 0.1, None), (obs["obs_y"], 40.0, 0.9, None)])
        inst = (SA.Instance("lin_d", 0.0, 0.0),)

        ok_zero = SA.eval_zero(base, dm, dm.model.config, inst, findings)
        self.assertTrue(ok_zero.valid)
        w_info = ok_zero.stats["walks"][0]
        self.assertEqual(len(w_info["segments"]), 2)      # pre-t0 and post-t0 segments in one forward walk
        n_pre = w_info["segments"][0]["accepted"] + w_info["segments"][0]["rejected"]
        n_post = w_info["segments"][1]["accepted"] + w_info["segments"][1]["rejected"]
        total = n_pre + n_post
        self.assertGreater(n_pre, 1)
        self.assertGreater(n_post, 2)

        # Limit = total - 1: Run 1 succeeds, Run 2 hits the combined budget and stops by ODE_MAX_STEPS!
        cfg_short = dataclasses.replace(dm.model.config,
                                        inference={**dm.model.config.inference, "ode_max_steps_acute": total - 1})
        bad_zero = SA.eval_zero(base, dm, cfg_short, inst, findings)
        self.assertFalse(bad_zero.valid)
        self.assertEqual(bad_zero.status, SA.TRIAL_INVALID)
        self.assertEqual(bad_zero.stats["failure_reason"], ode_halt.ODE_MAX_STEPS)
        self.assertEqual(bad_zero.stats["ode_steps_accepted"] + bad_zero.stats["ode_steps_rejected"], total - 1)
        self.assertTrue(any("ODE_MAX_STEPS" in msg and f"上限 {total - 1}" in msg
                            for msg in bad_zero.stats["failure_detail"]), bad_zero.stats["failure_detail"])

        # Limit = total: arrives cleanly!
        cfg_exact = dataclasses.replace(dm.model.config,
                                        inference={**dm.model.config.inference, "ode_max_steps_acute": total})
        exact_zero = SA.eval_zero(base, dm, cfg_exact, inst, findings)
        self.assertTrue(exact_zero.valid)


class BaseIntegrandLooAndSensitivity(unittest.TestCase):
    """ln pi0, student_t intensity, LOO findings subset, cross-t0 sensitivity vs FD, config & JSON checks."""

    def test_ln_pi0_student_t_dual_same_disease_loo_and_json(self):
        flow_disease = (
            "disease_id: flow_d\n"
            "name_ja: 流病\n"
            "name_en: Flowing Disease\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -3.0\n"
            "  terms:\n"
            "    - {var: d.y, kernel: linear, weight: 0.25}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 8.0, log_sd: 0.4}\n"
            "intensity: {distribution: student_t, df: 4.0, mean: 1.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 0.6, scale_with_intensity: exp, intensity_scale: 0.3}\n"
            "variables_written: [d.x]\n"
            "fluxes:\n"
            "  - target: d.x\n"
            "    role: signed_rate\n"
            "    source: disease.intensity\n"
            "    kernel: linear\n"
            "    weight: 0.05\n"
            "    gates:\n"
            "      - {var: disease.time_since_onset_h, transform: sigmoid, midpoint: 4.0, slope: 0.5}\n"
        )
        dm, obs = build_linear_model(
            rates=True,
            cfg_overrides={"surprise_eps": 0.0},
            extra_diseases={"flow_d.yaml": flow_disease},
            with_tx=True,
        )
        cfg = dm.model.config
        # 10 h chronic span so J_ax(t0) stays O(1) (~0.6-0.7) under hourly -0.05 / -0.03 decay.
        case = SB.CaseInputs(
            age_years=20.0 + 10.0 / H,
            reported={"bg.sex_female": {"present": True},
                      "bg.hit": {"present": True, "hours_before_presentation": 3.0, "intensity": 0.2}},
            treatments=[{"treatment_id": "drug_a", "start_h": 2.0, "stop_h": 10.0, "dose": 20.0}],
            t_obs=[-6.0, 0.0, 12.0],
        )
        base = SB.pre_base(dm.model, cfg, case)

        # Dual same-disease instances (flow_d, flow_d) -> automatic #1, #2 labels and Student-t std prior
        insts = (SA.Instance("flow_d", 0.1, -0.5), SA.Instance("flow_d", -0.2, 0.8))
        want_prior = (float(stats.norm.logpdf(0.1)) + float(stats.t.logpdf(-0.5, df=4.0))
                      + float(stats.norm.logpdf(-0.2)) + float(stats.t.logpdf(0.8, df=4.0)))
        # Direct closed-form float64 sum of standard normal + Student-t logpdfs (~1e-15 -> places=14).
        self.assertAlmostEqual(SA.std_prior_logpdf(dm, insts), want_prior, places=14)

        findings = SA.make_findings(base, [
            (obs["obs_x"], -6.0, 0.4, None),
            (obs["obs_y"], 0.0, 1.8, None),
            (obs["obs_x"], 12.0, 2.5, None),
        ])
        zero = SA.eval_zero(base, dm, cfg, insts, findings)
        self.assertTrue(zero.valid)
        # Same float64 addition f0 + ln_std_prior (~1e-15 -> places=14).
        self.assertAlmostEqual(zero.ln_pi0, zero.f0 + want_prior, places=14)
        self.assertAlmostEqual(SA.log_pi0(zero.f0, dm, insts), zero.ln_pi0, places=14)

        act = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(act.d_ax, 2)
        lin = SA.linear_estimate(base, zero, findings, act)
        res = SA.marginalize_node(base, dm, cfg, insts, findings, act)
        self.assertTrue(res.valid)
        # Both evaluate z = 0 with identical state steps; float64 array-packing / summation order differs at < 1e-13 (places=12).
        self.assertAlmostEqual(res.ln_z_lin, lin.ln_z_lin, places=12)
        self.assertAlmostEqual(res.ln_pi_lin, lin.ln_pi_lin, places=12)
        self.assertAlmostEqual(res.ln_pi_marg, res.ln_z_nl + want_prior, places=14)

        # Verify forward-sensitivity gradient g_ax against central finite differences of F(z) across t0, bg.hit jump,
        # dual flow_d onsets & gated fluxes, and post-t0 drug_a treatment at points with O(1) gradient (away from optimum):
        # Using nonlinear obs_exp_x at t = 12 h with ax_gn_steps = 1 leaves z^(1) far from convergence (|g_j| > 0.5).
        # Pairing ode_rtol_acute = 1e-9 (delta F <= 1e-8) with central-difference step h = 5e-4 balances O(h^2) ~ 2.5e-7
        # truncation error and delta F / (2h) ~ 1e-5 / |g| relative step-jitter noise -> checked at rtol=1e-5, atol=1e-5.
        findings_fd = SA.make_findings(base, [
            (obs["obs_x"], -6.0, 0.4, None),
            (obs["obs_y"], 0.0, 1.8, None),
            (obs["obs_exp_x"], 12.0, 15.0, None),
        ])
        cfg_fd = dataclasses.replace(
            cfg,
            inference={**cfg.inference, "ode_rtol_acute": 1.0e-9, "ode_atol_zero": 1.0e-11, "ax_gn_steps": 1},
        )
        res_fd = SA.marginalize_node(base, dm, cfg_fd, insts, findings_fd, act)
        self.assertTrue(res_fd.valid)
        self.assertTrue(np.all(np.abs(res_fd.g_ax) > 0.5), res_fd.g_ax)
        h = 5.0e-4

        def central_diff_grad(z_eval: np.ndarray) -> np.ndarray:
            fp0 = SA.eval_at_z(base, dm, cfg_fd, insts, findings_fd, act, z_eval + np.array([h, 0.0]))
            fm0 = SA.eval_at_z(base, dm, cfg_fd, insts, findings_fd, act, z_eval - np.array([h, 0.0]))
            fp1 = SA.eval_at_z(base, dm, cfg_fd, insts, findings_fd, act, z_eval + np.array([0.0, h]))
            fm1 = SA.eval_at_z(base, dm, cfg_fd, insts, findings_fd, act, z_eval - np.array([0.0, h]))
            return np.array([(fp0 - fm0) / (2.0 * h), (fp1 - fm1) / (2.0 * h)])

        fd_g_star = central_diff_grad(res_fd.z_star)
        np.testing.assert_allclose(res_fd.g_ax, fd_g_star, rtol=1e-5, atol=1e-5)
        fd_g_zero = central_diff_grad(np.zeros(2))
        np.testing.assert_allclose(float(np.linalg.norm(fd_g_zero)), res_fd.stats["grad_norm_0"], rtol=1e-5, atol=1e-5)

        # LOO (12.4 第 5 条): drop findings via subset() vs fresh make_findings(), H0 reselects active set
        loo_readings = [(obs["obs_weak"], 12.0, 0.0, None), (obs["obs_y"], 0.0, 5.0, None)]
        f_two = SA.make_findings(base, loo_readings)
        self.assertGreaterEqual(SA.select_active_h0(base, f_two, cfg).d_ax, 1)
        f_sub = f_two.subset([0])            # drops obs_y @ 0.0, leaving only obs_weak @ 12.0
        f_fresh = SA.make_findings(base, [loo_readings[0]])
        h0_sub = SA.marginalize_h0(base, dm, cfg, f_sub)
        h0_fresh = SA.marginalize_h0(base, dm, cfg, f_fresh)
        self.assertEqual(h0_sub.active.d_ax, 0)
        self.assertEqual(h0_sub.ln_z_nl, h0_fresh.ln_z_nl)

        # JSON serializability (allow_nan=False rejects nan / inf / non-JSON types)
        dumped_res = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        dumped_stats = json.loads(json.dumps(res.stats, allow_nan=False))
        dumped_zero = json.loads(json.dumps(zero.to_dict(), allow_nan=False))
        self.assertEqual(dumped_res["status"], "ok")
        self.assertEqual(dumped_stats["sens_walks"], res.stats["sens_walks"])
        self.assertEqual(len(dumped_res["rounds"]), res.stats["gn_rounds_entered"])
        self.assertEqual(dumped_zero["status"], "ok")

        # Missing inference_config key raises KeyError (never silently defaulted)
        for key in ("ode_rtol_acute", "ode_atol_zero", "ode_max_steps_acute",
                    "active_axis_min_info", "active_axis_min_grad",
                    "ax_gn_steps", "ax_gn_switch_q_nats", "ax_gn_tol_nats", "ax_gn_backtrack_max"):
            bad_inf = dict(cfg.inference)
            del bad_inf[key]
            bad_cfg = dataclasses.replace(cfg, inference=bad_inf)
            with self.assertRaises(KeyError):
                SA.marginalize_h0(base, dm, bad_cfg, findings)


class DomainPreservingPhiInjection(unittest.TestCase):
    """12.2 第 2 条 lines 942-948 & line 964: C¹ domain-preserving Φ(μ, J z) and diagonal chain factor D_Φ across all
    1.2 cell classes (unbounded log / log_capacity / signed, absent log, non-negative linear at μ > 0 and μ = 0,
    [0, 1] proportion at μ ∈ {0, 0.6, 1}) and all three injection sites (t_init, pre-t_traj_start hold, propensity)."""

    def test_phi_and_d_phi_across_all_cell_domains_and_all_three_sites(self):
        m = Model()
        m.cells.extend([
            "  - {name: d.abs_lg, name_ja: 空対数, name_en: AbsLog, unit: u, scale: log, category: load,"
            " absent_by_default: true}\n",
            "  - {name: d.cap, name_ja: 容量, name_en: Cap, unit: u, scale: log_capacity, category: capacity}\n",
            "  - {name: d.frac, name_ja: 比率, name_en: Frac, unit: u, scale: linear, category: fraction}\n",
            "  - {name: d.frac_one, name_ja: 満比率, name_en: FracOne, unit: u, scale: linear, category: occupancy}\n",
            "  - {name: d.frac_zero, name_ja: 零比率, name_en: FracZero, unit: u, scale: linear, category: fraction}\n",
            "  - {name: d.lg, name_ja: 対数, name_en: LogC, unit: u, scale: log, category: concentration}\n",
            "  - {name: d.pos, name_ja: 非負, name_en: Pos, unit: u, scale: linear, category: concentration}\n",
            "  - {name: d.pos_zero, name_ja: 零非負, name_en: PosZero, unit: u, scale: linear, category: concentration}\n",
            "  - {name: d.sig, name_ja: 符号, name_en: Sig, unit: u, scale: signed, category: balance}\n",
        ])
        m.pops.extend([
            "    - {name: d.cap, mean: 0.1, sd: 0.0, loadings: {ax_a: 0.6}}\n",
            "    - {name: d.frac, mean: 0.6, sd: 0.0, loadings: {ax_a: 0.8}}\n",
            "    - {name: d.frac_one, mean: 1.0, sd: 0.0, loadings: {ax_a: 0.5}}\n",
            "    - {name: d.frac_zero, mean: 0.0, sd: 0.0, loadings: {ax_a: 0.5}}\n",
            "    - {name: d.lg, mean: 0.4, sd: 0.0, loadings: {ax_a: -0.8}}\n",
            "    - {name: d.pos, mean: 2.0, sd: 0.0, loadings: {ax_a: 1.0}}\n",
            "    - {name: d.pos_zero, mean: 0.0, sd: 0.0, loadings: {ax_a: 0.7}}\n",
            "    - {name: d.sig, mean: -0.5, sd: 0.0, loadings: {ax_a: 1.2}}\n",
        ])
        m.bg(
            "background_inputs:\n"
            "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary,"
            " prior: {link: constant, probability: 0.5}}\n",
            "background_mechanisms/00_in.yaml",
        )
        m.files["observations/obs.yaml"] = (
            "module_id: obs_phi\n"
            "observations:\n"
            "  - {observation_id: obs_sig, name_ja: 観S, name_en: S, kind: continuous, reads: d.sig, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 0.5}}\n"
            "  - {observation_id: obs_pos, name_ja: 観P, name_en: P, kind: continuous, reads: d.pos, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_pos_zero, name_ja: 観P0, name_en: P0, kind: continuous, reads: d.pos_zero, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_frac, name_ja: 観F, name_en: F, kind: continuous, reads: d.frac, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_frac_zero, name_ja: 観F0, name_en: F0, kind: continuous, reads: d.frac_zero, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_frac_one, name_ja: 観F1, name_en: F1, kind: continuous, reads: d.frac_one, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_lg, name_ja: 観L, name_en: L, kind: continuous, reads: d.lg, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
            "  - {observation_id: obs_cap, name_ja: 観C, name_en: C, kind: continuous, reads: d.cap, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 1.0}}\n"
        )
        m.files["diseases/phi_d.yaml"] = (
            "disease_id: phi_d\n"
            "name_ja: 保域病\n"
            "name_en: Phi Disease\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -2.0\n"
            "  terms:\n"
            "    - {var: d.pos, kernel: linear, weight: 1.5}\n"
            "    - {var: d.frac, kernel: linear, weight: 2.0}\n"
            "    - {var: d.pos_zero, kernel: linear, weight: 0.8}\n"
            "    - {var: d.frac_one, kernel: linear, weight: 0.6}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = load_dm(m, cfg_overrides={"ax_gn_steps": 1, "ax_gn_backtrack_max": 4, "surprise_eps": 0.0})
        cfg = dm.model.config
        # age = 20.01 -> t_traj_start = -87.66 h: finding at -200.0 h sits in the pre-t_traj_start held segment,
        # t_init = -87.66 h, propensity is read at t_onset = -10.0 h, and findings at 2.0 h read the walked state.
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-200.0, 2.0]))
        idx = base.c.index()
        inst = (SA.Instance("phi_d", 0.0, 0.0),)

        # Exact z = 0 restoration on all cells including μ = 0 and μ = 1 boundary cells (δ = 0 -> d_Φ = 1 on present).
        pt0 = base.mu_pre(base.t_traj_start)
        p_zero, d_zero = SA._phi_inject(base.c, pt0.y, pt0.present, np.zeros(base.c.n, dtype=float))
        np.testing.assert_array_equal(p_zero, np.where(pt0.present, pt0.y, 0.0))
        np.testing.assert_array_equal(d_zero, np.where(pt0.present, 1.0, 0.0))

        # Analytical closed-form Φ and d_Φ for zero-drift system as a function of scalar z_a:
        specs_meta = {
            "d.cap": ("unb", 0.1, 0.6),
            "d.frac": ("unit", 0.6, 0.8),
            "d.frac_one": ("unit", 1.0, 0.5),
            "d.frac_zero": ("unit", 0.0, 0.5),
            "d.lg": ("unb", 0.4, -0.8),
            "d.pos": ("nonneg", 2.0, 1.0),
            "d.pos_zero": ("nonneg", 0.0, 0.7),
            "d.sig": ("unb", -0.5, 1.2),
        }

        def exact_cell_phi(name: str, z_a: float) -> tuple[float, float]:
            kind, mu, j = specs_meta[name]
            delta = j * z_a
            if kind == "unb":
                return mu + delta, j
            if kind == "nonneg":
                if delta >= 0.0:
                    return mu + delta, j
                if mu > 0.0:
                    e = math.exp(delta / mu)
                    return mu * e, e * j
                return 0.0, 0.0
            if delta == 0.0:
                return mu, j
            if delta < 0.0:
                if mu > 0.0:
                    e = math.exp(delta / mu)
                    return mu * e, e * j
                return 0.0, 0.0
            if mu < 1.0:
                rem = 1.0 - mu
                e = math.exp(-delta / rem)
                return 1.0 - rem * e, e * j
            return 1.0, 0.0

        dt_pres = cfg.model["presentation_window_h"]
        prop_weights = [("d.pos", 1.5), ("d.frac", 2.0), ("d.pos_zero", 0.8), ("d.frac_one", 0.6)]

        def exact_f_g_H(z_a: float, items_spec: list[tuple[str, float, float]]) -> tuple[float, float, float]:
            f_val = -2.0 + math.log(dt_pres) - math.log(H) - 0.5 * z_a * z_a
            g_val = -z_a
            h_val = 1.0
            for cname, w in prop_weights:
                p_c, s_c = exact_cell_phi(cname, z_a)
                f_val += w * p_c
                g_val += w * s_c
            for cname, y_read, sig in items_spec:
                p_c, s_c = exact_cell_phi(cname, z_a)
                f_val += float(stats.norm.logpdf(y_read, loc=p_c, scale=sig))
                g_val += ((y_read - p_c) / (sig * sig)) * s_c
                h_val += (s_c / sig) ** 2
            return f_val, g_val, h_val

        # Zero-drift verification: zero compiled fluxes and zero onset actions/fluxes -> state & S are constant in t.
        self.assertEqual(len(base.c.x_role), 0)
        self.assertEqual(dm.diseases["phi_d"].on_onset, ())
        self.assertEqual(dm.diseases["phi_d"].fluxes, ())

        # Case A: negative step z_neg pushes naive linear μ + J·z_neg strictly < 0 on all bounded cells, while Φ stays
        # strictly inside 1.2 domains and matches exact closed-form (F, g_ax, H_ax) to float64 roundoff (places=13).
        neg_readings = [
            (obs["obs_pos"], -200.0, 0.1, None),
            (obs["obs_frac"], -200.0, 0.1, None),
            (obs["obs_sig"], 2.0, -5.3, None),
            (obs["obs_pos_zero"], 2.0, 0.2, None),
            (obs["obs_frac_zero"], 2.0, 0.2, None),
            (obs["obs_frac_one"], 2.0, 0.3, None),
            (obs["obs_lg"], 2.0, 1.0, None),
            (obs["obs_cap"], 2.0, -0.5, None),
        ]
        neg_spec = [
            ("d.pos", 0.1, 1.0), ("d.frac", 0.1, 1.0), ("d.sig", -5.3, 0.5),
            ("d.pos_zero", 0.2, 1.0), ("d.frac_zero", 0.2, 1.0), ("d.frac_one", 0.3, 1.0),
            ("d.lg", 1.0, 1.0), ("d.cap", -0.5, 1.0),
        ]
        f_neg = SA.make_findings(base, neg_readings)
        res_neg = SA.marginalize_node(base, dm, cfg, inst, f_neg, ("ax_a",))
        self.assertTrue(res_neg.valid)
        self.assertEqual(res_neg.stats["trial_failures"], {})
        z_neg = float(res_neg.z_star[0])
        for cname in ("d.pos", "d.pos_zero", "d.frac", "d.frac_zero", "d.frac_one"):
            naive_lin = float(pt0.y[idx[cname]] + pt0.J[idx[cname], 0] * z_neg)
            self.assertLess(naive_lin, 0.0, f"{cname}: naive μ + J·z_neg = {naive_lin} did not cross < 0")

        pt_held_neg = res_neg.trajectory.point(-200.0)
        pt_walk_neg = res_neg.trajectory.point(2.0)
        self.assertFalse(bool(pt_held_neg.present[idx["d.abs_lg"]]))
        self.assertTrue(math.isnan(float(pt_held_neg.y[idx["d.abs_lg"]])))
        for cname in specs_meta:
            want_p, _ = exact_cell_phi(cname, z_neg)
            self.assertAlmostEqual(float(pt_held_neg.y[idx[cname]]), want_p, places=13)
            self.assertAlmostEqual(float(pt_walk_neg.y[idx[cname]]), want_p, places=13)
        f0_want, _, _ = exact_f_g_H(0.0, neg_spec)
        fs_want, gs_want, hs_want = exact_f_g_H(z_neg, neg_spec)
        self.assertAlmostEqual(res_neg.f0, f0_want, places=13)
        self.assertAlmostEqual(res_neg.f_star, fs_want, places=13)
        self.assertAlmostEqual(float(res_neg.g_ax[0]), gs_want, places=13)
        self.assertAlmostEqual(float(res_neg.H_ax[0, 0]), hs_want, places=13)

        # Case B: positive step z_pos pushes naive linear μ + J·z_pos strictly > 1 on all [0, 1] cells, while Φ stays
        # in [0, 1] and matches exact closed-form (F, g_ax, H_ax) to float64 roundoff (places=13).
        pos_readings = [
            (obs["obs_pos"], -200.0, 4.5, None),
            (obs["obs_frac"], -200.0, 0.95, None),
            (obs["obs_sig"], 2.0, 5.0, None),
            (obs["obs_pos_zero"], 2.0, 1.5, None),
            (obs["obs_frac_zero"], 2.0, 0.8, None),
            (obs["obs_frac_one"], 2.0, 0.9, None),
            (obs["obs_lg"], 2.0, -1.5, None),
            (obs["obs_cap"], 2.0, 1.5, None),
        ]
        pos_spec = [
            ("d.pos", 4.5, 1.0), ("d.frac", 0.95, 1.0), ("d.sig", 5.0, 0.5),
            ("d.pos_zero", 1.5, 1.0), ("d.frac_zero", 0.8, 1.0), ("d.frac_one", 0.9, 1.0),
            ("d.lg", -1.5, 1.0), ("d.cap", 1.5, 1.0),
        ]
        f_pos = SA.make_findings(base, pos_readings)
        res_pos = SA.marginalize_node(base, dm, cfg, inst, f_pos, ("ax_a",))
        self.assertTrue(res_pos.valid)
        self.assertEqual(res_pos.stats["trial_failures"], {})
        z_pos = float(res_pos.z_star[0])
        for cname in ("d.frac", "d.frac_zero", "d.frac_one"):
            naive_lin = float(pt0.y[idx[cname]] + pt0.J[idx[cname], 0] * z_pos)
            self.assertGreater(naive_lin, 1.0, f"{cname}: naive μ + J·z_pos = {naive_lin} did not cross > 1")

        pt_held_pos = res_pos.trajectory.point(-200.0)
        pt_walk_pos = res_pos.trajectory.point(2.0)
        self.assertEqual(float(pt_walk_pos.y[idx["d.frac_one"]]), 1.0)
        for cname in specs_meta:
            want_p, _ = exact_cell_phi(cname, z_pos)
            self.assertAlmostEqual(float(pt_held_pos.y[idx[cname]]), want_p, places=13)
            self.assertAlmostEqual(float(pt_walk_pos.y[idx[cname]]), want_p, places=13)
        fs_pos, gs_pos, hs_pos = exact_f_g_H(z_pos, pos_spec)
        self.assertAlmostEqual(res_pos.f_star, fs_pos, places=13)
        self.assertAlmostEqual(float(res_pos.g_ax[0]), gs_pos, places=13)
        self.assertAlmostEqual(float(res_pos.H_ax[0, 0]), hs_pos, places=13)

        # Fallback INIT_OUT_OF_DOMAIN still triggers when μ_pre itself is non-finite.
        bad_y = base.at_t0.y.copy()
        bad_y[idx["d.pos"]] = math.nan
        bad_base = dataclasses.replace(base, at_t0=dataclasses.replace(base.at_t0, y=bad_y))
        bad_zero = SA.eval_zero(bad_base, dm, cfg, (), SA.make_findings(bad_base, []))
        self.assertFalse(bad_zero.valid)
        self.assertEqual(bad_zero.status, SA.TRIAL_INVALID)
        self.assertEqual(bad_zero.stats["failure_reason"], SA.INIT_OUT_OF_DOMAIN)


class ClockShiftBoundaryClampAndStop(unittest.TestCase):
    """12.2 第 5 条 line 997: age-to-case clock shift clamps endpoint rounding within
    16 * eps_mach * max(|t0_age|, |t_ev_age|, 1.0) and applies once; larger overshoot raises AxisStop."""

    def test_clock_shift_within_16_eps_clamps_and_applies_once_beyond_stops(self):
        eps = float(np.finfo(float).eps)

        def calc_tol(t0_a: float, ev_a: float) -> float:
            return 16.0 * eps * max(abs(float(t0_a)), abs(float(ev_a)), 1.0)

        # 1) Direct unit checks on _shift_event_time across all three max(|t0_age|, |t_ev_age|, 1.0) scales:
        # 1a) Scale 1.0 (t0_age = 0.0, interval [t_lo, t_hi] = [-0.5, -0.25] -> max(|t0|, |t_ev|, 1.0) == 1.0):
        t_lo, t_hi = -0.5, -0.25
        self.assertEqual(SA._shift_event_time(-0.375, 0.0, t_lo, t_hi, "区间内"), -0.375)
        tol_unit = calc_tol(0.0, t_lo)
        self.assertEqual(tol_unit, 16.0 * eps)

        ev_lo_1ulp = float(np.nextafter(t_lo, -np.inf))
        tc_lo_1ulp = float(ev_lo_1ulp - 0.0)
        self.assertLess(tc_lo_1ulp, t_lo)
        self.assertLessEqual(float(t_lo - tc_lo_1ulp), calc_tol(0.0, ev_lo_1ulp))
        self.assertEqual(SA._shift_event_time(ev_lo_1ulp, 0.0, t_lo, t_hi, "左越1ulp"), t_lo)

        ev_lo_eq = float(t_lo - tol_unit)
        tc_lo_eq = float(ev_lo_eq - 0.0)
        self.assertEqual(float(t_lo - tc_lo_eq), calc_tol(0.0, ev_lo_eq))
        self.assertEqual(SA._shift_event_time(ev_lo_eq, 0.0, t_lo, t_hi, "左恰达界"), t_lo)

        ev_lo_over = float(np.nextafter(ev_lo_eq, -np.inf))
        tc_lo_over = float(ev_lo_over - 0.0)
        over_lo = float(t_lo - tc_lo_over)
        allow_lo = calc_tol(0.0, ev_lo_over)
        self.assertGreater(over_lo, allow_lo)
        with self.assertRaises(SA.AxisStop) as cm_lo:
            SA._shift_event_time(ev_lo_over, 0.0, t_lo, t_hi, "左超1ulp")
        self.assertEqual(cm_lo.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)
        for piece in ("左超1ulp", repr(tc_lo_over), repr(t_lo), f"{over_lo:.16g}", f"{allow_lo:.16g}"):
            self.assertIn(piece, str(cm_lo.exception))

        ev_hi_1ulp = float(np.nextafter(t_hi, np.inf))
        tc_hi_1ulp = float(ev_hi_1ulp - 0.0)
        self.assertGreater(tc_hi_1ulp, t_hi)
        self.assertLessEqual(float(tc_hi_1ulp - t_hi), calc_tol(0.0, ev_hi_1ulp))
        self.assertEqual(SA._shift_event_time(ev_hi_1ulp, 0.0, t_lo, t_hi, "右越1ulp"), t_hi)

        ev_hi_eq = float(t_hi + tol_unit)
        tc_hi_eq = float(ev_hi_eq - 0.0)
        self.assertEqual(float(tc_hi_eq - t_hi), calc_tol(0.0, ev_hi_eq))
        self.assertEqual(SA._shift_event_time(ev_hi_eq, 0.0, t_lo, t_hi, "右恰达界"), t_hi)

        ev_hi_over = float(np.nextafter(ev_hi_eq, np.inf))
        tc_hi_over = float(ev_hi_over - 0.0)
        over_hi = float(tc_hi_over - t_hi)
        allow_hi = calc_tol(0.0, ev_hi_over)
        self.assertGreater(over_hi, allow_hi)
        with self.assertRaises(SA.AxisStop) as cm_hi:
            SA._shift_event_time(ev_hi_over, 0.0, t_lo, t_hi, "右超1ulp")
        self.assertEqual(cm_hi.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)
        for piece in ("右超1ulp", repr(tc_hi_over), repr(t_hi), f"{over_hi:.16g}", f"{allow_hi:.16g}"):
            self.assertIn(piece, str(cm_hi.exception))

        # 1b) Large |t0_age| scale (t0_age = 262144.0 = 2^18, interval [-20.0, -10.0] -> max == |t0_age|):
        t0_big = 262144.0
        tol_big = calc_tol(t0_big, t0_big - 20.0)
        ev_big_lo_eq = float((t0_big - 20.0) - tol_big)
        self.assertEqual(float(-20.0 - (ev_big_lo_eq - t0_big)), calc_tol(t0_big, ev_big_lo_eq))
        self.assertEqual(SA._shift_event_time(ev_big_lo_eq, t0_big, -20.0, -10.0, "大t0左恰达界"), -20.0)
        ev_big_lo_over = float(np.nextafter(ev_big_lo_eq, -np.inf))
        self.assertGreater(float(-20.0 - (ev_big_lo_over - t0_big)), calc_tol(t0_big, ev_big_lo_over))
        with self.assertRaises(SA.AxisStop) as cm_big_lo:
            SA._shift_event_time(ev_big_lo_over, t0_big, -20.0, -10.0, "大t0左超1ulp")
        self.assertEqual(cm_big_lo.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)

        ev_big_hi_eq = float((t0_big - 10.0) + tol_big)
        self.assertEqual(float((ev_big_hi_eq - t0_big) - (-10.0)), calc_tol(t0_big, ev_big_hi_eq))
        self.assertEqual(SA._shift_event_time(ev_big_hi_eq, t0_big, -20.0, -10.0, "大t0右恰达界"), -10.0)
        ev_big_hi_over = float(np.nextafter(ev_big_hi_eq, np.inf))
        self.assertGreater(float((ev_big_hi_over - t0_big) - (-10.0)), calc_tol(t0_big, ev_big_hi_over))
        with self.assertRaises(SA.AxisStop) as cm_big_hi:
            SA._shift_event_time(ev_big_hi_over, t0_big, -20.0, -10.0, "大t0右超1ulp")
        self.assertEqual(cm_big_hi.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)

        # 1c) Large |t_ev_age| scale (t0_age = 0.0, interval [-262144.0, -10.0] -> max == |t_ev_age|):
        ev_ev_lo_1ulp = float(np.nextafter(-262144.0, -np.inf))
        self.assertEqual(SA._shift_event_time(ev_ev_lo_1ulp, 0.0, -262144.0, -10.0, "大ev左越1ulp"), -262144.0)
        with self.assertRaises(SA.AxisStop) as cm_ev_lo:
            SA._shift_event_time(-262144.0 - 1.0e-6, 0.0, -262144.0, -10.0, "大ev左超界")
        self.assertEqual(cm_ev_lo.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)

        # 2) Wiring layer (_pre_t0_schedule) & forward-walk verification with ODE tolerance read from ctx (2.4):
        dm80, obs80 = build_linear_model(rates=False, with_tx=True)
        case80 = SB.CaseInputs(
            80.0,
            {"bg.sex_female": {"present": False},
             "bg.hit": {"present": True, "hours_before_presentation": 1.0, "intensity": 0.0}},
            [],
            [-5.0, 0.0],
        )
        base80 = SB.pre_base(dm80.model, dm80.model.config, case80)
        self.assertEqual(base80.t_end, 525960.0)
        idx80 = base80.c.index()
        ipos80, ix80, iy80 = idx80["d.pos"], idx80["d.x"], idx80["d.y"]

        def analytical_state(dx: float, dy: float) -> np.ndarray:
            out = np.zeros(base80.c.n, dtype=float)
            out[ipos80] = 2.0
            out[ix80] = float(dx)
            out[iy80] = float(dy)
            return out

        def assert_within_ode_tol(got: np.ndarray, want: np.ndarray, ctx: SA._NodeContext) -> None:
            got_a = np.asarray(got, dtype=float)
            want_a = np.asarray(want, dtype=float)
            diff = np.abs(got_a - want_a)
            bound = ctx.cfg.rtol * np.abs(want_a) + ctx.atol
            self.assertTrue(
                bool(np.all(diff <= bound)),
                f"|got - want| = {diff.tolist()} > rtol * |want| + atol = {bound.tolist()}",
            )

        class _FixedChangesSchedule:
            def __init__(self, inner, fixed_changes):
                self._inner = inner
                self._fixed_changes = tuple(fixed_changes)

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def changes(self, c, t_a, t_b):
                return self._fixed_changes

        # 2a) Right endpoint Onset: j.t = 525959.0 <= tw_b, while j.t - t_end = -1.0 > t_pre_end; clamps & acts once.
        t_pre_end = -1.0 - 7.0 * (2.0 ** -37)
        self.assertEqual(base80.t_end + t_pre_end, 525959.0)
        self.assertGreater(float(525959.0 - base80.t_end), t_pre_end)
        self.assertLessEqual(float((525959.0 - base80.t_end) - t_pre_end), calc_tol(base80.t_end, 525959.0))
        ctx80 = SA._build_context(base80, dm80, dm80.model.config, (),
                                  SA.make_findings(base80, [(obs80["obs_y"], -5.0, 1.0, None)]))
        in0_hi, ch_hi, on_hi = SA._pre_t0_schedule(ctx80, t_pre_end)
        self.assertEqual(len(on_hi), 1)
        self.assertEqual(on_hi[0].t, t_pre_end)
        r_hi = integrate_sens.run(
            c=base80.c,
            y0=np.where(ctx80.pt_init.present, ctx80.pt_init.y, 0.0),
            present0=ctx80.pt_init.present.copy(),
            t0=ctx80.t_init,
            t_stop=t_pre_end,
            inputs0=in0_hi,
            changes=ch_hi,
            onsets=on_hi,
            rtol=ctx80.cfg.rtol,
            atol=ctx80.atol,
            linear=integrate_sens.LINEAR,
            sens=False,
            max_steps=ctx80.cfg.max_steps,
            own_jacobian=True,
        )
        self.assertIsNone(r_hi.halt)
        assert_within_ode_tol(r_hi.y_end, analytical_state(0.0, 1.0 + 0.25), ctx80)

        # 2b) Left endpoint Change + Onset via np.nextafter(tw_a, +inf): strictly > tw_a on age clock, lands on t_init
        #     on subtracting t_end; each appears once at t_init, and walk matches both analytical & interior reference.
        t_init_lo = -481490.0
        tw_a_lo = max(base80.sch.t_start, base80.t_end + t_init_lo)
        self.assertEqual(tw_a_lo, 44470.0)
        t_ev_lo = float(np.nextafter(tw_a_lo, np.inf))
        self.assertGreater(t_ev_lo, tw_a_lo)
        tc_lo_raw = float(t_ev_lo - base80.t_end)
        self.assertLessEqual(tc_lo_raw, t_init_lo)
        self.assertLessEqual(float(t_init_lo - tc_lo_raw), calc_tol(base80.t_end, t_ev_lo))

        def _base_with_events_at(t_ev_age: float):
            sch_copy = dataclasses.replace(
                base80.sch,
                windows={**base80.sch.windows, "input.drug_a": [(t_ev_age, t_ev_age + 10.0, 1.0)]},
                jumps=[dataclasses.replace(base80.sch.jumps[0], t=t_ev_age)],
            )
            return dataclasses.replace(base80, sch=sch_copy)

        base_lo = _base_with_events_at(t_ev_lo)
        np.testing.assert_array_equal(base_lo.mu_pre(t_init_lo).y, analytical_state(0.0, 1.0))
        f_lo = SA.make_findings(base_lo, [(obs80["obs_x"], t_init_lo, 0.0, None), (obs80["obs_y"], 0.0, 1.25, None)])
        ctx_lo = SA._build_context(base_lo, dm80, dm80.model.config, (), f_lo)
        self.assertEqual(ctx_lo.t_init, t_init_lo)
        _, ch_lo, on_lo = SA._pre_t0_schedule(ctx_lo, 0.0)
        self.assertEqual([c.t for c in ch_lo].count(t_init_lo), 1)
        self.assertEqual(len(ch_lo), 2)
        self.assertEqual(ch_lo[0].t, t_init_lo)
        self.assertEqual(len(on_lo), 1)
        self.assertEqual(on_lo[0].t, t_init_lo)

        z_lo = SA.eval_zero(base_lo, dm80, dm80.model.config, (), f_lo)
        self.assertTrue(z_lo.valid)
        assert_within_ode_tol(z_lo.trajectory.point(0.0).y, analytical_state(-0.04 * 10.0, 1.0 + 0.25), ctx_lo)

        # Interior reference: identical 10 h drug_a window and bg.hit jump placed well inside (t_init_lo, 0.0).
        base_in = _base_with_events_at(tw_a_lo + 50.0)
        f_in = SA.make_findings(base_in, [(obs80["obs_x"], t_init_lo, 0.0, None), (obs80["obs_y"], 0.0, 1.25, None)])
        z_in = SA.eval_zero(base_in, dm80, dm80.model.config, (), f_in)
        self.assertTrue(z_in.valid)
        assert_within_ode_tol(z_lo.trajectory.point(0.0).y, z_in.trajectory.point(0.0).y, ctx_lo)

        # 2c) Right endpoint Change via np.nextafter(tw_b, -inf): strictly < tw_b on age clock, lands on t_pre_end_r.
        t_init_r, t_pre_end_r = -481500.0, -481490.0
        tw_b_r = base80.t_end + t_pre_end_r
        self.assertEqual(tw_b_r, 44470.0)
        t_off_hi = float(np.nextafter(tw_b_r, -np.inf))
        self.assertLess(t_off_hi, tw_b_r)
        tc_off_raw = float(t_off_hi - base80.t_end)
        self.assertGreaterEqual(tc_off_raw, t_pre_end_r)
        self.assertLessEqual(float(tc_off_raw - t_pre_end_r), calc_tol(base80.t_end, t_off_hi))

        sch_r = dataclasses.replace(
            base80.sch,
            windows={**base80.sch.windows, "input.drug_a": [(tw_b_r - 9.0, t_off_hi, 1.0)]},
            jumps=[],
        )
        base_r = dataclasses.replace(base80, sch=sch_r)
        ctx_r = SA._build_context(base_r, dm80, dm80.model.config, (),
                                  SA.make_findings(base_r, [(obs80["obs_x"], t_init_r, 0.0, None)]))
        in0_r, ch_r, on_r = SA._pre_t0_schedule(ctx_r, t_pre_end_r)
        self.assertEqual(len(on_r), 0)
        self.assertEqual(len(ch_r), 2)
        self.assertEqual(ch_r[1].t, t_pre_end_r)
        r_ch_hi = integrate_sens.run(
            c=base_r.c,
            y0=np.where(ctx_r.pt_init.present, ctx_r.pt_init.y, 0.0),
            present0=ctx_r.pt_init.present.copy(),
            t0=ctx_r.t_init,
            t_stop=t_pre_end_r,
            inputs0=in0_r,
            changes=ch_r,
            onsets=on_r,
            rtol=ctx_r.cfg.rtol,
            atol=ctx_r.atol,
            linear=integrate_sens.LINEAR,
            sens=False,
            max_steps=ctx_r.cfg.max_steps,
            own_jacobian=True,
        )
        self.assertIsNone(r_ch_hi.halt)
        assert_within_ode_tol(r_ch_hi.y_end, analytical_state(-0.04 * 9.0, 1.0), ctx_r)

        # 2d) Strict left & right Change overshoots within 16 * eps clamp bit-for-bit to [-5.0, 0.0] in _pre_t0_schedule:
        t_ch_lo_strict = float(np.nextafter(base80.t_end - 5.0, -np.inf))
        t_ch_hi_strict = float(np.nextafter(base80.t_end, np.inf))
        self.assertLess(float(t_ch_lo_strict - base80.t_end), -5.0)
        self.assertGreater(float(t_ch_hi_strict - base80.t_end), 0.0)
        clamp_base = dataclasses.replace(
            base80,
            sch=_FixedChangesSchedule(
                base80.sch,
                (
                    integrate_sens.Change(t_ch_lo_strict, inputs={"input.drug_a": 1.0}),
                    integrate_sens.Change(t_ch_hi_strict, inputs={"input.drug_a": 0.0}),
                ),
            ),
        )
        f_clamp = SA.make_findings(clamp_base, [(obs80["obs_y"], -5.0, 1.0, None), (obs80["obs_y"], 0.0, 1.25, None)])
        ctx_clamp = SA._build_context(clamp_base, dm80, dm80.model.config, (), f_clamp)
        _, ch_clamp, on_clamp = SA._pre_t0_schedule(ctx_clamp, 0.0)
        self.assertEqual(len(ch_clamp), 2)
        self.assertEqual(ch_clamp[0].t, -5.0)
        self.assertEqual(ch_clamp[1].t, 0.0)
        self.assertEqual(len(on_clamp), 1)
        z_clamp = SA.eval_zero(clamp_base, dm80, dm80.model.config, (), f_clamp)
        self.assertTrue(z_clamp.valid)
        assert_within_ode_tol(z_clamp.trajectory.point(0.0).y, analytical_state(-0.04 * 5.0, 1.0 + 0.25), ctx_clamp)

        # 3) Overshoot > 16 * eps_mach * max(|t0_age|, |t_ev_age|, 1.0) raises AxisStop(CLOCK_SHIFT_OUT_OF_INTERVAL),
        #    never swallowed as trial_invalid in eval_zero, marginalize_h0, or marginalize_node.
        bad_hi_base = dataclasses.replace(
            base80,
            sch=_FixedChangesSchedule(
                base80.sch,
                (integrate_sens.Change(base80.t_end + 0.05, inputs={"input.drug_a": 1.0}),),
            ),
        )
        f_bad_hi = SA.make_findings(bad_hi_base, [(obs80["obs_y"], -5.0, 1.0, None)])
        with self.assertRaises(SA.AxisStop) as cm_walk:
            SA.eval_zero(bad_hi_base, dm80, dm80.model.config, (), f_bad_hi)
        self.assertEqual(cm_walk.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)
        self.assertIn("input.drug_a", str(cm_walk.exception))
        with self.assertRaises(SA.AxisStop) as cm_marg:
            SA.marginalize_h0(bad_hi_base, dm80, dm80.model.config, f_bad_hi)
        self.assertEqual(cm_marg.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)

        bad_lo_base = dataclasses.replace(
            base80,
            sch=_FixedChangesSchedule(
                base80.sch,
                (integrate_sens.Change(base80.t_end - 5.0 - 0.05, inputs={"input.drug_a": 1.0}),),
            ),
        )
        f_bad_lo = SA.make_findings(bad_lo_base, [(obs80["obs_y"], -5.0, 1.0, None)])
        with self.assertRaises(SA.AxisStop) as cm_lo_walk:
            SA.eval_zero(bad_lo_base, dm80, dm80.model.config, (), f_bad_lo)
        self.assertEqual(cm_lo_walk.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)
        with self.assertRaises(SA.AxisStop) as cm_lo_node:
            SA.marginalize_node(
                bad_lo_base, dm80, dm80.model.config, (SA.Instance("lin_d", -2.0, 0.0),), f_bad_lo, ("ax_a",)
            )
        self.assertEqual(cm_lo_node.exception.name, SA.CLOCK_SHIFT_OUT_OF_INTERVAL)


class ActiveAxesRequiredAndShared(unittest.TestCase):
    """12.2 第 2 条 lines 949-951 & 12.4 第 5 条 lines 1050-1054: mandatory explicit active set for k >= 1,
    ln π̃_lin − ln π̃_0 = Δ^act, findings-dependent active selection, no re-selection when active is passed, and LOO."""

    def test_k_ge_1_requires_explicit_active_while_h0_allows_none(self):
        dm, obs = build_linear_model(rates=False)
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, 2.0, None)])

        with self.assertRaises(SA.AxisStop) as cm1:
            SA.marginalize_node(base, dm, cfg, (SA.Instance("lin_d", 0.0, 0.0),), findings, None)
        self.assertEqual(cm1.exception.name, SA.ACTIVE_AXES_REQUIRED)
        self.assertIn("lin_d", str(cm1.exception))

        inst2 = (SA.Instance("lin_d", 0.0, 0.0), SA.Instance("lin_d", -0.3, 0.2))
        with self.assertRaises(SA.AxisStop) as cm2:
            SA.marginalize_node(base, dm, cfg, inst2, findings, None)
        self.assertEqual(cm2.exception.name, SA.ACTIVE_AXES_REQUIRED)

        res_h0 = SA.marginalize_node(base, dm, cfg, (), findings, None)
        self.assertTrue(res_h0.valid)
        want_h0_act = SA.select_active_h0(base, findings, cfg)
        self.assertEqual(res_h0.active.indices, want_h0_act.indices)
        self.assertEqual(res_h0.active.axes, want_h0_act.axes)

    def test_linear_estimate_gain_matches_delta_ax_and_zero_when_d_ax_zero(self):
        dm, obs = build_linear_model(rates=False)
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-2.0]))
        inst = (SA.Instance("lin_d", -0.2, 0.4),)

        findings = SA.make_findings(base, [(obs["obs_x"], -2.0, 2.5, None), (obs["obs_y"], -2.0, -0.4, None)])
        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        self.assertTrue(zero.valid)

        act = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(act.d_ax, 2)
        b_act = act.b[list(act.indices)]
        A_act = act.A[np.ix_(act.indices, act.indices)]
        want_gain = SA.delta_ax_gain(b_act, A_act)
        self.assertGreater(want_gain, 0.0)

        lin = SA.linear_estimate(base, zero, findings, act)
        res = SA.marginalize_node(base, dm, cfg, inst, findings, act)
        self.assertAlmostEqual(lin.delta_act, want_gain, places=14)
        self.assertAlmostEqual(lin.ln_pi_lin - zero.ln_pi0, want_gain, places=14)
        self.assertAlmostEqual(lin.ln_z_lin - zero.f0, want_gain, places=14)
        self.assertAlmostEqual(res.ln_pi_lin - res.ln_pi0, want_gain, places=14)

        # Subset of 1 active axis: ln π̃_lin − ln π̃_0 equals delta_ax_gain restricted to that 1-axis submatrix.
        act_one = SA.ActiveAxes(base.axes, (0,), ("ax_a",), act.b, act.A)
        want_one = SA.delta_ax_gain(act.b[[0]], act.A[np.ix_([0], [0])])
        lin_one = SA.linear_estimate(base, zero, findings, act_one)
        self.assertAlmostEqual(lin_one.ln_pi_lin - zero.ln_pi0, want_one, places=14)

        # d_ax = 0: ln π̃_lin == ln π̃_0 and Δ^act == 0.0 exactly.
        f_weak = SA.make_findings(base, [(obs["obs_weak"], -2.0, 1.6, None)])
        zero0 = SA.eval_zero(base, dm, cfg, inst, f_weak)
        act0 = SA.select_active(base, zero0.trajectory, f_weak, cfg)
        self.assertEqual(act0.d_ax, 0)
        lin0 = SA.linear_estimate(base, zero0, f_weak, act0)
        self.assertEqual(lin0.delta_act, 0.0)
        self.assertEqual(lin0.ln_pi_lin, zero0.ln_pi0)
        self.assertEqual(lin0.ln_z_lin, zero0.f0)

    def test_reference_node_active_set_changes_with_findings_and_matches_active_from_obs(self):
        # Decoupled loadings (ax_a only on d.x, ax_b only on d.y) so switching findings switches active axes cleanly.
        m = Model()
        m.cells.append("  - {name: d.x, name_ja: X, name_en: X, unit: u, scale: signed, category: balance}\n")
        m.cells.append("  - {name: d.y, name_ja: Y, name_en: Y, unit: u, scale: signed, category: balance}\n")
        m.pops.append("    - {name: d.x, mean: 0.0, sd: 0.0, loadings: {ax_a: 1.2}}\n")
        m.pops.append("    - {name: d.y, mean: 1.0, sd: 0.0, loadings: {ax_b: 0.9}}\n")
        m.bg(
            "background_inputs:\n"
            "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary,"
            " prior: {link: constant, probability: 0.5}}\n",
            "background_mechanisms/00_in.yaml",
        )
        m.files["observations/obs.yaml"] = (
            "module_id: obs_sep\n"
            "observations:\n"
            "  - {observation_id: obs_x, name_ja: 観X, name_en: ObsX, kind: continuous, reads: d.x, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 0.5}}\n"
            "  - {observation_id: obs_y, name_ja: 観Y, name_en: ObsY, kind: continuous, reads: d.y, unit: u,\n"
            "     noise: {family: normal, on: linear, scale: 0.8}}\n"
        )
        m.files["diseases/sep_d.yaml"] = (
            "disease_id: sep_d\n"
            "name_ja: 分離病\n"
            "name_en: Separated\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 1.0, scale_with_intensity: none}\n"
        )
        dm, obs = load_dm(m, cfg_overrides={"surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-2.0]))
        inst = (SA.Instance("sep_d", 0.0, 0.0),)   # t_onset = -10.0 < -2.0 -> d.x(-2.0) = 1.0, d.y(-2.0) = 1.0
        idx = base.c.index()
        ix, iy = idx["d.x"], idx["d.y"]

        f_a = SA.make_findings(base, [(obs["obs_x"], -2.0, 2.5, None)])
        f_b = SA.make_findings(base, [(obs["obs_y"], -2.0, 3.0, None)])
        f_ab = SA.make_findings(base, [(obs["obs_x"], -2.0, 2.5, None), (obs["obs_y"], -2.0, 3.0, None)])

        za = SA.eval_zero(base, dm, cfg, inst, f_a)
        zb = SA.eval_zero(base, dm, cfg, inst, f_b)
        zab = SA.eval_zero(base, dm, cfg, inst, f_ab)

        act_a = SA.select_active(base, za.trajectory, f_a, cfg)
        act_b = SA.select_active(base, zb.trajectory, f_b, cfg)
        act_ab = SA.select_active(base, zab.trajectory, f_ab, cfg)
        self.assertEqual(act_a.axes, ("ax_a",))
        self.assertEqual(act_b.axes, ("ax_b",))
        self.assertEqual(act_ab.axes, ("ax_a", "ax_b"))

        g_a = np.zeros(2)
        g_a[ix] = (2.5 - 1.0) / (0.5 ** 2)
        H_a = np.zeros((2, 2))
        H_a[ix, ix] = 1.0 / (0.5 ** 2)
        g_b = np.zeros(2)
        g_b[iy] = (3.0 - 1.0) / (0.8 ** 2)
        H_b = np.zeros((2, 2))
        H_b[iy, iy] = 1.0 / (0.8 ** 2)

        for got, g_ex, H_ex in ((act_a, g_a, H_a), (act_b, g_b, H_b), (act_ab, g_a + g_b, H_a + H_b)):
            want = SA.active_from_obs(base.at_t0.J, base.axes, g_ex, H_ex, cfg)
            self.assertEqual(got.indices, want.indices)
            self.assertEqual(got.axes, want.axes)
            np.testing.assert_allclose(got.b, want.b, rtol=0, atol=1e-14)
            np.testing.assert_allclose(got.A, want.A, rtol=0, atol=1e-14)

    def test_k_ge_1_explicit_active_is_not_reselected(self):
        dm, obs = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 1, "surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        inst = (SA.Instance("lin_d", 0.0, 0.0),)
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, -10.0, None), (obs["obs_y"], 1.0, 5.0, None)])

        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        auto_act = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(auto_act.axes, ("ax_a", "ax_b"))

        # Pass ("ax_a",) explicitly (differs from auto ("ax_a", "ax_b")); Φ also keeps d.pos > 0 on the full α=1 step.
        res_a = SA.marginalize_node(base, dm, cfg, inst, findings, ("ax_a",))
        self.assertTrue(res_a.valid)
        self.assertEqual(res_a.active.axes, ("ax_a",))
        self.assertEqual(res_a.active.indices, (0,))
        self.assertEqual(res_a.z_star.shape, (1,))
        self.assertEqual(res_a.stats["backtracks"], 0)
        self.assertEqual(res_a.stats["trial_failures"], {})
        self.assertEqual(res_a.z_full()[1], 0.0)

        # Pass an ActiveAxes object selecting only ("ax_b",): keeps ("ax_b",) without re-selecting ("ax_a", "ax_b").
        forced_b_obj = SA.ActiveAxes(base.axes, (1,), ("ax_b",), auto_act.b, auto_act.A)
        res_b = SA.marginalize_node(base, dm, cfg, inst, findings, forced_b_obj)
        self.assertTrue(res_b.valid)
        self.assertEqual(res_b.active.axes, ("ax_b",))
        self.assertEqual(res_b.active.indices, (1,))
        self.assertEqual(res_b.z_full()[0], 0.0)

    def test_loo_dropping_one_finding_subtracts_exact_single_item_f0_b_and_A(self):
        dm, obs = build_linear_model(rates=False, cfg_overrides={"surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg,
                           SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-12.0, -3.0, -1.0]))
        inst = (SA.Instance("lin_d", 0.0, 0.0),)   # t_on = -10.0 h, xi = 0.2 -> post-onset d.x = 1.6, pre-onset d.x = 0.0
        idx = base.c.index()
        ix, iy = idx["d.x"], idx["d.y"]
        J_t0 = base.at_t0.J

        # Three findings: pre-onset d.x @ -12 h (pred 0.0), post-onset d.x @ -3 h (pred 1.6), d.y @ -1 h (pred 1.0).
        readings = [
            (obs["obs_x"], -12.0, 0.7, None),
            (obs["obs_x"], -3.0, 2.3, None),
            (obs["obs_y"], -1.0, 0.2, None),
        ]
        exact_meta = [
            (ix, 0.0, 0.7, 0.5),
            (ix, 1.6, 2.3, 0.5),
            (iy, 1.0, 0.2, 0.8),
        ]
        item_ll = []
        item_b = []
        item_A = []
        for cell_i, pred, y_read, sig in exact_meta:
            item_ll.append(float(stats.norm.logpdf(y_read, loc=pred, scale=sig)))
            g_m = np.zeros(base.c.n)
            g_m[cell_i] = (y_read - pred) / (sig * sig)
            H_m = np.zeros((base.c.n, base.c.n))
            H_m[cell_i, cell_i] = 1.0 / (sig * sig)
            item_b.append(J_t0.T @ g_m)
            item_A.append(J_t0.T @ H_m @ J_t0)

        dt_pres = cfg.model["presentation_window_h"]
        ell_prop = -2.0 + 0.4 * 0.0 + math.log(dt_pres) - math.log(H)

        f_all = SA.make_findings(base, readings)
        w_all = f_all.weights
        self.assertLess(float(w_all[0]), 1.0)
        self.assertEqual(float(w_all[0]), float(w_all[1]))
        self.assertEqual(float(w_all[2]), 1.0)
        z_all = SA.eval_zero(base, dm, cfg, inst, f_all)
        self.assertTrue(z_all.valid)
        act_all = SA.select_active(base, z_all.trajectory, f_all, cfg)
        self.assertAlmostEqual(
            z_all.f0, ell_prop + sum(float(w_all[m]) * item_ll[m] for m in range(len(readings))), places=14
        )
        np.testing.assert_allclose(
            act_all.b, sum(float(w_all[m]) * item_b[m] for m in range(len(readings))), rtol=0, atol=1e-14
        )
        np.testing.assert_allclose(
            act_all.A, sum(float(w_all[m]) * item_A[m] for m in range(len(readings))), rtol=0, atol=1e-14
        )

        for drop_idx in range(len(readings)):
            keep = [k for k in range(len(readings)) if k != drop_idx]
            f_loo = f_all.subset(keep)
            w_loo = f_loo.weights
            if drop_idx in (0, 1):
                np.testing.assert_array_equal(w_loo, np.ones(2, dtype=float))
            else:
                np.testing.assert_array_equal(w_loo, w_all[:2])
            z_loo = SA.eval_zero(base, dm, cfg, inst, f_loo)
            self.assertTrue(z_loo.valid)
            act_loo = SA.select_active(base, z_loo.trajectory, f_loo, cfg)
            self.assertAlmostEqual(
                z_loo.f0, ell_prop + sum(float(w_loo[j]) * item_ll[m] for j, m in enumerate(keep)), places=14
            )
            np.testing.assert_allclose(
                act_loo.b, sum(float(w_loo[j]) * item_b[m] for j, m in enumerate(keep)), rtol=0, atol=1e-14
            )
            np.testing.assert_allclose(
                act_loo.A, sum(float(w_loo[j]) * item_A[m] for j, m in enumerate(keep)), rtol=0, atol=1e-14
            )


class StateTimeDelayAndObsMax(unittest.TestCase):
    """12.1 第 1 条 line 903 & 12.2 第 2 条 line 942: t_m = t_m^obs - delay_h_m everywhere, t_obs,min = min t_m (t0 if
    empty), and forward endpoint t_obs,max = max(t0, max t_m) (floored at t0 = 0.0 when all t_m <= 0)."""

    def test_delay_h_state_times_and_t_obs_max_floors_at_t0(self):
        delayed_obs = (
            "  - {observation_id: obs_x_del6, name_ja: 遅観X, name_en: DelayedX, kind: continuous, reads: d.x,\n"
            "     unit: u, delay_h: 6.0, noise: {family: normal, on: linear, scale: 0.5}}\n"
        )
        late_crash_d = (
            "disease_id: late_crash_d\n"
            "name_ja: 遅越界病\n"
            "name_en: Late Crash\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 2.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "variables_written: [d.pos]\n"
            "fluxes:\n"
            "  - {target: d.pos, role: signed_rate, weight: -5.0}\n"
        )
        short_lin_d = (
            "disease_id: short_lin_d\n"
            "name_ja: 短滞病\n"
            "name_en: Short Lag\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 2.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 1.5, scale_with_intensity: none}\n"
        )
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=delayed_obs,
            extra_diseases={"late_crash_d.yaml": late_crash_d, "short_lin_d.yaml": short_lin_d},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg,
                           SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, [], [-30.0, -4.0, 4.0]))

        # 1) Observation reported at t_obs = 2.0 h with delay_h = 6.0 h reads state time t_m = -4.0 h (< t0 = 0.0):
        #    t_init = -4.0 h, t_obs,max = max(0.0, -4.0) = 0.0 h, and at t_m = -4.0 < t_onset = -2.0 it reads
        #    pre-onset d.x(-4.0) = 0.0 (not post-onset 1.5), with only pre_t0 segment [-4.0, 0.0] walked.
        f_del_pre = SA.make_findings(base, [(obs["obs_x_del6"], 2.0, 0.0, None)])
        self.assertEqual(SA.init_time(base, dm, (), f_del_pre), -4.0)
        h0_ref = SA._h0_reference_trajectory(base, f_del_pre)
        self.assertEqual((h0_ref.t_init, h0_ref.t_end), (-4.0, 0.0))
        np.testing.assert_array_equal(h0_ref.times, np.array([-4.0]))

        res_h0 = SA.marginalize_h0(base, dm, cfg, f_del_pre)
        self.assertTrue(res_h0.valid)
        self.assertEqual((res_h0.trajectory.t_init, res_h0.trajectory.t_end), (-4.0, 0.0))

        inst_short = (SA.Instance("short_lin_d", 0.0, 0.0),)   # t_onset = -2.0 h in (-4.0, 0.0)
        z_short = SA.eval_zero(base, dm, cfg, inst_short, f_del_pre)
        self.assertTrue(z_short.valid)
        self.assertEqual((z_short.trajectory.t_init, z_short.trajectory.t_end), (-4.0, 0.0))
        self.assertEqual(float(z_short.trajectory.point(-4.0).y[base.c.index()["d.x"]]), 0.0)
        segs = z_short.stats["walks"][0]["segments"]
        self.assertEqual(len(segs), 1)
        self.assertEqual((segs[0]["segment"], segs[0]["t0"], segs[0]["t_stop"]), ("pre_t0", -4.0, 0.0))

        # 2) Walking all the way to t_obs,max = 0.0 catches a post-onset domain crossing in (-2.0, 0.0] even when
        #    every finding is earlier than t_onset = -2.0 (stopping at -2.0 or -4.0 would miss the crossing at -1.6 h).
        z_crash = SA.eval_zero(base, dm, cfg, (SA.Instance("late_crash_d", 0.0, 0.0),), f_del_pre)
        self.assertFalse(z_crash.valid)
        self.assertEqual(z_crash.status, SA.TRIAL_INVALID)
        self.assertEqual(z_crash.stats["failure_reason"], ode_halt.STATE_OUT_OF_DOMAIN)

        # 3) Observation reported at t_obs = 10.0 h with delay_h = 6.0 h has state time t_m = 4.0 h -> t_obs,max = 4.0.
        f_del_post = SA.make_findings(base, [(obs["obs_x_del6"], 10.0, 1.5, None)])
        self.assertEqual(SA.init_time(base, dm, (), f_del_post), 0.0)
        z_post = SA.eval_zero(base, dm, cfg, inst_short, f_del_post)
        self.assertTrue(z_post.valid)
        self.assertEqual((z_post.trajectory.t_init, z_post.trajectory.t_end), (-2.0, 4.0))
        self.assertEqual(float(z_post.trajectory.point(4.0).y[base.c.index()["d.x"]]), 1.5)


class NewtonDecrementEarlyStoppingAndFindingSplit(unittest.TestCase):
    """12.2 第 2 条 lines 956, 965-970: Newton decrement q_rem(z) = ½ g_axᵀ H_ax⁻¹ g_ax early stopping against
    ax_gn_tol_nats, stop_reason enumeration, round/endpoint diagnostics, and zero-walk per-finding ln p(Y_m | P) split."""

    def test_q_rem_half_logdet_z_norm_and_finding_loglik_split_exact(self):
        dm, obs = build_linear_model(
            rates=False,
            cfg_overrides={"ax_gn_steps": 3, "ax_gn_tol_nats": 1.0e-6, "surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        readings = [
            (obs["obs_exp_x"], 1.0, 5.0, None),
            (obs["obs_y"], 1.0, -0.2, None),
            (obs["obs_x"], 1.0, 1.5, None),
        ]
        findings = SA.make_findings(base, readings)
        inst = (SA.Instance("lin_d", 0.0, 0.0),)  # t_on = -10 h, xi = 0.2 -> post-onset x_base = 1.6, y_base = 1.0
        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        act = SA.select_active(base, zero.trajectory, findings, cfg)
        self.assertEqual(act.axes, ("ax_a", "ax_b"))

        res = SA.marginalize_node(base, dm, cfg, inst, findings, act)
        self.assertTrue(res.valid)
        self.assertGreaterEqual(len(res.rounds), 2)

        S_x = np.array([1.2, -0.4], dtype=float)
        S_y = np.array([0.3, 0.9], dtype=float)
        g_prop = 0.4 * S_x

        def exact_terms(z_vec: np.ndarray) -> tuple[list[float], np.ndarray, np.ndarray]:
            x_val = 1.6 + float(S_x @ z_vec)
            y_val = 1.0 + float(S_y @ z_vec)
            exp_x = math.exp(x_val)
            lls = [
                float(stats.norm.logpdf(5.0, loc=exp_x, scale=0.5)),
                float(stats.norm.logpdf(-0.2, loc=y_val, scale=0.8)),
                float(stats.norm.logpdf(1.5, loc=x_val, scale=0.5)),
            ]
            g_obs = (
                ((5.0 - exp_x) / 0.25) * exp_x * S_x
                + ((-0.2 - y_val) / 0.64) * S_y
                + ((1.5 - x_val) / 0.25) * S_x
            )
            g_tot = g_obs + g_prop - z_vec
            H_tot = (
                np.eye(2, dtype=float)
                + ((exp_x / 0.5) ** 2 + (1.0 / 0.5) ** 2) * np.outer(S_x, S_x)
                + ((1.0 / 0.8) ** 2) * np.outer(S_y, S_y)
            )
            return lls, g_tot, H_tot

        z_track = np.zeros(2, dtype=float)
        for rnd in res.rounds:
            _, g_r, H_r = exact_terms(z_track)
            dz_r = np.linalg.solve(H_r, g_r)
            want_q_r = 0.5 * float(g_r @ dz_r)
            want_hld_r = 0.5 * float(np.linalg.slogdet(H_r)[1])
            want_zn_r = float(np.linalg.norm(z_track))
            self.assertAlmostEqual(rnd["q_rem_start"], want_q_r, places=13)
            self.assertAlmostEqual(rnd["half_logdet_H_start"], want_hld_r, places=13)
            self.assertAlmostEqual(rnd["z_norm_start"], want_zn_r, places=13)
            if rnd["accepted_alpha"] is not None:
                z_track = z_track + float(rnd["accepted_alpha"]) * dz_r

        np.testing.assert_allclose(res.z_star, z_track, rtol=0, atol=1e-13)
        want_q_star = 0.5 * float(res.g_ax @ np.linalg.solve(res.H_ax, res.g_ax))
        want_hld_star = 0.5 * float(np.linalg.slogdet(res.H_ax)[1])
        want_zn_star = float(np.linalg.norm(res.z_star))
        self.assertAlmostEqual(res.stats["q_rem_star"], want_q_star, places=14)
        self.assertAlmostEqual(res.stats["half_logdet_H_star"], want_hld_star, places=14)
        self.assertAlmostEqual(res.stats["z_norm_star"], want_zn_star, places=14)
        self.assertAlmostEqual(
            res.ln_z_nl,
            res.f_star + res.stats["q_rem_star"] - res.stats["half_logdet_H_star"],
            places=14,
        )

        # Per-finding log-likelihood split at z = 0 and z* with zero extra walks:
        self.assertEqual(res.stats["sens_walks"], res.stats["gn_steps"] + 1)
        lls_0, _, _ = exact_terms(np.zeros(2, dtype=float))
        lls_star, _, _ = exact_terms(res.z_star)
        split = res.stats["finding_logliks"]
        self.assertEqual(len(split), 3)
        self.assertEqual([(it["index"], it["observation_id"]) for it in split],
                         [(0, "obs_exp_x"), (1, "obs_y"), (2, "obs_x")])
        for m_idx, item in enumerate(split):
            self.assertAlmostEqual(item["ln_p_0"], lls_0[m_idx], places=13)
            self.assertAlmostEqual(item["ln_p_star"], lls_star[m_idx], places=13)
        delta_ll_sum = sum(it["ln_p_star"] - it["ln_p_0"] for it in split)
        delta_prop = float(g_prop @ res.z_star)
        delta_prior_z = -0.5 * float(res.z_star @ res.z_star)
        self.assertAlmostEqual(delta_ll_sum + delta_prop + delta_prior_z, res.f_star - res.f0, places=13)

        # marginalize_h0 shares the exact same path:
        res_h0 = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res_h0.valid)
        self.assertAlmostEqual(
            res_h0.stats["q_rem_star"],
            0.5 * float(res_h0.g_ax @ np.linalg.solve(res_h0.H_ax, res_h0.g_ax)),
            places=14,
        )
        self.assertEqual([it["observation_id"] for it in res_h0.stats["finding_logliks"]],
                         ["obs_exp_x", "obs_y", "obs_x"])
        dumped = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertEqual(dumped["stats"]["stop_reason"], res.stats["stop_reason"])
        self.assertEqual(len(dumped["stats"]["finding_logliks"]), 3)

    def test_q_rem_already_within_tolerance_at_zero_stops_in_zero_steps_with_one_sens_walk(self):
        # Default config has ax_gn_tol_nats = 0.05.  At z = 0 on H0 (d.x = 0), obs_x = 0.15 (sigma = 0.5) activates
        # both axes (A_aa = 5.76 >= 0.05, A_bb = 0.64 >= 0.05) while q_rem(0) = 0.288 / 7.4 ≈ 0.038919 <= 0.05.
        dm, obs = build_linear_model(rates=False, cfg_overrides={"surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, 0.15, None)])

        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertEqual(res.active.d_ax, 2)
        want_q0 = 0.288 / 7.4
        self.assertLessEqual(want_q0, float(cfg.inference["ax_gn_tol_nats"]))
        self.assertEqual(res.stats["gn_steps"], 0)
        self.assertEqual(res.stats["sens_walks"], 1)
        self.assertEqual(res.stats["value_walks"], 0)
        self.assertEqual(res.stats["line_search_trials"], 0)
        self.assertEqual(res.stats["stop_reason"], SA.STOP_Q_REM_TOL)
        self.assertFalse(res.stats["early_stopped"])
        self.assertFalse(res.stats["final_sens_ran"])
        np.testing.assert_array_equal(res.z_star, np.zeros(2, dtype=float))
        self.assertAlmostEqual(res.stats["q_rem_star"], want_q0, places=14)
        self.assertEqual(len(res.rounds), 1)
        self.assertEqual(res.rounds[0]["trials"], [])
        self.assertIsNone(res.rounds[0]["accepted_alpha"])
        self.assertAlmostEqual(res.rounds[0]["q_rem_start"], want_q0, places=14)

        # Boundary equality q_rem(0) == ax_gn_tol_nats still early-stops in 0 steps; 1 ULP lower takes 1 step:
        q0_exact = float(res.stats["q_rem_star"])
        cfg_eq = dataclasses.replace(cfg, inference={**cfg.inference, "ax_gn_tol_nats": q0_exact})
        res_eq = SA.marginalize_h0(base, dm, cfg_eq, findings)
        self.assertEqual((res_eq.stats["gn_steps"], res_eq.stats["sens_walks"], res_eq.stats["stop_reason"]),
                         (0, 1, SA.STOP_Q_REM_TOL))

        cfg_below = dataclasses.replace(
            cfg, inference={**cfg.inference, "ax_gn_tol_nats": float(np.nextafter(q0_exact, 0.0))}
        )
        res_below = SA.marginalize_h0(base, dm, cfg_below, findings)
        self.assertEqual(res_below.stats["gn_steps"], 1)
        self.assertEqual(res_below.stats["sens_walks"], 2)

    def test_multi_step_early_stop_on_q_rem_tol_uses_accepted_steps_plus_one_sens_walks(self):
        # Unaltered default config (ax_gn_steps = 12, ax_gn_tol_nats = 0.05) on nonlinear obs_exp_x = 8.0:
        # takes >= 2 accepted GN steps before q_rem drops <= 0.05, then stops immediately with 0 extra walks.
        dm, obs = build_linear_model(rates=False, cfg_overrides={"surprise_eps": 0.0})
        cfg = dm.model.config
        tol = float(cfg.inference["ax_gn_tol_nats"])
        max_steps = int(cfg.inference["ax_gn_steps"])
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_exp_x"], 1.0, 8.0, None)])

        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        k_steps = int(res.stats["gn_steps"])
        self.assertGreaterEqual(k_steps, 2)
        self.assertLess(k_steps, max_steps)
        self.assertEqual(res.stats["stop_reason"], SA.STOP_Q_REM_TOL)
        self.assertFalse(res.stats["early_stopped"])
        self.assertFalse(res.stats["final_sens_ran"])
        self.assertEqual(res.stats["sens_walks"], k_steps + 1)
        self.assertLessEqual(res.stats["q_rem_star"], tol)
        self.assertEqual(len(res.rounds), k_steps + 1)
        for r_prev in res.rounds[:-1]:
            self.assertGreater(r_prev["q_rem_start"], tol)
            self.assertIsNotNone(r_prev["accepted_alpha"])
        self.assertLessEqual(res.rounds[-1]["q_rem_start"], tol)
        self.assertEqual(res.rounds[-1]["trials"], [])
        self.assertIsNone(res.rounds[-1]["accepted_alpha"])
        self.assertAlmostEqual(res.rounds[-1]["q_rem_start"], res.stats["q_rem_star"], places=14)

    def test_max_steps_stop_reason_sens_walks_and_recorded_endpoint_q_rem(self):
        # With ax_gn_steps = 2 on obs_exp_x = 8.0, rounds 0 and 1 both have q_rem_start > 0.05, so all 2 updates run,
        # 1 endpoint sensitivity walk runs (sens_walks = 2 + 1 = 3), stop_reason == "max_steps", and q_rem_star is logged.
        dm, obs = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 2, "surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_exp_x"], 1.0, 8.0, None)])

        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["gn_steps"], 2)
        self.assertEqual(res.stats["stop_reason"], SA.STOP_MAX_STEPS)
        self.assertFalse(res.stats["early_stopped"])
        self.assertTrue(res.stats["final_sens_ran"])
        self.assertEqual(res.stats["sens_walks"], 2 + 1)
        self.assertIsNotNone(res.stats["q_rem_star"])
        self.assertTrue(math.isfinite(res.stats["q_rem_star"]))
        want_q_end = 0.5 * float(res.g_ax @ np.linalg.solve(res.H_ax, res.g_ax))
        self.assertAlmostEqual(res.stats["q_rem_star"], want_q_end, places=14)
        dumped = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertEqual(dumped["stats"]["stop_reason"], SA.STOP_MAX_STEPS)
        self.assertAlmostEqual(dumped["stats"]["q_rem_star"], want_q_end, places=14)

        # Verify remaining stop_reason values ("no_active_axes" when d_ax = 0; "not_improved" when halving stalls):
        res_no_ax = SA.marginalize_h0(base, dm, cfg, SA.make_findings(base, [(obs["obs_weak"], 1.0, 0.0, None)]))
        self.assertEqual(res_no_ax.stats["stop_reason"], SA.STOP_NO_ACTIVE_AXES)
        self.assertEqual(res_no_ax.stats["q_rem_star"], 0.0)

        sharp_prop = (
            "disease_id: sharp_stop_d\n"
            "name_ja: 急壁\n"
            "name_en: Sharp\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -1.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 8.0, weight: -10.0}\n"
            "    - {var: d.x, kernel: linear, weight: 81.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm_sh, obs_sh = build_linear_model(rates=False, extra_diseases={"sharp_stop_d.yaml": sharp_prop})
        base_sh = SB.pre_base(dm_sh.model, dm_sh.model.config,
                              SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        res_ni = SA.marginalize_node(
            base_sh, dm_sh, dm_sh.model.config,
            (SA.Instance("sharp_stop_d", 0.0, 0.0),),
            SA.make_findings(base_sh, [(obs_sh["obs_weak"], 1.0, 0.0, None)]),
            ("ax_a",),
        )
        self.assertEqual(res_ni.stats["stop_reason"], SA.STOP_NOT_IMPROVED)
        self.assertTrue(res_ni.stats["early_stopped"])
        self.assertTrue(math.isfinite(res_ni.stats["q_rem_star"]))

        # Out-of-domain ax_gn_tol_nats / ax_gn_switch_q_nats values (<= 0, NaN, bool) raise ValueError at runtime too:
        for key_name in ("ax_gn_tol_nats", "ax_gn_switch_q_nats"):
            for bad_val in (0.0, -0.05, math.nan, math.inf, True):
                bad_cfg = dataclasses.replace(cfg, inference={**cfg.inference, key_name: bad_val})
                with self.assertRaises(ValueError):
                    SA.marginalize_h0(base, dm, bad_cfg, findings)


class T6pPositiveObservedAxisCurvatureTests(unittest.TestCase):
    """写法约定 t6q 12.2 第 2 条 lines 951, 957-970 & 第 5 条场景 D line 996:
    tests ⑧–⑫ for positive-part observed student_t GN curvature H_ax, expected-Fisher preservation on active-axis
    selection & 0-step linear estimate, endpoint quadratic completion, config-driven ax_gn_backtrack_max = 8, and
    mode-distinguished Scenario D on non-finite positive_observed curvature rows."""

    STUDENT_T_OBS_YAML = (
        "  - {observation_id: st_x, name_ja: 学生X, name_en: StX, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: student_t, df: 4.0, on: linear, scale: 0.5}}\n"
        "  - {observation_id: st_x_rel, name_ja: 学生比X, name_en: StRelX, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: student_t, df: 4.5, on: linear, scale: 0.5, scale_rel: 0.3},\n"
        "     detection_limit: {lower: -5.0, upper: 20.0}}\n"
        "  - {observation_id: st_log_p_res, name_ja: 学生対P, name_en: StLogPRes, kind: continuous, reads: d.pos, unit: u,\n"
        "     noise: {family: student_t, df: 5.0, on: log, scale: 0.25}, resolution: 0.5}\n"
        "  - observation_id: bin_y\n"
        "    name_ja: 二値Y\n"
        "    name_en: BinY\n"
        "    kind: binary\n"
        "    probability:\n"
        "      link: logistic\n"
        "      intercept: -0.2\n"
        "      terms:\n"
        "        - {var: d.y, kernel: linear, weight: 0.8}\n"
        "  - observation_id: ord_y\n"
        "    name_ja: 順序Y\n"
        "    name_en: OrdY\n"
        "    kind: ordinal\n"
        "    levels: [\"low\", \"mid\", \"high\"]\n"
        "    latent_score:\n"
        "      intercept: 0.1\n"
        "      terms:\n"
        "        - {var: d.y, kernel: linear, weight: 0.7}\n"
        "    cutpoints: [-0.5, 0.8]\n"
    )

    def test_8_h_ax_eigenvalues_stay_at_or_above_identity_with_student_t_outliers_and_scale_rel(self):
        convex_prop = (
            "disease_id: convex_st_d\n"
            "name_ja: 凸率学生病\n"
            "name_en: Convex Student\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -4.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 2.0, weight: 3.5}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(
            rates=True,
            extra_obs=self.STUDENT_T_OBS_YAML,
            extra_diseases={"convex_st_d.yaml": convex_prop},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.5, 2.0]))
        readings = [
            (obs["st_x"], 0.5, 40.0, None),         # huge outlier |r| >> sqrt(4) -> I_m = 0
            (obs["st_x"], 2.0, 1.0, None),          # boundary |r| near sqrt(4)
            (obs["st_x_rel"], 2.0, -30.0, None),    # outlier with scale_rel != 0
            (obs["st_log_p_res"], 2.0, 2.5, None),  # log student_t with resolution
        ]
        findings = SA.make_findings(base, readings)
        inst = (SA.Instance("convex_st_d", 0.0, 0.0),)
        res = SA.marginalize_node(base, dm, cfg, inst, findings, ("ax_a", "ax_b"))
        self.assertTrue(res.valid)
        eigs = np.linalg.eigvalsh(res.H_ax)
        self.assertTrue(np.all(eigs >= 1.0 - 1e-12), eigs)

    def test_9_h_ax_equals_identity_plus_sum_of_outer_products_with_positive_observed_rows(self):
        dm, obs = build_linear_model(
            rates=True,
            extra_obs=self.STUDENT_T_OBS_YAML,
            cfg_overrides={"ax_gn_steps": 2, "ax_gn_tol_nats": 1.0e-9, "surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.5, 2.0]))
        readings = [
            (obs["st_x"], 0.5, 1.9, None),
            (obs["st_x_rel"], 2.0, 4.8, None),
            (obs["st_x_rel"], 0.5, "<1.0", None),
            (obs["st_log_p_res"], 2.0, 2.5, None),
            (obs["obs_y"], 2.0, 1.3, None),
            (obs["bin_y"], 0.5, True, None),
            (obs["ord_y"], 2.0, "mid", None),
        ]
        findings = SA.make_findings(base, readings)
        inst = (SA.Instance("lin_d", 0.0, 0.0),)
        zero = SA.eval_zero(base, dm, cfg, inst, findings)
        act = SA.select_active(base, zero.trajectory, findings, cfg)
        res = SA.marginalize_node(base, dm, cfg, inst, findings, act)
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["stop_reason"], SA.STOP_MAX_STEPS)

        # Recompute S_ax(t_m) at z* via _eval_point's own context and assemble I + sum (R_m^pos S_ax)^T (R_m^pos S_ax):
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
        p_by_t = {float(tt): r2.present[idx_t] for idx_t, tt in enumerate(r2.t.tolist())}

        H_want_pos = np.eye(d_ax, dtype=float)
        H_want_ef = np.eye(d_ax, dtype=float)
        for m_idx, (o_m, ts_m, r_m) in enumerate(findings.items):
            sw_m = math.sqrt(float(findings.weights[m_idx]))
            st_m = lk.State(
                base.c,
                np.where(p_by_t[ts_m], y_by_t[ts_m], 0.0),
                p_by_t[ts_m],
                laplace_glue.input_vector(base.c, SA.case_inputs_at(base, ts_m)),
                slopes=True,
                t=ts_m,
            )
            pred_m = lk.predict(o_m, st_m)
            slope_m = np.asarray(pred_m.slope, dtype=float)
            row_pos = (
                sw_m
                * laplace_glue.information_row(
                    o_m, pred_m, r_m, slope_m, laplace_glue.CURVATURE_POSITIVE_OBSERVED
                )
            ).reshape(1, base.c.n)
            row_ef = (
                sw_m
                * laplace_glue.information_row(
                    o_m, pred_m, r_m, slope_m, laplace_glue.CURVATURE_EXPECTED_FISHER
                )
            ).reshape(1, base.c.n)
            rs_pos = row_pos @ s_by_t[ts_m]
            rs_ef = row_ef @ s_by_t[ts_m]
            H_want_pos = H_want_pos + rs_pos.T @ rs_pos
            H_want_ef = H_want_ef + rs_ef.T @ rs_ef
        H_want_pos = 0.5 * (H_want_pos + H_want_pos.T)
        H_want_ef = 0.5 * (H_want_ef + H_want_ef.T)

        np.testing.assert_allclose(res.H_ax, H_want_pos, rtol=1e-13, atol=1e-13)
        self.assertGreater(float(np.max(np.abs(res.H_ax - H_want_ef))), 1e-3)

    def test_10_active_set_and_zero_step_linear_estimate_stay_expected_fisher_while_h_ax_uses_positive_observed(self):
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.STUDENT_T_OBS_YAML,
            cfg_overrides={"surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # At z = 0 on H0, d.x(1.0) = 0.0; reading y = 10.0 on st_x (df = 4, scale = 0.5) has r = 20 >= sqrt(4) = 2:
        # - positive_observed gives I_m = 0 -> H_ax(0) == I_2 (half_logdet_H_start == 0.0);
        # - expected_fisher gives I_m = (5/7) / 0.25 = 20/7 > 0 -> A_aa = 1.44 * 20/7 = 4.114..., A_bb = 0.16 * 20/7 = 0.457...
        findings = SA.make_findings(base, [(obs["st_x"], 1.0, 10.0, None)])
        J_t0 = base.at_t0.J

        # 1) H0 active selection (select_active_h0 & marginalize_h0(active=None)) reads _h0_reference_trajectory
        #    and multiplies J_t0.T @ (R_h0.T @ R_h0) @ J_t0 inside active_from_obs:
        h0_ref_traj = SA._h0_reference_trajectory(base, findings)
        pt_h0_ref = h0_ref_traj.point(1.0)
        ys_h0_ref = np.array([np.where(pt_h0_ref.present, pt_h0_ref.y, 0.0)])
        prs_h0_ref = np.array([pt_h0_ref.present])
        _, _, grad_h0_ef, rows_h0_ef = findings.read(
            ys_h0_ref, prs_h0_ref, laplace_glue.CURVATURE_EXPECTED_FISHER, slopes=True
        )
        R_h0_ef = np.asarray(rows_h0_ef[0], dtype=float).reshape(-1, base.c.n)
        b_h0_want = J_t0.T @ grad_h0_ef[0]
        H_h0_ef = R_h0_ef.T @ R_h0_ef
        A_h0_select_want = J_t0.T @ H_h0_ef @ J_t0
        A_h0_select_want = 0.5 * (A_h0_select_want + A_h0_select_want.T)

        act_h0 = SA.select_active_h0(base, findings, cfg)
        self.assertEqual(act_h0.axes, ("ax_a", "ax_b"))
        self.assertTrue(np.array_equal(act_h0.b, b_h0_want))
        self.assertTrue(np.array_equal(act_h0.A, A_h0_select_want))

        # 0-step linear estimate delta_act in linear_estimate & marginalize_node multiplies RJ = R_obs @ J_act,
        # A_act = 0.5 * (RJ.T @ RJ + (RJ.T @ RJ).T) on the z = 0 walked trajectory:
        zero_h0 = SA.eval_zero(base, dm, cfg, (), findings)
        pt_z0 = zero_h0.trajectory.point(1.0)
        ys_z0 = np.array([np.where(pt_z0.present, pt_z0.y, 0.0)])
        prs_z0 = np.array([pt_z0.present])
        _, _, grad_z0_ef, rows_z0_ef = findings.read(
            ys_z0, prs_z0, laplace_glue.CURVATURE_EXPECTED_FISHER, slopes=True
        )
        R_z0_ef = np.asarray(rows_z0_ef[0], dtype=float).reshape(-1, base.c.n)
        J_act = J_t0[:, list(act_h0.indices)]
        b_z0_act = J_act.T @ grad_z0_ef[0]
        RJ_z0_act = R_z0_ef @ J_act
        A_z0_act = 0.5 * (RJ_z0_act.T @ RJ_z0_act + (RJ_z0_act.T @ RJ_z0_act).T)
        delta_h0_want = SA.delta_ax_gain(b_z0_act, A_z0_act)
        lin_h0 = SA.linear_estimate(base, zero_h0, findings, act_h0)
        self.assertEqual(lin_h0.delta_act, delta_h0_want)

        res_h0 = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res_h0.valid)
        self.assertTrue(np.array_equal(res_h0.active.A, A_h0_select_want))
        self.assertEqual(res_h0.delta_act, delta_h0_want)
        self.assertEqual(res_h0.ln_z_lin, res_h0.f0 + delta_h0_want)
        self.assertEqual(res_h0.ln_pi_lin, res_h0.ln_pi0 + delta_h0_want)
        # Round 0 starts at z = 0 where outlier positive_observed row is 0 -> H_ax(0) = I_2 -> half_logdet_H_start == 0.0,
        # strictly differing from expected-Fisher 0.5 * ln det(I_2 + A_z0_act) > 0.8:
        self.assertEqual(res_h0.rounds[0]["half_logdet_H_start"], 0.0)
        self.assertGreater(0.5 * float(np.linalg.slogdet(np.eye(2) + A_z0_act)[1]), 0.8)

        # 2) k = 1 node with explicit axis names ("ax_a", "ax_b") (act_obj is None -> marginalize_node builds active.A
        #    via RJ_all = ev_cur.R_obs @ J_t0, A_all = 0.5 * (RJ_all.T @ RJ_all + (RJ_all.T @ RJ_all).T))
        #    and standalone linear_estimate:
        inst = (SA.Instance("lin_d", 0.0, 0.0),)
        zero_1 = SA.eval_zero(base, dm, cfg, inst, findings)
        pt_1 = zero_1.trajectory.point(1.0)
        ys_1 = np.array([np.where(pt_1.present, pt_1.y, 0.0)])
        prs_1 = np.array([pt_1.present])
        _, _, _, rows_1_ef = findings.read(ys_1, prs_1, laplace_glue.CURVATURE_EXPECTED_FISHER, slopes=True)
        R_1_ef = np.asarray(rows_1_ef[0], dtype=float).reshape(-1, base.c.n)
        RJ_1_all = R_1_ef @ J_t0
        A_1_all_want = 0.5 * (RJ_1_all.T @ RJ_1_all + (RJ_1_all.T @ RJ_1_all).T)

        lin_1 = SA.linear_estimate(base, zero_1, findings, act_h0)
        res_1 = SA.marginalize_node(base, dm, cfg, inst, findings, ("ax_a", "ax_b"))
        self.assertTrue(res_1.valid)
        self.assertTrue(np.array_equal(res_1.active.A, A_1_all_want))
        self.assertEqual(res_1.delta_act, lin_1.delta_act)
        self.assertEqual(res_1.ln_z_lin, lin_1.ln_z_lin)
        self.assertEqual(res_1.ln_pi_lin, lin_1.ln_pi_lin)
        # Also verify at z* after 1 step vs expected-Fisher H_ax (which for linear st_x without scale_rel is
        # identically I_2 + A_z0_act at every z, whereas positive_observed gives exact I_2 on the outlier):
        cfg_1s = dataclasses.replace(cfg, inference={**cfg.inference, "ax_gn_steps": 1, "ax_gn_tol_nats": 1.0e-9})
        res_1s = SA.marginalize_h0(base, dm, cfg_1s, findings)
        np.testing.assert_array_equal(res_1s.H_ax, np.eye(2))
        self.assertFalse(np.allclose(res_1s.H_ax, np.eye(2) + A_z0_act))

    def test_11_endpoint_quadratic_completion_matches_stats_f_q_rem_and_half_logdet(self):
        sharp_prop = (
            "disease_id: sharp_q_d\n"
            "name_ja: 急壁配方\n"
            "name_en: Sharp Closure\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -1.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 8.0, weight: -10.0}\n"
            "    - {var: d.x, kernel: linear, weight: 81.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.STUDENT_T_OBS_YAML,
            extra_diseases={"sharp_q_d.yaml": sharp_prop},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        f_st = SA.make_findings(base, [(obs["st_x_rel"], 1.0, 3.2, None), (obs["st_log_p_res"], 1.0, 2.5, None)])

        # Check all three d_ax >= 1 stop modes: q_rem_tol, max_steps, and not_improved
        res_q = SA.marginalize_h0(base, dm, cfg, f_st)
        self.assertEqual(res_q.stats["stop_reason"], SA.STOP_Q_REM_TOL)

        cfg_ms = dataclasses.replace(cfg, inference={**cfg.inference, "ax_gn_steps": 1, "ax_gn_tol_nats": 1.0e-9})
        res_ms = SA.marginalize_h0(base, dm, cfg_ms, f_st)
        self.assertEqual(res_ms.stats["stop_reason"], SA.STOP_MAX_STEPS)

        res_ni = SA.marginalize_node(
            base, dm, cfg, (SA.Instance("sharp_q_d", 0.0, 0.0),),
            SA.make_findings(base, [(obs["obs_weak"], 1.0, 0.0, None)]),
            ("ax_a",),
        )
        self.assertEqual(res_ni.stats["stop_reason"], SA.STOP_NOT_IMPROVED)

        for label, r_item in (("q_rem_tol", res_q), ("max_steps", res_ms), ("not_improved", res_ni)):
            st = r_item.stats
            q_direct = 0.5 * float(r_item.g_ax @ np.linalg.solve(r_item.H_ax, r_item.g_ax))
            hld_direct = 0.5 * float(np.linalg.slogdet(r_item.H_ax)[1])
            self.assertAlmostEqual(st["f_star"], r_item.f_star, places=15, msg=label)
            self.assertAlmostEqual(st["q_rem_star"], q_direct, places=13, msg=label)
            self.assertAlmostEqual(st["half_logdet_H_star"], hld_direct, places=13, msg=label)
            self.assertAlmostEqual(
                r_item.ln_z_nl,
                st["f_star"] + st["q_rem_star"] - st["half_logdet_H_star"],
                places=14,
                msg=label,
            )

    def test_12_backtrack_limit_read_from_config_tries_at_most_8_when_set_to_8(self):
        sharp_prop = (
            "disease_id: sharp_bt8_d\n"
            "name_ja: 八折半病\n"
            "name_en: Eight Backtracks\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -1.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 8.0, weight: -10.0}\n"
            "    - {var: d.x, kernel: linear, weight: 81.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(rates=False, extra_diseases={"sharp_bt8_d.yaml": sharp_prop})
        cfg8 = dm.model.config
        self.assertEqual(cfg8.inference["ax_gn_backtrack_max"], 8)
        base = SB.pre_base(dm.model, cfg8, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        inst = (SA.Instance("sharp_bt8_d", 0.0, 0.0),)

        # 1) Stalling step under default ax_gn_backtrack_max == 8 tries exactly 8 halvings [1, 1/2, ..., 1/128]:
        f_weak = SA.make_findings(base, [(obs["obs_weak"], 1.0, 0.0, None)])
        res8 = SA.marginalize_node(base, dm, cfg8, inst, f_weak, ("ax_a",))
        self.assertEqual(res8.stats["stop_reason"], SA.STOP_NOT_IMPROVED)
        self.assertEqual(res8.stats["line_search_trials"], 8)
        self.assertEqual(res8.stats["backtracks"], 8)
        self.assertEqual([t["alpha"] for t in res8.rounds[0]["trials"]], [2.0 ** (-k) for k in range(8)])

        # 2) Overriding ax_gn_backtrack_max == 6 tries exactly 6 halvings:
        cfg6 = dataclasses.replace(cfg8, inference={**cfg8.inference, "ax_gn_backtrack_max": 6})
        res6 = SA.marginalize_node(base, dm, cfg6, inst, f_weak, ("ax_a",))
        self.assertEqual(res6.stats["line_search_trials"], 6)
        self.assertEqual(res6.stats["backtracks"], 6)

        # 3) Narrow basin on obs_x = 0.0 fails on trials 1..7 and succeeds on the 8th trial (alpha = 1/128):
        f_narrow = SA.make_findings(base, [(obs["obs_x"], 1.0, 0.0, None)])
        res_hit8 = SA.marginalize_node(base, dm, cfg8, inst, f_narrow, ("ax_a", "ax_b"))
        self.assertEqual(len(res_hit8.rounds[0]["trials"]), 8)
        self.assertEqual(res_hit8.rounds[0]["accepted_alpha"], 1.0 / 128.0)

    def test_positive_observed_nonfinite_curvature_row_triggers_scenario_d_with_mode_and_counter(self):
        dm, obs = build_linear_model(rates=False, extra_obs=self.STUDENT_T_OBS_YAML)
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # 1) t6q 12.2 第 2 条 960 行改了原 t6p 临时读法：st_log_p_res (on: log, resolution: 0.5) 出现有效读数 y = 0.0 时，
        #    取精确极限 I_m = 0（全零行），节点正常走通、不再判 SLOPES_NONFINITE，终点记下读数计数与零曲率计数：
        f_nonpos = SA.make_findings(base, [(obs["st_log_p_res"], 1.0, 0.0, None)])
        act = SA.select_active_h0(base, f_nonpos, cfg)
        self.assertIsNotNone(act)
        self.assertEqual(act.axes, ("ax_a",))

        res = SA.marginalize_h0(base, dm, cfg, f_nonpos)
        self.assertTrue(res.valid)
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.stats["pos_obs_nonpositive_log_reading_count"], 1)
        self.assertEqual(res.stats["pos_obs_zero_curv_count"], 1)

        # 2) 其他原因（如预测值 mu <= 0）导致正部观测信息行非有限时，照旧按场景 D (line 996) 走 SLOPES_NONFINITE 并标明 positive_observed：
        real_info_row = laplace_glue.information_row

        def info_row_mu_nonpos_on_pos_obs(o, pred, r, slope, mode):
            if mode == laplace_glue.CURVATURE_POSITIVE_OBSERVED:
                bad_pred = lk.Prediction("continuous", -0.5, pred.slope)
                return real_info_row(o, bad_pred, r, slope, mode)
            return real_info_row(o, pred, r, slope, mode)

        f_pos_read = SA.make_findings(base, [(obs["st_log_p_res"], 1.0, 2.5, None)])
        with mock.patch.object(laplace_glue, "information_row", side_effect=info_row_mu_nonpos_on_pos_obs):
            res_bad = SA.marginalize_h0(base, dm, cfg, f_pos_read)
        self.assertFalse(res_bad.valid)
        self.assertEqual(res_bad.status, SA.TRIAL_INVALID)
        self.assertEqual(res_bad.stats["failure_reason"], SA.SLOPES_NONFINITE)
        self.assertTrue(
            any("positive_observed" in msg for msg in res_bad.stats["failure_detail"]),
            res_bad.stats["failure_detail"],
        )


class T6qTwoStageGaussNewtonTests(unittest.TestCase):
    """写法约定 t6q 12.2 第 2 条 lines 956-970: two-stage GN (Stage 1 fisher -> Stage 2 positive_observed),
    single-walk dual precision assembly, irreversible in-round switching without extra ODE walk, mandatory H_pos
    endpoint closure across all stop stages/reasons, line 960 log+resolution y <= 0 zero row, and 6 node diagnostics."""

    EXTRA_OBS_YAML = (
        T6pPositiveObservedAxisCurvatureTests.STUDENT_T_OBS_YAML
        + "  - {observation_id: st_x_b, name_ja: 学生XB, name_en: StXB, kind: continuous, reads: d.x, unit: u,\n"
        + "     noise: {family: student_t, df: 4.0, on: linear, scale: 0.5}}\n"
        + "  - {observation_id: st_x_c, name_ja: 学生XC, name_en: StXC, kind: continuous, reads: d.x, unit: u,\n"
        + "     noise: {family: student_t, df: 4.0, on: linear, scale: 0.5}}\n"
        + "  - {observation_id: st_log_p_plain, name_ja: 学生対無丸, name_en: StLogPPlain, kind: continuous,\n"
        + "     reads: d.pos, unit: u, noise: {family: student_t, df: 5.0, on: log, scale: 0.25}}\n"
        + "  - {observation_id: st_const_zero_slope, name_ja: 零斜学生, name_en: StZeroSlope, kind: continuous,\n"
        + "     expr: \"2.0 + 0.0 * d.x\", unit: u, noise: {family: student_t, df: 4.0, on: linear, scale: 0.5}}\n"
    )

    def test_1_q_rem_fisher_above_switch_stays_in_fisher_stage_and_steps_along_h_fisher(self):
        # At z = 0 on H0 (rates=False):
        # - obs_y(1.0) = 6.0 (normal, scale 0.8) makes q_rem^Fisher(0) > 11.4 > ax_gn_switch_q_nats (5.0);
        # - st_x(1.0) = 5.0 (student_t, df 4, scale 0.5, r(0) = 10 >= 2) has I_ef = 20/7 > 0 while I_pos = 0,
        #   so H_fisher(0)^{-1} g(0) and H_pos(0)^{-1} g(0) differ by > 0.9 in L2 norm.
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={"ax_gn_steps": 1, "ax_gn_tol_nats": 1.0e-9, "surprise_eps": 0.0},
        )
        cfg = dm.model.config
        self.assertEqual(cfg.inference["ax_gn_switch_q_nats"], 5.0)
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_y"], 1.0, 6.0, None), (obs["st_x"], 1.0, 5.0, None)])

        ctx = SA._build_context(base, dm, cfg, (), findings)
        z0 = np.zeros(2, dtype=float)
        ev0 = SA._eval_point(ctx, (0, 1), z0, True)
        self.assertTrue(ev0.ok)
        dz_fisher, q_rem_f0, hld_f0, _ = SA._quadratic_metrics(ev0.g_ax, ev0.H_fisher)
        dz_pos, _, _, _ = SA._quadratic_metrics(ev0.g_ax, ev0.H_pos)
        self.assertGreater(q_rem_f0, float(cfg.inference["ax_gn_switch_q_nats"]))
        self.assertGreater(float(np.linalg.norm(dz_fisher - dz_pos)), 0.9)

        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertEqual(len(res.rounds), 1)
        r0 = res.rounds[0]
        self.assertEqual(r0["stage"], SA.STAGE_FISHER)
        self.assertFalse(r0["switched"])
        self.assertEqual(r0["q_rem_fisher_start"], q_rem_f0)
        self.assertEqual(r0["q_rem_start"], r0["q_rem_fisher_start"])
        self.assertEqual(r0["half_logdet_H_start"], hld_f0)
        self.assertEqual(r0["accepted_alpha"], 1.0)
        want_z1 = z0 + float(r0["accepted_alpha"]) * dz_fisher
        self.assertTrue(np.array_equal(res.z_star, want_z1))
        self.assertIsNone(res.stats["switch_round"])
        self.assertEqual(res.stats["phase1_steps"], 1)
        self.assertEqual(res.stats["phase2_steps"], 0)

    def test_2_q_rem_fisher_at_or_below_switch_switches_in_round_without_extra_ode_walk(self):
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={"ax_gn_steps": 1, "ax_gn_tol_nats": 1.0e-9, "surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(base, [(obs["obs_y"], 1.0, 6.0, None), (obs["st_x"], 1.0, 5.0, None)])

        ctx = SA._build_context(base, dm, cfg, (), findings)
        z0 = np.zeros(2, dtype=float)
        ev0 = SA._eval_point(ctx, (0, 1), z0, True)
        dz_fisher, q_rem_f0, _, _ = SA._quadratic_metrics(ev0.g_ax, ev0.H_fisher)
        dz_pos, q_rem_p0, hld_p0, _ = SA._quadratic_metrics(ev0.g_ax, ev0.H_pos)
        self.assertNotAlmostEqual(q_rem_f0, q_rem_p0, places=2)

        # Reference 1-round run that does NOT switch at z = 0 (ax_gn_switch_q_nats = 5.0 < q_rem_f0):
        real_eval = SA._eval_point
        calls_no_sw: list[bool] = []
        with mock.patch.object(
            SA, "_eval_point", side_effect=lambda c_a, cols_a, z_a, ws_a: (calls_no_sw.append(ws_a) or real_eval(c_a, cols_a, z_a, ws_a))
        ):
            res_no_sw = SA.marginalize_h0(base, dm, cfg, findings)

        # 1 ULP below q_rem_f0 does NOT switch, confirming sw_thresh == q_rem_f0 below sits on the exact boundary:
        cfg_1ulp_below = dataclasses.replace(
            cfg, inference={**cfg.inference, "ax_gn_switch_q_nats": float(np.nextafter(q_rem_f0, 0.0))}
        )
        res_1ulp_below = SA.marginalize_h0(base, dm, cfg_1ulp_below, findings)
        self.assertEqual(res_1ulp_below.rounds[0]["stage"], SA.STAGE_FISHER)
        self.assertFalse(res_1ulp_below.rounds[0]["switched"])
        self.assertTrue(np.array_equal(res_1ulp_below.z_star, z0 + 1.0 * dz_fisher))

        # Switching at z = 0 both with large ax_gn_switch_q_nats (1e6) and at exact boundary equality (== q_rem_f0):
        for sw_thresh in (1.0e6, q_rem_f0):
            cfg_sw = dataclasses.replace(cfg, inference={**cfg.inference, "ax_gn_switch_q_nats": sw_thresh})
            calls_sw: list[bool] = []
            with mock.patch.object(
                SA, "_eval_point", side_effect=lambda c_a, cols_a, z_a, ws_a: (calls_sw.append(ws_a) or real_eval(c_a, cols_a, z_a, ws_a))
            ):
                res_sw = SA.marginalize_h0(base, dm, cfg_sw, findings)
            self.assertTrue(res_sw.valid)
            # Identical _eval_point call sequence [True (z=0), False (alpha=1 trial), True (z* endpoint)] -> zero extra ODE walk!
            self.assertEqual(calls_sw, calls_no_sw)
            self.assertEqual(calls_sw, [True, False, True])
            self.assertEqual(res_sw.stats["sens_walks"], res_no_sw.stats["sens_walks"])
            self.assertEqual(res_sw.stats["value_walks"], res_no_sw.stats["value_walks"])
            self.assertEqual((res_sw.stats["sens_walks"], res_sw.stats["value_walks"]), (2, 1))
            r0 = res_sw.rounds[0]
            self.assertEqual(r0["stage"], SA.STAGE_POSITIVE_OBSERVED)
            self.assertTrue(r0["switched"])
            self.assertEqual(r0["q_rem_fisher_start"], q_rem_f0)
            self.assertEqual(r0["q_rem_start"], q_rem_p0)
            self.assertEqual(r0["half_logdet_H_start"], hld_p0)
            self.assertEqual(res_sw.stats["switch_round"], 0)
            self.assertEqual(res_sw.stats["phase1_steps"], 0)
            self.assertEqual(res_sw.stats["phase2_steps"], 1)
            want_z1_pos = z0 + float(r0["accepted_alpha"]) * dz_pos
            self.assertTrue(np.array_equal(res_sw.z_star, want_z1_pos))

        # Switch + immediate Stage 2 q_rem_tol early stop at z = 0 uses only 1 sensitivity walk and 0 value walks:
        # For st_x(1.0) = 0.15 on H0: q_rem^Fisher(0) = 50.4 / 652.3959 ≈ 0.0772537 <= ax_gn_switch_q_nats (5.0)
        # and q_rem^pos(0) = 7.2 / 141.8481 ≈ 0.0507585 <= ax_gn_tol_nats (0.06), while q_rem^Fisher(0) > 0.06.
        f_tiny = SA.make_findings(base, [(obs["st_x"], 1.0, 0.15, None)])
        cfg_tiny = dataclasses.replace(cfg, inference={**cfg.inference, "ax_gn_tol_nats": 0.06})
        calls_tiny: list[bool] = []
        with mock.patch.object(
            SA, "_eval_point", side_effect=lambda c_a, cols_a, z_a, ws_a: (calls_tiny.append(ws_a) or real_eval(c_a, cols_a, z_a, ws_a))
        ):
            res_tiny = SA.marginalize_h0(base, dm, cfg_tiny, f_tiny)
        self.assertTrue(res_tiny.valid)
        self.assertIsNotNone(res_tiny.active)
        cols_tiny = res_tiny.active.indices
        self.assertGreaterEqual(len(cols_tiny), 1)
        ctx_tiny = SA._build_context(base, dm, cfg_tiny, (), f_tiny)
        z0_tiny = np.zeros(len(cols_tiny), dtype=float)
        ev0_tiny = SA._eval_point(ctx_tiny, cols_tiny, z0_tiny, True)
        self.assertTrue(ev0_tiny.ok)
        q_rem_tiny_f0 = SA._quadratic_metrics(ev0_tiny.g_ax, ev0_tiny.H_fisher)[1]
        q_rem_tiny_p0 = SA._quadratic_metrics(ev0_tiny.g_ax, ev0_tiny.H_pos)[1]
        self.assertLessEqual(q_rem_tiny_f0, float(cfg_tiny.inference["ax_gn_switch_q_nats"]))
        self.assertLessEqual(q_rem_tiny_p0, float(cfg_tiny.inference["ax_gn_tol_nats"]))
        self.assertGreater(q_rem_tiny_f0, float(cfg_tiny.inference["ax_gn_tol_nats"]))

        self.assertEqual(calls_tiny, [True])
        self.assertEqual((res_tiny.stats["sens_walks"], res_tiny.stats["value_walks"], res_tiny.stats["gn_steps"]), (1, 0, 0))
        self.assertEqual((res_tiny.stats["phase1_steps"], res_tiny.stats["phase2_steps"]), (0, 0))
        self.assertEqual(res_tiny.stats["switch_round"], 0)
        self.assertEqual(res_tiny.stats["stop_stage"], SA.STAGE_POSITIVE_OBSERVED)
        self.assertEqual(res_tiny.stats["stop_reason"], SA.STOP_Q_REM_TOL)
        self.assertEqual(res_tiny.stats["q_rem_star"], q_rem_tiny_p0)
        self.assertEqual(len(res_tiny.rounds), 1)
        self.assertEqual(res_tiny.rounds[0]["q_rem_fisher_start"], q_rem_tiny_f0)
        self.assertEqual(res_tiny.rounds[0]["q_rem_start"], q_rem_tiny_p0)
        self.assertIsNone(res_tiny.rounds[0]["accepted_alpha"])

    def test_3_stage_switch_is_irreversible_even_if_later_q_rem_fisher_exceeds_switch_threshold(self):
        # 3 readings of st_x(1.0) = 4.0 on 1 active axis ("ax_a",):
        # - Round 0 (z = 0, r = 8 >= 2): q_rem^Fisher(0) ≈ 0.6722 <= ax_gn_switch_q_nats (0.70) -> switches to
        #   positive_observed in Round 0, where H_pos(0) = [[1.0]] takes alpha = 1 step to z^(1) ≈ 4.2353;
        # - Round 1 (z^(1) ≈ 4.2353, r ≈ -2.1647): Student-t score rises near |r| ~ 2 so q_rem^Fisher(z^(1)) ≈ 6.54
        #   is > 9x ABOVE ax_gn_switch_q_nats (0.70)! Switch is irreversible, so Round 1 MUST stay positive_observed.
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={
                "ax_gn_switch_q_nats": 0.70,
                "ax_gn_steps": 4,
                "ax_gn_tol_nats": 1.0e-9,
                "surprise_eps": 0.0,
            },
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        findings = SA.make_findings(
            base,
            [
                (obs["st_x"], 1.0, 4.0, None),
                (obs["st_x_b"], 1.0, 4.0, None),
                (obs["st_x_c"], 1.0, 4.0, None),
            ],
        )

        res = SA.marginalize_node(base, dm, cfg, (), findings, ("ax_a",))
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["switch_round"], 0)
        self.assertGreaterEqual(len(res.rounds), 3)
        self.assertTrue(res.rounds[0]["switched"])
        self.assertEqual(res.rounds[0]["stage"], SA.STAGE_POSITIVE_OBSERVED)
        self.assertLessEqual(res.rounds[0]["q_rem_fisher_start"], 0.70)

        # Verify that at the start of Round 1 (z^(1)), q_rem^Fisher(z^(1)) genuinely exceeds 0.70 by a wide margin:
        ctx = SA._build_context(base, dm, cfg, (), findings)
        z0_1d = np.zeros(1, dtype=float)
        ev0_1d = SA._eval_point(ctx, (0,), z0_1d, True)
        dz0_pos, _, _, _ = SA._quadratic_metrics(ev0_1d.g_ax, ev0_1d.H_pos)
        z1 = z0_1d + float(res.rounds[0]["accepted_alpha"]) * dz0_pos
        ev1 = SA._eval_point(ctx, (0,), z1, True)
        _, q_rem_f1, _, _ = SA._quadratic_metrics(ev1.g_ax, ev1.H_fisher)
        self.assertGreater(q_rem_f1, 6.0)
        self.assertGreater(q_rem_f1, float(cfg.inference["ax_gn_switch_q_nats"]))

        # Every round after switching stays in positive_observed with switched=False and q_rem_fisher_start=None:
        for rnd in res.rounds[1:]:
            self.assertEqual(rnd["stage"], SA.STAGE_POSITIVE_OBSERVED)
            self.assertFalse(rnd["switched"])
            self.assertIsNone(rnd["q_rem_fisher_start"])
        # Confirm Round 1 stepped along H_pos(z^(1))^{-1} g(z^(1)) (not H_fisher(z^(1))^{-1} g(z^(1))):
        _, want_q1_pos, _, _ = SA._quadratic_metrics(ev1.g_ax, ev1.H_pos)
        self.assertEqual(res.rounds[1]["q_rem_start"], want_q1_pos)
        self.assertEqual(res.stats["phase1_steps"], 0)
        self.assertEqual(res.stats["phase2_steps"], res.stats["gn_steps"])

    def test_4_endpoint_always_uses_h_pos_even_when_stopped_in_stage1_by_max_steps_or_not_improved(self):
        # Sharp propensity disease (-5 * exp(16 * d.x) + 81 * d.x) stalls all 8 halving trials in Stage 1 while
        # st_x(1.0) = 5.0 (outlier |r| = 10 >= 2) makes H_pos(0) == [[1.0]] != H_fisher(0) ≈ [[5.1143]].
        sharp_stage1_d = (
            "disease_id: sharp_stage1_d\n"
            "name_ja: 一段急壁病\n"
            "name_en: Stage1 Sharp\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -1.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: exp, scale: 16.0, weight: -5.0}\n"
            "    - {var: d.x, kernel: linear, weight: 81.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
        )
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            extra_diseases={"sharp_stage1_d.yaml": sharp_stage1_d},
            cfg_overrides={
                "ax_gn_switch_q_nats": 1.0e-12,
                "ax_gn_steps": 2,
                "ax_gn_tol_nats": 1.0e-12,
                "surprise_eps": 0.0,
            },
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))

        # Case A: max_steps in Stage 1 ("fisher")
        f_ms = SA.make_findings(base, [(obs["obs_y"], 1.0, 6.0, None), (obs["st_x"], 1.0, 10.0, None)])
        res_ms = SA.marginalize_h0(base, dm, cfg, f_ms)
        self.assertTrue(res_ms.valid)
        self.assertEqual(res_ms.stats["stop_reason"], SA.STOP_MAX_STEPS)
        self.assertEqual(res_ms.stats["stop_stage"], SA.STAGE_FISHER)
        self.assertIsNone(res_ms.stats["switch_round"])
        self.assertEqual((res_ms.stats["phase1_steps"], res_ms.stats["phase2_steps"]), (2, 0))

        ctx_ms = SA._build_context(base, dm, cfg, (), f_ms)
        ev_ms_end = SA._eval_point(ctx_ms, [0, 1], res_ms.z_star, True)
        _, q_ms_want, hld_ms_want, quad_ms_want = SA._quadratic_metrics(ev_ms_end.g_ax, ev_ms_end.H_pos)
        self.assertTrue(np.array_equal(res_ms.H_ax, ev_ms_end.H_pos))
        self.assertEqual(res_ms.stats["q_rem_star"], q_ms_want)
        self.assertEqual(res_ms.stats["half_logdet_H_star"], hld_ms_want)
        self.assertEqual(res_ms.ln_z_nl, ev_ms_end.F + quad_ms_want)
        self.assertGreater(float(np.max(np.abs(res_ms.H_ax - ev_ms_end.H_fisher))), 1.0)

        # Case B: not_improved in Stage 1 ("fisher")
        inst_ni = (SA.Instance("sharp_stage1_d", 0.0, 0.0),)
        f_ni = SA.make_findings(base, [(obs["st_x"], 1.0, 5.0, None)])
        res_ni = SA.marginalize_node(base, dm, cfg, inst_ni, f_ni, ("ax_a",))
        self.assertTrue(res_ni.valid)
        self.assertEqual(res_ni.stats["stop_reason"], SA.STOP_NOT_IMPROVED)
        self.assertEqual(res_ni.stats["stop_stage"], SA.STAGE_FISHER)
        self.assertIsNone(res_ni.stats["switch_round"])
        self.assertEqual((res_ni.stats["phase1_steps"], res_ni.stats["phase2_steps"]), (0, 0))

        ctx_ni = SA._build_context(base, dm, cfg, inst_ni, f_ni)
        ev_ni_end = SA._eval_point(ctx_ni, [0], res_ni.z_star, True)
        _, q_ni_want, hld_ni_want, quad_ni_want = SA._quadratic_metrics(ev_ni_end.g_ax, ev_ni_end.H_pos)
        self.assertTrue(np.array_equal(res_ni.H_ax, ev_ni_end.H_pos))
        self.assertEqual(res_ni.stats["q_rem_star"], q_ni_want)
        self.assertEqual(res_ni.stats["half_logdet_H_star"], hld_ni_want)
        self.assertEqual(res_ni.ln_z_nl, ev_ni_end.F + quad_ni_want)
        self.assertGreater(float(np.max(np.abs(res_ni.H_ax - ev_ni_end.H_fisher))), 1.0)

    def test_5_log_with_resolution_nonpositive_reading_zero_row_endpoint_count_and_no_res_path(self):
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={"surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # Multi-step nonlinear run with two log+resolution non-positive readings (0.0 and -0.1 within [-0.25, 0.25) bin):
        # _eval_point(..., want_sens=True) runs >= 3 times, yet pos_obs_nonpositive_log_reading_count is counted ONCE at z*!
        findings = SA.make_findings(
            base,
            [
                (obs["st_log_p_res"], 1.0, 0.0, None),
                (obs["st_log_p_res"], 1.0, -0.1, None),
                (obs["obs_exp_x"], 1.0, 8.0, None),
            ],
        )
        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        self.assertGreaterEqual(res.stats["sens_walks"], 3)
        self.assertEqual(res.stats["pos_obs_nonpositive_log_reading_count"], 2)
        self.assertEqual(res.stats["pos_obs_zero_curv_count"], 2)

        # on: log WITHOUT resolution and y <= 0: likelihood.loglik returns -inf -> OBSERVATION_INVALID in _eval_point:
        f_no_res = SA.make_findings(base, [(obs["st_log_p_plain"], 1.0, 0.0, None)])
        res_no_res = SA.marginalize_h0(base, dm, cfg, f_no_res)
        self.assertFalse(res_no_res.valid)
        self.assertEqual(res_no_res.status, SA.TRIAL_INVALID)
        self.assertEqual(res_no_res.stats["failure_reason"], SA.OBSERVATION_INVALID)

    def test_6_h_fisher_and_h_pos_from_single_sensitivity_walk_match_hand_assembly_bit_for_bit(self):
        dm, obs = build_linear_model(
            rates=True,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={"surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.5, 2.0]))
        readings = [
            (obs["st_x"], 0.5, 1.9, None),
            (obs["st_x"], 2.0, 40.0, None),          # outlier I_pos = 0
            (obs["st_x_rel"], 2.0, 4.8, None),
            (obs["st_x_rel"], 0.5, "<1.0", None),
            (obs["st_log_p_res"], 0.5, 0.0, None),   # line 960 y <= 0 -> I_pos = 0
            (obs["st_log_p_res"], 2.0, 2.5, None),
            (obs["obs_y"], 2.0, 1.3, None),
            (obs["bin_y"], 0.5, True, None),
            (obs["ord_y"], 2.0, "mid", None),
        ]
        findings = SA.make_findings(base, readings)
        inst = (SA.Instance("lin_d", 0.0, 0.0),)
        ctx = SA._build_context(base, dm, cfg, inst, findings)
        cols = (0, 1)
        d_ax = len(cols)
        z_pt = np.array([0.25, -0.35], dtype=float)

        real_run = integrate_sens.run
        sens_results = []
        read_calls = []
        real_read = findings.read

        def spy_run(*args, **kwargs):
            out = real_run(*args, **kwargs)
            sens_results.append((kwargs.get("sens", True), kwargs.get("t_stop"), kwargs.get("t_out"), out))
            return out

        def spy_read(*args, **kwargs):
            read_calls.append((args[2], kwargs.get("slopes", True)))
            return real_read(*args, **kwargs)

        with mock.patch.object(integrate_sens, "run", side_effect=spy_run), mock.patch.object(
            findings, "read", side_effect=spy_read
        ):
            ev = SA._eval_point(ctx, cols, z_pt, True)

        self.assertTrue(ev.ok)
        # Exactly 1 forward sensitivity walk across [t_init, 0] + [0, t_stop] (2 segments of the same single walk)
        # and 2 findings.read calls (expected_fisher + positive_observed, no extra reads):
        self.assertEqual(len(sens_results), len(ev.walk_record["segments"]))
        self.assertEqual(len(sens_results), 2)
        self.assertTrue(all(flag is True for flag, _, _, _ in sens_results))
        self.assertEqual(
            read_calls,
            [(laplace_glue.CURVATURE_EXPECTED_FISHER, True), (laplace_glue.CURVATURE_POSITIVE_OBSERVED, True)],
        )

        # Extract y_t, present_t, and S_t from that single walk following _eval_point lines 991-1002 & 1057-1062,
        # then assemble H_fisher & H_pos in the identical ctx.obs_times / findings.items / BLAS order:
        state_by_t = {}
        for _, t_stop_seg, _, sr in sens_results:
            for idx_t, tt in enumerate(sr.t.tolist()):
                state_by_t[float(tt)] = (
                    sr.y[idx_t].copy(),
                    sr.present[idx_t].copy(),
                    sr.S[idx_t, :, :d_ax].copy(),
                )
            if t_stop_seg == 0.0 and 0.0 in ctx.obs_times:
                state_by_t[0.0] = (
                    sr.y_end.copy(),
                    sr.present_end.copy(),
                    sr.S_end[:, :d_ax].copy(),
                )

        H_hand_fisher = np.eye(d_ax, dtype=float)
        H_hand_pos = np.eye(d_ax, dtype=float)
        for ts in ctx.obs_times:
            y_t, p_t, S_t = state_by_t[ts]
            st_t = lk.State(
                base.c,
                np.where(p_t, y_t, 0.0),
                p_t,
                laplace_glue.input_vector(base.c, findings.inputs_at(ts)),
                slopes=True,
                t=ts,
            )
            rows_ef_ts = []
            rows_pos_ts = []
            for m_idx, (o_m, ts_m, r_m) in enumerate(findings.items):
                if ts_m != ts:
                    continue
                sw_m = math.sqrt(float(findings.weights[m_idx]))
                pred_m = lk.predict(o_m, st_t)
                self.assertTrue(pred_m.ok, pred_m.problem)
                slope_m = np.asarray(pred_m.slope, dtype=float)
                rows_ef_ts.append(
                    sw_m * laplace_glue.information_row(o_m, pred_m, r_m, slope_m, laplace_glue.CURVATURE_EXPECTED_FISHER)
                )
                rows_pos_ts.append(
                    sw_m * laplace_glue.information_row(o_m, pred_m, r_m, slope_m, laplace_glue.CURVATURE_POSITIVE_OBSERVED)
                )
            rk_ef = np.asarray(rows_ef_ts, dtype=float).reshape(-1, base.c.n)
            rk_pos = np.asarray(rows_pos_ts, dtype=float).reshape(-1, base.c.n)
            rs_ef = rk_ef @ S_t
            rs_pos = rk_pos @ S_t
            H_hand_fisher = H_hand_fisher + rs_ef.T @ rs_ef
            H_hand_pos = H_hand_pos + rs_pos.T @ rs_pos
        H_hand_fisher = 0.5 * (H_hand_fisher + H_hand_fisher.T)
        H_hand_pos = 0.5 * (H_hand_pos + H_hand_pos.T)

        self.assertTrue(np.array_equal(ev.H_fisher, H_hand_fisher))
        self.assertTrue(np.array_equal(ev.H_pos, H_hand_pos))
        self.assertFalse(np.array_equal(ev.H_fisher, ev.H_pos))

    def test_7_six_node_diagnostics_consistent_across_two_stages_d_ax_zero_and_invalid(self):
        dm, obs = build_linear_model(
            rates=False,
            extra_obs=self.EXTRA_OBS_YAML,
            cfg_overrides={"ax_gn_tol_nats": 1.0e-8, "surprise_eps": 0.0},
        )
        cfg = dm.model.config
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # Mixed findings on H0:
        # - obs_exp_x = 12.0 drives q_rem^Fisher(0) >> 5.0 so >= 1 step is accepted in Stage 1 ("fisher") before
        #   switching to Stage 2 ("positive_observed") and accepting >= 1 step in Stage 2;
        # - st_x = 25.0 is an outlier at z* (I_m = 0);
        # - st_log_p_res = 0.0 has I_m = 0 per line 960;
        # - st_log_p_res = 2.5 is an inlier at z* (I_m > 0);
        # - st_const_zero_slope = 2.0 has pred.slope == 0 everywhere YET r = 0 -> I_m = 5 > 0 (must NOT be counted!).
        findings = SA.make_findings(
            base,
            [
                (obs["obs_exp_x"], 1.0, 12.0, None),
                (obs["st_x"], 1.0, 25.0, None),
                (obs["st_log_p_res"], 1.0, 0.0, None),
                (obs["st_log_p_res"], 1.0, 2.5, None),
                (obs["st_const_zero_slope"], 1.0, 2.0, None),
            ],
        )
        res = SA.marginalize_h0(base, dm, cfg, findings)
        self.assertTrue(res.valid)
        st = res.stats
        self.assertGreaterEqual(st["phase1_steps"], 1)
        self.assertGreaterEqual(st["phase2_steps"], 1)
        self.assertEqual(st["phase1_steps"] + st["phase2_steps"], st["gn_steps"])

        want_p1 = sum(1 for r in res.rounds if r["stage"] == SA.STAGE_FISHER and r["accepted_alpha"] is not None)
        want_p2 = sum(
            1 for r in res.rounds if r["stage"] == SA.STAGE_POSITIVE_OBSERVED and r["accepted_alpha"] is not None
        )
        self.assertEqual((st["phase1_steps"], st["phase2_steps"]), (want_p1, want_p2))

        switched_rounds = [r["round"] for r in res.rounds if r["switched"]]
        self.assertEqual(len(switched_rounds), 1)
        self.assertEqual(st["switch_round"], switched_rounds[0])
        self.assertEqual(st["stop_stage"], res.rounds[-1]["stage"])
        self.assertEqual(st["stop_stage"], SA.STAGE_POSITIVE_OBSERVED)

        want_max_step = max(
            (float(r["accepted_step_norm"]) for r in res.rounds if r["accepted_alpha"] is not None),
            default=0.0,
        )
        self.assertGreater(want_max_step, 0.0)
        self.assertEqual(st["max_step_norm"], want_max_step)

        # Hand-count uncensored continuous student_t readings with I_m == 0 at endpoint z*:
        pt_star = res.trajectory.point(1.0)
        st_star = lk.State(
            base.c,
            np.where(pt_star.present, pt_star.y, 0.0),
            pt_star.present,
            laplace_glue.input_vector(base.c, SA.case_inputs_at(base, 1.0)),
            slopes=True,
            t=1.0,
        )
        hand_zero_curv = 0
        for o_m, _, r_m in findings.items:
            if o_m.kind == "continuous" and o_m.noise.family == "student_t" and r_m.kind == "value":
                pred_m = lk.predict(o_m, st_star)
                if o_m.id == "st_const_zero_slope":
                    self.assertTrue(np.all(np.asarray(pred_m.slope, dtype=float) == 0.0))
                if laplace_glue.student_t_positive_observed_is_zero(o_m, pred_m, r_m):
                    hand_zero_curv += 1
        self.assertEqual(hand_zero_curv, 2)  # st_x=25.0 + st_log_p_res=0.0 (st_const_zero_slope NOT counted)
        self.assertEqual(st["pos_obs_zero_curv_count"], hand_zero_curv)

        # d_ax = 0 node:
        res_d0 = SA.marginalize_h0(base, dm, cfg, SA.make_findings(base, [(obs["obs_weak"], 1.0, 0.0, None)]))
        self.assertTrue(res_d0.valid)
        self.assertEqual((res_d0.stats["phase1_steps"], res_d0.stats["phase2_steps"]), (0, 0))
        self.assertIsNone(res_d0.stats["stop_stage"])
        self.assertIsNone(res_d0.stats["switch_round"])
        self.assertEqual(res_d0.stats["max_step_norm"], 0.0)
        self.assertIsNone(res_d0.stats["pos_obs_zero_curv_count"])

        # trial_invalid node: all 6 stage diagnostics are None (no valid endpoint z*)
        res_inv = SA.marginalize_h0(base, dm, cfg, SA.make_findings(base, [(obs["obs_ln_x"], 1.0, 0.0, None)]))
        self.assertFalse(res_inv.valid)
        self.assertIsNone(res_inv.stats["phase1_steps"])
        self.assertIsNone(res_inv.stats["phase2_steps"])
        self.assertIsNone(res_inv.stats["stop_stage"])
        self.assertIsNone(res_inv.stats["switch_round"])
        self.assertIsNone(res_inv.stats["max_step_norm"])
        self.assertIsNone(res_inv.stats["pos_obs_zero_curv_count"])


if __name__ == "__main__":
    unittest.main()
