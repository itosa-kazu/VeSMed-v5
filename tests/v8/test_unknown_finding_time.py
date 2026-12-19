"""写法约定 t6r 第 9 节细则 5 第 2 款（828–830 行）、细则 7（832–835 行）及第 12 节（918、920、931、935、939、957、966、974、981、1067 行）：
时刻不明所见（Finding.t_h is None）在新路（s12）全链路的进账与旧路（old）按名停单元测试。
"""
from __future__ import annotations

import dataclasses
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import _config
from test_ask import toy_root
from test_laplace_glue import C_T6P, OB_T6P
from test_s12_axis import build_linear_model
from test_s12_single import build_toy_system
from v8 import (
    absent,
    ask,
    disease as D,
    integrate_sens,
    laplace_glue as G,
    likelihood as lk,
    model_config as MC,
    posterior,
    s12,
    s12_axis as SA,
    s12_base as SB,
    s12_layer1 as L1,
    s12_search as S12S,
    s12_single as SS,
    s12_sweep as SW,
    treatment,
)


def _cfg_with(**overrides: float | int) -> MC.Config:
    base = _config.config()
    return dataclasses.replace(base, inference={**base.inference, **overrides})


def _state_for_t6p(a_x: float, a_y: float, a_b: float = -0.2) -> tuple[np.ndarray, np.ndarray]:
    y, present, found = absent.initial_state(C_T6P, {"a.x": a_x, "a.y": a_y})
    assert found == [], found
    ib = C_T6P.cells.index("a.b")
    y[ib], present[ib] = float(a_b), True
    return y, present


