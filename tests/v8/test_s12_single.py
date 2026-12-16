"""12.2 第 3 条 (lines 964-972): single-disease 2D fixed-budget graded partition quadrature (s12_single),
covering Step A chronic right-tail fallback extension (line 965), Step B level-2 / level-3 subdivision and
M_coarse == M_all vs M_coarse != M_all remainder / plateau cells (lines 966-969), Step C shared active-axis
selection, upgrade set R, weighted nonlinear offset delta_bar, partition sum E(d), diagnostic E2(d), scenario C/D
failure accounting (12.2 第 5 条 lines 987-988), and LOO observation subsets (12.4 第 5 条 lines 1042-1046).

Given tables and small self-contained toy systems only; no patient is fabricated."""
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
    observe,
    s12_axis as SA,
    s12_base as SB,
    s12_single as SS,
    s12_sweep as SW,
    s12_tol,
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
                indent = ln[: len(ln) - len(stripped)]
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


def build_toy_system(
    *,
    rates: bool = False,
    cfg_overrides: dict | None = None,
    diseases: dict[str, str] | None = None,
    extra_obs: str = "",
    with_tx: bool = False,
    extra_files: dict[str, str] | None = None,
    x_mean: float = 0.0,
    y_mean: float = 1.0,
    pos_mean: float = 2.0,
    x_loadings: str = "loadings: {ax_a: 1.2, ax_b: -0.4}",
    y_loadings: str = "loadings: {ax_a: 0.3, ax_b: 0.9}",
    pos_loadings: str = "loadings: {ax_a: 0.5}",
    hit_var: str = "d.y",
    hit_median_h: float = 4.0,
    hit_add_y: float = 0.25,
):
    """Small 3-cell, 2-axis system with linear / nonlinear observations and configurable toy diseases."""
    m = Model()
    m.cells.append("  - {name: d.x, name_ja: X, name_en: X, unit: u, scale: signed, category: balance}\n")
    m.cells.append("  - {name: d.y, name_ja: Y, name_en: Y, unit: u, scale: signed, category: balance}\n")
    m.cells.append("  - {name: d.pos, name_ja: P, name_en: P, unit: u, scale: linear, category: concentration}\n")
    x_ld = f", {x_loadings}" if x_loadings else ""
    y_ld = f", {y_loadings}" if y_loadings else ""
    p_ld = f", {pos_loadings}" if pos_loadings else ""
    m.pops.append(f"    - {{name: d.x, mean: {x_mean!r}, sd: 0.0{x_ld}}}\n")
    m.pops.append(f"    - {{name: d.y, mean: {y_mean!r}, sd: 0.0{y_ld}}}\n")
    m.pops.append(f"    - {{name: d.pos, mean: {pos_mean!r}, sd: 0.0{p_ld}}}\n")
    m.bg(
        "background_inputs:\n"
        "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary, prior: {link: constant, probability: 0.5}}\n"
        "  - name: bg.hit\n"
        "    name_ja: 曝露\n"
        "    name_en: Hit\n"
        "    kind: recent_exposure\n"
        "    prior:\n"
        "      presence: {link: constant, probability: 0.1}\n"
        f"      hours_before_presentation: {{distribution: lognormal, median: {hit_median_h!r}, log_sd: 0.5}}\n"
        "      intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n",
        "background_mechanisms/00_in.yaml",
    )
    m.bg(
        f"variables_written: [{hit_var}]\n"
        "events:\n"
        "  - trigger: bg.hit\n"
        "    actions:\n"
        f"      - {{var: {hit_var}, op: add, value: {hit_add_y!r}, scale_with_intensity: none}}\n",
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
    if extra_files:
        for rel, txt in extra_files.items():
            m.files[rel] = txt
    obs_yaml = (
        "module_id: obs_toy\n"
        "observations:\n"
        "  - {observation_id: obs_x, name_ja: 観X, name_en: ObsX, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.5}}\n"
        "  - {observation_id: obs_x1, name_ja: 観X1, name_en: ObsX1, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 1.0}}\n"
        "  - {observation_id: obs_y, name_ja: 観Y, name_en: ObsY, kind: continuous, reads: d.y, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.8}}\n"
        "  - {observation_id: obs_y07, name_ja: 観Y7, name_en: ObsY7, kind: continuous, reads: d.y, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.7}}\n"
        "  - {observation_id: obs_pos, name_ja: 観P, name_en: ObsP, kind: continuous, reads: d.pos, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 0.8}}\n"
        "  - {observation_id: obs_weak, name_ja: 弱, name_en: Weak, kind: continuous, reads: d.x, unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 20.0}}\n"
        "  - {observation_id: obs_exp_x, name_ja: 指数X, name_en: ExpX, kind: continuous, expr: \"exp(d.x)\", unit: u,\n"
        "     noise: {family: normal, on: linear, scale: 1.0}}\n"
        + extra_obs
    )
    m.files["observations/obs.yaml"] = obs_yaml
    default_diseases = {
        "lin_d": (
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
        ),
    }
    for did, body in (diseases if diseases is not None else default_diseases).items():
        m.files[f"diseases/{did}.yaml"] = body
    return load_dm(m, cfg_overrides=cfg_overrides)


def ode_scalar_tol(cfg, expected: float) -> float:
    """Scalar tolerance rtol * |expected| + atol read directly from inference_config (s12_tol zero-reference caliber)."""
    rtol = float(cfg.inference["ode_rtol_acute"])
    atol = float(cfg.inference["ode_atol_zero"])
    return rtol * abs(float(expected)) + atol


def make_synthetic_l1_cells(
    u_lo: float,
    u_hi: float,
    xi_half: float,
    n_u: int,
    n_xi: int,
    ell_mat: np.ndarray,
    *,
    start_gen: int = 0,
    a_offset: int = 0,
    is_tail: bool = False,
) -> list[SS.Level1Cell]:
    u_edges = SS.grid_edges(u_lo, u_hi, n_u)
    xi_edges = SS.grid_edges(-xi_half, xi_half, n_xi)
    u_nodes, h_u = SW.midpoint_grid(u_lo, u_hi, n_u)
    xi_nodes, h_xi = SW.midpoint_grid(-xi_half, xi_half, n_xi)
    area = h_u * h_xi
    out: list[SS.Level1Cell] = []
    gen = start_gen
    for a in range(n_u):
        u_mid = float(u_nodes[a])
        for b in range(n_xi):
            xi_mid = float(xi_nodes[b])
            out.append(
                SS.Level1Cell(
                    gen_order=gen,
                    a=a_offset + a,
                    b=b,
                    u=u_mid,
                    xi=xi_mid,
                    u_lo=u_edges[a],
                    u_hi=u_edges[a + 1],
                    xi_lo=xi_edges[b],
                    xi_hi=xi_edges[b + 1],
                    area=area,
                    ell=float(ell_mat[a, b]),
                    is_tail=is_tail,
                )
            )
            gen += 1
    return out


class PurePartitionGeometryAndAccounting(unittest.TestCase):
    """Pure-function tests (zero ODE calls) on given ell / ln_pi0 / ln_pi_lin tables."""

    def test_disjointness_and_area_conservation_across_original_and_tail_cells(self):
        # 5x3 original grid on [-3.7, 1.3] x [-3.5, 3.5] (h_u = 1.0) plus 3x3 Step A tail grid on [1.3, 3.7] (h_u = 0.8)
        ell_orig = np.array(
            [
                [-30.0, -28.0, -math.inf],
                [-25.0, -19.0, -22.0],
                [-18.0, -14.0, -16.0],
                [-15.0, -12.0, -13.5],
                [-11.0, -9.2, -10.5],
            ],
            dtype=float,
        )
        ell_tail = np.array(
            [
                [-9.5, -8.1, -10.0],
                [-12.5, -11.8, -math.inf],
                [-20.0, -19.5, -24.0],
            ],
            dtype=float,
        )
        orig_cells = make_synthetic_l1_cells(-3.7, 1.3, 3.5, 5, 3, ell_orig, start_gen=0, a_offset=0, is_tail=False)
        tail_cells = make_synthetic_l1_cells(1.3, 3.7, 3.5, 3, 3, ell_tail, start_gen=15, a_offset=5, is_tail=True)
        self.assertNotEqual(orig_cells[0].area, tail_cells[0].area)
        all_l1 = orig_cells + tail_cells

        for coarse_eq in (True, False):
            plan_b = SS.plan_step_b_level1(
                all_l1,
                is_unlisted=False,
                coarse_equals_all=coarse_eq,
                refine_single_cells=6,
                plateau_gap_nats=8.0,
                plateau_max_extra=4,
            )
            self.assertEqual(len(plan_b.split_cells), 6)
            # Tail cell (a=5, b=1) has ell = -8.1 and area = 0.8 * 7/3 -> highest log_mass despite narrower h_u!
            self.assertTrue(plan_b.split_cells[0].is_tail)
            self.assertEqual((plan_b.split_cells[0].a, plan_b.split_cells[0].b), (5, 1))

            if coarse_eq:
                # Unrefined valid tail cells are retained in M_coarse == M_all
                self.assertGreater(sum(1 for c in plan_b.retained_cells if c.is_tail), 0)
                self.assertEqual(plan_b.plateau_cells, ())
                rem_rects = [
                    c.to_rect(SS.SRC_TAIL_RETAINED if c.is_tail else SS.SRC_COARSE_RETAINED)
                    for c in plan_b.retained_cells
                ]
                covered = list(plan_b.split_cells) + list(plan_b.retained_cells)
            else:
                self.assertEqual(plan_b.retained_cells, ())
                self.assertEqual(len(plan_b.plateau_cells), 4)
                rem_rects = [c.to_rect(SS.SRC_PLATEAU_EXTRA) for c in plan_b.plateau_cells]
                covered = list(plan_b.split_cells) + list(plan_b.plateau_cells)

            l2_rects: list[SS.CellRect] = []
            for sc in plan_b.split_cells:
                l2_rects.extend(
                    SS.subdivide_rect(sc.to_rect(SS.SRC_SUB_LEVEL2), 3, 3, next_level=SS.LEVEL_2, source=SS.SRC_SUB_LEVEL2)
                )
            self.assertEqual(len(l2_rects), 54)

            # Give synthetic ln_pi0 values so L2 index 11 wins base log-mass and is replaced by 9 L3 subcells
            l2_pi0 = [-20.0 - 0.1 * i for i in range(len(l2_rects))]
            l2_pi0[11] = -5.0
            zoom_idx = SS.pick_zoom_index([r.area for r in l2_rects], l2_pi0)
            self.assertEqual(zoom_idx, 11)
            l3_rects = SS.subdivide_rect(
                l2_rects[zoom_idx], 3, 3, next_level=SS.LEVEL_3, source=SS.SRC_ZOOM_LEVEL3
            )
            self.assertEqual(len(l3_rects), 9)

            partition = [r for k, r in enumerate(l2_rects) if k != zoom_idx] + list(l3_rects) + rem_rects
            disjoint, part_area, cov_area = SS.verify_disjoint_and_area(partition, [c.area for c in covered])
            self.assertTrue(disjoint)
            # Floating-point rounding bound (not a model parameter): subcell division + math.fsum comparison
            # bounded by cell_count * float64_eps * total_covered_area.
            area_round_bound = len(partition) * float(np.finfo(float).eps) * cov_area
            self.assertLessEqual(abs(part_area - cov_area), area_round_bound)

    def test_level3_zooms_only_one_cell_by_base_log_mass_not_ln_pi_lin_nor_raw_pi0(self):
        # 4 level-2 nodes where:
        # - node 0 has highest raw ln_pi0 (-9.5), but tiny area (0.01) -> ln(area)+ln_pi0 = -14.105
        # - node 1 has highest ln(area)+ln_pi0: area = 0.2, ln_pi0 = -10.0 -> -11.609, small delta_act = +0.1 -> lin = -9.9
        # - node 2 has lower ln(area)+ln_pi0: area = 0.2, ln_pi0 = -11.2 -> -12.809, huge delta_act = +4.0 -> lin = -7.2
        #   (so node 2 strictly wins ln(area) + ln_pi_lin = -8.809 > -11.509!)
        # - node 3 is invalid (-inf)
        areas = [0.01, 0.2, 0.2, 0.2]
        ln_pi0 = [-9.5, -10.0, -11.2, -math.inf]
        ln_pi_lin = [-9.4, -9.9, -7.2, -math.inf]

        # Confirm ln(area) + ln_pi_lin picks node 2 while ln(area) + ln_pi0 picks node 1:
        lin_winner = max(range(3), key=lambda i: math.log(areas[i]) + ln_pi_lin[i])
        self.assertEqual(lin_winner, 2)
        raw_pi0_winner = max(range(3), key=lambda i: ln_pi0[i])
        self.assertEqual(raw_pi0_winner, 0)

        got_zoom = SS.pick_zoom_index(areas, ln_pi0)
        self.assertEqual(got_zoom, 1)

        # Tie in ln(area) + ln_pi0 breaks by generation order (first index wins):
        self.assertEqual(SS.pick_zoom_index([0.2, 0.2, 0.2], [-12.0, -10.0, -10.0]), 1)
        # All -inf returns None:
        self.assertIsNone(SS.pick_zoom_index([0.2, 0.2], [-math.inf, -math.inf]))

    def test_reference_node_picks_highest_base_log_mass_and_breaks_ties_by_generation_order(self):
        areas = [0.1, 0.2, 1.0, 0.2]
        # Node 1: ln(0.2) + (-5.0)
        # Node 2: ln(1.0) + (ln(0.2) - 5.0) = 0.0 + (ln(0.2) - 5.0) (bit-for-bit tie with node 1 at different area!)
        # Node 3: ln(0.2) + (-5.0) (bit-for-bit tie with node 1 at equal area!)
        ln_pi0 = [-6.0, -5.0, math.log(0.2) - 5.0, -5.0]
        self.assertEqual(math.log(areas[1]) + ln_pi0[1], math.log(areas[2]) + ln_pi0[2])
        self.assertEqual(math.log(areas[1]) + ln_pi0[1], math.log(areas[3]) + ln_pi0[3])
        self.assertEqual(SS.pick_reference_index(areas, ln_pi0), 1)
        self.assertIsNone(SS.pick_reference_index([0.1, 0.2], [-math.inf, -math.inf]))

    def test_plateau_gap_threshold_and_cap_including_zero(self):
        # 7 valid level-1 cells + 1 invalid cell of equal area = 2.0 (8.0 * 2.0 / 8).
        # refine_single_cells = 2 takes the top 2 (-10.0, -10.2); top_log_mass is #1 overall (ln(2) - 10.0, NOT #3).
        # Place cell 4 (-17.9, gap 7.9 < 8.0) strictly inside and cell 5 (-18.1, gap 8.1 > 8.0) strictly outside.
        ells = np.array([[-10.0, -10.2, -11.0, -15.5, -17.9, -18.1, -25.0, -math.inf]], dtype=float)
        cells = make_synthetic_l1_cells(-4.0, 4.0, 1.0, 1, 8, ells)
        want_within = [c.b for c in cells[2:] if c.valid and (cells[0].log_mass - c.log_mass) <= 8.0]
        self.assertEqual(want_within, [2, 3, 4])

        p_all = SS.plan_step_b_level1(
            cells, is_unlisted=False, coarse_equals_all=False,
            refine_single_cells=2, plateau_gap_nats=8.0, plateau_max_extra=16,
        )
        self.assertEqual([c.b for c in p_all.split_cells], [0, 1])
        self.assertEqual([c.b for c in p_all.plateau_cells], want_within)
        self.assertEqual(p_all.plateau_skipped_by_gap, 2)
        self.assertEqual(p_all.plateau_skipped_by_cap, 0)

        # Cap = 2 truncates the 3 within-gap cells to [2, 3]:
        p_cap2 = SS.plan_step_b_level1(
            cells, is_unlisted=False, coarse_equals_all=False,
            refine_single_cells=2, plateau_gap_nats=8.0, plateau_max_extra=2,
        )
        self.assertEqual([c.b for c in p_cap2.plateau_cells], [2, 3])
        self.assertEqual(p_cap2.plateau_skipped_by_gap, 2)
        self.assertEqual(p_cap2.plateau_skipped_by_cap, 1)

        # Cap = 0 (refine_plateau_max_extra_cells = 0 allowed by 0.1 line 37) keeps 0 extra cells:
        p_cap0 = SS.plan_step_b_level1(
            cells, is_unlisted=False, coarse_equals_all=False,
            refine_single_cells=2, plateau_gap_nats=8.0, plateau_max_extra=0,
        )
        self.assertEqual(p_cap0.plateau_cells, ())
        self.assertEqual(p_cap0.plateau_skipped_by_gap, 2)
        self.assertEqual(p_cap0.plateau_skipped_by_cap, 3)

    def test_chronic_tail_trigger_nontrigger_and_empty_interval_pure(self):
        xi_nodes, h_xi = SW.midpoint_grid(-3.5, 3.5, 3)
        u_nodes, h_u = SW.midpoint_grid(-3.7, 1.3, 5)
        area = h_u * h_xi

        def make_pts(peak_a: int, all_inf: bool = False):
            pts = []
            for a in range(5):
                for b in range(3):
                    val = -math.inf if all_inf else (-5.0 if (a == peak_a and b == 1) else -20.0 - a - b)
                    pts.append(SW.GridPoint(a=a, b=b, u=float(u_nodes[a]), xi=float(xi_nodes[b]), area=area, ell=val))
            return tuple(pts)

        # 1) u_max > u_hi and peak at right boundary a = 4 -> triggers on [1.3, 3.7] with 3 * 3 = 9 cells
        b_open = SW.CoarseBounds(u_max=3.72, u_hi=1.3, u_lo=-3.7, tau_sweep=H, xi_half=3.5)
        tp1 = SS.plan_chronic_tail(b_open, 5, xi_nodes, h_xi, make_pts(4), 3.7, 3)
        self.assertTrue(tp1.triggered)
        self.assertFalse(tp1.empty_interval)
        self.assertEqual((tp1.u_lo, tp1.u_hi), (1.3, 3.7))
        self.assertEqual(tp1.h_u, (3.7 - 1.3) / 3)
        self.assertEqual(len(tp1.specs), 9)

        # 2) u_max > u_hi, but peak is in interior a = 2 -> does NOT trigger
        tp2 = SS.plan_chronic_tail(b_open, 5, xi_nodes, h_xi, make_pts(2), 3.7, 3)
        self.assertFalse(tp2.triggered)
        self.assertFalse(tp2.empty_interval)
        self.assertEqual(tp2.specs, ())

        # 3) Peak at right boundary a = 4, but u_max == u_hi -> does NOT trigger
        b_eq = SW.CoarseBounds(u_max=1.3, u_hi=1.3, u_lo=-3.7, tau_sweep=H, xi_half=3.5)
        tp3 = SS.plan_chronic_tail(b_eq, 5, xi_nodes, h_xi, make_pts(4), 3.7, 3)
        self.assertFalse(tp3.triggered)
        self.assertEqual(tp3.specs, ())

        # 4) All 12.1 cells failed (-inf) -> does NOT trigger
        tp4 = SS.plan_chronic_tail(b_open, 5, xi_nodes, h_xi, make_pts(4, all_inf=True), 3.7, 3)
        self.assertFalse(tp4.triggered)

        # 5) Tie between interior a = 1 and right boundary a = 4: generation order picks (1, 1) -> does NOT trigger
        tied = list(make_pts(4))
        tied[1 * 3 + 1] = SW.GridPoint(a=1, b=1, u=float(u_nodes[1]), xi=float(xi_nodes[1]), area=area, ell=-5.0)
        tp5 = SS.plan_chronic_tail(b_open, 5, xi_nodes, h_xi, tuple(tied), 3.7, 3)
        self.assertFalse(tp5.triggered)

        # 6) Triggered with empty interval: u_hi == quad_u_half_width == 3.7 < u_max = 3.89 -> triggered & empty!
        u_nodes_full, _ = SW.midpoint_grid(-3.7, 3.7, 5)
        pts_full = tuple(
            SW.GridPoint(
                a=a, b=b, u=float(u_nodes_full[a]), xi=float(xi_nodes[b]), area=area,
                ell=(-5.0 if (a == 4 and b == 1) else -20.0),
            )
            for a in range(5)
            for b in range(3)
        )
        b_cap = SW.CoarseBounds(u_max=3.89, u_hi=3.7, u_lo=-3.7, tau_sweep=100.0, xi_half=3.5)
        tp6 = SS.plan_chronic_tail(b_cap, 5, xi_nodes, h_xi, pts_full, 3.7, 3)
        self.assertTrue(tp6.triggered)
        self.assertTrue(tp6.empty_interval)
        self.assertEqual(tp6.specs, ())

    def test_unlisted_all_failed_selects_closest_to_origin_pure(self):
        # 5x3 grid on [-2.0, 3.0] x [-3.0, 3.0]: u_nodes = [-1.5, -0.5, 0.5, 1.5, 2.5], xi_nodes = [-2.0, 0.0, 2.0]
        ells = np.full((5, 3), -math.inf, dtype=float)
        cells = make_synthetic_l1_cells(-2.0, 3.0, 3.0, 5, 3, ells)

        p_unlisted = SS.plan_step_b_level1(
            cells, is_unlisted=True, coarse_equals_all=True,
            refine_single_cells=4, plateau_gap_nats=8.0, plateau_max_extra=16,
        )
        self.assertTrue(p_unlisted.unlisted_fallback)
        self.assertEqual(p_unlisted.retained_cells, ())
        # Closest 4 centers (u^2 + xi^2, broken by generation order):
        # 1) (a=1,b=1): (-0.5, 0.0) -> d^2 = 0.25 (gen 4)
        # 2) (a=2,b=1): (+0.5, 0.0) -> d^2 = 0.25 (gen 7)
        # 3) (a=0,b=1): (-1.5, 0.0) -> d^2 = 2.25 (gen 1)
        # 4) (a=3,b=1): (+1.5, 0.0) -> d^2 = 2.25 (gen 10)
        # (Whereas (a=1,b=0) has (-0.5, -2.0) -> d^2 = 4.25 > 2.25.)
        self.assertEqual([(c.a, c.b) for c in p_unlisted.split_cells], [(1, 1), (2, 1), (0, 1), (3, 1)])

        # Regular disease with all -inf gets 0 split cells and no unlisted fallback:
        p_regular = SS.plan_step_b_level1(
            cells, is_unlisted=False, coarse_equals_all=True,
            refine_single_cells=4, plateau_gap_nats=8.0, plateau_max_extra=16,
        )
        self.assertFalse(p_regular.unlisted_fallback)
        self.assertEqual(p_regular.split_cells, ())

    def test_r_selection_delta_bar_empty_r_ok_failed_boundary_and_bit_exact_evidence(self):
        # 1) Lower clamp [1, max_nodes]: node 2 alone carries > 0.9999 mass -> R = (2,)
        r_one = SS.select_upgrade_indices([1.0, 1.0, 1.0], [-50.0, -40.0, -1.0], 0.99, 8)
        self.assertEqual(r_one, (2,))

        # 2) Cumulative normalized mass cover with deep negative log-weights (-1200 nats, where naive exp underflows):
        #    Choose areas = 1.0 and ln_pi_lin = -1200 + ln(p_i) for p = [0.15, 0.50, 0.045, 0.30, 0.005].
        #    Sorted descending: idx 1 (0.50), idx 3 (0.30 -> cum 0.80), idx 0 (0.15 -> cum 0.95), idx 2 (0.045 -> cum 0.995).
        ps = [0.15, 0.50, 0.045, 0.30, 0.005]
        deep_lins = [-1200.0 + math.log(p) for p in ps]
        self.assertEqual(SS.select_upgrade_indices([1.0] * 5, deep_lins, 0.99, 8), (1, 3, 0, 2))
        self.assertEqual(SS.select_upgrade_indices([1.0] * 5, deep_lins, 0.94, 8), (1, 3, 0))

        # 3) Upper clamp ax_refine_max_nodes = 8 on 12 equal-weight nodes (each 1/12, 8/12 < 0.99):
        r_cap = SS.select_upgrade_indices([0.5] * 12, [-900.0] * 12, 0.99, 8)
        self.assertEqual(r_cap, (0, 1, 2, 3, 4, 5, 6, 7))

        # 4) combine_step_c: partial trial_invalid in R, weighted average delta_bar over R_ok, bit-for-bit E(d) & E2(d)
        #    5 nodes: indices 0, 1 (level 2), indices 2, 3 (level 3, replacing a zoom parent), index 4 (invalid -inf).
        areas = [0.4, 0.25, 0.05, 0.05, 0.1]
        levels = [2, 2, 3, 3, 2]
        ln_pi0s = [-910.0, -911.0, -908.0, -912.0, -math.inf]
        ln_pi_lins = [-909.0, -910.5, -907.2, -911.4, -math.inf]
        # Suppose R = (2, 0, 1): node 0 fails at z=0 (trial_invalid); R_ok = (2, 1) with shifts +0.6 and -0.2;
        # node 3 is outside R (valid tail node) and receives delta_bar.
        r_idx = (2, 0, 1)
        shift_2, shift_1 = 0.6, -0.2
        r_outcomes = {
            2: (True, ln_pi_lins[2] + shift_2, shift_2, 1.2e-4),
            0: (False, -math.inf, math.nan, math.nan),
            1: (True, ln_pi_lins[1] + shift_1, shift_1, 3.5e-4),
        }
        zoom_parent_area = 0.10
        zoom_parent_lin = -909.8
        acc = SS.combine_step_c(
            areas, levels, ln_pi0s, ln_pi_lins, r_idx, r_outcomes,
            zoom_parent_area=zoom_parent_area, zoom_parent_ln_pi_lin=zoom_parent_lin,
        )
        self.assertEqual(acc.r_ok_indices, (2, 1))
        self.assertEqual(acc.r_invalid_indices, (0,))
        self.assertFalse(acc.failed_physical_boundary)
        # Node 2 has ln_pi_marg = -906.6 > node 1's -910.7 -> representative node is 2
        self.assertEqual(acc.representative_index, 2)

        # Independent calculation of delta_bar = (w0_2 * shift_2 + w0_1 * shift_1) / (w0_2 + w0_1):
        lw2 = math.log(areas[2]) + ln_pi_lins[2]
        lw1 = math.log(areas[1]) + ln_pi_lins[1]
        lw_top = max(lw2, lw1)
        u2, u1 = math.exp(lw2 - lw_top), math.exp(lw1 - lw_top)
        want_delta = (u2 / (u2 + u1)) * shift_2 + (u1 / (u2 + u1)) * shift_1
        self.assertEqual(acc.delta_bar, want_delta)

        # Bit-for-bit E(d) check: surviving nodes are 1 (R_ok), 2 (R_ok), and 3 (outside R, shifted by want_delta)
        want_margs = [-math.inf, ln_pi_lins[1] + shift_1, ln_pi_lins[2] + shift_2, ln_pi_lins[3] + want_delta, -math.inf]
        self.assertEqual(list(acc.ln_pi_margs), want_margs)
        terms_e = [math.log(areas[i]) + want_margs[i] for i in (1, 2, 3)]
        top_e = max(terms_e)
        want_e = top_e + math.log(sum(math.exp(t - top_e) for t in terms_e))
        self.assertEqual(acc.evidence, want_e)

        # Bit-for-bit E2(d) check: level-3 nodes (2, 3) are replaced by zoom parent (area 0.10, zoom_parent_lin + delta_bar)
        # while non-level-3 nodes (0: -inf, 1: want_margs[1], 4: -inf) stay as in partition:
        terms_e2 = [math.log(areas[1]) + want_margs[1], math.log(zoom_parent_area) + (zoom_parent_lin + want_delta)]
        top_e2 = max(terms_e2)
        want_e2 = top_e2 + math.log(sum(math.exp(t - top_e2) for t in terms_e2))
        self.assertEqual(acc.e2_diagnostic, want_e2)

        # 5) R_ok empty while valid non-R nodes remain: delta_bar == 0.0, rep node is highest ln_pi_lin among remaining!
        acc_empty_rok = SS.combine_step_c(
            [0.3, 0.3, 0.3],
            [2, 2, 2],
            [-20.0, -22.0, -21.0],
            [-19.0, -21.5, -20.2],
            (0,),
            {0: (False, -math.inf, math.nan, math.nan)},
        )
        self.assertEqual(acc_empty_rok.r_ok_indices, ())
        self.assertEqual(acc_empty_rok.delta_bar, 0.0)
        self.assertFalse(acc_empty_rok.failed_physical_boundary)
        self.assertEqual(acc_empty_rok.representative_index, 2)
        self.assertEqual(list(acc_empty_rok.ln_pi_margs), [-math.inf, -21.5, -20.2])

        # 6) All nodes invalid -> failed_physical_boundary = True, E(d) = -inf, representative_index = None:
        acc_all_bad = SS.combine_step_c(
            [0.3, 0.3],
            [2, 2],
            [-20.0, -math.inf],
            [-19.0, -math.inf],
            (0,),
            {0: (False, -math.inf, math.nan, math.nan)},
        )
        self.assertTrue(acc_all_bad.failed_physical_boundary)
        self.assertEqual(acc_all_bad.evidence, -math.inf)
        self.assertIsNone(acc_all_bad.representative_index)

        # 7) Valid=True R outcome with non-finite ln_pi_marg / nl_shift is tracked in r_nonfinite_indices,
        #    and non-finite zoom_parent_ln_pi_lin flags e2_parent_invalid:
        acc_nf = SS.combine_step_c(
            [0.2, 0.2, 0.2],
            [3, 3, 2],
            [-10.0, -11.0, -12.0],
            [-9.5, -10.5, -11.5],
            (0, 1),
            {0: (True, math.nan, 0.1, 1.0e-4), 1: (True, -10.2, 0.3, 1.0e-4)},
            zoom_parent_area=0.4,
            zoom_parent_ln_pi_lin=-math.inf,
        )
        self.assertEqual(acc_nf.r_ok_indices, (1,))
        self.assertEqual(acc_nf.r_invalid_indices, (0,))
        self.assertEqual(acc_nf.r_nonfinite_indices, (0,))
        self.assertTrue(acc_nf.e2_parent_invalid)
        self.assertEqual(acc_nf.ln_pi_margs[0], -math.inf)


class SingleQuadratureEndToEnd(unittest.TestCase):
    """End-to-end ODE tests on small analytical systems with tolerances read from inference_config."""

    def test_step_b_zoom_uses_pi0_not_pi_lin_and_step_c_shares_single_active_set(self):
        # Part 1: 1x1 L1 -> 1x3 L2 -> 1x3 L3 where subcell 1 (xi = 0) wins ln(area) + ln_pi0 by > 5 nats
        # while subcell 2 (xi = +7/3) wins ln(area) + ln_pi_lin by > 0.7 nats.
        zoom_disease = (
            "disease_id: zoom_d\n"
            "name_ja: 細分病\n"
            "name_en: Zoom Disease\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.5}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 0.0, scale_with_intensity: add, intensity_scale: 1.0}\n"
            "  - {var: d.y, op: add, value: 0.0, scale_with_intensity: add, intensity_scale: 1.0}\n"
        )
        dm, obs = build_toy_system(
            rates=False,
            y_mean=0.0,
            x_loadings="loadings: {ax_a: 2.0}",
            y_loadings="",
            pos_loadings="",
            diseases={"zoom_d": zoom_disease},
            cfg_overrides={
                "coarse_u_points": 1,
                "coarse_xi_points": 1,
                "refine_single_cells": 1,
                "refine_sub_u": 1,
                "refine_sub_xi": 3,
                "refine_zoom_sub_u": 1,
                "refine_zoom_sub_xi": 3,
                "ax_refine_mass_cover": 0.99,
                "ax_refine_max_nodes": 8,
            },
        )
        cfg = dm.model.config
        readings = [(obs["obs_x1"], 1.0, -2.0, None), (obs["obs_y07"], 1.0, 2.2, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        sw = SW.sweep(dm, base, readings, cfg)
        res = SS.evaluate_single(dm, base, sw.diseases["zoom_d"], readings, sw.m_coarse, cfg)

        self.assertFalse(res.failed_physical_boundary)
        self.assertEqual(res.counts["level2_evaluated_nodes"], 3)
        self.assertEqual(res.counts["level2_zoomed_cells"], 1)
        self.assertEqual(res.counts["level3_evaluated_nodes"], 3)
        self.assertEqual(len(res.nodes), 5)  # 2 surviving L2 + 3 zoomed L3

        # Subcell 1 spanned xi in [xi_edges_l2[1], xi_edges_l2[2]]; subcells 0 and 2 remain level-2 nodes bit-for-bit!
        xi_edges_l2 = SS.grid_edges(-3.5, 3.5, 3)
        xi_mids_l2, _ = SW.midpoint_grid(-3.5, 3.5, 3)
        l3_nodes = [n for n in res.nodes if n.level == SS.LEVEL_3]
        l2_nodes = [n for n in res.nodes if n.level == SS.LEVEL_2]
        self.assertEqual(len(l3_nodes), 3)
        self.assertEqual(len(l2_nodes), 2)
        self.assertEqual(l3_nodes[0].xi_lo, xi_edges_l2[1])
        self.assertEqual(l3_nodes[-1].xi_hi, xi_edges_l2[2])
        for n3 in l3_nodes:
            self.assertGreaterEqual(n3.xi_lo, xi_edges_l2[1])
            self.assertLessEqual(n3.xi_hi, xi_edges_l2[2])
        self.assertEqual([n2.xi for n2 in l2_nodes], [float(xi_mids_l2[0]), float(xi_mids_l2[2])])

        # Part 2: Reference node selects active axes ONCE (only ax_b active at low d.x = -4.0), and high-xi node
        # in R (where d.x = +2/3 would activate ax_a if re-selected) receives the exact same shared ("ax_b",)!
        ref_disease = (
            "disease_id: ref_d\n"
            "name_ja: 定集病\n"
            "name_en: Ref Disease\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.5}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 0.0, scale_with_intensity: add, intensity_scale: 2.0}\n"
        )
        dm2, obs2 = build_toy_system(
            rates=False,
            x_mean=-4.0,
            y_mean=0.0,
            x_loadings="loadings: {ax_a: 1.0}",
            y_loadings="loadings: {ax_b: 1.0}",
            pos_loadings="",
            diseases={"ref_d": ref_disease},
            cfg_overrides={
                "coarse_u_points": 1,
                "coarse_xi_points": 1,
                "refine_single_cells": 1,
                "refine_sub_u": 1,
                "refine_sub_xi": 3,
                "refine_zoom_sub_u": 1,
                "refine_zoom_sub_xi": 2,
                "ax_refine_mass_cover": 1.0,
                "ax_refine_max_nodes": 8,
            },
        )
        cfg2 = dm2.model.config
        readings2 = [(obs2["obs_exp_x"], 1.0, math.exp(-4.0), None), (obs2["obs_y"], 1.0, 1.0, None)]
        base2 = SB.pre_base(dm2.model, cfg2, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        sw2 = SW.sweep(dm2, base2, readings2, cfg2)

        # Confirm high-xi node (+7/3) on its own WOULD select both ("ax_a", "ax_b"):
        f2 = SA.make_findings(base2, readings2)
        z_hi = SA.eval_zero(base2, dm2, cfg2, (SA.Instance("ref_d", 0.0, 7.0 / 3.0),), f2)
        self.assertEqual(SA.select_active(base2, z_hi.trajectory, f2, cfg2).axes, ("ax_a", "ax_b"))

        passed_actives = []
        real_marg = SA.marginalize_node

        def spy_marg(b_arg, dm_arg, cfg_arg, inst_arg, f_arg, active_arg):
            passed_actives.append(active_arg)
            return real_marg(b_arg, dm_arg, cfg_arg, inst_arg, f_arg, active_arg)

        with mock.patch.object(SA, "marginalize_node", side_effect=spy_marg):
            res2 = SS.evaluate_single(dm2, base2, sw2.diseases["ref_d"], readings2, sw2.m_coarse, cfg2)

        self.assertIsNotNone(res2.active_axes)
        self.assertEqual(res2.active_axes.axes, ("ax_b",))
        self.assertEqual(len(passed_actives), len(res2.r_indices))
        self.assertGreaterEqual(len(passed_actives), 4)  # includes high-xi node (+7/3)
        self.assertTrue(all(a is res2.active_axes for a in passed_actives))
        self.assertTrue(all(d.z_star.shape == (1,) for d in res2.r_diagnostics))

    def test_step_a_chronic_tail_uses_fallback_walk_on_translation_disease_and_keeps_unrefined_tail(self):
        # Translation-mode chronic disease (tau_sweep = 8766 h) with bg.hit on non-negative linear cell d.pos at
        # -10000 h (outside (-8766, 0)):
        # - 12.1 runs in MODE_TRANSLATION!
        # - For tail cells (tau > 10000 h, t_onset < -10000 h): true fallback walk from mu_pre(t_onset) multiplies
        #   d.pos = 1.0 by 2 (-> 2.0) via scale_exp at t_onset, then bg.hit adds +1.0 at -10000 h -> d.pos(0) = 3.0!
        #   (A translation trajectory from mu_pre(t0) where d.pos(0) = 2.0 would give 2.0 * 2 = 4.0 != 3.0, and
        #   TransTrajectory.point_at beyond s_stop = 8766 h would raise ValueError!)
        chronic_yaml = (
            "disease_id: chronic_d\n"
            "name_ja: 慢性病\n"
            "name_en: Chronic D\n"
            "propensity: {form: log_hazard_per_year, intercept: -3.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 2880.0, log_sd: 0.80}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            f"  - {{var: d.pos, op: scale_exp, value: {math.log(2.0)!r}, scale_with_intensity: none}}\n"
            "variables_written: [d.x, d.pos]\n"
            "fluxes:\n"
            "  - {target: d.x, role: signed_rate, weight: 0.001}\n"
        )
        dm, obs = build_toy_system(
            rates=False,
            pos_mean=1.0,
            x_loadings="",
            y_loadings="",
            pos_loadings="",
            hit_var="d.pos",
            hit_median_h=10000.0,
            hit_add_y=1.0,
            with_tx=True,
            diseases={"chronic_d": chronic_yaml},
            cfg_overrides={
                "coarse_u_points": 5,
                "coarse_xi_points": 2,
                "refine_chronic_tail_cells": 3,
                "refine_single_cells": 2,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
                "refine_plateau_gap_nats": 60.0,
                "refine_plateau_max_extra_cells": 2,
            },
        )
        cfg = dm.model.config
        rep = {
            "bg.sex_female": {"present": False},
            "bg.hit": {"present": True, "hours_before_presentation": 10000.0},
        }

        # Branch A: M_coarse == M_all (no treatment switches)
        readings_eq = [(obs["obs_x1"], 0.0, 15.0, None), (obs["obs_pos"], 0.0, 3.0, None)]
        base_eq = SB.pre_base(dm.model, cfg, SB.CaseInputs(22.0, rep, [], [0.0]))
        sw_eq = SW.sweep(dm, base_eq, readings_eq, cfg)
        ds_eq = sw_eq.diseases["chronic_d"]
        self.assertEqual(ds_eq.mode, SW.MODE_TRANSLATION)

        res_eq = SS.evaluate_single(dm, base_eq, ds_eq, readings_eq, sw_eq.m_coarse, cfg)
        self.assertTrue(res_eq.counts["tail_triggered"])
        self.assertFalse(res_eq.counts["tail_empty_interval"])
        self.assertEqual(res_eq.counts["tail_total_cells"], 6)   # 3 * N_xi(2)
        self.assertEqual(res_eq.counts["tail_valid_cells"], 6)
        self.assertEqual(res_eq.counts["ode_walks_step_a"], 6)

        # Confirm analytical fallback ell on the first tail cell (d.pos(0) = 3.0 exact, d.x(0) = 0.001 * tau):
        tc0 = res_eq.tail_cells[0]
        tau0 = 2880.0 * math.exp(0.80 * tc0.u)
        self.assertGreater(tau0, 10000.0)
        ll0 = float(stats.norm.logpdf(15.0, loc=0.001 * tau0, scale=1.0) + stats.norm.logpdf(3.0, loc=3.0, scale=0.8))
        lp_prop = -3.0 + math.log(cfg.model["presentation_window_h"]) - math.log(H)
        want_tc0_ell = ll0 + lp_prop + SW.log_std_u_prior(tc0.u) + SW.log_std_intensity_prior(
            dm.diseases["chronic_d"].intensity, tc0.xi
        )
        self.assertLessEqual(abs(tc0.ell - want_tc0_ell), ode_scalar_tol(cfg, want_tc0_ell))

        # Top 2 cells in Step B ARE both Step A tail cells (a = 5, b = 0 and 1), AND the remaining 4 valid tail cells
        # are retained unrefined in the partition (source == "tail_retained") with ZERO extra ODE walks!
        self.assertEqual(res_eq.counts["tail_split_cells"], 2)
        self.assertEqual(res_eq.counts["tail_retained_cells"], 4)
        self.assertEqual(res_eq.counts["level1_retained_cells"], 14)  # 10 original + 4 unrefined tail
        self.assertEqual(res_eq.counts["plateau_extra_cells"], 0)
        # Step B ODE walks = 2 * (2x2) L2 + 1 * (2x2) L3 = 12 (zero walks for the 14 retained L1 cells!)
        self.assertEqual(res_eq.counts["ode_walks_step_b"], 12)
        disj, p_area, c_area = SS.verify_disjoint_and_area(
            [
                SS.CellRect(n.u, n.xi, n.u_lo, n.u_hi, n.xi_lo, n.xi_hi, n.area, n.level, n.source)
                for n in res_eq.nodes
            ],
            [ds_eq.area] * 10 + [tc0.area] * 6,
        )
        self.assertTrue(disj)
        # Floating-point rounding bound (not a model parameter): cell_count * float64_eps * total_covered_area.
        area_round_bound = len(res_eq.nodes) * float(np.finfo(float).eps) * c_area
        self.assertLessEqual(abs(p_area - c_area), area_round_bound)
        self.assertLessEqual(abs(res_eq.partition_area - res_eq.covered_level1_area), area_round_bound)

        # Branch B: M_coarse != M_all (drug_a starts at t0 = 0.0, extra finding at t = 5.0 > t_tx_first = 0.0)
        readings_sub = readings_eq + [(obs["obs_pos"], 5.0, 3.0, None)]
        tx = [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 10.0}]
        base_sub = SB.pre_base(dm.model, cfg, SB.CaseInputs(22.0, rep, tx, [0.0, 5.0]))
        sw_sub = SW.sweep(dm, base_sub, readings_sub, cfg)
        self.assertEqual(len(sw_sub.m_coarse.readings), 2)
        res_sub = SS.evaluate_single(dm, base_sub, sw_sub.diseases["chronic_d"], readings_sub, sw_sub.m_coarse, cfg)
        self.assertFalse(res_sub.counts["coarse_equals_all"])
        self.assertEqual(res_sub.counts["level1_retained_cells"], 0)
        self.assertEqual(res_sub.counts["tail_retained_cells"], 0)
        self.assertEqual(res_sub.counts["plateau_extra_cells"], 2)  # capped by refine_plateau_max_extra_cells = 2
        self.assertEqual(res_sub.counts["ode_walks_step_b"], 12 + 2)

        # Cap = 0 on M_coarse != M_all gives 0 plateau cells even when gap = 60.0 includes remaining cells:
        cfg_p0 = _config.config(set_cfg(_config.CONFIG_YAML, refine_plateau_max_extra_cells=0,
                                        refine_plateau_gap_nats=60.0,
                                        coarse_u_points=5, coarse_xi_points=2, refine_chronic_tail_cells=3,
                                        refine_single_cells=2, refine_sub_u=2, refine_sub_xi=2,
                                        refine_zoom_sub_u=2, refine_zoom_sub_xi=2))
        res_p0 = SS.evaluate_single(dm, base_sub, sw_sub.diseases["chronic_d"], readings_sub, sw_sub.m_coarse, cfg_p0)
        self.assertEqual(res_p0.counts["plateau_extra_cells"], 0)

    def test_step_a_tail_failure_records_minus_inf_and_counts_reason(self):
        # d.pos starts at 10.0; drain_chronic_d drains d.pos at -0.001/h:
        # for 12.1 coarse lags (tau < 8766 h), d.pos(0) = 10.0 - 0.001 * tau > 1.234 > 0 (all valid, peak at right edge);
        # for tail cells with tau > 10000 h, d.pos crosses < 0 -> STATE_OUT_OF_DOMAIN -> ell = -inf!
        drain_yaml = (
            "disease_id: drain_chronic_d\n"
            "name_ja: 消耗病\n"
            "name_en: Drain Chronic\n"
            "propensity: {form: log_hazard_per_year, intercept: -3.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 2880.0, log_sd: 0.80}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "variables_written: [d.x, d.pos]\n"
            "fluxes:\n"
            "  - {target: d.x, role: signed_rate, weight: 0.001}\n"
            "  - {target: d.pos, role: signed_rate, weight: -0.001}\n"
        )
        dm, obs = build_toy_system(
            rates=False,
            pos_mean=10.0,
            x_loadings="",
            y_loadings="",
            pos_loadings="",
            diseases={"drain_chronic_d": drain_yaml},
            cfg_overrides={
                "coarse_u_points": 5,
                "coarse_xi_points": 2,
                "refine_chronic_tail_cells": 3,
                "refine_single_cells": 2,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
            },
        )
        cfg = dm.model.config
        readings = [(obs["obs_x1"], 0.0, 12.0, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        sw = SW.sweep(dm, base, readings, cfg)
        res = SS.evaluate_single(dm, base, sw.diseases["drain_chronic_d"], readings, sw.m_coarse, cfg)

        self.assertTrue(res.counts["tail_triggered"])
        self.assertEqual(res.counts["tail_total_cells"], 6)
        self.assertEqual(res.counts["tail_valid_cells"], 0)
        self.assertEqual(res.counts["tail_failures"][SW.FAIL_STATE_OUT_OF_DOMAIN], 6)
        self.assertTrue(all(tc.ell == -math.inf for tc in res.tail_cells))
        self.assertFalse(res.failed_physical_boundary)

    def test_unlisted_disease_all_coarse_failed_recovers_via_center_subcells(self):
        # 20-year deterministic start & disease-free baseline (z_ax = 0, rates=False, no bg events / treatments):
        #   d.x = 0.0 (signed, balance), d.y = 0.0 (signed, balance), d.pos = 2.0 >= 0 (linear, concentration),
        #   and non-negative derived drv.band = 1.0 - 4.0 * d.x * (d.y - 0.78)^2 == +1.0 >= 0 everywhere on P_H0!
        # When _unlisted_disease fires at t_onset = -tau, on_onset jumps d.x to 1.0 (then dx/dt = +0.30 >= 0) and d.y to xi:
        # - On all 9 coarse midpoints (3x3 on [-3.7, 3.7] x [-3.5, 3.5], xi in {-7/3, 0.0, +7/3}), d.x >= 1.0 at t_onset+:
        #   xi = -7/3 -> 1 - 4 * (-3.1133)^2 = -37.77 < 0;
        #   xi =  0.0 -> 1 - 4 * (-0.7800)^2 = -1.4336 < 0;
        #   xi = +7/3 -> 1 - 4 * (+1.5533)^2 = -8.6511 < 0 -> all 9 coarse cells fail after onset!
        # - Center coarse cell [-3.7/3, +3.7/3] x [-3.5/3, +3.5/3] L2 subcells at j_xi = 2 have xi_sub = +7/9 = 0.7778
        #   (and L3 zoom subcells have xi in {0.5833, 0.9722} with d.x <= 2.03), where drv.band >= +0.68 > 0 throughout!
        unlisted_yaml = (
            "disease_id: _unlisted_disease\n"
            "name_ja: 名簿外\n"
            "name_en: Unlisted\n"
            "is_unlisted_catchall: true\n"
            "propensity: {form: log_hazard_per_year, intercept: -3.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 1.0, log_sd: 1.0}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 1.0}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 1.0, scale_with_intensity: none}\n"
            "  - {var: d.y, op: add, value: 0.0, scale_with_intensity: add, intensity_scale: 1.0}\n"
            "variables_written: [d.x, d.y]\n"
            "fluxes:\n"
            "  - {target: d.x, role: signed_rate, weight: 0.30}\n"
        )
        drv_yaml = (
            "module_id: drv_band\n"
            "derived:\n"
            "  - {name: drv.band, name_ja: 帯, name_en: Band, unit: u, category: concentration,\n"
            "     expr: \"1.0 - 4.0 * d.x * (d.y - 0.78) * (d.y - 0.78)\"}\n"
        )
        dm, obs = build_toy_system(
            rates=False,
            y_mean=0.0,
            x_loadings="",
            y_loadings="",
            pos_loadings="",
            diseases={"_unlisted_disease": unlisted_yaml},
            extra_files={"mechanisms/drv.yaml": drv_yaml},
            cfg_overrides={
                "coarse_u_points": 3,
                "coarse_xi_points": 3,
                "refine_single_cells": 1,
                "refine_sub_u": 3,
                "refine_sub_xi": 3,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
            },
        )
        cfg = dm.model.config
        readings = [(obs["obs_x"], 0.0, 1.30, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        sw = SW.sweep(dm, base, readings, cfg)
        ds_u = sw.diseases["_unlisted_disease"]
        self.assertTrue(ds_u.all_failed)
        self.assertEqual(ds_u.l1, -math.inf)

        res = SS.evaluate_single(dm, base, ds_u, readings, sw.m_coarse, cfg)
        self.assertTrue(res.counts["unlisted_all_failed_fallback"])
        self.assertFalse(res.failed_physical_boundary)
        self.assertTrue(math.isfinite(res.evidence))
        self.assertGreater(res.counts["trial_invalid"], 0)

    def test_all_nodes_invalid_marks_failed_physical_boundary_and_json_roundtrips(self):
        crash_yaml = (
            "disease_id: crash_d\n"
            "name_ja: 越界病\n"
            "name_en: Crash D\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 4.0, log_sd: 0.4}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.pos, op: subtract, value: 50.0, scale_with_intensity: none}\n"
        )
        unlisted_crash_yaml = crash_yaml.replace(
            "disease_id: crash_d\n",
            "disease_id: _unlisted_disease\nis_unlisted_catchall: true\n",
        )
        dm, obs = build_toy_system(
            rates=False,
            diseases={"crash_d": crash_yaml, "_unlisted_disease": unlisted_crash_yaml},
            cfg_overrides={
                "coarse_u_points": 2,
                "coarse_xi_points": 2,
                "refine_single_cells": 1,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
            },
        )
        cfg = dm.model.config
        readings = [(obs["obs_x"], 0.0, 0.5, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        sw = SW.sweep(dm, base, readings, cfg)

        for did in ("crash_d", "_unlisted_disease"):
            res = SS.evaluate_single(dm, base, sw.diseases[did], readings, sw.m_coarse, cfg)
            self.assertTrue(res.failed_physical_boundary)
            self.assertEqual(res.evidence, -math.inf)
            self.assertEqual(res.e2_diagnostic, -math.inf)
            self.assertIsNone(res.representative_node)
            self.assertIsNone(res.representative_trajectory)
            dumped = json.loads(json.dumps(res.to_dict(), allow_nan=False))
            self.assertTrue(dumped["failed_physical_boundary"])
            self.assertIsNone(dumped["evidence"])

    def test_analytical_expm_linear_gaussian_evidence_and_nonlinear_gn_diagnostics(self):
        # 1a) Piecewise-linear ODE system (rates=False with active disease flux dx/dt = 0.25 and post-t0 treatment):
        #     ODE walks step across t_onset, t0, and t_obs,max with zero truncation error, so full E(d) and E2(d)
        #     match pure closed-form algebra within rtol * |want| + atol from inference_config!
        ramp_lin_yaml = (
            "disease_id: ramp_lin_d\n"
            "name_ja: 斜率病\n"
            "name_en: Ramp Linear\n"
            "propensity: {form: log_hazard_per_year, intercept: -2.5}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 4.0, log_sd: 0.3}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.y, op: add, value: 0.4, scale_with_intensity: add, intensity_scale: 0.6}\n"
            "variables_written: [d.x, d.y]\n"
            "fluxes:\n"
            "  - {target: d.x, role: signed_rate, weight: 0.25}\n"
        )
        dm_pw, obs_pw = build_toy_system(
            rates=False,
            y_mean=1.0,
            diseases={"ramp_lin_d": ramp_lin_yaml},
            cfg_overrides={
                "coarse_u_points": 2,
                "coarse_xi_points": 2,
                "refine_single_cells": 4,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
                "ax_refine_mass_cover": 0.99,
                "ax_refine_max_nodes": 8,
            },
        )
        cfg_pw = dm_pw.model.config
        readings_pw = [(obs_pw["obs_x"], 2.0, 1.8, None), (obs_pw["obs_y"], 2.0, 1.5, None)]
        base_pw = SB.pre_base(dm_pw.model, cfg_pw, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [2.0]))
        sw_pw = SW.sweep(dm_pw, base_pw, readings_pw, cfg_pw)
        res_pw = SS.evaluate_single(dm_pw, base_pw, sw_pw.diseases["ramp_lin_d"], readings_pw, sw_pw.m_coarse, cfg_pw)

        d_pw = dm_pw.diseases["ramp_lin_d"]
        J0_pw = np.array([[1.2, -0.4], [0.3, 0.9]], dtype=float)
        dt_pres_pw = float(cfg_pw.model["presentation_window_h"])

        def exact_pw_marg(u_t: float, xi_t: float) -> float:
            lag = d_pw.lag.median_h * math.exp(d_pw.log_sd * u_t if hasattr(d_pw, "log_sd") else d_pw.lag.log_sd * u_t)
            xi_p = d_pw.intensity.mean + d_pw.intensity.sd * xi_t
            # From t_onset = -lag to t = 2.0 (duration lag + 2.0), dx/dt = 0.25 and d.y jumps by 0.4 + 0.6 * xi_p:
            mu_2 = np.array([0.25 * (lag + 2.0), 1.0 + 0.4 + 0.6 * xi_p], dtype=float)
            f_prop = -2.5 + math.log(dt_pres_pw) - math.log(H)
            f_obs = float(
                stats.norm.logpdf(1.8, loc=mu_2[0], scale=0.5) + stats.norm.logpdf(1.5, loc=mu_2[1], scale=0.8)
            )
            g_cell = np.array([(1.8 - mu_2[0]) / 0.25, (1.5 - mu_2[1]) / 0.64], dtype=float)
            H_cell = np.diag([1.0 / 0.25, 1.0 / 0.64])
            g_ax = J0_pw.T @ g_cell
            H_ax = np.eye(2, dtype=float) + J0_pw.T @ H_cell @ J0_pw
            ln_z = (f_obs + f_prop) + 0.5 * float(g_ax @ np.linalg.solve(H_ax, g_ax)) - 0.5 * float(
                np.linalg.slogdet(H_ax)[1]
            )
            return ln_z + SW.log_std_u_prior(u_t) + SW.log_std_intensity_prior(d_pw.intensity, xi_t)

        want_pw_margs = [exact_pw_marg(n.u, n.xi) for n in res_pw.nodes]
        want_pw_e = SW.area_logsumexp([n.area for n in res_pw.nodes], want_pw_margs)
        self.assertLessEqual(abs(res_pw.evidence - want_pw_e), ode_scalar_tol(cfg_pw, want_pw_e))

        # 1b) Linear-Gaussian system with non-zero ODE drift (rates=True): compare E(d), delta_bar, E2(d), and
        #     representative state y(t_obs,max; z*) directly against pure analytical matrix-exponential closed form
        #     (zero ODE calls) within rtol * |want| + atol from inference_config (s12_tol caliber).
        short_lin_yaml = (
            "disease_id: short_lin_d\n"
            "name_ja: 短線形病\n"
            "name_en: Short Linear\n"
            "propensity:\n"
            "  form: log_hazard_per_year\n"
            "  intercept: -2.0\n"
            "  terms:\n"
            "    - {var: d.x, kernel: linear, weight: 0.4}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 0.08, log_sd: 0.30}\n"
            "intensity: {distribution: normal, mean: 0.2, sd: 0.6}\n"
            "on_onset:\n"
            "  - {var: d.x, op: add, value: 1.5, scale_with_intensity: add, intensity_scale: 0.5}\n"
        )
        age = 20.0 + 0.25 / H
        M_mat = np.array([[-0.05, 0.0], [0.02, -0.03]], dtype=float)
        y_start_xy = np.array([0.0, 1.0], dtype=float)
        J_start_xy = np.array([[1.2, -0.4], [0.3, 0.9]], dtype=float)
        obs_specs_short = (("x", -0.02, 2.1, 0.5), ("x", 0.10, 2.3, 0.5), ("y", 0.15, 0.9, 0.8))

        dm_s, obs_s = build_toy_system(
            rates=True,
            pos_loadings="",
            diseases={"short_lin_d": short_lin_yaml},
            cfg_overrides={
                "coarse_u_points": 2,
                "coarse_xi_points": 2,
                "refine_single_cells": 4,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
                "ax_refine_mass_cover": 1.0,
                "ax_refine_max_nodes": 32,
            },
        )
        cfg_s = dm_s.model.config
        rd_s = [
            (obs_s["obs_x"], -0.02, 2.1, None),
            (obs_s["obs_x"], 0.10, 2.3, None),
            (obs_s["obs_y"], 0.15, 0.9, None),
        ]
        base_s = SB.pre_base(
            dm_s.model, cfg_s, SB.CaseInputs(age, {"bg.sex_female": {"present": False}}, [], [-0.02, 0.10, 0.15])
        )
        sw_s = SW.sweep(dm_s, base_s, rd_s, cfg_s)
        res_s = SS.evaluate_single(dm_s, base_s, sw_s.diseases["short_lin_d"], rd_s, sw_s.m_coarse, cfg_s)
        d = dm_s.diseases["short_lin_d"]
        dt_pres = float(cfg_s.model["presentation_window_h"])
        t_start = float(base_s.t_traj_start)
        J_t0_xy = la.expm(M_mat * (0.0 - t_start)) @ J_start_xy

        def analytical_node_expm(u_t: float, xi_t: float) -> tuple[float, float, float, float, np.ndarray]:
            lag = d.lag.median_h * math.exp(d.lag.log_sd * u_t)
            t_on = -lag
            xi_p = d.intensity.mean + d.intensity.sd * xi_t
            Phi_on = la.expm(M_mat * (t_on - t_start))
            mu_on = Phi_on @ y_start_xy
            J_on = Phi_on @ J_start_xy
            jump = np.array([1.5 + 0.5 * xi_p, 0.0], dtype=float)
            ln_prior = SW.log_std_u_prior(u_t) + SW.log_std_intensity_prior(d.intensity, xi_t)
            f_prop0 = d.intercept + 0.4 * float(mu_on[0]) + math.log(dt_pres) - math.log(H)
            g_prop = 0.4 * J_on[0, :].copy()

            f_obs0 = 0.0
            g_cell = np.zeros(2, dtype=float)
            H_cell_diag = np.zeros(2, dtype=float)
            g_obs_nl = np.zeros(2, dtype=float)
            H_nl = np.eye(2, dtype=float)
            for which, t_q, y_val, sig in obs_specs_short:
                Phi_q = la.expm(M_mat * (t_q - t_on))
                mu_t = Phi_q @ (mu_on + jump)
                S_t = Phi_q @ J_on
                row_i = 0 if which == "x" else 1
                pred0 = float(mu_t[row_i])
                inv_v = 1.0 / (sig * sig)
                f_obs0 += float(stats.norm.logpdf(y_val, loc=pred0, scale=sig))
                g_cell[row_i] += (y_val - pred0) * inv_v
                H_cell_diag[row_i] += inv_v
                s_vec = S_t[row_i, :]
                g_obs_nl += (y_val - pred0) * inv_v * s_vec
                H_nl += np.outer(s_vec, s_vec) * inv_v

            f0 = f_obs0 + f_prop0
            ln_pi0 = f0 + ln_prior
            b_lin = J_t0_xy.T @ g_cell
            H_lin = np.eye(2, dtype=float) + J_t0_xy.T @ np.diag(H_cell_diag) @ J_t0_xy
            delta_act = 0.5 * float(b_lin @ np.linalg.solve(H_lin, b_lin)) - 0.5 * float(np.linalg.slogdet(H_lin)[1])
            ln_pi_lin = ln_pi0 + delta_act

            g0_nl = g_obs_nl + g_prop
            z_star = np.linalg.solve(H_nl, g0_nl)
            ln_z_nl = f0 + 0.5 * float(g0_nl @ z_star) - 0.5 * float(np.linalg.slogdet(H_nl)[1])
            ln_pi_nl = ln_z_nl + ln_prior
            nl_shift = ln_z_nl - (f0 + delta_act)
            y_end_xy = la.expm(M_mat * (0.15 - t_on)) @ (mu_on + J_on @ z_star + jump)
            return ln_pi0, ln_pi_lin, ln_pi_nl, nl_shift, y_end_xy

        expm_nodes = [analytical_node_expm(n.u, n.xi) for n in res_s.nodes]
        want_expm_e = SW.area_logsumexp([n.area for n in res_s.nodes], [x[2] for x in expm_nodes])
        log_w0_s = [math.log(n.area) + x[1] for n, x in zip(res_s.nodes, expm_nodes)]
        top_lw0 = max(log_w0_s)
        unnorm_w0 = [math.exp(lw - top_lw0) for lw in log_w0_s]
        want_delta_bar = sum((w / sum(unnorm_w0)) * x[3] for w, x in zip(unnorm_w0, expm_nodes))

        l3_s = [n for n in res_s.nodes if n.level == SS.LEVEL_3]
        self.assertEqual(len(l3_s), 4)
        zp_u = float(SW.midpoint_grid(l3_s[0].u_lo, l3_s[-1].u_hi, 1)[0][0])
        zp_xi = float(SW.midpoint_grid(l3_s[0].xi_lo, l3_s[-1].xi_hi, 1)[0][0])
        zp_area = float(sw_s.diseases["short_lin_d"].area) / (
            int(cfg_s.inference["refine_sub_u"]) * int(cfg_s.inference["refine_sub_xi"])
        )
        _, zp_lin_expm, _, _, _ = analytical_node_expm(zp_u, zp_xi)
        want_expm_e2 = SW.area_logsumexp(
            [n.area for n in res_s.nodes if n.level != SS.LEVEL_3] + [zp_area],
            [x[2] for n, x in zip(res_s.nodes, expm_nodes) if n.level != SS.LEVEL_3] + [zp_lin_expm + want_delta_bar],
        )

        self.assertLessEqual(abs(res_s.evidence - want_expm_e), ode_scalar_tol(cfg_s, want_expm_e))
        self.assertLessEqual(abs(res_s.delta_bar - want_delta_bar), ode_scalar_tol(cfg_s, want_delta_bar))
        self.assertLessEqual(abs(res_s.e2_diagnostic - want_expm_e2), ode_scalar_tol(cfg_s, want_expm_e2))

        # Per-cell state check on representative trajectory at t_obs,max = 0.15 using s12_tol.atol directly:
        self.assertIsNotNone(res_s.representative_node_index)
        rep_xy_want = expm_nodes[res_s.representative_node_index][4]
        idx_map = base_s.c.index()
        want_rep_y = np.zeros(base_s.c.n, dtype=float)
        want_rep_y[idx_map["d.x"]] = rep_xy_want[0]
        want_rep_y[idx_map["d.y"]] = rep_xy_want[1]
        want_rep_y[idx_map["d.pos"]] = 2.0
        y_ref_s, _, _, _, _ = SB.start_state(base_s.c, dm_s.model.loaded.schema)
        rtol_a = float(cfg_s.inference["ode_rtol_acute"])
        atol_z = float(cfg_s.inference["ode_atol_zero"])
        cell_atol = s12_tol.atol(base_s.c, y_ref_s, rtol_a, atol_z)
        got_rep_y = res_s.representative_trajectory.point(0.15).y
        self.assertTrue(np.all(np.abs(got_rep_y - want_rep_y) <= rtol_a * np.abs(want_rep_y) + cell_atol))

        # 2) Static nonlinear observation (obs_exp_x, rates=False -> zero ODE truncation error!) where delta_bar != 0:
        dm_nl, obs_nl = build_toy_system(
            rates=False,
            cfg_overrides={
                "coarse_u_points": 2,
                "coarse_xi_points": 2,
                "refine_single_cells": 1,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
                "ax_refine_mass_cover": 0.80,
                "ax_refine_max_nodes": 2,
            },
        )
        cfg_nl = dm_nl.model.config
        readings_nl = [(obs_nl["obs_exp_x"], 1.0, 6.0, None), (obs_nl["obs_y"], 1.0, 0.5, None)]
        base_nl = SB.pre_base(dm_nl.model, cfg_nl, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        sw_nl = SW.sweep(dm_nl, base_nl, readings_nl, cfg_nl)
        res_nl = SS.evaluate_single(dm_nl, base_nl, sw_nl.diseases["lin_d"], readings_nl, sw_nl.m_coarse, cfg_nl)

        self.assertNotEqual(res_nl.delta_bar, 0.0)
        self.assertEqual(len(res_nl.r_diagnostics), len(res_nl.r_indices))
        for diag in res_nl.r_diagnostics:
            self.assertTrue(diag.valid)
            self.assertTrue(math.isfinite(diag.nl_minus_lin))
            self.assertTrue(math.isfinite(diag.grad_norm))
            self.assertGreaterEqual(diag.grad_norm, 0.0)
        self.assertIsNotNone(res_nl.representative_trajectory)
        dumped_nl = json.loads(json.dumps(res_nl.to_dict(), allow_nan=False))
        self.assertEqual(dumped_nl["evidence"], res_nl.evidence)
        self.assertEqual(dumped_nl["e2_diagnostic"], res_nl.e2_diagnostic)

    def test_loo_swapping_observation_subset_matches_direct_small_set_without_rerunning_12_1(self):
        # Test both M_coarse != M_all -> M_coarse' == M_small (dropping post-tx reading) AND
        # M_coarse != M_all -> M_coarse' != M_small (dropping pre-tx reading), with pre-sorted cells!
        dm, obs = build_toy_system(
            rates=False,
            with_tx=True,
            cfg_overrides={
                "coarse_u_points": 3,
                "coarse_xi_points": 2,
                "coarse_fallback_u_points": 3,
                "coarse_fallback_xi_points": 2,
                "refine_single_cells": 2,
                "refine_sub_u": 2,
                "refine_sub_xi": 2,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 2,
                "refine_plateau_gap_nats": 10.0,
                "refine_plateau_max_extra_cells": 3,
            },
        )
        cfg = dm.model.config
        tx = [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 12.0}]
        readings_all = [
            (obs["obs_x"], -4.0, 1.5, None),
            (obs["obs_y"], 0.0, 1.1, None),
            (obs["obs_x1"], 0.0, 1.7, None),
            (obs["obs_y"], 6.0, 0.8, None),  # post-tx (> t_tx_first = 0.0) -> outside M_coarse!
        ]
        t_all = [t for _, t, _, _ in readings_all]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, tx, t_all))
        sw_all = SW.sweep(dm, base, readings_all, cfg)
        self.assertEqual(sw_all.m_coarse.m_coarse_indices, (0, 1, 2))

        for drop_idx in (1, 3):
            m_small = [r for i, r in enumerate(readings_all) if i != drop_idx]

            # Caller generates coarse table on m_small via s12_sweep.sweep and passes pre-sorted cells into
            # evaluate_single (which itself never calls s12_sweep.sweep):
            sw_caller = SW.sweep(dm, base, m_small, cfg)
            ds_caller = sw_caller.diseases["lin_d"]
            ds_sorted = dataclasses.replace(
                ds_caller,
                cells=tuple(sorted(ds_caller.cells, key=lambda pt: -(math.log(pt.area) + pt.ell))),
            )
            with mock.patch.object(SW, "sweep", side_effect=AssertionError("evaluate_single must not run 12.1 sweep")):
                res_loo = SS.evaluate_single(dm, base, ds_sorted, m_small, sw_caller.m_coarse.readings, cfg)

            # Direct evaluation from scratch on m_small:
            base_dir = SB.pre_base(
                dm.model, cfg, SB.CaseInputs(20.01, {"bg.sex_female": {"present": False}}, tx, [t for _, t, _, _ in m_small])
            )
            sw_dir = SW.sweep(dm, base_dir, m_small, cfg)
            res_dir = SS.evaluate_single(dm, base_dir, sw_dir.diseases["lin_d"], m_small, sw_dir.m_coarse, cfg)

            if drop_idx == 3:
                self.assertTrue(res_loo.counts["coarse_equals_all"])
            else:
                self.assertFalse(res_loo.counts["coarse_equals_all"])
            self.assertEqual(res_loo.evidence, res_dir.evidence)
            self.assertEqual(res_loo.e2_diagnostic, res_dir.e2_diagnostic)
            self.assertEqual(res_loo.active_axes.axes, res_dir.active_axes.axes)
            self.assertEqual([n.ln_pi_marg for n in res_loo.nodes], [n.ln_pi_marg for n in res_dir.nodes])

    def test_step_c_counts_e2_parent_invalid_and_r_nonfinite(self):
        dm, obs = build_toy_system(
            rates=False,
            cfg_overrides={
                "coarse_u_points": 1,
                "coarse_xi_points": 1,
                "refine_single_cells": 1,
                "refine_sub_u": 2,
                "refine_sub_xi": 1,
                "refine_zoom_sub_u": 2,
                "refine_zoom_sub_xi": 1,
                "ax_refine_mass_cover": 0.99,
                "ax_refine_max_nodes": 2,
            },
        )
        cfg = dm.model.config
        readings = [(obs["obs_x"], 1.0, 1.5, None), (obs["obs_y"], 1.0, 1.0, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [1.0]))
        sw = SW.sweep(dm, base, readings, cfg)
        ds = sw.diseases["lin_d"]

        # 1) E2 parent linear_estimate returning None (SLOPES_NONFINITE) and non-finite (LINEAR_ESTIMATE_NONFINITE):
        real_lin = SA.linear_estimate
        for stub_val, want_reason in (
            (None, SA.SLOPES_NONFINITE),
            (SA.LinearEstimate(math.inf, math.inf, math.inf), SS.LINEAR_ESTIMATE_NONFINITE),
        ):
            call_idx = {"k": 0}

            def spy_lin(b_arg, z_arg, f_arg, a_arg, _stub=stub_val, _c=call_idx):
                _c["k"] += 1
                # Partition has 3 nodes (1 surviving L2 + 2 zoomed L3); 4th call is zoom_parent_zero for E2(d).
                if _c["k"] == 4:
                    return _stub
                return real_lin(b_arg, z_arg, f_arg, a_arg)

            with mock.patch.object(SA, "linear_estimate", side_effect=spy_lin):
                res_e2 = SS.evaluate_single(dm, base, ds, readings, sw.m_coarse, cfg)
            dumped_e2 = json.loads(json.dumps(res_e2.to_dict(), allow_nan=False))
            self.assertEqual(dumped_e2["counts"]["e2_parent_linear_invalid"], 1)
            self.assertEqual(dumped_e2["counts"]["e2_parent_invalid_by_reason"], {want_reason: 1})

        # 2) R node with nr.valid=True but non-finite ln_pi_marg counts NL_MARGINAL_NONFINITE in trial_invalid:
        real_marg = SA.marginalize_node
        seen_r = {"k": 0}

        def spy_marg_nf(b_arg, dm_arg, cfg_arg, inst_arg, f_arg, act_arg):
            nr = real_marg(b_arg, dm_arg, cfg_arg, inst_arg, f_arg, act_arg)
            seen_r["k"] += 1
            if seen_r["k"] == 1:
                return dataclasses.replace(nr, ln_pi_marg=math.nan)
            return nr

        with mock.patch.object(SA, "marginalize_node", side_effect=spy_marg_nf):
            res_nf = SS.evaluate_single(dm, base, ds, readings, sw.m_coarse, cfg)
        r0 = res_nf.r_indices[0]
        self.assertFalse(res_nf.nodes[r0].valid)
        self.assertEqual(res_nf.nodes[r0].failure_reason, SS.NL_MARGINAL_NONFINITE)
        self.assertFalse(res_nf.r_diagnostics[0].valid)
        self.assertEqual(res_nf.r_diagnostics[0].failure_reason, SS.NL_MARGINAL_NONFINITE)
        dumped_nf = json.loads(json.dumps(res_nf.to_dict(), allow_nan=False))
        self.assertEqual(dumped_nf["counts"]["trial_invalid"], 1)
        self.assertEqual(dumped_nf["counts"]["trial_invalid_r_nonfinite"], 1)
        self.assertEqual(dumped_nf["counts"]["r_nonfinite_by_reason"], {SS.NL_MARGINAL_NONFINITE: 1})
        self.assertEqual(dumped_nf["counts"]["trial_invalid_by_reason"], {SS.NL_MARGINAL_NONFINITE: 1})

    def test_missing_or_invalid_config_keys_and_inconsistent_coarse_subset_raise(self):
        dm, obs = build_toy_system(rates=False, cfg_overrides={"coarse_u_points": 2, "coarse_xi_points": 2})
        cfg = dm.model.config
        readings = [(obs["obs_x"], 0.0, 1.0, None)]
        base = SB.pre_base(dm.model, cfg, SB.CaseInputs(20.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        sw = SW.sweep(dm, base, readings, cfg)

        # Missing required key in inference_config raises KeyError (no default fallback):
        for missing_key in (
            "refine_single_cells",
            "refine_sub_u",
            "refine_zoom_sub_u",
            "refine_plateau_gap_nats",
            "refine_plateau_max_extra_cells",
            "refine_chronic_tail_cells",
            "ax_refine_mass_cover",
            "ax_refine_max_nodes",
        ):
            bad_inf = dict(cfg.inference)
            del bad_inf[missing_key]
            bad_cfg = type(cfg)(model=cfg.model, inference=bad_inf)
            with self.assertRaises(KeyError):
                SS.evaluate_single(dm, base, sw.diseases["lin_d"], readings, sw.m_coarse, bad_cfg)

        # Float or bool for int key raises ValueError:
        float_inf = dict(cfg.inference, refine_single_cells=6.0)
        with self.assertRaises(ValueError):
            SS.evaluate_single(dm, base, sw.diseases["lin_d"], readings, sw.m_coarse,
                               type(cfg)(model=cfg.model, inference=float_inf))

        # coarse_readings not a subset of readings raises ValueError:
        extra_coarse = readings + [(obs["obs_y"], 2.0, 0.5, None)]
        with self.assertRaises(ValueError):
            SS.evaluate_single(dm, base, sw.diseases["lin_d"], readings, extra_coarse, cfg)


if __name__ == "__main__":
    unittest.main()
