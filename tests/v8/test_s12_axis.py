"""12.2 第 2 条: active-axis selection, 0-step linear estimate, and fixed-step strictly positive-definite
Gauss-Newton marginalization ln Z_ax (shared by H0, single-disease and dual-disease nodes), plus scenario D
(12.2 第 5 条) and LOO findings subsets (12.4 第 5 条).  Small given matrices and toy systems only; no patient."""
from __future__ import annotations

import dataclasses
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy import linalg as la, stats

import _config
from _model import Model
from v8 import disease as D, integrate_sens, observe, ode_halt, s12_axis as SA, s12_base as SB, s12_tol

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
                       extra_obs: str = "", with_tx: bool = False):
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
    """12.2 第 2 条 line 947: A_jj >= active_axis_min_info or |b_j| >= active_axis_min_grad."""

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
        dm, obs = build_linear_model(rates=False)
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
    """12.2 第 2 条 line 942: t_init = min({t0 - lag_i} U {max(t_traj_start, t_obs_min), t0})."""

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
        # Held finding at -200.0 reads P_pre(t_traj_start; z*) = mu_pre(t_traj_start) + J_ax(t_traj_start) z*
        # with no ODE stepping before t_traj_start (float64 dot-product roundoff -> 1e-12).
        pt_hold = base.mu_pre(base.t_traj_start)
        want_y_hold = pt_hold.y + pt_hold.J[:, list(r_early.active.indices)] @ r_early.z_star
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
        r_deep = SA.marginalize_node(base, dm, cfg, inst_two, f_early, None)
        self.assertTrue(r_deep.valid)
        self.assertAlmostEqual(r_deep.t_init, want_onset, places=12)