class TestHandCalculatedUnknownTimeLikelihoodAndDerivatives(unittest.TestCase):
    """手算小例：两个时刻 + 一条时刻不明所见（似然、担当 omega_k、梯度、两种曲率行、主轴 g_ax / H_Fisher / H_pos、第一层残差）。"""

    def test_two_timestamps_and_one_unknown_finding_score_grad_and_curvature_rows(self):
        y0, pr0 = _state_for_t6p(1.3, 0.7, -0.35)
        y1, pr1 = _state_for_t6p(2.4, 1.5, 0.25)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)
        cfg = _cfg_with(series_corr_floor=0.4, series_corr_tau_h=36.0, surprise_eps=0.0)

        # Check continuous normal, continuous student_t (where H_Fisher != H_pos), binary, and ordinal unknown findings
        unknown_cases = [
            ("normal_lin", OB_T6P["n_lin"], 180.0),
            ("student_t_lin", OB_T6P["t_lin"], 2.15),
            ("binary_yes", OB_T6P["bin"], "有"),
            ("ordinal_mid", OB_T6P["ord"], "2+"),
        ]
        o_anchor0 = OB_T6P["n_load"]
        o_anchor1 = OB_T6P["t_log"]

        for tag, o_unk, raw_val in unknown_cases:
            for share_series in (False, True):
                with self.subTest(tag=tag, share_series=share_series):
                    if not share_series:
                        readings = [
                            (o_anchor0, 0.0, 1.6, None),
                            (o_anchor1, 4.0, 1.9, None),
                            (o_unk, None, raw_val, None),
                        ]
                        want_w_unk = 1.0
                    else:
                        # Unknown finding shares observation_id with a timed finding at t = 0.0 h (n = 2 -> R_01 = rho_inf)
                        readings = [
                            (o_unk, 0.0, raw_val, None),
                            (o_anchor1, 4.0, 1.9, None),
                            (o_unk, None, raw_val, None),
                        ]
                        want_w_unk = 1.0 / (1.0 + 0.4 + G.SERIES_RIDGE)

                    f = G.Findings(C_T6P, readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))
                    self.assertEqual(f.T, (0.0, 4.0))
                    self.assertEqual(f.times, (0.0, 4.0))
                    self.assertEqual(f.labels[-1], f"{o_unk.id} @ 时刻不明")
                    self.assertAlmostEqual(float(f.weights[-1]), want_w_unk, places=14)

                    # Evaluate the unknown finding alone as a timed finding at t1 = 0.0 and at t2 = 4.0 by hand
                    rd_obj = lk.reading(o_unk, raw_val, None)
                    st0 = lk.State(C_T6P, y0, pr0, G.input_vector(C_T6P, {}), slopes=True, t=0.0)
                    st1 = lk.State(C_T6P, y1, pr1, G.input_vector(C_T6P, {}), slopes=True, t=4.0)
                    pred0 = lk.predict(o_unk, st0)
                    pred1 = lk.predict(o_unk, st1)
                    self.assertTrue(pred0.ok and pred1.ok)
                    ll0, d0 = lk.loglik(o_unk, pred0, rd_obj)
                    ll1, d1 = lk.loglik(o_unk, pred1, rd_obj)
                    slope0 = np.asarray(pred0.slope, dtype=float)
                    slope1 = np.asarray(pred1.slope, dtype=float)

                    # Equal-weight mixture: ell_m = ln((p_1 + p_2) / 2), omega_k = p_k / (p_1 + p_2)
                    p0 = math.exp(ll0)
                    p1 = math.exp(ll1)
                    want_ell_unk = math.log(0.5 * (p0 + p1))
                    omega0 = p0 / (p0 + p1)
                    omega1 = p1 / (p0 + p1)
                    self.assertNotAlmostEqual(ll0, ll1, places=3)

                    # Timed-only portion with the exact same weights w_0, w_1 for the first two readings
                    f_timed_0 = G.Findings(C_T6P, [readings[0]], times=(0.0, 4.0), weight_mode=G.WEIGHT_MODE_OLD)
                    f_timed_1 = G.Findings(C_T6P, [readings[1]], times=(0.0, 4.0), weight_mode=G.WEIGHT_MODE_OLD)
                    w0 = float(f.weights[0])
                    w1 = float(f.weights[1])
                    w_u = float(f.weights[2])

                    for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
                        each, total, grad, rows = f.read(ys, prs, curv_mode, slopes=True)
                        e_t0, _, g_t0, r_t0 = f_timed_0.read(ys, prs, curv_mode, slopes=True)
                        e_t1, _, g_t1, r_t1 = f_timed_1.read(ys, prs, curv_mode, slopes=True)

                        self.assertAlmostEqual(float(each[0]), float(e_t0[0]), places=15)
                        self.assertAlmostEqual(float(each[1]), float(e_t1[0]), places=15)
                        self.assertAlmostEqual(float(each[2]), want_ell_unk, places=14)

                        want_total = w0 * float(e_t0[0]) + w1 * float(e_t1[0]) + w_u * want_ell_unk
                        self.assertAlmostEqual(float(total), want_total, places=14)

                        want_grad0 = w0 * g_t0[0] + (w_u * omega0 * d0) * slope0
                        want_grad1 = w1 * g_t1[1] + (w_u * omega1 * d1) * slope1
                        np.testing.assert_allclose(grad[0], want_grad0, rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(grad[1], want_grad1, rtol=0.0, atol=1e-14)

                        # Curvature rows at t = 0.0 and t = 4.0 carry sqrt(w_m * omega_k) * R_{m,k}^base
                        self.assertEqual(len(rows[0]), 2)  # reading 0 (timed at 0.0) + reading 2 (unknown @ 0.0)
                        self.assertEqual(len(rows[1]), 2)  # reading 1 (timed at 4.0) + reading 2 (unknown @ 4.0)
                        np.testing.assert_allclose(rows[0][0], math.sqrt(w0) * r_t0[0][0], rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(rows[1][0], math.sqrt(w1) * r_t1[1][0], rtol=0.0, atol=1e-14)

                        want_row_u0 = math.sqrt(w_u * omega0) * G.information_row(o_unk, pred0, rd_obj, slope0, curv_mode)
                        want_row_u1 = math.sqrt(w_u * omega1) * G.information_row(o_unk, pred1, rd_obj, slope1, curv_mode)
                        np.testing.assert_allclose(rows[0][1], want_row_u0, rtol=0.0, atol=1e-14)
                        np.testing.assert_allclose(rows[1][1], want_row_u1, rtol=0.0, atol=1e-14)

                    # Central finite-difference check of Findings.value(ys, prs) against grad[0] and grad[1]
                    _, _, grad_ef, _ = f.read(ys, prs, G.CURVATURE_EXPECTED_FISHER, slopes=True)
                    eps = 1.0e-6
                    for slot_k in (0, 1):
                        for cell_j in range(C_T6P.n):
                            if not prs[slot_k, cell_j]:
                                continue
                            ys_plus = ys.copy()
                            ys_minus = ys.copy()
                            ys_plus[slot_k, cell_j] += eps
                            ys_minus[slot_k, cell_j] -= eps
                            fd_slope = (f.value(ys_plus, prs) - f.value(ys_minus, prs)) / (2.0 * eps)
                            np.testing.assert_allclose(float(grad_ef[slot_k, cell_j]), fd_slope, rtol=1e-6, atol=1e-7)

                    # Layer-1 residual r_m = ell_m^max - ln((p_1 + p_2) / 2)
                    r_vec = L1.residuals(f, (ys, prs))
                    want_emax = L1.ell_max(o_unk, rd_obj, config=cfg, mu0=f.mu0[2])
                    self.assertAlmostEqual(float(r_vec[2]), want_emax - want_ell_unk, places=14)

    def test_axis_gn_h_fisher_h_pos_and_g_ax_with_unknown_time_finding_by_hand(self):
        extra_obs = (
            "  - {observation_id: obs_tx, name_ja: 学生X, name_en: T_X, kind: continuous, reads: d.x, unit: u,\n"
            "     noise: {family: student_t, df: 4.0, on: linear, scale: 0.6}}\n"
        )
        dm, obs = build_linear_model(rates=True, extra_obs=extra_obs, cfg_overrides={"surprise_eps": 0.0})
        cfg = dm.model.config
        base = SB.pre_base(
            dm.model,
            cfg,
            SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0, 4.0]),
        )
        readings = [
            (obs["obs_x"], 0.0, 0.3, None),
            (obs["obs_y"], 4.0, 1.4, None),
            (obs["obs_tx"], None, 1.1, None),  # student_t unknown-time finding averaged over T = (0.0, 4.0)
        ]
        findings = SA.make_findings(base, readings, config=cfg)
        self.assertEqual(findings.T, (0.0, 4.0))

        ctx = SA._build_context(base, dm, cfg, (), findings)
        z_pt = np.array([0.35, -0.25], dtype=float)
        captured_sens: list[integrate_sens.SensResult] = []
        real_run = integrate_sens.run

        def spy_run(*args, **kwargs):
            out = real_run(*args, **kwargs)
            if kwargs.get("sens"):
                captured_sens.append(out)
            return out

        with mock.patch.object(integrate_sens, "run", side_effect=spy_run):
            ev = SA._eval_point(ctx, (0, 1), z_pt, want_sens=True)
        self.assertTrue(ev.ok)
        self.assertEqual(len(captured_sens), 1)
        walk_res = captured_sens[0]
        np.testing.assert_array_equal(walk_res.t, np.array([0.0, 4.0]))
        S_t0 = walk_res.S[0, :, :2].copy()
        S_t4 = walk_res.S[1, :, :2].copy()

        # Central finite-difference check of F(z) -> g_ax(z)
        h = 1.0e-6
        fd_g = np.zeros(2, dtype=float)
        for j in range(2):
            dz = np.zeros(2, dtype=float)
            dz[j] = h
            f_hi = SA._eval_point(ctx, (0, 1), z_pt + dz, want_sens=False).F
            f_lo = SA._eval_point(ctx, (0, 1), z_pt - dz, want_sens=False).F
            fd_g[j] = (f_hi - f_lo) / (2.0 * h)
        np.testing.assert_allclose(ev.g_ax, fd_g, rtol=1e-5, atol=1e-6)

        # Hand-assemble F(z), g_ax, H_Fisher, and H_pos directly from this walk's own S_ax(0.0) and S_ax(4.0)
        # and each finding's per-timepoint weight / responsibility omega_k:
        pt0 = ev.trajectory.point(0.0)
        pt4 = ev.trajectory.point(4.0)
        y0_tr = np.where(pt0.present, pt0.y, 0.0)
        y4_tr = np.where(pt4.present, pt4.y, 0.0)
        st0 = lk.State(base.c, y0_tr, pt0.present, G.input_vector(base.c, findings.inputs_at(0.0)), slopes=True, t=0.0)
        st4 = lk.State(base.c, y4_tr, pt4.present, G.input_vector(base.c, findings.inputs_at(4.0)), slopes=True, t=4.0)

        w0, w1, w_u = (float(findings.weights[i]) for i in range(3))
        o_x, o_y, o_u = obs["obs_x"], obs["obs_y"], obs["obs_tx"]
        rd_x = lk.reading(o_x, 0.3, None)
        rd_y = lk.reading(o_y, 1.4, None)
        rd_u = lk.reading(o_u, 1.1, None)

        pred_x0 = lk.predict(o_x, st0)
        pred_y4 = lk.predict(o_y, st4)
        pred_u0 = lk.predict(o_u, st0)
        pred_u4 = lk.predict(o_u, st4)
        ll_x0, d_x0 = lk.loglik(o_x, pred_x0, rd_x)
        ll_y4, d_y4 = lk.loglik(o_y, pred_y4, rd_y)
        ll_u0, d_u0 = lk.loglik(o_u, pred_u0, rd_u)
        ll_u4, d_u4 = lk.loglik(o_u, pred_u4, rd_u)
        sl_x0 = np.asarray(pred_x0.slope, dtype=float)
        sl_y4 = np.asarray(pred_y4.slope, dtype=float)
        sl_u0 = np.asarray(pred_u0.slope, dtype=float)
        sl_u4 = np.asarray(pred_u4.slope, dtype=float)

        p_u0, p_u4 = math.exp(ll_u0), math.exp(ll_u4)
        ell_u = math.log(0.5 * (p_u0 + p_u4))
        omega0 = p_u0 / (p_u0 + p_u4)
        omega4 = p_u4 / (p_u0 + p_u4)

        want_F = w0 * ll_x0 + w1 * ll_y4 + w_u * ell_u - 0.5 * float(z_pt @ z_pt)
        g_obs_0 = (w0 * d_x0) * sl_x0 + (w_u * omega0 * d_u0) * sl_u0
        g_obs_4 = (w1 * d_y4) * sl_y4 + (w_u * omega4 * d_u4) * sl_u4
        want_g_ax = S_t0.T @ g_obs_0 + S_t4.T @ g_obs_4 - z_pt

        R0_ef = np.vstack([
            math.sqrt(w0) * G.information_row(o_x, pred_x0, rd_x, sl_x0, G.CURVATURE_EXPECTED_FISHER),
            math.sqrt(w_u * omega0) * G.information_row(o_u, pred_u0, rd_u, sl_u0, G.CURVATURE_EXPECTED_FISHER),
        ])
        R4_ef = np.vstack([
            math.sqrt(w1) * G.information_row(o_y, pred_y4, rd_y, sl_y4, G.CURVATURE_EXPECTED_FISHER),
            math.sqrt(w_u * omega4) * G.information_row(o_u, pred_u4, rd_u, sl_u4, G.CURVATURE_EXPECTED_FISHER),
        ])
        R0_po = np.vstack([
            math.sqrt(w0) * G.information_row(o_x, pred_x0, rd_x, sl_x0, G.CURVATURE_POSITIVE_OBSERVED),
            math.sqrt(w_u * omega0) * G.information_row(o_u, pred_u0, rd_u, sl_u0, G.CURVATURE_POSITIVE_OBSERVED),
        ])
        R4_po = np.vstack([
            math.sqrt(w1) * G.information_row(o_y, pred_y4, rd_y, sl_y4, G.CURVATURE_POSITIVE_OBSERVED),
            math.sqrt(w_u * omega4) * G.information_row(o_u, pred_u4, rd_u, sl_u4, G.CURVATURE_POSITIVE_OBSERVED),
        ])
        want_H_ef = np.eye(2) + (R0_ef @ S_t0).T @ (R0_ef @ S_t0) + (R4_ef @ S_t4).T @ (R4_ef @ S_t4)
        want_H_po = np.eye(2) + (R0_po @ S_t0).T @ (R0_po @ S_t0) + (R4_po @ S_t4).T @ (R4_po @ S_t4)
        want_H_ef = 0.5 * (want_H_ef + want_H_ef.T)
        want_H_po = 0.5 * (want_H_po + want_H_po.T)

        np.testing.assert_allclose(ev.F, want_F, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(ev.g_ax, want_g_ax, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(ev.H_fisher, want_H_ef, rtol=1e-12, atol=1e-12)
        np.testing.assert_allclose(ev.H_pos, want_H_po, rtol=1e-12, atol=1e-12)
        self.assertFalse(np.allclose(ev.H_fisher, ev.H_pos, atol=1e-4))
        self.assertTrue(np.all(np.linalg.eigvalsh(ev.H_fisher) >= 1.0 - 1e-12))
        self.assertTrue(np.all(np.linalg.eigvalsh(ev.H_pos) >= 1.0 - 1e-12))


class TestZeroTimedFindingsAndSeriesWeights(unittest.TestCase):
    """一条带时刻所见都没有的病例（T = {t0} = (0.0,)）与串内含时刻不明所见的证据权手算。"""

    def test_zero_timed_findings_degenerates_to_t0_across_all_new_path_stages(self):
        dm, obs = build_toy_system(
            rates=True,
            cfg_overrides={
                "coarse_u_points": 3,
                "coarse_xi_points": 2,
                "coarse_fallback_u_points": 3,
                "coarse_fallback_xi_points": 2,
                "refine_single_cells": 1,
                "refine_sub_u": 2,
                "refine_sub_xi": 1,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 1,
            },
        )
        cfg = dm.model.config
        readings_unk_only = [
            (obs["obs_x"], None, 1.4, None),
            (obs["obs_y"], None, 0.7, None),
        ]
        readings_at_t0 = [
            (obs["obs_x"], 0.0, 1.4, None),
            (obs["obs_y"], 0.0, 0.7, None),
        ]

        base_unk = SB.pre_base(dm.model, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], []))
        base_t0 = SB.pre_base(dm.model, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        self.assertEqual(base_unk.t_obs_max, 0.0)
        self.assertEqual(base_t0.t_obs_max, 0.0)

        f_unk = SA.make_findings(base_unk, readings_unk_only, config=cfg)
        f_t0 = SA.make_findings(base_t0, readings_at_t0, config=cfg)
        self.assertEqual(f_unk.T, (0.0,))
        self.assertEqual(f_unk.times, (0.0,))

        pt0 = base_unk.p_h0(0.0)
        ys = np.array([np.where(pt0.present, pt0.y, 0.0)])
        prs = np.array([pt0.present])
        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            e_u, tot_u, g_u, r_u = f_unk.read(ys, prs, curv_mode, slopes=True)
            e_0, tot_0, g_0, r_0 = f_t0.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(e_u, e_0))
            self.assertEqual(tot_u, tot_0)
            self.assertTrue(np.array_equal(g_u, g_0))
            for ra, rb in zip(r_u[0], r_0[0]):
                self.assertTrue(np.array_equal(ra, rb))

        # Layer 1, H0 marginalization, coarse sweep, and single-disease quadrature
        traj_h0_unk = SA._h0_reference_trajectory(base_unk, f_unk)
        traj_h0_t0 = SA._h0_reference_trajectory(base_t0, f_t0)
        l1_unk = L1.analyze_layer1(dm.model, f_unk, traj_h0_unk, cfg)
        l1_t0 = L1.analyze_layer1(dm.model, f_t0, traj_h0_t0, cfg)
        self.assertTrue(np.array_equal(l1_unk.r, l1_t0.r))
        self.assertEqual(l1_unk.sums, l1_t0.sums)
        self.assertEqual([it["t_h"] for it in l1_unk.to_dict()["findings"]], [None, None])

        h0_unk = SA.marginalize_h0(base_unk, dm, cfg, f_unk)
        h0_t0 = SA.marginalize_h0(base_t0, dm, cfg, f_t0)
        self.assertEqual(h0_unk.ln_z_nl, h0_t0.ln_z_nl)
        self.assertTrue(np.array_equal(h0_unk.z_star, h0_t0.z_star))
        self.assertTrue(np.array_equal(h0_unk.H_ax, h0_t0.H_ax))

        # Coarse sweep on 0 timed findings: M_sweep,timed is empty -> fallback mode with T_coarse = (0.0,), delta_post = 0.0
        cs_unk = SW.coarse_observations(readings_unk_only, base_unk.plan)
        self.assertEqual(cs_unk.m_sweep_indices, ())
        self.assertEqual(cs_unk.m_coarse_indices, (0, 1))
        self.assertFalse(cs_unk.sweep_nonempty)
        self.assertEqual(cs_unk.times, (0.0,))
        self.assertEqual(cs_unk.delta_post, 0.0)
        sw_unk = SW.sweep(dm, base_unk, readings_unk_only, cfg)
        self.assertEqual(sw_unk.diseases["lin_d"].mode, SW.MODE_FALLBACK)
        self.assertTrue(math.isfinite(sw_unk.diseases["lin_d"].l1))
        ev_fb_u = SW.eval_fallback_node(dm, base_unk, "lin_d", 0.0, 0.0, cs_unk, cfg)
        ev_fb_0 = SW.eval_fallback_node(dm, base_t0, "lin_d", 0.0, 0.0, readings_at_t0, cfg)
        self.assertEqual(ev_fb_u.ell, ev_fb_0.ell)

        sr_unk = SS.evaluate_single(dm, base_unk, sw_unk.diseases["lin_d"], f_unk, sw_unk.m_coarse, cfg)
        self.assertTrue(math.isfinite(sr_unk.evidence))

        # End-to-end CLI s12 on a case file where EVERY finding has unknown time (and triggers high-residual audit item)
        with tempfile.TemporaryDirectory() as tmp:
            root = toy_root(tmp)
            case_payload = {
                "t0_text": "来院時",
                "age_years": 64,
                "age_source": "64歳",
                "findings": [
                    {
                        "observation_id": "crea",
                        "time": {"unknown": True, "text": "前医"},
                        "value": 300.0,
                        "unit": "mg/dL",
                        "source": "前医 Cr 300",
                    },
                    {
                        "observation_id": "crea",
                        "time": {"unknown": True, "text": "時期不明"},
                        "value": 95.0,
                        "unit": "mg/dL",
                        "source": "Cr 95",
                    },
                ],
                "background": [{"name": "bg.sex_female", "present": False, "source": "男"}],
                "treatments": [],
                "unmatched": [],
            }
            cpath = Path(tmp) / "all_unk.json"
            cpath.write_text(json.dumps(case_payload, ensure_ascii=False), encoding="utf-8")
            out_dir = Path(tmp) / "out_all_unk"
            rc = ask.main([str(cpath), str(root), "--out", str(out_dir), "--search", "s12"])
            res = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))

        self.assertNotIn("crash", res, res.get("traceback"))
        self.assertEqual(rc, s12.EXIT_NOT_BUILT)
        s = res["s12"]
        self.assertEqual(s["pre_base"]["t_obs_max_h"], 0.0)
        self.assertEqual(s["coarse_sweep"]["m_coarse_times_h"], [0.0])
        self.assertFalse(s["coarse_sweep"]["sweep_nonempty"])
        self.assertEqual([it["t_h"] for it in s["coarse_sweep"]["m_coarse_findings"]], [None, None])
        self.assertEqual([it["t_h"] for it in s["layer1"]["findings"]], [None, None])
        high_res = s["audit"]["item3_best_trajectory_residuals"]["high_residuals"]
        self.assertGreaterEqual(len(high_res), 1)
        self.assertIsNone(high_res[0]["t_h"])
        self.assertAlmostEqual(sum(p for _, p in s["posterior"]["ranked"]), 1.0, places=12)

    def test_series_weights_with_unknown_time_readings_by_hand(self):
        o_a = OB_T6P["n_lin"]
        o_b = OB_T6P["t_log"]

        # 1) n = 2 (1 timed + 1 unknown) AND n = 2 (both unknown): R_01 = rho_inf regardless of timed t or tau_h
        for rho, tau, t1 in ((0.5, 72.0, 0.0), (0.35, 18.0, -24.0), (0.0, 12.0, 6.0)):
            want_neff_2 = 2.0 / (1.0 + rho + G.SERIES_RIDGE)
            want_w_2 = 1.0 / (1.0 + rho + G.SERIES_RIDGE)
            cfg = _cfg_with(series_corr_floor=rho, series_corr_tau_h=tau)

            f_one_unk = G.Findings(
                C_T6P,
                [(o_a, t1, 1.2, None), (o_a, None, 1.8, None)],
                weight_mode=G.WEIGHT_MODE_S12,
                config=cfg,
                at_t0=_state_for_t6p(1.5, 0.8),
            )
            f_two_unk = G.Findings(
                C_T6P,
                [(o_a, None, 1.2, None), (o_a, None, 1.8, None)],
                weight_mode=G.WEIGHT_MODE_S12,
                config=cfg,
                at_t0=_state_for_t6p(1.5, 0.8),
            )
            for f_chk in (f_one_unk, f_two_unk):
                self.assertAlmostEqual(f_chk.series[o_a.id]["n_eff"], want_neff_2, places=14)
                self.assertAlmostEqual(f_chk.series[o_a.id]["weight"], want_w_2, places=14)
                np.testing.assert_allclose(f_chk.weights, np.array([want_w_2, want_w_2]), rtol=0.0, atol=1e-15)

        # 2) n = 3 (2 timed at -12.0 h, +24.0 h + 1 unknown): R_01 = rho + (1 - rho) exp(-36/tau), R_02 = R_12 = rho
        rho3, tau3 = 0.4, 36.0
        d = 1.0 + G.SERIES_RIDGE
        a = rho3 + (1.0 - rho3) * math.exp(-36.0 / tau3)
        b = rho3
        c = rho3
        det_m = d * d * d + 2.0 * a * b * c - d * (a * a + b * b + c * c)
        c00 = d * d - c * c
        c11 = d * d - b * b
        c22 = d * d - a * a
        c01 = -(a * d - b * c)
        c02 = a * c - b * d
        c12 = -(c * d - a * b)
        want_neff_3 = (c00 + c11 + c22 + 2.0 * (c01 + c02 + c12)) / det_m
        want_w_3 = want_neff_3 / 3.0

        f3 = G.Findings(
            C_T6P,
            [
                (o_a, -12.0, 1.0, None),
                (o_b, 0.0, 1.5, None),
                (o_a, None, 1.4, None),
                (o_a, 24.0, 1.9, None),
            ],
            weight_mode=G.WEIGHT_MODE_S12,
            config=_cfg_with(series_corr_floor=rho3, series_corr_tau_h=tau3),
            at_t0=_state_for_t6p(1.5, 0.8),
        )
        self.assertEqual(f3.series[o_a.id]["n"], 3)
        self.assertAlmostEqual(f3.series[o_a.id]["n_eff"], want_neff_3, places=14)
        self.assertAlmostEqual(f3.series[o_a.id]["weight"], want_w_3, places=14)
        np.testing.assert_allclose(f3.weights, np.array([want_w_3, 1.0, want_w_3, want_w_3]), rtol=0.0, atol=1e-14)

        # 3) n = 3 (1 timed + 2 unknown): all off-diagonals are rho -> closed form 3 / (1 + 2 * rho + 1e-9)
        want_neff_3u = 3.0 / (1.0 + 2.0 * rho3 + G.SERIES_RIDGE)
        w3u, s3u = G.compute_series_weights([("x", 5.0), ("x", None), ("x", None)], rho_inf=rho3, tau_h=tau3)
        self.assertAlmostEqual(s3u["x"]["n_eff"], want_neff_3u, places=14)
        np.testing.assert_allclose(w3u, np.full(3, want_neff_3u / 3.0), rtol=0.0, atol=1e-15)


class TestCoarseSweepAndLOOTimestampInvariance(unittest.TestCase):
    """一级粗扫 M_coarse / T_coarse / Delta_post / 平移存点，以及留一法与 subset 下 T 保持不变。"""

    def test_coarse_sweep_merges_unknown_into_m_coarse_and_uses_t_coarse_for_delta_post_and_slices(self):
        extra_obs = (
            "  - {observation_id: obs_delay, name_ja: 遅X, name_en: DelayX, kind: continuous, reads: d.x, unit: u,\n"
            "     delay_h: 2.0, noise: {family: normal, on: linear, scale: 0.5}}\n"
        )
        dm, obs = build_toy_system(
            rates=True,
            with_tx=True,
            extra_obs=extra_obs,
            cfg_overrides={
                "coarse_u_points": 3,
                "coarse_xi_points": 2,
                "coarse_fallback_u_points": 3,
                "coarse_fallback_xi_points": 2,
            },
        )
        cfg = dm.model.config
        # Treatment starts at t_tx_first = 2.0 h (clean pre-t0 window -> translation mode when M_sweep,timed is non-empty)
        tx = [{"treatment_id": "drug_a", "start_h": 2.0, "stop_h": 24.0}]
        readings = [
            (obs["obs_x"], -6.0, 0.4, None),       # idx 0: timed state time -6.0 <= 2.0 (in M_sweep)
            (obs["obs_y"], None, 1.2, None),       # idx 1: unknown time (merged into M_coarse)
            (obs["obs_delay"], 3.0, 0.6, None),    # idx 2: timed state time 3.0 - 2.0 = 1.0 <= 2.0 (in M_sweep)
            (obs["obs_x"], 12.0, 0.9, None),       # idx 3: timed state time 12.0 > 2.0 (excluded from M_coarse!)
            (obs["obs_delay"], None, 0.8, None),   # idx 4: unknown time with delay_h=2.0 (state time stays None, merged!)
        ]
        base = SB.pre_base(
            dm.model,
            cfg,
            SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, tx, [-6.0, 3.0, 12.0]),
        )
        cs = SW.coarse_observations(readings, base.plan)
        self.assertEqual(cs.t_tx_first, 2.0)
        self.assertTrue(cs.sweep_nonempty)
        self.assertEqual(cs.m_sweep_indices, (0, 2))
        self.assertEqual(cs.m_coarse_indices, (0, 1, 2, 4))
        self.assertEqual(cs.times, (-6.0, 1.0))  # T_coarse excludes post-tx 12.0!
        self.assertEqual(cs.delta_post, 1.0)     # Delta_post from T_coarse, NOT 12.0!

        sw = SW.sweep(dm, base, readings, cfg)
        ds = sw.diseases["lin_d"]
        self.assertEqual(ds.mode, SW.MODE_TRANSLATION)
        # In M_coarse, obs_x appears once (w = 1.0) and obs_delay appears twice (1 timed + 1 unknown -> w < 1.0),
        # whereas in M_all, obs_x appears twice (-6.0 and 12.0 -> w < 1.0):
        self.assertEqual(sw.coarse_series["obs_x"]["n"], 1)
        self.assertEqual(sw.coarse_series["obs_x"]["weight"], 1.0)
        self.assertEqual(sw.coarse_series["obs_delay"]["n"], 2)
        self.assertLess(sw.coarse_series["obs_delay"]["weight"], 1.0)

        # Translation trajectory s_stop and stored slice times use T_coarse = (-6.0, 1.0) only (never 12.0)
        for tr in ds.trajectories:
            self.assertAlmostEqual(tr.s_stop, ds.bounds.tau_sweep + 1.0, places=13)
            for a in range(ds.n_u):
                tau_a = float(ds.tau_nodes[a])
                for tm in (-6.0, 1.0):
                    if tm > -tau_a:
                        pt = tr.point_at(tau_a + tm, tm)
                        self.assertEqual(len(pt.y), base.c.n)
                with self.assertRaises(ValueError):
                    tr.point_at(tau_a + 12.0, 12.0)

        # When all timed findings are strictly > t_tx_first (plus unknown-time finding): M_sweep empty -> fallback on M_all
        post_plus_unk = [
            (obs["obs_x"], 12.0, 0.9, None),
            (obs["obs_y"], None, 1.2, None),
        ]
        cs_fb = SW.coarse_observations(post_plus_unk, base.plan)
        self.assertFalse(cs_fb.sweep_nonempty)
        self.assertEqual(cs_fb.m_sweep_indices, ())
        self.assertEqual(cs_fb.m_coarse_indices, (0, 1))
        self.assertEqual(cs_fb.times, (12.0,))
        self.assertEqual(cs_fb.delta_post, 12.0)

    def test_subset_and_loo_keep_T_invariant_even_when_dropping_timed_findings(self):
        dm, obs = build_toy_system(
            rates=True,
            with_tx=True,
            cfg_overrides={
                "coarse_u_points": 3,
                "coarse_xi_points": 2,
                "coarse_fallback_u_points": 3,
                "coarse_fallback_xi_points": 2,
                "refine_single_cells": 1,
                "refine_sub_u": 2,
                "refine_sub_xi": 1,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 1,
                "refine_plateau_gap_nats": 10.0,
                "refine_plateau_max_extra_cells": 2,
            },
        )
        cfg = dm.model.config
        tx = [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 12.0}]
        readings_all = [
            (obs["obs_x"], -4.0, 0.3, None),  # idx 0: pre-tx timed (-4.0)
            (obs["obs_y"], 6.0, 1.6, None),   # idx 1: post-tx timed (6.0 > t_tx_first = 0.0)
            (obs["obs_x"], None, 1.5, None),  # idx 2: unknown time
        ]
        base = SB.pre_base(
            dm.model,
            cfg,
            SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, tx, [-4.0, 6.0]),
        )
        f_all = SA.make_findings(base, readings_all, config=cfg)
        self.assertEqual(f_all.T, (-4.0, 6.0))
        self.assertLess(f_all.series["obs_x"]["weight"], 1.0)

        # 1) Drop idx 0 (-4.0 timed): T stays (-4.0, 6.0) while obs_x series weight recomputes to 1.0!
        f_drop_pre = f_all.subset([1, 2])
        self.assertEqual(f_drop_pre.T, (-4.0, 6.0))
        self.assertEqual(f_drop_pre.times, (-4.0, 6.0))
        self.assertEqual(f_drop_pre.series["obs_x"], {"n": 1, "n_eff": 1.0, "weight": 1.0})

        # Compare against fresh Findings([readings[1], readings[2]]) whose T would shrink to (6.0,): scores MUST differ!
        f_fresh_shrunk = SA.make_findings(base, [readings_all[1], readings_all[2]], config=cfg)
        self.assertEqual(f_fresh_shrunk.T, (6.0,))
        h0_loo_pre = SA.marginalize_h0(base, dm, cfg, f_drop_pre)
        h0_shrunk = SA.marginalize_h0(base, dm, cfg, f_fresh_shrunk)
        self.assertNotAlmostEqual(h0_loo_pre.ln_z_nl, h0_shrunk.ln_z_nl, places=4)

        # Fresh Findings with explicit T=(-4.0, 6.0) matches f_drop_pre bit-for-bit!
        f_explicit_T = SA.make_findings(base, [readings_all[1], readings_all[2]], config=cfg, T=(-4.0, 6.0))
        h0_explicit_T = SA.marginalize_h0(base, dm, cfg, f_explicit_T)
        self.assertEqual(h0_loo_pre.ln_z_nl, h0_explicit_T.ln_z_nl)

        # 2) Chain subset again to drop idx 1 (6.0 timed) as well, leaving ONLY the unknown-time finding:
        #    T STILL stays (-4.0, 6.0) (does NOT collapse to (0.0,)!)
        f_only_unk = f_drop_pre.subset([1])
        self.assertEqual(f_only_unk.T, (-4.0, 6.0))
        self.assertEqual(len(f_only_unk.items), 1)
        h0_only_unk = SA.marginalize_h0(base, dm, cfg, f_only_unk)
        self.assertTrue(math.isfinite(h0_only_unk.ln_z_nl))

        # 3) Drop idx 1 (the post-tx timed finding at 6.0): remaining readings multiset [idx 0, idx 2] equals M_coarse,
        #    yet f_drop_post.T is still (-4.0, 6.0) != T_coarse = (-4.0,)!
        #    evaluate_single must detect T != T_coarse (coarse_equals_all == False) and evaluate cleanly on (-4.0, 6.0).
        sw = SW.sweep(dm, base, readings_all, cfg)
        self.assertEqual(sw.m_coarse.m_coarse_indices, (0, 2))
        self.assertEqual(sw.m_coarse.times, (-4.0,))
        f_drop_post = f_all.subset([0, 2])
        self.assertEqual(f_drop_post.T, (-4.0, 6.0))
        sr_loo_post = SS.evaluate_single(dm, base, sw.diseases["lin_d"], f_drop_post, sw.m_coarse, cfg)
        self.assertFalse(sr_loo_post.counts["coarse_equals_all"])
        self.assertTrue(math.isfinite(sr_loo_post.evidence))