class ZeroActiveAxes(unittest.TestCase):
    """12.2 第 2 条 lines 947, 951: d_ax = 0 -> Δ^act = 0 and ln Z^NL = ln Z^lin = F(0)."""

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
        res_d = SA.marginalize_node(base, dm, cfg, inst, findings, None)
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

        f_obs0 = 0.0
        g_obs = np.zeros(2)
        H_ax = np.eye(2)
        for which, t, y_read, sigma in obs_specs:
            mu_t, S_t = state_and_sens(t)
            row_idx = 0 if which == "x" else 1
            pred0 = float(mu_t[row_idx])
            s_vec = S_t[row_idx, :]
            f_obs0 += float(stats.norm.logpdf(y_read, loc=pred0, scale=sigma))
            g_obs += ((y_read - pred0) / (sigma ** 2)) * s_vec
            H_ax += np.outer(s_vec, s_vec) / (sigma ** 2)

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

        f_obs0 = 0.0
        g_obs = np.zeros(2)
        H_ax = np.eye(2)
        for which, t, y_read, sigma in obs_specs:
            y_t, S_t = at_time[float(t)]
            cell_i = ix if which == "x" else iy
            pred0 = float(y_t[cell_i])
            s_vec = S_t[cell_i, :]
            f_obs0 += float(stats.norm.logpdf(y_read, loc=pred0, scale=sigma))
            g_obs += ((y_read - pred0) / (sigma ** 2)) * s_vec
            H_ax += np.outer(s_vec, s_vec) / (sigma ** 2)

        f0 = f_obs0 + f_prop0
        g0 = g_obs + g_prop
        z_true = np.linalg.solve(H_ax, g0)
        ln_z_true = f0 + 0.5 * float(g0 @ z_true) - 0.5 * float(np.linalg.slogdet(H_ax)[1])
        return z_true, H_ax, f0, ln_z_true

    def test_one_step_hits_closed_form_and_three_steps_do_not_move(self):
        # 10 h chronic span so J_ax(t_init) is O(1) and z* moves O(1) (~0.8) in 1 step.
        age = 20.0 + 10.0 / H
        dm1, obs1 = build_linear_model(rates=True, cfg_overrides={"ax_gn_steps": 1})
        dm3, obs3 = build_linear_model(rates=True, cfg_overrides={"ax_gn_steps": 3})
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
                                                          "ode_rtol_acute": 1.0e-8, "ode_atol_zero": 1.0e-10})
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
                                                          "ode_rtol_acute": 1.0e-11, "ode_atol_zero": 1.0e-13})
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
        dm0_1, obs0_1 = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 1})
        dm0_3, obs0_3 = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 3})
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
    """12.2 第 2 条 line 955: H_ax = I + sum S^T H_obs^GN S >= I (propensity curvature omitted)."""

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
        res = SA.marginalize_node(base, dm, dm.model.config, (SA.Instance("convex_d", 0.0, 0.0),), findings, None)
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
    """12.2 第 2 条 line 956 & 第 5 条 scenario D: backtracking up to ax_gn_backtrack_max, early exit vs full rounds,
    and per-round trace (F_start, ‖g_ax‖, tried α outcomes, accepted α, endpoint F(z*) & ‖g_ax(z*)‖)."""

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
        dm, obs = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 1, "ax_gn_backtrack_max": 4})
        base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        # d.pos starts at 2.0 with loading 0.5 on ax_a (so d.pos < 0 when z_a < -4.0 -> INIT_OUT_OF_DOMAIN).
        # Reading -10.0 on d.x pulls full step α=1 to z_a < -4 (invalid), while α=0.5 stays >= 0 and improves F.
        findings = SA.make_findings(base, [(obs["obs_x"], 1.0, -10.0, None)])
        res = SA.marginalize_node(base, dm, dm.model.config, (), findings, ("ax_a",))
        self.assertTrue(res.valid)
        self.assertEqual(res.stats["gn_steps"], 1)
        self.assertEqual(res.stats["backtracks"], 1)
        self.assertEqual(res.stats["line_search_trials"], 2)
        self.assertGreaterEqual(res.stats["trial_failures"].get(SA.INIT_OUT_OF_DOMAIN, 0), 1)
        self.assertGreater(res.f_star, res.f0)

        rnd = res.rounds[0]
        self.assertEqual(rnd["accepted_alpha"], 0.5)
        t0_rec = rnd["trials"][0]
        self.assertEqual(t0_rec["alpha"], 1.0)
        self.assertEqual(t0_rec["outcome"], SA.OUTCOME_INVALID)
        self.assertIsNone(t0_rec["f_trial"])
        self.assertEqual(t0_rec["failure_reason"], SA.INIT_OUT_OF_DOMAIN)
        # First named failure detail records the offending cell, out-of-domain value, and domain boundary (JSON str).
        self.assertIsInstance(t0_rec["failure_detail"], str)
        self.assertIn("d.pos = -", t0_rec["failure_detail"])
        self.assertIn("不为负", t0_rec["failure_detail"])
        self.assertEqual(rnd["trials"][1]["alpha"], 0.5)
        self.assertEqual(rnd["trials"][1]["outcome"], SA.OUTCOME_ACCEPTED)
        self.assertIsNone(rnd["trials"][1]["failure_reason"])
        self.assertIsNone(rnd["trials"][1]["failure_detail"])
        dumped_bt = json.loads(json.dumps(res.to_dict(), allow_nan=False))
        self.assertEqual(dumped_bt["rounds"][0]["trials"][0]["failure_detail"], t0_rec["failure_detail"])

    def test_running_full_gn_steps_adds_one_final_sensitivity_walk(self):
        dm, obs = build_linear_model(rates=False, cfg_overrides={"ax_gn_steps": 3, "ax_gn_backtrack_max": 4})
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
        dm, obs = build_linear_model(rates=True, extra_diseases={"flow_d.yaml": flow_disease}, with_tx=True)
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
                    "active_axis_min_info", "active_axis_min_grad", "ax_gn_steps", "ax_gn_backtrack_max"):
            bad_inf = dict(cfg.inference)
            del bad_inf[key]
            bad_cfg = dataclasses.replace(cfg, inference=bad_inf)
            with self.assertRaises(KeyError):
                SA.marginalize_h0(base, dm, bad_cfg, findings)


if __name__ == "__main__":
    unittest.main()