class TestTimedOnlyBitForBitIdentity(unittest.TestCase):
    """没有时刻不明所见的病例，新路与旧路数值改前改后逐位一致。"""

    def test_timed_only_findings_match_pure_timed_formulas_bit_for_bit(self):
        y0, pr0 = _state_for_t6p(1.7, 0.9, -0.15)
        y1, pr1 = _state_for_t6p(2.2, 0.4, 0.3)
        ys = np.stack([y0, y1], axis=0)
        prs = np.stack([pr0, pr1], axis=0)
        cfg = _cfg_with(series_corr_floor=0.5, series_corr_tau_h=72.0, surprise_eps=0.0)

        distinct_readings = [
            (OB_T6P["n_lin"], 0.0, 2.1, None),
            (OB_T6P["t_lin"], 4.0, 1.9, None),
            (OB_T6P["bin"], 0.0, "有", None),
            (OB_T6P["ord"], 4.0, "1+", None),
        ]
        f_old = G.Findings(C_T6P, distinct_readings, weight_mode=G.WEIGHT_MODE_OLD)
        f_s12 = G.Findings(C_T6P, distinct_readings, weight_mode=G.WEIGHT_MODE_S12, config=cfg, at_t0=(y0, pr0))
        self.assertFalse(f_s12._has_unknown)
        self.assertEqual(f_s12.T, (0.0, 4.0))
        self.assertEqual(f_s12.times, f_old.times)

        for curv_mode in (G.CURVATURE_EXPECTED_FISHER, G.CURVATURE_POSITIVE_OBSERVED):
            e_old, tot_old, g_old, r_old = f_old.read(ys, prs, curv_mode, slopes=True)
            e_s12, tot_s12, g_s12, r_s12 = f_s12.read(ys, prs, curv_mode, slopes=True)
            self.assertTrue(np.array_equal(e_s12, e_old))
            self.assertEqual(tot_s12, tot_old)
            self.assertTrue(np.array_equal(g_s12, g_old))
            for rk_s12, rk_old in zip(r_s12, r_old):
                for ra, rb in zip(rk_s12, rk_old):
                    self.assertTrue(np.array_equal(ra, rb))


if __name__ == "__main__":
    unittest.main()
